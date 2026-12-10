#!/usr/bin/env python3
"""ARAKS Cycle 5A (R-39) — native Streamlit runtime verification harness.

PURPOSE
-------
Produce truthful, machine-readable evidence about whether the archived offline
calculator can actually be launched and exercised with REAL Streamlit in the
environment where this script runs. This is a VERIFICATION tool. It changes no
application source, no requirement constraint and no accepted test.

WHAT IT DOES
------------
Phase 0  environment provenance (OS, arch, python, pip, resolved packages)
Phase 1  pre-run byte/SHA integrity gate over the accepted Cycle-4D manifest
Phase 2  Streamlit import availability (fail closed if absent)
Phase 3  in-process CP20 kernel gate (adapter.Kernel())
Phase 4  free loopback port selection (NEVER 0.0.0.0)
Phase 5  real `python -m streamlit run app.py` subprocess + loopback health HTTP
Phase 6  native streamlit.testing.v1.AppTest workflow probes
Phase 7  orderly-as-possible shutdown, with forced-kill recorded honestly
Phase 8  post-run integrity gate + evidence JSON + human summary

WHAT IT DOES NOT PROVE
----------------------
* A loopback HTTP GET does NOT execute app.py. Streamlit serves a static
  bootstrap page; the script body (and therefore the CP20 gate) runs only when a
  websocket session starts. Health HTTP alone is NOT evidence about the app.
  The CP20 gate is therefore checked separately in-process AND via AppTest.
* AppTest is HEADLESS. It is not a browser. It does not verify DOM, CSS, layout,
  responsive width, colour, font size, click behaviour or XSS execution.
  `visual_ui_verified` is ALWAYS false in this harness.
* Setting browser.gatherUsageStats=false is RECORDED, not certified. No packet
  capture is performed, so "no telemetry leaves the machine" is NOT claimed.
* This harness never places an order, contacts a broker, or handles a credential.
  The only secret-shaped fixture is a deliberately FAKE synthetic placeholder.

EXIT CODES
----------
0  every executed probe passed (UNSUPPORTED probes are reported, not hidden)
1  at least one probe FAILED or ERRORED
2  integrity drift detected (pre or post) — nothing was launched
3  BLOCKED: Streamlit is not installed in this environment

Collection safety: this file is NOT named test_*.py and lives outside tests/,
so pytest.ini's `testpaths = tests` never collects it. The accepted 272-test
baseline is unaffected.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.metadata
import importlib.util
import json
import os
import platform
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------------------
# Accepted Cycle-4D manifest: path -> (expected_bytes, expected_sha256).
# Every entry is an EXISTING accepted file. This harness never writes to them.
# ---------------------------------------------------------------------------
MANIFEST = {
    "engine/CP20_M2_POST_REENTRY_CANDIDATE.py": (
        414360, "bdd7cfd9d828301cd9bf21a40524926e30d4a7760996ce902268e75501655476"),
    "engine/ARAKS_CP20_UI_MINIMAL_SMOKE.py": (
        3586, "67400efaca85db111ca5e01c56f7651ecae2e44c6b643331bcb01dd50e46a999"),
    "app.py": (
        40521, "315177197beb3c03863086f32db1913280f7e56a600a754478d6fb45b4c765e8"),
    "adapter.py": (
        11378, "cbd04e2bcf318dd4d92321ba23f83d0e0e04f8ae5882a49c24ea4ef4bd4b453f"),
    "input_models.py": (
        12595, "f4d36aece9b00286f87c8a2590270143a93dcc685d0cdd119b5d46943ecf1f06"),
    "presentation.py": (
        31034, "399f0013a411f0361048005cabc86bca07b0e1b1f7481d9198608f8a89226b2e"),
    "scenario_io.py": (
        38511, "500d5cd03684a0acad859320bda45dcd6c4d1842678202ad478d27fa12600844"),
    "pytest.ini": (
        1813, "01691a7452e4da21eaf540849cc112dad0784f21c23df989514db626e37b8dfe"),
    "requirements.txt": (
        200, "0ac21f7dca908d1b25fcb221b1c318cbdb2d003badb44206c81ffc4aefda3ff3"),
    "requirements-dev.txt": (
        34, "8636f9ab1a075be9f3039e2a6471837259c4f36b625bcaf7a3d9a1edd2419c6d"),
    "README.md": (
        609, "7dd984fc7debb8d0bf5a23e3b7983c403151019b9a2fb65c7106c6413fcbed90"),
    "START_WINDOWS.bat": (
        764, "650286af236658b4a4e2dae3a17c3933b57c41c01a79bdbcf3f72d0e0efa7dc8"),
    "START_MAC_LINUX.sh": (
        312, "cbd3a941c0343575790a1688ca79c424c3ff553530b681a1ee918b371f61f1bb"),
    "RUN_TESTS_WINDOWS.bat": (
        685, "037a7b404cccafd0f0082f3ffc937b36de5c890b46352d4ef3abfae2c469b1e3"),
    "tests/__init__.py": (
        0, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
    "tests/_ctx.py": (
        131, "0513321918d392c1d043944ebb1b68817a6bfe7671b44e7d9332339c75aad74b"),
    "tests/conftest.py": (
        4113, "d60001d497eb55550787a3ce23ec6f7ee33bfd1f8c16d7de5be0c75a1c25c954"),
    "tests/test_anchors.py": (
        2339, "116c3bdb295421dee83cf8e34b70675eef898076345ac229f8f97e6de1088e16"),
    "tests/test_accounting.py": (
        3418, "0af07b3cd7e5e2a546717d8ab394de9a3951b172b8dbdd535ad1186fc8ffeea9"),
    "tests/test_adapter.py": (
        5478, "2305b5c2ec8e21fbf66d5ebeae93e53368d66e6e227a7a0c6284876e792a3aa1"),
    "tests/test_scope_and_validation.py": (
        14446, "b09484c3edc9c113aae4b08dacbf39cbaf324f20ae03352285815b3a4db003df"),
    "tests/test_ui_smoke.py": (
        33078, "77dd9e6dd3194ba7869878eaec0cdffed433053acb2e3c9166b5ca2805fa5c48"),
    "tests/test_app_input_handling.py": (
        8276, "97828789bdafa208ba76c68ade61966f594b5d9f1536f8cdfe157bc359d850b2"),
    "tests/test_app_mock_integration.py": (
        12774, "5e685bdb88b76fa6ecc0feeff8af8d7269cad50eb20d573972dee5fe1cca7801"),
    "tests/test_presentation_label_contract.py": (
        7609, "51397ab4b2e534f91865ae041c359aa9b8e7ae33ee505fa6128477e564366243"),
    "tests/test_presentation_recovery.py": (
        6485, "e6439422b638bce8c9a5b8dacda646fea1f00ee2ab5e77e54daca60ff3898e5f"),
    "tests/test_presentation_c1_chronology.py": (
        18672, "4cc7cd35b407cabdfdd078c54b1569e3b4d808d35e4108116044bada9fc6a0c1"),
    "tests/test_presentation_m2_exposure.py": (
        30635, "50e1a1602b083d4dc6d83ffe5779094773c56d576095318fc5ca2a8255d9278c"),
    "tests/test_scenario_io_recovery.py": (
        13132, "20b88acb68c78e59f62e3161a9f102ac2540531fca1d0206f93f58ff4af5c616"),
    "tests/test_scenario_io_validation_boundary.py": (
        30003, "84041d8d24a3a588471e85685128536f79abb300bfd8b2f6757fd300f71ff686"),
    "tests/test_scenario_io_json_strictness.py": (
        27154, "6cc27e50a8cec714b2d70182f7693406c94b84d3307f58c00d39beaebf2cc9c2"),
    "tests/test_scenario_io_secret_values.py": (
        39271, "9c700dcb5d17924e996509638656c54c2b36397e62e259a50ef85578a95473c2"),
    "tests/test_app_html_escaping.py": (
        31534, "f9e56e5c8851bffcc6690262868bc47cf35be591f4d5e4e0876a062ca3c3a35c"),
    "tests/test_app_export_rejection.py": (
        24643, "63b38697abdc8b532a9f07ca54a95c2672d60159d7222769b9dc93ee024c2e01"),
    "tests/test_app_import_utf8_boundary.py": (
        41436, "f30beb1f0f4dca256f0a3a090044496e6a7b76774e11d99187411d1144c96728"),
    "tests/test_app_import_success_gate.py": (
        37275, "7f43c14a1699ffe62c7c650888be8f08cd4bc09e1462238897312d43366981d6"),
}

# Deliberately FAKE synthetic placeholder. NOT a credential. Never a real secret.
FAKE_SECRET = "sk-live-THIS_IS_FAKE_NOT_A_REAL_TOKEN"
FAKE_PARTS = ("sk-live-THIS_IS_FAKE_NOT_A_REAL_TOKEN", "THIS_IS_FAKE", "NOT_A_REAL_TOKEN")
REDACTION = "[REDACTED_FAKE_PLACEHOLDER]"

MANDATORY_CODES = (
    "THEORETICAL_SIMULATION",
    "NO_PRICE_FORECAST",
    "PARTIAL_SCOPE_SINGLE_SYMBOL",
    "FULL_PATH_CAPITAL_NOT_CERTIFIED",
    "DEPOSIT_IS_NOT_PROFIT",
    "STAGE1_SCOPED_DEPOSIT",
)
BANNER_FRAGMENT = "NOT A TRADING BOT"
CP20_GATE_FRAGMENT = "Sealed CP20 dependency verified"
WITHHELD_CAPTION = "Report export was withheld"
NO_REPORT_CAPTION = "No report is produced while inputs are rejected"

DISTRIBUTIONS = (
    "streamlit", "pytest", "altair", "pandas", "pyarrow", "numpy", "tornado",
    "click", "protobuf", "pillow", "requests", "tenacity", "toml",
    "typing_extensions", "watchdog", "GitPython", "pydeck", "cachetools",
    "blinker", "packaging", "rich", "jsonschema", "narwhals", "jinja2",
    "gitdb", "smmap", "attrs", "jsonschema-specifications", "referencing",
    "rpds-py", "MarkupSafe", "python-dateutil", "pytz", "six",
    "charset-normalizer", "idna", "urllib3", "certifi", "colorama",
    "markdown-it-py", "mdurl", "Pygments", "tzdata", "pluggy", "iniconfig",
)

IS_WINDOWS = os.name == "nt"


def redact(text):
    """Never let the fake placeholder reach evidence, logs or stdout."""
    if text is None:
        return None
    s = str(text)
    for part in FAKE_PARTS:
        s = s.replace(part, REDACTION)
    return s


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class Evidence:
    def __init__(self, outdir):
        self.outdir = Path(outdir)
        self.outdir.mkdir(parents=True, exist_ok=True)
        self.data = {
            "harness": "araks.cycle5a.r39.native_runtime/1",
            "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "root": str(ROOT),
            "visual_ui_verified": False,
            "live_trading": "NO-GO",
            "native_interaction_verified": False,
            "all_required_workflows_native": False,
            "status": "PENDING",
            "probes": [],
        }

    def probe(self, name, status, detail=None, **extra):
        rec = {"name": name, "status": status, "detail": redact(detail)}
        for k, v in extra.items():
            rec[k] = redact(v) if isinstance(v, str) else v
        self.data["probes"].append(rec)
        line = "[%s] %s" % (status, name)
        if rec["detail"]:
            line += " :: " + str(rec["detail"])[:400]
        print(line, flush=True)
        return status == "PASS"

    def set(self, key, value):
        self.data[key] = redact(value) if isinstance(value, str) else value

    def write(self):
        self.data["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        path = self.outdir / "runtime_evidence.json"
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, indent=2, sort_keys=True, default=str)
        return path


# ---------------------------------------------------------------------------
# Phase 0 — environment provenance
# ---------------------------------------------------------------------------
def phase_environment(ev):
    ev.set("environment", {
        "platform": platform.platform(),
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "architecture": list(platform.architecture()),
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "sys_executable": sys.executable,
        "cwd": os.getcwd(),
        "is_windows": IS_WINDOWS,
    })
    try:
        p = subprocess.run([sys.executable, "-m", "pip", "--version"],
                           capture_output=True, text=True, timeout=120)
        ev.set("pip_version", (p.stdout or p.stderr).strip())
        ev.probe("pip_version_captured", "PASS" if p.returncode == 0 else "FAIL",
                 (p.stdout or p.stderr).strip(), exit_code=p.returncode)
    except (OSError, subprocess.SubprocessError) as exc:
        ev.probe("pip_version_captured", "ERROR", "%s: %s" % (type(exc).__name__, exc))

    versions = {}
    for dist in DISTRIBUTIONS:
        try:
            versions[dist] = importlib.metadata.version(dist)
        except importlib.metadata.PackageNotFoundError:
            versions[dist] = None
        except (ValueError, OSError) as exc:
            versions[dist] = "ERROR:%s" % type(exc).__name__
    ev.set("packages", versions)

    freeze_path = ev.outdir / "pip_freeze.txt"
    try:
        p = subprocess.run([sys.executable, "-m", "pip", "freeze"],
                           capture_output=True, text=True, timeout=300)
        with open(freeze_path, "w", encoding="utf-8") as fh:
            fh.write(redact(p.stdout or ""))
        ev.set("pip_freeze_file", str(freeze_path))
        ev.probe("pip_freeze_captured", "PASS" if p.returncode == 0 else "FAIL",
                 "%d distributions" % len((p.stdout or "").splitlines()),
                 exit_code=p.returncode)
    except (OSError, subprocess.SubprocessError) as exc:
        ev.probe("pip_freeze_captured", "ERROR", "%s: %s" % (type(exc).__name__, exc))

    ev.probe("environment_recorded", "PASS",
             "%s / %s / Python %s" % (platform.system(), platform.machine(),
                                      platform.python_version()))


# ---------------------------------------------------------------------------
# Phase 1 / 8 — integrity gate
# ---------------------------------------------------------------------------
def phase_integrity(ev, label):
    drift, missing, rows = [], [], {}
    for rel, (want_bytes, want_sha) in MANIFEST.items():
        p = ROOT / rel
        if not p.is_file():
            missing.append(rel)
            rows[rel] = {"present": False}
            continue
        data_len = p.stat().st_size
        got = sha256_file(p)
        ok = (data_len == want_bytes and got == want_sha)
        rows[rel] = {"present": True, "bytes": data_len, "sha256": got,
                     "expected_bytes": want_bytes, "expected_sha256": want_sha,
                     "match": ok}
        if not ok:
            drift.append(rel)
    ev.set("integrity_" + label, {"checked": len(MANIFEST), "drift": drift,
                                  "missing": missing, "files": rows})
    if missing or drift:
        ev.probe("integrity_" + label, "FAIL",
                 "missing=%s drift=%s" % (missing, drift))
        return False
    ev.probe("integrity_" + label, "PASS", "%d files byte-identical" % len(MANIFEST))
    return True


# ---------------------------------------------------------------------------
# Phase 2 — Streamlit availability
# ---------------------------------------------------------------------------
def phase_streamlit_available(ev):
    spec = importlib.util.find_spec("streamlit")
    if spec is None:
        ev.probe("streamlit_importable", "FAIL",
                 "streamlit is NOT installed in this interpreter; "
                 "install requirements.txt first (see README_OPERATOR.md)")
        return False
    try:
        st = importlib.import_module("streamlit")
        version = getattr(st, "__version__", "UNKNOWN")
        ev.set("streamlit_version", version)
        ev.probe("streamlit_importable", "PASS", "streamlit %s" % version)
        return True
    except (ImportError, OSError, RuntimeError) as exc:
        ev.probe("streamlit_importable", "ERROR",
                 "%s: %s" % (type(exc).__name__, exc))
        return False


# ---------------------------------------------------------------------------
# Phase 3 — in-process CP20 kernel gate
# ---------------------------------------------------------------------------
def phase_cp20_inprocess(ev):
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    try:
        from adapter import Kernel, KernelGateError
    except (ImportError, OSError, RuntimeError) as exc:
        ev.probe("cp20_gate_inprocess", "ERROR",
                 "cannot import adapter: %s: %s" % (type(exc).__name__, exc))
        return False
    try:
        k = Kernel()
    except KernelGateError as exc:
        ev.probe("cp20_gate_inprocess", "FAIL", "KernelGateError: %s" % exc)
        return False
    except (OSError, RuntimeError, ValueError, SyntaxError) as exc:
        ev.probe("cp20_gate_inprocess", "ERROR", "%s: %s" % (type(exc).__name__, exc))
        return False
    ev.set("cp20_kernel", {"nbytes": k.nbytes, "digest": k.digest})
    ok = (k.nbytes == 414360
          and k.digest == "bdd7cfd9d828301cd9bf21a40524926e30d4a7760996ce902268e75501655476")
    ev.probe("cp20_gate_inprocess", "PASS" if ok else "FAIL",
             "%d bytes sha256=%s" % (k.nbytes, k.digest))
    return ok


# ---------------------------------------------------------------------------
# Phase 4 — free loopback port
# ---------------------------------------------------------------------------
def pick_loopback_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
    finally:
        s.close()


def http_get(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": "araks-r39-verifier/1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(262144)
            return {"ok": True, "status": resp.status,
                    "bytes": len(body),
                    "text_head": body[:400].decode("utf-8", "replace")}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "status": exc.code, "error": "HTTPError"}
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        return {"ok": False, "status": None, "error": type(exc).__name__}


# ---------------------------------------------------------------------------
# Phase 5 / 7 — real Streamlit subprocess, health probe, shutdown
# ---------------------------------------------------------------------------
def phase_launch(ev, timeout_s, attempts):
    log_path = ev.outdir / "streamlit_server.log"
    launch_records = []
    succeeded = False

    for attempt in range(1, attempts + 1):
        port = pick_loopback_port()
        args = [sys.executable, "-m", "streamlit", "run", "app.py",
                "--server.address", "127.0.0.1",
                "--server.port", str(port),
                "--server.headless", "true"]
        env = dict(os.environ)
        env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
        env["STREAMLIT_SERVER_HEADLESS"] = "true"
        env["STREAMLIT_SERVER_ADDRESS"] = "127.0.0.1"
        env["BROWSER"] = "none"
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"

        rec = {"attempt": attempt, "port": port, "argv": args,
               "bound_address": "127.0.0.1",
               "env_overrides": {k: env[k] for k in
                                 ("STREAMLIT_BROWSER_GATHER_USAGE_STATS",
                                  "STREAMLIT_SERVER_HEADLESS",
                                  "STREAMLIT_SERVER_ADDRESS", "BROWSER")}}
        print("[LAUNCH] attempt %d on 127.0.0.1:%d" % (attempt, port), flush=True)

        kwargs = {}
        if IS_WINDOWS:
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        proc = None
        try:
            with open(log_path, "ab") as logf:
                logf.write(("\n===== attempt %d port %d =====\n" % (attempt, port))
                           .encode("utf-8"))
                logf.flush()
                proc = subprocess.Popen(args, cwd=str(ROOT), env=env,
                                        stdout=logf, stderr=subprocess.STDOUT,
                                        stdin=subprocess.DEVNULL, **kwargs)
                rec["pid"] = proc.pid
                health_url = "http://127.0.0.1:%d/_stcore/health" % port
                legacy_url = "http://127.0.0.1:%d/healthz" % port
                deadline = time.monotonic() + timeout_s
                health = None
                while time.monotonic() < deadline:
                    if proc.poll() is not None:
                        rec["died_early_returncode"] = proc.returncode
                        break
                    probe = http_get(health_url, 3.0)
                    if probe["ok"] and probe["status"] == 200:
                        health = dict(probe, endpoint="/_stcore/health")
                        break
                    legacy = http_get(legacy_url, 3.0)
                    if legacy["ok"] and legacy["status"] == 200:
                        health = dict(legacy, endpoint="/healthz")
                        break
                    time.sleep(0.5)
                rec["health"] = health
                if health is not None:
                    rec["index"] = http_get("http://127.0.0.1:%d/" % port, 10.0)
                    rec["health_elapsed_note"] = (
                        "HTTP health proves the SERVER is alive. It does NOT "
                        "execute app.py; the CP20 gate is verified separately "
                        "in-process and via AppTest.")
                    succeeded = True
        except (OSError, subprocess.SubprocessError) as exc:
            rec["launch_error"] = "%s: %s" % (type(exc).__name__, exc)
        finally:
            if proc is not None:
                rec["shutdown"] = shutdown(proc)
        launch_records.append(rec)
        if succeeded:
            break

    ev.set("launch", {"attempts": launch_records, "log_file": str(log_path)})

    log_text = ""
    if log_path.is_file():
        log_text = redact(log_path.read_text(encoding="utf-8", errors="replace"))
    interesting = [ln.strip() for ln in log_text.splitlines()
                   if any(tok in ln for tok in
                          ("Local URL", "Network URL", "External URL",
                           "You can now view", "Traceback", "Error", "error",
                           "Address already in use", "Warning"))]
    ev.set("server_log_excerpt", interesting[:80])

    non_loopback = [ln for ln in interesting
                    if ("Network URL" in ln or "External URL" in ln)
                    and "127.0.0.1" not in ln and "localhost" not in ln]
    ev.probe("bind_is_loopback_only", "PASS" if not non_loopback else "FAIL",
             "non-loopback advertised URLs: %s" % non_loopback if non_loopback
             else "only 127.0.0.1 requested; no non-loopback URL advertised")

    if not succeeded:
        ev.probe("streamlit_process_launch_and_health", "FAIL",
                 "no attempt reached a 200 health response; see %s" % log_path)
        return False
    last = launch_records[-1]
    ev.probe("streamlit_process_launch_and_health", "PASS",
             "port=%d endpoint=%s status=%s" % (last["port"],
                                               last["health"]["endpoint"],
                                               last["health"]["status"]))
    idx = last.get("index") or {}
    ev.probe("index_http_served", "PASS" if idx.get("ok") else "FAIL",
             "GET / status=%s bytes=%s (NOT visual verification)"
             % (idx.get("status"), idx.get("bytes")))
    sh = last.get("shutdown") or {}
    ev.probe("shutdown_recorded", "PASS",
             "method=%s returncode=%s forced=%s"
             % (sh.get("method"), sh.get("returncode"), sh.get("forced")))
    return True


def shutdown(proc):
    """Attempt a graceful stop; record honestly if it had to be forced."""
    rec = {"method": None, "returncode": None, "forced": False}
    if proc.poll() is not None:
        rec.update(method="already_exited", returncode=proc.returncode)
        return rec
    try:
        if IS_WINDOWS:
            proc.send_signal(signal.CTRL_BREAK_EVENT)
            rec["method"] = "CTRL_BREAK_EVENT"
        else:
            proc.send_signal(signal.SIGINT)
            rec["method"] = "SIGINT"
        proc.wait(timeout=15)
        rec["returncode"] = proc.returncode
        return rec
    except (subprocess.TimeoutExpired, OSError, ValueError, AttributeError):
        pass
    try:
        proc.terminate()
        rec["method"] = (rec["method"] or "") + "+terminate"
        proc.wait(timeout=10)
        rec["returncode"] = proc.returncode
        rec["forced"] = True
        return rec
    except (subprocess.TimeoutExpired, OSError, ValueError):
        pass
    try:
        proc.kill()
        proc.wait(timeout=10)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    rec.update(method=(rec["method"] or "") + "+kill",
               returncode=proc.returncode, forced=True)
    return rec


def phase_telemetry(ev):
    """RECORD the effective config. Do NOT certify absence of network traffic."""
    out_path = ev.outdir / "streamlit_config_show.txt"
    try:
        env = dict(os.environ)
        env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
        p = subprocess.run([sys.executable, "-m", "streamlit", "config", "show"],
                           capture_output=True, text=True, timeout=180,
                           cwd=str(ROOT), env=env)
        text = redact(p.stdout or "") + "\n" + redact(p.stderr or "")
        out_path.write_text(text, encoding="utf-8")
        lines = [ln.strip() for ln in text.splitlines()
                 if "gatherUsageStats" in ln or "headless" in ln
                 or "server.address" in ln]
        ev.set("telemetry", {
            "env_STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false",
            "config_show_file": str(out_path),
            "relevant_lines": lines[:40],
            "exit_code": p.returncode,
            "certified_no_network_egress": False,
            "note": ("Usage-stat gathering was requested disabled and the "
                     "effective config was recorded. No packet capture was "
                     "performed, so zero network egress is NOT certified."),
        })
        ev.probe("telemetry_config_recorded", "PASS" if p.returncode == 0 else "FAIL",
                 "gatherUsageStats lines=%s" % lines[:6])
    except (OSError, subprocess.SubprocessError) as exc:
        ev.probe("telemetry_config_recorded", "ERROR",
                 "%s: %s" % (type(exc).__name__, exc))


# ---------------------------------------------------------------------------
# Phase 6 — native AppTest workflow probes
# ---------------------------------------------------------------------------
def _elements(at, name):
    try:
        seq = getattr(at, name)
        return list(seq), None
    except (AttributeError, TypeError, NotImplementedError) as exc:
        return [], "%s: %s" % (type(exc).__name__, exc)


def _values(at, name):
    els, err = _elements(at, name)
    if err:
        return [], err
    out = []
    for e in els:
        v = getattr(e, "value", None)
        if v is None:
            v = getattr(e, "body", None)
        out.append("" if v is None else str(v))
    return out, None


def _blob(at):
    parts, errs = [], {}
    for name in ("markdown", "caption", "error", "warning", "info", "success",
                 "title", "header", "subheader", "text", "code"):
        vals, err = _values(at, name)
        if err:
            errs[name] = err
        parts.extend(vals)
    for e in getattr(at, "exception", []) or []:
        parts.append(str(getattr(e, "value", e)))
    return redact("\n".join(parts)), errs


def _classification(blob):
    m = re.search(r"Scenario classification:\s*([A-Z]+)", blob or "")
    return m.group(1) if m else None


def phase_apptest(ev, timeout_s):
    try:
        from streamlit.testing.v1 import AppTest
    except (ImportError, OSError, RuntimeError) as exc:
        ev.probe("apptest_available", "UNSUPPORTED",
                 "streamlit.testing.v1.AppTest unavailable: %s: %s"
                 % (type(exc).__name__, exc))
        return
    ev.probe("apptest_available", "PASS", "AppTest imported")

    app_path = str(ROOT / "app.py")
    try:
        at = AppTest.from_file(app_path, default_timeout=timeout_s)
        at.run()
    except (OSError, RuntimeError, ValueError, ImportError) as exc:
        ev.probe("apptest_default_run", "ERROR",
                 "%s: %s" % (type(exc).__name__, exc))
        return
    excs = list(getattr(at, "exception", []) or [])
    if excs:
        ev.probe("apptest_default_run", "FAIL",
                 "app raised: %s" % [str(getattr(e, "value", e))[:300] for e in excs])
        return
    ev.probe("apptest_default_run", "PASS", "app.py executed under real Streamlit")

    blob, elem_errs = _blob(at)
    ev.set("apptest_element_availability", elem_errs)

    ok = CP20_GATE_FRAGMENT in blob and ("414,360" in blob or "414360" in blob)
    ev.probe("apptest_cp20_gate_caption", "PASS" if ok else "FAIL",
             "native startup caption proves the CP20 byte/SHA gate ran")

    ev.probe("apptest_offline_banner", "PASS" if BANNER_FRAGMENT in blob else "FAIL",
             "banner fragment present=%s" % (BANNER_FRAGMENT in blob))

    missing = [c for c in MANDATORY_CODES if c not in blob]
    ev.probe("apptest_mandatory_scope_codes", "PASS" if not missing else "FAIL",
             "missing=%s" % missing)

    action = _classification(blob)
    ev.probe("apptest_classification_present",
             "PASS" if action in ("ADD", "REDUCE", "HOLD", "CLOSE", "ABSTAIN") else "FAIL",
             "action=%r" % action)

    low = blob.lower()
    dis = ("not a forecast" in low
           and ("no guaranteed recovery" in low or "no guaranteed" in low))
    ev.probe("apptest_safety_disclaimers", "PASS" if dis else "FAIL",
             "no-forecast and no-guarantee text present")

    dl, dl_err = _elements(at, "download_button")
    if dl_err:
        ev.probe("apptest_download_button_present", "UNSUPPORTED", dl_err)
    else:
        ev.probe("apptest_download_button_present", "PASS" if dl else "FAIL",
                 "download_button count=%d" % len(dl))

    interactive_pass = 0

    # --- Native interactive probe 1: invalid numeric input -----------------
    try:
        tis, err = _elements(at, "number_input")
        target = None
        for e in tis:
            if str(getattr(e, "label", "")).startswith("P0"):
                target = e
                break
        if err or target is None:
            ev.probe("apptest_invalid_numeric_rejection", "UNSUPPORTED",
                     err or "P0 number_input not found")
        else:
            target.set_value(0.0)
            at.run()
            b2, _ = _blob(at)
            ok2 = ("INPUT REJECTED" in b2 and "P0" in b2
                   and _classification(b2) == "ABSTAIN")
            ev.probe("apptest_invalid_numeric_rejection", "PASS" if ok2 else "FAIL",
                     "native P0=0 rejection; action=%r" % _classification(b2))
            interactive_pass += 1 if ok2 else 0
    except (AttributeError, TypeError, NotImplementedError, RuntimeError, ValueError) as exc:
        ev.probe("apptest_invalid_numeric_rejection", "UNSUPPORTED",
                 "%s: %s" % (type(exc).__name__, exc))

    # --- Native interactive probe 2: module switch to C3 -------------------
    try:
        at2 = AppTest.from_file(app_path, default_timeout=timeout_s)
        at2.run()
        sbs, err = _elements(at2, "selectbox")
        target = None
        for e in sbs:
            if str(getattr(e, "label", "")) == "Module":
                target = e
                break
        if err or target is None:
            ev.probe("apptest_module_switch_c3", "UNSUPPORTED",
                     err or "Module selectbox not found")
        else:
            target.set_value("C3")
            at2.run()
            b3, _ = _blob(at2)
            ok3 = ("ESTIMATE_ONLY_NOT_EXECUTABLE" in b3
                   and _classification(b3) == "ABSTAIN")
            ev.probe("apptest_module_switch_c3", "PASS" if ok3 else "FAIL",
                     "C3 estimate-only scope; action=%r" % _classification(b3))
            interactive_pass += 1 if ok3 else 0
    except (AttributeError, TypeError, NotImplementedError, RuntimeError, ValueError) as exc:
        ev.probe("apptest_module_switch_c3", "UNSUPPORTED",
                 "%s: %s" % (type(exc).__name__, exc))

    # --- Native interactive probe 3: secret-shaped EXPORT rejection --------
    secret_native_ok = False
    try:
        at3 = AppTest.from_file(app_path, default_timeout=timeout_s)
        at3.run()
        tis, err = _elements(at3, "text_input")
        target = None
        for e in tis:
            if str(getattr(e, "label", "")).startswith("Instrument label"):
                target = e
                break
        if err or target is None:
            ev.probe("apptest_secret_export_rejection", "UNSUPPORTED",
                     err or "Instrument label text_input not found")
        else:
            target.set_value(FAKE_SECRET)
            at3.run()
            b4, _ = _blob(at3)
            no_echo = all(part not in b4 for part in FAKE_PARTS)
            rejected = ("INPUT REJECTED" in b4
                        and "root.scenario.instrument" in b4
                        and WITHHELD_CAPTION in b4)
            dl4, dl4_err = _elements(at3, "download_button")
            no_dl = (len(dl4) == 0) if not dl4_err else None
            ok4 = rejected and no_echo and (no_dl is not False)
            secret_native_ok = ok4
            ev.probe("apptest_secret_export_rejection", "PASS" if ok4 else "FAIL",
                     "rejected=%s no_echo=%s download_count=%s"
                     % (rejected, no_echo, "UNSUPPORTED" if dl4_err else len(dl4)))
            ev.probe("apptest_secret_no_echo", "PASS" if no_echo else "FAIL",
                     "fake placeholder absent from all native rendered text")
            interactive_pass += 1 if ok4 else 0
    except (AttributeError, TypeError, NotImplementedError, RuntimeError, ValueError) as exc:
        ev.probe("apptest_secret_export_rejection", "UNSUPPORTED",
                 "%s: %s" % (type(exc).__name__, exc))

    # --- Required import workflows: attempt the native uploader ------------
    for name, payload in (
        ("apptest_import_invalid_utf8", b"\xff\xfe\x00"),
        ("apptest_import_malformed_structure", b'{"schema_version":"bogus/9"}'),
    ):
        try:
            at4 = AppTest.from_file(app_path, default_timeout=timeout_s)
            at4.run()
            fus, err = _elements(at4, "file_uploader")
            if err or not fus:
                ev.probe(name, "UNSUPPORTED",
                         (err or "file_uploader not exposed by this AppTest "
                                 "version") +
                         " — covered at Python level by "
                         "tests/test_app_import_utf8_boundary.py (stub, non-native)")
                continue
            fus[0].set_value(payload)
            at4.run()
            b5, _ = _blob(at4)
            ok5 = "Import rejected" in b5 and not _values(at4, "success")[0]
            ev.probe(name, "PASS" if ok5 else "FAIL",
                     "native uploader rejection visible=%s" % ok5)
        except (AttributeError, TypeError, NotImplementedError, RuntimeError,
                ValueError, OSError) as exc:
            ev.probe(name, "UNSUPPORTED",
                     "%s: %s — native uploader drive not supported; "
                     "Python-level stub coverage exists" % (type(exc).__name__, exc))

    ev.set("native_interaction_verified", interactive_pass > 0)
    ev.set("native_interactive_probes_passed", interactive_pass)
    required = {p["name"]: p["status"] for p in ev.data["probes"]
                if p["name"] in ("apptest_secret_export_rejection",
                                 "apptest_import_invalid_utf8",
                                 "apptest_import_malformed_structure",
                                 "apptest_download_button_present")}
    ev.set("required_workflow_status", required)
    ev.set("all_required_workflows_native",
           all(v == "PASS" for v in required.values()) and secret_native_ok)
    ev.probe("apptest_summary", "PASS",
             "native interactive probes passed=%d; visual_ui_verified=False"
             % interactive_pass)


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="ARAKS R-39 native runtime verifier")
    ap.add_argument("--outdir", default=str(ROOT / "runtime_evidence"))
    ap.add_argument("--launch-timeout", type=float, default=120.0)
    ap.add_argument("--apptest-timeout", type=float, default=240.0)
    ap.add_argument("--attempts", type=int, default=3)
    ap.add_argument("--skip-launch", action="store_true",
                    help="record provenance/integrity/AppTest only")
    args = ap.parse_args()

    os.chdir(ROOT)
    ev = Evidence(args.outdir)
    print("=" * 78)
    print("ARAKS Cycle 5A (R-39) native runtime verification")
    print("VISUAL UI VERIFIED: False   |   LIVE TRADING: NO-GO")
    print("=" * 78, flush=True)

    exit_code = 0
    try:
        phase_environment(ev)
        if not phase_integrity(ev, "pre"):
            ev.set("status", "INTEGRITY_DRIFT")
            exit_code = 2
            return exit_code
        available = phase_streamlit_available(ev)
        if not available:
            ev.set("status", "BLOCKED_NO_STREAMLIT")
            phase_integrity(ev, "post")
            exit_code = 3
            return exit_code
        phase_cp20_inprocess(ev)
        if not args.skip_launch:
            phase_launch(ev, args.launch_timeout, max(1, args.attempts))
            phase_telemetry(ev)
        else:
            ev.probe("streamlit_process_launch_and_health", "UNSUPPORTED",
                     "--skip-launch supplied by operator")
        phase_apptest(ev, args.apptest_timeout)
        if not phase_integrity(ev, "post"):
            ev.set("status", "INTEGRITY_DRIFT")
            exit_code = 2
            return exit_code
        bad = [p for p in ev.data["probes"] if p["status"] in ("FAIL", "ERROR")]
        exit_code = 1 if bad else 0
        if bad:
            ev.set("status", "FAILED")
        elif args.skip_launch:
            ev.set("status", "PARTIAL_LAUNCH_SKIPPED")
        elif not (ev.data.get("native_interaction_verified")
                  and ev.data.get("all_required_workflows_native")):
            # Executed probes may pass while required native probes are UNSUPPORTED.
            # Exit 0 retains the documented contract (all *executed* checks pass),
            # but the evidence MUST NOT claim runtime verification is complete.
            ev.set("status", "PARTIAL_NATIVE_WORKFLOWS_UNVERIFIED")
        else:
            ev.set("status", "EXECUTED_OK")
        ev.set("failed_or_errored_probes", [p["name"] for p in bad])
        ev.set("unsupported_probes",
               [p["name"] for p in ev.data["probes"] if p["status"] == "UNSUPPORTED"])
        return exit_code
    finally:
        ev.set("exit_code", exit_code)
        path = ev.write()
        print("-" * 78)
        print("EVIDENCE: %s" % path)
        print("STATUS: %s" % ev.data.get("status"))
        print("native_interaction_verified = %s" % ev.data.get("native_interaction_verified"))
        print("all_required_workflows_native = %s" % ev.data.get("all_required_workflows_native"))
        print("visual_ui_verified = False  (no browser, no DOM, no screenshot)")
        print("R-39 closes ONLY on an executed, recorded run. LIVE TRADING: NO-GO.")
        print("=" * 78, flush=True)


if __name__ == "__main__":
    sys.exit(main())
