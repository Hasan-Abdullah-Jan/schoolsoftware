@echo off
title AlShams School Management System Launcher
cd /d "%~dp0"

echo ============================================================
echo   AlShams School Management System
echo ============================================================
echo.
echo Launching server...

if not exist AlShamsSMS.exe (
    echo [ERROR] AlShamsSMS.exe was not found in this directory!
    echo Please make sure you have extracted all files from the ZIP folder.
    echo.
    pause
    exit /b 1
)

if not exist _internal (
    echo [ERROR] The '_internal' program files folder is missing!
    echo.
    echo This usually happens if:
    echo  1. You launched this from inside the ZIP without clicking "Extract All".
    echo  2. You copied only the .bat or .exe file to Desktop instead of making a shortcut.
    echo.
    echo HOW TO FIX:
    echo  - Extract all files from the ZIP folder into a normal folder.
    echo  - Keep AlShamsSMS.exe, Run_AlShamsSMS.bat, and _internal together.
    echo  - To create a Desktop icon: run Create_Desktop_Shortcut.bat
    echo.
    pause
    exit /b 1
)

AlShamsSMS.exe

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo ============================================================
    echo [NOTICE] AlShams SMS closed with exit code %ERRORLEVEL%.
    if exist error.log (
        echo Error details recorded in error.log:
        echo ------------------------------------------------------------
        type error.log
        echo ------------------------------------------------------------
    )
    echo ============================================================
    echo.
    pause
)
