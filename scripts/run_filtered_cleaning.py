
from pathlib import Path
import pandas as pd

# ============================================================
# 1. PROJECT PATHS
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = BASE_DIR / "data" / "raw"
OUTPUT_DIR = BASE_DIR / "data" / "clean_review"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

FILES = {
    "customers": RAW_DIR / "olist_customers_dataset.csv",
    "orders": RAW_DIR / "olist_orders_dataset.csv",
    "order_items": RAW_DIR / "olist_order_items_dataset.csv",
    "products": RAW_DIR / "olist_products_dataset.csv",
    "category_translation": RAW_DIR / "product_category_name_translation.csv",
}


# ============================================================
# 2. HELPER FUNCTIONS
# ============================================================

def read_csv(name):
    path = FILES[name]

    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    return pd.read_csv(path)


def blank_mask(df, columns):
    """Detect missing or blank values in selected columns."""

    mask = pd.Series(False, index=df.index)

    for col in columns:
        if col not in df.columns:
            raise KeyError(f"Missing expected column: {col}")

        if (
            pd.api.types.is_object_dtype(df[col])
            or pd.api.types.is_string_dtype(df[col])
        ):
            current = (
                df[col].isna()
                | df[col].astype("string").str.strip().eq("").fillna(False)
            )
        else:
            current = df[col].isna()

        mask |= current

    return mask


def chronology_mask(orders):
    """
    Detect impossible timestamp order.

    Missing lifecycle timestamps alone are allowed.
    """

    date_columns = [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ]

    parsed_dates = orders[date_columns].apply(
        pd.to_datetime,
        errors="coerce"
    )

    bad = pd.Series(False, index=orders.index)

    comparisons = [
        (
            "order_purchase_timestamp",
            "order_approved_at"
        ),
        (
            "order_approved_at",
            "order_delivered_carrier_date"
        ),
        (
            "order_delivered_carrier_date",
            "order_delivered_customer_date"
        ),
    ]

    for earlier, later in comparisons:
        both_exist = (
            parsed_dates[earlier].notna()
            & parsed_dates[later].notna()
        )

        bad |= (
            both_exist
            & (parsed_dates[later] < parsed_dates[earlier])
        )

    return bad


def save_clean_and_deleted(name, original, delete_mask, reasons):
    """Save clean rows and deleted rows with their deletion reasons."""

    delete_mask = delete_mask.fillna(False)

    clean_df = original.loc[~delete_mask].copy()
    deleted_df = original.loc[delete_mask].copy()

    # Add deletion reasons without changing the original source data.
    reason_text = []

    for index in deleted_df.index:
        row_reasons = [
            reason
            for reason, mask in reasons.items()
            if bool(mask.loc[index])
        ]

        reason_text.append("; ".join(row_reasons))

    deleted_df["deletion_reason"] = reason_text

    clean_path = OUTPUT_DIR / f"{name}_clean.csv"
    deleted_path = OUTPUT_DIR / f"{name}_deleted.csv"

    clean_df.to_csv(clean_path, index=False)
    deleted_df.to_csv(deleted_path, index=False)

    print(f"\n{name.upper()}")
    print(f"Original rows : {len(original):,}")
    print(f"Deleted rows  : {len(deleted_df):,}")
    print(f"Remaining rows: {len(clean_df):,}")
    print(f"Saved clean   : {clean_path.name}")
    print(f"Saved deleted : {deleted_path.name}")

    for reason, mask in reasons.items():
        print(f"  {reason}: {int(mask.sum()):,}")

    return clean_df, deleted_df


# ============================================================
# 3. MAIN CLEANING PIPELINE
# ============================================================

def main():

    print("=" * 72)
    print("FILTERED CLEANING PIPELINE")
    print("RAW DATA AND POSTGRESQL WILL NOT BE CHANGED")
    print(f"Output folder: {OUTPUT_DIR}")
    print("=" * 72)

    # --------------------------------------------------------
    # STEP 1: LOAD RAW DATA
    # --------------------------------------------------------

    customers = read_csv("customers")
    orders = read_csv("orders")
    items = read_csv("order_items")
    products = read_csv("products")
    translations = read_csv("category_translation")

    print("\nAll five raw CSV files loaded successfully.")

    # --------------------------------------------------------
    # STEP 2: CLEAN CUSTOMERS
    # --------------------------------------------------------

    customer_required = [
        "customer_id",
        "customer_unique_id",
        "customer_zip_code_prefix",
        "customer_city",
        "customer_state",
    ]

    c_missing = blank_mask(customers, customer_required)

    c_duplicate = (
        customers["customer_id"].duplicated(keep=False)
        & customers["customer_id"].notna()
    )

    c_reasons = {
        "Missing or blank required fields": c_missing,
        "Duplicate customer_id": c_duplicate,
    }

    c_delete = c_missing | c_duplicate

    clean_customers, deleted_customers = save_clean_and_deleted(
        "customers",
        customers,
        c_delete,
        c_reasons,
    )

    valid_customer_ids = set(
        clean_customers["customer_id"].dropna()
    )

    # --------------------------------------------------------
    # STEP 3: CLEAN ORDERS
    # --------------------------------------------------------

    order_purchase = pd.to_datetime(
        orders["order_purchase_timestamp"],
        errors="coerce"
    )

    o_missing_required = (
        blank_mask(orders, ["order_id"])
        | order_purchase.isna()
    )

    o_duplicate = (
        orders["order_id"].duplicated(keep=False)
        & orders["order_id"].notna()
    )

    o_chronology = chronology_mask(orders)

    o_orphan_customer = ~orders["customer_id"].isin(
        valid_customer_ids
    )

    o_reasons = {
        "Missing order_id or purchase date": o_missing_required,
        "Duplicate order_id": o_duplicate,
        "Contradictory timestamp order": o_chronology,
        "Missing or deleted customer": o_orphan_customer,
    }

    o_delete = (
        o_missing_required
        | o_duplicate
        | o_chronology
        | o_orphan_customer
    )

    clean_orders, deleted_orders = save_clean_and_deleted(
        "orders",
        orders,
        o_delete,
        o_reasons,
    )

    valid_order_ids = set(
        clean_orders["order_id"].dropna()
    )

    # --------------------------------------------------------
    # STEP 4: CLEAN PRODUCTS
    # --------------------------------------------------------

    product_numeric = [
        "product_name_lenght",
        "product_description_lenght",
        "product_photos_qty",
        "product_weight_g",
        "product_length_cm",
        "product_height_cm",
        "product_width_cm",
    ]

    p_missing = blank_mask(
        products,
        list(products.columns)
    )

    p_duplicate = (
        products["product_id"].duplicated(keep=False)
        & products["product_id"].notna()
    )

    # Convert only for validation.
    # Do not assign converted values back to the original columns.
    p_numbers = products[product_numeric].apply(
        pd.to_numeric,
        errors="coerce"
    )

    p_invalid_numeric = (
        p_numbers.isna().any(axis=1)
        | p_numbers.lt(0).any(axis=1)
    )

    p_zero_weight = p_numbers["product_weight_g"].eq(0)

    p_reasons = {
        "Missing or blank source fields": p_missing,
        "Duplicate product_id": p_duplicate,
        "Invalid or missing numeric values": p_invalid_numeric,
        "Zero product weight": p_zero_weight,
    }

    p_delete = (
        p_missing
        | p_duplicate
        | p_invalid_numeric
        | p_zero_weight
    )

    clean_products, deleted_products = save_clean_and_deleted(
        "products",
        products,
        p_delete,
        p_reasons,
    )

    valid_product_ids = set(
        clean_products["product_id"].dropna()
    )

    # --------------------------------------------------------
    # STEP 5: CLEAN CATEGORY TRANSLATION
    # --------------------------------------------------------

    t_missing = blank_mask(
        translations,
        list(translations.columns)
    )

    t_duplicate = (
        translations["product_category_name"].duplicated(
            keep=False
        )
        & translations["product_category_name"].notna()
    )

    t_reasons = {
        "Missing or blank source fields": t_missing,
        "Duplicate category name": t_duplicate,
    }

    t_delete = t_missing | t_duplicate

    clean_translations, deleted_translations = save_clean_and_deleted(
        "category_translation",
        translations,
        t_delete,
        t_reasons,
    )

    # --------------------------------------------------------
    # STEP 6: CLEAN ORDER ITEMS
    # --------------------------------------------------------

    i_missing = blank_mask(
        items,
        list(items.columns)
    )

    i_duplicate = items.duplicated(
        subset=["order_id", "order_item_id"],
        keep=False,
    )

    # Numeric conversion is only for validation.
    i_numbers = items[
        ["order_item_id", "price", "freight_value"]
    ].apply(
        pd.to_numeric,
        errors="coerce"
    )

    i_invalid_numeric = i_numbers.isna().any(axis=1)

    i_invalid_item_id = (
        (i_numbers["order_item_id"] <= 0)
        | ((i_numbers["order_item_id"] % 1) != 0)
    )

    i_invalid_price = i_numbers["price"] <= 0

    i_invalid_freight = i_numbers["freight_value"] < 0

    # Referential integrity:
    # Remove items whose orders or products were deleted.
    i_orphan_order = ~items["order_id"].isin(
        valid_order_ids
    )

    i_orphan_product = ~items["product_id"].isin(
        valid_product_ids
    )

    i_reasons = {
        "Missing or blank source fields": i_missing,
        "Duplicate order item key": i_duplicate,
        "Invalid numeric values": i_invalid_numeric,
        "Invalid order_item_id": i_invalid_item_id,
        "Price less than or equal to zero": i_invalid_price,
        "Negative freight value": i_invalid_freight,
        "Order removed or missing": i_orphan_order,
        "Product removed or missing": i_orphan_product,
    }

    i_delete = (
        i_missing
        | i_duplicate
        | i_invalid_numeric
        | i_invalid_item_id
        | i_invalid_price
        | i_invalid_freight
        | i_orphan_order
        | i_orphan_product
    )

    clean_items, deleted_items = save_clean_and_deleted(
        "order_items",
        items,
        i_delete,
        i_reasons,
    )

    # --------------------------------------------------------
    # STEP 7: INFORMATIONAL CHECKS
    # --------------------------------------------------------

    zero_freight = pd.to_numeric(
        items["freight_value"],
        errors="coerce"
    ).eq(0)

    untranslated_products = (
        clean_products["product_category_name"].notna()
        & ~clean_products["product_category_name"].isin(
            set(clean_translations["product_category_name"])
        )
    )

    print("\n" + "=" * 72)
    print("INFORMATIONAL CHECKS — NOT DELETED")
    print("=" * 72)

    print(
        "Order items with zero freight:",
        f"{int(zero_freight.sum()):,}"
    )

    print(
        "Remaining products without category translation:",
        f"{int(untranslated_products.sum()):,}"
    )

    # --------------------------------------------------------
    # STEP 8: SAVE SUMMARY REPORT
    # --------------------------------------------------------

    summary = pd.DataFrame([
        {
            "table_name": "customers",
            "original_rows": len(customers),
            "deleted_rows": len(deleted_customers),
            "remaining_rows": len(clean_customers),
        },
        {
            "table_name": "orders",
            "original_rows": len(orders),
            "deleted_rows": len(deleted_orders),
            "remaining_rows": len(clean_orders),
        },
        {
            "table_name": "order_items",
            "original_rows": len(items),
            "deleted_rows": len(deleted_items),
            "remaining_rows": len(clean_items),
        },
        {
            "table_name": "products",
            "original_rows": len(products),
            "deleted_rows": len(deleted_products),
            "remaining_rows": len(clean_products),
        },
        {
            "table_name": "category_translation",
            "original_rows": len(translations),
            "deleted_rows": len(deleted_translations),
            "remaining_rows": len(clean_translations),
        },
    ])

    summary_path = OUTPUT_DIR / "deletion_summary.csv"
    summary.to_csv(summary_path, index=False)

    print("\n" + "=" * 72)
    print("FINAL CLEANING SUMMARY")
    print("=" * 72)

    print(summary.to_string(index=False))

    print("\nTotal original rows:",
          f"{summary['original_rows'].sum():,}")

    print("Total deleted rows:",
          f"{summary['deleted_rows'].sum():,}")

    print("Total remaining rows:",
          f"{summary['remaining_rows'].sum():,}")

    print("\nSummary saved:", summary_path)
    print("\nFILTERED CLEANING COMPLETED SUCCESSFULLY")
    print("No raw files were modified.")
    print("No PostgreSQL tables were modified.")
    print("=" * 72)


if __name__ == "__main__":
    main()
