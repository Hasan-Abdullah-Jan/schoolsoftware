@echo off
title AlShams SMS - Connect this computer to the main computer
cd /d "%~dp0"

echo ============================================================
echo   AlShams SMS - Use this computer with the MAIN computer
echo ============================================================
echo.
echo Run this on every computer EXCEPT the main office computer.
echo This computer will then use the main computer's data, so all
echo computers see the same students, fees and attendance.
echo.
echo Before you start, on the MAIN computer:
echo   1. AlShams must be running (black window open).
echo   2. Run Allow_Other_Computers.bat there once.
echo.
echo The black window on the main computer shows its name, e.g.
echo     Main computer name: OFFICE-PC
echo.
set /p MAIN=Type the main computer's name (or the address shown there) and press Enter:
if "%MAIN%"=="" (
    echo Nothing typed. Please run this again.
    pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$m = $env:MAIN.Trim() -replace '^https?://','' -replace '/.*$','';" ^
  "if ($m -notmatch ':\d+$') { $m = $m + ':8000' };" ^
  "$url = 'http://' + $m + '/';" ^
  "Write-Host ('Checking ' + $url + ' ...');" ^
  "try { Invoke-WebRequest ($url + 'health') -UseBasicParsing -TimeoutSec 10 | Out-Null } catch {" ^
  "  Write-Host '';" ^
  "  Write-Host '[PROBLEM] Could not reach AlShams on the main computer.' -ForegroundColor Red;" ^
  "  Write-Host ' - Is AlShams running there (black window open)?';" ^
  "  Write-Host ' - Was Allow_Other_Computers.bat run there once?';" ^
  "  Write-Host ' - Are both computers on the same Wi-Fi / network?';" ^
  "  Write-Host ' - Try the number address shown there instead, e.g. 192.168.1.25:8000';" ^
  "  exit 1 };" ^
  "$desktop = [Environment]::GetFolderPath('Desktop');" ^
  "$old = Join-Path $desktop 'AlShams School ERP.lnk';" ^
  "if (Test-Path $old) { Remove-Item $old -Force; Write-Host 'Removed the old desktop icon that started a separate copy on this computer.' };" ^
  "$link = Join-Path $desktop 'AlShams School ERP.url';" ^
  "Set-Content -Path $link -Value @('[InternetShortcut]', ('URL=' + $url)) -Encoding ASCII;" ^
  "Write-Host '';" ^
  "Write-Host '[SUCCESS] Connected. Use the AlShams School ERP icon on the Desktop from now on.' -ForegroundColor Green;" ^
  "Write-Host 'Do NOT run AlShamsSMS.exe on this computer any more.';" ^
  "Start-Process $url"

echo.
pause
