//! Compensated moments, sort, and MATLAB-default (Hyndman–Fan type 5 / Hazen) quantile interpolation
//! (spec 10.59–10.60, v0.4.39). Sums and dots go through `kernels::sum` (RI-1).

use crate::kernels::sum::{neumaier, Dot2};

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
    neumaier(xs.iter().copied()) / n as f64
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
