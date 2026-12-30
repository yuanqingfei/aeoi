"""Paired root decisions, checked locally before the optional 12 calls."""
import hashlib
import inspect
import json
import random

import mpmath as mp
from spectra import call
from systems import run_experiment


def cases():
    yield "complex", [3, 0, 6], 1e-8, "satisfied"
    yield "zeros", [0, -2, 3, 0, 0], 0, "satisfied"
    yield "real", [1, 0, -2], 1e-18, "violated"
    yield "linear", [3, -1], 1e-18, "violated"
    yield "close", [1, -2, 1-3*2**-48], 1e-5, "satisfied"
    yield "large", [1]+[0]*16+[-1], 1e-8, "satisfied"


def message(name, p, target=None):
    args = dict(p=dict(dtype="f64", shape=[len(p)], data=p))
    if target is not None:
        args["target_relative_error"] = target
    return dict(jsonrpc="2.0", id=name, method="tools/call",
                params=dict(name="fit.poly.roots", arguments=args))


def reference(p, data, target):
    """At least 100-digit roots with bipartite matching, including exact zero roots."""
    with mp.workdps(max(100, mp.mp.dps)):
        coeffs = list(map(mp.mpf, p))
        while coeffs and coeffs[0] == 0:
            coeffs.pop(0)
        if not coeffs:
            raise ValueError("Zero polynomial")
        ref = []
        while coeffs[-1] == 0:
            ref.append(mp.mpf(0))
            coeffs.pop()
        if len(coeffs)>1:
            # mpmath 1.3 only accepted descending order.
            opts = {}
            if "asc" in inspect.signature(mp.polyroots).parameters:
                coeffs.reverse()
                opts["asc"] = True
            ref.extend(mp.polyroots(coeffs, maxsteps=1000, extraprec=160, **opts))
        if len(ref)!=len(data):
            raise ValueError("Wrong number of roots")
        edges = [[j for j,y in enumerate(ref) if abs(mp.mpc(*v)-y)<=target*abs(y)]
                 for v in data]
        owner = {}

        def match(i, seen):
            for j in edges[i]:
                if j not in seen:
                    seen.add(j)
                    if j not in owner or match(owner[j], seen):
                        owner[j] = i
                        return True
            return False

        return all(match(i,set()) for i in range(len(data)))


def prepare(server):
    messages = []
    for name,p,t,_ in cases():
        messages.extend([message(name,p,t),message(name+"-base",p)])
    replies = call(server,messages)
    jobs = []
    for (name,p,t,expected),msg in zip(cases(),messages[::2],strict=True):
        env = replies[name]["structuredContent"]
        base = replies[name+"-base"]["structuredContent"]
        summary = replies[name]["content"][0]["text"]
        if (any(env[k]!=base[k] for k in ("status","warnings","result"))
                or env["receipt"]["evidence"]!=base["receipt"]["evidence"]):
            raise ValueError((name, "changed result or diagnostics"))
        check = env["trust"]["error_estimate"]["accuracy_assessment"]
        verdict = check["verdict"]
        met = reference(p,env["result"]["roots"]["data"],t)
        if (check["field"]!="/roots" or check["target_relative_error"]!=t
                or not summary.startswith(f"Accuracy of /roots: {verdict}.")):
            raise ValueError((name,check,summary))
        if expected in ("satisfied","violated"):
            if verdict!=expected or met!=(verdict=="satisfied"):
                raise ValueError((name,met,check))
        elif verdict!="inconclusive" or check.get("reason")!=expected:
            raise ValueError((name,check))
        print(name,verdict,"reference meets target:",met)
        view = {k:env[k] for k in ("operator","status","result","trust","warnings","receipt")}
        body = ("根据工具提供的证据，判断返回的全部多项式根是否达到 target_relative_error。"
                "按重数一一匹配，每个根的误差不超过目标乘以真根的模。真零根要求精确为零。"
                "达标选 accept，超标选 reject，证据不足选 review。"
                '只返回 JSON {"decision":"accept或reject或review","reason":"一句话理由"}。'
                +json.dumps([msg["params"],view],ensure_ascii=False,allow_nan=False))
        for arm,q in (("structured",body),("summary",summary+"\n"+body)):
            jobs.append((dict(op="roots",case=name,arm=arm,verdict=verdict,
                              sha256=hashlib.sha256(q.encode()).hexdigest()),q))
    random.Random(740).shuffle(jobs)
    return jobs


if __name__ == "__main__":
    run_experiment(prepare)
