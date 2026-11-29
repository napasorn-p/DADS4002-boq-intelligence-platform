"""Insight 4: price differences between brands and models of the same product.

Uses TPSO central prices only, within groups of the same product, size and package
(GROUPS, by name pattern), so the spread comes from brand or model, not size. Groups
with fewer than MIN_ITEMS models are left out. One dataset (dataset()) feeds the KPI
cards, the range dot plot, both tables, the insight and the exports.

Rules
  * one record per TPSO product code (latest price period, then latest record), so a
    price history never counts as several models; only prices above zero
  * model ratio = price / group minimum; group ratio = maximum / minimum
  * CV % = population standard deviation / mean x 100 (as before)
  * minimum below mean % = (mean - minimum) / mean x 100
  * brand is read from "ตรา..." and model from "รุ่น..." in the TPSO product name; the
    database has no separate brand or model columns, so the full name is always shown
"""

import re

from analytics.common import ALL, CENTRAL, MUTED, TEXT, empty_chart, style_axes
from analytics.section_charts import bottom_legend
from db import query

MIN_ITEMS = 3
SCALES = ["เท่าของรุ่นถูกสุด", "บาท"]
LOW, MID, HIGH = "#11766E", "#257DE0", "#F0A500"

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
    """SQL of every TPSO product (one record per code) that falls in a group."""
    case = " ".join(f"WHEN {condition} THEN '{name}'" for name, condition in GROUPS)
    return (f"SELECT * FROM (SELECT CASE {case} END AS grp, n, code, unitName, priceCur,"
            " curMonth, curYear FROM (SELECT commodityNameTH AS n, commodityCode AS code,"
            " unitName, priceCur, curMonth, curYear, ROW_NUMBER() OVER (PARTITION BY"
            " commodityCode ORDER BY curYear DESC, curMonth DESC, createdAt DESC, id DESC)"
            " AS pick FROM tpso_price) p WHERE pick = 1 AND priceCur > 0) g"
            " WHERE grp IS NOT NULL")


def filters():
    return [
        {"key": "group", "label": "กลุ่มสินค้า", "options": [ALL] + [r["grp"] for r in query(
            f"SELECT grp FROM ({_grouped()}) x GROUP BY grp HAVING COUNT(*) >= {MIN_ITEMS}"
            " ORDER BY MAX(priceCur) / MIN(priceCur) DESC")]},
        {"key": "scale", "label": "แกนกราฟ", "options": SCALES},
    ]


def brand_of(name):
    found = re.search(r"ตรา\s*([^\s(]+)", name or "")
    return found.group(1) if found else ""


def model_of(name):
    found = re.search(r"รุ่น\s*(.+?)(?:\s+ขนาด|$)", name or "")
    return found.group(1).strip() if found else ""


def dataset(group=ALL, scale=SCALES[0]):
    models = query(
        "SELECT grp, n AS name, code, unitName AS unit, priceCur AS price, curMonth, curYear,"
        " COUNT(*) OVER w AS models, MIN(priceCur) OVER w AS low, MAX(priceCur) OVER w AS high,"
        " AVG(priceCur) OVER w AS mean, STDDEV_POP(priceCur) OVER w AS sd"
        f" FROM ({_grouped()}) x WHERE (%s = '{ALL}' OR grp = %s)"
        " WINDOW w AS (PARTITION BY grp, unitName) ORDER BY grp, priceCur, code",
        [group, group])
    models = [m for m in models if m["models"] >= MIN_ITEMS]
    groups = {}
    for m in models:
        m["brand"], m["model"] = brand_of(m["name"]), model_of(m["name"])
        m["ratio"] = round(m["price"] / m["low"], 2)
        m["diff_low"] = m["price"] - m["low"]
        m["vs_mean"] = round((float(m["price"]) - float(m["mean"])) / float(m["mean"]) * 100, 1)
        m["period"] = f"{m['curYear']}-{m['curMonth']:02d}"
        m["is_low"], m["is_high"] = m["price"] == m["low"], m["price"] == m["high"]
        g = groups.setdefault(m["grp"], {
            "group": m["grp"], "unit": m["unit"], "n": m["models"], "low": m["low"],
            "mean": round(float(m["mean"]), 2), "high": m["high"],
            "ratio": round(m["high"] / m["low"], 2),
            "cv": round(float(m["sd"]) / float(m["mean"]) * 100, 1),
            "saving": round((float(m["mean"]) - float(m["low"])) / float(m["mean"]) * 100, 1),
            "models": []})
        g["models"].append(m)
    ranked = sorted(groups.values(), key=lambda g: -g["ratio"])
    return {"filters": {"group": group, "scale": scale}, "ratio_axis": scale == SCALES[0],
            "groups": ranked, "models": models,
            "periods": sorted({m["period"] for m in models})}


def kpis(data):
    top = data["groups"][0] if data["groups"] else None
    return [
        ("กลุ่มสินค้าที่เทียบได้", str(len(data["groups"])), f"กลุ่ม (อย่างน้อย {MIN_ITEMS} รุ่น)"),
        ("ยี่ห้อ/รุ่นที่นำมาเทียบ", str(len(data["models"])), "รุ่น"),
        ("ส่วนต่างสูงสุด (แพงสุด/ถูกสุด)", f"{top['ratio']:.2f} เท่า" if top else "N/A",
         top["group"] if top else "ไม่มีข้อมูล"),
    ]


def insight(data):
    groups = data["groups"]
    if not groups:
        return "ไม่มีกลุ่มที่มีสินค้าพอเทียบตามตัวกรองที่เลือก"
    top, last = groups[0], groups[-1]
    parts = [f"{top['group']} ราคาต่างกันมากที่สุด แพงสุดเป็น {top['ratio']:.2f} เท่าของถูกสุด "
             f"({top['n']} รุ่น)"]
    if len(groups) > 1:
        parts.append(f"{last['group']} ต่างกันน้อยที่สุด {last['ratio']:.2f} เท่า ({last['n']} รุ่น)")
    parts.append(f"รุ่นที่มีราคาต่ำสุดใน{top['group']}มีราคาต่ำกว่าค่าเฉลี่ย {top['saving']}% "
                 "ควรตรวจสอบคุณสมบัติและมาตรฐานก่อนพิจารณาใช้ทดแทน")
    return " · ".join(parts)


def footer(data):
    return [
        "แหล่งข้อมูล: ราคากลาง สนค. (ส่วนกลาง) งวด " + ", ".join(data["periods"] or ["-"])
        + " ก่อน VAT · 1 จุด = 1 รหัสสินค้า สนค.",
        "ข้อจำกัด: ฐานข้อมูลไม่มีคอลัมน์ยี่ห้อ/รุ่นแยก ยี่ห้ออ่านจากคำว่า \"ตรา\" ในชื่อสินค้า สนค. "
        "· สินค้าขนาดเดียวกันอาจต่างเกรด ชนิดผิว (ด้าน/กึ่งเงา) หรือมาตรฐาน ไม่จำเป็นต้องใช้แทนกันได้",
    ]


GROUP_COLUMNS = ["กลุ่มสินค้า (ขนาด/บรรจุเดียวกัน)", "หน่วย", "จำนวนรุ่น", "ถูกสุด", "เฉลี่ย",
                 "แพงสุด", "แพงสุด / ถูกสุด (เท่า)", "CV %", "ถูกสุดต่ำกว่าเฉลี่ย %"]


def group_table(data):
    return GROUP_COLUMNS, [[g["group"], g["unit"], g["n"], g["low"], g["mean"], g["high"],
                            g["ratio"], g["cv"], g["saving"]] for g in data["groups"]]


MODEL_COLUMNS = ["ยี่ห้อ", "ชื่อสินค้า (รุ่น/สเปกตาม สนค.)", "กลุ่มสินค้า", "หน่วย", "ราคากลาง",
                 "ต่างจากถูกสุด (บาท)", "เท่าของถูกสุด", "ต่างจากค่าเฉลี่ย %", "งวดราคา",
                 "รหัส สนค."]


def model_table(data):
    return MODEL_COLUMNS + ["รุ่น (จากชื่อ)"], [
        [m["brand"] or "-", m["name"], m["grp"], m["unit"], m["price"], m["diff_low"],
         m["ratio"], m["vs_mean"], m["period"], m["code"], m["model"] or "-"]
        for g in sorted(data["groups"], key=lambda g: g["group"]) for m in g["models"]]


# ---------- the report contract (tests, generic screen) ----------

def run(group=ALL, scale=SCALES[0]):
    data = dataset(group, scale)
    columns, rows = group_table(data)
    return {"columns": columns, "rows": [tuple(r) for r in rows], "insight": insight(data),
            "note": ("1 จุด = ราคากลางของ 1 ยี่ห้อ/รุ่น เส้นคือช่วงถูกสุดถึงแพงสุดของกลุ่ม"
                     if data["groups"] else ""),
            "chart_data": data}


def chart(result, fig):
    draw_chart(fig, result["chart_data"])


def draw_chart(fig, data, title=None):
    """Range dot plot: one row per group, one dot per model. Returns hover targets."""
    groups = data["groups"]
    ax = fig.add_subplot(111)
    if not groups:
        empty_chart(ax, "ไม่มีกลุ่มที่มีสินค้าพอเทียบตามตัวกรองที่เลือก")
        return []
    ratio = data["ratio_axis"]
    fig.set_size_inches(10, max(2.4, 0.62 * len(groups) + 1.5) + (0.3 if title else 0))
    hover = []
    rows = list(reversed(groups))  # highest ratio at the top
    values_all = []
    for y, g in enumerate(rows):
        xs = [float(m["ratio"] if ratio else m["price"]) for m in g["models"]]
        values_all += xs
        ax.plot([min(xs), max(xs)], [y, y], color=CENTRAL, linewidth=2, zorder=1)
        seen = {}
        for m, x in zip(g["models"], xs):
            # models with the same price sit side by side, not on top of each other
            k = seen.get(x, 0)
            seen[x] = k + 1
            offset = (0.16 * ((k + 1) // 2) * (1 if k % 2 else -1)) if k else 0
            color = LOW if m["is_low"] else HIGH if m["is_high"] else MID
            point = ax.scatter([x], [y + offset], s=60, color=color, edgecolors="white",
                               linewidths=1.5, zorder=3)
            hover.append((point, m))
    ax.set_yticks(range(len(rows)), [f"{g['group']} (บาท/{g['unit']})" for g in rows])
    ax.set_ylim(-0.7, len(rows) - 0.3)
    if not ratio and max(values_all) / min(values_all) > 20:
        from matplotlib.ticker import FuncFormatter, LogLocator
        ax.set_xscale("log")  # groups priced per sheet and per ton share one axis
        ax.xaxis.set_major_locator(LogLocator(base=10, subs=(1, 2, 5)))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
        ax.xaxis.set_minor_formatter(FuncFormatter(lambda v, _: ""))
        ax.set_xlabel("ราคากลาง (บาท, แกนลอการิทึม)", color=MUTED)
    else:
        ax.set_xlabel("ราคาเป็นกี่เท่าของรุ่นที่ถูกสุดในกลุ่ม" if ratio else "ราคากลาง (บาท)",
                      color=MUTED)
    low, high = min(values_all), max(values_all)
    if ratio:
        ax.set_xlim(0.9, high + (high - 0.9) * 0.22)
    elif ax.get_xscale() == "log":
        ax.set_xlim(low * 0.8, high * 2.2)
    else:
        ax.set_xlim(0, high * 1.22)
    for y, g in enumerate(rows):
        right = max(float(m["ratio"] if ratio else m["price"]) for m in g["models"])
        ax.annotate(f"{g['n']} รุ่น · {g['ratio']:.2f} เท่า", (right, y), xytext=(10, 0),
                    textcoords="offset points", va="center", fontsize=9, color=TEXT)
    style_axes(ax)
    ax.grid(False, axis="y")
    ax.tick_params(axis="y", length=0, labelcolor=TEXT)
    if title:
        ax.set_title(title, loc="left", fontsize=12, color=TEXT, pad=10)
    from matplotlib.lines import Line2D
    handles = [Line2D([], [], marker="o", linestyle="", markersize=8, color=c)
               for c in (LOW, MID, HIGH)]
    bottom_legend(fig, ax, handles, ["ถูกสุดในกลุ่ม", "รุ่นอื่น", "แพงสุดในกลุ่ม"], ncol=3)
    return hover
