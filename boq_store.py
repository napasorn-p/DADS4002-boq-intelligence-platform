"""BOQ input: create, read, update and delete user batches and lines.

Shared by the GUI (app_gui.py) and any CLI menu. Users may change only
user_input_batch and user_input_line. The price tables (master_product,
tpso_price, material_prices_long) are read here, never written.

A batch is one BOQ input session: typed in by hand (input_method 'manual') or
uploaded from a file ('csv': a CSV or an Excel .xlsx file; the schema's input_method
has no separate value for Excel, and file_name keeps the real file name). Status flow:
draft / validated / has_error,
then confirmed. A confirmed batch is locked; set it back to draft to edit it.
"""

import csv
import io
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from db import LATEST_PRICES, PRICES, TPSO_PRICES, get_connection, query
from logger import get_logger

log = get_logger("boq_store")  # every change is also written to logs/app.log

STATUSES = ("draft", "validated", "has_error", "confirmed")
EXCEL_SUFFIXES = (".xlsx", ".xlsm")

# CSV columns. Only item_name, unit and quantity are required. Header names are
# matched case-insensitively; the aliases accept the older templates/boq_template.csv.
CSV_COLUMNS = ("item_name", "unit", "quantity", "unit_price", "commodity_code", "note")
CSV_ALIASES = {
    "item_name": ("item_name", "name", "รายการ", "ชื่อวัสดุ"),
    "unit": ("unit", "หน่วย"),
    "quantity": ("quantity", "qty", "จำนวน"),
    "unit_price": ("unit_price", "budget_unit_price", "price", "ราคาต่อหน่วย"),
    "commodity_code": ("commodity_code", "material_code", "รหัสสินค้า"),
    "note": ("note", "specification", "หมายเหตุ"),
}


# ---------- validation ----------

def clean_line(item_name, unit, quantity, unit_price=None, note=None):
    """Check one BOQ line. Returns (values, errors); errors is a list of Thai messages."""
    errors = []
    item_name = (item_name or "").strip()
    unit = (unit or "").strip()
    note = (note or "").strip() or None
    if not item_name:
        errors.append("ต้องมีชื่อรายการ")
    elif len(item_name) > 255:
        errors.append("ชื่อรายการยาวเกิน 255 ตัวอักษร")
    if not unit:
        errors.append("ต้องมีหน่วย")
    elif len(unit) > 30:
        errors.append("หน่วยยาวเกิน 30 ตัวอักษร")
    qty = _to_decimal(quantity)
    if qty is None:
        errors.append("จำนวนต้องเป็นตัวเลข")
    elif qty <= 0:
        errors.append("จำนวนต้องมากกว่า 0")
    price = None
    if unit_price not in (None, ""):
        price = _to_decimal(unit_price)
        if price is None:
            errors.append("ราคาต่อหน่วยต้องเป็นตัวเลข")
        elif price < 0:
            errors.append("ราคาต่อหน่วยติดลบไม่ได้")
    if note and len(note) > 500:
        errors.append("หมายเหตุยาวเกิน 500 ตัวอักษร")
    values = {"item_name": item_name, "unit": unit, "quantity": qty,
              "unit_price": price, "note": note}
    return values, errors


def _to_decimal(value):
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


# ---------- read-only price lookups ----------

def search_products(text, limit=100):
    """Find priced products whose name contains text (TPSO and retail)."""
    return query(
        "SELECT product_id, source, store_name, product_name, unit, price, price_period"
        " FROM " + PRICES + " WHERE product_name LIKE %s AND price IS NOT NULL"
        " ORDER BY source = 'RETAIL' DESC, product_name, store_name LIMIT %s",
        (f"%{text.strip()}%", int(limit)))


def product_by_code(commodity_code):
    """TPSO product for a 16-digit commodity code with its latest price, or None.
    product_id is the product (master_product.product_id)."""
    rows = query(
        "SELECT product_id, product_name, unit, price FROM " + TPSO_PRICES +
        " WHERE commodity_code = %s ORDER BY price_period DESC, product_id DESC LIMIT 1",
        (commodity_code.strip(),))
    return rows[0] if rows else None


# ---------- batches ----------

def list_batches():
    return query(
        "SELECT b.batch_id, b.project_name, b.input_method, b.file_name, b.created_by,"
        " b.created_at, b.total_rows, b.error_rows, b.status,"
        " COUNT(l.line_id) AS line_count,"
        " SUM(l.quantity * l.unit_price) AS total_amount"
        " FROM user_input_batch b LEFT JOIN user_input_line l ON l.batch_id = b.batch_id"
        " GROUP BY b.batch_id ORDER BY b.batch_id DESC")


def get_batch(batch_id):
    rows = query("SELECT * FROM user_input_batch WHERE batch_id = %s", (batch_id,))
    if not rows:
        raise ValueError(f"ไม่พบชุดข้อมูลหมายเลข {batch_id}")
    return rows[0]


def create_batch(project_name, created_by, input_method="manual", file_name=None):
    project_name = (project_name or "").strip() or None
    created_by = (created_by or "").strip()
    if not created_by:
        raise ValueError("ต้องระบุชื่อผู้บันทึก")
    if input_method not in ("manual", "csv"):
        raise ValueError("input_method ต้องเป็น manual หรือ csv")
    if input_method == "csv" and not file_name:
        raise ValueError("การนำเข้า CSV ต้องมีชื่อไฟล์")
    batch_id = _execute(
        "INSERT INTO user_input_batch (input_method, project_name, file_name, created_by, status)"
        " VALUES (%s, %s, %s, %s, 'draft')",
        (input_method, project_name, file_name, created_by))
    log.info("batch %s created by %s: %r (%s)", batch_id, created_by, project_name, input_method)
    return batch_id


def rename_batch(batch_id, project_name):
    _require_editable(batch_id)
    _execute("UPDATE user_input_batch SET project_name = %s WHERE batch_id = %s",
             ((project_name or "").strip() or None, batch_id))
    log.info("batch %s renamed to %r", batch_id, project_name)


def set_status(batch_id, status):
    if status not in STATUSES:
        raise ValueError(f"สถานะต้องเป็นหนึ่งใน {', '.join(STATUSES)}")
    get_batch(batch_id)
    _execute("UPDATE user_input_batch SET status = %s WHERE batch_id = %s", (status, batch_id))
    log.info("batch %s status -> %s", batch_id, status)


def delete_batch(batch_id):
    """Delete a batch and all its lines."""
    get_batch(batch_id)
    _execute("DELETE FROM user_input_batch WHERE batch_id = %s", (batch_id,))
    log.info("batch %s deleted with its lines", batch_id)


# ---------- lines ----------

def list_lines(batch_id):
    """Lines of a batch with the linked product's price (if any) and line totals.
    The product's price is its latest one (TPSO: latest month; a store material: the
    cheapest store, store_name)."""
    return query(
        "SELECT l.line_id, l.line_no, l.item_name, l.unit, l.quantity, l.unit_price, l.note,"
        " l.product_id, l.link_method, m.product_name, p.store_name, m.unit AS product_unit,"
        " p.price AS product_price, p.price_period,"
        " l.quantity * l.unit_price AS line_total,"
        " CASE WHEN m.unit = l.unit THEN l.quantity * p.price END AS product_total"
        " FROM user_input_line l LEFT JOIN master_product m ON m.product_id = l.product_id"
        " LEFT JOIN " + LATEST_PRICES + " ON p.product_id = l.product_id"
        " WHERE l.batch_id = %s ORDER BY l.line_no", (batch_id,))


# How a line got its product (user_input_line.link_method): 'auto' matched by name on
# upload, 'code' from a commodity code in the file, 'search' picked from the search box,
# 'suggestion' a similar product the user confirmed, 'manual' any other way.
# NULL when the line has no product (or was linked before this column existed).
LINK_METHODS = ("auto", "code", "search", "suggestion", "manual")


def _link_method(product_id, link_method):
    if product_id is None:
        return None
    if link_method is None:
        return "manual"
    if link_method not in LINK_METHODS:
        raise ValueError(f"link_method ต้องเป็นหนึ่งใน {', '.join(LINK_METHODS)}")
    return link_method


def add_line(batch_id, item_name, unit, quantity, unit_price=None, product_id=None, note=None,
             link_method=None):
    _require_editable(batch_id)
    values, errors = clean_line(item_name, unit, quantity, unit_price, note)
    if errors:
        raise ValueError("; ".join(errors))
    _check_product(product_id)
    method = _link_method(product_id, link_method)
    conn = get_connection()
    try:
        cursor = conn.cursor()
        line_id = _insert_line(cursor, batch_id, values, product_id, method)
        _refresh_counts(cursor, batch_id)
        conn.commit()
        log.info("line %s added to batch %s: %r x %s %s", line_id, batch_id,
                 values["item_name"], values["quantity"], values["unit"])
        return line_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def update_line(line_id, item_name, unit, quantity, unit_price=None, product_id=None, note=None,
                link_method=None):
    """Save a line. The link method is kept when the product stays the same (e.g. only
    the quantity changed); a new product without a method given counts as 'manual'."""
    batch_id = _batch_of_line(line_id)
    _require_editable(batch_id)
    values, errors = clean_line(item_name, unit, quantity, unit_price, note)
    if errors:
        raise ValueError("; ".join(errors))
    _check_product(product_id)
    if link_method is not None:
        _link_method(product_id, link_method)  # check the value
    # link_method is assigned before product_id, so it still sees the old product
    _execute(
        "UPDATE user_input_line SET item_name = %s, unit = %s, quantity = %s, unit_price = %s,"
        " link_method = CASE WHEN %s IS NULL THEN NULL WHEN %s IS NOT NULL THEN %s"
        "  WHEN product_id <=> %s THEN link_method ELSE 'manual' END,"
        " product_id = %s, note = %s WHERE line_id = %s",
        (values["item_name"], values["unit"], values["quantity"], values["unit_price"],
         product_id, link_method, link_method, product_id,
         product_id, values["note"], line_id))
    log.info("line %s updated: %r x %s %s", line_id, values["item_name"], values["quantity"],
             values["unit"])


def link_product(line_id, product_id, link_method=None):
    """Link a line to a price product (e.g. a store product the user picked as similar).

    Only product_id (and how it was linked, link_method) changes; the line's own name,
    unit and quantity stay as typed. product_id None removes the link.
    """
    batch_id = _batch_of_line(line_id)
    _require_editable(batch_id)
    _check_product(product_id)
    _execute("UPDATE user_input_line SET product_id = %s, link_method = %s WHERE line_id = %s",
             (product_id, _link_method(product_id, link_method), line_id))
    log.info("line %s linked to product %s", line_id, product_id)


def delete_line(line_id):
    batch_id = _batch_of_line(line_id)
    _require_editable(batch_id)
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM user_input_line WHERE line_id = %s", (line_id,))
        _refresh_counts(cursor, batch_id)
        conn.commit()
        log.info("line %s deleted from batch %s", line_id, batch_id)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---------- CSV ----------

def read_csv(source):
    """Parse a BOQ CSV (path or text). Returns (rows, errors).

    rows: list of dicts ready for add_line (with product_id resolved from commodity_code).
    errors: list of (csv_row_number, message); the header is row 1.
    Accepts UTF-8 (with or without BOM, as Excel saves it) and Thai Windows (cp874) files.
    """
    text = _read_text(source)
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("ไฟล์ว่าง หรือไม่มีแถวหัวตาราง")
    mapping = _required_mapping(reader.fieldnames)

    def records():
        for raw in reader:
            yield reader.line_num, raw  # line in the file, as Excel shows it
    return _parse_records(mapping, records())


def read_excel(path):
    """Parse a BOQ Excel file (.xlsx). Returns (rows, errors) like read_csv.

    Uses the first sheet whose first non-empty row has the required columns (item_name,
    unit, quantity, or their Thai names). Row numbers are Excel's row numbers.
    Numbers typed in Excel are accepted (25, 132.5); a commodity code saved as a number
    gets its leading zeros back (16 digits).
    """
    try:
        from openpyxl import load_workbook
    except ImportError as error:  # openpyxl is in requirements.txt
        raise ValueError("อ่านไฟล์ Excel ไม่ได้: ยังไม่ได้ติดตั้ง openpyxl "
                         "(pip install -r requirements.txt)") from error
    try:
        book = load_workbook(path, read_only=True, data_only=True)
    except Exception as error:
        raise ValueError(f"เปิดไฟล์ Excel ไม่ได้: {error}") from error
    try:
        first_header = None
        for sheet in book.worksheets:
            rows = sheet.iter_rows(values_only=True)
            header, header_row = None, 0
            for number, values in enumerate(rows, start=1):
                if any(_cell_text(v) for v in values):
                    header, header_row = [_cell_text(v) for v in values], number
                    break
            if header is None:
                continue
            first_header = first_header or header
            mapping = _map_headers(header)
            if not all(c in mapping for c in ("item_name", "unit", "quantity")):
                continue

            def records(rows=rows, header=header, start=header_row + 1):
                for number, values in enumerate(rows, start=start):
                    cells = [_cell_text(v) for v in values]
                    yield number, {name: cells[i] if i < len(cells) else ""
                                   for i, name in enumerate(header) if name}
            return _parse_records(mapping, records())
        if first_header is None:
            raise ValueError("ไฟล์ว่าง หรือไม่มีแถวหัวตาราง")
        _required_mapping(first_header)  # raises with the list of columns found
        raise ValueError("ไม่พบชีตที่มีคอลัมน์ item_name, unit, quantity")
    finally:
        book.close()


def read_file(path):
    """read_excel for .xlsx / .xlsm files, read_csv for anything else."""
    suffix = Path(path).suffix.lower()
    if suffix in EXCEL_SUFFIXES:
        return read_excel(path)
    if suffix == ".xls":
        raise ValueError("ไฟล์ .xls (Excel รุ่นเก่า) ยังไม่รองรับ: ใน Excel กด Save As"
                         " แล้วเลือก Excel Workbook (.xlsx) หรือ CSV UTF-8")
    return read_csv(path)


def _parse_records(mapping, records):
    """Validate rows. records: (row_number, {header: text}). Returns (rows, errors)."""
    rows, errors = [], []
    for number, raw in records:
        get = lambda col: (raw.get(mapping[col]) or "").strip() if col in mapping else ""
        if not any((value or "").strip() for value in raw.values() if isinstance(value, str)):
            continue  # skip blank lines
        values, problems = clean_line(get("item_name"), get("unit"), get("quantity"),
                                      get("unit_price"), get("note"))
        product_id = None
        code = get("commodity_code")
        if code.isdigit() and len(code) < 16:
            code = code.zfill(16)  # Excel drops leading zeros of codes stored as numbers
        if code:
            product = product_by_code(code)
            if product:
                product_id = product["product_id"]
            else:
                problems.append(f"ไม่พบรหัสสินค้า {code} ในราคา สนค.")
        if problems:
            errors.append((number, "; ".join(problems)))
        else:
            rows.append(dict(values, product_id=product_id,
                             link_method="code" if product_id is not None else None))
    return rows, errors


def import_file(path, created_by, project_name=None):
    """Create a batch from a CSV or Excel (.xlsx) file. Valid rows are saved; invalid rows
    are reported.

    Lines without a commodity code or typed price are linked to a price by name when the
    match is sure (auto_link). Returns (batch_id, saved_count, errors). Status is
    'validated' when every row was valid, otherwise 'has_error' (error_rows = number of
    rejected rows).
    """
    path = Path(path)
    rows, errors = read_file(path)
    if not rows and not errors:
        raise ValueError("ไม่มีรายการในไฟล์")
    created_by = (created_by or "").strip()
    if not created_by:
        raise ValueError("ต้องระบุชื่อผู้บันทึก")
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO user_input_batch (input_method, project_name, file_name, created_by,"
            " total_rows, error_rows, status) VALUES ('csv', %s, %s, %s, %s, %s, %s)",
            ((project_name or "").strip() or path.stem, path.name[:255], created_by,
             len(rows) + len(errors), len(errors), "has_error" if errors else "validated"))
        batch_id = cursor.lastrowid
        linked = auto_link(rows)
        for values in rows:
            _insert_line(cursor, batch_id, values, values["product_id"],
                         values.get("link_method"))
        conn.commit()
        log.info("batch %s imported from %s by %s: %d lines saved (%d linked by name),"
                 " %d rows rejected", batch_id, path.name, created_by, len(rows), linked,
                 len(errors))
        return batch_id, len(rows), errors
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def auto_link(rows):
    """Link rows that have no commodity code and no typed price to a price product by
    name, when the match is sure (boq_pricing.match_product). A typed unit price is the
    user's own price and is kept. Returns how many rows were linked."""
    import boq_pricing  # read-only price module; imported here so CRUD never needs it
    linked = 0
    for values in rows:
        if values["product_id"] is None and values["unit_price"] is None:
            match = boq_pricing.match_product(values["item_name"], values["unit"],
                                              values["note"])
            if match:
                values["product_id"] = match["product_id"]
                values["link_method"] = "auto"
                linked += 1
    return linked


def import_csv(path, created_by, project_name=None):
    """Same as import_file (kept for existing callers; also reads .xlsx files)."""
    return import_file(path, created_by, project_name)


def write_template(path):
    """Write an empty input template: Excel when path ends in .xlsx, otherwise CSV."""
    if Path(path).suffix.lower() in EXCEL_SUFFIXES:
        write_excel_template(path)
    else:
        write_csv_template(path)


def write_excel_template(path):
    """Write an empty Excel template: sheet BOQ with the header, and a help sheet."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    book = Workbook()
    sheet = book.active
    sheet.title = "BOQ"
    sheet.append(list(CSV_COLUMNS))
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3A5F")
    for column, width in zip("ABCDEF", (42, 10, 12, 14, 20, 30)):
        sheet.column_dimensions[column].width = width
    sheet.column_dimensions["E"].number_format = "@"
    sheet.freeze_panes = "A2"
    help_sheet = book.create_sheet("คำอธิบาย")
    for row in (("คอลัมน์", "ต้องมี", "ความหมาย"),
                ("item_name", "ต้องมี", "ชื่อวัสดุ (ไม่เกิน 255 ตัวอักษร)"),
                ("unit", "ต้องมี", "หน่วย เช่น ถุง, เส้น, ตร.ม."),
                ("quantity", "ต้องมี", "จำนวน มากกว่า 0"),
                ("unit_price", "ไม่บังคับ", "ราคาต่อหน่วย (ใช้เมื่อไม่ได้ผูกกับสินค้า)"),
                ("commodity_code", "ไม่บังคับ", "รหัส สนค. 16 หลัก ผูกราคาให้อัตโนมัติ"),
                ("note", "ไม่บังคับ", "หมายเหตุ")):
        help_sheet.append(row)
    for cell in help_sheet[1]:
        cell.font = Font(bold=True)
    for column, width in zip("ABC", (18, 12, 50)):
        help_sheet.column_dimensions[column].width = width
    book.save(path)


def write_csv_template(path):
    """Write an empty CSV with the expected header (for users to fill in)."""
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        csv.writer(handle).writerow(CSV_COLUMNS)


# ---------- helpers ----------

def _execute(sql, params):
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        conn.commit()
        return cursor.lastrowid or cursor.rowcount
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _insert_line(cursor, batch_id, values, product_id, link_method=None):
    cursor.execute("SELECT COALESCE(MAX(line_no), 0) + 1 FROM user_input_line WHERE batch_id = %s",
                   (batch_id,))
    line_no = cursor.fetchone()[0]
    cursor.execute(
        "INSERT INTO user_input_line (batch_id, line_no, product_id, link_method, item_name,"
        " unit, quantity, unit_price, note) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (batch_id, line_no, product_id, link_method if product_id is not None else None,
         values["item_name"], values["unit"], values["quantity"], values["unit_price"],
         values["note"]))
    return cursor.lastrowid


def _refresh_counts(cursor, batch_id):
    """Keep total_rows equal to saved lines + rejected CSV rows."""
    cursor.execute(
        "UPDATE user_input_batch SET total_rows = error_rows +"
        " (SELECT COUNT(*) FROM user_input_line WHERE batch_id = %s) WHERE batch_id = %s",
        (batch_id, batch_id))


def _require_editable(batch_id):
    if get_batch(batch_id)["status"] == "confirmed":
        raise ValueError("ชุดข้อมูลนี้ยืนยันแล้ว แก้ไขไม่ได้ (ยกเลิกการยืนยันก่อน)")


def _batch_of_line(line_id):
    rows = query("SELECT batch_id FROM user_input_line WHERE line_id = %s", (line_id,))
    if not rows:
        raise ValueError(f"ไม่พบรายการหมายเลข {line_id}")
    return rows[0]["batch_id"]


def _check_product(product_id):
    if product_id is not None and not query("SELECT 1 FROM master_product WHERE product_id = %s",
                                            (product_id,)):
        raise ValueError(f"ไม่พบสินค้าหมายเลข {product_id}")


def _read_text(source):
    is_path = isinstance(source, Path) or (
        isinstance(source, str) and "\n" not in source and Path(source).is_file())
    if is_path:
        data = Path(source).read_bytes()
        for encoding in ("utf-8-sig", "cp874"):
            try:
                return data.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("อ่านไฟล์ไม่ได้: ต้องเป็น CSV แบบ UTF-8 หรือ Windows Thai")
    return str(source)


def _required_mapping(fieldnames):
    mapping = _map_headers(fieldnames)
    missing = [c for c in ("item_name", "unit", "quantity") if c not in mapping]
    if missing:
        raise ValueError("ไม่พบคอลัมน์ที่ต้องมี: " + ", ".join(missing)
                         + f" (คอลัมน์ในไฟล์: {', '.join(n for n in fieldnames if n)})")
    return mapping


def _cell_text(value):
    """An Excel cell as text: whole numbers without '.0', dates as YYYY-MM-DD."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    return str(value).strip()


def _map_headers(fieldnames):
    lowered = {str(name).strip().lower(): name for name in fieldnames if name}
    mapping = {}
    for column, aliases in CSV_ALIASES.items():
        for alias in aliases:
            if alias.lower() in lowered:
                mapping[column] = lowered[alias.lower()]
                break
    return mapping
