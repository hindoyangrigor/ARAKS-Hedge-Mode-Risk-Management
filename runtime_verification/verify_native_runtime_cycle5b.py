#!/usr/bin/env python3
"""Cycle 5B release wrapper over the frozen Cycle 5A native verifier.

Only updates the verifier's expected file manifest to this independently
verified Cycle 5B application and its new R-43 tests. All execution phases,
status rules and telemetry limitations are inherited without modification.
"""
from __future__ import annotations
import hashlib
import importlib.util
import pathlib
import sys

folder=pathlib.Path(__file__).resolve().parent
legacy=folder/'verify_native_runtime.py'
expected='98a968b50367f6ff46aa351d0150c408e609193928e29e0d7d6d1f97cdca4277'
if hashlib.sha256(legacy.read_bytes()).hexdigest()!=expected:
    print('INTEGRITY DRIFT: original Cycle 5A runtime verifier no longer matches accepted bytes')
    raise SystemExit(2)
spec=importlib.util.spec_from_file_location('araks_original_native_verifier',legacy)
if spec is None or spec.loader is None:
    print('Cannot load original native verifier')
    raise SystemExit(2)
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.MANIFEST['app.py']=(45774,'e684dbdaf6d57ba170525f8581a6cbfcdf3df48cb1732158e4b82ba5237ad913')
module.MANIFEST['tests/test_app_import_return_arity.py']=(37055,'5155c717e7a218aa1142b7ee0fcb3e4ea4e71e4f4d700099fc8dedcc0f12f4f5')
if __name__=='__main__':
    print('Release baseline: Cycle 5B (297 pytest); native/browser verification STILL REQUIRED')
    sys.exit(module.main())
