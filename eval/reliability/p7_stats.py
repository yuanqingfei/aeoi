"""Summarize P7 local evidence and complete model pairs, without network access."""
from collections import Counter
import json
from math import ceil
from statistics import median
import sys

from p7_measure import ROOT, frozen
from holdout import EXPECTED, ARMS


def times(rows):
    abc = [[median(v)/1e6 for v in r["ns"]] for r in rows]
    elapsed = [[a,b,c,c-b,b-a,c-a] for a,b,c in abc]
    for name,col in zip(("A","B","C","C-B","B-A","C-A"),zip(*elapsed)):
        print(name,*(round(t,4) for t in (sum(col),median(col),sorted(col)[ceil(.95*len(col))-1],
                                         max(col))),rows[col.index(max(col))]["case"])


def local(rows):
    if len(rows)!=504 or {r["case"] for r in rows}!=frozen().keys():
        raise ValueError("Wrong panel")
    for r in rows:
        r["method"] = (r["assessment"] or {}).get("recheck",{}).get("method","none")
    for key in ("op","group","method"):
        for label in sorted({r[key] for r in rows}):
            part = [r for r in rows if r[key]==label]
            counts = Counter(r["verdict"] for r in part)
            delta = [(median(r["ns"][2])-median(r["ns"][1]))/1e6 for r in part]
            print(label,*(counts[x] for x in EXPECTED),counts["error"],
                  *(round(t,4) for t in (sum(delta),median(delta),sorted(delta)[ceil(.95*len(part))-1])))
    print(Counter((v["verdict"],v["met"]) for v in rows))
    print(Counter((v["assessment"] or {}).get("reason") for v in rows))
    print(Counter((v["base_error"],v["off_error"],v["fallback"]) for v in rows))
    print("B/C changes",sum(bool(v["changed"]) for v in rows))
    clear = [v for v in rows if v["verdict"] in ("satisfied","violated") and v["met"] is not None]
    wrong = [v["case"] for v in clear if v["met"]!=(v["verdict"]=="satisfied")]
    print("Conflicts",wrong)
    if not wrong and clear:
        print("95% CP upper",1-.025**(1/len(clear)))
    times(rows)
    print("Fallback only")
    times([v for v in rows if v["fallback"]])


def models(rows):
    missing = {r["case"] for r in rows if "failure" in r}
    print("Failures",Counter((r["arm"],r["failure"]) for r in rows if "failure" in r))
    for arm in ARMS:
        part = [r for r in rows if r["arm"]==arm and r["case"] not in missing]
        decisions = Counter()
        for r in part:
            try:
                d = json.loads(r["answer"])["decision"]
            except (KeyError,TypeError,ValueError):
                d = None
            if d not in EXPECTED.values():
                d = "invalid"
            decisions[r["verdict"],r["met"],d] += 1
            if d != EXPECTED[r["verdict"]]:
                print(arm,r["case"],r["verdict"],d)
        print(arm,len(part),decisions)
        print({k:sum(r.get("usage",{}).get(k,0) for r in rows if r["arm"]==arm)
               for k in ("prompt_tokens","completion_tokens","total_tokens")})


if __name__ == "__main__":
    local(list(map(json.loads,ROOT.read_bytes().splitlines())))
    if len(sys.argv)>1:
        with open(sys.argv[1],encoding="utf8") as f:
            models(list(map(json.loads,f)))
