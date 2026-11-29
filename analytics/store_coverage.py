"""Insight 3: how much of the BOQ material list each store has price data for.

Everything on this screen (KPI cards, the per-store chart, the material matrix, the
insight and both exports) comes from one dataset built by dataset(): one cell per
material x store, so the numbers always agree with each other.

Status of a cell (from material_prices_long):
  PRICED        a price is recorded (price IS NOT NULL)
  RFQ_REQUIRED  no price, the store sells it on quotation only (availability 'quote_only')
  NOT_FOUND     no price for any other reason: availability 'not_sold' or 'not_found',
                or no record at all for that material and store. This means no price was
                found, not that the store certainly does not sell it.
"PRICED" means a price is in the database; it is not a stock check.
"""

from analytics.common import (ALL, MATERIALS, MUTED, TEXT, categories, empty_chart, filter_sql,
                              material_sql, stores, style_axes)
from db import query

PRICED, NOT_FOUND, RFQ = "PRICED", "NOT_FOUND", "RFQ_REQUIRED"
# status -> (label, symbol in the matrix, fill colour, text colour)
STATUS = {
    PRICED: ("มีราคา", "✓", "#11766E", "#FFFFFF"),
    NOT_FOUND: ("ไม่ขาย / ไม่พบ", "—", "#C9CFD9", "#1E293B"),
    RFQ: ("ต้องขอใบเสนอราคา", "RFQ", "#F0A500", "#1E293B"),
}
ORDER = (PRICED, NOT_FOUND, RFQ)
NOTE = "สถานะ \"มีราคา\" หมายถึงพบข้อมูลราคาในฐานข้อมูล ไม่ใช่การยืนยันว่ามีสินค้าในสต็อก"

# Matrix controls: which materials to list and in what order.
SHOW = {
    "วัสดุทั้งหมด": lambda m, n: True,
    "มีราคาครบทุกร้าน": lambda m, n: m["priced"] == n,
    "มีราคาไม่ครบทุกร้าน": lambda m, n: m["priced"] < n,
    "ต้องขอใบเสนอราคาอย่างน้อย 1 ร้าน": lambda m, n: m["rfq"] > 0,
    "ไม่พบราคาจากร้านใดเลย": lambda m, n: m["priced"] == 0,
}
SORT = {
    "ลำดับรายการ BOQ": lambda m: m["item_id"],
    "ชื่อวัสดุ ก–ฮ / A–Z": lambda m: m["item_name"],
    "พบราคาน้อย → มาก": lambda m: (m["priced"], m["item_id"]),
    "พบราคามาก → น้อย": lambda m: (-m["priced"], m["item_id"]),
    "หมวดวัสดุ": lambda m: (m["category_order"], m["item_id"]),
}


# The record kept for each material x store (see dataset()).
PICKED = ("SELECT id, item_id, store_name, price, availability, price_basis, note, retrieved_date,"
          " ROW_NUMBER() OVER (PARTITION BY item_id, store_name"
          " ORDER BY price IS NOT NULL DESC, retrieved_date DESC, id DESC) AS pick FROM {table}")


# ---------- filter choices ----------

def _item_categories():
    return {r["item_id"]: r["category"] for r in query(
        "SELECT item_id, MIN(category) AS category FROM material_prices_long GROUP BY item_id")}


def category_options(material=ALL):
    """Categories, only those that hold the chosen material group."""
    if material in (None, "", ALL):
        return [ALL] + categories()
    found = {category for item, category in _item_categories().items()
             if item in MATERIALS.get(material, ())}
    return [ALL] + [c for c in categories() if c in found]


def material_options(category=ALL):
    """Material groups, only those with items in the chosen category."""
    if category in (None, "", ALL):
        return [ALL] + list(MATERIALS)
    items = {item for item, cat in _item_categories().items() if cat == category}
    return [ALL] + [name for name, ids in MATERIALS.items() if items & set(ids)]


def filters():
    return [
        {"key": "category", "label": "หมวดวัสดุ", "options": category_options()},
        {"key": "material", "label": "กลุ่มวัสดุ", "options": material_options()},
        {"key": "store", "label": "ร้านค้า", "options": [ALL] + stores()},
    ]


# ---------- the dataset ----------

def _ratio(part, whole):
    """part / whole in %, or None when there is nothing to divide by."""
    return round(part / whole * 100) if whole else None


def dataset(category=ALL, material=ALL, store=ALL, search=""):
    """All numbers of the screen for one filter context.

    Grain: one cell per material (item_id) x store. If a material had several records
    for one store, the one kept is the priced one, then the latest retrieved_date,
    then the latest id (the table's unique key (item_id, store_name) means there is
    one record today, so this only guards the counts).
    """
    item_where, item_params = filter_sql([("category", category)])
    item_where += material_sql(material)
    search = (search or "").strip()
    if search:
        item_where += " AND item_name LIKE CONCAT('%%', %s, '%%')"
        item_params.append(search)
    store_where, store_params = filter_sql([("store_name", store)])
    cells = query(
        f"WITH picked AS ({PICKED.format(table='material_prices_long')}),"
        " items AS ("
        "  SELECT item_id, MIN(item_name) AS item_name, MIN(unit) AS unit,"
        "  MIN(category) AS category FROM material_prices_long WHERE 1 = 1" + item_where +
        "  GROUP BY item_id),"
        " shops AS ("
        "  SELECT store_name, MIN(id) AS first_id FROM material_prices_long WHERE 1 = 1"
        + store_where + " GROUP BY store_name)"
        " SELECT i.item_id, i.item_name, i.unit, i.category, s.store_name, p.price,"
        " p.availability, p.price_basis, p.note, p.retrieved_date,"
        " CASE WHEN p.price IS NOT NULL THEN 'PRICED'"
        "      WHEN p.availability = 'quote_only' THEN 'RFQ_REQUIRED'"
        "      ELSE 'NOT_FOUND' END AS status"
        " FROM items i CROSS JOIN shops s"
        " LEFT JOIN picked p ON p.item_id = i.item_id AND p.store_name = s.store_name"
        "  AND p.pick = 1"
        " ORDER BY i.item_id, s.first_id", item_params + store_params)

    shop_names = list(dict.fromkeys(c["store_name"] for c in cells))
    if not shop_names:  # no materials match: still list the stores in the filter
        shop_names = [s for s in stores() if store in (None, "", ALL) or s == store]
    data = build(cells, shop_names, categories())
    data["filters"] = {"category": category, "material": material, "store": store,
                       "search": search}
    return data


def build(cells, shop_names, category_names=()):
    """Counts of the screen from the cells (one per material x store, with status).

    A material without a cell for a store counts as NOT_FOUND there.
    """
    category_order = {c: i for i, c in enumerate(category_names)}
    materials = {}
    for cell in cells:
        m = materials.setdefault(cell["item_id"], {
            "item_id": cell["item_id"], "item_name": cell["item_name"], "unit": cell["unit"],
            "category": cell["category"], "category_order": category_order.get(cell["category"], 99),
            "cells": {}, "priced": 0, "rfq": 0})
        m["cells"][cell["store_name"]] = cell
        m["priced"] += cell["status"] == PRICED
        m["rfq"] += cell["status"] == RFQ
    materials = list(materials.values())
    missing = {"status": NOT_FOUND, "price": None, "availability": None}
    for m in materials:
        for shop in shop_names:
            m["cells"].setdefault(shop, dict(missing, store_name=shop))
        m["coverage"] = _ratio(m["priced"], len(shop_names))

    total = len(materials)
    summary = []
    for position, shop in enumerate(shop_names):
        counts = {status: sum(m["cells"][shop]["status"] == status for m in materials)
                  for status in ORDER}
        summary.append({"store": shop, "order": position, "total": total, **counts,
                        "coverage": _ratio(counts[PRICED], total)})
    # highest coverage first; equal coverage keeps the stores' fixed order
    summary.sort(key=lambda s: (-(s["coverage"] or 0), s["order"]))
    complete = [s["store"] for s in summary if total and s[PRICED] == total]
    unpriced = [m for m in materials if m["priced"] == 0]
    return {
        "stores": shop_names,
        "materials": materials,
        "summary": summary,
        "kpi": {"materials": total, "complete_stores": len(complete),
                "stores": len(shop_names), "unpriced": len(unpriced)},
        "complete": complete,
        "unpriced": unpriced,
    }


def matrix_rows(data, show="วัสดุทั้งหมด", sort="ลำดับรายการ BOQ"):
    """Materials of the matrix after the show / sort choices."""
    keep = SHOW.get(show, SHOW["วัสดุทั้งหมด"])
    rows = [m for m in data["materials"] if keep(m, len(data["stores"]))]
    return sorted(rows, key=SORT.get(sort, SORT["ลำดับรายการ BOQ"]))


def _names(items):
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return " ".join(items[:-1]) + " และ" + items[-1]


def insight(data):
    """A few short sentences for deciding where to price the BOQ; only what the data shows."""
    total, summary = data["kpi"]["materials"], data["summary"]
    if not total:
        return "ไม่พบวัสดุตามตัวกรองที่เลือก"
    parts = []
    if data["complete"]:
        parts.append(f"{_names(data['complete'])} มีข้อมูลราคาครบทั้ง {total} รายการ "
                     "นำไปเปรียบเทียบต้นทุนรวมต่อได้")
    elif len(summary) == 1:
        parts.append(f"{summary[0]['store']} มีข้อมูลราคา {summary[0][PRICED]}/{total} รายการ")
    else:
        best = summary[0]
        tied = [s["store"] for s in summary if s[PRICED] == best[PRICED]]
        parts.append(f"ยังไม่มีร้านที่มีข้อมูลราคาครบ; {_names(tied)} มีมากที่สุด "
                     f"{best[PRICED]}/{total} รายการ")
    most_rfq = max((s[RFQ] for s in summary), default=0)
    if most_rfq:
        rfq_shops = [s["store"] for s in summary if s[RFQ] == most_rfq]
        parts.append(f"{_names(rfq_shops)} มี {most_rfq} รายการที่ต้องขอใบเสนอราคา")
    if data["unpriced"]:
        where = "จากร้านใดเลย" if len(summary) > 1 else "จากร้านนี้"
        parts.append(f"{len(data['unpriced'])} รายการยังไม่พบราคา{where}")
    if len(data["stores"]) > 1:
        single = [m for m in data["materials"] if m["priced"] == 1]
        if single:
            parts.append(f"{len(single)} รายการพบราคาจากร้านเดียว")
    return " · ".join(parts)


def summary_table(data):
    columns = ["ร้าน", "วัสดุทั้งหมด", "มีราคา", "ไม่ขาย / ไม่พบ", "ต้องขอใบเสนอราคา",
               "ครอบคลุมราคา %"]
    rows = [(s["store"], s["total"], s[PRICED], s[NOT_FOUND], s[RFQ], s["coverage"])
            for s in data["summary"]]
    return columns, rows


def matrix_table(data, rows):
    """The matrix as CSV columns and rows: status (and price) per store."""
    shops = data["stores"]
    columns = (["ลำดับ", "ชื่อวัสดุ", "หน่วย", "หมวด"] + shops
               + ["ร้านที่พบราคา", "ครอบคลุมราคา %"])
    table = []
    for number, m in enumerate(rows, start=1):
        cells = []
        for shop in shops:
            cell = m["cells"][shop]
            text = STATUS[cell["status"]][0]
            if cell["status"] == PRICED:
                text += f" ({cell['price']:,.2f})"
            cells.append(text)
        table.append([number, m["item_name"], m["unit"], m["category"]] + cells
                     + [f"{m['priced']}/{len(shops)}", m["coverage"]])
    if rows:
        table.append(["", "รวม (มีราคา / วัสดุ)", "", ""]
                     + [f"{sum(r['cells'][s]['status'] == PRICED for r in rows)}/{len(rows)}"
                        for s in shops] + ["", ""])
    return columns, table


# ---------- the report contract (tests, CSV of the summary) ----------

def run(category=ALL, material=ALL, store=ALL, search=""):
    data = dataset(category, material, store, search)
    columns, rows = summary_table(data)
    return {"columns": columns, "rows": rows, "insight": insight(data), "note": NOTE,
            "chart_data": data}


def chart(result, fig):
    draw_store_chart(fig, result["chart_data"])


# ---------- charts (matplotlib, no window needed) ----------

def draw_store_chart(fig, data, title=None):
    """100% stacked bars, one per store. Returns [(bar patch, info)] for hover/click."""
    ax = fig.add_subplot(111)
    summary = [s for s in data["summary"] if s["total"]]
    if not summary:
        empty_chart(ax, "ไม่พบวัสดุตามตัวกรองที่เลือก")
        return []
    names = [s["store"] for s in reversed(summary)]
    left = [0.0] * len(summary)
    segments = []
    for status in ORDER:
        text, _, color, ink = STATUS[status]
        counts = [s[status] for s in reversed(summary)]
        widths = [c / s["total"] * 100 for c, s in zip(counts, reversed(summary))]
        bars = ax.barh(names, widths, left=left, color=color, edgecolor="white", linewidth=2,
                       height=0.64, label=text)
        for bar, count, width, s in zip(bars, counts, widths, reversed(summary)):
            if count:
                segments.append((bar, {"store": s["store"], "status": text, "count": count,
                                       "total": s["total"], "pct": width}))
            if count and width >= 6:  # room for the number inside the segment
                ax.text(bar.get_x() + width / 2, bar.get_y() + bar.get_height() / 2,
                        str(count), ha="center", va="center", fontsize=9, color=ink)
        left = [a + b for a, b in zip(left, widths)]
    for y, s in enumerate(reversed(summary)):
        ax.text(101.5, y, f"{s['coverage']}%", va="center", ha="left", fontsize=10,
                color=TEXT, fontweight="bold")
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    style_axes(ax)
    ax.grid(False)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0, labelsize=10, labelcolor=TEXT)
    ax.legend(fontsize=9, frameon=False, ncol=3, loc="upper left", bbox_to_anchor=(0, -0.08))
    if title:
        ax.set_title(title, loc="left", fontsize=12, color=TEXT, pad=12)
    fig.set_size_inches(10, max(2.0, 0.52 * len(summary) + 1.1) + (0.4 if title else 0))
    return segments


def draw_matrix(fig, data, rows, title=None):
    """The material x store matrix as a picture (for the PNG export)."""
    from matplotlib.patches import Rectangle
    shops = data["stores"]
    ax = fig.add_axes([0, 0, 1, 1])
    ax.axis("off")
    if not rows:
        fig.set_size_inches(10, 1.0)
        ax.text(0.5, 0.5, "ไม่พบวัสดุตามตัวกรองที่เลือก", ha="center", va="center", color=MUTED)
        return
    top = 1 if title else 0
    height = top + len(rows) + 2  # + header and summary row
    widths = [0.5, 4.6] + [0.9] * len(shops) + [0.8]
    xs = [sum(widths[:i]) for i in range(len(widths) + 1)]
    fig.set_size_inches(xs[-1] + 0.2, 0.3 * height + 0.2)
    ax.set_xlim(-0.1, xs[-1] + 0.1)
    ax.set_ylim(height, 0)

    def cell_text(col, row, value, align="center", **style):
        x = xs[col] + 0.08 if align == "left" else xs[col] + widths[col] / 2
        ax.text(x, row + 0.5, value, va="center", ha=align, fontsize=8, **style)

    if title:
        ax.text(0, 0.5, title, va="center", fontsize=11, color=TEXT)
    for col, name in enumerate(["#", "ชื่อวัสดุ"] + shops + ["พบราคา"]):
        cell_text(col, top, name, "left" if col == 1 else "center", color=MUTED, weight="bold")
    for number, m in enumerate(rows, start=1):
        row = top + number
        cell_text(0, row, str(number), color=MUTED)
        cell_text(1, row, m["item_name"], "left", color=TEXT)
        for col, shop in enumerate(shops, start=2):
            _, symbol, fill, ink = STATUS[m["cells"][shop]["status"]]
            ax.add_patch(Rectangle((xs[col] + 0.04, row + 0.08), widths[col] - 0.08, 0.84,
                                   color=fill, linewidth=0))
            cell_text(col, row, symbol, color=ink, weight="bold")
        cell_text(len(widths) - 1, row, f"{m['priced']}/{len(shops)}", color=TEXT)
    last = top + len(rows) + 1
    ax.plot([0, xs[-1]], [last, last], color="#DDE1E7", linewidth=1)
    cell_text(1, last, f"มีราคา / {len(rows)} รายการ", "left", color=TEXT, weight="bold")
    for col, shop in enumerate(shops, start=2):
        priced = sum(m["cells"][shop]["status"] == PRICED for m in rows)
        cell_text(col, last, f"{priced}/{len(rows)}", color=TEXT, weight="bold")
