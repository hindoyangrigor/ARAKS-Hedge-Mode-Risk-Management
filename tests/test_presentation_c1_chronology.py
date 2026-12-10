"""CYCLE-2A (R-01) targeted regression: C1 chronological executed flows.

Scope: presentation.py only. The sealed CP20 engine is read-only; no economics
are re-derived here. Every real-engine assertion below reads literal engine
fields. Synthetic envelopes are labelled SYNTHETIC and certify nothing about
venue margin, liquidation or market outcomes.

Collection-safe by construction: no import-time engine work, no sys.exit at
import, no mutation of sys.modules. Uses the gate-verified session `kernel`
fixture from tests/conftest.py.

Design note: the defect tests assert `action != "HOLD"`, the `basis` field and
the chronology content. The specific choice of ABSTAIN as the vocabulary action
is pinned in ONE separate design-decision test
(test_c1_abstain_is_label_scope_not_engine_rejection) so it can be revisited by
an adjudicator without editing the defect assertions.

R-02 (M2 gross-as-net) is NOT addressed here and must remain an ordinary failing
test in tests/test_presentation_label_contract.py until Cycle 2B.

Standalone: python tests/test_presentation_c1_chronology.py -> exit 0 iff all pass.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from input_models import ScenarioConfig, AccountConfig, ExchangeConfig
from adapter import Kernel, run_module
from presentation import (CLASSIFICATIONS, CLASSIFICATION_BASES, GROSS_PATH_SEMANTICS,
                          classify, order_deltas, scope_flags)

MANDATORY_CODES = (
    "THEORETICAL_SIMULATION",
    "NO_PRICE_FORECAST",
    "PARTIAL_SCOPE_SINGLE_SYMBOL",
    "FULL_PATH_CAPITAL_NOT_CERTIFIED",
    "DEPOSIT_IS_NOT_PROFIT",
)


def c1_long_cfg():
    """Same fixture as the accepted R-01 reproducer. LONG core, cut@98, re@95."""
    return ScenarioConfig(
        module='C1',
        account=AccountConfig(P0=100.0, E_base=1000.0, L_max=500.0,
                              q_L=1.0, Pbar_L=100.0, ell_L=10.0, ell_S=10.0),
        c1_stages=[{'cutFraction': 0.5, 'cutPrice': 98.0, 'reEntryPrice': 95.0}])


def c1_short_cfg():
    """Mirrored SHORT core: buy back low at 98, re-short high at 102.

    Accretive for s_dir=-1 because P_re must EXCEED
    P_cut * (s_dir - f_cut) / (s_dir + f_re) ~ 98.0686 with default fees.
    """
    return ScenarioConfig(
        module='C1', s_dir=-1,
        account=AccountConfig(P0=100.0, E_base=1000.0, L_max=500.0,
                              q_S=1.0, Pbar_S=100.0, ell_L=10.0, ell_S=10.0),
        c1_stages=[{'cutFraction': 0.5, 'cutPrice': 98.0, 'reEntryPrice': 102.0}])


def gross_env(*, open_L=0.0, close_L=0.0, open_S=0.0, close_S=0.0,
              end_L=0.0, end_S=0.0, feasible=True,
              status="EXECUTABLE_ACCRETIVE_CASCADE", events=None,
              terminal_price=None):
    """SYNTHETIC path-ledger envelope. NOT a real solver run.

    Used only to exercise presentation branch coverage (empty paths, opens-only,
    closes-only, precedence). It certifies no real C1/C2 economics.
    """
    ov = {"adjustmentSemantics": GROSS_PATH_SEMANTICS,
          "quantizedAdjustments": (open_L, close_L, open_S, close_S),
          "quantizedLots": (end_L, end_S),
          "netExposure": end_L - end_S,
          "grossExposure": end_L + end_S,
          "postQuantizationMarginFeasible": bool(feasible)}
    raw = {"status": status, "orderVector": ov}
    if feasible is not None:
        raw["feasible"] = feasible
    if events is not None:
        raw["executionEvents"] = events
        raw["chronologicalLedger"] = {"terminalEvaluationPrice": terminal_price}
    return {"ok": True, "module": "C1", "method": "solve_repaired_concession_cascade",
            "error": None, "kernel_digest": "0" * 64, "raw": raw}


def _cfg_for(existing_L=0.0, existing_S=0.0, module="C1"):
    return ScenarioConfig(
        module=module,
        account=AccountConfig(P0=100.0, E_base=1000.0, L_max=500.0,
                              q_L=existing_L, q_S=existing_S,
                              Pbar_L=100.0 if existing_L > 0 else 0.0,
                              Pbar_S=100.0 if existing_S > 0 else 0.0,
                              ell_L=10.0, ell_S=10.0))


# ---------------------------------------------------------------------------
# REAL ENGINE: positive assertions on the executed chronology.
# ---------------------------------------------------------------------------
def test_c1_real_engine_executes_close_then_open(kernel):
    env = run_module(kernel, c1_long_cfg())
    assert env["ok"] and env["raw"]["feasible"] is True, env.get("error")
    ov = env["raw"]["orderVector"]
    assert ov["adjustmentSemantics"] == GROSS_PATH_SEMANTICS
    assert ov["quantizedAdjustments"] == (0.5, 0.5, 0.0, 0.0), ov
    assert ov["quantizedLots"] == (1.0, 0.0), ov
    events = env["raw"]["executionEvents"]
    closes = [i for i, e in enumerate(events)
              if e.get("kind") == "CLOSE" and e.get("leg") == "L"
              and abs(float(e["qty"]) - 0.5) < 1e-12
              and abs(float(e["price"]) - 98.0) < 1e-12]
    opens = [i for i, e in enumerate(events)
             if e.get("kind") == "OPEN" and e.get("leg") == "L"
             and abs(float(e["qty"]) - 0.5) < 1e-12
             and abs(float(e["price"]) - 95.0) < 1e-12]
    assert len(closes) == 1 and len(opens) == 1, events
    assert closes[0] < opens[0], ("CLOSE@98 must precede OPEN@95", events)
    marks = [i for i, e in enumerate(events) if e.get("kind") == "TERMINAL_MARK"]
    assert len(marks) == 1 and marks[0] > opens[0], events
    print("test_presentation_c1_chronology: real C1 CLOSE 0.5 LONG @98 -> OPEN 0.5 LONG @95, "
          "endpoint LONG 1.0 unchanged")


def test_c1_classification_reports_chronology_not_noop(kernel):
    cfg = c1_long_cfg()
    env = run_module(kernel, cfg)
    assert env["ok"] and env["raw"]["feasible"] is True, env.get("error")
    cls = classify(cfg, env)
    assert cls["action"] in CLASSIFICATIONS
    assert cls["action"] != "HOLD", ("R-01 regression: executed rotation labelled HOLD", cls)
    assert cls["basis"] in CLASSIFICATION_BASES
    assert cls["basis"] == "MIXED_CHRONOLOGICAL_FLOWS", cls
    reason = cls["reason"]
    assert "feasible=True" in reason, reason
    assert GROSS_PATH_SEMANTICS in reason, reason
    assert "CLOSE 0.5 LONG @98" in reason, reason
    assert "OPEN 0.5 LONG @95" in reason, reason
    assert reason.index("CLOSE 0.5 LONG @98") < reason.index("OPEN 0.5 LONG @95"), reason
    assert "total opened 0.5" in reason and "total closed 0.5" in reason, reason
    assert "endpoint change is LONG 0 / SHORT 0" in reason, reason
    assert "NOT evidence that nothing executed" in reason, reason
    assert "terminal valuation flatten" in reason, reason
    assert "not a scenario instruction" in reason, reason
    print("test_presentation_c1_chronology: classify reports chronology, basis=%s action=%s"
          % (cls["basis"], cls["action"]))


def test_c1_abstain_is_label_scope_not_engine_rejection(kernel):
    """DESIGN DECISION (adjudicable): ABSTAIN is the label-scope verdict.

    Endpoint holdings are unchanged, so ADD/REDUCE/CLOSE would each assert a
    position change that did not occur, and HOLD asserts no operation. ABSTAIN
    with an explicit reason is the only truthful option in the fixed vocabulary.
    If an adjudicator prefers a different action, change THIS test only.
    """
    cfg = c1_long_cfg()
    env = run_module(kernel, cfg)
    assert env["ok"] is True and env["error"] is None
    assert env["raw"]["feasible"] is True
    cls = classify(cfg, env)
    assert cls["action"] == "ABSTAIN", cls
    assert "not an engine rejection" in cls["reason"], cls
    assert "feasible=True" in cls["reason"], cls
    print("test_presentation_c1_chronology: ABSTAIN is label-scope, engine feasible=True preserved")


def test_c1_order_deltas_expose_gross_flows(kernel):
    cfg = c1_long_cfg()
    env = run_module(kernel, cfg)
    assert env["ok"] and env["raw"]["feasible"] is True
    od = order_deltas(cfg, env["raw"])
    assert od["semantics"] == GROSS_PATH_SEMANTICS, od
    assert od["chronology"] == ["CLOSE 0.5 LONG @98", "OPEN 0.5 LONG @95"], od
    assert od["terminal_valuation_orders"], od
    assert len(od["rows"]) == 2, od
    long_row, short_row = od["rows"]
    # Existing keys and the numeric delta are preserved (no silent re-definition).
    assert long_row["leg"] == "LONG" and long_row["existing"] == 1.0
    assert long_row["delta"] == 0.0 and long_row["planned"] == 1.0
    assert short_row["leg"] == "SHORT" and short_row["delta"] == 0.0
    # New keys make the executed rotation visible next to the zero endpoint delta.
    assert long_row["gross_open"] == 0.5 and long_row["gross_close"] == 0.5, long_row
    assert long_row["endpoint"] == 1.0, long_row
    assert short_row["gross_open"] == 0.0 and short_row["gross_close"] == 0.0, short_row
    assert "GROSS executed flows over path" in od["source"], od
    print("test_presentation_c1_chronology: order_deltas exposes gross 0.5/0.5 beside endpoint delta 0")


def test_c1_mirrored_short_core_is_also_not_hold(kernel):
    cfg = c1_short_cfg()
    env = run_module(kernel, cfg)
    assert env["ok"] is True, env.get("error")
    assert env["raw"]["feasible"] is True, ("mirrored SHORT C1 fixture not feasible; "
                                            "report UNVERIFIED, do not relax", env["raw"].get("status"))
    ov = env["raw"]["orderVector"]
    assert ov["adjustmentSemantics"] == GROSS_PATH_SEMANTICS
    assert ov["quantizedAdjustments"] == (0.0, 0.0, 0.5, 0.5), ov
    cls = classify(cfg, env)
    assert cls["action"] != "HOLD", cls
    assert cls["basis"] == "MIXED_CHRONOLOGICAL_FLOWS", cls
    assert "CLOSE 0.5 SHORT @98" in cls["reason"], cls
    assert "OPEN 0.5 SHORT @102" in cls["reason"], cls
    assert cls["reason"].index("CLOSE 0.5 SHORT @98") < cls["reason"].index("OPEN 0.5 SHORT @102")
    print("test_presentation_c1_chronology: mirrored SHORT core also reports chronology")


def test_c1_scope_flags_and_safety_text_preserved(kernel):
    cfg = c1_long_cfg()
    env = run_module(kernel, cfg)
    codes = {f["code"] for f in scope_flags(cfg, env)}
    for need in MANDATORY_CODES:
        assert need in codes, need
    reason = classify(cfg, env)["reason"].lower()
    assert "not a forecast" in reason, reason
    assert "guarantee" not in reason, reason
    assert "recommend" not in reason, reason
    assert "not an instruction to place any order" in reason, reason
    print("test_presentation_c1_chronology: mandatory scope flags and no-forecast text preserved")


# ---------------------------------------------------------------------------
# SYNTHETIC branch coverage. These are NOT real solver paths.
# ---------------------------------------------------------------------------
def test_no_execution_control_is_hold_synthetic():
    """SYNTHETIC control: genuinely zero executed orders must still be HOLD."""
    cfg = _cfg_for(existing_L=1.0)
    env = gross_env(end_L=1.0, end_S=0.0, events=[], terminal_price=100.0)
    cls = classify(cfg, env)
    assert cls["action"] == "HOLD", cls
    assert cls["basis"] == "NO_EXECUTED_ORDERS", cls
    assert "no orders execute on this path" in cls["reason"], cls
    print("test_presentation_c1_chronology: SYNTHETIC empty path -> HOLD (NO_EXECUTED_ORDERS)")


def test_opens_only_path_keeps_add_synthetic():
    """SYNTHETIC: opens-only (feasible C2-style scale-in) keeps an endpoint action."""
    cfg = _cfg_for(existing_L=1.0, module="C2")
    env = gross_env(open_L=0.4, end_L=1.4, end_S=0.0,
                    events=[{"kind": "OPEN", "leg": "L", "qty": 0.4, "price": 90.0}],
                    terminal_price=110.0)
    cls = classify(cfg, env)
    assert cls["action"] == "ADD", cls
    assert cls["basis"] == "NET_POSITIVE", cls
    assert "MIXED_CHRONOLOGICAL_FLOWS" not in cls["reason"], cls
    print("test_presentation_c1_chronology: SYNTHETIC opens-only -> ADD, abstain is scoped to opposing flows")


def test_closes_only_flat_path_is_close_synthetic():
    """SYNTHETIC: closes-only to flat endpoint keeps CLOSE."""
    cfg = _cfg_for(existing_L=1.0)
    env = gross_env(close_L=1.0, end_L=0.0, end_S=0.0)
    cls = classify(cfg, env)
    assert cls["action"] == "CLOSE", cls
    assert cls["basis"] == "ALL_LEGS_FLAT", cls
    print("test_presentation_c1_chronology: SYNTHETIC closes-only flat -> CLOSE")


def test_closes_only_partial_path_is_reduce_synthetic():
    """SYNTHETIC: closes-only partial endpoint keeps REDUCE."""
    cfg = _cfg_for(existing_L=1.0)
    env = gross_env(close_L=0.4, end_L=0.6, end_S=0.0)
    cls = classify(cfg, env)
    assert cls["action"] == "REDUCE", cls
    assert cls["basis"] == "NET_NEGATIVE", cls
    print("test_presentation_c1_chronology: SYNTHETIC closes-only partial -> REDUCE")


def test_c1_infeasible_abstains_before_chronology_synthetic():
    """SYNTHETIC precedence: feasible=False ABSTAINs with no chronology claim."""
    cfg = _cfg_for(existing_L=1.0)
    env = gross_env(open_L=0.5, close_L=0.5, end_L=1.0, feasible=False,
                    status="INFEASIBLE_OR_DILUTIVE_CASCADE")
    cls = classify(cfg, env)
    assert cls["action"] == "ABSTAIN" and cls["basis"] == "FEASIBLE_FALSE", cls
    assert "feasible=False" in cls["reason"], cls
    assert GROSS_PATH_SEMANTICS not in cls["reason"], cls
    print("test_presentation_c1_chronology: SYNTHETIC feasible=False precedence preserved")


def test_c1_missing_feasible_abstains_synthetic():
    """SYNTHETIC precedence: missing feasible is NOT false and still ABSTAINs."""
    cfg = _cfg_for(existing_L=1.0)
    env = gross_env(open_L=0.5, close_L=0.5, end_L=1.0, feasible=None)
    assert "feasible" not in env["raw"]
    cls = classify(cfg, env)
    assert cls["action"] == "ABSTAIN" and cls["basis"] == "FEASIBLE_MISSING", cls
    assert "missing is NOT false" in cls["reason"], cls
    print("test_presentation_c1_chronology: SYNTHETIC missing-feasible precedence preserved")


def test_c1_isolated_feasible_true_abstains_with_isolated_reason_synthetic():
    """SYNTHETIC precedence: ISOLATED override still wins over flow reasoning."""
    cfg = _cfg_for(existing_L=1.0)
    cfg.exchange.margin_mode = "ISOLATED"
    env = gross_env(open_L=0.5, close_L=0.5, end_L=1.0, feasible=True)
    cls = classify(cfg, env)
    assert cls["action"] == "ABSTAIN", cls
    assert cls["basis"] == "ISOLATED_PATH_NOT_CERTIFIED", cls
    assert "ISOLATED_PATH_NOT_CERTIFIED" in cls["reason"], cls
    assert "feasible=True" in cls["reason"], cls
    print("test_presentation_c1_chronology: SYNTHETIC ISOLATED override precedence preserved")


# ---------------------------------------------------------------------------
# Scope isolation: prove Cycle 2A cannot touch the M2 / four-block path (R-02).
# ---------------------------------------------------------------------------
def test_m2_has_no_gross_path_semantics_so_2a_branch_is_unreachable(kernel):
    cfg = ScenarioConfig(
        module='M2',
        account=AccountConfig(P0=100.0, E_base=30.0, R_hist=-50.0, C_ext=40.0,
                              L_max=500.0, q_L=1.0, Pbar_L=100.0, ell_L=20.0, ell_S=20.0),
        exchange=ExchangeConfig(phi_taker=.0005, mu_L=.05, mu_S=.05),
        dD0=40.0, P1=90.0, P2=100.0, T_k=50.0, s_dir=1)
    env = run_module(kernel, cfg)
    assert env["ok"] and env["raw"]["feasible"] is True
    ov = env["raw"]["orderVector"]
    assert "adjustmentSemantics" not in ov, ("M2 must NOT carry the gross-path flag; "
                                             "Cycle 2A would then be out of scope", ov)
    od = order_deltas(cfg, env["raw"])
    assert "semantics" not in od, od
    assert od["source"] == "q_hedge_quantized / dq_core_quantized", od
    assert len(od["rows"]) == 2, od
    cls = classify(cfg, env)
    assert GROSS_PATH_SEMANTICS not in cls["reason"], cls
    assert cls["basis"] != "MIXED_CHRONOLOGICAL_FLOWS", cls
    print("test_presentation_c1_chronology: M2 untouched by 2A; R-02 remains for Cycle 2B")


def test_legacy_four_block_netting_unchanged_for_forward():
    """Four-block envelope WITHOUT the gross flag keeps legacy netting semantics."""
    cfg = _cfg_for(existing_L=1.0, module="FORWARD")
    env = {"ok": True, "module": "FORWARD", "method": "solve_forward", "error": None,
           "kernel_digest": "0" * 64,
           "raw": {"feasible": True, "status": "EXECUTABLE_AND_PATH_SAFE",
                   "orderVector": {"quantizedAdjustments": (0.5, 0.0, 0.0, 0.0),
                                   "quantizedLots": (1.5, 0.0)}}}
    od = order_deltas(cfg, env["raw"])
    assert "semantics" not in od, od
    assert od["source"] == "orderVector.quantizedAdjustments", od
    assert od["rows"][0]["field"] == "orderVector.quantizedAdjustments[L+,L-]", od
    assert "gross_open" not in od["rows"][0], od
    cls = classify(cfg, env)
    assert cls["action"] == "ADD" and cls["basis"] == "NET_POSITIVE", cls
    assert GROSS_PATH_SEMANTICS not in cls["reason"], cls
    print("test_presentation_c1_chronology: legacy four-block netting byte-identical in behaviour")


_TESTS = (
    (test_c1_real_engine_executes_close_then_open, True),
    (test_c1_classification_reports_chronology_not_noop, True),
    (test_c1_abstain_is_label_scope_not_engine_rejection, True),
    (test_c1_order_deltas_expose_gross_flows, True),
    (test_c1_mirrored_short_core_is_also_not_hold, True),
    (test_c1_scope_flags_and_safety_text_preserved, True),
    (test_no_execution_control_is_hold_synthetic, False),
    (test_opens_only_path_keeps_add_synthetic, False),
    (test_closes_only_flat_path_is_close_synthetic, False),
    (test_closes_only_partial_path_is_reduce_synthetic, False),
    (test_c1_infeasible_abstains_before_chronology_synthetic, False),
    (test_c1_missing_feasible_abstains_synthetic, False),
    (test_c1_isolated_feasible_true_abstains_with_isolated_reason_synthetic, False),
    (test_m2_has_no_gross_path_semantics_so_2a_branch_is_unreachable, True),
    (test_legacy_four_block_netting_unchanged_for_forward, False),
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
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(_standalone())
