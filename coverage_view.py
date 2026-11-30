"""Insight 2 screen in the Insight tab: material coverage of each store.

Drawn by app_gui for the report registered with "view": "coverage". Only the window
is here; every number comes from analytics/store_coverage.py (dataset()), so the KPI
cards, the chart, the matrix and the insight always use the same filter context.

Layout, top to bottom: title + export buttons, filters (category, material group,
store, search, reset), 3 KPI cards, two tabs (per store / per material), the chart or
the matrix, the insight, the legend and a short note.
"""

import csv
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

import analytics
from analytics import store_coverage as sc
from analytics.common import ALL
from app_gui import C, FONT, Btn, card, clear, label, para, wrap_text
from logger import get_logger

log = get_logger("coverage_view")

TABS = (("stores", "ภาพรวมรายร้าน"), ("materials", "รายละเอียดรายวัสดุ"))
SEARCH_DELAY_MS = 300
MATRIX_MAX_HEIGHT = 440  # px; longer matrices scroll inside


class Tooltip:
    """A small window next to the pointer."""

    def __init__(self, master):
        self.master = master
        self.window = None

    def show(self, x_root, y_root, text):
        if self.window is None:
            self.window = tk.Toplevel(self.master)
            self.window.wm_overrideredirect(True)
            self.label = tk.Label(self.window, justify="left", bg="#1E293B", fg="#FFFFFF",
                                  font=FONT["small"], padx=10, pady=6)
            self.label.pack()
        self.label.configure(text=text)
        self.window.wm_geometry(f"+{x_root + 14}+{y_root + 12}")
        self.window.deiconify()

    def hide(self):
        if self.window is not None:
            self.window.withdraw()


class CoverageView:
    def __init__(self, app, parent, report):
        self.app, self.report = app, report
        # remembered while the program runs, so leaving the tab keeps the filters
        self.state = app.coverage_state
        self.state.setdefault("filters", {"category": ALL, "material": ALL, "store": ALL,
                                          "search": ""})
        self.state.setdefault("tab", "stores")
        self.state.setdefault("show", next(iter(sc.SHOW)))
        self.state.setdefault("sort", next(iter(sc.SORT)))
        self.state.setdefault("cache", {})
        self.tooltip = Tooltip(app)
        self.figure = None
        self._search_job = None
        self.box = card(parent)
        self._build()
        self.refresh()

    # ---------- building ----------

    def _build(self):
        box = self.box
        top = tk.Frame(box, bg=C["card"])
        top.pack(fill="x")
        label(top, self.report.get("title", ""), "h2").pack(side="left", anchor="w")
        self.png_button = Btn(top, "บันทึกกราฟ PNG", self.export_png, "outline",
                              font=FONT["base"], padx=10, pady=3)
        self.png_button.pack(side="right", padx=(6, 0))
        Btn(top, "บันทึกเป็น CSV", self.export_csv, "outline", font=FONT["base"],
            padx=10, pady=3).pack(side="right")

        # filters
        row = tk.Frame(box, bg=C["card"])
        row.pack(fill="x", pady=(14, 0))
        f = self.state["filters"]
        self.vars = {key: tk.StringVar(self.app, value=f[key])
                     for key in ("category", "material", "store", "search")}
        self.combos = {}
        specs = (("category", "หมวดวัสดุ", sc.category_options(f["material"])),
                 ("material", "กลุ่มวัสดุ", sc.material_options(f["category"])),
                 ("store", "ร้านค้า", [ALL] + sc.stores()))
        for column, (key, text, options) in enumerate(specs):
            cell = tk.Frame(row, bg=C["card"])
            cell.grid(row=0, column=column, sticky="ew", padx=(0, 12))
            label(cell, text, "small", "muted").pack(anchor="w")
            combo = ttk.Combobox(cell, textvariable=self.vars[key], values=options,
                                 state="readonly", font=FONT["base"])
            combo.pack(fill="x", pady=(2, 0))
            combo.bind("<<ComboboxSelected>>", lambda _e, k=key: self._on_filter(k))
            self.combos[key] = combo
        cell = tk.Frame(row, bg=C["card"])
        cell.grid(row=0, column=3, sticky="ew", padx=(0, 12))
        label(cell, "ค้นหาชื่อวัสดุ", "small", "muted").pack(anchor="w")
        entry = tk.Entry(cell, textvariable=self.vars["search"], font=FONT["base"],
                         relief="flat", highlightthickness=1, highlightbackground=C["input"],
                         highlightcolor=C["navy"], fg=C["text"], bg=C["card"],
                         insertbackground=C["text"])
        entry.pack(fill="x", pady=(2, 0), ipady=3)
        self.vars["search"].trace_add("write", lambda *_: self._schedule_search())
        reset = tk.Frame(row, bg=C["card"])
        reset.grid(row=0, column=4, sticky="sw")
        Btn(reset, "ล้างตัวกรอง", self.reset_filters, "outline", font=FONT["base"],
            padx=10, pady=3).pack(anchor="s")
        for column, weight in enumerate((3, 2, 2, 3, 0)):
            row.columnconfigure(column, weight=weight)

        # KPI cards
        kpis = tk.Frame(box, bg=C["card"])
        kpis.pack(fill="x", pady=(16, 0))
        number_font = tkfont.Font(self.app, family=FONT["huge"].cget("family"), size=26,
                                  weight="bold")
        self.kpi_labels = {}
        for column, (key, title, unit) in enumerate((
                ("materials", "วัสดุทั้งหมด", "รายการ"),
                ("complete", "ร้านที่มีข้อมูลราคาครบ", "ร้าน"),
                ("unpriced", "ไม่พบราคาจากร้านใดเลย", "รายการ"))):
            tile = tk.Frame(kpis, bg=C["soft"], padx=16, pady=10, highlightthickness=1,
                            highlightbackground=C["line"])
            tile.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 10, 0))
            kpis.columnconfigure(column, weight=1, uniform="kpi")
            label(tile, title, "small", "muted", "soft").pack(anchor="w")
            value = tk.Label(tile, text="–", font=number_font, fg=C["text"], bg=C["soft"],
                             anchor="w")
            value.pack(anchor="w")
            label(tile, unit, "small", "muted", "soft").pack(anchor="w")
            self.kpi_labels[key] = value

        # tabs
        segment = tk.Frame(box, bg=C["seg"], padx=4, pady=4)
        segment.pack(anchor="w", pady=(16, 10))
        self.tab_buttons = {}
        for key, text in TABS:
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
        for status in sc.ORDER:
            text, symbol, fill, ink = sc.STATUS[status]
            tk.Label(self.legend, text=symbol, bg=fill, fg=ink, font=FONT["small"], width=4
                     ).pack(side="left")
            label(self.legend, f" {text}", "small", "muted").pack(side="left", padx=(0, 14))
        para(box, sc.NOTE, "small", "muted").pack(fill="x", pady=(4, 0))

    # ---------- filters ----------

    def _filters(self):
        return {key: var.get() for key, var in self.vars.items()}

    def _on_filter(self, key):
        """Category and material group narrow each other's choices."""
        if key in ("category", "material"):
            other = "material" if key == "category" else "category"
            options = (sc.material_options(self.vars["category"].get()) if other == "material"
                       else sc.category_options(self.vars["material"].get()))
            self.combos[other].configure(values=options)
            if self.vars[other].get() not in options:
                self.vars[other].set(ALL)
        self.refresh()

    def _schedule_search(self):
        if self._search_job:
            self.app.after_cancel(self._search_job)
        self._search_job = self.app.after(SEARCH_DELAY_MS, self.refresh)

    def reset_filters(self):
        for key in ("category", "material", "store"):
            self.vars[key].set(ALL)
        self.combos["category"].configure(values=sc.category_options())
        self.combos["material"].configure(values=sc.material_options())
        self.vars["search"].set("")  # schedules a refresh; refresh now as well
        self.refresh()

    # ---------- data ----------

    def refresh(self):
        self._search_job = None
        filters = self._filters()
        self.state["filters"] = filters
        key = tuple(sorted(filters.items()))
        data = self.state["cache"].get(key)
        if data is None:
            data = self.app.run(lambda: sc.dataset(**filters))
            if not isinstance(data, dict):
                return
            self.state["cache"] = {key: data}  # keep only the latest context
            log.info("coverage filters %s: %s", filters, data["kpi"])
        self.data = data
        kpi = data["kpi"]
        self.kpi_labels["materials"].configure(text=str(kpi["materials"]))
        self.kpi_labels["complete"].configure(
            text=f"{kpi['complete_stores']}/{kpi['stores']}" if kpi["materials"] else "N/A")
        self.kpi_labels["unpriced"].configure(text=str(kpi["unpriced"]))
        self.insight.set_text(sc.insight(data))
        self.show_tab(self.state["tab"])

    # ---------- tabs ----------

    def show_tab(self, key):
        self.state["tab"] = key
        for name, button in self.tab_buttons.items():
            button.set_kind("seg_on" if name == key else "seg_off")
            button.button.configure(font=FONT["bold" if name == key else "base"])
        self.tooltip.hide()
        clear(self.content)
        if key == "stores":
            self._draw_store_tab()
        else:
            self._draw_matrix_tab()

    def _draw_store_tab(self):
        try:
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
            figure = analytics.new_figure()
        except ImportError:
            para(self.content, "ติดตั้ง matplotlib เพื่อดูกราฟ: pip install -r requirements.txt",
                 "base", "muted").pack(fill="x")
            return
        segments = sc.draw_store_chart(figure, self.data)
        figure.tight_layout()
        self.figure = figure
        canvas = FigureCanvasTkAgg(figure, master=self.content)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="x")

        def hit(event):
            for patch, info in segments:
                if event.inaxes is patch.axes and patch.contains(event)[0]:
                    return info
            return None

        def on_move(event):
            info = hit(event)
            gui = getattr(event, "guiEvent", None)
            if info and gui is not None:
                self.tooltip.show(gui.x_root, gui.y_root,
                                  f"{info['store']}\n{info['status']}: {info['count']} จาก "
                                  f"{info['total']} รายการ ({info['pct']:.0f}%)\n"
                                  "คลิกเพื่อดูรายละเอียดรายวัสดุของร้านนี้")
            else:
                self.tooltip.hide()

        def on_click(event):
            info = hit(event)
            if info:  # open the material tab for that store, other filters kept
                self.tooltip.hide()
                self.vars["store"].set(info["store"])
                self.state["tab"] = "materials"
                self.refresh()

        canvas.mpl_connect("motion_notify_event", on_move)
        canvas.mpl_connect("button_press_event", on_click)
        canvas.get_tk_widget().bind("<Leave>", lambda _e: self.tooltip.hide(), add="+")

    def _draw_matrix_tab(self):
        controls = tk.Frame(self.content, bg=C["card"])
        controls.pack(fill="x", pady=(0, 8))
        for key, text, options in (("show", "แสดง", list(sc.SHOW)),
                                   ("sort", "เรียงตาม", list(sc.SORT))):
            label(controls, text, "small", "muted").pack(side="left", padx=(0, 4))
            var = tk.StringVar(self.app, value=self.state[key])
            combo = ttk.Combobox(controls, textvariable=var, values=options, state="readonly",
                                 font=FONT["small"], width=max(len(o) for o in options) + 1)
            combo.pack(side="left", padx=(0, 14))
            combo.bind("<<ComboboxSelected>>",
                       lambda _e, k=key, v=var: (self.state.__setitem__(k, v.get()),
                                                 self.show_tab("materials")))
        rows = self.matrix_rows()
        label(controls, f"แสดง {len(rows)} จาก {len(self.data['materials'])} รายการ", "small",
              "muted").pack(side="right")
        MatrixGrid(self.content, self.data, rows, self.tooltip).pack(fill="x")

    def matrix_rows(self):
        return sc.matrix_rows(self.data, self.state["show"], self.state["sort"])

    # ---------- export ----------

    def _ask_path(self, title, extension, kind):
        name = "ภาพรวมรายร้าน" if self.state["tab"] == "stores" else "รายละเอียดรายวัสดุ"
        return filedialog.asksaveasfilename(
            parent=self.app, title=title, defaultextension=extension,
            initialfile=f"{self.report.get('title', 'coverage')} - {name}{extension}",
            filetypes=((kind, f"*{extension}"),))

    def export_csv(self):
        if self.state["tab"] == "stores":
            columns, rows = sc.summary_table(self.data)
        else:
            columns, rows = sc.matrix_table(self.data, self.matrix_rows())
        path = self._ask_path("บันทึกเป็น CSV", ".csv", "CSV")
        if not path:  # cancelled
            return

        def write():
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(columns)
                writer.writerows(rows)
            log.info("coverage CSV (%s) -> %s", self.state["tab"], path)

        if self.app.run(write):
            messagebox.showinfo("บันทึกแล้ว", path, parent=self.app)

    def export_png(self):
        path = self._ask_path("บันทึกเป็น PNG", ".png", "PNG")
        if not path:
            return
        title = self.report.get("title", "")

        def write():
            figure = analytics.new_figure()
            if self.state["tab"] == "stores":
                sc.draw_store_chart(figure, self.data, title)
                figure.tight_layout()
            else:
                sc.draw_matrix(figure, self.data, self.matrix_rows(),
                               f"{title} · รายละเอียดรายวัสดุ")
            figure.savefig(path, dpi=200, facecolor="white")
            log.info("coverage PNG (%s) -> %s", self.state["tab"], path)

        if self.app.run(write):
            messagebox.showinfo("บันทึกแล้ว", path, parent=self.app)


class MatrixGrid(tk.Frame):
    """Material x store matrix drawn on canvases: fixed header and summary row, the body
    scrolls; each cell has its own colour plus a symbol (never colour alone)."""

    PAD = 8
    ROW = 30
    FIXED = (("#", 40), ("unit", 64))  # widths of the small columns

    def __init__(self, parent, data, rows, tooltip):
        super().__init__(parent, bg=C["card"])
        self.data, self.rows, self.tooltip = data, rows, tooltip
        self.shops = data["stores"]
        self.width = 0
        self.content_height = self.body_height = 0
        self.header = tk.Canvas(self, height=self.ROW + 6, bg=C["card"], highlightthickness=0)
        self.body = tk.Canvas(self, bg=C["card"], highlightthickness=0)
        self.footer = tk.Canvas(self, height=self.ROW + 4, bg=C["card"], highlightthickness=0)
        self.vbar = ttk.Scrollbar(self, orient="vertical", command=self.body.yview)
        self.hbar = ttk.Scrollbar(self, orient="horizontal", command=self._xview)
        self.body.configure(yscrollcommand=self.vbar.set, xscrollcommand=self.hbar.set)
        self.header.grid(row=0, column=0, sticky="ew")
        self.body.grid(row=1, column=0, sticky="ew")
        self.vbar.grid(row=1, column=1, sticky="ns")
        self.footer.grid(row=2, column=0, sticky="ew")
        self.columnconfigure(0, weight=1)
        self.bind("<Configure>", self._on_resize)
        self.body.bind("<Motion>", self._on_motion)
        self.body.bind("<Leave>", lambda _e: self.tooltip.hide())
        self.body.bind("<MouseWheel>", self._on_wheel)
        if not rows:
            self.body.configure(height=60)
            self.body.create_text(12, 30, text="ไม่มีวัสดุตามตัวกรอง/ตัวเลือกที่แสดง",
                                  anchor="w", font=FONT["base"], fill=C["muted"])

    def _xview(self, *args):
        for canvas in (self.header, self.body, self.footer):
            canvas.xview(*args)

    def _on_wheel(self, event):
        if self.body_height < self.content_height:  # scroll the matrix, not the page
            self.body.yview_scroll(int(-event.delta / 120) or (-1 if event.delta > 0 else 1),
                                   "units")
            return "break"
        return None

    def _columns(self, width):
        """[(key, title, width)]; the name column takes the room that is left."""
        store_w, found_w, pct_w = 92, 70, 70
        fixed = sum(w for _, w in self.FIXED) + store_w * len(self.shops) + found_w + pct_w
        name_w = max(240, width - fixed)
        return ([("#", "ลำดับ", 40), ("name", "ชื่อวัสดุ", name_w), ("unit", "หน่วย", 64)]
                + [(f"s:{shop}", shop, store_w) for shop in self.shops]
                + [("found", "พบราคา", found_w), ("pct", "ครอบคลุม", pct_w)])

    def _on_resize(self, event):
        width = event.width - self.vbar.winfo_reqwidth()
        if self.rows and abs(width - self.width) > 2:
            self.width = width
            self.draw(width)

    def draw(self, width):
        self.columns = self._columns(width)
        xs = [0]
        for _, _, w in self.columns:
            xs.append(xs[-1] + w)
        self.xs = xs
        total_w = xs[-1]
        name_font = FONT["small"]
        for canvas in (self.header, self.body, self.footer):
            canvas.delete("all")
        # header
        for (key, title, w), x in zip(self.columns, xs):
            anchor, tx = ("w", x + self.PAD) if key == "name" else ("center", x + w / 2)
            self.header.create_text(tx, self.ROW / 2 + 3, text=title, anchor=anchor,
                                    font=FONT["bold"] if key.startswith("s:") else FONT["small"],
                                    fill=C["muted"] if not key.startswith("s:") else C["text"])
        self.header.create_line(0, self.ROW + 5, total_w, self.ROW + 5, fill=C["border"])
        # body rows (names wrapped to their column, never cut)
        name_w = self.columns[1][2] - 2 * self.PAD
        self.row_tops, y = [], 0
        for number, m in enumerate(self.rows, start=1):
            lines = wrap_text(m["item_name"], name_font, name_w)
            height = max(self.ROW, 18 * (lines.count("\n") + 1) + 12)
            self.row_tops.append((y, y + height, m))
            if number % 2 == 0:
                self.body.create_rectangle(0, y, total_w, y + height, fill=C["soft2"], width=0)
            for (key, _, w), x in zip(self.columns, xs):
                middle = y + height / 2
                if key == "#":
                    self.body.create_text(x + w / 2, middle, text=str(number), font=name_font,
                                          fill=C["muted"])
                elif key == "name":
                    self.body.create_text(x + self.PAD, middle, text=lines, anchor="w",
                                          font=name_font, fill=C["text"], justify="left")
                elif key == "unit":
                    self.body.create_text(x + w / 2, middle, text=m["unit"] or "",
                                          font=name_font, fill=C["muted"])
                elif key.startswith("s:"):
                    _, symbol, fill, ink = sc.STATUS[m["cells"][key[2:]]["status"]]
                    self.body.create_rectangle(x + 4, y + 4, x + w - 4, y + height - 4,
                                               fill=fill, width=0)
                    self.body.create_text(x + w / 2, middle, text=symbol, fill=ink,
                                          font=FONT["bold"])
                elif key == "found":
                    self.body.create_text(x + w / 2, middle, font=FONT["bold"], fill=C["text"],
                                          text=f"{m['priced']}/{len(self.shops)}")
                elif key == "pct":
                    text = "N/A" if m["coverage"] is None else f"{m['coverage']}%"
                    self.body.create_text(x + w / 2, middle, text=text, font=name_font,
                                          fill=C["muted"])
            y += height
        self.content_height = y
        self.body_height = min(y, MATRIX_MAX_HEIGHT)
        self.body.configure(height=self.body_height, scrollregion=(0, 0, total_w, y))
        # summary row
        self.footer.create_line(0, 1, total_w, 1, fill=C["border"])
        self.footer.create_text(xs[1] + self.PAD, self.ROW / 2 + 3, anchor="w",
                                text=f"มีราคา / {len(self.rows)} รายการ", font=FONT["bold"],
                                fill=C["text"])
        for (key, _, w), x in zip(self.columns, xs):
            if key.startswith("s:"):
                priced = sum(m["cells"][key[2:]]["status"] == sc.PRICED for m in self.rows)
                self.footer.create_text(x + w / 2, self.ROW / 2 + 3, font=FONT["bold"],
                                        text=f"{priced}/{len(self.rows)}", fill=C["text"])
        for canvas in (self.header, self.footer):
            canvas.configure(scrollregion=(0, 0, total_w, int(canvas.cget("height"))))
        visible = self.winfo_width() - self.vbar.winfo_reqwidth()
        if total_w > visible + 2:
            self.hbar.grid(row=3, column=0, sticky="ew")
        else:
            self.hbar.grid_remove()

    def _cell_at(self, event):
        x, y = self.body.canvasx(event.x), self.body.canvasy(event.y)
        for top, bottom, m in getattr(self, "row_tops", []):
            if top <= y < bottom:
                for (key, _, _), left, right in zip(self.columns, self.xs, self.xs[1:]):
                    if left <= x < right:
                        return key, m
        return None, None

    def _on_motion(self, event):
        key, m = self._cell_at(event)
        if m is None:
            self.tooltip.hide()
            return
        if key.startswith("s:"):
            cell = m["cells"][key[2:]]
            lines = [m["item_name"], f"ร้าน: {key[2:]}",
                     f"สถานะ: {sc.STATUS[cell['status']][0]}"]
            if cell.get("price") is not None:
                lines.append(f"ราคา: {cell['price']:,.2f} บาท / {m['unit']}")
            if cell.get("price_basis"):
                lines.append(f"ที่มาของราคา: {cell['price_basis']}")
            if cell.get("retrieved_date"):
                lines.append(f"วันที่เก็บราคา: {cell['retrieved_date']:%d/%m/%Y}")
            if cell.get("note"):
                lines.append(f"หมายเหตุ: {cell['note']}")
            if cell.get("availability") is None:
                lines.append("ไม่มีข้อมูลของร้านนี้ในฐานข้อมูล")
        else:
            lines = [m["item_name"], f"หมวด: {m['category']}", f"หน่วย: {m['unit']}",
                     f"พบราคา {m['priced']} จาก {len(self.shops)} ร้าน"]
        self.tooltip.show(event.x_root, event.y_root, "\n".join(lines))
