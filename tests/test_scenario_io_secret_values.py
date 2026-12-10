"""CYCLE-3C (R-03d) targeted regression: secret-like string VALUES.

Scope: scenario_io._scan_no_secrets value scanning ONLY, plus the import-side
recursion guard. The sealed CP20 engine is read-only; no economics are
re-derived. Every credential-shaped fixture in this file is a DELIBERATELY FAKE
synthetic placeholder. No real credential appears anywhere in this project.

Collection-safe: no import-time engine work, no sys.exit at import, no
sys.modules mutation. Uses the gate-verified session `kernel` fixture only where
a real engine run is required. No pytest import, so standalone execution needs
only the stdlib plus the project.

Every negative test asserts the exception class AND a specific field path, and
asserts that neither the value nor a distinctive substring is echoed.

This suite is NOT a claim of universal secret detection. The policy's documented
false negatives are pinned by test_documented_limitations_are_not_silently_claimed
so a green run can never be read as "exports are guaranteed credential-free".

Standalone: python tests/test_scenario_io_secret_values.py -> exit 0 iff all pass.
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

_JSON_STRING_RE = re.compile(r'"(?:[^"\\]|\\.)*"')
SENTINEL = {io.JSON_NONFINITE_KEY: io.JSON_POSITIVE_INFINITY}
MARKUP_KEY = "<img src=x onerror=alert(1)>"

# ---------------------------------------------------------------------------
# DELIBERATELY FAKE synthetic placeholders. None is a real credential.
# Each entry is (family_label, fake_value, distinctive_substring_must_not_leak).
# ---------------------------------------------------------------------------
FAKE_FIXTURES = (
    ("PROVIDER_SECRET_KEY", "sk-live-THIS_IS_FAKE_NOT_A_REAL_TOKEN", "THIS_IS_FAKE"),
    ("PROVIDER_SECRET_KEY", "sk-proj-FAKEfakeFAKEfakeFAKEfake0123456789", "FAKEfakeFAKE"),
    ("PROVIDER_SECRET_KEY", "sk-FAKEfakeFAKEfakeFAKEfake0123456789", "FAKEfakeFAKE"),
    ("PROVIDER_SECRET_KEY", "sk-ant-FAKEfakeFAKEfakeFAKEfake0123456789", "FAKEfakeFAKE"),
    ("PROVIDER_SECRET_KEY", "sk_live_FAKEfakeFAKEfake0123456789", "FAKEfakeFAKE"),
    ("PROVIDER_SECRET_KEY", "rk_test_FAKEfakeFAKEfake0123456789", "FAKEfakeFAKE"),
    ("PROVIDER_SECRET_KEY", "ghp_FAKEfakeFAKEfakeFAKEfake0123456789", "FAKEfakeFAKE"),
    ("PROVIDER_SECRET_KEY", "gho_FAKEfakeFAKEfakeFAKEfake0123456789", "FAKEfakeFAKE"),
    ("PROVIDER_SECRET_KEY", "github_pat_FAKEfakeFAKEfakeFAKEfake0123456789", "FAKEfakeFAKE"),
    ("PROVIDER_SECRET_KEY", "glpat-FAKEfakeFAKEfakeFAKE0123", "FAKEfakeFAKE"),
    ("PROVIDER_SECRET_KEY", "xoxb-FAKE-0000-FAKEfakeFAKE", "FAKEfakeFAKE"),
    ("PROVIDER_SECRET_KEY", "npm_FAKEfakeFAKEfakeFAKEfakeFAKEfake0123", "FAKEfakeFAKE"),
    ("PROVIDER_SECRET_KEY", "hf_FAKEfakeFAKEfakeFAKEfakeFAKEfake01", "FAKEfakeFAKE"),
    ("PROVIDER_SECRET_KEY", "pypi-FAKEfakeFAKEfakeFAKEfake0123456789", "FAKEfakeFAKE"),
    ("PROVIDER_SECRET_KEY", "AIzaFAKEfakeFAKEfakeFAKEfakeFAKEfake0123", "FAKEfakeFAKE"),
    ("PROVIDER_SECRET_KEY", "ya29.FAKEfakeFAKEfakeFAKEfake0123456789", "FAKEfakeFAKE"),
    ("PROVIDER_SECRET_KEY", "SG.FAKEfakeFAKEfakeFAKE01.FAKEfakeFAKEfakeFAKE02", "FAKEfakeFAKE"),
    ("CLOUD_ACCESS_KEY_ID", "AKIAFAKEFAKEFAKE0123", "FAKEFAKEFAKE"),
    ("CLOUD_ACCESS_KEY_ID", "ASIAFAKEFAKEFAKE0123", "FAKEFAKEFAKE"),
    ("CLOUD_ACCESS_KEY_ID", "AC" + "0123456789abcdef" * 2, "0123456789abcdef"),
    ("CLOUD_ACCESS_KEY_ID", "SK" + "fedcba9876543210" * 2, "fedcba9876543210"),
    ("BEARER_TOKEN", "Bearer FAKEfakeFAKEfakeFAKEfake0123456789", "FAKEfakeFAKE"),
    ("BEARER_TOKEN", "bearer FAKEfakeFAKEfakeFAKEfake0123456789", "FAKEfakeFAKE"),
    ("BEARER_TOKEN", "Authorization header: Bearer FAKEfakeFAKEfakeFAKE0123", "FAKEfakeFAKE"),
    ("JWT_COMPACT", "eyJFAKEfakeFAKE.eyJFAKEfakeFAKE.FAKEfakeFAKEsig", "FAKEfakeFAKE"),
    ("JWT_COMPACT",
     "eyJhbGciOiJGQUtFIiwidHlwIjoiRkFLRSJ9.eyJzdWIiOiJGQUtFIiwiZXhwIjoxfQ.FAKEsig",
     "eyJhbGciOiJGQUtFIg"),
    ("PRIVATE_KEY_BLOCK",
     "-----BEGIN RSA PRIVATE KEY-----\nFAKE\n-----END RSA PRIVATE KEY-----", "BEGIN RSA PRIVATE"),
    ("PRIVATE_KEY_BLOCK", "-----BEGIN OPENSSH PRIVATE KEY-----", "BEGIN OPENSSH PRIVATE"),
    ("PRIVATE_KEY_BLOCK", "-----BEGIN EC PRIVATE KEY-----", "BEGIN EC PRIVATE"),
    ("PRIVATE_KEY_BLOCK", "-----BEGIN PRIVATE KEY-----", "BEGIN PRIVATE KEY"),
    ("CREDENTIAL_URL", "postgres://araksuser:FAKEpassword01@db.example.invalid:5432/x",
     "FAKEpassword01"),
    ("CREDENTIAL_URL", "https://user:FAKEpassword01@api.example.invalid/v1", "FAKEpassword01"),
    ("CREDENTIAL_URL", "redis://u:FAKEpassword01@cache.example.invalid", "FAKEpassword01"),
    ("CREDENTIAL_ASSIGNMENT", "api_key=FAKEfake0123456789", "FAKEfake0123456789"),
    ("CREDENTIAL_ASSIGNMENT", "password=FAKEfake0123456789", "FAKEfake0123456789"),
    ("CREDENTIAL_ASSIGNMENT", 'client_secret="FAKEfake0123456789"', "FAKEfake0123456789"),
    ("CREDENTIAL_ASSIGNMENT", "ACCESS_TOKEN = FAKEfake0123456789", "FAKEfake0123456789"),
    ("CREDENTIAL_ASSIGNMENT", "passphrase=FAKEfake0123456789", "FAKEfake0123456789"),
)

PRIMARY_FAKE = "sk-live-THIS_IS_FAKE_NOT_A_REAL_TOKEN"

# ---------------------------------------------------------------------------
# LEGITIMATE strings that MUST NOT be rejected. These are the false-positive
# controls: real report content, symbols, statuses, prose and digests.
# ---------------------------------------------------------------------------
SAFE_LABELS = (
    "SIM-LINEAR-PERP", "BTCUSDT", "ETHUSDT", "SOLUSDT", "BTCUSDT-PERP", "ETH-USD-PERP",
    "SK-USD-PERP", "SK-SOME-VERY-LONG-LABEL-NAME", "TOKENUSDT", "SECRETUSDT",
    "PASSWORDUSDT", "KEYUSDT", "MY-PORTFOLIO-2026", "portfolio-A",
    "sk-USD-PERP", "ghp-USD-PERP", "AIza-USD-PERP", "xoxb-USD-PERP",
)

SAFE_SCHEMA_AND_STATUS = (
    "araks.offline.scenario/1", "araks.offline.report/1",
    "__araks_nonfinite__", "+Infinity",
    "CP20_M2_POST_REENTRY_CANDIDATE.py", "2026-11-17T12:34:56+00:00",
    "THEORETICAL_SIMULATION", "E_BASE", "WALLET", "GROSS", "MAX_LEG", "CROSS", "ISOLATED",
    "LINEAR", "NETTED", "SCALE_IN", "M1-A", "M1-B", "M1-C1", "M1-C2",
    "USD_NOTIONAL_MINIMAX", "UNIT_GROSS_MINIMAX", "PATH_PEAK_NOTIONAL_MINIMAX",
    "EQUAL_QUANTITIES", "PURE_HEDGE_FIRST", "MATCH_CUT_QTY", "MATCH_FREED_NOTIONAL",
    "MATCH_FREED_MARGIN", "CUSTOM_QTY", "L", "S", "M2", "M1", "C1", "C2", "C3",
    "FORWARD", "INVERSE",
    "solve_m2_oscillatory", "solve_forward", "solve_inverse_price", "solve_m1_cascade",
    "solve_repaired_concession_cascade", "solve_repaired_inverse_scale_in",
    "estimate_repaired_cycles_to_recovery",
    "EXECUTABLE_AND_PATH_SAFE", "ALREADY_ACHIEVED_OR_OVER_RECOVERED",
    "ALREADY_RECOVERED_PASSIVELY", "ALREADY_ACHIEVED", "MATHEMATICALLY_IMPOSSIBLE",
    "LEVERAGE_OR_CAPITAL_LIMITED", "SOLVENCY_SLACK_VIOLATION", "SOLVENCY_SLACK_VIOLATED",
    "LOSS_CEILING_VIOLATED", "ZERO_PRICE_FLOOR_VIOLATED", "NO_FINITE_RECOVERY_PRICE",
    "UNIQUE_PHYSICAL_SOLUTION", "ANY_POSITIVE_PRICE", "CAPITAL_CLAMPED_PARTIAL",
    "LIQUIDATED_BEFORE_ADD_PRICE", "LIQUIDATED_BEFORE_CUT_STAGE_1",
    "LIQUIDATED_BEFORE_REENTRY_STAGE_2", "EXECUTABLE_ACCRETIVE_CASCADE",
    "EXECUTABLE_NON_ACCRETIVE_CASCADE", "INFEASIBLE_OR_DILUTIVE_CASCADE",
    "INFEASIBLE_CASCADE_OR_LMAX_BREACH", "INITIAL_LOSS_EXCEEDS_LMAX", "NOTHING_TO_RECOVER",
    "MARK_BUDGET_ONLY_NOT_HARD_LOSS_CERTIFIED", "MARK_BUDGET_FEASIBLE_UNFLATTENED",
    "POST_QUANTIZATION_TARGET_UNREACHABLE", "POST_QUANTIZATION_MARGIN_OR_SOLVENCY_VIOLATION",
    "LOT_LATTICE_UNRESOLVABLE_OR_OFF_GRID", "LOT_LATTICE_UNRESOLVABLE_FLOAT64_MAGNITUDE",
    "INVALID_MODE_UNSUPPORTED", "INVALID_C3_INPUT_DOMAIN", "ESTIMATE_ONLY_NOT_EXECUTABLE",
    "C3_CYCLE_EXECUTED", "C3_HEDGE_LOSS_RECORDED", "LEDGER_RECONCILIATION_FAILURE",
    "CHRONOLOGICAL_PATH_LEDGER", "CP8-CHRONO-1", "NOT_MODELED_IN_C1", "NOT_MODELED_IN_C2",
    "NONE", "DOWNSIDE", "UPSIDE", "OPEN", "CLOSE", "CUT_MARK", "REENTRY_MARK",
    "TERMINAL_MARK", "PRE_FLATTEN_MARK", "PRE_ADD_MARK", "ATTEMPTED_CUT",
    "ATTEMPTED_REENTRY", "FUNDING", "MARK", "INVALID_STAGE_QUANTITIES",
    "M1_STAGE1_SUCCESS_FLATTEN_AT_P_WIN", "M1_FULL_N_STAGE_ADVERSE_FAILURE_PATH",
    "M2_STAGE1_FLATTEN_AT_P1_COUNTERFACTUAL", "M2_TWO_STAGE_PATH_EXIT_AT_P2",
    "M2_QUANTIZED_TWO_STAGE_PATH_EXIT_AT_P2", "C3_SINGLE_CYCLE_ACCOUNTING_ONLY",
    "NOT_CERTIFIED", "NO-GO", "CROSS_MODELED_ONLY", "ESTIMATE_ONLY",
    "ADD", "REDUCE", "HOLD", "ABSTAIN", "NO_ENGINE_RESULT", "FEASIBLE_MISSING",
    "FEASIBLE_FALSE", "ISOLATED_PATH_NOT_CERTIFIED", "MIXED_CHRONOLOGICAL_FLOWS",
    "M2_STAGED_GROSS_ADDITIONS", "NO_EXECUTABLE_DELTA", "ALL_LEGS_FLAT",
    "NO_EXECUTED_ORDERS", "NET_ZERO_ENDPOINT", "NET_POSITIVE", "NET_NEGATIVE",
    "STAGED_CONDITIONAL_ADDITIONS", "NEWLY_ADDED_LOTS_NOT_TARGET_TOTALS",
    "GROSS_EXECUTED_FLOWS_OVER_PATH", "q_hedge_quantized / dq_core_quantized",
    "orderVector.quantizedAdjustments[L_open,L_close]",
)

SAFE_PROSE = (
    "Wallet = E_base + R_hist = 30 + (-50)",
    "E_base = Wallet - R_hist = 950 - (-50) = 1000",
    "requiredAdditionalDepositFullPathCertified=False",
    "fullPlanDepositCertified=False",
    "Conditional modeled result for a user-typed path. Not a forecast, not advice, not exchange-executable.",
    "Manual offline model of ONE linear quote-margined instrument in Hedge Mode. No venue rules, no live data, no order routing.",
    "Conditional solvency of a user-typed price path does NOT predict that prices will travel it. No guaranteed recovery or profit.",
    "Injecting dD0 raises Equity but is capital, not trading PnL. C_ext is not collateral until deliberately injected (0 <= dD0 <= C_ext).",
    "Leverage changes INITIAL MARGIN only. It never multiplies the price PnL of a fixed position size.",
    "Unit marginal gain g_d <= 0 (price move does not cover execution + exit + funding friction).",
    "1:1 locked hedge or friction-dominated Net Long (Lambda_eff <= 0 with Q_net >= 0).",
    "Invalid ExchangeParams.im_model='NOPE': must be one of ['GROSS', 'MAX_LEG']; got 'NOPE'",
    "LOT_PRECISION_OUT_OF_SUPPORTED_DOMAIN (CP8-N06): delta_q and q_min must be >= 1e-12.",
    "tiers: row 1 must have exactly 3 values",
    "exact_schedule[1]: must have exactly 2 values (rate, price); stage indexes and additional fields are not supported by the current model",
    "P0: must be strictly positive",
    "instrument: required text field is empty",
    "n_f — number of funding prints: 'many' is not a number",
    "CLOSE 0.5 LONG @98", "OPEN 0.5 LONG @95",
    "CLOSE 0.5 SHORT @98", "OPEN 0.5 SHORT @102",
    "feasible=True (status=EXECUTABLE_AND_PATH_SAFE); net planned quantity change +5.054.",
    "the reserved '__araks_nonfinite__' sentinel is only supported for the final open-ended maintenance-tier cap",
    "unsupported field 'bogus_unknown_input'; allowed fields are ['C_ext', 'C_iso_L']",
    "object keys must be plain field-name strings (identifier-like); the offending key is not echoed because it may contain markup",
    "payload nesting is too deep to inspect safely",
    "not JSON-serializable (got Opaque); arbitrary objects are no longer stringified by default=str because that masks invalid structures",
    "the words token, secret, password, sk and key appear in this harmless explanatory sentence",
    "a secret must never be pasted here; password hygiene is documented in the README",
    "secret-shaped value rejected at this field (policy araks.secret-value-policy/1, family PROVIDER_SECRET_KEY).",
)

# Every sealed / accepted SHA-256 digest from the handoff manifests.
SAFE_DIGESTS = (
    "bdd7cfd9d828301cd9bf21a40524926e30d4a7760996ce902268e75501655476",
    "67400efaca85db111ca5e01c56f7651ecae2e44c6b643331bcb01dd50e46a999",
    "226da93e581d06ad5c51893ec840b9b7fdf97948fe2df6204fdffd5723096b00",
    "cbd04e2bcf318dd4d92321ba23f83d0e0e04f8ae5882a49c24ea4ef4bd4b453f",
    "f4d36aece9b00286f87c8a2590270143a93dcc685d0cdd119b5d46943ecf1f06",
    "399f0013a411f0361048005cabc86bca07b0e1b1f7481d9198608f8a89226b2e",
    "01691a7452e4da21eaf540849cc112dad0784f21c23df989514db626e37b8dfe",
    "d60001d497eb55550787a3ce23ec6f7ee33bfd1f8c16d7de5be0c75a1c25c954",
    "0af07b3cd7e5e2a546717d8ab394de9a3951b172b8dbdd535ad1186fc8ffeea9",
    "2305b5c2ec8e21fbf66d5ebeae93e53368d66e6e227a7a0c6284876e792a3aa1",
    "116c3bdb295421dee83cf8e34b70675eef898076345ac229f8f97e6de1088e16",
    "97828789bdafa208ba76c68ade61966f594b5d9f1536f8cdfe157bc359d850b2",
    "5e685bdb88b76fa6ecc0feeff8af8d7269cad50eb20d573972dee5fe1cca7801",
    "4cc7cd35b407cabdfdd078c54b1569e3b4d808d35e4108116044bada9fc6a0c1",
    "51397ab4b2e534f91865ae041c359aa9b8e7ae33ee505fa6128477e564366243",
    "50e1a1602b083d4dc6d83ffe5779094773c56d576095318fc5ca2a8255d9278c",
    "e6439422b638bce8c9a5b8dacda646fea1f00ee2ab5e77e54daca60ff3898e5f",
    "b09484c3edc9c113aae4b08dacbf39cbaf324f20ae03352285815b3a4db003df",
    "77dd9e6dd3194ba7869878eaec0cdffed433053acb2e3c9166b5ca2805fa5c48",
    "0c1b0c83a6b3487f4a1b7540f500e39afde04fb1d5ee4c5cae395e4d8d260263",
    "dc7453f2949ef9af6893dca18461c1882b825539c3b07927d357528650bed387",
    "f793f8688b9b7a66498e868e007cd33a0b4b42040057bc079505e12856947f53",
    "7c982276511c185cb6c902e319dad772061c8883be2808d0af6f869f563e441e",
    # Adversarial near-misses that START with the cloud-ID prefixes.
    "ac" + "0" * 62, "sk" + "0" * 62, "AC" + "0" * 62, "SK" + "0" * 62,
    "a" * 64, "0" * 64, "f" * 64, "deadbeef" * 8,
)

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


def bare_tokens(text):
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
            label, "wrong field_name", exc.field_name, "expected", field)
        assert exc.message, (label, "empty message")
        return exc
    except Exception as exc:  # noqa: BLE001
        raise AssertionError("%s: leaked %s instead of ValidationError: %s"
                             % (label, type(exc).__name__, exc))
    raise AssertionError("%s: invalid payload was ACCEPTED" % label)


def base_cfg():
    return ScenarioConfig(
        module="M2", P1=90.0, P2=100.0, T_k=50.0, s_dir=1, dD0=40.0,
        account=AccountConfig(P0=100.0, E_base=30.0, R_hist=-50.0, C_ext=40.0,
                              L_max=500.0, q_L=1.0, Pbar_L=100.0,
                              ell_L=20.0, ell_S=20.0),
        exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05))


def base_dict():
    return scenario_to_dict(base_cfg().validated())


def with_root(**kw):
    d = base_dict()
    d.update(kw)
    return d


def tier_cfg():
    return ScenarioConfig(
        module="M2", P1=90.0, P2=100.0, T_k=50.0, s_dir=1, dD0=0.0,
        account=AccountConfig(P0=100.0, E_base=1000.0, R_hist=0.0, C_ext=0.0,
                              L_max=500.0, q_L=200.0, Pbar_L=100.0,
                              ell_L=20.0, ell_S=20.0),
        exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05,
                                tiers=[(5000.0, 0.01, 0.0),
                                       (float("inf"), 0.05, 675.0)])).validated()


def build(cfg, kernel):
    cfg.validated()
    env = run_module(kernel, cfg)
    assert env["ok"], env["error"]
    rep = io.build_report(cfg, env, account_diagnostics(kernel, cfg),
                          classify(cfg, env), scope_flags(cfg, env), kernel.digest)
    return env, rep


def assert_no_echo(exc, fake_value, distinctive):
    """Neither the value nor a distinctive substring may appear anywhere."""
    blob = exc.field_name + "|" + exc.message + "|" + str(exc)
    assert fake_value not in blob, "detected value echoed into the error"
    assert distinctive not in blob, "value substring echoed into the error"


# ---------------------------------------------------------------------------
# 1-6. Every policy family rejects its fake fixtures.
# ---------------------------------------------------------------------------
def test_red_placeholder_is_now_rejected_on_export():
    exc = expect_validation(lambda: io.export_json({"instrument": PRIMARY_FAKE}),
                            "root.instrument", "historical R-03d placeholder")
    assert_no_echo(exc, PRIMARY_FAKE, "THIS_IS_FAKE")
    assert "secret-shaped value rejected" in exc.message, exc.message
    assert io.SECRET_VALUE_POLICY_VERSION in exc.message, exc.message
    print("test_scenario_io_secret_values: RED placeholder now rejected, no echo")


def test_provider_and_cloud_key_families_are_rejected():
    n = 0
    for family, fake, distinctive in FAKE_FIXTURES:
        if family not in ("PROVIDER_SECRET_KEY", "CLOUD_ACCESS_KEY_ID"):
            continue
        exc = expect_validation(lambda v=fake: io.export_json({"instrument": v}),
                                "root.instrument", family)
        assert family in exc.message, (family, exc.message)
        assert_no_echo(exc, fake, distinctive)
        n += 1
    assert n == 21, n
    print("test_scenario_io_secret_values: %d provider/cloud fake fixtures rejected" % n)


def test_bearer_and_jwt_are_rejected():
    n = 0
    for family, fake, distinctive in FAKE_FIXTURES:
        if family not in ("BEARER_TOKEN", "JWT_COMPACT"):
            continue
        exc = expect_validation(lambda v=fake: io.export_json({"notice": v}),
                                "root.notice", family)
        assert family in exc.message, (family, exc.message)
        assert_no_echo(exc, fake, distinctive)
        n += 1
    assert n == 5, n
    print("test_scenario_io_secret_values: %d bearer/JWT fake fixtures rejected" % n)


def test_private_key_blocks_are_rejected():
    n = 0
    for family, fake, distinctive in FAKE_FIXTURES:
        if family != "PRIVATE_KEY_BLOCK":
            continue
        exc = expect_validation(lambda v=fake: io.export_json({"notice": v}),
                                "root.notice", family)
        assert family in exc.message, (family, exc.message)
        assert_no_echo(exc, fake, distinctive)
        n += 1
    assert n == 4, n
    print("test_scenario_io_secret_values: %d PEM fake fixtures rejected" % n)


def test_credential_urls_are_rejected():
    n = 0
    for family, fake, distinctive in FAKE_FIXTURES:
        if family != "CREDENTIAL_URL":
            continue
        exc = expect_validation(lambda v=fake: io.export_json({"instrument": v}),
                                "root.instrument", family)
        assert family in exc.message, (family, exc.message)
        assert_no_echo(exc, fake, distinctive)
        n += 1
    assert n == 3, n
    print("test_scenario_io_secret_values: %d credential-URL fake fixtures rejected" % n)


def test_credential_assignments_are_rejected():
    n = 0
    for family, fake, distinctive in FAKE_FIXTURES:
        if family != "CREDENTIAL_ASSIGNMENT":
            continue
        exc = expect_validation(lambda v=fake: io.export_json({"notice": v}),
                                "root.notice", family)
        assert family in exc.message, (family, exc.message)
        assert_no_echo(exc, fake, distinctive)
        n += 1
    assert n == 5, n
    print("test_scenario_io_secret_values: %d assignment fake fixtures rejected" % n)


# ---------------------------------------------------------------------------
# 7-9. Nesting, no-echo across all families, and unsafe key paths.
# ---------------------------------------------------------------------------
def test_nested_dict_list_tuple_values_are_rejected():
    cases = (
        ({"a": {"b": PRIMARY_FAKE}}, "root.a.b"),
        ({"a": [0, PRIMARY_FAKE]}, "root.a[1]"),
        ({"a": (0, PRIMARY_FAKE)}, "root.a[1]"),
        ({"a": [[0, 1, PRIMARY_FAKE]]}, "root.a[0][2]"),
        ({"a": {"b": [{"c": PRIMARY_FAKE}]}}, "root.a.b[0].c"),
        ({"a": [{"b": (PRIMARY_FAKE,)}]}, "root.a[0].b[0]"),
    )
    for payload, field in cases:
        exc = expect_validation(lambda p=payload: io.export_json(p), field, "nested value")
        assert_no_echo(exc, PRIMARY_FAKE, "THIS_IS_FAKE")
    print("test_scenario_io_secret_values: nested dict/list/tuple values rejected with exact paths")


def test_rejection_never_echoes_value_or_substring():
    for family, fake, distinctive in FAKE_FIXTURES:
        exc = expect_validation(lambda v=fake: io.export_json({"instrument": v}),
                                "root.instrument", family)
        assert_no_echo(exc, fake, distinctive)
        # The family label is our own constant and is safe to emit.
        assert family in exc.message, (family, exc.message)
    assert len(FAKE_FIXTURES) == 38, len(FAKE_FIXTURES)
    print("test_scenario_io_secret_values: no echo across all %d fake fixtures" % len(FAKE_FIXTURES))


def test_unsafe_key_paths_are_sanitized_in_value_rejection():
    """R-04 non-widening: a markup-shaped ancestor key must not reach the error."""
    payload = {MARKUP_KEY: {"instrument": PRIMARY_FAKE}}
    try:
        io.export_json(payload)
    except ValidationError as e:
        exc = e
    assert exc is not None, "markup-keyed secret payload was accepted"
    field = exc.field_name
    for ch in ("<", ">", "=", '"', "'", " ", "(", ")"):
        assert ch not in field, (ch, field)
    blob = field + "|" + exc.message
    assert "<img" not in blob, blob
    assert_no_echo(exc, PRIMARY_FAKE, "THIS_IS_FAKE")
    # Non-string ancestor keys are also rendered markup-free.
    try:
        io.export_json({"a": {7: PRIMARY_FAKE}})
    except ValidationError as e2:
        for ch in ("<", ">", "=", '"', "'", " "):
            assert ch not in e2.field_name, (ch, e2.field_name)
        assert e2.field_name.startswith("root.a"), e2.field_name
        assert_no_echo(e2, PRIMARY_FAKE, "THIS_IS_FAKE")
    else:
        raise AssertionError("non-string-keyed secret payload was accepted")
    print("test_scenario_io_secret_values: unsafe ancestor key paths sanitized, no markup, no echo")


# ---------------------------------------------------------------------------
# 10-14. False-positive controls and preserved JSON contract.
# ---------------------------------------------------------------------------
def test_legitimate_instrument_and_portfolio_labels_accepted():
    for label in SAFE_LABELS:
        text = io.export_json({"instrument": label})
        assert json.loads(text)["instrument"] == label, label
    print("test_scenario_io_secret_values: %d legitimate labels accepted" % len(SAFE_LABELS))


def test_schema_status_and_prose_strings_accepted():
    for value in SAFE_SCHEMA_AND_STATUS + SAFE_PROSE:
        text = io.export_json({"notice": value})
        assert json.loads(text)["notice"] == value, value[:48]
    total = len(SAFE_SCHEMA_AND_STATUS) + len(SAFE_PROSE)
    print("test_scenario_io_secret_values: %d schema/status/prose strings accepted" % total)


def test_kernel_sha256_digests_accepted():
    for digest in SAFE_DIGESTS:
        text = io.export_json({"kernel": {"sha256": digest}})
        assert json.loads(text)["kernel"]["sha256"] == digest, digest[:16]
    print("test_scenario_io_secret_values: %d digests / near-misses accepted" % len(SAFE_DIGESTS))


def test_reserved_sentinel_string_and_object_accepted():
    text = io.export_json({"v": io.JSON_POSITIVE_INFINITY,
                           io.JSON_NONFINITE_KEY: io.JSON_POSITIVE_INFINITY})
    parsed = strict_loads(text)
    assert parsed["v"] == "+Infinity"
    assert parsed[io.JSON_NONFINITE_KEY] == "+Infinity"
    text2 = io.export_json({"maintenance_tiers": [[float("inf"), 0.01, 0.0]]})
    assert not bare_tokens(text2), text2
    assert strict_loads(text2)["maintenance_tiers"][0][0] == SENTINEL
    print("test_scenario_io_secret_values: reserved sentinel string/object/inf all accepted")


def test_positive_infinity_tier_roundtrip_still_works():
    cfg = tier_cfg()
    text = io.export_json(scenario_to_dict(cfg))
    assert not bare_tokens(text), text
    parsed = strict_loads(text)
    assert parsed["exchange"]["tiers"][-1][0] == SENTINEL
    back = io.config_from_dict(parsed)
    assert back.exchange.tiers[-1][0] == float("inf")
    assert back.exchange.tiers == cfg.exchange.tiers
    assert scenario_to_dict(back) == scenario_to_dict(cfg)
    print("test_scenario_io_secret_values: open-ended tier round-trip unaffected by value scanning")


# ---------------------------------------------------------------------------
# 15-18. Key policy, pre-dispatch import rejection, and the R-30 boundary.
# ---------------------------------------------------------------------------
def test_key_name_policy_unchanged_and_at_least_as_strict():
    for key in io.FORBIDDEN_KEYS:
        expect_validation(lambda k=key: io.export_json({"nested": {k: "x"}}),
                          "root.nested", "forbidden key " + key)
        expect_validation(lambda k=key: io.export_json({k: 1}),
                          "root", "top-level forbidden key " + key)
    # A forbidden key is caught even when its value is harmless.
    expect_validation(lambda: io.export_json({"a": {"my_api_key": "harmless"}}),
                      "root.a", "substring key match")
    print("test_scenario_io_secret_values: key-name policy unchanged and still substring-matching")


def test_import_rejects_secret_value_before_engine_call():
    calls = []

    def spy(_kernel, _cfg):
        calls.append(1)
        return {"ok": True, "module": "M2", "method": "spy", "raw": {}, "error": None,
                "kernel_digest": "0" * 64}

    # Positive control: a CLEAN bare scenario DOES reach the spy, proving the
    # plumbing works and that "not called" below is meaningful.
    io.import_and_rerun(io.export_json(base_dict()), None, spy, account_diagnostics)
    assert len(calls) == 1, calls
    calls.clear()

    bad_bare = base_dict()
    bad_bare["instrument"] = PRIMARY_FAKE
    exc = expect_validation(
        lambda: io.import_and_rerun(json.dumps(bad_bare), None, spy, account_diagnostics),
        "root.instrument", "bare scenario with secret value")
    assert_no_echo(exc, PRIMARY_FAKE, "THIS_IS_FAKE")
    assert calls == [], "engine was dispatched despite a secret-shaped value"

    bad_wrapper = {"report_schema": io.REPORT_SCHEMA, "scenario": bad_bare}
    exc2 = expect_validation(
        lambda: io.import_and_rerun(json.dumps(bad_wrapper), None, spy, account_diagnostics),
        "root.scenario.instrument", "report wrapper with secret value")
    assert_no_echo(exc2, PRIMARY_FAKE, "THIS_IS_FAKE")
    assert calls == [], "engine was dispatched despite a secret-shaped value"
    print("test_scenario_io_secret_values: import rejects before dispatch; clean control dispatched once")


def test_import_rejects_secret_in_wrapper_telemetry_before_engine_call():
    calls = []

    def spy(_kernel, _cfg):
        calls.append(1)
        return {"ok": True, "raw": {}}

    wrapper = {"report_schema": io.REPORT_SCHEMA, "scenario": base_dict(),
               "engine_envelope": {"raw": {"status": PRIMARY_FAKE}},
               "classification": {"action": "ADD", "reason": PRIMARY_FAKE}}
    exc = expect_validation(
        lambda: io.import_and_rerun(json.dumps(wrapper), None, spy, account_diagnostics),
        "root.engine_envelope.raw.status", "secret in discarded telemetry")
    assert_no_echo(exc, PRIMARY_FAKE, "THIS_IS_FAKE")
    assert calls == [], "engine dispatched despite secret-shaped telemetry"
    print("test_scenario_io_secret_values: discarded telemetry is still scanned before dispatch")


def test_build_report_rejects_secret_shaped_user_value():
    """Module-level contract. Documents the R-30 application gap.

    app.py tab E calls build_report/export_json WITHOUT a handler, so this
    rejection would surface as an unhandled exception in the running app.
    That handler is an app.py concern and is OUT OF SCOPE for Cycle 3C.
    """
    cfg = base_cfg()
    cfg.instrument = PRIMARY_FAKE
    cfg.validated()
    env = {"ok": True, "module": "M2", "method": "solve_m2_oscillatory", "raw": {},
           "error": None, "kernel_digest": "0" * 64}
    exc = expect_validation(
        lambda: io.build_report(cfg, env, {}, {"action": "ABSTAIN", "reason": "x"},
                                [], "0" * 64),
        "root.scenario.instrument", "build_report with secret-shaped instrument")
    assert_no_echo(exc, PRIMARY_FAKE, "THIS_IS_FAKE")
    print("test_scenario_io_secret_values: build_report fails closed (R-30 app handler still OPEN)")


# ---------------------------------------------------------------------------
# 19-20. Real engine: all seven reports and the two canonical anchors.
# ---------------------------------------------------------------------------
def test_all_seven_module_reports_still_export_and_import(kernel):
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
        strict_loads(text)
        back, rerun = io.import_and_rerun(text, kernel, run_module, account_diagnostics)
        assert rerun["ok"], (name, rerun["error"])
        assert repr(rerun["raw"]) == repr(env["raw"]), name
        assert scenario_to_dict(back) == scenario_to_dict(cfg), name
    print("test_scenario_io_secret_values: all 7 real module reports export/import unchanged")


def test_real_m2_and_c1_runs_unaffected(kernel):
    m2 = ScenarioConfig(
        module="M2", dD0=40.0, P1=90.0, P2=100.0, T_k=50.0, s_dir=1,
        account=AccountConfig(P0=100.0, E_base=30.0, R_hist=-50.0, C_ext=40.0,
                              L_max=500.0, q_L=1.0, Pbar_L=100.0,
                              ell_L=20.0, ell_S=20.0),
        exchange=ExchangeConfig(phi_taker=0.0005, mu_L=0.05, mu_S=0.05))
    env_m2, rep_m2 = build(m2, kernel)
    raw = env_m2["raw"]
    assert raw["feasible"] is True, raw.get("status")
    assert abs(float(raw["q_hedge_quantized"]) - 2.341) < 1e-9
    assert abs(float(raw["dq_core_quantized"]) - 2.713) < 1e-9
    strict_loads(io.export_json(rep_m2))

    c1 = ScenarioConfig(
        module="C1",
        account=AccountConfig(P0=100.0, E_base=1000.0, L_max=500.0,
                              q_L=1.0, Pbar_L=100.0, ell_L=10.0, ell_S=10.0),
        c1_stages=[{"cutFraction": 0.5, "cutPrice": 98.0, "reEntryPrice": 95.0}])
    env_c1, rep_c1 = build(c1, kernel)
    assert env_c1["raw"]["feasible"] is True
    ov = env_c1["raw"]["orderVector"]
    assert ov["adjustmentSemantics"] == "GROSS_EXECUTED_FLOWS_OVER_PATH"
    assert ov["quantizedAdjustments"] == (0.5, 0.5, 0.0, 0.0)
    strict_loads(io.export_json(rep_c1))
    cls = classify(c1, env_c1)
    assert cls["basis"] == "MIXED_CHRONOLOGICAL_FLOWS", cls
    print("test_scenario_io_secret_values: real M2 anchors and C1 chronology unaffected")


# ---------------------------------------------------------------------------
# 21-26. Preserved gates, recursion, propagation, immutability, limits.
# ---------------------------------------------------------------------------
def test_exact_schedule_two_value_gate_intact():
    cfg = io.config_from_dict(with_root(exact_schedule=[[0.0001, 100.0], [-0.0002, 95.0]]))
    assert cfg.exact_schedule == [(0.0001, 100.0), (-0.0002, 95.0)]
    for bad in ([[0.0001, 100.0, 1]], [[0.0001, 100.0, 1.0]], [[0.0001, 100.0, 1, 5]]):
        expect_validation(lambda b=bad: io.config_from_dict(with_root(exact_schedule=b)),
                          "exact_schedule[1]", "3A two-value gate")
    print("test_scenario_io_secret_values: Cycle-3A exact_schedule two-value gate preserved")


def test_strict_json_contract_intact():
    expect_validation(lambda: io.export_json({"x": float("nan")}), "root.x", "NaN")
    expect_validation(lambda: io.export_json({"x": float("-inf")}), "root.x", "-inf")
    expect_validation(lambda: io.export_json({"x": 10 ** 5000}), "json", "oversized int")
    expect_validation(lambda: io.export_json({"x": {1, 2}}), "root.x", "non-native type")
    expect_validation(lambda: io.export_json({"a": {7: 1}}), "root.a", "non-string key")
    expect_validation(
        lambda: io.config_from_dict(with_root(P1=SENTINEL)), "P1", "misplaced sentinel")
    print("test_scenario_io_secret_values: Cycle-3B strict-JSON contract intact")


def test_deep_nesting_still_validation_error_export_and_import():
    for shape in ("list", "dict"):
        deep = 1
        for _ in range(1600):
            deep = [deep] if shape == "list" else {"nest": deep}
        expect_validation(lambda v=deep: io.export_json({"nest": v}),
                          "json", "deep export " + shape)
    deep_text = '{"nest":' * 1600 + "1" + "}" * 1600

    def spy(_kernel, _cfg):
        raise AssertionError("engine must not be reached for an unparseable document")

    expect_validation(
        lambda: io.import_and_rerun(deep_text, None, spy, account_diagnostics),
        "json", "deep import text")
    print("test_scenario_io_secret_values: deep export AND import -> ValidationError(json)")


def test_engine_exceptions_still_propagate():
    def boom(_kernel, _cfg):
        raise RuntimeError("simulated sealed-kernel failure")

    try:
        io.import_and_rerun(io.export_json(base_dict()), None, boom, account_diagnostics)
    except ValidationError as exc:
        raise AssertionError("engine failure relabelled as input error: %r" % (exc,))
    except RuntimeError as exc:
        assert "simulated sealed-kernel failure" in str(exc), str(exc)
    else:
        raise AssertionError("engine failure was swallowed")
    print("test_scenario_io_secret_values: genuine engine failure propagates unchanged")


def test_scanner_does_not_mutate_payload():
    cfg = tier_cfg()
    payload = {"scenario": scenario_to_dict(cfg),
               "labels": list(SAFE_LABELS),
               "nested": {"tiers": [[float("inf"), 0.01, 0.0]]}}
    before = repr(payload)
    io.export_json(payload)
    assert repr(payload) == before, "export mutated the caller's payload"
    bad = {"instrument": PRIMARY_FAKE}
    before_bad = repr(bad)
    try:
        io.export_json(bad)
    except ValidationError:
        pass
    assert repr(bad) == before_bad, "rejected export mutated the caller's payload"
    print("test_scenario_io_secret_values: scanning and export leave payloads unmodified")


def test_documented_limitations_are_not_silently_claimed():
    """Pin the policy's FALSE NEGATIVES so green is never read as a guarantee.

    Every value below is a deliberately fake, unstructured or encoded string
    that the curated policy intentionally does NOT detect. If a future cycle
    broadens the policy, this test must be updated deliberately, not silently.
    """
    accepted = (
        "my-custom-secret-value-1234567890",
        "c2tGQUtFZmFrZUZBS0VmYWtlRkFLRWZha2UwMTIzNDU2Nzg5",
        "sk-short",
        "the words token secret password sk key in prose",
        "FAKEfakeFAKEfakeFAKEfakeFAKEfake01234567",
        "SK-USD-PERP",
    )
    for value in accepted:
        text = io.export_json({"instrument": value})
        assert json.loads(text)["instrument"] == value, value[:32]
    print("test_scenario_io_secret_values: %d documented false negatives still accepted "
          "(policy is NOT universal secret detection)" % len(accepted))


_TESTS = (
    (test_red_placeholder_is_now_rejected_on_export, False),
    (test_provider_and_cloud_key_families_are_rejected, False),
    (test_bearer_and_jwt_are_rejected, False),
    (test_private_key_blocks_are_rejected, False),
    (test_credential_urls_are_rejected, False),
    (test_credential_assignments_are_rejected, False),
    (test_nested_dict_list_tuple_values_are_rejected, False),
    (test_rejection_never_echoes_value_or_substring, False),
    (test_unsafe_key_paths_are_sanitized_in_value_rejection, False),
    (test_legitimate_instrument_and_portfolio_labels_accepted, False),
    (test_schema_status_and_prose_strings_accepted, False),
    (test_kernel_sha256_digests_accepted, False),
    (test_reserved_sentinel_string_and_object_accepted, False),
    (test_positive_infinity_tier_roundtrip_still_works, False),
    (test_key_name_policy_unchanged_and_at_least_as_strict, False),
    (test_import_rejects_secret_value_before_engine_call, False),
    (test_import_rejects_secret_in_wrapper_telemetry_before_engine_call, False),
    (test_build_report_rejects_secret_shaped_user_value, False),
    (test_all_seven_module_reports_still_export_and_import, True),
    (test_real_m2_and_c1_runs_unaffected, True),
    (test_exact_schedule_two_value_gate_intact, False),
    (test_strict_json_contract_intact, False),
    (test_deep_nesting_still_validation_error_export_and_import, False),
    (test_engine_exceptions_still_propagate, False),
    (test_scanner_does_not_mutate_payload, False),
    (test_documented_limitations_are_not_silently_claimed, False),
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
