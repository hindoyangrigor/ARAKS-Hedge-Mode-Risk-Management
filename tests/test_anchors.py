"""Both M2 anchors must come from the REAL engine, plus an independent post-reentry ledger.

CYCLE-1 HARNESS REPAIR (every original assertion preserved):
  H-04  uses the session-scoped `kernel` fixture from tests/conftest.py;
  H-03  returns None instead of str (PytestReturnNotNoneWarning);
  H-02  `import _ctx` still works for direct script execution.
The anchor numbers, tolerances and the independent E-MM ledger are unchanged.
"""
import _ctx  # noqa: F401  (project root on sys.path for direct script mode)
import math

from adapter import Kernel, run_module
from input_models import AccountConfig, ExchangeConfig, ScenarioConfig

ANCHORS = (
    (1, 90.0, 2.341, 2.713, 16.35702),
    (-1, 110.0, 2.698, 2.362, 18.07580),
)


def anchor_cfg(side, P1):
    return ScenarioConfig(module="M2", dD0=40.0, P1=P1, P2=100.0, T_k=50.0, s_dir=side,
        account=AccountConfig(P0=100.0, E_base=30.0, R_hist=-50.0, C_ext=40.0, L_max=500.0,
                              q_L=1.0 if side == 1 else 0.0,
                              q_S=1.0 if side == -1 else 0.0,
                              Pbar_L=100.0, Pbar_S=100.0, ell_L=20.0, ell_S=20.0),
        exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05,
                                q_min=0.001, delta_q=0.001, margin_mode="CROSS"))


def test_m2_anchors(kernel):
    n = 0
    for side, P1, hedge, core, slack in ANCHORS:
        env = run_module(kernel, anchor_cfg(side, P1)); raw = env["raw"]
        assert env["ok"] and raw["feasible"] is True, (side, raw.get("status"))
        assert raw["status"] == "EXECUTABLE_AND_PATH_SAFE"
        assert math.isclose(raw["q_hedge_quantized"], hedge, abs_tol=1e-10), raw["q_hedge_quantized"]
        assert math.isclose(raw["dq_core_quantized"], core, abs_tol=1e-10), raw["dq_core_quantized"]
        # INDEPENDENT ledger: E - MM at P1 with the quantized core, not a stale P0 slack.
        st = kernel.build_state(anchor_cfg(side, P1))
        mm = st.maint_margin_leg(1.0 + core, P1, side == 1)[0]
        genuine = float(raw["E_P1_post_quantized"]) - mm
        assert math.isclose(genuine, slack, abs_tol=1e-4), (side, genuine)
        n += 1
    assert n == len(ANCHORS) == 2
    print("test_anchors: %d M2 anchors matched engine + independent E-MM ledger" % n)


if __name__ == "__main__":
    test_m2_anchors(Kernel())
