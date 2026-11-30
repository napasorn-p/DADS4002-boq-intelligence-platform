"""Insight 2 (analytics/store_coverage.py): KPI cards, store chart and material matrix
come from one dataset and must agree. Real data from the team database, plus small
hand-made cells for cases the data does not contain (no record, 0%, ties)."""

import csv
import io
import unittest

from analytics import store_coverage as sc
from analytics.common import ALL, MATERIALS
from db import get_connection, query

P, N = sc.PRICED, sc.NOT_FOUND


def cell(item, store, status, name=None):
    return {"item_id": item, "item_name": name or f"วัสดุ {item}", "unit": "ชิ้น",
            "category": "หมวด", "store_name": store, "status": status,
            "price": 10 if status == P else None, "availability": "x"}


class CoverageDataTest(unittest.TestCase):
    def check_consistent(self, data):
        """KPI cards, store summary and matrix give the same numbers."""
        total = len(data["materials"])
        self.assertEqual(data["kpi"]["materials"], total)
        for s in data["summary"]:
            self.assertEqual(s[P] + s[N], total, s["store"])
            in_matrix = sum(m["cells"][s["store"]]["status"] == P for m in data["materials"])
            self.assertEqual(s[P], in_matrix, s["store"])
            self.assertEqual(s["coverage"], round(s[P] / total * 100) if total else None)
        complete = [s["store"] for s in data["summary"] if total and s[P] == total]
        self.assertEqual(data["kpi"]["complete_stores"], len(complete))
        self.assertEqual(data["kpi"]["unpriced"],
                         sum(m["priced"] == 0 for m in data["materials"]))
        coverages = [s["coverage"] or 0 for s in data["summary"]]
        self.assertEqual(coverages, sorted(coverages, reverse=True))

    def test_all_filters_match_the_database(self):
        data = sc.dataset()
        self.check_consistent(data)
        items = query("SELECT COUNT(DISTINCT item_id) AS n FROM material_prices_long")[0]["n"]
        self.assertEqual(data["kpi"]["materials"], items)
        priced = query("SELECT store_name, SUM(price IS NOT NULL) AS n, SUM(price IS NULL) AS q"
                       " FROM material_prices_long GROUP BY store_name")
        by_store = {s["store"]: s for s in data["summary"]}
        for row in priced:
            self.assertEqual(by_store[row["store_name"]][P], row["n"])
            self.assertEqual(by_store[row["store_name"]][N], row["q"], "quote_only counts as no price")

    def test_every_filter_keeps_numbers_consistent(self):
        for spec in sc.filters():
            for option in spec["options"]:
                with self.subTest(**{spec["key"]: option}):
                    self.check_consistent(sc.dataset(**{spec["key"]: option}))

    def test_category_filter(self):
        category = sc.filters()[0]["options"][1]
        data = sc.dataset(category=category)
        self.assertTrue(data["materials"])
        self.assertEqual({m["category"] for m in data["materials"]}, {category})

    def test_small_material_group(self):
        data = sc.dataset(material="สี")
        self.assertEqual([m["item_id"] for m in data["materials"]], list(MATERIALS["สี"]))
        self.check_consistent(data)

    def test_one_store(self):
        store = sc.stores()[-1]
        data = sc.dataset(store=store)
        self.assertEqual(data["stores"], [store])
        self.assertEqual(data["kpi"]["stores"], 1)
        self.check_consistent(data)
        self.assertIn(store, sc.insight(data))

    def test_search_thai_english_and_part_of_a_name(self):
        for text, expected in (("ท่อ", "ท่อ"), ("pvc", "PVC"), ("PVC", "PVC"), ("ซีเมนต์", "ซีเมนต์")):
            with self.subTest(text=text):
                data = sc.dataset(search=text)
                self.assertTrue(data["materials"])
                for m in data["materials"]:
                    self.assertIn(expected.lower(), m["item_name"].lower())

    def test_search_without_result(self):
        data = sc.dataset(search="ไม่มีวัสดุชื่อนี้แน่นอน")
        self.assertEqual(data["kpi"]["materials"], 0)
        self.assertTrue(all(s["coverage"] is None for s in data["summary"]), "N/A, not 100%")
        self.assertEqual(sc.insight(data), "ไม่พบวัสดุตามตัวกรองที่เลือก")
        self.assertEqual(sc.matrix_rows(data), [])

    def test_category_and_material_narrow_each_other(self):
        self.assertEqual(sc.category_options("ท่อ"),
                         [ALL, "งานระบบน้ำและสุขาภิบาล", "งานระบบไฟฟ้าและแสงสว่าง"])
        self.assertNotIn("ปูน", sc.material_options("งานระบบน้ำและสุขาภิบาล"))
        self.assertIn("ท่อ", sc.material_options("งานระบบน้ำและสุขาภิบาล"))

    def test_only_two_statuses(self):
        self.assertEqual(sc.ORDER, (P, N))
        mixed = [s for s in sc.dataset()["summary"] if s[P] and s[N]]
        self.assertTrue(mixed, "the data has a store with both statuses")
        self.assertNotIn("ใบเสนอราคา", sc.insight(sc.dataset()))

    def test_duplicate_records_keep_one_priced_latest(self):
        """The rule in PICKED, run on a temporary copy with duplicates."""
        conn = get_connection()
        try:
            cur = conn.cursor(dictionary=True)
            cur.execute("CREATE TEMPORARY TABLE dup (id INT, item_id INT, store_name VARCHAR(50),"
                        " price DECIMAL(12,2), availability VARCHAR(20), price_basis VARCHAR(40),"
                        " note VARCHAR(500), retrieved_date DATE)")
            cur.executemany("INSERT INTO dup VALUES (%s, 1, 'ร้าน', %s, %s, NULL, NULL, %s)", [
                (1, None, "not_found", "2026-11-29"),
                (2, 100, "available", "2026-10-01"),
                (3, 120, "available", "2026-11-01")])
            cur.execute(f"SELECT price FROM ({sc.PICKED.format(table='dup')}) p"
                        " WHERE p.pick = 1")
            rows = cur.fetchall()
        finally:
            conn.close()
        self.assertEqual(len(rows), 1, "one record per material x store")
        self.assertEqual(rows[0]["price"], 120)


class CoverageBuildTest(unittest.TestCase):
    """Cases the real data does not have."""

    def test_missing_record_zero_store_and_ties(self):
        cells = [cell(1, "A", P), cell(1, "B", P), cell(1, "C", N),
                 cell(2, "A", P), cell(2, "B", P),  # no record for C
                 cell(3, "A", N), cell(3, "B", N), cell(3, "C", N)]
        data = sc.build(cells, ["A", "B", "C"])
        by_store = {s["store"]: s for s in data["summary"]}
        self.assertEqual(data["materials"][1]["cells"]["C"]["status"], N)
        self.assertEqual((by_store["C"][P], by_store["C"][N]), (0, 3))
        self.assertEqual(by_store["C"]["coverage"], 0)
        self.assertEqual([s["store"] for s in data["summary"]], ["A", "B", "C"],
                         "equal coverage keeps the stores' order")
        self.assertEqual(data["kpi"], {"materials": 3, "complete_stores": 0, "stores": 3,
                                       "unpriced": 1})
        text = sc.insight(data)
        self.assertIn("A และB", text)
        self.assertIn("ยังไม่มีร้านที่มีข้อมูลราคาครบ", text)

    def test_full_store(self):
        data = sc.build([cell(1, "A", P), cell(2, "A", P), cell(1, "B", N)], ["A", "B"])
        self.assertEqual(data["summary"][0]["coverage"], 100)
        self.assertEqual(data["complete"], ["A"])

    def test_no_division_by_zero(self):
        data = sc.build([], ["A"])
        self.assertIsNone(data["summary"][0]["coverage"])
        self.assertEqual(sc.build([], [])["kpi"]["stores"], 0)


class CoverageMatrixTest(unittest.TestCase):
    def setUp(self):
        self.data = sc.dataset()

    def test_show_options(self):
        n = len(self.data["stores"])
        for show, keep in sc.SHOW.items():
            with self.subTest(show=show):
                rows = sc.matrix_rows(self.data, show)
                self.assertEqual(len(rows), sum(keep(m, n) for m in self.data["materials"]))
        everyone = sc.matrix_rows(self.data, "มีราคาครบทุกร้าน")
        self.assertTrue(all(m["priced"] == n for m in everyone))

    def test_sort_options(self):
        rows = sc.matrix_rows(self.data, sort="พบราคาน้อย → มาก")
        self.assertEqual([m["priced"] for m in rows], sorted(m["priced"] for m in rows))
        rows = sc.matrix_rows(self.data, sort="ชื่อวัสดุ ก–ฮ / A–Z")
        self.assertEqual([m["item_name"] for m in rows], sorted(m["item_name"] for m in rows))

    def test_csv_tables(self):
        columns, rows = sc.matrix_table(self.data, sc.matrix_rows(self.data))
        self.assertEqual(columns[4:-2], self.data["stores"])
        self.assertEqual(len(rows), len(self.data["materials"]) + 1, "+ summary row")
        names = [r[1] for r in rows[:-1]]
        self.assertEqual(len(names), len(set(names)))
        buffer = io.StringIO()
        csv.writer(buffer).writerows([columns] + rows)
        self.assertIn("ไม่มีราคา", buffer.getvalue())
        columns, rows = sc.summary_table(self.data)
        self.assertEqual(len(rows), len(self.data["stores"]))

    def test_pictures(self):
        try:
            import matplotlib
        except ImportError:
            self.skipTest("matplotlib not installed")
        matplotlib.use("Agg")
        import analytics
        figure = analytics.new_figure()
        segments = sc.draw_store_chart(figure, self.data, "ชื่อกราฟ")
        self.assertEqual(len(segments), sum(bool(s[st]) for s in self.data["summary"]
                                            for st in sc.ORDER))
        figure = analytics.new_figure()
        sc.draw_matrix(figure, self.data, sc.matrix_rows(self.data), "ตาราง")
        self.assertTrue(figure.axes)


if __name__ == "__main__":
    unittest.main()
