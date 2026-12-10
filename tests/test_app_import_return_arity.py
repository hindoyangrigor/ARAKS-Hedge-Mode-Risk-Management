"""CYCLE-5B (R-43) targeted regression: strict import return-arity boundary.

Scope: app.py's tab-E import RESULT-SHAPE check ONLY. The sealed CP20 engine is
read-only; scenario_io.py, presentation.py, adapter.py, input_models.py and all
four runtime_verification/ harness files are asserted byte-unchanged.

NON-VISUAL. A clearly-labelled Streamlit stub records the unsafe_allow_html flag,
downloads, previews, metrics, errors, successes and JSON payloads, PLUS a unified
ordered `events` ledger. This does NOT prove browser DOM behaviour, native
Streamlit rendering, CSS layout or responsive width. VISUAL UI VERIFIED: False.

REAL ENGINE. mock_app imports the real app module, whose load_kernel() builds a
real hash-gated Kernel(). The positive-control tests use the gate-verified
session `kernel` fixture and the real adapter/scenario_io functions, so a valid
import is genuinely end-to-end against the sealed CP20 kernel. No financial
engine is stubbed for a test claimed to be end-to-end.

FAULT INJECTION IS LABELLED. The wrong-arity and wrong-type cases monkeypatch
app.import_and_rerun to return structurally unusable values. They prove a UI
unpacking contract under a malformed integration result. They do NOT demonstrate
that the real CP20 engine emits such values, and they certify no engine
behaviour.

THE EXCEPTION-HIERARCHY POINT
-----------------------------
    ValueError                   <- raised by failed tuple unpacking
    `-- ValidationError          <- this project's custom input error

`except ValidationError` catches a SUBCLASS, never its own PARENT. A plain
ValueError from `cfg2, env2 = ...` therefore escaped BOTH existing handlers.
This is the mirror of Cycle 4C, where UnicodeDecodeError was a SIBLING under
ValueError. Both directions defeat the same two handlers.

CRITICAL COUNTING DISTINCTION
-----------------------------
The import spy counts app.import_and_rerun calls, NOT app.run_module calls. The
valid current-scenario calculation legitimately calls run_module once BEFORE
tab E is reached. Likewise a failed import must NOT suppress the independent,
already-valid current-scenario export: downloads == 1 is the CORRECT expectation
there, not zero.

Collection-safe: no import-time engine work, no sys.exit at import. The stub and
the freshly imported app module are installed inside a restoring context manager,
so no other test module can observe them. Each test gets its own app instance,
which also confines monkeypatching of app.import_and_rerun to that instance.
No pytest import: standalone execution needs only the stdlib plus the project.

Standalone: python tests/test_app_import_return_arity.py -> exit 0 iff all pass.
"""
from __future__ import annotations

import collections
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

SUCCESS_TEXT = "Imported, validated and RE-RUN against the sealed kernel."
UTF8_MESSAGE = "uploaded file must be valid UTF-8 JSON text"
WITHHELD_CAPTION = "Report export was withheld"
NO_REPORT_CAPTION = "No report is produced while inputs are rejected"
ARITY_MESSAGE = "import result must be a two-item tuple (scenario, envelope)"
RAW_SHAPE_MESSAGE = "imported envelope 'raw' must be a JSON object or null"

# Deliberately FAKE synthetic placeholder. Not a credential.
FAKE_SECRET = "sk-live-THIS_IS_FAKE_NOT_A_REAL_TOKEN"
FAKE_DISTINCTIVE = "THIS_IS_FAKE"

# Synthetic, benign markup probe. Not an exploit; no browser is involved.
MARKUP = "<img src=x onerror=alert(1)>"
MARKUP_ESCAPED = "&lt;img src=x onerror=alert(1)&gt;"

# Synthetic no-echo marker. Not a credential; used only to prove the fixed
# rejection message never formats the returned object.
NO_ECHO_MARKER = "SENSITIVE_MARKER_DO_NOT_ECHO"

MANDATORY_CODES = (
    "THEORETICAL_SIMULATION",
    "NO_PRICE_FORECAST",
    "PARTIAL_SCOPE_SINGLE_SYMBOL",
    "FULL_PATH_CAPITAL_NOT_CERTIFIED",
    "DEPOSIT_IS_NOT_PROFIT",
    "STAGE1_SCOPED_DEPOSIT",
)

KERNEL_SHA256 = "bdd7cfd9d828301cd9bf21a40524926e30d4a7760996ce902268e75501655476"
KERNEL_BYTES = 414360

# Pre-edit APPROVED hashes of everything this cycle must not modify.
READ_ONLY_HASHES = {
    "engine/CP20_M2_POST_REENTRY_CANDIDATE.py": KERNEL_SHA256,
    "engine/ARAKS_CP20_UI_MINIMAL_SMOKE.py":
        "67400efaca85db111ca5e01c56f7651ecae2e44c6b643331bcb01dd50e46a999",
    "scenario_io.py": "500d5cd03684a0acad859320bda45dcd6c4d1842678202ad478d27fa12600844",
    "presentation.py": "399f0013a411f0361048005cabc86bca07b0e1b1f7481d9198608f8a89226b2e",
    "adapter.py": "cbd04e2bcf318dd4d92321ba23f83d0e0e04f8ae5882a49c24ea4ef4bd4b453f",
    "input_models.py": "f4d36aece9b00286f87c8a2590270143a93dcc685d0cdd119b5d46943ecf1f06",
    "pytest.ini": "01691a7452e4da21eaf540849cc112dad0784f21c23df989514db626e37b8dfe",
    "tests/conftest.py": "d60001d497eb55550787a3ce23ec6f7ee33bfd1f8c16d7de5be0c75a1c25c954",
    "requirements.txt": "0ac21f7dca908d1b25fcb221b1c318cbdb2d003badb44206c81ffc4aefda3ff3",
    "requirements-dev.txt": "8636f9ab1a075be9f3039e2a6471837259c4f36b625bcaf7a3d9a1edd2419c6d",
    "README.md": "7dd984fc7debb8d0bf5a23e3b7983c403151019b9a2fb65c7106c6413fcbed90",
    "START_WINDOWS.bat": "650286af236658b4a4e2dae3a17c3933b57c41c01a79bdbcf3f72d0e0efa7dc8",
    "START_MAC_LINUX.sh": "cbd3a941c0343575790a1688ca79c424c3ff553530b681a1ee918b371f61f1bb",
    "RUN_TESTS_WINDOWS.bat": "037a7b404cccafd0f0082f3ffc937b36de5c890b46352d4ef3abfae2c469b1e3",
    "tests/test_app_import_success_gate.py":
        "7f43c14a1699ffe62c7c650888be8f08cd4bc09e1462238897312d43366981d6",
    "tests/test_app_import_utf8_boundary.py":
        "f30beb1f0f4dca256f0a3a090044496e6a7b76774e11d99187411d1144c96728",
    "tests/test_app_export_rejection.py":
        "63b38697abdc8b532a9f07ca54a95c2672d60159d7222769b9dc93ee024c2e01",
    "tests/test_app_html_escaping.py":
        "f9e56e5c8851bffcc6690262868bc47cf35be591f4d5e4e0876a062ca3c3a35c",
    "tests/test_app_input_handling.py":
        "97828789bdafa208ba76c68ade61966f594b5d9f1536f8cdfe157bc359d850b2",
    "tests/test_ui_smoke.py":
        "77dd9e6dd3194ba7869878eaec0cdffed433053acb2e3c9166b5ca2805fa5c48",
    "tests/test_app_mock_integration.py":
        "5e685bdb88b76fa6ecc0feeff8af8d7269cad50eb20d573972dee5fe1cca7801",
    # Cycle 5A harness — INDEPENDENTLY CORRECTED versions. Read-only in 5B.
    "runtime_verification/verify_native_runtime.py":
        "98a968b50367f6ff46aa351d0150c408e609193928e29e0d7d6d1f97cdca4277",
    "runtime_verification/README_OPERATOR.md":
        "9b05580506a1a4151bb0aa9f47477cfbac258640075f9425bfca015126e1c9f9",
    "runtime_verification/RUN_RUNTIME_VERIFICATION_WINDOWS.bat":
        "eeab43b7c8a5af6c45763343fa8ecaabd1ad318653c777914a46364e10ff0585",
    "runtime_verification/run_runtime_verification_mac_linux.sh":
        "78ef90022a06c9c3b42f926d32398619c546550f42c4df9351b48f05ce87c137",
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
        # Unified ORDERED ledger: ("success"|"json"|"error"|"download", payload).
        self.events = []

    def texts(self):
        return [t for t, _u in self.markdown]

    def unsafe_texts(self):
        return [t for t, u in self.markdown if u]

    def all_text(self):
        return "\n".join(self.texts() + self.errors + self.captions
                         + self.infos + self.successes)

    def clear(self):
        for attr in ("markdown", "errors", "captions", "infos", "successes",
                     "downloads", "jsons", "codes", "tables", "metrics", "events"):
            getattr(self, attr).clear()


class _St(types.ModuleType):
    """Deterministic, clearly-labelled Streamlit stand-in. NON-VISUAL."""

    __version__ = "0.0.0-araks-import-arity-stub"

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
        self._log.events.append(("error", str(body)))

    def warning(self, body="", **k):
        self._log.errors.append(str(body))
        self._log.events.append(("error", str(body)))

    def info(self, body="", **k):
        self._log.infos.append(str(body))

    def success(self, body="", **k):
        self._log.successes.append(str(body))
        self._log.events.append(("success", str(body)))

    def code(self, body="", language=None, **k):
        self._log.codes.append(str(body))

    def json(self, data, **k):
        self._log.jsons.append(data)
        self._log.events.append(("json", data))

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
        self._log.events.append(("download", str(label)))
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


def _metric(log, fragment):
    for label, value in log.metrics:
        if fragment in label:
            return value
    return None


def _assert_no_raw_markup(log):
    for text in log.unsafe_texts():
        assert "<img" not in text, ("raw <img reached an unsafe HTML sink", text[:200])


def _assert_no_success_rejection_pair(log, label):
    """THE R-42 INVARIANT still holds: never success + import rejection together."""
    errs = _import_errors(log)
    assert not (log.successes and errs), (
        label, "contradictory success + rejection in one import attempt",
        log.successes, errs)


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


def ok_envelope():
    """A structurally valid envelope, used only inside injected return values."""
    return {"ok": True, "module": "M2", "method": "solve_m2_oscillatory",
            "raw": {"feasible": True, "status": "EXECUTABLE_AND_PATH_SAFE"},
            "error": None, "kernel_digest": "0" * 64}


def _inject_return(app, value):
    """FAULT INJECTION: force a malformed integration RETURN VALUE.

    This is a UI-contract probe, NOT a claim about real CP20 output.
    """
    app.import_and_rerun = lambda *a, **k: value


def _run_with_return(value, label):
    with mock_app({"__upload__": _Upload(bare_scenario_bytes())}) as (app, log, ov):
        _inject_return(app, value)
        crash = _run_main(app)
        _assert_no_success_rejection_pair(log, label)
        return crash, log


def _assert_arity_rejected(crash, log, label):
    assert crash is None, (label, "R-43 regression: exception escaped app.main()", repr(crash))
    errs = _import_errors(log)
    assert len(errs) == 1, (label, log.errors)
    assert "malformed structure" in errs[0], (label, errs[0])
    assert ARITY_MESSAGE in errs[0], (label, errs[0])
    assert errs[0] == ("Import rejected — scenario: malformed structure (TypeError: "
                       + ARITY_MESSAGE + ")"), (label, errs[0])
    assert not log.successes, (label, log.successes)
    assert _import_summary(log) is None, (label, "import summary rendered")
    assert UTF8_MESSAGE not in errs[0], (label, "arity error mislabelled as UTF-8")
    assert RAW_SHAPE_MESSAGE not in errs[0], (label, "arity error mislabelled as raw-shape")


# ---------------------------------------------------------------------------
# 1-4. Wrong ARITY: the three independently reproduced RED shapes, plus four.
# ---------------------------------------------------------------------------
def test_empty_tuple_return_is_rejected_without_crash():
    crash, log = _run_with_return((), "arity 0")
    _assert_arity_rejected(crash, log, "arity 0")
    print("test_app_import_return_arity: () -> controlled rejection, no crash, no success")


def test_one_item_tuple_return_is_rejected_without_crash():
    crash, log = _run_with_return((base_cfg(),), "arity 1")
    _assert_arity_rejected(crash, log, "arity 1")
    print("test_app_import_return_arity: (cfg,) -> controlled rejection, no crash")


def test_three_item_tuple_return_is_rejected_without_crash():
    crash, log = _run_with_return((base_cfg(), ok_envelope(), "extra"), "arity 3")
    _assert_arity_rejected(crash, log, "arity 3")
    print("test_app_import_return_arity: (cfg, env, extra) -> controlled rejection, no crash")


def test_four_item_tuple_return_is_rejected_without_crash():
    crash, log = _run_with_return((base_cfg(), ok_envelope(), 1, 2), "arity 4")
    _assert_arity_rejected(crash, log, "arity 4")
    print("test_app_import_return_arity: arity 4 -> controlled rejection, no crash")


# ---------------------------------------------------------------------------
# 5-10. Wrong TYPE, including length-2 impostors and objects without len().
# ---------------------------------------------------------------------------
def test_none_return_is_rejected_without_crash():
    crash, log = _run_with_return(None, "None return")
    _assert_arity_rejected(crash, log, "None return")
    print("test_app_import_return_arity: None -> controlled rejection, len() never called")


def test_two_key_dict_return_is_rejected_even_though_len_is_two():
    """Length 2 is NOT sufficient: the contract is a TUPLE, not any sized object."""
    crash, log = _run_with_return({"cfg": base_cfg(), "env": ok_envelope()}, "2-key dict")
    _assert_arity_rejected(crash, log, "2-key dict")
    print("test_app_import_return_arity: 2-key dict rejected — type check, not just length")


def test_two_item_list_return_is_rejected():
    crash, log = _run_with_return([base_cfg(), ok_envelope()], "2-item list")
    _assert_arity_rejected(crash, log, "2-item list")
    print("test_app_import_return_arity: 2-item list rejected under the strict tuple contract")


def test_two_character_string_return_is_rejected():
    crash, log = _run_with_return("ab", "2-char str")
    _assert_arity_rejected(crash, log, "2-char str")
    print("test_app_import_return_arity: 'ab' rejected — sized but not a tuple")


def test_scalar_and_other_non_tuple_types_are_rejected():
    class Opaque:
        pass

    for value in (5, 5.5, True, False, b"ab", {1, 2}, Opaque(), object()):
        crash, log = _run_with_return(value, "type %s" % type(value).__name__)
        _assert_arity_rejected(crash, log, "type %s" % type(value).__name__)
    print("test_app_import_return_arity: 8 non-tuple types rejected with the one fixed message")


def test_generator_return_is_rejected_without_calling_len():
    """A generator has no len(); short-circuit must prevent a DIFFERENT TypeError."""
    def gen():
        yield base_cfg()
        yield ok_envelope()

    crash, log = _run_with_return(gen(), "generator")
    _assert_arity_rejected(crash, log, "generator")
    print("test_app_import_return_arity: generator rejected; `or` short-circuit protects the message")


# ---------------------------------------------------------------------------
# 11-12. POSITIVE controls: the real contract still works, end-to-end.
# ---------------------------------------------------------------------------
def test_valid_two_tuple_still_imports_and_reruns(kernel):
    cfg = base_cfg()
    cfg.validated()
    direct = run_module(kernel, cfg)
    assert direct["ok"] and direct["raw"]["feasible"] is True, direct.get("error")
    with mock_app({"__upload__": _Upload(bare_scenario_bytes(cfg))}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert not _import_errors(log), log.errors
        assert log.successes == [SUCCESS_TEXT], log.successes
        summary = _import_summary(log)
        assert summary is not None, log.jsons
        assert summary["module"] == "M2", summary
        assert summary["feasible"] is True, summary
        assert summary["status"] == direct["raw"]["status"], summary
        assert len(log.downloads) == 1, log.downloads
    print("test_app_import_return_arity: REAL kernel two-tuple import unchanged, success + summary")


def test_namedtuple_two_item_return_is_accepted():
    """A namedtuple IS a tuple subclass and satisfies the documented contract."""
    Pair = collections.namedtuple("Pair", "cfg env")
    with mock_app({"__upload__": _Upload(bare_scenario_bytes())}) as (app, log, ov):
        _inject_return(app, Pair(base_cfg(), ok_envelope()))
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert not _import_errors(log), log.errors
        assert log.successes == [SUCCESS_TEXT], log.successes
        assert _import_summary(log) == {
            "module": "M2", "feasible": True, "status": "EXECUTABLE_AND_PATH_SAFE"}
    print("test_app_import_return_arity: namedtuple (tuple subclass) accepted, not over-rejected")


# ---------------------------------------------------------------------------
# 13-14. No-echo and the universal no-success invariant.
# ---------------------------------------------------------------------------
def test_rejection_message_is_static_and_echoes_nothing():
    cases = (
        (base_cfg(), ok_envelope(), NO_ECHO_MARKER),
        {"marker": NO_ECHO_MARKER, "env": ok_envelope()},
        [NO_ECHO_MARKER, ok_envelope()],
        (NO_ECHO_MARKER,),
    )
    for value in cases:
        crash, log = _run_with_return(value, "no-echo %s" % type(value).__name__)
        _assert_arity_rejected(crash, log, "no-echo")
        blob = log.all_text() + "\n".join(log.codes)
        for _label, data, _fn in log.downloads:
            blob += "\n" + str(data)
        assert NO_ECHO_MARKER not in blob, "returned object echoed into UI output"
    print("test_app_import_return_arity: 4 marker-bearing bad returns, zero echo anywhere")


def test_no_bad_shape_ever_produces_success_or_summary():
    class Opaque:
        pass

    cases = (
        (), (base_cfg(),), (base_cfg(), ok_envelope(), 1), (base_cfg(), ok_envelope(), 1, 2),
        None, {"a": 1, "b": 2}, [base_cfg(), ok_envelope()], "ab", 5, 5.5, True, False,
        b"ab", {1, 2}, Opaque(), object(),
    )
    for value in cases:
        crash, log = _run_with_return(value, "sweep %s" % type(value).__name__)
        _assert_arity_rejected(crash, log, "sweep %s" % type(value).__name__)
    print("test_app_import_return_arity: %d bad shapes, zero success notices, zero summaries"
          % len(cases))


# ---------------------------------------------------------------------------
# 15-17. The independent current-scenario result is never suppressed.
# ---------------------------------------------------------------------------
def test_current_report_download_preserved_on_arity_rejection():
    """downloads == 1 is CORRECT: the current scenario is independently valid."""
    crash, log = _run_with_return((), "arity 0 export control")
    _assert_arity_rejected(crash, log, "arity 0 export control")
    assert len(log.downloads) == 1, (
        "valid current-scenario export wrongly suppressed", log.downloads)
    assert len(log.codes) == 1, log.codes
    label, data, file_name = log.downloads[0]
    assert file_name == "araks_scenario_report.json", file_name
    doc = json.loads(data)
    assert doc["kernel"]["sha256"] == KERNEL_SHA256, doc["kernel"]
    assert doc["kernel"]["bytes"] == KERNEL_BYTES, doc["kernel"]
    assert doc["engine_envelope"]["raw"]["feasible"] is True
    assert WITHHELD_CAPTION not in log.all_text()
    assert NO_REPORT_CAPTION not in log.all_text()
    print("test_app_import_return_arity: current export preserved (downloads=1) on arity rejection")


def test_current_scenario_feasible_not_reinterpreted():
    crash, log = _run_with_return((base_cfg(),), "arity 1 feasible control")
    _assert_arity_rejected(crash, log, "arity 1 feasible control")
    assert _metric(log, "Engine feasible (verbatim)") == "True", log.metrics
    assert _action(log) in ("ADD", "REDUCE", "HOLD", "CLOSE"), _action(log)
    assert "INPUT REJECTED" not in log.all_text(), log.all_text()[:300]
    print("test_app_import_return_arity: current-scenario feasible/classification untouched")


def test_scope_and_no_go_banners_remain_on_arity_rejection():
    crash, log = _run_with_return((base_cfg(), ok_envelope(), 1), "arity 3 scope control")
    _assert_arity_rejected(crash, log, "arity 3 scope control")
    blob = log.all_text()
    for code in MANDATORY_CODES:
        assert code in blob, ("mandatory scope flag disappeared", code)
    assert "NOT A TRADING BOT" in blob
    assert "not a forecast" in blob.lower()
    assert "no guaranteed recovery" in blob.lower()
    assert any("NO-GO" in c for c in log.captions), log.captions
    _assert_no_raw_markup(log)
    print("test_app_import_return_arity: scope warnings and NO-GO banner intact")


# ---------------------------------------------------------------------------
# 18-20. Exception discipline: the guard must NOT become a broad catch.
# ---------------------------------------------------------------------------
def test_runtime_error_inside_import_still_propagates():
    def boom(*a, **k):
        raise RuntimeError("simulated sealed-kernel failure")

    with mock_app({"__upload__": _Upload(bare_scenario_bytes())}) as (app, log, ov):
        app.import_and_rerun = boom
        crash = _run_main(app)
        assert isinstance(crash, RuntimeError), (
            "engine failure swallowed or relabelled", repr(crash))
        assert "simulated sealed-kernel failure" in str(crash), str(crash)
        assert not log.successes, log.successes
        assert not _import_errors(log), log.errors
        assert _import_summary(log) is None
    print("test_app_import_return_arity: genuine RuntimeError still propagates unchanged")


def test_plain_value_error_inside_import_still_propagates():
    """THE CRITICAL 5B CONTROL.

    A plain ValueError raised INSIDE import_and_rerun must NOT be caught. The
    guard runs only AFTER the call returns, and no `except ValueError` exists.
    type(...) is ValueError is used deliberately: ValidationError is a SUBCLASS,
    so isinstance(..., ValueError) would also be True for a relabelled error.
    """
    def boom(*a, **k):
        raise ValueError("simulated genuine value error inside import")

    with mock_app({"__upload__": _Upload(bare_scenario_bytes())}) as (app, log, ov):
        app.import_and_rerun = boom
        crash = _run_main(app)
        assert type(crash) is ValueError, (
            "genuine ValueError was swallowed or relabelled", repr(crash))
        assert "simulated genuine value error inside import" in str(crash), str(crash)
        assert not log.successes, log.successes
        assert not _import_errors(log), log.errors
        assert _import_summary(log) is None
    print("test_app_import_return_arity: plain ValueError INSIDE import still propagates (no broad catch)")


def test_validation_error_inside_import_uses_existing_handler():
    def boom(*a, **k):
        raise ValidationError("schema_version", "unsupported scenario schema")

    with mock_app({"__upload__": _Upload(bare_scenario_bytes())}) as (app, log, ov):
        app.import_and_rerun = boom
        crash = _run_main(app)
        assert crash is None, repr(crash)
        errs = _import_errors(log)
        assert len(errs) == 1, log.errors
        assert errs[0] == "Import rejected — schema_version: unsupported scenario schema", errs[0]
        assert ARITY_MESSAGE not in errs[0], errs[0]
        assert not log.successes and _import_summary(log) is None
        _assert_no_success_rejection_pair(log, "ValidationError path")
    print("test_app_import_return_arity: ValidationError handler byte-identical, not arity-labelled")


# ---------------------------------------------------------------------------
# 21-24. Previously accepted 4A / 4B / 4C / 4D behaviour is unchanged.
# ---------------------------------------------------------------------------
def test_r38_decode_gate_still_runs_before_arity_check():
    calls = []
    with mock_app({"__upload__": _Upload(b"\xff\xfe\x00")}) as (app, log, ov):
        real = app.import_and_rerun

        def spy(text, k, rm, ad):
            calls.append(1)
            return real(text, k, rm, ad)

        app.import_and_rerun = spy
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert calls == [], "invalid UTF-8 reached import_and_rerun"
        errs = _import_errors(log)
        assert len(errs) == 1, log.errors
        assert errs[0] == "Import rejected — json: " + UTF8_MESSAGE, errs[0]
        assert ARITY_MESSAGE not in errs[0], errs[0]
        assert not log.successes and _import_summary(log) is None
        assert len(log.downloads) == 1, log.downloads
    print("test_app_import_return_arity: R-38 decode gate unchanged and still first")


def test_r42_success_gate_still_applies_after_arity_check():
    """(None, None) is a VALID two-tuple: it must reach the R-42 raw-shape gate."""
    crash, log = _run_with_return((None, None), "(None, None)")
    assert crash is None, repr(crash)
    errs = _import_errors(log)
    assert len(errs) == 1, log.errors
    assert "malformed structure" in errs[0], errs[0]
    assert ARITY_MESSAGE not in errs[0], ("arity guard wrongly fired on a valid 2-tuple", errs[0])
    assert not log.successes, ("R-42 regression: premature success notice", log.successes)
    assert _import_summary(log) is None
    _assert_no_success_rejection_pair(log, "(None, None)")
    print("test_app_import_return_arity: R-42 success gate unchanged for a valid-arity bad envelope")


def test_r30_export_rejection_and_r04_escaping_are_unchanged():
    with mock_app({"instrument": FAKE_SECRET}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        blob = log.all_text()
        assert "INPUT REJECTED" in blob and "root.scenario.instrument" in blob, blob[:300]
        assert WITHHELD_CAPTION in blob, blob[:300]
        assert not log.downloads and not log.codes, (log.downloads, log.codes)
        assert FAKE_SECRET not in blob and FAKE_DISTINCTIVE not in blob
        assert not log.successes, log.successes
        _assert_no_raw_markup(log)
    with mock_app({"P0": MARKUP}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        joined = "\n".join(log.texts())
        assert "INPUT REJECTED — P0" in joined, joined[:300]
        assert MARKUP_ESCAPED in joined, "escaped probe absent"
        _assert_no_raw_markup(log)
        assert _action(log) == "ABSTAIN", _action(log)
        assert not log.downloads and not log.successes
    print("test_app_import_return_arity: R-30 export rejection and R-04 escaping unchanged")


def test_default_no_upload_publishes_no_import_success():
    with mock_app() as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert not log.successes, log.successes
        assert not _import_errors(log), log.errors
        assert _import_summary(log) is None
        assert len(log.downloads) == 1 and len(log.codes) == 1
        assert "INPUT REJECTED" not in log.all_text()
    print("test_app_import_return_arity: no-upload default unchanged")


# ---------------------------------------------------------------------------
# 25. Integrity gate: CP20, read-only modules and the 5A harness are unchanged.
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
        assert got == want, ("Cycle 5B must not modify " + rel, got, want)
    print("test_app_import_return_arity: CP20 and %d read-only files byte-unchanged"
          % len(READ_ONLY_HASHES))


_TESTS = (
    (test_empty_tuple_return_is_rejected_without_crash, False),
    (test_one_item_tuple_return_is_rejected_without_crash, False),
    (test_three_item_tuple_return_is_rejected_without_crash, False),
    (test_four_item_tuple_return_is_rejected_without_crash, False),
    (test_none_return_is_rejected_without_crash, False),
    (test_two_key_dict_return_is_rejected_even_though_len_is_two, False),
    (test_two_item_list_return_is_rejected, False),
    (test_two_character_string_return_is_rejected, False),
    (test_scalar_and_other_non_tuple_types_are_rejected, False),
    (test_generator_return_is_rejected_without_calling_len, False),
    (test_valid_two_tuple_still_imports_and_reruns, True),
    (test_namedtuple_two_item_return_is_accepted, False),
    (test_rejection_message_is_static_and_echoes_nothing, False),
    (test_no_bad_shape_ever_produces_success_or_summary, False),
    (test_current_report_download_preserved_on_arity_rejection, False),
    (test_current_scenario_feasible_not_reinterpreted, False),
    (test_scope_and_no_go_banners_remain_on_arity_rejection, False),
    (test_runtime_error_inside_import_still_propagates, False),
    (test_plain_value_error_inside_import_still_propagates, False),
    (test_validation_error_inside_import_uses_existing_handler, False),
    (test_r38_decode_gate_still_runs_before_arity_check, False),
    (test_r42_success_gate_still_applies_after_arity_check, False),
    (test_r30_export_rejection_and_r04_escaping_are_unchanged, False),
    (test_default_no_upload_publishes_no_import_success, False),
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
