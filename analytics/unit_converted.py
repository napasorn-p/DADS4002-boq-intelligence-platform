"""Insight 2: cement, steel and bricks compared after converting units.

TPSO prices these per ton, per m2 or per bag of 100, stores per bag, bar or piece.
CONVERSIONS gives how many TPSO units one store unit is; the price comparison itself
is done in SQL. Every store price in the database is used.
"""

from analytics.common import (ALL, CENTRAL, TEXT, VAT, empty_chart, store_color, stores,
                              style_axes)
from db import query

# item_id -> (material group, TPSO units in one store unit, where the number comes from)
CONVERSIONS = {
    2: ("ปูน", 0.05, "ถุง 50 กก. = 0.05 ตัน"),
    11: ("ปูน", 0.05, "ถุง 50 กก. = 0.05 ตัน"),
    4: ("เหล็ก", 0.00499, "SR24 9 มม. 0.499 กก./ม. (มอก. 20-2559) x 10 ม. = 4.99 กก."),
    5: ("เหล็ก", 0.00888, "SD40 12 มม. 0.888 กก./ม. (มอก. 24-2559) x 10 ม. = 8.88 กก."),
    8: ("อิฐมวลเบา", 0.12, "ก้อน 20 x 60 ซม. = 0.12 ตร.ม."),
}
GROUPS = list(dict.fromkeys(group for group, _, _ in CONVERSIONS.values()))
# Not converted: อิฐมอญ (item 9). TPSO prices a solid GIANT brick, the store a different
# 2-hole brick from a price range, so the two are not the same product.


def filters():
    return [
        {"key": "group", "label": "กลุ่มวัสดุ", "options": [ALL] + GROUPS},
        {"key": "store", "label": "ร้าน", "options": [ALL] + stores()},
    ]


def run(group=ALL, store=ALL):
    conv = " UNION ALL ".join(f"SELECT {item} AS item_id, '{grp}' AS grp, {factor} AS factor"
                              for item, (grp, factor, _) in CONVERSIONS.items())
    params = [group, group, store, store]
    rows = query(
        f"WITH conv AS ({conv})"
        " SELECT r.item_id, r.store_name, r.item_name, r.unit, r.price AS store_price, r.note,"
        f" ROUND(t.price * {VAT} * c.factor, 2) AS tpso_per_unit,"
        f" ROUND((r.price - t.price * {VAT} * c.factor) / (t.price * {VAT} * c.factor) * 100, 1)"
        " AS gap_pct"
        " FROM conv c"
        " JOIN master_product t ON t.source = 'TPSO' AND t.item_id = c.item_id"
        " JOIN material_prices_long r ON r.item_id = c.item_id"
        f" WHERE r.price IS NOT NULL AND (%s = '{ALL}' OR c.grp = %s)"
        f" AND (%s = '{ALL}' OR r.store_name = %s)"
        " ORDER BY r.item_id, gap_pct", params)
    cheaper = [r for r in rows if r["gap_pct"] < 0]
    best = {}
    for r in rows:  # cheapest store per item (rows are ordered by gap within each item)
        best.setdefault(r["item_name"], r)
    return {
        "columns": ["รายการ", "ร้าน", "หน่วยร้าน", "ราคาร้าน", "ราคากลาง สนค. +VAT ต่อถุง/เส้น/ก้อน",
                    "ส่วนต่าง %", "ที่มาของการคิดราคาต่อถุง/เส้น/ก้อน", "รายละเอียดราคาร้าน"],
        "rows": [(r["item_name"], r["store_name"], r["unit"], r["store_price"],
                  r["tpso_per_unit"], r["gap_pct"], CONVERSIONS[r["item_id"]][2], r["note"] or "")
                 for r in rows],
        "insight": (f"เทียบราคาต่อถุง/เส้น/ก้อน ร้านค้าถูกกว่าราคากลาง สนค. +VAT {len(cheaper)} จาก "
                    f"{len(rows)} ราคา; ร้านที่ถูกที่สุด: " + ", ".join(
                        f"{name.split(' (')[0]} → {r['store_name']} ({r['gap_pct']:+}%)"
                        for name, r in best.items())
                    if rows else "ไม่มีรายการตาม filter ที่เลือก"),
        "note": ("แท่งสีเทาคือราคากลาง สนค. +VAT คิดต่อถุง/เส้น/ก้อน เท่ากับที่ร้านขาย "
                 "แท่งสีคือราคาแต่ละร้าน แท่งสีที่ต่ำกว่าแท่งเทา = ร้านนั้นขายถูกกว่าราคากลาง"
                 if rows else ""),
        "chart_data": {"rows": rows},
    }


def _value_labels(ax, bars, values, crowded):
    """The price above each bar; turned sideways when the chart has many bars."""
    texts = [("" if v is None else f"{v:,.0f}" if v >= 100 else f"{v:,.1f}") for v in values]
    ax.bar_label(bars, texts, padding=2, fontsize=7 if crowded else 8, color=TEXT,
                 rotation=90 if crowded else 0)


def chart(result, fig):
    """Grouped bars per item: the converted central price, then each store's price."""
    rows = result["chart_data"]["rows"]
    ax = fig.add_subplot(111)
    if not rows:
        return empty_chart(ax)
    items = list(dict.fromkeys(r["item_name"] for r in rows))
    shops = [s for s in stores() if any(r["store_name"] == s for r in rows)]
    width = 0.8 / (len(shops) + 1)
    crowded = len(items) * (len(shops) + 1) > 14
    fig.set_size_inches(10, 4.2)
    central = [float(next(r["tpso_per_unit"] for r in rows if r["item_name"] == i)) for i in items]
    xs = range(len(items))
    bars = ax.bar([x - 0.4 + width / 2 for x in xs], central, width, color=CENTRAL,
                  edgecolor="white", linewidth=2, label="ราคากลาง สนค. +VAT")
    _value_labels(ax, bars, central, crowded)
    for k, shop in enumerate(shops, start=1):
        prices = {r["item_name"]: float(r["store_price"]) for r in rows if r["store_name"] == shop}
        values = [prices.get(i) for i in items]
        bars = ax.bar([x - 0.4 + width * (k + 0.5) for x in xs], [v or 0 for v in values], width,
                      color=store_color(shop), edgecolor="white", linewidth=2, label=shop)
        _value_labels(ax, bars, values, crowded)
    ax.margins(y=0.12)
    ax.set_xticks(list(xs), [i.split(" (")[0][:24] for i in items])
    ax.set_ylabel("บาท ต่อถุง/เส้น/ก้อน")
    style_axes(ax)
    ax.grid(False, axis="x")
    ax.legend(fontsize=9, frameon=False, ncol=3, loc="lower left", bbox_to_anchor=(0, 1.01))
