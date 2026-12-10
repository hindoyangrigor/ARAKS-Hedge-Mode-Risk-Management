"""Pytest bootstrap for the ARAKS offline calculator test-suite.

CYCLE-1 TEST-HARNESS REPAIR. This file changes no application module and no
byte of the sealed CP20 engine.

Fixes provided here
-------------------
H-02  `import _ctx` used to require PYTHONPATH=tests. Because tests/__init__.py
      exists, pytest's prepend import mode puts the PROJECT ROOT on sys.path,
      not tests/. This conftest puts both on sys.path before any test module is
      imported, so plain `python -m pytest ...` works from the project root.
H-04  One verified session-scoped Kernel instead of many Kernel() loads.
H-05  The sealed CP20 byte-count + SHA-256 gate is asserted before the first
      test and again after the last test. It fails closed; it never skips.

Why sharing one Kernel is safe
------------------------------
Kernel holds only immutable references (module, Engine class, frozen
AccountState / ExchangeParams dataclasses). build_state() constructs new
instances per call; every engine entry point is a classmethod that builds its
own local state and its own ChronologicalExecutionLedger. No engine class
attribute or module global is mutated by a solver call. Tests own their mutable
ScenarioConfig / AccountConfig objects. Equivalence is not merely asserted in
prose: tests/test_adapter.py::test_shared_kernel_matches_fresh_kernel compares
the shared fixture against a freshly loaded Kernel byte-for-byte on the raw
result dict.

Deliberately NOT done here
--------------------------
The script-style modules that execute engine calls and/or sys.exit() at import
time (test_presentation_recovery.py, test_scenario_io_recovery.py,
test_presentation_label_contract.py, test_app_mock_integration.py) are NOT
ignored, silenced, xfailed or deleted. Hiding the intentional presentation
reproducer would be a fake green. Cycle-1 acceptance therefore uses the
explicit file list; the bare-collection hazard is logged as remaining issue
R-06 for its own cycle.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
ROOT = TESTS_DIR.parent

for _p in (str(ROOT), str(TESTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

KERNEL_PATH = ROOT / "engine" / "CP20_M2_POST_REENTRY_CANDIDATE.py"
KERNEL_BYTES = 414360
KERNEL_SHA256 = "bdd7cfd9d828301cd9bf21a40524926e30d4a7760996ce902268e75501655476"


def kernel_identity():
    """Return (ok, detail) for the sealed dependency. Never raises on absence."""
    if not KERNEL_PATH.is_file():
        return False, "sealed kernel missing: %s" % KERNEL_PATH
    data = KERNEL_PATH.read_bytes()
    if len(data) != KERNEL_BYTES:
        return False, "kernel bytes %d != required %d" % (len(data), KERNEL_BYTES)
    digest = hashlib.sha256(data).hexdigest()
    if digest != KERNEL_SHA256:
        return False, "kernel SHA-256 %s != required %s" % (digest, KERNEL_SHA256)
    return True, "%d bytes sha256=%s" % (len(data), digest)


def pytest_report_header(config):
    ok, detail = kernel_identity()
    return [
        "ARAKS cycle-1 test harness (no app.py / presentation.py / CP20 changes)",
        "sealed CP20 gate: %s :: %s" % ("OK" if ok else "FAILED", detail),
        "VISUAL UI VERIFIED: False (no browser, no native Streamlit claim)",
    ]


@pytest.fixture(scope="session", autouse=True)
def cp20_integrity_gate():
    """H-05: fail closed before and after the whole session."""
    ok, detail = kernel_identity()
    if not ok:
        pytest.fail("SEALED CP20 GATE FAILED BEFORE TESTS: " + detail, pytrace=False)
    yield detail
    ok_after, detail_after = kernel_identity()
    if not ok_after:
        pytest.fail("SEALED CP20 CHANGED DURING TESTS: " + detail_after, pytrace=False)
    if detail_after != detail:
        pytest.fail(
            "SEALED CP20 identity drifted: %s -> %s" % (detail, detail_after),
            pytrace=False,
        )


@pytest.fixture(scope="session")
def kernel(cp20_integrity_gate):
    """H-04: one gate-verified Kernel for the whole session."""
    from adapter import Kernel

    return Kernel()
