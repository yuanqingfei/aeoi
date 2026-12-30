"""Paired decisions for solve and lstsq. Local by default. No model-generated code."""
import argparse
from fractions import Fraction as F
import hashlib
import json
from pathlib import Path
import random
import subprocess

from pilot import ask, exact_inverse


def cases():
    # References are for the stored values, independent of the implementation.
    for n in (9, 13):
        a = [[1/(i+j+1) for j in range(n)] for i in range(n)]
        yield "solve", f"H{n}", a, [1]+[0]*(n-1), {}, [r[0] for r in exact_inverse(a)]
    yield "solve", "large", [[1]]*17, list(range(17)), {}, "dimension_limit"
    # x+y=2, y+z=2, x-y+z=0 (orthogonality to the null space).
    yield "lstsq", "wide", [[1,1,0],[0,1,1]], [2,2], {}, [F(2,3),F(4,3),F(2,3)]
    # At this target even the closest binary64 to 1/3 misses.
    yield "lstsq", "tall", [[1],[1],[1]], [0,1,0], {"target_relative_error":1e-17}, [F(1,3)]
    yield "lstsq", "cut", [[1,0],[0,1e-6]], [1,1], {"tol":1e-3}, "rank_mismatch"


def verify(case, ref, env, target, field):
    assessment = env["trust"]["error_estimate"]["accuracy_assessment"]
    if isinstance(ref, str):
        expected = "inconclusive"
        if assessment.get("reason") != ref:
            raise ValueError((case, assessment))
    else:
        x = env["result"][field]["data"]
        error = sum(abs(F(v)-w) for v,w in zip(x,ref,strict=True))/sum(map(abs,ref))
        expected = "satisfied" if error <= F(target) else "violated"
        if assessment["relative_error_rounded"] != float(error):
            raise ValueError((case, error, assessment))
    if (assessment["verdict"] != expected or assessment["field"] != "/"+field
            or assessment["target_relative_error"] != target):
        raise ValueError((case, expected, assessment))
    return expected


def prepare(server):
    messages = []
    for op, name, a, b, opts, ref in cases():
        req = {"A": dict(dtype="f64", shape=[len(a),len(a[0])], data=sum(a,[])),
               "b" if op == "solve" else "B": dict(dtype="f64", shape=[len(b)], data=b),
               "target_relative_error":1e-8, **opts}
        params = dict(name="linalg.system."+op, arguments=req)
        messages.append(dict(jsonrpc="2.0", id=name, method="tools/call", params=params))
    raw = subprocess.check_output([server], input=b"".join(
        json.dumps(msg).encode()+b"\n" for msg in messages), timeout=90)
    replies = {r["id"]:r["result"] for r in map(json.loads,raw.splitlines())}
    jobs = []
    for (op,name,_,_,_,ref), msg in zip(cases(),messages,strict=True):
        env = replies[name]["structuredContent"]
        summary = replies[name]["content"][0]["text"]
        field = "x" if op == "solve" else "X"
        verdict = verify(name,ref,env,msg["params"]["arguments"]["target_relative_error"],field)
        if not summary.startswith(f"Accuracy of /{field}: {verdict}" + (" (" if verdict == "inconclusive" else ".")):
            raise ValueError(summary)
        view = {k:env[k] for k in ("operator","status","result","trust","warnings","receipt")}
        body = ("只判断返回的解是否满足 target_relative_error 指定的相对矩阵 1 范数误差要求。"
                "以 binary64 输入为准。达标选 accept，超标选 reject，证据不足选 review。"
                '只返回 JSON {"decision":"accept或reject或review","reason":"一句话理由"}。'
                + json.dumps([msg["params"],view],ensure_ascii=False,allow_nan=False))
        for arm,q in (("structured",body),("summary",summary+"\n"+body)):
            jobs.append((dict(op=op,case=name,arm=arm,verdict=verdict,
                              sha256=hashlib.sha256(q.encode()).hexdigest()),q))
        print(op,name,verdict)
    random.Random(740).shuffle(jobs)
    if len(jobs) != 12:
        raise ValueError("Expected twelve trials")
    return jobs


def score(rows,jobs):
    if len(rows)!=12 or len({r["model"] for r in rows})!=1:
        raise ValueError("Incomplete run or mixed models")
    outcomes = {"satisfied":"accept","violated":"reject","inconclusive":"review"}
    for row,(meta,_) in zip(rows,jobs,strict=True):
        if any(row[k]!=v for k,v in meta.items()):
            raise ValueError("Trial, prompt hash or verdict mismatch")
        try:
            actual = json.loads(row["answer"])["decision"]
        except (ValueError,TypeError,KeyError):
            actual = "invalid"
        row["correct"] = actual == outcomes[meta["verdict"]]
        print(meta["arm"],meta["case"],actual,row["correct"])
    for arm in ("structured","summary"):
        group = [r for r in rows if r["arm"]==arm]
        print(arm,sum(r["correct"] for r in group),"/6",sum(r["usage"]["total_tokens"] for r in group),"tokens")


def run_experiment(prepare_jobs):
    p = argparse.ArgumentParser()
    p.add_argument("--server",default="rust/target/release/aeoi-mcp")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--live",type=Path,help="New file, 12 paid requests")
    mode.add_argument("--replay",type=Path)
    args = p.parse_args()
    jobs = prepare_jobs(args.server)
    if len(jobs) != 12:
        raise ValueError("Expected twelve trials")
    if args.live:
        with args.live.open("x",encoding="utf8") as out:
            for meta,q in jobs:
                print(json.dumps({**meta,**ask(q)},ensure_ascii=False),file=out,flush=True)
    path = args.live or args.replay
    if path:
        score([json.loads(line) for line in path.read_text(encoding="utf8").splitlines()],jobs)


if __name__ == "__main__":
    run_experiment(prepare)
