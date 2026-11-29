"""Tests for boq_pricing.py: cheapest price per line and the analysis summary."""

import unittest
from decimal import Decimal

import boq_pricing
import boq_store
from db import query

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
        result = boq_pricing.price_line(line(), [retail("ร้าน A", "50", unit="ตัน")], None, STORES)
        self.assertIsNone(result["best"])
        self.assertIsNone(result["total"])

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
        rows = query("SELECT id, item_id, product_name, unit FROM master_product"
                     " WHERE source = 'RETAIL' AND price IS NOT NULL ORDER BY id LIMIT 1")
        if not rows:
            self.skipTest("no retail prices loaded")
        product = rows[0]
        boq_store.add_line(self.batch_id, product["product_name"][:255], product["unit"], 2,
                           product_id=product["id"])
        prices = query("SELECT price FROM master_product WHERE source = 'RETAIL'"
                       " AND item_id = %s AND unit = %s AND price IS NOT NULL",
                       (product["item_id"], product["unit"]))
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
        self.assertEqual([r["id"] for r in a["rows"]], [r["id"] for r in b["rows"]])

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
            rows = query("SELECT COUNT(*) AS n FROM master_product WHERE source = 'RETAIL'"
                         " AND store_name = %s AND price IS NOT NULL"
                         " AND NOT (price_basis <=> 'estimate')", (store,))
            self.assertEqual(rows[0]["n"], 0, store)

    def test_similar_store_items(self):
        found = boq_pricing.similar_store_items("กระเบื้องพื้น", "ตร.ม.", "60×60 ซม.")
        if not found:
            self.skipTest("no tile prices loaded")
        self.assertIn("60x60", found[0]["name"])
        self.assertTrue(all(item["unit"] == "ตร.ม." for item in found))  # same unit only
        self.assertEqual(found, sorted(found, key=lambda f: -f["score"]))
        self.assertEqual(boq_pricing.similar_store_items("เต้ารับไฟฟ้า", "ชุด"), [])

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
