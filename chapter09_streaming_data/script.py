# Chapter 9: Streaming Data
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
import os, shutil, json
import numpy as np
import pandas as pd

rng = np.random.default_rng(9)                # seed, so the numbers can be repeated
n = 12000                                     # orders placed in thirty minutes
start = np.datetime64("2025-03-10T09:00:00")
happened = start + (rng.uniform(0, 30 * 60, n) * 1000).astype("timedelta64[ms]")

# most events arrive in seconds, but one in twelve is held up for 1 to 4 minutes
held_up = rng.random(n) < 0.08
delay = np.where(held_up, rng.uniform(60, 240, n), rng.exponential(1.5, n))
arrived = happened + (delay * 1000).astype("timedelta64[ms]")

events = pd.DataFrame({
    "event_id": [f"e{i:06d}" for i in range(n)],
    "order_id": 700000 + np.arange(n),
    "event_time": happened,                   # when the order was really placed
    "country": rng.choice(["United States", "Germany", "Brazil", "Japan",
                           "Canada", "Sweden"], n),
    "amount": np.round(rng.uniform(10, 200, n), 2),
    "arrival": arrived})                      # when we received it

# the sender did not hear back, so 2% of events are sent a second time
again = events.sample(int(n * 0.02), random_state=1).copy()
again["arrival"] += pd.to_timedelta(rng.uniform(1, 30, len(again)), unit="s")
stream = pd.concat([events, again]).sort_values("arrival").reset_index(drop=True)

# the stream arrives as one small file for every minute of the clock
stream["file"] = (stream["arrival"] - pd.Timestamp(start)).dt.total_seconds() // 60
shutil.rmtree("stream_in", ignore_errors=True)
os.makedirs("stream_in")
for number, part in stream.groupby("file"):
    out = part[["event_id", "order_id", "event_time", "country", "amount"]].copy()
    out["event_time"] = out["event_time"].dt.strftime("%Y-%m-%dT%H:%M:%S.%f").str[:-3]
    out.to_json(f"stream_in/batch-{int(number):04d}.json", orient="records", lines=True)

print(f"{len(stream):,} lines in {stream['file'].nunique()} files")
print(f"{n:,} distinct orders, {len(again)} of them sent twice")
print(f"{int(held_up.sum()):,} orders arrived more than a minute late")
line = open("stream_in/batch-0003.json").readline()   # one event, as a line of JSON
for key, value in json.loads(line).items():
    print(f"  {key:12s}{value}")

# %% cell c02
stream["arrival_minute"] = stream["arrival"].dt.floor("min")   # the minute we saw it
stream["event_minute"] = stream["event_time"].dt.floor("min")   # the minute it happened
truth = stream.drop_duplicates("event_id").groupby("event_minute").size()

table = pd.DataFrame({
    "by arrival": stream.groupby("arrival_minute").size(),
    "by event time": stream.groupby("event_minute").size(),
    "the truth": truth}).head(5)
table = table.astype(int)                    # whole numbers
table.index = table.index.strftime("%H:%M")
print(table)
moved = (stream["arrival_minute"] != stream["event_minute"]).mean()
print(f"\n{moved:.1%} of the lines arrived in a minute other than their own")
print("distinct orders in total:", truth.sum())

# %% cell c03
import time, duckdb
from pyspark.sql import SparkSession, functions as F
from pyspark.sql.types import (StructType, StructField, StringType, LongType,
                               TimestampType, DoubleType)

spark = (SparkSession.builder.master("local[*]")
         .config("spark.driver.memory", "4g").config("spark.ui.enabled", "false")
         .config("spark.sql.shuffle.partitions", "4")     # small, as in Chapter 8
         .getOrCreate())
spark.sparkContext.setLogLevel("ERROR")

# a stream has no files to peek into, so we say what the columns are
schema = StructType([StructField("event_id", StringType()),
                     StructField("order_id", LongType()),
                     StructField("event_time", TimestampType()),
                     StructField("country", StringType()),
                     StructField("amount", DoubleType())])
con = duckdb.connect("stream.duckdb")         # where the per minute counts are kept

def start_stream(folder, watermark, dedupe=True, checkpoint=None):
    def upsert(batch, batch_id):              # called once for every micro batch
        rows = batch.select(F.col("window.start").alias("minute"), "orders").toPandas()
        con.register("incoming", rows)
        # replace the minutes in this batch, as in Chapter 5: safe to repeat
        con.execute("DELETE FROM per_minute "
                    "WHERE minute IN (SELECT minute FROM incoming)")
        con.execute("INSERT INTO per_minute SELECT * FROM incoming")
        con.unregister("incoming")
    events = (spark.readStream.schema(schema)
              .option("maxFilesPerTrigger", 1)         # one new file for each batch
              .json(folder))
    events = events.withWatermark("event_time", watermark)   # how late may an event be?
    if dedupe:
        events = events.dropDuplicates(["event_id"])   # ignore a repeated event id
    counts = (events.groupBy(F.window("event_time", "1 minute"))
                    .agg(F.count("*").alias("orders")))
    writer = counts.writeStream.foreachBatch(upsert).outputMode("update")
    if checkpoint:
        writer = writer.option("checkpointLocation", checkpoint)
    # process what is there, then stop
    return writer.trigger(availableNow=True).start()

def total_orders():                           # what the per minute table adds up to
    return con.execute("SELECT SUM(orders) FROM per_minute").fetchall()[0][0]

rows = []
for watermark, dedupe in [("30 seconds", True), ("2 minutes", True),
                          ("5 minutes", True), ("5 minutes", False)]:
    con.execute("CREATE OR REPLACE TABLE per_minute (minute TIMESTAMP, orders BIGINT)")
    start = time.perf_counter()
    query = start_stream("stream_in", watermark, dedupe)
    query.awaitTermination()                  # wait until every file is processed
    rows.append((watermark, "yes" if dedupe else "no", total_orders(),
                 total_orders() - 12000, time.perf_counter() - start))

print(f"{'lateness allowed':18s}{'dedupe':8s}{'counted':>9s}"
      f"{'vs truth':>10s}{'seconds':>9s}")
for watermark, dedupe, counted, difference, seconds in rows:
    print(f"{watermark:18s}{dedupe:8s}{counted:>9,}{difference:>+10,}{seconds:>9.0f}")

# %% cell c04
con.execute("CREATE OR REPLACE TABLE per_minute (minute TIMESTAMP, orders BIGINT)")
start_stream("stream_in", "5 minutes", True).awaitTermination()    # the good setting

result = con.execute("SELECT minute, orders FROM per_minute ORDER BY minute").df()
result["minute"] = result["minute"].dt.strftime("%H:%M")
result["truth"] = truth.values                # from the plain pandas count earlier
result["difference"] = result["orders"] - result["truth"]
print(result.head(5).to_string(index=False))
print("\nminutes:", len(result), "  total:", f"{result['orders'].sum():,}",
      "  minutes that differ:", int((result["difference"] != 0).sum()))

# %% cell c05
files = sorted(os.listdir("stream_in"))       # the 34 files, in order of arrival
for folder in ("stream_part", "checkpoint"):
    shutil.rmtree(folder, ignore_errors=True) # start with nothing
os.makedirs("stream_part")
con.execute("CREATE OR REPLACE TABLE per_minute (minute TIMESTAMP, orders BIGINT)")

tick = time.time() - 100                      # file times: oldest must be first

def copy_files(names):                        # new files arrive in the folder
    global tick
    for name in names:
        shutil.copy(f"stream_in/{name}", f"stream_part/{name}")
        os.utime(f"stream_part/{name}", (tick, tick))   # arrival order = time order
        tick += 1

def run(label):                               # one run of the query, with a checkpoint
    query = start_stream("stream_part", "5 minutes", True, "checkpoint")
    query.awaitTermination()
    batches = [p for p in query.recentProgress if p["numInputRows"] > 0]
    rows_read = sum(p["numInputRows"] for p in batches)
    print(f"{label}: {len(batches):>2} batches, {rows_read:>6,} lines read, "
          f"table total {total_orders():,}")

copy_files(files[:15])
run("run 1, first 15 files ")                 # the job is stopped here, on purpose
copy_files(files[15:])
run("run 2, the other 19   ")                 # restarted: reads only the new files
run("run 3, nothing new    ")                 # restarted again, with nothing to do
names = [n for n in sorted(os.listdir("checkpoint")) if not n.startswith(".")]
print("\nthe checkpoint folder holds:", names)
