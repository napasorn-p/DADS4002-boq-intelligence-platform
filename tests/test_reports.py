"""Checks of the numbers, filters and charts of the four insight reports (analytics/)."""

import itertools
import unittest
from decimal import Decimal

import analytics
from analytics import common, spec_spread, store_coverage, store_vs_tpso, unit_converted
from db import query


def result(run, **choices):
    return analytics.run_report({"title": run.__module__, "run": run}, choices)


class ReportNumbersTest(unittest.TestCase):
    def test_store_vs_tpso_gap(self):
        res = result(store_vs_tpso.run)
        self.assertTrue(res["rows"])
        for _store, _item, _unit, price, tpso_vat, gap, _note in res["rows"]:
            self.assertAlmostEqual(float(gap), float((price - tpso_vat) / tpso_vat * 100), delta=0.2)

    def test_unit_conversion_of_cement(self):
        tpso = query("SELECT price FROM master_product WHERE source = 'TPSO' AND item_id = 2")[0]
        expected = (tpso["price"] * Decimal("1.07") * Decimal("0.05")).quantize(Decimal("0.01"))
        cement = [r for r in result(unit_converted.run)["rows"] if r[0].startswith("ปูนซีเมนต์ปอร์ตแลนด์")]
        self.assertTrue(cement)
        for row in cement:
            self.assertEqual(row[4], expected)

    def test_store_coverage_adds_up(self):
        for store, items, priced, not_sold, quote_only, pct in result(store_coverage.run)["rows"]:
            self.assertEqual(priced + not_sold + quote_only, items, store)
            self.assertEqual(pct, round(priced / items * 100))

    def test_spec_spread_groups_are_large_enough(self):
        rows = result(spec_spread.run)["rows"]
        self.assertTrue(rows)
        for group, _unit, n, low, avg, high, ratio, _cv, _saving in rows:
            self.assertGreaterEqual(n, spec_spread.MIN_ITEMS, group)
            self.assertTrue(low <= avg <= high, group)
            self.assertGreaterEqual(ratio, 1)


class ReportFiltersTest(unittest.TestCase):
    def test_store_filter_keeps_only_that_store(self):
        store = common.stores()[0]
        for run in (store_vs_tpso.run, unit_converted.run, store_coverage.run):
            rows = result(run, store=store)["rows"]
            column = 1 if run is unit_converted.run else 0
            self.assertTrue(rows, run.__module__)
            self.assertEqual({r[column] for r in rows}, {store}, run.__module__)

    def test_category_filter_counts_that_category(self):
        category = common.categories()[0]
        expected = query("SELECT COUNT(DISTINCT item_id) AS n FROM material_prices_long"
                         " WHERE category = %s", (category,))[0]["n"]
        for row in result(store_coverage.run, category=category)["rows"]:
            self.assertEqual(row[1], expected)

    def test_threshold_changes_the_note_not_the_rows(self):
        low, high = result(store_vs_tpso.run, threshold="5"), result(store_vs_tpso.run, threshold="20")
        self.assertEqual(low["rows"], high["rows"])
        self.assertIn("5%", low["note"])
        self.assertIn("20%", high["note"])

    def test_group_filter(self):
        rows = result(spec_spread.run, group=spec_spread.GROUPS[0][0])["rows"]
        self.assertEqual([r[0] for r in rows], [spec_spread.GROUPS[0][0]])
        rows = result(unit_converted.run, group="เหล็ก")["rows"]
        self.assertTrue(rows)
        self.assertTrue(all(r[0].startswith("เหล็ก") for r in rows))


class ReportChartsTest(unittest.TestCase):
    """Every report draws a chart for every filter combination (no window needed)."""

    @classmethod
    def setUpClass(cls):
        try:
            import matplotlib
        except ImportError:
            raise unittest.SkipTest("matplotlib not installed")
        matplotlib.use("Agg")

    def test_every_filter_combination_draws(self):
        for report in analytics.REPORTS:
            specs = analytics.report_filters(report)
            keys = [spec["key"] for spec in specs]
            for combo in itertools.product(*[spec["options"] for spec in specs]):
                choices = dict(zip(keys, combo))
                with self.subTest(report=report["title"], **choices):
                    figure = analytics.draw_chart(report, analytics.run_report(report, choices))
                    self.assertTrue(figure.axes)


if __name__ == "__main__":
    unittest.main()
