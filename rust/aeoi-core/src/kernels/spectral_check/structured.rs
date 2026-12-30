//! Bounded certificates for otherwise over-budget inputs.
use super::*;

// A symmetric matrix is permutation-similar to the direct sum of the
// connected components of its exact nonzero graph. No numerical threshold.
pub(super) fn components(a: &[f64], n: usize) -> Option<Vec<Vec<usize>>> {
    if (0..a.len()).any(|i| a[i] != a[i % n * n + i / n]) {
        return None;
    }
    let mut seen = vec![false; n];
    let mut blocks = Vec::new();
    for i in 0..n {
        if seen[i] {
            continue;
        }
        seen[i] = true;
        let mut block = vec![i];
        let mut next = 0;
        while next < block.len() {
            let row = block[next];
            for j in 0..n {
                if !seen[j] && a[row * n + j] != 0. {
                    seen[j] = true;
                    block.push(j);
                }
            }
            next += 1;
        }
        blocks.push(block);
    }
    (blocks.len() > 1).then_some(blocks)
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
