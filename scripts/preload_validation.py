
import pandas as pd
from pathlib import Path
import logging
import sys

# Project paths
BASE_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = BASE_DIR / "data" / "raw"
CLEAN_DIR = BASE_DIR / "data" / "clean"


# Raw file -> Clean file
DATASETS = {
    "olist_customers_dataset.csv": {
        "clean_file": "customers_clean.csv",
        "required_columns": [
            "customer_id",
            "customer_unique_id",
            "customer_zip_code_prefix",
            "customer_city",
            "customer_state"
        ],
        "numeric_columns": [
            "customer_zip_code_prefix"
        ],
        "date_columns": []
    },

    "olist_orders_dataset.csv": {
        "clean_file": "orders_clean.csv",
        "required_columns": [
            "order_id",
            "customer_id",
            "order_status",
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date"
        ],
        "numeric_columns": [],
        "date_columns": [
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date"
        ]
    },

    "olist_order_items_dataset.csv": {
        "clean_file": "order_items_clean.csv",
        "required_columns": [
            "order_id",
            "order_item_id",
            "product_id",
            "seller_id",
            "shipping_limit_date",
            "price",
            "freight_value"
        ],
        "numeric_columns": [
            "order_item_id",
            "price",
            "freight_value"
        ],
        "date_columns": [
            "shipping_limit_date"
        ]
    },

    "olist_products_dataset.csv": {
        "clean_file": "products_clean.csv",
        "required_columns": [
            "product_id",
            "product_category_name",
            "product_name_lenght",
            "product_description_lenght",
            "product_photos_qty",
            "product_weight_g",
            "product_length_cm",
            "product_height_cm",
            "product_width_cm"
        ],
        "numeric_columns": [
            "product_name_lenght",
            "product_description_lenght",
            "product_photos_qty",
            "product_weight_g",
            "product_length_cm",
            "product_height_cm",
            "product_width_cm"
        ],
        "date_columns": []
    },

    "product_category_name_translation.csv": {
        "clean_file": "category_translation_clean.csv",
        "required_columns": [
            "product_category_name",
            "product_category_name_english"
        ],
        "numeric_columns": [],
        "date_columns": []
    }
}


def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s: %(message)s"
    )


def validate_file(file_path, dataset_config):
    if not file_path.exists():
        raise FileNotFoundError(
            f"Required file is missing: {file_path}"
        )

    if file_path.stat().st_size == 0:
        raise ValueError(f"File is empty: {file_path.name}")

    df = pd.read_csv(file_path)

    if df.empty:
        raise ValueError(f"No data rows found: {file_path.name}")

    if df.columns.duplicated().any():
        raise ValueError(
            f"Duplicate column names in {file_path.name}"
        )

    missing_columns = (
        set(dataset_config["required_columns"]) - set(df.columns)
    )

    if missing_columns:
        raise ValueError(
            f"{file_path.name} is missing columns: "
            f"{sorted(missing_columns)}"
        )

    # Validate numeric columns without rejecting legitimate NULLs
    for column in dataset_config["numeric_columns"]:
        converted = pd.to_numeric(df[column], errors="coerce")

        invalid_values = df[column].notna() & converted.isna()

        if invalid_values.any():
            raise ValueError(
                f"Invalid numeric values in {file_path.name}: {column}"
            )

    # Validate dates without rejecting legitimate NULLs
    for column in dataset_config["date_columns"]:
        converted = pd.to_datetime(
            df[column],
            errors="coerce"
        )

        invalid_values = df[column].notna() & converted.isna()

        if invalid_values.any():
            raise ValueError(
                f"Invalid date values in {file_path.name}: {column}"
            )

    return df


def main():
    setup_logging()

    logging.info("Starting Raw and Clean pre-load validation")

    total_raw_rows = 0
    total_clean_rows = 0

    try:
        for raw_file, config in DATASETS.items():

            # Validate Raw file
            raw_path = RAW_DIR / raw_file
            raw_df = validate_file(raw_path, config)

            # Validate Clean file
            clean_path = CLEAN_DIR / config["clean_file"]
            clean_df = validate_file(clean_path, config)

            # Compare row counts
            if len(raw_df) != len(clean_df):
                raise ValueError(
                    f"Row count mismatch for {raw_file}: "
                    f"Raw={len(raw_df)}, Clean={len(clean_df)}"
                )

            total_raw_rows += len(raw_df)
            total_clean_rows += len(clean_df)

            logging.info(
                "%s | Raw: %s | Clean: %s | PASS",
                raw_file,
                len(raw_df),
                len(clean_df)
            )

        if total_raw_rows != total_clean_rows:
            raise ValueError("Total Raw and Clean row counts do not match")

        logging.info("All Raw and Clean validation checks passed")
        logging.info("Total Raw rows: %s", total_raw_rows)
        logging.info("Total Clean rows: %s", total_clean_rows)

    except Exception:
        logging.exception("Pre-load validation FAILED")
        sys.exit(1)


if __name__ == "__main__":
    setup_logging()
    main()
