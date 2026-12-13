# Makes the file for 8 March: 40 new orders, plus 3 earlier orders exported again (edited)
import pandas as pd, numpy as np
rng = np.random.default_rng(55)
prev = pd.read_csv("exports/orders_2025-03-07.csv", dtype=str)
new = pd.DataFrame({
    "order_id": [str(602001 + i) for i in range(40)],
    "customer_id": [str(int(rng.integers(1001, 1301))) for _ in range(40)],
    "product_id": [f"P{int(rng.integers(1, 41)):03d}" for _ in range(40)],
    "quantity": [str(int(rng.integers(1, 5))) for _ in range(40)],
    "order_date": "2025-03-08", "status": "completed"})
new["amount"] = [f"{float(rng.uniform(15, 220)):.2f}" for _ in range(40)]
edited = prev[prev["status"] == "completed"].head(3).copy()
edited["status"] = "returned"                       # three orders came back
out = pd.concat([new, edited])[["order_id","customer_id","product_id","quantity","amount","order_date","status"]]
out.to_csv("exports_later/orders_2025-03-08.csv", index=False)
print(len(out))
