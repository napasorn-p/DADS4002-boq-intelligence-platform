"""Insight 3: which store sells the most of the 37 BOQ items (one-stop shop).

Counts the availability recorded for each store, for every store in the database.
"""

from analytics.common import (ALL, MATERIALS, MUTED, categories, empty_chart, filter_sql,
                              material_sql, stores, style_axes)
from db import query

PARTS = (("priced", "มีราคา", "#0F766E"), ("not_sold", "ไม่ขาย / ไม่พบ", "#CBD2DC"),
         ("quote_only", "ต้องขอใบเสนอราคา", "#F2A600"))


def filters():
    return [
        {"key": "category", "label": "หมวด", "options": [ALL] + categories()},
        {"key": "material", "label": "กลุ่มวัสดุ", "options": [ALL] + list(MATERIALS)},
        {"key": "store", "label": "ร้าน", "options": [ALL] + stores()},
    ]


def run(category=ALL, material=ALL, store=ALL):
    where, params = filter_sql([("category", category), ("store_name", store)])
    where += material_sql(material)
    rows = query(
        "SELECT store_name, COUNT(*) AS items,"
        " SUM(price IS NOT NULL) AS priced,"
        " SUM(price IS NULL AND availability IN ('not_sold', 'not_found')) AS not_sold,"
        " SUM(price IS NULL AND availability = 'quote_only') AS quote_only,"
        " ROUND(SUM(price IS NOT NULL) / COUNT(*) * 100) AS coverage_pct"
        " FROM material_prices_long WHERE 1 = 1" + where +
        " GROUP BY store_name ORDER BY coverage_pct DESC, MIN(id)", params)
    missing = query(
        "SELECT item_name FROM material_prices_long WHERE 1 = 1" + where +
        " GROUP BY item_id, item_name HAVING SUM(price IS NOT NULL) = 0 ORDER BY item_id", params)
    # each material counted, with the stores that have no price for it
    items = query(
        "SELECT item_name, GROUP_CONCAT(CASE WHEN price IS NULL THEN store_name END"
        " ORDER BY id SEPARATOR ', ') AS without"
        " FROM material_prices_long WHERE 1 = 1" + where +
        " GROUP BY item_id, item_name ORDER BY item_id", params)
    top = rows[0] if rows else None
    if top:
        full = [r["store_name"] for r in rows if r["coverage_pct"] == top["coverage_pct"]]
        insight = (f"{', '.join(full)} มีราคาครบที่สุด {top['priced']}/{top['items']} รายการ "
                   f"({top['coverage_pct']}%); ร้านที่มีน้อยที่สุดคือ {rows[-1]['store_name']} "
                   f"({rows[-1]['coverage_pct']}%)"
                   + (f"; {len(missing)} รายการไม่มีราคาจากร้านใดเลย: "
                      + ", ".join(m["item_name"] for m in missing) if missing
                      else "; ทุกรายการมีราคาอย่างน้อย 1 ร้าน"))
        note = ("แท่งยาวเท่ากันทุกร้าน (จำนวนรายการในหมวดที่เลือก) สีเขียวคือรายการที่ร้านมีราคา "
                "สีเทาคือไม่ขาย/ไม่พบ สีเหลืองคือต้องขอใบเสนอราคา ร้านที่เขียวเต็มแท่งซื้อครบได้ในร้านเดียว")
    else:
        insight, note = "ไม่มีข้อมูลตาม filter ที่เลือก", ""
    return {
        "columns": ["ร้าน", "รายการทั้งหมด", "มีราคา", "ไม่ขาย / ไม่พบ", "ต้องขอใบเสนอราคา",
                    "ครอบคลุม %"],
        "rows": [(r["store_name"], r["items"], r["priced"], r["not_sold"], r["quote_only"],
                  r["coverage_pct"]) for r in rows],
        "insight": insight,
        "note": note,
        "items": (f"{len(items)} รายการ\n" + "\n".join(
            "• " + r["item_name"] + (f"  (ไม่มีที่ {r['without']})" if r["without"] else "")
            for r in items)) if items else "",
        "chart_data": {"rows": rows},
    }


def chart(result, fig):
    """Stacked horizontal bars per store: priced / not sold / quote only."""
    rows = result["chart_data"]["rows"]
    ax = fig.add_subplot(111)
    if not rows:
        return empty_chart(ax)
    fig.set_size_inches(10, max(2.6, 0.55 * len(rows) + 1.3))
    names = [r["store_name"] for r in reversed(rows)]
    left = [0] * len(rows)
    for key, text, color in PARTS:
        values = [int(r[key]) for r in reversed(rows)]
        ax.barh(names, values, left=left, color=color, edgecolor="white", linewidth=2,
                height=0.6, label=text)
        left = [a + b for a, b in zip(left, values)]
    for y, r in enumerate(reversed(rows)):
        ax.text(int(r["items"]) + 0.3, y, f"{r['coverage_pct']}%", va="center", fontsize=9,
                color=MUTED)
    ax.set_xlim(0, max(int(r["items"]) for r in rows) * 1.12)
    ax.set_xlabel("จำนวนรายการ")
    style_axes(ax)
    ax.grid(False, axis="y")
    ax.legend(fontsize=9, frameon=False, ncol=6, loc="lower left", bbox_to_anchor=(0, 1.01))
