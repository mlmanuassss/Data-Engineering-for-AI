# Chapter 11: Feature Pipelines for Machine Learning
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
import numpy as np
import pandas as pd

rng = np.random.default_rng(11)                       # seed, so numbers repeat
n_cust = 8000
first_day = pd.Timestamp("2024-01-01")
last_day = pd.Timestamp("2025-06-30")
span = (last_day - first_day).days + 1                # 547 days of history

# every customer has a signup day, a lifetime, a buying rate and a return habit
signup = rng.integers(0, 400, n_cust)                 # day number of first activity
lifetime = rng.exponential(220, n_cust) + 30          # some customers drift away
rate = rng.gamma(1.5, 0.012, n_cust)                  # orders per day while active
spend = rng.lognormal(3.6, 0.5, n_cust)               # typical order size in dollars
return_habit = rng.beta(1.2, 12, n_cust)              # chance an order comes back

rows = []
for c in range(n_cust):
    start, end = signup[c], min(signup[c] + lifetime[c], span)
    n = rng.poisson(rate[c] * (end - start)) + 1      # everyone has at least one order
    days = np.sort(rng.uniform(start, end, n)).astype(int)
    amount = np.round(spend[c] * rng.lognormal(0, 0.35, n), 2)
    status = np.where(rng.random(n) < return_habit[c], "returned", "completed")
    rows.append(pd.DataFrame({"customer_id": c + 1, "order_date": first_day +
                              pd.to_timedelta(days, unit="D"), "amount": amount,
                              "status": status}))
orders = pd.concat(rows).sort_values(["order_date", "customer_id"])
orders = orders.reset_index(drop=True)
orders.insert(0, "order_id", np.arange(1, len(orders) + 1))

print(f"{len(orders):,} orders from {orders['customer_id'].nunique():,} customers")
print("from", orders["order_date"].min().date(), "to",
      orders["order_date"].max().date())
print(orders.head(4).to_string(index=False))
print("share returned:", round((orders["status"] == "returned").mean(), 3))

# %% cell c02
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

def features_batch(orders, as_of, upper_bound=True):
    # the notebook version: every feature for every customer, as of one day
    as_of = pd.Timestamp(as_of)
    seen = orders[orders["order_date"] < as_of] if upper_bound else orders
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

def label_for(orders, as_of, days=30):
    # the label: did the customer order again in the 30 days after the cutoff?
    as_of = pd.Timestamp(as_of)
    later = orders[(orders["order_date"] >= as_of) &
                   (orders["order_date"] < as_of + pd.Timedelta(days=days))]
    return later["customer_id"].drop_duplicates()

def training_set(orders, cutoffs, upper_bound=True):
    parts = []
    for cutoff in cutoffs:
        f = features_batch(orders, cutoff, upper_bound)
        f["bought_again"] = f.index.isin(label_for(orders, cutoff)).astype(int)
        f["cutoff"] = pd.Timestamp(cutoff)
        parts.append(f)
    return pd.concat(parts)

FEATURES = ["orders_90d", "spend_90d", "days_since_last", "avg_order_value",
            "return_rate", "tenure_days"]
train_cutoffs = pd.date_range("2024-04-01", "2025-02-01", freq="MS")   # 11 snapshots
test_cutoff = "2025-05-01"                                             # a later month

def fit_and_score(upper_bound):
    train = training_set(orders, train_cutoffs, upper_bound)
    test = training_set(orders, [test_cutoff], upper_bound)
    model = HistGradientBoostingClassifier(random_state=0)
    model.fit(train[FEATURES], train["bought_again"])
    p = model.predict_proba(test[FEATURES])[:, 1]
    return model, roc_auc_score(test["bought_again"], p)

model, auc = fit_and_score(upper_bound=True)
train = training_set(orders, train_cutoffs)
print(f"training rows {len(train):,} from {len(train_cutoffs)} cutoffs,"
      f" {train['bought_again'].mean():.1%} bought again")
print(f"honest features, tested on May 2025: AUC {auc:.3f}")

# %% cell c03
# the same code with one slip: no "before the cutoff" filter on the order table
leaky_model, leaky_auc = fit_and_score(upper_bound=False)
print(f"leaky features, tested on May 2025:  AUC {leaky_auc:.3f}")

# where did the leak come from? compare one feature for the people who did buy again
cut = pd.Timestamp(test_cutoff)
honest = features_batch(orders, cut)
leaky = features_batch(orders, cut, upper_bound=False)
bought = honest.index.isin(label_for(orders, cut))
bought_l = leaky.index.isin(label_for(orders, cut))
print("\nmedian days_since_last, by whether the customer bought in the next 30 days")
print("             bought again   did not")
print(f"honest       {honest.loc[bought, 'days_since_last'].median():>12.0f}"
      f"{honest.loc[~bought, 'days_since_last'].median():>10.0f}")
print(f"leaky        {leaky.loc[bought_l, 'days_since_last'].median():>12.0f}"
      f"{leaky.loc[~bought_l, 'days_since_last'].median():>10.0f}")

# %% cell c04
import datetime as dt

# a second team writes the "serving" version for the web app, one customer at a time
def features_serving(history, as_of):
    # history is a list of (order_date, amount, status) for ONE customer
    day = as_of.date() if hasattr(as_of, "date") else as_of
    past = [o for o in history if o[0] <= day]            # orders up to today
    recent = [o for o in past if day - dt.timedelta(days=90) <= o[0] <= day]
    spend = sum(o[1] for o in recent)                     # money in the last 90 days
    returned = [o for o in recent if o[2] == "returned"]
    return {"orders_90d": len(recent), "spend_90d": spend,
            "days_since_last": (day - max(o[0] for o in past)).days,
            "avg_order_value": sum(o[1] for o in past) / len(past),
            "return_rate": len(returned) / len(recent) if recent else 0.0,
            "tenure_days": (day - min(o[0] for o in past)).days}

# the app's database holds each customer's orders
by_customer = {c: [(d.date(), a, s) for d, a, s in zip(g["order_date"], g["amount"],
               g["status"])] for c, g in orders.groupby("customer_id")}

cut = pd.Timestamp(test_cutoff)
batch = features_batch(orders, cut)                        # what the model trained on
served = pd.DataFrame({c: features_serving(by_customer[c], cut)
                       for c in batch.index}).T.astype(float)

# how often do the two versions disagree, feature by feature?
print(f"{'feature':<18}{'customers that differ':>24}")
for col in FEATURES:
    differ = (~np.isclose(batch[col], served[col], atol=0.005)).mean()
    print(f"{col:<18}{differ:>23.1%}")

# score the same people with both versions, using the model trained on batch features
y = batch.index.isin(label_for(orders, cut)).astype(int)
p_batch = model.predict_proba(batch[FEATURES])[:, 1]
p_serve = model.predict_proba(served[FEATURES])[:, 1]
print(f"\nAUC with batch features   {roc_auc_score(y, p_batch):.3f}")
print(f"AUC with serving features {roc_auc_score(y, p_serve):.3f}")
print(f"average predicted chance: batch {p_batch.mean():.3f},"
      f" serving {p_serve.mean():.3f}")
print(f"customers whose prediction moves by more than 0.10: "
      f"{(abs(p_batch - p_serve) > 0.10).mean():.1%}")

# %% cell c05
# a second, louder case: the app database keeps only the last 60 days of orders
keep_from = (cut - pd.Timedelta(days=60)).date()
short = {c: [o for o in h if keep_from <= o[0] <= cut.date()]
         for c, h in by_customer.items()}

def serve_with_defaults(history, as_of):
    if not history:                                        # nothing known: use defaults
        return {"orders_90d": 0, "spend_90d": 0.0, "days_since_last": 999,
                "avg_order_value": 0.0, "return_rate": 0.0, "tenure_days": 0}
    return features_serving(history, as_of)

served60 = pd.DataFrame({c: serve_with_defaults(short[c], cut)
                         for c in batch.index}).T.astype(float)
p60 = model.predict_proba(served60[FEATURES])[:, 1]

print(f"customers with no order in the last 60 days: "
      f"{(served60['days_since_last'] == 999).mean():.1%}")
print(f"AUC with batch features     {roc_auc_score(y, p_batch):.3f}")
print(f"AUC with 60 day serving     {roc_auc_score(y, p60):.3f}")
print(f"average predicted chance: batch {p_batch.mean():.3f}, 60 day {p60.mean():.3f}")
print(f"customers whose prediction moves by more than 0.10: "
      f"{(abs(p_batch - p60) > 0.10).mean():.1%}")

# %% cell c06
from types import SimpleNamespace

REGISTRY = {}                                          # every feature, defined once

def feature(description):
    def register(fn):
        REGISTRY[fn.__name__] = {"fn": fn, "description": description}
        return fn
    return register

@feature("orders in the 90 days before the cutoff")
def orders_90d(w): return w.recent.groupby("customer_id").size()

@feature("money from completed orders in those 90 days")
def spend_90d(w): return w.done.groupby("customer_id")["amount"].sum()

@feature("days between the last order and the cutoff")
def days_since_last(w): return (w.as_of - w.g["order_date"].max()).dt.days

@feature("average order size, all history before the cutoff")
def avg_order_value(w): return w.g["amount"].mean()

@feature("share of all earlier orders that came back")
def return_rate(w): return w.g["status"].apply(lambda s: (s == "returned").mean())

@feature("days between the first order and the cutoff")
def tenure_days(w): return (w.as_of - w.g["order_date"].min()).dt.days

def compute_features(orders, as_of):
    # the ONE function that training and serving both call
    as_of = pd.Timestamp(as_of)
    seen = orders[orders["order_date"] < as_of]            # never look past the cutoff
    recent = seen[seen["order_date"] >= as_of - pd.Timedelta(days=90)]
    w = SimpleNamespace(as_of=as_of, recent=recent, g=seen.groupby("customer_id"),
                        done=recent[recent["status"] == "completed"])
    f = pd.DataFrame({name: info["fn"](w) for name, info in REGISTRY.items()})
    return f.fillna({"orders_90d": 0, "spend_90d": 0})

new = compute_features(orders, test_cutoff)
print(f"{len(REGISTRY)} registered features for {len(new):,} customers")
for name, info in REGISTRY.items():
    print(f"  {name:<16}{info['description']}")
same = (new[FEATURES].sort_index() - batch[FEATURES].sort_index()).abs().max().max()
print("largest difference from the notebook version:", same)

# %% cell c07
import time

# the online path: fetch one customer's orders, then call the very same function
def features_online(customer_id, as_of):
    rows = orders[orders["customer_id"] == customer_id]     # the app's order lookup
    return compute_features(rows, as_of).loc[customer_id, FEATURES]

sample = batch.sample(1000, random_state=3).index
t0 = time.time()
online = pd.DataFrame({c: features_online(c, cut) for c in sample}).T
per_call = (time.time() - t0) / len(sample) * 1000

diff = (online.astype(float) - batch.loc[sample, FEATURES]).abs().max().max()
p_online = model.predict_proba(online[FEATURES].astype(float))[:, 1]
p_offline = model.predict_proba(batch.loc[sample, FEATURES])[:, 1]
print(f"1,000 customers: largest feature difference online vs batch = {diff}")
print(f"largest prediction difference = {abs(p_online - p_offline).max()}")
print(f"each online call recomputed the features in {per_call:.1f} ms")

# %% cell c08
import os, sqlite3

# the offline store: one Parquet folder for every cutoff day, from the same function
os.makedirs("store/offline", exist_ok=True)
for cutoff in list(train_cutoffs) + [pd.Timestamp(test_cutoff)]:
    snap = compute_features(orders, cutoff)
    snap["as_of"] = cutoff
    folder = f"store/offline/as_of={cutoff.date()}"
    os.makedirs(folder, exist_ok=True)
    snap.reset_index(names="customer_id").to_parquet(folder + "/part-0.parquet")

# training now READS the snapshots instead of recomputing them
def read_snapshots(cutoffs):
    parts = [pd.read_parquet(f"store/offline/as_of={pd.Timestamp(c).date()}")
             for c in cutoffs]
    snap = pd.concat(parts)
    key = list(zip(snap["as_of"], snap["customer_id"]))
    wanted = {(c, cust) for c in map(pd.Timestamp, cutoffs)
              for cust in label_for(orders, c)}
    snap["bought_again"] = [int(k in wanted) for k in key]
    return snap

train2, test2 = read_snapshots(train_cutoffs), read_snapshots([test_cutoff])
model2 = HistGradientBoostingClassifier(random_state=0)
model2.fit(train2[FEATURES], train2["bought_again"])
auc2 = roc_auc_score(test2["bought_again"], model2.predict_proba(test2[FEATURES])[:, 1])
size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs_ in os.walk("store/offline")
           for f in fs_)
print(f"{len(os.listdir('store/offline'))} snapshots, {len(train2):,} training rows,"
      f" {size/1e6:.1f} MB on disk")
print(f"model trained from the stored snapshots: AUC {auc2:.3f} (before: {auc:.3f})")

# %% cell c09
# the online store: only the LATEST row for each customer, in a fast key value table
today = pd.Timestamp("2025-07-01")
latest = compute_features(orders, today)
age = pd.to_timedelta(latest["days_since_last"], unit="D")
latest["last_order_date"] = (today - age).dt.strftime("%Y-%m-%d")   # keep the DATE
latest["computed_at"] = today.strftime("%Y-%m-%d")
db = sqlite3.connect("store/online.db")
latest.reset_index(names="customer_id").to_sql("features", db, if_exists="replace",
                                                index=False)
db.execute("create unique index if not exists ix on features(customer_id)")

# one lookup by key: this is what the web app does for each visitor
t0 = time.time()
for c in sample:
    row = db.execute("select * from features where customer_id = ?",
                     (int(c),)).fetchone()
per_lookup = (time.time() - t0) / len(sample) * 1e6
print(f"online store holds {len(latest):,} customers; one lookup takes"
      f" {per_lookup:.0f} microseconds")
print(f"recomputing the features from the orders took {per_call*1000:.0f} microseconds")

# staleness: a visitor arrives 3 days after the table was built
visit = today + pd.Timedelta(days=3)
stored_age = latest["days_since_last"]                           # frozen at build time
fresh_age = (visit - pd.to_datetime(latest["last_order_date"])).dt.days
print(f"\nstored days_since_last is wrong by {int((fresh_age - stored_age).median())}"
      f" days for {(fresh_age != stored_age).mean():.0%} of customers")
X_old, X_new = latest[FEATURES].copy(), latest[FEATURES].copy()
X_new["days_since_last"] = fresh_age
gap = abs(model.predict_proba(X_old)[:, 1] - model.predict_proba(X_new)[:, 1])
print(f"predictions that move by more than 0.02: {(gap > 0.02).mean():.1%}")

# %% cell c10
import quality as q                                    # the checks of Chapter 7

# what a normal snapshot looks like: the last three monthly snapshots
days = ["2025-04-01", "2025-05-01", "2025-06-01"]
snaps = {d: compute_features(orders, d) for d in days}
usual_spend = [f["spend_90d"].mean() for f in snaps.values()]
usual_rows = [len(f) for f in snaps.values()]

def check_features(f):
    # checks written for the feature table, using the same small functions as Chapter 7
    return [q.columns_present(f, FEATURES),
            q.in_range(f, "return_rate", 0, 1),
            q.in_range(f, "orders_90d", 0, 500),
            q.in_range(f, "days_since_last", 0, 1000),    # a negative age means a leak
            q.in_range(f, "tenure_days", 0, 2000),
            q.empty_share(f, "avg_order_value", 0.01, level="error"),
            q.near_usual("customers", len(f), usual_rows, 0.4),
            q.near_usual("average spend_90d", float(f["spend_90d"].mean()),
                         usual_spend, 0.3)]

def show(title, f):
    results = check_features(f)
    failed = [r for r in results if not r["passed"]]
    print(f"{title}: {len(results) - len(failed)} of {len(results)} checks pass")
    for r in failed:
        print("   FAILED", r["check"], "->", r["detail"])

show("good snapshot, 1 Jul 2025", latest[FEATURES])
show("leaky snapshot (no upper bound)", features_batch(orders, test_cutoff, False))

# upstream slips: June amounts arrive in cents, as in Chapter 1
cents = orders.copy()
june = cents["order_date"] >= "2025-06-01"
cents.loc[june, "amount"] = cents.loc[june, "amount"] * 100
print(show("June amounts in cents", compute_features(cents, today)[FEATURES]))

# %% cell c11
def psi(expected, actual, bins=10):
    # population stability index: how far has the shape of a feature moved?
    edges = np.unique(np.quantile(expected, np.linspace(0, 1, bins + 1)))
    edges[0], edges[-1] = -np.inf, np.inf
    e = np.histogram(expected, edges)[0] / len(expected) + 1e-4
    a = np.histogram(actual, edges)[0] / len(actual) + 1e-4
    return float(np.sum((a - e) * np.log(a / e)))

reference = snaps["2025-06-01"]["spend_90d"]        # what the model saw last month
cases = {"next normal snapshot (1 Jul)": latest["spend_90d"],
         "June amounts in cents": compute_features(cents, today)["spend_90d"]}
print(f"{'compared with the 1 June snapshot':<44}{'PSI':>8}")
for name, values in cases.items():
    print(f"{name:<44}{psi(reference, values):>8.2f}")
print("\nrule of thumb: under 0.10 calm, 0.10 to 0.25 worth a look, over 0.25 a change")

# %% cell c12
# 1. add a feature: the share of the last 90 days' orders that were returned
@feature("share of orders in the last 90 days that came back")
def recent_return_rate(w):
    returned = w.recent["status"] == "returned"
    return returned.groupby(w.recent["customer_id"]).mean()

f = compute_features(orders, test_cutoff)
print(f.shape, "columns:", list(f.columns)[-2:])

# 2. check that the new feature is a sensible number before anyone trains on it
print(q.in_range(f, "recent_return_rate", 0, 1)["detail"])
print("empty for", f["recent_return_rate"].isna().sum(), "customers, no recent order")
