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
                     "search", "show_more_hits", "store_title", "use_similar", "clear_search"):
            self.assertTrue(callable(getattr(app_gui.App, name)), name)
        self.assertTrue(callable(app_gui.open_window), "main.py opens the window with this")

    def test_coverage_screen_loads(self):
        import analytics
        import coverage_view
        self.assertTrue(callable(coverage_view.CoverageView))
        views = [r for r in analytics.REPORTS if r.get("view") == "coverage"]
        self.assertEqual(len(views), 1, "insight 2 uses its own screen")
        for name in ("refresh", "show_tab", "reset_filters", "export_csv", "export_png"):
            self.assertTrue(callable(getattr(coverage_view.CoverageView, name)), name)

    def test_section_screens_load(self):
        import analytics
        import insight_sections
        sections = [r["section"] for r in analytics.REPORTS if r.get("view") == "section"]
        self.assertEqual(sections, ["benchmark", "search"])
        for view in (insight_sections.BenchmarkView, insight_sections.SearchView):
            for name in ("refresh", "show_tab", "reset_filters", "export_csv", "export_png",
                         "draw_overview", "draw_details"):
                self.assertTrue(callable(getattr(view, name)), (view.__name__, name))

    def test_redraw_keeps_the_scroll_position(self):
        """Redrawing (clear, then draw) briefly shortens the page; the view must come back
        to where the user was, not jump to the top. Tk is replaced by a small stand-in
        that clamps the view like a real canvas does."""
        import app_gui

        class Canvas:
            def __init__(self):
                self.top, self.height, self.visible = 0.0, 0, 500

            def _clamp(self):
                self.top = max(0.0, min(self.top, max(self.height - self.visible, 0)))

            def configure(self, scrollregion):
                self.height = scrollregion[3]
                self._clamp()

            def yview_moveto(self, fraction):
                self.top = fraction * self.height
                self._clamp()

            def yview_scroll(self, steps, _what):
                self.top += steps * 20
                self._clamp()

            def canvasy(self, y):
                return self.top + y

            def winfo_height(self):
                return self.visible

            def winfo_width(self):
                return 1000

        class Body:
            height = 3000

            def winfo_reqheight(self):
                return self.height

        page = app_gui.ScrollPage.__new__(app_gui.ScrollPage)
        page.canvas, page.body, page.offset = Canvas(), Body(), 0
        page._update_region()
        for _ in range(40):  # the user scrolls down 800 px with the wheel
            page.scroll(type("Event", (), {"delta": -120})())
        self.assertEqual(page.canvas.top, 800)
        page.body.height = 300   # clear(): the content is short for a moment
        page._update_region()
        self.assertEqual(page.canvas.top, 0)
        page.body.height = 3100  # drawn again
        page._update_region()
        self.assertEqual(page.canvas.top, 800, "back where the user was")
        page.body.height = 900   # genuinely shorter: as far down as it goes
        page._update_region()
        self.assertEqual(page.canvas.top, 400)
        page.canvas.yview = lambda *a: page.canvas.yview_moveto(float(a[1]))
        page._scrollbar("moveto", 0.1)  # dragging the scrollbar is remembered too
        self.assertEqual(page.offset, 90)
        page.to_top()            # a new tab starts at the top
        page.body.height = 3000
        page._update_region()
        self.assertEqual(page.canvas.top, 0)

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


    def test_long_lines_keep_thai_marks_with_their_letter(self):
        """Tk on Windows draws a line in pieces of about 200 bytes; a piece must never
        start with a vowel or tone mark (it would show apart: "เส ้น")."""
        import app_gui

        def pieces(line):  # the first character of each piece, as Tk cuts them
            firsts, start, used = [], 0, 0
            for i, char in enumerate(line):
                if used - start > app_gui.TK_CHUNK_BYTES:
                    firsts.append(char)
                    start = used
                used += len(char.encode("utf-8"))
            return firsts

        line = ("หน่วย: ราคากลางแปลงเป็นหน่วยที่ร้านขาย 3 วัสดุ (เช่น ถุง 50 กก. = 0.05 ตัน, "
                "เหล็กเส้นตามน้ำหนัก มอก., คิว = ลบ.ม.) ดูวิธีแปลงในตารางหรือเมื่อชี้ที่จุด * =")
        self.assertIn("้", pieces(line), "the line from the screen: cut before a tone mark")
        for text in (line, line * 3, "ผู้" * 200, "อยู่ใน" * 150):
            fixed = app_gui.keep_marks_together(text)
            self.assertEqual(fixed.replace(app_gui.ZWSP, ""), text)
            for first in pieces(fixed):
                self.assertNotIn(first, app_gui.JOINS_PREVIOUS)
        self.assertEqual(app_gui.keep_marks_together("สั้น"), "สั้น", "short lines unchanged")

    def test_chart_keeps_its_height_after_a_filter_change(self):
        """A new chart first gets the old (shorter) chart's room on a scaled screen;
        embed_figure asks for its own height again and refits the figure."""
        import sys
        import types
        import app_gui
        from matplotlib.figure import Figure

        class Widget:
            def __init__(self):
                self.binds, self.height, self.width = {}, 374, 1000  # the old chart's room
            def bind(self, event, handler, add=None):
                self.binds.setdefault(event, []).append(handler)
            def after_idle(self, job):
                job()
            def winfo_exists(self):
                return True
            def winfo_height(self):
                return self.height
            def winfo_width(self):
                return self.width
            def configure(self, height):
                self.height = height  # pack gives it the room asked for
                for handler in self.binds.get("<Configure>", []):
                    handler(None)
            def pack(self, **_):
                pass

        class Canvas:
            def __init__(self, figure, master):
                self.figure, self.widget = figure, Widget()
            def get_tk_widget(self):
                return self.widget
            def draw(self):
                pass
            def resize(self, event):  # what matplotlib does on <Configure>
                self.figure.set_size_inches(event.width / self.figure.dpi,
                                            event.height / self.figure.dpi, forward=False)

        backend = types.ModuleType("matplotlib.backends.backend_tkagg")
        backend.FigureCanvasTkAgg = Canvas
        saved = sys.modules.get(backend.__name__)
        sys.modules[backend.__name__] = backend
        try:
            figure = Figure(figsize=(10, 12.7), dpi=100)
            canvas = app_gui.embed_figure(figure, None, fill="x")
            figure.dpi = 125  # Windows at 125%: matplotlib then fits the figure to 374 px
            canvas.resize(types.SimpleNamespace(width=1000, height=374))
            for handler in canvas.widget.binds["<Map>"]:
                handler(None)
        finally:
            if saved is None:
                del sys.modules[backend.__name__]
            else:
                sys.modules[backend.__name__] = saved
        self.assertEqual(canvas.widget.height, round(12.7 * 125))
        self.assertAlmostEqual(figure.get_size_inches()[1], 12.7, places=2)

if __name__ == "__main__":
    unittest.main()
