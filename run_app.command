#!/usr/bin/env bash
# BOQ Intelligence Platform - double-click to start (macOS; also runs on Linux).
# First run: makes .venv, installs requirements.txt, makes .env from .env.example.
# Later runs: installs again only when requirements.txt changed, then opens the window.
# Needs: Python 3.11+ (python.org installer, which includes Tkinter) and MySQL 8 with
# db/boq_intelligence_dump.sql imported (see README).
cd "$(dirname "$0")" || exit 1

fail() { echo; echo "$1"; read -r -p "Press Enter to close" _; exit 1; }

PY=$(command -v python3 || command -v python) \
  || fail "Python was not found. Install Python 3.11+ from https://www.python.org/downloads/"

if [ ! -x .venv/bin/python ]; then
  echo "Creating .venv ..."
  "$PY" -m venv .venv || fail "Could not create .venv."
fi

if ! cmp -s requirements.txt .venv/requirements.installed; then
  echo "Installing requirements.txt ..."
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/python -m pip install -r requirements.txt || fail "Installing requirements failed."
  cp requirements.txt .venv/requirements.installed
fi

if [ ! -f .env ]; then
  cp .env.example .env
  echo ".env was created from .env.example."
  echo "Set DB_USER and DB_PASSWORD for your MySQL, save, then double-click run_app.command again."
  open -e .env 2>/dev/null || "${EDITOR:-nano}" .env
  exit 0
fi

exec .venv/bin/python main.py
