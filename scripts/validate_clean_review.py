
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
CLEAN_DIR = BASE_DIR / "data" / "clean_review"

FILES = {
    "customers": "customers_clean.csv",
    "orders": "orders_clean.csv",
    "order_items": "order_items_clean.csv",
    "products": "products_clean.csv",
    "category_translation": "category_translation_clean.csv",
}

EXPECTED_COUNTS = {
    "customers": 99441,
    "orders": 98059,
    "order_items": 109448,
    "products": 32336,
    "category_translation": 71,
}


def load_table(name):
    path = CLEAN_DIR / FILES[name]
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")
    return pd.read_csv(path)


def check(label, condition):
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {label}")
    return bool(condition)


def main():
    print("=" * 65)
    print("CLEAN REVIEW DATA QUALITY VALIDATION")
    print("READ-ONLY CHECK — NO FILES OR DATABASE TABLES WILL BE CHANGED")
    print("=" * 65)

    tables = {
        name: load_table(name)
        for name in FILES
    }

    customers = tables["customers"]
    orders = tables["orders"]
    items = tables["order_items"]
    products = tables["products"]
    translations = tables["category_translation"]

    results = []

    # --------------------------------------------------
    # 1. ROW COUNTS
    # --------------------------------------------------
    print("\n1. ROW COUNT VALIDATION")

    for name, df in tables.items():
        expected = EXPECTED_COUNTS[name]
        actual = len(df)

        print(f"{name}: {actual:,} rows (expected {expected:,})")
        results.append(
            check(f"{name} row count", actual == expected)
        )

    # --------------------------------------------------
    # 2. PRIMARY KEYS
    # --------------------------------------------------
    print("\n2. PRIMARY KEY VALIDATION")

    pk_checks = [
        ("customers.customer_id", customers, ["customer_id"]),
        ("orders.order_id", orders, ["order_id"]),
        (
            "order_items composite key",
            items,
            ["order_id", "order_item_id"]
        ),
        ("products.product_id", products, ["product_id"]),
        (
            "category_translation.product_category_name",
            translations,
            ["product_category_name"]
        ),
    ]

    for label, df, columns in pk_checks:
        no_nulls = not df[columns].isna().any().any()
        no_duplicates = not df.duplicated(subset=columns).any()

        results.append(check(f"{label} has no NULL values", no_nulls))
        results.append(check(f"{label} has no duplicates", no_duplicates))

    # --------------------------------------------------
    # 3. FOREIGN KEYS
    # --------------------------------------------------
    print("\n3. FOREIGN KEY VALIDATION")

    customer_ids = set(customers["customer_id"].dropna())
    order_ids = set(orders["order_id"].dropna())
    product_ids = set(products["product_id"].dropna())

    orders_customer_orphans = (
        ~orders["customer_id"].isin(customer_ids)
    ).sum()

    items_order_orphans = (
        ~items["order_id"].isin(order_ids)
    ).sum()

    items_product_orphans = (
        ~items["product_id"].isin(product_ids)
    ).sum()

    results.append(
        check(
            f"orders -> customers: {orders_customer_orphans} orphan rows",
            orders_customer_orphans == 0
        )
    )

    results.append(
        check(
            f"order_items -> orders: {items_order_orphans} orphan rows",
            items_order_orphans == 0
        )
    )

    results.append(
        check(
            f"order_items -> products: {items_product_orphans} orphan rows",
            items_product_orphans == 0
        )
    )

    # --------------------------------------------------
    # 4. ORDER TIMESTAMP CHRONOLOGY
    # --------------------------------------------------
    print("\n4. ORDER TIMESTAMP VALIDATION")

    date_columns = [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
    ]

    dates = orders[date_columns].apply(
        pd.to_datetime,
        errors="coerce"
    )

    chronology_errors = pd.Series(False, index=orders.index)

    comparisons = [
        ("order_purchase_timestamp", "order_approved_at"),
        ("order_approved_at", "order_delivered_carrier_date"),
        (
            "order_delivered_carrier_date",
            "order_delivered_customer_date"
        ),
    ]

    for earlier, later in comparisons:
        both_exist = dates[earlier].notna() & dates[later].notna()
        chronology_errors |= (
            both_exist & (dates[later] < dates[earlier])
        )

    chronology_count = int(chronology_errors.sum())

    results.append(
        check(
            f"Contradictory timestamp rows: {chronology_count}",
            chronology_count == 0
        )
    )

    # Missing lifecycle dates are reported, not automatically failed.
    print("\nMissing order lifecycle timestamps (informational):")

    for column in date_columns:
        missing_count = int(orders[column].isna().sum())
        print(f"  {column}: {missing_count:,}")

    # --------------------------------------------------
    # 5. NUMERIC VALIDATION
    # --------------------------------------------------
    print("\n5. NUMERIC VALIDATION")

    price = pd.to_numeric(items["price"], errors="coerce")
    freight = pd.to_numeric(items["freight_value"], errors="coerce")
    weight = pd.to_numeric(products["product_weight_g"], errors="coerce")

    invalid_prices = int((price <= 0).sum())
    negative_freight = int((freight < 0).sum())
    negative_weights = int((weight < 0).sum())
    zero_weights = int((weight == 0).sum())

    results.append(
        check(f"Invalid prices: {invalid_prices}", invalid_prices == 0)
    )

    results.append(
        check(
            f"Negative freight values: {negative_freight}",
            negative_freight == 0
        )
    )

    results.append(
        check(
            f"Negative product weights: {negative_weights}",
            negative_weights == 0
        )
    )

    results.append(
        check(
            f"Zero product weights: {zero_weights}",
            zero_weights == 0
        )
    )

    zero_freight = int((freight == 0).sum())
    print(f"Zero freight values (informational): {zero_freight:,}")

    # --------------------------------------------------
    # 6. MISSING VALUES
    # --------------------------------------------------
    print("\n6. MISSING VALUE REPORT")

    for name, df in tables.items():
        missing = int(df.isna().sum().sum())
        print(f"{name}: {missing:,} missing cells")

    # --------------------------------------------------
    # 7. CATEGORY TRANSLATION
    # --------------------------------------------------
    print("\n7. CATEGORY TRANSLATION")

    translated_categories = set(
        translations["product_category_name"].dropna()
    )

    untranslated = (
        products["product_category_name"].notna()
        & ~products["product_category_name"].isin(
            translated_categories
        )
    ).sum()

    print(
        "Products without category translation "
        f"(informational): {int(untranslated):,}"
    )

    # --------------------------------------------------
    # FINAL RESULT
    # --------------------------------------------------
    passed = sum(results)
    failed = len(results) - passed

    print("\n" + "=" * 65)
    print("FINAL VALIDATION RESULT")
    print(f"Checks passed: {passed}")
    print(f"Checks failed: {failed}")

    if failed == 0:
        print("ALL VALIDATION CHECKS PASSED")
    else:
        print("SOME CHECKS FAILED — REVIEW THE RESULTS")

    print("=" * 65)


if __name__ == "__main__":
    main()
