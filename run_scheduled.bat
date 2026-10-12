@echo off
REM Used by Windows Task Scheduler. Waits for the results to appear,
REM writes the PDF, and never opens a window in your face.
setlocal
cd /d "%~dp0"
REM The OCR library has no build for Python 3.13 or later, so the app keeps
REM its own Python 3.12 in .venv (made by setup.bat) and uses it when there.
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
set PYTHONUTF8=1
%PY% -m lotto run --wait
exit /b %ERRORLEVEL%
