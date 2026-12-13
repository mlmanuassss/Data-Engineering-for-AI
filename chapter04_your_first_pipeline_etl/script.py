# Chapter 4: Your First Pipeline: Extract, Transform, Load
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

# ---- data for this chapter (generated, not downloaded)
import make_data_ch4   # five daily order files and the shop app database

# %% cell c01
import os, glob, sqlite3, requests, duckdb    # files, a database, web requests, DuckDB
import pandas as pd                           # tables

def extract_orders(folder):                   # source 1: the daily order files
    frames = []                               # one table for each file
    for path in sorted(glob.glob(folder + "/orders_*.csv")):   # oldest file first
        day = pd.read_csv(path, dtype=str)    # read everything as text, no guessing
        day["source_file"] = os.path.basename(path)   # remember the row's file
        frames.append(day)                    # keep this day's table
    return pd.concat(frames, ignore_index=True)       # stack them into one table

raw_orders = extract_orders("exports")        # run the extract step
print(raw_orders.shape)                       # rows and columns
print(raw_orders.groupby("source_file").size())   # rows in each file

# %% cell c02
import fake_catalogue_api                     # the stand in service from the folder
fake_catalogue_api.start()                    # start it in the background on port 8765

def extract_products(base_url):               # source 2: the supplier's product service
    rows, page = [], 1                        # collected rows, and the page to ask for
    while page:                               # keep going until there is no next page
        reply = requests.get(base_url + "/products",
                             params={"page": page, "per_page": 10}, timeout=10)
        reply.raise_for_status()              # stop at once on an error reply
        body = reply.json()                   # the reply, as lists and dictionaries
        rows.extend(body["items"])            # keep this page's products
        page = body["next_page"]              # the next page number, or None at the end
    return pd.json_normalize(rows)            # flatten the nested supplier record

raw_products = extract_products("http://127.0.0.1:8765")
print(raw_products.shape)                     # rows and columns
print(raw_products.head(3))                   # the first three products

# %% cell c03
def extract_customers(db_path):               # source 3: the shop app's database
    con = sqlite3.connect(db_path)            # open the database file
    query = "SELECT customer_id, country, signup_date FROM customers"
    customers = pd.read_sql(query, con)       # ask for the three columns we need
    con.close()                               # always close the connection when done
    return customers

raw_customers = extract_customers("shop_app.db")
print(raw_customers.shape)                    # rows and columns
print(raw_orders["status"].value_counts())   # how the status column is spelled

# %% cell c04
# a quick survey of the untidy habits in the raw orders, before changing anything
print("blank customer ids:", raw_orders["customer_id"].isna().sum())     # guest orders
print("blank quantities:  ", raw_orders["quantity"].isna().sum())        # missing
amounts = pd.to_numeric(raw_orders["amount"])      # turn the text amounts into numbers
print("amounts of zero or less:", (amounts <= 0).sum())                  # impossible
known = set(raw_products["product_id"])            # the supplier's codes
print("unknown product codes:", (~raw_orders["product_id"].isin(known)).sum())
print("order numbers seen more than once:", raw_orders["order_id"].duplicated().sum())

# %% cell c05
def clean_orders(raw, known_products):
    orders = raw.copy()                       # never change the raw table itself
    orders["status"] = orders["status"].str.strip().str.lower()   # one spelling each
    orders["order_id"] = pd.to_numeric(orders["order_id"])    # text to whole numbers
    orders["customer_id"] = pd.to_numeric(orders["customer_id"]).astype("Int64")
    orders["quantity"] = pd.to_numeric(orders["quantity"]).astype("Int64")
    orders["amount"] = pd.to_numeric(orders["amount"])        # text to decimal numbers
    orders["order_date"] = pd.to_datetime(orders["order_date"])   # text to real dates

    rows_in = len(orders)                     # count before anything is removed
    # an edited order is exported again in a later file, so keep the newest copy
    orders = orders.sort_values("source_file").drop_duplicates("order_id", keep="last")
    duplicates = rows_in - len(orders)        # how many older copies were dropped

    # give each untrustworthy row a reason, instead of silently throwing it away
    reason = pd.Series("", index=orders.index)
    reason[orders["quantity"].isna()] = "missing quantity"
    reason[orders["amount"] <= 0] = "impossible amount"
    reason[~orders["product_id"].isin(known_products)] = "unknown product"

    rejects = orders[reason != ""].assign(reject_reason=reason[reason != ""])
    clean = orders[reason == ""].drop(columns="source_file")  # the rows we can trust
    stats = {"rows in": rows_in, "duplicates removed": duplicates,
             "rejected": len(rejects), "clean": len(clean)}
    return clean, rejects, stats

clean, rejects, stats = clean_orders(raw_orders, known)    # run the transform step
print("counts:", stats)                        # the four counts
print(rejects["reject_reason"].value_counts())    # why rows were rejected

# %% cell c06
def clean_products(raw):
    products = raw.rename(columns={"supplier.name": "supplier_name",
                                   "supplier.country": "supplier_country"})
    assert products["product_id"].is_unique   # stop the run if a code repeats
    return products

def clean_customers(raw):
    customers = raw.copy()                    # never change the raw table itself
    customers["signup_date"] = pd.to_datetime(customers["signup_date"])   # real dates
    assert customers["customer_id"].is_unique # stop the run if an id repeats
    return customers

products = clean_products(raw_products)       # transform the other two sources
customers = clean_customers(raw_customers)
print("product columns:", list(products.columns[3:]))   # supplier: two new columns
print(clean.dtypes)                           # the clean orders now have real types

# %% cell c07
import time                                   # a clock, for timing the whole run

def load(db_path, tables):                    # tables: a name and a pandas table each
    con = duckdb.connect(db_path)             # the warehouse, a DuckDB file
    for name, frame in tables.items():        # write each table in turn
        con.register("incoming", frame)       # let DuckDB see this pandas table
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM incoming")
        con.unregister("incoming")            # forget it again
    con.close()                               # close the warehouse file

load("warehouse.duckdb", {"fact_orders": clean, "dim_products": products,
                          "dim_customers": customers, "rejected_orders": rejects})
con = duckdb.connect("warehouse.duckdb")      # open it again, the way a user would
for table in ["fact_orders", "dim_products", "dim_customers", "rejected_orders"]:
    count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]   # count rows
    print(f"{table:16s}{count:>6,} rows")

# %% cell c08
query = """
SELECT p.category, COUNT(*) AS orders, ROUND(SUM(o.amount), 2) AS revenue
FROM fact_orders o JOIN dim_products p ON o.product_id = p.product_id
WHERE o.status = 'completed'                 -- only completed orders earn revenue
GROUP BY p.category ORDER BY revenue DESC
"""
print(con.execute(query).df())                # the first report the warehouse can serve

# %% cell c09
def run_pipeline(orders_folder, api_url, shop_db, warehouse_db):
    start = time.perf_counter()               # start the clock
    raw_o = extract_orders(orders_folder)     # step 1: extract from the three sources
    raw_p = extract_products(api_url)
    raw_c = extract_customers(shop_db)
    prods = clean_products(raw_p)             # step 2: transform each source
    custs = clean_customers(raw_c)
    orders, bad, stats = clean_orders(raw_o, set(prods["product_id"]))
    load(warehouse_db, {"fact_orders": orders, "dim_products": prods,    # step 3: load
                        "dim_customers": custs, "rejected_orders": bad})
    stats["seconds"] = round(time.perf_counter() - start, 2)     # how long it all took
    return stats

stats = run_pipeline("exports", "http://127.0.0.1:8765",
                     "shop_app.db", "warehouse.duckdb")
for name, value in stats.items():             # print the run summary
    print(f"{name:20s}{value}")
accounted = stats["duplicates removed"] + stats["rejected"] + stats["clean"]
assert accounted == stats["rows in"]          # every row must be accounted for
print("every row is accounted for")

# %% cell c10
con.close()                                   # release the warehouse file first
con = duckdb.connect("warehouse.duckdb")      # reopen it
# ELT: load the raw text as it is, and do the transform inside the warehouse
con.execute("CREATE OR REPLACE TABLE raw_orders AS SELECT * FROM raw_orders")
con.execute("""
CREATE OR REPLACE TABLE orders_elt AS
SELECT CAST(order_id AS BIGINT) AS order_id,
       TRY_CAST(customer_id AS INTEGER) AS customer_id,    -- blank becomes NULL
       product_id,
       TRY_CAST(quantity AS INTEGER) AS quantity,
       CAST(amount AS DOUBLE) AS amount,
       CAST(order_date AS DATE) AS order_date,
       LOWER(TRIM(status)) AS status                       -- one spelling each
FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id
                                   ORDER BY source_file DESC) AS newest
      FROM raw_orders)                                     -- number the copies
WHERE newest = 1                                           -- keep the newest copy
  AND quantity IS NOT NULL AND CAST(amount AS DOUBLE) > 0  -- drop untrustworthy rows
  AND product_id IN (SELECT product_id FROM dim_products)
""")
check = "SELECT COUNT(*), ROUND(SUM(amount), 2) FROM"
print("ETL result:", con.execute(check + " fact_orders").fetchone())   # from Python
print("ELT result:", con.execute(check + " orders_elt").fetchone())    # from SQL
