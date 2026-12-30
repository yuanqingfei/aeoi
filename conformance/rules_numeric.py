"""Numeric comparison rules (spec 9.4 CF-6) for operators outside control: signal.spectral.fft (v0.4.7),
ode.ivp.solve (v0.4.8), linalg.system.solve and interp.grid.interp1 (v0.4.10), fit.poly.polyfit,
linalg.decomp.eig and linalg.decomp.svd (v0.4.11), signal.design.butter and signal.filter.filter (v0.4.12), nonlinear.root.fzero and nonlinear.system.fsolve (v0.4.13), optim.linear.linprog, optim.local.fmincon and
optim.local.fminsearch (v0.4.14), calculus.quadrature.integral and calculus.quadrature.trapz (v0.4.15), fit.poly.polyval and fit.poly.roots (v0.4.20), stats.describe.moments and stats.describe.quantile (v0.4.39).

Same ground rules as rules_control.py: tolerances from the suite (parity.yaml), every scale computed here from
the reference request or values, nothing the implementation reports is used.
"""
import base64
from fractions import Fraction
import math

import numpy as np
import scipy.signal as sps

from rules_control import check, fail, num, arr
from rules_bvp import rule_bvp
from rules_bmd import rule_bmd


def rule_pdepe(case, env, manifest, req=None, expected=None):
    q = req or case["request"]
    r = env["result"]
    want = np.asarray((expected or case["expected"])["u"])
    u = decode(r["u"])
    if u.shape != want.shape:
        return [("PDE time-space shape", False, None, None, str(u.shape))]
    out = [("PDE sampled time refinement", env["trust"]["checks"].get("time_consistent") is True,
            None, None, "expected consistency on the benchmark mesh"),
           check("PDE solution vs Radau", float(np.max(abs(u-want))), 1e-5),
           ("PDE mesh and geometry", r["x"] == q["x"] and r["t"] == q["t"]
            and r["m"] == q.get("m", 0), None, None, "incorrect grid"),
           check("PDE initial values", float(np.max(abs(u[0]-want[0]))), 1e-12)]
    trust = env["trust"]
    dx = r["space_error_estimate"]
    passed = trust["checks"]["space_consistent"]
    out.append(("PDE spatial verdict vs reference", passed == ("space_consistent" not in
                case.get("expect_postcondition_failed", [])), None, None, "incorrect grid verdict"))
    out.append(("PDE spatial consistency reporting",
                np.isfinite(dx) and dx >= 0 and dx == trust["error_estimate"]["space_abs"]
                and passed == (trust["residual"]["space_scaled"] <= 1e-3)
                and (passed or ("/u" in env["receipt"]["evidence"].get("unreliable", [])
                    and any(w["code"] == "W.NUMERICAL.SPATIAL_RESOLUTION" for w in env["warnings"]))),
                None, None, "incorrect spatial check or missing guard"))
    if case["case_family"] in ("heat", "heat_refined"):
        # Exact fundamental-mode decay for each semi-discrete Dirichlet Laplacian.
        h = 1/(len(q["x"])-1)
        def mode(step):
            rate = (2*np.sin(np.pi*step/2)/step)**2
            return np.exp(-rate*np.asarray(q["t"]))
        delta = float(np.max(abs(mode(h)-mode(h/2))))
        out.append(check("PDE grid refinement difference", abs(dx-delta), 1e-5))
        out.append(("PDE coarse grid warning", passed == (delta <= 1e-3),
                    None, None, "wrong spatial verdict"))
    if case["case_family"].startswith("insulated_"):
        x = np.asarray(q["x"])
        edges = np.r_[x[0], (x[:-1]+x[1:])/2, x[-1]]
        weights = np.diff(edges**(1+q["m"]))
        out.append(check("PDE conserved mass", float(np.max(abs((u-u[0])@weights))), 1e-10))
    return out

U = np.finfo(float).eps / 2


def decode(o):
    """Request array in any inline encoding: dense JSON (f64 / c128) or DenseMatrixB64 (f64 / c128)."""
    if isinstance(o, dict) and "data_b64" in o:
        raw = base64.b64decode(o["data_b64"])
        dt = np.dtype("<c16") if o.get("dtype") == "c128" else np.dtype("<f8")
        return np.frombuffer(raw, dtype=dt).reshape(o["shape"]).astype(complex)
    return np.asarray(arr(o), dtype=complex)


# ---------------------------------------------------------------- signal.spectral.fft (parity.yaml: T1)
def rule_fft(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    gX = arr(r["X"])
    shape = tuple(e["shape"])
    if gX.shape != shape:
        return [fail("X: shape [n_out] or [m, n_out]", f"got {gX.shape}, reference {shape}")]
    wX = np.array([complex(z[0], z[1]) for z in e["X"]]).reshape(shape)
    dim = int(req.get("dimension", 1))
    n = int(e["n"])
    gf, wf = arr(r["frequency"]).ravel(), np.array(e["frequency"], dtype=float)
    ef = float(np.max(np.where(wf == 0, np.abs(gf - wf) / np.finfo(float).tiny * (gf != wf), np.abs(gf - wf) / np.maximum(np.abs(wf), 1e-300)))) if gf.shape == wf.shape else np.inf
    if dim == 2:
        m_fft, n_fft = [int(t) for t in e["n2"]]
        lg = np.ceil(np.log2(max(m_fft, 2))) + np.ceil(np.log2(max(n_fft, 2)))
        tol = 1e-12 * (lg + 1)
        ex = float(np.linalg.norm(gX - wX) / max(np.linalg.norm(wX), np.finfo(float).tiny))
        gfr = arr(r["frequency_row"]).ravel() if "frequency_row" in r else np.array([])
        wfr = np.array(e["frequency_row"], dtype=float)
        efr = float(np.max(np.where(wfr == 0, np.abs(gfr - wfr) / np.finfo(float).tiny * (gfr != wfr), np.abs(gfr - wfr) / np.maximum(np.abs(wfr), 1e-300)))) if gfr.shape == wfr.shape else np.inf
        out = [check("X (2-D): ‖ΔX‖_F / ‖X_ref‖_F ≤ 1e-12·(⌈log2 m⌉ + ⌈log2 n⌉ + 1)  [FT-7]", ex, tol),
               check("frequency: |Δ| / |f_ref| ≤ 4ε", ef, 4 * np.finfo(float).eps),
               check("frequency_row: |Δ| / |f_row_ref| ≤ 4ε  [FT-7]", efr, 4 * np.finfo(float).eps),
               ("frequency and frequency_row units equal the reference  [FT-7]", r["frequency"].get("unit") == e["frequency_unit"] and r.get("frequency_row", {}).get("unit") == e["frequency_unit"], None, None, f"got {r['frequency'].get('unit')}, {r.get('frequency_row', {}).get('unit')}"),
               ("dimension = 2, n2 and input_shape echo the request  [FT-7, O-1]", r.get("dimension") == 2 and r.get("n2") == e["n2"] and r.get("input_shape") == e["input_shape"], None, None, f"got dim={r.get('dimension')}, n2={r.get('n2')}, input_shape={r.get('input_shape')}")]
        for k in ("n", "input_length", "direction", "normalization", "sides"):
            out.append((f"{k} equals the reference  [CF-6, O-1 echo]", r.get(k) == e[k], None, None, f"got {r.get(k)!r}, reference {e[k]!r}"))
        x = np.asarray(decode(req["x"]))
        if x.ndim == 1:
            x = x.reshape(1, -1)  # FT-7: a 1-D x is the row vector [1, n]
        xp = np.zeros((m_fft, n_fft), dtype=complex)
        mr, mc = min(m_fft, x.shape[0]), min(n_fft, x.shape[1])
        xp[:mr, :mc] = x[:mr, :mc]
        inv = e["direction"] == "inverse"; norm = e["normalization"]
        sc_ax = lambda L: {"ortho": 1 / np.sqrt(L)}.get(norm, 1.0 / L if (norm == "forward") != inv else 1.0)
        sc2 = sc_ax(m_fft) * sc_ax(n_fft)
        want = sc2 * sc2 * (m_fft * n_fft) * float(np.sum(np.abs(xp) ** 2))
        got = float(np.sum(np.abs(gX) ** 2))
        worst = abs(got - want) / want if want > 0 else abs(got)
        out.append(check("Parseval, recomputed by the runner from x and the returned X ≤ 64·(⌈log2 m⌉ + ⌈log2 n⌉ + 1)·u  [FT-7]", worst, 64 * (lg + 1) * U))
        return out
    tol = 1e-12 * (np.ceil(np.log2(max(n, 2))) + 1)
    g2, w2 = np.atleast_2d(gX), np.atleast_2d(wX)
    ex = max(np.linalg.norm(a - b) / max(np.linalg.norm(b), np.finfo(float).tiny) for a, b in zip(g2, w2))
    out = [check("X: per channel ‖ΔX‖₂ / ‖X_ref‖₂ ≤ 1e-12·(⌈log2 n⌉ + 1)", ex, tol),
           check("frequency: |Δ| / |f_ref| ≤ 4ε", ef, 4 * np.finfo(float).eps),
           ("frequency.unit equals the reference", r["frequency"].get("unit") == e["frequency_unit"], None, None, f"got {r['frequency'].get('unit')}"),
           ("dimension = 1 echoed  [O-1]", r.get("dimension") == 1, None, None, f"got {r.get('dimension')!r}")]
    for k in ("n", "input_length", "direction", "normalization", "sides"):
        out.append((f"{k} equals the reference  [CF-6, O-1 echo]", r.get(k) == e[k], None, None, f"got {r.get(k)!r}, reference {e[k]!r}"))
    # Parseval, recomputed by the runner from the request's x and the returned X (no reference value)
    x = np.atleast_2d(decode(req["x"]))
    xp = np.zeros((x.shape[0], n), dtype=complex)
    m_ = min(n, x.shape[1]); xp[:, :m_] = x[:, :m_]
    inv = e["direction"] == "inverse"; norm = e["normalization"]
    sc = {"ortho": 1 / np.sqrt(n)}.get(norm, 1.0 / n if (norm == "forward") != inv else 1.0)
    one = e["sides"] == "one"
    worst = 0.0
    for xi, Xi in zip(xp, g2):
        wgt = np.ones(Xi.shape[0])
        if one:
            wgt[1:] = 2.0
            if n % 2 == 0: wgt[-1] = 1.0
        want = sc * sc * n * np.sum(np.abs(xi) ** 2)
        got = np.sum(wgt * np.abs(Xi) ** 2)
        worst = max(worst, abs(got - want) / want if want > 0 else abs(got))
    out.append(check("Parseval, recomputed by the runner from x and the returned X ≤ 64·(⌈log2 n⌉ + 1)·u", worst, 64 * (np.ceil(np.log2(max(n, 2))) + 1) * U))
    return out


# ---------------------------------------------------------------- ode.ivp.solve (parity.yaml: T4)
def rule_ode(case, env, manifest, req=None, expected=None):
    """Against the truth (analytic, or DOP853 at rtol 1e-13), not against the reference RK45's step sequence: two
    correct RK45 runs part as soon as one step decision differs (kinks, chaos, long horizons). E_ref = the reference
    RK45's own global error on the case; rtol/atol come from the request (defaults 1e-3 / 1e-6, spec 10.18)."""
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    gy, gt = arr(r["y"]), arr(r["t"]).ravel()
    shape = tuple(e["shape"]); wt = np.array(e["t"], dtype=float); truth = np.array(e["truth"], dtype=float).reshape(shape)
    if gy.shape != shape or gt.shape != wt.shape:
        return [fail("y: shape [n_states, n_out]", f"got y {gy.shape}, t {gt.shape}; reference {shape}, t {wt.shape}")]
    rtol = float(req.get("rtol", 1e-3)); atol = float(req.get("atol", 1e-6))
    e_ref = float(e["scipy_global_error_max_abs"]); scale = max(1.0, float(np.max(np.abs(truth))))
    bound = np.maximum(10 * (atol + rtol * np.abs(truth)), 2 * e_ref + 1e-13 * scale)
    tscale = max(1.0, float(np.max(np.abs(wt))))
    out = [check("y vs truth: max |y − truth| / max(10·(atol + rtol·|truth|), 2·E_ref + 1e-13·max|y|) ≤ 1  [T4]", float(np.max(np.abs(gy - truth) / bound)), 1.0),
           check("t: |Δ| ≤ 4ε·max(1, |t|)", float(np.max(np.abs(gt - wt))) / tscale, 4 * np.finfo(float).eps),
           ("states echo the request, in order  [O-1]", r.get("states") == list(req["states"]), None, None, f"got {r.get('states')}"),
           ("tolerance echoes the effective rtol / atol  [O-1]", (r.get("tolerance") or {}).get("rtol") == rtol and (r.get("tolerance") or {}).get("atol") == atol, None, None, f"got {r.get('tolerance')}, effective rtol={rtol}, atol={atol}")]
    if "method" in r or "method" in req:   # v0.4.47 (OD-2a): the method actually used is echoed
        want = req.get("method", "ode45")
        out.append(("method echoes the request (default ode45)  [10.18 OD-2a, O-1]", r.get("method") == want, None, None, f"got {r.get('method')}, requested {want}"))
    if req.get("method") == "ode15s":
        stats = r.get("stats") or {}
        steps, calls = stats.get("n_steps", 0), stats.get("n_rhs_evals", 0)
        out.append(("ode15s: positive step count and at least one RHS per accepted step plus initial call [OD-2b]",
                    0 < steps < calls, None, None, f"steps={steps}, rhs={calls}"))
    # evidence honesty, measured by the runner against the truth: a tolerance_consistent claim must not hide an
    # error far beyond what the claim allows (claim: |y − y_fine| ≤ 100·tol; ×10 margin for the estimate's own error)
    claim = ((env.get("trust") or {}).get("checks") or {}).get("tolerance_consistent")
    if claim is True:
        act = float(np.max(np.abs(gy - truth) / (atol + rtol * np.abs(truth))))
        out.append(check("tolerance_consistent = true ⇒ max |y − truth| / (atol + rtol·|truth|) ≤ 1000, recomputed by the runner  [E-5]", act, 1000.0))
    return out


# ---------------------------------------------------------------- linalg.system.solve (parity.yaml: T1, κ-scaled)
def _exact_backward_error(A, b, x, square):
    """Backward error of the returned x, from the request, in exact rational arithmetic (float only at the end)."""
    m, n = A.shape
    Af = [[Fraction(float(v)) for v in row] for row in A]
    worst = 0.0
    for j in range(b.shape[1]):
        xf = [Fraction(float(v)) for v in x[:, j]]
        bf = [Fraction(float(v)) for v in b[:, j]]
        r = [bf[i] - sum(Af[i][k] * xf[k] for k in range(n)) for i in range(m)]
        if square:
            num_ = max(abs(v) for v in r)
            den = max(sum(abs(v) for v in row) for row in Af) * max(abs(v) for v in xf) + max(abs(v) for v in bf)
            eta = float(num_ / den) if den else 0.0
        else:
            atr = [sum(Af[i][k] * r[i] for i in range(m)) for k in range(n)]
            afro = math.sqrt(float(sum(v * v for row in Af for v in row)))
            rn = math.sqrt(float(sum(v * v for v in r))); xn = math.sqrt(float(sum(v * v for v in xf)))
            den = afro * (rn + afro * xn)
            eta = math.sqrt(float(sum(v * v for v in atr))) / den if den else 0.0
        worst = max(worst, eta)
    return worst


def rule_linsolve(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    gx = arr(r["x"]); shape = tuple(e["shape"])
    if gx.shape != shape:
        return [fail("x: shape [n] or [n, k]", f"got {gx.shape}, reference {shape}")]
    A = arr(req["A"]); b = arr(req["b"]); B = b.reshape(-1, 1) if b.ndim == 1 else b
    m, n = A.shape
    truth = np.array(e["x_true"], dtype=float).reshape(shape)
    kappa = float(e["kappa"])
    tol = 1e-12 * max(1.0, kappa / 100.0)
    fe = float(np.max(np.abs(gx - truth)) / max(np.max(np.abs(truth)), np.finfo(float).tiny))
    claims = (env.get("trust") or {}).get("checks") or {}
    out = [("method echoes the reference method  [10.19]", r.get("method") == e["method"], None, None, f"got {r.get('method')}, want {e['method']}")]
    if case.get("expect_postcondition_failed") and claims.get("backward_stable") is False:
        out.append(("flagged case: backward_stable = false and /x listed unreliable (accuracy not required)  [E-13]", True, None, None, ""))
    else:
        out.append(check("x vs exact answer: ‖Δx‖∞/‖x_true‖∞ ≤ 1e-12·max(1, κ/100)  [T1, V-6]", fe, tol))
    if e["method"] == "exact_normal_equations":
        # The condition-scaled tolerance above is vacuous here. LS-10 promises the correctly rounded solution.
        out.append(("exact fallback: x equals the correctly rounded exact solution, bit for bit  [LS-10]",
                    bool(np.array_equal(gx, truth)), None, None, f"relative difference {fe:.3g}"))
    if claims.get("backward_stable") is True:
        X = gx.reshape(n, -1)
        eta = _exact_backward_error(A, B, X, m == n)
        thr = 10 * (n if m == n else m) * U
        out.append(check("backward_stable = true ⇒ backward error ≤ 10·n·u (square) / 10·m·u (least squares), recomputed exactly by the runner  [E-5]", eta, thr))
    return out


# ---------------------------------------------------------------- interp.grid.interp1 (parity.yaml: T1)
def rule_interp1(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    g = arr(r["yq"]); shape = tuple(e["shape"])
    if g.shape != shape:
        return [fail("yq: shape [q] or [k, q]", f"got {g.shape}, reference {shape}")]
    want = np.array([np.nan if v == "NaN" else v for v in e["yq"]], dtype=float).reshape(shape)
    scale = max(1.0, float(e["y_scale"]))
    nan_same = bool(np.array_equal(np.isnan(g), np.isnan(want)))
    d = float(np.nanmax(np.abs(g - want))) / scale if np.any(~np.isnan(want)) else 0.0
    x = arr(req["x"]).ravel(); Y = np.atleast_2d(arr(req["y"])); xq = arr(req["xq"]).ravel()
    method = req.get("method", "linear"); extrap = req.get("extrapolation", "error")
    outside = (xq < x[0]) | (xq > x[-1])
    G = np.atleast_2d(g)
    # recomputed from the request: node hits, interval bounds (not spline), clamp values
    viol = 0
    for yy, gg in zip(Y, G):
        for t, v in enumerate(xq):
            if outside[t]:
                if extrap == "clamp" and gg[t] != (yy[0] if v < x[0] else yy[-1]):
                    viol += 1
                continue
            hit = np.nonzero(x == v)[0]
            if hit.size and gg[t] != yy[hit[0]]:
                viol += 1
            elif not hit.size and method not in ("spline", "makima"):
                k = min(max(int(np.searchsorted(x, v, side="right")) - 1, 0), len(x) - 2)
                lo, hi = min(yy[k], yy[k + 1]), max(yy[k], yy[k + 1])
                slack = 4 * U * max(abs(lo), abs(hi))
                if not (lo - slack <= gg[t] <= hi + slack):
                    viol += 1
    return [("yq: NaN at the same places as the reference", nan_same, None, None, ""),
            check("yq: |Δ| ≤ 1e-12·max(1, max|y|)  [T1]", d, 1e-12),
            ("method and extrapolation echo the request  [O-1]", r.get("method") == method and r.get("extrapolation") == extrap, None, None, f"got {r.get('method')}, {r.get('extrapolation')}"),
            ("out_of_range_count recomputed from x and xq", r.get("out_of_range_count") == int(outside.sum()), None, None, f"got {r.get('out_of_range_count')}, want {int(outside.sum())}"),
            check("node hits exact, values within the interval's end values (not spline/makima), clamp outside — recomputed from the request", float(viol), 0.0)]


# ---------------------------------------------------------------- interp.grid.spline (v0.4.48, 10.75; makima v0.4.53)
def _nanarr(v):
    return np.array([np.nan if t == "NaN" else t for t in v], dtype=float)


def _makima_slopes_np(x, y):
    n = len(x)
    if n == 2:
        m0 = (y[1] - y[0]) / (x[1] - x[0])
        return np.array([m0, m0], dtype=float)
    m = np.zeros(n + 3, dtype=float)
    m[2:-2] = np.diff(y) / np.diff(x)
    m[1] = 2.0 * m[2] - m[3]; m[0] = 2.0 * m[1] - m[2]
    m[-2] = 2.0 * m[-3] - m[-4]; m[-1] = 2.0 * m[-2] - m[-3]
    w1 = np.abs(m[3:] - m[2:-1]) + 0.5 * np.abs(m[3:] + m[2:-1])
    w2 = np.abs(m[1:-2] - m[:-3]) + 0.5 * np.abs(m[1:-2] + m[:-3])
    w12 = w1 + w2
    safe = np.where(w12 == 0.0, 1.0, w12)
    return np.where(w12 == 0.0, 0.0, (w1 / safe) * m[1:-2] + (w2 / safe) * m[2:-1])


def rule_spline(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    pp = r.get("pp", {})
    c = arr(pp["coefs"]); want_c = _nanarr(e["coefs"]).reshape(e["coefs_shape"])
    if list(c.shape) != list(e["coefs_shape"]):
        return [fail("pp.coefs: shape [n−1, 4] or [k, n−1, 4]  [SP-2]", f"got {list(c.shape)}, reference {e['coefs_shape']}")]
    x = arr(req["x"]).ravel(); Y = np.atleast_2d(arr(req["y"]))
    cs = float(np.max(np.abs(want_c))) or 1.0
    out = [check("pp.coefs vs reference: |Δ| ≤ 1e-10·max|coefs|  [SP-2, T1]", float(np.max(np.abs(c - want_c))) / cs, 1e-10),
           ("pp.breaks = x exactly; pieces, order = 4, dim  [SP-5]", bool(np.array_equal(arr(pp["breaks"]).ravel(), x)) and pp.get("pieces") == len(x) - 1 and pp.get("order") == 4 and pp.get("dim") == len(Y), None, None, ""),
           ("end_conditions and method echo the request  [SP-5, O-1]", r.get("end_conditions") == e["end_conditions"] and r.get("method") == req.get("method", "spline"), None, None, f"got {r.get('method')}, {r.get('end_conditions')}")]
    sl = arr(r["slopes"]).ravel(); ws = _nanarr(e["slopes"])
    out.append(check("slopes vs reference: |Δ| ≤ 1e-11·max|slopes|  [SP-2]", float(np.max(np.abs(sl - ws))) / max(1.0, float(np.max(np.abs(ws)))), 1e-11))
    if req.get("method") == "makima":
        smk = np.concatenate([_makima_slopes_np(x, yy) for yy in Y])
        out.append(check("makima slopes recomputed from x and y  [SP-2]", float(np.max(np.abs(sl - smk))) / max(1.0, float(np.max(np.abs(smk)))), 1e-12))
    # independent: each piece rebuilt from the returned coefficients reproduces y at both ends
    C = c.reshape(len(Y), len(x) - 1, 4)
    worst = 0.0
    for yy, cc in zip(Y, C):
        h = np.diff(x)
        right = ((cc[:, 0] * h + cc[:, 1]) * h + cc[:, 2]) * h + cc[:, 3]
        sr = (3 * cc[:, 0] * h + 2 * cc[:, 1]) * h + cc[:, 2]
        sc = np.abs(yy[:-1]) + np.abs(yy[1:]) + (np.abs(cc[:, 2]) + np.abs(sr)) * h + 1e-300
        worst = max(worst, float(np.max(np.abs(cc[:, 3] - yy[:-1]) / sc)), float(np.max(np.abs(right - yy[1:]) / sc)))
    out.append(check("pieces rebuilt from pp.coefs pass through the data at both ends (recomputed)  [SP-2]", worst, 256 * U))
    if "yq" in e:
        tols = {"yq": 1e-12, "dyq": 1e-11, "d2yq": 1e-10}
        for name, tol in tols.items():
            if name not in e:
                out.append((f"{name} absent (derivatives = {req.get('derivatives', 0)})  [SP-5]", name not in r, None, None, ""))
                continue
            g = arr(r[name]).ravel(); w = _nanarr(e[name])
            same = bool(np.array_equal(np.isnan(g), np.isnan(w)))
            d = float(np.nanmax(np.abs(g - w))) / max(1.0, float(np.nanmax(np.abs(w)))) if np.any(~np.isnan(w)) else 0.0
            out += [(f"{name}: NaN at the same places as the reference  [SP-4]", same, None, None, ""),
                    check(f"{name} vs reference: |Δ| ≤ {tol:g}·max(1, max|{name}|)  [SP-3, T1]", d, tol)]
        xq = arr(req["xq"]).ravel(); G = np.atleast_2d(arr(r["yq"]))
        miss = sum(1 for yy, gg in zip(Y, G) for t, v in enumerate(xq) if np.any(x == v) and gg[t] != yy[np.nonzero(x == v)[0][0]])
        out.append(check("a query on a node returns that node's y exactly (recomputed)  [SP-3]", float(miss), 0.0))
    return out


# ---------------------------------------------------------------- interp.grid.interp2 (v0.4.48, 10.76)
def rule_griddata(case, env, manifest, req=None, expected=None):
    from fractions import Fraction
    req = req or case["request"]
    want = (expected or case["expected"])["vq"]
    got = env["result"]["vq"]
    method = req.get("method", "linear")
    result = env["result"]
    if len(got) != len(want):
        return [fail("griddata values", "wrong query count")]
    pts = list(zip(map(Fraction, req["x"]), map(Fraction, req["y"])))
    err, misses = 0.0, 0
    for z, ref, x, y in zip(got, want, req["xq"], req["yq"]):
        if (z is None) != (ref is None):
            return [fail("griddata values", "wrong hull membership")]
        if z is not None:
            err = max(err, abs(z - ref))
        if method == "nearest":
            d = [(a-Fraction(x))**2 + (b-Fraction(y))**2 for a, b in pts]
            misses += z != req["v"][d.index(min(d))]
        elif (x, y) in pts:
            misses += z != req["v"][pts.index((x, y))]
    return [check("griddata values vs reference [GD-3]", err, 1e-12 * max(map(abs, req["v"]))),
            check("griddata node and nearest checks [GD-2]", misses, 0),
            check("griddata method and outside_count [GD-4]",
                  int(result["method"] != method or result["outside_count"] != want.count(None)), 0)]


def rule_interp2(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    g = arr(r["vq"]); shape = tuple(e["shape"])
    if g.shape != shape:
        return [fail("vq: shape [q] (points) or [len(yq), len(xq)] (grid)  [IT-4]", f"got {g.shape}, reference {shape}")]
    w = _nanarr(e["vq"]).reshape(shape)
    scale = max(1.0, float(e["v_scale"]))
    d = float(np.nanmax(np.abs(g - w))) / scale if np.any(~np.isnan(w)) else 0.0
    x = arr(req["x"]).ravel(); y = arr(req["y"]).ravel(); V = arr(req["v"]); xq = arr(req["xq"]).ravel(); yq = arr(req["yq"]).ravel()
    grid = req.get("query", "points") == "grid"; method = req.get("method", "linear"); extrap = req.get("extrapolation", "error")
    pts = [(a, b) for b in yq for a in xq] if grid else list(zip(xq, yq))
    G = g.ravel()
    inside = [x[0] <= a <= x[-1] and y[0] <= b <= y[-1] for a, b in pts]
    node_miss = bound_viol = 0
    for k, (a, b) in enumerate(pts):
        if not inside[k]:
            continue
        hx = np.nonzero(x == a)[0]; hy = np.nonzero(y == b)[0]
        if hx.size and hy.size and G[k] != V[hy[0], hx[0]]:
            node_miss += 1
        if method in ("linear", "nearest"):
            i = min(max(int(np.searchsorted(x, a, side="right")) - 1, 0), len(x) - 2)
            j = min(max(int(np.searchsorted(y, b, side="right")) - 1, 0), len(y) - 2)
            cs = V[j:j + 2, i:i + 2]; lo, hi = float(cs.min()), float(cs.max())
            if not (lo - 4 * U * max(abs(lo), abs(hi)) <= G[k] <= hi + 4 * U * max(abs(lo), abs(hi))):
                bound_viol += 1
    n_out = sum(1 for t in inside if not t)
    return [("vq: NaN at the same places as the reference  [IT-5]", bool(np.array_equal(np.isnan(g), np.isnan(w))), None, None, ""),
            check("vq vs reference: |Δ| ≤ 1e-12·max(1, max|v|)  [IT-2, T1]", d, 1e-12),
            ("method, query, extrapolation echo the request; layout = meshgrid  [IT-1, O-1]", r.get("method") == method and r.get("query") == req.get("query", "points") and r.get("extrapolation") == extrap and r.get("layout") == "meshgrid", None, None, f"got {r.get('method')}, {r.get('query')}, {r.get('extrapolation')}, {r.get('layout')}"),
            ("out_of_range_count recomputed from the grid and the queries  [IT-5]", r.get("out_of_range_count") == n_out, None, None, f"got {r.get('out_of_range_count')}, want {n_out}"),
            check("a query on a grid node returns v there exactly (recomputed)  [IT-3]", float(node_miss), 0.0),
            check("linear / nearest values lie between the four surrounding corners (recomputed)  [IT-6]", float(bound_viol), 0.0)]


# ---------------------------------------------------------------- fit.poly.polyfit (parity.yaml: T1)
def rule_polyfit(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    d = int(req["degree"]); c = d + 1
    gp = arr(r["p"]).ravel()
    if gp.shape != (c,):
        return [fail("p: shape [degree + 1]", f"got {gp.shape}")]
    truth = np.array(e["p_true"], dtype=float); cn = np.array(e["col_norms"], dtype=float)
    kappa = float(e["kappa_scaled_2"])
    fe = float(np.linalg.norm(cn * (gp - truth)) / max(np.linalg.norm(cn * truth), np.finfo(float).tiny))
    scaling = req.get("scaling", "none")
    out = [check("p vs exact answer: ‖D(p − p*)‖₂/‖D p*‖₂ ≤ 1e-12·max(1, κ/100)  [T1, V-6]", fe, 1e-12 * max(1.0, kappa / 100.0)),
           ("degree, scaling and dof echo the request  [O-1]", r.get("degree") == d and r.get("scaling") == scaling and r.get("dof") == e["dof"], None, None, f"got {r.get('degree')}, {r.get('scaling')}, {r.get('dof')}")]
    x = arr(req["x"]).ravel(); y = arr(req["y"]).ravel()
    if scaling == "center_scale":
        mu = r.get("mu") or [float("nan"), float("nan")]
        mt = e["mu_true"]
        dmu = max(abs(float(mu[0]) - mt[0]), abs(float(mu[1]) - mt[1])) / max(abs(mt[0]), mt[1])
        out.append(check("mu vs exact mean and sample std  [10.21 PF-3]", dmu, 4e-16))
        t = (x - float(mu[0])) / float(mu[1])
    else:
        out.append(("mu is null without scaling", r.get("mu") is None, None, None, f"got {r.get('mu')}"))
        t = x
    if ((env.get("trust") or {}).get("checks") or {}).get("backward_stable") is True and np.all(np.isfinite(gp)):
        # exact rational residual of the normal equations for the returned p, in the basis t the spec defines
        tf = [Fraction(float(v)) for v in t]; yf = [Fraction(float(v)) for v in y]; pf = [Fraction(float(v)) for v in gp]
        V = [[ti ** (d - j) for j in range(c)] for ti in tf]
        res = [yf[i] - sum(V[i][j] * pf[j] for j in range(c)) for i in range(len(tf))]
        vtr = [sum(V[i][j] * res[i] for i in range(len(tf))) for j in range(c)]
        D = [math.sqrt(float(sum(V[i][j] ** 2 for i in range(len(tf))))) for j in range(c)]
        num_ = math.sqrt(sum((float(vtr[j]) / D[j]) ** 2 for j in range(c)))
        rn = math.sqrt(float(sum(v * v for v in res))); dp = math.sqrt(sum((float(pf[j]) * D[j]) ** 2 for j in range(c)))
        den = math.sqrt(c) * (rn + math.sqrt(c) * dp)
        eta = num_ / den if den else 0.0
        out.append(check("backward_stable = true ⇒ ‖D⁻¹Vᵀr‖₂ ≤ 10·n·u·‖V·D⁻¹‖_F·(‖r‖₂ + ‖V·D⁻¹‖_F‖D p‖₂), recomputed exactly by the runner  [E-5]", eta, 10 * len(x) * U))
    return out


# ---------------------------------------------------------------- linalg.decomp.eig (parity.yaml: T2)
def _eig_key(z):
    return (z.real, abs(z.imag), z.imag < 0)


def rule_eig(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    A = arr(req["A"]); n = A.shape[0]
    lam = arr(r["values"]).astype(complex).ravel()
    if lam.shape != (n,):
        return [fail("values: n eigenvalues", f"got {lam.shape}")]
    truth = np.array([complex(a, b) for a, b in e["values_true"]])
    cond = [float("inf") if v == "Infinity" else float(v) for v in e["eigenvalue_condition_true"]]
    anorm = max(float(e["norm_fro"]), np.finfo(float).tiny)
    ordered = all(_eig_key(lam[k - 1]) <= _eig_key(lam[k]) for k in range(1, n))
    used = set(); worst = 0.0
    for k in range(n):
        j = min((j for j in range(n) if j not in used), key=lambda j: abs(lam[k] - truth[j])); used.add(j)
        tol = 1e-4 * anorm if not cond[j] <= 1e8 else 1e-12 * anorm * max(1.0, cond[j])
        worst = max(worst, abs(lam[k] - truth[j]) / tol)
    out = [("structure echoes the reference  [10.22 EG-1]", r.get("structure") == e["structure"], None, None, f"got {r.get('structure')}"),
           ("ordering: ascending (symmetric) / (Re, |Im|) with conjugate pairs Im > 0 first  [10.22 EG-3]", ordered, None, None, str(lam)),
           check("values vs exact eigenvalues: |Δλ_k| ≤ 1e-12·‖A‖_F·max(1, cond_k)  [T2]", worst, 1.0)]
    if r.get("vectors") is not None:
        Vm = arr(r["vectors"]).astype(complex).reshape(n, n)
        res = 0.0; norm_ok = True
        for k in range(n):
            v = Vm[:, k]
            av = [complex(math.fsum((A[i, c] * v[c]).real for c in range(n)) - (lam[k] * v[i]).real,
                          math.fsum((A[i, c] * v[c]).imag for c in range(n)) - (lam[k] * v[i]).imag) for i in range(n)]
            res = max(res, math.sqrt(sum(abs(z) ** 2 for z in av)) / anorm)
            big = int(np.argmax(np.abs(v)))
            norm_ok &= abs(np.linalg.norm(v) - 1) < 1e-14 and v[big].imag == 0 and v[big].real > 0
        out.append(check("‖A·v_k − λ_k·v_k‖₂/‖A‖_F ≤ 100·n·u for every pair, recomputed by the runner  [10.22 EG-5]", res, 100 * n * U))
        out.append(("vectors: ‖v‖₂ = 1, largest-modulus entry real positive  [10.22 EG-4]", bool(norm_ok), None, None, ""))
        if e["structure"] == "symmetric":
            G = Vm.conj().T @ Vm - np.eye(n)
            out.append(check("symmetric: ‖VᵀV − I‖_max ≤ 100·n·u, recomputed  [10.22 EG-5]", float(np.max(np.abs(G))), 100 * n * U))
    return out


# ---------------------------------------------------------------- linalg.decomp.geig (parity.yaml: T2)
def _geig_key(z):
    if np.isnan(z.real) or np.isnan(z.imag):
        return (2, 0.0, 0.0, False)
    if not np.isfinite(z.real) or not np.isfinite(z.imag):
        return (1, z.real, abs(z.imag), z.imag < 0)
    return (0, z.real, abs(z.imag), z.imag < 0)


def rule_geig(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    A = arr(req["A"]).astype(float); B = arr(req["B"]).astype(float)
    n = A.shape[0]
    lam = arr(r["values"]).astype(complex).ravel()
    if lam.shape != (n,):
        return [fail("values: n generalized eigenvalues", f"got {lam.shape}")]
    truth = np.array([complex(num(a), num(b)) for a, b in e["values_true"]], dtype=complex)
    if truth.shape != (n,):
        return [fail("reference values_true: n entries", f"got {truth.shape}")]
    ordered = all(_geig_key(lam[k - 1]) <= _geig_key(lam[k]) for k in range(1, n))
    # GG-3: for real A, B the non-real eigenvalues come in adjacent conjugate pairs, the member with
    # positive Im first. A lexicographic (Re, |Im|) check alone accepts a pair whose real parts differ
    # by rounding with the negative member first (review of v0.4.57: 216 of 225 random pairs).
    k = 0; paired = True
    while k < n:
        z = lam[k]
        if np.isfinite(z.real) and np.isfinite(z.imag) and z.imag != 0.0:
            w = lam[k + 1] if k + 1 < n else complex("nan")
            tol = 1e-10 * max(abs(z), 1e-300)
            if not (z.imag > 0 and np.isfinite(w.real) and np.isfinite(w.imag) and abs(w - np.conj(z)) <= tol):
                paired = False; break
            k += 2
        else:
            k += 1
    ordered = ordered and paired
    finite_g = lam[np.isfinite(lam.real) & np.isfinite(lam.imag)]
    finite_w = truth[np.isfinite(truth.real) & np.isfinite(truth.imag)]
    inf_g = sum(1 for z in lam if not np.isnan(z.real) and not np.isnan(z.imag) and (np.isinf(z.real) or np.isinf(z.imag)))
    inf_w = sum(1 for z in truth if not np.isnan(z.real) and not np.isnan(z.imag) and (np.isinf(z.real) or np.isinf(z.imag)))
    nan_g = sum(1 for z in lam if np.isnan(z.real) or np.isnan(z.imag))
    nan_w = sum(1 for z in truth if np.isnan(z.real) or np.isnan(z.imag))
    out = [("values: n finite, Inf and NaN counts vs the reference", len(finite_g) == len(finite_w) and inf_g == inf_w and nan_g == nan_w, None, None,
            f"finite {len(finite_g)}/{len(finite_w)}, Inf {inf_g}/{inf_w}, NaN {nan_g}/{nan_w}"),
           ("ordering: finite (Re, |Im|) ascending, conjugate pairs positive Im first, then Inf, then NaN  [10.85 GG-3]", ordered, None, None, str(lam))]
    rel_tol = float(e["value_rel_tol"]); abs_tol = float(e["value_abs_tol"])
    used = set(); worst = 0.0
    for g in finite_g:
        j = min((j for j in range(len(finite_w)) if j not in used), key=lambda j: abs(g - finite_w[j]), default=None)
        if j is None:
            return out + [fail("finite generalized eigenvalues: matching", "no unused truth value")]
        used.add(j)
        tol = max(rel_tol * abs(finite_w[j]), abs_tol)
        worst = max(worst, abs(g - finite_w[j]) / tol)
    out.append(check("finite generalized eigenvalues: |Δλ| ≤ max(value_rel_tol·|λ_true|, value_abs_tol)  [10.85 GG-2, T2]", worst, 1.0))
    # alpha / beta consistency (alpha and beta are the QZ diagonal pair, beta >= 0)
    al = arr(r["alpha"]).astype(complex).ravel()
    be = arr(r["beta"]).astype(float).ravel()
    alpha_beta_ok = al.shape == (n,) and be.shape == (n,) and bool(np.all(np.isfinite(al.real)) and np.all(np.isfinite(al.imag)) and np.all(np.isfinite(be)) and np.all(be >= 0))
    if alpha_beta_ok:
        for k in range(n):
            z = lam[k]
            if np.isnan(z.real) or np.isnan(z.imag):
                alpha_beta_ok &= (al[k] == 0 and be[k] == 0)
            elif np.isinf(z.real) or np.isinf(z.imag):
                alpha_beta_ok &= (be[k] == 0 and al[k] != 0)
            else:
                alpha_beta_ok &= (be[k] > 0 and abs(al[k] / be[k] - z) <= 1e-12 * max(abs(z), 1e-300))
    out.append(("alpha, beta: finite; beta >= 0; values = alpha/beta (Inf: alpha != 0, beta = 0; NaN: alpha = beta = 0)  [10.85 GG-4]", bool(alpha_beta_ok), None, None, ""))
    out.append(("structure = qz and ordering rule echoed  [10.85 GG-1, GG-3]", r.get("structure") == "qz" and r.get("ordering") == "real_ascending_then_abs_imag_conjugate_pairs_positive_first_nonfinite_last", None, None,
                f"structure={r.get('structure')}, ordering={r.get('ordering')}"))
    out.append(("residual_small equals the reference expectation  [10.85 GG-5]", (env.get("trust", {}).get("checks", {}).get("residual_small") is e["residual_small"]), None, None,
                f"got {env.get('trust', {}).get('checks', {}).get('residual_small')}, want {e['residual_small']}"))
    vectors_requested = req.get("vectors", True) is not False
    if not vectors_requested:
        out.append(("vectors = false → vectors is null", r.get("vectors") is None, None, None, ""))
        return out
    if r.get("vectors") is None:
        return out + [fail("vectors: expected when vectors is not false", "got null")]
    Vm = arr(r["vectors"]).astype(complex).reshape(n, n)
    afro = max(float(np.linalg.norm(A)), np.finfo(float).tiny)
    bfro = max(float(np.linalg.norm(B)), np.finfo(float).tiny)
    res = 0.0; norm_ok = True; skipped_nan = 0
    for k in range(n):
        v = Vm[:, k]
        z = lam[k]
        if np.isnan(z.real) or np.isnan(z.imag):
            skipped_nan += 1
            continue
        nrm = float(np.linalg.norm(v))
        norm_ok &= abs(nrm - 1) < 1e-14
        big = int(np.argmax(np.abs(v)))
        norm_ok &= (v[big].imag == 0 and v[big].real > 0)
        if np.isinf(z.real) or np.isinf(z.imag):
            if float(np.linalg.norm(B)) == 0.0:
                rk = 0.0
            else:
                rk = float(np.linalg.norm(B @ v)) / bfro
        else:
            rk = float(np.linalg.norm(A @ v - z * (B @ v))) / max(afro + abs(z) * bfro, np.finfo(float).tiny)
        res = max(res, rk)
    out.append(check("vectors: projective residual ≤ 100·n·u (finite λ: ‖A·v − λB·v‖/(‖A‖_F+|λ|‖B‖_F); infinite: ‖B·v‖/‖B‖_F), recomputed  [10.85 GG-5]",
                     res, 100 * n * U, f"{skipped_nan} indeterminate columns skipped"))
    out.append(("vectors: ‖v‖₂ = 1 and largest-modulus entry real positive (non-indeterminate columns)  [10.85 GG-4]", bool(norm_ok), None, None, ""))
    return out


# ---------------------------------------------------------------- linalg.decomp.svd (parity.yaml: T1)
def rule_svd(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    A = arr(req["A"]); m, n = A.shape; p = min(m, n)
    s = arr(r["s"]).ravel(); st = np.array(e["s_true"], dtype=float)
    if s.shape != (p,):
        return [fail("s: min(m, n) singular values", f"got {s.shape}")]
    smax = float(st[0])
    mode = req.get("mode", "thin")
    out = [("s descending", bool(np.all(np.diff(s) <= 0)), None, None, str(s)),
           check("s vs exact singular values: |Δs_k| ≤ 1e-12·s_max  [T1]", float(np.max(np.abs(s - st))), 1e-12 * smax),
           ("mode and rank echo / match the reference (MATLAB tolerance)  [10.23 SV-4]", r.get("mode") == mode and r.get("rank") == e["rank"], None, None, f"got {r.get('mode')}, rank {r.get('rank')}, want {e['rank']}")]
    if mode != "values":
        Uf = arr(r["U"]); Vf = arr(r["V"])
        uc, vc = (m, n) if mode == "full" else (p, p)
        if Uf.shape != (m, uc) or Vf.shape != (n, vc):
            return out + [fail("U, V shapes by mode", f"got {Uf.shape}, {Vf.shape}")]
        R = A - Uf[:, :p] @ np.diag(s) @ Vf[:, :p].T
        rec = float(np.linalg.norm(R) / max(np.linalg.norm(A), np.finfo(float).tiny))
        thr = 100 * max(m, n) * U
        out.append(check("‖A − U·diag(s)·Vᵀ‖_F/‖A‖_F ≤ 100·max(m, n)·u, recomputed by the runner  [10.23 SV-5]", rec, thr))
        out.append(check("‖UᵀU − I‖_max, ‖VᵀV − I‖_max ≤ 100·max(m, n)·u, recomputed  [10.23 SV-5]", float(max(np.max(np.abs(Uf.T @ Uf - np.eye(uc))), np.max(np.abs(Vf.T @ Vf - np.eye(vc))))), thr))
        sign_ok = all(Uf[int(np.argmax(np.abs(Uf[:, k]))), k] >= 0 for k in range(p))
        out.append(("sign rule: largest-modulus entry of u_k positive  [10.23 SV-3]", bool(sign_ok), None, None, ""))
    return out


# ---------------------------------------------------------------- signal.design.butter (parity.yaml: T1)
def _cl(v):
    return np.array([complex(num(a), num(b)) for a, b in v], dtype=complex)


def _set_err(got, want):
    used = set(); worst = 0.0
    for g in got:
        j = min((j for j in range(len(want)) if j not in used), key=lambda j: abs(g - want[j])); used.add(j)
        worst = max(worst, abs(g - want[j]) / max(1.0, abs(want[j])))
    return worst


def rule_butter(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    z, p = _cl(r["z"]), _cl(r["p"]); k = float(num(r["k"]))
    if len(z) != len(e["z_true"]) or len(p) != len(e["p_true"]):
        return [fail("z, p counts", f"got {len(z)}, {len(p)}")]
    zt = np.array([complex(a, b) for a, b in e["z_true"]]); pt = np.array([complex(a, b) for a, b in e["p_true"]])
    err = max(_set_err(z, zt), _set_err(p, pt), abs(k - e["k_true"]) / abs(e["k_true"]))
    analog = e["analog"]; edges = e["edges"]
    if analog:
        H = lambda x: k * np.prod(x - z) / np.prod(x - p)
        pts = [1j * w for w in edges]
    else:
        S = arr(r["sos"]).reshape(-1, 6)
        H = lambda x: np.prod([np.polyval(s[2::-1], 1 / x) / np.polyval(s[:2:-1], 1 / x) for s in S])
        pts = [np.exp(1j * np.pi * w) for w in edges]
    gain = max(abs(abs(H(x)) ** 2 - 0.5) for x in pts)
    # b/a deviation recomputed by the runner from the returned b, a and z, p, k
    b = np.array([num(v) for v in r["b"]]); a = np.array([num(v) for v in r["a"]])
    grid = (1j * np.prod(edges) ** (1 / len(edges)) * 10 ** np.linspace(-2, 2, 64)) if analog else np.exp(1j * np.pi * (np.arange(64) + 0.5) / 64)
    Hz = np.array([k * np.prod(x - z) / np.prod(x - p) for x in grid])
    Hb = np.array([np.polyval(b, x) / np.polyval(a, x) if analog else np.polyval(b[::-1], 1 / x) / np.polyval(a[::-1], 1 / x) for x in grid])
    dev = float(np.max(np.abs(Hb - Hz)) / np.max(np.abs(Hz)))
    warned = any(w.get("code") == "W.NUMERICAL.ILL_CONDITIONED" for w in env.get("warnings") or [])
    return [check("z, p, k vs the exact construction (sets, relative)  [T1]", err, 1e-12),
            ("type, order, domain echo  [O-1]", r.get("type") == e["type"] and r.get("order") == req["order"] and r.get("domain") == ("analog" if analog else "digital"), None, None, f"got {r.get('type')}, {r.get('order')}, {r.get('domain')}"),
            check("|H(cutoff)|² = 1/2 at every edge, recomputed from the returned sos (digital) / zpk (analog)  [10.24 BW-5]", gain, 1e-9),
            ("W.NUMERICAL.ILL_CONDITIONED exactly when the b/a response deviates > 1e-8 (recomputed by the runner)  [10.24 BW-4]", warned == (dev > 1e-8), None, None, f"deviation {dev:.2e}, warned {warned}")]


# ---------------------------------------------------------------- signal.filter.filter (parity.yaml: T1)
def rule_filter(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    y = arr(r["y"])
    if list(y.shape) != e["y_shape"]:
        return [fail("y: shape of x", f"got {y.shape}, want {e['y_shape']}")]
    yt = np.array(e["y_true"]); zf = arr(r["zf"]).ravel(); zt = np.array(e["zf_true"])
    rad = e["max_pole_radius"]; amp = 1 / (1 - rad) if rad < 1 else len(yt)
    scale = max(float(np.max(np.abs(yt))), np.finfo(float).tiny)
    err = max(float(np.max(np.abs(y.ravel() - yt))), float(np.max(np.abs(zf - zt))) if zt.size else 0.0) / scale
    out = [check("y, zf vs the exact difference equation: ≤ 1e-13·max(1, 1/(1 − r))·max|y*|  [T1]", err, 1e-13 * max(1.0, amp))]
    if "b" in req and "zi" not in req:
        x = np.atleast_2d(arr(req["x"])); Y = np.atleast_2d(y)
        b = np.array(req["b"], float); a = np.array(req["a"], float); m = max(len(b), len(a))
        b = b / a[0]; a = a / a[0]; worst = 0.0
        for xc, yc in zip(x, Y):
            for n_ in range(len(xc)):
                terms = [a[i] * yc[n_ - i] for i in range(len(a)) if i <= n_] + [-b[i] * xc[n_ - i] for i in range(len(b)) if i <= n_]
                sc = math.fsum(abs(t) for t in terms)
                if sc:
                    worst = max(worst, abs(math.fsum(terms)) / sc)
        out.append(check("difference-equation residual of the returned y, recomputed by the runner  [10.25 FL-4]", worst, 10 * m * U))
    return out


# ---------------------------------------------------------------- nonlinear.root.fzero / nonlinear.system.fsolve (T1)
_PYNS = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan, "atan2": math.atan2,
         "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh, "exp": math.exp, "log": math.log, "log10": math.log10, "sqrt": math.sqrt,
         "abs": abs, "min": min, "max": max, "hypot": math.hypot, "sign": lambda v: (v > 0) - (v < 0), "pi": math.pi, "__builtins__": {}}


def _expr(src, names, params):
    """The runner's own evaluator for 3.15 expressions (independent of the implementation): Python floats."""
    code = compile(src.replace("^", "**"), "<aeoi-expr>", "eval")
    return lambda *xs: eval(code, dict(_PYNS), {**params, **dict(zip(names, xs))})


def rule_fzero(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    x = float(num(r["x"])); roots = e["roots_true"]
    err = min(abs(x - t) / (4 * np.finfo(float).eps * abs(t) + 1e-300) for t in roots)
    f = _expr(req["expression"], [req.get("variable", "x")], req.get("params", {}))
    lo, hi = (float(num(v)) for v in r["bracket"]["final"])
    flo, fhi = f(lo), f(hi)
    flagged = bool(case.get("expect_postcondition_failed"))
    searched = any(w.get("code") == "W.DOMAIN.BRACKET_SEARCHED" for w in env.get("warnings") or [])
    out = [("W.DOMAIN.BRACKET_SEARCHED exactly when only x0 was given  [10.26 FZ-1]", searched == ("x0" in req), None, None, f"warned {searched}"),
           ("final bracket encloses x and f changes sign across it, recomputed by the runner  [10.26 FZ-4]", lo <= x <= hi and (flo == 0 or fhi == 0 or (flo > 0) != (fhi > 0)), None, None, f"[{lo}, {hi}], f = {flo:.3e}, {fhi:.3e}")]
    if not flagged:
        out.append(check("x vs the nearest exact root: |Δ| ≤ 4ε|x*|  [T1]", err, 1.0))
    return out


def rule_fsolve(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    x = [float(num(v)) for v in r["x"]]
    alts = e.get("x_true_alternatives") or [e["x_true"]]
    err = min(max(abs(a - b) for a, b in zip(x, t)) / max(max(abs(v) for v in t), 1e-300) for t in alts)
    warned = any(w.get("code") == "W.NUMERICAL.ILL_CONDITIONED" for w in env.get("warnings") or [])
    F = [_expr(s_, req["unknowns"], req.get("params", {}))(*x) for s_ in req["equations"]]
    fr = [float(num(v)) for v in r["residual"]]
    fn = max(abs(v) for v in F)
    return [check("x vs the exact root: ‖Δ‖∞/‖x*‖∞ ≤ 1e-14 (1e-7 when flagged as a possibly multiple root)  [T1]", err, 1e-7 if warned else 1e-14),
            ("solution names echo unknowns  [O-1]", list(r.get("solution", {}).keys()) == req["unknowns"], None, None, ""),
            check("‖F(x)‖∞ recomputed by the runner ≤ 1e-10·(1 + ‖x‖∞) and equal to the returned residual  [10.27 FS-5]", max(fn / (1 + max(abs(v) for v in x)), max(abs(a - b) for a, b in zip(F, fr)) * 1e6), 1e-10)]


# ---------------------------------------------------------------- optim.* (v0.4.14)
def _bnd(v, n, default):
    return [default if v is None else (float("inf") if x == "Inf" else float("-inf") if x == "-Inf" else float(x)) for x in (v or [None] * n)]


def rule_linprog(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    c = np.array(req["c"], float); n = len(c); x = np.array([num(v) for v in r["x"]])
    A = np.array(req.get("A", []), float).reshape(-1, n); b = np.array(req.get("b", []), float)
    Ae = np.array(req.get("Aeq", []), float).reshape(-1, n); be = np.array(req.get("beq", []), float)
    lb = np.array(_bnd(req.get("lb"), n, float("-inf"))); ub = np.array(_bnd(req.get("ub"), n, float("inf")))
    L = r["lambda"]; li = np.array([num(v) for v in L["ineqlin"]]); le = np.array([num(v) for v in L["eqlin"]])
    llo = np.array([num(v) for v in L["lower"]]); lup = np.array([num(v) for v in L["upper"]])
    sc = max(1.0, float(np.max(np.abs(np.r_[b, be, c]))) if (b.size + be.size + c.size) else 1.0)
    prim = max([0.0] + list(A @ x - b) + list(np.abs(Ae @ x - be)) + list(lb - x) + list(x - ub)) / sc
    stat = float(np.max(np.abs(c + A.T @ li + Ae.T @ le - llo + lup))) / max(1.0, float(np.max(np.abs(c))))
    neg = float(max([0.0] + list(-li) + list(-llo) + list(-lup)))
    fe = abs(float(num(r["fval"])) - e["fval"]) / max(1.0, abs(e["fval"]))
    out = [check("fval vs HiGHS: |Δ| ≤ 1e-9·max(1, |f*|)  [T1]", fe, 1e-9),
           check("KKT recomputed by the runner from the request and the returned x, λ (feasibility, stationarity, λ ≥ 0)  [10.28 LP-4]", max(prim, stat, neg), 1e-8)]
    if e.get("unique"):
        want = np.array(e["x_exact"] if e.get("x_exact") else e["x_highs"])
        out.append(check("x vs the unique optimal vertex  [T1]", float(np.max(np.abs(x - want)) / max(1.0, np.max(np.abs(want)))), 1e-9))
    return out


def _im(o):
    """Real Matrix from inline dense or CSR/CSC encoding (the request may use sparse A/Aeq)."""
    if isinstance(o, dict) and "format" in o:
        m, n = o["shape"]
        fmt = o["format"]
        ip = o["indptr"]
        ix = o["indices"]
        data = [num(v) for v in o["data"]]
        a = np.zeros((m, n), float)
        if fmt == "csr":
            for i in range(m):
                for k in range(ip[i], ip[i + 1]):
                    a[i, ix[k]] += data[k]
        else:
            for j in range(n):
                for k in range(ip[j], ip[j + 1]):
                    a[ix[k], j] += data[k]
        return a
    return arr(o).astype(float)


def _ivec(o, n, default):
    if o is None:
        return np.full(n, default, float)
    return arr(o).astype(float).ravel()


def _strip_leading(x):
    x = np.asarray(x, float).ravel()
    k = 0
    while k < len(x) - 1 and x[k] == 0.0:
        k += 1
    return x[k:], k


def _groups_from_sizes(p):
    """Group sizes of consecutive *exactly equal* poles (the contract for repeated poles)."""
    out = []
    i = 0
    p = list(p)
    while i < len(p):
        j = i + 1
        while j < len(p) and p[j] == p[i]:
            j += 1
        out.append(j - i)
        i = j
    return out


def _groups_from_multiplicity(m):
    """Expected group sizes from the golden multiplicity-per-entry list."""
    out = []
    i = 0
    m = list(m)
    while i < len(m):
        k = int(m[i])
        if k < 1 or i + k > len(m) or any(int(x) != k for x in m[i:i + k]):
            return None
        out.append(k)
        i += k
    return out


def rule_deconv(case, env, manifest, req=None, expected=None):
    """fit.poly.deconv: lengths, exact reconstruction, truth, leading-zero warning."""
    req = req or case["request"]
    e = expected or case["expected"]
    r = env["result"]
    u = arr(req["u"]).astype(float).ravel()
    v = arr(req["v"]).astype(float).ravel()
    # MATLAB lengths (author 2026-12-16, v0.4.63): u keeps its leading zeros; only v is stripped.
    us = u
    vs, kv = _strip_leading(v)
    q = arr(r["q"]).astype(float).ravel()
    rem = arr(r["r"]).astype(float).ravel()
    m, n = len(us), len(vs)
    q_len = 1 if m < n else m - n + 1
    codes = [w.get("code") for w in (env.get("warnings") or [])]
    claims = (env.get("trust") or {}).get("checks") or {}
    want_warn = kv > 0
    out = [
        ("q length = max(1, len(u) − len(stripped v) + 1), MATLAB  [10.89 DV-2]", len(q) == q_len, None, None, f"got {len(q)}, want {q_len}"),
        ("r length = len(u) (MATLAB; u keeps its leading zeros)  [10.89 DV-2]", len(rem) == m, None, None, f"got {len(rem)}, want {m}"),
        ("q and r finite  [10.89 DV-5]", bool(np.all(np.isfinite(q)) and np.all(np.isfinite(rem))), None, None, "non-finite coefficient"),
        ("leading-zero warning exactly when a leading exact 0 of v was removed  [10.89 DV-1, T-6]", (("W.VALIDATION.LEADING_ZEROS_STRIPPED" in codes) == want_warn), None, None, f"removed v={kv}; warnings={codes}"),
    ]
    if m < n:
        rec = max([0.0] + [abs(rem[i] - us[i]) for i in range(min(m, len(rem)))])
        if len(q) and np.any(q != 0.0):
            rec = float("inf")
        scale = max(1.0, float(np.max(np.abs(us))) if m else 0.0)
    else:
        conv = np.zeros(m, float)
        for i, vi in enumerate(vs):
            for j, qj in enumerate(q):
                if i + j < m:
                    conv[i + j] += vi * qj
        rec = float(np.max(np.abs(conv[:m] + rem[:m] - us[:m]))) if m else 0.0
        scale = max(1.0, float(np.max(np.abs(us))) if m else 0.0, float(np.max(np.abs(vs))) * float(np.max(np.abs(q))) if len(q) else 0.0)
    out.append(check("reconstruction: conv(v,q) + r = u, recomputed by the runner  [10.89 DC-4]", rec / scale, 1e-9))
    if "q_ref" in e and len(q) == len(e["q_ref"]):
        qref = np.asarray(e["q_ref"], float)
        out.append(check("q vs golden truth  [10.89 DC-3]", float(np.max(np.abs(q - qref))) / max(1.0, float(np.max(np.abs(qref)))) if len(q) else 0.0, 1e-8))
    if "r_ref" in e and len(rem) == len(e["r_ref"]):
        rref = np.asarray(e["r_ref"], float)
        out.append(check("r vs golden truth  [10.89 DC-3]", float(np.max(np.abs(rem - rref))) / max(1.0, float(np.max(np.abs(rref)))) if len(rem) else 0.0, 1e-8))
    out += [
        ("reconstruction_small = true  [10.89 DC-5]", claims.get("reconstruction_small") is True, None, None, f"got {claims.get('reconstruction_small')}"),
        ("all_finite = true  [10.89 DC-5]", claims.get("all_finite") is True, None, None, f"got {claims.get('all_finite')}"),
        ("claim verified  [10.89 DC-5]", ((env.get("receipt") or {}).get("evidence") or {}).get("claim") == "verified", None, None, "claim is not verified"),
    ]
    return out


def rule_residue(case, env, manifest, req=None, expected=None):
    """fit.poly.residue: ordering/grouping (MATLAB mpoles), componentwise truth, reconstruction identity."""
    req = req or case["request"]
    e = expected or case["expected"]
    r = env["result"]
    b = arr(req["b"]).astype(float).ravel()
    a = arr(req["a"]).astype(float).ravel()
    bs, kb = _strip_leading(b)
    as_, ka = _strip_leading(a)
    pp = arr(r["p"])
    rr = arr(r["r"])
    kk = arr(r["k"]).astype(float).ravel()
    pref = arr(e["p_ref"])
    rref = arr(e["r_ref"])
    kref = np.asarray(e["k_ref"], float).ravel()
    mult = [int(x) for x in e["multiplicity"]]
    ref_groups = _groups_from_multiplicity(mult)
    out_groups = _groups_from_sizes(pp)
    codes = [w.get("code") for w in (env.get("warnings") or [])]
    claims = (env.get("trust") or {}).get("checks") or {}
    flagged = bool(case.get("expect_postcondition_failed"))
    out = [
        ("r, p and k have the same pole count  [10.88 RS-2]", len(rr) == len(pp) == len(pref), None, None, f"r={len(rr)}, p={len(pp)}, ref={len(pref)}"),
        ("r/p/k finite  [10.88 RS-5]", bool(np.all(np.isfinite(rr)) and np.all(np.isfinite(pp)) and np.all(np.isfinite(kk))), None, None, "non-finite output"),
        ("pole grouping (same p repeated, residues low-to-high)  [10.88 RS-3]", out_groups == ref_groups, None, None, f"got group sizes {out_groups}, want {ref_groups}"),
        ("leading-zero warning exactly when a leading exact 0 was removed  [10.88 RS-1, T-6]", (("W.VALIDATION.LEADING_ZEROS_STRIPPED" in codes) == (kb > 0 or ka > 0)), None, None, f"removed b={kb}, a={ka}; warnings={codes}"),
    ]
    if len(rr) != len(pp) or len(pp) != len(pref) or len(kk) != len(kref) or out_groups != ref_groups:
        return out
    if flagged:
        # v0.4.63: nearby distinct poles that MATLAB's grouping (relative 1e-3) merges into one repeated
        # pole; the model denominator no longer matches A, so the reconstruction check must fail honestly.
        out += [
            ("grouped near-repeated case: reconstruction_small = false  [10.88 RE-4]", claims.get("reconstruction_small") is False, None, None, f"got {claims.get('reconstruction_small')}"),
            ("grouped near-repeated case: claim unverified  [10.88 RE-4]", ((env.get("receipt") or {}).get("evidence") or {}).get("claim") == "unverified", None, None, "claim is not unverified"),
            ("grouped near-repeated case: r/p/k still returned  [10.88 RE-4]", len(rr) > 0 and len(pp) > 0, None, None, "no result returned"),
        ]
        return out
    out += [
        ("reconstruction_small = true  [10.88 RE-4]", claims.get("reconstruction_small") is True, None, None, f"got {claims.get('reconstruction_small')}"),
        ("all_finite = true  [10.88 RE-4]", claims.get("all_finite") is True, None, None, f"got {claims.get('all_finite')}"),
        ("claim verified  [10.88 RE-4]", ((env.get("receipt") or {}).get("evidence") or {}).get("claim") == "verified", None, None, "claim is not verified"),
    ]
    # p / r / k against the mpmath truth, componentwise (author 2026-12-16, v0.4.63): every residue is used
    # on its own (one mode of the response), so each must be accurate relative to itself; the floor
    # 1e-12·max|ref| only keeps exact zeros comparable.
    def cmp(actual, ref):
        if len(actual) == 0:
            return 0.0
        ref = np.asarray(ref)
        floor = 1e-12 * float(np.max(np.abs(ref))) if len(ref) else 0.0
        denom = np.maximum(np.abs(ref), max(floor, 1e-300))
        return float(np.max(np.abs(np.asarray(actual) - ref) / denom))
    out += [
        check("p vs golden truth (componentwise)  [10.88 RE-4]", cmp(pp, pref), 1e-8),
        check("r vs golden truth (componentwise)  [10.88 RE-4]", cmp(rr, rref), 1e-8),
        check("k vs golden truth (componentwise)  [10.88 RE-4]", cmp(kk, kref), 1e-8),
    ]
    # Independent re-evaluation of B/A = Σ r_i/(s−p_i)^k + k(s) at generic points.
    worst = 0.0
    for s in [0.37 + 0.11j, -2.3 + 1.7j, 3.1 - 0.9j]:
        den = np.polyval(as_, s)
        if abs(den) < 1e-14 * max(1.0, float(np.max(np.abs(as_)))):
            continue
        lhs = np.polyval(bs, s) / den
        rhs = 0j
        i = 0
        for m0 in ref_groups:
            p0 = pp[i]
            for power in range(1, m0 + 1):
                rhs += rr[i + power - 1] / (s - p0) ** power
            i += m0
        if len(kk):
            rhs += np.polyval(kk, s)
        worst = max(worst, float(abs(lhs - rhs) / max(1.0, abs(lhs))))
    out.append(check("rational reconstruction B/A = Σ r/(s−p)^k + k(s), recomputed by the runner  [10.88 RS-5]", worst, 1e-7))
    return out


def rule_intlinprog(case, env, manifest, req=None, expected=None):
    """optim.linear.intlinprog: feasibility / integrality / gap / fixed truth; flagged limits."""
    req = req or case["request"]
    e = expected or case["expected"]
    r = env["result"]
    claims = (env.get("trust") or {}).get("checks") or {}
    f = arr(req["f"]).astype(float).ravel()
    n = len(f)
    x = arr(r["x"]).astype(float).ravel()
    intcon = [int(round(v)) - 1 for v in arr(req["intcon"]).astype(float).ravel()]
    A = _im(req["A"]) if req.get("A") is not None else np.zeros((0, n))
    b = arr(req["b"]).astype(float).ravel() if req.get("b") is not None else np.zeros(0)
    Ae = _im(req["Aeq"]) if req.get("Aeq") is not None else np.zeros((0, n))
    be = arr(req["beq"]).astype(float).ravel() if req.get("beq") is not None else np.zeros(0)
    lb = _ivec(req.get("lb"), n, -np.inf)
    ub = _ivec(req.get("ub"), n, np.inf)
    fval = num(r["fval"])
    rel = num(r["relative_gap"])
    absg = num(r["absolute_gap"])
    t_int = num(r["integer_tolerance"])
    t_gap = num(r["relative_gap_tolerance"])
    xmax = float(np.max(np.abs(x))) if n else 0.0

    def row_scale(row, rhs):
        return max(1.0, abs(float(rhs)), float(np.max(np.abs(row))) * xmax if row.size else 0.0)

    prim = 0.0
    for row, rhs in zip(A, b):
        prim = max(prim, max(0.0, float(row @ x) - float(rhs)) / row_scale(row, rhs))
    for row, rhs in zip(Ae, be):
        prim = max(prim, abs(float(row @ x) - float(rhs)) / row_scale(row, rhs))
    for j in range(n):
        if np.isfinite(lb[j]):
            prim = max(prim, max(0.0, lb[j] - x[j]) / max(1.0, abs(lb[j]), abs(x[j])))
        if np.isfinite(ub[j]):
            prim = max(prim, max(0.0, x[j] - ub[j]) / max(1.0, abs(ub[j]), abs(x[j])))
    iv = max([0.0] + [abs(x[j] - round(x[j])) for j in intcon])
    fv = float(np.dot(f, x))
    out = [
        ("intcon echoes the request (1-based)  [10.87 IL-1, O-1]", [int(v) for v in r.get("intcon", [])] == [j + 1 for j in intcon], None, None, f"got {r.get('intcon')}"),
        ("integer_tolerance echoes the request/default  [10.87 IL-3]", abs(t_int - float(req.get("integer_tolerance", 1e-5))) <= 1e-15, None, None, f"got {t_int}"),
        ("relative_gap_tolerance echoes the request/default  [10.87 IL-3]", abs(t_gap - float(req.get("relative_gap_tolerance", 1e-4))) <= 1e-15, None, None, f"got {t_gap}"),
        ("max_nodes echoes the request/default  [10.87 IL-3]", int(r.get("max_nodes", -1)) == int(req.get("max_nodes", 10_000_000)), None, None, f"got {r.get('max_nodes')}"),
        ("bounds_used echoes the effective request bounds  [10.87 IL-1]", bool(np.array_equal(arr(r["bounds_used"]["lb"]).astype(float).ravel(), lb) and np.array_equal(arr(r["bounds_used"]["ub"]).astype(float).ravel(), ub)), None, None, "bounds_used differs"),
        check("fval = fᵀx, recomputed by the runner  [10.87 IL-4]", abs(fval - fv) / max(1.0, abs(fv)), 1e-9),
        check("primal feasibility recomputed by the runner from the request and returned x  [10.87 IL-4]", prim, 1e-8),
        check("integer feasibility of x[intcon] within integer_tolerance  [10.87 IL-4]", iv, t_int),
        ("absolute_gap ≥ 0  [10.87 IL-5]", absg >= 0.0, None, None, f"got {absg}"),
        check("relative_gap = absolute_gap / (|fval| + 1)  [10.87 IL-5]", abs(rel - absg / (abs(fval) + 1.0)) / max(1.0, abs(rel)), 1e-12),
        ("nodes ≥ 1 and ≤ max_nodes  [10.87 IL-6]", 1 <= int(r.get("nodes", 0)) <= int(r.get("max_nodes", 0)), None, None, f"nodes={r.get('nodes')}, max_nodes={r.get('max_nodes')}"),
        ("lp_iterations ≥ 0  [10.87 IL-6]", int(r.get("lp_iterations", -1)) >= 0, None, None, f"got {r.get('lp_iterations')}"),
    ]
    flagged = bool(case.get("expect_postcondition_failed"))
    if flagged:
        out += [
            ("limit case: optimal=false and proven_optimal=false  [10.87 IL-6, E-11]", r["optimal"] is False and claims.get("proven_optimal") is False, None, None, f"optimal={r.get('optimal')}, proven={claims.get('proven_optimal')}"),
            ("limit case: relative_gap > relative_gap_tolerance  [10.87 IL-6]", rel > t_gap, None, None, f"gap={rel}, tol={t_gap}"),
        ]
        if "limit_reason" in e:
            out.append(("limit reason echo  [10.87 IL-6]", (env.get("trust") or {}).get("convergence", {}).get("reason") == e["limit_reason"], None, None, f"got {(env.get('trust') or {}).get('convergence', {}).get('reason')}"))
    else:
        out += [
            ("optimal=true on a non-flagged case  [10.87 IL-5]", r["optimal"] is True, None, None, f"optimal={r.get('optimal')}"),
            check("relative_gap ≤ relative_gap_tolerance when optimal=true  [10.87 IL-5]", rel, t_gap),
            ("proven_optimal agrees with optimal  [10.87 IL-5, E-11]", claims.get("proven_optimal") == r["optimal"], None, None, f"proven={claims.get('proven_optimal')}, optimal={r.get('optimal')}"),
        ]
        if "fval_opt" in e:
            fstar = float(e["fval_opt"])
            scale = max(1.0, abs(fstar))
            upper_tol = t_gap * max(1.0, abs(fval)) + 1e-9 * scale
            lower_tol = t_int * float(np.sum(np.abs(f))) + 1e-9 * scale
            out += [
                check("fval vs golden optimum: fval ≤ f* + relative_gap_tolerance·(|fval|+1)  [10.87 IL-5]", max(0.0, fval - fstar), upper_tol),
                check("fval vs golden optimum: fval ≥ f* − integer_tolerance·Σ|f|  [10.87 IL-5]", max(0.0, fstar - fval), lower_tol),
            ]
    return out


def rule_fmincon(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    names = req["unknowns"]; P = req.get("params", {}); x = np.array([num(v) for v in r["x"]], float); n = len(x)
    want = np.array(e["x_exact"] if e.get("x_exact") else e["x_slsqp"])
    ex = float(np.max(np.abs(x - want)) / max(1.0, np.max(np.abs(want))))
    gi = [_expr(s_, names, P) for s_ in req.get("nonlinear_ineq", [])]; ge = [_expr(s_, names, P) for s_ in req.get("nonlinear_eq", [])]
    lb = _bnd(req.get("lb"), n, float("-inf")); ub = _bnd(req.get("ub"), n, float("inf"))
    viol = max([0.0] + [g(*x) for g in gi] + [abs(h(*x)) for h in ge] + [lb[j] - x[j] for j in range(n)] + [x[j] - ub[j] for j in range(n)]
               + [float(np.dot(row, x) - bi) for row, bi in zip(req.get("A", []), req.get("b", []))] + [abs(float(np.dot(row, x) - bi)) for row, bi in zip(req.get("Aeq", []), req.get("beq", []))])
    # stationarity of the Lagrangian with central differences
    f = _expr(req["objective"], names, P); L = r["lambda"]
    lam = [float(num(v)) for v in L["ineqnonlin"]]; nu = [float(num(v)) for v in L["eqnonlin"]]
    li = [float(num(v)) for v in L["ineqlin"]]; le = [float(num(v)) for v in L["eqlin"]]
    lo = [float(num(v)) for v in L["lower"]]; up = [float(num(v)) for v in L["upper"]]
    def grad(fun):
        g = []
        for j in range(n):
            h = 1e-6 * max(1.0, abs(x[j])); xp = x.copy(); xm = x.copy(); xp[j] += h; xm[j] -= h
            g.append((fun(*xp) - fun(*xm)) / (2 * h))
        return np.array(g)
    gl = grad(f)
    for l, g in zip(lam, gi): gl = gl + l * grad(g)
    for l, h in zip(nu, ge): gl = gl + l * grad(h)
    for l, row in zip(li, req.get("A", [])): gl = gl + l * np.array(row)
    for l, row in zip(le, req.get("Aeq", [])): gl = gl + l * np.array(row)
    gl = gl - np.array(lo) + np.array(up)
    stat = float(np.max(np.abs(gl))) / max(1.0, float(np.max(np.abs(grad(f)))))
    return [check("x vs the analytic optimum (else SLSQP): ≤ 1e-6 relative  [T2]", ex, 1e-6),
            check("constraint violation recomputed by the runner (own evaluator)  [10.29 FC-5]", viol, 1e-7),
            check("Lagrangian stationarity with the returned multipliers, central differences  [10.29 FC-5]", stat, 1e-5)]


def rule_fminsearch(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    names = req["unknowns"]; f = _expr(req["objective"], names, req.get("params", {}))
    x = [float(num(v)) for v in r["x"]]; want = e["x_exact"]; tx = req.get("tol_x", 1e-4); tf = req.get("tol_fun", 1e-4)
    ex = max(abs(a - b) for a, b in zip(x, want)) / max(1.0, max(abs(v) for v in want))
    fx = f(*x); worst = 0.0
    for j in range(len(x)):
        h = tx * max(1.0, abs(x[j]))
        for sg in (-1, 1):
            y = list(x); y[j] += sg * h; worst = max(worst, fx - f(*y))
    return [check("x vs the analytic optimum: ≤ 10·tol_x relative  [T3]", ex, 10 * tx),
            check("probe recomputed by the runner: f(x) ≤ f(x ± h·e_j) + tol_fun  [10.30 NM-4]", worst, tf)]


# ---------------------------------------------------------------- stats.regression.regress (v0.4.50, 10.77)
def _f(v):
    if isinstance(v, str):
        return {"NaN": np.nan, "Inf": np.inf, "-Inf": -np.inf}[v]
    return float(v)


def rule_regress(case, env, manifest, req=None, expected=None):
    from scipy import stats as st
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    X = np.atleast_2d(arr(req["X"]).T).T if np.ndim(arr(req["X"])) == 1 else arr(req["X"])
    y = arr(req["y"]).ravel(); p = X.shape[1]
    rows = [i for i in range(len(y)) if np.isfinite(y[i]) and np.all(np.isfinite(X[i]))]
    D = np.sqrt((X[rows] ** 2).sum(axis=0))
    b = arr(r["b"]).ravel(); bw = np.array([_f(v) for v in e["b"]])
    eb = float(np.linalg.norm(D * (b - bw)) / np.linalg.norm(D * bw))
    # suite bound: the least-squares perturbation bound with κ₂(X·D⁻¹) computed here (numpy SVD), not the implementation's
    sv = np.linalg.svd(X[rows] / D, compute_uv=False); kap = float(sv[0] / sv[-1])
    rnw = float(np.linalg.norm([_f(v) for v in e["r"] if v != "NaN"]))
    tol_b = max(1e-12, 10 * U * (kap + kap * kap * rnw / (np.sqrt(p) * np.linalg.norm(D * bw))))
    out = [check("b vs the 50-digit truth: ‖D(b − b*)‖/‖D·b*‖ ≤ max(1e-12, 10u(κ + κ²‖r‖/(‖X·D⁻¹‖_F‖Db‖)))  [RG-2, T1]", eb, tol_b),
           ("dof, rows_used, alpha echo  [RG-5]", r.get("dof") == e["dof"] and r.get("rows_used") == e["rows_used"] and r.get("alpha") == req.get("alpha", 0.05), None, None, f"{r.get('dof')} {r.get('rows_used')} {r.get('alpha')}")]
    unresolved = "expect_postcondition_failed" in case
    if unresolved:
        return out + [("statistics_resolved = false on an exact fit  [RG-6]", env["trust"]["checks"].get("statistics_resolved") is False, None, None, "")]
    rr = arr(r["r"]).ravel(); rw = np.array([_f(v) for v in e["r"]])
    rscale = float(np.nanmax(np.abs(rw))) or 1.0
    def rel(g, w, floor):
        g = np.asarray(g, float).ravel(); w = np.asarray(w, float).ravel()
        if not np.array_equal(np.isnan(g), np.isnan(w)):
            return np.inf
        m = np.isfinite(w)
        return float(np.max(np.abs(g[m] - w[m]) / np.maximum(np.abs(w[m]), floor))) if m.any() else 0.0
    se = arr(r["std_errors"]).ravel()
    for name, g, w, tol, floor in [("std_errors", se, e["std_errors"], 1e-9, 1e-300), ("p_values", arr(r["p_values"]), e["p_values"], 1e-8, 1e-300),
                                   ("r", rr, rw, 1e-9, rscale), ("rint", arr(r["rint"]), e["rint"], 1e-9, rscale)]:
        out.append(check(f"{name} vs the truth: relative ≤ {tol:g}  [RG-3, RG-4]", rel(g, [_f(v) for v in w] if not isinstance(w, np.ndarray) else w, floor), tol))
    st_ = r["stats"]
    out.append(check("R², F, p_F, σ̂² vs the truth  [RG-5]", max(abs(_f(st_["r_squared"]) - _f(e["r_squared"])),
               rel([_f(st_[k]) for k in ("f_statistic", "f_p_value", "error_variance")], [_f(e[k]) for k in ("f_statistic", "f_p_value", "error_variance")], 1e-300) / 1e3), 1e-11))
    # independent: bint and t from the returned b and se with scipy's t quantile; R² from y and the returned r
    nu = e["dof"]; tq = st.t.ppf(1 - req.get("alpha", 0.05) / 2, nu)
    bint = arr(r["bint"]).reshape(p, 2)
    eb2 = float(np.max(np.abs(bint - np.column_stack([b - tq * se, b + tq * se])) / np.maximum(np.abs(tq * se), 1e-300)[:, None]))
    yu = y[rows]; ru = rr[rows]
    r2 = 1 - float(np.sum(ru ** 2) / np.sum((yu - yu.mean()) ** 2))
    out += [check("bint = b ± t_{1−α/2,ν}·se, t quantile from scipy (recomputed)  [RG-3]", eb2, 1e-9),
            check("R² = 1 − Σr²/Σ(y − ȳ)² from the returned residuals (recomputed)  [RG-5]", abs(r2 - _f(st_["r_squared"])), 1e-10)]
    return out


def _fitlm_rel(g, w, floor=1e-300):
    g = np.asarray(g, dtype=float).ravel(); w = np.asarray(w, dtype=float).ravel()
    if g.shape != w.shape:
        return float("inf")
    if not np.array_equal(np.isnan(g), np.isnan(w)):
        return float("inf")
    fin = np.isfinite(w)
    if not np.array_equal(g[~fin & ~np.isnan(w)], w[~fin & ~np.isnan(w)]):
        return float("inf")
    if not fin.any():
        return 0.0
    return float(np.max(np.abs(g[fin] - w[fin]) / np.maximum(np.abs(w[fin]), floor)))


def rule_fitlm(case, env, manifest, req=None, expected=None):
    """stats.regression.fitlm: b against the 60-digit truth with the suite's perturbation bound,
    inference/summary fields against the 60-digit truth, and echoes; exact-fit cases only check the
    flagged postcondition and b."""
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    y = arr(req["y"]).ravel()
    X = arr(req["X"])
    if X.ndim == 1:
        X = X.reshape(-1, 1)
    intercept = req.get("intercept", True)
    rows = [i for i in range(len(y)) if np.isfinite(y[i]) and np.all(np.isfinite(X[i]))]
    yu, Xu = y[rows], X[rows]
    V = np.column_stack([np.ones(len(rows)), Xu]) if intercept else Xu
    p_est = V.shape[1]
    D = np.sqrt((V ** 2).sum(axis=0))
    b = arr(r["b"]).ravel()
    bw = np.array([_f(v) for v in e["b"]])
    bden = float(np.linalg.norm(D * bw))
    rnw = float(np.linalg.norm(V @ bw - yu))
    sv = np.linalg.svd(V / D, compute_uv=False)
    kap = float(sv[0] / sv[-1]) if sv[-1] > 0 else float("inf")
    tol_b = max(1e-12, 10 * U * (kap + kap * kap * rnw / max(np.sqrt(p_est) * bden, np.finfo(float).tiny)))
    eb = float(np.linalg.norm(D * (b - bw)) / max(bden, np.finfo(float).tiny))
    out = [check("b vs the 60-digit truth: ‖D(b − b*)‖/‖D·b*‖ ≤ max(1e-12, 10u(κ + κ²‖r*‖/(√p‖D·b*‖)))  [10.86 FL-2, T1]", eb, tol_b)]
    echo = r.get("terms") == e["terms"] and r.get("has_intercept") == e["has_intercept"] and r.get("dof") == e["dof"] \
        and r.get("n_parameters") == e["n_parameters"] and r.get("rows_used") == e["rows_used"] and r.get("skipped_rows") == e["skipped_rows"]
    out.append(("terms, has_intercept, dof, n_parameters, rows_used, skipped_rows echo the reference  [10.86 FL-6]", bool(echo), None, None, ""))
    unresolved = "expect_postcondition_failed" in case
    if unresolved:
        out.append(("statistics_resolved = false on an exact/ill-conditioned fit  [10.86 FL-7]", env["trust"]["checks"].get("statistics_resolved") is False, None, None, ""))
        if case.get("expect_warning"):
            codes = [w["code"] for w in env.get("warnings", [])]
            out.append((f"expected warning {case['expect_warning']}  [10.86 FL-7]", case["expect_warning"] in codes, None, None, f"warnings: {codes}"))
        return out
    stol = float(e.get("stat_tolerance", 1e-9))
    checks = [
        ("std_errors", arr(r["std_errors"]), np.array([_f(v) for v in e["std_errors"]]), stol, 1e-300),
        ("t", arr(r["t"]), np.array([_f(v) for v in e["t"]]), stol, 1e-300),
        ("p_values", arr(r["p_values"]), np.array([_f(v) for v in e["p_values"]]), max(stol, 1e-8), 1e-300),
        ("r_squared", [_f(r["r_squared"])], [_f(e["r_squared"])], max(stol, 1e-9), 1.0),
        ("adjusted_r_squared", [_f(r["adjusted_r_squared"])], [_f(e["adjusted_r_squared"])], max(stol, 1e-9), 1.0),
        ("rmse", [_f(r["rmse"])], [_f(e["rmse"])], max(stol, 1e-9), 1e-300),
        ("sse", [_f(r["sse"])], [_f(e["sse"])], max(stol, 1e-9), 1e-300),
        ("sst", [_f(r["sst"])], [_f(e["sst"])], max(stol, 1e-9), 1e-300),
        ("ssr", [_f(r["ssr"])], [_f(e["ssr"])], max(stol, 1e-9), 1e-300),
        ("f_statistic", [_f(r["f_statistic"])], [_f(e["f_statistic"])], max(stol, 1e-9), 1e-300),
        ("f_p_value", [_f(r["f_p_value"])], [_f(e["f_p_value"])], max(stol, 1e-8), 1e-300),
    ]
    for name, g, w, tol, floor in checks:
        out.append(check(f"{name} vs the 60-digit truth: relative ≤ {tol:g}  [10.86 FL-3, FL-4, FL-5]", _fitlm_rel(g, w, floor), tol))
    if case.get("expect_warning"):
        codes = [w["code"] for w in env.get("warnings", [])]
        out.append((f"expected warning {case['expect_warning']}  [10.86 FL-6]", case["expect_warning"] in codes, None, None, f"warnings: {codes}"))
    return out


# ---------------------------------------------------------------- stats.distribution.eval (v0.4.51, 10.79)
def _scipy_law(name, prm):
    from scipy import stats as st
    return {"normal": lambda: st.norm(prm.get("mu", 0), prm.get("sigma", 1)), "t": lambda: st.t(prm["nu"]), "chi2": lambda: st.chi2(prm["nu"]),
            "f": lambda: st.f(prm["nu1"], prm["nu2"]), "exponential": lambda: st.expon(scale=prm.get("mu", 1)),
            "gamma": lambda: st.gamma(prm["a"], scale=prm.get("b", 1)), "beta": lambda: st.beta(prm["a"], prm["b"]),
            "binomial": lambda: st.binom(int(prm["n"]), prm["p"]), "poisson": lambda: st.poisson(prm["lambda"])}[name]()


def _relv(g, w, floor=1e-290):
    g = np.asarray(g, float).ravel(); w = np.asarray(w, float).ravel()
    if g.shape != w.shape:
        return np.inf
    fin = np.isfinite(w)
    if not np.array_equal(np.isnan(g), np.isnan(w)) or not np.array_equal(g[~fin & ~np.isnan(w)], w[~fin & ~np.isnan(w)]):
        return np.inf
    return float(np.max(np.abs(g[fin] - w[fin]) / np.maximum(np.abs(w[fin]), floor))) if fin.any() else 0.0


def rule_distribution(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    name, fn = req["distribution"], req["function"]; prm = req.get("parameters") or {}
    upper = req.get("tail", "lower") == "upper"
    disc = name in ("binomial", "poisson")
    got = arr(r["values"]).ravel(); want = np.array([_f(v) for v in e["values"]])
    tol = 4e-14 if fn == "inv" else 2e-13
    out = [check(f"values vs the 40-digit truth: relative ≤ {tol:g} (below 1e-290 absolute)  [DF-3, DF-4, T1]", _relv(got, want), tol)]
    if fn == "inv" and disc:
        out.append(("discrete quantiles are integers, equal to the truth  [DF-5]", bool(np.array_equal(got, want)), None, None, f"{got} vs {want}"))
    # independent: scipy.stats recomputes every value; for inv, the returned x maps back to p through scipy's cdf / sf
    law = _scipy_law(name, prm); xin = np.array([_f(v) for v in (arr(req["p" if fn == "inv" else "x"]).ravel())], float)
    with np.errstate(all="ignore"):
        if fn == "pdf":
            ref = law.pmf(xin) if disc else law.pdf(xin)
        elif fn == "cdf":
            ref = law.sf(xin) if upper else law.cdf(xin)
        else:
            ref = law.isf(xin) if upper else law.ppf(xin)
    m = np.isfinite(ref) & np.isfinite(got) & (np.abs(ref) > 1e-290)
    if fn == "inv" and disc:
        m &= xin > 0  # scipy's discrete ppf(0) is the support's start minus one
    # symmetric quantiles at p = 1/2 are exactly 0; scipy may return a rounding-level 1e-17 instead.
    # Use a mixed absolute/relative criterion (1e-12 + 1e-9·|ref|) so the cross-check does not reject
    # a correct exact zero because the relative error happens to be 1.0.
    lim = 1e-12 + 1e-9 * np.abs(ref[m])
    out.append(check("values vs scipy.stats (recomputed): |Δ| ≤ 1e-12 + 1e-9·|ref|  [DF-3]",
                     float(np.max(np.abs(got[m] - ref[m]) / lim)) if m.any() else 0.0, 1.0))
    if fn == "inv" and not disc:
        inner = (xin > 0) & (xin < 1) & np.isfinite(got)
        if inner.any():
            back = law.sf(got[inner]) if upper else law.cdf(got[inner])
            dens = law.pdf(got[inner])
            # |F(x̂) − p| ≤ 1e-9·p + pdf·|x̂|·1e-12: a relative error of 1e-12 in x̂ moves F by pdf·|x̂|·1e-12
            err = np.abs(back - xin[inner]) / (1e-9 * xin[inner] + dens * np.abs(got[inner]) * 1e-12 + 1e-300)
            out.append(check("F(x̂) = p through scipy's cdf / sf (recomputed)  [DF-5]", float(np.max(err)), 1.0))
    out.append(("function, tail and discrete echo  [DF-2]", r.get("discrete") == disc and r.get("tail") == (None if fn == "pdf" else ("upper" if upper else "lower")) and r.get("function") == (("pmf" if disc else "pdf") if fn == "pdf" else fn),
                None, None, f"{r.get('function')} {r.get('tail')} {r.get('discrete')}"))
    return out


# ---------------------------------------------------------------- stats.test.ttest (v0.4.51, 10.80)
def rule_ttest(case, env, manifest, req=None, expected=None):
    from scipy import stats as st
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    out = []
    est = _f(e["estimate"]); ci_w = [_f(v) for v in e["ci"]]
    half = max((abs(c - est) for c in ci_w if np.isfinite(c)), default=0.0)
    def rel(k, g, w, tol):
        g = np.array([_f(v) for v in (g if isinstance(g, list) else [g])]); w = np.array([_f(v) for v in (w if isinstance(w, list) else [w])])
        if k == "ci":
            fin = np.isfinite(w)
            if not np.array_equal(g[~fin], w[~fin]):
                return check(f"{k} vs the truth  [TT-3]", np.inf, tol)
            return check(f"ci vs the truth: relative ≤ {tol:g} of max(|end|, half-width)  [TT-4]", float(np.max(np.abs(g[fin] - w[fin]) / np.maximum(np.abs(w[fin]), half))) if fin.any() else 0.0, tol)
        return check(f"{k} vs the 40-digit truth: relative ≤ {tol:g}  [TT-3]", _relv(g, w, 1e-300), tol)
    for k, tol in [("p", 1e-11), ("tstat", 1e-12), ("df", 1e-13), ("estimate", 1e-13), ("sd", 1e-13), ("ci", 1e-12)]:
        out.append(rel(k, r[k], e[k], tol))
    out.append(("h, n and test exactly  [TT-1, TT-5]", r.get("h") == e["h"] and r.get("n") == e["n"] and r.get("test") == e["test"], None, None, f"{r.get('h')} {r.get('n')} {r.get('test')}"))
    # independent: t and p from scipy.stats on the request's data
    x = np.array([_f(v) for v in arr(req["x"]).ravel()]); y = np.array([_f(v) for v in arr(req["y"]).ravel()]) if "y" in req else None
    alt = {"both": "two-sided", "right": "greater", "left": "less"}[req.get("tail", "both")]
    kind = e["test"]
    with np.errstate(all="ignore"):
        if kind == "two_sample":
            ref = st.ttest_ind(x[~np.isnan(x)], y[~np.isnan(y)], equal_var=req.get("vartype", "equal") != "unequal", alternative=alt)
        elif kind == "paired":
            keep = ~np.isnan(x) & ~np.isnan(y)
            ref = st.ttest_1samp(x[keep] - y[keep], float(req.get("m", 0)), alternative=alt)
        else:
            ref = st.ttest_1samp(x[~np.isnan(x)], float(req.get("m", 0)), alternative=alt)
    t, p = _f(r["tstat"]), _f(r["p"])
    if np.isfinite(ref.statistic) and np.isfinite(t):
        out.append(check("t and p vs scipy.stats (recomputed): relative ≤ 1e-9  [TT-3]", max(abs(t - ref.statistic) / max(abs(ref.statistic), 1e-300), abs(p - ref.pvalue) / max(ref.pvalue, 1e-300)), 1e-9))
    # independent: h = (p ≤ alpha), and the null value lies outside the interval exactly when h (up to a rounding tie)
    a = float(req.get("alpha", 0.05))
    if np.isfinite(p):
        lo, hi = (_f(v) for v in r["ci"]); nv = _f(r["null_value"])
        outside = nv < lo or nv > hi
        tie = abs(p - a) <= 1e-9 * a
        out.append(("h = (p ≤ alpha) and agrees with the interval  [TT-5]", r["h"] == (p <= a) and (tie or outside == r["h"]), None, None, f"h={r['h']} p={p} ci=[{lo}, {hi}] null={nv}"))
    return out


# ---------------------------------------------------------------- signal.rate.resample (v0.4.54, 10.81)
def _cvals(a):
    return np.array([complex(v[0], v[1]) if isinstance(v, list) else _f(v) for v in a])


def rule_resample(case, env, manifest, req=None, expected=None):
    from scipy import signal as sg
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    g = _cvals(r["y"]["data"]); w = _cvals(e["y"])
    if list(r["y"]["shape"]) != list(e["y_shape"]):
        return [fail("y shape  [RS-2]", f"got {r['y']['shape']}, reference {e['y_shape']}")]
    sc = max(float(np.max(np.abs(w))), 1e-300) if w.size else 1.0
    out = [check("y vs the 50-digit truth: |Δ| ≤ 4e-15·max|y|  [RS-4, T1]", float(np.max(np.abs(g - w))) / sc if w.size else 0.0, 4e-15)]
    gh, wh = np.array([_f(v) for v in r["filter"]["data"]]), np.array(e["filter"])
    out.append(check("filter vs the truth: |Δ| ≤ 4e-15·max|h|  [RS-3]", float(np.max(np.abs(gh - wh))) / float(np.max(np.abs(wh))) if gh.shape == wh.shape else np.inf, 4e-15))
    out.append(("p, q (reduced), output_length, delay, leading_zeros exactly  [RS-1, RS-2, RS-3]",
                all(r.get(k) == e[k] for k in ("p", "q", "output_length", "delay", "leading_zeros")), None, None, f"{[r.get(k) for k in ('p', 'q', 'output_length', 'delay', 'leading_zeros')]}"))
    # independent, from the request alone: MATLAB's filter with numpy (sinc, kaiser), scipy upfirdn, MATLAB alignment
    import math as _m
    p0, q0 = int(req["p"]), int(req["q"]); gg = _m.gcd(p0, q0); p, q = p0 // gg, q0 // gg
    n = int(req.get("n", 10)); beta = float(req.get("beta", 5.0))
    x = np.atleast_2d(np.asarray(decode(req["x"])))
    lx = x.shape[-1]; ly = -(-lx * p // q)
    out.append(("output length ⌈n_x·p/q⌉ from the request  [RS-2]", r.get("output_length") == ly, None, None, f"got {r.get('output_length')}, ⌈{lx}·{p}/{q}⌉ = {ly}"))
    if p == 1 and q == 1:
        ref = x
    else:
        P = max(p, q); half = n * P; L = 2 * half + 1
        h = np.sinc((np.arange(L) - half) / P) / P * np.kaiser(L, beta)
        h = p * h / np.sum(h)
        nz = q - half % q; delay = (half + nz) // q
        hp = np.concatenate([np.zeros(nz), h])
        ref = np.zeros((x.shape[0], ly), dtype=complex if np.iscomplexobj(x) else float)
        for c in range(x.shape[0]):
            full = sg.upfirdn(hp, x[c], p, q)
            seg = full[delay:delay + ly]
            ref[c, :len(seg)] = seg
    gi = g.reshape(ref.shape) if g.size == ref.size else None
    out.append(check("y vs the runner's own MATLAB filter + scipy upfirdn + MATLAB alignment: |Δ| ≤ 1e-12·max|y|  [RS-3, RS-4]",
                     float(np.max(np.abs(gi - ref))) / max(float(np.max(np.abs(ref))), 1e-300) if gi is not None else np.inf, 1e-12))
    return out


# ---------------------------------------------------------------- stats.multivariate.pca (v0.4.54, 10.82)
def rule_pca(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    out = []
    for k in ("rank", "dof", "components_total", "num_components", "rows_removed"):
        out.append((f"{k} equals the reference  [PC-2, PC-5]", r.get(k) == e[k], None, None, f"got {r.get(k)!r}, reference {e[k]!r}"))
    if list(r["coeff"]["shape"]) != list(e["coeff_shape"]) or list(r["score"]["shape"]) != list(e["score_shape"]):
        return out + [fail("coeff / score shapes  [PC-5]", f"{r['coeff']['shape']} {r['score']['shape']}")]
    p, k = e["coeff_shape"]; q = min(e["rank"], k)
    gc = np.array([_f(v) for v in r["coeff"]["data"]]).reshape(p, k); wc = np.array([_f(v) for v in e["coeff"]]).reshape(p, k)
    gs = np.array([_f(v) for v in r["score"]["data"]]).reshape(e["score_shape"]); ws = np.array([_f(v) for v in e["score"]]).reshape(e["score_shape"])
    out.append(check("coeff vs the truth (components within the rank): |Δ| ≤ 1e-13  [PC-3]", float(np.max(np.abs(gc[:, :q] - wc[:, :q]))) if q else 0.0, 1e-13))
    nan_same = np.array_equal(np.isnan(gs), np.isnan(ws))
    smax = float(np.nanmax(np.abs(ws))) if np.isfinite(ws).any() else 1.0
    out.append(check("score vs the truth: |Δ| ≤ 1e-13·max|score|  [PC-3]", float(np.nanmax(np.abs(gs[:, :q] - ws[:, :q]))) / smax if q and nan_same else (0.0 if nan_same else np.inf), 1e-13))
    gl = np.array([_f(v) for v in r["latent"]["data"]]); wl = np.array([_f(v) for v in e["latent"]])
    out.append(check("latent vs the truth: |Δ| ≤ 1e-14·latent₁  [PC-2]", float(np.max(np.abs(gl - wl))) / max(wl[0], 1e-300) if gl.shape == wl.shape else np.inf, 1e-14))
    gt = np.array([_f(v) for v in r["tsquared"]["data"]]); wt = np.array([_f(v) for v in e["tsquared"]])
    out.append(check("tsquared vs the truth: relative ≤ 1e-13 (floor 1)  [PC-4]", float(np.nanmax(np.abs(gt - wt) / np.maximum(np.abs(wt), 1))) if np.array_equal(np.isnan(gt), np.isnan(wt)) else np.inf, 1e-13))
    # independent, from X alone: centring, numpy SVD with MATLAB's sign rule, reconstruction on the complete rows
    X = np.asarray(decode(req["X"]), float)
    keep = ~np.isnan(X).any(axis=1)
    Xk = X[keep]; cen = req.get("centered", True) is not False
    mu = Xk.mean(axis=0) if cen else np.zeros(X.shape[1])
    Xc = Xk - mu
    dof = Xk.shape[0] - 1 if cen else Xk.shape[0]
    Un, Sn, Vt = np.linalg.svd(Xc, full_matrices=False)
    d = min(dof, X.shape[1])
    lat = Sn[:d] ** 2 / dof
    out.append(check("latent vs the runner's numpy SVD: relative to latent₁ ≤ 1e-12  [PC-2]", float(np.max(np.abs(gl - lat))) / max(lat[0], 1e-300) if gl.shape == lat.shape else np.inf, 1e-12))
    gmu = np.array([_f(v) for v in r["mu"]["data"]])
    out.append(check("mu = column means of the complete rows (runner): |Δ| ≤ 8ε·max|X|  [PC-1]", float(np.max(np.abs(gmu - mu))) / max(float(np.max(np.abs(Xk))), 1e-300), 8 * np.finfo(float).eps))
    if k == d:
        rec = gs[keep] @ gc.T + gmu
        out.append(check("reconstruction score·coeffᵀ + mu = X on the complete rows (runner): ‖Δ‖_F ≤ 1e-12·‖X_c‖_F  [PC-3]", float(np.linalg.norm(rec - Xk)) / max(float(np.linalg.norm(Xc)), 1e-300), 1e-12))
    sign_ok = all(gc[np.argmax(np.abs(gc[:, c])), c] > 0 for c in range(q))
    out.append(("each coeff column has its largest |entry| positive (MATLAB)  [PC-3]", sign_ok, None, None, "column signs"))
    out.append(("NaN rows of score / tsquared exactly at rows_removed  [PC-5]", nan_same and list(np.where(~keep)[0]) == list(r.get("rows_removed", [])), None, None, f"{r.get('rows_removed')}"))
    return out


# ---------------------------------------------------------------- optim.local.fminunc (v0.4.50, 10.78)
def rule_fminunc(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    names = req["unknowns"]; f = _expr(req["objective"], names, req.get("params", {}))
    x = [float(num(v)) for v in r["x"]]; xs = e["x_star"]
    d = max(abs(a - b) for a, b in zip(x, xs))
    tg = float(num(r["tolerances"]["gradient_threshold"]))
    # independent: central differences of the objective, evaluated by the runner
    # fourth-order central differences, h = u^(1/5)·max(1, |x_j|): truncation O(h⁴), rounding O(u·|f|/h)
    fx = f(*x); h5 = U ** 0.2; gfd = []
    for j in range(len(x)):
        h = h5 * max(1.0, abs(x[j]))
        def at(k):
            z = list(x); z[j] += k * h; return f(*z)
        gfd.append((-at(2) + 8 * at(1) - 8 * at(-1) + at(-2)) / (12 * h))
    slack = 10 * U ** 0.8 * max(1.0, abs(fx))
    first = "not_saddle" not in (case.get("expect_postcondition_failed") or [])
    return [check("‖x − x*‖∞ within the tolerance derived from H* and tol_g  [FU-4, T2]", d / e["x_tolerance"], 1.0),
            check("gradient threshold = optimality_tolerance·max(1, ‖∇f(x0)‖∞)  [FU-3]", abs(tg - e["gradient_threshold"]) / e["gradient_threshold"], 1e-9),
            check("‖∇f(x)‖∞ by central differences (recomputed) ≤ the threshold  [FU-4]", max(abs(v) for v in gfd) / (tg * (1 + 1e-3) + slack), 1.0),
            ("not_saddle reported as the golden predicts  [FU-5]", env["trust"]["checks"].get("not_saddle") is first, None, None, str(env["trust"]["checks"].get("not_saddle")))]


# ---------------------------------------------------------------- calculus.quadrature.* (v0.4.15, T1)
def rule_integral(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    v = float(num(r["value"])); t = e["value_true"]; est = float(num(r["error_estimate"]))
    tol = max(e["abs_tol"], e["rel_tol"] * abs(t), 4 * np.finfo(float).eps * abs(t))
    tl = r.get("tolerances", {})
    return [check("value vs the 50-digit truth: |Δ| ≤ max(abs_tol, rel_tol·|I*|)  [T1]", abs(v - t) / tol, 1.0),
            ("tolerances echo the request or the defaults (1e-10, 1e-12)  [10.31 IN-2]", tl.get("rel_tol") == req.get("rel_tol", 1e-10) and tl.get("abs_tol") == req.get("abs_tol", 1e-12), None, None, str(tl)),
            check("the reported error estimate covers the actual error (within ×10)  [10.31 IN-4]", abs(v - t) / max(10 * est, 4 * np.finfo(float).eps * abs(t), 1e-300), 1.0)]


def rule_integral2(case, env, manifest, req=None, expected=None):
    """calculus.quadrature.integral2 (v0.4.47, 10.74). Truth from the golden (closed form or nested mpmath, 30 digits)."""
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    v = float(num(r["value"])); t = e["value_true"]; est = float(num(r["error_estimate"]))
    eps = np.finfo(float).eps
    tol = max(e["abs_tol"], e["rel_tol"] * abs(t), 8 * eps * abs(t))
    tl = r.get("tolerances", {}); rt, at = req.get("rel_tol", 1e-6), req.get("abs_tol", 1e-10)
    lim = r.get("limits", {})
    return [check("value vs the high-precision truth: |Δ| ≤ max(abs_tol, rel_tol·|I*|, 8ε|I*|)  [T1, 10.74 IG-4]", abs(v - t) / tol, 1.0),
            ("tolerances echo the request or the defaults (1e-6, 1e-10); inner = outer / 10  [10.74 IG-3]",
             tl.get("rel_tol") == rt and tl.get("abs_tol") == at and tl.get("inner_rel_tol") == rt / 10 and tl.get("inner_abs_tol") == at / 10, None, None, str(tl)),
            ("variables and limits echo the request  [10.74 IG-1]",
             r.get("variables") == req.get("variables", ["x", "y"]) and lim.get("x") == req["x_limits"] and lim.get("y") == req["y_limits"], None, None, f"{r.get('variables')} {lim}"),
            check("the reported error estimate covers the actual error (within ×10)  [10.74 IG-5]", abs(v - t) / max(10 * est, 8 * eps * abs(t), 1e-300), 1.0)]


def rule_trapz(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; r = env["result"]
    y = arr(req["y"]); Y = np.atleast_2d(y); n = Y.shape[1]
    xs = [Fraction(float(v)) for v in arr(req["x"]).ravel()] if "x" in req else [Fraction(float(req["dx"])) * k for k in range(n)]
    want = []
    for row in Y:
        acc = Fraction(0)
        for k in range(n - 1):
            acc += (xs[k + 1] - xs[k]) * (Fraction(float(row[k])) + Fraction(float(row[k + 1]))) / 2
        want.append(float(acc))
    got = np.atleast_1d(arr(r["value"]) if isinstance(r["value"], dict) else np.array([float(num(r["value"]))]))
    err = max(abs(g - w) / max(abs(w) * np.finfo(float).eps, np.finfo(float).tiny) for g, w in zip(got, want))
    return [check("value vs the exact rational trapezoidal sum, recomputed by the runner: ≤ 2 roundings  [10.32 TZ-3]", err, 2.0)]


# ---------------------------------------------------------------- fit.poly.polyval (parity.yaml: T1)
def _gam(k):
    return k * U / (1 - k * U)


def rule_polyval(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; r = env["result"]
    p = [float(v) for v in arr(req["p"]).ravel()]; x = [float(v) for v in arr(req["x"]).ravel()]
    n = len(p) - 1
    y = arr(r["y"]).ravel(); b = arr(r["error_bound"]).ravel()
    if y.shape != (len(x),) or b.shape != (len(x),):
        return [fail("y, error_bound: shape [q]", f"got {y.shape}, {b.shape}")]
    mu = req.get("mu")
    worst_acc = worst_claim = 0.0
    for k, xv in enumerate(x):
        t = (xv - float(mu[0])) / float(mu[1]) if mu else xv
        tf = Fraction(t); acc = Fraction(0); pt = Fraction(0)
        for a in p:                                   # exact value and p̃(|t|), recomputed by the runner
            acc = acc * tf + Fraction(a); pt = pt * abs(tf) + abs(Fraction(a))
        exact = float(acc); err = abs(Fraction(float(y[k])) - acc)
        tol = 2 * U * abs(exact) + 2 * _gam(2 * n) ** 2 * float(pt) + np.finfo(float).tiny
        worst_acc = max(worst_acc, float(err) / tol)
        worst_claim = max(worst_claim, float(err) / (float(b[k]) + U * abs(exact) + np.finfo(float).tiny))
    return [check("y vs the exact value p(t), recomputed in rational arithmetic: |Δ| ≤ 2u|p(t)| + 2γ_{2n}²·p̃(|t|)  [10.33 PV-2]", worst_acc, 1.0),
            check("claim: |y − p(t)| ≤ error_bound at every point  [10.33 PV-3, E-11]", worst_claim, 1.0),
            ("degree and mu echo the request  [O-1]", r.get("degree") == n and (r.get("mu") == ([float(mu[0]), float(mu[1])] if mu else None)), None, None, f"got {r.get('degree')}, {r.get('mu')}")]


# ---------------------------------------------------------------- fit.poly.roots (parity.yaml: T2)
def rule_roots(case, env, manifest, req=None, expected=None):
    e = expected or case["expected"]; r = env["result"]
    got = arr(r["roots"]).astype(complex).ravel() if r["roots"]["shape"][0] else np.zeros(0, complex)
    rad = arr(r["error_radius"]).ravel().astype(float)
    truth = [complex(z[0], z[1]) for z in e["roots_true"]]
    if got.shape != (len(truth),):
        return [fail("roots: degree n roots", f"got {got.shape}, reference {len(truth)}")]
    order_ok = all(a.real < b.real or (a.real == b.real and a.imag >= b.imag) for a, b in zip(got, got[1:]))
    out = [("roots sorted: real part ascending, ties by imaginary part descending  [10.34 RT-3]", order_ok, None, None, f"got {got.tolist()}"),
           ("degree and zero_roots equal the reference  [O-1]", r.get("degree") == e["degree"] and r.get("zero_roots") == e["zero_roots"], None, None, f"got {r.get('degree')}, {r.get('zero_roots')}")]
    miss = sum(1 for t in truth if not any(abs(z - t) <= q for z, q in zip(got, rad)))
    out.append(check("claim: every true root lies within error_radius of a reported root  [10.34 RT-4]", float(miss), 0.0))
    worst = 0.0
    for t, c in zip(truth, e["cond_abs"]):
        if c is None or not len(got):
            continue
        err = float(np.min(np.abs(got - t)))
        worst = max(worst, err / (32 * U * c + 2 * U * abs(t) + np.finfo(float).tiny))
    out.append(check("simple roots vs mpmath truth: |Δ| ≤ 32u·q̃(|r|)/|q'(r)| + 2u|r|  [T2]", worst, 1.0))
    return out


# ---------------------------------------------------------------- linalg.matrix.inv (parity.yaml: T1, profile 10.35)
def rule_inv(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    n = int(e["n"])
    X = arr(r["X"])
    if X.shape != (n, n):
        return [fail("X: shape [n, n]", f"got {X.shape}, want {(n, n)}")]
    A = arr(req["A"]).reshape(n, n)
    Xt = np.array(e["X_true"], dtype=float).reshape(n, n)
    kappa = float(e["kappa1_true"])
    claims = (env.get("trust") or {}).get("checks") or {}
    fe = float(np.max(np.sum(np.abs(X - Xt), axis=0)) / np.max(np.sum(np.abs(Xt), axis=0)))
    out = []
    if case.get("expect_postcondition_failed") and claims.get("forward_error_below_one") is False:
        out.append(("flagged case: forward_error_below_one = false and /X listed unreliable (accuracy not required)  [E-13]", True, None, None, ""))
    else:
        out.append(check("X vs exact inverse: ‖ΔX‖₁/‖X_true‖₁ ≤ 1e-12·max(1, κ₁/100)  [T1, V-6]", fe, 1e-12 * max(1.0, kappa / 100.0)))
    out.append(("method echoes lu_partial_pivoting  [IV-2]", r.get("method") == "lu_partial_pivoting", None, None, f"got {r.get('method')}"))
    if claims.get("forward_error_below_one") is True:
        out.append(("claim: forward_error_below_one = true only where the true κ₁·u < 10  [IV-4]", kappa * U < 10, None, None, f"true κ₁ = {kappa:.3e}"))
    k_ret = float(np.max(np.sum(np.abs(A), axis=0)) * np.max(np.sum(np.abs(X), axis=0)))
    kr = num(r.get("kappa1"))
    out.append(check("kappa1 = ‖A‖₁·‖X‖₁ of the returned X, recomputed by the runner (relative)  [IV-4]", abs(kr - k_ret) / k_ret if k_ret else abs(kr), 1e-12))
    if claims.get("backward_stable") is True and n <= 60:
        eta = _exact_backward_error(A, np.eye(n), X, True)
        out.append(check("backward_stable = true ⇒ max_j ‖e_j − A x_j‖∞/(‖A‖∞‖x_j‖∞ + 1) ≤ 10·n·u, recomputed exactly by the runner  [IV-3]", eta, 10 * n * U))
    return out


# ---------------------------------------------------------------- linalg.matrix.det (parity.yaml: T2, profile 10.36)
def rule_det(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    n = int(e["n"])
    zero = r.get("zero_within_error")
    if e["sign_true"] == 0:
        return [("singular data (det_true = 0 exactly): zero_within_error = true  [DT-4, claim check]", zero is True, None, None, f"zero_within_error = {zero}, det = {r.get('det')}")]
    kappa = float(e["kappa1_true"]); tol = 16 * n * U * max(1.0, kappa)
    out = [("significant data (n·u·κ₁ < 1e-3): zero_within_error = false  [DT-4]", zero is False, None, None, f"zero_within_error = {zero}")]
    la = num(r.get("log_abs_det"))
    out.insert(0, check("ln|det| vs exact: |Δ| ≤ 16·n·u·max(1, κ₁)  [DT-2]", abs(la - float(e["log_abs_det_true"])), tol))
    out.append(("sign equals the sign of the exact det  [DT-2]", r.get("sign") == e["sign_true"], None, None, f"got {r.get('sign')}, want {e['sign_true']}"))
    d = num(r.get("det")); dt = e.get("det_true")
    if dt is not None and abs(dt) >= np.finfo(float).tiny:
        out.append(check("det vs exact: |Δdet|/|det| ≤ 16·n·u·max(1, κ₁)  [DT-2]", abs(d - dt) / abs(dt), tol))
    else:
        want = np.sign(e["sign_true"]) * np.inf if float(e["log_abs_det_true"]) > 0 else None
        ok = (d == want) if want is not None else (abs(d) < np.finfo(float).tiny)
        out.append(("det out of range: ±Inf (overflow) or below the normal range (underflow)  [DT-3]", bool(ok), None, None, f"got {r.get('det')}"))
    return out


# ---------------------------------------------------------------- v0.4.23: rank, basis, pinv, norm, cond (profiles 10.37 – 10.41)
def _flagged(case, env, key="rank_well_separated"):
    return bool(case.get("expect_postcondition_failed")) and ((env.get("trust") or {}).get("checks") or {}).get(key) is False


def _rank_checks(case, env):
    e = case["expected"]; r = env["result"]; claims = (env.get("trust") or {}).get("checks") or {}
    m, n = int(e["m"]), int(e["n"])
    s = arr(r["s"]).ravel(); st = np.array(e["s_true"], dtype=float)
    out = [check("singular values: |Δσ_k| ≤ 32·max(m, n)·u·σ_max  [RK-1]", float(np.max(np.abs(s - st))) if s.shape == st.shape else float("inf"), 32 * max(m, n) * U * max(st[0], np.finfo(float).tiny))]
    if case.get("expect_postcondition_failed"):
        out.append(("claim: rank_well_separated = false where a true singular value lies in (tol/10, 100·tol]  [RK-3]", claims.get("rank_well_separated") is False, None, None, f"rank_well_separated = {claims.get('rank_well_separated')}"))
    else:
        out.append(("rank equals the true rank  [RK-2]", r.get("rank") == e["rank_true"], None, None, f"got {r.get('rank')}, want {e['rank_true']}"))
    if r.get("tol_source") == "default":
        t = max(m, n) * float(np.spacing(s[0])) if s[0] != 0 else max(m, n) * 5e-324
        out.append(("default tol = max(m, n)·eps(s_1) of the returned s, and rank = #{s_k > tol}, recomputed by the runner  [RK-2]",
                    num(r.get("tol")) == t and r.get("rank") == int(np.sum(s > t)), None, None, f"tol {r.get('tol')} vs {t}, rank {r.get('rank')} vs {int(np.sum(s > t))}"))
    return out


def rule_rank(case, env, manifest, req=None, expected=None):
    return _rank_checks(case, env)


def _proj(Q):
    return Q @ Q.T if Q.size else np.zeros((Q.shape[0], Q.shape[0]))


def rule_basis(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = case["expected"]; r = env["result"]
    m, n, k = int(e["m"]), int(e["n"]), int(e["rank_true"])
    O = arr(r["orth"]).reshape(m, -1); N = arr(r["null"]).reshape(n, -1)
    out = _rank_checks(dict(case, expected=dict(e, s_true=e.get("s_true", list(arr(r["s"]).ravel())))), env)[1:]
    if not _flagged(case, env):
        Ot = np.array(e["orth_true"], dtype=float).reshape(m, k); Pn = np.array(e["null_projector_true"], dtype=float).reshape(n, n)
        if O.shape[1] != k or N.shape[1] != n - k:
            return out + [fail("orth [m, r], null [n, n − r]", f"got {O.shape}, {N.shape}")]
        d = max(float(np.linalg.norm(_proj(O) - _proj(Ot))), float(np.linalg.norm(_proj(N) - Pn)))
        tol = 64 * max(m, n) * U * (e["sigma_max_true"] / e["gap_true"] if e.get("gap_true") else 1.0)
        out.insert(0, check("range and null projectors vs the truth: ‖ΔP‖_F ≤ 64·max(m, n)·u·σ_max/gap  [BS-2]", d, max(tol, 64 * max(m, n) * U)))
        A = arr(req["A"]).reshape(m, n)
        oe = max(float(np.max(np.abs(O.T @ O - np.eye(O.shape[1])))) if O.size else 0.0, float(np.max(np.abs(N.T @ N - np.eye(N.shape[1])))) if N.size else 0.0)
        out.append(check("orthonormality of the returned bases, recomputed by the runner  [BS-3]", oe, 100 * max(m, n) * U))
        an = float(np.linalg.norm(A @ N)) if N.size else 0.0
        out.append(check("‖A·N‖_F, recomputed by the runner  [BS-3]", an, np.sqrt(n - k) * num(r.get("tol")) + 100 * max(m, n) * U * float(np.linalg.norm(A))))
    return out


def rule_pinv(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = case["expected"]; r = env["result"]
    m, n = int(e["m"]), int(e["n"])
    if _flagged(case, env):
        return [("flagged case: rank_well_separated = false and /X listed unreliable  [PI-3]", True, None, None, "")]
    X = arr(r["X"])
    if X.shape != (n, m):
        return [fail("X: shape [n, m]", f"got {X.shape}")]
    Xt = np.array(e["X_true"], dtype=float).reshape(n, m)
    nt = float(np.linalg.norm(Xt)); k = max(1.0, e["cond_r_true"] or 1.0)
    d = float(np.linalg.norm(X - Xt)) / nt if nt else float(np.linalg.norm(X))
    tol = 64 * max(m, n) * U * k
    A = arr(req["A"]).reshape(m, n)
    s = np.linalg.svd(A, compute_uv=False)
    dropped = float(np.linalg.norm(s[int(e["rank_true"]):])) / max(float(np.linalg.norm(A)), np.finfo(float).tiny)
    p1 = float(np.linalg.norm(A @ X @ A - A)) / max(float(np.linalg.norm(A)), np.finfo(float).tiny)
    p2 = float(np.linalg.norm(X @ A @ X - X)) / nt if nt else 0.0
    return [check("X vs the true pseudoinverse: ‖ΔX‖_F/‖X‖_F ≤ 64·max(m, n)·u·max(1, κ_r)  [PI-2]", d, tol),
            ("rank equals the true rank  [PI-2]", r.get("rank") == e["rank_true"], None, None, f"got {r.get('rank')}"),
            check("Penrose A·X·A = A, recomputed by the runner (plus the dropped part)  [PI-4]", p1, dropped + 100 * max(m, n) * U * k + 1e-300),
            check("Penrose X·A·X = X, recomputed by the runner  [PI-4]", p2, 100 * max(m, n) * U * k)]


def rule_norm(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = case["expected"]; r = env["result"]
    t = float(e["norm_true"]); g = num(r.get("norm"))
    svd = e["treated_as"] == "matrix" and req.get("p", 2) == 2
    tol = 32 * e["max_dim"] * U if svd else 4 * (e["n_elements"] + 6) * U
    return [check("norm vs the truth: |Δ|/norm ≤ 4·(N + 6)·u (direct) or 32·max(m, n)·u (matrix 2-norm)  [NM-2]", abs(g - t) / max(abs(t), np.finfo(float).tiny), tol),
            ("treated_as (vector for [n], [1, n], [n, 1])  [NM-1]", r.get("treated_as") == e["treated_as"], None, None, f"got {r.get('treated_as')}")]


def rule_cond(case, env, manifest, req=None, expected=None):
    e = case["expected"]; r = env["result"]
    t = e.get("cond_true")
    if t is None:
        return [("exact zero pivot: cond = \"Inf\", rcond = 0  [CN-3]", r.get("cond") == "Inf" and num(r.get("rcond")) == 0.0, None, None, f"got {r.get('cond')}, {r.get('rcond')}")]
    g = num(r.get("cond"))
    return [check("cond vs the truth: |Δ|/cond ≤ 64·max(m, n)·u·cond  [CN-2]", abs(g - t) / t, 64 * e["max_dim"] * U * t),
            check("rcond = 1/cond of the returned value  [CN-4]", abs(num(r.get("rcond")) * g - 1.0), 4 * U)]


# ---------------------------------------------------------------- v0.4.24: lu, qr, chol (profiles 10.42 – 10.44)
def _exact_rel_resid(X, Y, B):
    """‖X·Y − B‖_F / ‖B‖_F with X·Y − B in exact rational arithmetic."""
    Xf = [[Fraction(float(v)) for v in row] for row in X]; Yf = [[Fraction(float(v)) for v in row] for row in Y]
    num_ = Fraction(0); den = Fraction(0)
    for i in range(len(Xf)):
        for j in range(len(Yf[0])):
            d = sum(Xf[i][k] * Yf[k][j] for k in range(len(Yf))) - Fraction(float(B[i][j]))
            num_ += d * d; den += Fraction(float(B[i][j])) ** 2
    return math.sqrt(float(num_ / den)) if den else math.sqrt(float(num_))


def _rel_fro(a, b):
    nb = float(np.linalg.norm(b)); d = float(np.linalg.norm(np.asarray(a) - np.asarray(b)))
    return d / nb if nb else d


def rule_lu(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = case["expected"]; r = env["result"]; n = int(e["n"])
    L = arr(r["L"]).reshape(n, n); Uu = arr(r["U"]).reshape(n, n); A = arr(req["A"]).reshape(n, n)
    t = 1e-12 * max(1.0, (e["kappa1_true"] or 1.0) / 100.0)
    d = max(_rel_fro(L, np.array(e["L_true"]).reshape(n, n)), _rel_fro(Uu, np.array(e["U_true"]).reshape(n, n)))
    out = [check("L, U vs the truth: ‖Δ‖_F/‖·‖_F ≤ 1e-12·max(1, κ₁/100)  [LU-2]", d, t),
           ("perm equals the partial-pivoting permutation  [LU-2]", r.get("perm") == e["perm_true"], None, None, f"got {r.get('perm')}, want {e['perm_true']}"),
           ("L unit lower triangular, U upper triangular  [LU-3]", bool(np.all(np.triu(L, 1) == 0) and np.all(np.diag(L) == 1) and np.all(np.tril(Uu, -1) == 0)), None, None, "structure")]
    if n <= 40:
        out.append(check("‖A[perm, :] − L·U‖_F/‖A‖_F, recomputed exactly by the runner  [LU-4]", _exact_rel_resid(L, Uu, A[r["perm"], :]), 100 * n * U))
    return out


def rule_qr(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = case["expected"]; r = env["result"]
    m, n = int(e["m"]), int(e["n"]); k = min(m, n); full = e["mode"] == "full"
    Q = arr(r["Q"]); R = arr(r["R"]); A = arr(req["A"]).reshape(m, n)
    qc = m if full else k
    if Q.shape != (m, qc) or R.shape != (qc, n):
        return [fail("Q, R shapes for the mode  [QR-2]", f"got {Q.shape}, {R.shape}")]
    out = [("R upper triangular with R_ii ≥ 0  [QR-3]", bool(np.all(np.tril(R, -1) == 0) and np.all(np.diag(R)[:k] >= 0)), None, None, "structure / sign")]
    if e["unique"]:
        t = 1e-12 * max(1.0, (e["kappa2_true"] or 1.0) / 100.0)
        d = max(_rel_fro(Q, np.array(e["Q_true"]).reshape(m, qc)), _rel_fro(R, np.array(e["R_true"]).reshape(qc, n)))
        out.insert(0, check("Q, R vs the truth (unique for full column rank): ‖Δ‖_F/‖·‖_F ≤ 1e-12·max(1, κ₂/100)  [QR-3]", d, t))
    out.append(check("‖A − Q·R‖_F/‖A‖_F, recomputed by the runner  [QR-4]", float(np.linalg.norm(A - Q @ R)) / max(float(np.linalg.norm(A)), np.finfo(float).tiny), 100 * max(m, n) * U))
    out.append(check("‖QᵀQ − I‖_max, recomputed by the runner  [QR-4]", float(np.max(np.abs(Q.T @ Q - np.eye(qc)))), 100 * max(m, n) * U))
    return out


def rule_chol(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = case["expected"]; r = env["result"]; n = int(e["n"])
    R = arr(r["R"]).reshape(n, n); A = arr(req["A"]).reshape(n, n); S = np.triu(A) + np.triu(A, 1).T
    lower = e["triangle"] == "lower"
    t = 1e-12 * max(1.0, (e["kappa1_true"] or 1.0) / 100.0)
    tri_ok = bool(np.all(np.triu(R, 1) == 0)) if lower else bool(np.all(np.tril(R, -1) == 0))
    out = [check("R vs the truth: ‖ΔR‖_F/‖R‖_F ≤ 1e-12·max(1, κ₁/100)  [CH-3]", _rel_fro(R, np.array(e["R_true"]).reshape(n, n)), t),
           ("triangle as requested (upper: RᵀR = A; lower: L·Lᵀ = A)  [CH-1]", tri_ok and r.get("triangle") == e["triangle"], None, None, f"triangle {r.get('triangle')}")]
    if n <= 40:
        X, Y = (R, R.T) if lower else (R.T, R)
        out.append(check("‖S − RᵀR‖_F/‖S‖_F, recomputed exactly by the runner (S from the upper triangle)  [CH-4]", _exact_rel_resid(X, Y, S), 100 * n * U))
    return out


# ---------------------------------------------------------------- v0.4.26: quadprog, fminbnd (profiles 10.45, 10.46)
def rule_quadprog(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = case["expected"]; r = env["result"]
    n = int(e["n"]); x = np.array([num(v) for v in r["x"]])
    H = np.array(req["H"], dtype=float); H = (H + H.T) / 2; f = np.array(req["f"], dtype=float)
    tol = 1e-12 * max(1.0, e["kappa2_H"] / 100.0)
    rel = lambda a, b: float(np.max(np.abs(np.asarray(a, float) - np.asarray(b, float)))) / max(1.0, float(np.max(np.abs(np.asarray(b, float))))) if len(b) else 0.0
    lam = r["lambda"]; lt = e["lambda_true"]
    out = [check("x vs the true optimum: max|Δx|/max(1, |x|) ≤ 1e-12·max(1, κ₂(H)/100)  [QP-2]", rel(x, e["x_true"]), tol)]
    out.append(check("multipliers (ineqlin, eqlin, lower, upper) vs the truth, same bound  [QP-3]", max(rel([num(v) for v in lam[g]], lt[g]) for g in ("ineqlin", "eqlin", "lower", "upper")), tol))
    A = np.array(req.get("A", np.zeros((0, n))), dtype=float).reshape(-1, n); b = np.array(req.get("b", []), dtype=float)
    Aeq = np.array(req.get("Aeq", np.zeros((0, n))), dtype=float).reshape(-1, n); beq = np.array(req.get("beq", []), dtype=float)
    li = np.array([num(v) for v in lam["ineqlin"]]); le = np.array([num(v) for v in lam["eqlin"]]); ll = np.array([num(v) for v in lam["lower"]]); lu = np.array([num(v) for v in lam["upper"]])
    g = H @ x + f
    st = g + (A.T @ li if A.size else 0) + (Aeq.T @ le if Aeq.size else 0) - ll + lu
    sc = max(1.0, float(np.max(np.abs(g))), float(np.max(np.abs(f))))
    out.append(check("stationarity Hx + f + Aᵀλ + Aeqᵀμ − λ_lower + λ_upper, recomputed by the runner (relative)  [QP-4]", float(np.max(np.abs(st))) / sc, 1e-9))
    viol = max([0.0] + list(np.maximum(A @ x - b, 0) / np.maximum(1, np.abs(b))) + list(np.abs(Aeq @ x - beq) / np.maximum(1, np.abs(beq))))
    out.append(check("primal feasibility, recomputed by the runner  [QP-4]", float(viol), 1e-9))
    # fval of the returned x in exact rational arithmetic (with x ~ 1e6 and ill-conditioned H, float evaluation
    # loses digits); compared relative to the sum of |terms|, since fval may be a small difference of large terms
    Hf = [[Fraction(float(v)) for v in row] for row in H]; xf = [Fraction(float(v)) for v in x]; ff = [Fraction(float(v)) for v in f]
    fv = Fraction(1, 2) * sum(xf[i] * Hf[i][j] * xf[j] for i in range(n) for j in range(n)) + sum(ff[i] * xf[i] for i in range(n))
    terms = max(1.0, float(sum(abs(xf[i] * Hf[i][j] * xf[j]) for i in range(n) for j in range(n)) / 2 + sum(abs(ff[i] * xf[i]) for i in range(n))))
    out.append(check("fval = ½xᵀHx + fᵀx of the returned x, exact, relative to Σ|terms|  [QP-5]", abs(float(Fraction(float(num(r["fval"]))) - fv)) / terms, 1e-12))
    return out


def rule_fminbnd(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = case["expected"]; r = env["result"]
    x = num(r["x"]); tol_x = e["tol_x"]
    near = lambda m: 3 * (math.sqrt(np.finfo(float).eps) * max(1.0, abs(m)) + tol_x)
    ms = [p["x"] for p in e["minima"]]
    m = min(ms, key=lambda v: abs(x - v)); d = abs(x - m)
    is_global = abs(x - e["global_x"]) <= near(e["global_x"])
    warned = any(w.get("code") == "W.ACCURACY.BETTER_POINT_FOUND" for w in env.get("warnings", []))
    gp = ((env.get("trust") or {}).get("checks") or {}).get("grid_probe")
    return [check("x is a true local minimiser to Brent's accuracy: |x − x*| ≤ 3·(√ε·max(1, |x*|) + tol_x)  [FB-2]", d, near(m)),
            ("claim: W.ACCURACY.BETTER_POINT_FOUND (grid_probe = false) iff the returned point is not the global minimiser  [FB-4]", warned == (not is_global) and (gp is False) == (not is_global), None, None, f"warned = {warned}, grid_probe = {gp}, global = {is_global}"),
            ("tol_x and max_evaluations echoed (defaults 1e-4, 500)  [FB-3]", num(r.get("tol_x")) == req.get("tol_x", 1e-4) and r.get("max_evaluations") == req.get("max_evaluations", 500), None, None, f"got {r.get('tol_x')}, {r.get('max_evaluations')}")]

# ---------------------------------------------------------------- v0.4.32: filtfilt, freqz (profiles 10.50, 10.51)
def _odd_ext(x, n):
    return np.concatenate([2 * x[0] - x[n:0:-1], x, 2 * x[-1] - x[-2:-n - 2:-1]])


def _lfilter(b, a, x, zi):
    """Transposed direct form II (the FF-2 recursion) in Python floats; b, a normalised and padded to one length."""
    m = len(a); z = list(zi); y = np.empty(len(x))
    for k, xk in enumerate(x):
        yk = b[0] * xk + (z[0] if m > 1 else 0.0)
        for i in range(m - 2):
            z[i] = b[i + 1] * xk + z[i + 1] - a[i + 1] * yk
        if m > 1:
            z[m - 2] = b[m - 1] * xk - a[m - 1] * yk
        y[k] = yk
    return y


def _zi(b, a):
    """Steady-state initial conditions for a unit step (FF-2): z_i = Σ_{k>i} (b_k − a_k·G), G = Σb/Σa."""
    g = sum(b) / sum(a); m = len(a)
    return [sum(b[k] - a[k] * g for k in range(i + 1, m)) for i in range(m - 1)]


def _filtfilt_py(sections, x, nfact):
    e = _odd_ext(np.asarray(x, float), nfact)
    for _ in range(2):
        for b, a in sections:
            e = _lfilter(b, a, e, [v * e[0] for v in _zi(b, a)])
        e = e[::-1]
    return e[nfact:nfact + len(x)]


def rule_filtfilt(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    y = arr(r["y"]); shape = e["shape"]
    if list(y.shape) != shape:
        return [fail("y: shape of x  [FF-1]", f"got {list(y.shape)}, want {shape}")]
    yt = np.array(e["y_true"], float).reshape(shape)
    n = shape[-1]; l1 = max(1.0, e["l1_impulse"])
    tol = 256 * U * l1 * l1 * math.sqrt(n)
    scale = max(1.0, float(np.max(np.abs(yt))))
    out = [check("y vs FF-1 – FF-3 at 40 digits: max|Δy|/max(1, max|y*|) ≤ 256·u·L1²·√N  [T2]", float(np.max(np.abs(y - yt))) / scale, tol),
           ("pad_length and padding = odd echoed  [FF-1]", r.get("pad_length") == e["pad_length"] and r.get("padding") == "odd", None, None, f"got {r.get('pad_length')}, {r.get('padding')}")]
    # independent recomputation by the runner (Python floats) from the request alone
    if "sos" in req:
        s = np.array(arr(req["sos"]), float).reshape(-1, 6)
        secs = [(list(row[:3] / row[3]), list(row[3:] / row[3])) for row in s]
    else:
        b = list(np.array(req["b"], float)); a = list(np.array(req.get("a", [1.0]), float)); m = max(len(a), len(b))
        b += [0.0] * (m - len(b)); a += [0.0] * (m - len(a)); a0 = a[0]
        secs = [([v / a0 for v in b], [v / a0 for v in a])]
    if e["pad_length"] < n and all(abs(sum(sa)) > 0 for _, sa in secs):
        X = np.atleast_2d(arr(req["x"])); Y = np.atleast_2d(y)
        d = max(float(np.max(np.abs(_filtfilt_py(secs, xc, e["pad_length"]) - yc))) for xc, yc in zip(X, Y)) / scale
        out.append(check("y vs the runner's own FF-1 – FF-3 in floats (same bound, doubled)  [FF-1 – FF-3]", d, 2 * tol))
    return out


def rule_freqz(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    h = np.asarray(arr(r["h"]), complex).ravel(); ht = np.array([complex(*p) for p in e["h_true"]])
    w = np.asarray(arr(r["w"]), float).ravel(); wt = np.array(e["w_true"], float)
    if h.shape != ht.shape or w.shape != wt.shape:
        return [fail("h, w: one value per frequency point  [FZ-1]", f"got {h.shape}/{w.shape}, want {ht.shape}")]
    cn = np.array(e["cond_num"]); cd = np.array(e["cond_den"])
    tol = (16 * (cn + cd) + 16 * U) * np.abs(ht) + np.finfo(float).tiny
    out = [("w bitwise on the declared grid ((span·k)/n; explicit Hz (2π·v)/fs)  [FZ-1, FZ-2]", bool(np.array_equal(w, wt)), None, None, f"max |Δw| = {float(np.max(np.abs(w - wt))):.3e}"),
           check("h vs B/A at 40 digits: |Δh| ≤ (16·(c_num + c_den) + 16u)·|h*| per point  [FZ-3]", float(np.max(np.abs(h - ht) / tol)), 1.0)]
    if e.get("f_true") is not None:
        f = np.asarray(arr(r["f"]), float).ravel()
        out.append(("f = (ω·fs)/(2π) in Hz, bitwise  [FZ-2]", bool(np.array_equal(f, np.array(e["f_true"], float))), None, None, f"max |Δf| = {float(np.max(np.abs(f - np.array(e['f_true'])))):.3e}"))
    # consistency of the derived fields with the returned h (recomputed by the runner)
    mag = np.array([num(v) for v in np.asarray(arr(r["magnitude_db"]), object).ravel()], float)
    ph = np.asarray(arr(r["phase"]), float).ravel()
    ok = np.abs(h) > 0
    dm = float(np.max(np.abs(mag[ok] - 20 * np.log10(np.abs(h[ok]))))) if ok.any() else 0.0
    dp = np.angle(np.exp(1j * (ph[ok] - np.angle(h[ok])))) if ok.any() else np.zeros(1)
    out.append(check("magnitude_db = 20·log10|h| at the returned h  [FZ-5]", dm, 1e-12))
    out.append(check("phase ≡ arg h (mod 2π) at the returned h  [FZ-5]", float(np.max(np.abs(dp))), 1e-12))
    jumps = np.abs(np.diff(ph)) if len(ph) > 1 else np.zeros(1)
    out.append(check("phase unwrapped: no step > π between neighbouring points  [FZ-5]", float(np.max(jumps)) if ok.all() else 0.0, math.pi))
    return out

# ---------------------------------------------------------------- v0.4.33: cheby1, cheby2 (profiles 10.52, 10.53)
def rule_cheby(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    z, p = _cl(r["z"]), _cl(r["p"]); k = float(num(r["k"]))
    if len(z) != len(e["z_true"]) or len(p) != len(e["p_true"]):
        return [fail("z, p counts", f"got {len(z)}, {len(p)}")]
    zt = np.array([complex(a, b) for a, b in e["z_true"]]); pt = np.array([complex(a, b) for a, b in e["p_true"]])
    err = max(_set_err(z, zt) if len(zt) else 0.0, _set_err(p, pt), abs(k - e["k_true"]) / abs(e["k_true"]))
    analog = e["analog"]; edges = e["edges"]; t = e["edge_gain_target"]; kind = e["kind"]; btype = e["type"]
    if analog:
        H = lambda x: k * np.prod(x - z) / np.prod(x - p)
        at = lambda w: 1j * w
    else:
        S = arr(r["sos"]).reshape(-1, 6)
        H = lambda x: np.prod([np.polyval(s[2::-1], 1 / x) / np.polyval(s[:2:-1], 1 / x) for s in S])
        at = lambda w: np.exp(1j * np.pi * w)
    gain = max(abs(abs(H(at(w))) ** 2 / t - 1) for w in edges)
    out = [check("z, p, k vs the exact construction (sets, relative)  [T1]", err, 1e-12),
           ("type, order, domain echo  [O-1]", r.get("type") == btype and r.get("order") == req["order"] and r.get("domain") == ("analog" if analog else "digital"), None, None, f"got {r.get('type')}, {r.get('order')}, {r.get('domain')}"),
           check("|H(edge)|² = 10^(−r/10) at every edge, recomputed from the returned sos (digital) / zpk (analog)  [CH-3, C2-3]", gain, 1e-9)]
    key, meaning = ("passband_ripple_db", "passband_edge") if kind == 1 else ("stopband_attenuation_db", "stopband_edge")
    out.append((f"{key} and edge_meaning = {meaning} echoed  [CH-1, C2-1]", num(r.get(key)) == e["ripple_db"] and r.get("edge_meaning") == meaning, None, None, f"got {r.get(key)}, {r.get('edge_meaning')}"))
    if btype in ("low", "high"):
        w0 = edges[0]
        grid = (w0 * 10 ** np.linspace(-2, 2, 512)) if analog else (np.arange(1, 513) / 513)
        if kind == 1:
            sel = [w for w in grid if (w <= w0) == (btype == "low")]
            g = np.array([abs(H(at(w))) ** 2 for w in sel])
            worst = max(float(np.max(g - 1)), float(np.max(t - g) / t), 0.0)
            out.append(check("type I passband: 10^(−Rp/10) ≤ |H|² ≤ 1 on 512 points, recomputed by the runner  [CH-3]", worst, 1e-9))
        else:
            sel = [w for w in grid if (w >= w0) == (btype == "low")]
            g = np.array([abs(H(at(w))) ** 2 for w in sel])
            out.append(check("type II stopband: |H|² ≤ 10^(−Rs/10) on 512 points, recomputed by the runner  [C2-3]", max(float(np.max(g / t - 1)), 0.0), 1e-9))
    b = np.array([num(v) for v in r["b"]]); a = np.array([num(v) for v in r["a"]])
    grid = (1j * np.prod(edges) ** (1 / len(edges)) * 10 ** np.linspace(-2, 2, 64)) if analog else np.exp(1j * np.pi * (np.arange(64) + 0.5) / 64)
    Hz = np.array([k * np.prod(x - z) / np.prod(x - p) for x in grid])
    Hb = np.array([np.polyval(b, x) / np.polyval(a, x) if analog else np.polyval(b[::-1], 1 / x) / np.polyval(a[::-1], 1 / x) for x in grid])
    dev = float(np.max(np.abs(Hb - Hz)) / np.max(np.abs(Hz)))
    warned = any(w.get("code") == "W.NUMERICAL.ILL_CONDITIONED" for w in env.get("warnings") or [])
    out.append(("W.NUMERICAL.ILL_CONDITIONED exactly when the b/a response deviates > 1e-8 (recomputed by the runner)  [BW-4]", warned == (dev > 1e-8), None, None, f"deviation {dev:.2e}, warned {warned}"))
    return out




# ---------------------------------------------------------------- signal.design.ellip (profile 10.95, parity.yaml: T1)
def rule_ellip(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    z, p = _cl(r["z"]), _cl(r["p"]); k = float(num(r["k"]))
    if len(z) != len(e["z_true"]) or len(p) != len(e["p_true"]):
        return [fail("z, p counts", f"got {len(z)}, {len(p)}")]
    zt = np.array([complex(a, b) for a, b in e["z_true"]]); pt = np.array([complex(a, b) for a, b in e["p_true"]])
    err = max(_set_err(z, zt) if len(zt) else 0.0, _set_err(p, pt), abs(k - e["k_true"]) / abs(e["k_true"]))
    analog = e["analog"]; edges = np.array(e["edges"], float); t = e["edge_gain_target"]
    if analog:
        H = lambda x: k * np.prod(x - z) / np.prod(x - p)
        at = lambda w: 1j * w
    else:
        S = arr(r["sos"]).reshape(-1, 6)
        H = lambda x: np.prod([np.polyval(s[2::-1], 1 / x) / np.polyval(s[:2:-1], 1 / x) for s in S])
        at = lambda w: np.exp(1j * np.pi * w)
    gain = max(abs(abs(H(at(w))) ** 2 / t - 1) for w in edges)
    out = [check("z, p, k vs the exact construction (sets, relative; 1e-10 for high-order ill-conditioned elliptic roots)  [T1]", err, 1e-10),
           ("type, order, domain echo  [O-1]", r.get("type") == e["type"] and r.get("order") == req["order"] and r.get("domain") == ("analog" if analog else "digital"), None, None, f"got {r.get('type')}, {r.get('order')}, {r.get('domain')}"),
           ("passband_ripple_db, stopband_attenuation_db, edge_meaning = passband_edge echoed  [EL-1]", num(r.get("passband_ripple_db")) == e["rp"] and num(r.get("stopband_attenuation_db")) == e["rs"] and r.get("edge_meaning") == "passband_edge", None, None, f"got {r.get('passband_ripple_db')}, {r.get('stopband_attenuation_db')}, {r.get('edge_meaning')}"),
           check("|H(passband edge)|² = 1/(1 + ε²) at every passband edge, recomputed from the returned sos / zpk  [EL-2]", gain, 1e-9)]
    co = r.get("cutoff") or {}
    ce = np.array(co.get("rad_s" if analog else "normalized", []), float)
    out.append(check("cutoff echoes the passband edge(s) in the request's unit  [O-1]", float(np.max(np.abs(ce - edges)) / max(1.0, float(np.max(np.abs(edges))))) if ce.size == edges.size else 1.0, 1e-12))
    so = r.get("stopband_edge") or {}
    se = np.array(so.get("rad_s" if analog else "normalized", []), float)
    want_se = np.array(e["stop_edges"], float)
    serr = float(np.max(np.abs(se - want_se) / np.maximum(1.0, np.abs(want_se)))) if se.size == want_se.size else 1.0
    out.append(check("derived stopband_edge matches the golden edge from 1/sqrt(m)  [EL-3]", serr, 1e-9))
    if not analog and req.get("cutoff_hz") is not None:
        hz = np.array(so.get("hz", []), float)
        want_hz = want_se * req["sample_rate_hz"] / 2.0
        herr = float(np.max(np.abs(hz - want_hz) / np.maximum(1.0, np.abs(want_hz)))) if hz.size == want_hz.size else 1.0
        out.append(check("stopband_edge.hz = normalized · fs/2 when sample_rate_hz is given  [EL-3]", herr, 1e-12))
    trg = np.atleast_1d(arr(r["transition_ratio"]) if isinstance(r.get("transition_ratio"), list) else np.array([num(r.get("transition_ratio"))]))
    want_tr = np.array(e["transition_ratio"], float)
    trerr = float(np.max(np.abs(trg - want_tr) / np.maximum(1.0, np.abs(want_tr)))) if trg.size == want_tr.size else 1.0
    out.append(check("transition_ratio = stopband_edge / passband_edge per edge  [EL-3]", trerr, 1e-9))
    stop_target = 10 ** (-e["rs"] / 10)
    sgain = max(abs(abs(H(at(w))) ** 2 / stop_target - 1) for w in se) if se.size else 0.0
    out.append(check("|H(stopband_edge)|² = 10^(−Rs/10) at every derived stopband edge, recomputed from the returned sos / zpk  [EL-4]", sgain, 1e-8))
    b = np.array([num(v) for v in r["b"]]); a = np.array([num(v) for v in r["a"]])
    grid = (1j * np.prod(edges) ** (1 / len(edges)) * 10 ** np.linspace(-2, 2, 64)) if analog else np.exp(1j * np.pi * (np.arange(64) + 0.5) / 64)
    Hz = np.array([k * np.prod(x - z) / np.prod(x - p) for x in grid])
    Hb = np.array([np.polyval(b, x) / np.polyval(a, x) if analog else np.polyval(b[::-1], 1 / x) / np.polyval(a[::-1], 1 / x) for x in grid])
    dev = float(np.max(np.abs(Hb - Hz)) / np.max(np.abs(Hz)))
    warned = any(w.get("code") == "W.NUMERICAL.ILL_CONDITIONED" for w in env.get("warnings") or [])
    out.append(("W.NUMERICAL.ILL_CONDITIONED exactly when the b/a response deviates > 1e-8 (recomputed by the runner)  [EL-5]", warned == (dev > 1e-8), None, None, f"deviation {dev:.2e}, warned {warned}"))
    return out


# ---------------------------------------------------------------- v0.4.38: expm, schur, lstsq (profiles 10.56 – 10.58)
def _flat_or_mat(obj, shape):
    a = np.array(obj["data"] if isinstance(obj, dict) and "data" in obj else obj, dtype=float).reshape(shape)
    return a


def _kappa_num(v):
    if v is None:
        return 0.0
    if v == "Inf":
        return float("inf")
    return float(v)


def rule_expm(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = case["expected"]; r = env["result"]
    n = int(e["shape"][0])
    E = arr(r["E"]).reshape(n, n)
    Et = np.array(e["E"], dtype=float).reshape(n, n)
    A = arr(req["A"]).reshape(n, n)
    nt = float(np.linalg.norm(Et))
    d = float(np.linalg.norm(E - Et)) / nt if nt else float(np.linalg.norm(E))
    k = _kappa_num(e.get("kappa_lower"))
    if not np.isfinite(k):
        k = 0.0
    scale = max(1.0, k, float(np.linalg.norm(A)))
    tol = 64 * n * U * scale
    af = max(float(np.linalg.norm(A)), np.finfo(float).tiny)
    ef = max(float(np.linalg.norm(E)), np.finfo(float).tiny)
    comm = float(np.linalg.norm(A @ E - E @ A)) / (af * ef)
    claims = (env.get("trust") or {}).get("checks") or {}
    out = [check("E vs the true expm: ‖ΔE‖_F/‖E‖_F ≤ 64·n·u·max(1, κ_lower, ‖A‖_F)  [EM-7]", d, tol),
           check("commutation residual ‖A·E − E·A‖_F/(‖A‖_F·‖E‖_F), recomputed by the runner  [EM-3]", comm, 1e-8),
           ("method is scaling_squaring_pade13  [EM-2]", r.get("method") == "scaling_squaring_pade13", None, None, f"got {r.get('method')}")]
    if claims.get("residual_small") is True:
        out.append(("claim: residual_small = true agrees with the recomputed commutation residual  [E-11b]", comm <= 1e-8, None, None, f"ρ = {comm:.3e}"))
    return out


def _cmat(obj, n):
    return arr(obj).reshape(n, n)


def _dlanv2_blocks(T):
    """Return an error string if real T is not quasi-triangular in dlanv2 standard form, else None."""
    n = T.shape[0]
    i = 0
    while i < n:
        if i + 1 < n and abs(T[i + 1, i]) > 0:
            # 2×2 block starting at i
            a00, a01, a10, a11 = T[i, i], T[i, i + 1], T[i + 1, i], T[i + 1, i + 1]
            if abs(a00 - a11) > 100 * n * U * max(1.0, abs(a00), abs(a11)):
                return f"2×2 block at {i}: diagonal entries differ ({a00}, {a11})"
            if not (a01 > 0 and a01 * a10 < 0):
                return f"2×2 block at {i} is not dlanv2 standard form (β={a01}, γ={a10})"
            # nothing below the block in column i, i+1
            for r in range(i + 2, n):
                if T[r, i] != 0.0 or T[r, i + 1] != 0.0:
                    return f"T[{r},{i}] or T[{r},{i+1}] below a 2×2 block is nonzero"
            i += 2
        else:
            for r in range(i + 1, n):
                if T[r, i] != 0.0:
                    return f"T[{r},{i}] below the diagonal is nonzero (expected 1×1 block)"
            i += 1
    return None


def _match_eigs(got, want, n):
    used = [False] * len(got)
    pe = 0.0
    for w in want:
        best_j, best_d = None, float("inf")
        for j, g in enumerate(got):
            if used[j]:
                continue
            d = abs(g - w)
            if d < best_d:
                best_j, best_d = j, d
        if best_j is None:
            return float("inf")
        used[best_j] = True
        pe = max(pe, best_d / max(1.0, abs(w)))
    return pe


def rule_schur(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = case["expected"]; r = env["result"]
    n = int(e["n"])
    form = r.get("form")
    out = [("form echoes the request (default real)  [SH-1]", form == e["form"], None, None, f"got {form}, want {e['form']}")]
    A = arr(req["A"]).reshape(n, n)
    af = max(float(np.linalg.norm(A)), np.finfo(float).tiny)
    thr = 100 * n * U
    if form == "real":
        Um = arr(r["U"]).reshape(n, n); T = arr(r["T"]).reshape(n, n)
        rec = float(np.linalg.norm(Um @ T @ Um.T - A)) / af
        ortho = float(np.linalg.norm(Um.T @ Um - np.eye(n))) / math.sqrt(n)
        out += [check("reconstruction ‖U·T·Uᵀ − A‖_F/‖A‖_F, recomputed by the runner  [SH-5]", rec, thr),
                check("orthogonality ‖UᵀU − I‖_F/√n, recomputed by the runner  [SH-5]", ortho, thr)]
        err = _dlanv2_blocks(T)
        out.append(("T is quasi-triangular in dlanv2 standard form  [SH-2]", err is None, None, None, err or ""))
    else:
        Um = _cmat(r["U"], n); T = _cmat(r["T"], n)
        rec = float(np.linalg.norm(Um @ T @ Um.conj().T - A)) / af
        uni = float(np.linalg.norm(Um.conj().T @ Um - np.eye(n))) / math.sqrt(n)
        out += [check("reconstruction ‖U·T·Uᴴ − A‖_F/‖A‖_F, recomputed by the runner  [SH-5]", rec, thr),
                check("unitarity ‖UᴴU − I‖_F/√n, recomputed by the runner  [SH-5]", uni, thr)]
        lower = np.tril(T, -1)
        out.append(("T is upper triangular  [SH-3]", float(np.linalg.norm(lower)) == 0.0, None, None, f"‖tril(T, −1)‖ = {float(np.linalg.norm(lower)):.3e}"))
    got = arr(r["values"]).ravel()
    want = np.array([complex(z[0], z[1]) for z in e["values"]], dtype=complex)
    pe = _match_eigs(got, want, n)
    out.append(check("values: matched set |Δλ|/max(1, |λ|) ≤ 64·n·u  [SH-5]", pe, 64 * n * U))
    return out


def _rank_cut(s, m, n, tol=None):
    s = np.asarray(s, dtype=float)
    if tol is None:
        t = max(m, n) * float(np.spacing(s[0])) if (len(s) and s[0] != 0) else max(m, n) * 5e-324
        supplied = False
    else:
        t = float(tol); supplied = True
    rank = int(np.sum(s > t))
    amb = any((t / 10) < v <= (100 * t) for v in s)
    return t, rank, amb, supplied


def rule_lstsq(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = case["expected"]; r = env["result"]
    m, n = int(e["m"]), int(e["n"])
    A = arr(req["A"]).reshape(m, n)
    Braw = arr(req["B"])
    b_1d = Braw.ndim == 1 or (isinstance(req["B"], dict) and len(req["B"].get("shape", [])) == 1)
    B = Braw.reshape(m, -1)
    k = B.shape[1]
    X = arr(r["X"])
    if b_1d:
        if X.shape != (n,):
            return [fail("X: shape [n]", f"got {X.shape}")]
        X = X.reshape(n, 1)
    elif X.shape != (n, k):
        return [fail("X: shape [n, k]", f"got {X.shape}, want {(n, k)}")]
    s = np.linalg.svd(A, compute_uv=False)
    t, rank_re, amb_re, _ = _rank_cut(s, m, n, req.get("tol"))
    claims = (env.get("trust") or {}).get("checks") or {}
    warned = any(w.get("code") == "W.NUMERICAL.RANK_AMBIGUOUS" for w in (env.get("warnings") or []))
    flagged = bool(case.get("expect_warning") == "W.NUMERICAL.RANK_AMBIGUOUS" or case.get("expect_postcondition_failed"))
    if flagged or amb_re and case.get("expect_warning"):
        return [("flagged case: RANK_AMBIGUOUS present and rank_well_separated = false  [LM-3]",
                 warned and claims.get("rank_well_separated") is False, None, None,
                 f"warned={warned}, rank_well_separated={claims.get('rank_well_separated')}")]
    Xt = np.array(e["X"], dtype=float).reshape(n, k)
    nt = float(np.linalg.norm(Xt))
    d = float(np.linalg.norm(X - Xt)) / nt if nt else float(np.linalg.norm(X))
    kappa = max(1.0, float(e.get("cond_r") or 1.0))
    tol = 64 * max(m, n) * U * kappa
    # truncated residual A_r = U_r Σ_r V_rᵀ
    rr = int(r.get("rank"))
    if rr > 0:
        Um, ss, Vt = np.linalg.svd(A, full_matrices=False)
        Ur, sr, VrT = Um[:, :rr], ss[:rr], Vt[:rr]
        ArX_B = (sr[:, None] * (VrT @ X)) - (Ur.T @ B)
        atr = float(np.linalg.norm(sr[:, None] * ArX_B))
        afro_r = float(np.linalg.norm(sr))
        xf = float(np.linalg.norm(X)); bf = float(np.linalg.norm(B))
        denom = afro_r * (float(np.linalg.norm(ArX_B)) + afro_r * xf) + bf
        eta = atr / denom if denom else 0.0
        # min-norm: V_{r:} X ≈ 0
        if Vt.shape[0] >= n:
            Vfull = Vt
        else:
            # complete to n rows via a thin SVD of a padded identity — use full_matrices SVD of A^T A? simpler: full V from full_matrices=True
            _, _, Vt_f = np.linalg.svd(A, full_matrices=True)
            Vfull = Vt_f
        nrm_null = float(np.linalg.norm(Vfull[rr:] @ X)) / max(xf, np.finfo(float).tiny)
    else:
        eta = 0.0
        nrm_null = 0.0 if float(np.linalg.norm(X)) == 0 else float("inf")
    min_thr = 100 * max(m, n) * U * kappa
    rn = arr(r["residual_norms"]).ravel()
    rnw = np.linalg.norm(A @ X - B, axis=0)
    rscale = 100 * max(m, n) * U * max(float(np.linalg.norm(B)), float(np.linalg.norm(A)) * float(np.linalg.norm(X)), 1.0)
    out = [check("X vs the true min-norm least-squares solution: ‖ΔX‖_F/‖X‖_F ≤ 64·max(m, n)·u·max(1, κ_r)  [LM-6]", d, tol),
           ("rank equals the true rank (same cut as rank/pinv, X-4c)  [LM-3]", r.get("rank") == e["rank"], None, None, f"got {r.get('rank')}, want {e['rank']}; numpy cut {rank_re}"),
           check("residual_norms vs ‖A·X − B‖₂, recomputed by the runner  [LM-2]", float(np.linalg.norm(rn - rnw)), rscale),
           check("truncated normal-equation residual, recomputed by the runner  [LM-4]", eta, 1e-8),
           check("min-norm: ‖V_{r+1:n}ᵀ·X‖_F/‖X‖_F, recomputed by the runner  [LM-4]", nrm_null, min_thr)]
    if claims.get("residual_small") is True:
        out.append(("claim: residual_small = true agrees with the recomputed truncated residual  [E-11b]", eta <= 1e-8, None, None, f"η = {eta:.3e}"))
    return out



# ---------------------------------------------------------------- v0.4.39: stats.describe.moments / quantile (profiles 10.59 – 10.60)
def _stat_vals(o):
    if o is None:
        return np.array([])
    if isinstance(o, dict) and "data" in o:
        return np.ravel(arr(o))
    if isinstance(o, list):
        return np.array([num(x) for x in np.ravel(np.array(o, dtype=object))], dtype=float)
    return np.array([num(o)], dtype=float)


def _stat_slices(x, dim, omit_nan):
    a = np.atleast_1d(np.asarray(x, dtype=float))
    if a.ndim == 1:
        raws = [a]
    elif dim == 1:
        raws = [a[:, j] for j in range(a.shape[1])]
    else:
        raws = [a[i, :] for i in range(a.shape[0])]
    out = []
    for s in raws:
        if not omit_nan and np.any(np.isnan(s)):
            out.append(None)  # includenan → all NaN
        else:
            out.append(s[~np.isnan(s)] if omit_nan else s)
    return out


def _stat_dim(req, a):
    if "dim" in req:
        return int(req["dim"])
    if a.ndim == 1:
        return 1
    m, n = a.shape
    return 1 if m > 1 else (2 if n > 1 else 1)


def _mean_var_exact(used, sample):
    n = len(used)
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    if any(not math.isfinite(float(v)) for v in used):
        mu = sum(float(v) for v in used) / n
        if n == 1 and sample:
            st = 0.0 if math.isfinite(float(used[0])) else float("nan")
            return mu, st, st * st if st == 0 else float("nan")
        ssq = sum((float(v) - mu) ** 2 for v in used)
        den = (n - 1) if sample else n
        var = ssq / den
        return mu, math.sqrt(var) if var >= 0 and math.isfinite(var) else var, var
    xs = [Fraction(float(v)) for v in used]
    mu = sum(xs, Fraction(0)) / n
    if n == 1 and sample:
        return float(mu), 0.0, 0.0
    ssq = sum((v - mu) ** 2 for v in xs)
    den = (n - 1) if sample else n
    var = ssq / den
    return float(mu), math.sqrt(float(var)), float(var)


def _type5(xs, p):
    xs = sorted(float(v) for v in xs)
    n = len(xs)
    if n == 0:
        return float("nan")
    if n == 1:
        return xs[0]
    nP = Fraction(n) * Fraction(float(p))
    k = int(nP + Fraction(1, 2))
    if k <= 0:
        return xs[0]
    if k >= n:
        return xs[-1]
    w = nP - (Fraction(k) - Fraction(1, 2))
    return float(Fraction(xs[k - 1]) + w * (Fraction(xs[k]) - Fraction(xs[k - 1])))


def _ulp_err(g, w, budget):
    if math.isnan(g) and math.isnan(w):
        return 0.0
    if math.isinf(g) and math.isinf(w) and (g > 0) == (w > 0):
        return 0.0
    if not math.isfinite(g) or not math.isfinite(w):
        return float("inf")
    scale = max(abs(w), 1.0)
    return abs(g - w) / max(budget * U * scale, np.finfo(float).tiny)


def rule_moments(case, env, manifest, req=None, expected=None):
    req = req or case["request"]
    r = env["result"]
    a = arr(req["x"]) if isinstance(req["x"], dict) else np.asarray(req["x"], dtype=float)
    a = np.atleast_1d(np.asarray(a, dtype=float))
    omit = req.get("nanflag", "includenan") == "omitnan"
    sample = req.get("normalization", "sample") == "sample"
    dim = _stat_dim(req, a)
    means, stds, vars_ = [], [], []
    for used in _stat_slices(a, dim, omit):
        if used is None:
            means.append(float("nan")); stds.append(float("nan")); vars_.append(float("nan"))
        else:
            mu, st, va = _mean_var_exact(used, sample)
            means.append(mu); stds.append(st); vars_.append(va)
    gm, gs, gv = _stat_vals(r["mean"]), _stat_vals(r["std"]), _stat_vals(r["var"])
    if gm.size != len(means):
        return [fail("mean: shape matches the reduction of x  [10.59 SM-3]", f"got {gm} vs {means}")]
    em = max(_ulp_err(float(g), float(w), 8) for g, w in zip(gm, means))
    ev = max(_ulp_err(float(g), float(w), 32) for g, w in zip(gv, vars_))
    es = max(_ulp_err(float(g), float(w), 32) for g, w in zip(gs, stds))
    out = [check("mean vs the exact rational mean of the stored data, recomputed by the runner: ≤ 8 ulps  [10.59 SM-7]", em, 1.0),
           check("var vs the exact second moment, recomputed by the runner: ≤ 32 ulps · max(1, |truth|)  [10.59 SM-7]", ev, 1.0),
           check("std vs sqrt of the exact second moment: ≤ 32 ulps · max(1, |truth|)  [10.59 SM-7]", es, 1.0),
           ("nanflag and normalization echo the request (defaults includenan, sample)  [10.59 SM-2, SM-5]",
            r.get("nanflag") == req.get("nanflag", "includenan") and r.get("normalization") == req.get("normalization", "sample"),
            None, None, f"{r.get('nanflag')} {r.get('normalization')}")]
    if "skewness" not in r:
        return out + [fail("skewness / kurtosis / mode present  [10.59 SM-8, SM-9]", "missing")]
    return out + _higher_moment_checks(req, r, env, a, dim, omit)


def _higher_moment_checks(req, r, env, a, dim, omit):
    """SM-8 … SM-10, recomputed by the runner: exact central moments of the stored data (Fractions) with 60-digit
    roots; the budget 64u·(1 + max|x|/σ)·(4 + |g1| + |g2|) (× the bias-correction factor) comes from the data, not
    from the implementation. Mode exactly (NaN ignored, ties → smallest). Roots with the standard library's decimal
    (60 digits), so the suite needs no mpmath."""
    import decimal
    ctx = decimal.Context(prec=60)
    D = lambda f: ctx.divide(decimal.Decimal(f.numerator), decimal.Decimal(f.denominator))
    NAN = decimal.Decimal("NaN")
    corrected = bool(req.get("bias_correction", False))
    raws = [a] if a.ndim == 1 else ([a[:, j] for j in range(a.shape[1])] if dim == 1 else [a[i, :] for i in range(a.shape[0])])
    gs, gk, gm, gc = _stat_vals(r["skewness"]), _stat_vals(r["kurtosis"]), _stat_vals(r["mode"]), _stat_vals(r["mode_count"])
    worst, unresolved, mode_ok, nan_ok = 0.0, False, True, True
    for k, (used, raw) in enumerate(zip(_stat_slices(a, dim, omit), raws)):
        xs = sorted(float(v) + 0.0 for v in raw if not math.isnan(float(v)))
        best, bn, i = (float("nan"), 0, 0)
        while i < len(xs):
            j = i
            while j < len(xs) and xs[j] == xs[i]:
                j += 1
            if j - i > bn:
                best, bn = xs[i], j - i
            i = j
        if not ((gm[k] == best or (math.isnan(gm[k]) and math.isnan(best))) and int(gc[k]) == bn):
            mode_ok = False
        if used is None or len(used) == 0 or not np.all(np.isfinite(used)) or np.all(used == used[0]):
            nan_ok &= bool(math.isnan(gs[k]) and math.isnan(gk[k]))
            continue
        n = len(used)
        F = [Fraction(float(v)) for v in used]
        mu = sum(F, Fraction(0)) / n
        m2 = sum((v - mu) ** 2 for v in F) / n
        m3 = sum((v - mu) ** 3 for v in F) / n
        m4 = sum((v - mu) ** 4 for v in F) / n
        g1 = ctx.divide(D(m3), ctx.multiply(D(m2), ctx.sqrt(D(m2))))
        g2 = D(m4 / (m2 * m2))
        amax = float(np.max(np.abs(used)))
        sig = math.sqrt(float(m2))
        if U * amax / sig > 1e-8:
            unresolved = True
            continue
        budget = 64 * U * (1 + amax / sig) * (4 + abs(float(g1)) + abs(float(g2)))
        if corrected:
            g1 = ctx.divide(ctx.multiply(g1, ctx.sqrt(decimal.Decimal((n - 1) * n))), decimal.Decimal(n - 2)) if n >= 3 else NAN
            g2 = 3 + ctx.divide(decimal.Decimal(n - 1), decimal.Decimal((n - 2) * (n - 3))) * ((n + 1) * g2 - 3 * (n - 1)) if n >= 4 else NAN
            budget *= (n - 1) * (n + 1) / ((n - 2) * (n - 3)) if n >= 4 else (math.sqrt((n - 1) * n) / (n - 2) if n >= 3 else 1)
        for got, want in ((gs[k], g1), (gk[k], g2)):
            if want.is_nan():
                nan_ok &= bool(math.isnan(got))
            else:
                worst = max(worst, abs(got - float(want)) / budget)
    claimed = ((env.get("trust") or {}).get("checks") or {}).get("higher_moments_resolved")
    return [check("skewness / kurtosis vs the exact central moments (runner, 60 digits): |Δ| ≤ 64u·(1 + max|x|/σ)·(4 + |g1| + |g2|)  [10.59 SM-8, SM-10]", worst, 1.0),
            ("skewness / kurtosis are NaN exactly where SM-8 defines them (constant slice, n < 3 / 4 with correction, NaN / Inf)  [10.59 SM-8]", nan_ok, None, None, f"{gs} {gk}"),
            ("mode and mode_count: most frequent non-NaN value, ties → smallest  [10.59 SM-9]", mode_ok, None, None, f"{gm} {gc}"),
            ("higher_moments_resolved is false exactly when u·max|x|/σ > 1e-8 on some slice  [10.59 SM-10]", claimed == (not unresolved), None, None, f"claimed {claimed}, runner {not unresolved}"),
            ("bias_correction echo (default false)  [10.59 SM-8]", r.get("bias_correction") == corrected, None, None, f"{r.get('bias_correction')}")]


def rule_quantile(case, env, manifest, req=None, expected=None):
    req = req or case["request"]
    r = env["result"]
    a = arr(req["x"]) if isinstance(req["x"], dict) else np.asarray(req["x"], dtype=float)
    a = np.atleast_1d(np.asarray(a, dtype=float))
    omit = req.get("nanflag", "includenan") == "omitnan"
    dim = _stat_dim(req, a)
    if "probabilities" in req:
        probs = [float(p) for p in req["probabilities"]]
    elif "percentiles" in req:
        probs = [float(p) / 100.0 for p in req["percentiles"]]
    else:
        probs = None
    meds, qrows = [], []
    for used in _stat_slices(a, dim, omit):
        if used is None or len(used) == 0:
            meds.append(float("nan"))
            qrows.append([float("nan")] * (len(probs) if probs else 0))
        else:
            meds.append(_type5(used, 0.5))
            qrows.append([_type5(used, p) for p in (probs or [])])
    gm = _stat_vals(r["median"])
    if gm.size != len(meds):
        return [fail("median: shape matches the reduction of x  [10.60 QQ-4]", f"got {gm} vs {meds}")]
    em = max(_ulp_err(float(g), float(w), 4) for g, w in zip(gm, meds))
    out = [check("median vs the type-5 quantile at p = 1/2, recomputed by the runner: ≤ 4 ulps  [10.60 QQ-7]", em, 1.0),
           ("method is matlab_type5  [10.60 QQ-3]", r.get("method") == "matlab_type5", None, None, str(r.get("method"))),
           ("nanflag echoes the request (default includenan)  [10.60 QQ-2]", r.get("nanflag") == req.get("nanflag", "includenan"), None, None, str(r.get("nanflag")))]
    if probs is not None:
        # operator layout: dim 1 → [k, n] (p major, then slice); dim 2 → [m, k]; vector → [k]
        want = []
        if a.ndim == 1 or (a.ndim == 2 and dim == 1):
            # [k, n_slices]: want[t][j] wait qrows[j][t]
            k, ns = len(probs), len(qrows)
            want = [qrows[j][t] for t in range(k) for j in range(ns)]
        else:
            k, ns = len(probs), len(qrows)
            want = [qrows[i][t] for i in range(ns) for t in range(k)]
        gq = _stat_vals(r["quantiles"])
        if gq.size != len(want):
            return out + [fail("quantiles: shape matches the queries  [10.60 QQ-5]", f"got {gq} vs {want}")]
        eq = max(_ulp_err(float(g), float(w), 4) for g, w in zip(gq, want))
        out.insert(1, check("quantiles vs the type-5 formula, recomputed by the runner: ≤ 4 ulps  [10.60 QQ-7]", eq, 1.0))
    else:
        out.append(("quantiles is null when no query was given  [10.60 QQ-4]", r.get("quantiles") is None, None, None, str(r.get("quantiles"))))
    return out





def _fd_jacobian(funs, x, h=1e-6):
    """Central difference with a per-variable relative step (adequate when residual units are
    scaled by 1e3 or parameters are O(1e3); a fixed absolute h=1e-8 was too noisy there)."""
    x = [float(v) for v in x]
    f0 = [float(f(*x)) for f in funs]
    m, n = len(funs), len(x)
    J = [[0.0] * n for _ in range(m)]
    for j in range(n):
        hj = h * max(1.0, abs(x[j]))
        xp = list(x); xp[j] = x[j] + hj
        xm = list(x); xm[j] = x[j] - hj
        fp = [float(f(*xp)) for f in funs]
        fm = [float(f(*xm)) for f in funs]
        for i in range(m):
            J[i][j] = (fp[i] - fm[i]) / (2.0 * hj)
    return f0, J


def _stationarity(J, r):
    import math
    m = len(r); n = len(J[0]) if J else 0
    g = [sum(J[i][j] * r[i] for i in range(m)) for j in range(n)]
    gn = math.sqrt(sum(v * v for v in g))
    rn = math.sqrt(sum(v * v for v in r))
    jf = math.sqrt(sum(J[i][j] * J[i][j] for i in range(m) for j in range(n)))
    return gn / (jf * rn + rn + 1.0)


def _bounds_arrays(req, n):
    lb = req.get("lb")
    ub = req.get("ub")
    lv = [num(x) for x in lb] if lb is not None else [-float("inf")] * n
    uv = [num(x) for x in ub] if ub is not None else [float("inf")] * n
    return lv, uv


def _active_arrays(x, lb, ub):
    lo, up, fx = [], [], []
    for i in range(len(x)):
        if lb[i] == ub[i]:
            fx.append(i)
        elif lb[i] > -float("inf") and x[i] <= lb[i]:
            lo.append(i)
        elif ub[i] < float("inf") and x[i] >= ub[i]:
            up.append(i)
    return lo, up, fx


def _column_scales(J):
    m = len(J); n = len(J[0]) if m else 0
    out = []
    for j in range(n):
        s = math.sqrt(sum(J[i][j] * J[i][j] for i in range(m)))
        out.append(s if s > 0.0 else 1.0)
    return out


def _blocked_mask(J, r, x, lb, ub):
    m = len(r); n = len(x)
    g = [sum(J[i][j] * r[i] for i in range(m)) for j in range(n)]
    return [lb[j] == ub[j] or (lb[j] > -float("inf") and x[j] <= lb[j] and g[j] > 0.0)
            or (ub[j] < float("inf") and x[j] >= ub[j] and g[j] < 0.0) for j in range(n)]


def _scaled_eta(J, r, x, lb, ub):
    """Column-scaled projected stationarity η_s (Higham denominator): D_j = ‖J_{:,j}‖₂."""
    d = _column_scales(J)
    m = len(r); n = len(x)
    g = [sum(J[i][j] * r[i] for i in range(m)) for j in range(n)]
    blocked = _blocked_mask(J, r, x, lb, ub)
    gp = [0.0 if blocked[j] else g[j] / d[j] for j in range(n)]
    jsf = sum((J[i][j] / d[j]) ** 2 for j in range(n) if not blocked[j] for i in range(m))
    dxn = math.sqrt(sum((d[j] * x[j]) ** 2 for j in range(n) if not blocked[j]))
    rn = math.sqrt(sum(v * v for v in r))
    return math.sqrt(sum(v * v for v in gp)) / (math.sqrt(jsf) * (rn + dxn) + rn + 1.0)


def _lambda_want(J, r, x, lb, ub):
    m = len(r); n = len(x)
    g = [sum(J[i][j] * r[i] for i in range(m)) for j in range(n)]
    lo = [0.0] * n; up = [0.0] * n
    for j in range(n):
        at_lo = lb[j] == ub[j] or (lb[j] > -float("inf") and x[j] <= lb[j])
        at_up = lb[j] == ub[j] or (ub[j] < float("inf") and x[j] >= ub[j])
        if at_lo and g[j] > 0.0:
            lo[j] = g[j]
        if at_up and g[j] < 0.0:
            up[j] = -g[j]
    return lo, up, g


def rule_lsqnonlin(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    x = [float(num(v)) for v in r["x"]]
    funs = [_expr(s, req["unknowns"], req.get("params", {})) for s in req["residuals"]]
    F = [f(*x) for f in funs]
    fr = [float(num(v)) for v in r["residual"]]
    resnorm = float(num(r["resnorm"]))
    want = e["x_true"]
    if e.get("manifold") and e["manifold"].get("residual_zero"):
        # any global minimiser: residual must vanish; the recorded x_true is one point on the set
        err = math.sqrt(sum(v * v for v in F))
        xchk = check("residual vanishes on the known global-min set (underdetermined)  [10.61 LN-7]", err, 1e-8)
    else:
        scale = max(1.0, max(abs(v) for v in want))
        err = max(abs(a - b) for a, b in zip(x, want)) / scale
        xchk = check("x vs the known minimiser: max|Δx|/max(1, |x*|) ≤ 1e-8  [10.61 LN-7 T2]", err, 1e-8)
    _, J = _fd_jacobian(funs, x)
    lb, ub = _bounds_arrays(req, len(x))
    bounded = any(v > -float("inf") for v in lb) or any(v < float("inf") for v in ub)
    eta = _scaled_eta(J, F, x, lb, ub)
    lo, up, fx = _active_arrays(x, lb, ub)
    feas_tol = [1e-9 * max(1.0, abs(v)) for v in lb + ub]
    feasible = all(lb[j] - feas_tol[j] <= x[j] <= ub[j] + feas_tol[len(x) + j] for j in range(len(x)))
    ab = r.get("active_bounds") or {}
    ab_ok = list(ab.get("lower", [])) == lo and list(ab.get("upper", [])) == up and list(ab.get("fixed", [])) == fx
    bu = r.get("bounds_used") or {}
    bu_lb = [num(v) for v in bu.get("lb", [])]
    bu_ub = [num(v) for v in bu.get("ub", [])]
    bu_ok = len(bu_lb) == len(lb) and len(bu_ub) == len(ub) and all(a == b for a, b in zip(bu_lb, lb)) and all(a == b for a, b in zip(bu_ub, ub))
    d = _column_scales(J)
    rn = math.sqrt(sum(v * v for v in F))
    dxn = math.sqrt(sum((d[j] * x[j]) ** 2 for j in range(len(x))))
    r_scale = max(1.0, max((abs(v) for v in F), default=0.0), max((abs(d[j] * x[j]) for j in range(len(x))), default=0.0))
    rerr = max((abs(a - b) for a, b in zip(F, fr)), default=0.0) / r_scale
    wl, wu, g = _lambda_want(J, F, x, lb, ub)
    lam = r.get("lambda") or {}
    gl = [float(num(v)) for v in lam.get("lower", [])]
    gu = [float(num(v)) for v in lam.get("upper", [])]
    lam_ok = len(gl) == len(x) and len(gu) == len(x) and all(v >= -1e-12 for v in gl + gu) and \
        all(abs(a - b) <= 1e-6 * max(1.0, abs(b)) + 1e-9 for a, b in zip(gl, wl)) and \
        all(abs(a - b) <= 1e-6 * max(1.0, abs(b)) + 1e-9 for a, b in zip(gu, wu))
    kkt = max((abs(g[j] - (gl[j] - gu[j])) / (max(1.0, d[j]) * max(1.0, rn, dxn)) for j in range(len(x))), default=0.0)
    x0_in = [float(v) for v in req.get("x0", [])]
    x0_want = [min(max(v, lb[j]), ub[j]) for j, v in enumerate(x0_in)]
    x0_got = [float(num(v)) for v in r.get("x0_effective", [])]
    x0_ok = len(x0_got) == len(x0_want) and all(abs(a - b) <= 1e-12 * max(1.0, abs(b)) for a, b in zip(x0_got, x0_want))
    codes = [w.get("code") for w in env.get("warnings", [])]
    want_warn = case.get("expected_warning") or e.get("expected_warning")
    warn_ok = ("W.VALIDATION.INITIAL_CLAMPED" in codes) if want_warn else ("W.VALIDATION.INITIAL_CLAMPED" not in codes)
    out = [xchk,
           ("solution names echo unknowns  [O-1]", list(r.get("solution", {}).keys()) == req["unknowns"], None, None, ""),
           ("jacobian is automatic_differentiation  [10.61 LN-2]", r.get("jacobian") == "automatic_differentiation", None, None, str(r.get("jacobian"))),
           check("returned residual equals the expressions evaluated at x, recomputed by the runner  [10.61 LN-6]", rerr, 1e-10),
           check("resnorm equals ‖r‖₂² of the returned residual  [10.61 LN-6]", abs(resnorm - sum(v * v for v in fr)) / max(1.0, abs(resnorm)), 1e-14),
           check("column-scaled projected stationarity η_s recomputed by the runner ≤ 1e-6  [10.61 LN-5 E-11b]", eta, 1e-6),
           ("x within [lb, ub]  [10.61 LN-1]", feasible, None, None, f"x={x} lb={lb} ub={ub}"),
           ("active_bounds = lower / upper / fixed computed by the runner  [10.61 LN-1]", ab_ok, None, None, f"got {ab}, computed lower={lo} upper={up} fixed={fx}"),
           ("bounds_used echoes the effective lb / ub  [O-1]", bu_ok, None, None, f"got {bu}, effective lb={lb} ub={ub}"),
           ("lambda.lower / lambda.upper (nonnegative, g = lambda.lower − lambda.upper) recomputed by the runner  [10.61 LN-6]", lam_ok, None, None, f"got {lam}, computed lower={wl} upper={wu}"),
           check("scaled bound KKT: |g − (lambda.lower − lambda.upper)|/max(1, D_j) ≤ 1e-6  [10.61 LN-5 / LN-6]", kkt, 1e-6),
           ("x0_effective = clamp(x0, lb, ub)  [10.61 LN-1]", x0_ok, None, None, f"got {x0_got}, expected {x0_want}"),
           ("W.VALIDATION.INITIAL_CLAMPED present exactly when x0 is outside [lb, ub]  [10.61 LN-1]", warn_ok, None, None, f"warnings={codes}")]
    return out


def rule_lsqcurvefit(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    x = [float(num(v)) for v in r["x"]]
    var = req.get("variable", "x")
    names = list(req["parameters"]) + [var]
    model = _expr(req["expression"], names, req.get("params", {}))
    xdata, ydata = req["xdata"], req["ydata"]
    F = [model(*list(x) + [t]) - y for t, y in zip(xdata, ydata)]
    fr = [float(num(v)) for v in r["residual"]]
    yfit = [float(num(v)) for v in r["yfit"]]
    want = e["x_true"]
    err = max(abs(a - b) / max(1.0, abs(b)) for a, b in zip(x, want))
    def make(tt, yy):
        return lambda *p: model(*list(p) + [tt]) - yy
    funs = [make(t, y) for t, y in zip(xdata, ydata)]
    _, J = _fd_jacobian(funs, x)
    lb, ub = _bounds_arrays(req, len(x))
    bounded = any(v > -float("inf") for v in lb) or any(v < float("inf") for v in ub)
    eta = _scaled_eta(J, F, x, lb, ub)
    lo, up, fx = _active_arrays(x, lb, ub)
    feas_tol = [1e-9 * max(1.0, abs(v)) for v in lb + ub]
    feasible = all(lb[j] - feas_tol[j] <= x[j] <= ub[j] + feas_tol[len(x) + j] for j in range(len(x)))
    ab = r.get("active_bounds") or {}
    ab_ok = list(ab.get("lower", [])) == lo and list(ab.get("upper", [])) == up and list(ab.get("fixed", [])) == fx
    bu = r.get("bounds_used") or {}
    bu_lb = [num(v) for v in bu.get("lb", [])]
    bu_ub = [num(v) for v in bu.get("ub", [])]
    bu_ok = len(bu_lb) == len(lb) and len(bu_ub) == len(ub) and all(a == b for a, b in zip(bu_lb, lb)) and all(a == b for a, b in zip(bu_ub, ub))
    d = _column_scales(J)
    rn = math.sqrt(sum(v * v for v in F))
    dxn = math.sqrt(sum((d[j] * x[j]) ** 2 for j in range(len(x))))
    wl, wu, g = _lambda_want(J, F, x, lb, ub)
    lam = r.get("lambda") or {}
    gl = [float(num(v)) for v in lam.get("lower", [])]
    gu = [float(num(v)) for v in lam.get("upper", [])]
    lam_ok = len(gl) == len(x) and len(gu) == len(x) and all(v >= -1e-12 for v in gl + gu) and \
        all(abs(a - b) <= 1e-6 * max(1.0, abs(b)) + 1e-9 for a, b in zip(gl, wl)) and \
        all(abs(a - b) <= 1e-6 * max(1.0, abs(b)) + 1e-9 for a, b in zip(gu, wu))
    kkt = max((abs(g[j] - (gl[j] - gu[j])) / (max(1.0, d[j]) * max(1.0, rn, dxn)) for j in range(len(x))), default=0.0)
    p0_in = [float(v) for v in req.get("p0", [])]
    p0_want = [min(max(v, lb[j]), ub[j]) for j, v in enumerate(p0_in)]
    p0_got = [float(num(v)) for v in r.get("p0_effective", [])]
    p0_ok = len(p0_got) == len(p0_want) and all(abs(a - b) <= 1e-12 * max(1.0, abs(b)) for a, b in zip(p0_got, p0_want))
    codes = [w.get("code") for w in env.get("warnings", [])]
    want_warn = case.get("expected_warning") or e.get("expected_warning")
    warn_ok = ("W.VALIDATION.INITIAL_CLAMPED" in codes) if want_warn else ("W.VALIDATION.INITIAL_CLAMPED" not in codes)
    y_scale = max(1.0, max((abs(v) for v in ydata), default=0.0), max((abs(v) for v in yfit), default=0.0))
    yfit_err = max(abs((model(*list(x) + [t])) - yf) for t, yf in zip(xdata, yfit)) / y_scale if xdata else 0.0
    r_err = max((abs(a - b) for a, b in zip(F, fr)), default=0.0) / y_scale
    return [check("x vs the known minimiser: max|Δx_j|/max(1, |x*_j|) ≤ 1e-8  [10.62 LC-5 T2]", err, 1e-8),
            ("solution names echo parameters  [O-1]", list(r.get("solution", {}).keys()) == req["parameters"], None, None, ""),
            ("jacobian is automatic_differentiation  [10.62 LC-2]", r.get("jacobian") == "automatic_differentiation", None, None, str(r.get("jacobian"))),
            check("returned residual equals F(p, xdata) − ydata, recomputed by the runner  [10.62 LC-4]", r_err, 1e-10),
            check("yfit equals F(p, xdata), recomputed by the runner  [10.62 LC-4]", yfit_err, 1e-10),
            check("column-scaled projected stationarity η_s recomputed by the runner ≤ 1e-6  [10.62 LC-3 / LN-5 E-11b]", eta, 1e-6),
            ("x within [lb, ub]  [10.62 LC-1]", feasible, None, None, f"x={x} lb={lb} ub={ub}"),
            ("active_bounds = lower / upper / fixed computed by the runner  [10.62 LC-1]", ab_ok, None, None, f"got {ab}, computed lower={lo} upper={up} fixed={fx}"),
            ("bounds_used echoes the effective lb / ub  [O-1]", bu_ok, None, None, f"got {bu}, effective lb={lb} ub={ub}"),
            ("lambda.lower / lambda.upper (nonnegative, g = lambda.lower − lambda.upper) recomputed by the runner  [10.62 LC-4]", lam_ok, None, None, f"got {lam}, computed lower={wl} upper={wu}"),
            check("scaled bound KKT: |g − (lambda.lower − lambda.upper)|/max(1, D_j) ≤ 1e-6  [10.62 LC-3 / LC-4]", kkt, 1e-6),
            ("p0_effective = clamp(p0, lb, ub)  [10.62 LC-1]", p0_ok, None, None, f"got {p0_got}, expected {p0_want}"),
            ("W.VALIDATION.INITIAL_CLAMPED present exactly when p0 is outside [lb, ub]  [10.62 LC-1]", warn_ok, None, None, f"warnings={codes}")]


def rule_lsqlin(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    n = int(e["n"]); x = np.array([num(v) for v in r["x"]])
    C = np.array(req["C"]["data"], dtype=float).reshape(req["C"]["shape"])
    d = np.array(req["d"]["data"], dtype=float).reshape(-1)
    tol = 1e-12 * max(1.0, e["kappa2_H"] / 100.0)
    rel = lambda a, b: float(np.max(np.abs(np.asarray(a, float) - np.asarray(b, float)))) / max(1.0, float(np.max(np.abs(np.asarray(b, float))))) if len(np.atleast_1d(b)) else 0.0
    lam = r["lambda"]; lt = e["lambda_true"]
    out = [check("x vs the true optimum: max|Δx|/max(1, |x|) ≤ 1e-12·max(1, κ₂(H)/100)  [10.63 LL-6 T1]", rel(x, e["x_true"]), tol)]
    out.append(check("multipliers (ineqlin, eqlin, lower, upper) vs the truth, same bound  [10.63 LL-3]", max(rel([num(v) for v in lam[g]], lt[g]) for g in ("ineqlin", "eqlin", "lower", "upper")), tol))
    residual = C @ x - d
    fr = np.array([num(v) for v in r["residual"]], float)
    resnorm = float(num(r["resnorm"]))
    out.append(check("returned residual equals C x − d, recomputed by the runner  [10.63 LL-5]", float(np.max(np.abs(residual - fr))) / max(1.0, float(np.max(np.abs(residual))) if residual.size else 1.0), 1e-12))
    out.append(check("resnorm equals ‖C x − d‖₂², recomputed by the runner  [10.63 LL-4 residual_matches]", abs(resnorm - float(residual @ residual)) / max(1.0, abs(resnorm)), 16 * np.finfo(float).eps))
    # KKT of the equivalent QP, same as rule_quadprog
    H = 2 * C.T @ C; f = -2 * C.T @ d
    A = np.array(req.get("A", np.zeros((0, n))), dtype=float).reshape(-1, n); b = np.array(req.get("b", []), dtype=float)
    Aeq = np.array(req.get("Aeq", np.zeros((0, n))), dtype=float).reshape(-1, n); beq = np.array(req.get("beq", []), dtype=float)
    li = np.array([num(v) for v in lam["ineqlin"]]); le = np.array([num(v) for v in lam["eqlin"]])
    ll = np.array([num(v) for v in lam["lower"]]); lu = np.array([num(v) for v in lam["upper"]])
    g = H @ x + f
    st = g + (A.T @ li if A.size else 0) + (Aeq.T @ le if Aeq.size else 0) - ll + lu
    sc = max(1.0, float(np.max(np.abs(g))), float(np.max(np.abs(f))))
    out.append(check("stationarity of the equivalent QP, recomputed by the runner  [10.63 LL-4 / QP-4]", float(np.max(np.abs(st))) / sc, 1e-9))
    return out




def rule_fir1(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    b = [float(num(v)) for v in r["b"]]
    want = [float(v) for v in e["b_true"]]
    scale = max(1.0, max(abs(v) for v in want) if want else 1.0)
    err = max(abs(a - c) for a, c in zip(b, want)) / scale if want else 0.0
    out = [check("b vs the 50-digit windowed-sinc truth: max|Δb|/max(1, |b|) ≤ 1e-12  [10.64 FI-7 T1]", err, 1e-12)]
    out.append(("order equals the used order  [10.64 FI-4 / O-1]", r.get("order") == e["order_true"], None, None, f"got {r.get('order')!r}, reference {e['order_true']!r}"))
    out.append(("type / window / scaled echo the request  [O-1]", r.get("type") == e["type"] and r.get("window") == e["window"] and r.get("scaled") == e["scaled"], None, None, f"got type={r.get('type')} window={r.get('window')} scaled={r.get('scaled')}"))
    if e.get("scaled"):
        # recompute |H| at the representative frequency from the returned b
        typ = e["type"]
        wn = e["cutoff_normalized"]
        if typ in ("low", "bandstop"):
            omega = 0.0
        elif typ == "high":
            omega = math.pi
        else:
            omega = math.pi * (wn[0] + wn[1]) / 2.0
        re = sum(bk * math.cos(omega * k) for k, bk in enumerate(b))
        im = -sum(bk * math.sin(omega * k) for k, bk in enumerate(b))
        g = math.hypot(re, im)
        out.append(check("passband |H(e^{jω₀})| = 1, recomputed by the runner from b  [10.64 FI-5]", abs(g - 1.0), 16 * np.finfo(float).eps))
    return out


def rule_pwelch(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    got = arr(r["pxx"]).ravel()
    want = np.array(e["pxx_true"], dtype=float)
    nfft = int(e["nfft"])
    tol = 1e-12 * (math.ceil(math.log2(max(nfft, 2))) + 1)
    scale = max(1.0, float(np.max(np.abs(want))) if want.size else 1.0)
    err = float(np.max(np.abs(got - want))) / scale if want.size else 0.0
    gf = arr(r["frequency"]).ravel()
    wf = np.array(e["frequency_true"], dtype=float)
    ferr = float(np.max(np.abs(gf - wf))) / max(1.0, float(np.max(np.abs(wf))) if wf.size else 1.0) if gf.shape == wf.shape else float("inf")
    out = [check("pxx vs the 50-digit Welch truth: max|ΔP|/max(1, |P|) ≤ 1e-12·(⌈log₂ nfft⌉ + 1)  [10.65 PW-6 T1]", err, tol),
           check("frequency vs the FT-4 grid: |Δ| / max(1, |f|) ≤ 4ε  [10.65 PW-3 X-4c]", ferr, 4 * np.finfo(float).eps)]
    out.append(("nfft / segment_length echo the used values  [O-1]", r.get("nfft") == e["nfft"] and r.get("segment_length") == e["segment_length"], None, None,
                f"got nfft={r.get('nfft')} L={r.get('segment_length')}"))
    # v0.4.52 PW-7, from the request alone: periodogram = one segment over the whole record, no overlap
    method = req.get("method", "welch")
    n = arr(req["x"]).shape[-1]
    ok = r.get("method") == method
    if method == "periodogram":
        ok = ok and r.get("n_segments") == 1 and r.get("noverlap") == 0 and r.get("segment_length") == n
    out.append(("method echo; periodogram uses one segment of the whole record, noverlap 0  [10.65 PW-7]", ok, None, None,
                f"method={r.get('method')} segments={r.get('n_segments')} noverlap={r.get('noverlap')} L={r.get('segment_length')}"))
    return out


# ---------------------------------------------------------------- v0.4.43: calculus.diff.gradient / signal.measure.findpeaks (profiles 10.66 – 10.67)
def _grad_line_f64(v, coords=None, step=None):
    """GR-3 in the prescribed f64 order (Python floats are IEEE binary64, so this is bitwise)."""
    n = len(v)
    g = [0.0] * n
    if n < 2:
        return g
    if coords is None:
        h = float(step)
        g[0] = (v[1] - v[0]) / h
        g[n - 1] = (v[n - 1] - v[n - 2]) / h
        h2 = 2.0 * h
        for i in range(1, n - 1):
            g[i] = (v[i + 1] - v[i - 1]) / h2
    else:
        x = coords
        g[0] = (v[1] - v[0]) / (x[1] - x[0])
        g[n - 1] = (v[n - 1] - v[n - 2]) / (x[n - 1] - x[n - 2])
        for i in range(1, n - 1):
            g[i] = (v[i + 1] - v[i - 1]) / (x[i + 1] - x[i - 1])
    return g


def _grad_line_exact(v, coords=None, step=None):
    n = len(v)
    fv = [Fraction(t) for t in v]
    if n < 2:
        return [Fraction(0)] * n
    if coords is None:
        h = Fraction(float(step))
        d = lambda i: (2 * h) if 0 < i < n - 1 else h
        lo = lambda i: max(i - 1, 0) if 0 < i < n - 1 else (0 if i == 0 else n - 2)
        hi = lambda i: min(i + 1, n - 1) if 0 < i < n - 1 else (1 if i == 0 else n - 1)
        return [(fv[hi(i)] - fv[lo(i)]) / d(i) for i in range(n)]
    x = [Fraction(t) for t in coords]
    out = []
    for i in range(n):
        a, b = (0, 1) if i == 0 else ((n - 2, n - 1) if i == n - 1 else (i - 1, i + 1))
        out.append((fv[b] - fv[a]) / (x[b] - x[a]))
    return out


def rule_gradient(case, env, manifest, req=None, expected=None):
    req = req or case["request"]
    r = env["result"]
    f = arr(req["f"])
    cx = [float(t) for t in arr(req["x"])] if "x" in req else None
    cy = [float(t) for t in arr(req["y"])] if "y" in req else None
    fields = []
    if f.ndim == 1:
        v = [float(t) for t in f]
        fields.append(("g", np.array(_grad_line_f64(v, cx, req.get("dx"))), np.array([float(t) for t in _grad_line_exact(v, cx, req.get("dx"))])))
    else:
        m, n = f.shape
        gx = np.array([_grad_line_f64([float(t) for t in f[i, :]], cx, req.get("dx")) for i in range(m)])
        ex = np.array([[float(t) for t in _grad_line_exact([float(t) for t in f[i, :]], cx, req.get("dx"))] for i in range(m)])
        gy = np.array([_grad_line_f64([float(t) for t in f[:, j]], cy, req.get("dy")) for j in range(n)]).T
        ey = np.array([[float(t) for t in _grad_line_exact([float(t) for t in f[:, j]], cy, req.get("dy"))] for j in range(n)]).T
        fields += [("gx", gx, ex), ("gy", gy, ey)]
    out = []
    for name, want, exact in fields:
        if r.get(name) is None:
            return [fail(f"{name} present  [10.66 GR-5]", "missing")]
        got = arr(r[name])
        if got.shape != want.shape:
            return [fail(f"{name}: shape  [10.66 GR-5]", f"{got.shape} vs {want.shape}")]
        out.append((f"{name} bitwise vs the runner's GR-3 recomputation (prescribed f64 order)  [10.66 GR-3]", bool(np.array_equal(got, want)), None, None,
                    f"max |Δ| = {float(np.max(np.abs(got - want))) if got.size else 0.0:.3e}"))
        tol = 3.0 * 2.0 ** -53 * np.abs(exact)
        err = np.abs(got - exact)
        ratio = float(np.max(np.where(tol > 0, err / np.where(tol > 0, tol, 1.0), np.where(err > 0, np.inf, 0.0)))) if got.size else 0.0
        out.append(check(f"{name} vs the exact difference quotient of the stored data: ≤ 3u·|exact|  [10.66 GR-4]", ratio, 1.0))
    other = {"g", "gx", "gy"} - {n_ for n_, _, _ in fields}
    out.append((f"unused outputs are null ({', '.join(sorted(other))})  [10.66 GR-5]", all(r.get(k) is None for k in other), None, None, ""))
    return out


def _fp_is_peak(y, p):
    n = len(y)
    if p == 0 or p >= n - 1 or math.isnan(y[p]) or math.isnan(y[p - 1]) or not (y[p - 1] < y[p]):
        return False
    j = p + 1
    while j < n and y[j] == y[p]:
        j += 1
    return j < n and not math.isnan(y[j]) and y[j] < y[p]


def _fp_side(y, p, step):
    out = [p]
    k = p + step
    while 0 <= k < len(y) and not math.isnan(y[k]) and not (y[k] > y[p]):
        out.append(k)
        k += step
    return out


def _fp_linterp(xa, xb, ya, yb, r):
    return xa + ((xb - xa) * (r - ya)) / (yb - ya)


def findpeaks_reference(y, pos, opts):
    """10.67 FP-2 … FP-8, brute force, in the f64 order of FP-4 / FP-6 (bitwise)."""
    n = len(y)
    hh = opts.get("width_reference", "halfprom") == "halfheight"
    mh = float(opts.get("min_peak_height", -math.inf))
    mh = max(mh, 0.0) if hh else mh
    cand = [p for p in range(n) if _fp_is_peak(y, p)]
    pk = [p for p in cand if y[p] > mh and y[p] - max(y[p - 1], y[p + 1]) >= float(opts.get("threshold", 0.0))]
    rows = []
    for p in pk:
        L, R = _fp_side(y, p, -1), _fp_side(y, p, +1)
        lmin, rmin = min(y[k] for k in L), min(y[k] for k in R)
        li = max(k for k in L if y[k] == lmin)
        ri = min(k for k in R if y[k] == rmin)
        base = max(lmin, rmin)
        prom = y[p] - base
        if prom < float(opts.get("min_peak_prominence", 0.0)):
            continue
        r = 0.5 * (y[p] + (0.0 if hh else base))
        clipped = False
        k = next((k for k in L if y[k] <= r), None)
        if k is None:
            xl, clipped = pos[li], True
        else:
            xl = pos[p] if k == p else _fp_linterp(pos[k], pos[k + 1], y[k], y[k + 1], r)
        k = next((k for k in R if y[k] <= r), None)
        if k is None:
            xr, clipped = pos[ri], True
        else:
            xr = pos[p] if k == p else _fp_linterp(pos[k], pos[k - 1], y[k], y[k - 1], r)
        rows.append(dict(p=p, prom=prom, xl=xl, xr=xr, clipped=clipped))
    d = float(opts.get("min_peak_distance", 0.0))
    if d > 0 and rows:
        order = sorted(range(len(rows)), key=lambda i: -y[rows[i]["p"]])
        dele = [False] * len(rows)
        for a in order:
            if dele[a]:
                continue
            xa = pos[rows[a]["p"]]
            for b in order:
                if b != a and xa - d <= pos[rows[b]["p"]] <= xa + d:
                    dele[b] = True
        rows = [rw for rw, dl in zip(rows, dele) if not dl]
    srt = opts.get("sort", "none")
    if srt == "descend":
        rows = sorted(rows, key=lambda rw: -y[rw["p"]])
    elif srt == "ascend":
        rows = sorted(rows, key=lambda rw: y[rw["p"]])
    if "npeaks" in opts:
        rows = rows[: int(opts["npeaks"])]
    return rows, cand, mh


def rule_findpeaks(case, env, manifest, req=None, expected=None):
    req = req or case["request"]
    r = env["result"]
    y = [float(t) for t in arr(req["y"])]
    n = len(y)
    if "x" in req:
        pos, unit = [float(t) for t in arr(req["x"])], "x"
    elif "sample_rate_hz" in req:
        fs = float(req["sample_rate_hz"])
        pos, unit = [k / fs for k in range(n)], "s"
    else:
        pos, unit = [float(k) for k in range(n)], "sample_index"
    rows, cand, mh = findpeaks_reference(y, pos, req)
    k = len(rows)
    got_idx = r.get("indices")
    out = [("indices equal the runner's FP-2 … FP-8 re-derivation  [10.67 FP-2 – FP-8]", got_idx == [rw["p"] for rw in rows], None, None,
            f"impl={got_idx} runner={[rw['p'] for rw in rows]}")]
    if got_idx != [rw["p"] for rw in rows]:
        return out
    def eq(name, got, want):
        g = arr(got).ravel() if k else np.array([])
        w = np.array(want, dtype=float)
        return (f"{name} bitwise vs the runner's recomputation  [10.67 FP-4, FP-6]", g.shape == w.shape and bool(np.array_equal(g, w)), None, None,
                f"impl={g[:6]} runner={w[:6]}")
    out.append(eq("peaks", r["peaks"], [y[rw["p"]] for rw in rows]))
    out.append(eq("prominences (y − max(bases))", r["prominences"], [rw["prom"] for rw in rows]))
    out.append(eq("width_bounds (linear interpolation, FP-6 order)", r["width_bounds"], [v for rw in rows for v in (rw["xl"], rw["xr"])]))
    out.append(eq("widths (right − left)", r["widths"], [rw["xr"] - rw["xl"] for rw in rows]))
    if unit == "sample_index":
        out.append(("locations is null when no x / sample_rate_hz is given  [10.67 FP-1]", r.get("locations") is None, None, None, ""))
    else:
        out.append(eq("locations (x, or k / fs)", r["locations"], [pos[rw["p"]] for rw in rows]))
    clipped = [rw["clipped"] for rw in rows]
    warned = any(w["code"] == "W.ACCURACY.WIDTH_CLIPPED" for w in env.get("warnings", []))
    out.append(("width_clipped and W.ACCURACY.WIDTH_CLIPPED match the runner  [10.67 FP-6]", r.get("width_clipped") == clipped and warned == any(clipped), None, None,
                f"impl={r.get('width_clipped')} warned={warned} runner={clipped}"))
    out.append(("echo: location_unit, n_local_maxima, min_peak_height_effective  [10.67 FP-1, FP-3]",
                r.get("location_unit") == unit and r.get("n_local_maxima") == len(cand) and num(r.get("min_peak_height_effective")) == mh, None, None,
                f"{r.get('location_unit')} {r.get('n_local_maxima')} {r.get('min_peak_height_effective')} vs {unit} {len(cand)} {mh}"))
    return out


# ---------------------------------------------------------------- v0.4.44: signal.filter.conv / signal.spectral.xcorr (profiles 10.68 – 10.69)
def _two_sum(a, b):
    s = a + b
    bb = s - a
    return s, (a - (s - bb)) + (b - bb)


def _split(a):
    c = 134217729.0 * a
    h = c - (c - a)
    return h, a - h


def _two_prod(a, b):
    p = a * b
    ah, al = _split(a)
    bh, bl = _split(b)
    return p, al * bl - (((p - ah * bh) - al * bh) - ah * bl)


def _dot2(pairs):
    """Ogita–Rump–Oishi Dot2 exactly as kernels::sum::Dot2 (no FMA): returns fl(s + c)."""
    s = c = 0.0
    for x, y in pairs:
        p, pe = _two_prod(x, y)
        s, se = _two_sum(s, p)
        c += pe + se
    return s + c


def _gamma(k):
    ku = k * 2.0 ** -53
    return ku / (1 - ku)


def rule_conv(case, env, manifest, req=None, expected=None):
    req = req or case["request"]
    r = env["result"]
    u = [float(t) for t in arr(req["u"])]
    v = [float(t) for t in arr(req["v"])]
    n, m = len(u), len(v)
    sh = req.get("shape", "full")
    k0, ln = {"full": (0, n + m - 1), "same": (m // 2, n), "valid": (m - 1, max(n - m + 1, 0))}[sh]
    want, worst = [], 0.0
    for k in range(k0, k0 + ln):
        js = range(max(0, k - m + 1), min(k, n - 1) + 1)
        want.append(_dot2((u[j], v[k - j]) for j in js))
    got = arr(r["c"]).ravel() if ln else np.array([])
    out = [("shape / offset / full_length  [10.68 CO-3]", r.get("shape") == sh and r.get("offset") == k0 and r.get("full_length") == n + m - 1, None, None,
            f"{r.get('shape')} {r.get('offset')} {r.get('full_length')} vs {sh} {k0} {n + m - 1}")]
    out.append(("c bitwise vs the runner's Dot2 recomputation in the CO-4 order  [10.68 CO-4]", got.shape == (ln,) and bool(np.array_equal(got, np.array(want))), None, None,
                f"impl={got[:5]} runner={want[:5]}"))
    if got.shape == (ln,):
        for i, k in enumerate(range(k0, k0 + ln)):
            js = range(max(0, k - m + 1), min(k, n - 1) + 1)
            ex = sum((Fraction(u[j]) * Fraction(v[k - j]) for j in js), Fraction(0))
            ab = float(sum((abs(Fraction(u[j]) * Fraction(v[k - j])) for j in js), Fraction(0)))
            g = _gamma(len(js) + 1)
            tol = 2.0 ** -53 * abs(float(ex)) * 1.0001 + g * g * ab
            d = abs(float(Fraction(float(got[i])) - ex))
            worst = max(worst, d / tol if tol > 0 else (0.0 if d == 0 else math.inf))
        out.append(check("c vs the exact sum: ≤ u·|c| + γ_{k+1}²·Σ|terms|  [10.68 CO-4]", worst, 1.0))
    return out


def _xcorr_ref(x, y, m):
    n = len(x)
    if abs(m) >= n:
        return 0.0, Fraction(0), 0.0, 0
    if m >= 0:
        pairs = [(x[j + m], y[j]) for j in range(n - m)]
    else:
        pairs = [(x[j], y[j - m]) for j in range(n + m)]
    ex = sum((Fraction(a) * Fraction(b) for a, b in pairs), Fraction(0))
    ab = float(sum((abs(Fraction(a) * Fraction(b)) for a, b in pairs), Fraction(0)))
    return _dot2(pairs), ex, ab, len(pairs)


def rule_xcorr(case, env, manifest, req=None, expected=None):
    req = req or case["request"]
    r = env["result"]
    x = [float(t) for t in arr(req["x"])]
    auto = "y" not in req
    y = list(x) if auto else [float(t) for t in arr(req["y"])]
    pad = None
    n = max(len(x), len(y))
    if len(x) < n:
        x, pad = x + [0.0] * (n - len(x)), "x"
    elif len(y) < n:
        y, pad = y + [0.0] * (n - len(y)), "y"
    ml = int(req.get("maxlag", n - 1))
    sc = req.get("scale", "none")
    lags = list(range(-ml, ml + 1))
    out = [("echo: lags, maxlag, scale, autocorrelation, length, zero_padded  [10.69 XC-1, XC-2]",
            r.get("lags") == lags and r.get("maxlag") == ml and r.get("scale") == sc and r.get("autocorrelation") == auto and r.get("length") == n and r.get("zero_padded") == pad,
            None, None, f"{r.get('maxlag')} {r.get('scale')} {r.get('length')} {r.get('zero_padded')}")]
    if sc == "normalized":
        ex_ = _dot2((t, t) for t in x)
        ey_ = _dot2((t, t) for t in y)
        d = math.sqrt(ex_ * ey_)
        dex = math.sqrt(float(sum((Fraction(t) ** 2 for t in x), Fraction(0))) * float(sum((Fraction(t) ** 2 for t in y), Fraction(0))))
    want, worst = [], 0.0
    got = arr(r["r"]).ravel()
    for i, m in enumerate(lags):
        raw, ex, ab, k = _xcorr_ref(x, y, m)
        if sc == "biased":
            w, div, exv = raw / n, n, float(ex / n)
        elif sc == "unbiased":
            w, div, exv = (0.0, 1, 0.0) if abs(m) >= n else (raw / (n - abs(m)), n - abs(m), float(ex / (n - abs(m))))
        elif sc == "normalized":
            w, div, exv = raw / d, dex, float(ex) / dex
        else:
            w, div, exv = raw, 1, float(ex)
        want.append(w)
        if i < got.size:
            g = _gamma(k + 1)
            tol = 5 * 2.0 ** -53 * abs(exv) + 2 * g * g * ab / div
            dd = abs(float(got[i]) - exv)
            worst = max(worst, dd / tol if tol > 0 else (0.0 if dd == 0 else math.inf))
    out.append(("r bitwise vs the runner's Dot2 recomputation in the XC-3 order with the XC-4 scaling  [10.69 XC-3, XC-4]",
                got.shape == (len(lags),) and bool(np.array_equal(got, np.array(want))), None, None, f"impl={got[:5]} runner={want[:5]}"))
    out.append(check("r vs the exact value: ≤ 5u·|r| + 2γ_{k+1}²·Σ|terms|/divisor  [10.69 XC-4]", worst, 1.0))
    return out


# ---------------------------------------------------------------- v0.4.45: signal.spectral.spectrogram / signal.spectral.hilbert (profiles 10.70 – 10.71)
def _carr(v):
    """c128 matrix → complex numpy array (shape kept)."""
    d = np.array([complex(num(a), num(b)) for a, b in v["data"]])
    return d.reshape(v["shape"]) if v["shape"] else d


def _fft_tol(n):
    return 64 * (math.ceil(math.log2(max(n, 2))) + 1) * 2.0 ** -53


def rule_spectrogram(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    nfft = int(e["nfft"])
    tol = _fft_tol(nfft)
    S, P = _carr(r["s"]), arr(r["p"])
    wS = np.array([complex(a, b) for a, b in e["s"]["data"]]).reshape(e["s"]["shape"])
    wP = np.array(e["p"]["data"], float).reshape(e["p"]["shape"])
    out = [("echo: segment_length, noverlap, nfft, n_segments  [10.70 SG-2, O-1]",
            all(r.get(k) == e[k] for k in ("segment_length", "noverlap", "nfft", "n_segments")), None, None, "")]
    if S.shape != wS.shape or P.shape != wP.shape:
        return out + [fail("s / p shape [K, T]  [10.70 SG-5]", f"{S.shape} {P.shape} vs {wS.shape}")]
    out.append(check("s vs the 40-digit STFT: max|Δs| / max|s| ≤ 64(⌈log₂ nfft⌉+1)u  [10.70 SG-3]", float(np.max(np.abs(S - wS))) / max(float(np.max(np.abs(wS))), 1e-300), tol))
    out.append(check("p vs the 40-digit periodograms: max|Δp| / max p ≤ 64(⌈log₂ nfft⌉+1)u  [10.70 SG-3]", float(np.max(np.abs(P - wP))) / max(float(np.max(wP)), 1e-300), tol))
    out.append(("frequency bitwise vs the FT-4 grid  [10.70 SG-4]", list(arr(r["frequency"]).ravel()) == list(e["frequency"]), None, None, ""))
    # SG-4 time axis recomputed by the runner from the echoed parameters, in the prescribed f64 order
    L, H = int(r["segment_length"]), int(r["segment_length"]) - int(r["noverlap"])
    fs = float(req.get("sample_rate_hz", 1.0))
    want_t = [((i * H) + L / 2.0) / fs for i in range(int(r["n_segments"]))]
    out.append(("time bitwise: t_i = (i·H + L/2) / fs  [10.70 SG-4]", list(arr(r["time"]).ravel()) == want_t, None, None, ""))
    # SG-3 internal consistency, independent of the truth: p / |s|² is one constant on the interior bins and
    # half of it at DC (and Nyquist for even nfft) — catches a wrong one-sided factor or scale.
    K = P.shape[0]
    ratios_in, ratios_edge = [], []
    for k in range(K):
        a2 = np.abs(S[k]) ** 2
        mask = a2 > 1e-20 * float(np.max(np.abs(S)) ** 2)
        rr = (P[k][mask] / a2[mask]).tolist()
        (ratios_edge if (k == 0 or (nfft % 2 == 0 and k == nfft // 2)) else ratios_in).extend(rr)
    if ratios_in:
        c = float(np.median(ratios_in))
        dev = max(abs(v / c - 1.0) for v in ratios_in)
        if ratios_edge:
            dev = max(dev, max(abs(2.0 * v / c - 1.0) for v in ratios_edge))
        out.append(check("p = c·|s|² with c doubled on interior bins (one-sided)  [10.70 SG-3]", dev, 1e-12))
    return out


def rule_hilbert(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    N = int(e["n"])
    x = np.zeros(N)
    xin = arr(req["x"]).ravel()
    x[:min(N, xin.size)] = xin[:N]
    nx = max(float(np.linalg.norm(x)), 1e-300)
    tol = _fft_tol(N)
    z = _carr(r["z"]).ravel()
    wz = np.array([complex(a, b) for a, b in e["z"]["data"]])
    out = [("n echo  [10.71 HB-2]", r.get("n") == N, None, None, f"{r.get('n')} vs {N}")]
    if z.shape != wz.shape:
        return out + [fail("z shape  [10.71 HB-6]", f"{z.shape} vs {wz.shape}")]
    out.append(check("z vs the 40-digit analytic signal: max|Δz| / ‖x‖₂ ≤ 64(⌈log₂ N⌉+1)u  [10.71 HB-3]", float(np.max(np.abs(z - wz))) / nx, tol))
    out.append(check("Re z reproduces the padded / truncated x: max|Re z − x| / ‖x‖₂  [10.71 HB-3]", float(np.max(np.abs(z.real - x))) / nx, tol))
    env_ = arr(r["envelope"]).ravel()
    out.append(check("envelope = |z|: max |env − hypot(Re z, Im z)| / max(|z|, ‖x‖₂·u)  [10.71 HB-4]",
                     float(np.max(np.abs(env_ - np.abs(z)) / np.maximum(np.abs(z), nx * 2.0 ** -53))), 4 * 2.0 ** -53))
    ph = arr(r["phase"]).ravel()
    ok = ~np.isnan(ph)
    wr = lambda a: a - 2 * math.pi * np.ceil((a - math.pi) / (2 * math.pi))
    d = np.abs(wr(ph[ok] - np.angle(z[ok]))) if ok.any() else np.array([0.0])
    out.append(check("phase ≡ arg z (mod 2π)  [10.71 HB-4]", float(np.max(d)), 1e-9))
    steps = np.abs(np.diff(ph[ok])) if ok.sum() > 1 else np.array([0.0])
    out.append(check("unwrap: every step |φ[k+1] − φ[k]| ≤ π (+ rounding)  [10.71 HB-4]", float(np.max(steps)) - math.pi, 1e-9))
    fs = req.get("sample_rate_hz")
    if fs is None:
        out.append(("inst_frequency is null without sample_rate_hz  [10.71 HB-5]", r.get("inst_frequency") is None, None, None, ""))
    else:
        got = arr(r["inst_frequency"]).ravel()
        want = [((ph[k + 1] - ph[k]) / (2 * math.pi)) * float(fs) for k in range(N - 1)]
        out.append(("inst_frequency bitwise = ((φ[k+1] − φ[k]) / 2π)·fs from the returned phase  [10.71 HB-5]",
                    got.size == len(want) and bool(np.array_equal(got, np.array(want), equal_nan=True)), None, None, ""))
    return out


# ---------------------------------------------------------------- v0.4.46: stats.describe.cov / stats.describe.histcounts (profiles 10.72 – 10.73)
def rule_cov(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    u = 2.0 ** -53
    out = [("echo: kind, n_observations, n_rows_omitted, n_variables, two_vectors, normalization, nanflag  [10.72 CC-1, CC-2]",
            all(r.get(k) == e[k] for k in ("kind", "n_observations", "n_rows_omitted", "n_variables", "two_vectors", "normalization", "nanflag")), None, None, "")]
    p = int(e["n_variables"])
    M = arr(r["matrix"]).reshape(p, p)
    W = np.array([num(v) for v in e["matrix"]["data"]], float).reshape(p, p)
    nan_ok = bool(np.array_equal(np.isnan(M), np.isnan(W)))
    out.append(("NaN pattern equals the truth's  [10.72 CC-2]", nan_ok, None, None, ""))
    out.append(("matrix exactly symmetric (bitwise)  [10.72 CC-3, CC-4]", bool(np.array_equal(M, M.T, equal_nan=True)), None, None, ""))
    corr = e["kind"] == "correlation"
    means = np.array([num(v) for v in e["means"]], float)
    nobs = int(e["n_observations"])
    worst = 0.0
    for i in range(p):
        for j in range(p):
            if math.isnan(W[i, j]):
                continue
            scale = 1.0 if corr else max(math.sqrt(abs(W[i, i] * W[j, j])), 1e-300)
            mean_term = nobs * (2 * u * abs(means[i])) * (2 * u * abs(means[j])) / max(nobs - 1, 1)
            tol = 32 * u * scale + (2 * mean_term / max(abs(W[i, i]), 1e-300) if corr else 2 * mean_term)
            worst = max(worst, abs(M[i, j] - W[i, j]) / tol)
    out.append(check("matrix vs the exact covariance (mpmath correlation): ≤ 32u·√(c_ii c_jj) + mean-rounding term  [10.72 CC-5]", worst, 1.0))
    fin = M[np.isfinite(M).all(axis=1)][:, np.isfinite(M).all(axis=0)] if M.size else M
    if corr:
        d = np.diag(M)
        out.append(("correlation: unit diagonal where defined, |r| ≤ 1  [10.72 CC-4]",
                    bool(np.all((d == 1.0) | np.isnan(d)) and np.all(np.abs(M[~np.isnan(M)]) <= 1.0)), None, None, ""))
    if fin.size and np.isfinite(M).all():
        ev = np.linalg.eigvalsh(M)
        out.append(check("positive semidefinite: λ_min ≥ −64·p·u·tr  [10.72 CC-6]", max(0.0, -float(ev.min())) / max(64 * p * u * float(np.trace(np.abs(M))), 1e-300), 1.0))
    return out


def rule_histcounts(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; r = env["result"]
    x = [float(v) for v in arr(req["x"]).ravel()]
    if "edges" in req:
        e, src = [float(v) for v in arr(req["edges"]).ravel()], "edges"
    else:
        nb = int(req["nbins"])
        if "bin_limits" in req:
            lo, hi, src = float(req["bin_limits"][0]), float(req["bin_limits"][1]), "bin_limits"
        else:
            fin = [v for v in x if math.isfinite(v)]
            lo, hi, src = min(fin), max(fin), "data_range"
            if lo == hi:
                lo, hi = lo - 0.5, hi + 0.5
        w = (hi - lo) / nb
        e = [lo + k * w for k in range(nb + 1)]
        e[0], e[nb] = lo, hi
    nb = len(e) - 1
    counts, bins = [0] * nb, []
    nn = nbw = nab = 0
    for v in x:
        if math.isnan(v):
            nn += 1; bins.append(-1)
        elif v < e[0]:
            nbw += 1; bins.append(-1)
        elif v > e[-1]:
            nab += 1; bins.append(-1)
        else:
            lo_, hi_ = 0, nb
            if v == e[-1]:
                k = nb - 1
            else:
                while hi_ - lo_ > 1:
                    mid = (lo_ + hi_) // 2
                    if e[mid] <= v:
                        lo_ = mid
                    else:
                        hi_ = mid
                k = lo_
            counts[k] += 1; bins.append(k)
    N = len(x) - nn
    widths = [e[k + 1] - e[k] for k in range(nb)]
    norm = req.get("normalization", "count")
    cum, acc = [], 0
    for c in counts:
        acc += c; cum.append(acc)
    vals = {"count": [float(c) for c in counts], "probability": [c / N for c in counts], "pdf": [c / (N * w_) for c, w_ in zip(counts, widths)],
            "countdensity": [c / w_ for c, w_ in zip(counts, widths)], "cumcount": [float(c) for c in cum], "cdf": [c / N for c in cum]}[norm]
    out = [("edges bitwise vs the runner's HC-3 recomputation  [10.73 HC-3]", list(arr(r["edges"]).ravel()) == e, None, None, ""),
           ("counts, bin, n_nan / n_below / n_above equal the runner's exact count  [10.73 HC-4]",
            r.get("counts") == counts and r.get("bin") == bins and (r.get("n_nan"), r.get("n_below"), r.get("n_above")) == (nn, nbw, nab), None, None,
            f"impl={r.get('counts')} runner={counts}"),
           ("values bitwise vs the HC-5 normalization  [10.73 HC-5]", list(arr(r["values"]).ravel()) == vals, None, None, ""),
           ("echo: normalization, edges_source  [10.73 HC-1]", r.get("normalization") == norm and r.get("edges_source") == src, None, None, "")]
    return out


# ---------------------------------------------------------------- v0.4.55: sqrtm / logm (profiles 10.83, 10.84)
def rule_sqrtm(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    n = int(e["shape"][0])
    A = decode(req["A"]).reshape(n, n)
    X = decode(r["X"]).reshape(n, n)
    Xt = arr(e["X"]).reshape(n, n)
    out = []
    if list(r["X"]["shape"]) != [n, n]:
        return [fail("X: shape [n, n]  [SQ-1]", f"got {r['X']['shape']}, want {[n, n]}")]
    # relative, not max(1, ·): sqrtm(cA) = √c·sqrtm(A), and an absolute floor would accept anything for ‖A‖ ≈ 1e-200
    sx = max(float(np.max(np.abs(Xt))), 1e-300)
    nt = float(np.linalg.norm(Xt / sx))
    rel = float(np.linalg.norm((X - Xt) / sx) / nt) if nt > 0 else float(np.linalg.norm(X))
    out.append(check("X vs the 50-digit truth: ‖ΔX‖_F/‖X‖_F ≤ 64·n·u  [SQ-6]", rel, 64 * n * U))
    out.append(("X dtype is c128 exactly when the principal root has a non-negligible imaginary part  [SQ-4]",
                r["X"].get("dtype") == ("c128" if e["complex_result"] else "f64"), None, None,
                f"got {r['X'].get('dtype')}, reference {'c128' if e['complex_result'] else 'f64'}"))
    out.append(("method is schur_bjorck_hammarling  [SQ-2]", r.get("method") == "schur_bjorck_hammarling", None, None,
                f"got {r.get('method')}"))
    out.append(("singular flag equals the reference  [SQ-3]", r.get("singular") == e["singular"], None, None,
                f"got {r.get('singular')}, reference {e['singular']}"))
    want_w = case.get("expect_warning")
    got_w = [w.get("code") for w in (env.get("warnings") or [])]
    if want_w:
        out.append((f"expected warning {want_w}  [SQ-3]", want_w in got_w, None, None, f"warnings: {got_w}"))
    # residual recomputed from the request A and the returned X
    na = float(np.linalg.norm(A, 1))
    res = float(np.linalg.norm(A - X @ X, 1) / na) if na else 0.0
    out.append(check("residual = ‖A − X²‖₁/‖A‖₁ recomputed by the runner  [SQ-5]", res, 1e-8))
    rres = num(r.get("residual"))
    out.append(check("returned residual agrees with the runner's recomputation  [SQ-5]",
                     abs(res - rres) / max(1.0, res), 1e-10))
    claims = (env.get("trust") or {}).get("checks") or {}
    if claims.get("residual_small") is True:
        out.append(("claim: residual_small = true agrees with the recomputed square residual  [E-11b]", res <= 1e-8,
                    None, None, f"residual = {res:.3e}"))
    return out


def rule_logm(case, env, manifest, req=None, expected=None):
    from scipy import linalg as sla
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    n = int(e["shape"][0])
    A = decode(req["A"]).reshape(n, n)
    L = decode(r["L"]).reshape(n, n)
    Lt = arr(e["L"]).reshape(n, n)
    out = []
    if list(r["L"]["shape"]) != [n, n]:
        return [fail("L: shape [n, n]  [LG-1]", f"got {r['L']['shape']}, want {[n, n]}")]
    rel = float(np.linalg.norm(L - Lt) / max(np.linalg.norm(Lt), 1.0))
    out.append(check("L vs the 50-digit truth: ‖ΔL‖_F/max(1,‖L‖_F) ≤ 64·n·u  [LG-6]", rel, 64 * n * U))
    out.append(("L dtype is c128 exactly when the branch is complex  [LG-4]",
                r["L"].get("dtype") == ("c128" if e["complex_result"] else "f64"), None, None,
                f"got {r['L'].get('dtype')}, reference {'c128' if e['complex_result'] else 'f64'}"))
    out.append(("method is schur_inverse_scaling_squaring  [LG-2]", r.get("method") == "schur_inverse_scaling_squaring",
                None, None, f"got {r.get('method')}"))
    out.append(("principal equals the reference  [LG-3]", r.get("principal") == e["principal"], None, None,
                f"got {r.get('principal')}, reference {e['principal']}"))
    out.append(("exitflag equals the reference (0 for a nonsingular f64 input)  [LG-2]",
                r.get("exitflag") == e["exitflag"], None, None, f"got {r.get('exitflag')}, reference {e['exitflag']}"))
    out.append(("iterations is an integer in 0..100  [LG-2]",
                isinstance(r.get("iterations"), int) and 0 <= r["iterations"] <= 100, None, None,
                f"got {r.get('iterations')!r}"))
    want_w = case.get("expect_warning")
    got_w = [w.get("code") for w in (env.get("warnings") or [])]
    if want_w:
        out.append((f"expected warning {want_w}  [LG-3]", want_w in got_w, None, None, f"warnings: {got_w}"))
    # independent: LAPACK's real Schur form of the request decides the branch. Real eigenvalues are its
    # 1×1 blocks (dhseqr standardizes 2×2 blocks with real eigenvalues away), so "on the negative real
    # axis" is exact, without a tolerance (LG-3, v0.4.56): a conjugate pair −1 ± 1e-17i is not on it.
    Ts = sla.schur(np.real(A).astype(float), output="real")[0]  # A is real (LG-1); decode may give complex dtype
    neg, k = False, 0
    while k < n:
        if k + 1 < n and Ts[k + 1, k] != 0.0:
            k += 2
        else:
            neg = neg or Ts[k, k] < 0.0
            k += 1
    out.append(("principal = (no eigenvalue on the negative real axis)  [LG-3]",
                r.get("principal") == (not neg), None, None,
                f"got principal={r.get('principal')}, negative-real eigenvalues={neg}"))
    # inverse residual recomputed with scipy from the request and the returned L
    with np.errstate(all="ignore"):
        E = sla.expm(L)
    na = float(np.linalg.norm(A, 1))
    res = float(np.linalg.norm(E - A, 1) / na) if na else float("inf")
    out.append(check("inverse residual ‖expm(L) − A‖₁/‖A‖₁ recomputed by the runner  [LG-5]", res, 1e-8))
    rres = num(r.get("residual"))
    out.append(check("returned residual agrees with the runner's recomputation  [LG-5]",
                     abs(res - rres) / max(1.0, res), 1e-10))
    claims = (env.get("trust") or {}).get("checks") or {}
    if claims.get("inverse_consistent") is True:
        out.append(("claim: inverse_consistent = true agrees with the recomputed inverse residual  [E-11b]",
                    res <= 1e-8, None, None, f"inverse residual = {res:.3e}"))
    return out


# ---------------------------------------------------------------- signal.rate.decimate (profile 10.94, parity.yaml: T2)
def rule_decimate(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    out = []
    try:
        yg, yr = arr(r["y"]), arr(e["y"])
    except Exception as ex:
        return [fail("y decodes  [DC-1]", str(ex))]
    if yg.shape != yr.shape:
        return [fail("y shape equals the reference  [DC-1]", f"got {yg.shape}, reference {yr.shape}")]
    err = float(np.max(np.abs(yg - yr))) / max(1.0, float(np.max(np.abs(yr)))) if yg.size else 0.0
    out.append(check("y vs scipy reference (cheby1 + sosfiltfilt padlen=24 + downsample): max|Δy|/max(1,max|y_ref|) ≤ 1e-9  [DC-1]", err, 1e-9))
    shape_ok = (num(r.get("r")) == num(e["r"]) and r.get("input_length") == e["input_length"]
                and r.get("output_length") == e["output_length"] and r.get("channels") == e["channels"])
    out.append(("r echo: r, input_length, output_length, channels match the reference  [DC-2]", shape_ok, None, None,
                f"got r={r.get('r')}, n={r.get('input_length')}, ny={r.get('output_length')}, ch={r.get('channels')}"))
    ferr = max(abs(num(r.get("cutoff_normalized")) - num(e["cutoff_normalized"])),
               abs(num(r.get("passband_ripple_db")) - num(e["passband_ripple_db"])))
    out.append(("filter descriptor: order=8, ripple=0.05 dB, cutoff=0.8/r, form=sos  [DC-3]",
                r.get("filter_order") == e["filter_order"] and r.get("filter_form") == e["filter_form"] and ferr <= 1e-15,
                None, None, f"got order={r.get('filter_order')}, form={r.get('filter_form')}, cutoff={r.get('cutoff_normalized')}, ripple={r.get('passband_ripple_db')}"))
    return out


RULES = {"linalg.func.expm": rule_expm, "linalg.decomp.schur": rule_schur, "linalg.system.lstsq": rule_lstsq, "signal.design.cheby1": rule_cheby, "signal.design.cheby2": rule_cheby, "signal.filter.filtfilt": rule_filtfilt, "signal.design.freqz": rule_freqz, "optim.quadratic.quadprog": rule_quadprog, "optim.scalar.fminbnd": rule_fminbnd, "linalg.decomp.lu": rule_lu, "linalg.decomp.qr": rule_qr, "linalg.decomp.chol": rule_chol, "linalg.subspace.rank": rule_rank, "linalg.subspace.basis": rule_basis, "linalg.matrix.pinv": rule_pinv, "linalg.matrix.norm": rule_norm, "linalg.matrix.cond": rule_cond, "linalg.matrix.inv": rule_inv, "linalg.matrix.det": rule_det, "signal.spectral.fft": rule_fft, "ode.ivp.solve": rule_ode, "linalg.system.solve": rule_linsolve, "interp.grid.interp1": rule_interp1,
         "fit.poly.polyfit": rule_polyfit, "linalg.decomp.eig": rule_eig, "linalg.decomp.svd": rule_svd,
         "signal.design.butter": rule_butter, "signal.filter.filter": rule_filter,
         "nonlinear.root.fzero": rule_fzero, "nonlinear.system.fsolve": rule_fsolve,
         "optim.linear.linprog": rule_linprog, "optim.linear.intlinprog": rule_intlinprog, "optim.local.fmincon": rule_fmincon, "optim.local.fminsearch": rule_fminsearch,
         "calculus.quadrature.integral": rule_integral, "calculus.quadrature.trapz": rule_trapz,
         "fit.poly.polyval": rule_polyval, "fit.poly.roots": rule_roots, "fit.poly.deconv": rule_deconv, "fit.poly.residue": rule_residue,
         "stats.describe.moments": rule_moments, "calculus.diff.gradient": rule_gradient, "signal.measure.findpeaks": rule_findpeaks, "signal.filter.conv": rule_conv, "signal.spectral.xcorr": rule_xcorr, "signal.spectral.spectrogram": rule_spectrogram, "signal.spectral.hilbert": rule_hilbert, "stats.describe.cov": rule_cov, "stats.describe.histcounts": rule_histcounts, "calculus.quadrature.integral2": rule_integral2, "interp.grid.spline": rule_spline, "interp.scattered.griddata": rule_griddata, "interp.grid.interp2": rule_interp2, "stats.regression.regress": rule_regress, "optim.local.fminunc": rule_fminunc, "stats.distribution.eval": rule_distribution, "stats.test.ttest": rule_ttest, "signal.rate.resample": rule_resample, "stats.multivariate.pca": rule_pca, "stats.describe.quantile": rule_quantile, "optim.lsq.lsqnonlin": rule_lsqnonlin, "fit.nonlinear.lsqcurvefit": rule_lsqcurvefit, "optim.lsq.lsqlin": rule_lsqlin, "signal.design.fir1": rule_fir1, "signal.spectral.pwelch": rule_pwelch,
         "linalg.func.sqrtm": rule_sqrtm, "linalg.func.logm": rule_logm,
         "linalg.decomp.geig": rule_geig, "stats.regression.fitlm": rule_fitlm, "signal.rate.decimate": rule_decimate, "signal.design.ellip": rule_ellip,
         "ode.bvp.solve": rule_bvp,
         "pde.parabolic.pdepe": rule_pdepe,
         "stats.doseresponse.bmd": rule_bmd}
