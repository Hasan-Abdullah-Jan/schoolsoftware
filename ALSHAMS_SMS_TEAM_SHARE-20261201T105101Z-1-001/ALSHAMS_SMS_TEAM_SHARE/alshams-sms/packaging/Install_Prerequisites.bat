@echo off
title AlShams SMS - Install Visual C++ Prerequisites
cd /d "%~dp0"

echo ============================================================
echo   AlShams SMS - Prerequisites Installer
echo ============================================================
echo.
echo Checking/Downloading Microsoft Visual C++ 2015-2022 Redistributable (x64)...
echo.

set VC_URL=https://aka.ms/vs/17/release/vc_redist.x64.exe
set VC_INSTALLER=%TEMP%\vc_redist.x64.exe

powershell -NoProfile -Command "Write-Host 'Downloading Microsoft VC++ Redistributable...'; Invoke-WebRequest -Uri '%VC_URL%' -OutFile '%VC_INSTALLER%'"

if exist "%VC_INSTALLER%" (
    echo.
    echo Running installer... Please click 'Yes' or 'Install' if prompted by Windows.
    "%VC_INSTALLER%" /passive /norestart
    echo.
    echo [SUCCESS] Visual C++ Redistributable installation triggered!
    echo You can now launch AlShamsSMS.exe.
) else (
    echo.
    echo [ERROR] Could not download installer automatically.
    echo Please open this link in your browser to download and install manually:
    echo   %VC_URL%
)

echo.
pause
