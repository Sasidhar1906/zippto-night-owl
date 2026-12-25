# Zippto Night Owl: are late-night orders making or losing money?

Zippto, a 10-minute grocery app, launched midnight to 4 AM delivery in four cities and gave a random half of its users free delivery. The CFO says nights burn cash. The Growth team says they build habits. This project cleans about 340,000 raw orders and settles the question.

- **Dashboard:** _add the Streamlit link here after deploying_
- **Report:** [reports/final_report.pdf](reports/final_report.pdf) (page 1 is the CFO memo)
- **Answers with SQL:** [reports/answer_table.md](reports/answer_table.md)

## The answer

**Modify night delivery; do not expand it.** Charge everyone the ₹25 fee, keep Bengaluru and Mumbai, and pause Gurugram and Hyderabad. This moves nights from a loss of ₹6.32 lakh over eight weeks to roughly break-even (₹0.69 lakh before refunds, 95% range ₹0.24 to ₹1.14 lakh).

- **Nights lose ₹21.52 per order; days make ₹97.17.** Stores are too quiet: break-even needs about 47 orders per store per night, and Gurugram and Hyderabad get 23.
- **Free delivery lifted night orders by 14.85% per user, but the effect faded** from 37% in week 1 to about 0% in week 8, at ₹129 of lost margin per extra order.
- **No sign of a daytime habit.** 85.72% of night customers order at night again, but they do not order more by day.

**What could change this:** the cost sheet charges Zippto only 22% of each discount. If Zippto pays all of it, the plan ends at −₹0.81 lakh and Mumbai should be paused too. If every refund is a full loss, it ends at −₹1.73 lakh. Pausing Gurugram and Hyderabad is right in every case tested.

## The dashboard

Ten pages, with filters for city, week, time of day (night or day), hour band and experiment group.

![Executive overview: the recommendation, key numbers, weekly margin and night result by city](docs/images/overview.png)

**Does the free-delivery effect last?** (Experiment page)

![Line chart: the lift in night orders falls from 37% in week 1 to 0% in week 8](docs/images/effect_by_week.png)

**Could the experiment be wrong?** (Experiment page)

![Table of seven possible problems, how likely each is, and what the data shows](docs/images/could_it_be_wrong.png)

**What would change the result?** (Unit economics page)

![Table comparing three options under the agreed formula, full refund loss, full discount cost, and both](docs/images/what_would_change.png)

## Run it

Python 3.13:

```bash
pip install -r requirements.txt
streamlit run app.py
```

Rebuild everything from the raw files and run the tests:

```bash
pip install -r requirements-dev.txt
python -m src.pipeline        # clean, build the SQLite database, answer the 12 questions
python -m src.build_report    # PDF report and answer table
python -m pytest
```

## How it works

```
data/raw/*.csv  →  src/cleaning.py  →  src/unit_economics.py  →  data/processed/
                                                                    │
     sql/business_questions.sql (12 answers)  ←  zippto.db  ←───────┤
     src/experiment.py · decision.py · behaviour.py · forecast.py ←─┤
     app.py + views/ (dashboard)  ←─────────────────────────────────┘
```

| Folder | What is inside |
|---|---|
| `data/raw` | The supplied files, never edited (checksums in `data/raw_checksums.txt`) |
| `data/processed` | Clean tables, answers, data-quality report |
| `sql` | The 12 questions in basic SQLite SQL: no window functions, CTEs or subqueries |
| `src` | Cleaning, margins, experiment, decision rule, forecast, assistant, report |
| `views` | One file for each dashboard page |
| `docs` | [How AI was used, its mistakes, and how results were checked](docs/AI_USAGE.md) |
| `tests` | Checks for the data, the answers, the statistics, the assistant and every page |

## Definitions

- **Night:** 00:00 up to, but not including, 04:00 IST. **Since launch:** on or after 28 September 2026, 00:00 IST.
- **Net revenue** = 22% × (GMV − discount) + delivery fee.
- **Contribution margin** = net revenue − rider − ₹7 packaging − night store cost (₹2,300 per night store per night, charged even on nights with no orders).
- **Refunds** are separate rows linked by order id. As in the brief, they are reported as a rate and not subtracted from margin. The report shows how much they could change the result.
- When the dashboard is filtered by hour band or experiment group, each order carries an equal share of its store's cost for that night.

## Ask the data

The chat works without an API key: a small parser matches the question to a fixed calculation and declines if it meets a word it does not know. If you set `ANTHROPIC_API_KEY` (as an environment variable or a Streamlit secret), questions the parser cannot read go to Claude, which only chooses the calculation. It receives the question text but no order data, and never writes a number. API calls are billed to your key, so set a spending limit before making the app public.

## Sources

The nine files in `data/raw` were supplied by the challenge organisers. Business definitions come from their `questions.md` and `cost_sheet.json`. Libraries: Pandas, NumPy, SciPy, scikit-learn, Plotly, Streamlit, Matplotlib and ReportLab. AI use is described in [docs/AI_USAGE.md](docs/AI_USAGE.md).

## Limits

Eight weeks of night data; estimates for the plan assume that everyone would behave like the group that paid the fee, and that pausing a city saves its full store cost. The forecast assumes that nothing changes.
