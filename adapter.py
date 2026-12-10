"""Typed adapter over the SEALED CP20 kernel. No parallel economic solver lives here.

Rules enforced by construction:
  * kernel bytes/SHA verified before import (hard gate);
  * every module calls a REAL RepairedAraksRev3Engine method;
  * raw engine dict is returned VERBATIM under "raw" (keys never renamed/dropped);
  * `feasible` is only ever read from the engine, never synthesized;
  * intended ValueError becomes an actionable validation message, not a zero/green.
"""
from __future__ import annotations

import hashlib
import importlib.util
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from input_models import ScenarioConfig, ValidationError

KERNEL_FILENAME = "CP20_M2_POST_REENTRY_CANDIDATE.py"
KERNEL_BYTES = 414360
KERNEL_SHA256 = "bdd7cfd9d828301cd9bf21a40524926e30d4a7760996ce902268e75501655476"
ENGINE_CLASS = "RepairedAraksRev3Engine"

KERNEL_PATH = Path(__file__).resolve().parent / "engine" / KERNEL_FILENAME


class KernelGateError(RuntimeError):
    """Raised when the sealed dependency is missing or altered. Never bypassed."""


@dataclass(frozen=True)
class ModuleSpec:
    key: str
    label: str
    method: str
    integrated: bool
    required: tuple
    note: str = ""


# Every listed module below is wired to a real, inspected CP20 signature.
MODULES: Dict[str, ModuleSpec] = {
    "M2": ModuleSpec("M2", "M2 — Oscillatory hedge harvest", "solve_m2_oscillatory", True,
                     ("P1", "P2", "T_k"), "Two-stage: hedge at P0, re-enter core at P1, exit at P2."),
    "FORWARD": ModuleSpec("FORWARD", "Forward — size for a target price", "solve_forward", True,
                          ("P1", "T_k"), "Solves quantities to reach T_k at the typed P1."),
    "INVERSE": ModuleSpec("INVERSE", "Inverse — recovery price for typed lots", "solve_inverse_price", True,
                          ("q_L1", "q_S1", "T_k"), "Solves the price P1* for typed target lots."),
    "M1": ModuleSpec("M1", "M1 — N-stage adverse cascade", "solve_m1_cascade", True,
                     ("N", "a_list"), "Adverse-contingency ladder; per-stage IM/MM/L_max gates."),
    "C1": ModuleSpec("C1", "C1 — Concession cut / re-entry", "solve_repaired_concession_cascade", True,
                     ("c1_stages",), "Explicit cut/re-entry stages with real lot snapping."),
    "C2": ModuleSpec("C2", "C2 — Inverse scale-in at P_add", "solve_repaired_inverse_scale_in", True,
                     ("P_target", "P_add"), "Add inventory at P_add to reach P_target."),
    "C3": ModuleSpec("C3", "C3 — Hedge-harvest cycle estimator", "estimate_repaired_cycles_to_recovery", True,
                     ("c3",), "Scalar cycle model; ESTIMATE_ONLY, not an executable order plan."),
}


class Kernel:
    """Loads and freezes the sealed CP20 dependency."""

    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path) if path else KERNEL_PATH
        if not self.path.is_file():
            raise KernelGateError(f"Sealed kernel not found: {self.path}")
        data = self.path.read_bytes()
        if len(data) != KERNEL_BYTES:
            raise KernelGateError(f"Kernel byte size {len(data)} != required {KERNEL_BYTES}")
        digest = hashlib.sha256(data).hexdigest()
        if digest != KERNEL_SHA256:
            raise KernelGateError(f"Kernel SHA-256 {digest} != required {KERNEL_SHA256}")
        self.digest = digest
        self.nbytes = len(data)
        spec = importlib.util.spec_from_file_location("araks_cp20_sealed", str(self.path))
        if spec is None or spec.loader is None:
            raise KernelGateError("Could not create import spec for the sealed kernel")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        self.module = mod
        self.Engine = getattr(mod, ENGINE_CLASS)
        self.AccountState = mod.AccountState
        self.ExchangeParams = mod.ExchangeParams

    def build_state(self, cfg: ScenarioConfig):
        a, e = cfg.account, cfg.exchange
        ex = self.ExchangeParams(
            phi_maker=e.phi_maker, phi_taker=e.phi_taker, phi_liq=e.phi_liq,
            mu_L=e.mu_L, mu_S=e.mu_S, M_ded_L=e.M_ded_L, M_ded_S=e.M_ded_S,
            f_bar=e.f_bar, n_f=e.n_f, w0_fund=e.w0_fund, w1_fund=e.w1_fund,
            q_min=e.q_min, delta_q=e.delta_q, delta_P=e.delta_P,
            im_model=e.im_model, margin_mode=e.margin_mode,
            tiers=list(e.tiers) if e.tiers else None,
            impact_kappa=e.impact_kappa, impact_beta=e.impact_beta,
            contract_type=e.contract_type,
        )
        return self.AccountState(
            P0=a.P0, E_base=a.E_base, R_hist=a.R_hist, C_ext=a.C_ext, L_max=a.L_max,
            q_L=a.q_L, q_S=a.q_S, Pbar_L=a.Pbar_L, Pbar_S=a.Pbar_S,
            ell_L=a.ell_L, ell_S=a.ell_S, C_iso_L=a.C_iso_L, C_iso_S=a.C_iso_S, exch=ex,
        )


def _require(cfg: ScenarioConfig, names) -> None:
    for n in names:
        v = getattr(cfg, n, None)
        if v is None or (isinstance(v, (list, dict)) and len(v) == 0):
            raise ValidationError(n, f"required input for module {cfg.module} is missing")


def account_diagnostics(kernel: Kernel, cfg: ScenarioConfig) -> Dict[str, Any]:
    """Read-only accounting straight from CP20 state helpers (no re-implementation)."""
    st = kernel.build_state(cfg)
    a = cfg.account
    mm_L, mu_L_eff, ded_L = st.maint_margin_leg(a.q_L, a.P0, True)
    mm_S, mu_S_eff, ded_S = st.maint_margin_leg(a.q_S, a.P0, False)
    im = st.required_im()
    eq = st.equity()
    return {
        "wallet": st.W0,
        "u_pnl_L": st.u_pnl_L(),
        "u_pnl_S": st.u_pnl_S(),
        "u_pnl_combined": st.u_pnl_L() + st.u_pnl_S(),
        "equity": eq,
        "equity_with_injection": st.equity(dD0=cfg.dD0),
        "C_ext_uncommitted": a.C_ext,
        "dD0_injected": cfg.dD0,
        "required_im": im,
        "maint_margin_L": mm_L,
        "maint_margin_S": mm_S,
        "maint_margin_total": mm_L + mm_S,
        "mm_rate_L": mu_L_eff, "mm_rate_S": mu_S_eff,
        "mm_ded_L": ded_L, "mm_ded_S": ded_S,
        "free_margin": eq - im,
        "solvency_slack": st.solvency_slack(a.P0),
        "net_trading_profit": st.net_trading_profit(),
        "net_trading_profit_with_injection": st.net_trading_profit(dD0=cfg.dD0),
        "notional_L": a.q_L * a.P0,
        "notional_S": a.q_S * a.P0,
        "gross_exposure": a.q_L + a.q_S,
        "net_exposure": a.q_L - a.q_S,
        "margin_mode": cfg.exchange.margin_mode,
        "im_model": cfg.exchange.im_model,
    }


def run_module(kernel: Kernel, cfg: ScenarioConfig) -> Dict[str, Any]:
    """Validate -> call the real engine -> return raw result verbatim plus meta.

    Returns a dict with keys: ok, module, method, raw, error, kernel_digest.
    `ok` means "the engine returned a result", NOT "the plan is feasible".
    """
    cfg.validated()
    key = str(cfg.module).upper()
    if key not in MODULES:
        raise ValidationError("module", f"unknown module {cfg.module!r}")
    spec = MODULES[key]
    if not spec.integrated:
        return {"ok": False, "module": key, "method": spec.method, "raw": None,
                "error": {"kind": "NOT_YET_INTEGRATED", "field": "module",
                          "message": f"{key} is NOT YET INTEGRATED: {spec.note}"},
                "kernel_digest": kernel.digest}
    _require(cfg, spec.required)
    E = kernel.Engine
    try:
        if key == "C3":
            raw = _run_c3(E, cfg)
        else:
            st = kernel.build_state(cfg)
            raw = _dispatch(E, key, st, cfg)
    except ValidationError:
        raise
    except ValueError as exc:
        return {"ok": False, "module": key, "method": spec.method, "raw": None,
                "error": {"kind": "ENGINE_VALIDATION", "field": "engine",
                          "message": str(exc)},
                "kernel_digest": kernel.digest}
    if not isinstance(raw, dict):
        return {"ok": False, "module": key, "method": spec.method, "raw": None,
                "error": {"kind": "UNEXPECTED_SHAPE", "field": "engine",
                          "message": f"engine returned {type(raw).__name__}, expected dict"},
                "kernel_digest": kernel.digest}
    return {"ok": True, "module": key, "method": spec.method, "raw": raw,
            "error": None, "kernel_digest": kernel.digest}


def _dispatch(E, key: str, st, cfg: ScenarioConfig) -> Dict[str, Any]:
    if key == "M2":
        return E.solve_m2_oscillatory(
            st, P1=cfg.P1, P2=cfg.P2, T_k=cfg.T_k, s_core=cfg.s_dir, dD0=cfg.dD0,
            allocation_mode=cfg.allocation_mode, exact_schedule=cfg.exact_schedule)
    if key == "FORWARD":
        return E.solve_forward(
            st, P1=cfg.P1, T_k=cfg.T_k, mode=cfg.mode, dD0=cfg.dD0,
            delta_adv=cfg.delta_adv, close_opposite_at_P1=cfg.close_opposite_at_P1,
            exact_schedule=cfg.exact_schedule)
    if key == "INVERSE":
        return E.solve_inverse_price(
            st, q_L1=cfg.q_L1, q_S1=cfg.q_S1, T_k=cfg.T_k, dD0=cfg.dD0,
            standalone_leg=cfg.standalone_leg, exact_schedule=cfg.exact_schedule)
    if key == "M1":
        return E.solve_m1_cascade(
            st, N=cfg.N, a_list=list(cfg.a_list), T_rec0=cfg.T_rec0, mode=cfg.m1_mode,
            s_dir=cfg.s_dir, dD0=cfg.dD0, exact_schedule=cfg.exact_schedule)
    if key == "C1":
        return E.solve_repaired_concession_cascade(
            st, stages=list(cfg.c1_stages), s_dir=cfg.s_dir, dD0=cfg.dD0,
            require_accretive=cfg.require_accretive)
    if key == "C2":
        return E.solve_repaired_inverse_scale_in(
            st, P_target=cfg.P_target, P_add=cfg.P_add, Pi_target=cfg.Pi_target,
            s_dir=cfg.s_dir, dD0=cfg.dD0)
    raise ValidationError("module", f"no dispatch for {key}")


C3_REQUIRED = ("Q_core", "P_avg", "R_res", "s_core", "hedge_qty", "hedge_side",
               "P_in", "P_out", "P_curr", "P_target", "theta", "f_hedge", "f_core_exit")


def _run_c3(E, cfg: ScenarioConfig) -> Dict[str, Any]:
    c = dict(cfg.c3)
    missing = [k for k in C3_REQUIRED if k not in c]
    if missing:
        raise ValidationError("c3", f"missing required C3 fields: {missing}")
    for k in ("Q_core", "P_avg", "P_in", "P_out", "P_curr", "P_target", "hedge_qty"):
        c[k] = float(c[k])
        if not math.isfinite(c[k]):
            raise ValidationError(f"c3.{k}", "must be finite")
    for k in ("Q_core", "P_avg", "P_in", "P_out", "P_curr", "P_target"):
        if c[k] <= 0.0:
            raise ValidationError(f"c3.{k}", "must be strictly positive")
    if c["s_core"] not in (1, -1) or c["hedge_side"] not in (1, -1):
        raise ValidationError("c3.s_core/hedge_side", "must be +1 or -1")
    if not (0.0 <= float(c["theta"]) <= 1.0):
        raise ValidationError("c3.theta", "must be within [0, 1]")
    return E.estimate_repaired_cycles_to_recovery(
        Q_core=c["Q_core"], P_avg=c["P_avg"], R_res=float(c["R_res"]), s_core=int(c["s_core"]),
        hedge_qty=c["hedge_qty"], hedge_side=int(c["hedge_side"]), P_in=c["P_in"],
        P_out=c["P_out"], P_curr=c["P_curr"], P_target=c["P_target"], theta=float(c["theta"]),
        f_hedge=float(c["f_hedge"]), f_core_exit=float(c["f_core_exit"]),
        Pi_target=float(c.get("Pi_target", cfg.Pi_target)))
