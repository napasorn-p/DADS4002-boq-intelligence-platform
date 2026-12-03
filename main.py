"""BOQ Intelligence Platform: the main module. Start the program here:

    python main.py

main.py controls the whole system. It does not draw anything itself; it starts the
other modules in order:

  1. logger.py      opens the log file logs/app.log
  2. db.py          checks the MySQL connection (settings in .env)
  3. analytics/     collects the insight reports of every team member (REPORTS)
  4. app_gui.py     opens the window; the window then uses
                      boq_store.py    add / edit / delete BOQ projects and lines (CRUD)
                      boq_pricing.py  cheapest price per line and the analysis tab
                      analytics/      the Insight tab

Users only ever start main.py.
"""

import sys

import analytics
from db import ENV_FILE, get_connection, table_counts
from logger import get_logger

log = get_logger("main")

CONNECTION_HELP = ("ตรวจ .env (DB_HOST, DB_USER, DB_PASSWORD, DB_NAME=boq_intelligence)\n"
                   "และ import db/boq_intelligence_dump.sql เข้า MySQL แล้วหรือยัง (ดู README)")


def check_database():
    """Return None when MySQL is reachable, otherwise the error message to show."""
    try:
        get_connection().close()
    except Exception as error:
        log.error("database connection failed: %s", error)
        where = (f"ไฟล์ที่โปรแกรมอ่าน: {ENV_FILE}" if ENV_FILE.exists()
                 else f"ไม่พบไฟล์ {ENV_FILE} (ชื่อต้องเป็น .env ไม่ใช่ .env.txt)")
        return f"{error}\n\n{CONNECTION_HELP}\n{where}"
    counts = table_counts()
    log.info("database ok: %s", ", ".join(f"{t}={n}" for t, n in counts.items()))
    return None


def show_error(title, message):
    """A message box when Tkinter can show one, otherwise print to the terminal."""
    try:
        import tkinter
        from tkinter import messagebox
        root = tkinter.Tk()
        root.withdraw()
        messagebox.showerror(title, message, parent=root)
        root.destroy()
    except Exception:
        print(f"{title}\n{message}", file=sys.stderr)


def main():
    log.info("program started")
    problem = check_database()
    if problem:
        show_error("เชื่อมต่อฐานข้อมูลไม่ได้", problem)
        return 1
    try:
        import app_gui
    except ImportError as error:  # e.g. Python without Tkinter, or a Codespace
        show_error("เปิดหน้าต่างไม่ได้", f"{error}\n\nโปรแกรมต้องรันบนเครื่องที่มีหน้าจอ"
                   " และ Python ที่มี Tkinter (Windows / macOS)")
        return 1
    log.info("opening window with %d insight report(s)", len(analytics.REPORTS))
    app_gui.open_window(analytics.REPORTS)
    log.info("program closed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
