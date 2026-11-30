"""Tests for boq_pricing.py: cheapest price per line and the analysis summary."""

import unittest
from decimal import Decimal

import boq_pricing
import boq_store
from db import RETAIL_PRICES, query

STORES = ["ร้าน A", "ร้าน B"]


def line(**overrides):
    values = {"line_id": 1, "line_no": 1, "item_name": "ปูนกาว", "unit": "ถุง",
              "quantity": Decimal("10"), "unit_price": None, "note": None, "product_id": 5,
              "source": "RETAIL", "item_id": 13, "commodity_code": None,
              "category": "งานผนัง", "product_unit": "ถุง"}
    values.update(overrides)
    return values


def retail(store, price, unit="ถุง", availability="available"):
    return {"store_name": store, "price": None if price is None else Decimal(price),
            "unit": unit, "availability": availability, "note": ""}


class PriceLineTest(unittest.TestCase):
    """No database needed."""

    def test_cheapest_store_wins(self):
        result = boq_pricing.price_line(line(), [retail("ร้าน A", "139"), retail("ร้าน B", "124.39")],
                                        None, STORES)
        self.assertEqual(result["best"], {"kind": "store", "label": "ร้าน B",
                                          "price": Decimal("124.39")})
        self.assertEqual(result["total"], Decimal("1243.90"))
        self.assertEqual(result["store_count_priced"], 2)

    def test_estimate_price_is_flagged(self):
        rows = [retail("ร้าน A", "100"), dict(retail("ร้าน B", "90"), price_basis="estimate")]
        result = boq_pricing.price_line(line(), rows, None, STORES)
        self.assertEqual([s["estimate"] for s in result["stores"]], [False, True])
        self.assertEqual(result["best"]["label"], "ร้าน B")  # estimates still count

    def test_normalize_and_expand(self):
        self.assertEqual(boq_pricing.normalize("ก๊อก น้ำ"), boq_pricing.normalize("ก็อกน้ำ"))
        self.assertEqual(boq_pricing.normalize(" PVC "), "pvc")
        forms = [form for form, _ in boq_pricing.expand_query("ท่อ PVC")]
        self.assertEqual(forms[0], boq_pricing.normalize("ท่อ PVC"))
        self.assertIn(boq_pricing.normalize("ท่อพีวีซี"), forms)

    def test_similarity(self):
        sim = boq_pricing.similarity
        self.assertEqual(sim("กระเบื้อง 60×60", "กระเบื้อง 60 x 60"), 1.0)  # sizes written alike
        self.assertGreater(sim("อิฐมวลเบา", "อิฐมวลเบามาตรฐาน 7.5 ซม."),
                           sim("อิฐมวลเบา", "อิฐมอญแดง 2 รู"))
        self.assertEqual(sim("", "อะไรก็ได้"), 0.0)

    def test_store_without_price_shows_status(self):
        result = boq_pricing.price_line(
            line(), [retail("ร้าน A", "139"), retail("ร้าน B", None, availability="quote_only")],
            None, STORES)
        self.assertEqual(result["best"]["label"], "ร้าน A")
        self.assertEqual(result["stores"][1]["status"], "ต้องขอใบเสนอราคา")
        self.assertEqual(result["store_count_priced"], 1)

    def test_other_unit_is_not_compared(self):
        """A price in another unit with no known conversion is not compared."""
        result = boq_pricing.price_line(line(), [retail("ร้าน A", "50", unit="ตัน")], None, STORES)
        self.assertIsNone(result["best"])
        self.assertIsNone(result["total"])
        self.assertIn("แปลงเป็นถุงไม่ได้", result["stores"][0]["status"])

    def test_other_unit_is_converted_to_the_line_unit(self):
        """The line's unit wins: 2,000 / ตัน for a 50 kg bag is 100 / ถุง."""
        row = dict(retail("ร้าน A", "2000", unit="ตัน"), product_name="ปูน 50 กก.")
        result = boq_pricing.price_line(line(item_name="ปูนซีเมนต์ 50 กก."), [row], None, STORES)
        store = result["stores"][0]
        self.assertEqual(store["price"], Decimal("100.00"))
        self.assertEqual(store["original"], (Decimal("2000"), "ตัน"))
        self.assertEqual(store["converted"], "ถุง 50 กก. = 0.05 ตัน")
        self.assertEqual(result["total"], Decimal("1000.00"))  # 10 ถุง

    def test_tpso_price_is_converted(self):
        tpso = {"price": Decimal("1000"), "unit": "ตัน", "product_name": "ปูน บรรจุ 50 กก./ถุง",
                "price_period": "2569-10"}
        result = boq_pricing.price_line(line(source="TPSO", item_id=None), [], tpso, STORES)
        self.assertEqual(result["best"]["kind"], "tpso")
        self.assertEqual(result["best"]["price"], Decimal("53.50"))  # 1,070 x 0.05

    def test_convert_unit(self):
        conv = boq_pricing.convert_unit
        self.assertEqual(conv("คิว", "ลบ.ม.")[0], 1)                      # same unit, other name
        self.assertEqual(conv("เส้น", "ท่อน")[:2], (1, "1 เส้น = 1 ท่อน"))
        self.assertEqual(conv("กก.", "ตัน")[0], Decimal("0.001"))
        self.assertEqual(conv("ถุง", "ตัน", "ปูน 50 กก.")[0], Decimal("0.05"))
        self.assertEqual(conv("เส้น", "ตัน", "เหล็กเส้นกลม SR24 9 มม. (ยาว 10 ม.)")[0],
                         Decimal("0.00499"))                              # 0.499 kg/m x 10 m
        self.assertEqual(conv("ก้อน", "ตร.ม.", "", "บล็อกมวลเบา 20 x 60 x 7.5 ซม.")[0],
                         Decimal("0.12"))
        self.assertEqual(conv("ก้อน", "100 ก้อน/ถุง")[0], Decimal("0.01"))
        self.assertEqual(conv("เมตร", "ม้วน", "", "สายไฟ VAF (100 เมตร)")[0], Decimal("0.01"))
        self.assertEqual(conv("กก.", "ถุง", "", "ปูนกาว (20 กก.)")[0], Decimal(1) / 20)
        self.assertTrue(conv("ชุด", "อัน")[2])                              # assumed, shown so
        self.assertIsNone(conv("ตร.ม.", "ถุง"))

    def test_tpso_product_uses_price_plus_vat(self):
        tpso = {"price": Decimal("100"), "unit": "ถุง", "product_name": "x", "price_period": "2569-10"}
        result = boq_pricing.price_line(line(source="TPSO", item_id=None), [], tpso, STORES)
        self.assertEqual(result["best"], {"kind": "tpso", "label": boq_pricing.TPSO_LABEL,
                                          "price": Decimal("107.00")})

    def test_typed_price_is_last_choice(self):
        result = boq_pricing.price_line(line(source=None, item_id=None, product_id=None,
                                             unit_price=Decimal("20")), [], None, STORES)
        self.assertEqual(result["best"]["kind"], "typed")
        self.assertEqual(result["total"], Decimal("200.00"))

    def test_summarize(self):
        both = boq_pricing.price_line(line(), [retail("ร้าน A", "10"), retail("ร้าน B", "12")],
                                      None, STORES)
        only_b = boq_pricing.price_line(line(line_id=2, category="งานหลังคา"),
                                        [retail("ร้าน B", "5")], None, STORES)
        nothing = boq_pricing.price_line(line(line_id=3, product_id=None, source=None), [], None,
                                         STORES)
        summary = boq_pricing.summarize([both, only_b, nothing], STORES)
        self.assertEqual((summary["count"], summary["priced"], summary["multi"]), (3, 2, 1))
        self.assertEqual(summary["total"], Decimal("150.00"))
        self.assertEqual(summary["wins"], {"ร้าน A": 1, "ร้าน B": 0})
        self.assertEqual([s["store"] for s in summary["complete_stores"]], ["ร้าน A", "ร้าน B"])
        self.assertEqual(summary["categories"][0], ("งานผนัง", Decimal("100.00")))


class PricedLinesDatabaseTest(unittest.TestCase):
    def setUp(self):
        self.batch_id = boq_store.create_batch("TEST pricing", "unittest")
        self.counts = self._counts()

    def tearDown(self):
        boq_store.delete_batch(self.batch_id)
        self.assertEqual(self._counts(), self.counts, "price tables must never change")

    @staticmethod
    def _counts():
        return [query(f"SELECT COUNT(*) AS n FROM {t}")[0]["n"]
                for t in ("master_product", "tpso_price", "material_prices_long")]

    def test_retail_line_compares_every_store(self):
        rows = query("SELECT product_id, item_id, product_name, unit FROM " + RETAIL_PRICES +
                     " WHERE price IS NOT NULL ORDER BY product_id, store_name LIMIT 1")
        if not rows:
            self.skipTest("no retail prices loaded")
        product = rows[0]
        boq_store.add_line(self.batch_id, product["product_name"][:255], product["unit"], 2,
                           product_id=product["product_id"])
        prices = query("SELECT price FROM material_prices_long"
                       " WHERE product_id = %s AND unit = %s AND price IS NOT NULL",
                       (product["product_id"], product["unit"]))
        result = boq_pricing.priced_lines(self.batch_id)[0]
        self.assertEqual(result["best"]["price"], min(p["price"] for p in prices))
        self.assertEqual(result["store_count_priced"], len(prices))
        self.assertEqual(result["total"], 2 * result["best"]["price"])

    def test_find_products(self):
        result = boq_pricing.find_products("ปูน", limit=3)
        self.assertLessEqual(len(result["rows"]), 3)
        self.assertEqual(result["total"], result["store_count"] + result["tpso_count"])
        sources = [r["source"] for r in result["rows"]]
        self.assertEqual(sources, sorted(sources, key=lambda s: s != "RETAIL"))  # stores first
        self.assertEqual(boq_pricing.find_products("  ")["total"], 0)

    def test_search_ignores_tone_marks(self):
        a = boq_pricing.find_products("ก๊อกน้ำ", limit=50)
        b = boq_pricing.find_products("ก็อก น้ำ", limit=50)
        self.assertEqual([r["product_id"] for r in a["rows"]], [r["product_id"] for r in b["rows"]])

    def test_search_uses_synonyms(self):
        direct = boq_pricing.find_products("พีวีซี", limit=1)["total"]
        if direct == 0:
            self.skipTest("no พีวีซี products loaded")
        result = boq_pricing.find_products("ท่อ PVC", limit=1)
        self.assertGreater(result["total"], boq_pricing.find_products("ท่อ PVC น้ำดี")["total"])
        self.assertIn("พีวีซี", result["synonyms"])

    def test_estimate_stores(self):
        estimated = boq_pricing.estimate_stores()
        self.assertTrue(estimated <= set(boq_pricing.stores()))
        for store in estimated:
            rows = query("SELECT COUNT(*) AS n FROM material_prices_long"
                         " WHERE store_name = %s AND price IS NOT NULL"
                         " AND NOT (price_basis <=> 'estimate')", (store,))
            self.assertEqual(rows[0]["n"], 0, store)

    def test_similar_store_items(self):
        found = boq_pricing.similar_store_items("กระเบื้องพื้น", "ตร.ม.", "60×60 ซม.")
        if not found:
            self.skipTest("no tile prices loaded")
        self.assertIn("60x60", found[0]["name"])
        self.assertTrue(found[0]["same_unit"])
        self.assertEqual(found, sorted(found, key=lambda f: -f["score"]))
        self.assertEqual(boq_pricing.similar_store_items("เต้ารับไฟฟ้า", "ชุด"), [])
        # a shared size alone ("1/2 นิ้ว") is not a match
        self.assertEqual(boq_pricing.similar_store_items("ประตูน้ำ", "ตัว", "ทองเหลือง 1/2 นิ้ว"), [])

    def test_similar_item_in_another_unit_shows_converted_price(self):
        found = boq_pricing.similar_store_items("สายไฟ VAF 2x2.5", "เมตร")
        if not found:
            self.skipTest("no cable prices loaded")
        item = found[0]
        self.assertFalse(item["same_unit"])
        self.assertEqual(item["converted"], "ม้วนละ 100 เมตร")
        self.assertEqual(item["line_price"], (item["min_price"] / 100).quantize(Decimal("0.01")))

    def test_similar_item_link_compares_stores(self):
        found = boq_pricing.similar_store_items("ปูนซีเมนต์ 50 กก", "ถุง")
        if not found:
            self.skipTest("no cement prices loaded")
        line_id = boq_store.add_line(self.batch_id, "ปูนซีเมนต์ 50 กก", "ถุง", 4)
        self.assertEqual(boq_pricing.priced_lines(self.batch_id)[0]["store_count_priced"], 0)
        boq_store.link_product(line_id, found[0]["product_id"])
        line = boq_pricing.priced_lines(self.batch_id)[0]
        self.assertEqual(line["store_count_priced"], found[0]["store_count"])
        self.assertEqual((line["item_name"], line["unit"]), ("ปูนซีเมนต์ 50 กก", "ถุง"))
        self.assertEqual(line["best"]["price"], found[0]["min_price"])

    def test_search_materials(self):
        rows, _more = boq_pricing.search_materials("ปูน", limit=3)
        self.assertLessEqual(len(rows), 3)
        self.assertEqual([r["price"] for r in rows], sorted(r["price"] for r in rows))
        self.assertEqual(boq_pricing.search_materials("  "), ([], False))


if __name__ == "__main__":
    unittest.main()
