"""Offline, local-only scenario export/import. Versioned, no secrets.

Import NEVER trusts a stored `feasible`: it rebuilds the config and RE-RUNS the engine.

CYCLE-3A (R-03a/b) — INPUT SCHEMA / EXCEPTION BOUNDARY
=====================================================
Scope of that revision: the malformed-JSON import and config-reconstruction
boundary ONLY. No economics, no fee/margin maths, no engine interaction rules.

CYCLE-3B (R-03c) — STRICT JSON NUMBER SERIALIZATION
===================================================
Scope of that revision: the external JSON number contract ONLY. The internal
economic convention float('inf') for the open-ended FINAL maintenance-tier cap
is PRESERVED unchanged.

CYCLE-3C (R-03d) — SECRET-LIKE STRING VALUES
============================================
Scope of this revision: value scanning inside _scan_no_secrets ONLY, plus one
narrow recursion guard on the import side. No economics, no schema change, no
serializer change, no application change.

Before: _scan_no_secrets inspected credential-looking KEY NAMES only. A
recognizable credential-shaped string under an innocent key (for example
instrument) was exported verbatim and imported without inspection.
After: string VALUES are matched against a small, curated, documented policy.

Policy contract (SECRET_VALUE_POLICY_VERSION)
---------------------------------------------
Seven families, all case-SENSITIVE except CREDENTIAL_ASSIGNMENT (and Bearer,
which accepts both capitalizations). Real provider prefixes are lowercase
(sk-, ghp_, glpat-, xoxb-, npm_, hf_, pypi-) or fixed-case (AIza, AKIA, AC/SK,
SG., eyJ, ya29.). Case sensitivity is deliberate: it avoids false positives on
uppercase instrument labels and on 64-hex kernel digests that begin ac/sk.

  PROVIDER_SECRET_KEY    recognized prefix + substantial body
  CLOUD_ACCESS_KEY_ID    AWS-style ID, or Twilio AC/SK + 32 lowercase hex
  BEARER_TOKEN           Bearer <20+ token chars>
  JWT_COMPACT            eyJ<seg>.<seg>.<seg>
  PRIVATE_KEY_BLOCK      -----BEGIN ... PRIVATE KEY-----
  CREDENTIAL_URL         scheme://user:password@
  CREDENTIAL_ASSIGNMENT  credential-name = <8+ non-space chars>

DELIBERATELY NOT REJECTED (false-positive controls, all regression-tested):
the bare words token / secret / password / sk / key; long alphanumerics as a
class; 64-hex SHA-256 kernel digests; instrument and portfolio labels such as
BTCUSDT, ETHUSDT, SOLUSDT, SIM-LINEAR-PERP, SK-USD-PERP; SCHEMA_VERSION;
REPORT_SCHEMA; every engine status code; descriptive warnings and scope prose;
account.wallet_derivation; the reserved "+Infinity" sentinel string and the
__araks_nonfinite__ key; and genuine numeric float('inf').

DELIBERATELY NOT PROTECTED AGAINST (documented false negatives):
arbitrary custom secrets with no recognizable structure; paraphrased or split
credentials; secrets base64/hex-encoded before entering the program; provider
bodies shorter than the thresholds; case-mutated prefixes; bare 40-char
AWS-style secrets (excluded because they are indistinguishable from ordinary
long alphanumerics); URL passwords containing a colon; unsigned JWTs with short
segments. THIS IS NOT UNIVERSAL SECRET DETECTION and must never be described
as a guarantee that exported reports are credential-free.

No-echo discipline
------------------
A rejection names a sanitized field path, the policy version and a family
label. It NEVER contains the detected value or any substring of it, and the
value is never printed, logged, exported or embedded in a report.

R-04 non-widening
-----------------
app.py still interpolates ValidationError.message into unsafe_allow_html
blocks (R-04, OPEN, out of scope). Because value-rejection paths are built from
dict keys, any character outside [A-Za-z0-9_.[]] is replaced by "?" before the
path is emitted, so a markup-shaped key cannot inject HTML through this new
message. The pre-existing secret-like KEY message is left byte-identical.

Recursion discipline
--------------------
_scan_no_secrets recurses. export_json already wrapped it (Cycle 3B). The
import side called it unwrapped, so a deeply nested parsed document could leak
a raw RecursionError. import_and_rerun now applies the same narrow guard and
raises ValidationError("json"), matching the documented boundary.

RECORDED APPLICATION GAP (R-30, out of scope here)
--------------------------------------------------
build_report and export_json now raise ValidationError when a user-typed field
contains a credential-shaped value. app.py tab E calls them WITHOUT a handler,
so such an input would surface as an unhandled exception in the Streamlit app.
This is correct fail-closed behaviour at the I/O boundary, but the missing
handler is an app.py concern and is deliberately NOT changed in this cycle.

External encoding contract carried forward from Cycle 3B (unchanged)
--------------------------------------------------------------------
Exported JSON contains NO bare `Infinity`, `-Infinity` or `NaN` numeric literal.
Positive infinity is encoded as a reserved single-key object:

    {"__araks_nonfinite__": "+Infinity"}

Why every +inf is encoded, not only the tier cap
------------------------------------------------
Read-only investigation of the sealed kernel showed that +inf is a LEGITIMATE,
MEANINGFUL engine answer in nested telemetry, not just in tiers:
  * C3 estimate_repaired_cycles_to_recovery, pi_net <= 0 branch:
    cycles_required / analytical_cycles_eta / unrepaired_theorem5_cycles /
    naive_source_c_cycles / feasibilityDiagnostics.cyclesRequired == inf
    ("this hedge never recovers").
  * solve_forward / _attach_four_blocks: ell_min, minRequiredLeverage,
    marginUtilizationRatio when post-fee equity <= 0.
  * zeta_lmax / zeta_liq / zeta_safe / survivableAdverseExcursionRatio when no
    adverse barrier exists in that direction.
  * solve_inverse_price: Q_short_min on a degenerate slope.
  * solve_m1_cascade: max_w / executable_max_w / quantized_flattened_loss with
    no executable ladder; stages[i].w_k_executable on an unreachable win price.
Failing closed on those would destroy real engine answers and break real
reports. They are therefore encoded losslessly. NaN and -inf have NO producer
in the sealed engine and are rejected everywhere with a field path.

Import restores inf ONLY for the one supported input field
---------------------------------------------------------
json.loads(..., parse_constant=...) rejects every bare non-finite literal in the
input TEXT. The reserved sentinel is decoded back to float('inf') ONLY at
exchange.tiers[last][0], with strict single-key / exact-value validation. A
sentinel in any other numeric position (prices, quantities, fees, funding,
a_list, exact_schedule, c3, earlier tier caps, tier mu/deduction) is a
field-specific ValidationError. Arbitrary strings such as 'inf' are never
accepted as numbers. Wrapper telemetry stays untrusted and unvalidated: a
sentinel there is DISCARDED, never restored, and the engine is always re-run.

default=str REMOVED (Cycle 3B, unchanged)
-----------------------------------------
Every report component is JSON-native. `default=str` was dead code that could
only mask an invalid structure by silently stringifying it. Non-native types,
non-string object keys, oversized integers and excessive nesting fail closed
as ValidationError. json.dumps(allow_nan=False) is kept as a hard backstop.

Separation of responsibilities (unchanged)
------------------------------------------
scenario_io   -> STRUCTURE: document shape, container types, key identity,
                 external JSON number representation, credential-shaped values.
input_models  -> VALUES/DOMAIN: ranges, finiteness, monotonic tiers, N vs a_list.
No domain rule is duplicated here.

Repairs carried forward from Cycle 3A (R-03a/b), unchanged
---------------------------------------------------------
* Top-level JSON must be an OBJECT; '[]' / 'null' / '5' / '"x"' / 'true' raise
  ValidationError("root"), never AttributeError.
* Report wrappers are distinguished from bare versioned scenarios; identity is
  validated; ambiguous dual-identity documents are rejected.
* account / exchange / c3 must be JSON objects; the old `dict(x or {})` idiom
  silently turned [] / 0 / "" / False into defaults and coerced a LIST OF PAIRS
  into an object. Both are type errors.
* tiers / exact_schedule / a_list / c1_stages must be JSON arrays with
  well-typed rows/cells before any tuple() conversion.
* UNKNOWN KEYS ARE REJECTED, not silently dropped.
* Booleans are not numbers; numeric strings are not accepted at the import
  boundary; s_dir=True no longer passes.
* exact_schedule events must have EXACTLY TWO values (rate, price). The frozen
  input_models.validate_schedule() keeps only (rate, price) and would silently
  DISCARD a third stage index, so unsupported arity fails closed here. This
  Cycle-3A tightening is preserved verbatim; permissive triple parsing is NOT
  reinstated.

Derived / legacy fields (limited, documented, never authoritative)
-----------------------------------------------------------------
IGNORED_DERIVED_ACCOUNT_KEYS = ("wallet", "wallet_derivation"). Both are
DISCARDED and never trusted; wallet_derivation is regenerated by
AccountConfig.validated(). wallet_input IS a real field and is preserved;
WALLET mode always recomputes E_base = wallet_input - R_hist.

Exception discipline
--------------------
There is NO try/except around run_module and NO `except Exception` or
`except BaseException` anywhere in this module. A genuine sealed-kernel failure
propagates unchanged and is never relabelled as an input error.

DELIBERATELY STILL OPEN (separate cycles)
-----------------------------------------
R-04:  unsafe HTML rendering of user-originated error text in app.py.
R-30:  app.py tab E has no handler around build_report / export_json.

RECORDED COMPATIBILITY BREAK (R-26, Cycle 3B)
---------------------------------------------
Reports exported BEFORE Cycle 3B that contain a bare `Infinity` literal can no
longer be imported: strict parse_constant rejects them. Reports without
non-finite values import unchanged. Re-export from the app to migrate. No
permissive fallback is provided, because it would defeat the repair.
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from input_models import (SCHEMA_VERSION, ScenarioConfig, AccountConfig, ExchangeConfig,
                          ValidationError, scenario_to_dict)

REPORT_SCHEMA = "araks.offline.report/1"
FORBIDDEN_KEYS = ("api_key","apikey","secret","password","token","private_key","passphrase")

# ===========================================================================
# CYCLE-3C SECRET-LIKE STRING VALUE POLICY
# ===========================================================================

SECRET_VALUE_POLICY_VERSION = "araks.secret-value-policy/1"

# Curated, low-false-positive families. Case-SENSITIVE except the last entry.
# Every quantifier is bounded or separated by a literal outside its charset,
# so no pattern exhibits catastrophic backtracking on hostile input.
SECRET_VALUE_PATTERNS = (
    ("PROVIDER_SECRET_KEY", re.compile(
        r"(?:"
        r"\bsk-(?:[A-Za-z0-9]{2,12}-)?[A-Za-z0-9_-]{20,}"
        r"|\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}"
        r"|\bgh[pousr]_[A-Za-z0-9]{20,}"
        r"|\bgithub_pat_[A-Za-z0-9_]{20,}"
        r"|\bglpat-[A-Za-z0-9_-]{20,}"
        r"|\bxox[baprs]-[A-Za-z0-9-]{10,}"
        r"|\bnpm_[A-Za-z0-9]{36}"
        r"|\bhf_[A-Za-z0-9]{30,}"
        r"|\bpypi-[A-Za-z0-9_-]{20,}"
        r"|\bAIza[A-Za-z0-9_-]{35}"
        r"|\bya29\.[A-Za-z0-9_-]{20,}"
        r"|\bSG\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}"
        r")")),
    ("CLOUD_ACCESS_KEY_ID", re.compile(
        r"\b(?:(?:AKIA|ASIA|AIDA|AROA|AGPA|ANPA|ANVA|APKA)[A-Z0-9]{16}"
        r"|(?:AC|SK)[0-9a-f]{32})\b")),
    ("BEARER_TOKEN", re.compile(r"\b[Bb]earer\s+[A-Za-z0-9._~+/=-]{20,}")),
    ("JWT_COMPACT", re.compile(
        r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]*")),
    ("PRIVATE_KEY_BLOCK", re.compile(r"-----BEGIN [A-Z ]{0,40}PRIVATE KEY-----")),
    ("CREDENTIAL_URL", re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s/:@]+:[^\s/:@]+@")),
    ("CREDENTIAL_ASSIGNMENT", re.compile(
        r"\b(?:api[_-]?key|apikey|access[_-]?token|auth[_-]?token|refresh[_-]?token"
        r"|client[_-]?secret|secret[_-]?key|private[_-]?key|password|passwd|passphrase)"
        r"\s*=\s*[\"']?[^\s\"']{8,}", re.IGNORECASE)),
)

# Field paths are built from dict keys. Anything outside this allowlist is
# neutralized before a path is emitted, so a markup-shaped key cannot inject
# HTML through the new value-rejection message (R-04 remains OPEN elsewhere).
_PATH_UNSAFE_RE = re.compile(r"[^A-Za-z0-9_.\[\]]+")


def _safe_field_path(path: str) -> str:
    """Return a markup-free field path. Normal identifier paths are unchanged."""
    return _PATH_UNSAFE_RE.sub("?", path)


def _secret_value_family(value: str):
    """Return the matched family label, or None. Never returns the value."""
    for family, pattern in SECRET_VALUE_PATTERNS:
        if pattern.search(value):
            return family
    return None


def _scan_no_secrets(obj, path="root"):
    """Reject credential-like KEY NAMES (unchanged) and credential-shaped VALUES.

    Key scanning, shape validation and value scanning are three distinct
    concerns. This function performs the first and the third; object shape and
    field identity are validated by the import-boundary machinery below.
    """
    if isinstance(obj, dict):
        for k, v in obj.items():
            if any(t in str(k).lower() for t in FORBIDDEN_KEYS):
                raise ValidationError(path, f"refusing to export/import secret-like key {k!r}")
            _scan_no_secrets(v, f"{path}.{k}")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            _scan_no_secrets(v, f"{path}[{i}]")
    elif isinstance(obj, str):
        family = _secret_value_family(obj)
        if family is not None:
            raise ValidationError(
                _safe_field_path(path),
                "secret-shaped value rejected at this field "
                f"(policy {SECRET_VALUE_POLICY_VERSION}, family {family}). "
                "The value is not echoed. Remove the credential from this field; "
                "this calculator never needs credentials.")


def build_report(cfg: ScenarioConfig, envelope: Dict[str,Any], diagnostics: Dict[str,Any],
                 classification: Dict[str,str], scope: list, kernel_digest: str) -> Dict[str,Any]:
    cfg.validated()
    payload = {
        "report_schema": REPORT_SCHEMA,
        "scenario_schema": SCHEMA_VERSION,
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "kernel": {"filename":"CP20_M2_POST_REENTRY_CANDIDATE.py","bytes":414360,"sha256":kernel_digest},
        "scope_flags": scope,
        "certification": {"offline_mvp": True, "production_live_trading": "NO-GO",
                          "full_path_capital": "NOT_CERTIFIED",
                          "isolated_path": "NOT_CERTIFIED" if cfg.exchange.margin_mode=="ISOLATED" else "CROSS_MODELED_ONLY"},
        "scenario": scenario_to_dict(cfg),
        "account_diagnostics": diagnostics,
        "engine_envelope": envelope,
        "classification": classification,
        "notice": "Conditional modeled result for a user-typed path. Not a forecast, not advice, not exchange-executable.",
    }
    _scan_no_secrets(payload)
    return payload


# ===========================================================================
# CYCLE-3B STRICT JSON NUMBER CONTRACT (unchanged by Cycle 3C)
# ===========================================================================

# Reserved external representation of positive infinity. Single key, one
# defined value. See the module docstring for the collision analysis.
JSON_NONFINITE_KEY = "__araks_nonfinite__"
JSON_POSITIVE_INFINITY = "+Infinity"

# Bare literals that must never appear in exported JSON and are never accepted
# by the strict import parser.
BARE_NONFINITE_LITERALS = ("Infinity", "-Infinity", "NaN")


def _nonfinite_sentinel() -> Dict[str, str]:
    """A fresh sentinel object (never a shared mutable singleton)."""
    return {JSON_NONFINITE_KEY: JSON_POSITIVE_INFINITY}


def _is_sentinel_shape(value: Any) -> bool:
    return isinstance(value, dict) and JSON_NONFINITE_KEY in value


def _reject_json_constant(token: str):
    """json.loads(parse_constant=...) hook: reject bare non-finite literals."""
    raise ValidationError(
        "json",
        f"non-standard JSON numeric literal {token!r} is not accepted; strict JSON has no "
        f"such literal. The only supported non-finite representation is the reserved "
        f"object {{{JSON_NONFINITE_KEY!r}: {JSON_POSITIVE_INFINITY!r}}} at the final "
        "open-ended maintenance-tier cap. Reports exported before Cycle 3B must be "
        "re-exported to migrate.")


def _to_strict_json(value: Any, path: str, nonfinite_paths: List[str]) -> Any:
    """Convert a payload into a strictly JSON-encodable structure.

    * +inf  -> reserved sentinel (path recorded for audit)
    * -inf  -> ValidationError(path)
    * NaN   -> ValidationError(path)
    * non-native type / non-string key -> ValidationError(path)
    No silent stringification, no rounding, no coercion.
    """
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if math.isnan(value):
            raise ValidationError(
                path, "NaN is not a supported value and has no strict JSON representation; "
                      "it is never produced by the sealed engine")
        if math.isinf(value):
            if value > 0.0:
                nonfinite_paths.append(path)
                return _nonfinite_sentinel()
            raise ValidationError(
                path, "negative infinity is not a supported value; only the open-ended "
                      "final maintenance-tier cap may be positive infinity")
        return value
    if isinstance(value, dict):
        out: Dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValidationError(
                    path, "JSON object keys must be strings; a non-string key would be "
                          "silently coerced by the default encoder")
            out[key] = _to_strict_json(item, f"{path}.{key}", nonfinite_paths)
        return out
    if isinstance(value, (list, tuple)):
        return [_to_strict_json(item, f"{path}[{i}]", nonfinite_paths)
                for i, item in enumerate(value)]
    raise ValidationError(
        path,
        f"not JSON-serializable (got {type(value).__name__}); arbitrary objects are no "
        "longer stringified by default=str because that masks invalid structures")


def export_json(payload: Dict[str,Any]) -> str:
    """Strict, standards-compliant JSON. No bare Infinity / -Infinity / NaN.

    allow_nan=False is a hard backstop: if any non-finite value ever escaped the
    walker, serialization fails closed rather than emitting a bare token.
    """
    # The scanner runs before the strict-JSON walker, so it needs its own
    # recursion boundary; otherwise a deeply nested payload leaks a raw
    # RecursionError before the later serialization guards can handle it.
    try:
        _scan_no_secrets(payload)
    except RecursionError:
        raise ValidationError("json", "payload nesting is too deep to inspect safely")
    nonfinite_paths: List[str] = []
    try:
        encodable = _to_strict_json(payload, "root", nonfinite_paths)
    except RecursionError:
        raise ValidationError("json", "payload nesting is too deep to serialize safely")
    try:
        return json.dumps(encodable, indent=2, sort_keys=True, allow_nan=False)
    except RecursionError:
        raise ValidationError("json", "payload nesting is too deep to serialize safely")
    except (TypeError, ValueError) as exc:
        # Covers e.g. integers beyond Python's int->str digit limit.
        raise ValidationError("json", f"payload is not strict-JSON serializable: {exc}")


# ===========================================================================
# CYCLE-3A STRUCTURAL VALIDATION MACHINERY (import boundary only)
# ===========================================================================

# Allowlists are DERIVED from the dataclasses so they cannot drift.
_ACCOUNT_FIELDS = frozenset(AccountConfig.__dataclass_fields__)
_EXCHANGE_FIELDS = frozenset(ExchangeConfig.__dataclass_fields__)
_SCENARIO_FIELDS = frozenset(ScenarioConfig.__dataclass_fields__)
_SCENARIO_REST_FIELDS = _SCENARIO_FIELDS - {"account", "exchange"}

# Limited, documented, non-authoritative derived/legacy keys.
IGNORED_DERIVED_ACCOUNT_KEYS = ("wallet", "wallet_derivation")

# A report wrapper's own identity keys. The telemetry blocks (kernel,
# engine_envelope, classification, ...) are allowed but NOT schema-validated:
# they are untrusted, discarded, and the engine is always re-run.
_REPORT_WRAPPER_FIELDS = frozenset({
    "report_schema", "scenario_schema", "generated_utc", "kernel", "scope_flags",
    "certification", "scenario", "account_diagnostics", "engine_envelope",
    "classification", "notice",
})

_ACCOUNT_STR_FIELDS = frozenset({"capital_input_mode"})
_ACCOUNT_NULLABLE_NUMERIC_FIELDS = frozenset({"wallet_input"})
_ACCOUNT_NUMERIC_FIELDS = (_ACCOUNT_FIELDS - _ACCOUNT_STR_FIELDS
                           - _ACCOUNT_NULLABLE_NUMERIC_FIELDS
                           - frozenset(IGNORED_DERIVED_ACCOUNT_KEYS))

_EXCHANGE_STR_FIELDS = frozenset({"im_model", "margin_mode", "contract_type"})
_EXCHANGE_NUMERIC_FIELDS = _EXCHANGE_FIELDS - _EXCHANGE_STR_FIELDS - frozenset({"tiers"})

_SCENARIO_STR_FIELDS = frozenset({"schema_version", "venue_mode", "instrument", "module",
                                  "mode", "m1_mode", "allocation_mode"})
_SCENARIO_NULLABLE_STR_FIELDS = frozenset({"standalone_leg"})
_SCENARIO_BOOL_FIELDS = frozenset({"close_opposite_at_P1", "require_accretive"})
_SCENARIO_SIDE_FIELDS = frozenset({"s_dir"})
_SCENARIO_NUMERIC_FIELDS = frozenset({"dD0", "P1", "P2", "T_k", "Pi_target", "delta_adv",
                                      "q_L1", "q_S1", "N", "T_rec0", "P_add", "P_target"})
_SCENARIO_OBJECT_FIELDS = frozenset({"account", "exchange", "c3"})
_SCENARIO_ARRAY_FIELDS = frozenset({"a_list"})
_SCENARIO_C1_FIELDS = frozenset({"c1_stages"})
_SCENARIO_SCHEDULE_FIELDS = frozenset({"exact_schedule"})

# C1 stage keys read by the sealed engine. A typo such as "cutFracton" used to
# escape as KeyError from inside the engine; it is now a boundary type error.
_C1_STAGE_REQUIRED = ("cutFraction", "cutPrice", "reEntryPrice")
_C1_STAGE_OPTIONAL = ("reEntryQtyMode", "useMakerOnCut", "useMakerOnReEntry", "customReEntryQty")
_C1_STAGE_FIELDS = frozenset(_C1_STAGE_REQUIRED) | frozenset(_C1_STAGE_OPTIONAL)
_C1_STAGE_NUMERIC = frozenset({"cutFraction", "cutPrice", "reEntryPrice", "customReEntryQty"})
_C1_STAGE_BOOL = frozenset({"useMakerOnCut", "useMakerOnReEntry"})
_C1_STAGE_STR = frozenset({"reEntryQtyMode"})


def _self_check_field_coverage() -> None:
    """Fail closed at import if the type tables ever stop covering the dataclass.

    This is a static programming-error guard, not runtime input validation. It
    performs no I/O, no engine work and no economics. If input_models gains a
    field, this raises loudly instead of silently mis-validating imports.
    """
    groups = (_SCENARIO_STR_FIELDS, _SCENARIO_NULLABLE_STR_FIELDS, _SCENARIO_BOOL_FIELDS,
              _SCENARIO_SIDE_FIELDS, _SCENARIO_NUMERIC_FIELDS, _SCENARIO_OBJECT_FIELDS,
              _SCENARIO_ARRAY_FIELDS, _SCENARIO_C1_FIELDS, _SCENARIO_SCHEDULE_FIELDS)
    covered = frozenset().union(*groups)
    if covered != _SCENARIO_FIELDS:
        raise RuntimeError(
            "scenario_io field-type tables are out of sync with ScenarioConfig: "
            "missing=%s unexpected=%s"
            % (sorted(_SCENARIO_FIELDS - covered), sorted(covered - _SCENARIO_FIELDS)))


_self_check_field_coverage()


def _validate_object_keys(obj: Dict[Any, Any], allowed: frozenset, path: str,
                          ignored: Tuple[str, ...] = ()) -> None:
    """Reject unsupported keys with a field-specific, markup-safe message.

    A key that is not a plain identifier is NEVER echoed (see R-04 note in the
    module docstring). Identifier-shaped keys are safe to echo because they
    cannot contain markup characters.
    """
    for key in obj:
        if not isinstance(key, str) or not key.isidentifier():
            raise ValidationError(
                path,
                "object keys must be plain field-name strings (identifier-like); "
                "the offending key is not echoed because it may contain markup")
        if key in ignored:
            continue
        if key not in allowed:
            raise ValidationError(
                f"{path}.{key}",
                f"unsupported field {key!r}; allowed fields are {sorted(allowed)}. "
                "Unknown keys are rejected instead of silently becoming defaults.")


def _require_object(value: Any, path: str) -> Dict[Any, Any]:
    if not isinstance(value, dict):
        raise ValidationError(
            path,
            f"must be a JSON object (got {type(value).__name__}); a list, string, "
            "number, boolean or null is not accepted here. Omit the key entirely "
            "to use defaults.")
    return value


def _require_array(value: Any, path: str) -> Any:
    if not isinstance(value, (list, tuple)):
        raise ValidationError(
            path, f"must be a JSON array (got {type(value).__name__})")
    return value


def _check_number(value: Any, path: str, nullable: bool = False) -> None:
    """Type/convertibility only. Ranges and finiteness stay in input_models.

    CYCLE-3B: a reserved non-finite sentinel reaching here is MISPLACED. The one
    supported location (final open-ended tier cap) is decoded before this call.
    """
    if _is_sentinel_shape(value):
        raise ValidationError(
            path,
            f"the reserved {JSON_NONFINITE_KEY!r} sentinel is only supported for the final "
            "open-ended maintenance-tier cap (exchange.tiers[last][0]); it is not a "
            "number here and is never restored at this field")
    if value is None:
        if nullable:
            return
        raise ValidationError(path, "required numeric value is missing (null)")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(
            path,
            f"must be a JSON number (got {type(value).__name__}); booleans and "
            "numeric strings are not accepted at the import boundary")
    try:
        float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        # input_models.validate_tiers() calls raw float(row[0]); guard it here
        # because that module is frozen for this cycle.
        raise ValidationError(path, f"not representable as a float: {exc}")


def _check_str(value: Any, path: str, nullable: bool = False) -> None:
    if value is None:
        if nullable:
            return
        raise ValidationError(path, "required text value is missing (null)")
    if not isinstance(value, str):
        raise ValidationError(
            path, f"must be a JSON string (got {type(value).__name__})")


def _check_bool(value: Any, path: str) -> None:
    if not isinstance(value, bool):
        raise ValidationError(
            path,
            f"must be a JSON boolean true/false (got {type(value).__name__}); "
            "0/1 and 'true'/'false' are not accepted at the import boundary")


def _check_side(value: Any, path: str) -> None:
    # `True in (1, -1)` is True in Python, so a boolean used to pass silently.
    if isinstance(value, bool) or not isinstance(value, int) or value not in (1, -1):
        raise ValidationError(path, "must be the JSON integer +1 (long core) or -1 (short core)")


def _decode_open_ended_tier_cap(cell: Any, path: str) -> Any:
    """Restore float('inf') from the reserved sentinel, with strict validation.

    Only called for cell 0 of the LAST tier row. A malformed or unsupported
    sentinel is a field-specific ValidationError, never a silent coercion.
    """
    if not _is_sentinel_shape(cell):
        return cell
    if set(cell.keys()) != {JSON_NONFINITE_KEY}:
        raise ValidationError(
            path, "the reserved non-finite sentinel must be a single-key object containing "
                  f"only {JSON_NONFINITE_KEY!r}")
    if cell[JSON_NONFINITE_KEY] != JSON_POSITIVE_INFINITY:
        raise ValidationError(
            path, "unsupported non-finite sentinel value; the only defined value is "
                  f"{JSON_POSITIVE_INFINITY!r}. NaN and negative infinity are never supported")
    return float("inf")


def _normalise_tiers(value: Any, path: str) -> Any:
    if value is None:
        return None
    _require_array(value, path)
    rows = []
    total = len(value)
    for i, row in enumerate(value, start=1):
        rpath = f"{path}[{i}]"
        _require_array(row, rpath)
        if len(row) != 3:
            raise ValidationError(
                rpath, "must have exactly 3 values (max_notional, mu, deduction); "
                       f"got {len(row)}")
        cells = list(row)
        if i == total:
            cells[0] = _decode_open_ended_tier_cap(cells[0], f"{rpath}[0]")
        for j, cell in enumerate(cells):
            _check_number(cell, f"{rpath}[{j}]")
        rows.append(tuple(cells))
    return rows


def _normalise_schedule(value: Any, path: str) -> Any:
    if value is None:
        return None
    _require_array(value, path)
    events = []
    for i, ev in enumerate(value, start=1):
        epath = f"{path}[{i}]"
        _require_array(ev, epath)
        # input_models.validate_schedule() retains ONLY (rate, price); accepting
        # a third stage index would silently discard it. Reject unsupported
        # fields at the import boundary rather than corrupt the user's intent.
        if len(ev) != 2:
            raise ValidationError(
                epath, "must have exactly 2 values (rate, price); stage indexes "
                       "and additional fields are not supported by the current model")
        for j, cell in enumerate(ev):
            _check_number(cell, f"{epath}[{j}]")
        events.append(tuple(ev))
    return events


def _normalise_a_list(value: Any, path: str) -> Any:
    _require_array(value, path)
    for i, item in enumerate(value, start=1):
        _check_number(item, f"{path}[{i}]")
    return list(value)


def _normalise_c1_stages(value: Any, path: str) -> Any:
    _require_array(value, path)
    out = []
    for i, row in enumerate(value, start=1):
        spath = f"{path}[{i}]"
        _require_object(row, spath)
        _validate_object_keys(row, _C1_STAGE_FIELDS, spath)
        missing = [k for k in _C1_STAGE_REQUIRED if k not in row]
        if missing:
            raise ValidationError(spath, f"missing required stage fields: {missing}")
        for key, item in row.items():
            kpath = f"{spath}.{key}"
            if key in _C1_STAGE_NUMERIC:
                _check_number(item, kpath)
            elif key in _C1_STAGE_BOOL:
                _check_bool(item, kpath)
            elif key in _C1_STAGE_STR:
                _check_str(item, kpath)
        out.append(dict(row))
    return out


def _normalise_c3(value: Any, path: str) -> Dict[str, Any]:
    _require_object(value, path)
    # Single source of truth for the required C3 key names. Imported lazily so
    # this module's import-time coupling is unchanged; adapter is hash-locked.
    from adapter import C3_REQUIRED
    allowed = frozenset(C3_REQUIRED) | frozenset({"Pi_target"})
    _validate_object_keys(value, allowed, path)
    for key, item in value.items():
        kpath = f"{path}.{key}"
        if key in ("s_core", "hedge_side"):
            _check_side(item, kpath)
        else:
            _check_number(item, kpath)
    return dict(value)


def _normalise_account(acc: Dict[str, Any]) -> Dict[str, Any]:
    _require_object(acc, "account")
    _validate_object_keys(acc, _ACCOUNT_FIELDS, "account",
                          ignored=IGNORED_DERIVED_ACCOUNT_KEYS)
    out = {k: v for k, v in acc.items() if k not in IGNORED_DERIVED_ACCOUNT_KEYS}
    for key, item in out.items():
        kpath = f"account.{key}"
        if key in _ACCOUNT_STR_FIELDS:
            _check_str(item, kpath)
        elif key in _ACCOUNT_NULLABLE_NUMERIC_FIELDS:
            _check_number(item, kpath, nullable=True)
        else:
            _check_number(item, kpath)
    return out


def _normalise_exchange(exc: Dict[str, Any]) -> Dict[str, Any]:
    _require_object(exc, "exchange")
    _validate_object_keys(exc, _EXCHANGE_FIELDS, "exchange")
    out = dict(exc)
    for key, item in out.items():
        if key == "tiers":
            continue
        kpath = f"exchange.{key}"
        if key in _EXCHANGE_STR_FIELDS:
            _check_str(item, kpath)
        else:
            _check_number(item, kpath)
    if "tiers" in out:
        out["tiers"] = _normalise_tiers(out["tiers"], "exchange.tiers")
    return out


def _scenario_from_document(doc: Dict[str, Any]) -> ScenarioConfig:
    """Distinguish a report wrapper from a bare versioned scenario."""
    has_scenario = "scenario" in doc
    has_report_schema = "report_schema" in doc
    if has_scenario or has_report_schema:
        if "schema_version" in doc:
            raise ValidationError(
                "scenario",
                "ambiguous document: a report wrapper must not also carry a bare "
                "scenario 'schema_version' at the top level")
        _validate_object_keys(doc, _REPORT_WRAPPER_FIELDS, "root")
        if has_report_schema and doc["report_schema"] != REPORT_SCHEMA:
            raise ValidationError("report_schema",
                                  f"unsupported report schema; expected {REPORT_SCHEMA}")
        if "scenario_schema" in doc and doc["scenario_schema"] != SCHEMA_VERSION:
            raise ValidationError("scenario_schema",
                                  f"unsupported scenario schema; expected {SCHEMA_VERSION}")
        if not has_scenario:
            raise ValidationError("scenario", "report wrapper is missing the 'scenario' object")
        _require_object(doc["scenario"], "scenario")
        return config_from_dict(doc["scenario"])
    return config_from_dict(doc)


def config_from_dict(d: Dict[str,Any]) -> ScenarioConfig:
    """Rebuild a ScenarioConfig from a bare versioned scenario object.

    Structural validation happens BEFORE any dataclass construction, so an
    unknown or mistyped key can never surface as a Python TypeError.
    """
    _require_object(d, "scenario")
    if d.get("schema_version") != SCHEMA_VERSION:
        raise ValidationError("schema_version", f"unsupported scenario schema {d.get('schema_version')!r}; expected {SCHEMA_VERSION}")
    _validate_object_keys(d, _SCENARIO_FIELDS, "scenario")

    acc = _normalise_account(d.get("account", {}))
    exc = _normalise_exchange(d.get("exchange", {}))

    rest: Dict[str, Any] = {}
    for key, item in d.items():
        if key in ("account", "exchange"):
            continue
        if key in _SCENARIO_OBJECT_FIELDS:
            rest[key] = _normalise_c3(item, key)
        elif key in _SCENARIO_C1_FIELDS:
            rest[key] = _normalise_c1_stages(item, key)
        elif key in _SCENARIO_SCHEDULE_FIELDS:
            rest[key] = _normalise_schedule(item, key)
        elif key in _SCENARIO_ARRAY_FIELDS:
            rest[key] = _normalise_a_list(item, key)
        elif key in _SCENARIO_STR_FIELDS:
            _check_str(item, key)
            rest[key] = item
        elif key in _SCENARIO_NULLABLE_STR_FIELDS:
            _check_str(item, key, nullable=True)
            rest[key] = item
        elif key in _SCENARIO_BOOL_FIELDS:
            _check_bool(item, key)
            rest[key] = item
        elif key in _SCENARIO_SIDE_FIELDS:
            _check_side(item, key)
            rest[key] = item
        else:
            _check_number(item, key, nullable=True)
            rest[key] = item

    cfg = ScenarioConfig(account=AccountConfig(**acc), exchange=ExchangeConfig(**exc), **rest)
    return cfg.validated()


def import_and_rerun(text: str, kernel, run_module, account_diagnostics) -> Tuple[ScenarioConfig, Dict[str,Any]]:
    """Validate schema, rebuild config, RE-RUN the engine. Stored feasible is discarded.

    CYCLE-3B: parse_constant rejects every bare non-finite JSON literal, so a
    non-standard document can never enter the system. The reserved sentinel is
    restored ONLY at the final open-ended tier cap by _normalise_tiers.

    CYCLE-3C: _scan_no_secrets now inspects string VALUES as well as key names,
    and runs BEFORE any dispatch, so a credential-shaped value can never reach
    run_module. It gets the same narrow recursion boundary as export_json.

    run_module is deliberately NOT wrapped: a genuine engine or sealed-kernel
    failure must propagate unchanged, never relabelled as an input error.
    """
    if not isinstance(text, (str, bytes, bytearray)):
        raise ValidationError("json", f"expected JSON text (got {type(text).__name__})")
    try:
        doc = json.loads(text, parse_constant=_reject_json_constant)
    except json.JSONDecodeError as e:
        raise ValidationError("json", f"invalid JSON: {e}")
    except UnicodeDecodeError as e:
        raise ValidationError("json", f"invalid UTF-8 in JSON payload: {e}")
    except RecursionError:
        raise ValidationError("json", "JSON nesting is too deep to parse safely")
    try:
        _scan_no_secrets(doc)
    except RecursionError:
        raise ValidationError("json", "payload nesting is too deep to inspect safely")
    if not isinstance(doc, dict):
        raise ValidationError(
            "root",
            f"top-level JSON value must be an object (got {type(doc).__name__}); "
            "a bare versioned scenario or a report wrapper is required")
    cfg = _scenario_from_document(doc)
    envelope = run_module(kernel, cfg)
    return cfg, envelope
