"""Insight 2: price per purchasing unit (bag, bar, block), store against store.

TPSO prices cement and steel per ton and blocks per m2; stores sell per bag, bar or
block. CONVERSIONS gives how many TPSO units one store unit is (from the TIS weight or
size); the TPSO price is turned into the store unit in SQL, so every price on this
screen is in baht per bag / bar / block. One dataset (dataset()) feeds the KPI cards,
the small-multiple chart, the price matrix, the insight and the exports.

Rules
  * one store record per material x store (priced first, latest date, latest id) and
    one TPSO record per material (latest price period)
  * a store without a valid price (> 0) is "no price", never 0
  * store prices include VAT; the TPSO price is x 1.07 and x the conversion factor
  * lowest = lowest valid store price of the material; ties are all lowest
"""

from analytics.common import (ALL, CENTRAL, MUTED, TEXT, VAT, empty_chart, store_color, stores,
                              style_axes)
from analytics.section_charts import bottom_legend
from db import TPSO_PRICES_SQL, query

# item_id -> (material group, TPSO units in one store unit, where the number comes from)
CONVERSIONS = {
    2: ("ปูน", 0.05, "ถุง 50 กก. = 0.05 ตัน"),
    11: ("ปูน", 0.05, "ถุง 50 กก. = 0.05 ตัน"),
    4: ("เหล็ก", 0.00499, "SR24 9 มม. 0.499 กก./ม. (มอก. 20-2559) x 10 ม. = 4.99 กก."),
    5: ("เหล็ก", 0.00888, "SD40 12 มม. 0.888 กก./ม. (มอก. 24-2559) x 10 ม. = 8.88 กก."),
    8: ("อิฐมวลเบา", 0.12, "ก้อน 20 x 60 ซม. = 0.12 ตร.ม."),
}
GROUPS = list(dict.fromkeys(group for group, _, _ in CONVERSIONS.values()))
LOWEST = "#11766E"
# Not converted: อิฐมอญ (item 9). TPSO prices a solid GIANT brick, the store a different
# 2-hole brick from a price range, so the two are not the same product.


def _conv_sql():
    return " UNION ALL ".join(
        f"SELECT {item} AS item_id, '{grp}' AS grp, {factor} AS factor"
        for item, (grp, factor, _) in CONVERSIONS.items())


def material_options(group=ALL):
    names = query(f"WITH conv AS ({_conv_sql()}) SELECT c.item_id, MIN(r.item_name) AS name"
                  " FROM conv c JOIN material_prices_long r ON r.item_id = c.item_id"
                  f" WHERE (%s = '{ALL}' OR c.grp = %s) GROUP BY c.item_id ORDER BY c.item_id",
                  [group, group])
    return [ALL] + [n["name"] for n in names]


def filters():
    return [
        {"key": "group", "label": "กลุ่มวัสดุ", "options": [ALL] + GROUPS},
        {"key": "material", "label": "วัสดุ", "options": material_options()},
        {"key": "store", "label": "ร้านค้า", "options": [ALL] + stores()},
    ]


def dataset(group=ALL, store=ALL, material=ALL):
    cells = query(
        f"WITH conv AS ({_conv_sql()}),"
        " retail AS (SELECT r.*, ROW_NUMBER() OVER (PARTITION BY item_id, store_name"
        "   ORDER BY price IS NOT NULL DESC, retrieved_date DESC, id DESC) AS pick"
        "   FROM material_prices_long r),"
        " ref AS (SELECT t.*, ROW_NUMBER() OVER (PARTITION BY item_id"
        "   ORDER BY price_period DESC, price_id DESC) AS pick"
        f"   FROM ({TPSO_PRICES_SQL}) t WHERE item_id IS NOT NULL),"
        " items AS (SELECT c.item_id, c.grp, c.factor, MIN(r.item_name) AS item_name,"
        "   MIN(r.unit) AS unit FROM conv c JOIN material_prices_long r ON r.item_id = c.item_id"
        f"   WHERE (%s = '{ALL}' OR c.grp = %s) AND (%s = '{ALL}' OR r.item_name = %s)"
        "   GROUP BY c.item_id, c.grp, c.factor),"
        " shops AS (SELECT store_name, MIN(id) AS first_id FROM material_prices_long"
        f"   WHERE (%s = '{ALL}' OR store_name = %s) GROUP BY store_name),"
        " cells AS ("
        "   SELECT i.item_id, i.grp, i.item_name, i.unit, s.store_name, s.first_id,"
        "   CASE WHEN r.price > 0 THEN r.price END AS price, r.note, r.price_basis,"
        "   r.retrieved_date, t.unit AS ref_unit, t.price_period, t.product_name AS ref_name,"
        f"  ROUND(t.price * {VAT} * i.factor, 2) AS ref_price"
        "   FROM items i CROSS JOIN shops s"
        "   JOIN ref t ON t.item_id = i.item_id AND t.pick = 1 AND t.price > 0"
        "   LEFT JOIN retail r ON r.item_id = i.item_id AND r.store_name = s.store_name"
        "    AND r.pick = 1)"
        " SELECT cells.*,"
        " ROUND((price - ref_price) / ref_price * 100, 1) AS gap_pct,"
        " MIN(price) OVER (PARTITION BY item_id) AS lowest"
        " FROM cells ORDER BY item_id, first_id",
        [group, group, material, material, store, store])
    materials = {}
    for c in cells:
        m = materials.setdefault(c["item_id"], {
            "item_id": c["item_id"], "group": c["grp"], "item_name": c["item_name"],
            "unit": c["unit"], "ref_price": c["ref_price"], "ref_unit": c["ref_unit"],
            "ref_name": c["ref_name"], "period": c["price_period"],
            "basis": CONVERSIONS[c["item_id"]][2], "lowest": c["lowest"], "cells": {}})
        m["cells"][c["store_name"]] = c
    for m in materials.values():
        m["lowest_stores"] = [s for s, c in m["cells"].items()
                              if c["price"] is not None and c["price"] == m["lowest"]]
        m["missing"] = [s for s, c in m["cells"].items() if c["price"] is None]
    materials = [m for m in materials.values()]
    priced = [c for c in cells if c["price"] is not None]
    below = [c for c in priced if c["price"] < c["ref_price"]]
    return {
        "filters": {"group": group, "store": store, "material": material},
        "stores": list(dict.fromkeys(c["store_name"] for c in cells)),
        "materials": materials,
        "compared": [m for m in materials if m["lowest"] is not None],
        "prices": priced,
        "below": below,
        "periods": sorted({m["period"] for m in materials}),
    }


def kpis(data):
    n, below = len(data["prices"]), len(data["below"])
    return [
        ("วัสดุที่เทียบได้", str(len(data["compared"])), "รายการ"),
        ("ราคาร้านที่เทียบได้", str(n), "ราคา (วัสดุ × ร้าน)"),
        ("ราคาร้านต่ำกว่าราคากลาง", f"{below}/{n}" if n else "N/A",
         f"{round(below / n * 100)}% ของราคาที่เทียบได้" if n else "ไม่มีข้อมูล"),
    ]


def _short(name):
    return name.split(" (")[0]


def insight(data):
    if not data["compared"]:
        return "ไม่มีราคาที่เทียบได้ตามตัวกรองที่เลือก"
    parts = [f"ต่ำสุดต่อหน่วย: " + ", ".join(
        f"{_short(m['item_name'])} {m['lowest']:,.2f} บาท/{m['unit']} ({' / '.join(m['lowest_stores'])})"
        for m in data["compared"])]
    if len(data["stores"]) > 1:
        wins = {}
        for m in data["compared"]:
            for s in m["lowest_stores"]:
                wins[s] = wins.get(s, 0) + 1
        best = max(wins.values())
        parts.append(f"{' / '.join(s for s, w in wins.items() if w == best)} ราคาต่ำสุด "
                     f"{best} จาก {len(data['compared'])} วัสดุ")
    parts.append(f"{len(data['below'])} จาก {len(data['prices'])} ราคาต่ำกว่าราคากลาง สนค. +VAT")
    return " · ".join(parts)


def footer(data):
    basis = sorted({m["basis"] for m in data["materials"]})
    return [
        "แหล่งข้อมูล: ราคากลาง สนค. (ส่วนกลาง) งวด " + ", ".join(data["periods"] or ["-"])
        + " บวก VAT 7% คิดเป็นต่อถุง/เส้น/ก้อน · ราคาร้านค้ารวม VAT ต่อหน่วยที่ร้านขาย",
        "การคิดต่อหน่วย: " + "; ".join(basis) if basis else "",
        "ข้อจำกัด: ราคาต่ำสุดยังไม่รวมค่าขนส่งหรือค่าใช้จ่ายอื่น · แต่ละวัสดุใช้แกนราคาของตัวเอง "
        "จึงเทียบความยาวแท่งข้ามวัสดุไม่ได้ · ร้านที่ไม่มีราคาแสดงเป็น \"ไม่มีราคา\" ไม่นับเป็น 0",
    ]


def matrix_table(data):
    shops = data["stores"]
    columns = (["วัสดุ", "หน่วยซื้อขาย", "ราคากลาง สนค. +VAT"] + shops
               + ["ราคาต่ำสุด", "ร้านที่ราคาต่ำสุด"])
    rows = [[m["item_name"], f"บาท/{m['unit']}", m["ref_price"]]
            + [m["cells"][s]["price"] if m["cells"][s]["price"] is not None else "ไม่มีราคา"
               for s in shops]
            + [m["lowest"] if m["lowest"] is not None else "ไม่มีราคา",
               " / ".join(m["lowest_stores"]) or "-"] for m in data["materials"]]
    return columns, rows


def overview_table(data):
    """CSV of the overview: one row per material x store price, lowest first."""
    rows = []
    for m in data["materials"]:
        rows.append([m["item_name"], "ราคากลาง สนค. +VAT", f"บาท/{m['unit']}", m["ref_price"], "",
                     m["basis"]])
        for s, c in sorted(m["cells"].items(), key=lambda sc: (sc[1]["price"] is None,
                                                               sc[1]["price"] or 0)):
            rows.append([m["item_name"], s, f"บาท/{m['unit']}",
                         c["price"] if c["price"] is not None else "ไม่มีราคา",
                         "ต่ำสุด" if s in m["lowest_stores"] else "", c["note"] or ""])
    return ["วัสดุ", "ราคา", "หน่วย", "บาท", "ต่ำสุด", "หมายเหตุ"], rows


# ---------- the report contract (tests, generic screen) ----------

def run(group=ALL, store=ALL, material=ALL):
    data = dataset(group, store, material)
    rows = [(m["item_name"], s, m["unit"], c["price"], m["ref_price"], c["gap_pct"], m["basis"],
             c["note"] or "")
            for m in data["materials"] for s, c in m["cells"].items() if c["price"] is not None]
    return {
        "columns": ["รายการ", "ร้าน", "หน่วยร้าน", "ราคาร้าน", "ราคากลาง สนค. +VAT ต่อถุง/เส้น/ก้อน",
                    "ส่วนต่าง %", "ที่มาของการคิดราคาต่อถุง/เส้น/ก้อน", "รายละเอียดราคาร้าน"],
        "rows": rows,
        "insight": insight(data),
        "note": ("แท่งเทาคือราคากลาง สนค. +VAT คิดต่อถุง/เส้น/ก้อน แท่งสีคือราคาแต่ละร้าน "
                 "เรียงจากถูกไปแพง ร้านที่ราคาต่ำสุดมีกรอบเข้ม" if rows else ""),
        "chart_data": data,
    }


def chart(result, fig):
    draw_chart(fig, result["chart_data"])


def draw_chart(fig, data, title=None):
    """Small multiples: one horizontal bar panel per material, own price scale.

    Returns [(bar patch, info)] for hover.
    """
    materials = [m for m in data["materials"]]
    if not materials:
        empty_chart(fig.add_subplot(111), "ไม่มีราคาที่เทียบได้ตามตัวกรองที่เลือก")
        return []
    single = len(materials) == 1
    bar_h = 0.42 if single else 0.3
    heights = [len(m["cells"]) - len(m["missing"]) + 1 for m in materials]
    fig.set_size_inches(10, sum(h * bar_h + 0.9 for h in heights) + 0.4 + (0.3 if title else 0))
    grid = fig.add_gridspec(len(materials), 1, height_ratios=[h + 2.2 for h in heights])
    hover = []
    for k, m in enumerate(materials):
        ax = fig.add_subplot(grid[k])
        bars = [("ราคากลาง สนค. +VAT", m["ref_price"], CENTRAL, None)]
        priced = sorted(((s, c["price"]) for s, c in m["cells"].items() if c["price"] is not None),
                        key=lambda sp: sp[1])
        bars += [(s, p, store_color(s), s) for s, p in priced]
        labels = [b[0] for b in bars][::-1]
        values = [float(b[1]) for b in bars][::-1]
        colors = [b[2] for b in bars][::-1]
        drawn = ax.barh(labels, values, color=colors, height=0.66, edgecolor="white",
                        linewidth=1.5)
        top = max(values)
        for patch, (name, price, _, store) in zip(drawn, bars[::-1]):
            lowest = store is not None and store in m["lowest_stores"]
            if lowest:
                patch.set_edgecolor(TEXT)
                patch.set_linewidth(1.6)
            ax.text(patch.get_width() + top * 0.01, patch.get_y() + patch.get_height() / 2,
                    f"{price:,.2f}" + ("  ต่ำสุด" if lowest else ""), va="center", fontsize=9,
                    color=LOWEST if lowest else TEXT, fontweight="bold" if lowest else "normal")
            hover.append((patch, {"material": m["item_name"], "name": name, "price": price,
                                  "unit": m["unit"], "ref": m["ref_price"], "lowest": lowest,
                                  "note": (m["cells"][store]["note"] if store else m["basis"])}))
        ax.set_xlim(0, top * 1.28)
        ax.set_title(f"{m['item_name']}   ·   บาท/{m['unit']}", loc="left", fontsize=10,
                     color=TEXT)
        ax.set_xlabel(f"บาท/{m['unit']} (แกนของวัสดุนี้)", fontsize=8, color=MUTED)
        if m["missing"]:
            ax.text(1.0, -0.42, "ไม่มีราคา: " + ", ".join(m["missing"]), transform=ax.transAxes,
                    ha="right", va="top", fontsize=8, color=MUTED)
        style_axes(ax)
        ax.grid(False, axis="y")
        ax.tick_params(axis="y", length=0, labelcolor=TEXT)
    if title:
        fig.suptitle(title, x=0.01, ha="left", fontsize=12, color=TEXT)
    bottom_legend(fig, None, handles=[], labels=[])
    return hover
