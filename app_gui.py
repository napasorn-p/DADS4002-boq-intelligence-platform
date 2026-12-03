"""BOQ Intelligence Platform: desktop window for pricing a BOQ ("Cozy minimal" design).

Opened by main.py (start the program with:  python main.py). This module only draws
the window; it is given the insight reports by main.py. Needs a computer with a screen
and Tkinter (comes with Python on Windows and macOS).

Three tabs:
  กรอกข้อมูล   1) add materials by searching prices or uploading an Excel (.xlsx) or CSV file,
               2) your list: click a line to see every store's price and change the
                  quantity; delete with undo. The total uses the cheapest price per line.
  ผลวิเคราะห์  total, how many lines have a price, which store is cheaper more often,
               store-by-store comparison and cost by category.
  Insight      the SQL reports (analytics/), shown straight away: filters, a chart, the
               insight, a short note on reading the chart and (if the report wants
               it) the table; save the table as CSV or the chart as PNG.
A bar at the bottom shows how many rows each table has (the brief asks for 30+).

Each list is one batch (user_input_batch) with its lines (user_input_line); every
change is saved straight away. Price tables are only read. Database work is in
boq_store.py (batches and lines) and boq_pricing.py (prices and the analysis).
"""

import csv
import datetime
import getpass
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from tkinter import font as tkfont

import analytics
import boq_pricing
import boq_store
import db
from logger import get_logger

log = get_logger("app_gui")

# Colours of the design (Cozy minimal).
C = {
    "bg": "#F4F5F7", "card": "#FFFFFF", "text": "#1E293B", "muted": "#526077",
    "border": "#DDE1E7", "line": "#E9ECF0", "input": "#C9D1DC", "navy": "#1F3A5F",
    "orange": "#C2410C", "orange_text": "#B4431B", "yellow": "#F2B705", "teal": "#0F766E",
    "teal_bg": "#E6F4F1", "teal_border": "#99CFC6", "teal_dark": "#115E59", "soft": "#F6F7F9",
    "soft2": "#F8FAFC", "seg": "#EEF1F5", "tab_off": "#475569", "none": "#94A3B8",
    "cat": "#3B5B85", "danger_bg": "#FDECE6", "danger": "#B4431B",
}
PALETTE = ("#1F3A5F", "#C2410C", "#0F766E", "#7C3AED", "#A16207", "#475569", "#BE185D", "#0369A1")
# Button looks: background, text, border, background when pressed.
KINDS = {
    "primary": (C["orange"], "#FFFFFF", C["orange"], "#9A3412"),
    "navy": (C["navy"], "#FFFFFF", C["navy"], "#142A47"),
    "outline": (C["card"], C["text"], C["input"], C["soft"]),
    "accent": (C["card"], C["orange_text"], C["orange"], "#FFF4ED"),
    "ghost": (C["card"], C["muted"], C["card"], C["soft"]),
    "delete": (C["card"], C["muted"], C["card"], C["danger_bg"]),
    "done": (C["card"], C["muted"], C["card"], C["card"]),
    "tab_on": (C["navy"], "#FFFFFF", C["navy"], C["navy"]),
    "tab_off": (C["card"], C["tab_off"], C["card"], C["seg"]),
    "pill_on": (C["navy"], "#FFFFFF", C["navy"], C["navy"]),
    "pill_off": (C["card"], C["tab_off"], C["input"], C["soft"]),
    "seg_on": (C["card"], C["text"], C["card"], C["card"]),
    "seg_off": (C["seg"], C["tab_off"], C["seg"], "#E2E7EE"),
    "teal": (C["card"], C["teal_dark"], C["teal_border"], C["teal_bg"]),
    "toast_x": (C["teal_bg"], C["teal_dark"], C["teal_bg"], "#D3ECE7"),
}
STATUS_TH = {"draft": "ร่าง", "validated": "ตรวจแล้ว", "has_error": "มีแถวผิด",
             "confirmed": "ยืนยันแล้ว"}
THAI_FONTS = ("IBM Plex Sans Thai", "Leelawadee UI", "Leelawadee", "Tahoma", "Noto Sans Thai",
              "Thonburi", "Sukhumvit Set", "Loma")
THAI_MONTHS = ("ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.",
               "ต.ค.", "พ.ย.", "ธ.ค.")
SEARCH_LIMIT = 8            # search results shown at first; "แสดงเพิ่ม" adds this many more
FONT = {}  # filled in App._setup_fonts (fonts need a Tk window first)


# ---------- formatting ----------

def conversion_text(original_price, original_unit, how, assumed=False):
    """'แปลงหน่วยจาก ฿2,827.67 / ตัน (ถุง 50 กก. = 0.05 ตัน)' for a converted price."""
    text = f"แปลงหน่วยจาก {baht(original_price)} / {original_unit}"
    if how:
        text += f" ({how}{' · ตรวจสอบเอง' if assumed else ''})"
    return text


def baht(value, digits=2):
    return "—" if value is None else f"฿{value:,.{digits}f}"


def number(value):
    return "" if value is None else f"{value:,.2f}".rstrip("0").rstrip(".")


def thai_date(day):
    return "" if not day else f"{day.day} {THAI_MONTHS[day.month - 1]} {day.year + 543}"


def thai_period(period):
    """'2569-10' -> 'ต.ค. 2569'."""
    try:
        year, month = period.split("-")
        return f"{THAI_MONTHS[int(month) - 1]} {year}"
    except (AttributeError, ValueError, IndexError):
        return period or ""


# ---------- small widgets ----------

class Btn(tk.Frame):
    """A flat button with a 1px border (tk.Button cannot draw a coloured border)."""

    def __init__(self, parent, text, command=None, kind="outline", font=None, padx=14, pady=5):
        super().__init__(parent, bd=0, highlightthickness=0)
        self.button = tk.Button(self, text=text, command=command, relief="flat", bd=0,
                                cursor="hand2", padx=padx, pady=pady, highlightthickness=0,
                                font=font or FONT["bold"])
        self.button.pack(padx=1, pady=1, fill="both", expand=True)
        self.set_kind(kind)

    def set_kind(self, kind, enabled=True):
        bg, fg, border, active = KINDS[kind]
        self.configure(bg=border)
        self.button.configure(bg=bg, fg=fg, activebackground=active, activeforeground=fg,
                              disabledforeground=fg, state="normal" if enabled else "disabled",
                              cursor="hand2" if enabled else "arrow")


def card(parent, padding=24):
    """White box with a light border. Returns the inner frame to put content in."""
    outer = tk.Frame(parent, bg=C["border"])
    inner = tk.Frame(outer, bg=C["card"], padx=padding, pady=padding)
    inner.pack(padx=1, pady=1, fill="both", expand=True)
    outer.pack(fill="x", pady=(0, 20))
    return inner


def label(parent, text="", font="base", fg="text", bg="card", **kwargs):
    kwargs.setdefault("justify", "left")
    kwargs.setdefault("anchor", "w")
    return tk.Label(parent, text=text, font=FONT[font], fg=C.get(fg, fg), bg=C.get(bg, bg),
                    **kwargs)


# Characters that belong to the letter before them (Thai vowels written after or
# above/below, tone marks, ๆ): a line may never start with one of these.
JOINS_PREVIOUS = set("ะัาำิีึืฺุู็่้๊๋์ํ๎ๅๆ")


# Tk on Windows draws a line in pieces of about 200 bytes (tkWinFont.c, MultiFontTextOut:
# "we limit to drawing chunks of 200 bytes"). A piece that starts with a vowel or tone
# mark draws it apart from its letter ("เส ้น"). A zero-width space before that letter
# moves the cut in front of the letter; it takes no room on screen.
TK_CHUNK_BYTES = 200
ZWSP = "\u200b"


def keep_marks_together(line):
    """line with zero-width spaces added so no Tk drawing piece starts with a mark."""
    chars = list(line)
    start, used, i = 0, 0, 0  # start: first char of the current piece; used: its bytes
    while i < len(chars):
        if used > TK_CHUNK_BYTES:  # Tk starts a new piece at chars[i]
            if chars[i] in JOINS_PREVIOUS:
                base = i
                while base > start and chars[base] in JOINS_PREVIOUS:
                    base -= 1
                chars.insert(base, ZWSP)
                i, used = start, 0  # measure this piece again
                continue
            start, used = i, 0
        used += len(chars[i].encode("utf-8"))
        i += 1
    return "".join(chars)


def wrap_text(text, font, width):
    """Break text into lines no wider than width pixels, at spaces where possible and
    otherwise between whole Thai letters (a letter with its vowels and tone marks).

    Tk's own wrapping (wraplength) can split a Thai letter from its vowel or tone
    mark, which Windows then draws apart as "ร ้าน"; lines made here never do that.
    """
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split(" "):
            candidate = f"{line} {word}" if line else word
            if font.measure(candidate) <= width:
                line = candidate
                continue
            if line:
                lines.append(line)
            line = ""
            for char in word:  # a word longer than the line: break between letters
                if line and char not in JOINS_PREVIOUS and font.measure(line + char) > width:
                    lines.append(line)
                    line = ""
                line += char
        lines.append(line)
    return "\n".join(keep_marks_together(line) for line in lines)


def embed_figure(figure, master, **pack):
    """Show a matplotlib figure in the window at the height it was drawn for.

    On a scaled Windows screen (e.g. 125%) matplotlib resizes a new chart, as soon as it
    appears, to the height its widget has at that moment, which after a filter change
    can still be the old chart's height: a 20-row chart squeezed into 4 rows of room.
    keep_height() asks for the right height again and redraws the figure to fit it.
    """
    from types import SimpleNamespace
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    height = figure.get_size_inches()[1]
    canvas = FigureCanvasTkAgg(figure, master=master)
    widget = canvas.get_tk_widget()

    def keep_height():
        if not widget.winfo_exists():
            return
        want = round(height * figure.dpi)  # dpi includes the screen scaling
        if abs(widget.winfo_height() - want) > 1:
            widget.configure(height=want)  # <Configure> follows, then this runs again
        elif abs(figure.get_size_inches()[1] - height) > 0.02:
            canvas.resize(SimpleNamespace(width=widget.winfo_width(),
                                          height=widget.winfo_height()))

    for event in ("<Map>", "<Configure>"):
        widget.bind(event, lambda _e: widget.after_idle(keep_height), add="+")
    canvas.draw()
    widget.pack(**pack)
    return canvas


def para(parent, text, font="base", fg="muted", bg="card", **kwargs):
    """A label that wraps to the width it is given. Change its text with set_text()."""
    widget = label(parent, text, font, fg, bg, **kwargs)
    state = {"text": text, "width": None}

    def rewrap(width=None):
        state["width"] = width or state["width"]
        if state["width"]:
            widget.configure(text=wrap_text(state["text"], FONT[font], state["width"]))

    def on_resize(event):
        width = max(event.width - 4, 80)
        if width != state["width"]:
            rewrap(width)

    def set_text(new_text):
        state["text"] = new_text
        widget.configure(text=new_text)
        rewrap()

    widget.set_text = set_text
    widget.bind("<Configure>", on_resize)
    return widget


def step_badge(parent, number_text):
    canvas = tk.Canvas(parent, width=32, height=32, bg=C["card"], highlightthickness=0)
    canvas.create_oval(1, 1, 31, 31, fill=C["yellow"], outline=C["yellow"])
    canvas.create_text(16, 16, text=number_text, font=FONT["bold"], fill=C["text"])
    return canvas


def bar(parent, fraction, color, height=10, track=None, bg="card"):
    holder = tk.Frame(parent, bg=track or C["line"], height=height)
    holder.pack_propagate(False)
    fill = tk.Frame(holder, bg=color)
    fill.place(x=0, y=0, relheight=1, relwidth=max(0.0, min(1.0, float(fraction))))
    return holder


def dot(parent, color, bg="card", size=10):
    box = tk.Frame(parent, bg=color, width=size, height=size)
    box.pack_propagate(False)
    return box


def clear(frame):
    for child in frame.winfo_children():
        child.destroy()


class ScrollPage(tk.Frame):
    """A page that scrolls vertically; content is centred and at most max_width wide.

    The page remembers where the user scrolled to (offset, in pixels). Redrawing part of
    the page (clear() then draw again) briefly makes the content short, which would let
    Tk move the view to the top; every size change puts the view back at the offset,
    or as far down as the new content allows.
    """

    def __init__(self, parent, max_width=1080):
        super().__init__(parent, bg=C["bg"])
        self.max_width = max_width
        self.offset = 0  # pixels from the top, set only when the user scrolls
        self.canvas = tk.Canvas(self, bg=C["bg"], highlightthickness=0, bd=0)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self._scrollbar)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=C["bg"], pady=28)
        self.window = self.canvas.create_window(0, 0, window=self.body, anchor="n")
        self.body.bind("<Configure>", lambda _e: self._update_region())
        self.canvas.bind("<Configure>", self._resize)

    def _resize(self, event):
        self.canvas.itemconfigure(self.window, width=min(event.width - 48, self.max_width))
        self.canvas.coords(self.window, event.width / 2, 0)
        self._update_region()

    def _update_region(self):
        visible = self.canvas.winfo_height()
        height = max(self.body.winfo_reqheight(), visible)
        self.canvas.configure(scrollregion=(0, 0, self.canvas.winfo_width(), height))
        top = min(self.offset, max(height - visible, 0))
        self.canvas.yview_moveto(top / height if height else 0)

    def _remember(self):
        self.offset = max(self.canvas.canvasy(0), 0)

    def _scrollbar(self, *args):
        self.canvas.yview(*args)
        self._remember()

    def scroll(self, event):
        if self.body.winfo_reqheight() > self.canvas.winfo_height():
            self.canvas.yview_scroll(int(-event.delta / 120) or (-1 if event.delta > 0 else 1),
                                     "units")
            self._remember()

    def to_top(self):
        self.offset = 0
        self.canvas.yview_moveto(0)


# ---------- the window ----------

class App(tk.Tk):
    def __init__(self, reports=()):
        super().__init__()
        self.reports = list(reports)  # analytics.REPORTS, given by main.py
        self.report_results = {}      # title -> last result shown in the Insight tab
        self.report_choices = {}      # title -> [(filter spec, StringVar)]
        self.report_figures = {}      # title -> matplotlib Figure shown
        self.coverage_state = {}      # filters/tab of the coverage report (coverage_view.py)
        self.title("BOQ Intelligence Platform - ประมาณราคา BOQ")
        self.geometry("1200x860")
        self.minsize(900, 600)
        self.configure(bg=C["bg"])
        self._setup_fonts()
        self.stores = []           # store names with retail prices
        self.estimate_stores = set()  # stores whose every price is an estimate
        self.info = {}             # what the price data covers
        self.batches = []
        self.batch_id = None       # the list being edited
        self.lines = []            # boq_pricing.priced_lines of that batch
        self.open_line = None      # line_id shown expanded
        self.filter = "all"
        self.method = "search"
        self.tab = "input"
        self.removed = None        # last deleted line, for undo
        self.toast_text = ""
        self.show_all_pairs = False
        self._search_job = None
        self.search_limit = SEARCH_LIMIT
        self._build_header()
        self.pages = {"input": ScrollPage(self), "insight": ScrollPage(self),
                      "reports": ScrollPage(self)}
        self._build_input_page(self.pages["input"].body)
        self.insight_body = self.pages["insight"].body
        self.reports_body = self.pages["reports"].body
        self.bind_all("<MouseWheel>", lambda e: self.pages[self.tab].scroll(e))
        self.show_tab("input")

    # ---------- layout ----------

    def _setup_fonts(self):
        available = set(tkfont.families(self))
        family = next((f for f in THAI_FONTS if f in available), "TkDefaultFont")
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            tkfont.nametofont(name).configure(family=family, size=11)
        sizes = {"small": (10, "normal"), "base": (11, "normal"), "bold": (11, "bold"),
                 "big": (13, "normal"), "big_bold": (13, "bold"), "h2": (15, "bold"),
                 "h1": (21, "bold"), "num": (19, "bold"), "huge": (22, "bold"),
                 "brand": (14, "bold"), "tab": (12, "normal"), "tab_on": (12, "bold")}
        for key, (size, weight) in sizes.items():
            FONT[key] = tkfont.Font(self, family=family, size=size, weight=weight)
        style = ttk.Style(self)
        style.configure("TCombobox", padding=4)

    def _build_header(self):
        tk.Frame(self, bg=C["orange"], height=3).pack(fill="x")
        bar_frame = tk.Frame(self, bg=C["card"], padx=24, pady=10)
        bar_frame.pack(fill="x")
        tk.Frame(self, bg=C["border"], height=1).pack(fill="x")

        logo = tk.Canvas(bar_frame, width=30, height=30, bg=C["card"], highlightthickness=0)
        logo.create_rectangle(2, 2, 28, 28, fill=C["navy"], outline=C["navy"])
        logo.create_polygon(7, 15, 15, 8, 23, 15, fill=C["orange"], outline="")
        logo.create_rectangle(9, 15, 21, 23, fill="#FFFFFF", outline="")
        logo.create_rectangle(13, 18, 17, 23, fill=C["navy"], outline="")
        logo.pack(side="left")
        label(bar_frame, "  BOQ Intelligence", "brand").pack(side="left")

        tabs = tk.Frame(bar_frame, bg=C["card"])
        tabs.pack(side="right")
        self.tab_buttons = {}
        for key, text in (("input", "กรอกข้อมูล"), ("insight", "ผลวิเคราะห์"),
                          ("reports", "Insight")):
            button = Btn(tabs, text, lambda k=key: self.show_tab(k), "tab_off",
                         font=FONT["tab"], padx=18, pady=6)
            button.pack(side="left", padx=(4, 0))
            self.tab_buttons[key] = button

        self.user_var = tk.StringVar(value=getpass.getuser())
        tk.Entry(bar_frame, textvariable=self.user_var, width=14, font=FONT["base"],
                 relief="flat", highlightthickness=1, highlightbackground=C["input"],
                 highlightcolor=C["navy"]).pack(side="right", padx=(6, 28), ipady=3)
        label(bar_frame, "ผู้บันทึก", "base", "muted").pack(side="right")

    def _build_input_page(self, body):
        head = tk.Frame(body, bg=C["bg"])
        head.pack(fill="x", pady=(0, 14))
        titles = tk.Frame(head, bg=C["bg"])
        titles.pack(side="left", fill="x", expand=True)
        label(titles, "ประมาณราคา BOQ", "h1", bg="bg").pack(anchor="w")
        label(titles, "เพิ่มวัสดุที่ต้องใช้ แล้วระบบจะหาราคาที่ถูกที่สุดให้", "big", "muted",
              "bg").pack(anchor="w")
        Btn(head, "ดูผลวิเคราะห์  →", lambda: self.show_tab("insight"), "primary",
            font=FONT["big_bold"], padx=22, pady=9).pack(side="right", anchor="s")

        self._build_project_row(body)
        self._build_add_card(body)
        self._build_list_card(body)

        self.status_label = label(body, "", "base", "muted", "bg")
        self.status_label.pack(anchor="w")

    def _build_project_row(self, body):
        row = tk.Frame(body, bg=C["bg"])
        row.pack(fill="x", pady=(0, 16))
        label(row, "โครงการ", "bold", bg="bg").pack(side="left")
        self.batch_var = tk.StringVar()
        self.batch_combo = ttk.Combobox(row, textvariable=self.batch_var, state="readonly",
                                        width=34, font=FONT["base"])
        self.batch_combo.pack(side="left", padx=(8, 8))
        self.batch_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_batch_chosen())
        for text, command in (("+ โครงการใหม่", self.new_batch), ("เปลี่ยนชื่อ", self.rename_batch),
                              ("ลบโครงการ", self.delete_batch)):
            Btn(row, text, command, "outline", font=FONT["base"], padx=10, pady=3).pack(
                side="left", padx=(0, 6))
        self.confirm_button = Btn(row, "ยืนยันรายการ", self.toggle_confirm, "outline",
                                  font=FONT["base"], padx=10, pady=3)
        self.confirm_button.pack(side="right")
        self.batch_status = label(row, "", "base", "muted", "bg")
        self.batch_status.pack(side="right", padx=(0, 10))

    def _build_add_card(self, body):
        box = card(body)
        head = tk.Frame(box, bg=C["card"])
        head.pack(fill="x")
        step_badge(head, "1").pack(side="left")
        label(head, "  เพิ่มวัสดุ", "h2").pack(side="left")

        segment = tk.Frame(box, bg=C["seg"], padx=4, pady=4)
        segment.pack(anchor="w", pady=(16, 16))
        self.method_buttons = {}
        for key, text in (("search", "ค้นหาทีละรายการ"), ("csv", "อัปโหลดไฟล์ Excel / CSV")):
            button = Btn(segment, text, lambda k=key: self.set_method(k), "seg_off",
                         font=FONT["base"], padx=16, pady=5)
            button.pack(side="left", padx=(0, 4))
            self.method_buttons[key] = button

        # search
        self.search_panel = tk.Frame(box, bg=C["card"])
        hint = tk.Frame(self.search_panel, bg=C["card"])
        hint.pack(fill="x")
        label(hint, "ชื่อวัสดุ", "bold").pack(side="left")
        label(hint, "   เช่น ปูนกาว, เหล็ก, ท่อ PVC", "base", "muted").pack(side="left")
        self.query_var = tk.StringVar()
        self.query_var.trace_add("write", lambda *_: self._schedule_search(new_text=True))
        self.search_entry = tk.Entry(self.search_panel, textvariable=self.query_var,
                                     font=FONT["big"], relief="flat", highlightthickness=1,
                                     highlightbackground=C["input"], highlightcolor=C["navy"],
                                     fg=C["text"], bg=C["card"], insertbackground=C["text"])
        self.search_entry.pack(fill="x", pady=(6, 10), ipady=8)
        self.search_entry.bind("<Return>", lambda _e: self.search())
        self.hits_frame = tk.Frame(self.search_panel, bg=C["card"])
        self.hits_frame.pack(fill="x")

        # csv
        self.csv_panel = tk.Frame(box, bg=C["card"])
        drop = tk.Canvas(self.csv_panel, height=120, bg=C["soft2"], highlightthickness=0,
                         cursor="hand2")
        drop.pack(fill="x")

        def draw(event=None):
            drop.delete("all")
            width = drop.winfo_width()
            drop.create_rectangle(2, 2, width - 3, 117, outline="#B8C2D0", dash=(6, 4), width=1.5)
            drop.create_text(width / 2, 42, text="⇪", font=FONT["h1"], fill=C["orange"])
            drop.create_text(width / 2, 74, text="คลิกเพื่อเลือกไฟล์ Excel (.xlsx) หรือ CSV",
                             font=FONT["big_bold"],
                             fill=C["text"])
            drop.create_text(width / 2, 98, font=FONT["base"], fill=C["muted"],
                             text="คอลัมน์ที่ต้องมี: item_name, unit, quantity · ไม่บังคับ: "
                                  "unit_price, commodity_code, note")
        drop.bind("<Configure>", draw)
        drop.bind("<Button-1>", lambda _e: self.import_csv())
        csv_row = tk.Frame(self.csv_panel, bg=C["card"])
        csv_row.pack(fill="x", pady=(10, 0))
        para(csv_row, "ไฟล์ 1 ไฟล์ = โครงการใหม่ 1 โครงการ · ใช้หัวตารางตามไฟล์แม่แบบ "
                      "(templates/boq_input_template.xlsx หรือ .csv)").pack(
            side="left", fill="x", expand=True)
        Btn(csv_row, "บันทึกไฟล์แม่แบบ", self.save_template, "outline",
            font=FONT["base"], padx=12, pady=4).pack(side="right")

    def _build_list_card(self, body):
        box = card(body)
        head = tk.Frame(box, bg=C["card"])
        head.pack(fill="x")
        step_badge(head, "2").pack(side="left")
        label(head, "  รายการของคุณ", "h2").pack(side="left")
        self.filter_frame = tk.Frame(head, bg=C["card"])
        self.filter_frame.pack(side="right")

        self.toast_frame = tk.Frame(box, bg=C["teal_bg"], padx=14, pady=6)
        self.rows_frame = tk.Frame(box, bg=C["card"])
        self.rows_frame.pack(fill="x", pady=(16, 0))

        total_row = tk.Frame(box, bg=C["card"])
        total_row.pack(fill="x", pady=(12, 0))
        self.total_caption = label(total_row, "", "big", "muted")
        self.total_caption.pack(side="left", anchor="s")
        self.total_value = label(total_row, "", "huge")
        self.total_value.pack(side="right")
        self.list_note = para(box, "", "base")
        self.list_note.pack(fill="x", pady=(8, 0))

    # ---------- helpers ----------

    def run(self, action, success=None):
        """Run a database action; show input problems as warnings, other errors as errors."""
        try:
            result = action()
        except ValueError as error:
            messagebox.showwarning("ตรวจสอบข้อมูล", str(error), parent=self)
            return None
        except Exception as error:
            log.exception("GUI action failed")
            messagebox.showerror("เกิดข้อผิดพลาด", f"{error}\n\n(รายละเอียดใน logs/app.log)",
                                 parent=self)
            return None
        if success:
            success(result)
        return True if result is None else result

    def _batch(self):
        return next((b for b in self.batches if b["batch_id"] == self.batch_id), None)

    def _ensure_batch(self):
        """The list to add to; creates one the first time."""
        if self.batch_id is not None:
            return self.batch_id
        name = f"โครงการ {datetime.date.today():%d/%m/%Y}"
        batch_id = self.run(lambda: boq_store.create_batch(name, self.user_var.get()))
        if batch_id is True or batch_id is None:
            return None
        self.load(select=batch_id)
        return batch_id

    def _toast(self, text, undo=False):
        self.toast_text = text
        if not undo:
            self.removed = None
        self._render_toast()

    def close_toast(self):
        self.toast_text, self.removed = "", None
        self._render_toast()

    # ---------- data ----------

    def load(self, select=None):
        """Read batches and the selected list from the database, then redraw."""
        if not self.stores:
            self.stores = self.run(boq_pricing.stores) or []
            self.estimate_stores = self.run(boq_pricing.estimate_stores) or set()
            self.info = self.run(boq_pricing.source_info) or {}
        batches = self.run(boq_store.list_batches)
        if batches is None or batches is True:
            batches = []
        self.batches = batches
        target = select if select is not None else self.batch_id
        ids = [b["batch_id"] for b in batches]
        self.batch_id = target if target in ids else (ids[0] if ids else None)
        self.batch_combo.configure(values=[self._batch_text(b) for b in batches])
        current = self._batch()
        self.batch_var.set(self._batch_text(current) if current else "")
        self.reload_lines()

    def reload_lines(self):
        lines = []
        if self.batch_id is not None:
            result = self.run(lambda: boq_pricing.priced_lines(self.batch_id, self.stores))
            lines = result if isinstance(result, list) else []
        self.lines = lines
        self.render_input()
        if self.tab == "insight":
            self.render_insight()

    @staticmethod
    def _batch_text(batch):
        name = batch["project_name"] or "ไม่มีชื่อ"
        return f"{name}   (#{batch['batch_id']} · {batch['line_count']} รายการ)"

    # ---------- tabs ----------

    def show_tab(self, key):
        self.tab = key
        for name, page in self.pages.items():
            page.pack_forget()
        for name, button in self.tab_buttons.items():
            button.set_kind("tab_on" if name == key else "tab_off")
            button.button.configure(font=FONT["tab_on" if name == key else "tab"])
        self.pages[key].pack(fill="both", expand=True)
        self.pages[key].to_top()
        if key == "insight":
            self.render_insight()
        elif key == "reports":
            self.render_reports()

    def set_method(self, key):
        self.method = key
        for name, button in self.method_buttons.items():
            button.set_kind("seg_on" if name == key else "seg_off")
            button.button.configure(font=FONT["bold" if name == key else "base"])
        self.search_panel.pack_forget()
        self.csv_panel.pack_forget()
        (self.search_panel if key == "search" else self.csv_panel).pack(fill="x")
        if key == "search":
            self.search_entry.focus_set()

    # ---------- projects (batches) ----------

    def _on_batch_chosen(self):
        index = self.batch_combo.current()
        if 0 <= index < len(self.batches):
            self.batch_id = self.batches[index]["batch_id"]
            self.open_line, self.removed, self.toast_text = None, None, ""
            self.reload_lines()

    def new_batch(self):
        name = simpledialog.askstring("โครงการใหม่", "ชื่อโครงการ:", parent=self)
        if name is None:
            return
        self.run(lambda: boq_store.create_batch(name, self.user_var.get()),
                 lambda batch_id: (self.load(select=batch_id), self._toast("สร้างโครงการใหม่แล้ว")))

    def rename_batch(self):
        batch = self._batch()
        if batch is None:
            return
        name = simpledialog.askstring("เปลี่ยนชื่อโครงการ", "ชื่อโครงการ:",
                                      initialvalue=batch["project_name"] or "", parent=self)
        if name is not None:
            self.run(lambda: boq_store.rename_batch(batch["batch_id"], name),
                     lambda _r: self.load())

    def delete_batch(self):
        batch = self._batch()
        if batch is None:
            return
        if messagebox.askyesno("ลบโครงการ",
                               f"ลบโครงการ \"{batch['project_name'] or '-'}\" และรายการทั้งหมด "
                               f"{batch['line_count']} รายการ?", icon="warning", parent=self):
            self.run(lambda: boq_store.delete_batch(batch["batch_id"]),
                     lambda _r: (self.load(select=-1), self._toast("ลบโครงการแล้ว")))

    def toggle_confirm(self):
        batch = self._batch()
        if batch is None:
            return
        if batch["status"] == "confirmed":
            new_status, question = "draft", "ยกเลิกการยืนยัน เพื่อแก้ไขรายการได้อีกครั้ง?"
        else:
            new_status, question = "confirmed", "ยืนยันรายการนี้? หลังยืนยันจะแก้ไขรายการไม่ได้"
        if messagebox.askyesno("ยืนยันรายการ", question, parent=self):
            self.run(lambda: boq_store.set_status(batch["batch_id"], new_status),
                     lambda _r: self.load())

    def import_csv(self):
        path = filedialog.askopenfilename(
            parent=self, title="เลือกไฟล์ Excel หรือ CSV",
            filetypes=(("Excel หรือ CSV", "*.xlsx *.xlsm *.csv"), ("Excel", "*.xlsx *.xlsm"),
                       ("CSV", "*.csv"), ("ทุกไฟล์", "*.*")))
        if not path:
            return
        result = self.run(lambda: boq_store.import_file(path, self.user_var.get()))
        if not isinstance(result, tuple):
            return
        batch_id, saved, errors = result
        lines = self.run(lambda: boq_store.list_lines(batch_id)) or []
        linked = sum(1 for line in lines if line["product_id"] is not None)
        message = f"บันทึก {saved} รายการ เป็นโครงการใหม่ · พบราคา {linked} รายการ"
        if linked < saved:
            message += f" · อีก {saved - linked} รายการคลิกเพื่อเลือกสินค้าที่ใกล้เคียง"
        if errors:
            shown = "\n".join(f"แถว {row}: {text}" for row, text in errors[:15])
            more = f"\n... และอีก {len(errors) - 15} แถว" if len(errors) > 15 else ""
            messagebox.showwarning("อัปโหลดไฟล์",
                                   f"{message}\nไม่ได้บันทึก {len(errors)} แถว:\n{shown}{more}",
                                   parent=self)
        self.load(select=batch_id)
        self._toast(message)

    def save_template(self):
        path = filedialog.asksaveasfilename(parent=self, title="บันทึกไฟล์แม่แบบ",
                                            defaultextension=".xlsx",
                                            initialfile="boq_input_template.xlsx",
                                            filetypes=(("Excel", "*.xlsx"), ("CSV", "*.csv")))
        if path:
            self.run(lambda: boq_store.write_template(path),
                     lambda _r: self._toast("บันทึกไฟล์แม่แบบแล้ว"))

    # ---------- search ----------

    def _schedule_search(self, new_text=False):
        if new_text:
            self.search_limit = SEARCH_LIMIT
        if self._search_job:
            self.after_cancel(self._search_job)
        self._search_job = self.after(250, self.search)

    def search(self):
        self._search_job = None
        text = self.query_var.get().strip()
        result = None
        if text:
            found = self.run(lambda: boq_pricing.find_products(text, self.search_limit))
            if isinstance(found, dict):
                result = found
        self.render_hits(text, result)

    def show_more_hits(self):
        self.search_limit += SEARCH_LIMIT
        self.search()

    def _in_list(self, product):
        if product["source"] == "RETAIL" and product["item_id"]:
            return any(l["source"] == "RETAIL" and l["item_id"] == product["item_id"]
                       for l in self.lines)
        return any(l["product_id"] == product["product_id"] for l in self.lines)

    def store_title(self, store):
        """Store name, marked when all its prices are estimates."""
        if store in self.estimate_stores:
            return f"{store} ({boq_pricing.ESTIMATE_LABEL})"
        return store

    def render_hits(self, text, result):
        clear(self.hits_frame)
        self._last_hits = (text, result)
        rows = result["rows"] if result else []
        if not text or not rows:
            message = ("พิมพ์ชื่อวัสดุเพื่อค้นหาราคา" if not text else
                       f"ไม่พบ \"{text}\" ลองใช้คำที่สั้นลง เช่น ปูน หรือ เหล็ก")
            box = tk.Frame(self.hits_frame, bg=C["soft"], padx=16, pady=12)
            box.pack(fill="x")
            label(box, message, "base", "muted", "soft").pack(anchor="w")
            return
        count_text = (f"พบ {result['total']:,} รายการ (ราคาร้านค้า {result['store_count']:,}"
                      f" · ราคากลาง สนค. {result['tpso_count']:,}) · แสดง {len(rows):,} รายการแรก")
        if result["synonyms"]:
            count_text += " · รวมคำที่มีความหมายเดียวกัน: " + ", ".join(result["synonyms"][:4])
        para(self.hits_frame, count_text, "small", "muted").pack(fill="x", pady=(0, 6))
        outer = tk.Frame(self.hits_frame, bg=C["border"])
        outer.pack(fill="x")
        inner = tk.Frame(outer, bg=C["card"], padx=6, pady=6)
        inner.pack(fill="x", padx=1, pady=1)
        for index, product in enumerate(rows):
            if index:
                tk.Frame(inner, bg=C["line"], height=1).pack(fill="x", padx=8)
            row = tk.Frame(inner, bg=C["card"], padx=10, pady=8)
            row.pack(fill="x")
            row.columnconfigure(0, weight=1)
            names = tk.Frame(row, bg=C["card"])
            names.grid(row=0, column=0, sticky="we")
            para(names, product["product_name"], "bold", "text").pack(fill="x")
            if product["source"] == "TPSO":
                source = "ราคากลาง สนค. (ก่อน VAT)"
            else:
                source = product["store_name"]
                if product.get("price_basis") == boq_pricing.ESTIMATE_BASIS:
                    source += f" · {boq_pricing.ESTIMATE_LABEL}"
            label(names, f"{source} · ต่อ{product['unit']}", "small", "muted").pack(anchor="w")
            label(row, baht(product["price"]), "big_bold").grid(row=0, column=1, padx=16)
            has = self._in_list(product)
            button = Btn(row, "✓ อยู่ในรายการ" if has else "เพิ่ม",
                         lambda p=product: self.add_product(p), "done" if has else "accent",
                         font=FONT["bold"], padx=16, pady=5)
            button.set_kind("done" if has else "accent", enabled=not has)
            button.grid(row=0, column=2)
        more = min(SEARCH_LIMIT, result["total"] - len(rows))
        if more > 0:
            Btn(self.hits_frame, f"แสดงเพิ่มอีก {more} รายการ", self.show_more_hits, "outline",
                font=FONT["base"], padx=14, pady=4).pack(anchor="w", pady=(8, 0))

    def _refresh_hits(self):
        if getattr(self, "_last_hits", None):
            self.render_hits(*self._last_hits)

    # ---------- list actions ----------

    def add_product(self, product):
        if self._in_list(product):
            return
        batch_id = self._ensure_batch()
        if batch_id is None:
            return
        name = product["product_name"][:255]
        line_id = self.run(lambda: boq_store.add_line(batch_id, name, product["unit"], 1,
                                                      product_id=product["product_id"],
                                                      link_method="search"))
        if line_id is None or line_id is True:
            return
        self.open_line, self.filter = line_id, "all"
        self.clear_search()
        self._toast(f"เพิ่ม \"{name}\" แล้ว · แก้จำนวนได้ในรายการด้านล่าง")
        self.load()

    def clear_search(self):
        """Empty the search box and close its result list (after a product is added)."""
        self.query_var.set("")  # also schedules a search of "", drawn as the empty hint
        if self._search_job:
            self.after_cancel(self._search_job)
            self._search_job = None
        self.search_limit = SEARCH_LIMIT
        self.render_hits("", None)  # the new line opens with its quantity box focused

    def save_quantity(self, line, text):
        if text.strip() == number(line["quantity"]):
            return
        self.run(lambda: boq_store.update_line(line["line_id"], line["item_name"], line["unit"],
                                               text, line["unit_price"], line["product_id"],
                                               line["note"]),
                 lambda _r: (self._toast(f"บันทึกจำนวน \"{line['item_name']}\" แล้ว"),
                             self.load()))

    def use_similar(self, line, item):
        """Link the line to a similar product (store or TPSO) after the user confirms it."""
        uses = (f"ระบบจะใช้ราคากลาง สนค. + VAT ของสินค้านี้" if item.get("source") == "TPSO"
                else f"ระบบจะใช้ราคาของทุกร้านที่ขายสินค้านี้ ({item['store_count']} ร้าน)")
        question = (f"ใช้ \"{item['name']}\" เทียบราคาแทน \"{line['item_name']}\" ?\n\n"
                    f"{uses} ชื่อ หน่วย และจำนวนของรายการยังเหมือนเดิม")
        if line["product_id"] is not None:
            question += "\nรายการนี้ผูกกับสินค้าอื่นอยู่ (เช่นรหัส สนค.) จะเปลี่ยนเป็นสินค้านี้แทน"
        if not messagebox.askyesno("ใช้สินค้านี้เทียบราคา", question, parent=self):
            return
        self.run(lambda: boq_store.link_product(line["line_id"], item["product_id"],
                                                "suggestion"),
                 lambda _r: (self._toast(f"เทียบ \"{line['item_name']}\" กับ "
                                         f"\"{item['name']}\" แล้ว"), self.load()))

    def delete_line(self, line):
        def done(_result):
            self.removed = {"batch_id": self.batch_id, "item_name": line["item_name"],
                            "unit": line["unit"], "quantity": line["quantity"],
                            "unit_price": line["unit_price"], "product_id": line["product_id"],
                            "note": line["note"], "link_method": line.get("link_method")}
            if self.open_line == line["line_id"]:
                self.open_line = None
            self._toast(f"ลบ \"{line['item_name']}\" ออกแล้ว", undo=True)
            self.load()
        self.run(lambda: boq_store.delete_line(line["line_id"]), done)

    def undo_delete(self):
        removed = self.removed
        if not removed:
            return
        values = dict(removed)
        batch_id = values.pop("batch_id")
        self.run(lambda: boq_store.add_line(batch_id, **values),
                 lambda line_id: (setattr(self, "open_line", line_id),
                                  self._toast("นำรายการกลับมาแล้ว"), self.load()))

    def toggle_line(self, line_id):
        self.open_line = None if self.open_line == line_id else line_id
        self.render_rows()

    def set_filter(self, key):
        self.filter = key
        self.render_rows()

    # ---------- drawing: input tab ----------

    def render_input(self):
        batch = self._batch()
        if batch:
            self.batch_status.configure(text="สถานะ: " + STATUS_TH.get(batch["status"],
                                                                         batch["status"]))
            self.confirm_button.button.configure(
                text="ยกเลิกยืนยัน" if batch["status"] == "confirmed" else "ยืนยันรายการ")
        else:
            self.batch_status.configure(text="ยังไม่มีโครงการ (สร้างให้อัตโนมัติเมื่อเพิ่มวัสดุ)")
        self.render_rows()
        self._render_toast()
        self._refresh_hits()
        info = self.info
        self.status_label.configure(
            text=f"●  เชื่อมต่อฐานข้อมูลแล้ว · ราคากลาง สนค. {info.get('tpso_count', 0):,} รายการ "
                 f"(เดือน {thai_period(info.get('tpso_period'))}) · ราคาร้านค้า "
                 f"{len(self.stores)} ร้าน", fg=C["teal"])

    def _render_toast(self):
        clear(self.toast_frame)
        if not self.toast_text:
            self.toast_frame.pack_forget()
            return
        self.toast_frame.pack(fill="x", pady=(16, 0), before=self.rows_frame)
        label(self.toast_frame, self.toast_text, "base", "teal_dark", "teal_bg").pack(
            side="left", fill="x", expand=True)
        Btn(self.toast_frame, "✕", self.close_toast, "toast_x", padx=10, pady=2).pack(side="right")
        if self.removed:
            Btn(self.toast_frame, "เลิกทำ", self.undo_delete, "teal", padx=14, pady=3).pack(
                side="right", padx=(0, 6))

    def _matches(self, line, key):
        return key == "all" or (key == "priced") == bool(line["best"])

    def render_rows(self):
        clear(self.filter_frame)
        for key, text in (("all", "ทั้งหมด"), ("priced", "มีราคา"), ("none", "ยังไม่มีราคา")):
            count = sum(1 for l in self.lines if self._matches(l, key))
            Btn(self.filter_frame, f"{text} {count}", lambda k=key: self.set_filter(k),
                "pill_on" if self.filter == key else "pill_off", font=FONT["base"],
                padx=12, pady=3).pack(side="left", padx=(6, 0))

        clear(self.rows_frame)
        rows = [l for l in self.lines if self._matches(l, self.filter)]
        if not rows:
            empty = tk.Frame(self.rows_frame, bg=C["soft2"], padx=16, pady=26)
            empty.pack(fill="x")
            text = ("ยังไม่มีรายการ — ค้นหาวัสดุด้านบนแล้วกด \"เพิ่ม\" หรืออัปโหลดไฟล์ Excel / CSV"
                    if not self.lines else "ไม่มีรายการในกลุ่มนี้")
            label(empty, text, "big", "muted", "soft2", anchor="center").pack(fill="x")
        else:
            tk.Frame(self.rows_frame, bg=C["line"], height=1).pack(fill="x")
            for line in rows:
                self._render_row(line)

        priced = [l for l in self.lines if l["best"]]
        total = sum((l["total"] for l in priced), 0)
        self.total_caption.configure(
            text=f"รวมทั้งหมด (มีราคา {len(priced)} จาก {len(self.lines)} รายการ)")
        self.total_value.configure(text=baht(total))
        retrieved = thai_date(self.info.get("retrieved"))
        self.list_note.set_text(
            f"ราคาร้านค้าเก็บเมื่อ {retrieved} รวม VAT แล้ว · ราคากลาง สนค. "
                 f"เดือน {thai_period(self.info.get('tpso_period'))} บวก VAT 7% · "
                 "ยังไม่รวมค่าขนส่ง")

    def _render_row(self, line):
        is_open = self.open_line == line["line_id"]
        best = line["best"]
        row = tk.Frame(self.rows_frame, bg=C["card"])
        row.pack(fill="x")
        top = tk.Frame(row, bg=C["card"], pady=12, cursor="hand2")
        top.pack(fill="x")
        top.columnconfigure(0, weight=1)

        names = tk.Frame(top, bg=C["card"], cursor="hand2")
        names.grid(row=0, column=0, sticky="we", padx=(8, 12))
        para(names, line["item_name"], "big_bold", "text", cursor="hand2").pack(fill="x")
        qty_text = f"{number(line['quantity'])} {line['unit']}"
        if best:
            qty_text += f" × {baht(best['price'])}"
        label(names, qty_text, "base", "muted", cursor="hand2").pack(anchor="w")

        if best is None:
            pill_text, pill_bg, pill_fg = "ยังไม่มีราคา", C["seg"], C["muted"]
        elif best["kind"] == "store":
            pill_text, pill_bg, pill_fg = f"ถูกสุดที่ {best['label']}", C["teal_bg"], C["teal"]
        elif best["kind"] == "tpso":
            pill_text, pill_bg, pill_fg = "ใช้ราคากลาง สนค.", C["teal_bg"], C["teal"]
        else:
            pill_text, pill_bg, pill_fg = "ใช้ราคาที่กรอก", C["seg"], C["text"]
        tk.Label(top, text=pill_text, font=FONT["small"], bg=pill_bg, fg=pill_fg, padx=10,
                 pady=1, cursor="hand2").grid(row=0, column=1, padx=(0, 16))
        label(top, baht(line["total"]), "big_bold", anchor="e", width=12,
              cursor="hand2").grid(row=0, column=2)
        label(top, "▴" if is_open else "▾", "big", "muted", cursor="hand2").grid(
            row=0, column=3, padx=(10, 6))
        Btn(top, "ลบ", lambda l=line: self.delete_line(l), "delete", font=FONT["base"],
            padx=10, pady=4).grid(row=0, column=4)

        clickable = [top, names] + [w for w in names.winfo_children()] + \
                    [w for w in top.winfo_children() if isinstance(w, tk.Label)]
        for widget in clickable:
            widget.bind("<Button-1>", lambda _e, i=line["line_id"]: self.toggle_line(i))

        if is_open:
            self._render_detail(row, line)
        tk.Frame(row, bg=C["line"], height=1).pack(fill="x")

    def _render_detail(self, row, line):
        detail = tk.Frame(row, bg=C["card"], padx=8)
        detail.pack(fill="x", pady=(0, 14))
        qty_row = tk.Frame(detail, bg=C["card"])
        qty_row.pack(fill="x", pady=(0, 10))
        label(qty_row, "จำนวน", "bold").pack(side="left")
        qty_var = tk.StringVar(value=number(line["quantity"]))
        entry = tk.Entry(qty_row, textvariable=qty_var, width=10, font=FONT["big"], justify="right",
                         relief="flat", highlightthickness=1, highlightbackground=C["input"],
                         highlightcolor=C["navy"])
        entry.pack(side="left", padx=(10, 8), ipady=5)
        entry.bind("<Return>", lambda _e: self.save_quantity(line, qty_var.get()))
        label(qty_row, line["unit"], "base", "muted").pack(side="left")
        Btn(qty_row, "บันทึกจำนวน", lambda: self.save_quantity(line, qty_var.get()), "navy",
            font=FONT["base"], padx=12, pady=3).pack(side="left", padx=(14, 0))
        label(qty_row, "  (หรือกด Enter)", "small", "muted").pack(side="left")
        if self.open_line == line["line_id"]:
            self.after_idle(lambda: entry.winfo_exists() and (entry.focus_set(),
                                                              entry.select_range(0, "end")))

        best = line["best"]
        has_store_data = any(s["price"] is not None or s["status"] != "ไม่มีข้อมูลจากร้านนี้"
                             for s in line["stores"])
        boxes = []
        if line["product_id"] is None and not best:
            boxes.append(("รายการนี้ยังไม่ได้ผูกกับสินค้า",
                          "ค้นหาวัสดุในช่องด้านบนแล้วกด \"เพิ่ม\" เพื่อดูราคาจากร้านค้า", "—", False))
        elif has_store_data:
            for store in line["stores"]:
                has = store["price"] is not None
                note = store["note"] if has else (store["status"] + (
                    f" · {store['note']}" if store["note"] else ""))
                if has and store.get("converted"):
                    original_price, original_unit = store["original"]
                    note = (conversion_text(original_price, original_unit, store["converted"],
                                            store.get("assumed")) + (f" · {note}" if note else ""))
                title = store["store"] + (f" · {boq_pricing.ESTIMATE_LABEL}"
                                          if store.get("estimate") else "")
                boxes.append((title, note,
                              f"{baht(store['price'])} / {line['unit']}" if has else "—",
                              bool(best and best["kind"] == "store"
                                   and best["label"] == store["store"])))
        if best and best["kind"] == "tpso":
            note = "ยังไม่มีราคาร้านค้าสำหรับสินค้านี้"
            if best.get("converted"):
                note = (conversion_text(line["tpso"]["price_vat"], line["tpso"]["unit"],
                                        best["converted"], best.get("assumed")) + " · " + note)
            boxes.append(("ราคากลาง สนค. รวม VAT 7%", note,
                          f"{baht(best['price'])} / {line['unit']}", True))
        elif best and best["kind"] == "typed":
            boxes.append(("ราคาที่กรอก", "ราคาต่อหน่วยจากไฟล์ที่อัปโหลด หรือที่กรอกไว้",
                          f"{baht(best['price'])} / {line['unit']}", True))
        for title, note, price, is_best in boxes:
            box = tk.Frame(detail, bg=C["soft"], padx=16, pady=10)
            box.pack(fill="x", pady=(0, 6))
            box.columnconfigure(0, weight=1)
            texts = tk.Frame(box, bg=C["soft"])
            texts.grid(row=0, column=0, sticky="we")
            label(texts, title, "bold", bg="soft").pack(anchor="w")
            if note:
                para(texts, note, "small", "muted", "soft").pack(fill="x")
            label(box, price, "big_bold", "teal" if is_best else "text", "soft").grid(
                row=0, column=1, padx=(16, 0))

        tpso = line["tpso"]
        if best and best["kind"] == "tpso":
            text = "ราคากลางเป็นราคาเงินสด ไม่รวมค่าขนส่ง"
        elif tpso is None:
            text = "ไม่มีราคากลาง สนค. สำหรับรายการนี้"
        else:
            text = f"ราคากลาง สนค. รวม VAT: {baht(tpso['price_vat'])} / {tpso['unit']}"
            if tpso.get("line_price") is not None and tpso.get("converted"):
                text += (f" = {baht(tpso['line_price'])} / {line['unit']} ({tpso['converted']}"
                         f"{' · ตรวจสอบเอง' if tpso.get('assumed') else ''})")
            elif tpso.get("line_price") is None:
                text += f" (แปลงเป็น{line['unit']}ไม่ได้)"
            text += f" · {tpso['name']}"
        para(detail, text, "small", "muted").pack(fill="x", pady=(4, 0))
        if line["store_count_priced"] == 0:
            self._render_similar(detail, line)

    def _render_similar(self, detail, line):
        """Products (stores and TPSO) with a similar product_name; linked only on click."""
        found = self.run(lambda: boq_pricing.similar_products(
            line["item_name"], line["unit"], line["note"]))
        if not isinstance(found, list):
            found = []
        box = tk.Frame(detail, bg=C["card"], highlightthickness=1,
                       highlightbackground=C["border"], padx=14, pady=10)
        box.pack(fill="x", pady=(10, 0))
        label(box, f"สินค้าที่ชื่อใกล้เคียง จากร้านค้าและราคากลาง สนค. (ราคาแปลงเป็นหน่วย"
                   f"{line['unit']}ของรายการ)", "bold").pack(anchor="w")
        if not found:
            para(box, "ไม่พบสินค้าที่ชื่อใกล้เคียงในฐานข้อมูล (เช่น ค่าแรง) กรอกราคาต่อหน่วยเองได้",
                 "small").pack(fill="x", pady=(2, 0))
            return
        para(box, "ตรวจให้แน่ใจว่าเป็นสินค้าเดียวกันก่อนกด \"ใช้สินค้านี้เทียบ\" สินค้าร้านค้า"
                  "จะเทียบราคาทุกร้านที่ขาย ส่วนราคากลาง สนค. ใช้ราคากลางบวก VAT 7%",
             "small").pack(fill="x", pady=(2, 6))
        for item in found:
            row = tk.Frame(box, bg=C["card"], pady=6)
            row.pack(fill="x")
            row.columnconfigure(0, weight=1)
            texts = tk.Frame(row, bg=C["card"])
            texts.grid(row=0, column=0, sticky="we")
            para(texts, item["name"], "bold", "text").pack(fill="x")
            if item.get("source") == "TPSO":
                info = f"ราคากลาง สนค. +VAT {baht(item['price'])} / {item['unit']}"
            else:
                info = (f"ร้านค้า · มีราคา {item['store_count']} ร้าน · เริ่ม "
                        f"{baht(item['min_price'])} / {item['unit']}")
            if not item["same_unit"]:
                if item["line_price"] is None:
                    info += f" (แปลงเป็น{line['unit']}ไม่ได้ จึงยังเทียบราคาไม่ได้)"
                else:
                    info += (f" = {baht(item['line_price'])} / {line['unit']}"
                             f" ({item['converted']}{' · ตรวจสอบเอง' if item['assumed'] else ''})")
            info += f" · ชื่อคล้ายกัน {item['score'] * 100:.0f}%"
            if item["estimate_only"]:
                info += f" · {boq_pricing.ESTIMATE_LABEL}"
            label(texts, info, "small", "muted").pack(anchor="w")
            Btn(row, "ใช้สินค้านี้เทียบ", lambda i=item: self.use_similar(line, i), "accent",
                font=FONT["bold"], padx=14, pady=4).grid(row=0, column=1, padx=(12, 0))

    # ---------- drawing: analysis tab ----------

    def render_insight(self):
        body = self.insight_body
        clear(body)
        batch = self._batch()
        lines = self.lines
        head = tk.Frame(body, bg=C["bg"])
        head.pack(fill="x", pady=(0, 20))
        titles = tk.Frame(head, bg=C["bg"])
        titles.pack(side="left", fill="x", expand=True)
        label(titles, "ผลวิเคราะห์", "h1", bg="bg").pack(anchor="w")
        name = (batch["project_name"] or "ไม่มีชื่อ") if batch else "-"
        label(titles, f"สรุปจากโครงการ \"{name}\" · {len(lines)} รายการ", "big", "muted",
              "bg").pack(anchor="w")
        Btn(head, "←  กลับไปแก้รายการ", lambda: self.show_tab("input"), "outline",
            font=FONT["big_bold"], padx=20, pady=8).pack(side="right", anchor="s")

        if not lines:
            box = card(body, padding=48)
            label(box, "ยังไม่มีรายการให้วิเคราะห์", "h2", anchor="center").pack(fill="x")
            label(box, "เพิ่มวัสดุในหน้ากรอกข้อมูลก่อน แล้วผลวิเคราะห์จะขึ้นที่นี่", "big", "muted",
                  anchor="center").pack(fill="x", pady=(6, 16))
            Btn(box, "ไปหน้ากรอกข้อมูล", lambda: self.show_tab("input"), "primary",
                font=FONT["big_bold"], padx=22, pady=8).pack()
            return

        summary = boq_pricing.summarize(lines, self.stores)
        self._render_summary(body, summary)
        self._render_compare(body, summary, lines)
        if summary["categories"]:
            self._render_categories(body, summary)
        para(body, f"ราคาร้านค้าเก็บเมื่อ {thai_date(self.info.get('retrieved'))} รวม VAT แล้ว · "
                   f"ราคากลาง สนค. เดือน {thai_period(self.info.get('tpso_period'))} · "
                   "ยังไม่รวมค่าขนส่ง", bg="bg").pack(fill="x")

    def _winner(self, summary):
        wins, multi = summary["wins"], summary["multi"]
        if not multi:
            return "—", "ยังไม่มีรายการที่มีราคามากกว่าหนึ่งร้าน"
        order = sorted(self.stores, key=lambda s: wins[s], reverse=True)
        if len(order) > 1 and wins[order[0]] == wins[order[1]]:
            return "เท่ากัน", (f"หลายร้านถูกที่สุดจำนวนรายการเท่ากัน "
                               f"({wins[order[0]]} จาก {multi} รายการ)")
        return order[0], f"ถูกที่สุด {wins[order[0]]} จาก {multi} รายการที่มีราคามากกว่าหนึ่งร้าน"

    def _render_summary(self, body, summary):
        box = card(body, padding=26)
        for column in range(3):
            box.columnconfigure(column, weight=1, uniform="summary")
        cells = []
        for column in range(3):
            cell = tk.Frame(box, bg=C["card"], padx=4 if column == 0 else 22)
            cell.grid(row=0, column=column, sticky="nsew")
            cells.append(cell)
            if column:
                tk.Frame(box, bg=C["line"], width=1).grid(row=0, column=column, sticky="nsw")

        label(cells[0], "ราคารวมโดยประมาณ", "big", "muted").pack(anchor="w")
        label(cells[0], baht(summary["total"]), "num").pack(anchor="w", pady=(2, 2))
        label(cells[0], "เลือกราคาที่ถูกที่สุดในแต่ละรายการ", "small", "muted").pack(anchor="w")

        label(cells[1], "มีราคาแล้ว", "big", "muted").pack(anchor="w")
        counts = tk.Frame(cells[1], bg=C["card"])
        counts.pack(anchor="w", pady=(2, 6))
        label(counts, str(summary["priced"]), "num").pack(side="left")
        label(counts, f"  จาก {summary['count']} รายการ", "big", "muted").pack(side="left",
                                                                                 anchor="s")
        fraction = summary["priced"] / summary["count"] if summary["count"] else 0
        bar(cells[1], fraction, C["teal"], height=8).pack(fill="x")

        winner, sub = self._winner(summary)
        label(cells[2], "ร้านที่ถูกกว่าบ่อยกว่า", "big", "muted").pack(anchor="w")
        label(cells[2], winner, "num").pack(anchor="w", pady=(2, 2))
        para(cells[2], sub, "small").pack(fill="x")

    def _render_compare(self, body, summary, lines):
        box = card(body)
        label(box, "เทียบราคาร้านค้า", "h2").pack(anchor="w")
        para(box, f"ราคาต่อหน่วยจากร้านค้า {len(self.stores)} ร้าน · ยอดรวมคิดจาก "
                  f"{summary['multi']} รายการที่มีราคามากกว่าหนึ่งร้าน", "base").pack(
            fill="x", pady=(2, 16))
        multi = summary["multi"]
        if multi:
            largest = max([s["total"] for s in summary["store_stats"]] + [1])
            for index, stat in enumerate(summary["store_stats"]):
                color = PALETTE[index % len(PALETTE)]
                top = tk.Frame(box, bg=C["card"])
                top.pack(fill="x")
                dot(top, color).pack(side="left", padx=(0, 8))
                label(top, self.store_title(stat["store"]), "bold").pack(side="left")
                label(top, f"  ·  มีราคา {stat['count']} จาก {multi} รายการ", "small",
                      "muted").pack(side="right")
                label(top, baht(stat["total"]), "bold").pack(side="right")
                bar(box, stat["total"] / largest, color, height=12).pack(fill="x", pady=(4, 12))

        complete = summary["complete_stores"]
        if not multi:
            save = "ยังไม่มีรายการที่มีราคามากกว่าหนึ่งร้าน จึงยังเทียบยอดรวมไม่ได้"
        elif len(complete) >= 2:
            diff = complete[1]["total"] - complete[0]["total"]
            save = ("ร้านที่มีราคาครบราคารวมเท่ากัน" if diff == 0 else
                    f"ซื้อที่{complete[0]['store']}ประหยัดกว่า{complete[1]['store']}ประมาณ "
                    f"{baht(diff)}" + (f" (ถูกที่สุดจาก {len(complete)} ร้านที่มีราคาครบ)"
                                       if len(complete) > 2 else ""))
        else:
            save = ("ร้านที่มีราคาครบทุกรายการยังมีไม่ถึงสองร้าน จึงยังสรุปยอดประหยัดไม่ได้ "
                    "ดูราคารายร้านในตารางด้านล่าง")
        note = tk.Frame(box, bg=C["teal_bg"], padx=16, pady=10)
        note.pack(fill="x", pady=(4, 16))
        para(note, save, "bold", "teal", "teal_bg").pack(fill="x")

        self._render_matrix(box, lines)

    def _render_matrix(self, box, lines):
        outer = tk.Frame(box, bg=C["line"])
        outer.pack(fill="x")
        table = tk.Frame(outer, bg=C["line"])
        table.pack(fill="x", padx=1, pady=1)
        table.columnconfigure(0, weight=2, minsize=220)
        for column in range(1, len(self.stores) + 1):
            table.columnconfigure(column, weight=1, minsize=130, uniform="store")

        head = tk.Frame(table, bg=C["soft2"], padx=14, pady=8)
        head.grid(row=0, column=0, sticky="nsew")
        label(head, "รายการ (ราคาต่อหน่วย)", "base", "muted", "soft2").pack(anchor="w")
        for column, store in enumerate(self.stores, start=1):
            cell = tk.Frame(table, bg=C["soft2"], padx=14, pady=8)
            cell.grid(row=0, column=column, sticky="nsew", padx=(1, 0))
            inner = tk.Frame(cell, bg=C["soft2"])
            inner.pack(anchor="e")
            dot(inner, PALETTE[(column - 1) % len(PALETTE)], "soft2").pack(side="left", padx=(0, 6))
            label(inner, store, "bold", bg="soft2").pack(side="left")
            if store in self.estimate_stores:
                label(cell, boq_pricing.ESTIMATE_LABEL, "small", "muted", "soft2",
                      anchor="e").pack(fill="x")

        shown = lines if self.show_all_pairs else lines[:5]
        for row_index, line in enumerate(shown, start=1):
            name = tk.Frame(table, bg=C["card"], padx=14, pady=8)
            name.grid(row=row_index, column=0, sticky="nsew", pady=(1, 0))
            para(name, line["item_name"], "base", "text").pack(fill="x")
            label(name, f"ต่อ{line['unit']}", "small", "muted").pack(anchor="w")
            can_highlight = line["store_count_priced"] >= 2
            for column, store in enumerate(line["stores"], start=1):
                cell = tk.Frame(table, bg=C["card"], padx=14, pady=8)
                cell.grid(row=row_index, column=column, sticky="nsew", padx=(1, 0), pady=(1, 0))
                if store["price"] is not None:
                    wins = (can_highlight and line["best"]["kind"] == "store"
                            and line["best"]["label"] == store["store"])
                    label(cell, baht(store["price"]), "bold" if wins else "base",
                          "teal" if wins else "text", anchor="e").pack(fill="x")
                    marks = [boq_pricing.ESTIMATE_LABEL] if store.get("estimate") else []
                    if store.get("converted"):
                        marks.append(f"แปลงจาก{store['original'][1]}")
                    if marks:
                        label(cell, " · ".join(marks), "small", "muted",
                              anchor="e").pack(fill="x")
                else:
                    label(cell, "—", "base", "none", anchor="e").pack(fill="x")
                    label(cell, store["status"] or "ไม่มีข้อมูล", "small", "muted",
                          anchor="e").pack(fill="x")

        footer = tk.Frame(box, bg=C["card"])
        footer.pack(fill="x", pady=(10, 0))
        if len(lines) > 5:
            Btn(footer, "แสดงน้อยลง" if self.show_all_pairs else f"ดูทั้ง {len(lines)} รายการ",
                self.toggle_pairs, "outline", font=FONT["base"], padx=14, pady=4).pack(
                side="left", padx=(0, 16))
        para(footer, "ตัวเลขสีเขียวคือร้านที่ถูกที่สุดในรายการนั้น · \"—\" คือร้านนั้นไม่มีราคา"
                     " · \"ราคาประมาณ\" มาจากไฟล์ Excel เดิม ยังไม่ได้ตรวจสอบกับร้าน",
             "small").pack(side="left", fill="x", expand=True)

    def toggle_pairs(self):
        self.show_all_pairs = not self.show_all_pairs
        self.render_insight()

    def _render_categories(self, body, summary):
        box = card(body)
        categories = summary["categories"]
        total = summary["total"] or 1
        label(box, "ค่าใช้จ่ายแยกตามหมวด", "h2").pack(anchor="w")
        if len(categories) > 1:
            (first, a), (second, b) = categories[0], categories[1]
            sub = f"{first} และ{second} รวมกัน {(a + b) / total * 100:.0f}% ของราคาทั้งหมด"
        else:
            sub = "หมวดเดียวทั้งหมด"
        para(box, sub, "base").pack(fill="x", pady=(2, 16))
        largest = categories[0][1] or 1
        for name, amount in categories:
            top = tk.Frame(box, bg=C["card"])
            top.pack(fill="x")
            label(top, name, "base").pack(side="left")
            label(top, f"  ·  {amount / total * 100:.0f}%", "base", "muted").pack(side="right")
            label(top, baht(amount, 0), "bold").pack(side="right")
            bar(box, amount / largest, C["cat"], height=10).pack(fill="x", pady=(4, 12))


    # ---------- drawing: Insight tab (analytics/ reports) ----------

    def render_reports(self):
        body = self.reports_body
        clear(body)
        head = tk.Frame(body, bg=C["bg"])
        head.pack(fill="x", pady=(0, 20))
        label(head, "Insight", "h1", bg="bg").pack(anchor="w")
        if not self.reports:
            box = card(body, padding=48)
            label(box, "ยังไม่มีรายงาน", "h2", anchor="center").pack(fill="x")
            para(box, "เพิ่มไฟล์รายงานในโฟลเดอร์ analytics/ แล้วลงทะเบียนใน REPORTS"
                      " (ดูตัวอย่างใน analytics/__init__.py)", "big", anchor="center").pack(
                fill="x", pady=(6, 0))
            return
        for report in self.reports:
            self._render_report(body, report)

    def _report_choices(self, report):
        """The filter drop-downs of a report: {key: StringVar}, made once per report."""
        title = report.get("title")
        if title not in self.report_choices:
            specs = self.run(lambda: analytics.report_filters(report))
            self.report_choices[title] = [
                (spec, tk.StringVar(self, value=spec["default"]))
                for spec in (specs if isinstance(specs, list) else [])]
        return self.report_choices[title]

    def _chosen(self, report):
        return {spec["key"]: var.get() for spec, var in self._report_choices(report)}

    def _render_report(self, body, report):
        if report.get("view") == "coverage":  # its own screen: coverage_view.py
            import coverage_view
            coverage_view.CoverageView(self, body, report)
            return
        if report.get("view") == "section":  # insight 1: insight_sections.py
            import insight_sections
            insight_sections.open_section(self, body, report)
            return
        box = card(body)
        top = tk.Frame(box, bg=C["card"])
        top.pack(fill="x")
        label(top, report.get("title", ""), "h2").pack(side="left", anchor="w")
        content = tk.Frame(box, bg=C["card"])
        if report.get("chart"):
            Btn(top, "บันทึกกราฟ PNG", lambda: self.export_chart(report), "outline",
                font=FONT["base"], padx=10, pady=3).pack(side="right", padx=(6, 0))
        Btn(top, "บันทึกเป็น CSV", lambda: self.export_report(report), "outline",
            font=FONT["base"], padx=10, pady=3).pack(side="right", padx=(6, 0))
        choices = self._report_choices(report)
        if choices:
            filter_row = tk.Frame(box, bg=C["card"])
            filter_row.pack(fill="x", pady=(10, 0))
            for spec, var in choices:
                label(filter_row, spec["label"], "small", "muted").pack(side="left", padx=(0, 4))
                widest = max(len(o) for o in spec["options"])
                drop = ttk.Combobox(filter_row, textvariable=var, values=spec["options"],
                                    state="readonly", width=min(widest + 2, 28))
                drop.pack(side="left", padx=(0, 14))
                drop.bind("<<ComboboxSelected>>",
                          lambda _e, r=report, c=content: self._show_report(r, c))
        content.pack(fill="x", pady=(12, 0))
        if report.get("title") in self.report_results:
            self._draw_report(content, report, self.report_results[report["title"]])
        else:  # shown straight away; the filters above run it again
            self._show_report(report, content)

    def _show_report(self, report, content):
        choices = self._chosen(report)
        result = self.run(lambda: analytics.run_report(report, choices))
        if isinstance(result, dict):
            self.report_results[report.get("title")] = result
            log.info("report run: %s %s (%d rows)", report.get("title"), choices,
                     len(result["rows"]))
            self._draw_report(content, report, result)

    def _draw_chart(self, content, report, result):
        """Draw the report's matplotlib chart inside the window (skipped without matplotlib)."""
        try:
            figure = analytics.draw_chart(report, result)
            if figure is None:
                return
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg  # noqa: F401
        except ImportError:
            para(content, "ติดตั้ง matplotlib เพื่อดูกราฟ: pip install -r requirements.txt",
                 "base", "muted").pack(fill="x", pady=(0, 8))
            return
        except Exception:
            log.exception("chart failed: %s", report.get("title"))
            para(content, "วาดกราฟไม่ได้ (ดูรายละเอียดใน logs/app.log)", "base",
                 "orange_text").pack(fill="x", pady=(0, 8))
            return
        self.report_figures[report.get("title")] = figure
        embed_figure(figure, content, fill="x", pady=(0, 10))

    def _draw_report(self, content, report, result):
        clear(content)
        self._draw_chart(content, report, result)
        if result["insight"]:
            label(content, "Insight", "bold").pack(anchor="w", pady=(0, 0))
            para(content, result["insight"], "base", "text").pack(fill="x")
        if result["note"]:
            label(content, "Note", "bold").pack(anchor="w", pady=(6, 0))
            para(content, result["note"], "base", "muted").pack(fill="x", pady=(0, 10))
        if result.get("items"):
            label(content, "วัสดุที่นับ", "bold").pack(anchor="w", pady=(0, 0))
            para(content, result["items"], "base", "muted").pack(fill="x", pady=(0, 10))
        if not report.get("table", True):  # the table can still be saved as CSV
            return
        columns = result["columns"]
        holder = tk.Frame(content, bg=C["card"])
        holder.pack(fill="x")
        tree = ttk.Treeview(holder, columns=[str(i) for i in range(len(columns))],
                            show="headings", height=min(max(len(result["rows"]), 1), 10))
        for i, name in enumerate(columns):
            tree.heading(str(i), text=name)
            tree.column(str(i), width=max(90, min(320, 960 // len(columns))), anchor="w")
        for row in result["rows"]:
            tree.insert("", "end", values=[self._cell(v) for v in row])
        scroll = ttk.Scrollbar(holder, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left", fill="x", expand=True)
        scroll.pack(side="right", fill="y")
        label(content, f"{len(result['rows']):,} แถว", "small", "muted").pack(anchor="w",
                                                                           pady=(4, 0))

    @staticmethod
    def _cell(value):
        if value is None:
            return "—"
        if isinstance(value, float) or type(value).__name__ == "Decimal":
            return f"{value:,.2f}"
        return value

    def export_report(self, report):
        result = self.report_results.get(report.get("title"))
        if result is None:
            result = self.run(lambda: analytics.run_report(report, self._chosen(report)))
            if not isinstance(result, dict):
                return
            self.report_results[report.get("title")] = result
        path = filedialog.asksaveasfilename(
            parent=self, title="บันทึกผลรายงานเป็น CSV", defaultextension=".csv",
            initialfile=f"{report.get('title', 'report')}.csv", filetypes=(("CSV", "*.csv"),))
        if not path:
            return

        def write():
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(result["columns"])
                writer.writerows(result["rows"])
            log.info("report exported: %s -> %s", report.get("title"), path)

        if self.run(write):
            messagebox.showinfo("บันทึกแล้ว", path, parent=self)


    def export_chart(self, report):
        """Save the chart shown for a report as a PNG picture (for slides)."""
        title = report.get("title", "report")
        if title not in self.report_results:
            messagebox.showinfo("ยังไม่มีกราฟ", "รายงานนี้ยังแสดงผลไม่ได้ ดูข้อความในหน้า Insight", parent=self)
            return
        path = filedialog.asksaveasfilename(
            parent=self, title="บันทึกกราฟเป็น PNG", defaultextension=".png",
            initialfile=f"{title}.png", filetypes=(("PNG", "*.png"),))
        if not path:
            return

        def write():  # drawn again at a higher resolution for slides
            figure = analytics.draw_chart(report, self.report_results[title])
            figure.savefig(path, dpi=200, facecolor="white")
            log.info("chart exported: %s -> %s", title, path)

        if self.run(write):
            messagebox.showinfo("บันทึกแล้ว", path, parent=self)


def open_window(reports=()):
    """Open the program window. Called by main.py after it has checked the database."""
    try:  # sharp text on Windows screens with scaling
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    app = App(reports)
    app.load()
    app.set_method("search")
    app.search()
    app.mainloop()


if __name__ == "__main__":  # the program starts from main.py; this just forwards there
    import main
    raise SystemExit(main.main())
