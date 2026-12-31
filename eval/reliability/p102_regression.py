"""P10.2: compare two aeoi-mcp binaries, offline. Run at the repo root.

python3 eval/reliability/p102_regression.py --base OLD --new rust/target/release/aeoi-mcp > reports/p102-regression.json

1. The 6,000 P9.1 boundary systems (reports/p92-baseline.jsonl, truth from exact rational Routh / the constant
   term) through lsim, impulse and ctrb_obsv: stability flag against the truth, samples old = new.
2. Every golden and example request: status, error code, output_hash and evidence, old against new.
"""
import argparse
from collections import Counter
import glob
import json
import subprocess
import sys


class Server:
    def __init__(self, path):
        self.p = subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def __call__(self, name, args):
        msg = dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(name=name, arguments=args))
        self.p.stdin.write(json.dumps(msg).encode() + b"\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())["result"]["structuredContent"]


def boundary(old, new):
    counts, silent, samples, gram = Counter(), Counter(), Counter(), Counter()
    for line in open("reports/p92-baseline.jsonl", encoding="utf-8"):
        row = json.loads(line)
        group = "discrete" if row["ts"] else "continuous"
        sys_ = dict(kind="tf", num=[1.0], den=row["den"], ts=float(row["ts"]))
        grid = dict(mode="uniform", t_final=5.0, dt=1.0, unit="s")
        calls = {"control.lti.impulse": dict(system=sys_, time=grid),
                 "control.lti.lsim": dict(system=sys_, u=dict(dtype="f64", shape=[6], data=[1.0]*6), time=dict(dt=1.0, unit="s")),
                 "control.analysis.ctrb_obsv": dict(system=sys_, gramians=True)}
        for op, args in calls.items():
            for tag, srv in (("old", old), ("new", new)):
                e = srv(op, args)
                if e["status"] == "error":
                    key = e["error"]["code"]
                else:
                    flag = e["trust"]["checks"]["asymptotically_stable"]
                    key = "agree" if flag == row["truth"] else ("false_stable" if flag else "false_unstable")
                    if key != "agree" and not e["warnings"]:
                        silent[f"{op} {group} {tag}"] += 1
                counts[f"{op} {group} {tag} {key}"] += 1
                if tag == "old":
                    before = e
            if op != "control.analysis.ctrb_obsv":
                samples[f"{op} {'same' if before['result'] == e['result'] else 'changed'}"] += 1
            else:
                r = lambda x: "error" if x["status"] == "error" else "null" if x["result"]["gramians"] is None else "value"
                same = r(before) == r(e) == "value" and before["result"] == e["result"]
                gram[f"{group} truth={row['truth']} {r(before)} -> {r(e)}{' same' if same else ''}"] += 1
    return dict(flags=dict(sorted(counts.items())), wrong_without_warning=dict(silent), samples=dict(samples), gramians=dict(sorted(gram.items())))


def replay(old, new):
    n, changed, reorder = Counter(), [], Counter()
    for f in sorted(glob.glob("golden/**/*.json", recursive=True)) + sorted(glob.glob("examples/*/request*.json")):
        d = json.load(open(f, encoding="utf-8"))
        if f.startswith("golden"):
            if "request" not in d or "operator" not in d:
                continue
            op, req = d["operator"], d["request"]
        else:
            op, req = f.split("/")[1], d
        a, b = old(op, req), new(op, req)
        n[f.split("/")[0]] += 1
        diff = []
        if a["status"] != b["status"]:
            diff.append(f"status {a['status']} -> {b['status']}")
        if (a.get("error") or {}).get("code") != (b.get("error") or {}).get("code"):
            diff.append("error code")
        if a["status"] != "error" and b["status"] != "error":
            if a["reproducibility"]["output_hash"] != b["reproducibility"]["output_hash"]:
                diff.append("output_hash")
            x, y = a["receipt"]["evidence"], b["receipt"]["evidence"]
            if x["claim"] != y["claim"]:
                diff.append(f"claim {x['claim']} -> {y['claim']}")
            u, v = x.get("unreliable", []), y.get("unreliable", [])
            if set(u) != set(v):
                diff.append(f"unreliable {u} -> {v}")
            elif u != v:
                reorder[op] += 1
        if diff:
            changed.append(dict(file=f, operator=op, diff=diff))
    return dict(requests=dict(n), changed=changed, reordered_only=dict(reorder))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--new", required=True)
    a = ap.parse_args()
    old, new = Server(a.base), Server(a.new)
    json.dump(dict(boundary=boundary(old, new), replay=replay(old, new)), sys.stdout, ensure_ascii=False, indent=1)
    print()
