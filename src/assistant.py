"""Ask the Data: turn a question into a small request, then calculate the answer from the clean orders.

    question -> request {metric, group_by, cities, period, weeks, group, rank} -> answer_request() -> text + table

Two ways to build the request:
  1. parse_question(): word matching. Always available and needs no API key.
  2. ask_claude():     optional. Claude only fills in the request. It never sees data and never writes a number.
Both use the same calculation. A word the parser does not know is reported, not ignored, because ignoring
"Pune" would return the total for all cities as if it were Pune.
"""
import re
from typing import Literal, Optional

import pandas as pd

from src import behaviour, decision, metrics
from src.config import CITIES, CITY_MAP, CONTROL, FREE, GROUP_NAMES, LAST_WEEK, LAUNCH_WEEK
from src.formatting import indian_number, percent, rupees, rupees_short

# metric -> (label, format, phrases that mean it)
METRICS = {
    "margin_per_order": ("Contribution margin per order", rupees,
                         ["contribution margin per order", "contribution margin", "margin per order", "margin", "profitable",
                          "profitability", "profit", "making money", "make money", "losing money", "lose money", "loses money",
                          "loss per order", "burning cash"]),
    "contribution": ("Total contribution", rupees_short, ["total contribution", "total margin", "total profit", "total loss",
                      "losing the most money", "loses the most money"]),
    "net_gmv": ("Net GMV", rupees_short, ["net gmv", "gmv after refunds", "net sales"]),
    "gmv": ("GMV", rupees_short, ["total gmv", "gmv", "gross sales", "sales"]),
    "aov": ("Average order value", rupees, ["average order value", "avg order value", "aov", "basket size", "average basket", "basket"]),
    "on_time_pct": ("On-time delivery", percent, ["on time delivery", "on time percentage", "on time rate", "on time", "punctual"]),
    "refund_rate_pct": ("Refund rate", percent, ["refund rate", "refunded", "refunds", "refund"]),
    "repeat_rate_pct": ("Night repeat rate", percent, ["night repeat rate", "repeat rate", "repeat customers", "repeat", "retention"]),
    "night_share_pct": ("Night share of orders", percent, ["share of night orders", "night order percentage", "night share", "share of orders are night",
                          "percentage of orders are night orders", "percentage of orders are night", "percent of orders are night"]),
    "orders": ("Delivered orders", indian_number, ["number of orders", "delivered orders", "order count", "total orders", "how many orders", "orders", "order"]),
}
TOPICS = {
    "lift": ["free delivery lift", "free delivery work", "experiment result", "experiment", "ab test", "lift"],
    "forecast": ["next four weeks", "next 4 weeks", "forecast", "predict", "prediction", "expected demand", "demand"],
    "recommendation": ["should zippto", "should we continue", "should we stop", "recommendation", "recommend", "what should we do"],
    "habit": ["order more by day", "order more during the day", "daytime ordering", "daytime orders", "habit", "habits"],
    "duplicates": ["duplicate rows", "duplicate orders", "duplicates", "duplicate"],
    "utc": ["utc timestamps", "utc rows", "utc"],
}
GROUPINGS = {
    "city": ["by city", "per city", "each city", "which city", "which cities", "across cities", "city wise", "cities", "city"],
    "period": ["night versus day", "night vs day", "day vs night", "day versus night", "night and day", "day and night",
               "night compared with day"],
    "hour_band": ["by hour band", "which hour band", "hour band", "time band"],
    "hour": ["by hour", "each hour", "which hour", "hourly"],
    "week_no": ["by week", "per week", "each week", "which week", "weekly", "week wise"],
    "store_id": ["by store", "per store", "each store", "which store", "stores", "store"],
    "experiment_group": ["free delivery vs control", "free delivery versus control", "free delivery and control",
                         "control vs free delivery", "by group", "by experiment group", "each group"],
}
RANKS = {"lowest": ["lowest", "worst", "least", "smallest", "most negative", "weakest", "minimum"],
         "highest": ["highest", "best", "most", "largest", "biggest", "top", "maximum"]}
FILLER = set("""a an the is are was were be been do does did done what whats which how much many who when where of in on at for to
from and or with since launch after our we us i you it its this that there their them has have had show me tell give please can
could would will total overall number delivery deliveries
period time zippto by if any all get find out compare comparison between than only just during within made placed place work
works working build builds built create creates grow increase earn earned earning come free""".split())
# These words change the meaning of a plain total ("orders per customer"), so they are only allowed where they fit.
RATE_WORDS = set("value percentage percent rate average avg per".split())
PEOPLE_WORDS = set("customer customers people users user".split())
TOTALS = {"orders", "gmv", "net_gmv", "contribution"}
EXAMPLES = ["Which city has the worst night margin?", "Night vs day average order value", "What is the night repeat rate?",
            "On-time delivery by city at night", "Did the free delivery experiment work?", "Forecast the next four weeks",
            "How many orders in Mumbai in week 12?", "Do night customers build a daytime habit?"]


def empty_request(**changes):
    request = {"metric": None, "topic": None, "group_by": None, "cities": None, "period": None,
               "weeks": (LAUNCH_WEEK, LAST_WEEK), "group": None, "rank": None}
    request.update(changes)
    return request


def _take(text, phrases):
    """Remove the first phrase found (longest first). Return (found?, remaining text)."""
    for phrase in sorted(phrases, key=len, reverse=True):
        pattern = rf"\b{re.escape(phrase)}\b"
        if re.search(pattern, text):
            return True, re.sub(pattern, " ", text, count=1)
    return False, text


def find_conflict(request):
    """Refuse a request if part of it would be ignored. Used for both the parser's and Claude's requests."""
    if request["topic"]:                                      # topics have one fixed answer
        if (request["cities"] or request["weeks"] != (LAUNCH_WEEK, LAST_WEEK) or request["metric"] not in (None, "orders")
                or request["group_by"] not in (None, "period")):
            return "I can only answer that for all cities and the whole period. The matching dashboard page has more detail."
    elif request["metric"] in ("repeat_rate_pct", "night_share_pct") and (request["period"] == "day" or request["group_by"] == "period"):
        return "That metric is about nights only, so it can't be split into night and day."
    return None


def _find_rank(question, text, metric):
    """Does the question want the lowest or the highest value? "Worst" depends on the metric."""
    is_margin = metric in ("margin_per_order", "contribution")
    for rank, phrases in RANKS.items():
        opposite = "highest" if rank == "lowest" else "lowest"
        for phrase in sorted(phrases, key=len, reverse=True):
            found, rest = _take(text, [phrase])
            if not found:
                continue
            quality_word = phrase in ("worst", "weakest", "best", "most negative")
            if metric == "refund_rate_pct" and quality_word:
                return opposite, rest                          # the worst refund rate is the highest one
            if is_margin and not quality_word and re.search(r"\b(loss|lose|loses|losing|burning)\b", question):
                return opposite, rest                          # the biggest loss is the lowest margin
            return rank, rest
    if is_margin and "the most money" in question:             # taken as part of "losing the most money"
        return "lowest", text
    return None, text


def parse_question(question):
    """Return (request, problem). Exactly one of them is None."""
    text = " " + re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", question.lower())).strip() + " "
    request = empty_request()

    for topic, phrases in TOPICS.items():
        found, text = _take(text, phrases)
        if found and request["topic"] is None:
            request["topic"] = topic
            while found:                                  # drop other words for the same topic
                found, text = _take(text, phrases)

    weeks = re.search(r"\bweeks? (\d+)(?: (?:to|and) (\d+))?\b", text)
    if weeks:
        first, last = int(weeks[1]), int(weeks[2] or weeks[1])
        if not 1 <= first <= last <= LAST_WEEK:
            return None, f"The data covers weeks 1 to {LAST_WEEK}."
        request["weeks"], text = (first, last), text.replace(weeks[0], " ")
    found, text = _take(text, ["before launch", "pre launch"])
    if found:
        request["weeks"] = (1, LAUNCH_WEEK - 1)

    cities = []
    for spelling, city in CITY_MAP.items():
        found, text = _take(text, [spelling])
        if found and city not in cities:
            cities.append(city)
    request["cities"] = cities or None

    # Metric names such as "night repeat rate" contain "night", so look for metrics before periods.
    for metric in ["margin_per_order", "contribution", "net_gmv", "repeat_rate_pct", "night_share_pct"]:
        found, rest = _take(text, METRICS[metric][2])
        if found and (request["metric"] is None or metric == "contribution"):
            request["metric"], text = metric, rest
    groupings = []
    for grouping, phrases in GROUPINGS.items():
        found, text = _take(text, phrases)
        if found:
            groupings.append(grouping)
    for metric in ["aov", "on_time_pct", "refund_rate_pct", "gmv", "orders"]:
        found, rest = _take(text, METRICS[metric][2])
        if found:
            text = rest
            if request["metric"] and metric != "orders":        # "margin on orders" is one metric, "margin and GMV" is two
                return None, "Please ask about one metric at a time."
            request["metric"] = request["metric"] or metric
    request["rank"], text = _find_rank(question.lower(), text, request["metric"])

    night, text = _take(text, ["at night", "nights", "night time", "nighttime", "night", "midnight", "late night"])
    day, text = _take(text, ["by day", "daytime", "day time", "day"])
    if night and day:
        groupings.append("period")
    elif night or day:
        request["period"] = "night" if night else "day"
    free, text = _take(text, ["free delivery"])
    control, text = _take(text, ["control group", "control"])
    if free and control:
        groupings.append("experiment_group")
    elif free or control:
        request["group"] = FREE if free else CONTROL
    _, text = _take(text, ["group"])

    groupings = list(dict.fromkeys(groupings))
    if len(groupings) > 1:
        return None, "Please ask for one breakdown at a time, for example by city or night vs day."
    request["group_by"] = groupings[0] if groupings else "city" if len(cities) > 1 else None
    problem = find_conflict(request)
    if problem:
        return None, problem

    allowed = set(FILLER)
    if request["topic"] or request["metric"] not in TOTALS:
        allowed |= RATE_WORDS
    if request["topic"] or request["metric"] == "repeat_rate_pct":
        allowed |= PEOPLE_WORDS
    unknown = [word for word in text.split() if word not in allowed]
    if unknown:
        return None, "I don't recognise: **" + ", ".join(dict.fromkeys(unknown)) + "**. Leaving that out could give you a wrong answer."
    if request["metric"] is None and request["topic"] is None:
        return None, "I couldn't tell which metric you want."
    return request, None


def answer_request(request, data):
    """Calculate the answer. data needs: orders, store_nights, users, effects, forecast, answers."""
    if request["topic"]:
        return _answer_topic(request, data)
    metric, by, period = request["metric"], request["group_by"], request["period"]
    label, fmt, _ = METRICS[metric]
    if metric == "repeat_rate_pct":
        period = "night"
    if metric == "night_share_pct":
        period = None
    if request["rank"] and by is None:
        by = "city"
    if by == "period":
        period = None

    groups = [request["group"]] if request["group"] else None
    rows = metrics.filter_orders(data["orders"], request["cities"], request["weeks"], None, groups, period)
    if rows.empty:
        return {"text": "There are no orders for that selection. Night delivery started in week 9.", "table": None}

    scope = []
    if period:
        scope.append(f"{period} orders")
    if request["cities"]:
        scope.append(", ".join(request["cities"]))
    if groups:
        scope.append(f"{GROUP_NAMES[request['group']]} group")
    first, last = request["weeks"]
    scope.append("since launch" if (first, last) == (LAUNCH_WEEK, LAST_WEEK) else
                 f"week {first}" if first == last else f"weeks {first} to {last}")
    scope = "; ".join(scope)

    if by is None:
        return {"text": f"**{label}: {fmt(metrics.kpis(rows)[metric])}** ({scope}).", "table": None}

    if metric in ("repeat_rate_pct", "night_share_pct"):
        values = pd.Series({key: metrics.kpis(part)[metric] for key, part in rows.groupby(by, observed=True)}, dtype=float)
    else:
        values = metrics.summary(rows, by)[metric]
    names = {"experiment_group": GROUP_NAMES, "period": {"night": "Night", "day": "Day"},
             "hour": {h: f"{h:02d}:00" for h in range(24)}, "week_no": {w: f"Week {w}" for w in range(1, LAST_WEEK + 1)}}
    if by in names:
        values = values.rename(names[by])
    if by not in ("hour", "week_no", "hour_band"):
        values = values.sort_values(ascending=request["rank"] == "lowest")
    if request["rank"]:
        pick = values.idxmin() if request["rank"] == "lowest" else values.idxmax()
        text = f"**{pick}** has the {request['rank']} {label if label.startswith('GMV') else label[0].lower() + label[1:]}: **{fmt(values[pick])}** ({scope})."
    elif len(values) <= 4:
        text = f"**{label}** ({scope}): " + ", ".join(f"{key} **{fmt(value)}**" for key, value in values.items()) + "."
    else:
        text = f"**{label}** ({scope}):"
    table = pd.DataFrame({by.replace("_no", "").replace("_id", "").replace("_", " ").capitalize(): values.index.astype(str),
                          label: [fmt(v) for v in values]})
    return {"text": text, "table": table}


def _answer_topic(request, data):
    topic, answers = request["topic"], data["answers"]
    if topic == "lift":
        main = data["effects"].loc["Night orders per assigned user"]
        return {"table": None, "text":
                f"Free delivery raised night orders per assigned user by **{main['lift_pct']:.2f}%** "
                f"({main['free']:.4f} against {main['control']:.4f}; 95% interval {main['lift_low']:.1f}% to {main['lift_high']:.1f}%). "
                "The effect shrinks over time; see Experiment analysis for the weekly view."}
    if topic == "forecast":
        f = data["forecast"]
        return {"text": f"About **{indian_number(f['weekly'].sum())} night orders** over the next four weeks, "
                        f"or {f['daily']['forecast'].mean():.0f} a night. Method: {f['best']}.",
                "table": pd.DataFrame({"Week": [f"Week {w}" for w in f["weekly"].index],
                                       "Night orders": [indian_number(v) for v in f["weekly"]]})}
    if topic == "recommendation":
        plan = decision.recommend(decision.city_scenarios(data["users"], data["store_nights"]))
        return {"table": None, "text":
                f"**Modify it.** Charge everyone the delivery fee, keep nights in {' and '.join(plan['keep'])}, and pause "
                f"{' and '.join(plan['pause'])}. Estimated result for 8 weeks: **{rupees_short(plan['plan'])}**, "
                f"against {rupees_short(plan['actual'])} today."}
    if topic == "habit":
        gap = behaviour.day_order_change(data["users"])["gap"]
        return {"table": None, "text":
                f"**No sign of it.** After launch, night customers' daytime orders changed by {gap['free']:+.3f} per person and "
                f"everyone else's by {gap['control']:+.3f} (gap {gap['difference']:+.3f}, 95% interval {gap['low']:+.3f} to {gap['high']:+.3f})."}
    if topic == "duplicates":
        return {"text": f"**{indian_number(answers[10])}** duplicate order rows were removed.", "table": None}
    return {"text": f"**{indian_number(answers[11])}** raw rows were stamped in UTC.", "table": None}


# ---------------------------------------------------------------- optional: Claude reads the question
MODEL = "claude-opus-5-6"
INSTRUCTIONS = f"""You turn a business question into a request for a fixed set of calculations on Zippto's grocery orders.
You do not answer the question and you never state numbers.
Data: weeks 1 to {LAST_WEEK}; night delivery launched in week {LAUNCH_WEEK}. Night is 00:00 to 04:00. Cities: {', '.join(CITIES)}.
Use weeks {LAUNCH_WEEK} to {LAST_WEEK} unless the question names others. Fill in either topic or metric.
Topics: lift = did the free-delivery test work; forecast = next four weeks; recommendation = what the company should do;
habit = do night customers order more by day; duplicates and utc = data cleaning counts.
If the question needs anything else (another city, a date, a cause, a different metric), set supported to false."""


def ask_claude(question, api_key):
    """Return (request, problem), like parse_question. Only the question text is sent."""
    import anthropic
    from pydantic import BaseModel

    class Request(BaseModel):
        supported: bool
        topic: Optional[Literal["lift", "forecast", "recommendation", "habit", "duplicates", "utc"]]
        metric: Optional[Literal["margin_per_order", "contribution", "net_gmv", "gmv", "aov", "on_time_pct",
                                 "refund_rate_pct", "repeat_rate_pct", "night_share_pct", "orders"]]
        group_by: Optional[Literal["city", "period", "hour_band", "hour", "week_no", "store_id", "experiment_group"]]
        cities: list[Literal["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]]
        period: Optional[Literal["night", "day"]]
        first_week: int
        last_week: int
        group: Optional[Literal["free_delivery", "control"]]
        rank: Optional[Literal["lowest", "highest"]]

    try:
        reply = anthropic.Anthropic(api_key=api_key, timeout=30, max_retries=1).beta.messages.parse(
            model=MODEL, max_tokens=4000, system=INSTRUCTIONS, output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            messages=[{"role": "user", "content": question}], output_format=Request)
    except (anthropic.APIError, ValueError):
        return None, "The AI service is unavailable, and the built-in parser did not understand the question."
    r = reply.parsed_output if reply.stop_reason == "end_turn" else None
    if r is None or not r.supported or not (r.topic or r.metric):
        return None, "The available data and calculations can't answer that question."
    if not 1 <= r.first_week <= r.last_week <= LAST_WEEK:
        return None, f"The data covers weeks 1 to {LAST_WEEK}."
    request = empty_request(topic=r.topic, metric=r.metric, group_by=r.group_by, cities=r.cities or None, period=r.period,
                            weeks=(r.first_week, r.last_week), group=r.group, rank=r.rank)
    problem = find_conflict(request)
    return (None, problem) if problem else (request, None)


def ask(question, data, api_key=None):
    """The free built-in parser goes first. Claude is asked only if it fails and a key is set."""
    request, problem = parse_question(question)
    source = "built-in parser"
    if problem and api_key:
        request, problem = ask_claude(question, api_key)
        source = "Claude read the question; the numbers were calculated from the data"
    if problem:
        return {"text": problem, "table": None, "ok": False, "source": source}
    return {**answer_request(request, data), "ok": True, "source": source}
