# Builds the small Harbor and Home files used in Chapter 4 (companion repo: ch04/make_data.py)
import os, sqlite3, numpy as np, pandas as pd
out = "./"
os.makedirs(out + "exports", exist_ok=True)
rng = np.random.default_rng(21)

products = [f"P{i:03d}" for i in range(1, 41)]
customers = np.arange(1001, 1301)
countries = ["Canada", "Germany", "Brazil", "Japan", "Kenya", "Spain", "Australia"]

# the shop app database holds the customers
con = sqlite3.connect(out + "shop_app.db")
pd.DataFrame({"customer_id": customers, "country": rng.choice(countries, len(customers)),
              "signup_date": (pd.to_datetime("2023-01-01") + pd.to_timedelta(rng.integers(0, 800, len(customers)), unit="D")).strftime("%Y-%m-%d")}
             ).to_sql("customers", con, if_exists="replace", index=False)
con.close()

price = dict(zip(products, np.round(rng.uniform(9, 90, 40), 2)))
days = pd.date_range("2025-03-03", "2025-03-07")
next_id = 600001
previous = None
for d in days:
    n = int(rng.integers(380, 420))
    ids = np.arange(next_id, next_id + n); next_id += n
    pid = rng.choice(products, n)
    qty = rng.integers(1, 4, n)
    frame = pd.DataFrame({"order_id": ids, "customer_id": rng.choice(customers, n).astype(object),
        "product_id": pid, "quantity": qty.astype(object),
        "amount": [f"{price[p] * q:.2f}" for p, q in zip(pid, qty)],
        "order_date": d.strftime("%Y-%m-%d"),
        "status": rng.choice(["completed", "completed", "completed", "returned", "cancelled"], n)})
    # untidy habits of the export
    frame["status"] = [s.capitalize() if r < 0.08 else (s.upper() + " " if r < 0.12 else s) for s, r in zip(frame.status, rng.random(n))]
    frame.loc[rng.random(n) < 0.02, "customer_id"] = ""          # guest orders
    frame.loc[rng.random(n) < 0.01, "quantity"] = ""             # a missing quantity
    frame.loc[rng.random(n) < 0.005, "amount"] = "-1.00"         # an impossible amount
    frame.loc[rng.random(n) < 0.008, "product_id"] = "P999"      # a product nobody has heard of
    # orders edited since yesterday appear again, in today's file, with their new status
    if previous is not None:
        again = previous.sample(frac=0.04, random_state=int(d.day)).copy()
        again["status"] = "returned"
        frame = pd.concat([frame, again], ignore_index=True)
    frame.to_csv(out + f"exports/orders_{d.date()}.csv", index=False)
    previous = frame[frame.order_date == d.strftime("%Y-%m-%d")]
print("done")
