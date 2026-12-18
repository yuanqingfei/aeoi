"""CF-6 rules for stats.doseresponse.bmd (spec 10.97, v0.5.3).

The runner recomputes every fitted model's SSE, log-likelihood, AIC and lack-of-fit p-value from
the returned parameters, checks selection, recomputes the BMR target and BMD root, and verifies
the profile-likelihood BMDL/BMDU by re-fitting the selected model in SciPy.  Independent golden
reference values come from scripts/golden/gen_golden_bmd.py (separate code); tolerances come from
the suite, never from the implementation's self-reported values.
"""
import math

import numpy as np
from scipy.optimize import least_squares
from scipy.stats import chi2, norm

from rules_control import check

_BMD_MEAN = {"Lin": 2, "Poly2": 3, "Power": 3, "Hill": 4, "Exp2": 2, "Exp3": 3, "Exp4": 3, "Exp5": 4}
_BMD_ORDER = ["Lin", "Poly2", "Power", "Hill", "Exp2", "Exp3", "Exp4", "Exp5"]
_BMD_PARAMS = {
    "Lin": ["g", "beta"], "Poly2": ["g", "beta1", "beta2"], "Power": ["g", "v", "n"],
    "Hill": ["g", "v", "k", "n"], "Exp2": ["a", "b"], "Exp3": ["a", "b", "d"],
    "Exp4": ["a", "b", "c"], "Exp5": ["a", "b", "c", "d"],
}


def _bmd_eval(name, sign, p, d):
    if name == "Lin":
        return p[0] + p[1] * d
    if name == "Poly2":
        return p[0] + p[1] * d + p[2] * d * d
    if name == "Power":
        return p[0] + p[1] * (d ** p[2])
    if name == "Hill":
        dn = d ** p[3]
        return p[0] + p[1] * (dn / (p[2] ** p[3] + dn) if d > 0 else 0.0)
    if name == "Exp2":
        return p[0] * math.exp(p[1] * d)
    if name == "Exp3":
        return p[0] * math.exp(sign * ((abs(p[1]) * d) ** p[2]))
    if name == "Exp4":
        return p[0] * (p[2] - (p[2] - 1.0) * math.exp(-p[1] * d))
    if name == "Exp5":
        return p[0] * (p[2] - (p[2] - 1.0) * math.exp(-((p[1] * d) ** p[3])))
    raise KeyError(name)


def _bmd_bounds(name, sign):
    big = 1e12
    s_lo, s_hi = (0.0, big) if sign > 0 else (-big, 0.0)
    b_lo, b_hi = (1e-9, 100.0) if sign > 0 else (-100.0, -1e-9)
    c_lo, c_hi = (1.0 + 1e-9, 1e6) if sign > 0 else (1e-9, 1.0 - 1e-9)
    return {
        "Lin": ([-big, s_lo], [big, s_hi]),
        "Poly2": ([-big, s_lo, s_lo], [big, s_hi, s_hi]),
        "Power": ([-big, s_lo, 1.0], [big, s_hi, 18.0]),
        "Hill": ([-big, s_lo, 1e-6, 1.0], [big, s_hi, 5.0, 18.0]),
        "Exp2": ([1e-12, b_lo], [big, b_hi]),
        "Exp3": ([1e-12, b_lo, 1.0], [big, b_hi, 18.0]),
        "Exp4": ([1e-12, 1e-9, c_lo], [big, 100.0, c_hi]),
        "Exp5": ([1e-12, 1e-9, c_lo, 1.0], [big, 100.0, c_hi, 18.0]),
    }[name]


def _bmd_data(req):
    dose = [float(v) for v in req["dose"]]
    if "response" in req:
        rows = [[float(v) for v in row] for row in req["response"]]
        n = [float(len(r)) for r in rows]
        mean = [float(np.mean(r)) for r in rows]
        sd = [float(np.std(r, ddof=1)) if len(r) > 1 else 0.0 for r in rows]
        control = rows[0]
    else:
        n = [float(v) for v in req["n"]]
        mean = [float(v) for v in req["mean"]]
        sd = [float(v) for v in req["sd"]]
        control = None
    return dose, n, mean, sd, control


def _bmd_quantile7(xs, p):
    xs = sorted(xs)
    n = len(xs)
    if n == 1:
        return xs[0]
    h = (n - 1) * min(max(p, 0.0), 1.0)
    lo = int(math.floor(h))
    hi = min(lo + 1, n - 1)
    return xs[lo] + (h - lo) * (xs[hi] - xs[lo])


def _bmd_target_ll(name, sign, p, req, dose, n, mean, sd, control, within):
    bm = req.get("bmr") or {}
    kind = bm.get("type", "std_dev")
    defaults = {"relative": 0.1, "std_dev": 1.0, "sample_mean": 1.0, "model_mean": 1.0, "control_quantile": 1.0}
    value = float(bm.get("value", defaults.get(kind, float("nan"))))
    m0 = _bmd_eval(name, sign, p, 0.0)
    N = float(sum(n))
    pm = _BMD_MEAN[name]
    sse = sum(n[i] * (mean[i] - _bmd_eval(name, sign, p, dose[i])) ** 2 for i in range(len(dose)))
    resid_sd = math.sqrt((within + sse) / (N - pm)) if N > pm else float("nan")
    if kind == "relative":
        target = m0 + sign * value * abs(m0)
    elif kind == "absolute":
        target = m0 + sign * value
    elif kind == "std_dev":
        target = m0 + sign * value * sd[0]
    elif kind == "point":
        target = value
    elif kind == "sample_mean":
        target = mean[0] + sign * value * resid_sd
    elif kind == "model_mean":
        target = m0 + sign * value * resid_sd
    elif kind == "control_quantile":
        z = abs(value)
        phi = 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))
        target = _bmd_quantile7(control, phi if sign > 0 else 1.0 - phi)
    else:
        raise KeyError(kind)
    return kind, value, target, resid_sd


def _bmd_root(name, sign, p, target, dose):
    f = lambda d: _bmd_eval(name, sign, p, d) - target
    f0 = f(0.0)
    if f0 == 0.0:
        return None
    want_neg = sign > 0
    if (f0 < 0) != want_neg:
        return None
    hi = max(dose) if max(dose) > 0 else 1.0
    fhi = f(hi)
    while hi < 1e12 * max(1.0, max(dose)) and (fhi < 0) == want_neg:
        hi *= 2.0
        fhi = f(hi)
    if (fhi < 0) == want_neg:
        return None
    lo, flo = 0.0, f0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if (fm < 0) == want_neg:
            lo = mid
        else:
            hi = mid
        if hi - lo <= 1e-13 * max(1.0, hi):
            break
    return 0.5 * (lo + hi)


def _bmd_reconstruct(name, sign, target, bmd, free):
    p = [0.0] + list(free)
    if name == "Lin":
        p[0] = target - p[1] * bmd
    elif name == "Poly2":
        p[0] = target - p[1] * bmd - p[2] * bmd * bmd
    elif name == "Power":
        p[0] = target - p[1] * (bmd ** p[2])
    elif name == "Hill":
        dn = bmd ** p[3]
        p[0] = target - p[1] * (dn / (p[2] ** p[3] + dn) if bmd > 0 else 0.0)
    elif name == "Exp2":
        p[0] = target / math.exp(p[1] * bmd)
    elif name == "Exp3":
        p[0] = target / math.exp(sign * ((abs(p[1]) * bmd) ** p[2]))
    elif name == "Exp4":
        p[0] = target / (p[2] - (p[2] - 1.0) * math.exp(-p[1] * bmd))
    elif name == "Exp5":
        p[0] = target / (p[2] - (p[2] - 1.0) * math.exp(-((p[1] * bmd) ** p[3])))
    return p


def _bmd_ll_from_sse(sse, within, N):
    sig = (within + sse) / N
    return -0.5 * N * (math.log(2 * math.pi) + math.log(sig) + 1.0)


def _bmd_profile_ll(name, sign, params, dose, n, mean, within, target, bmd):
    lb, ub = _bmd_bounds(name, sign)
    flb, fub = lb[1:], ub[1:]
    x0 = [min(max(params[k], flb[k - 1]), fub[k - 1]) for k in range(1, len(params))]
    def resid(free):
        full = _bmd_reconstruct(name, sign, target, bmd, free)
        a = full[0]
        if not np.isfinite(a) or a < lb[0] or a > ub[0]:
            return np.full(len(dose), 1e6)
        return np.sqrt(n) * (np.array([_bmd_eval(name, sign, full, d) for d in dose]) - np.array(mean))
    try:
        r = least_squares(resid, x0, bounds=(flb, fub), method="trf", xtol=1e-12, ftol=1e-12, gtol=1e-12, max_nfev=4000)
    except Exception:
        return float("-inf")
    return _bmd_ll_from_sse(float(np.sum(r.fun ** 2)), within, float(sum(n)))


def rule_bmd(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    dose, n, mean, sd, control = _bmd_data(req)
    G = len(dose); N = float(sum(n)); within = sum((n[i] - 1.0) * sd[i] ** 2 for i in range(G))
    dbar = sum(n[i] * dose[i] for i in range(G)) / N
    ybar = sum(n[i] * mean[i] for i in range(G)) / N
    sxy = sum(n[i] * (dose[i] - dbar) * (mean[i] - ybar) for i in range(G))
    sign = 1.0 if sxy >= 0 else -1.0
    if req.get("direction") == "increasing":
        sign = 1.0
    elif req.get("direction") == "decreasing":
        sign = -1.0
    want_dir = "increasing" if sign > 0 else "decreasing"
    out = []
    out.append((f"direction = {want_dir} (auto: n-weighted slope sign)  [10.97]", r.get("direction") == want_dir, None, None, f"got {r.get('direction')}"))
    selected = r.get("selected_model")
    rows = r.get("models") or []
    want_models = req.get("models", _BMD_ORDER)
    out.append(("models echo the requested candidates in order  [O-1]", [m.get("name") for m in rows] == want_models, None, None, f"got {[m.get('name') for m in rows]}"))
    by_name = {m["name"]: m for m in rows}
    sel_row = by_name.get(selected, {})
    sel_params = [float(sel_row.get("parameters", {})[k]) for k in _BMD_PARAMS.get(selected, [])]
    thr = float(req.get("lof_threshold", 0.1))
    eligible = []
    max_ll_err = 0.0; max_aic_err = 0.0; max_lof_err = 0.0; bad_model = ""
    for m in rows:
        if m.get("status") != "fitted":
            continue
        name = m["name"]; p = [float(m["parameters"][k]) for k in _BMD_PARAMS[name]]
        sse = sum(n[i] * (mean[i] - _bmd_eval(name, sign, p, dose[i])) ** 2 for i in range(G))
        pm = _BMD_MEAN[name]
        ll = _bmd_ll_from_sse(sse, within, N)
        aic = -2.0 * ll + 2.0 * (pm + 1.0)
        if G > pm and within > 0:
            sig_a1 = within / N
            ll_a1 = -0.5 * N * (math.log(2 * math.pi) + math.log(sig_a1) + 1.0)
            c2 = max(2.0 * (ll_a1 - ll), 0.0)
            pv = float(chi2.sf(c2, G - pm))
        else:
            pv = None
        if m.get("log_likelihood") is not None:
            max_ll_err = max(max_ll_err, abs(float(m["log_likelihood"]) - ll) / max(1.0, abs(ll)))
        if m.get("aic") is not None:
            max_aic_err = max(max_aic_err, abs(float(m["aic"]) - aic))
        if pv is not None and m.get("lof_pvalue") is not None:
            max_lof_err = max(max_lof_err, abs(float(m["lof_pvalue"]) - pv))
        if m.get("lof_pass") != (pv is not None and pv > thr):
            bad_model = name
        if pv is not None and pv > thr:
            eligible.append((name, aic, pm))
    out.append(check("recomputed log-likelihood of fitted rows (relative)  [10.97]", max_ll_err, 1e-8))
    out.append(check("recomputed AIC (−2LL + 2(p_mean+1), all parameters counted)  [10.97]", max_aic_err, 1e-6))
    out.append(check("recomputed LOF p-value (χ² fitted vs saturated-mean, df=G−p_mean)  [10.97]", max_lof_err, 1e-6))
    out.append(("lof_pass flags match recomputed p > lof_threshold  [10.97]", bad_model == "", None, None, f"model {bad_model} disagrees"))
    if eligible:
        best = min(eligible, key=lambda t: (t[1], t[2], _BMD_ORDER.index(t[0])))
        out.append(("selected model minimises AIC among LOF-passing models  [10.97]", selected == best[0], None, None, f"selected {selected}, recomputed best {best[0]}"))
    else:
        out.append(("at least one LOF-passing model  [10.97]", False, None, None, "none"))
    kind, value, target, resid_sd = _bmd_target_ll(selected, sign, sel_params, req, dose, n, mean, sd, control, within)
    bmr = r.get("bmr") or {}
    out.append(("bmr.type / value echo  [O-1]", bmr.get("type") == kind and abs(float(bmr.get("value", float("nan"))) - value) <= 1e-12 * max(1.0, value), None, None, f"got {bmr.get('type')} {bmr.get('value')}"))
    out.append(check("BMR target recomputed from the selected model / BMR definition  [10.97]", abs(float(bmr.get("target", float("nan"))) - target) / max(1.0, abs(target)), 1e-10))
    out.append(check("selected model bmr_target recomputed  [10.97]", abs(float(sel_row.get("bmr_target", float("nan"))) - target) / max(1.0, abs(target)), 1e-10))
    bmd_want = _bmd_root(selected, sign, sel_params, target, dose)
    bmd = float(r.get("bmd"))
    out.append(check("BMD = positive root m(BMD)=target, recomputed from parameters  [10.97]", abs(bmd - bmd_want) / max(1.0, abs(bmd_want)), 1e-8))
    if "bmd" in e:
        out.append(check("BMD vs independent reference  [10.97 T2]", abs(bmd - e["bmd"]) / max(1.0, abs(e["bmd"])), 1e-6))
    out.append(("bmd_within_observed_range matches BMD ≤ max dose  [10.97]", r.get("bmd_within_observed_range") == (bmd <= max(dose) * (1 + 1e-12)), None, None, f"got {r.get('bmd_within_observed_range')}"))
    conf = float(req.get("confidence_level", 0.95))
    z = float(norm.ppf(conf)); q = z * z
    lmax = _bmd_ll_from_sse(sum(n[i] * (mean[i] - _bmd_eval(selected, sign, sel_params, dose[i])) ** 2 for i in range(G)), within, N)
    for side, key in [("lower", "bmdl"), ("upper", "bmdu")]:
        got = r.get(key)
        if got is None:
            continue
        got = float(got)
        prof = _bmd_profile_ll(selected, sign, sel_params, dose, n, mean, within, target, got)
        drop = 2.0 * (lmax - prof)
        if key == "bmdl" and got == 0.0:
            out.append(check(f"BMDL at 0: profile drop 2(LLmax−LL(0)) ≤ z² = {q:.6f}  [10.97]", max(drop - q, 0.0), 0.05))
        else:
            out.append(check(f"profile likelihood at {side} bound: 2(LLmax−LL(b)) = z² = {q:.6f}  [10.97]", abs(drop - q), 0.05))
        if key in e and e[key] is not None:
            out.append(check(f"{key} vs independent reference  [10.97 T2]", abs(got - e[key]) / max(1.0, abs(e[key])), 1e-3))
    if e.get("bmdl") is not None and r.get("bmdl") is not None:
        out.append(("BMDL ≤ BMD  [10.97]", float(r["bmdl"]) <= bmd + 1e-12, None, None, f"{r.get('bmdl')} > {bmd}"))
    if e.get("bmdu") is not None and r.get("bmdu") is not None:
        out.append(("BMD ≤ BMDU  [10.97]", bmd <= float(r["bmdu"]) + 1e-12, None, None, f"{bmd} > {r.get('bmdu')}"))
    codes = [w.get("code") for w in env.get("warnings", [])]
    want_warn = case.get("expected_warning")
    if want_warn:
        out.append((f"expected warning {want_warn}  [10.97]", want_warn in codes, None, None, f"warnings={codes}"))
    return out
