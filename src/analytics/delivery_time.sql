-- Gold Analytics Mart: Delivery performance by customer state
SELECT
    dc.customer_state,
    COUNT(DISTINCT fo.order_id) AS delivered_orders,
    ROUND(CAST(AVG(fo.delivery_days) AS NUMERIC), 2) AS avg_delivery_days,
    ROUND(CAST(AVG(fo.delay_days) AS NUMERIC), 2) AS avg_delay_days,
    SUM(CASE WHEN fo.delay_days > 0 THEN 1 ELSE 0 END) AS late_orders,
    ROUND(
        CAST(100.0 * SUM(CASE WHEN fo.delay_days <= 0 THEN 1 ELSE 0 END) / COUNT(*) AS NUMERIC),
        2
    ) AS on_time_rate_pct
FROM fact_orders fo
INNER JOIN dim_customers dc
    ON fo.customer_id = dc.customer_id
WHERE fo.order_status = 'delivered'
  AND fo.delivery_days IS NOT NULL
GROUP BY dc.customer_state
ORDER BY delivered_orders DESC;
