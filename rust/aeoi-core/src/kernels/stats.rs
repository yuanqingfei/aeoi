//! Compensated moments, sort, and MATLAB-default (Hyndman–Fan type 5 / Hazen) quantile interpolation
//! (spec 10.59–10.60, v0.4.39). Sums and dots go through `kernels::sum` (RI-1).

use crate::kernels::sum::{Dot2, Neumaier};

/// Drop NaN if `omit_nan`; keep Inf. Order is preserved.
pub fn select(xs: &[f64], omit_nan: bool) -> Vec<f64> {
    if omit_nan {
        xs.iter().copied().filter(|v| !v.is_nan()).collect()
    } else {
        xs.to_vec()
    }
}

pub fn has_nan(xs: &[f64]) -> bool {
    xs.iter().any(|v| v.is_nan())
}

/// Compensated mean of a (already filtered) slice. Empty → NaN. Any non-finite → IEEE sum / n
/// (compensation is only defined for finite addends).
pub fn mean(xs: &[f64]) -> f64 {
    let n = xs.len();
    if n == 0 {
        return f64::NAN;
    }
    if xs.iter().any(|v| !v.is_finite()) {
        return xs.iter().copied().sum::<f64>() / n as f64;
    }
    // v0.4.52: the compensated sum is kept as hi + lo and divided with one correction step, so the mean is
    // (almost always) correctly rounded; n copies of 0.1 now give 0.1 and a constant slice has variance 0.
    let mut acc = Neumaier::default();
    for &x in xs {
        acc.add(x);
    }
    let (hi, lo) = acc.hi_lo();
    let nf = n as f64;
    let q = hi / nf;
    if !q.is_finite() {
        return q;
    }
    let r = (q.mul_add(-nf, hi) + lo) / nf;
    q + r
}

/// Biased central moments (m2, m3, m4) = mean((x − x̄)^k), k = 2, 3, 4, with x̄ from `mean` and the sums in Dot2.
/// Any non-finite observation or an empty slice → NaN for all three.
pub fn central_moments(xs: &[f64]) -> (f64, f64, f64) {
    let n = xs.len();
    if n == 0 || xs.iter().any(|v| !v.is_finite()) {
        return (f64::NAN, f64::NAN, f64::NAN);
    }
    let mu = mean(xs);
    let (mut a2, mut a3, mut a4) = (Dot2::default(), Dot2::default(), Dot2::default());
    for &v in xs {
        let d = v - mu;
        let d2 = d * d;
        a2.add_prod(d, d);
        a3.add_prod(d2, d);
        a4.add_prod(d2, d2);
    }
    let f = |a: &Dot2| {
        let (h, l) = a.hi_lo();
        (h + l) / n as f64
    };
    (f(&a2), f(&a3), f(&a4))
}

/// MATLAB skewness and kurtosis (kurtosis not reduced by 3). `corrected` = MATLAB flag 0: skewness needs n ≥ 3,
/// kurtosis n ≥ 4, otherwise NaN. A slice whose observations are all equal gives NaN (0/0), as do non-finite data.
pub fn skew_kurt(xs: &[f64], corrected: bool) -> (f64, f64) {
    let n = xs.len();
    if n == 0 || xs.iter().any(|v| !v.is_finite()) || xs.iter().all(|&v| v == xs[0]) {
        return (f64::NAN, f64::NAN);
    }
    let (m2, m3, m4) = central_moments(xs);
    let g1 = m3 / (m2 * m2.sqrt());
    let g2 = m4 / (m2 * m2);
    if !corrected {
        return (g1, g2);
    }
    let nf = n as f64;
    let s = if n >= 3 { g1 * ((nf - 1.0) * nf).sqrt() / (nf - 2.0) } else { f64::NAN };
    let k = if n >= 4 { 3.0 + (nf - 1.0) / ((nf - 2.0) * (nf - 3.0)) * ((nf + 1.0) * g2 - 3.0 * (nf - 1.0)) } else { f64::NAN };
    (s, k)
}

/// MATLAB mode: the most frequent value, NaN ignored, ties → the smallest; −0 counts as +0 and is returned as +0.
/// No non-NaN value → (NaN, 0).
pub fn mode(xs: &[f64]) -> (f64, usize) {
    let mut v: Vec<f64> = xs.iter().filter(|x| !x.is_nan()).map(|&x| x + 0.0).collect();
    if v.is_empty() {
        return (f64::NAN, 0);
    }
    v.sort_by(|a, b| a.total_cmp(b));
    let (mut best, mut best_n) = (v[0], 0usize);
    let mut k = 0;
    while k < v.len() {
        let mut j = k;
        while j < v.len() && v[j] == v[k] {
            j += 1;
        }
        if j - k > best_n {
            best = v[k];
            best_n = j - k;
        }
        k = j;
    }
    (best, best_n)
}

/// Two-pass compensated variance. `sample` divides by n−1 (MATLAB w = 0); otherwise by n.
/// n = 0 → NaN; n = 1 and sample → 0 if the observation is finite, else NaN.
pub fn variance(xs: &[f64], sample: bool) -> f64 {
    let n = xs.len();
    if n == 0 {
        return f64::NAN;
    }
    if n == 1 {
        return if sample && xs[0].is_finite() { 0.0 } else if !xs[0].is_finite() { f64::NAN } else { 0.0 };
    }
    if xs.iter().any(|v| !v.is_finite()) {
        let mu = mean(xs);
        let ssq: f64 = xs.iter().map(|v| {
            let d = v - mu;
            d * d
        }).sum();
        return ssq / if sample { (n - 1) as f64 } else { n as f64 };
    }
    let mu = mean(xs);
    let mut acc = Dot2::default();
    for &v in xs {
        let d = v - mu;
        acc.add_prod(d, d);
    }
    let (hi, lo) = acc.hi_lo();
    (hi + lo) / if sample { (n - 1) as f64 } else { n as f64 }
}

pub fn stddev(xs: &[f64], sample: bool) -> f64 {
    variance(xs, sample).sqrt()
}

/// Sort a (already filtered) slice into non-decreasing order. NaN must not be present
/// (`partial_cmp` is then total on the remaining reals and infinities).
pub fn sorted(xs: &[f64]) -> Vec<f64> {
    let mut v = xs.to_vec();
    v.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    v
}

/// Hyndman–Fan type 5 (Hazen, MATLAB `quantile` default) on a **sorted** non-empty slice.
/// `p` is a probability in [0, 1]. Empty input → NaN (caller usually short-circuits).
pub fn quantile_sorted(sorted: &[f64], p: f64) -> f64 {
    let n = sorted.len();
    if n == 0 {
        return f64::NAN;
    }
    if n == 1 {
        return sorted[0];
    }
    // k = floor(n p + 1/2); see 10.60 QQ-3.
    let np = n as f64 * p;
    let k = (np + 0.5).floor() as i64;
    if k <= 0 {
        return sorted[0];
    }
    if k >= n as i64 {
        return sorted[n - 1];
    }
    let ki = k as usize;
    let weight = np - (k as f64 - 0.5);
    // x_k + (n p − (k − 1/2)) (x_{k+1} − x_k), 1-based k.
    sorted[ki - 1] + weight * (sorted[ki] - sorted[ki - 1])
}

/// Type-5 quantile of an unsorted slice (sorts a copy).
pub fn quantile(xs: &[f64], p: f64) -> f64 {
    quantile_sorted(&sorted(xs), p)
}

/// Median = type-5 quantile at p = 1/2 (10.60 QQ-4, X-4c).
pub fn median(xs: &[f64]) -> f64 {
    quantile(xs, 0.5)
}

/// Covariance matrix of p variables (columns), each a slice of the same n observations (spec 10.72 CC-3):
/// means by `mean`, then C[i][j] = Σ_k (x_ik − μ_i)(x_jk − μ_j) as one Dot2 dot product in k order, divided
/// by n − 1 (`sample`) or n. Computed for i ≤ j and mirrored, so C is exactly symmetric; the diagonal equals
/// `variance` bit for bit (X-4c with stats.describe.moments). n = 1 → 0 (MATLAB); n = 0 → NaN.
/// Non-finite data propagate through IEEE arithmetic (NaN / Inf in a column makes its row and column NaN).
/// Returns (C row-major, means, Σ_k |d_ik·d_jk| per element for the error bound).
pub fn covariance(cols: &[Vec<f64>], sample: bool) -> (Vec<f64>, Vec<f64>, Vec<f64>) {
    let p = cols.len();
    let n = if p > 0 { cols[0].len() } else { 0 };
    let means: Vec<f64> = cols.iter().map(|c| mean(c)).collect();
    let mut c = vec![f64::NAN; p * p];
    let mut abs = vec![0.0; p * p];
    if n == 0 {
        return (c, means, abs);
    }
    let dev: Vec<Vec<f64>> = cols.iter().zip(&means).map(|(col, m)| col.iter().map(|v| v - m).collect()).collect();
    let div = if sample && n > 1 { (n - 1) as f64 } else { n as f64 };
    for i in 0..p {
        for j in i..p {
            let mut acc = Dot2::default();
            let mut a = 0.0;
            for k in 0..n {
                acc.add_prod(dev[i][k], dev[j][k]);
                a += (dev[i][k] * dev[j][k]).abs();
            }
            let (hi, lo) = acc.hi_lo();
            let v = if n == 1 && dev[i][0].is_finite() && dev[j][0].is_finite() { 0.0 } else { (hi + lo) / div };
            c[i * p + j] = v;
            c[j * p + i] = v;
            abs[i * p + j] = a / div;
            abs[j * p + i] = a / div;
        }
    }
    (c, means, abs)
}

/// Correlation from a covariance matrix (spec 10.72 CC-4, MATLAB corrcoef): d_i = sqrt(C_ii),
/// R_ij = (C_ij / d_i) / d_j in this order for i ≤ j, mirrored (exactly symmetric); |R_ij| > 1 is clamped to ±1 and R_ii = 1 when d_i > 0 (MATLAB's
/// round-off fix-up). A variable with d_i = 0 gives NaN in its row and column. Returns (R, zero-variance flags).
pub fn correlation(c: &[f64], p: usize) -> (Vec<f64>, Vec<bool>) {
    let d: Vec<f64> = (0..p).map(|i| c[i * p + i].sqrt()).collect();
    let zero: Vec<bool> = d.iter().map(|&v| v == 0.0).collect();
    let mut r = vec![f64::NAN; p * p];
    for i in 0..p {
        for j in i..p {
            let mut v = (c[i * p + j] / d[i]) / d[j];
            if v.is_finite() && v.abs() > 1.0 {
                v = v.signum();
            }
            if i == j && d[i] > 0.0 && d[i].is_finite() {
                v = 1.0;
            }
            if zero[i] || zero[j] {
                v = f64::NAN;
            }
            r[i * p + j] = v;
            r[j * p + i] = v;
        }
    }
    (r, zero)
}

/// Uniform bin edges on [lo, hi] (spec 10.73 HC-3): w = (hi − lo) / n, e_k = lo + k·w for 0 < k < n,
/// e_0 = lo and e_n = hi exactly.
pub fn uniform_edges(lo: f64, hi: f64, nbins: usize) -> Vec<f64> {
    let w = (hi - lo) / nbins as f64;
    let mut e: Vec<f64> = (0..=nbins).map(|k| lo + k as f64 * w).collect();
    e[0] = lo;
    e[nbins] = hi;
    e
}

/// Bin of one value for strictly increasing edges (spec 10.73 HC-4): k with e_k ≤ v < e_{k+1}, the last bin
/// closed on the right (v = e_last → last bin); NaN or outside → None. Binary search on exact comparisons.
pub fn bin_of(edges: &[f64], v: f64) -> Option<usize> {
    let nb = edges.len() - 1;
    if v.is_nan() || v < edges[0] || v > edges[nb] {
        return None;
    }
    if v == edges[nb] {
        return Some(nb - 1);
    }
    // largest k with edges[k] ≤ v
    let (mut lo, mut hi) = (0usize, nb);
    while hi - lo > 1 {
        let mid = (lo + hi) / 2;
        if edges[mid] <= v {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    Some(lo)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mean_and_cancelling() {
        assert_eq!(mean(&[1.0, 2.0, 3.0, 4.0]), 2.5);
        // 1e16 + 1 − 1e16 would lose the 1 in a naive sum; the exact mean is 1/3
        let m = mean(&[1e16, 1.0, -1e16]);
        assert!((m - 1.0/3.0).abs() < 1e-15, "{m}");
        assert!(mean(&[]).is_nan());
        assert!(mean(&[1.0, f64::NAN]).is_nan());
        assert!(mean(&[f64::INFINITY]).is_infinite());
    }

    #[test]
    fn variance_sample_and_scalar() {
        // [1,2,3,4]: mean 2.5, ssq = 2·(1.5²+0.5²) = 5, sample var = 5/3
        let v = variance(&[1.0, 2.0, 3.0, 4.0], true);
        assert!((v - 5.0 / 3.0).abs() < 1e-15, "{v}");
        let p = variance(&[1.0, 2.0, 3.0, 4.0], false);
        assert!((p - 5.0 / 4.0).abs() < 1e-15, "{p}");
        assert_eq!(variance(&[7.0], true), 0.0);
        assert!(variance(&[f64::INFINITY], true).is_nan());
        assert!(variance(&[], true).is_nan());
    }

    #[test]
    fn type5_quartiles() {
        // n = 4: q(0.25)=1.5, q(0.5)=2.5, q(0.75)=3.5
        let x = [1.0, 2.0, 3.0, 4.0];
        assert_eq!(quantile(&x, 0.25), 1.5);
        assert_eq!(quantile(&x, 0.5), 2.5);
        assert_eq!(median(&x), 2.5);
        assert_eq!(quantile(&x, 0.75), 3.5);
        assert_eq!(quantile(&x, 0.0), 1.0);
        assert_eq!(quantile(&x, 1.0), 4.0);
        assert_eq!(median(&[1.0, 2.0, 3.0, 4.0, 5.0]), 3.0);
    }
}
