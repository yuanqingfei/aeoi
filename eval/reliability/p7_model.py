"""P7 model trial. Offline unless --live is given explicitly."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import random
import subprocess

from blind_model import request, score
import holdout as h
from p7_measure import ROOT, SERVER, call, check, frozen, message


def compact(obj):
    if isinstance(obj,list):
        return [compact(x) for x in obj]
    if not isinstance(obj,dict):
        return obj
    data = obj.get("data")
    if isinstance(data,list) and "shape" in obj and len(data)>100 and data.count(0)>len(data)/2:
        fields = {k:v for k,v in obj.items() if k!="data"}
        return dict(fields,nonzero=[[i,x] for i,x in enumerate(data) if x!=0])
    return {k:compact(v) for k,v in obj.items()}


def prepare():
    panel = frozen()
    refs = {v["case"]:v for v in map(json.loads,ROOT.read_bytes().splitlines())}
    if panel.keys()!=refs.keys():
        raise ValueError("Missing reference")
    jobs = []
    with subprocess.Popen([SERVER],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        for case,row in panel.items():
            ref = refs[case]
            _, (env, summary) = call(proc,message(row))
            a = check(env)
            if not a or a != ref["assessment"] or ref["changed"]:
                raise ValueError(case)
            verdict = a["verdict"]
            if not summary.startswith(f"Accuracy of {a['field']}: {verdict}"):
                raise ValueError(case)
            view = {k:env[k] for k in ("operator","status","result","trust","warnings","receipt")}
            body = h.PROMPT+"若数组使用 nonzero，每项为[从0开始的行优先下标,值]，未列元素为零。"
            body += json.dumps(compact([row["params"],view]),ensure_ascii=False,
                               allow_nan=False,separators=(",",":"))
            for arm,q in zip(h.ARMS,(body,summary+"\n"+body)):
                jobs.append((dict(case=case,op=row["op"],arm=arm,verdict=verdict,
                                  met=ref["met"],sha256=hashlib.sha256(q.encode()).hexdigest()),q))
        proc.stdin.close()
        if proc.wait(timeout=30):
            raise RuntimeError("MCP failure")
    if len(jobs)!=1008 or len({m["sha256"] for m,q in jobs})!=len(jobs):
        raise ValueError("Trial set")
    random.Random(70504).shuffle(jobs)
    print(len(jobs),max(len(q) for m,q in jobs),flush=True)
    return jobs


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live",type=Path,help="1008 paid API calls, no retries")
    mode.add_argument("--replay",type=Path)
    args = parser.parse_args()
    jobs = prepare()
    if args.live:
        failures = 0
        with args.live.open("x",encoding="utf8") as out, ThreadPoolExecutor(max_workers=8) as pool:
            for i,row in enumerate(pool.map(request,jobs),1):
                print(json.dumps(row,ensure_ascii=False),file=out,flush=True)
                failures += "failure" in row
                if i%100==0:
                    print(i,failures,flush=True)
    if args.live or args.replay:
        score(list(map(json.loads,(args.live or args.replay).read_bytes().splitlines())),jobs)
