# Cycle 5B — Real Streamlit runtime verification (operator guide)

**Version:** Cycle 5B, R-43; 297 accepted Python tests.
**Status:** real native Streamlit and browser verification PENDING; LIVE TRADING NO-GO.

The primary Python runtime verification reuses a frozen Cycle 5A verifier through
`verify_native_runtime_cycle5b.py`, which updates the expected manifest for the
accepted Cycle 5B source and the current README. **Never run the frozen
`verify_native_runtime.py` directly**; its app/README hashes refer to the earlier cycle.

## Windows

Extract the complete package; install Python 3.10+; double-click:

`RUN_RUNTIME_VERIFICATION_CYCLE5B_WINDOWS.bat`

The batch runs in its own `.venv-r39`, independent of the calculator's `.venv`.
The first run requires network access to install `requirements.txt` and
`requirements-dev.txt`. **Do not alter requirements to hide a resolver failure.**

It collects `runtime_evidence/` with pip logs, frozen versions, the 297-test suite,
CP20 suites, UI mock smoke, a loopback HTTP server probe, and native AppTest probes.
Send the **entire `runtime_evidence` folder as a ZIP** along with browser observations.
If pip installation fails, send the pip resolver logs instead.

## macOS / Linux

`sh runtime_verification/run_runtime_verification_cycle5b_mac_linux.sh`

## Limitations

* HTTP health only means the Streamlit server is responding; it does not prove
  the app executed or that the CP20 gate ran. AppTest adds native script probes.
* AppTest is **not** a real browser. `file_uploader` / `download_button` may be
  unsupported. These must then be tested manually in a browser.
* This environment does not have Streamlit installed, so native and visual outcomes
  cannot honestly be claimed until the tool runs in an available environment.
* The generated runtime JSON records **PARTIAL** when mandatory native workflows
  were not exercised. Zero native-probe failures does not alone certify an MVP.
* Browser tests should examine all five tabs, import/export, numeric rejection,
  risk banners, and narrow and wide viewports. No real trading credentials.

**LIVE TRADING: NO-GO**, regardless of the runtime outcome.
