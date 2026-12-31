//! Bounded certificates for otherwise over-budget inputs.
use super::*;

// A symmetric matrix is permutation-similar to the direct sum of the
// connected components of its exact nonzero graph. No numerical threshold.
pub(super) fn components(a: &[f64], n: usize) -> Option<Vec<Vec<usize>>> {
    if (0..a.len()).any(|i| a[i] != a[i % n * n + i / n]) {
        return None;
    }
    crate::kernels::diagonal_blocks(a, n)
}

pub(super) fn factors(a: &[Z], n: usize, blocks: &[Vec<usize>]) -> Vec<Vec<Z>> {
    blocks
        .iter()
        .map(|block| {
            let mut entries = Vec::with_capacity(block.len().pow(2));
            for &i in block {
                for &j in block {
                    entries.push(a[i * n + j].clone());
                }
            }
            polynomial(&entries, block.len())
        })
        .collect()
}

// Exact stored entries only. No thresholding or floating-point reduction.
pub(super) fn symmetric_tridiagonal(a: &[f64], n: usize) -> bool {
    a.iter().enumerate().all(|(ij, &x)| {
        let (i, j) = (ij / n, ij % n);
        if i.abs_diff(j) > 1 {
            x == 0.
        } else {
            x == a[j * n + i]
        }
    })
}

// Return (# eigenvalues strictly below u/q, # equal). For each unreduced
// chain use leading determinants of q*A-u*I, q>0. An internal zero has
// neighbours of opposite signs, so omitting it preserves the variation.
// A terminal zero is a simple eigenvalue of this chain. Restart at every
// zero coupling so repeated eigenvalues in different chains add up.
pub(super) fn sturm_counts(a: &[Z], n: usize, at: &Q) -> (usize, usize) {
    let (u, q) = (at.numer(), at.denom());
    let (mut below, mut equal) = (0, 0);
    let (mut prev, mut det) = (Z::zero(), Z::one());
    let mut negative = false;
    for i in 0..n {
        let mut next = (&a[i * n + i] * q - u) * &det;
        if i > 0 {
            let off = &a[i * n + i - 1] * q;
            next -= &off * &off * &prev;
        }
        if !next.is_zero() {
            below += usize::from(negative != next.is_negative());
            negative = next.is_negative();
        }
        if i + 1 == n || a[i * n + i + 1].is_zero() {
            equal += usize::from(next.is_zero());
            prev = Z::zero();
            det = Z::one();
            negative = false;
        } else {
            prev = det;
            det = next;
        }
    }
    (below, equal)
}

fn mul((a, b): &(Z, Z), (c, d): &(Z, Z)) -> (Z, Z) {
    (a * c - b * d, a * d + b * c)
}

// Expand P(z(1+w)), retaining only the constant and linear coefficients.
// For n*r <= 1/2, sum_{j>=2} binom(k,j) r^j <= k(k-1) r^2
// by a geometric majorant. Clear the common dyadic denominator q^n.
fn terms(nonzero: &[(usize, &Z)], z: &(Z, Z), q: &Z, n: usize) -> ((Z, Z), (Z, Z), Z) {
    let mut powers = vec![z.clone()];
    while 1usize << powers.len() <= n {
        let last = powers.last().unwrap();
        powers.push(mul(last, last));
    }
    let mut c = (Z::zero(), Z::zero());
    let mut d = c.clone();
    let mut tail = Z::zero();
    for &(k, coeff) in nonzero {
        let mut term = (coeff * q.pow((n - k) as u32), Z::zero());
        for (i, power) in powers.iter().enumerate() {
            if (k >> i) & 1 != 0 {
                term = mul(&term, power);
            }
        }
        tail += (term.0.abs() + term.1.abs()) * k * k.saturating_sub(1);
        d.0 += &term.0 * k;
        d.1 += &term.1 * k;
        c.0 += term.0;
        c.1 += term.1;
    }
    (c, d, tail)
}

// One strict constant dominance on an outer disk rules out any match.
// To accept, all inner disks must contain one root and be disjoint.
pub(super) fn sparse(p: &[Z], values: &[(Q, Q)], t: &Q) -> Check {
    let n = values.len();
    let nonzero: Vec<_> = p
        .iter()
        .rev()
        .enumerate()
        .filter(|(_, v)| !v.is_zero())
        .collect();
    let cap = Q::new(Z::one(), Z::from(2 * n));
    let inner = (t / (Q::one() + t)).min(cap.clone());
    let outer = t / (Q::one() - t);
    let q = values
        .iter()
        .flat_map(|(x, y)| [x.denom(), y.denom()])
        .max()
        .unwrap();
    let mut disks: Vec<((Z, Z), Z)> = Vec::new();
    let mut unresolved = false;
    for (x, y) in values {
        let z = (x.numer() * (q / x.denom()), y.numer() * (q / y.denom()));
        let (c, d, tail) = terms(&nonzero, &z, q, n);
        let (cl, ch) = modulus(&c.0, &c.1, true);
        let (dl, dh) = modulus(&d.0, &d.1, true);
        let tail = tail << 128usize;
        if outer <= cap
            && &cl * outer.denom().pow(2)
                > (&dh * outer.denom() + &tail * outer.numer()) * outer.numer()
        {
            return Ok(false);
        }
        if t.is_zero() {
            unresolved |= dl.is_zero();
        } else if dl * inner.numer() * inner.denom()
            <= ch * inner.denom().pow(2) + tail * inner.numer().pow(2)
        {
            unresolved = true;
        }
        // The L1 radius upper bound is used for separation only.
        let r = (z.0.abs() + z.1.abs()) * inner.numer();
        if !unresolved
            && disks
                .iter()
                .any(|((u, v), s)| (&z.0 - u).abs().max((&z.1 - v).abs()) * inner.denom() <= &r + s)
        {
            unresolved = true;
        }
        disks.push((z, r));
    }
    if unresolved {
        Err("unresolved_disks")
    } else {
        Ok(true)
    }
}
