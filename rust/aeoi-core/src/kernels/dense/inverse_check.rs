//! Exact certificates for binary64 inverses and solutions. Never replace production solvers.
use crate::kernels::AccuracyReview;
use num_bigint::BigInt;
use num_rational::BigRational as Q;
use num_traits::{One, Signed, ToPrimitive, Zero};

/// Returns an exact comparison and a rounded display value, or a reason for abstaining.
pub fn assess_inverse(
    a: &[f64],
    x: &[f64],
    n: usize,
    target: f64,
) -> Result<(bool, f64), &'static str> {
    review_inverse(a, x, n, target, &mut AccuracyReview::default())
}

pub fn review_inverse(
    a: &[f64],
    x: &[f64],
    n: usize,
    target: f64,
    review: &mut AccuracyReview,
) -> Result<(bool, f64), &'static str> {
    review.admit(
        n,
        "dimension_limit",
        || 2 * n * n * n,
        a.iter().chain(x).copied(),
    )?;
    if n == 0 || a.len() != n * n || x.len() != n * n || target < 0.0 {
        return Err("invalid_input");
    }
    let rational = |v| Q::from_float(v).ok_or("non_finite");
    let limit = rational(target)?;
    // Clear powers-of-two denominators by row. Fraction-free elimination on
    // [D A | D] gives [d I | B] with A B = d I, including after pivot swaps.
    let mut rows = Vec::with_capacity(n);
    for (i, row) in a.chunks_exact(n).enumerate() {
        let values = row
            .iter()
            .copied()
            .map(rational)
            .collect::<Result<Vec<_>, _>>()?;
        let scale = values.iter().map(Q::denom).max().unwrap();
        let mut r: Vec<BigInt> = values
            .iter()
            .map(|v| v.numer() * (scale / v.denom()))
            .collect();
        r.resize(2 * n, BigInt::zero());
        r[n + i] = scale.clone();
        rows.push(r);
    }
    let (d, pivots) = reduce(&mut rows, n);
    if pivots.len() != n {
        return Err("singular");
    }
    compare(&rows, &d, x, n, limit)
}

// Fraction-free Gauss-Jordan on a rectangular coefficient block and any RHS.
// Pivot columns form d I on the independent rows, even when free columns occur.
fn reduce(rows: &mut [Vec<BigInt>], n: usize) -> (BigInt, Vec<usize>) {
    let mut d = BigInt::one();
    let mut pivots = Vec::new();
    for col in 0..n {
        let k = pivots.len();
        let Some(p) = (k..rows.len()).find(|&i| !rows[i][col].is_zero()) else {
            continue;
        };
        pivots.push(col);
        rows.swap(k, p);
        let pivot = rows[k].clone();
        for (i, row) in rows.iter_mut().enumerate() {
            if i == k {
                continue;
            }
            let factor = row[col].clone();
            for (v, w) in row.iter_mut().zip(&pivot) {
                *v = (&pivot[col] * &*v - &factor * w) / &d;
            }
        }
        d = pivot[col].clone();
    }
    (d, pivots)
}

// Scale a whole matrix to integers, preserving its actual binary64 entries.
fn dyadic_matrix(values: &[f64]) -> Option<(Vec<BigInt>, BigInt)> {
    let q = values
        .iter()
        .map(|&x| Q::from_float(x))
        .collect::<Option<Vec<_>>>()?;
    let d = q.iter().map(Q::denom).max()?.clone();
    Some((q.iter().map(|x| x.numer() * (&d / x.denom())).collect(), d))
}

/// Exact bounds, displayed endpoints rounded only after the comparison.
/// With R=I-AX and r=||R||_1<1, A is invertible and
/// r(1-r)/(||A||_1 ||X||_1) <= ||A^-1-X||_1/||A^-1||_1 <= r.
pub fn inverse_bounds(a: &[f64], x: &[f64], n: usize, target: f64) -> Option<(bool, f64, f64)> {
    if !(25..=64).contains(&n) || a.len() != n * n || x.len() != n * n || target < 0. {
        return None;
    }
    let t = Q::from_float(target)?;
    let (a, da) = dyadic_matrix(a)?;
    let (x, dx) = dyadic_matrix(x)?;
    let unit = da * dx;
    let mut residual = BigInt::zero();
    let mut an = BigInt::zero();
    let mut xn = BigInt::zero();
    for j in 0..n {
        let mut col = BigInt::zero();
        an = an.max((0..n).map(|i| a[i * n + j].abs()).sum());
        xn = xn.max((0..n).map(|i| x[i * n + j].abs()).sum());
        for i in 0..n {
            let mut v = if i == j { unit.clone() } else { BigInt::zero() };
            for k in 0..n {
                if !a[i * n + k].is_zero() {
                    v -= &a[i * n + k] * &x[k * n + j];
                }
            }
            col += v.abs();
        }
        residual = residual.max(col);
        if residual >= unit {
            return None;
        }
    }
    let lo = Q::new(&residual * (&unit - &residual), &unit * an * xn);
    let hi = Q::new(residual, unit);
    if lo <= t && t < hi {
        return None;
    }
    Some((hi <= t, lo.to_f64()?, hi.to_f64()?))
}

/// Eliminate only exactly zero and proportional rows/columns. If the
/// remaining minor is small, its rank is the rank of the entire matrix.
pub fn structural_rank(a: &[f64], m: usize, n: usize) -> Option<usize> {
    if m.max(n) <= 24 || m.min(n) == 0 || m.checked_mul(n)? != a.len() || a.len() > 8192 {
        return None;
    }
    let mut rows: Vec<_> = (0..m).collect();
    let mut cols: Vec<_> = (0..n).collect();
    let unique = |vectors: usize, len: usize, transpose: bool| -> Option<Vec<usize>> {
        let mut seen = std::collections::BTreeSet::new();
        let mut keep = Vec::new();
        for i in 0..vectors {
            let at = |j| {
                if transpose {
                    a[j * n + i]
                } else {
                    a[i * n + j]
                }
            };
            let Some(pivot) = (0..len).map(at).find(|&x| x != 0.) else {
                continue;
            };
            let d = Q::from_float(pivot)?;
            let key = (0..len)
                .map(|j| Q::from_float(at(j)).map(|v| v / &d))
                .collect::<Option<Vec<_>>>()?;
            if seen.insert(key) {
                keep.push(i);
                if keep.len() > 24 {
                    return None;
                }
            }
        }
        Some(keep)
    };
    if m > 24 {
        rows = unique(m, n, false)?;
    }
    if n > 24 {
        cols = unique(n, m, true)?;
    }
    if rows.is_empty() || cols.is_empty() {
        return Some(0);
    }
    let minor: Vec<_> = rows
        .iter()
        .flat_map(|&i| cols.iter().map(move |&j| a[i * n + j]))
        .collect();
    exact_rank(&minor, rows.len(), cols.len()).ok()
}

/// Rank only, for a failed LU/QR guard or a truncated SVD without an
/// accuracy request. Scaling each row by a power of two preserves rank.
pub fn exact_rank(a: &[f64], m: usize, n: usize) -> Result<usize, &'static str> {
    AccuracyReview::automatic().admit(
        m.max(n),
        "dimension_limit",
        || m * n * m.min(n),
        a.iter().copied(),
    )?;
    if m.min(n) == 0 || a.len() != m * n {
        return Err("invalid_input");
    }
    let mut rows = Vec::with_capacity(m);
    for row in a.chunks_exact(n) {
        let values = row
            .iter()
            .map(|&v| Q::from_float(v).ok_or("non_finite"))
            .collect::<Result<Vec<_>, _>>()?;
        let scale = values.iter().map(Q::denom).max().unwrap();
        rows.push(
            values
                .iter()
                .map(|v| v.numer() * (scale / v.denom()))
                .collect(),
        );
    }
    Ok(reduce(&mut rows, n).1.len())
}

/// Check against the exact least-squares minimizer. A supplied rank requests
/// the minimum-norm solution only if the SVD retained every nonzero direction.
pub fn assess_system(
    a: &[f64],
    b: &[f64],
    x: &[f64],
    shape: (usize, usize, usize),
    rank: Option<usize>,
    target: f64,
) -> Result<(bool, f64), &'static str> {
    review_system(a, b, x, shape, rank, target, &mut AccuracyReview::default())
}

pub fn review_system(
    a: &[f64],
    b: &[f64],
    x: &[f64],
    shape: (usize, usize, usize),
    rank: Option<usize>,
    target: f64,
    review: &mut AccuracyReview,
) -> Result<(bool, f64), &'static str> {
    review.system_rank = None;
    let (m, n, k) = shape;
    review.admit(
        m.max(n).max(k),
        "dimension_limit",
        || n * (n + k) * (m + 2 * n),
        a.iter().chain(b).chain(x).copied(),
    )?;
    if m.min(n).min(k) == 0
        || a.len() != m * n
        || b.len() != m * k
        || x.len() != n * k
        || target < 0.0
    {
        return Err("invalid_input");
    }
    // One common dyadic scale preserves the least-squares objective.
    let values = a
        .iter()
        .chain(b)
        .map(|v| Q::from_float(*v).ok_or("non_finite"))
        .collect::<Result<Vec<_>, _>>()?;
    let scale = values.iter().map(Q::denom).max().unwrap();
    let ints: Vec<_> = values
        .iter()
        .map(|v| v.numer() * (scale / v.denom()))
        .collect();
    let (a, b) = ints.split_at(m * n);
    // Exact normal equations, with no floating-point conditioning penalty.
    let mut rows = vec![vec![BigInt::zero(); n + k]; n];
    for i in 0..m {
        for (j, row) in rows.iter_mut().enumerate() {
            for (v, w) in row
                .iter_mut()
                .zip(a[i * n..(i + 1) * n].iter().chain(&b[i * k..(i + 1) * k]))
            {
                *v += &a[i * n + j] * w;
            }
        }
    }
    let (mut d, pivots) = reduce(&mut rows, n);
    review.system_rank = Some(pivots.len());
    if pivots.len() != rank.unwrap_or(n) {
        return Err("rank_mismatch");
    }
    if pivots.len() < n {
        // Complete the normal equations with x perpendicular to each null
        // vector d e_free - sum_i rows[i][free] e_pivot[i].
        let free = (0..n).filter(|j| !pivots.contains(j));
        for (i, j) in free.enumerate() {
            let mut constraint = vec![BigInt::zero(); n + k];
            constraint[j] = d.clone();
            for (r, &p) in pivots.iter().enumerate() {
                constraint[p] = -&rows[r][j];
            }
            rows[pivots.len() + i] = constraint;
        }
        let (den, cols) = reduce(&mut rows, n);
        if cols.len() != n {
            return Err("singular");
        }
        d = den;
    }
    compare(&rows, &d, x, k, Q::from_float(target).ok_or("non_finite")?)
}

fn compare(
    rows: &[Vec<BigInt>],
    d: &BigInt,
    x: &[f64],
    k: usize,
    limit: Q,
) -> Result<(bool, f64), &'static str> {
    let n = rows.len();
    // Compare ||d X - B||_1 / ||B||_1 without rounding either norm.
    let mut diff = Q::zero();
    let mut norm = BigInt::zero();
    for j in 0..k {
        let mut col = Q::zero();
        let mut reference = BigInt::zero();
        for i in 0..n {
            let b = &rows[i][n + j];
            reference += b.abs();
            col += (Q::from_float(x[i * k + j]).ok_or("non_finite")? * d - b).abs();
        }
        norm = norm.max(reference);
        diff = diff.max(col);
    }
    if norm.is_zero() {
        return if diff.is_zero() {
            Ok((true, 0.))
        } else {
            Err("zero_reference")
        };
    }
    let err = diff / norm;
    Ok((err <= limit, err.to_f64().unwrap_or(f64::INFINITY)))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn exact_system_checks() {
        // Independent RHS, relative matrix 1-norm and exact equality at target.
        let a = [0., 2., 1., 0.];
        let b = [0., 2., 1., 1.];
        let x = [1., 1.25, 0., 1.25];
        assert_eq!(
            assess_system(&a, &b, &x, (2, 2, 2), None, 0.25),
            Ok((true, 0.25))
        );
        assert_eq!(
            assess_system(&a, &b, &x, (2, 2, 2), None, 0.2),
            Ok((false, 0.25))
        );
        // A nonzero least-squares residual is compatible with an exact solution.
        assert_eq!(
            assess_system(&[1., 1.], &[1., 3.], &[2.], (2, 1, 1), None, 0.),
            Ok((true, 0.))
        );
        // Free first column; equal residuals but only one solution is minimum norm.
        let fit = |x: &[f64]| {
            assess_system(
                &[0., 1., 1., 0., 2., 2.],
                &[2., 4.],
                x,
                (2, 3, 1),
                Some(1),
                0.,
            )
        };
        assert_eq!(fit(&[0., 1., 1.]), Ok((true, 0.)));
        assert_eq!(fit(&[0., 0., 2.]), Ok((false, 1.)));
        assert_eq!(
            assess_system(&a, &b, &x, (2, 2, 2), Some(1), 1.),
            Err("rank_mismatch")
        );
        assert_eq!(
            assess_system(&[0.], &[1.], &[0.], (1, 1, 1), Some(0), 0.),
            Ok((true, 0.))
        );
        assert_eq!(
            assess_system(&[1.], &[0.], &[1.], (1, 1, 1), None, 0.),
            Err("zero_reference")
        );
        assert_eq!(
            assess_system(&[1.; 17], &[1.; 17], &[1.], (17, 1, 1), None, 0.),
            Err("dimension_limit")
        );
    }
    #[test]
    fn exact_boundary_and_swap() {
        let a = [0., 2., 1., 0.];
        let x = [0., 1., 0.75, 0.];
        assert_eq!(assess_inverse(&a, &x, 2, 0.25), Ok((true, 0.25)));
        assert_eq!(assess_inverse(&a, &x, 2, 0.24), Ok((false, 0.25)));
        assert_eq!(assess_inverse(&[0.], &[1.], 1, 0.), Err("singular"));
        assert_eq!(
            assess_inverse(&[1.], &[f64::INFINITY], 1, 1.),
            Err("non_finite")
        );
        assert_eq!(assess_inverse(&[0.5], &[2.], 1, 0.), Ok((true, 0.)));
    }

    #[test]
    fn rectangular_rank_uses_stored_bits() {
        assert_eq!(exact_rank(&[0., 1., 2., 0., 2., 4.], 2, 3), Ok(1));
        assert_eq!(
            exact_rank(&[0., 0., 1., 1., 1., 1. + f64::EPSILON], 3, 2),
            Ok(2)
        );
        assert_eq!(exact_rank(&[0.; 6], 3, 2), Ok(0));
        assert_eq!(exact_rank(&[f64::from_bits(1)], 1, 1), Ok(1));
        assert_eq!(exact_rank(&[0.; 129], 129, 1), Err("dimension_limit"));
    }

    #[test]
    fn residual_proof_requires_separation_and_invertibility() {
        let mut a = vec![0.; 625];
        for i in 0..25 {
            a[i * 26] = 1.;
        }
        let mut x = a.clone();
        x[0] = 0.75;
        assert_eq!(inverse_bounds(&a, &x, 25, 0.25), Some((true, 0.1875, 0.25)));
        assert_eq!(inverse_bounds(&a, &x, 25, 0.1875), None);
        assert_eq!(
            inverse_bounds(&a, &x, 25, 0.125),
            Some((false, 0.1875, 0.25))
        );
        a[0] = 0.;
        assert_eq!(inverse_bounds(&a, &x, 25, 1.), None);
    }

    #[test]
    fn proportional_reduction_is_exact_in_both_orientations() {
        let mut a = [0.; 50];
        a[..4].copy_from_slice(&[1., -2., -3., 6.]);
        assert_eq!(structural_rank(&a, 25, 2), Some(1));
        a[3] += f64::EPSILON * 4.;
        assert_eq!(structural_rank(&a, 25, 2), Some(2));
        assert_eq!(structural_rank(&[0.; 50], 2, 25), Some(0));
        let mut b = [1.; 50];
        b[25..].fill(3.);
        assert_eq!(structural_rank(&b, 2, 25), Some(1));
    }
}
