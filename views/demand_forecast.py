import plotly.graph_objects as go
import streamlit as st

from src.config import CITIES
from src.formatting import indian_number
from views import common as ui


def render():
    ui.header("Demand forecast", "Expected night orders for the four weeks after the data ends (23 November to 20 December 2026).")
    ui.filter_note(())
    choice = st.selectbox("City", ["All cities"] + CITIES, width=260)
    f = ui.load_forecast(None if choice == "All cities" else choice)
    daily, scores = f["daily"], f["scores"]
    best = scores.iloc[0]
    ui.kpi_cards([("Next four weeks", indian_number(f["weekly"].sum()), "Night orders", ""), ("Per night", f"{daily['forecast'].mean():.0f}", f"Usual range {daily['low'].mean():.0f} to {daily['high'].mean():.0f}", ""),
                  ("Typical error (MAE)", f"{best['MAE']:.1f}", "Orders per night, in testing", ""), ("Error on bad nights (RMSE)", f"{best['RMSE']:.1f}", "Counts large misses more", "")])
    with ui.panel("Night orders per day"):
        h = f["history"]
        fig = go.Figure()
        fig.add_scatter(x=daily["date"], y=daily["high"], mode="lines", line_width=0, showlegend=False, hoverinfo="skip")
        fig.add_scatter(x=daily["date"], y=daily["low"], mode="lines", line_width=0, fill="tonexty", fillcolor="rgba(15,159,143,.18)", name="Usual range", hoverinfo="skip")
        fig.add_scatter(x=h.index, y=h.values, mode="lines", line=dict(color=ui.NIGHT, width=2.2), name="Actual", hovertemplate="%{x|%d %b}: %{y:.0f}<extra></extra>")
        fig.add_scatter(x=daily["date"], y=daily["forecast"], mode="lines", line=dict(color=ui.FREE_COLOUR, width=2.5, dash="dash"), name="Forecast", hovertemplate="%{x|%d %b}: %{y:.0f}<extra></extra>")
        fig.update_yaxes(rangemode="tozero", title="Orders")
        ui.chart(fig, 360, legend=True)
    left, right = st.columns([1.2, 1])
    with left, ui.panel("Which method was best?"):
        ui.table(scores.rename(columns={"model": "Method"}), {"MAE": lambda v: f"{v:.1f}", "RMSE": lambda v: f"{v:.1f}"})
        simple = best["model"].startswith("Baseline")
        ui.reading(f"{best['model']} had the lowest average error, so it is used here. " +
                   ("The machine-learning models did not beat it on MAE. When demand is steady, a simple average is hard to beat." if simple else "It beat both simple baselines."))
    with right, ui.panel("How it was tested"):
        st.markdown("""
- Each method learned from earlier nights and predicted the **next 14**. This was done twice, on different fortnights.
- Dates were never shuffled, so no method saw the future.
- Models use only the night number and weekday, which are known in advance.
- The method was chosen on these same tests, so real errors may be a little larger.""")
    st.caption("The forecast assumes nothing changes: the same cities, and half of users still getting free delivery. Eight weeks of history cannot show yearly seasons.")
