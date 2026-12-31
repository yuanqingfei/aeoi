"""P7 frozen inputs and paired release-MCP timing. No network access."""
import copy
import hashlib
import json
from pathlib import Path
import random
import subprocess
import sys
import time

from blind_local import SERVER, message
from p7_cases import DEST

HASH = "abf076be7bd0915d418b76eb93041509b04a763ccfc6643bc18d3e4c039824af"
ROOT = Path("reports/p7-local.jsonl")


def frozen(path=DEST, digest=HASH):
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Panel changed")
    return {r["id"]: r for r in map(json.loads, raw.splitlines())}


def call(proc, data):
    start = time.perf_counter_ns()
    proc.stdin.write(data)
    proc.stdin.flush()
    raw = proc.stdout.readline()
    elapsed = time.perf_counter_ns()-start
    reply = json.loads(raw)["result"]
    return elapsed, [reply["structuredContent"], reply["content"][0]["text"]]


def check(env):
    return ((env.get("trust") or {}).get("error_estimate") or {}).get("accuracy_assessment")


def code(env):
    return (env.get("error") or {}).get("code")


def measure(out, panel=None, seed=70504):
    rows = list((frozen() if panel is None else panel).values())
    random.Random(seed).shuffle(rows)
    with out.open("x") as f, subprocess.Popen([SERVER], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        for row in rows[:10]:
            call(proc, message(row))
        for i, row in enumerate(rows):
            off = copy.deepcopy(row)
            del off["params"]["arguments"]["target_relative_error"]
            base = copy.deepcopy(off)
            base["params"]["arguments"].pop("fallback", None)
            data = list(map(message, (base, off, row)))
            indices = [0,1,2] if row["op"] == "solve" else [1,2]
            ns = [[],[],[]]
            envs = [None]*3
            for rep in range(3):
                order = (i+rep)%len(indices)
                for j in indices[order:]+indices[:order]:
                    elapsed, pair = call(proc, data[j])
                    ns[j].append(elapsed)
                    if envs[j] is not None and any(envs[j].get(k)!=pair[0].get(k)
                            for k in ("status","result","trust","warnings","error")):
                        raise ValueError(("Unstable", row["id"]))
                    envs[j] = pair[0]
                    if j==2:
                        summary = pair[1]
            if not ns[0]:
                ns[0], envs[0] = ns[1], envs[1]
            a,b,c = envs
            changed = [k for k in ("status","result","warnings") if b.get(k)!=c.get(k)]
            record = dict(case=row["id"], ns=ns, base_error=code(a), off_error=code(b),
                          changed=changed, env=c, summary=summary)
            print(json.dumps(record, ensure_ascii=False), file=f, flush=True)
            if (i+1)%60==0:
                print(i+1, flush=True)
        proc.stdin.close()
        if proc.wait(timeout=30):
            raise RuntimeError("MCP failure")


if __name__ == "__main__":
    measure(Path(sys.argv[1]))
