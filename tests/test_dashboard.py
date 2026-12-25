"""Open every page the way a browser would, with normal, narrow and impossible filters."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")
PAGES = ["overview", "night_day", "city", "unit_costs", "customers", "experiment_page", "data_quality", "demand_forecast", "ask_data", "report"]
FILTERS = {
    "default": None,
    "narrow": {"cities": ["Mumbai"], "weeks": (12, 13), "bands": ["00-02 Early night", "17-22 Evening"], "groups": ["control"]},
    "day only": {"cities": None, "weeks": (1, 8), "bands": None, "groups": None},
    "night only": {"cities": None, "weeks": (9, 16), "bands": ["02-04 Late night"], "groups": None},
    "night button": {"cities": None, "weeks": (1, 16), "period": "night", "bands": None, "groups": None},
    "day button": {"cities": ["Gurugram"], "weeks": (9, 16), "period": "day", "bands": None, "groups": ["free_delivery"]},
    "contradiction": {"cities": None, "weeks": (9, 16), "period": "day", "bands": ["00-02 Early night"], "groups": None},
    "nothing left": {"cities": None, "weeks": (1, 4), "bands": ["00-02 Early night"], "groups": None},
}


def open_page(name, filters=None):
    app = AppTest.from_string(f"import views.{name} as page\npage.render()", default_timeout=60)
    if filters:
        app.session_state["filters"] = filters
    return app.run()


@pytest.mark.parametrize("filters", FILTERS)
@pytest.mark.parametrize("page", PAGES)
def test_page_opens(page, filters):
    app = open_page(page, FILTERS[filters])
    assert not app.exception and app.title


def test_app_starts():
    app = AppTest.from_file(APP, default_timeout=60).run()
    assert not app.exception
    assert app.title[0].value == "Executive overview"


def test_filters_change_the_numbers_and_reset():
    app = AppTest.from_file(APP, default_timeout=60).run()
    app.multiselect(key="f_city").set_value(["Hyderabad"]).run()
    assert app.session_state["filters"]["cities"] == ["Hyderabad"] and not app.exception
    app.button[0].click().run()
    assert app.session_state["filters"]["cities"] is None and not app.exception


def test_night_and_day_button(data):
    """The sidebar's Night and Day choices must show exactly the orders in the data, and Reset must clear them."""
    from src.formatting import indian_number
    since = data["orders"][data["orders"]["since_launch"] == 1]
    cards = lambda app: " ".join(h.proto.body for h in app.get("html"))
    app = AppTest.from_file(APP, default_timeout=60).run()
    for choice in ("Night", "Day"):
        app.radio(key="f_period").set_value(choice).run()
        assert not app.exception and app.session_state["filters"]["period"] == choice.lower()
        assert indian_number((since["period"] == choice.lower()).sum()) in cards(app)
    app.button[0].click().run()
    assert app.session_state["filters"]["period"] is None and indian_number(len(since)) in cards(app)


def test_unit_economics_follows_the_sidebar():
    assert len(open_page("unit_costs").get("button_group")) == 1                     # its own Night/Day control
    assert len(open_page("unit_costs", FILTERS["day button"]).get("button_group")) == 0   # hidden when the sidebar has chosen


def test_city_drill_down():
    app = open_page("city")
    app.selectbox[0].set_value("Mumbai").run()
    app.selectbox[1].set_value("SMUM00").run()
    assert not app.exception
    app.selectbox[2].select_index(1).run()
    assert not app.exception and len(app.dataframe) == 1


def test_chat_page_answers():
    app = open_page("ask_data")
    app.chat_input[0].set_value("Which city has the worst night margin?").run()
    assert not app.exception and any("Hyderabad" in m.value for m in app.markdown)
