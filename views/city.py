import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import metrics
from src.formatting import indian_number, percent, rupees, rupees_short
from views import common as ui
from views.overview import city_bars


def render():
    ui.header("City performance", "Compare the four cities, then open one to see its stores, nights and orders.")
    rows = ui.filtered_orders()
    total = metrics.summary(rows, "city").sort_values("net_gmv", ascending=False)
    night_rows = rows[rows["period"] == "night"]
    night = metrics.summary(night_rows, "city") if len(night_rows) else pd.DataFrame(columns=total.columns)

    with ui.panel("All cities"):
        frame = pd.DataFrame({
            "City": total.index.astype(str), "Net GMV": total["net_gmv"].values, "Orders": total["orders"].values, "Average order value": total["aov"].values,
            "On time": total["on_time_pct"].values, "Refund rate": total["refund_rate_pct"].values,
            "Margin per order": total["margin_per_order"].values, "Night margin per order": night["margin_per_order"].reindex(total.index).values})
        ui.table(frame, {"Net GMV": rupees_short, "Orders": indian_number, "Average order value": rupees, "On time": percent, "Refund rate": percent,
                         "Margin per order": rupees, "Night margin per order": rupees}, signed=("Margin per order", "Night margin per order"))

    if len(night_rows):
        left, right = st.columns(2)
        with left, ui.panel("Margin per night order"):
            values = metrics.city_order(night)["margin_per_order"]
            fig = go.Figure(go.Bar(x=values.index.astype(str), y=values, marker_color=[ui.GOOD if v > 0 else ui.BAD for v in values], cliponaxis=False,
                                   text=[rupees(v) for v in values], textposition="outside", hovertemplate="%{x}: %{text}<extra></extra>"))
            spread = max(abs(values.min()), abs(values.max())) * 0.18
            fig.update_yaxes(title="₹ per order", range=[min(values.min(), 0) - spread, max(values.max(), 0) + spread])
            ui.chart(fig)
        with right, ui.panel("Total night contribution"):
            ui.chart(city_bars(metrics.city_order(night)["contribution"]))

    with ui.panel("Open a city"):
        a, b, c = st.columns(3)
        city = a.selectbox("City", list(total.index.astype(str)))
        in_city = rows[rows["city"] == city]
        stores = metrics.summary(in_city, "store_id").sort_index()
        store = b.selectbox("Store", ["All stores"] + list(stores.index.astype(str)))
        if store == "All stores":
            night_store = metrics.summary(in_city[in_city["period"] == "night"], "store_id") if (in_city["period"] == "night").any() else None
            frame = pd.DataFrame({"Store": stores.index.astype(str), "Orders": stores["orders"].values, "GMV": stores["gmv"].values,
                                  "Margin per order": stores["margin_per_order"].values,
                                  "Night orders": 0 if night_store is None else night_store["orders"].reindex(stores.index).values,
                                  "Night contribution": None if night_store is None else night_store["contribution"].reindex(stores.index).values})
            ui.table(frame, {"Orders": indian_number, "GMV": rupees_short, "Margin per order": rupees, "Night orders": indian_number,
                             "Night contribution": rupees_short}, signed=("Margin per order", "Night contribution"))
            st.caption("A dash means the store does not open at night.")
            return
        in_store = in_city[in_city["store_id"] == store]
        dates = sorted(in_store["order_date"].dt.date.unique())
        day = c.selectbox("Date", ["All dates"] + dates, format_func=lambda d: d if isinstance(d, str) else f"{d:%d %b %Y}")
        if day == "All dates":
            daily = metrics.summary(in_store, "order_date")
            fig = go.Figure(go.Bar(x=daily.index, y=daily["contribution"], marker_color=[ui.GOOD if v > 0 else ui.BAD for v in daily["contribution"]],
                                   customdata=[[rupees(v, 0), int(n)] for v, n in zip(daily["contribution"], daily["orders"])],
                                   hovertemplate="%{x|%d %b}: %{customdata[0]} from %{customdata[1]} orders<extra></extra>"))
            fig.update_yaxes(title="Contribution per date (₹)")
            ui.chart(fig, 280)
        else:
            shown = in_store[in_store["order_date"].dt.date == day]
            st.caption(f"{len(shown)} orders")
            st.dataframe(shown[["order_id", "created_ist", "period", "gmv", "discount", "delivery_fee", "net_revenue", "rider_cost", "store_cost_share",
                                "contribution_margin", "refund_amount"]], hide_index=True, width="stretch", height=320,
                         column_config={"created_ist": st.column_config.DatetimeColumn("Placed (IST)", format="HH:mm:ss"),
                                        **{col: st.column_config.NumberColumn(col.replace("_", " ").capitalize(), format="₹%.2f") for col in
                                           ["gmv", "discount", "delivery_fee", "net_revenue", "rider_cost", "store_cost_share", "contribution_margin", "refund_amount"]}})
