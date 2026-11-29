"""Screens of insights 1, 2 and 4 in the Insight tab (Section 3 is coverage_view.py).

Drawn by app_gui for reports registered with "view": "section". Same layout as
Section 3: title + export buttons, filters, 3 KPI cards, two tabs (overview / details),
the chart or a table, a short insight, then legend, data source and limitations.
All numbers come from the report's own module in analytics/ (dataset(), kpis(),
insight(), footer(), draw_chart() and its tables), so every part uses the same data.
"""

import csv
import tkinter as tk
from decimal import Decimal
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

import analytics
from analytics import spec_spread, store_vs_tpso, unit_converted
from analytics.common import ALL, store_color
from analytics.section_charts import draw_table, format_value
from app_gui import C, FONT, Btn, card, clear, label, para, wrap_text
from coverage_view import Tooltip
from logger import get_logger

log = get_logger("insight_sections")

TABLE_MAX_HEIGHT = 440  # px; longer tables scroll inside
GREEN_BG, RED_BG, LOW_BG = "#E7F5EF", "#FDECEC", "#D9EFEA"


def open_section(app, parent, report):
    """Called by app_gui for a report with "view": "section"."""
    view = {"benchmark": BenchmarkView, "unit_price": UnitPriceView,
            "brand": BrandView}[report["section"]]
    return view(app, parent, report)


def money(value):
    return "—" if value is None else f"{value:,.2f}"


def signed(value, suffix="%"):
    return "—" if value is None else f"{value:+,.1f}{suffix}"


# ---------- a sortable table drawn on canvases (cell colours, fixed header) ----------

class DataTable(tk.Frame):
    """columns: [{"title", "width" (px, or None = takes the room left), "align": "w"/"e",
    "fmt": value -> text}]; rows: lists of values. style(row, column) -> (fill, ink, bold)
    or None. Click a header to sort; hover(row) -> tooltip text."""

    PAD, LINE_H = 8, 18

    def __init__(self, parent, columns, rows, style=None, hover=None, tooltip=None,
                 sort=None, empty="ไม่มีข้อมูลตามตัวกรองที่เลือก"):
        super().__init__(parent, bg=C["card"])
        self.columns, self.rows = columns, list(rows)
        self.style, self.hover, self.tooltip = style, hover, tooltip
        self.sort_col, self.sort_desc = sort if sort else (None, False)
        self.width = 0
        self.content_height = self.body_height = 0
        self.header = tk.Canvas(self, height=self.LINE_H * 2 + 6, bg=C["card"],
                                highlightthickness=0)
        self.body = tk.Canvas(self, bg=C["card"], highlightthickness=0)
        self.vbar = ttk.Scrollbar(self, orient="vertical", command=self.body.yview)
        self.hbar = ttk.Scrollbar(self, orient="horizontal", command=self._xview)
        self.body.configure(yscrollcommand=self.vbar.set, xscrollcommand=self.hbar.set)
        self.header.grid(row=0, column=0, sticky="ew")
        self.body.grid(row=1, column=0, sticky="ew")
        self.vbar.grid(row=1, column=1, sticky="ns")
        self.columnconfigure(0, weight=1)
        self.bind("<Configure>", self._on_resize)
        self.header.bind("<Button-1>", self._on_header_click)
        self.body.bind("<Motion>", self._on_motion)
        self.body.bind("<Leave>", lambda _e: self.tooltip and self.tooltip.hide())
        self.body.bind("<MouseWheel>", self._on_wheel)
        if not self.rows:
            self.body.configure(height=40)
            self.body.create_text(12, 20, text=empty, anchor="w", font=FONT["base"],
                                  fill=C["muted"])
        elif self.sort_col is not None:
            self._sort()

    def _xview(self, *args):
        self.header.xview(*args)
        self.body.xview(*args)

    def _on_wheel(self, event):
        if self.body_height < self.content_height:  # scroll the table, not the page
            self.body.yview_scroll(int(-event.delta / 120) or (-1 if event.delta > 0 else 1),
                                   "units")
            return "break"
        return None

    @staticmethod
    def _key(value):
        if isinstance(value, (int, float, Decimal)):
            return (0, float(value), "")
        if value is None or value in ("", "—", "-", "ไม่มีราคา"):
            return (2, 0.0, "")
        return (1, 0.0, str(value))

    def _sort(self):
        present = [r for r in self.rows if self._key(r[self.sort_col])[0] < 2]
        missing = [r for r in self.rows if self._key(r[self.sort_col])[0] == 2]
        present.sort(key=lambda r: self._key(r[self.sort_col]), reverse=self.sort_desc)
        self.rows = present + missing  # missing values always last

    def _on_header_click(self, event):
        x = self.header.canvasx(event.x)
        for index, (left, right) in enumerate(zip(self.xs, self.xs[1:])):
            if left <= x < right:
                self.sort_desc = not self.sort_desc if self.sort_col == index else False
                self.sort_col = index
                self._sort()
                self.draw(self.width)
                return

    def _on_resize(self, event):
        width = event.width - self.vbar.winfo_reqwidth()
        if self.rows and abs(width - self.width) > 2:
            self.width = width
            self.draw(width)

    def _widths(self, width):
        fixed = sum(c["width"] for c in self.columns if c.get("width"))
        flex = [c for c in self.columns if not c.get("width")]
        share = max(220, (width - fixed) // max(len(flex), 1)) if flex else 0
        return [c.get("width") or share for c in self.columns]

    def draw(self, width):
        widths = self._widths(width)
        self.xs = [0]
        for w in widths:
            self.xs.append(self.xs[-1] + w)
        total = self.xs[-1]
        small = FONT["small"]
        for canvas in (self.header, self.body):
            canvas.delete("all")
        for index, (column, x, w) in enumerate(zip(self.columns, self.xs, widths)):
            title = column["title"]
            if index == self.sort_col:
                title += " ▼" if self.sort_desc else " ▲"
            text = wrap_text(title, small, w - 2 * self.PAD)
            anchor, tx = self._place(column, x, w)
            self.header.create_text(tx, self.LINE_H + 3, text=text, anchor=anchor, font=small,
                                    fill=C["text"] if index == self.sort_col else C["muted"],
                                    justify="right" if anchor == "e" else "left")
        self.header.create_line(0, self.LINE_H * 2 + 5, total, self.LINE_H * 2 + 5,
                                fill=C["border"])
        self.row_tops, y = [], 0
        for number, row in enumerate(self.rows):
            texts = [wrap_text(column.get("fmt", format_value)(value), small, w - 2 * self.PAD)
                     for column, value, w in zip(self.columns, row, widths)]
            height = max(28, self.LINE_H * max(t.count("\n") + 1 for t in texts) + 10)
            self.row_tops.append((y, y + height, row))
            if number % 2:
                self.body.create_rectangle(0, y, total, y + height, fill=C["soft2"], width=0)
            for index, (column, text, x, w) in enumerate(zip(self.columns, texts, self.xs,
                                                             widths)):
                fill, ink, bold = (self.style(row, index) if self.style else None) or (
                    None, C["text"], False)
                if fill:
                    self.body.create_rectangle(x + 3, y + 3, x + w - 3, y + height - 3,
                                               fill=fill, width=0)
                anchor, tx = self._place(column, x, w)
                self.body.create_text(tx, y + height / 2, text=text, anchor=anchor,
                                      font=FONT["bold"] if bold else small, fill=ink,
                                      justify="right" if anchor == "e" else "left")
            y += height
        self.content_height = y
        self.body_height = min(y, TABLE_MAX_HEIGHT)
        self.body.configure(height=self.body_height, scrollregion=(0, 0, total, y))
        self.header.configure(scrollregion=(0, 0, total, self.LINE_H * 2 + 6))
        if total > self.winfo_width() - self.vbar.winfo_reqwidth() + 2:
            self.hbar.grid(row=2, column=0, sticky="ew")
        else:
            self.hbar.grid_remove()

    def _place(self, column, x, w):
        if column.get("align") == "e":
            return "e", x + w - self.PAD
        return "w", x + self.PAD

    def _on_motion(self, event):
        if not (self.hover and self.tooltip):
            return
        y = self.body.canvasy(event.y)
        for top, bottom, row in getattr(self, "row_tops", []):
            if top <= y < bottom:
                self.tooltip.show(event.x_root, event.y_root, self.hover(row))
                return
        self.tooltip.hide()


# ---------- the common screen ----------

class SectionView:
    module = None
    tabs = (("overview", "ภาพรวม"), ("details", "รายละเอียด"))

    def __init__(self, app, parent, report):
        self.app, self.report = app, report
        # kept while the program runs: leaving the tab keeps filters and the open tab
        states = app.__dict__.setdefault("insight_section_state", {})
        self.state = states.setdefault(report.get("title"), {"tab": self.tabs[0][0],
                                                             "cache": {}, "options": {}})
        self.tooltip = Tooltip(app)
        self.box = card(parent)
        self._build()
        self.refresh()

    # ----- building -----

    def _build(self):
        box = self.box
        top = tk.Frame(box, bg=C["card"])
        top.pack(fill="x")
        label(top, self.report.get("title", ""), "h2").pack(side="left", anchor="w")
        Btn(top, "บันทึกกราฟ PNG", self.export_png, "outline", font=FONT["base"], padx=10,
            pady=3).pack(side="right", padx=(6, 0))
        Btn(top, "บันทึกเป็น CSV", self.export_csv, "outline", font=FONT["base"], padx=10,
            pady=3).pack(side="right")

        row = tk.Frame(box, bg=C["card"])
        row.pack(fill="x", pady=(14, 0))
        specs = self.app.run(self.module.filters) or []
        chosen = self.state.setdefault("filters", {})
        self.vars, self.combos = {}, {}
        for column, spec in enumerate(specs):
            options = self.state["options"].get(spec["key"], spec["options"])
            default = spec.get("default", spec["options"][0])
            value = chosen.get(spec["key"], default)
            self.vars[spec["key"]] = tk.StringVar(self.app,
                                                  value=value if value in options else default)
            cell = tk.Frame(row, bg=C["card"])
            cell.grid(row=0, column=column, sticky="ew", padx=(0, 12))
            label(cell, spec["label"], "small", "muted").pack(anchor="w")
            combo = ttk.Combobox(cell, textvariable=self.vars[spec["key"]], values=options,
                                 state="readonly", font=FONT["base"])
            combo.pack(fill="x", pady=(2, 0))
            combo.bind("<<ComboboxSelected>>", lambda _e, k=spec["key"]: self.on_filter(k))
            self.combos[spec["key"]] = combo
            row.columnconfigure(column, weight=3 if len(max(options, key=len)) > 12 else 2)
        reset = tk.Frame(row, bg=C["card"])
        reset.grid(row=0, column=len(specs), sticky="sw")
        Btn(reset, "ล้างตัวกรอง", self.reset_filters, "outline", font=FONT["base"],
            padx=10, pady=3).pack(anchor="s")
        self.defaults = {s["key"]: s.get("default", s["options"][0]) for s in specs}

        kpis = tk.Frame(box, bg=C["card"])
        kpis.pack(fill="x", pady=(16, 0))
        self.number_font = tkfont.Font(self.app, family=FONT["huge"].cget("family"), size=26,
                                       weight="bold")
        self.text_font = tkfont.Font(self.app, family=FONT["huge"].cget("family"), size=17,
                                     weight="bold")
        self.kpi_widgets = []
        for column in range(3):
            tile = tk.Frame(kpis, bg=C["soft"], padx=16, pady=10, highlightthickness=1,
                            highlightbackground=C["line"])
            tile.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 10, 0))
            kpis.columnconfigure(column, weight=1, uniform="kpi")
            title = label(tile, "", "small", "muted", "soft")
            title.pack(anchor="w")
            value = tk.Label(tile, text="–", font=self.number_font, fg=C["text"], bg=C["soft"],
                             anchor="w")
            value.pack(anchor="w")
            unit = label(tile, "", "small", "muted", "soft")
            unit.pack(anchor="w")
            self.kpi_widgets.append((title, value, unit))

        segment = tk.Frame(box, bg=C["seg"], padx=4, pady=4)
        segment.pack(anchor="w", pady=(16, 10))
        self.tab_buttons = {}
        for key, text in self.tabs:
            button = Btn(segment, text, lambda k=key: self.show_tab(k), "seg_off",
                         font=FONT["base"], padx=16, pady=4)
            button.pack(side="left", padx=(0, 4))
            self.tab_buttons[key] = button

        self.content = tk.Frame(box, bg=C["card"])
        self.content.pack(fill="x")
        self.insight = para(box, "", "base", "text")
        self.insight.pack(fill="x", pady=(10, 0))
        self.legend = tk.Frame(box, bg=C["card"])
        self.legend.pack(fill="x", pady=(8, 0))
        self.footer = tk.Frame(box, bg=C["card"])
        self.footer.pack(fill="x", pady=(4, 0))

    # ----- filters -----

    def filters(self):
        return {key: var.get() for key, var in self.vars.items()}

    def on_filter(self, key):
        self.refresh()

    def set_options(self, key, options):
        """Narrow one drop-down (kept while the program runs)."""
        self.state["options"][key] = options
        self.combos[key].configure(values=options)
        if self.vars[key].get() not in options:
            self.vars[key].set(options[0])

    def reset_filters(self):
        self.state["options"] = {}
        for spec in self.app.run(self.module.filters) or []:
            self.combos[spec["key"]].configure(values=spec["options"])
        for key, value in self.defaults.items():
            self.vars[key].set(value)
        self.refresh()

    # ----- data -----

    def refresh(self):
        filters = self.filters()
        self.state["filters"] = filters
        key = tuple(sorted(filters.items()))
        data = self.state["cache"].get(key)
        if data is None:
            data = self.app.run(lambda: self.module.dataset(**filters))
            if not isinstance(data, dict):
                return
            self.state["cache"] = {key: data}  # only the latest filter context
            log.info("%s %s", self.report.get("title"), filters)
        self.data = data
        for (title, value, unit), (text, number, note) in zip(self.kpi_widgets,
                                                              self.module.kpis(data)):
            title.configure(text=text)
            value.configure(text=number, font=self.number_font if len(number) <= 9
                            else self.text_font)
            unit.configure(text=note)
        self.insight.set_text(self.module.insight(data))
        clear(self.legend)
        self.draw_legend(self.legend)
        clear(self.footer)
        for line in self.module.footer(data):
            if line:
                para(self.footer, line, "small", "muted").pack(fill="x")
        self.show_tab(self.state["tab"])

    def draw_legend(self, frame):
        """Store colours (sections 1 and 2)."""
        for store in self.data.get("stores_shown", []):
            tk.Label(frame, text="  ", bg=store_color(store)).pack(side="left")
            label(frame, f" {store}", "small", "muted").pack(side="left", padx=(0, 14))

    # ----- tabs -----

    def show_tab(self, key):
        self.state["tab"] = key
        for name, button in self.tab_buttons.items():
            button.set_kind("seg_on" if name == key else "seg_off")
            button.button.configure(font=FONT["bold" if name == key else "base"])
        self.tooltip.hide()
        clear(self.content)
        (self.draw_overview if key == self.tabs[0][0] else self.draw_details)()

    def embed_chart(self, hover_text):
        """Draw the overview chart in the window; hover_text(target) -> tooltip text."""
        try:
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
            figure = analytics.new_figure()
        except ImportError:
            para(self.content, "ติดตั้ง matplotlib เพื่อดูกราฟ: pip install -r requirements.txt",
                 "base", "muted").pack(fill="x")
            return
        targets = self.module.draw_chart(figure, self.data)
        canvas = FigureCanvasTkAgg(figure, master=self.content)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="x")

        def on_move(event):
            gui = getattr(event, "guiEvent", None)
            for artist, info in targets:
                hit, details = artist.contains(event)
                if hit and gui is not None:
                    if isinstance(info, list):  # one scatter for many points
                        info = info[details["ind"][0]]
                    self.tooltip.show(gui.x_root, gui.y_root, hover_text(info))
                    return
            self.tooltip.hide()

        canvas.mpl_connect("motion_notify_event", on_move)
        canvas.get_tk_widget().bind("<Leave>", lambda _e: self.tooltip.hide(), add="+")

    def table(self, parent, columns, rows, **options):
        DataTable(parent, columns, rows, tooltip=self.tooltip, **options).pack(fill="x")

    # ----- export: follows the open tab -----

    def tab_name(self):
        return dict(self.tabs)[self.state["tab"]]

    def _ask(self, extension, kind):
        return filedialog.asksaveasfilename(
            parent=self.app, title=f"บันทึกเป็น {kind}", defaultextension=extension,
            initialfile=f"{self.report.get('title', 'insight')} - {self.tab_name()}{extension}",
            filetypes=((kind, f"*{extension}"),))

    def export_csv(self):
        columns, rows = (self.overview_csv() if self.state["tab"] == self.tabs[0][0]
                         else self.details_csv())
        path = self._ask(".csv", "CSV")
        if not path:  # cancelled
            return

        def write():
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(columns)
                writer.writerows(rows)
            log.info("CSV %s (%s) -> %s", self.report.get("title"), self.tab_name(), path)

        if self.app.run(write):
            messagebox.showinfo("บันทึกแล้ว", path, parent=self.app)

    def export_png(self):
        path = self._ask(".png", "PNG")
        if not path:
            return
        title = f"{self.report.get('title', '')} · {self.tab_name()}"

        def write():
            figure = analytics.new_figure()
            if self.state["tab"] == self.tabs[0][0]:
                self.module.draw_chart(figure, self.data, title)
            else:
                columns, rows, fills = self.details_picture()
                draw_table(figure, columns, rows, title, self.picture_widths(columns), fills)
            figure.savefig(path, dpi=200, facecolor="white")
            log.info("PNG %s (%s) -> %s", self.report.get("title"), self.tab_name(), path)

        if self.app.run(write):
            messagebox.showinfo("บันทึกแล้ว", path, parent=self.app)

    @staticmethod
    def picture_widths(columns):
        return [3.6 if i == 0 else 1.25 for i in range(len(columns))]


# ---------- Section 1 ----------

class BenchmarkView(SectionView):
    module = store_vs_tpso
    tabs = (("overview", "ภาพรวมเทียบราคากลาง"), ("details", "รายละเอียดราคา"))

    def refresh(self):
        self.state.setdefault("only_over", False)
        super().refresh()

    def draw_legend(self, frame):
        self.data["stores_shown"] = [s["store"] for s in self.data["stores"]]
        super().draw_legend(frame)
        for color, text in ((GREEN_BG, "ถูกกว่าราคากลาง"),
                            (RED_BG, f"แพงกว่าเกณฑ์ +{self.data['threshold']:g}%")):
            tk.Label(frame, text="    ", bg=color).pack(side="left")
            label(frame, f" {text}", "small", "muted").pack(side="left", padx=(0, 14))

    def draw_overview(self):
        def text(p):
            return (f"{p['item_name']}\nร้าน: {p['store_name']} · หน่วย: {p['unit']}\n"
                    f"ราคากลาง สนค. +VAT: {money(p['ref_price'])} บาท\n"
                    f"ราคาร้าน: {money(p['store_price'])} บาท\n"
                    f"ส่วนต่าง: {signed(p['diff'], ' บาท')} ({signed(p['gap_pct'])})\n"
                    f"สถานะ: {p['status']}" + (f"\nหมายเหตุ: {p['note']}" if p["note"] else ""))
        self.embed_chart(text)

    COLUMNS = [{"title": "วัสดุ"}, {"title": "ร้าน", "width": 104},
               {"title": "หน่วย", "width": 64},
               {"title": "ราคากลาง สนค. +VAT", "width": 104, "align": "e", "fmt": money},
               {"title": "ราคาร้าน", "width": 92, "align": "e", "fmt": money},
               {"title": "ส่วนต่าง (บาท)", "width": 96, "align": "e",
                "fmt": lambda v: signed(v, "")},
               {"title": "ส่วนต่าง %", "width": 86, "align": "e", "fmt": signed},
               {"title": "สถานะ", "width": 118}]
    STATUS_FILL = {"เกินเกณฑ์": (RED_BG, "#B42318", True),
                   "ต่ำกว่าราคากลาง": (GREEN_BG, "#11766E", False)}

    def draw_details(self):
        controls = tk.Frame(self.content, bg=C["card"])
        controls.pack(fill="x", pady=(0, 8))
        var = tk.BooleanVar(self.app, value=self.state["only_over"])
        tk.Checkbutton(controls, text=f"แสดงเฉพาะคู่ที่เกินเกณฑ์ +{self.data['threshold']:g}%",
                       variable=var, bg=C["card"], font=FONT["small"], fg=C["text"],
                       activebackground=C["card"], highlightthickness=0,
                       command=lambda: (self.state.__setitem__("only_over", var.get()),
                                        self.show_tab("details"))).pack(side="left")
        pairs = store_vs_tpso.detail_rows(self.data, self.state["only_over"])
        label(controls, f"แสดง {len(pairs)} จาก {len(self.data['pairs'])} คู่ · คลิกหัวตารางเพื่อเรียง",
              "small", "muted").pack(side="right")
        rows = [[p["item_name"], p["store_name"], p["unit"], p["ref_price"], p["store_price"],
                 p["diff"], p["gap_pct"], p["status"], p] for p in pairs]
        self.table(self.content, self.COLUMNS, rows, sort=(6, True),
                   style=lambda row, col: self.STATUS_FILL.get(row[7]) if col == 7 else None,
                   hover=lambda row: self._hover_row(row[8]))

    def _hover_row(self, p):
        return (f"{p['item_name']} · {p['store_name']}\nราคากลาง สนค. ที่ใช้: {p['ref_name']}"
                + (f"\nหมายเหตุราคาร้าน: {p['note']}" if p["note"] else ""))

    def overview_csv(self):
        return store_vs_tpso.overview_table(self.data)

    def details_csv(self):
        return store_vs_tpso.detail_table(self.data, self.state["only_over"])

    def details_picture(self):
        columns, rows = store_vs_tpso.detail_table(self.data, self.state["only_over"])
        columns, rows = columns[:8], [r[:8] for r in rows]
        fills = {(r, 7): self.STATUS_FILL[row[7]][:2] for r, row in enumerate(rows)
                 if row[7] in self.STATUS_FILL}
        return columns, rows, fills


# ---------- Section 2 ----------

class UnitPriceView(SectionView):
    module = unit_converted
    tabs = (("overview", "เปรียบเทียบราคาต่อหน่วย"), ("details", "ตารางราคาทุกร้าน"))

    def on_filter(self, key):
        if key == "group":  # materials of the chosen group only
            self.set_options("material", unit_converted.material_options(self.vars["group"].get()))
        self.refresh()

    def draw_legend(self, frame):
        self.data["stores_shown"] = self.data["stores"]
        tk.Label(frame, text="  ", bg=unit_converted.CENTRAL).pack(side="left")
        label(frame, " ราคากลาง สนค. +VAT", "small", "muted").pack(side="left", padx=(0, 14))
        super().draw_legend(frame)
        label(frame, "กรอบเข้ม = ราคาต่ำสุดของวัสดุนั้น", "small", "muted").pack(side="left")

    def draw_overview(self):
        def text(info):
            gap = (float(info["price"]) - float(info["ref"])) / float(info["ref"]) * 100
            return (f"{info['material']}\n{info['name']}: {money(info['price'])} บาท/{info['unit']}"
                    + ("  (ราคาต่ำสุด)" if info["lowest"] else "")
                    + (f"\nเทียบราคากลาง: {signed(gap)}" if info["name"] != "ราคากลาง สนค. +VAT"
                       else "") + (f"\n{info['note']}" if info["note"] else ""))
        self.embed_chart(text)

    def draw_details(self):
        shops = self.data["stores"]
        columns = ([{"title": "วัสดุ"}, {"title": "หน่วยซื้อขาย", "width": 78},
                    {"title": "ราคากลาง สนค. +VAT", "width": 96, "align": "e", "fmt": money}]
                   + [{"title": s, "width": 92, "align": "e",
                       "fmt": lambda v: v if v == "ไม่มีราคา" else money(v)} for s in shops]
                   + [{"title": "ราคาต่ำสุด", "width": 86, "align": "e",
                       "fmt": lambda v: v if v == "ไม่มีราคา" else money(v)},
                      {"title": "ร้านที่ราคาต่ำสุด", "width": 120}])
        _, rows = unit_converted.matrix_table(self.data)
        lowest = {m["item_name"]: m for m in self.data["materials"]}

        def style(row, col):
            m = lowest[row[0]]
            if 3 <= col < 3 + len(shops):
                if row[col] == "ไม่มีราคา":
                    return (None, C["muted"], False)
                if shops[col - 3] in m["lowest_stores"]:
                    return (LOW_BG, "#11766E", True)
            return None

        label(self.content, "ช่องสีเขียว = ราคาต่ำสุดของวัสดุนั้น (ถ้าเท่ากันหลายร้านจะเป็นสีเขียวทุกร้าน)"
              " · \"ไม่มีราคา\" = ไม่พบราคาที่ใช้ได้ ไม่นับเป็น 0", "small", "muted").pack(
            anchor="w", pady=(0, 8))
        self.table(self.content, columns, rows, style=style,
                   hover=lambda row: f"{row[0]}\nการคิดราคากลางต่อหน่วย: {lowest[row[0]]['basis']}")

    def overview_csv(self):
        return unit_converted.overview_table(self.data)

    def details_csv(self):
        return unit_converted.matrix_table(self.data)

    def details_picture(self):
        columns, rows = unit_converted.matrix_table(self.data)
        shops = self.data["stores"]
        fills = {}
        for r, m in enumerate(self.data["materials"]):
            for c, shop in enumerate(shops, start=3):
                if shop in m["lowest_stores"]:
                    fills[(r, c)] = (LOW_BG, "#11766E")
        return columns, rows, fills


# ---------- Section 4 ----------

class BrandView(SectionView):
    module = spec_spread
    tabs = (("overview", "ภาพรวมความแตกต่างของราคา"), ("details", "รายละเอียดรายยี่ห้อ/รุ่น"))

    def draw_legend(self, frame):
        for color, text in ((spec_spread.LOW, "ถูกสุดในกลุ่ม"), (spec_spread.MID, "รุ่นอื่น"),
                            (spec_spread.HIGH, "แพงสุดในกลุ่ม")):
            tk.Label(frame, text="●", fg=color, bg=C["card"], font=FONT["base"]).pack(side="left")
            label(frame, f" {text}", "small", "muted").pack(side="left", padx=(0, 14))
        label(frame, "เส้น = ช่วงราคาถูกสุดถึงแพงสุดของกลุ่ม", "small", "muted").pack(side="left")

    def draw_overview(self):
        def text(m):
            return (f"{m['name']}\nยี่ห้อ: {m['brand'] or '-'}"
                    + (f" · รุ่น: {m['model']}" if m["model"] else "")
                    + f"\nกลุ่ม: {m['grp']}\nราคากลาง: {money(m['price'])} บาท/{m['unit']}"
                    f"\nเท่าของถูกสุด: {m['ratio']:.2f} · ต่างจากค่าเฉลี่ย {signed(m['vs_mean'])}"
                    f"\nงวดราคา: {m['period']} · รหัส สนค. {m['code']}")
        self.embed_chart(text)
        label(self.content, "สถิติรายกลุ่ม", "bold").pack(anchor="w", pady=(10, 4))
        columns, rows = spec_spread.group_table(self.data)
        widths = [None, 60, 64, 88, 88, 88, 92, 64, 92]
        fmts = [format_value, str, str, money, money, money, lambda v: f"{v:.2f}",
                lambda v: f"{v:.1f}", lambda v: f"{v:.1f}"]
        self.table(self.content, [{"title": t, "width": w, "fmt": f,
                                   "align": "w" if i < 2 else "e"}
                                  for i, (t, w, f) in enumerate(zip(columns, widths, fmts))],
                   rows, sort=(6, True))

    def draw_details(self):
        columns, rows = spec_spread.model_table(self.data)
        spec = [("ยี่ห้อ", 92, str, "w"), (columns[1], None, str, "w"), ("กลุ่มสินค้า", 150, str, "w"),
                ("หน่วย", 52, str, "w"), ("ราคากลาง", 88, money, "e"),
                ("ต่างจากถูกสุด (บาท)", 96, money, "e"),
                ("เท่าของถูกสุด", 74, lambda v: f"{v:.2f}", "e"),
                ("ต่างจากค่าเฉลี่ย %", 88, signed, "e"), ("งวดราคา", 70, str, "w")]
        models = {m["code"]: m for m in self.data["models"]}

        def style(row, col):
            m = models[row[9]]
            if col == 4 and m["is_low"]:
                return (LOW_BG, "#11766E", True)
            if col == 4 and m["is_high"]:
                return ("#FDF1D6", "#8A5A00", True)
            return None

        label(self.content, f"{len(rows)} รุ่น · เรียงตามกลุ่มสินค้า แล้วราคาจากต่ำไปสูง · "
              "คลิกหัวตารางเพื่อเรียงใหม่", "small", "muted").pack(anchor="w", pady=(0, 8))
        self.table(self.content, [{"title": t, "width": w, "fmt": f, "align": a}
                                  for t, w, f, a in spec], rows, style=style,
                   hover=lambda row: (f"{row[1]}\nรหัส สนค. {row[9]}"
                                      + (f" · รุ่น: {row[10]}" if row[10] != "-" else "")))

    def overview_csv(self):
        return spec_spread.group_table(self.data)

    def details_csv(self):
        return spec_spread.model_table(self.data)

    def details_picture(self):
        columns, rows = spec_spread.model_table(self.data)
        columns, rows = columns[:9], [r[:9] for r in rows]
        fills = {}
        for r, row in enumerate(rows):
            m = next(x for x in self.data["models"] if x["name"] == row[1] and x["price"] == row[4])
            if m["is_low"]:
                fills[(r, 4)] = (LOW_BG, "#11766E")
            elif m["is_high"]:
                fills[(r, 4)] = ("#FDF1D6", "#8A5A00")
        return columns, rows, fills

    @staticmethod
    def picture_widths(columns):
        return [0.9, 7.0, 2.3, 0.5, 0.95, 1.45, 1.05, 1.35, 0.8][:len(columns)]
