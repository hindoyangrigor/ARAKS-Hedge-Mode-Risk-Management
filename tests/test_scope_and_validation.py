"""Scope flags, fail-closed validation, mechanical classification, export/import re-run.

CYCLE-1 HARNESS REPAIR
----------------------
H-01  mk() merged defaults: mk(T_k=100000.0) no longer raises TypeError.
H-03  None returns; counts are now asserted, not merely reported.
H-04  session-scoped `kernel` fixture replaces the module-global K_SHARED.
H-05  the ISOLATED branch is split into three honest tests:
        (a) a REAL engine candidate that must reach ok=True AND feasible=True
            and still ABSTAIN with ISOLATED_PATH_NOT_CERTIFIED;
        (b) the OLD over-allocated-wallet fixture, now asserted to be an
            ENGINE_VALIDATION rejection (its true behaviour) instead of being
            passed off as proof of the feasible-true override;
        (c) a clearly labelled SYNTHETIC contract test with a CROSS control.
H-06  no assertion is placed inside a branch that can silently skip; the
      large-target probe uses one total invariant, and the feasible=False /
      feasible-missing branches additionally have their own deterministic
      synthetic tests.

Nothing here weakens a check. If the real ISOLATED candidate does not reach
feasible=True on your machine, this suite FAILS and the branch must be recorded
UNVERIFIED -- do not relax the assertion to obtain green.
"""
import _ctx  # noqa: F401
import json

from adapter import Kernel, run_module, account_diagnostics
from input_models import (AccountConfig, ExchangeConfig, ScenarioConfig, ValidationError,
                          validate_tiers, validate_schedule)
from presentation import classify, scope_flags
from scenario_io import build_report, export_json, import_and_rerun

ACTIONS = ("ADD", "REDUCE", "HOLD", "CLOSE", "ABSTAIN")

_DEFAULTS = dict(dD0=40.0, module="M2", P1=90.0, P2=100.0, T_k=50.0)

ALWAYS_REQUIRED_CODES = (
    "STAGE1_SCOPED_DEPOSIT",
    "FULL_PATH_CAPITAL_NOT_CERTIFIED",
    "PARTIAL_SCOPE_SINGLE_SYMBOL",
    "NO_PRICE_FORECAST",
    "DEPOSIT_IS_NOT_PROFIT",
    "THEORETICAL_SIMULATION",
)


def mk(**kw):
    """H-01: build defaults, then override. Engine inputs are unchanged."""
    a = AccountConfig(P0=100.0, E_base=30.0, R_hist=-50.0, C_ext=40.0, L_max=500.0,
                      q_L=1.0, Pbar_L=100.0, ell_L=20.0, ell_S=20.0)
    fields = dict(_DEFAULTS)
    fields.update(kw)
    return ScenarioConfig(account=a,
                          exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05),
                          **fields)


def isolated_feasible_cfg():
    """REAL-engine ISOLATED candidate (not synthetic).

    Provenance: E_base=2000 / C_iso_L=500 / C_iso_S=500 with R_hist=0,
    C_ext=40, dD0=40 is the candidate that
    tests/test_ui_smoke.py::test_07_isolated_real_path_probe reported as
    ok=True, feasible=True, status=EXECUTABLE_AND_PATH_SAFE in the recorded
    baseline log. It is re-asserted here directly against adapter.run_module.
    BOTH legs are funded because M2 opens its hedge on the OPPOSITE leg; the
    old single-leg fixture could never fund that hedge.
    """
    return ScenarioConfig(
        module="M2", dD0=40.0, P1=90.0, P2=100.0, T_k=50.0, s_dir=1,
        account=AccountConfig(P0=100.0, E_base=2000.0, R_hist=0.0, C_ext=40.0, L_max=500.0,
                              q_L=1.0, q_S=0.0, Pbar_L=100.0, Pbar_S=0.0,
                              ell_L=20.0, ell_S=20.0, C_iso_L=500.0, C_iso_S=500.0),
        exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05,
                                q_min=0.001, delta_q=0.001, margin_mode="ISOLATED"))


def _mut(path, val):
    def f(c):
        obj = c
        parts = path.split(".")
        for p in parts[:-1]:
            obj = getattr(obj, p)
        setattr(obj, parts[-1], val)
    return f


# ---------------------------------------------------------------------------
# H-01 direct reproducer: fails with TypeError on the pre-repair file.
# ---------------------------------------------------------------------------
def test_fixture_default_merge_has_no_duplicate_keywords():
    for key, value in (("T_k", 100000.0), ("P1", 95.0), ("P2", 105.0),
                       ("dD0", 0.0), ("module", "FORWARD")):
        cfg = mk(**{key: value})
        assert getattr(cfg, key) == value, (key, getattr(cfg, key))
    cfg = mk()
    assert (cfg.dD0, cfg.module, cfg.P1, cfg.P2, cfg.T_k) == (40.0, "M2", 90.0, 100.0, 50.0)
    print("test_scope_and_validation: mk() overrides every default without duplicate keywords")


def test_fail_closed(kernel):
    cases = [("account.P0", 0.0), ("account.P0", float("nan")), ("account.P0", float("inf")),
             ("account.q_L", -1.0), ("account.ell_L", 0.0), ("exchange.delta_q", 0.0),
             ("exchange.q_min", -0.001), ("dD0", 999.0), ("P1", -5.0), ("T_k", float("nan")),
             ("instrument", ""), ("exchange.margin_mode", "WEIRD"), ("exchange.im_model", "NOPE")]
    n = 0
    for path, val in cases:
        c = mk(); _mut(path, val)(c)
        try:
            run_module(kernel, c)
            raise AssertionError("%s=%r was NOT rejected" % (path, val))
        except ValidationError as e:
            assert e.message and e.field_name
            n += 1
    assert n == len(cases) == 13
    print("test_scope_and_validation: %d invalid inputs fail closed with actionable messages" % n)


def test_tiers_and_schedule():
    n = 0
    for bad in ([], [(100.0, 0.01, 0.0)], [(200.0, 0.02, 0.0), (100.0, 0.01, 0.0)],
                [(float("inf"), 0.01, 0.0), (200.0, 0.02, 0.0)]):
        try:
            validate_tiers(bad)
            raise AssertionError("tiers %r accepted" % (bad,))
        except ValidationError:
            n += 1
    assert validate_tiers([(100.0, 0.01, 0.0), (float("inf"), 0.02, 5.0)]) is not None
    for bad in ([], [(0.001,)], [(0.001, 0.0)], [(float("nan"), 100.0)]):
        try:
            validate_schedule(bad)
            raise AssertionError("schedule %r accepted" % (bad,))
        except ValidationError:
            n += 1
    assert validate_schedule([(0.0001, 100.0), (-0.0002, 95.0)]) is not None
    assert n == 8
    print("test_scope_and_validation: %d malformed tier/schedule tables rejected; valid ones accepted" % n)


def test_scope_warnings_present_even_when_feasible(kernel):
    c = mk(); env = run_module(kernel, c)
    assert env["ok"] is True, env["error"]
    assert env["raw"]["feasible"] is True
    codes = {f["code"] for f in scope_flags(c, env)}
    for need in ALWAYS_REQUIRED_CODES:
        assert need in codes, need
    cl = mk(); cl.account.ell_S = 10.0
    assert "INDEPENDENT_LEVERAGE_IS_SIMULATION" in {f["code"] for f in scope_flags(cl, run_module(kernel, cl))}
    print("test_scope_and_validation: stage-1 deposit + full-path + single-symbol warnings shown at feasible=True")


# ---------------------------------------------------------------------------
# H-05(a): the genuine feasible-true ISOLATED override.
# ---------------------------------------------------------------------------
def test_isolated_real_feasible_true_still_abstains(kernel):
    cfg = isolated_feasible_cfg()
    env = run_module(kernel, cfg)
    assert env["ok"] is True, ("ISOLATED candidate rejected by the engine; branch UNVERIFIED",
                               env["error"])
    assert env["error"] is None
    raw = env["raw"]
    assert raw["feasible"] is True, (
        "ISOLATED candidate did not reach feasible=True (status=%r). "
        "Record the branch UNVERIFIED; do NOT relax this assertion." % raw.get("status"))
    assert raw["status"] == "EXECUTABLE_AND_PATH_SAFE"
    assert "ISOLATED_PATH_NOT_CERTIFIED" in {f["code"] for f in scope_flags(cfg, env)}
    cls = classify(cfg, env)
    assert cls["action"] == "ABSTAIN", cls
    assert "ISOLATED_PATH_NOT_CERTIFIED" in cls["reason"], cls
    # Proves the abstain is the certification override, not an input rejection.
    assert "feasible=True" in cls["reason"], cls
    print("test_scope_and_validation: REAL ISOLATED feasible=True (status=%s) -> ABSTAIN "
          "with ISOLATED_PATH_NOT_CERTIFIED" % raw["status"])


# ---------------------------------------------------------------------------
# H-05(b): the OLD fixture, asserted as what it actually is.
# ---------------------------------------------------------------------------
def test_isolated_overallocated_wallet_is_rejected(kernel):
    """wallet = E_base(30) + R_hist(-50) + dD0(40) = 20 < C_iso_L(500).

    This is an ENGINE_VALIDATION rejection. It is NOT evidence for the
    feasible-true override; that evidence lives in the test above.
    """
    cfg = mk()
    cfg.exchange.margin_mode = "ISOLATED"
    cfg.account.C_iso_L = 500.0
    env = run_module(kernel, cfg)
    assert env["ok"] is False, env
    assert env["error"]["kind"] == "ENGINE_VALIDATION", env["error"]
    assert "ISOLATED_COLLATERAL_EXCEEDS_WALLET" in env["error"]["message"], env["error"]
    assert "ISOLATED_PATH_NOT_CERTIFIED" in {f["code"] for f in scope_flags(cfg, env)}
    assert classify(cfg, env)["action"] == "ABSTAIN"
    print("test_scope_and_validation: over-allocated ISOLATED wallet is rejected as ENGINE_VALIDATION")


# ---------------------------------------------------------------------------
# H-05(c): labelled SYNTHETIC contract + differential control.
# ---------------------------------------------------------------------------
def test_isolated_override_contract_synthetic():
    """SYNTHETIC. Hand-built envelope; NOT a real solver path.

    Proves presentation.classify's ISOLATED override is load-bearing by
    comparing against a CROSS control on the SAME envelope. The control
    asserts only that the action CHANGES, not a specific label, so this test
    survives the pending cycle-2 gross-vs-net label repair. It certifies no
    real ISOLATED economics.
    """
    cfg = isolated_feasible_cfg()
    env = {"ok": True, "module": "M2", "method": "solve_m2_oscillatory", "error": None,
           "kernel_digest": "0" * 64,
           "raw": {"feasible": True, "status": "EXECUTABLE_AND_PATH_SAFE",
                   "q_hedge_quantized": 2.341, "dq_core_quantized": 2.713}}
    iso = classify(cfg, env)
    assert iso["action"] == "ABSTAIN", iso
    assert "ISOLATED_PATH_NOT_CERTIFIED" in iso["reason"], iso
    assert "ISOLATED_PATH_NOT_CERTIFIED" in {f["code"] for f in scope_flags(cfg, env)}
    cfg.exchange.margin_mode = "CROSS"
    cross = classify(cfg, env)
    assert cross["action"] != "ABSTAIN", ("SYNTHETIC CONTROL: override not load-bearing", cross)
    assert iso["action"] != cross["action"], (iso, cross)
    print("test_scope_and_validation: SYNTHETIC ISOLATED override load-bearing (iso=%s cross=%s)"
          % (iso["action"], cross["action"]))


def test_classification_mechanical(kernel):
    c = mk(); env = run_module(kernel, c)
    assert env["ok"] is True, env["error"]
    assert classify(c, env)["action"] in ACTIONS

    bad = mk(T_k=100000.0)                      # H-01: previously TypeError
    assert bad.T_k == 100000.0 and bad.P1 == 90.0 and bad.P2 == 100.0
    eb = run_module(kernel, bad)
    assert isinstance(eb, dict) and "ok" in eb
    action = classify(bad, eb)["action"]
    assert action in ACTIONS
    feas = (eb["raw"] or {}).get("feasible") if eb["ok"] else None
    # H-06: ONE total invariant, always evaluated. Never a silently skipped branch.
    assert (eb["ok"] and feas is True) or (action == "ABSTAIN"), (eb["ok"], feas, action)
    print("test_scope_and_validation: large-target probe ok=%r feasible=%r status=%r action=%s"
          % (eb["ok"], feas, (eb["raw"] or {}).get("status"), action))


def test_classification_false_and_missing_are_abstain():
    """Deterministic coverage of both non-true branches, independent of the engine."""
    c = mk()
    missing = {"ok": True, "module": "M2", "method": "solve_m2_oscillatory", "error": None,
               "raw": {"status": "ESTIMATE_ONLY"}}
    cls_missing = classify(c, missing)
    assert cls_missing["action"] == "ABSTAIN", cls_missing
    assert "feasible" in cls_missing["reason"]

    false_env = {"ok": True, "module": "M2", "method": "solve_m2_oscillatory", "error": None,
                 "raw": {"feasible": False, "status": "LEVERAGE_OR_CAPITAL_LIMITED"}}
    cls_false = classify(c, false_env)
    assert cls_false["action"] == "ABSTAIN", cls_false
    assert "feasible=False" in cls_false["reason"], cls_false

    err_env = {"ok": False, "module": "M2", "method": "solve_m2_oscillatory", "raw": None,
               "error": {"kind": "ENGINE_VALIDATION", "field": "engine", "message": "x"}}
    assert classify(c, err_env)["action"] == "ABSTAIN"
    print("test_scope_and_validation: missing feasible != false; both ABSTAIN; error ABSTAIN")


def test_export_import_reruns(kernel):
    c = mk(); env = run_module(kernel, c); d = account_diagnostics(kernel, c)
    rep = build_report(c, env, d, classify(c, env), scope_flags(c, env), kernel.digest)
    txt = export_json(rep)
    assert "api_key" not in txt.lower() and rep["kernel"]["sha256"] == kernel.digest
    doc = json.loads(txt)
    doc["engine_envelope"]["raw"]["feasible"] = False
    doc["engine_envelope"]["raw"]["q_hedge_quantized"] = 999.0
    c2, e2 = import_and_rerun(json.dumps(doc), kernel, run_module, account_diagnostics)
    assert e2["raw"]["feasible"] is True and e2["raw"]["q_hedge_quantized"] == env["raw"]["q_hedge_quantized"]
    try:
        import_and_rerun('{"schema_version":"bogus"}', kernel, run_module, account_diagnostics)
        raise AssertionError("bad schema accepted")
    except ValidationError:
        pass
    try:
        import_and_rerun('{"scenario":{"schema_version":"araks.offline.scenario/1","api_key":"x"}}',
                         kernel, run_module, account_diagnostics)
        raise AssertionError("secret accepted")
    except ValidationError:
        pass
    print("test_scope_and_validation: export has no secrets; import RE-RUNS engine and ignores tampered stored feasible")


if __name__ == "__main__":
    _k = Kernel()
    test_fixture_default_merge_has_no_duplicate_keywords()
    test_fail_closed(_k)
    test_tiers_and_schedule()
    test_scope_warnings_present_even_when_feasible(_k)
    test_isolated_real_feasible_true_still_abstains(_k)
    test_isolated_overallocated_wallet_is_rejected(_k)
    test_isolated_override_contract_synthetic()
    test_classification_mechanical(_k)
    test_classification_false_and_missing_are_abstain()
    test_export_import_reruns(_k)
