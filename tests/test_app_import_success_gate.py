"""CYCLE-4D (R-42) targeted regression: import-success publication boundary.

Scope: app.py's tab-E import-success gate ONLY. The sealed CP20 engine is
read-only; scenario_io.py, presentation.py, adapter.py and input_models.py are
asserted byte-unchanged. Every credential-shaped fixture here is a DELIBERATELY
FAKE synthetic placeholder. No real credential appears anywhere in this project.

NON-VISUAL. A clearly-labelled Streamlit stub records the unsafe_allow_html flag,
downloads, previews, metrics, errors, successes and JSON payloads, PLUS a unified
ordered `events` ledger so publication ORDER can be asserted precisely. This does
NOT prove browser DOM behaviour, native Streamlit rendering, CSS layout or
responsive width. VISUAL UI VERIFIED: False.

REAL ENGINE. mock_app imports the real app module, whose load_kernel() builds a
real hash-gated Kernel(). Two tests use the gate-verified session `kernel`
fixture and the real adapter/scenario_io functions, so the valid-import path is
genuinely end-to-end against the sealed CP20 kernel. No financial engine is
stubbed for a test claimed to be end-to-end.

FAULT INJECTION IS LABELLED. The malformed-envelope cases monkeypatch
app.import_and_rerun to return structurally unusable values. They prove a UI
ordering/shape contract under a malformed integration result. They do NOT
demonstrate that the real CP20 engine emits such values, and they certify no
engine behaviour.

Collection-safe: no import-time engine work, no sys.exit at import. The stub and
the freshly imported app module are installed inside a restoring context manager,
so no other test module can observe them. Each test gets its own app instance,
which also confines monkeypatching of app.import_and_rerun to that instance.
No pytest import: standalone execution needs only the stdlib plus the project.

The pre-existing strict regression
----------------------------------
tests/test_app_import_utf8_boundary.py::test_unsupported_import_output_uses_existing_structure_handler
is NOT edited, weakened, skipped or xfailed by this cycle. It must flip to green
because the application was repaired. This file adds independent coverage of the
same invariant plus the additional fault shapes it does not exercise.

Standalone: python tests/test_app_import_success_gate.py -> exit 0 iff all pass.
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

SUCCESS_TEXT = "Imported, validated and RE-RUN against the sealed kernel."
UTF8_MESSAGE = "uploaded file must be valid UTF-8 JSON text"
WITHHELD_CAPTION = "Report export was withheld"
NO_REPORT_CAPTION = "No report is produced while inputs are rejected"
SHAPE_MESSAGE = "imported envelope 'raw' must be a JSON object or null"

# Deliberately FAKE synthetic placeholder. Not a credential.
FAKE_SECRET = "sk-live-THIS_IS_FAKE_NOT_A_REAL_TOKEN"
FAKE_DISTINCTIVE = "THIS_IS_FAKE"

# Synthetic, benign markup probe. Not an exploit; no browser is involved.
MARKUP = "<img src=x onerror=alert(1)>"
MARKUP_ESCAPED = "&lt;img src=x onerror=alert(1)&gt;"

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
    "scenario_io.py": "500d5cd03684a0acad859320bda45dcd6c4d1842678202ad478d27fa12600844",
    "presentation.py": "399f0013a411f0361048005cabc86bca07b0e1b1f7481d9198608f8a89226b2e",
    "adapter.py": "cbd04e2bcf318dd4d92321ba23f83d0e0e04f8ae5882a49c24ea4ef4bd4b453f",
    "input_models.py": "f4d36aece9b00286f87c8a2590270143a93dcc685d0cdd119b5d46943ecf1f06",
    "pytest.ini": "01691a7452e4da21eaf540849cc112dad0784f21c23df989514db626e37b8dfe",
    "tests/conftest.py": "d60001d497eb55550787a3ce23ec6f7ee33bfd1f8c16d7de5be0c75a1c25c954",
    "requirements.txt": "0ac21f7dca908d1b25fcb221b1c318cbdb2d003badb44206c81ffc4aefda3ff3",
    "requirements-dev.txt": "8636f9ab1a075be9f3039e2a6471837259c4f36b625bcaf7a3d9a1edd2419c6d",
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
        # This is what makes the R-42 publication-order assertion possible.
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

    __version__ = "0.0.0-araks-import-success-gate-stub"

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
    """THE R-42 INVARIANT: never a success notice and an import rejection together."""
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


def _inject(app, env2):
    """FAULT INJECTION: force a structurally unusable import result.

    This is a UI-contract probe, NOT a claim about real CP20 output.
    """
    app.import_and_rerun = lambda *a, **k: (base_cfg(), env2)


def _run_with_env(env2, label):
    with mock_app({"__upload__": _Upload(bare_scenario_bytes())}) as (app, log, ov):
        _inject(app, env2)
        crash = _run_main(app)
        _assert_no_success_rejection_pair(log, label)
        return crash, log


# ---------------------------------------------------------------------------
# 1-4. Missing / unusable envelope: rejection only, never a success notice.
# ---------------------------------------------------------------------------
def test_none_envelope_publishes_no_success():
    """The exact pre-existing R-42 reproducer shape: import returns (cfg, None)."""
    crash, log = _run_with_env(None, "env2=None")
    assert crash is None, ("exception escaped app.main()", repr(crash))
    errs = _import_errors(log)
    assert len(errs) == 1, log.errors
    assert "malformed structure" in errs[0], errs[0]
    assert not log.successes, ("R-42 regression: premature success notice", log.successes)
    assert _import_summary(log) is None, "import summary rendered for an unusable envelope"
    print("test_app_import_success_gate: env2=None -> rejection only, no success, no summary")


def test_empty_dict_envelope_publishes_no_success():
    crash, log = _run_with_env({}, "env2={}")
    assert crash is None, repr(crash)
    assert len(_import_errors(log)) == 1, log.errors
    assert "malformed structure" in _import_errors(log)[0]
    assert not log.successes, log.successes
    assert _import_summary(log) is None
    print("test_app_import_success_gate: env2={} -> rejection only")


def test_envelope_missing_raw_publishes_no_success():
    crash, log = _run_with_env({"module": "M2"}, "env2 missing raw")
    assert crash is None, repr(crash)
    assert len(_import_errors(log)) == 1, log.errors
    assert "malformed structure" in _import_errors(log)[0]
    assert not log.successes, log.successes
    assert _import_summary(log) is None
    print("test_app_import_success_gate: envelope without 'raw' -> rejection only")


def test_envelope_missing_module_publishes_no_success():
    crash, log = _run_with_env({"raw": {"feasible": True}}, "env2 missing module")
    assert crash is None, repr(crash)
    assert len(_import_errors(log)) == 1, log.errors
    assert "malformed structure" in _import_errors(log)[0]
    assert not log.successes, log.successes
    assert _import_summary(log) is None
    print("test_app_import_success_gate: envelope without 'module' -> rejection only")


# ---------------------------------------------------------------------------
# 5-6. Non-dict raw: the AttributeError leak and the falsy silent-accept.
# ---------------------------------------------------------------------------
def test_truthy_non_dict_raw_is_rejected_not_leaked():
    """Before 4D these raised AttributeError, which NEITHER handler catches."""
    for raw in ("x", [1], 5, 5.5, True, ("t",), {"nested": {"a": 1}}):
        if isinstance(raw, dict):
            continue
        crash, log = _run_with_env({"module": "M2", "raw": raw}, "raw=%r" % (raw,))
        assert crash is None, (
            "non-dict raw leaked an uncaught exception", repr(raw), repr(crash))
        errs = _import_errors(log)
        assert len(errs) == 1, (repr(raw), log.errors)
        assert "malformed structure" in errs[0], errs[0]
        assert not log.successes, (repr(raw), log.successes)
        assert _import_summary(log) is None, repr(raw)
    print("test_app_import_success_gate: truthy non-dict raw rejected, no AttributeError escape")


def test_falsy_non_dict_raw_is_rejected_not_silently_accepted():
    """Before 4D `(raw or {})` silently swallowed these into an empty mapping."""
    for raw in ([], "", 0, 0.0, False, ()):
        crash, log = _run_with_env({"module": "M2", "raw": raw}, "raw=%r" % (raw,))
        assert crash is None, (repr(raw), repr(crash))
        errs = _import_errors(log)
        assert len(errs) == 1, (repr(raw), log.errors)
        assert SHAPE_MESSAGE in errs[0], errs[0]
        assert not log.successes, (repr(raw), log.successes)
        assert _import_summary(log) is None, repr(raw)
    print("test_app_import_success_gate: falsy non-dict raw rejected, not silently accepted")


# ---------------------------------------------------------------------------
# 7-9. Valid envelopes, publication ORDER, and the summary contract.
# ---------------------------------------------------------------------------
def test_null_raw_error_envelope_keeps_existing_display():
    """adapter.run_module returns raw=None for ok=False. That is NOT a defect."""
    env2 = {"ok": False, "module": "M2", "method": "solve_m2_oscillatory", "raw": None,
            "error": {"kind": "ENGINE_VALIDATION", "field": "engine", "message": "x"},
            "kernel_digest": "0" * 64}
    crash, log = _run_with_env(env2, "valid ok=False envelope")
    assert crash is None, repr(crash)
    assert not _import_errors(log), log.errors
    assert log.successes == [SUCCESS_TEXT], log.successes
    summary = _import_summary(log)
    assert summary == {"module": "M2", "feasible": None, "status": None}, summary
    print("test_app_import_success_gate: raw=None error envelope display preserved exactly")


def test_valid_envelope_publishes_success_before_summary():
    env2 = {"ok": True, "module": "M2", "method": "solve_m2_oscillatory",
            "raw": {"feasible": True, "status": "EXECUTABLE_AND_PATH_SAFE"},
            "error": None, "kernel_digest": "0" * 64}
    crash, log = _run_with_env(env2, "valid ok=True envelope")
    assert crash is None, repr(crash)
    assert not _import_errors(log), log.errors
    kinds = [k for k, _p in log.events]
    assert "success" in kinds and "json" in kinds, log.events
    s_idx = next(i for i, (k, p) in enumerate(log.events)
                 if k == "success" and p == SUCCESS_TEXT)
    j_idx = next(i for i, (k, p) in enumerate(log.events)
                 if k == "json" and isinstance(p, dict)
                 and set(p) == {"module", "feasible", "status"})
    assert s_idx < j_idx, ("success must precede its summary", log.events)
    assert _import_summary(log) == {
        "module": "M2", "feasible": True, "status": "EXECUTABLE_AND_PATH_SAFE"}
    print("test_app_import_success_gate: valid import publishes success then summary, in order")


def test_import_summary_has_exactly_three_verbatim_keys():
    env2 = {"ok": True, "module": "C1", "method": "solve_repaired_concession_cascade",
            "raw": {"feasible": False, "status": "INFEASIBLE_OR_DILUTIVE_CASCADE",
                    "q_hedge_quantized": 2.341, "dW_total": 123.456},
            "error": None, "kernel_digest": "0" * 64}
    crash, log = _run_with_env(env2, "summary key contract")
    assert crash is None, repr(crash)
    summary = _import_summary(log)
    assert set(summary) == {"module", "feasible", "status"}, summary
    # Verbatim engine fields; no economics re-derived, no extra telemetry leaked.
    assert summary["module"] == "C1", summary
    assert summary["feasible"] is False, summary
    assert summary["status"] == "INFEASIBLE_OR_DILUTIVE_CASCADE", summary
    assert "dW_total" not in summary and "q_hedge_quantized" not in summary, summary
    print("test_app_import_success_gate: summary is exactly 3 verbatim fields, nothing recomputed")


# ---------------------------------------------------------------------------
# 10. The universal invariant across every fault shape and the valid path.
# ---------------------------------------------------------------------------
def test_no_attempt_ever_has_success_and_rejection():
    cases = [
        None, {}, {"module": "M2"}, {"raw": {}},
        {"module": "M2", "raw": "x"}, {"module": "M2", "raw": [1]},
        {"module": "M2", "raw": 5}, {"module": "M2", "raw": True},
        {"module": "M2", "raw": []}, {"module": "M2", "raw": ""},
        {"module": "M2", "raw": 0}, {"module": "M2", "raw": False},
        {"module": "M2", "raw": None},
        {"module": "M2", "raw": {"feasible": True, "status": "EXECUTABLE_AND_PATH_SAFE"}},
        {"module": "M2", "raw": {"feasible": False, "status": "LOSS_CEILING_VIOLATED"}},
        {"module": "M2", "raw": {}},
    ]
    for env2 in cases:
        crash, log = _run_with_env(env2, "sweep %r" % (env2,))
        assert crash is None, (repr(env2), repr(crash))
        # _run_with_env already asserts the invariant; assert the shape too.
        if _import_errors(log):
            assert not log.successes and _import_summary(log) is None, repr(env2)
        else:
            assert log.successes == [SUCCESS_TEXT], (repr(env2), log.successes)
            assert _import_summary(log) is not None, repr(env2)
    print("test_app_import_success_gate: %d envelope shapes, zero success+rejection pairs"
          % len(cases))


# ---------------------------------------------------------------------------
# 11-12. REAL sealed-kernel end-to-end (no engine stubbing).
# ---------------------------------------------------------------------------
def test_real_kernel_import_publishes_success_and_summary(kernel):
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
    print("test_app_import_success_gate: REAL kernel import -> success + verbatim summary")


def test_real_tampered_wrapper_still_discards_stored_feasible(kernel):
    cfg = base_cfg()
    cfg.validated()
    real = run_module(kernel, cfg)
    rep = io.build_report(cfg, real, account_diagnostics(kernel, cfg),
                          classify(cfg, real), scope_flags(cfg, real), kernel.digest)
    attack = json.loads(io.export_json(rep))
    attack["engine_envelope"]["raw"]["feasible"] = False
    attack["engine_envelope"]["raw"]["status"] = "ATTACKED"
    attack["engine_envelope"]["raw"]["q_hedge_quantized"] = 9999999
    attack["classification"] = {"action": "CLOSE", "reason": "INJECTED"}
    payload = json.dumps(attack).encode("utf-8")
    with mock_app({"__upload__": _Upload(payload)}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert log.successes == [SUCCESS_TEXT], log.successes
        summary = _import_summary(log)
        assert summary["feasible"] is True, ("stored feasible was trusted", summary)
        assert summary["status"] != "ATTACKED", summary
        assert summary["status"] == real["raw"]["status"], summary
        assert not _import_errors(log), log.errors
    print("test_app_import_success_gate: REAL tampered wrapper re-run; stored verdict discarded")


# ---------------------------------------------------------------------------
# 13-14. Exception discipline: no broad catch, existing handlers unchanged.
# ---------------------------------------------------------------------------
def test_runtime_error_from_import_still_propagates():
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
    print("test_app_import_success_gate: genuine RuntimeError still propagates unchanged")


def test_validation_error_from_import_uses_existing_handler():
    def boom(*a, **k):
        raise ValidationError("schema_version", "unsupported scenario schema")

    with mock_app({"__upload__": _Upload(bare_scenario_bytes())}) as (app, log, ov):
        app.import_and_rerun = boom
        crash = _run_main(app)
        assert crash is None, repr(crash)
        errs = _import_errors(log)
        assert len(errs) == 1, log.errors
        assert errs[0] == ("Import rejected — schema_version: unsupported scenario schema"), errs[0]
        assert not log.successes, log.successes
        assert _import_summary(log) is None
        _assert_no_success_rejection_pair(log, "ValidationError path")
    print("test_app_import_success_gate: ValidationError handler byte-identical, no success")


# ---------------------------------------------------------------------------
# 15-17. The independent current-scenario result is never suppressed.
# ---------------------------------------------------------------------------
def test_current_report_download_preserved_on_failed_import():
    """downloads == 1 is CORRECT: the current scenario is independently valid."""
    with mock_app({"__upload__": _Upload(bare_scenario_bytes())}) as (app, log, ov):
        _inject(app, None)
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert len(log.downloads) == 1, (
            "valid current-scenario export wrongly suppressed", log.downloads)
        assert len(log.codes) == 1, log.codes
        doc = json.loads(log.downloads[0][1])
        assert doc["kernel"]["sha256"] == KERNEL_SHA256, doc["kernel"]
        assert doc["engine_envelope"]["raw"]["feasible"] is True
        assert WITHHELD_CAPTION not in log.all_text()
        assert NO_REPORT_CAPTION not in log.all_text()
        assert len(_import_errors(log)) == 1, log.errors
    print("test_app_import_success_gate: current export preserved (downloads=1) on failed import")


def test_current_scenario_feasible_not_reinterpreted():
    with mock_app({"__upload__": _Upload(bare_scenario_bytes())}) as (app, log, ov):
        _inject(app, {"module": "M2", "raw": "x"})
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert _metric(log, "Engine feasible (verbatim)") == "True", log.metrics
        assert _action(log) in ("ADD", "REDUCE", "HOLD", "CLOSE"), _action(log)
        assert "INPUT REJECTED" not in log.all_text(), log.all_text()[:300]
    print("test_app_import_success_gate: current-scenario feasible/classification untouched")


def test_scope_and_no_go_banners_remain_on_failed_import():
    with mock_app({"__upload__": _Upload(bare_scenario_bytes())}) as (app, log, ov):
        _inject(app, None)
        crash = _run_main(app)
        assert crash is None, repr(crash)
        blob = log.all_text()
        for code in MANDATORY_CODES:
            assert code in blob, ("mandatory scope flag disappeared", code)
        assert "NOT A TRADING BOT" in blob
        assert "not a forecast" in blob.lower()
        assert "no guaranteed recovery" in blob.lower()
        assert any("NO-GO" in c for c in log.captions), log.captions
        _assert_no_raw_markup(log)
    print("test_app_import_success_gate: scope warnings and NO-GO banner intact")


# ---------------------------------------------------------------------------
# 18-20. Previously accepted 4A / 4B / 4C behaviour is unchanged.
# ---------------------------------------------------------------------------
def test_r38_strict_decode_gate_still_runs_first():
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
        assert len(errs) == 1 and UTF8_MESSAGE in errs[0], log.errors
        assert errs[0] == "Import rejected — json: " + UTF8_MESSAGE, errs[0]
        assert not log.successes and _import_summary(log) is None
        assert len(log.downloads) == 1, log.downloads
    print("test_app_import_success_gate: R-38 decode gate unchanged and still first")


def test_r30_export_rejection_still_handled():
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
    print("test_app_import_success_gate: R-30 export rejection unchanged")


def test_r04_escaping_still_applied():
    with mock_app({"P0": MARKUP}) as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        joined = "\n".join(log.texts())
        assert "INPUT REJECTED — P0" in joined, joined[:300]
        assert MARKUP_ESCAPED in joined, "escaped probe absent"
        _assert_no_raw_markup(log)
        assert _action(log) == "ABSTAIN", _action(log)
        assert not log.downloads and not log.successes
    print("test_app_import_success_gate: R-04 escaping unchanged")


# ---------------------------------------------------------------------------
# 21-23. Text/identity contracts and the no-upload default.
# ---------------------------------------------------------------------------
def test_success_text_is_byte_identical():
    env2 = {"module": "M2", "raw": {"feasible": True, "status": "EXECUTABLE_AND_PATH_SAFE"}}
    crash, log = _run_with_env(env2, "success text contract")
    assert crash is None, repr(crash)
    assert log.successes == [SUCCESS_TEXT], log.successes
    assert SUCCESS_TEXT == "Imported, validated and RE-RUN against the sealed kernel."
    print("test_app_import_success_gate: success string byte-identical to 4B/4C")


def test_shape_message_echoes_no_user_payload():
    marker = "SENSITIVE_MARKER_DO_NOT_ECHO"
    crash, log = _run_with_env({"module": "M2", "raw": marker}, "no-echo shape message")
    assert crash is None, repr(crash)
    errs = _import_errors(log)
    assert len(errs) == 1, log.errors
    assert SHAPE_MESSAGE in errs[0], errs[0]
    assert marker not in errs[0], "raw payload echoed into the rejection"
    blob = log.all_text() + "\n".join(log.codes)
    assert marker not in blob, "raw payload echoed somewhere in the UI"
    print("test_app_import_success_gate: shape-violation message is static, no payload echo")


def test_default_no_upload_publishes_no_import_success():
    with mock_app() as (app, log, ov):
        crash = _run_main(app)
        assert crash is None, repr(crash)
        assert not log.successes, log.successes
        assert not _import_errors(log), log.errors
        assert _import_summary(log) is None
        assert len(log.downloads) == 1 and len(log.codes) == 1
        assert "INPUT REJECTED" not in log.all_text()
    print("test_app_import_success_gate: no-upload default unchanged")


# ---------------------------------------------------------------------------
# 24. Integrity gate.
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
        assert got == want, ("Cycle 4D must not modify " + rel, got, want)
    print("test_app_import_success_gate: CP20 and %d read-only files byte-unchanged"
          % len(READ_ONLY_HASHES))


_TESTS = (
    (test_none_envelope_publishes_no_success, False),
    (test_empty_dict_envelope_publishes_no_success, False),
    (test_envelope_missing_raw_publishes_no_success, False),
    (test_envelope_missing_module_publishes_no_success, False),
    (test_truthy_non_dict_raw_is_rejected_not_leaked, False),
    (test_falsy_non_dict_raw_is_rejected_not_silently_accepted, False),
    (test_null_raw_error_envelope_keeps_existing_display, False),
    (test_valid_envelope_publishes_success_before_summary, False),
    (test_import_summary_has_exactly_three_verbatim_keys, False),
    (test_no_attempt_ever_has_success_and_rejection, False),
    (test_real_kernel_import_publishes_success_and_summary, True),
    (test_real_tampered_wrapper_still_discards_stored_feasible, True),
    (test_runtime_error_from_import_still_propagates, False),
    (test_validation_error_from_import_uses_existing_handler, False),
    (test_current_report_download_preserved_on_failed_import, False),
    (test_current_scenario_feasible_not_reinterpreted, False),
    (test_scope_and_no_go_banners_remain_on_failed_import, False),
    (test_r38_strict_decode_gate_still_runs_first, False),
    (test_r30_export_rejection_still_handled, False),
    (test_r04_escaping_still_applied, False),
    (test_success_text_is_byte_identical, False),
    (test_shape_message_echoes_no_user_payload, False),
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
