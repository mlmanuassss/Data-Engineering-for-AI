# Chapter 1: What Data Engineers Do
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

# ---- data for this chapter (generated, not downloaded)
import make_data   # writes this chapter's files into the work folder

# %% cell c01
import pandas as pd   # pandas, the table tool from analysing data

# Monday's file: one file goes in and one number comes out
monday = pd.read_csv("orders_monday.csv")                  # load the shop app's export
print("Monday orders:", len(monday))                       # count the rows (orders)
print("Monday revenue:", round(monday["amount"].sum(), 2))  # add up every amount

# %% cell c02
try:
    # Tuesday's file, exactly the same code
    tuesday = pd.read_csv("orders_tuesday.csv")                # load the next day's export
    print("Tuesday revenue:", round(tuesday["amount"].sum(), 2))  # add up the amounts
except Exception as e:
    print('expected error in the book too:', type(e).__name__, e)

# %% cell c03
# Wednesday's file, exactly the same code again
wednesday = pd.read_csv("orders_wednesday.csv")            # load the third day's export
print("Wednesday revenue:", round(wednesday["amount"].sum(), 2))   # add up the amounts
print("Wednesday average order:", round(wednesday["amount"].mean(), 2))  # average order
print("Monday average order:", round(monday["amount"].mean(), 2))   # Monday, to compare

# %% cell c04
def check_orders(df):
    # stop the run if the amount column is missing
    assert "amount" in df.columns, "the column 'amount' is missing"
    # stop the run if the average order is far larger than this shop ever sees
    assert df["amount"].mean() < 200, "average order is above 200, cents?"
    return df                          # hand the table back if both checks pass

days = [("Monday", monday), ("Tuesday", tuesday), ("Wednesday", wednesday)]
for name, table in days:               # check each day's table in turn
    try:
        check_orders(table)            # run the two checks
        print(name, "passed")          # nothing was wrong
    except AssertionError as problem:
        print(name, "stopped:", problem)   # say exactly what was wrong

# %% cell c05
import sqlite3, json    # a database tool and a JSON tool from Python itself

def extract_orders():                  # source 1: the shop app's database
    con = sqlite3.connect("shop_app.db")                # open the database file
    orders = pd.read_sql("SELECT * FROM orders", con)   # ask for every order
    con.close()                        # always close the connection when done
    return orders                      # hand back the orders table

def extract_returns():                 # source 2: a file from the delivery partner
    return pd.read_csv("partner_returns.csv")           # read the CSV file

def extract_events():                  # source 3: website events, one per line
    with open("web_events.jsonl") as f:                 # open the text file
        records = [json.loads(line) for line in f]      # each line becomes a dictionary
    return pd.json_normalize(records)  # flatten nested records into columns

# %% cell c06
orders = extract_orders()              # run the three extract steps
returns = extract_returns()
events = extract_events()

print("orders: ", orders.shape)        # (rows, columns) of each source
print("returns:", returns.shape)
print("events: ", events.shape)
print(list(events.columns))            # the nested device record is now two columns

# %% cell c07
def transform(orders, returns, events):
    # one row per day: the number of orders and the revenue
    daily = orders.groupby("order_date").agg(
        orders=("order_id", "count"), revenue=("amount", "sum"))
    # refunds per day: match returns to their orders to learn the order date
    matched = orders.merge(returns, on="order_id")
    refunds = matched.groupby("order_date")["refund"].sum()
    # page views per day: keep the page_view events and count them
    views = events[events["event"] == "page_view"].groupby("day").size()
    daily["refunds"] = refunds         # add refunds, matched up by date
    daily["page_views"] = views        # add page views, matched up by date
    return daily.round(2).reset_index()    # make the date an ordinary column

daily = transform(orders, returns, events)   # run the transform step
print(daily)                           # show the finished table

# %% cell c08
def load(daily):
    con = sqlite3.connect("warehouse.db")   # the destination: a separate database
    daily.to_sql("daily_summary", con, if_exists="replace", index=False)  # write it
    con.close()                        # close the connection

load(daily)                            # run the load step

con = sqlite3.connect("warehouse.db")  # read it back like a dashboard would
query = "SELECT order_date, revenue, refunds FROM daily_summary"   # pick columns
print(pd.read_sql(query, con))         # run the query and show the result
print(con.close())

# %% cell c09
import numpy as np                     # numbers and random data
from sklearn.linear_model import LogisticRegression   # a simple classifier
from sklearn.preprocessing import StandardScaler       # puts features on one scale
from sklearn.pipeline import make_pipeline             # chains the steps together

rng = np.random.default_rng(5)         # fixed seed so the run repeats exactly
n = 4000                               # customers in our practice data
days_since = rng.exponential(40, n).round(1)   # days since each last order
orders_year = rng.poisson(4, n)        # orders each customer placed in a year
# the chance of buying again falls as days pass and rises with more past orders
chance = 1 / (1 + np.exp(-(1.2 - 0.045 * days_since + 0.25 * orders_year)))
buys_again = (rng.random(n) < chance).astype(int)      # 1 = bought again in 30 days
X = np.column_stack([days_since, orders_year])         # the features as a table

X_train, y_train = X[:3000], buys_again[:3000]         # 3,000 customers to learn from
X_test, y_test = X[3000:], buys_again[3000:]           # 1,000 customers to check on
model = make_pipeline(StandardScaler(), LogisticRegression())   # scale, then classify
model.fit(X_train, y_train)            # learn from the training customers
print("accuracy on clean data:", round(model.score(X_test, y_test), 3))  # check it

# %% cell c10
# a pipeline bug: the mobile app writes days_since in hours instead of days
X_bad = X_test.copy()                  # copy, so the clean table stays untouched
mobile = rng.random(len(X_bad)) < 0.25     # a quarter of customers use the mobile app
X_bad[mobile, 0] = X_bad[mobile, 0] * 24   # their recency is 24 times too large

print("customers affected:", int(mobile.sum()), "of", len(X_bad))   # how many
print("accuracy on buggy data:", round(model.score(X_bad, y_test), 3))  # same model
print("predicted to buy again, clean:", int(model.predict(X_test).sum()))
print("predicted to buy again, buggy:", int(model.predict(X_bad).sum()))

# %% cell c11
from sklearn.feature_extraction.text import TfidfVectorizer   # text into numbers
from sklearn.metrics.pairwise import cosine_similarity        # how alike two texts are

# the help centre index holds BOTH versions of the returns page,
# because nothing ever removed the old one
index = [
    ("returns policy, written January",
     "You can return any item within 30 days of delivery for a full refund."),
    ("returns policy, written March",
     "Items can be returned within 14 days of delivery. After that only faulty "
     "items are accepted."),
    ("delivery times",
     "Orders ship within two working days and arrive in five to seven days."),
]
texts = [text for _, text in index]    # just the words of each page
question = "How many days do I have to return an item?"   # a customer's question

vectorizer = TfidfVectorizer().fit(texts + [question])    # learn the vocabulary
page_scores = cosine_similarity(vectorizer.transform([question]),
                                vectorizer.transform(texts))[0]   # score every page
ranked = sorted(zip(index, page_scores), key=lambda pair: -pair[1])   # best first
for (title, _), score in ranked:       # show the pages from best to worst
    print(round(score, 3), title)
