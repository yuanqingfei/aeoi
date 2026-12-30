//! Exact spectral and polynomial root certificates for stored binary64 inputs.
//! No second floating-point eigensolver. The Gram matrix is formed in integers.
use crate::lti::C64;
use num_bigint::BigInt as Z;
use num_rational::BigRational as Q;
use num_traits::{One, Signed, Zero};

type Check = Result<bool, &'static str>;
fn rational(x: f64) -> Result<Q, &'static str> {
    Q::from_float(x).ok_or("non_finite")
}

// Faddeev-LeVerrier, coefficients in descending order. Division is exact.
fn polynomial(a: &[Z], n: usize) -> Vec<Z> {
    let mut b = a.to_vec();
    let mut p = vec![Z::one()];
    for k in 1..=n {
        let c = -(0..n).map(|i| &b[i * n + i]).sum::<Z>() / k;
        for i in 0..n {
            b[i * n + i] += &c;
        }
        p.push(c);
        if k < n {
            b = (0..n * n)
                .map(|ij| {
                    (0..n)
                        .map(|l| &a[ij / n * n + l] * &b[l * n + ij % n])
                        .sum()
                })
                .collect();
        }
    }
    p
}

// Coefficients in ascending order of q^n p((x+iy+z)/q), by Horner.
fn shift(p: &[Z], x: &Z, y: &Z, q: &Z) -> Vec<(Z, Z)> {
    let mut out = vec![(p[0].clone(), Z::zero())];
    let mut scale = Z::one();
    for c in &p[1..] {
        scale *= q;
        out.push((Z::zero(), Z::zero()));
        for j in (0..out.len()).rev() {
            let (a, b) = &out[j];
            let (mut re, mut im) = (a * x - b * y, a * y + b * x);
            if j > 0 {
                re += &out[j - 1].0;
                im += &out[j - 1].1;
            } else {
                re += c * &scale;
            }
            out[j] = (re, im);
        }
    }
    out
}

// For real-rooted p, Descartes' rule counts positive roots exactly.
// Count roots strictly below and equal to t, retaining multiplicities.
fn counts(p: &[Z], t: &Q) -> (usize, usize) {
    let c = shift(p, t.numer(), &Z::zero(), t.denom());
    let equal = c.iter().take_while(|v| v.0.is_zero()).count();
    let mut prev = None;
    let mut above = 0;
    for (v, _) in c {
        if v.is_zero() {
            continue;
        }
        let sign = v.is_positive();
        if prev == Some(!sign) {
            above += 1;
        }
        prev = Some(sign);
    }
    (p.len() - 1 - above - equal, equal)
}

fn real_spectrum(p: &[Z], values: &[Q], t: &Q, squared: bool) -> Check {
    // For t<1, admissible intervals have ordered endpoints. A feasible
    // bijection exists iff the sorted pairing works.
    for (i, v) in values.iter().enumerate() {
        let mut lo = v / (Q::one() + t);
        let mut hi = v / (Q::one() - t);
        if lo > hi {
            std::mem::swap(&mut lo, &mut hi);
        }
        if squared {
            lo = &lo * &lo;
            hi = &hi * &hi;
        }
        if counts(p, &lo).0 > i {
            return Ok(false);
        }
        let (below, equal) = counts(p, &hi);
        if below + equal <= i {
            return Ok(false);
        }
    }
    Ok(true)
}

// Rouché: strict dominance of term k certifies k roots in the open disk.
// Use rational lower/upper bounds for the complex moduli.
fn dominates(c: &[(Z, Z)], radius: &Q, k: usize) -> bool {
    let mut lhs = Z::zero();
    let mut rhs = Z::zero();
    let mut power = Z::one();
    for (j, (a, b)) in c.iter().enumerate() {
        lhs *= radius.denom();
        rhs *= radius.denom();
        if j == k {
            lhs += a.abs().max(b.abs()) * &power;
        } else {
            rhs += (a.abs() + b.abs()) * &power;
        }
        power *= radius.numer();
    }
    lhs > rhs
}

fn complex_spectrum(p: &[Z], values: &[(Q, Q)], t: &Q) -> Check {
    let mut disks: Vec<(&Q, &Q, Q)> = Vec::new();
    let mut unresolved = false;
    for (i, (x, y)) in values.iter().enumerate() {
        if values[..i].contains(&values[i]) {
            continue;
        }
        let multiplicity = values.iter().filter(|v| *v == &values[i]).count();
        let q = x.denom().max(y.denom()); // powers of two
        let c = shift(
            p,
            &(x.numer() * (q / x.denom())),
            &(y.numer() * (q / y.denom())),
            q,
        );
        let exact = c
            .iter()
            .take_while(|(a, b)| a.is_zero() && b.is_zero())
            .count();
        let mut radius = Q::zero();
        if exact < multiplicity {
            if t.is_zero() || (x.is_zero() && y.is_zero()) {
                return Ok(false);
            }
            // Every matching root must be in the outer disk. Every root
            // in the inner disk satisfies the requested relative target.
            let outer = (x.abs() + y.abs()) * t / (Q::one() - t);
            if dominates(&c, &(&outer * q), 0) {
                return Ok(false);
            }
            radius = x.abs().max(y.abs()) * t / (Q::one() + t);
            if !dominates(&c, &(&radius * q), multiplicity) {
                unresolved = true;
            }
        }
        for (u, v, r) in &disks {
            let dx = x - *u;
            let dy = y - *v;
            let sum = &radius + r;
            if &dx * &dx + &dy * &dy <= &sum * &sum {
                unresolved = true;
            }
        }
        disks.push((x, y, radius));
    }
    if unresolved {
        Err("unresolved_disks")
    } else {
        Ok(true)
    }
}

/// Coefficients in descending order after stripping leading zeros. Scaling
/// all dyadic coefficients by a common denominator preserves the exact roots.
pub fn assess_roots(p: &[f64], roots: &[C64], target: f64) -> Check {
    if p.len() != roots.len() + 1 || p[0] == 0. || target < 0. {
        return Err("invalid_input");
    }
    if roots.is_empty() {
        return Err("no_roots");
    }
    if roots.len() > 16 {
        return Err("degree_limit");
    }
    if target >= 1. {
        return Err("target_outside_certificate");
    }
    let t = rational(target)?;
    let zeros = p.iter().rev().take_while(|&&v| v == 0.).count();
    let mut values = Vec::new();
    for v in roots {
        let pair = (rational(v.re)?, rational(v.im)?);
        if !pair.0.is_zero() || !pair.1.is_zero() {
            values.push(pair);
        }
    }
    // For t < 1 a zero can only be paired with another zero.
    if roots.len() - values.len() != zeros {
        return Ok(false);
    }
    if values.is_empty() {
        return Ok(true);
    }
    let coeffs = p[..p.len() - zeros]
        .iter()
        .map(|&v| rational(v))
        .collect::<Result<Vec<_>, _>>()?;
    let scale = coeffs.iter().map(Q::denom).max().unwrap();
    let integers: Vec<_> = coeffs
        .iter()
        .map(|v| v.numer() * (scale / v.denom()))
        .collect();
    if values.len() == 1 {
        // Includes the equality boundary, which strict disk tests cannot prove.
        let root = -&coeffs[1] / &coeffs[0];
        let dx = &values[0].0 - &root;
        let dy = &values[0].1;
        let radius = t * root;
        return Ok(&dx * &dx + dy * dy <= &radius * &radius);
    }
    complex_spectrum(&integers, &values, &t)
}

/// Values only. An error means that the available certificate is inconclusive.
pub fn assess_spectrum(
    a: &[f64],
    m: usize,
    n: usize,
    values: &[C64],
    svd: bool,
    target: f64,
) -> Check {
    if m.max(n) > 16 {
        return Err("dimension_limit");
    }
    let d = m.min(n);
    if d == 0 || a.len() != m * n || values.len() != d || (!svd && m != n) || target < 0. {
        return Err("invalid_input");
    }
    let t = rational(target)?;
    if target >= 1. {
        return Err("target_outside_certificate");
    }
    let entries = a
        .iter()
        .map(|v| rational(*v))
        .collect::<Result<Vec<_>, _>>()?;
    let scale = entries.iter().map(Q::denom).max().unwrap();
    let a: Vec<Z> = entries
        .iter()
        .map(|v| v.numer() * (scale / v.denom()))
        .collect();
    let mut vals = Vec::new();
    for v in values {
        vals.push((rational(v.re)? * scale, rational(v.im)? * scale));
    }
    let matrix = if svd {
        let entry = |k: usize, i: usize| if m >= n { &a[k * n + i] } else { &a[i * n + k] };
        (0..d * d)
            .map(|ij| {
                (0..m.max(n))
                    .map(|k| entry(k, ij / d) * entry(k, ij % d))
                    .sum()
            })
            .collect()
    } else {
        a
    };
    let p = polynomial(&matrix, d);
    if svd || (0..d * d).all(|ij| matrix[ij] == matrix[ij % d * d + ij / d]) {
        if vals
            .iter()
            .any(|(x, y)| !y.is_zero() || (svd && x.is_negative()))
        {
            return Err("unexpected_value_type");
        }
        let mut real: Vec<_> = vals.into_iter().map(|v| v.0).collect();
        real.sort();
        real_spectrum(&p, &real, &t, svd)
    } else {
        complex_spectrum(&p, &vals, &t)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn polynomial_scaling_zero_and_multiplicity() {
        for scale in [-3., 0.125, 1e-200, 1e200] {
            let p = [scale, -2. * scale, scale, 0., 0.];
            assert_eq!(assess_roots(&p, &real(&[1., 0., 0., 1.]), 0.), Ok(true));
            assert_eq!(
                assess_roots(&p, &real(&[1., 0., 1e-300, 1.]), 0.1),
                Ok(false)
            );
            assert_eq!(assess_roots(&p, &real(&[1., 0., 0., 2.]), 1e-8), Ok(false));
        }
        assert_eq!(assess_roots(&[2., 0., 0.], &real(&[0., 0.]), 0.), Ok(true));
        assert_eq!(assess_roots(&[2., -4.], &real(&[2.5]), 0.25), Ok(true));
        assert_eq!(assess_roots(&[2., -4.], &real(&[2.5]), 0.24), Ok(false));
        assert_eq!(assess_roots(&[2.], &[], 0.), Err("no_roots"));
        assert_eq!(
            assess_roots(&[1.; 18], &real(&[1.; 17]), 0.1),
            Err("degree_limit")
        );
        assert_eq!(
            assess_roots(&[1., -3., 2.], &real(&[1., 1.]), 0.),
            Ok(false)
        );
    }
    fn real(v: &[f64]) -> Vec<C64> {
        v.iter().map(|&x| C64::new(x, 0.)).collect()
    }

    #[test]
    fn sorted_intervals_include_endpoints_and_multiplicity() {
        let a = [-2., 0., 0., 0., 2., 0., 0., 0., 2.];
        let test = |v: &[f64], t| assess_spectrum(&a, 3, 3, &real(v), false, t);
        assert_eq!(test(&[2., -2., 2.], 0.), Ok(true));
        assert_eq!(test(&[-2.5, 1.5, 2.5], 0.25), Ok(true));
        assert_eq!(test(&[-2.5, 1.5, 2.5], 0.24), Ok(false));
        assert_eq!(test(&[-2., -2., 2.], 1e-8), Ok(false));
        assert_eq!(test(&[-2., 2., 2.], 1.), Err("target_outside_certificate"));
    }
    #[test]
    fn rectangular_zero_and_scale() {
        for (m, n) in [(2, 3), (3, 2)] {
            for x in [1e-200, 2., 1e200] {
                let a = [x, 0., 0., 0., 0., 0.];
                assert_eq!(
                    assess_spectrum(&a, m, n, &real(&[x, 0.]), true, 0.),
                    Ok(true)
                );
                assert_eq!(
                    assess_spectrum(&a, m, n, &real(&[x, 1e-300]), true, 0.1),
                    Ok(false)
                );
            }
        }
        assert_eq!(
            assess_spectrum(&[1., 1.], 2, 1, &real(&[2f64.sqrt()]), true, 0.),
            Ok(false)
        );
    }
    #[test]
    fn general_disks_and_exact_multiplicity() {
        let a = [0., -2., 1., 0.];
        let test =
            |x: f64, t| assess_spectrum(&a, 2, 2, &[C64::new(0., x), C64::new(0., -x)], false, t);
        assert_eq!(test(2f64.sqrt(), 1e-8), Ok(true));
        assert_eq!(test(2f64.sqrt(), 1e-20), Ok(false));
        assert_eq!(test(2., 0.), Ok(false));
        assert_eq!(
            assess_spectrum(&[2., 1., 0., 2.], 2, 2, &real(&[2., 2.]), false, 0.),
            Ok(true)
        );
        assert_eq!(
            assess_spectrum(
                &[2., 1., 0., 2.],
                2,
                2,
                &real(&[2., 2. + 1e-12]),
                false,
                1e-6
            ),
            Err("unresolved_disks")
        );
    }
}
