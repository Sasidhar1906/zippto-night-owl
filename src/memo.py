"""The CFO memo. The dashboard page and the PDF both use this text, and every number is read from the data."""
from src import behaviour, decision, experiment, metrics
from src.config import GOODS_MARGIN
from src.formatting import percent, rupees, rupees_short


def key_facts(orders, store_nights, users, effects):
    since = orders[orders["since_launch"] == 1]
    night = metrics.kpis(since[since["period"] == "night"])
    day = metrics.kpis(since[since["period"] == "day"])
    scenarios = decision.city_scenarios(users, store_nights)
    weekly, fade = experiment.weekly_effect(orders, users)
    plan = decision.recommend(scenarios)
    plan_refunds = scenarios.loc[plan["keep"], "refunds_if_all_pay"].sum()
    full = decision.if_zippto_pays_full_discount(users, store_nights)
    return {"night": night, "day": day, "scenarios": scenarios, "plan": plan, "plan_refunds": plan_refunds,
            "full_discount": full, "full_discount_rule": decision.recommend(full),
            "plan_full_discount": full.loc[plan["keep"], "fee_for_all"].sum(),
            "weekly": weekly, "fade": fade, "subsidy": experiment.subsidy_cost(users),
            "habit": behaviour.day_order_change(users), "lift": effects.loc["Night orders per assigned user"],
            "conversion": effects.loc["Conversion: users with a night order"],
            "store_cost_per_order": night["store_cost"] / night["orders"],
            "before_store_per_order": night["margin_per_order"] + night["store_cost"] / night["orders"],
            "fee": since["delivery_fee"].max()}


def build_memo(f):
    plan, cities, night = f["plan"], f["scenarios"], f["night"]
    keep, pause = " and ".join(plan["keep"]), " and ".join(plan["pause"])
    first, last = f["weekly"].iloc[0], f["weekly"].iloc[-1]
    gap, main = f["habit"]["gap"], f["lift"]
    weakest = cities.loc[plan["keep"], "fee_for_all"].idxmin()
    also_paused = [city for city in plan["keep"] if city not in f["full_discount_rule"]["keep"]]
    volumes = ", ".join(f"{city} {row['orders_per_store_night']:.0f}" for city, row in cities.iterrows())
    return {
        "title": "Midnight to 4 AM delivery: modify it, do not expand it",
        "recommendation":
            f"Keep night delivery in {keep}, pause it in {pause}, and charge every night customer the ₹{f['fee']:.0f} delivery fee. "
            f"Over eight weeks this is estimated to move nights from a loss of {rupees_short(-plan['actual'])} to roughly break-even: "
            f"{rupees_short(plan['plan'])} before refunds (95% range {rupees_short(plan['plan_low'])} to {rupees_short(plan['plan_high'])}).",
        "findings": [
            ("Nights lose money because the stores are too quiet.",
             f"A night order loses {rupees(-night['margin_per_order'])}; a day order makes {rupees(f['day']['margin_per_order'])}. "
             f"Each night order earns {rupees(f['before_store_per_order'])} before store cost, but the store costs "
             f"{rupees(f['store_cost_per_order'])} per order. Break-even needs about {cities['break_even_now'].mean():.0f} orders per store "
             f"per night. Actual: {volumes}. {pause} cause {plan['loss_share_paused']:.0f}% of the loss."),
            ("Free delivery buys extra orders, but the effect fades.",
             f"In the randomised test it raised night orders per user by {main['lift_pct']:.1f}% (95% range {main['lift_low']:.0f}% to "
             f"{main['lift_high']:.0f}%). The lift fell from {first['lift_pct']:.0f}% in the first week to about "
             f"{abs(round(last['lift_pct'])):.0f}% in the eighth. It did not bring in clearly more night customers, and each extra "
             f"order cost {rupees(f['subsidy']['cost_per_extra_order'], 0)} in lost margin."),
            ("There is no sign that nights build a daytime habit.",
             f"{percent(night['repeat_rate_pct'], 1)} of night customers order at night again, so the Growth team is right that they return. "
             f"But their daytime orders changed by {gap['free']:+.2f} per person after launch, against {gap['control']:+.2f} for everyone else."),
        ],
        "risks": [
            f"{weakest} is close to break-even under this plan and could land on either side.",
            f"The agreed cost formula charges Zippto only {100 * GOODS_MARGIN:.0f}% of each discount. If Zippto pays all of it, the plan's result changes from "
            f"{rupees_short(plan['plan'])} to {rupees_short(f['plan_full_discount'])}"
            + (f", and {' and '.join(also_paused)} should be paused too." if also_paused else "."),
            f"Refunds are not in these margins, following the agreed cost formula. Under this plan they would come "
            f"to about {rupees_short(f['plan_refunds'])}. If refunded goods cannot be resold, the plan ends at "
            f"{rupees_short(plan['plan'] - f['plan_refunds'])}, still far better than today.",
            "The plan assumes that pausing a city saves its full store cost and that its night customers keep ordering by day.",
            "The evidence covers eight weeks. Other seasons may differ.",
        ],
        "actions": [
            f"End the free-delivery offer and charge ₹{f['fee']:.0f} on every night order.",
            "Confirm who pays for the NIGHT15 discount, then test nights without it on a random half of customers.",
            f"Find out how much of the refunded value is really lost, and cut the night refund rate ({percent(night['refund_rate_pct'])}, "
            f"against {percent(f['day']['refund_rate_pct'])} by day).",
            f"Pause nights in {pause}. Compare daytime orders there for four weeks to check that customers stay.",
            f"Track orders per store per night in {keep}. Close any store that stays below "
            f"{cities.loc[plan['keep'], 'break_even_with_fee'].max():.0f} for four weeks.",
            "Expand only after a city stays above break-even for eight weeks.",
        ],
    }
