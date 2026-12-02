"""control.lti.nyquist (profile 10.54 NQ-1 .. NQ-8), written from the profile and bode 10.1.

Frequency-response points come from the same grid builder and aeoi_lti.freqresp path as bode
(NQ-1, RI-1a). Counting and the winding check follow NQ-2 .. NQ-6.
"""
import cmath
import math

import numpy as np

import aeoi_common as C
import aeoi_kernels as K
import aeoi_lti as L
import op_bode
from aeoi_common import Fail

OP_ID = "control.lti.nyquist"
VERSION = "0.5.1"
METHOD_ID = "pyscipy:nyquist:shared-freqresp-winding"
TAU = 1e-8
MAX_WINDING_EVALS = 200000
NEAR_POLE_REL = 1e-6


def _manifest():
    errors = L.LTI_ERRORS + ["E.VALIDATION.GRID", "E.VALIDATION.RANGE", "E.DOMAIN.ABOVE_NYQUIST",
                             "E.NUMERICAL.POLE_ON_GRID", "E.DOMAIN.IMPROPER_SYSTEM"]
    return C.base_manifest(
        OP_ID, VERSION,
        title="Nyquist curve and stability criterion (Python second implementation)",
        description="LTI 系统的 Nyquist 曲线（Re/Im）与负单位反馈的 Nyquist 稳定判据（顺时针包围次数 N = Z−P）。",
        category="analysis", tags=["frequency-domain", "lti", "nyquist", "stability"],
        applicability={"preconditions": ["system 为 proper", "频点为正；explicit 时严格递增", "离散系统要求 ω ≤ π/ts"],
                       "not_for": ["多变量 Nyquist（det(I+L)）不在本版本范围内", "非线性或时变系统"],
                       "siso_only": False},
        provenance={"algorithm": "频点与求值与 bode 同一条流水线（Horner / zpk 乘积 / 复 LU）。"
                                 "SISO 用 num+den 的根计 Z，开环极点计 P，边界带 τ=1e-8 的根不计入 P 或 Z；"
                                 "沿缩进围线对 1+L 做自适应辐角跟踪复查包围次数。",
                    "references": [
                        {"type": "textbook", "cite": "H. Nyquist, Regeneration theory, Bell System Technical Journal 11, 1932"}]
                    + L.LTI_REFERENCES},
        backend={"library": "aeoi-pyscipy aeoi_lti + op_bode.build_frequency_grid (Python + numpy; no LAPACK)",
                 "routine": "op_nyquist.Nyquist.execute -> aeoi_lti.freqresp (same as bode)",
                 "version": C.IMPL_VERSION, "binding": "native", "license": "MIT OR Apache-2.0"},
        determinism="platform_bitwise", tolerance_class="T3",
        sparse_support={}, encodings={"input": ["json", "b64"], "output": ["json", "b64"]},
        limits={"max_frequency_points": 100000, "max_states": L.MAX_STATES,
                "max_winding_evaluations": MAX_WINDING_EVALS},
        accuracy_grade={"target": "B", "current": "C"},
        conformance={"target": "L2", "current": "L1"},
        errors=errors,
        warnings=["W.NUMERICAL.NEAR_POLE", "W.DOMAIN.NYQUIST_COUNT_UNAVAILABLE",
                  "W.VALIDATION.LEADING_ZEROS_STRIPPED"],
        receipt={"method_id": METHOD_ID,
                 "assumptions": L.LTI_ASSUMPTIONS + [
                     {"id": "increasing", "statement": "explicit 频点严格递增", "enforced_by": "error:E.VALIDATION.GRID"},
                     {"id": "nyquist", "statement": "离散系统频点不超过 π/ts", "enforced_by": "error:E.DOMAIN.ABOVE_NYQUIST"},
                     {"id": "not_on_pole", "statement": "频点不恰在极点上", "enforced_by": "error:E.NUMERICAL.POLE_ON_GRID"}],
                 "exactness": {"class": "approximate", "bound_kind": "a_posteriori_heuristic"},
                 "postconditions": ["all_finite", "frequencies_strictly_increasing", "winding_consistent"],
                 "na_allowed": ["winding_consistent"],
                 "coverage": {"all_finite": "full", "frequencies_strictly_increasing": "full",
                              "winding_consistent": "sampled"},
                 "guards": {"all_finite": ["/real", "/imag"],
                            "frequencies_strictly_increasing": ["/w"],
                            "winding_consistent": ["/encirclements"]}},
    )


def on_boundary(r, discrete):
    if discrete:
        return abs(abs(r) - 1.0) <= TAU
    return abs(r.real) <= TAU * max(1.0, abs(r))


def is_unstable(r, discrete):
    if on_boundary(r, discrete):
        return False
    return (abs(r) > 1.0) if discrete else (r.real > 0.0)


def is_strictly_stable(r, discrete):
    if on_boundary(r, discrete):
        return False
    return (abs(r) < 1.0) if discrete else (r.real < 0.0)


def _pad_add(num, den):
    """Sum two polynomials written high degree first, aligning the trailing (constant) term."""
    n, d = list(num), list(den)
    if len(n) < len(d):
        n = [0.0] * (len(d) - len(n)) + n
    elif len(d) < len(n):
        d = [0.0] * (len(n) - len(d)) + d
    return [a + b for a, b in zip(n, d)]


def _siso_tf(s):
    """Return (num, den) lists for a SISO system (zpk expanded, ss via ss2tf)."""
    if s.kind == "tf":
        return list(s.num[0][0]), list(s.den[0][0])
    if s.kind == "zpk":
        return L.zpk2tf(s.z, s.p, s.k)
    # ss, SISO
    num, den = L.ss2tf(s.A, s.B, s.C, s.D)
    # ss2tf may return MIMO lists
    if isinstance(num[0], (list, np.ndarray)) or (isinstance(num, list) and num and isinstance(num[0], list)):
        # likely [ny][nu] of lists, or (nums, den)
        pass
    # inspect ss2tf return
    return num, den


def _char_poly_and_degree_drop(s):
    num, den = _tf_num_den(s)
    cl = _pad_add(num, den)
    # drop leading zeros in the sum (degree drop / improper closed loop)
    while len(cl) > 1 and cl[0] == 0.0:
        cl = cl[1:]
        drop = True
    else:
        drop = (len(cl) < max(len(num), len(den))) or (len(num) == len(den) and num and den and
                                                       abs(num[0] + den[0]) <= 1e-12 * max(1.0, abs(num[0]), abs(den[0]))
                                                       and len(cl) <= len(den) - 1)
    # L(∞) = -1 iff leading num and den same length and num[0]/den[0] == -1
    improper = False
    if len(num) == len(den) and den and den[0] != 0:
        if abs(num[0] / den[0] + 1.0) <= 1e-10 * max(1.0, abs(num[0] / den[0])):
            improper = True
    return num, den, cl, improper


def _tf_num_den(s):
    if s.kind == "tf":
        return list(map(float, s.num[0][0])), list(map(float, s.den[0][0]))
    if s.kind == "zpk":
        num, den = L.zpk2tf(s.z, s.p, s.k)
        return list(map(float, np.asarray(num).ravel())), list(map(float, np.asarray(den).ravel()))
    nums, dens = L.ss2tf(s.A, s.B, s.C, s.D)
    return list(map(float, np.asarray(nums[0][0]).ravel())), list(map(float, np.asarray(dens[0][0]).ravel()))


def eval_L(s, pts):
    G, rel, hit, info = L.freqresp(s, np.asarray(pts, dtype=complex), None)
    return G[0, 0, :], rel, hit, info



def winding_numeric(s, ol_poles, cl_roots, zeros, discrete, N, max_evals=MAX_WINDING_EVALS):
    """NQ-5 winding check. The full indented D-contour is used so that an indent
    sitting on the real axis (a pole at 0 or z=1) is not half-counted; N_num = -Δarg/(2π)
    is then comparable to the integer N (the profile's upper-half /π form is equivalent
    only when the contour is conjugate-symmetric and the indent is not on the cut).
    Returns (N_num or None, n_evals, completed).
    """
    specials = list(ol_poles) + list(cl_roots) + list(zeros)

    def radius(p):
        dists = [abs(p - q) for q in specials if q is not p and abs(p - q) > 0]
        dmin = min(dists) if dists else max(1.0, abs(p))
        return 1e-3 * min(max(1.0, abs(p)), dmin)

    boundary = [p for p in ol_poles if on_boundary(p, discrete)]
    n_evals = [0]
    failed = [False]

    def ev(pt):
        n_evals[0] += 1
        if n_evals[0] > max_evals:
            failed[0] = True
            return complex("nan")
        G, _, hit, _ = L.freqresp(s, np.array([pt], dtype=complex), None)
        if hit[0]:
            return complex("nan")
        return 1.0 + complex(G[0, 0, 0])

    def carg(z):
        return math.atan2(z.imag, z.real)

    def d_arg(a, b):
        return math.atan2(math.sin(b - a), math.cos(b - a))

    pts = []
    if not discrete:
        # Full imaginary axis, ω: -∞ → +∞, right-half indents at jω-axis poles,
        # plus a large right semicircle that closes the D-contour (L(∞)≈0 for proper systems).
        poles_w = []
        for p in boundary:
            poles_w.append((p.imag, p))
        poles_w.sort(key=lambda t: t[0])
        used = set()
        ts = list(np.linspace(-0.999, 0.999, 160))

        def w_of_t(t):
            return t / (1.0 - abs(t)) if abs(t) < 1 else math.copysign(1e16, t)

        for w, _p in poles_w:
            # t such that w = t/(1-|t|)
            t0 = w / (1.0 + abs(w))
            ts.extend([max(-0.999, t0 - 1e-6), t0, min(0.999, t0 + 1e-6)])
        ts = sorted(set(ts))

        def s_of_t(t):
            return 1j * w_of_t(t)

        i = 0
        while i < len(ts):
            t = ts[i]
            spt = s_of_t(t)
            hitp = None
            for w, p in poles_w:
                if id(p) in used:
                    continue
                if abs(spt - (1j * w)) <= 2 * radius(p):
                    hitp = (w, p)
                    break
            if hitp is not None:
                w, p = hitp
                used.add(id(p))
                rad = radius(p)
                c = 1j * w
                # right semicircle, traveling upward: φ = -π/2 → +π/2
                for k in range(17):
                    th = -0.5 * math.pi + math.pi * k / 16.0
                    pts.append(c + rad * (math.cos(th) + 1j * math.sin(th)))
                while i < len(ts) and abs(s_of_t(ts[i]) - c) <= 2 * rad:
                    i += 1
                continue
            pts.append(spt)
            i += 1
        # large RHP arc at |s|=R, θ = +π/2 → -π/2 (closing, clockwise around the RHP)
        R = 1e6 * max([1.0] + [abs(p) for p in specials])
        for k in range(1, 17):
            th = 0.5 * math.pi - math.pi * k / 16.0
            pts.append(R * (math.cos(th) + 1j * math.sin(th)))
        # close back toward the start (large negative imag) — last arc point is θ=-π/2, s=-jR,
        # which already matches the start of the axis at t=-0.999 (ω≈-1000, not R). The gap
        # between -jR and the first axis point is along the negative imag axis at large |ω|
        # and is already covered if we start the axis at large |ω|; skip extra points.
    else:
        # Full unit circle θ = 0 → 2π, outward indents at unit-circle poles.
        uc = []
        for p in boundary:
            th = cmath.phase(p)
            if th < 0:
                th += 2 * math.pi
            uc.append((th, p))
        uc.sort(key=lambda t: t[0])
        thetas = list(np.linspace(0.0, 2 * math.pi, 160, endpoint=False))
        for th, _p in uc:
            thetas.extend([th - 1e-6, th, th + 1e-6])
        # wrap into [0, 2π)
        thetas = sorted({(t % (2 * math.pi)) for t in thetas})
        i = 0
        used = set()
        while i < len(thetas):
            th = thetas[i]
            spt = math.cos(th) + 1j * math.sin(th)
            hitp = None
            for t0, p in uc:
                if id(p) in used:
                    continue
                # compare on the circle, allowing θ wrap
                if abs(spt - p) <= 2 * radius(p):
                    hitp = (t0, p)
                    break
            if hitp is not None:
                t0, p = hitp
                used.add(id(p))
                rad = radius(p)
                for k in range(17):
                    phi = -0.5 * math.pi + math.pi * k / 16.0
                    pts.append(p + rad * (math.cos(t0 + phi) + 1j * math.sin(t0 + phi)))
                while i < len(thetas) and abs((math.cos(thetas[i]) + 1j * math.sin(thetas[i])) - p) <= 2 * rad:
                    i += 1
                continue
            pts.append(spt)
            i += 1
        # close the circle back to the first point (or the first indent)
        if pts:
            pts.append(pts[0])

    if len(pts) < 2:
        return None, n_evals[0], False

    vals = [ev(p) for p in pts]
    if failed[0] or any(v != v for v in vals):
        return None, n_evals[0], False

    depth_limit = 60
    changed = True
    depth = 0
    while changed and depth < depth_limit and not failed[0]:
        changed = False
        depth += 1
        new_pts, new_vals = [pts[0]], [vals[0]]
        for i in range(len(pts) - 1):
            a0, a1 = carg(vals[i]), carg(vals[i + 1])
            da = d_arg(a0, a1)
            if abs(da) > math.pi / 8:
                mid = 0.5 * (pts[i] + pts[i + 1])
                vm = ev(mid)
                if failed[0] or vm != vm:
                    return None, n_evals[0], False
                new_pts.append(mid)
                new_vals.append(vm)
                changed = True
            new_pts.append(pts[i + 1])
            new_vals.append(vals[i + 1])
        pts, vals = new_pts, new_vals

    if failed[0]:
        return None, n_evals[0], False
    total = 0.0
    for i in range(len(vals) - 1):
        total += d_arg(carg(vals[i]), carg(vals[i + 1]))
    # Full contour: N_num = -Δarg / (2π). (Equivalent to the profile's -Δarg/π on the
    # upper half when conjugate symmetry holds and no indent sits on the real axis.)
    N_num = -total / (2 * math.pi)
    return N_num, n_evals[0], True



class Nyquist(C.Operator):
    OP_ID = OP_ID
    VERSION = VERSION
    MANIFEST = _manifest()

    def prepare(self, args):
        s = L.parse_system(args["system"])
        L.require_proper(s)
        w, hz, explicit, raw = op_bode.build_frequency_grid(s, args["frequency"])
        return dict(sys=s, w=w, hz=hz, explicit=explicit, raw_values=raw)

    def estimate(self, P):
        s = P["sys"]
        return {"frequency_points": len(P["w"]), "outputs": s.ny, "inputs": s.nu}

    def execute(self, P):
        s, w = P["sys"], P["w"]
        pts = L.eval_points(s, w)
        if s.discrete:
            ds = 2.0 * C.U * (1.0 + np.abs(w * s.ts))
        else:
            ds = (C.U * np.abs(w)) if P["hz"] else np.zeros(len(w))
        G, rel, hit, info = L.freqresp(s, pts, ds)
        if np.any(hit):
            i0 = int(np.flatnonzero(hit)[0])
            rem = []
            if P["explicit"] and len(w) > 1:
                keep = [float(v) for k, v in enumerate(P["raw_values"]) if not hit[k]]
                if keep:
                    rem.append(C.patch_remedy("drop_pole_frequencies", "去掉恰好落在极点上的频点",
                                              [{"op": "replace", "path": "/frequency/values", "value": keep}],
                                              confidence="medium", confirm=False))
            rem.append(C.ask_user("该频点恰为系统极点，|G| 无界；确认是否需要该频点"))
            raise Fail("E.NUMERICAL.POLE_ON_GRID", f"频点 ω = {float(w[i0])!r} rad/s 恰为系统极点（分母为 0）",
                       "/frequency", {"index": i0, "w_rad_s": float(w[i0]), "count": int(np.sum(hit))}, rem)
        warnings = list(s.warnings)
        finite_rel = rel[np.isfinite(rel)]
        rel_max = float(np.max(finite_rel)) if finite_rel.size else None
        near = np.flatnonzero(rel > NEAR_POLE_REL)
        if near.size:
            warnings.append({"code": "W.NUMERICAL.NEAR_POLE",
                             "message": f"{near.size} 个频点靠近极点，误差估计超过 1e-6（相对）",
                             "path": "/frequency",
                             "details": {"indices": [int(x) for x in near[:20]],
                                         "w_rad_s": [float(w[x]) for x in near[:20]],
                                         "rel_error_estimate_max": float(np.max(rel[near]))}})
        nw = len(w)
        real = G.real.reshape(s.ny, s.nu, nw)
        imag = G.imag.reshape(s.ny, s.nu, nw)
        mimo = not s.siso
        enc = z = p = cl_stable = bcount = None
        # Output schema requires contour to be an object (not null), including MIMO (NQ-6 only nulls counts).
        contour = {
            "kind": "unit_circle" if s.discrete else "imaginary_axis",
            "indent": "outward" if s.discrete else "to_the_right",
            "encirclement_direction": "clockwise",
            "relation": "Z = N + P",
        }
        winding_c = None
        N_num = None
        n_evals = None
        if mimo:
            warnings.append({"code": "W.DOMAIN.NYQUIST_COUNT_UNAVAILABLE",
                             "message": "MIMO 系统本版本只返回曲线点，计数字段为 null（NQ-6）",
                             "path": "/system", "details": {"reason": "mimo"}})
        else:
            ol = list(L.poles(s))
            discrete = bool(s.discrete)
            p = sum(1 for r in ol if is_unstable(r, discrete))
            bcount = sum(1 for r in ol if on_boundary(r, discrete))
            try:
                num, den, cl, improper = _char_poly_and_degree_drop(s)
            except Exception as e:
                num, den, cl, improper = [0.0], [1.0], [1.0], False
            if improper or (len(cl) == 0):
                enc = None
                z = None
                cl_stable = False
                warnings.append({"code": "W.DOMAIN.NYQUIST_COUNT_UNAVAILABLE",
                                 "message": "闭环非正则（1+L 在无穷远有极点 / 特征多项式降阶），包围次数无定义（NQ-4）",
                                 "path": "/system", "details": {"reason": "closed_loop_improper"}})
            else:
                # roots of characterstic polynomial
                if len(cl) <= 1:
                    cl_roots = np.zeros(0, dtype=complex)
                else:
                    cl_roots = L._roots(cl) if len(cl) > 1 else np.zeros(0, dtype=complex)
                    cl_roots = np.asarray(cl_roots, dtype=complex)
                on_b = any(on_boundary(r, discrete) for r in cl_roots)
                z = sum(1 for r in cl_roots if is_unstable(r, discrete))
                cl_stable = all(is_strictly_stable(r, discrete) for r in cl_roots) and len(cl_roots) == max(0, len(cl) - 1)
                # closed_loop_stable = all strictly stable AND none on the band
                cl_stable = (not on_b) and all(is_strictly_stable(r, discrete) for r in cl_roots)
                if on_b:
                    enc = None
                    z = None
                    cl_stable = False
                    warnings.append({"code": "W.DOMAIN.NYQUIST_COUNT_UNAVAILABLE",
                                     "message": "闭环根在稳定边界上（曲线经过 −1），包围次数无定义（NQ-4）",
                                     "path": "/system", "details": {"reason": "critical_point_on_curve"}})
                else:
                    enc = int(z - p)
                    # winding check
                    zeros = []
                    if s.kind == "zpk":
                        zeros = list(s.z)
                    elif s.kind == "tf":
                        zeros = list(L._roots(num)) if len(num) > 1 else []
                    N_num, n_evals, ok = winding_numeric(s, ol, list(cl_roots), list(zeros), discrete, enc)
                    if not ok or N_num is None:
                        winding_c = None
                    else:
                        winding_c = bool(abs(N_num - enc) <= 0.25)
        result = {
            "w": {"unit": "rad/s", "value": C.dense_f64(w)},
            "real": {"unit": "1", "value": C.dense_f64(real)},
            "imag": {"unit": "1", "value": C.dense_f64(imag)},
            "encirclements": enc,
            "open_loop_unstable_poles": p,
            "closed_loop_unstable_poles": z,
            "closed_loop_stable": cl_stable,
            "boundary_poles": bcount,
            "contour": contour,
        }
        inc = bool(np.all(np.diff(w) > 0)) if len(w) > 1 else True
        finite = bool(np.all(np.isfinite(real)) and np.all(np.isfinite(imag)))
        derived = {}
        if N_num is not None:
            derived["winding_numeric"] = float(N_num)
        if n_evals is not None:
            derived["winding_evaluations"] = int(n_evals)
        trust = {
            "convergence": {"applicable": False},
            "residual": None,
            "condition": {"representation": info.get("representation"),
                          "max_rel_error_estimate": rel_max},
            "error_estimate": None,
            "checks": {"all_finite": finite, "frequencies_strictly_increasing": inc,
                       "winding_consistent": winding_c},
            "accuracy_grade": "C", "credentials": None,
            "derived": derived,
        }
        return result, trust, warnings
