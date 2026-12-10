"""Every exposed module hits its REAL CP20 API; raw keys preserved; deterministic replay.

CYCLE-1 HARNESS REPAIR (all original assertions and fixtures preserved):
  H-01b mk() merges defaults instead of hard-coding dD0 next to **kw;
  H-04  session-scoped `kernel` fixture;
  H-03  None returns;
  NEW   test_shared_kernel_matches_fresh_kernel proves the shared fixture is
        behaviourally identical to a freshly loaded Kernel (H-04 evidence).
No pytest import: direct script execution still needs only the stdlib.
"""
import _ctx  # noqa: F401
import json

from adapter import Kernel, run_module, MODULES, account_diagnostics  # noqa: F401
from input_models import AccountConfig, ExchangeConfig, ScenarioConfig, ValidationError

_DEFAULTS = dict(dD0=40.0)


def mk(**kw):
    """H-01b: defaults are merged, never duplicated against **kw."""
    a = AccountConfig(P0=100.0, E_base=30.0, R_hist=-50.0, C_ext=40.0, L_max=500.0,
                      q_L=1.0, Pbar_L=100.0, ell_L=20.0, ell_S=20.0)
    e = ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05)
    fields = dict(_DEFAULTS)
    fields.update(kw)
    return ScenarioConfig(account=a, exchange=e, **fields)


FIX = {
 "M2": dict(module="M2", P1=90.0, P2=100.0, T_k=50.0, s_dir=1),
 "FORWARD": dict(module="FORWARD", P1=110.0, T_k=50.0, mode="NETTED"),
 "INVERSE": dict(module="INVERSE", q_L1=3.0, q_S1=0.0, T_k=50.0),
 "M1": dict(module="M1", N=2, a_list=[0.02, 0.02], m1_mode="M1-C2", s_dir=1),
 "C1": dict(module="C1", c1_stages=[{"cutFraction": 0.5, "cutPrice": 98.0, "reEntryPrice": 95.0,
                                     "reEntryQtyMode": "MATCH_CUT_QTY"}], s_dir=1),
 "C2": dict(module="C2", P_target=110.0, P_add=90.0, s_dir=1),
 "C3": dict(module="C3", c3={"Q_core": 10.0, "P_avg": 100.0, "R_res": -50.0, "s_core": 1,
                             "hedge_qty": 5.0, "hedge_side": -1, "P_in": 100.0, "P_out": 95.0,
                             "P_curr": 100.0, "P_target": 100.0, "theta": 0.5,
                             "f_hedge": 0.0005, "f_core_exit": 0.0005}),
}


def test_all_modules_real_api(kernel):
    n = 0
    for key, kw in FIX.items():
        env = run_module(kernel, mk(**kw))
        assert env["ok"], (key, env["error"])
        assert env["method"] == MODULES[key].method
        assert isinstance(env["raw"], dict) and len(env["raw"]) > 0
        assert env["kernel_digest"] == kernel.digest
        n += 1
    assert n == len(FIX) == 7
    print("test_adapter: %d/7 modules returned real engine dicts via their documented methods" % n)


def test_raw_keys_verbatim(kernel):
    cfg = mk(**FIX["M2"]); env = run_module(kernel, cfg)
    direct = kernel.Engine.solve_m2_oscillatory(kernel.build_state(cfg),
                                                P1=90.0, P2=100.0, T_k=50.0, s_core=1, dD0=40.0)
    assert set(env["raw"].keys()) == set(direct.keys())
    for key in direct:
        assert repr(env["raw"][key]) == repr(direct[key]), key
    print("test_adapter: all %d M2 raw keys/values identical to a direct engine call" % len(direct))


def test_deterministic_replay(kernel):
    cfg = mk(**FIX["M2"])
    a = run_module(kernel, cfg); b = run_module(kernel, mk(**FIX["M2"]))
    assert json.dumps(a["raw"], sort_keys=True, default=str) == json.dumps(b["raw"], sort_keys=True, default=str)
    print("test_adapter: identical inputs reproduce identical results (refresh/reopen safe)")


def test_input_change_propagates(kernel):
    a = run_module(kernel, mk(**FIX["M2"]))
    kw = dict(FIX["M2"]); kw["T_k"] = 60.0
    b = run_module(kernel, mk(**kw))
    assert a["raw"]["q_hedge_quantized"] != b["raw"]["q_hedge_quantized"]
    print("test_adapter: changing T_k changes downstream engine quantities")


def test_missing_required_is_validation(kernel):
    try:
        run_module(kernel, mk(module="M2", P1=90.0, P2=100.0))
        raise AssertionError("expected ValidationError")
    except ValidationError as e:
        assert e.field_name == "T_k"
    print("test_adapter: missing required T_k raises actionable ValidationError (not a zero)")


def test_shared_kernel_matches_fresh_kernel(kernel):
    """H-04 evidence: the session fixture is not a behavioural shortcut.

    A second, independently gated Kernel() must produce an identical raw dict
    for every module. This is the only test that loads an extra Kernel.
    """
    fresh = Kernel()
    assert fresh.digest == kernel.digest and fresh.nbytes == kernel.nbytes
    for key, kw in FIX.items():
        shared = run_module(kernel, mk(**kw))
        independent = run_module(fresh, mk(**kw))
        assert shared["ok"] == independent["ok"], key
        assert json.dumps(shared["raw"], sort_keys=True, default=str) == \
               json.dumps(independent["raw"], sort_keys=True, default=str), key
    print("test_adapter: shared session Kernel == fresh Kernel on all 7 modules")


def test_fixture_defaults_are_overridable():
    """H-01b: no default may collide with an explicit keyword."""
    assert mk().dD0 == 40.0
    assert mk(dD0=0.0).dD0 == 0.0
    assert mk(module="C3").module == "C3"
    print("test_adapter: mk() merges defaults without duplicate-keyword TypeError")


if __name__ == "__main__":
    _k = Kernel()
    test_all_modules_real_api(_k)
    test_raw_keys_verbatim(_k)
    test_deterministic_replay(_k)
    test_input_change_propagates(_k)
    test_missing_required_is_validation(_k)
    test_shared_kernel_matches_fresh_kernel(_k)
    test_fixture_defaults_are_overridable()
