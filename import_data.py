"""Import a TPSO monthly price file into tpso_price (and new products into master_product).

Usage:
    python import_data.py data_raw/<file>.json [more files ...]

The file is the TPSO monthly price JSON (index-api.tpso.go.th, CmiPrice/Month layout):
a list of rows, or {"data": [...]}, each with commodityCode, commodityNameTH, unitName,
curYear (Buddhist year), curMonth, priceCur, type (area code, 10 = ส่วนกลาง), typeName.

Star schema: master_product is the product dimension, tpso_price the fact table.
Each valid row becomes one tpso_price row (a copy of the file's fields) whose product_id
is the TPSO product with the same name (commodityNameTH). A name not seen before becomes
a new master_product row (product_id = this record's id, or the next free number if that
is taken; product_name = commodityNameTH, commodity_code, unit), so a new month of an
existing product adds only a price. A price already in the database (same product, area
and month: tpso_price's key) is skipped, so running the same file twice is safe. Rows
without a usable id, price, month or year are rejected and counted.
How the app shows a TPSO price (db.TPSO_PRICES):
  store_name = "สนค. (<typeName>)", price_period = "<curYear>-<MM>" (Buddhist year)
"""

import json
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from db import get_connection

def read_rows(path):
    payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if isinstance(payload, dict):
        for key in ("data", "result", "results", "items", "rows"):
            if isinstance(payload.get(key), list):
                return payload[key]
    if isinstance(payload, list):
        return payload
    raise ValueError(f"{path}: no list of price rows found")


def parse_created_at(value):
    """TPSO createdAt, e.g. "2026-11-02T01:55:53.996295" (a trailing Z is allowed)."""
    text = str(value).strip().replace("Z", "").replace(" ", "T")
    if "." in text:  # MySQL DATETIME(6) keeps at most 6 fraction digits
        head, frac = text.split(".", 1)
        text = f"{head}.{frac[:6]}"
    return datetime.fromisoformat(text)


def clean_row(raw):
    """Return a cleaned dict, or None when the row cannot be imported."""
    try:
        row_id = int(raw["id"])
        code = str(raw["commodityCode"]).strip()
        name = str(raw["commodityNameTH"]).strip()
        unit = str(raw["unitName"]).strip()
        year = int(raw["curYear"])
        month = int(raw["curMonth"])
        price = Decimal(str(raw["priceCur"]))
        area = int(raw["type"])
        area_name = str(raw["typeName"]).strip()
        created_at = parse_created_at(raw["createdAt"])
        price_vat = raw.get("priceVAT")
        price_vat = None if price_vat in (None, "") else Decimal(str(price_vat))
    except (KeyError, TypeError, ValueError, InvalidOperation):
        return None
    if not code or not name or not unit or not area_name or not 1 <= month <= 12 or price < 0:
        return None
    return {
        "id": row_id, "code": code, "name": name, "unit": unit, "year": year,
        "month": month, "price": price, "price_vat": price_vat, "area": area,
        "area_name": area_name, "created_at": created_at,
        "store_name": f"สนค. ({area_name})",
        "period": f"{year:04d}-{month:02d}",
    }


def import_file(conn, path):
    cursor = conn.cursor()
    cursor.execute("SELECT product_id, type, curYear, curMonth FROM tpso_price")
    existing = set(cursor.fetchall())
    cursor.execute("SELECT product_name, product_id FROM master_product WHERE source = 'TPSO'")
    products = dict(cursor.fetchall())
    cursor.execute("SELECT product_id FROM master_product")
    product_ids = {r[0] for r in cursor.fetchall()}

    master_rows, tpso_rows = [], []
    rejected = skipped = 0
    for raw in read_rows(path):
        row = clean_row(raw)
        if row is None:
            rejected += 1
            continue
        product_id = products.get(row["name"])
        if product_id is None:  # a product not seen before
            product_id = row["id"] if row["id"] not in product_ids else max(product_ids) + 1
            products[row["name"]] = product_id
            product_ids.add(product_id)
            master_rows.append((product_id, "TPSO", row["code"], row["name"], row["unit"]))
        key = (product_id, row["area"], row["year"], row["month"])
        if key in existing:
            skipped += 1
            continue
        existing.add(key)
        tpso_rows.append((product_id, row["area"], row["area_name"], row["code"],
                          row["name"], row["unit"], row["month"], row["year"], row["price"],
                          row["price_vat"], row["created_at"]))

    cursor.executemany(
        "INSERT INTO master_product (product_id, source, commodity_code, product_name, unit)"
        " VALUES (%s, %s, %s, %s, %s)", master_rows)
    cursor.executemany(
        "INSERT INTO tpso_price (product_id, type, typeName, commodityCode, commodityNameTH,"
        " unitName, curMonth, curYear, priceCur, priceVAT, createdAt)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)", tpso_rows)
    cursor.close()
    return len(tpso_rows), skipped, rejected


def main(paths):
    if not paths:
        print(__doc__)
        return 1
    conn = get_connection()
    try:
        for path in paths:
            try:
                inserted, skipped, rejected = import_file(conn, path)
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            print(f"{path}: inserted {inserted}, already in database {skipped}, rejected {rejected}")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
