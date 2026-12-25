"""The 12 answers, calculated three ways: SQL, Pandas, and plain Python straight from the raw CSV."""
import csv
import json
import re
from collections import Counter
from datetime import datetime, timedelta

import pytest

from src import questions
from src.config import DB_FILE, RAW


def close(a, b):
    if isinstance(a, dict):
        assert set(a) == set(b)
        return all(close(a[k], b[k]) for k in a)
    return a == pytest.approx(b, abs=0.011)


def plain_python_answers():
    """Uses none of the project's code, so a mistake there cannot hide here."""
    names = {"bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru", "mumbai": "Mumbai", "bombay": "Mumbai",
             "gurugram": "Gurugram", "gurgaon": "Gurugram", "hyderabad": "Hyderabad", "hyd": "Hyderabad"}
    rows = list(csv.DictReader(open(RAW / "orders.csv", encoding="utf-8")))
    rider = {int(r["hour"]): float(r["rider_cost_per_order"]) for r in csv.DictReader(open(RAW / "cost_rider_by_hour.csv"))}
    cost = json.load(open(RAW / "cost_sheet.json"))
    group = {r["customer_id"]: r["experiment_group"] for r in csv.DictReader(open(RAW / "experiment_assignment.csv"))}
    night_stores = {r["store_id"]: r["city"] for r in csv.DictReader(open(RAW / "stores.csv")) if r["night_enabled"] == "True"}

    seen, delivered, refunds = set(), [], {}
    for r in rows:
        if r["order_id"] in seen:
            continue
        seen.add(r["order_id"])
        if r["is_test"] == "True":
            continue
        if r["status"] == "REFUNDED":
            refunds[r["order_id"][:-2]] = -float(r["gmv"])
        elif r["status"] == "DELIVERED":
            delivered.append(r)

    n, gmv, refunded, on_time, margin = Counter(), Counter(), Counter(), Counter(), Counter()
    net, city_n, city_margin, per_customer = Counter(), Counter(), Counter(), Counter()
    for r in delivered:
        text = r["created_at"]
        when = datetime.fromisoformat(text.rstrip("Z").replace("T", " ")) + timedelta(minutes=330 if text.endswith("Z") else 0)
        if when < datetime(2026, 9, 28):
            continue
        p, city = "night" if when.hour < 4 else "day", names[r["city"].strip().lower()]
        value, back = float(r["gmv"]), refunds.get(r["order_id"], 0.0)
        earned = (cost["gross_margin_on_goods"] * (value - float(r["discount"])) + float(r["delivery_fee"])
                  - rider[when.hour] - cost["packaging_cost_per_order"])
        n[p] += 1; gmv[p] += value; refunded[p] += back; margin[p] += earned
        on_time[p] += float(r["delivered_minutes"]) <= float(r["promised_minutes"])
        net[city] += value - back
        if p == "night":
            city_n[city] += 1; city_margin[city] += earned; per_customer[r["customer_id"]] += 1
    for store, city in night_stores.items():                       # every night store pays for all 56 nights
        city_margin[city] -= 56 * cost["night_store_cost_per_store_per_night_inr"]
        margin["night"] -= 56 * cost["night_store_cost_per_store_per_night_inr"]
    size, orders = Counter(group.values()), Counter()
    for customer, count in per_customer.items():
        orders[group[customer]] += count
    rate = {g: orders[g] / size[g] for g in size}
    both = lambda f: {p: f(p) for p in ("night", "day")}
    return {1: len(delivered), 2: dict(net), 3: 100 * n["night"] / (n["night"] + n["day"]), 4: both(lambda p: gmv[p] / n[p]),
            5: both(lambda p: 100 * on_time[p] / n[p]), 6: both(lambda p: margin[p] / n[p]), 7: {c: city_margin[c] / city_n[c] for c in city_n},
            8: 100 * sum(c >= 2 for c in per_customer.values()) / len(per_customer), 9: both(lambda p: 100 * refunded[p] / gmv[p]),
            10: len(rows) - len(seen), 11: sum(r["created_at"].endswith("Z") for r in rows),
            12: {**rate, "lift_pct": 100 * (rate["free_delivery"] / rate["control"] - 1)}}


@pytest.fixture(scope="module")
def plain():
    return plain_python_answers()


@pytest.mark.parametrize("number", range(1, 13))
def test_saved_answer_matches_plain_python(number, plain, data):
    assert close(data["answers"][number], plain[number])


def test_pandas_matches_sql(data):
    pandas = questions.pandas_answers(data["orders"], data["store_nights"], data["users"])
    assert len(pandas) == 10                                       # questions 10 and 11 need the raw rows
    for number, answer in pandas.items():
        assert close(data["answers"][number], answer), number


@pytest.mark.skipif(not DB_FILE.exists(), reason="run python -m src.pipeline to build the database")
def test_sql_file_gives_the_saved_answers(data):
    assert questions.sql_answers(questions.run_sql()) == data["answers"]


def test_sql_stays_basic():
    queries = questions.load_queries()
    assert sorted(queries) == list(range(1, 13))
    for query in queries.values():
        assert not re.search(r"\bWITH\b|\bOVER\s*\(|\(\s*SELECT\b", query, flags=re.I)
