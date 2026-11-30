"""Insight 1: retail prices compared with the TPSO central price (+VAT 7%).

One dataset (dataset()) feeds the KPI cards, the benchmark dot plot, the detail table,
the insight and the exports. A pair is one material x store whose store unit is the
same as the TPSO unit (materials sold in another unit are in unit_converted.py).

Rules
  * one store record per material x store (priced first, then latest date, latest id)
  * one TPSO record per material (latest price period, then latest id)
  * only prices above zero are compared
  * store prices include VAT; the TPSO price is before VAT, so it is x 1.07
  * difference = store price - TPSO+VAT; deviation % = difference / TPSO+VAT x 100
"""

from analytics.common import (ALL, CENTRAL, MUTED, TEXT, VAT, categories, empty_chart,
                              filter_sql, store_color, stores, style_axes)
from analytics.section_charts import bottom_legend
from db import TPSO_PRICES_SQL, query

THRESHOLDS = ["5", "10", "20"]  # % above the central price worth negotiating
GREEN_BG, RED_BG, RED = "#E7F5EF", "#FDECEC", "#C2410C"

# the store record and the TPSO record kept for each material (see the module doc)
PAIRS = f"""
    FROM (SELECT r.*, ROW_NUMBER() OVER (PARTITION BY item_id, store_name
            ORDER BY price IS NOT NULL DESC, retrieved_date DESC, id DESC) AS pick
          FROM material_prices_long r) r
    JOIN (SELECT t.*, ROW_NUMBER() OVER (PARTITION BY item_id
            ORDER BY price_period DESC, price_id DESC) AS pick
          FROM ({TPSO_PRICES_SQL}) t WHERE item_id IS NOT NULL) t
      ON t.item_id = r.item_id AND t.unit = r.unit AND t.pick = 1
    WHERE r.pick = 1 AND r.price > 0 AND t.price > 0
"""


def filters():
    """Only stores and categories that have at least one pair to compare."""
    found = query("SELECT r.store_name, r.category" + PAIRS)
    return [
        {"key": "store", "label": "ร้านค้า",
         "options": [ALL] + [s for s in stores() if any(f["store_name"] == s for f in found)]},
        {"key": "category", "label": "หมวดวัสดุ",
         "options": [ALL] + [c for c in categories() if any(f["category"] == c for f in found)]},
        {"key": "threshold", "label": "เกณฑ์ต่อรอง (%)", "options": THRESHOLDS, "default": "10"},
    ]


def status(gap, limit):
    if gap > limit:
        return "เกินเกณฑ์"
    return "ต่ำกว่าราคากลาง" if gap < 0 else "ไม่เกินเกณฑ์"


def dataset(store=ALL, category=ALL, threshold="10"):
    limit = float(threshold)
    where, params = filter_sql([("r.store_name", store), ("r.category", category)])
    pairs = query(
        "SELECT r.item_id, r.item_name, r.category, r.store_name, r.unit, r.price AS store_price,"
        " r.price_basis, r.note, r.retrieved_date, t.product_name AS ref_name, t.price_period,"
        f" t.price AS ref_ex_vat, ROUND(t.price * {VAT}, 2) AS ref_price,"
        f" ROUND(r.price - t.price * {VAT}, 2) AS diff,"
        f" ROUND((r.price - t.price * {VAT}) / (t.price * {VAT}) * 100, 1) AS gap_pct"
        + PAIRS + where + " ORDER BY r.item_id", params)
    for p in pairs:
        p["status"] = status(p["gap_pct"], limit)
    by_store = {}
    for p in pairs:
        s = by_store.setdefault(p["store_name"], {"store": p["store_name"], "n": 0, "sum": 0})
        s["n"] += 1
        s["sum"] += float(p["gap_pct"])
    for s in by_store.values():
        s["avg_gap"] = round(s["sum"] / s["n"], 1)
    ranking = sorted(by_store.values(), key=lambda s: s["avg_gap"])
    lowest = [s for s in ranking if ranking and s["avg_gap"] == ranking[0]["avg_gap"]]
    over = sorted((p for p in pairs if p["status"] == "เกินเกณฑ์"), key=lambda p: -p["gap_pct"])
    return {
        "filters": {"store": store, "category": category, "threshold": threshold},
        "threshold": limit,
        "pairs": pairs,
        "materials": len({p["item_id"] for p in pairs}),
        "stores": ranking,
        "lowest": lowest,
        "over": over,
        "periods": sorted({p["price_period"] for p in pairs}),
        "retrieved": sorted({p["retrieved_date"] for p in pairs if p["retrieved_date"]}),
    }


def kpis(data):
    low = data["lowest"]
    return [
        ("คู่วัสดุ–ร้านที่เทียบได้", str(len(data["pairs"])), f"คู่ · {data['materials']} วัสดุ"),
        ("ร้านที่ส่วนต่างเฉลี่ยต่ำสุด",
         " / ".join(s["store"] for s in low) if low else "N/A",
         f"เฉลี่ย {low[0]['avg_gap']:+.1f}% จาก {low[0]['n']} คู่" if low else "ไม่มีข้อมูล"),
        (f"คู่ที่แพงกว่าเกณฑ์ +{data['threshold']:g}%", str(len(data["over"])), "คู่"),
    ]


def insight(data):
    pairs = data["pairs"]
    if not pairs:
        return "ไม่มีคู่ราคาที่เทียบได้ตามตัวกรองที่เลือก"
    parts = [f"เทียบได้ {len(pairs)} คู่ จาก {data['materials']} วัสดุ"]
    if data["over"]:
        top = data["over"][0]
        parts.append(f"{len(data['over'])} คู่แพงกว่าราคากลางเกิน {data['threshold']:g}% ควรตรวจสอบ"
                     f"หรือต่อรอง สูงสุดคือ {top['item_name']} ที่ {top['store_name']} "
                     f"({top['gap_pct']:+.1f}%)")
    else:
        parts.append(f"ไม่มีคู่ที่แพงกว่าราคากลางเกิน {data['threshold']:g}%")
    low = data["lowest"]
    if len(data["stores"]) > 1 and low:
        counts = {s["n"] for s in data["stores"]}
        text = (f"{' / '.join(s['store'] for s in low)} มีส่วนต่างเฉลี่ยต่ำสุด "
                f"({low[0]['avg_gap']:+.1f}% จาก {low[0]['n']} คู่)")
        if len(counts) > 1:
            text += " แต่แต่ละร้านเทียบได้จำนวนวัสดุไม่เท่ากัน จึงไม่ใช่ข้อสรุปว่าถูกที่สุดโดยรวม"
        parts.append(text)
    return " · ".join(parts)


def footer(data):
    return [
        "แหล่งข้อมูล: ราคากลาง สนค. (ส่วนกลาง) งวด " + ", ".join(data["periods"] or ["-"])
        + " บวก VAT 7% · ราคาร้านค้ารวม VAT ตามที่บันทึกในฐานข้อมูล",
        "ข้อจำกัด: เทียบเฉพาะวัสดุที่หน่วยร้านตรงกับหน่วย สนค. (ปูน เหล็ก อิฐมวลเบา อยู่ในข้อ 2) "
        "สินค้าบางคู่ต่างยี่ห้อ/รุ่น/สี ดูหมายเหตุราคาร้านในตารางหรือเมื่อชี้ที่จุด",
    ]


DETAIL_COLUMNS = ["วัสดุ", "ร้าน", "หน่วย", "ราคากลาง สนค. +VAT", "ราคาร้าน", "ส่วนต่าง (บาท)",
                  "ส่วนต่าง %", "สถานะ"]


def detail_rows(data, only_over=False):
    rows = [p for p in data["pairs"] if not only_over or p["status"] == "เกินเกณฑ์"]
    return sorted(rows, key=lambda p: -p["gap_pct"])


def detail_table(data, only_over=False):
    return DETAIL_COLUMNS + ["หมายเหตุราคาร้าน"], [
        [p["item_name"], p["store_name"], p["unit"], p["ref_price"], p["store_price"], p["diff"],
         p["gap_pct"], p["status"], p["note"] or ""] for p in detail_rows(data, only_over)]


def overview_table(data):
    """CSV of the overview: the average deviation of each store."""
    return (["ร้าน", "คู่ที่เทียบได้", "ส่วนต่างเฉลี่ย %", "คู่ที่เกินเกณฑ์"],
            [[s["store"], s["n"], s["avg_gap"],
              sum(p["store_name"] == s["store"] for p in data["over"])] for s in data["stores"]])


# ---------- the report contract (tests, generic screen) ----------

def run(store=ALL, category=ALL, threshold="10"):
    data = dataset(store, category, threshold)
    return {
        "columns": ["ร้าน", "รายการ", "หน่วย", "ราคาร้าน (รวม VAT)", "ราคากลาง สนค. +VAT",
                    "ส่วนต่าง %", "รายละเอียดราคาร้าน"],
        "rows": [(p["store_name"], p["item_name"], p["unit"], p["store_price"], p["ref_price"],
                  p["gap_pct"], p["note"] or "") for p in detail_rows(data)],
        "insight": insight(data),
        "note": (f"แต่ละแถวคือวัสดุ 1 รายการ จุดสีคือราคาแต่ละร้านเทียบเป็น % กับราคากลาง สนค. +VAT "
                 f"(เส้น 0) จุดที่อยู่ขวาของเส้นประเกินเกณฑ์ +{data['threshold']:g}% ควรตรวจสอบหรือต่อรอง"
                 if data["pairs"] else ""),
        "chart_data": data,
    }


def chart(result, fig):
    draw_chart(fig, result["chart_data"])


def draw_chart(fig, data, title=None):
    """Benchmark dot plot. Returns [(collection, [pair, ...])] for hover."""
    pairs, limit = data["pairs"], data["threshold"]
    ax = fig.add_subplot(111)
    if not pairs:
        empty_chart(ax, "ไม่มีคู่ราคาที่เทียบได้ตามตัวกรองที่เลือก")
        return []
    # materials sorted by their highest deviation, highest at the top
    top_gap = {}
    for p in pairs:
        top_gap[p["item_id"]] = max(top_gap.get(p["item_id"], -1e9), float(p["gap_pct"]))
    order = sorted(top_gap, key=lambda i: top_gap[i])
    y = {item: n for n, item in enumerate(order)}
    names = {p["item_id"]: f"{p['item_name']} ({p['unit']})" for p in pairs}
    fig.set_size_inches(10, max(2.6, 0.46 * len(order) + 1.5) + (0.3 if title else 0))
    gaps = [float(p["gap_pct"]) for p in pairs]
    low, high = min(gaps + [0.0]), max(gaps + [limit])
    pad = max(4.0, (high - low) * 0.07)
    left, right = low - pad, high + pad
    ax.axvspan(left, 0, color=GREEN_BG, zorder=0)
    ax.axvspan(limit, right, color=RED_BG, zorder=0)
    ax.axvline(0, color=CENTRAL, linewidth=1.6, zorder=1)
    ax.axvline(limit, color=RED, linewidth=1, linestyle="--", zorder=1)
    shown = [s for s in stores() if any(p["store_name"] == s for p in pairs)]
    step = 0.62 / max(len(shown), 1)  # stores side by side within a row, never on top
    hover = []
    for k, store in enumerate(shown):
        mine = [p for p in pairs if p["store_name"] == store]
        offset = (k - (len(shown) - 1) / 2) * step
        points = ax.scatter([float(p["gap_pct"]) for p in mine],
                            [y[p["item_id"]] + offset for p in mine], s=58,
                            color=store_color(store), edgecolors="white", linewidths=1.5,
                            label=store, zorder=3)
        hover.append((points, mine))
    ax.set_yticks(range(len(order)), [names[i] for i in order])
    ax.set_ylim(-0.6, len(order) - 0.4)
    ax.set_xlim(left, right)
    ax.text(limit, -0.55, f" เกณฑ์ +{limit:g}%", color=RED, fontsize=9, va="bottom")
    ax.set_xlabel("% เทียบราคากลาง สนค. +VAT  (ติดลบ = ร้านถูกกว่าราคากลาง)", color=MUTED)
    style_axes(ax)
    ax.grid(False, axis="y")
    ax.tick_params(axis="y", labelcolor=TEXT)
    if title:
        ax.set_title(title, loc="left", fontsize=12, color=TEXT, pad=10)
    bottom_legend(fig, ax)
    return hover
