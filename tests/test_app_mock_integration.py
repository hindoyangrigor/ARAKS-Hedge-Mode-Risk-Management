"""RECOVERY 05 / CYCLE-1B: a Streamlit stub probes app.py Python control flow
against the actual sealed CP20 engine. This is NOT a browser/rendering test.
app.py is never modified.

CYCLE-1B COLLECTION REPAIR
--------------------------
BEFORE: at import time this module executed
            sys.modules['streamlit'] = FakeStreamlit()
            import app
        globally, and defined zero test_* functions. pytest imported it during
        collection, collected nothing, and leaked a fake `streamlit` plus a
        bound `app` module into every later test module.
AFTER:  the mock is installed only inside `mock_streamlit_app()`, a context
        manager that RESTORES the previous sys.modules entries on exit. Each
        test opens its own context, so there is no cross-test leakage. The
        former __main__ cases are now 11 real pytest tests, plus one test that
        proves the restoration.

STALE EXPECTATIONS CORRECTED (UI-FIX-01)
----------------------------------------
Three cases previously asserted `isinstance(exc, ValueError)` — i.e. they
required app.py to CRASH on malformed user text:
    bad C1 JSON, bad C3 JSON, bad tier value.
The independently accepted CP20-UI-FIX-01 app.py catches those and displays a
field-specific rejection, so no exception escapes and the old assertion is
stale (it would now fail with exc=None). They are corrected to the accepted
contract and made STRICTER than before, requiring ALL of:
    no uncaught exception, st.error displayed, an INPUT REJECTED block naming
    the offending field, classification ABSTAIN, and NO report download.
Provenance for the accepted behaviour: tests/test_app_input_handling.py
(6 tests, independently executed and passing) and the UI-FIX-01 adjudication.
No application behaviour was changed to satisfy these tests.

FakeStreamlit is preserved as audited, including cache_resource returning the
undecorated function (so load_kernel() re-loads the gated Kernel per main()).

Standalone: python tests/test_app_mock_integration.py -> exit 0 iff all pass.
"""
from __future__ import annotations

import contextlib
import importlib
import re
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TIERS_LABEL = ('Maintenance tiers: one row per line as max_notional,mu,deduction '
               '(last row inf). Leave empty for scalar mu.')
P0_LABEL = 'P0 — current mark price'

MODULE_KEYS = ('M2', 'FORWARD', 'INVERSE', 'M1', 'C1', 'C2', 'C3')


class FakeElement:
    def __init__(self, ui): self.ui = ui
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def __getattr__(self, name): return getattr(self.ui, name)


class FakeStreamlit(types.ModuleType):
    def __init__(self):
        super().__init__('streamlit')
        self.overrides = {}
        self.calls = []
        self.downloads = []
    def _record(self, name, *args):
        self.calls.append((name, args))
    def set_page_config(self, **kw): self._record('set_page_config', kw)
    def cache_resource(self, **kw): return lambda f: f
    def markdown(self, text, **kw): self._record('markdown', str(text))
    def title(self, label): self._record('title', label)
    def subheader(self, label): self._record('subheader', label)
    def caption(self, label): self._record('caption', label)
    def info(self, label): self._record('info', label)
    def success(self, label): self._record('success', label)
    def error(self, label): self._record('error', label)
    def stop(self): raise RuntimeError('st.stop invoked')
    def json(self, obj): self._record('json', obj)
    def code(self, obj, language=None): self._record('code', obj)
    def table(self, obj): self._record('table', obj)
    def metric(self, label, value, **kw): self._record('metric', (label, value))
    def tabs(self, labels):
        self._record('tabs', labels)
        return [FakeElement(self) for x in labels]
    def columns(self, cols):
        n = cols if isinstance(cols, int) else len(cols)
        return [FakeElement(self) for _ in range(n)]
    def expander(self, label, **kw):
        self._record('expander', label)
        return FakeElement(self)
    def selectbox(self, label, options, index=0, **kw):
        self._record('selectbox', label)
        return self.overrides.get(label, options[index])
    def number_input(self, label, value=0, **kw):
        self._record('number_input', label)
        return self.overrides.get(label, value)
    def text_input(self, label, value='', **kw):
        self._record('text_input', label)
        return self.overrides.get(label, value)
    def text_area(self, label, value='', **kw):
        self._record('text_area', label)
        return self.overrides.get(label, value)
    def checkbox(self, label, value=False, **kw):
        self._record('checkbox', label)
        return self.overrides.get(label, value)
    def download_button(self, label, data, **kw):
        self._record('download_button', label)
        self.downloads.append((label, data))
        return False
    def file_uploader(self, label, **kw):
        self._record('file_uploader', label)
        return self.overrides.get(label, None)


@contextlib.contextmanager
def mock_streamlit_app():
    """Install the fake streamlit + a fresh app import, then RESTORE both.

    Restoration is unconditional (finally), including on assertion failure,
    so no other test module can observe this double.
    """
    saved_st = sys.modules.get('streamlit')
    saved_app = sys.modules.get('app')
    ui = FakeStreamlit()
    sys.modules['streamlit'] = ui
    sys.modules.pop('app', None)
    try:
        app_module = importlib.import_module('app')
        yield ui, app_module
    finally:
        sys.modules.pop('app', None)
        if saved_app is not None:
            sys.modules['app'] = saved_app
        if saved_st is None:
            sys.modules.pop('streamlit', None)
        else:
            sys.modules['streamlit'] = saved_st


def run_case(ui, app, label, overrides=None, expected=None, field=None):
    """expected=None       -> clean run: tabs, mandatory scope flags, 1 report.
       expected='validation' -> rejected run: no escape, st.error, named field,
                                ABSTAIN, zero reports.
    """
    ui.calls = []
    ui.downloads = []
    ui.overrides = dict(overrides or {})
    exc = None
    try:
        app.main()
    except Exception as e:  # noqa: BLE001 - an escape IS the defect
        exc = e
    errors = [x[1][0] for x in ui.calls if x[0] == 'error']
    markdowns = [x[1][0] for x in ui.calls if x[0] == 'markdown']
    blob = '\n'.join(markdowns + errors)
    status = ('EXCEPTION ' + type(exc).__name__ + ': ' + str(exc)[:80]) if exc else 'OK'
    print(f'{label:26} {status}; metrics={sum(c[0] == "metric" for c in ui.calls)} '
          f'downloads={len(ui.downloads)} errors={len(errors)}')
    if expected == 'validation':
        assert exc is None, (label, 'uncaught exception escaped', exc)
        assert errors, (label, 'no st.error displayed')
        assert len(ui.downloads) == 0, (label, 'report offered for rejected input')
        assert 'INPUT REJECTED' in blob, (label, 'no INPUT REJECTED block')
        if field is not None:
            assert field in blob, (label, 'field %r not named in rejection' % field)
        m = re.search(r'Scenario classification:\s*([A-Z]+)', blob)
        assert m is not None, (label, 'no classification rendered')
        assert m.group(1) == 'ABSTAIN', (label, m.group(1))
    else:
        assert exc is None, (label, exc)
        assert any(c[0] == 'tabs' for c in ui.calls), label
        assert any(c[0] == 'markdown' and 'NO_PRICE_FORECAST' in c[1][0]
                   for c in ui.calls), label
        assert any(c[0] == 'markdown' and 'PARTIAL_SCOPE_SINGLE_SYMBOL' in c[1][0]
                   for c in ui.calls), label
        assert len(ui.downloads) == 1, label
    return ui.calls, ui.downloads


# ---------------------------------------------------------------------------
# 7 module control-flow cases (unchanged expectations)
# ---------------------------------------------------------------------------
def test_module_m2():
    with mock_streamlit_app() as (ui, app):
        run_case(ui, app, 'module M2', {'Module': 'M2'})


def test_module_forward():
    with mock_streamlit_app() as (ui, app):
        run_case(ui, app, 'module FORWARD', {'Module': 'FORWARD'})


def test_module_inverse():
    with mock_streamlit_app() as (ui, app):
        run_case(ui, app, 'module INVERSE', {'Module': 'INVERSE'})


def test_module_m1():
    with mock_streamlit_app() as (ui, app):
        run_case(ui, app, 'module M1', {'Module': 'M1'})


def test_module_c1():
    with mock_streamlit_app() as (ui, app):
        run_case(ui, app, 'module C1', {'Module': 'C1'})


def test_module_c2():
    with mock_streamlit_app() as (ui, app):
        run_case(ui, app, 'module C2', {'Module': 'C2'})


def test_module_c3():
    with mock_streamlit_app() as (ui, app):
        run_case(ui, app, 'module C3', {'Module': 'C3'})


# ---------------------------------------------------------------------------
# 4 rejection cases. The first three had STALE ValueError expectations.
# ---------------------------------------------------------------------------
def test_bad_c1_json_is_rejected_not_raised():
    """Was expected_error=ValueError (stale pre-UI-FIX-01). Now stricter."""
    with mock_streamlit_app() as (ui, app):
        run_case(ui, app, 'bad C1 JSON', {'Module': 'C1', 'stages': '[{invalid}'},
                 expected='validation', field='c1_stages')


def test_bad_c3_json_is_rejected_not_raised():
    """Was expected_error=ValueError (stale pre-UI-FIX-01). Now stricter."""
    with mock_streamlit_app() as (ui, app):
        run_case(ui, app, 'bad C3 JSON', {'Module': 'C3', 'c3': '[{invalid}'},
                 expected='validation', field='c3')


def test_bad_tier_value_is_rejected_not_raised():
    """Was expected_error=ValueError (stale pre-UI-FIX-01). Now stricter."""
    with mock_streamlit_app() as (ui, app):
        run_case(ui, app, 'bad tier value', {TIERS_LABEL: 'inf,not_a_number,0'},
                 expected='validation', field='tiers')


def test_invalid_p0_zero_is_rejected():
    """Expectation unchanged from the original file."""
    with mock_streamlit_app() as (ui, app):
        run_case(ui, app, 'invalid P0 = 0', {P0_LABEL: 0.0},
                 expected='validation', field='P0')


# ---------------------------------------------------------------------------
# Isolation proof: the double must not leak into other test modules.
# ---------------------------------------------------------------------------
def test_streamlit_and_app_modules_are_restored():
    before_st = sys.modules.get('streamlit')
    before_app = sys.modules.get('app')
    with mock_streamlit_app() as (ui, app):
        assert sys.modules['streamlit'] is ui
        assert sys.modules['app'] is app
    assert sys.modules.get('streamlit') is before_st, 'streamlit double leaked'
    assert sys.modules.get('app') is before_app, 'app module leaked'
    print('test_app_mock_integration: sys.modules streamlit/app restored exactly')


_CASES = (
    ('module M2', {'Module': 'M2'}, None, None),
    ('module FORWARD', {'Module': 'FORWARD'}, None, None),
    ('module INVERSE', {'Module': 'INVERSE'}, None, None),
    ('module M1', {'Module': 'M1'}, None, None),
    ('module C1', {'Module': 'C1'}, None, None),
    ('module C2', {'Module': 'C2'}, None, None),
    ('module C3', {'Module': 'C3'}, None, None),
    ('bad C1 JSON', {'Module': 'C1', 'stages': '[{invalid}'}, 'validation', 'c1_stages'),
    ('bad C3 JSON', {'Module': 'C3', 'c3': '[{invalid}'}, 'validation', 'c3'),
    ('bad tier value', {TIERS_LABEL: 'inf,not_a_number,0'}, 'validation', 'tiers'),
    ('invalid P0 = 0', {P0_LABEL: 0.0}, 'validation', 'P0'),
)


def _standalone() -> int:
    failed = 0
    with mock_streamlit_app() as (ui, app):
        for label, overrides, expected, field in _CASES:
            try:
                run_case(ui, app, label, overrides, expected=expected, field=field)
            except AssertionError as exc:
                failed += 1
                print('CASE FAILED:', label, '::', exc)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print('CASE ERRORED:', label, '::', type(exc).__name__, exc)
    print('CASES %d, FAILED %d' % (len(_CASES), failed))
    if not failed:
        print('PASS: mock Streamlit full Python control flow exercised. '
              'Browser/rendering NOT tested.')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(_standalone())
