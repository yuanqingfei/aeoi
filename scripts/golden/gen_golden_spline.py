"""Golden cases for interp.grid.spline (spec v0.4.48, 10.75): MATLAB spline / pchip as a pp form.

Engine: scipy.interpolate CubicSpline (bc_type "not-a-knot", or ((1, s0), (1, sn)) for clamped) and
PchipInterpolator; coefficients from .c (highest power first, the MATLAB mkpp order), slopes and derivatives from
.derivative(). Families with a known exact answer (cubic data: not-a-knot with n ≥ 4 and clamped with the true end
slopes reproduce the cubic; pchip reproduces a straight line) also store the exact values, computed from the
polynomial itself (V-11, independent of scipy). NOT MATLAB output.
"""
import hashlib, json, os, platform, shutil
import numpy as np
import scipy
import mpmath as mp
from scipy.interpolate import CubicHermiteSpline, CubicSpline, PchipInterpolator

SEED = 20261210
rng = np.random.default_rng(SEED)
OP, VER = "interp.grid.spline", "0.4.0"
ENV = {"engine": "scipy.interpolate CubicSpline (not-a-knot / clamped) and PchipInterpolator", "numpy": np.__version__, "scipy": scipy.__version__,
       "python": platform.python_version(), "seed": SEED, "note": "NOT MATLAB output"}
DIR = f"golden/python-control/{OP}/{VER}"
shutil.rmtree(DIR, ignore_errors=True); os.makedirs(DIR)
count = 0


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def save(family, request, expected=None, expected_error=None, expect_warning=None):
    global count
    case = {"spec": "aeoi/0.4", "operator": OP, "operator_version": VER, "case_family": family, "request": request, "reference_env": ENV}
    if expected is not None: case["expected"] = expected
    if expected_error is not None: case["expected_error"] = expected_error
    if expect_warning: case["expect_warning"] = expect_warning
    h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
    json.dump(case, open(f"{DIR}/{family}_{h}.json", "w"), indent=1, ensure_ascii=False)
    count += 1


def enc(x):
    x = np.asarray(x, float)
    return {"dtype": "f64", "shape": list(x.shape), "data": [float(v) if np.isfinite(v) else "NaN" for v in x.ravel()]}


def flat(a):
    return [float(v) if np.isfinite(v) else "NaN" for v in np.asarray(a, float).ravel()]


def makima_slopes_mp(x, y):
    """50-digit exact Moler–Ionita (2019) modified Akima slopes."""
    mp.mp.dps = 50
    xs = [mp.mpf(float(v)) for v in x]; ys = [mp.mpf(float(v)) for v in y]
    n = len(xs)
    if n == 2:
        m0 = (ys[1] - ys[0]) / (xs[1] - xs[0])
        return [m0, m0]
    m = [mp.mpf(0)] * (n + 3)
    for k in range(n - 1):
        m[k + 2] = (ys[k + 1] - ys[k]) / (xs[k + 1] - xs[k])
    m[1] = 2 * m[2] - m[3]; m[0] = 2 * m[1] - m[2]
    m[n + 1] = 2 * m[n] - m[n - 1]; m[n + 2] = 2 * m[n + 1] - m[n]
    d = []
    for k in range(n):
        w1 = abs(m[k + 3] - m[k + 2]) + abs(m[k + 3] + m[k + 2]) / 2
        w2 = abs(m[k + 1] - m[k]) + abs(m[k + 1] + m[k]) / 2
        w12 = w1 + w2
        d.append(mp.mpf(0) if w12 == 0 else (w1 * m[k + 1] + w2 * m[k + 2]) / w12)
    return d


def case(family, x, y, method="spline", end_slopes=None, xq=None, deriv=None, extrap=None, exact=None, warn=None):
    x = np.asarray(x, float); Y = np.asarray(y, float); Y2 = np.atleast_2d(Y)
    req = {"x": enc(x), "y": enc(Y)}
    if method != "spline": req["method"] = method
    E = None
    if end_slopes is not None:
        E = np.atleast_2d(np.asarray(end_slopes, float)); req["end_slopes"] = enc(end_slopes)
    if xq is not None:
        xq = np.asarray(xq, float); req["xq"] = enc(xq)
    if deriv is not None: req["derivatives"] = deriv
    if extrap is not None: req["extrapolation"] = extrap
    d = deriv or 0
    coefs, slopes, outs = [], [], [[], [], []]
    for r, yy in enumerate(Y2):
        if method == "pchip":
            p = PchipInterpolator(x, yy, extrapolate=True)
        elif method == "makima":
            sl_mp = makima_slopes_mp(x, yy)
            p = CubicHermiteSpline(x, yy, [float(s) for s in sl_mp], extrapolate=True)
        elif E is not None:
            p = CubicSpline(x, yy, bc_type=((1, E[r, 0]), (1, E[r, 1])), extrapolate=True)
        else:
            p = CubicSpline(x, yy, bc_type="not-a-knot", extrapolate=True)
        coefs.append(p.c.T)          # [n-1, 4], highest power first
        slopes.append(p.derivative(1)(x))
        if xq is not None:
            lo, hi = x[0], x[-1]
            out = (xq < lo) | (xq > hi)
            for k in range(d + 1):
                v = (p if k == 0 else p.derivative(k))(xq)
                v = np.array(v, float)
                if extrap == "nan": v[out] = np.nan
                elif extrap == "clamp":
                    v[out] = np.where(xq < lo, yy[0], yy[-1])[out] if k == 0 else 0.0
                outs[k].append(v)
    one = Y.ndim == 1
    sq = (lambda a: a[0]) if one else (lambda a: np.array(a))
    end_c = method if method in ("pchip", "makima") else ("clamped" if E is not None else "not-a-knot")
    exp = {"coefs": flat(sq(coefs)), "coefs_shape": list(np.shape(sq(coefs))), "slopes": flat(sq(slopes)),
           "y_scale": float(np.max(np.abs(Y2))), "end_conditions": end_c}
    if xq is not None:
        for k, name in enumerate(["yq", "dyq", "d2yq"][: d + 1]):
            exp[name] = flat(sq(outs[k]))
        exp["shape"] = list(np.shape(sq(outs[0])))
    if exact is not None:
        exp.update(exact)
    save(family, req, expected=exp, expect_warning=warn)


def x_rand(n, lo=0.0, hi=10.0):
    return np.sort(np.concatenate([[lo, hi], rng.uniform(lo, hi, n - 2)]))


# --- not-a-knot spline
x = x_rand(9); y = np.sin(x) + 0.1 * x
q = np.concatenate([rng.uniform(0, 10, 12), x[[0, 3, 8]]])
case("spline_random", x, y, xq=q, deriv=2)
case("spline_pp_only", x, y)
case("spline_two_points_line", [1.0, 3.0], [2.0, -1.0], xq=[1.5, 2.9], deriv=2)
case("spline_three_points_parabola", [0.0, 1.0, 3.0], [1.0, 0.0, 4.0], xq=[0.5, 2.0], deriv=2)
xs = np.array([0.0, 1e-3, 0.5, 2.0, 50.0, 51.0]); case("spline_wide_spacing", xs, np.cos(xs / 10), xq=[0.0005, 1.0, 30.0, 50.5], deriv=1)
# cubic data: exact
f = lambda t: 0.5 * t**3 - 2 * t**2 + t - 3; df = lambda t: 1.5 * t**2 - 4 * t + 1; d2f = lambda t: 3 * t - 4
x = x_rand(7, -2, 3); q = rng.uniform(-2, 3, 10)
case("spline_cubic_exact", x, f(x), xq=q, deriv=2, exact={"yq_exact": flat(f(q)), "dyq_exact": flat(df(q)), "d2yq_exact": flat(d2f(q))})
# --- clamped
x = x_rand(6, 0, 4); y = np.exp(-x) * np.cos(2 * x)
case("clamped_random", x, y, end_slopes=[0.0, -0.5], xq=rng.uniform(0, 4, 9), deriv=2)
case("clamped_cubic_exact", x, f(x), end_slopes=[df(x[0]), df(x[-1])], xq=q.clip(0, 4), deriv=2,
     exact={"yq_exact": flat(f(q.clip(0, 4))), "dyq_exact": flat(df(q.clip(0, 4))), "d2yq_exact": flat(d2f(q.clip(0, 4)))})
case("clamped_two_points_hermite", [0.0, 2.0], [1.0, 3.0], end_slopes=[0.0, 0.0], xq=[0.5, 1.0, 1.5], deriv=1)
Y = np.vstack([np.sin(x), x**2, np.ones_like(x)])
case("clamped_multichannel", x, Y, end_slopes=[[1.0, np.cos(4.0)], [0.0, 8.0], [0.0, 0.0]], xq=[0.3, 2.2, 3.9], deriv=1)
# --- pchip
x = x_rand(10); y = np.cumsum(rng.uniform(0, 2, 10)) * np.where(np.arange(10) % 4 == 3, 1, 1)
case("pchip_monotone", x, y, method="pchip", xq=rng.uniform(0, 10, 15), deriv=2)
y2 = np.array([0, 0, 1, 1, 5, 3, 3, 0, -1, 2.0])
case("pchip_shape", x, y2, method="pchip", xq=rng.uniform(0, 10, 15), deriv=1)
lin = lambda t: 2.5 * t - 1
ql = rng.uniform(0, 10, 6)
case("pchip_line_exact", x, lin(x), method="pchip", xq=ql, deriv=1, exact={"yq_exact": flat(lin(ql)), "dyq_exact": flat(np.full(6, 2.5))})
case("pchip_two_points", [0.0, 1.0], [1.0, 2.0], method="pchip", xq=[0.25], deriv=2)
case("pchip_multichannel", x, np.vstack([y, y2]), method="pchip", xq=[0.5, 5.0, 9.5])
# --- extrapolation
x = x_rand(6, 0, 5); y = np.sin(x)
q = np.array([-1.0, 0.5, 2.5, 6.0])
case("extrap_nan", x, y, xq=q, deriv=1, extrap="nan")
case("extrap_clamp", x, y, xq=q, deriv=2, extrap="clamp")
case("extrap_extrapolate", x, y, xq=q, deriv=2, extrap="extrapolate", warn="W.ACCURACY.EXTRAPOLATED")
case("extrap_pchip_extrapolate", x, y, method="pchip", xq=q, extrap="extrapolate", warn="W.ACCURACY.EXTRAPOLATED")
# --- errors
v3 = enc([0.0, 1.0, 2.0]); y3 = enc([0.0, 1.0, 0.0])
save("err_pchip_end_slopes", {"x": v3, "y": y3, "method": "pchip", "end_slopes": enc([0.0, 0.0])}, expected_error="E.VALIDATION.OPTION_CONFLICT")
save("err_derivatives_without_xq", {"x": v3, "y": y3, "derivatives": 1}, expected_error="E.VALIDATION.OPTION_CONFLICT")
save("err_end_slopes_shape", {"x": v3, "y": y3, "end_slopes": enc([0.0, 0.0, 0.0])}, expected_error="E.VALIDATION.SHAPE")
save("err_not_increasing", {"x": enc([0.0, 2.0, 1.0]), "y": y3}, expected_error="E.VALIDATION.GRID")
save("err_out_of_range", {"x": v3, "y": y3, "xq": enc([2.5])}, expected_error="E.DOMAIN.EXTRAPOLATION_REQUIRED")
save("err_columns", {"x": v3, "y": enc(np.zeros((3, 2)))}, expected_error="E.VALIDATION.SHAPE")
save("err_bad_derivative", {"x": v3, "y": y3, "xq": enc([1.0]), "derivatives": 3}, expected_error="E.VALIDATION.SCHEMA")

# --- v0.4.53: method = makima
rng_mk = np.random.default_rng(20261214)
x_mk = np.sort(np.concatenate([[0.0, 10.0], rng_mk.uniform(0.0, 10.0, 8)]))
y_mk = np.sin(x_mk) + 0.1 * x_mk
q_mk = np.concatenate([rng_mk.uniform(0.0, 10.0, 12), x_mk[[0, 4, 9]]])
case("makima_random", x_mk, y_mk, method="makima", xq=q_mk, deriv=2)
case("makima_pp_only", x_mk, y_mk, method="makima")
case("makima_flat_step", np.arange(1.0, 8.0), [-1.0, -1.0, -1.0, 0.0, 1.0, 1.0, 1.0], method="makima", xq=np.linspace(1.0, 7.0, 25), deriv=1)
ql_mk = rng_mk.uniform(0.0, 10.0, 6)
case("makima_line_exact", x_mk, lin(x_mk), method="makima", xq=ql_mk, deriv=2,
     exact={"yq_exact": flat(lin(ql_mk)), "dyq_exact": flat(np.full(6, 2.5)), "d2yq_exact": flat(np.zeros(6))})
case("makima_two_points", [0.0, 2.0], [1.0, 5.0], method="makima", xq=[0.5, 1.5], deriv=2,
     exact={"yq_exact": [2.0, 4.0], "dyq_exact": [2.0, 2.0], "d2yq_exact": [0.0, 0.0]})
case("makima_three_points", [0.0, 1.0, 3.0], [1.0, 0.0, 4.0], method="makima", xq=[0.4, 2.2], deriv=1)
case("makima_multichannel", x_mk, np.vstack([y_mk, np.cos(x_mk)]), method="makima", xq=[0.5, 5.0, 9.5], deriv=1)
case("makima_extrapolate", x_mk[:6], y_mk[:6], method="makima", xq=[-0.5, 1.0, float(x_mk[5]) + 0.5], deriv=1, extrap="extrapolate", warn="W.ACCURACY.EXTRAPOLATED")
save("err_makima_end_slopes", {"x": v3, "y": y3, "method": "makima", "end_slopes": enc([0.0, 0.0])}, expected_error="E.VALIDATION.OPTION_CONFLICT")
print(f"{OP}: {count} cases")
