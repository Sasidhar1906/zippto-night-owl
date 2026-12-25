"""Paths and business definitions. Definitions come from data/raw/questions.md and cost_sheet.json."""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
SQL = ROOT / "sql"
REPORTS = ROOT / "reports"
DB_FILE = PROCESSED / "zippto.db"
GOODS_MARGIN = json.loads((RAW / "cost_sheet.json").read_text())["gross_margin_on_goods"]

DATA_START = pd.Timestamp("2026-08-03")     # first day of week 1
LAUNCH = pd.Timestamp("2026-09-28")         # night delivery starts, 00:00 IST, first day of week 9
LAST_DAY = pd.Timestamp("2026-11-22")       # last day of week 16
LAUNCH_WEEK, LAST_WEEK = 9, 16
NIGHT_END_HOUR = 4                          # night = 00:00 to 03:59:59, so 04:00 itself is day

CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
FREE, CONTROL = "free_delivery", "control"
GROUP_NAMES = {FREE: "Free delivery", CONTROL: "Control"}

# Every spelling found in the raw file (lower-cased) and the city it means.
CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}

# (name, first hour, hour after the last one)
HOUR_BANDS = [
    ("00-02 Early night", 0, 2), ("02-04 Late night", 2, 4), ("04-12 Morning", 4, 12),
    ("12-17 Afternoon", 12, 17), ("17-22 Evening", 17, 22), ("22-24 Late evening", 22, 24),
]
BAND_NAMES = [band[0] for band in HOUR_BANDS]
