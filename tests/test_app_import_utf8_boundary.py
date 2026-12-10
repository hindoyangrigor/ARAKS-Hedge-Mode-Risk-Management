"""CYCLE-4C (R-38) targeted regression: malformed UTF-8 uploaded JSON in tab E.

Scope: app.py's strict UTF-8 upload-decode boundary ONLY. The sealed CP20 engine
is read-only; scenario_io.py, presentation.py, adapter.py and input_models.py are
asserted byte-unchanged. Every credential-shaped fixture here is a DELIBERATELY
FAKE synthetic placeholder. No real credential appears anywhere in this project.

NON-VISUAL. A clearly-labelled Streamlit stub records the unsafe_allow_html flag,
downloads, previews, metrics, errors, successes and JSON payloads. This does NOT
prove browser DOM behaviour, native Streamlit rendering, CSS layout or responsive
width. VISUAL UI VERIFIED: False.

REAL ENGINE. mock_app imports the real app module, whose load_kernel() builds a
real hash-gated Kernel(). The import spy DELEGATES to the real
scenario_io.import_and_rerun, so every "valid import" test is genuinely
end-to-end against the sealed CP20 kernel. No financial engine is stubbed.

Collection-safe: no import-time engine work, no sys.exit at import. The stub and
the freshly imported app module are installed inside a restoring context manager,
so no other test module can observe them. Each test gets its own app instance,
which also confines monkeypatching of app.import_and_rerun to that instance.
No pytest import: standalone execution needs only the stdlib plus the project.

CRITICAL COUNTING DISTINCTION
-----------------------------
The import spy counts app.import_and_rerun calls, NOT app.run_module calls. The
valid current-scenario calculation legitimately calls run_module once BEFORE
tab E is reached, so a whole-app run_module count can never be zero. Likewise an
invalid upload must NOT suppress the independent, already-valid current-scenario
export button: downloads == 1 is the CORRECT expectation there, not zero.

UTF-16 WITHOUT BOM
------------------
'{"a": 1}'.encode("utf-16-le") consists only of bytes < 0x80, which are all
individually valid UTF-8. Strict decoding therefore SUCCEEDS and yields a string
containing NUL characters; json.loads then rejects it. That case is still refused,
but through the existing JSON handler, so its test asserts rejection without
claiming a decode-boundary spy count of zero. BOM'd UTF-16/UTF-32 payloads do fail
at the decode boundary and are asserted with spy == 0.

Standalone: python tests/test_app_import_utf8_boundary.py -> exit 0 iff all pass.
"""
from __future__ import annotations

import contextlib
import hashlib
import importlib
import json
import pathlib
import re
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adapter import Kernel, run_module, account_diagnostics
from input_models import (SCHEMA_VERSION, AccountConfig, ExchangeConfig, ScenarioConfig,
                          ValidationError, scenario_to_dict)
from presentation import classify, scope_flags
import scenario_io as io

# Deliberately FAKE synthetic placeholder. Not a credential.
FAKE_SECRET = "sk-live-THIS_IS_FAKE_NOT_A_REAL_TOKEN"
FAKE_DISTINCTIVE = "THIS_IS_FAKE"

# Synthetic, benign markup probe. Not an exploit; no browser is involved.
MARKUP = "<img src=x onerror=alert(1)>"
MARKUP_ESCAPED = "&lt;img src=x onerror=alert(1)&gt;"

UTF8_MESSAGE = "uploaded file must be valid UTF-8 JSON text"
WITHHELD_CAPTION = "Report export was withheld"
NO_REPORT_CAPTION = "No report is produced while inputs are rejected"

KERNEL_SHA256 = "bdd7cfd9d828301cd9bf21a40524926e30d4a7760996ce902268e75501655476"
KERNEL_BYTES = 414360

# Pre-edit APPROVED hashes of everything this cycle must not modify.
READ_ONLY_HASHES = {
    "engine/CP20_M2_POST_REENTRY_CANDIDATE.py": KERNEL_SHA256,
    "scenario_io.py": "500d5cd03684a0acad859320bda45dcd6c4d1842678202ad478d27fa12600844",
    "presentation.py": "399f0013a411f0361048005cabc86bca07b0e1b1f7481d9198608f8a89226b2e",
    "adapter.py": "cbd04e2bcf318dd4d92321ba23f83d0e0e04f8ae5882a49c24ea4ef4bd4b453f",
    "input_models.py": "f4d36aece9b00286f87c8a2590270143a93dcc685d0cdd119b5d46943ecf1f06",
    "pytest.ini": "01691a7452e4da21eaf540849cc112dad0784f21c23df989514db626e37b8dfe",
    "tests/conftest.py": "d60001d497eb55550787a3ce23ec6f7ee33bfd1f8c16d7de5be0c75a1c25c954",
    "requirements.txt": "0ac21f7dca908d1b25fcb221b1c318cbdb2d003badb44206c81ffc4aefda3ff3",
    "requirements-dev.txt": "8636f9ab1a075be9f3039e2a6471837259c4f36b625bcaf7a3d9a1edd2419c6d",
    "tests/test_app_export_rejection.py": "63b38697abdc8b532a9f07ca54a95c2672d60159d7222769b9dc93ee024c2e01",
    "tests/test_app_html_escaping.py": "f9e56e5c8851bffcc6690262868bc47cf35be591f4d5e4e0876a062ca3c3a35c",
    "tests/test_app_input_handling.py": "97828789bdafa208ba76c68ade61966f594b5d9f1536f8cdfe157bc359d850b2",
    "tests/test_ui_smoke.py": "77dd9e6dd3194ba7869878eaec0cdffed433053acb2e3c9166b5ca2805fa5c48",
}

# Every payload below MUST fail bytes.decode("utf-8", errors="strict").
INVALID_UTF8_CASES = (
    ("ff_fe_00", b"\xff\xfe\x00"),
    ("truncated_two_byte", b'{"instrument": "\xc3"'),
    ("bad_continuation", b'{"instrument": "\xc3\x28"}'),
    ("invalid_inside_json", b'{"schema_version": "araks.offline.scenario/1", "instrument": "\xff"}'),
    ("lone_continuation", b'{"a": "\x80"}'),
    ("overlong_encoding", b'{"a": "\xc0\xaf"}'),
    ("utf16le_bom", b"\xff\xfe" + '{"a": 1}'.encode("utf-16-le")),
    ("utf16be_bom", b"\xfe\xff" + '{"a": 1}'.encode("utf-16-be")),
    ("utf32le_bom", b"\xff\xfe\x00\x00" + '{"a": 1}'.encode("utf-32-le")),
    ("utf32be_bom", b"\x00\x00\xfe\xff" + '{"a": 1}'.encode("utf-32-be")),
)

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

    __version__ = "0.0.0-araks-import-utf8-stub"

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


def _install_import_spy(app):
    """Count app.import_and_rerun calls and record the exact text received.

    DELEGATES to the real function, so a valid import is a genuine sealed-kernel
    round trip. This is deliberately NOT a run_module spy: the valid
    current-scenario calculation calls run_module once before tab E.
    """
    calls = []
    texts = []
    real = app.import_and_rerun

    def spy(text, kernel, run_module_fn, account_diagnostics_fn):
        calls.append(1)
        texts.append(text)
        return real(text, kernel, run_module_fn, account_diagnostics_fn)

    app.import_and_rerun = spy
    return calls, texts


def _import_summary(log):
    for payload in log.jsons:
        if isinstance(payload, dict) and set(payload) == {"module", "feasible", "status"}:
            return payload
    return None


def _import_errors(log):
    return [e for e in log.errors if "Import rejected" in e]


def _action(log):
    m = re.search(r"Scenario classification:\s*([A-Z]+)", log.all_text())
    return m.group(1) if m else None


def _assert_no_raw_markup(log):
    for text in log.unsafe_texts():
        assert "<img" not in text, ("raw <img reached an unsafe HTML sink", text[:200])


def _assert_no_payload_echo(log):
    """No uploaded byte payload, hex dump, codec repr or fake secret may appear."""
    blob = log.all_text() + "\n".join(log.codes)
    for _label, data, _fn in log.downloads:
        blob += "\n" + str(data)
    for banned in (FAKE_SECRET, FAKE_DISTINCTIVE, "NOT_A_REAL_TOKEN",
                   "0xff", "0xfe", "0x80", "0xc3", "0xc0",
                   "codec can't decode", "invalid start byte",
                   "invalid continuation byte", "unexpected end of data",
                   "UnicodeDecodeError", "\\xff", "\\xfe", "\\x80", "\\xc3"):
        assert banned not in blob, ("uploaded payload detail leaked", banned)


def base_cfg():
    return ScenarioConfig(
        module="M2", P1=90.0, P2=100.0, T_k=50.0, s_dir=1, dD0=40.0,
        account=AccountConfig(P0=100.0, E_base=30.0, R_hist=-50.0, C_ext=40.0,
                              L_max=500.0, q_L=1.0, Pbar_L=100.0,
                              ell_L=20.0, ell_S=20.0),
        exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05))


def bare_scenario_text(cfg=None):
    return json.dumps(scenario_to_dict((cfg or base_cfg()).validated()))


def bare_scenario_bytes(cfg=None):
    return bare_scenario_text(cfg).encode("utf-8")


# ---------------------------------------------------------------------------
# 1-4. Invalid byte sequences: no crash, one rejection, import never reached.
# ---------------------------------------------------------------------------
def test_invalid_utf8_ff_fe_00_is_rejected_without_crash():
    with mock_app({"__upload__": _Upload(b"\xff\xfe\x00")}) as (app, log, ov):
        calls, _texts = _install_import_spy(app)
        crash = _run_main(app)
        assert crash is None, ("R-38 regression: exception escaped app.main()", repr(crash))
        errs = _import_errors(log)
        assert len(errs) == 1, ("expected exactly one import rejection", log.errors)
        assert "json" in errs[0], errs[0]
        assert UTF8_MESSAGE in errs[0], errs[0]
        assert calls == [], "import_and_rerun was reached despite invalid UTF-8"
        assert not log.successes, log.successes
        assert _import_summary(log) is None, "an import summary was rendered"
    print("test_app_import_utf8_boundary: b'\\xff\\xfe\\x00' rejected, import spy 0, no crash")


def test_incomplete_multibyte_sequence_is_rejected():
    payload = b'{"instrument": "\xc3"'
    with mock_app({"__upload__": _Upload(payload)}) as (app, log, ov):
        calls, _texts = _install_import_spy(app)
        crash = _run_main(app)
        assert crash is None, repr(crash)
        errs = _import_errors(log)
        assert len(errs) == 1 and UTF8_MESSAGE in errs[0], log.errors
        assert calls == [], calls
        assert not log.successes and _import_summary(log) is None
    print("test_app_import_utf8_boundary: truncated multibyte sequence rejected, not truncated")


def test_invalid_continuation_byte_is_rejected():
    for payload in (b'{"instrument": "\xc3\x28"}', b'{"a": "\x80"}', b'{"a": "\xc0\xaf"}'):
        with mock_app({"__upload__": _Upload(payload)}) as (app, log, ov):
            calls, _texts = _install_import_spy(app)
            crash = _run_main(app)
            assert crash is None, repr(crash)
            errs = _import_errors(log)
            assert len(errs) == 1 and UTF8_MESSAGE in errs[0], log.errors
            assert calls == [], calls
            assert not log.successes and _import_summary(log) is None
    print("test_app_import_utf8_boundary: bad continuation / lone / overlong bytes rejected")


def test_invalid_byte_inside_json_shaped_payload_is_rejected():
    payload = (b'{"schema_version": "' + SCHEMA_VERSION.encode("ascii")
               + b'", "instrument": "\xff"}')
    with mock_app({"__upload__": _Upload(payload)}) as (app, log, ov):
        calls, _texts = _install_import_spy(app)
        crash = _run_main(app)
        assert crash is None, repr(crash)
        errs = _import_errors(log)
        assert len(errs) == 1 and UTF8_MESSAGE in errs[0], log.errors
        assert calls == [], "JSON-shaped bytes must not bypass the decode gate"
        assert not log.successes and _import_summary(log) is None
    print("test_app_import_utf8_boundary: invalid byte inside JSON-shaped payload rejected")


# ---------------------------------------------------------------------------
# 5-7. Non-UTF-8 encodings are not silently accepted.
# ---------------------------------------------------------------------------
def test_utf16_bom_encodings_are_rejected():
    body = '{"schema_version": "%s"}' % SCHEMA_VERSION
    for enc, bom in (("utf-16-le", b"\xff\xfe"), ("utf-16-be", b"\xfe\xff")):
        with mock_app({"__upload__": _Upload(bom + body.encode(enc))}) as (app, log, ov):
            calls, _texts = _install_import_spy(app)
            crash = _run_main(app)
            assert crash is None, (enc, repr(crash))
            errs = _import_errors(log)
            assert len(errs) == 1 and UTF8_MESSAGE in errs[0], (enc, log.errors)
            assert calls == [], (enc, calls)
            assert not log.successes and _import_summary(log) is None
    print("test_app_import_utf8_boundary: UTF-16 LE/BE with BOM rejected under UTF-8-only policy")


def test_utf32_bom_encodings_are_rejected():
    body = '{"schema_version": "%s"}' % SCHEMA_VERSION
    for enc, bom in (("utf-32-le", b"\xff\xfe\x00\x00"), ("utf-32-be", b"\x00\x00\xfe\xff")):
        with mock_app({"__upload__": _Upload(bom + body.encode(enc))}) as (app, log, ov):
            calls, _texts = _install_import_spy(app)
            crash = _run_main(app)
            assert crash is None, (enc, repr(crash))
            errs = _import_errors(log)
            assert len(errs) == 1 and UTF8_MESSAGE in errs[0], (enc, log.errors)
            assert calls == [], (enc, calls)
            assert not log.successes and _import_summary(log) is None
    print("test_app_import_utf8_boundary: UTF-32 LE/BE with BOM rejected under UTF-8-only policy")


def test_utf16_without_bom_is_not_silently_accepted():
    """BOM-less UTF-16 of an ASCII document is byte-wise valid UTF-8.

    Strict decoding therefore succeeds (yielding NUL characters) and json.loads
    rejects the text. The upload is still REFUSED, but via the existing JSON
    handler, so this test asserts refusal without claiming a decode-boundary
    spy count of zero.
    """
    payload = ('{"schema_version": "%s"}' % SCHEMA_VERSION).encode("utf-16-le")
    with mock_app({"__upload__": _Upload(payload)}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert len(_import_errors(log)) == 1, log.errors
        assert not log.successes, log.successes
        assert _import_summary(log) is None, "BOM-less UTF-16 was silently accepted"
    print("test_app_import_utf8_boundary: BOM-less UTF-16 refused (existing JSON handler)")


# ---------------------------------------------------------------------------
# 8-9. Message content and strict no-echo.
# ---------------------------------------------------------------------------
def test_rejection_message_names_json_and_utf8():
    with mock_app({"__upload__": _Upload(b"\xff")}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        errs = _import_errors(log)
        assert len(errs) == 1, log.errors
        assert errs[0].startswith("Import rejected — json:"), errs[0]
        assert "UTF-8" in errs[0] and "JSON" in errs[0], errs[0]
        assert errs[0] == "Import rejected — json: " + UTF8_MESSAGE, errs[0]
    print("test_app_import_utf8_boundary: message is field-specific, names JSON and UTF-8")


def test_rejection_never_echoes_payload_hex_repr_or_secret_marker():
    payloads = [case[1] for case in INVALID_UTF8_CASES]
    payloads.append(b'{"instrument": "' + FAKE_SECRET.encode("ascii") + b'\xff"}')
    payloads.append(b"\xff\xfe" + FAKE_SECRET.encode("utf-16-le"))
    for payload in payloads:
        with mock_app({"__upload__": _Upload(payload)}) as (app, log, ov):
            crash = _run_main(app)
            assert crash is None, repr(crash)
            assert len(_import_errors(log)) == 1, log.errors
            _assert_no_payload_echo(log)
            _assert_no_raw_markup(log)
    print("test_app_import_utf8_boundary: %d payloads, zero echo of bytes/hex/codec/secret"
          % len(payloads))


# ---------------------------------------------------------------------------
# 10-11. The independent valid current-scenario export is NOT suppressed.
# ---------------------------------------------------------------------------
def test_current_valid_report_remains_downloadable_on_invalid_upload():
    """downloads == 1 is CORRECT here.

    The default current-scenario calculation is valid, so its export button
    exists independently of the failed upload. Asserting zero downloads would
    be a wrong requirement.
    """
    with mock_app({"__upload__": _Upload(b"\xff\xfe\x00")}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert len(log.downloads) == 1, (
            "the valid current-scenario export was wrongly suppressed", log.downloads)
        assert len(log.codes) == 1, "the valid current-scenario preview disappeared"
        label, data, file_name = log.downloads[0]
        assert file_name == "araks_scenario_report.json", file_name
        doc = json.loads(data)
        assert doc["kernel"]["sha256"] == KERNEL_SHA256, doc["kernel"]
        assert doc["engine_envelope"]["raw"]["feasible"] is True
        assert WITHHELD_CAPTION not in log.all_text()
        assert NO_REPORT_CAPTION not in log.all_text()
        assert len(_import_errors(log)) == 1, log.errors
    print("test_app_import_utf8_boundary: valid current export preserved (downloads=1) on bad upload")


def test_invalid_upload_creates_no_import_success_or_summary():
    for name, payload in INVALID_UTF8_CASES:
        with mock_app({"__upload__": _Upload(payload)}) as (app, log, ov):
            calls, _texts = _install_import_spy(app)
            crash = _run_main(app)
            assert crash is None, (name, repr(crash))
            assert not log.successes, (name, log.successes)
            assert _import_summary(log) is None, (name, "import summary rendered")
            assert calls == [], (name, calls)
            assert len(_import_errors(log)) == 1, (name, log.errors)
    print("test_app_import_utf8_boundary: %d invalid payloads create no import success/summary"
          % len(INVALID_UTF8_CASES))


# ---------------------------------------------------------------------------
# 12-13. Valid UTF-8 paths are unchanged (REAL sealed-kernel round trips).
# ---------------------------------------------------------------------------
def test_valid_utf8_bare_scenario_imports_and_reruns():
    text = bare_scenario_text()
    with mock_app({"__upload__": _Upload(text.encode("utf-8"))}) as (app, log, ov):
        calls, texts = _install_import_spy(app)
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert len(calls) == 1, ("expected exactly one import_and_rerun call", calls)
        assert texts == [text], "strict decode altered the uploaded text"
        assert any("RE-RUN" in s or "Imported" in s for s in log.successes), log.successes
        summary = _import_summary(log)
        assert summary is not None, "import summary not rendered"
        assert summary["module"] == "M2", summary
        assert summary["feasible"] is True, summary
        assert summary["status"] == "EXECUTABLE_AND_PATH_SAFE", summary
        assert not _import_errors(log), log.errors
        assert len(log.downloads) == 1, log.downloads
    print("test_app_import_utf8_boundary: valid UTF-8 bare scenario re-runs the real kernel")


def test_valid_utf8_report_wrapper_discards_tampered_feasible(kernel):
    cfg = base_cfg()
    cfg.validated()
    real = run_module(kernel, cfg)
    assert real["ok"] and real["raw"]["feasible"] is True, real.get("error")
    rep = io.build_report(cfg, real, account_diagnostics(kernel, cfg),
                          classify(cfg, real), scope_flags(cfg, real), kernel.digest)
    attack = json.loads(io.export_json(rep))
    attack["engine_envelope"]["raw"]["feasible"] = False
    attack["engine_envelope"]["raw"]["status"] = "ATTACKED"
    attack["engine_envelope"]["raw"]["q_hedge_quantized"] = 9999999
    attack["classification"] = {"action": "CLOSE", "reason": "INJECTED"}
    payload = json.dumps(attack).encode("utf-8")
    with mock_app({"__upload__": _Upload(payload)}) as (app, log, ov):
        calls, _texts = _install_import_spy(app)
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert len(calls) == 1, calls
        assert any("RE-RUN" in s or "Imported" in s for s in log.successes), log.successes
        summary = _import_summary(log)
        assert summary is not None, "import summary not rendered"
        assert summary["feasible"] is True, ("stored feasible was trusted", summary)
        assert summary["status"] != "ATTACKED", summary
        assert not _import_errors(log), log.errors
    print("test_app_import_utf8_boundary: valid UTF-8 wrapper re-runs; tampered verdict discarded")


# ---------------------------------------------------------------------------
# 14-19. Valid UTF-8 with bad content keeps the EXISTING handlers.
# ---------------------------------------------------------------------------
def test_valid_utf8_invalid_json_text_uses_existing_json_handler():
    with mock_app({"__upload__": _Upload(b"{this is not json")}) as (app, log, ov):
        calls, _texts = _install_import_spy(app)
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert len(calls) == 1, "valid UTF-8 must still reach import_and_rerun"
        errs = _import_errors(log)
        assert len(errs) == 1, log.errors
        assert errs[0].startswith("Import rejected — json:"), errs[0]
        assert "invalid JSON" in errs[0], errs[0]
        assert UTF8_MESSAGE not in errs[0], ("JSON error mislabelled as UTF-8", errs[0])
        assert not log.successes and _import_summary(log) is None
    print("test_app_import_utf8_boundary: valid UTF-8 / invalid JSON keeps existing json handler")


def test_valid_utf8_unsupported_schema_is_rejected():
    payload = json.dumps({"schema_version": "bogus/9"}).encode("utf-8")
    with mock_app({"__upload__": _Upload(payload)}) as (app, log, ov):
        calls, _texts = _install_import_spy(app)
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert len(calls) == 1, calls
        errs = _import_errors(log)
        assert len(errs) == 1 and "schema_version" in errs[0], log.errors
        assert UTF8_MESSAGE not in errs[0], errs[0]
        assert not log.successes and _import_summary(log) is None
    print("test_app_import_utf8_boundary: unsupported schema still fails closed via schema_version")


def test_valid_utf8_secret_shaped_value_is_rejected_without_echo():
    cfg = base_cfg()
    cfg.instrument = FAKE_SECRET
    payload = json.dumps(scenario_to_dict(cfg.validated())).encode("utf-8")
    with mock_app({"__upload__": _Upload(payload)}) as (app, log, ov):
        calls, _texts = _install_import_spy(app)
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert len(calls) == 1, calls
        errs = _import_errors(log)
        assert len(errs) == 1, log.errors
        assert "secret-shaped value rejected" in errs[0], errs[0]
        assert UTF8_MESSAGE not in errs[0], ("secret rejection mislabelled as UTF-8", errs[0])
        assert not log.successes and _import_summary(log) is None
        blob = log.all_text() + "\n".join(log.codes)
        assert FAKE_SECRET not in blob and FAKE_DISTINCTIVE not in blob, "fake secret echoed"
    print("test_app_import_utf8_boundary: secret-shaped value rejected without echo, not as UTF-8")


def test_valid_multibyte_utf8_instrument_is_accepted():
    """Strict decoding must not over-reject legitimate non-ASCII UTF-8."""
    for label in ("ՍԻՄ-ԳԾԱՅԻՆ-PERP", "ΣΙΜ-ΓΡΑΜΜΙΚΟ-PERP", "模拟-线性-PERP"):
        cfg = base_cfg()
        cfg.instrument = label
        text = json.dumps(scenario_to_dict(cfg.validated()), ensure_ascii=False)
        payload = text.encode("utf-8")
        assert any(b > 0x7F for b in payload), "fixture is not actually multibyte"
        with mock_app({"__upload__": _Upload(payload)}) as (app, log, ov):
            calls, texts = _install_import_spy(app)
            crash = _run_main(app)
            assert crash is None, (label, repr(crash))
            assert len(calls) == 1, (label, calls)
            assert texts == [text], ("strict decode mangled legitimate multibyte UTF-8", label)
            assert any("RE-RUN" in s or "Imported" in s for s in log.successes), log.successes
            assert not _import_errors(log), (label, log.errors)
            assert _import_summary(log) is not None, label
    print("test_app_import_utf8_boundary: legitimate multibyte UTF-8 accepted byte-exactly")


def test_empty_upload_uses_existing_json_handler():
    with mock_app({"__upload__": _Upload(b"")}) as (app, log, ov):
        calls, texts = _install_import_spy(app)
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert len(calls) == 1 and texts == [""], (calls, texts)
        errs = _import_errors(log)
        assert len(errs) == 1 and errs[0].startswith("Import rejected — json:"), log.errors
        assert UTF8_MESSAGE not in errs[0], errs[0]
        assert not log.successes and _import_summary(log) is None
    print("test_app_import_utf8_boundary: empty upload decodes, then existing JSON handler rejects")


def test_utf8_bom_uses_existing_json_handler():
    """A UTF-8 BOM decodes fine; json.loads rejects the leading U+FEFF.

    This pins that the BOM case goes through the EXISTING JSON handler, not the
    new decode bridge. Behaviour is unchanged from Cycle 4B.
    """
    payload = b"\xef\xbb\xbf" + bare_scenario_bytes()
    with mock_app({"__upload__": _Upload(payload)}) as (app, log, ov):
        calls, texts = _install_import_spy(app)
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert len(calls) == 1, calls
        assert texts[0].startswith("\ufeff"), "UTF-8 BOM was stripped or altered"
        errs = _import_errors(log)
        assert len(errs) == 1 and errs[0].startswith("Import rejected — json:"), log.errors
        assert UTF8_MESSAGE not in errs[0], ("UTF-8 BOM mislabelled as invalid UTF-8", errs[0])
        assert not log.successes and _import_summary(log) is None
    print("test_app_import_utf8_boundary: UTF-8 BOM keeps existing JSON handler (unchanged)")


# ---------------------------------------------------------------------------
# 20-21. Engine failures and unsupported shapes are NOT relabelled as UTF-8.
# ---------------------------------------------------------------------------
def test_engine_runtime_error_is_not_swallowed_or_relabelled():
    def boom(*a, **k):
        raise RuntimeError("simulated sealed-kernel failure")

    with mock_app({"__upload__": _Upload(bare_scenario_bytes())}) as (app, log, ov):
        app.import_and_rerun = boom
        crash = _run_main(app)
        assert isinstance(crash, RuntimeError), (
            "engine failure was swallowed or relabelled", repr(crash))
        assert "simulated sealed-kernel failure" in str(crash), str(crash)
        assert not _import_errors(log), log.errors
        assert not log.successes, log.successes
    print("test_app_import_utf8_boundary: genuine RuntimeError still propagates unchanged")


def test_unsupported_import_output_uses_existing_structure_handler():
    with mock_app({"__upload__": _Upload(bare_scenario_bytes())}) as (app, log, ov):
        app.import_and_rerun = lambda *a, **k: (None, None)
        crash = _run_main(app)
        assert crash is None, repr(crash)
        errs = _import_errors(log)
        assert len(errs) == 1, log.errors
        assert "malformed structure" in errs[0], errs[0]
        assert UTF8_MESSAGE not in errs[0], ("shape error mislabelled as UTF-8", errs[0])
        assert not log.successes and _import_summary(log) is None
    print("test_app_import_utf8_boundary: unsupported output keeps existing structure handler")


# ---------------------------------------------------------------------------
# 22-23. Previously accepted behaviour is unchanged.
# ---------------------------------------------------------------------------
def test_default_ui_without_upload_is_unchanged():
    with mock_app() as (app, log, ov):
        calls, _texts = _install_import_spy(app)
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert calls == [], "no upload means no import call"
        assert len(log.downloads) == 1, log.downloads
        assert len(log.codes) == 1, log.codes
        assert not _import_errors(log), log.errors
        assert not log.successes, log.successes
        assert _action(log) in ("ADD", "REDUCE", "HOLD", "CLOSE", "ABSTAIN"), _action(log)
        blob = log.all_text()
        assert "INPUT REJECTED" not in blob, blob[:300]
        assert "not a forecast" in blob.lower()
        assert "no guaranteed recovery" in blob.lower()
    print("test_app_import_utf8_boundary: default UI without upload unchanged")


def test_r30_export_rejection_and_r04_escaping_are_unchanged():
    # R-30: a fake secret-shaped instrument makes build_report raise; tab E
    # must still show an escaped rejection and withhold the download.
    with mock_app({"instrument": FAKE_SECRET}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        blob = log.all_text()
        assert "INPUT REJECTED" in blob and "root.scenario.instrument" in blob, blob[:300]
        assert WITHHELD_CAPTION in blob, blob[:300]
        assert not log.downloads and not log.codes, (log.downloads, log.codes)
        assert FAKE_SECRET not in blob and FAKE_DISTINCTIVE not in blob
        _assert_no_raw_markup(log)
    # R-04: markup typed into a numeric field must still be escaped exactly once.
    with mock_app({"P0": MARKUP}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        joined = "\n".join(log.texts())
        assert "INPUT REJECTED — P0" in joined, joined[:300]
        assert MARKUP_ESCAPED in joined, "escaped probe absent"
        _assert_no_raw_markup(log)
        assert _action(log) == "ABSTAIN", _action(log)
        assert not log.downloads, log.downloads
    print("test_app_import_utf8_boundary: R-30 export rejection and R-04 escaping unchanged")


# ---------------------------------------------------------------------------
# 24. Direct REAL-kernel control: the import layer itself is unchanged.
# ---------------------------------------------------------------------------
def test_real_kernel_import_roundtrip_control(kernel):
    """No UI, no stub: proves scenario_io.import_and_rerun is byte-unchanged.

    Uses the gate-verified session Kernel and the real adapter functions.
    """
    cfg = base_cfg()
    cfg.validated()
    direct = run_module(kernel, cfg)
    assert direct["ok"] and direct["raw"]["feasible"] is True, direct.get("error")
    back, rerun = io.import_and_rerun(bare_scenario_text(cfg), kernel,
                                      run_module, account_diagnostics)
    assert rerun["ok"] is True, rerun["error"]
    assert repr(rerun["raw"]) == repr(direct["raw"]), "import re-run diverged from direct run"
    assert scenario_to_dict(back) == scenario_to_dict(cfg), "scenario round-trip changed"
    # A genuinely invalid byte payload is still normalized inside the import
    # layer too, independently of the new app-level bridge.
    try:
        io.import_and_rerun(b"\xff", kernel, run_module, account_diagnostics)
    except ValidationError as exc:
        assert exc.field_name == "json", exc.field_name
    else:
        raise AssertionError("import layer accepted an invalid byte payload")
    print("test_app_import_utf8_boundary: real-kernel import round trip identical to direct run")


# ---------------------------------------------------------------------------
# 25. Integrity gate: CP20 and every read-only module are byte-identical.
# ---------------------------------------------------------------------------
def test_cp20_and_read_only_modules_are_byte_unchanged():
    kp = ROOT / "engine" / "CP20_M2_POST_REENTRY_CANDIDATE.py"
    assert kp.is_file(), "sealed kernel missing"
    data = kp.read_bytes()
    assert len(data) == KERNEL_BYTES, ("CP20 byte count drifted", len(data))
    assert hashlib.sha256(data).hexdigest() == KERNEL_SHA256, "CP20 SHA-256 drifted"
    for rel, want in READ_ONLY_HASHES.items():
        p = ROOT / rel
        assert p.is_file(), ("missing read-only file", rel)
        got = hashlib.sha256(p.read_bytes()).hexdigest()
        assert got == want, ("Cycle 4C must not modify " + rel, got, want)
    print("test_app_import_utf8_boundary: CP20 and %d read-only files byte-unchanged"
          % len(READ_ONLY_HASHES))


_TESTS = (
    (test_invalid_utf8_ff_fe_00_is_rejected_without_crash, False),
    (test_incomplete_multibyte_sequence_is_rejected, False),
    (test_invalid_continuation_byte_is_rejected, False),
    (test_invalid_byte_inside_json_shaped_payload_is_rejected, False),
    (test_utf16_bom_encodings_are_rejected, False),
    (test_utf32_bom_encodings_are_rejected, False),
    (test_utf16_without_bom_is_not_silently_accepted, False),
    (test_rejection_message_names_json_and_utf8, False),
    (test_rejection_never_echoes_payload_hex_repr_or_secret_marker, False),
    (test_current_valid_report_remains_downloadable_on_invalid_upload, False),
    (test_invalid_upload_creates_no_import_success_or_summary, False),
    (test_valid_utf8_bare_scenario_imports_and_reruns, False),
    (test_valid_utf8_report_wrapper_discards_tampered_feasible, True),
    (test_valid_utf8_invalid_json_text_uses_existing_json_handler, False),
    (test_valid_utf8_unsupported_schema_is_rejected, False),
    (test_valid_utf8_secret_shaped_value_is_rejected_without_echo, False),
    (test_valid_multibyte_utf8_instrument_is_accepted, False),
    (test_empty_upload_uses_existing_json_handler, False),
    (test_utf8_bom_uses_existing_json_handler, False),
    (test_engine_runtime_error_is_not_swallowed_or_relabelled, False),
    (test_unsupported_import_output_uses_existing_structure_handler, False),
    (test_default_ui_without_upload_is_unchanged, False),
    (test_r30_export_rejection_and_r04_escaping_are_unchanged, False),
    (test_real_kernel_import_roundtrip_control, True),
    (test_cp20_and_read_only_modules_are_byte_unchanged, False),
)


def _standalone() -> int:
    k = Kernel()
    failed = 0
    for fn, needs_kernel in _TESTS:
        try:
            fn(k) if needs_kernel else fn()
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
