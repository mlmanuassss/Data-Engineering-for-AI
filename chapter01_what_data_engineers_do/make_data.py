# Builds the small Harbor and Home files used in Chapter 1 (companion repo: ch01/make_data.py)
import sqlite3, json, numpy as np, pandas as pd
rng = np.random.default_rng(11)
out = "./"

products = pd.DataFrame({
    "product_id": [f"P{i:03d}" for i in range(1, 41)],
    "category": rng.choice(["Kitchen", "Lighting", "Bedroom", "Garden", "Storage"], 40),
    "price": np.round(rng.uniform(9, 90, 40), 2)})
customers = pd.DataFrame({
    "customer_id": np.arange(1001, 1301),
    "country": rng.choice(["Canada", "Germany", "Brazil", "Japan", "Kenya", "Spain", "Australia"], 300),
    "signup_date": pd.to_datetime("2023-01-01") + pd.to_timedelta(rng.integers(0, 700, 300), unit="D")})

def make_orders(day, n, start_id):
    pid = rng.choice(products.product_id, n)
    qty = rng.integers(1, 4, n)
    price = products.set_index("product_id").loc[pid, "price"].values
    return pd.DataFrame({
        "order_id": np.arange(start_id, start_id + n),
        "customer_id": rng.choice(customers.customer_id, n),
        "product_id": pid, "quantity": qty,
        "amount": np.round(price * qty, 2),
        "order_date": day,
        "status": rng.choice(["completed", "completed", "completed", "returned"], n)})

mon = make_orders("2025-03-03", 120, 500001)
tue = make_orders("2025-03-04", 130, 500121)
wed = make_orders("2025-03-05", 125, 500251)
mon.to_csv(out + "orders_monday.csv", index=False)
tue.rename(columns={"amount": "total"}).to_csv(out + "orders_tuesday.csv", index=False)     # column renamed upstream
wed.assign(amount=(wed.amount * 100).round().astype(int)).to_csv(out + "orders_wednesday.csv", index=False)  # cents

# three different sources for section 1.2
allorders = pd.concat([mon, tue, wed])
con = sqlite3.connect(out + "shop_app.db")
customers.assign(signup_date=customers.signup_date.dt.strftime("%Y-%m-%d")).to_sql("customers", con, if_exists="replace", index=False)
allorders.to_sql("orders", con, if_exists="replace", index=False)
con.close()
ret = allorders[allorders.status == "returned"].sample(frac=0.8, random_state=3)
pd.DataFrame({"order_id": ret.order_id, "reason": rng.choice(["damaged", "wrong size", "changed mind", "late"], len(ret)),
              "refund": ret.amount}).to_csv(out + "partner_returns.csv", index=False)
with open(out + "web_events.jsonl", "w") as f:
    for i in range(900):
        d = str(rng.choice(["2025-03-03", "2025-03-04", "2025-03-05"]))
        f.write(json.dumps({"event": str(rng.choice(["page_view", "page_view", "add_to_cart", "checkout"])),
                            "customer_id": int(rng.choice(customers.customer_id)), "day": d,
                            "device": {"type": str(rng.choice(["phone", "laptop"])), "country": str(rng.choice(["Canada", "Germany", "Brazil"]))}}) + "\n")
print("files written")
