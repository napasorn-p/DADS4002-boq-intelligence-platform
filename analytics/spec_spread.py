"""Insight 4: how much the price differs between brands/models of the same product.

Compares TPSO central prices only within groups of the same product, size and package
(defined in GROUPS by name patterns), so the spread comes from brand or model, not size.
Groups with fewer than MIN_ITEMS products are left out.
"""

from db import query

MIN_ITEMS = 3

# (group name, SQL condition on commodityNameTH)
GROUPS = [
    ("สีทาภายใน 18.925 ลิตร", "n LIKE 'สี%%18.925 ลิตร%%' AND n LIKE '%%ภายใน%%'"),
    ("สีทาภายนอก 18.925 ลิตร", "n LIKE 'สี%%18.925 ลิตร%%' AND n LIKE '%%ภายนอก%%'"),
    ("ปูนฉาบ 50 กก.", "n LIKE 'ปูนซีเมนต์%%งานฉาบ%%50 กก.%%' AND n NOT LIKE '%%ก่อ%%'"),
    ("ปูนก่อ 50 กก.", "n LIKE 'ปูนซีเมนต์%%งานก่อ%%50 กก.%%' AND n NOT LIKE '%%ฉาบ%%'"),
    ("ปูนก่อและฉาบ 50 กก.", "n LIKE 'ปูนซีเมนต์%%ก่อ%%ฉาบ%%50 กก.%%'"),
    ("ปูนโครงสร้าง 50 กก.", "n LIKE 'ปูนซีเมนต์%%โครงสร้าง%%50 กก.%%'"),
    ("แผ่นยิปซั่ม 120x240 ซม. หนา 9 มม.", "n LIKE 'แผ่นยิปซั่ม%%120 x 240 ซม.%%หนา 9 มม.%%'"),
    ("กระเบื้องลอนคู่ 50x120 ซม.", "n LIKE 'กระเบื้องหลังคาลอนคู่%%50 x 120%%'"),
]


def run():
    case = " ".join(f"WHEN {condition} THEN '{name}'" for name, condition in GROUPS)
    rows = query(
        f"SELECT grp, unitName, COUNT(*) AS n, MIN(priceCur) AS low, ROUND(AVG(priceCur), 2) AS avg,"
        " MAX(priceCur) AS high, ROUND(MAX(priceCur) / MIN(priceCur), 2) AS ratio,"
        " ROUND(STDDEV_POP(priceCur) / AVG(priceCur) * 100, 1) AS cv,"
        " ROUND((AVG(priceCur) - MIN(priceCur)) / AVG(priceCur) * 100, 1) AS saving_pct"
        f" FROM (SELECT CASE {case} END AS grp, unitName, priceCur"
        "       FROM (SELECT commodityNameTH AS n, unitName, priceCur FROM tpso_price) p) g"
        f" WHERE grp IS NOT NULL GROUP BY grp, unitName HAVING COUNT(*) >= {MIN_ITEMS}"
        " ORDER BY ratio DESC")
    top = rows[0] if rows else None
    return {
        "columns": ["กลุ่มสินค้า (ขนาด/บรรจุเดียวกัน)", "หน่วย", "จำนวนรุ่น", "ถูกสุด", "เฉลี่ย",
                    "แพงสุด", "แพงสุด / ถูกสุด (เท่า)", "CV %", "ถูกสุดต่ำกว่าเฉลี่ย %"],
        "rows": [(r["grp"], r["unitName"], r["n"], r["low"], r["avg"], r["high"], r["ratio"],
                  r["cv"], r["saving_pct"]) for r in rows],
        "insight": (f"สินค้าขนาดเดียวกันราคาต่างกันมาก: {top['grp']} แพงสุดเป็น {top['ratio']} เท่า"
                    f"ของถูกสุด ({top['n']} รุ่น, CV {top['cv']}%); กลุ่มที่ต่างน้อยที่สุดคือ "
                    f"{rows[-1]['grp']} ({rows[-1]['ratio']} เท่า) ราคากลาง สนค. ต.ค. 2569"
                    if top else "ยังไม่มีกลุ่มที่มีสินค้าพอเทียบ"),
        "action": ("ระบุสเปกและเกรดให้ตรงงานใน BOQ แทนการระบุยี่ห้อแพงโดยไม่จำเป็น: เลือกรุ่นที่ถูกสุดซึ่งได้"
                   " มอก. เดียวกัน ประหยัดได้เทียบกับราคาเฉลี่ย "
                   + ", ".join(f"{r['grp']} {r['saving_pct']}%" for r in rows[:4])
                   + "; สีและปูนต่างกันตามเกรด/การใช้งาน ควรเทียบรุ่นที่ใช้งานแบบเดียวกัน"
                   if top else ""),
    }
