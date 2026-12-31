"""Offline audit of the P9 stability flags. No model or network calls."""
import argparse
from collections import Counter
from fractions import Fraction as F
import json
import math
import random
import subprocess
from pathlib import Path

from blind_local import SERVER, message
from p7_measure import call


def cases():
    rng = random.Random(9001)
    for _ in range(3000):
        w, c = rng.uniform(.5, 40), rng.uniform(.2, 5)
        e = rng.choice((-1, 1))*2.**-rng.randint(44, 56)
        den = [1., 2*e*w+c, w*w+2*e*w*c, w*w*c]
        _, a, b, d = map(F, den)
        assert min(a, b, d) > 0
        yield den, 0., a*b > d
    # Complex conjugate pair, squared radius = constant coefficient.
    for _ in range(3000):
        a = rng.uniform(-1.95, 1.95)
        d = 1. + rng.choice((-1, 1))*2.**-rng.randint(44, 56)
        assert F(a)**2 < 4*F(d)
        yield [1., a, d], 1., d < 1.


def request(proc, name, args):
    _, (env, _) = call(proc, message(dict(id="audit", params=dict(name=name, arguments=args))))
    if env["status"] not in ("ok", "ok_with_warnings"):
        raise ValueError((name, env.get("error")))
    return env


def verify_panel(proc):
    from p9_poles import DEST, DIGEST, frozen, check
    rows = frozen(DEST,DIGEST)
    ref = {r["case"]:r for r in map(json.loads,Path("reports/p9-poles.jsonl").read_bytes().splitlines())}
    if rows.keys()!=ref.keys() or len(rows)!=240:
        raise ValueError("Panel changed")
    counts = Counter()
    for key,row in rows.items():
        env = request(proc,row["params"]["name"],row["params"]["arguments"])
        proof = env["trust"]["condition"]["stability"]
        flag = env["result"]["stable"]
        bad = "/stable" in env["receipt"]["evidence"].get("unreliable",[])
        if proof["proved"] == bad or check(env)!=ref[key]["assessment"]:
            raise ValueError(("Guard or pole assessment",key))
        if bad and flag!=proof["rounded_stable"]:
            raise ValueError(("Fallback",key))
        if not bad:
            sys = row["params"]["arguments"]["system"]
            if sys["kind"] == "zpk":
                expected = all(F(x)**2+F(y)**2<1 if sys["ts"] else x<0 for x,y in sys["p"])
            elif row["reference"].get("no_poles"):
                expected = True
            else:
                expected = ref[key]["stable_exact"]
            if flag!=expected:
                raise ValueError(("Wrong proof",key))
            counts["checked"] += 1
        counts[proof["reason"] or "proved"] += 1
        counts["near"] += proof["near_boundary"]
    return counts


def run(server, verify):
    counts = {"continuous": Counter(), "discrete": Counter()}
    feedback = {}
    with subprocess.Popen([server], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        frozen_counts = verify_panel(proc) if verify else None
        for den, ts, stable in cases():
            c = counts["discrete" if ts else "continuous"]
            c["n"] += 1
            sys = dict(kind="tf", num=[1.], den=den, ts=ts)
            env = request(proc, "control.lti.poles_zeros", dict(system=sys, dcgain=False))
            result = env["result"]
            error = result["stable"] != stable
            if error:
                c["false_stable" if not stable else "false_unstable"] += 1
            poles = [complex(*z) for z in result["poles"]["data"]]
            gap = min(abs(abs(z)-1) if ts else abs(z.real)/max(1.,abs(z)) for z in poles)
            for k in (1, 4, 16, 64):
                hit = gap <= k * math.ulp(1.)
                c[f"near_{k}"] += hit
                c[f"missed_errors_{k}"] += error and not hit
            if verify:
                proof = env["trust"]["condition"]["stability"]
                codes = [w["code"] for w in env["warnings"]]
                if error or not proof["proved"] or proof["corrected"]!=(proof["rounded_stable"]!=stable):
                    raise ValueError(("Bad proof",den))
                if (proof["corrected"] or proof["near_boundary"]) and "W.NUMERICAL.ILL_CONDITIONED" not in codes:
                    raise ValueError(("Missing warning",den))
                c["corrected"] += proof["corrected"]
                c["near_with_bounds"] += proof["near_boundary"]
                continue
            step = request(proc, "control.lti.stepinfo", dict(system=sys, time=dict(
                mode="uniform", t_final=5., dt=1., unit="s")))
            if step["result"]["stable"] != stable:
                c["step_false_stable" if not stable else "step_false_unstable"] += 1
        # Unit negative feedback with closed-loop polynomial s + delta.
        for delta in (2.**-20, 2.**-30, 0., -2.**-30):
            plant = dict(kind="tf", num=[1.], den=[1., delta-1.], ts=0.)
            flags = {}
            for op in ("control.analysis.margin", "control.lti.nyquist", "control.analysis.loopsens"):
                args = json.loads(Path("examples",op,"request.json").read_bytes())
                args.pop("exec",None)
                if op.endswith("loopsens"):
                    args.update(plant=plant,controller=dict(kind="tf",num=[1.],den=[1.],ts=0.))
                else:
                    args.update(system=plant)
                flags[op] = request(proc,op,args)["result"]["closed_loop_stable"]
            feedback[str(delta)] = flags
        proc.stdin.close()
        if proc.wait(timeout=30):
            raise RuntimeError("MCP failed")
    out = dict(panel=counts, feedback=feedback)
    if verify:
        out["frozen"] = frozen_counts
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--server",type=Path,default=SERVER)
    parser.add_argument("--verify",action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(args.server,args.verify),indent=2))
