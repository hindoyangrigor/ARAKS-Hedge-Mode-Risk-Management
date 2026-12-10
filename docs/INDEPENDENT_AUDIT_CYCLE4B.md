# ARAKS — INDEPENDENT CYCLE 4B AUDIT & CURRENT OFFLINE RELEASE

**Date:** 2026-11-17  
**Verdict:** **ACCEPT Cycle 4B within the stated offline/UI software scope**.  
**Live/production exchange trading:** **NO-GO**, not certified.  
**Native browser / Streamlit runtime:** **NOT VERIFIED** (Streamlit package absent in test container).

## 1. Source provenance, gate and changes

The base is the exact independently accepted Cycle-4A tree, not an older Qwen draft. We extracted three complete fenced Python files from the user's `Տեղադրված տեքստ(20261117-014428).txt` and applied these at exactly their named project paths:

| Relative file | Accepted source status | Bytes | SHA-256 |
|---|---|---:|---|
| `app.py` | **Qwen original, no production edits** | 31943 | `72ec69a0553c3941a5296abb65149b56fc62a8b0475e274174c7d0980a7edc1d` |
| `tests/test_app_html_escaping.py` | Qwen revised existing test | 31534 | `f9e56e5c8851bffcc6690262868bc47cf35be591f4d5e4e0876a062ca3c3a35c` |
| `tests/test_app_export_rejection.py` | Qwen new test, **one inert `or True` assertion deleted** (R-37) | 24643 | `63b38697abdc8b532a9f07ca54a95c2672d60159d7222769b9dc93ee024c2e01` |
| `engine/CP20_M2_POST_REENTRY_CANDIDATE.py` | SEALED, byte-identical | 414360 | `bdd7cfd9d828301cd9bf21a40524926e30d4a7760996ce902268e75501655476` |

Cycle-4A pre-edit gates checked exactly: `app.py` **28617 bytes / `1251389cfec9c12557874b67a1f3d008fc3e0ae020c6a77b607845603c576658`** and HTML test **30351 bytes / `92b8f4b8c498fc79c2ae67768c5c57f76172e2811ee0cea84d08edb5540ef589`**. `adapter.py`, `presentation.py`, `input_models.py`, `scenario_io.py`, `pytest.ini`, the complete sealed kernel and every previously accepted test other than the one explicitly inverted are byte-for-byte unchanged. Full SHA list is in `SHA256_MANIFEST.json`. Exact sources and diff are in `docs/CYCLE4B_EXACT_SOURCE_DIFF.patch`.

**R-37 narrow cleanup:** Qwen's `assert "&lt;b&gt;" not in blob or True` could never fail, so the single line was removed. This is the only change from Qwen's as-received Cycle-4B code and affects no application behavior. Exact line diff: `docs/R37_TEST_ONLY_NOOP_REMOVAL.patch`. Qwen's original delivery is preserved in `docs/QWEN_CYCLE4B_ORIGINAL_DELIVERY.md`.

## 2. Actual independent execution (not predictions)

Test environment: **Python 3.13.5**, Linux, pytest available, native Streamlit **not installed**. Executed against the code in this ZIP:

| Gate | Observed outcome |
|---|---|
| Cycle-4A untouched baseline | **209/209 PASS**, exit 0 |
| Cycle-4B as-received new targeted test | **14/14 PASS**, exit 0 |
| Cycle-4B HTML suite | **21/21 PASS**, exit 0 |
| Cycle-4B full suite after one-test-line cleanup | **223/223 PASS**, exit 0 |
| JSON tests (`strictness`, `validation_boundary`, `recovery`, `secret_values`) | **91/91 PASS**, exit 0 |
| Accounting/adapter/anchors/scope | **22/22 PASS**, exit 0 |
| Standalone export-rejection runner | **14/14 PASS**, exit 0 |
| Standalone HTML runner | **21/21 PASS**, exit 0 |
| Standalone JSON-recovery checks | **19/19 PASS**, exit 0 |
| Sealed CP20 internal suites | **13/13 PASS**, exit 0 |
| `pytest --collect-only` vs explicit `pytest --collect-only tests/` | **223 both**, exit 0 |
| Source compile / integrity gate | **PASS**, 34 release source+launcher entries |

The RED→GREEN proof was also actually executed. The **new** `test_fake_secret_instrument_end_to_end_is_rejected_not_raised` failed against the untouched Cycle-4A `app.py` (exit 1, uncaught `ValidationError`) and passed against Cycle 4B (exit 0). See `docs/evidence/00_baseline_red_target.log` and `docs/evidence/06_full_pytest.log`. All other execution logs in `docs/evidence/` are real command outputs, not Qwen's expected text.

## 3. Technical adjudication of R-30

`main()`'s tab E now uses a narrow `try / except ValidationError / else` around exactly `build_report` and `export_json`. A failed export is shown with the accepted `_show_rejection` renderer, no `st.download_button` and no preview. The other tabs, validated computation results, and upload/import controls are not swallowed by this handler. An actual engine or diagnostic `RuntimeError` still propagates, as its targeted tests verify. The existing Cycle-4A `html.escape(..., quote=True)` protection remains unchanged. **R-30 is closed for the tested software scope.**

## 4. Engineering progress: what exists

Seven real CP20 adapter integrations are registered and backed by the sealed engine:

1. `M2`: oscillatory hedge/re-entry at typed prices;
2. `FORWARD`: quantity sizing for a typed target price;
3. `INVERSE`: target price for typed quantities;
4. `M1`: staged adverse cascade;
5. `C1`: chronological cut/re-entry stages;
6. `C2`: conditional inverse scale-in;
7. `C3`: estimated hedge-harvest cycles, **ESTIMATE_ONLY**.

The Streamlit UI has five tabs for account/exchange inputs, existing LONG/SHORT positions, manual price scenarios, results/risks and local report import/export. Models include distinct LONG/SHORT leverage, accounting equity/free margin, initial/maintenance margin, gross/net exposure, fee/funding parameters and conditional risks. The system holds no exchange credentials, connects to no broker and places no live orders. Its financial conclusions depend on manually typed scenarios and the CP20 model assumptions, not future market forecasts.

## 5. Remaining issues — do not treat green tests as market certification

**R-07 / native UI:** Streamlit is not installed in the execution environment. The app launcher and requirement files are supplied as a practical release wrapper but **have not been tested on Windows, in a real browser, or against a native Streamlit DOM**. Browser layout/responsiveness and browser-level XSS were not verified; the UI test doubles are explicitly non-visual.

**R-08 / R-10 / trading scope:** Complete ISOLATED margin path economics, broker-specific fee/funding/maintenance behavior, all possible dynamic liquidation paths and full-path capital safety are **not certified**. Cross-margin results are *modeled*, not exchange-equivalent guarantees. No live API/order execution; **NO-GO** for real-money use.

**R-12–R-16 / presentation:** Remaining labeling/styling/table-layout judgments documented by the prior audit. The 4B repair did not change those semantics.

**R-26 / R-27:** Legacy JSON containing a bare `Infinity` token is rejected by the strict parser; the new sentinel representation has no schema-version bump. Version migration needs separate attention. **R-28:** frozen tier validation can accept a negative-infinity last cap, which the exporter later rejects.

**R-31 / R-32:** The secret-shape regex detector is not universal. False negatives for custom/encoded secrets and potential false positives remain possible. Never input exchange/API credentials.

**R-38 / NEW INDEPENDENT FINDING:** A manually uploaded JSON file whose bytes are invalid UTF-8 (`b'\xff\xfe\x00'` synthetic fixture) is decoded via `up.getvalue().decode('utf-8')` **before** the existing `ValidationError` catch. This leaks an unhandled `UnicodeDecodeError`, so the UI does not show a normal import rejection. Independently reproduced on the released Cycle-4B code (`docs/evidence/10_r38_malformed_utf8_upload_probe.log`). **Left OPEN**: it is a different, future single-issue fix, not folded into R-30.

**R-05 / packaging:** This ZIP adds `README_HY.md`, a ranged `requirements.txt`, local start scripts and a verification script. This is **distribution scaffolding**, not a verified native-Streamlit dependency audit. Python 3.13 and stdlib/pytest checks ran; package installation and native UI compatibility must still be validated on the target computer.

## 6. Rollback and future plan

Rollback to Cycle 4A: restore `provenance_cycle4b_original/app.py`, restore `provenance_cycle4b_original/tests/test_app_html_escaping.py`, delete `tests/test_app_export_rejection.py`. This restores the R-30 known defect and 209-test baseline; never edit the CP20 kernel.

**Next engineering work should remain one issue per cycle:**

1. **R-38**: accept valid UTF-8 JSON or report field-specific `ValidationError` for invalid bytes before any engine call; add native upload-path regression tests, then run full suite and hashes.
2. **R-05/R-07**: verify packaging dependencies and native Streamlit in an authorized local Windows browser, including actual rendering and window behavior.
3. Investigate ISOLATED and full-path capital safety certification separately; keep live trading NO-GO until independent economic validation.

**Tests passing are software evidence only, not a guarantee of investment recovery, profit, liquidation prevention or broker execution.**
