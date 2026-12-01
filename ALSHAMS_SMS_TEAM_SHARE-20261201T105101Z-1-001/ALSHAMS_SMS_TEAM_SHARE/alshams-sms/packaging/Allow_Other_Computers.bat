@echo off
title AlShams SMS - Allow other computers to connect
cd /d "%~dp0"

rem Needs administrator rights to change Windows Firewall: ask for them if we don't have them.
net session >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo Asking Windows for permission... please click YES.
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b 0
)

echo ============================================================
echo   AlShams SMS - Allow other computers / phones to connect
echo ============================================================
echo.
echo Run this ONCE on the MAIN computer (the one where the black
echo AlShams window stays open).
echo.

if not exist "%~dp0AlShamsSMS.exe" (
    echo [ERROR] AlShamsSMS.exe was not found in this folder.
    echo Keep this file inside the AlShams SMS folder.
    echo.
    pause
    exit /b 1
)

netsh advfirewall firewall delete rule name="AlShams School ERP" >nul 2>&1
netsh advfirewall firewall add rule name="AlShams School ERP" dir=in action=allow program="%~dp0AlShamsSMS.exe" enable=yes profile=any >nul
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Could not change the Windows Firewall.
    echo.
    pause
    exit /b 1
)

echo [SUCCESS] Other computers on the school network can now open AlShams.
echo.
echo On the other computer, open Chrome and type the address shown in the
echo black AlShams window next to "On other computers", for example:
echo     http://192.168.1.25:8000/
echo.
echo If it still does not open:
echo  - Both computers must be on the SAME Wi-Fi / network.
echo  - The black AlShams window must be open on this computer.
echo.
pause
