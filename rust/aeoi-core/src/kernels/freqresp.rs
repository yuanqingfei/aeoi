//! Frequency-response kernel: evaluation points (s = jω, or z = e^{jωTs}), transfer-function evaluation by
//! Horner with a first-order a-priori error bound (Higham 2002 §5.1), zpk products with their bound, the
//! state-space resolvent C(sI − A)⁻¹B + D, and the phase conventions (wrap, unwrap). Shared by bode, margin
//! and later nyquist / nichols / dcgain / freqz (spec 11.5 RI-1).
use crate::lti::C64;
use nalgebra::DMatrix;

/// unit roundoff
pub const U: f64 = f64::EPSILON / 2.0;

/// γ_k = k·u / (1 − k·u)
pub fn gamma(k: usize) -> f64 {
    let ku = k as f64 * U;
    ku / (1.0 - ku)
}

/// The evaluation point for frequency ω (rad/s): jω (continuous, ts = 0) or e^{jωTs} (discrete).
pub fn s_of(w: f64, ts: f64) -> C64 {
    if ts > 0.0 { C64::from_polar(1.0, w * ts) } else { C64::new(0.0, w) }
}

/// Horner evaluation with the running condition sum Σ|a_k||s|^k (Higham 2002 §5.1).
pub fn horner(p: &[f64], s: C64) -> (C64, f64) {
    let mut v = C64::new(0.0, 0.0);
    let mut mag = 0.0;
    let sa = s.norm();
    for &a in p {
        v = v * s + a;
        mag = mag * sa + a.abs();
    }
    (v, mag)
}

/// num(s)/den(s) with its first-order relative error bound (numerator + denominator, without the final
/// rounding); None when s is a pole or numerically indistinguishable from one (bound ≥ 1/2).
pub fn tf_point(num: &[f64], den: &[f64], s: C64) -> Option<(C64, f64)> {
    let (nv, nm) = horner(num, s);
    let (dv, dm) = horner(den, s);
    let bd = gamma(2 * den.len()) * dm / dv.norm();
    if dv.norm() == 0.0 || bd >= 0.5 {
        return None;
    }
    let bn = if nv.norm() == 0.0 { 0.0 } else { gamma(2 * num.len()) * nm / nv.norm() };
    Some((nv / dv, bn + bd))
}

/// k·Π(s − z)/Π(s − p) with the bound Σ u(|s|+|r|)/|s − r| + (n_z + n_p + 1)u; None at a pole.
pub fn zpk_point(z: &[C64], p: &[C64], gain: f64, s: C64) -> Option<(C64, f64)> {
    let mut v = C64::new(gain, 0.0);
    let mut b = 0.0;
    for zz in z {
        let d = s - zz;
        if d.norm() != 0.0 {
            b += U * (s.norm() + zz.norm()) / d.norm();
        }
        v *= d;
    }
    for pp in p {
        let d = s - pp;
        if d.norm() == 0.0 || U * (s.norm() + pp.norm()) / d.norm() >= 0.5 {
            return None;
        }
        b += U * (s.norm() + pp.norm()) / d.norm();
        v /= d;
    }
    Some((v, b + (z.len() + p.len() + 1) as f64 * U))
}

/// Resolvent X = (sI − A)⁻¹B for complexified A, B; also returns the matrix sI − A (for condition
/// estimates). None if singular.
pub fn resolvent(ac: &DMatrix<C64>, bc: &DMatrix<C64>, s: C64) -> Option<(DMatrix<C64>, DMatrix<C64>)> {
    let n = ac.nrows();
    let m = DMatrix::<C64>::identity(n, n) * s - ac;
    let x = super::nalg::csolve(&m, bc)?;
    Some((x, m))
}

/// Map an angle (deg) into (c − 180, c + 180].
pub fn wrap_to(p: f64, c: f64) -> f64 {
    p - 360.0 * ((p - c - 180.0) / 360.0).ceil()
}

/// Magnitude (dB) and phase (deg) of one channel's response along the frequency grid: wrapped into
/// (center − 180, center + 180], or unwrapped from the first point's wrapped value. A zero response gives
/// −∞ dB and NaN phase (and does not move the unwrap reference). Returns the number of zero points.
pub fn mag_phase(h: &[C64], unwrap: bool, center: f64, mag: &mut [f64], phase: &mut [f64]) -> usize {
    let mut prev_arg: Option<f64> = None;
    let mut prev_phase = 0.0;
    let mut zero_hits = 0usize;
    for (k, v) in h.iter().enumerate() {
        if v.norm() == 0.0 {
            mag[k] = f64::NEG_INFINITY;
            phase[k] = f64::NAN;
            zero_hits += 1;
            continue;
        }
        mag[k] = 20.0 * v.norm().log10();
        let arg = v.im.atan2(v.re).to_degrees();
        let ph = match (unwrap, prev_arg) {
            (true, Some(pa)) => prev_phase + wrap_to(arg - pa, 0.0),
            _ => wrap_to(arg, center),
        };
        phase[k] = ph;
        prev_arg = Some(arg);
        prev_phase = ph;
    }
    zero_hits
}

/// Map an angle (rad) into (−π, π]: the radian form of `wrap_to(p, 0)` (BD-6), f64 order
/// p − 2π·⌈(p − π)/(2π)⌉ with 2π = `std::f64::consts::TAU` and π = `std::f64::consts::PI`.
pub fn wrap_rad(p: f64) -> f64 {
    p - std::f64::consts::TAU * ((p - std::f64::consts::PI) / std::f64::consts::TAU).ceil()
}

/// Unwrapped argument (rad) of a complex sequence, the BD-6 rule in radians (spec 10.71 HB-4, RI-1 with
/// mag_phase): the first non-zero point takes wrap_rad(atan2), in (−π, π]; each later non-zero point adds the wrapped
/// difference of consecutive atan2 values to the previous phase. A zero point gets NaN and does not move
/// the reference.
pub fn unwrap_arg_rad(z: &[C64]) -> Vec<f64> {
    let mut out = vec![f64::NAN; z.len()];
    let mut prev: Option<(f64, f64)> = None; // (atan2, phase)
    for (k, v) in z.iter().enumerate() {
        if v.re == 0.0 && v.im == 0.0 {
            continue;
        }
        let a = v.im.atan2(v.re);
        let ph = match prev {
            Some((pa, pp)) => pp + wrap_rad(a - pa),
            None => wrap_rad(a),
        };
        out[k] = ph;
        prev = Some((a, ph));
    }
    out
}

/// SISO num/den at frequency ω by plain polynomial evaluation (no bound).
pub fn tf_siso(num: &[f64], den: &[f64], w: f64, ts: f64) -> C64 {
    let s = s_of(w, ts);
    crate::poly::polyval(num, s) / crate::poly::polyval(den, s)
}

// ---------------------------------------------------------------------------------------------------------
// DC gain (spec D-2): G(s0), s0 = 0 (continuous) or z0 = 1 (discrete). Shared by control.lti.dcgain,
// control.lti.poles_zeros (dcgain field) and control.lti.step / stepinfo (steady state), RI-1. Moved here
// from poles_zeros.rs / step.rs in v0.4.36 (arithmetic unchanged).

/// The DC evaluation point: 0 (continuous) or 1 (discrete).
pub fn dc_point(ts: f64) -> f64 {
    if ts > 0.0 { 1.0 } else { 0.0 }
}

/// M = s0·I − A: −A (continuous) or I − A (discrete).
pub fn dc_system_matrix(a: &DMatrix<f64>, ts: f64) -> DMatrix<f64> {
    let n = a.nrows();
    if ts > 0.0 { DMatrix::identity(n, n) - a } else { -a.clone() }
}

/// Direct solve M X = B, G = C X + D (None if LU breaks down). Returns (X, G).
pub fn dc_solve(m: &DMatrix<f64>, b: &DMatrix<f64>, c: &DMatrix<f64>, d: &DMatrix<f64>) -> Option<(DMatrix<f64>, DMatrix<f64>)> {
    crate::kernels::nalg::solve(m, b).map(|x| {
        let g = c * &x + d;
        (x, g)
    })
}

/// DC gain of a SISO zpk at s0 with cancellation of the roots within tol·(1 + |s0|) of s0: equal counts cancel,
/// more zeros give 0, more poles give ±Inf with the sign of the limit along the real axis from s0⁺.
pub fn zpk_dc(z: &[C64], p: &[C64], k: f64, s0: f64, tol: f64) -> f64 {
    let at = |r: &C64| (r - s0).norm() <= tol * (1.0 + s0.abs());
    let nz0 = z.iter().filter(|r| at(r)).count() as isize;
    let np0 = p.iter().filter(|r| at(r)).count() as isize;
    let mut v = k;
    for r in z.iter().filter(|r| !at(r)) {
        v *= (C64::new(s0, 0.0) - r).re.signum() * (C64::new(s0, 0.0) - r).norm();
    }
    for r in p.iter().filter(|r| !at(r)) {
        v /= (C64::new(s0, 0.0) - r).re.signum() * (C64::new(s0, 0.0) - r).norm();
    }
    if nz0 > np0 || k == 0.0 {
        0.0
    } else if nz0 == np0 {
        v
    } else {
        v.signum() * f64::INFINITY
    }
}

/// Direct-solve data of the ss path (for the E-11b residual of M X = B).
pub struct DcSolve {
    pub m: DMatrix<f64>,
    pub x: DMatrix<f64>,
    pub rcond: f64,
}

/// DC gain matrix [ny, nu] with the method used and, on the ss direct path, the solve data.
pub struct DcGain {
    pub g: DMatrix<f64>,
    pub method: &'static str,
    pub solve: Option<DcSolve>,
    /// ss path: 1/κ₂(M) (1 when n = 0); None for tf / zpk
    pub rcond: Option<f64>,
}

/// rcond threshold of the ss direct path: below it, A − s0·I is treated as numerically singular and each
/// element is taken as the zpk limit of its SISO channel (cancellation tolerance 1e-8).
pub const DC_RCOND_MIN: f64 = 1e-13;

/// DC gain by representation (spec D-2):
/// tf — exact common factors s^k removed (continuous: trailing zeros in both), then num(s0)/den(s0);
///      den(s0) = 0: ±Inf with the sign of num(s0) (0/0: NaN);
/// zpk — product with cancellation of roots within 1e-12·(1 + |s0|) of s0 (zpk_dc);
/// ss — n = 0: D; 1/κ₂(M) > 1e-13: D + C·M⁻¹·B by LU; otherwise per-element zpk limit of the SISO
///      channel (ss2zpk_siso, cancellation tolerance 1e-8; a channel whose zeros are undefined gives 0).
pub fn dcgain(sys: &crate::lti::Lti) -> DcGain {
    use crate::lti::Lti;
    let ts = sys.ts();
    let (ny, nu) = sys.dims();
    let s0 = dc_point(ts);
    match sys {
        Lti::Tf { num: n, den, .. } => {
            let mut g = DMatrix::zeros(ny, nu);
            for i in 0..ny {
                for j in 0..nu {
                    let (mut a, mut b) = (n[i][j].clone(), den[i][j].clone());
                    if ts == 0.0 {
                        // exact common factors s^k (trailing zeros in both)
                        while a.len() > 1 && b.len() > 1 && *a.last().unwrap() == 0.0 && *b.last().unwrap() == 0.0 {
                            a.pop();
                            b.pop();
                        }
                    }
                    let (nv, dv) = (crate::poly::polyval_r(&a, s0), crate::poly::polyval_r(&b, s0));
                    g[(i, j)] = if dv != 0.0 { nv / dv } else if nv != 0.0 { nv.signum() * f64::INFINITY } else { f64::NAN };
                }
            }
            DcGain { g, method: "polynomial_evaluation_with_exact_cancellation", solve: None, rcond: None }
        }
        Lti::Zpk { z, p, k, .. } => DcGain { g: DMatrix::from_element(1, 1, zpk_dc(z, p, *k, s0, 1e-12)), method: "zpk_product_with_cancellation", solve: None, rcond: None },
        Lti::Ss { .. } => {
            let ss = sys.to_ss();
            let n = ss.a.nrows();
            if n == 0 {
                return DcGain { g: ss.d.clone(), method: "D", solve: None, rcond: Some(1.0) };
            }
            let m = dc_system_matrix(&ss.a, ts);
            let rc = 1.0 / crate::linalg::cond2(&m);
            if rc > DC_RCOND_MIN {
                if let Some((x, g)) = dc_solve(&m, &ss.b, &ss.c, &ss.d) {
                    return DcGain { g, method: if ts > 0.0 { "D + C(I−A)⁻¹B" } else { "D − C A⁻¹ B" }, solve: Some(DcSolve { m, x, rcond: rc }), rcond: Some(rc) };
                }
            }
            let mut g = DMatrix::zeros(ny, nu);
            for i in 0..ny {
                for j in 0..nu {
                    let sub = crate::lti::SsData { a: ss.a.clone(), b: ss.b.columns(j, 1).into_owned(), c: ss.c.rows(i, 1).into_owned(), d: DMatrix::from_element(1, 1, ss.d[(i, j)]), ts: ss.ts };
                    g[(i, j)] = match crate::sysalg::ss2zpk_siso(&sub) {
                        Ok((z, p, k, _)) => zpk_dc(&z, &p, k, s0, 1e-8),
                        Err(_) => 0.0,
                    };
                }
            }
            DcGain { g, method: "per_element_zpk_limit (A numerically singular)", solve: None, rcond: Some(rc) }
        }
    }
}

/// D-2 warnings for a DC-gain matrix: W.DOMAIN.INFINITE_DC_GAIN (±Inf channels), W.DOMAIN.UNDEFINED_DC_GAIN (NaN).
pub fn dc_warnings(g: &DMatrix<f64>, ts: f64) -> Vec<crate::error::Warning> {
    use crate::error::Warning;
    let mut out = Vec::new();
    let ninf = g.iter().filter(|v| v.is_infinite()).count();
    let nnan = g.iter().filter(|v| v.is_nan()).count();
    if ninf > 0 {
        out.push(Warning::new("W.DOMAIN.INFINITE_DC_GAIN", format!("{ninf} 个通道在 {} 处有未对消的极点，DC 增益为 ±Inf（符号取实轴上 {} 一侧的极限）。", if ts > 0.0 { "z = 1" } else { "s = 0" }, if ts > 0.0 { "z → 1⁺" } else { "s → 0⁺" })).path("/system"));
    }
    if nnan > 0 {
        out.push(Warning::new("W.DOMAIN.UNDEFINED_DC_GAIN", format!("{nnan} 个通道出现 0/0（数值上无法对消），DC 增益为 NaN。")).path("/system"));
    }
    out
}
