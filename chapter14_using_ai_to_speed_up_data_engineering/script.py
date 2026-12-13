# Chapter 14: Using AI to Speed Up Data Engineering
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
import make_data_ch4   # the data of Chapter 4

# %% cell c01
import os, re, glob, textwrap
import textwrap
import numpy as np
import pandas as pd
import duckdb
from openai import OpenAI
import pipeline as p                                  # the pipeline of Chapters 4 and 5
import fake_catalogue_api

# the model is reached through the same client library as before; the key comes from
# the environment and is never written in the notebook
client = OpenAI(api_key=os.environ["ANTHROPIC_API_KEY"],
                base_url="https://api.anthropic.com/v1/")
MODEL = "claude-haiku-5-5"
used = {"calls": 0, "in": 0, "out": 0}                # a meter for tokens

def ask(prompt, system="You are a careful data engineer.", model=MODEL):
    reply = client.chat.completions.create(
        model=model, max_tokens=8000,
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": prompt}])
    used["calls"] += 1
    used["in"] += reply.usage.prompt_tokens
    used["out"] += reply.usage.completion_tokens
    return reply.choices[0].message.content

def code_of(text):
    # the first fenced block of code in the reply, or the whole reply
    blocks = re.findall(r"```(?:python)?\n(.*?)```", text, re.S)
    return blocks[0] if blocks else text.replace("```python", "").replace("```", "")

fake_catalogue_api.start()                            # the product service of Chapter 4
raw = p.extract_orders("exports")                     # 2,038 order rows, all text
products = p.extract_products("http://127.0.0.1:8765")
known = set(products["product_id"])
reference, rejects, stats = p.clean_orders(raw, known)     # the pipeline we trust
print("reference pipeline:", stats)
print("model says:", ask("Reply with one short sentence: what is a data pipeline?"))

# %% cell c02
def run_tests(func):
    # seven checks on whatever clean_orders the model wrote; each is True or False
    results = {}
    before = raw.copy()
    try:
        out = func(raw.copy(), known)
        clean = out[0] if isinstance(out, tuple) else out
        results["runs without error"] = True
    except Exception as e:
        return {"runs without error": False}
    ids = pd.to_numeric(clean["order_id"], errors="coerce")
    results["one row per order"] = bool(ids.is_unique)
    status = clean["status"].astype(str)
    results["tidy status spelling"] = set(status.unique()) <= {"completed", "returned",
                                                               "cancelled"}
    qty = pd.to_numeric(clean["quantity"], errors="coerce")
    amt = pd.to_numeric(clean["amount"], errors="coerce")
    results["no missing quantity, amount over 0"] = bool(qty.notna().all()
                                                         and (amt > 0).all())
    results["only known products"] = bool(clean["product_id"].isin(known).all())
    results["same orders as the reference"] = (
        set(ids.astype("Int64")) == set(reference["order_id"]))
    results["input table untouched"] = raw.equals(before)
    return results

def trial(prompt, n=5, model=MODEL):
    table = []
    for i in range(n):
        code = code_of(ask(prompt, model=model))
        space = {"pd": pd, "np": np}
        try:
            exec(code, space)
            res = run_tests(space["clean_orders"])
        except Exception as e:
            res = {"runs without error": False}
        table.append(res)
    return pd.DataFrame(table).reindex(columns=list(run_tests(p.clean_orders).keys()))

vague = ("Write a Python function clean_orders(raw, known_products) that cleans a pandas "
         "table of shop orders. The columns are order_id, customer_id, product_id, "
         "quantity, amount, order_date, status and source_file, all read as text. "
         "Return the clean table. Reply with the code only.")
r_vague = trial(vague)
print("vague request, 5 attempts: tests passed in each attempt (of 7)")
print(r_vague.sum(axis=1).tolist())
print("\ntimes each test passed out of 5:")
print(r_vague.sum().to_string())

# %% cell c03
# the same job, but now with the rules written out and three real rows as examples
sample = raw.sample(3, random_state=1).to_string(index=False)
precise = f"""Write a Python function clean_orders(raw, known_products) for pandas.
The input table has these columns, all text: order_id, customer_id, product_id,
quantity, amount, order_date, status, source_file. Here are three real rows:
{sample}
Rules, in this order:
1. status: strip spaces and make it lower case (so 'COMPLETED ' becomes 'completed').
2. order_id and quantity become whole numbers, amount a decimal, order_date a date.
3. An order may be exported again in a later file. Sort by source_file and keep only
   the LAST copy of each order_id. Do not drop any other rows at this step.
4. Reject (do not delete silently) rows with a missing quantity, an amount of 0 or
   less, or a product_id that is not in known_products.
Return a tuple (clean, rejected). clean has the same columns without source_file.
Do not change the input table. Reply with the code only."""
r_precise = trial(precise)
print("precise request, 5 attempts: tests passed in each attempt (of 7)")
print(r_precise.sum(axis=1).tolist())
print("\ntimes each test passed out of 5:")
print(r_precise.sum().to_string())

# %% cell c04
# a small warehouse like Chapter 4's, built from the tables we already trust
db = duckdb.connect()                                  # a throwaway database in memory
customers = p.clean_customers(p.extract_customers("shop_app.db"))
db.register("o", reference); db.register("pr", p.clean_products(products))
db.register("cu", customers)
for name, src in [("fact_orders", "o"), ("dim_products", "pr"), ("dim_customers", "cu")]:
    db.execute(f"CREATE TABLE {name} AS SELECT * FROM {src}")
# the schema text is what the model will be shown, so it knows the real column names
schema = ""
for name in ["fact_orders", "dim_products", "dim_customers"]:
    cols = [f"{r[0]} {r[1]}" for r in db.execute(f"DESCRIBE {name}").fetchall()]
    schema += f"{name}({', '.join(cols)})\n"
print(schema)

# %% cell c05
# six business questions, each with a query we wrote and checked by hand
questions = {
 "Revenue from completed orders":
   "SELECT round(sum(amount),2) FROM fact_orders WHERE status='completed'",
 "Number of returned orders":
   "SELECT count(*) FROM fact_orders WHERE status='returned'",
 "Top category by completed revenue":
   """SELECT p.category FROM fact_orders o JOIN dim_products p USING(product_id)
      WHERE o.status='completed' GROUP BY 1 ORDER BY sum(o.amount) DESC LIMIT 1""",
 "Customers with no orders":
   """SELECT count(*) FROM dim_customers c WHERE NOT EXISTS
      (SELECT 1 FROM fact_orders o WHERE o.customer_id=c.customer_id)""",
 "Average order amount, completed":
   "SELECT round(avg(amount),2) FROM fact_orders WHERE status='completed'",
 "Busiest day by number of orders":
   """SELECT cast(order_date AS date) FROM fact_orders
      GROUP BY 1 ORDER BY count(*) DESC, 1 LIMIT 1""",
}
def one_value(sql):
    value = db.execute(sql).fetchall()[0][0]          # first cell of the result
    return str(round(value, 2)) if isinstance(value, float) else str(value)
truth = {q: one_value(s) for q, s in questions.items()}

def sql_of(text):
    blocks = re.findall(r"```(?:sql)?\n(.*?)```", text, re.S)
    return (blocks[0] if blocks else text).strip().rstrip(";")

score = {}
for q in questions:
    prompt = (f"Tables in DuckDB:\n{schema}\nWrite one DuckDB SQL query that answers: "
              f"{q}. Return a single value. Reply with the SQL only.")
    ok = 0
    for i in range(3):                                 # three tries per question
        try:
            ok += one_value(sql_of(ask(prompt))) == truth[q]
        except Exception:
            pass                                   # a query that fails counts as wrong
    score[q] = ok
    print(f"{ok}/3  {q}  (answer {truth[q]})")

# %% cell c06
# a pipeline with four planted problems, shown to the model for review
buggy = '''
import requests, duckdb
API_KEY = "sk_live_51Hx9exampleonly"
def extract(day):
    r = requests.get("https://api.shop.example/orders?day=" + day,
                     headers={"Authorization": API_KEY})
    return r.json()
def load(rows, day):
    con = duckdb.connect("warehouse.duckdb")
    con.execute(f"DELETE FROM fact_orders WHERE day = '{day}'")
    for row in rows:
        con.execute("INSERT INTO fact_orders VALUES (?, ?, ?)", row)
    con.execute("INSERT INTO run_log SELECT * FROM staging")
'''
planted = {"secret in code": ["secret", "api_key", "hard-coded",
                           "hardcoded", "hard coded"],
           "no timeout": ["timeout"],
           "SQL injection": ["injection", "f-string", "f string", "parameter"],
           "repeat run doubles": ["idempot", "duplicate", "twice", "double"]}
prompt = "Review this pipeline code. List each problem in one line.\n" + buggy
for model in ["claude-haiku-5-5", "claude-sonnet-5-5"]:
    review = ask(prompt, model=model)
    found = [k for k, words in planted.items() if any(w in review.lower() for w in words)]
    print(model, "found", len(found), "of 4:", ", ".join(found))
    print(textwrap.shorten(review.replace("\n", " "), 300))

# %% cell c07
# before any text leaves the building, hide emails and card numbers
def redact(text):
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "<EMAIL>", text)        # email addresses
    text = re.sub(r"\b(?:\d[ -]?){12,15}\d\b", "<CARD>", text)          # card numbers
    return text
row = "Maya (maya@harborhome.example) paid with 4111 1111 1111 1111 for order 600123"
print(redact(row))
# cost of everything in this chapter, at Haiku prices of $0.10 and $0.50 per million
cost = used["in"] / 1e6 * 0.10 + used["out"] / 1e6 * 0.50
print(f"{used['calls']} calls, {used['in']:,} tokens in, {used['out']:,} out")
print(f"about ${cost:.4f} (some calls used Sonnet, so this is a floor)")

# %% cell c09
import re                                              # the standard text search tools
# 1. A new rule: also hide phone numbers like 555-0142 before text is sent to a model
def redact(text):
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "<EMAIL>", text)   # email addresses
    text = re.sub(r"\b\d{3}-\d{4}\b", "<PHONE>", text)           # short phone numbers
    return text
print(redact("Call Sam on 555-0142 or write to sam@harborhome.example"))
# 2. What would a daily AI step cost? Use the average call of this chapter
calls, tokens_in, tokens_out = 31, 7980, 33536         # the totals printed above
per_call = (tokens_in / 1e6 * 0.10 + tokens_out / 1e6 * 0.50) / calls
print(f"one call costs about ${per_call:.5f}")
print(f"10,000 calls a day for 30 days: ${per_call * 10000 * 30:,.2f}")
