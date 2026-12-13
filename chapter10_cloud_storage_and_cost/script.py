# Chapter 10: Cloud Storage and Cost Control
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
import io, time, logging
import boto3
from moto.server import ThreadedMotoServer

logging.getLogger("werkzeug").setLevel(logging.ERROR)   # keep the server quiet

# start a small S3 look alike inside this notebook, on port 5010
server = ThreadedMotoServer(port=5010, verbose=False)
server.start()

# the same boto3 client you would use against the real S3, pointed at our server
s3 = boto3.client("s3", endpoint_url="http://127.0.0.1:5010",
                  aws_access_key_id="demo", aws_secret_access_key="demo",
                  region_name="us-east-1")
s3.create_bucket(Bucket="harbor-lake")                  # a bucket is a top level name

# PUT stores a whole object under a key, GET fetches it back
s3.put_object(Bucket="harbor-lake", Key="raw/2025/03/orders.csv",
              Body=b"order_id,amount\n1,19.99\n2,5.50\n")
body = s3.get_object(Bucket="harbor-lake", Key="raw/2025/03/orders.csv")["Body"].read()
print("GET gave", len(body), "bytes:", body.decode().splitlines()[0])

# HEAD asks about an object without downloading it
head = s3.head_object(Bucket="harbor-lake", Key="raw/2025/03/orders.csv")
print("HEAD says size", head["ContentLength"], "and type", head["ContentType"])

# keys are just names, so "folders" are only a way of reading the names
for key in ["raw/2025/03/orders.csv", "raw/2025/04/orders.csv", "raw/readme.txt"]:
    s3.put_object(Bucket="harbor-lake", Key=key, Body=b"x")
top = s3.list_objects_v2(Bucket="harbor-lake", Prefix="raw/", Delimiter="/")
print("folders under raw/:", [p["Prefix"] for p in top["CommonPrefixes"]])
print("files directly in raw/:", [o["Key"] for o in top["Contents"]])

# %% cell c02
# an object cannot be edited, only replaced as a whole
s3.put_object(Bucket="harbor-lake", Key="raw/readme.txt",
              Body=b"first version, 21 bytes")
s3.put_object(Bucket="harbor-lake", Key="raw/readme.txt", Body=b"second")
size = s3.head_object(Bucket="harbor-lake", Key="raw/readme.txt")["ContentLength"]
print("after writing twice the object is", size, "bytes: the 2nd PUT replaced it")

# there is no rename, so a "move" is a copy followed by a delete
s3.copy_object(Bucket="harbor-lake", Key="archive/readme.txt",
               CopySource={"Bucket": "harbor-lake", "Key": "raw/readme.txt"})
s3.delete_object(Bucket="harbor-lake", Key="raw/readme.txt")
keys = [o["Key"] for o in s3.list_objects_v2(Bucket="harbor-lake")["Contents"]]
print("keys now:", keys)

# one list call returns at most 1,000 keys, so a big prefix needs many calls
for i in range(2500):
    s3.put_object(Bucket="harbor-lake", Key=f"staging/part-{i:05d}.json", Body=b"{}")
pages, total = 0, 0
for page in s3.get_paginator("list_objects_v2").paginate(Bucket="harbor-lake",
                                                         Prefix="staging/"):
    pages += 1
    total += len(page["Contents"])
    print("page", pages, "holds", len(page["Contents"]), "keys")
print("listing", total, "tiny objects took", pages, "LIST requests")

# %% cell c03
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

rng = np.random.default_rng(10)                       # seed, so numbers repeat
n = 1_000_000                                         # one million order lines
days = pd.date_range("2024-01-01", "2025-06-30", freq="D")
countries = ["United States", "Japan", "Germany", "Brazil", "Canada",
             "United Kingdom", "Australia", "France"]
cats = ["Garden", "Lighting", "Kitchen", "Bedroom", "Storage"]

orders = pd.DataFrame({
    "order_id": np.arange(1, n + 1),
    "order_date": rng.choice(days.values, n),         # any day in 18 months
    "country": rng.choice(countries, n,
                          p=[.28, .14, .13, .12, .10, .09, .08, .06]),
    "customer_id": rng.integers(1, 50_000, n),
    "product_id": rng.integers(1, 41, n),
    "category": rng.choice(cats, n),
    "quantity": rng.integers(1, 6, n),
    "amount": np.round(rng.gamma(2.0, 45.0, n), 2),
    "status": rng.choice(["completed", "returned", "cancelled"], n,
                         p=[.88, .08, .04]),
})
orders["order_date"] = pd.to_datetime(orders["order_date"]).dt.date   # a date type
orders = orders.sort_values(["order_date", "order_id"]).reset_index(drop=True)
orders["month"] = orders["order_date"].astype(str).str[:7]

# the "raw" layout: one small Parquet file for every day, as an export job writes them
def put_table(df, key):
    buf = io.BytesIO()
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), buf)
    s3.put_object(Bucket="harbor-lake", Key=key, Body=buf.getvalue())
    return buf.tell()

t0 = time.time()
sizes = []
for day, part in orders.groupby("order_date"):
    sizes.append(put_table(part.drop(columns="month"), f"raw/orders/{day}.parquet"))
print(f"{len(orders):,} rows written as {len(sizes)} day files"
      f" in {time.time()-t0:.1f} s")
print(f"average file {np.mean(sizes)/1024:.0f} KB, total {sum(sizes)/1e6:.1f} MB")
on_day = orders["order_date"].astype(str) == "2025-03-08"
print("rows on 8 March 2025:", int(on_day.sum()))

# %% cell c04
import threading, http.client
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import pyarrow.fs as pafs
import pyarrow.parquet as pq
import pyarrow.dataset as ds
import pyarrow.compute as pc

# a counter that sits between the reader and the storage and writes down every request
seen = {"get": 0, "head": 0, "list": 0, "bytes": 0}

class Counter(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def forward(self):
        size = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(size) if size else None
        headers = {k: v for k, v in self.headers.items()
                   if k.lower() not in ("host", "connection")}
        conn = http.client.HTTPConnection("127.0.0.1", 5010)    # the real storage
        conn.request(self.command, self.path, body, headers)
        reply = conn.getresponse()
        data = reply.read()
        if self.command == "HEAD":
            seen["head"] += 1
        elif "list-type" in self.path:
            seen["list"] += 1                                   # a LIST request
        else:
            seen["get"] += 1                                    # a GET, whole or ranged
            seen["bytes"] += len(data)                          # bytes that came back
        self.send_response(reply.status)
        for k, v in reply.getheaders():
            if k.lower() not in ("transfer-encoding", "connection", "content-length"):
                self.send_header(k, v)
        length = len(data)                                      # size of the body
        if self.command == "HEAD":                              # HEAD has no body, but
            length = reply.getheader("Content-Length")          # reports the size
        self.send_header("Content-Length", str(length))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)
    do_GET = do_HEAD = do_PUT = do_POST = do_DELETE = forward
    def log_message(self, *args):                               # no console noise
        pass

counter = ThreadingHTTPServer(("127.0.0.1", 5011), Counter)
threading.Thread(target=counter.serve_forever, daemon=True).start()

# pyarrow's reader talks to the counter, which talks to the storage
fs = pafs.S3FileSystem(endpoint_override="127.0.0.1:5011", scheme="http",
                       access_key="demo", secret_key="demo", region="us-east-1")

def measure(label, work):
    for k in seen: seen[k] = 0                                  # reset the counters
    t0 = time.time()
    answer = work()
    return {"layout": label, "answer": round(answer, 2), "gets": seen["get"],
            "heads": seen["head"], "lists": seen["list"],
            "mb": round(seen["bytes"] / 1e6, 2), "secs": round(time.time() - t0, 2)}

# first test: how much does it take to read one small day file?
one = "harbor-lake/raw/orders/2025-03-08.parquet"
size = s3.head_object(Bucket="harbor-lake", Key="raw/orders/2025-03-08.parquet")
r = measure("one day file",
            lambda: pc.sum(pq.read_table(one, filesystem=fs)["amount"]).as_py())
print(f"file is {size['ContentLength']/1024:.0f} KB; reading it took {r['gets']} GET"
      f" and {r['heads']} HEAD requests, {r['mb']*1000:.0f} KB came back")

# %% cell c05
import datetime as dt

# the question: revenue of completed orders in Japan during March 2025
def question(table):
    t = table.to_pandas()
    keep = (t["country"] == "Japan") & (t["status"] == "completed")
    return float(t.loc[keep, "amount"].sum())

cols = ["order_date", "country", "status", "amount"]
march = (ds.field("order_date") >= dt.date(2025, 3, 1)) & \
        (ds.field("order_date") <= dt.date(2025, 3, 31))

all_keys = [o["Key"] for p in s3.get_paginator("list_objects_v2").paginate(
            Bucket="harbor-lake", Prefix="raw/orders/") for o in p["Contents"]]

# way 1: we do not trust the names, so we open every day file and let Parquet filter
def read_all_days():
    files = ["harbor-lake/" + k for k in all_keys]
    data = ds.dataset(files, filesystem=fs, format="parquet")
    return question(data.to_table(columns=cols, filter=march))

# way 2: the key holds the date, so we pick the 31 files of March by their names
def read_march_days():
    files = ["harbor-lake/" + k for k in all_keys if "/2025-03-" in k]
    data = ds.dataset(files, filesystem=fs, format="parquet")
    return question(data.to_table(columns=cols))

rows = [measure("547 day files, all opened", read_all_days),
        measure("31 day files, by name", read_march_days)]
print(pd.DataFrame(rows).drop(columns="answer").to_string(index=False))
print("same answer both ways:", rows[0]["answer"] == rows[1]["answer"],
      rows[0]["answer"])

# %% cell c06
import pyarrow.csv as pacsv

# compaction: read the 547 small files once, then write the data back in a better shape
for k in seen: seen[k] = 0
t0 = time.time()
tables = [pq.read_table("harbor-lake/" + k, filesystem=fs) for k in all_keys]
big = pa.concat_tables(tables).to_pandas()
reads = dict(seen)                                       # what the reading cost us
puts = 0

big["month"] = big["order_date"].astype(str).str[:7]
big = big.sort_values(["month", "country", "order_id"])  # same country sits together

for month, part in big.groupby("month"):
    part = part.drop(columns="month")
    # layout C: one Parquet file for every month, sorted, in row groups of 10,000 rows
    buf = io.BytesIO()
    pq.write_table(pa.Table.from_pandas(part, preserve_index=False), buf,
                   row_group_size=10_000)
    s3.put_object(Bucket="harbor-lake", Key=f"by_month/orders-{month}.parquet",
                  Body=buf.getvalue())
    # layout E: the same month as a CSV, the format of Chapter 2's first export
    s3.put_object(Bucket="harbor-lake", Key=f"by_month_csv/orders-{month}.csv",
                  Body=part.to_csv(index=False).encode())
    puts += 2
    # layout D: one folder per country and month, the layout a warehouse would use
    for country, piece in part.groupby("country"):
        put_table(piece.drop(columns="country"),
                  f"lake/orders/country={country}/month={month}/part-0.parquet")
        puts += 1

print(f"compaction took {time.time()-t0:.1f} s")
print(f"it read the lake with {reads['get']} GET + {reads['head']} HEAD requests,"
      f" {reads['bytes']/1e6:.1f} MB")
print(f"and wrote {puts} files: 18 monthly Parquet, 18 monthly CSV, 144 country-month")

# %% cell c07
# a second boto3 client that goes through the counter, for reading the CSV
s3_counted = boto3.client("s3", endpoint_url="http://127.0.0.1:5011",
                          aws_access_key_id="demo", aws_secret_access_key="demo",
                          region_name="us-east-1")

def read_csv_month():
    # a CSV has no columns to skip: we must fetch the whole month and parse it
    raw = s3_counted.get_object(Bucket="harbor-lake",
                                Key="by_month_csv/orders-2025-03.csv")["Body"].read()
    t = pd.read_csv(io.BytesIO(raw))
    return float(t.loc[(t["country"] == "Japan") & (t["status"] == "completed"),
                       "amount"].sum())

def read_month_parquet():
    # one monthly file, only four columns, and row groups with no Japan are skipped
    data = ds.dataset(["harbor-lake/by_month/orders-2025-03.parquet"],
                      filesystem=fs, format="parquet")
    return question(data.to_table(columns=cols, filter=ds.field("country") == "Japan"))

def read_hive():
    # the folder names carry country and month, so only one file is even opened
    data = ds.dataset("harbor-lake/lake/orders", filesystem=fs, format="parquet",
                      partitioning="hive")
    t = data.to_table(columns=["status", "amount"],
                      filter=(ds.field("country") == "Japan") &
                             (ds.field("month") == "2025-03"))
    t = t.to_pandas()
    return float(t.loc[t["status"] == "completed", "amount"].sum())

rows += [measure("1 monthly CSV", read_csv_month),
         measure("1 monthly Parquet file", read_month_parquet),
         measure("144 country-month files", read_hive)]
result = pd.DataFrame(rows)
print(result.drop(columns="answer").to_string(index=False))
print("every layout gave", set(result["answer"]), "dollars")

# %% cell c07b
import duckdb

# DuckDB from Chapter 3 can read the bucket through pyarrow: the layout is a table
con = duckdb.connect()
lake = ds.dataset("harbor-lake/lake/orders", filesystem=fs, format="parquet",
                  partitioning="hive")
con.register("orders", lake)                  # the 144 files now look like one table

sql = """
    select country, count(*) as lines, round(sum(amount), 2) as revenue
    from orders
    where month = '2025-03' and status = 'completed'
    group by country order by revenue desc"""
r = measure("SQL, March, all countries", lambda: con.execute(sql).fetchall()[0][2])
print(con.execute(sql).df().head(3).to_string(index=False))
print(f"{r['gets']} GET, {r['heads']} HEAD, {r['lists']} LIST, {r['mb']} MB")

sql_one = sql.replace("where month", "where country = 'Japan' and month")
r = measure("SQL, March, Japan", lambda: con.execute(sql_one).fetchall()[0][2])
print(f"only Japan: {r['gets']} GET, {r['heads']} HEAD, {r['lists']} LIST,"
      f" {r['mb']} MB")

# %% cell c08
# published US East prices (N. Virginia), read from AWS pages in December 2026
PRICE = {"get_per_1000": 0.0004,      # GET and HEAD requests, per 1,000
         "list_per_1000": 0.005,      # LIST, PUT, COPY requests, per 1,000
         "scan_per_tb": 5.00,         # Athena style query, per terabyte scanned
         "scan_minimum": 10e6}        # such a query is billed at least 10 MB

def cost_of_runs(row, runs):
    # what it costs to run the same question many times, as a dashboard would
    requests = (row["gets"] + row["heads"]) * runs / 1000 * PRICE["get_per_1000"]
    requests += row["lists"] * runs / 1000 * PRICE["list_per_1000"]
    billed = max(row["mb"] * 1e6, PRICE["scan_minimum"])        # the 10 MB floor
    scan = billed * runs / 1e12 * PRICE["scan_per_tb"]
    return round(requests, 2), round(scan, 2)

table = result[["layout", "gets", "heads", "mb"]].copy()
costs = [cost_of_runs(r, 100_000) for r in result.to_dict("records")]
table["requests $"], table["scan $"] = zip(*costs)          # two columns at once
table["total $"] = (table["requests $"] + table["scan $"]).round(2)
print(table.to_string(index=False))

# %% cell c09
# what 1 terabyte costs for a month in each storage class (US East, per GB-month)
classes = {"Standard": 0.023, "Standard-IA": 0.0125, "Glacier Instant": 0.004,
           "Glacier Flexible": 0.0036, "Glacier Deep Archive": 0.00099}
minimum_days = {"Standard": 0, "Standard-IA": 30, "Glacier Instant": 90,
                "Glacier Flexible": 90, "Glacier Deep Archive": 180}
gb = 1024                                               # one terabyte in gigabytes
print(f"{'class':<22}{'1 TB for a month':>18}{'minimum days':>14}")
for name, price in classes.items():
    print(f"{name:<22}{'$' + format(price * gb, '.2f'):>18}{minimum_days[name]:>14}")

# the trap: a minimum stay is charged even if you delete the data sooner
ten_days = classes["Standard"] * gb * 10 / 30           # Standard bills by the day
ia_for_ten = classes["Standard-IA"] * gb * 30 / 30      # IA bills the full 30 days
print(f"\n1 TB of staging data kept 10 days: Standard ${ten_days:.2f},"
      f" Standard-IA ${ia_for_ten:.2f}")

# the lake from this chapter is tiny, so scale it up: 50 TB, 80% of it rarely read
hot, cold = 10 * gb, 40 * gb
before = (hot + cold) * classes["Standard"]
after = hot * classes["Standard"] + cold * classes["Glacier Instant"]
print(f"50 TB all in Standard ${before:,.2f} a month, with the cold 40 TB in"
      f" Glacier Instant ${after:,.2f}")

# %% cell c10
# a lifecycle rule set: the bucket then cleans and cools its own data
rules = {"Rules": [
    {"ID": "drop-staging", "Status": "Enabled", "Filter": {"Prefix": "staging/"},
     "Expiration": {"Days": 7}},                          # staging lives one week
    {"ID": "cool-raw", "Status": "Enabled", "Filter": {"Prefix": "raw/"},
     "Transitions": [{"Days": 30, "StorageClass": "STANDARD_IA"},
                     {"Days": 90, "StorageClass": "GLACIER"}]},
    {"ID": "abort-stale-uploads", "Status": "Enabled", "Filter": {"Prefix": ""},
     "AbortIncompleteMultipartUpload": {"DaysAfterInitiation": 3}}]}
s3.put_bucket_lifecycle_configuration(Bucket="harbor-lake",
                                      LifecycleConfiguration=rules)

# read the rules back, the way you would check them after a deployment
stored = s3.get_bucket_lifecycle_configuration(Bucket="harbor-lake")["Rules"]
for r in stored:
    what = ("expire after %s days" % r["Expiration"]["Days"] if "Expiration" in r
            else "move to " + ", ".join(f"{t['StorageClass']} at day {t['Days']}"
                                        for t in r["Transitions"])
            if "Transitions" in r else "abort unfinished uploads after 3 days")
    print(f"{r['ID']:<20} {r.get('Filter', {}).get('Prefix', '') or '(everything)':<14}"
          f" {what}")

# our look alike keeps the rules but never runs them, so the staging files remain
left = sum(len(p["Contents"]) for p in s3.get_paginator("list_objects_v2").paginate(
           Bucket="harbor-lake", Prefix="staging/"))
print("staging objects still there:", left, "(real S3 would remove them by itself)")

# deleting by hand is also cheaper in batches: one request removes up to 1,000 keys
calls = 0
while True:
    page = s3.list_objects_v2(Bucket="harbor-lake", Prefix="staging/")
    if "Contents" not in page:
        break
    s3.delete_objects(Bucket="harbor-lake", Delete={"Objects":
                      [{"Key": o["Key"]} for o in page["Contents"]]})
    calls += 1
print("cleared staging with", calls, "delete requests instead of 2,500")

# %% cell c11
# habit 1: find where the bytes live, by top level prefix, with the monthly price
sizes_by_prefix = {}
for page in s3.get_paginator("list_objects_v2").paginate(Bucket="harbor-lake"):
    for o in page.get("Contents", []):
        top = o["Key"].split("/")[0]
        sizes_by_prefix[top] = sizes_by_prefix.get(top, 0) + o["Size"]
print(f"{'prefix':<14}{'MB':>8}{'$ per month at 50 TB scale':>30}")
total = sum(sizes_by_prefix.values())
for top, size in sorted(sizes_by_prefix.items(), key=lambda kv: -kv[1]):
    share = size / total                                  # share of the whole lake
    scaled = share * 50 * 1024 * classes["Standard"]      # if the lake were 50 TB
    print(f"{top:<14}{size/1e6:>8.1f}{scaled:>30,.2f}")

# habit 2: tag the bucket, so the bill can be split by project
s3.put_bucket_tagging(Bucket="harbor-lake", Tagging={"TagSet": [
    {"Key": "project", "Value": "harbor-data-platform"},
    {"Key": "owner", "Value": "data-team"}]})
tags = s3.get_bucket_tagging(Bucket="harbor-lake")["TagSet"]
print("\ntags:", {t["Key"]: t["Value"] for t in tags})

# habit 3: give the pipeline a role that can do only what it needs
policy = {"Version": "2012-10-17", "Statement": [
    {"Effect": "Allow", "Action": ["s3:GetObject", "s3:ListBucket"],
     "Resource": ["arn:aws:s3:::harbor-lake", "arn:aws:s3:::harbor-lake/raw/*"]},
    {"Effect": "Allow", "Action": ["s3:PutObject"],
     "Resource": "arn:aws:s3:::harbor-lake/lake/*"}]}
for st in policy["Statement"]:                          # summarise each permission
    resource = st["Resource"]
    if isinstance(resource, list):                      # the last entry is the objects
        resource = resource[-1]
    print(st["Effect"], ", ".join(a.replace("s3:", "") for a in st["Action"]), "->",
          resource)

# %% cell c12
# 1. ask the question for another country and month, on the best layout
def hive_for(country, month):
    data = ds.dataset("harbor-lake/lake/orders", filesystem=fs, format="parquet",
                      partitioning="hive")
    t = data.to_table(columns=["status", "amount"],
                      filter=(ds.field("country") == country) &
                             (ds.field("month") == month)).to_pandas()
    return float(t.loc[t["status"] == "completed", "amount"].sum())

r = measure("Germany Feb", lambda: hive_for("Germany", "2025-02"))
print(r["answer"], "dollars with", r["gets"] + r["heads"] + r["lists"], "requests,",
      r["mb"], "MB")

# 2. the cost of keeping 20 TB for a year when 75% is cold, in Glacier Flexible
tb = 1024                                           # gigabytes in a terabyte
all_standard = 20 * tb * classes["Standard"] * 12
split = 12 * tb * (5 * classes["Standard"] + 15 * classes["Glacier Flexible"])
print(f"all Standard ${all_standard:,.0f} a year, split ${split:,.0f} a year")
