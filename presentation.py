"""Result / scope / status view models. Pure presentation: no economics, no feasibility invention.

The scenario classification is a MECHANICAL function of the engine's own fields.
It is not a forecast, not an optimum, and not investment advice.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from input_models import ScenarioConfig

CLASSIFICATIONS = ("ADD", "REDUCE", "HOLD", "CLOSE", "ABSTAIN")

# CYCLE-2A (R-01): the sealed kernel uses TWO different meanings for
# orderVector.quantizedAdjustments. _attach_four_blocks (FORWARD/INVERSE/M1/M2)
# emits one instant's directional deltas and sets NO semantics flag.
# _finalize_path_ledger_blocks (C1/C2) emits GROSS EXECUTED FLOWS over the whole
# path and marks them with this literal flag. Netting the latter into a single
# endpoint delta destroys the chronology and produced the false HOLD.
GROSS_PATH_SEMANTICS = "GROSS_EXECUTED_FLOWS_OVER_PATH"
_FLOW_EPS = 1e-12

# CYCLE-2B (R-02): M2 exposes two NEWLY ADDED lot quantities on OPPOSITE legs at
# DIFFERENT stages of the typed path:
#   q_hedge_quantized  -> stage 1, entered at P0 on the OPPOSITE leg
#   dq_core_quantized  -> stage 2, entered at P1 on the CORE leg (conditional)
# Sealed-source evidence (read-only, solve_m2_oscillatory):
#   q_opp_st1 = q_opp0 + q_h_sel ; q_L_st1/q_S_st1 use q_opp_st1
#   q_L_st2   = q_core0 + dq_c_sel (core leg) ; opposite leg = 0.0
#   phi_exec_st1 = phi_0 * P0 * q_h_sel        (fee on the ADDED hedge only)
#   fee_add_st2_hat = phi_1 * P1 * dq_c_hat    (core added at P1)
#   _attach_four_blocks(..., q_L_st1, q_S_st1, P1, ...)  -> STAGE-1 snapshot
# Therefore orderVector.quantizedLots / netExposure / grossExposure describe
# STAGE 1 ONLY and must never be relabelled as terminal two-stage holdings.
# These literals are deliberately DIFFERENT from the C1 gross-path literals so
# the two branches can never be confused by a caller or a test.
M2_DELTA_SOURCE = "q_hedge_quantized / dq_core_quantized"
M2_STAGE_SEMANTICS = "STAGED_CONDITIONAL_ADDITIONS"
M2_DELTA_SEMANTICS = "NEWLY_ADDED_LOTS_NOT_TARGET_TOTALS"

# CYCLE-2A: machine-readable secondary reasoning field. Every classify() return
# carries one of these so a caller can audit WHY an action was chosen without
# parsing prose. Additive: "action" and "reason" keep their existing meanings.
# CYCLE-2B appends M2_STAGED_GROSS_ADDITIONS; no existing entry is removed.
CLASSIFICATION_BASES = (
    "NO_ENGINE_RESULT",
    "FEASIBLE_MISSING",
    "FEASIBLE_FALSE",
    "ISOLATED_PATH_NOT_CERTIFIED",
    "MIXED_CHRONOLOGICAL_FLOWS",
    "M2_STAGED_GROSS_ADDITIONS",
    "NO_EXECUTABLE_DELTA",
    "ALL_LEGS_FLAT",
    "NO_EXECUTED_ORDERS",
    "NET_ZERO_ENDPOINT",
    "NET_POSITIVE",
    "NET_NEGATIVE",
)

ALWAYS_ON_SCOPE = [
    ("THEORETICAL_SIMULATION",
     "Manual offline model of ONE linear quote-margined instrument in Hedge Mode. "
     "No venue rules, no live data, no order routing."),
    ("NO_PRICE_FORECAST",
     "Conditional solvency of a user-typed price path does NOT predict that prices will travel it. "
     "No guaranteed recovery or profit."),
    ("PARTIAL_SCOPE_SINGLE_SYMBOL",
     "Liquidation/margin outputs cover only the two legs of this one instrument. "
     "Other CROSS positions, other symbols, spot and other wallets are NOT modeled."),
    ("FULL_PATH_CAPITAL_NOT_CERTIFIED",
     "No general full-path sufficient-capital certificate is asserted. "
     "A fixed-path D_cert=max(D_IM, D_MM+epsilon) is not a general guarantee."),
    ("DEPOSIT_IS_NOT_PROFIT",
     "Injecting dD0 raises Equity but is capital, not trading PnL. "
     "C_ext is not collateral until deliberately injected (0 <= dD0 <= C_ext)."),
]


def scope_flags(cfg: ScenarioConfig, envelope: Dict[str, Any]) -> List[Dict[str, str]]:
    """Literal, always-visible scope/certification flags. Never softened into a green status."""
    out = [{"code": c, "detail": d} for c, d in ALWAYS_ON_SCOPE]
    raw = envelope.get("raw") or {}
    diag = raw.get("feasibilityDiagnostics") or {}
    scopes = raw.get("topLevelMetricScopes") or {}
    has_dep = ("requiredAdditionalDeposit" in diag) or ("requiredAdditionalDeposit" in raw)
    if has_dep or cfg.module.upper() in ("M1", "M2"):
        out.append({
            "code": "STAGE1_SCOPED_DEPOSIT",
            "detail": ("requiredAdditionalDeposit and postQuantizationMarginFeasible are STAGE-1 "
                       "counterfactuals, not certified full-path capital numbers. Shown even when "
                       "the plan reports feasible=True."),
        })
    for literal in ("requiredAdditionalDepositFullPathCertified", "fullPlanDepositCertified"):
        val = diag.get(literal, scopes.get(literal, raw.get(literal)))
        if val is not None:
            out.append({"code": f"{literal}={val}",
                        "detail": "Literal engine scope flag preserved verbatim; not re-labelled."})
    if cfg.exchange.margin_mode.upper() == "ISOLATED":
        out.append({
            "code": "ISOLATED_PATH_NOT_CERTIFIED",
            "detail": ("Per-leg isolated transfer / close-release collateral ledger is not certified. "
                       "Path-capital advice is ABSTAIN. This does not assert the numerical solver is invalid."),
        })
    if abs(cfg.account.ell_L - cfg.account.ell_S) > 1e-12:
        out.append({
            "code": "INDEPENDENT_LEVERAGE_IS_SIMULATION",
            "detail": (f"ell_L={cfg.account.ell_L} != ell_S={cfg.account.ell_S} is a theoretical model. "
                       "No Binance/Bybit execution permission is claimed or denied without dated official rules."),
        })
    if cfg.exchange.tiers:
        out.append({"code": "TIER_TABLE_IS_USER_SUPPLIED",
                    "detail": "Maintenance brackets are user inputs, not a verified venue schedule."})
    if cfg.module.upper() == "C3":
        out.append({"code": "ESTIMATE_ONLY_NOT_EXECUTABLE",
                    "detail": "C3 returns a cycle estimate, not an executable order plan."})
    return out


def _num_or_none(v) -> Optional[float]:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f


# ---------------------------------------------------------------------------
# CYCLE-2A (R-01) helpers. Read-only over literal engine fields. No economics,
# no new quantities, no feasibility invention. If the gross-path contract cannot
# be read reliably, they return None and the legacy behaviour is preserved
# rather than guessed at.
# ---------------------------------------------------------------------------
def _gross_flow_summary(cfg: ScenarioConfig, raw: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Return the GROSS executed-flow decomposition, or None.

    Non-None ONLY when the engine explicitly labels the adjustment tuple as
    GROSS_EXECUTED_FLOWS_OVER_PATH (C1/C2 path ledger). For the four-block
    modules (FORWARD/INVERSE/M1/M2) this returns None, so their single-instant
    netting semantics are untouched.

    Endpoint holdings are read from orderVector.quantizedLots, which the path
    ledger snapshots BEFORE its terminal valuation flatten.
    """
    ov = raw.get("orderVector") or {}
    if ov.get("adjustmentSemantics") != GROSS_PATH_SEMANTICS:
        return None
    adj = ov.get("quantizedAdjustments")
    if not isinstance(adj, (list, tuple)) or len(adj) != 4:
        return None
    vals = [_num_or_none(x) for x in adj]
    if any(v is None for v in vals):
        return None
    open_L, close_L, open_S, close_S = (float(v) for v in vals)
    a = cfg.account
    end_L = end_S = None
    lots = ov.get("quantizedLots")
    if isinstance(lots, (list, tuple)) and len(lots) == 2:
        end_L = _num_or_none(lots[0])
        end_S = _num_or_none(lots[1])
    return {
        "open_L": open_L, "close_L": close_L,
        "open_S": open_S, "close_S": close_S,
        "gross_open": open_L + open_S,
        "gross_close": close_L + close_S,
        "existing_L": a.q_L, "existing_S": a.q_S,
        "endpoint_L": end_L, "endpoint_S": end_S,
        "endpoint_delta_L": (end_L - a.q_L) if end_L is not None else (open_L - close_L),
        "endpoint_delta_S": (end_S - a.q_S) if end_S is not None else (open_S - close_S),
    }


def _execution_event_summary(raw: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Split literal executionEvents into PLAN orders and the TERMINAL flatten.

    _finalize_path_ledger_blocks marks TERMINAL_MARK and then PRE_FLATTEN_MARK
    before flattening for valuation. Those closes are ledger accounting, NOT
    instructions the user typed, so they are reported separately and never
    counted as plan orders.
    """
    events = raw.get("executionEvents")
    if not isinstance(events, (list, tuple)):
        return None
    ledger = raw.get("chronologicalLedger") or {}
    term_price = _num_or_none(ledger.get("terminalEvaluationPrice"))
    plan: List[Dict[str, Any]] = []
    terminal: List[Dict[str, Any]] = []
    in_terminal = False
    for ev in events:
        if not isinstance(ev, dict):
            continue
        kind = str(ev.get("kind", ""))
        if kind in ("TERMINAL_MARK", "PRE_FLATTEN_MARK"):
            in_terminal = True
        if kind not in ("OPEN", "CLOSE"):
            continue
        qty = _num_or_none(ev.get("qty"))
        price = _num_or_none(ev.get("price"))
        if qty is None or price is None:
            continue
        leg = "LONG" if str(ev.get("leg", "")).upper() == "L" else "SHORT"
        rec = {"kind": kind, "leg": leg, "qty": qty, "price": price,
               "seq": ev.get("seq")}
        (terminal if in_terminal else plan).append(rec)
    return {"plan": plan, "terminal": terminal, "terminal_price": term_price}


def _format_events(records: List[Dict[str, Any]]) -> List[str]:
    """Human-readable chronological order strings, e.g. 'CLOSE 0.5 LONG @98'."""
    return ["%s %.10g %s @%.10g" % (r["kind"], r["qty"], r["leg"], r["price"])
            for r in records]


def _chronology_reason(status: Any, flows: Dict[str, Any],
                       events: Optional[Dict[str, Any]]) -> str:
    """Explain opposing chronological orders without inventing an endpoint action."""
    parts = [
        f"feasible=True (status={status})",
        f"orderVector.adjustmentSemantics={GROSS_PATH_SEMANTICS}: the four adjustment "
        "numbers are gross executed flows over the whole path, not one instant's net "
        "adjustment",
        ("gross executed flows: opened LONG %.10g / SHORT %.10g, closed LONG %.10g / "
         "SHORT %.10g (total opened %.10g, total closed %.10g)"
         % (flows["open_L"], flows["open_S"], flows["close_L"], flows["close_S"],
            flows["gross_open"], flows["gross_close"])),
        ("endpoint holdings LONG %.10g / SHORT %.10g versus existing LONG %.10g / "
         "SHORT %.10g, so the endpoint change is LONG %.10g / SHORT %.10g"
         % (flows["endpoint_L"] if flows["endpoint_L"] is not None else float("nan"),
            flows["endpoint_S"] if flows["endpoint_S"] is not None else float("nan"),
            flows["existing_L"], flows["existing_S"],
            flows["endpoint_delta_L"], flows["endpoint_delta_S"])),
    ]
    if events and events["plan"]:
        parts.append("chronological plan orders: " + " -> ".join(_format_events(events["plan"])))
    if events and events["terminal"]:
        tp = events["terminal_price"]
        at = (" at P=%.10g" % tp) if tp is not None else ""
        parts.append("terminal valuation flatten%s (ledger accounting close, not a scenario "
                     "instruction): %s" % (at, " -> ".join(_format_events(events["terminal"]))))
    parts.append(
        "ABSTAIN because opposing chronological orders cannot be reduced to one endpoint "
        "action — a zero endpoint delta is NOT evidence that nothing executed. This is a "
        "label-scope abstain, not an engine rejection, not a forecast, and not an "
        "instruction to place any order")
    return "; ".join(parts) + "."


# ---------------------------------------------------------------------------
# CYCLE-2B (R-02) helpers. Read-only over literal engine fields.
# No economics are re-derived: every quantity below is either a verbatim engine
# field or the sum/difference of two verbatim engine fields and a user holding.
# ---------------------------------------------------------------------------
def _signed_qty_str(v: float) -> str:
    """Explicit sign for a signed quantity change; plain '0' for exactly zero."""
    if abs(v) <= _FLOW_EPS:
        return "0"
    return ("+%.10g" % v) if v > 0 else ("%.10g" % v)


def _px_str(v) -> str:
    p = _num_or_none(v)
    return ("%.10g" % p) if p is not None else "unspecified"


def _m2_staged_summary(cfg: ScenarioConfig, raw: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Decompose the M2 staged plan, or return None.

    Non-None ONLY for module M2 with BOTH q_hedge_quantized and dq_core_quantized
    readable as numbers. The sealed solver emits those two keys together in every
    branch that emits either; the ALREADY_RECOVERED_PASSIVELY branch emits
    NEITHER, so that case returns None and the legacy no-delta path is preserved
    unchanged.

    Signed exposure change is delta LONG - delta SHORT:
        s_dir=+1 -> dq_core - q_hedge
        s_dir=-1 -> q_hedge - dq_core
    i.e. s_dir * (dq_core - q_hedge). A SHORT addition must never be counted as
    positive LONG exposure.

    The engine's q_* fields are NEWLY ADDED lots, not target totals, so the
    stage-1 opposite-leg target is existing_opposite + q_hedge (mirroring
    q_opp_st1 = q_opp0 + q_h_sel). Nothing here is a notional/USD amount.
    """
    if cfg.module.upper() != "M2":
        return None
    qh = _num_or_none(raw.get("q_hedge_quantized"))
    dc = _num_or_none(raw.get("dq_core_quantized"))
    if qh is None or dc is None:
        return None
    a = cfg.account
    s = 1 if cfg.s_dir == 1 else -1
    core_side = "LONG" if s == 1 else "SHORT"
    hedge_side = "SHORT" if s == 1 else "LONG"
    existing_core = a.q_L if s == 1 else a.q_S
    existing_opposite = a.q_S if s == 1 else a.q_L
    delta_long = dc if s == 1 else qh
    delta_short = qh if s == 1 else dc
    ov = raw.get("orderVector") or {}
    stage1_lots = None
    lots = ov.get("quantizedLots")
    if isinstance(lots, (list, tuple)) and len(lots) == 2:
        l0, l1 = _num_or_none(lots[0]), _num_or_none(lots[1])
        if l0 is not None and l1 is not None:
            stage1_lots = (l0, l1)
    return {
        "hedge_added": qh,
        "core_added": dc,
        "gross_planned_additions": qh + dc,
        "signed_delta_exposure": delta_long - delta_short,
        "delta_long": delta_long,
        "delta_short": delta_short,
        "core_side": core_side,
        "hedge_side": hedge_side,
        "existing_core": existing_core,
        "existing_opposite": existing_opposite,
        "stage1_core_lots": existing_core,
        "stage1_hedge_lots": existing_opposite + qh,
        "stage2_core_lots": existing_core + dc,
        "stage1_net_exposure": _num_or_none(ov.get("netExposure")),
        "stage1_gross_exposure": _num_or_none(ov.get("grossExposure")),
        "stage1_quantized_lots": stage1_lots,
        "P0": a.P0,
        "P1": cfg.P1,
        "P2": cfg.P2,
    }


def _m2_staged_reason(status: Any, m2: Dict[str, Any]) -> str:
    """State gross additions, signed exposure and stage chronology separately."""
    parts = [
        f"feasible=True (status={status})",
        ("M2 staged plan: gross planned additions %.10g is the UNSIGNED sum of newly "
         "added lot quantities on both legs, not a net exposure change"
         % m2["gross_planned_additions"]),
        ("stage 1 at P0=%s adds %s hedge %.10g on top of existing %s %.10g -> stage-1 %s lots %.10g"
         % (_px_str(m2["P0"]), m2["hedge_side"], m2["hedge_added"],
            m2["hedge_side"], m2["existing_opposite"],
            m2["hedge_side"], m2["stage1_hedge_lots"])),
        ("stage 2 at P1=%s conditionally adds %s core %.10g on top of existing %s %.10g "
         "-> stage-2 %s lots %.10g"
         % (_px_str(m2["P1"]), m2["core_side"], m2["core_added"],
            m2["core_side"], m2["existing_core"],
            m2["core_side"], m2["stage2_core_lots"])),
        ("signed exposure change from these additions is delta LONG - delta SHORT = %s "
         "(LONG %.10g minus SHORT %.10g)"
         % (_signed_qty_str(m2["signed_delta_exposure"]),
            m2["delta_long"], m2["delta_short"])),
        ("the two additions are CONDITIONAL, occur at DIFFERENT stages of the user-typed "
         "path, are not simultaneous and have not been executed; the stage-1 hedge is not "
         "carried into the engine's stage-2 core-only book"),
    ]
    if m2["stage1_net_exposure"] is not None and m2["stage1_gross_exposure"] is not None:
        lots_txt = ""
        if m2["stage1_quantized_lots"] is not None:
            lots_txt = (" (quantizedLots LONG %.10g / SHORT %.10g)"
                        % m2["stage1_quantized_lots"])
        parts.append(
            "orderVector.netExposure=%.10g and grossExposure=%.10g%s describe STAGE 1 ONLY, "
            "not the terminal two-stage position"
            % (m2["stage1_net_exposure"], m2["stage1_gross_exposure"], lots_txt))
    parts.append(
        "ADD means the typed plan increases lot quantity on both legs; it is not a price "
        "forecast, not approval to execute any order, and not a guaranteed recovery")
    return "; ".join(parts) + "."


def order_deltas(cfg: ScenarioConfig, raw: Dict[str, Any]) -> Dict[str, Any]:
    """Planned DELTA quantities vs existing holdings, read from real engine fields only.

    CYCLE-2A (R-01): when the engine labels the tuple GROSS_EXECUTED_FLOWS_OVER_PATH,
    the rows additionally expose gross_open / gross_close / endpoint, and the output
    carries `semantics`, `chronology` and `terminal_valuation_orders`. The existing
    keys and the numeric value of `delta` are unchanged: for a path ledger,
    endpoint - existing == opens - closes by conservation, so `delta` is identical to
    the previous computation. Only the misleading impression that delta==0 means
    "no orders" is removed.

    CYCLE-2B (R-02): for M2 the two rows are kept SEPARATE and are now stage-labelled.
    `source` is deliberately left byte-identical and no `semantics` key is added, so
    the accepted C1 scope-isolation assertions still hold. The hedge row's `existing`
    is the real existing opposite-leg holding (previously hard-coded 0.0) and its
    `planned` is that holding plus the added hedge, mirroring q_opp_st1. Gross and
    signed aggregates are exposed under distinct, explicitly named keys and are
    never written back into any raw engine field.
    """
    key = cfg.module.upper()
    a = cfg.account
    out: Dict[str, Any] = {"source": None, "rows": []}
    ov = raw.get("orderVector") or {}
    flows = _gross_flow_summary(cfg, raw)
    if flows is not None:
        ev = _execution_event_summary(raw)
        out["semantics"] = GROSS_PATH_SEMANTICS
        out["chronology"] = _format_events(ev["plan"]) if ev else []
        out["terminal_valuation_orders"] = _format_events(ev["terminal"]) if ev else []
    if key == "M2":
        qh = _num_or_none(raw.get("q_hedge_quantized"))
        dc = _num_or_none(raw.get("dq_core_quantized"))
        m2 = _m2_staged_summary(cfg, raw)
        if qh is not None:
            side = "SHORT hedge" if cfg.s_dir == 1 else "LONG hedge"
            existing_opp = a.q_S if cfg.s_dir == 1 else a.q_L
            out["rows"].append({"leg": side, "existing": existing_opp, "delta": qh,
                                "planned": existing_opp + qh, "field": "q_hedge_quantized",
                                "stage": 1, "stage_price": a.P0,
                                "quantity_semantics": M2_DELTA_SEMANTICS})
        if dc is not None:
            side = "LONG core" if cfg.s_dir == 1 else "SHORT core"
            existing = a.q_L if cfg.s_dir == 1 else a.q_S
            out["rows"].append({"leg": side, "existing": existing, "delta": dc,
                                "planned": existing + dc, "field": "dq_core_quantized",
                                "stage": 2, "stage_price": cfg.P1,
                                "quantity_semantics": M2_DELTA_SEMANTICS})
        if m2 is not None:
            out["m2_stage_semantics"] = M2_STAGE_SEMANTICS
            out["delta_semantics"] = M2_DELTA_SEMANTICS
            out["gross_planned_additions"] = m2["gross_planned_additions"]
            out["signed_delta_exposure"] = m2["signed_delta_exposure"]
            out["delta_long"] = m2["delta_long"]
            out["delta_short"] = m2["delta_short"]
            out["stage1_core_lots"] = m2["stage1_core_lots"]
            out["stage1_hedge_lots"] = m2["stage1_hedge_lots"]
            out["stage2_core_lots"] = m2["stage2_core_lots"]
            out["stage1_net_exposure"] = m2["stage1_net_exposure"]
            out["stage1_gross_exposure"] = m2["stage1_gross_exposure"]
            out["stage1_quantized_lots"] = m2["stage1_quantized_lots"]
        out["source"] = M2_DELTA_SOURCE
        return out
    adj = ov.get("quantizedAdjustments")
    if isinstance(adj, (list, tuple)) and len(adj) == 4:
        lp, lm, sp, sm = (float(x) for x in adj)
        out["rows"] = [
            {"leg": "LONG", "existing": a.q_L, "delta": lp - lm, "planned": a.q_L + lp - lm,
             "field": "orderVector.quantizedAdjustments[L+,L-]"},
            {"leg": "SHORT", "existing": a.q_S, "delta": sp - sm, "planned": a.q_S + sp - sm,
             "field": "orderVector.quantizedAdjustments[S+,S-]"},
        ]
        if flows is not None:
            out["rows"][0]["field"] = "orderVector.quantizedAdjustments[L_open,L_close]"
            out["rows"][1]["field"] = "orderVector.quantizedAdjustments[S_open,S_close]"
            out["rows"][0]["gross_open"] = flows["open_L"]
            out["rows"][0]["gross_close"] = flows["close_L"]
            out["rows"][0]["endpoint"] = flows["endpoint_L"]
            out["rows"][1]["gross_open"] = flows["open_S"]
            out["rows"][1]["gross_close"] = flows["close_S"]
            out["rows"][1]["endpoint"] = flows["endpoint_S"]
            out["source"] = ("orderVector.quantizedAdjustments "
                             "(GROSS executed flows over path; delta is the endpoint change)")
        else:
            out["source"] = "orderVector.quantizedAdjustments"
        return out
    if key == "FORWARD" and "q_L1" in raw:
        ql, qs = _num_or_none(raw.get("q_L1")), _num_or_none(raw.get("q_S1"))
        if ql is not None and qs is not None:
            out["rows"] = [
                {"leg": "LONG", "existing": a.q_L, "delta": ql - a.q_L, "planned": ql, "field": "q_L1"},
                {"leg": "SHORT", "existing": a.q_S, "delta": qs - a.q_S, "planned": qs, "field": "q_S1"},
            ]
            out["source"] = "q_L1 / q_S1"
            return out
    if key == "M1" and raw.get("stages"):
        prev = a.q_L if cfg.s_dir == 1 else a.q_S
        for s in raw["stages"]:
            q = _num_or_none(s.get("Q_k"))
            if q is None:
                continue
            out["rows"].append({"leg": f"stage {s.get('stage')}", "existing": prev,
                                "delta": q - prev, "planned": q, "field": "stages[].Q_k"})
            prev = q
        out["source"] = "stages[].Q_k"
        return out
    if key == "C2":
        q = _num_or_none(raw.get("executable_add_qty"))
        if q is not None:
            leg = "LONG" if cfg.s_dir == 1 else "SHORT"
            existing = a.q_L if cfg.s_dir == 1 else a.q_S
            out["rows"].append({"leg": leg, "existing": existing, "delta": q,
                                "planned": existing + q, "field": "executable_add_qty"})
            out["source"] = "executable_add_qty"
            return out
    out["source"] = "no executable delta fields exposed by this engine result"
    return out


def classify(cfg: ScenarioConfig, envelope: Dict[str, Any]) -> Dict[str, str]:
    """MECHANICAL classification. Reads only engine fields; never a UI heuristic.

    Returns {"action", "reason", "basis"}. `basis` is the additive CYCLE-2A
    secondary reasoning field; `action` and `reason` keep their existing roles.

    Precedence is unchanged: engine error, missing feasible, feasible=False and
    ISOLATED all ABSTAIN before any flow reasoning is attempted. The CYCLE-2A
    C1 mixed-chronology branch is evaluated next and is untouched by CYCLE-2B.
    """
    if not envelope.get("ok"):
        err = envelope.get("error") or {}
        return {"action": "ABSTAIN", "basis": "NO_ENGINE_RESULT",
                "reason": f"No engine result: {err.get('kind','UNKNOWN')} — {err.get('message','')}"}
    raw = envelope.get("raw") or {}
    feas = raw.get("feasible")
    status = raw.get("status") or raw.get("branch") or raw.get("contractType") or "UNSPECIFIED"
    if feas is None:
        return {"action": "ABSTAIN", "basis": "FEASIBLE_MISSING",
                "reason": f"Engine exposed no boolean `feasible` (status={status}); "
                          "missing is NOT false and is never shown as approved."}
    if feas is False:
        return {"action": "ABSTAIN", "basis": "FEASIBLE_FALSE",
                "reason": f"Engine returned feasible=False with status={status}. "
                          "Do not act on this typed path."}
    if cfg.exchange.margin_mode.upper() == "ISOLATED":
        return {"action": "ABSTAIN", "basis": "ISOLATED_PATH_NOT_CERTIFIED",
                "reason": f"feasible=True (status={status}) but ISOLATED_PATH_NOT_CERTIFIED: "
                          "per-leg collateral path is uncertified, so path-capital advice abstains."}
    deltas = order_deltas(cfg, raw)["rows"]
    net = sum(float(r["delta"]) for r in deltas) if deltas else 0.0

    # CYCLE-2A (R-01): a path ledger that both OPENED and CLOSED quantities
    # executed opposing chronological orders. No single endpoint action is a
    # faithful summary, so abstain from collapsing it and report the chronology.
    flows = _gross_flow_summary(cfg, raw)
    if (flows is not None
            and flows["gross_open"] > _FLOW_EPS
            and flows["gross_close"] > _FLOW_EPS):
        return {"action": "ABSTAIN", "basis": "MIXED_CHRONOLOGICAL_FLOWS",
                "reason": _chronology_reason(status, flows, _execution_event_summary(raw))}

    # CYCLE-2B (R-02): M2's two deltas are UNSIGNED additions on OPPOSITE legs at
    # DIFFERENT stages. Summing them and calling the sum "net" is a category error.
    # Report gross additions and signed delta LONG-SHORT separately, keep both
    # legs on their own stage-labelled rows, and never present the staged plan as
    # simultaneous, executed, or a recommendation. Zero gross falls through to the
    # legacy no-order path; zero signed with positive gross is still an ADD.
    m2 = _m2_staged_summary(cfg, raw)
    if m2 is not None and m2["gross_planned_additions"] > _FLOW_EPS:
        return {"action": "ADD", "basis": "M2_STAGED_GROSS_ADDITIONS",
                "reason": _m2_staged_reason(status, m2)}

    if not deltas:
        return {"action": "HOLD", "basis": "NO_EXECUTABLE_DELTA",
                "reason": f"feasible=True (status={status}); engine exposed no executable delta."}
    if all(abs(float(r["planned"])) <= 1e-12 for r in deltas):
        return {"action": "CLOSE", "basis": "ALL_LEGS_FLAT",
                "reason": f"feasible=True (status={status}); all planned legs are flat."}
    if abs(net) <= 1e-12:
        if flows is not None and flows["gross_open"] <= _FLOW_EPS and flows["gross_close"] <= _FLOW_EPS:
            return {"action": "HOLD", "basis": "NO_EXECUTED_ORDERS",
                    "reason": f"feasible=True (status={status}); "
                              f"orderVector.adjustmentSemantics={GROSS_PATH_SEMANTICS} with zero "
                              "opened and zero closed quantity: no orders execute on this path "
                              "and endpoint holdings are unchanged."}
        return {"action": "HOLD", "basis": "NET_ZERO_ENDPOINT",
                "reason": f"feasible=True (status={status}); net quantity change is zero (hedge/rebalance)."}
    if net > 0:
        return {"action": "ADD", "basis": "NET_POSITIVE",
                "reason": f"feasible=True (status={status}); net planned quantity change +{net:.10g}."}
    return {"action": "REDUCE", "basis": "NET_NEGATIVE",
            "reason": f"feasible=True (status={status}); net planned quantity change {net:.10g}."}


def stage_table(raw: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Per-stage grid for M1 / C1 using literal engine fields."""
    rows: List[Dict[str, Any]] = []
    for s in raw.get("stages") or []:
        rows.append({k: s.get(k) for k in
                     ("stage", "P_in", "P_fail", "P_win", "Q_k", "dQ_k", "E_in",
                      "im_req", "free_margin", "D_acct_out", "stage_funding_fail",
                      "stage_impact_cost", "stage_safe")})
    for i, s in enumerate(raw.get("reports") or [], start=1):
        rows.append({"stage": i, **{k: s.get(k) for k in
                     ("cutQty", "reEntryQty", "P_avg_after", "R_after_net_impact",
                      "Q_after", "P_be_after", "reEntryImpactCost", "stageFeasible")}})
    return rows


def headline_metrics(cfg: ScenarioConfig, raw: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Human labels alongside the LITERAL engine key that produced each number."""
    pairs = [
        ("feasible", "Engine feasible (verbatim)"),
        ("status", "Engine status"),
        ("branch", "Engine branch"),
        ("dW_total", "Net trading wealth change"),
        ("dW_quantized_two_stage", "Quantized two-stage wealth change"),
        ("E_P0_post", "Equity after stage-1 entry"),
        ("E_P1_pre", "Equity at P1 before re-entry"),
        ("E_P1_post_quantized", "Equity at P1 after quantized re-entry"),
        ("E_P2_terminal_quantized", "Terminal quantized equity at P2"),
        ("im_stage1_quantized", "Stage-1 initial margin (quantized)"),
        ("im_stage2_quantized", "Stage-2 initial margin (quantized)"),
        ("H_P0_post", "Solvency slack after entry"),
        ("H_P1_post", "Solvency slack after re-entry (engine field)"),
        ("H_P2", "Solvency slack at terminal"),
        ("total_flattened_loss", "Terminal flattened loss"),
        ("quantized_flattened_loss", "Quantized flattened loss"),
        ("P1_star", "Solved recovery price P1*"),
        ("P_be_achieved", "Achieved break-even price"),
        ("executable_add_qty", "Executable add quantity"),
        ("cycles_required", "Cycles required (estimate)"),
        ("contractType", "Contract type"),
    ]
    out = []
    for k, label in pairs:
        if k in raw:
            out.append({"key": k, "label": label, "value": raw[k]})
    return out
