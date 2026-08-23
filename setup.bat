@echo off
REM ====================================================================
REM  One-time setup. Run this once, then use run.bat every day.
REM ====================================================================
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1

echo.
echo  Installing the packages the app needs...
echo.
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 goto :failed

echo.
echo  Preparing the zodiac pictures...
python -c "import sys; sys.path.insert(0,'.'); from lotto import assets; assets.ensure_icons(refresh=True); print('  zodiac icons ready')"
if errorlevel 1 goto :failed

echo.
echo  Checking that a browser is available to make the PDF...
python -c "import sys; sys.path.insert(0,'.'); from lotto import pdf; print('  using', pdf.find_browser())"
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
