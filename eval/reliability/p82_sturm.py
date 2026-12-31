"""Offline P8.2 regression against e974b74 and independent high-precision references."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
import json
from pathlib import Path
from statistics import median
import subprocess

from jsonschema import Draft202012Validator
import mpmath as mp
import holdout as h
from p7_measure import SERVER, call, check, message
from p7_structured import stable
from p8_measure import LOCAL, panel
from p8_oracle import adjudicate


def verify(pair):
    row,raw = pair
    if raw["focus"]:
        # Use the whole matrix independently of the analytic chain spectrum.
        with mp.workdps(120):
            raw["eigsy_met"] = bool(h.oracle("eig",row["params"]["arguments"],
                                             raw["env"]["result"]["values"]))
    return adjudicate(pair)


def run(args):
    inputs = panel()
    refs = {r["case"]:r for r in map(json.loads,LOCAL.read_bytes().splitlines())}
    focus = {k for k,r in refs.items() if r["op"]=="eig"
             and r["assessment"].get("reason")=="work_budget" and inputs[k]["reference"].get("chain")}
    if refs.keys()!=inputs.keys() or len(focus)!=16:
        raise ValueError("Unexpected P8 baseline")
    paired(args,inputs,refs,focus,verify,"tridiagonal_sturm","values")


def paired(args,inputs,refs,focus,verify,certificate,field):
    validator = Draft202012Validator(json.loads(Path("schemas/envelope.schema.json").read_bytes())
                                     ["$defs"]["AccuracyAssessment"])
    data = []
    with ExitStack() as stack:
        procs = [stack.enter_context(subprocess.Popen([str(p)],stdin=subprocess.PIPE,
                 stdout=subprocess.PIPE)) for p in (args.base,SERVER)]
        for proc in procs:
            call(proc,message(inputs[min(focus)]))
        for case,row in inputs.items():
            if not args.full and case not in focus:
                continue
            msg = message(row)
            times = [[],[]]
            seen = [None,None]
            for rep in range(5 if case in focus else 1):
                for i in ((0,1) if (len(data)+rep)%2==0 else (1,0)):
                    ns,(env,summary) = call(procs[i],msg)
                    if seen[i] is not None and any(env[k]!=seen[i][k] for k in
                            ("result","status","trust","warnings")):
                        raise ValueError(("Unstable",case))
                    times[i].append(ns)
                    seen[i] = env
                    if i==1:
                        text = summary
            base,new = seen
            a = check(new)
            validator.validate(a)
            if check(base)!=refs[case]["assessment"] or stable(base)!=stable(new):
                raise ValueError(("Baseline mismatch",case))
            if case in focus:
                budget = a["review_budget"]
                if (a["recheck"]["certificate"]!=certificate
                        or budget["estimated_work"]>1_500_000
                        or a["verdict"] not in ("satisfied","violated")
                        or not text.startswith("Accuracy of /"+field+": "+a["verdict"])):
                    raise ValueError(("Missing "+certificate,case))
            elif a!=check(base):
                raise ValueError(("Outside focus",case))
            data.append((row,dict(case=case,env=new,summary=text,ns=times,focus=case in focus)))
        for proc in procs:
            proc.stdin.close()
            if proc.wait(timeout=30):
                raise RuntimeError("MCP failure")
    with ProcessPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(verify,data))
    for r in results:
        y = r["met"]
        if (y is None or y!=refs[r["case"]]["met"] or y!=r.get("eigsy_met",y)
                or r.get("cutoff_conflict") or
                (r["verdict"]!="inconclusive" and (r["verdict"]=="satisfied")!=y)):
            raise ValueError(("Oracle disagreement",r["case"]))
    print(len(results),Counter(r["verdict"] for r in results))
    part = [r for r in results if r["focus"]]
    print(certificate,Counter(r["verdict"] for r in part))
    old,new = [[median(r["ns"][i])/1e6 for r in part] for i in range(2)]
    for t in (old,new,[b-a for a,b in zip(old,new)]):
        print("ms sum, median, max",sum(t),median(t),max(t))
    if args.out:
        with args.out.open("x") as f:
            for r in results:
                print(json.dumps(r,allow_nan=False),file=f)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base",type=Path,required=True)
    parser.add_argument("--full",action="store_true")
    parser.add_argument("--out",type=Path)
    run(parser.parse_args())
