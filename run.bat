@echo off
REM ====================================================================
REM  Build today's results sheet and open the PDF.
REM
REM    run.bat                       ask, then build (today / yesterday)
REM    run.bat --today               today's sheet, no questions
REM    run.bat --date 2026-08-22     a particular day
REM    run.bat --wait                keep retrying until results are up
REM    run.bat show                  show the numbers, print nothing
REM    run.bat fix super_ball bonus 89512
REM    run.bat reprint 2026-08-22    rebuild a PDF already collected
REM ====================================================================
setlocal
cd /d "%~dp0"
REM The OCR library has no build for Python 3.13 or later, so the app keeps
REM its own Python 3.12 in .venv (made by setup.bat) and uses it when there.
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
set PYTHONUTF8=1
chcp 65001 >nul 2>&1

if "%~1"=="" (
    %PY% -m lotto run --open --ask
) else (
    %PY% -m lotto %*
)

set RC=%ERRORLEVEL%
if not "%RC%"=="0" (
    echo.
    echo  Finished with problems ^(code %RC%^). Nothing was printed unless you used --force.
    echo.
)
if "%~1"=="" pause
exit /b %RC%
