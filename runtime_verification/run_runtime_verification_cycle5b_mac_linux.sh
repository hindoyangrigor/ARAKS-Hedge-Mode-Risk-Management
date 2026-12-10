#!/usr/bin/env sh
# ARAKS Cycle 5B (R-39) macOS / Linux runtime verification.
# POSIX sh. No bash-isms. Runs from anywhere; resolves the project root itself.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
cd "$ROOT"
EV="$ROOT/runtime_evidence"
mkdir -p "$EV"

echo "============================================================"
echo "ARAKS Cycle 5B (R-39) macOS/Linux runtime verification"
echo "Root: $ROOT"
echo "Evidence: $EV"
echo "VISUAL UI VERIFIED: False   LIVE TRADING: NO-GO"
echo "============================================================"

PYBIN=${PYBIN:-python3}

echo "[1/9] Locate Python..."
"$PYBIN" --version > "$EV/00_python_version.txt" 2>&1
cat "$EV/00_python_version.txt"

echo "[2/9] Create isolated venv .venv-r39 ..."
if [ ! -x ".venv-r39/bin/python" ]; then
  "$PYBIN" -m venv .venv-r39 > "$EV/01_venv.log" 2>&1
fi
VPY="$ROOT/.venv-r39/bin/python"
"$VPY" --version > "$EV/02_venv_python_version.txt" 2>&1
cat "$EV/02_venv_python_version.txt"

echo "[3/9] Record pip version..."
"$VPY" -m pip --version > "$EV/03_pip_version.txt" 2>&1
cat "$EV/03_pip_version.txt"

# `set -e` would abort on a failing installer; capture the status explicitly so
# the resolver log is always preserved as an R-39 finding.
echo "[4/9] Install runtime requirements (FULL resolver log)..."
set +e
"$VPY" -m pip install --disable-pip-version-check -r requirements.txt \
  > "$EV/04_pip_install_runtime.log" 2>&1
RC_RUNTIME=$?
echo "pip install -r requirements.txt exit=$RC_RUNTIME"

RC_DEV=99
if [ "$RC_RUNTIME" -eq 0 ]; then
  echo "[5/9] Install dev requirements (FULL resolver log)..."
  "$VPY" -m pip install --disable-pip-version-check -r requirements-dev.txt \
    > "$EV/05_pip_install_dev.log" 2>&1
  RC_DEV=$?
  echo "pip install -r requirements-dev.txt exit=$RC_DEV"
fi

if [ "$RC_RUNTIME" -ne 0 ] || [ "$RC_DEV" -ne 0 ]; then
  set -e
  echo ""
  echo "Dependency installation FAILED. This is itself an R-39 finding."
  echo "Send 04_pip_install_runtime.log and 05_pip_install_dev.log verbatim."
  echo "Do NOT edit requirements.txt to force success."
  exit 1
fi
set -e

echo "[6/9] Freeze resolved environment..."
"$VPY" -m pip freeze > "$EV/06_pip_freeze.txt" 2>&1
"$VPY" -m pip show streamlit > "$EV/07_pip_show_streamlit.txt" 2>&1
"$VPY" -m pip show pytest > "$EV/08_pip_show_pytest.txt" 2>&1
cat "$EV/07_pip_show_streamlit.txt"

echo "[7/9] Full accepted pytest suite (no deselection)..."
set +e
"$VPY" -m pytest -q -ra > "$EV/09_pytest_full.log" 2>&1
RC_PYTEST=$?
"$VPY" -m pytest --collect-only -q > "$EV/10_collect_default.log" 2>&1
"$VPY" -m pytest --collect-only -q tests/ > "$EV/11_collect_tests.log" 2>&1
tail -n 5 "$EV/09_pytest_full.log"
echo "pytest exit=$RC_PYTEST"

echo "[8/9] Sealed CP20 suites and UI smoke..."
"$VPY" engine/CP20_M2_POST_REENTRY_CANDIDATE.py > "$EV/12_cp20_suites.log" 2>&1
RC_CP20=$?
tail -n 3 "$EV/12_cp20_suites.log"
"$VPY" engine/ARAKS_CP20_UI_MINIMAL_SMOKE.py \
  engine/CP20_M2_POST_REENTRY_CANDIDATE.py > "$EV/13_cp20_smoke.log" 2>&1
RC_SMOKE=$?
"$VPY" tests/test_ui_smoke.py > "$EV/14_ui_smoke.log" 2>&1
RC_UI=$?
tail -n 6 "$EV/14_ui_smoke.log"

echo "[9/9] Native Streamlit launch + AppTest verification..."
"$VPY" runtime_verification/verify_native_runtime_cycle5b.py --outdir "$EV" \
  > "$EV/15_native_runtime.log" 2>&1
RC_NATIVE=$?
set -e
cat "$EV/15_native_runtime.log"

echo ""
echo "============================================================"
echo "SUMMARY  (record these numbers verbatim when reporting back)"
echo "  pip runtime install : $RC_RUNTIME"
echo "  pip dev install     : $RC_DEV"
echo "  pytest full         : $RC_PYTEST"
echo "  CP20 13 suites      : $RC_CP20"
echo "  CP20 anchor smoke   : $RC_SMOKE"
echo "  UI smoke            : $RC_UI"
echo "  native runtime      : $RC_NATIVE"
echo "Evidence directory    : $EV"
echo "VISUAL UI VERIFIED    : False  (no browser/DOM test performed)"
echo "LIVE TRADING          : NO-GO"
echo "============================================================"
# Aggregate all gate results; do not mask an earlier failure.
RC_AGG=0
for rc in "$RC_RUNTIME" "$RC_DEV" "$RC_PYTEST" "$RC_CP20" "$RC_SMOKE" "$RC_UI" "$RC_NATIVE"; do
  if [ "$rc" -ne 0 ]; then RC_AGG=1; fi
done
exit "$RC_AGG"
