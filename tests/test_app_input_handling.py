"""CP20-UI-FIX-01 targeted regression: malformed user text must produce a
field-specific INPUT REJECTED display, never an uncaught Python exception.

Run BEFORE the app.py fix -> these tests FAIL (uncaught ValueError/JSONDecodeError).
Run AFTER  the app.py fix -> these tests PASS.
Non-visual: uses a labelled Streamlit stub. Real browser behaviour UNVERIFIED.
"""
from __future__ import annotations
import importlib
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class _Stop(Exception):
    pass


class _Log:
    def __init__(self):
        self.markdown = []
        self.errors = []
        self.downloads = []
        self.captions = []

    def text(self):
        return "\n".join(self.markdown + self.errors + self.captions)


class _St:
    __name__ = "streamlit"
    __version__ = "0.0.0-input-handling-stub"

    def __init__(self, log, ov):
        self._log = log
        self._ov = ov

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def _child(self):
        return _St(self._log, self._ov)

    def set_page_config(self, *a, **k):
        return None

    def columns(self, spec, **k):
        n = spec if isinstance(spec, int) else len(spec)
        return [self._child() for _ in range(n)]

    def tabs(self, labels, **k):
        return [self._child() for _ in labels]

    def expander(self, *a, **k):
        return self._child()

    def markdown(self, body="", **k):
        self._log.markdown.append(str(body))

    def title(self, body="", **k):
        self._log.markdown.append(str(body))

    def subheader(self, body="", **k):
        self._log.markdown.append(str(body))

    def header(self, body="", **k):
        self._log.markdown.append(str(body))

    def caption(self, body="", **k):
        self._log.captions.append(str(body))

    def write(self, *a, **k):
        self._log.markdown.append(" ".join(str(x) for x in a))

    def error(self, body="", **k):
        self._log.errors.append(str(body))

    def warning(self, body="", **k):
        self._log.errors.append(str(body))

    def info(self, body="", **k):
        self._log.markdown.append(str(body))

    def success(self, body="", **k):
        self._log.markdown.append(str(body))

    def metric(self, label="", value="", **k):
        self._log.markdown.append(f"{label}={value}")

    def table(self, data=None, **k):
        return None

    def json(self, data, **k):
        return None

    def code(self, body="", **k):
        return None

    def _key(self, label):
        s = str(label)
        if s.startswith("Maintenance tiers"):
            return "tiers"
        if s.startswith("exact_schedule"):
            return "exact_schedule"
        for sep in (" \u2014 ", " (", ":"):
            if sep in s:
                return s.split(sep)[0].strip()
        return s.strip()

    def _val(self, label, default):
        return self._ov.get(self._key(label), default)

    def selectbox(self, label, options, index=0, **k):
        opts = list(options)
        v = self._val(label, opts[index])
        return v if v in opts else opts[index]

    def text_input(self, label, value="", **k):
        return self._val(label, value)

    def text_area(self, label, value="", **k):
        return self._val(label, value)

    def number_input(self, label, value=None, **k):
        return self._val(label, value)

    def checkbox(self, label, value=False, **k):
        return bool(self._val(label, value))

    def file_uploader(self, label, **k):
        return None

    def download_button(self, label, data, **k):
        self._log.downloads.append(data)
        return False

    def stop(self):
        raise _Stop()

    @staticmethod
    def _memo(fn):
        box = {}

        def wrap(*a, **k):
            if "v" not in box:
                box["v"] = fn(*a, **k)
            return box["v"]

        return wrap

    def cache_resource(self, fn=None, **k):
        return self._memo if fn is None else self._memo(fn)

    def cache_data(self, fn=None, **k):
        return self.cache_resource(fn, **k)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)

        def _noop(*a, **k):
            return None

        return _noop


_APP = None
_LOG = None
_OV = None


def _app():
    global _APP, _LOG, _OV
    if _APP is None:
        _LOG = _Log()
        _OV = {}
        sys.modules["streamlit"] = _St(_LOG, _OV)
        sys.modules.pop("app", None)
        _APP = importlib.import_module("app")
    return _APP


def _run(overrides):
    app = _app()
    _LOG.markdown.clear()
    _LOG.errors.clear()
    _LOG.downloads.clear()
    _LOG.captions.clear()
    _OV.clear()
    _OV.update(overrides)
    crash = None
    try:
        app.main()
    except _Stop:
        pass
    except Exception as exc:  # noqa: BLE001 - an escape IS the defect
        crash = f"{type(exc).__name__}: {exc}"
    return _LOG, crash


def _action(log):
    m = re.search(r"Scenario classification:\s*([A-Z]+)", log.text())
    return m.group(1) if m else None


CASES = [
    ("c1_stages", {"Module": "C1", "stages": "[{not json"}, "c1_stages"),
    ("c1_stages_wrong_type", {"Module": "C1", "stages": '{"a":1}'}, "c1_stages"),
    ("c3", {"Module": "C3", "c3": "{oops"}, "c3"),
    ("c3_wrong_type", {"Module": "C3", "c3": "[1,2]"}, "c3"),
    ("tiers", {"tiers": "100,not_a_number,0"}, "tiers"),
    ("tiers_row_arity", {"tiers": "100,0.01"}, "tiers"),
    ("exact_schedule", {"exact_schedule": "0.0001,not_a_price"}, "exact_schedule"),
    ("exact_schedule_arity", {"exact_schedule": "0.0001"}, "exact_schedule"),
    ("a_list", {"Module": "M1", "N": 2, "a_list": "0.02,oops"}, "a_list"),
    ("n_f", {"n_f": "many"}, "n_f"),
]


def test_malformed_text_never_escapes_as_exception():
    for name, ov, _field in CASES:
        _log, crash = _run(ov)
        assert crash is None, f"{name}: uncaught exception escaped: {crash}"


def test_malformed_text_names_the_offending_field():
    for name, ov, field in CASES:
        log, _crash = _run(ov)
        blob = log.text()
        assert "INPUT REJECTED" in blob, f"{name}: no INPUT REJECTED block"
        assert field in blob, f"{name}: field {field!r} not named in the rejection display"


def test_malformed_text_abstains_and_offers_no_report():
    for name, ov, _field in CASES:
        log, _crash = _run(ov)
        assert _action(log) == "ABSTAIN", f"{name}: classification is {_action(log)!r}, expected ABSTAIN"
        assert not log.downloads, f"{name}: a report download was offered for rejected inputs"


def test_scope_warnings_survive_input_rejection():
    for name, ov, _field in CASES:
        log, _crash = _run(ov)
        blob = log.text()
        for code in ("THEORETICAL_SIMULATION", "NO_PRICE_FORECAST",
                     "PARTIAL_SCOPE_SINGLE_SYMBOL", "FULL_PATH_CAPITAL_NOT_CERTIFIED",
                     "DEPOSIT_IS_NOT_PROFIT"):
            assert code in blob, f"{name}: mandatory scope flag {code} disappeared"


def test_valid_inputs_still_run_the_engine():
    log, crash = _run({})
    assert crash is None, f"clean default run crashed: {crash}"
    assert "INPUT REJECTED" not in log.text(), "clean default run was rejected"
    assert _action(log) in ("ADD", "REDUCE", "HOLD", "CLOSE", "ABSTAIN")
    assert log.downloads, "clean default run produced no report download"


def test_valid_tier_and_schedule_text_still_accepted():
    log, crash = _run({"tiers": "5000,0.01,0\ninf,0.05,675",
                       "exact_schedule": "0.0001,100\n-0.0002,95"})
    assert crash is None, f"valid tier/schedule text crashed: {crash}"
    assert "INPUT REJECTED" not in log.text(), "valid tier/schedule text was rejected"


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print("PASS", fn.__name__)
        except AssertionError as exc:
            failed += 1
            print("FAIL", fn.__name__, "::", exc)
    print(f"TOTAL {len(fns)} tests, {failed} failed")
    sys.exit(1 if failed else 0)
