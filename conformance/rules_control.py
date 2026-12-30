"""Numeric comparison rules (spec 9.4 CF-6) for control.lti.poles_zeros, control.lti.bode, control.lti.step,
control.design.lqr, control.lti.c2d, control.lti.lsim (v0.4.5), control.design.pidtune (v0.4.6) and
control.math.care, control.math.dare, control.design.kalman (v0.4.31), control.lti.nyquist and control.lti.dcgain (v0.4.36).

Each rule is rule(case, env, manifest, req=None, expected=None) -> [(check, ok, max_error, tolerance, detail)].
The first entry is the operator's primary field; the runner reuses its deviation for the section-0 column-major check.

Ground rules (CF-6):
  * tolerances come from the suite (the operator's parity.yaml), never from the implementation's manifest or envelope;
  * every condition number (kappa) is computed here, from the reference request or the reference values;
    nothing the implementation reports (trust.error_estimate, trust.condition, trust.derived) is used;
  * unordered sets (poles, zeros) are matched (V-5, R-2); state-space realizations are compared through invariants
    (transfer-function values and poles), because a different but equivalent realization is a correct answer (V-5).
"""
import numpy as np
import scipy.linalg as sla
import scipy.signal as sps

EPS = np.finfo(float).eps
_NF = {"NaN": float("nan"), "Inf": float("inf"), "-Inf": float("-inf")}


# ---------------------------------------------------------------- decoding
def num(x):
    if x is None:
        return float("nan")
    return _NF[x] if isinstance(x, str) else float(x)


def arr(o):
    """Inline dense array ({dtype, shape, data}), {unit, value} quantity, a list of [re, im] pairs or a plain list."""
    if isinstance(o, dict) and "value" in o and "unit" in o:
        o = o["value"]
    if isinstance(o, dict) and "data" in o:
        if "data_b64" in o or "uri" in o:
            raise ValueError("only inline JSON arrays are compared")
        shape = o.get("shape", [len(o["data"])])
        if o.get("dtype") == "c128":
            return np.array([complex(num(z[0]), num(z[1])) for z in o["data"]], dtype=complex).reshape(shape)
        return np.array([num(x) for x in o["data"]], dtype=float).reshape(shape)
    if isinstance(o, list):
        if o and isinstance(o[0], list) and len(o[0]) == 2 and not isinstance(o[0][0], list):
            return np.array([complex(num(z[0]), num(z[1])) for z in o], dtype=complex)
        return np.array([num(x) for x in np.ravel(np.array(o, dtype=object))], dtype=float)
    return np.array([num(o)])


def scalar(o):
    if isinstance(o, dict) and "value" in o:
        o = o["value"]
    return num(o)


def check(name, err, tol, detail=""):
    ok = bool(err <= tol) if np.isfinite(err) else False
    return (name, ok, float(err) if np.isfinite(err) else None, float(tol), "" if ok else (detail or f"error={err:.3e} > tolerance={tol:.3e}"))


def fail(name, detail):
    return (name, False, None, None, detail)


# ---------------------------------------------------------------- shared measures
def rel_fro(a, b):
    a, b = np.asarray(a), np.asarray(b)
    if a.shape != b.shape:
        return float("inf")
    d = np.linalg.norm(a - b)
    return 0.0 if d == 0 else float(d / max(np.linalg.norm(b), np.finfo(float).tiny))


def match(got, ref):
    """Globally greedy nearest matching of two complex sets (V-5, R-2). Returns [(ref_value, got_value)] or None."""
    got, ref = list(np.ravel(got)), list(np.ravel(ref))
    if len(got) != len(ref):
        return None
    pairs, ug, ur = [], set(), set()
    d = sorted((abs(g - r), i, j) for i, g in enumerate(got) for j, r in enumerate(ref))
    for _, i, j in d:
        if i not in ug and j not in ur:
            ug.add(i); ur.add(j); pairs.append((ref[j], got[i]))
    return pairs


def kappa_root(p, r):
    """Wilkinson relative condition number of a simple root r of the real polynomial p (highest degree first)."""
    n = len(p) - 1
    s = sum(abs(a) * abs(r) ** (n - k) for k, a in enumerate(p))
    d = abs(np.polyval(np.polyder(p), r)) if n > 0 else 0.0
    return float("inf") if d == 0 else s / (max(1.0, abs(r)) * d)


def roots_check(name, got, ref, base):
    """Matched root sets; tolerance per root base * max(1, kappa_root) with kappa from the reference set's polynomial.
    Reported error is max_i |delta_i| / max(1,|r_i|) / max(1, kappa_i), compared with base."""
    pairs = match(got, ref)
    if pairs is None:
        return fail(name, f"count {np.size(got)} != reference {np.size(ref)}")
    if not pairs:
        return check(name, 0.0, base)
    p = np.real(np.poly(np.ravel(ref)))
    worst, where = 0.0, None
    for r, g in pairs:
        e = abs(g - r) / max(1.0, abs(r)) / max(1.0, kappa_root(p, r))
        if e > worst:
            worst, where = e, r
    return check(name, worst, base, f"max |Δ|/max(1,|r|)/κ = {worst:.3e} > {base:.1e}" + (f" (at reference root {where:.6g})" if where is not None else ""))


# ---------------------------------------------------------------- control.lti.poles_zeros (parity.yaml: T2, kappa_root)
def rule_poles_zeros(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    base = 1e-10
    wp, wz = arr(e["poles"]), arr(e["zeros"])
    gp, gz = arr(r["poles"]), arr(r["zeros"])
    out = [roots_check("poles: matched set, |Δ|/max(1,|r|) ≤ 1e-10·max(1,κ_root)  [V-5]", gp, wp, base),
           roots_check("zeros: matched set, |Δ|/max(1,|r|) ≤ 1e-10·max(1,κ_root)  [V-5]", gz, wz, base)]
    gd, wd = arr(r["dcgain"]).ravel(), arr(e["dcgain"]).ravel()
    name = "dcgain: |Δ|/max(1,|ref|) ≤ 1e-10·max(1, Π(1+|p|)/Π|p|); ±Inf exact"
    if gd.shape != wd.shape:
        out.append(fail(name, f"shape {gd.shape} != {wd.shape}"))
    else:
        k = max(1.0, float(np.prod(1 + np.abs(wp)) / max(np.prod(np.abs(wp)), 1e-300))) if wp.size else 1.0
        worst, bad_inf = 0.0, []
        for a, b in zip(gd, wd):
            if np.isinf(a) or np.isinf(b):
                if a != b:
                    bad_inf.append((a, b))
            else:
                worst = max(worst, abs(a - b) / max(1.0, abs(b)) / k)
        out.append(fail(name, f"infinite DC gain disagrees: {bad_inf}") if bad_inf else check(name, worst, base))
    if "natural_frequency" in e and "damping_ratio" in e:
        wn, zr = arr(e["natural_frequency"]).ravel(), arr(e["damping_ratio"]).ravel()
        gwn, gzr = arr(r["natural_frequency"]).ravel(), arr(r["damping_ratio"]).ravel()
        pp = np.real(np.poly(wp)) if wp.size else np.array([1.0])
        if gwn.size != gp.size or gzr.size != gp.size or wn.size != wp.size:
            out.append(fail("natural_frequency / damping_ratio", "length does not match the pole count"))
        else:
            ew = ez = 0.0
            for k_, p in enumerate(wp):
                j = int(np.argmin(np.abs(gp - p)))                         # attribute of the matched returned pole
                kap = max(1.0, kappa_root(pp, p))
                ew = max(ew, abs(gwn[j] - wn[k_]) / max(1.0, abs(wn[k_])) / kap)
                if np.isfinite(zr[k_]):
                    ez = max(ez, abs(gzr[j] - zr[k_]) / kap)
            out.append(check("natural_frequency of the matched pole ≤ 1e-10·max(1,κ_root)", ew, base))
            out.append(check("damping_ratio of the matched pole ≤ 1e-10·max(1,κ_root)", ez, base))
    # `stable` is a boolean (CF-6: must be identical) - derived here from the reference poles, skipped when a
    # reference pole is too close to the stability boundary for the comparison to be meaningful
    if wp.size and "stable" in r:
        disc = num(req["system"].get("ts", 0)) > 0
        margin = (1 - np.abs(wp)) if disc else -np.real(wp)
        if np.min(np.abs(margin)) > 1e-8:
            want = bool(np.all(margin > 0))
            out.append(("stable equals the value implied by the reference poles  [CF-6]", r["stable"] is want, None, None,
                        f"got {r['stable']}, reference poles imply {want}"))
    return out


# ---------------------------------------------------------------- control.lti.bode (parity.yaml: T3)
def _bode_kappa(req, w):
    """Runner-side condition of evaluating G at s = jw (or z = e^{jw ts}), per frequency, from the reference request:
    1 + max over poles p of |s| / |s - p| (relative sensitivity of 1/(s-p) to a relative perturbation of s and p).
    Large only near a pole on the evaluation contour, the near_imag_axis_poles family."""
    sysd = req["system"]
    ts = num(sysd.get("ts", 0))
    if sysd["kind"] == "tf":
        dens = [np.array(sysd["den"], dtype=float)] if not isinstance(sysd["den"][0], list) else \
               [np.array(d, dtype=float) for row in sysd["den"] for d in row]
        poles = np.concatenate([np.roots(d) for d in dens]) if dens else np.array([])
    elif sysd["kind"] == "zpk":
        poles = arr(sysd["p"]).ravel().astype(complex)
    else:
        poles = np.linalg.eigvals(arr(sysd["A"])) if arr(sysd["A"]).size else np.array([])
    s = np.exp(1j * w * ts) if ts > 0 else 1j * w
    if poles.size == 0:
        return np.ones_like(w)
    d = np.min(np.abs(s[:, None] - poles[None, :]), axis=1)
    return 1.0 + np.abs(s) / np.maximum(d, 1e-300)


def rule_bode(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    gm, gph, gw = arr(r["magnitude"]), arr(r["phase"]), arr(r["w"]).ravel()
    wm, wph, ww = np.array(e["magnitude_db"], dtype=float), np.array(e["phase_deg"], dtype=float), np.array(e["w"], dtype=float)
    shape = tuple(e["shape"])
    if gm.shape != shape or gph.shape != shape or gw.shape != ww.shape:
        return [fail("magnitude: shape [ny, nu, nw]", f"got magnitude {gm.shape}, phase {gph.shape}, w {gw.shape}; reference {shape}, w {ww.shape}")]
    k = _bode_kappa(req, ww)                                               # per frequency, broadcast over channels
    em = np.abs(gm.reshape(-1, shape[-1]) - wm.reshape(-1, shape[-1])) / k
    # Phase is compared on the branch the spec fixes (10.x: first point in (c-180, c+180], then numpy-style unwrap;
    # unwrap=false: every point in that interval), not modulo 360 (spec 12.1 item 22). Only where the reference sits
    # within 1e-6 deg of the branch boundary, so that rounding alone may put a correct answer on the other side, is
    # the comparison modulo 360: the whole channel when unwrapping (the first point decides it), else that point.
    c = num(req.get("branch_center_deg", 0.0)); unwrap = req.get("unwrap", True) is not False
    dp = gph.reshape(-1, shape[-1]) - wph.reshape(-1, shape[-1])
    wr = wph.reshape(-1, shape[-1])
    edge = np.minimum(np.abs(wr - (c - 180.0)), np.abs(wr - (c + 180.0))) < 1e-6
    if unwrap:
        edge = np.repeat(edge[:, :1], shape[-1], axis=1)
    dp = np.where(edge, (dp + 180.0) % 360.0 - 180.0, dp)
    ep = np.abs(dp) / k
    ew = np.max(np.abs(gw - ww) / np.abs(ww)) if ww.size else 0.0
    return [check("magnitude: |Δ dB| ≤ 1e-9·κ(ω)", float(np.max(em)) if em.size else 0.0, 1e-9),
            check("phase on the spec's branch (not mod 360): |Δ| ≤ 1e-8·κ(ω) deg", float(np.max(ep)) if ep.size else 0.0, 1e-8),
            check("w: relative ≤ 1e-14 (rad/s)", ew, 1e-14)]


# ---------------------------------------------------------------- control.lti.step (parity.yaml: T2)
INFO_TIME = [("rise_time", "RiseTime"), ("settling_time", "SettlingTime"), ("peak_time", "PeakTime")]
INFO_VAL = [("peak", "Peak"), ("settling_min", "SettlingMin"), ("settling_max", "SettlingMax"), ("steady_state", "SteadyStateValue")]
INFO_PCT = [("overshoot", "Overshoot"), ("undershoot", "Undershoot")]


def rule_step(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    gy, wy = arr(r["y"]), np.array(e["y"], dtype=float)
    gt, wt = arr(r["t"]).ravel(), np.array(e["t"], dtype=float)
    shape = tuple(e["shape"])
    if gy.shape != shape or gt.shape != wt.shape:
        return [fail("y: shape [ny, nu, nt]", f"got y {gy.shape}, t {gt.shape}; reference {shape}, t {wt.shape}")]
    scale = max(1.0, float(np.max(np.abs(wy)))) if wy.size else 1.0
    out = [check("y: max|Δ| / max(1, max|y_ref|) ≤ 1e-10", float(np.max(np.abs(gy.ravel() - wy))) / scale if wy.size else 0.0, 1e-10),
           check("t: |Δ| ≤ 1e-12 s", float(np.max(np.abs(gt - wt))) if wt.size else 0.0, 1e-12),
           ("n_grid_points equals the reference  [CF-6]", r.get("n_grid_points") == e["n_grid_points"], None, None,
            f"got {r.get('n_grid_points')}, reference {e['n_grid_points']}")]
    if case.get("expect_info_null"):
        out.append(("info is null (unstable system, R-3)", r.get("info") is None, None, None, f"got {str(r.get('info'))[:80]}"))
        return out
    if "info" not in e:
        return out
    dt = float(wt[1] - wt[0]) if wt.size > 1 else 0.0                      # grid spacing of the reference, not the impl's dt
    rows = e["info"]
    siso = len(rows) == 1 and len(rows[0]) == 1
    et = ev = ep = 0.0
    msgs = []
    for i, row in enumerate(rows):
        for j, w in enumerate(row):
            try:
                g = r["info"] if siso else r["info"][i][j]
            except (TypeError, IndexError, KeyError):
                msgs.append(f"info[{i}][{j}] missing"); continue
            ss = w.get("SteadyStateValue")
            if ss is None or not abs(num(ss)) > 1e-12:                    # zero DC gain: info undefined, AEOI returns null
                if g is not None:
                    msgs.append(f"info[{i}][{j}] should be null (zero DC gain)")
                continue
            if g is None:
                msgs.append(f"info[{i}][{j}] is null"); continue
            for a, b in INFO_TIME:
                x, y = scalar(g[a]), num(w[b])
                if not (np.isnan(x) and np.isnan(y)):
                    et = max(et, abs(x - y) / dt if dt else (0.0 if x == y else np.inf))
            for a, b in INFO_VAL:
                x, y = scalar(g[a]), num(w[b])
                ev = max(ev, abs(x - y) / max(abs(y), 1e-300))
            for a, b in INFO_PCT:
                ep = max(ep, abs(scalar(g[a]) - num(w[b])))
    out.append(("info present / null as in the reference", not msgs, None, None, "; ".join(msgs[:3])))
    out.append(check("info times (rise, settling, peak): |Δ| ≤ dt (one grid step, I-10)", et, 1.0 + 1e-9))
    out.append(check("info values (peak, settling min/max, steady state): relative ≤ 1e-9", ev, 1e-9))
    out.append(check("info overshoot / undershoot: |Δ| ≤ 1e-6 %", ep, 1e-6))
    return out


# ---------------------------------------------------------------- control.design.lqr (parity.yaml: T2; mpmath: 1e-12)
def _lqr_matrices(req):
    A, B, Q, R = (arr(req[k]) for k in ("A", "B", "Q", "R"))
    N = arr(req["N"]) if req.get("N") is not None else np.zeros(B.shape)
    return A, B, Q, R, N


def rule_lqr(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    S, K, P = arr(r["S"]), arr(r["K"]), arr(r["closed_loop_poles"]).ravel()
    eS, eK, eP = arr(e["S"]), arr(e["K"]), arr(e["closed_loop_poles"]).ravel()
    A, B, Q, R, N = _lqr_matrices(req)
    # Same kappa-scaled tolerance for every reference engine (spec 12.1 item 23): the 50-digit mpmath values are a
    # more accurate reference, not a stricter requirement. "1e-12, not loosened" in parity.yaml is the reference
    # implementation's own target (cargo test parity_hp); a backward-stable solver without refinement does not meet
    # it on these families (SciPy: up to 3.7e-9, golden field scipy_forward_error_rel_max). Justified larger
    # deviations go to the declaration's known_deviations (CF-7).
    c = max(1.0, num(e["cond_S"]) / 1e2)                                   # cond_S of the reference solution
    tS, tK, tP = 1e-10 * c, 1e-9 * c, 1e-8 * c
    pairs = match(P, eP)
    pe = max((abs(g - w) / max(1.0, abs(w)) for w, g in pairs), default=0.0) if pairs is not None else np.inf
    out = [check("S: rel_fro ≤ 1e-10·max(1, cond_S/100)", rel_fro(S, eS), tS),
           check("K: rel_fro ≤ 1e-9·max(1, cond_S/100)", rel_fro(K, eK), tK),
           check("closed_loop_poles: matched set, |Δ|/max(1,|p|) ≤ 1e-8·max(1, cond_S/100)  [V-5]", pe, tP)]
    # independent invariants on the implementation's own S and K (CF-8, recommended): no reference value needed.
    # Residuals are normalised by the size of the terms (backward-error form), so that cond(R) up to 1e12 does not
    # turn the runner's own rounding into a failure; R is never inverted.
    if S.shape == A.shape and K.shape == (B.shape[1], A.shape[0]):
        n2 = lambda M: np.linalg.norm(M, 2) if M.size else 0.0
        res = A.T @ S + S @ A - K.T @ R @ K + Q                            # = CARE residual when R K = Bᵀ S + Nᵀ
        den = 2 * n2(A) * n2(S) + n2(K) ** 2 * n2(R) + n2(Q)
        out.append(check("CARE residual AᵀS + SA − KᵀRK + Q, recomputed by the runner: ‖·‖₂ / (2‖A‖‖S‖ + ‖K‖²‖R‖ + ‖Q‖) ≤ 1e-12",
                         n2(res) / max(den, 1e-300), 1e-12))
        out += e11b_checks(env, manifest, n2(res) / max(den, 1e-300))
        BSN = B.T @ S + N.T
        out.append(check("K consistent with S: ‖RK − (BᵀS + Nᵀ)‖ / (‖R‖‖K‖ + ‖BᵀS + Nᵀ‖) ≤ 1e-12",
                         n2(R @ K - BSN) / max(n2(R) * n2(K) + n2(BSN), 1e-300), 1e-12))
        out.append(check("S symmetric: ‖S − Sᵀ‖/‖S‖ ≤ 1e-12", np.linalg.norm(S - S.T) / max(np.linalg.norm(S), 1e-300), 1e-12))
        ev = np.linalg.eigvals(A - B @ K)
        out.append(("A − BK is stable, recomputed by the runner", bool(np.all(ev.real < 0)), None, None, f"max Re = {ev.real.max():.3e}"))
    return out


# ---------------------------------------------------------------- control.math.care / control.math.dare (v0.4.31, parity.yaml: T2)
def _n2(M):
    return np.linalg.norm(M, 2) if M.size else 0.0


def e11b_checks(env, manifest, runner_res):
    """Spec 4.1 E-11b (v0.4.34): an equation-solving operator declares `residual_small` as a post-condition and
    reports it as a boolean; a reported true must agree with the runner's own residual. The runner's residual is a
    backward-error form in the 2-norm (residual over the sizes of the terms), comparable to but not identical with
    the profile's Frobenius form, so the agreement test uses the profile's 1e-8 bound only one way (claim true ⇒
    runner ≤ 1e-8), never to fail a correctly reported false."""
    claim = ((env.get("trust") or {}).get("checks") or {}).get("residual_small", "absent")
    declared = "residual_small" in (((manifest or {}).get("receipt") or {}).get("postconditions") or [])
    out = [("E-11b: residual_small declared in receipt.postconditions and reported as a boolean", declared and isinstance(claim, bool), None, None,
            f"declared={declared} trust.checks.residual_small={claim}")]
    if claim is True and runner_res is not None:
        out.append(check("E-11b: residual_small = true agrees with the runner's residual (≤ 1e-8)", runner_res, 1e-8))
    return out


def _are_rule(case, env, manifest, req, expected, disc, names=("X", "L", "S")):
    """care / dare; dlqr reuses it with names ("S", "closed_loop_poles", "N") and no weight_psd output."""
    xs, ls, cs = names
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    X, K, P = arr(r[xs]), arr(r["K"]), arr(r[ls]).ravel()
    eX, eK, eP = arr(e[xs]), arr(e["K"]), arr(e[ls]).ravel()
    A, B, Q, R = (arr(req[k]) for k in ("A", "B", "Q", "R"))
    S = arr(req[cs]) if req.get(cs) is not None else np.zeros(B.shape)
    ck = "cond_" + xs
    c = max(1.0, (num(e[ck]) if ck in e else float(np.linalg.cond(eX))) / 1e2)   # cond of the reference solution (CF-6)
    pairs = match(P, eP)
    pe = max((abs(g - w) / max(1.0, abs(w)) for w, g in pairs), default=0.0) if pairs is not None else np.inf
    out = [check(f"{xs}: rel_fro ≤ 1e-10·max(1, cond_{xs}/100)", rel_fro(X, eX), 1e-10 * c),
           check(f"K: rel_fro ≤ 1e-9·max(1, cond_{xs}/100)", rel_fro(K, eK), 1e-9 * c),
           check(f"{ls}: matched set, |Δ|/max(1,|p|) ≤ 1e-8·max(1, cond_{xs}/100)  [V-5]", pe, 1e-8 * c)]
    W = np.block([[Q, S], [S.T, R]])
    wpsd = bool(np.linalg.eigvalsh(W).min() >= -1e-10 * np.linalg.norm(W))
    if xs == "X":
        out.append(("weight_psd equals the runner's eigenvalue test of [[Q,S],[Sᵀ,R]]", r.get("weight_psd") is wpsd, None, None, f"impl={r.get('weight_psd')} runner={wpsd}"))
    if X.shape == A.shape and K.shape == (B.shape[1], A.shape[0]):
        # independent invariants (CF-8), backward-error form; R and R + BᵀXB are never inverted
        if disc:
            Rk = R + B.T @ X @ B; rhs = B.T @ X @ A + S.T
            res = A.T @ X @ A - X - K.T @ Rk @ K + Q                       # = DARE residual when Rk K = BᵀXA + Sᵀ
            den = _n2(A) ** 2 * _n2(X) + _n2(X) + _n2(K) ** 2 * _n2(Rk) + _n2(Q)
            name = "DARE residual AᵀXA − X − Kᵀ(R + BᵀXB)K + Q, recomputed by the runner: ‖·‖₂ / (‖A‖²‖X‖ + ‖X‖ + ‖K‖²‖R + BᵀXB‖ + ‖Q‖) ≤ 1e-12"
        else:
            Rk = R; rhs = B.T @ X + S.T
            res = A.T @ X + X @ A - K.T @ R @ K + Q
            den = 2 * _n2(A) * _n2(X) + _n2(K) ** 2 * _n2(R) + _n2(Q)
            name = "CARE residual AᵀX + XA − KᵀRK + Q, recomputed by the runner: ‖·‖₂ / (2‖A‖‖X‖ + ‖K‖²‖R‖ + ‖Q‖) ≤ 1e-12"
        out.append(check(name, _n2(res) / max(den, 1e-300), 1e-12))
        out += e11b_checks(env, manifest, _n2(res) / max(den, 1e-300))
        out.append(check("K consistent with X: ‖R̃K − rhs‖ / (‖R̃‖‖K‖ + ‖rhs‖) ≤ 1e-12 (R̃ = R or R + BᵀXB)", _n2(Rk @ K - rhs) / max(_n2(Rk) * _n2(K) + _n2(rhs), 1e-300), 1e-12))
        out.append(check("X symmetric: ‖X − Xᵀ‖/‖X‖ ≤ 1e-12", np.linalg.norm(X - X.T) / max(np.linalg.norm(X), 1e-300), 1e-12))
        ev = np.linalg.eigvals(A - B @ K)
        st = bool(np.all(np.abs(ev) < 1)) if disc else bool(np.all(ev.real < 0))
        out.append(("A − BK is stable (stabilizing solution), recomputed by the runner", st, None, None, f"eig = {ev}"))
    return out


def rule_care(case, env, manifest, req=None, expected=None):
    return _are_rule(case, env, manifest, req, expected, False)


def rule_dare(case, env, manifest, req=None, expected=None):
    return _are_rule(case, env, manifest, req, expected, True)


# ---------------------------------------------------------------- control.design.dlqr (v0.4.34, parity.yaml: T2)
def rule_dlqr(case, env, manifest, req=None, expected=None):
    """Same DARE invariants as control.math.dare (S = X, closed_loop_poles = L, N = S); tolerance scaled by the
    reference solution's condition number, computed by the runner when the golden file has no cond_S (CF-6)."""
    return _are_rule(case, env, manifest, req, expected, True, names=("S", "closed_loop_poles", "N"))


# ---------------------------------------------------------------- control.design.kalman (v0.4.31, parity.yaml: T2)
def rule_kalman(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    disc = req.get("type", "continuous") == "discrete"
    L, P, E = arr(r["L"]), arr(r["P"]), arr(r["poles"]).ravel()
    c = max(1.0, num(e["cond_P"]) / 1e2)
    pairs = match(E, arr(e["poles"]).ravel())
    pe = max((abs(g - w) / max(1.0, abs(w)) for w, g in pairs), default=0.0) if pairs is not None else np.inf
    out = [check("P: rel_fro ≤ 1e-10·max(1, cond_P/100)", rel_fro(P, arr(e["P"])), 1e-10 * c),
           check("L: rel_fro ≤ 1e-9·max(1, cond_P/100)", rel_fro(L, arr(e["L"])), 1e-9 * c),
           check("poles: matched set, |Δ|/max(1,|p|) ≤ 1e-8·max(1, cond_P/100)  [V-5]", pe, 1e-8 * c)]
    out.append(("type echoed", r.get("type") == ("discrete" if disc else "continuous"), None, None, f"type = {r.get('type')}"))
    if disc:
        if r.get("M") is None or r.get("Z") is None:
            out.append(fail("M, Z present for type = discrete", "M or Z is null"))
        else:
            out.append(check("M: rel_fro ≤ 1e-9·max(1, cond_P/100)", rel_fro(arr(r["M"]), arr(e["M"])), 1e-9 * c))
            out.append(check("Z: rel_fro ≤ 1e-9·max(1, cond_P/100)", rel_fro(arr(r["Z"]), arr(e["Z"])), 1e-9 * c))
    else:
        out.append(("M, Z null for type = continuous", r.get("M") is None and r.get("Z") is None, None, None, ""))
    A, C, Qn, Rn = (arr(req[k]) for k in ("A", "C", "Qn", "Rn"))
    n, p = A.shape[0], C.shape[0]
    G = arr(req["G"]) if req.get("G") is not None else np.eye(n)
    Nn = arr(req["Nn"]) if req.get("Nn") is not None else np.zeros((G.shape[1], p))
    if P.shape == A.shape and L.shape == (n, p):
        Qd = G @ Qn @ G.T; Nd = G @ Nn
        if disc:
            Sg = C @ P @ C.T + Rn; rhs = A @ P @ C.T + Nd
            res = A @ P @ A.T - P - L @ Sg @ L.T + Qd                     # = dual DARE residual when L Sg = APCᵀ + GNn
            den = _n2(A) ** 2 * _n2(P) + _n2(P) + _n2(L) ** 2 * _n2(Sg) + _n2(Qd)
        else:
            Sg = Rn; rhs = P @ C.T + Nd
            res = A @ P + P @ A.T - L @ Rn @ L.T + Qd
            den = 2 * _n2(A) * _n2(P) + _n2(L) ** 2 * _n2(Rn) + _n2(Qd)
        out.append(check("filter Riccati residual, recomputed by the runner from P, L and the request: ‖·‖₂ / (term sizes) ≤ 1e-12", _n2(res) / max(den, 1e-300), 1e-12))
        out += e11b_checks(env, manifest, _n2(res) / max(den, 1e-300))
        out.append(check("L consistent with P: ‖L·Σ − rhs‖ / (‖L‖‖Σ‖ + ‖rhs‖) ≤ 1e-12 (Σ = Rn or CPCᵀ + Rn)", _n2(L @ Sg - rhs) / max(_n2(L) * _n2(Sg) + _n2(rhs), 1e-300), 1e-12))
        ev = np.linalg.eigvals(A - L @ C)
        st = bool(np.all(np.abs(ev) < 1)) if disc else bool(np.all(ev.real < 0))
        out.append(("A − LC is stable, recomputed by the runner", st, None, None, f"eig = {ev}"))
        if disc and r.get("M") is not None and r.get("Z") is not None:
            Mm, Z = arr(r["M"]), arr(r["Z"])
            out.append(check("M consistent with P: ‖M(CPCᵀ + Rn) − PCᵀ‖ / (‖M‖‖CPCᵀ+Rn‖ + ‖PCᵀ‖) ≤ 1e-12", _n2(Mm @ Sg - P @ C.T) / max(_n2(Mm) * _n2(Sg) + _n2(P @ C.T), 1e-300), 1e-12))
            out.append(check("Z = P − M·C·P: ‖·‖ / ‖P‖ ≤ 1e-12", _n2(Z - (P - Mm @ C @ P)) / max(_n2(P), 1e-300), 1e-12))
    return out


# ---------------------------------------------------------------- control.lti.c2d (parity.yaml: T2·kappa)
def _c2d_kappa(req):
    """kappa from the reference request (parity.yaml): cond(I − αA) for tustin, e^{‖A‖₁·ts} for zoh/foh.
    A is the request's state matrix, or the controllable companion form of a tf denominator."""
    s = req["system"]
    if s["kind"] == "ss":
        A = arr(s["A"])
    elif s["kind"] == "tf":
        den = np.array(s["den"], dtype=float); den = den / den[0]
        n = len(den) - 1
        A = np.zeros((n, n))
        if n:
            A[0, :] = -den[1:]; A[1:, :-1] += np.eye(n - 1)
    else:
        p = arr(s["p"]).ravel()
        A = np.diag(p) if p.size else np.zeros((0, 0))
    ts = num(req["ts"]) if "ts" in req else num(req.get("sample_time"))
    method = req.get("method", "zoh")
    if A.size == 0:
        return 1.0
    if method in ("tustin", "bilinear"):
        alpha = ts / 2
        pw = req.get("prewarp_frequency")
        if pw is not None:
            wp_ = num(pw["value"] if isinstance(pw, dict) else pw)
            alpha = np.tan(wp_ * ts / 2) / wp_
        return max(1.0, float(np.linalg.cond(np.eye(A.shape[0]) - alpha * A)))
    return max(1.0, float(np.exp(np.linalg.norm(A, 1) * ts)))


def _tf_eval(num_, den_, z):
    return np.polyval(num_, z) / np.polyval(den_, z)


def _ss_eval(A, B, C, D, z):
    n = A.shape[0]
    return np.array([C @ np.linalg.solve(zz * np.eye(n) - A, B) + D if n else D for zz in z])


def _eval_points(poles, ts):
    """Runner-chosen points on the unit circle (z = e^{jθ}), at least 1e-3 away from every reference pole."""
    th = np.array([0.0, 0.05, 0.3, 0.9, 1.7, 2.6, np.pi])
    pts = np.exp(1j * th)
    if poles.size:
        pts = np.array([z for z in pts if np.min(np.abs(z - poles)) > 1e-3])
    return pts


def rule_c2d(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    g = r["system"]
    k = _c2d_kappa(req)
    base = 1e-10 * k
    out = []
    if "A" in e:                                                            # state-space result: compare invariants
        if g.get("kind") != "ss":
            return [fail("system.kind is ss, as for the reference", f"got {g.get('kind')}")]
        eA, eB, eC, eD = (arr(e[x]) for x in "ABCD")
        gA, gB, gC, gD = (arr(g[x]) for x in "ABCD")
        if gB.shape[1:] != eB.shape[1:] or gC.shape[:1] != eC.shape[:1] or gD.shape != eD.shape:
            return [fail("transfer-function values at runner-chosen z (realization-independent, V-5)", "input/output dimensions differ from the reference")]
        wpol = np.linalg.eigvals(eA) if eA.size else np.array([])
        z = _eval_points(wpol, None)
        He, Hg = _ss_eval(eA, eB, eC, eD, z), _ss_eval(gA, gB, gC, gD, z)
        # relative to the size of H, and scaled by how close the points come to the reference poles
        kz = max(1.0, float(np.max([np.linalg.cond(zz * np.eye(eA.shape[0]) - eA) for zz in z]))) if eA.size else 1.0
        out.append(check("transfer-function values at runner-chosen z on the unit circle: rel_fro ≤ 1e-10·κ·max cond(zI − A_ref)  [V-5]", rel_fro(Hg, He), base * kz))
        out.append(roots_check("discrete poles eig(A): matched set ≤ 1e-10·κ·max(1, κ_root)  [V-5]", np.linalg.eigvals(gA) if gA.size else np.array([]), wpol, base))
        out.append(check("D (feedthrough is realization-independent): rel_fro ≤ 1e-10·κ", rel_fro(gD, eD) if np.linalg.norm(eD) else float(np.linalg.norm(gD)), base))
    else:                                                                   # transfer function: coefficients, scale-normalised
        if g.get("kind") != "tf":
            return [fail("system.kind is tf, as for the reference", f"got {g.get('kind')}")]
        en, ed = np.array(e["num"], dtype=float), np.array(e["den"], dtype=float)
        gn, gd = np.array(g["num"], dtype=float), np.array(g["den"], dtype=float)
        if gd.size == 0 or gd[0] == 0:
            return [fail("tf coefficients", "denominator leading coefficient is zero")]
        en, ed, gn, gd = en / ed[0], ed / ed[0], gn / gd[0], gd / gd[0]  # num/den are defined only up to a common factor
        m = max(len(gn), len(en)); gn, en = np.pad(gn, (m - len(gn), 0)), np.pad(en, (m - len(en), 0))
        m = max(len(gd), len(ed)); gd, ed = np.pad(gd, (m - len(gd), 0)), np.pad(ed, (m - len(ed), 0))
        lam = np.roots(ed)
        l1 = np.sum(np.abs(ed))
        sc = max(1.0, float(np.prod(1 + np.abs(lam)) / l1))
        tol = base * sc
        out.append(check("tf numerator (den monic): ‖Δ‖₁/max(‖ref‖₁,‖den‖₁) ≤ 1e-10·κ·max(1, Π(1+|λ|)/‖den‖₁)",
                         np.sum(np.abs(gn - en)) / max(np.sum(np.abs(en)), l1), tol))
        out.append(check("tf denominator (monic): ‖Δ‖₁/‖den‖₁ ≤ 1e-10·κ·max(1, Π(1+|λ|)/‖den‖₁)", np.sum(np.abs(gd - ed)) / l1, tol))
    ts_ok = num(g.get("ts")) == num(req["ts"]) if "ts" in req else True
    out.append(("system.ts equals the requested sample time  [CF-6]", ts_ok, None, None, f"got {g.get('ts')}, requested {req.get('ts')}"))
    return out


# ---------------------------------------------------------------- control.lti.lsim (parity.yaml: T2)
def rule_lsim(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    if r.get("y") is None or r.get("t") is None:
        return [fail("y: shape [ny, nt]", "y or t is null (the reference returns all samples)")]
    gy, wy = arr(r["y"]), np.array(e["y"], dtype=float)
    gt, wt = arr(r["t"]).ravel(), np.array(e["t"], dtype=float)
    shape = tuple(e["shape"])
    if gy.shape != shape or gt.shape != wt.shape:
        return [fail("y: shape [ny, nt]", f"got y {gy.shape}, t {gt.shape}; reference {shape}, t {wt.shape}")]
    out = [check("y: max|Δ| / max(1, max|y_ref|) ≤ 1e-10", float(np.max(np.abs(gy.ravel() - wy))) / max(1.0, float(np.max(np.abs(wy)))), 1e-10),
           check("t: |Δ| ≤ 1e-12 s", float(np.max(np.abs(gt - wt))), 1e-12),
           ("n_grid_points equals the reference  [CF-6]", r.get("n_grid_points") == e["n_grid_points"], None, None, f"got {r.get('n_grid_points')}, reference {e['n_grid_points']}"),
           ("interpolation equals the reference (foh / zoh / none)  [CF-6]", r.get("interpolation") == e["interpolation"], None, None, f"got {r.get('interpolation')}, reference {e['interpolation']}")]
    if "x" in e:
        if r.get("x") is None:
            out.append(fail("x: states [n, nt] (return_states)", "x is null"))
        else:
            gx, wx = arr(r["x"]), np.array(e["x"], dtype=float)
            if gx.shape != tuple(e["x_shape"]):
                out.append(fail("x: states [n, nt] (return_states)", f"shape {gx.shape} != {tuple(e['x_shape'])}"))
            else:
                out.append(check("x: max|Δ| / max(1, max|x_ref|) ≤ 1e-10 (coordinates of the given ss)", float(np.max(np.abs(gx.ravel() - wx))) / max(1.0, float(np.max(np.abs(wx)))), 1e-10))
    return out


# ---------------------------------------------------------------- control.design.pidtune (parity.yaml: T2)
def _eval_lti(sysd, s):
    """SISO transfer value of an AEOI LtiSystem JSON at complex s (tf, zpk or ss)."""
    k = sysd["kind"]
    if k == "tf":
        num = np.array(sysd["num"], dtype=float).ravel() if not isinstance(sysd["num"][0], list) else np.array(sysd["num"][0][0], dtype=float)
        den = np.array(sysd["den"], dtype=float).ravel() if not isinstance(sysd["den"][0], list) else np.array(sysd["den"][0][0], dtype=float)
        return np.polyval(num, s) / np.polyval(den, s)
    if k == "zpk":
        z, p = arr(sysd["z"]).ravel().astype(complex), arr(sysd["p"]).ravel().astype(complex)
        return num(sysd["k"]) * np.prod(s - z) / np.prod(s - p)
    A, B, C, D = (arr(sysd[x]) for x in "ABCD")
    n = A.shape[0]
    return complex((C @ np.linalg.solve(s * np.eye(n) - A, B) + D)[0, 0]) if n else complex(D[0, 0])


def rule_pidtune(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    eg = max(abs(num(r["gains"][k]) - e["gains"][k]) / max(1.0, abs(e["gains"][k])) for k in ("Kp", "Ki", "Kd", "Tf"))
    a = e["achieved"]
    ea = max(abs(num(r["achieved"][k]) - a[k]) / max(1.0, abs(a[k])) for k in ("phase_margin_deg", "gain_crossover_rad_s"))
    out = [check("gains Kp, Ki, Kd, Tf: |Δ| / max(1, |ref|) ≤ 1e-10", eg, 1e-10),
           check("achieved phase_margin_deg, gain_crossover_rad_s: |Δ| / max(1, |ref|) ≤ 1e-6", ea, 1e-6),
           ("achieved.closed_loop_stable equals the reference  [CF-6]", r["achieved"].get("closed_loop_stable") is a["closed_loop_stable"], None, None, f"got {r['achieved'].get('closed_loop_stable')}"),
           ("type echoes the request", r.get("type") == req["type"], None, None, f"got {r.get('type')}")]
    # independent of the reference: L(jωc) from the request's plant and the RETURNED controller (CF-8)
    wc, pm = num(req["wc_rad_s"]), num(req.get("phase_margin_deg", 60.0))
    L = _eval_lti(req["plant"], 1j * wc) * _eval_lti(r["controller"], 1j * wc)
    dph = abs((np.degrees(np.angle(L)) - (pm - 180.0) + 180.0) % 360.0 - 180.0)
    out.append(check("|L(jωc)| = 1, recomputed by the runner from the returned controller: ||L| − 1| ≤ 1e-9", abs(abs(L) - 1.0), 1e-9))
    out.append(check("∠L(jωc) = PM − 180°, recomputed by the runner: |Δ| ≤ 1e-7 deg", dph, 1e-7))
    if req["type"] == "PID":
        st = r["gains_standard"]
        alpha = num(req.get("ti_td_ratio", 4.0))
        out.append(check("gains_standard.Ti = ti_td_ratio · Td (PT-4)", abs(num(st["Ti"]) - alpha * num(st["Td"])) / max(1.0, abs(num(st["Ti"]))), 1e-12))
    return out


# ---------------------------------------------------------------- control.lti.convert (profile 10.4 CV-7, CV-8)
def _poly_rows(x):
    """tf num/den: a flat list (SISO) or [ny][nu] nested lists (MIMO) -> [ny][nu] list of 1-D arrays."""
    if x and isinstance(x[0], list):
        return [[np.array(c, dtype=float) for c in row] for row in x]
    return [[np.array(x, dtype=float)]]


def _lti_any(sysd, kind=None):
    """Normalise an LtiSystem JSON (or a golden `expected` dict without `kind`) to (kind, data)."""
    kind = kind or sysd.get("kind") or ("ss" if "A" in sysd else "zpk" if "z" in sysd else "tf")
    if kind == "tf":
        return kind, (_poly_rows(sysd["num"]), _poly_rows(sysd["den"]))
    if kind == "zpk":
        return kind, (arr(sysd["z"]).ravel().astype(complex) if len(sysd["z"]) else np.array([], dtype=complex),
                      arr(sysd["p"]).ravel().astype(complex) if len(sysd["p"]) else np.array([], dtype=complex), num(sysd["k"]))
    A, B, C, D = (arr(sysd[x]) for x in "ABCD")
    n = int(np.sqrt(A.size)) if A.size else 0
    D = D.reshape(D.shape if D.ndim == 2 else (1, 1))
    return kind, (A.reshape(n, n), B.reshape(n, D.shape[1]), C.reshape(D.shape[0], n), D)


def _lti_poles(k, d):
    if k == "tf":
        return np.concatenate([np.roots(den) for row in d[1] for den in row] or [np.array([])])
    if k == "zpk":
        return d[1]
    return np.linalg.eigvals(d[0]) if d[0].size else np.array([])


def _lti_eval(k, d, s):
    if k == "tf":
        return np.array([[np.polyval(nu_, s) / np.polyval(de, s) for nu_, de in zip(nr, dr)] for nr, dr in zip(*d)])
    if k == "zpk":
        return np.array([[d[2] * np.prod(s - d[0]) / np.prod(s - d[1])]])
    A, B, C, D = d
    n = A.shape[0]
    return (C @ np.linalg.solve(s * np.eye(n) - A, B) + D) if n else D.astype(complex)


def _convert_points(poles, ts):
    """CV-7: nine test points, skipping those within 1e-6·max(1,|s|) of an input pole."""
    S = 1.0 if ts > 0 else max([1.0] + [abs(p) for p in poles])
    pts = []
    for k in range(9):
        x = -2.0 + k / 2.0
        s = np.exp(1j * min(10.0 ** x, 3.0)) if ts > 0 else 1j * (10.0 ** x) * S
        if not any(abs(s - p) < 1e-6 * max(1.0, abs(s)) for p in poles):
            pts.append(s)
    return pts


def _discrepancy(k_in, d_in, k_out, d_out, pts):
    worst = 0.0
    for s in pts:
        ga, gb = _lti_eval(k_in, d_in, s), _lti_eval(k_out, d_out, s)
        if ga.shape != gb.shape:
            return float("inf")
        worst = max(worst, float(np.max(np.abs(ga - gb))) / max(float(np.max(np.abs(ga))), 1e-300))
    return worst


_CV2 = {("tf", "ss", False): "controllable_canonical", ("tf", "ss", True): "block_diagonal_controllable_canonical",
        ("zpk", "ss", False): "controllable_canonical", ("ss", "tf", False): "ss2tf_characteristic_polynomial",
        ("ss", "tf", True): "ss2tf_characteristic_polynomial", ("zpk", "tf", False): "expanded_product",
        ("tf", "zpk", False): "polynomial_roots", ("ss", "zpk", False): "invariant_zeros_eigenvalues_markov_gain"}


def rule_convert(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    g, to = r["system"], req["to"]
    k_in, d_in = _lti_any(req["system"])
    ts = num(req["system"].get("ts", 0.0))
    if g.get("kind") != to:
        return [fail("response of the returned system vs the input, at the CV-7 test points  [CV-8]", f"system.kind {g.get('kind')} != to = {to}")]
    k_out, d_out = _lti_any(g)
    k_ref, d_ref = _lti_any(e, to)
    pts = _convert_points(_lti_poles(k_in, d_in), ts)
    dr = _discrepancy(k_in, d_in, k_ref, d_ref, pts)
    di = _discrepancy(k_in, d_in, k_out, d_out, pts)
    tol = max(1e-8, 10.0 * dr)
    out = [check("response of the returned system vs the INPUT system at the CV-7 test points (recomputed by the runner): "
                 "max|ΔG|/max|G| ≤ max(1e-8, 10·d_ref), d_ref = same measure for the reference system  [CV-8]", di, tol)]
    ny, nu = (len(d_in[0]), len(d_in[0][0])) if k_in == "tf" else (1, 1) if k_in == "zpk" else d_in[3].shape
    want = "identity" if k_in == to else _CV2.get((k_in, to, ny * nu > 1))
    out.append(("realization as fixed by CV-2", r.get("realization") == want, None, None, f"got {r.get('realization')}, CV-2 gives {want}"))
    out.append(("system.ts equals the input's ts  [CV-8]", num(g.get("ts")) == ts, None, None, f"got {g.get('ts')}, input {ts}"))
    if to == "ss":
        n_out, n_ref = d_out[0].shape[0], d_ref[0].shape[0]
        out.append(("state count equals the reference realization's  [CV-2, CV-8]", n_out == n_ref, None, None, f"got {n_out}, reference {n_ref}"))
    return out


# ---------------------------------------------------------------- control.lti.nyquist (profile 10.54, parity.yaml: T3)
_NQ_COUNTS = ("encirclements", "open_loop_unstable_poles", "closed_loop_unstable_poles", "boundary_poles", "closed_loop_stable")


def _siso_tf_of(sysd):
    """(num, den) highest degree first for a SISO tf / zpk request, None otherwise (ss is left to the reference)."""
    if sysd["kind"] == "tf":
        n, d = sysd["num"], sysd["den"]
        if isinstance(n[0], list):
            if len(n) != 1 or len(n[0]) != 1:
                return None
            n, d = n[0][0], d[0][0]
        return np.array(n, dtype=float), np.array(d, dtype=float)
    if sysd["kind"] == "zpk":
        z, p = arr(sysd["z"]).ravel().astype(complex) if len(sysd["z"]) else np.array([], complex), arr(sysd["p"]).ravel().astype(complex)
        return num(sysd["k"]) * np.atleast_1d(np.real(np.poly(z))), np.atleast_1d(np.real(np.poly(p)))
    return None


def _outside(roots, disc):
    """(count strictly outside, ambiguous): ambiguous when a root lies in (1e-10, 1e-6] of the boundary, where a
    runner-side count from numpy roots is not decisive."""
    n, amb = 0, False
    for r in np.ravel(roots):
        d = (abs(r) - 1.0) if disc else r.real
        a = abs(d) / (1.0 if disc else max(1.0, abs(r)))
        if a <= 1e-10:
            continue
        amb |= a <= 1e-6
        n += d > 0
    return n, amb


def rule_nyquist(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    gre, gim, gw = arr(r["real"]), arr(r["imag"]), arr(r["w"]).ravel()
    ww = np.array(e["w"], dtype=float); shape = tuple(e["shape"])
    if gre.shape != shape or gim.shape != shape or gw.shape != ww.shape:
        return [fail("real/imag: shape [ny, nu, nw]", f"got real {gre.shape}, imag {gim.shape}, w {gw.shape}; reference {shape}, w {ww.shape}")]
    k = _bode_kappa(req, ww)                                               # runner-side κ(ω) from the request (CF-6)
    g = (gre + 1j * gim).reshape(-1, shape[-1]); h = (np.array(e["real"]) + 1j * np.array(e["imag"])).reshape(-1, shape[-1])
    ep = np.abs(g - h) / np.maximum(np.abs(h), np.finfo(float).tiny) / k
    out = [check("points: |ΔH|/|H| ≤ 1e-10·κ(ω), κ = 1 + |s|/min_p|s − p| recomputed by the runner", float(np.max(ep)) if ep.size else 0.0, 1e-10),
           check("w: relative ≤ 1e-14 (rad/s)", float(np.max(np.abs(gw - ww) / np.abs(ww))) if ww.size else 0.0, 1e-14)]
    for f_ in _NQ_COUNTS:
        out.append((f"{f_} equals the reference (null exactly where the reference is null: NQ-4 critical, NQ-6 MIMO)  [CF-6]",
                    r.get(f_) == e[f_] and type(r.get(f_)) is type(e[f_]), None, None, f"got {r.get(f_)!r}, reference {e[f_]!r}"))
    if e["encirclements"] is not None:
        n_, z_, p_ = r.get("encirclements"), r.get("closed_loop_unstable_poles"), r.get("open_loop_unstable_poles")
        ok = all(isinstance(x, int) for x in (n_, z_, p_)) and n_ == z_ - p_
        out.append(("N = Z − P (clockwise encirclements of −1; NQ-3)", ok, None, None, f"N={n_}, Z={z_}, P={p_}"))
        # independent of the reference (CF-8): P and Z from numpy roots of the request's den and num + den
        nd = _siso_tf_of(req["system"])
        if nd is not None:
            disc = num(req["system"].get("ts", 0)) > 0
            n0, d0 = nd
            L = max(len(n0), len(d0)); cl = np.pad(n0, (L - len(n0), 0)) + np.pad(d0, (L - len(d0), 0))
            P, a1 = _outside(np.roots(d0), disc); Z, a2 = _outside(np.roots(cl), disc)
            if not (a1 or a2):
                out.append(("P and Z recomputed by the runner from the request (numpy roots)  [CF-8]", (p_, z_) == (P, Z), None, None, f"got P={p_}, Z={z_}; runner P={P}, Z={Z}"))
    return out


# ---------------------------------------------------------------- control.lti.dcgain (profile 10.55, parity.yaml: T2)
def rule_dcgain(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    g, w = arr(r["dcgain"]), np.array([num(x) for x in e["dcgain"]], dtype=float).reshape(e["shape"])
    name = "dcgain: |Δ| ≤ max(1e-12·|ref|, 1e-14); \"Inf\" / \"-Inf\" / \"NaN\" exactly equal (R-2, D-2)"
    if g.shape != w.shape:
        return [fail(name, f"shape {g.shape} != {w.shape}")]
    worst, bad = 0.0, []
    for a, b in zip(g.ravel(), w.ravel()):
        if np.isfinite(b):
            worst = max(worst, abs(a - b) / max(1e-12 * abs(b), 1e-14) * 1e-12) if np.isfinite(a) else float("inf")
        elif not ((np.isnan(a) and np.isnan(b)) or a == b):
            bad.append((a, b))
    out = [fail(name, f"non-finite entries disagree: {bad}") if bad else check(name, worst, 1e-12)]
    ts = num(req["system"].get("ts", 0))
    out.append(("evaluated_at = 0 (continuous) or 1 (discrete)  [D-2]", scalar(r["evaluated_at"]) == (1.0 if ts > 0 else 0.0), None, None, f"got {r['evaluated_at']}"))
    # independent of the reference (CF-8): SISO tf / zpk with den(s0) ≠ 0 is G(s0) = num(s0)/den(s0)
    nd = _siso_tf_of(req["system"])
    if nd is not None and g.size == 1:
        s0 = 1.0 if ts > 0 else 0.0
        n0, d0 = nd
        dv, nv = np.polyval(d0, s0), np.polyval(n0, s0)
        kap = (np.sum(np.abs(d0)) / abs(dv) + np.sum(np.abs(n0)) / max(abs(nv), np.finfo(float).tiny)) if dv != 0 else 0.0
        if dv != 0 and abs(dv) > 1e-8 * np.sum(np.abs(d0)) and np.isfinite(g.ravel()[0]):
            want = nv / dv
            out.append(check("dcgain = num(s0)/den(s0) recomputed by the runner (den(s0) ≠ 0): |Δ|/max(|G|, 1e-300) ≤ 1e-13·κ  [CF-8]",
                             abs(g.ravel()[0] - want) / max(abs(want), 1e-300) / max(1.0, kap) if want != 0 else abs(g.ravel()[0]), 1e-13))
    return out


# ---------------------------------------------------------------- control.lti.balreal (profile 10.90, parity.yaml: T2)
def _bal_stable(eig, disc):
    return (np.abs(eig) < 1.0) if disc else (eig.real < 0.0)


def _bal_lyap(A, Q, disc):
    if disc:
        return sla.solve_discrete_lyapunov(A, Q)
    return sla.solve_continuous_lyapunov(A, -Q)


def rule_balreal(case, env, manifest, req=None, expected=None):
    req = req or case["request"]
    e = expected or case["expected"]
    r = env["result"]
    out = []
    sysd = r.get("system")
    if not isinstance(sysd, dict) or sysd.get("kind") != "ss":
        return [fail("output system is ss  [BL-1]", "system kind is not ss")]
    try:
        A_ref = arr(e["ss_ref"]["A"]); B_ref = arr(e["ss_ref"]["B"])
        C_ref = arr(e["ss_ref"]["C"]); D_ref = arr(e["ss_ref"]["D"])
        A_b = arr(sysd["A"]); B_b = arr(sysd["B"]); C_b = arr(sysd["C"]); D_b = arr(sysd["D"])
        TL = arr(r["TL"]); TR = arr(r["TR"]); g = arr(r["g"])
    except Exception as ex:
        return [fail("output arrays decode  [BL-1]", str(ex))]
    n = A_ref.shape[0]
    ts = num(req["system"].get("ts", 0))
    disc = ts > 0.0
    out.append(("output system is ss with the same ts and state dimension  [BL-1]",
                sysd.get("kind") == "ss" and num(sysd.get("ts", 0)) == ts
                and A_b.shape == A_ref.shape == (n, n) and B_b.shape == B_ref.shape
                and C_b.shape == C_ref.shape and D_b.shape == D_ref.shape,
                None, None, f"A_b={A_b.shape}, A_ref={A_ref.shape}, ts={sysd.get('ts')}/{ts}"))
    eig_ref = np.linalg.eigvals(A_ref) if n else np.array([])
    ns = int(np.sum(_bal_stable(eig_ref, disc))) if n else 0
    if "stable_count" in e and int(e["stable_count"]) != ns:
        out.append(fail("stable_count matches the request's eigenvalues  [BL-3]",
                        f"expected {e['stable_count']}, runner {ns}"))
    g_ref = np.array([num(x) for x in e["g_ref"]], dtype=float)
    if g.shape != g_ref.shape or g.shape != (n,):
        out.append(fail("g vs golden reference: shape  [BL-3]", f"got {g.shape}, reference {g_ref.shape}"))
    else:
        g_name = "g vs golden reference: finite values, descending order, Inf for unstable modes  [BL-3]"
        finite = np.isfinite(g_ref)
        bad = (np.any(np.isnan(g)) or np.any(g == -np.inf)
               or not np.all(np.isfinite(g[finite])) or not np.all(g[finite] > 0)
               or not np.all(np.isposinf(g[~finite])))
        if bad:
            out.append(fail(g_name, f"got {g_ref.tolist()[:4]}... shape {g.shape}"))
        else:
            if np.any(finite):
                gmax, gmin = float(np.max(g[finite])), float(np.min(g[finite]))
                if not (gmax > 0 and gmin > 0):
                    out.append(fail(g_name, f"gmax={gmax}, gmin={gmin}"))
                else:
                    err = float(np.max(np.abs(g[finite] - g_ref[finite]) / np.maximum(1.0, np.abs(g_ref[finite]))))
                    tol = 1e-10 * max(1.0, gmax / gmin)
                    out.append(check(g_name, err, tol))
            else:
                out.append((g_name, True, 0.0, 0.0, ""))
    # similarity and inverse transformation
    if TL.shape != (n, n) or TR.shape != (n, n):
        out.append(fail("TL·TR = I  [BL-2]", f"TL {TL.shape}, TR {TR.shape}, n={n}"))
    else:
        err = float(np.linalg.norm(TL @ TR - np.eye(n)) / max(np.linalg.norm(TL) * np.linalg.norm(TR), 1.0))
        out.append(check("TL·TR = I  [BL-2]", err, 1e-8))
    if TL.shape == (n, n) and TR.shape == (n, n):
        try:
            terms = [rel_fro(A_b, TL @ A_ref @ TR), rel_fro(B_b, TL @ B_ref),
                     rel_fro(C_b, C_ref @ TR), rel_fro(D_b, D_ref)]
            err = float(max(terms))
        except Exception as ex:
            err = float("inf")
            terms = [str(ex)]
        out.append(check("similarity: A_b = TL·A·TR, B_b = TL·B, C_b = C·TR, D_b = D  [BL-2]", err, 1e-8))
    else:
        out.append(fail("similarity: A_b = TL·A·TR, B_b = TL·B, C_b = C·TR, D_b = D  [BL-2]", "TL/TR shape"))
    if ns > 0 and ns < n:
        cross = max(float(np.linalg.norm(A_b[:ns, ns:])), float(np.linalg.norm(A_b[ns:, :ns])))
        c_err = cross / max(float(np.linalg.norm(A_b)), 1.0)
    else:
        c_err = 0.0
    out.append(check("block structure: stable block first, cross blocks zero  [BL-2]", c_err, 1e-8))
    if ns > 0 and g.shape == g_ref.shape and np.all(np.isfinite(g[:ns])):
        try:
            Wc = _bal_lyap(A_b[:ns, :ns], B_b[:ns, :] @ B_b[:ns, :].T, disc)
            Wo = _bal_lyap(A_b[:ns, :ns].T, C_b[:, :ns].T @ C_b[:, :ns], disc)
            Wc, Wo = (Wc + Wc.T) / 2, (Wo + Wo.T) / 2
            dg = np.diag(g[:ns])
            b_err = float(max(np.linalg.norm(Wc - dg), np.linalg.norm(Wo - dg)) / max(g[0], np.finfo(float).tiny))
            out.append(check("balanced stable Gramians = diag(g)  [BL-3]", b_err, 1e-8))
        except Exception as ex:
            out.append(fail("balanced stable Gramians = diag(g)  [BL-3]", str(ex)))
    else:
        out.append(("balanced stable Gramians = diag(g)  [BL-3]", True, 0.0, 1e-8, ""))
    eig_b = np.linalg.eigvals(A_b) if n else np.array([])
    s_ok = bool(np.all(_bal_stable(eig_b[:ns], disc))) and bool(np.all(~_bal_stable(eig_b[ns:], disc)))
    out.append(("stable / unstable eigenvalues match the g pattern  [BL-3]", s_ok, None, None,
                f"eigs={eig_b}"))
    ws = {w.get("code") for w in env.get("warnings", [])}
    if ns < n:
        out.append(("W.DOMAIN.UNSTABLE_SYSTEM for unstable / boundary modes  [BL-3]",
                    "W.DOMAIN.UNSTABLE_SYSTEM" in ws, None, None, f"warnings={sorted(ws)}"))
    if req["system"].get("kind") in ("tf", "zpk"):
        out.append(("W.DOMAIN.REALIZATION_DEPENDENT for tf/zpk input  [BL-2]",
                    "W.DOMAIN.REALIZATION_DEPENDENT" in ws, None, None, f"warnings={sorted(ws)}"))
    return out


# ---------------------------------------------------------------- control.lti.minreal (profile 10.91, parity.yaml: T2)
def _cpairs(v):
    if v is None or len(v) == 0:
        return np.array([], dtype=complex)
    a = np.array(v, dtype=float)
    if a.ndim == 1:
        return a.astype(complex)
    return a[:, 0] + 1j * a[:, 1]


def _minreal_ctrb(A, B):
    n = A.shape[0]
    if n == 0:
        return np.zeros((0, 0))
    blocks, blk = [], B.copy()
    for _ in range(n):
        blocks.append(blk)
        blk = A @ blk
    return np.hstack(blocks)


def _minreal_rank(M, tol):
    if M.size == 0:
        return 0
    s = np.linalg.svd(M, compute_uv=False)
    if s.size == 0 or s[0] == 0.0:
        return 0
    return int(np.sum(s > tol * s[0]))


def _minreal_cancel_count(z, p, tol):
    z, p = list(z), list(p)
    uz = [False] * len(z)
    up = [False] * len(p)
    n = 0
    for i, zi in enumerate(z):
        if uz[i]:
            continue
        best = None
        for j, pj in enumerate(p):
            if up[j]:
                continue
            d = abs(zi - pj)
            if d <= tol * max(1.0, abs(zi), abs(pj)) and (best is None or d < best[0]):
                best = (d, j)
        if best is not None:
            uz[i] = True
            up[best[1]] = True
            n += 1
    return n


def _staircase_dim(A, B, rtol):
    """Controllable dimension from the orthogonal staircase: SVD of B (threshold rtol·‖B‖_F), then of
    the sub-diagonal blocks of A (threshold rtol·‖A‖_F); independent implementation of MN-3."""
    A = np.array(A, float); B = np.array(B, float)
    n = A.shape[0]
    if n == 0:
        return 0
    na, nb = np.linalg.norm(A), np.linalg.norm(B)
    rc, first, prev = 0, True, (0, B.shape[1])
    while rc < n:
        blk = B[rc:, :] if first else A[rc:, prev[0]:prev[0] + prev[1]]
        if blk.size == 0:
            break
        U, sv, _ = np.linalg.svd(blk, full_matrices=True)
        r = int(np.sum(sv > rtol * (nb if first else na)))
        if r == 0:
            break
        T = np.eye(n)
        T[rc:, rc:] = U.T
        A = T @ A @ T.T
        B = T @ B
        prev = (rc, r)
        rc += r
        first = False
    return rc


def _minreal_out_minimal(g, tol):
    kind = g.get("kind")
    if kind == "ss":
        A, B, C, D = arr(g["A"]), arr(g["B"]), arr(g["C"]), arr(g["D"])
        n = A.shape[0]
        if n == 0:
            return True
        # v0.4.68: the orthogonal staircase (MATLAB ctrbf), independent of the scaling of A and B; the
        # Krylov-matrix rank declared A·1e8 of a minimal system reducible.
        return _staircase_dim(A, B, tol) == n and _staircase_dim(A.T, C.T, tol) == n
    k, d = _lti_any(g)
    if k == "tf":
        # all-zero numerator: minimal only when the denominator is constant
        allzero = all(np.all(np.abs(nu) == 0.0) for row in d[0] for nu in row)
        if allzero:
            return all(len(de) <= 1 for row in d[1] for de in row)
        zs, ps = [], []
        for row in d[0]:
            for nu in row:
                zs.extend(np.roots(nu).tolist() if len(nu) > 1 else [])
        for row in d[1]:
            for de in row:
                ps.extend(np.roots(de).tolist() if len(de) > 1 else [])
        return _minreal_cancel_count(zs, ps, tol) == 0
    z, p, kk = d
    if kk == 0.0:
        return len(p) == 0
    return _minreal_cancel_count(z, p, tol) == 0


def _ss_input_for_u(req, e):
    sysd = req["system"]
    if sysd.get("kind") == "ss":
        return arr(sysd["A"]), arr(sysd["B"]), arr(sysd["C"]), arr(sysd["D"])
    if "ss_ref" in e:
        s = e["ss_ref"]
        return arr(s["A"]), arr(s["B"]), arr(s["C"]), arr(s["D"])
    return None


def rule_minreal(case, env, manifest, req=None, expected=None):
    req = req or case["request"]
    e = expected or case["expected"]
    r = env["result"]
    out = []
    g = r.get("system")
    if not isinstance(g, dict):
        return [fail("output system present  [MN-1]", "result.system is not an object")]
    kind = e["kind"]
    tol = float(e["tolerance"])
    out.append(("output system kind preserves the input representation (MIMO tf -> ss)  [MN-1, MN-2]",
                g.get("kind") == kind, None, None, f"got {g.get('kind')}, reference {kind}"))
    out.append(("removed equals the reference count  [MN-1..MN-4]",
                r.get("removed") == e["removed"], None, None, f"got {r.get('removed')}, reference {e['removed']}"))
    got_tol = num(r.get("tolerance", -1.0))
    out.append(("tolerance echo  [MN-5]", abs(got_tol - tol) <= 1e-15 * max(1.0, tol), None, None, f"got {got_tol}, reference {tol}"))
    k_in, d_in = _lti_any(req["system"])
    k_out, d_out = _lti_any(g)
    ts = num(req["system"].get("ts", 0.0))
    poles_in = _lti_poles(k_in, d_in)
    if ts > 0:
        pts = _convert_points(poles_in, ts)
    else:
        # nine points on the imaginary axis spanning 1e-2…1e2 × max|p| (not floored at 1: v0.4.68, A·1e-8)
        S = max([abs(p) for p in poles_in] + [0.0]) or 1.0
        pts = [1j * (10.0 ** (-2.0 + k / 2.0)) * S for k in range(9)]
        pts = [x for x in pts if not any(abs(x - p) < 1e-6 * max(1.0, abs(x)) for p in poles_in)]
    di = _discrepancy(k_in, d_in, k_out, d_out, pts)
    out.append(check("response of the returned system vs the input at runner-chosen points: max|ΔG|/max|G| ≤ max(1e-8, 10·tol)  [MN-1..MN-4]",
                     di, max(1e-8, 10.0 * tol)))
    # minimality, recomputed by the runner
    out.append(("minimal realization: ss ctrb/obsv full SVD rank; tf/zpk no pair within tol  [MN-1..MN-4]",
                _minreal_out_minimal(g, tol), None, None, "returned system is still reducible under tol"))
    # poles / SISO reference
    if kind == "ss":
        gp = np.linalg.eigvals(arr(g["A"])) if arr(g["A"]).size else np.array([])
        wp = _cpairs(e.get("poles", []))
        out.append(roots_check("minimal poles: matched set, |Δ|/max(1,|r|) ≤ 1e-10·max(1,κ_root)  [MN-4]", gp, wp, 1e-10))
    else:
        ref = e.get("system_ref")
        if ref is not None:
            k_ref, d_ref = _lti_any(ref)
            rp = _lti_poles(k_ref, d_ref)
            out.append(roots_check("poles vs the reference minimal system: matched set  [MN-4]", _lti_poles(k_out, d_out), rp, 1e-10))
            dz = _discrepancy(k_ref, d_ref, k_out, d_out, pts)
            out.append(check("response vs the reference minimal system at runner-chosen points  [MN-4]",
                             dz, max(1e-8, 10.0 * tol)))
    # U: matrix for ss / MIMO tf, null for tf / zpk
    U = r.get("U")
    if e.get("u") == "null":
        out.append(("U is null for tf/zpk  [MN-3]", U is None, None, None, f"got {type(U).__name__}"))
    elif e.get("u") == "matrix":
        if U is None:
            out.append(fail("U is an orthogonal Kalman transformation for ss/MIMO tf  [MN-3]", "U is null"))
        else:
            try:
                Um = arr(U)
                n = Um.shape[0]
                orth = float(np.linalg.norm(Um.T @ Um - np.eye(n)))
                out.append(check("U orthogonal: ‖UᵀU − I‖_F ≤ 1e-8  [MN-3]", orth, 1e-8))
                ssin = _ss_input_for_u(req, e)
                if ssin is None:
                    out.append(fail("U·A·Uᵀ, U·B, C·Uᵀ match the returned minimal system  [MN-3]", "no input ss for U"))
                else:
                    Ai, Bi, Ci, Di = ssin
                    gA, gB, gC, gD = arr(g["A"]), arr(g["B"]), arr(g["C"]), arr(g["D"])
                    nout = gA.shape[0]
                    uau = Um @ Ai @ Um.T
                    ub = Um @ Bi
                    cu = Ci @ Um.T
                    err = max(
                        float(np.linalg.norm(uau[:nout, :nout] - gA)) / max(float(np.linalg.norm(Ai)), 1.0),
                        float(np.linalg.norm(ub[:nout, :] - gB)) / max(float(np.linalg.norm(Bi)), 1.0),
                        float(np.linalg.norm(cu[:, :nout] - gC)) / max(float(np.linalg.norm(Ci)), 1.0),
                        float(np.linalg.norm(gD - Di)) / max(float(np.linalg.norm(Di)), 1.0),
                    )
                    out.append(check("U·A·Uᵀ, U·B, C·Uᵀ match the returned minimal system (minimal block first)  [MN-3]", err, 1e-8))
            except Exception as ex:
                out.append(fail("U structural checks  [MN-3]", str(ex)))
    return out


# ---------------------------------------------------------------- control.analysis.rlocus (profile 10.93, parity.yaml: T2)
def _rlocus_poly(req):
    s = req["system"]
    k = s.get("kind")
    if k == "ss":
        A, B, C, D = (arr(s[x]) for x in "ABCD")
        num, den = sps.ss2tf(A, B, C, D)
        num, den = np.ravel(num), np.ravel(den)
    elif k == "tf":
        num, den = np.array(s["num"], dtype=float), np.array(s["den"], dtype=float)
    else:
        z = np.array([complex(a, b) for a, b in s["z"]], complex) if len(s["z"]) else np.array([], complex)
        p = np.array([complex(a, b) for a, b in s["p"]], complex) if len(s["p"]) else np.array([], complex)
        num = np.atleast_1d(np.real(np.poly(z)) * float(s["k"]))
        den = np.atleast_1d(np.real(np.poly(p))) if len(p) else np.array([1.0])
    while len(num) > 1 and num[0] == 0.0:
        num = num[1:]
    while len(den) > 1 and den[0] == 0.0:
        den = den[1:]
    return num, den


def _rlocus_residual(p, r):
    val = np.polyval(p, r)
    sc = np.polyval(np.abs(p), abs(r))
    return 0.0 if sc == 0.0 else abs(val) / sc


def rule_rlocus(case, env, manifest, req=None, expected=None):
    req = req or case["request"]
    e = expected or case["expected"]
    r = env["result"]
    out = []
    try:
        g = arr(r["gains"])
        R = arr(r["roots"])
    except Exception as ex:
        return [fail("gains / roots decode  [RL-1]", str(ex))]
    eg = np.array(e["gains"], dtype=float)
    n = int(e["closed_loop_poles"])
    m = len(eg)
    if g.shape != (m,):
        out.append(fail("gains: m values equal to the reference  [RL-2]", f"shape {g.shape}, reference {(m,)}"))
    else:
        out.append(check("gains: m values equal to the reference  [RL-2]",
                         float(np.max(np.abs(g - eg))) / max(1.0, float(np.max(np.abs(eg)))), 1e-12))
    out.append(("roots shape [n, m] = [closed-loop poles, gains]  [RL-1]", R.shape == (n, m), None, None, f"got {R.shape}, reference {(n, m)}"))
    if R.shape != (n, m):
        return out
    num, den = _rlocus_poly(req)
    num_pad = np.zeros(n + 1)
    if len(num) > n + 1:
        return out + [fail("characteristic polynomial  [RL-2]", "num degree > den degree")]
    num_pad[n + 1 - len(num):] = num
    finite = bool(np.all(np.isfinite(R)) and np.all(np.isfinite(g)))
    out.append(("all roots and gains finite  [RL-5]", finite, None, None, "non-finite entry"))
    worst_res = 0.0
    worst_shape = 0.0
    bad_sort = None
    for j in range(m):
        col = R[:, j]
        if not np.all(np.isfinite(col)):
            continue
        p = den + g[j] * num_pad
        for z in col:
            worst_res = max(worst_res, float(_rlocus_residual(p, z)))
        ref = np.array([complex(a, b) for a, b in e["roots"][j]], dtype=complex)
        got_sorted = sorted(col.tolist(), key=lambda z: (round(z.real, 12), round(z.imag, 12)))
        if any(abs(a - b) > 1e-12 * max(1.0, abs(b)) for a, b in zip(col, got_sorted)):
            bad_sort = j
        pairs = match(col, ref)
        if pairs is None:
            worst_shape = float("inf")
            break
        for rr, gg in pairs:
            worst_shape = max(worst_shape, abs(gg - rr) / max(1.0, abs(rr)) / max(1.0, kappa_root(np.real(np.poly(ref)), rr)))
    out.append(check("roots per gain: matched column sets, |Δ|/max(1,|r|)/κ ≤ 1e-10  [RL-2]", worst_shape, 1e-10))
    out.append(("each column sorted by (real, imag)  [RL-3]", bad_sort is None, None, None, f"column {bad_sort} is not sorted"))
    out.append(check("characteristic residual |p(r)|/Σ|p_i||r|^{n−i} ≤ 1e-8, p = den + k·num  [RL-4]", worst_res, 1e-8))
    return out


# ---------------------------------------------------------------- control.lti.d2c (profile 10.92, parity.yaml: T2)
def _d2c_map_poles(pc, method, ts, tw):
    if method == "tustin":
        return (1.0 + pc * (tw / 2.0)) / (1.0 - pc * (tw / 2.0))
    return np.exp(pc * ts)


def _d2c_match_err(a, b):
    if len(a) != len(b):
        return float("inf")
    if len(a) == 0:
        return 0.0
    worst = 0.0
    for x in a:
        d = min(abs(x - y) for y in b)
        worst = max(worst, d)
    return worst


def rule_d2c(case, env, manifest, req=None, expected=None):
    req = req or case["request"]
    e = expected or case["expected"]
    r = env["result"]
    out = []
    g = r.get("system")
    ref = e["system_ref"]
    if not isinstance(g, dict):
        return [fail("output system present  [D2-1]", "result.system is not an object")]
    out.append(("method matches the request  [D2-1]", r.get("method") == e.get("method"), None, None,
                f"got {r.get('method')}, reference {e.get('method')}"))
    tw_e = num(e["effective_ts_for_formula"])
    tw_g = num(r.get("effective_ts_for_formula", -1.0))
    out.append(("effective_ts_for_formula matches the reference  [D2-2]", abs(tw_g - tw_e) <= 1e-15 * max(1.0, abs(tw_e)), None, None,
                f"got {tw_g}, reference {tw_e}"))
    out.append(("returned continuous system has ts = 0  [D2-3]", num(g.get("ts", -1.0)) == 0.0, None, None, f"got {g.get('ts')}"))
    k_out, d_out = _lti_any(g)
    k_ref, d_ref = _lti_any(ref)
    out.append(("output kind matches the requested representation  [D2-3]", k_out == k_ref, None, None, f"got {k_out}, reference {k_ref}"))
    if k_out != k_ref:
        return out
    rp = _lti_poles(k_ref, d_ref)
    gp = _lti_poles(k_out, d_out)
    ts = num(req["system"].get("ts", 0.0))
    tw = tw_e
    if k_ref == "ss":
        A_r, B_r, C_r, D_r = (arr(ref[x]) for x in "ABCD")
        A_g, B_g, C_g, D_g = (arr(g[x]) for x in "ABCD")
        pts = _convert_points(rp, 0.0)
        He, Hg = _ss_eval(A_r, B_r, C_r, D_r, pts), _ss_eval(A_g, B_g, C_g, D_g, pts)
        kz = max(1.0, float(np.max([np.linalg.cond(zz * np.eye(A_r.shape[0]) - A_r) for zz in pts]))) if A_r.size else 1.0
        out.append(check("transfer-function values at runner-chosen continuous points: rel_fro ≤ 1e-10·κ  [D2-4]",
                         rel_fro(Hg, He), 1e-10 * kz))
        out.append(roots_check("continuous poles eig(A): matched set ≤ 1e-10·κ  [D2-4]", gp, rp, 1e-10))
        out.append(check("D (feedthrough is realization-independent): rel_fro ≤ 1e-10·κ  [D2-4]",
                         rel_fro(D_g, D_r) if np.linalg.norm(D_r) else float(np.linalg.norm(D_g)), 1e-10 * kz))
    else:
        pts = _convert_points(rp, 0.0)
        out.append(check("response vs the continuous reference at runner-chosen points: max|ΔG|/max|G| ≤ 1e-8  [D2-4]",
                         _discrepancy(k_ref, d_ref, k_out, d_out, pts), 1e-8))
        out.append(roots_check("continuous poles: matched set  [D2-4]", gp, rp, 1e-10))
        rz = _cpairs(ref.get("z", [])) if k_ref == "zpk" else np.array([], dtype=complex)
        if k_ref == "zpk":
            zh = _cpairs(g.get("z", []))
            out.append(roots_check("zeros: matched set  [D2-4]", zh, rz, 1e-10))
    # returned continuous poles must map to the request's discrete poles
    k_req, d_req = _lti_any(req["system"])
    p_req = _lti_poles(k_req, d_req)
    p_map = _d2c_map_poles(gp, req.get("method", "zoh"), ts, tw)
    err = _d2c_match_err(p_map, p_req)
    out.append(check("returned continuous poles map to the request's discrete poles (exp or bilinear)  [D2-5]",
                     err, 1e-8))
    return out


# ---------------------------------------------------------------- control.lti.nichols (profile 10.96, parity.yaml: T2)
def rule_nichols(case, env, manifest, req=None, expected=None):
    req = req or case["request"]; e = expected or case["expected"]; r = env["result"]
    out = []
    try:
        wg = arr(r["w"]["value"]).ravel(); mg = arr(r["magnitude_db"]["value"]).ravel(); pg = arr(r["phase_deg"]["value"]).ravel(); hg = arr(r["h"]).ravel()
    except Exception as ex:
        return [fail("w / magnitude_db / phase_deg / h decode", str(ex))]
    ww = np.array(e["w"], float); mw = np.array([num(x) for x in e["magnitude_db"]], float); pw = np.array([num(x) for x in e["phase_deg"]], float); hw = np.array([complex(a, b) for a, b in e["h"]])
    n = len(ww)
    if not (wg.size == mg.size == pg.size == hg.size == n):
        return [fail("w / magnitude_db / phase_deg / h shapes", f"got {wg.size}, {mg.size}, {pg.size}, {hg.size}; reference {n}")]
    out.append(check("w: same grid as the reference (rad/s)  [NC-1]", float(np.max(np.abs(wg - ww)) / max(1.0, float(np.max(np.abs(ww))))), 1e-12))
    fm = np.isfinite(mw) & np.isfinite(mg)
    mfin = float(np.max(np.abs(mg[fm] - mw[fm]))) / max(1.0, float(np.max(np.abs(mw[fm])))) if fm.any() else 0.0
    minf_ok = bool(np.all(np.isneginf(mg[~fm]) == np.isneginf(mw[~fm])))
    out.append(check("magnitude_db = 20·log10|G| vs the numpy reference (|G| = 0 ↔ −Inf)  [NC-2]", mfin, 1e-10) if minf_ok else fail("magnitude_db = 20·log10|G| vs the numpy reference  [NC-2]", "−Inf positions differ"))
    fp = np.isfinite(pw) & np.isfinite(pg)
    pfin = float(np.max(np.abs(pg[fp] - pw[fp]))) if fp.any() else 0.0
    pnan_ok = bool(np.all(np.isnan(pg[~fp]) == np.isnan(pw[~fp])))
    out.append(check("phase_deg follows the requested bode convention (unwrap / branch center; |G| = 0 ↔ NaN)  [NC-3]", pfin, 1e-9) if pnan_ok else fail("phase_deg follows the requested bode convention  [NC-3]", "NaN positions differ"))
    hfin = float(np.max(np.abs(hg - hw)) / max(1.0, float(np.max(np.abs(hw))))) if n and np.any(np.isfinite(hw)) else 0.0
    out.append(check("h = G(jω) c128 matches the reference  [NC-4]", hfin, 1e-10))
    cp = r.get("critical_point") or {}
    out.append(("critical_point = (−180°, 0 dB)  [NC-5]", num(cp.get("phase_deg")) == -180.0 and num(cp.get("magnitude_db")) == 0.0, None, None, f"got {cp}"))
    derived = env.get("trust", {}).get("derived", {})
    out.append(("phase_convention / branch_center_deg echoed in trust.derived  [NC-3]",
                derived.get("phase_convention") == e["phase_convention"] and num(derived.get("branch_center_deg")) == e["branch_center_deg"], None, None,
                f"got {derived.get('phase_convention')}, {derived.get('branch_center_deg')}"))
    zero_warned = any(w.get("code") == "W.NUMERICAL.ZERO_ON_GRID" for w in env.get("warnings") or [])
    out.append(("W.NUMERICAL.ZERO_ON_GRID exactly when the grid hits a zero  [NC-2]", zero_warned == (e.get("zero_on_grid", 0) > 0), None, None, f"zero points {e.get('zero_on_grid', 0)}, warned {zero_warned}"))
    return out


def rule_tf_coefficients(case, env, manifest, req=None, expected=None):
    """PID closed form and Padé high-precision coefficients (T1)."""
    ref = expected or case["expected"]
    system = env["result"]["system"]
    checks = []
    for field in ("num", "den"):
        name = f"tf {field}: max absolute coefficient error / max(1, max|ref|)"
        actual, want = arr(system[field]), arr(ref[field])
        if actual.shape != want.shape:
            checks.append(fail(name, f"shape {actual.shape} != {want.shape}"))
        else:
            checks.append(check(name, np.max(np.abs(actual - want)) /
                                max(1., np.max(np.abs(want))), 1e-12))
    return checks


RULES = {
    "control.lti.pade": rule_tf_coefficients,
    "control.design.pid": rule_tf_coefficients,
    "control.lti.poles_zeros": rule_poles_zeros,
    "control.lti.bode": rule_bode,
    "control.lti.step": rule_step,
    "control.design.lqr": rule_lqr,
    "control.math.care": rule_care,
    "control.design.dlqr": rule_dlqr,
    "control.math.dare": rule_dare,
    "control.design.kalman": rule_kalman,
    "control.lti.c2d": rule_c2d,
    "control.lti.lsim": rule_lsim,
    "control.lti.nichols": rule_nichols,
    "control.design.pidtune": rule_pidtune,
    "control.lti.convert": rule_convert,
    "control.lti.nyquist": rule_nyquist,
    "control.lti.dcgain": rule_dcgain,
    "control.lti.balreal": rule_balreal,
    "control.lti.minreal": rule_minreal,
    "control.lti.d2c": rule_d2c,
    "control.analysis.rlocus": rule_rlocus,
}
