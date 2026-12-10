"""CYCLE-3B (R-03c) targeted regression: strict JSON number serialization.

Scope: scenario_io.py external JSON contract ONLY. The sealed CP20 engine is
read-only. The internal float('inf') open-ended tier convention must survive
byte-for-byte in economics; only its EXTERNAL representation changes.

CYCLE-3C UPDATE (R-03d) — exactly ONE function inverted:
  * test_r03d_secret_values_still_not_scanned -> renamed
    test_r03d_secret_values_are_rejected and INVERTED.
All other 24 tests are unchanged, including the independent deep-recursion
boundary probe and the strict sentinel-placement gates.

Collection-safe: no import-time engine work, no sys.exit at import, no
sys.modules mutation. Uses the gate-verified session `kernel` fixture. No pytest
import, so standalone execution needs only the stdlib plus the project.

Every negative test asserts the exception class AND a specific field path.

NO still-open defect characterization remains in this module. That is NOT a
security certification: the value policy has documented false negatives, and
R-04 / R-30 remain OPEN in app.py.

Standalone: python tests/test_scenario_io_json_strictness.py -> exit 0 iff all pass.
"""
from __future__ import annotations

import json
import re
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from input_models import (SCHEMA_VERSION, ScenarioConfig, AccountConfig, ExchangeConfig,
                          ValidationError, scenario_to_dict)
from adapter import Kernel, run_module, account_diagnostics
from presentation import scope_flags, classify
import scenario_io as io

_JSON_STRING_RE = re.compile(r'"(?:[^"\\]|\\.)*"')
SENTINEL = {io.JSON_NONFINITE_KEY: io.JSON_POSITIVE_INFINITY}

# Deliberately FAKE synthetic placeholder. Not a credential.
FAKE_SECRET_VALUE = "sk-live-THIS_IS_FAKE_NOT_A_REAL_TOKEN"


def bare_tokens(text):
    """Bare literals only: blank out JSON string contents first.

    "+Infinity" lives inside a string, so a naive substring test is a false
    positive. This is the precise check.
    """
    stripped = _JSON_STRING_RE.sub('""', text)
    return [t for t in ("Infinity", "-Infinity", "NaN") if t in stripped]


def reject_constant(token):
    raise AssertionError("non-standard JSON literal: %s" % token)


def strict_loads(text):
    return json.loads(text, parse_constant=reject_constant)


def expect_validation(fn, field, label):
    try:
        fn()
    except ValidationError as exc:
        assert exc.field_name == field, (
            label, "wrong field_name", exc.field_name, "expected", field, exc.message)
        assert exc.message, (label, "empty message")
        return exc
    except Exception as exc:  # noqa: BLE001
        raise AssertionError("%s: leaked %s instead of ValidationError: %s"
                             % (label, type(exc).__name__, exc))
    raise AssertionError("%s: invalid payload was ACCEPTED" % label)


def tier_cfg():
    """Real config whose FINAL tier cap is the required internal float('inf').

    q_L=200 at P0=100 gives notional 20000, which lands in the open-ended top
    bracket, so the tier arithmetic actually exercises the inf cap.
    """
    return ScenarioConfig(
        module="M2", P1=90.0, P2=100.0, T_k=50.0, s_dir=1, dD0=0.0,
        account=AccountConfig(P0=100.0, E_base=1000.0, R_hist=0.0, C_ext=0.0,
                              L_max=500.0, q_L=200.0, Pbar_L=100.0,
                              ell_L=20.0, ell_S=20.0),
        exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05,
                                tiers=[(5000.0, 0.01, 0.0),
                                       (float("inf"), 0.05, 675.0)])).validated()


def base_dict():
    cfg = ScenarioConfig(
        module="M2", P1=90.0, P2=100.0, T_k=50.0, s_dir=1, dD0=40.0,
        account=AccountConfig(P0=100.0, E_base=30.0, R_hist=-50.0, C_ext=40.0,
                              L_max=500.0, q_L=1.0, Pbar_L=100.0,
                              ell_L=20.0, ell_S=20.0),
        exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05))
    return scenario_to_dict(cfg.validated())


def with_root(**kw):
    d = base_dict()
    d.update(kw)
    return d


def with_exchange(**kw):
    d = base_dict()
    d["exchange"].update(kw)
    return d


def sentinel_paths(node, path="root", acc=None):
    """Collect every reserved-sentinel path in a PARSED JSON document."""
    if acc is None:
        acc = []
    if isinstance(node, dict):
        if set(node.keys()) == {io.JSON_NONFINITE_KEY}:
            acc.append(path)
            return acc
        for k, v in node.items():
            sentinel_paths(v, "%s.%s" % (path, k), acc)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            sentinel_paths(v, "%s[%d]" % (path, i), acc)
    return acc


MODULE_FIXTURES = {
    "M2": dict(module="M2", P1=90.0, P2=100.0, T_k=50.0, s_dir=1),
    "FORWARD": dict(module="FORWARD", P1=110.0, T_k=50.0, mode="NETTED"),
    "INVERSE": dict(module="INVERSE", q_L1=3.0, q_S1=0.0, T_k=50.0),
    "M1": dict(module="M1", N=2, a_list=[0.02, 0.02], m1_mode="M1-C2", s_dir=1),
    "C1": dict(module="C1", c1_stages=[{"cutFraction": 0.5, "cutPrice": 98.0,
                                        "reEntryPrice": 95.0,
                                        "reEntryQtyMode": "MATCH_CUT_QTY"}], s_dir=1),
    "C2": dict(module="C2", P_target=110.0, P_add=90.0, s_dir=1),
    "C3": dict(module="C3", c3={"Q_core": 10.0, "P_avg": 100.0, "R_res": -50.0,
                                "s_core": 1, "hedge_qty": 5.0, "hedge_side": -1,
                                "P_in": 100.0, "P_out": 95.0, "P_curr": 100.0,
                                "P_target": 100.0, "theta": 0.5,
                                "f_hedge": 0.0005, "f_core_exit": 0.0005}),
}

# Deterministic LOSING hedge: pi_net = -1*1*(105-100) - 1*(100+105)*0.0005
#                                  = -5 - 0.1025 = -5.1025 <= 0
# D_target_0 = 10*(1*(100-100) + 100*0.0005) - (-50) = 50.5 > 0, so the
# pi_net <= 0 branch is reached and cycles_required == float('inf').
C3_LOSING = dict(MODULE_FIXTURES["C3"])
C3_LOSING["c3"] = dict(MODULE_FIXTURES["C3"]["c3"], hedge_qty=1.0, P_out=105.0)


def build(cfg, kernel):
    cfg.validated()
    env = run_module(kernel, cfg)
    assert env["ok"], env["error"]
    rep = io.build_report(cfg, env, account_diagnostics(kernel, cfg),
                          classify(cfg, env), scope_flags(cfg, env), kernel.digest)
    return env, rep


# ---------------------------------------------------------------------------
# 1-4. Positive: strict JSON, lossless inf, unchanged economics.
# ---------------------------------------------------------------------------
def test_red_payload_is_now_strict_json():
    text = io.export_json({"maintenance_tiers": [[float("inf"), 0.01, 0]]})
    assert not bare_tokens(text), text
    parsed = strict_loads(text)
    assert parsed["maintenance_tiers"][0][0] == SENTINEL, parsed
    print("test_scenario_io_json_strictness: RED payload now strict JSON with reserved sentinel")


def test_open_ended_tier_cap_round_trips_losslessly():
    cfg = tier_cfg()
    assert cfg.exchange.tiers[-1][0] == float("inf")
    text = io.export_json(scenario_to_dict(cfg))
    assert not bare_tokens(text), text
    parsed = strict_loads(text)
    assert parsed["exchange"]["tiers"][-1][0] == SENTINEL, parsed["exchange"]["tiers"]
    assert parsed["exchange"]["tiers"][0] == [5000.0, 0.01, 0.0]
    back = io.config_from_dict(parsed)
    assert back.exchange.tiers[-1][0] == float("inf"), back.exchange.tiers
    assert back.exchange.tiers == cfg.exchange.tiers
    assert scenario_to_dict(back) == scenario_to_dict(cfg)
    print("test_scenario_io_json_strictness: internal float('inf') tier cap restored exactly")


def test_tier_margin_arithmetic_identical_after_round_trip(kernel):
    cfg = tier_cfg()
    back = io.config_from_dict(strict_loads(io.export_json(scenario_to_dict(cfg))))
    st_before = kernel.build_state(cfg)
    st_after = kernel.build_state(back)
    for price in (25.0, 50.0, 100.0, 200.0, 1000.0):
        for is_long in (True, False):
            q = cfg.account.q_L if is_long else 1.0
            a = st_before.maint_margin_leg(q, price, is_long)
            b = st_after.maint_margin_leg(q, price, is_long)
            assert a == b, (price, is_long, a, b)
        assert st_before.required_im(P=price) == st_after.required_im(P=price)
    # Notional 200*1000 = 200000 is in the OPEN-ENDED bracket: 0.05*200000-675.
    mm, mu, ded = st_after.maint_margin_leg(200.0, 1000.0, True)
    assert abs(mm - (0.05 * 200000.0 - 675.0)) < 1e-9, (mm, mu, ded)
    assert mu == 0.05 and ded == 675.0
    print("test_scenario_io_json_strictness: tier margin arithmetic identical, top bracket exercised")


def test_full_report_with_open_ended_tiers_round_trips(kernel):
    cfg = tier_cfg()
    env, rep = build(cfg, kernel)
    text = io.export_json(rep)
    assert not bare_tokens(text), bare_tokens(text)
    parsed = strict_loads(text)
    assert parsed["scenario"]["exchange"]["tiers"][-1][0] == SENTINEL
    back, rerun = io.import_and_rerun(text, kernel, run_module, account_diagnostics)
    assert rerun["ok"] is True, rerun["error"]
    assert repr(rerun["raw"]) == repr(env["raw"])
    assert scenario_to_dict(back) == scenario_to_dict(cfg)
    assert back.exchange.tiers[-1][0] == float("inf")
    print("test_scenario_io_json_strictness: full tiered report strict + engine re-run verbatim")


# ---------------------------------------------------------------------------
# 5-9. Sentinel placement is strictly validated on import.
# ---------------------------------------------------------------------------
def test_sentinel_rejected_in_earlier_tier_cap():
    bad = [[SENTINEL, 0.01, 0.0], [float("inf"), 0.05, 675.0]]
    expect_validation(lambda: io.config_from_dict(with_exchange(tiers=bad)),
                      "exchange.tiers[1][0]", "sentinel in earlier tier cap")
    print("test_scenario_io_json_strictness: sentinel rejected in non-final tier cap")


def test_sentinel_rejected_in_tier_mu_or_deduction():
    for idx, field in ((1, "exchange.tiers[1][1]"), (2, "exchange.tiers[1][2]")):
        row = [float("inf"), 0.05, 675.0]
        row[idx] = SENTINEL
        expect_validation(lambda r=row: io.config_from_dict(with_exchange(tiers=[r])),
                          field, "sentinel in tier mu/deduction")
    print("test_scenario_io_json_strictness: sentinel rejected in tier mu and deduction")


def test_sentinel_rejected_in_numeric_scenario_fields():
    cases = [
        ({"P1": SENTINEL}, "P1"), ({"P2": SENTINEL}, "P2"), ({"T_k": SENTINEL}, "T_k"),
        ({"dD0": SENTINEL}, "dD0"), ({"Pi_target": SENTINEL}, "Pi_target"),
        ({"delta_adv": SENTINEL}, "delta_adv"), ({"q_L1": SENTINEL}, "q_L1"),
        ({"a_list": [SENTINEL, 0.02]}, "a_list[1]"),
        ({"exact_schedule": [[SENTINEL, 100.0]]}, "exact_schedule[1][0]"),
        ({"exact_schedule": [[0.0001, SENTINEL]]}, "exact_schedule[1][1]"),
        ({"c3": {"Q_core": SENTINEL}}, "c3.Q_core"),
        ({"c1_stages": [{"cutFraction": SENTINEL, "cutPrice": 98.0,
                         "reEntryPrice": 95.0}]}, "c1_stages[1].cutFraction"),
    ]
    for kw, field in cases:
        expect_validation(lambda k=kw: io.config_from_dict(with_root(**k)),
                          field, "sentinel at %s" % field)
    for name, field in (("P0", "account.P0"), ("q_L", "account.q_L"),
                        ("E_base", "account.E_base"), ("ell_L", "account.ell_L")):
        d = base_dict()
        d["account"][name] = SENTINEL
        expect_validation(lambda dd=d: io.config_from_dict(dd), field, "sentinel account." + name)
    for name in ("phi_taker", "phi_maker", "f_bar", "mu_L", "q_min", "delta_q"):
        expect_validation(lambda n=name: io.config_from_dict(with_exchange(**{n: SENTINEL})),
                          "exchange." + name, "sentinel exchange." + name)
    print("test_scenario_io_json_strictness: sentinel rejected in prices/qty/fees/funding/lists")


def test_sentinel_rejected_in_object_or_text_fields():
    expect_validation(lambda: io.config_from_dict(with_root(account=SENTINEL)),
                      "account.__araks_nonfinite__", "sentinel as account object")
    expect_validation(lambda: io.config_from_dict(with_root(exchange=SENTINEL)),
                      "exchange.__araks_nonfinite__", "sentinel as exchange object")
    expect_validation(lambda: io.config_from_dict(with_root(instrument=SENTINEL)),
                      "instrument", "sentinel as text field")
    expect_validation(lambda: io.config_from_dict(with_root(c3=SENTINEL)),
                      "c3.__araks_nonfinite__", "sentinel as c3 object")
    print("test_scenario_io_json_strictness: sentinel rejected in object/text positions")


def test_malformed_sentinel_objects_are_rejected():
    extra = {io.JSON_NONFINITE_KEY: io.JSON_POSITIVE_INFINITY, "extra": 1}
    expect_validation(lambda: io.config_from_dict(with_exchange(
        tiers=[[float("inf"), 0.05, extra]])), "exchange.tiers[1][2]", "sentinel extra key")
    for value in ("-Infinity", "NaN", "inf", "Infinity", 1, None, True):
        bad = {io.JSON_NONFINITE_KEY: value}
        expect_validation(lambda b=bad: io.config_from_dict(with_exchange(tiers=[[b, 0.05, 0.0]])),
                          "exchange.tiers[1][0]", "sentinel value %r" % (value,))
    nested = {io.JSON_NONFINITE_KEY: {io.JSON_NONFINITE_KEY: io.JSON_POSITIVE_INFINITY}}
    expect_validation(lambda: io.config_from_dict(with_exchange(tiers=[[nested, 0.05, 0.0]])),
                      "exchange.tiers[1][0]", "nested sentinel")
    print("test_scenario_io_json_strictness: malformed/unsupported sentinel objects rejected")


# ---------------------------------------------------------------------------
# 10-16. Strict parsing and fail-closed export.
# ---------------------------------------------------------------------------
def test_bare_nonfinite_literals_rejected_on_import(kernel):
    payloads = [
        '{"schema_version": "%s", "P1": Infinity}' % SCHEMA_VERSION,
        '{"schema_version": "%s", "P1": -Infinity}' % SCHEMA_VERSION,
        '{"schema_version": "%s", "P1": NaN}' % SCHEMA_VERSION,
        '{"scenario": {"schema_version": "%s", "T_k": Infinity}}' % SCHEMA_VERSION,
        '[Infinity]',
        'Infinity',
    ]
    for text in payloads:
        expect_validation(
            lambda t=text: io.import_and_rerun(t, kernel, run_module, account_diagnostics),
            "json", "bare literal in %s" % text[:48])
    print("test_scenario_io_json_strictness: bare Infinity/-Infinity/NaN literals rejected on import")


def test_export_rejects_nan_with_field_path():
    expect_validation(lambda: io.export_json({"a": {"b": [float("nan")]}}),
                      "root.a.b[0]", "nested NaN")
    expect_validation(lambda: io.export_json({"x": float("nan")}), "root.x", "top-level NaN")
    print("test_scenario_io_json_strictness: NaN rejected with exact field path")


def test_export_rejects_negative_infinity_with_field_path():
    expect_validation(lambda: io.export_json({"a": [float("-inf")]}),
                      "root.a[0]", "nested -inf")
    expect_validation(lambda: io.export_json({"maintenance_tiers": [[float("-inf"), 0.01, 0]]}),
                      "root.maintenance_tiers[0][0]", "-inf tier cap")
    print("test_scenario_io_json_strictness: -Infinity rejected with exact field path")


def test_export_rejects_non_serializable_types():
    class Opaque:
        pass

    for value in ({1, 2}, b"bytes", complex(1, 2), Decimal("1.5"), Opaque(), object()):
        expect_validation(lambda v=value: io.export_json({"x": v}),
                          "root.x", "non-serializable %s" % type(value).__name__)
    print("test_scenario_io_json_strictness: non-JSON-native types rejected, no default=str")


def test_export_rejects_non_string_object_keys():
    expect_validation(lambda: io.export_json({"a": {7: 1}}), "root.a", "int key")
    expect_validation(lambda: io.export_json({"a": {None: 1}}), "root.a", "None key")
    print("test_scenario_io_json_strictness: non-string object keys rejected")


def test_export_rejects_oversized_integer():
    expect_validation(lambda: io.export_json({"x": 10 ** 5000}), "json", "oversized int")
    print("test_scenario_io_json_strictness: oversized integer fails closed, not silently truncated")


def test_export_excessive_nesting_has_validation_boundary():
    """INDEPENDENT 3B boundary probe: secret scan must not leak RecursionError.

    The original 3B draft catches recursion in its serializer but scanned for
    secret keys *before* that try/except. Both list and dict shapes must fail
    with the documented ValidationError(json) contract, not a raw exception.
    """
    for shape in ("list", "dict"):
        deep = 1
        for _ in range(1600):
            deep = [deep] if shape == "list" else {"nest": deep}
        expect_validation(lambda val=deep: io.export_json({"nest": val}),
                          "json", "deeply nested " + shape)
    print("test_scenario_io_json_strictness: deep list/dict -> ValidationError(json)")


# ---------------------------------------------------------------------------
# 17-19. Real reports, real inf telemetry, tamper resistance.
# ---------------------------------------------------------------------------
def test_all_seven_module_reports_are_strict_json(kernel):
    discovered = {}
    for name, kw in MODULE_FIXTURES.items():
        cfg = ScenarioConfig(
            account=AccountConfig(P0=100.0, E_base=30.0, R_hist=-50.0, C_ext=40.0,
                                  L_max=500.0, q_L=1.0, Pbar_L=100.0,
                                  ell_L=20.0, ell_S=20.0),
            exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05),
            dD0=40.0, **kw)
        env, rep = build(cfg, kernel)
        text = io.export_json(rep)
        assert not bare_tokens(text), (name, bare_tokens(text))
        parsed = strict_loads(text)
        discovered[name] = sentinel_paths(parsed)
        back, rerun = io.import_and_rerun(text, kernel, run_module, account_diagnostics)
        assert rerun["ok"], (name, rerun["error"])
        assert repr(rerun["raw"]) == repr(env["raw"]), name
        assert scenario_to_dict(back) == scenario_to_dict(cfg), name
    print("test_scenario_io_json_strictness: 7 module reports strict; non-finite paths = %r"
          % discovered)


def test_c3_losing_hedge_infinity_telemetry_encoded_and_discarded(kernel):
    cfg = ScenarioConfig(
        account=AccountConfig(P0=100.0, E_base=30.0, R_hist=-50.0, C_ext=40.0,
                              L_max=500.0, q_L=1.0, Pbar_L=100.0,
                              ell_L=20.0, ell_S=20.0),
        exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05),
        dD0=40.0, **C3_LOSING)
    env, rep = build(cfg, kernel)
    raw = env["raw"]
    assert raw["pi_net"] < 0.0, raw["pi_net"]
    assert raw["cycles_required"] == float("inf"), raw["cycles_required"]
    assert raw["analytical_cycles_eta"] == float("inf")
    text = io.export_json(rep)
    assert not bare_tokens(text), bare_tokens(text)
    parsed = strict_loads(text)
    paths = sentinel_paths(parsed)
    assert "root.engine_envelope.raw.cycles_required" in paths, paths
    back, rerun = io.import_and_rerun(text, kernel, run_module, account_diagnostics)
    assert rerun["ok"], rerun["error"]
    assert rerun["raw"]["cycles_required"] == float("inf")
    assert repr(rerun["raw"]) == repr(raw)
    assert back.c3 == cfg.c3
    print("test_scenario_io_json_strictness: C3 inf telemetry encoded, discarded, recomputed; paths=%r"
          % paths)


def test_tampered_sentinel_telemetry_is_discarded(kernel):
    cfg = ScenarioConfig(
        module="M2", P1=90.0, P2=100.0, T_k=50.0, s_dir=1, dD0=40.0,
        account=AccountConfig(P0=100.0, E_base=30.0, R_hist=-50.0, C_ext=40.0,
                              L_max=500.0, q_L=1.0, Pbar_L=100.0,
                              ell_L=20.0, ell_S=20.0),
        exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05))
    env, rep = build(cfg, kernel)
    attack = strict_loads(io.export_json(rep))
    attack["engine_envelope"]["raw"]["feasible"] = False
    attack["engine_envelope"]["raw"]["q_hedge_quantized"] = SENTINEL
    attack["engine_envelope"]["raw"]["status"] = "ATTACKED"
    attack["classification"] = {"action": "CLOSE", "reason": "INJECTED"}
    _, clean = io.import_and_rerun(json.dumps(attack), kernel, run_module, account_diagnostics)
    assert repr(clean["raw"]) == repr(env["raw"])
    assert clean["raw"]["feasible"] is True
    assert clean["raw"]["q_hedge_quantized"] == env["raw"]["q_hedge_quantized"]
    print("test_scenario_io_json_strictness: sentinel injected into telemetry is discarded")


# ---------------------------------------------------------------------------
# 20-25. Preserved gates; R-03d now REPAIRED.
# ---------------------------------------------------------------------------
def test_wallet_and_derived_fields_still_work_with_tiers():
    cfg = ScenarioConfig(
        module="M2", P1=90.0, P2=100.0, T_k=50.0,
        account=AccountConfig(P0=100.0, R_hist=-50.0, capital_input_mode="WALLET",
                              wallet_input=950.0, E_base=0.0, q_L=1.0, Pbar_L=100.0),
        exchange=ExchangeConfig(tiers=[(5000.0, 0.01, 0.0),
                                       (float("inf"), 0.05, 675.0)]))
    cfg.validated()
    d = strict_loads(io.export_json(scenario_to_dict(cfg)))
    d["account"]["E_base"] = 999999.0
    d["account"]["wallet"] = 123456.0
    d["account"]["wallet_derivation"] = "FORGED"
    back = io.config_from_dict(d)
    assert back.account.E_base == 1000.0, back.account.E_base
    assert back.account.wallet == 950.0
    assert "FORGED" not in (back.account.wallet_derivation or "")
    assert back.exchange.tiers[-1][0] == float("inf")
    print("test_scenario_io_json_strictness: WALLET re-derivation + derived-field ignoring intact")


def test_exact_schedule_two_value_gate_intact():
    cfg = io.config_from_dict(with_root(exact_schedule=[[0.0001, 100.0], [-0.0002, 95.0]]))
    assert cfg.exact_schedule == [(0.0001, 100.0), (-0.0002, 95.0)]
    for bad in ([[0.0001, 100.0, 1]], [[0.0001, 100.0, 1.0]], [[0.0001, 100.0, 1, 5]]):
        expect_validation(lambda b=bad: io.config_from_dict(with_root(exact_schedule=b)),
                          "exact_schedule[1]", "3A two-value gate")
    print("test_scenario_io_json_strictness: Cycle-3A exact_schedule two-value gate preserved")


def test_r03d_secret_values_are_rejected():
    """R-03d REPAIRED in Cycle 3C. Was: asserted the fake secret was exported.

    The fixture is a deliberately FAKE synthetic placeholder, not a credential.
    The strict-JSON contract must be unaffected by the value-scanning change.
    """
    exc = expect_validation(lambda: io.export_json({"instrument": FAKE_SECRET_VALUE}),
                            "root.instrument", "fake secret-shaped value")
    blob = exc.field_name + "|" + exc.message + "|" + str(exc)
    assert FAKE_SECRET_VALUE not in blob, "detected value echoed into the error"
    assert "THIS_IS_FAKE" not in blob, "value substring echoed into the error"
    # A safe payload still exports strict JSON with no bare non-finite tokens.
    safe = io.export_json({"instrument": "SIM-LINEAR-PERP",
                           "maintenance_tiers": [[float("inf"), 0.01, 0.0]]})
    assert not bare_tokens(safe), safe
    assert strict_loads(safe)["maintenance_tiers"][0][0] == SENTINEL
    print("test_scenario_io_json_strictness: R-03d REPAIRED; strict-JSON contract unaffected")


def test_secret_like_keys_still_rejected(kernel):
    expect_validation(lambda: io.export_json({"nested": {"api_key": "dummy"}}),
                      "root.nested", "secret-like key on export")
    expect_validation(
        lambda: io.import_and_rerun('{"scenario": {"schema_version": "%s", "api_key": "x"}}'
                                    % SCHEMA_VERSION, kernel, run_module, account_diagnostics),
        "root.scenario", "secret-like key on import")
    print("test_scenario_io_json_strictness: secret-like KEY scanning unchanged")


def test_export_is_deterministic():
    cfg = tier_cfg()
    a = io.export_json(scenario_to_dict(cfg))
    b = io.export_json(scenario_to_dict(cfg))
    assert a == b, "export is not deterministic"
    assert a == json.dumps(json.loads(a), indent=2, sort_keys=True, allow_nan=False)
    print("test_scenario_io_json_strictness: export deterministic and key-sorted")


def test_objects_are_never_stringified():
    class Opaque:
        def __repr__(self):
            return "OPAQUE_REPR_LEAK"

    try:
        text = io.export_json({"x": Opaque()})
    except ValidationError:
        text = None
    assert text is None or "OPAQUE_REPR_LEAK" not in text, "default=str leakage"
    print("test_scenario_io_json_strictness: no repr/default=str leakage into exported JSON")


_TESTS = (
    (test_red_payload_is_now_strict_json, False),
    (test_open_ended_tier_cap_round_trips_losslessly, False),
    (test_tier_margin_arithmetic_identical_after_round_trip, True),
    (test_full_report_with_open_ended_tiers_round_trips, True),
    (test_sentinel_rejected_in_earlier_tier_cap, False),
    (test_sentinel_rejected_in_tier_mu_or_deduction, False),
    (test_sentinel_rejected_in_numeric_scenario_fields, False),
    (test_sentinel_rejected_in_object_or_text_fields, False),
    (test_malformed_sentinel_objects_are_rejected, False),
    (test_bare_nonfinite_literals_rejected_on_import, True),
    (test_export_rejects_nan_with_field_path, False),
    (test_export_rejects_negative_infinity_with_field_path, False),
    (test_export_rejects_non_serializable_types, False),
    (test_export_rejects_non_string_object_keys, False),
    (test_export_rejects_oversized_integer, False),
    (test_export_excessive_nesting_has_validation_boundary, False),
    (test_all_seven_module_reports_are_strict_json, True),
    (test_c3_losing_hedge_infinity_telemetry_encoded_and_discarded, True),
    (test_tampered_sentinel_telemetry_is_discarded, True),
    (test_wallet_and_derived_fields_still_work_with_tiers, False),
    (test_exact_schedule_two_value_gate_intact, False),
    (test_r03d_secret_values_are_rejected, False),
    (test_secret_like_keys_still_rejected, True),
    (test_export_is_deterministic, False),
    (test_objects_are_never_stringified, False),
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
