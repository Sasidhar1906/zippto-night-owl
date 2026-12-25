"""Build reports/final_report.pdf and reports/answer_table.md.   Run:  python -m src.build_report

Needs requirements-dev.txt. Every number comes from the processed data.
"""
import re
from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle

from src import experiment, forecast, metrics, pipeline, questions
from src.config import GOODS_MARGIN, PROCESSED, REPORTS, ROOT
from src.formatting import indian_number, p_text, rupees, rupees_short
from src.memo import build_memo, key_facts

FIGURES = REPORTS / "figures"
NAVY, NIGHT, GOOD, BAD, TEAL, MUTED = "#111C3A", "#4F46E5", "#0E9F6E", "#E02424", "#0F9F8F", "#5A6684"

fonts = Path(matplotlib.get_data_path()) / "fonts" / "ttf"                    # DejaVu has the rupee sign
for name, file in (("Body", "DejaVuSans.ttf"), ("Bold", "DejaVuSans-Bold.ttf"), ("Mono", "DejaVuSansMono.ttf")):
    pdfmetrics.registerFont(TTFont(name, str(fonts / file)))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="Bold", italic="Body", boldItalic="Bold")

style = lambda name, **k: ParagraphStyle(name, **{"fontName": "Body", "fontSize": 9, "leading": 13.2, "textColor": colors.HexColor("#1B2540"), "spaceAfter": 5, **k})
BODY, SMALL = style("body"), style("small", fontSize=7.6, leading=10.6, spaceAfter=0)
H1 = style("h1", fontName="Bold", fontSize=15, leading=19, spaceAfter=7, textColor=colors.HexColor(NAVY))
H2 = style("h2", fontName="Bold", fontSize=10.3, leading=14, spaceBefore=6, spaceAfter=3, textColor=colors.HexColor(NAVY))
ITEM, CODE = style("item", leftIndent=12, bulletIndent=1, spaceAfter=3), style("code", fontName="Mono", fontSize=6.3, leading=8.2)


def grid(rows, widths):
    cells = [[Paragraph(f"<b>{escape(str(c))}</b>" if i == 0 else escape(str(c)), SMALL) for c in row] for i, row in enumerate(rows)]
    table = Table(cells, colWidths=[w * mm for w in widths], repeatRows=1)
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8ECFB")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#D9DFEA")), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return table


def bullets(items, numbered=False):
    return [Paragraph(text, ITEM, bulletText=f"{i}." if numbered else "•") for i, text in enumerate(items, 1)]


def make_axes(title, size=(6.9, 2.6)):
    figure, ax = plt.subplots(figsize=size)
    ax.set_title(title, loc="left", fontsize=9.5, fontweight="bold", color=NAVY)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=8, colors=MUTED)
    ax.grid(axis="y", color="#EBEFF5")
    ax.set_axisbelow(True)
    return figure, ax


def save(figure, name):
    figure.tight_layout()
    figure.savefig(FIGURES / name, dpi=180)
    plt.close(figure)
    width, height = figure.get_size_inches()
    return Image(str(FIGURES / name), width=172 * mm, height=172 * mm * height / width)


def draw_charts(night_orders, facts, demand):
    steps = metrics.margin_steps(night_orders)
    figure, ax = make_axes("One night order, from goods margin to contribution (₹)")
    running = 0
    for i, (step, value) in enumerate(steps.itertuples(index=False)):
        total = i == len(steps) - 1
        start = 0 if total else running
        ax.bar(i, value, bottom=start, width=0.6, color=NAVY if total else GOOD if value > 0 else BAD)
        ax.annotate(f"{value:,.2f}", (i, max(start, start + value)), xytext=(0, 3), textcoords="offset points", ha="center", fontsize=8)
        running += 0 if total else value
    ax.axhline(0, color=MUTED, lw=0.8)
    ax.set_xticks(range(len(steps)), [s.replace(" after ", "\nafter ") for s in steps["step"]])
    ax.set_ylim(min(running, 0) - 15, steps["rupees_per_order"][:2].sum() * 1.15)
    margin = save(figure, "night_margin.png")

    s = facts["scenarios"]
    figure, ax = make_axes("Orders per store per night, against the number needed to break even")
    ax.bar(s.index, s["orders_per_store_night"], width=0.5, color=NIGHT, label="Actual")
    for i, (actual, need) in enumerate(zip(s["orders_per_store_night"], s["break_even_now"])):
        ax.text(i, actual / 2, f"{actual:.0f}", ha="center", color="white", fontsize=9)
        ax.plot([i - 0.32, i + 0.32], [need, need], color=NAVY, lw=2.5, label="Needed" if i == 0 else None)
        ax.text(i + 0.35, need, f"{need:.0f}", va="center", fontsize=8)
    ax.set_ylim(0, s["break_even_now"].max() * 1.3)
    ax.legend(fontsize=8, frameon=False, ncols=2, loc="upper right")
    breakeven = save(figure, "break_even.png")

    w = facts["weekly"]
    figure, ax = make_axes("Lift from free delivery by week after launch (%), with 95% ranges")
    ax.errorbar(w["week_no"] - 8, w["lift_pct"], yerr=[w["lift_pct"] - w["lift_low"], w["lift_high"] - w["lift_pct"]], color=TEAL, marker="o", capsize=3)
    ax.axhline(0, color=MUTED, lw=0.8)
    ax.set_xlabel("Week after launch", fontsize=8, color=MUTED)
    weekly = save(figure, "weekly_lift.png")

    figure, ax = make_axes("Night orders per day: actual and forecast")
    ax.plot(demand["history"].index, demand["history"], color=NIGHT, lw=1.6, label="Actual")
    d = demand["daily"]
    ax.plot(d["date"], d["forecast"], color=TEAL, ls="--", lw=2, label="Forecast")
    ax.fill_between(d["date"], d["low"], d["high"], color=TEAL, alpha=0.18, lw=0, label="Usual range")
    ax.set_ylim(0)
    ax.legend(fontsize=8, frameon=False, ncols=3, loc="lower left")
    return margin, breakeven, weekly, save(figure, "forecast.png")


def write_answer_table(answers):
    queries = questions.load_queries()
    lines = ["# The 12 business questions", "", "Built by `python -m src.build_report`. The SQL runs on `data/processed/zippto.db`.", "",
             "| # | Question | Answer | What it means |", "|---|---|---|---|"]
    words = questions.describe(answers)
    lines += [f"| {n} | {questions.TITLES[n]} | {a} | {m} |" for n, (a, m) in words.items()]
    for n in words:
        lines += ["", f"## Q{n}. {questions.TITLES[n]}", "", f"Formula: {questions.FORMULAS[n]}", "", "```sql", queries[n], "```"]
    (REPORTS / "answer_table.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def markdown_to_flow(text):
    """Enough Markdown for docs/AI_USAGE.md: headings, bullets, bold and code."""
    flow = []
    for block in text.strip().split("\n\n"):
        inline = lambda t: re.sub(r"`(.+?)`", r'<font name="Mono" size="8">\1</font>', re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(t)))
        if block.startswith("### "):
            flow.append(Paragraph(inline(block[4:]), H2))
        elif block.startswith("- "):
            flow += bullets([inline(line[2:]) for line in block.split("\n")])
        else:
            flow.append(Paragraph(inline(block), BODY))
    return flow


def build():
    FIGURES.mkdir(parents=True, exist_ok=True)
    orders, nights, users = (pipeline.load_table(t) for t in pipeline.TABLES)
    effects, answers = pipeline.load_effects(), pipeline.load_answers()
    facts, demand = key_facts(orders, nights, users, effects), forecast.forecast(orders)
    memo, plan, habit = build_memo(facts), facts["plan"], facts["habit"]
    since = orders[orders["since_launch"] == 1]
    margin, breakeven, weekly, future = draw_charts(since[since["period"] == "night"], facts, demand)
    write_answer_table(answers)
    P = lambda text, s=BODY: Paragraph(text, s)

    # Page 1: the memo
    story = [P("Memo to the CFO, Zippto", style("to", textColor=colors.HexColor(MUTED), spaceAfter=2)), P(escape(memo["title"]), H1), P("Recommendation", H2), P(escape(memo["recommendation"])),
             P("Evidence", H2), *bullets([f"<b>{escape(t)}</b> {escape(x)}" for t, x in memo["findings"]], True),
             P("Risks and limits", H2), *bullets(map(escape, memo["risks"])), P("Next actions", H2), *bullets(map(escape, memo["actions"]), True), PageBreak()]

    # Data quality
    dq, checks = pd.read_csv(PROCESSED / "data_quality_report.csv"), pd.read_csv(PROCESSED / "validation_checks.csv")
    story += [P("1. Data quality", H1), P("The raw file mixes two order systems. Problems were fixed in the order below, because time zones and city names must be right before duplicates and refunds can be matched. The raw files are never edited."),
              grid([["Issue", "Rows affected", "Correction", "Before", "After"]] + [[r.issue, indian_number(r.rows_affected), r.correction, indian_number(r.rows_before), indian_number(r.rows_after)] for r in dq.itertuples()], [36, 22, 74, 21, 21]),
              Spacer(1, 8), P("Checks that must pass on every build", H2), grid([["Check", "Result", "Detail"]] + checks.values.tolist(), [72, 16, 86]), PageBreak()]

    # Unit economics
    s, bands = facts["scenarios"], metrics.band_order(metrics.summary(since, "hour_band"))
    story += [P("2. Unit economics", H1), P("Net revenue = 22% × (GMV − discount) + delivery fee. Contribution margin = net revenue − rider − packaging − night store cost. Rider and packaging costs vary with orders. "
              f"The store cost is fixed at ₹2,300 per night store per night; all {len(nights)} store-nights are charged, including any with no orders (there were {int((nights['night_orders'] == 0).sum())}). Refunds are left out, as in the brief."),
              margin, breakeven,
              grid([["City", "Night result", "Margin per night order", "Orders per store-night", "Break-even now", "Result if all pay", "Break-even if all pay"]] +
                   [[c, rupees_short(r["actual"]), rupees(answers[7][c]), f"{r['orders_per_store_night']:.1f}", f"{r['break_even_now']:.1f}", rupees_short(r["fee_for_all"]), f"{r['break_even_with_fee']:.1f}"] for c, r in s.iterrows()], [26, 25, 27, 25, 22, 27, 22]),
              Spacer(1, 7), grid([["Hour band", "Orders", "Average order", "Margin per order"]] + [[b, indian_number(r["orders"]), rupees(r["aov"]), rupees(r["margin_per_order"])] for b, r in bands.iterrows()], [50, 40, 42, 42]),
              Spacer(1, 6), P(f"Charging everyone in all four cities would still lose {rupees_short(-plan['fee_only'])}, so the fee alone does not fix nights. The two quiet cities must also close at night."),
              KeepTogether([P("What if refunds or discounts cost more than the formula says?", H2),
                            grid([["Everyone pays the fee", "Agreed formula", "Every refund a full loss", "Zippto pays the full discount"]] +
                                 [[c, rupees_short(r["fee_for_all"]), rupees_short(r["fee_for_all"] - r["refunds_if_all_pay"]), rupees_short(facts["full_discount"].loc[c, "fee_for_all"])] for c, r in s.iterrows()] +
                                 [["Recommended plan", rupees_short(plan["plan"]), rupees_short(plan["plan"] - facts["plan_refunds"]), rupees_short(facts["plan_full_discount"])]], [48, 38, 44, 44]),
                            Spacer(1, 5), P(f"The formula takes {100 * GOODS_MARGIN:.0f}% of (GMV − discount), so it counts only {100 * GOODS_MARGIN:.0f}% of a discount as Zippto's cost. That is right if sellers pay the rest. "
                                            f"If Zippto pays all of it, the same decision rule keeps only {' and '.join(facts['full_discount_rule']['keep'])}. The case for pausing {' and '.join(plan['pause'])} holds either way.")]), Spacer(1, 10)]

    # Answers
    words = questions.describe(answers)
    story += [P("3. The 12 business questions", H1), grid([["#", "Question", "Answer", "What it means"]] + [[n, questions.TITLES[n], a, m] for n, (a, m) in words.items()], [8, 40, 60, 66]), PageBreak()]

    # Experiment
    balance = experiment.check_randomisation(users)
    show = lambda v, metric: rupees(v) if "₹" in metric else f"{v:.4f}"
    dash = lambda v, d=2: "–" if pd.isna(v) else indian_number(v) if v > 10000 else f"{v:,.{d}f}"
    sub = facts["subsidy"]
    story += [P("4. The free-delivery experiment", H1), P("Users were assigned at random, so the comparison is between users, not orders, and users who never ordered count as zero."),
              P("Were the groups alike before the test?", H2), grid([["Check", "Free delivery", "Control", "Std. difference", "p-value"]] + [[r.check, dash(r.free), dash(r.control), dash(r.std_difference, 3), f"{r.p_value:.3f}"] for r in balance.itertuples()], [66, 28, 28, 28, 24]),
              Spacer(1, 4), P(f"Yes. Sign-up date differs slightly, but the difference is tiny, and adjusting for it leaves the effect at {experiment.tenure_adjusted(users):+.4f} orders per user (unadjusted {facts['lift']['difference']:+.4f})."),
              P("Results", H2), grid([["Measure", "Free delivery", "Control", "95% range of difference", "Lift", "p-value"]] + [[m.replace(" (₹)", ""), show(r["free"], m), show(r["control"], m), f"{show(r['low'], m)} to {show(r['high'], m)}", f"{r['lift_pct']:+.1f}%", p_text(r["p_value"]).removeprefix("p ").removeprefix("= ")] for m, r in effects.iterrows()], [55, 23, 22, 36, 17, 21]),
              Spacer(1, 3), P("* Compares only people who ordered, so it is descriptive. The first row is the main measure. Averages use Welch's t-test; ratios use a bootstrap that resamples users.", SMALL), Spacer(1, 6), weekly,
              P(f"The fade between the first and last two weeks is itself significant ({p_text(facts['fade']['p_value'])}). Free delivery produced about {indian_number(sub['extra_orders'])} extra orders and gave up {rupees_short(sub['margin_lost'])} of margin: {rupees(sub['cost_per_extra_order'], 0)} per extra order."),
              KeepTogether([P("Could this result be wrong?", H2), grid([["Question", "How likely?", "What the data shows"]] + experiment.could_it_be_wrong(orders, users, effects, facts["weekly"]).values.tolist(), [48, 26, 100]), Spacer(1, 5),
                            P("Free delivery did raise night orders over these eight weeks. The weak point is assuming that the average will last. The recommendation does not assume it: "
                              "the plan is estimated from the control group, who paid the fee throughout.")]), PageBreak()]

    # Bonus
    g, e, best = habit["gap"], habit["experiment"], demand["scores"].iloc[0]
    story += [P("5. Customer habit and demand forecast", H1), P("Do night customers order more by day?", H2),
              P(f"No sign of it. Between the eight weeks before launch and the eight after, day orders per person changed by {g['free']:+.3f} for night customers and {g['control']:+.3f} for everyone else: a gap of {g['difference']:+.3f} (95% range {g['low']:+.3f} to {g['high']:+.3f})."),
              P("People chose to become night customers, so this comparison can carry selection bias: they may differ in ways the data does not record. The randomised groups give a fairer test. "
                f"Free delivery changed day orders by {e['difference']:+.3f} per user (95% range {e['low']:+.3f} to {e['high']:+.3f}), which also includes zero."),
              P("Next four weeks", H2), P(f"About {indian_number(demand['weekly'].sum())} night orders, or {demand['daily']['forecast'].mean():.0f} a night. Each method was trained on earlier nights and tested on the next 14, twice. The method with the lowest error was: {best['model']}."),
              grid([["Method", "MAE", "RMSE"]] + [[r.model, f"{r.MAE:.1f}", f"{r.RMSE:.1f}"] for r in demand["scores"].itertuples()], [90, 42, 42]), Spacer(1, 6), future,
              P("The forecast assumes the current offer and cities stay the same. It would need to be redone after the recommended changes."), PageBreak()]

    # AI use, then SQL
    story += [P("6. AI use and verification", H1), *markdown_to_flow((ROOT / "docs" / "AI_USAGE.md").read_text(encoding="utf-8")), PageBreak(), P("Appendix: SQL for the 12 questions", H1)]
    for n, query in questions.load_queries().items():
        story.append(KeepTogether([P(f"Q{n}. {questions.TITLES[n]}", H2), Preformatted(query, CODE)]))

    def footer(canvas, doc):
        canvas.setFont("Body", 7.5)
        canvas.setFillColor(colors.HexColor(MUTED))
        canvas.drawString(18 * mm, 10 * mm, "Zippto Night Owl")
        canvas.drawRightString(192 * mm, 10 * mm, f"Page {doc.page}")

    SimpleDocTemplate(str(REPORTS / "final_report.pdf"), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=15 * mm, bottomMargin=17 * mm,
                      title="Zippto Night Owl: final report", author="Zippto Night Owl project").build(story, onFirstPage=footer, onLaterPages=footer)
    print("Wrote reports/final_report.pdf and reports/answer_table.md")


if __name__ == "__main__":
    build()
