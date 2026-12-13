# Makes six more daily files: one good day and five bad days (companion repo: ch07/make_bad_days.py)
import pandas as pd, numpy as np, os, datetime
rng = np.random.default_rng(71)
os.makedirs("exports_new", exist_ok=True)
base = pd.read_csv("exports/orders_2025-03-06.csv", dtype=str)      # a normal day to copy from
late = base["order_date"] != "2025-03-06"                           # re-exported older orders

def day_file(day, first_id):
    d = base.copy()
    d["order_id"] = [str(first_id + i) for i in range(len(d))]      # new order numbers
    prev = (datetime.date.fromisoformat(day) - datetime.timedelta(days=1)).isoformat()
    d["order_date"] = np.where(late, prev, day)
    return d

def save(d, day):
    d.to_csv(f"exports_new/orders_{day}.csv", index=False)

save(day_file("2025-03-09", 603000), "2025-03-09")                  # a good day

d = day_file("2025-03-10", 604000)                                  # amounts in cents
d["amount"] = [f"{round(float(a) * 100):.2f}" if a not in ("", None) else a for a in d["amount"]]
save(d, "2025-03-10")

save(day_file("2025-03-11", 605000).head(23), "2025-03-11")         # export cut off early

d = day_file("2025-03-12", 606000)                                  # repeats, future dates, unknown customers
d.loc[d.index[:30], "order_date"] = "2035-03-12"
d.loc[d.index[30:55], "customer_id"] = "9999"
d = pd.concat([d, d.head(60)], ignore_index=True)
save(d, "2025-03-12")

d = day_file("2025-03-13", 607000).rename(columns={"amount": "total"})   # a renamed column
save(d, "2025-03-13")

d = day_file("2025-03-14", 608000)                                  # many guests: only a warning
d.loc[d.index[:33], "customer_id"] = ""
save(d, "2025-03-14")
for f in sorted(os.listdir("exports_new")):
    print(f, len(pd.read_csv("exports_new/" + f)))
