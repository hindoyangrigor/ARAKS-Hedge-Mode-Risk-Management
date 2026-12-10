"""Independent functional tests for scenario_io.py; sealed CP20 is never edited.

CYCLE-1B COLLECTION REPAIR — all 19 original checks preserved.
CYCLE-3A (R-03a/b) — two characterization checks INVERTED with the source fix:
  R-03a  top-level JSON list      : AttributeError -> ValidationError("root")
  R-03b  unknown nested acct key  : TypeError      -> ValidationError("account.<key>")
CYCLE-3B (R-03c) — one characterization check INVERTED with the strict-JSON fix:
  R-03c  bare `Infinity` -> reserved reversible sentinel, strict parser accepts.
CYCLE-3C (R-03d) — the LAST characterization check INVERTED with the value-scan
fix. A fake credential-shaped string under an innocent key is now REJECTED and
the rejection never echoes the value.

Still 19 checks, still 11 pytest functions, still `SUMMARY n / 19`, still exit 0
iff 19/19. The other 15 check intentions are unchanged.

NO CHARACTERIZATION CHECKS REMAIN IN THIS MODULE. `KNOWN_LIMITATIONS` is now
empty; every previously recorded scenario_io defect in this file is repaired
and reported in `REPAIRED`. This is NOT a security certification: the value
policy has documented false negatives (see scenario_io module docstring), and
R-04 (unsafe HTML) plus R-30 (app tab E handler) remain OPEN elsewhere.

Standalone: python tests/test_scenario_io_recovery.py -> exit 0 iff 19/19.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from input_models import (SCHEMA_VERSION, ScenarioConfig, AccountConfig, ExchangeConfig,
                          ValidationError, scenario_to_dict)
from adapter import Kernel, run_module, account_diagnostics
from presentation import scope_flags, classify
import scenario_io as io

EXPECTED_CHECK_COUNT = 19
CHECKS = {}
LIMITATIONS = []
REPAIRED = []

_JSON_STRING_RE = re.compile(r'"(?:[^"\\]|\\.)*"')

# Deliberately FAKE synthetic placeholder. Not a credential.
FAKE_SECRET_VALUE = "sk-live-THIS_IS_FAKE_NOT_A_REAL_TOKEN"


def _bare_nonfinite_tokens(text):
    """Detect bare literals only: blank out JSON string contents first.

    The reserved sentinel value "+Infinity" lives INSIDE a string, so a naive
    substring search would report a false positive.
    """
    stripped = _JSON_STRING_RE.sub('""', text)
    return [t for t in ("Infinity", "-Infinity", "NaN") if t in stripped]


def _reject_constant(token):
    raise AssertionError("non-standard JSON literal: %s" % token)


def check(label, condition):
    ok = bool(condition)
    CHECKS[label] = ok
    print(('PASS' if ok else 'FAIL') + ': ' + label)
    assert ok, label


def expects(label, errtypes, fn):
    try:
        fn()
        check(label, False)
    except errtypes:
        check(label, True)
    except Exception as exc:  # noqa: BLE001
        print('UNEXPECTED_EXCEPTION', label, type(exc).__name__, str(exc))
        check(label, False)


def base_cfg():
    return ScenarioConfig(
        module='M2',
        account=AccountConfig(P0=100, E_base=30, R_hist=-50, C_ext=40, L_max=500,
                              q_L=1, Pbar_L=100, ell_L=20, ell_S=20),
        exchange=ExchangeConfig(phi_taker=.0005, mu_L=.05, mu_S=.05),
        dD0=40, P1=90, P2=100, T_k=50, s_dir=1)


def _report(kernel):
    cfg = base_cfg()
    real = run_module(kernel, cfg)
    rep = io.build_report(cfg, real, account_diagnostics(kernel, cfg),
                          classify(cfg, real), scope_flags(cfg, real), kernel.digest)
    return cfg, real, rep


def test_real_engine_report_and_roundtrip(kernel):
    cfg, real, rep = _report(kernel)
    check('original M2 feasible and real engine returned',
          real['ok'] and real['raw'].get('feasible') is True)
    check('report has exact sealed CP20 digest and bytes',
          rep['kernel']['sha256'] == kernel.digest and rep['kernel']['bytes'] == 414360)
    check('report explicitly says NOT_CERTIFIED',
          rep['certification']['full_path_capital'] == 'NOT_CERTIFIED')
    check('report has all 51 raw keys',
          rep['engine_envelope']['raw'] == real['raw'] and len(real['raw']) == 51)
    serialized = io.export_json(rep)
    check('json object parses', isinstance(json.loads(serialized), dict))
    cfg_back, rerun = io.import_and_rerun(serialized, kernel, run_module, account_diagnostics)
    check('report full import same scenario',
          scenario_to_dict(cfg_back) == scenario_to_dict(cfg))
    check('import rerun actual engine verbatim', rerun['raw'] == real['raw'])


def test_tampered_verdict_is_recomputed(kernel):
    cfg, real, rep = _report(kernel)
    serialized = io.export_json(rep)
    attack = json.loads(serialized)
    attack['engine_envelope']['raw']['feasible'] = False
    attack['engine_envelope']['raw']['status'] = 'ATTACKED'
    attack['engine_envelope']['raw']['q_hedge_quantized'] = 9999999
    attack['classification'] = {'action': 'CLOSE', 'reason': 'INJECTED'}
    _, clean = io.import_and_rerun(json.dumps(attack), kernel, run_module, account_diagnostics)
    check('tampered verdict ignored and recomputed',
          clean['raw'] == real['raw'] and clean['raw']['feasible'] is True)


def test_bare_scenario_json_imports(kernel):
    cfg, real, _rep = _report(kernel)
    bare = json.dumps(scenario_to_dict(cfg))
    _, bare_rerun = io.import_and_rerun(bare, kernel, run_module, account_diagnostics)
    check('bare-scenario JSON can be imported', bare_rerun['raw'] == real['raw'])


def test_invalid_json_and_schema_fail_closed(kernel):
    expects('invalid JSON -> ValidationError', ValidationError,
            lambda: io.import_and_rerun('{invalid', kernel, run_module, account_diagnostics))
    expects('schema mismatch fails closed', ValidationError,
            lambda: io.import_and_rerun(json.dumps({'schema_version': 'bad'}),
                                        kernel, run_module, account_diagnostics))


def test_secret_like_keys_rejected_on_import_and_export(kernel):
    _cfg, _real, rep = _report(kernel)
    serialized = io.export_json(rep)
    secret = json.loads(serialized)
    secret['scenario']['api_key'] = 'test-placeholder'
    expects('secret-like key rejected', ValidationError,
            lambda: io.import_and_rerun(json.dumps(secret), kernel, run_module,
                                        account_diagnostics))
    expects('secret-like key rejected on export', ValidationError,
            lambda: io.export_json({'nested': {'api_key': 'dummy'}}))


def test_wallet_mode_rederives_e_base():
    wallet_cfg = ScenarioConfig(
        module='M2',
        account=AccountConfig(P0=100, R_hist=-50, capital_input_mode='WALLET',
                              wallet_input=950, E_base=0, q_L=1, Pbar_L=100),
        P1=90, P2=100, T_k=50)
    wallet_cfg.validated()
    round_cfg = io.config_from_dict(scenario_to_dict(wallet_cfg))
    check('WALLET mode derives E_base, never trusts stale E_base',
          round_cfg.account.E_base == 1000 and round_cfg.account.wallet == 950)


def test_isolated_path_not_certified_in_report(kernel):
    iso = ScenarioConfig(module='M2', exchange=ExchangeConfig(margin_mode='ISOLATED'),
                         P1=90, P2=100, T_k=50)
    iso_r = io.build_report(iso, {'ok': True, 'raw': {'feasible': True}}, {},
                            {'action': 'ABSTAIN'}, [], kernel.digest)
    check('isolated path expressly not certified',
          iso_r['certification']['isolated_path'] == 'NOT_CERTIFIED')


# ---------------------------------------------------------------------------
# CYCLE-3A: R-03a/b REPAIRED. Unchanged by Cycles 3B and 3C.
# ---------------------------------------------------------------------------
def test_r03a_top_level_list_is_field_specific_validation_error(kernel):
    """R-03a REPAIRED: '[]' must raise ValidationError('root'), not AttributeError."""
    observed = None
    field = None
    try:
        io.import_and_rerun('[]', kernel, run_module, account_diagnostics)
    except ValidationError as exc:
        observed = 'ValidationError'
        field = exc.field_name
    except Exception as exc:  # noqa: BLE001
        observed = type(exc).__name__
    REPAIRED.append(('top-level JSON list', observed, field))
    check('R-03a repaired: top-level JSON list raises field-specific ValidationError',
          observed == 'ValidationError' and field == 'root')


def test_r03b_unknown_nested_account_key_is_field_specific_validation_error():
    """R-03b REPAIRED: unknown account key must raise ValidationError, not TypeError."""
    observed = None
    field = None
    try:
        io.config_from_dict({'schema_version': SCHEMA_VERSION,
                             'account': {'bogus_unknown_input': 1}})
    except ValidationError as exc:
        observed = 'ValidationError'
        field = exc.field_name
    except Exception as exc:  # noqa: BLE001
        observed = type(exc).__name__
    REPAIRED.append(('unexpected nested account key', observed, field))
    check('R-03b repaired: unknown nested account key raises field-specific ValidationError',
          observed == 'ValidationError' and field == 'account.bogus_unknown_input')


# ---------------------------------------------------------------------------
# CYCLE-3B: R-03c REPAIRED. Unchanged by Cycle 3C.
# ---------------------------------------------------------------------------
def test_r03c_export_is_strict_json_with_reversible_sentinel():
    """R-03c REPAIRED: no bare non-finite literal; strict parser accepts export."""
    text = io.export_json({'maintenance_tiers': [[float('inf'), 0.01, 0]]})
    bare = _bare_nonfinite_tokens(text)
    strict_ok = True
    try:
        json.loads(text, parse_constant=_reject_constant)
    except Exception:  # noqa: BLE001
        strict_ok = False
    sentinel_present = io.JSON_NONFINITE_KEY in text
    REPAIRED.append(('JSON nonfinite serialization token',
                     'reserved sentinel' if sentinel_present else 'none',
                     'bare=%s' % bare))
    check('R-03c repaired: export is strict JSON (no bare Infinity/NaN) with reversible sentinel',
          strict_ok and not bare and sentinel_present)


# ---------------------------------------------------------------------------
# CYCLE-3C: R-03d REPAIRED. This check was inverted together with the
# secret-value scanning fix. The old "expects the fake secret to be exported"
# assertion is gone; it is NOT deleted, skipped or xfailed.
# ---------------------------------------------------------------------------
def test_r03d_secret_values_are_rejected_without_echo():
    """R-03d REPAIRED: a fake credential-shaped VALUE is rejected, never echoed.

    The fixture is a deliberately FAKE synthetic placeholder, not a credential.
    Neither the value nor any distinctive substring may appear in the error.
    """
    observed = None
    field = None
    leaked = True
    try:
        io.export_json({'instrument': FAKE_SECRET_VALUE})
    except ValidationError as exc:
        observed = 'ValidationError'
        field = exc.field_name
        blob = exc.field_name + '|' + exc.message + '|' + str(exc)
        leaked = ('THIS_IS_FAKE' in blob or 'NOT_A_REAL_TOKEN' in blob
                  or FAKE_SECRET_VALUE in blob)
    except Exception as exc:  # noqa: BLE001
        observed = type(exc).__name__
    REPAIRED.append(('secret-like VALUES not scanned', observed, field))
    check('R-03d repaired: secret-shaped VALUE rejected with field path and no echo',
          observed == 'ValidationError' and field == 'root.instrument' and not leaked)


_TESTS = (
    (test_real_engine_report_and_roundtrip, True),
    (test_tampered_verdict_is_recomputed, True),
    (test_bare_scenario_json_imports, True),
    (test_invalid_json_and_schema_fail_closed, True),
    (test_secret_like_keys_rejected_on_import_and_export, True),
    (test_wallet_mode_rederives_e_base, False),
    (test_isolated_path_not_certified_in_report, True),
    (test_r03a_top_level_list_is_field_specific_validation_error, True),
    (test_r03b_unknown_nested_account_key_is_field_specific_validation_error, False),
    (test_r03c_export_is_strict_json_with_reversible_sentinel, False),
    (test_r03d_secret_values_are_rejected_without_echo, False),
)


def _standalone() -> int:
    kernel = Kernel()
    failed = 0
    for fn, needs_kernel in _TESTS:
        try:
            fn(kernel) if needs_kernel else fn()
        except AssertionError as exc:
            failed += 1
            print('TEST FAILED:', fn.__name__, '::', exc)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print('TEST ERRORED:', fn.__name__, '::', type(exc).__name__, exc)
    print('SUMMARY', sum(CHECKS.values()), '/', len(CHECKS))
    print('KNOWN_LIMITATIONS', LIMITATIONS)
    print('REPAIRED', REPAIRED)
    missing = EXPECTED_CHECK_COUNT - len(CHECKS)
    if missing:
        print('INCOMPLETE: %d of %d checks never ran (a test aborted early)'
              % (missing, EXPECTED_CHECK_COUNT))
    return 1 if (failed or missing or not all(CHECKS.values())) else 0


if __name__ == "__main__":
    sys.exit(_standalone())
