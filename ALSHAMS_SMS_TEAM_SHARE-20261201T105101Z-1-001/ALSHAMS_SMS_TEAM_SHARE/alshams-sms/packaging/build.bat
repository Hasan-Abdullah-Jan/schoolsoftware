@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0\.."

set OUT=Installation

echo ============================================================
echo  Building AlShams SMS standalone desktop package
echo ============================================================

if not exist venv\Scripts\python.exe (
    echo Virtual environment not found. Run setup first:
    echo   python -m venv venv
    echo   venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

echo.
echo [1/6] Ensuring PyInstaller is installed...
venv\Scripts\python.exe -m pip show pyinstaller >nul 2>&1
if errorlevel 1 (
    venv\Scripts\python.exe -m pip install pyinstaller || goto :error
)

echo.
echo [2/6] Freezing the app with PyInstaller...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
venv\Scripts\python.exe -m PyInstaller ^
    --name AlShamsSMS ^
    --onedir --noconfirm ^
    --icon app\static\icon.ico ^
    --add-data "app\static;app\static" ^
    --collect-submodules passlib ^
    --collect-submodules openpyxl ^
    --collect-submodules multipart ^
    --collect-submodules uvicorn ^
    --collect-submodules app ^
    --hidden-import passlib.handlers.bcrypt ^
    packaging\desktop_launcher.py || goto :error

echo.
echo [3/6] Moving the build output into .\%OUT%\...
if exist %OUT% rmdir /s /q %OUT%
rem robocopy retries on its own -- a fresh .exe can be briefly locked by
rem antivirus real-time scanning right after PyInstaller writes it, and a
rem plain "move" has no retry so it fails intermittently on that.
robocopy dist\AlShamsSMS %OUT% /E /MOVE /R:5 /W:2 /NFL /NDL /NJH /NJS >nul
if %errorlevel% GEQ 8 goto :error
rmdir /s /q dist 2>nul
rmdir /s /q build 2>nul

echo.
echo [4/6] Generating a fresh demo .env (random keys, not reused anywhere else)...
venv\Scripts\python.exe packaging\generate_demo_env.py %OUT%\.env || goto :error

echo.
echo [5/6] Copying active database with 10 actual students and complete structures...
if exist %OUT%\alshams.db del /f /q %OUT%\alshams.db
rem Fold any pending WAL journal into alshams.db so the copied file is complete
venv\Scripts\python.exe -c "import sqlite3; c=sqlite3.connect('alshams.db'); c.execute('PRAGMA wal_checkpoint(TRUNCATE)'); c.close()"
copy /y alshams.db %OUT%\alshams.db >nul
copy /y credentials.txt %OUT%\credentials.txt >nul
if exist %OUT%\alshams.db (
    echo   Database copied OK.
) else (
    echo   WARNING: alshams.db was not copied!
)

echo.
echo [6/6] Copying recipient instructions, batch launchers, and compressing...
copy /y packaging\RECIPIENT_README.txt %OUT%\README.txt >nul
copy /y packaging\RECIPIENT_README.txt %OUT%\HOW_TO_USE.txt >nul
copy /y packaging\Run_AlShamsSMS.bat %OUT%\Run_AlShamsSMS.bat >nul
copy /y packaging\Create_Desktop_Shortcut.bat %OUT%\Create_Desktop_Shortcut.bat >nul
copy /y packaging\Install_Prerequisites.bat %OUT%\Install_Prerequisites.bat >nul
rem One-computer package for now. For several computers later, also ship these two and create
rem NETWORK_MODE_ON.txt on the main computer:
rem   packaging\Allow_Other_Computers.bat, packaging\Connect_To_Main_Computer.bat

if exist AlShamsSMS-Standalone.zip del /f /q AlShamsSMS-Standalone.zip
if exist Installation-demo.zip del /f /q Installation-demo.zip
echo   Creating AlShamsSMS-Standalone.zip for sharing...
powershell -NoProfile -Command "Compress-Archive -Path '%OUT%' -DestinationPath 'AlShamsSMS-Standalone.zip' -Force"
copy /y AlShamsSMS-Standalone.zip Installation-demo.zip >nul

echo.
echo ============================================================
echo  Done! Output ready for sharing:
echo    - Folder: .\%OUT%\
echo    - Ready-to-send Zip: .\AlShamsSMS-Standalone.zip
echo ============================================================
if not "%1"=="--no-pause" pause
exit /b 0

:error
echo.
echo Build failed - see the error above.
if not "%1"=="--no-pause" pause
exit /b 1

