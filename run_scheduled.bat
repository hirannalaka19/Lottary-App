@echo off
REM Used by Windows Task Scheduler. Waits for the results to appear,
REM writes the PDF, and never opens a window in your face.
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
python -m lotto run --wait
exit /b %ERRORLEVEL%
