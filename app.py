"""ARAKS offline manual hedge & recovery calculator — Streamlit UI.

All numbers come from the SEALED CP20 kernel through adapter.py. No hardcoded results,
no fabricated feasibility, no network/order code. Run:  streamlit run app.py

CP20-UI-FIX-01: every user-typed text -> number / JSON conversion is now translated
into a field-specific ValidationError and displayed, never raised out of the app.

CYCLE-4A (R-04): dynamic values interpolated into unsafe_allow_html blocks are now
escaped with html.escape(str(value), quote=True).
================================================================================
Scope of that revision: the HTML interpolation boundary ONLY. No economics, no
classification change, no form semantics, no metric change, no export contract
change, no engine/adapter/presentation/scenario_io change.

CYCLE-4B (R-30): tab E report creation/serialization now has a scoped handler.
=============================================================================
Scope of that revision: the tab-E exception boundary ONLY. No economics, no
classification change, no form semantics, no metric change, no JSON contract
change, no engine/adapter/presentation/scenario_io/input_models change, and no
change to the accepted Cycle-4A escaping.

Root cause
----------
Since Cycle 3C, scenario_io._scan_no_secrets rejects credential-shaped string
VALUES. A fake secret-shaped instrument label passes cfg.validated() (it is
non-empty text) and account_diagnostics() succeeds, so `diag is not None` and
tab E reaches build_report(). _scan_no_secrets(payload) then raises
ValidationError with no handler, and the exception escaped app.main().
This was a MISSING CATCH, a different root cause from the MISSING ESCAPE that
Cycle 4A repaired.

Repair shape
------------
A single scoped `try / except ValidationError / else` around exactly the two
report calls:

    try:
        payload = build_report(...)
        text = export_json(payload)
    except ValidationError as err:
        _show_rejection(err)          # accepted Cycle-4A escaped renderer
        st.caption(<static explanation>)
    else:
        st.download_button(...)
        with st.expander("Preview report JSON"):
            st.code(text[:8000], language="json")

The `else` clause guarantees structurally that the download button and the JSON
preview appear ONLY when BOTH build_report and export_json succeeded. No flag
variable, no partial report, no invalid download. st.download_button is NOT
inside the try, so a Streamlit-originated ValidationError can never be
misattributed to report construction.

Deliberately NOT wrapped
------------------------
run_module, account_diagnostics, the existing cfg.validated() handler, tabs A-D,
and the import uploader's own existing ValidationError / (TypeError, KeyError)
handlers are untouched. There is no `except Exception` and no
`except BaseException` anywhere in this module. A genuine engine or sealed-kernel
failure still propagates unchanged.

Preserved semantics
-------------------
* Results, classification, headline metrics and scope flags are rendered in
  tab D BEFORE tab E runs, so an export rejection never hides them.
* A successful engine `feasible=True` is NOT reinterpreted as rejected merely
  because report export failed. The classification is unchanged.
* The import uploader remains usable in the same run after an export rejection.
* A valid report still downloads exactly once, with identical fields/semantics,
  and the preview is unchanged.
* The rejection display reuses the accepted `_show_rejection` / `_esc` pair, so
  the field path and message are HTML-escaped exactly once. The Cycle-3C
  scanner already refuses to echo a detected credential value; this handler
  adds no new echo path.

CYCLE-4C (R-38): tab E upload decoding now fails closed on malformed UTF-8.
=========================================================================
Scope of that revision: the strict UTF-8 decode of the uploaded file ONLY. No
economics, no classification change, no form semantics, no metric change, no
JSON contract change, no report-schema change, no engine/adapter/presentation/
scenario_io/input_models change, and no change to the accepted Cycle-4A escaping
or the Cycle-4B export handler.

Root cause
----------
`up.getvalue().decode("utf-8")` runs inside the uploader's try block but BEFORE
import_and_rerun is entered. Invalid bytes raise UnicodeDecodeError. The class
hierarchy is:

    ValueError
    |-- ValidationError          (this project's custom input error)
    `-- UnicodeError
        `-- UnicodeDecodeError   (raised by bytes.decode)

They are SIBLINGS: neither is an ancestor of the other, so `except
ValidationError` cannot catch UnicodeDecodeError, and `except (TypeError,
KeyError)` cannot either. The exception escaped app.main() with no visible
rejection, even though the import layer was never reached.

Repair shape
------------
One nested try around the decode call alone, bridging to the existing handler:

    uploaded_bytes = up.getvalue()
    try:
        uploaded_text = uploaded_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise ValidationError(
            "json", "uploaded file must be valid UTF-8 JSON text") from None
    cfg2, env2 = import_and_rerun(uploaded_text, ...)

* The inner try wraps ONLY the decode, so an unrelated UnicodeDecodeError raised
  inside run_module or any engine operation is never relabelled as bad upload
  encoding.
* `from None` suppresses exception chaining, so no byte offset, hex dump, codec
  repr or fragment of the uploaded payload can reach the display or a traceback.
* The message is a FIXED STATIC string. It deliberately does not reuse
  scenario_io's own `f"invalid UTF-8 in JSON payload: {e}"`, because that text
  interpolates the codec exception and would leak a byte position and hex byte.
* Decoding stays explicit and strict. Handing raw bytes to json.loads would let
  Python auto-detect UTF-16/UTF-32 (including BOM forms) and silently widen the
  accepted import encoding beyond the UTF-8-only policy. errors="ignore",
  errors="replace", latin-1 fallback and encoding sniffing are all forbidden.

Preserved semantics
-------------------
* Both outer handlers, their messages, the success text and the summary JSON are
  byte-identical to Cycle 4B.
* Valid UTF-8 still reaches import_and_rerun unchanged, so schema validation,
  the secret-value policy, strict JSON non-finite handling, the exact-two-value
  schedule gate and the sealed-kernel re-run all behave exactly as before.
* A stored `feasible` is still never trusted: import re-runs the engine.
* An invalid upload does NOT suppress the independent, already-valid
  current-scenario export button, results, margins or classification.
* Genuine engine failures and unsupported import output shapes still propagate
  or reach the existing (TypeError, KeyError) handler; neither is reported as a
  UTF-8 problem.

CYCLE-4D (R-42): import success is published only after the summary is built.
============================================================================
Scope of that revision: the tab-E import-success PUBLICATION BOUNDARY ONLY. No
economics, no classification change, no form semantics, no metric change, no
JSON contract change, no report-schema change, no engine/adapter/presentation/
scenario_io/input_models change, and no change to the accepted Cycle-4A
escaping, Cycle-4B export handler or Cycle-4C strict UTF-8 decode gate.

Root cause
----------
The uploader previously published

    st.success("Imported, validated and RE-RUN against the sealed kernel.")

BEFORE dereferencing env2["module"] / env2["raw"] to build the summary. Any
structurally unusable envelope therefore produced a success notice AND then a
rejection from the existing (TypeError, KeyError) handler: contradictory
user-visible feedback inside a single import attempt.

A second, related leak existed in the same expression. `(env2["raw"] or {})`
silently swallowed a FALSY non-dict raw ( [], "", 0, False ) and, for a TRUTHY
non-dict raw ( "x", [1], 5 ), called .get on a non-mapping and raised
AttributeError -- which is in NEITHER handler and escaped app.main().

Repair shape
------------
Build and structurally validate the summary FIRST, publish success afterwards:

    raw2 = env2["raw"]
    if raw2 is None:
        raw2 = {}
    elif not isinstance(raw2, dict):
        raise TypeError("imported envelope 'raw' must be a JSON object or null")
    import_summary = {"module": env2["module"],
                      "feasible": raw2.get("feasible"),
                      "status": raw2.get("status")}
    st.success("Imported, validated and RE-RUN against the sealed kernel.")
    st.json(import_summary)

* raw=None is the adapter's LEGITIMATE ok=False envelope. It keeps its existing
  display exactly: feasible and status are shown as None. It is not an error.
* A non-dict raw is a shape violation raised as a targeted TypeError so the
  EXISTING (TypeError, KeyError) handler reports it. AttributeError is
  deliberately NOT added to that handler: widening the catch tuple could mask
  genuine engine attribute errors. No `except Exception` or
  `except BaseException` is introduced anywhere.
* Nothing is recomputed. feasible and status are read VERBATIM from the returned
  envelope; no economics are re-derived and no verdict is inferred.
* The success string and the three summary keys/values are byte-identical to
  Cycle 4B/4C. Only the publication ORDER changed.
* The shape-violation message is a FIXED STATIC string containing no user data,
  and it reaches st.error, which is not an unsafe_allow_html sink.

Preserved semantics
-------------------
* A genuine RuntimeError from import_and_rerun still propagates unchanged: it
  fires before any of this code runs.
* Both outer handlers and their messages are byte-identical.
* The independent, already-valid current-scenario export button, results,
  margins, classification, scope warnings and NO-GO banner are unaffected by a
  failed import.
* A stored `feasible` is still never trusted: import re-runs the engine.

CYCLE-5B (R-43): the import return is shape-checked before it is unpacked.
=========================================================================
Scope of this revision: the tab-E import RESULT-SHAPE / ARITY BOUNDARY ONLY. No
economics, no classification change, no form semantics, no metric change, no
JSON contract change, no report-schema change, no engine/adapter/presentation/
scenario_io/input_models change, and no change to the accepted Cycle-4A
escaping, Cycle-4B export handler, Cycle-4C strict UTF-8 decode gate or
Cycle-4D success-publication gate.

Root cause
----------
The uploader unpacked the integration result directly:

    cfg2, env2 = import_and_rerun(uploaded_text, ...)

A malformed return of arity 0, 1 or 3 raises a PLAIN ValueError at that
assignment. The hierarchy is:

    ValueError                   <- raised by failed unpacking
    `-- ValidationError          <- this project's custom input error

`except ValidationError` catches a SUBCLASS, never its own PARENT, and
`except (TypeError, KeyError)` cannot catch ValueError either. The exception
escaped app.main() with NO success notice AND NO rejection notice: the operator
received an uncontrolled crash and zero feedback.

This is the exact mirror of Cycle 4C. There, UnicodeDecodeError was a SIBLING of
ValidationError under ValueError; here, plain ValueError is the PARENT. Both
directions defeat the same two handlers for opposite structural reasons.

Repair shape
------------
Capture the return, check TYPE and LENGTH, then unpack:

    import_result = import_and_rerun(uploaded_text, ...)
    if not isinstance(import_result, tuple) or len(import_result) != 2:
        raise TypeError("import result must be a two-item tuple (scenario, envelope)")
    cfg2, env2 = import_result

* The import CALL is unchanged and runs FIRST. A genuine ValueError,
  RuntimeError or any other exception raised INSIDE import_and_rerun therefore
  never reaches this guard and still propagates untouched.
* No `except ValueError` is added. ValidationError is a subclass of ValueError,
  so catching ValueError would silently widen the handler to every numeric and
  domain failure in the sealed kernel. No `except AttributeError`,
  `except Exception` or `except BaseException` is introduced anywhere.
* `or` short-circuits: for a non-tuple, len() is never called, so a generator or
  an arbitrary object cannot produce a DIFFERENT TypeError message. The
  operator always sees the one fixed string.
* The check is on TYPE, not merely length. A 2-key dict, a 2-character str and a
  2-item list all have length 2 but are not the documented contract, so all are
  rejected. A namedtuple IS a tuple subclass and is accepted, which is correct
  because it satisfies the contract.
* The message is a FIXED STATIC string. The returned object may contain user
  data or a credential-shaped value; it is never formatted into the error, the
  report, the preview or any log.
* The raised TypeError is reported by the EXISTING (TypeError, KeyError)
  handler, whose text is byte-identical to Cycle 4B/4C/4D.

Preserved semantics
-------------------
* Cycle 4C: the strict UTF-8 decode gate still runs BEFORE the import call, so
  invalid bytes are still rejected without ever reaching import_and_rerun.
* Cycle 4D: a well-formed two-item tuple still goes through the raw2 shape guard
  and the summary is still fully built BEFORE st.success() is published. A
  (None, None) return still yields a rejection with no success notice.
* Cycle 4B: the export try / except ValidationError / else is untouched.
* Cycle 4A: all three dynamic unsafe_allow_html sinks still escape every
  interpolated value exactly once; static CSS and banner are unchanged.
* The independent, already-valid current-scenario export button, results,
  margins, classification, scope warnings and NO-GO banner are unaffected by a
  failed import. Exactly one valid current-scenario download remains available.
* A stored `feasible` is still never trusted: import re-runs the engine.

Audited callsites of unsafe_allow_html=True (Cycle 4A, unchanged)
-----------------------------------------------------------------
STATIC (no interpolation, deliberately left byte-identical):
  * st.markdown(CSS, unsafe_allow_html=True)      -- stylesheet literal
  * banner()                                     -- offline-safety banner literal
DYNAMIC (escaped value-by-value):
  * scope_panel()      -> f["code"], f["detail"]
  * _show_rejection()  -> err.field_name, err.message
  * results_panel()    -> colour (attribute value), cls["action"], cls["reason"]

Why each dynamic value is untrusted
-----------------------------------
err.message frequently embeds {token!r} of raw user text: _parse_number,
_parse_int and input_models._num all echo the offending token. err.field_name can
carry a dotted scenario_io path. scope_flags builds a code as f"{literal}={val}"
from engine diagnostics and a detail containing cfg.account.ell_L / ell_S.
classify's error branch embeds err["message"], and its reason carries engine text.
Neither user-originated nor engine-originated strings are double-trusted.

Escaping discipline
-------------------
Only the interpolated VALUE is escaped, never the surrounding static template, so
the intended <div>/<b>/<br>/<i> styling stays readable. quote=True also neutralises
single and double quotes, which matters for the class attribute in results_panel.
Each value is escaped exactly once at its single interpolation point; the template
is never passed through _esc, so no double escaping occurs.

Note: '=', '(' and ')' are NOT escaped by html.escape. A payload such as
<img src=x onerror=alert(1)> becomes &lt;img src=x onerror=alert(1)&gt; -- the angle
brackets are neutralised and the remainder is inert text. Correct regression
assertions are "no raw <img" and "&lt;img present", not "no onerror substring".

This is NOT a browser security certification. Native Streamlit / DOM / XSS
execution has NOT been tested; the regression suite uses a labelled non-visual
stub. It is also NOT dependent on the Cycle-3C secret scanner, which matches
credential-shaped text and is not an HTML defence.

Non-sinks left unchanged
------------------------
st.caption / st.error / st.info / st.success / st.code / st.json / st.table and the
plain st.markdown calls do not pass unsafe_allow_html, so Streamlit escapes or
strips HTML itself. They are intentionally not modified. The new Cycle-4B
explanation caption is a STATIC string with no interpolation.
"""
from __future__ import annotations

import html
import json
import math

import streamlit as st

from adapter import Kernel, KernelGateError, MODULES, account_diagnostics, run_module
from input_models import AccountConfig, ExchangeConfig, ScenarioConfig, ValidationError
from presentation import classify, headline_metrics, order_deltas, scope_flags, stage_table
from scenario_io import build_report, export_json, import_and_rerun

st.set_page_config(page_title="ARAKS Offline Calculator", layout="wide", initial_sidebar_state="expanded")

CSS = """
<style>
html, body, [class*="css"] { font-size: 17px; }
.block-container { padding-top: 2rem; max-width: 1500px; }
h1 { font-size: 2.1rem !important; font-weight: 700; }
h2 { font-size: 1.5rem !important; }
h3 { font-size: 1.22rem !important; }
.stMetric label { font-size: 1.0rem !important; }
[data-testid="stMetricValue"] { font-size: 1.65rem !important; }
.araks-banner { background:#fff8e1; border-left:6px solid #f0a500; padding:14px 18px;
  border-radius:6px; margin-bottom:14px; font-size:1.02rem; }
.araks-stop { background:#fdecea; border-left:6px solid #c62828; padding:14px 18px;
  border-radius:6px; margin-bottom:14px; font-size:1.05rem; }
.araks-ok { background:#e8f5e9; border-left:6px solid #2e7d32; padding:14px 18px;
  border-radius:6px; margin-bottom:14px; font-size:1.05rem; }
.araks-scope { background:#f4f6f8; border:1px solid #d6dbe1; border-radius:6px;
  padding:12px 16px; margin:6px 0; font-size:0.98rem; }
code { font-size: 0.95rem; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


@st.cache_resource(show_spinner=False)
def load_kernel():
    return Kernel()


# ---------------------------------------------------------------------------
# CYCLE-4A (R-04): escape ONE dynamic value for unsafe_allow_html interpolation.
# Never apply this to a whole static template: the intended div/b/br/i styling
# must survive. quote=True is required because results_panel interpolates into a
# class attribute as well as into element text.
# ---------------------------------------------------------------------------
def _esc(value) -> str:
    """Return html.escape(str(value), quote=True) for a single dynamic value."""
    return html.escape(str(value), quote=True)


def banner():
    st.markdown(
        '<div class="araks-banner"><b>OFFLINE THEORETICAL SIMULATION — NOT A TRADING BOT.</b> '
        'No live data, no order placement, no exchange API, no credentials. '
        'A typed price path is a hypothesis, not a forecast. No guaranteed recovery or profit.</div>',
        unsafe_allow_html=True)


def scope_panel(cfg, envelope):
    st.subheader("Certification scope (always visible)")
    for f in scope_flags(cfg, envelope):
        st.markdown(f'<div class="araks-scope"><b>{_esc(f["code"])}</b><br>{_esc(f["detail"])}</div>',
                    unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# CP20-UI-FIX-01: guarded user-text parsers. Every failure becomes a
# field-specific ValidationError with an actionable message.
# ---------------------------------------------------------------------------
def _parse_number(token, field, where):
    if isinstance(token, bool):
        raise ValidationError(field, f"{where}: a boolean is not a number")
    try:
        value = float(token)
    except (TypeError, ValueError):
        raise ValidationError(field, f"{where}: {token!r} is not a number")
    if not math.isfinite(value):
        raise ValidationError(field, f"{where}: {token!r} is not finite (NaN / inf are rejected here)")
    return value


def _parse_tier_cap(token, field, where):
    s = str(token).strip().lower()
    if s in ("inf", "infinity", "+inf", "+infinity"):
        return float("inf")
    return _parse_number(token, field, where)


def _parse_int(value, field, where):
    x = _parse_number(value, field, where)
    if abs(x - round(x)) > 1e-12:
        raise ValidationError(field, f"{where}: must be a whole number, got {value!r}")
    return int(round(x))


def _parse_json(text, field, kind):
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValidationError(
            field, f"invalid JSON at line {exc.lineno} column {exc.colno}: {exc.msg}")
    except (TypeError, ValueError) as exc:
        raise ValidationError(field, f"invalid JSON: {exc}")
    if kind == "list":
        if not isinstance(obj, list):
            raise ValidationError(field, "must be a JSON list of stage objects, e.g. [{...}]")
        if not obj:
            raise ValidationError(field, "the JSON list is empty; at least one stage is required")
        for i, row in enumerate(obj, start=1):
            if not isinstance(row, dict):
                raise ValidationError(field, f"stage {i} must be a JSON object, got {type(row).__name__}")
    elif kind == "object":
        if not isinstance(obj, dict):
            raise ValidationError(field, "must be a single JSON object, e.g. {...}")
        if not obj:
            raise ValidationError(field, "the JSON object is empty; required C3 fields are missing")
    return obj


def _parse_tiers_text(text):
    if not str(text).strip():
        return None
    rows = []
    for lineno, line in enumerate(str(text).strip().splitlines(), start=1):
        if not line.strip():
            continue
        parts = [p.strip() for p in line.split(",")]
        where = f"tier row {lineno}"
        if len(parts) != 3:
            raise ValidationError(
                "tiers",
                f"{where}: expected exactly 3 comma-separated values "
                f"max_notional,mu,deduction; got {len(parts)}")
        cap = _parse_tier_cap(parts[0], "tiers", where + " max_notional")
        mu = _parse_number(parts[1], "tiers", where + " mu")
        ded = _parse_number(parts[2], "tiers", where + " deduction")
        rows.append((cap, mu, ded))
    return rows or None


def _parse_schedule_text(text):
    if not str(text).strip():
        return None
    events = []
    for lineno, line in enumerate(str(text).strip().splitlines(), start=1):
        if not line.strip():
            continue
        parts = [p.strip() for p in line.split(",")]
        where = f"funding event {lineno}"
        if len(parts) != 2:
            raise ValidationError(
                "exact_schedule",
                f"{where}: expected exactly 2 comma-separated values rate,price; got {len(parts)}")
        rate = _parse_number(parts[0], "exact_schedule", where + " rate")
        price = _parse_number(parts[1], "exact_schedule", where + " price")
        events.append((rate, price))
    return events or None


def _parse_a_list(text, n):
    tokens = [t.strip() for t in str(text).split(",") if t.strip()]
    if not tokens:
        raise ValidationError("a_list", "at least one adverse fraction is required")
    values = [_parse_number(t, "a_list", f"a_list entry {i}")
              for i, t in enumerate(tokens, start=1)]
    if len(values) != n:
        raise ValidationError("a_list", f"expected exactly N={n} fractions, got {len(values)}")
    return values


def _rejected_envelope(cfg, err, kernel):
    key = str(cfg.module).upper()
    spec = MODULES.get(key, MODULES["M2"])
    return {"ok": False, "module": key, "method": spec.method, "raw": None,
            "error": {"kind": "INPUT_VALIDATION", "field": err.field_name,
                      "message": err.message},
            "kernel_digest": kernel.digest}


def _show_rejection(err):
    st.markdown(
        f'<div class="araks-stop"><b>INPUT REJECTED — {_esc(err.field_name)}</b><br>{_esc(err.message)}</div>',
        unsafe_allow_html=True)


def account_form(errors):
    st.subheader("A. Account & Exchange Configuration")
    c1, c2, c3 = st.columns(3)
    with c1:
        venue = st.selectbox("Model / venue mode", ["THEORETICAL_SIMULATION"], index=0)
        instrument = st.text_input("Instrument label (manual)", "SIM-LINEAR-PERP")
        margin_mode = st.selectbox("margin_mode", ["CROSS", "ISOLATED"], index=0)
        im_model = st.selectbox("im_model (initial-margin convention)", ["GROSS", "MAX_LEG"], index=0)
        P0 = st.number_input("P0 — current mark price", value=100.0, min_value=0.0, step=1.0, format="%.6f")
    with c2:
        cap_mode = st.selectbox("Capital input mode", ["E_BASE", "WALLET"], index=0,
                                help="WALLET derives E_base = Wallet - R_hist and shows the derivation.")
        E_base = st.number_input("E_base — contributed baseline capital", value=30.0, step=10.0, format="%.6f")
        wallet_in = st.number_input("Wallet Balance (used only in WALLET mode)", value=0.0, step=10.0, format="%.6f")
        R_hist = st.number_input("R_hist — cumulative net realized PnL", value=-50.0, step=10.0, format="%.6f")
        C_ext = st.number_input("C_ext — EXTERNAL reserve (not collateral)", value=40.0, min_value=0.0, step=10.0, format="%.6f")
        dD0 = st.number_input("dD0 — deliberate injection (0 ≤ dD0 ≤ C_ext)", value=40.0, min_value=0.0, step=10.0, format="%.6f")
        L_max = st.number_input("L_max — max acceptable trading loss vs E_base", value=500.0, min_value=0.0, step=10.0, format="%.6f")
    with c3:
        phi_maker = st.number_input("phi_maker (fraction: 0.0002 = 0.02%)", value=0.0002, format="%.6f")
        phi_taker = st.number_input("phi_taker (fraction)", value=0.0005, format="%.6f")
        phi_liq = st.number_input("phi_liq (fraction)", value=0.005, format="%.6f")
        mu_L = st.number_input("mu_L — maintenance rate LONG", value=0.05, format="%.6f")
        mu_S = st.number_input("mu_S — maintenance rate SHORT", value=0.05, format="%.6f")
        M_ded_L = st.number_input("M_ded_L — tier deduction LONG", value=0.0, format="%.6f")
        M_ded_S = st.number_input("M_ded_S — tier deduction SHORT", value=0.0, format="%.6f")
    with st.expander("Funding, lot grid, impact and maintenance tiers", expanded=False):
        f1, f2, f3 = st.columns(3)
        with f1:
            f_bar = st.number_input("f_bar — average funding rate per print", value=0.0, format="%.8f")
            n_f = st.number_input("n_f — number of funding prints", value=0, min_value=0, step=1)
            w0_fund = st.number_input("w0_fund — weight at start price", value=0.5, format="%.4f")
            w1_fund = st.number_input("w1_fund — weight at end price", value=0.5, format="%.4f")
        with f2:
            q_min = st.number_input("q_min — exchange minimum lot", value=0.001, format="%.8f")
            delta_q = st.number_input("delta_q — quantity step", value=0.001, format="%.8f")
            delta_P = st.number_input("delta_P — price tick", value=0.01, format="%.8f")
        with f3:
            impact_kappa = st.number_input("impact_kappa (κ)", value=0.0, format="%.8f")
            impact_beta = st.number_input("impact_beta (β)", value=0.5, format="%.4f")
            contract_type = st.selectbox("contract_type", ["LINEAR"], index=0)
        tiers_txt = st.text_area("Maintenance tiers: one row per line as max_notional,mu,deduction "
                                 "(last row inf). Leave empty for scalar mu.", value="", height=90)
        sched_txt = st.text_area("exact_schedule: one event per line as rate,price in DECLARED order. "
                                 "Empty = use the rate model above.", value="", height=80)
    try:
        n_f_val = _parse_int(n_f, "n_f", "n_f — number of funding prints")
    except ValidationError as exc:
        errors.append(exc)
        n_f_val = 0
    try:
        tiers = _parse_tiers_text(tiers_txt)
    except ValidationError as exc:
        errors.append(exc)
        tiers = None
    try:
        sched = _parse_schedule_text(sched_txt)
    except ValidationError as exc:
        errors.append(exc)
        sched = None
    acc = AccountConfig(P0=P0, E_base=E_base, R_hist=R_hist, C_ext=C_ext, L_max=L_max,
                        capital_input_mode=cap_mode, wallet_input=wallet_in)
    exc_cfg = ExchangeConfig(phi_maker=phi_maker, phi_taker=phi_taker, phi_liq=phi_liq,
                             mu_L=mu_L, mu_S=mu_S, M_ded_L=M_ded_L, M_ded_S=M_ded_S,
                             f_bar=f_bar, n_f=n_f_val, w0_fund=w0_fund, w1_fund=w1_fund,
                             q_min=q_min, delta_q=delta_q, delta_P=delta_P, im_model=im_model,
                             margin_mode=margin_mode, tiers=tiers, impact_kappa=impact_kappa,
                             impact_beta=impact_beta, contract_type=contract_type)
    return acc, exc_cfg, dD0, venue, instrument, sched


def positions_form(acc: AccountConfig) -> AccountConfig:
    st.subheader("B. Existing LONG / SHORT (both may be open)")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### LONG leg")
        acc.q_L = st.number_input("q_L — long quantity", value=1.0, min_value=0.0, format="%.8f")
        acc.Pbar_L = st.number_input("Pbar_L — long average entry", value=100.0, min_value=0.0, format="%.6f")
        acc.ell_L = st.number_input("ell_L — LONG leverage (independent)", value=20.0, min_value=0.01, format="%.4f")
        acc.C_iso_L = st.number_input("C_iso_L — allocated isolated collateral LONG", value=0.0, min_value=0.0, format="%.6f")
    with c2:
        st.markdown("#### SHORT leg")
        acc.q_S = st.number_input("q_S — short quantity", value=0.0, min_value=0.0, format="%.8f")
        acc.Pbar_S = st.number_input("Pbar_S — short average entry", value=0.0, min_value=0.0, format="%.6f")
        acc.ell_S = st.number_input("ell_S — SHORT leverage (independent)", value=20.0, min_value=0.01, format="%.4f")
        acc.C_iso_S = st.number_input("C_iso_S — allocated isolated collateral SHORT", value=0.0, min_value=0.0, format="%.6f")
    st.caption("Leverage changes INITIAL MARGIN only. It never multiplies the price PnL of a fixed position size.")
    return acc


def diagnostics_panel(d):
    st.subheader("Live account diagnostics (from CP20 state helpers)")
    r1 = st.columns(4)
    r1[0].metric("Wallet Balance", f"{d['wallet']:,.6f}")
    r1[1].metric("Combined uPnL", f"{d['u_pnl_combined']:,.6f}")
    r1[2].metric("Equity / CROSS margin balance", f"{d['equity']:,.6f}")
    r1[3].metric("Free margin (Equity − IM)", f"{d['free_margin']:,.6f}")
    r2 = st.columns(4)
    r2[0].metric("Initial margin (IM)", f"{d['required_im']:,.6f}")
    r2[1].metric("Maintenance margin (MM)", f"{d['maint_margin_total']:,.6f}")
    r2[2].metric("Solvency slack H(P0)", f"{d['solvency_slack']:,.6f}")
    r2[3].metric("Net trading profit (deposit-neutral)", f"{d['net_trading_profit']:,.6f}")
    r3 = st.columns(4)
    r3[0].metric("uPnL LONG", f"{d['u_pnl_L']:,.6f}")
    r3[1].metric("uPnL SHORT", f"{d['u_pnl_S']:,.6f}")
    r3[2].metric("C_ext (uncommitted)", f"{d['C_ext_uncommitted']:,.6f}")
    r3[3].metric("Equity with dD0 injected", f"{d['equity_with_injection']:,.6f}")
    st.caption(f"Gross exposure {d['gross_exposure']:,.6f} · Net exposure {d['net_exposure']:,.6f} · "
               f"Notional L {d['notional_L']:,.6f} / S {d['notional_S']:,.6f} · "
               f"margin_mode={d['margin_mode']} · im_model={d['im_model']}")


def scenario_form(cfg: ScenarioConfig, errors) -> ScenarioConfig:
    st.subheader("C. Manual price scenario")
    keys = list(MODULES)
    cfg.module = st.selectbox("Module", keys, index=keys.index(cfg.module),
                              format_func=lambda k: f"{k} — {MODULES[k].label}")
    spec = MODULES[cfg.module]
    st.caption(f"Calls `{spec.method}`. {spec.note}")
    if not spec.integrated:
        st.error(f"{cfg.module} is NOT YET INTEGRATED — {spec.note}")
        return cfg
    c1, c2, c3 = st.columns(3)
    with c1:
        if cfg.module in ("M2", "FORWARD"):
            cfg.P1 = st.number_input("P1", value=90.0, format="%.6f")
        if cfg.module == "M2":
            cfg.P2 = st.number_input("P2", value=100.0, format="%.6f")
        if cfg.module in ("M2", "FORWARD", "INVERSE"):
            cfg.T_k = st.number_input("T_k — target trading wealth change", value=50.0, format="%.6f")
        if cfg.module in ("M2", "M1", "C1", "C2"):
            cfg.s_dir = st.selectbox("Core / active side", [1, -1], index=0,
                                     format_func=lambda s: "+1 LONG" if s == 1 else "-1 SHORT")
    with c2:
        if cfg.module == "INVERSE":
            cfg.q_L1 = st.number_input("q_L1 — target long lot", value=3.0, min_value=0.0, format="%.8f")
            cfg.q_S1 = st.number_input("q_S1 — target short lot", value=0.0, min_value=0.0, format="%.8f")
            cfg.standalone_leg = st.selectbox("standalone_leg", ["(none)", "L", "S"], index=0)
            cfg.standalone_leg = None if cfg.standalone_leg == "(none)" else cfg.standalone_leg
        if cfg.module == "FORWARD":
            cfg.mode = st.selectbox("mode", ["NETTED", "SCALE_IN", "DE_RISK"], index=0)
            cfg.delta_adv = st.number_input("delta_adv — adverse excursion fraction", value=0.0, format="%.6f")
            cfg.close_opposite_at_P1 = st.checkbox("close_opposite_at_P1", value=True)
        if cfg.module == "M1":
            try:
                cfg.N = _parse_int(st.number_input("N — stages", value=2, min_value=1, max_value=12, step=1),
                                   "N", "N — stages")
            except ValidationError as exc:
                errors.append(exc)
                cfg.N = 2
            a_txt = st.text_input("a_list — adverse fractions (comma separated)",
                                  value=",".join(["0.02"] * cfg.N))
            try:
                cfg.a_list = _parse_a_list(a_txt, cfg.N)
            except ValidationError as exc:
                errors.append(exc)
                cfg.a_list = [0.02] * cfg.N
            cfg.m1_mode = st.selectbox("M1 mode", ["M1-C2", "M1-C1", "M1-A", "M1-B"], index=0)
            cfg.T_rec0 = st.number_input("T_rec0 (0 = use current deficit)", value=0.0, format="%.6f")
            cfg.T_rec0 = None if cfg.T_rec0 == 0.0 else cfg.T_rec0
        if cfg.module == "M2":
            cfg.allocation_mode = st.selectbox("allocation_mode",
                ["USD_NOTIONAL_MINIMAX", "UNIT_GROSS_MINIMAX", "PATH_PEAK_NOTIONAL_MINIMAX"], index=0)
    with c3:
        if cfg.module == "C2":
            cfg.P_add = st.number_input("P_add — add price", value=90.0, format="%.6f")
            cfg.P_target = st.number_input("P_target — target exit price", value=110.0, format="%.6f")
            cfg.Pi_target = st.number_input("Pi_target", value=0.0, format="%.6f")
        if cfg.module == "C1":
            st.markdown("**Cut / re-entry stages (JSON list)**")
            txt = st.text_area("stages", value=json.dumps(
                [{"cutFraction": 0.5, "cutPrice": 98.0, "reEntryPrice": 95.0,
                  "reEntryQtyMode": "MATCH_CUT_QTY"}], indent=1), height=150)
            try:
                cfg.c1_stages = _parse_json(txt, "c1_stages", "list")
            except ValidationError as exc:
                errors.append(exc)
                cfg.c1_stages = []
            cfg.require_accretive = st.checkbox("require_accretive", value=True)
        if cfg.module == "C3":
            st.markdown("**C3 scalar cycle inputs (JSON)**")
            txt = st.text_area("c3", value=json.dumps(
                {"Q_core": 10.0, "P_avg": 100.0, "R_res": -50.0, "s_core": 1, "hedge_qty": 5.0,
                 "hedge_side": -1, "P_in": 100.0, "P_out": 95.0, "P_curr": 100.0,
                 "P_target": 100.0, "theta": 0.5, "f_hedge": 0.0005, "f_core_exit": 0.0005}, indent=1), height=220)
            try:
                cfg.c3 = _parse_json(txt, "c3", "object")
            except ValidationError as exc:
                errors.append(exc)
                cfg.c3 = {}
    return cfg


def results_panel(cfg, envelope, kernel):
    st.subheader("D. Results & Risks")
    cls = classify(cfg, envelope)
    colour = "araks-ok" if cls["action"] in ("ADD", "REDUCE", "HOLD", "CLOSE") else "araks-stop"
    st.markdown(f'<div class="{_esc(colour)}"><b>Scenario classification: {_esc(cls["action"])}</b><br>'
                f'{_esc(cls["reason"])}<br><i>Mechanical function of engine fields — not a forecast or recommendation.</i></div>',
                unsafe_allow_html=True)
    if not envelope["ok"]:
        e = envelope["error"]
        st.error(f"{e['kind']} · field `{e['field']}` — {e['message']}")
        return cls
    raw = envelope["raw"]
    st.markdown(f"Engine method `{envelope['method']}` · kernel `{envelope['kernel_digest'][:16]}…`")
    hm = headline_metrics(cfg, raw)
    cols = st.columns(3)
    for i, m in enumerate(hm):
        v = m["value"]
        txt = f"{v:,.6f}" if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)
        cols[i % 3].metric(f"{m['label']}  ·  {m['key']}", txt)
    od = order_deltas(cfg, raw)
    st.markdown(f"**Planned DELTA quantities vs existing holdings** (source: `{od['source']}`)")
    if od["rows"]:
        st.table(od["rows"])
    st_rows = stage_table(raw)
    if st_rows:
        st.markdown("**Per-stage path grid (literal engine fields)**")
        st.table(st_rows)
    with st.expander("Raw CP20 result — every key preserved verbatim", expanded=False):
        st.json(raw)
    return cls


def main():
    banner()
    st.title("ARAKS — Offline Manual Hedge & Recovery Calculator")
    try:
        kernel = load_kernel()
    except KernelGateError as exc:
        st.error(f"SEALED KERNEL GATE FAILED: {exc}")
        st.stop()
        return
    st.caption(f"Sealed CP20 dependency verified: {kernel.nbytes:,} bytes · SHA-256 {kernel.digest}")
    tabA, tabB, tabC, tabD, tabE = st.tabs(
        ["A · Account & Exchange", "B · Positions", "C · Scenario", "D · Results & Risks", "E · Report / Export"])
    errors = []
    with tabA:
        acc, exc_cfg, dD0, venue, instrument, sched = account_form(errors)
    with tabB:
        acc = positions_form(acc)
    cfg = ScenarioConfig(account=acc, exchange=exc_cfg, dD0=dD0, venue_mode=venue,
                         instrument=instrument, exact_schedule=sched, module="M2",
                         P1=90.0, P2=100.0, T_k=50.0)
    with tabC:
        cfg = scenario_form(cfg, errors)
    diag = None
    if errors:
        for err in errors:
            _show_rejection(err)
        envelope = _rejected_envelope(cfg, errors[0], kernel)
    else:
        try:
            cfg.validated()
            if acc.wallet_derivation:
                st.info(f"Capital derivation: {acc.wallet_derivation}")
            diag = account_diagnostics(kernel, cfg)
            envelope = run_module(kernel, cfg)
        except ValidationError as err:
            _show_rejection(err)
            envelope = _rejected_envelope(cfg, err, kernel)
    with tabB:
        if diag is not None:
            diagnostics_panel(diag)
        else:
            st.caption("Account diagnostics unavailable: one or more inputs were rejected above.")
    with tabD:
        cls = results_panel(cfg, envelope, kernel)
        scope_panel(cfg, envelope)
    with tabE:
        st.subheader("E. Local-only report / export")
        if diag is not None:
            # CYCLE-4B (R-30): scoped handler around report creation and
            # serialization ONLY. The `else` clause guarantees the download
            # button and preview appear only when BOTH calls succeeded, so a
            # rejected payload can never be partially presented or downloaded.
            # run_module / account_diagnostics / tabs A-D / the import uploader
            # are deliberately NOT wrapped here.
            try:
                payload = build_report(cfg, envelope, diag, cls or {"action": "ABSTAIN", "reason": "no result"},
                                       scope_flags(cfg, envelope), kernel.digest)
                text = export_json(payload)
            except ValidationError as err:
                _show_rejection(err)
                st.caption("Report export was withheld: the report payload failed its own "
                           "validation above. Correct the flagged field; the calculation "
                           "results remain shown.")
            else:
                st.download_button("Download scenario + result JSON (local only)", text,
                                   file_name="araks_scenario_report.json", mime="application/json")
                with st.expander("Preview report JSON"):
                    st.code(text[:8000], language="json")
        else:
            st.caption("No report is produced while inputs are rejected. Correct the fields above first.")
        st.markdown("**Import a scenario JSON — the engine is RE-RUN; a stored `feasible` is never trusted.**")
        up = st.file_uploader("Scenario JSON", type=["json"])
        if up is not None:
            try:
                # CYCLE-4C (R-38): normalize ONLY the strict UTF-8 decode failure.
                # UnicodeDecodeError is a SIBLING of ValidationError under ValueError,
                # so neither handler below can catch it and it used to escape
                # app.main(). This inner try wraps the decode call alone, so an
                # unrelated UnicodeDecodeError from the engine is never relabelled.
                # `from None` suppresses exception chaining so no byte offset, hex
                # dump or codec repr of the uploaded payload can reach the display.
                # Decoding stays explicit and strict: handing raw bytes to
                # json.loads would let Python auto-detect UTF-16/UTF-32 and widen
                # the accepted import encoding beyond the UTF-8-only policy.
                uploaded_bytes = up.getvalue()
                try:
                    uploaded_text = uploaded_bytes.decode("utf-8", errors="strict")
                except UnicodeDecodeError:
                    raise ValidationError(
                        "json", "uploaded file must be valid UTF-8 JSON text") from None
                # CYCLE-5B (R-43): check the integration return's TYPE and LENGTH
                # before unpacking. A wrong-arity return used to raise a plain
                # ValueError at `cfg2, env2 = ...`. ValidationError is a SUBCLASS
                # of ValueError, so `except ValidationError` cannot catch its own
                # parent, and `except (TypeError, KeyError)` cannot either: the
                # exception escaped app.main() with no success AND no rejection.
                # The import call itself is unchanged and runs FIRST, so a genuine
                # ValueError / RuntimeError raised INSIDE import_and_rerun never
                # reaches this guard and still propagates untouched. No
                # `except ValueError` is added: that would swallow real engine
                # errors. `or` short-circuits so len() is never called on a
                # non-tuple. The message is a FIXED STATIC string; the returned
                # object is never echoed.
                import_result = import_and_rerun(uploaded_text, kernel, run_module, account_diagnostics)
                if not isinstance(import_result, tuple) or len(import_result) != 2:
                    raise TypeError("import result must be a two-item tuple (scenario, envelope)")
                cfg2, env2 = import_result
                # CYCLE-4D (R-42): build and structurally validate the import
                # summary BEFORE publishing any success notice. Previously
                # st.success() ran first, so an unusable envelope produced a
                # success notice AND a rejection in the same attempt.
                # raw=None is the adapter's legitimate ok=False envelope and
                # keeps its existing display (feasible/status shown as None).
                # A non-dict raw is a shape violation raised as TypeError so the
                # EXISTING (TypeError, KeyError) handler reports it; AttributeError
                # is deliberately NOT added to that handler, and no broad catch
                # is introduced. Values are read verbatim; nothing is recomputed.
                raw2 = env2["raw"]
                if raw2 is None:
                    raw2 = {}
                elif not isinstance(raw2, dict):
                    raise TypeError("imported envelope 'raw' must be a JSON object or null")
                import_summary = {"module": env2["module"],
                                  "feasible": raw2.get("feasible"),
                                  "status": raw2.get("status")}
                st.success("Imported, validated and RE-RUN against the sealed kernel.")
                st.json(import_summary)
            except ValidationError as err:
                st.error(f"Import rejected — {err.field_name}: {err.message}")
            except (TypeError, KeyError) as err:
                st.error(f"Import rejected — scenario: malformed structure ({type(err).__name__}: {err})")
    st.caption("Production / live exchange execution: NO-GO. This tool places no orders and holds no credentials.")


if __name__ == "__main__":
    main()
