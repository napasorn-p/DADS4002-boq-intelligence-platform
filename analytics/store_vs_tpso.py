"""Insight 1: store prices compared with the TPSO central price (+VAT 7%).

Only items whose store unit equals the TPSO unit (no conversion; see unit_converted.py
for cement, steel and bricks). Every store price in the database is used.
"""

from analytics.common import (ALL, CENTRAL, VAT, categories, empty_chart, filter_sql,
                              store_color, stores, style_axes)
from db import query

THRESHOLDS = ["5", "10", "20"]  # % above the central price worth negotiating

PAIRS = """
    FROM material_prices_long r
    JOIN master_product t ON t.source = 'TPSO' AND t.item_id = r.item_id AND t.unit = r.unit
    WHERE r.price IS NOT NULL
"""


def filters():
    """Only stores and categories that have at least one item to compare."""
    found = query("SELECT r.store_name, r.category" + PAIRS)
    return [
        {"key": "store", "label": "ร้าน",
         "options": [ALL] + [s for s in stores() if any(f["store_name"] == s for f in found)]},
        {"key": "category", "label": "หมวด",
         "options": [ALL] + [c for c in categories() if any(f["category"] == c for f in found)]},
        {"key": "threshold", "label": "เกณฑ์ต่อรอง (%)", "options": THRESHOLDS, "default": "10"},
    ]


def run(store=ALL, category=ALL, threshold="10"):
    limit = float(threshold)
    where, params = filter_sql([("r.store_name", store), ("r.category", category)])
    rows = query(
        "SELECT r.item_id, r.store_name, r.item_name, r.unit, r.price AS store_price, r.note,"
        f" ROUND(t.price * {VAT}, 2) AS tpso_vat,"
        f" ROUND((r.price - t.price * {VAT}) / (t.price * {VAT}) * 100, 1) AS gap_pct"
        + PAIRS + where + " ORDER BY gap_pct DESC", params)
    by_store = query(
        "SELECT r.store_name, COUNT(*) AS n,"
        f" ROUND(AVG((r.price - t.price * {VAT}) / (t.price * {VAT}) * 100), 1) AS avg_gap"
        + PAIRS + where + " GROUP BY r.store_name ORDER BY avg_gap", params)
    over = [r for r in rows if r["gap_pct"] > limit]
    if rows:
        best, worst = by_store[0], by_store[-1]
        insight = (f"เทียบได้ {len(rows)} คู่ (หน่วยเดียวกัน) ร้านที่ถูกกว่าราคากลางมากที่สุดโดยเฉลี่ยคือ "
                   f"{best['store_name']} ({best['avg_gap']:+}%) ส่วน {worst['store_name']} เฉลี่ย "
                   f"{worst['avg_gap']:+}%; {len(over)} คู่แพงกว่าราคากลางเกิน {threshold}%")
        note = (f"แต่ละแถวคือสินค้า 1 รายการ จุดสีคือราคาแต่ละร้าน เทียบเป็น % กับราคากลาง สนค. +VAT "
                f"(เส้น 0) จุดขวาของเส้นประ = แพงกว่าราคากลางเกิน {threshold}% ควรต่อรองหรือซื้อร้านอื่น"
                + (f" เช่น {over[0]['item_name']} ที่ {over[0]['store_name']} "
                   f"({over[0]['gap_pct']:+}%)" if over else ""))
    else:
        insight, note = "ไม่มีรายการที่เทียบได้ตาม filter ที่เลือก", ""
    return {
        "columns": ["ร้าน", "รายการ", "หน่วย", "ราคาร้าน (รวม VAT)", "ราคากลาง สนค. +VAT",
                    "ส่วนต่าง %", "รายละเอียดราคาร้าน"],
        "rows": [(r["store_name"], r["item_name"], r["unit"], r["store_price"], r["tpso_vat"],
                  r["gap_pct"], r["note"] or "") for r in rows],
        "insight": insight,
        "note": note,
        "chart_data": {"rows": rows, "threshold": limit},
    }


def chart(result, fig):
    """Dot plot: one row per item, one dot per store, x = % above/below the central price."""
    rows, limit = result["chart_data"]["rows"], result["chart_data"]["threshold"]
    ax = fig.add_subplot(111)
    if not rows:
        return empty_chart(ax)
    items = list(dict.fromkeys(r["item_name"] for r in sorted(rows, key=lambda r: r["item_id"])))
    fig.set_size_inches(10, max(3.2, 0.42 * len(items) + 1.4))
    y = {name: i for i, name in enumerate(reversed(items))}
    for store in [s for s in stores() if any(r["store_name"] == s for r in rows)]:
        mine = [r for r in rows if r["store_name"] == store]
        ax.scatter([float(r["gap_pct"]) for r in mine], [y[r["item_name"]] for r in mine],
                   s=64, color=store_color(store), edgecolors="white", linewidths=2,
                   label=store, zorder=3)
    ax.axvline(0, color=CENTRAL, linewidth=1.5, zorder=2)
    ax.axvline(limit, color="#C2410C", linewidth=1, linestyle="--", zorder=2)
    ax.text(limit, -0.55, f" เกณฑ์ +{limit:g}%", color="#C2410C", fontsize=9, va="bottom")
    ax.set_yticks(list(y.values()), [name[:42] for name in y])
    ax.set_ylim(-0.6, len(items) - 0.1)
    ax.set_xlabel("% เทียบราคากลาง สนค. +VAT  (ติดลบ = ร้านถูกกว่า)")
    style_axes(ax)
    ax.grid(False, axis="y")
    ax.legend(fontsize=9, frameon=False, ncol=6, loc="lower left", bbox_to_anchor=(0, 1.01))
