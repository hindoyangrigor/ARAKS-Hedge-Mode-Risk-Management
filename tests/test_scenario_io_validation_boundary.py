"""CYCLE-3A (R-03a/b) targeted regression: scenario_io import/config boundary.

Scope: scenario_io.py structural validation ONLY. The sealed CP20 engine is
read-only. No economics are re-derived; every real-engine assertion compares
literal engine output before and after a round-trip.

CYCLE-3B UPDATE (R-03c) — two functions updated, both directly concerning
non-finite JSON serialization:
  * test_tiers_open_ended_inf_cap_is_preserved: internal float('inf') assertions
    UNCHANGED; the export assertion requires strict JSON with the reserved
    reversible sentinel instead of a bare `Infinity` token.
  * test_R03c_infinity_token_still_nonstandard -> renamed
    test_R03c_export_has_no_bare_nonfinite_tokens and INVERTED.

CYCLE-3C UPDATE (R-03d) — exactly ONE further function inverted:
  * test_R03d_secret_values_still_not_scanned -> renamed
    test_R03d_secret_values_are_rejected and INVERTED. A fake credential-shaped
    VALUE must now be rejected with a field path and no echo.

All other 26 tests are unchanged, including the Cycle-3A fail-closed
exact_schedule two-value gate (a third stage index must still be REJECTED).

Collection-safe by construction: no import-time engine work, no sys.exit at
import, no mutation of sys.modules. Uses the gate-verified session `kernel`
fixture from tests/conftest.py. No pytest import, so standalone execution needs
only the stdlib plus the project.

Every negative test asserts BOTH the exception class AND a specific
ValidationError.field_name. No catch-all that always passes.

NO still-open defect characterization remains in this module. That is NOT a
security certification: the value policy has documented false negatives, and
R-04 / R-30 remain OPEN in app.py.

Standalone: python tests/test_scenario_io_validation_boundary.py -> exit 0 iff all pass.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from input_models import (SCHEMA_VERSION, ScenarioConfig, AccountConfig, ExchangeConfig,
                          ValidationError, scenario_to_dict)
from adapter import Kernel, run_module, account_diagnostics
from presentation import scope_flags, classify
import scenario_io as io

MARKUP_KEY = "<img src=x onerror=alert(1)>"

_JSON_STRING_RE = re.compile(r'"(?:[^"\\]|\\.)*"')

# Deliberately FAKE synthetic placeholder. Not a credential.
FAKE_SECRET_VALUE = "sk-live-THIS_IS_FAKE_NOT_A_REAL_TOKEN"


def _bare_nonfinite_tokens(text):
    stripped = _JSON_STRING_RE.sub('""', text)
    return [t for t in ("Infinity", "-Infinity", "NaN") if t in stripped]


def _reject_constant(token):
    raise AssertionError("non-standard JSON literal: %s" % token)


def base_cfg():
    return ScenarioConfig(
        module="M2",
        account=AccountConfig(P0=100, E_base=30, R_hist=-50, C_ext=40, L_max=500,
                              q_L=1, Pbar_L=100, ell_L=20, ell_S=20),
        exchange=ExchangeConfig(phi_taker=.0005, mu_L=.05, mu_S=.05),
        dD0=40, P1=90, P2=100, T_k=50, s_dir=1)


def base_dict():
    return scenario_to_dict(base_cfg().validated())


def bare_text():
    return io.export_json(base_dict())


def expect_validation(fn, field, label):
    """Assert ValidationError with an EXACT field_name. Never a silent pass."""
    try:
        fn()
    except ValidationError as exc:
        assert exc.field_name == field, (
            label, "wrong field_name", exc.field_name, "expected", field, exc.message)
        assert exc.message, (label, "empty message")
        return exc
    except Exception as exc:  # noqa: BLE001 - a raw leak IS the defect
        raise AssertionError("%s: leaked %s instead of ValidationError: %s"
                             % (label, type(exc).__name__, exc))
    raise AssertionError("%s: malformed input was ACCEPTED" % label)


def expect_prefix_validation(fn, prefix, label):
    try:
        fn()
    except ValidationError as exc:
        assert exc.field_name.startswith(prefix), (
            label, "field_name", exc.field_name, "expected prefix", prefix)
        return exc
    except Exception as exc:  # noqa: BLE001
        raise AssertionError("%s: leaked %s instead of ValidationError: %s"
                             % (label, type(exc).__name__, exc))
    raise AssertionError("%s: malformed input was ACCEPTED" % label)


def with_root(**kw):
    d = base_dict()
    d.update(kw)
    return d


def with_account(**kw):
    d = base_dict()
    d["account"].update(kw)
    return d


def with_exchange(**kw):
    d = base_dict()
    d["exchange"].update(kw)
    return d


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


# ---------------------------------------------------------------------------
# 1-4. Document root and schema identity.
# ---------------------------------------------------------------------------
def test_top_level_list_is_field_specific_validation_error(kernel):
    expect_validation(lambda: io.import_and_rerun("[]", kernel, run_module, account_diagnostics),
                      "root", "top-level []")
    print("test_scenario_io_validation_boundary: '[]' -> ValidationError('root'), no AttributeError")


def test_top_level_null_and_scalars_are_rejected(kernel):
    for text in ("null", "5", "3.5", '"a string"', "true", "false"):
        expect_validation(
            lambda t=text: io.import_and_rerun(t, kernel, run_module, account_diagnostics),
            "root", "top-level " + text)
    print("test_scenario_io_validation_boundary: null/number/string/bool roots all rejected")


def test_config_from_dict_requires_an_object():
    for bad in ([], None, "foo", 5, True, [["P0", 100.0]]):
        expect_validation(lambda b=bad: io.config_from_dict(b), "scenario",
                          "config_from_dict(%r)" % (bad,))
    print("test_scenario_io_validation_boundary: config_from_dict rejects every non-object root")


def test_missing_or_unsupported_schema_version():
    expect_validation(lambda: io.config_from_dict({}), "schema_version", "missing schema")
    expect_validation(lambda: io.config_from_dict({"schema_version": "bad/9"}),
                      "schema_version", "wrong schema")
    expect_validation(lambda: io.config_from_dict(with_root(schema_version=None)),
                      "schema_version", "null schema")
    print("test_scenario_io_validation_boundary: schema identity fails closed")


# ---------------------------------------------------------------------------
# 5-8. Unknown / mistyped keys must never become silent defaults.
# ---------------------------------------------------------------------------
def test_unknown_root_key_is_rejected_not_dropped():
    expect_validation(lambda: io.config_from_dict(with_root(bogus_root_input=1)),
                      "scenario.bogus_root_input", "unknown root key")
    print("test_scenario_io_validation_boundary: unknown root key rejected, not silently dropped")


def test_misspelled_scenario_field_does_not_become_default():
    d = base_dict()
    del d["T_k"]
    d["T_kk"] = 50.0
    exc = expect_validation(lambda: io.config_from_dict(d), "scenario.T_kk", "T_k typo")
    assert "T_kk" in exc.message, exc.message
    print("test_scenario_io_validation_boundary: 'T_kk' typo surfaces instead of defaulting T_k")


def test_unknown_nested_account_key_is_rejected():
    expect_validation(lambda: io.config_from_dict(with_account(bogus_unknown_input=1)),
                      "account.bogus_unknown_input", "unknown account key")
    expect_validation(lambda: io.config_from_dict(with_account(P00=100.0)),
                      "account.P00", "P0 typo")
    print("test_scenario_io_validation_boundary: unknown account key -> field-specific error")


def test_unknown_nested_exchange_key_is_rejected():
    expect_validation(lambda: io.config_from_dict(with_exchange(phi_takerr=0.0005)),
                      "exchange.phi_takerr", "phi_taker typo")
    print("test_scenario_io_validation_boundary: unknown exchange key -> field-specific error")


# ---------------------------------------------------------------------------
# 9-11. Container types, including the silent list-of-pairs coercion.
# ---------------------------------------------------------------------------
def test_account_wrong_container_types_including_pair_lists():
    for bad in ([], "foo", 5, None, True, [["P0", 100.0]], {"P0": 100.0, "nested": {"x": 1}}):
        if isinstance(bad, dict):
            expect_validation(lambda b=bad: io.config_from_dict(with_root(account=b)),
                              "account.nested", "account nested object value")
        else:
            expect_validation(lambda b=bad: io.config_from_dict(with_root(account=b)),
                              "account", "account=%r" % (bad,))
    print("test_scenario_io_validation_boundary: account [] / '' / 0 / null / pair-list all rejected")


def test_exchange_wrong_container_types_including_pair_lists():
    for bad in ([], "foo", 5, None, False, [["phi_taker", 0.0005]]):
        expect_validation(lambda b=bad: io.config_from_dict(with_root(exchange=b)),
                          "exchange", "exchange=%r" % (bad,))
    print("test_scenario_io_validation_boundary: exchange non-object and pair-list rejected")


def test_non_identifier_object_keys_are_rejected_without_echo():
    """R-04 non-widening: markup-shaped keys must NOT be echoed into the message."""
    for container in ("account", "exchange"):
        d = base_dict()
        d[container][MARKUP_KEY] = 1
        exc = expect_validation(lambda dd=d: io.config_from_dict(dd), container,
                                "markup key in " + container)
        blob = exc.field_name + "|" + exc.message + "|" + str(exc)
        assert "<img" not in blob, blob
        assert "onerror" not in blob, blob
        assert "alert(1)" not in blob, blob
    d = base_dict()
    d["account"][7] = 1
    exc = expect_validation(lambda: io.config_from_dict(d), "account", "non-string key")
    assert "7" not in exc.field_name, exc.field_name
    print("test_scenario_io_validation_boundary: non-identifier keys rejected WITHOUT echo")


# ---------------------------------------------------------------------------
# 12-13. Boolean / numeric-string type discipline.
# ---------------------------------------------------------------------------
def test_boolean_and_numeric_string_values_are_rejected():
    expect_validation(lambda: io.config_from_dict(with_account(P0=True)),
                      "account.P0", "P0 boolean")
    expect_validation(lambda: io.config_from_dict(with_account(P0="100")),
                      "account.P0", "P0 numeric string")
    expect_validation(lambda: io.config_from_dict(with_exchange(phi_taker="0.0005")),
                      "exchange.phi_taker", "phi_taker numeric string")
    expect_validation(lambda: io.config_from_dict(with_root(T_k="50")),
                      "T_k", "T_k numeric string")
    expect_validation(lambda: io.config_from_dict(with_root(s_dir=True)),
                      "s_dir", "s_dir boolean (True in (1,-1) used to pass)")
    expect_validation(lambda: io.config_from_dict(with_root(s_dir=1.0)),
                      "s_dir", "s_dir float")
    expect_validation(lambda: io.config_from_dict(with_root(instrument={"a": 1})),
                      "instrument", "instrument object (str() used to coerce it)")
    print("test_scenario_io_validation_boundary: booleans/numeric strings/objects rejected by type")


def test_bool_fields_require_real_json_booleans():
    expect_validation(lambda: io.config_from_dict(with_root(close_opposite_at_P1=1)),
                      "close_opposite_at_P1", "bool field given int")
    expect_validation(lambda: io.config_from_dict(with_root(require_accretive="yes")),
                      "require_accretive", "bool field given str")
    cfg = io.config_from_dict(with_root(close_opposite_at_P1=False, require_accretive=False))
    assert cfg.close_opposite_at_P1 is False and cfg.require_accretive is False
    print("test_scenario_io_validation_boundary: real JSON booleans still accepted")


# ---------------------------------------------------------------------------
# 14-17. tiers / exact_schedule shapes, with the inf convention preserved.
# ---------------------------------------------------------------------------
def test_tiers_malformed_shapes_are_rejected():
    bad_values = ("foo", 5, True, [None], [[]], [[1.0, 0.01]],
                  [[1.0, 0.01, 0.0, 9.0]], {"a": 1}, [["abc", 0.01, 0.0]],
                  [[None, 0.01, 0.0]], [[1.0, "x", 0.0]], [[1.0, 0.01, None]])
    for bad in bad_values:
        expect_prefix_validation(
            lambda b=bad: io.config_from_dict(with_exchange(tiers=b)),
            "exchange.tiers", "tiers=%r" % (bad,))
    print("test_scenario_io_validation_boundary: %d malformed tier shapes rejected" % len(bad_values))


def test_tiers_open_ended_inf_cap_is_preserved():
    """Internal inf convention MUST NOT be flattened.

    CYCLE-3B: the export assertion was updated from "emits bare Infinity" to
    "strict JSON with the reserved reversible sentinel". The internal inf
    assertions below are unchanged from Cycle 3A.
    """
    cfg = io.config_from_dict(with_exchange(
        tiers=[[5000.0, 0.01, 0.0], [float("inf"), 0.05, 675.0]]))
    assert cfg.exchange.tiers is not None
    assert len(cfg.exchange.tiers) == 2
    assert cfg.exchange.tiers[-1][0] == float("inf"), cfg.exchange.tiers
    assert cfg.exchange.tiers[0] == (5000.0, 0.01, 0.0)
    assert io.config_from_dict(with_exchange(tiers=None)).exchange.tiers is None
    text = io.export_json(scenario_to_dict(cfg))
    assert not _bare_nonfinite_tokens(text), "R-03c: bare non-finite literal still emitted"
    parsed = json.loads(text, parse_constant=_reject_constant)
    assert parsed["exchange"]["tiers"][-1][0] == {
        io.JSON_NONFINITE_KEY: io.JSON_POSITIVE_INFINITY}, parsed["exchange"]["tiers"]
    back = io.config_from_dict(parsed)
    assert back.exchange.tiers[-1][0] == float("inf")
    assert back.exchange.tiers == cfg.exchange.tiers
    print("test_scenario_io_validation_boundary: open-ended inf tier round-trips via strict JSON")


def test_exact_schedule_malformed_shapes_are_rejected():
    for bad in ("ab", 5, True, [None], [[0.001]], {"a": 1}, [["x", 100.0]],
                [[0.001, None]], [[0.001, "100"]]):
        expect_prefix_validation(
            lambda b=bad: io.config_from_dict(with_root(exact_schedule=b)),
            "exact_schedule", "exact_schedule=%r" % (bad,))
    print("test_scenario_io_validation_boundary: malformed funding schedules rejected")


def test_exact_schedule_pairs_preserved_and_extra_fields_rejected():
    # The frozen input_models.validate_schedule() consumes only two fields per
    # event. A third field would otherwise be silently lost. Fail closed here.
    pairs = [[0.0001, 100.0], [-0.0002, 95.0]]
    cfg = io.config_from_dict(with_root(exact_schedule=pairs))
    assert cfg.exact_schedule == [(0.0001, 100.0), (-0.0002, 95.0)]
    for bad in (
        [[0.0001, 100.0, 1], [0.0002, 95.0, 2]],
        [[0.0001, 100.0, 1.0]],
        [[0.0001, 100.0, 1, 5]],
    ):
        expect_validation(
            lambda b=bad: io.config_from_dict(with_root(exact_schedule=b)),
            "exact_schedule[1]", "unsupported additional schedule fields")
    assert io.config_from_dict(with_root(exact_schedule=None)).exact_schedule is None
    print("test_scenario_io_validation_boundary: two-field schedules preserved; "
          "unsupported stage indexes fail closed instead of being discarded")


# ---------------------------------------------------------------------------
# 18-19. Module-specific embedded structures.
# ---------------------------------------------------------------------------
def test_c1_stages_malformed_shapes_and_keys_are_rejected():
    good = {"cutFraction": 0.5, "cutPrice": 98.0, "reEntryPrice": 95.0}
    cases = [
        ("foo", "c1_stages"), (5, "c1_stages"), (True, "c1_stages"),
        ([None], "c1_stages[1]"), ([[]], "c1_stages[1]"),
        ([{"cutFraction": 0.5}], "c1_stages[1]"),
        ([{"cutFracton": 0.5, "cutPrice": 98.0, "reEntryPrice": 95.0}],
         "c1_stages[1].cutFracton"),
        ([dict(good, cutPrice="98")], "c1_stages[1].cutPrice"),
        ([dict(good, useMakerOnCut=1)], "c1_stages[1].useMakerOnCut"),
        ([dict(good, reEntryQtyMode=True)], "c1_stages[1].reEntryQtyMode"),
    ]
    for bad, field in cases:
        expect_validation(lambda b=bad: io.config_from_dict(with_root(c1_stages=b)),
                          field, "c1_stages=%r" % (bad,))
    cfg = io.config_from_dict(with_root(module="C1", c1_stages=[good]))
    assert cfg.c1_stages == [good]
    assert io.config_from_dict(base_dict()).c1_stages == []
    print("test_scenario_io_validation_boundary: C1 stage shapes/keys enforced; empty default kept")


def test_c3_malformed_shapes_and_keys_are_rejected():
    for bad in ("foo", 5, [], True, [["Q_core", 10.0]]):
        expect_validation(lambda b=bad: io.config_from_dict(with_root(c3=b)),
                          "c3", "c3=%r" % (bad,))
    expect_validation(lambda: io.config_from_dict(with_root(c3={"bogus_c3_key": 1})),
                      "c3.bogus_c3_key", "unknown c3 key")
    expect_validation(lambda: io.config_from_dict(with_root(c3={"s_core": True})),
                      "c3.s_core", "c3 boolean side")
    expect_validation(lambda: io.config_from_dict(with_root(c3={"Q_core": "10"})),
                      "c3.Q_core", "c3 numeric string")
    assert io.config_from_dict(base_dict()).c3 == {}
    cfg = io.config_from_dict(with_root(module="C3", c3=MODULE_FIXTURES["C3"]["c3"]))
    assert cfg.c3["Q_core"] == 10.0
    print("test_scenario_io_validation_boundary: C3 object shape/keys enforced; empty default kept")


# ---------------------------------------------------------------------------
# 20-21. Derived fields and WALLET re-derivation.
# ---------------------------------------------------------------------------
def test_derived_account_fields_are_ignored_not_authoritative():
    d = base_dict()
    d["account"]["wallet"] = 999999.0
    d["account"]["wallet_derivation"] = "FORGED DERIVATION"
    cfg = io.config_from_dict(d)
    assert cfg.account.E_base == 30.0, cfg.account.E_base
    assert cfg.account.wallet == -20.0, cfg.account.wallet
    assert "FORGED" not in (cfg.account.wallet_derivation or ""), cfg.account.wallet_derivation
    assert "Wallet = E_base + R_hist" in cfg.account.wallet_derivation
    print("test_scenario_io_validation_boundary: derived wallet/wallet_derivation never authoritative")


def test_wallet_mode_recomputes_e_base_from_stale_stored_value():
    wc = ScenarioConfig(
        module="M2",
        account=AccountConfig(P0=100, R_hist=-50, capital_input_mode="WALLET",
                              wallet_input=950, E_base=0, q_L=1, Pbar_L=100),
        P1=90, P2=100, T_k=50)
    wc.validated()
    d = scenario_to_dict(wc)
    d["account"]["E_base"] = 999999.0
    cfg = io.config_from_dict(d)
    assert cfg.account.E_base == 1000.0, cfg.account.E_base
    assert cfg.account.wallet == 950.0, cfg.account.wallet
    assert "E_base = Wallet - R_hist" in cfg.account.wallet_derivation
    print("test_scenario_io_validation_boundary: WALLET mode ignores stale stored E_base=999999")


# ---------------------------------------------------------------------------
# 22-25. Wrapper identity, real round-trips, tamper resistance.
# ---------------------------------------------------------------------------
def test_report_wrapper_shape_is_validated(kernel):
    valid = base_dict()
    expect_validation(lambda: io._scenario_from_document({"report_schema": io.REPORT_SCHEMA}),
                      "scenario", "wrapper without scenario")
    for bad in ([], None, "foo", 5):
        expect_validation(
            lambda b=bad: io._scenario_from_document({"scenario": b}),
            "scenario", "wrapper scenario=%r" % (bad,))
    expect_validation(
        lambda: io._scenario_from_document({"report_schema": "bogus/9", "scenario": valid}),
        "report_schema", "bad report_schema")
    expect_validation(
        lambda: io._scenario_from_document({"scenario": valid, "scenario_schema": "bad"}),
        "scenario_schema", "bad scenario_schema")
    expect_validation(
        lambda: io._scenario_from_document({"scenario": valid, "bogus_block": 1}),
        "root.bogus_block", "unknown wrapper block")
    expect_validation(
        lambda: io._scenario_from_document({"scenario": valid, "schema_version": SCHEMA_VERSION}),
        "scenario", "ambiguous dual identity")
    cfg = io._scenario_from_document({"report_schema": io.REPORT_SCHEMA, "scenario": valid})
    assert scenario_to_dict(cfg) == valid
    print("test_scenario_io_validation_boundary: wrapper identity validated; minimal wrapper accepted")


def test_bare_and_report_imports_reexecute_the_engine(kernel):
    cfg = base_cfg()
    real = run_module(kernel, cfg)
    assert real["ok"] and real["raw"]["feasible"] is True, real.get("error")
    rep = io.build_report(cfg, real, account_diagnostics(kernel, cfg),
                          classify(cfg, real), scope_flags(cfg, real), kernel.digest)
    for label, text in (("bare", bare_text()), ("report", io.export_json(rep))):
        back, env = io.import_and_rerun(text, kernel, run_module, account_diagnostics)
        assert env["ok"] is True, (label, env["error"])
        assert repr(env["raw"]) == repr(real["raw"]), label
        assert scenario_to_dict(back) == scenario_to_dict(cfg), label
    print("test_scenario_io_validation_boundary: bare + report imports re-run engine verbatim")


def test_all_seven_module_scenarios_roundtrip(kernel):
    for name, kw in MODULE_FIXTURES.items():
        cfg = ScenarioConfig(
            account=AccountConfig(P0=100.0, E_base=30.0, R_hist=-50.0, C_ext=40.0,
                                  L_max=500.0, q_L=1.0, Pbar_L=100.0,
                                  ell_L=20.0, ell_S=20.0),
            exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05),
            dD0=40.0, **kw)
        cfg.validated()
        first = run_module(kernel, cfg)
        assert first["ok"], (name, first["error"])
        text = io.export_json(scenario_to_dict(cfg))
        back, second = io.import_and_rerun(text, kernel, run_module, account_diagnostics)
        assert second["ok"], (name, second["error"])
        assert repr(second["raw"]) == repr(first["raw"]), name
        assert scenario_to_dict(back) == scenario_to_dict(cfg), name
    print("test_scenario_io_validation_boundary: all 7 module scenarios round-trip unchanged")


def test_tampered_stored_verdict_is_discarded(kernel):
    cfg = base_cfg()
    real = run_module(kernel, cfg)
    rep = io.build_report(cfg, real, account_diagnostics(kernel, cfg),
                          classify(cfg, real), scope_flags(cfg, real), kernel.digest)
    attack = json.loads(io.export_json(rep))
    attack["engine_envelope"]["raw"]["feasible"] = False
    attack["engine_envelope"]["raw"]["status"] = "ATTACKED"
    attack["engine_envelope"]["raw"]["q_hedge_quantized"] = 9999999
    attack["classification"] = {"action": "CLOSE", "reason": "INJECTED"}
    attack["certification"]["full_path_capital"] = "CERTIFIED_BY_ATTACKER"
    _, clean = io.import_and_rerun(json.dumps(attack), kernel, run_module, account_diagnostics)
    assert repr(clean["raw"]) == repr(real["raw"])
    assert clean["raw"]["feasible"] is True
    print("test_scenario_io_validation_boundary: tampered telemetry discarded, engine re-run")


# ---------------------------------------------------------------------------
# 26. Engine failures must NOT be relabelled as input errors.
# ---------------------------------------------------------------------------
def test_engine_exceptions_are_not_relabelled_as_input_errors(kernel):
    def boom(_kernel, _cfg):
        raise RuntimeError("simulated sealed-kernel failure")

    try:
        io.import_and_rerun(bare_text(), kernel, boom, account_diagnostics)
    except ValidationError as exc:
        raise AssertionError("engine failure was relabelled as an input error: %r" % (exc,))
    except RuntimeError as exc:
        assert "simulated sealed-kernel failure" in str(exc), str(exc)
    else:
        raise AssertionError("engine failure was swallowed")
    print("test_scenario_io_validation_boundary: RuntimeError propagates unchanged (no broad catch)")


# ---------------------------------------------------------------------------
# 27-28. R-03c and R-03d both REPAIRED (inverted, never deleted or xfailed).
# ---------------------------------------------------------------------------
def test_R03c_export_has_no_bare_nonfinite_tokens():
    """R-03c REPAIRED in Cycle 3B. Was: asserted bare Infinity was still emitted."""
    text = io.export_json({"maintenance_tiers": [[float("inf"), 0.01, 0.0]]})
    assert not _bare_nonfinite_tokens(text), "R-03c regression: bare non-finite literal emitted"
    parsed = json.loads(text, parse_constant=_reject_constant)
    assert parsed["maintenance_tiers"][0][0] == {
        io.JSON_NONFINITE_KEY: io.JSON_POSITIVE_INFINITY}, parsed
    print("test_scenario_io_validation_boundary: R-03c REPAIRED — strict JSON, reserved sentinel")


def test_R03d_secret_values_are_rejected():
    """R-03d REPAIRED in Cycle 3C. Was: asserted the fake secret was exported.

    The fixture is a deliberately FAKE synthetic placeholder, not a credential.
    """
    exc = expect_validation(lambda: io.export_json({"instrument": FAKE_SECRET_VALUE}),
                            "root.instrument", "fake secret-shaped value")
    blob = exc.field_name + "|" + exc.message + "|" + str(exc)
    assert FAKE_SECRET_VALUE not in blob, "detected value echoed into the error"
    assert "THIS_IS_FAKE" not in blob, "value substring echoed into the error"
    assert "NOT_A_REAL_TOKEN" not in blob, "value substring echoed into the error"
    print("test_scenario_io_validation_boundary: R-03d REPAIRED — value rejected, no echo")


# ---------------------------------------------------------------------------
# 29. Non-text payload types.
# ---------------------------------------------------------------------------
def test_non_text_json_payload_is_rejected(kernel):
    for bad in (None, 5, {"a": 1}, ["x"], True):
        expect_validation(
            lambda b=bad: io.import_and_rerun(b, kernel, run_module, account_diagnostics),
            "json", "payload=%r" % (bad,))
    print("test_scenario_io_validation_boundary: non-text payloads rejected with field 'json'")


_TESTS = (
    (test_top_level_list_is_field_specific_validation_error, True),
    (test_top_level_null_and_scalars_are_rejected, True),
    (test_config_from_dict_requires_an_object, False),
    (test_missing_or_unsupported_schema_version, False),
    (test_unknown_root_key_is_rejected_not_dropped, False),
    (test_misspelled_scenario_field_does_not_become_default, False),
    (test_unknown_nested_account_key_is_rejected, False),
    (test_unknown_nested_exchange_key_is_rejected, False),
    (test_account_wrong_container_types_including_pair_lists, False),
    (test_exchange_wrong_container_types_including_pair_lists, False),
    (test_non_identifier_object_keys_are_rejected_without_echo, False),
    (test_boolean_and_numeric_string_values_are_rejected, False),
    (test_bool_fields_require_real_json_booleans, False),
    (test_tiers_malformed_shapes_are_rejected, False),
    (test_tiers_open_ended_inf_cap_is_preserved, False),
    (test_exact_schedule_malformed_shapes_are_rejected, False),
    (test_exact_schedule_pairs_preserved_and_extra_fields_rejected, False),
    (test_c1_stages_malformed_shapes_and_keys_are_rejected, False),
    (test_c3_malformed_shapes_and_keys_are_rejected, False),
    (test_derived_account_fields_are_ignored_not_authoritative, False),
    (test_wallet_mode_recomputes_e_base_from_stale_stored_value, False),
    (test_report_wrapper_shape_is_validated, True),
    (test_bare_and_report_imports_reexecute_the_engine, True),
    (test_all_seven_module_scenarios_roundtrip, True),
    (test_tampered_stored_verdict_is_discarded, True),
    (test_engine_exceptions_are_not_relabelled_as_input_errors, True),
    (test_R03c_export_has_no_bare_nonfinite_tokens, False),
    (test_R03d_secret_values_are_rejected, False),
    (test_non_text_json_payload_is_rejected, True),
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
