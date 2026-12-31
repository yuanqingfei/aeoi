#!/usr/bin/env python3
"""AEOI cross-implementation conformance runner (spec 9.4, CF-1 .. CF-11).

    python3 conformance/aeoi_conformance.py run --impl "<command that starts an MCP stdio server>" \
        [--golden golden] [--schemas schemas] [--operators control.math.lyap] [--engines python-control,mpmath] \
        [--report report.json] [--known-deviations deviations.json]

Cases are the existing golden files (CF-2). The runner drives the implementation only through MCP stdio (CF-3).
Numeric comparison rules exist for the operators in RULES; for every other operator a success case is reported
as `skip` (its error / warning expectations are still checked). Nothing the implementation reports about its own
accuracy is used to loosen a tolerance (CF-6).
"""
import argparse
import glob
import json
import os
import queue
import re
import shlex
import subprocess
import sys
import threading
import time

import numpy as np
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aeoi_hash as H  # noqa: E402
import rules_control as RC  # noqa: E402
import rules_numeric as RN  # noqa: E402

import suite_identity as SI  # noqa: E402

import method_cases as methods
from remediation import apply_json_patch
from error_coverage import inventory

RUNNER_VERSION = "0.5.0"
CLASS_RTOL = {"T0": 0.0, "T1": 1e-12, "T2": 1e-10, "T3": 1e-9, "T4": 1e-6, "T5": 1e-6}   # spec 7.2
# CF-11: a golden case is "same backend" when a library routine named in its reference_env.engine also appears
# in the implementation's backend (library or routine) as a whole token. Engine names that stand for a family
# expand to the routines they are built on.
ENGINE_FAMILY = {"python-control": ("python-control", "scipy.linalg", "slycot"), "matlab": ("matlab",)}


def same_backend(engine, backend):
    text = " ".join(str(backend.get(k, "")) for k in ("library", "routine")).lower()
    tokens = set()
    for t in re.findall(r"[a-z][a-z0-9_-]*(?:\.[a-z][a-z0-9_]*)*", str(engine).lower()):
        tokens.update(ENGINE_FAMILY.get(t, (t,)))
    tokens = {t for t in tokens if "." in t or t in ("python-control", "slycot", "mpmath", "matlab", "octave")}
    return any(re.search(r"(?<![a-z0-9_.-])" + re.escape(t) + r"(?![a-z0-9_])", text) for t in tokens)
BITWISE = ("bitwise", "platform_bitwise", "seeded")                                      # M-7
TIMEOUT_S = 60
DEFAULT_VARIANTS = 3                                                                     # per (operator, field, direction)


# ---------------------------------------------------------------- MCP stdio client (CF-3)
class McpClient:
    def __init__(self, command):
        self.p = subprocess.Popen(shlex.split(command), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", bufsize=1)
        self.q, self.err, self.n = queue.Queue(), [], 0
        threading.Thread(target=self._pump, args=(self.p.stdout, self.q), daemon=True).start()
        threading.Thread(target=lambda: [self.err.append(l) for l in self.p.stderr], daemon=True).start()

    @staticmethod
    def _pump(stream, q):
        for line in stream:
            q.put(line)
        q.put(None)

    def request(self, method, params=None):
        self.n += 1
        mid = self.n
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}}) + "\n")
        self.p.stdin.flush()
        deadline = time.time() + TIMEOUT_S
        while True:
            try:
                line = self.q.get(timeout=max(0.1, deadline - time.time()))
            except queue.Empty:
                raise TimeoutError(f"no response to {method} within {TIMEOUT_S}s")
            if line is None:
                raise ConnectionError("implementation closed stdout; stderr tail: " + "".join(self.err[-5:]))
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("id") == mid:
                return msg

    def notify(self, method):
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method}) + "\n")
        self.p.stdin.flush()

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=5)
        except Exception:
            self.p.kill()


def envelope_of(resp):
    """-> (envelope or None, isError, problem). C-1: operator errors are normal tool results, not JSON-RPC errors."""
    if "error" in resp:
        return None, None, f"JSON-RPC error {resp['error'].get('code')}: {resp['error'].get('message')}"
    r = resp["result"]
    env = r.get("structuredContent")
    if env is None:
        for c in r.get("content", []):
            try:
                cand = json.loads(c.get("text", ""))
                if isinstance(cand, dict) and "status" in cand:
                    env = cand
            except (ValueError, TypeError):
                pass
    return env, r.get("isError"), None if env is not None else "no structuredContent and no envelope in content"


# ---------------------------------------------------------------- schemas (CF-8)
def load_registry(schema_dir):
    reg, docs = Registry(), {}
    for f in glob.glob(os.path.join(schema_dir, "*.schema.json")):
        d = json.load(open(f, encoding="utf-8"))
        docs[d["$id"]] = d
        reg = reg.with_resource(d["$id"], Resource.from_contents(d))
    return reg, docs


def bad_refs(schema, reg):
    """3.9 J-1: every non-local `$ref` in an operator schema MUST resolve by standard JSON Schema 2020-12 rules
    against the core schemas' `$id`s (e.g. `aeoi://schemas/common/0.4#/$defs/Matrix`). Returns the ones that do not.
    Local refs (`#/...`) are left to the validator; `./input.schema.json` style manifest pointers are not schemas."""
    out, stack = [], [schema]
    while stack:
        v = stack.pop()
        if isinstance(v, dict):
            r = v.get("$ref")
            if isinstance(r, str) and not r.startswith("#") and not r.startswith("./"):
                try:
                    reg.resolver().lookup(r)
                except Exception:
                    out.append(r)
            stack.extend(v.values())
        elif isinstance(v, list):
            stack.extend(v)
    return sorted(set(out))


# ---------------------------------------------------------------- numeric rules (CF-6)
def dense_of(o):
    if not (isinstance(o, dict) and o.get("dtype") == "f64" and "data" in o and "shape" in o):
        raise ValueError("not an inline dense f64 array")
    return np.array([float("nan") if x == "NaN" else (float("inf") if x == "Inf" else (float("-inf") if x == "-Inf" else x)) for x in o["data"]]).reshape(o["shape"])


def rel_fro(a, b):
    return float(np.linalg.norm(a - b) / max(np.linalg.norm(b), np.finfo(float).tiny))


def lyap_kappa(req):
    """Condition number of the Lyapunov operator, computed by the runner from the reference request (CF-6)."""
    A = dense_of(req["A"]); n = A.shape[0]
    if n > 20:
        return 1.0
    I = np.eye(n)
    L = np.kron(I, A) + np.kron(A, I) if req["type"] == "continuous" else np.kron(A, A) - np.eye(n * n)
    with np.errstate(all="ignore"):
        k = np.linalg.cond(L)
    return float(k) if np.isfinite(k) else 1e300


def rule_lyap(case, env, manifest, req=None, expected=None):
    """X compared by relative Frobenius norm; rtol = class rtol x max(1, kappa/100) (V-6), kappa from the reference request."""
    req = req or case["request"]; expected = expected or case["expected"]
    rtol = CLASS_RTOL["T2"] * max(1.0, lyap_kappa(req) / 100.0)       # class from parity.yaml, not the impl's manifest (CF-6)
    X = dense_of(env["result"]["X"]); Xr = dense_of(expected["X"])
    if X.shape != Xr.shape:
        return [("X.shape", False, None, None, f"shape {X.shape} != {Xr.shape}")]
    e = rel_fro(X, Xr)
    out = [("X", e <= rtol, e, rtol, f"rel_fro={e:.3e} > tolerance={rtol:.3e}" if e > rtol else "")]
    # E-11b (v0.4.34): residual recomputed by the runner from the request and the implementation's X
    A, Q = dense_of(req["A"]), dense_of(req["Q"])
    if X.shape == A.shape:
        n2 = lambda M: float(np.linalg.norm(M, 2)) if M.size else 0.0
        if req.get("type", "continuous") == "continuous":
            res, den = A @ X + X @ A.T + Q, 2 * n2(A) * n2(X) + n2(Q)
        else:
            res, den = A @ X @ A.T - X + Q, n2(A) ** 2 * n2(X) + n2(X) + n2(Q)
        rr = n2(res) / max(den, 1e-300)
        out.append(("Lyapunov residual, recomputed by the runner: ‖·‖₂ / (term sizes) ≤ 1e-12", rr <= 1e-12, rr, 1e-12, f"{rr:.3e}" if rr > 1e-12 else ""))
        out += RC.e11b_checks(env, manifest, rr)
    return out


RULES = {"control.math.lyap": rule_lyap, **RC.RULES, **RN.RULES}


# ---------------------------------------------------------------- one case
def declared_ok(code, manifest):
    if code.startswith("W."):
        return code in manifest.get("warnings", []) or code.startswith("W.EVIDENCE.")
    return code in manifest.get("errors", [])


def nonfinite_outside(manifest, result):
    """E-11c (v0.4.49): pointers of non-finite values ("NaN", "Inf", "-Inf") in the result that the manifest's
    receipt.nonfinite_allowed does not cover (segment-wise prefix, "*" = any one segment). Computed by the runner
    from the response itself, not taken from the implementation."""
    pats = [p.split("/")[1:] for p in (manifest.get("receipt", {}).get("nonfinite_allowed") or [])]
    bad = lambda v: v in ("NaN", "Inf", "-Inf") or (isinstance(v, list) and any(bad(x) for x in v))
    hits = []
    def walk(v, path):
        if isinstance(v, dict) and "dtype" in v and "data" in v:
            if bad(v["data"]):
                hits.append(path)
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(x, path + [str(k)])
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(x, path + [str(i)])
        elif bad(v):
            hits.append(path)
    walk(result, [])
    out = []
    for h in hits:
        if not any(len(p) <= len(h) and all(a == "*" or a == b for a, b in zip(p, h)) for p in pats):
            ptr = "/" + "/".join(h)
            if ptr not in out:
                out.append(ptr)
    return out


def recompute_claim(manifest, env):
    pcs = manifest["receipt"].get("postconditions", [])
    if nonfinite_outside(manifest, env.get("result")):
        return "unverified"      # E-11c
    if not pcs:
        return "unchecked"
    checks = (env.get("trust") or {}).get("checks", {})
    na = set(manifest["receipt"].get("na_allowed") or [])
    def ok(p):
        if p not in checks:
            return False
        if checks[p] is True:
            return True
        if checks[p] is None and p in na:
            return True
        return False
    if not all(ok(p) for p in pcs):
        return "unverified"
    if all(checks[p] is None for p in pcs):
        return "unchecked"       # E-11: every declared check is not applicable, so nothing was checked
    cov = manifest["receipt"].get("coverage", {})
    return "spot_checked" if any(cov.get(p, "full") == "sampled" for p in pcs) else "verified"      # E-11 / E-12


def null_checks_are_allowed(manifest, env):
    """CF-8: a check may be JSON null only when listed in receipt.na_allowed (v0.4.27)."""
    checks = (env.get("trust") or {}).get("checks") or {}
    na = set(manifest.get("receipt", {}).get("na_allowed") or [])
    bad = [k for k, v in checks.items() if v is None and k not in na]
    return (not bad, bad)



_TOL_PATHS = ("/rel_tol", "/abs_tol", "/rtol", "/atol")


def is_relax_remediation(r):
    if not isinstance(r, dict):
        return False
    if r.get("kind") == "relax_tolerance":
        return True
    if r.get("kind") != "modify_input":
        return False
    for step in r.get("patch") or []:
        path = str(step.get("path") or "")
        if path in _TOL_PATHS or path.endswith(_TOL_PATHS):
            return True
    return False


def check_remediations(add, case, env, call, manifest, validators):
    """Replay each suggested change independently on the original fixture."""
    for r in env["error"].get("remediation") or []:
        relax = is_relax_remediation(r)
        if r.get("kind") != "modify_input" and not (relax and r.get("patch")):
            continue
        rid = r.get("id", "patch")
        record = {"id": rid, "result": "fail"}
        case.setdefault("_replays", []).append(record)
        try:
            req = apply_json_patch(case["request"], r["patch"])
            if req == case["request"]:
                raise ValueError("no change to request")
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
            add(f"remediation {rid} applies as a JSON Patch [CF-9]", False, str(e))
            continue
        e2, flag, prob = call(req)
        if e2 is None or not validators["envelope"].is_valid(e2):
            add(f"remediation {rid} returns an envelope [CF-9]", False, prob or "invalid envelope")
            continue
        code = (e2.get("error") or {}).get("code")
        record.update(status=e2["status"], code=code)
        meta = e2["operator"]
        ok = flag == (e2["status"] == "error") and (meta["id"], meta["version"]) == (manifest["id"], manifest["version"])
        success = e2["status"] in ("ok", "ok_with_warnings")
        # A new mathematical failure can follow a valid input. Do not call it a successful solve.
        passed = success or (not relax and code in manifest["errors"] and code != env["error"]["code"]
                             and code.startswith(("E.DOMAIN.", "E.NUMERICAL.")))
        ok = ok and passed
        add(f"remediation {rid} passes validation [CF-9]", ok, str(record))
        if relax and "refinement_consistent" in manifest["receipt"]["postconditions"]:
            rc = ((e2.get("trust") or {}).get("checks") or {}).get("refinement_consistent")
            ok = ok and rc is True
            add(f"relax remediation {rid} yields refinement_consistent  [IN-5, CF-9]", ok, str(rc))
        if ok:
            record["result"] = "success" if success else "validated_only"


def judge(case, env, is_error, manifest, validators, call):
    checks = []                                                            # (name, ok, max_error, tolerance, detail)
    add = lambda n, ok, d="", me=None, tol=None: checks.append((n, bool(ok), me, tol, d))
    meta = env.get("operator") or {}
    add("operator identity matches manifest [CF-4]", (meta.get("id"), meta.get("version")) ==
        (manifest["id"], manifest["version"]), str(meta))
    add("protocol: isError == (status == error)  [C-1]", is_error == (env["status"] == "error"), f"isError={is_error} status={env['status']}")
    errs = sorted(validators["envelope"].iter_errors(env), key=lambda e: list(e.path))
    add("envelope validates against envelope schema  [CF-8]", not errs, "; ".join(f"{'/'.join(map(str, e.path))}: {e.message[:80]}" for e in errs[:3]))
    codes = ([env["error"]["code"]] if env.get("error") else []) + [w["code"] for w in env.get("warnings", [])]
    undeclared = [c for c in codes if not declared_ok(c, manifest)]
    add("every emitted E./W. code is declared in the manifest  [CF-8]", not undeclared, f"undeclared: {undeclared}")
    if env["status"] == "error":
        check_remediations(add, case, env, call, manifest, validators)
    exp_err = case.get("expected_error")
    if case.get("_negative"):
        add("hard constraint not honoured [CF-10]", env["status"] == "error" and
            env["error"]["code"] == exp_err, str(case["_negative"]))
        if env.get("error"):
            methods.check_rejection(add, env["error"], manifest)
    if exp_err:
        add(f"expected error {exp_err}  [CF-4]", env["status"] == "error" and env["error"]["code"] == exp_err,
            f"got status={env['status']} code={(env.get('error') or {}).get('code')}")
        return checks
    add("status is not error  [CF-4]", env["status"] != "error", f"error={(env.get('error') or {}).get('code')}: {(env.get('error') or {}).get('message', '')[:100]}")
    if env["status"] == "error":
        return checks
    got_w = {w["code"] for w in env.get("warnings", [])}
    for w in case.get("expected_warnings", []):
        add(f"expected warning {w}  [CF-4]", w in got_w, f"warnings: {sorted(got_w)}")
    if manifest.get("output_schema"):
        oe = sorted(validators["output"].iter_errors(env["result"]), key=lambda e: list(e.path))
        add("result validates against the output schema  [CF-8]", not oe, "; ".join(e.message[:80] for e in oe[:2]))
    rc = env.get("receipt") or {}
    methods.check_selection(add, case, rc, manifest)
    # fingerprints recomputed by the runner (CF-4: request fingerprint must be identical across implementations)
    if not H.has_unsupported_arrays(case["request"]):
        ih = H.input_hash(case["request"], manifest.get("input_schema")); rfp = H.request_fingerprint(manifest["id"], manifest["version"], ih)
        add("fingerprint.request equals the runner's recomputation  [CF-4]", (rc.get("fingerprint") or {}).get("request") == rfp,
            f"impl={(rc.get('fingerprint') or {}).get('request')} runner={rfp}")
        add("reproducibility.input_hash equals the runner's recomputation  [CF-4]", env["reproducibility"].get("input_hash") == ih)
    oh = H.output_hash(env["result"])
    add("output_hash is the hash of the returned result  [P-2]", env["reproducibility"].get("output_hash") == oh and (rc.get("fingerprint") or {}).get("output_hash") == oh)
    allowed = {manifest["receipt"]["method_id"]} | {a["method_id"] for a in manifest["receipt"].get("alternatives", [])}
    add("receipt.method.id is a registered method  [MS-1, CF-8]", (rc.get("method") or {}).get("id") in allowed, f"{(rc.get('method') or {}).get('id')} not in {sorted(allowed)}")
    nf = nonfinite_outside(manifest, env.get("result"))
    if nf:
        ev = rc.get("evidence") or {}
        add("undeclared NaN / Inf in the result: result_finite failed and the fields listed as unreliable  [E-11c]",
            "result_finite" in (ev.get("failed") or []) and all(p in (ev.get("unreliable") or []) for p in nf),
            f"non-finite outside receipt.nonfinite_allowed: {nf}; evidence.failed={ev.get('failed')}")
    if "units" in manifest.get("input_schema", {}).get("properties", {}):
        u = env["trust"].get("uncertainty") or {}
        add("uncertainty categories and receipt [UN-1]", set(u) == {
            "numerical","measurement","statistical","discretization","model"
        } and u == rc["evidence"].get("uncertainty"))
        r = env["result"]
        add("declared unit coordinates [U-7]", r.get("units") == case["request"].get("units"))
        if meta["id"] == "pde.parabolic.pdepe":
            d = u.get("discretization", {})
            add("PDE refinement uncertainty [UN-1]", d.get("scope") == "/u"
                and d.get("time_abs") == r["time_error_estimate"]
                and d.get("space_abs") == r["space_error_estimate"]
                and d.get("unit") == r.get("units", {}).get("u","unknown"))
        if meta["id"] == "stats.doseresponse.bmd":
            interval = u.get("statistical", {})
            if any(isinstance(r.get(k), (int,float)) for k in ("bmdl","bmdu")):
                add("BMD conditional profile limits [UN-2]", interval.get("lower") == r.get("bmdl")
                    and interval.get("upper") == r.get("bmdu")
                    and interval.get("sidedness") == "one_sided_each"
                    and interval.get("model") == r["selected_model"]
                    and interval.get("confidence_level") == r["confidence_level"])
            values = [m["bmd"] for m in r["models"] if m.get("status") == "fitted" and
                      m.get("lof_pass") and isinstance(m.get("bmd"),(int,float))]
            model = u.get("model", {})
            add("BMD candidate sensitivity [UN-1]", (model.get("status") == "diagnostic"
                and (model.get("count"),model.get("min"),model.get("max")) ==
                (len(values),min(values),max(values))) if len(values)>=2 else model.get("status")=="not_estimated")
    declared = manifest["receipt"].get("coverage")
    expected_cov = ({k: declared.get(k, "full") for k in manifest["receipt"]["postconditions"]}
                    if declared is not None else None)
    add("receipt coverage matches manifest [E-12, CF-8]",
        (rc.get("evidence") or {}).get("coverage") == expected_cov, str(expected_cov))
    add("receipt claim equals the runner's recomputation  [E-11/E-12, CF-8]", (rc.get("evidence") or {}).get("claim") == recompute_claim(manifest, env),
        f"impl={(rc.get('evidence') or {}).get('claim')} runner={recompute_claim(manifest, env)}")
    listed = (rc.get("evidence") or {}).get("unreliable")
    if listed is not None:
        add("evidence.unreliable is sorted without duplicates  [E-13]", listed == sorted(set(listed)), str(listed))
    na_ok, na_bad = null_checks_are_allowed(manifest, env)
    add("null post-condition checks are listed in receipt.na_allowed  [E-11, CF-8]", na_ok, f"undeclared null checks: {na_bad}")
    if manifest.get("determinism") in BITWISE:                              # P-7, CF-3
        e2, _, prob = call(case["request"])
        add("repeat run gives the same output_hash  [P-7]", e2 is not None and e2["reproducibility"]["output_hash"] == env["reproducibility"]["output_hash"], prob or "")
    rule = RULES.get(case["operator"])
    if rule:
        for c in rule(case, env, manifest):
            checks.append(c)
        if "column_major_mistake_request" in case:                          # section 0: wrong memory order must change the answer
            e3, _, prob = call(case["column_major_mistake_request"])
            if e3 is None or e3["status"] == "error":
                add("column-major request deviates or is rejected  [section 0]", True, "rejected or no result: " + (prob or (e3 or {}).get("error", {}).get("code", "")))
            else:
                # largest deviation/tolerance over the rule's numeric checks: a single field can be blind to the
                # mistake (eig(Aᵀ) = eig(A), so poles do not move while zeros and the DC gain do)
                try:
                    cm = rule(case, e3, manifest, req=case["request"])
                except Exception as ex:                                     # malformed answer to the wrong request: deviates
                    cm = [("rule raised", False, None, None, repr(ex)[:80])]
                ratios = [c[2] / c[3] for c in cm if c[2] is not None and c[3]]
                hard = any(not c[1] and c[2] is None for c in cm)          # shape / count / kind mismatch
                worst = max(ratios, default=0.0)
                add("column-major request deviates > 1e3 x tolerance  [section 0]", hard or worst > 1e3, f"max deviation/tolerance = {worst:.3e}")
    return checks


# ---------------------------------------------------------------- run
def main():
    # Windows consoles default to cp1252, which cannot print operator or engine names such as "G(jω)". The v0.7.0
    # release run passed every case there and then crashed while printing the summary.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--impl", required=True)
    r.add_argument("--golden", default="golden"); r.add_argument("--schemas", default="schemas")
    r.add_argument("--examples", default="examples", help="suite input schemas (defaults are read from here, not from the implementation)")
    r.add_argument("--operators", default="all"); r.add_argument("--engines", default="all")
    r.add_argument("--report", default=None); r.add_argument("--known-deviations", default=None)
    r.add_argument("--verbose", action="store_true")
    a = ap.parse_args()

    reg, docs = load_registry(a.schemas)
    env_validator = Draft202012Validator(docs["aeoi://schemas/envelope/0.4"], registry=reg)
    man_validator = Draft202012Validator(docs["aeoi://schemas/manifest/0.4"], registry=reg)
    want_ops = None if a.operators == "all" else set(a.operators.split(","))
    want_eng = None if a.engines == "all" else set(a.engines.split(","))
    try:
        cases, contracts, identity = SI.load_cases(a.golden, a.examples, a.schemas, want_ops, want_eng)
        deviations = SI.unique(json.load(open(a.known_deviations, encoding="utf-8"))) if a.known_deviations else {}
        unknown = deviations.keys() - {c["_id"] for c in cases}
        if unknown:
            raise ValueError(f"unknown or unselected deviation IDs: {sorted(unknown)}")
    except (ValueError, KeyError, OSError) as error:
        ap.error(str(error))
    suite_hash = identity["suite_hash"]

    cli = McpClient(a.impl)
    init = cli.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "aeoi-conformance", "version": RUNNER_VERSION}})
    if "error" in init:
        sys.exit("initialize failed: " + json.dumps(init["error"]))
    cli.notify("notifications/initialized")
    info = init["result"].get("serverInfo", {})
    tools = {t["name"]: t for t in cli.request("tools/list")["result"]["tools"] if "aeoi/id" in t.get("_meta", {})}
    by_id = {t["_meta"]["aeoi/id"]: t for t in tools.values()}

    manifests, validators, results, notes, ref_problems, ok_envs = {}, {}, [], set(), {}, {}
    for op in sorted({c["operator"] for c in cases}):
        t = by_id.get(op)
        if not t:
            continue
        resp = cli.request("resources/read", {"uri": t["_meta"]["aeoi/manifest"]})
        if "error" in resp:
            notes.add(f"{op}: manifest resource not readable ({resp['error'].get('message')})")
            continue
        m = json.loads(resp["result"]["contents"][0]["text"]); manifests[op] = m
        validators[op] = {"envelope": env_validator}
        bad = bad_refs([m.get("input_schema"), m.get("output_schema")], reg)
        man_errs = sorted(man_validator.iter_errors(m), key=lambda e: list(e.absolute_path))
        if man_errs:                                                           # CF-8: the manifest itself must validate
            e0 = man_errs[0]
            ref_problems[op] = f"manifest does not validate against manifest.schema.json ({len(man_errs)} error(s)); first at /{'/'.join(map(str, e0.absolute_path))}: {e0.message[:160]}"
        elif m["id"] != op:
            ref_problems[op] = "manifest operator id differs from tool id"
        elif any(mode == "sampled" and (key not in m["receipt"]["postconditions"] or
                 m["receipt"].get("coverage", {}).get(key) != "sampled")
                 for key, mode in contracts[op]["receipt"].get("coverage", {}).items()):
            ref_problems[op] = "sampled coverage missing or overstated [E-12, CF-8]"
        elif bad:
            ref_problems[op] = "3.9 J-1: $ref not resolvable by standard JSON Schema 2020-12: " + ", ".join(bad[:5])
        if m.get("output_schema") and "$ref" not in m["output_schema"] and not bad:
            validators[op]["output"] = Draft202012Validator(m["output_schema"], registry=reg)
        else:
            m["output_schema"] = None

    def make_call(op):
        def call(args):
            try:
                resp = cli.request("tools/call", {"name": by_id[op]["name"], "arguments": args})
            except (TimeoutError, ConnectionError) as e:
                return None, None, str(e)
            return envelope_of(resp)
        return call

    registrations = {}
    for op, m in manifests.items():
        if op in ref_problems:
            continue
        try:
            registrations[op] = methods.registered(m)
        except ValueError as e:
            ref_problems[op] = str(e)
    # Materialize before execution so a previous replay never leaks into a variant.
    trials = list(methods.variants(cases, registrations))
    derivatives = {c["_id"]: c for c in trials}
    for c in cases + trials:
        op = c["operator"]
        if op not in by_id:
            results.append({"case_id": c["_id"], "operator": op, "engine": c["_engine"], "result": "skip", "detail": "operator not implemented by the implementation"}); continue
        if op not in manifests:
            results.append({"case_id": c["_id"], "operator": op, "engine": c["_engine"], "result": "fail", "detail": "manifest resource not readable"}); continue
        if op in ref_problems:
            results.append({"case_id": c["_id"], "operator": op, "engine": c["_engine"], "result": "fail", "detail": ref_problems[op]}); continue
        call = make_call(op)
        env, is_err, prob = call(c["request"])
        if "_parent" not in c and env is not None and env.get("status") in ("ok", "ok_with_warnings") and "expected" in c:
            ok_envs.setdefault(op, []).append((c, env))
        if env is None:
            results.append({"case_id": c["_id"], "operator": op, "engine": c["_engine"], "result": "fail", "detail": prob}); continue
        try:
            effective = registrations[op][c["_required"]] if "_required" in c else manifests[op]
            checks = judge(c, env, is_err, effective, validators[op], call)
        except Exception as e:                                             # a malformed envelope must be a failure, not a crash
            checks = [("envelope could be judged", False, None, None, f"{type(e).__name__}: {e}")]
            nf = nonfinite_outside(manifests[op], env.get("result")) if isinstance(env, dict) else []
            if nf:   # E-11c: an undeclared NaN / Inf is the likely cause; report it by name
                ev = ((env.get("receipt") or {}).get("evidence") or {})
                checks.append(("undeclared NaN / Inf in the result: result_finite failed and the fields listed as unreliable  [E-11c]",
                               "result_finite" in (ev.get("failed") or []), None, None, f"non-finite outside receipt.nonfinite_allowed: {nf}; evidence.failed={ev.get('failed')}"))
        failed = [x for x in checks if not x[1]]
        needs_rule = ("expected" in c) and op not in RULES
        res = "fail" if failed else ("skip" if needs_rule else "pass")
        if failed and c["_id"] in deviations and all(x[2] is not None for x in failed):
            res = "pass_with_deviation"
        errs = [x[2] for x in checks if x[2] is not None and x[0] in ("X",)]
        results.append({"case_id": c["_id"], "operator": op, "engine": c["_engine"], "result": res,
                        "error_code": (env.get("error") or {}).get("code"),
                        "replays": c.get("_replays", []),
                        "engine_detail": (c.get("reference_env") or {}).get("engine"),
                        "method": (env.get("receipt") or {}).get("method", {}).get("id"),
                        "max_error": max(errs) if errs else None, "tolerance": next((x[3] for x in checks if x[3]), None),
                        "failed_checks": [{"check": x[0], "detail": x[4]} for x in failed],
                        "detail": "no numeric comparison rule for this operator" if res == "skip" else ""})

    # CF-2 / H-1 (v0.4.27, closed Q24): default values. Derived from the golden cases, not stored: for each top-level
    # input field with a default in the SUITE's input schema (examples/<op>/input.schema.json, not the implementation's
    # manifest), a successful case that writes the default gets a variant that omits it, and one that omits the field
    # gets a variant that writes the default. Both ask the same question (F-7, H-1), so the result MUST be bit-identical
    # to the original run: same output_hash (a `convention` field's echo included), and input_hash / fingerprint.request
    # MUST also match. A variant answered with
    # E.VALIDATION.OPTION_CONFLICT naming the added field is skipped: that field does not apply in the request's mode
    # (F-8, e.g. Ki under PID form = standard), so writing it is not the same question.
    for op in sorted(ok_envs):
        sf = os.path.join(a.examples, op, "input.schema.json")
        if not os.path.exists(sf):
            continue
        props = json.load(open(sf, encoding="utf-8")).get("properties", {})
        defaults = {k: v["default"] for k, v in props.items() if isinstance(v, dict) and "default" in v}
        for field, dv in sorted(defaults.items()):
            picked = {"omit": [], "add": []}
            for c, env in sorted(ok_envs[op], key=lambda x: (x[0]["_engine"], x[0]["case_family"], os.path.basename(x[0]["_file"]), x[0]["_id"])):
                d = "omit" if c["request"].get(field, object()) == dv else ("add" if field not in c["request"] else None)
                if d and len(picked[d]) < DEFAULT_VARIANTS:
                    picked[d].append((c, env))
            for d, lst in picked.items():
                for c, env in lst:
                    req = json.loads(json.dumps(c["request"]))
                    if d == "omit":
                        del req[field]
                    else:
                        req[field] = dv
                    e2, _, prob = make_call(op)(req)
                    cid = SI.derived_id("defaults", c, field, d, dv)
                    if e2 is None:
                        res, det = "fail", prob
                    elif e2["status"] == "error":
                        conflict = e2["error"]["code"] == "E.VALIDATION.OPTION_CONFLICT" and field in json.dumps((e2["error"].get("details") or {}).get("conflicting_fields", []))
                        res, det = ("skip", "field does not apply in this mode (F-8)") if conflict else ("fail", f"default {d} changed the answer to error {e2['error']['code']}")
                    else:
                        same_out = e2["reproducibility"].get("output_hash") == env["reproducibility"].get("output_hash")
                        same_in = e2["reproducibility"].get("input_hash") == env["reproducibility"].get("input_hash")
                        fp = lambda e: ((e.get("receipt") or {}).get("fingerprint") or {}).get("request")
                        same_fp = fp(e2) == fp(env)
                        if same_out and same_in and same_fp:
                            res, det = "pass", ""
                        else:
                            miss = []
                            if not same_out: miss.append("output_hash")
                            if not same_in: miss.append("input_hash")
                            if not same_fp: miss.append("fingerprint.request")
                            res, det = "fail", f"default {d} changed {' / '.join(miss)}"
                    results.append({"case_id": cid, "parent_id": c["_id"], "field": field, "action": d, "operator": op, "engine": "conformance", "group": "defaults", "result": res,
                                    "failed_checks": [] if res != "fail" else [{"check": f"{'omitting' if d == 'omit' else 'writing'} the default {field}={json.dumps(dv)} gives the same result and fingerprint  [F-7, H-1, CF-2]", "detail": det}],
                                    "detail": det})

    cli.close()
    SI.unique(results)
    originals = {c["_id"]: c for c in cases}
    for row in results:
        if row["case_id"] in derivatives:
            trial = derivatives[row["case_id"]]
            row["parent_id"] = trial["_parent"]
            row["group"] = "require" if "_required" in trial else "method-policy"
            row["requested_method"] = trial.get("_required")
            row["policy"] = trial["request"]["exec"]["method_policy"]
        original = originals[row.get("parent_id", row["case_id"])]
        op = row["operator"]
        row["reference_version"] = original["operator_version"]
        row["reference_engine"] = (original.get("reference_env") or {}).get("engine")
        row["operator_version"] = manifests.get(op, {}).get("version")
        row["contract_version"] = contracts[op]["version"]
        if row["operator_version"] and row["operator_version"] != row["contract_version"]:
            notes.add(f"{op}: implementation {row['operator_version']} vs suite contract {row['contract_version']}")
    # ---- report (CF-11)
    groups = {}
    for x in results:
        if x["engine"] == "conformance":
            key = (x["operator"], manifests[x["operator"]]["version"], x.get("group", "method-policy"))
        else:
            default = manifests.get(x["operator"], {}).get("receipt", {}).get("method_id")
            key = (x["operator"], x["operator_version"], x.get("requested_method") or default)
        g = groups.setdefault(key, {"pass": 0, "pass_with_deviation": 0, "fail": 0, "skip": 0, "by_engine": {}})
        g[x["result"]] += 1
        if x["engine"] != "conformance" and x["result"] in ("pass", "pass_with_deviation"):
            be = registrations[x["operator"]][key[2]]["backend"]
            e = g["by_engine"].setdefault(x.get("reference_engine") or x["engine"], {"n": 0, "same_backend": False})
            e["n"] += 1
            e["same_backend"] = e["same_backend"] or same_backend(x.get("engine_detail") or x["engine"], be)
    report = {"runner_version": RUNNER_VERSION, "suite": "golden", **identity, "deviations_hash": SI.digest(deviations),
              "impl": {"command": a.impl, "serverInfo": info, "form": "wire"},
              "results": [{"operator": k[0], "version": k[1], "method": k[2], **v} for k, v in groups.items()],
              "error_coverage": inventory(contracts, cases, results, manifests),
              "method_coverage": list(methods.coverage(registrations, cases, results)),
              "known_deviations": list(deviations.values()), "notes": sorted(notes), "cases": results}
    if a.report:
        json.dump(report, open(a.report, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    tot = {k: sum(1 for x in results if x["result"] == k) for k in ("pass", "pass_with_deviation", "fail", "skip")}
    print(f"impl: {info.get('name')} {info.get('version')}   suite {suite_hash[:19]}…   cases {len(results)}")
    for g in report["results"]:
        print(f"  {g['operator']}@{g['version']} [{g['method']}]  pass {g['pass']}  deviation {g['pass_with_deviation']}  fail {g['fail']}  skip {g['skip']}   "
              + "  ".join(f"{e}: {v['n']} ({'same backend' if v['same_backend'] else 'independent'})" for e, v in g["by_engine"].items()))
    print("TOTAL", tot)
    for n in sorted(notes):
        print("NOTE:", n)
    for x in results:
        if x["result"] == "fail" and (a.verbose or sum(1 for y in results if y["result"] == "fail") <= 12):
            print("FAIL", x["case_id"], x.get("detail", ""), *[f"\n      - {f['check']}: {f['detail']}" for f in x.get("failed_checks", [])])
    sys.exit(1 if tot["fail"] else 0)


if __name__ == "__main__":
    main()
