"""Summarize frozen P8 judgments and matched model outputs, without API calls."""
from collections import Counter
import json
from math import ceil
from pathlib import Path
from statistics import median
import sys

from scipy.stats import binomtest
import holdout as h
from p8_measure import LOCAL,panel
from p8_model import MODELS


def metrics(seq):
    return [round(x,5) for x in (sum(seq),median(seq),sorted(seq)[ceil(.95*len(seq))-1],max(seq))]


def local(refs):
    if refs.keys()!=panel().keys():
        raise ValueError("Trial set")
    rows = list(refs.values())
    clear = [r for r in rows if r["verdict"] in ("satisfied","violated") and r["met"] is not None]
    conflicts = [r["case"] for r in clear if r["met"]!=(r["verdict"]=="satisfied")]
    print("truth",Counter((r["verdict"],r["met"]) for r in rows))
    print("conflicts",conflicts,binomtest(len(conflicts),len(clear)).proportion_ci())
    print("changed",sum(bool(r["changed"]) for r in rows))
    print("baseline",Counter((r["base_error"],r["off_error"],r["fallback"],r["verdict"]) for r in rows))
    print("abstain",Counter((r["op"],r["assessment"]["reason"]) for r in rows if r["verdict"]=="inconclusive"))
    print("lstsq",Counter((r["cutoff"].get("verdict"),r["verdict"],r["cutoff_met"]) for r in rows if r["op"]=="lstsq"))
    print("rank conflicts",sum(bool(r.get("cutoff_conflict")) for r in rows))
    for r in rows:
        a,b,c = [median(x)/1e6 for x in r["ns"]]
        r["timing"] = dict(A=a,B=b,C=c,CB=c-b,BA=b-a,CA=c-a)
        proof = (r["assessment"] or {}).get("recheck",{})
        r["method"] = proof.get("method","none")
        r["certificate"] = proof.get("certificate","none")
    for key in ("op","group","method","certificate"):
        for label in sorted({r[key] for r in rows}):
            part = [r for r in rows if r[key]==label]
            counts = Counter(r["verdict"] for r in part)
            print(key,label,*(counts[x] for x in h.EXPECTED),counts["error"],
                  metrics([r["timing"]["CB"] for r in part]))
    for name,part in (("all",rows),("fallback",[r for r in rows if r["fallback"]])):
        for k in rows[0]["timing"]:
            x = [r["timing"][k] for r in part]
            print(name,k,metrics(x),part[x.index(max(x))]["case"])


def decision(r):
    try:
        obj = json.loads(r["answer"])
    except (ValueError,TypeError,KeyError):
        obj = {}
    if not isinstance(obj,dict):
        obj = {}
    d = obj.get("decision")
    return d if d in h.EXPECTED.values() else "invalid",obj.get("cutoff")


def aggregate(part,refs):
    c = Counter()
    for r in part:
        ref = refs[r["case"]]
        v,y = ref["verdict"],ref["met"]
        d,cut = decision(r)
        c["n"] += 1
        c[d] += 1
        c["ok"] += d==h.EXPECTED[v]
        c["unsafe"] += y is False and d=="accept"
        c["false_reject"] += y is True and d=="reject"
        c["good"] += y is True
        c["bad"] += y is False
        c["undecided"] += v=="inconclusive"
        c["review_ok"] += v=="inconclusive" and d=="review"
        c["accept_ok"] += v=="satisfied" and d=="accept"
        c["reject_ok"] += v=="violated" and d=="reject"
        if ref["op"]=="lstsq":
            expected = ref["cutoff"].get("verdict")
            if expected not in ("consistent","inconsistent"):
                expected = "unknown"
            c["rank_n"] += 1
            c["rank_ok"] += cut==expected
            c[expected+"_n"] += 1
            c[expected+"_ok"] += cut==expected
            c["joint_ok"] += cut==expected and d==h.EXPECTED[v]
            if ref["cutoff_met"]!=y and v!="inconclusive":
                c["different_n"] += 1
                c["different_ok"] += d==h.EXPECTED[v]
                c["different_joint"] += cut==expected and d==h.EXPECTED[v]
    return dict(c)


def models(rows,refs):
    keys = [(m,a) for m in MODELS for a in h.ARMS]
    by_arm = {k:{} for k in keys}
    for r in rows:
        dest = by_arm[r["requested"],r["arm"]]
        if r["case"] in dest or r["case"] not in refs:
            raise ValueError("Unexpected trial")
        dest[r["case"]] = r
    if any(set(d)!=set(refs) for d in by_arm.values()):
        raise ValueError("Incomplete log")
    good = {k:{i:r for i,r in d.items() if "failure" not in r} for k,d in by_arm.items()}
    common = sorted(set.intersection(*(set(good[k]) for k in keys)))
    print("complete",len(common),Counter(refs[i]["verdict"] for i in common))
    print("by group",Counter(refs[i]["group"] for i in common))
    print("by operator",Counter(refs[i]["op"] for i in common))
    for model in MODELS:
        pair = sorted(set.intersection(*(set(good[model,a]) for a in h.ARMS)))
        print("within model",model,len(pair),
              [aggregate([good[model,a][i] for i in pair],refs)["ok"] for a in h.ARMS])
    success = {}
    for k in keys:
        print(k,"failures",Counter(r["failure"] for r in by_arm[k].values() if "failure" in r))
        print("missing proof",Counter(decision(good[k][i])[1] for i in common
                                     if refs[i].get("cutoff")=={}))
        print("tokens", {t:sum(r["usage"].get(t,0) for r in good[k].values())
              for t in ("prompt_tokens","completion_tokens","total_tokens")})
        print("received",aggregate(good[k].values(),refs))
        print("paired",aggregate([good[k][i] for i in common],refs))
        success[k] = {i:decision(good[k][i])[0]==h.EXPECTED[refs[i]["verdict"]] for i in common}
        print("paired mistakes",Counter((refs[i]["op"],refs[i]["verdict"],decision(good[k][i])[0])
                                        for i in common if not success[k][i]))
    tests = []
    for x,y in ((0,1),(2,3),(0,2),(1,3)):
        a,b = keys[x],keys[y]
        pairs = Counter((success[a][i],success[b][i]) for i in common)
        left,right = pairs[True,False],pairs[False,True]
        p = binomtest(left,left+right).pvalue if left+right else 1.
        tests.append((p,x,y,left,right))
    adjusted = 0.
    for j,(p,x,y,left,right) in enumerate(sorted(tests)):
        adjusted = min(1.,max(adjusted,p*(4-j)))
        print(keys[x],keys[y],"only first / only second",left,right,"raw",p,"Holm",adjusted)


if __name__=="__main__":
    refs = {r["case"]:r for r in map(json.loads,LOCAL.read_bytes().splitlines())}
    local(refs)
    if len(sys.argv)>1:
        models(list(map(json.loads,Path(sys.argv[1]).read_bytes().splitlines())),refs)
