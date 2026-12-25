"""What-if arithmetic for the CFO: charge everyone the fee, and choose which cities stay open at night.

The control group already paid the fee, and users were randomised, so its behaviour estimates what
would happen if everybody paid. Everything is for the same 8 weeks (56 nights).
"""
import numpy as np
import pandas as pd

from src.config import CITIES, CONTROL, GOODS_MARGIN


def city_scenarios(users, store_nights):
    rows = []
    for city in CITIES:
        part = users[users["city"] == city]
        control = part[part["experiment_group"] == CONTROL]
        nights = store_nights[store_nights["city"] == city]
        fixed = nights["store_cost"].sum()
        margin_if_all_pay = control["night_margin"].mean() * len(part)
        error = control["night_margin"].std() / np.sqrt(len(control)) * len(part)
        per_order = control["night_margin"].sum() / control["night_orders"].sum()
        rows.append({
            "city": city, "actual": nights["contribution"].sum(), "store_cost": fixed,
            "fee_for_all": margin_if_all_pay - fixed, "std_error": error,
            "refunds_if_all_pay": control["night_refunds"].mean() * len(part),
            "orders_per_store_night": nights["night_orders"].mean(),
            "orders_if_all_pay": control["night_orders"].mean() * len(part) / len(nights),
            "break_even_now": nights["store_cost"].mean() / (nights["margin_before_store"].sum() / nights["night_orders"].sum()),
            "break_even_with_fee": nights["store_cost"].mean() / per_order,
        })
    return pd.DataFrame(rows).set_index("city")


def if_zippto_pays_full_discount(users, store_nights):
    """The same scenarios, but with Zippto paying 100% of every discount.

    The brief's formula takes 22% of (GMV - discount), so only 22% of a discount reaches Zippto's margin.
    That is right if the seller pays the rest. If Zippto pays it, the other 78% must be subtracted too.
    """
    missing = 1 - GOODS_MARGIN
    users = users.assign(night_margin=users["night_margin"] - missing * users["night_discount"])
    cost = missing * store_nights["discount"]
    store_nights = store_nights.assign(margin_before_store=store_nights["margin_before_store"] - cost,
                                       contribution=store_nights["contribution"] - cost)
    return city_scenarios(users, store_nights)


def recommend(scenarios):
    """Pause a city only if it would CLEARLY lose money with everyone paying the fee.

    "Clearly" = the whole 95% interval is below zero. A city whose interval includes zero is near break-even and stays.
    """
    upper = scenarios["fee_for_all"] + 1.96 * scenarios["std_error"]
    pause, keep = scenarios[upper < 0], scenarios[upper >= 0]
    error = 1.96 * np.sqrt((keep["std_error"] ** 2).sum())      # separate users in each city, so variances add
    total = keep["fee_for_all"].sum()
    return {"keep": list(keep.index), "pause": list(pause.index), "actual": scenarios["actual"].sum(),
            "fee_only": scenarios["fee_for_all"].sum(), "plan": total, "plan_low": total - error,
            "plan_high": total + error, "loss_share_paused": 100 * pause["actual"].sum() / scenarios["actual"].sum()}
