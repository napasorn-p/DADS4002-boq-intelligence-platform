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

    def test_search_materials(self):
        rows, _more = boq_pricing.search_materials("ปูน", limit=3)
        self.assertLessEqual(len(rows), 3)
        self.assertEqual([r["price"] for r in rows], sorted(r["price"] for r in rows))
        self.assertEqual(boq_pricing.search_materials("  "), ([], False))


if __name__ == "__main__":
    unittest.main()
