"""Insight 2: how much of the customer's BOQ each price source can price.

The customer's demand is the BOQ lines users type in or upload (user_input_line). Each
line is checked against six price sources treated as equals: the five stores and สนค.
(the TPSO central price). A line is "found" at a source when that source has a price
that converts to the line's own unit, exactly as the BOQ comparison prices it
(boq_pricing.priced_lines). Coverage of a source = lines found there / all lines.

Everything on this screen (KPI cards, the per-source chart, the line matrix, the insight
and both exports) comes from one dataset built by dataset(): one cell per BOQ line x
source, so the numbers always agree with each other.

Status of a cell:
  PRICED     the source has a price in the line's unit (converted when needed)
  NOT_FOUND  no usable price: the line is not linked to a product, the source has no
             price for it, or its price is in a unit that cannot be converted.
"PRICED" means a price is in the database; it is not a stock check.
"""

import boq_pricing
import boq_store
from analytics.common import ALL, MUTED, TEXT, empty_chart, style_axes

TPSO = "สนค."  # the TPSO central price, shown as one more source
PRICED, NOT_FOUND = "PRICED", "NOT_FOUND"
# status -> (label, symbol in the matrix, fill colour, text colour)
STATUS = {
    PRICED: ("มีราคา", "✓", "#11766E", "#FFFFFF"),
    NOT_FOUND: ("ไม่มีราคา", "—", "#C9CFD9", "#1E293B"),
}
ORDER = (PRICED, NOT_FOUND)
NOTE = ("นับจากรายการที่ลูกค้าต้องการ (รายการ BOQ ที่กรอกหรืออัปโหลด) · \"มีราคา\" = แหล่งนั้นมีราคา"
        "ที่ใช้กับหน่วยของรายการได้ (แปลงหน่วยแล้วถ้าจำเป็น) ไม่ใช่การยืนยันว่ามีสินค้าในสต็อก")
EMPTY = "ยังไม่มีรายการ BOQ ให้กรอกหรืออัปโหลดในหน้ากรอกข้อมูลก่อน"

# Matrix controls: which lines to list and in what order.
SHOW = {
    "รายการทั้งหมด": lambda m, n: True,
    "พบราคาครบทุกแหล่ง": lambda m, n: m["priced"] == n,
    "พบราคาไม่ครบทุกแหล่ง": lambda m, n: m["priced"] < n,
    "ไม่พบราคาจากแหล่งใดเลย": lambda m, n: m["priced"] == 0,
}
SORT = {
    "ลำดับรายการ BOQ": lambda m: m["item_id"],
    "ชื่อรายการ ก–ฮ / A–Z": lambda m: m["item_name"],
    "พบราคาน้อย → มาก": lambda m: (m["priced"], m["item_id"]),
    "พบราคามาก → น้อย": lambda m: (-m["priced"], m["item_id"]),
    "หมวดวัสดุ": lambda m: (m["category_order"], m["item_id"]),
}


# ---------- filter choices ----------

def sources():
    """The six price sources: the stores, then สนค."""
    return boq_pricing.stores() + [TPSO]


def _project_label(batch):
    return f"#{batch['batch_id']} {batch['project_name'] or 'ไม่มีชื่อ'}"


def project_options():
    """ALL, then every saved BOQ, newest first ("#id name": names may repeat)."""
    return [ALL] + [_project_label(b) for b in boq_store.list_batches()]


def selected_batches(project=ALL):
    """The saved BOQs of a project_options() choice (all of them for ALL)."""
    batches = boq_store.list_batches()
    if project in (None, "", ALL):
        return batches
    return [b for b in batches if _project_label(b) == project]


def filters():
    return [
        {"key": "project", "label": "โครงการ", "options": project_options()},
        {"key": "store", "label": "แหล่งราคา", "options": [ALL] + sources()},
    ]


# ---------- the dataset ----------

def _ratio(part, whole):
    """part / whole in %, or None when there is nothing to divide by."""
    return round(part / whole * 100) if whole else None


def _cells(line, project, shop_names):
    """One cell per source for a priced BOQ line (boq_pricing.price_line's result)."""
    base = {"item_id": (line["batch_id"], line["line_no"]), "item_name": line["item_name"],
            "unit": line["unit"], "quantity": line["quantity"], "project": project,
            "category": line["category"]}
    by_store = {entry["store"]: entry for entry in line["stores"]}
    tpso = line["tpso"] or {}
    for shop in shop_names:
        if shop == TPSO:
            price, converted, note = tpso.get("line_price"), tpso.get("converted", ""), ""
            reason = "" if tpso else "ไม่มีราคากลาง สนค. ของสินค้านี้"
            if tpso and price is None:
                reason = f"ราคากลางเป็นหน่วย {tpso['unit']} แปลงเป็น{line['unit']}ไม่ได้"
        else:
            entry = by_store.get(shop, {})
            price, converted = entry.get("price"), entry.get("converted", "")
            note, reason = entry.get("note", ""), entry.get("status", "")
        if line["product_id"] is None:
            reason = "รายการยังไม่ได้ผูกกับสินค้าในฐานข้อมูลราคา"
        yield dict(base, store_name=shop, price=price, converted=converted, note=note,
                   reason=reason, status=PRICED if price is not None else NOT_FOUND)


def dataset(project=ALL, store=ALL, search=""):
    """All numbers of the screen for one filter context.

    Grain: one cell per BOQ line x source. project is ALL or a project_options() label;
    store narrows the sources; search keeps lines whose name contains the text.
    """
    batches = selected_batches(project)
    shop_names = [s for s in sources() if store in (None, "", ALL) or s == store]
    search = (search or "").strip().lower()
    cells = []
    for batch in sorted(batches, key=lambda b: b["batch_id"]):
        for line in boq_pricing.priced_lines(batch["batch_id"]):
            if search and search not in line["item_name"].lower():
                continue
            line["batch_id"] = batch["batch_id"]
            cells.extend(_cells(line, batch["project_name"] or "", shop_names))
    categories = list(dict.fromkeys(c["category"] for c in cells))
    data = build(cells, shop_names, categories)
    data["projects"] = len(batches)
    data["has_boq"] = any(b["line_count"] for b in boq_store.list_batches())
    data["filters"] = {"project": project, "store": store, "search": search}
    return data


def build(cells, shop_names, category_names=()):
    """Counts of the screen from the cells (one per line x source, with status).

    A line without a cell for a source counts as NOT_FOUND there.
    """
    category_order = {c: i for i, c in enumerate(category_names)}
    materials = {}
    for cell in cells:
        m = materials.setdefault(cell["item_id"], {
            "item_id": cell["item_id"], "item_name": cell["item_name"], "unit": cell["unit"],
            "category": cell.get("category"), "project": cell.get("project", ""),
            "quantity": cell.get("quantity"),
            "category_order": category_order.get(cell.get("category"), 99),
            "cells": {}, "priced": 0})
        m["cells"][cell["store_name"]] = cell
        m["priced"] += cell["status"] == PRICED
    materials = list(materials.values())
    missing = {"status": NOT_FOUND, "price": None}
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
    # highest coverage first; equal coverage keeps the sources' fixed order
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


def matrix_rows(data, show="รายการทั้งหมด", sort="ลำดับรายการ BOQ"):
    """Lines of the matrix after the show / sort choices."""
    keep = SHOW.get(show, SHOW["รายการทั้งหมด"])
    rows = [m for m in data["materials"] if keep(m, len(data["stores"]))]
    return sorted(rows, key=SORT.get(sort, SORT["ลำดับรายการ BOQ"]))


def line_name(data, m):
    """The line's name, with its project when several projects are shown."""
    return f"{m['project']} · {m['item_name']}" if data.get("projects", 1) > 1 else m["item_name"]


def _names(items):
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return " ".join(items[:-1]) + " และ" + items[-1]


def insight(data):
    """A few short sentences from the counts; only what the data shows."""
    total, summary = data["kpi"]["materials"], data["summary"]
    if not total:
        return "ไม่พบรายการตามตัวกรองที่เลือก" if data.get("has_boq", True) else EMPTY
    parts = []
    best = summary[0]
    tied = [s["store"] for s in summary if s[PRICED] == best[PRICED]]
    if best[PRICED] == total:
        parts.append(f"{_names(tied)} มีราคาครบทั้ง {total} รายการที่ลูกค้าต้องการ")
    else:
        parts.append(f"{_names(tied)} พบราคามากที่สุด {best[PRICED]}/{total} รายการ "
                     f"({best['coverage']}%)")
    if data["unpriced"]:
        where = "จากแหล่งใดเลย" if len(summary) > 1 else "จากแหล่งนี้"
        parts.append(f"{len(data['unpriced'])} รายการไม่พบราคา{where}")
    if len(data["stores"]) > 1:
        single = [m for m in data["materials"] if m["priced"] == 1]
        if single:
            parts.append(f"{len(single)} รายการพบราคาจากแหล่งเดียว")
    return " · ".join(parts)


def summary_table(data):
    columns = ["แหล่งราคา", "รายการที่ลูกค้าต้องการ", "มีราคา", "ไม่มีราคา", "พบราคา %"]
    rows = [(s["store"], s["total"], s[PRICED], s[NOT_FOUND], s["coverage"])
            for s in data["summary"]]
    return columns, rows


def matrix_table(data, rows):
    """The matrix as CSV columns and rows: status (and price per line unit) per source."""
    shops = data["stores"]
    columns = (["ลำดับ", "โครงการ", "รายการ", "หน่วย", "จำนวน"] + shops
               + ["แหล่งที่พบราคา", "พบราคา %"])
    table = []
    for number, m in enumerate(rows, start=1):
        cells = []
        for shop in shops:
            cell = m["cells"][shop]
            text = STATUS[cell["status"]][0]
            if cell["status"] == PRICED:
                text += f" ({cell['price']:,.2f})"
            cells.append(text)
        table.append([number, m["project"], m["item_name"], m["unit"], m["quantity"]] + cells
                     + [f"{m['priced']}/{len(shops)}", m["coverage"]])
    if rows:
        table.append(["", "", "รวม (มีราคา / รายการ)", "", ""]
                     + [f"{sum(r['cells'][s]['status'] == PRICED for r in rows)}/{len(rows)}"
                        for s in shops] + ["", ""])
    return columns, table


# ---------- the report contract (tests, CSV of the summary) ----------

def run(project=ALL, store=ALL, search=""):
    data = dataset(project, store, search)
    columns, rows = summary_table(data)
    return {"columns": columns, "rows": rows, "insight": insight(data), "note": NOTE,
            "chart_data": data}


def chart(result, fig):
    draw_store_chart(fig, result["chart_data"])


# ---------- charts (matplotlib, no window needed) ----------

def draw_store_chart(fig, data, title=None):
    """100% stacked bars, one per price source. Returns [(bar patch, info)] for hover/click."""
    ax = fig.add_subplot(111)
    summary = [s for s in data["summary"] if s["total"]]
    if not summary:
        empty_chart(ax, EMPTY if not data.get("has_boq", True) else "ไม่พบรายการตามตัวกรองที่เลือก")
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
    """The line x source matrix as a picture (for the PNG export)."""
    from matplotlib.patches import Rectangle
    shops = data["stores"]
    ax = fig.add_axes([0, 0, 1, 1])
    ax.axis("off")
    if not rows:
        fig.set_size_inches(10, 1.0)
        ax.text(0.5, 0.5, "ไม่พบรายการตามตัวกรองที่เลือก", ha="center", va="center", color=MUTED)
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
    for col, name in enumerate(["#", "รายการ"] + shops + ["พบราคา"]):
        cell_text(col, top, name, "left" if col == 1 else "center", color=MUTED, weight="bold")
    for number, m in enumerate(rows, start=1):
        row = top + number
        cell_text(0, row, str(number), color=MUTED)
        cell_text(1, row, line_name(data, m), "left", color=TEXT)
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
