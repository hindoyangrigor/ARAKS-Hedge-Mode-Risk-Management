#!/usr/bin/env python3
"""Portable offline acceptance probe for the sealed CP20 ARAKS kernel.
Usage: python ARAKS_CP20_UI_MINIMAL_SMOKE.py path/to/CP20_M2_POST_REENTRY_CANDIDATE.py
Only uses the Python standard library. No trading execution or network access.
"""
from __future__ import annotations
import hashlib
import importlib.util
import math
from pathlib import Path
from dataclasses import replace
import sys

EXPECTED_HASH = "bdd7cfd9d828301cd9bf21a40524926e30d4a7760996ce902268e75501655476"
EXPECTED_BYTES = 414360


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("CP20_M2_POST_REENTRY_CANDIDATE.py")
    data = path.read_bytes()
    assert len(data) == EXPECTED_BYTES, f"Kernel bytes changed: {len(data)}"
    assert hashlib.sha256(data).hexdigest() == EXPECTED_HASH, "Kernel SHA-256 mismatch"
    spec = importlib.util.spec_from_file_location("araks_cp20_ui_smoke", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    X, A, Engine = module.ExchangeParams, module.AccountState, module.RepairedAraksRev3Engine

    ex = X(phi_taker=0.0005, mu_L=0.05, mu_S=0.05, q_min=0.001, delta_q=0.001, margin_mode="CROSS")
    for side, P1, expected_hedge, expected_core, expected_slack in (
        (+1, 90.0, 2.341, 2.713, 16.35702),
        (-1, 110.0, 2.698, 2.362, 18.07580),
    ):
        state = A(P0=100.0, E_base=30.0, R_hist=-50.0, C_ext=40.0, L_max=500.0,
                  q_L=1.0 if side == 1 else 0.0,
                  q_S=1.0 if side == -1 else 0.0,
                  Pbar_L=100.0, Pbar_S=100.0, ell_L=20.0, ell_S=20.0, exch=ex)
        result = Engine.solve_m2_oscillatory(state, P1=P1, P2=100.0,
                                               T_k=50.0, s_core=side, dD0=40.0)
        assert result["feasible"] is True, (side, result.get("status"))
        assert result["status"] == "EXECUTABLE_AND_PATH_SAFE"
        assert math.isclose(result["q_hedge_quantized"], expected_hedge, abs_tol=1e-10)
        assert math.isclose(result["dq_core_quantized"], expected_core, abs_tol=1e-10)
        # Independent E - MM; never use stale P0-anchored post-reentry solvency_slack.
        post_e = float(result["E_P1_post_quantized"])
        q_core_total = 1.0 + expected_core
        mm = state.maint_margin_leg(q_core_total, P1, side == 1)[0]
        genuine_slack = post_e - mm
        assert math.isclose(genuine_slack, expected_slack, abs_tol=1e-4), (side, genuine_slack)
        print(f"PASS M2 anchor side={side:+d}, hedge={expected_hedge}, added_core={expected_core}, H_P1={genuine_slack:.5f}")

    b = A(P0=50.0, E_base=1000.0, R_hist=0.0, C_ext=500.0, L_max=500.0,
          q_L=3.0, q_S=2.0, Pbar_L=100.0, Pbar_S=100.0, ell_L=10.0, ell_S=25.0)
    assert b.W0 == 1000.0 and b.u_pnl_L() == -150.0 and b.u_pnl_S() == 100.0
    assert b.equity() == 950.0 and b.required_im() == 19.0 and b.required_im(P=100.0) == 38.0
    assert b.equity(dD0=40.0) == 990.0
    assert b.net_trading_profit(dD0=40.0) == b.net_trading_profit(dD0=0.0)
    other = replace(b, ell_L=25.0, ell_S=10.0)
    assert other.required_im() == 16.0 and other.required_im(P=100.0) == 32.0 and other.equity() == b.equity()
    print("PASS CROSS: wallet=1000, combined uPnL=-50, equity=950, IM@mark50=19/16, IM@100=38/32, deposit-neutral profit")

    # Do not certify ISOLATED capital transfers or full-path deposit from this probe.
    print("PASS sealed CP20 UI smoke; not a venue/production safety certification")

if __name__ == "__main__":
    main()
