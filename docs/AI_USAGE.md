### Who did what

**My part:** I set the requirements and rules: basic SQL only, simple commented code, raw data left unchanged, and no hardcoded or invented numbers. I rejected the first dashboard design as too basic, had the first version scrapped and rebuilt from a more detailed brief, and asked for repeated checks of the code and logic. I approved the final round of improvements and am responsible for the result.

**Claude's part:** Claude (Anthropic) wrote most of the code, SQL, dashboard, tests and first drafts of the report text. It also suggested the statistical tests and ran the checks listed below.

### Mistakes AI made in this project, and how they were found

**1. Refunds matched zero orders.** The first exploration code joined refund rows to orders on `order_id`. It ran without an error but matched 0 of 10,005 refunds, which would have made every refund rate 0%. Counting the matches exposed it. Refund ids carry an extra `-R` (for example `O0306630-R`), so the suffix is now removed before the join. A check in `src/cleaning.py` stops the build unless every refund belongs to one delivered order.

**2. The chat gave a confident wrong answer.** An early version ignored words it did not know. "Orders in Pune" returned the total for all four cities, although Zippto has no data for Pune. Deliberately asking unanswerable questions exposed it. The assistant now names the unknown word and declines.

A later review of the rewritten version found more of the same kind, even though all tests passed: "worst refund rate" returned the lowest rate, "forecast for Mumbai" gave the total for all cities, and "orders per customer" returned total orders. These are fixed, and each one is now a test.

**3. The recommendation rule was too literal.** The first rule paused any city with an estimate below zero. That paused Mumbai because of an estimated loss of about ₹0.06 lakh, when the uncertainty was about ±₹0.31 lakh. The rule now pauses a city only if its whole 95% range is below zero, and the memo states that Mumbai is close to break-even.

**4. The first memo missed a cost question.** It followed the brief's formula, 22% × (GMV − discount), without saying what that implies: Zippto carries only 22% of each discount. A later review asked who pays the rest. If Zippto does, the plan falls from ₹0.69 lakh to −₹0.81 lakh and Mumbai should be paused too. The formula is unchanged, because the brief sets it, but the memo now states the risk.

### How results were checked

- All 12 answers are calculated in SQL and again in Pandas with separately written code. The automated tests fail if any answer differs.
- The numbers were also recalculated in plain Python directly from the raw CSV.
- The build stops if any of 13 data checks fails, such as an unknown city name, a refund without an order, or a night order before launch.
- The dashboard is tested page by page, including with filters that leave no data.
- The chat calculates every number with fixed functions. If an API key is added, the language model only chooses which calculation to run.
