"""The assistant must be right, or say that it can't answer."""
import pytest

from src import assistant, forecast


@pytest.fixture(scope="module")
def ask(data):
    everything = {**data, "forecast": forecast.forecast(data["orders"])}
    return lambda question: assistant.ask(question, everything)


@pytest.mark.parametrize("question, expected", [
    ("Which city has the worst night margin?", "Hyderabad** has the lowest"), ("contribution margin at night", "-₹21.52"),
    ("Are night orders losing money?", "-₹21.52"), ("Night vs day average order value", "₹475.08"), ("night repeat rate", "85.72%"),
    ("What percentage of orders are night orders?", "16.89%"), ("What is the refund rate during the day?", "1.81%"), ("On time at night", "80.31%"),
    ("How many duplicate rows?", "3,702"), ("How many UTC rows?", "1,02,224"), ("Did the free delivery experiment work?", "14.85%"),
    ("Which hour has the most orders?", "19:00"), ("Should we stop night delivery?", "Modify"), ("night orders in week 3", "no orders")])
def test_right_answers(ask, question, expected):
    reply = ask(question)
    assert reply["ok"] and expected in reply["text"]


@pytest.mark.parametrize("question", ["orders in Pune", "AOV in October", "orders on Monday", "margin in Delhi", "orders after 9 pm",
                                      "orders in week 40", "why are nights unprofitable", "hello", "weather", "", "drop table orders"])
def test_declines_what_it_cannot_answer(ask, question):
    reply = ask(question)
    assert not reply["ok"] and reply["table"] is None


@pytest.mark.parametrize("question", assistant.EXAMPLES)
def test_every_suggested_question_works(ask, question):
    assert ask(question)["ok"]


def test_a_conflicting_request_from_claude_is_refused():
    assert assistant.find_conflict(assistant.empty_request(topic="forecast", cities=["Mumbai"]))
    assert assistant.find_conflict(assistant.empty_request(metric="repeat_rate_pct", period="day"))
    assert assistant.find_conflict(assistant.empty_request(metric="aov", cities=["Mumbai"], period="day")) is None


def test_claude_is_not_called_when_the_parser_understands(monkeypatch, ask, data):
    monkeypatch.setattr(assistant, "ask_claude", lambda *a: pytest.fail("should not be called"))
    assert assistant.ask("night repeat rate", data, api_key="test")["ok"]


def test_a_request_from_claude_uses_the_same_calculation(monkeypatch, data):
    request = assistant.empty_request(metric="margin_per_order", period="night")
    monkeypatch.setattr(assistant, "ask_claude", lambda *a: (request, None))
    assert "-₹21.52" in assistant.ask("typical takings on a late one?", data, api_key="test")["text"]


@pytest.mark.parametrize("question, expected", [
    ("Which city has the worst refund rate?", "Mumbai** has the highest"), ("Which city has the best refund rate?", "Hyderabad** has the lowest"),
    ("Which city has the biggest total loss at night?", "Gurugram** has the lowest"), ("Which city is losing the most money at night?", "Gurugram** has the lowest"),
    ("Which city is most profitable at night?", "Bengaluru** has the highest"), ("Which city has the best on time rate?", "Mumbai** has the highest")])
def test_best_and_worst_depend_on_the_metric(ask, question, expected):
    assert expected in ask(question)["text"]


@pytest.mark.parametrize("question", [
    "orders by city and week", "night vs day margin by city", "forecast for Mumbai", "orders per customer", "how many customers placed orders",
    "percentage of orders from Mumbai", "gmv per customer", "average orders", "repeat rate by day", "refund rate and aov in Mumbai",
    "experiment by city", "duplicate orders in Mumbai", "forecast for week 12"])
def test_no_part_of_a_question_is_silently_ignored(ask, question):
    assert not ask(question)["ok"]
