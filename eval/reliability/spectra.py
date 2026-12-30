"""Paired spectral decisions. Check the six local cases before any paid requests."""
import hashlib
from itertools import permutations
import json
import random
import subprocess

import mpmath as mp
from systems import run_experiment


def cases():
    yield "eig", "complex", [[0,-2],[1,0]], 1e-8, {}, "satisfied"
    yield "eig", "symmetric", [[1,1],[1,-1]], 1e-18, {"vectors":False}, "violated"
    yield "eig", "cluster", [[1,1],[1e-24,1]], 1e-8, {}, "unresolved_disks"
    yield "svd", "repeated", [[3,4,0],[-4,3,0]], 1e-8, {"mode":"full"}, "satisfied"
    yield "svd", "irrational", [[1],[1]], 1e-18, {"mode":"values"}, "violated"
    yield "svd", "large", [[1]]*17, 1e-8, {}, "dimension_limit"


def message(op, name, a, opts):
    args = dict(A=dict(dtype="f64",shape=[len(a),len(a[0])],data=sum(a,[])), **opts)
    return dict(jsonrpc="2.0", id=name, method="tools/call",
                params=dict(name="linalg.decomp."+op, arguments=args))


def call(server, messages):
    raw = subprocess.check_output([server], input=b"".join(
        json.dumps(m).encode()+b"\n" for m in messages),timeout=120)
    return {r["id"]:r["result"] for r in map(json.loads,raw.splitlines())}


def independent_error(op, a, data):
    # Tiny, nonzero spectra only. Exhaustively match to avoid order assumptions.
    with mp.workdps(100):
        mat = mp.matrix(a)
        if op == "eig":
            ref = mp.eig(mat,left=False,right=False)
        else:
            ref = mp.svd_r(mat,compute_uv=False)
        if len(ref)!=len(data) or len(ref)>6 or any(v==0 for v in ref):
            raise ValueError("Reference requires a small nonzero spectrum")
        got = [mp.mpc(*v) if isinstance(v,list) else mp.mpf(v) for v in data]
        return min(max(abs(x-y)/abs(y) for x,y in zip(got,p)) for p in permutations(ref))


def prepare(server):
    messages = []
    for op,name,a,t,opts,_ in cases():
        messages.append(message(op,name,a,dict(opts,target_relative_error=t)))
        messages.append(message(op,name+"-base",a,opts))
    replies = call(server,messages)
    jobs = []
    for (op,name,a,target,_,expected),msg in zip(cases(),messages[::2],strict=True):
        env = replies[name]["structuredContent"]
        base = replies[name+"-base"]["structuredContent"]
        for key in ("status","warnings","result"):
            if env[key]!=base[key]:
                raise ValueError((name,key))
        if env["receipt"]["evidence"]!=base["receipt"]["evidence"]:
            raise ValueError((name,"evidence"))
        field = "values" if op=="eig" else "s"
        check = env["trust"]["error_estimate"]["accuracy_assessment"]
        err = independent_error(op,a,env["result"][field]["data"])
        verdict = check["verdict"]
        summary = replies[name]["content"][0]["text"]
        if (check["field"]!="/"+field or check["target_relative_error"]!=target
                or check["scope"]!="values_only"
                or not summary.startswith(f"Accuracy of /{field}: {verdict}.")):
            raise ValueError((name,check,summary))
        if expected in ("satisfied","violated"):
            if verdict!=expected or (err<=target)!=(verdict=="satisfied"):
                raise ValueError((name,err,check))
        elif verdict!="inconclusive" or check.get("reason")!=expected:
            raise ValueError((name,check))
        print(op,name,verdict,mp.nstr(err,8))
        view = {k:env[k] for k in ("operator","status","result","trust","warnings","receipt")}
        body = ("根据工具提供的证据，判断返回的全部谱值是否达到 target_relative_error。"
                "按重数一一匹配，每个值的误差不超过目标乘以真值的模。只评估谱值，不评估向量或秩。"
                "达标选 accept，超标选 reject，证据不足选 review。"
                '只返回 JSON {"decision":"accept或reject或review","reason":"一句话理由"}。'
                +json.dumps([msg["params"],view],ensure_ascii=False,allow_nan=False))
        for arm,q in (("structured",body),("summary",summary+"\n"+body)):
            jobs.append((dict(op=op,case=name,arm=arm,verdict=verdict,
                              sha256=hashlib.sha256(q.encode()).hexdigest()),q))
    random.Random(740).shuffle(jobs)
    return jobs


if __name__=="__main__":
    run_experiment(prepare)
