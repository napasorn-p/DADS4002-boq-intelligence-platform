"""Insight 1: KPI cards, chart, tables and exports come from one dataset and must agree;
numbers are checked against the database."""

import unittest
from decimal import Decimal

from analytics import store_vs_tpso
from analytics.common import ALL
from boq_pricing import convert_unit
from db import TPSO_PRICES, query

VAT = Decimal("1.07")


class BenchmarkTest(unittest.TestCase):
    """Section 1."""

    def test_pairs_convert_the_tpso_unit_and_add_vat(self):
        data = store_vs_tpso.dataset()
        self.assertTrue(data["pairs"])
        for p in data["pairs"]:
            ref = query("SELECT price, unit, product_name FROM " + TPSO_PRICES
                        + " WHERE item_id = %s ORDER BY price_period DESC, product_id DESC",
                        (p["item_id"],))[0]
            factor, how, _ = convert_unit(p["unit"], ref["unit"], p["item_name"],
                                          ref["product_name"])
            self.assertEqual(p["converted"], how)
            self.assertEqual(p["ref_price"],
                             (ref["price"] * VAT * Decimal(factor)).quantize(Decimal("0.01")))
            self.assertAlmostEqual(float(p["diff"]), float(p["store_price"] - p["ref_price"]),
                                   delta=0.01)
            self.assertAlmostEqual(float(p["gap_pct"]),
                                   float(p["diff"]) / float(p["ref_price"]) * 100, delta=0.1)
            self.assertGreater(p["store_price"], 0)

    def test_materials_compared(self):
        data = store_vs_tpso.dataset()
        self.assertEqual(data["materials"], 20)
        self.assertGreater(data["converted"], 7, "more than the same-unit materials")
        ids = {p["item_id"] for p in data["pairs"]}
        self.assertTrue({1, 9}.isdisjoint(ids), "pile (ต้น vs เมตร) and brick are not compared")
        self.assertEqual(set(data["skipped"]), {1, 9})
        per_bag = [p for p in data["pairs"] if p["unit"] == "ถุง" and p["ref_unit"] == "ตัน"]
        self.assertTrue(per_bag, "cement: a bag in stores, a ton at สนค.")

    def test_kpis_match_the_pairs(self):
        data = store_vs_tpso.dataset()
        (_, pairs, _), (_, store, _), (_, above, _) = store_vs_tpso.kpis(data)
        self.assertEqual(int(pairs), len(data["pairs"]))
        self.assertEqual(int(above), sum(p["gap_pct"] > 0 for p in data["pairs"]))
        self.assertTrue(all(p["status"] == store_vs_tpso.ABOVE for p in data["above"]))
        gaps = {}
        for p in data["pairs"]:
            gaps.setdefault(p["store_name"], []).append(float(p["gap_pct"]))
        averages = {s: round(sum(g) / len(g), 1) for s, g in gaps.items()}
        best = min(averages.values())
        self.assertEqual(store.split(" / "), [s["store"] for s in data["lowest"]])
        self.assertTrue(all(averages[s] == best for s in store.split(" / ")))

    def test_chart_labels_have_two_lines(self):
        data = store_vs_tpso.dataset()
        for p in data["pairs"]:
            label = store_vs_tpso.chart_label(p)
            first, second = label.split("\n")
            self.assertTrue(first and second, label)
            suffix = p["unit"] + (" *" if p["assumed"] else "")
            self.assertTrue(second.endswith(suffix), label)
            back = (first + " " + second[:-len(suffix)].removesuffix(" · ")).strip()
            self.assertEqual(back, " ".join(p["item_name"].split()), "no word split")
            self.assertLessEqual(len(first), 40, label)
        cement = {"item_name": "ปูนซีเมนต์ปอร์ตแลนด์โครงสร้าง (50 กก.)", "unit": "ถุง",
                  "assumed": False}
        self.assertEqual(store_vs_tpso.chart_label(cement),
                         "ปูนซีเมนต์ปอร์ตแลนด์โครงสร้าง\n(50 กก.) · ถุง")
        paint = {"item_name": "สีทาภายนอก กึ่งเงา เกรด 10 ปี (5 แกลลอน)", "unit": "ถัง",
                 "assumed": True}
        self.assertEqual(store_vs_tpso.chart_label(paint),
                         "สีทาภายนอก กึ่งเงา เกรด\n10 ปี (5 แกลลอน) · ถัง *",
                         "a number stays with its unit")

    def test_no_threshold_left(self):
        self.assertFalse(hasattr(store_vs_tpso, "THRESHOLDS"))
        self.assertEqual([f["key"] for f in store_vs_tpso.filters()], ["store", "category"])

    def test_insight_does_not_call_a_store_cheapest(self):
        text = store_vs_tpso.insight(store_vs_tpso.dataset())
        self.assertNotIn("ถูกที่สุดโดยรวม" + "คือ", text)
        self.assertIn("ไม่ใช่ข้อสรุปว่าถูกที่สุดโดยรวม", text)

    def test_tables_and_empty_filter(self):
        data = store_vs_tpso.dataset()
        columns, rows = store_vs_tpso.detail_table(data)
        self.assertEqual(len(rows), len(data["pairs"]))
        self.assertEqual(columns[:8], store_vs_tpso.DETAIL_COLUMNS)
        only = store_vs_tpso.detail_table(data, only_above=True)[1]
        self.assertEqual(len(only), len(data["above"]))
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
