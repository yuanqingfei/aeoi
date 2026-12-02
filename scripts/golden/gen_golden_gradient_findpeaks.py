"""Golden cases for calculus.diff.gradient and signal.measure.findpeaks (spec v0.4.43, 10.66–10.67).

Truth: exact rational arithmetic on the stored f64 data.
  gradient  — MATLAB's difference formulas (GR-2) evaluated in Fractions;
  findpeaks — a brute-force implementation written from the definitions in 10.67 (FP-2 … FP-8):
              plateau walk for peaks, walk-until-higher for prominence, Fraction interpolation for widths.
Cross-checks only (V-11): numpy.gradient on uniform grids; scipy.signal.find_peaks / peak_prominences /
peak_widths on signals without plateaus or equal-height ties. NOT MATLAB output.
Golden store: golden/mpmath/<op>/0.4.0 (V-3; exact-rational engine like stats).
"""
import hashlib, json, os, platform, shutil, math
from fractions import Fraction as F
import numpy as np
import scipy
import scipy.signal as ss

SEED = 20261202
rng = np.random.default_rng(SEED)
U = 2.0 ** -53
VER = "0.4.0"
ENV = {"engine": "mpmath", "dps": "exact-rational-on-stored-f64", "numpy": np.__version__, "scipy": scipy.__version__,
       "python": platform.python_version(), "seed": SEED,
       "method": "exact Fraction evaluation of the 10.66 / 10.67 definitions on the stored f64 data; numpy.gradient and scipy.signal.find_peaks are cross-checks only (V-11)",
       "note": "exact truth on stored data; NOT MATLAB output"}


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def nf(x):
    if isinstance(x, str):
        return x
    x = float(x)
    if math.isnan(x):
        return "NaN"
    if math.isinf(x):
        return "Inf" if x > 0 else "-Inf"
    return x


def enc(x):
    x = np.asarray(x, float)
    return {"dtype": "f64", "shape": list(x.shape), "data": [nf(v) for v in np.ravel(x, order="C")]}


class Saver:
    def __init__(self, op):
        self.op, self.count, self.ok, self.err = op, 0, 0, 0
        self.dir = f"golden/mpmath/{op}/{VER}"
        shutil.rmtree(self.dir, ignore_errors=True)
        os.makedirs(self.dir)

    def save(self, family, request, expected=None, expected_error=None, extra=None):
        case = {"spec": "aeoi/0.4", "operator": self.op, "operator_version": VER, "case_family": family,
                "request": request, "reference_env": ENV}
        if expected is not None:
            case["expected"] = expected
        if expected_error is not None:
            case["expected_error"] = expected_error
        if extra:
            case.update(extra)
        h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
        json.dump(case, open(f"{self.dir}/{family}_{h}.json", "w"), indent=1, ensure_ascii=False, allow_nan=False)
        self.count += 1
        if expected_error is not None:
            self.err += 1
        else:
            self.ok += 1


# ============================================================================================ gradient
def grad_line_exact(v, coords=None, step=None):
    """GR-2 in exact arithmetic. coords: list of floats, or step: float."""
    n = len(v)
    fv = [F(float(t)) for t in v]
    if n < 2:
        return [F(0)] * n
    if coords is not None:
        x = [F(float(t)) for t in coords]
        g = [None] * n
        g[0] = (fv[1] - fv[0]) / (x[1] - x[0])
        g[n - 1] = (fv[n - 1] - fv[n - 2]) / (x[n - 1] - x[n - 2])
        for i in range(1, n - 1):
            g[i] = (fv[i + 1] - fv[i - 1]) / (x[i + 1] - x[i - 1])
        return g
    h = F(float(step))
    g = [None] * n
    g[0] = (fv[1] - fv[0]) / h
    g[n - 1] = (fv[n - 1] - fv[n - 2]) / h
    for i in range(1, n - 1):
        g[i] = (fv[i + 1] - fv[i - 1]) / (2 * h)
    return g


def gradient_cases():
    sv = Saver("calculus.diff.gradient")

    def add(family, f, x=None, dx=None, y=None, dy=None, expected_error=None, extra_req=None):
        f = np.asarray(f, float)
        req = {"f": enc(f)}
        if x is not None:
            req["x"] = enc(x)
        if dx is not None:
            req["dx"] = dx
        if y is not None:
            req["y"] = enc(y)
        if dy is not None:
            req["dy"] = dy
        if extra_req:
            req.update(extra_req)
        if expected_error:
            sv.save(family, req, expected_error=expected_error)
            return
        if f.ndim == 1:
            g = grad_line_exact(list(f), coords=None if x is None else list(x), step=dx)
            gf = [float(t) for t in g]
            if dx is not None and len(f) >= 2:            # V-11: numpy agrees on a uniform grid
                ng = np.gradient(f, dx)
                assert np.allclose(gf, ng, rtol=1e-13, atol=1e-300), (family, gf, ng)
            exp = {"g": {"dtype": "f64", "shape": [len(gf)], "data": gf}, "gx": None, "gy": None,
                   "spacing": {"x": "x" if x is not None else {"dx": dx}}, "formula": "matlab_central"}
        else:
            m, n = f.shape
            gx = np.zeros((m, n))
            gy = np.zeros((m, n))
            for r in range(m):
                gx[r, :] = [float(t) for t in grad_line_exact(list(f[r, :]), coords=None if x is None else list(x), step=dx)]
            for c in range(n):
                gy[:, c] = [float(t) for t in grad_line_exact(list(f[:, c]), coords=None if y is None else list(y), step=dy)]
            if dx is not None and dy is not None and m >= 2 and n >= 2:   # V-11
                ngy, ngx = np.gradient(f, dy, dx)
                assert np.allclose(gx, ngx, rtol=1e-13) and np.allclose(gy, ngy, rtol=1e-13), family
            exp = {"g": None, "gx": enc(gx), "gy": enc(gy),
                   "spacing": {"x": "x" if x is not None else {"dx": dx}, "y": "y" if y is not None else {"dy": dy}},
                   "formula": "matlab_central"}
        sv.save(family, req, expected=exp)

    t = np.arange(6) * 0.5
    add("quadratic_uniform", t ** 2, dx=0.5)
    xs = np.array([0.0, 0.1, 0.3, 0.7, 1.5])
    add("sin_nonuniform", np.sin(xs), x=xs)
    add("decreasing_coords", np.array([1.0, 4.0, 9.0, 16.0]), x=np.array([3.0, 2.0, 1.0, 0.0]))
    add("single_point", [7.0], dx=0.25)
    add("two_points", [1.0, 3.0], dx=0.5)
    add("negative_step", [0.0, 1.0, 4.0, 9.0], dx=-1.0)
    add("cancelling_offset", 1e16 + np.array([0.0, 2.0, 4.0, 8.0, 16.0]), dx=1.0)
    add("random_uniform_50", rng.normal(size=50), dx=0.01)
    xr = np.cumsum(rng.uniform(0.1, 1.0, size=30))
    add("random_coords_30", rng.normal(size=30), x=xr)
    Fm = np.add.outer(np.arange(3) * 10.0, np.arange(4) ** 2 * 1.0)
    add("matrix_steps", Fm, dx=1.0, dy=0.5)
    add("matrix_coords", Fm, x=np.array([0.0, 1.0, 3.0, 6.0]), y=np.array([0.0, 2.0, 5.0]))
    add("matrix_single_row", np.array([[1.0, 2.0, 4.0]]), dx=1.0, dy=1.0)
    add("matrix_random", rng.normal(size=(5, 6)), dx=0.2, dy=0.3)
    # errors
    add("no_spacing", [1.0, 2.0, 3.0], expected_error="E.VALIDATION.OPTION_CONFLICT")
    add("both_x_dx", [1.0, 2.0, 3.0], x=[0.0, 1.0, 2.0], dx=1.0, expected_error="E.VALIDATION.OPTION_CONFLICT")
    add("non_monotone_x", [1.0, 2.0, 3.0], x=[0.0, 2.0, 1.0], expected_error="E.VALIDATION.GRID")
    add("repeated_x", [1.0, 2.0, 3.0], x=[0.0, 1.0, 1.0], expected_error="E.VALIDATION.GRID")
    add("x_wrong_length", [1.0, 2.0, 3.0], x=[0.0, 1.0], expected_error="E.VALIDATION.SHAPE")
    add("vector_with_dy", [1.0, 2.0, 3.0], dx=1.0, dy=1.0, expected_error="E.VALIDATION.OPTION_CONFLICT")
    add("matrix_missing_dy", np.ones((2, 2)), dx=1.0, expected_error="E.VALIDATION.OPTION_CONFLICT")
    add("zero_step", [1.0, 2.0, 3.0], dx=0.0, expected_error="E.VALIDATION.RANGE")
    sv.save("nan_in_f", {"f": {"dtype": "f64", "shape": [3], "data": [1.0, "NaN", 3.0]}, "dx": 1.0}, expected_error="E.VALIDATION.NON_FINITE")
    sv.save("three_d", {"f": {"dtype": "f64", "shape": [1, 1, 2], "data": [1.0, 2.0]}, "dx": 1.0}, expected_error="E.VALIDATION.SHAPE")
    print(f"gradient: {sv.count} ({sv.ok} ok, {sv.err} err)")


# ============================================================================================ findpeaks
def is_peak(y, p):
    """FP-2 by direct walk: strictly above the previous sample; after the plateau, a strictly lower sample."""
    n = len(y)
    if p == 0 or p >= n - 1 or math.isnan(y[p]) or math.isnan(y[p - 1]) or not (y[p - 1] < y[p]):
        return False
    j = p + 1
    while j < n and y[j] == y[p]:
        j += 1
    return j < n and (not math.isnan(y[j])) and y[j] < y[p]


def side(y, p, step):
    """Indices of one side's prominence interval: from p while not NaN and not strictly higher than y[p]."""
    out = [p]
    k = p + step
    while 0 <= k < len(y) and not math.isnan(y[k]) and not (y[k] > y[p]):
        out.append(k)
        k += step
    return out


def peaks_truth(y, x, opts):
    """10.67 FP-2 … FP-8 with Fractions for prominence and width; returns the expected result dict and warnings."""
    n = len(y)
    halfheight = opts.get("width_reference") == "halfheight"
    min_h = opts.get("min_peak_height", -math.inf)
    min_h_eff = max(min_h, 0.0) if halfheight else min_h
    cand = [p for p in range(n) if is_peak(y, p)]
    pk = [p for p in cand if y[p] > min_h_eff and y[p] - max(y[p - 1], y[p + 1]) >= opts.get("threshold", 0.0)]
    info = []
    for p in pk:
        L, R = side(y, p, -1), side(y, p, +1)
        lmin = min(y[k] for k in L)
        rmin = min(y[k] for k in R)
        li = max(k for k in L if y[k] == lmin)  # occurrence nearest p
        ri = min(k for k in R if y[k] == rmin)
        base = max(lmin, rmin)
        prom = F(y[p]) - F(base)
        info.append(dict(p=p, L=L, R=R, li=li, ri=ri, base=base, prom=prom))
    info = [d for d in info if float(d["prom"]) >= opts.get("min_peak_prominence", 0.0)]
    clipped_any = False
    for d in info:
        p = d["p"]
        r = (F(y[p]) + (F(0) if halfheight else F(d["base"]))) / 2
        # left
        k = next((k for k in d["L"] if F(y[k]) <= r), None)
        if k is None:
            xl, cl = F(x[d["li"]]), True
        elif k == p:
            xl, cl = F(x[p]), False
        else:
            xa, xb, ya, yb = F(x[k]), F(x[k + 1]), F(y[k]), F(y[k + 1])
            xl, cl = xa + (xb - xa) * (r - ya) / (yb - ya), False
        k = next((k for k in d["R"] if F(y[k]) <= r), None)
        if k is None:
            xr, cr = F(x[d["ri"]]), True
        elif k == p:
            xr, cr = F(x[p]), False
        else:
            xa, xb, ya, yb = F(x[k]), F(x[k - 1]), F(y[k]), F(y[k - 1])
            xr, cr = xa + (xb - xa) * (r - ya) / (yb - ya), False
        d.update(xl=xl, xr=xr, clipped=cl or cr)
        clipped_any |= (cl or cr)
    # FP-7 distance (MATLAB: highest first, stable; remove others within [x−d, x+d])
    dmin = opts.get("min_peak_distance", 0.0)
    keep = [True] * len(info)
    if dmin > 0 and info:
        order = sorted(range(len(info)), key=lambda i: -y[info[i]["p"]])   # Python sort is stable
        dele = [False] * len(info)
        for a in order:
            if dele[a]:
                continue
            xa = x[info[a]["p"]]
            for b in order:
                if b != a and xa - dmin <= x[info[b]["p"]] <= xa + dmin:
                    dele[b] = True
        keep = [not t for t in dele]
    sel = [d for d, k in zip(info, keep) if k]
    srt = opts.get("sort", "none")
    if srt == "descend":
        sel = sorted(sel, key=lambda d: -y[d["p"]])
    elif srt == "ascend":
        sel = sorted(sel, key=lambda d: y[d["p"]])
    if "npeaks" in opts:
        sel = sel[: opts["npeaks"]]
    return sel, cand, min_h_eff, clipped_any


def findpeaks_cases():
    sv = Saver("signal.measure.findpeaks")

    def add(family, y, x=None, fs=None, expected_error=None, v11=False, **opts):
        y = [float(t) for t in y]
        req = {"y": enc(y)}
        if x is not None:
            req["x"] = enc(x)
        if fs is not None:
            req["sample_rate_hz"] = fs
        req.update(opts)
        if expected_error:
            sv.save(family, req, expected_error=expected_error)
            return
        n = len(y)
        if x is not None:
            pos = [float(t) for t in x]
            unit = "x"
        elif fs is not None:
            pos = [k / fs for k in range(n)]
            unit = "s"
        else:
            pos = [float(k) for k in range(n)]
            unit = "sample_index"
        sel, cand, mh, clipped = peaks_truth(y, pos, opts)
        k = len(sel)
        exp = {"peaks": {"dtype": "f64", "shape": [k], "data": [y[d["p"]] for d in sel]},
               "indices": [d["p"] for d in sel],
               "locations": None if unit == "sample_index" else {"dtype": "f64", "shape": [k], "data": [pos[d["p"]] for d in sel]},
               "location_unit": unit,
               "prominences": {"dtype": "f64", "shape": [k], "data": [float(d["prom"]) for d in sel]},
               "widths": {"dtype": "f64", "shape": [k], "data": [float(d["xr"] - d["xl"]) for d in sel]},
               "width_bounds": {"dtype": "f64", "shape": [k, 2], "data": [v for d in sel for v in (float(d["xl"]), float(d["xr"]))]},
               "width_clipped": [d["clipped"] for d in sel],
               "width_reference": opts.get("width_reference", "halfprom"),
               "sort": opts.get("sort", "none"),
               "min_peak_height_effective": nf(mh),
               "n_local_maxima": len(cand)}
        if v11:  # V-11: scipy agrees where its conventions coincide (no plateaus, no ties, index positions)
            ya = np.array(y)
            sp, _ = ss.find_peaks(ya)
            assert list(sp) == cand, (family, list(sp), cand)
            idx = np.array(exp["indices"], dtype=int)
            if len(idx):
                pr = ss.peak_prominences(ya, idx)[0]
                assert np.allclose(pr, exp["prominences"]["data"], rtol=0, atol=1e-12), (family, pr)
                if unit == "sample_index" and opts.get("width_reference", "halfprom") == "halfprom":
                    w = ss.peak_widths(ya, idx, rel_height=0.5)[0]
                    assert np.allclose(w, exp["widths"]["data"], rtol=1e-12, atol=1e-12), (family, w, exp["widths"]["data"])
        extra = {"expected_warnings": ["W.ACCURACY.WIDTH_CLIPPED"], "expect_warning": "W.ACCURACY.WIDTH_CLIPPED"} if clipped else None
        sv.save(family, req, expected=exp, extra=extra)

    base = [0.0, 2.0, 0.0, 3.0, 0.0, 1.0, 0.0]
    add("simple", base, v11=True)
    add("min_height", base, min_peak_height=1.0, v11=True)
    add("height_strict", base, min_peak_height=2.0)
    add("threshold", [0.0, 2.0, 1.5, 3.0, 0.0], threshold=1.0)
    add("min_prominence", [0.0, 3.0, 1.0, 5.0, 0.0, 1.0, 0.5], min_peak_prominence=1.0, v11=True)
    add("distance_inclusive", base, min_peak_distance=2.0)
    add("distance_just_below", base, min_peak_distance=1.5)
    add("sort_descend_npeaks", base, sort="descend", npeaks=2)
    add("sort_ascend", base, sort="ascend")
    add("equal_heights_distance", [0.0, 2.0, 0.0, 2.0, 0.0, 2.0, 0.0], min_peak_distance=2.0)
    add("plateau_first_sample", [0.0, 1.0, 3.0, 3.0, 1.0, 0.0, 2.0, 2.0, 2.0, 0.0])
    add("plateau_into_higher", [0.0, 2.0, 2.0, 3.0, 0.0])
    add("ends_not_peaks", [5.0, 1.0, 2.0, 1.0, 6.0])
    add("nan_segments", [0.0, 2.0, 1.0, float("nan"), 0.0, 3.0, 1.0])
    add("next_to_nan", [0.0, 2.0, float("nan"), 3.0, 1.0])
    add("monotone_none", [0.0, 1.0, 2.0, 3.0])
    add("single_sample", [4.0])
    add("nested_prominence", [0.0, 1.0, 0.5, 4.0, 0.2, 2.0, 1.0, 3.0, 0.0], v11=True)
    add("x_nonuniform", [0.0, 2.0, 0.0, 3.0, 0.0], x=[0.0, 0.5, 2.0, 2.5, 4.0], min_peak_distance=1.0)
    add("sample_rate", base, fs=100.0)
    add("halfheight", [0.0, 4.0, 1.0, 2.0, 0.0], width_reference="halfheight")
    add("halfheight_clipped", [0.0, 5.0, 4.0, 6.0, 0.0], width_reference="halfheight")
    add("halfheight_negative_dropped", [-3.0, -1.0, -3.0, 2.0, 0.0], width_reference="halfheight")
    t = np.arange(400) / 100.0
    sig = np.sin(2 * np.pi * 1.3 * t) + 0.3 * np.sin(2 * np.pi * 7.1 * t) + 0.05 * rng.normal(size=t.size)
    add("noisy_sines", sig, v11=True)
    add("noisy_sines_prominence", sig, min_peak_prominence=0.5, v11=True)
    add("noisy_sines_fs_distance", sig, fs=100.0, min_peak_distance=0.3, sort="descend")
    # errors
    sv.save("inf_rejected", {"y": {"dtype": "f64", "shape": [3], "data": [0.0, "Inf", 1.0]}}, expected_error="E.VALIDATION.NON_FINITE")
    add("x_and_rate", base, x=list(range(7)), fs=10.0, expected_error="E.VALIDATION.OPTION_CONFLICT")
    add("x_not_increasing", [0.0, 1.0, 0.0], x=[0.0, 2.0, 1.0], expected_error="E.VALIDATION.GRID")
    add("x_wrong_length", [0.0, 1.0, 0.0], x=[0.0, 1.0], expected_error="E.VALIDATION.SHAPE")
    sv.save("matrix_y", {"y": {"dtype": "f64", "shape": [2, 2], "data": [0.0, 1.0, 0.0, 1.0]}}, expected_error="E.VALIDATION.SHAPE")
    add("bad_sort", base, sort="largest", expected_error="E.VALIDATION.SCHEMA")
    print(f"findpeaks: {sv.count} ({sv.ok} ok, {sv.err} err)")


if __name__ == "__main__":
    os.chdir(os.path.join(os.path.dirname(__file__), "..", ".."))
    gradient_cases()
    findpeaks_cases()
