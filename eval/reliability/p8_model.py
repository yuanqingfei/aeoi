"""Frozen P8 model comparison. Build/replay offline unless --live is explicit."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import time
import urllib.error
import urllib.request

import holdout as h
from p7_measure import SERVER, call, check, message
from p7_model import compact
from p8_measure import LOCAL, panel

MODELS = ("deepseek-flash","deepseek-v4-pro")
PROMPT = (h.PROMPT+"若数组使用 nonzero，每项为[从0开始的行优先下标,值]，未列元素为零。"
          "对于 lstsq，decision 只判断原始未截断最小范数问题的目标精度。"
          "另在同一 JSON 中加 cutoff 字段，仅按 rank_assessment.cutoff_review 证明判断保留秩与阈值是否一致，"
          "一致填 consistent，不一致填 inconsistent，缺失或证据不足填 unknown。")


def prepare(server=SERVER):
    inputs = panel()
    refs = {r["case"]:r for r in map(json.loads,LOCAL.read_bytes().splitlines())}
    if inputs.keys()!=refs.keys():
        raise ValueError("Missing references")
    jobs = []
    with subprocess.Popen([server],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        for case,row in inputs.items():
            _,(env,summary) = call(proc,message(row))
            a = check(env)
            if a!=refs[case]["assessment"]:
                raise ValueError(case)
            if not a:
                if env["status"]!="error":
                    raise ValueError(case)
                continue
            if not summary.startswith(f"Accuracy of {a['field']}: {a['verdict']}"):
                raise ValueError(case)
            view = {k:env[k] for k in ("operator","status","result","trust","warnings","receipt")}
            body = PROMPT+json.dumps(compact([row["params"],view]),ensure_ascii=False,
                                     allow_nan=False,separators=(",",":"))
            for arm,q in zip(h.ARMS,(body,summary+"\n"+body)):
                for model in MODELS:
                    jobs.append((dict(case=case,arm=arm,requested=model,
                                      sha256=hashlib.sha256(q.encode()).hexdigest()),q))
        proc.stdin.close()
        if proc.wait(timeout=30):
            raise RuntimeError("Server failed")
    if len(jobs)!=4032 or len({m["sha256"] for m,q in jobs})!=2016:
        raise ValueError("Unexpected job set")
    random.Random(81008).shuffle(jobs)
    print("requests, total/max chars",len(jobs),sum(len(q) for m,q in jobs),
          max(len(q) for m,q in jobs),flush=True)
    return jobs


def request(job):
    meta,q = job
    body = dict(model=meta["requested"],temperature=0,max_tokens=256,
                thinking={"type":"disabled"},response_format={"type":"json_object"},
                messages=[dict(role="user",content=q)])
    req = urllib.request.Request("https://api.deepseek.com/chat/completions",json.dumps(body).encode(),
          {"Content-Type":"application/json","Authorization":"Bearer "+os.environ["DEEPSEEK_API_KEY"]})
    start = time.monotonic()
    try:
        with urllib.request.urlopen(req,timeout=90) as resp:
            data = json.load(resp)
        item = data["choices"][0]
        return dict(**meta,model=data["model"],answer=item["message"]["content"],
                    finish=item.get("finish_reason"),usage=data["usage"],
                    seconds=round(time.monotonic()-start,3))
    except urllib.error.HTTPError as exc:
        return dict(**meta,failure="HTTP"+str(exc.code))
    except Exception as exc:
        return dict(**meta,failure=type(exc).__name__)


def live(path,jobs):
    if not os.environ.get("DEEPSEEK_API_KEY"):
        raise ValueError("Missing API key")
    counts = Counter()
    blocked = set()
    # Exclusive creation and a single pass. Never resubmit failed requests.
    with path.open("x",encoding="utf8") as out, ThreadPoolExecutor(max_workers=20) as pool:
        it = iter(jobs)
        pending = set()
        while True:
            while len(pending)<20:
                job = next(it,None)
                if job is None:
                    break
                if job[0]["requested"] in blocked:
                    print(json.dumps(dict(**job[0],failure="not_sent")),file=out,flush=True)
                    continue
                pending.add(pool.submit(request,job))
            if not pending:
                break
            done = next(as_completed(pending))
            pending.remove(done)
            r = done.result()
            print(json.dumps(r,ensure_ascii=False),file=out,flush=True)
            key = (r["requested"],r.get("failure",r.get("model")))
            counts[key] += 1
            if r.get("failure") in ("HTTP400","HTTP401","HTTP402","HTTP403","HTTP404","HTTP422") and counts[key]>=3:
                blocked.add(r["requested"])
            if sum(counts.values()) in (20,60,100) or sum(counts.values())%400==0:
                print(sum(counts.values()),counts,flush=True)
    print(counts)


def replay(path,jobs):
    expected = {(m["case"],m["requested"],m["arm"]):m for m,q in jobs}
    rows = list(map(json.loads,path.read_bytes().splitlines()))
    for r in rows:
        meta = expected.pop((r["case"],r["requested"],r["arm"]))
        if any(r[k]!=v for k,v in meta.items()):
            raise ValueError(meta)
    if expected:
        raise ValueError("Incomplete log")
    print("verified",len(rows),Counter((r["requested"],r.get("failure",r.get("model"))) for r in rows))


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live",type=Path,help="Up to 2016 paid requests per model")
    mode.add_argument("--replay",type=Path)
    parser.add_argument("--replay-server",type=Path,help="Original P8 MCP binary for offline replay only")
    args = parser.parse_args()
    if args.replay_server and not args.replay:
        parser.error("--replay-server requires --replay")
    jobs = prepare(args.replay_server or SERVER)
    if args.live:
        live(args.live,jobs)
    if args.live or args.replay:
        replay(args.live or args.replay,jobs)
