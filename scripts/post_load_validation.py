import os
import psycopg2
import logging
from pathlib import Path
import sys

# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

SQL_FILE = BASE_DIR / "sql" / "post_load_quality_checks.sql"

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "database": os.getenv("DB_NAME", "ecommerce_db"),
    "user": os.getenv("DB_USER", "ecommerce_user"),
    "password": os.getenv("DB_PASSWORD", "ecommerce123")
}

# ==========================================
# LOGGING
# ==========================================

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s"
)

logger = logging.getLogger(__name__)

# ==========================================
# POST-LOAD VALIDATION
# ==========================================

def run_post_load_validation():

    connection = None
    cursor = None

    try:
        logger.info("Starting Post-Load Data Quality Validation")

        # 1. Check SQL file existence
        if not SQL_FILE.exists():
            raise FileNotFoundError(
                f"SQL validation file not found: {SQL_FILE}"
            )

        # 2. Read SQL script
        sql_script = SQL_FILE.read_text(encoding="utf-8")

        if not sql_script.strip():
            raise ValueError("SQL validation file is empty")

        # 3. Connect to PostgreSQL
        connection = psycopg2.connect(**DB_CONFIG)

        connection.autocommit = False

        cursor = connection.cursor()

        logger.info("Connected to PostgreSQL successfully")

        # 4. Clear previous PostgreSQL notices
        connection.notices.clear()

        # 5. Execute SQL validation checks
        cursor.execute(sql_script)

        # 6. Print PostgreSQL notices and warnings
        for notice in connection.notices:
            logger.info(notice.strip())

        # 7. Commit transaction
        connection.commit()

        logger.info("All Post-Load Data Quality Checks Passed")

    except Exception as error:

        # 8. Rollback if any validation fails
        if connection:
            connection.rollback()

        logger.error("POST-LOAD VALIDATION FAILED")
        logger.error(str(error))

        sys.exit(1)

    finally:

        # 9. Close cursor
        if cursor:
            cursor.close()

        # 10. Close database connection
        if connection:
            connection.close()
            logger.info("Database connection closed")


# ==========================================
# MAIN
# ==========================================

if __name__ == "__main__":
    run_post_load_validation()
