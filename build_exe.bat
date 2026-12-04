@echo off
REM ====================================================================
REM  Builds LotteryResultsSheet.exe - a version that runs on a PC with
REM  no Python installed.
REM
REM  Run this on a machine that DOES have Python and the packages
REM  (i.e. one where setup.bat has already been run).
REM
REM  The finished program is ONE file:  dist\FoX Lottary.exe
REM  (and, as a folder, dist\LotteryResultsSheet\)
REM ====================================================================
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
REM The OCR library has no build for Python 3.13 or later, so the app keeps
REM its own Python 3.12 in .venv (made by setup.bat) and uses it when there.
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

echo.
echo  Making sure PyInstaller is available...
%PY% -m pip install --quiet --upgrade pyinstaller
if errorlevel 1 goto :failed

REM PyInstaller wipes its output folder before writing, and the settings
REM file and zodiac pictures get copied in there afterwards, so both folders
REM are cleared first rather than letting the two steps fight each other.
echo.
echo  Clearing the previous build...
if exist "build" rmdir /s /q "build"
if exist "dist"  rmdir /s /q "dist"
if exist "dist" (
    echo.
    echo  Could not delete the "dist" folder. Close any Explorer window
    echo  showing it, and close LotteryResultsSheet.exe if it is running.
    goto :failed
)

echo.
echo  Building. This takes a few minutes, please wait...
echo.
%PY% -m PyInstaller --noconfirm LotteryResultsSheet.spec
if errorlevel 1 goto :failed

echo.
echo  Copying the settings file and the zodiac pictures next to the .exe...
copy /y config.yaml "dist\LotteryResultsSheet\config.yaml" >nul
if not exist "dist\LotteryResultsSheet\assets\zodiac" mkdir "dist\LotteryResultsSheet\assets\zodiac"
copy /y "assets\zodiac\*.png" "dist\LotteryResultsSheet\assets\zodiac\" >nul 2>&1
copy /y "EXE-README.txt" "dist\LotteryResultsSheet\README.txt" >nul 2>&1

REM The scheduled-run installer looks for the .exe in its own folder and
REM stops if it is not there, so it has to travel with it.
copy /y "install_schedule_exe.ps1" "dist\LotteryResultsSheet\" >nul 2>&1

REM One file to carry to another PC: double-click it, nothing to install.
echo.
echo  Packing everything into one file...
%PY% tools\make_portable.py
if errorlevel 1 goto :failed

echo.
echo  ==================================================================
echo   Done.  dist\FoX Lottary.exe
echo.
echo   Copy that one file to the other PC and double-click it.
echo   Python is not needed there.
echo   Microsoft Edge or Google Chrome IS needed there.
echo  ==================================================================
echo.
pause
exit /b 0

:failed
echo.
echo  The build did not finish. Read the message above.
echo.
pause
exit /b 1
