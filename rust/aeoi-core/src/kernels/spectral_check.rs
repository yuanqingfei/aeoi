//! Exact spectral and polynomial root certificates for stored binary64 inputs.
//! No second floating-point eigensolver. The Gram matrix is formed in integers.
use crate::kernels::AccuracyReview;
use crate::lti::C64;
use num_bigint::BigInt as Z;
use num_rational::BigRational as Q;
use num_traits::{One, Signed, Zero};

mod structured;
pub mod stability;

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

fn real_spectrum(factors: &[Vec<Z>], values: &[Q], t: &Q, squared: bool) -> Check {
    // Add counts over factors before testing the global order statistic.
    let count = |at: &Q| {
        factors
            .iter()
            .map(|p| counts(p, at))
            .fold((0, 0), |(a, b), (c, d)| (a + c, b + d))
    };
    ordered_spectrum(values, t, squared, count)
}

fn ordered_spectrum(
    values: &[Q],
    t: &Q,
    squared: bool,
    count: impl Fn(&Q) -> (usize, usize),
) -> Check {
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
        if count(&lo).0 > i {
            return Ok(false);
        }
        let (below, equal) = count(&hi);
        if below + equal <= i {
            return Ok(false);
        }
    }
    Ok(true)
}

// Both endpoints have the same implicit factor 2^-128 in tight mode.
// Integer square roots give outward bounds even for subnormal inputs.
fn modulus(a: &Z, b: &Z, tight: bool) -> (Z, Z) {
    if !tight {
        return (a.abs().max(b.abs()), a.abs() + b.abs());
    }
    let n = (a * a + b * b) << 256usize;
    let lo = n.sqrt();
    let hi = if &lo * &lo == n { lo.clone() } else { &lo + 1 };
    (lo, hi)
}

// Rouché: strict dominance of term k certifies k roots in the open disk.
// Use rational lower/upper bounds for the complex moduli.
fn dominates(c: &[(Z, Z)], radius: &Q, k: usize, tight: bool) -> bool {
    let mut lhs = Z::zero();
    let mut rhs = Z::zero();
    let mut power = Z::one();
    for (j, (a, b)) in c.iter().enumerate() {
        lhs *= radius.denom();
        rhs *= radius.denom();
        let (lo, hi) = modulus(a, b, tight);
        if j == k {
            lhs += lo * &power;
        } else {
            rhs += hi * &power;
        }
        power *= radius.numer();
    }
    lhs > rhs
}

// Test L + K sqrt(d) <= 0 without rounding, squaring only after
// separating signs. Each permutation consumes both roots exactly once.
fn quadratic(p: &[Z], values: &[(Q, Q)], t: &Q) -> bool {
    let h = Q::new(-&p[1], &p[0] * 2);
    let delta = &h * &h - Q::new(p[2].clone(), p[0].clone());
    let d = delta.abs();
    let t2 = t * t;
    let fits = |i: usize, plus: bool| {
        let (x, y) = &values[i];
        let dx = x - &h;
        let l = &dx * &dx + y * y + &d - &t2 * (&h * &h + &d);
        let axis = if delta.is_negative() {
            y.clone()
        } else {
            dx + &t2 * &h
        };
        let k = axis * Z::from(if plus { -2 } else { 2 });
        if k.is_zero() || d.is_zero() {
            !l.is_positive()
        } else if k.is_positive() {
            !l.is_positive() && &l * &l >= &k * &k * &d
        } else {
            !l.is_positive() || &l * &l <= &k * &k * &d
        }
    };
    (fits(0, true) && fits(1, false)) || (fits(1, true) && fits(0, false))
}

fn complex_spectrum(review: &mut AccuracyReview, p: &[Z], values: &[(Q, Q)], t: &Q) -> Check {
    match disk_test(p, values, t, false) {
        Err("unresolved_disks") if review.escalate("unresolved_disks") => {
            if values.len() == 2 {
                Ok(quadratic(p, values, t))
            } else {
                disk_test(p, values, t, true)
            }
        }
        result => result,
    }
}

fn disk_test(p: &[Z], values: &[(Q, Q)], t: &Q, tight: bool) -> Check {
    let mut disks: Vec<(&Q, &Q, Q)> = Vec::new();
    let mut unresolved = false;
    for (i, (x, y)) in values.iter().enumerate() {
        if values[..i].contains(&values[i]) {
            continue;
        }
        let multiplicity = values.iter().filter(|v| *v == &values[i]).count();
        let q = x.denom().max(y.denom()); // powers of two
        let re = x.numer() * (q / x.denom());
        let im = y.numer() * (q / y.denom());
        let c = shift(p, &re, &im, q);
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
            let (lo, hi) = modulus(&re, &im, tight);
            let scale = if tight { q << 128usize } else { q.clone() };
            let outer = Q::new(hi, scale.clone()) * t / (Q::one() - t);
            if dominates(&c, &(&outer * q), 0, tight) {
                return Ok(false);
            }
            radius = Q::new(lo, scale) * t / (Q::one() + t);
            if !dominates(&c, &(&radius * q), multiplicity, tight) {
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

// Outward bounds for |c_j| share a common factor. Strict dominance of
// one term certifies its index as the root count, including multiplicity.
// A failed test says nothing about the number of roots.
fn disk_count(bounds: &[(Z, Z)], radius: &Q) -> Option<usize> {
    let mut power = radius.denom().pow((bounds.len() - 1) as u32);
    let mut total = Z::zero();
    let mut best = (0, Z::zero(), Z::zero());
    for (j, (lo, hi)) in bounds.iter().enumerate() {
        let lower = lo * &power;
        let upper = hi * &power;
        total += &upper;
        if lower > best.1 {
            best = (j, lower, upper);
        }
        if j + 1 < bounds.len() {
            power = (power / radius.denom()) * radius.numer();
        }
    }
    (best.1 + best.2 > total).then_some(best.0)
}

fn distance2(a: &(Q, Q), b: &(Q, Q)) -> Q {
    let x = &a.0 - &b.0;
    let y = &a.1 - &b.1;
    &x * &x + &y * &y
}

// Count roots around each distinct returned value. Every chosen inner
// disk must accept every candidate assigned to it, and chosen disks must
// be disjoint. Greedy packing may abstain, never reject on packing failure.
fn cluster_disks(p: &[Z], values: &[(Q, Q)], t: &Q) -> Check {
    if t.is_zero() {
        return Err("unresolved_disks");
    }
    let mut used = vec![false; values.len()];
    let mut selected: Vec<(usize, Q)> = Vec::new();
    // A conjugate pair may straddle a real multiple root. Try the exact
    // midpoint as an extra center, never as a replacement for either value.
    let mut centers = values.to_vec();
    for (x, y) in values {
        if y.is_positive() && *y <= t * x.abs() && values.contains(&(x.clone(), -y)) {
            centers.push((x.clone(), Q::zero()));
        }
    }
    for (i, center) in centers.iter().enumerate() {
        if centers[..i].contains(center) {
            continue;
        }
        let (x, y) = center;
        let q = x.denom().max(y.denom());
        let re = x.numer() * (q / x.denom());
        let im = y.numer() * (q / y.denom());
        let bounds: Vec<_> = shift(p, &re, &im, q)
            .iter()
            .map(|(a, b)| modulus(a, b, true))
            .collect();
        let (lo, hi) = modulus(&re, &im, true);
        let scale = q << 128usize;
        let lower = Q::new(lo, scale.clone()) * t;
        let upper = Q::new(hi, scale) * t;
        let distances: Vec<_> = values.iter().map(|z| distance2(center, z)).collect();

        // If |z-c| <= (1-t)R - t|c|, every possible match for z lies
        // within R of c. Too few roots there rules out any bijection.
        let mut outer = &upper / (Q::one() - t);
        for _ in 0..5 {
            let margin = (Q::one() - t) * &outer - &upper;
            let cutoff = &margin * &margin;
            let need = distances.iter().filter(|d| **d <= cutoff).count();
            if need > 1 && disk_count(&bounds, &(&outer * q)).is_some_and(|n| n < need) {
                return Ok(false);
            }
            outer *= Z::from(2);
        }
        if used.get(i) == Some(&true) {
            continue;
        }
        // If |z-c| <= t|c| - (1+t)R, all roots inside the disk
        // satisfy z's target. Try smaller nested disks for close groups.
        let mut radius = &lower / (Q::one() + t);
        for _ in 0..9 {
            if selected.iter().all(|(j, r)| {
                let sum = &radius + r;
                distance2(center, &centers[*j]) > &sum * &sum
            }) {
                if let Some(count) = disk_count(&bounds, &(&radius * q)) {
                    let margin = &lower - (Q::one() + t) * &radius;
                    let cutoff = &margin * &margin;
                    let eligible: Vec<_> = (0..values.len())
                        .filter(|&j| !used[j] && distances[j] <= cutoff)
                        .collect();
                    if count > 0 && eligible.len() == count {
                        for j in eligible {
                            used[j] = true;
                        }
                        selected.push((i, radius));
                        break;
                    }
                }
            }
            radius /= Z::from(2);
        }
    }
    if used.iter().all(|&v| v) {
        Ok(true)
    } else {
        Err("unresolved_disks")
    }
}

/// Coefficients in descending order after stripping leading zeros. Scaling
/// all dyadic coefficients by a common denominator preserves the exact roots.
pub fn assess_roots(p: &[f64], roots: &[C64], target: f64) -> Check {
    review_roots(p, roots, target, &mut AccuracyReview::default())
}

pub fn review_roots(p: &[f64], roots: &[C64], target: f64, review: &mut AccuracyReview) -> Check {
    review.root_proof = None;
    if p.len() != roots.len() + 1 || p[0] == 0. || target < 0. {
        return Err("invalid_input");
    }
    if roots.is_empty() {
        return Err("no_roots");
    }
    let n = roots.len();
    let inputs = || {
        p.iter()
            .copied()
            .chain(roots.iter().flat_map(|v| [v.re, v.im]))
    };
    let stride = match review.admit(n, "degree_limit", || 24 * n.pow(3), inputs()) {
        Err("work_budget") => {
            let terms = p.iter().filter(|&&v| v != 0.).count();
            if terms <= 4 {
                review.admit(n, "degree_limit", || 24 * n * n * terms, inputs())?;
                1
            } else if terms == 5 && n % 4 == 0 && p.iter().step_by(n / 4).all(|&v| v != 0.) {
                // Q(z^k): share z^k across the four nonconstant powers.
                review.admit(n, "degree_limit", || 48 * n * n, inputs())?;
                n / 4
            } else {
                return Err("work_budget");
            }
        }
        result => {
            result?;
            0
        }
    };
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
    if stride != 0 {
        let result = structured::sparse(&integers, &values, &t, stride);
        if result.is_ok() {
            review.root_proof = Some(if stride == 1 {
                "sparse_disks"
            } else {
                "quartic_power_disks"
            });
        }
        return result;
    }
    let extended = review.trigger().is_some();
    let initial = complex_spectrum(review, &integers, &values, &t);
    if initial != Err("unresolved_disks") || !review.enabled {
        return initial;
    }
    // A size escalation has already consumed the single retry. Permit a
    // bounded certificate inside it, without opening an unbounded retry loop.
    let mut refinement = AccuracyReview::automatic();
    if refinement
        .charge(
            roots.len(),
            "degree_limit",
            || 64 * roots.len().pow(3),
            p.iter()
                .copied()
                .chain(roots.iter().flat_map(|v| [v.re, v.im])),
        )
        .is_err()
    {
        return initial;
    }
    if extended {
        if values.len() == 2 {
            review.root_proof = Some("exact_quadratic");
            return Ok(quadratic(&integers, &values, &t));
        }
        if let Ok(met) = disk_test(&integers, &values, &t, true) {
            review.root_proof = Some("tight_disks");
            return Ok(met);
        }
    }
    let result = cluster_disks(&integers, &values, &t);
    if result.is_ok() {
        review.root_proof = Some("cluster_count");
    }
    result
}

fn gram(a: &[Z], m: usize, n: usize) -> Vec<Z> {
    let d = m.min(n);
    let entry = |k: usize, i: usize| if m >= n { &a[k * n + i] } else { &a[i * n + k] };
    (0..d * d)
        .map(|ij| {
            (0..m.max(n))
                .map(|k| entry(k, ij / d) * entry(k, ij % d))
                .sum()
        })
        .collect()
}

/// Count singular values strictly above and exactly at the stored cutoff.
/// The effective default cutoff is fixed, not recomputed from a new SVD.
pub fn cutoff_rank(
    a: &[f64],
    m: usize,
    n: usize,
    tol: f64,
    budget: &mut AccuracyReview,
) -> Result<(usize, usize), &'static str> {
    let d = m.min(n);
    if d == 0 || tol < 0. || m.checked_mul(n) != Some(a.len()) {
        return Err("invalid_input");
    }
    budget.charge(m.max(n), "dimension_limit", || d.pow(4) + m*n*d,
                  a.iter().copied().chain([tol]))?;
    let entries = a.iter().map(|v| rational(*v)).collect::<Result<Vec<_>, _>>()?;
    let scale = entries.iter().map(Q::denom).max().unwrap();
    let ints: Vec<_> = entries.iter().map(|v| v.numer() * (scale / v.denom())).collect();
    let t = rational(tol)? * scale;
    let p = polynomial(&gram(&ints, m, n), d);
    let (below, equal) = counts(&p, &(&t * &t));
    Ok((d - below - equal, equal))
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
    review_spectrum(a, m, n, values, svd, target, &mut AccuracyReview::default())
}

pub fn review_spectrum(
    a: &[f64],
    m: usize,
    n: usize,
    values: &[C64],
    svd: bool,
    target: f64,
    review: &mut AccuracyReview,
) -> Check {
    review.block_proof = false;
    review.sturm_proof = false;
    let mut sturm = false;
    let d = m.min(n);
    let inputs = || {
        a.iter()
            .copied()
            .chain(values.iter().flat_map(|v| [v.re, v.im]))
    };
    let blocks = match review.admit(
        m.max(n),
        "dimension_limit",
        || d.pow(4) + if svd { m * n * d } else { 0 },
        inputs(),
    ) {
        Err("work_budget") if !svd && m == n && a.len() == n * n => {
            let blocks = structured::components(a, n);
            let block_work = blocks.as_ref().map(|parts| {
                n * n
                    + parts
                        .iter()
                        .map(|block| {
                            let b = block.len();
                            b.pow(4) + 2 * n * (b + 1).pow(2)
                        })
                        .sum::<usize>()
            });
            // At most 2n rational endpoints with at most n steps each.
            let sturm_work = 16 * n * n;
            if block_work.map_or(true, |cost| sturm_work < cost)
                && structured::symmetric_tridiagonal(a, n)
            {
                review.admit(n, "dimension_limit", || sturm_work, inputs())?;
                sturm = true;
                None
            } else {
                let cost = block_work.ok_or("work_budget")?;
                review.admit(n, "dimension_limit", || cost, inputs())?;
                blocks
            }
        }
        result => {
            result?;
            None
        }
    };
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
    let matrix = if svd { gram(&a, m, n) } else { a };

    if svd || (0..d * d).all(|ij| matrix[ij] == matrix[ij % d * d + ij / d]) {
        if vals
            .iter()
            .any(|(x, y)| !y.is_zero() || (svd && x.is_negative()))
        {
            return Err("unexpected_value_type");
        }
        let mut real: Vec<_> = vals.into_iter().map(|v| v.0).collect();
        real.sort();
        if sturm {
            let result = ordered_spectrum(&real, &t, false, |at| {
                structured::sturm_counts(&matrix, d, at)
            });
            review.sturm_proof = result.is_ok();
            result
        } else if let Some(blocks) = blocks {
            let factors = structured::factors(&matrix, d, &blocks);
            let result = real_spectrum(&factors, &real, &t, false);
            if result.is_ok() {
                review.block_proof = true;
            }
            result
        } else {
            real_spectrum(&[polynomial(&matrix, d)], &real, &t, svd)
        }
    } else {
        complex_spectrum(review, &polynomial(&matrix, d), &vals, &t)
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

    #[test]
    fn exact_quadratic_checks_both_assignments_and_equality() {
        let pair = |x: i32, y: i32| (Q::from_integer(x.into()), Q::from_integer(y.into()));
        let t = Q::new(1.into(), 2.into());
        let real = [1.into(), (-6).into(), 8.into()];
        assert!(quadratic(&real, &[pair(1, 0), pair(6, 0)], &t));
        assert!(!quadratic(&real, &[pair(1, 0), pair(1, 0)], &t));
        let complex = [1.into(), 0.into(), 4.into()];
        assert!(quadratic(&complex, &[pair(0, 3), pair(0, -1)], &t));
        assert!(!quadratic(&complex, &[pair(0, 3), pair(0, 1)], &t));
    }

    #[test]
    fn retry_budget_and_unresolved_clusters() {
        let mut review = AccuracyReview::automatic();
        assert_eq!(review.check_size(25, "degree_limit"), Err("degree_limit"));
        assert_eq!(review.trigger(), None);
        assert_eq!(review.check_size(24, "degree_limit"), Ok(()));
        assert!(!review.escalate("unresolved_disks"));
        let mut review = AccuracyReview::automatic();
        assert_eq!(
            review_roots(
                &[1., -3., 3., -1.],
                &real(&[1., 1., 1.00001]),
                0.1,
                &mut review
            ),
            Ok(true)
        );
        assert_eq!(review.trigger(), Some("unresolved_disks"));
        assert_eq!(review.root_proof(), Some("cluster_count"));
    }

    #[test]
    fn sturm_counts_match_characteristic_polynomial() {
        // Include internal zero minors, signed couplings, repeated roots
        // across independent chains, and rational endpoints of either sign.
        for n in 1..=8 {
            for seed in 0..16 {
                let mut a = vec![Z::zero(); n * n];
                for i in 0..n {
                    a[i * n + i] = Z::from(((seed + i * i) % 5) as i32 - 2);
                    if i > 0 {
                        let b = Z::from(((seed * i + i + 2) % 7) as i32 - 3);
                        a[i * n + i - 1] = b.clone();
                        a[(i - 1) * n + i] = b;
                    }
                }
                let p = polynomial(&a, n);
                for num in -9..=9 {
                    let at = Q::new(Z::from(num), Z::from(3));
                    assert_eq!(structured::sturm_counts(&a, n, &at), counts(&p, &at));
                }
            }
        }
        // Two singletons and a 3-node path share the zero eigenvalue.
        let mut a = vec![Z::zero(); 25];
        for i in [1, 5, 7, 11] {
            a[i] = Z::one();
        }
        assert_eq!(structured::sturm_counts(&a, 5, &Q::zero()), (1, 3));
    }

    #[test]
    fn sturm_rejects_tiny_fill_and_preserves_limits() {
        let n = 40;
        let mut a = vec![0.; n * n];
        for i in 1..n {
            a[i * n + i - 1] = -0.5;
            a[(i - 1) * n + i] = -0.5;
        }
        let values = real(&[0.; 40]);
        let test = |a: &[f64], review: &mut AccuracyReview| {
            review_spectrum(a, n, n, &values, false, 0., review)
        };
        let mut review = AccuracyReview::automatic();
        assert_eq!(test(&a, &mut review), Ok(false));
        assert!(review.sturm_proof());
        assert_eq!(review.budget(), Some((25600, 2)));
        assert_eq!(
            test(&a, &mut AccuracyReview::default()),
            Err("dimension_limit")
        );
        a[2] = 1e-30;
        a[2 * n] = a[2];
        assert_eq!(
            test(&a, &mut AccuracyReview::automatic()),
            Err("work_budget")
        );
        a[2] = 0.;
        a[2 * n] = 0.;
        a[1] = 0.5;
        assert_eq!(
            test(&a, &mut AccuracyReview::automatic()),
            Err("work_budget")
        );
        a[1] = -0.5;
        a[0] = f64::from_bits(1);
        assert_eq!(
            test(&a, &mut AccuracyReview::automatic()),
            Err("work_budget")
        );
        assert_eq!(
            review_spectrum(
                &[],
                129,
                129,
                &[],
                false,
                0.,
                &mut AccuracyReview::automatic()
            ),
            Err("dimension_limit")
        );
    }

    #[test]
    fn sturm_includes_both_closed_endpoints() {
        let z = Z::zero();
        let a = vec![z.clone(), Z::from(-2), Z::from(-2), z];
        for (lo, hi) in [(-5, 3), (-3, 5)] {
            let values = [
                Q::new(Z::from(lo), Z::from(2)),
                Q::new(Z::from(hi), Z::from(2)),
            ];
            let test = |den| {
                ordered_spectrum(&values, &Q::new(Z::one(), Z::from(den)), false, |at| {
                    structured::sturm_counts(&a, 2, at)
                })
            };
            assert_eq!(test(4), Ok(true));
            assert_eq!(test(5), Ok(false));
        }
    }

    #[test]
    fn cutoff_rank_counts_strictly_above_with_multiplicity() {
        let count = |a: &[f64], m, n, t| cutoff_rank(a, m, n, t, &mut AccuracyReview::automatic());
        let a = [0., 0.5, 0., 0.5, 0., 0., 0., 0., 0.];
        assert_eq!(count(&a, 3, 3, 0.5), Ok((0, 2)));
        assert_eq!(count(&a, 3, 3, 0.), Ok((2, 1)));
        assert_eq!(count(&a, 3, 3, f64::from_bits(0.5f64.to_bits()-1)), Ok((2, 0)));
        assert_eq!(count(&[3., 4., 0., 0., 0., 2.], 2, 3, 2.), Ok((1, 1)));
        assert_eq!(count(&[3., 0., 4., 0., 0., 2.], 3, 2, 5.), Ok((0, 1)));
        assert_eq!(count(&[0.; 129], 1, 129, 0.), Err("dimension_limit"));
        assert_eq!(count(&[0.; 1600], 40, 40, 0.), Err("work_budget"));
    }

    #[test]
    fn permuted_blocks_count_global_multiplicity() {
        let mut a = vec![0.; 40 * 40];
        for i in 0..20 {
            a[i * 40 + i + 20] = 2.;
            a[(i + 20) * 40 + i] = 2.;
        }
        let mut values = [-2.5; 40];
        values[..20].fill(1.5);
        let mut review = AccuracyReview::automatic();
        assert_eq!(
            review_spectrum(&a, 40, 40, &real(&values), false, 0.25, &mut review),
            Ok(true)
        );
        assert!(review.block_proof());
        values[20] = 1.5;
        assert_eq!(
            review_spectrum(
                &a,
                40,
                40,
                &real(&values),
                false,
                0.25,
                &mut AccuracyReview::automatic()
            ),
            Ok(false)
        );
        // Even a tiny unmatched off-block entry breaks symmetry.
        a[1] = 1e-30;
        assert_eq!(
            review_spectrum(
                &a,
                40,
                40,
                &real(&values),
                false,
                0.25,
                &mut AccuracyReview::automatic()
            ),
            Err("work_budget")
        );
        a[1] = 0.;
        for i in 0..19 {
            a[i * 40 + i + 1] = 1e-30;
            a[(i + 1) * 40 + i] = 1e-30;
        }
        assert_eq!(
            review_spectrum(
                &a,
                40,
                40,
                &real(&values),
                false,
                0.25,
                &mut AccuracyReview::automatic()
            ),
            Err("work_budget")
        );
    }

    #[test]
    fn quartic_power_checks_branches_and_exact_support() {
        // Q(y) = (y-1)(y-2)(y-3)(y-4). Use an odd stride.
        let mut p = [0.; 61];
        for (v, c) in p.iter_mut().step_by(15).zip([1., -10., 35., -50., 24.]) {
            *v = c;
        }
        let mut roots = Vec::new();
        for i in 1..=4 {
            let r = aeoi_libm::libm::pow(i as f64, 1. / 15.);
            for j in 0..15 {
                let t = std::f64::consts::TAU * j as f64 / 15.;
                roots.push(C64::new(r * aeoi_libm::libm::cos(t), r * aeoi_libm::libm::sin(t)));
            }
        }
        let mut review = AccuracyReview::automatic();
        assert_eq!(review_roots(&p, &roots, 1e-12, &mut review), Ok(true));
        assert_eq!(review.root_proof(), Some("quartic_power_disks"));
        assert_eq!(review.budget().unwrap().0, 48 * 60 * 60);
        assert_eq!(assess_roots(&p, &roots, 1e-12), Err("degree_limit"));
        let check = |p: &[f64], roots: &[C64]| {
            review_roots(p, roots, 1e-12, &mut AccuracyReview::automatic())
        };
        p[1] = 1e-30;
        assert_eq!(check(&p, &roots), Err("work_budget"));
        p[1] = 0.;
        p.swap(15, 16);
        assert_eq!(check(&p, &roots), Err("work_budget"));
        p.swap(15, 16);
        p[15] = f64::from_bits(1);
        assert_eq!(check(&p, &roots), Err("work_budget"));
        p[15] = -10.;
        roots[0] = roots[1];
        assert_eq!(check(&p, &roots), Err("unresolved_disks"));
        roots[0] = C64::new(1.1, 0.);
        assert_eq!(check(&p, &roots), Ok(false));
    }

    #[test]
    fn sparse_ring_needs_distinct_disks() {
        let mut p = [0.; 65];
        p[0] = -2.;
        p[64] = 2.;
        let mut roots: Vec<_> = (0..64)
            .map(|i| {
                let t = std::f64::consts::TAU * (i as f64) / 64.;
                C64::new(aeoi_libm::libm::cos(t), aeoi_libm::libm::sin(t))
            })
            .collect();
        let mut review = AccuracyReview::automatic();
        assert_eq!(review_roots(&p, &roots, 1e-12, &mut review), Ok(true));
        assert_eq!(review.root_proof(), Some("sparse_disks"));
        roots[0] = roots[1];
        assert_eq!(
            review_roots(&p, &roots, 1e-12, &mut AccuracyReview::automatic()),
            Err("unresolved_disks")
        );
        roots[0] = C64::new(1.1, 0.);
        assert_eq!(
            review_roots(&p, &roots, 1e-12, &mut AccuracyReview::automatic()),
            Ok(false)
        );
        p[32] = f64::from_bits(1);
        assert_eq!(
            review_roots(&p, &roots, 1e-12, &mut AccuracyReview::automatic()),
            Err("work_budget")
        );
    }

    #[test]
    fn adaptive_budget_distinguishes_shape_and_bit_span() {
        let mut review = AccuracyReview::automatic();
        let a = vec![1.; 40 * 40];
        assert_eq!(
            review_spectrum(&a, 40, 40, &real(&[1.; 40]), false, 0., &mut review),
            Err("work_budget")
        );
        assert_eq!(review.budget(), Some((2560000, 1)));
        let mut review = AccuracyReview::automatic();
        assert_eq!(
            review_spectrum(&[1.; 100], 100, 1, &real(&[10.]), true, 0., &mut review),
            Ok(true)
        );
        assert_eq!(review.trigger(), Some("dimension_limit"));
        let mut review = AccuracyReview::automatic();
        let mut p = [1.; 26];
        p[0] = f64::from_bits(1);
        assert_eq!(
            review_roots(&p, &real(&[1.; 25]), 1e-5, &mut review),
            Err("work_budget")
        );
        assert_eq!(review.budget().unwrap().1, 1075);
        assert_eq!(
            review_roots(
                &[1.; 130],
                &real(&[1.; 129]),
                1e-5,
                &mut AccuracyReview::automatic()
            ),
            Err("degree_limit")
        );
    }

    #[test]
    fn cluster_needs_distinct_matches_and_must_abstain_without_proof() {
        let p = [1., -6., 11., -6.]; // simple roots 1, 2, 3
        let mut review = AccuracyReview::automatic();
        assert_eq!(
            review_roots(&p, &real(&[1., 1.00001, 3.]), 0.01, &mut review),
            Ok(false)
        );
        assert_eq!(review.root_proof(), Some("cluster_count"));
        // The first candidate is exactly on its tolerance boundary. Strict
        // dominance cannot locate this root in the open inner disk.
        assert_eq!(
            review_roots(
                &p,
                &real(&[1.25, 2., 3.]),
                0.25,
                &mut AccuracyReview::automatic()
            ),
            Err("unresolved_disks")
        );
    }

    #[test]
    fn cluster_counts_zeros_separately_and_handles_conjugate_pairs() {
        // (x+2)((x-1)^2+2^-40)x, with the conjugate pair rounded to one value.
        let d = 1. / (1u64 << 40) as f64;
        let p = [1., 0., -3. + d, 2. + 2. * d, 0.];
        for (values, expected) in [
            ([1., -2., 0., 1.000001], true),
            ([1., -2., -2., 0.], false),
            ([1., -2., 1e-25, 1.], false),
        ] {
            assert_eq!(
                review_roots(&p, &real(&values), 1e-4, &mut AccuracyReview::automatic()),
                Ok(expected)
            );
        }
    }

    #[test]
    fn conjugate_midpoint_is_only_a_certificate_center() {
        let p = [1., 0., -3., 2.];
        let z = [C64::new(-2., 0.), C64::new(1., 4e-9), C64::new(1., -4e-9)];
        let mut review = AccuracyReview::automatic();
        assert_eq!(review_roots(&p, &z, 1e-8, &mut review), Ok(true));
        assert_eq!(review.root_proof(), Some("cluster_count"));
        // A tighter target must not certify the midpoint instead of the pair.
        assert_ne!(
            review_roots(&p, &z, 1e-9, &mut AccuracyReview::automatic()),
            Ok(true)
        );
    }
}
