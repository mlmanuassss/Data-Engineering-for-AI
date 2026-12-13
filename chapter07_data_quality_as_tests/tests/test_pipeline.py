# tests/test_pipeline.py: tests for Chapter 4's transform (companion repo: ch07/tests)
import pandas as pd
from pipeline import clean_orders

KNOWN = {"P001", "P002"}                              # products that exist in the tests

def orders(*rows):                                    # build a tiny raw orders table
    columns = ["order_id", "customer_id", "product_id", "quantity", "amount",
               "order_date", "status", "source_file"]
    return pd.DataFrame(list(rows), columns=columns)

GOOD = ["1", "1001", "P001", "2", "40.00", "2025-03-03", "completed", "a.csv"]

def test_a_good_row_is_kept():
    clean, rejects, stats = clean_orders(orders(GOOD), KNOWN)
    assert len(clean) == 1 and len(rejects) == 0

def test_status_spellings_are_made_equal():
    row = GOOD[:6] + [" COMPLETED ", "a.csv"]
    clean, rejects, stats = clean_orders(orders(row), KNOWN)
    assert list(clean["status"]) == ["completed"]

def test_newest_copy_of_an_order_wins():
    later = GOOD[:6] + ["returned", "b.csv"]
    clean, rejects, stats = clean_orders(orders(GOOD, later), KNOWN)
    assert list(clean["status"]) == ["returned"] and stats["duplicates removed"] == 1

def test_each_bad_row_is_rejected_once_with_a_reason():
    no_qty = ["2", "1002", "P001", "", "10.00", "2025-03-03", "completed", "a.csv"]
    minus = ["3", "1003", "P001", "1", "-1.00", "2025-03-03", "completed", "a.csv"]
    ghost = ["4", "1004", "P999", "1", "10.00", "2025-03-03", "completed", "a.csv"]
    clean, rejects, stats = clean_orders(orders(no_qty, minus, ghost), KNOWN)
    assert sorted(rejects["reject_reason"]) == [
        "impossible amount", "missing quantity", "unknown product"]

def test_every_row_is_accounted_for():
    twice = GOOD[:6] + ["returned", "b.csv"]
    bad = ["5", "1005", "P999", "1", "5.00", "2025-03-03", "completed", "a.csv"]
    clean, rejects, stats = clean_orders(orders(GOOD, twice, bad), KNOWN)
    assert stats["rows in"] == (stats["duplicates removed"] + stats["rejected"]
                                + stats["clean"])
