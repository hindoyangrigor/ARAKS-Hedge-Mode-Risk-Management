@echo off
setlocal
cd /d "%~dp0"
set "STREAMLIT_BROWSER_GATHER_USAGE_STATS=false"
if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>nul
  if not errorlevel 1 (
    py -3 -m venv .venv
  ) else (
    python -m venv .venv
  )
  if errorlevel 1 goto :python_failed
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto :install_failed
".venv\Scripts\python.exe" -m streamlit run app.py --server.address 127.0.0.1
pause
exit /b 0
:python_failed
echo Python 3.10+ not found or environment creation failed. Install Python from python.org.
pause
exit /b 1
:install_failed
echo Dependency installation failed. Check the network connection and requirements.txt.
pause
exit /b 1
