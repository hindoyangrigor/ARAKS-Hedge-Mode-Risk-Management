"""UI smoke tests for the ARAKS offline calculator (araks_calculator/app.py).

BACKENDS
--------
1. "apptest" : streamlit.testing.v1.AppTest, used only if genuinely importable.
               Executes the real Streamlit script headlessly. NOT a visual check.
2. "stub"    : a deterministic, clearly-labelled Streamlit mock injected into
               sys.modules. Exercises app.py's real control flow, real adapter,
               real kernel, real presentation and real scenario_io.

WHAT IS *NOT* VERIFIED HERE
---------------------------
Layout, CSS, font sizes, colours, tab usability, responsive width, widget
rendering, browser behaviour and screenshots are NOT verified by either backend.
Real UI appearance and interaction remain UNVERIFIED.

DESIGN NOTES
------------
* pytest-compatible: every test_* function returns None and uses real asserts.
* Also runnable as a script: python tests/test_ui_smoke.py  (prints tally, exits 0/1/2).
* The sealed CP20 kernel is opened read-only and its digest is re-checked at the end.
* Two known app.py defects are probed as XFAIL (expected-fail), never as silent passes:
    D-UI-01 malformed maintenance-tier text raises an uncaught ValueError
    D-UI-02 malformed exact_schedule text raises an uncaught ValueError
* A SKIP is always printed with its reason. No check is silently dropped.
* FIX-A: test_08 snapshots the raw dict BEFORE tampering (aliasing bug).
* FIX-B: any _record("FAIL") — including an AppTest failure — fails the run.
* FIX-C: ISOLATED feasible=True override is exercised by a labelled synthetic
         contract test with a CROSS differential control; the real-path probe
         searches for a genuinely feasible fixture and SKIPs explicitly if none.
"""
from __future__ import annotations

import hashlib
import importlib
import importlib.util
import json
import math
import pathlib
import re
import sys
import traceback

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

APP_PATH = ROOT / "app.py"
KERNEL_PATH = ROOT / "engine" / "CP20_M2_POST_REENTRY_CANDIDATE.py"
KERNEL_BYTES = 414360
KERNEL_SHA256 = "bdd7cfd9d828301cd9bf21a40524926e30d4a7760996ce902268e75501655476"

MANDATORY_CODES = (
    "THEORETICAL_SIMULATION",
    "NO_PRICE_FORECAST",
    "PARTIAL_SCOPE_SINGLE_SYMBOL",
    "FULL_PATH_CAPITAL_NOT_CERTIFIED",
    "DEPOSIT_IS_NOT_PROFIT",
    "STAGE1_SCOPED_DEPOSIT",
)
BANNER_FRAGMENT = "NOT A TRADING BOT"
ACTIONS = ("ADD", "REDUCE", "HOLD", "CLOSE", "ABSTAIN")

MODULE_METHODS = {
    "M2": "solve_m2_oscillatory",
    "FORWARD": "solve_forward",
    "INVERSE": "solve_inverse_price",
    "M1": "solve_m1_cascade",
    "C1": "solve_repaired_concession_cascade",
    "C2": "solve_repaired_inverse_scale_in",
    "C3": "estimate_repaired_cycles_to_recovery",
}

C1_STAGES_JSON = json.dumps(
    [{"cutFraction": 0.5, "cutPrice": 98.0, "reEntryPrice": 95.0,
      "reEntryQtyMode": "MATCH_CUT_QTY"}]
)
C3_JSON = json.dumps(
    {"Q_core": 10.0, "P_avg": 100.0, "R_res": -50.0, "s_core": 1, "hedge_qty": 5.0,
     "hedge_side": -1, "P_in": 100.0, "P_out": 95.0, "P_curr": 100.0,
     "P_target": 100.0, "theta": 0.5, "f_hedge": 0.0005, "f_core_exit": 0.0005}
)

# --------------------------------------------------------------------------
# result ledger
# --------------------------------------------------------------------------
RESULTS = []          # (status, name, detail)
BACKENDS_USED = set()


def _record(status, name, detail=""):
    RESULTS.append((status, name, detail))
    print(f"[{status}] {name}" + (f" :: {detail}" if detail else ""))


def _check(name, cond, detail=""):
    if cond:
        _record("PASS", name, detail)
    else:
        _record("FAIL", name, detail)
    assert cond, f"{name} :: {detail}"


def _skip(name, reason):
    _record("SKIP", name, reason)


def _xfail(name, defect_present, detail):
    """defect_present=True  -> XFAIL (known bug reproduced, suite still green)
       defect_present=False -> PASS  (bug appears fixed)"""
    if defect_present:
        _record("XFAIL", name, detail)
    else:
        _record("PASS", name, "previously-known defect no longer reproduces: " + detail)


# --------------------------------------------------------------------------
# Streamlit stub (clearly labelled mock; non-visual only)
# --------------------------------------------------------------------------
class _StopExecution(Exception):
    """Raised by stub st.stop(), mirroring Streamlit's StopException."""


class _Log:
    def __init__(self):
        self.markdown = []
        self.titles = []
        self.subheaders = []
        self.captions = []
        self.metrics = []
        self.errors = []
        self.warnings = []
        self.infos = []
        self.successes = []
        self.jsons = []
        self.tables = []
        self.codes = []
        self.downloads = []
        self.widgets = []
        self.unknown = []

    def all_text(self):
        parts = []
        parts.extend(self.markdown)
        parts.extend(self.titles)
        parts.extend(self.subheaders)
        parts.extend(self.captions)
        parts.extend(self.errors)
        parts.extend(self.warnings)
        parts.extend(self.infos)
        parts.extend(self.successes)
        parts.extend(str(m) for m in self.metrics)
        return "\n".join(str(p) for p in parts)


_ALIAS = {
    "Maintenance tiers": "tiers",
    "exact_schedule": "exact_schedule",
    "Capital input mode": "capital_input_mode",
    "Model / venue mode": "venue_mode",
    "Instrument label": "instrument",
    "Wallet Balance": "wallet_input",
    "Core / active side": "s_dir",
    "M1 mode": "m1_mode",
    "Module": "module",
}


def _key(label):
    s = str(label)
    for prefix, alias in _ALIAS.items():
        if s.startswith(prefix):
            return alias
    for sep in (" \u2014 ", " \u2013 ", " - ", " (", ":"):
        if sep in s:
            s = s.split(sep)[0]
            break
    return s.strip()


class _St:
    """Deterministic Streamlit stand-in. Records calls; returns widget defaults
    unless an override is registered under the widget's normalized key."""

    __name__ = "streamlit"
    __version__ = "0.0.0-araks-test-stub"

    def __init__(self, log, overrides):
        self._log = log
        self._ov = overrides

    # context manager behaviour for columns / tabs / expander
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def _child(self):
        return _St(self._log, self._ov)

    # ---- layout ----
    def set_page_config(self, *a, **k):
        return None

    def columns(self, spec, **k):
        n = spec if isinstance(spec, int) else len(spec)
        return [self._child() for _ in range(n)]

    def tabs(self, labels, **k):
        return [self._child() for _ in labels]

    def expander(self, label="", expanded=False, **k):
        return self._child()

    def container(self, *a, **k):
        return self._child()

    def sidebar(self, *a, **k):
        return self._child()

    def spinner(self, *a, **k):
        return self._child()

    def empty(self, *a, **k):
        return self._child()

    # ---- text ----
    def markdown(self, body="", unsafe_allow_html=False, **k):
        self._log.markdown.append(str(body))

    def title(self, body="", **k):
        self._log.titles.append(str(body))

    def header(self, body="", **k):
        self._log.subheaders.append(str(body))

    def subheader(self, body="", **k):
        self._log.subheaders.append(str(body))

    def caption(self, body="", **k):
        self._log.captions.append(str(body))

    def write(self, *a, **k):
        self._log.markdown.append(" ".join(str(x) for x in a))

    def code(self, body="", language=None, **k):
        self._log.codes.append(str(body))

    def json(self, data, **k):
        self._log.jsons.append(data)

    def table(self, data=None, **k):
        self._log.tables.append(data)

    def dataframe(self, data=None, **k):
        self._log.tables.append(data)

    def metric(self, label="", value="", delta=None, **k):
        self._log.metrics.append((str(label), value))

    def error(self, body="", **k):
        self._log.errors.append(str(body))

    def warning(self, body="", **k):
        self._log.warnings.append(str(body))

    def info(self, body="", **k):
        self._log.infos.append(str(body))

    def success(self, body="", **k):
        self._log.successes.append(str(body))

    def exception(self, exc, **k):
        self._log.errors.append("exception: %r" % (exc,))

    # ---- widgets ----
    def _resolve(self, label, default):
        key = _key(label)
        self._log.widgets.append((key, str(label)))
        if key in self._ov:
            return self._ov[key]
        return default

    def selectbox(self, label, options, index=0, format_func=None, help=None, **k):
        opts = list(options)
        val = self._resolve(label, opts[index] if opts else None)
        return val if val in opts else (opts[index] if opts else None)

    def radio(self, label, options, index=0, **k):
        return self.selectbox(label, options, index=index)

    def text_input(self, label, value="", **k):
        return self._resolve(label, value)

    def text_area(self, label, value="", height=None, **k):
        return self._resolve(label, value)

    def number_input(self, label, value=None, min_value=None, max_value=None,
                     step=None, format=None, **k):
        # deliberately NOT clamped: invalid values must reach the validators
        return self._resolve(label, value)

    def slider(self, label, min_value=None, max_value=None, value=None, **k):
        return self._resolve(label, value)

    def checkbox(self, label, value=False, **k):
        return bool(self._resolve(label, value))

    def toggle(self, label, value=False, **k):
        return bool(self._resolve(label, value))

    def select_slider(self, label, options, value=None, **k):
        return self._resolve(label, value)

    def multiselect(self, label, options, default=None, **k):
        return self._resolve(label, default if default is not None else [])

    def date_input(self, label, value=None, **k):
        return self._resolve(label, value)

    def file_uploader(self, label, type=None, **k):
        return self._ov.get("__upload__")

    def download_button(self, label, data, file_name=None, mime=None, **k):
        self._log.downloads.append((str(label), data, file_name))
        return False

    def button(self, label, **k):
        return bool(self._ov.get("__button__", False))

    def form_submit_button(self, label, **k):
        return bool(self._ov.get("__submit__", False))

    def form(self, key, **k):
        return self._child()

    def stop(self):
        raise _StopExecution()

    def rerun(self):
        raise _StopExecution()

    # ---- caching ----
    @staticmethod
    def _memo(func):
        cache = {}

        def wrapper(*a, **k):
            ck = (a, tuple(sorted(k.items())))
            if ck not in cache:
                cache[ck] = func(*a, **k)
            return cache[ck]

        wrapper.__wrapped__ = func
        wrapper.cache_clear = cache.clear
        return wrapper

    def cache_resource(self, func=None, **k):
        if func is None:
            return self._memo
        return self._memo(func)

    def cache_data(self, func=None, **k):
        if func is None:
            return self._memo
        return self._memo(func)

    def cache(self, func=None, **k):
        return self.cache_data(func, **k)

    # ---- session state ----
    @property
    def session_state(self):
        return self._ov.setdefault("__session__", {})

    @property
    def secrets(self):
        return {}

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)

        def _noop(*a, **k):
            self._log.unknown.append(name)
            return None

        return _noop


class _Upload:
    def __init__(self, payload_bytes, name="scenario.json"):
        self._b = payload_bytes
        self.name = name

    def getvalue(self):
        return self._b

    def read(self):
        return self._b


# --------------------------------------------------------------------------
# bootstrap
# --------------------------------------------------------------------------
_STATE = {"app": None, "log": None, "ov": None, "calls": None, "booted": False}


def _kernel_ok():
    if not KERNEL_PATH.is_file():
        return False, "sealed kernel missing at %s" % KERNEL_PATH
    data = KERNEL_PATH.read_bytes()
    if len(data) != KERNEL_BYTES:
        return False, "kernel bytes %d != %d" % (len(data), KERNEL_BYTES)
    if hashlib.sha256(data).hexdigest() != KERNEL_SHA256:
        return False, "kernel SHA mismatch"
    return True, "ok"


def _run_apptest():
    """Supplementary real-Streamlit headless run. Never a visual check.

    FIX-B: failures recorded here are surfaced by test_12_no_recorded_failures
    and by main()'s exit code, not silently swallowed.
    """
    try:
        from streamlit.testing.v1 import AppTest  # type: ignore
    except Exception as exc:
        _skip("apptest_available", "streamlit.testing.v1.AppTest not importable: %r" % (exc,))
        return
    BACKENDS_USED.add("apptest")
    try:
        at = AppTest.from_file(str(APP_PATH), default_timeout=120)
        at.run()
    except Exception as exc:
        _record("FAIL", "apptest_run", "AppTest raised %r" % (exc,))
        return
    _record("PASS", "apptest_run", "AppTest executed app.py headlessly")
    exc_list = list(getattr(at, "exception", []) or [])
    _record("PASS" if not exc_list else "FAIL", "apptest_no_exception",
            "exceptions=%d" % len(exc_list))
    texts = []
    for el in (getattr(at, "markdown", []) or []):
        texts.append(str(getattr(el, "value", el)))
    for el in (getattr(at, "caption", []) or []):
        texts.append(str(getattr(el, "value", el)))
    blob = "\n".join(texts)
    _record("PASS" if BANNER_FRAGMENT in blob else "FAIL",
            "apptest_banner_visible", "banner fragment present=%s" % (BANNER_FRAGMENT in blob))
    missing = [c for c in MANDATORY_CODES if c not in blob]
    _record("PASS" if not missing else "FAIL",
            "apptest_scope_codes_visible", "missing=%s" % missing)


def _boot():
    if _STATE["booted"]:
        return _STATE["app"]
    ok, why = _kernel_ok()
    if not ok:
        raise RuntimeError("UI smoke cannot run: " + why)
    if not APP_PATH.is_file():
        raise RuntimeError("app.py missing at %s" % APP_PATH)

    _run_apptest()

    BACKENDS_USED.add("stub")
    log = _Log()
    ov = {}
    stub = _St(log, ov)
    sys.modules["streamlit"] = stub
    for mod in ("app",):
        sys.modules.pop(mod, None)
    app = importlib.import_module("app")

    calls = []
    real_run_module = app.run_module

    def spy(kernel, cfg):
        env = real_run_module(kernel, cfg)
        calls.append({
            "module": env.get("module"),
            "method": env.get("method"),
            "ok": env.get("ok"),
            "feasible": (env.get("raw") or {}).get("feasible"),
            "status": (env.get("raw") or {}).get("status"),
            "error": env.get("error"),
        })
        return env

    app.run_module = spy
    _STATE.update(app=app, log=log, ov=ov, calls=calls, booted=True)
    return app


def _run(overrides=None):
    """Run app.main() once under the stub with the given widget overrides."""
    app = _boot()
    log = _STATE["log"]
    ov = _STATE["ov"]
    for attr in ("markdown", "titles", "subheaders", "captions", "metrics",
                 "errors", "warnings", "infos", "successes", "jsons", "tables",
                 "codes", "downloads", "widgets", "unknown"):
        getattr(log, attr).clear()
    ov.clear()
    ov.update(overrides or {})
    _STATE["calls"].clear()
    crash = None
    try:
        app.main()
    except _StopExecution:
        pass
    except Exception as exc:  # noqa: BLE001 - uncontrolled exception is a finding
        crash = "%s: %s" % (type(exc).__name__, exc)
        traceback.print_exc()
    return log, crash


def _classification(log):
    pat = re.compile(r"Scenario classification:\s*([A-Z]+)</b><br>(.*?)<br>", re.S)
    for text in log.markdown:
        m = pat.search(text)
        if m:
            return m.group(1), m.group(2)
    return None, None


def _engine_methods(log):
    out = []
    for text in log.markdown:
        out.extend(re.findall(r"Engine method `([A-Za-z_0-9]+)`", text))
    return out


def _rejected(log):
    if any("INPUT REJECTED" in t for t in log.markdown):
        return True
    return bool(log.errors)


def _import_summary(log):
    for payload in log.jsons:
        if isinstance(payload, dict) and set(payload.keys()) == {"module", "feasible", "status"}:
            return payload
    return None


# --------------------------------------------------------------------------
# tests
# --------------------------------------------------------------------------
def test_01_default_control_flow():
    log, crash = _run()
    _check("01a_no_uncontrolled_exception", crash is None, str(crash))
    _check("01b_title_rendered", any("ARAKS" in t for t in log.titles), str(log.titles))
    _check("01c_offline_banner", BANNER_FRAGMENT in log.all_text(), "banner missing")
    joined = " ".join(log.captions)
    _check("01d_kernel_identity_shown",
           ("414,360" in joined or "414360" in joined) and KERNEL_SHA256[:16] in joined,
           joined[:200])
    _check("01e_metrics_rendered", len(log.metrics) >= 8, "metrics=%d" % len(log.metrics))
    action, reason = _classification(log)
    _check("01f_classification_present", action in ACTIONS, "action=%r" % action)
    _check("01g_adapter_called_once", len(_STATE["calls"]) == 1, str(_STATE["calls"]))
    _check("01h_default_module_is_m2",
           _STATE["calls"] and _STATE["calls"][0]["module"] == "M2", str(_STATE["calls"]))


def test_02_all_seven_modules_route_to_real_adapter():
    fixtures = {
        "M2": {"module": "M2"},
        "FORWARD": {"module": "FORWARD", "P1": 110.0, "T_k": 50.0, "mode": "NETTED"},
        "INVERSE": {"module": "INVERSE", "q_L1": 3.0, "q_S1": 0.0, "T_k": 50.0},
        "M1": {"module": "M1", "N": 2, "a_list": "0.02,0.02", "m1_mode": "M1-C2"},
        "C1": {"module": "C1", "stages": C1_STAGES_JSON},
        "C2": {"module": "C2", "P_add": 90.0, "P_target": 110.0},
        "C3": {"module": "C3", "c3": C3_JSON},
    }
    seen = {}
    for name, ov in fixtures.items():
        log, crash = _run(ov)
        _check("02_%s_no_crash" % name, crash is None, str(crash))
        _check("02_%s_adapter_invoked" % name, len(_STATE["calls"]) == 1, str(_STATE["calls"]))
        call = _STATE["calls"][0] if _STATE["calls"] else {}
        _check("02_%s_module_matches" % name, call.get("module") == name, str(call))
        _check("02_%s_real_method" % name,
               call.get("method") == MODULE_METHODS[name], str(call))
        _check("02_%s_method_shown_in_ui" % name,
               MODULE_METHODS[name] in _engine_methods(log), str(_engine_methods(log)))
        seen[name] = call
    _check("02_all_seven_distinct_methods",
           len({v.get("method") for v in seen.values()}) == 7, str(seen))
    _check("02_c3_feasible_is_missing_not_false",
           seen["C3"].get("feasible") is None, str(seen["C3"]))


def test_03_invalid_inputs_fail_safely():
    cases = {
        "P0_zero": {"P0": 0.0},
        "P0_nan": {"P0": float("nan")},
        "P0_inf": {"P0": float("inf")},
        "q_L_negative": {"q_L": -1.0},
        "ell_L_zero": {"ell_L": 0.0},
        "delta_q_zero": {"delta_q": 0.0},
        "q_min_negative": {"q_min": -0.001},
        "dD0_exceeds_C_ext": {"dD0": 999.0},
        "T_k_nan": {"T_k": float("nan")},
        "P1_negative": {"P1": -5.0},
        "instrument_blank": {"instrument": "   "},
    }
    for name, ov in cases.items():
        log, crash = _run(ov)
        _check("03_%s_no_uncontrolled_exception" % name, crash is None, str(crash))
        _check("03_%s_rejection_visible" % name, _rejected(log),
               "no INPUT REJECTED block and no st.error")
        action, _reason = _classification(log)
        _check("03_%s_abstains" % name, action == "ABSTAIN", "action=%r" % action)
        bad = [m for m in log.metrics if m[0].startswith("Engine feasible") and m[1] == "True"]
        _check("03_%s_no_green_feasible_metric" % name, not bad, str(bad))


def test_04_known_defect_malformed_tier_text():
    log, crash = _run({"tiers": "100,not_a_number,0"})
    _xfail("04_D_UI_01_malformed_tier_text", crash is not None,
           "app.py parses tier rows outside the ValidationError handler; crash=%s" % crash)


def test_05_known_defect_malformed_schedule_text():
    log, crash = _run({"exact_schedule": "0.0001,not_a_price"})
    _xfail("05_D_UI_02_malformed_schedule_text", crash is not None,
           "app.py parses schedule rows outside the ValidationError handler; crash=%s" % crash)


def test_06_mandatory_warnings_visible_when_feasible_true():
    log, crash = _run()
    _check("06a_no_crash", crash is None, str(crash))
    call = _STATE["calls"][0] if _STATE["calls"] else {}
    if call.get("feasible") is not True:
        _skip("06b_warnings_at_feasible_true",
              "default scenario not feasible=True (got %r); cannot assert this branch"
              % call.get("feasible"))
        return
    blob = log.all_text()
    missing = [c for c in MANDATORY_CODES if c not in blob]
    _check("06b_all_mandatory_codes_visible", not missing, "missing=%s" % missing)
    _check("06c_no_forecast_disclaimer", "not a forecast" in blob.lower(), "disclaimer absent")
    _check("06d_no_guarantee_disclaimer",
           "no guaranteed recovery" in blob.lower() or "no guaranteed" in blob.lower(),
           "guarantee disclaimer absent")


def test_07_isolated_real_path_probe():
    """FIX-C part 1: search for a GENUINELY feasible ISOLATED fixture.

    The earlier single fixture produced feasible=False (SOLVENCY_SLACK_VIOLATED),
    so the feasible=True -> forced-ABSTAIN override was never exercised.
    M2 opens a hedge on the OPPOSITE leg, so C_iso_S must also be funded.
    If no candidate is feasible, this is an explicit SKIP, never a silent pass.
    """
    candidates = [
        {"E_base": 2000.0, "C_iso_L": 500.0, "C_iso_S": 500.0},
        {"E_base": 5000.0, "C_iso_L": 1000.0, "C_iso_S": 1000.0},
        {"E_base": 5000.0, "C_iso_L": 2000.0, "C_iso_S": 2000.0},
        {"E_base": 10000.0, "C_iso_L": 3000.0, "C_iso_S": 3000.0},
    ]
    observed = []
    feasible_case = None
    for cand in candidates:
        ov = {"margin_mode": "ISOLATED", "R_hist": 0.0, "C_ext": 40.0,
              "dD0": 40.0, "module": "M2"}
        ov.update(cand)
        log, crash = _run(ov)
        _check("07a_%s_no_crash" % int(cand["E_base"]), crash is None, str(crash))
        call = _STATE["calls"][0] if _STATE["calls"] else {}
        observed.append({"fixture": cand, "ok": call.get("ok"),
                         "feasible": call.get("feasible"), "status": call.get("status")})
        blob = log.all_text()
        _check("07b_%s_isolated_flag_visible" % int(cand["E_base"]),
               "ISOLATED_PATH_NOT_CERTIFIED" in blob, "flag absent")
        action, reason = _classification(log)
        _check("07c_%s_abstains" % int(cand["E_base"]), action == "ABSTAIN",
               "action=%r reason=%r" % (action, reason))
        if call.get("ok") and call.get("feasible") is True and feasible_case is None:
            feasible_case = (cand, reason)
    if feasible_case is None:
        _skip("07d_real_isolated_feasible_override",
              "no ISOLATED candidate reached feasible=True; observed=%s. "
              "Real-path override remains UNVERIFIED; see synthetic contract test 07e."
              % json.dumps(observed, default=str))
        return
    cand, reason = feasible_case
    _check("07d_real_isolated_feasible_override",
           "ISOLATED_PATH_NOT_CERTIFIED" in (reason or ""),
           "feasible=True at %s but ABSTAIN reason does not cite ISOLATED: %r" % (cand, reason))


def test_07e_isolated_override_contract_synthetic():
    """FIX-C part 2: SYNTHETIC contract test — NOT a real solver path.

    Hand-built envelope with feasible=True. Proves presentation.classify's
    ISOLATED override is load-bearing, via a CROSS differential control on the
    SAME envelope. This does NOT certify any real ISOLATED economic path.
    """
    from input_models import AccountConfig, ExchangeConfig, ScenarioConfig
    from presentation import classify, scope_flags

    cfg = ScenarioConfig(
        module="M2", s_dir=1, P1=90.0, P2=100.0, T_k=50.0, dD0=40.0,
        account=AccountConfig(P0=100.0, E_base=5000.0, R_hist=0.0, C_ext=40.0,
                              L_max=500.0, q_L=1.0, Pbar_L=100.0,
                              ell_L=20.0, ell_S=20.0,
                              C_iso_L=1000.0, C_iso_S=1000.0),
        exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05,
                                margin_mode="ISOLATED"))
    env = {"ok": True, "module": "M2", "method": "solve_m2_oscillatory",
           "error": None, "kernel_digest": KERNEL_SHA256,
           "raw": {"feasible": True, "status": "EXECUTABLE_AND_PATH_SAFE",
                   "q_hedge_quantized": 2.341, "dq_core_quantized": 2.713}}

    iso = classify(cfg, env)
    _check("07e_synthetic_isolated_abstains", iso["action"] == "ABSTAIN",
           "SYNTHETIC: action=%r reason=%r" % (iso["action"], iso.get("reason")))
    _check("07e_synthetic_reason_cites_isolated",
           "ISOLATED_PATH_NOT_CERTIFIED" in (iso.get("reason") or ""),
           "SYNTHETIC: reason=%r" % iso.get("reason"))
    codes = {f["code"] for f in scope_flags(cfg, env)}
    _check("07e_synthetic_scope_flag", "ISOLATED_PATH_NOT_CERTIFIED" in codes, str(sorted(codes)))

    # Differential control: identical envelope, CROSS instead of ISOLATED.
    # We assert only that the override is load-bearing (action changes), NOT a
    # specific label, so this test survives the pending gross-vs-net label fix.
    cfg.exchange.margin_mode = "CROSS"
    cross = classify(cfg, env)
    _check("07e_differential_cross_not_abstain", cross["action"] != "ABSTAIN",
           "SYNTHETIC CONTROL: CROSS gave %r; override is not load-bearing" % cross["action"])
    _check("07e_differential_actions_differ", iso["action"] != cross["action"],
           "SYNTHETIC CONTROL: iso=%r cross=%r" % (iso["action"], cross["action"]))


def test_08_export_import_cannot_reuse_tampered_feasible():
    log, crash = _run()
    _check("08a_clean_run_no_crash", crash is None, str(crash))
    _check("08b_download_offered", bool(log.downloads), "no download_button rendered")
    if not log.downloads:
        return
    payload_text = log.downloads[0][1]
    doc = json.loads(payload_text)
    _check("08c_report_has_scenario", isinstance(doc.get("scenario"), dict), "no scenario block")
    _check("08d_report_kernel_digest",
           doc.get("kernel", {}).get("sha256") == KERNEL_SHA256, str(doc.get("kernel")))
    _check("08e_report_no_secret_keys", "api_key" not in payload_text.lower(), "secret-like key present")

    # FIX-A: snapshot BEFORE tampering. The previous line aliased the same dict,
    # so the mutations below also overwrote `original`, making check 08i compare
    # the re-run value against the tampered value. dict() is a shallow copy and is
    # sufficient because every tampered/compared key here is a top-level scalar.
    # NOTE: nested blocks (orderVector, feasibilityDiagnostics) remain aliased;
    # if a future revision tampers with those, switch to copy.deepcopy.
    original = dict(doc["engine_envelope"]["raw"])

    tampered_feasible = not bool(original.get("feasible"))
    doc["engine_envelope"]["raw"]["feasible"] = tampered_feasible
    doc["engine_envelope"]["raw"]["q_hedge_quantized"] = 999.0
    doc["engine_envelope"]["raw"]["status"] = "TAMPERED_STATUS"
    doc["classification"] = {"action": "ADD", "reason": "forged"}
    upload = _Upload(json.dumps(doc).encode("utf-8"))

    log2, crash2 = _run({"__upload__": upload})
    _check("08f_import_run_no_crash", crash2 is None, str(crash2))
    _check("08g_import_success_message",
           any("RE-RUN" in s or "Imported" in s for s in log2.successes),
           str(log2.successes))
    summary = _import_summary(log2)
    _check("08h_import_summary_rendered", summary is not None, str(log2.jsons)[:200])
    if summary is None:
        return
    _check("08i_tampered_feasible_discarded",
           summary.get("feasible") == original.get("feasible"),
           "stored=%r re-ran=%r expected=%r"
           % (tampered_feasible, summary.get("feasible"), original.get("feasible")))
    _check("08j_tampered_status_discarded",
           summary.get("status") != "TAMPERED_STATUS", str(summary))
    hedge_metrics = [v for (lab, v) in log2.metrics if "q_hedge_quantized" in lab]
    _check("08k_tampered_quantity_not_displayed",
           all("999" not in str(v) for v in hedge_metrics), str(hedge_metrics))


def test_09_import_rejects_bad_schema_and_secrets():
    for name, payload in (
        ("bad_schema", b'{"schema_version":"bogus/9"}'),
        ("secret_key", json.dumps(
            {"scenario": {"schema_version": "araks.offline.scenario/1", "api_key": "x"}}
        ).encode("utf-8")),
        ("not_json", b"{this is not json"),
    ):
        log, crash = _run({"__upload__": _Upload(payload)})
        _check("09_%s_no_uncontrolled_exception" % name, crash is None, str(crash))
        _check("09_%s_rejection_visible" % name,
               any("Import rejected" in e for e in log.errors), str(log.errors))
        _check("09_%s_no_success_message" % name, not log.successes, str(log.successes))


def test_10_module_switch_does_not_fabricate_feasible():
    log, crash = _run({"module": "C3", "c3": C3_JSON})
    _check("10a_no_crash", crash is None, str(crash))
    action, reason = _classification(log)
    _check("10b_c3_abstains", action == "ABSTAIN", "action=%r" % action)
    _check("10c_estimate_only_flag", "ESTIMATE_ONLY_NOT_EXECUTABLE" in log.all_text(),
           "estimate-only scope flag absent")
    _check("10d_missing_feasible_not_coerced",
           _STATE["calls"] and _STATE["calls"][0]["feasible"] is None,
           str(_STATE["calls"]))


def test_11_sealed_kernel_unchanged_after_all_runs():
    ok, why = _kernel_ok()
    _check("11_kernel_byte_identical", ok, why)


def test_12_no_recorded_failures():
    """FIX-B: must be LAST. Some checks (notably the optional AppTest backend)
    call _record("FAIL", ...) directly without asserting, so a caught-AssertionError
    count alone could report success while a real failure was logged."""
    bad = [(n, d) for (s, n, d) in RESULTS if s == "FAIL"]
    assert not bad, "recorded FAIL entries not surfaced by asserts: %s" % bad


# --------------------------------------------------------------------------
# script runner
# --------------------------------------------------------------------------
TESTS = (
    test_01_default_control_flow,
    test_02_all_seven_modules_route_to_real_adapter,
    test_03_invalid_inputs_fail_safely,
    test_04_known_defect_malformed_tier_text,
    test_05_known_defect_malformed_schedule_text,
    test_06_mandatory_warnings_visible_when_feasible_true,
    test_07_isolated_real_path_probe,
    test_07e_isolated_override_contract_synthetic,
    test_08_export_import_cannot_reuse_tampered_feasible,
    test_09_import_rejects_bad_schema_and_secrets,
    test_10_module_switch_does_not_fabricate_feasible,
    test_11_sealed_kernel_unchanged_after_all_runs,
    test_12_no_recorded_failures,
)


def main():
    print("=" * 78)
    print("ARAKS UI SMOKE — non-visual. Layout/CSS/browser behaviour NOT verified.")
    print("=" * 78)
    ok, why = _kernel_ok()
    if not ok:
        print("BLOCKED:", why)
        return 2
    failures = 0
    for fn in TESTS:
        print("-" * 78)
        print("RUN", fn.__name__)
        try:
            fn()
        except AssertionError as exc:
            failures += 1
            print("TEST FAILED:", fn.__name__, "::", exc)
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print("TEST ERRORED:", fn.__name__, "::", type(exc).__name__, exc)
            traceback.print_exc()
    tally = {}
    for status, _n, _d in RESULTS:
        tally[status] = tally.get(status, 0) + 1
    recorded_fail = tally.get("FAIL", 0)
    print("=" * 78)
    print("BACKENDS:", sorted(BACKENDS_USED))
    print("CHECK TALLY:", tally)
    print("TEST FUNCTIONS FAILED:", failures, "of", len(TESTS))
    print("RECORDED FAIL CHECKS:", recorded_fail)
    print("VISUAL UI VERIFIED: False")
    print("=" * 78)
    return 1 if (failures or recorded_fail) else 0


if __name__ == "__main__":
    sys.exit(main())
