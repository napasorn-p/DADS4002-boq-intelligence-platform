"""Insight 3: how well the words users type match the product names (search accuracy).

Users name BOQ lines in their own words ("งานทรายหยาบ", "เหล็กเสริม DB 12 มม."). The
program finds prices by looking for those words in master_product.product_name. This
report measures, on the real lines in user_input_line, how often that works, so the
team can see what to improve (product names, SYNONYMS / BOQ_TERMS / SIMILAR_MIN_SCORE
in boq_pricing.py, or how users write names).

Per BOQ line (the existing search code is run on the line's own name, unit and note):
  match level  ตรงแน่นอน  boq_pricing.match_product finds one product for sure
               ใกล้เคียง  not sure, but boq_pricing.similar_products suggests something
               ไม่พบ      nothing
  words        the line's words (boq_pricing.match_keywords: BOQ_TERMS applied, size
               words left out); a word is found when it, or a SYNONYMS form of it, is in
               at least one product name
  rank         for a line a person linked from the suggestions (link_method
               'suggestion'): the place of that product in similar_products' results

Lines added from the search box (link_method 'search', or a name equal to the linked
product's name) are left out: their name is a product name, not the user's wording.
One dataset (dataset()) feeds the KPI cards, the chart, the tables and the insight.
"""

from collections import Counter

import boq_pricing
from analytics.common import ALL, MUTED, TEXT, empty_chart, style_axes
from analytics.store_coverage import EMPTY, project_options, selected_batches
from db import query

SURE, NEAR, NONE = "ตรงแน่นอน", "ใกล้เคียง", "ไม่พบ"
LEVELS = (SURE, NEAR, NONE)
LEVEL_COLORS = {SURE: "#11766E", NEAR: "#F2A600", NONE: "#C9CFD9"}
LEVEL_INK = {SURE: "#FFFFFF", NEAR: "#1E293B", NONE: "#1E293B"}
SOURCES = {ALL: ("RETAIL", "TPSO"), "ร้านค้า": ("RETAIL",), "สนค.": ("TPSO",)}
METHOD_TH = {"auto": "จับคู่อัตโนมัติตอนอัปโหลด", "code": "รหัสสินค้าในไฟล์",
             "search": "เลือกจากช่องค้นหา", "suggestion": "เลือกจากสินค้าชื่อใกล้เคียง",
             "manual": "ผูกเอง", None: "ไม่ทราบวิธีผูก"}
TOP_WORDS = 10


def filters():
    return [
        {"key": "project", "label": "โครงการ", "options": project_options()},
        {"key": "source", "label": "แหล่งที่ค้น", "options": list(SOURCES)},
    ]


# ---------- the dataset ----------

def _ratio(part, whole):
    return round(part / whole * 100) if whole else None


def line_words(name):
    """The words of a line name that the search looks for: [(shown, search form)]."""
    stop = {boq_pricing.normalize(w) for w in boq_pricing.MATCH_STOPWORDS}
    out = []
    for word in boq_pricing._WORD.findall(boq_pricing.boq_wording(name)):
        form = boq_pricing.normalize(word)
        if len(form) >= 2 and form not in stop and all(form != f for _, f in out):
            out.append((word, form))
    return out


def _word_finder(sources):
    names = [row["search_name"] for row in boq_pricing._catalogue() if row["source"] in sources]
    cache = {}

    def found(form):
        if form not in cache:
            variants = [v for v, _ in boq_pricing.expand_query(form)]
            cache[form] = any(v in name for name in names for v in variants)
        return cache[form]
    return found


def _lines(batches):
    if not batches:
        return []
    ids = [b["batch_id"] for b in batches]
    return query(
        "SELECT l.batch_id, l.line_id, l.line_no, l.item_name, l.unit, l.note, l.product_id,"
        " l.link_method, b.project_name, p.product_name AS linked_name, p.source AS linked_source"
        " FROM user_input_line l JOIN user_input_batch b ON b.batch_id = l.batch_id"
        " LEFT JOIN master_product p ON p.product_id = l.product_id"
        f" WHERE l.batch_id IN ({', '.join(['%s'] * len(ids))})"
        " ORDER BY l.batch_id, l.line_no", tuple(ids))


def from_search_box(line):
    """A line added from the search box: its name is the product's name, not the user's."""
    return line["link_method"] == "search" or (
        line["linked_name"] is not None
        and line["item_name"].strip() == line["linked_name"][:255].strip())


def dataset(project=ALL, source=ALL):
    batches = selected_batches(project)
    sources = SOURCES.get(source, SOURCES[ALL])
    found_word = _word_finder(sources)
    lines, skipped = [], 0
    for line in _lines(batches):
        if from_search_box(line):
            skipped += 1
            continue
        name, unit, note = line["item_name"], line["unit"], line["note"]
        sure = boq_pricing.match_product(name, unit, note, sources)
        similar = boq_pricing.similar_products(name, unit, note, sources=sources)
        level = SURE if sure else NEAR if similar else NONE
        best = sure["name"] if sure else similar[0]["name"] if similar else ""
        words = line_words(name)
        missing = [shown for shown, form in words if not found_word(form)]
        rank = None
        if line["link_method"] == "suggestion" and line["product_id"] is not None:
            ids = [s["product_id"] for s in similar]
            rank = ids.index(line["product_id"]) + 1 if line["product_id"] in ids else 0
        lines.append({
            "batch_id": line["batch_id"], "line_no": line["line_no"], "item_name": name,
            "unit": unit, "project": line["project_name"] or "", "level": level,
            "score": round(max([s["score"] for s in similar] or [0]) * 100),
            "best": best, "words": [w for w, _ in words], "missing": missing,
            "linked": line["linked_name"] or "", "method": line["link_method"],
            "rank": rank})

    levels = Counter(l["level"] for l in lines)
    total_words = sum(len(l["words"]) for l in lines)
    missing_words = Counter(w for l in lines for w in dict.fromkeys(l["missing"]))
    ranked = [l for l in lines if l["rank"] is not None]
    return {
        "filters": {"project": project, "source": source},
        "lines": lines,
        "projects": len(batches),
        "skipped": skipped,
        "has_boq": any(b["line_count"] for b in selected_batches(ALL)),
        "levels": {level: levels.get(level, 0) for level in LEVELS},
        "matched": levels.get(SURE, 0) + levels.get(NEAR, 0),
        "match_pct": _ratio(levels.get(SURE, 0) + levels.get(NEAR, 0), len(lines)),
        "words": total_words,
        "words_found": total_words - sum(len(l["missing"]) for l in lines),
        "word_pct": _ratio(total_words - sum(len(l["missing"]) for l in lines), total_words),
        "missing_words": missing_words.most_common(),
        "ranked": len(ranked),
        "rank1": sum(l["rank"] == 1 for l in ranked),
        "top3": sum(1 <= l["rank"] <= 3 for l in ranked),
        "rank_none": sum(l["rank"] == 0 for l in ranked),
    }


def kpis(data):
    n = len(data["lines"])
    ranked = data["ranked"]
    return [
        ("ค้นเจอ (ตรงแน่นอน + ใกล้เคียง)",
         "N/A" if data["match_pct"] is None else f"{data['match_pct']}%",
         f"{data['matched']}/{n} รายการ"),
        ("คำที่ผู้ใช้กรอกพบในชื่อสินค้า",
         "N/A" if data["word_pct"] is None else f"{data['word_pct']}%",
         f"{data['words_found']}/{data['words']} คำ"),
        ("ผู้ใช้เลือกผลอันดับ 1",
         f"{_ratio(data['rank1'], ranked)}%" if ranked else "N/A",
         f"{data['rank1']}/{ranked} ครั้ง · ติด 3 อันดับแรก {data['top3']}" if ranked
         else "ยังไม่มีรายการที่ผู้ใช้เลือกจากสินค้าชื่อใกล้เคียง"),
    ]


def insight(data):
    lines = data["lines"]
    if not lines:
        if not data["has_boq"]:
            return EMPTY
        if data["skipped"]:
            return "ทุกรายการเพิ่มจากช่องค้นหา (ชื่อเป็นชื่อสินค้าอยู่แล้ว) จึงไม่มีคำของผู้ใช้ให้วัด"
        return "ไม่พบรายการตามตัวกรองที่เลือก"
    levels = data["levels"]
    parts = [f"ค้นเจอ {data['matched']}/{len(lines)} รายการ ({data['match_pct']}%): "
             f"ตรงแน่นอน {levels[SURE]} ใกล้เคียง {levels[NEAR]} ไม่พบ {levels[NONE]}"]
    if data["missing_words"]:
        top = ", ".join(f"\"{w}\" ({n})" for w, n in data["missing_words"][:3])
        parts.append(f"คำที่ไม่พบในชื่อสินค้าบ่อยที่สุด: {top} "
                     "ควรพิจารณาเพิ่มเป็นคำพ้องหรือตรวจว่ามีสินค้านี้ในข้อมูลราคาหรือไม่")
    else:
        parts.append("ทุกคำที่ผู้ใช้กรอกพบในชื่อสินค้า")
    if data["ranked"]:
        parts.append(f"เมื่อผู้ใช้เลือกเองจากสินค้าชื่อใกล้เคียง ระบบจัดสินค้านั้นไว้อันดับ 1 "
                     f"{data['rank1']}/{data['ranked']} ครั้ง")
    return " · ".join(parts)


def footer(data):
    skipped = (f" · ไม่นับ {data['skipped']} รายการที่เพิ่มจากช่องค้นหา (ชื่อเป็นชื่อสินค้าอยู่แล้ว)"
               if data["skipped"] else "")
    return [
        "วิธีวัด: ใช้การค้นหาเดียวกับในโปรแกรม ตรงแน่นอน = ทุกคำและทุกขนาดอยู่ในชื่อสินค้าเดียว "
        "(จับคู่อัตโนมัติได้) · ใกล้เคียง = มีสินค้าชื่อคล้ายให้ผู้ใช้เลือก · คำ = คำในชื่อรายการ "
        "หลังตัดคำบอกขนาด/หน่วย นับว่าพบเมื่อคำนั้นหรือคำพ้องอยู่ในชื่อสินค้าอย่างน้อย 1 รายการ" + skipped,
        "อันดับ 1 วัดเฉพาะรายการที่ผู้ใช้เลือกจากสินค้าชื่อใกล้เคียงเอง (บันทึกวิธีผูกใน link_method) "
        "รายการที่จับคู่อัตโนมัติหรือผูกด้วยรหัสไม่นับ เพราะระบบเป็นผู้เลือก",
    ]


def line_name(data, l):
    return f"{l['project']} · {l['item_name']}" if data["projects"] > 1 else l["item_name"]


def rank_text(rank):
    if rank is None:
        return "-"
    return "ไม่อยู่ในผลค้นหา" if rank == 0 else str(rank)


DETAIL_COLUMNS = ["รายการที่ผู้ใช้กรอก", "ระดับ", "คะแนนชื่อ %", "สินค้าที่ใกล้ที่สุด",
                  "คำที่ไม่พบ", "สินค้าที่ผูกไว้", "วิธีผูก", "อันดับในผลค้นหา"]


def detail_table(data):
    return DETAIL_COLUMNS, [
        [line_name(data, l), l["level"], l["score"], l["best"], ", ".join(l["missing"]),
         l["linked"], METHOD_TH.get(l["method"], l["method"]) if l["linked"] else "",
         rank_text(l["rank"])] for l in data["lines"]]


def overview_table(data):
    rows = [[f"ระดับ: {level}", data["levels"][level],
             _ratio(data["levels"][level], len(data["lines"]))] for level in LEVELS]
    rows += [[f"คำที่ไม่พบ: {w}", n, ""] for w, n in data["missing_words"]]
    return ["หัวข้อ", "จำนวนรายการ", "%"], rows


# ---------- the report contract (tests, generic screen) ----------

def run(project=ALL, source=ALL):
    data = dataset(project, source)
    columns, rows = detail_table(data)
    return {"columns": columns, "rows": rows, "insight": insight(data),
            "note": ("แท่งซ้ายคือสัดส่วนรายการตามระดับความตรงของการค้นหา แท่งขวาคือคำที่ผู้ใช้กรอก"
                     "แต่ไม่พบในชื่อสินค้า ยิ่งยาวยิ่งควรเพิ่มเป็นคำพ้องหรือเพิ่มข้อมูลสินค้า"),
            "chart_data": data}


def chart(result, fig):
    draw_chart(fig, result["chart_data"])


def draw_chart(fig, data, title=None):
    """Match levels (one 100% bar) and the words not found. Returns hover targets."""
    lines = data["lines"]
    if not lines:
        empty_chart(fig.add_subplot(111), insight(data))
        return []
    words = data["missing_words"][:TOP_WORDS]
    grid = fig.add_gridspec(1, 2, width_ratios=(1, 1.1) if words else (1, 0.001), wspace=0.5)
    ax = fig.add_subplot(grid[0, 0])
    total, left, targets = len(lines), 0.0, []
    for level in LEVELS:
        count = data["levels"][level]
        width = count / total * 100
        bar = ax.barh([0], [width], left=left, color=LEVEL_COLORS[level], edgecolor="white",
                      linewidth=2, height=0.55, label=level)[0]
        if count:
            targets.append((bar, {"level": level, "count": count, "total": total,
                                  "pct": width}))
        if width >= 9:
            ax.text(left + width / 2, 0, f"{count}\n({width:.0f}%)", ha="center",
                    va="center", fontsize=9, color=LEVEL_INK[level])
        left += width
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    ax.set_yticks([])
    ax.set_ylim(-0.9, 0.9)
    ax.set_title(f"ระดับความตรงของการค้นหา ({total} รายการ)", loc="left", fontsize=10,
                 color=TEXT)
    style_axes(ax)
    ax.grid(False)
    ax.legend(fontsize=9, frameon=False, ncol=3, loc="upper left", bbox_to_anchor=(0, -0.18))
    if words:
        wx = fig.add_subplot(grid[0, 1])
        names = [w for w, _ in reversed(words)]
        counts = [n for _, n in reversed(words)]
        bars = wx.barh(names, counts, color="#E8833A", height=0.6)
        for bar, (w, n) in zip(bars, reversed(words)):
            wx.text(bar.get_width(), bar.get_y() + bar.get_height() / 2, f" {n}",
                    va="center", fontsize=9, color=TEXT)
            targets.append((bar, {"word": w, "count": n}))
        wx.set_title("คำที่ไม่พบในชื่อสินค้า (จำนวนรายการ)", loc="left", fontsize=10, color=TEXT)
        wx.set_xlim(0, max(counts) * 1.25)
        wx.set_ylim(-0.6, max(len(words), 4) - 0.4)  # bars stay thin with few words
        wx.xaxis.get_major_locator().set_params(integer=True)
        style_axes(wx)
        wx.tick_params(axis="y", labelsize=9, labelcolor=TEXT, length=0)
    if title:
        fig.suptitle(title, x=0.01, ha="left", fontsize=12, color=TEXT)
    fig.set_size_inches(10, max(2.6, 0.32 * len(words) + 1.6) + (0.4 if title else 0))
    fig.subplots_adjust(left=0.04, right=0.97, bottom=0.3 if not words else 0.22,
                        top=0.8 if title else 0.88)
    return targets
