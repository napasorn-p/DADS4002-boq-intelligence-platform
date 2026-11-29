"""The GUI module loads and has its main pieces. Skipped where Python has no Tkinter."""

import importlib.util
import unittest


@unittest.skipIf(importlib.util.find_spec("tkinter") is None, "Tkinter not installed")
class AppGuiImportTest(unittest.TestCase):
    def test_module_loads(self):
        import app_gui
        for name in ("show_tab", "new_batch", "import_csv", "add_product", "save_quantity",
                     "delete_line", "undo_delete", "delete_batch", "toggle_confirm",
                     "render_insight", "render_reports", "export_report", "export_chart",
                     "refresh_status",
                     "search", "show_more_hits", "store_title", "use_similar", "clear_search"):
            self.assertTrue(callable(getattr(app_gui.App, name)), name)
        self.assertTrue(callable(app_gui.open_window), "main.py opens the window with this")

    def test_coverage_screen_loads(self):
        import analytics
        import coverage_view
        self.assertTrue(callable(coverage_view.CoverageView))
        views = [r for r in analytics.REPORTS if r.get("view") == "coverage"]
        self.assertEqual(len(views), 1, "insight 3 uses its own screen")
        for name in ("refresh", "show_tab", "reset_filters", "export_csv", "export_png"):
            self.assertTrue(callable(getattr(coverage_view.CoverageView, name)), name)

    def test_section_screens_load(self):
        import analytics
        import insight_sections
        sections = [r["section"] for r in analytics.REPORTS if r.get("view") == "section"]
        self.assertEqual(sections, ["benchmark", "unit_price", "brand"])
        for view in (insight_sections.BenchmarkView, insight_sections.UnitPriceView,
                     insight_sections.BrandView):
            for name in ("refresh", "show_tab", "reset_filters", "export_csv", "export_png",
                         "draw_overview", "draw_details"):
                self.assertTrue(callable(getattr(view, name)), (view.__name__, name))

    def test_formatting(self):
        import datetime
        from decimal import Decimal
        import app_gui
        self.assertEqual(app_gui.baht(Decimal("1234.5")), "฿1,234.50")
        self.assertEqual(app_gui.baht(None), "—")
        self.assertEqual(app_gui.number(Decimal("25.00")), "25")
        self.assertEqual(app_gui.thai_period("2569-10"), "ต.ค. 2569")
        self.assertEqual(app_gui.thai_date(datetime.date(2026, 11, 28)), "28 พ.ย. 2569")

    def test_wrap_text_keeps_thai_letters_whole(self):
        import app_gui

        class Font:  # 10 pixels a character, marks included (the worst case)
            @staticmethod
            def measure(text):
                return 10 * len(text)

        text = "ร้านที่ถูกกว่าราคากลางมากที่สุดโดยเฉลี่ยคือ เฮียเชษฐ"
        for width in range(30, 400, 7):
            lines = app_gui.wrap_text(text, Font, width).split("\n")
            self.assertEqual("".join(lines).replace(" ", ""), text.replace(" ", ""))
            for line in lines:
                self.assertTrue(line, width)
                self.assertNotIn(line[0], app_gui.JOINS_PREVIOUS, (width, line))


if __name__ == "__main__":
    unittest.main()
