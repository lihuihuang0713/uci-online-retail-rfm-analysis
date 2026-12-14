-- SQLite 3.25+。先把商品和评价各自收敛到一单一行，再与订单关联。
WITH item_rollup AS (
    SELECT
        i.order_id,
        COUNT(DISTINCT i.seller_id) AS seller_count,
        MIN(i.seller_id) AS seller,
        CASE WHEN COUNT(DISTINCT i.product_id) = 1
             THEN MIN(i.product_id) END AS single_product,
        CASE WHEN COUNT(DISTINCT COALESCE(p.product_category_name, 'unknown')) > 1
             THEN 'multi_category'
             ELSE MIN(COALESCE(p.product_category_name, 'unknown'))
        END AS category,
        MIN(DATE(i.shipping_limit_date)) AS first_ship_by
    FROM order_items AS i
    LEFT JOIN products AS p ON i.product_id = p.product_id
    GROUP BY i.order_id
),
ranked_reviews AS (
    SELECT
        order_id,
        review_score,
        review_answer_timestamp,
        FIRST_VALUE(review_score) OVER (
            PARTITION BY order_id ORDER BY review_answer_timestamp, review_id
        ) AS first_score,
        ROW_NUMBER() OVER (
            PARTITION BY order_id ORDER BY review_answer_timestamp DESC, review_id DESC
        ) AS latest
    FROM order_reviews
    WHERE review_score BETWEEN 1 AND 5
      AND DATETIME(review_answer_timestamp) IS NOT NULL
)
SELECT
    o.order_id,
    -- 预计送达日回退六天，再向前找到周一。周一至周日都归入该周的周一。
    DATE(o.order_estimated_delivery_date, '-6 days', 'weekday 1') AS week_start,
    i.seller_count,
    CASE WHEN i.seller_count = 1 THEN i.seller END AS seller,
    i.category,
    i.single_product,
    c.customer_state AS destination,
    DATE(o.order_delivered_customer_date) > DATE(o.order_estimated_delivery_date) AS late,
    DATE(o.order_delivered_carrier_date) > i.first_ship_by AS handoff_late,
    JULIANDAY(DATE(o.order_delivered_customer_date))
        - JULIANDAY(DATE(o.order_delivered_carrier_date)) AS transit_days,
    r.review_score AS score,
    r.first_score,
    r.review_answer_timestamp < o.order_delivered_customer_date AS before_delivery,
    DATE(r.review_answer_timestamp) > DATE(o.order_estimated_delivery_date) AS after_due
FROM orders AS o
JOIN item_rollup AS i ON i.order_id = o.order_id
LEFT JOIN customers AS c ON c.customer_id = o.customer_id
LEFT JOIN ranked_reviews AS r ON r.order_id = o.order_id AND r.latest = 1
WHERE o.order_status = 'delivered'
  AND DATE(o.order_delivered_customer_date) IS NOT NULL
  AND DATE(o.order_estimated_delivery_date) IS NOT NULL;
