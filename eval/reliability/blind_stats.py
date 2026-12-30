"""Summarize paired wall times in milliseconds, without removing outliers."""
from collections import Counter
import json
from math import ceil
from statistics import median
from blind_model import LOCAL
from blind_local import panel, h
from fractions import Fraction


def definite(a):
    return a.get("verdict") in ("satisfied", "violated")


def summary(label, group):
    times = [[median(ns)/1e6 for ns in r["ns"]] for r in group]
    delta = sorted(b-a for a, b in times)
    n = len(group)
    initial = sum(definite(r["before"]) for r in group)
    final = sum(definite(r["after"]) for r in group)
    wrong = sum((r["after"]["verdict"] == "satisfied") != r["met"] for r in group
                if definite(r["after"]) and r["met"] is not None)
    triggers = sum("recheck" in r["after"] for r in group)
    print(label, n, initial, triggers, final, wrong,
          *(round(x, 4) for x in [sum(a for a,b in times), sum(b for a,b in times),
            median(delta), delta[ceil(.95*n)-1], max(delta), sum(delta),
            sum(delta)/(final-initial) if final>initial else 0]))


def diagnose_rank(obj):
    m, n = obj["shape"]
    x = [list(map(Fraction, obj["data"][i*n:(i+1)*n])) for i in range(m)]
    rank = 0
    for k in range(n):
        piv = next((i for i in range(rank, m) if x[i][k]), None)
        if piv is None:
            continue
        x[piv], x[rank] = x[rank], x[piv]
        for i in range(rank+1, m):
            t = x[i][k]/x[rank][k]
            x[i] = [u-v*t for u, v in zip(x[i], x[rank])]
        rank += 1
    if rank < min(m, n):
        return rank, min(m, n), 'inf'
    with h.mp.workdps(120):
        s = h.mp.svd_r(h.matrix(obj), compute_uv=False)
        return rank, min(m, n), h.mp.nstr(max(s)/min(s), 6)


if __name__ == "__main__":
    rows = list(map(json.loads, LOCAL.read_bytes().splitlines()))
    if len(rows) != 300 or {r["case"] for r in rows} != {r["id"] for r in panel()}:
        raise ValueError("Incomplete timing panel")
    print("group n initial triggers final wrong base_ms auto_ms delta_p50 p95 max total per_gain")
    summary("all", rows)
    summary("eligible", [r for r in rows if r["group"] != "outside"])
    summary("triggered", [r for r in rows if "recheck" in r["after"]])
    summary("control", [r for r in rows if "recheck" not in r["after"]])
    for key in ("group", "op"):
        for v in sorted({r[key] for r in rows}):
            summary(v, [r for r in rows if r[key] == v])
    print(Counter((r["after"].get("verdict"), r["met"]) for r in rows))
    print(Counter(r["after"].get("reason") for r in rows if not definite(r["after"])))
    checked = [r for r in rows if definite(r["after"]) and r["met"] is not None]
    if all((r["after"]["verdict"] == "satisfied") == r["met"] for r in checked):
        print("zero-error two-sided 95% upper limit", 1-.025**(1/len(checked)))
    inputs = {r["id"]: r["params"]["arguments"] for r in panel()}
    for r in rows:
        if r["error"] or r["after"].get("reason") == "rank_ambiguous":
            print(r["case"], diagnose_rank(inputs[r["case"]]["A"]))
