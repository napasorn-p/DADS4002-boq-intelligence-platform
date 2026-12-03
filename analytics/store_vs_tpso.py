"""Insight 1: retail prices compared with the TPSO central price (+VAT 7%).

One dataset (dataset()) feeds the KPI cards, the benchmark dot plot, the detail table,
the insight and the exports. A pair is one material x store. When the store sells in
another unit than TPSO (ถุง vs ตัน, เส้น vs ตัน, ก้อน vs ตร.ม., คิว vs ลบ.ม., ...), the
TPSO price is converted to the store's unit with boq_pricing.convert_unit, the same
rule the BOQ comparison uses (bag weight, steel bar weight by TIS, block size, equal
units; two piece units taken as equal are marked "assumed"). Pairs that cannot be
converted are not compared.

Rules
  * one store record per material x store (the table's key: product_id + store_name)
  * one TPSO record per material (latest price period)
  * only prices above zero are compared
  * store prices include VAT; the TPSO price is before VAT, so it is x 1.07
  * reference = TPSO x 1.07 x conversion factor (price per store unit)
  * difference = store price - reference; deviation % = difference / reference x 100
"""

from decimal import Decimal

from boq_pricing import convert_unit
from analytics.common import (ALL, CENTRAL, MUTED, TEXT, VAT, categories, empty_chart,
                              filter_sql, store_color, stores, style_axes)
from analytics.section_charts import bottom_legend
from db import TPSO_PRICES_SQL, query

GREEN_BG, RED_BG = "#E7F5EF", "#FDECEC"
ABOVE, BELOW, EQUAL = "แพงกว่าราคากลาง", "ต่ำกว่าราคากลาง", "เท่าราคากลาง"
CENT = Decimal("0.01")
# materials not compared although their units convert, with the reason (footer)
EXCLUDED = {9: "อิฐมอญ: อิฐของร้านกับของ สนค. เป็นคนละชนิด"}

# the store record and the TPSO record kept for each material (see the module doc)
PAIRS = f"""
    FROM (SELECT r.*, ROW_NUMBER() OVER (PARTITION BY item_id, store_name
            ORDER BY price IS NOT NULL DESC, retrieved_date DESC) AS pick
          FROM material_prices_long r) r
    JOIN (SELECT t.*, ROW_NUMBER() OVER (PARTITION BY item_id
            ORDER BY price_period DESC, product_id DESC) AS pick
          FROM ({TPSO_PRICES_SQL}) t WHERE item_id IS NOT NULL) t
      ON t.item_id = r.item_id AND t.pick = 1
    WHERE r.pick = 1 AND r.price > 0 AND t.price > 0
"""


def _pairs(where="", params=()):
    """Store x TPSO rows, the TPSO price converted to the store unit; others dropped."""
    rows = query(
        "SELECT r.item_id, r.item_name, r.category, r.store_name, r.unit, r.price AS store_price,"
        " r.price_basis, r.note, r.retrieved_date, t.product_name AS ref_name, t.price_period,"
        " t.unit AS ref_unit, t.price AS ref_ex_vat" + PAIRS + where + " ORDER BY r.item_id",
        params)
    pairs, skipped = [], {}
    for p in rows:
        if p["item_id"] in EXCLUDED:
            skipped[p["item_id"]] = (p["item_name"], EXCLUDED[p["item_id"]])
            continue
        conversion = convert_unit(p["unit"], p["ref_unit"], p["item_name"], p["ref_name"])
        if conversion is None:
            skipped[p["item_id"]] = (p["item_name"],
                                     f"หน่วยร้าน {p['unit']} แปลงจากหน่วย สนค. {p['ref_unit']} ไม่ได้")
            continue
        factor, how, assumed = conversion
        ref = (Decimal(p["ref_ex_vat"]) * Decimal(str(VAT)) * Decimal(factor)).quantize(CENT)
        diff = (Decimal(p["store_price"]) - ref).quantize(CENT)
        p.update(ref_price=ref, diff=diff,
                 gap_pct=(diff / ref * 100).quantize(Decimal("0.1")),
                 converted=how, assumed=bool(assumed))
        pairs.append(p)
    return pairs, skipped


def filters():
    """Only stores and categories that have at least one pair to compare."""
    found, _ = _pairs()
    return [
        {"key": "store", "label": "ร้านค้า",
         "options": [ALL] + [s for s in stores() if any(f["store_name"] == s for f in found)]},
        {"key": "category", "label": "หมวดวัสดุ",
         "options": [ALL] + [c for c in categories() if any(f["category"] == c for f in found)]},
    ]


def status(gap):
    return ABOVE if gap > 0 else BELOW if gap < 0 else EQUAL


def dataset(store=ALL, category=ALL):
    where, params = filter_sql([("r.store_name", store), ("r.category", category)])
    pairs, skipped = _pairs(where, params)
    for p in pairs:
        p["status"] = status(p["gap_pct"])
    by_store = {}
    for p in pairs:
        s = by_store.setdefault(p["store_name"], {"store": p["store_name"], "n": 0, "sum": 0})
        s["n"] += 1
        s["sum"] += float(p["gap_pct"])
    for s in by_store.values():
        s["avg_gap"] = round(s["sum"] / s["n"], 1)
    ranking = sorted(by_store.values(), key=lambda s: s["avg_gap"])
    lowest = [s for s in ranking if ranking and s["avg_gap"] == ranking[0]["avg_gap"]]
    above = sorted((p for p in pairs if p["status"] == ABOVE), key=lambda p: -p["gap_pct"])
    return {
        "filters": {"store": store, "category": category},
        "pairs": pairs,
        "materials": len({p["item_id"] for p in pairs}),
        "converted": len({p["item_id"] for p in pairs if p["converted"]}),
        "skipped": skipped,
        "stores": ranking,
        "lowest": lowest,
        "above": above,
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
        ("คู่ที่แพงกว่าราคากลาง", str(len(data["above"])),
         f"จาก {len(data['pairs'])} คู่" if data["pairs"] else "คู่"),
    ]


def insight(data):
    pairs = data["pairs"]
    if not pairs:
        return "ไม่มีคู่ราคาที่เทียบได้ตามตัวกรองที่เลือก"
    parts = [f"เทียบได้ {len(pairs)} คู่ จาก {data['materials']} วัสดุ"]
    if data["above"]:
        top = data["above"][0]
        parts.append(f"{len(data['above'])} คู่แพงกว่าราคากลาง สูงสุดคือ {top['item_name']} "
                     f"ที่ {top['store_name']} ({top['gap_pct']:+.1f}%)")
    else:
        parts.append("ไม่มีคู่ที่แพงกว่าราคากลาง")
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
    skipped = "; ".join(f"{name} ({why})" for name, why in data["skipped"].values())
    return [
        "แหล่งข้อมูล: ราคากลาง สนค. (ส่วนกลาง) งวด " + ", ".join(data["periods"] or ["-"])
        + " บวก VAT 7% · ราคาร้านค้ารวม VAT ตามที่บันทึกในฐานข้อมูล",
        f"หน่วย: ราคากลางแปลงเป็นหน่วยที่ร้านขาย {data['converted']} วัสดุ (เช่น ถุง 50 กก. = 0.05 ตัน, "
        "เหล็กเส้นตามน้ำหนัก มอก., คิว = ลบ.ม.) ดูวิธีแปลงในตารางหรือเมื่อชี้ที่จุด "
        "* = ถือว่า 1 ชิ้นเท่ากัน (เช่น 1 ชุด = 1 บาน)"
        + (f" · ไม่ได้เทียบ: {skipped}" if skipped else ""),
        "ข้อจำกัด: สินค้าบางคู่ต่างยี่ห้อ/รุ่น/สี ดูหมายเหตุราคาร้านในตารางหรือเมื่อชี้ที่จุด",
    ]


DETAIL_COLUMNS = ["วัสดุ", "ร้าน", "หน่วย", "ราคากลาง สนค. +VAT", "ราคาร้าน", "ส่วนต่าง (บาท)",
                  "ส่วนต่าง %", "สถานะ"]


def detail_rows(data, only_above=False):
    rows = [p for p in data["pairs"] if not only_above or p["status"] == ABOVE]
    return sorted(rows, key=lambda p: -p["gap_pct"])


def conversion_text(p):
    if not p["converted"]:
        return ""
    return ("ถือว่า " if p["assumed"] and not p["converted"].startswith("ถือว่า") else "") + \
        p["converted"]


def detail_table(data, only_above=False):
    return DETAIL_COLUMNS + ["การแปลงหน่วย", "หมายเหตุราคาร้าน"], [
        [p["item_name"], p["store_name"], p["unit"], p["ref_price"], p["store_price"], p["diff"],
         p["gap_pct"], p["status"], conversion_text(p), p["note"] or ""]
        for p in detail_rows(data, only_above)]


def overview_table(data):
    """CSV of the overview: the average deviation of each store."""
    return (["ร้าน", "คู่ที่เทียบได้", "ส่วนต่างเฉลี่ย %", "คู่ที่แพงกว่าราคากลาง"],
            [[s["store"], s["n"], s["avg_gap"],
              sum(p["store_name"] == s["store"] for p in data["above"])] for s in data["stores"]])


# ---------- the report contract (tests, generic screen) ----------

def run(store=ALL, category=ALL):
    data = dataset(store, category)
    return {
        "columns": ["ร้าน", "รายการ", "หน่วย", "ราคาร้าน (รวม VAT)", "ราคากลาง สนค. +VAT",
                    "ส่วนต่าง %", "รายละเอียดราคาร้าน"],
        "rows": [(p["store_name"], p["item_name"], p["unit"], p["store_price"], p["ref_price"],
                  p["gap_pct"], p["note"] or "") for p in detail_rows(data)],
        "insight": insight(data),
        "note": ("แต่ละแถวคือวัสดุ 1 รายการ จุดสีคือราคาแต่ละร้านเทียบเป็น % กับราคากลาง สนค. +VAT "
                 "ต่อหน่วยที่ร้านขาย (เส้น 0) จุดในพื้นสีแดงแพงกว่าราคากลาง ควรตรวจสอบหรือต่อรอง"
                 if data["pairs"] else ""),
        "chart_data": data,
    }


def chart(result, fig):
    draw_chart(fig, result["chart_data"])


LABEL_WIDTH = 26  # characters on the first line of a y-axis label


def chart_label(p):
    """Two-line y-axis label: the name, then its sizes in brackets and the store unit.

    "ปูนซีเมนต์ปอร์ตแลนด์โครงสร้าง (50 กก.)", ถุง -> "ปูนซีเมนต์ปอร์ตแลนด์โครงสร้าง\n(50 กก.) · ถุง".
    A first line that is still long moves its last words (at a space, never inside a
    word, not between a number and its unit) to the second line. " *" marks a unit taken as 1 piece = 1 piece.
    """
    name = " ".join(p["item_name"].split())
    head, tail = name, ""
    while head.endswith(")") and "(" in head:
        cut = head.rindex("(")
        head, tail = head[:cut].rstrip(), (head[cut:] + " " + tail).strip()
    if len(head) > LABEL_WIDTH and " " in head:
        # not right after a number: "3 นิ้ว", "10 ปี" stay together
        spaces = [i for i, ch in enumerate(head) if ch == " " and not head[i - 1].isdigit()]
        spaces = spaces or [i for i, ch in enumerate(head) if ch == " "]
        cut = max([i for i in spaces if i <= LABEL_WIDTH] or [spaces[0]])
        head, tail = head[:cut], (head[cut + 1:] + " " + tail).strip()
    second = (tail + " · " if tail else "") + p["unit"] + (" *" if p["assumed"] else "")
    return head + "\n" + second


def draw_chart(fig, data, title=None):
    """Benchmark dot plot. Returns [(collection, [pair, ...])] for hover."""
    pairs = data["pairs"]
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
    names = {p["item_id"]: chart_label(p) for p in pairs}
    fig.set_size_inches(10, max(2.6, 0.56 * len(order) + 1.5) + (0.3 if title else 0))
    gaps = [float(p["gap_pct"]) for p in pairs]
    low, high = min(gaps + [0.0]), max(gaps + [0.0])
    pad = max(4.0, (high - low) * 0.07)
    left, right = low - pad, high + pad
    ax.axvspan(left, 0, color=GREEN_BG, zorder=0)
    ax.axvspan(0, right, color=RED_BG, zorder=0)
    ax.axvline(0, color=CENTRAL, linewidth=1.6, zorder=1)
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
    ax.set_xlabel("% เทียบราคากลาง สนค. +VAT  (ติดลบ = ร้านถูกกว่าราคากลาง)", color=MUTED)
    style_axes(ax)
    ax.grid(False, axis="y")
    ax.tick_params(axis="y", labelcolor=TEXT, labelsize=9)
    if title:
        ax.set_title(title, loc="left", fontsize=12, color=TEXT, pad=10)
    bottom_legend(fig, ax)
    return hover
