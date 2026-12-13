# Chapter 5: Making Pipelines Reliable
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
import make_data_ch4   # the data of Chapter 4
os.makedirs('exports_later', exist_ok=True)
exec(open(os.path.join(HERE, 'make_day8.py')).read())   # the file for 8 March

# %% cell c01
from pipeline import *                        # Chapter 4's extract and clean code
import flaky_api                              # the supplier service, that can misbehave
import time, random, shutil                    # waiting, random numbers, copying files

flaky_api.start()                             # start it in the background on port 8766
URL = "http://127.0.0.1:8766"
flaky_api.MODE["fail_next"] = 2               # the next two requests get a 503 reply

try:
    extract_products(URL)                     # Chapter 4's version has no retries
except requests.HTTPError as error:
    print("pipeline stopped:", error.response.status_code, error.response.reason)

# %% cell c02
RETRY_STATUS = {429, 500, 502, 503, 504}      # replies that mean "try again later"

def get_with_retry(url, params=None, tries=5, wait=0.1, timeout=2):
    for attempt in range(1, tries + 1):       # try up to this many times
        try:
            reply = requests.get(url, params=params, timeout=timeout)
            if reply.status_code not in RETRY_STATUS:
                reply.raise_for_status()      # a 404 raises here, and is not retried
                return reply                  # success, hand the reply back
            problem = f"status {reply.status_code}"
        except (requests.Timeout, requests.ConnectionError):
            problem = "timeout or no connection"
        if attempt == tries:                  # out of tries: stop clearly
            raise RuntimeError(f"gave up after {tries} tries: {problem}")
        # wait twice as long each time, plus a random nudge
        pause = wait * 2 ** (attempt - 1) * random.uniform(0.5, 1.5)
        print(f"attempt {attempt} failed ({problem}), waiting {pause:.2f} s")
        time.sleep(pause)

def extract_products_safe(base_url):          # Chapter 4's extract, now with retries
    rows, page = [], 1
    while page:
        reply = get_with_retry(base_url + "/products",
                               {"page": page, "per_page": 10})
        body = reply.json()
        rows.extend(body["items"])
        page = body["next_page"]
    return pd.json_normalize(rows)

random.seed(5)                                # so the book's waits can be repeated
flaky_api.MODE["fail_next"] = 2               # two failures again
raw_products = extract_products_safe(URL)
print("products:", raw_products.shape)        # it worked in the end

# %% cell c03
flaky_api.MODE["calls"] = 0                   # count the requests from here on
try:
    get_with_retry(URL + "/orders")           # an address the service does not have
except requests.HTTPError as error:
    n = flaky_api.MODE["calls"]               # how many requests were made
    print("error", error.response.status_code, "after", n, "request")

flaky_api.MODE["down"] = True                 # now the service stays down
flaky_api.MODE["calls"] = 0
try:
    extract_products_safe(URL)
except RuntimeError as error:
    print(error)                              # a clear message, not a stack of noise
print("requests made:", flaky_api.MODE["calls"])
flaky_api.MODE["down"] = False                # the service recovers

# %% cell c04
flaky_api.MODE["delay_next"] = 1.0            # the next reply takes a full second
start = time.perf_counter()
reply = get_with_retry(URL + "/products", {"page": 1, "per_page": 10}, timeout=0.3)
print(len(reply.json()["items"]), "products after waiting out a slow reply")
took = time.perf_counter() - start           # how long it all took
print(f"took {took:.1f} s instead of hanging for as long as the service likes")

# %% cell c05
prods = clean_products(raw_products)          # the transform steps from Chapter 4
raw = extract_orders("exports")
clean, rejects, stats = clean_orders(raw, set(prods["product_id"]))

con = duckdb.connect("warehouse.duckdb")      # the warehouse file
con.execute("CREATE OR REPLACE TABLE fact_orders AS SELECT * FROM clean LIMIT 0")

def total():                                  # rows and revenue now in the table
    query = "SELECT COUNT(*), ROUND(SUM(amount), 2) FROM fact_orders"
    return con.execute(query).fetchall()[0]

def load_append(frame):                       # the simplest loader: just add the rows
    con.register("incoming", frame)
    con.execute("INSERT INTO fact_orders SELECT * FROM incoming")
    con.unregister("incoming")

load_append(clean)                            # the nightly run
print("after run 1:", total())
load_append(clean)                            # the same run again, after a restart
print("after run 2:", total())

# %% cell c06
def load_orders(con, frame):                  # a loader that is safe to repeat
    con.register("incoming", frame)
    con.execute("BEGIN")                      # all or nothing from here
    try:
        # remove any earlier copy of these orders, then add the new copies
        con.execute("DELETE FROM fact_orders "
                    "WHERE order_id IN (SELECT order_id FROM incoming)")
        con.execute("INSERT INTO fact_orders SELECT * FROM incoming")
        con.execute("COMMIT")                 # make both changes permanent together
    except Exception:
        con.execute("ROLLBACK")               # undo the half finished work
        raise                                 # and still report the error
    finally:
        con.unregister("incoming")
    return len(frame)

con.execute("DELETE FROM fact_orders")        # start again from an empty table
for run in (1, 2, 3):                         # the same run, three times
    load_orders(con, clean)
    print(f"after run {run}:", total())

broken = clean.head(5).drop(columns="status") # a load that fails half way through
try:
    load_orders(con, broken)
except Exception as error:
    print("load failed:", type(error).__name__)
print("table afterwards:", total())           # nothing was lost, nothing was doubled

# %% cell c07
import datetime                               # for the time of each log line

con.execute("""CREATE TABLE IF NOT EXISTS run_log (
    run_id VARCHAR, step VARCHAR, status VARCHAR, rows_out INTEGER,
    seconds DOUBLE, note VARCHAR, logged_at TIMESTAMP)""")
con.execute("CREATE TABLE IF NOT EXISTS processed_files (file_name VARCHAR)")

def run_step(run_id, name, function):         # run one step and log what happened
    start = time.perf_counter()
    try:
        result, status, note = function(), "ok", ""
    except Exception as error:                # record the failure, then stop the run
        result, status = None, "failed"
        note = f"{type(error).__name__}: {error}"[:60]
    rows = len(result) if isinstance(result, pd.DataFrame) else result
    rows = rows if isinstance(rows, int) else None       # keep whole numbers only
    con.execute("INSERT INTO run_log VALUES (?, ?, ?, ?, ?, ?, ?)",
                [run_id, name, status, rows, round(time.perf_counter() - start, 2),
                 note, datetime.datetime.now()])
    if status == "failed":
        raise RuntimeError(f"step '{name}' failed")
    return result

def load_table(name, frame):                  # small tables are replaced each run
    con.register("incoming", frame)
    con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM incoming")
    con.unregister("incoming")
    return frame

def run_pipeline(run_id, get_orders, api_url, shop_db):
    raw_o = run_step(run_id, "extract orders", get_orders)
    if raw_o.empty:                           # nothing new, so there is nothing to do
        return "nothing new"
    raw_p = run_step(run_id, "extract products", lambda: extract_products_safe(api_url))
    raw_c = run_step(run_id, "extract customers", lambda: extract_customers(shop_db))
    prods = run_step(run_id, "transform products", lambda: clean_products(raw_p))
    custs = run_step(run_id, "transform customers", lambda: clean_customers(raw_c))
    clean, bad, stats = clean_orders(raw_o, set(prods["product_id"]))
    run_step(run_id, "transform orders", lambda: clean)
    run_step(run_id, "load products", lambda: load_table("dim_products", prods))
    run_step(run_id, "load customers", lambda: load_table("dim_customers", custs))
    run_step(run_id, "load orders", lambda: load_orders(con, clean))
    for name in raw_o["source_file"].unique():     # only now mark the files as done
        con.execute("INSERT INTO processed_files VALUES (?)", [name])
    return stats

def show_log(run_id):                         # print one run's log lines
    log = con.execute("SELECT step, status, rows_out, note FROM run_log "
                      "WHERE run_id = ? ORDER BY logged_at", [run_id]).df()
    print(log.to_string(index=False))

flaky_api.MODE["down"] = True                 # run 1: the supplier service is down
try:
    run_pipeline("run 1", lambda: extract_orders("exports"), URL, "shop_app.db")
except RuntimeError as error:
    print("RUN STOPPED:", error)
show_log("run 1")
print("orders in the warehouse still:", total())     # yesterday's data is untouched

flaky_api.MODE["down"] = False                # run 2: the service is back
run_pipeline("run 2", lambda: extract_orders("exports"), URL, "shop_app.db")
show_log("run 2")
print("orders in the warehouse:", total())

# %% cell c08
def extract_new_orders(folder):               # read only the files not yet processed
    rows = con.execute("SELECT file_name FROM processed_files").fetchall()
    done = {row[0] for row in rows}         # names of files already loaded
    frames = []
    for path in sorted(glob.glob(folder + "/orders_*.csv")):
        if os.path.basename(path) in done:    # this file was loaded by an earlier run
            continue
        day = pd.read_csv(path, dtype=str)
        day["source_file"] = os.path.basename(path)
        frames.append(day)
    if not frames:                            # no new files at all
        return pd.DataFrame(columns=["source_file"])
    return pd.concat(frames, ignore_index=True)

def returned():                               # how many orders are marked returned
    query = "SELECT COUNT(*) FROM fact_orders WHERE status = 'returned'"
    return con.execute(query).fetchall()[0][0]

print("before: orders", total()[0], "returned", returned())
print(run_pipeline("run 3", lambda: extract_new_orders("exports"), URL, "shop_app.db"))

shutil.copy("exports_later/orders_2025-03-08.csv", "exports")   # 8 March arrives
print(run_pipeline("run 4", lambda: extract_new_orders("exports"), URL, "shop_app.db"))
print("after:  orders", total()[0], "returned", returned())
print(run_pipeline("run 5", lambda: extract_new_orders("exports"), URL, "shop_app.db"))
