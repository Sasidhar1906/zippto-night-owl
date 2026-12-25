"""Free-delivery A/B test. Users were randomised, so every test here has one value per USER.

Users with no orders stay in as zeros. Dropping them would compare two self-selected groups.
"""
import numpy as np
import pandas as pd
from scipy import stats

from src.config import CONTROL, FREE, LAUNCH, LAUNCH_WEEK, LAST_WEEK
from src.formatting import p_text


def compare_means(free, control):
    """Welch's t-test: difference in means with a 95% confidence interval (variances may differ)."""
    free, control = np.asarray(free, float), np.asarray(control, float)
    test = stats.ttest_ind(free, control, equal_var=False)
    ci = test.confidence_interval(0.95)
    return {"free": free.mean(), "control": control.mean(), "difference": free.mean() - control.mean(),
            "low": ci.low, "high": ci.high, "p_value": test.pvalue}


def lift_with_range(free, control):
    """Percentage lift with a 95% range that allows for uncertainty in BOTH averages (delta method)."""
    a, b = np.mean(free), np.mean(control)
    error = np.sqrt(np.var(free, ddof=1) / len(free) / b**2 + a**2 * np.var(control, ddof=1) / len(control) / b**4)
    return {"lift_pct": 100 * (a / b - 1), "lift_low": 100 * (a / b - 1 - 1.96 * error), "lift_high": 100 * (a / b - 1 + 1.96 * error)}


def bootstrap_totals(values, rounds=1000, seed=42):
    """Resample whole users many times and return the column totals of each round (rounds x columns).

    A random weight of 0, 1, 2... per user acts like drawing the users again with replacement.
    """
    rng = np.random.default_rng(seed)
    values = values.to_numpy(np.float32)
    totals = [rng.poisson(1, size=(100, len(values))).astype(np.float32) @ values for _ in range(rounds // 100)]
    return np.vstack(totals)


def split(users):
    return users[users["experiment_group"] == FREE], users[users["experiment_group"] == CONTROL]


def check_randomisation(users):
    """Was the split 50/50, and did the groups look alike BEFORE the experiment?"""
    free, control = split(users)
    size_p = stats.chisquare([len(free), len(control)]).pvalue
    city_p = stats.chi2_contingency(pd.crosstab(users["city"], users["experiment_group"])).pvalue
    rows = [{"check": "Group sizes against 50/50", "free": len(free), "control": len(control),
             "std_difference": np.nan, "p_value": size_p},
            {"check": "City mix (chi-square test)", "free": np.nan, "control": np.nan,
             "std_difference": np.nan, "p_value": city_p}]
    before = {"Orders per user before launch": "pre_orders", "GMV per user before launch (₹)": "pre_gmv"}
    for name, col in before.items():
        rows.append(_balance_row(name, free[col], control[col]))
    tenure = (LAUNCH - users["signup_date"]).dt.days
    rows.append(_balance_row("Days since sign-up", tenure[free.index], tenure[control.index]))
    return pd.DataFrame(rows)


def _balance_row(name, a, b):
    """Standardised difference: gap ÷ typical spread. Below 0.1 is usually treated as balanced."""
    spread = np.sqrt((a.var() + b.var()) / 2)
    return {"check": name, "free": a.mean(), "control": b.mean(), "std_difference": (a.mean() - b.mean()) / spread,
            "p_value": stats.ttest_ind(a, b, equal_var=False).pvalue}


# name -> (top, bottom). Bottom "users" means "per assigned user". * marks a comparison among buyers only.
METRICS = {
    "Night orders per assigned user": ("night_orders", "users"),
    "Conversion: users with a night order": ("buyers", "users"),
    "Night orders per night buyer *": ("night_orders", "buyers"),
    "Night average order value (₹) *": ("night_gmv", "night_orders"),
    "Night margin per order before store cost (₹) *": ("night_margin", "night_orders"),
    "Night margin per assigned user before store cost (₹)": ("night_margin", "users"),
    "Day orders per assigned user": ("day_orders", "users"),
}


def effects(users):
    """The main result (first row) and the supporting metrics."""
    df = users.assign(users=1, buyers=(users["night_orders"] > 0).astype(int))
    cols = ["users", "buyers", "night_orders", "night_gmv", "night_margin", "day_orders"]
    free, control = split(df)
    boot_free = pd.DataFrame(bootstrap_totals(free[cols], seed=1), columns=cols)
    boot_control = pd.DataFrame(bootstrap_totals(control[cols], seed=2), columns=cols)
    rows = []
    for name, (top, bottom) in METRICS.items():
        a, b = free[top].sum() / free[bottom].sum(), control[top].sum() / control[bottom].sum()
        boot_a, boot_b = boot_free[top] / boot_free[bottom], boot_control[top] / boot_control[bottom]
        if bottom == "users":
            row = compare_means(free[top], control[top])
        else:                                            # ratio of two totals, so use the bootstrap
            gap = boot_a - boot_b
            low, high = np.percentile(gap, [2.5, 97.5])
            row = {"free": a, "control": b, "difference": a - b, "low": low, "high": high,
                   "p_value": 2 * stats.norm.sf(abs((a - b) / gap.std()))}
        lift_low, lift_high = np.percentile(100 * (boot_a / boot_b - 1), [2.5, 97.5])
        row.update(metric=name, lift_pct=100 * (a / b - 1), lift_low=lift_low, lift_high=lift_high)
        rows.append(row)
    return pd.DataFrame(rows).set_index("metric")


def users_by_week(orders, users):
    """Night orders for every assigned user (rows) in every week since launch (columns), zeros included."""
    night = orders[(orders["since_launch"] == 1) & (orders["period"] == "night")]
    table = pd.crosstab(night["customer_id"], night["week_no"])
    return table.reindex(index=users["customer_id"], columns=range(LAUNCH_WEEK, LAST_WEEK + 1), fill_value=0)


def weekly_effect(orders, users):
    """Does the lift fade? One comparison per week, then a direct test of first two weeks against last two."""
    table = users_by_week(orders, users)
    is_free = (users["experiment_group"] == FREE).to_numpy()
    rows = []
    for week in table.columns:
        row = compare_means(table[week][is_free], table[week][~is_free])
        row.update(week_no=week, **lift_with_range(table[week][is_free], table[week][~is_free]))
        rows.append(row)
    fade = table[[LAUNCH_WEEK, LAUNCH_WEEK + 1]].mean(axis=1) - table[[LAST_WEEK - 1, LAST_WEEK]].mean(axis=1)
    return pd.DataFrame(rows), compare_means(fade[is_free], fade[~is_free])


def effect_by_city(users):
    rows = []
    for city, part in users.groupby("city", observed=True):
        free, control = split(part)
        row = compare_means(free["night_orders"], control["night_orders"])
        row.update(city=city, **lift_with_range(free["night_orders"], control["night_orders"]))
        rows.append(row)
    return pd.DataFrame(rows).set_index("city")


def tenure_adjusted(users):
    """Sign-up date differs slightly between groups. Compare within sign-up months, then average."""
    total, weight = 0.0, 0
    for _, part in users.groupby(users["signup_date"].dt.to_period("M")):
        free, control = split(part)
        if len(free) > 1 and len(control) > 1:
            total += len(part) * (free["night_orders"].mean() - control["night_orders"].mean())
            weight += len(part)
    return total / weight


def could_it_be_wrong(orders, users, effects, weekly):
    """Each way the main result could mislead, what the data says about it, and how worried to be."""
    night = orders[(orders["period"] == "night") & (orders["since_launch"] == 1)]
    free, control = (night[night["experiment_group"] == g] for g in (FREE, CONTROL))
    main, tests = effects.iloc[0], len(effects)
    signup = check_randomisation(users).iloc[-1]
    adjusted = tenure_adjusted(users)
    paid = [100 * (g["delivery_fee"] > 0).mean() for g in (free, control)]
    promo = [100 * (g["discount"] > 0).mean() for g in (free, control)]
    on_time = [100 * g["on_time"].mean() for g in (free, control)]
    # If extra free orders slowed the stores down, busy store-nights would deliver late more often.
    store_nights = night.groupby(["store_id", "order_date"], observed=True).agg(orders=("order_id", "count"), on_time=("on_time", "mean"))
    crowding = store_nights["orders"].corr(store_nights["on_time"])
    first, last = weekly["lift_pct"].iloc[0], weekly["lift_pct"].iloc[-1]
    ruled_out = lambda ok: "Unlikely" if ok else "Possible"
    rows = [
        ("Was it luck?", ruled_out(main["p_value"] * tests < 0.05),
         f"{p_text(main['p_value'])}, and the lift is between {main['lift_low']:.0f}% and {main['lift_high']:.0f}% (95% range). "
         f"It stays significant after a strict correction for looking at {tests} measures."),
        ("Were the groups different from the start?", ruled_out(abs(signup["std_difference"]) < 0.1 and abs(adjusted / main["difference"] - 1) < 0.1),
         f"Size, city and past orders match. Sign-up date differs by {abs(signup['free'] - signup['control']):.0f} days, and adjusting for it "
         f"gives {adjusted:+.4f} orders per user instead of {main['difference']:+.4f}."),
        ("Did people get the wrong offer?", ruled_out(paid[0] == 0 and paid[1] == 100),
         f"{paid[1]:.0f}% of control night orders paid the fee, and {paid[0]:.0f}% of free-delivery ones did."),
        ("Did something else differ between the groups?", ruled_out(abs(promo[0] - promo[1]) < 2 and abs(on_time[0] - on_time[1]) < 2),
         f"The NIGHT15 discount was used on {promo[0]:.1f}% of free-delivery orders and {promo[1]:.1f}% of control orders. "
         f"On-time delivery was {on_time[0]:.1f}% and {on_time[1]:.1f}%."),
        ("Did one group affect the other?", "Cannot rule out",
         f"Both groups share stores and riders, and people in one home may be in different groups. Busy store-nights were not later than quiet ones "
         f"(correlation {crowding + 0.0:.2f}), so there is no sign of crowding, but this design cannot prove it."),
        ("Is the average still true today?", "Real limit",
         f"No. The lift fell from {first:.0f}% in the first week to about {abs(round(last)):.0f}% in the eighth. "
         f"The {main['lift_pct']:.2f}% describes the eight weeks together. It is not a forecast."),
        ("Would it hold at another time or place?", "Real limit",
         "Unknown. The data covers eight weeks in four cities, so another season or city needs its own test."),
    ]
    return pd.DataFrame(rows, columns=["question", "worry", "evidence"])


def subsidy_cost(users):
    """What did each extra night order cost in margin (before store cost)?"""
    free, control = split(users)
    extra_orders = (free["night_orders"].mean() - control["night_orders"].mean()) * len(free)
    margin_lost = (control["night_margin"].mean() - free["night_margin"].mean()) * len(free)
    return {"extra_orders": extra_orders, "margin_lost": margin_lost, "cost_per_extra_order": margin_lost / extra_orders}
