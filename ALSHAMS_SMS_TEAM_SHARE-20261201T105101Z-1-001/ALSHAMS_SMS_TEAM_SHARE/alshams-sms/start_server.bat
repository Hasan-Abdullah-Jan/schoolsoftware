@echo off
cd /d "%~dp0"
title AlShams SMS Server

if not exist venv\Scripts\python.exe (
    echo Virtual environment not found. Run setup first:
    echo   python -m venv venv
    echo   venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

start "" http://127.0.0.1:8000/
venv\Scripts\python.exe -m uvicorn app.main:app

pause
