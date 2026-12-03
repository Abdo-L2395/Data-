from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = BASE_DIR / "data" / "raw"

FILES = {
    "customers": RAW_DIR / "olist_customers_dataset.csv",
    "orders": RAW_DIR / "olist_orders_dataset.csv",
    "order_items": RAW_DIR / "olist_order_items_dataset.csv",
    "products": RAW_DIR / "olist_products_dataset.csv",
    "category_translation": RAW_DIR / "product_category_name_translation.csv",
}

def read_csv(name):
    path = FILES[name]
    if not path.exists():
        raise FileNotFoundError(f"Missing input file: {path}")
    return pd.read_csv(path)

def blank_mask(df, columns):
    mask = pd.Series(False, index=df.index)
    for col in columns:
        if col not in df.columns:
            raise KeyError(f"Expected column '{col}' was not found")
        if pd.api.types.is_object_dtype(df[col]) or pd.api.types.is_string_dtype(df[col]):
            mask |= df[col].isna() | df[col].astype("string").str.strip().eq("").fillna(False)
        else:
            mask |= df[col].isna()
    return mask

def chronology_mask(orders):
    dates = [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ]
    parsed = orders[dates].apply(pd.to_datetime, errors="coerce")
    bad = pd.Series(False, index=orders.index)

    # Only compare pairs when both dates exist. Missing dates alone are NOT an error.
    pairs = [
        ("order_purchase_timestamp", "order_approved_at"),
        ("order_approved_at", "order_delivered_carrier_date"),
        ("order_delivered_carrier_date", "order_delivered_customer_date"),
    ]
    for earlier, later in pairs:
        bad |= parsed[later].notna() & parsed[earlier].notna() & (parsed[later] < parsed[earlier])
    return bad

def report(name, original, delete_mask, reasons):
    delete_mask = delete_mask.fillna(False)
    deleted = int(delete_mask.sum())
    kept = len(original) - deleted
    print(f"\n{name}")
    print(f"  Original rows : {len(original):,}")
    for reason, mask in reasons.items():
        print(f"  {reason:<34}: {int(mask.fillna(False).sum()):,}")
    print(f"  Rows to delete (unique)           : {deleted:,}")
    print(f"  Rows to keep                      : {kept:,}")

def main():
    print("=" * 72)
    print("ROW-DELETION PREVIEW — NO FILES OR DATABASE TABLES WILL BE CHANGED")
    print("=" * 72)

    customers = read_csv("customers")
    orders = read_csv("orders")
    items = read_csv("order_items")
    products = read_csv("products")
    translations = read_csv("category_translation")

    # CUSTOMERS: required fields, blanks, duplicate primary key.
    customer_required = [
        "customer_id", "customer_unique_id", "customer_zip_code_prefix",
        "customer_city", "customer_state"
    ]
    c_missing = blank_mask(customers, customer_required)
    c_duplicate = customers["customer_id"].duplicated(keep="first") | customers["customer_id"].duplicated(keep=False) & customers["customer_id"].notna()
    c_delete = c_missing | c_duplicate
    report("CUSTOMERS", customers, c_delete, {
        "Missing/blank required fields": c_missing,
        "Duplicate customer_id": c_duplicate,
    })
    valid_customer_ids = set(customers.loc[~c_delete, "customer_id"].dropna())

    # ORDERS: purchase timestamp is required; later lifecycle timestamps may be null.
    # Delete only actual chronology contradictions, duplicate order IDs, or missing required key/purchase time.
    order_purchase = pd.to_datetime(orders["order_purchase_timestamp"], errors="coerce")
    o_missing_required = blank_mask(orders, ["order_id"]) | order_purchase.isna()
    o_duplicate = orders["order_id"].duplicated(keep=False) & orders["order_id"].notna()
    o_chronology = chronology_mask(orders)
    o_orphan_customer = ~orders["customer_id"].isin(valid_customer_ids)
    o_delete = o_missing_required | o_duplicate | o_chronology | o_orphan_customer
    report("ORDERS", orders, o_delete, {
        "Missing order_id/purchase date": o_missing_required,
        "Duplicate order_id": o_duplicate,
        "Contradictory timestamp order": o_chronology,
        "Customer removed / missing parent": o_orphan_customer,
    })
    valid_order_ids = set(orders.loc[~o_delete, "order_id"].dropna())
    deleted_order_ids = set(orders.loc[o_delete, "order_id"].dropna())

    # PRODUCTS: remove rows with any missing/blank source field, duplicate PK,
    # invalid negative numeric values, or zero weight (as previously agreed).
    product_numeric = [
        "product_name_lenght", "product_description_lenght", "product_photos_qty",
        "product_weight_g", "product_length_cm", "product_height_cm", "product_width_cm"
    ]
    p_missing = blank_mask(products, list(products.columns))
    p_duplicate = products["product_id"].duplicated(keep=False) & products["product_id"].notna()
    p_num = products[product_numeric].apply(pd.to_numeric, errors="coerce")
    p_invalid_numeric = p_num.isna().any(axis=1) | p_num.lt(0).any(axis=1)
    p_zero_weight = p_num["product_weight_g"].eq(0)
    p_delete = p_missing | p_duplicate | p_invalid_numeric | p_zero_weight
    report("PRODUCTS", products, p_delete, {
        "Missing/blank any source field": p_missing,
        "Duplicate product_id": p_duplicate,
        "Invalid/missing numeric values": p_invalid_numeric,
        "Zero product weight": p_zero_weight,
    })
    valid_product_ids = set(products.loc[~p_delete, "product_id"].dropna())

    # CATEGORY TRANSLATION: all source columns are required; category name is the PK.
    t_missing = blank_mask(translations, list(translations.columns))
    t_duplicate = translations["product_category_name"].duplicated(keep=False) & translations["product_category_name"].notna()
    t_delete = t_missing | t_duplicate
    report("CATEGORY_TRANSLATION", translations, t_delete, {
        "Missing/blank any source field": t_missing,
        "Duplicate category name": t_duplicate,
    })
    valid_category_names = set(translations.loc[~t_delete, "product_category_name"].dropna())

    # ORDER ITEMS: require all source fields; numeric validity; composite PK uniqueness;
    # cascade rows whose parent order/customer or product would be removed.
    item_required = list(items.columns)
    i_missing = blank_mask(items, item_required)
    i_duplicate = items.duplicated(subset=["order_id", "order_item_id"], keep=False)
    i_num = items[["order_item_id", "price", "freight_value"]].apply(pd.to_numeric, errors="coerce")
    i_invalid_numeric = i_num.isna().any(axis=1)
    i_invalid_item_id = (i_num["order_item_id"] <= 0) | ((i_num["order_item_id"] % 1) != 0)
    i_invalid_price = i_num["price"] <= 0
    i_invalid_freight = i_num["freight_value"] < 0
    i_orphan_order = ~items["order_id"].isin(valid_order_ids)
    i_orphan_product = ~items["product_id"].isin(valid_product_ids)
    i_delete = (
        i_missing | i_duplicate | i_invalid_numeric | i_invalid_item_id |
        i_invalid_price | i_invalid_freight | i_orphan_order | i_orphan_product
    )
    report("ORDER_ITEMS", items, i_delete, {
        "Missing/blank any source field": i_missing,
        "Duplicate (order_id, order_item_id)": i_duplicate,
        "Invalid numeric values": i_invalid_numeric,
        "Invalid order_item_id": i_invalid_item_id,
        "Price <= 0": i_invalid_price,
        "Freight < 0": i_invalid_freight,
        "Order removed / missing parent": i_orphan_order,
        "Product removed / missing parent": i_orphan_product,
    })

    # Informational findings: these are NOT deleted automatically.
    zero_freight = pd.to_numeric(items["freight_value"], errors="coerce").eq(0)
    untranslated = products["product_category_name"].notna() & ~products["product_category_name"].isin(valid_category_names)
    print("\nINFORMATIONAL — NOT AUTOMATICALLY DELETED")
    print(f"  Order items with zero freight (may be valid): {int(zero_freight.sum()):,}")
    print(f"  Products without a valid category translation: {int(untranslated.sum()):,}")
    print("\nIMPORTANT")
    print("- Blank lifecycle timestamps in orders are not treated as errors by themselves.")
    print("- Order items linked to deleted orders/products are included in the deletion preview.")
    print("- This script only prints counts; it does not save, delete, or update anything.")
    print("=" * 72)

if __name__ == "__main__":
    main()
