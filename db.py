"""Database connection helper for the 5-table schema in schema.sql.

Reads DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME (and optional DB_SSL_CA)
from .env and opens a MySQL connection. Every module that needs the database
should call get_connection() instead of connecting on its own.
"""

import os
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parent / ".env"
# override=True: the values in .env win over variables of the same name set in the
# operating system (e.g. an old DB_USER in Windows), so editing .env is all it takes.
load_dotenv(ENV_FILE, override=True)


def get_connection():
    """Return a new MySQL connection (autocommit off: call commit() yourself)."""
    config = {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": int(os.getenv("DB_PORT", "3306")),
        "user": os.getenv("DB_USER", "root"),
        "password": os.getenv("DB_PASSWORD", ""),
        "database": os.getenv("DB_NAME", "boq_intelligence"),
        "autocommit": False,
    }
    if os.getenv("DB_SSL_CA"):
        config["ssl_ca"] = os.getenv("DB_SSL_CA")
    return mysql.connector.connect(**config)


def query(sql, params=()):
    """Run a SELECT and return a list of dicts, e.g.

        rows = query("SELECT product_name, unit FROM master_product WHERE source = %s", ("TPSO",))
        for row in rows:
            print(row["product_name"], row["unit"])

    Always pass values through params (the %s placeholders), never by building the SQL
    string yourself, so user input cannot break the query.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        cursor.close()
        return rows
    finally:
        conn.close()


def execute(sql, params=()):
    """Run one INSERT / UPDATE / DELETE, commit it, and return the new row id (or row count)."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        conn.commit()
        result = cursor.lastrowid or cursor.rowcount
        cursor.close()
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---------- price rows (star schema) ----------
# master_product is the product dimension (one row per product, key product_id); the
# prices are the fact tables material_prices_long (one row per product x store, key
# product_id + store_name) and tpso_price (one row per TPSO monthly price, key
# product_id + type + curYear + curMonth). These derived tables give one row per price
# with its product's fields:
#   product_id (what user_input_line.product_id links to), source, store_name, item_id,
#   commodity_code, category, product_name, unit, quantity, price (TPSO before VAT),
#   availability, price_basis, note, price_period, retrieved_date
# Use them as  "SELECT ... FROM " + PRICES + " WHERE ..."  (alias: p).
_PRODUCT_COLUMNS = ("p.product_id, p.source, p.item_id, p.commodity_code, p.category,"
                    " p.product_name, p.unit, p.quantity")
RETAIL_PRICES_SQL = (
    f"SELECT {_PRODUCT_COLUMNS}, r.store_name, r.price, r.availability,"
    " r.price_basis, r.note, r.price_period, r.retrieved_date"
    " FROM master_product p JOIN material_prices_long r ON r.product_id = p.product_id")
TPSO_PRICES_SQL = (
    f"SELECT {_PRODUCT_COLUMNS}, CONCAT('สนค. (', t.typeName, ')') AS store_name,"
    " t.priceCur AS price, 'available' AS availability, 'tpso_reference' AS price_basis,"
    " NULL AS note, CONCAT(t.curYear, '-', LPAD(t.curMonth, 2, '0')) AS price_period,"
    " DATE(t.createdAt) AS retrieved_date"
    " FROM master_product p JOIN tpso_price t ON t.product_id = p.product_id")
RETAIL_PRICES = f"({RETAIL_PRICES_SQL}) AS p"
TPSO_PRICES = f"({TPSO_PRICES_SQL}) AS p"
PRICES = f"({RETAIL_PRICES_SQL} UNION ALL {TPSO_PRICES_SQL}) AS p"
# the latest priced row of each product (TPSO: latest month; stores: the cheapest)
LATEST_PRICES = (
    "(SELECT * FROM (SELECT q.*, ROW_NUMBER() OVER (PARTITION BY q.product_id"
    " ORDER BY q.price_period DESC, q.price, q.store_name) AS pick"
    f" FROM ({RETAIL_PRICES_SQL} UNION ALL {TPSO_PRICES_SQL}) AS q WHERE q.price IS NOT NULL) AS x"
    " WHERE x.pick = 1) AS p")


TABLES = ("master_product", "tpso_price", "material_prices_long", "user_input_batch",
          "user_input_line")


def table_counts():
    """Rows in each table of schema.sql, e.g. {"master_product": 5498, ...}."""
    return {table: query(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"] for table in TABLES}
