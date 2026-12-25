# The 12 business questions

Built by `python -m src.build_report`. The SQL runs on `data/processed/zippto.db`.

| # | Question | Answer | What it means |
|---|---|---|---|
| 1 | Delivered orders after cleaning | 3,16,981 | The base for every other answer. |
| 2 | Net GMV by city since launch | 1. Bengaluru ₹3.21 crore; 2. Mumbai ₹2.92 crore; 3. Gurugram ₹1.70 crore; 4. Hyderabad ₹1.68 crore | Bengaluru and Mumbai are the two large markets. Gurugram and Hyderabad are close to each other. |
| 3 | Night share of orders | 16.89% | About one order in six arrives in a four-hour window. |
| 4 | Average order value, night and day | Night ₹475.08, day ₹575.30 | A night basket is ₹100 smaller, so it earns less to cover its costs. |
| 5 | On-time delivery, night and day | Night 80.31%, day 66.58% | Night delivery is more punctual. Service quality is not the problem. |
| 6 | Contribution margin per order | Night -₹21.52, day ₹97.17 | Each night order loses money after store cost; each day order makes money. |
| 7 | City with the worst night margin | Hyderabad at -₹52.14 per night order | Gurugram is almost as weak at -₹50.65. Bengaluru is near break-even at -₹1.77. |
| 8 | Night repeat rate | 85.72% | Night buyers come back, but this alone does not show that nights caused the habit. |
| 9 | Refund rate, night and day | Night 2.72%, day 1.81% | A larger share of night sales is refunded. This is not in the margin above. |
| 10 | Duplicate order rows removed | 3,702 | Left in, these would double-count orders and sales. |
| 11 | Raw rows stamped in UTC | 1,02,224 | Read as IST, these orders would land 5.5 hours too early. |
| 12 | Free delivery: night orders per assigned user | Free delivery 0.7467, control 0.6501, lift +14.85% | Free delivery raised night orders on average. The weekly view shows that the effect fades. |

## Q1. Delivered orders after cleaning

Formula: Rows left after removing duplicates, test, refund and cancelled rows

```sql
SELECT COUNT(*) AS delivered_orders
FROM orders;
```

## Q2. Net GMV by city since launch

Formula: Sum of GMV - sum of refunds

```sql
SELECT city,
       ROUND(SUM(gmv), 2)                      AS gmv,
       ROUND(SUM(refund_amount), 2)            AS refunds,
       ROUND(SUM(gmv) - SUM(refund_amount), 2) AS net_gmv
FROM orders
WHERE since_launch = 1
GROUP BY city
ORDER BY net_gmv DESC;
```

## Q3. Night share of orders

Formula: Night orders ÷ all orders × 100

```sql
SELECT SUM(CASE WHEN period = 'night' THEN 1 ELSE 0 END) AS night_orders,
       COUNT(*)                                          AS all_orders,
       ROUND(100.0 * SUM(CASE WHEN period = 'night' THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_share_pct
FROM orders
WHERE since_launch = 1;
```

## Q4. Average order value, night and day

Formula: Sum of GMV ÷ number of orders

```sql
SELECT period,
       ROUND(AVG(gmv), 2) AS average_order_value
FROM orders
WHERE since_launch = 1
GROUP BY period
ORDER BY period DESC;
```

## Q5. On-time delivery, night and day

Formula: Orders with delivered minutes ≤ promised minutes ÷ all orders × 100

```sql
SELECT period,
       ROUND(100.0 * SUM(on_time) / COUNT(*), 2) AS on_time_pct
FROM orders
WHERE since_launch = 1
GROUP BY period
ORDER BY period DESC;
```

## Q6. Contribution margin per order

Formula: (22% × (GMV - discount) + delivery fee - rider - packaging - night store cost) ÷ orders

```sql
SELECT 'night' AS period,
       SUM(night_orders) AS orders,
       ROUND((SUM(margin_before_store) - SUM(store_cost)) / SUM(night_orders), 2) AS margin_per_order
FROM store_nights
UNION ALL
SELECT 'day' AS period,
       COUNT(*) AS orders,
       ROUND(SUM(margin_before_store) / COUNT(*), 2) AS margin_per_order
FROM orders
WHERE since_launch = 1 AND period = 'day';
```

## Q7. City with the worst night margin

Formula: Same formula as question 6, night orders only, for each city

```sql
SELECT city,
       SUM(night_orders) AS night_orders,
       ROUND((SUM(margin_before_store) - SUM(store_cost)) / SUM(night_orders), 2) AS margin_per_order
FROM store_nights
GROUP BY city
ORDER BY margin_per_order;
```

## Q8. Night repeat rate

Formula: Customers with 2 or more night orders ÷ customers with at least 1 × 100

```sql
SELECT SUM(CASE WHEN night_orders >= 1 THEN 1 ELSE 0 END) AS night_customers,
       SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
       ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END)
                   / SUM(CASE WHEN night_orders >= 1 THEN 1 ELSE 0 END), 2) AS repeat_rate_pct
FROM customer_summary;
```

## Q9. Refund rate, night and day

Formula: Refunded GMV ÷ GMV × 100

```sql
SELECT period,
       ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_pct
FROM orders
WHERE since_launch = 1
GROUP BY period
ORDER BY period DESC;
```

## Q10. Duplicate order rows removed

Formula: All raw rows - distinct order ids

```sql
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows
FROM raw_orders;
```

## Q11. Raw rows stamped in UTC

Formula: Raw rows whose timestamp ends in Z

```sql
SELECT COUNT(*) AS utc_rows
FROM raw_orders
WHERE created_at LIKE '%Z';
```

## Q12. Free delivery: night orders per assigned user

Formula: Night orders ÷ assigned users (zero-order users included); lift = free ÷ control - 1

```sql
SELECT experiment_group,
       COUNT(*)          AS assigned_users,
       SUM(night_orders) AS night_orders,
       ROUND(1.0 * SUM(night_orders) / COUNT(*), 4) AS orders_per_user
FROM customer_summary
GROUP BY experiment_group
ORDER BY experiment_group DESC;
```
