"""Build notebooks/crud_demo.ipynb and run it, saving each cell's output (no Jupyter needed).

Usage (database running, .env set):  python scripts/build_crud_notebook.py notebooks/crud_demo.ipynb
The cells run in one namespace with the notebook folder as working directory, like
Jupyter. The last expression of a cell is shown (DataFrames as HTML + text). The demo
deletes what it creates, so the tables end as they started.
"""

import ast
import contextlib
import io
import json
import os
import sys
import traceback
from pathlib import Path

CELLS = [
("md", """# สาธิต CRUD กับฐานข้อมูล MySQL (BOQ Intelligence Platform)

Notebook นี้เรียก **ฟังก์ชันเดียวกับที่หน้าต่างโปรแกรมใช้** (`boq_store.py`) ทีละขั้น พร้อม SQL ที่ฟังก์ชันนั้นรัน และ `SELECT` ยืนยันผลในฐานข้อมูลจริง

| ไฟล์ | หน้าที่ |
|---|---|
| `main.py` → `app_gui.py` | หน้าต่างโปรแกรม (Tkinter) เรียกฟังก์ชันด้านล่าง |
| `db.py` | เปิดการเชื่อมต่อ MySQL จาก `.env` (`get_connection`, `query`, `execute`) |
| `boq_store.py` | **CRUD** ของโครงการ BOQ (`user_input_batch`) และรายการ (`user_input_line`) |
| `boq_pricing.py` | อ่านราคา (อ่านอย่างเดียว) และเลือกร้านที่ถูกที่สุดต่อรายการ |

ผู้ใช้แก้ได้เฉพาะ `user_input_batch` / `user_input_line` ตารางราคา (`master_product`, `material_prices_long`, `tpso_price`) อ่านอย่างเดียว
ทุกค่าที่ส่งเข้า SQL ผ่าน placeholder `%s` (กัน SQL injection) และ notebook นี้ลบข้อมูลสาธิตออกเองในตอนท้าย

รันใหม่ได้ใน Jupyter / VS Code (ต้องมีฐานข้อมูล `boq_intelligence` และไฟล์ `.env` ตาม README)"""),
("md", "## 0. เชื่อมต่อฐานข้อมูล และจำนวนแถวของ 5 ตาราง"),
("code", """import sys
from pathlib import Path

ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT))

import pandas as pd
import boq_pricing
import boq_store
from db import query, table_counts

pd.set_option("display.max_colwidth", 60)
before = table_counts()
pd.DataFrame([before]).T.rename(columns={0: "จำนวนแถว"})"""),
("md", """## 1. โครงสร้างตารางที่ผู้ใช้แก้ได้
`user_input_line` มี PK `line_id`, FK `batch_id` → `user_input_batch` (**ON DELETE CASCADE**), FK `product_id` → `master_product` (ว่างได้), unique (`batch_id`, `line_no`) และ CHECK `quantity > 0` (ER: `docs/er_diagram.png`)"""),
("code", """print(query("SHOW CREATE TABLE user_input_line")[0]["Create Table"])"""),
("md", """## 2. Create: สร้างโครงการ (batch)
`boq_store.create_batch(project_name, created_by)` รัน
```sql
INSERT INTO user_input_batch (input_method, project_name, file_name, created_by, status)
VALUES (%s, %s, %s, %s, 'draft')
```"""),
("code", """batch_id = boq_store.create_batch("สาธิต CRUD (notebook)", "notebook")
pd.DataFrame(query("SELECT batch_id, input_method, project_name, created_by, total_rows, status"
                   " FROM user_input_batch WHERE batch_id = %s", (batch_id,)))"""),
("md", """## 3. Create: เพิ่มรายการ BOQ
`boq_store.add_line(batch_id, item_name, unit, quantity, unit_price=None, product_id=None, note=None, link_method=None)` ตรวจค่า (`clean_line`) แล้วรัน
```sql
SELECT COALESCE(MAX(line_no), 0) + 1 FROM user_input_line WHERE batch_id = %s;
INSERT INTO user_input_line (batch_id, line_no, product_id, link_method, item_name, unit, quantity, unit_price, note)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s);
UPDATE user_input_batch SET total_rows = error_rows + (SELECT COUNT(*) FROM user_input_line WHERE batch_id = %s) WHERE batch_id = %s;
```
รายการที่ 1 เลือกจากผลค้นหาสินค้า (ผูก `product_id` จริงใน `master_product`, `link_method = 'search'`) อีก 2 รายการพิมพ์ชื่อเอง"""),
("code", """sand = boq_pricing.find_products("ทรายหยาบ", limit=1)["rows"][0]   # ผลค้นหาอันดับแรก (สินค้าจริง)
line_sand = boq_store.add_line(batch_id, sand["product_name"], sand["unit"], 3,
                               product_id=sand["product_id"], link_method="search")
line_cement = boq_store.add_line(batch_id, "ปูนซีเมนต์", "ถุง", 40)
line_dig = boq_store.add_line(batch_id, "งานขุดหลุม", "ลบ.ม.", 5, unit_price=120,
                              note="ค่าแรง ราคาที่ผู้รับเหมาเสนอ")
pd.DataFrame(query("SELECT line_id, line_no, item_name, unit, quantity, unit_price, product_id,"
                   " link_method, note FROM user_input_line WHERE batch_id = %s ORDER BY line_no",
                   (batch_id,))).astype({"product_id": "Int64"})"""),
("md", """## 4. Read: อ่านรายการพร้อมสินค้าที่ผูก
`boq_store.list_lines(batch_id)` อ่าน `user_input_line` แล้ว `LEFT JOIN master_product` (ชื่อ/หน่วยสินค้า) และราคาล่าสุดของสินค้านั้นจากตารางราคา (`db.LATEST_PRICES`)"""),
("code", """pd.DataFrame(boq_store.list_lines(batch_id))[
    ["line_no", "item_name", "quantity", "unit", "product_id", "product_name", "store_name",
     "product_price", "line_total"]].astype({"product_id": "Int64"})"""),
("md", """ราคาที่โปรแกรมใช้ต่อรายการ (`boq_pricing.priced_lines`): เทียบทุกร้านของสินค้าที่ผูก เลือกที่ถูกที่สุด ถ้าไม่ได้ผูกใช้ราคาที่ผู้ใช้กรอก"""),
("code", """pd.DataFrame([{"รายการ": l["item_name"], "จำนวน": l["quantity"], "หน่วย": l["unit"],
               "ราคาที่ใช้": l["best"]["price"] if l["best"] else None,
               "มาจาก": l["best"]["label"] if l["best"] else "ไม่มีราคา",
               "รวม": l["total"]} for l in boq_pricing.priced_lines(batch_id)])"""),
("md", """## 5. Update: แก้จำนวน, ผูกสินค้า, เปลี่ยนชื่อโครงการ
`boq_store.update_line(...)` รัน
```sql
UPDATE user_input_line SET item_name = %s, unit = %s, quantity = %s, unit_price = %s,
  link_method = CASE ... END, product_id = %s, note = %s WHERE line_id = %s
```
`boq_store.link_product(line_id, product_id, "suggestion")` รัน
```sql
UPDATE user_input_line SET product_id = %s, link_method = %s WHERE line_id = %s
```
`boq_store.rename_batch(batch_id, name)` รัน `UPDATE user_input_batch SET project_name = %s WHERE batch_id = %s`"""),
("code", """line = [l for l in boq_store.list_lines(batch_id) if l["line_id"] == line_sand][0]
boq_store.update_line(line_sand, line["item_name"], line["unit"], 5, None, line["product_id"], None)

suggestion = boq_pricing.similar_products("ปูนซีเมนต์", "ถุง")[0]   # สินค้าชื่อใกล้เคียงอันดับ 1
boq_store.link_product(line_cement, suggestion["product_id"], "suggestion")
boq_store.rename_batch(batch_id, "สาธิต CRUD (แก้ชื่อแล้ว)")

print("ผูก 'ปูนซีเมนต์' กับ:", suggestion["name"])
cement = [l for l in boq_pricing.priced_lines(batch_id) if l["line_id"] == line_cement][0]
print("ตอนนี้ 'ปูนซีเมนต์' มีราคา:", cement["best"]["price"], "บาท/ถุง จาก", cement["best"]["label"])
pd.DataFrame(query("SELECT l.line_no, l.item_name, l.quantity, l.product_id, l.link_method,"
                   " b.project_name, b.total_rows FROM user_input_line l"
                   " JOIN user_input_batch b USING (batch_id)"
                   " WHERE l.batch_id = %s ORDER BY l.line_no", (batch_id,))
             ).astype({"product_id": "Int64"})"""),
("md", """## 6. ตรวจข้อมูลก่อนบันทึก
`clean_line` ปฏิเสธค่าที่ไม่ถูกต้องก่อนถึง SQL และฐานข้อมูลมี CHECK (`quantity > 0`, `unit_price >= 0`) กันอีกชั้น"""),
("code", """for args in (("ทราย", "ลบ.ม.", 0), ("", "ถุง", 2), ("ทราย", "ลบ.ม.", "สาม")):
    try:
        boq_store.add_line(batch_id, *args)
    except ValueError as error:
        print(f"{args} -> ถูกปฏิเสธ: {error}")"""),
("md", """## 7. Delete: ลบรายการ แล้วลบทั้งโครงการ
`boq_store.delete_line(line_id)` รัน `DELETE FROM user_input_line WHERE line_id = %s` แล้วนับ `total_rows` ใหม่
`boq_store.delete_batch(batch_id)` รัน `DELETE FROM user_input_batch WHERE batch_id = %s` รายการที่เหลือถูกลบตามด้วย **ON DELETE CASCADE**"""),
("code", """boq_store.delete_line(line_dig)
print("หลังลบ 1 รายการ: total_rows =", boq_store.get_batch(batch_id)["total_rows"])

boq_store.delete_batch(batch_id)
query("SELECT (SELECT COUNT(*) FROM user_input_batch WHERE batch_id = %s) AS batch_left,"
      " (SELECT COUNT(*) FROM user_input_line WHERE batch_id = %s) AS lines_left",
      (batch_id, batch_id))"""),
("md", """## 8. ตารางราคา (อ่านอย่างเดียว): star schema
`master_product` = สินค้า (dimension) 1 แถวต่อสินค้า, `material_prices_long` = ราคาร้าน (fact) 1 แถวต่อสินค้า × ร้าน, `tpso_price` = ราคากลาง สนค. (fact) 1 แถวต่อสินค้า × เดือน"""),
("code", """pd.DataFrame(query(
    "SELECT p.product_id, p.product_name, r.store_name, r.price, r.availability"
    " FROM master_product p JOIN material_prices_long r ON r.product_id = p.product_id"
    " WHERE p.product_id = %s ORDER BY r.store_name", (20000001,)))"""),
("md", "## 9. ตรวจว่าไม่มีข้อมูลสาธิตค้าง: จำนวนแถวเท่ากับตอนเริ่ม"),
("code", """after = table_counts()
pd.DataFrame({"ก่อน": before, "หลัง": after}).assign(เท่ากัน=lambda d: d["ก่อน"] == d["หลัง"])"""),
]


def run(cells, workdir):
    os.chdir(workdir)
    namespace = {"__name__": "__main__"}
    out_cells, count = [], 0
    for kind, source in cells:
        lines = source.splitlines(keepends=True)
        if kind == "md":
            out_cells.append({"cell_type": "markdown", "metadata": {}, "source": lines})
            continue
        count += 1
        outputs, stdout = [], io.StringIO()
        tree = ast.parse(source)
        last = tree.body[-1] if tree.body and isinstance(tree.body[-1], ast.Expr) else None
        body = ast.Module(body=tree.body[:-1] if last else tree.body, type_ignores=[])
        result = None
        try:
            with contextlib.redirect_stdout(stdout):
                exec(compile(body, f"<cell {count}>", "exec"), namespace)
                if last is not None:
                    result = eval(compile(ast.Expression(last.value), f"<cell {count}>", "eval"),
                                  namespace)
        except Exception:
            print(stdout.getvalue())
            traceback.print_exc()
            raise SystemExit(f"cell {count} failed")
        if stdout.getvalue():
            outputs.append({"output_type": "stream", "name": "stdout",
                            "text": stdout.getvalue().splitlines(keepends=True)})
        if result is not None:
            data = {"text/plain": repr(result).splitlines(keepends=True)}
            if hasattr(result, "to_html"):
                data["text/plain"] = result.to_string().splitlines(keepends=True)
                data["text/html"] = result.to_html().splitlines(keepends=True)
            outputs.append({"output_type": "execute_result", "execution_count": count,
                            "metadata": {}, "data": data})
        out_cells.append({"cell_type": "code", "execution_count": count, "metadata": {},
                          "outputs": outputs, "source": lines})
    return out_cells


def main(target):
    target = Path(target).resolve()
    target.parent.mkdir(exist_ok=True)
    cells = run(CELLS, target.parent)
    notebook = {"cells": cells, "nbformat": 4, "nbformat_minor": 5,
                "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python",
                                            "name": "python3"},
                             "language_info": {"name": "python"}}}
    target.write_text(json.dumps(notebook, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8")
    print("written", target, len(cells), "cells")


if __name__ == "__main__":
    main(sys.argv[1])
