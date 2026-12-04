-- Gold Analytics Mart: Top 100 sellers by revenue and fulfillment quality
SELECT
    ds.seller_id,
    ds.seller_state,
    ds.seller_city,
    COUNT(DISTINCT foi.order_id) AS total_orders,
    COUNT(*) AS total_items_sold,
    ROUND(CAST(SUM(foi.total_value) AS NUMERIC), 2) AS total_revenue,
    ROUND(CAST(AVG(fo.avg_review_score) AS NUMERIC), 2) AS avg_review_score,
    ROUND(
        CAST(
            100.0 * SUM(CASE WHEN fo.is_late THEN 1 ELSE 0 END)
            / CASE WHEN COUNT(*) = 0 THEN 1 ELSE COUNT(*) END
            AS NUMERIC
        ),
        2
    ) AS late_delivery_rate_pct
FROM fact_order_items foi
INNER JOIN dim_sellers ds
    ON foi.seller_id = ds.seller_id
LEFT JOIN fact_orders fo
    ON foi.order_id = fo.order_id
GROUP BY ds.seller_id, ds.seller_state, ds.seller_city
ORDER BY total_revenue DESC
LIMIT 100;
