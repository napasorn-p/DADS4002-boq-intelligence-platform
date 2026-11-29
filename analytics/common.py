"""Small helpers shared by the insight reports: filter choices and chart styling."""

from db import query

ALL = "ทั้งหมด"  # filter choice meaning "no filter"
VAT = 1.07

# One fixed colour per store, so a store keeps its colour in every chart and filter.
STORE_COLORS = {
    "โฮมโปร": "#257DE0", "เฮียเชษฐ": "#F47230", "ไทวัสดุ": "#00B894",
    "โกลบอลเฮ้าส์": "#F2A600", "ดูโฮม": "#EE7FAC",
}
CENTRAL = "#94A3B8"  # TPSO central price
GRID = "#E2E8F0"
TEXT = "#1E293B"
MUTED = "#526077"


def store_color(store):
    return STORE_COLORS.get(store, MUTED)


def stores():
    """Retail store names, in the order they were entered."""
    return [r["store_name"] for r in query(
        "SELECT store_name FROM material_prices_long GROUP BY store_name ORDER BY MIN(id)")]


def categories():
    """Work categories of the 37 BOQ items, in item order."""
    return [r["category"] for r in query(
        "SELECT category FROM material_prices_long GROUP BY category ORDER BY MIN(item_id)")]


# Kind of material of the 37 BOQ items (item_id), for a filter wider than one item.
MATERIALS = {
    "ปูน": (2, 11, 13),
    "เหล็ก": (4, 5, 16),
    "คอนกรีตและเสาเข็ม": (1, 3),
    "ทรายและหิน": (6, 7, 10),
    "อิฐ": (8, 9),
    "กระเบื้อง": (12, 15),
    "แผ่นหลังคา ฝ้า และฉนวน": (14, 17, 18),
    "ประตูและหน้าต่าง": (19, 20, 21),
    "สี": (22,),
    "สุขภัณฑ์": (23, 24),
    "ท่อ": (25, 31),
    "ถังน้ำและถังบำบัด": (26, 27),
    "สายไฟและอุปกรณ์ไฟฟ้า": (28, 29, 30),
    "เฟอร์นิเจอร์และผ้าม่าน": (32, 33, 34, 35, 36, 37),
}


def material_sql(material, column="item_id"):
    """WHERE part keeping one kind of material ("" for ALL)."""
    if not material or material == ALL:
        return ""
    return f" AND {column} IN ({', '.join(str(i) for i in MATERIALS[material])})"


def filter_sql(choices):
    """WHERE parts and parameters for the choices that are not ALL.

    choices: list of (SQL expression, chosen value). Returns (" AND a = %s ...", params).
    """
    parts, params = [], []
    for expression, value in choices:
        if value and value != ALL:
            parts.append(f" AND {expression} = %s")
            params.append(value)
    return "".join(parts), params


def style_axes(ax, title=None):
    """Recessive grid and axes; text in text colours."""
    if title:
        ax.set_title(title, loc="left", fontsize=11, color=TEXT)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def empty_chart(ax, text="ไม่มีข้อมูลตาม filter ที่เลือก"):
    ax.figure.set_size_inches(10, 1.2)
    ax.axis("off")
    ax.text(0.5, 0.5, text, ha="center", va="center", color=MUTED, fontsize=11,
            transform=ax.transAxes)
