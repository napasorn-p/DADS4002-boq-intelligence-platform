"""Uploaded BOQ lines are linked to a price by keyword only when the match is sure
(boq_pricing.match_product, boq_store.auto_link). Checked against the team database."""

import tempfile
import unittest
from pathlib import Path

import boq_pricing
import boq_store

TEST_USER = "unittest"


class MatchProductTest(unittest.TestCase):
    def match(self, name, unit):
        return boq_pricing.match_product(name, unit)

    def test_boq_wording_finds_store_prices(self):
        for name, unit, expected in (("งานทรายหยาบ", "ลบ.ม.", "ทรายหยาบ"),
                                     ("เหล็กเสริม DB 12 มม.", "เส้น", "เหล็กข้ออ้อย SD40T 12 มม."),
                                     ("เหล็กเสริม RB 9 มม.", "เส้น", "เหล็กเส้นกลม SR24 9 มม."),
                                     ("ท่อ PVC น้ำดี 1/2 นิ้ว", "เส้น", "ท่อ PVC น้ำดี 1/2 นิ้ว")):
            with self.subTest(name=name):
                found = self.match(name, unit)
                self.assertIsNotNone(found)
                self.assertEqual(found["source"], "RETAIL", "store before TPSO")
                self.assertTrue(found["name"].startswith(expected), found["name"])

    def test_tpso_when_no_store_sells_it(self):
        found = self.match("เหล็กเสริม RB 6 มม.", "เส้น")
        self.assertEqual(found["source"], "TPSO")
        self.assertIn("6 มม.", found["name"])
        self.assertIn("SR.24", found["name"])
        self.assertIn("2.22 กก.", found["converted"], "ตัน -> เส้น by bar weight")
        self.assertEqual(self.match("ลวดผูกเหล็ก", "กก.")["source"], "TPSO")

    def test_not_sure_means_not_linked(self):
        for name, unit in (("งานขุดหลุม", "ลบ.ม."),                  # labour, no price
                           ("ตงเหล็ก C-150x75x20x3.2 มม.", "ท่อน"),    # only 150x50 is priced
                           ("ปูน", "ถุง"),                            # many kinds of cement
                           ("เหล็กเสริม RB 7 มม.", "เส้น"),            # no 7 มม. bar
                           ("ทรายหยาบ", "ชุด"),                       # unit does not convert
                           ("", "ชิ้น")):
            with self.subTest(name=name):
                self.assertIsNone(self.match(name, unit))

    def test_sizes_must_all_match(self):
        keywords, sizes = boq_pricing.match_keywords("ตงเหล็ก C-150x75x20x3.2 มม.")
        self.assertEqual(keywords, [boq_pricing.normalize("เหล็กตัวซี")])
        self.assertEqual({str(s) for s in sizes}, {"1.5E+2", "75", "2E+1", "3.2"})
        self.assertNotIn(boq_pricing.normalize("นิ้ว"),
                         boq_pricing.match_keywords("ท่อ 1/2 นิ้ว")[0])


class AutoLinkImportTest(unittest.TestCase):
    def import_text(self, text):
        handle = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False,
                                             encoding="utf-8-sig", newline="")
        handle.write(text)
        handle.close()
        self.addCleanup(Path(handle.name).unlink)
        batch_id, saved, errors = boq_store.import_file(handle.name, TEST_USER)
        self.addCleanup(boq_store.delete_batch, batch_id)
        self.batch_id = batch_id
        return boq_store.list_lines(batch_id), saved, errors

    def test_upload_links_only_sure_lines_and_keeps_typed_prices(self):
        lines, saved, errors = self.import_text(
            "item_name,unit,quantity,unit_price,commodity_code,note\n"
            "งานทรายหยาบ,ลบ.ม.,3,,,\n"
            "เหล็กเสริม RB 6 มม.,เส้น,20,,,\n"
            "งานขุดหลุม,ลบ.ม.,5,,,\n"
            "เหล็กเสริม DB 12 มม.,เส้น,10,250,,ราคาที่ผู้รับเหมาเสนอ\n")
        self.assertEqual((saved, errors), (4, []))
        linked = [line["product_id"] is not None for line in lines]
        self.assertEqual(linked, [True, True, False, False],
                         "sand and RB6 linked; labour not found; typed price kept")
        self.assertEqual(lines[3]["unit_price"], 250)
        priced = boq_pricing.priced_lines(self.batch_id)
        sand = [s for s in priced[0]["stores"] if s["price"] is not None]
        self.assertGreater(len(sand), 1, "the linked sand line is compared across stores")

    def test_read_csv_alone_does_not_link(self):
        rows, _ = boq_store.read_csv("item_name,unit,quantity\nงานทรายหยาบ,ลบ.ม.,3\n")
        self.assertIsNone(rows[0]["product_id"], "linking happens only when importing")



class SimilarProductsTest(unittest.TestCase):
    """Suggestions (user confirms) search every product_name in master_product."""

    LONG_NOTE = "งานฐานราก ตอม่อ เสา คาน พื้น ชั้นล่าง ตามแบบ ST-01"

    def test_a_long_note_does_not_hide_suggestions(self):
        without = boq_pricing.similar_products("ปูนซีเมนต์", "กก.")
        with_note = boq_pricing.similar_products("ปูนซีเมนต์", "กก.", self.LONG_NOTE)
        self.assertTrue(with_note)
        self.assertEqual([f["product_id"] for f in with_note], [f["product_id"] for f in without])

    def test_stores_and_tpso_both_searched(self):
        found = boq_pricing.similar_products("ปูนซีเมนต์", "กก.")
        self.assertEqual({f["source"] for f in found}, {"RETAIL", "TPSO"})
        for f in found:
            self.assertIsNotNone(f["line_price"], "every cement price converts to กก.")
        tpso = [f for f in found if f["source"] == "TPSO"][0]
        price = boq_pricing.query("SELECT price FROM " + boq_pricing.TPSO_PRICES +
                                  " WHERE product_id = %s", (tpso["product_id"],))[0]["price"]
        self.assertEqual(tpso["price"], boq_pricing.with_vat(price), "TPSO shown with VAT")

    def test_boq_wording_and_sizes(self):
        found = boq_pricing.similar_products("เหล็กเสริม RB 6 มม.", "เส้น")
        self.assertIn("6 มม.", found[0]["name"], "the 6 mm bar comes first")
        found = boq_pricing.similar_products("ตงเหล็ก C-150x75x20x3.2 มม.", "ท่อน")
        self.assertTrue(found and "ตัวซี" in found[0]["name"])

    def test_nothing_for_labour(self):
        self.assertEqual(boq_pricing.similar_products("งานขุดหลุม", "ลบ.ม."), [])
        self.assertEqual(boq_pricing.similar_products("", "ชิ้น"), [])

    def test_linking_a_tpso_suggestion_prices_the_line(self):
        batch_id = boq_store.create_batch("ทดสอบ similar", TEST_USER)
        self.addCleanup(boq_store.delete_batch, batch_id)
        line_id = boq_store.add_line(batch_id, "ปูนซีเมนต์", "กก.", 924, note=self.LONG_NOTE)
        tpso = [f for f in boq_pricing.similar_products("ปูนซีเมนต์", "กก.", self.LONG_NOTE)
                if f["source"] == "TPSO"][0]
        boq_store.link_product(line_id, tpso["product_id"])
        line = boq_pricing.priced_lines(batch_id)[0]
        self.assertEqual(line["best"]["price"], tpso["line_price"])


if __name__ == "__main__":
    unittest.main()
