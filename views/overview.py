import plotly.graph_objects as go
import streamlit as st

from src import metrics
from src.formatting import indian_number, percent, rupees, rupees_short
from src.memo import build_memo
from views import common as ui


def render():
    f = ui.load_facts()
    plan = f["plan"]
    ui.header("Executive overview", "Night delivery ran for eight weeks in four cities. This page shows what it earned and what to do next.")
    st.html(f"""<div class="verdict"><div>
        <h2>Nights lose money. Fix the model, do not expand it.</h2>
        <p>Charge every night customer the ₹{f['fee']:.0f} delivery fee, keep {' and '.join(plan['keep'])}, and pause {' and '.join(plan['pause'])},
        which cause {plan['loss_share_paused']:.0f}% of the loss.</p></div>
        <div class="swing"><div><span>Night result now, 8 weeks</span><b class="bad">{rupees_short(plan['actual'])}</b></div>
        <div><span>Estimate with this plan, before refunds</span><b class="{ui.tone(plan['plan'])}">{rupees_short(plan['plan'])}</b></div></div></div>""")

    rows = ui.filtered_orders()
    k = metrics.kpis(rows)
    split = metrics.summary(rows, "period")
    pair = lambda col, fmt: ", ".join(f"{p} {fmt(split.loc[p, col])}" for p in ("night", "day") if p in split.index)
    repeat = k["repeat_rate_pct"]
    ui.kpi_cards([
        ("Delivered orders", indian_number(k["orders"]), f"{percent(k['night_share_pct'], 1)} at night", ""),
        ("GMV", rupees_short(k["gmv"]), f"{rupees_short(k['net_gmv'])} after refunds", ""),
        ("Average order value", rupees(k["aov"]), pair("aov", lambda v: rupees(v, 0)), ""),
        ("Margin per order", rupees(k["margin_per_order"]), pair("margin_per_order", lambda v: rupees(v, 1)), ui.tone(k["margin_per_order"])),
        ("Total contribution", rupees_short(k["contribution"]), pair("contribution", rupees_short), ui.tone(k["contribution"])),
        ("On-time delivery", percent(k["on_time_pct"], 1), pair("on_time_pct", lambda v: percent(v, 1)), ""),
        ("Refund rate", percent(k["refund_rate_pct"]), pair("refund_rate_pct", percent), ""),
        ("Night repeat rate", "–" if repeat is None else percent(repeat, 1), "Customers with 2+ night orders", ""),
    ])
    st.caption("These cards follow the filters in the sidebar. The banner always shows all cities since launch.")

    left, right = st.columns(2)
    with left, ui.panel("Weekly margin per order"):
        weekly = metrics.summary(rows, ["week_no", "period"])["margin_per_order"].unstack()
        fig = go.Figure()
        for period, colour in (("day", ui.DAY), ("night", ui.NIGHT)):
            if period in weekly:
                fig.add_scatter(x=weekly.index, y=weekly[period], name=period.capitalize(), mode="lines+markers", line=dict(color=colour, width=2.5),
                                marker_size=8, customdata=[rupees(v) for v in weekly[period]], hovertemplate="Week %{x}: %{customdata}<extra></extra>")
        fig.add_hline(y=0, line_color="#94A3B8", line_width=1)
        fig.update_xaxes(title="Week", dtick=1)
        fig.update_yaxes(title="₹ per order")
        ui.chart(fig, legend=True)
    with right, ui.panel("Night contribution by city"):
        night = rows[rows["period"] == "night"]
        if night.empty:
            st.info("The current filters contain no night orders.")
        else:
            ui.chart(city_bars(metrics.city_order(metrics.summary(night, "city"))["contribution"]))

    with ui.panel("Why, in three findings"):
        for column, (title, text) in zip(st.columns(3, gap="medium"), build_memo(f)["findings"]):
            column.markdown(f"**{title}**")
            column.markdown(text)


def city_bars(values):
    fig = go.Figure(go.Bar(x=values.index.astype(str), y=values / 1e5, marker_color=[ui.GOOD if v > 0 else ui.BAD for v in values],
                           text=[f"{v / 1e5:.2f}" for v in values], textposition="outside", cliponaxis=False, constraintext="none", textangle=0,
                           customdata=[rupees_short(v) for v in values], hovertemplate="%{x}: %{customdata}<extra></extra>"))
    low, high = min(values.min(), 0) / 1e5, max(values.max(), 0) / 1e5
    space = (high - low) * 0.15 or 1
    fig.update_yaxes(title="₹ lakh", range=[low - space, high + space])
    return fig
