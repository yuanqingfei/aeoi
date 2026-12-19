"""CF-6 rules for stats.doseresponse.bmd (spec 10.97, v0.5.4).

The runner recomputes every fitted model's SSE, log-likelihood, AIC and lack-of-fit p-value from
the returned parameters, checks selection, recomputes the BMR target and BMD root, and verifies
the profile-likelihood BMDL/BMDU by re-fitting the selected model in SciPy with the
candidate-dependent BMR constraint m_θ(b) = T(θ) (BMD-2 / BMD-7).  Independent golden reference
values come from scripts/golden/gen_golden_bmd.py (separate code); tolerances come from the
suite, never from the implementation's self-reported values.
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


def _bmd_check_bound(v, lo, hi):
    if not math.isfinite(v):
        return None
    if v < lo - 1e-12 * max(1.0, abs(lo)) or v > hi + 1e-12 * max(1.0, abs(hi)):
        return None
    return min(max(v, lo), hi)


def _bmd_exp45_u_bounds(sign, f, c_lo, c_hi):
    if sign > 0:
        u_lo, u_hi = f / (c_hi - 1.0), f / (c_lo - 1.0)
    else:
        u_lo, u_hi = f / (1.0 - c_lo), f / (1.0 - c_hi)
    if not math.isfinite(u_lo) or u_lo < 0.0 or u_lo >= 1.0:
        return None
    return u_lo, (u_hi if math.isfinite(u_hi) and u_hi > 0.0 else float("inf"))


def _bmd_ll_from_sse(sse, within, N):
    sig = (within + sse) / N
    return -0.5 * N * (math.log(2 * math.pi) + math.log(sig) + 1.0)


def _bmd_profile_ll(name, sign, params, dose, n, mean, sd, within, kind, value, resid_sd, target, bmd):
    """Independent candidate-dependent profile log-likelihood enforcing m_θ(b) = T(θ) (BMD-7)."""
    lb, ub = _bmd_bounds(name, sign)
    dose_a = np.asarray(dose, float)
    n_a = np.asarray(n, float)
    mean_a = np.asarray(mean, float)
    w = np.sqrt(n_a)
    N = float(sum(n))
    mp = list(params)

    if kind in ("point", "control_quantile", "sample_mean"):
        mode, param = "fixed_target", float(target)
    elif kind == "relative":
        mode, param = "relative", float(value)
    elif kind == "absolute":
        mode, param = "fixed_shift", float(sign * value)
    elif kind == "std_dev":
        mode, param = "fixed_shift", float(sign * value * sd[0])
    elif kind == "model_mean":
        mode, param = "fixed_shift", float(sign * value * resid_sd)
    else:
        raise KeyError(kind)

    def run_ls(starts, flb, fub, build):
        best = None
        flb_a = np.asarray(flb, float)
        fub_a = np.asarray(fub, float)
        for s in starts:
            x0 = np.clip(np.asarray(s, float), flb_a, fub_a)
            if build(x0) is None:
                continue

            def resid(free):
                full = build(free)
                if full is None:
                    return np.full(len(dose), 1e12)
                vals = w * (np.array([_bmd_eval(name, sign, full, d) for d in dose]) - mean_a)
                return vals if np.all(np.isfinite(vals)) else np.full(len(dose), 1e12)

            try:
                res = least_squares(
                    resid, x0, bounds=(flb_a, fub_a), method="trf", x_scale="jac",
                    xtol=1e-12, ftol=1e-12, gtol=1e-12, max_nfev=4000,
                )
            except Exception:
                continue
            full = build(res.x)
            if full is None:
                continue
            vals = w * (np.array([_bmd_eval(name, sign, full, d) for d in dose]) - mean_a)
            if not np.all(np.isfinite(vals)):
                continue
            sse = float(np.sum(vals * vals))
            if best is None or sse < best:
                best = sse
        return best

    if mode == "fixed_target":
        if name == "Lin":
            blo, bhi = lb[1], ub[1]
            if bmd > 0.0:
                blo = max(blo, (param - ub[0]) / bmd)
                bhi = min(bhi, (param - lb[0]) / bmd)
            elif _bmd_check_bound(param, lb[0], ub[0]) is None:
                return float("-inf")
            if blo > bhi:
                return float("-inf")
            u = dose_a - bmd
            suu = float(np.sum(n_a * u * u))
            beta = float(np.sum(n_a * u * (mean_a - param)) / suu) if suu > 0 else mp[1]
            beta = min(max(beta, blo), bhi)
            g = _bmd_check_bound(param - beta * bmd, lb[0], ub[0])
            if g is None:
                return float("-inf")
            sse = float(np.sum(n_a * (g + beta * dose_a - mean_a) ** 2))
            return _bmd_ll_from_sse(sse, within, N)

        def build(free):
            p = [0.0] + [float(v) for v in free]
            if name == "Poly2":
                lv = param - p[1] * bmd - p[2] * bmd * bmd
            elif name == "Power":
                lv = param - p[1] * (bmd ** p[2])
            elif name == "Hill":
                dn = bmd ** p[3]
                lv = param - p[1] * (dn / (p[2] ** p[3] + dn) if bmd > 0 else 0.0)
            elif name == "Exp2":
                if param <= 0:
                    return None
                lv = param / math.exp(p[1] * bmd)
            elif name == "Exp3":
                if param <= 0:
                    return None
                lv = param / math.exp(sign * ((abs(p[1]) * bmd) ** p[2]))
            elif name == "Exp4":
                den = p[2] - (p[2] - 1.0) * math.exp(-p[1] * bmd)
                if param <= 0 or den <= 0:
                    return None
                lv = param / den
            elif name == "Exp5":
                den = p[2] - (p[2] - 1.0) * math.exp(-((p[1] * bmd) ** p[3]))
                if param <= 0 or den <= 0:
                    return None
                lv = param / den
            else:
                return None
            lv = _bmd_check_bound(lv, lb[0], ub[0])
            if lv is None:
                return None
            p[0] = lv
            return p

        starts = [mp[1:]]
        if build(starts[0]) is None:
            starts.append([0.5 * mp[1]] + mp[2:])
        sse = run_ls(starts, lb[1:], ub[1:], build)
    elif mode == "relative":
        f = param
        if name == "Lin":
            gs = 1.0 if mp[0] >= 0 else -1.0
            k = gs * sign * bmd / f
            blo, bhi = lb[1], ub[1]
            if abs(k) > 0:
                lim = min(abs(ub[0]), abs(lb[0])) / abs(k)
                blo, bhi = max(blo, -lim), min(bhi, lim)
            if blo > bhi:
                return float("-inf")
            u = k + dose_a
            suu = float(np.sum(n_a * u * u))
            beta = float(np.sum(n_a * u * mean_a) / suu) if suu > 0 else mp[1]
            beta = min(max(beta, blo), bhi)
            g = _bmd_check_bound(beta * k, lb[0], ub[0])
            if g is None:
                return float("-inf")
            sse = float(np.sum(n_a * (g + beta * dose_a - mean_a) ** 2))
            return _bmd_ll_from_sse(sse, within, N)
        elif name in ("Poly2", "Power", "Hill"):
            gs = 1.0 if mp[0] >= 0 else -1.0

            def build(free):
                if name == "Poly2":
                    dm = free[0] * bmd + free[1] * bmd * bmd
                elif name == "Power":
                    dm = free[0] * (bmd ** free[1])
                else:
                    dn = bmd ** free[2]
                    dm = free[0] * (dn / (free[1] ** free[2] + dn) if bmd > 0 else 0.0)
                g = _bmd_check_bound(gs * sign * dm / f, lb[0], ub[0])
                return None if g is None else [g] + [float(v) for v in free]

            starts = [mp[1:]]
            if name == "Power":
                starts.append([mp[1], 1.5])
            elif name == "Hill":
                starts.append([mp[1], mp[2], 1.5])
            sse = run_ls(starts, lb[1:], ub[1:], build)
        elif name == "Exp2":
            if bmd <= 0 or 1.0 + sign * f <= 0:
                return float("-inf")
            br = _bmd_check_bound(math.log1p(sign * f) / bmd, lb[1], ub[1])
            if br is None:
                return float("-inf")
            r = np.exp(br * dose_a)
            if not np.all(np.isfinite(r)):
                return float("-inf")
            srr = float(np.sum(n_a * r * r))
            a = min(max(float(np.sum(n_a * r * mean_a) / srr), lb[0]), ub[0])
            sse = float(np.sum(n_a * (a * r - mean_a) ** 2))
            return _bmd_ll_from_sse(sse, within, N)
        elif name == "Exp3":
            if bmd <= 0 or 1.0 + sign * f <= 0:
                return float("-inf")
            L = sign * math.log1p(sign * f)
            if L <= 0:
                return float("-inf")
            lnL = math.log(L)
            p_lo, p_hi = lb[2], ub[2]
            ln_lo, ln_hi = math.log(1e-9 * bmd), math.log(100.0 * bmd)
            if lnL > 0:
                if ln_hi <= 0:
                    return float("-inf")
                p_lo = max(p_lo, lnL / ln_hi)
                if ln_lo > 0:
                    p_hi = min(p_hi, lnL / ln_lo)
            elif lnL < 0:
                if ln_lo >= 0:
                    return float("-inf")
                p_lo = max(p_lo, lnL / ln_lo)
                if ln_hi < 0:
                    p_hi = min(p_hi, lnL / ln_hi)
            if p_lo > p_hi:
                return float("-inf")

            def build(free):
                a, p = float(free[0]), float(free[1])
                br = _bmd_check_bound(sign * math.exp(lnL / p) / bmd, lb[1], ub[1])
                return None if (br is None or not (lb[0] <= a <= ub[0])) else [a, br, p]

            starts = [[mp[0], min(max(mp[2], p_lo), p_hi)], [mp[0], p_lo], [mp[0], 0.5 * (p_lo + p_hi)]]
            sse = run_ls(starts, [lb[0], p_lo], [ub[0], p_hi], build)
        elif name == "Exp4":
            if bmd <= 0 or 1.0 + sign * f <= 0:
                return float("-inf")
            ubd = _bmd_exp45_u_bounds(sign, f, lb[2], ub[2])
            if ubd is None:
                return float("-inf")
            u_lo, u_hi = ubd
            b_lo = max(lb[1], -math.log1p(-u_lo) / bmd)
            b_hi = min(ub[1], -math.log1p(-u_hi) / bmd) if u_hi < 1.0 else ub[1]
            if b_lo > b_hi:
                return float("-inf")

            def build(free):
                a, br = float(free[0]), float(free[1])
                den = math.expm1(-br * bmd)
                if den == 0 or not math.isfinite(den):
                    return None
                c = _bmd_check_bound(1.0 - (sign * f) / den, lb[2], ub[2])
                return None if c is None else [a, br, c]

            starts = [[mp[0], min(max(mp[1], b_lo), b_hi)], [mp[0], 0.5 * (b_lo + b_hi)]]
            sse = run_ls(starts, [lb[0], b_lo], [ub[0], b_hi], build)
        elif name == "Exp5":
            if bmd <= 0 or 1.0 + sign * f <= 0:
                return float("-inf")
            ubd = _bmd_exp45_u_bounds(sign, f, lb[2], ub[2])
            if ubd is None:
                return float("-inf")
            u_lo, u_hi = ubd
            w_lo = max(1e-15, -math.log1p(-u_lo))
            w_hi = min(700.0, -math.log1p(-u_hi)) if u_hi < 1.0 else 700.0
            if w_lo > w_hi:
                return float("-inf")

            def build(free):
                a, w, p = float(free[0]), float(free[1]), float(free[2])
                if w <= 0 or not math.isfinite(w) or not math.isfinite(p):
                    return None
                den = math.expm1(-w)
                if den == 0 or not math.isfinite(den):
                    return None
                c = _bmd_check_bound(1.0 - (sign * f) / den, lb[2], ub[2])
                br = _bmd_check_bound(math.exp(math.log(w) / p) / bmd, lb[1], ub[1])
                return None if (c is None or br is None) else [a, br, c, p]

            w_mle = min(max((mp[1] * bmd) ** mp[3], w_lo), w_hi)
            starts = []
            for p_try in (mp[3], 1.0, 2.0, 4.0):
                pw = min(max(p_try, lb[3]), ub[3])
                lo = max(w_lo, (lb[1] * bmd) ** pw)
                hi = min(w_hi, (ub[1] * bmd) ** pw)
                if math.isfinite(lo) and math.isfinite(hi) and lo <= hi:
                    wc = min(max(w_mle, lo), hi)
                    if build([mp[0], wc, pw]) is not None:
                        starts.append([mp[0], wc, pw])
            sse = run_ls(starts, [lb[0], w_lo, lb[3]], [ub[0], w_hi, ub[3]], build) if starts else None
        else:
            return float("-inf")
    else:  # fixed_shift
        delta = param
        if bmd <= 0 or delta == 0:
            return float("-inf")
        if name == "Lin":
            beta = _bmd_check_bound(delta / bmd, lb[1], ub[1])
            if beta is None:
                return float("-inf")
            g = min(max(float(np.sum(n_a * (mean_a - beta * dose_a)) / N), lb[0]), ub[0])
            sse = float(np.sum(n_a * (g + beta * dose_a - mean_a) ** 2))
            return _bmd_ll_from_sse(sse, within, N)
        elif name == "Poly2":
            l1 = (delta / bmd - ub[1]) / bmd
            l2 = (delta / bmd - lb[1]) / bmd
            b2_lo, b2_hi = max(lb[2], min(l1, l2)), min(ub[2], max(l1, l2))
            if b2_lo > b2_hi:
                return float("-inf")

            def build(free):
                g, b2 = float(free[0]), float(free[1])
                b1 = _bmd_check_bound(delta / bmd - b2 * bmd, lb[1], ub[1])
                return None if b1 is None else [g, b1, b2]

            sse = run_ls([[mp[0], min(max(mp[2], b2_lo), b2_hi)], [mp[0], 0.5 * (b2_lo + b2_hi)]],
                         [lb[0], b2_lo], [ub[0], b2_hi], build)
        elif name == "Power":
            n_lo, n_hi = lb[2], ub[2]
            v_max = max(abs(lb[1]), abs(ub[1]))
            if bmd < 1.0 and abs(delta) < v_max:
                n_hi = min(n_hi, math.log(abs(delta) / v_max) / math.log(bmd))
            elif bmd > 1.0 and abs(delta) > v_max:
                n_lo = max(n_lo, math.log(abs(delta) / v_max) / math.log(bmd))
            if n_lo > n_hi:
                return float("-inf")

            def build(free):
                g, n_exp = float(free[0]), float(free[1])
                bn = bmd ** n_exp
                if bn <= 0 or not math.isfinite(bn):
                    return None
                v = _bmd_check_bound(delta / bn, lb[1], ub[1])
                return None if v is None else [g, v, n_exp]

            sse = run_ls([[mp[0], min(max(mp[2], n_lo), n_hi)], [mp[0], n_lo]], [lb[0], n_lo], [ub[0], n_hi], build)
        elif name == "Hill":
            def build(free):
                g, k, n_exp = float(free[0]), float(free[1]), float(free[2])
                v = _bmd_check_bound(delta * (1.0 + (k / bmd) ** n_exp), lb[1], ub[1])
                return None if v is None else [g, v, k, n_exp]

            sse = run_ls([[mp[0], mp[2], mp[3]], [mp[0], min(mp[2], bmd), 1.5]],
                         [lb[0], lb[2], lb[3]], [ub[0], ub[2], ub[3]], build)
        elif name == "Exp2":
            q_lo, q_hi = delta / ub[0], delta / lb[0]
            b_lo, b_hi = lb[1], ub[1]
            if sign > 0:
                if math.isfinite(q_lo) and q_lo > 0:
                    b_lo = max(b_lo, math.log1p(q_lo) / bmd)
                if math.isfinite(q_hi) and q_hi > 0:
                    b_hi = min(b_hi, math.log1p(q_hi) / bmd)
            else:
                if q_lo <= -1.0:
                    return float("-inf")
                b_hi = min(b_hi, math.log1p(q_lo) / bmd)
                if q_hi > -1.0:
                    b_lo = max(b_lo, math.log1p(q_hi) / bmd)
            if b_lo > b_hi:
                return float("-inf")

            def build(free):
                br = float(free[0])
                den = math.expm1(br * bmd)
                if den == 0 or not math.isfinite(den):
                    return None
                a = _bmd_check_bound(delta / den, lb[0], ub[0])
                return None if a is None else [a, br]

            sse = run_ls([[min(max(mp[1], b_lo), b_hi)], [0.5 * (b_lo + b_hi)]], [b_lo], [b_hi], build)
        elif name == "Exp3":
            def build(free):
                br, p = float(free[0]), float(free[1])
                den = math.expm1(sign * ((abs(br) * bmd) ** p))
                if den == 0 or not math.isfinite(den):
                    return None
                a = _bmd_check_bound(delta / den, lb[0], ub[0])
                return None if a is None else [a, br, p]

            sse = run_ls([[mp[1], mp[2]], [mp[1], 1.5]], [lb[1], lb[2]], [ub[1], ub[2]], build)
        elif name == "Exp4":
            def build(free):
                br, c = float(free[0]), float(free[1])
                den = -(c - 1.0) * math.expm1(-br * bmd)
                if den == 0 or not math.isfinite(den):
                    return None
                a = _bmd_check_bound(delta / den, lb[0], ub[0])
                return None if a is None else [a, br, c]

            sse = run_ls([[mp[1], mp[2]], [max(0.5 * mp[1], lb[1]), mp[2]]], [lb[1], lb[2]], [ub[1], ub[2]], build)
        elif name == "Exp5":
            def build(free):
                br, c, p = float(free[0]), float(free[1]), float(free[2])
                den = -(c - 1.0) * math.expm1(-((br * bmd) ** p))
                if den == 0 or not math.isfinite(den):
                    return None
                a = _bmd_check_bound(delta / den, lb[0], ub[0])
                return None if a is None else [a, br, c, p]

            sse = run_ls([[mp[1], mp[2], mp[3]], [mp[1], mp[2], 1.5]],
                         [lb[1], lb[2], lb[3]], [ub[1], ub[2], ub[3]], build)
        else:
            return float("-inf")
    if sse is None:
        return float("-inf")
    return _bmd_ll_from_sse(sse, within, N)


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
        prof = _bmd_profile_ll(selected, sign, sel_params, dose, n, mean, sd, within, kind, value, resid_sd, target, got)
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
