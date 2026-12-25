import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(scope="session")
def data():
    from src import pipeline
    return {"orders": pipeline.load_table("orders"), "store_nights": pipeline.load_table("store_nights"),
            "users": pipeline.load_table("customer_summary"), "effects": pipeline.load_effects(), "answers": pipeline.load_answers()}
