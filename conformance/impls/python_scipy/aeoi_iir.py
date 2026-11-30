"""Shared digital-filter layer of the second implementation (round 4), written from profiles 10.24, 10.25,
10.50 - 10.53 only.

  * parse_filter()        b/a or sos (10.25 FL-1), shared by filtfilt and freqz
  * df2t()                transposed direct-form II recursion (FL-3), the one filter recursion of this implementation
  * steady_state_zi()     FF-2 closed form (no linear solve)
  * diffeq_residual()     FL-4 per-sample residual with compensated (error-free) arithmetic
  * horner_tf()           B(z), A(z) by Horner in z (aeoi_kernels.polyval_c, the same Horner as the tf path of
                          control.lti.bode in this implementation) with the FZ-3 first-order bound
  * analog prototypes     cheb1ap / cheb2ap (CH-2, C2-2), frequency transforms lp2lp/lp2hp/lp2bp/lp2bs (zpk),
                          bilinear transform with prewarping (BW-3), zpk -> b/a via aeoi_lti.zpk2tf (the code of
                          control.lti.convert), zpk -> sos pairing (BW-4)

No scipy.signal, no numpy.linalg / LAPACK: everything is element-wise numpy / Python complex arithmetic.
"""
import cmath
import math

import numpy as np

import aeoi_common as C
import aeoi_kernels as K
import aeoi_lti as LTI
from aeoi_common import Fail

U = C.U


# ------------------------------------------------------------------------------------------
# filter forms (10.25 FL-1)


class FilterForm:
    """form = 'ba' | 'sos'; sections = list of (b, a) raw coefficient lists (z^-1 ascending);
    a0_paths = JSON pointer of each section's a0 (for E.DOMAIN.NO_STEADY_STATE)."""

    def __init__(self, form, sections, a0_paths, den_paths):
        self.form, self.sections, self.a0_paths, self.den_paths = form, sections, a0_paths, den_paths


def parse_filter(args, a_default_fir=True):
    has_b, has_a, has_sos = "b" in args, "a" in args, "sos" in args
    if has_sos and (has_b or has_a):
        given = [k for k in ("b", "a", "sos") if k in args]
        raise Fail("E.VALIDATION.OPTION_CONFLICT", "b/a 与 sos 只能给一种（FL-1）", "/sos",
                   {"conflicting_fields": given},
                   [C.patch_remedy("keep_sos", "只保留 sos", [{"op": "remove", "path": "/" + k} for k in given if k != "sos"]),
                    C.patch_remedy("keep_ba", "只保留 b/a", [{"op": "remove", "path": "/sos"}]),
                    C.ask_user("问用户滤波器以哪种形式为准")])
    if not has_sos and not has_b:
        raise Fail("E.VALIDATION.OPTION_CONFLICT", "没有给出滤波器：需要 b（可带 a）或 sos 之一（FL-1）", "/b",
                   {"conflicting_fields": ["b", "a", "sos"] if has_a else ["b", "sos"]},
                   [C.ask_user("向用户索取滤波器系数（b/a 或 sos）")])
    if has_sos:
        S = C.read_array(args["sos"], "/sos", allowed=("f64", "i64"), max_elements=10 ** 6)
        if len(S.shape) != 2 or S.shape[1] != 6 or S.shape[0] < 1:
            raise Fail("E.VALIDATION.SHAPE", f"sos 的 shape 是 {S.shape}；需要 [L, 6]，每行 [b0 b1 b2 a0 a1 a2]（FL-1）", "/sos/shape",
                       {"shape": S.shape, "expected": "[L, 6]"}, [C.ask_user("核对 sos 的 shape（row-major，每节 6 个系数）")])
        vals = S.values.astype(float)
        secs, a0p, dp = [], [], []
        for i in range(S.shape[0]):
            row = [float(v) for v in vals[i]]
            if row[3] == 0.0:
                raise Fail("E.VALIDATION.ZERO_DENOMINATOR", f"sos 第 {i} 节的 a0 为 0（FL-1）", f"/sos/data/{6 * i + 3}",
                           {"section": i}, [C.ask_user("核对 sos 的列顺序 [b0 b1 b2 a0 a1 a2]")])
            secs.append((row[:3], row[3:]))
            a0p.append(f"/sos/data/{6 * i + 3}")
            dp.append(f"/sos/data/{6 * i + 3}")
        return FilterForm("sos", secs, a0p, dp)
    b = [float(v) for v in args["b"]]
    a = [float(v) for v in args["a"]] if has_a else [1.0]
    if a[0] == 0.0:
        raise Fail("E.VALIDATION.ZERO_DENOMINATOR", "a 的第一个系数 a0 为 0（FL-1）", "/a/0", {},
                   [C.ask_user("a0 必须非零；核对系数顺序（z⁻¹ 升幂，a0 在最前）")],
                   agent_hint="a0 必须非零；这里是 z⁻¹ 的升幂")
    return FilterForm("ba", [(b, a)], ["/a"], ["/a"])


def normalize(b, a):
    """Pad b, a to the same length m and divide by a0 (FL-3)."""
    m = max(len(a), len(b))
    a0 = a[0]
    bb = [x / a0 for x in b] + [0.0] * (m - len(b))
    aa = [x / a0 for x in a] + [0.0] * (m - len(a))
    aa[0] = 1.0
    return bb, aa


# ------------------------------------------------------------------------------------------
# recursion (FL-3) and FF-2 initial state


def df2t(b, a, x, zi):
    """Transposed direct-form II on normalized, equal-length b, a (a[0] = 1). x: list of floats; zi: m-1 floats.
    Returns (y, zf) as Python lists."""
    m = len(b)
    if m == 1:
        b0 = b[0]
        return [b0 * v for v in x], []
    z = list(zi)
    y = [0.0] * len(x)
    b0 = b[0]
    last = m - 2
    for n, xn in enumerate(x):
        yn = b0 * xn + z[0]
        for i in range(last):
            z[i] = (b[i + 1] * xn - a[i + 1] * yn) + z[i + 1]
        z[last] = b[m - 1] * xn - a[m - 1] * yn
        y[n] = yn
    return y, z


def steady_state_zi(b, a):
    """FF-2: z_{m-2} = b_{m-1} - a_{m-1} G, z_i = b_{i+1} - a_{i+1} G + z_{i+1}, G = sum b / sum a.
    b, a normalized and padded. Returns None when |sum a| <= 4 m u sum |a| (FF-2 as of v0.4.35: z = 1 is a pole
    or numerically indistinguishable from one; fsum is allowed, any order errs by less than (m - 1) u sum |a|)."""
    m = len(b)
    sa = math.fsum(a)
    if abs(sa) <= 4.0 * m * 2.0 ** -53 * math.fsum(abs(v) for v in a):
        return None
    G = math.fsum(b) / sa
    if m == 1:
        return []
    z = [0.0] * (m - 1)
    z[m - 2] = b[m - 1] - a[m - 1] * G
    for i in range(m - 3, -1, -1):
        z[i] = (b[i + 1] - a[i + 1] * G) + z[i + 1]
    return z


def _two_sum(a, b):
    s = a + b
    bb = s - a
    e = (a - (s - bb)) + (b - bb)
    return s, e


def diffeq_residual(b, a, x, y, skip):
    """FL-4: max over n >= skip of |sum a_i y[n-i] - sum b_i x[n-i]| / (sum |a_i y[n-i]| + sum |b_i x[n-i]|),
    the numerator evaluated with error-free products (Dekker) and compensated summation (vectorised over n).
    Returns (max_relative_residual, n_checked)."""
    m = len(b)
    N = len(x)
    if N <= skip:
        return 0.0, 0
    xa = np.asarray(x, dtype=float)
    ya = np.asarray(y, dtype=float)
    idx = np.arange(skip, N)
    s = np.zeros(len(idx))
    c = np.zeros(len(idx))
    den = np.zeros(len(idx))
    for i in range(m):
        for coef, sig, sign in ((a[i], ya, 1.0), (b[i], xa, -1.0)):
            if coef == 0.0:
                continue
            v = sig[idx - i]
            p, e = C.two_prod(np.full(len(idx), coef * sign), v)
            s, e1 = _two_sum(s, p)
            c = c + e1 + e
            den = den + np.abs(p)
    num = np.abs(s + c)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(den > 0, num / np.where(den > 0, den, 1.0), np.where(num > 0, np.inf, 0.0))
    return float(np.max(r)) if len(r) else 0.0, len(idx)


def poles_of(a):
    """Roots of a(z) = a0 z^{m-1} + ... (z^-1 ascending coefficients read as descending powers of z):
    aeoi_lti._roots, i.e. the polynomial-root code of fit.poly.roots / control.lti.convert here."""
    aa = [float(v) for v in a]
    if len(aa) <= 1:
        return np.zeros(0, dtype=complex)
    return np.asarray(LTI._roots(aa), dtype=complex)


# ------------------------------------------------------------------------------------------
# frequency response by Horner (FZ-3)


def unit_circle(w):
    w = np.asarray(w, dtype=float)
    return np.cos(w) + 1j * np.sin(w)


def horner_tf(b, a, z):
    """B(z)/A(z) with b, a padded to the same length m and evaluated as descending polynomials in z
    (z^{m-1} cancels). Returns (B, A, c_num, c_den) with c = gamma(2m) sum|c_i| / |P(z)|  (FZ-3)."""
    m = max(len(a), len(b))
    bb = list(b) + [0.0] * (m - len(b))
    aa = list(a) + [0.0] * (m - len(a))
    Bv = K.polyval_c(bb, z)
    Av = K.polyval_c(aa, z)
    g = K.gamma(2 * m)
    sb = math.fsum(abs(v) for v in bb)
    sa = math.fsum(abs(v) for v in aa)
    with np.errstate(divide="ignore", invalid="ignore"):
        aB, aA = np.abs(Bv), np.abs(Av)
        cn = np.where(aB > 0, g * sb / np.where(aB > 0, aB, 1.0), np.where(sb > 0, np.inf, 0.0))
        cd = np.where(aA > 0, g * sa / np.where(aA > 0, aA, 1.0), np.inf)
    return Bv, Av, cn, cd


# ------------------------------------------------------------------------------------------
# IIR design (BW-3, CH-2, C2-2)

MAX_ORDER = 30


def _eps2(r_db):
    """10^(r/10) - 1 without cancellation (expm1)."""
    return math.expm1(r_db * math.log(10.0) / 10.0)


def _m_list(n):
    return list(range(-n + 1, n, 2))


def cheb1ap(n, rp):
    e2 = _eps2(rp)
    eps = math.sqrt(e2)
    mu = math.asinh(1.0 / eps) / n
    p = [-cmath.sinh(complex(mu, math.pi * m / (2 * n))) for m in _m_list(n)]
    for i, m in enumerate(_m_list(n)):
        if 2 * m == 0:
            p[i] = complex(p[i].real, 0.0)
    prod = complex(1.0, 0.0)
    for x in p:
        prod *= -x
    k = prod.real
    if n % 2 == 0:
        k = k / math.sqrt(1.0 + e2)
    return [], p, k, e2


def cheb2ap(n, rs):
    e2 = _eps2(rs)
    eps = math.sqrt(e2)
    mu = math.asinh(eps) / n
    z = []
    for m in _m_list(n):
        if m == 0:
            continue
        z.append(complex(0.0, 1.0 / math.sin(math.pi * m / (2 * n))))
    p = []
    sh, ch = math.sinh(mu), math.cosh(mu)
    for m in _m_list(n):
        q = -cmath.exp(complex(0.0, math.pi * m / (2 * n)))
        if m == 0:
            q = complex(-1.0, 0.0)
        p.append(1.0 / complex(sh * q.real, ch * q.imag))
    num = complex(1.0, 0.0)
    for x in p:
        num *= -x
    den = complex(1.0, 0.0)
    for x in z:
        den *= -x
    k = (num / den).real
    return z, p, k, e2


def lp2lp(z, p, k, wo):
    deg = len(p) - len(z)
    return [wo * x for x in z], [wo * x for x in p], k * wo ** deg


def lp2hp(z, p, k, wo):
    deg = len(p) - len(z)
    nz = [wo / x for x in z] + [0j] * deg
    np_ = [wo / x for x in p]
    pz = complex(1.0, 0.0)
    for x in z:
        pz *= -x
    pp = complex(1.0, 0.0)
    for x in p:
        pp *= -x
    return nz, np_, k * (pz / pp).real


def _split_quad(r, wo):
    """r +- sqrt(r^2 - wo^2), first all '+' roots then all '-' roots."""
    plus = [x + cmath.sqrt(x * x - wo * wo) for x in r]
    minus = [x - cmath.sqrt(x * x - wo * wo) for x in r]
    return plus + minus


def lp2bp(z, p, k, wo, bw):
    deg = len(p) - len(z)
    zl = [x * bw / 2 for x in z]
    pl = [x * bw / 2 for x in p]
    return _split_quad(zl, wo) + [0j] * deg, _split_quad(pl, wo), k * bw ** deg


def lp2bs(z, p, k, wo, bw):
    deg = len(p) - len(z)
    zh = [(bw / 2) / x for x in z]
    ph = [(bw / 2) / x for x in p]
    nz = _split_quad(zh, wo) + [complex(0.0, wo)] * deg + [complex(0.0, -wo)] * deg
    pz = complex(1.0, 0.0)
    for x in z:
        pz *= -x
    pp = complex(1.0, 0.0)
    for x in p:
        pp *= -x
    return nz, _split_quad(ph, wo), k * (pz / pp).real


def bilinear(z, p, k, fs=2.0):
    fs2 = 2.0 * fs
    deg = len(p) - len(z)
    zz = [(fs2 + x) / (fs2 - x) for x in z] + [complex(-1.0, 0.0)] * deg
    pz = [(fs2 + x) / (fs2 - x) for x in p]
    nz = complex(1.0, 0.0)
    for x in z:
        nz *= (fs2 - x)
    dp = complex(1.0, 0.0)
    for x in p:
        dp *= (fs2 - x)
    return zz, pz, k * (nz / dp).real


def _clean_real(v, tol=0.0):
    out = []
    for x in v:
        x = complex(x)
        out.append(complex(x.real, 0.0) if x.imag == 0.0 else x)
    return out


def design(proto, ftype, edges, analog):
    """proto = (z, p, k) of the analog low-pass prototype with edge at 1 rad/s.
    edges: normalized (digital, 1 = Nyquist) or rad/s (analog). Returns (z, p, k) of the final filter."""
    z, p, k = proto
    if analog:
        warped = list(edges)
    else:
        warped = [2.0 * 2.0 * math.tan(math.pi * w / 2.0) for w in edges]   # 2 fs tan(pi Wn / fs), fs = 2
    if ftype == "low":
        z, p, k = lp2lp(z, p, k, warped[0])
    elif ftype == "high":
        z, p, k = lp2hp(z, p, k, warped[0])
    else:
        bw = warped[1] - warped[0]
        wo = math.sqrt(warped[0] * warped[1])
        if ftype == "bandpass":
            z, p, k = lp2bp(z, p, k, wo, bw)
        else:
            z, p, k = lp2bs(z, p, k, wo, bw)
    if not analog:
        z, p, k = bilinear(z, p, k, fs=2.0)
    return _clean_real(z), _clean_real(p), float(k)


# ------------------------------------------------------------------------------------------
# representations of a designed filter


def zpk_response(z, p, k, pts):
    pts = np.asarray(pts, dtype=complex)
    num = np.full(len(pts), complex(k))
    den = np.ones(len(pts), dtype=complex)
    for x in z:
        num = num * (pts - x)
    for x in p:
        den = den * (pts - x)
    with np.errstate(divide="ignore", invalid="ignore"):
        return num / den


def zpk_to_ba(z, p, k):
    """aeoi_lti.zpk2tf: k prod(s - z) / prod(s - p), conjugate pairs combined into real quadratics
    (the control.lti.convert code)."""
    num, den = LTI.zpk2tf(np.asarray(z, dtype=complex), np.asarray(p, dtype=complex), k)
    return [float(v) for v in num], [float(v) for v in den]


def _pairs(roots):
    """Split roots into groups: complex pairs (as [r, conj r]) and single reals."""
    roots = list(roots)
    used = [False] * len(roots)
    cplx, reals = [], []
    for i, r in enumerate(roots):
        if used[i]:
            continue
        used[i] = True
        if r.imag == 0.0:
            reals.append(r)
            continue
        best, bd = None, math.inf
        for j in range(len(roots)):
            if not used[j] and roots[j].imag != 0.0:
                d = abs(roots[j] - r.conjugate())
                if d < bd:
                    best, bd = j, d
        if best is not None:
            used[best] = True
        rr = r if r.imag > 0 else r.conjugate()
        cplx.append([rr, rr.conjugate()])
    return cplx, reals


def zpk_to_sos(z, p, k):
    """BW-4 pairing: pole groups (conjugate pairs; real poles two by two, ordered by distance to the unit
    circle) ordered from farthest to nearest to the unit circle; each group takes the nearest remaining zeros
    (a conjugate pair, or the nearest real zeros); the gain goes into the first section.
    Zeros are assigned to single-pole groups first so that an odd real zero stays available for them.
    Rows [b0 b1 b2 a0 a1 a2] in z^-1 ascending powers."""
    pc, pr = _pairs(p)
    pr.sort(key=lambda r: -abs(1.0 - abs(r)))
    groups = list(pc)
    for i in range(0, len(pr), 2):
        groups.append(pr[i:i + 2])
    groups.sort(key=lambda g: -min(abs(1.0 - abs(r)) for r in g))
    zc, zr = _pairs(z)
    assigned = [None] * len(groups)
    order = [i for i, g in enumerate(groups) if len(g) == 1] + [i for i, g in enumerate(groups) if len(g) == 2]
    for gi in order:
        g = groups[gi]
        ref = g[0]
        if len(g) == 1:
            if zr:
                j = min(range(len(zr)), key=lambda t: abs(zr[t] - ref))
                assigned[gi] = [zr.pop(j)]
            else:
                assigned[gi] = []
            continue
        cand = []
        for j, pair in enumerate(zc):
            cand.append((abs(pair[0] - ref), 0, j))
        if len(zr) >= 2:
            srt = sorted(range(len(zr)), key=lambda t: abs(zr[t] - ref))
            cand.append((abs(zr[srt[0]] - ref), 1, (srt[0], srt[1])))
        if not cand:
            if zr:
                assigned[gi] = [zr.pop(0)]
            else:
                assigned[gi] = []
            continue
        cand.sort(key=lambda c: (c[0], c[1]))
        _, kind, j = cand[0]
        if kind == 0:
            assigned[gi] = zc.pop(j)
        else:
            j1, j2 = j
            pick = [zr[j1], zr[j2]]
            for t in sorted((j1, j2), reverse=True):
                zr.pop(t)
            assigned[gi] = pick
    sos = []
    for g, zs in zip(groups, assigned):
        bq = _poly_real(zs)
        aq = _poly_real(g)
        bq = bq + [0.0] * (3 - len(bq))
        aq = aq + [0.0] * (3 - len(aq))
        sos.append(bq + aq)
    sos[0][0] *= k
    sos[0][1] *= k
    sos[0][2] *= k
    return sos


def _poly_real(roots):
    """Monic polynomial (descending) of 0, 1 or 2 roots (conjugate pair or reals), real coefficients."""
    if not roots:
        return [1.0]
    if len(roots) == 1:
        return [1.0, -roots[0].real]
    r1, r2 = roots
    if r1.imag != 0.0:
        return [1.0, -2.0 * r1.real, r1.real * r1.real + r1.imag * r1.imag]
    return [1.0, -(r1.real + r2.real), r1.real * r2.real]


def sos_response(sos, zpts):
    zpts = np.asarray(zpts, dtype=complex)
    h = np.ones(len(zpts), dtype=complex)
    for row in sos:
        nb = (row[0] * zpts + row[1]) * zpts + row[2]
        da = (row[3] * zpts + row[4]) * zpts + row[5]
        with np.errstate(divide="ignore", invalid="ignore"):
            h = h * (nb / da)
    return h


def ba_response(b, a, pts, analog):
    pts = np.asarray(pts, dtype=complex)
    if analog:
        return K.polyval_c(b, pts) / K.polyval_c(a, pts)
    m = max(len(a), len(b))
    bb = list(b) + [0.0] * (m - len(b))
    aa = list(a) + [0.0] * (m - len(a))
    with np.errstate(divide="ignore", invalid="ignore"):
        return K.polyval_c(bb, pts) / K.polyval_c(aa, pts)
