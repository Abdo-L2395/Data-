
import os
import sys
import argparse
import logging
from pathlib import Path

import pandas as pd
import psycopg2

from psycopg2.extras import execute_values
from psycopg2 import sql


# ==========================================
# 1. PROJECT PATHS
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent
CLEAN_DIR = BASE_DIR / "data" / "clean_review"


# ==========================================
# 2. DATABASE CONFIGURATION
# ==========================================

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "database": os.getenv("DB_NAME", "ecommerce_db"),
    "user": os.getenv("DB_USER", "ecommerce_user"),
    "password": os.getenv("DB_PASSWORD", "ecommerce123"),
}


# ==========================================
# 3. TABLE CONFIGURATION
# ==========================================

# Order matters because of Foreign Key dependencies.

TABLES = {
    "customers": {
        "file": "customers_clean.csv",
        "columns": [
            "customer_id",
            "customer_unique_id",
            "customer_zip_code_prefix",
            "customer_city",
            "customer_state",
        ],
    },

    "products": {
        "file": "products_clean.csv",
        "columns": [
            "product_id",
            "product_category_name",
            "product_name_lenght",
            "product_description_lenght",
            "product_photos_qty",
            "product_weight_g",
            "product_length_cm",
            "product_height_cm",
            "product_width_cm",
        ],
    },

    "category_translation": {
        "file": "category_translation_clean.csv",
        "columns": [
            "product_category_name",
            "product_category_name_english",
        ],
    },

    "orders": {
        "file": "orders_clean.csv",
        "columns": [
            "order_id",
            "customer_id",
            "order_status",
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date",
        ],
    },

    "order_items": {
        "file": "order_items_clean.csv",
        "columns": [
            "order_id",
            "order_item_id",
            "product_id",
            "seller_id",
            "shipping_limit_date",
            "price",
            "freight_value",
        ],
    },
}


# ==========================================
# 4. INTEGER COLUMNS
# ==========================================

INTEGER_COLUMNS = {
    "customers": [
        "customer_zip_code_prefix",
    ],

    "products": [
        "product_name_lenght",
        "product_description_lenght",
        "product_photos_qty",
        "product_weight_g",
        "product_length_cm",
        "product_height_cm",
        "product_width_cm",
    ],

    "order_items": [
        "order_item_id",
    ],
}


# ==========================================
# 5. LOGGING CONFIGURATION
# ==========================================

def configure_logging():

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )


# ==========================================
# 6. READ AND VALIDATE CLEAN FILES
# ==========================================

def read_clean_files():

    logging.info("Starting Clean files validation")

    dataframes = {}

    for table_name, config in TABLES.items():

        file_path = CLEAN_DIR / config["file"]

        # Check file existence
        if not file_path.exists():

            raise FileNotFoundError(
                f"Clean file not found: {file_path}"
            )

        # Read CSV
        df = pd.read_csv(file_path)

        # Check empty file
        if df.empty:

            raise ValueError(
                f"Clean file is empty: {config['file']}"
            )

        # Check required columns
        missing_columns = [
            column
            for column in config["columns"]
            if column not in df.columns
        ]

        if missing_columns:

            raise ValueError(
                f"{table_name}: Missing columns {missing_columns}"
            )

        # Keep database columns only
        df = df[config["columns"]].copy()

        dataframes[table_name] = df

        logging.info(
            "%s | Rows: %s | Columns: %s | PASS",
            table_name,
            len(df),
            len(df.columns),
        )

    logging.info("All Clean files validated successfully")

    return dataframes


# ==========================================
# 7. DATABASE CONNECTION
# ==========================================

def get_connection():

    logging.info("Connecting to PostgreSQL")

    connection = psycopg2.connect(**DB_CONFIG)

    logging.info(
        "Database connection established successfully"
    )

    return connection


# ==========================================
# 8. INSPECT DATABASE
# ==========================================

def inspect_database(connection):

    logging.info("Inspecting existing public tables")

    results = {}

    with connection.cursor() as cursor:

        for table_name in TABLES:

            cursor.execute(
                sql.SQL("SELECT COUNT(*) FROM public.{}").format(
                    sql.Identifier(table_name)
                )
            )

            row_count = cursor.fetchone()[0]

            results[table_name] = row_count

            logging.info(
                "public.%s | Existing rows: %s",
                table_name,
                row_count,
            )

    return results


# ==========================================
# 9. CHECK ROW COUNTS
# ==========================================

def check_loading_required(dataframes, database_results):

    logging.info("Comparing Clean and Database row counts")

    all_match = True

    for table_name in TABLES:

        clean_count = len(dataframes[table_name])

        database_count = database_results[table_name]

        if clean_count == database_count:

            logging.info(
                "%s | Clean: %s | Database: %s | MATCH",
                table_name,
                clean_count,
                database_count,
            )

        else:

            all_match = False

            logging.warning(
                "%s | Clean: %s | Database: %s | MISMATCH",
                table_name,
                clean_count,
                database_count,
            )

    return not all_match


# ==========================================
# 10. BULK INSERT
# ==========================================

def insert_table(cursor, table_name, dataframe):

    logging.info(
        "Preparing bulk insert for %s",
        table_name,
    )

    config = TABLES[table_name]

    columns = config["columns"]

    df = dataframe.copy()

    # Convert integer columns safely
    for column in INTEGER_COLUMNS.get(table_name, []):

        df[column] = df[column].apply(
            lambda value: (
                None if pd.isna(value) else int(value)
            )
        )

    # Convert pandas missing values to Python None
    df = df.astype(object).where(pd.notna(df), None)

    # Convert DataFrame rows to tuples
    rows = [
        tuple(
            value.item() if hasattr(value, "item") else value
            for value in row
        )
        for row in df.itertuples(index=False, name=None)
    ]

    # Build safe INSERT query
    query = sql.SQL(
        "INSERT INTO public.{} ({}) VALUES %s"
    ).format(
        sql.Identifier(table_name),

        sql.SQL(", ").join(
            sql.Identifier(column)
            for column in columns
        ),
    )

    # Execute bulk insert
    execute_values(
        cursor,
        query.as_string(cursor),
        rows,
        page_size=5000,
    )

    logging.info(
        "%s | Inserted rows: %s",
        table_name,
        len(rows),
    )

    return len(rows)


# ==========================================
# 11. TRANSACTIONAL FULL REFRESH
# ==========================================

def replace_all_tables(connection, dataframes):

    logging.warning(
        "Starting TRANSACTIONAL FULL REFRESH"
    )

    inserted_total = 0

    try:

        with connection.cursor() as cursor:

            # Remove old data.
            # All related tables are included in this TRUNCATE.

            logging.warning(
                "Removing existing public table data"
            )

            cursor.execute("""
                TRUNCATE TABLE
                    public.order_items,
                    public.orders,
                    public.products,
                    public.customers,
                    public.category_translation
            """)

            # Insert in Foreign Key dependency order
            for table_name in TABLES:

                inserted_rows = insert_table(
                    cursor,
                    table_name,
                    dataframes[table_name],
                )

                inserted_total += inserted_rows

            # Verify inserted row counts
            logging.info(
                "Verifying inserted row counts"
            )

            for table_name in TABLES:

                cursor.execute(
                    sql.SQL(
                        "SELECT COUNT(*) FROM public.{}"
                    ).format(
                        sql.Identifier(table_name)
                    )
                )

                actual_count = cursor.fetchone()[0]

                expected_count = len(
                    dataframes[table_name]
                )

                if actual_count != expected_count:

                    raise ValueError(
                        f"{table_name}: Expected {expected_count}, "
                        f"but found {actual_count}"
                    )

                logging.info(
                    "%s | Expected: %s | Actual: %s | PASS",
                    table_name,
                    expected_count,
                    actual_count,
                )

        # Commit after all operations succeed
        connection.commit()

        logging.info(
            "TRANSACTION COMMITTED SUCCESSFULLY"
        )

        logging.info(
            "Total inserted rows: %s",
            inserted_total,
        )

        return inserted_total

    except Exception:

        connection.rollback()

        logging.exception(
            "LOADING FAILED - TRANSACTION ROLLED BACK"
        )

        raise


# ==========================================
# 12. MAIN PIPELINE
# ==========================================

def main():

    parser = argparse.ArgumentParser(
        description="E-Commerce Clean Data Loader"
    )

    parser.add_argument(
        "--replace",
        action="store_true",
        help="Explicitly enable full database refresh",
    )

    parser.add_argument(
        "--confirm-replace",
        action="store_true",
        help="Confirm that existing public data may be replaced",
    )

    args = parser.parse_args()

    configure_logging()

    connection = None

    try:

        logging.info("STARTING CLEAN LOADER")

        # Step 1: Read Clean files
        dataframes = read_clean_files()

        clean_total = sum(
            len(df) for df in dataframes.values()
        )

        logging.info(
            "Total Clean rows: %s",
            clean_total,
        )

        # Step 2: Connect to PostgreSQL
        connection = get_connection()

        # Step 3: Inspect database
        database_results = inspect_database(connection)

        database_total = sum(
            database_results.values()
        )

        logging.info(
            "Total Database rows: %s",
            database_total,
        )

        # Step 4: Compare row counts
        loading_required = check_loading_required(
            dataframes,
            database_results,
        )

        # Step 5: Safe default mode
        if not args.replace:

            if loading_required:

                logging.warning(
                    "Row count differences detected."
                )

            else:

                logging.info(
                    "All row counts match."
                )

            logging.info(
                "INSPECTION ONLY - No database changes made"
            )

            logging.info(
                "Use --replace and --confirm-replace "
                "to explicitly enable full refresh."
            )

            return

        # Step 6: Require explicit confirmation
        if not args.confirm_replace:

            raise ValueError(
                "Full refresh requires both "
                "--replace and --confirm-replace"
            )

        # Step 7: Explicit full refresh
        logging.warning(
            "FULL REFRESH CONFIRMED BY USER"
        )

        replace_all_tables(
            connection,
            dataframes,
        )

        logging.info(
            "CLEAN LOADER COMPLETED SUCCESSFULLY"
        )

    except Exception:

        logging.exception(
            "CLEAN LOADER FAILED"
        )

        raise

    finally:

        if connection:

            connection.close()

            logging.info(
                "Database connection closed"
            )


# ==========================================
# 13. PROGRAM ENTRY POINT
# ==========================================

if __name__ == "__main__":
    main()
