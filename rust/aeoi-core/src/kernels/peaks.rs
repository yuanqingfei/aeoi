//! kernels::peaks — local maxima, prominence and width of a sampled signal (spec 10.67, signal.measure.findpeaks).
//!
//! Definitions follow MATLAB findpeaks (documented behaviour; FP-2 … FP-8 in the profile):
//! * a peak is a sample strictly greater than its neighbours after collapsing runs of equal values; a plateau
//!   is reported at its first sample; the first and last samples and samples next to NaN are never peaks;
//! * prominence: from the peak go left (right) until a sample strictly higher than the peak, a NaN, or the
//!   end of the signal; the minimum on each side is a base; prominence = peak − max(bases);
//! * width: where the signal crosses the reference line (half prominence or half height), with linear
//!   interpolation between the two samples around each crossing.
//! Everything is O(n) except the crossing search, which walks from each peak to its crossing.

/// Candidate peak indices (FP-2), in increasing order. `y` may contain NaN; it must not contain ±Inf.
pub fn local_maxima(y: &[f64]) -> Vec<usize> {
    let n = y.len();
    // Collapse runs of equal values (keep the first of each run; consecutive NaNs collapse too).
    let mut kept: Vec<usize> = Vec::with_capacity(n);
    for k in 0..n {
        if k == 0 {
            kept.push(k);
            continue;
        }
        let (a, b) = (y[k - 1], y[k]);
        let same = a == b || (a.is_nan() && b.is_nan());
        if !same {
            kept.push(k);
        }
    }
    let mut out = Vec::new();
    for j in 0..kept.len() {
        // Bookends: before the first and after the last sample count as NaN.
        if j == 0 || j + 1 == kept.len() {
            continue;
        }
        let (l, c, r) = (y[kept[j - 1]], y[kept[j]], y[kept[j + 1]]);
        // Comparisons with NaN are false, so NaN neighbours (or a NaN centre) never make a peak.
        if l < c && r < c {
            out.push(kept[j]);
        }
    }
    out
}

/// For every sample i: (minimum, index of the minimum nearest i) of y over (q, i], where q is the nearest
/// index left of i with y[q] > y[i] or y[q] NaN (or −1). Monotonic stack, O(n). NaN samples get (NaN, i).
fn left_bases(y: &[f64]) -> Vec<(f64, usize)> {
    let n = y.len();
    let mut seg: Vec<(f64, usize)> = vec![(f64::NAN, 0); n];
    let mut stack: Vec<usize> = Vec::new();
    for i in 0..n {
        if y[i].is_nan() {
            stack.clear();
            seg[i] = (f64::NAN, i);
            continue;
        }
        let mut m = (y[i], i);
        while let Some(&j) = stack.last() {
            if y[j] <= y[i] {
                // seg[j] covers (prev stack element, j]; strictly smaller wins, ties keep the nearer index.
                if seg[j].0 < m.0 {
                    m = seg[j];
                }
                stack.pop();
            } else {
                break;
            }
        }
        seg[i] = m;
        stack.push(i);
    }
    seg
}

/// Left and right bases of the given peaks: ((left min, its index), (right min, its index)).
pub fn bases(y: &[f64], peaks: &[usize]) -> Vec<((f64, usize), (f64, usize))> {
    let n = y.len();
    let l = left_bases(y);
    let rev: Vec<f64> = y.iter().rev().cloned().collect();
    let r = left_bases(&rev);
    peaks
        .iter()
        .map(|&p| {
            let (rm, ri) = r[n - 1 - p];
            (l[p], (rm, n - 1 - ri))
        })
        .collect()
}

/// Prominence = y[p] − max(left base, right base) (FP-4).
pub fn prominence(yp: f64, b: &((f64, usize), (f64, usize))) -> f64 {
    yp - b.0 .0.max(b.1 .0)
}

/// Linear interpolation for the crossing (FP-6), MATLAB's order: xa + ((xb − xa)·(r − ya)) / (yb − ya).
pub fn linterp(xa: f64, xb: f64, ya: f64, yb: f64, r: f64) -> f64 {
    xa + ((xb - xa) * (r - ya)) / (yb - ya)
}

/// Width of peak p at reference height `r` (FP-6). The crossing search on each side is limited to the
/// prominence interval of that side; if no sample there is ≤ r (possible only for half height), the
/// endpoint is the position of that side's base and `clipped` is true.
/// Returns (left x, right x, clipped).
pub fn width_at(y: &[f64], x: &[f64], p: usize, r: f64, b: &((f64, usize), (f64, usize))) -> (f64, f64, bool) {
    let n = y.len();
    let mut clipped = false;
    // left
    let mut k = p;
    let mut found = false;
    loop {
        if y[k].is_nan() {
            break;
        }
        if y[k] <= r {
            found = true;
            break;
        }
        if k == 0 || y[k - 1].is_nan() || y[k - 1] > y[p] {
            break;
        }
        k -= 1;
    }
    let xl = if found {
        if k == p { x[p] } else { linterp(x[k], x[k + 1], y[k], y[k + 1], r) }
    } else {
        clipped = true;
        x[b.0 .1]
    };
    // right
    let mut k = p;
    let mut found = false;
    loop {
        if y[k].is_nan() {
            break;
        }
        if y[k] <= r {
            found = true;
            break;
        }
        if k + 1 == n || y[k + 1].is_nan() || y[k + 1] > y[p] {
            break;
        }
        k += 1;
    }
    let xr = if found {
        if k == p { x[p] } else { linterp(x[k], x[k - 1], y[k], y[k - 1], r) }
    } else {
        clipped = true;
        x[b.1 .1]
    };
    (xl, xr, clipped)
}

/// MinPeakDistance (FP-7, MATLAB's algorithm): visit peaks from highest to lowest (stable for ties, i.e.
/// lower index first); every peak not yet removed removes all other peaks whose position lies within
/// [x − d, x + d] (inclusive). Returns a keep mask aligned with `peaks`. d = 0 keeps everything.
pub fn separate(y: &[f64], x: &[f64], peaks: &[usize], d: f64) -> Vec<bool> {
    let k = peaks.len();
    if d == 0.0 || k == 0 {
        return vec![true; k];
    }
    let mut order: Vec<usize> = (0..k).collect();
    order.sort_by(|&a, &b| y[peaks[b]].partial_cmp(&y[peaks[a]]).unwrap());
    let mut del = vec![false; k];
    for (oi, &a) in order.iter().enumerate() {
        if del[oi] {
            continue;
        }
        let xa = x[peaks[a]];
        for (oj, &b) in order.iter().enumerate() {
            if oj != oi {
                let xb = x[peaks[b]];
                if xb >= xa - d && xb <= xa + d {
                    del[oj] = true;
                }
            }
        }
    }
    let mut keep = vec![false; k];
    for (oi, &a) in order.iter().enumerate() {
        keep[a] = !del[oi];
    }
    keep
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn maxima_rules() {
        assert_eq!(local_maxima(&[0.0, 1.0, 0.0, 2.0, 2.0, 1.0, 3.0]), vec![1, 3]);
        assert_eq!(local_maxima(&[0.0, 2.0, 2.0, 3.0]), Vec::<usize>::new());
        // a sample next to NaN is never a peak (MATLAB: NaN bookends the segment)
        assert_eq!(local_maxima(&[0.0, 2.0, f64::NAN, 3.0, 1.0]), Vec::<usize>::new());
        assert_eq!(local_maxima(&[0.0, 2.0, 1.0, f64::NAN, 0.0, 3.0, 1.0]), vec![1, 5]);
        assert_eq!(local_maxima(&[5.0, 1.0]), Vec::<usize>::new());
    }
    #[test]
    fn prominence_and_width() {
        // y = [0, 3, 1, 5, 0]: peak 3 has bases 0 (left) and 1 (right, stopped by 5) → prominence 2.
        let y = [0.0, 3.0, 1.0, 5.0, 0.0];
        let p = local_maxima(&y);
        assert_eq!(p, vec![1, 3]);
        let b = bases(&y, &p);
        assert_eq!(prominence(3.0, &b[0]), 2.0);
        assert_eq!(prominence(5.0, &b[1]), 5.0);
        let x: Vec<f64> = (0..5).map(|k| k as f64).collect();
        // half prominence of peak 1: r = (3 + 1)/2 = 2 → left crossing between 0 and 1 at 2/3, right at 1.5
        let (l, r, c) = width_at(&y, &x, 1, 0.5 * (3.0 + 1.0), &b[0]);
        assert!((l - 2.0 / 3.0).abs() < 1e-15 && (r - 1.5).abs() < 1e-15 && !c, "{l} {r}");
    }
    #[test]
    fn distance_inclusive() {
        let y = [0.0, 2.0, 0.0, 3.0, 0.0, 1.0, 0.0];
        let x: Vec<f64> = (0..7).map(|k| k as f64).collect();
        let p = local_maxima(&y);
        assert_eq!(separate(&y, &x, &p, 2.0), vec![false, true, false]);
        assert_eq!(separate(&y, &x, &p, 1.5), vec![true, true, true]);
    }
}
