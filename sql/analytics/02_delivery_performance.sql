
-- =====================================================
-- 1. OVERALL DELIVERY KPIs
-- =====================================================

WITH valid_deliveries AS (
    SELECT
        order_id,
        order_purchase_timestamp,
        order_approved_at,
        order_delivered_carrier_date,
        order_delivered_customer_date,
        order_estimated_delivery_date

    FROM public.orders

    WHERE
        order_status = 'delivered'

        AND order_purchase_timestamp IS NOT NULL
        AND order_delivered_customer_date IS NOT NULL

        AND order_delivered_customer_date >= order_purchase_timestamp

        AND (
            order_approved_at IS NULL
            OR order_approved_at >= order_purchase_timestamp
        )

        AND (
            order_delivered_carrier_date IS NULL
            OR order_approved_at IS NULL
            OR order_delivered_carrier_date >= order_approved_at
        )

        AND (
            order_delivered_carrier_date IS NULL
            OR order_delivered_customer_date >= order_delivered_carrier_date
        )
)

SELECT
    COUNT(*) AS valid_delivered_orders,

    ROUND(
        AVG(
            EXTRACT(EPOCH FROM (
                order_delivered_customer_date
                - order_purchase_timestamp
            )) / 86400
        )::numeric,
        2
    ) AS avg_delivery_days,

    COUNT(*) FILTER (
        WHERE order_estimated_delivery_date IS NOT NULL
          AND order_delivered_customer_date::date
              <= order_estimated_delivery_date
    ) AS on_time_orders,

    COUNT(*) FILTER (
        WHERE order_estimated_delivery_date IS NOT NULL
          AND order_delivered_customer_date::date
              > order_estimated_delivery_date
    ) AS delayed_orders,

    ROUND(
        AVG(
            order_delivered_customer_date::date
            - order_estimated_delivery_date
        ) FILTER (
            WHERE order_estimated_delivery_date IS NOT NULL
              AND order_delivered_customer_date::date
                  > order_estimated_delivery_date
        ),
        2
    ) AS avg_delay_days

FROM valid_deliveries;


-- =====================================================
-- 2. DELIVERY PERFORMANCE BY CUSTOMER STATE
-- =====================================================

WITH valid_deliveries AS (
    SELECT
        o.order_id,
        c.customer_state,

        EXTRACT(
            EPOCH FROM (
                o.order_delivered_customer_date
                - o.order_purchase_timestamp
            )
        ) / 86400 AS delivery_days,

        (
            o.order_delivered_customer_date::date
            > o.order_estimated_delivery_date
        ) AS is_delayed,

        (
            o.order_delivered_customer_date::date
            - o.order_estimated_delivery_date
        ) AS delay_days

    FROM public.orders o

    INNER JOIN public.customers c
        ON o.customer_id = c.customer_id

    WHERE
        o.order_status = 'delivered'

        AND o.order_purchase_timestamp IS NOT NULL
        AND o.order_delivered_customer_date IS NOT NULL
        AND o.order_estimated_delivery_date IS NOT NULL

        AND o.order_delivered_customer_date
            >= o.order_purchase_timestamp

        AND (
            o.order_approved_at IS NULL
            OR o.order_approved_at >= o.order_purchase_timestamp
        )

        AND (
            o.order_delivered_carrier_date IS NULL
            OR o.order_approved_at IS NULL
            OR o.order_delivered_carrier_date >= o.order_approved_at
        )

        AND (
            o.order_delivered_carrier_date IS NULL
            OR o.order_delivered_customer_date
                >= o.order_delivered_carrier_date
        )
)

SELECT
    customer_state,

    COUNT(*) AS delivered_orders,

    ROUND(AVG(delivery_days)::numeric, 2)
        AS avg_delivery_days,

    COUNT(*) FILTER (
        WHERE is_delayed
    ) AS delayed_orders,

    ROUND(
        100.0 * COUNT(*) FILTER (WHERE is_delayed) / COUNT(*),
        2
    ) AS delayed_percentage,

    ROUND(
        AVG(delay_days) FILTER (WHERE is_delayed)::numeric,
        2
    ) AS avg_delay_days

FROM valid_deliveries

GROUP BY customer_state

ORDER BY delayed_percentage DESC;


-- =====================================================
-- 3. DELIVERY STAGES DURATION
-- =====================================================

SELECT
    COUNT(*) AS total_delivered_orders,

    -- Purchase to Approval
    COUNT(*) FILTER (
        WHERE order_approved_at >= order_purchase_timestamp
    ) AS valid_approval_records,

    ROUND(
        AVG(
            EXTRACT(EPOCH FROM (
                order_approved_at - order_purchase_timestamp
            )) / 86400
        ) FILTER (
            WHERE order_approved_at >= order_purchase_timestamp
        )::numeric,
        2
    ) AS avg_purchase_to_approval_days,

    -- Approval to Carrier
    COUNT(*) FILTER (
        WHERE order_approved_at IS NOT NULL
          AND order_delivered_carrier_date IS NOT NULL
          AND order_delivered_carrier_date >= order_approved_at
    ) AS valid_carrier_records,

    ROUND(
        AVG(
            EXTRACT(EPOCH FROM (
                order_delivered_carrier_date - order_approved_at
            )) / 86400
        ) FILTER (
            WHERE order_approved_at IS NOT NULL
              AND order_delivered_carrier_date >= order_approved_at
        )::numeric,
        2
    ) AS avg_approval_to_carrier_days,

    -- Carrier to Customer
    COUNT(*) FILTER (
        WHERE order_delivered_carrier_date IS NOT NULL
          AND order_delivered_customer_date IS NOT NULL
          AND order_delivered_customer_date >= order_delivered_carrier_date
    ) AS valid_delivery_records,

    ROUND(
        AVG(
            EXTRACT(EPOCH FROM (
                order_delivered_customer_date
                - order_delivered_carrier_date
            )) / 86400
        ) FILTER (
            WHERE order_delivered_carrier_date IS NOT NULL
              AND order_delivered_customer_date >= order_delivered_carrier_date
        )::numeric,
        2
    ) AS avg_carrier_to_customer_days

FROM public.orders

WHERE order_status = 'delivered';


-- =====================================================
-- 4. ACTUAL SHIPPING TIME VS ESTIMATED REMAINING TIME
-- =====================================================

WITH delivery_data AS (
    SELECT
        order_id,

        EXTRACT(
            EPOCH FROM (
                order_delivered_customer_date
                - order_delivered_carrier_date
            )
        ) / 86400.0 AS actual_shipping_days,

        EXTRACT(
            EPOCH FROM (
                order_estimated_delivery_date::timestamp
                - order_delivered_carrier_date
            )
        ) / 86400.0 AS estimated_remaining_days,

        (
            order_delivered_customer_date::date
            > order_estimated_delivery_date
        ) AS is_delayed

    FROM public.orders

    WHERE
        order_status = 'delivered'
        AND order_delivered_carrier_date IS NOT NULL
        AND order_delivered_customer_date IS NOT NULL
        AND order_estimated_delivery_date IS NOT NULL

        AND order_delivered_customer_date
            >= order_delivered_carrier_date

        AND order_delivered_customer_date
            >= order_purchase_timestamp
)

SELECT
    COUNT(*) AS total_orders,

    ROUND(AVG(actual_shipping_days)::numeric, 2)
        AS avg_actual_shipping_days,

    ROUND(AVG(estimated_remaining_days)::numeric, 2)
        AS avg_estimated_remaining_days,

    COUNT(*) FILTER (
        WHERE is_delayed
    ) AS delayed_orders,

    COUNT(*) FILTER (
        WHERE NOT is_delayed
    ) AS on_time_orders

FROM delivery_data;


-- =====================================================
-- 5. DELAY RATE BY ORDER SIZE
-- =====================================================

WITH order_items_count AS (
    SELECT
        order_id,
        COUNT(*) AS items_count

    FROM public.order_items

    GROUP BY order_id
),

delivery_data AS (
    SELECT
        o.order_id,
        i.items_count,

        (
            o.order_delivered_customer_date::date
            > o.order_estimated_delivery_date
        ) AS is_delayed

    FROM public.orders o

    INNER JOIN order_items_count i
        ON o.order_id = i.order_id

    WHERE
        o.order_status = 'delivered'

        AND o.order_delivered_customer_date IS NOT NULL
        AND o.order_estimated_delivery_date IS NOT NULL

        AND o.order_delivered_customer_date
            >= o.order_purchase_timestamp

        AND o.order_delivered_customer_date::date
            >= o.order_purchase_timestamp::date

        AND (
            o.order_approved_at IS NULL
            OR o.order_approved_at >= o.order_purchase_timestamp
        )

        AND (
            o.order_delivered_carrier_date IS NULL
            OR o.order_approved_at IS NULL
            OR o.order_delivered_carrier_date >= o.order_approved_at
        )

        AND (
            o.order_delivered_carrier_date IS NULL
            OR o.order_delivered_customer_date
                >= o.order_delivered_carrier_date
        )
)

SELECT
    CASE
        WHEN items_count = 1 THEN '1 item'
        WHEN items_count BETWEEN 2 AND 3 THEN '2-3 items'
        ELSE '4+ items'
    END AS order_size,

    COUNT(*) AS total_orders,

    COUNT(*) FILTER (
        WHERE is_delayed
    ) AS delayed_orders,

    ROUND(
        100.0 * COUNT(*) FILTER (WHERE is_delayed)
        / COUNT(*),
        2
    ) AS delayed_percentage

FROM delivery_data

GROUP BY
    CASE
        WHEN items_count = 1 THEN '1 item'
        WHEN items_count BETWEEN 2 AND 3 THEN '2-3 items'
        ELSE '4+ items'
    END

ORDER BY MIN(items_count);

