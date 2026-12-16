//! Jacobi elliptic functions and complete elliptic integrals for the elliptic-filter
//! prototype (spec 11.5, kernel `ellipfn`, v0.4.66).
//!
//! Real modulus m in [0, 1): K(m) and K(1-m) via the arithmetic–geometric mean;
//! sn/cn/dn via theta series; the degree equation and the inverse sc used by the
//! elliptic analog prototype follow Orfanidis's lecture notes (the same construction as
//! scipy.signal.ellipap). Every transcendental call goes to the bundled libm.
use crate::lti::C64;
use aeoi_libm::libm;

const THETA_TERMS: usize = 200;
const LANDEN_MAX: usize = 10;

fn csqrt(z: C64) -> C64 {
    let (a, b) = (z.re, z.im);
    if a == 0.0 && b == 0.0 {
        return C64::new(0.0, b);
    }
    let r = libm::hypot(a, b);
    if a >= 0.0 {
        let t = libm::sqrt((r + a) / 2.0);
        C64::new(t, b / (2.0 * t))
    } else {
        let t = libm::sqrt((r - a) / 2.0);
        C64::new(b.abs() / (2.0 * t), t.copysign(b))
    }
}

fn cln(z: C64) -> C64 {
    C64::new(libm::log(libm::hypot(z.re, z.im)), libm::atan2(z.im, z.re))
}

fn casin(z: C64) -> C64 {
    let i = C64::new(0.0, 1.0);
    -i * cln(i * z + csqrt(C64::new(1.0, 0.0) - z * z))
}

/// Complete elliptic integral of the first kind K(m), 0 ≤ m < 1.
pub fn ellipk(m: f64) -> f64 {
    if m < 0.0 || m.is_nan() {
        return f64::NAN;
    }
    if m == 0.0 {
        return std::f64::consts::FRAC_PI_2;
    }
    if m >= 1.0 {
        return f64::INFINITY;
    }
    let mut a = 1.0f64;
    let mut b = libm::sqrt(1.0 - m);
    for _ in 0..64 {
        let na = 0.5 * (a + b);
        let nb = libm::sqrt(a * b);
        a = na;
        b = nb;
        if (a - b).abs() <= 1e-16 * a {
            break;
        }
    }
    std::f64::consts::FRAC_PI_2 / (0.5 * (a + b))
}

/// K(1−m), computed from m directly so tiny m does not lose the complement.
pub fn ellipkm1(m: f64) -> f64 {
    if m <= 0.0 {
        return f64::INFINITY;
    }
    if m >= 1.0 {
        return std::f64::consts::FRAC_PI_2;
    }
    let mut a = 1.0f64;
    let mut b = libm::sqrt(m);
    for _ in 0..64 {
        let na = 0.5 * (a + b);
        let nb = libm::sqrt(a * b);
        a = na;
        b = nb;
        if (a - b).abs() <= 1e-16 * a {
            break;
        }
    }
    std::f64::consts::FRAC_PI_2 / (0.5 * (a + b))
}

fn powi(x: f64, k: usize) -> f64 {
    let mut r = 1.0;
    for _ in 0..k {
        r *= x;
    }
    r
}

/// Jacobi elliptic sn(u, m), cn(u, m), dn(u, m) for real u and modulus m in [0, 1].
pub fn ellipj(u: f64, m: f64) -> (f64, f64, f64) {
    if m <= 0.0 {
        return (libm::sin(u), libm::cos(u), 1.0);
    }
    if m >= 1.0 {
        let ch = libm::cosh(u);
        let th = libm::tanh(u);
        return (th, 1.0 / ch, 1.0 / ch);
    }
    let k = ellipk(m);
    let kp = ellipkm1(m);
    let q = libm::exp(-std::f64::consts::PI * kp / k);
    let q14 = libm::sqrt(libm::sqrt(q));
    let v = std::f64::consts::PI * u / (2.0 * k);
    let mut t20 = 0.0f64;
    let mut t30 = 1.0f64;
    let mut t40 = 1.0f64;
    let mut t1 = 0.0f64;
    let mut t2 = 0.0f64;
    let mut t3 = 1.0f64;
    let mut t4 = 1.0f64;
    for n in 0..THETA_TERMS {
        let nn = n as f64;
        let qn2 = powi(q, n * n);
        t20 += powi(q, n * (n + 1));
        if n >= 1 {
            t30 += 2.0 * qn2;
            t40 += 2.0 * if n % 2 == 0 { qn2 } else { -qn2 };
        }
        let qhalf = powi(q, n * (n + 1)) * q14; // q^{(n+1/2)^2} = q^{1/4} q^{n(n+1)}
        let sign = if n % 2 == 0 { 1.0 } else { -1.0 };
        let ang = (2 * n + 1) as f64 * v;
        t1 += 2.0 * sign * qhalf * libm::sin(ang);
        t2 += 2.0 * qhalf * libm::cos(ang);
        if n >= 1 {
            t3 += 2.0 * qn2 * libm::cos(2.0 * nn * v);
            t4 += 2.0 * if n % 2 == 0 { qn2 } else { -qn2 } * libm::cos(2.0 * nn * v);
        }
    }
    let t20 = 2.0 * q14 * t20;
    let sn = (t30 / t20) * (t1 / t4);
    let cn = (t40 / t20) * (t2 / t4);
    let dn = (t40 / t30) * (t3 / t4);
    (sn, cn, dn)
}

/// Solve n·K(m)/K'(m) = K(m1)/K'(m1) for m (Orfanidis eq. 49).
pub fn ellipdeg(n: usize, m1: f64) -> f64 {
    let k1 = ellipk(m1);
    let k1p = ellipkm1(m1);
    let q1 = libm::exp(-std::f64::consts::PI * k1p / k1);
    let q = libm::pow(q1, 1.0 / n as f64);
    let mut num = 0.0f64;
    for i in 0..=7usize {
        num += powi(q, i * (i + 1));
    }
    let mut den = 1.0f64;
    for i in 1..=8usize {
        den += 2.0 * powi(q, i * i);
    }
    let ratio = num / den;
    16.0 * q * ratio * ratio * ratio * ratio
}

fn arc_jac_sn(w: C64, m: f64) -> C64 {
    if m <= 0.0 {
        return casin(w);
    }
    let k = libm::sqrt(m);
    if k >= 1.0 {
        // atanh(w) = 0.5 ln((1+w)/(1-w))
        return 0.5 * cln((C64::new(1.0, 0.0) + w) / (C64::new(1.0, 0.0) - w));
    }
    let mut ks = vec![k];
    for _ in 0..LANDEN_MAX {
        let kn = *ks.last().unwrap();
        let kp = csqrt((C64::new(1.0 - kn, 0.0)) * (C64::new(1.0 + kn, 0.0)));
        let next = (1.0 - kp) / (1.0 + kp);
        ks.push(next.re);
        if next.re == 0.0 {
            break;
        }
    }
    let mut kap = 1.0f64;
    for &x in &ks[1..] {
        kap *= 1.0 + x;
    }
    let kk = kap * std::f64::consts::FRAC_PI_2;
    let mut wns = vec![w];
    for i in 0..ks.len().saturating_sub(1) {
        let kn = ks[i];
        let knext = ks[i + 1];
        let wn = *wns.last().unwrap();
        let kx = C64::new(kn, 0.0) * wn;
        let comp = csqrt((C64::new(1.0, 0.0) - kx) * (C64::new(1.0, 0.0) + kx));
        let next = 2.0 * wn / ((C64::new(1.0 + knext, 0.0)) * (C64::new(1.0, 0.0) + comp));
        wns.push(next);
    }
    let last = *wns.last().unwrap();
    kk * (2.0 / std::f64::consts::PI) * casin(last)
}

/// Real inverse sc: solve w = sc(z, 1−m) for z (Orfanidis eq. 56).
pub fn arc_jac_sc1(w: f64, m: f64) -> f64 {
    let zc = arc_jac_sn(C64::new(0.0, w), m);
    zc.im
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn k_values() {
        assert!((ellipk(0.0) - std::f64::consts::FRAC_PI_2).abs() < 1e-15);
        assert!((ellipk(0.5) - 1.8540746773013719).abs() < 1e-14);
        assert!((ellipkm1(0.5) - 1.8540746773013719).abs() < 1e-14);
    }
    #[test]
    fn jacobi_quarter_period() {
        let m = 0.5;
        let k = ellipk(m);
        let (s, c, d) = ellipj(k, m);
        assert!((s - 1.0).abs() < 1e-14);
        assert!(c.abs() < 1e-14);
        assert!((d - (1.0 - m).sqrt()).abs() < 1e-14);
        let (s0, c0, d0) = ellipj(0.0, m);
        assert!(s0.abs() < 1e-15 && (c0 - 1.0).abs() < 1e-15 && (d0 - 1.0).abs() < 1e-15);
    }
    #[test]
    fn degree_and_inverse() {
        let m = ellipdeg(5, 2.5895e-5);
        assert!((m - 0.6733169).abs() < 1e-5);
        let r = arc_jac_sc1(1.0 / 0.5088, 0.000258);
        assert!(r.is_finite() && r > 0.0);
    }
}
