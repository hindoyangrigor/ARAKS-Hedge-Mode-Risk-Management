"""CYCLE-4B (R-30) targeted regression: tab-E report export exception boundary.

Scope: app.py's tab-E try/except ValidationError/else ONLY. The sealed CP20 engine
is read-only; scenario_io.py and presentation.py are not modified. Every
credential-shaped fixture here is a DELIBERATELY FAKE synthetic placeholder. No
real credential appears anywhere in this project.

NON-VISUAL. A clearly-labelled Streamlit stub records the unsafe_allow_html flag,
downloads, previews, metrics, errors and captions. This does NOT prove browser DOM
behaviour, native Streamlit rendering, CSS layout or responsive width.
VISUAL UI VERIFIED: False.

Collection-safe: no import-time engine work, no sys.exit at import. The stub and
the freshly imported app module are installed inside a restoring context manager,
so no other test module can observe them. Each test gets its own app instance,
which also confines monkeypatching of app.build_report / app.export_json /
app.run_module / app.account_diagnostics to that instance. No pytest import:
standalone execution needs only the stdlib plus the project.

Coverage map (required by the Cycle-4B task):
  * build_report raises          -> test 1
  * export_json raises           -> test 2  (proves the try covers BOTH calls)
  * realistic fake-secret input  -> test 3
  * no-echo output               -> test 4
  * escaped rejection display    -> test 5
  * results/scope still visible  -> test 6
  * feasible NOT reinterpreted   -> test 7
  * import uploader unaffected   -> tests 8, 9
  * clean success path           -> tests 10, 11
  * handler scope (no broad catch) -> tests 12, 13
  * branch separation            -> test 14

Standalone: python tests/test_app_export_rejection.py -> exit 0 iff all pass.
"""
from __future__ import annotations

import contextlib
import importlib
import json
import pathlib
import re
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Deliberately FAKE synthetic placeholder. Not a credential.
FAKE_SECRET = "sk-live-THIS_IS_FAKE_NOT_A_REAL_TOKEN"
FAKE_DISTINCTIVE = "THIS_IS_FAKE"

# Synthetic, benign markup probe. Not an exploit; no browser is involved.
MARKUP = "<img src=x onerror=alert(1)>"
MARKUP_ESCAPED = "&lt;img src=x onerror=alert(1)&gt;"

WITHHELD_CAPTION = "Report export was withheld"
NO_REPORT_CAPTION = "No report is produced while inputs are rejected"

MANDATORY_CODES = (
    "THEORETICAL_SIMULATION",
    "NO_PRICE_FORECAST",
    "PARTIAL_SCOPE_SINGLE_SYMBOL",
    "FULL_PATH_CAPITAL_NOT_CERTIFIED",
    "DEPOSIT_IS_NOT_PROFIT",
    "STAGE1_SCOPED_DEPOSIT",
)

KERNEL_SHA256 = "bdd7cfd9d828301cd9bf21a40524926e30d4a7760996ce902268e75501655476"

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


class _St(types.ModuleType):
    """Deterministic, clearly-labelled Streamlit stand-in. NON-VISUAL."""

    __version__ = "0.0.0-araks-export-rejection-stub"

    def __init__(self, log, ov):
        super().__init__("streamlit")
        self._log = log
        self._ov = ov

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def _child(self):
        return _St(self._log, self._ov)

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
    """Install the labelled stub + a fresh app import, then RESTORE both."""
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


def _action(log):
    m = re.search(r"Scenario classification:\s*([A-Z]+)", log.all_text())
    return m.group(1) if m else None


def _metric(log, fragment):
    for label, value in log.metrics:
        if fragment in label:
            return value
    return None


def _assert_no_raw_markup(log):
    for text in log.unsafe_texts():
        assert "<img" not in text, ("raw <img reached an unsafe HTML sink", text[:200])
        assert "<b>x</b>" not in text, ("raw injected <b> reached a sink", text[:200])


def _assert_no_secret_echo(log):
    blob = log.all_text() + "\n".join(log.codes)
    for _label, data, _fn in log.downloads:
        blob += "\n" + str(data)
    assert FAKE_SECRET not in blob, "fake secret echoed into UI output"
    assert FAKE_DISTINCTIVE not in blob, "fake secret substring echoed into UI output"
    assert "NOT_A_REAL_TOKEN" not in blob, "fake secret substring echoed into UI output"


def _raise_validation(field, message):
    from input_models import ValidationError

    def boom(*a, **k):
        raise ValidationError(field, message)
    return boom


def _bare_scenario_bytes():
    from input_models import AccountConfig, ExchangeConfig, ScenarioConfig, scenario_to_dict
    cfg = ScenarioConfig(
        module="M2", P1=90.0, P2=100.0, T_k=50.0, s_dir=1, dD0=40.0,
        account=AccountConfig(P0=100.0, E_base=30.0, R_hist=-50.0, C_ext=40.0,
                              L_max=500.0, q_L=1.0, Pbar_L=100.0,
                              ell_L=20.0, ell_S=20.0),
        exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05))
    return json.dumps(scenario_to_dict(cfg.validated())).encode("utf-8")


def _reject_constant(token):
    raise AssertionError("non-standard JSON literal: %s" % token)


# ---------------------------------------------------------------------------
# 1-2. Each report call is covered separately.
# ---------------------------------------------------------------------------
def test_build_report_rejection_is_displayed_not_raised():
    with mock_app() as (app, log, ov):
        app.build_report = _raise_validation(
            "root.scenario.instrument", "secret-shaped value rejected at this field")
        crash = _run_main(app)
        assert crash is None, ("build_report ValidationError escaped", repr(crash))
        blob = log.all_text()
        assert "INPUT REJECTED — root.scenario.instrument" in blob, blob[:400]
        assert WITHHELD_CAPTION in blob, "no withheld-report explanation"
        assert not log.downloads, "download offered after build_report failure"
        assert not log.codes, "preview rendered after build_report failure"
        _assert_no_raw_markup(log)
    print("test_app_export_rejection: build_report rejection handled, no download/preview")


def test_export_json_rejection_is_displayed_not_raised():
    with mock_app() as (app, log, ov):
        app.export_json = _raise_validation(
            "root.engine_envelope.raw.status", "payload is not strict-JSON serializable")
        crash = _run_main(app)
        assert crash is None, ("export_json ValidationError escaped", repr(crash))
        blob = log.all_text()
        assert "INPUT REJECTED — root.engine_envelope.raw.status" in blob, blob[:400]
        assert WITHHELD_CAPTION in blob, "no withheld-report explanation"
        assert not log.downloads, "download offered after export_json failure"
        assert not log.codes, "preview rendered after export_json failure"
        _assert_no_raw_markup(log)
    print("test_app_export_rejection: export_json rejection handled, no download/preview")


# ---------------------------------------------------------------------------
# 3-5. Realistic fake-secret end-to-end, no echo, escaped display.
# ---------------------------------------------------------------------------
def test_fake_secret_instrument_end_to_end_is_rejected_not_raised():
    with mock_app({"instrument": FAKE_SECRET}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, ("real build_report rejection escaped", repr(crash))
        blob = log.all_text()
        assert "INPUT REJECTED" in blob, "no rejection block"
        assert "root.scenario.instrument" in blob, "field path not named"
        assert WITHHELD_CAPTION in blob, "no withheld-report explanation"
        assert not log.downloads, "download offered for a rejected report payload"
        assert not log.codes, "preview rendered for a rejected report payload"
        _assert_no_secret_echo(log)
        _assert_no_raw_markup(log)
    print("test_app_export_rejection: real fake-secret instrument rejected end-to-end")


def test_export_rejection_never_echoes_secret_value():
    with mock_app({"instrument": FAKE_SECRET}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        _assert_no_secret_echo(log)
        # The scanner's generic reason must be present, not the credential.
        assert "secret-shaped value rejected" in log.all_text(), log.all_text()[:400]
    print("test_app_export_rejection: no secret value or substring echoed anywhere")


def test_export_rejection_message_is_html_escaped():
    with mock_app() as (app, log, ov):
        app.build_report = _raise_validation(MARKUP, MARKUP)
        crash = _run_main(app)
        assert crash is None, repr(crash)
        blob = "\n".join(log.unsafe_texts())
        assert MARKUP_ESCAPED in blob, "escaped probe absent from rejection block"
        _assert_no_raw_markup(log)
    print("test_app_export_rejection: export rejection display escaped exactly once")


# ---------------------------------------------------------------------------
# 6-7. Results, scope flags and engine feasibility are NOT reinterpreted.
# ---------------------------------------------------------------------------
def test_export_rejection_preserves_results_and_scope_flags():
    with mock_app({"instrument": FAKE_SECRET}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        blob = log.all_text()
        for code in MANDATORY_CODES:
            assert code in blob, ("mandatory scope flag disappeared", code)
        assert "Scenario classification:" in blob, "classification not rendered"
        assert len(log.metrics) >= 8, "headline metrics missing: %d" % len(log.metrics)
        assert "not a forecast" in blob.lower()
        assert "no guaranteed recovery" in blob.lower()
    print("test_app_export_rejection: results, metrics and scope flags survive export rejection")


def test_export_rejection_does_not_reinterpret_engine_feasible():
    with mock_app({"instrument": FAKE_SECRET}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        feasible_metric = _metric(log, "Engine feasible (verbatim)")
        assert feasible_metric == "True", ("engine feasible was rewritten", feasible_metric)
        action = _action(log)
        assert action in ("ADD", "REDUCE", "HOLD", "CLOSE"), (
            "successful engine result was relabelled as ABSTAIN by export failure", action)
        assert not log.errors, "envelope was ok, so no st.error should be emitted"
    print("test_app_export_rejection: engine feasible=True preserved; classification unchanged")


# ---------------------------------------------------------------------------
# 8-9. Import uploader remains usable in the same run.
# ---------------------------------------------------------------------------
def test_import_uploader_still_works_after_export_rejection():
    with mock_app({"instrument": FAKE_SECRET,
                   "__upload__": _Upload(_bare_scenario_bytes())}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert any("RE-RUN" in s or "Imported" in s for s in log.successes), log.successes
        summary = None
        for payload in log.jsons:
            if isinstance(payload, dict) and set(payload) == {"module", "feasible", "status"}:
                summary = payload
        assert summary is not None, "import summary not rendered"
        assert summary["module"] == "M2", summary
        assert summary["feasible"] is True, summary
        assert not log.downloads, "export rejection must still withhold the download"
        assert WITHHELD_CAPTION in log.all_text()
        _assert_no_secret_echo(log)
    print("test_app_export_rejection: import uploader unaffected by export rejection")


def test_import_rejection_after_export_rejection_uses_st_error():
    bad = json.dumps({"schema_version": "bogus/9"}).encode("utf-8")
    with mock_app({"instrument": FAKE_SECRET, "__upload__": _Upload(bad)}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert any("Import rejected" in e and "schema_version" in e for e in log.errors), log.errors
        assert "INPUT REJECTED" in log.all_text(), "export rejection block missing"
        assert not log.successes, log.successes
        assert not log.downloads
        _assert_no_secret_echo(log)
        _assert_no_raw_markup(log)
    print("test_app_export_rejection: both rejection paths coexist without a crash")


# ---------------------------------------------------------------------------
# 10-11. Clean success path is unchanged.
# ---------------------------------------------------------------------------
def test_clean_report_path_downloads_exactly_once_with_preview():
    with mock_app() as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, ("clean run crashed", repr(crash))
        assert len(log.downloads) == 1, log.downloads
        assert len(log.codes) == 1, "expected exactly one JSON preview"
        blob = log.all_text()
        assert "INPUT REJECTED" not in blob, blob[:400]
        assert WITHHELD_CAPTION not in blob, "withheld caption on a clean run"
        assert NO_REPORT_CAPTION not in blob, "no-report caption on a clean run"
        label, data, file_name = log.downloads[0]
        assert file_name == "araks_scenario_report.json", file_name
        assert "Download scenario + result JSON" in label, label
        doc = json.loads(data)
        assert doc["kernel"]["sha256"] == KERNEL_SHA256, doc["kernel"]
        assert doc["kernel"]["bytes"] == 414360, doc["kernel"]
    print("test_app_export_rejection: clean path downloads once with unchanged preview")


def test_clean_report_payload_is_strict_json_and_unchanged():
    with mock_app() as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        data = log.downloads[0][1]
        doc = json.loads(data, parse_constant=_reject_constant)
        assert doc["report_schema"] == "araks.offline.report/1", doc["report_schema"]
        assert doc["scenario_schema"] == "araks.offline.scenario/1", doc["scenario_schema"]
        cert = doc["certification"]
        assert cert["production_live_trading"] == "NO-GO", cert
        assert cert["full_path_capital"] == "NOT_CERTIFIED", cert
        assert doc["engine_envelope"]["raw"]["feasible"] is True
        assert "api_key" not in data.lower(), "secret-like key present in export"
    print("test_app_export_rejection: clean payload strict JSON, contracts unchanged")


# ---------------------------------------------------------------------------
# 12-13. Handler scope: engine and diagnostics failures still propagate.
# ---------------------------------------------------------------------------
def test_engine_failure_is_not_swallowed_by_export_handler():
    def boom(*a, **k):
        raise RuntimeError("simulated sealed-kernel failure")

    with mock_app() as (app, log, ov):
        app.run_module = boom
        crash = _run_main(app)
        assert isinstance(crash, RuntimeError), (
            "engine failure was swallowed or relabelled", repr(crash))
        assert "simulated sealed-kernel failure" in str(crash), str(crash)
        assert not log.downloads
    print("test_app_export_rejection: engine RuntimeError still propagates (no broad catch)")


def test_account_diagnostics_failure_is_not_swallowed_by_export_handler():
    def boom(*a, **k):
        raise RuntimeError("simulated diagnostics failure")

    with mock_app() as (app, log, ov):
        app.account_diagnostics = boom
        crash = _run_main(app)
        assert isinstance(crash, RuntimeError), (
            "diagnostics failure was swallowed or relabelled", repr(crash))
        assert "simulated diagnostics failure" in str(crash), str(crash)
        assert not log.downloads
    print("test_app_export_rejection: diagnostics RuntimeError still propagates")


# ---------------------------------------------------------------------------
# 14. Branch separation: early input rejection is NOT the export-rejection path.
# ---------------------------------------------------------------------------
def test_early_input_rejection_uses_no_report_caption_not_withheld_caption():
    with mock_app({"P0": 0.0}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        blob = log.all_text()
        assert "INPUT REJECTED — P0" in blob, blob[:400]
        assert NO_REPORT_CAPTION in blob, "expected the diag-None caption"
        assert WITHHELD_CAPTION not in blob, (
            "export-rejection caption fired on an early input rejection")
        assert _action(log) == "ABSTAIN", _action(log)
        assert not log.downloads
        assert not log.codes
    print("test_app_export_rejection: early-rejection and export-rejection branches distinct")


_TESTS = (
    test_build_report_rejection_is_displayed_not_raised,
    test_export_json_rejection_is_displayed_not_raised,
    test_fake_secret_instrument_end_to_end_is_rejected_not_raised,
    test_export_rejection_never_echoes_secret_value,
    test_export_rejection_message_is_html_escaped,
    test_export_rejection_preserves_results_and_scope_flags,
    test_export_rejection_does_not_reinterpret_engine_feasible,
    test_import_uploader_still_works_after_export_rejection,
    test_import_rejection_after_export_rejection_uses_st_error,
    test_clean_report_path_downloads_exactly_once_with_preview,
    test_clean_report_payload_is_strict_json_and_unchanged,
    test_engine_failure_is_not_swallowed_by_export_handler,
    test_account_diagnostics_failure_is_not_swallowed_by_export_handler,
    test_early_input_rejection_uses_no_report_caption_not_withheld_caption,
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
