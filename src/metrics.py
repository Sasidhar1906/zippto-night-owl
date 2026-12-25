"""Business metrics on any slice of the clean orders. The dashboard and the assistant both use these."""
import pandas as pd

from src.config import BAND_NAMES, CITIES, GOODS_MARGIN


def filter_orders(orders, cities=None, weeks=None, bands=None, groups=None, period=None):
    """An argument left as None means 'no filter'. weeks is a (first, last) pair."""
    keep = pd.Series(True, index=orders.index)
    if cities is not None:
        keep &= orders["city"].isin(cities)
    if weeks is not None:
        keep &= orders["week_no"].between(*weeks)
    if bands is not None:
        keep &= orders["hour_band"].isin(bands)
    if groups is not None:
        keep &= orders["experiment_group"].isin(groups)
    if period is not None:
        keep &= orders["period"] == period
    return orders[keep]


def summary(orders, by=None):
    """KPIs for the whole slice (one row), or one row for each value of `by`."""
    keys = by if by is not None else (lambda _: "all")
    grouped = orders.groupby(keys, observed=True)
    t = grouped.agg(
        orders=("order_id", "count"), gmv=("gmv", "sum"), refunds=("refund_amount", "sum"),
        discount=("discount", "sum"), delivery_fee=("delivery_fee", "sum"), net_revenue=("net_revenue", "sum"),
        rider_cost=("rider_cost", "sum"), packaging=("packaging_cost", "sum"), store_cost=("store_cost_share", "sum"),
        contribution=("contribution_margin", "sum"), on_time_pct=("on_time", "mean"))
    t["on_time_pct"] *= 100
    t["net_gmv"] = t["gmv"] - t["refunds"]
    t["aov"] = t["gmv"] / t["orders"]
    t["margin_per_order"] = t["contribution"] / t["orders"]
    t["refund_rate_pct"] = 100 * t["refunds"] / t["gmv"]
    return t


def kpis(orders):
    row = summary(orders).iloc[0].to_dict()
    row["night_share_pct"] = 100 * (orders["period"] == "night").mean()
    row["repeat_rate_pct"] = night_repeat_rate(orders)
    return row


def night_repeat_rate(orders):
    """Of customers with a night order in this slice, the % with two or more. None if there are none."""
    counts = orders.loc[orders["period"] == "night", "customer_id"].value_counts()
    counts = counts[counts > 0]
    return 100 * (counts >= 2).mean() if len(counts) else None


def promo_comparison(night_orders):
    """Night orders with and without the NIGHT15 discount."""
    used = night_orders["discount"].gt(0).map({True: "With NIGHT15", False: "Without a discount"})
    t = summary(night_orders, used)
    t["share_pct"] = 100 * t["orders"] / t["orders"].sum()
    t["discount_per_order"] = t["discount"] / t["orders"]
    t["before_store_per_order"] = (t["contribution"] + t["store_cost"]) / t["orders"]
    t["full_discount_per_order"] = t["before_store_per_order"] - (1 - GOODS_MARGIN) * t["discount_per_order"]
    return t


def margin_steps(orders):
    """Per-order build-up from goods margin to contribution margin."""
    t = summary(orders).iloc[0]
    n = t["orders"]
    fee = t["delivery_fee"] / n
    return pd.DataFrame([
        ("Goods margin after discount", t["net_revenue"] / n - fee), ("Delivery fee", fee),
        ("Rider", -t["rider_cost"] / n), ("Packaging", -t["packaging"] / n),
        ("Night store", -t["store_cost"] / n), ("Contribution margin", t["margin_per_order"]),
    ], columns=["step", "rupees_per_order"])


def in_order(table, names):
    return table.reindex([n for n in names if n in table.index])


def city_order(table):
    return in_order(table, CITIES)


def band_order(table):
    return in_order(table, BAND_NAMES)
