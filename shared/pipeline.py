# Chapter 4's pipeline functions, saved as a module (companion repo: ch05/pipeline.py)
import os, glob, sqlite3, requests, duckdb
import pandas as pd

def extract_orders(folder):                   # source 1: the daily order files
    frames = []                               # one table for each file
    for path in sorted(glob.glob(folder + "/orders_*.csv")):   # oldest file first
        day = pd.read_csv(path, dtype=str)    # read everything as text, no guessing
        day["source_file"] = os.path.basename(path)   # remember the row's file
        frames.append(day)                    # keep this day's table
    return pd.concat(frames, ignore_index=True)       # stack them into one table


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


def extract_customers(db_path):               # source 3: the shop app's database
    con = sqlite3.connect(db_path)            # open the database file
    query = "SELECT customer_id, country, signup_date FROM customers"
    customers = pd.read_sql(query, con)       # ask for the three columns we need
    con.close()                               # always close the connection when done
    return customers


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
