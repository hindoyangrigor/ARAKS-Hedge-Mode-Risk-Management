#!/usr/bin/env python3
"""Independent red-team contract for TWO PRESENTATION LABEL defects (R-01, R-02).

CYCLE-1B COLLECTION REPAIR — semantics unchanged, findings NOT weakened.

BEFORE: this module ran the engine, appended findings to a list and called
        sys.exit(1) AT IMPORT TIME. Under unrestricted `python -m pytest -q`
        that aborted collection with INTERNALERROR (exit 3), so two real
        application defects were reported as an infrastructure crash.
AFTER:  no import-time engine work and no import-time sys.exit. The two
        findings are ordinary FAILING pytest tests. The engine facts they
        depend on live in separate PASSING precondition tests, so a future
        engine change can never be mistaken for a presentation fix.

NOT xfail. NOT skipped. NOT ignored. NOT deselected.
These two tests are EXPECTED TO FAIL until Cycle 2 repairs presentation.py.
They must become green by fixing the application, never by editing this file.

Standalone reproducer preserved (same stdout, same exit codes):
    python tests/test_presentation_label_contract.py
        -> exit 1 while either finding is present
        -> exit 0 only when BOTH are genuinely fixed
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from input_models import ScenarioConfig, AccountConfig, ExchangeConfig
from adapter import Kernel, run_module
from presentation import classify

FINDING_C1 = ("C1: HOLD hides executed CLOSE 0.5 @98 and OPEN 0.5 @95; "
              "chronology needs distinct label")
FINDING_M2 = ("M2: label calls +5.054 net quantity; it is gross additions, "
              "signed exposure change is +0.372")
MISLEADING_M2_TEXT = "net planned quantity change +5.054"


def c1_cfg():
    return ScenarioConfig(
        module='C1',
        account=AccountConfig(P0=100.0, E_base=1000.0, L_max=500.0,
                              q_L=1.0, Pbar_L=100.0, ell_L=10.0, ell_S=10.0),
        c1_stages=[{'cutFraction': 0.5, 'cutPrice': 98.0, 'reEntryPrice': 95.0}])


def m2_cfg():
    return ScenarioConfig(
        module='M2',
        account=AccountConfig(P0=100.0, E_base=30.0, R_hist=-50.0, C_ext=40.0,
                              L_max=500.0, q_L=1.0, Pbar_L=100.0,
                              ell_L=20.0, ell_S=20.0),
        exchange=ExchangeConfig(phi_taker=.0005, mu_L=.05, mu_S=.05),
        dD0=40.0, P1=90.0, P2=100.0, T_k=50.0, s_dir=1)


# ---------------------------------------------------------------------------
# PASSING preconditions: the engine really did execute these flows.
# ---------------------------------------------------------------------------
def test_c1_engine_preconditions(kernel):
    """PASSES today. Establishes that C1 is a real close + re-entry path."""
    cfg = c1_cfg()
    env = run_module(kernel, cfg)
    assert env["ok"] and env["raw"]["feasible"] is True, env.get("error")
    ov = env["raw"]["orderVector"]
    assert ov["adjustmentSemantics"] == "GROSS_EXECUTED_FLOWS_OVER_PATH", ov
    assert ov["quantizedAdjustments"] == (0.5, 0.5, 0.0, 0.0), ov
    events = env["raw"]["executionEvents"]
    closes = [i for i, e in enumerate(events)
              if e.get("kind") == "CLOSE" and e.get("leg") == "L"
              and abs(float(e.get("qty", 0.0)) - 0.5) < 1e-12
              and abs(float(e.get("price", 0.0)) - 98.0) < 1e-12]
    opens = [i for i, e in enumerate(events)
             if e.get("kind") == "OPEN" and e.get("leg") == "L"
             and abs(float(e.get("qty", 0.0)) - 0.5) < 1e-12
             and abs(float(e.get("price", 0.0)) - 95.0) < 1e-12]
    assert len(closes) == 1, ("expected exactly one CLOSE 0.5 @98", events)
    assert len(opens) == 1, ("expected exactly one OPEN 0.5 @95", events)
    assert closes[0] < opens[0], ("chronology must be CLOSE@98 then OPEN@95", events)
    print("test_presentation_label_contract: C1 engine preconditions hold "
          "(CLOSE 0.5 @98 then OPEN 0.5 @95, gross flows over path)")


def test_m2_engine_preconditions(kernel):
    """PASSES today. Gross additions 5.054 vs signed exposure change +0.372."""
    cfg = m2_cfg()
    env = run_module(kernel, cfg)
    assert env["ok"] and env["raw"]["feasible"] is True, env.get("error")
    qh = float(env["raw"]["q_hedge_quantized"])
    dc = float(env["raw"]["dq_core_quantized"])
    assert abs(qh - 2.341) < 1e-9, qh
    assert abs(dc - 2.713) < 1e-9, dc
    assert abs((dc + qh) - 5.054) < 1e-9, dc + qh
    assert abs((dc - qh) - 0.372) < 1e-9, dc - qh
    print("test_presentation_label_contract: M2 engine preconditions hold "
          "(gross=5.054, signed=+0.372)")


# ---------------------------------------------------------------------------
# FAILING findings: R-01 and R-02. Expected red until Cycle 2.
# ---------------------------------------------------------------------------
def test_c1_executed_round_trip_must_not_be_labelled_hold(kernel):
    """R-01. EXPECTED TO FAIL on the current presentation.py.

    A transaction path that closed 0.5 LONG at 98 and re-opened 0.5 LONG at 95
    is not a no-op. Netting start/end holdings into HOLD hides the chronology.
    This asserts only != HOLD; it deliberately does NOT prescribe the
    replacement label, which is Cycle 2's design decision.
    """
    cfg = c1_cfg()
    env = run_module(kernel, cfg)
    assert env["ok"] and env["raw"]["feasible"] is True, env.get("error")
    label = classify(cfg, env)
    assert label["action"] != "HOLD", FINDING_C1 + " | observed=%r" % (label,)


def test_m2_gross_additions_must_not_be_labelled_net(kernel):
    """R-02. EXPECTED TO FAIL on the current presentation.py.

    2.341 SHORT hedge + 2.713 LONG core are unsigned gross additions. The
    signed initial exposure change is +0.372. Calling +5.054 "net planned
    quantity change" is a category error.
    """
    cfg = m2_cfg()
    env = run_module(kernel, cfg)
    assert env["ok"] and env["raw"]["feasible"] is True, env.get("error")
    qh = float(env["raw"]["q_hedge_quantized"])
    dc = float(env["raw"]["dq_core_quantized"])
    assert abs((dc - qh) - 0.372) < 1e-9, dc - qh
    label = classify(cfg, env)
    assert MISLEADING_M2_TEXT not in label["reason"], \
        FINDING_M2 + " | observed=%r" % (label,)


# ---------------------------------------------------------------------------
# Standalone reproducer: identical stdout/exit contract to the original file.
# ---------------------------------------------------------------------------
def _standalone() -> int:
    kernel = Kernel()
    failures = []

    c1 = c1_cfg()
    r1 = run_module(kernel, c1)
    assert r1['ok'] and r1['raw']['feasible'] is True
    assert r1['raw']['orderVector']['adjustmentSemantics'] == 'GROSS_EXECUTED_FLOWS_OVER_PATH'
    assert r1['raw']['orderVector']['quantizedAdjustments'] == (0.5, 0.5, 0.0, 0.0)
    if classify(c1, r1)['action'] == 'HOLD':
        failures.append(FINDING_C1)

    m2 = m2_cfg()
    r2 = run_module(kernel, m2)
    assert r2['ok'] and r2['raw']['feasible'] is True
    qh = r2['raw']['q_hedge_quantized']
    dc = r2['raw']['dq_core_quantized']
    assert abs(qh - 2.341) < 1e-9 and abs(dc - 2.713) < 1e-9
    net = dc - qh
    if MISLEADING_M2_TEXT in classify(m2, r2)['reason'] and abs(net - .372) < 1e-9:
        failures.append(FINDING_M2)

    for f in failures:
        print('CONFIRMED_PRESENTATION_FINDING', f)
    print('PRESENTATION_LABEL_CONTRACT: %d known findings; expected 2 on recovered source'
          % len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(_standalone())
