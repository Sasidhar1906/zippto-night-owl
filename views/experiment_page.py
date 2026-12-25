import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import experiment
from src.formatting import indian_number, p_text, percent, rupees
from views import common as ui


@st.cache_data(show_spinner=False)
def randomisation():
    return experiment.check_randomisation(ui.load_data()["users"])


@st.cache_data(show_spinner=False)
def by_city():
    return experiment.effect_by_city(ui.load_data()["users"])


@st.cache_data(show_spinner=False)
def doubts():
    d = ui.load_data()
    return experiment.could_it_be_wrong(d["orders"], d["users"], d["effects"], ui.load_facts()["weekly"])


def render():
    ui.header("Experiment analysis", "At launch, users were randomly given free night delivery or the normal ₹25 fee. The test compares all assigned users, including those who never ordered.")
    ui.filter_note(())
    f, effects = ui.load_facts(), ui.load_data()["effects"]
    main, conversion, weekly, fade = f["lift"], f["conversion"], f["weekly"], f["fade"]

    ui.kpi_cards([
        ("Free delivery", f"{main['free']:.4f}", "Night orders per assigned user", ""),
        ("Control", f"{main['control']:.4f}", "Night orders per assigned user", ""),
        ("Lift", f"{main['lift_pct']:+.2f}%", f"95% range {main['lift_low']:.1f}% to {main['lift_high']:.1f}%, {p_text(main['p_value'])}", ui.tone(main["lift_pct"])),
        ("Margin lost per extra order", rupees(f["subsidy"]["cost_per_extra_order"], 0), "Before store cost", "bad"),
    ])

    with ui.panel("Does the lift last? Effect by week"):
        fig = go.Figure(go.Scatter(x=weekly["week_no"] - 8, y=weekly["lift_pct"], mode="lines+markers+text", line=dict(color=ui.FREE_COLOUR, width=2.5), marker_size=9,
                                   error_y=dict(type="data", symmetric=False, array=weekly["lift_high"] - weekly["lift_pct"], arrayminus=weekly["lift_pct"] - weekly["lift_low"], color="#8FCFC8", thickness=2),
                                   text=[f"{v:.0f}%" for v in weekly["lift_pct"].round() + 0.0], textposition="top right", cliponaxis=False,
                                   hovertemplate="Week %{x} after launch: %{y:.1f}%<extra></extra>"))
        fig.add_hline(y=0, line_color="#94A3B8", line_width=1)
        fig.update_xaxes(title="Week after launch", dtick=1, range=[0.7, 8.6])
        fig.update_yaxes(title="Lift in night orders per user", ticksuffix="%")
        ui.chart(fig, 350)
        ui.reading(f"The lift drops from {weekly['lift_pct'].iloc[0]:.0f}% to about {abs(round(weekly['lift_pct'].iloc[-1])):.0f}%. Comparing each user's first two weeks with their last two confirms the "
                   f"fade is not chance ({p_text(fade['p_value'])}). This pattern is called a novelty effect. Bars show 95% ranges.")

    with ui.panel("All measures"):
        t = effects.reset_index()
        money = t["metric"].str.contains("₹")
        show = lambda v, m: rupees(v) if m else f"{v:.4f}"
        ui.table(pd.DataFrame({
            "Measure": t["metric"].str.replace(" (₹)", "", regex=False), "Free delivery": [show(v, m) for v, m in zip(t["free"], money)],
            "Control": [show(v, m) for v, m in zip(t["control"], money)], "Difference": [show(v, m) for v, m in zip(t["difference"], money)],
            "95% range": [f"{show(a, m)} to {show(b, m)}" for a, b, m in zip(t["low"], t["high"], money)],
            "Lift": [f"{v:+.1f}%" for v in t["lift_pct"]], "Significance": [p_text(p) for p in t["p_value"]]}))
        st.caption("\\* Compares only people who ordered. Free delivery can change who orders, so read these as descriptions, not as clean test results. "
                   "The first row is the main measure; the others are supporting.")
        sure = "clearly" if conversion["low"] > 0 else "not clearly"
        ui.reading(f"Free delivery did {sure} bring in more night customers ({percent(100 * conversion['free'], 1)} against {percent(100 * conversion['control'], 1)}). "
                   "It made existing night customers order more often, at a lower margin per order.")

    left, right = st.columns([1.15, 1])
    with left, ui.panel("Was the split fair?"):
        r = randomisation()
        number = lambda v: "–" if pd.isna(v) else indian_number(v) if v > 10000 else f"{v:,.2f}"
        ui.table(pd.DataFrame({"Check": r["check"], "Free delivery": r["free"].map(number), "Control": r["control"].map(number),
                               "Std. difference": ["–" if pd.isna(v) else f"{v:.3f}" for v in r["std_difference"]], "P value": [f"{p:.3f}" for p in r["p_value"]]}))
        tenure = r.iloc[-1]
        ui.reading(f"The groups match on size, city and past orders. Sign-up date differs by {abs(tenure['free'] - tenure['control']):.0f} days on average, which is tiny "
                   f"(standardised difference {abs(tenure['std_difference']):.3f}; below 0.1 is usually fine). Adjusting for it leaves the result almost unchanged: "
                   f"{experiment.tenure_adjusted(ui.load_data()['users']):+.4f} orders per user, against {main['difference']:+.4f}.")
    with right, ui.panel("Lift by city"):
        c = by_city().sort_values("lift_pct")
        fig = go.Figure(go.Scatter(x=c["lift_pct"], y=c.index.astype(str), mode="markers", marker=dict(size=11, color=ui.FREE_COLOUR), hovertemplate="%{y}: %{x:.1f}%<extra></extra>",
                                   error_x=dict(type="data", symmetric=False, array=c["lift_high"] - c["lift_pct"], arrayminus=c["lift_pct"] - c["lift_low"], color="#8FCFC8", thickness=2)))
        fig.add_vline(x=0, line_color="#94A3B8", line_width=1)
        fig.update_xaxes(ticksuffix="%", title="Lift with 95% range")
        ui.chart(fig, 300)
        st.caption("The ranges overlap, so the cities cannot be ranked by lift.")

    with ui.panel("Could this result be wrong?"):
        ui.table(doubts().rename(columns={"question": "Question", "worry": "How likely?", "evidence": "What the data shows"}), text=True)
        ui.reading("Free delivery did raise night orders over these eight weeks. The weak point is assuming that the average will last. "
                   "The recommendation does not assume it: the plan is estimated from the control group, who paid the fee throughout.")
        st.caption("A stronger follow-up would switch whole stores, not single users, between free and paid delivery, and run for longer.")
