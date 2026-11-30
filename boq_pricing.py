"""Prices for BOQ lines: cheapest store per line, and the analysis summary.

Read-only: this module only reads the price tables (master_product and its prices,
see db.PRICES) and user_input_line.
Used by app_gui.py (tabs "กรอกข้อมูล" and "ผลวิเคราะห์").

How a line gets its price (the cheapest one wins):
  1. Store prices (source RETAIL). A line linked to a store product (one material,
     master_product) is compared with every store's price of it (material_prices_long). A line linked to a TPSO product is
     compared with store products that have the same commodity_code.
  2. Otherwise, a line linked to a TPSO product uses the TPSO price + VAT 7%.

The line's own unit (e.g. from an uploaded file) always wins: a price in another unit
is converted to the line's unit when convert_unit() knows how (ตัน -> ถุง 50 กก.,
เส้น = ท่อน, 100 ก้อน/ถุง -> ก้อน, steel bars by weight, ...), and the conversion is
shown next to the price. A price that cannot be converted is not compared.
  3. Otherwise, the unit price the user typed (for example from a CSV file).

Prices whose price_basis is 'estimate' (not checked against the store) are used like
other prices but flagged, so the window can label them "ราคาประมาณ".

Uploaded lines are linked automatically only when the match is sure (match_product:
every keyword and size of the name in the product name, unit convertible, one material
left; store before TPSO). Other lines without any store price can be matched by name
(similar_store_items): the window suggests store products with a similar name, and
links one only after the user confirms it. similar_products does the same over every
product_name in master_product (stores and TPSO); the window uses it.

Search (find_products) ignores Thai tone marks and spaces, and also finds names that
use a word with the same meaning (SYNONYMS), e.g. "ท่อ PVC" also finds "ท่อ พีวีซี".
"""

import re

from decimal import Decimal

from db import PRICES, RETAIL_PRICES, TPSO_PRICES, query

VAT = Decimal("1.07")
CENT = Decimal("0.01")
TPSO_LABEL = "ราคากลาง สนค."
TYPED_LABEL = "ราคาที่กรอก"
NO_CATEGORY = "อื่น ๆ"
ESTIMATE_BASIS = "estimate"
ESTIMATE_LABEL = "ราคาประมาณ"
AVAILABILITY_TH = {"not_sold": "ร้านนี้ไม่ขาย", "quote_only": "ต้องขอใบเสนอราคา",
                   "not_found": "ไม่พบสินค้า"}


def with_vat(price):
    return None if price is None else (Decimal(price) * VAT).quantize(CENT)


# ---------- lookups ----------

def stores():
    """Store names that have retail prices, in the order they were loaded."""
    rows = query("SELECT store_name FROM material_prices_long GROUP BY store_name ORDER BY store_name")
    return [row["store_name"] for row in rows]


def estimate_stores():
    """Stores whose every price is an estimate (price_basis = 'estimate')."""
    rows = query("SELECT store_name FROM material_prices_long GROUP BY store_name"
                 " HAVING SUM(price IS NOT NULL) > 0"
                 " AND SUM(price IS NOT NULL AND NOT (price_basis <=> %s)) = 0",
                 (ESTIMATE_BASIS,))
    return {row["store_name"] for row in rows}


def source_info():
    """What the price data covers, for the status line."""
    tpso = query("SELECT MAX(price_period) AS period, COUNT(DISTINCT product_id) AS n FROM " + TPSO_PRICES)[0]
    retail = query("SELECT COUNT(DISTINCT store_name) AS stores, MAX(retrieved_date) AS retrieved"
                   " FROM material_prices_long")[0]
    return {"tpso_period": tpso["period"], "tpso_count": tpso["n"],
            "store_count": retail["stores"], "retrieved": retail["retrieved"]}


def search_materials(text, limit=8):
    """Priced products whose name contains text, cheapest first.

    Returns (rows, more): rows has at most `limit` items; more is True when there are
    further matches (the user should type a longer word).
    """
    text = (text or "").strip()
    if not text:
        return [], False
    rows = query(
        "SELECT product_id, source, store_name, item_id, category, product_name, unit, price"
        " FROM " + PRICES + " WHERE product_name LIKE %s AND price IS NOT NULL"
        " ORDER BY price, product_id, store_name LIMIT %s", (f"%{text}%", int(limit) + 1))
    return rows[:limit], len(rows) > limit


# ---------- search ----------

# Words that mean the same thing in material names (English / Thai / spellings / trade names).
SYNONYMS = (
    ("PVC", "พีวีซี"), ("UPVC", "ยูพีวีซี"), ("HDPE", "เอชดีพีอี"), ("PPR", "พีพีอาร์"),
    ("LED", "แอลอีดี"), ("ก๊อก", "วาล์ว", "faucet"), ("สุขภัณฑ์", "ชักโครก", "โถส้วม"),
    ("อ่างล้างหน้า", "อ่างล้างมือ", "ลาวาโบ"), ("ฝักบัว", "shower"),
    ("ถังเก็บน้ำ", "แท็งก์น้ำ", "แทงค์น้ำ"),
    ("อิฐมวลเบา", "คอนกรีตมวลเบา", "บล็อกมวลเบา", "มวลเบา"), ("บล็อก", "บล็อค"),
    ("ปูนซีเมนต์", "ซีเมนต์", "cement"), ("คอนกรีตผสมเสร็จ", "ปูนผสมเสร็จ", "readymix", "ready mix"),
    ("ยิปซั่ม", "ยิปซัม", "gypsum"), ("เมทัลชีท", "เมทัลชีต", "metal sheet"),
    ("แกรนิตโต้", "แกรนิโต้", "granito"), ("อะคริลิก", "อะคริลิค", "อะครีลิค", "acrylic"),
    ("ทินเนอร์", "thinner"),
    ("เหล็กข้ออ้อย", "เหล็กเส้นกลมผิวข้ออ้อย", "เหล็กเส้นข้ออ้อย"), ("ข้ออ้อย", "SD40", "SD.40", "DB"),
    ("เหล็กเส้นกลม", "เหล็กเส้นกลมผิวเรียบ", "เหล็กกลม"), ("SR24", "SR.24", "RB"),
    ("ตะปู", "nail"), ("สกรู", "screw"), ("น็อต", "nut"), ("ไม้อัด", "plywood"),
    ("ใยแก้ว", "ฉนวน", "insulation"),
)
_MARKS = re.compile("[\u0E47-\u0E4C]")
_SPACES = re.compile(r"\s+")
_catalogue_rows = None


def normalize(text):
    """Search form of a name: lower case, no spaces, no Thai tone marks / ไม้ไต่คู้ / การันต์.

    So ก๊อก, ก็อก, ก้อก and "ก๊อก น้ำ" all match "ก๊อกน้ำ".
    """
    text = str(text or "").lower().replace("\u0e4d\u0e32", "\u0e33")
    return _SPACES.sub("", _MARKS.sub("", text))


def expand_query(text):
    """[(search form, word used)]: the query first, then versions with a known word
    swapped for a word with the same meaning (word used is that new word)."""
    out = [(normalize(text), "")]
    for group in SYNONYMS:
        words = [(normalize(word), word) for word in group]
        for current, _label in list(out):
            for word, _ in words:
                if len(word) >= 2 and word in current:
                    for alt, alt_label in words:
                        variant = current.replace(word, alt)
                        if all(variant != v for v, _ in out) and len(out) < 40:
                            out.append((variant, alt_label))
    return out


def _catalogue():
    """Every priced product (TPSO and stores), read once; the price tables do not change
    while the program runs."""
    global _catalogue_rows
    if _catalogue_rows is None:
        rows = query(
            "SELECT product_id, source, store_name, item_id, category, product_name, unit,"
            " price, price_basis FROM " + PRICES + " WHERE price IS NOT NULL"
            " ORDER BY product_id, store_name")
        for row in rows:
            row["search_name"] = normalize(row["product_name"])
            row["raw_name"] = row["product_name"].lower()
        _catalogue_rows = rows
    return _catalogue_rows


def clear_search_cache():
    global _catalogue_rows
    _catalogue_rows = None


def find_products(text, limit=8):
    """Priced products matching text, best matches first.

    Order: store prices before TPSO; names containing the query itself before names
    found only through a synonym; exact spelling before tone-mark-free matches; names
    that start with the query; then cheaper first.

    Returns {"rows", "total", "store_count", "tpso_count", "synonyms"}: rows has at most
    `limit` items; synonyms lists the words used through SYNONYMS that found something.
    """
    query_form = normalize(text)
    empty = {"rows": [], "total": 0, "store_count": 0, "tpso_count": 0, "synonyms": []}
    if not query_form:
        return empty
    raw = str(text).strip().lower()
    alternatives = expand_query(text)[1:]
    matched, used = [], []
    for row in _catalogue():
        name = row["search_name"]
        direct = query_form in name
        found_by = [label for alt, label in alternatives if alt in name]
        if not direct and not found_by:
            continue
        for label in found_by:
            if label not in used:
                used.append(label)
        matched.append((0 if row["source"] == "RETAIL" else 1, 0 if direct else 1,
                        0 if raw in row["raw_name"] else 1, 0 if name.startswith(query_form) else 1,
                        row["price"], (row["product_id"], row["store_name"]), row))
    matched.sort(key=lambda m: m[:6])
    rows = [m[-1] for m in matched]
    store_count = sum(1 for r in rows if r["source"] == "RETAIL")
    return {"rows": rows[:max(int(limit), 0)], "total": len(rows), "store_count": store_count,
            "tpso_count": len(rows) - store_count, "synonyms": used}


# ---------- unit conversion (the line's unit is the one that counts) ----------

# Different spellings of the same unit.
UNIT_ALIASES = {
    "ตร.ม.": ("ตร.ม.", "ตรม.", "ตรม", "ตารางเมตร", "m2", "ม2", "sq.m."),
    "ลบ.ม.": ("ลบ.ม.", "ลบม.", "คิว", "ลูกบาศก์เมตร", "m3", "ม3"),
    "เมตร": ("เมตร", "ม.", "m"),
    "กก.": ("กก.", "กก", "กิโลกรัม", "kg"),
    "ตัน": ("ตัน", "ton"),
}
# Units that mean the same amount for the same product (1 = 1).
SAME_AMOUNT = (("เส้น", "ท่อน"), ("หลอด", "ดวง"))
# Units that count single pieces; treated as 1 = 1 but marked as an assumption.
PIECE_UNITS = ("ชุด", "ตัว", "อัน", "ดวง", "หลอด", "เครื่อง", "ชิ้น", "บาน", "ใบ", "ตู้", "หลัง",
               "ผืน", "แผ่น", "ก้อน", "ม้วน", "ถัง", "ถุง", "กระป๋อง", "แกลลอน")
# Steel bar weight in kg per metre (มอก. 20 / 24); other sizes use d * d / 162.
BAR_KG_PER_M = {6: 0.222, 9: 0.499, 10: 0.617, 12: 0.888, 16: 1.578, 20: 2.466, 25: 3.853}

_KG = re.compile(r"(\d+(?:\.\d+)?)\s*(?:กก|kg)", re.I)
_MM = re.compile(r"(\d+(?:\.\d+)?)\s*(?:มม|mm)", re.I)
_LENGTH_M = re.compile(r"(?:ยาว|x|×)\s*(\d+(?:\.\d+)?)\s*(?:ม\.|เมตร|m\b)", re.I)
_CM_SIZE = re.compile(r"(\d+(?:\.\d+)?)\s*[x×*]\s*(\d+(?:\.\d+)?)(?:\s*[x×*]\s*\d+(?:\.\d+)?)?\s*ซม")
_PACK_UNIT = re.compile(r"^(\d+(?:\.\d+)?)\s*(\S+?)\s*/\s*(\S+)$")


def unit_key(unit):
    """One spelling per unit: 'ตารางเมตร' -> 'ตร.ม.', 'คิว' -> 'ลบ.ม.'."""
    text = str(unit or "").strip().lower()
    for key, spellings in UNIT_ALIASES.items():
        if text in (s.lower() for s in spellings):
            return key
    return text


def _num(text):
    value = Decimal(text)
    return int(value) if value == value.to_integral() else value.normalize()


def convert_unit(line_unit, price_unit, line_text="", product_name="", _reverse=True):
    """How many price units one line unit is.

    Returns (factor, how, assumed) so that price per line unit = price * factor, or
    None when there is no safe way. Pack sizes (50 กก., 20×60 ซม., 100 เมตร, bar size)
    are read first from the text of whichever side is the bag/bar/block: line_text for
    the line's unit, product_name when the conversion runs the other way round. how: short Thai text shown to the user, e.g.
    "ถุง 50 กก. = 0.05 ตัน". assumed: True when two piece units are taken as equal.
    """
    want, have = unit_key(line_unit), unit_key(price_unit)
    if not want or not have:
        return None
    if want == have:
        return Decimal(1), "", False
    for group in SAME_AMOUNT:
        if want in group and have in group:
            return Decimal(1), f"1 {line_unit} = 1 {price_unit}", False
    texts = [str(line_text or ""), str(product_name or "")]
    # weight: ตัน <-> กก.
    if (want, have) == ("กก.", "ตัน"):
        return Decimal("0.001"), "1 กก. = 0.001 ตัน", False
    if (want, have) == ("ตัน", "กก."):
        return Decimal(1000), "1 ตัน = 1,000 กก.", False
    # a bag/box that holds N kg, priced per ton or per kg
    if have in ("ตัน", "กก.") and want not in ("เส้น", "ท่อน"):
        for text in texts:
            match = _KG.search(text)
            if match:
                kg = Decimal(match.group(1))
                factor = kg / 1000 if have == "ตัน" else kg
                return factor, f"{line_unit} {_num(kg)} กก. = {_num(factor)} {price_unit}", False
    # steel bar priced by weight: bar diameter (มม.) and length (ม.) -> kg
    if have in ("ตัน", "กก.") and want in ("เส้น", "ท่อน"):
        for text in texts:
            size, length = _MM.search(text), _LENGTH_M.search(text)
            if size and length:
                d, metres = Decimal(size.group(1)), Decimal(length.group(1))
                per_m = Decimal(str(BAR_KG_PER_M.get(int(d), round(float(d * d) / 162, 3))))
                kg = (per_m * metres).quantize(Decimal("0.001"))
                factor = kg / 1000 if have == "ตัน" else kg
                return (factor, f"เหล็ก {_num(d)} มม. {per_m} กก./ม. × {_num(metres)} ม. = "
                                f"{_num(kg)} กก.", False)
    # a price unit like "100 ก้อน/ถุง"
    pack = _PACK_UNIT.match(str(price_unit or "").strip())
    if pack:
        count, single, bundle = Decimal(pack.group(1)), unit_key(pack.group(2)), unit_key(pack.group(3))
        if want == single:
            return 1 / count, f"ราคาต่อ {price_unit} ÷ {_num(count)} = ราคาต่อ{line_unit}", False
        if want == bundle:
            return Decimal(1), f"1 {line_unit} = {price_unit}", False
    # a roll or bar of N metres, priced per metre
    if have == "เมตร" and want in PIECE_UNITS + ("เส้น", "ท่อน"):
        for text in texts:
            match = re.search(r"(\d+(?:\.\d+)?)\s*(?:เมตร|ม\.|m\b)", text)
            if match:
                metres = Decimal(match.group(1))
                return metres, f"{line_unit}ละ {_num(metres)} เมตร", False
    # a block or tile of W x H cm, priced per square metre
    if have == "ตร.ม." and want in ("ก้อน", "แผ่น", "ชิ้น"):
        for text in texts:
            match = _CM_SIZE.search(text)
            if match:
                w, h = Decimal(match.group(1)), Decimal(match.group(2))
                area = (w * h / 10000).quantize(Decimal("0.0001"))
                return area, f"{line_unit}ละ {_num(w)}×{_num(h)} ซม. = {_num(area)} ตร.ม.", False
    # the other way round (line in กก. / ตร.ม. / เมตร, price per bag / block / roll)
    if _reverse:
        back = convert_unit(price_unit, line_unit, product_name, line_text, _reverse=False)
        if back is not None and not back[2] and back[0]:
            return 1 / back[0], back[1], False
    # two units that both count pieces: assume one is one, and say so
    if want in PIECE_UNITS and have in PIECE_UNITS:
        return Decimal(1), f"ถือว่า 1 {line_unit} = 1 {price_unit}", True
    return None


# ---------- similar store items (suggestions; the user confirms) ----------

SIMILAR_MIN_SCORE = 0.25  # below this a suggestion is more likely wrong than right
_SIZE = re.compile(r"(\d+(?:[.,]\d+)?)\s*[x×*]\s*(\d+(?:[.,]\d+)?)")


def _similar_form(text):
    """normalize() plus sizes written the same way (60×60, 60 x 60 -> 60x60)."""
    text = _SIZE.sub(lambda m: f"{m.group(1)}x{m.group(2)}", str(text or "").lower())
    return normalize(text)


def _trigrams(text):
    text = _similar_form(text)
    return {text[i:i + 3] for i in range(max(len(text) - 2, 0))} or ({text} if text else set())


def similarity(a, b):
    """0..1 from the 3-letter pieces two names share: the average of Jaccard (shared /
    all) and coverage of the BOQ text a (shared / pieces of a), so a short BOQ name is
    not penalised for the store's longer product name."""
    first, second = _trigrams(a), _trigrams(b)
    if not first or not second:
        return 0.0
    shared = len(first & second)
    return (shared / len(first | second) + shared / len(first)) / 2


def similar_store_items(name, unit, note=None, limit=3, min_score=SIMILAR_MIN_SCORE):
    """Store products whose name looks like a BOQ line, for the user to confirm.

    Any unit: the line's unit stays, and each suggestion says how its price converts
    to that unit (line_price, converted), or that it cannot (line_price None). Only
    products with at least one store price. One suggestion per material:
    product_id is the material (master_product), which links the line to every
    store's price of it; min_price is the cheapest store. Best match first; the same unit wins a tie.
    """
    text = " ".join(part for part in (name, note) if part)
    forms = [form for form, _ in expand_query(_similar_form(text))]  # PVC = พีวีซี, ...
    # the first letters of the line's name (or a synonym of it) must appear in the product
    # name, so a shared size such as "1/2 นิ้ว" alone does not make a suggestion
    heads = {form[:3] for form, _ in expand_query(_similar_form(name)) if len(form) >= 3}
    rows = query(
        "SELECT product_id, store_name, item_id, product_name, unit, price, price_basis"
        " FROM " + RETAIL_PRICES + " WHERE price IS NOT NULL ORDER BY product_id, store_name")
    items = {}
    for row in rows:
        items.setdefault(row["product_id"], []).append(row)
    found = []
    for item_rows in items.values():
        cheapest = min(item_rows, key=lambda r: (r["price"], r["store_name"]))
        product_form = _similar_form(cheapest["product_name"])
        if heads and not any(head in product_form for head in heads):
            continue
        score = max(similarity(form, cheapest["product_name"]) for form in forms)
        if score >= min_score:
            conversion = convert_unit(unit, cheapest["unit"], text, cheapest["product_name"])
            found.append({
                "same_unit": unit_key(unit) == unit_key(cheapest["unit"]),
                "line_price": (None if conversion is None else
                               (Decimal(cheapest["price"]) * conversion[0]).quantize(CENT)),
                "converted": "" if conversion is None else conversion[1],
                "assumed": bool(conversion and conversion[2]),
                "product_id": cheapest["product_id"], "item_id": cheapest["item_id"],
                "name": cheapest["product_name"], "unit": cheapest["unit"], "score": score,
                "store_count": len({r["store_name"] for r in item_rows}),
                "min_price": cheapest["price"],
                "estimate_only": all(r["price_basis"] == ESTIMATE_BASIS for r in item_rows)})
    found.sort(key=lambda f: (-f["score"], not f["same_unit"], f["min_price"]))
    return found[:max(int(limit), 0)]


_trigram_cache = {}


def similar_products(name, unit, note=None, limit_each=3, min_score=SIMILAR_MIN_SCORE,
                     sources=("RETAIL", "TPSO")):
    """Products whose product_name (master_product, stores and TPSO) looks like a BOQ
    line, for the user to confirm. Nothing is linked here.

    The score is the best of the name alone and the name with its note, so a long note
    never hides a product the name alone would find. One suggestion per product
    (a store material links the line to every store's price of it, cheapest shown); each TPSO product is its own suggestion, priced + VAT. At most
    limit_each store and limit_each TPSO suggestions, best score first. Each has
    source ("RETAIL"/"TPSO"), product_id, name, unit, price (TPSO with VAT), score,
    store_count and line_price / converted (price per line unit, None if no conversion).
    """
    text = " ".join(part for part in (name, note) if part)
    boq_name = boq_wording(name)  # "ตงเหล็ก C" -> "เหล็กตัวซี", "RB 6" -> "เหล็กเส้นกลม SR 6"
    forms = {form for source in (name, boq_name, text)
             for form, _ in expand_query(_similar_form(source))}
    heads = {form[:3] for source in (name, boq_name)
             for form, _ in expand_query(_similar_form(source)) if len(form) >= 3}
    sizes = _numbers(name)
    if not heads:
        return []
    groups = {}
    for row in _catalogue():
        if not any(head in row["search_name"] for head in heads):
            continue
        groups.setdefault((row["source"], row["product_id"]), []).append(row)  # one per product
    found = {"RETAIL": [], "TPSO": []}
    for (source, _), rows in groups.items():
        cheapest = min(rows, key=lambda r: (r["price"], r["store_name"]))
        grams = _trigram_cache.get(cheapest["product_id"])
        if grams is None:
            grams = _trigram_cache[cheapest["product_id"]] = _trigrams(cheapest["product_name"])
        score = max(_score(_trigrams(form), grams) for form in forms)
        if score < min_score:
            continue
        price = cheapest["price"] if source == "RETAIL" else with_vat(cheapest["price"])
        conversion = convert_unit(unit, cheapest["unit"], text, cheapest["product_name"])
        found[source].append({
            "source": source, "product_id": cheapest["product_id"], "item_id": cheapest["item_id"],
            "name": cheapest["product_name"], "unit": cheapest["unit"], "price": price,
            "min_price": price, "score": score,
            "same_unit": unit_key(unit) == unit_key(cheapest["unit"]),
            "line_price": (None if conversion is None else
                           (Decimal(price) * conversion[0]).quantize(CENT)),
            "converted": "" if conversion is None else conversion[1],
            "assumed": bool(conversion and conversion[2]),
            "sizes": len(sizes & _numbers(cheapest["product_name"])),
            "store_count": len({r["store_name"] for r in rows}) if source == "RETAIL" else 0,
            "estimate_only": all(r["price_basis"] == ESTIMATE_BASIS for r in rows)})
    picked = []
    for source in sources:
        found[source].sort(key=lambda f: (-f["score"], -f["sizes"], f["line_price"] is None,
                                          not f["same_unit"], f["price"]))
        picked += found[source][:max(int(limit_each), 0)]
    return sorted(picked, key=lambda f: -f["score"])


def _score(first, second):
    if not first or not second:
        return 0.0
    shared = len(first & second)
    return (shared / len(first | second) + shared / len(first)) / 2


# ---------- automatic matching when a file is uploaded ----------

# BOQ wording -> the words used in price names (applied before keywords are taken)
BOQ_TERMS = (
    (re.compile(r"^\s*(?:งาน|ค่า)(?=\S)"), ""),                  # "งานทรายหยาบ" -> "ทรายหยาบ"
    (re.compile(r"\bRB\s*(?=\d)", re.I), "เหล็กเส้นกลม SR "),     # RB 6 = round bar SR24
    (re.compile(r"\bDB\s*(?=\d)", re.I), "เหล็กข้ออ้อย "),       # DB 12 = deformed bar
    (re.compile(r"เหล็กเสริม"), " "),                              # "reinforcing" says nothing more
    (re.compile(r"(?:ตง|แป|อกไก่|จันทัน)?\s*เหล็ก\s*(?:รูปตัว\s*)?C\b", re.I), "เหล็กตัวซี "),
)
# words that only describe sizes or units; the numbers next to them are checked instead
MATCH_STOPWORDS = {"มม", "ซม", "ม", "เมตร", "กก", "นิ้ว", "หนา", "ยาว", "ขนาด", "สำหรับ", "ชนิด",
                   "x", "mm", "cm", "kg", "ksc", "ศก", "ตรม", "ลบม", "เบอร์"}
_WORD = re.compile(r"[A-Za-z]+|[\u0E00-\u0E7F]+")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _numbers(text):
    return {Decimal(n).normalize() for n in _NUMBER.findall(str(text or "").replace(",", ""))}


def boq_wording(name):
    """A BOQ line name in the words price names use (BOQ_TERMS)."""
    text = str(name or "")
    for pattern, replacement in BOQ_TERMS:
        text = pattern.sub(replacement, text)
    return text.strip()


def match_keywords(name):
    """(keywords, sizes) of a BOQ line name, after BOQ_TERMS."""
    sizes = _numbers(name)
    text = boq_wording(name)
    stop = {normalize(w) for w in MATCH_STOPWORDS}
    words = [normalize(w) for w in _WORD.findall(text)]
    return [w for w in words if len(w) >= 2 and w not in stop], sizes


def match_product(name, unit, note=None, sources=("RETAIL", "TPSO")):
    """The price product to link an uploaded line to, or None when not sure.

    Sure means: every keyword of the name (or a word with the same meaning, SYNONYMS)
    is in the product name, every number of the name (sizes such as 6 มม., 150x75) is
    a number in the product name, the product's unit converts to the line's unit, and
    only one material is left. Store products come first (the line is then compared
    across all stores); TPSO is used only when no store sells it. Returns
    {"product_id", "source", "name", "unit", "converted"} or None.
    """
    keywords, sizes = match_keywords(name)
    if not keywords:
        return None
    variants = [[form for form, _ in expand_query(word)] for word in keywords]
    text = " ".join(part for part in (name, note) if part)
    found = {"RETAIL": {}, "TPSO": {}}
    for row in _catalogue():
        product = row["search_name"]
        if not all(any(form in product for form in forms) for forms in variants):
            continue
        if not sizes <= _numbers(row["product_name"]):
            continue
        conversion = convert_unit(unit, row["unit"], text, row["product_name"])
        if conversion is None:
            continue
        found[row["source"]].setdefault(row["product_id"], []).append((row, conversion))
    for source in sources:
        if len(found[source]) == 1:  # one material only, otherwise the user chooses
            rows = next(iter(found[source].values()))
            row, conversion = min(rows, key=lambda rc: (rc[0]["price"], rc[0]["store_name"]))
            return {"product_id": row["product_id"], "source": source, "name": row["product_name"],
                    "unit": row["unit"], "converted": conversion[1]}
        if found[source]:
            return None  # several materials fit: ambiguous, do not guess
    return None


# ---------- pricing ----------

def priced_lines(batch_id, store_names=None):
    """All lines of a batch with per-store prices, the chosen price and the line total."""
    lines = query(
        "SELECT l.line_id, l.line_no, l.item_name, l.unit, l.quantity, l.unit_price, l.note,"
        " l.product_id, l.link_method, p.source, p.item_id, p.commodity_code, p.category,"
        " p.unit AS product_unit"
        " FROM user_input_line l LEFT JOIN master_product p ON p.product_id = l.product_id"
        " WHERE l.batch_id = %s ORDER BY l.line_no", (batch_id,))
    if store_names is None:
        store_names = stores()
    item_ids = sorted({l["item_id"] for l in lines if l["source"] == "RETAIL" and l["item_id"]})
    codes = sorted({l["commodity_code"] for l in lines if l["commodity_code"]})
    retail = _retail_rows(item_ids, codes)
    tpso = _tpso_rows(codes)
    result = []
    for line in lines:
        if line["source"] == "RETAIL" and line["item_id"]:
            candidates = [r for r in retail if r["item_id"] == line["item_id"]]
        elif line["source"] == "TPSO" and line["commodity_code"]:
            candidates = [r for r in retail if r["commodity_code"] == line["commodity_code"]]
        else:
            candidates = []
        result.append(price_line(line, candidates, tpso.get(line["commodity_code"]), store_names))
    return result


def price_line(line, retail_rows, tpso_row, store_names):
    """Work out one line's prices. Pure function (no database), so it is easy to test.

    line: a row of priced_lines' query. retail_rows: store price rows (RETAIL_PRICES) that
    may match it. tpso_row: the TPSO row for its commodity_code, or None.
    """
    unit = line["unit"]
    line_text = " ".join(str(part) for part in (line["item_name"], line.get("note")) if part)
    per_store = []
    for store in store_names:
        rows = [r for r in retail_rows if r["store_name"] == store]
        priced = [r for r in rows if r["price"] is not None]
        row = min(priced, key=lambda r: r["price"]) if priced else (rows[0] if rows else None)
        entry = {"store": store, "price": None, "status": "", "note": "", "estimate": False,
                 "converted": "", "assumed": False, "original": None}
        if row is None:
            entry["status"] = "ไม่มีข้อมูลจากร้านนี้"
        elif row["price"] is None:
            entry["status"] = AVAILABILITY_TH.get(row["availability"], row["availability"] or "")
            entry["note"] = row["note"] or ""
        else:
            conversion = convert_unit(unit, row["unit"], line_text, row.get("product_name", ""))
            if conversion is None:
                entry["status"] = f"ราคาเป็นหน่วย {row['unit']} แปลงเป็น{unit}ไม่ได้"
            else:
                factor, how, assumed = conversion
                entry["price"] = (Decimal(row["price"]) * factor).quantize(CENT)
                entry["note"] = row["note"] or ""
                entry["estimate"] = row.get("price_basis") == ESTIMATE_BASIS
                if how:
                    entry["converted"], entry["assumed"] = how, assumed
                    entry["original"] = (row["price"], row["unit"])
        per_store.append(entry)

    tpso = None
    if tpso_row and tpso_row["price"] is not None:
        tpso = {"price": tpso_row["price"], "price_vat": with_vat(tpso_row["price"]),
                "unit": tpso_row["unit"], "name": tpso_row["product_name"],
                "period": tpso_row["price_period"], "line_price": None, "converted": "",
                "assumed": False}
        conversion = convert_unit(unit, tpso_row["unit"], line_text, tpso_row["product_name"])
        if conversion is not None:
            factor, how, assumed = conversion
            tpso["line_price"] = (tpso["price_vat"] * factor).quantize(CENT)
            tpso["converted"], tpso["assumed"] = how, assumed

    comparable = [s for s in per_store if s["price"] is not None]
    best = None
    if comparable:
        cheapest = min(comparable, key=lambda s: s["price"])
        best = {"kind": "store", "label": cheapest["store"], "price": cheapest["price"]}
    elif line["source"] == "TPSO" and tpso and tpso["line_price"] is not None:
        best = {"kind": "tpso", "label": TPSO_LABEL, "price": tpso["line_price"]}
        if tpso["converted"]:  # price converted to the line's unit
            best.update(converted=tpso["converted"], assumed=tpso["assumed"])
    elif line["unit_price"] is not None:
        best = {"kind": "typed", "label": TYPED_LABEL, "price": line["unit_price"]}

    quantity = Decimal(line["quantity"])
    return {
        "line_id": line["line_id"], "line_no": line["line_no"], "item_name": line["item_name"],
        "unit": unit, "quantity": quantity, "unit_price": line["unit_price"],
        "note": line["note"], "product_id": line["product_id"], "source": line["source"],
        "link_method": line.get("link_method"),
        "item_id": line["item_id"], "category": line["category"] or NO_CATEGORY,
        "stores": per_store, "store_count_priced": len(comparable), "tpso": tpso, "best": best,
        "total": (best["price"] * quantity).quantize(CENT) if best else None,
    }


def summarize(lines, store_names):
    """Numbers for the analysis tab, from priced_lines' result."""
    priced = [l for l in lines if l["best"]]
    total = sum((l["total"] for l in priced), Decimal("0"))
    multi = [l for l in lines if l["store_count_priced"] >= 2]
    wins = {store: 0 for store in store_names}
    for line in multi:
        wins[line["best"]["label"]] += 1
    store_stats = []
    for store in store_names:
        amount, count = Decimal("0"), 0
        for line in multi:
            price = _store_price(line, store)
            if price is not None:
                amount += price * line["quantity"]
                count += 1
        store_stats.append({"store": store, "total": amount.quantize(CENT), "count": count,
                            "complete": bool(multi) and count == len(multi)})
    categories = {}
    for line in priced:
        categories[line["category"]] = categories.get(line["category"], Decimal("0")) + line["total"]
    return {
        "count": len(lines), "priced": len(priced), "total": total,
        "multi": len(multi), "wins": wins, "store_stats": store_stats,
        "complete_stores": sorted((s for s in store_stats if s["complete"]),
                                  key=lambda s: s["total"]),
        "categories": sorted(categories.items(), key=lambda kv: kv[1], reverse=True),
    }


# ---------- helpers ----------

def _store_price(line, store):
    for entry in line["stores"]:
        if entry["store"] == store:
            return entry["price"]
    return None


def _placeholders(values):
    return ", ".join(["%s"] * len(values))


def _retail_rows(item_ids, codes):
    conditions, params = [], []
    if item_ids:
        conditions.append(f"item_id IN ({_placeholders(item_ids)})")
        params += item_ids
    if codes:
        conditions.append(f"commodity_code IN ({_placeholders(codes)})")
        params += codes
    if not conditions:
        return []
    return query(
        "SELECT product_id, store_name, item_id, commodity_code, product_name, unit, price,"
        " availability, note, price_basis"
        " FROM " + RETAIL_PRICES + " WHERE (" + " OR ".join(conditions) + ")"
        " ORDER BY product_id, store_name", tuple(params))


def _tpso_rows(codes):
    if not codes:
        return {}
    rows = query(
        "SELECT commodity_code, product_name, unit, price, price_period FROM " + TPSO_PRICES +
        f" WHERE commodity_code IN ({_placeholders(codes)})"
        " ORDER BY price_period", tuple(codes))
    return {row["commodity_code"]: row for row in rows}  # latest period wins
