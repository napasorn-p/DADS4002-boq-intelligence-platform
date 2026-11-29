"""Insight reports, shown in the "Insight" tab of the program (python main.py).

Each team member writes at least one report (one insight each, see the course brief):

1. Make a new file in this folder, e.g. analytics/price_gap.py:

       from analytics.common import ALL, filter_sql, stores
       from db import query

       def filters():                       # optional: drop-downs above the chart
           return [{"key": "store", "label": "ร้าน", "options": [ALL] + stores()}]

       def run(store=ALL):                  # SQL does the analysis; filters go in WHERE
           where, params = filter_sql([("store_name", store)])
           rows = query("SELECT ... FROM material_prices_long WHERE 1 = 1" + where
                        + " GROUP BY ...", params)
           return {
               "columns": ["ร้าน", "จำนวนรายการ", "ราคาเฉลี่ย"],
               "rows": [(r["store_name"], r["n"], r["avg_price"]) for r in rows],
               "insight": "สิ่งที่พบจากตาราง (เขียนจากตัวเลขจริง)",
               "note": "อธิบายสั้น ๆ ว่ากราฟอ่านอย่างไร",
               "chart_data": rows,          # anything chart() needs
           }

       def chart(result, fig):              # optional: draw with matplotlib
           ax = fig.add_subplot(111)
           ax.bar(...)

2. Register it below by adding ONE line (edit only your own line):

       from analytics import price_gap
       REPORTS = [
           ...,
           {"title": "ชื่อรายงาน", "run": price_gap.run, "filters": price_gap.filters,
            "chart": price_gap.chart},
       ]

The insight and note text may be built from the query result (f-strings), so they stay
true when the data changes. Do the analysis in SQL; Python only formats and draws.
"""

from analytics import spec_spread, store_coverage, store_vs_tpso, unit_converted

REPORTS = [
    {"title": "1. ราคาร้านค้าเทียบราคากลาง สนค.", "run": store_vs_tpso.run,
     "filters": store_vs_tpso.filters, "chart": store_vs_tpso.chart},
    {"title": "2. ปูน เหล็ก อิฐ: เทียบหลังแปลงหน่วย", "run": unit_converted.run,
     "filters": unit_converted.filters, "chart": unit_converted.chart},
    {"title": "3. ร้านไหนมีของครบที่สุด", "run": store_coverage.run,
     "filters": store_coverage.filters, "chart": store_coverage.chart},
    {"title": "4. ส่วนต่างราคาระหว่างยี่ห้อ/รุ่น ขนาดเดียวกัน", "run": spec_spread.run,
     "filters": spec_spread.filters, "chart": spec_spread.chart},
]


def report_filters(report):
    """The drop-down filters of a report: list of {key, label, options, default}."""
    if not report.get("filters"):
        return []
    found = []
    for spec in report["filters"]():
        options = [str(o) for o in spec["options"]]
        default = str(spec.get("default", options[0]))
        found.append({"key": spec["key"], "label": spec.get("label", spec["key"]),
                      "options": options, "default": default if default in options else options[0]})
    return found


def run_report(report, choices=None):
    """Run one registered report with the chosen filters and check what it returns.

    Returns a dict with columns (list of str), rows (list of tuples, one value per
    column), insight (str), note (str) and chart_data (whatever the report gives its
    chart). Raises ValueError if the report breaks that shape, so its owner sees what
    to fix.
    """
    result = report["run"](**(choices or {}))
    title = report.get("title", "?")
    if not isinstance(result, dict):
        raise ValueError(f"รายงาน '{title}' ต้องคืนค่าเป็น dict")
    columns = list(result.get("columns") or [])
    rows = [tuple(row) for row in (result.get("rows") or [])]
    if not columns:
        raise ValueError(f"รายงาน '{title}' ไม่มี columns")
    for number, row in enumerate(rows, start=1):
        if len(row) != len(columns):
            raise ValueError(f"รายงาน '{title}' แถว {number} มี {len(row)} ค่า"
                             f" แต่มี {len(columns)} คอลัมน์")
    return {"columns": columns, "rows": rows,
            "insight": str(result.get("insight") or ""),
            "note": str(result.get("note") or result.get("action") or ""),
            "chart_data": result.get("chart_data")}


THAI_FONTS = ["Leelawadee UI", "Tahoma", "Thonburi", "Ayuthaya", "Noto Sans Thai", "Sarabun",
              "Loma", "Garuda", "Norasi"]


def new_figure():
    """A matplotlib Figure with a font that can show Thai on this computer."""
    import matplotlib
    from matplotlib import font_manager
    from matplotlib.figure import Figure
    installed = {f.name for f in font_manager.fontManager.ttflist}
    thai = [name for name in THAI_FONTS if name in installed]
    if thai:
        matplotlib.rcParams["font.family"] = thai[:1] + ["DejaVu Sans"]
    matplotlib.rcParams["axes.unicode_minus"] = False  # Thai fonts lack the minus sign
    return Figure(figsize=(10, 4), dpi=100, facecolor="white")


def draw_chart(report, result, figure=None):
    """Draw a report's chart on a figure (a new one if not given); None if it has no chart."""
    if not report.get("chart"):
        return None
    figure = figure or new_figure()
    report["chart"](result, figure)
    figure.tight_layout()
    return figure
