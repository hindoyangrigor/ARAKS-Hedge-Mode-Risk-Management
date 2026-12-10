# ARAKS — Cycle 5B Latest Clean Offline Release | Independent Audit

Date: 2026-11-17. **Release identity: Cycle 5B / R-43**, not Cycle 4B/4D/5A.

## Independently executed in this container

| Test | Observed result |
|---|---|
| Python full regression (`python -m pytest -q`) | **297 passed**, exit 0 |
| New R-43 return-shape suite | **25 passed**, exit 0 |
| Sealed CP20 kernel internal suites | **13 of 13 passed**, exit 0 |
| CP20 UI minimal anchor smoke | passed, exit 0 |
| Nonvisual Streamlit-stub UI smoke | **138 PASS, 1 SKIP**, exit 0 |
| Scenario I/O standalone | **19/19**, exit 0 |
| Python source syntax compilation | passed |
| POSIX launcher `sh -n` | passed |

The actual observed standard output is stored in `audit_evidence/`.
All above checks use the actual accepted CP20 kernel, not a re-created implementation.

## Provenance and integrity

* `app.py`: **45,774 bytes**, SHA-256 `e684dbdaf6d57ba170525f8581a6cbfcdf3df48cb1732158e4b82ba5237ad913`.
* Sealed CP20: **414,360 bytes**, SHA-256 `bdd7cfd9d828301cd9bf21a40524926e30d4a7760996ce902268e75501655476`.
* `tests/test_app_import_return_arity.py`: **37,055 bytes**, SHA-256 `5155c717e7a218aa1142b7ee0fcb3e4ea4e71e4f4d700099fc8dedcc0f12f4f5`.
* Application source, sealed kernel, adapter, presentation, input validation, scenario I/O, all accepted tests and their pinned legacy dependencies were copied **byte-for-byte** from the previously accepted 5B archive.
* Only RELEASE PACKAGING: new current guides, release audit/logs, full-coverage integrity manifest/script, and corrected exit-code aggregation in the **5B runtime launchers**.
* `README.md`, `runtime_verification/README_OPERATOR.md`, and the two historical Cycle 5A verification launchers remain byte-identical because accepted R-43 regression tests pin their hashes. **They are historical compatibility artifacts**, not current operator entrypoints. Use `00_START_HERE_HY.md` / `runtime_verification/00_CYCLE5B_RUNTIME_GUIDE.md` instead.
* `VERIFY_INTEGRITY.py` verifies every shipped file, including all tests and the verifier, except the self-referential SHA256 manifest itself. A separate SHA-256 digest of the ZIP will be supplied.

## Not verified — do NOT misinterpret Python PASS

* **R-39 native runtime**: Streamlit not installed in this Linux audit environment; the 5B native tool was actually run in blocked mode, recorded `BLOCKED_NO_STREAMLIT` and exit **3**, not PASS. The separately packaged calculator startup under real Streamlit/Windows has not yet been observed.
* **R-07/R-46 native UI**: Browser DOM, real upload/download, responsive layout and JavaScript execution NOT verified. Stub smoke tests are NON-VISUAL.
* **Economics R-08/R-10**: ISOLATED full-path margin, venue-specific liquidation mechanics, real-world capital safety NOT CERTIFIED.
* There is NO exchange API, order execution or profit guarantee. **LIVE TRADING: NO-GO.**

## To close offline MVP release gate on Windows

1. Follow `00_START_HERE_HY.md` to start the calculator locally on 127.0.0.1.
2. Run `runtime_verification\RUN_RUNTIME_VERIFICATION_CYCLE5B_WINDOWS.bat` in a network-enabled environment.
3. Manually check tabs A-E, report import/export, numerical rejections, safety labels and narrow-window view.
4. Send `runtime_evidence` logs/screenshots. Do not claim final browser acceptance before these exist.
