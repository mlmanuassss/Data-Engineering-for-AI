# Chapter 7: Data Quality as Automated Tests
# Code cells of the chapter, in order. Run this file from anywhere: python script.py
import os, sys, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
sys.path.insert(0, HERE)
WORK = os.path.join(HERE, "work")          # everything the chapter writes goes here
os.makedirs(WORK, exist_ok=True)
for _d in ['dags', 'tests']:      # folders the cells expect next to them
    shutil.copytree(os.path.join(HERE, _d), os.path.join(WORK, _d), dirs_exist_ok=True)
for _f in os.listdir(os.path.join(HERE, "..", "shared")):   # shared helpers, next to the data
    if _f.endswith(".py"):
        shutil.copy(os.path.join(HERE, "..", "shared", _f), os.path.join(WORK, _f))
os.chdir(WORK)

# ---- data for this chapter (generated, not downloaded)
import make_data_ch4   # the data of Chapter 4
exec(open(os.path.join(HERE, 'make_bad_days.py')).read())   # six more daily files

# %% cell c01
from pipeline import *                        # Chapter 4 and 5's functions
from quality import *                         # the checks of this chapter
import flaky_api, glob, os, shutil

flaky_api.start()                             # the supplier service, on port 8766
URL = "http://127.0.0.1:8766"
products = clean_products(extract_products(URL))
customers = clean_customers(extract_customers("shop_app.db"))
known_products = set(products["product_id"])  # what "exists" means for the checks
known_customers = set(customers["customer_id"])

# the warehouse as it stood after Chapter 6: five days, 1,932 orders
raw_all = extract_orders("exports")
clean_all, rejects, stats = clean_orders(raw_all, known_products)
con = duckdb.connect("warehouse.duckdb")
con.execute("CREATE OR REPLACE TABLE fact_orders AS SELECT * FROM clean_all")

# what a normal day looks like: one line for each day we have already loaded
con.execute("""CREATE OR REPLACE TABLE quality_history
               (day VARCHAR, raw_rows INTEGER, mean_amount DOUBLE)""")
for path in sorted(glob.glob("exports/orders_*.csv")):
    day = os.path.basename(path)[7:17]        # the date in the file name
    raw = pd.read_csv(path, dtype=str)
    clean, bad, stats = clean_orders(raw.assign(source_file=day), known_products)
    con.execute("INSERT INTO quality_history VALUES (?, ?, ?)",
                [day, len(raw), round(float(clean["amount"].mean()), 2)])
print(con.execute("SELECT * FROM quality_history ORDER BY day").df())

# %% cell c02
def history(column):                          # the last seven recorded days
    query = f"SELECT {column} FROM quality_history ORDER BY day DESC LIMIT 7"
    return [row[0] for row in con.execute(query).fetchall()]

def daily_checks(day, folder):                # every check for one day's file
    raw = pd.read_csv(f"{folder}/orders_{day}.csv", dtype=str)
    results = check_raw(raw, day, history("raw_rows"))
    if not results[0]["passed"]:              # without the columns we cannot go on
        return raw, None, results
    clean, bad, stats = clean_orders(raw.assign(source_file=day), known_products)
    results += check_clean(clean, day, known_customers, known_products,
                           history("mean_amount"))
    return raw, clean, results

raw, clean, results = daily_checks("2025-03-09", "exports_new")
print(pd.DataFrame(results)[["check", "passed", "detail"]].to_string(index=False))

# %% cell c03
for day in ["2025-03-10", "2025-03-11", "2025-03-12", "2025-03-13", "2025-03-14"]:
    raw, clean, results = daily_checks(day, "exports_new")
    print(day)
    for r in results:
        if not r["passed"]:                   # show only the checks that failed
            print(f"   {r['level']:5s} {r['check']}: {r['detail']}")

# %% cell c04
for day in ["2025-03-09", "2025-03-10", "2025-03-14"]:
    raw, clean, results = daily_checks(day, "exports_new")
    try:
        gate(results)                         # raises an error if the day must stop
        print(day, "-> the run continues")
    except ValueError as error:
        print(day, "->", str(error)[:70] + "...")

# %% cell c05
import subprocess, sys, re

def run_tests(folder):                        # test the pipeline.py found in folder
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rf", "--tb=short",
                           "-p", "no:cacheprovider", os.path.abspath("tests")],
                          cwd=folder, capture_output=True, text=True)
    for line in done.stdout.strip().splitlines():
        keep = line.startswith(("FAILED", "E  ")) or " passed" in line
        keep = keep or " failed" in line
        if keep and line.strip() != "E":
            print(re.sub(r"\S+/tests/", "tests/", line)[:100])

print("the real pipeline.py:")
run_tests(".")

# a copy with one small mistake: keep the FIRST copy of a repeated order
os.makedirs("buggy", exist_ok=True)
source = open("pipeline.py").read()
open("buggy/pipeline.py", "w").write(source.replace('keep="last"', 'keep="first"'))
print("\nthe copy with the mistake:")
print(run_tests("buggy"))

# %% cell c06
import re, subprocess, textwrap
env = {**os.environ, "HARBOR_HOME": os.getcwd(), "AIRFLOW_HOME": os.getcwd() + "/af",
       "AIRFLOW__CORE__LOAD_EXAMPLES": "False",
       "AIRFLOW__CORE__DAGS_FOLDER": os.getcwd() + "/dags"}
os.makedirs("staging", exist_ok=True)
subprocess.run(["airflow", "db", "migrate"], env=env, capture_output=True)
for path in glob.glob("exports_new/*.csv"):   # the six new daily files arrive
    shutil.copy(path, "exports")

def run_day(day):                             # run the checked DAG for one date
    done = subprocess.run(["airflow", "dags", "test", "harbor_checked", day],
                          env=env, capture_output=True, text=True)
    task = None
    for line in (done.stdout + done.stderr).splitlines():
        if m := re.search(r"starting task_id=(\w+)", line):
            task = m.group(1)
        elif m := re.search(r"new_state=(success|failed|up_for_retry)", line):
            print(f"  {task:18s}{m.group(1)}")
        elif m := re.search(r"^(warn|error): (.*)", line):
            print("  " + m.group(0)[:84])
        elif m := re.search(r"ValueError: (data quality.*)", line):
            print(textwrap.fill(m.group(1), 84, initial_indent="  ",
                                subsequent_indent="    "))

def orders_loaded():                          # rows in the warehouse right now
    con2 = duckdb.connect("warehouse.duckdb", read_only=True)
    n = con2.execute("SELECT COUNT(*) FROM fact_orders").fetchall()[0][0]
    con2.close()
    return n

con.close()                                   # free the warehouse file for Airflow
for day in ["2025-03-09", "2025-03-10", "2025-03-13", "2025-03-14"]:
    print(day)
    run_day(day)
    print("  orders in the warehouse:", orders_loaded())
