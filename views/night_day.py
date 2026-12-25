import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import metrics
from src.formatting import indian_number, percent, rupees, rupees_short
from views import common as ui

MEASURES = {
    "Orders": ("orders", indian_number), "GMV": ("gmv", rupees_short), "Average order value": ("aov", rupees),
    "Margin per order": ("margin_per_order", rupees), "On-time delivery": ("on_time_pct", percent), "Refund rate": ("refund_rate_pct", percent),
}


def render():
    ui.header("Night vs day", "Night means an order placed from 00:00 up to, but not including, 04:00 IST. Everything else is day.")
    rows = ui.filtered_orders()
    t = metrics.summary(rows, "period")

    with ui.panel("Side by side"):
        lines = []
        for name, (col, fmt) in {**MEASURES, "Total contribution": ("contribution", rupees_short)}.items():
            night, day = (t.loc[p, col] if p in t.index else None for p in ("night", "day"))
            lines.append({"Measure": name, "Night": fmt(night) if night is not None else "–", "Day": fmt(day) if day is not None else "–"})
        ui.table(pd.DataFrame(lines))
        if {"night", "day"} <= set(t.index):
            basket, on_time = t.loc["day", "aov"] - t.loc["night", "aov"], t.loc["night", "on_time_pct"] - t.loc["day", "on_time_pct"]
            ui.reading(f"Night baskets are {rupees(abs(basket), 0)} {'smaller' if basket > 0 else 'larger'} than day baskets, and on-time delivery is "
                       f"{abs(on_time):.1f} points {'better' if on_time > 0 else 'worse'} at night.")

    hourly = metrics.summary(rows, "hour")
    left, right = st.columns(2)
    with left, ui.panel("Margin per order by hour", "No delivered orders exist between 04:00 and 06:00."):
        fig = go.Figure(go.Bar(x=hourly.index, y=hourly["margin_per_order"], marker_color=[ui.GOOD if v > 0 else ui.BAD for v in hourly["margin_per_order"]],
                               customdata=[rupees(v) for v in hourly["margin_per_order"]], hovertemplate="%{x}:00: %{customdata}<extra></extra>"))
        fig.update_yaxes(title="₹ per order")
        fig.update_xaxes(title="Hour of day (IST)", dtick=3)
        ui.chart(fig)
    with right, ui.panel("Orders by hour"):
        fig = go.Figure()
        for name, colour, keep in (("Night", ui.NIGHT, hourly.index < 4), ("Day", ui.DAY, hourly.index >= 4)):
            part = hourly[keep]
            fig.add_bar(x=part.index, y=part["orders"], name=name, marker_color=colour, customdata=[indian_number(v) for v in part["orders"]],
                        hovertemplate="%{x}:00: %{customdata} orders<extra></extra>")
        fig.update_xaxes(title="Hour of day (IST)", dtick=3)
        ui.chart(fig, legend=True)

    with ui.panel("Weekly trend"):
        measure = st.selectbox("Measure", list(MEASURES), index=3, width=280)
        col, fmt = MEASURES[measure]
        weekly = metrics.summary(rows, ["week_no", "period"])[col].unstack()
        fig = go.Figure()
        for period, colour in (("night", ui.NIGHT), ("day", ui.DAY)):
            if period in weekly:
                fig.add_scatter(x=weekly.index, y=weekly[period], name=period.capitalize(), mode="lines+markers", line=dict(color=colour, width=2.5),
                                marker_size=8, customdata=[fmt(v) for v in weekly[period].fillna(0)], hovertemplate="Week %{x}: %{customdata}<extra></extra>")
        fig.update_xaxes(title="Week", dtick=1)
        ui.chart(fig, legend=True)
