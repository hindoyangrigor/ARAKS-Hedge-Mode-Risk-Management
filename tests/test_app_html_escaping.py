"""CYCLE-4A (R-04) targeted regression: dynamic HTML interpolation in app.py.

Scope: app.py's unsafe_allow_html boundary ONLY. The sealed CP20 engine is
read-only; presentation.py and scenario_io.py are asserted byte-unchanged.

NON-VISUAL. This suite uses a clearly-labelled Streamlit stub that records the
unsafe_allow_html flag alongside the markdown text, so static templates can be
distinguished from dynamic sinks. It does NOT prove browser DOM behaviour, XSS
execution, CSS layout or responsive rendering. VISUAL UI VERIFIED: False.

Collection-safe: no import-time engine work, no sys.exit at import. The stub and
the freshly imported app module are installed inside a restoring context manager,
so no other test module can observe them. No pytest import: standalone execution
needs only the stdlib plus the project.

Assertion precision
-------------------
html.escape does NOT escape '=', '(' or ')'. A payload <img src=x onerror=alert(1)>
becomes &lt;img src=x onerror=alert(1)&gt;, so 'onerror=alert(1)' survives as inert
text. Correct assertions are "no raw <img" and "&lt;img present". A blanket
"'<' not in html" assertion would be WRONG because the static div/b/br/i styling
must remain.

st.subheader is a SAFE Streamlit heading, NOT an unsafe HTML sink. The two
scope_panel tests below therefore assert the heading tuple separately and inspect
only log.unsafe_texts() for the escaped <div class="araks-scope"> blocks. This was
an independently verified correction to the original Cycle-4A draft and is
preserved verbatim here.

CYCLE-4B UPDATE (R-30) — exactly ONE characterization test INVERTED together with
the source repair:
  * test_r30_export_handler_still_missing_current_defect -> renamed
    test_r30_export_rejection_is_handled_not_raised and INVERTED. Tab E now has a
    scoped try/except ValidationError/else around build_report + export_json, so a
    credential-shaped user value produces an escaped rejection display with NO
    download and NO preview instead of an unhandled exception.
All other 20 tests are unchanged. The inverted test was NOT deleted, skipped or
xfailed; it now requires the repaired behaviour.

Standalone: python tests/test_app_html_escaping.py -> exit 0 iff all pass.
"""
from __future__ import annotations

import contextlib
import hashlib
import html
import importlib
import json
import pathlib
import re
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Synthetic, benign markup probe. Not an exploit; no browser is involved.
MARKUP = "<img src=x onerror=alert(1)>"
MARKUP_ESCAPED = "&lt;img src=x onerror=alert(1)&gt;"
ALL_SPECIAL = "& < > \" '"
ALL_SPECIAL_ESCAPED = "&amp; &lt; &gt; &quot; &#x27;"

# Deliberately FAKE synthetic placeholder. Not a credential.
FAKE_SECRET = "sk-live-THIS_IS_FAKE_NOT_A_REAL_TOKEN"

MANDATORY_CODES = (
    "THEORETICAL_SIMULATION",
    "NO_PRICE_FORECAST",
    "PARTIAL_SCOPE_SINGLE_SYMBOL",
    "FULL_PATH_CAPITAL_NOT_CERTIFIED",
    "DEPOSIT_IS_NOT_PROFIT",
    "STAGE1_SCOPED_DEPOSIT",
)

ACCEPTED_HASHES = {
    "presentation.py": "399f0013a411f0361048005cabc86bca07b0e1b1f7481d9198608f8a89226b2e",
    "scenario_io.py": "500d5cd03684a0acad859320bda45dcd6c4d1842678202ad478d27fa12600844",
}

_ALIAS = {
    "Maintenance tiers": "tiers",
    "exact_schedule": "exact_schedule",
    "Instrument label": "instrument",
    "Capital input mode": "capital_input_mode",
    "Model / venue mode": "venue_mode",
    "Wallet Balance": "wallet_input",
    "Core / active side": "s_dir",
    "M1 mode": "m1_mode",
    "Module": "module",
    "P0": "P0",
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


class _Stop(Exception):
    """Mirrors Streamlit's StopException."""


class _Log:
    def __init__(self):
        self.markdown = []      # (text, unsafe_allow_html)
        self.errors = []
        self.captions = []
        self.infos = []
        self.successes = []
        self.downloads = []
        self.jsons = []
        self.codes = []
        self.tables = []
        self.metrics = []

    def texts(self):
        return [t for t, _u in self.markdown]

    def unsafe_texts(self):
        return [t for t, u in self.markdown if u]

    def all_text(self):
        return "\n".join(self.texts() + self.errors + self.captions
                         + self.infos + self.successes)

    def clear(self):
        for attr in ("markdown", "errors", "captions", "infos", "successes",
                     "downloads", "jsons", "codes", "tables", "metrics"):
            getattr(self, attr).clear()


class _St(types.ModuleType):
    """Deterministic, clearly-labelled Streamlit stand-in. NON-VISUAL."""

    __version__ = "0.0.0-araks-html-escaping-stub"

    def __init__(self, log, ov):
        super().__init__("streamlit")
        self._log = log
        self._ov = ov

    # context-manager behaviour for columns / tabs / expander
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def _child(self):
        return _St(self._log, self._ov)

    # layout
    def set_page_config(self, **k):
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

    # text -- markdown RECORDS THE unsafe_allow_html FLAG
    def markdown(self, body="", unsafe_allow_html=False, **k):
        self._log.markdown.append((str(body), bool(unsafe_allow_html)))

    def title(self, body="", **k):
        self._log.markdown.append((str(body), False))

    def header(self, body="", **k):
        self._log.markdown.append((str(body), False))

    def subheader(self, body="", **k):
        self._log.markdown.append((str(body), False))

    def caption(self, body="", **k):
        self._log.captions.append(str(body))

    def write(self, *a, **k):
        self._log.markdown.append((" ".join(str(x) for x in a), False))

    def error(self, body="", **k):
        self._log.errors.append(str(body))

    def warning(self, body="", **k):
        self._log.errors.append(str(body))

    def info(self, body="", **k):
        self._log.infos.append(str(body))

    def success(self, body="", **k):
        self._log.successes.append(str(body))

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

    # widgets -- deliberately NOT clamped: invalid values must reach validators
    def _val(self, label, default):
        return self._ov.get(_key(label), default)

    def selectbox(self, label, options, index=0, format_func=None, help=None, **k):
        opts = list(options)
        v = self._val(label, opts[index] if opts else None)
        return v if v in opts else (opts[index] if opts else None)

    def radio(self, label, options, index=0, **k):
        return self.selectbox(label, options, index=index)

    def text_input(self, label, value="", **k):
        return self._val(label, value)

    def text_area(self, label, value="", height=None, **k):
        return self._val(label, value)

    def number_input(self, label, value=None, min_value=None, max_value=None,
                     step=None, format=None, **k):
        return self._val(label, value)

    def checkbox(self, label, value=False, **k):
        return bool(self._val(label, value))

    def file_uploader(self, label, type=None, **k):
        return self._ov.get("__upload__")

    def download_button(self, label, data, file_name=None, mime=None, **k):
        self._log.downloads.append((str(label), data, file_name))
        return False

    def button(self, label, **k):
        return False

    def stop(self):
        raise _Stop()

    def rerun(self):
        raise _Stop()

    # caching
    @staticmethod
    def _memo(fn):
        box = {}

        def wrap(*a, **k):
            ck = (a, tuple(sorted(k.items())))
            if ck not in box:
                box[ck] = fn(*a, **k)
            return box[ck]
        wrap.__wrapped__ = fn
        return wrap

    def cache_resource(self, fn=None, **k):
        return self._memo if fn is None else self._memo(fn)

    def cache_data(self, fn=None, **k):
        return self.cache_resource(fn, **k)

    def cache(self, fn=None, **k):
        return self.cache_data(fn, **k)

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


@contextlib.contextmanager
def mock_app(overrides=None):
    """Install the labelled stub + a fresh app import, then RESTORE both.

    Restoration is unconditional (finally), including on assertion failure, so
    no other test module can observe this double. Each test gets its own app
    module instance, which also confines any monkeypatching of app.classify /
    app.scope_flags to that instance.
    """
    saved_st = sys.modules.get("streamlit")
    saved_app = sys.modules.get("app")
    log = _Log()
    ov = dict(overrides or {})
    sys.modules["streamlit"] = _St(log, ov)
    sys.modules.pop("app", None)
    try:
        app = importlib.import_module("app")
        yield app, log, ov
    finally:
        sys.modules.pop("app", None)
        if saved_app is not None:
            sys.modules["app"] = saved_app
        if saved_st is None:
            sys.modules.pop("streamlit", None)
        else:
            sys.modules["streamlit"] = saved_st


def _run_main(app):
    try:
        app.main()
    except _Stop:
        return None
    except Exception as exc:  # noqa: BLE001 - an escape IS a finding
        return exc
    return None


def _cfg():
    from input_models import AccountConfig, ExchangeConfig, ScenarioConfig
    return ScenarioConfig(
        module="M2", P1=90.0, P2=100.0, T_k=50.0, s_dir=1, dD0=40.0,
        account=AccountConfig(P0=100.0, E_base=30.0, R_hist=-50.0, C_ext=40.0,
                              L_max=500.0, q_L=1.0, Pbar_L=100.0,
                              ell_L=20.0, ell_S=20.0),
        exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05))


def _err_env():
    return {"ok": False, "module": "M2", "method": "solve_m2_oscillatory", "raw": None,
            "error": {"kind": "INPUT_VALIDATION", "field": "instrument", "message": "x"},
            "kernel_digest": "0" * 64}


def _m2_env():
    return {"ok": True, "module": "M2", "method": "solve_m2_oscillatory", "error": None,
            "kernel_digest": "0" * 64,
            "raw": {"feasible": True, "status": "EXECUTABLE_AND_PATH_SAFE",
                    "q_hedge_quantized": 2.341, "dq_core_quantized": 2.713}}


def _action(log):
    m = re.search(r"Scenario classification:\s*([A-Z]+)", log.all_text())
    return m.group(1) if m else None


def _assert_no_raw_markup(log):
    """No unsafe markdown call may carry the raw probe. Static templates never do."""
    for text in log.unsafe_texts():
        assert "<img" not in text, ("raw <img reached an unsafe HTML sink", text[:200])
        assert "<b>x</b>" not in text, ("raw injected <b> reached a sink", text[:200])


# ---------------------------------------------------------------------------
# 1. The helper is exactly stdlib html.escape(..., quote=True).
# ---------------------------------------------------------------------------
def test_esc_helper_matches_stdlib_html_escape():
    with mock_app() as (app, log, ov):
        for value in (MARKUP, ALL_SPECIAL, "plain text", "A & B", "", 0, 1.5, True, None,
                      {"a": 1}, ["x"], "0 <= dD0 <= C_ext", "a -> b"):
            assert app._esc(value) == html.escape(str(value), quote=True), repr(value)
        assert app._esc(MARKUP) == MARKUP_ESCAPED
        assert app._esc(ALL_SPECIAL) == ALL_SPECIAL_ESCAPED
    print("test_app_html_escaping: _esc == html.escape(str(v), quote=True)")


# ---------------------------------------------------------------------------
# 2-6. Sink 1: _show_rejection (user-originated field_name + message).
# ---------------------------------------------------------------------------
def test_show_rejection_escapes_message_markup():
    from input_models import ValidationError
    with mock_app() as (app, log, ov):
        log.clear()
        app._show_rejection(ValidationError("instrument", MARKUP))
        assert len(log.markdown) == 1, log.markdown
        text, unsafe = log.markdown[0]
        assert unsafe is True
        assert text == ('<div class="araks-stop"><b>INPUT REJECTED — instrument</b><br>'
                        + MARKUP_ESCAPED + '</div>'), text
        _assert_no_raw_markup(log)
    print("test_app_html_escaping: _show_rejection message escaped exactly")


def test_show_rejection_escapes_field_name_markup():
    from input_models import ValidationError
    with mock_app() as (app, log, ov):
        log.clear()
        app._show_rejection(ValidationError("<b>x</b>", "benign message"))
        text, unsafe = log.markdown[0]
        assert unsafe is True
        assert "&lt;b&gt;x&lt;/b&gt;" in text, text
        assert "INPUT REJECTED — &lt;b&gt;x&lt;/b&gt;" in text, text
        assert "benign message" in text, text
        _assert_no_raw_markup(log)
    print("test_app_html_escaping: _show_rejection field_name escaped")


def test_show_rejection_escapes_all_five_special_characters():
    from input_models import ValidationError
    with mock_app() as (app, log, ov):
        log.clear()
        app._show_rejection(ValidationError(ALL_SPECIAL, ALL_SPECIAL))
        text, _unsafe = log.markdown[0]
        assert text.count(ALL_SPECIAL_ESCAPED) == 2, text
        assert "&amp;" in text and "&lt;" in text and "&gt;" in text
        assert "&quot;" in text and "&#x27;" in text
    print("test_app_html_escaping: & < > \" ' all escaped in both field and message")


def test_show_rejection_does_not_double_escape_benign_text():
    from input_models import ValidationError
    with mock_app() as (app, log, ov):
        log.clear()
        app._show_rejection(ValidationError("P0", "A & B must be strictly positive"))
        text, _unsafe = log.markdown[0]
        assert "A &amp; B must be strictly positive" in text, text
        assert "&amp;amp;" not in text, ("double escaping detected", text)
        assert "INPUT REJECTED — P0" in text, text
    print("test_app_html_escaping: benign text escaped exactly once, stays readable")


def test_show_rejection_preserves_static_template():
    from input_models import ValidationError
    with mock_app() as (app, log, ov):
        log.clear()
        app._show_rejection(ValidationError("tiers", MARKUP))
        text, unsafe = log.markdown[0]
        assert unsafe is True
        assert text.startswith('<div class="araks-stop"><b>INPUT REJECTED — '), text
        assert "</b><br>" in text and text.endswith("</div>"), text
    print("test_app_html_escaping: static araks-stop div/b/br styling preserved")


# ---------------------------------------------------------------------------
# 7-8. Sink 2: scope_panel (engine-derived code + detail).
# ---------------------------------------------------------------------------
def test_scope_panel_escapes_dynamic_code_and_detail():
    with mock_app() as (app, log, ov):
        app.scope_flags = lambda c, e: [{"code": MARKUP, "detail": MARKUP}]
        log.clear()
        app.scope_panel(_cfg(), {"ok": True, "raw": {}})
        # st.subheader is safe Streamlit output, not an unsafe HTML sink.
        assert ("Certification scope (always visible)", False) in log.markdown
        unsafe_rows = log.unsafe_texts()
        assert len(unsafe_rows) == 1, log.markdown
        text = unsafe_rows[0]
        assert text == ('<div class="araks-scope"><b>' + MARKUP_ESCAPED
                        + '</b><br>' + MARKUP_ESCAPED + '</div>'), text
        _assert_no_raw_markup(log)
    print("test_app_html_escaping: scope_panel code and detail escaped exactly")


def test_scope_panel_real_mandatory_codes_still_visible():
    with mock_app() as (app, log, ov):
        log.clear()
        app.scope_panel(_cfg(), _m2_env())
        blob = "\n".join(log.texts())
        for code in MANDATORY_CODES:
            assert code in blob, ("mandatory scope code disappeared", code)
        # A heading rendered by st.subheader is safe; inspect ONLY unsafe blocks.
        assert ("Certification scope (always visible)", False) in log.markdown
        unsafe_rows = log.unsafe_texts()
        assert len(unsafe_rows) >= 1, log.markdown
        for text in unsafe_rows:
            assert text.startswith('<div class="araks-scope"><b>'), text
            assert "</b><br>" in text and text.endswith("</div>"), text
        # '<=' in the DEPOSIT_IS_NOT_PROFIT detail is now escaped, exactly once.
        assert "0 &lt;= dD0 &lt;= C_ext" in blob, blob[:400]
        assert "&amp;lt;" not in blob, "double escaping in scope detail"
    print("test_app_html_escaping: real scope codes visible; detail escaped once")


# ---------------------------------------------------------------------------
# 9-12. Sink 3: results_panel (colour attribute, action, reason).
# ---------------------------------------------------------------------------
def test_results_panel_escapes_dynamic_reason():
    with mock_app() as (app, log, ov):
        app.classify = lambda c, e: {"action": "ADD", "basis": "SYNTHETIC", "reason": MARKUP}
        log.clear()
        app.results_panel(_cfg(), _err_env(), None)
        cls_text = log.unsafe_texts()[0]
        assert MARKUP_ESCAPED in cls_text, cls_text
        assert "Scenario classification: ADD</b><br>" in cls_text, cls_text
        assert '<div class="araks-ok">' in cls_text, cls_text
        _assert_no_raw_markup(log)
    print("test_app_html_escaping: results_panel reason escaped")


def test_results_panel_escapes_action_and_keeps_colour_literal():
    with mock_app() as (app, log, ov):
        app.classify = lambda c, e: {"action": MARKUP, "basis": "SYNTHETIC", "reason": "r"}
        log.clear()
        app.results_panel(_cfg(), _err_env(), None)
        text = log.unsafe_texts()[0]
        # Hostile action is not in the green vocabulary -> araks-stop, escaped.
        assert '<div class="araks-stop">' in text, text
        assert "Scenario classification: " + MARKUP_ESCAPED + "</b><br>" in text, text
        # The class attribute must be one of the two safe literals, never injected.
        m = re.search(r'<div class="([^"]*)">', text)
        assert m is not None and m.group(1) in ("araks-ok", "araks-stop"), text
        _assert_no_raw_markup(log)
    print("test_app_html_escaping: action escaped; class attribute stays a safe literal")


def test_results_panel_benign_reason_readable_and_singly_escaped():
    with mock_app() as (app, log, ov):
        log.clear()
        cls = app.results_panel(_cfg(), _m2_env(), None)
        assert cls["action"] == "ADD", cls
        text = log.unsafe_texts()[0]
        assert '<div class="araks-ok">' in text, text
        assert "gross planned additions 5.054" in text, text
        # presentation emits ' -> '; escaping renders it inert but readable.
        assert "-&gt; stage-1 SHORT lots 2.341" in text, text
        assert "&amp;gt;" not in text, "double escaping in classification reason"
        assert ("<i>Mechanical function of engine fields — not a forecast or "
                "recommendation.</i>") in text, text
    print("test_app_html_escaping: benign M2 reason readable, escaped exactly once")


def test_results_panel_error_branch_still_uses_st_error():
    with mock_app() as (app, log, ov):
        log.clear()
        env = _err_env()
        env["error"] = {"kind": "INPUT_VALIDATION", "field": "P0", "message": MARKUP}
        app.classify = lambda c, e: {"action": "ABSTAIN", "basis": "NO_ENGINE_RESULT",
                                     "reason": "No engine result"}
        app.results_panel(_cfg(), env, None)
        assert any("INPUT_VALIDATION" in e and "P0" in e for e in log.errors), log.errors
        # st.error is NOT an unsafe-HTML sink; the raw probe there is expected.
        _assert_no_raw_markup(log)
    print("test_app_html_escaping: st.error branch unchanged (not an unsafe-HTML sink)")


# ---------------------------------------------------------------------------
# 13. Static CSS and banner must NOT be escaped.
# ---------------------------------------------------------------------------
def test_static_css_and_banner_are_not_escaped():
    with mock_app() as (app, log, ov):
        # Module import already emitted the CSS block.
        css_calls = [t for t, u in log.markdown if u and "<style>" in t]
        assert len(css_calls) == 1, "static CSS block missing or escaped"
        css = css_calls[0]
        assert ".araks-stop { background:#fdecea;" in css, css[:200]
        assert "&lt;style&gt;" not in css, "static CSS was escaped"
        assert "&quot;" not in css and "&#x27;" not in css, "static CSS was escaped"
        log.clear()
        app.banner()
        assert len(log.markdown) == 1
        text, unsafe = log.markdown[0]
        assert unsafe is True
        assert text.startswith('<div class="araks-banner"><b>OFFLINE THEORETICAL SIMULATION'), text
        assert "NOT A TRADING BOT.</b>" in text, text
        assert "No guaranteed recovery or profit.</div>" in text, text
        assert "&lt;div" not in text and "&quot;" not in text, "banner was escaped"
    print("test_app_html_escaping: static CSS + safety banner byte-preserved, not escaped")


# ---------------------------------------------------------------------------
# 14-16. End-to-end nonvisual stub pathways: user text -> error -> HTML.
# ---------------------------------------------------------------------------
def test_end_to_end_markup_in_numeric_field_is_escaped():
    with mock_app({"P0": MARKUP}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, ("uncontrolled exception", repr(crash))
        blob = "\n".join(log.texts())
        assert "INPUT REJECTED — P0" in blob, blob[:400]
        assert MARKUP_ESCAPED in blob, "escaped probe absent from rejection block"
        _assert_no_raw_markup(log)
        assert _action(log) == "ABSTAIN", _action(log)
        assert not log.downloads, "a report was offered for rejected input"
    print("test_app_html_escaping: markup in P0 escaped end-to-end; ABSTAIN; no report")


def test_end_to_end_markup_in_tier_text_is_escaped():
    with mock_app({"tiers": "100," + MARKUP + ",0"}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, ("uncontrolled exception", repr(crash))
        blob = "\n".join(log.texts())
        assert "INPUT REJECTED — tiers" in blob, blob[:400]
        assert MARKUP_ESCAPED in blob, "escaped probe absent"
        _assert_no_raw_markup(log)
        assert _action(log) == "ABSTAIN", _action(log)
        assert not log.downloads
    print("test_app_html_escaping: markup in tier text escaped end-to-end")


def test_end_to_end_markup_in_schedule_text_is_escaped():
    with mock_app({"exact_schedule": "0.0001," + MARKUP}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, ("uncontrolled exception", repr(crash))
        blob = "\n".join(log.texts())
        assert "INPUT REJECTED — exact_schedule" in blob, blob[:400]
        assert MARKUP_ESCAPED in blob, "escaped probe absent"
        _assert_no_raw_markup(log)
        assert _action(log) == "ABSTAIN", _action(log)
        assert not log.downloads
    print("test_app_html_escaping: markup in schedule text escaped end-to-end")


# ---------------------------------------------------------------------------
# 17-19. Import path, exhaustive sink scan, and the clean happy path.
# ---------------------------------------------------------------------------
def test_import_rejection_uses_st_error_not_unsafe_html():
    payload = json.dumps({"schema_version": MARKUP}).encode("utf-8")
    with mock_app({"__upload__": _Upload(payload)}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, ("uncontrolled exception", repr(crash))
        assert any("Import rejected" in e and "schema_version" in e for e in log.errors), log.errors
        assert not log.successes, log.successes
        # The import rejection goes to st.error, which is not an unsafe-HTML sink.
        _assert_no_raw_markup(log)
    print("test_app_html_escaping: import rejection still uses st.error, unchanged")


def test_no_hostile_markup_in_any_unsafe_markdown_call():
    scenarios = (
        {"P0": MARKUP},
        {"tiers": "100," + MARKUP + ",0"},
        {"exact_schedule": "0.0001," + MARKUP},
        {"module": "M1", "a_list": "0.02," + MARKUP},
        {"module": "C1", "stages": "[{not json"},
        {"module": "C3", "c3": "{oops"},
        {"n_f": MARKUP},
        {},
    )
    for ov in scenarios:
        with mock_app(ov) as (app, log, _o):
            crash = _run_main(app)
            assert crash is None, (ov, repr(crash))
            _assert_no_raw_markup(log)
            for text in log.unsafe_texts():
                assert "onerror=alert" not in text or "&lt;img" in text, (
                    "inert-text invariant violated", text[:200])
    print("test_app_html_escaping: %d scenarios, zero raw probes in any unsafe sink"
          % len(scenarios))


def test_clean_default_run_still_offers_report():
    with mock_app() as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, ("clean default run crashed", repr(crash))
        assert len(log.downloads) == 1, log.downloads
        assert _action(log) in ("ADD", "REDUCE", "HOLD", "CLOSE", "ABSTAIN"), _action(log)
        blob = log.all_text()
        for code in MANDATORY_CODES:
            assert code in blob, code
        assert "not a forecast" in blob.lower()
        assert "no guaranteed recovery" in blob.lower()
        assert "INPUT REJECTED" not in blob
    print("test_app_html_escaping: clean run unchanged; report offered; warnings intact")


# ---------------------------------------------------------------------------
# 20. R-30 REPAIRED in Cycle 4B. This characterization was INVERTED together
#     with the tab-E handler. It was NOT deleted, skipped or xfailed.
# ---------------------------------------------------------------------------
def test_r30_export_rejection_is_handled_not_raised():
    """R-30 REPAIRED: tab E now catches ValidationError from build_report/export_json.

    BEFORE (Cycle 4A): a credential-shaped user value made build_report raise and
    the exception escaped app.main(). This test then asserted the crash existed.
    AFTER  (Cycle 4B): a scoped try/except ValidationError/else displays an
    escaped, field-specific rejection and offers NO download and NO preview.

    The fixture is a deliberately FAKE synthetic placeholder, not a credential.
    Neither the value nor a distinctive substring may appear in any output.
    """
    with mock_app({"instrument": FAKE_SECRET}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, ("R-30 regression: exception escaped app.main()", repr(crash))
        blob = log.all_text()
        assert "INPUT REJECTED" in blob, "no rejection block rendered for export failure"
        assert "root.scenario.instrument" in blob, "offending field path not named"
        assert not log.downloads, "a report download was offered despite export rejection"
        assert not log.codes, "a JSON preview was rendered despite export rejection"
        assert "THIS_IS_FAKE" not in blob, "fake secret substring echoed into UI text"
        assert FAKE_SECRET not in blob, "fake secret echoed into UI text"
        for text in log.codes:
            assert FAKE_SECRET not in text, "fake secret echoed into preview"
        _assert_no_raw_markup(log)
    print("test_app_html_escaping: R-30 REPAIRED — export rejection handled, no download/preview")


# ---------------------------------------------------------------------------
# 21. Integrity: the two modules 4A/4B must not touch are byte-identical.
# ---------------------------------------------------------------------------
def test_presentation_and_scenario_io_are_byte_unchanged():
    for rel, want in ACCEPTED_HASHES.items():
        p = ROOT / rel
        assert p.is_file(), ("missing canonical module", rel)
        got = hashlib.sha256(p.read_bytes()).hexdigest()
        assert got == want, ("Cycle 4A/4B must not modify " + rel, got, want)
    print("test_app_html_escaping: presentation.py and scenario_io.py byte-unchanged")


_TESTS = (
    test_esc_helper_matches_stdlib_html_escape,
    test_show_rejection_escapes_message_markup,
    test_show_rejection_escapes_field_name_markup,
    test_show_rejection_escapes_all_five_special_characters,
    test_show_rejection_does_not_double_escape_benign_text,
    test_show_rejection_preserves_static_template,
    test_scope_panel_escapes_dynamic_code_and_detail,
    test_scope_panel_real_mandatory_codes_still_visible,
    test_results_panel_escapes_dynamic_reason,
    test_results_panel_escapes_action_and_keeps_colour_literal,
    test_results_panel_benign_reason_readable_and_singly_escaped,
    test_results_panel_error_branch_still_uses_st_error,
    test_static_css_and_banner_are_not_escaped,
    test_end_to_end_markup_in_numeric_field_is_escaped,
    test_end_to_end_markup_in_tier_text_is_escaped,
    test_end_to_end_markup_in_schedule_text_is_escaped,
    test_import_rejection_uses_st_error_not_unsafe_html,
    test_no_hostile_markup_in_any_unsafe_markdown_call,
    test_clean_default_run_still_offers_report,
    test_r30_export_rejection_is_handled_not_raised,
    test_presentation_and_scenario_io_are_byte_unchanged,
)


def _standalone() -> int:
    failed = 0
    for fn in _TESTS:
        try:
            fn()
            print("PASS", fn.__name__)
        except AssertionError as exc:
            failed += 1
            print("FAIL", fn.__name__, "::", exc)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("ERRORED", fn.__name__, "::", type(exc).__name__, exc)
    print("TOTAL %d tests, %d failed" % (len(_TESTS), failed))
    print("VISUAL UI VERIFIED: False")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(_standalone())
