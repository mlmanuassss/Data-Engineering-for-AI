# quality.py: data checks as small functions (companion repo: ch07/quality.py)
import pandas as pd

def result(name, passed, detail, level="error"):     # the answer of one check
    return {"check": name, "level": level, "passed": bool(passed), "detail": detail}

def columns_present(frame, columns):                 # did the columns we need arrive?
    missing = sorted(set(columns) - set(frame.columns))
    return result("expected columns", not missing,
                  f"missing {missing}" if missing else "all there")

def is_unique(frame, column):                        # no value may appear twice
    n = int(frame[column].duplicated().sum())
    return result(f"{column} unique", n == 0, f"{n} repeats")

def in_range(frame, column, low, high):              # numbers inside sensible limits
    n = int((~frame[column].dropna().between(low, high)).sum())
    return result(f"{column} from {low} to {high}", n == 0, f"{n} outside")

def one_of(frame, column, allowed):                  # only values we have a name for
    n = int((~frame[column].isin(allowed)).sum())
    return result(f"{column} is a known value", n == 0, f"{n} unknown")

def all_known(frame, column, known):                 # every value is in another table
    n = int((~frame[column].dropna().isin(known)).sum())
    return result(f"{column} exists in its table", n == 0, f"{n} unknown")

def not_after(frame, column, day):                   # nothing may happen in the future
    n = int((frame[column] > pd.Timestamp(day)).sum())
    return result(f"{column} not after {day}", n == 0, f"{n} later")

def empty_share(frame, column, limit, level="warn"): # a few empty values are normal
    share = float(frame[column].isna().mean())
    return result(f"{column} empty less than {limit:.0%}", share < limit,
                  f"{share:.1%} empty", level)

# ---- part 2: checks against history

def near_usual(name, value, history, tolerance, level="error"):
    usual = float(pd.Series(history).median())       # what a normal day looks like
    low, high = usual * (1 - tolerance), usual * (1 + tolerance)
    return result(name, low <= value <= high,
                  f"{value:,.1f}, usual {usual:,.1f}", level)

def gate(results):                                   # stop the run on any failed error
    failed = [r for r in results if not r["passed"] and r["level"] == "error"]
    if failed:
        names = "; ".join(f"{r['check']} ({r['detail']})" for r in failed)
        raise ValueError("data quality gate stopped the run: " + names)
    return results

# ---- part 3: the checks for one day of Harbor and Home orders

def check_raw(raw, day, usual_rows):                 # before any cleaning
    results = [columns_present(raw, ["order_id", "customer_id", "product_id",
                                     "quantity", "amount", "order_date", "status"])]
    if results[0]["passed"]:                         # the rest needs the columns
        results.append(is_unique(raw, "order_id"))
        results.append(near_usual("row count", len(raw), usual_rows, 0.4))
    return results

def check_clean(clean, day, customers, products, usual_amount):   # after cleaning
    return [
        in_range(clean, "amount", 0.01, 1000),
        in_range(clean, "quantity", 1, 20),
        one_of(clean, "status", {"completed", "returned", "cancelled"}),
        all_known(clean, "customer_id", customers),
        all_known(clean, "product_id", products),
        not_after(clean, "order_date", day),
        empty_share(clean, "customer_id", 0.05),
        near_usual("average amount", float(clean["amount"].mean()), usual_amount, 0.3),
    ]
