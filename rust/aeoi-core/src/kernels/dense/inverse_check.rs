//! Independent certificate for the returned binary64 inverse, never a replacement for LU.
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
    if n > 16 {
        return Err("dimension_limit");
    }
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
    let mut d = BigInt::one();
    for k in 0..n {
        let p = (k..n).find(|&i| !rows[i][k].is_zero()).ok_or("singular")?;
        rows.swap(k, p);
        let pivot = rows[k].clone();
        for (i, row) in rows.iter_mut().enumerate() {
            if i == k {
                continue;
            }
            let factor = row[k].clone();
            for (v, w) in row.iter_mut().zip(&pivot) {
                *v = (&pivot[k] * &*v - &factor * w) / &d;
            }
        }
        d = pivot[k].clone();
    }
    // Compare ||d X - B||_1 / ||B||_1 without rounding either norm.
    let mut diff = Q::zero();
    let mut norm = BigInt::zero();
    for j in 0..n {
        let mut col = Q::zero();
        let mut reference = BigInt::zero();
        for i in 0..n {
            let b = &rows[i][n + j];
            reference += b.abs();
            col += (rational(x[i * n + j])? * &d - b).abs();
        }
        norm = norm.max(reference);
        diff = diff.max(col);
    }
    let err = diff / norm;
    Ok((err <= limit, err.to_f64().unwrap_or(f64::INFINITY)))
}

#[cfg(test)]
mod tests {
    use super::*;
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
}
