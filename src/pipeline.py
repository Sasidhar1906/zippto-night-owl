"""Build everything from the raw files.   Run:  python -m src.pipeline"""
import json
import sqlite3
import time

import pandas as pd

from src import cleaning, experiment, questions, unit_economics as ue
from src.config import DB_FILE, PROCESSED

TABLES = ["orders", "store_nights", "customer_summary"]


def build_tables():
    raw = cleaning.load_raw()
    orders, report, checks = cleaning.clean_orders(raw)
    orders = ue.add_order_margin(orders, raw["rider_cost"], raw["cost_sheet"])
    store_nights = ue.build_store_nights(orders, raw["stores"], raw["cost_sheet"])
    orders = ue.add_store_cost(orders, store_nights)
    users = ue.build_customer_summary(orders, raw["customers"], raw["assignment"])
    return raw, {"orders": orders, "store_nights": store_nights, "customer_summary": users,
                 "data_quality_report": report, "validation_checks": checks}


def save_database(raw, tables):
    DB_FILE.unlink(missing_ok=True)
    connection = sqlite3.connect(DB_FILE)
    raw_cols = ["order_id", "created_at", "source_system", "city", "status", "is_test"]
    raw["orders"][raw_cols].to_sql("raw_orders", connection, index=False)
    for name in TABLES:
        table = tables[name].copy()
        for col in table.select_dtypes("datetime"):
            table[col] = table[col].astype(str)
        table.to_sql(name, connection, index=False)
    connection.commit()
    connection.close()


def run():
    PROCESSED.mkdir(parents=True, exist_ok=True)
    raw, tables = build_tables()
    failed = tables["validation_checks"].query("result != 'Pass'")
    if len(failed):
        raise ValueError(f"Data checks failed:\n{failed.to_string(index=False)}")

    save_database(raw, tables)
    for name in TABLES:
        tables[name].to_parquet(PROCESSED / f"{name}.parquet", index=False)
    tables["data_quality_report"].to_csv(PROCESSED / "data_quality_report.csv", index=False)
    tables["validation_checks"].to_csv(PROCESSED / "validation_checks.csv", index=False)

    # The bootstrap takes a few seconds, so its table is saved for the dashboard.
    experiment.effects(tables["customer_summary"]).to_csv(PROCESSED / "experiment_effects.csv")

    results = questions.run_sql()
    answers = questions.sql_answers(results)
    (PROCESSED / "business_answers.json").write_text(json.dumps(answers, indent=1), encoding="utf-8")
    return answers


def load_table(name):
    return pd.read_parquet(PROCESSED / f"{name}.parquet")


def load_effects():
    return pd.read_csv(PROCESSED / "experiment_effects.csv", index_col="metric")


def load_answers():
    text = (PROCESSED / "business_answers.json").read_text(encoding="utf-8")
    return {int(number): answer for number, answer in json.loads(text).items()}


if __name__ == "__main__":
    start = time.time()
    for number, (answer, _) in questions.describe(run()).items():
        print(f"Q{number:<3}{answer}".encode("ascii", "replace").decode())
    print(f"Built in {time.time() - start:.0f} seconds")
