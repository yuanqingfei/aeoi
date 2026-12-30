#!/usr/bin/env python3
"""Capability negotiation checks for spec §8.6 (NG-1 ... NG-9).

Negotiation is a property of a session, not of one call, so each check opens its own session
against the implementation under test. The checks are written from the clauses, not from the
reference implementation's code: they assert what §8.6 requires of any server.

    python3 -I conformance/capability_check.py --impl rust/target/release/aeoi-mcp
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aeoi_conformance import McpClient  # noqa: E402  (same directory, after sys.path)

BASELINE = {"spec": "aeoi/0.4", "request": [], "envelope": [], "verifier": False}
# A call whose result is a dense matrix, so that NG-6 can look for an encoding the client never
# asked for and NG-5 can compare `output_hash` across sessions. Override it with --probe for an
# implementation that does not have this operator.
DEFAULT_PROBE = {"name": "linalg_matrix_inv",
                 "arguments": {"A": {"dtype": "f64", "shape": [2, 2], "data": [4.0, 7.0, 2.0, 6.0]}}}


def session(impl, declaration=None):
    """Open one session and return (client, negotiation object from initialize)."""
    cli = McpClient(impl)
    caps = {} if declaration is None else {"experimental": {"aeoi": declaration}}
    init = cli.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": caps,
                                      "clientInfo": {"name": "aeoi-capability-check", "version": "1"}})
    if "error" in init:
        raise SystemExit("initialize failed: " + json.dumps(init["error"]))
    cli.notify("notifications/initialized")
    return cli, init["result"].get("capabilities", {}).get("experimental", {}).get("aeoi")


def envelope(cli, name, args):
    """Call a tool and return its envelope, or None when the server does not have that tool."""
    resp = cli.request("tools/call", {"name": name, "arguments": args})
    if "error" in resp:
        if resp["error"].get("code") == -32602:
            return None  # unknown tool: the caller reports the dependent clauses as skipped
        raise SystemExit(f"tools/call {name} failed: {json.dumps(resp['error'])}")
    return resp["result"].get("structuredContent")


def check(results, clause, condition, detail=""):
    results.append((clause, "pass" if condition else "FAIL", detail))


def skip(results, clause, detail):
    results.append((clause, "skip", detail))


def run(impl, probe):
    results = []
    full = {"spec": ["aeoi/0.4"], "request": ["method_policy", "output_encoding_b64", "sparse", "units", "target_relative_error"],
            "envelope": ["method_selection", "composition", "units", "guards", "accuracy_assessment"], "verifier": True}

    # NG-4: a client that declares nothing gets the baseline and is not rejected.
    cli, neg = session(impl, None)
    check(results, "NG-4", neg is not None and neg.get("negotiated") == BASELINE,
          f"negotiated={None if neg is None else neg.get('negotiated')}")
    base_env = envelope(cli, probe["name"], probe["arguments"])
    if base_env is None:
        skip(results, "NG-4/call", f"{probe['name']} is not offered; pass --probe for this implementation")
        skip(results, "NG-6", "needs a probe call")
        base_hash = None
    else:
        check(results, "NG-4/call", base_env.get("status") == "ok",
              "a baseline session can still call operators")
        # NG-6: with no output_encoding_b64 negotiated the server MUST NOT choose that encoding itself.
        check(results, "NG-6", "DenseMatrixB64" not in json.dumps(base_env)
              and "b64" not in json.dumps(base_env.get("result", {})),
              "no base64 encoding without the client declaring it")
        base_hash = (base_env.get("reproducibility") or {}).get("output_hash")
    cli.p.terminate()

    # NG-3: the reply carries the server declaration plus the negotiated intersection.
    cli, neg = session(impl, full)
    ng = (neg or {}).get("negotiated", {})
    check(results, "NG-3", isinstance(neg, dict) and isinstance(ng, dict) and "spec" in ng,
          f"negotiated={ng}")
    check(results, "NG-3/subset",
          set(ng.get("request", [])) <= set(neg.get("request", [])) and set(ng.get("envelope", [])) <= set(neg.get("envelope", [])),
          "the negotiated set is a subset of what the server declares")
    # NG-5: negotiation does not change numbers.
    full_env = envelope(cli, probe["name"], probe["arguments"])
    full_hash = (full_env or {}).get("reproducibility", {}) or {}
    full_hash = full_hash.get("output_hash")
    if base_hash is None and full_hash is None:
        skip(results, "NG-5", "needs a probe call")
    else:
        check(results, "NG-5", base_hash is not None and base_hash == full_hash,
              f"output_hash baseline={base_hash} negotiated={full_hash}")
    # NG-9: the resource mirrors the declaration without the session's negotiated set.
    res = cli.request("resources/read", {"uri": "aeoi://capabilities"})
    mirror = None
    if "error" not in res:
        mirror = json.loads(res["result"]["contents"][0]["text"])
    declared = {k: v for k, v in (neg or {}).items() if k != "negotiated"}
    check(results, "NG-9", mirror is not None and mirror == declared,
          "aeoi://capabilities equals the declaration without `negotiated`")
    cli.p.terminate()

    # NG-2: unknown feature ids are ignored, not rejected. Pair the unknown id with one the
    # server itself declares, so the check works against any implementation.
    known = next(iter(declared.get("request") or []), None)
    asked = ([known] if known else []) + ["no_such_feature"]
    cli, neg = session(impl, {"spec": ["aeoi/0.4"], "request": asked,
                              "envelope": ["not_a_section"], "verifier": True})
    ng = (neg or {}).get("negotiated", {})
    check(results, "NG-2", "no_such_feature" not in ng.get("request", []) and "not_a_section" not in ng.get("envelope", []),
          f"negotiated={ng}")
    if known:
        check(results, "NG-2/kept", known in ng.get("request", []),
              f"a known id ({known}) alongside an unknown one still negotiates")
    else:
        skip(results, "NG-2/kept", "the server declares no optional request feature")
    cli.p.terminate()

    # NG-8: no overlap in `spec` does not fail initialize.
    cli, neg = session(impl, {"spec": ["aeoi/9.9"]})
    check(results, "NG-8", (neg or {}).get("negotiated", {}).get("spec", "missing") is None,
          f"negotiated.spec={(neg or {}).get('negotiated', {}).get('spec', 'missing')!r}")
    cli.p.terminate()

    # NG-7: an un-negotiated request feature fails (or succeeds) exactly as it would otherwise.
    policy = {"exec": {"method_policy": {"require": ["none:no_such_method"]}}}
    cli, _ = session(impl, None)
    without = envelope(cli, probe["name"], {**probe["arguments"], **policy})
    cli.p.terminate()
    cli, _ = session(impl, full)
    with_decl = envelope(cli, probe["name"], {**probe["arguments"], **policy})
    cli.p.terminate()

    def outcome(env):
        if env is None:
            return None
        return env.get("status") if env.get("status") != "error" else env["error"]["code"]
    if outcome(without) is None and outcome(with_decl) is None:
        skip(results, "NG-7", "needs a probe call")
    else:
        check(results, "NG-7", outcome(without) == outcome(with_decl),
              f"un-negotiated={outcome(without)} negotiated={outcome(with_decl)}")
    return results


def main():
    ap = argparse.ArgumentParser(description="Check spec 8.6 capability negotiation")
    ap.add_argument("--impl", required=True, help="command that speaks MCP over stdio")
    ap.add_argument("--probe", help='JSON {"name": ..., "arguments": {...}} for the call used by '
                                    "NG-5 and NG-6; defaults to the reference operator")
    a = ap.parse_args()
    probe = json.loads(a.probe) if a.probe else DEFAULT_PROBE
    results = run(a.impl, probe)
    width = max(len(c) for c, _, _ in results)
    for clause, verdict, detail in results:
        print(f"{verdict:<4}  {clause:<{width}}  {detail}")
    failed = [c for c, v, _ in results if v == "FAIL"]
    skipped = [c for c, v, _ in results if v == "skip"]
    print(f"{len(results) - len(failed) - len(skipped)} passed, {len(failed)} failed, {len(skipped)} skipped")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
