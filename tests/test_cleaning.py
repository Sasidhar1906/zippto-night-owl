"""Cleaning rules, run on the real raw files."""
import hashlib

import pandas as pd
import pytest

from src import cleaning
from src.config import RAW, ROOT
from src.pipeline import build_tables, load_table


@pytest.fixture(scope="module")
def built():
    return build_tables()


def test_raw_files_are_unchanged():
    for line in (ROOT / "data" / "raw_checksums.txt").read_text().splitlines():
        expected, name = line.split()
        assert hashlib.sha256((RAW / name.lstrip("*")).read_bytes()).hexdigest() == expected, name


def test_utc_becomes_ist_and_ist_is_left_alone():
    ist, is_utc = cleaning.to_ist(pd.Series(["2026-10-01T19:30:00Z", "2026-10-02 01:00:00"]))
    assert list(ist) == [pd.Timestamp("2026-10-02 01:00:00")] * 2
    assert list(is_utc) == [True, False]


def test_four_am_is_day(built):
    orders = built[1]["orders"]
    assert orders.loc[orders["period"] == "night", "hour"].max() == 3
    assert orders.loc[orders["period"] == "day", "hour"].min() >= 4


def test_all_data_checks_pass(built):
    checks = built[1]["validation_checks"]
    assert len(checks) == 13 and (checks["result"] == "Pass").all()


def test_report_rows_add_up(built):
    report = built[1]["data_quality_report"]
    assert (report["rows_before"].iloc[1:].to_numpy() == report["rows_after"].iloc[:-1].to_numpy()).all()
    assert report["rows_after"].iloc[-1] == len(built[1]["orders"])


def test_saved_tables_match_a_fresh_build(built):
    for name in ("orders", "store_nights", "customer_summary"):
        pd.testing.assert_frame_equal(built[1][name].reset_index(drop=True), load_table(name), check_dtype=False)
