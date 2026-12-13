# Chapter 8: Big Data with Spark Basics
# Code cells of the chapter, in order. Run this file from anywhere: python script.py
import os, sys, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
sys.path.insert(0, HERE)
WORK = os.path.join(HERE, "work")          # everything the chapter writes goes here
os.makedirs(WORK, exist_ok=True)
for _d in []:      # folders the cells expect next to them
    shutil.copytree(os.path.join(HERE, _d), os.path.join(WORK, _d), dirs_exist_ok=True)
for _f in os.listdir(os.path.join(HERE, "..", "shared")):   # shared helpers, next to the data
    if _f.endswith(".py"):
        shutil.copy(os.path.join(HERE, "..", "shared", _f), os.path.join(WORK, _f))
os.chdir(WORK)

# %% cell c01
import os, time, shutil
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

rng = np.random.default_rng(8)                # seed, so the numbers can be repeated
countries = np.array(["United States", "Germany", "Brazil", "Japan", "Canada",
                      "Sweden"])
statuses = np.array(["completed", "returned", "cancelled"])
messy = np.array(["Completed", "COMPLETED", " completed", "Returned", "CANCELLED"])
prices = np.round(rng.uniform(9, 90, 40), 2)  # one list price for each of 40 products
codes = np.array([f"P{i:03d}" for i in range(1, 41)])
months = [str(m) for m in pd.period_range("2022-01", "2025-06", freq="M")]

shutil.rmtree("orders", ignore_errors=True)   # start from an empty folder
start, first_id, previous = time.perf_counter(), 1, None
for month in months:
    n = int(rng.integers(900_000, 1_100_000)) # about a million order lines a month
    day = rng.integers(1, 29, n)              # the day of the month
    p = rng.choice(40, n)                     # which product, as a number 0 to 39
    qty = rng.integers(1, 5, n).astype("float64")
    amount = np.round(qty * prices[p] * rng.uniform(0.9, 1.1, n), 2)
    status = rng.choice(statuses, n, p=[0.88, 0.08, 0.04])
    odd = rng.random(n) < 0.01                # one row in a hundred is spelled oddly
    status[odd] = rng.choice(messy, odd.sum())
    qty[rng.random(n) < 0.003] = np.nan       # a few quantities are missing
    amount[rng.random(n) < 0.002] = -1.0      # and a few amounts are impossible
    dates = np.datetime64(month + "-01") + (day - 1).astype("timedelta64[D]")
    table = pa.table({
        "order_id": np.arange(first_id, first_id + n),
        "order_date": pa.array(dates, pa.date32()),
        "customer_id": rng.integers(1, 2_000_001, n).astype("int32"),
        "product_id": codes[p], "country": rng.choice(countries, n),
        "quantity": pa.array(qty, from_pandas=True), "amount": amount,
        "status": status})
    if previous is not None:                  # edited orders are exported again
        pick = rng.choice(previous.num_rows, previous.num_rows // 200, replace=False)
        again = previous.take(pick)
        again = again.set_column(7, "status", pa.array(["returned"] * len(pick)))
        table = pa.concat_tables([table, again])
    os.makedirs(f"orders/export_month={month}")
    pq.write_table(table, f"orders/export_month={month}/part-0.parquet")
    previous, first_id = table, first_id + n
print(f"{len(months)} files written in {time.perf_counter() - start:.0f} s")

# %% cell c02
import gc, resource
timings = {}                                  # we keep every timing, for a table later

start = time.perf_counter()
orders_pd = pd.read_parquet("orders")         # read everything, the way Chapter 2 did
timings["pandas load"] = time.perf_counter() - start
print(orders_pd.shape, f"read in {timings['pandas load']:.1f} s")
gb = orders_pd.memory_usage(deep=True).sum() / 1e9
print(f"in memory: {gb:.1f} GB, on disk: 0.5 GB")

start = time.perf_counter()
done = orders_pd[(orders_pd["status"].str.strip().str.lower() == "completed")
                 & (orders_pd["amount"] > 0)]               # completed orders only
month = done["order_date"].astype("datetime64[ns]").dt.strftime("%Y-%m")
by_month = done.groupby(["country", month])["amount"].sum().round(2)
top3 = by_month.sort_values(ascending=False).head(3)
timings["pandas query"] = time.perf_counter() - start
print(top3)
print(f"query took {timings['pandas query']:.0f} s")
peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
print(f"peak memory of this notebook: {peak:.1f} GB")
del orders_pd, done, month, by_month, top3    # give the memory back
print(gc.collect())

# %% cell c03
import duckdb

query = """
    SELECT country, strftime(order_date, '%Y-%m') AS month,
           ROUND(SUM(amount), 2) AS revenue
    FROM read_parquet('orders/*/*.parquet')
    WHERE lower(trim(status)) = 'completed' AND amount > 0
    GROUP BY country, month ORDER BY revenue DESC LIMIT 3"""
start = time.perf_counter()
print(duckdb.sql(query).df())                 # DuckDB reads the files where they are
timings["duckdb query"] = time.perf_counter() - start
print(f"query took {timings['duckdb query']:.1f} s")

# %% cell c04
from pyspark.sql import SparkSession, functions as F

spark = (SparkSession.builder
         .master("local[*]")                  # use every core of this one computer
         .appName("harbor")
         .config("spark.driver.memory", "6g")     # memory for the Spark driver
         .config("spark.ui.enabled", "false")     # no web page, we are in a notebook
         .getOrCreate())
spark.sparkContext.setLogLevel("ERROR")       # only show real problems
print("Spark", spark.version, "with", spark.sparkContext.defaultParallelism, "cores")

start = time.perf_counter()
orders = spark.read.parquet("orders")         # a plan to read the folder, not the data
print(f"read call returned after {time.perf_counter() - start:.1f} s")
orders.printSchema()                          # the column names and types
print("partitions:", orders.rdd.getNumPartitions())

# %% cell c05
import re

def revenue_query():                          # the plan, as a callable function
    return (orders
            .filter((F.lower(F.trim("status")) == "completed") & (F.col("amount") > 0))
            .groupBy("country", F.date_format("order_date", "yyyy-MM").alias("month"))
            .agg(F.sum("amount").cast("decimal(14,2)").alias("revenue"))
            .orderBy(F.desc("revenue")))

start = time.perf_counter()
revenue = revenue_query()
print(f"plan built in {time.perf_counter() - start:.2f} s")   # nothing has run yet

start = time.perf_counter()
revenue.show(3)                               # an action: now the work really happens
timings["spark query"] = time.perf_counter() - start
print(f"first run took {timings['spark query']:.1f} s")

start = time.perf_counter()
print("rows in all the files:", f"{orders.count():,}")
print(f"counting took {time.perf_counter() - start:.1f} s")

plan = revenue._jdf.queryExecution().simpleString()    # the plan Spark made
for line in plan.splitlines():
    print(re.sub(r"#\d+L?", "", line)[:84])   # ids removed and long lines cut

# %% cell c06
def timed(label, job):                        # run a job 3 times, keep the best
    best = 99999
    for _ in range(3):
        start = time.perf_counter()
        job()
        best = min(best, time.perf_counter() - start)
    print(f"{label:34s}{best:5.1f} s")
    return best

for adaptive in ("true", "false"):            # Spark's self tuning, on and then off
    spark.conf.set("spark.sql.adaptive.enabled", adaptive)
    for n in (200, 8, 1):                     # how many pieces a shuffle is cut into
        spark.conf.set("spark.sql.shuffle.partitions", n)
        timed(f"self tuning {adaptive:5s}, {n:3d} pieces",
              lambda: revenue_query().collect())    # a fresh query each time
spark.conf.set("spark.sql.adaptive.enabled", "true")      # back to the defaults
print(spark.conf.set("spark.sql.shuffle.partitions", 200))

# %% cell c07
from pyspark.sql import Window

start = time.perf_counter()
raw = orders.withColumn("status", F.lower(F.trim("status")))    # one spelling each
rows_in = raw.count()                         # rows before any cleaning

# keep the newest copy of every order: rank the copies, newest export first
newest = Window.partitionBy("order_id").orderBy(F.desc("export_month"))
latest = (raw.withColumn("copy", F.row_number().over(newest))
             .filter("copy = 1").drop("copy"))

# one reason for each row we cannot trust, as in Chapter 4
reason = (F.when(F.col("quantity").isNull(), "missing quantity")
           .when(F.col("amount") <= 0, "impossible amount"))
checked = latest.withColumn("reject_reason", reason)
checked.cache()                               # keep it, because we use it three times

rejects = checked.filter("reject_reason IS NOT NULL")
clean = checked.filter("reject_reason IS NULL").drop("reject_reason")
distinct_orders, rejected, clean_rows = checked.count(), rejects.count(), clean.count()
print(f"rows in            {rows_in:>12,}")
print(f"duplicates removed {rows_in - distinct_orders:>12,}")
print(f"rejected           {rejected:>12,}")
print(f"clean              {clean_rows:>12,}")
rejects.groupBy("reject_reason").count().show()
assert rows_in == (rows_in - distinct_orders) + rejected + clean_rows
print(f"took {time.perf_counter() - start:.0f} s, every row is accounted for")

# %% cell c08
def report(folder):                           # how many files, and how big
    files = [os.path.join(d, f) for d, _, names in os.walk(folder)
             for f in names if f.endswith(".parquet")]
    size = sum(os.path.getsize(f) for f in files) / 1e6
    print(f"{folder:22s}{len(files):>6,} files, {size:6.0f} MB")

start = time.perf_counter()
(clean.drop("export_month")
      .write.mode("overwrite").partitionBy("country")    # one folder for each country
      .parquet("clean_orders"))
print(f"written in {time.perf_counter() - start:.0f} s")
report("clean_orders")                        # many small files, as in Chapter 2

(clean.drop("export_month")
      .repartition("country")                 # gather each country's rows in one piece
      .write.mode("overwrite").partitionBy("country")
      .parquet("clean_orders_tidy"))
report("clean_orders_tidy")
print("rows read back:", f"{spark.read.parquet('clean_orders_tidy').count():,}")

# %% cell c09
import pandas as pd

categories = ["Kitchen", "Lighting", "Bedroom", "Garden", "Storage"]
products = spark.createDataFrame(pd.DataFrame({
    "product_id": [f"P{i:03d}" for i in range(1, 41)],
    "category": [categories[i % 5] for i in range(40)]}))   # 40 rows, tiny

def join_plan(frame):                         # which kind of join did Spark choose?
    plan = frame._jdf.queryExecution().simpleString()
    return [w for w in ("BroadcastHashJoin", "SortMergeJoin") if w in plan][0]

def revenue_by_category():                    # a fresh query each time we call it
    return (clean.join(products, "product_id")
                 .groupBy("category").agg(F.sum("amount").cast("decimal(16,2)")
                                           .alias("revenue")))

spark.conf.set("spark.sql.adaptive.enabled", "false")    # so the plan stays as written
for limit, label in [(-1, "no broadcast"), (10_000_000, "broadcast")]:
    spark.conf.set("spark.sql.autoBroadcastJoinThreshold", limit)
    print(f"{label:14s}{join_plan(revenue_by_category())}")
    timed(f"  {label}", lambda: revenue_by_category().collect())
spark.conf.set("spark.sql.adaptive.enabled", "true")
by_category = revenue_by_category()
print(by_category.orderBy(F.desc("revenue")).show())

# %% cell c10
clean.createOrReplaceTempView("clean_orders")  # let SQL see the clean table

top_products = spark.sql("""
    WITH yearly AS (
        SELECT country, product_id, ROUND(SUM(amount), 0) AS revenue
        FROM clean_orders
        WHERE year(order_date) = 2024 AND status = 'completed'
        GROUP BY country, product_id),
    ranked AS (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY country
                                     ORDER BY revenue DESC) AS rank
        FROM yearly)
    SELECT country, rank, product_id, CAST(revenue AS DECIMAL(12, 0)) AS revenue
    FROM ranked WHERE rank <= 3 ORDER BY country, rank""")
print(top_products.show(9))

# %% cell c11
rows = [("pandas, all in memory", timings["pandas query"], f"{gb:.1f} GB"),
        ("DuckDB, straight on the files", timings["duckdb query"], "small"),
        ("Spark, local mode, 4 cores", timings["spark query"], "6 GB set aside")]
print(f"{'tool':32s}{'seconds':>8s}   memory")
for tool, seconds, memory in rows:
    print(f"{tool:32s}{seconds:>8.1f}   {memory}")
