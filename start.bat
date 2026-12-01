@echo off
cd /d "%~dp0"
title AlShams School OS
if not exist venv\Scripts\python.exe (
  echo First run: setting up... this takes a minute.
  python -m venv venv || (echo Install Python 3.11+ from python.org first & pause & exit /b 1)
  venv\Scripts\pip install -q -r requirements.txt
)
start "" http://127.0.0.1:8000/
venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
