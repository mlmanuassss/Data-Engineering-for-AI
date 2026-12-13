# dags/harbor_checked.py: the Chapter 6 DAG with two quality gates
import sys, os
from datetime import timedelta
import pendulum
import pandas as pd
import duckdb
from airflow.sdk import dag, task

HOME = os.environ["HARBOR_HOME"]              # the project folder
sys.path.insert(0, HOME)
import pipeline                               # Chapter 4's functions
import quality                                # this chapter's checks

API = "http://127.0.0.1:8766"                 # the supplier service
STAGING = f"{HOME}/staging"                   # where tasks hand files to each other
RETRY = {"retries": 2, "retry_delay": timedelta(seconds=1)}

def usual(column):                            # the last 7 recorded days of one number
    con = duckdb.connect(f"{HOME}/warehouse.duckdb", read_only=True)
    rows = con.execute(f"SELECT {column} FROM quality_history "
                       "ORDER BY day DESC LIMIT 7").fetchall()
    con.close()
    return [row[0] for row in rows]

@dag(dag_id="harbor_checked", schedule="0 6 * * *",
     start_date=pendulum.datetime(2025, 3, 1, tz="UTC"), catchup=False)
def harbor_checked():

    @task
    def extract_orders(ds=None):
        day = pd.read_csv(f"{HOME}/exports/orders_{ds}.csv", dtype=str)
        day["source_file"] = f"orders_{ds}.csv"
        day.to_parquet(f"{STAGING}/orders_{ds}.parquet")
        return f"{STAGING}/orders_{ds}.parquet"

    @task(**RETRY)
    def extract_products(ds=None):
        path = f"{STAGING}/products_{ds}.parquet"
        pipeline.extract_products(API).to_parquet(path)
        return path

    @task
    def extract_customers(ds=None):
        path = f"{STAGING}/customers_{ds}.parquet"
        pipeline.extract_customers(f"{HOME}/shop_app.db").to_parquet(path)
        return path

    # --- the first gate: look at the raw file before doing anything with it
    @task(retries=0)                          # bad data does not get better by retrying
    def raw_checks(orders_path, ds=None):
        raw = pd.read_parquet(orders_path)
        quality.gate(quality.check_raw(raw, ds, usual("raw_rows")))
        return orders_path

    @task
    def transform(orders_path, products_path, customers_path, ds=None):
        products = pipeline.clean_products(pd.read_parquet(products_path))
        customers = pipeline.clean_customers(pd.read_parquet(customers_path))
        clean, bad, stats = pipeline.clean_orders(
            pd.read_parquet(orders_path), set(products["product_id"]))
        for name, frame in [("clean", clean), ("products", products),
                            ("customers", customers)]:
            frame.to_parquet(f"{STAGING}/{name}_{ds}.parquet")
        return stats

    # --- the second gate: look at the cleaned rows before loading them
    @task(retries=0)
    def clean_checks(stats, ds=None):
        clean = pd.read_parquet(f"{STAGING}/clean_{ds}.parquet")
        products = pd.read_parquet(f"{STAGING}/products_{ds}.parquet")
        customers = pd.read_parquet(f"{STAGING}/customers_{ds}.parquet")
        results = quality.check_clean(
            clean, ds, set(customers["customer_id"]), set(products["product_id"]),
            usual("mean_amount"))
        for r in results:
            if not r["passed"]:               # a failed check always leaves a trace
                print(f"{r['level']}: {r['check']} ({r['detail']})")
        quality.gate(results)                 # an error level failure stops here
        return stats

    @task
    def load(stats, ds=None):                 # the repeat safe load of Chapter 5
        clean = pd.read_parquet(f"{STAGING}/clean_{ds}.parquet")
        con = duckdb.connect(f"{HOME}/warehouse.duckdb")
        con.register("incoming", clean)
        con.execute("BEGIN")
        con.execute("DELETE FROM fact_orders "
                    "WHERE order_id IN (SELECT order_id FROM incoming)")
        con.execute("INSERT INTO fact_orders SELECT * FROM incoming")
        con.execute("DELETE FROM quality_history WHERE day = ?", [ds])
        con.execute("INSERT INTO quality_history VALUES (?, ?, ?)",
                    [ds, stats["rows in"], float(clean["amount"].mean())])
        con.execute("COMMIT")                 # the orders and today's numbers together
        con.close()
        return len(clean)

    stats = transform(raw_checks(extract_orders()), extract_products(),
                      extract_customers())
    load(clean_checks(stats))

harbor_checked()
