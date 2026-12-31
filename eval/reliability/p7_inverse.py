"""Offline P7.3 comparison against the P7.2 binary. No model calls."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
import copy
import json
from math import ceil
from pathlib import Path
import random
from statistics import median
import subprocess

from jsonschema import Draft202012Validator

from p7_measure import SERVER, call, check, frozen, message
from p7_oracle import evaluate
from p7_structured import stable

BASELINE = Path("reports/p7-structured.jsonl")
ORDER = ("old_off", "old_on", "new_off", "new_on")


def measure(procs, row, index, old, focus, validator):
    case = row["id"]
    off = copy.deepcopy(row)
    del off["params"]["arguments"]["target_relative_error"]
    messages = [message(off), message(row)]
    samples = {key: [] for key in ORDER}
    seen = {}
    for rep in range(5 if row["op"]=="inv" else 3):
        for step in range(4):
            j = (index+rep+step)%4
            ns, (env, summary) = call(procs[j//2], messages[j%2])
            samples[ORDER[j]].append(ns)
            if j in seen and any(seen[j][k]!=env[k] for k in ("result","trust","status","warnings")):
                raise ValueError(("Unstable",case))
            seen[j] = env
            if j==3:
                text = summary
    base, new = seen[1], seen[3]
    if (check(base)!=old["assessment"] or stable(base)!=stable(new)
            or any(seen[j][k]!=base[k] for j in (0,2) for k in ("result","status","warnings"))
            or seen[0]["trust"]!=seen[2]["trust"]):
        raise ValueError(("Unrelated change",case))
    a = check(new)
    validator.validate(a)
    cert = a.get("recheck",{}).get("certificate")
    if cert=="inverse_blocks":
        if row["op"]!="inv" or a["review_budget"]["estimated_work"]>1_500_000:
            raise ValueError(("Invalid admission",case))
        if case not in focus:
            for key in ("verdict","relative_error_rounded","verification"):
                if a[key]!=check(base)[key]:
                    raise ValueError((case,key))
    elif a!=check(base) or case in focus:
        raise ValueError(("Missing or unexpected change",case))
    return row, dict(case=case, env=new, summary=text, ns=samples, prior=old["verdict"])


def stats(rows):
    print("verdicts",Counter(r["verdict"] for r in rows))
    inv = [r for r in rows if r["op"]=="inv"]
    blocks = [r for r in inv if r["assessment"].get("recheck",{}).get("certificate")=="inverse_blocks"]
    added = [r for r in blocks if r["prior"]=="inconclusive"]
    for name,part in (("all",rows),("inv",inv),("blocks",blocks),
                      ("previously clear blocks",[r for r in blocks if r not in added]),
                      ("new",added),("other inv",[r for r in inv if r not in blocks])):
        if not part:
            continue
        print(name,len(part))
        for prefix in ("old","new"):
            on = [median(r["ns"][prefix+"_on"])/1e6 for r in part]
            delta = [t-median(r["ns"][prefix+"_off"])/1e6 for t,r in zip(on,part)]
            for label,col in (("on",on),("delta",delta)):
                print(prefix,label,*(round(v,4) for v in (sum(col),median(col),
                      sorted(col)[ceil(.95*len(col))-1],max(col))))


def run(args):
    panel = frozen()
    old = {r["case"]:r for r in map(json.loads,BASELINE.read_bytes().splitlines())}
    focus = {k for k,v in old.items() if v["op"]=="inv" and v["assessment"].get("reason")=="work_budget"}
    if len(focus)!=7 or old.keys()!=panel.keys():
        raise ValueError("Baseline mismatch")
    validator = Draft202012Validator(json.loads(Path("schemas/envelope.schema.json").read_bytes())
                                     ["$defs"]["AccuracyAssessment"])
    cases = [k for k in panel if args.full or k in focus]
    random.Random(70504).shuffle(cases)
    with ExitStack() as stack:
        procs = [stack.enter_context(subprocess.Popen([str(p)],stdin=subprocess.PIPE,
                 stdout=subprocess.PIPE)) for p in (args.base,SERVER)]
        for proc in procs:
            for k in cases[:10]:
                call(proc,message(panel[k]))
        data = [measure(procs,panel[k],i,old[k],focus,validator) for i,k in enumerate(cases)]
        for proc in procs:
            proc.stdin.close()
            if proc.wait(timeout=30):
                raise RuntimeError("Server failed")
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(evaluate,data))
    for r in rows:
        v = r["verdict"]
        if (r["met"] is None or r["met"]!=old[r["case"]]["met"]
                or (v!="inconclusive" and (v=="satisfied")!=r["met"])
                or (r["case"] in focus and v=="inconclusive")):
            raise ValueError(("Oracle disagreement",r["case"]))
    stats(rows)
    if args.out:
        with args.out.open("x") as f:
            for r in rows:
                print(json.dumps(r),file=f)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--base",type=Path)
    mode.add_argument("--stats",type=Path)
    parser.add_argument("--full",action="store_true")
    parser.add_argument("--out",type=Path)
    args = parser.parse_args()
    if args.stats:
        stats(list(map(json.loads,args.stats.read_bytes().splitlines())))
    else:
        run(args)
