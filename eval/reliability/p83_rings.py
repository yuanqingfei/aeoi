"""Offline paired regression and probes for quartic power compositions against 82307c0."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
from statistics import median
import subprocess

import mpmath as mp
import holdout as h
from blind_local import message, run
from p82_sturm import paired
from p8_measure import panel
from p8_oracle import adjudicate


def composition_met(args,env):
    """Solve the compressed polynomial from its coefficients, expand every branch, match all roots."""
    with mp.workdps(200):
        p = list(map(mp.mpf,args["p"]["data"]))
        k,rem = divmod(len(p)-1,4)
        if rem or any(c for i,c in enumerate(p) if i%k):
            raise ValueError("Not a power composition")
        ys = mp.polyroots(p[::k],maxsteps=500,extraprec=200)
        ref = [mp.root(y,k,j) for y in ys for j in range(k)]
        size = max(map(abs,p))
        if any(abs(mp.polyval(p,z))>mp.mpf("1e-150")*size*max(1,abs(z))**(len(p)-1) for z in ref):
            raise ValueError("Large reference residual")
        got = [mp.mpc(*v) for v in env["result"]["roots"]["data"]]
        return bool(h.match(got,ref,mp.mpf(args["target_relative_error"])))


def verify(pair):
    row,raw = pair
    if raw["focus"]:
        # Recover the quartic roots from coefficients without the panel factors.
        raw["quartic_met"] = composition_met(row["params"]["arguments"],raw["env"])
    result = adjudicate(pair)
    if result["focus"] and result["met"]!=result["quartic_met"]:
        raise ValueError(("Quartic disagreement",result["case"]))
    return result


def request(name,p,target):
    args = dict(p=dict(dtype="f64",shape=[len(p)],data=list(map(float,p))))
    if target is not None:
        args["target_relative_error"] = target
    return dict(id=name,params=dict(name="fit.poly.roots",arguments=args))


def spread(q,k):
    p = [0.]*((len(q)-1)*k+1)
    p[::k] = q
    return p


def probe(server,count):
    """New constructed compositions, not a blind panel. Every decision is checked independently."""
    rng = random.Random(8300)
    counts = Counter()
    with subprocess.Popen([server],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        for t in range(count):
            kind = ("integer","real","negative","scaled","near_double","double")[t%6]
            k = rng.randint(10,32)
            if kind in ("double","near_double"):
                # y = 1 twice, or two roots split by a small binary64 amount.
                d = 0. if kind=="double" else 2.**-rng.randint(8,24)
                a,b = [1.,-(2+d),1+d],[1.,-7.,12.]
                q = [sum(a[i]*b[j-i] for i in range(3) if 0<=j-i<3) for j in range(5)]
            elif kind=="integer":
                q = [1.]
                for r in rng.sample(range(1,12),4):
                    q = [x-r*y for x,y in zip(q+[0.],[0.]+q)]
            else:
                q = [rng.choice((-1,1))*rng.uniform(.2,9) for _ in range(5)]
                if kind=="negative":
                    q = [abs(v) for v in q]
                if kind=="scaled":
                    q = [v*2.**-(60*i//4) for i,v in enumerate(q)]
            if len([v for v in q if v])!=5:
                counts[kind,"support"] += 1
                continue
            target = rng.choice((1e-10,1e-13,1e-14,3e-15,1e-15,3e-16,1e-16,0.))
            row = request("probe",spread(q,k),target)
            _,env = run(proc,message(row))
            a = env["trust"]["error_estimate"]["accuracy_assessment"]
            proof = a.get("recheck",{}).get("certificate")
            if a["verdict"]!="inconclusive":
                if (a["verdict"]=="satisfied")!=composition_met(row["params"]["arguments"],env):
                    raise ValueError(("Misjudged",kind,k,target,q))
            if kind=="double" and a["verdict"]=="satisfied" and target<1e-9:
                raise ValueError(("Accepted a split double root",k,target))
            counts[kind,a["verdict"],proof or a.get("reason")] += 1
        proc.stdin.close()
    for key,v in sorted(counts.items(),key=str):
        print(*key,v)
    print("probe",sum(counts.values()),"decided",sum(v for c,v in counts.items() if c[1] in ("satisfied","violated")))


def cost(server):
    """Certificate time per admitted unit: quartic compositions against the older sparse path."""
    with subprocess.Popen([server],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        for n in (64,80,96,112,128):
            for name,q in (("quartic",[1.,-10.,35.,-50.,24.]),("sparse",[1.,-6.,11.,-6.])):
                k = n//(len(q)-1)
                p = spread(q,k)
                ns = [[],[]]
                for _ in range(15):
                    for i,target in enumerate((None,1e-10)):
                        t,env = run(proc,message(request("cost",p,target)))
                        ns[i].append(t)
                a = env["trust"]["error_estimate"]["accuracy_assessment"]
                units,span = [a["review_budget"][v] for v in ("estimated_work","bit_span")]
                delta = median(ns[1])-median(ns[0])
                print(name,"degree",len(p)-1,a.get("recheck",{}).get("certificate"),a["verdict"],
                      "units",units,"span",span,"ms %.2f ns/unit %.1f" % (delta/1e6,delta/units))
        proc.stdin.close()


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base",type=Path)
    parser.add_argument("--full",action="store_true")
    parser.add_argument("--out",type=Path)
    parser.add_argument("--probe",type=int,metavar="N",help="N constructed compositions and cost, no baseline")
    args = parser.parse_args()
    if args.probe:
        server = "rust/target/release/aeoi-mcp"
        probe(server,args.probe)
        cost(server)
        raise SystemExit
    if not args.base:
        parser.error("--base is required")
    inputs = panel()
    baseline = Path("reports/p82-sturm.jsonl")
    refs = {r["case"]:r for r in map(json.loads,baseline.read_bytes().splitlines())}
    focus = {k for k,r in refs.items() if r["op"]=="roots"
             and r["assessment"].get("reason")=="work_budget"}
    if refs.keys()!=inputs.keys() or len(focus)!=7:
        raise ValueError("Unexpected P8.2 baseline")
    paired(args,inputs,refs,focus,verify,"quartic_power_disks","roots")
