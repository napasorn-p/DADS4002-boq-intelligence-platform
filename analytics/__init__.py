"""Insight reports, shown in the "Insight" tab of the program (python main.py).

Each team member writes at least one report (one insight each, see the course brief):

1. Make a new file in this folder, e.g. analytics/price_gap.py:

       from db import query

       def run():
           rows = query("SELECT ... FROM master_product ... GROUP BY ...")   # SQL does the analysis
           return {
               "columns": ["ร้าน", "จำนวนรายการ", "ราคาเฉลี่ย"],
               "rows": [(r["store_name"], r["n"], r["avg_price"]) for r in rows],
               "insight": "สิ่งที่พบจากตารางนี้ (เขียนจากตัวเลขจริง)",
               "action": "สิ่งที่ผู้ใช้ควรทำต่อ (action plan)",
           }

2. Register it below by adding ONE line (edit only your own line):

       from analytics import price_gap
       REPORTS = [
           ...,
           {"title": "ชื่อรายงาน", "owner": "ชื่อเจ้าของ", "run": price_gap.run},
       ]

The insight and action text may be built from the query result (f-strings), so they stay
true when the data changes. Do the analysis in SQL; Python only formats the result.
"""

from analytics import spec_spread, store_coverage, store_vs_tpso, unit_converted

# Fill in "owner" with the member who presents and explains each report.
REPORTS = [
    {"title": "1. ราคาร้านค้าเทียบราคากลาง สนค.", "owner": "", "run": store_vs_tpso.run},
    {"title": "2. ปูน เหล็ก อิฐ: เทียบหลังแปลงหน่วย", "owner": "", "run": unit_converted.run},
    {"title": "3. ร้านไหนมีของครบที่สุด", "owner": "", "run": store_coverage.run},
    {"title": "4. ส่วนต่างราคาระหว่างยี่ห้อ/รุ่น ขนาดเดียวกัน", "owner": "", "run": spec_spread.run},
]


def run_report(report):
    """Run one registered report and check what it returns.

    Returns a dict with columns (list of str), rows (list of tuples, one value per
    column), insight (str) and action (str). Raises ValueError if the report breaks
    that shape, so its owner sees what to fix.
    """
    result = report["run"]()
    title = report.get("title", "?")
    if not isinstance(result, dict):
        raise ValueError(f"รายงาน '{title}' ต้องคืนค่าเป็น dict")
    columns = list(result.get("columns") or [])
    rows = [tuple(row) for row in (result.get("rows") or [])]
    if not columns:
        raise ValueError(f"รายงาน '{title}' ไม่มี columns")
    for number, row in enumerate(rows, start=1):
        if len(row) != len(columns):
            raise ValueError(f"รายงาน '{title}' แถว {number} มี {len(row)} ค่า"
                             f" แต่มี {len(columns)} คอลัมน์")
    return {"columns": columns, "rows": rows,
            "insight": str(result.get("insight") or ""),
            "action": str(result.get("action") or "")}
