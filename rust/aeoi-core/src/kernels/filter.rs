//! Digital filtering kernel (spec 10.25): b/a and second-order-section frequency response and the
//! transposed direct form II recursion (MATLAB filter / scipy lfilter), SOS cascade. signal.filter.filter is
//! built on these; filtfilt / freqz reuse them (spec 11.5 RI-1). IIR design lives in kernels::iir.
use crate::lti::C64;

pub use super::iir::Zpk;

fn c(re: f64) -> C64 {
    C64::new(re, 0.0)
}

/// H(e^{iω}) of b/a (descending powers of z, i.e. ascending powers of z⁻¹).
pub fn ba_eval_z(b: &[f64], a: &[f64], z: C64) -> C64 {
    let zi = c(1.0) / z;
    let h = |p: &[f64]| p.iter().rev().fold(c(0.0), |acc, v| acc * zi + v);
    h(b) / h(a)
}

/// H of an analog b/a at s (descending powers of s).
pub fn ba_eval_s(b: &[f64], a: &[f64], s: C64) -> C64 {
    crate::poly::polyval(b, s) / crate::poly::polyval(a, s)
}

pub fn sos_eval_z(sos: &[[f64; 6]], z: C64) -> C64 {
    sos.iter().fold(c(1.0), |acc, s| acc * ba_eval_z(&s[..3], &s[3..], z))
}

/// Transposed direct form II (MATLAB filter, scipy lfilter). b and a are padded to the same length m and
/// divided by a[0]. `zi` (length m − 1) is the initial state; returns (y, final state).
pub fn lfilter(b: &[f64], a: &[f64], x: &[f64], zi: Option<&[f64]>) -> (Vec<f64>, Vec<f64>) {
    let m = b.len().max(a.len());
    let a0 = a[0];
    let bn: Vec<f64> = (0..m).map(|i| b.get(i).copied().unwrap_or(0.0) / a0).collect();
    let an: Vec<f64> = (0..m).map(|i| a.get(i).copied().unwrap_or(0.0) / a0).collect();
    let mut z: Vec<f64> = match zi {
        Some(v) => v.to_vec(),
        None => vec![0.0; m - 1],
    };
    let mut y = Vec::with_capacity(x.len());
    for &xn in x {
        let yn = if m > 1 { z[0] + bn[0] * xn } else { bn[0] * xn };
        for i in 0..m.saturating_sub(1) {
            let next = if i + 1 < m - 1 { z[i + 1] } else { 0.0 };
            z[i] = next + bn[i + 1] * xn - an[i + 1] * yn;
        }
        y.push(yn);
    }
    (y, z)
}

/// Cascade of second-order sections, each by `lfilter` (scipy sosfilt). zi: per section, 2 values.
/// Returns (y, final states, the output of every section).
pub fn sosfilt(sos: &[[f64; 6]], x: &[f64], zi: Option<&[[f64; 2]]>) -> (Vec<f64>, Vec<[f64; 2]>, Vec<Vec<f64>>) {
    let mut cur = x.to_vec();
    let mut zf = Vec::with_capacity(sos.len());
    let mut stages = Vec::with_capacity(sos.len());
    for (l, s) in sos.iter().enumerate() {
        let z0 = zi.map(|z| z[l]);
        let (y, z) = lfilter(&s[..3], &s[3..], &cur, z0.as_ref().map(|v| &v[..]));
        zf.push([z[0], z[1]]);
        stages.push(y.clone());
        cur = y;
    }
    (cur, zf, stages)
}

/// Steady-state initial state of `lfilter` for a constant input 1 (MATLAB filtfilt's zi, scipy lfilter_zi;
/// spec 10.50 FF-2), in closed form for the transposed direct form II: with b, a padded to length m and divided
/// by a0, G = Σb/Σa, z_{m−2} = b_{m−1} − a_{m−1}·G, z_i = b_{i+1} − a_{i+1}·G + z_{i+1}. None when |Σa| ≤ 4·m·u·Σ|a|
/// (a pole at z = 1, or numerically indistinguishable from one: no steady state). Returns m − 1 values.
pub fn lfilter_zi(b: &[f64], a: &[f64]) -> Option<Vec<f64>> {
    let m = b.len().max(a.len());
    let a0 = a[0];
    let bn: Vec<f64> = (0..m).map(|i| b.get(i).copied().unwrap_or(0.0) / a0).collect();
    let an: Vec<f64> = (0..m).map(|i| a.get(i).copied().unwrap_or(0.0) / a0).collect();
    // no steady state when z = 1 is a pole or indistinguishable from one (spec 10.50 FF-2, v0.4.35): the
    // left-to-right sum is within 4·m·u·Σ|a| of zero (any summation order errs by less than (m − 1)·u·Σ|a|)
    let sa: f64 = an.iter().sum();
    let sabs: f64 = an.iter().map(|v| v.abs()).sum();
    if sa.abs() <= 4.0 * m as f64 * (f64::EPSILON / 2.0) * sabs {
        return None;
    }
    let g = bn.iter().sum::<f64>() / sa;
    let mut z = vec![0.0; m.saturating_sub(1)];
    for i in (0..m.saturating_sub(1)).rev() {
        z[i] = bn[i + 1] - an[i + 1] * g + if i + 1 < m - 1 { z[i + 1] } else { 0.0 };
    }
    Some(z)
}

/// Zero-phase forward–backward filtering of one channel (MATLAB filtfilt; spec 10.50 FF-1 – FF-3): the signal is
/// extended at both ends by odd reflection of `nfact` samples (2·x₀ − x[nfact..1], 2·x_{N−1} − x[N−2..N−1−nfact]),
/// filtered forward with initial state zi·(first sample), reversed, filtered again with zi·(first sample of the
/// reversed sequence), reversed, and the extension cut off. For sos, each section in turn with its own zi scaled by
/// the first sample of that section's input (done by the operator). Returns (y, extended input, forward pass,
/// backward pass) — the two passes over the extended signal, for the difference-equation check.
pub fn filtfilt_ba(b: &[f64], a: &[f64], zi: &[f64], x: &[f64], nfact: usize) -> (Vec<f64>, Vec<f64>, Vec<f64>, Vec<f64>) {
    let ext = odd_extend(x, nfact);
    let z0: Vec<f64> = zi.iter().map(|v| v * ext[0]).collect();
    let (y1, _) = lfilter(b, a, &ext, Some(&z0));
    let r: Vec<f64> = y1.iter().rev().copied().collect();
    let z1: Vec<f64> = zi.iter().map(|v| v * r[0]).collect();
    let (y2, _) = lfilter(b, a, &r, Some(&z1));
    let n = x.len();
    let y: Vec<f64> = y2.iter().rev().skip(nfact).take(n).copied().collect();
    (y, ext, y1, y2)
}

/// The odd-reflection extension of FF-2.
pub fn odd_extend(x: &[f64], nfact: usize) -> Vec<f64> {
    let n = x.len();
    let mut ext = Vec::with_capacity(n + 2 * nfact);
    for k in (1..=nfact).rev() {
        ext.push(2.0 * x[0] - x[k]);
    }
    ext.extend_from_slice(x);
    for k in 1..=nfact {
        ext.push(2.0 * x[n - 1] - x[n - 1 - k]);
    }
    ext
}

/// MATLAB resample(x, p, q, n, beta) filter (v0.4.54, spec 10.81): firls(2·n·max(p, q), [0 2fc 2fc 1], [1 1 0 0])
/// with fc = 1/(2·max(p, q)) — for equal weights and these bands firls is the truncated ideal low-pass
/// h_k = 2fc·sinc(2fc·k), k = −n·max(p, q) … n·max(p, q) — times kaiser(L, beta), scaled so Σh = p (compensated sum).
pub fn resample_filter(p: usize, q: usize, n: usize, beta: f64) -> Vec<f64> {
    let pq = p.max(q);
    let half = n * pq;
    let len = 2 * half + 1;
    let w = super::window::kaiser(len, beta);
    let fc2 = 1.0 / pq as f64;
    let mut h: Vec<f64> = (0..len).map(|k| fc2 * super::window::sinc(fc2 * (k as f64 - half as f64)) * w[k]).collect();
    let mut acc = super::sum::Neumaier::default();
    for &v in &h {
        acc.add(v);
    }
    let s = acc.value();
    for v in h.iter_mut() {
        *v = p as f64 * *v / s;
    }
    h
}

/// MATLAB resample's alignment for a filter of length `len` (odd): `nz` leading zeros so that the downsampling
/// by q hits the centre tap, and the number of leading output samples dropped (`delay`).
pub fn resample_alignment(len: usize, q: usize) -> (usize, usize) {
    let lhalf = (len - 1) / 2;
    let nz = q - lhalf % q; // MATLAB floor(q − mod(Lhalf, q)): q when Lhalf is a multiple of q
    let delay = (lhalf + nz) / q;
    (nz, delay)
}

/// Output samples `first .. first + count` of upfirdn(x, h_padded, p, q) (upsample by p, filter, downsample by q),
/// where h_padded is `nz` zeros followed by `h` (and zeros beyond). y[m] = Σ_i x[i]·h_padded[m·q − i·p], summed in
/// increasing i with Dot2 (compensated dot product).
pub fn upfirdn_window(x: &[f64], h: &[f64], nz: usize, p: usize, q: usize, first: usize, count: usize) -> Vec<f64> {
    let lh = h.len() + nz;
    (first..first + count)
        .map(|m| {
            let t = m * q; // index into the upsampled-and-filtered sequence
            // terms with 0 ≤ t − i·p < lh  ⇔  i ∈ [ceil((t − lh + 1)/p), floor(t/p)]
            let i_hi = (t / p).min(x.len().saturating_sub(1));
            let i_lo = if t + 1 > lh { (t + 1 - lh).div_ceil(p) } else { 0 };
            let mut acc = super::sum::Dot2::default();
            if x.is_empty() || i_lo > i_hi {
                return 0.0;
            }
            for i in i_lo..=i_hi {
                let k = t - i * p;
                if k >= nz {
                    acc.add_prod(x[i], h[k - nz]);
                }
            }
            let (hi, lo) = acc.hi_lo();
            hi + lo
        })
        .collect()
}
