"""Local, read-only P10.1 probes at 81d91b8. Run at the repo root."""
import json
import subprocess
import sys
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_bytes())


def call(server, op, args):
    msg = dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(name=op,arguments=args))
    server.stdin.write(json.dumps(msg).encode()+b"\n")
    server.stdin.flush()
    return json.loads(server.stdout.readline())["result"]["structuredContent"]


def examples(server):
    for path in sorted(Path("examples").glob("*/request*.json")):
        op = path.parent.name
        env = call(server,op,load(path))
        ref = path.with_name("response.success.json" if path.name=="request.json" else path.name.replace("request.","response."))
        evidence = (env.get("receipt") or {}).get("evidence") or {}
        checks = (env.get("trust") or {}).get("checks") or {}
        fields = evidence.get("unreliable",[])
        warnings = [w for w in env.get("warnings",[]) if w["code"]=="W.EVIDENCE.POSTCONDITION_FAILED"]
        yield dict(id=op,request=path.name,status=env["status"],version=env["operator"]["version"],
                   expected=load(ref)["status"] if ref.exists() else None,
                   error=(env.get("error") or {}).get("code"),
                   target="target_relative_error" in load(path),
                   verdict=(((env.get("trust") or {}).get("error_estimate") or {}).get("accuracy_assessment") or {}).get("verdict"),
                   post=evidence.get("postconditions",{}),
                   claim=evidence.get("claim"),failed=evidence.get("failed",[]),
                   null=[k for k,v in evidence.get("postconditions",{}).items() if v is None],
                   diagnostics=sorted(set(checks)-set(evidence.get("postconditions",{}))),
                   fields=fields,warning_fields=[w.get("details",{}).get("unreliable",[]) for w in warnings])


def compose(server):
    plan = dict(steps=[dict(operator="optim.linear.intlinprog",arguments=load("examples/optim.linear.intlinprog/request.limit.json")),
                       dict(operator="linalg.matrix.norm",arguments=dict(x=None),
                            bindings=[dict(source=0, **{"from":"/x"},to="/x")])])
    r = call(server,"aeoi_compose",plan)
    yield dict(test="incumbent",status=r["status"],steps=len(r["steps"]),error=r.get("error"))
    for t in (1e-8,1e-18,None,"budget"):
        src = load("examples/linalg.matrix.inv/request.accuracy.json")
        if t is None:
            del src["target_relative_error"]
        elif t=="budget":
            n = 129
            src["A"] = dict(dtype="f64",shape=[n,n],data=[float(i==j) for i in range(n) for j in range(n)])
            src["target_relative_error"] = 1e-18
        else:
            src["target_relative_error"] = t
        plan = dict(steps=[dict(operator="linalg.matrix.inv",arguments=src),
                     dict(operator="linalg.matrix.norm",arguments=dict(x=None),
                          bindings=[dict(source=0, **{"from":"/X"},to="/x")])])
        r = call(server,"aeoi_compose",plan)
        e = r["steps"][0]["envelope"]
        yield dict(test=t,status=r["status"],steps=len(r["steps"]),
                   assessment=e["trust"]["error_estimate"].get("accuracy_assessment"),
                   source=e["receipt"]["evidence"]["claim"],effective=r.get("effective_claim"))
    for test in ("blocked","boundary"):
        r = call(server,"aeoi_compose",load("examples/pde.parabolic.pdepe/compose."+test+".json"))
        yield dict(test=test,status=r["status"],steps=len(r["steps"]),effective=r.get("effective_claim"),
                   error=(r.get("error") or {}).get("code"))


def stability(server):
    from fractions import Fraction as F
    for row in list(map(json.loads,Path("reports/p92-baseline.jsonl").read_bytes().splitlines()))[:2]:
        den = row["den"]
        _,a,b,c = map(F,den)
        assert min(a,b,c)>0 and (a*b>c)==row["truth"]
        for name in ("step","stepinfo","lsim","ctrb_obsv","poles_zeros","impulse"):
            op = "control."+("analysis." if name=="ctrb_obsv" else "lti.")+name
            args = load("examples/"+op+"/request.json")
            args["system"] = dict(kind="tf",den=den,num=[1.],ts=0.)
            e = call(server,op,args)
            trust = e.get("trust") or {}
            checks = trust.get("checks",{})
            yield dict(case=row["id"],den=den,truth=row["truth"],op=op,status=e["status"],
                       error=(e.get("error") or {}).get("code"),
                       flag=(e.get("result") or {}).get("stable",checks.get("asymptotically_stable")),
                       proof=checks.get("stability_proved"),claim=((e.get("receipt") or {}).get("evidence") or {}).get("claim"),
                       warnings=[w["code"] for w in e.get("warnings",[])])


if __name__ == "__main__":
    with subprocess.Popen([sys.argv[1]],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        report = dict(composition=list(compose(proc)),stability=list(stability(proc)),examples=list(examples(proc)))
        proc.stdin.close()
        if proc.wait(timeout=30):
            raise RuntimeError("MCP failure")
    print(json.dumps(report,ensure_ascii=False,indent=1))
