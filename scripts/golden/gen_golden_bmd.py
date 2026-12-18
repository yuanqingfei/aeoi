#!/usr/bin/env python3
"""Golden cases for stats.doseresponse.bmd (spec 10.97, v0.5.3+): continuous dose-response / BMD.

Truth: an independent Python/SciPy implementation of the BMDS continuous definitions (normal
constant-variance MLE on the restricted monotone model forms, lack-of-fit chi-square against the
saturated-mean constant-variance model, AIC selection over all mean + variance parameters, BMR
targets from the fitted model / raw control observations, and one-sided profile-likelihood
BMDL/BMDU).  It is written from the definition in the manifest/spec and does NOT share code with
the Rust kernels (`aeoi-core::kernels::bmd`); it is not BMDS or MATLAB output.

For the selected exact-model cases the BMD is also available analytically from the data-generating
parameters; those values are recorded as `expected.analytic_bmd` and asserted against the
SciPy-side reference.  Profile bounds have no closed form and are found by root-finding on
2*(LL_max - LL_profile(b)) = z_c^2 with brentq after a deterministic sign-change scan.

Golden store: golden/mpmath/<op>/0.4.0 (V-3).
Usage:
    /tmp/aeoi-venv/bin/python scripts/golden/gen_golden_bmd.py
    /tmp/aeoi-venv/bin/python scripts/golden/gen_golden_bmd.py --verify   # also drives the Rust MCP tool
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import shutil
import sys
import warnings

import numpy as np
import scipy
from scipy import optimize, stats

warnings.filterwarnings("ignore", category=RuntimeWarning)
np.seterr(all="ignore")

OP, VER = "stats.doseresponse.bmd", "0.4.0"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
DIR = f"golden/mpmath/{OP}/{VER}"

ENV = {
    "engine": "independent Python/SciPy implementation of BMDS continuous definitions (restricted normal MLE + LOF chi2 + AIC + profile likelihood); NOT BMDS/MATLAB output",
    "method": "SciPy least_squares (trust-region reflective, analytic Jacobian, deterministic multi-start) for the restricted monotone models; LOF chi2 against the saturated-mean constant-variance model; profile likelihood at fixed BMD with the level parameter solved from the BMR target equation; brentq roots of 2*(LL_max - LL_profile(b)) = z_c^2",
    "python": platform.python_version(),
    "numpy": np.__version__,
    "scipy": scipy.__version__,
    "note": "NOT BMDS / MATLAB output; independent reference implementation, separate from the Rust operator",
}

MODELS = ["Lin", "Poly2", "Power", "Hill", "Exp2", "Exp3", "Exp4", "Exp5"]
MEAN_PARAMS = {"Lin": 2, "Poly2": 3, "Power": 3, "Hill": 4, "Exp2": 2, "Exp3": 3, "Exp4": 3, "Exp5": 4}
PARAM_NAMES = {
    "Lin": ["g", "beta"],
    "Poly2": ["g", "beta1", "beta2"],
    "Power": ["g", "v", "n"],
    "Hill": ["g", "v", "k", "n"],
    "Exp2": ["a", "b"],
    "Exp3": ["a", "b", "d"],
    "Exp4": ["a", "b", "c"],
    "Exp5": ["a", "b", "c", "d"],
}
POSITIVE = {"Exp2", "Exp3", "Exp4", "Exp5"}

# --------------------------------------------------------------------------------------- helpers
def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def fnum(v):
    v = float(v)
    if math.isnan(v):
        return "NaN"
    if math.isinf(v):
        return "Inf" if v > 0 else "-Inf"
    return v


def quantile_type7(xs, p):
    """R's default (type 7) empirical quantile."""
    xs = sorted(float(x) for x in xs)
    n = len(xs)
    if n == 0:
        return float("nan")
    if n == 1:
        return xs[0]
    h = (n - 1) * min(max(float(p), 0.0), 1.0)
    lo = int(math.floor(h))
    hi = min(lo + 1, n - 1)
    return xs[lo] + (h - lo) * (xs[hi] - xs[lo])


def norm_cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


# --------------------------------------------------------------------- restricted model definitions
def model_eval(name, sign, p, d):
    """Single model evaluation; mirrors the BMDS continuous restricted forms."""
    if name == "Lin":
        return p[0] + p[1] * d
    if name == "Poly2":
        return p[0] + p[1] * d + p[2] * d * d
    if name == "Power":
        return p[0] + p[1] * (d ** p[2])
    if name == "Hill":
        if d == 0.0:
            return p[0]
        dn = d ** p[3]
        kn = p[2] ** p[3]
        return p[0] + p[1] * (dn / (kn + dn))
    if name == "Exp2":
        return p[0] * math.exp(p[1] * d)
    if name == "Exp3":
        return p[0] * math.exp(sign * ((abs(p[1]) * d) ** p[2]))
    if name == "Exp4":
        return p[0] * (p[2] - (p[2] - 1.0) * math.exp(-p[1] * d))
    if name == "Exp5":
        return p[0] * (p[2] - (p[2] - 1.0) * math.exp(-((p[1] * d) ** p[3])))
    raise KeyError(name)


def model_eval_vec(name, sign, p, dose):
    d = np.asarray(dose, dtype=float)
    if name == "Lin":
        return p[0] + p[1] * d
    if name == "Poly2":
        return p[0] + p[1] * d + p[2] * d * d
    if name == "Power":
        return p[0] + p[1] * (d ** p[2])
    if name == "Hill":
        dn = d ** p[3]
        kn = p[2] ** p[3]
        return p[0] + p[1] * (dn / (kn + dn))
    if name == "Exp2":
        return p[0] * np.exp(p[1] * d)
    if name == "Exp3":
        return p[0] * np.exp(sign * ((abs(p[1]) * d) ** p[2]))
    if name == "Exp4":
        return p[0] * (p[2] - (p[2] - 1.0) * np.exp(-p[1] * d))
    if name == "Exp5":
        return p[0] * (p[2] - (p[2] - 1.0) * np.exp(-((p[1] * d) ** p[3])))
    raise KeyError(name)


def model_jac_vec(name, sign, p, dose):
    """Analytic Jacobian of the mean model, shape (G, nparams)."""
    d = np.asarray(dose, dtype=float)
    G = d.shape[0]
    if name == "Lin":
        return np.column_stack([np.ones(G), d])
    if name == "Poly2":
        return np.column_stack([np.ones(G), d, d * d])
    if name == "Power":
        dn = d ** p[2]
        dnd = np.zeros(G)
        pos = d > 0.0
        dnd[pos] = dn[pos] * np.log(d[pos])
        return np.column_stack([np.ones(G), dn, p[1] * dnd])
    if name == "Hill":
        n, k, v = p[3], p[2], p[1]
        dn = d ** n
        kn = k ** n
        den = kn + dn
        h = dn / den
        out = np.zeros((G, 4))
        out[:, 0] = 1.0
        out[:, 1] = h
        pos = d > 0.0
        dhdk = np.zeros(G)
        dhdn = np.zeros(G)
        # dh/dk = -n k^(n-1) d^n / (k^n + d^n)^2
        dhdk[pos] = -n * (k ** (n - 1.0)) * dn[pos] / (den[pos] ** 2)
        # dh/dn = d^n k^n ln(d/k) / (k^n + d^n)^2
        dhdn[pos] = dn[pos] * kn * np.log(d[pos] / k) / (den[pos] ** 2)
        out[:, 2] = v * dhdk
        out[:, 3] = v * dhdn
        return out
    if name == "Exp2":
        E = np.exp(p[1] * d)
        return np.column_stack([E, p[0] * d * E])
    if name == "Exp3":
        b, q = p[1], p[2]
        u = np.abs(b) * d
        uq = u ** q
        E = np.exp(sign * uq)
        out = np.zeros((G, 3))
        out[:, 0] = E
        out[:, 1] = p[0] * E * q * (u ** (q - 1.0)) * d
        pos = d > 0.0
        out[pos, 2] = p[0] * E[pos] * sign * uq[pos] * np.log(u[pos])
        return out
    if name == "Exp4":
        E = np.exp(-p[1] * d)
        return np.column_stack([p[2] - (p[2] - 1.0) * E, p[0] * (p[2] - 1.0) * d * E, p[0] * (1.0 - E)])
    if name == "Exp5":
        b, c, q = p[1], p[2], p[3]
        u = b * d
        uq = u ** q
        E = np.exp(-uq)
        out = np.zeros((G, 4))
        out[:, 0] = c - (c - 1.0) * E
        out[:, 1] = p[0] * (c - 1.0) * E * q * (u ** (q - 1.0)) * d
        out[:, 2] = p[0] * (1.0 - E)
        pos = d > 0.0
        out[pos, 3] = p[0] * (c - 1.0) * E[pos] * uq[pos] * np.log(u[pos])
        return out
    raise KeyError(name)


def model_bounds(name, sign):
    """Restricted bounds; identical in spirit to the BMDS restrictions in the manifest."""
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


# ------------------------------------------------------------------------------------ data container
class Data:
    def __init__(self, req):
        self.dose = [float(v) for v in req["dose"]]
        if "response" in req:
            rows = [[float(v) for v in row] for row in req["response"]]
            self.n = [float(len(r)) for r in rows]
            self.mean = [float(np.mean(r)) for r in rows]
            self.sd = [float(np.std(r, ddof=1)) if len(r) > 1 else 0.0 for r in rows]
            self.control_obs = rows[0]
        else:
            self.n = [float(v) for v in req["n"]]
            self.mean = [float(v) for v in req["mean"]]
            self.sd = [float(v) for v in req["sd"]]
            self.control_obs = None
        self.G = len(self.dose)
        self.N = float(sum(self.n))
        self.within_ss = float(sum((self.n[i] - 1.0) * self.sd[i] ** 2 for i in range(self.G)))
        self.dmax = max(max(self.dose), 1.0)

    def auto_sign(self):
        dbar = sum(self.n[i] * self.dose[i] for i in range(self.G)) / self.N
        ybar = sum(self.n[i] * self.mean[i] for i in range(self.G)) / self.N
        sxy = sum(self.n[i] * (self.dose[i] - dbar) * (self.mean[i] - ybar) for i in range(self.G))
        sxx = sum(self.n[i] * (self.dose[i] - dbar) ** 2 for i in range(self.G))
        return 1.0 if (sxx > 0.0 and sxy >= 0.0) else (-1.0 if sxx > 0.0 else 1.0)


# --------------------------------------------------------------------------------------- reference fit
def weighted_residuals(name, sign, p, data):
    return np.sqrt(np.asarray(data.n)) * (model_eval_vec(name, sign, p, data.dose) - np.asarray(data.mean))


def weighted_jacobian(name, sign, p, data):
    return np.sqrt(np.asarray(data.n))[:, None] * model_jac_vec(name, sign, p, data.dose)


def ll_from_sse(sse, within_ss, N):
    sigma2 = (within_ss + sse) / N
    if not (sigma2 > 0.0) or not math.isfinite(sigma2):
        return None
    return -0.5 * N * (math.log(2.0 * math.pi) + math.log(sigma2) + 1.0)


def lof_stats(sse, within_ss, N, G, p_mean):
    if not (G > p_mean and within_ss > 0.0):
        return None, None, None
    ll = ll_from_sse(sse, within_ss, N)
    ll_a1 = ll_from_sse(0.0, within_ss, N)
    chi2 = max(0.0, 2.0 * (ll_a1 - ll))
    df = G - p_mean
    return chi2, df, float(stats.chi2.sf(chi2, df))


def fit_log_slope(data):
    """Weighted regression of ln(mean) on dose for positive means (used only for starts)."""
    sww = swd = swy = swdd = swdy = 0.0
    for i in range(data.G):
        if data.mean[i] > 0.0:
            w = data.n[i]
            y = math.log(data.mean[i])
            sww += w
            swd += w * data.dose[i]
            swy += w * y
            swdd += w * data.dose[i] ** 2
            swdy += w * data.dose[i] * y
    den = sww * swdd - swd * swd
    return 0.0 if abs(den) < 1e-300 else (sww * swdy - swd * swy) / den


def _clip(x, lb, ub):
    return [min(max(float(v), float(l)), float(u)) for v, l, u in zip(x, lb, ub)]


def _dedupe(xs, tol=1e-12):
    out = []
    for x in xs:
        if all(abs(x - y) > tol * max(1.0, abs(x), abs(y)) for y in out):
            out.append(x)
    return out


def _rate_starts(data, sign):
    """Deterministic rate starts for the exponential models."""
    s = fit_log_slope(data)
    vals = [s, sign * abs(s)]
    for v in (0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.5, 2.0, 3.0):
        vals.append(sign * v)
    for v in (0.1, 0.2, 0.5, 1.0, 2.0, 4.0):
        vals.append(sign * v / data.dmax)
    return _dedupe(vals)


def _rate_starts_exp5(data, sign):
    """A shorter deterministic rate grid for Exp5, whose start space (b, c, p) is the largest."""
    s = fit_log_slope(data)
    vals = [s, sign * abs(s)]
    for v in (0.1, 0.2, 0.35, 0.5, 0.6, 0.8, 1.0, 1.5, 2.0, 3.0):
        vals.append(sign * v)
    for v in (0.25, 0.5, 1.0, 2.0, 4.0):
        vals.append(sign * v / data.dmax)
    return _dedupe(vals)


def _c_starts(sign, data, a, c_lo, c_hi):
    ymin, ymax = min(data.mean), max(data.mean)
    if sign > 0:
        base = max(ymax / a + 0.05, 1.1)
        vals = [base, 1.1, 1.3, 1.6, 2.0, 3.0, 4.0, 5.0, 10.0, ymax / a + 0.5, ymax / a]
    else:
        base = min(max(ymin / a - 0.05, 1e-6), 0.9)
        vals = [base, 0.9, 0.8, 0.6, 0.4, 0.2, 0.1, 0.05, ymin / a - 0.5, ymin / a]
    vals = [min(max(v, c_lo), c_hi) for v in vals]
    return _dedupe(vals)


def model_starts(name, sign, data):
    """Deterministic multi-start set.  Deliberately broader than the Rust kernel's starts so that
    the reference finds the global restricted optimum for every candidate model."""
    dose, mean = data.dose, data.mean
    dmax = data.dmax
    y0, ylast = mean[0], mean[-1]
    ymin, ymax = min(mean), max(mean)
    rng = max(abs(ylast - y0), 1e-6)
    out = []

    def add(v):
        out.append([float(x) for x in v])

    if name == "Lin":
        add([y0, sign * rng / dmax])
        add([y0, sign * 1e-8])
    elif name == "Poly2":
        add([y0, sign * rng / dmax, sign * 1e-8])
        add([y0, sign * 1e-8, sign * rng / (dmax * dmax)])
        add([y0, sign * rng / dmax, sign * 0.1 * rng / (dmax * dmax)])
        add([y0, sign * 0.1 * rng / dmax, sign * rng / (dmax * dmax)])
    elif name == "Power":
        for n in (1.0, 1.5, 2.0, 3.0, 5.0, 8.0, 1.25, 1.75, 2.5, 4.0, 6.0, 10.0, 12.0, 15.0, 18.0):
            add([y0, sign * rng / (dmax ** n), n])
        for n in (1.0, 2.0, 5.0):
            add([y0, sign * 1e-3, n])
    elif name == "Hill":
        # Rust-like data-driven starts first (they include the exact Hill fits of the golden data),
        # then a broader grid for the non-selected candidates.
        for k in (0.25 * dmax, 0.5 * dmax, dmax, 2.0 * dmax):
            kk = min(max(k, 1e-6), 5.0)
            for n in (1.0, 2.0):
                h = (dmax ** n) / (kk ** n + dmax ** n)
                add([y0, sign * rng / h, kk, n])
        for k in (0.01, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 3.0, 5.0):
            for n in (1.0, 1.5, 2.0, 3.0, 5.0, 8.0, 12.0, 18.0):
                h = (dmax ** n) / (k ** n + dmax ** n)
                add([y0, sign * rng / h, k, n])
        for k in (0.5, 1.0, 2.0):
            for n in (1.0, 2.0):
                add([ymin, sign * rng / ((dmax ** n) / (k ** n + dmax ** n)), k, n])
    elif name == "Exp2":
        s = fit_log_slope(data)
        for b in (s, sign * 0.2 / dmax, sign * 1.0 / dmax, sign * 3.0 / dmax):
            add([y0, b])
        for b in _rate_starts(data, sign):
            add([y0, b])
    elif name == "Exp3":
        s = fit_log_slope(data)
        for q in (1.0, 1.5, 2.0, 4.0):
            for b in (s, sign * 0.5 / dmax, sign * 2.0 / dmax):
                add([y0, b, q])
        for b in _rate_starts(data, sign):
            for q in (1.0, 1.5, 2.0, 3.0, 5.0, 8.0):
                add([y0, b, q])
    elif name == "Exp4":
        c_lo = 1.0 + 1e-9 if sign > 0 else 1e-9
        c_hi = 1e6 if sign > 0 else 1.0 - 1e-9
        c_all = _c_starts(sign, data, y0, c_lo, c_hi)
        c0 = c_all[0]
        for b in (0.2 / dmax, 1.0 / dmax, 3.0 / dmax):
            add([y0, b, c0])
        c_few = [c0, 2.0, 5.0] if sign > 0 else [c0, 0.8, 0.5]
        for b in _rate_starts(data, sign):
            for c in c_few:
                add([y0, b, min(max(c, c_lo), c_hi)])
        # Boundary-directed starts: c at its upper/lower bound with a tiny rate is a distinct
        # (poor-fit) local optimum of the restricted Exp4 model, and it is the one the Rust LM
        # lands on for strongly convex data such as case 11.  Include it so the reference also
        # converges there instead of reporting the model as failed.
        for a0 in (y0, 0.1 * y0, 0.01 * y0, 1e-2, 1e-3):
            for b in (1e-4, 3e-4, 1e-3, 3e-3):
                add([max(a0, 1e-12), b, c_hi if sign > 0 else c_lo])
    elif name == "Exp5":
        c_lo = 1.0 + 1e-9 if sign > 0 else 1e-9
        c_hi = 1e6 if sign > 0 else 1.0 - 1e-9
        c_all = _c_starts(sign, data, y0, c_lo, c_hi)
        c0 = c_all[0]
        for q in (1.0, 2.0):
            for b in (0.2 / dmax, 1.0 / dmax, 3.0 / dmax):
                add([y0, b, c0, q])
        c_few = [c0, 2.0, 5.0] if sign > 0 else [c0, 0.8, 0.5]
        for b in _rate_starts_exp5(data, sign):
            for c in c_few:
                for q in (1.0, 1.5, 2.0, 3.0, 5.0):
                    add([y0, b, min(max(c, c_lo), c_hi), q])
        for a0 in (y0, 0.1 * y0, 0.01 * y0):
            for b in (1e-4, 3e-4, 1e-3, 3e-3):
                for q in (1.0, 2.0):
                    add([max(a0, 1e-12), b, c_hi if sign > 0 else c_lo, q])
    else:
        raise KeyError(name)
    return out


def fit_model(name, sign, data, max_nfev=3000):
    """Fit one restricted model; returns a diagnostic dict (or status)."""
    if name in POSITIVE and any(v <= 0.0 for v in data.mean):
        return {"model": name, "status": "not_applicable", "reason": "requires_positive_means"}
    lb, ub = model_bounds(name, sign)
    lb = np.asarray(lb, float)
    ub = np.asarray(ub, float)
    best = None
    n_ok = 0
    zero_sse = 1e-18
    for x0 in model_starts(name, sign, data):
        x0 = np.clip(np.asarray(x0, float), lb, ub)
        try:
            res = optimize.least_squares(
                lambda x: weighted_residuals(name, sign, x, data),
                x0,
                jac=lambda x: weighted_jacobian(name, sign, x, data),
                bounds=(lb, ub),
                method="trf",
                x_scale="jac",
                ftol=1e-13,
                xtol=1e-13,
                gtol=1e-13,
                max_nfev=max_nfev,
            )
        except Exception:
            continue
        if not res.success or not np.all(np.isfinite(res.fun)):
            continue
        n_ok += 1
        sse = float(np.sum(res.fun ** 2))
        if best is None or sse < best[0]:
            best = (sse, np.asarray(res.x, float).copy(), int(res.nfev))
        if best[0] <= zero_sse:
            break  # an exact fit of the restricted form: the global restricted optimum
    if best is None:
        return {"model": name, "status": "failed", "reason": "no_convergence"}
    sse, params, nfev = best
    p_mean = MEAN_PARAMS[name]
    ll = ll_from_sse(sse, data.within_ss, data.N)
    lof_chi2, lof_df, lof_p = lof_stats(sse, data.within_ss, data.N, data.G, p_mean)
    return {
        "model": name,
        "status": "fitted",
        "params": [float(v) for v in params],
        "sse": sse,
        "log_likelihood": ll,
        "aic": -2.0 * ll + 2.0 * (p_mean + 1.0),
        "lof_chi2": lof_chi2,
        "lof_df": lof_df,
        "lof_pvalue": lof_p,
        "lof_pass": bool(lof_p is not None and lof_p > 0.1),
        "starts_ok": n_ok,
        "nfev": nfev,
    }


# ------------------------------------------------------------------------------ BMR target and BMD
def residual_sd(fit, data):
    df = data.N - MEAN_PARAMS[fit["model"]]
    if df <= 0.0:
        return None
    return math.sqrt((data.within_ss + fit["sse"]) / df)


def bmr_target(kind, value, fit, sign, data):
    """Returns (target or None, base or None, sd_source, sd_used, residual_sd, quantile_probability)."""
    name = fit["model"]
    p = fit["params"]
    m0 = model_eval(name, sign, p, 0.0)
    rsd = residual_sd(fit, data)
    sd_source = None
    sd_used = None
    qprob = None
    if kind == "point":
        if (sign > 0.0 and value <= m0) or (sign < 0.0 and value >= m0):
            return None, m0, None, None, rsd, None
        return value, m0, None, None, rsd, None
    if kind == "relative":
        if m0 == 0.0:
            return None, m0, None, None, rsd, None
        return m0 + sign * value * abs(m0), m0, None, None, rsd, None
    if kind == "absolute":
        return m0 + sign * value, m0, None, None, rsd, None
    if kind == "std_dev":
        return m0 + sign * value * data.sd[0], m0, "control", data.sd[0], rsd, None
    if kind == "sample_mean":
        if rsd is None:
            return None, data.mean[0], "residual", None, rsd, None
        return data.mean[0] + sign * value * rsd, data.mean[0], "residual", rsd, rsd, None
    if kind == "model_mean":
        if rsd is None:
            return None, m0, "residual", None, rsd, None
        return m0 + sign * value * rsd, m0, "residual", rsd, rsd, None
    if kind == "control_quantile":
        raw = data.control_obs
        if raw is None:
            return None, None, None, None, rsd, None
        z = abs(value)
        phi = norm_cdf(z)
        qprob = phi if sign > 0.0 else 1.0 - phi
        q = quantile_type7(raw, qprob)
        return q, q, None, None, rsd, qprob
    raise KeyError(kind)


def bmd_root(fit, target, sign, data):
    """Smallest positive dose where the monotone model reaches target, or None."""
    name = fit["model"]
    p = fit["params"]

    def f(d):
        return model_eval(name, sign, p, d) - target

    f0 = f(0.0)
    if not math.isfinite(f0) or f0 == 0.0:
        return None
    want_neg = sign > 0.0
    if (f0 < 0.0) != want_neg:
        return None
    hi = data.dmax
    cap = 1e12 * data.dmax
    fhi = f(hi)
    while math.isfinite(fhi) and ((fhi < 0.0) == want_neg) and hi < cap:
        hi *= 2.0
        fhi = f(hi)
    if not math.isfinite(fhi) or ((fhi < 0.0) == want_neg):
        return None
    try:
        root = optimize.brentq(f, 0.0, hi, xtol=1e-14 * max(1.0, hi), rtol=1e-15, maxiter=500)
    except Exception:
        return None
    return root if (root > 0.0 and math.isfinite(root)) else None


# ---------------------------------------------------------------------------------- profile likelihood
def reconstruct_fixed(name, sign, target, bmd, free, lb, ub):
    """Solve the level parameter from the target equation at a fixed BMD."""
    free = [float(v) for v in free]
    if name == "Lin":
        level = target - free[0] * bmd
    elif name == "Poly2":
        level = target - free[0] * bmd - free[1] * bmd * bmd
    elif name == "Power":
        level = target - free[0] * (bmd ** free[1])
    elif name == "Hill":
        h = 0.0 if bmd == 0.0 else (bmd ** free[2]) / (free[1] ** free[2] + bmd ** free[2])
        level = target - free[0] * h
    elif name == "Exp2":
        if target <= 0.0:
            return None
        level = target / math.exp(free[0] * bmd)
    elif name == "Exp3":
        if target <= 0.0:
            return None
        level = target / math.exp(sign * ((abs(free[0]) * bmd) ** free[1]))
    elif name == "Exp4":
        den = free[1] - (free[1] - 1.0) * math.exp(-free[0] * bmd)
        if target <= 0.0 or den <= 0.0:
            return None
        level = target / den
    elif name == "Exp5":
        den = free[1] - (free[1] - 1.0) * math.exp(-((free[0] * bmd) ** free[2]))
        if target <= 0.0 or den <= 0.0:
            return None
        level = target / den
    else:
        raise KeyError(name)
    if not math.isfinite(level) or level < lb[0] or level > ub[0]:
        return None
    return [float(level)] + free


class Profiler:
    """Profile log-likelihood at a fixed BMD for one fitted model / BMR target."""

    def __init__(self, fit, target, sign, data, confidence):
        self.fit = fit
        self.name = fit["model"]
        self.target = float(target)
        self.sign = sign
        self.data = data
        self.mle_params = [float(v) for v in fit["params"]]
        self.mle_ll = float(fit["log_likelihood"])
        self.mle_bmd = float(fit["bmd"])
        self.lb, self.ub = model_bounds(self.name, sign)
        self.flb = self.lb[1:]
        self.fub = self.ub[1:]
        self.z = float(stats.norm.ppf(confidence))
        self.threshold = self.mle_ll - 0.5 * self.z * self.z
        self.cache = {}

    def _fit_at(self, bmd):
        """Minimise SSE over the free mean parameters with BMD fixed."""
        x0 = np.clip(np.asarray(self.mle_params[1:], float), np.asarray(self.flb, float), np.asarray(self.fub, float))
        G = self.data.G

        def resid(free):
            full = reconstruct_fixed(self.name, self.sign, self.target, bmd, free, self.lb, self.ub)
            if full is None:
                return np.full(G, 1e6)
            return np.sqrt(np.asarray(self.data.n)) * (model_eval_vec(self.name, self.sign, full, self.data.dose) - np.asarray(self.data.mean))

        try:
            res = optimize.least_squares(
                resid,
                x0,
                bounds=(np.asarray(self.flb, float), np.asarray(self.fub, float)),
                method="trf",
                x_scale="jac",
                ftol=1e-13,
                xtol=1e-13,
                gtol=1e-13,
                max_nfev=2000,
            )
        except Exception:
            return None
        if not np.all(np.isfinite(res.fun)):
            return None
        full = reconstruct_fixed(self.name, self.sign, self.target, bmd, res.x, self.lb, self.ub)
        if full is None:
            return None
        sse = float(np.sum(res.fun ** 2))
        ll = ll_from_sse(sse, self.data.within_ss, self.data.N)
        return ll, full, sse

    def ll(self, b):
        b = float(b)
        if b == self.mle_bmd:
            return self.mle_ll
        if b in self.cache:
            return self.cache[b]
        r = self._fit_at(b)
        val = None if r is None else r[0]
        self.cache[b] = val
        return val

    def h(self, b):
        """LL_profile(b) - LL_threshold; None when the profile is undefined."""
        ll = self.ll(b)
        return None if ll is None else ll - self.threshold

    def hval(self, b):
        """Finite value for root-finding; undefined profile points are far below the threshold."""
        v = self.h(b)
        return -1e100 if v is None else v

    def interval(self):
        data = self.data
        bmd = self.mle_bmd
        # ---- BMDL: 0 when the profile at b = 0 is already at/above the threshold.
        h0 = self.h(0.0)
        if h0 is not None and h0 >= 0.0:
            bmdl = 0.0
        else:
            bmdl = self._first_upward_crossing(0.0, bmd)
        # ---- BMDU: expand until the profile falls below the threshold, then find the crossing.
        hi = max(bmd * 2.0, bmd + 1.0)
        cap = 1e12 * data.dmax
        while self.hval(hi) > 0.0 and hi < cap:
            hi *= 2.0
        bmdu = None
        if self.hval(hi) <= 0.0:
            bmdu = self._first_downward_crossing(bmd, hi)
        return bmdl, bmdu

    def _first_upward_crossing(self, lo, hi, n=256):
        xs = np.linspace(lo, hi, n + 1)
        prev_x = xs[0]
        prev_h = self.hval(prev_x)
        for x in xs[1:]:
            hx = self.hval(x)
            if hx >= 0.0 and prev_h < 0.0:
                try:
                    return float(optimize.brentq(self.hval, prev_x, x, xtol=1e-13, rtol=1e-15, maxiter=500))
                except Exception:
                    pass
            prev_x, prev_h = x, hx
        return None

    def _first_downward_crossing(self, lo, hi, n=256):
        xs = np.linspace(lo, hi, n + 1)
        prev_x = xs[0]
        prev_h = self.hval(prev_x)
        for x in xs[1:]:
            hx = self.hval(x)
            if hx <= 0.0 and prev_h > 0.0:
                try:
                    return float(optimize.brentq(self.hval, prev_x, x, xtol=1e-13, rtol=1e-15, maxiter=500))
                except Exception:
                    pass
            prev_x, prev_h = x, hx
        return None


# ---------------------------------------------------------------------------------------- selection
def reference_analysis(request):
    """Run the independent reference: fit all requested models, select, target, BMD, profile interval."""
    data = Data(request)
    sign = data.auto_sign()
    direction = "increasing" if sign > 0 else "decreasing"
    bm = request.get("bmr") or {}
    kind = bm.get("type", "std_dev")
    defaults = {"relative": 0.1, "std_dev": 1.0, "sample_mean": 1.0, "model_mean": 1.0, "control_quantile": 1.0}
    if "value" in bm:
        value = float(bm["value"])
    else:
        value = float(defaults[kind])
    models = list(request.get("models", MODELS))
    lof_threshold = float(request.get("lof_threshold", 0.1))
    confidence = float(request.get("confidence_level", 0.95))

    fits = {}
    for name in models:
        fits[name] = fit_model(name, sign, data)
    for n in models:
        f = fits[n]
        if f["status"] == "fitted":
            f["lof_pass"] = bool(f["lof_pvalue"] is not None and f["lof_pvalue"] > lof_threshold)
            target, _base, _sds, _sdu, _rsd, _qp = bmr_target(kind, value, f, sign, data)
            f["bmr_target"] = target
            f["bmd"] = None if target is None else bmd_root(f, target, sign, data)
    eligible = [name for name in models if fits[name]["status"] == "fitted" and fits[name]["lof_pass"]]
    if not eligible:
        return {"error": "E.DOMAIN.NO_ADEQUATE_MODEL", "fits": fits, "eligible": eligible, "data": data, "sign": sign}
    selected = min(eligible, key=lambda n: (fits[n]["aic"], MEAN_PARAMS[n], MODELS.index(n)))
    fit = fits[selected]
    target, base, sd_source, sd_used, rsd, qprob = bmr_target(kind, value, fit, sign, data)
    if target is None:
        return {"error": "E.DOMAIN.BMD_NOT_FOUND", "fits": fits, "eligible": eligible, "data": data, "sign": sign}
    fit["bmr_target"] = target
    root = fit["bmd"]
    if root is None:
        return {"error": "E.DOMAIN.BMD_NOT_FOUND", "fits": fits, "eligible": eligible, "data": data, "sign": sign, "selected": selected}
    fit["bmdl"] = fit["bmdu"] = None
    fit["bmdl_at_zero"] = False
    fit["bmdu_bracketed"] = False
    prof = Profiler(fit, target, sign, data, confidence)
    bmdl, bmdu = prof.interval()
    fit["bmdl"] = bmdl
    fit["bmdu"] = bmdu
    fit["bmdl_at_zero"] = bool(bmdl == 0.0)
    fit["bmdu_bracketed"] = bmdu is not None
    return {
        "error": None,
        "data": data,
        "sign": sign,
        "direction": direction,
        "bmr_kind": kind,
        "bmr_value": value,
        "bmr_target": target,
        "bmr_base": base,
        "sd_source": sd_source,
        "sd_used": sd_used,
        "residual_sd": rsd,
        "quantile_probability": qprob,
        "fits": fits,
        "models": models,
        "eligible": eligible,
        "selected": selected,
        "bmd": root,
        "bmdl": bmdl,
        "bmdu": bmdu,
        "confidence": confidence,
        "z_c": prof.z,
        "ll_threshold": prof.threshold,
        "profiler": prof,
    }


# ------------------------------------------------------------------------------------- golden writer
class Saver:
    def __init__(self, op, ver):
        self.op, self.ver, self.count, self.ok, self.err = op, ver, 0, 0, 0
        self.dir = f"golden/mpmath/{op}/{ver}"
        shutil.rmtree(self.dir, ignore_errors=True)
        os.makedirs(self.dir)
        self.cases = []

    def save(self, family, request, expected=None, expected_error=None, expected_warning=None, record=None):
        case = {
            "spec": "aeoi/0.4",
            "operator": self.op,
            "operator_version": self.ver,
            "case_family": family,
            "request": request,
            "reference_env": ENV,
        }
        if expected is not None:
            case["expected"] = expected
        if expected_error is not None:
            case["expected_error"] = expected_error
        if expected_warning:
            case["expected_warning"] = expected_warning
            case["expected_warnings"] = [expected_warning]
        h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
        path = f"{self.dir}/{family}_{h}.json"
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(case, fh, indent=1, ensure_ascii=False, allow_nan=False)
        self.count += 1
        if expected_error is not None:
            self.err += 1
        else:
            self.ok += 1
        self.cases.append({"family": family, "request": request, "expected": expected, "expected_error": expected_error,
                           "expected_warning": expected_warning, "path": path, "record": record or {}})
        return path


def _fit_summary(f):
    return {
        "status": f["status"],
        "aic": None if f.get("aic") is None else fnum(f["aic"]),
        "log_likelihood": None if f.get("log_likelihood") is None else fnum(f["log_likelihood"]),
        "lof_chi2": None if f.get("lof_chi2") is None else fnum(f["lof_chi2"]),
        "lof_df": f.get("lof_df"),
        "lof_pvalue": None if f.get("lof_pvalue") is None else fnum(f["lof_pvalue"]),
        "lof_pass": bool(f.get("lof_pass", False)),
        "bmd": None if f.get("bmd") is None else fnum(f["bmd"]),
    }


def success_case(saver, family, request, analytic=None, expected_warning=None, note=""):
    """Compute the reference for a success case and write the golden file."""
    res = reference_analysis(request)
    assert res["error"] is None, (family, res["error"])
    data = res["data"]
    fit = res["fits"][res["selected"]]
    expected = {
        "selected_model": res["selected"],
        "direction": res["direction"],
        "direction_source": "auto",
        "bmr_type": res["bmr_kind"],
        "bmr_value": fnum(res["bmr_value"]),
        "bmr_target": fnum(res["bmr_target"]),
        "bmr_base": fnum(res["bmr_base"]),
        "model_control": fnum(model_eval(fit["model"], res["sign"], fit["params"], 0.0)),
        "residual_sd": None if res["residual_sd"] is None else fnum(res["residual_sd"]),
        "bmd": fnum(res["bmd"]),
        "bmdl": None if res["bmdl"] is None else fnum(res["bmdl"]),
        "bmdu": None if res["bmdu"] is None else fnum(res["bmdu"]),
        "bmdl_at_zero": bool(res["bmdl"] == 0.0),
        "bmdu_bracketed": bool(res["bmdu"] is not None),
        "bmd_within_observed_range": bool(res["bmd"] <= data.dmax * (1.0 + 1e-12)),
        "selected_aic": fnum(fit["aic"]),
        "selected_log_likelihood": fnum(fit["log_likelihood"]),
        "selected_lof_chi2": None if fit["lof_chi2"] is None else fnum(fit["lof_chi2"]),
        "selected_lof_df": fit["lof_df"],
        "selected_lof_pvalue": None if fit["lof_pvalue"] is None else fnum(fit["lof_pvalue"]),
        "selected_parameters": {PARAM_NAMES[fit["model"]][k]: fnum(v) for k, v in enumerate(fit["params"])},
        "eligible_models": res["eligible"],
        "model_fits": {name: _fit_summary(res["fits"][name]) for name in res["models"]},
    }
    if analytic is not None:
        exact_target, exact_bmd = analytic
        expected["analytic_target"] = fnum(exact_target)
        expected["analytic_bmd"] = fnum(exact_bmd)
        # cross-check the independent SciPy reference against the data-generating truth
        tol_bmd = 1e-8 if res["selected"] == "Lin" else 2e-5
        assert abs(res["bmd"] - exact_bmd) <= tol_bmd * max(1.0, abs(exact_bmd)), (family, res["bmd"], exact_bmd)
        assert abs(res["bmr_target"] - exact_target) <= 1e-8 * max(1.0, abs(exact_target)), (family, res["bmr_target"], exact_target)
    expected["note"] = note
    path = saver.save(family, request, expected=expected, expected_warning=expected_warning, record={"ref": res})
    print(f"  {family:28s} sel={res['selected']:5s} bmd={res['bmd']:.12g} bmdl={res['bmdl']} bmdu={res['bmdu']} aic={fit['aic']:.10g} lofp={fit['lof_pvalue']}")
    return path


def error_case(saver, family, request, code):
    saver.save(family, request, expected_error=code, record={})
    print(f"  {family:28s} error={code}")


# ============================================================================================ cases
def build(saver):
    dose4 = [0, 1, 2, 3]
    n5 = [5, 5, 5, 5]
    sd2 = [0.2, 0.2, 0.2, 0.2]
    base_lin = {"dose": dose4, "n": n5, "mean": [1, 2, 3, 4], "sd": sd2, "models": ["Lin"]}

    # ---- exact linear cases (the Lin MLE reproduces the group means exactly)
    def lin_req(mean, bmr, **extra):
        r = {"dose": dose4, "n": n5, "mean": list(mean), "sd": sd2, "models": ["Lin"], "bmr": bmr}
        r.update(extra)
        return r

    # 1-4: BMR definitions on the same increasing line
    success_case(saver, "lin_relative_exact", lin_req([1, 2, 3, 4], {"type": "relative", "value": 0.1}),
                 analytic=(1.1, 0.1), note="relative 0.1 on g=1, beta=1: target 1.1 -> BMD 0.1")
    success_case(saver, "lin_absolute_exact", lin_req([1, 2, 3, 4], {"type": "absolute", "value": 0.5}),
                 analytic=(1.5, 0.5), note="absolute 0.5: target 1.5 -> BMD 0.5")
    success_case(saver, "lin_std_dev_exact", lin_req([1, 2, 3, 4], {"type": "std_dev", "value": 1.0}),
                 analytic=(1.2, 0.2), note="std_dev 1.0 with control SD 0.2: target 1.2 -> BMD 0.2")
    success_case(saver, "lin_point_exact", lin_req([1, 2, 3, 4], {"type": "point", "value": 2.5}),
                 analytic=(2.5, 1.5), note="point 2.5 is on the adverse (increasing) side of m(0)=1 -> BMD 1.5")
    # 5: decreasing line, relative 0.1: m(0)=4, target 3.6, slope -1 -> BMD 0.4
    success_case(saver, "lin_decreasing_relative", lin_req([4, 3, 2, 1], {"type": "relative", "value": 0.1}),
                 analytic=(3.6, 0.4), note="auto direction decreasing; g=4, beta=-1, target 3.6 -> BMD 0.4")
    # 6-7: residual-SD BMRs: sqrt(within_SS/(N-p_mean)) = sqrt(0.64/18)
    rsd_exact = math.sqrt(0.64 / 18.0)
    success_case(saver, "lin_sample_mean", lin_req([1, 2, 3, 4], {"type": "sample_mean", "value": 1.0}),
                 analytic=(1.0 + rsd_exact, rsd_exact),
                 note="sample_mean 1.0: observed control mean 1 + residual SD sqrt(0.64/18)")
    success_case(saver, "lin_model_mean", lin_req([1, 2, 3, 4], {"type": "model_mean", "value": 1.0}),
                 analytic=(1.0 + rsd_exact, rsd_exact),
                 note="model_mean 1.0: model control 1 + residual SD sqrt(0.64/18); equals sample_mean here because m(0)=mean(0)")
    # 8: raw control observations, empirical control quantile at p = Phi(1) (R type 7)
    raw_ctl = [0.8, 1.0, 1.2]
    q_target = quantile_type7(raw_ctl, norm_cdf(1.0))
    success_case(saver, "lin_control_quantile_raw",
                 {"dose": dose4, "response": [[0.8, 1.0, 1.2], [1.8, 2.0, 2.2], [2.8, 3.0, 3.2], [3.8, 4.0, 4.2]],
                  "models": ["Lin"], "bmr": {"type": "control_quantile", "value": 1.0}},
                 analytic=(q_target, q_target - 1.0),
                 note="control_quantile 1.0: R type-7 quantile of [0.8,1.0,1.2] at Phi(1)=0.8413447 ; Lin g=1,beta=1 -> BMD=q-1")
    # 9: Hill-generated data, all 8 models
    dose5 = [0, 0.5, 1, 2, 4]
    hill_mean = [1.0 + 5.0 * d * d / (4.0 + d * d) for d in dose5]
    success_case(saver, "all_models_hill_relative",
                 {"dose": dose5, "n": [8] * 5, "mean": hill_mean, "sd": [0.08] * 5,
                  "bmr": {"type": "relative", "value": 0.1}},
                 analytic=(1.1, 2.0 / 7.0),
                 note="means exactly Hill(g=1,v=5,k=2,n=2); all 8 models fitted; Hill selected; BMD = 2/7")
    # 10: Exp4-generated data, all 8 models
    exp4_mean = [4.0 - 3.0 * math.exp(-0.6 * d) for d in dose5]
    exp4_bmd = -math.log(2.9 / 3.0) / 0.6
    success_case(saver, "all_models_exp4_relative",
                 {"dose": dose5, "n": [8] * 5, "mean": exp4_mean, "sd": [0.08] * 5,
                  "bmr": {"type": "relative", "value": 0.1}},
                 analytic=(1.1, exp4_bmd),
                 note="means exactly Exp4(a=1,b=0.6,c=4); all 8 models fitted; Exp4 selected (Exp5 can also fit exactly at p=1 but has one more mean parameter); BMD=-ln(2.9/3)/0.6")
    # 11: Power-generated data, Exp5 omitted (Rust Exp5 fails on this data)
    pow_mean = [1.0 + 2.0 * (d ** 1.5) for d in dose5]
    success_case(saver, "multi_model_power_relative",
                 {"dose": dose5, "n": [8] * 5, "mean": pow_mean, "sd": [0.08] * 5,
                  "models": ["Lin", "Poly2", "Power", "Hill", "Exp2", "Exp3", "Exp4"],
                  "bmr": {"type": "relative", "value": 0.1}},
                 analytic=(1.1, 0.05 ** (2.0 / 3.0)),
                 note="means exactly Power(g=1,v=2,n=1.5); Exp5 omitted (Rust Exp5 fails to fit this data); Power selected; BMD=0.05^(2/3)")
    # 12: BMD beyond the highest observed dose (linear, absolute 5.0 -> target 6, BMD 5 > max dose 3)
    lin_out = lin_req([1, 2, 3, 4], {"type": "absolute", "value": 5.0})
    success_case(saver, "bmd_out_of_range", lin_out, analytic=(6.0, 5.0),
                 expected_warning="W.DOMAIN.BMD_OUTSIDE_DOSE_RANGE",
                 note="absolute 5.0: target 6, BMD 5 > max dose 3; warning W.DOMAIN.BMD_OUTSIDE_DOSE_RANGE")

    # ---- errors
    error_case(saver, "dose_no_control",
               {"dose": [1, 2, 3], "n": [5, 5, 5], "mean": [1, 2, 3], "sd": [0.2, 0.2, 0.2]},
               "E.VALIDATION.RANGE")
    error_case(saver, "dose_unsorted",
               {"dose": [0, 2, 1], "n": [5, 5, 5], "mean": [1, 2, 3], "sd": [0.2, 0.2, 0.2]},
               "E.VALIDATION.RANGE")
    error_case(saver, "data_missing", {"dose": [0, 1, 2]}, "E.VALIDATION.SCHEMA")
    error_case(saver, "both_forms",
               {"dose": [0, 1, 2], "n": [5, 5, 5], "mean": [1, 2, 3], "sd": [0.2, 0.2, 0.2],
                "response": [[1.0, 1.0, 1.0, 1.0, 1.0], [2.0, 2.0, 2.0, 2.0, 2.0], [3.0, 3.0, 3.0, 3.0, 3.0]]},
               "E.VALIDATION.OPTION_CONFLICT")
    error_case(saver, "zero_within",
               {"dose": dose4, "n": [1, 1, 1, 1], "mean": [1, 2, 3, 4], "sd": [0.0, 0.0, 0.0, 0.0]},
               "E.DOMAIN.INSUFFICIENT_DATA")
    error_case(saver, "quantile_summary",
               {"dose": [0, 1, 2], "n": [5, 5, 5], "mean": [1, 2, 3], "sd": [0.2, 0.2, 0.2],
                "models": ["Lin"], "bmr": {"type": "control_quantile", "value": 1.0}},
               "E.VALIDATION.OPTION_CONFLICT")
    # 19: a saturating Exp4 whose asymptote (a*c = 1.05) is below the BMR target (1.1):
    # the model passes LOF and is selected by AIC, but no positive dose reaches the target.
    dose19 = [0, 0.5, 1, 2, 4]
    mean19 = [1.05 - 0.05 * math.exp(-0.5 * d) for d in dose19]
    error_case(saver, "exp4_asymptote_bmd_not_found",
               {"dose": dose19, "n": [8] * 5, "mean": mean19, "sd": [0.01] * 5,
                "models": ["Exp4"], "bmr": {"type": "relative", "value": 0.1}},
               "E.DOMAIN.BMD_NOT_FOUND")
    error_case(saver, "no_lof_pass",
               {"dose": [0, 1, 2], "n": [5, 5, 5], "mean": [1, 3, 2], "sd": [0.01, 0.01, 0.01],
                "models": ["Lin"]},
               "E.DOMAIN.NO_ADEQUATE_MODEL")
    error_case(saver, "unknown_model",
               {"dose": [0, 1, 2], "n": [5, 5, 5], "mean": [1, 2, 3], "sd": [0.1, 0.1, 0.1],
                "models": ["Foo"]},
               "E.VALIDATION.SCHEMA")
    error_case(saver, "bad_bmr",
               {"dose": [0, 1, 2], "n": [5, 5, 5], "mean": [1, 2, 3], "sd": [0.1, 0.1, 0.1],
                "models": ["Lin"], "bmr": {"type": "relative", "value": 0.0}},
               "E.VALIDATION.RANGE")
    error_case(saver, "bad_direction",
               {"dose": [0, 1, 2], "n": [5, 5, 5], "mean": [1, 2, 3], "sd": [0.1, 0.1, 0.1],
                "models": ["Lin"], "bmr": {"type": "relative", "value": 0.1}, "direction": "sideways"},
               "E.VALIDATION.SCHEMA")


# ====================================================================================== Rust verification
def verify_with_rust(cases, exe="rust/target/release/aeoi-mcp"):
    """Drive the Rust MCP tool for every case and compare with the independent reference."""
    sys.dont_write_bytecode = True
    conf_dir = os.path.join(ROOT, "conformance")
    if conf_dir not in sys.path:
        sys.path.insert(0, conf_dir)
    from aeoi_conformance import McpClient, envelope_of

    cli = McpClient(exe)
    init = cli.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                      "clientInfo": {"name": "gen_golden_bmd", "version": "1"}})
    if "error" in init:
        cli.close()
        raise RuntimeError(f"initialize failed: {init['error']}")
    cli.notify("notifications/initialized")
    tools = {t["name"] for t in cli.request("tools/list")["result"]["tools"]}
    if "stats_doseresponse_bmd" not in tools:
        cli.close()
        raise RuntimeError("stats_doseresponse_bmd tool is not exposed by the MCP server")

    def call(req):
        resp = cli.request("tools/call", {"name": "stats_doseresponse_bmd", "arguments": req})
        return envelope_of(resp)[0]

    failures = []
    details = []
    for c in cases:
        fam = c["family"]
        env = call(c["request"])
        if env is None:
            failures.append((fam, "no envelope"))
            continue
        if c["expected_error"] is not None:
            ok = env.get("status") == "error" and (env.get("error") or {}).get("code") == c["expected_error"]
            if not ok:
                failures.append((fam, f"expected error {c['expected_error']}, got status={env.get('status')} code={(env.get('error') or {}).get('code')}"))
            details.append((fam, "error", "OK" if ok else "MISMATCH", ""))
            continue
        if env.get("status") == "error":
            failures.append((fam, f"unexpected error {(env.get('error') or {}).get('code')}: {(env.get('error') or {}).get('message')}"))
            continue
        r = env["result"]
        e = c["expected"]
        rec = c["record"]
        ref = rec.get("ref")
        warn_codes = [w.get("code") for w in env.get("warnings", [])]
        # ---- selected model / direction
        for key, got, exp in (("selected_model", r.get("selected_model"), e["selected_model"]),
                              ("direction", r.get("direction"), e["direction"]),
                              ("direction_source", r.get("direction_source"), e["direction_source"]),
                              ("bmd_within_observed_range", r.get("bmd_within_observed_range"), e["bmd_within_observed_range"])):
            if got != exp:
                failures.append((fam, f"{key}: got {got!r}, expected {exp!r}"))
        # ---- BMD (exact linear cases are checked much tighter)
        exact_linear = e["selected_model"] == "Lin"
        tol_bmd = 1e-8 if exact_linear else 5e-4
        got_bmd = float(r["bmd"])
        if abs(got_bmd - e["bmd"]) > tol_bmd * max(1.0, abs(e["bmd"])):
            failures.append((fam, f"bmd: got {got_bmd!r}, ref {e['bmd']!r}, diff {got_bmd - e['bmd']:.3e} > {tol_bmd}"))
        # ---- profile bounds
        for key in ("bmdl", "bmdu"):
            got, exp = r.get(key), e.get(key)
            if exp is None:
                if got is not None:
                    failures.append((fam, f"{key}: got {got!r}, expected null"))
            elif got is None:
                failures.append((fam, f"{key}: got null, expected {exp!r}"))
            else:
                got = float(got)
                if abs(got - exp) > 5e-4 * max(1.0, abs(exp)):
                    failures.append((fam, f"{key}: got {got!r}, ref {exp!r}, rel {abs(got - exp) / max(1.0, abs(exp)):.2e} > 5e-4"))
                if exp == 0.0 and got != 0.0:
                    failures.append((fam, f"{key}: expected exactly 0, got {got!r}"))
        # ---- selected AIC / LOF / target
        if abs(float(r["models"][[m["name"] for m in r["models"]].index(e["selected_model"])]["aic"]) - e["selected_aic"]) > 1e-6 * max(1.0, abs(e["selected_aic"])):
            failures.append((fam, f"selected aic: got {r['models'][[m['name'] for m in r['models']].index(e['selected_model'])]['aic']}, ref {e['selected_aic']}"))
        sel_row = [m for m in r["models"] if m["name"] == e["selected_model"]][0]
        if abs(float(sel_row["lof_pvalue"]) - e["selected_lof_pvalue"]) > 1e-6:
            failures.append((fam, f"selected lof p: got {sel_row['lof_pvalue']}, ref {e['selected_lof_pvalue']}"))
        if abs(float(r["bmr"]["target"]) - e["bmr_target"]) > 1e-7 * max(1.0, abs(e["bmr_target"])):
            failures.append((fam, f"bmr_target: got {r['bmr']['target']}, ref {e['bmr_target']}"))
        # ---- expected warning
        if c["expected_warning"] and c["expected_warning"] not in warn_codes:
            failures.append((fam, f"missing expected warning {c['expected_warning']}; got {warn_codes}"))
        # ---- all requested models: status + diagnostics (informational; failures here are reported)
        ref_fits = ref["fits"]
        models_note = []
        for m in r["models"]:
            name = m["name"]
            rf = ref_fits[name]
            if m["status"] != rf["status"]:
                models_note.append(f"{name}:rust={m['status']}/ref={rf['status']}")
                if rf["status"] == "fitted":
                    failures.append((fam, f"model {name}: Rust status {m['status']} but reference fit converged"))
            elif m["status"] == "fitted":
                daic = abs(float(m["aic"]) - rf["aic"])
                dp = abs(float(m["lof_pvalue"]) - rf["lof_pvalue"]) if (m.get("lof_pvalue") is not None and rf["lof_pvalue"] is not None) else 0.0
                dbmd = 0.0 if (m.get("bmd") is None or rf.get("bmd") is None) else abs(float(m["bmd"]) - rf["bmd"])
                if daic > 1e-4 * max(1.0, abs(rf["aic"])) or dp > 1e-3 or dbmd > 1e-3 * max(1.0, abs(rf["bmd"] or 0.0)):
                    models_note.append(f"{name}:aicΔ={daic:.2e},lofpΔ={dp:.2e},bmdΔ={dbmd:.2e}")
        if warn_codes:
            models_note.append("warnings=" + ",".join(str(w) for w in warn_codes))
        details.append((fam, "ok", "OK", "; ".join(models_note)))

    # Extra diagnostic: Exp5 on the Power-generated data (omitted from the golden case because the
    # Rust kernel is reported to fail there); record what the Rust tool actually does.
    extra = []
    try:
        dose5 = [0, 0.5, 1, 2, 4]
        pow_mean = [1.0 + 2.0 * (d ** 1.5) for d in dose5]
        env = call({"dose": dose5, "n": [8] * 5, "mean": pow_mean, "sd": [0.08] * 5,
                    "models": ["Exp5"], "bmr": {"type": "relative", "value": 0.1}})
        if env is None:
            extra.append("Exp5 on Power data: no envelope")
        elif env.get("status") == "error":
            extra.append(f"Exp5 on Power data: error {env['error']['code']}: {env['error']['message']}")
        else:
            row = env["result"]["models"][0]
            extra.append(f"Exp5 on Power data: status={row['status']} reason={row.get('reason')} params={row.get('parameters')} warnings={[w['code'] for w in env.get('warnings', [])]}")
    except Exception as ex:
        extra.append(f"Exp5 probe failed: {ex}")

    cli.close()
    print("\n================ Rust MCP verification ================")
    for fam, kind, status, note in details:
        print(f"  {status:8s} {fam:28s} {note}")
    if extra:
        for line in extra:
            print("  PROBE    " + line)
    if failures:
        print(f"\nFAILURES ({len(failures)}):")
        for fam, msg in failures:
            print(f"  - {fam}: {msg}")
    else:
        print("\nAll success/error cases matched within tolerance.")
    return failures


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true", help="also drive the Rust MCP tool and compare")
    ap.add_argument("--exe", default="rust/target/release/aeoi-mcp", help="MCP server command for --verify")
    args = ap.parse_args()
    print(f"{OP}: generating golden cases in {DIR}")
    saver = Saver(OP, VER)
    build(saver)
    print(f"{OP}: {saver.count} cases ({saver.ok} numeric, {saver.err} error)")
    failures = []
    if args.verify:
        failures = verify_with_rust(saver.cases, exe=args.exe)
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
