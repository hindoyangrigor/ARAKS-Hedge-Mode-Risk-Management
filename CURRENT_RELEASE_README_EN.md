# ARAKS — Cycle 5B · Clean Offline Calculator Release

**Latest accepted application: Cycle 5B / R-43.**

**Հայերեն ուղեցույց:** [README_HY.md](README_HY.md)

This is a **local, manually operated, theoretical hedge and recovery calculator**.
It does not connect to an exchange, place orders, make forecasts, or guarantee recovery.
**LIVE TRADING: NO-GO.** ISOLATED full-path capital and venue liquidation models have
not been certified. This package is for offline research and controlled experiments.

## Windows

1. Extract the complete ZIP to a folder (do not run from inside ZIP).
2. Install Python 3.10+ (64-bit recommended).
3. Run `START_WINDOWS.bat`. The first run installs Streamlit from `requirements.txt`
   into a project-local `.venv` (network needed to install dependencies).
4. Open `http://127.0.0.1:8501` in your browser. No public/server binding.

## macOS / Linux

`sh START_MAC_LINUX.sh` (Python 3.10+ and pip required).

## Verify

* `python VERIFY_INTEGRITY.py` — verify every shipped file tracked by the manifest
  except the self-referential JSON manifest itself.
* `python -m pytest -q` — accepted 297 tests (pytest required).
* `python engine/CP20_M2_POST_REENTRY_CANDIDATE.py` — CP20 13 internal suites.
* Windows native runtime test: `runtime_verification\RUN_RUNTIME_VERIFICATION_CYCLE5B_WINDOWS.bat`
* macOS/Linux native runtime test: `sh runtime_verification/run_runtime_verification_cycle5b_mac_linux.sh`

**Real Streamlit/Windows/browser functionality is not certified by the 297 Python tests.**
Native server and browser tests remain PENDING until run on the user's machine.
Read `RELEASE_AUDIT.md` and `runtime_verification/README_OPERATOR.md` for scope and evidence.

**Provenance:** accepted `app.py` SHA-256
`e684dbdaf6d57ba170525f8581a6cbfcdf3df48cb1732158e4b82ba5237ad913`.
Sealed CP20 SHA-256
`bdd7cfd9d828301cd9bf21a40524926e30d4a7760996ce902268e75501655476`.
