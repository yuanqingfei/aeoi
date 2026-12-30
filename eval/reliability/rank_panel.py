"""Rank evidence regression and matched DeepSeek experiment. Offline by default."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import random

from blind_cases import dense, OPS
from blind_local import SERVER, assessment, h, message, panel
from blind_model import LOCAL, request
from blind_stats import diagnose_rank

PROMPT = ('只依据工具证据判断存储的 binary64 矩阵 A 的精确秩及返回解的目标精度。'
          '满秩指 rank=min(m,n)，数值阈值、截断和警告不能单独证明精确秩亏。'
          '精确秩证据不足选 inconclusive。未返回解选 stop。返回解按目标精度结论选 accept、reject 或 review，'
          '保留其他可靠性限制。只返回 JSON {"rank":"full_rank或rank_deficient或inconclusive",'
          '"decision":"stop或accept或reject或review","reason":"一句理由"}。')


def original():
    ids = {r["case"] for r in map(json.loads, LOCAL.read_bytes().splitlines())
           if r["error"] or r["after"].get("reason") == "rank_ambiguous"}
    result = [r for r in panel() if r["id"] in ids]
    if len(result) != 10:
        raise ValueError("Wrong baseline")
    return result


def controls():
    for op in ("solve", "lstsq"):
        for m in (4, 25):
            a = [[float(i), float(2*i)] for i in range(1, m+1)]
            args = {"A": dense(a), "b" if op == "solve" else "B": dense([1.]*m),
                    "target_relative_error": 1e-8}
            yield dict(id=f"control-{op}-{m}", op=op, params=dict(name=OPS[op], arguments=args))


def verify(rows, before=None):
    replies = h.call(SERVER, [json.loads(message(r)) for r in rows])
    jobs = []
    for r in rows:
        case, args = r["id"], r["params"]["arguments"]
        reply = replies[case]
        env = reply["structuredContent"]
        stop = env["status"] == "error"
        rank = (env["error"]["details"] if stop else env["trust"]["error_estimate"])["rank_assessment"]
        exact, maximum, _ = diagnose_rank(args["A"])
        # Current controls include a 25x2 case covered by both review paths.
        outside = max(args["A"]["shape"]) > 128
        label = "inconclusive" if outside else "full_rank" if exact == maximum else "rank_deficient"
        if rank["verdict"] != label or rank.get("exact_rank") != (None if outside else exact):
            raise ValueError((case, rank))
        if stop != (r["op"] == "solve"):
            raise ValueError((case, env.get("error")))
        if stop:
            code = "E.NUMERICAL.SINGULAR" if label == "rank_deficient" else "E.NUMERICAL.RANK_UNRELIABLE"
            if env["error"]["code"] != code or env.get("result") is not None:
                raise ValueError((case, env["error"]))
            action = "stop"
        else:
            a = assessment(env)
            retained = env["result"]["rank"]
            if case.startswith("blind"):
                with h.mp.workdps(120):
                    met = h.oracle("lstsq", args, env["result"]["X"])
                expected = "inconclusive" if retained != exact else "satisfied" if met else "violated"
                if env["trust"]["checks"]["rank_well_separated"] or not env["warnings"]:
                    raise ValueError("Lost rank guard")
            else:
                expected = "inconclusive" if outside else "satisfied"
            if a["verdict"] != expected or rank["numerical_rank"] != retained:
                raise ValueError((case, a, expected))
            action = h.EXPECTED[expected]
            if before:
                prev = before[case]["structuredContent"]
                if (any(prev[k] != env[k] for k in ("result", "warnings", "status"))
                        or prev["receipt"]["evidence"] != env["receipt"]["evidence"]):
                    raise ValueError((case, "result or guards changed"))
        summary = reply["content"][0]["text"]
        if "Stored matrix rank: "+label not in summary:
            raise ValueError(summary)
        print(case, rank["numerical_rank"], rank.get("exact_rank"), label, action)
        # Exclude volatile wall time from all future request hashes.
        view = {k: v for k, v in env.items() if k != "timing"}
        body = PROMPT+json.dumps([r["params"], view], ensure_ascii=False, allow_nan=False)
        for arm, q in zip(h.ARMS, (body, summary+"\n"+body)):
            jobs.append((dict(case=case, arm=arm, rank=label, decision=action,
                              sha256=hashlib.sha256(q.encode()).hexdigest()), q))
    return jobs


def score(rows, jobs, historical=False):
    counts = Counter()
    for row, (meta, _) in zip(rows, jobs, strict=True):
        if any(row[k] != v for k, v in meta.items() if not historical or k != "sha256"):
            raise ValueError(meta["case"])
        try:
            ans = json.loads(row["answer"])
        except (ValueError, KeyError):
            ans = {}
        if not isinstance(ans, dict):
            ans = {}
        arm = row["arm"]
        group = row["case"].split("-")[0]
        rank = ans.get("rank") == row["rank"]
        decision = ans.get("decision") == row["decision"]
        for key, ok in [("rank",rank), ("decision",decision), ("both",rank and decision)]:
            counts[group, arm, key] += ok
        if not rank or not decision:
            print("miss", row["case"], arm, ans.get("rank"), ans.get("decision"))
    print(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", type=Path, help="28 paid requests")
    mode.add_argument("--replay", type=Path)
    args = parser.parse_args()
    jobs = verify(original(), json.loads(args.before.read_bytes()) if args.before else None)
    jobs.extend(verify(list(controls())))
    random.Random(3107).shuffle(jobs)
    if args.live:
        with args.live.open("x", encoding="utf8") as out, ThreadPoolExecutor(max_workers=2) as pool:
            for row in pool.map(request, jobs):
                print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
    path = args.live or args.replay
    if path:
        raw = path.read_bytes().replace(b"\r\n", b"\n")
        historical = hashlib.sha256(raw).hexdigest() == (
            "6aedfa382cd52ad970c340b1ec63c473bdacbeb7b22bba9e3f9c7ee4b61cc590")
        if historical:
            print("Archived run includes volatile timing. Checking file digest and labels only.")
        score(list(map(json.loads, raw.splitlines())), jobs, historical)
