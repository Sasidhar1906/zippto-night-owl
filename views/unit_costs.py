import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import metrics
from src.config import CITIES, GOODS_MARGIN
from src.formatting import indian_number, name_list, percent, rupees, rupees_short
from views import common as ui


def render():
    ui.header("Unit economics", "What one order earns, what it costs, and how busy a store must be to break even at night.")
    f = ui.load_facts()

    with ui.panel("From sale to margin, per order"):
        period = ui.chosen_period()                 # the sidebar wins; otherwise choose here
        if period is None:
            period = (st.segmented_control("Orders", ["Night", "Day"], default="Night") or "Night").lower()
        rows = ui.filtered_orders(period=period)
        steps = metrics.margin_steps(rows)
        colours = dict(increasing_marker_color=ui.GOOD, decreasing_marker_color=ui.BAD, totals_marker_color="#111C3A")
        fig = go.Figure(go.Waterfall(x=steps["step"], y=steps["rupees_per_order"], measure=["relative"] * 5 + ["total"], cliponaxis=False,
                                     text=[rupees(v) for v in steps["rupees_per_order"]], textposition="outside",
                                     connector_line_color="#CBD3E1", hovertemplate="%{x}: %{text}<extra></extra>", **colours))
        running = steps["rupees_per_order"][:5].cumsum()
        low, high = min(running.min(), 0), running.max()
        fig.update_yaxes(title="₹ per order", range=[low - (high - low) * .14, high + (high - low) * .12])
        ui.chart(fig, 360)
        with st.expander("How this is calculated"):
            st.markdown("""
- **Goods margin** = 22% × (GMV − discount). Zippto keeps 22% of what the customer pays for goods.
- **Rider** cost depends on the hour: ₹58 from 00:00 to 04:00, ₹42 at 04:00, 05:00, 22:00 and 23:00, and ₹34 at other times.
- **Packaging** is ₹7 per order. Rider and packaging are **variable** costs: they are paid only if there is an order.
- **Night store** cost is **fixed**: ₹2,300 for each night store, every night, even with no orders. It is shared equally between that night's orders.
- **Refunds** are not subtracted, because the brief's formula leaves them out. They are shown below.""")

    all_rows = ui.filtered_orders()
    bands = metrics.band_order(metrics.summary(all_rows, "hour_band"))
    left, right = st.columns(2)
    with left, ui.panel("By hour band"):
        ui.table(pd.DataFrame({"Hour band": bands.index.astype(str), "Orders": bands["orders"].values, "Average order": bands["aov"].values,
                               "Margin per order": bands["margin_per_order"].values, "Total": bands["contribution"].values}),
                 {"Orders": indian_number, "Average order": rupees, "Margin per order": rupees, "Total": rupees_short}, signed=("Margin per order", "Total"))
    with right, ui.panel("Orders per store per night against break-even", "Store cost ÷ margin before store cost per order. All weeks since launch, all users."):
        s = f["scenarios"]
        fig = go.Figure()
        fig.add_bar(x=s.index, y=s["orders_per_store_night"], name="Actual orders", marker_color=ui.NIGHT, text=[f"{v:.0f}" for v in s["orders_per_store_night"]],
                    textposition="inside", textfont_color="#fff")
        fig.add_scatter(x=s.index, y=s["break_even_now"], name="Needed to break even", mode="markers+text", text=[f"{v:.0f}" for v in s["break_even_now"]],
                        textposition="top center", marker=dict(symbol="line-ew", size=46, line=dict(width=3, color=ui.INK)), cliponaxis=False)
        fig.update_yaxes(range=[0, 60])
        ui.chart(fig, legend=True)

    with ui.panel("Night margin per order, by city and week"):
        nights = ui.load_data()["store_nights"]
        t = nights.groupby(["city", "week_no"])[["contribution", "night_orders"]].sum()
        grid = (t["contribution"] / t["night_orders"]).unstack().loc[CITIES]
        limit = grid.abs().max().max()
        fig = go.Figure(go.Heatmap(z=grid, x=[f"Week {w}" for w in grid.columns], y=grid.index, colorscale=[[0, "#E02424"], [0.5, "#F4F6FA"], [1, "#0E9F6E"]],
                                   zmin=-limit, zmax=limit, showscale=False, text=[[rupees(v, 1) for v in row] for row in grid.values], texttemplate="%{text}",
                                   xgap=3, ygap=3, hovertemplate="%{y}, %{x}: %{text}<extra></extra>"))
        fig.update_yaxes(autorange="reversed")
        ui.chart(fig, 250)
        empty = int((nights["night_orders"] == 0).sum())
        st.caption(f"{len(nights)} store-nights (16 stores × 56 nights) are charged ₹2,300 each. Store-nights with no orders: {empty}.")

    with ui.panel("What would change the result?", "The control group already paid the fee, so it shows how people behave when they pay."):
        plan, keep = f["plan"], f["plan"]["keep"]
        full = f["full_discount"]
        base, refunds, discount = "Agreed formula", "If every refund is a full loss", "If Zippto pays the full discount"
        options = pd.DataFrame([
            ("Today: half of users free", plan["actual"], plan["actual"] - f["night"]["refunds"], full["actual"].sum()),
            ("Everyone pays, all four cities", plan["fee_only"], plan["fee_only"] - s["refunds_if_all_pay"].sum(), full["fee_for_all"].sum()),
            (f"Everyone pays, only {' and '.join(keep)}", plan["plan"], plan["plan"] - f["plan_refunds"], f["plan_full_discount"]),
        ], columns=["Night result, 8 weeks", base, refunds, discount])
        options["If both happen"] = options[refunds] + options[discount] - options[base]
        money = list(options.columns[1:])
        ui.table(options, {c: rupees_short for c in money}, signed=money)
        best = all(options[c].idxmax() == 2 for c in money)
        ui.reading(f"The recommended option (last row) {'is the best of the three in every column' if best else 'is not the best in every column'}. On the agreed formula its 95% range is "
                   f"{rupees_short(plan['plan_low'])} to {rupees_short(plan['plan_high'])}, so treat it as roughly break-even, not as a profit engine.")

    with ui.panel("Does the NIGHT15 discount change the answer?", "All night orders since launch, all cities. NIGHT15 is the only discount used at night."):
        orders = ui.load_data()["orders"]
        t = metrics.promo_comparison(metrics.filter_orders(orders[orders["since_launch"] == 1], period="night"))
        ui.table(pd.DataFrame({"Night orders": t.index, "Orders": t["orders"].values, "Share": t["share_pct"].values, "Average order": t["aov"].values, "Discount": t["discount_per_order"].values,
                               "Margin before store cost": t["before_store_per_order"].values, "Same, if Zippto pays the full discount": t["full_discount_per_order"].values}),
                 {"Orders": indian_number, "Share": lambda v: percent(v, 1), "Average order": rupees, "Discount": rupees, "Margin before store cost": rupees,
                  "Same, if Zippto pays the full discount": rupees}, signed=("Same, if Zippto pays the full discount",))
        rule = f["full_discount_rule"]
        ui.reading(f"The agreed formula counts only {100 * GOODS_MARGIN:.0f}% of a discount as Zippto's cost, which is right if sellers pay the rest. If Zippto pays all of it, "
                   f"each NIGHT15 order makes {rupees(t.loc['With NIGHT15', 'full_discount_per_order'])} before any store cost, and "
                   f"the same decision rule would keep {name_list(rule['keep']) or 'no city'} and pause {name_list(rule['pause']) or 'none'}. Ask Finance who pays before acting on Mumbai.")
        st.caption("Customers chose to use NIGHT15, so this table cannot show how many orders it created. That needs a random test.")
