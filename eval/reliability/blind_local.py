"""Local-only, paired timing and independent accuracy checks."""
import hashlib
import json
import random
import subprocess
import sys
import time
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

import holdout as h
from blind_cases import OUTPUT

SERVER = "rust/target/release/aeoi-mcp"
HASH = "8e00ce4695f207a9f0b3934bdace2eb2fe0502f0e43d9291a5785a20900d9adc"


def panel():
    raw = OUTPUT.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != HASH:
        raise ValueError("Panel changed")
    return list(map(json.loads, raw.splitlines()))


def message(r):
    return json.dumps(dict(jsonrpc="2.0", id=r["id"], method="tools/call",
                           params=r["params"])).encode()+b"\n"


def run(proc, data):
    start = time.perf_counter_ns()
    proc.stdin.write(data)
    proc.stdin.flush()
    raw = proc.stdout.readline()
    elapsed = time.perf_counter_ns()-start
    return elapsed, json.loads(raw)["result"]["structuredContent"]


def assessment(env):
    return (env.get("trust") or {}).get("error_estimate", {}).get("accuracy_assessment", {})


def measure(base, out):
    rows = panel()
    random.Random(300801).shuffle(rows)
    with ExitStack() as stack:
        procs = [stack.enter_context(subprocess.Popen([path], stdin=subprocess.PIPE,
                 stdout=subprocess.PIPE)) for path in (base, SERVER)]
        for proc in procs:
            for r in rows[:8]:
                run(proc, message(r))
        with Path(out).open("x") as f:
            for i, r in enumerate(rows):
                data = message(r)
                samples = [[], []]
                envs = [None, None]
                for rep in range(3):
                    first = (i+rep)%2
                    for k in [first, 1-first]:
                        ns, env = run(procs[k], data)
                        samples[k].append(ns)
                        if envs[k] and assessment(envs[k]) != assessment(env):
                            raise ValueError(("unstable", r["id"]))
                        envs[k] = env
                old, new = envs
                a, b = map(assessment, envs)
                changed = [key for key in ("result", "warnings", "status") if old.get(key) != new.get(key)]
                if a.get("verdict") in ("satisfied", "violated") and a != b:
                    changed.append("prior")
                print(json.dumps(dict(case=r["id"], ns=samples, before=a, after=b,
                                      changed=changed, error=new.get("error"))), file=f, flush=True)
                if (i+1)%60 == 0:
                    print(i+1, flush=True)
        for proc in procs:
            proc.stdin.close()
            if proc.wait(timeout=20):
                raise RuntimeError("MCP failed")


def verify(path, out):
    rows = panel()
    replies = h.call(SERVER, [json.loads(message(r)) for r in rows])
    local = {v["case"]: v for v in map(json.loads, Path(path).read_bytes().splitlines())}
    counts = Counter()
    with Path(out).open("x") as f:
        for r in rows:
            op, case = r["op"], r["id"]
            record = local[case]
            env = replies[case]["structuredContent"]
            a = assessment(env)
            if a != record["after"]:
                raise ValueError(case)
            verdict = a.get("verdict", "error")
            met = None
            dps = None
            if a:
                args = r["params"]["arguments"]
                field = h.FIELDS[op]
                if a["field"] != "/"+field or a["target_relative_error"] != args["target_relative_error"]:
                    raise ValueError(case)
                for dps in (100, 180):
                    try:
                        with h.mp.workdps(dps):
                            met = bool(h.oracle(op, args, env["result"][field]))
                        if verdict == "inconclusive" or (verdict == "satisfied") == met:
                            break
                    except Exception as exc:
                        print(case, dps, type(exc).__name__, flush=True)
                        met = None
            counts[verdict, met] += 1
            print(json.dumps(dict(**record, op=op, group=r["group"], met=met, dps=dps),
                             separators=(",", ":")), file=f, flush=True)
            if sum(counts.values())%50 == 0:
                print(op, counts, flush=True)


if __name__ == "__main__":
    {"measure": measure, "verify": verify}[sys.argv[1]](*sys.argv[2:])
