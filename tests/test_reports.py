"""Checks of the numbers in the four insight reports (analytics/)."""

import unittest
from decimal import Decimal

import analytics
from analytics import spec_spread, store_coverage, store_vs_tpso, unit_converted
from db import query

ESTIMATED_STORES = {r["store_name"] for r in query(
    "SELECT DISTINCT store_name FROM material_prices_long WHERE price_basis = 'estimate'")}


def result(run):
    return analytics.run_report({"title": run.__module__, "run": run})


class ReportNumbersTest(unittest.TestCase):
    def test_store_vs_tpso_uses_observed_prices_and_correct_gap(self):
        res = result(store_vs_tpso.run)
        self.assertTrue(res["rows"])
        for store, _item, _unit, price, tpso_vat, gap, _note in res["rows"]:
            self.assertNotIn(store, ESTIMATED_STORES)
            self.assertAlmostEqual(float(gap), float((price - tpso_vat) / tpso_vat * 100), delta=0.2)

    def test_unit_conversion_of_cement(self):
        tpso = query("SELECT price FROM master_product WHERE source = 'TPSO' AND item_id = 2")[0]
        expected = (tpso["price"] * Decimal("1.07") * Decimal("0.05")).quantize(Decimal("0.01"))
        cement = [r for r in result(unit_converted.run)["rows"] if r[0].startswith("ปูนซีเมนต์ปอร์ตแลนด์")]
        self.assertTrue(cement)
        for row in cement:
            self.assertEqual(row[4], expected)
            self.assertNotIn(row[1], ESTIMATED_STORES)

    def test_store_coverage_adds_up(self):
        for store, items, priced, not_sold, quote_only, pct in result(store_coverage.run)["rows"]:
            self.assertNotIn(store, ESTIMATED_STORES)
            self.assertEqual(priced + not_sold + quote_only, items, store)
            self.assertEqual(pct, round(priced / items * 100))

    def test_spec_spread_groups_are_large_enough(self):
        rows = result(spec_spread.run)["rows"]
        self.assertTrue(rows)
        for group, _unit, n, low, avg, high, ratio, _cv, _saving in rows:
            self.assertGreaterEqual(n, spec_spread.MIN_ITEMS, group)
            self.assertTrue(low <= avg <= high, group)
            self.assertGreaterEqual(ratio, 1)


if __name__ == "__main__":
    unittest.main()
