"""Shared pieces: data loading, filters, cards, tables and chart styling."""
import re
from html import escape

import pandas as pd
import streamlit as st

from src import forecast, memo, metrics, pipeline
from src.config import BAND_NAMES, CITIES, FREE, CONTROL, GROUP_NAMES, LAST_WEEK, LAUNCH_WEEK, PROCESSED, ROOT

NIGHT, DAY = "#4F46E5", "#D97706"
FREE_COLOUR, CONTROL_COLOUR = "#0F9F8F", "#475569"
GOOD, BAD, GREY = "#0E9F6E", "#E02424", "#94A3B8"
INK, MUTED = "#1B2540", "#5A6684"


# ---------------------------------------------------------------- data (loaded once per server)
@st.cache_resource(show_spinner="Loading the cleaned orders…")
def load_data():
    if not (PROCESSED / "business_answers.json").exists():
        pipeline.run()
    orders = pipeline.load_table("orders")
    for col in ["city", "hour_band", "period", "experiment_group", "store_id"]:
        orders[col] = orders[col].astype("category")            # less memory, faster filters
    return {"orders": orders, "store_nights": pipeline.load_table("store_nights"),
            "users": pipeline.load_table("customer_summary"), "effects": pipeline.load_effects(),
            "answers": pipeline.load_answers()}


@st.cache_data(show_spinner="Calculating…")
def load_facts():
    d = load_data()
    return memo.key_facts(d["orders"], d["store_nights"], d["users"], d["effects"])


@st.cache_data(show_spinner="Fitting the forecast…")
def load_forecast(city=None):
    orders = load_data()["orders"]
    return forecast.forecast(orders if city is None else orders[orders["city"] == city])


# ---------------------------------------------------------------- filters
def sidebar_filters():
    """Drawn on every page, so a choice stays in place when the page changes."""
    with st.sidebar:
        st.markdown("### Filters")
        cities = st.multiselect("City", CITIES, placeholder="All cities", key="f_city")
        weeks = st.slider("Weeks", 1, LAST_WEEK, (LAUNCH_WEEK, LAST_WEEK), key="f_weeks",
                          help="Night delivery launched in week 9. The report's numbers use weeks 9 to 16.")
        period = st.radio("Time of day", ["All", "Night", "Day"], horizontal=True, key="f_period", help="Night is 00:00 to 04:00.")
        bands = st.multiselect("Hour band", BAND_NAMES, placeholder="All hours", key="f_band")
        groups = st.multiselect("Experiment group", [FREE, CONTROL], format_func=GROUP_NAMES.get,
                                placeholder="Both groups", key="f_group")
        st.button("Reset filters", on_click=reset_filters, width="stretch")
    st.session_state["filters"] = {"cities": cities or None, "weeks": weeks, "bands": bands or None, "groups": groups or None,
                                   "period": None if period == "All" else period.lower()}


def reset_filters():
    st.session_state.update(f_city=[], f_weeks=(LAUNCH_WEEK, LAST_WEEK), f_period="All", f_band=[], f_group=[])


ALL_FILTERS = ("cities", "weeks", "period", "bands", "groups")


def chosen_period():
    """The sidebar's Night or Day choice, or None for all orders."""
    return (st.session_state.get("filters") or {}).get("period")


def filtered_orders(use=ALL_FILTERS, period=None):
    """Orders after the sidebar filters named in `use`. A page can fix the period itself. Stops politely if nothing is left."""
    chosen = st.session_state.get("filters") or {"weeks": (LAUNCH_WEEK, LAST_WEEK)}
    rows = metrics.filter_orders(load_data()["orders"], **{**{k: chosen.get(k) for k in use}, "period": period or (chosen.get("period") if "period" in use else None)})
    if rows.empty:
        st.info(f"No {period + ' ' if period else ''}orders match these filters. Night delivery started in week 9 and runs from 00:00 to 04:00. "
                "Change the weeks, time of day or hour bands in the sidebar.")
        st.stop()
    return rows


def filter_note(use=ALL_FILTERS):
    chosen = st.session_state.get("filters") or {}
    names = {"cities": "city", "weeks": "week", "period": "time of day", "bands": "hour band", "groups": "experiment group"}
    active_but_unused = [names[k] for k in names if k not in use and chosen.get(k) and
                         not (k == "weeks" and chosen[k] == (LAUNCH_WEEK, LAST_WEEK))]
    if active_but_unused:
        st.caption(f"This page does not use the {' and '.join(active_but_unused)} filter.")


# ---------------------------------------------------------------- layout pieces
def header(title, lead):
    st.title(title, anchor=False)
    st.html(f'<p class="lead">{escape(lead)}</p>')


def panel(title=None, help_text=None, key=None):
    """A white rounded card. The key stays the same between reruns, so open sections stay open."""
    name = key or re.sub(r"[^a-z0-9]+", "-", title.lower())
    box = st.container(key=f"panel-{name}")
    if title:
        box.subheader(title, anchor=False, help=help_text)
    return box


def tone(value):
    return "good" if value > 0 else "bad" if value < 0 else ""


def kpi_cards(cards):
    """cards: list of (label, value text, note, tone). Tone is '', 'good' or 'bad'."""
    html = "".join(f'<div class="kpi"><div class="label">{escape(label)}</div><div class="value {css}">{escape(value)}</div>'
                   f'<div class="note">{escape(note)}</div></div>' for label, value, note, css in cards)
    st.html(f'<div class="kpis">{html}</div>')


def reading(text):
    """What the chart says, in one or two sentences."""
    st.html(f'<div class="reading">{text}</div>')


def table(frame, formats=None, signed=(), text=False):
    """Simple HTML table. `signed` columns are coloured green or red."""
    formats = formats or {}
    head = "".join(f"<th>{escape(str(c))}</th>" for c in frame.columns)
    body = ""
    for _, row in frame.iterrows():
        cells = ""
        for col, value in row.items():
            missing = not isinstance(value, str) and pd.isna(value)
            shown = "–" if missing else formats[col](value) if col in formats else str(value)
            css = f' class="{tone(value)}"' if col in signed and not missing else ""
            cells += f"<td><span{css}>{escape(shown)}</span></td>"
        body += f"<tr>{cells}</tr>"
    st.html(f'<div class="table-wrap"><table class="grid{" text" if text else ""}"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')


def chart(fig, height=320, legend=False, key=None):
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=30 if legend else 12, b=8), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Manrope, sans-serif", size=13, color=INK), showlegend=legend, bargap=0.35, bargroupgap=0.08,
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, title=None), hoverlabel=dict(bgcolor="#111C3A", font_color="#fff"))
    fig.update_xaxes(showgrid=False, linecolor="#D9DFEA", tickfont_color=MUTED, title_font_color=MUTED, automargin=True)
    fig.update_yaxes(gridcolor="#EBEFF5", zerolinecolor="#94A3B8", zerolinewidth=1, tickfont_color=MUTED, title_font_color=MUTED, automargin=True)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=key)


def css():
    st.html(f"<style>{(ROOT / 'assets' / 'style.css').read_text(encoding='utf-8')}</style>")
