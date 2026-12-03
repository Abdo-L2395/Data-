
-- ============================================================
-- PHASE 3: ANALYTICS VIEWS
-- ============================================================

CREATE SCHEMA IF NOT EXISTS analytics;


-- ============================================================
-- 1. MONTHLY SALES VIEW
-- ============================================================

CREATE OR REPLACE VIEW analytics.v_monthly_sales AS
SELECT
    DATE_TRUNC('month', o.order_purchase_timestamp)::date AS sales_month,
    COUNT(DISTINCT o.order_id) AS total_orders,
    COUNT(DISTINCT c.customer_unique_id) AS unique_customers,
    ROUND(SUM(oi.price), 2) AS items_revenue,
    ROUND(SUM(oi.freight_value), 2) AS freight_revenue,
    ROUND(SUM(oi.price + oi.freight_value), 2) AS total_revenue
FROM public.orders o
INNER JOIN public.customers c
    ON o.customer_id = c.customer_id
INNER JOIN public.order_items oi
    ON o.order_id = oi.order_id
GROUP BY DATE_TRUNC('month', o.order_purchase_timestamp);


-- ============================================================
-- 2. DELIVERY PERFORMANCE VIEW
-- ============================================================

CREATE OR REPLACE VIEW analytics.v_delivery_performance AS
WITH valid_deliveries AS (
    SELECT
        order_id,
        order_purchase_timestamp,
        order_delivered_customer_date,
        order_estimated_delivery_date
    FROM public.orders
    WHERE
        order_status = 'delivered'
        AND order_purchase_timestamp IS NOT NULL
        AND order_delivered_customer_date IS NOT NULL
        AND order_delivered_customer_date >= order_purchase_timestamp
)
SELECT
    COUNT(*) AS valid_delivered_orders,

    ROUND(
        AVG(
            EXTRACT(EPOCH FROM (
                order_delivered_customer_date - order_purchase_timestamp
            )) / 86400
        )::numeric,
        2
    ) AS avg_delivery_days,

    COUNT(*) FILTER (
        WHERE order_estimated_delivery_date IS NOT NULL
          AND order_delivered_customer_date::date <= order_estimated_delivery_date
    ) AS on_time_orders,

    COUNT(*) FILTER (
        WHERE order_estimated_delivery_date IS NOT NULL
          AND order_delivered_customer_date::date > order_estimated_delivery_date
    ) AS delayed_orders,

    ROUND(
        AVG(
            order_delivered_customer_date::date - order_estimated_delivery_date
        ) FILTER (
            WHERE order_estimated_delivery_date IS NOT NULL
              AND order_delivered_customer_date::date > order_estimated_delivery_date
        ),
        2
    ) AS avg_delay_days

FROM valid_deliveries;


-- ============================================================
-- 3. CUSTOMER BEHAVIOR VIEW
-- ============================================================

CREATE OR REPLACE VIEW analytics.v_customer_behavior AS
WITH customer_orders AS (
    SELECT
        c.customer_unique_id,
        o.order_id,
        SUM(oi.price + oi.freight_value) AS order_value
    FROM public.orders o
    INNER JOIN public.customers c
        ON o.customer_id = c.customer_id
    INNER JOIN public.order_items oi
        ON o.order_id = oi.order_id
    WHERE o.order_status = 'delivered'
    GROUP BY
        c.customer_unique_id,
        o.order_id
),
customer_summary AS (
    SELECT
        customer_unique_id,
        COUNT(*) AS total_orders,
        SUM(order_value) AS total_spent
    FROM customer_orders
    GROUP BY customer_unique_id
)
SELECT
    CASE
        WHEN total_orders = 1 THEN 'One-time customers'
        ELSE 'Repeat customers'
    END AS customer_type,

    COUNT(*) AS number_of_customers,
    SUM(total_orders) AS total_orders,
    ROUND(SUM(total_spent), 2) AS total_spent,
    ROUND(AVG(total_spent), 2) AS avg_spent_per_customer

FROM customer_summary
GROUP BY
    CASE
        WHEN total_orders = 1 THEN 'One-time customers'
        ELSE 'Repeat customers'
    END;
