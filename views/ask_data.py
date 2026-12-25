import os

import streamlit as st

from src import assistant
from views import common as ui


def api_key():
    try:
        return st.secrets.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
    except FileNotFoundError:                                     # no secrets file: normal on a local machine
        return os.environ.get("ANTHROPIC_API_KEY")


def render():
    ui.header("Ask the data", "Type a question in plain English. Every number is calculated from the cleaned orders, never written by an AI.")
    ui.filter_note(())
    key = api_key()
    st.caption("Questions the built-in parser can't read are sent to Claude, which only picks the calculation to run." if key else
               "Running on the built-in parser. It covers orders, GMV, order value, margin, on-time, refunds, repeat rate, the experiment and the forecast.")
    history = st.session_state.setdefault("chat", [])
    picked = st.pills("Try one of these", assistant.EXAMPLES, key=f"pick_{len(history)}")
    typed = st.chat_input("For example: which city has the worst night margin?", max_chars=300)
    question = typed or picked
    if question:
        data = {**ui.load_data(), "forecast": ui.load_forecast()}
        with st.spinner("Calculating…"):
            history.append((question, assistant.ask(question, data, key)))
        st.rerun()
    for asked, reply in reversed(history):
        with st.chat_message("user"):
            st.markdown(asked)
        with st.chat_message("assistant"):
            st.markdown(reply["text"])
            if reply["table"] is not None:
                ui.table(reply["table"])
            if not reply["ok"]:
                st.markdown("Try naming a metric, a city, night or day, and a week. For example: *refund rate in Mumbai at night*.")
            st.caption(f"Read by: {reply['source']}")
