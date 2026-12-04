-- Gold Analytics Mart: Top 100 customers by lifetime value
SELECT
    dc.customer_unique_id,
    MAX(dc.customer_state) AS customer_state,
    MAX(dc.customer_city) AS customer_city,
    COUNT(DISTINCT fo.order_id) AS total_orders,
    SUM(fo.item_count) AS total_items,
    ROUND(CAST(SUM(fo.order_total_value) AS NUMERIC), 2) AS lifetime_value,
    ROUND(CAST(AVG(fo.order_total_value) AS NUMERIC), 2) AS avg_order_value,
    MIN(fo.order_purchase_timestamp) AS first_purchase_at,
    MAX(fo.order_purchase_timestamp) AS last_purchase_at
FROM fact_orders fo
INNER JOIN dim_customers dc
    ON fo.customer_id = dc.customer_id
WHERE fo.order_status <> 'canceled'
GROUP BY dc.customer_unique_id
ORDER BY lifetime_value DESC
LIMIT 100;
