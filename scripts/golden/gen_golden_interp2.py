"""Golden cases for interp.grid.interp2 (spec v0.4.48, 10.76): MATLAB interp2 on meshgrid data.

Reference per method (v is [ny, nx], rows = y):
  linear  scipy RegularGridInterpolator((y, x), v, "linear") (extrapolation: fill_value=None);
  nearest numpy, per axis "nearest-up" (ties to the right, as interp1); cross-checked against RGI "nearest" off ties;
  cubic   numpy Keys cubic convolution (a = -1/2, boundary 3f0 - 3f1 + f2), written independently of the Rust code;
          V-11: exact on quadratic data;
  spline  nested scipy CubicSpline(not-a-knot), x first then y (tensor product); V-11: equal to RectBivariateSpline(s = 0) (≥ 4 points
          per axis; RGI "cubic" is a different spline) and exact on cubic data.
NOT MATLAB output.
"""
import hashlib, json, os, platform, shutil
import numpy as np
import scipy
from scipy.interpolate import CubicSpline, RectBivariateSpline, RegularGridInterpolator

SEED = 20261211
rng = np.random.default_rng(SEED)
OP, VER = "interp.grid.interp2", "0.4.0"
ENV = {"engine": "scipy RegularGridInterpolator (linear), nested CubicSpline not-a-knot (spline), numpy (nearest-up, Keys cubic convolution)",
       "numpy": np.__version__, "scipy": scipy.__version__, "python": platform.python_version(), "seed": SEED, "note": "NOT MATLAB output"}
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


def interval(a, t):
    return int(min(max(np.searchsorted(a, t, side="right") - 1, 0), len(a) - 2))


def nearest_1d(a, t):
    i = interval(a, t)
    return i + 1 if t >= a[i] / 2 + a[i + 1] / 2 else i


def keys_1d(a, f, t):
    n = len(a); i = interval(a, t); s = (t - a[i]) / (a[i + 1] - a[i])
    def at(j):
        if j < 0: return 3 * f[0] - 3 * f[1] + f[2]
        if j >= n: return 3 * f[n - 1] - 3 * f[n - 2] + f[n - 3]
        return f[j]
    w = [(-s**3 + 2 * s**2 - s) / 2, (3 * s**3 - 5 * s**2 + 2) / 2, (-3 * s**3 + 4 * s**2 + s) / 2, (s**3 - s**2) / 2]
    return sum(w[k] * at(i - 1 + k) for k in range(4))


def ref_point(x, y, v, method, a, b):
    if method == "linear":
        return float(RegularGridInterpolator((y, x), v, method="linear", bounds_error=False, fill_value=None)([[b, a]])[0])
    if method == "nearest":
        return float(v[nearest_1d(y, b), nearest_1d(x, a)])
    if method == "cubic":
        rows = [keys_1d(x, v[j], a) for j in range(len(y))]
        return float(keys_1d(y, np.array(rows), b))
    rows = np.array([CubicSpline(x, v[j], bc_type="not-a-knot", extrapolate=True)(a) for j in range(len(y))])
    return float(CubicSpline(y, rows, bc_type="not-a-knot", extrapolate=True)(b))


def case(family, x, y, f_or_v, xq, yq, method="linear", grid=False, extrap=None, exact=None, warn=None):
    x = np.asarray(x, float); y = np.asarray(y, float)
    v = f_or_v(*np.meshgrid(x, y)) if callable(f_or_v) else np.asarray(f_or_v, float)
    xq = np.asarray(xq, float); yq = np.asarray(yq, float)
    req = {"x": enc(x), "y": enc(y), "v": enc(v), "xq": enc(xq), "yq": enc(yq)}
    if method != "linear": req["method"] = method
    if grid: req["query"] = "grid"
    if extrap: req["extrapolation"] = extrap
    pts = [(a, b) for b in yq for a in xq] if grid else list(zip(xq, yq))
    out = []
    for a, b in pts:
        inside = x[0] <= a <= x[-1] and y[0] <= b <= y[-1]
        if not inside and extrap == "nan":
            out.append(np.nan); continue
        if not inside and (extrap == "clamp" or method == "nearest"):
            a, b = np.clip(a, x[0], x[-1]), np.clip(b, y[0], y[-1])
        out.append(ref_point(x, y, v, method, a, b))
    out = np.array(out)
    # V-11 cross-checks
    if method == "spline" and len(x) >= 4 and len(y) >= 4 and extrap is None:
        # FITPACK's interpolating bicubic spline (s = 0) has the not-a-knot knots: the same tensor-product spline
        rbs = np.array([float(RectBivariateSpline(y, x, v, s=0)(b, a)[0, 0]) for a, b in pts])
        assert np.max(np.abs(rbs - out)) <= 1e-10 * max(1, np.max(np.abs(v))), (family, np.max(np.abs(rbs - out)))
    if method == "nearest" and extrap is None:
        rgi = RegularGridInterpolator((y, x), v, method="nearest")(np.array([[b, a] for a, b in pts]))
        ties = [any(abs(t - (g[i] + g[i + 1]) / 2) < 1e-12 for i in range(len(g) - 1)) for (a, b) in pts for t, g in ((a, x),)]
        ties = [any(abs(a - (x[i] + x[i + 1]) / 2) < 1e-12 for i in range(len(x) - 1)) or any(abs(b - (y[i] + y[i + 1]) / 2) < 1e-12 for i in range(len(y) - 1)) for a, b in pts]
        assert all(t or r == o for r, o, t in zip(rgi, out, ties)), family
    exp = {"vq": flat(out), "shape": [len(yq), len(xq)] if grid else [len(xq)], "v_scale": float(np.max(np.abs(v)))}
    if exact is not None:
        e = np.array([exact(a, b) for a, b in pts])
        assert np.max(np.abs(e - out)) <= 1e-12 * max(1, np.max(np.abs(v))), (family, np.max(np.abs(e - out)))
        exp["vq_exact"] = flat(e)
    save(family, req, expected=exp, expect_warning=warn)


def axis(n, lo, hi):
    return np.sort(np.concatenate([[lo, hi], rng.uniform(lo, hi, n - 2)]))


peaks = lambda X, Y: 3 * (1 - X)**2 * np.exp(-X**2 - (Y + 1)**2) - 10 * (X / 5 - X**3 - Y**5) * np.exp(-X**2 - Y**2) - np.exp(-(X + 1)**2 - Y**2) / 3
# --- linear
x = axis(7, -3, 3); y = axis(6, -2, 2.5)
qx = np.concatenate([rng.uniform(-3, 3, 10), [x[0], x[3], 3.0]]); qy = np.concatenate([rng.uniform(-2, 2.5, 10), [y[2], -2.0, y[5]]])
case("linear_points", x, y, peaks, qx, qy)
case("linear_grid", x, y, peaks, np.linspace(-3, 3, 7), np.linspace(-2, 2.5, 4), grid=True)
bil = lambda X, Y: 1 + 2 * X - Y + 0.5 * X * Y
case("linear_bilinear_exact", x, y, bil, qx, qy, exact=bil)
case("linear_two_by_two", [0, 1], [0, 2], [[1, 2], [3, 5]], [0.25, 0.75], [0.5, 1.5])
# --- nearest
xu = np.linspace(0, 4, 5); yu = np.linspace(-1, 1, 5)
case("nearest_points", x, y, peaks, qx, qy, method="nearest")
case("nearest_ties_go_right", xu, yu, lambda X, Y: X + 10 * Y, [0.5, 1.5, 2.0, 3.5], [-0.75, 0.25, -0.25, 0.75], method="nearest")
# --- cubic (uniform)
xc = np.linspace(-3, 3, 9); yc = np.linspace(-2, 2, 7)
qcx = rng.uniform(-3, 3, 12); qcy = rng.uniform(-2, 2, 12)
case("cubic_points", xc, yc, peaks, qcx, qcy, method="cubic")
case("cubic_grid", xc, yc, peaks, np.linspace(-3, 3, 5), np.linspace(-2, 2, 4), method="cubic", grid=True)
quad = lambda X, Y: X**2 - 2 * X * Y + 3 * Y**2 - X + 1
case("cubic_quadratic_exact", xc, yc, quad, qcx, qcy, method="cubic", exact=quad)
case("cubic_three_by_three", [0, 1, 2], [0, 0.5, 1], quad, [0.3, 1.7], [0.1, 0.9], method="cubic", exact=quad)
# --- spline
case("spline_points", x, y, peaks, qx, qy, method="spline")
case("spline_grid", x, y, peaks, np.linspace(-3, 3, 6), np.linspace(-2, 2.5, 5), method="spline", grid=True)
cub = lambda X, Y: X**3 - X * Y**2 + Y**3 - 2 * X * Y + 1
case("spline_cubic_exact", x, y, cub, qx, qy, method="spline", exact=cub)
case("spline_two_by_three", [0, 1], [0, 1, 3], lambda X, Y: X * Y + Y**2, [0.5, 0.9], [0.5, 2.0], method="spline", exact=lambda a, b: a * b + b * b)
# --- out of range
ox = np.array([-4.0, 0.0, 3.5, 1.0]); oy = np.array([0.0, 3.0, -2.5, 1.0])
case("extrap_nan_linear", x, y, peaks, ox, oy, extrap="nan")
case("extrap_clamp_linear", x, y, peaks, ox, oy, extrap="clamp")
case("extrap_extrapolate_linear", x, y, peaks, ox, oy, extrap="extrapolate", warn="W.ACCURACY.EXTRAPOLATED")
case("extrap_extrapolate_spline", x, y, peaks, ox, oy, method="spline", extrap="extrapolate", warn="W.ACCURACY.EXTRAPOLATED")
case("extrap_extrapolate_cubic", xc, yc, quad, [-3.5, 3.4], [0.0, 2.3], method="cubic", extrap="extrapolate", warn="W.ACCURACY.EXTRAPOLATED", exact=quad)
case("extrap_extrapolate_nearest", x, y, peaks, ox, oy, method="nearest", extrap="extrapolate", warn="W.ACCURACY.EXTRAPOLATED")
case("extrap_clamp_grid_spline", x, y, peaks, [-4.0, 0.0, 4.0], [-3.0, 1.0], method="spline", grid=True, extrap="clamp")
# --- errors
gx, gy = enc([0, 1, 2, 3]), enc([0, 2, 3])
V = enc(np.arange(12.0).reshape(3, 4))
save("err_transposed_v", {"x": gx, "y": gy, "v": enc(np.arange(12.0).reshape(4, 3)), "xq": enc([1.0]), "yq": enc([1.0])}, expected_error="E.VALIDATION.SHAPE")
save("err_cubic_nonuniform", {"x": gx, "y": gy, "v": V, "xq": enc([1.0]), "yq": enc([1.0]), "method": "cubic"}, expected_error="E.VALIDATION.GRID")
save("err_y_decreasing", {"x": gx, "y": enc([3, 2, 0]), "v": V, "xq": enc([1.0]), "yq": enc([1.0])}, expected_error="E.VALIDATION.GRID")
save("err_out_of_range", {"x": gx, "y": gy, "v": V, "xq": enc([1.0, 2.0]), "yq": enc([1.0, 3.5])}, expected_error="E.DOMAIN.EXTRAPOLATION_REQUIRED")
save("err_points_length", {"x": gx, "y": gy, "v": V, "xq": enc([1.0, 2.0]), "yq": enc([1.0])}, expected_error="E.VALIDATION.SHAPE")
save("err_cubic_two_points", {"x": enc([0, 1]), "y": gy, "v": enc(np.zeros((3, 2))), "xq": enc([0.5]), "yq": enc([1.0]), "method": "cubic"}, expected_error="E.VALIDATION.SHAPE")
save("err_bad_method", {"x": gx, "y": gy, "v": V, "xq": enc([1.0]), "yq": enc([1.0]), "method": "makima"}, expected_error="E.VALIDATION.SCHEMA")
print(f"{OP}: {count} cases")
