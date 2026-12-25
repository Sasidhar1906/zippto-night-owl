import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import metrics
from src.config import CITIES
from src.formatting import indian_number, rupees, rupees_short
from views import common as ui


def render():
    ui.header("Unit economics", "What one order earns, what it costs, and how busy a store must be to break even at night.")
    f = ui.load_facts()

    with ui.panel("From sale to margin, per order"):
        period = st.segmented_control("Orders", ["Night", "Day"], default="Night") or "Night"
        rows = ui.filtered_orders(period=period.lower())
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
        plan, n = f["plan"], f["night"]
        actual_refunds = n["refunds"]
        ui.table(pd.DataFrame([
            {"Option": "Today: half of users free", "Night result, 8 weeks": plan["actual"], "If every refund is a full loss": plan["actual"] - actual_refunds},
            {"Option": "Everyone pays, all four cities", "Night result, 8 weeks": plan["fee_only"],
             "If every refund is a full loss": plan["fee_only"] - s["refunds_if_all_pay"].sum()},
            {"Option": f"Everyone pays, only {' and '.join(plan['keep'])}", "Night result, 8 weeks": plan["plan"],
             "If every refund is a full loss": plan["plan"] - f["plan_refunds"]}]),
            {"Night result, 8 weeks": rupees_short, "If every refund is a full loss": rupees_short}, signed=("Night result, 8 weeks", "If every refund is a full loss"))
        ui.reading(f"The recommended option is the best of the three. Its 95% range is {rupees_short(plan['plan_low'])} to {rupees_short(plan['plan_high'])} before refunds, "
                   "so treat it as roughly break-even, not as a profit engine.")
