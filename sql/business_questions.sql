-- Zippto Night Owl: the 12 business questions in basic SQLite SQL.
-- Tables (built by src/pipeline.py):
--   raw_orders        every supplied row, values untouched (id, time, source, city, status, test flag)
--   orders            one row per clean delivered order, times in IST
--   store_nights      one row per night store per night since launch, including nights with no orders
--   customer_summary  one row per assigned user, including users with no orders

-- Q1. Delivered orders after cleaning
SELECT COUNT(*) AS delivered_orders
FROM orders;

-- Q2. Net GMV by city since launch
SELECT city,
       ROUND(SUM(gmv), 2)                      AS gmv,
       ROUND(SUM(refund_amount), 2)            AS refunds,
       ROUND(SUM(gmv) - SUM(refund_amount), 2) AS net_gmv
FROM orders
WHERE since_launch = 1
GROUP BY city
ORDER BY net_gmv DESC;

-- Q3. Night share of orders since launch
SELECT SUM(CASE WHEN period = 'night' THEN 1 ELSE 0 END) AS night_orders,
       COUNT(*)                                          AS all_orders,
       ROUND(100.0 * SUM(CASE WHEN period = 'night' THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_share_pct
FROM orders
WHERE since_launch = 1;

-- Q4. Average order value, night and day
SELECT period,
       ROUND(AVG(gmv), 2) AS average_order_value
FROM orders
WHERE since_launch = 1
GROUP BY period
ORDER BY period DESC;

-- Q5. On-time delivery, night and day
SELECT period,
       ROUND(100.0 * SUM(on_time) / COUNT(*), 2) AS on_time_pct
FROM orders
WHERE since_launch = 1
GROUP BY period
ORDER BY period DESC;

-- Q6. Contribution margin per order. Night uses store_nights so that empty nights still cost Rs 2,300.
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

-- Q7. Contribution margin per night order by city, worst first
SELECT city,
       SUM(night_orders) AS night_orders,
       ROUND((SUM(margin_before_store) - SUM(store_cost)) / SUM(night_orders), 2) AS margin_per_order
FROM store_nights
GROUP BY city
ORDER BY margin_per_order;

-- Q8. Night repeat rate
SELECT SUM(CASE WHEN night_orders >= 1 THEN 1 ELSE 0 END) AS night_customers,
       SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
       ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END)
                   / SUM(CASE WHEN night_orders >= 1 THEN 1 ELSE 0 END), 2) AS repeat_rate_pct
FROM customer_summary;

-- Q9. Refund rate, night and day
SELECT period,
       ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_pct
FROM orders
WHERE since_launch = 1
GROUP BY period
ORDER BY period DESC;

-- Q10. Duplicate order rows removed
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows
FROM raw_orders;

-- Q11. Raw rows stamped in UTC
SELECT COUNT(*) AS utc_rows
FROM raw_orders
WHERE created_at LIKE '%Z';

-- Q12. Night orders per assigned user (the lift is calculated from these two rows)
SELECT experiment_group,
       COUNT(*)          AS assigned_users,
       SUM(night_orders) AS night_orders,
       ROUND(1.0 * SUM(night_orders) / COUNT(*), 4) AS orders_per_user
FROM customer_summary
GROUP BY experiment_group
ORDER BY experiment_group DESC;
