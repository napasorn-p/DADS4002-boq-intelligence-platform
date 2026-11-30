"""Insight 1: KPI cards, chart, tables and exports come from one dataset and must agree;
numbers are checked against the database."""

import unittest
from decimal import Decimal

from analytics import store_vs_tpso
from analytics.common import ALL
from db import TPSO_PRICES, query

VAT = Decimal("1.07")


class BenchmarkTest(unittest.TestCase):
    """Section 1."""

    def test_pairs_use_same_unit_vat_and_formulas(self):
        data = store_vs_tpso.dataset()
        self.assertTrue(data["pairs"])
        for p in data["pairs"]:
            ref = query("SELECT price, unit FROM " + TPSO_PRICES + " WHERE item_id = %s",
                        (p["item_id"],))[0]
            self.assertEqual(ref["unit"], p["unit"], "same unit only")
            self.assertEqual(p["ref_price"], (ref["price"] * VAT).quantize(Decimal("0.01")))
            self.assertAlmostEqual(float(p["diff"]),
                                   float(p["store_price"] - ref["price"] * VAT), delta=0.01)
            self.assertAlmostEqual(float(p["gap_pct"]),
                                   float(p["diff"]) / float(p["ref_price"]) * 100, delta=0.1)
            self.assertGreater(p["store_price"], 0)

    def test_kpis_match_the_pairs(self):
        for threshold in store_vs_tpso.THRESHOLDS:
            data = store_vs_tpso.dataset(threshold=threshold)
            (_, pairs, _), (_, store, note), (_, over, _) = store_vs_tpso.kpis(data)
            self.assertEqual(int(pairs), len(data["pairs"]))
            self.assertEqual(int(over), sum(float(p["gap_pct"]) > float(threshold)
                                            for p in data["pairs"]))
            gaps = {}
            for p in data["pairs"]:
                gaps.setdefault(p["store_name"], []).append(float(p["gap_pct"]))
            averages = {s: round(sum(g) / len(g), 1) for s, g in gaps.items()}
            best = min(averages.values())
            self.assertEqual(store.split(" / "), [s["store"] for s in data["lowest"]])
            self.assertTrue(all(averages[s] == best for s in store.split(" / ")))

    def test_threshold_changes_status_not_pairs(self):
        low, high = store_vs_tpso.dataset(threshold="5"), store_vs_tpso.dataset(threshold="20")
        self.assertEqual(len(low["pairs"]), len(high["pairs"]))
        self.assertGreaterEqual(len(low["over"]), len(high["over"]))
        self.assertTrue(all(p["status"] == "เกินเกณฑ์" for p in high["over"]))

    def test_insight_does_not_call_a_store_cheapest(self):
        text = store_vs_tpso.insight(store_vs_tpso.dataset())
        self.assertNotIn("ถูกที่สุดโดยรวม" + "คือ", text)
        self.assertIn("ไม่ใช่ข้อสรุปว่าถูกที่สุดโดยรวม", text)

    def test_tables_and_empty_filter(self):
        data = store_vs_tpso.dataset()
        columns, rows = store_vs_tpso.detail_table(data)
        self.assertEqual(len(rows), len(data["pairs"]))
        self.assertEqual(columns[:8], store_vs_tpso.DETAIL_COLUMNS)
        only = store_vs_tpso.detail_table(data, only_over=True)[1]
        self.assertEqual(len(only), len(data["over"]))
        empty = store_vs_tpso.dataset(store="ไม่มีร้านนี้")
        self.assertEqual(empty["pairs"], [])
        self.assertIn("N/A", store_vs_tpso.kpis(empty)[1][1])


class SectionPicturesTest(unittest.TestCase):
    def test_charts_and_table_pictures(self):
        try:
            import matplotlib
        except ImportError:
            self.skipTest("matplotlib not installed")
        matplotlib.use("Agg")
        import analytics
        from analytics.section_charts import draw_table
        for choices in ({}, {"store": "ไม่มี"}):
            with self.subTest(**choices):
                figure = analytics.new_figure()
                store_vs_tpso.draw_chart(figure, store_vs_tpso.dataset(**choices), "ชื่อ")
                self.assertTrue(figure.axes)
        columns, rows = store_vs_tpso.detail_table(store_vs_tpso.dataset())
        figure = analytics.new_figure()
        draw_table(figure, columns, rows, "ตาราง", fills={(0, 3): ("#D9EFEA", "#11766E")})
        self.assertTrue(figure.axes)


if __name__ == "__main__":
    unittest.main()
