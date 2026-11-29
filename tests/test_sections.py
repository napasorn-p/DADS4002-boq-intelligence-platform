"""Insights 1, 2 and 4: KPI cards, charts, tables and exports come from one dataset per
section and must agree; numbers are checked against the database."""

import unittest
from decimal import Decimal

from analytics import spec_spread, store_vs_tpso, unit_converted
from analytics.common import ALL
from db import query

VAT = Decimal("1.07")


class BenchmarkTest(unittest.TestCase):
    """Section 1."""

    def test_pairs_use_same_unit_vat_and_formulas(self):
        data = store_vs_tpso.dataset()
        self.assertTrue(data["pairs"])
        for p in data["pairs"]:
            ref = query("SELECT price, unit FROM master_product WHERE source = 'TPSO'"
                        " AND item_id = %s", (p["item_id"],))[0]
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


class UnitPriceTest(unittest.TestCase):
    """Section 2."""

    def test_reference_price_per_purchasing_unit(self):
        data = unit_converted.dataset()
        self.assertEqual(len(data["materials"]), len(unit_converted.CONVERSIONS))
        for m in data["materials"]:
            ref = query("SELECT price FROM master_product WHERE source = 'TPSO' AND item_id = %s",
                        (m["item_id"],))[0]["price"]
            factor = Decimal(str(unit_converted.CONVERSIONS[m["item_id"]][1]))
            self.assertEqual(m["ref_price"], (ref * VAT * factor).quantize(Decimal("0.01")))
            self.assertIn(m["unit"], ("ถุง", "เส้น", "ก้อน"))

    def test_lowest_price_and_ties(self):
        for m in unit_converted.dataset()["materials"]:
            prices = {s: c["price"] for s, c in m["cells"].items() if c["price"] is not None}
            lowest = min(prices.values())
            self.assertEqual(m["lowest"], lowest)
            self.assertEqual(sorted(m["lowest_stores"]),
                             sorted(s for s, p in prices.items() if p == lowest))

    def test_missing_prices_are_not_zero(self):
        for m in unit_converted.dataset()["materials"]:
            for c in m["cells"].values():
                self.assertTrue(c["price"] is None or c["price"] > 0)
        _, rows = unit_converted.matrix_table(unit_converted.dataset())
        self.assertNotIn(0, [v for r in rows for v in r])

    def test_kpis(self):
        data = unit_converted.dataset()
        (_, materials, _), (_, prices, _), (_, below, share) = unit_converted.kpis(data)
        priced = [c for m in data["materials"] for c in m["cells"].values() if c["price"]]
        self.assertEqual(int(prices), len(priced))
        n_below = sum(c["price"] < c["ref_price"] for c in priced)
        self.assertEqual(below, f"{n_below}/{len(priced)}")
        self.assertEqual(int(materials), len(data["compared"]))

    def test_filters(self):
        steel = unit_converted.dataset(group="เหล็ก")
        self.assertEqual({m["group"] for m in steel["materials"]}, {"เหล็ก"})
        name = unit_converted.material_options("เหล็ก")[1]
        one = unit_converted.dataset(material=name)
        self.assertEqual([m["item_name"] for m in one["materials"]], [name])
        store = unit_converted.dataset(store="โฮมโปร")
        self.assertEqual(store["stores"], ["โฮมโปร"])
        self.assertEqual(unit_converted.dataset(material="ไม่มี")["materials"], [])


class BrandTest(unittest.TestCase):
    """Section 4."""

    def test_one_point_per_product_code(self):
        data = spec_spread.dataset()
        codes = [m["code"] for m in data["models"]]
        self.assertEqual(len(codes), len(set(codes)))
        for m in data["models"]:
            row = query("SELECT commodityNameTH, priceCur FROM tpso_price WHERE commodityCode = %s",
                        (m["code"],))[0]
            self.assertEqual((row["commodityNameTH"], row["priceCur"]), (m["name"], m["price"]))

    def test_group_statistics(self):
        data = spec_spread.dataset()
        for g in data["groups"]:
            prices = [float(m["price"]) for m in g["models"]]
            mean = sum(prices) / len(prices)
            sd = (sum((p - mean) ** 2 for p in prices) / len(prices)) ** 0.5
            self.assertEqual(g["n"], len(prices))
            self.assertGreaterEqual(g["n"], spec_spread.MIN_ITEMS)
            self.assertAlmostEqual(float(g["ratio"]), max(prices) / min(prices), delta=0.01)
            self.assertAlmostEqual(g["cv"], sd / mean * 100, delta=0.1)
            self.assertAlmostEqual(g["saving"], (mean - min(prices)) / mean * 100, delta=0.1)
            for m in g["models"]:
                self.assertAlmostEqual(float(m["ratio"]), float(m["price"]) / min(prices),
                                       delta=0.01)
                self.assertEqual(m["is_low"], float(m["price"]) == min(prices))
                self.assertEqual(m["is_high"], float(m["price"]) == max(prices))
        ratios = [g["ratio"] for g in data["groups"]]
        self.assertEqual(ratios, sorted(ratios, reverse=True))

    def test_brand_and_model_from_names(self):
        self.assertEqual(spec_spread.brand_of("ปูน ... ตราทีพีไอ รุ่น M200"), "ทีพีไอ")
        self.assertEqual(spec_spread.brand_of("กระเบื้อง ตรา SCG รุ่น ไฮบริด ขนาด 50"), "SCG")
        self.assertEqual(spec_spread.model_of("กระเบื้อง ตรา SCG รุ่น ไฮบริด ขนาด 50"), "ไฮบริด")
        self.assertEqual(spec_spread.model_of("สีน้ำ ชนิดด้าน มาร์ค"), "")
        data = spec_spread.dataset()
        self.assertTrue(all(m["brand"] for m in data["models"]), "every TPSO name has ตรา")

    def test_kpis_tables_and_insight(self):
        data = spec_spread.dataset()
        (_, groups, _), (_, models, _), (_, ratio, top) = spec_spread.kpis(data)
        self.assertEqual(int(groups), len(data["groups"]))
        self.assertEqual(int(models), len(data["models"]))
        self.assertEqual(top, data["groups"][0]["group"])
        _, rows = spec_spread.model_table(data)
        self.assertEqual(len(rows), len(data["models"]))
        keys = [(r[2], r[4]) for r in rows]
        self.assertEqual(keys, sorted(keys), "group, then price ascending")
        text = spec_spread.insight(data)
        self.assertIn("ควรตรวจสอบคุณสมบัติและมาตรฐานก่อนพิจารณาใช้ทดแทน", text)
        self.assertNotIn("ประหยัดได้", text)

    def test_group_filter_and_axis(self):
        name = spec_spread.filters()[0]["options"][1]
        data = spec_spread.dataset(group=name, scale="บาท")
        self.assertEqual([g["group"] for g in data["groups"]], [name])
        self.assertFalse(data["ratio_axis"])
        self.assertEqual(spec_spread.dataset(group="ไม่มี")["groups"], [])


class SectionPicturesTest(unittest.TestCase):
    def test_charts_and_table_pictures(self):
        try:
            import matplotlib
        except ImportError:
            self.skipTest("matplotlib not installed")
        matplotlib.use("Agg")
        import analytics
        from analytics.section_charts import draw_table
        for module, empty in ((store_vs_tpso, {"store": "ไม่มี"}),
                              (unit_converted, {"material": "ไม่มี"}),
                              (spec_spread, {"group": "ไม่มี"})):
            for choices in ({}, empty):
                with self.subTest(module=module.__name__, **choices):
                    figure = analytics.new_figure()
                    module.draw_chart(figure, module.dataset(**choices), "ชื่อ")
                    self.assertTrue(figure.axes)
        columns, rows = unit_converted.matrix_table(unit_converted.dataset())
        figure = analytics.new_figure()
        draw_table(figure, columns, rows, "ตาราง", fills={(0, 3): ("#D9EFEA", "#11766E")})
        self.assertTrue(figure.axes)


if __name__ == "__main__":
    unittest.main()
