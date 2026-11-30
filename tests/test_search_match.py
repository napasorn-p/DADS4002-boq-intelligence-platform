"""Insight 3 (analytics/search_match.py): how well the words users type match product
names, and how a line got its product (user_input_line.link_method). A real BOQ is
imported (real price data) and removed afterwards."""

import unittest

import boq_pricing
import boq_store
from analytics import search_match as sm
from db import query
from tests.test_coverage import import_boq


class LinkMethodTest(unittest.TestCase):
    def setUp(self):
        self.batch_id, self.project = import_boq(self)

    def methods(self):
        return {l["item_name"]: l["link_method"] for l in boq_store.list_lines(self.batch_id)}

    def test_upload_records_how_lines_were_linked(self):
        methods = self.methods()
        self.assertEqual(methods["งานทรายหยาบ"], "auto")
        self.assertIsNone(methods["งานขุดหลุม"], "not linked")
        self.assertIsNone(methods["เหล็กเสริม DB 12 มม."], "typed price, not linked")
        batch_id, _ = import_boq(self, "item_name,unit,quantity,unit_price,commodity_code\n"
                                       "ปูนซีเมนต์,ตัน,1,,1501040200200000\n", "รหัส")
        self.assertEqual(boq_store.list_lines(batch_id)[0]["link_method"], "code")

    def test_link_edit_and_unlink(self):
        line_id = boq_store.add_line(self.batch_id, "ปูนซีเมนต์", "กก.", 5)
        found = boq_pricing.similar_products("ปูนซีเมนต์", "กก.")
        boq_store.link_product(line_id, found[0]["product_id"], "suggestion")
        self.assertEqual(self.methods()["ปูนซีเมนต์"], "suggestion")
        line = [l for l in boq_store.list_lines(self.batch_id) if l["line_id"] == line_id][0]
        boq_store.update_line(line_id, line["item_name"], line["unit"], "8", None,
                              line["product_id"], None)
        self.assertEqual(self.methods()["ปูนซีเมนต์"], "suggestion", "same product: kept")
        boq_store.update_line(line_id, line["item_name"], line["unit"], "8", None,
                              found[1]["product_id"], None)
        self.assertEqual(self.methods()["ปูนซีเมนต์"], "manual", "other product: manual")
        boq_store.link_product(line_id, None)
        self.assertIsNone(self.methods()["ปูนซีเมนต์"], "unlinked")
        with self.assertRaises(ValueError):
            boq_store.link_product(line_id, found[0]["product_id"], "guess")

    def test_column_in_the_schema(self):
        column = query("SELECT COLUMN_TYPE, IS_NULLABLE FROM information_schema.COLUMNS"
                       " WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'user_input_line'"
                       " AND COLUMN_NAME = 'link_method'")[0]
        self.assertEqual(column["COLUMN_TYPE"],
                         "enum('auto','code','search','suggestion','manual')")
        self.assertEqual(column["IS_NULLABLE"], "YES")


class SearchMatchTest(unittest.TestCase):
    def setUp(self):
        self.batch_id, self.project = import_boq(self)

    def data(self, **choices):
        return sm.dataset(project=self.project, **choices)

    def test_levels_follow_the_search(self):
        data = self.data()
        lines = {l["item_name"]: l for l in data["lines"]}
        self.assertEqual(lines["งานทรายหยาบ"]["level"], sm.SURE)
        self.assertEqual(lines["งานขุดหลุม"]["level"], sm.NONE)
        for l in data["lines"]:
            sure = boq_pricing.match_product(l["item_name"], l["unit"])
            similar = boq_pricing.similar_products(l["item_name"], l["unit"])
            expected = sm.SURE if sure else sm.NEAR if similar else sm.NONE
            self.assertEqual(l["level"], expected, l["item_name"])
        self.assertEqual(data["matched"], data["levels"][sm.SURE] + data["levels"][sm.NEAR])
        self.assertEqual(data["match_pct"], round(data["matched"] / len(data["lines"]) * 100))

    def test_words_not_found(self):
        data = self.data()
        self.assertIn(("ขุดหลุม", 1), data["missing_words"])
        lines = {l["item_name"]: l for l in data["lines"]}
        self.assertEqual(lines["ท่อ PVC น้ำดี 1/2 นิ้ว"]["missing"], [])
        self.assertNotIn("นิ้ว", lines["ท่อ PVC น้ำดี 1/2 นิ้ว"]["words"], "size words left out")
        self.assertEqual(data["words_found"] + sum(len(l["missing"]) for l in data["lines"]),
                         data["words"])

    def test_kpis_agree_with_the_table(self):
        data = self.data()
        (_, match, _), (_, words, _), (_, rank, _) = sm.kpis(data)
        self.assertEqual(match, f"{data['match_pct']}%")
        self.assertEqual(words, f"{data['word_pct']}%")
        self.assertEqual(rank, "N/A", "no line picked from suggestions yet")
        columns, rows = sm.detail_table(data)
        self.assertEqual(columns, sm.DETAIL_COLUMNS)
        self.assertEqual(len(rows), len(data["lines"]))
        self.assertEqual(sum(r[1] == sm.NONE for r in rows), data["levels"][sm.NONE])

    def test_rank_of_the_product_a_person_chose(self):
        found = boq_pricing.similar_products("ปูนซีเมนต์", "กก.")
        first = boq_store.add_line(self.batch_id, "ปูนซีเมนต์", "กก.", 5)
        boq_store.link_product(first, found[0]["product_id"], "suggestion")
        data = self.data()
        self.assertEqual((data["ranked"], data["rank1"], data["top3"]), (1, 1, 1))
        self.assertEqual(sm.kpis(data)[2][1], "100%")
        boq_store.link_product(first, found[1]["product_id"], "suggestion")
        data = self.data()
        self.assertEqual((data["ranked"], data["rank1"], data["top3"]), (1, 0, 1))

    def test_lines_from_the_search_box_are_left_out(self):
        product = query("SELECT product_id, product_name, unit FROM master_product"
                        " WHERE source = 'RETAIL' ORDER BY product_id LIMIT 1")[0]
        boq_store.add_line(self.batch_id, product["product_name"], product["unit"], 1,
                           product_id=product["product_id"], link_method="search")
        data = self.data()
        self.assertEqual(data["skipped"], 1)
        self.assertEqual(len(data["lines"]), 5, "the five lines of the uploaded file only")

    def test_source_filter(self):
        stores = self.data(source="ร้านค้า")
        lines = {l["item_name"]: l for l in stores["lines"]}
        self.assertNotEqual(lines["เหล็กเสริม RB 6 มม."]["level"], sm.SURE,
                            "no store sells a 6 mm bar")
        tpso = {l["item_name"]: l for l in self.data(source="สนค.")["lines"]}
        self.assertEqual(tpso["เหล็กเสริม RB 6 มม."]["level"], sm.SURE)

    def test_insight_and_pictures(self):
        text = sm.insight(self.data())
        self.assertIn("ขุดหลุม", text)
        try:
            import matplotlib
        except ImportError:
            self.skipTest("matplotlib not installed")
        matplotlib.use("Agg")
        import analytics
        figure = analytics.new_figure()
        self.assertTrue(sm.draw_chart(figure, self.data(), "ชื่อ"))
        figure = analytics.new_figure()
        empty = sm.dataset(project="#0 ไม่มี")
        self.assertEqual(sm.draw_chart(figure, empty), [])


if __name__ == "__main__":
    unittest.main()
