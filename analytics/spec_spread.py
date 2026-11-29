"""Insight 4: how much the price differs between brands/models of the same product.

Compares TPSO central prices only within groups of the same product, size and package
(defined in GROUPS by name patterns), so the spread comes from brand or model, not size.
Groups with fewer than MIN_ITEMS products are left out.
"""

from analytics.common import ALL, CENTRAL, empty_chart, style_axes
from db import query

MIN_ITEMS = 3
SCALES = ["เท่าของรุ่นถูกสุด", "บาท"]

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


def _grouped():
    """SQL of every TPSO product that falls in a group: grp, name, unitName, priceCur."""
    case = " ".join(f"WHEN {condition} THEN '{name}'" for name, condition in GROUPS)
    return (f"SELECT * FROM (SELECT CASE {case} END AS grp, n, unitName, priceCur"
            " FROM (SELECT commodityNameTH AS n, unitName, priceCur FROM tpso_price) p) g"
            " WHERE grp IS NOT NULL")


def filters():
    return [
        {"key": "group", "label": "กลุ่มสินค้า", "options": [ALL] + [r["grp"] for r in query(
            f"SELECT grp FROM ({_grouped()}) x GROUP BY grp HAVING COUNT(*) >= {MIN_ITEMS}"
            " ORDER BY MAX(priceCur) / MIN(priceCur) DESC")]},
        {"key": "scale", "label": "แกนกราฟ", "options": SCALES},
    ]


def run(group=ALL, scale=SCALES[0]):
    pick = f" AND (%s = '{ALL}' OR grp = %s)"
    rows = query(
        "SELECT grp, unitName, COUNT(*) AS n, MIN(priceCur) AS low, ROUND(AVG(priceCur), 2) AS avg,"
        " MAX(priceCur) AS high, ROUND(MAX(priceCur) / MIN(priceCur), 2) AS ratio,"
        " ROUND(STDDEV_POP(priceCur) / AVG(priceCur) * 100, 1) AS cv,"
        " ROUND((AVG(priceCur) - MIN(priceCur)) / AVG(priceCur) * 100, 1) AS saving_pct"
        f" FROM ({_grouped()}) x WHERE 1 = 1{pick}"
        f" GROUP BY grp, unitName HAVING COUNT(*) >= {MIN_ITEMS} ORDER BY ratio DESC",
        [group, group])
    keep = [r["grp"] for r in rows]
    points = [p for p in query(f"SELECT grp, n, priceCur FROM ({_grouped()}) x WHERE 1 = 1{pick}",
                               [group, group]) if p["grp"] in keep]
    top = rows[0] if rows else None
    ratio = scale == SCALES[0]
    return {
        "columns": ["กลุ่มสินค้า (ขนาด/บรรจุเดียวกัน)", "หน่วย", "จำนวนรุ่น", "ถูกสุด", "เฉลี่ย",
                    "แพงสุด", "แพงสุด / ถูกสุด (เท่า)", "CV %", "ถูกสุดต่ำกว่าเฉลี่ย %"],
        "rows": [(r["grp"], r["unitName"], r["n"], r["low"], r["avg"], r["high"], r["ratio"],
                  r["cv"], r["saving_pct"]) for r in rows],
        "insight": (f"สินค้าขนาดเดียวกันราคาต่างกันมาก: {top['grp']} แพงสุดเป็น {top['ratio']} เท่า"
                    f"ของถูกสุด ({top['n']} รุ่น) เลือกรุ่นถูกสุดประหยัดกว่าราคาเฉลี่ย {top['saving_pct']}%"
                    + (f"; กลุ่มที่ต่างน้อยที่สุดคือ {rows[-1]['grp']} ({rows[-1]['ratio']} เท่า)"
                       if len(rows) > 1 else "") + " (ราคากลาง สนค. ต.ค. 2569)"
                    if top else "ไม่มีกลุ่มที่มีสินค้าพอเทียบตาม filter ที่เลือก"),
        "note": (("1 จุด = ราคากลางของ 1 ยี่ห้อ/รุ่น "
                  + ("แกนนอนคือราคาเป็นกี่เท่าของรุ่นที่ถูกสุดในกลุ่ม (1 = ถูกสุด) "
                     if ratio else "แกนนอนคือราคาเป็นบาท ")
                  + "จุดยิ่งกระจายไกล ยิ่งควรระบุสเปกให้ชัดแทนการระบุยี่ห้อแพง")
                 if top else ""),
        "chart_data": {"groups": keep, "points": points, "ratio": ratio},
    }


def chart(result, fig):
    """Strip plot: one row per group, one dot per brand/model."""
    data = result["chart_data"]
    ax = fig.add_subplot(111)
    if not data["groups"]:
        return empty_chart(ax)
    fig.set_size_inches(10, max(2.6, 0.5 * len(data["groups"]) + 1.3))
    for y, group in enumerate(reversed(data["groups"])):
        prices = [float(p["priceCur"]) for p in data["points"] if p["grp"] == group]
        low = min(prices)
        xs = [v / low for v in prices] if data["ratio"] else prices
        ax.plot([min(xs), max(xs)], [y, y], color=CENTRAL, linewidth=1.5, zorder=1)
        ax.scatter(xs, [y] * len(xs), s=56, color="#257DE0", alpha=0.75, edgecolors="white",
                   linewidths=2, zorder=2)
    ax.set_yticks(range(len(data["groups"])), list(reversed(data["groups"])))
    ax.set_xlabel("ราคาเป็นกี่เท่าของรุ่นที่ถูกสุด" if data["ratio"] else "ราคากลาง (บาท)")
    style_axes(ax)
    ax.grid(False, axis="y")
