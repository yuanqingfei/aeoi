//! Probability distributions (v0.4.50 for regress: Student t and F through the regularized incomplete beta;
//! v0.4.51 for stats.distribution.eval and stats.test.ttest: normal, chi-square, gamma, beta, binomial,
//! Poisson, the incomplete gamma function and Loader's point masses). Pure f64 on aeoi-libm (lgamma, log, exp, log1p): bitwise on every platform.
//!
//! I_x(a, b) by the continued fraction of Numerical Recipes §6.4 (modified Lentz, Thompson–Barnett), on the side
//! x < (a + 1)/(a + b + 2) and by symmetry otherwise. The caller passes x and y = 1 − x and their logarithms, so
//! that neither is formed by cancellation. ln B(a, b) uses the Stirling-series difference for the larger argument
//! when it is ≥ 20, which avoids the cancellation lgamma(a) − lgamma(a + b) for large degrees of freedom.
//! Quantiles: Brent's zeroin (the fzero kernel, RI-1) on the log of the tail probability.
use crate::kernels::bracket::{zeroin, Stop};
use aeoi_libm::libm;

const EPS: f64 = f64::EPSILON;

/// ln Γ(l + s) − ln Γ(l) for l ≥ 20 (Stirling series to z⁻⁷; truncation < 2e-15 at l = 20).
fn lgamma_ratio(l: f64, s: f64) -> f64 {
    let corr = |z: f64| {
        let z2 = z * z;
        (1.0 / 12.0 - (1.0 / 360.0 - (1.0 / 1260.0 - 1.0 / (1680.0 * z2)) / z2) / z2) / z
    };
    s * libm::log(l + s) + (l - 0.5) * libm::log1p(s / l) - s + (corr(l + s) - corr(l))
}

/// ln B(a, b).
pub fn ln_beta(a: f64, b: f64) -> f64 {
    let (s, l) = if a < b { (a, b) } else { (b, a) };
    if l >= 20.0 {
        libm::lgamma(s) - lgamma_ratio(l, s)
    } else {
        libm::lgamma(a) + libm::lgamma(b) - libm::lgamma(a + b)
    }
}

/// Continued fraction of I_x(a, b) (NR betacf), at most 10 000 terms, relative step 4ε.
fn betacf(a: f64, b: f64, x: f64) -> f64 {
    let tiny = 1e-300;
    let (qab, qap, qam) = (a + b, a + 1.0, a - 1.0);
    let mut c = 1.0;
    let mut d = 1.0 - qab * x / qap;
    if d.abs() < tiny {
        d = tiny;
    }
    d = 1.0 / d;
    let mut h = d;
    for m in 1..=10_000 {
        let m = m as f64;
        let m2 = 2.0 * m;
        let aa = m * (b - m) * x / ((qam + m2) * (a + m2));
        d = 1.0 + aa * d;
        if d.abs() < tiny {
            d = tiny;
        }
        c = 1.0 + aa / c;
        if c.abs() < tiny {
            c = tiny;
        }
        d = 1.0 / d;
        h *= d * c;
        let aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2));
        d = 1.0 + aa * d;
        if d.abs() < tiny {
            d = tiny;
        }
        c = 1.0 + aa / c;
        if c.abs() < tiny {
            c = tiny;
        }
        d = 1.0 / d;
        let del = d * c;
        h *= del;
        if (del - 1.0).abs() <= 4.0 * EPS {
            break;
        }
    }
    h
}

/// Regularized incomplete beta I_x(a, b) and its complement 1 − I_x(a, b), given x, y = 1 − x, ln x, ln y.
/// Returns (I, 1 − I), each computed directly (no subtraction from 1 on the side that is small).
pub fn ibeta_pair(a: f64, b: f64, x: f64, y: f64, lnx: f64, lny: f64) -> (f64, f64) {
    if x <= 0.0 {
        return (0.0, 1.0);
    }
    if y <= 0.0 {
        return (1.0, 0.0);
    }
    let front = libm::exp(a * lnx + b * lny - ln_beta(a, b));
    if x < (a + 1.0) / (a + b + 2.0) {
        let i = front * betacf(a, b, x) / a;
        (i, 1.0 - i)
    } else {
        let j = front * betacf(b, a, y) / b;
        (1.0 - j, j)
    }
}

/// Two-sided tail P(|T| ≥ |t|) of Student's t with nu degrees of freedom: I_{ν/(ν+t²)}(ν/2, 1/2).
pub fn t_two_sided(t: f64, nu: f64) -> f64 {
    if t.is_nan() {
        return f64::NAN;
    }
    if t.is_infinite() {
        return 0.0;
    }
    if t == 0.0 {
        return 1.0;
    }
    let t2 = t * t;
    let (x, y) = (nu / (nu + t2), t2 / (nu + t2));
    let (lnx, lny) = (-libm::log1p(t2 / nu), -libm::log1p(nu / t2));
    ibeta_pair(nu / 2.0, 0.5, x, y, lnx, lny).0
}

/// Upper tail P(F ≥ f) of the F distribution with (d1, d2) degrees of freedom: I_{d2/(d2+d1 f)}(d2/2, d1/2).
pub fn f_upper(f: f64, d1: f64, d2: f64) -> f64 {
    if f.is_nan() {
        return f64::NAN;
    }
    if f <= 0.0 {
        return 1.0;
    }
    if f.is_infinite() {
        return 0.0;
    }
    let z = d1 * f;
    let (x, y) = (d2 / (d2 + z), z / (d2 + z));
    let (lnx, lny) = (-libm::log1p(z / d2), -libm::log1p(d2 / z));
    ibeta_pair(d2 / 2.0, d1 / 2.0, x, y, lnx, lny).0
}

/// The t value with two-sided tail probability q (0 < q < 1), i.e. tinv(1 − q/2, ν): zeroin on
/// ln P(|T| ≥ t) − ln q over a doubling bracket [0, t_hi]. Converges to the f64 resolution of t.
pub fn t_critical(q: f64, nu: f64) -> f64 {
    if !(q > 0.0 && q < 1.0) || !(nu > 0.0) {
        return f64::NAN;
    }
    let lq = libm::log(q);
    let g = |t: f64| libm::log(t_two_sided(t, nu)) - lq;
    let mut hi = 1.0f64;
    let mut ghi = g(hi);
    while ghi > 0.0 && hi < 1e300 {
        hi *= 2.0;
        ghi = g(hi);
    }
    let lo = hi / 2.0;
    let glo = if hi == 1.0 { g(0.0) } else { g(lo) };
    let a = if hi == 1.0 { 0.0 } else { lo };
    let mut f = |t: f64| -> Result<f64, Stop> { Ok(g(t)) };
    match zeroin(&mut f, a, hi, glo, ghi, 0.0, &|| Ok(())) {
        Ok(z) => z.x,
        Err(_) => f64::NAN,
    }
}

/// The t value with upper-tail probability q: P(T > t) = q (tinv(1 − q, ν)), through t_critical.
pub fn t_upper_quantile(q: f64, nu: f64) -> f64 {
    if q == 0.5 {
        0.0
    } else if q < 0.5 {
        t_critical(2.0 * q, nu)
    } else {
        -t_critical(2.0 * (1.0 - q), nu)
    }
}

// ---------------------------------------------------------------------------------------------------------
// v0.4.51: the distribution functions of stats.distribution.eval and stats.test.ttest.
//
// Every cumulative function returns the pair (lower, upper) = (P(X ≤ x), P(X > x)), each computed directly, so
// that a tail probability far below 1 keeps its relative accuracy (MATLAB's 'upper'). Discrete point masses and
// the Gamma / Poisson prefactor x^a e^{−x}/Γ(a + 1) follow Loader (2000): stirlerr and bd0, which avoid the
// cancellation of lgamma differences for large arguments.

const LN_SQRT_2PI: f64 = 0.918_938_533_204_672_7;

/// δ(n) = ln Γ(n + 1) − (n + ½) ln n + n − ln √(2π) (Stirling's error), n > 0.
pub fn stirlerr(n: f64) -> f64 {
    if n <= 15.0 {
        return libm::lgamma(n + 1.0) - (n + 0.5) * libm::log(n) + n - LN_SQRT_2PI;
    }
    let nn = n * n;
    (1.0 / 12.0 - (1.0 / 360.0 - (1.0 / 1260.0 - (1.0 / 1680.0 - 1.0 / (1188.0 * nn)) / nn) / nn) / nn) / n
}

/// bd0(x, m) = x ln(x/m) + m − x, computed without cancellation when x ≈ m (Loader 2000).
pub fn bd0(x: f64, m: f64) -> f64 {
    if (x - m).abs() < 0.1 * (x + m) {
        let v = (x - m) / (x + m);
        let mut s = (x - m) * v;
        let mut ej = 2.0 * x * v;
        let v2 = v * v;
        for j in 1..1000 {
            ej *= v2;
            let s1 = s + ej / (2 * j + 1) as f64;
            if s1 == s {
                return s1;
            }
            s = s1;
        }
        return s;
    }
    x * libm::log(x / m) + m - x
}

/// x^k e^{−λ}/Γ(k + 1) for real k ≥ 0 (the Poisson "mass" at k, Loader's dpois_raw).
pub fn dpois_raw(k: f64, lambda: f64) -> f64 {
    if lambda == 0.0 {
        return if k == 0.0 { 1.0 } else { 0.0 };
    }
    if k == 0.0 {
        return libm::exp(-lambda);
    }
    if k < 0.0 {
        return 0.0;
    }
    libm::exp(-stirlerr(k) - bd0(k, lambda)) / libm::sqrt(2.0 * std::f64::consts::PI * k)
}

/// Binomial point mass P(X = k), X ~ B(n, p), q = 1 − p given (Loader's dbinom_raw).
pub fn dbinom_raw(k: f64, n: f64, p: f64, q: f64) -> f64 {
    if p == 0.0 {
        return if k == 0.0 { 1.0 } else { 0.0 };
    }
    if q == 0.0 {
        return if k == n { 1.0 } else { 0.0 };
    }
    if k == 0.0 {
        return if n == 0.0 { 1.0 } else { libm::exp(n * libm::log1p(-p)) };
    }
    if k == n {
        return libm::exp(n * libm::log(p));
    }
    if k < 0.0 || k > n {
        return 0.0;
    }
    let lc = stirlerr(n) - stirlerr(k) - stirlerr(n - k) - bd0(k, n * p) - bd0(n - k, n * q);
    let lf = libm::log(2.0 * std::f64::consts::PI) + libm::log(k) + libm::log1p(-k / n);
    libm::exp(lc - 0.5 * lf)
}

/// Regularized incomplete gamma (P(a, x), Q(a, x)), a > 0, x ≥ 0: series for x < a + 1, Lentz continued fraction
/// otherwise (Numerical Recipes §6.2), with the prefactor x^a e^{−x}/Γ(a + 1) from dpois_raw.
pub fn gamma_pair(a: f64, x: f64) -> (f64, f64) {
    if x <= 0.0 {
        return (0.0, 1.0);
    }
    if x.is_infinite() {
        return (1.0, 0.0);
    }
    let front = dpois_raw(a, x); // x^a e^{−x}/Γ(a + 1)
    if x < a + 1.0 {
        // P = front · Σ_{n≥0} x^n / ((a+1)…(a+n))
        let (mut term, mut sum) = (1.0, 1.0);
        for n in 1..100_000 {
            term *= x / (a + n as f64);
            sum += term;
            if term <= sum * EPS / 2.0 {
                break;
            }
        }
        let p = front * sum;
        (p, 1.0 - p)
    } else {
        // Q = a·front · CF, CF = 1/(x+1−a− 1·(1−a)/(x+3−a− …))
        let tiny = 1e-300;
        let mut b = x + 1.0 - a;
        let mut c = 1.0 / tiny;
        let mut d = 1.0 / b;
        let mut h = d;
        for i in 1..100_000 {
            let an = -(i as f64) * (i as f64 - a);
            b += 2.0;
            d = an * d + b;
            if d.abs() < tiny {
                d = tiny;
            }
            c = b + an / c;
            if c.abs() < tiny {
                c = tiny;
            }
            d = 1.0 / d;
            let del = d * c;
            h *= del;
            if (del - 1.0).abs() <= 4.0 * EPS {
                break;
            }
        }
        let q = a * front * h; // x^a e^{−x}/Γ(a)·CF
        (1.0 - q, q)
    }
}

/// Standard normal (Φ(z), 1 − Φ(z)) through erfc.
pub fn norm_pair(z: f64) -> (f64, f64) {
    norm_pair_dw(z, 0.0)
}

/// z = (x − μ)/σ as an unevaluated sum z + zl (|zl| ≤ ulp(z)): the rounding of x − μ and of the division is kept.
/// In the tails the relative error of Φ is about z²·(relative error of z), 1.5e-13 at 36σ for a z rounded once;
/// carrying zl keeps it at a few ulp.
pub fn standardize(x: f64, mu: f64, sigma: f64) -> (f64, f64) {
    let d = x - mu;
    let bb = d - x;
    let d_lo = (x - (d - bb)) + (-mu - bb); // two_sum(x, −μ) error
    let z = d / sigma;
    let zl = (z.mul_add(-sigma, d) + d_lo) / sigma;
    if z.is_finite() { (z, zl) } else { (z, 0.0) }
}

// 1/√2 = R_HI + R_LO
const R_HI: f64 = std::f64::consts::FRAC_1_SQRT_2;
const R_LO: f64 = -4.833646656726457e-17;

/// (Φ(z + zl), 1 − Φ(z + zl)): erfc at the rounded argument a = (z + zl)/√2, corrected to first order for the
/// argument's rounding error d: erfc(a + d) ≈ erfc(a) − d·(2/√π)·e^(−a²).
pub fn norm_pair_dw(z: f64, zl: f64) -> (f64, f64) {
    if !z.is_finite() {
        return if z.is_nan() { (f64::NAN, f64::NAN) } else if z > 0.0 { (1.0, 0.0) } else { (0.0, 1.0) };
    }
    let a = z * R_HI;
    let d = z.mul_add(R_HI, -a) + z * R_LO + zl * R_HI; // (z + zl)/√2 − a
    let g = std::f64::consts::FRAC_2_SQRT_PI * libm::exp(-a * a);
    // upper: erfc(a + d)/2; lower: erfc(−a − d)/2
    (0.5 * (libm::erfc(-a) + d * g), 0.5 * (libm::erfc(a) - d * g))
}

/// Standard normal density at z + zl with z² carried in double word: e^(−z²/2)/√(2π) to a few ulp.
pub fn norm_pdf_dw(z: f64, zl: f64) -> f64 {
    if !z.is_finite() {
        return if z.is_nan() { f64::NAN } else { 0.0 };
    }
    let q = z * z;
    let qe = z.mul_add(z, -q) + 2.0 * z * zl; // (z + zl)² − q to first order
    // 1/√(2π) = 0.3989422804014327 (f64) — the low part −2.2e-17 is below the result's own rounding
    0.3989422804014327 * libm::exp(-0.5 * q) * (1.0 - 0.5 * qe)
}

/// Student t (P(T ≤ t), P(T > t)).
pub fn t_pair(t: f64, nu: f64) -> (f64, f64) {
    if t.is_infinite() {
        return if t > 0.0 { (1.0, 0.0) } else { (0.0, 1.0) };
    }
    if t == 0.0 {
        return (0.5, 0.5);
    }
    let half = 0.5 * t_two_sided(t, nu); // P(|T| ≥ |t|)/2
    if t > 0.0 { (1.0 - half, half) } else { (half, 1.0 - half) }
}

/// F (P(F ≤ f), P(F > f)) with (d1, d2) degrees of freedom.
pub fn f_pair(f: f64, d1: f64, d2: f64) -> (f64, f64) {
    if f <= 0.0 {
        return (0.0, 1.0);
    }
    if f.is_infinite() {
        return (1.0, 0.0);
    }
    let z = d1 * f;
    let (x, y) = (d2 / (d2 + z), z / (d2 + z));
    let (lnx, lny) = (-libm::log1p(z / d2), -libm::log1p(d2 / z));
    let (i, j) = ibeta_pair(d2 / 2.0, d1 / 2.0, x, y, lnx, lny); // I = upper tail
    (j, i)
}

/// Beta(a, b) (I_x(a, b), 1 − I_x(a, b)).
pub fn beta_pair(x: f64, a: f64, b: f64) -> (f64, f64) {
    if x <= 0.0 {
        return (0.0, 1.0);
    }
    if x >= 1.0 {
        return (1.0, 0.0);
    }
    ibeta_pair(a, b, x, 1.0 - x, libm::log(x), libm::log1p(-x))
}

/// Root of a monotone tail equation on the log scale: find x in (lo, hi) with ln tail(x) = ln target, where
/// `tail` decreases (upper tail) or increases (lower tail) with x. The bracket grows from `start` by doubling
/// the step until the sign changes (or the support end is reached), then zeroin to the f64 resolution of x.
pub fn tail_root(tail: &dyn Fn(f64) -> f64, increasing: bool, target: f64, start: f64, lo: f64, hi: f64) -> f64 {
    let lt = libm::log(target);
    let g = |x: f64| {
        let v = tail(x);
        let d = libm::log(v) - lt;
        if increasing { d } else { -d }
    };
    // g is increasing in x
    let (mut a, mut b) = (start, start);
    let mut step = start.abs().max(1.0);
    let mut ga = g(a);
    let mut gb = ga;
    let mut it = 0;
    while ga > 0.0 && it < 2000 {
        b = a;
        gb = ga;
        a = if lo.is_finite() { lo + (a - lo) / 2.0 } else { a - step };
        if lo.is_finite() && a - lo <= f64::MIN_POSITIVE {
            a = lo;
        }
        step *= 2.0;
        ga = g(a);
        it += 1;
        if a == lo {
            break;
        }
    }
    step = start.abs().max(1.0);
    while gb < 0.0 && it < 4000 {
        a = b;
        ga = gb;
        b = if hi.is_finite() { hi - (hi - b) / 2.0 } else { b + step };
        step *= 2.0;
        gb = g(b);
        it += 1;
        if hi.is_finite() && hi - b <= f64::EPSILON * hi.abs() {
            break;
        }
    }
    if ga == 0.0 {
        return a;
    }
    if gb == 0.0 {
        return b;
    }
    if !(ga < 0.0 && gb > 0.0) {
        return if ga >= 0.0 { a } else { b };
    }
    let mut f = |x: f64| -> Result<f64, Stop> { Ok(g(x)) };
    match zeroin(&mut f, a, b, ga, gb, 0.0, &|| Ok(())) {
        Ok(z) => z.x,
        Err(_) => f64::NAN,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn known_values() {
        // t with 1 dof is Cauchy: P(|T| ≥ 1) = 1/2; critical value for q = 0.05 is tan(π/2·0.95)
        assert!((t_two_sided(1.0, 1.0) - 0.5).abs() < 1e-15);
        let tc = t_critical(0.05, 1.0);
        assert!((tc - (std::f64::consts::FRAC_PI_2 * 0.95).tan()).abs() < 1e-12 * tc, "{tc}");
        // t with 2 dof: P(|T| ≥ t) = 1 − t/sqrt(2 + t²)
        for t in [0.3f64, 1.7, 25.0] {
            let s = (2.0 + t * t).sqrt();
            let want = 2.0 / (s * (s + t)); // = 1 − t/sqrt(2 + t²) without cancellation
            assert!((t_two_sided(t, 2.0) - want).abs() < 4e-15 * want.max(1e-3), "{t}");
        }
        // large dof approaches the normal: 1.959963984540054 for q = 0.05
        assert!((t_critical(0.05, 1e7) - 1.959963984540054).abs() < 1e-6);
        // F(2, d2): P(F ≥ f) = (1 + 2f/d2)^(−d2/2)
        for (f, d2) in [(0.5f64, 3.0f64), (4.0, 10.0), (30.0, 7.0)] {
            let want: f64 = (1.0 + 2.0 * f / d2).powf(-d2 / 2.0);
            assert!((f_upper(f, 2.0, d2) - want).abs() < 1e-14 * want, "{f} {d2}");
        }
    }
}
