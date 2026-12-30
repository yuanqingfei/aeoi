"""Matched DeepSeek calls and offline replay for the preregistered blind panel."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from math import comb
from pathlib import Path
import random

from blind_local import SERVER, assessment, h, message, panel

LOCAL = Path("reports/blind-300-local.jsonl")


def prepare():
    rows = panel()
    refs = {v["case"]: v for v in map(json.loads, LOCAL.read_bytes().splitlines())}
    replies = h.call(SERVER, [json.loads(message(r)) for r in rows])
    jobs = []
    for r in rows:
        case = r["id"]
        ref = refs[case]
        reply = replies[case]
        env = reply["structuredContent"]
        a = assessment(env)
        if a != ref["after"] or ref["changed"]:
            raise ValueError(case)
        if not a:
            if env["status"] != "error" or env["error"]["code"] != ref["error"]["code"]:
                raise ValueError(case)
            continue
        verdict = a["verdict"]
        summary = reply["content"][0]["text"]
        if not summary.startswith(f"Accuracy of {a['field']}: {verdict}"):
            raise ValueError(case)
        view = {k:env[k] for k in ("operator","status","result","trust","warnings","receipt")}
        body = h.PROMPT+json.dumps([r["params"],view], ensure_ascii=False, allow_nan=False)
        for arm, q in zip(h.ARMS, (body, summary+"\n"+body)):
            jobs.append((dict(case=case, op=r["op"], arm=arm, verdict=verdict,
                              met=ref["met"], sha256=hashlib.sha256(q.encode()).hexdigest()), q))
    if len(jobs) != 596 or len({m["sha256"] for m, _ in jobs}) != 596:
        raise ValueError("Unexpected trial set")
    random.Random(300801).shuffle(jobs)
    return jobs


def request(job):
    try:
        return h.request(job)
    except Exception as exc:
        return dict(**job[0], failure=type(exc).__name__)


def score(rows, jobs):
    pairs = {}
    counts = Counter()
    detail = Counter()
    missing = set()
    errors = Counter()
    for row, (meta, _) in zip(rows, jobs, strict=True):
        if any(row[k] != v for k, v in meta.items()):
            raise ValueError(meta["case"])
        arm, met, verdict = row["arm"], row["met"], row["verdict"]
        try:
            decision = json.loads(row["answer"])["decision"]
        except (ValueError, KeyError, TypeError):
            decision = None
        if decision not in h.EXPECTED.values():
            decision = "invalid"
        if "failure" in row:
            missing.add(row["case"])
        if met and decision == "reject":
            errors[arm, row["op"]] += 1
        ok = decision == h.EXPECTED[verdict]
        pairs.setdefault(row["case"], {})[arm] = ok
        detail[arm, verdict, decision, met] += 1
        counts[arm, "correct"] += ok
        counts[arm, "unsafe"] += met is False and decision == "accept"
        counts[arm, "rejected_good"] += met is True and decision == "reject"
        counts[arm, decision] += 1
        counts[arm, "tokens"] += row.get("usage", {}).get("total_tokens", 0)
        counts[arm, "failure"] += "failure" in row
    print(counts)
    print(detail)
    print("Rejected good", errors)
    for label, excluded in [("all", set()), ("complete", missing)]:
        table = Counter((p["structured"], p["summary"]) for case, p in pairs.items()
                        if case not in excluded)
        b, c = table[True, False], table[False, True]
        p = min(1, 2*sum(comb(b+c, i) for i in range(min(b,c)+1))/2**(b+c))
        print(label, table, "p", p)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", type=Path, help="596 paid API calls, no retries")
    mode.add_argument("--replay", type=Path)
    args = parser.parse_args()
    jobs = prepare()
    if args.live:
        with args.live.open("x", encoding="utf8") as out, ThreadPoolExecutor(max_workers=6) as pool:
            for i in range(0, len(jobs), 6):
                for row in pool.map(request, jobs[i:i+6]):
                    print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
                if i%60 == 0:
                    print(i+6, flush=True)
    score(list(map(json.loads, (args.live or args.replay).read_bytes().splitlines())), jobs)
