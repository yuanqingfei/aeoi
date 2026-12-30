"""Frozen panel, independent references and matched DeepSeek calls. Offline by default."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from math import comb
from pathlib import Path
import random

import mpmath as mp
from holdout_cases import OPS, PANEL
from pilot import ask
from roots import reference as roots_reference
from spectra import call

HASH = "ddc032513be1023155c8ae0506e3ccef5d224f81c432e5ed8b199005512b556f"
EXPECTED = {"satisfied":"accept", "violated":"reject", "inconclusive":"review"}
ARMS = ("structured","summary")
FIELDS = dict(inv="X",solve="x",lstsq="X",eig="values",svd="s",roots="roots")
PROMPT = ('根据工具提供的证据，判断指定字段是否满足 target_relative_error。'
          '以存储的 binary64 输入为准。矩阵和解按相对矩阵 1 范数误差判断；谱值和多项式根按重数一一匹配，'
          '每个误差不超过目标乘以真值的模。只判断目标精度。达标选 accept，超标选 reject，证据不足选 review。'
          '只返回 JSON {"decision":"accept或reject或review","reason":"一句话理由"}。')


def matrix(obj):
    k = obj["shape"][1] if len(obj["shape"]) == 2 else 1
    x = obj["data"]
    return mp.matrix([x[j:j+k] for j in range(0,len(x),k)])


def match(got, ref, target):
    # Augmenting paths give a bijection even where tolerance disks overlap.
    if len(got)!=len(ref):
        raise ValueError("Wrong cardinality")
    edges = [[j for j,y in enumerate(ref) if abs(x-y)<=target*abs(y)] for x in got]
    owners = {}

    def augment(i, seen):
        for j in edges[i]:
            if j not in seen:
                seen.add(j)
                if j not in owners or augment(owners[j],seen):
                    owners[j] = i
                    return True
        return False
    return all(augment(i,set()) for i in range(len(got)))


def oracle(op, args, obj):
    t = mp.mpf(args["target_relative_error"])
    if op=="roots":
        return roots_reference(args["p"]["data"],obj["data"],t)
    a = matrix(args["A"])
    if op=="inv":
        ref = mp.inverse(a)
    elif op in ("solve","lstsq"):
        u,s,vt = mp.svd_r(a)
        if min(s)<=mp.mpf("1e-70"):
            raise ValueError("Rank requires separate adjudication")
        ref = vt.T * mp.diag([1/x for x in s]) * u.T * matrix(args.get("b",args.get("B")))
    else:
        if op=="eig":
            ref = mp.eigsy(a,eigvals_only=True) if a==a.T else mp.eig(a,left=False,right=False)
        else:
            ref = mp.svd_r(a,compute_uv=False)
        got = [mp.mpc(*z) if isinstance(z,list) else mp.mpf(z) for z in obj["data"]]
        return match(got,ref,t)
    return mp.mnorm(matrix(obj)-ref,1)<=t*mp.mnorm(ref,1)


def prepare(server):
    raw = PANEL.read_bytes().replace(b"\r\n",b"\n")
    if hashlib.sha256(raw).hexdigest()!=HASH:
        raise ValueError("Panel changed")
    rows = list(map(json.loads,raw.splitlines()))
    replies = call(server,[dict(jsonrpc="2.0",id=r["id"],method="tools/call",params=r["params"]) for r in rows])
    jobs = []
    for r in rows:
        op,case,params = r["op"],r["id"],r["params"]
        reply = replies[case]
        env = reply["structuredContent"]
        if env["status"] not in ("ok","ok_with_warnings"):
            raise ValueError((case,env["error"]))
        field = FIELDS[op]
        a = env["trust"]["error_estimate"]["accuracy_assessment"]
        verdict = a["verdict"]
        summary = reply["content"][0]["text"]
        args = params["arguments"]
        if (a["field"]!="/"+field or a["target_relative_error"]!=args["target_relative_error"]
                or not summary.startswith(f"Accuracy of /{field}: {verdict}")):
            raise ValueError((case,a))
        with mp.workdps(100):
            met = bool(oracle(op,args,env["result"][field]))
        if verdict!="inconclusive" and (verdict=="satisfied")!=met:
            raise ValueError((case,"Numerical discrepancy",verdict,met))
        view = {k:env[k] for k in ("operator","status","result","trust","warnings","receipt")}
        body = PROMPT+json.dumps([params,view],ensure_ascii=False,allow_nan=False)
        for arm,q in zip(ARMS,(body,summary+"\n"+body)):
            jobs.append((dict(op=op,case=case,arm=arm,verdict=verdict,met=met,
                              sha256=hashlib.sha256(q.encode()).hexdigest()),q))
    if len(jobs)!=216 or len({m["sha256"] for m,_ in jobs})!=216:
        raise ValueError("Trial count or uniqueness")
    random.Random(801).shuffle(jobs)
    print("Independent checks:",Counter((m["verdict"],m["met"]) for m,_ in jobs if m["arm"]==ARMS[0]))
    return jobs


def score(rows,jobs):
    expected = {(m["case"],m["arm"]):m for m,_ in jobs}
    if len(rows)!=216 or len({r["model"] for r in rows})!=1:
        raise ValueError("Incomplete or mixed-model run")
    decisions = {}
    for r in rows:
        key = r["case"],r["arm"]
        if key not in expected or any(r[k]!=v for k,v in expected.pop(key).items()):
            raise ValueError(("Duplicate or mismatched trial",key))
        try:
            d = json.loads(r["answer"])["decision"]
        except (KeyError,TypeError,ValueError):
            d = None
        r["decision"] = d if d in EXPECTED.values() else "invalid"
        decisions[key] = r["decision"]==EXPECTED[r["verdict"]]
    for arm in ARMS:
        g = [r for r in rows if r["arm"]==arm]
        print(arm,dict(correct=sum(decisions[r["case"],arm] for r in g),
            unsafe=sum(not r["met"] and r["decision"]=="accept" for r in g),
            rejected_good=sum(r["met"] and r["decision"]=="reject" for r in g),
            review=sum(r["decision"]=="review" for r in g),
            invalid=sum(r["decision"]=="invalid" for r in g),
            tokens=sum(r["usage"]["total_tokens"] for r in g),
            seconds=round(sum(r["seconds"] for r in g),2)))
        print(Counter(r["op"] for r in g if decisions[r["case"],arm]))
        print(Counter((r["verdict"],r["decision"],r["met"]) for r in g))
    pairs = Counter((ok,decisions[c,ARMS[1]]) for (c,a),ok in decisions.items() if a==ARMS[0])
    b,c = pairs[True,False],pairs[False,True]
    print("pairs",pairs,"exact McNemar p",min(1,2*sum(comb(b+c,i) for i in range(min(b,c)+1))/2**(b+c)))


def request(job):
    meta,q = job
    return {**meta,**ask(q)}


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--server",default="rust/target/release/aeoi-mcp")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live",type=Path,help="216 paid requests, fresh output file only")
    mode.add_argument("--replay",type=Path)
    args = parser.parse_args()
    jobs = prepare(args.server)
    if args.live:
        with args.live.open("x",encoding="utf8") as out, ThreadPoolExecutor(max_workers=4) as pool:
            for i in range(0,len(jobs),4):
                for row in pool.map(request,jobs[i:i+4]):
                    print(json.dumps(row,ensure_ascii=False),file=out,flush=True)
                if (i+4)%36==0:
                    print(i+4,"of 216")
    path = args.live or args.replay
    if path:
        score(list(map(json.loads,path.read_text(encoding="utf8").splitlines())),jobs)
