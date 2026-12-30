"""Offline P7.1/P7.2 regression. Pass the original P7 binary as --base."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
import copy
import json
from pathlib import Path
from statistics import median
import subprocess
from jsonschema import Draft202012Validator

from p7_measure import ROOT, SERVER, call, check, frozen, message
from p7_oracle import evaluate


def stable(env):
    view = copy.deepcopy({k:env[k] for k in ("status","result","trust","warnings")})
    del view["trust"]["error_estimate"]["accuracy_assessment"]
    return view


def run(args):
    panel = frozen()
    schema = json.loads(Path("schemas/envelope.schema.json").read_bytes())
    validator = Draft202012Validator(schema["$defs"]["AccuracyAssessment"])
    old = {v["case"]:v for v in map(json.loads,ROOT.read_bytes().splitlines())}
    focus = {k for k,r in old.items() if r["op"] in ("eig","roots")
             and r["assessment"].get("reason")=="work_budget"}
    if len(focus)!=63 or old.keys()!=panel.keys():
        raise ValueError("Unexpected baseline")
    data = []
    with ExitStack() as stack:
        procs = [stack.enter_context(subprocess.Popen([str(path)],stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE)) for path in (args.base,SERVER)]
        for case,row in panel.items():
            if not args.full and case not in focus:
                continue
            msg = message(row)
            _,(baseline,_) = call(procs[0],msg)
            if check(baseline)!=old[case]["assessment"]:
                raise ValueError(("Wrong baseline",case))
            times = []
            for i in range(3):
                ns,(env,summary) = call(procs[1],msg)
                if stable(baseline)!=stable(env) or (i and a!=check(env)):
                    raise ValueError(("Unexpected change",case))
                a = check(env)
                times.append(ns)
            if case not in focus and check(baseline)!=a:
                raise ValueError(("Outside focus",case))
            validator.validate(a)
            if case in focus:
                proof = {"eig":"symmetric_blocks","roots":"sparse_disks"}[row["op"]]
                if (a["verdict"] not in ("satisfied","violated")
                        or a["recheck"]["certificate"]!=proof
                        or a["review_budget"]["estimated_work"]>1_500_000):
                    raise ValueError(("Missing structured proof",case))
            data.append((row,dict(case=case,env=env,summary=summary,ns=times)))
        for proc in procs:
            proc.stdin.close()
            if proc.wait(timeout=30):
                raise RuntimeError("Server failed")
    with ProcessPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(evaluate,data))
    for r in results:
        if r["met"] is None or r["met"]!=old[r["case"]]["met"] or (
                r["verdict"]!="inconclusive" and (r["verdict"]=="satisfied")!=r["met"]):
            raise ValueError(("Oracle disagreement",r["case"]))
    print(len(results),Counter(r["verdict"] for r in results))
    for op in ("eig","roots"):
        part = [r for r in results if r["case"] in focus and r["op"]==op]
        ms = sorted(median(r["ns"])/1e6 for r in part)
        print(op,Counter(r["verdict"] for r in part),median(ms),max(ms))
    if args.out:
        with args.out.open("x") as f:
            for r in results:
                print(json.dumps(r),file=f)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base",type=Path,required=True)
    parser.add_argument("--full",action="store_true")
    parser.add_argument("--out",type=Path)
    run(parser.parse_args())
