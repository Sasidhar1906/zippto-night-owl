"""Contribution margin, using the cost sheet.

    net revenue         = 22% x (GMV - discount) + delivery fee
    margin before store = net revenue - rider cost - packaging           (changes with every order)
    contribution margin = margin before store - night store cost         (Rs 2,300 per store per night, fixed)

Refunds are shown separately. The brief's formula does not subtract them, so neither does this one.
"""
import pandas as pd

from src.config import LAST_DAY, LAUNCH, LAUNCH_WEEK


def add_order_margin(orders, rider_cost, cost_sheet):
    df = orders.copy()
    df["net_revenue"] = cost_sheet["gross_margin_on_goods"] * (df["gmv"] - df["discount"]) + df["delivery_fee"]
    df["rider_cost"] = df["hour"].map(rider_cost.set_index("hour")["rider_cost_per_order"])
    df["packaging_cost"] = cost_sheet["packaging_cost_per_order"]
    df["margin_before_store"] = df["net_revenue"] - df["rider_cost"] - df["packaging_cost"]
    return df


def build_store_nights(orders, stores, cost_sheet):
    """One row for every night store on every night since launch, even if it sold nothing that night."""
    night_stores = stores.loc[stores["night_enabled"], ["store_id", "city"]]
    nights = pd.DataFrame({"order_date": pd.date_range(LAUNCH, LAST_DAY)})
    grid = night_stores.merge(nights, how="cross")

    night = orders[(orders["period"] == "night") & (orders["since_launch"] == 1)]
    totals = night.groupby(["store_id", "order_date"], as_index=False).agg(
        night_orders=("order_id", "count"), gmv=("gmv", "sum"), discount=("discount", "sum"),
        margin_before_store=("margin_before_store", "sum"))

    grid = grid.merge(totals, on=["store_id", "order_date"], how="left")
    totals_cols = ["night_orders", "gmv", "discount", "margin_before_store"]
    grid[totals_cols] = grid[totals_cols].fillna(0)
    grid["night_orders"] = grid["night_orders"].astype(int)
    grid["store_cost"] = cost_sheet["night_store_cost_per_store_per_night_inr"]
    grid["contribution"] = grid["margin_before_store"] - grid["store_cost"]
    grid["week_no"] = (grid["order_date"] - LAUNCH).dt.days // 7 + LAUNCH_WEEK
    return grid


def add_store_cost(orders, store_nights):
    """Share each store-night's fixed cost equally between that night's orders."""
    df = orders.merge(store_nights[["store_id", "order_date", "night_orders", "store_cost"]],
                      on=["store_id", "order_date"], how="left")
    is_night = df["period"] == "night"
    df["store_cost_share"] = (df["store_cost"] / df["night_orders"]).where(is_night, 0.0)
    df["contribution_margin"] = df["margin_before_store"] - df["store_cost_share"]
    return df.drop(columns=["night_orders", "store_cost"])


def build_customer_summary(orders, customers, assignment):
    """One row per ASSIGNED user. Users who never ordered stay in, with zeros."""
    users = assignment[["customer_id", "experiment_group"]].merge(customers, on="customer_id")
    before = orders[orders["since_launch"] == 0]
    after = orders[orders["since_launch"] == 1]
    parts = {"pre": before, "night": after[after["period"] == "night"], "day": after[after["period"] == "day"]}
    for name, part in parts.items():
        totals = part.groupby("customer_id").agg(
            **{f"{name}_orders": ("order_id", "count"), f"{name}_gmv": ("gmv", "sum"),
               f"{name}_margin": ("margin_before_store", "sum"), f"{name}_refunds": ("refund_amount", "sum"),
               f"{name}_discount": ("discount", "sum")})
        users = users.merge(totals, on="customer_id", how="left")
    number_cols = [c for c in users if c.endswith(("_orders", "_gmv", "_margin", "_refunds", "_discount"))]
    users[number_cols] = users[number_cols].fillna(0)
    order_cols = [c for c in users if c.endswith("_orders")]
    users[order_cols] = users[order_cols].astype(int)
    return users
