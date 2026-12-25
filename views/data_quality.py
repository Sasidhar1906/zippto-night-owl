import pandas as pd
import streamlit as st

from src.config import PROCESSED
from src.formatting import indian_number
from views import common as ui


def render():
    ui.header("Data quality", "What was wrong in the raw file, what was changed, and how the result was checked. The raw files are never edited.")
    ui.filter_note(())
    report = pd.read_csv(PROCESSED / "data_quality_report.csv")
    checks = pd.read_csv(PROCESSED / "validation_checks.csv")
    first, last = report["rows_before"].iloc[0], report["rows_after"].iloc[-1]
    passed = (checks["result"] == "Pass").sum()
    ui.kpi_cards([("Raw rows", indian_number(first), "As supplied", ""), ("Rows removed or merged", indian_number(first - last), "Each one is listed below", ""),
                  ("Clean delivered orders", indian_number(last), "One row per order", ""),
                  ("Checks passed", f"{passed} of {len(checks)}", "Run on every build", "good" if passed == len(checks) else "bad")])
    with ui.panel("Issues found and corrected, in order"):
        ui.table(report.rename(columns={"issue": "Issue", "rows_affected": "Rows affected", "correction": "Correction", "rows_before": "Rows before", "rows_after": "Rows after"}),
                 {c: indian_number for c in ("Rows affected", "Rows before", "Rows after")}, text=True)
        st.caption("The raw file has 917 rows flagged as tests. 17 of them were duplicates, so 900 were left when the test orders were removed.")
    with ui.panel("Why the time zone matters most"):
        st.markdown("One order system saves UTC and the other saves IST. An order placed at 01:00 IST appears as 19:30 the evening before in UTC. "
                    "Without the 5 h 30 min correction, thousands of night orders would be counted as evening orders, and evening orders as night. "
                    "After the correction, there are no night orders before launch, which is what we should see.")
    with ui.panel("Validation checks"):
        ui.table(checks.rename(columns=str.capitalize), text=True)
