"""Run the 12 SQL queries and put each result into words."""
import re
import sqlite3

import pandas as pd

from src.config import CONTROL, DB_FILE, FREE, SQL
from src.formatting import indian_number, percent, rupees, rupees_short

TITLES = {
    1: "Delivered orders after cleaning", 2: "Net GMV by city since launch", 3: "Night share of orders",
    4: "Average order value, night and day", 5: "On-time delivery, night and day",
    6: "Contribution margin per order", 7: "City with the worst night margin", 8: "Night repeat rate",
    9: "Refund rate, night and day", 10: "Duplicate order rows removed", 11: "Raw rows stamped in UTC",
    12: "Free delivery: night orders per assigned user",
}
FORMULAS = {
    1: "Rows left after removing duplicates, test, refund and cancelled rows",
    2: "Sum of GMV - sum of refunds",
    3: "Night orders ÷ all orders × 100",
    4: "Sum of GMV ÷ number of orders",
    5: "Orders with delivered minutes ≤ promised minutes ÷ all orders × 100",
    6: "(22% × (GMV - discount) + delivery fee - rider - packaging - night store cost) ÷ orders",
    7: "Same formula as question 6, night orders only, for each city",
    8: "Customers with 2 or more night orders ÷ customers with at least 1 × 100",
    9: "Refunded GMV ÷ GMV × 100",
    10: "All raw rows - distinct order ids",
    11: "Raw rows whose timestamp ends in Z",
    12: "Night orders ÷ assigned users (zero-order users included); lift = free ÷ control - 1",
}


def load_queries():
    """Split the SQL file into {question number: query}."""
    parts = re.split(r"^-- Q(\d+)\..*$", (SQL / "business_questions.sql").read_text(encoding="utf-8"), flags=re.M)
    return {int(parts[i]): parts[i + 1].strip() for i in range(1, len(parts), 2)}


def run_sql():
    with sqlite3.connect(DB_FILE) as connection:
        results = {number: pd.read_sql_query(query, connection) for number, query in load_queries().items()}
    connection.close()
    return results


def pandas_answers(orders, store_nights, users, raw_orders=None):
    """The same answers in Pandas, written separately from the SQL so that one can check the other."""
    since = orders[orders["since_launch"] == 1]
    night, day = since[since["period"] == "night"], since[since["period"] == "day"]
    by_city = since.groupby("city")[["gmv", "refund_amount"]].sum()
    city_nights = store_nights.groupby("city")[["contribution", "night_orders"]].sum()
    counts = night["customer_id"].value_counts()
    per_user = users.groupby("experiment_group")["night_orders"].mean()
    both = lambda f: {"night": f(night), "day": f(day)}
    answers = {
        1: len(orders),
        2: (by_city["gmv"] - by_city["refund_amount"]).sort_values(ascending=False).round(2).to_dict(),
        3: round(100 * len(night) / len(since), 2),
        4: both(lambda d: round(d["gmv"].mean(), 2)),
        5: both(lambda d: round(100 * d["on_time"].mean(), 2)),
        6: {"night": round(store_nights["contribution"].sum() / len(night), 2),
            "day": round(day["contribution_margin"].mean(), 2)},
        7: (city_nights["contribution"] / city_nights["night_orders"]).sort_values().round(2).to_dict(),
        8: round(100 * (counts >= 2).mean(), 2),
        9: both(lambda d: round(100 * d["refund_amount"].sum() / d["gmv"].sum(), 2)),
        12: {FREE: round(per_user[FREE], 4), CONTROL: round(per_user[CONTROL], 4),
             "lift_pct": round(100 * (per_user[FREE] / per_user[CONTROL] - 1), 2)},
    }
    if raw_orders is not None:
        answers[10] = int(raw_orders["order_id"].duplicated().sum())
        answers[11] = int(raw_orders["created_at"].str.endswith("Z").sum())
    return answers


def sql_answers(results):
    """Reduce the SQL tables to the same shape as pandas_answers."""
    pairs = lambda n, key, value: dict(zip(results[n][key], results[n][value]))
    exp = results[12].set_index("experiment_group")
    rate = exp["night_orders"] / exp["assigned_users"]
    return {
        1: int(results[1].iloc[0, 0]), 2: pairs(2, "city", "net_gmv"),
        3: float(results[3]["night_share_pct"].iloc[0]),
        4: pairs(4, "period", "average_order_value"), 5: pairs(5, "period", "on_time_pct"),
        6: pairs(6, "period", "margin_per_order"), 7: pairs(7, "city", "margin_per_order"),
        8: float(results[8]["repeat_rate_pct"].iloc[0]), 9: pairs(9, "period", "refund_rate_pct"),
        10: int(results[10].iloc[0, 0]), 11: int(results[11].iloc[0, 0]),
        12: {**pairs(12, "experiment_group", "orders_per_user"),
             "lift_pct": round(100 * (rate[FREE] / rate[CONTROL] - 1), 2)},
    }


def describe(a):
    """{question: (answer in words, what it means)}. Every number is read from the answers."""
    cities, worst = list(a[2]), list(a[7])
    n_d = lambda q, f: f"Night {f(a[q]['night'])}, day {f(a[q]['day'])}"
    return {
        1: (indian_number(a[1]), "The base for every other answer."),
        2: ("; ".join(f"{i}. {c} {rupees_short(a[2][c])}" for i, c in enumerate(cities, 1)),
            f"{cities[0]} and {cities[1]} are the two large markets. {cities[2]} and {cities[3]} are close to each other."),
        3: (percent(a[3]), "About one order in six arrives in a four-hour window."),
        4: (n_d(4, rupees), f"A night basket is {rupees(a[4]['day'] - a[4]['night'], 0)} smaller, so it earns less to cover its costs."),
        5: (n_d(5, percent), "Night delivery is more punctual. Service quality is not the problem."),
        6: (n_d(6, rupees), "Each night order loses money after store cost; each day order makes money."),
        7: (f"{worst[0]} at {rupees(a[7][worst[0]])} per night order",
            f"{worst[1]} is almost as weak at {rupees(a[7][worst[1]])}. {worst[-1]} is near break-even at {rupees(a[7][worst[-1]])}."),
        8: (percent(a[8]), "Night buyers come back, but this alone does not show that nights caused the habit."),
        9: (n_d(9, percent), "A larger share of night sales is refunded. This is not in the margin above."),
        10: (indian_number(a[10]), "Left in, these would double-count orders and sales."),
        11: (indian_number(a[11]), "Read as IST, these orders would land 5.5 hours too early."),
        12: (f"Free delivery {a[12][FREE]:.4f}, control {a[12][CONTROL]:.4f}, lift {a[12]['lift_pct']:+.2f}%",
             "Free delivery raised night orders on average. The weekly view shows that the effect fades."),
    }
