"""Insight 2 (analytics/store_coverage.py): how much of the customer's BOQ each of the six
price sources (5 stores + สนค.) can price. KPI cards, the source chart and the line
matrix come from one dataset and must agree with the BOQ pricing (boq_pricing).
A real BOQ is imported for the test (real price data) and removed afterwards; small
hand-made cells cover cases the data does not contain (0%, ties, empty)."""

import csv
import io
import tempfile
import unittest
from pathlib import Path

import boq_pricing
import boq_store
from analytics import store_coverage as sc
from analytics.common import ALL

P, N = sc.PRICED, sc.NOT_FOUND
TEST_USER = "unittest"
BOQ = ("item_name,unit,quantity,unit_price,commodity_code,note\n"
       "งานทรายหยาบ,ลบ.ม.,3,,,\n"                      # stores only
       "เหล็กเสริม RB 6 มม.,เส้น,20,,,\n"               # TPSO only
       "งานขุดหลุม,ลบ.ม.,5,,,\n"                       # labour: not linked, found nowhere
       "เหล็กเสริม DB 12 มม.,เส้น,10,250,,ราคาที่ผู้รับเหมาเสนอ\n"  # typed price, not linked
       "ท่อ PVC น้ำดี 1/2 นิ้ว,เส้น,12,,,\n")           # every store and TPSO


def cell(item, store, status, name=None):
    return {"item_id": item, "item_name": name or f"รายการ {item}", "unit": "ชิ้น",
            "category": "หมวด", "store_name": store, "status": status,
            "price": 10 if status == P else None}


def import_boq(test, text=BOQ, name="ทดสอบ coverage"):
    handle = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False,
                                         encoding="utf-8-sig", newline="")
    handle.write(text)
    handle.close()
    test.addCleanup(Path(handle.name).unlink)
    batch_id, _, errors = boq_store.import_file(handle.name, TEST_USER, name)
    test.addCleanup(boq_store.delete_batch, batch_id)
    test.assertEqual(errors, [])
    return batch_id, f"#{batch_id} {name}"


class CoverageDataTest(unittest.TestCase):
    def setUp(self):
        self.batch_id, self.project = import_boq(self)
        self.data = sc.dataset(project=self.project)

    def test_six_sources_treated_alike(self):
        self.assertEqual(sc.sources(), boq_pricing.stores() + [sc.TPSO])
        self.assertEqual(self.data["stores"], sc.sources())
        self.assertEqual(self.data["kpi"]["stores"], 6)

    def test_counts_match_the_boq_pricing(self):
        """found at a source = that source has a price in the line's unit."""
        lines = boq_pricing.priced_lines(self.batch_id)
        by_source = {s["store"]: s for s in self.data["summary"]}
        for store in boq_pricing.stores():
            found = sum(any(e["store"] == store and e["price"] is not None for e in l["stores"])
                        for l in lines)
            self.assertEqual(by_source[store][P], found, store)
            self.assertEqual(by_source[store]["coverage"], round(found / len(lines) * 100))
        tpso = sum(bool(l["tpso"] and l["tpso"]["line_price"] is not None) for l in lines)
        self.assertEqual(by_source[sc.TPSO][P], tpso)
        self.assertEqual(self.data["kpi"]["materials"], len(lines))

    def test_each_line(self):
        rows = {m["item_name"]: m for m in self.data["materials"]}
        self.assertEqual(rows["งานขุดหลุม"]["priced"], 0, "not linked: found nowhere")
        self.assertEqual(rows["เหล็กเสริม DB 12 มม."]["priced"], 0, "typed price is not a source")
        rb6 = rows["เหล็กเสริม RB 6 มม."]["cells"]
        self.assertEqual(rb6[sc.TPSO]["status"], P, "TPSO counts as a source")
        self.assertTrue(all(rb6[s]["status"] == N for s in boq_pricing.stores()))
        self.assertEqual(rows["ท่อ PVC น้ำดี 1/2 นิ้ว"]["priced"], 6)
        self.assertEqual(self.data["kpi"]["unpriced"], 2)

    def test_consistent(self):
        total = len(self.data["materials"])
        for s in self.data["summary"]:
            self.assertEqual(s[P] + s[N], total, s["store"])
            in_matrix = sum(m["cells"][s["store"]]["status"] == P for m in self.data["materials"])
            self.assertEqual(s[P], in_matrix, s["store"])
        coverages = [s["coverage"] or 0 for s in self.data["summary"]]
        self.assertEqual(coverages, sorted(coverages, reverse=True))
        text = sc.insight(self.data)
        self.assertIn("2 รายการไม่พบราคาจากแหล่งใดเลย", text)

    def test_project_filter_and_all_projects(self):
        other_id, other = import_boq(self, "item_name,unit,quantity\nงานทรายหยาบ,ลบ.ม.,1\n", "อีกโครงการ")
        self.assertIn(self.project, sc.project_options())
        self.assertIn(other, sc.project_options())
        self.assertEqual(sc.dataset(project=other)["kpi"]["materials"], 1)
        everything = sc.dataset()
        self.assertGreaterEqual(everything["kpi"]["materials"], 6)
        names = {sc.line_name(everything, m) for m in everything["materials"]}
        self.assertIn("อีกโครงการ · งานทรายหยาบ", names, "project shown with ทั้งหมด")

    def test_source_and_search_filters(self):
        one = sc.dataset(project=self.project, store=sc.TPSO)
        self.assertEqual(one["stores"], [sc.TPSO])
        self.assertIn(sc.TPSO, sc.insight(one))
        found = sc.dataset(project=self.project, search="pvc")
        self.assertEqual([m["item_name"] for m in found["materials"]], ["ท่อ PVC น้ำดี 1/2 นิ้ว"])
        none = sc.dataset(project=self.project, search="ไม่มีรายการชื่อนี้แน่นอน")
        self.assertEqual(none["kpi"]["materials"], 0)
        self.assertTrue(all(s["coverage"] is None for s in none["summary"]), "N/A, not 100%")
        self.assertEqual(sc.insight(none), "ไม่พบรายการตามตัวกรองที่เลือก")


class CoverageBuildTest(unittest.TestCase):
    """Cases the real data does not have."""

    def test_missing_cell_zero_source_and_ties(self):
        cells = [cell(1, "A", P), cell(1, "B", P), cell(1, "C", N),
                 cell(2, "A", P), cell(2, "B", P),  # no cell for C
                 cell(3, "A", N), cell(3, "B", N), cell(3, "C", N)]
        data = sc.build(cells, ["A", "B", "C"])
        by_store = {s["store"]: s for s in data["summary"]}
        self.assertEqual(data["materials"][1]["cells"]["C"]["status"], N)
        self.assertEqual((by_store["C"][P], by_store["C"][N]), (0, 3))
        self.assertEqual(by_store["C"]["coverage"], 0)
        self.assertEqual([s["store"] for s in data["summary"]], ["A", "B", "C"],
                         "equal coverage keeps the sources' order")
        self.assertEqual(data["kpi"], {"materials": 3, "complete_stores": 0, "stores": 3,
                                       "unpriced": 1})
        self.assertIn("A และB พบราคามากที่สุด 2/3", sc.insight(data))

    def test_full_source(self):
        data = sc.build([cell(1, "A", P), cell(2, "A", P), cell(1, "B", N)], ["A", "B"])
        self.assertEqual(data["summary"][0]["coverage"], 100)
        self.assertEqual(data["complete"], ["A"])
        self.assertIn("มีราคาครบทั้ง 2 รายการ", sc.insight(data))

    def test_no_boq_yet(self):
        data = sc.build([], ["A"])
        data["has_boq"] = False
        self.assertIsNone(data["summary"][0]["coverage"])
        self.assertEqual(sc.insight(data), sc.EMPTY)
        self.assertEqual(sc.build([], [])["kpi"]["stores"], 0)


class CoverageMatrixTest(unittest.TestCase):
    def setUp(self):
        _, project = import_boq(self)
        self.data = sc.dataset(project=project)

    def test_show_options(self):
        n = len(self.data["stores"])
        for show, keep in sc.SHOW.items():
            with self.subTest(show=show):
                rows = sc.matrix_rows(self.data, show)
                self.assertEqual(len(rows), sum(keep(m, n) for m in self.data["materials"]))
        everyone = sc.matrix_rows(self.data, "พบราคาครบทุกแหล่ง")
        self.assertTrue(everyone and all(m["priced"] == n for m in everyone))

    def test_sort_options(self):
        rows = sc.matrix_rows(self.data, sort="พบราคาน้อย → มาก")
        self.assertEqual([m["priced"] for m in rows], sorted(m["priced"] for m in rows))
        rows = sc.matrix_rows(self.data, sort="ชื่อรายการ ก–ฮ / A–Z")
        self.assertEqual([m["item_name"] for m in rows], sorted(m["item_name"] for m in rows))
        rows = sc.matrix_rows(self.data)
        self.assertEqual([m["item_name"] for m in rows][0], "งานทรายหยาบ", "BOQ order")

    def test_csv_tables(self):
        columns, rows = sc.matrix_table(self.data, sc.matrix_rows(self.data))
        self.assertEqual(columns[5:-2], self.data["stores"])
        self.assertEqual(len(rows), len(self.data["materials"]) + 1, "+ summary row")
        buffer = io.StringIO()
        csv.writer(buffer).writerows([columns] + rows)
        self.assertIn("ไม่มีราคา", buffer.getvalue())
        columns, rows = sc.summary_table(self.data)
        self.assertEqual(len(rows), 6)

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
        empty = sc.build([], ["A"])
        figure = analytics.new_figure()
        self.assertEqual(sc.draw_store_chart(figure, empty), [])


if __name__ == "__main__":
    unittest.main()
