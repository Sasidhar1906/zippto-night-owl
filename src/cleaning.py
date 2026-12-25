"""Clean the raw orders, one issue at a time, and keep a record of every correction.

The files in data/raw are only read, never written.
"""
import json

import numpy as np
import pandas as pd

from src.config import CITY_MAP, DATA_START, HOUR_BANDS, LAUNCH, NIGHT_END_HOUR, RAW


def load_raw():
    """Read every file. Orders are read as text so nothing is changed silently on the way in."""
    return {
        "orders": pd.read_csv(RAW / "orders.csv", dtype=str, keep_default_na=False),
        "customers": pd.read_csv(RAW / "customers.csv", parse_dates=["signup_date"]),
        "stores": pd.read_csv(RAW / "stores.csv"),
        "riders": pd.read_csv(RAW / "riders.csv"),
        "assignment": pd.read_csv(RAW / "experiment_assignment.csv"),
        "rider_cost": pd.read_csv(RAW / "cost_rider_by_hour.csv"),
        "cost_sheet": json.loads((RAW / "cost_sheet.json").read_text()),
    }


def to_ist(created_at):
    """Text timestamps ending in Z are UTC, so add 5 h 30 min. The rest are already IST."""
    is_utc = created_at.str.endswith("Z")
    clock = pd.to_datetime(created_at.str.rstrip("Z").str.replace("T", " "), format="%Y-%m-%d %H:%M:%S")
    return clock + pd.to_timedelta(np.where(is_utc, 330, 0), unit="min"), is_utc


def hour_band(hours):
    labels = pd.Series("", index=hours.index)
    for name, start, end in HOUR_BANDS:
        labels[(hours >= start) & (hours < end)] = name
    return labels


def clean_orders(raw):
    """Return (clean delivered orders, data-quality report, validation checks)."""
    df = raw["orders"].copy()
    report, checks = [], []

    def log(issue, affected, fix, before, after):
        report.append({"issue": issue, "rows_affected": int(affected), "correction": fix,
                       "rows_before": int(before), "rows_after": int(after)})

    def check(name, passed, detail):
        checks.append({"check": name, "result": "Pass" if passed else "FAIL", "detail": detail})

    raw_rows = len(df)

    # 1. Data types. Empty text becomes a missing number.
    for col in ["gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"]:
        df[col] = pd.to_numeric(df[col].replace("", np.nan))
    df["is_test"] = df["is_test"] == "True"

    # 2. City names: 13 spellings become 4.
    clean_city = df["city"].str.strip().str.lower().map(CITY_MAP)
    log("Inconsistent city names", (clean_city != df["city"]).sum(),
        f"Mapped {df['city'].nunique()} spellings to 4 cities", raw_rows, raw_rows)
    df["city"] = clean_city
    check("Every city spelling is recognised", df["city"].notna().all(), f"{df['city'].isna().sum()} unmapped")
    store_city = df["store_id"].map(raw["stores"].set_index("store_id")["city"])
    check("Order city matches the store's city", (store_city == df["city"]).all(),
          f"{(store_city != df['city']).sum()} mismatches")

    # 3. Time zones. This must happen before night/day is decided.
    raw_clock = pd.to_datetime(df["created_at"].str.rstrip("Z").str.replace("T", " "))
    df["created_ist"], is_utc = to_ist(df["created_at"])
    switched = (raw_clock.dt.hour < NIGHT_END_HOUR) != (df["created_ist"].dt.hour < NIGHT_END_HOUR)
    log("UTC timestamps mixed with IST", is_utc.sum(),
        f"Added 5 h 30 min to rows ending in Z ({switched.sum():,} would sit in the wrong night/day group)",
        raw_rows, raw_rows)
    check("UTC rows are exactly the legacy_pos rows", (is_utc == (df["source_system"] == "legacy_pos")).all(),
          f"{is_utc.sum():,} UTC rows")

    # 4. Duplicates. Most pairs are one order logged by both systems, so compare after the time fix.
    business_cols = ["customer_id", "store_id", "city", "created_ist", "status", "gmv", "discount", "delivery_fee"]
    copies = df[df["order_id"].duplicated(keep=False)]
    conflicts = (copies.groupby("order_id")[business_cols].nunique() > 1).any(axis=1).sum()
    check("Copies of the same order agree with each other", conflicts == 0, f"{conflicts} conflicting pairs")
    before = len(df)
    df = df.drop_duplicates("order_id")
    log("Duplicate order rows", before - len(df), "Kept one row per order_id", before, len(df))

    # 5. Test orders.
    before = len(df)
    df = df[~df["is_test"]]
    log("Test orders", before - len(df), "Removed rows flagged is_test", before, len(df))

    # 6. Refunds: negative rows with id '<order_id>-R', stamped 6 hours after the order.
    before = len(df)
    refunds = df[df["status"] == "REFUNDED"].copy()
    refunds["order_id"] = refunds["order_id"].str.removesuffix("-R")
    df = df[df["status"] != "REFUNDED"]
    log("Refunds stored as negative rows", len(refunds),
        "Moved the amount onto the original order, so it keeps the order's hour and week", before, len(df))

    # 7. Cancelled orders.
    before = len(df)
    df = df[df["status"] == "DELIVERED"].copy()
    log("Cancelled orders", before - len(df), "Excluded: never delivered, so no sale or delivery time", before, len(df))

    refund_amount = -refunds.set_index("order_id")["gmv"]
    check("Every refund belongs to one delivered order",
          refunds["order_id"].is_unique and refunds["order_id"].isin(df["order_id"]).all(), f"{len(refunds):,} refunds")
    df["refund_amount"] = df["order_id"].map(refund_amount).fillna(0.0)
    check("No refund is larger than its order", (df["refund_amount"] <= df["gmv"] + 0.01).all(),
          f"{(df['refund_amount'] > df['gmv'] + 0.01).sum()} larger")

    # 8. Missing and invalid values.
    no_promo = (df["promo_code"] == "").sum()
    log("Empty promo_code", no_promo, "Kept: an empty value means no promo was used", len(df), len(df))
    df["promo_code"] = df["promo_code"].replace("", "None")
    needed = ["customer_id", "store_id", "gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"]
    check("No missing values in delivered orders", df[needed].notna().all().all(), f"{len(needed)} columns checked")
    check("Amounts are valid", ((df["gmv"] > 0) & (df["discount"] >= 0) & (df["discount"] <= df["gmv"])).all(),
          "GMV above 0, discount between 0 and GMV")
    check("Every customer has one experiment group",
          raw["assignment"]["customer_id"].is_unique and df["customer_id"].isin(raw["assignment"]["customer_id"]).all(),
          f"{len(raw['assignment']):,} assigned users")

    # Columns used by the analysis.
    df["order_date"] = df["created_ist"].dt.normalize()
    df["week_no"] = (df["order_date"] - DATA_START).dt.days // 7 + 1
    df["hour"] = df["created_ist"].dt.hour
    df["hour_band"] = hour_band(df["hour"])
    df["period"] = np.where(df["hour"] < NIGHT_END_HOUR, "night", "day")
    df["since_launch"] = (df["created_ist"] >= LAUNCH).astype(int)
    df["on_time"] = (df["delivered_minutes"] <= df["promised_minutes"]).astype(int)
    df["experiment_group"] = df["customer_id"].map(raw["assignment"].set_index("customer_id")["experiment_group"])
    check("Dates fall inside the 16 weeks", df["week_no"].between(1, 16).all(),
          f"{df['order_date'].min():%d %b} to {df['order_date'].max():%d %b %Y}")
    is_night = df["period"] == "night"
    early = (is_night & (df["since_launch"] == 0)).sum()
    check("No night orders before launch", early == 0, f"{early} found. Wrong time zones would show up here")
    night_stores = raw["stores"].loc[raw["stores"]["night_enabled"], "store_id"]
    outside = (~df.loc[is_night, "store_id"].isin(night_stores)).sum()
    check("Night orders come only from night stores", outside == 0, f"{outside} from other stores")
    removed = sum(r["rows_before"] - r["rows_after"] for r in report)
    check("Every raw row is accounted for", raw_rows - removed == len(df),
          f"{raw_rows:,} raw - {removed:,} removed = {len(df):,} delivered")

    df = df.sort_values("created_ist").reset_index(drop=True)
    return df.drop(columns=["created_at", "source_system", "status", "is_test", "rider_id"]), \
        pd.DataFrame(report), pd.DataFrame(checks)
