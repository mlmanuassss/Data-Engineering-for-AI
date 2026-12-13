# make_history.py: Harbor and Home's order history, written as daily export files
import os
import numpy as np
import pandas as pd

def build(seed=11):                                   # the generator of Chapter 11
    rng = np.random.default_rng(seed)
    n_cust = 8000
    first_day = pd.Timestamp("2024-01-01")
    span = (pd.Timestamp("2025-06-30") - first_day).days + 1
    signup = rng.integers(0, 400, n_cust)
    lifetime = rng.exponential(220, n_cust) + 30
    rate = rng.gamma(1.5, 0.012, n_cust)
    spend = rng.lognormal(3.6, 0.5, n_cust)
    return_habit = rng.beta(1.2, 12, n_cust)
    rows = []
    for c in range(n_cust):
        start, end = signup[c], min(signup[c] + lifetime[c], span)
        n = rng.poisson(rate[c] * (end - start)) + 1
        days = np.sort(rng.uniform(start, end, n)).astype(int)
        amount = np.round(spend[c] * rng.lognormal(0, 0.35, n), 2)
        status = np.where(rng.random(n) < return_habit[c], "returned", "completed")
        rows.append(pd.DataFrame({"customer_id": c + 1, "order_date": first_day +
                                  pd.to_timedelta(days, unit="D"), "amount": amount,
                                  "status": status}))
    orders = pd.concat(rows).sort_values(["order_date", "customer_id"])
    orders = orders.reset_index(drop=True)
    orders.insert(0, "order_id", np.arange(1, len(orders) + 1))
    return orders

def write_exports(folder, orders, seed=3):            # one messy CSV for each day
    rng = np.random.default_rng(seed)
    os.makedirs(folder, exist_ok=True)
    spell = {"completed": ["completed", "Completed", "COMPLETED ", "completed "],
             "returned": ["returned", "Returned", "RETURNED ", "returned "]}
    yesterday = None
    for day, part in orders.groupby("order_date"):
        today = part.copy()
        today["order_date"] = today["order_date"].dt.strftime("%Y-%m-%d")
        if yesterday is not None:                     # some orders are exported again
            again = yesterday.sample(frac=0.02, random_state=int(rng.integers(1e6)))
            edit = rng.random(len(again)) < 0.4       # and some were edited meanwhile
            again.loc[edit, "status"] = "returned"
            today = pd.concat([today, again])
        today["status"] = [rng.choice(spell[s]) if rng.random() < 0.12 else s
                           for s in today["status"]]
        bad = rng.random(len(today)) < 0.003          # a few impossible amounts
        today.loc[bad, "amount"] = 0.0
        yesterday = part.assign(order_date=part["order_date"].dt.strftime("%Y-%m-%d"))
        today.to_csv(f"{folder}/orders_{day:%Y-%m-%d}.csv", index=False)
    return sorted(os.listdir(folder))
