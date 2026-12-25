from html import escape

import streamlit as st

from src import questions
from src.config import REPORTS, ROOT
from src.memo import build_memo
from views import common as ui


def render():
    ui.header("Business report", "The CFO memo, the 12 answers with their SQL, and how AI was used.")
    ui.filter_note(())
    pdf = REPORTS / "final_report.pdf"
    if pdf.exists():
        st.download_button("Download the full report (PDF)", pdf.read_bytes(), "zippto_night_owl_report.pdf", "application/pdf", icon=":material/download:")
    memo_tab, answers_tab, ai_tab = st.tabs(["CFO memo", "12 answers", "AI use and checks"])
    with memo_tab, ui.panel(key="memo"):
        m = build_memo(ui.load_facts())
        numbered = lambda items: "".join(f"<li>{i}</li>" for i in items)
        st.html(f'<div class="memo"><h2>{escape(m["title"])}</h2><h4>Recommendation</h4><p>{escape(m["recommendation"])}</p><h4>Evidence</h4><ol>'
                + numbered(f"<b>{escape(t)}</b> {escape(x)}" for t, x in m["findings"]) + "</ol><h4>Risks and limits</h4><ul>" + numbered(map(escape, m["risks"]))
                + "</ul><h4>Next actions</h4><ol>" + numbered(map(escape, m["actions"])) + "</ol></div>")
    with answers_tab:
        d = ui.load_data()
        sql, words = d["answers"], questions.describe(d["answers"])
        live = questions.pandas_answers(d["orders"], d["store_nights"], d["users"])
        matches = sum(live[n] == {k: v for k, v in sql[n].items()} if isinstance(sql[n], dict) else live[n] == sql[n] for n in live)
        st.caption(f"The answers come from SQL. {matches} of {len(live)} match a separate Pandas calculation run just now; questions 10 and 11 need the raw file and are checked by the test suite.")
        queries = questions.load_queries()
        for n, (answer, meaning) in words.items():
            with ui.panel(f"{n}. {questions.TITLES[n]}"):
                st.markdown(f"**{answer}**")
                st.markdown(meaning)
                with st.expander("Formula and SQL"):
                    st.markdown(f"Formula: {questions.FORMULAS[n]}")
                    st.code(queries[n], language="sql")
    with ai_tab, ui.panel(key="ai-use"):
        st.markdown((ROOT / "docs" / "AI_USAGE.md").read_text(encoding="utf-8"))
