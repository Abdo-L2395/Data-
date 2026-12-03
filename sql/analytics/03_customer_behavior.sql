


-- ============================================================
-- 1. TOP 10 CUSTOMERS BY DELIVERED SPENDING
-- ============================================================
-- Purpose:
-- Identify the 10 customers who spent the most money
-- on successfully delivered orders.
--
-- Spending = Product Price + Freight Value
-- Customer identity = customer_unique_id
-- ============================================================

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
)
SELECT
    customer_unique_id,
    COUNT(*) AS total_orders,
    ROUND(SUM(order_value), 2) AS total_spent,
    ROUND(AVG(order_value), 2) AS average_order_value
FROM customer_orders
GROUP BY customer_unique_id
ORDER BY total_spent DESC
LIMIT 10;


-- ============================================================
-- 2. REPEAT CUSTOMER KPIs
-- ============================================================
-- Purpose:
-- Measure how many customers purchased once
-- and how many customers made repeat purchases.
--
-- A repeat customer = more than one delivered order.
-- ============================================================

WITH customer_orders AS (
    SELECT
        c.customer_unique_id,
        COUNT(DISTINCT o.order_id) AS total_orders
    FROM public.orders o
    INNER JOIN public.customers c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
)
SELECT
    COUNT(*) AS total_customers,

    COUNT(*) FILTER (
        WHERE total_orders = 1
    ) AS one_time_customers,

    COUNT(*) FILTER (
        WHERE total_orders > 1
    ) AS repeat_customers,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE total_orders > 1
        ) / COUNT(*),
        2
    ) AS repeat_customer_percentage,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE total_orders = 1
        ) / COUNT(*),
        2
    ) AS one_time_customer_percentage

FROM customer_orders;


-- ============================================================
-- 3. CUSTOMER ORDER FREQUENCY DISTRIBUTION
-- ============================================================
-- Purpose:
-- Understand how frequently customers place orders.
--
-- Example:
-- How many customers placed 1, 2, 3, or more orders?
-- ============================================================

WITH customer_orders AS (
    SELECT
        c.customer_unique_id,
        COUNT(DISTINCT o.order_id) AS total_orders
    FROM public.orders o
    INNER JOIN public.customers c
        ON o.customer_id = c.customer_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
)
SELECT
    total_orders,
    COUNT(*) AS number_of_customers,

    ROUND(
        100.0 * COUNT(*) / SUM(COUNT(*)) OVER (),
        2
    ) AS customer_percentage

FROM customer_orders
GROUP BY total_orders
ORDER BY total_orders;


-- ============================================================
-- 4. SPENDING COMPARISON: ONE-TIME VS REPEAT CUSTOMERS
-- ============================================================
-- Purpose:
-- Compare total spending and average spending
-- between one-time and repeat customers.
--
-- All spending is based on delivered orders.
-- Spending = Product Price + Freight Value
-- ============================================================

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
        WHEN total_orders = 1
            THEN 'One-time customers'
        ELSE 'Repeat customers'
    END AS customer_type,

    COUNT(*) AS number_of_customers,

    SUM(total_orders) AS total_orders,

    ROUND(SUM(total_spent), 2) AS total_spent,

    ROUND(AVG(total_spent), 2) AS avg_spent_per_customer

FROM customer_summary
GROUP BY
    CASE
        WHEN total_orders = 1
            THEN 'One-time customers'
        ELSE 'Repeat customers'
    END
ORDER BY total_spent DESC;


-- ============================================================
-- END OF CUSTOMER BEHAVIOR ANALYSIS
-- ============================================================
