"""Offline regression on the original abstentions, then the full frozen panel."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import holdout as h


def verify(server, before=None):
    raw = h.PANEL.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != h.HASH:
        raise ValueError("Panel changed")
    panel = list(map(json.loads, raw.splitlines()))
    path = Path(__file__).resolve().parents[2] / "reports/accuracy-108.jsonl"
    baseline = {r["case"]: r for r in map(json.loads, path.read_bytes().splitlines())
                if r["arm"] == "summary"}
    selected = [r for r in panel if baseline[r["id"]]["verdict"] == "inconclusive"]
    if len(selected) != 32:
        raise ValueError("Unexpected baseline")
    for rows in (selected, panel):
        counts = Counter()
        replies = h.call(server, [dict(jsonrpc="2.0", id=r["id"], method="tools/call",
                                       params=r["params"]) for r in rows])
        for r in rows:
            case, op = r["id"], r["op"]
            env = replies[case]["structuredContent"]
            a = env["trust"]["error_estimate"]["accuracy_assessment"]
            old = baseline[case]
            with h.mp.workdps(100):
                met = bool(h.oracle(op, r["params"]["arguments"], env["result"][h.FIELDS[op]]))
            if old["met"] != met or a["verdict"] != ("satisfied" if met else "violated"):
                raise ValueError((case, met, a))
            trace = a.get("recheck")
            if bool(trace) != (old["verdict"] == "inconclusive"):
                raise ValueError((case, trace))
            if before:
                prev = before[case]["structuredContent"]
                for key in ("result", "status", "warnings"):
                    if prev[key] != env[key]:
                        raise ValueError((case, key))
                if prev["receipt"]["evidence"] != env["receipt"]["evidence"]:
                    raise ValueError((case, "evidence"))
                prior = prev["trust"]["error_estimate"]["accuracy_assessment"]
                if (trace and trace["reason"] != prior["reason"]) or (not trace and prior != a):
                    raise ValueError((case, prior, a))
            counts[(op, a["verdict"])] += 1
        print(len(rows), counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", default="rust/target/release/aeoi-mcp")
    parser.add_argument("--before", type=Path, help="Optional original MCP replies keyed by case")
    args = parser.parse_args()
    verify(args.server, json.loads(args.before.read_bytes()) if args.before else None)
