#!/usr/bin/env sh
cd "$(dirname "$0")"
[ -d venv ] || { python3 -m venv venv && ./venv/bin/pip install -q -r requirements.txt; }
exec ./venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
