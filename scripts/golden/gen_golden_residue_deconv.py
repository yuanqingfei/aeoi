"""Golden cases for fit.poly.residue and fit.poly.deconv (spec v0.4.60, 10.88, 10.89).

Truth:
  deconv — exact rational (fractions.Fraction) polynomial long division of the stored f64 coefficients,
           followed by rounding to f64; reconstruction conv(v,q)+r == u verified over the rationals.
  residue — poles are the known roots of the stored denominator (exact integer coefficients built from
           integer roots and conjugate pairs), and the residues come from a 60-digit mpmath Taylor
           expansion of B(s)/A_m(s) at each pole (m = multiplicity); the direct term is exact quotient.
           The expansion is verified at sample points at 60 digits. NOT MATLAB output.

The reference environment is the same series used for the other golden stores (Python 3.10, mpmath 60
digits); scipy.signal.residue is used as a cross-check only for distinct-pole cases.
"""
import hashlib
import json
import os
import platform
import shutil
from fractions import Fraction as F

import mpmath as mp
import numpy as np
import scipy
from scipy.signal import residue as scipy_residue

mp.mp.dps = 60
OP_RES = "fit.poly.residue"
OP_DEC = "fit.poly.deconv"
VER = "0.4.0"
ENV = {
    "engine": "mpmath 60 digits (known factorization + Taylor residues; exact rational long division) with scipy cross-check",
    "mpmath": mp.__version__,
    "scipy": scipy.__version__,
    "numpy": np.__version__,
    "python": platform.python_version(),
    "note": "NOT MATLAB output",
}


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def enc(v):
    a = np.asarray(v, dtype=float)
    return {"dtype": "f64", "shape": list(a.shape), "data": [float(x) for x in a.ravel()]}


def fvec(v):
    return {"dtype": "f64", "shape": [len(v)], "data": [float(x) for x in v]}


def cvec(v):
    return {"dtype": "c128", "shape": [len(v)], "data": [[float(z.real), float(z.imag)] for z in v]}


class Saver:
    def __init__(self, op):
        self.op = op
        self.n = 0
        self.dir = f"golden/python-control/{op}/{VER}"
        shutil.rmtree(self.dir, ignore_errors=True)
        os.makedirs(self.dir)

    def save(self, family, request, expected=None, expected_error=None, expected_warnings=None, expect_postcondition_failed=None):
        case = {"spec": "aeoi/0.4", "operator": self.op, "operator_version": VER, "case_family": family,
                "request": request, "reference_env": ENV}
        if expected is not None:
            case["expected"] = expected
        if expected_error is not None:
            case["expected_error"] = expected_error
        if expected_warnings:
            case["expected_warnings"] = expected_warnings
        if expect_postcondition_failed:
            case["expect_postcondition_failed"] = expect_postcondition_failed
        h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
        with open(f"{self.dir}/{family}_{h}.json", "w") as f:
            json.dump(case, f, indent=1, ensure_ascii=False, allow_nan=False)
        self.n += 1


def pmul(a, b):
    out = [F(0)] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            out[i + j] += x * y
    return out


def strip_frac(p):
    k = next((i for i, x in enumerate(p) if x != 0), len(p) - 1)
    return p[k:], k


def poly_div_exact(b, a, strip_b=True):
    """Exact descending long division; returns (q, remainder padded to len(b))."""
    if strip_b:
        b, _ = strip_frac(b)
    a, _ = strip_frac(a)
    m, n = len(b), len(a)
    if m < n:
        return [F(0)], b
    r = list(b)
    q = [F(0)] * (m - n + 1)
    for k in range(len(q)):
        f = r[k] / a[0]
        q[k] = f
        for j in range(n):
            r[k + j] -= f * a[j]
    rem = [F(0)] * m
    if n > 1:
        rem[m - (n - 1):] = r[m - (n - 1):]
    return q, rem


def build_den(specs, scale=1):
    """specs: (re, im, mult) with im >= 0; im > 0 is one conjugate pair with multiplicity mult."""
    poly = [F(1)]
    for re, im, mult in specs:
        re, im = F(re), F(im)
        factor = [F(1), -re] if im == 0 else [F(1), -2 * re, re * re + im * im]
        for _ in range(mult):
            poly = pmul(poly, factor)
    return [c * F(scale) for c in poly]


def root_entries(specs):
    out = []
    for re, im, mult in specs:
        re, im = F(re), F(im)
        if im == 0:
            out += [(re, F(0))] * mult
        else:
            out += [(re, im)] * mult + [(re, -im)] * mult
    return out


def mp_of_frac(c):
    return mp.mpf(c.numerator) / mp.mpf(c.denominator)


def taylor_desc(coeffs, p, order):
    """Taylor coefficients of a descending real polynomial at p (mpmath), up to t^(order-1)."""
    d = len(coeffs) - 1
    out = [mp.mpc(0)] * order
    for i, c in enumerate(coeffs):
        power = d - i
        cm = mp_of_frac(c)
        for k in range(min(power, order - 1) + 1):
            out[k] += cm * mp.binomial(power, k) * (p ** (power - k))
    return out


def truth_residue(b, specs, scale=1):
    """Exact-root-based partial fraction truth for real B and A = scale·∏(s−root)."""
    a = build_den(specs, scale)
    b = [F(x) for x in b]
    b_s, _ = strip_frac(b)
    a_s, _ = strip_frac(a)
    entries = root_entries(specs)
    # groups of equal poles
    groups = {}
    for re, im in entries:
        groups.setdefault((re, im), 0)
        groups[(re, im)] += 1
    gs = [(mp.mpc(mp_of_frac(re), mp_of_frac(im)), m) for (re, im), m in groups.items()]
    gs.sort(key=lambda z: (float(z[0].real), -float(z[0].imag)))
    p_out, r_out, mult = [], [], []
    for p, m in gs:
        # A_m(p+t) = scale · ∏_{q != p}(p−q+t)
        a_m = [mp.mpc(mp_of_frac(F(scale)))]
        for re, im in entries:
            q = mp.mpc(mp_of_frac(re), mp_of_frac(im))
            if q == p:
                continue
            const = p - q
            na = [mp.mpc(0)] * (len(a_m) + 1)
            for j, c in enumerate(a_m):
                na[j] += c * const
                na[j + 1] += c
            a_m = na
        bt = taylor_desc(b_s, p, m)
        c = []
        for k in range(m):
            val = bt[k] if k < len(bt) else mp.mpc(0)
            for j in range(1, min(k, len(a_m) - 1) + 1):
                val -= a_m[j] * c[k - j]
            c.append(val / a_m[0])
        # low-to-high powers: r_1 = c[m-1], ..., r_m = c[0]
        for rv in reversed(c):
            p_out.append(p)
            r_out.append(rv)
            mult.append(m)
    # direct term (length rule: empty iff len(b) < len(a), after stripping leading zeros)
    if len(b_s) < len(a_s):
        k = []
    else:
        k, _ = poly_div_exact(b_s, a_s)
    k_exact = [mp_of_frac(x) for x in k]
    k_out = [float(x) for x in k]
    # verify the expansion at sample points (away from all poles)
    for s in [mp.mpc(0.37, 0.11), mp.mpc(-2.3, 1.7), mp.mpc(3.1, -0.9)]:
        den = mp.polyval([mp_of_frac(x) for x in a_s], s)
        if abs(den) < mp.mpf("1e-20"):
            continue
        lhs = mp.polyval([mp_of_frac(x) for x in b_s], s) / den
        rhs = mp.mpc(0)
        i = 0
        while i < len(p_out):
            pv, m = p_out[i], mult[i]
            for k in range(m):
                rhs += r_out[i + k] / (s - pv) ** (k + 1)
            i += m
        rhs += mp.polyval(k_exact, s) if k_exact else mp.mpc(0)
        assert abs(lhs - rhs) <= mp.mpf("1e-40") * (1 + abs(lhs)), (lhs, rhs)
    return {
        "p_ref": [[float(z.real), float(z.imag)] for z in p_out],
        "r_ref": [[float(z.real), float(z.imag)] for z in r_out],
        "k_ref": k_out,
        "multiplicity": mult,
    }


def scipy_cross_check(b, specs, scale, truth):
    """Double-precision scipy.signal.residue cross-check for simple, non-repeated poles."""
    if any(m > 1 for _, _, m in specs):
        return
    a = build_den(specs, scale)
    rr, pp, kk = scipy_residue(np.array([float(x) for x in strip_frac([F(x) for x in b])[0]]),
                               np.array([float(x) for x in strip_frac(a)[0]]))
    # Match each truth pole to the nearest scipy pole; compare the residues.
    for p_t, r_t in zip(truth["p_ref"], truth["r_ref"]):
        pt = complex(p_t[0], p_t[1])
        rt = complex(r_t[0], r_t[1])
        if not len(pp):
            raise AssertionError(("scipy has no poles", b, specs, pp))
        j = int(np.argmin([abs(complex(p) - pt) for p in pp]))
        if abs(complex(pp[j]) - pt) > 1e-6 * max(1.0, abs(pt)):
            raise AssertionError(("scipy pole mismatch", pt, pp[j]))
        if abs(complex(rr[j]) - rt) > 1e-6 * max(1.0, abs(rt)):
            raise AssertionError(("scipy residue mismatch", pt, rt, rr[j]))
    kt = np.array(truth["k_ref"], float)
    ks = np.array(kk, float)
    if kt.size != ks.size or (kt.size and np.max(np.abs(kt - ks)) > 1e-6 * max(1.0, np.max(np.abs(kt)))):
        raise AssertionError(("scipy direct-term mismatch", kt, ks))


def truth_deconv(u, v):
    # MATLAB lengths (author 2026-12-16, v0.4.63): u keeps its leading zeros; only v is stripped.
    b = [F(x) for x in u]
    a = [F(x) for x in v]
    b_s = b
    a_s, _ = strip_frac(a)
    q, r = poly_div_exact(b_s, a_s, strip_b=False)
    # exact reconstruction over the rationals
    m, n = len(b_s), len(a_s)
    if m < n:
        assert r == b_s
    else:
        conv = [F(0)] * m
        for i, x in enumerate(a_s):
            for j, y in enumerate(q):
                conv[i + j] += x * y
        lhs = [conv[i] + r[i] for i in range(m)]
        assert lhs == b_s, (lhs, b_s)
    return {"q_ref": [float(x) for x in q], "r_ref": [float(x) for x in r]}


def mpc(v):
    return mp.mpc(v)


def residue_request(b, specs, scale=1, lead_b=0, lead_a=0):
    a = build_den(specs, scale)
    return {"b": enc([0.0] * lead_b + [float(x) for x in b]),
            "a": enc([0.0] * lead_a + [float(x) for x in a])}


def residue_case(saver, family, b, specs, scale=1, lead_b=0, lead_a=0, flagged=False, warnings=None):
    request = residue_request(b, specs, scale, lead_b, lead_a)
    truth = truth_residue(b, specs, scale)
    scipy_cross_check(b, specs, scale, truth)
    if lead_b:
        truth["leading_zeros_removed_b"] = lead_b
    if lead_a:
        truth["leading_zeros_removed_a"] = lead_a
    # v0.4.63 (author 2026-12-16): repeated poles are grouped like MATLAB mpoles and compared numerically.
    saver.save(family, request, truth, expected_warnings=warnings)
    return request


# ============================================================================================ deconv
DEC = Saver(OP_DEC)


def deconv_case(family, u, v, warnings=None):
    request = {"u": enc(u), "v": enc(v)}
    truth = truth_deconv(u, v)
    DEC.save(family, request, truth, expected_warnings=warnings)
    return request


deconv_basic = deconv_case("basic_exact", [3.0, 6.0, 9.0, 9.0], [1.0, 2.0, 3.0])
deconv_case("linear_remainder", [1.0, 2.0, 3.0], [1.0, 1.0])
deconv_case("proper_lt", [3.0, 6.0], [1.0, 2.0, 3.0])
deconv_case("equal_length", [2.0, 5.0], [1.0, 2.0])
deconv_case("constant_divisor", [2.0, 4.0, 6.0], [2.0])
deconv_case("trailing_zero_divisor", [1.0, 2.0, 3.0], [1.0, 0.0])
deconv_case("zero_dividend", [0.0, 0.0, 0.0], [1.0, 2.0, 3.0])
deconv_case("leading_zeros_u", [0.0, 0.0, 3.0, 6.0, 9.0, 9.0], [1.0, 2.0, 3.0])
deconv_case("leading_zeros_v", [1.0, 2.0, 3.0], [0.0, 0.0, 1.0, 1.0], warnings=["W.VALIDATION.LEADING_ZEROS_STRIPPED"])
deconv_case("leading_zeros_both", [0.0, 1.0, 2.0, 3.0], [0.0, 1.0, 1.0], warnings=["W.VALIDATION.LEADING_ZEROS_STRIPPED"])
deconv_case("decimal_coefficients", [1.5, -2.25, 0.75, 4.0], [0.5, 1.25, -0.25])
deconv_case("decimal_proper", [0.1, -0.3, 0.25], [1.0, 0.5, -0.75, 0.125])
deconv_case("scalar_u", [7.5], [2.5])
deconv_case("same_polynomials", [1.0, 2.0, 3.0], [1.0, 2.0, 3.0])
deconv_case("scaled_and_remainder", [2.0, -3.0, 4.0, -5.0], [2.0, 1.0])
# deterministic random polynomials (exact rational truth)
rng = np.random.default_rng(20261216)
for name in ("random_1", "random_2"):
    b = [float(x) for x in rng.uniform(-4.0, 4.0, 5)]
    a = [float(x) for x in rng.uniform(-3.0, 3.0, 3)]
    if a[0] == 0.0:
        a[0] = 1.0
    deconv_case(name, b, a)

for fam, req, code in [
    ("zero_divisor", {"u": enc([1.0, 2.0]), "v": enc([0.0, 0.0])}, "E.VALIDATION.ZERO_DENOMINATOR"),
    ("zero_divisor_leading", {"u": enc([1.0, 2.0]), "v": enc([0.0, 0.0, 0.0])}, "E.VALIDATION.ZERO_DENOMINATOR"),
    ("zero_divisor_scalar", {"u": enc([1.0, 2.0]), "v": enc([0.0])}, "E.VALIDATION.ZERO_DENOMINATOR"),
    ("missing_u", {"v": enc([1.0, 2.0])}, "E.VALIDATION.SCHEMA"),
    ("missing_v", {"u": enc([1.0, 2.0])}, "E.VALIDATION.SCHEMA"),
    ("empty_u", {"u": enc([]), "v": enc([1.0])}, "E.VALIDATION.SHAPE"),
    ("empty_v", {"u": enc([1.0]), "v": enc([])}, "E.VALIDATION.SHAPE"),
    ("u_matrix", {"u": {"dtype": "f64", "shape": [2, 1], "data": [1.0, 2.0]}, "v": enc([1.0, 1.0])}, "E.VALIDATION.SHAPE"),
    ("complex_u", {"u": {"dtype": "c128", "shape": [2], "data": [[1.0, 0.0], [2.0, 0.0]]}, "v": enc([1.0, 1.0])}, "E.VALIDATION.DTYPE"),
    ("nonfinite_u", {"u": {"dtype": "f64", "shape": [2], "data": ["Inf", 1.0]}, "v": enc([1.0, 1.0])}, "E.VALIDATION.NON_FINITE"),
    ("nonfinite_v", {"u": enc([1.0, 2.0]), "v": {"dtype": "f64", "shape": [2], "data": [1.0, "NaN"]}}, "E.VALIDATION.NON_FINITE"),
    ("degree_too_high", {"u": enc([1.0] + [0.0] * 501), "v": enc([1.0, 1.0])}, "E.VALIDATION.RANGE"),
]:
    DEC.save(fam, req, expected_error=code)

# ============================================================================================ residue
RES = Saver(OP_RES)

res_distinct = residue_case(RES, "distinct_real", [1.0, 0.0], [(-2, 0, 1), (-1, 0, 1)])
res_improper = residue_case(RES, "improper", [2.0, 3.0, 1.0], [(-1, 0, 1)])
res_improper_rem = residue_case(RES, "improper_with_remainder", [1.0, 2.0, 3.0, 4.0], [(-1, 0, 1)])
res_complex = residue_case(RES, "complex_pair", [1.0, 0.0, 1.0], [(-1, 2, 1)])
res_two_complex = residue_case(RES, "two_complex_pairs", [1.0, 0.0, 0.0, 0.0, 1.0], [(-1, 2, 1), (-3, 1, 1)])
res_zero_double = residue_case(RES, "zero_double", [1.0], [(0, 0, 2)])
res_zero_ordered = residue_case(RES, "zero_simple_ordered", [1.0, 0.0, 1.0], [(0, 0, 1), (-2, 0, 1), (1, 0, 1)])
res_cancel = residue_case(RES, "cancellation", [1.0, 2.0], [(-2, 0, 1), (-1, 0, 1)])
res_scaled = residue_case(RES, "scaled_denominator", [1.0, 0.0], [(-1, 0, 1), (-2, 0, 1)], scale=2)
res_const = residue_case(RES, "constant_denominator", [1.0, 2.0], [], scale=2)
res_zero_num = residue_case(RES, "zero_numerator", [0.0], [(-1, 0, 1)])
res_leading = residue_case(RES, "leading_zeros", [0.0, 1.0, 0.0], [(-2, 0, 1), (-1, 0, 1)], lead_b=1, lead_a=1,
                           warnings=["W.VALIDATION.LEADING_ZEROS_STRIPPED"])
res_random_real = residue_case(RES, "random_distinct_real", [2.0, -1.0, 4.0, 3.0], [(-4, 0, 1), (-2, 0, 1), (3, 0, 1)])
res_random_complex = residue_case(RES, "random_complex", [3.0, -2.0, 5.0, 1.0], [(-2, 1, 1), (1, 3, 1)])
def truth_residue_coeffs(b, a):
    """Truth for float-stored coefficients with simple poles: 60-digit roots of the stored a, r = b(p)/a'(p)."""
    am = [mp.mpf(x) for x in a]
    bm = [mp.mpf(x) for x in b]
    rts = mp.polyroots(am, maxsteps=2000, extraprec=2000)
    gap = min(abs(x - y) for i, x in enumerate(rts) for y in rts[i + 1:])
    assert gap > mp.mpf("1e-3"), gap
    da = [am[i] * (len(am) - 1 - i) for i in range(len(am) - 1)]
    rts = sorted(rts, key=lambda z: (float(mp.re(z)), -float(mp.im(z))))
    p_out = [mp.mpc(z) for z in rts]
    r_out = [mp.polyval(bm, z) / mp.polyval(da, z) for z in p_out]
    return {"p_ref": [[float(z.real), float(z.imag)] for z in p_out],
            "r_ref": [[float(z.real), float(z.imag)] for z in r_out],
            "k_ref": [], "multiplicity": [1] * len(p_out)}


def residue_coeff_case(saver, family, b, a):
    request = {"b": enc([float(x) for x in b]), "a": enc([float(x) for x in a])}
    saver.save(family, request, truth_residue_coeffs(b, a))
    return request


# Review of v0.4.60: the coefficient-space confluent system lost up to 6e-5 relative accuracy on
# well-separated simple poles of a degree-15 denominator while its reconstruction residual stayed small
# (claim "verified"). Truth: 60-digit roots of the stored coefficients and r = b(p)/a'(p).
_rng = np.random.default_rng(3)
# v0.4.63: two distinct poles 5e-4 apart are merged by MATLAB's grouping (relative 1e-3) into one double
# pole at their mean; the model denominator (s+1.00025)^2 differs from A by 6e-8 relative, so the
# reconstruction check must fail and the claim must be unverified (MATLAB returns the same grouping silently).
_a_near = [1.0, 2.0005, 1.0005]
RES.save("near_repeated_grouped", {"b": enc([1.0]), "a": enc(_a_near)},
         {"p_ref": [[-1.00025, 0.0], [-1.00025, 0.0]], "r_ref": [[0.0, 0.0], [1.0, 0.0]], "k_ref": [],
          "multiplicity": [2, 2], "note": "MATLAB-style grouped model; values not compared"},
         expect_postcondition_failed=["reconstruction_small"])
res_rand15 = residue_coeff_case(RES, "random_coeffs_deg15", [1.0], np.real(np.poly(_rng.standard_normal(15))))
res_rand15b = residue_coeff_case(RES, "random_coeffs_deg15_numerator", [1.0, -2.0, 3.0, 1.0],
                                 np.real(np.poly(np.random.default_rng(11).standard_normal(15))))

res_repeat = residue_case(RES, "repeated_real", [1.0, 2.0, 3.0], [(-2, 0, 1), (-1, 0, 2)])
res_repeat3 = residue_case(RES, "repeated_real_three", [1.0], [(-1, 0, 3)])
res_repeat_c = residue_case(RES, "repeated_complex", [1.0], [(-1, 2, 2)])
res_repeat_lead = residue_case(RES, "repeated_real_with_leading_zeros", [0.0, 1.0, 2.0, 3.0], [(-2, 0, 1), (-1, 0, 2)],
                               lead_b=1, lead_a=1,
                               warnings=["W.VALIDATION.LEADING_ZEROS_STRIPPED"])

for fam, req, code in [
    ("zero_denominator", {"b": enc([1.0]), "a": enc([0.0, 0.0])}, "E.VALIDATION.ZERO_DENOMINATOR"),
    ("zero_denominator_leading", {"b": enc([1.0]), "a": enc([0.0, 0.0, 0.0])}, "E.VALIDATION.ZERO_DENOMINATOR"),
    ("zero_denominator_scalar", {"b": enc([1.0]), "a": enc([0.0])}, "E.VALIDATION.ZERO_DENOMINATOR"),
    ("missing_b", {"a": enc([1.0, 1.0])}, "E.VALIDATION.SCHEMA"),
    ("missing_a", {"b": enc([1.0])}, "E.VALIDATION.SCHEMA"),
    ("empty_b", {"b": enc([]), "a": enc([1.0])}, "E.VALIDATION.SHAPE"),
    ("empty_a", {"b": enc([1.0]), "a": enc([])}, "E.VALIDATION.SHAPE"),
    ("b_matrix", {"b": {"dtype": "f64", "shape": [2, 1], "data": [1.0, 2.0]}, "a": enc([1.0, 1.0])}, "E.VALIDATION.SHAPE"),
    ("complex_a", {"b": enc([1.0]), "a": {"dtype": "c128", "shape": [2], "data": [[1.0, 0.0], [1.0, 0.0]]}}, "E.VALIDATION.DTYPE"),
    ("nonfinite_b", {"b": {"dtype": "f64", "shape": [2], "data": [1.0, "NaN"]}, "a": enc([1.0, 1.0])}, "E.VALIDATION.NON_FINITE"),
    ("degree_too_high", {"b": enc([1.0]), "a": enc([1.0] + [0.0] * 201)}, "E.VALIDATION.RANGE"),
]:
    RES.save(fam, req, expected_error=code)

# ============================================================================================ examples
def write_examples(op, requests, ref):
    d = f"examples/{op}"
    os.makedirs(d, exist_ok=True)
    for name, req in requests.items():
        with open(f"{d}/{name}", "w") as f:
            json.dump(req, f, indent=2, ensure_ascii=False)
            f.write("\n")
    with open(f"{d}/reference.python-control.json", "w") as f:
        json.dump(ref, f, indent=1, ensure_ascii=False)
        f.write("\n")


write_examples(OP_DEC, {
    "request.json": deconv_basic,
    "request.leading_zeros.json": {"u": enc([0.0, 0.0, 3.0, 6.0, 9.0, 9.0]), "v": enc([0.0, 1.0, 2.0, 3.0])},
    "request.proper.json": {"u": enc([3.0, 6.0]), "v": enc([1.0, 2.0, 3.0])},
    "request.error.json": {"u": enc([1.0, 2.0]), "v": enc([0.0, 0.0])},
}, {
    "note": "exact rational long division of the stored f64 coefficients, rounded to f64; NOT MATLAB output",
    "request.json": {"q_ref": [3.0, 0.0], "r_ref": [0.0, 0.0, 0.0, 9.0]},
    "request.leading_zeros.json": {"q_ref": [0.0, 0.0, 3.0, 0.0], "r_ref": [0.0, 0.0, 0.0, 0.0, 0.0, 9.0],
                                   "warnings": ["W.VALIDATION.LEADING_ZEROS_STRIPPED"],
                                   "note": "MATLAB lengths: u keeps its two leading zeros; only v's leading zero is stripped"},
    "request.proper.json": {"q_ref": [0.0], "r_ref": [3.0, 6.0]},
    "request.error.json": {"expected_error": "E.VALIDATION.ZERO_DENOMINATOR"},
})

write_examples(OP_RES, {
    "request.json": res_distinct,
    "request.improper.json": res_improper,
    "request.repeated.json": res_repeat,
    "request.error.json": {"b": enc([1.0]), "a": enc([0.0, 0.0])},
}, {
    "note": "known integer roots + 60-digit Taylor residues; NOT MATLAB output",
    "request.json": {"p_ref": [[-2.0, 0.0], [-1.0, 0.0]], "r_ref": [[2.0, 0.0], [-1.0, 0.0]], "k_ref": [], "multiplicity": [1, 1]},
    "request.improper.json": {"p_ref": [[-1.0, 0.0]], "r_ref": [[0.0, 0.0]], "k_ref": [2.0, 1.0], "multiplicity": [1]},
    "request.repeated.json": {"p_ref": [[-2.0, 0.0], [-1.0, 0.0], [-1.0, 0.0]], "r_ref": [[3.0, 0.0], [-2.0, 0.0], [2.0, 0.0]],
                             "k_ref": [], "multiplicity": [1, 2, 2]},
    "request.error.json": {"expected_error": "E.VALIDATION.ZERO_DENOMINATOR"},
})

print("deconv golden:", DEC.n, "residue golden:", RES.n)
