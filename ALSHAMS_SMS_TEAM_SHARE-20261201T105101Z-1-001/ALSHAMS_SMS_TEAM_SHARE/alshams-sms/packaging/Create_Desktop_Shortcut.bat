@echo off
title AlShams SMS - Create Desktop Shortcut
cd /d "%~dp0"

echo ============================================================
echo   AlShams SMS - Desktop Shortcut Creator
echo ============================================================
echo.

if not exist AlShamsSMS.exe (
    echo [ERROR] AlShamsSMS.exe was not found in this folder!
    echo Please make sure this file is kept inside the AlShams SMS folder.
    echo.
    pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ws = New-Object -ComObject WScript.Shell;" ^
  "$desktop = [Environment]::GetFolderPath('Desktop');" ^
  "$shortcutPath = Join-Path $desktop 'AlShams School ERP.lnk';" ^
  "$target = Join-Path (Get-Location) 'AlShamsSMS.exe';" ^
  "$icon = Join-Path (Get-Location) '_internal\app\static\icon.ico';" ^
  "$s = $ws.CreateShortcut($shortcutPath);" ^
  "$s.TargetPath = $target;" ^
  "$s.WorkingDirectory = (Get-Location).Path;" ^
  "if (Test-Path $icon) { $s.IconLocation = $icon };" ^
  "$s.Save();" ^
  "Write-Host '[SUCCESS] Desktop shortcut created successfully on your Desktop!' -ForegroundColor Green;"

echo.
pause
