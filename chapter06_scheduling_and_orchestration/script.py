# Chapter 6: Scheduling and Orchestration
# Code cells of the chapter, in order. Run this file from anywhere: python script.py
import os, sys, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "shared"))
sys.path.insert(0, HERE)
WORK = os.path.join(HERE, "work")          # everything the chapter writes goes here
os.makedirs(WORK, exist_ok=True)
for _d in ['dags']:      # folders the cells expect next to them
    shutil.copytree(os.path.join(HERE, _d), os.path.join(WORK, _d), dirs_exist_ok=True)
for _f in os.listdir(os.path.join(HERE, "..", "shared")):   # shared helpers, next to the data
    if _f.endswith(".py"):
        shutil.copy(os.path.join(HERE, "..", "shared", _f), os.path.join(WORK, _f))
os.chdir(WORK)

# ---- data for this chapter (generated, not downloaded)
import make_data_ch4   # the data of Chapter 4

# %% cell c01
from croniter import croniter                 # reads cron schedule expressions
from datetime import datetime

# five fields: minute, hour, day of month, month, day of week
schedules = {"0 6 * * *": "every day at 06:00",
             "*/15 * * * *": "every 15 minutes",
             "30 2 * * 1": "every Monday at 02:30"}
start = datetime(2025, 3, 3, 12, 0)           # Monday 3 March 2025, at noon
for expression, meaning in schedules.items():
    runs = croniter(expression, start)        # a stream of run times after the start
    upcoming = [runs.get_next(datetime).strftime("%a %d %b %H:%M") for _ in range(3)]
    print(f"{expression:14s}{meaning}")
    print("   next:", ", ".join(upcoming))

# %% cell c02
import time
from graphlib import TopologicalSorter        # works out a safe order for tasks
from concurrent.futures import ThreadPoolExecutor

def run_dag(tasks, depends_on, retries=0):
    """Run tasks in dependency order. Independent tasks run at the same time."""
    state, begin = {}, time.perf_counter()    # the outcome of each task, and the clock
    def say(name, text):
        print(f"{time.perf_counter() - begin:4.1f}s  {name:18s}{text}")
    def attempt(name):                        # one task, with its retries
        for tries in range(1, retries + 2):
            try:
                tasks[name]()
                return "success"
            except Exception:
                say(name, f"failed (try {tries})")
        return "failed"
    sorter = TopologicalSorter(depends_on)    # the graph: each task and what it needs
    sorter.prepare()
    with ThreadPoolExecutor() as pool:
        while sorter.is_active():
            ready = list(sorter.get_ready())  # every task whose needs are finished
            runnable = [t for t in ready
                        if all(state[d] == "success" for d in depends_on.get(t, ()))]
            for t in ready:
                if t not in runnable:         # an upstream task failed, so do not run
                    state[t] = "skipped"
                    say(t, "skipped (upstream failed)")
            results = pool.map(attempt, runnable)    # run the ready tasks together
            for t, outcome in zip(runnable, results):
                state[t] = outcome
                if outcome == "success":
                    say(t, "success")
            sorter.done(*ready)               # let the next layer become ready
    return state

def step():                                   # a stand in for real work
    time.sleep(0.3)

tasks = {name: step for name in ["extract orders", "extract products",
                                 "extract customers", "transform", "load", "check"]}
depends_on = {"transform": {"extract orders", "extract products", "extract customers"},
              "load": {"transform"}, "check": {"load"}}
state = run_dag(tasks, depends_on)

# %% cell c03
calls = {"products": 0}
def flaky_products():                         # fails once, then works
    calls["products"] += 1
    time.sleep(0.3)
    if calls["products"] == 1:
        raise ConnectionError("supplier service busy")

print("one failure, two tries allowed:")
state = run_dag({**tasks, "extract products": flaky_products}, depends_on, retries=1)

def broken_products():                        # never works
    raise ConnectionError("supplier service down")

print("\nthe supplier service is down:")
state = run_dag({**tasks, "extract products": broken_products}, depends_on, retries=1)
print(state["extract orders"], "|", state["extract products"], "|", state["load"])

# %% cell c04
import os, re, subprocess, sys, duckdb
import flaky_api                              # the supplier service from Chapter 5

flaky_api.start()                             # it runs in this notebook, on port 8766
home = os.getcwd()                            # the project folder
env = {**os.environ, "HARBOR_HOME": home, "AIRFLOW_HOME": home + "/af",
       "AIRFLOW__CORE__LOAD_EXAMPLES": "False",       # no sample DAGs
       "AIRFLOW__CORE__DAGS_FOLDER": home + "/dags"}  # where our DAG file lives
os.makedirs("staging", exist_ok=True)         # the folder tasks hand files through
subprocess.run(["airflow", "db", "migrate"], env=env,      # set up its database once
               capture_output=True)

def run_day(day):                             # run the whole DAG for one date
    done = subprocess.run(["airflow", "dags", "test", "harbor_daily", day],
                          env=env, capture_output=True, text=True)
    task = None
    for line in (done.stdout + done.stderr).splitlines():
        if m := re.search(r"starting task_id=(\w+)", line):
            task = m.group(1)                 # which task is running now
        elif m := re.search(r"new_state=(success|failed|up_for_retry|upstream_\w+)", line):
            print(f"  {task:18s}{m.group(1)}")      # how that task ended
        elif m := re.search(r"rows in \d+ loaded \d+", line):
            print("  check says:", m.group(0))
        elif m := re.search(r"DagRun Finished.*? state=(\w+)", line):
            print("  the run:", m.group(1))

def warehouse_rows():                         # rows in the warehouse right now
    con = duckdb.connect("warehouse.duckdb", read_only=True)
    rows = con.execute("SELECT COUNT(*) FROM fact_orders").fetchall()[0][0]
    con.close()
    return rows

print("run for 2025-03-05")
run_day("2025-03-05")
print("orders in the warehouse:", warehouse_rows())

# %% cell c05
flaky_api.MODE["fail_next"] = 1               # the supplier service fails once
print("run for 2025-03-06, with one failure")
run_day("2025-03-06")
print("orders in the warehouse:", warehouse_rows())

# %% cell c06
flaky_api.MODE["down"] = True                 # now the service is down for good
print("run for 2025-03-07, with the service down")
run_day("2025-03-07")
print("orders in the warehouse:", warehouse_rows())   # same as before this run
flaky_api.MODE["down"] = False                # the service comes back

# %% cell c07
for day in ["2025-03-03", "2025-03-04", "2025-03-05", "2025-03-06", "2025-03-07"]:
    print("backfill", day)
    run_day(day)                              # one run for each missed day
    print("  orders in the warehouse:", warehouse_rows())

print("\nthe run for 2025-03-05 again")
run_day("2025-03-05")                         # a day that was already loaded
print("  orders in the warehouse:", warehouse_rows())
