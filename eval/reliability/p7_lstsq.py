"""Compare P7.4 to c38c472 offline. Recompute both original and cutoff references."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
import copy
import json
from pathlib import Path
from statistics import median
import subprocess

import mpmath as mp
from jsonschema import Draft202012Validator

import holdout as h
from p7_measure import SERVER, call, check, frozen, message
from p7_oracle import evaluate
from p7_structured import stable


def oracle(pair):
    row, raw = pair
    env = raw["env"]
    result = evaluate(pair)
    if result["op"]!="lstsq":
        return result
    args = row["params"]["arguments"]
    out = env["result"]
    evidence = env["trust"]["error_estimate"].get("rank_assessment",{})
    detail = evidence.get("cutoff_review",{})
    result.update(retained=out["rank"],tol=out["tol"],source=out["tol_source"],rank=evidence)
    with mp.workdps(120):
        u,s,v = mp.svd_r(h.matrix(args["A"]))
        t = mp.mpf(out["tol"])
        above = sum(x>t for x in s)
        equal = sum(x==t for x in s)
        if detail.get("verification")=="exact_gram_count":
            if ((above,equal)!=(detail["rank_above_tol"],detail["at_tol"])
                    or (above==out["rank"])!=(detail["verdict"]=="consistent")):
                raise ValueError(("Cutoff disagreement",row["id"]))
        if result["prior_reason"]=="rank_mismatch":
            if (detail.get("verification")!="exact_gram_count"
                    or min(s)<=mp.mpf("1e-70") or evidence["exact_rank"]!=len(s)):
                raise ValueError(("Rank disagreement",row["id"]))
        ref = v.T*mp.diag([1/x if x>t else 0 for x in s])*u.T*h.matrix(args["B"])
        num = mp.mnorm(h.matrix(out["X"])-ref,1)
        den = mp.mnorm(ref,1)
        result.update(cutoff_error=float(num/den) if den else None,
                      cutoff_met=bool(num<=args["target_relative_error"]*den))
    return result


def comparable(env):
    view = stable(env)
    view["trust"]["error_estimate"].get("rank_assessment",{}).pop("cutoff_review",None)
    return view


def run(args):
    panel = frozen()
    old = {r["case"]:r for r in map(json.loads,Path("reports/p7-inverse.jsonl").read_bytes().splitlines())}
    focus = {k for k,r in old.items() if r["op"]=="lstsq" and
             r["assessment"].get("reason") in ("rank_mismatch","work_budget")}
    if len(focus)!=12 or panel.keys()!=old.keys():
        raise ValueError("Baseline mismatch")
    validator = Draft202012Validator(json.loads(Path("schemas/envelope.schema.json").read_bytes())
                                     ["$defs"]["AccuracyAssessment"])
    data = []
    with ExitStack() as stack:
        procs = [stack.enter_context(subprocess.Popen([str(p)],stdin=subprocess.PIPE,
                 stdout=subprocess.PIPE)) for p in (args.base,SERVER)]
        for case,row in panel.items():
            if not args.full and case not in focus:
                continue
            msg = message(row)
            _,(base,_) = call(procs[0],msg)
            prior = check(base)
            if prior!=old[case]["assessment"]:
                raise ValueError(("Wrong baseline",case))
            times = []
            for i in range(3):
                ns,(env,summary) = call(procs[1],msg)
                if comparable(base)!=comparable(env) or (i and a!=check(env)):
                    raise ValueError(("Unexpected change",case))
                a = check(env)
                times.append(ns)
            validator.validate(a)
            if row["op"]=="lstsq":
                if (a.get("reference_problem")!="original_minimum_norm"
                        or "Original untruncated" not in summary):
                    raise ValueError(("Unclear reference",case))
                plain = copy.deepcopy(row)
                del plain["params"]["arguments"]["target_relative_error"]
                _,(off,_) = call(procs[1],message(plain))
                if any(off[k]!=env[k] for k in ("result","status","warnings")) or check(off):
                    raise ValueError(("Target altered solve",case))
                if case not in focus and any(a.get(k)!=prior.get(k) for k in
                        ("verdict","reason","relative_error_rounded","recommended_action")):
                    raise ValueError(("Prior decision",case))
            elif a!=prior:
                raise ValueError(("Outside lstsq",case))
            data.append((row,dict(case=case,env=env,summary=summary,ns=times,
                                  prior_reason=prior.get("reason"))))
        for proc in procs:
            proc.stdin.close()
            if proc.wait(timeout=30):
                raise RuntimeError("Server failed")
    with ProcessPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(oracle,data))
    for r in results:
        if (r["met"] is None or r["met"]!=old[r["case"]]["met"]
                or (r["verdict"]!="inconclusive" and (r["verdict"]=="satisfied")!=r["met"])
                or (r["case"] in focus and r["verdict"]=="inconclusive")):
            raise ValueError(("Oracle disagreement",r["case"]))
    print(len(results),Counter(r["verdict"] for r in results))
    part = [r for r in results if r["case"] in focus]
    for r in part:
        print(r["case"],r["verdict"],r["retained"],r["source"],r["cutoff_met"],
              r["rank"].get("cutoff_review",{}).get("verdict"),r["assessment"]["relative_error_rounded"])
    print("Median full request ms",median(median(r["ns"]) for r in part)/1e6)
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
