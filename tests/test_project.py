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
from db import TPSO_PRICES, get_connection, query, table_counts


class DatabaseTest(unittest.TestCase):
    def test_connects(self):
        get_connection().close()

    def test_tables_have_team_data(self):
        counts = {t: query(f"SELECT COUNT(*) AS n FROM {t}")[0]["n"]
                  for t in ("master_product", "tpso_price", "material_prices_long")}
        self.assertGreater(counts["tpso_price"], 0, "no TPSO prices: import the team dump")
        self.assertGreater(counts["material_prices_long"], 0)
        used = query("SELECT COUNT(DISTINCT product_id) AS n FROM"
                     " (SELECT product_id FROM tpso_price UNION ALL"
                     "  SELECT product_id FROM material_prices_long) f")[0]["n"]
        self.assertEqual(counts["master_product"], used, "every product has at least one price")

    def test_star_schema_one_product_many_prices(self):
        """master_product is the dimension: one row per store material and per TPSO name."""
        retail = query("SELECT COUNT(*) AS n, COUNT(DISTINCT item_id) AS items"
                       " FROM master_product WHERE source = 'RETAIL'")[0]
        self.assertEqual(retail["n"], retail["items"])
        self.assertEqual(retail["n"], query("SELECT COUNT(DISTINCT item_id) AS n"
                                            " FROM material_prices_long")[0]["n"])
        stores = query("SELECT product_id, COUNT(*) AS n FROM material_prices_long"
                       " GROUP BY product_id ORDER BY product_id LIMIT 1")[0]
        self.assertGreater(stores["n"], 1, "one store material has a price in each store")
        pile = query("SELECT r.product_id, COUNT(*) AS n FROM master_product p JOIN"
                     " material_prices_long r ON r.product_id = p.product_id"
                     " WHERE p.product_name LIKE %s GROUP BY r.product_id", ("เสาเข็มไอ I-22%",))
        self.assertEqual([(r["product_id"], r["n"]) for r in pile], [(20000001, 5)],
                         "one product id for the same material in every store")
        names = query("SELECT COUNT(*) AS n, COUNT(DISTINCT product_name) AS names"
                      " FROM master_product WHERE source = 'TPSO'")[0]
        self.assertEqual(names["n"], names["names"], "one TPSO product per commodityNameTH")

    def test_fact_rows_match_their_product(self):
        wrong_tpso = query(
            "SELECT COUNT(*) AS n FROM tpso_price t JOIN master_product p ON p.product_id = t.product_id"
            " WHERE p.source <> 'TPSO' OR p.product_name <> t.commodityNameTH"
            " OR p.commodity_code <> t.commodityCode OR p.unit <> t.unitName")
        self.assertEqual(wrong_tpso[0]["n"], 0)
        wrong_retail = query(
            "SELECT COUNT(*) AS n FROM material_prices_long r"
            " JOIN master_product p ON p.product_id = r.product_id"
            " WHERE p.source <> 'RETAIL' OR p.item_id <> r.item_id OR p.product_name <> r.item_name"
            " OR p.unit <> r.unit OR p.category <> r.category")
        self.assertEqual(wrong_retail[0]["n"], 0)

    def test_estimated_prices_are_labelled(self):
        """Estimated store prices (not read from a store) must say so in price_basis and note."""
        unlabelled = query(
            "SELECT COUNT(*) AS n FROM material_prices_long WHERE note LIKE %s AND NOT (price_basis <=> 'estimate')", ("%ราคาประเมิน%",))
        self.assertEqual(unlabelled[0]["n"], 0, "estimated prices must have price_basis 'estimate'")
        no_note = query("SELECT COUNT(*) AS n FROM material_prices_long"
                        " WHERE price_basis = 'estimate' AND (note IS NULL OR note = '')")
        self.assertEqual(no_note[0]["n"], 0, "estimated prices need a note saying where they come from")


class DumpFileTest(unittest.TestCase):
    def test_dump_replaces_an_older_database(self):
        """Importing the dump over an older layout must not fail on master_product: the
        tables pointing to it are dropped first (a fresh Workbench export loses this)."""
        from pathlib import Path
        text = (Path(__file__).resolve().parent.parent / "db" / "boq_intelligence_dump.sql"
                ).read_text(encoding="utf-8")
        drop = text.find("DROP TABLE IF EXISTS `user_input_line`, `material_prices_long`, `tpso_price`;")
        self.assertGreater(drop, 0, "add the DROP line after USE (see README)")
        self.assertLess(drop, text.find("DROP TABLE IF EXISTS `master_product`"))


class EnvFileTest(unittest.TestCase):
    def test_env_file_wins_over_os_variables(self):
        """A DB_USER left in the operating system must not hide the one in .env."""
        import importlib
        import os
        import db
        if not db.ENV_FILE.exists():
            self.skipTest("no .env on this computer")
        from dotenv import dotenv_values
        wanted = dotenv_values(db.ENV_FILE).get("DB_USER")
        old = os.environ.get("DB_USER")
        os.environ["DB_USER"] = "someone_else_from_the_os"
        try:
            importlib.reload(db)
            self.assertEqual(os.environ["DB_USER"], wanted)
        finally:
            if old is None:
                os.environ.pop("DB_USER", None)
            else:
                os.environ["DB_USER"] = old
            importlib.reload(db)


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
    @staticmethod
    def file_row(row, record_id=1, **changes):
        """A tpso_price row written in the TPSO file layout (the file also has a record id)."""
        raw = dict(row, id=record_id, priceCur=str(row["priceCur"]),
                   createdAt=row["createdAt"].isoformat())
        raw.update(changes)
        raw.pop("product_id")
        return raw

    def test_real_tpso_row_round_trip(self):
        """A real tpso_price row, written in the TPSO file layout, is read back unchanged."""
        row = query("SELECT * FROM tpso_price ORDER BY product_id LIMIT 1")[0]
        cleaned = import_data.clean_row(self.file_row(row))
        shown = query("SELECT * FROM " + TPSO_PRICES + " WHERE product_id = %s",
                      (row["product_id"],))[0]
        self.assertEqual(cleaned["name"], shown["product_name"])
        self.assertEqual(cleaned["store_name"], shown["store_name"])
        self.assertEqual(cleaned["period"], shown["price_period"])
        self.assertEqual(cleaned["price"], shown["price"])
        self.assertEqual(cleaned["created_at"].date(), shown["retrieved_date"])

    def import_rows(self, rows):
        """Import rows in the TPSO file layout, return what was written, then undo it."""
        import json
        import tempfile
        from pathlib import Path
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump(rows, handle, ensure_ascii=False, default=str)
        handle.close()
        self.addCleanup(Path(handle.name).unlink)
        conn = get_connection()
        try:
            counts = import_data.import_file(conn, handle.name)
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT t.product_id, t.curYear, t.curMonth, p.product_name"
                           " FROM tpso_price t JOIN master_product p ON p.product_id = t.product_id"
                           " WHERE t.commodityNameTH IN (" + ", ".join(["%s"] * len(rows)) + ")",
                           tuple(r["commodityNameTH"] for r in rows))
            written = cursor.fetchall()
            cursor.close()
        finally:
            conn.rollback()
            conn.close()
        return counts, written

    def test_new_month_is_a_price_of_the_same_product(self):
        """A product is found by commodityNameTH: a new month adds a price, not a product."""
        row = query("SELECT * FROM tpso_price ORDER BY product_id LIMIT 1")[0]
        free = query("SELECT MAX(product_id) + 1 AS n FROM master_product")[0]["n"]
        month = 1 if row["curMonth"] != 1 else 2
        same = self.file_row(row, free + 10, curMonth=month, curYear=row["curYear"] + 1)
        new = self.file_row(row, free + 11, commodityNameTH=row["commodityNameTH"] + " (ทดสอบ)")
        again = self.file_row(row, free + 12)  # the month already in the database
        products = query("SELECT COUNT(*) AS n FROM master_product")[0]["n"]
        (inserted, skipped, rejected), written = self.import_rows([same, new, again])
        self.assertEqual((inserted, skipped, rejected), (2, 1, 0))
        by_name = {}
        for w in written:
            by_name.setdefault(w["product_name"], []).append(w)
        self.assertEqual({w["product_id"] for w in by_name[row["commodityNameTH"]]},
                         {row["product_id"]}, "same name: the same product, one more month")
        self.assertEqual(len(by_name[row["commodityNameTH"]]), 2)
        self.assertEqual([w["product_id"] for w in by_name[new["commodityNameTH"]]],
                         [new["id"]], "a new name is a new product")
        self.assertEqual(query("SELECT COUNT(*) AS n FROM master_product")[0]["n"], products,
                         "the test import was rolled back")

    def test_rows_without_price_are_rejected(self):
        row = query("SELECT * FROM tpso_price ORDER BY product_id LIMIT 1")[0]
        self.assertIsNone(import_data.clean_row(self.file_row(row, priceCur=None)))


if __name__ == "__main__":
    unittest.main()
