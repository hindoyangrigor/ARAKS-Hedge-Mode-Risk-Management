"""Presentation-layer recovery checks against the REAL CP20 engine.

CYCLE-1B COLLECTION REPAIR — all 14 original checks preserved verbatim.

BEFORE: module-level Kernel(), two engine runs, 14 printed checks and
        `if not all(...): sys.exit(1)` AT IMPORT TIME.
AFTER:  no import-time engine work, no import-time sys.exit. The same 14
        labelled checks now ASSERT inside 5 pytest tests. Labels and the
        `SUMMARY n / 14` line are unchanged for log comparability.

The C1 `C1_CONCERN` line is deliberately kept as a PRINTED OBSERVATION, not
as a passing assertion. The binding assertion for that defect (R-01) lives in
tests/test_presentation_label_contract.py and is currently FAILING. Turning
the observation into a green assert here would launder a known defect.

Standalone: python tests/test_presentation_recovery.py  -> exit 0 iff 14/14.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from input_models import ScenarioConfig, AccountConfig, ExchangeConfig
from adapter import Kernel, run_module
from presentation import scope_flags, classify, order_deltas, headline_metrics

EXPECTED_CHECK_COUNT = 14
CHECKS = {}


def ck(label, expr):
    ok = bool(expr)
    CHECKS[label] = ok
    print(('PASS' if ok else 'FAIL'), label)
    assert ok, label


def m2_cfg():
    return ScenarioConfig(
        module='M2',
        account=AccountConfig(P0=100, E_base=30, R_hist=-50, C_ext=40, L_max=500,
                              q_L=1, Pbar_L=100, ell_L=20, ell_S=20),
        exchange=ExchangeConfig(phi_taker=.0005, mu_L=.05, mu_S=.05),
        dD0=40, P1=90, P2=100, T_k=50, s_dir=1)


def c1_cfg():
    return ScenarioConfig(
        module='C1',
        account=AccountConfig(P0=100, E_base=1000, R_hist=0, C_ext=0, L_max=500,
                              q_L=1, Pbar_L=100, ell_L=10, ell_S=10),
        c1_stages=[{'cutFraction': 0.5, 'cutPrice': 98, 'reEntryPrice': 95}])


def test_m2_anchor_scope_deltas_and_headline(kernel):
    cfg = m2_cfg()
    r = run_module(kernel, cfg)
    assert r["ok"], r.get("error")
    print('M2 envelope', r['ok'], r['raw'].get('feasible'), r['raw'].get('status'))
    print('M2 classify', classify(cfg, r))
    print('M2 deltas', order_deltas(cfg, r['raw']))
    codes = [x['code'] for x in scope_flags(cfg, r)]
    print('M2 flags', codes)
    ck('M2 status', r['ok'] and r['raw']['feasible'] is True)
    ck('stage1 warning on accepted M2', 'STAGE1_SCOPED_DEPOSIT' in codes)
    ck('fullpath warning on accepted M2', 'FULL_PATH_CAPITAL_NOT_CERTIFIED' in codes)
    ck('M2 deltas 2', len(order_deltas(cfg, r['raw'])['rows']) == 2)
    ck('M2 headline shows true E',
       any(x['key'] == 'E_P1_post_quantized' for x in headline_metrics(cfg, r['raw'])))


def test_missing_false_and_error_all_abstain():
    cfg = m2_cfg()
    ck('missing is ABSTAIN',
       classify(cfg, {'ok': True, 'raw': {'status': 'ESTIMATE_ONLY'}})['action'] == 'ABSTAIN')
    ck('false is ABSTAIN',
       classify(cfg, {'ok': True, 'raw': {'feasible': False, 'status': 'NO'}})['action'] == 'ABSTAIN')
    ck('error is ABSTAIN',
       classify(cfg, {'ok': False, 'error': {'kind': 'MISSING', 'message': 'test'}})['action'] == 'ABSTAIN')


def test_isolated_always_abstains_and_warns():
    cfg_iso = ScenarioConfig(module='M2',
                             exchange=ExchangeConfig(margin_mode='ISOLATED'),
                             account=AccountConfig(ell_L=10, ell_S=10))
    ck('isolated always ABSTAIN',
       classify(cfg_iso, {'ok': True, 'raw': {'feasible': True, 'status': 'SAFE',
                                            'dq_core_quantized': 1}})['action'] == 'ABSTAIN')
    ck('isolated warning',
       'ISOLATED_PATH_NOT_CERTIFIED' in
       [x['code'] for x in scope_flags(cfg_iso, {'ok': True, 'raw': {'feasible': True}})])


def test_independent_leverage_and_c3_estimate_warnings():
    cfg_lev = ScenarioConfig(module='C3', account=AccountConfig(ell_L=10, ell_S=25))
    codes = [x['code'] for x in scope_flags(cfg_lev, {'ok': True, 'raw': {}})]
    ck('leverage warning', 'INDEPENDENT_LEVERAGE_IS_SIMULATION' in codes)
    ck('C3 estimate warning', 'ESTIMATE_ONLY_NOT_EXECUTABLE' in codes)


def test_c1_report_has_executed_transaction(kernel):
    cfg_c1 = c1_cfg()
    r1 = run_module(kernel, cfg_c1)
    assert r1["ok"], ("C1 envelope not ok; raw is unavailable", r1.get("error"))
    print('C1 envelope', r1['ok'], r1['raw'].get('feasible'), r1['raw'].get('status'))
    print('C1 raw keys', sorted(r1['raw'].keys()))
    print('C1 report', str(r1['raw'].get('reports'))[:1400])
    print('C1 classify', classify(cfg_c1, r1))
    print('C1 deltas', order_deltas(cfg_c1, r1['raw']))
    ck('C1 report has transaction',
       bool(r1['raw'].get('reports') and r1['raw']['reports'][0].get('cutQty', 0) > 0))
    ck('C1 is feasible', r1['raw'].get('feasible') is True)
    if r1['raw'].get('feasible') is True and r1['raw'].get('reports'):
        # OBSERVATION ONLY. R-01 is asserted (and currently FAILS) in
        # tests/test_presentation_label_contract.py. Do not assert here.
        print('C1_CONCERN', 'HOLD despite nonzero cut/reentry:',
              classify(cfg_c1, r1)['action'],
              'count=', len(order_deltas(cfg_c1, r1['raw'])['rows']),
              '(see R-01 in test_presentation_label_contract.py)')


_TESTS = (
    (test_m2_anchor_scope_deltas_and_headline, True),
    (test_missing_false_and_error_all_abstain, False),
    (test_isolated_always_abstains_and_warns, False),
    (test_independent_leverage_and_c3_estimate_warnings, False),
    (test_c1_report_has_executed_transaction, True),
)


def _standalone() -> int:
    k = Kernel()
    failed = 0
    for fn, needs_kernel in _TESTS:
        try:
            fn(k) if needs_kernel else fn()
        except AssertionError as exc:
            failed += 1
            print('TEST FAILED:', fn.__name__, '::', exc)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print('TEST ERRORED:', fn.__name__, '::', type(exc).__name__, exc)
    print('SUMMARY', sum(CHECKS.values()), '/', len(CHECKS))
    missing = EXPECTED_CHECK_COUNT - len(CHECKS)
    if missing:
        print('INCOMPLETE: %d of %d checks never ran (a test aborted early)'
              % (missing, EXPECTED_CHECK_COUNT))
    return 1 if (failed or missing or not all(CHECKS.values())) else 0


if __name__ == "__main__":
    sys.exit(_standalone())
