# ARAKS Cycle 5A (R-39) — Operator runtime verification

**You are the executing agent. This harness cannot verify itself.**
`VISUAL UI VERIFIED: False` · `LIVE TRADING: NO-GO`

Nothing here edits application source, `requirements*.txt`, the launchers, or the
sealed CP20 kernel. Four NEW files were added under `runtime_verification/`.
No file is named `test_*.py`, and `pytest.ini` has `testpaths = tests`, so the
accepted **272-test** baseline is unaffected.

---

## A. Windows first-run path (literal)

1. Extract the accepted Cycle-4D archive. Confirm `araks_calculator\app.py` exists.
2. Install Python **3.10 or newer** from python.org. Tick *Add to PATH*.
3. Open **Command Prompt** (not PowerShell ISE) and run:

```bat
cd /d C:\path\to\araks_calculator
runtime_verification\RUN_RUNTIME_VERIFICATION_WINDOWS.bat
```

The batch file creates `.venv-r39`, installs from the **actual**
`requirements.txt` and `requirements-dev.txt`, captures the **complete** pip
resolver output, runs the full suite, and then launches real Streamlit on
`127.0.0.1` only.

To do it manually instead:

```bat
cd /d C:\path\to\araks_calculator
py -3 -m venv .venv-r39
.venv-r39\Scripts\python.exe -m pip --version
.venv-r39\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt
.venv-r39\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements-dev.txt
.venv-r39\Scripts\python.exe -m pip freeze
.venv-r39\Scripts\python.exe -m pytest -q -ra
.venv-r39\Scripts\python.exe engine\CP20_M2_POST_REENTRY_CANDIDATE.py
.venv-r39\Scripts\python.exe tests\test_ui_smoke.py
.venv-r39\Scripts\python.exe runtime_verification\verify_native_runtime.py
```

To see the app in a browser yourself (still **not** an automated visual test):

```bat
.venv-r39\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

Then open `http://127.0.0.1:8501`. Stop with Ctrl+C.

---

## B. macOS / Linux path (literal)

```sh
cd /path/to/araks_calculator
sh runtime_verification/run_runtime_verification_mac_linux.sh
```

Manual equivalent:

```sh
cd /path/to/araks_calculator
python3 -m venv .venv-r39
.venv-r39/bin/python -m pip --version
.venv-r39/bin/python -m pip install --disable-pip-version-check -r requirements.txt
.venv-r39/bin/python -m pip install --disable-pip-version-check -r requirements-dev.txt
.venv-r39/bin/python -m pip freeze
.venv-r39/bin/python -m pytest -q -ra
.venv-r39/bin/python engine/CP20_M2_POST_REENTRY_CANDIDATE.py
.venv-r39/bin/python tests/test_ui_smoke.py
.venv-r39/bin/python runtime_verification/verify_native_runtime.py
```

Use `PYBIN=python3.12 sh runtime_verification/run_runtime_verification_mac_linux.sh`
to select a specific interpreter.

---

## C. Harness exit codes

| Code | Meaning | R-39 verdict |
|---|---|---|
| 0 | Every executed probe passed | Candidate evidence — read the JSON before concluding |
| 1 | At least one probe FAILED or ERRORED | **OPEN** — send the log |
| 2 | Byte/SHA drift vs the accepted manifest; nothing launched | **STOP** — restore the archive |
| 3 | Streamlit not installed in that interpreter | **BLOCKED** — install first |

`UNSUPPORTED` probes are *reported, never hidden*. They usually mean this
Streamlit version's `AppTest` cannot drive `file_uploader` or introspect
`download_button`.

---

## D. What each artifact proves — and what it does not

| Artifact | Proves | Does **not** prove |
|---|---|---|
| `04/05_pip_install_*.log` | Resolver succeeded/failed with the declared range | That the range is correct on untested OSes |
| `06_pip_freeze.txt`, `07/08_pip_show_*` | Exact resolved versions | Anything about other machines |
| `09_pytest_full.log` | 272 accepted tests in the clean env | Native UI behaviour |
| `12_cp20_suites.log` | 13/13 sealed mathematical suites | Exchange margin/liquidation correctness |
| `14_ui_smoke.log` | 138 PASS / 1 SKIP under a **stub** | Real Streamlit rendering |
| `streamlit_server.log`, `launch` JSON | Real server process + loopback health | **That `app.py` ran** — HTTP GET does not execute the script |
| `cp20_gate_inprocess` | `adapter.Kernel()` byte/SHA gate passes in this env | That the UI showed it |
| `apptest_cp20_gate_caption` | **`app.py` executed under real Streamlit and the gate caption rendered** | DOM/CSS/layout |
| `apptest_*` interactive probes | Native widget interaction + rejection paths | Browser click behaviour, XSS execution |
| `telemetry` block | `gatherUsageStats=false` was requested and effective config recorded | **Zero network egress** — no packet capture |
| `visual_ui_verified` | Always `false` | — |

**A health-HTTP `ok` alone must never be reported as "the app works".**

---

## E. What to send back

1. `runtime_evidence/runtime_evidence.json` (complete).
2. The SUMMARY block from the wrapper (all seven exit codes).
3. `04_pip_install_runtime.log`, `05_pip_install_dev.log`, `06_pip_freeze.txt`.
4. `09_pytest_full.log` tail, `12_cp20_suites.log` tail, `14_ui_smoke.log` tail.
5. `streamlit_server.log` and `15_native_runtime.log`.
6. `streamlit_config_show.txt`.
7. OS name/version, architecture, and `python --version`.
8. The **post-edit byte/SHA pairs** printed by the integrity gate in §7 of the
   cycle handoff (should show zero drift).

If installation fails, **send the resolver log**. Do not edit `requirements.txt`
to force a green result — a genuine incompatibility is the finding R-39 is
looking for, and any constraint change needs its own justified cycle.

---

## F. Safety

* Loopback only. The harness passes `--server.address 127.0.0.1` and flags any
  advertised non-loopback URL as a FAIL. Never bind `0.0.0.0`, never port-forward,
  never expose this to a network.
* No broker, no exchange API, no order placement, no credential handling.
* The only secret-shaped string is the deliberately fake
  `sk-live-THIS_IS_FAKE_NOT_A_REAL_TOKEN` placeholder. The harness redacts it from
  every recorded string. Never substitute a real credential.
* Results are conditional model output for a user-typed price path. Not a
  forecast, not advice, not a guarantee of recovery or profit.
* **Production / live trading: NO-GO.** ISOLATED-path and full-path capital
  remain **NOT_CERTIFIED**.
