"""Insight 1: store prices compared with the TPSO central price (+VAT 7%).

Only items whose store unit equals the TPSO unit (no conversion; see unit_converted.py
for cement, steel and bricks) and only prices read from the stores' web pages
(price_basis 'estimate' is left out).
"""

from db import query

VAT = 1.07
NEGOTIATE_ABOVE = 10  # % above the central price that is worth negotiating

PAIRS = """
    FROM material_prices_long r
    JOIN master_product t ON t.source = 'TPSO' AND t.item_id = r.item_id AND t.unit = r.unit
    WHERE r.price IS NOT NULL AND NOT (r.price_basis <=> 'estimate')
"""


def run():
    rows = query(
        "SELECT r.store_name, r.item_name, r.unit, r.price AS store_price, r.note,"
        f" ROUND(t.price * {VAT}, 2) AS tpso_vat,"
        f" ROUND((r.price - t.price * {VAT}) / (t.price * {VAT}) * 100, 1) AS gap_pct"
        + PAIRS + " ORDER BY gap_pct DESC")
    stores = query(
        "SELECT r.store_name, COUNT(*) AS n,"
        f" ROUND(AVG((r.price - t.price * {VAT}) / (t.price * {VAT}) * 100), 1) AS avg_gap,"
        f" SUM((r.price - t.price * {VAT}) / (t.price * {VAT}) * 100 > {NEGOTIATE_ABOVE}) AS over_limit"
        + PAIRS + " GROUP BY r.store_name ORDER BY avg_gap")
    summary = "; ".join(
        f"{s['store_name']} {'ถูกกว่า' if s['avg_gap'] < 0 else 'แพงกว่า'}ราคากลาง"
        f"เฉลี่ย {abs(s['avg_gap'])}% ({s['n']} รายการ)" for s in stores)
    over = [r for r in rows if r["gap_pct"] > NEGOTIATE_ABOVE]
    action = (f"ใช้ราคากลาง สนค. +VAT เป็นเพดานต่อรอง: รายการที่ร้านแพงกว่าราคากลางเกิน "
              f"{NEGOTIATE_ABOVE}% ควรต่อรองหรือซื้อร้านอื่น")
    action += (": " + ", ".join(f"{r['item_name']} ที่ {r['store_name']} (+{r['gap_pct']}%)"
                                 for r in over)) if over else " (ตอนนี้ไม่มีรายการที่เกินเกณฑ์)"
    return {
        "columns": ["ร้าน", "รายการ", "หน่วย", "ราคาร้าน (รวม VAT)", "ราคากลาง สนค. +VAT",
                    "ส่วนต่าง %", "รายละเอียดราคาร้าน"],
        "rows": [(r["store_name"], r["item_name"], r["unit"], r["store_price"], r["tpso_vat"],
                  r["gap_pct"], r["note"] or "") for r in rows],
        "insight": (f"{summary} เทียบได้ {len(rows)} คู่ (หน่วยเดียวกัน, เฉพาะราคาจากหน้าเว็บร้าน "
                    "ไม่รวมราคาประเมิน) ส่วนต่างบางรายการมาจากยี่ห้อ/สี/รุ่นที่ต่างกัน ดูคอลัมน์รายละเอียด"
                    "ราคาร้าน" if rows else "ยังไม่มีรายการที่เทียบได้"),
        "action": action,
    }
