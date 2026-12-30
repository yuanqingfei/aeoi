"""Offline P5 paired regression: exact-rank synthetic cases and frozen wide lstsq."""
import argparse
from collections import Counter
from contextlib import ExitStack
import json
from pathlib import Path
import random
from statistics import median
import subprocess

from blind_local import SERVER, assessment, h, message, panel, run
from fallback_panel import ask, enc


def samples():
    rng = random.Random(60105)
    for i in range(120):
        m = rng.randrange(2, 9)
        n = rng.randrange(m+1, 25)
        k = 1+i%3
        rank = m if i%2 else rng.randrange(1, m)
        # A=L R^T, with identity submatrices in both factors, so rank is known
        # independently. The last m-rank equations need not be consistent.
        def block(size):
            return [[int(j == l) if l < rank else rng.randint(-5, 5)
                     for j in range(rank)] for l in range(size)]
        left, right = block(m), block(n)
        scale = 2.**rng.choice([-16, 0, 15])
        a = [[scale*sum(u*v for u,v in zip(x,y)) for y in right] for x in left]
        b = [[rng.randint(-20,20) for _ in range(k)] for _ in range(m)]
        b[0][0] = 31
        args = dict(A=enc(a), B=enc(b), tol=scale*1e-9,
                    target_relative_error=[1e-9,1e-19][(i//2)%2])
        yield dict(id=f"wide-{i}", op="lstsq", rank=rank,
                   params=dict(name=h.OPS["lstsq"], arguments=args))


def same(case, old, new):
    for key in ("status", "result", "trust", "warnings", "error", "receipt"):
        if old[key] != new[key]:
            raise ValueError((case, key))


def reference(row, env):
    args = row["params"]["arguments"]
    rank = row["rank"]
    if env["result"]["rank"] != rank:
        raise ValueError((row["id"], "unexpected retained rank"))
    with h.mp.workdps(120):
        u, s, vt = h.mp.svd_r(h.matrix(args["A"]))
        inv = h.mp.diag([1/v if j < rank else 0 for j,v in enumerate(s)])
        ref = vt.T * inv * u.T * h.matrix(args["B"])
        err = h.mp.mnorm(h.matrix(env["result"]["X"])-ref, 1) / h.mp.mnorm(ref, 1)
        verdict = "satisfied" if err <= args["target_relative_error"] else "violated"
        check = assessment(env)
        if check["verdict"] != verdict or check["relative_error_rounded"] != float(err):
            raise ValueError((row["id"], check, float(err)))
        return verdict


def validate(paths):
    rows = list(samples())
    old, new = [ask(path, rows) for path in paths]
    counts = Counter()
    for row in rows:
        case = row["id"]
        env = new[case]["structuredContent"]
        same(case, old[case]["structuredContent"], env)
        counts[row["rank"] == row["params"]["arguments"]["A"]["shape"][0], reference(row, env)] += 1
    print("Full row rank, verdict", counts, flush=True)


def benchmark(paths):
    rows = []
    for row in panel():
        if row["op"] == "lstsq":
            m, n = row["params"]["arguments"]["A"]["shape"]
            if m < n:
                rows.append(row)
    if len(rows) != 20:
        raise ValueError("Unexpected wide stratum")
    random.Random(60105).shuffle(rows)
    records = []
    with ExitStack() as stack:
        procs = [stack.enter_context(subprocess.Popen([p], stdin=subprocess.PIPE,
                 stdout=subprocess.PIPE)) for p in paths]
        for proc in procs:
            for r in rows[:3]:
                run(proc, message(r))
        for i, row in enumerate(rows):
            data = message(row)
            times = [[], []]
            envs = [None, None]
            for rep in range(7):
                first = (rep+i)%2
                for k in (first,1-first):
                    elapsed, envs[k] = run(procs[k], data)
                    times[k].append(elapsed)
                same(row["id"], *envs)
            records.append(dict(case=row["id"], shape=row["params"]["arguments"]["A"]["shape"],
                                verdict=assessment(envs[1])["verdict"], ns=times))
        for proc in procs:
            proc.stdin.close()
            if proc.wait(timeout=30):
                raise RuntimeError("MCP failure")
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", required=True)
    parser.add_argument("--server", default=SERVER)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    paths = (args.before, args.server)
    validate(paths)
    records = benchmark(paths)
    if args.output:
        with args.output.open("x") as f:
            for row in records:
                print(json.dumps(row), file=f)
    for i, label in enumerate(["before", "after"]):
        ms = [median(r["ns"][i])/1e6 for r in records]
        print(label, len(ms), "total/median/max ms", sum(ms), median(ms), max(ms))
