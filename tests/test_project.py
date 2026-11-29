"""Checks that the project runs end to end. Run:  python -m unittest -v

Needs the team database (Codespaces sets it up; elsewhere import
db/boq_intelligence_dump.sql and fill in .env). Add tests for your own feature
in a new file tests/test_<feature>.py.
"""

import sys
import unittest
from unittest import mock

import analytics
import import_data
import main
from db import get_connection, query, table_counts


class DatabaseTest(unittest.TestCase):
    def test_connects(self):
        get_connection().close()

    def test_tables_have_team_data(self):
        counts = {t: query(f"SELECT COUNT(*) AS n FROM {t}")[0]["n"]
                  for t in ("master_product", "tpso_price", "material_prices_long")}
        self.assertGreater(counts["tpso_price"], 0, "no TPSO prices: import the team dump")
        self.assertGreater(counts["material_prices_long"], 0)
        self.assertEqual(counts["master_product"],
                         counts["tpso_price"] + counts["material_prices_long"],
                         "every master_product row needs exactly one detail row")

    def test_detail_rows_match_master(self):
        mismatched = query(
            "SELECT COUNT(*) AS n FROM master_product m JOIN tpso_price t ON t.id = m.id"
            " WHERE m.source <> 'TPSO' OR m.price <> t.priceCur OR m.commodity_code <> t.commodityCode")
        self.assertEqual(mismatched[0]["n"], 0)

    def test_estimated_prices_are_labelled(self):
        """Estimated store prices (not read from a store) must say so in price_basis and note."""
        unlabelled = query(
            "SELECT COUNT(*) AS n FROM master_product WHERE source = 'RETAIL'"
            " AND note LIKE %s AND NOT (price_basis <=> 'estimate')", ("%ราคาประเมิน%",))
        self.assertEqual(unlabelled[0]["n"], 0, "estimated prices must have price_basis 'estimate'")
        no_note = query("SELECT COUNT(*) AS n FROM master_product"
                        " WHERE price_basis = 'estimate' AND (note IS NULL OR note = '')")
        self.assertEqual(no_note[0]["n"], 0, "estimated prices need a note saying where they come from")


class MainTest(unittest.TestCase):
    """main.py is the only entry point: it checks the database, then opens the window."""

    def test_database_check_passes(self):
        self.assertIsNone(main.check_database())

    def test_main_opens_window_with_all_reports(self):
        fake_gui = mock.MagicMock()
        with mock.patch.dict(sys.modules, {"app_gui": fake_gui}):
            self.assertEqual(main.main(), 0)
        fake_gui.open_window.assert_called_once_with(analytics.REPORTS)

    def test_main_stops_when_database_is_unreachable(self):
        fake_gui = mock.MagicMock()
        with mock.patch.object(main, "get_connection", side_effect=OSError("no server")), \
                mock.patch.object(main, "show_error") as shown, \
                mock.patch.dict(sys.modules, {"app_gui": fake_gui}):
            self.assertEqual(main.main(), 1)
        self.assertIn("no server", shown.call_args.args[1])
        fake_gui.open_window.assert_not_called()

    def test_table_counts_cover_every_table(self):
        counts = table_counts()
        self.assertEqual(set(counts), {"master_product", "tpso_price", "material_prices_long",
                                       "user_input_batch", "user_input_line"})


class ReportsTest(unittest.TestCase):
    """Every registered insight report runs its SQL and returns a table + insight."""

    def test_reports_registered_correctly(self):
        titles = [report.get("title") for report in analytics.REPORTS]
        self.assertEqual(len(titles), len(set(titles)), "two reports use the same title")
        for report in analytics.REPORTS:
            self.assertIsInstance(report.get("title"), str)
            self.assertTrue(callable(report.get("run")), f"report {report.get('title')} has no run function")

    def test_every_report_runs(self):
        for report in analytics.REPORTS:
            with self.subTest(report=report["title"]):
                result = analytics.run_report(report)
                self.assertTrue(result["insight"], "write the insight found in the data")
                self.assertTrue(result["note"], "write a short note on reading the chart")

    def test_run_report_rejects_a_broken_report(self):
        broken = {"title": "t", "run": lambda: {"columns": ["a", "b"], "rows": [(1,)]}}
        with self.assertRaises(ValueError):
            analytics.run_report(broken)
        good = {"title": "t", "run": lambda: {"columns": ["a"], "rows": [[1]],
                                              "insight": "i", "action": "a"}}
        self.assertEqual(analytics.run_report(good)["rows"], [(1,)])
        self.assertEqual(analytics.run_report(good)["note"], "a", "old 'action' key still shown")


class ImportDataTest(unittest.TestCase):
    def test_real_tpso_row_round_trip(self):
        """A real tpso_price row, written in the TPSO file layout, is read back unchanged."""
        row = query("SELECT * FROM tpso_price ORDER BY id LIMIT 1")[0]
        raw = dict(row, priceCur=str(row["priceCur"]), createdAt=row["createdAt"].isoformat())
        cleaned = import_data.clean_row(raw)
        master = query("SELECT * FROM master_product WHERE id = %s", (row["id"],))[0]
        self.assertEqual(cleaned["id"], master["id"])
        self.assertEqual(cleaned["store_name"], master["store_name"])
        self.assertEqual(cleaned["period"], master["price_period"])
        self.assertEqual(cleaned["price"], master["price"])
        self.assertEqual(cleaned["created_at"].date(), master["retrieved_date"])

    def test_rows_without_price_are_rejected(self):
        row = query("SELECT * FROM tpso_price ORDER BY id LIMIT 1")[0]
        raw = dict(row, priceCur=None, createdAt=row["createdAt"].isoformat())
        self.assertIsNone(import_data.clean_row(raw))


if __name__ == "__main__":
    unittest.main()
