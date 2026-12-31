"""P9.2 offline regression. Freeze P9.1 mistakes before scoring a new MCP."""
import argparse
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path
from p9_stability_audit import cases, request
from blind_local import SERVER

BASE = Path("reports/p92-baseline.jsonl")
SHA = "f8ad39f638c990cfb7070de1f8da29ccd9b53f9541cfe0db0f5c26968d6af192"


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def evaluate(proc, idx, case, before=None):
    den,ts,truth = case
    args = dict(system=dict(kind="tf",num=[1.],den=den,ts=ts),
                time=dict(mode="uniform",t_final=5.,dt=1.,unit="s"))
    st = request(proc,"control.lti.step",dict(args,step_info=dict(enabled=True)))
    si = request(proc,"control.lti.stepinfo",args)
    flag = st["trust"]["checks"]["asymptotically_stable"]
    if si["result"]["stable"] != flag:
        raise ValueError(("step mismatch",idx))
    info = si["result"]["info"]
    row = dict(id=idx,den=den,ts=ts,truth=truth,stable=flag,
               samples=digest([st["result"][k] for k in ("t","y","n_grid_points")]),
               peaks=digest([info[k] for k in ("peak","peak_time")]),
               metrics=digest([st["result"]["info"],info]))
    if before is None:
        return row
    validate(idx,before,row,st,si)
    return row


def validate(idx, old, row, st, si):
    for key in ("id","den","ts","truth","samples","peaks"):
        if row[key]!=old[key]:
            raise ValueError(("Changed input, samples or peaks",idx,key))
    changed = old["stable"]!=row["truth"]
    if (row["metrics"]!=old["metrics"])!=changed:
        raise ValueError(("Unexpected metrics change",idx))
    proof = st["trust"]["condition"]["stability"]
    for env in (st,si):
        codes = {w["code"] for w in env["warnings"]}
        if (env["trust"]["condition"]["stability"]!=proof or not proof["proved"]
                or proof["source"]!="denominator" or proof["corrected"]!=changed
                or proof["rounded_stable"]!=old["stable"]
                or not env["receipt"]["evidence"]["postconditions"]["stability_proved"]
                or ("W.DOMAIN.UNSTABLE_SYSTEM" in codes)==row["truth"]
                or ("W.NUMERICAL.ILL_CONDITIONED" in codes)!=(changed or proof["near_boundary"])):
            raise ValueError(("Evidence",idx))
    info = si["result"]["info"]
    brief = st["result"]["info"]
    if row["truth"]:
        if brief is None or info["steady_state"]["value"] is None or info["window_limited"]:
            raise ValueError(("Missing metrics",idx))
        if any(info[k]!=v for k,v in brief.items()):
            raise ValueError(("Metrics disagree",idx))
    elif (brief is not None or not info["window_limited"] or info["settled"]
          or any(info[k]["value"] is not None for k in
                 ("steady_state","rise_time","settling_time","settling_min","settling_max","overshoot","undershoot"))):
        raise ValueError(("Spurious metrics",idx))
    row["near"] = proof["near_boundary"]
    row["corrected"] = changed


def main(args):
    data = list(cases())
    if args.stage=="freeze":
        baseline = [None]*len(data)
    else:
        raw = BASE.read_bytes().replace(b"\r\n",b"\n")
        if hashlib.sha256(raw).hexdigest()!=SHA:
            raise ValueError("P9.1 baseline changed")
        baseline = list(map(json.loads,raw.splitlines()))
        if len(baseline)!=6000:
            raise ValueError("Bad baseline")
    results = []
    with subprocess.Popen([args.server],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        for idx,(case,old) in enumerate(zip(data,baseline),1):
            if args.stage=="focus" and old["truth"]==old["stable"]:
                continue
            results.append(evaluate(proc,idx,case,old))
        proc.stdin.close()
        if proc.wait(timeout=30):
            raise RuntimeError("MCP failed")
    counts = Counter((r["ts"],r["truth"]) for r in results if r["truth"]!=r["stable"])
    print(args.stage,len(results),counts)
    if args.stage=="freeze":
        if counts!={(0.,False):113,(0.,True):138,(1.,False):116,(1.,True):31}:
            raise ValueError("Unexpected P9.1 mistakes")
        with args.out.open("x") as f:
            for r in results:
                print(json.dumps(r),file=f)
    elif len(results)!=(398 if args.stage=="focus" else 6000) or counts:
        raise ValueError("Regression")
    else:
        print("corrected, near",sum(r["corrected"] for r in results),sum(r["near"] for r in results))
        with args.out.open("x") as f:
            for r in results:
                print(json.dumps({k:r[k] for k in ("id","stable","near","corrected")}),file=f)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage",choices=["freeze","focus","full"])
    parser.add_argument("--server",type=Path,default=SERVER)
    parser.add_argument("--out",type=Path,required=True)
    main(parser.parse_args())
