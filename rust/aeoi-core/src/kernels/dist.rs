//! Student t and F distributions through the regularized incomplete beta function (v0.4.50, for regress and
//! later fitlm / corrcoef p-values). Pure f64 on aeoi-libm (lgamma, log, exp, log1p): bitwise on every platform.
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
