//! kernels::conv — direct convolution and cross-correlation of real sequences (spec 10.68 CV-*, 10.69 XC-*).
//!
//! Every output element is one dot product accumulated with the Ogita–Rump–Oishi Dot2 accumulator
//! (kernels::sum, RI-1) in a normative order (ascending index of the first sequence), so the result is
//! bitwise reproducible and nearly correctly rounded:
//!   |ĉ − c| ≤ u·|c| + γ_k²·Σ|terms|      (ORO 2005, Thm 4.3; k = number of products in the element).
//! The bound is evaluated in f64 with outward inflation (`dot2_bound`).
use crate::kernels::sum::Dot2;

const U: f64 = f64::EPSILON / 2.0;

/// γ_k = k·u / (1 − k·u).
pub fn gamma(k: usize) -> f64 {
    let ku = k as f64 * U;
    ku / (1.0 - ku)
}

/// Rigorous bound on |ĉ − c| for a Dot2 result ĉ of k products whose |terms| sum to `abs_sum` (computed in
/// f64 by plain summation of non-negative numbers, which can under-estimate by at most a factor (1 − γ_{k+1})).
pub fn dot2_bound(c_hat: f64, abs_sum: f64, k: usize) -> f64 {
    if k == 0 {
        return 0.0;
    }
    let g = gamma(k + 1);
    ((U * c_hat.abs() + g * g * (abs_sum / (1.0 - g))) / (1.0 - U)) * (1.0 + 4.0 * U)
}

/// One output element: Σ_{i in range} a[i]·b[off − i] (convolution) — ascending i. Returns (value, Σ|a b|, k).
#[inline]
fn conv_elem(a: &[f64], b: &[f64], k: usize) -> (f64, f64, usize) {
    let (n, m) = (a.len(), b.len());
    let lo = k.saturating_sub(m - 1);
    let hi = k.min(n - 1);
    let mut d = Dot2::default();
    let mut abs = 0.0;
    for i in lo..=hi {
        let p = a[i] * b[k - i];
        d.add_prod(a[i], b[k - i]);
        abs += p.abs();
    }
    (d.hi_lo().0, abs, hi + 1 - lo)
}

/// Full convolution c[k] = Σ_i a[i]·b[k − i], k = 0 … n + m − 2, for the index range [k0, k1).
/// Returns (values, per-element error bounds). a, b non-empty.
pub fn conv_range(a: &[f64], b: &[f64], k0: usize, k1: usize) -> (Vec<f64>, Vec<f64>) {
    let mut c = Vec::with_capacity(k1.saturating_sub(k0));
    let mut e = Vec::with_capacity(k1.saturating_sub(k0));
    for k in k0..k1 {
        let (v, abs, cnt) = conv_elem(a, b, k);
        c.push(v);
        e.push(dot2_bound(v, abs, cnt));
    }
    (c, e)
}

/// Raw cross-correlation R_xy(m) = Σ_{n} x[n + m]·y[n] (real; MATLAB xcorr without scaling) for one lag m
/// (m may be negative: R_xy(m) = Σ_n x[n]·y[n − m]). x and y have the same length N. Sum over ascending n
/// of the shorter index (the index of y for m ≥ 0, of x for m < 0). Returns (value, Σ|terms|, k).
pub fn xcorr_lag(x: &[f64], y: &[f64], m: i64) -> (f64, f64, usize) {
    let n = x.len() as i64;
    if m.abs() >= n {
        return (0.0, 0.0, 0);
    }
    let mut d = Dot2::default();
    let mut abs = 0.0;
    let cnt = (n - m.abs()) as usize;
    if m >= 0 {
        let m = m as usize;
        for j in 0..cnt {
            d.add_prod(x[j + m], y[j]);
            abs += (x[j + m] * y[j]).abs();
        }
    } else {
        let m = (-m) as usize;
        for j in 0..cnt {
            d.add_prod(x[j], y[j + m]);
            abs += (x[j] * y[j + m]).abs();
        }
    }
    (d.hi_lo().0, abs, cnt)
}

/// Σ x[i]², Dot2 (used for the "normalized" scale). Returns (value, bound).
pub fn energy(x: &[f64]) -> (f64, f64) {
    let mut d = Dot2::default();
    let mut abs = 0.0;
    for &v in x {
        d.add_prod(v, v);
        abs += v * v;
    }
    let e = d.hi_lo().0;
    (e, dot2_bound(e, abs, x.len()))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn small() {
        let (c, e) = conv_range(&[1.0, 2.0, 3.0], &[1.0, 1.0], 0, 4);
        assert_eq!(c, vec![1.0, 3.0, 5.0, 3.0]);
        assert!(e.iter().all(|&b| b < 1e-14));
        let x = [1.0, 2.0, 3.0];
        let y = [0.0, 1.0, 0.5];
        // R_xy(1) = x1·y0 + x2·y1 = 2·0 + 3·1 = 3 ; R_xy(−1) = x0·y1 + x1·y2 = 1 + 1 = 2
        assert_eq!(xcorr_lag(&x, &y, 1).0, 3.0);
        assert_eq!(xcorr_lag(&x, &y, -1).0, 2.0);
        assert_eq!(xcorr_lag(&x, &y, 3).0, 0.0);
    }
    #[test]
    fn cancellation_is_accurate() {
        // 1e16·1 + 1·1 − 1e16·1: plain summation gives 0, Dot2 gives 1.
        let (c, _) = conv_range(&[1e16, 1.0, -1e16], &[1.0], 0, 3);
        assert_eq!(c, vec![1e16, 1.0, -1e16]);
        let (c, _) = conv_range(&[1e16, 1.0, -1e16], &[1.0, 1.0, 1.0], 2, 3);
        assert_eq!(c[0], 1.0);
    }
}
