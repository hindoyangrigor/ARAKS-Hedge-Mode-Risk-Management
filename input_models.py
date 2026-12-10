"""Explicit input data contracts + domain validation for the ARAKS offline calculator.

Field names/meanings mirror the sealed CP20 kernel EXACTLY (ExchangeParams / AccountState).
No economic mathematics is performed here. Validation fails closed with actionable messages.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from typing import List, Optional, Tuple

SCHEMA_VERSION = "araks.offline.scenario/1"

IM_MODELS = ("GROSS", "MAX_LEG")
MARGIN_MODES = ("CROSS", "ISOLATED")
CONTRACT_TYPES = ("LINEAR",)
VENUE_MODES = ("THEORETICAL_SIMULATION",)


class ValidationError(ValueError):
    """User-facing, actionable input error. Never converted into a green status."""

    def __init__(self, field_name: str, message: str):
        self.field_name = field_name
        self.message = message
        super().__init__(f"{field_name}: {message}")


def _num(name: str, v, *, finite=True, minv=None, maxv=None, positive=False, nonneg=False):
    if v is None or isinstance(v, bool):
        raise ValidationError(name, "required numeric value is missing")
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValidationError(name, f"not a number: {v!r}")
    if finite and not math.isfinite(x):
        raise ValidationError(name, "must be finite (NaN / inf are rejected)")
    if positive and not x > 0.0:
        raise ValidationError(name, "must be strictly positive")
    if nonneg and x < 0.0:
        raise ValidationError(name, "must be >= 0")
    if minv is not None and x < minv:
        raise ValidationError(name, f"must be >= {minv}")
    if maxv is not None and x > maxv:
        raise ValidationError(name, f"must be <= {maxv}")
    return x


def _int(name: str, v, *, minv=None, maxv=None):
    x = _num(name, v)
    if abs(x - round(x)) > 1e-12:
        raise ValidationError(name, "must be a whole number")
    i = int(round(x))
    if minv is not None and i < minv:
        raise ValidationError(name, f"must be >= {minv}")
    if maxv is not None and i > maxv:
        raise ValidationError(name, f"must be <= {maxv}")
    return i


def _choice(name: str, v, allowed):
    s = str(v).strip().upper()
    if s not in allowed:
        raise ValidationError(name, f"must be one of {list(allowed)}; got {v!r}")
    return s


@dataclass
class ExchangeConfig:
    """Maps 1:1 onto CP20 ExchangeParams. Rates are FRACTIONS (0.0005 = 0.05%)."""

    phi_maker: float = 0.0002
    phi_taker: float = 0.0005
    phi_liq: float = 0.005
    mu_L: float = 0.005
    mu_S: float = 0.005
    M_ded_L: float = 0.0
    M_ded_S: float = 0.0
    f_bar: float = 0.0
    n_f: int = 0
    w0_fund: float = 0.5
    w1_fund: float = 0.5
    q_min: float = 0.001
    delta_q: float = 0.001
    delta_P: float = 0.01
    im_model: str = "GROSS"
    margin_mode: str = "CROSS"
    tiers: Optional[List[Tuple[float, float, float]]] = None
    impact_kappa: float = 0.0
    impact_beta: float = 0.5
    contract_type: str = "LINEAR"

    def validated(self) -> "ExchangeConfig":
        for n in ("phi_maker", "phi_taker", "phi_liq"):
            setattr(self, n, _num(n, getattr(self, n), minv=0.0, maxv=0.5))
        for n in ("mu_L", "mu_S"):
            setattr(self, n, _num(n, getattr(self, n), minv=0.0, maxv=1.0))
        for n in ("M_ded_L", "M_ded_S"):
            setattr(self, n, _num(n, getattr(self, n), nonneg=True))
        self.f_bar = _num("f_bar", self.f_bar, minv=-1.0, maxv=1.0)
        self.n_f = _int("n_f", self.n_f, minv=0, maxv=10000)
        for n in ("w0_fund", "w1_fund"):
            setattr(self, n, _num(n, getattr(self, n), minv=0.0, maxv=1.0))
        self.q_min = _num("q_min", self.q_min, positive=True)
        self.delta_q = _num("delta_q", self.delta_q, positive=True)
        self.delta_P = _num("delta_P", self.delta_P, positive=True)
        if self.delta_q < 1e-12:
            raise ValidationError("delta_q", "below the supported float64 lot domain (>= 1e-12)")
        if self.q_min < 1e-12:
            raise ValidationError("q_min", "below the supported float64 lot domain (>= 1e-12)")
        self.im_model = _choice("im_model", self.im_model, IM_MODELS)
        self.margin_mode = _choice("margin_mode", self.margin_mode, MARGIN_MODES)
        self.contract_type = _choice("contract_type", self.contract_type, CONTRACT_TYPES)
        self.impact_kappa = _num("impact_kappa", self.impact_kappa, nonneg=True)
        self.impact_beta = _num("impact_beta", self.impact_beta, minv=0.0, maxv=10.0)
        self.tiers = validate_tiers(self.tiers)
        return self


def validate_tiers(tiers) -> Optional[List[Tuple[float, float, float]]]:
    """Monotonic notional caps, finite rates/deductions, covering top bracket."""
    if tiers is None:
        return None
    if not isinstance(tiers, (list, tuple)):
        raise ValidationError("tiers", "must be a list of (max_notional, mu, deduction) rows")
    if len(tiers) == 0:
        raise ValidationError("tiers", "empty tier table is rejected; use None for scalar mu")
    out: List[Tuple[float, float, float]] = []
    prev = 0.0
    for i, row in enumerate(tiers, start=1):
        if not isinstance(row, (list, tuple)) or len(row) != 3:
            raise ValidationError("tiers", f"row {i} must have exactly 3 values")
        cap = float(row[0])
        mu = _num(f"tiers[{i}].mu", row[1], minv=0.0, maxv=1.0)
        ded = _num(f"tiers[{i}].deduction", row[2], nonneg=True)
        if not (math.isfinite(cap) and cap > 0.0):
            if i != len(tiers) or not math.isinf(cap):
                raise ValidationError("tiers", f"row {i} cap must be positive finite (only the last row may be inf)")
        if math.isfinite(cap):
            if cap <= prev:
                raise ValidationError("tiers", f"row {i} cap must strictly increase ({cap} <= {prev})")
            prev = cap
        out.append((cap, mu, ded))
    if math.isfinite(out[-1][0]):
        raise ValidationError("tiers", "last bracket must be open-ended (float('inf')) to cover all notionals")
    return out


@dataclass
class AccountConfig:
    """Maps 1:1 onto CP20 AccountState (minus exch). Wallet is DERIVED, never assumed."""

    P0: float = 100.0
    E_base: float = 1000.0
    R_hist: float = 0.0
    C_ext: float = 0.0
    L_max: float = 500.0
    q_L: float = 0.0
    q_S: float = 0.0
    Pbar_L: float = 0.0
    Pbar_S: float = 0.0
    ell_L: float = 10.0
    ell_S: float = 10.0
    C_iso_L: float = 0.0
    C_iso_S: float = 0.0
    # UI-only helper: when the user types Wallet instead of E_base.
    capital_input_mode: str = "E_BASE"   # or "WALLET"
    wallet_input: Optional[float] = None
    wallet_derivation: Optional[str] = None

    def validated(self) -> "AccountConfig":
        self.P0 = _num("P0", self.P0, positive=True)
        self.R_hist = _num("R_hist", self.R_hist)
        mode = str(self.capital_input_mode).strip().upper()
        if mode not in ("E_BASE", "WALLET"):
            raise ValidationError("capital_input_mode", "must be E_BASE or WALLET")
        self.capital_input_mode = mode
        if mode == "WALLET":
            w = _num("wallet_input", self.wallet_input)
            self.E_base = w - self.R_hist
            self.wallet_derivation = (
                f"E_base = Wallet - R_hist = {w:.10g} - ({self.R_hist:.10g}) = {self.E_base:.10g}"
            )
        else:
            self.E_base = _num("E_base", self.E_base)
            self.wallet_derivation = f"Wallet = E_base + R_hist = {self.E_base:.10g} + ({self.R_hist:.10g})"
        if not math.isfinite(self.E_base):
            raise ValidationError("E_base", "derived baseline capital is not finite")
        self.C_ext = _num("C_ext", self.C_ext, nonneg=True)
        self.L_max = _num("L_max", self.L_max, nonneg=True)
        for n in ("q_L", "q_S"):
            setattr(self, n, _num(n, getattr(self, n), nonneg=True))
        for n, q in (("Pbar_L", self.q_L), ("Pbar_S", self.q_S)):
            v = _num(n, getattr(self, n), nonneg=True)
            if q > 0.0 and v <= 0.0:
                raise ValidationError(n, "average entry must be > 0 when that leg has an open quantity")
            setattr(self, n, v)
        for n in ("ell_L", "ell_S"):
            setattr(self, n, _num(n, getattr(self, n), positive=True, maxv=1000.0))
        for n in ("C_iso_L", "C_iso_S"):
            setattr(self, n, _num(n, getattr(self, n), nonneg=True))
        return self

    @property
    def wallet(self) -> float:
        return self.E_base + self.R_hist


@dataclass
class ScenarioConfig:
    """Everything the UI collects. Serialized verbatim into the offline report."""

    schema_version: str = SCHEMA_VERSION
    venue_mode: str = "THEORETICAL_SIMULATION"
    instrument: str = "SIM-LINEAR-PERP"
    module: str = "M2"
    account: AccountConfig = field(default_factory=AccountConfig)
    exchange: ExchangeConfig = field(default_factory=ExchangeConfig)
    dD0: float = 0.0
    # scenario fields (only those the chosen module actually needs are used)
    P1: Optional[float] = None
    P2: Optional[float] = None
    T_k: Optional[float] = None
    Pi_target: float = 0.0
    s_dir: int = 1
    mode: str = "NETTED"
    delta_adv: float = 0.0
    close_opposite_at_P1: bool = True
    q_L1: Optional[float] = None
    q_S1: Optional[float] = None
    standalone_leg: Optional[str] = None
    N: int = 2
    a_list: List[float] = field(default_factory=lambda: [0.02, 0.02])
    T_rec0: Optional[float] = None
    m1_mode: str = "M1-C2"
    allocation_mode: str = "USD_NOTIONAL_MINIMAX"
    P_add: Optional[float] = None
    P_target: Optional[float] = None
    c1_stages: List[dict] = field(default_factory=list)
    require_accretive: bool = True
    exact_schedule: Optional[List[Tuple[float, float]]] = None
    # C3
    c3: dict = field(default_factory=dict)

    def validated(self) -> "ScenarioConfig":
        self.venue_mode = _choice("venue_mode", self.venue_mode, VENUE_MODES)
        if not str(self.instrument).strip():
            raise ValidationError("instrument", "required text field is empty")
        self.account.validated()
        self.exchange.validated()
        self.dD0 = _num("dD0", self.dD0, nonneg=True)
        if self.dD0 > self.account.C_ext + 1e-12:
            raise ValidationError(
                "dD0",
                f"injection {self.dD0} exceeds external reserve C_ext={self.account.C_ext}. "
                "C_ext is NOT collateral until deliberately injected (0 <= dD0 <= C_ext).",
            )
        if self.s_dir not in (1, -1):
            raise ValidationError("s_dir", "must be +1 (long core) or -1 (short core)")
        for n in ("P1", "P2", "P_add", "P_target"):
            v = getattr(self, n)
            if v is not None:
                setattr(self, n, _num(n, v, positive=True))
        for n in ("T_k", "T_rec0"):
            v = getattr(self, n)
            if v is not None:
                setattr(self, n, _num(n, v))
        self.Pi_target = _num("Pi_target", self.Pi_target, nonneg=True)
        self.delta_adv = _num("delta_adv", self.delta_adv, minv=0.0, maxv=0.999999)
        for n in ("q_L1", "q_S1"):
            v = getattr(self, n)
            if v is not None:
                setattr(self, n, _num(n, v, nonneg=True))
        self.N = _int("N", self.N, minv=1, maxv=12)
        if not isinstance(self.a_list, (list, tuple)) or len(self.a_list) != self.N:
            raise ValidationError("a_list", f"must contain exactly N={self.N} adverse fractions")
        self.a_list = [_num(f"a_list[{i}]", a, minv=0.0, maxv=0.999999)
                       for i, a in enumerate(self.a_list, start=1)]
        self.exact_schedule = validate_schedule(self.exact_schedule)
        return self


def validate_schedule(sched) -> Optional[List[Tuple[float, float]]]:
    if sched is None:
        return None
    if not isinstance(sched, (list, tuple)):
        raise ValidationError("exact_schedule", "must be a list of (rate, price) events in declared order")
    if len(sched) == 0:
        raise ValidationError("exact_schedule", "empty schedule rejected; use None for the rate model")
    out = []
    for i, ev in enumerate(sched, start=1):
        if not isinstance(ev, (list, tuple)) or len(ev) < 2:
            raise ValidationError("exact_schedule", f"event {i} must be (rate, price)")
        r = _num(f"exact_schedule[{i}].rate", ev[0], minv=-1.0, maxv=1.0)
        p = _num(f"exact_schedule[{i}].price", ev[1], positive=True)
        out.append((r, p))
    return out


def scenario_to_dict(s: ScenarioConfig) -> dict:
    d = asdict(s)
    return d
