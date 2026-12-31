//! Strict stability of stored binary64 systems, independent of computed poles.
use super::{polynomial, rational, AccuracyReview, Check, C64, Q, Z};
use num_integer::Integer;
use num_traits::{One, Signed, Zero};

fn integers(values: &[f64]) -> Result<(Vec<Z>, Z), &'static str> {
    let v = values
        .iter()
        .map(|&x| rational(x))
        .collect::<Result<Vec<_>, _>>()?;
    let scale = v.iter().map(Q::denom).max().cloned().unwrap_or_else(Z::one);
    Ok((
        v.iter().map(|x| x.numer() * (&scale / x.denom())).collect(),
        scale,
    ))
}

// Routh reduction for the open left half-plane, Schur recursion for the
// open unit disk. Equality fails strict stability. No epsilon pivots.
fn strict(mut p: Vec<Z>, discrete: bool) -> Check {
    while p.len() > 1 {
        let n = p.len() - 1;
        if p.iter().any(|c| c.bits() > 16384) {
            return Err("work_budget");
        }
        if discrete {
            if p[n].abs() >= p[0].abs() {
                return Ok(false);
            }
            p = (0..n).map(|i| &p[0] * &p[i] - &p[n] * &p[n - i]).collect();
        } else {
            // A stable real polynomial has nonzero coefficients of one sign.
            if p.iter()
                .any(|c| c.is_zero() || c.is_negative() != p[0].is_negative())
            {
                return Ok(false);
            }
            // Keep the odd-indexed row and eliminate the leading term
            // of the even-indexed row. Multiply both rows by p[1].
            p = (1..=n)
                .map(|i| {
                    let v = &p[1] * &p[i];
                    if i % 2 == 0 && i < n {
                        v - &p[0] * &p[i + 1]
                    } else {
                        v
                    }
                })
                .collect();
        }
        let g = p.iter().fold(Z::zero(), |g, x| g.gcd(x));
        if !g.is_one() {
            for x in &mut p {
                *x /= &g;
            }
        }
    }
    Ok(true)
}

pub fn denominator(p: &[f64], discrete: bool) -> Check {
    let first = p.iter().position(|&x| x != 0.).ok_or("zero_polynomial")?;
    let p = &p[first..];
    let n = p.len() - 1;
    AccuracyReview::automatic().charge(n, "degree_limit", || 24 * n.pow(3), p.iter().copied())?;
    strict(integers(p)?.0, discrete)
}

pub fn matrix(a: &[f64], n: usize, discrete: bool) -> Check {
    if n.checked_mul(n) != Some(a.len()) {
        return Err("invalid_input");
    }
    AccuracyReview::automatic().charge(
        n,
        "dimension_limit",
        || n.pow(4) + 24 * n.pow(3),
        a.iter().copied(),
    )?;
    let (ints, scale) = integers(a)?;
    let mut p = polynomial(&ints, n);
    // Positive scaling preserves the half-plane. For the disk substitute
    // scale*z into det(zI - scale*A) to restore the original unit radius.
    if discrete {
        for (i, c) in p.iter_mut().enumerate() {
            *c <<= (n - i) * (scale.bits() as usize - 1);
        }
    }
    strict(p, discrete)
}

pub fn stored_poles(poles: &[C64], discrete: bool) -> Check {
    for p in poles {
        if discrete {
            if rational(p.re)?.pow(2) + rational(p.im)?.pow(2) >= Q::one() {
                return Ok(false);
            }
        } else if p.re >= 0. {
            return Ok(false);
        }
    }
    Ok(true)
}

#[test]
fn strict_boundaries_and_scale() {
    for (d, expected) in [
        (5.999999999999999, true),
        (6., false),
        (6.000000000000001, false),
    ] {
        assert_eq!(denominator(&[1., 2., 3., d], false), Ok(expected));
    }
    assert_eq!(denominator(&[0., -1., -3., -3., -1.], false), Ok(true));
    assert_eq!(denominator(&[1., 0., 1.], false), Ok(false));
    assert_eq!(denominator(&[1., -2., 1.], true), Ok(false));
    assert_eq!(denominator(&[1., -2., 0.5], true), Ok(false));
    assert_eq!(matrix(&[0., -0.5, 0.5, 0.], 2, true), Ok(true));
    assert_eq!(matrix(&[0., -0.5, 2., 0.], 2, true), Ok(false));
    assert_eq!(matrix(&[0., -0.5, 0.5, 0.], 2, false), Ok(false));
    assert_eq!(denominator(&[1.; 130], true), Err("degree_limit"));
    assert_eq!(denominator(&[1.; 41], true), Err("work_budget"));
}
