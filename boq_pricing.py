"""Prices for BOQ lines: cheapest store per line, and the analysis summary.

Read-only: this module only reads master_product and user_input_line.
Used by app_gui.py (tabs "กรอกข้อมูล" and "ผลวิเคราะห์").

How a line gets its price (the cheapest one wins):
  1. Store prices (source RETAIL). A line linked to a store product is compared with
     every store's price for the same item_id. A line linked to a TPSO product is
     compared with store products that have the same commodity_code. A store price
     counts only when its unit is the line's unit.
  2. Otherwise, a line linked to a TPSO product uses the TPSO price + VAT 7%.
  3. Otherwise, the unit price the user typed (for example from a CSV file).
"""

from decimal import Decimal

from db import query

VAT = Decimal("1.07")
CENT = Decimal("0.01")
TPSO_LABEL = "ราคากลาง สนค."
TYPED_LABEL = "ราคาที่กรอก"
NO_CATEGORY = "อื่น ๆ"
AVAILABILITY_TH = {"not_sold": "ร้านนี้ไม่ขาย", "quote_only": "ต้องขอใบเสนอราคา",
                   "not_found": "ไม่พบสินค้า"}


def with_vat(price):
    return None if price is None else (Decimal(price) * VAT).quantize(CENT)


# ---------- lookups ----------

def stores():
    """Store names that have retail prices, in the order they were loaded."""
    rows = query("SELECT store_name FROM master_product WHERE source = 'RETAIL'"
                 " GROUP BY store_name ORDER BY MIN(id)")
    return [row["store_name"] for row in rows]


def source_info():
    """What the price data covers, for the status line."""
    tpso = query("SELECT MAX(price_period) AS period, COUNT(*) AS n FROM master_product"
                 " WHERE source = 'TPSO'")[0]
    retail = query("SELECT COUNT(DISTINCT store_name) AS stores, MAX(retrieved_date) AS retrieved"
                   " FROM master_product WHERE source = 'RETAIL'")[0]
    return {"tpso_period": tpso["period"], "tpso_count": tpso["n"],
            "store_count": retail["stores"], "retrieved": retail["retrieved"]}


def search_materials(text, limit=8):
    """Priced products whose name contains text, cheapest first.

    Returns (rows, more): rows has at most `limit` items; more is True when there are
    further matches (the user should type a longer word).
    """
    text = (text or "").strip()
    if not text:
        return [], False
    rows = query(
        "SELECT id, source, store_name, item_id, category, product_name, unit, price"
        " FROM master_product WHERE product_name LIKE %s AND price IS NOT NULL"
        " ORDER BY price, id LIMIT %s", (f"%{text}%", int(limit) + 1))
    return rows[:limit], len(rows) > limit


# ---------- pricing ----------

def priced_lines(batch_id, store_names=None):
    """All lines of a batch with per-store prices, the chosen price and the line total."""
    lines = query(
        "SELECT l.line_id, l.line_no, l.item_name, l.unit, l.quantity, l.unit_price, l.note,"
        " l.product_id, p.source, p.store_name, p.item_id, p.commodity_code, p.category,"
        " p.unit AS product_unit"
        " FROM user_input_line l LEFT JOIN master_product p ON p.id = l.product_id"
        " WHERE l.batch_id = %s ORDER BY l.line_no", (batch_id,))
    if store_names is None:
        store_names = stores()
    item_ids = sorted({l["item_id"] for l in lines if l["source"] == "RETAIL" and l["item_id"]})
    codes = sorted({l["commodity_code"] for l in lines if l["commodity_code"]})
    retail = _retail_rows(item_ids, codes)
    tpso = _tpso_rows(codes)
    result = []
    for line in lines:
        if line["source"] == "RETAIL" and line["item_id"]:
            candidates = [r for r in retail if r["item_id"] == line["item_id"]]
        elif line["source"] == "TPSO" and line["commodity_code"]:
            candidates = [r for r in retail if r["commodity_code"] == line["commodity_code"]
                          and r["unit"] == line["unit"]]
        else:
            candidates = []
        result.append(price_line(line, candidates, tpso.get(line["commodity_code"]), store_names))
    return result


def price_line(line, retail_rows, tpso_row, store_names):
    """Work out one line's prices. Pure function (no database), so it is easy to test.

    line: a row of priced_lines' query. retail_rows: RETAIL master_product rows that
    may match it. tpso_row: the TPSO row for its commodity_code, or None.
    """
    unit = line["unit"]
    per_store = []
    for store in store_names:
        rows = [r for r in retail_rows if r["store_name"] == store]
        priced = [r for r in rows if r["price"] is not None]
        row = min(priced, key=lambda r: r["price"]) if priced else (rows[0] if rows else None)
        entry = {"store": store, "price": None, "status": "", "note": ""}
        if row is None:
            entry["status"] = "ไม่มีข้อมูลจากร้านนี้"
        elif row["price"] is None:
            entry["status"] = AVAILABILITY_TH.get(row["availability"], row["availability"] or "")
            entry["note"] = row["note"] or ""
        elif row["unit"] != unit:
            entry["status"] = f"ราคาเป็นหน่วย {row['unit']} ไม่ตรงกับรายการ"
        else:
            entry["price"] = row["price"]
            entry["note"] = row["note"] or ""
        per_store.append(entry)

    tpso = None
    if tpso_row and tpso_row["price"] is not None:
        tpso = {"price": tpso_row["price"], "price_vat": with_vat(tpso_row["price"]),
                "unit": tpso_row["unit"], "name": tpso_row["product_name"],
                "period": tpso_row["price_period"]}

    comparable = [s for s in per_store if s["price"] is not None]
    best = None
    if comparable:
        cheapest = min(comparable, key=lambda s: s["price"])
        best = {"kind": "store", "label": cheapest["store"], "price": cheapest["price"]}
    elif line["source"] == "TPSO" and tpso and tpso["unit"] == unit:
        best = {"kind": "tpso", "label": TPSO_LABEL, "price": tpso["price_vat"]}
    elif line["unit_price"] is not None:
        best = {"kind": "typed", "label": TYPED_LABEL, "price": line["unit_price"]}

    quantity = Decimal(line["quantity"])
    return {
        "line_id": line["line_id"], "line_no": line["line_no"], "item_name": line["item_name"],
        "unit": unit, "quantity": quantity, "unit_price": line["unit_price"],
        "note": line["note"], "product_id": line["product_id"], "source": line["source"],
        "item_id": line["item_id"], "category": line["category"] or NO_CATEGORY,
        "stores": per_store, "store_count_priced": len(comparable), "tpso": tpso, "best": best,
        "total": (best["price"] * quantity).quantize(CENT) if best else None,
    }


def summarize(lines, store_names):
    """Numbers for the analysis tab, from priced_lines' result."""
    priced = [l for l in lines if l["best"]]
    total = sum((l["total"] for l in priced), Decimal("0"))
    multi = [l for l in lines if l["store_count_priced"] >= 2]
    wins = {store: 0 for store in store_names}
    for line in multi:
        wins[line["best"]["label"]] += 1
    store_stats = []
    for store in store_names:
        amount, count = Decimal("0"), 0
        for line in multi:
            price = _store_price(line, store)
            if price is not None:
                amount += price * line["quantity"]
                count += 1
        store_stats.append({"store": store, "total": amount.quantize(CENT), "count": count,
                            "complete": bool(multi) and count == len(multi)})
    categories = {}
    for line in priced:
        categories[line["category"]] = categories.get(line["category"], Decimal("0")) + line["total"]
    return {
        "count": len(lines), "priced": len(priced), "total": total,
        "multi": len(multi), "wins": wins, "store_stats": store_stats,
        "complete_stores": sorted((s for s in store_stats if s["complete"]),
                                  key=lambda s: s["total"]),
        "categories": sorted(categories.items(), key=lambda kv: kv[1], reverse=True),
    }


# ---------- helpers ----------

def _store_price(line, store):
    for entry in line["stores"]:
        if entry["store"] == store:
            return entry["price"]
    return None


def _placeholders(values):
    return ", ".join(["%s"] * len(values))


def _retail_rows(item_ids, codes):
    conditions, params = [], []
    if item_ids:
        conditions.append(f"item_id IN ({_placeholders(item_ids)})")
        params += item_ids
    if codes:
        conditions.append(f"commodity_code IN ({_placeholders(codes)})")
        params += codes
    if not conditions:
        return []
    return query(
        "SELECT id, store_name, item_id, commodity_code, unit, price, availability, note"
        " FROM master_product WHERE source = 'RETAIL' AND (" + " OR ".join(conditions) + ")"
        " ORDER BY id", tuple(params))


def _tpso_rows(codes):
    if not codes:
        return {}
    rows = query(
        "SELECT commodity_code, product_name, unit, price, price_period FROM master_product"
        f" WHERE source = 'TPSO' AND commodity_code IN ({_placeholders(codes)})"
        " ORDER BY price_period", tuple(codes))
    return {row["commodity_code"]: row for row in rows}  # latest period wins
