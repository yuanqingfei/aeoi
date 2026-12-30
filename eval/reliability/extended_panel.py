"""Replay only the 60 formerly out-of-range cases. No live calls by default."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import random
from statistics import median
import subprocess

from blind_local import SERVER, assessment, h, message, panel, run
from blind_model import LOCAL, request, score


def selected():
    rows = [r for r in panel() if r["group"] == "outside"]
    if Counter(r["op"] for r in rows) != Counter({op:10 for op in h.OPS}):
        raise ValueError("Unexpected stratum")
    return rows


def prepare(server, baseline=None):
    rows = selected()
    refs = {v["case"]:v for v in map(json.loads, LOCAL.read_bytes().splitlines())}
    replies = h.call(server, [json.loads(message(r)) for r in rows])
    jobs = []
    counts = Counter()
    for r in rows:
        op, case = r["op"], r["id"]
        reply = replies[case]
        env = reply["structuredContent"]
        if baseline:
            old = baseline[case]["structuredContent"]
            if (any(old[k] != env[k] for k in ("result","status","warnings"))
                    or old["receipt"]["evidence"] != env["receipt"]["evidence"]):
                raise ValueError(("Guards or values changed", case))
        a = assessment(env)
        args = r["params"]["arguments"]
        field = h.FIELDS[op]
        verdict = a["verdict"]
        summary = reply["content"][0]["text"]
        if (a["field"] != "/"+field or a["target_relative_error"] != args["target_relative_error"]
                or not summary.startswith(f"Accuracy of /{field}: {verdict}")):
            raise ValueError(case)
        with h.mp.workdps(120):
            met = bool(h.oracle(op, args, env["result"][field]))
        if met != refs[case]["met"] or (verdict != "inconclusive" and (verdict=="satisfied") != met):
            raise ValueError((case, a, met))
        counts[op, verdict] += 1
        view = {k:env[k] for k in ("operator","status","result","trust","warnings","receipt")}
        body = h.PROMPT+json.dumps([r["params"],view], ensure_ascii=False, allow_nan=False)
        for arm, q in zip(h.ARMS, (body, summary+"\n"+body)):
            jobs.append((dict(case=case, op=op, arm=arm, verdict=verdict, met=met,
                              sha256=hashlib.sha256(q.encode()).hexdigest()), q))
    print(counts, flush=True)
    random.Random(300801).shuffle(jobs)
    return jobs


def regression(server, path):
    """Recheck all 300 cases, including the archived timing trial labels."""
    rows = panel()
    refs = {r["case"]: r for r in map(json.loads, LOCAL.read_bytes().splitlines())}
    records = {r["case"]: r["checks"] for r in map(json.loads, path.read_bytes().splitlines())}
    if set(records) != {r["id"] for r in selected()}:
        raise ValueError("Wrong timing stratum")
    replies = h.call(server, [json.loads(message(r)) for r in rows])
    counts = Counter()
    for r in rows:
        case, op = r["id"], r["op"]
        env = replies[case]["structuredContent"]
        a = assessment(env)
        if case in records:
            old, proof, final = records[case]
            if (a != final or old["verdict"] != "inconclusive"
                    or proof["verdict"] not in ("inconclusive", a["verdict"])):
                raise ValueError(("Timing result changed", case))
        if a:
            with h.mp.workdps(120):
                met = bool(h.oracle(op, r["params"]["arguments"], env["result"][h.FIELDS[op]]))
            if (refs[case]["met"] != met or
                    (a["verdict"] != "inconclusive" and (a["verdict"]=="satisfied") != met)):
                raise ValueError((case, a, met))
        elif not refs[case]["error"] or env["error"]["code"] != "E.NUMERICAL.RANK_UNRELIABLE":
            raise ValueError(("Unexpected stop", case))
        counts[a.get("verdict", "error")] += 1
    print(counts)


def measure(paths, out):
    rows = selected()
    random.Random(300801).shuffle(rows)
    with ExitStack() as stack:
        procs = [stack.enter_context(subprocess.Popen([path], stdin=subprocess.PIPE,
                 stdout=subprocess.PIPE)) for path in paths]
        for proc in procs:
            for r in rows[:6]:
                run(proc, message(r))
        with out.open("x") as f:
            for i, r in enumerate(rows):
                data = message(r)
                times = [[], [], []]
                results = [None]*3
                for rep in range(3):
                    for offset in range(3):
                        k = (i+rep+offset)%3
                        elapsed, env = run(procs[k], data)
                        times[k].append(elapsed)
                        if results[k] and results[k] != assessment(env):
                            raise ValueError("Unstable assessment")
                        results[k] = assessment(env)
                print(json.dumps(dict(case=r["id"], ns=times, checks=results)), file=f)
        for proc in procs:
            proc.stdin.close()
            if proc.wait(timeout=30):
                raise RuntimeError("MCP failure")
    stats(out)


def stats(path):
    data = list(map(json.loads, path.read_bytes().splitlines()))
    if len(data)!=60 or {v["case"] for v in data} != {r["id"] for r in selected()}:
        raise ValueError("Incomplete timing data")
    for k, name in enumerate(["baseline","P3","P3+P2"]):
        ms = [median(v["ns"][k])/1e6 for v in data]
        print(name, "total, median, p95, max ms", sum(ms), median(ms), sorted(ms)[56], max(ms))
        print(Counter(v["checks"][k]["verdict"] for v in data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", default=SERVER)
    parser.add_argument("--before", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", type=Path, help="120 paid requests, no retries")
    mode.add_argument("--replay", type=Path)
    mode.add_argument("--measure", nargs=3, metavar=("BASE","P3","OUTPUT"))
    mode.add_argument("--stats", type=Path)
    mode.add_argument("--regression", type=Path, help="Timing JSONL for full 300-case validation")
    args = parser.parse_args()
    if args.stats:
        stats(args.stats)
    elif args.regression:
        regression(args.server, args.regression)
    elif args.measure:
        base, p3, out = args.measure
        measure([base, p3, args.server], Path(out))
    else:
        jobs = prepare(args.server, json.loads(args.before.read_bytes()) if args.before else None)
        if args.live:
            with args.live.open("x", encoding="utf8") as out, ThreadPoolExecutor(max_workers=3) as pool:
                for row in pool.map(request, jobs):
                    print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
        path = args.live or args.replay
        if path:
            score(list(map(json.loads, path.read_bytes().splitlines())), jobs)
