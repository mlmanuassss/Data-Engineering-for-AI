# Chapter 3: Databases and Data Warehouses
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
import make_orders_ch2   # the half million orders of Chapter 2, as orders.parquet

# %% cell c01
import sqlite3, duckdb, time, os          # SQLite and DuckDB, a clock and file tools
import numpy as np, pandas as pd          # numbers and tables

orders = pd.read_parquet("orders.parquet")   # the half million orders from Chapter 2
print(orders.shape)                       # rows and columns
print(orders["order_date"].min().date(), "to", orders["order_date"].max().date())

def megabytes(path):                      # size of a file, in MB
    return os.path.getsize(path) / 1e6

# %% cell c02
rng = np.random.default_rng(3)            # fixed seed, so everyone gets the same tables
customers = pd.DataFrame({
    "customer_id": np.arange(1001, 51_000),                  # the 49,999 customers
    "segment": rng.choice(["new", "regular", "vip"], 49_999, p=[0.3, 0.6, 0.1]),
    "signup_year": rng.integers(2019, 2025, 49_999),         # the year they joined
})
products = pd.DataFrame({
    "product_id": [f"P{i:03d}" for i in range(1, 41)],       # the 40 products
    "category": rng.choice(["Kitchen", "Lighting", "Bedroom", "Garden", "Storage"], 40),
    "list_price": np.round(rng.uniform(9, 90, 40), 2),       # the shelf price
})
print(len(customers), "customers and", len(products), "products")
print(products.head(3))                   # a look at the products table

# %% cell c03
con = sqlite3.connect("shop.db")          # the live shop database, one file
con.execute("PRAGMA foreign_keys = ON")   # make SQLite enforce foreign keys
con.executescript("""
CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY,      -- no two customers share an id
    segment TEXT NOT NULL,                -- this column may never be empty
    signup_year INTEGER
);
CREATE TABLE products (
    product_id TEXT PRIMARY KEY,          -- the product code
    category TEXT NOT NULL,
    list_price REAL CHECK (list_price > 0)    -- a price must be above zero
);
CREATE TABLE orders (
    order_id INTEGER PRIMARY KEY,         -- the order number
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),   -- must exist
    product_id TEXT NOT NULL REFERENCES products(product_id),         -- must exist
    quantity INTEGER CHECK (quantity > 0),     -- at least one item
    amount REAL CHECK (amount >= 0),           -- money cannot be negative
    order_date TEXT, country TEXT, channel TEXT, status TEXT, note TEXT
);
""")
names = con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")   # list them
print("tables:", [row[0] for row in names])

# %% cell c04
customers.to_sql("customers", con, if_exists="append", index=False)   # fill the tables
products.to_sql("products", con, if_exists="append", index=False)
shop_orders = orders.assign(order_date=orders["order_date"].dt.strftime("%Y-%m-%d"))
shop_orders.to_sql("orders", con, if_exists="append", index=False, chunksize=50_000)
con.commit()                              # make the inserts permanent

for table in ["customers", "products", "orders"]:     # count the rows in each table
    count = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    print(f"{table:10s}{count:>9,} rows")
print("shop.db is", round(megabytes("shop.db"), 1), "MB")

# %% cell c05
db = duckdb.connect("warehouse.duckdb")   # the analysis side: a DuckDB file
# load the orders from the Parquet file, and the two small tables from pandas
db.execute("CREATE OR REPLACE TABLE orders AS SELECT * FROM 'orders.parquet'")
db.execute("CREATE OR REPLACE TABLE customers AS SELECT * FROM customers")
db.execute("CREATE OR REPLACE TABLE products AS SELECT * FROM products")
db.close()                                # close and reopen so the file is complete
db = duckdb.connect("warehouse.duckdb")
print("warehouse.duckdb is", round(megabytes("warehouse.duckdb"), 1), "MB")
print("shop.db is          ", round(megabytes("shop.db"), 1), "MB")
print("orders.parquet is   ", round(megabytes("orders.parquet"), 1), "MB")

# %% cell c06
def average_time(task, repeats):          # average seconds for one run of a task
    start = time.perf_counter()           # start the clock
    for _ in range(repeats):
        task()                            # do the work again and again
    return (time.perf_counter() - start) / repeats

wanted = 1_250_000                        # the order a customer is looking up
lookup = "SELECT * FROM orders WHERE order_id = ?"     # find one order by its number
one_sqlite = lambda: con.execute(lookup, (wanted,)).fetchone()
one_duck = lambda: db.execute(lookup, [wanted]).fetchone()
micro = lambda seconds: round(seconds * 1e6)           # seconds to microseconds
print("find one order, SQLite:", micro(average_time(one_sqlite, 500)), "microseconds")
print("find one order, DuckDB:", micro(average_time(one_duck, 500)), "microseconds")

# %% cell c07
sqlite_sql = """
SELECT country, substr(order_date, 1, 7) AS month,   -- the month, cut from the text
       ROUND(SUM(amount), 2) AS revenue              -- the money added up
FROM orders WHERE status = 'completed'               -- completed orders only
GROUP BY country, month                              -- one row per country and month
"""
# DuckDB stores real dates, so it cuts the month out in a different way
duck_sql = sqlite_sql.replace("substr(order_date, 1, 7)",
                              "strftime(order_date, '%Y-%m')")

sqlite_run = lambda: con.execute(sqlite_sql).fetchall()   # revenue by country, month
duck_run = lambda: db.execute(duck_sql).fetchall()        # the same question, DuckDB
print("monthly revenue, SQLite:", round(average_time(sqlite_run, 3), 2), "seconds")
print("monthly revenue, DuckDB:", round(average_time(duck_run, 3), 2), "seconds")

total_sqlite = sum(row[2] for row in sqlite_run())    # do both give the same answer?
total_duck = sum(row[2] for row in duck_run())
print("grand total, SQLite:", round(total_sqlite, 2), "| DuckDB:", round(total_duck, 2))

# %% cell c08
cols = "INSERT INTO orders (order_id, customer_id, product_id, quantity, amount)"
bad_inserts = {                           # three rows the database should refuse
    "repeat an order number": cols + " VALUES (1000113, 1001, 'P001', 1, 10)",
    "buy zero items":         cols + " VALUES (3000001, 1001, 'P001', 0, 10)",
    "an unknown customer":    cols + " VALUES (3000002, 999, 'P001', 1, 10)",
}
for name, sql in bad_inserts.items():     # try each one in turn
    try:
        con.execute(sql)                  # the database checks every rule here
        print(name, "-> accepted")
    except sqlite3.IntegrityError as error:
        print(f"{name:24s}-> refused: {error}")    # say which rule was broken

# %% cell c09
con.execute("CREATE TABLE stock (product_id TEXT PRIMARY KEY, "
            "in_stock INTEGER CHECK (in_stock >= 0))")    # never below zero
con.execute("INSERT INTO stock VALUES ('P001', 2)")       # two kettles on the shelf

def place_order(order_id, quantity):      # an order must do two things together
    with con:                             # one transaction: all of it, or none
        con.execute(cols + " VALUES (?, 1001, 'P001', ?, 10)", (order_id, quantity))
        con.execute("UPDATE stock SET in_stock = in_stock - ? "
                    "WHERE product_id = 'P001'", (quantity,))   # take them off

for order_id, quantity in [(3000010, 1), (3000011, 5)]:   # one fits, one does not
    try:
        place_order(order_id, quantity)   # try to place it
        print("order", order_id, "placed")
    except sqlite3.IntegrityError as error:
        print("order", order_id, "refused:", error)       # the stock rule said no

print("stock left:", con.execute("SELECT in_stock FROM stock").fetchone()[0])
new = "SELECT count(*) FROM orders WHERE order_id >= 3000010"
print("new orders saved:", con.execute(new).fetchone()[0])   # the refused one is gone

# %% cell c10
star_sql = """
SELECT p.category, c.segment, ROUND(SUM(o.amount)) AS revenue   -- facts and labels
FROM orders o                                          -- the fact table
JOIN customers c ON o.customer_id = c.customer_id      -- who bought
JOIN products p ON o.product_id = p.product_id         -- what was bought
WHERE o.status = 'completed'
GROUP BY p.category, c.segment ORDER BY revenue DESC LIMIT 5
"""
print(db.execute(star_sql).df())          # run it and show the top five rows
star_run = lambda: db.execute(star_sql).fetchall()     # time the same query
print("seconds:", round(average_time(star_run, 3), 2))

# %% cell c11
# DuckDB can also question a Parquet file directly, with no loading step at all
print(duckdb.sql("""
    SELECT status, COUNT(*) AS orders, ROUND(AVG(amount), 2) AS average_amount
    FROM 'orders.parquet' GROUP BY status ORDER BY orders DESC
""").df())
