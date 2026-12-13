# Chapter 2: Files and Formats That Scale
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
import pandas as pd, io    # pandas, plus io so that text can stand in for a file

# a tiny CSV file, written out as text so that you can see every character
text = """product_code,name,price,added
00123,"Kettle, 1.5 litre",24.99,03/04/2025
00124,Lamp,18.50,2025-04-03
00125,Cutting board,,2025-04-05"""
products = pd.read_csv(io.StringIO(text))   # read it the way you always do
print(products)                       # look at the table
print(products.dtypes)                # look at the type pandas chose for each column

# %% cell c02
# the same file, with the types spelled out instead of guessed
products = pd.read_csv(
    io.StringIO(text),
    dtype={"product_code": str},      # a code is a label, so keep it as text
    parse_dates=["added"],            # turn the added column into real dates
    date_format="mixed",              # allow more than one date layout
)
print(products)                       # look at the table again
print(products.dtypes)                # and at the types

# %% cell c03
import numpy as np                    # numbers and random data

rng = np.random.default_rng(7)        # fixed seed so every reader gets the same data
n = 500_000                           # half a million order lines
days = pd.date_range("2024-01-01", "2025-06-30")   # 547 days of trading
orders = pd.DataFrame({
    "order_id": np.arange(1_000_001, 1_000_001 + n),          # a running number
    "customer_id": rng.integers(1001, 51_000, n),             # 50,000 customers
    "product_id": rng.choice([f"P{i:03d}" for i in range(1, 41)], n),   # 40 products
    "quantity": rng.integers(1, 5, n),                         # 1 to 4 items
    "amount": np.round(rng.uniform(5, 250, n), 2),             # money, in dollars
    "order_date": rng.choice(days, n),                         # a day for each order
    "country": rng.choice(["Canada", "Germany", "Brazil", "Japan", "Kenya",
                           "Spain", "Australia"], n),          # 7 countries
    "channel": rng.choice(["web", "mobile app", "marketplace"], n),   # where from
    "status": rng.choice(["completed", "returned", "cancelled"], n,
                         p=[0.88, 0.08, 0.04]),                # mostly completed
    "note": rng.choice(["", "gift wrap", "leave at door", "call before delivery"], n),
})
orders = orders.sort_values(["order_date", "order_id"]).reset_index(drop=True)  # by day
print(orders.shape)                   # rows and columns
show = ["order_id", "customer_id", "amount", "order_date", "status"]   # a few columns
print(orders[show].head(3))           # the first three rows

# %% cell c04
import os, time                       # file sizes, and a clock for timing

def megabytes(path):                  # size of a file or a folder, in MB
    if os.path.isfile(path):
        return os.path.getsize(path) / 1e6
    return sum(os.path.getsize(os.path.join(d, f))
               for d, _, files in os.walk(path) for f in files) / 1e6

def best_time(task, repeats=3):       # run a task a few times and keep the fastest
    times = []
    for _ in range(repeats):
        start = time.perf_counter()   # start the clock
        task()                        # do the work
        times.append(time.perf_counter() - start)   # stop the clock
    return min(times)

orders.to_csv("orders.csv", index=False)           # save as CSV
print("CSV file:", round(megabytes("orders.csv"), 1), "MB")

# %% cell c05
# one order as a website or app would send it: a record that holds a list of items
order = {
    "order_id": 1000113,
    "customer": {"id": 20079, "country": "Brazil"},
    "items": [{"product": "P033", "qty": 1, "price": 157.52},
              {"product": "P017", "qty": 2, "price": 31.20}],
}
# one row per item, carrying the order id and the customer's country along
flat = pd.json_normalize(order, record_path="items",
                         meta=["order_id", ["customer", "country"]])
print(flat)

# %% cell c06
# the same table as JSON Lines: one JSON record per line, with every field named
orders.to_json("orders.jsonl", orient="records", lines=True, date_format="iso")
with open("orders.jsonl") as f:       # peek at the first line of the file
    first = f.readline().split(",")   # split the line at its commas
    print("line 1:", ",".join(first[:4]) + ", ...")   # show the first four fields
print("JSON Lines file:", round(megabytes("orders.jsonl"), 1), "MB")

# %% cell c07
orders.to_parquet("orders.parquet")   # the same table as a Parquet file
print("Parquet file:", round(megabytes("orders.parquet"), 1), "MB")

# %% cell c08
cols = ["order_date", "amount"]       # a typical question needs only two columns

results = {                           # time every way of reading the data
    "CSV, all columns":     best_time(lambda: pd.read_csv("orders.csv")),
    "CSV, two columns":     best_time(lambda: pd.read_csv("orders.csv", usecols=cols)),
    "JSON Lines, all":      best_time(lambda: pd.read_json("orders.jsonl", lines=True)),
    "Parquet, all columns": best_time(lambda: pd.read_parquet("orders.parquet")),
    "Parquet, two columns": best_time(
        lambda: pd.read_parquet("orders.parquet", columns=cols)),
}
for name, seconds in results.items():    # print the results, fastest last
    print(f"{name:22s}{seconds:6.2f} seconds")

# %% cell c09
import pyarrow.parquet as pq          # the library that reads and writes Parquet

pf = pq.ParquetFile("orders.parquet")  # open the file without loading the data
for field in pf.schema_arrow:         # the column names and their types
    print(field.name, "->", field.type)
print("row groups:", pf.metadata.num_row_groups)   # the file is cut into row groups
col = pf.metadata.row_group(0).column(4)   # look inside the first group, at "amount"
print("column:", col.path_in_schema, "| codec:", col.compression)   # how it is squeezed
print("min and max stored:", col.statistics.min, col.statistics.max)   # a free summary

# %% cell c10
back = pd.read_parquet("orders.parquet")     # read the Parquet file again
print(back.dtypes)                    # the types came back exactly as they went in
print(back["order_date"].min(), "to", back["order_date"].max())   # real dates, not text

# %% cell c11
for codec in ["none", "snappy", "gzip", "zstd"]:    # four ways to squeeze
    path = f"orders_{codec}.parquet"                # one file name per codec
    orders.to_parquet(path, compression=codec)      # write with that codec
    print(f"Parquet, {codec:7s}", round(megabytes(path), 1), "MB")   # and measure it

orders.to_csv("orders.csv.gz", index=False)         # CSV squeezed with gzip
print("CSV with gzip   ", round(megabytes("orders.csv.gz"), 1), "MB")

# %% cell c12
orders["order_month"] = orders["order_date"].dt.strftime("%Y-%m")   # e.g. 2025-03
orders["day"] = orders["order_date"].dt.strftime("%Y-%m-%d")        # e.g. 2025-03-14

# one folder per month, and one folder per day, to compare
orders.to_parquet("by_month", partition_cols=["order_month"])
orders.to_parquet("by_day", partition_cols=["day"])

for folder in ["by_month", "by_day"]:     # count the files and add up their sizes
    files = [f for _, _, fs in os.walk(folder) for f in fs]
    print(f"{folder}: {len(files)} files, {megabytes(folder):.1f} MB in total")
print(sorted(os.listdir("by_month"))[:3])  # the folders are named after their values

# %% cell c13
march = [("order_month", "=", "2025-03")]    # we only want the orders of March 2025
one_day = [("day", "=", "2025-03-14")]       # or one single day

def read_part(folder, rule):          # read only the folders that can match the rule
    return pd.read_parquet(folder, filters=rule)

whole = best_time(lambda: pd.read_parquet("orders.parquet"))   # one big file
month = best_time(lambda: read_part("by_month", march))        # one month folder
day = best_time(lambda: read_part("by_day", one_day))          # one day folder
print("whole table:        ", round(whole, 2), "seconds")
print("one month, by_month:", round(month, 2), "seconds")
print("one day, by_day:    ", round(day, 3), "seconds")
print("rows in March:", len(read_part("by_month", march)))     # check we got March only
