"""Insight 3: which store sells the most of the 37 BOQ items (one-stop shop).

Counts the availability recorded for each store; only stores whose prices were read
from their web pages (estimated stores are left out).
"""

from db import query


def run():
    rows = query(
        "SELECT store_name, COUNT(*) AS items,"
        " SUM(price IS NOT NULL) AS priced,"
        " SUM(availability IN ('not_sold', 'not_found')) AS not_sold,"
        " SUM(availability = 'quote_only') AS quote_only,"
        " ROUND(SUM(price IS NOT NULL) / COUNT(*) * 100) AS coverage_pct"
        " FROM material_prices_long WHERE NOT (price_basis <=> 'estimate')"
        " GROUP BY store_name ORDER BY coverage_pct DESC")
    missing = query(
        "SELECT item_name FROM material_prices_long WHERE NOT (price_basis <=> 'estimate')"
        " GROUP BY item_id, item_name HAVING SUM(price IS NOT NULL) = 0 ORDER BY item_id")
    names = ", ".join(m["item_name"] for m in missing)
    top = rows[0] if rows else None
    return {
        "columns": ["ร้าน", "รายการทั้งหมด", "มีราคา", "ไม่ขาย / ไม่พบ", "ต้องขอใบเสนอราคา",
                    "ครอบคลุม %"],
        "rows": [(r["store_name"], r["items"], r["priced"], r["not_sold"], r["quote_only"],
                  r["coverage_pct"]) for r in rows],
        "insight": (f"{top['store_name']} มีราคาครบที่สุด {top['priced']}/{top['items']} รายการ "
                    f"({top['coverage_pct']}%); {len(missing)} รายการไม่มีราคาจากร้านใดเลย: {names}"
                    if top else "ยังไม่มีข้อมูลร้านค้า"),
        "action": (f"ซื้อวัสดุทั่วไปที่ {top['store_name']} ร้านเดียวเพื่อลดค่าขนส่งและเวลา; "
                   "รายการที่ไม่มีขาย (วัสดุหนัก เช่น คอนกรีต ทราย หิน เสาเข็ม) ให้ขอราคาจากโรงงาน/"
                   "ร้านวัสดุโดยตรง และใช้ราคากลาง สนค. ตั้งงบไว้ก่อน" if top else ""),
    }
