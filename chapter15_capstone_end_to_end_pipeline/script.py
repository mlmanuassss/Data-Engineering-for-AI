# Chapter 15: Capstone: An End to End AI Data Pipeline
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
import os, time, json, shutil, hashlib
import numpy as np
import pandas as pd
import duckdb
import make_history, make_docs                         # data and help centre generators
import quality as q                                    # the checks of Chapter 7
import docpipe as dp                                   # the document pipeline of Ch. 12

# the shop's order history, written as one messy CSV for each day (the real shop would
# simply have these files); the generator is the one from Chapter 11
history = make_history.build()
files = make_history.write_exports("exports", history)
make_docs.write_all("docs")                            # the help centre files of Ch. 12
print(len(files), "daily files,", files[0], "to", files[-1])
lines = sum(len(pd.read_csv(f"exports/{f}")) for f in files)
print(f"{lines:,} lines in all, {history['customer_id'].nunique():,} customers")
print(len(os.listdir("docs")), "help centre files")
print()
print("".join(open("exports/orders_2025-05-16.csv").readlines()[:6]))

# %% cell c02
db = duckdb.connect("capstone.duckdb")                 # the warehouse of the project
for sql in [
  "CREATE TABLE fact_orders(order_id BIGINT, customer_id BIGINT, amount DOUBLE,"
  " order_date DATE, status VARCHAR)",
  "CREATE TABLE rejected_orders(day DATE, order_id BIGINT, reason VARCHAR)",
  "CREATE TABLE daily_stats(day DATE, raw_rows BIGINT, mean_amount DOUBLE)",
  "CREATE TABLE run_log(day DATE, stage VARCHAR, status VARCHAR, detail VARCHAR,"
  " seconds DOUBLE)"]:
    db.execute(sql)                                    # four small tables

def recent_stats(n=7):                                 # what a normal day looked like
    rows = db.execute("SELECT raw_rows, mean_amount FROM daily_stats"
                      " ORDER BY day DESC LIMIT ?", [n]).fetchall()
    return [r[0] for r in rows], [r[1] for r in rows]

def clean_day(raw):
    orders = raw.copy()                                # never change the raw table
    orders["status"] = orders["status"].str.strip().str.lower()
    for col in ["order_id", "customer_id", "amount"]:
        orders[col] = pd.to_numeric(orders[col])       # text to numbers
    orders["order_date"] = pd.to_datetime(orders["order_date"])
    orders = orders.drop_duplicates("order_id", keep="last")
    bad = orders["amount"] <= 0                        # an impossible amount
    return orders[~bad], orders[bad]

def ingest(day):
    raw = pd.read_csv(f"exports/orders_{day}.csv", dtype=str)   # all text, as in Ch. 2
    rows_before, amounts_before = recent_stats()
    enough = bool(rows_before) and pd.Series(rows_before).median() >= 60
    checks = [q.columns_present(raw, ["order_id", "customer_id", "amount",
                                      "order_date", "status"])]
    if checks[0]["passed"]:                            # the rest needs the columns
        checks.append(q.is_unique(raw, "order_id"))
        if enough:                                     # small days are too noisy
            checks.append(q.near_usual("row count", len(raw), rows_before, 0.4))
    q.gate(checks)                                     # stop before cleaning
    clean, rejects = clean_day(raw)
    mean = float(clean["amount"].mean())
    after = [q.in_range(clean, "amount", 0.01, 1000),
             q.one_of(clean, "status", {"completed", "returned"}),
             q.all_known(clean, "customer_id", set(range(1, 8001))),
             q.not_after(clean, "order_date", day)]
    if enough:
        after.append(q.near_usual("average amount", mean, amounts_before, 0.3))
    q.gate(after)
    db.execute("BEGIN")                                # the load is all or nothing
    db.register("c", clean)
    db.execute("DELETE FROM fact_orders WHERE order_id IN (SELECT order_id FROM c)")
    db.execute("INSERT INTO fact_orders SELECT order_id, customer_id, amount,"
               " order_date, status FROM c")           # the newest copy wins
    db.execute("DELETE FROM rejected_orders WHERE day = ?", [day])
    for oid in rejects["order_id"]:
        db.execute("INSERT INTO rejected_orders VALUES (?, ?, 'impossible amount')",
                   [day, int(oid)])
    db.execute("DELETE FROM daily_stats WHERE day = ?", [day])
    db.execute("INSERT INTO daily_stats VALUES (?, ?, ?)", [day, len(raw), mean])
    db.execute("COMMIT")
    return {"lines": len(raw), "rejected": len(rejects), "loaded": len(clean)}

def run_step(day, stage, fn):                          # run one stage and log it
    t0 = time.time()
    try:
        detail = fn(day)
        db.execute("INSERT INTO run_log VALUES (?, ?, 'ok', ?, ?)",
                   [day, stage, json.dumps(detail), time.time() - t0])
        return detail
    except Exception as e:                             # log the failure, then stop
        db.execute("INSERT INTO run_log VALUES (?, ?, 'failed', ?, ?)",
                   [day, stage, str(e)[:300], time.time() - t0])
        raise

# the backfill: every day up to 15 May 2025 goes through the same door
t0 = time.time()
days = [f[7:17] for f in files if f[7:17] <= "2025-05-15"]
for day in days:
    run_step(day, "ingest", ingest)
total = db.execute("SELECT count(*), count(DISTINCT order_id), min(order_date),"
                   " max(order_date) FROM fact_orders").fetchall()[0]
rej = db.execute("SELECT count(*) FROM rejected_orders").fetchall()[0][0]
lines = db.execute("SELECT sum(raw_rows) FROM daily_stats").fetchall()[0][0]
print(f"{len(days)} days in {time.time() - t0:.1f} s")
print(f"{lines:,} lines in, {rej} rejected, {total[0]:,} orders in the warehouse")
print("distinct order ids:", f"{total[1]:,}", "| from", total[2], "to", total[3])
print(db.execute("SELECT status, count(*) n FROM fact_orders GROUP BY 1"
                 " ORDER BY 1").df().to_string(index=False))

# %% cell c03
import joblib
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

FEATURES = ["orders_90d", "spend_90d", "days_since_last", "avg_order_value",
            "return_rate", "tenure_days"]

def compute_features(orders, as_of):                   # the one function of Chapter 11
    as_of = pd.Timestamp(as_of)
    seen = orders[orders["order_date"] < as_of]        # nothing from the future
    recent = seen[seen["order_date"] >= as_of - pd.Timedelta(days=90)]
    done = recent[recent["status"] == "completed"]
    g = seen.groupby("customer_id")
    f = pd.DataFrame({
        "orders_90d": recent.groupby("customer_id").size(),
        "spend_90d": done.groupby("customer_id")["amount"].sum(),
        "days_since_last": (as_of - g["order_date"].max()).dt.days,
        "avg_order_value": g["amount"].mean(),
        "return_rate": g["status"].apply(lambda s: (s == "returned").mean()),
        "tenure_days": (as_of - g["order_date"].min()).dt.days})
    f[["orders_90d", "spend_90d"]] = f[["orders_90d", "spend_90d"]].fillna(0)
    return f

def load_orders():                                     # always read from the warehouse
    o = db.execute("SELECT * FROM fact_orders").df()
    o["order_date"] = pd.to_datetime(o["order_date"])
    return o

def labelled(orders, cutoff):                          # features plus "ordered again"
    f = compute_features(orders, cutoff)
    end = pd.Timestamp(cutoff) + pd.Timedelta(days=30)
    later = orders[(orders["order_date"] >= cutoff) & (orders["order_date"] < end)]
    f["bought_again"] = f.index.isin(later["customer_id"]).astype(int)
    return f

orders = load_orders()
t0 = time.time()
train = pd.concat([labelled(orders, c) for c in
                   pd.date_range("2024-04-01", "2025-03-01", freq="MS")])
test = labelled(orders, "2025-04-14")                  # a later cutoff for testing
model = HistGradientBoostingClassifier(random_state=0)
model.fit(train[FEATURES], train["bought_again"])
auc = roc_auc_score(test["bought_again"], model.predict_proba(test[FEATURES])[:, 1])
os.makedirs("models", exist_ok=True)
joblib.dump({"model": model, "features": FEATURES, "auc": auc,
             "trained_on": "orders before 2025-04-01"}, "models/churn_v1.joblib")
print(f"{len(train):,} training rows, {train['bought_again'].mean():.1%} bought again")
print(f"tested on cutoff 2025-04-14 ({len(test):,} customers): AUC {auc:.3f}")
print(f"features and training took {time.time() - t0:.1f} s")

# %% cell c04
from wordllama import WordLlama                       # the small model of Chapter 13
wl = WordLlama.load(disable_download=True)
MODEL_ID = "wordllama-l2-supercat-256"

def embed(texts):                                      # text to unit length vectors
    v = wl.embed(list(texts)).astype("float32")
    n = np.linalg.norm(v, axis=1, keepdims=True)
    return v / np.where(n == 0, 1, n)

index = dp.DocIndex()                                  # the document index of Ch. 12
cache = {}                                             # (model, text hash) -> vector
state = {"table": None, "vectors": None}
# twelve questions with known answers that must keep working
CANARY = [(qq, ph) for qq, ph, _ in dp.QUESTIONS][:12]

def docs_stage(day):
    changes = index.refresh("docs")                    # only changed files are re-read
    table = dp.drop_shared(pd.DataFrame(index.chunks.values()))
    table = table[dp.public(table)].reset_index(drop=True)
    keys = [(MODEL_ID, hashlib.sha256(t.encode()).hexdigest()) for t in table["text"]]
    missing = [i for i, k in enumerate(keys) if k not in cache]
    if missing:                                        # embed only what is new
        vecs = embed(table["text"][missing])
        for i, v in zip(missing, vecs):
            cache[keys[i]] = v
    vectors = np.stack([cache[k] for k in keys])
    found = 0
    for question, phrase in CANARY:                    # does search still work?
        top = np.argsort(-(vectors @ embed([question])[0]))[:3]
        found += any(phrase in dp.norm(table["text"][i]) for i in top)
    q.gate([q.result("canary questions (hit@3)", found / len(CANARY) >= 0.8,
                     f"{found} of {len(CANARY)}")])
    state["table"], state["vectors"] = table, vectors  # publish only after the gate
    return {"files changed": changes["added"] + changes["changed"] + changes["removed"],
            "chunks": len(table), "embedded now": len(missing), "canary": found}

print(run_step("2025-05-15", "docs", docs_stage))
print(run_step("2025-05-15", "docs", docs_stage))

# %% cell c05
def features_stage(day):                               # scores for every customer
    as_of = pd.Timestamp(day) + pd.Timedelta(days=1)   # everything up to the end of day
    f = compute_features(load_orders(), as_of)
    bundle = joblib.load("models/churn_v1.joblib")
    f["risk"] = 1 - bundle["model"].predict_proba(f[bundle["features"]])[:, 1]
    db.execute("CREATE TABLE IF NOT EXISTS scores(as_of DATE, customer_id BIGINT,"
               " risk DOUBLE, days_since_last BIGINT)")
    db.execute("DELETE FROM scores WHERE as_of = ?", [day])    # safe to repeat
    out = pd.DataFrame({"as_of": pd.Timestamp(day), "customer_id": f.index,
                        "risk": f["risk"].values,
                        "days_since_last": f["days_since_last"].values})
    db.register("s", out)
    db.execute("INSERT INTO scores SELECT * FROM s")
    return {"customers scored": len(f), "mean risk": round(float(f["risk"].mean()), 3)}

def run_day(day):                                      # the whole pipeline for one day
    try:
        r = {"ingest": run_step(day, "ingest", ingest)}
    except Exception as e:                             # a failed gate stops everything
        return {"stopped at": "ingest", "why": str(e)[:150]}
    r["features"] = run_step(day, "features", features_stage)
    r["docs"] = run_step(day, "docs", docs_stage)
    return r

def edit_help_page():                                  # the delivery price changes
    page = open("docs/delivery.html").read().replace("costs $9.99", "costs $11.99")
    open("docs/delivery.html", "w").write(page)

for day in pd.date_range("2025-05-16", "2025-05-22").strftime("%Y-%m-%d"):
    if day == "2025-05-19":
        edit_help_page()                               # a change in the help centre
    r = run_day(day)
    print(day, "|", r["ingest"], "|", r["features"]["mean risk"], "|", r["docs"])
n = db.execute("SELECT count(*) FROM fact_orders").fetchall()[0][0]
print("orders in the warehouse:", f"{n:,}")
# run the same day again: nothing may change
SUM = "SELECT count(*), round(sum(amount), 2) FROM fact_orders"
before = db.execute(SUM).fetchall()[0]
run_day("2025-05-22")
after = db.execute(SUM).fetchall()[0]
print("repeat of 22 May: before", before, "after", after)

# %% cell c06
# two bad days: 23 May arrives with amounts in cents, 24 May without the amount column
good = {d: open(f"exports/orders_{d}.csv").read() for d in ["2025-05-23", "2025-05-24"]}
cents = pd.read_csv("exports/orders_2025-05-23.csv")
cents["amount"] = (cents["amount"] * 100).round(0)
cents.to_csv("exports/orders_2025-05-23.csv", index=False)
renamed = pd.read_csv("exports/orders_2025-05-24.csv")
renamed.rename(columns={"amount": "total"}).to_csv(    # the column changes its name
    "exports/orders_2025-05-24.csv", index=False)

def snapshot():
    a = db.execute("SELECT count(*), round(sum(amount), 2)"
                   " FROM fact_orders").fetchall()[0]
    b = db.execute("SELECT max(as_of) FROM scores").fetchall()[0][0]
    return a, b
print("before:", snapshot())
for day in ["2025-05-23", "2025-05-24"]:
    r = run_day(day)
    print(day, r["stopped at"], "|", r["why"])
print("after: ", snapshot(), "(orders and scores unchanged)")
# the supplier sends the right files; run the two days again, in order
for day, text in good.items():
    open(f"exports/orders_{day}.csv", "w").write(text)
for day in good:
    r = run_day(day)
    print(day, "|", r["ingest"], "|", r["docs"]["canary"], "of 12 canary questions")
print("fixed:", snapshot())

# %% cell c07
log = db.execute("""SELECT day, stage, status, round(seconds, 2) AS sec
                    FROM run_log WHERE day >= '2025-05-22' ORDER BY rowid""").df()
log["day"] = log["day"].astype(str)
print(log.pivot_table(index="day", columns="stage", values="status",
                      aggfunc=lambda s: ",".join(s)).to_string())
print()
# a freshness alert: how old are the scores, and did any run fail this week?
today = pd.Timestamp("2025-05-24")
newest = pd.Timestamp(db.execute("SELECT max(as_of) FROM scores").fetchall()[0][0])
failed = db.execute("SELECT count(*) FROM run_log WHERE status='failed'"
                    " AND day >= '2025-05-16'").fetchall()[0][0]
print(f"scores are {(today - newest).days} days old; failed runs this week: {failed}")
for check in [q.result("scores fresh (at most 1 day old)", (today - newest).days <= 1,
                       f"newest {newest.date()}"),
              q.result("no failed runs this week", failed == 0, f"{failed} failed")]:
    print("OK  " if check["passed"] else "ALERT", check["check"], "-", check["detail"])

# %% cell c08
# what the two products of the pipeline give to an assistant for one customer
def assistant_context(customer_id, question):
    s = db.execute("SELECT as_of, risk, days_since_last FROM scores"
                   " WHERE customer_id = ? ORDER BY as_of DESC LIMIT 1",
                   [customer_id]).fetchall()[0]
    last = db.execute("SELECT order_date, amount, status FROM fact_orders"
                      " WHERE customer_id = ? ORDER BY order_date DESC, order_id"
                      " DESC LIMIT 1", [customer_id]).fetchall()[0]
    top = np.argsort(-(state["vectors"] @ embed([question])[0]))[:2]
    docs = [f"[{state['table']['title'][i]}] {state['table']['text'][i][:110]}"
            for i in top]
    return (f"Customer {customer_id}: risk {s[1]:.2f} on {s[0]}, {s[2]} days since the"
            f" last order ({last[1]:.2f} dollars, {last[2]}).\n"
            f"Question: {question}\nFrom the help centre:\n- " + "\n- ".join(docs))

risky = db.execute("SELECT customer_id FROM scores WHERE as_of='2025-05-24'"
                   " ORDER BY risk DESC LIMIT 1").fetchall()[0][0]
print(assistant_context(risky, "What does express delivery cost?"))
print()
# a README with the facts of this very run, ready for the repository
n_orders = db.execute("SELECT count(*) FROM fact_orders").fetchall()[0][0]
print(f"""# Harbor and Home: an end to end AI data pipeline
Daily run: {len(days) + 9} days of files -> checks -> warehouse ({n_orders:,} orders)
-> features and churn scores -> help centre index ({len(state['table'])} chunks).
Model: gradient boosting, AUC {auc:.3f} on a later month. Gates stop bad days.""")

# %% cell c09
# 1. how many customers are in each risk band on the last day?
bands = db.execute("""SELECT CASE WHEN risk > 0.9 THEN 'over 0.9'
                      WHEN risk > 0.5 THEN '0.5 to 0.9' ELSE 'up to 0.5' END AS band,
                      count(*) AS customers FROM scores WHERE as_of = '2025-05-24'
                      GROUP BY 1 ORDER BY 1""").df()
print(bands.to_string(index=False))
# 2. which days had rejected orders, and how many?
print(db.execute("""SELECT day, count(*) AS rejected FROM rejected_orders
                    WHERE day >= '2025-05-16' GROUP BY 1 ORDER BY 1""").df()
      .to_string(index=False))
