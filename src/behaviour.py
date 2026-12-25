"""Do night customers also order more by day? Compare the 8 weeks before launch with the 8 weeks after."""
from src.experiment import compare_means, split


def day_order_change(users):
    df = users.assign(change=users["day_orders"] - users["pre_orders"], night_user=users["night_orders"] > 0)
    night, other = df[df["night_user"]], df[~df["night_user"]]
    gap = compare_means(night["change"], other["change"])      # "free" = night users, "control" = everyone else
    levels = df.groupby("night_user")[["pre_orders", "day_orders"]].mean()
    levels.index = ["Never ordered at night", "Night customers"]

    free, control = split(users)
    return {
        "levels": levels, "gap": gap, "night_users": len(night), "other_users": len(other),
        "also_day_pct": 100 * (night["day_orders"] > 0).mean(),
        "other_day_pct": 100 * (other["day_orders"] > 0).mean(),
        "experiment": compare_means(free["day_orders"], control["day_orders"]),
    }
