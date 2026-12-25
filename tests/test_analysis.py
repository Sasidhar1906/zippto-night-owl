"""Unit economics, experiment, decision rule, forecast and number formatting."""
import numpy as np
import pandas as pd
import pytest

from src import decision, experiment, forecast, metrics, unit_economics as ue
from src.config import FREE
from src.formatting import indian_number, name_list, rupees, rupees_short


@pytest.mark.parametrize("value, text", [(0, "0"), (999, "999"), (1000, "1,000"), (100000, "1,00,000"), (12345678, "1,23,45,678"), (-1234567, "-12,34,567"), (-0.2, "0")])
def test_indian_number(value, text):
    assert indian_number(value) == text


def test_rupees():
    assert rupees(-21.5178) == "-₹21.52"
    assert rupees_short(-631513) == "-₹6.32 lakh" and rupees_short(32123771) == "₹3.21 crore"


def test_name_list():
    assert [name_list(x) for x in ([], ["A"], ["A", "B"], ["A", "B", "C"])] == ["", "A", "A and B", "A, B and C"]


def test_an_empty_store_night_is_still_charged():
    orders = pd.DataFrame({"order_id": ["A"], "store_id": ["S1"], "order_date": [pd.Timestamp("2026-09-28")], "period": ["night"],
                           "since_launch": [1], "gmv": [500.0], "discount": [0.0], "margin_before_store": [50.0]})
    stores = pd.DataFrame({"store_id": ["S1", "S2"], "city": ["Mumbai", "Mumbai"], "night_enabled": [True, False]})
    nights = ue.build_store_nights(orders, stores, {"night_store_cost_per_store_per_night_inr": 2300.0})
    assert len(nights) == 56 and (nights["night_orders"] == 0).sum() == 55
    assert nights["contribution"].sum() == pytest.approx(50 - 56 * 2300)


def test_shared_store_cost_adds_back_to_the_total(data):
    assert data["orders"]["store_cost_share"].sum() == pytest.approx(16 * 56 * 2300)
    assert len(data["store_nights"]) == 16 * 56


def test_margin_steps_add_up(data):
    steps = metrics.margin_steps(metrics.filter_orders(data["orders"], weeks=(9, 16), period="night"))["rupees_per_order"]
    assert steps[:5].sum() == pytest.approx(steps[5]) and round(steps[5], 2) == data["answers"][6]["night"]


def test_every_assigned_user_is_kept(data):
    assert len(data["users"]) == 42000 and (data["users"]["night_orders"] == 0).any()
    assert experiment.users_by_week(data["orders"], data["users"]).to_numpy().sum() == data["users"]["night_orders"].sum()


def test_welch_matches_a_hand_calculation():
    a, b = np.array([1, 2, 3, 4.0]), np.array([2, 4, 6, 9.0])
    result = experiment.compare_means(a, b)
    error = np.sqrt(a.var(ddof=1) / 4 + b.var(ddof=1) / 4)
    assert result["difference"] == pytest.approx(-2.75)
    assert (result["low"] + result["high"]) / 2 == pytest.approx(-2.75) and result["high"] - result["low"] > 2 * 1.96 * error


def test_saved_experiment_table_is_current(data):
    pd.testing.assert_frame_equal(experiment.effects(data["users"]), data["effects"], rtol=1e-6)


def test_false_alarms_are_about_five_percent(data):
    """Placebo test: shuffle the labels 400 times. A 95% interval should wrongly exclude zero about 5% of the time."""
    orders = data["users"]["night_orders"].to_numpy()
    size, rng, alarms = (data["users"]["experiment_group"] == FREE).sum(), np.random.default_rng(0), 0
    for _ in range(400):
        shuffled = rng.permutation(orders)
        result = experiment.compare_means(shuffled[:size], shuffled[size:])
        alarms += not result["low"] < 0 < result["high"]
    assert 0.02 < alarms / 400 < 0.085


def test_decision_rule_pauses_only_clear_losses():
    table = pd.DataFrame({"actual": [-10.0, -20, -30], "fee_for_all": [50.0, -5, -100], "std_error": [10.0, 10, 10]}, index=["Good", "Unclear", "Bad"])
    plan = decision.recommend(table)
    assert plan["keep"] == ["Good", "Unclear"] and plan["pause"] == ["Bad"] and plan["plan"] == 45


def test_full_discount_case_matches_a_direct_calculation(data):
    """Work it out again from single orders: the control group's average night, scaled to all users, less store cost."""
    full = decision.if_zippto_pays_full_discount(data["users"], data["store_nights"])
    night = data["orders"].query("since_launch == 1 and period == 'night'")
    margin = 0.22 * night["gmv"] - night["discount"] + night["delivery_fee"] - night["rider_cost"] - night["packaging_cost"]
    assert full["actual"].sum() == pytest.approx(margin.sum() - 896 * 2300)
    users = data["users"].groupby(["city", "experiment_group"], observed=True).size()
    for city, row in full.iterrows():
        paid = margin[(night["city"] == city) & (night["experiment_group"] == "control")].sum()
        assert row["fee_for_all"] == pytest.approx(paid / users[city, "control"] * users[city].sum() - 4 * 56 * 2300)


def test_reasons_the_experiment_could_be_wrong(data):
    weekly, _ = experiment.weekly_effect(data["orders"], data["users"])
    table = experiment.could_it_be_wrong(data["orders"], data["users"], data["effects"], weekly)
    assert list(table["worry"]) == ["Unlikely"] * 4 + ["Cannot rule out"] + ["Real limit"] * 2
    night = data["orders"].query("since_launch == 1 and period == 'night'")
    assert set(night.loc[night["experiment_group"] == "control", "delivery_fee"]) == {25} and set(night.loc[night["experiment_group"] == FREE, "delivery_fee"]) == {0}
    broken = data["orders"].copy()                                                   # if the control group had not paid, the table must say so
    broken.loc[broken["experiment_group"] == "control", "delivery_fee"] = 0
    assert experiment.could_it_be_wrong(broken, data["users"], data["effects"], weekly)["worry"][2] == "Possible"


def test_forecast_never_uses_the_future(data):
    series = forecast.daily_night_orders(data["orders"])
    changed = series.copy()
    changed.iloc[42:] = 9999
    for model in forecast.MODELS.values():
        np.testing.assert_allclose(model(series.iloc[:42], series.index[42:]), model(changed.iloc[:42], series.index[42:]))
    result = forecast.forecast(data["orders"])
    assert len(result["daily"]) == 28 and result["scores"]["MAE"].is_monotonic_increasing


def test_the_written_conclusions_still_hold(data):
    """The report says these things in words. If the data changes and one stops being true, this fails."""
    from src.memo import key_facts
    f = key_facts(data["orders"], data["store_nights"], data["users"], data["effects"])
    assert f["night"]["margin_per_order"] < 0 < f["day"]["margin_per_order"] and f["before_store_per_order"] > 0
    assert f["plan"]["keep"] == ["Bengaluru", "Mumbai"] and f["plan"]["plan_low"] > 0
    assert f["plan"]["plan"] - f["plan_refunds"] < 0                                    # "the plan still loses money" after full refunds
    assert f["plan"]["plan"] - f["plan_refunds"] > f["plan"]["actual"]                  # "far less than today"
    assert f["full_discount_rule"]["keep"] == ["Bengaluru"] and f["plan_full_discount"] < 0
    assert f["plan_full_discount"] > f["full_discount"]["actual"].sum()                 # the plan still beats today
    assert f["lift"]["low"] > 0 and f["conversion"]["low"] < 0 < f["conversion"]["high"]
    assert f["fade"]["low"] > 0 and f["weekly"]["low"].iloc[-1] < 0 < f["weekly"]["high"].iloc[-1]
    for result in (f["habit"]["gap"], f["habit"]["experiment"]):
        assert result["low"] < 0 < result["high"]
