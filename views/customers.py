import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.formatting import indian_number, percent
from views import common as ui


def render():
    ui.header("Customer behaviour", "Do night customers come back, and do they start ordering more by day?")
    ui.filter_note(("cities", "groups"))
    rows = ui.filtered_orders(("cities", "groups"), period="night")
    rows = rows[rows["since_launch"] == 1]
    per_customer = rows["customer_id"].value_counts()
    h = ui.load_facts()["habit"]

    ui.kpi_cards([
        ("Night customers", indian_number(len(per_customer)), "At least one night order", ""),
        ("Night repeat rate", percent(100 * (per_customer >= 2).mean()), "Two or more night orders", ""),
        ("Night orders per night customer", f"{per_customer.mean():.2f}", "Since launch", ""),
        ("Night customers who also order by day", percent(h["also_day_pct"], 1), f"Others: {percent(h['other_day_pct'], 1)} (all users)", ""),
    ])

    left, right = st.columns(2)
    with left, ui.panel("Night orders per customer"):
        counts = per_customer.clip(upper=8).value_counts().sort_index()
        fig = go.Figure(go.Bar(x=["8+" if n == 8 else str(n) for n in counts.index], y=counts.values, marker_color=ui.NIGHT, cliponaxis=False,
                               text=[indian_number(v) for v in counts.values], textposition="outside", hovertemplate="%{x} orders: %{text} customers<extra></extra>"))
        fig.update_xaxes(title="Night orders since launch", type="category")
        fig.update_yaxes(title="Customers")
        ui.chart(fig)
    with right, ui.panel("Day orders per person, before and after launch", "Eight weeks on each side. All cities and both groups."):
        fig = go.Figure()
        for name, colour in (("Night customers", ui.NIGHT), ("Never ordered at night", ui.CONTROL_COLOUR)):
            v = h["levels"].loc[name]
            fig.add_bar(x=["8 weeks before", "8 weeks after"], y=v.values, name=name, marker_color=colour, text=[f"{x:.2f}" for x in v.values], textposition="outside", cliponaxis=False)
        fig.update_yaxes(range=[0, 4.2])
        ui.chart(fig, legend=True)

    g, e = h["gap"], h["experiment"]
    with ui.panel("Does ordering at night build a daytime habit?"):
        ui.table(pd.DataFrame([
            {"Comparison": "Change in day orders: night customers against everyone else", "First group": g["free"], "Second group": g["control"], "Gap": g["difference"], "95% range": f"{g['low']:+.3f} to {g['high']:+.3f}"},
            {"Comparison": "Day orders per user: free delivery against control (randomised)", "First group": e["free"], "Second group": e["control"], "Gap": e["difference"], "95% range": f"{e['low']:+.3f} to {e['high']:+.3f}"}]),
            {c: (lambda v: f"{v:.3f}") for c in ("First group", "Second group", "Gap")})
        no_effect = g["low"] < 0 < g["high"] and e["low"] < 0 < e["high"]
        ui.reading("Both ranges include zero, so the data shows no daytime habit effect in either comparison." if no_effect else
                   "At least one range excludes zero, so daytime ordering did change. Read the notes below before calling it a habit.")
        st.markdown("""
**Why the first comparison needs care (selection bias).** Nobody was assigned to become a night customer; people chose it. They may differ from other
customers in ways the data does not record. Comparing each person with their own past removes fixed differences, but not something that changed at the
same time as they started ordering at night.

**Why the second is stronger.** Free delivery was given at random, so the two groups are alike apart from the offer. It tests whether the offer changed day orders.""")
