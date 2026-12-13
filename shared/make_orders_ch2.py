import pandas as pd
import numpy as np                    # numbers and random data

rng = np.random.default_rng(7)        # fixed seed so every reader gets the same data
n = 500_000                           # half a million order lines
days = pd.date_range("2024-01-01", "2025-06-30")   # 547 days of trading
orders = pd.DataFrame({
    "order_id": np.arange(1_000_001, 1_000_001 + n),          # a running number
    "customer_id": rng.integers(1001, 51_000, n),             # 50,000 customers
    "product_id": rng.choice([f"P{i:03d}" for i in range(1, 41)], n),   # 40 products
    "quantity": rng.integers(1, 5, n),                         # 1 to 4 items
    "amount": np.round(rng.uniform(5, 250, n), 2),             # money, in dollars
    "order_date": rng.choice(days, n),                         # a day for each order
    "country": rng.choice(["Canada", "Germany", "Brazil", "Japan", "Kenya",
                           "Spain", "Australia"], n),          # 7 countries
    "channel": rng.choice(["web", "mobile app", "marketplace"], n),   # where from
    "status": rng.choice(["completed", "returned", "cancelled"], n,
                         p=[0.88, 0.08, 0.04]),                # mostly completed
    "note": rng.choice(["", "gift wrap", "leave at door", "call before delivery"], n),
})
orders = orders.sort_values(["order_date", "order_id"]).reset_index(drop=True)  # by day
print(orders.shape)                   # rows and columns
show = ["order_id", "customer_id", "amount", "order_date", "status"]   # a few columns
print(orders[show].head(3))           # the first three rows

orders.to_parquet("orders.parquet")
