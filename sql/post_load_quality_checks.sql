
-- ==========================================
-- POST-LOAD DATA QUALITY CHECKS
-- E-Commerce Order & Delivery Analytics
-- ==========================================


-- ==========================================
-- 1. PRIMARY KEY VALIDATION
-- ==========================================

DO $$
BEGIN

    -- Customers
    IF EXISTS (
        SELECT customer_id
        FROM public.customers
        GROUP BY customer_id
        HAVING COUNT(*) > 1
    ) OR EXISTS (
        SELECT 1
        FROM public.customers
        WHERE customer_id IS NULL
    ) THEN
        RAISE EXCEPTION 'DATA QUALITY FAILED: customers PK violation';
    END IF;

    -- Orders
    IF EXISTS (
        SELECT order_id
        FROM public.orders
        GROUP BY order_id
        HAVING COUNT(*) > 1
    ) OR EXISTS (
        SELECT 1
        FROM public.orders
        WHERE order_id IS NULL
    ) THEN
        RAISE EXCEPTION 'DATA QUALITY FAILED: orders PK violation';
    END IF;

    -- Products
    IF EXISTS (
        SELECT product_id
        FROM public.products
        GROUP BY product_id
        HAVING COUNT(*) > 1
    ) OR EXISTS (
        SELECT 1
        FROM public.products
        WHERE product_id IS NULL
    ) THEN
        RAISE EXCEPTION 'DATA QUALITY FAILED: products PK violation';
    END IF;

    -- Order Items (Composite Primary Key)
    IF EXISTS (
        SELECT order_id, order_item_id
        FROM public.order_items
        GROUP BY order_id, order_item_id
        HAVING COUNT(*) > 1
    ) OR EXISTS (
        SELECT 1
        FROM public.order_items
        WHERE order_id IS NULL
           OR order_item_id IS NULL
    ) THEN
        RAISE EXCEPTION 'DATA QUALITY FAILED: order_items PK violation';
    END IF;

    -- Category Translation
    IF EXISTS (
        SELECT product_category_name
        FROM public.category_translation
        GROUP BY product_category_name
        HAVING COUNT(*) > 1
    ) OR EXISTS (
        SELECT 1
        FROM public.category_translation
        WHERE product_category_name IS NULL
    ) THEN
        RAISE EXCEPTION 'DATA QUALITY FAILED: category_translation PK violation';
    END IF;

    RAISE NOTICE 'PASS: All Primary Keys are valid';

END $$;


-- ==========================================
-- 2. FOREIGN KEY VALIDATION
-- ==========================================

DO $$
BEGIN

    -- Orders -> Customers
    IF EXISTS (
        SELECT 1
        FROM public.orders o
        LEFT JOIN public.customers c
            ON o.customer_id = c.customer_id
        WHERE c.customer_id IS NULL
    ) THEN
        RAISE EXCEPTION 'DATA QUALITY FAILED: orders has orphan customer_id';
    END IF;

    -- Order Items -> Orders
    IF EXISTS (
        SELECT 1
        FROM public.order_items oi
        LEFT JOIN public.orders o
            ON oi.order_id = o.order_id
        WHERE o.order_id IS NULL
    ) THEN
        RAISE EXCEPTION 'DATA QUALITY FAILED: order_items has orphan order_id';
    END IF;

    -- Order Items -> Products
    IF EXISTS (
        SELECT 1
        FROM public.order_items oi
        LEFT JOIN public.products p
            ON oi.product_id = p.product_id
        WHERE p.product_id IS NULL
    ) THEN
        RAISE EXCEPTION 'DATA QUALITY FAILED: order_items has orphan product_id';
    END IF;

    RAISE NOTICE 'PASS: All Foreign Keys are valid';

END $$;


-- ==========================================
-- 3. NUMERICAL RANGE VALIDATION
-- ==========================================

DO $$
BEGIN

    -- Price must be greater than zero
    IF EXISTS (
        SELECT 1
        FROM public.order_items
        WHERE price <= 0 OR price IS NULL
    ) THEN
        RAISE EXCEPTION 'DATA QUALITY FAILED: Invalid order item price';
    END IF;

    -- Freight must be zero or positive
    IF EXISTS (
        SELECT 1
        FROM public.order_items
        WHERE freight_value < 0 OR freight_value IS NULL
    ) THEN
        RAISE EXCEPTION 'DATA QUALITY FAILED: Invalid freight value';
    END IF;

    -- Product weight cannot be negative or zero
    IF EXISTS (
        SELECT 1
        FROM public.products
        WHERE product_weight_g <= 0
    ) THEN
        RAISE EXCEPTION 'DATA QUALITY FAILED: Invalid product weight';
    END IF;

    -- Product dimensions cannot be negative
    IF EXISTS (
        SELECT 1
        FROM public.products
        WHERE product_length_cm < 0
           OR product_height_cm < 0
           OR product_width_cm < 0
    ) THEN
        RAISE EXCEPTION 'DATA QUALITY FAILED: Negative product dimensions';
    END IF;

    RAISE NOTICE 'PASS: Numerical range validation';

END $$;


-- ==========================================
-- 4. FILTERED CLEAN DATA ROW COUNT VALIDATION
-- ==========================================

DO $$
DECLARE
    actual_count BIGINT;
    expected_count BIGINT;
BEGIN

    -- Customers
    expected_count := 99441;
    SELECT COUNT(*) INTO actual_count
    FROM public.customers;

    IF actual_count <> expected_count THEN
        RAISE EXCEPTION
            'DATA QUALITY FAILED: customers count mismatch. Expected: %, Actual: %',
            expected_count, actual_count;
    END IF;

    -- Orders
    -- 1,382 invalid chronology rows intentionally removed
    expected_count := 98059;
    SELECT COUNT(*) INTO actual_count
    FROM public.orders;

    IF actual_count <> expected_count THEN
        RAISE EXCEPTION
            'DATA QUALITY FAILED: orders count mismatch. Expected: %, Actual: %',
            expected_count, actual_count;
    END IF;

    -- Order Items
    -- 3,202 related/invalid rows intentionally removed
    expected_count := 109448;
    SELECT COUNT(*) INTO actual_count
    FROM public.order_items;

    IF actual_count <> expected_count THEN
        RAISE EXCEPTION
            'DATA QUALITY FAILED: order_items count mismatch. Expected: %, Actual: %',
            expected_count, actual_count;
    END IF;

    -- Products
    -- 615 invalid products intentionally removed
    expected_count := 32336;
    SELECT COUNT(*) INTO actual_count
    FROM public.products;

    IF actual_count <> expected_count THEN
        RAISE EXCEPTION
            'DATA QUALITY FAILED: products count mismatch. Expected: %, Actual: %',
            expected_count, actual_count;
    END IF;

    -- Category Translation
    expected_count := 71;
    SELECT COUNT(*) INTO actual_count
    FROM public.category_translation;

    IF actual_count <> expected_count THEN
        RAISE EXCEPTION
            'DATA QUALITY FAILED: category_translation count mismatch. Expected: %, Actual: %',
            expected_count, actual_count;
    END IF;

    RAISE NOTICE 'PASS: All public tables match filtered clean data counts';

END $$;


-- ==========================================
-- 5. NULL THRESHOLD VALIDATION
-- ==========================================

DO $$
DECLARE
    total_rows BIGINT;
    null_rows BIGINT;
    null_percentage NUMERIC;
BEGIN

    -- Orders: Approved timestamp (maximum 1%)
    SELECT COUNT(*) INTO total_rows
    FROM public.orders;

    SELECT COUNT(*) INTO null_rows
    FROM public.orders
    WHERE order_approved_at IS NULL;

    null_percentage := null_rows * 100.0 / total_rows;

    IF null_percentage > 1 THEN
        RAISE EXCEPTION
            'DATA QUALITY FAILED: order_approved_at NULL percentage is %',
            null_percentage;
    END IF;

    -- Orders: Carrier timestamp (maximum 5%)
    SELECT COUNT(*) INTO null_rows
    FROM public.orders
    WHERE order_delivered_carrier_date IS NULL;

    null_percentage := null_rows * 100.0 / total_rows;

    IF null_percentage > 5 THEN
        RAISE EXCEPTION
            'DATA QUALITY FAILED: carrier timestamp NULL percentage is %',
            null_percentage;
    END IF;

    -- Orders: Customer delivery timestamp (maximum 5%)
    SELECT COUNT(*) INTO null_rows
    FROM public.orders
    WHERE order_delivered_customer_date IS NULL;

    null_percentage := null_rows * 100.0 / total_rows;

    IF null_percentage > 5 THEN
        RAISE EXCEPTION
            'DATA QUALITY FAILED: customer delivery timestamp NULL percentage is %',
            null_percentage;
    END IF;

    -- Products: Category (maximum 5%)
    SELECT COUNT(*) INTO total_rows
    FROM public.products;

    SELECT COUNT(*) INTO null_rows
    FROM public.products
    WHERE product_category_name IS NULL;

    null_percentage := null_rows * 100.0 / total_rows;

    IF null_percentage > 5 THEN
        RAISE EXCEPTION
            'DATA QUALITY FAILED: product category NULL percentage is %',
            null_percentage;
    END IF;

    -- Products: Weight (maximum 1%)
    SELECT COUNT(*) INTO null_rows
    FROM public.products
    WHERE product_weight_g IS NULL;

    null_percentage := null_rows * 100.0 / total_rows;

    IF null_percentage > 1 THEN
        RAISE EXCEPTION
            'DATA QUALITY FAILED: product weight NULL percentage is %',
            null_percentage;
    END IF;

    RAISE NOTICE 'PASS: NULL threshold validation';

END $$;


-- ==========================================
-- 6. TIMESTAMP CHRONOLOGY VALIDATION
-- ==========================================

DO $$
DECLARE
    invalid_approval BIGINT;
    invalid_carrier BIGINT;
    invalid_delivery BIGINT;
    total_invalid BIGINT;
BEGIN

    -- Approval cannot happen before purchase
    SELECT COUNT(*) INTO invalid_approval
    FROM public.orders
    WHERE order_approved_at < order_purchase_timestamp;

    -- Carrier delivery cannot happen before approval
    SELECT COUNT(*) INTO invalid_carrier
    FROM public.orders
    WHERE order_delivered_carrier_date < order_approved_at;

    -- Customer delivery cannot happen before carrier delivery
    SELECT COUNT(*) INTO invalid_delivery
    FROM public.orders
    WHERE order_delivered_customer_date < order_delivered_carrier_date;

    total_invalid :=
        invalid_approval + invalid_carrier + invalid_delivery;

    RAISE NOTICE 'Approval before purchase: %', invalid_approval;
    RAISE NOTICE 'Carrier before approval: %', invalid_carrier;
    RAISE NOTICE 'Delivery before carrier: %', invalid_delivery;

    IF total_invalid > 0 THEN
        RAISE EXCEPTION
            'DATA QUALITY FAILED: % timestamp chronology violations found',
            total_invalid;
    END IF;

    RAISE NOTICE 'PASS: No timestamp chronology violations found';

END $$;


-- ==========================================
-- END OF POST-LOAD VALIDATION
-- ==========================================

