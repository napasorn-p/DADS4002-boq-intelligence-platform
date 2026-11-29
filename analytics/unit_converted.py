"""Insight 2: cement, steel and bricks compared after converting units.

TPSO prices these per ton, per m2 or per bag of 100, stores per bag, bar or piece.
CONVERSIONS gives how many TPSO units one store unit is; the price comparison itself
is done in SQL. Only prices read from the stores' web pages (no estimates).
"""

from db import query

VAT = 1.07

# item_id -> (TPSO units in one store unit, where the number comes from)
CONVERSIONS = {
    2: (0.05, "ถุง 50 กก. = 0.05 ตัน"),
    11: (0.05, "ถุง 50 กก. = 0.05 ตัน"),
    4: (0.00499, "SR24 9 มม. 0.499 กก./ม. (มอก. 20-2559) x 10 ม. = 4.99 กก."),
    5: (0.00888, "SD40 12 มม. 0.888 กก./ม. (มอก. 24-2559) x 10 ม. = 8.88 กก."),
    8: (0.12, "ก้อน 20 x 60 ซม. = 0.12 ตร.ม."),
}
# Not converted: อิฐมอญ (item 9). TPSO prices a solid GIANT brick, the store a different
# 2-hole brick from a price range, so the two are not the same product.


def run():
    conv = " UNION ALL ".join(f"SELECT {item} AS item_id, {factor} AS factor"
                              for item, (factor, _) in CONVERSIONS.items())
    rows = query(
        f"WITH conv AS ({conv})"
        " SELECT r.item_id, r.store_name, r.item_name, r.unit, r.price AS store_price, r.note,"
        " t.unit AS tpso_unit,"
        f" ROUND(t.price * {VAT} * c.factor, 2) AS tpso_per_unit,"
        f" ROUND((r.price - t.price * {VAT} * c.factor) / (t.price * {VAT} * c.factor) * 100, 1)"
        " AS gap_pct"
        " FROM conv c"
        " JOIN master_product t ON t.source = 'TPSO' AND t.item_id = c.item_id"
        " JOIN material_prices_long r ON r.item_id = c.item_id"
        " WHERE r.price IS NOT NULL AND NOT (r.price_basis <=> 'estimate')"
        " ORDER BY r.item_id, gap_pct")
    cheaper = [r for r in rows if r["gap_pct"] < 0]
    dearer = sorted((r for r in rows if r["gap_pct"] > 0), key=lambda r: -r["gap_pct"])
    best = {}
    for r in rows:  # cheapest store per item (rows are ordered by gap within each item)
        best.setdefault(r["item_name"], r)
    return {
        "columns": ["รายการ", "ร้าน", "หน่วยร้าน", "ราคาร้าน", "ราคากลาง +VAT ต่อหน่วยร้าน",
                    "ส่วนต่าง %", "ที่มาของการแปลงหน่วย", "รายละเอียดราคาร้าน"],
        "rows": [(r["item_name"], r["store_name"], r["unit"], r["store_price"],
                  r["tpso_per_unit"], r["gap_pct"], CONVERSIONS[r["item_id"]][1], r["note"] or "")
                 for r in rows],
        "insight": (f"แปลงหน่วยแล้ว {len(cheaper)} จาก {len(rows)} ราคาร้านถูกกว่าราคากลาง สนค. +VAT"
                    + (f"; แพงกว่ามากที่สุดคือ {dearer[0]['item_name']} ที่ {dearer[0]['store_name']}"
                       f" (+{dearer[0]['gap_pct']}%)" if dearer else "")),
        "action": "ก่อนสั่งวัสดุโครงสร้างปริมาณมาก ให้เทียบราคาต่อหน่วยเดียวกันก่อน ร้านที่ถูกที่สุด: "
                  + ", ".join(f"{name} → {r['store_name']} ({r['gap_pct']}%)"
                              for name, r in best.items()),
    }
