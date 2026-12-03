# BOQ Intelligence Platform

DADS 4002 Programming Project 1/2569 (Python + MySQL, กลุ่ม 3 คน). ระบบวิเคราะห์ราคาวัสดุก่อสร้างและประมาณราคา BOQ จากข้อมูลราคาจริงของ สนค. (index-api.tpso.go.th) และราคาร้านค้า เป็นหน้าต่างโปรแกรม (GUI) เริ่มที่ **`python main.py`** คำสั่งเดียว (`main.py` คือ module หลักที่ควบคุมทั้งระบบ) ต้องเปิดบนเครื่องที่มีหน้าจอ (Windows / macOS)

## เริ่มต้นสำหรับสมาชิกทีม

**ทางที่ 1: GitHub Codespaces (แนะนำ ไม่ต้องติดตั้งอะไร)**

1. ที่หน้า repo บน GitHub กด **Code → Codespaces → Create codespace on main**
2. รอครั้งแรกประมาณ 3–5 นาที ระบบติดตั้ง MySQL 8, ไลบรารี Python, import ฐานข้อมูลทีม และสร้าง `.env` ให้เอง
3. เปิด Terminal แล้วรัน test (ดูหัวข้อ "ทดสอบ") และเขียน/ลอง SQL ของรายงาน insight ได้

   Codespaces **เปิดหน้าต่างโปรแกรมไม่ได้** เพราะไม่มีหน้าจอ (`python main.py` จะแจ้งว่าเปิดหน้าต่างไม่ได้) ทดลองหน้าต่างบนเครื่องตัวเองตาม "ทางที่ 2"

- เปิด Codespace ครั้งต่อไป MySQL จะเปิดเอง
- `git pull` แล้ว dump ใน `db/` เปลี่ยน ฐานข้อมูลจะถูก import ใหม่เอง (ตารางกลับเป็นตาม dump)
- ถ้าสร้าง Codespace ไว้ก่อนวันที่ 28 พ.ย. 2569: `git pull` แล้วกด F1 → **Codespaces: Rebuild Container** ครั้งเดียว
- ถ้ามีอะไรค้าง ให้รัน `bash scripts/setup_db.sh` (รันซ้ำได้ ไม่เสียหาย)

**ทางที่ 2: เครื่องตัวเอง (MySQL Workbench)**

1. ติดตั้ง [Git](https://git-scm.com/downloads), [Python 3.11+](https://www.python.org/downloads/) (Windows: ติ๊ก "Add python.exe to PATH"; matplotlib/pandas รุ่นที่ใช้ต้องการ 3.11 ขึ้นไป) และ [MySQL 8 + Workbench](https://dev.mysql.com/downloads/)
2. Clone โปรเจคแล้วเข้าโฟลเดอร์:

   ```bash
   git clone https://github.com/napasorn-p/DADS4002-boq-intelligence-platform.git
   cd DADS4002-boq-intelligence-platform
   ```

3. **วิธีง่าย: ดับเบิลคลิก `run_app.bat` (Windows) หรือ `run_app.command` (macOS)** แทนข้อ 3, 5 และ 6 รอบแรกสคริปต์สร้าง `.venv` ติดตั้ง `requirements.txt` และสร้าง `.env` จาก `.env.example` แล้วเปิดให้แก้ (ใส่ `DB_USER` / `DB_PASSWORD` บันทึก แล้วดับเบิลคลิกอีกครั้ง) รอบต่อไปเปิดหน้าต่างโปรแกรมทันที และติดตั้งไลบรารีใหม่เองเมื่อ `requirements.txt` เปลี่ยน (ยังต้อง import ฐานข้อมูลตามข้อ 4 เอง) บน macOS ถ้าดับเบิลคลิกแล้วขึ้นว่าไม่รู้จักผู้พัฒนา ให้คลิกขวา → Open ครั้งแรก

   หรือทำเองทีละขั้น: สร้าง virtual environment แล้วติดตั้งไลบรารี:

   ```bash
   python -m venv .venv
   # Windows PowerShell: .venv\Scripts\Activate.ps1
   # macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   ```

   รัน `pip install -r requirements.txt` ซ้ำทุกครั้งที่ `requirements.txt` เปลี่ยน (กราฟต้องใช้ matplotlib 3.11 ขึ้นไป รุ่นเก่าวางสระ/วรรณยุกต์ไทยเพี้ยน เช่น "ร ้าน")

4. Import ฐานข้อมูลทีม: Workbench → Server → Data Import → Import from Self-Contained File → เลือก `db/boq_intelligence_dump.sql` → Start Import (ทำใหม่ทุกครั้งที่ dump ใน `db/` เปลี่ยน) ช่อง Default Target Schema ไม่มีผล ข้อมูลเข้า schema **`boq_intelligence`** เสมอ (กด 🔄 ที่แผง Schemas แล้วดูที่ `boq_intelligence → Tables` ต้องมี `master_product` 5,498 แถว) ตาราง `user_input_batch` / `user_input_line` ว่างเป็นปกติ โปรแกรมจะเติมเองเมื่อกรอก BOQ
5. คัดลอก `.env.example` เป็น `.env` แล้วใส่ `DB_USER` / `DB_PASSWORD` ของ MySQL ในเครื่องตัวเอง (`DB_NAME=boq_intelligence`)
6. รัน `python main.py` หน้าต่างโปรแกรมจะเปิด (`logs/app.log` บันทึกจำนวนแถว ต้องเห็น `master_product=5498`)

**ทดสอบ (ทั้งสองทาง)**

```bash
python -m unittest -v
```

ต้องจบด้วย `OK` ทดสอบว่าต่อฐานได้, ข้อมูลครบ, `main.py` เปิดหน้าต่างพร้อมรายงานทั้งหมด, **รายงาน insight ทุกตัวรัน SQL ได้และมี insight + note** (`test_every_report_runs`), เพิ่ม/แก้/ลบ BOQ ถูกต้อง และ `import_data.py` อ่านข้อมูลถูก

- เพิ่ม test ของฟีเจอร์ตัวเองได้ในไฟล์ใหม่ `tests/test_<ฟีเจอร์>.py`
- **ทุก pull request GitHub จะรัน test ให้เอง** (แท็บ Checks / Actions) ถ้าขึ้นสีแดง ให้แก้ก่อน merge

**ทุกครั้งที่เริ่มงาน**

```bash
git checkout main
git pull origin main
git checkout -b feature/<ชื่อ>      # ครั้งแรก; ครั้งต่อไปใช้ git checkout feature/<ชื่อ> แล้ว git merge main
```

เขียนโค้ดเฉพาะไฟล์ของตัวเอง แล้ว commit ทีละน้อย:

```bash
git add <ไฟล์ของตัวเอง>
git commit -m "อธิบายสั้น ๆ ว่าเปลี่ยนอะไร"
git push -u origin feature/<ชื่อ>
```

เสร็จแต่ละส่วน: เปิด pull request จาก `feature/<ชื่อ>` เข้า `main` บน GitHub ให้เพื่อน approve 1 คน แล้ว merge

## โปรแกรม (หน้าต่าง GUI)

```bash
python main.py
```

`main.py` คือ **module หลัก** ที่ควบคุมทั้งระบบ ผู้ใช้เริ่มที่นี่ที่เดียว ลำดับการทำงาน: เปิด log (`logger.py`) → ตรวจการเชื่อมต่อฐานข้อมูล (`db.py`, ถ้าไม่ได้จะขึ้นกล่องบอกวิธีแก้) → รวบรวมรายงาน insight (`analytics/`) → เปิดหน้าต่าง (`app_gui.py`) ซึ่งเรียก `boq_store.py`, `boq_pricing.py` และรายงานใน `analytics/` ต่อ

เปิดบน**เครื่องตัวเอง** (Windows / macOS) ที่ตั้งค่าตาม "ทางที่ 2" แล้ว Tkinter มากับ Python ไม่ต้องติดตั้งเพิ่ม

ถ้าเคย import dump ก่อนวันที่ 28 พ.ย. 2569 ให้ import `db/boq_intelligence_dump.sql` ใหม่หนึ่งครั้ง (เพิ่มตาราง `user_input_line`)

ผู้ใช้เพิ่ม/ดู/แก้/ลบได้เฉพาะข้อมูลของผู้ใช้ (`user_input_batch`, `user_input_line`) ส่วนตารางราคาใช้ค้นหาและเทียบราคาเท่านั้น ไม่ถูกแก้

หน้าตาตามแบบ "Cozy minimal" มี 3 แท็บ (จำนวนแถวของทุกตารางบันทึกไว้ใน `logs/app.log` ตอนเปิดโปรแกรม):

- **กรอกข้อมูล**
  - **โครงการ:** 1 โครงการ = 1 ชุดข้อมูล (`user_input_batch`) เลือกจากรายการ, สร้างใหม่, เปลี่ยนชื่อ, ลบ (ลบรายการในโครงการด้วย), ยืนยัน/ยกเลิกยืนยัน (ยืนยันแล้วแก้รายการไม่ได้) ถ้ายังไม่มีโครงการ ระบบสร้างให้อัตโนมัติเมื่อเพิ่มวัสดุชิ้นแรก ชื่อผู้บันทึกอยู่มุมขวาบน
  - **① เพิ่มวัสดุ:** พิมพ์ชื่อวัสดุ ระบบแสดง 8 รายการแรก (ราคาร้านค้าก่อน แล้วราคากลาง สนค. ก่อน VAT) พร้อมจำนวนที่พบ กด "แสดงเพิ่มอีก 8 รายการ" เพื่อดูต่อ กด "เพิ่ม" หรือแท็บ "อัปโหลดไฟล์ CSV"
    - ค้นหาไม่สนวรรณยุกต์/ไม้ไต่คู้/การันต์และเว้นวรรค (ก็อก = ก๊อก = ก้อก) และรู้จักคำพ้อง เช่น PVC = พีวีซี, ชักโครก = สุขภัณฑ์, เหล็กข้ออ้อย = เหล็กเส้นกลมผิวข้ออ้อย (รายการคำพ้องอยู่ใน `SYNONYMS` ของ `boq_pricing.py` เพิ่มได้)
    - ราคาที่ `price_basis = 'estimate'` ขึ้นป้าย "ราคาประมาณ" ทั้งในผลค้นหา รายละเอียดรายการ และตารางเทียบราคา (ยังนับเป็นราคาตามปกติ)
  - **② รายการของคุณ:** คลิกรายการเพื่อดูราคาทุกร้าน (สีเขียว = ถูกที่สุด) และแก้จำนวน (กด Enter) กด "ลบ" แล้ว "เลิกทำ" ได้ กรอง ทั้งหมด / มีราคา / ยังไม่มีราคา ยอดรวมใช้ราคาที่ถูกที่สุดต่อรายการ บันทึกลงฐานข้อมูลทันทีทุกครั้ง
    - **สินค้าร้านค้าที่ชื่อใกล้เคียง:** รายการที่ยังไม่มีราคาร้านค้า (เช่นนำเข้าจากไฟล์ด้วยชื่อของผู้ใช้เอง) เมื่อคลิกดูจะแสดงสินค้าร้านค้าที่ชื่อคล้ายกัน (หน่วยไหนก็ได้) สูงสุด 3 รายการ พร้อม % ความคล้าย จำนวนร้าน ราคาเริ่มต้น และราคาที่แปลงเป็นหน่วยของรายการแล้ว กด "ใช้สินค้านี้เทียบ" แล้วยืนยัน รายการจึงผูกกับสินค้านั้นและได้ราคาทุกร้าน (ชื่อ หน่วย จำนวนของรายการไม่เปลี่ยน) ระบบไม่ผูกให้เอง เพราะชื่อที่คล้ายอาจเป็นคนละสินค้า ความคล้ายคิดจากชิ้นตัวอักษร 3 ตัวที่ตรงกัน ไม่สนวรรณยุกต์ ใช้คำพ้องใน `SYNONYMS` และถือว่า 60×60 = 60x60 (`boq_pricing.similar_store_items`, เกณฑ์ `SIMILAR_MIN_SCORE`)
- **ผลวิเคราะห์:** ราคารวม, มีราคากี่รายการ, ร้านที่ถูกกว่าบ่อยกว่า, เทียบยอดรวมรายร้าน (เฉพาะรายการที่มีราคามากกว่าหนึ่งร้าน) พร้อมตารางราคาต่อหน่วย, ค่าใช้จ่ายแยกตามหมวด
- **Insight:** รายงานวิเคราะห์ด้วย SQL (`analytics/`) แสดงทันทีเมื่อเปิดแท็บ: กราฟ + insight + note (อธิบายวิธีอ่านกราฟ) เลือก filter ด้านบน (เช่น ร้าน, หมวด) แล้วกราฟและตารางเปลี่ยนทันที บันทึกตารางเป็น CSV หรือกราฟเป็น PNG (ความละเอียดสูง ใส่สไลด์ได้)

ราคาที่ใช้ต่อรายการ (เลือกอันที่ถูกที่สุด): (1) ราคาร้านค้าของสินค้าเดียวกัน (`item_id` เดียวกัน หรือ `commodity_code` เดียวกันถ้าผูกกับสินค้า สนค.) (2) ถ้าผูกกับสินค้า สนค. และไม่มีราคาร้าน ใช้ราคากลาง + VAT 7% (3) ถ้าไม่ได้ผูกสินค้า ใช้ราคาต่อหน่วยที่กรอกไว้ (เช่นจาก CSV)

**หน่วยของรายการเป็นหลัก (เช่นหน่วยในไฟล์ที่อัปโหลด):** ราคาที่เป็นหน่วยอื่นถูกแปลงเป็นหน่วยของรายการก่อนเทียบ (`boq_pricing.convert_unit`) และหน้าจอแสดงว่าแปลงจากราคาเท่าไรต่อหน่วยอะไร ด้วยวิธีไหน เช่น
- ชื่อหน่วยต่างกันแต่เท่ากัน: คิว = ลบ.ม., ตารางเมตร = ตร.ม., เส้น = ท่อน, หลอด = ดวง; ตัน ↔ กก.
- ถุง/กล่องที่ระบุน้ำหนัก: "ถุง 50 กก. = 0.05 ตัน" (อ่านน้ำหนักจากชื่อรายการหรือชื่อสินค้า)
- เหล็กเส้น ราคาต่อตัน ↔ ต่อเส้น: น้ำหนักตาม มอก. 20/24 เช่น "เหล็ก 9 มม. 0.499 กก./ม. × 10 ม. = 4.99 กก."
- บล็อก/แผ่นราคาต่อ ตร.ม.: "ก้อนละ 20×60 ซม. = 0.12 ตร.ม."; หน่วยแบบ "100 ก้อน/ถุง"; ม้วน/เส้นที่ระบุความยาว: "ม้วนละ 100 เมตร"
- หน่วยนับชิ้นต่างชื่อ (ชุด/ตัว/อัน/ดวง/เครื่อง ฯลฯ): ถือว่า 1 = 1 แต่ขึ้นคำว่า "ตรวจสอบเอง"
- ถ้าแปลงไม่ได้ (เช่น ตร.ม. กับ ถุง) ราคานั้นไม่ถูกนำมาเทียบ และหน้าจอบอกว่า "แปลงเป็น…ไม่ได้"

- **อัปโหลดไฟล์ Excel / CSV:** แท็บ "อัปโหลดไฟล์ Excel / CSV" รับ Excel (`.xlsx`, `.xlsm`) และ CSV กด "บันทึกไฟล์แม่แบบ" (เลือกได้ .xlsx หรือ .csv) หรือใช้ `templates/boq_input_template.xlsx` / `templates/boq_input_template.csv` คอลัมน์ที่ต้องมี `item_name`, `unit`, `quantity` ไม่บังคับ `unit_price`, `commodity_code` (รหัส สนค. 16 หลัก ผูกราคาให้อัตโนมัติ), `note` หัวตารางภาษาไทยก็ได้ (ชื่อวัสดุ, หน่วย, จำนวน, ราคาต่อหน่วย, รหัสสินค้า, หมายเหตุ) **รายการที่ไม่มีรหัสสินค้าและไม่ได้กรอกราคา ระบบหาราคาจากชื่อให้อัตโนมัติ** (`boq_pricing.match_product`): ตัดคำว่า "งาน/ค่า" นำหน้า, รู้จักคำใน BOQ เช่น RB 6 = เหล็กเส้นกลม SR24 6 มม., DB 12 = เหล็กข้ออ้อย 12 มม., ตง/อกไก่เหล็ก C = เหล็กตัวซี ผูกเฉพาะเมื่อมั่นใจ คือทุกคำและทุกตัวเลขขนาดในชื่อตรงกับสินค้า หน่วยแปลงได้ และเหลือวัสดุเดียว (หาจากราคาร้านค้าก่อน ถ้าไม่มีใช้ราคากลาง สนค.) รายการที่ไม่แน่ใจหรือเป็นค่าแรง (เช่น งานขุดหลุม) จะยังไม่ผูก ให้คลิกรายการเพื่อเลือกสินค้าที่ใกล้เคียง (`boq_pricing.similar_products` ค้นจาก `product_name` ของ `master_product` ทั้งร้านค้าและราคากลาง สนค. ให้คะแนนจากชื่อรายการ หมายเหตุยาว ๆ จึงไม่ทำให้หาไม่เจอ) หรือกรอกราคาเอง ราคาที่กรอกในไฟล์ถือเป็นราคาของผู้ใช้ ระบบจะไม่ผูกทับ ไฟล์หนึ่งไฟล์ = โครงการใหม่หนึ่งโครงการ แถวที่ผิดจะไม่ถูกบันทึก และโปรแกรมบอกเลขแถวกับสาเหตุ โครงการนั้นจะมีสถานะ "มีแถวผิด"
  - Excel: อ่านชีตแรกที่มีหัวตารางครบ (มีชีตปกหน้าได้) เลขแถวที่แจ้งตรงกับเลขแถวใน Excel ตัวเลขพิมพ์เป็นตัวเลขได้เลย และรหัสสินค้าที่ Excel ตัดเลข 0 ด้านหน้าออกจะถูกเติมกลับเป็น 16 หลัก ไฟล์ `.xls` รุ่นเก่าให้ Save As เป็น `.xlsx` ก่อน
  - CSV: รับไฟล์ UTF-8 (Excel: CSV UTF-8) และ Windows Thai
  - ในฐานข้อมูล ไฟล์ทั้งสองแบบบันทึกเป็น `input_method = 'csv'` (คอลัมน์นี้ใน schema มีแค่ manual / csv) และ `file_name` เก็บชื่อไฟล์จริง เช่น `บ้านตัวอย่าง.xlsx`

โค้ดแยกเป็น 3 ส่วน: `boq_store.py` (ตรวจข้อมูล + เพิ่ม/แก้/ลบ, มี test), `boq_pricing.py` (หาราคาถูกสุดต่อรายการ + ค้นหาวัสดุ + ตัวเลขผลวิเคราะห์ อ่านอย่างเดียว, มี test) และ `app_gui.py` (หน้าต่างเท่านั้น ไม่มี SQL) ทุกการเพิ่ม/แก้/ลบถูกบันทึกลง `logs/app.log` ด้วย (เกณฑ์ข้อ 5b)

## สาธิต CRUD กับฐานข้อมูล (`notebooks/crud_demo.ipynb`)

เปิดไฟล์บน GitHub หรือใน VS Code/Jupyter ดูผลได้ทันที: เชื่อมต่อ → โครงสร้างตาราง → Create (`create_batch`, `add_line`) → Read (`list_lines`, `priced_lines`) → Update (`update_line`, `link_product`, `rename_batch`) → ตรวจค่าก่อนบันทึก → Delete (`delete_line`, `delete_batch` + ON DELETE CASCADE) → ตารางราคา (อ่านอย่างเดียว) → จำนวนแถวกลับเท่าเดิม ทุกขั้นแสดง SQL ที่ฟังก์ชันใน `boq_store.py` รัน และ `SELECT` ยืนยันผลในฐานข้อมูลจริง รันใหม่ได้ใน Jupyter (ต้องมีฐานข้อมูลและ `.env`) หรือ `python scripts/build_crud_notebook.py notebooks/crud_demo.ipynb` เพื่อสร้างผลลัพธ์ใหม่

## เพิ่มรายงาน insight ของตัวเอง (`analytics/`)

เกณฑ์ข้อ 5e: insight อย่างน้อย 1 ประเด็นต่อคน วิเคราะห์ด้วย SQL เป็นหลัก

1. สร้างไฟล์ใหม่ใน `analytics/` เช่น `analytics/price_gap.py` มีฟังก์ชัน `run()` ที่ query ด้วย SQL แล้วคืน `columns`, `rows`, `insight`, `note` (ตัวอย่างเต็มอยู่ใน `analytics/__init__.py`) ถ้าต้องการ filter ให้เพิ่ม `filters()` (ค่าที่เลือกส่งเข้า `run(...)` ใส่ใน WHERE ของ SQL) และถ้าต้องการกราฟให้เพิ่ม `chart(result, fig)` วาดด้วย matplotlib สีประจำร้านและตัวช่วยอยู่ใน `analytics/common.py`
2. ลงทะเบียน 1 บรรทัดในรายการ `REPORTS` ใน `analytics/__init__.py`: `{"title": ..., "run": ..., "filters": ..., "chart": ...}` (filters/chart ไม่บังคับ)
3. รัน `python -m unittest -v` (test จะรันรายงานของทุกคน) แล้วเปิด `python main.py` → แท็บ Insight

เขียนข้อความ insight/note จากผล query (เช่น f-string) เพื่อให้ตรงกับข้อมูลเสมอ

## กติกาการทำงานร่วมกัน

- ทุกคนทำงานบน branch `feature/<ชื่อ>` ที่แตกจาก `main`; `main` รับเฉพาะ pull request ที่มีคน approve
- แก้เฉพาะไฟล์ที่ตนรับผิดชอบ (ตารางด้านล่าง)
- `analytics/__init__.py` (รายการ `REPORTS`): แก้ได้เฉพาะบรรทัดที่ลงทะเบียนรายงานของตน
- ต่อฐานข้อมูลผ่าน `db.query()` / `db.execute()` / `db.get_connection()` และส่งค่าจากผู้ใช้ผ่าน `%s` เสมอ
- แก้โครงสร้างตารางผ่าน `schema.sql` + pull request เท่านั้น (ดู [Database](#database))
- ใช้ข้อมูลจริงเท่านั้น ห้ามใส่ราคาสมมติหรือข้อมูลทดสอบลงฐานหรือ dump
- ห้าม commit `.env` และ `data_raw/`
- commit ทีละน้อย พร้อมข้อความที่บอกว่าเปลี่ยนอะไร

## ผู้รับผิดชอบ

| คน | ชื่อ | ไฟล์ | Insight |
|---|---|---|---|
| 1 |  | `schema.sql`, `db.py`, `import_data.py`, `db/` (ฐานข้อมูลและการนำเข้า) |  |
| 2 |  | `app_gui.py`, `boq_store.py`, `boq_pricing.py` (หน้าต่างกรอก BOQ, ค้นหา, ประมาณราคา) + รายงานใน `analytics/` |  |
| 3 |  | รายงานใน `analytics/` (กราฟ + insight + note) |  |

## โครงสร้างโปรเจค

```
boq_store.py          เพิ่ม/อ่าน/แก้/ลบ ชุดและรายการ BOQ, อ่าน CSV (ใช้ร่วมกันทั้ง GUI และ CLI)
boq_pricing.py        ราคาถูกสุดต่อรายการ (ร้านค้า / สนค.+VAT) และตัวเลขแท็บผลวิเคราะห์ (อ่านอย่างเดียว)
main.py               module หลัก: เริ่มโปรแกรมที่นี่ (log → ตรวจฐานข้อมูล → รายงาน → เปิดหน้าต่าง)
app_gui.py            หน้าต่างโปรแกรม (Tkinter): กรอกข้อมูล / ผลวิเคราะห์ / Insight
coverage_view.py      หน้าจอ Insight ข้อ 2 (การ์ด KPI, กราฟรายแหล่งราคา, ตารางรายการ BOQ x แหล่ง)
insight_sections.py   หน้าจอ Insight ข้อ 1 และ 3 (การ์ด KPI, กราฟ, ตารางรายละเอียด)
db.py                 get_connection(), query(), execute(), table_counts() ต่อ MySQL ตาม .env
logger.py             get_logger() เขียน log ไปที่ logs/app.log
import_data.py        เพิ่มราคา สนค. รายเดือนจากไฟล์ JSON
schema.sql            โครงสร้าง 5 ตาราง
db/boq_intelligence_dump.sql   ฐานข้อมูลทีม (โครงสร้าง + ข้อมูลจริง)
analytics/            รายงาน insight ของแต่ละคน (ลงทะเบียนใน REPORTS) แสดงในแท็บ Insight
templates/            boq_input_template.xlsx / .csv = แม่แบบไฟล์อัปโหลดสำหรับ GUI (ไฟล์อื่นเป็นของร่างแรก)
docs/                 ER diagram (png, Workbench model) และคำอธิบาย
legacy/               โค้ดร่างแรกสำหรับ schema เก่า: ใช้อ้างอิง/คัดลอก ไม่ได้ถูกเรียก
scripts/setup_db.sh   เปิด MySQL + import dump + สร้าง .env (Codespaces / Linux)
run_app.bat / run_app.command  ดับเบิลคลิกเพื่อเปิดโปรแกรม (สร้าง .venv, ติดตั้งไลบรารี, สร้าง .env รอบแรก)
notebooks/crud_demo.ipynb  สาธิต CRUD กับฐานข้อมูลทีละขั้น (เรียกฟังก์ชันเดียวกับหน้าต่าง) มีผลลัพธ์บันทึกไว้แล้ว
scripts/build_crud_notebook.py  สร้างและรัน notebook ข้างบนใหม่ (บันทึกผลลัพธ์ ไม่ต้องติดตั้ง Jupyter)
tests/                python -m unittest -v
.devcontainer/        ตั้งค่า Codespaces อัตโนมัติ
.github/workflows/    รัน test ทุก pull request
```

โฟลเดอร์ที่ไม่ขึ้น git: `.env`, `data_raw/`, `logs/`, `exports/`, `.venv/`

## Data scope

- **Official source (Dataset 2):** TPSO/MOC monthly construction-material prices, imported from a saved JSON file in the TPSO monthly price layout (`commodityCode`, `commodityNameTH`, `unitName`, `curYear` (พ.ศ.), `curMonth`, `priceCur`, `type`, `typeName`). The file used for development is `10.json`: area `10` = ส่วนกลาง, October 2569 (2026), 5,461 commodities. Prices are cash prices **excluding VAT and delivery**.
  - The month already loaded is in `db/boq_intelligence_dump.sql`. To add more months, put the JSON files in `data_raw/` (git-ignored) and run `import_data.py` (see [Database](#database)).
  - The online endpoint `dataapi.moc.go.th/csi-indexes` was tested on 2026-11-23: it returns a national price **index** (`index_id`, `price_index`, base year 2015) and ignores `province_code`/`com_code`, so it cannot supply unit prices.
  - Only one month (ต.ค. 2569) is loaded so far; month-to-month trends need more months.
- **Retail prices (5 stores, 185 rows in `material_prices_long`, 37 items each):**
  - โฮมโปร and เฮียเชษฐ: read from the stores' web pages (Nov 2569); 34 rows without a price (`not_sold`, `not_found`, `quote_only`).
  - ไทวัสดุ, โกลบอลเฮ้าส์, ดูโฮม: **estimated** prices from an earlier Excel file, not checked against the stores (`price_basis = 'estimate'`, note "ราคาประเมินตลาดกลาง (จากไฟล์ Excel เดิม ไม่ได้ตรวจสอบ)"). Filter with `price_basis <> 'estimate'` (NULL-safe: `NOT (price_basis <=> 'estimate')`) when only observed prices should count.
  - Websites are not scraped automatically.
- National construction material index (Dataset 3) and standard construction prices (Dataset 4) are not mixed into the price tables. BOQCraft is a workflow reference, not a dataset.
- **Real data only.** Never add made-up or sample prices. Estimated prices must be labelled (`price_basis = 'estimate'` and a note on their source).

## Database

Tables (diagram: `docs/er_diagram.png`, model: `docs/boq_model.mwb`, notes: `docs/ER_Diagram.md`):

Prices use a star schema: `master_product` is the product **dimension**, `material_prices_long` and `tpso_price` are **fact** tables (one row per price) linked by `product_id` (1 product : N prices).

- `master_product`: one row per product (`source` TPSO or RETAIL). RETAIL: one row per store material (`item_id`), e.g. เสาเข็มไอ I-22 = `20000001`; TPSO: one row per `commodityNameTH`. Key: `product_id`
- `material_prices_long`: one row per store price (material × store), key (`product_id`, `store_name`), `product_id` → `master_product`
- `tpso_price`: one row per TPSO monthly price, key (`product_id`, `type`, `curYear`, `curMonth`), `product_id` → `master_product` (a new month of the same name adds a row here, not a new product)
- `user_input_batch`: one row per BOQ input session (manual or CSV); status draft / validated / has_error / confirmed
- `user_input_line`: one row per BOQ line in a batch (`line_no`, `item_name`, `unit`, `quantity`, `unit_price`, `note`, optional `product_id` → `master_product`, `link_method` = how it was linked: `auto` name match on upload / `code` commodity code in the file / `search` picked from the search box / `suggestion` a similar product the user confirmed / `manual`; NULL = no product or linked before 2026-11-30); deleted with its batch

Each team member runs MySQL 8 on their own computer. Git carries the structure (`schema.sql`) and the team's shared data (`db/boq_intelligence_dump.sql`).

**Get the team database (start here).** Import `db/boq_intelligence_dump.sql`. It creates `boq_intelligence` with all tables and data. In Workbench: Server → Data Import → Import from Self-Contained File → choose `db/boq_intelligence_dump.sql` → Start Import. Or:

```bash
mysql -u root -p < db/boq_intelligence_dump.sql
```

Importing again replaces the tables with the dump's copy (your own changes in those tables are lost).

What the dump contains (made 2026-11-28 from the database owner's Workbench):

| Table | Rows | Content |
|---|---|---|
| `master_product` | 5,498 | products: 5,461 TPSO names + 37 store materials |
| `tpso_price` | 5,461 | TPSO ส่วนกลาง, ต.ค. 2569 (one month), cash price excl. VAT and delivery |
| `material_prices_long` | 185 | 37 items × 5 stores: โฮมโปร, เฮียเชษฐ (web pages, Nov 2569; 34 without a price) and ไทวัสดุ, โกลบอลเฮ้าส์, ดูโฮม (estimates, `price_basis = 'estimate'`) |
| `user_input_batch` | 0 | filled by the program |
| `user_input_line` | 0 | filled by the program (GUI) |

Price rows are identical to the database owner's Workbench export of 2026-11-28 (`new_schema_1test`); one test row in `user_input_batch` ("บ้านตัวอย่าง") was left out. On 2026-11-30 the price tables were changed to the star schema with `db/migrate_star_schema.sql` and then `db/migrate_product_id.sql` (`master_product.id` renamed `product_id`; the fact tables' own `id` removed). No price was added, removed or changed. A database imported from an older dump can run those files once, or simply import the new dump.

In code, read prices through `db.PRICES`, `db.RETAIL_PRICES`, `db.TPSO_PRICES` (one row per price with its product's fields, including `product_id`), e.g. `query("SELECT product_name, store_name, price FROM " + RETAIL_PRICES + " WHERE item_id = %s", (2,))`.

**Empty tables only.** In Workbench: File → Open SQL Script → `schema.sql` → Execute (⚡). Or:

```bash
mysql -u root -p < schema.sql
```

**Add another TPSO month.** Put the TPSO monthly price JSON file in `data_raw/`, set `.env`, then:

```bash
python import_data.py data_raw/<file>.json
```

Each row becomes a `tpso_price` row linked to the TPSO product with the same `commodityNameTH`; a name not seen before becomes a new `master_product` row (`product_id` = the file's record id, or the next free number). The app shows TPSO prices with `store_name` = `สนค. (<typeName>)` and `price_period` = `<curYear>-<MM>` in the Buddhist year (e.g. `2569-10`). A price already in the database (same product, area and month) is skipped, so re-running is safe; rows without a valid id, price or month are rejected and counted. Several files can be given at once. `db.py` holds the shared connection (`get_connection()`).

**Update the shared dump (database owner, after adding real data).** In Workbench: Server → Data Export → tick `boq_intelligence` → Dump Structure and Data → Export to Self-Contained File → tick Include Create Schema → Start Export. Or:

```bash
mysqldump -u root -p --databases boq_intelligence --no-tablespaces --set-gtid-purged=OFF > db/boq_intelligence_dump.sql
```

Then put this line back right after ``USE `boq_intelligence`;`` in the new file (an export does not write it; `tests/test_project.py` checks it). Without it, importing over a database made from an older dump fails with *ERROR 3734 ... in the referenced table 'master_product'* and leaves `master_product` missing:

```sql
DROP TABLE IF EXISTS `user_input_line`, `material_prices_long`, `tpso_price`;
```

Commit it on a branch and open a pull request.

Rules:

- Change tables only by editing `schema.sql` (and the Workbench model) on your branch and opening a pull request. Do not change tables only in your own MySQL.
- After a schema change is merged, make a new dump; everyone re-imports it.
- Dumps must contain real data only. Share a dump over 50 MB through Google Drive instead of git (GitHub rejects files over 100 MB).
- `.env` (your MySQL password) is never committed.

## ฟีเจอร์ของระบบ

รอตัดสินใจ

## Insight

แสดงในแท็บ **Insight** ของโปรแกรมทันทีที่เปิดแท็บ แต่ละรายงานมี filter, กราฟ, insight และ note อธิบายกราฟ (ตารางผลบันทึกเป็น CSV ได้) ตัวเลขและข้อความคำนวณสดจากฐานข้อมูลด้วย SQL ทุกครั้ง (filter ที่เลือกเป็นเงื่อนไขใน WHERE) ใช้ราคาร้านค้าทุกร้านในฐานข้อมูล ราคากลางคือ สนค. ส่วนกลาง ต.ค. 2569

| # | รายงาน | ไฟล์ | คำถาม | กราฟ | Filter |
|---|---|---|---|---|---|
| 1 | เปรียบเทียบราคาขายกับราคากลาง สนค. | `analytics/store_vs_tpso.py` (ข้อมูล) + `insight_sections.py` (หน้าจอ) | ราคาร้านต่างจากราคากลาง +VAT กี่ % (แปลงราคา สนค. เป็นหน่วยที่ร้านขายด้วย `convert_unit` เช่น ปูน ตัน → ถุง 50 กก., เหล็ก ตามน้ำหนัก มอก.) คู่ไหนแพงกว่าราคากลาง | การ์ด KPI 3 ใบ, แท็บ "ภาพรวมเทียบราคากลาง" (Benchmark Dot Plot: พื้นเขียว = ถูกกว่าราคากลาง, พื้นแดง = แพงกว่าราคากลาง, ชี้ที่จุดเพื่อดูราคาและการแปลงหน่วย, * = ถือว่า 1 ชิ้นเท่ากัน) และแท็บ "รายละเอียดราคา" (ตารางเรียงได้ มีคอลัมน์การแปลงหน่วย) | ร้านค้า, หมวดวัสดุ, ล้างตัวกรอง |
| 2 | ความครอบคลุมของแหล่งราคาต่อรายการที่ลูกค้าต้องการ | `analytics/store_coverage.py` (ข้อมูล) + `coverage_view.py` (หน้าจอ) | รายการ BOQ ที่ลูกค้ากรอกหรืออัปโหลด แต่ละแหล่งราคา (5 ร้าน + สนค. นับเท่ากัน) พบราคากี่ % (พบ = มีราคาที่ใช้กับหน่วยของรายการได้ ตามกติกาเดียวกับหน้าเทียบราคา BOQ) | การ์ด KPI 3 ใบ, แท็บ "ภาพรวมรายแหล่ง" (แท่ง 100% ซ้อน: มีราคา / ไม่มีราคา ชี้เพื่อดูรายละเอียด คลิกเพื่อดูรายการของแหล่งนั้น) และแท็บ "รายละเอียดรายรายการ" (ตารางรายการ x แหล่ง ✓ / — ชี้ที่ช่องเพื่อดูราคาต่อหน่วยของรายการ หรือเหตุผลที่ไม่มีราคา) | โครงการ (ค่าเริ่มต้น: ทั้งหมด), แหล่งราคา, ค้นหาชื่อรายการ, ล้างตัวกรอง; แท็บรายรายการเลือกแสดง/เรียงได้ |
| 3 | ความตรงของการค้นหาชื่อสินค้าจากคำที่ผู้ใช้กรอก | `analytics/search_match.py` (ข้อมูล) + `insight_sections.py` (หน้าจอ) | คำที่ผู้ใช้กรอกในรายการ BOQ ค้นเจอสินค้าใน `master_product.product_name` กี่ % คำไหนไม่พบในชื่อสินค้า (ใช้ปรับ `SYNONYMS` / `BOQ_TERMS` / ข้อมูลสินค้า) และเมื่อผู้ใช้เลือกสินค้าเองจากสินค้าชื่อใกล้เคียง ระบบจัดสินค้านั้นไว้อันดับที่เท่าไร (`link_method = 'suggestion'`) | การ์ด KPI 3 ใบ (ค้นเจอ %, คำที่พบ %, เลือกผลอันดับ 1 %), แท็บ "ภาพรวมความตรงของการค้นหา" (แท่ง 100%: ตรงแน่นอน / ใกล้เคียง / ไม่พบ + แท่งคำที่ไม่พบ 10 อันดับ) และแท็บ "รายละเอียดรายรายการ" (ระดับ คะแนนชื่อ สินค้าที่ใกล้ที่สุด คำที่ไม่พบ วิธีผูก อันดับ) | โครงการ (ค่าเริ่มต้น: ทั้งหมด), แหล่งที่ค้น (ทั้งหมด / ร้านค้า / สนค.), ล้างตัวกรอง |

ข้อควรรู้ตอนนำเสนอ: ข้อ 1 มีคอลัมน์ "รายละเอียดราคาร้าน" บอกยี่ห้อ/สี/ขนาดที่ร้านขายจริง ส่วนต่างบางรายการมาจากสินค้าต่างรุ่น (เช่น กระเบื้องโฮมโปรเป็นสีไอรอนเกรย์) ข้อ 1 แปลงหน่วย สนค. เป็นหน่วยร้าน จึงเทียบได้ 20 วัสดุ ยกเว้นเสาเข็ม (ร้านขายเป็นต้น สนค. เป็นเมตร แปลงไม่ได้) และอิฐมอญ (สนค. กับร้านเป็นอิฐคนละชนิด) หน่วยที่ถือว่า 1 ชิ้นเท่ากัน (เช่น ถัง = ใบ) มี * กำกับ ส่วนต่างที่สูงมาก (เช่น ถังเก็บน้ำ) ควรดูหมายเหตุราคาร้านประกอบ ข้อ 3 วัดด้วยโค้ดค้นหาจริงของโปรแกรม (`match_product` = ตรงแน่นอน, `similar_products` = ใกล้เคียง) ไม่นับรายการที่เพิ่มจากช่องค้นหา (ชื่อเป็นชื่อสินค้าอยู่แล้ว) ภาษาไทยไม่มีการตัดคำ คำที่ไม่พบจึงเป็นช่วงตัวอักษรไทยที่ติดกันทั้งช่วง (เช่น "ค่าแรงช่างปูกระเบื้อง" นับเป็น 1 คำ)


## การใช้ AI coding (Claude Code) และ version control

(เว้นไว้เติมบทเรียนภายหลัง)
