//! Named window functions (spec 10.64 FI-2, 10.65; v0.4.41); sinc, Bessel I0 and the Kaiser window (v0.4.54, resample).
//!
//! Symmetric length M: w[k] = f(k/(M−1)), k = 0..M−1; M = 1 is [1]. Periodic length M (M ≥ 2) is the
//! first M samples of a symmetric window of length M + 1 (scipy `sym=False` / `get_window(fftbins=True)`).
//! M = 1 is [1] for both symmetries (the same guard as scipy `_len_guards` and MATLAB). Cosine and
//! absolute value go through the bundled libm (M-7a).

use aeoi_libm::libm;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum WindowKind {
    Rectangular,
    Hann,
    Hamming,
    Blackman,
    Bartlett,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Symmetry {
    Symmetric,
    Periodic,
}

impl WindowKind {
    /// Canonical name, or a documented alias (`hanning`, `rectwin`, `boxcar`).
    pub fn parse(name: &str) -> Option<Self> {
        Some(match name {
            "rectangular" | "rectwin" | "boxcar" => Self::Rectangular,
            "hann" | "hanning" => Self::Hann,
            "hamming" => Self::Hamming,
            "blackman" => Self::Blackman,
            "bartlett" => Self::Bartlett,
            _ => return None,
        })
    }

    pub fn name(self) -> &'static str {
        match self {
            Self::Rectangular => "rectangular",
            Self::Hann => "hann",
            Self::Hamming => "hamming",
            Self::Blackman => "blackman",
            Self::Bartlett => "bartlett",
        }
    }
}

/// Normalised sinc, sin(πx)/(πx), sinc(0) = 1 (MATLAB sinc). Shared by fir1 and resample (RI-1).
pub fn sinc(x: f64) -> f64 {
    if x == 0.0 {
        1.0
    } else {
        let px = std::f64::consts::PI * x;
        libm::sin(px) / px
    }
}

/// Modified Bessel function of the first kind, order 0: the power series Σ ((x/2)^k / k!)², summed until a term
/// no longer changes the sum (all terms positive, so the relative error is a few u). Callers keep |x| ≤ 700.
pub fn bessel_i0(x: f64) -> f64 {
    let q = 0.25 * x * x;
    let (mut term, mut sum) = (1.0f64, 1.0f64);
    let mut k = 1.0f64;
    loop {
        term *= q / (k * k);
        let next = sum + term;
        if next == sum {
            return sum;
        }
        sum = next;
        k += 1.0;
    }
}

/// Symmetric Kaiser window of length n (MATLAB kaiser(n, beta)): w[k] = I0(β·sqrt(1 − (2k/(n−1) − 1)²)) / I0(β).
/// Computed for k ≤ (n−1)/2 and mirrored, so it is exactly symmetric. Used by resample (v0.4.54).
pub fn kaiser(n: usize, beta: f64) -> Vec<f64> {
    if n == 0 {
        return Vec::new();
    }
    if n == 1 {
        return vec![1.0];
    }
    let den = bessel_i0(beta);
    let m = (n - 1) as f64;
    let mut w = vec![0.0; n];
    for k in 0..n.div_ceil(2) {
        let r = 2.0 * k as f64 / m - 1.0;
        let v = bessel_i0(beta * libm::sqrt((1.0 - r * r).max(0.0))) / den;
        w[k] = v;
        w[n - 1 - k] = v;
    }
    w
}

/// Length-`n` window. `n = 0` returns an empty vector (callers reject that).
pub fn window(kind: WindowKind, n: usize, sym: Symmetry) -> Vec<f64> {
    if n == 0 {
        return Vec::new();
    }
    if n == 1 {
        return vec![1.0];
    }
    match sym {
        Symmetry::Symmetric => symmetric(kind, n),
        Symmetry::Periodic => {
            let mut w = symmetric(kind, n + 1);
            w.pop();
            w
        }
    }
}

fn symmetric(kind: WindowKind, m: usize) -> Vec<f64> {
    if m <= 1 {
        return vec![1.0; m];
    }
    let den = (m - 1) as f64;
    (0..m).map(|k| eval(kind, k as f64 / den)).collect()
}

fn eval(kind: WindowKind, x: f64) -> f64 {
    let twopi = 2.0 * std::f64::consts::PI * x;
    match kind {
        WindowKind::Rectangular => 1.0,
        WindowKind::Hann => 0.5 - 0.5 * libm::cos(twopi),
        WindowKind::Hamming => 0.54 - 0.46 * libm::cos(twopi),
        WindowKind::Blackman => 0.42 - 0.5 * libm::cos(twopi) + 0.08 * libm::cos(2.0 * twopi),
        WindowKind::Bartlett => 1.0 - libm::fabs(2.0 * x - 1.0),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn length_one_is_one() {
        for kind in [WindowKind::Hamming, WindowKind::Hann, WindowKind::Blackman, WindowKind::Bartlett, WindowKind::Rectangular] {
            assert_eq!(window(kind, 1, Symmetry::Symmetric), vec![1.0]);
            assert_eq!(window(kind, 1, Symmetry::Periodic), vec![1.0]);
        }
    }

    #[test]
    fn periodic_is_symmetric_plus_one_without_last() {
        for kind in [WindowKind::Hamming, WindowKind::Hann, WindowKind::Blackman, WindowKind::Bartlett, WindowKind::Rectangular] {
            for n in [2usize, 3, 4, 5, 8, 64] {
                let p = window(kind, n, Symmetry::Periodic);
                let s = window(kind, n + 1, Symmetry::Symmetric);
                assert_eq!(p, s[..n].to_vec(), "{kind:?} n={n}");
            }
        }
    }

    #[test]
    fn hamming_symmetric_endpoints_and_center() {
        let w = window(WindowKind::Hamming, 5, Symmetry::Symmetric);
        assert!((w[0] - 0.08).abs() < 1e-15);
        assert!((w[2] - 1.0).abs() < 1e-15);
        assert!((w[0] - w[4]).abs() < 1e-15);
        assert!((w[1] - w[3]).abs() < 1e-15);
    }

    #[test]
    fn aliases() {
        assert_eq!(WindowKind::parse("hanning"), Some(WindowKind::Hann));
        assert_eq!(WindowKind::parse("rectwin"), Some(WindowKind::Rectangular));
        assert_eq!(WindowKind::parse("boxcar"), Some(WindowKind::Rectangular));
        assert_eq!(WindowKind::parse("kaiser"), None);
    }
}
