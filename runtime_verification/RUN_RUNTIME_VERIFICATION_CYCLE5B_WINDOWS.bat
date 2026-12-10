@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0.."
set "ROOT=%CD%"
set "EV=%ROOT%\runtime_evidence"
if not exist "%EV%" mkdir "%EV%"

echo ============================================================
echo ARAKS Cycle 5B (R-39) Windows runtime verification
echo Root: %ROOT%
echo Evidence: %EV%
echo VISUAL UI VERIFIED: False   LIVE TRADING: NO-GO
echo ============================================================

echo [1/9] Locate Python...
where py >nul 2>nul
if not errorlevel 1 (set "PYLAUNCH=py -3") else (set "PYLAUNCH=python")
%PYLAUNCH% --version > "%EV%\00_python_version.txt" 2>&1
if errorlevel 1 goto :no_python
type "%EV%\00_python_version.txt"

echo [2/9] Create isolated venv .venv-r39 ...
if not exist ".venv-r39\Scripts\python.exe" (
  %PYLAUNCH% -m venv .venv-r39 > "%EV%\01_venv.log" 2>&1
  if errorlevel 1 goto :venv_failed
)
set "VPY=%ROOT%\.venv-r39\Scripts\python.exe"
"%VPY%" --version > "%EV%\02_venv_python_version.txt" 2>&1
type "%EV%\02_venv_python_version.txt"

echo [3/9] Record pip version...
"%VPY%" -m pip --version > "%EV%\03_pip_version.txt" 2>&1
type "%EV%\03_pip_version.txt"

echo [4/9] Install runtime requirements (FULL resolver log)...
"%VPY%" -m pip install --disable-pip-version-check -r requirements.txt > "%EV%\04_pip_install_runtime.log" 2>&1
set "RC_RUNTIME=%ERRORLEVEL%"
echo pip install -r requirements.txt exit=%RC_RUNTIME%
if not "%RC_RUNTIME%"=="0" goto :install_failed

echo [5/9] Install dev requirements (FULL resolver log)...
"%VPY%" -m pip install --disable-pip-version-check -r requirements-dev.txt > "%EV%\05_pip_install_dev.log" 2>&1
set "RC_DEV=%ERRORLEVEL%"
echo pip install -r requirements-dev.txt exit=%RC_DEV%
if not "%RC_DEV%"=="0" goto :install_failed

echo [6/9] Freeze resolved environment...
"%VPY%" -m pip freeze > "%EV%\06_pip_freeze.txt" 2>&1
"%VPY%" -m pip show streamlit > "%EV%\07_pip_show_streamlit.txt" 2>&1
"%VPY%" -m pip show pytest > "%EV%\08_pip_show_pytest.txt" 2>&1
type "%EV%\07_pip_show_streamlit.txt"

echo [7/9] Full accepted pytest suite (no deselection)...
"%VPY%" -m pytest -q -ra > "%EV%\09_pytest_full.log" 2>&1
set "RC_PYTEST=%ERRORLEVEL%"
echo pytest exit=%RC_PYTEST%
type "%EV%\09_pytest_full.log" | more +0
"%VPY%" -m pytest --collect-only -q > "%EV%\10_collect_default.log" 2>&1
"%VPY%" -m pytest --collect-only -q tests/ > "%EV%\11_collect_tests.log" 2>&1

echo [8/9] Sealed CP20 suites and UI smoke...
"%VPY%" engine\CP20_M2_POST_REENTRY_CANDIDATE.py > "%EV%\12_cp20_suites.log" 2>&1
set "RC_CP20=%ERRORLEVEL%"
echo CP20 exit=%RC_CP20%
"%VPY%" engine\ARAKS_CP20_UI_MINIMAL_SMOKE.py engine\CP20_M2_POST_REENTRY_CANDIDATE.py > "%EV%\13_cp20_smoke.log" 2>&1
set "RC_SMOKE=%ERRORLEVEL%"
echo CP20 smoke exit=%RC_SMOKE%
"%VPY%" tests\test_ui_smoke.py > "%EV%\14_ui_smoke.log" 2>&1
set "RC_UI=%ERRORLEVEL%"
echo UI smoke exit=%RC_UI%

echo [9/9] Native Streamlit launch + AppTest verification...
"%VPY%" runtime_verification\verify_native_runtime_cycle5b.py --outdir "%EV%" > "%EV%\15_native_runtime_cycle5b.log" 2>&1
set "RC_NATIVE=%ERRORLEVEL%"
echo native runtime exit=%RC_NATIVE%
type "%EV%\15_native_runtime_cycle5b.log"

echo.
echo ============================================================
echo SUMMARY  (record these numbers verbatim when reporting back)
echo   pip runtime install : %RC_RUNTIME%
echo   pip dev install     : %RC_DEV%
echo   pytest full         : %RC_PYTEST%
echo   CP20 13 suites      : %RC_CP20%
echo   CP20 anchor smoke   : %RC_SMOKE%
echo   UI smoke            : %RC_UI%
echo   native runtime      : %RC_NATIVE%
echo Evidence directory    : %EV%
echo VISUAL UI VERIFIED    : False  (no browser/DOM test performed)
echo LIVE TRADING          : NO-GO
echo ============================================================
pause
rem Aggregate ALL gates; a successful native probe cannot hide an earlier failure.
set "FINAL_RC=0"
if not "%RC_RUNTIME%"=="0" set "FINAL_RC=1"
if not "%RC_DEV%"=="0" set "FINAL_RC=1"
if not "%RC_PYTEST%"=="0" set "FINAL_RC=1"
if not "%RC_CP20%"=="0" set "FINAL_RC=1"
if not "%RC_SMOKE%"=="0" set "FINAL_RC=1"
if not "%RC_UI%"=="0" set "FINAL_RC=1"
if not "%RC_NATIVE%"=="0" set "FINAL_RC=1"
echo Aggregate exit code : %FINAL_RC%
exit /b %FINAL_RC%

:no_python
echo Python 3.10+ not found. Install from python.org and re-run.
pause
exit /b 2

:venv_failed
echo venv creation failed. See "%EV%\01_venv.log".
pause
exit /b 2

:install_failed
echo Dependency installation FAILED. This is itself an R-39 finding.
echo Send "%EV%\04_pip_install_runtime.log" and "%EV%\05_pip_install_dev.log" verbatim.
echo Do NOT edit requirements.txt to force success; report the resolver output.
pause
exit /b 1
