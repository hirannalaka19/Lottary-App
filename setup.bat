@echo off
REM ====================================================================
REM  One-time setup. Run this once, then use run.bat every day.
REM ====================================================================
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1

REM The OCR library that reads the DLB special numbers has no build for
REM Python 3.13 or later, so the app gets its own Python 3.12 in .venv.
REM Install it first with:  pymanager install 3.12   (or from python.org)
if not exist ".venv\Scripts\python.exe" (
    echo  Making the app's own Python 3.12 environment in .venv ...
    python3.12 -m venv .venv 2>nul || py -3.12 -m venv .venv 2>nul
)
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

echo.
echo  Installing the packages the app needs...
echo.
%PY% -m pip install --upgrade pip
%PY% -m pip install -r requirements.txt
if errorlevel 1 goto :failed

echo.
echo  Preparing the zodiac pictures...
%PY% -c "import sys; sys.path.insert(0,'.'); from lotto import assets; assets.ensure_icons(refresh=True); print('  zodiac icons ready')"
if errorlevel 1 goto :failed

echo.
echo  Checking that a browser is available to make the PDF...
%PY% -c "import sys; sys.path.insert(0,'.'); from lotto import pdf; print('  using', pdf.find_browser())"
if errorlevel 1 goto :failed

echo.
echo  ==================================================================
echo   Setup finished.
echo.
echo   Print today's sheet :  run.bat
echo   Run every day       :  right-click install_schedule.ps1
echo                          and choose "Run with PowerShell"
echo  ==================================================================
echo.
pause
exit /b 0

:failed
echo.
echo  Setup did not finish. Please read the message above.
echo.
pause
exit /b 1
