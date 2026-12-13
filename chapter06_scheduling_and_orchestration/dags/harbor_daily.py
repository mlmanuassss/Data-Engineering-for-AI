# dags/harbor_daily.py: the Harbor and Home pipeline as an Airflow DAG
import sys, os
from datetime import timedelta
import pendulum
import pandas as pd
import duckdb
from airflow.sdk import dag, task

HOME = os.environ["HARBOR_HOME"]              # the project folder
sys.path.insert(0, HOME)                      # so that we can import pipeline.py
import pipeline                               # Chapter 4's functions

API = "http://127.0.0.1:8766"                 # the supplier service
RETRY = {"retries": 2, "retry_delay": timedelta(seconds=1)}   # Airflow retries

@dag(dag_id="harbor_daily", schedule="0 6 * * *",
     start_date=pendulum.datetime(2025, 3, 1, tz="UTC"), catchup=False)
def harbor_daily():

    @task
    def extract_orders(ds=None):              # ds is the run's date, such as 2025-03-05
        day = pd.read_csv(f"{HOME}/exports/orders_{ds}.csv", dtype=str)
        day["source_file"] = f"orders_{ds}.csv"
        path = f"{HOME}/staging/orders_{ds}.parquet"
        day.to_parquet(path)                  # hand the next task a file, not a table
        return path

    @task(**RETRY)
    def extract_products(ds=None):
        path = f"{HOME}/staging/products_{ds}.parquet"
        pipeline.extract_products(API).to_parquet(path)
        return path

    @task
    def extract_customers(ds=None):
        path = f"{HOME}/staging/customers_{ds}.parquet"
        pipeline.extract_customers(f"{HOME}/shop_app.db").to_parquet(path)
        return path

    @task
    def transform(orders_path, products_path, customers_path, ds=None):
        products = pipeline.clean_products(pd.read_parquet(products_path))
        customers = pipeline.clean_customers(pd.read_parquet(customers_path))
        clean, bad, stats = pipeline.clean_orders(
            pd.read_parquet(orders_path), set(products["product_id"]))
        base = f"{HOME}/staging"
        for name, frame in [("clean", clean), ("products", products),
                            ("customers", customers)]:
            frame.to_parquet(f"{base}/{name}_{ds}.parquet")
        return stats                          # small numbers can travel between tasks

    @task
    def load(stats, ds=None):                 # safe to repeat: replace by order number
        base = f"{HOME}/staging"
        clean = pd.read_parquet(f"{base}/clean_{ds}.parquet")
        con = duckdb.connect(f"{HOME}/warehouse.duckdb")
        con.register("incoming", clean)
        con.execute("CREATE TABLE IF NOT EXISTS fact_orders AS "
                    "SELECT * FROM incoming LIMIT 0")
        con.execute("BEGIN")
        con.execute("DELETE FROM fact_orders "
                    "WHERE order_id IN (SELECT order_id FROM incoming)")
        con.execute("INSERT INTO fact_orders SELECT * FROM incoming")
        con.execute("COMMIT")
        con.close()
        return len(clean)

    @task
    def check(stats, loaded):                 # stop the run if the numbers disagree
        assert loaded == stats["clean"], "loaded rows differ from clean rows"
        print("rows in", stats["rows in"], "loaded", loaded)

    stats = transform(extract_orders(), extract_products(), extract_customers())
    check(stats, load(stats))

harbor_daily()
