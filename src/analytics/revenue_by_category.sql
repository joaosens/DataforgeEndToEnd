-- Gold Analytics Mart: Revenue and review performance by product category (English)
SELECT
    dp.product_category_name_english AS category,
    COUNT(DISTINCT foi.order_id) AS total_orders,
    COUNT(*) AS total_items_sold,
    ROUND(CAST(SUM(foi.price) AS NUMERIC), 2) AS gross_merchandise_value,
    ROUND(CAST(SUM(foi.freight_value) AS NUMERIC), 2) AS total_freight,
    ROUND(CAST(SUM(foi.total_value) AS NUMERIC), 2) AS total_revenue,
    ROUND(CAST(AVG(foi.price) AS NUMERIC), 2) AS avg_item_price,
    ROUND(CAST(AVG(fo.avg_review_score) AS NUMERIC), 2) AS avg_review_score
FROM fact_order_items foi
INNER JOIN dim_products dp
    ON foi.product_id = dp.product_id
LEFT JOIN fact_orders fo
    ON foi.order_id = fo.order_id
GROUP BY dp.product_category_name_english
ORDER BY total_revenue DESC;
