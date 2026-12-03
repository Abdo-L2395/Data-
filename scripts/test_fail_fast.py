
import psycopg2
import logging
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SQL_FILE = BASE_DIR / "sql" / "post_load_quality_checks.sql"

DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "database": "ecommerce_db",
    "user": "ecommerce_user",
    "password": "ecommerce123"
}

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s"
)

logger = logging.getLogger(__name__)


def test_fail_fast():

    connection = None
    cursor = None

    try:
        logger.info("Starting intentional bad-data test")

        sql_script = SQL_FILE.read_text(encoding="utf-8")

        connection = psycopg2.connect(**DB_CONFIG)
        connection.autocommit = False
        cursor = connection.cursor()

        # Select one existing order item
        cursor.execute("""
            SELECT order_id, order_item_id, price
            FROM public.order_items
            LIMIT 1
        """)

        order_id, item_id, original_price = cursor.fetchone()

        logger.info("Selected a test record")

        # Temporarily introduce invalid data
        cursor.execute("""
            UPDATE public.order_items
            SET price = 0
            WHERE order_id = %s
              AND order_item_id = %s
        """, (order_id, item_id))

        logger.info("Temporary invalid price introduced: 0")

        try:
            # Run all quality checks
            cursor.execute(sql_script)

            # If checks pass, the test did not work
            connection.rollback()

            logger.error("FAIL: Invalid data was not detected")
            sys.exit(1)

        except psycopg2.Error as error:

            # Verify that the expected price validation failed
            if (
                error.pgcode != "P0001"
                or "Invalid order item price" not in str(error)
            ):
                raise

            logger.info("PASS: Invalid price detected")
            logger.info("Pipeline correctly stopped")

            # Undo the temporary change
            connection.rollback()

        # Verify original data was restored
        cursor.execute("""
            SELECT price
            FROM public.order_items
            WHERE order_id = %s
              AND order_item_id = %s
        """, (order_id, item_id))

        restored_price = cursor.fetchone()[0]

        if restored_price != original_price:
            raise RuntimeError("Original price was not restored")

        logger.info("PASS: Original database value restored")
        logger.info("FAIL-FAST TEST COMPLETED SUCCESSFULLY")

    except Exception as error:

        if connection:
            connection.rollback()

        logger.error("FAIL-FAST TEST FAILED")
        logger.error(str(error))
        sys.exit(1)

    finally:

        if cursor:
            cursor.close()

        if connection:
            connection.close()


if __name__ == "__main__":
    test_fail_fast()
