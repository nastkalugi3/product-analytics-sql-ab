-- D8. Average review of late and of on-time orders over the whole analysis window.
-- Same definitions as D1: sales orders, delivered, late = delivery DATE after the
-- estimated DATE, review averaged per order first. Orders without a review count
-- in delivered_orders but not in avg_review.

WITH order_review AS (
    SELECT order_id, AVG(review_score) AS review_score
    FROM order_reviews
    GROUP BY order_id
),
delivered AS (
    SELECT
        CASE WHEN CAST(s.delivered_ts AS DATE) > CAST(s.estimated_ts AS DATE)
             THEN 1 ELSE 0 END AS is_late,
        r.review_score
    FROM sales_orders AS s
    LEFT JOIN order_review AS r ON r.order_id = s.order_id
    WHERE s.order_status = 'delivered' AND s.delivered_ts IS NOT NULL
)
SELECT
    is_late,
    COUNT(*) AS delivered_orders,
    AVG(review_score) AS avg_review
FROM delivered
GROUP BY is_late
ORDER BY is_late;
