"""CYCLE-2B (R-02) targeted regression: M2 gross planned additions vs signed exposure.

Scope: presentation.py only. The sealed CP20 engine is read-only; no economics are
re-derived here. Every real-engine assertion reads literal engine fields or the
sum/difference of two literal fields plus a user holding. Synthetic envelopes are
labelled SYNTHETIC and certify nothing about venue margin, liquidation or market
outcomes.

Collection-safe by construction: no import-time engine work, no sys.exit at
import, no mutation of sys.modules. Uses the gate-verified session `kernel`
fixture from tests/conftest.py.

Key semantics under test (sealed-source evidence, solve_m2_oscillatory):
  q_hedge_quantized  = NEWLY ADDED lots on the OPPOSITE leg, stage 1, at P0
  dq_core_quantized  = NEWLY ADDED lots on the CORE leg, stage 2 (conditional), at P1
  q_opp_st1 = q_opp0 + q_h_sel  -> stage-1 opposite target includes existing holdings
  q_L_st2/q_S_st2 are CORE ONLY -> the hedge is not carried into stage 2
  orderVector.quantizedLots / netExposure / grossExposure are STAGE 1 ONLY
  signed exposure change = delta LONG - delta SHORT = s_dir * (dq_core - q_hedge)

C1's GROSS_EXECUTED_FLOWS_OVER_PATH / MIXED_CHRONOLOGICAL_FLOWS behaviour must be
unchanged; test_c1_chronology_branch_untouched_by_2b guards it here, and the
accepted tests/test_presentation_c1_chronology.py guards it independently.

Standalone: python tests/test_presentation_m2_exposure.py -> exit 0 iff all pass.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from input_models import ScenarioConfig, AccountConfig, ExchangeConfig
from adapter import Kernel, run_module
from presentation import (CLASSIFICATIONS, CLASSIFICATION_BASES, GROSS_PATH_SEMANTICS,
                          M2_DELTA_SOURCE, M2_STAGE_SEMANTICS, M2_DELTA_SEMANTICS,
                          classify, headline_metrics, order_deltas, scope_flags, stage_table)

TOL = 1e-9
MANDATORY_CODES = (
    "THEORETICAL_SIMULATION",
    "NO_PRICE_FORECAST",
    "PARTIAL_SCOPE_SINGLE_SYMBOL",
    "FULL_PATH_CAPITAL_NOT_CERTIFIED",
    "DEPOSIT_IS_NOT_PROFIT",
    "STAGE1_SCOPED_DEPOSIT",
)
BAD_M2_TEXT = "net planned quantity change"


def m2_cfg(side: int, P1: float, *, q_L=None, q_S=None, E_base=30.0, R_hist=-50.0,
           C_ext=40.0, dD0=40.0, T_k=50.0):
    """Canonical M2 anchor account (matches tests/test_anchors.py exactly by default)."""
    if q_L is None:
        q_L = 1.0 if side == 1 else 0.0
    if q_S is None:
        q_S = 1.0 if side == -1 else 0.0
    return ScenarioConfig(
        module="M2", dD0=dD0, P1=P1, P2=100.0, T_k=T_k, s_dir=side,
        account=AccountConfig(P0=100.0, E_base=E_base, R_hist=R_hist, C_ext=C_ext,
                              L_max=500.0, q_L=q_L, q_S=q_S,
                              Pbar_L=100.0, Pbar_S=100.0, ell_L=20.0, ell_S=20.0),
        exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05,
                                q_min=0.001, delta_q=0.001, margin_mode="CROSS"))


def m2_env(*, qh=0.0, dc=0.0, existing_L=0.0, existing_S=0.0, side=1,
           feasible=True, status="EXECUTABLE_AND_PATH_SAFE", with_ov=True,
           emit_fields=True):
    """SYNTHETIC M2 envelope. NOT a real solver run.

    Used only for presentation branch coverage (zero-signed control, zero-order
    control, non-zero existing opposite holdings, feasibility precedence).
    Certifies no real M2 economics.
    """
    core_L = 1.0 if side == 1 else 0.0
    raw = {"status": status}
    if feasible is not None:
        raw["feasible"] = feasible
    if emit_fields:
        raw["q_hedge_quantized"] = qh
        raw["dq_core_quantized"] = dc
    if with_ov:
        st1_L = existing_L + (0.0 if side == 1 else qh)
        st1_S = existing_S + (qh if side == 1 else 0.0)
        raw["orderVector"] = {
            "quantizedAdjustments": (0.0 if side == 1 else qh, 0.0,
                                     qh if side == 1 else 0.0, 0.0),
            "quantizedLots": (st1_L, st1_S),
            "netExposure": st1_L - st1_S,
            "grossExposure": st1_L + st1_S,
            "postQuantizationMarginFeasible": bool(feasible),
        }
    cfg = ScenarioConfig(
        module="M2", s_dir=side,
        account=AccountConfig(P0=100.0, E_base=1000.0, L_max=500.0,
                              q_L=existing_L if existing_L else core_L,
                              q_S=existing_S if existing_S else (1.0 if side == -1 else 0.0),
                              Pbar_L=100.0, Pbar_S=100.0, ell_L=20.0, ell_S=20.0),
        P1=90.0 if side == 1 else 110.0, P2=100.0, T_k=50.0)
    return cfg, {"ok": True, "module": "M2", "method": "solve_m2_oscillatory",
                 "error": None, "kernel_digest": "0" * 64, "raw": raw}


def _anchor_pair(kernel):
    """Return (long_cfg, long_env, short_cfg, short_env) from the REAL engine."""
    lc = m2_cfg(1, 90.0)
    sc = m2_cfg(-1, 110.0)
    le = run_module(kernel, lc)
    se = run_module(kernel, sc)
    assert le["ok"] and le["raw"]["feasible"] is True, le.get("error")
    assert se["ok"] and se["raw"]["feasible"] is True, se.get("error")
    return lc, le, sc, se


# ---------------------------------------------------------------------------
# 1-2. REAL ENGINE: gross vs signed, both mirrored branches.
# ---------------------------------------------------------------------------
def test_m2_long_core_real_engine_gross_and_signed(kernel):
    cfg = m2_cfg(1, 90.0)
    env = run_module(kernel, cfg)
    assert env["ok"] and env["raw"]["feasible"] is True, env.get("error")
    raw = env["raw"]
    qh = float(raw["q_hedge_quantized"])
    dc = float(raw["dq_core_quantized"])
    assert abs(qh - 2.341) < TOL, qh
    assert abs(dc - 2.713) < TOL, dc
    od = order_deltas(cfg, raw)
    assert abs(od["gross_planned_additions"] - 5.054) < TOL, od["gross_planned_additions"]
    assert abs(od["signed_delta_exposure"] - 0.372) < TOL, od["signed_delta_exposure"]
    assert abs(od["delta_long"] - 2.713) < TOL, od["delta_long"]
    assert abs(od["delta_short"] - 2.341) < TOL, od["delta_short"]
    # gross != signed: the whole point of R-02.
    assert abs(od["gross_planned_additions"] - od["signed_delta_exposure"]) > 1.0
    print("test_presentation_m2_exposure: LONG core gross=5.054 signed=+0.372 (real engine)")


def test_m2_short_core_real_engine_gross_and_signed(kernel):
    cfg = m2_cfg(-1, 110.0)
    env = run_module(kernel, cfg)
    assert env["ok"] and env["raw"]["feasible"] is True, env.get("error")
    raw = env["raw"]
    qh = float(raw["q_hedge_quantized"])
    dc = float(raw["dq_core_quantized"])
    assert abs(qh - 2.698) < TOL, qh
    assert abs(dc - 2.362) < TOL, dc
    od = order_deltas(cfg, raw)
    assert abs(od["gross_planned_additions"] - 5.060) < TOL, od["gross_planned_additions"]
    # Mirrored branch: delta LONG is the HEDGE, delta SHORT is the CORE.
    assert abs(od["delta_long"] - 2.698) < TOL, od["delta_long"]
    assert abs(od["delta_short"] - 2.362) < TOL, od["delta_short"]
    assert abs(od["signed_delta_exposure"] - 0.336) < TOL, od["signed_delta_exposure"]
    assert od["signed_delta_exposure"] > 0.0, "mirrored signed delta is +0.336, not -0.336"
    print("test_presentation_m2_exposure: SHORT core gross=5.06 signed=+0.336 (real engine)")


# ---------------------------------------------------------------------------
# 3-4. Reason content: gross, signed, stages, no gross-as-net language.
# ---------------------------------------------------------------------------
def _check_m2_reason(cfg, env, *, gross_txt, signed_txt, hedge_side, core_side,
                     hedge_qty, core_qty):
    cls = classify(cfg, env)
    assert cls["action"] in CLASSIFICATIONS
    assert cls["basis"] in CLASSIFICATION_BASES
    assert cls["basis"] == "M2_STAGED_GROSS_ADDITIONS", cls
    assert cls["action"] == "ADD", cls
    reason = cls["reason"]
    assert BAD_M2_TEXT not in reason, ("R-02 regression: gross labelled net", reason)
    assert GROSS_PATH_SEMANTICS not in reason, ("C1 literal leaked into M2", reason)
    assert "feasible=True" in reason, reason
    assert "gross planned additions " + gross_txt in reason, reason
    assert "UNSIGNED sum" in reason, reason
    assert "signed exposure change" in reason, reason
    assert "delta LONG - delta SHORT = " + signed_txt in reason, reason
    assert "stage 1 at P0=100" in reason, reason
    assert "stage 2 at P1=" in reason, reason
    assert "adds %s hedge %s" % (hedge_side, hedge_qty) in reason, reason
    assert "conditionally adds %s core %s" % (core_side, core_qty) in reason, reason
    assert "CONDITIONAL" in reason and "DIFFERENT stages" in reason, reason
    assert "not simultaneous" in reason and "have not been executed" in reason, reason
    assert "STAGE 1 ONLY" in reason, reason
    assert "not the terminal two-stage position" in reason, reason
    return cls


def test_m2_long_core_reason_separates_gross_signed_and_stages(kernel):
    cfg = m2_cfg(1, 90.0)
    env = run_module(kernel, cfg)
    assert env["ok"] and env["raw"]["feasible"] is True
    cls = _check_m2_reason(cfg, env, gross_txt="5.054", signed_txt="+0.372",
                           hedge_side="SHORT", core_side="LONG",
                           hedge_qty="2.341", core_qty="2.713")
    assert "stage-1 SHORT lots 2.341" in cls["reason"], cls
    assert "stage-2 LONG lots 3.713" in cls["reason"], cls
    print("test_presentation_m2_exposure: LONG core reason separates gross/signed/stages")


def test_m2_short_core_reason_separates_gross_signed_and_stages(kernel):
    cfg = m2_cfg(-1, 110.0)
    env = run_module(kernel, cfg)
    assert env["ok"] and env["raw"]["feasible"] is True
    cls = _check_m2_reason(cfg, env, gross_txt="5.06", signed_txt="+0.336",
                           hedge_side="LONG", core_side="SHORT",
                           hedge_qty="2.698", core_qty="2.362")
    assert "stage-1 LONG lots 2.698" in cls["reason"], cls
    assert "stage-2 SHORT lots 3.362" in cls["reason"], cls
    print("test_presentation_m2_exposure: SHORT core reason separates gross/signed/stages")


# ---------------------------------------------------------------------------
# 5. Row structure and API compatibility with the accepted C1 scope test.
# ---------------------------------------------------------------------------
def test_m2_order_deltas_rows_are_stage_labelled_and_keep_source(kernel):
    lc, le, sc, se = _anchor_pair(kernel)
    for cfg, env, hedge_leg, core_leg, stage1_px in (
            (lc, le, "SHORT hedge", "LONG core", 100.0),
            (sc, se, "LONG hedge", "SHORT core", 100.0)):
        od = order_deltas(cfg, env["raw"])
        # ACCEPTED C1 test asserts these three; they must not change.
        assert od["source"] == M2_DELTA_SOURCE, od
        assert "semantics" not in od, od
        assert len(od["rows"]) == 2, od
        assert od["m2_stage_semantics"] == M2_STAGE_SEMANTICS, od
        assert od["delta_semantics"] == M2_DELTA_SEMANTICS, od
        hedge, core = od["rows"]
        assert hedge["leg"] == hedge_leg and hedge["field"] == "q_hedge_quantized", hedge
        assert core["leg"] == core_leg and core["field"] == "dq_core_quantized", core
        assert hedge["stage"] == 1 and core["stage"] == 2, (hedge, core)
        assert abs(hedge["stage_price"] - stage1_px) < TOL, hedge
        assert abs(core["stage_price"] - cfg.P1) < TOL, core
        assert hedge["quantity_semantics"] == M2_DELTA_SEMANTICS, hedge
        assert core["quantity_semantics"] == M2_DELTA_SEMANTICS, core
        # Additions, not target totals: delta stays the raw engine value.
        assert abs(hedge["delta"] - float(env["raw"]["q_hedge_quantized"])) < TOL, hedge
        assert abs(core["delta"] - float(env["raw"]["dq_core_quantized"])) < TOL, core
        # Rows remain SEPARATE legs; no merged/net row is introduced.
        assert hedge["leg"] != core["leg"], (hedge, core)
    print("test_presentation_m2_exposure: rows stage-labelled, source/keys API-compatible")


# ---------------------------------------------------------------------------
# 6. orderVector is STAGE 1 ONLY, never terminal.
# ---------------------------------------------------------------------------
def test_m2_order_vector_is_stage1_only_not_terminal(kernel):
    lc, le, sc, se = _anchor_pair(kernel)
    cases = ((lc, le, (1.0, 2.341), -1.341, 3.341, 3.713),
             (sc, se, (2.698, 1.0), 1.698, 3.698, 3.362))
    for cfg, env, lots, net, gross, stage2_core in cases:
        ov = env["raw"]["orderVector"]
        assert "adjustmentSemantics" not in ov, ov
        assert abs(float(ov["quantizedLots"][0]) - lots[0]) < TOL, ov
        assert abs(float(ov["quantizedLots"][1]) - lots[1]) < TOL, ov
        assert abs(float(ov["netExposure"]) - net) < TOL, ov
        assert abs(float(ov["grossExposure"]) - gross) < TOL, ov
        od = order_deltas(cfg, env["raw"])
        assert abs(od["stage1_net_exposure"] - net) < TOL, od
        assert abs(od["stage1_gross_exposure"] - gross) < TOL, od
        assert abs(od["stage2_core_lots"] - stage2_core) < TOL, od
        # Stage-1 net must NOT equal the stage-2 core-only exposure.
        assert abs(od["stage1_net_exposure"] - od["stage2_core_lots"]) > 1.0, od
        assert "STAGE 1 ONLY" in classify(cfg, env)["reason"]
    print("test_presentation_m2_exposure: orderVector confirmed stage-1 only, not terminal")


# ---------------------------------------------------------------------------
# 7. Independent proof of the stage-1 / stage-2 books via exposed IM fields.
# ---------------------------------------------------------------------------
def test_m2_stage_books_proven_by_exposed_im_fields(kernel):
    lc, le, sc, se = _anchor_pair(kernel)
    for cfg, env in ((lc, le), (sc, se)):
        raw = env["raw"]
        a = cfg.account
        qh = float(raw["q_hedge_quantized"])
        dc = float(raw["dq_core_quantized"])
        existing_core = a.q_L if cfg.s_dir == 1 else a.q_S
        existing_opp = a.q_S if cfg.s_dir == 1 else a.q_L
        ell_core = a.ell_L if cfg.s_dir == 1 else a.ell_S
        ell_opp = a.ell_S if cfg.s_dir == 1 else a.ell_L
        assert cfg.exchange.im_model == "GROSS", cfg.exchange.im_model
        # Stage 1: core unchanged + (existing opposite + added hedge), marked at P0.
        expect_im1 = (existing_core * a.P0) / ell_core + ((existing_opp + qh) * a.P0) / ell_opp
        assert abs(float(raw["im_stage1_quantized"]) - expect_im1) < 1e-7, (
            raw["im_stage1_quantized"], expect_im1)
        # Stage 2: CORE ONLY at P1. If the hedge survived, this would be larger.
        expect_im2 = ((existing_core + dc) * cfg.P1) / ell_core
        assert abs(float(raw["im_stage2_quantized"]) - expect_im2) < 1e-7, (
            raw["im_stage2_quantized"], expect_im2)
        od = order_deltas(cfg, raw)
        assert abs(od["stage1_hedge_lots"] - (existing_opp + qh)) < TOL, od
        assert abs(od["stage2_core_lots"] - (existing_core + dc)) < TOL, od
    print("test_presentation_m2_exposure: stage-1/stage-2 books proven by im_stage1/2_quantized")


# ---------------------------------------------------------------------------
# 8-9. Non-zero existing opposite-leg holdings (REAL engine + SYNTHETIC).
# ---------------------------------------------------------------------------
def test_m2_existing_opposite_holdings_are_not_hardcoded_zero(kernel):
    """REAL engine with an inherited SHORT leg while the core is LONG.

    The hedge is ADDED to that leg (q_opp_st1 = q_opp0 + q_h_sel), so the row's
    existing/planned must reflect it. Verified against exposed stage-1 IM.
    """
    cfg = m2_cfg(1, 90.0, q_L=1.0, q_S=0.5, E_base=2000.0, R_hist=0.0)
    env = run_module(kernel, cfg)
    assert env["ok"] is True, env.get("error")
    raw = env["raw"]
    assert "q_hedge_quantized" in raw and "dq_core_quantized" in raw, sorted(raw)
    qh = float(raw["q_hedge_quantized"])
    assert qh > 0.0, qh
    od = order_deltas(cfg, raw)
    hedge, core = od["rows"]
    assert hedge["leg"] == "SHORT hedge", hedge
    assert abs(hedge["existing"] - 0.5) < TOL, ("existing opposite must NOT be 0.0", hedge)
    assert abs(hedge["planned"] - (0.5 + qh)) < TOL, hedge
    assert abs(hedge["delta"] - qh) < TOL, hedge
    assert abs(core["existing"] - 1.0) < TOL, core
    lots = raw["orderVector"]["quantizedLots"]
    assert abs(float(lots[0]) - 1.0) < TOL, lots
    assert abs(float(lots[1]) - (0.5 + qh)) < TOL, ("stage-1 lots include inherited SHORT", lots)
    expect_im1 = (1.0 * 100.0) / 20.0 + ((0.5 + qh) * 100.0) / 20.0
    assert abs(float(raw["im_stage1_quantized"]) - expect_im1) < 1e-7, (
        raw["im_stage1_quantized"], expect_im1)
    assert abs(od["stage1_hedge_lots"] - (0.5 + qh)) < TOL, od
    print("test_presentation_m2_exposure: REAL inherited SHORT 0.5 handled, hedge added on top")


def test_m2_existing_opposite_holdings_synthetic():
    """SYNTHETIC row arithmetic with a larger inherited opposite leg."""
    cfg, env = m2_env(qh=2.0, dc=3.0, existing_L=1.0, existing_S=0.5, side=1)
    od = order_deltas(cfg, env["raw"])
    hedge, core = od["rows"]
    assert abs(hedge["existing"] - 0.5) < TOL, hedge
    assert abs(hedge["planned"] - 2.5) < TOL, hedge
    assert abs(hedge["delta"] - 2.0) < TOL, hedge
    assert abs(core["existing"] - 1.0) < TOL, core
    assert abs(core["planned"] - 4.0) < TOL, core
    assert abs(od["gross_planned_additions"] - 5.0) < TOL, od
    assert abs(od["signed_delta_exposure"] - 1.0) < TOL, od
    cls = classify(cfg, env)
    assert cls["basis"] == "M2_STAGED_GROSS_ADDITIONS", cls
    assert "existing SHORT 0.5" in cls["reason"], cls
    assert "stage-1 SHORT lots 2.5" in cls["reason"], cls
    print("test_presentation_m2_exposure: SYNTHETIC inherited-opposite row arithmetic correct")


# ---------------------------------------------------------------------------
# 10-11. Zero-signed and zero-order controls.
# ---------------------------------------------------------------------------
def test_m2_zero_signed_but_positive_gross_is_not_hold_synthetic():
    """SYNTHETIC: equal additions on both legs -> signed 0, gross 4. NOT a HOLD."""
    cfg, env = m2_env(qh=2.0, dc=2.0, existing_L=1.0, side=1)
    od = order_deltas(cfg, env["raw"])
    assert abs(od["signed_delta_exposure"]) < TOL, od
    assert abs(od["gross_planned_additions"] - 4.0) < TOL, od
    cls = classify(cfg, env)
    assert cls["action"] != "HOLD", ("two positive planned orders are not a no-op", cls)
    assert cls["action"] == "ADD", cls
    assert cls["basis"] == "M2_STAGED_GROSS_ADDITIONS", cls
    assert "gross planned additions 4" in cls["reason"], cls
    assert "delta LONG - delta SHORT = 0" in cls["reason"], cls
    assert BAD_M2_TEXT not in cls["reason"], cls
    print("test_presentation_m2_exposure: SYNTHETIC signed=0 gross=4 -> ADD, never empty HOLD")


def test_m2_zero_additions_is_not_add_synthetic():
    """SYNTHETIC: genuinely zero added lots -> no ADD, legacy HOLD preserved."""
    cfg, env = m2_env(qh=0.0, dc=0.0, existing_L=1.0, side=1)
    od = order_deltas(cfg, env["raw"])
    assert abs(od["gross_planned_additions"]) < TOL, od
    cls = classify(cfg, env)
    assert cls["action"] == "HOLD", cls
    assert cls["basis"] == "NET_ZERO_ENDPOINT", cls
    assert "gross planned additions" not in cls["reason"], cls
    print("test_presentation_m2_exposure: SYNTHETIC zero additions -> HOLD (no fabricated ADD)")


# ---------------------------------------------------------------------------
# 12-15. Feasibility / certification precedence over the staged reason.
# ---------------------------------------------------------------------------
def test_m2_missing_feasible_abstains_before_staged_reason_synthetic():
    cfg, env = m2_env(qh=2.341, dc=2.713, existing_L=1.0, feasible=None)
    assert "feasible" not in env["raw"]
    cls = classify(cfg, env)
    assert cls["action"] == "ABSTAIN" and cls["basis"] == "FEASIBLE_MISSING", cls
    assert "missing is NOT false" in cls["reason"], cls
    assert "gross planned additions" not in cls["reason"], cls
    print("test_presentation_m2_exposure: SYNTHETIC missing-feasible precedence preserved")


def test_m2_feasible_false_abstains_before_staged_reason_synthetic():
    cfg, env = m2_env(qh=2.341, dc=2.713, existing_L=1.0, feasible=False,
                      status="LEVERAGE_OR_CAPITAL_LIMITED")
    cls = classify(cfg, env)
    assert cls["action"] == "ABSTAIN" and cls["basis"] == "FEASIBLE_FALSE", cls
    assert "feasible=False" in cls["reason"], cls
    assert "gross planned additions" not in cls["reason"], cls
    print("test_presentation_m2_exposure: SYNTHETIC feasible=False precedence preserved")


def test_m2_isolated_feasible_true_abstains_with_isolated_reason_synthetic():
    cfg, env = m2_env(qh=2.341, dc=2.713, existing_L=1.0, feasible=True)
    cfg.exchange.margin_mode = "ISOLATED"
    cls = classify(cfg, env)
    assert cls["action"] == "ABSTAIN", cls
    assert cls["basis"] == "ISOLATED_PATH_NOT_CERTIFIED", cls
    assert "ISOLATED_PATH_NOT_CERTIFIED" in cls["reason"], cls
    assert "feasible=True" in cls["reason"], cls
    assert "gross planned additions" not in cls["reason"], cls
    codes = {f["code"] for f in scope_flags(cfg, env)}
    assert "ISOLATED_PATH_NOT_CERTIFIED" in codes, codes
    print("test_presentation_m2_exposure: SYNTHETIC ISOLATED override precedence preserved")


def test_m2_engine_error_abstains_synthetic():
    cfg, _env = m2_env(qh=2.341, dc=2.713, existing_L=1.0)
    err = {"ok": False, "module": "M2", "method": "solve_m2_oscillatory", "raw": None,
           "error": {"kind": "ENGINE_VALIDATION", "field": "engine", "message": "x"},
           "kernel_digest": "0" * 64}
    cls = classify(cfg, err)
    assert cls["action"] == "ABSTAIN" and cls["basis"] == "NO_ENGINE_RESULT", cls
    assert "gross planned additions" not in cls["reason"], cls
    print("test_presentation_m2_exposure: SYNTHETIC engine-error precedence preserved")


# ---------------------------------------------------------------------------
# 16. REAL passive-recovery branch emits neither q_* key: no fabricated ADD.
# ---------------------------------------------------------------------------
def test_m2_passive_recovery_no_delta_fields_stays_hold(kernel):
    """REAL engine ALREADY_RECOVERED_PASSIVELY: opposite-leg profit already meets T_k.

    The sealed branch returns q_hedge_1/dq_core_2 = 0 and does NOT emit
    q_hedge_quantized / dq_core_quantized. Presentation must not invent them.
    """
    cfg = m2_cfg(1, 90.0, q_L=0.0, q_S=1.0, E_base=1000.0, R_hist=0.0,
                 C_ext=0.0, dD0=0.0, T_k=5.0)
    cfg.account.Pbar_L = 0.0
    env = run_module(kernel, cfg)
    assert env["ok"] is True, env.get("error")
    raw = env["raw"]
    assert raw["status"] == "ALREADY_RECOVERED_PASSIVELY", raw.get("status")
    assert raw["feasible"] is True, raw.get("status")
    assert "q_hedge_quantized" not in raw, sorted(raw)
    assert "dq_core_quantized" not in raw, sorted(raw)
    od = order_deltas(cfg, raw)
    assert od["source"] == M2_DELTA_SOURCE, od
    assert od["rows"] == [], od
    assert "gross_planned_additions" not in od, od
    cls = classify(cfg, env)
    assert cls["action"] == "HOLD", cls
    assert cls["basis"] == "NO_EXECUTABLE_DELTA", cls
    assert "gross planned additions" not in cls["reason"], cls
    print("test_presentation_m2_exposure: REAL passive-recovery stays HOLD, no invented additions")


# ---------------------------------------------------------------------------
# 17-18. Scope isolation: C1 and the other five modules untouched.
# ---------------------------------------------------------------------------
def test_c1_chronology_branch_untouched_by_2b(kernel):
    cfg = ScenarioConfig(
        module="C1",
        account=AccountConfig(P0=100.0, E_base=1000.0, L_max=500.0,
                              q_L=1.0, Pbar_L=100.0, ell_L=10.0, ell_S=10.0),
        c1_stages=[{"cutFraction": 0.5, "cutPrice": 98.0, "reEntryPrice": 95.0}])
    env = run_module(kernel, cfg)
    assert env["ok"] and env["raw"]["feasible"] is True, env.get("error")
    ov = env["raw"]["orderVector"]
    assert ov["adjustmentSemantics"] == GROSS_PATH_SEMANTICS, ov
    assert ov["quantizedAdjustments"] == (0.5, 0.5, 0.0, 0.0), ov
    od = order_deltas(cfg, env["raw"])
    assert od["semantics"] == GROSS_PATH_SEMANTICS, od
    assert od["chronology"] == ["CLOSE 0.5 LONG @98", "OPEN 0.5 LONG @95"], od
    assert od["terminal_valuation_orders"], od
    assert "m2_stage_semantics" not in od, od
    cls = classify(cfg, env)
    assert cls["action"] == "ABSTAIN", cls
    assert cls["basis"] == "MIXED_CHRONOLOGICAL_FLOWS", cls
    assert cls["reason"].index("CLOSE 0.5 LONG @98") < cls["reason"].index("OPEN 0.5 LONG @95")
    assert "terminal valuation flatten" in cls["reason"], cls
    assert "not an engine rejection" in cls["reason"], cls
    assert "gross planned additions" not in cls["reason"], cls
    print("test_presentation_m2_exposure: C1 chronology branch byte-identical in behaviour")


def test_other_modules_do_not_use_m2_staged_basis(kernel):
    base = dict(account=AccountConfig(P0=100.0, E_base=30.0, R_hist=-50.0, C_ext=40.0,
                                      L_max=500.0, q_L=1.0, Pbar_L=100.0,
                                      ell_L=20.0, ell_S=20.0),
                exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05),
                dD0=40.0)
    fixtures = {
        "FORWARD": dict(module="FORWARD", P1=110.0, T_k=50.0, mode="NETTED"),
        "INVERSE": dict(module="INVERSE", q_L1=3.0, q_S1=0.0, T_k=50.0),
        "M1": dict(module="M1", N=2, a_list=[0.02, 0.02], m1_mode="M1-C2", s_dir=1),
        "C1": dict(module="C1", c1_stages=[{"cutFraction": 0.5, "cutPrice": 98.0,
                                            "reEntryPrice": 95.0}], s_dir=1),
        "C2": dict(module="C2", P_target=110.0, P_add=90.0, s_dir=1),
        "C3": dict(module="C3", c3={"Q_core": 10.0, "P_avg": 100.0, "R_res": -50.0,
                                    "s_core": 1, "hedge_qty": 5.0, "hedge_side": -1,
                                    "P_in": 100.0, "P_out": 95.0, "P_curr": 100.0,
                                    "P_target": 100.0, "theta": 0.5,
                                    "f_hedge": 0.0005, "f_core_exit": 0.0005}),
    }
    for name, kw in fixtures.items():
        cfg = ScenarioConfig(**base, **kw)
        env = run_module(kernel, cfg)
        assert env["ok"], (name, env["error"])
        cls = classify(cfg, env)
        assert cls["action"] in CLASSIFICATIONS, (name, cls)
        assert cls["basis"] in CLASSIFICATION_BASES, (name, cls)
        assert cls["basis"] != "M2_STAGED_GROSS_ADDITIONS", (name, cls)
        assert "gross planned additions" not in cls["reason"], (name, cls)
        od = order_deltas(cfg, env["raw"])
        assert "m2_stage_semantics" not in od, (name, od)
        assert od["source"] != M2_DELTA_SOURCE, (name, od)
    print("test_presentation_m2_exposure: 6 non-M2 modules unaffected by the 2B branch")


# ---------------------------------------------------------------------------
# 19-20. Safety language and raw-field immutability.
# ---------------------------------------------------------------------------
def test_m2_reason_has_no_forecast_or_permission_language(kernel):
    lc, le, sc, se = _anchor_pair(kernel)
    for cfg, env in ((lc, le), (sc, se)):
        reason = classify(cfg, env)["reason"]
        low = reason.lower()
        assert "not a price forecast" in low, reason
        assert "not approval to execute any order" in low, reason
        assert "not a guaranteed recovery" in low, reason
        for banned in ("recommend", "you should", "will reach", "guaranteed profit",
                       "place an order now", "sure to"):
            assert banned not in low, (banned, reason)
        codes = {f["code"] for f in scope_flags(cfg, env)}
        for need in MANDATORY_CODES:
            assert need in codes, (need, sorted(codes))
    print("test_presentation_m2_exposure: no forecast/permission language; scope flags intact")


def test_m2_raw_engine_fields_are_not_mutated(kernel):
    lc, le, sc, se = _anchor_pair(kernel)
    for cfg, env in ((lc, le), (sc, se)):
        before = repr(env["raw"])
        classify(cfg, env)
        order_deltas(cfg, env["raw"])
        scope_flags(cfg, env)
        headline_metrics(cfg, env["raw"])
        stage_table(env["raw"])
        assert repr(env["raw"]) == before, "presentation mutated a raw CP20 field"
    print("test_presentation_m2_exposure: raw CP20 dict unchanged by all presentation calls")


_TESTS = (
    (test_m2_long_core_real_engine_gross_and_signed, True),
    (test_m2_short_core_real_engine_gross_and_signed, True),
    (test_m2_long_core_reason_separates_gross_signed_and_stages, True),
    (test_m2_short_core_reason_separates_gross_signed_and_stages, True),
    (test_m2_order_deltas_rows_are_stage_labelled_and_keep_source, True),
    (test_m2_order_vector_is_stage1_only_not_terminal, True),
    (test_m2_stage_books_proven_by_exposed_im_fields, True),
    (test_m2_existing_opposite_holdings_are_not_hardcoded_zero, True),
    (test_m2_existing_opposite_holdings_synthetic, False),
    (test_m2_zero_signed_but_positive_gross_is_not_hold_synthetic, False),
    (test_m2_zero_additions_is_not_add_synthetic, False),
    (test_m2_missing_feasible_abstains_before_staged_reason_synthetic, False),
    (test_m2_feasible_false_abstains_before_staged_reason_synthetic, False),
    (test_m2_isolated_feasible_true_abstains_with_isolated_reason_synthetic, False),
    (test_m2_engine_error_abstains_synthetic, False),
    (test_m2_passive_recovery_no_delta_fields_stays_hold, True),
    (test_c1_chronology_branch_untouched_by_2b, True),
    (test_other_modules_do_not_use_m2_staged_basis, True),
    (test_m2_reason_has_no_forecast_or_permission_language, True),
    (test_m2_raw_engine_fields_are_not_mutated, True),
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
