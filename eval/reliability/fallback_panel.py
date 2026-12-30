"""P4 exact fallback: independent verification, 300-case on/off regression, stress and timing. Offline.

The reference is Gaussian elimination over fractions.Fraction (this file) and, separately, the 120-digit
mpmath SVD oracle of holdout.py. Neither uses the Rust kernel or any number the operator reports.
"""
import argparse
from collections import Counter
import copy
from fractions import Fraction as F
import json
from pathlib import Path
import random
from statistics import median
import subprocess

from blind_local import SERVER, assessment, h, message, panel, run
from blind_model import LOCAL

STOPPED = {"blind-solve-20", "blind-solve-40"}


def exact(a_obj, b_obj):
    """Exact least-squares solution, one list per right-hand side, or None if rank < n."""
    m, n = a_obj["shape"]
    k = b_obj["shape"][1] if len(b_obj["shape"]) == 2 else 1
    a = [[F(v) for v in a_obj["data"][i*n:(i+1)*n]] for i in range(m)]
    b = [[F(v) for v in b_obj["data"][i*k:(i+1)*k]] for i in range(m)]
    s = [[sum(a[i][p]*a[i][q] for i in range(m)) for q in range(n)]
         + [sum(a[i][p]*b[i][j] for i in range(m)) for j in range(k)] for p in range(n)]
    for c in range(n):
        p = next((r for r in range(c, n) if s[r][c]), None)
        if p is None:
            return None
        s[c], s[p] = s[p], s[c]
        s[c] = [v/s[c][c] for v in s[c]]
        for r in range(n):
            if r != c and s[r][c]:
                f = s[r][c]
                s[r] = [u-f*v for u, v in zip(s[r], s[c])]
    return [[s[i][n+j] for i in range(n)] for j in range(k)]


def relative_error(x_obj, ref):
    k = len(ref)
    got = [[F(v) for v in x_obj["data"][j::k]] for j in range(k)]
    top = max(sum(abs(u-v) for u, v in zip(g, r, strict=True)) for g, r in zip(got, ref))
    size = max(sum(map(abs, r)) for r in ref)
    return top/size if size else (F(0) if not top else None)


def nearest(ref):
    # int/int true division in CPython is correctly rounded, including gradual underflow.
    return [float(r[i]) for i in range(len(ref[0])) for r in ref]


def with_fallback(r, value="exact"):
    r = copy.deepcopy(r)
    r["params"]["arguments"]["fallback"] = value
    return r


def ask(server, rows):
    return h.call(server, [json.loads(message(r)) for r in rows])


def verify_used(case, args, reply):
    """Every claim of a fallback success, against the independent exact solution."""
    env = reply["structuredContent"]
    ref = exact(args["A"], args["b"])
    if env["status"] != "ok_with_warnings" or env["result"]["method"] != "exact_normal_equations":
        raise ValueError((case, env["status"], env.get("error")))
    if env["result"]["x"]["data"] != nearest(ref):
        raise ValueError((case, "not the correctly rounded solution"))
    err = relative_error(env["result"]["x"], ref)
    if not any(w["code"] == "W.NUMERICAL.ILL_CONDITIONED" for w in env["warnings"]):
        raise ValueError((case, "lost ill-conditioning warning"))
    target = args.get("target_relative_error")
    a = assessment(env)
    if target is not None:
        verdict = "satisfied" if err <= F(target) else "violated"
        if a["verdict"] != verdict or a["relative_error_rounded"] != float(err):
            raise ValueError((case, a, float(err)))
        if f"Accuracy of /x: {verdict}" not in reply["content"][0]["text"]:
            raise ValueError((case, "summary"))
    if "Exact fallback used" not in reply["content"][0]["text"]:
        raise ValueError((case, "summary does not disclose the fallback"))
    return err, a.get("verdict")


def pair(server):
    rows = [r for r in panel() if r["id"] in STOPPED]
    off, on = ask(server, rows), ask(server, [with_fallback(r) for r in rows])
    none = ask(server, [with_fallback(r, "none") for r in rows])
    for r in rows:
        case, args = r["id"], r["params"]["arguments"]
        for reply in (off[case], none[case]):
            env = reply["structuredContent"]
            if env["status"] != "error" or env["error"]["code"] != "E.NUMERICAL.RANK_UNRELIABLE" or env["result"]:
                raise ValueError((case, "default must still stop"))
        err, verdict = verify_used(case, args, on[case])
        env = on[case]["structuredContent"]
        with h.mp.workdps(120):
            if not h.oracle("solve", args, env["result"]["x"]) or verdict != "satisfied":
                raise ValueError((case, "target not met"))
        d = env["trust"]["derived"]["fallback"]
        print(case, "stop -> solved, error", float(err), "target", args["target_relative_error"], d["review_budget"])


def regression(server, before, out, check_default=None):
    rows = panel()
    refs = {r["case"]: r for r in map(json.loads, LOCAL.read_bytes().splitlines())}
    base, off = ask(before, rows), ask(server, rows)
    # The option exists only on solve; every other operator must be untouched by this change.
    on = ask(server, [with_fallback(r) if r["op"] == "solve" else r for r in rows])
    counts = {"off": Counter(), "on": Counter()}
    records = []
    for r in rows:
        case, op, args = r["id"], r["op"], r["params"]["arguments"]
        b, d, e = (x[case]["structuredContent"] for x in (base, off, on))
        # Default behaviour: identical results, checks, warnings and stops.
        if check_default is not None:
            check_default(case, b, d)
        else:
            for key in ("status", "result", "trust", "warnings"):
                if b[key] != d[key]:
                    raise ValueError((case, "default changed", key))
        if (b["error"] or {}).get("code") != (d["error"] or {}).get("code"):
            raise ValueError((case, "default error changed"))
        used = d["status"] == "error"
        if used != (case in STOPPED):
            raise ValueError((case, "unexpected stop"))
        if used:
            err, _ = verify_used(case, args, on[case])
        elif any(d[key] != e[key] for key in ("status", "result", "trust", "warnings")):
            raise ValueError((case, "fallback altered an accepted result"))
        met = {}
        for name, env in (("off", d), ("on", e)):
            verdict = assessment(env).get("verdict", "stopped")
            counts[name][verdict] += 1
            if env["result"] is None:
                continue
            with h.mp.workdps(120):
                met[name] = bool(h.oracle(op, args, env["result"][h.FIELDS[op]]))
            if verdict != "inconclusive" and (verdict == "satisfied") != met[name]:
                raise ValueError((case, name, "misjudged", verdict))
            if not used and met[name] != refs[case]["met"]:
                raise ValueError((case, name, "label drift"))
        records.append(dict(case=case, op=op, off=assessment(d).get("verdict", "stopped"),
                            on=assessment(e).get("verdict", "stopped"), met_120_digits=met.get("on"),
                            fallback_used=used, **({"relative_error": float(err)} if used else {})))
    for name, c in counts.items():
        print(name, dict(c), "decided", c["satisfied"]+c["violated"], "of", len(rows))
    if out:
        out.write_text("".join(json.dumps(v)+"\n" for v in records), encoding="utf8")


def enc(rows):
    return dict(dtype="f64", shape=[len(rows), len(rows[0])], data=[float(v) for r in rows for v in r])


def stress(server, count):
    """Fresh nearly dependent systems. Not a blind test: it checks correctness of each outcome."""
    rng = random.Random(20261230)
    rows = []
    for t in range(count):
        n = rng.randint(2, 10 if t % 10 else 24)
        m = rng.randint(n+1, n+14)
        k = rng.choice((1, 1, 1, 2, 4))
        a = [[rng.gauss(0, 1) for _ in range(n)] for _ in range(m)]
        kind = ("near", "deficient", "scaled", "vandermonde", "wide_range")[t % 5]
        p, q = rng.sample(range(n), 2)
        if kind in ("near", "deficient"):
            for r in a:
                r[q] = 2*r[p]
            if kind == "near":
                i = rng.randrange(m)
                a[i][q] *= 1+rng.choice((-1, 1))*2.0**-rng.randint(50, 52)
        elif kind == "scaled":
            for r in a:
                r[q] *= 2.0**-rng.randint(56, 90)
        elif kind == "vandermonde":
            a = [[(1+i*2.0**-14)**j for j in range(n)] for i in range(m)]
        else:
            for r in a:
                r[q] *= 10.0**-rng.randint(100, 300)
        b = [[rng.gauss(0, 1)*10.0**rng.choice((0, 0, 0, -200, 200)) for _ in range(k)] for _ in range(m)]
        rows.append(dict(id=f"{kind}-{t}", params=dict(name="linalg.system.solve", arguments=dict(
            A=enc(a), b=enc(b), fallback="exact", target_relative_error=rng.choice((1e-10, 1e-15, 1e-16, 4e-17, 0.0))))))
    replies = ask(server, rows)
    counts = Counter()
    for r in rows:
        case, args = r["id"], r["params"]["arguments"]
        env = replies[case]["structuredContent"]
        kind = case.split("-")[0]
        if env["status"] != "error" and env["result"]["method"] == "householder_qr":
            counts[kind, "qr accepted"] += 1
            continue
        if env["status"] != "error":
            _, verdict = verify_used(case, args, replies[case])
            checks = env["trust"]["checks"]
            if not all(checks.values()):
                # Honest only if rounding to binary64 genuinely lost the answer (underflow).
                if relative_error(env["result"]["x"], exact(args["A"], args["b"])) < F(1, 10**15):
                    raise ValueError((case, checks))
                verdict += ", flagged"
            counts[kind, "solved", verdict] += 1
            continue
        code, d = env["error"]["code"], env["error"]["details"]["fallback"]
        ref = exact(args["A"], args["b"])
        ok = {"rank_deficient": code == "E.NUMERICAL.SINGULAR" and ref is None,
              "work_budget": d["review_budget"]["estimated_work"] > 1_500_000,
              "not_representable": code == "E.NUMERICAL.OVERFLOW" and ref is not None}.get(d["reason"], False)
        if ok and d["reason"] == "not_representable":
            try:
                ok = max(map(abs, nearest(ref))) > 1e300   # x finite but residual norm overflowed
            except OverflowError:
                pass
        if not ok or env["result"] is not None:
            raise ValueError((case, code, d))
        counts[kind, "stopped", d["reason"]] += 1
    for key, v in sorted(counts.items()):
        print(*key, v)
    print("verified", sum(counts.values()), "of", count)


def timing(server, reps=101):
    rows = [r for r in panel() if r["id"] in STOPPED]
    # Largest shapes the budget admits, the costliest elimination a caller can trigger.
    rng = random.Random(7)
    for m, n in ((128, 64), (100, 70), (40, 24), (24, 23)):
        a = [[rng.gauss(0, 1) for _ in range(n)] for _ in range(m)]
        for r in a:
            r[1] = 2*r[0]
        a[0][1] *= 1+2.0**-51
        rows.append(dict(id=f"{m}x{n}", params=dict(name="linalg.system.solve", arguments=dict(
            A=enc(a), b=enc([[rng.gauss(0, 1)] for _ in range(m)])))))
    with subprocess.Popen([server], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        for r in rows:
            msgs = message(r), message(with_fallback(r))
            times = [[], []]
            for rep in range(reps if r["id"] in STOPPED else 5):
                for arm in ((0, 1), (1, 0))[rep % 2]:
                    ns, env = run(proc, msgs[arm])
                    times[arm].append(ns/1e6)
                    if arm:
                        d = env["trust"]["derived"] if env["trust"] else env["error"]["details"]
            f = d["fallback"]
            print(r["id"], "median ms stop %.3f, fallback %.3f, max %.3f" % (*map(median, times), max(times[1])),
                  f["status"], f.get("reason", ""), f["review_budget"]["estimated_work"], f["review_budget"]["bit_span"])
        proc.stdin.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", default=SERVER)
    parser.add_argument("--before", help="baseline binary (262ffe4) for the 300-case on/off regression")
    parser.add_argument("--output", type=Path, help="JSONL record of the regression")
    parser.add_argument("--stress", type=int, metavar="N")
    parser.add_argument("--timing", action="store_true")
    args = parser.parse_args()
    pair(args.server)
    if args.before:
        regression(args.server, args.before, args.output)
    if args.stress:
        stress(args.server, args.stress)
    if args.timing:
        timing(args.server)
