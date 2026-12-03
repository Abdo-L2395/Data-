
-- =====================================================
-- 1. MONTHLY SALES PERFORMANCE
-- =====================================================

SELECT
    DATE_TRUNC('month', o.order_purchase_timestamp)::date
        AS sales_month,

    COUNT(DISTINCT o.order_id)
        AS total_orders,

    COUNT(DISTINCT c.customer_unique_id)
        AS unique_customers,

    ROUND(SUM(oi.price), 2)
        AS items_revenue,

    ROUND(SUM(oi.freight_value), 2)
        AS freight_revenue,

    ROUND(SUM(oi.price + oi.freight_value), 2)
        AS total_revenue

FROM public.orders o

INNER JOIN public.customers c
    ON o.customer_id = c.customer_id

INNER JOIN public.order_items oi
    ON o.order_id = oi.order_id

GROUP BY
    DATE_TRUNC('month', o.order_purchase_timestamp)

ORDER BY
    sales_month;


-- =====================================================
-- 2. SALES PERFORMANCE BY PRODUCT CATEGORY
-- =====================================================

SELECT
    COALESCE(
        ct.product_category_name_english,
        p.product_category_name,
        'Unknown'
    ) AS category_name,

    COUNT(DISTINCT oi.order_id)
        AS total_orders,

    COUNT(*)
        AS total_items_sold,

    ROUND(SUM(oi.price), 2)
        AS items_revenue,

    ROUND(SUM(oi.freight_value), 2)
        AS freight_revenue,

    ROUND(SUM(oi.price + oi.freight_value), 2)
        AS total_revenue

FROM public.order_items oi

INNER JOIN public.products p
    ON oi.product_id = p.product_id

LEFT JOIN public.category_translation ct
    ON p.product_category_name = ct.product_category_name

GROUP BY
    COALESCE(
        ct.product_category_name_english,
        p.product_category_name,
        'Unknown'
    )

ORDER BY
    items_revenue DESC;


-- =====================================================
-- 3. SALES PERFORMANCE BY CUSTOMER STATE
-- =====================================================

SELECT
    c.customer_state,

    COUNT(DISTINCT o.order_id)
        AS total_orders,

    COUNT(DISTINCT c.customer_unique_id)
        AS unique_customers,

    ROUND(SUM(oi.price), 2)
        AS items_revenue,

    ROUND(SUM(oi.freight_value), 2)
        AS freight_revenue,

    ROUND(SUM(oi.price + oi.freight_value), 2)
        AS total_revenue

FROM public.orders o

INNER JOIN public.customers c
    ON o.customer_id = c.customer_id

INNER JOIN public.order_items oi
    ON o.order_id = oi.order_id

GROUP BY
    c.customer_state

ORDER BY
    total_revenue DESC;
