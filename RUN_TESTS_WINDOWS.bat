@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run START_WINDOWS.bat first to create the local Python environment.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements-dev.txt
if errorlevel 1 goto :fail
".venv\Scripts\python.exe" VERIFY_INTEGRITY.py
if errorlevel 1 goto :fail
".venv\Scripts\python.exe" -m pytest -q
if errorlevel 1 goto :fail
".venv\Scripts\python.exe" engine\CP20_M2_POST_REENTRY_CANDIDATE.py
if errorlevel 1 goto :fail
echo All available checks passed.
pause
exit /b 0
:fail
echo A check failed. Do not use this as a live trading tool.
pause
exit /b 1
