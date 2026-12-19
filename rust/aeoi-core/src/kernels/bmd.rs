//! Continuous dose-response / benchmark-dose (BMD) kernel (spec 10.97, v0.5.3).
//!
//! Eight EPA BMDS continuous models are fitted by normal-constant-variance maximum likelihood
//! through the shared projected Levenberg–Marquardt kernel (`kernels::lsq`, RI-1). The BMD is the
//! positive dose at which the monotone (restricted) model reaches the BMR target; BMDL / BMDU are
//! one-sided profile-likelihood bounds at the BMDS threshold χ²_{1,2c−1}/2 = z_c²/2.
//! Model parameters are solved in closed form at a fixed candidate BMD, so every profile point is
//! a smaller bounded least-squares fit on the remaining parameters.
use crate::error::OpError;
use crate::kernels::bracket::{self, Stop};
use crate::kernels::dist::{gamma_pair, norm_pair};
use crate::kernels::lsq::levenberg_marquardt_bounded_tol;
use aeoi_libm::libm;

pub const MAX_MODELS: usize = 8;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Model {
    Lin,
    Poly2,
    Power,
    Hill,
    Exp2,
    Exp3,
    Exp4,
    Exp5,
}

pub const ALL_MODELS: [Model; 8] = [Model::Lin, Model::Poly2, Model::Power, Model::Hill, Model::Exp2, Model::Exp3, Model::Exp4, Model::Exp5];

impl Model {
    pub fn from_name(s: &str) -> Option<Model> {
        Some(match s {
            "Lin" => Model::Lin,
            "Poly2" => Model::Poly2,
            "Power" => Model::Power,
            "Hill" => Model::Hill,
            "Exp2" => Model::Exp2,
            "Exp3" => Model::Exp3,
            "Exp4" => Model::Exp4,
            "Exp5" => Model::Exp5,
            _ => return None,
        })
    }
    pub fn name(self) -> &'static str {
        match self {
            Model::Lin => "Lin",
            Model::Poly2 => "Poly2",
            Model::Power => "Power",
            Model::Hill => "Hill",
            Model::Exp2 => "Exp2",
            Model::Exp3 => "Exp3",
            Model::Exp4 => "Exp4",
            Model::Exp5 => "Exp5",
        }
    }
    pub fn mean_params(self) -> usize {
        match self {
            Model::Lin | Model::Exp2 => 2,
            Model::Poly2 | Model::Power | Model::Exp3 | Model::Exp4 => 3,
            Model::Hill | Model::Exp5 => 4,
        }
    }
    pub fn param_names(self) -> &'static [&'static str] {
        match self {
            Model::Lin => &["g", "beta"],
            Model::Poly2 => &["g", "beta1", "beta2"],
            Model::Power => &["g", "v", "n"],
            Model::Hill => &["g", "v", "k", "n"],
            Model::Exp2 => &["a", "b"],
            Model::Exp3 => &["a", "b", "d"],
            Model::Exp4 => &["a", "b", "c"],
            Model::Exp5 => &["a", "b", "c", "d"],
        }
    }
    /// Exponential models assume a strictly positive response scale.
    pub fn requires_positive(self) -> bool {
        matches!(self, Model::Exp2 | Model::Exp3 | Model::Exp4 | Model::Exp5)
    }
}

#[derive(Clone, Debug)]
pub struct BmdData {
    pub dose: Vec<f64>,
    pub n: Vec<f64>,
    pub mean: Vec<f64>,
    pub sd: Vec<f64>,
    /// Raw observations of the control group (needed for empirical control quantiles).
    pub control_obs: Option<Vec<f64>>,
}

impl BmdData {
    pub fn groups(&self) -> usize {
        self.dose.len()
    }
    pub fn total_n(&self) -> f64 {
        self.n.iter().sum()
    }
    pub fn within_ss(&self) -> f64 {
        (0..self.groups()).map(|i| (self.n[i] - 1.0) * self.sd[i] * self.sd[i]).sum()
    }
    pub fn max_dose(&self) -> f64 {
        self.dose.iter().cloned().fold(0.0, f64::max)
    }
}

#[derive(Clone, Debug)]
pub struct ModelFit {
    pub model: Model,
    pub params: Vec<f64>,
    pub sse: f64,
    pub within_ss: f64,
    pub n_total: f64,
    pub sigma2: f64,
    pub log_likelihood: f64,
    pub aic: f64,
    pub lof_chi2: Option<f64>,
    pub lof_df: Option<usize>,
    pub lof_pvalue: Option<f64>,
    pub on_bound: Vec<String>,
    pub iterations: usize,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum BmrKind {
    Relative,
    Absolute,
    StdDev,
    Point,
    SampleMean,
    ModelMean,
    ControlQuantile,
}

impl BmrKind {
    pub fn from_name(s: &str) -> Option<BmrKind> {
        Some(match s {
            "relative" => BmrKind::Relative,
            "absolute" => BmrKind::Absolute,
            "std_dev" => BmrKind::StdDev,
            "point" => BmrKind::Point,
            "sample_mean" => BmrKind::SampleMean,
            "model_mean" => BmrKind::ModelMean,
            "control_quantile" => BmrKind::ControlQuantile,
            _ => return None,
        })
    }
    pub fn name(self) -> &'static str {
        match self {
            BmrKind::Relative => "relative",
            BmrKind::Absolute => "absolute",
            BmrKind::StdDev => "std_dev",
            BmrKind::Point => "point",
            BmrKind::SampleMean => "sample_mean",
            BmrKind::ModelMean => "model_mean",
            BmrKind::ControlQuantile => "control_quantile",
        }
    }
    pub fn default_value(self) -> Option<f64> {
        match self {
            BmrKind::Relative => Some(0.1),
            BmrKind::StdDev | BmrKind::SampleMean | BmrKind::ModelMean | BmrKind::ControlQuantile => Some(1.0),
            BmrKind::Absolute | BmrKind::Point => None,
        }
    }
    pub fn needs_raw_control(self) -> bool {
        self == BmrKind::ControlQuantile
    }
}

#[derive(Clone, Copy, Debug)]
pub struct BmrSpec {
    pub kind: BmrKind,
    pub value: f64,
}

/// BMR constraint mode used during profile-likelihood computation (spec 10.97 BMD-7).
///
/// The profile must enforce m_θ(b) = T(θ) at each candidate parameter vector θ, NOT hold T fixed at
/// the MLE value.
#[derive(Clone, Copy, Debug)]
pub enum ProfileBmr {
    /// Fixed target T independent of candidate parameters (Point, ControlQuantile, SampleMean).
    FixedTarget(f64),
    /// Relative change: m_θ(b) = m_θ(0) + sign * value * |m_θ(0)|, value > 0.
    Relative(f64),
    /// Constant shift from candidate m_θ(0): m_θ(b) = m_θ(0) + delta (Absolute, StdDev, ModelMean),
    /// where sign * delta > 0.
    FixedShift(f64),
}

pub fn model_eval(model: Model, sign: f64, p: &[f64], d: f64) -> f64 {
    match model {
        Model::Lin => p[0] + p[1] * d,
        Model::Poly2 => p[0] + p[1] * d + p[2] * d * d,
        Model::Power => p[0] + p[1] * libm::pow(d, p[2]),
        Model::Hill => {
            let h = if d == 0.0 {
                0.0
            } else {
                let dn = libm::pow(d, p[3]);
                let kn = libm::pow(p[2], p[3]);
                dn / (kn + dn)
            };
            p[0] + p[1] * h
        }
        Model::Exp2 => p[0] * libm::exp(p[1] * d),
        Model::Exp3 => p[0] * libm::exp(sign * libm::pow(p[1].abs() * d, p[2])),
        Model::Exp4 => {
            let e = libm::exp(-p[1] * d);
            p[0] * (p[2] - (p[2] - 1.0) * e)
        }
        Model::Exp5 => {
            let e = libm::exp(-libm::pow(p[1] * d, p[3]));
            p[0] * (p[2] - (p[2] - 1.0) * e)
        }
    }
}

/// Parameter bounds for the restricted (monotone in the adverse direction) form.
/// Parameter 0 is always the level parameter solved in closed form during profiling:
/// g for Lin / Poly2 / Power / Hill, a for Exp2–Exp5.
pub fn bounds(model: Model, sign: f64) -> (Vec<f64>, Vec<f64>) {
    let big = 1e12;
    let s_lo = if sign > 0.0 { 0.0 } else { -big };
    let s_hi = if sign > 0.0 { big } else { 0.0 };
    let b_lo = if sign > 0.0 { 1e-9 } else { -100.0 };
    let b_hi = if sign > 0.0 { 100.0 } else { -1e-9 };
    let c_lo = if sign > 0.0 { 1.0 + 1e-9 } else { 1e-9 };
    let c_hi = if sign > 0.0 { 1e6 } else { 1.0 - 1e-9 };
    match model {
        Model::Lin => (vec![-big, s_lo], vec![big, s_hi]),
        Model::Poly2 => (vec![-big, s_lo, s_lo], vec![big, s_hi, s_hi]),
        Model::Power => (vec![-big, s_lo, 1.0], vec![big, s_hi, 18.0]),
        Model::Hill => (vec![-big, s_lo, 1e-6, 1.0], vec![big, s_hi, 5.0, 18.0]),
        Model::Exp2 => (vec![1e-12, b_lo], vec![big, b_hi]),
        Model::Exp3 => (vec![1e-12, b_lo, 1.0], vec![big, b_hi, 18.0]),
        Model::Exp4 => (vec![1e-12, 1e-9, c_lo], vec![big, 100.0, c_hi]),
        Model::Exp5 => (vec![1e-12, 1e-9, c_lo, 1.0], vec![big, 100.0, c_hi, 18.0]),
    }
}

fn clamp_all(x: &mut [f64], lb: &[f64], ub: &[f64]) {
    for i in 0..x.len() {
        x[i] = x[i].clamp(lb[i], ub[i]);
    }
}

fn all_finite(x: &[f64]) -> bool {
    x.iter().all(|v| v.is_finite())
}

fn weighted_residuals(model: Model, sign: f64, data: &BmdData, p: &[f64]) -> Vec<f64> {
    (0..data.groups()).map(|i| data.n[i].sqrt() * (model_eval(model, sign, p, data.dose[i]) - data.mean[i])).collect()
}

/// Central-difference Jacobian of the weighted residuals with respect to the chosen coordinates.
fn fd_jacobian(
    model: Model,
    sign: f64,
    data: &BmdData,
    r0: &[f64],
    coord: &[f64],
    lb: &[f64],
    ub: &[f64],
    build: &dyn Fn(&[f64]) -> Option<Vec<f64>>,
) -> Option<Vec<Vec<f64>>> {
    let m = r0.len();
    let n = coord.len();
    let mut j = vec![vec![0.0; n]; m];
    for c in 0..n {
        let h = 1e-6 * coord[c].abs().max(1.0);
        let mut xp = coord.to_vec();
        let mut xm = coord.to_vec();
        xp[c] = (coord[c] + h).min(ub[c]);
        xm[c] = (coord[c] - h).max(lb[c]);
        let (hp, hm) = (xp[c] - coord[c], coord[c] - xm[c]);
        if hp == 0.0 && hm == 0.0 {
            return None;
        }
        let pp = build(&xp)?;
        let pm = build(&xm)?;
        let rp = weighted_residuals(model, sign, data, &pp);
        let rm = weighted_residuals(model, sign, data, &pm);
        if !all_finite(&rp) || !all_finite(&rm) {
            return None;
        }
        for i in 0..m {
            j[i][c] = if hp > 0.0 && hm > 0.0 {
                (rp[i] - rm[i]) / (hp + hm)
            } else if hp > 0.0 {
                (rp[i] - r0[i]) / hp
            } else {
                (r0[i] - rm[i]) / hm
            };
        }
    }
    Some(j)
}

fn fit_full_once(model: Model, sign: f64, data: &BmdData, start: &[f64], max_iter: usize, check: &dyn Fn() -> Result<(), OpError>) -> Option<(Vec<f64>, f64, usize)> {
    let (lb, ub) = bounds(model, sign);
    let mut x0 = start.to_vec();
    if x0.len() != lb.len() {
        return None;
    }
    clamp_all(&mut x0, &lb, &ub);
    let r0 = weighted_residuals(model, sign, data, &x0);
    if !all_finite(&r0) {
        return None;
    }
    let j0 = fd_jacobian(model, sign, data, &r0, &x0, &lb, &ub, &|q| Some(q.to_vec()))?;
    let mut j_flat = Vec::with_capacity(data.groups() * x0.len());
    for row in &j0 {
        j_flat.extend_from_slice(row);
    }
    let mut fj = |x: &[f64]| -> (Vec<f64>, Vec<f64>) {
        let r = weighted_residuals(model, sign, data, x);
        let (l, u) = bounds(model, sign);
        let mut jj = fd_jacobian(model, sign, data, &r, x, &l, &u, &|q| Some(q.to_vec())).unwrap_or_else(|| vec![vec![0.0; x.len()]; data.groups()]);
        let mut flat = Vec::with_capacity(data.groups() * x.len());
        for row in &mut jj {
            flat.append(row);
        }
        (r, flat)
    };
    let s = levenberg_marquardt_bounded_tol(&mut fj, x0, r0, j_flat, &lb, &ub, max_iter, check, 1e-8).ok()?;
    if !s.converged || s.stalled || s.svd_failed {
        return None;
    }
    let sse = s.residual.iter().map(|v| v * v).sum::<f64>();
    if !sse.is_finite() {
        return None;
    }
    Some((s.x, sse, s.iters))
}

/// A small set of data-driven starts per model; the best converged SSE wins.
fn starts(model: Model, sign: f64, data: &BmdData, lb: &[f64], ub: &[f64]) -> Vec<Vec<f64>> {
    let g = data.groups();
    let dmax = data.max_dose().max(1.0);
    let y0 = data.mean[0];
    let ylast = data.mean[g - 1];
    let range = (ylast - y0).abs().max(1e-6);
    let mut out: Vec<Vec<f64>> = Vec::new();
    let mut push = |mut v: Vec<f64>| {
        if all_finite(&v) && v.len() == lb.len() {
            clamp_all(&mut v, lb, ub);
            out.push(v);
        }
    };
    match model {
        Model::Lin => {
            let mut s = vec![y0, sign * range / dmax];
            s[1] = if sign > 0.0 { s[1].max(1e-8) } else { s[1].min(-1e-8) };
            push(s);
        }
        Model::Poly2 => {
            let mut s = vec![y0, sign * range / dmax, sign * 1e-8];
            s[1] = if sign > 0.0 { s[1].max(1e-8) } else { s[1].min(-1e-8) };
            push(s);
            push(vec![y0, sign * 1e-8, sign * range / (dmax * dmax)]);
        }
        Model::Power => {
            for n in [1.0, 1.5, 2.0, 3.0, 5.0, 8.0] {
                let v = sign * range / libm::pow(dmax, n);
                push(vec![y0, v, n]);
            }
        }
        Model::Hill => {
            for k in [0.25 * dmax, 0.5 * dmax, dmax, 2.0 * dmax] {
                for n in [1.0, 2.0] {
                    let dn = libm::pow(dmax, n);
                    let hn = dn / (libm::pow(k, n) + dn);
                    let v = sign * range / hn.max(1e-6);
                    push(vec![y0, v, k, n]);
                }
            }
        }
        Model::Exp2 => {
            let slope = fit_log_slope(data);
            for b in [slope, sign * 0.2 / dmax, sign * 1.0 / dmax, sign * 3.0 / dmax] {
                let a = y0.max(1e-6);
                push(vec![a, if sign > 0.0 { b.abs().max(1e-8) } else { -b.abs().max(1e-8) }]);
            }
        }
        Model::Exp3 => {
            let slope = fit_log_slope(data);
            for p in [1.0, 1.5, 2.0, 4.0] {
                for b in [slope, sign * 0.5 / dmax, sign * 2.0 / dmax] {
                    let a = y0.max(1e-6);
                    push(vec![a, if sign > 0.0 { b.abs().max(1e-8) } else { -b.abs().max(1e-8) }, p]);
                }
            }
        }
        Model::Exp4 => {
            let a = y0.max(1e-6);
            let c = if sign > 0.0 {
                (data.mean.iter().cloned().fold(f64::NEG_INFINITY, f64::max) / a + 0.05).max(1.1)
            } else {
                (data.mean.iter().cloned().fold(f64::INFINITY, f64::min) / a - 0.05).clamp(1e-6, 0.9)
            };
            for b in [0.2 / dmax, 1.0 / dmax, 3.0 / dmax] {
                push(vec![a, b, c]);
            }
        }
        Model::Exp5 => {
            let a = y0.max(1e-6);
            let c = if sign > 0.0 {
                (data.mean.iter().cloned().fold(f64::NEG_INFINITY, f64::max) / a + 0.05).max(1.1)
            } else {
                (data.mean.iter().cloned().fold(f64::INFINITY, f64::min) / a - 0.05).clamp(1e-6, 0.9)
            };
            for p in [1.0, 2.0] {
                for b in [0.2 / dmax, 1.0 / dmax, 3.0 / dmax] {
                    push(vec![a, b, c, p]);
                }
            }
        }
    }
    out
}

fn fit_log_slope(data: &BmdData) -> f64 {
    // Weighted regression of ln(mean) on dose for positive means; fallback to a small slope.
    let mut sww = 0.0;
    let mut swd = 0.0;
    let mut swy = 0.0;
    let mut swdd = 0.0;
    let mut swdy = 0.0;
    for i in 0..data.groups() {
        if data.mean[i] > 0.0 {
            let w = data.n[i];
            let y = libm::log(data.mean[i]);
            sww += w;
            swd += w * data.dose[i];
            swy += w * y;
            swdd += w * data.dose[i] * data.dose[i];
            swdy += w * data.dose[i] * y;
        }
    }
    let den = sww * swdd - swd * swd;
    if den.abs() < 1e-300 {
        0.0
    } else {
        (sww * swdy - swd * swy) / den
    }
}

fn on_bound_params(model: Model, sign: f64, p: &[f64]) -> Vec<String> {
    let (lb, ub) = bounds(model, sign);
    let mut out = Vec::new();
    for i in 0..p.len() {
        let tol = 1e-6 * (1.0 + p[i].abs());
        if (p[i] - lb[i]).abs() <= tol || (p[i] - ub[i]).abs() <= tol {
            out.push(model.param_names()[i].to_string());
        }
    }
    out
}

fn model_fit_from_sse(model: Model, sign: f64, data: &BmdData, params: Vec<f64>, sse: f64, iterations: usize) -> ModelFit {
    let n_total = data.total_n();
    let within_ss = data.within_ss();
    let p_mean = model.mean_params();
    let sigma2 = (within_ss + sse) / n_total;
    let ll = -0.5 * n_total * (libm::log(2.0 * std::f64::consts::PI) + libm::log(sigma2) + 1.0);
    let aic = -2.0 * ll + 2.0 * (p_mean as f64 + 1.0);
    let g = data.groups();
    let (lof_chi2, lof_df, lof_pvalue) = if g > p_mean && within_ss > 0.0 {
        let sigma2_a1 = within_ss / n_total;
        let ll_a1 = -0.5 * n_total * (libm::log(2.0 * std::f64::consts::PI) + libm::log(sigma2_a1) + 1.0);
        let chi2 = (2.0 * (ll_a1 - ll)).max(0.0);
        let df = g - p_mean;
        let p = gamma_pair(df as f64 / 2.0, chi2 / 2.0).1.clamp(0.0, 1.0);
        (Some(chi2), Some(df), Some(p))
    } else {
        (None, None, None)
    };
    ModelFit {
        model,
        on_bound: on_bound_params(model, sign, &params),
        params,
        sse,
        within_ss,
        n_total,
        sigma2,
        log_likelihood: ll,
        aic,
        lof_chi2,
        lof_df,
        lof_pvalue,
        iterations,
    }
}

pub fn fit_model(model: Model, sign: f64, data: &BmdData, max_iter: usize, check: &dyn Fn() -> Result<(), OpError>) -> Result<Option<ModelFit>, OpError> {
    if model.requires_positive() && data.mean.iter().any(|&v| v <= 0.0) {
        return Ok(None);
    }
    let (lb, ub) = bounds(model, sign);
    let mut best: Option<(f64, Vec<f64>, usize)> = None;
    for s in starts(model, sign, data, &lb, &ub) {
        check()?;
        if let Some((p, sse, iters)) = fit_full_once(model, sign, data, &s, max_iter, check) {
            if best.as_ref().map(|b| sse < b.0).unwrap_or(true) {
                best = Some((sse, p, iters));
            }
        }
    }
    Ok(best.map(|(sse, p, iters)| model_fit_from_sse(model, sign, data, p, sse, iters)))
}

pub fn residual_sd(fit: &ModelFit) -> Option<f64> {
    let df = fit.n_total - fit.model.mean_params() as f64;
    if df <= 0.0 {
        return None;
    }
    Some(((fit.within_ss + fit.sse) / df).sqrt())
}

/// Φ⁻¹(p) (p ∈ (0,1)) by bisection on the shared normal CDF.
pub fn norm_inv(p: f64) -> f64 {
    if p <= 0.0 {
        return f64::NEG_INFINITY;
    }
    if p >= 1.0 {
        return f64::INFINITY;
    }
    let (mut lo, mut hi) = (-40.0_f64, 40.0_f64);
    for _ in 0..200 {
        let mid = 0.5 * (lo + hi);
        if norm_pair(mid).0 < p {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    0.5 * (lo + hi)
}

/// R type 7 empirical quantile (fastbmdR's `quantile` default).
pub fn quantile_type7(sorted: &[f64], p: f64) -> f64 {
    let n = sorted.len();
    if n == 0 {
        return f64::NAN;
    }
    if n == 1 {
        return sorted[0];
    }
    let h = (n as f64 - 1.0) * p.clamp(0.0, 1.0);
    let lo = h.floor() as usize;
    let hi = (lo + 1).min(n - 1);
    let frac = h - lo as f64;
    sorted[lo] + frac * (sorted[hi] - sorted[lo])
}

/// BMR target for a fitted model. Returns `Err(reason)` when the target is undefined.
pub fn bmr_target(kind: BmrKind, value: f64, fit: &ModelFit, sign: f64, data: &BmdData) -> Result<f64, &'static str> {
    let m0 = model_eval(fit.model, sign, &fit.params, 0.0);
    let base = match kind {
        BmrKind::Relative | BmrKind::Absolute | BmrKind::StdDev | BmrKind::ModelMean => m0,
        BmrKind::Point => {
            return {
                if (sign > 0.0 && value <= m0) || (sign < 0.0 && value >= m0) {
                    Err("target_not_on_adverse_side")
                } else {
                    Ok(value)
                }
            }
        }
        BmrKind::SampleMean => data.mean[0],
        BmrKind::ControlQuantile => {
            let raw = data.control_obs.as_ref().ok_or("control_observations_required")?;
            let mut sorted = raw.clone();
            sorted.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
            let z = value.abs();
            let phi = norm_pair(z).0;
            let p = if sign > 0.0 { phi } else { 1.0 - phi };
            return Ok(quantile_type7(&sorted, p));
        }
    };
    let target = match kind {
        BmrKind::Relative => {
            if m0 == 0.0 {
                return Err("zero_background");
            }
            m0 + sign * value * m0.abs()
        }
        BmrKind::Absolute => base + sign * value,
        BmrKind::StdDev => base + sign * value * data.sd[0],
        BmrKind::SampleMean | BmrKind::ModelMean => {
            let sd = residual_sd(fit).ok_or("no_residual_df")?;
            base + sign * value * sd
        }
        BmrKind::Point | BmrKind::ControlQuantile => unreachable!(),
    };
    if target.is_finite() {
        Ok(target)
    } else {
        Err("nonfinite_target")
    }
}

/// Positive dose at which a monotone model reaches `target` (smallest root > 0).
pub fn bmd_root(model: Model, sign: f64, params: &[f64], target: f64, data: &BmdData) -> Option<f64> {
    let f = |d: f64| model_eval(model, sign, params, d) - target;
    let f0 = f(0.0);
    if !f0.is_finite() || f0 == 0.0 {
        return None;
    }
    let want_neg_at_zero = sign > 0.0;
    if (f0 < 0.0) != want_neg_at_zero {
        return None;
    }
    let mut hi = data.max_dose().max(1.0);
    let hi_cap = 1e12 * data.max_dose().max(1.0);
    let mut fhi = f(hi);
    while fhi.is_finite() && (fhi < 0.0) == want_neg_at_zero && hi < hi_cap {
        hi *= 2.0;
        fhi = f(hi);
    }
    if !fhi.is_finite() || (fhi < 0.0) == want_neg_at_zero {
        return None;
    }
    let mut ff = |d: f64| -> Result<f64, Stop> {
        let v = f(d);
        if v.is_finite() { Ok(v) } else { Err(Stop::NonFinite(d)) }
    };
    let xtol = 1e-11 * hi.max(1e-300);
    let check = || Ok(());
    match bracket::zeroin(&mut ff, 0.0, hi, f0, fhi, xtol, &check) {
        Ok(r) if r.x > 0.0 && r.x.is_finite() => Some(r.x),
        _ => None,
    }
}

fn check_bound_tol(v: f64, lo: f64, hi: f64) -> Option<f64> {
    if !v.is_finite() {
        return None;
    }
    let tol_lo = 1e-12 * lo.abs().max(1.0);
    let tol_hi = 1e-12 * hi.abs().max(1.0);
    if v < lo - tol_lo || v > hi + tol_hi {
        return None;
    }
    Some(v.clamp(lo, hi))
}

/// Finite-difference Jacobian with relative step floor suited to reparameterized profile variables.
fn fd_jacobian_profile(
    model: Model,
    sign: f64,
    data: &BmdData,
    r0: &[f64],
    coord: &[f64],
    lb: &[f64],
    ub: &[f64],
    build: &dyn Fn(&[f64]) -> Option<Vec<f64>>,
) -> Option<Vec<Vec<f64>>> {
    let m = r0.len();
    let n = coord.len();
    let mut j = vec![vec![0.0; n]; m];
    for c in 0..n {
        let h = 1e-6 * coord[c].abs().max(1e-8);
        let mut xp = coord.to_vec();
        let mut xm = coord.to_vec();
        xp[c] = (coord[c] + h).min(ub[c]);
        xm[c] = (coord[c] - h).max(lb[c]);
        let (hp, hm) = (xp[c] - coord[c], coord[c] - xm[c]);
        if hp == 0.0 && hm == 0.0 {
            return None;
        }
        let pp = if hp > 0.0 { build(&xp) } else { None };
        let pm = if hm > 0.0 { build(&xm) } else { None };
        let rp = pp.as_ref().map(|p| weighted_residuals(model, sign, data, p)).filter(|v| all_finite(v));
        let rm = pm.as_ref().map(|p| weighted_residuals(model, sign, data, p)).filter(|v| all_finite(v));
        match (rp, rm) {
            (Some(rp), Some(rm)) => {
                for i in 0..m {
                    j[i][c] = (rp[i] - rm[i]) / (hp + hm);
                }
            }
            (Some(rp), None) => {
                for i in 0..m {
                    j[i][c] = (rp[i] - r0[i]) / hp;
                }
            }
            (None, Some(rm)) => {
                for i in 0..m {
                    j[i][c] = (r0[i] - rm[i]) / hm;
                }
            }
            (None, None) => return None,
        }
    }
    Some(j)
}

fn reconstruct_fixed_target(model: Model, sign: f64, target: f64, bmd: f64, free: &[f64]) -> Option<Vec<f64>> {
    let (lb, ub) = bounds(model, sign);
    let mut p = vec![0.0; free.len() + 1];
    p[1..].copy_from_slice(free);
    let level = match model {
        Model::Lin => target - p[1] * bmd,
        Model::Poly2 => target - p[1] * bmd - p[2] * bmd * bmd,
        Model::Power => target - p[1] * libm::pow(bmd, p[2]),
        Model::Hill => {
            let h = if bmd == 0.0 {
                0.0
            } else {
                let dn = libm::pow(bmd, p[3]);
                dn / (libm::pow(p[2], p[3]) + dn)
            };
            target - p[1] * h
        }
        Model::Exp2 => {
            if target <= 0.0 {
                return None;
            }
            target / libm::exp(p[1] * bmd)
        }
        Model::Exp3 => {
            if target <= 0.0 {
                return None;
            }
            target / libm::exp(sign * libm::pow(p[1].abs() * bmd, p[2]))
        }
        Model::Exp4 => {
            let den = p[2] - (p[2] - 1.0) * libm::exp(-p[1] * bmd);
            if target <= 0.0 || den <= 0.0 {
                return None;
            }
            target / den
        }
        Model::Exp5 => {
            let den = p[2] - (p[2] - 1.0) * libm::exp(-libm::pow(p[1] * bmd, p[3]));
            if target <= 0.0 || den <= 0.0 {
                return None;
            }
            target / den
        }
    };
    p[0] = check_bound_tol(level, lb[0], ub[0])?;
    if !all_finite(&p) {
        return None;
    }
    Some(p)
}

fn run_profile_lm(
    model: Model,
    sign: f64,
    data: &BmdData,
    start: &[f64],
    flb: &[f64],
    fub: &[f64],
    build: &dyn Fn(&[f64]) -> Option<Vec<f64>>,
    max_iter: usize,
    check: &dyn Fn() -> Result<(), OpError>,
) -> Option<(Vec<f64>, f64)> {
    let mut free = start.to_vec();
    if free.len() != flb.len() {
        return None;
    }
    clamp_all(&mut free, flb, fub);
    let full0 = build(&free)?;
    let r0 = weighted_residuals(model, sign, data, &full0);
    if !all_finite(&r0) {
        return None;
    }
    let j0 = fd_jacobian_profile(model, sign, data, &r0, &free, flb, fub, build)?;
    let mut j_flat = Vec::with_capacity(data.groups() * free.len());
    for row in &j0 {
        j_flat.extend_from_slice(row);
    }
    let mut fj = |f: &[f64]| -> (Vec<f64>, Vec<f64>) {
        let Some(full) = build(f) else {
            return (vec![f64::NAN; data.groups()], vec![f64::NAN; data.groups() * f.len()]);
        };
        let r = weighted_residuals(model, sign, data, &full);
        if !all_finite(&r) {
            return (vec![f64::NAN; data.groups()], vec![f64::NAN; data.groups() * f.len()]);
        }
        let Some(mut jj) = fd_jacobian_profile(model, sign, data, &r, f, flb, fub, build) else {
            return (vec![f64::NAN; data.groups()], vec![f64::NAN; data.groups() * f.len()]);
        };
        if jj.iter().any(|row| !all_finite(row)) {
            return (vec![f64::NAN; data.groups()], vec![f64::NAN; data.groups() * f.len()]);
        }
        let mut flat = Vec::with_capacity(data.groups() * f.len());
        for row in &mut jj {
            flat.append(row);
        }
        (r, flat)
    };
    let s = levenberg_marquardt_bounded_tol(&mut fj, free, r0, j_flat, flb, fub, max_iter, check, 1e-8).ok()?;
    if !s.converged || s.stalled || s.svd_failed {
        return None;
    }
    let full = build(&s.x)?;
    let sse = s.residual.iter().map(|v| v * v).sum::<f64>();
    if !sse.is_finite() {
        return None;
    }
    Some((full, sse))
}

fn best_profile_lm(
    model: Model,
    sign: f64,
    data: &BmdData,
    starts: Vec<Vec<f64>>,
    flb: &[f64],
    fub: &[f64],
    build: &dyn Fn(&[f64]) -> Option<Vec<f64>>,
    check: &dyn Fn() -> Result<(), OpError>,
) -> Option<(Vec<f64>, f64)> {
    let mut best: Option<(Vec<f64>, f64)> = None;
    for s in starts {
        if check().is_err() {
            return None;
        }
        if let Some((p, sse)) = run_profile_lm(model, sign, data, &s, flb, fub, build, 200, check) {
            if best.as_ref().map(|b| sse < b.1).unwrap_or(true) {
                best = Some((p, sse));
            }
        }
    }
    best
}

fn profile_sse_from_params(
    model: Model,
    sign: f64,
    data: &BmdData,
    p: &[f64],
) -> Option<f64> {
    if !all_finite(p) {
        return None;
    }
    let r = weighted_residuals(model, sign, data, p);
    if !all_finite(&r) {
        return None;
    }
    let sse = r.iter().map(|v| v * v).sum::<f64>();
    if sse.is_finite() { Some(sse) } else { None }
}

fn exp45_u_bounds(sign: f64, f: f64, c_lo: f64, c_hi: f64) -> Option<(f64, f64)> {
    let (u_lo, u_hi) = if sign > 0.0 {
        (f / (c_hi - 1.0), f / (c_lo - 1.0))
    } else {
        (f / (1.0 - c_lo), f / (1.0 - c_hi))
    };
    if !u_lo.is_finite() || u_lo < 0.0 || u_lo >= 1.0 {
        return None;
    }
    let u_hi = if u_hi.is_finite() && u_hi > 0.0 { u_hi } else { f64::INFINITY };
    Some((u_lo, u_hi))
}

/// Constrained minimum SSE at candidate BMD `b` enforcing m_θ(b) = T(θ) per BMD-2 / BMD-7.
pub fn profile_sse(
    model: Model,
    sign: f64,
    data: &BmdData,
    bmr: ProfileBmr,
    b: f64,
    mle_params: &[f64],
    check: &dyn Fn() -> Result<(), OpError>,
) -> Option<f64> {
    if !b.is_finite() || b < 0.0 || mle_params.len() != model.mean_params() {
        return None;
    }
    let (lb, ub) = bounds(model, sign);
    match bmr {
        ProfileBmr::FixedTarget(target) => {
            if model == Model::Lin {
                // m(d) = T + β·(d - b); closed-form OLS on β with g = T - β·b ∈ [lb[0], ub[0]].
                let (mut blo, mut bhi) = (lb[1], ub[1]);
                if b > 0.0 {
                    let b_from_lo = (target - ub[0]) / b;
                    let b_from_hi = (target - lb[0]) / b;
                    blo = blo.max(b_from_lo);
                    bhi = bhi.min(b_from_hi);
                } else {
                    check_bound_tol(target, lb[0], ub[0])?;
                }
                if blo > bhi {
                    return None;
                }
                let mut suu = 0.0;
                let mut suy = 0.0;
                for i in 0..data.groups() {
                    let u = data.dose[i] - b;
                    let y = data.mean[i] - target;
                    suu += data.n[i] * u * u;
                    suy += data.n[i] * u * y;
                }
                let beta = if suu > 0.0 { (suy / suu).clamp(blo, bhi) } else { mle_params[1].clamp(blo, bhi) };
                let g = check_bound_tol(target - beta * b, lb[0], ub[0])?;
                return profile_sse_from_params(model, sign, data, &[g, beta]);
            }
            let flb = lb[1..].to_vec();
            let fub = ub[1..].to_vec();
            let build = |f: &[f64]| reconstruct_fixed_target(model, sign, target, b, f);
            let mut starts = vec![mle_params[1..].to_vec()];
            // Add one mild backup start if the MLE start violates level bounds.
            if build(&starts[0]).is_none() {
                let mut alt = mle_params[1..].to_vec();
                alt[0] = 0.5 * alt[0];
                starts.push(alt);
            }
            best_profile_lm(model, sign, data, starts, &flb, &fub, &build, check).map(|(_, sse)| sse)
        }
        ProfileBmr::Relative(f) => {
            if !(f > 0.0) || !f.is_finite() {
                return None;
            }
            match model {
                Model::Lin => {
                    let g_sign = if mle_params[0] >= 0.0 { 1.0 } else { -1.0 };
                    let k = g_sign * sign * b / f;
                    let (mut blo, mut bhi) = (lb[1], ub[1]);
                    if k.abs() > 0.0 {
                        let lim = ub[0].abs().min(lb[0].abs()) / k.abs();
                        blo = blo.max(-lim);
                        bhi = bhi.min(lim);
                    }
                    if blo > bhi {
                        return None;
                    }
                    let mut suu = 0.0;
                    let mut suy = 0.0;
                    for i in 0..data.groups() {
                        let u = k + data.dose[i];
                        suu += data.n[i] * u * u;
                        suy += data.n[i] * u * data.mean[i];
                    }
                    let beta = if suu > 0.0 { (suy / suu).clamp(blo, bhi) } else { mle_params[1].clamp(blo, bhi) };
                    let g = check_bound_tol(beta * k, lb[0], ub[0])?;
                    profile_sse_from_params(model, sign, data, &[g, beta])
                }
                Model::Poly2 | Model::Power | Model::Hill => {
                    let g_sign = if mle_params[0] >= 0.0 { 1.0 } else { -1.0 };
                    let flb = lb[1..].to_vec();
                    let fub = ub[1..].to_vec();
                    let build = |free: &[f64]| -> Option<Vec<f64>> {
                        let delta_mod = match model {
                            Model::Poly2 => free[0] * b + free[1] * b * b,
                            Model::Power => free[0] * libm::pow(b, free[1]),
                            Model::Hill => {
                                let h = if b == 0.0 {
                                    0.0
                                } else {
                                    let dn = libm::pow(b, free[2]);
                                    dn / (libm::pow(free[1], free[2]) + dn)
                                };
                                free[0] * h
                            }
                            _ => unreachable!(),
                        };
                        let g = check_bound_tol(g_sign * sign * delta_mod / f, lb[0], ub[0])?;
                        let mut p = Vec::with_capacity(free.len() + 1);
                        p.push(g);
                        p.extend_from_slice(free);
                        if all_finite(&p) { Some(p) } else { None }
                    };
                    let mut starts = vec![mle_params[1..].to_vec()];
                    if model == Model::Power {
                        starts.push(vec![mle_params[1], 1.5]);
                    } else if model == Model::Hill {
                        starts.push(vec![mle_params[1], mle_params[2], 1.5]);
                    }
                    best_profile_lm(model, sign, data, starts, &flb, &fub, &build, check).map(|(_, sse)| sse)
                }
                Model::Exp2 => {
                    if b <= 0.0 || 1.0 + sign * f <= 0.0 {
                        return None;
                    }
                    let b_rate = check_bound_tol(libm::log1p(sign * f) / b, lb[1], ub[1])?;
                    let mut srr = 0.0;
                    let mut sry = 0.0;
                    for i in 0..data.groups() {
                        let r = libm::exp(b_rate * data.dose[i]);
                        if !r.is_finite() {
                            return None;
                        }
                        srr += data.n[i] * r * r;
                        sry += data.n[i] * r * data.mean[i];
                    }
                    if !(srr > 0.0) || !srr.is_finite() {
                        return None;
                    }
                    let a = (sry / srr).clamp(lb[0], ub[0]);
                    profile_sse_from_params(model, sign, data, &[a, b_rate])
                }
                Model::Exp3 => {
                    if b <= 0.0 || 1.0 + sign * f <= 0.0 {
                        return None;
                    }
                    let l_val = sign * libm::log1p(sign * f);
                    if !(l_val > 0.0) || !l_val.is_finite() {
                        return None;
                    }
                    let ln_l = libm::log(l_val);
                    let (abs_b_lo, abs_b_hi) = (1e-9_f64, 100.0_f64);
                    let (mut p_lo, mut p_hi) = (lb[2], ub[2]);
                    let ln_lo = libm::log(abs_b_lo * b);
                    let ln_hi = libm::log(abs_b_hi * b);
                    if ln_l > 0.0 {
                        if ln_hi <= 0.0 {
                            return None;
                        }
                        p_lo = p_lo.max(ln_l / ln_hi);
                        if ln_lo > 0.0 {
                            p_hi = p_hi.min(ln_l / ln_lo);
                        }
                    } else if ln_l < 0.0 {
                        if ln_lo >= 0.0 {
                            return None;
                        }
                        p_lo = p_lo.max(ln_l / ln_lo);
                        if ln_hi < 0.0 {
                            p_hi = p_hi.min(ln_l / ln_hi);
                        }
                    } else {
                        let abs_b = 1.0 / b;
                        if abs_b < abs_b_lo || abs_b > abs_b_hi {
                            return None;
                        }
                    }
                    if p_lo > p_hi {
                        return None;
                    }
                    let flb = [lb[0], p_lo];
                    let fub = [ub[0], p_hi];
                    let build = |free: &[f64]| -> Option<Vec<f64>> {
                        let (a, p) = (free[0], free[1]);
                        let abs_b = libm::exp(ln_l / p) / b;
                        let b_rate = check_bound_tol(sign * abs_b, lb[1], ub[1])?;
                        if !a.is_finite() || a < lb[0] || a > ub[0] {
                            return None;
                        }
                        Some(vec![a, b_rate, p])
                    };
                    let starts = vec![
                        vec![mle_params[0], mle_params[2].clamp(p_lo, p_hi)],
                        vec![mle_params[0], p_lo],
                        vec![mle_params[0], 0.5 * (p_lo + p_hi)],
                    ];
                    best_profile_lm(model, sign, data, starts, &flb, &fub, &build, check).map(|(_, sse)| sse)
                }
                Model::Exp4 => {
                    if b <= 0.0 || 1.0 + sign * f <= 0.0 {
                        return None;
                    }
                    let (u_lo, u_hi) = exp45_u_bounds(sign, f, lb[2], ub[2])?;
                    let b_lo = lb[1].max(-libm::log1p(-u_lo) / b);
                    let b_hi = if u_hi < 1.0 { ub[1].min(-libm::log1p(-u_hi) / b) } else { ub[1] };
                    if !b_lo.is_finite() || !b_hi.is_finite() || b_lo > b_hi {
                        return None;
                    }
                    let flb = [lb[0], b_lo];
                    let fub = [ub[0], b_hi];
                    let build = |free: &[f64]| -> Option<Vec<f64>> {
                        let (a, b_rate) = (free[0], free[1]);
                        let denom = libm::expm1(-b_rate * b);
                        if denom == 0.0 || !denom.is_finite() {
                            return None;
                        }
                        let c = check_bound_tol(1.0 - (sign * f) / denom, lb[2], ub[2])?;
                        Some(vec![a, b_rate, c])
                    };
                    let starts = vec![
                        vec![mle_params[0], mle_params[1].clamp(b_lo, b_hi)],
                        vec![mle_params[0], (0.5 * (b_lo + b_hi)).clamp(b_lo, b_hi)],
                    ];
                    best_profile_lm(model, sign, data, starts, &flb, &fub, &build, check).map(|(_, sse)| sse)
                }
                Model::Exp5 => {
                    if b <= 0.0 || 1.0 + sign * f <= 0.0 {
                        return None;
                    }
                    let (u_lo, u_hi) = exp45_u_bounds(sign, f, lb[2], ub[2])?;
                    let w_lo = (-libm::log1p(-u_lo)).max(1e-15);
                    let w_hi = if u_hi < 1.0 { (-libm::log1p(-u_hi)).min(700.0) } else { 700.0 };
                    if !w_lo.is_finite() || !w_hi.is_finite() || w_lo > w_hi {
                        return None;
                    }
                    let flb = [lb[0], w_lo, lb[3]];
                    let fub = [ub[0], w_hi, ub[3]];
                    let build = |free: &[f64]| -> Option<Vec<f64>> {
                        let (a, w, p) = (free[0], free[1], free[2]);
                        if !(w > 0.0) || !w.is_finite() || !p.is_finite() {
                            return None;
                        }
                        let denom = libm::expm1(-w);
                        if denom == 0.0 || !denom.is_finite() {
                            return None;
                        }
                        let c = check_bound_tol(1.0 - (sign * f) / denom, lb[2], ub[2])?;
                        let b_rate = check_bound_tol(libm::exp(libm::log(w) / p) / b, lb[1], ub[1])?;
                        Some(vec![a, b_rate, c, p])
                    };
                    let mut starts = Vec::new();
                    let w_mle = libm::pow(mle_params[1] * b, mle_params[3]).clamp(w_lo, w_hi);
                    let push_feasible = |out: &mut Vec<Vec<f64>>, a: f64, w: f64, p: f64| {
                        let pw = p.clamp(lb[3], ub[3]);
                        let w_b_lo = libm::pow(lb[1] * b, pw);
                        let w_b_hi = libm::pow(ub[1] * b, pw);
                        let lo = w_lo.max(w_b_lo);
                        let hi = w_hi.min(w_b_hi);
                        if lo.is_finite() && hi.is_finite() && lo <= hi {
                            let wc = w.clamp(lo, hi);
                            if build(&[a, wc, pw]).is_some() {
                                out.push(vec![a, wc, pw]);
                            }
                        }
                    };
                    push_feasible(&mut starts, mle_params[0], w_mle, mle_params[3]);
                    for p_try in [1.0_f64, 2.0, 4.0] {
                        push_feasible(&mut starts, mle_params[0], w_mle, p_try);
                    }
                    if starts.is_empty() {
                        return None;
                    }
                    best_profile_lm(model, sign, data, starts, &flb, &fub, &build, check).map(|(_, sse)| sse)
                }
            }
        }
        ProfileBmr::FixedShift(delta) => {
            if b <= 0.0 || !delta.is_finite() || delta == 0.0 {
                return None;
            }
            match model {
                Model::Lin => {
                    let beta = check_bound_tol(delta / b, lb[1], ub[1])?;
                    let n_tot = data.total_n();
                    let sum: f64 = (0..data.groups()).map(|i| data.n[i] * (data.mean[i] - beta * data.dose[i])).sum();
                    let g = (sum / n_tot).clamp(lb[0], ub[0]);
                    profile_sse_from_params(model, sign, data, &[g, beta])
                }
                Model::Poly2 => {
                    let mut b2_lo = lb[2];
                    let mut b2_hi = ub[2];
                    let lim1 = (delta / b - ub[1]) / b;
                    let lim2 = (delta / b - lb[1]) / b;
                    b2_lo = b2_lo.max(lim1.min(lim2));
                    b2_hi = b2_hi.min(lim1.max(lim2));
                    if !b2_lo.is_finite() || !b2_hi.is_finite() || b2_lo > b2_hi {
                        return None;
                    }
                    let flb = [lb[0], b2_lo];
                    let fub = [ub[0], b2_hi];
                    let build = |free: &[f64]| -> Option<Vec<f64>> {
                        let (g, b2) = (free[0], free[1]);
                        let b1 = check_bound_tol(delta / b - b2 * b, lb[1], ub[1])?;
                        Some(vec![g, b1, b2])
                    };
                    let starts = vec![
                        vec![mle_params[0], mle_params[2].clamp(b2_lo, b2_hi)],
                        vec![mle_params[0], 0.5 * (b2_lo + b2_hi)],
                    ];
                    best_profile_lm(model, sign, data, starts, &flb, &fub, &build, check).map(|(_, sse)| sse)
                }
                Model::Power => {
                    let (mut n_lo, mut n_hi) = (lb[2], ub[2]);
                    let v_max = ub[1].abs().max(lb[1].abs());
                    if b < 1.0 && delta.abs() < v_max {
                        let bound = libm::log(delta.abs() / v_max) / libm::log(b);
                        if bound.is_finite() {
                            n_hi = n_hi.min(bound);
                        }
                    } else if b > 1.0 && delta.abs() > v_max {
                        let bound = libm::log(delta.abs() / v_max) / libm::log(b);
                        if bound.is_finite() {
                            n_lo = n_lo.max(bound);
                        }
                    }
                    if n_lo > n_hi {
                        return None;
                    }
                    let flb = [lb[0], n_lo];
                    let fub = [ub[0], n_hi];
                    let build = |free: &[f64]| -> Option<Vec<f64>> {
                        let (g, n) = (free[0], free[1]);
                        let bn = libm::pow(b, n);
                        if !(bn > 0.0) || !bn.is_finite() {
                            return None;
                        }
                        let v = check_bound_tol(delta / bn, lb[1], ub[1])?;
                        Some(vec![g, v, n])
                    };
                    let starts = vec![
                        vec![mle_params[0], mle_params[2].clamp(n_lo, n_hi)],
                        vec![mle_params[0], n_lo],
                    ];
                    best_profile_lm(model, sign, data, starts, &flb, &fub, &build, check).map(|(_, sse)| sse)
                }
                Model::Hill => {
                    let flb = [lb[0], lb[2], lb[3]];
                    let fub = [ub[0], ub[2], ub[3]];
                    let build = |free: &[f64]| -> Option<Vec<f64>> {
                        let (g, k, n) = (free[0], free[1], free[2]);
                        let v = check_bound_tol(delta * (1.0 + libm::pow(k / b, n)), lb[1], ub[1])?;
                        Some(vec![g, v, k, n])
                    };
                    let starts = vec![
                        vec![mle_params[0], mle_params[2], mle_params[3]],
                        vec![mle_params[0], mle_params[2].min(b), 1.5],
                    ];
                    best_profile_lm(model, sign, data, starts, &flb, &fub, &build, check).map(|(_, sse)| sse)
                }
                Model::Exp2 => {
                    let q_lo = delta / ub[0];
                    let q_hi = delta / lb[0];
                    let (mut b_lo, mut b_hi) = (lb[1], ub[1]);
                    if sign > 0.0 {
                        if q_lo.is_finite() && q_lo > 0.0 {
                            b_lo = b_lo.max(libm::log1p(q_lo) / b);
                        }
                        if q_hi.is_finite() && q_hi > 0.0 {
                            b_hi = b_hi.min(libm::log1p(q_hi) / b);
                        }
                    } else {
                        if q_lo <= -1.0 {
                            return None;
                        }
                        b_hi = b_hi.min(libm::log1p(q_lo) / b);
                        if q_hi > -1.0 {
                            b_lo = b_lo.max(libm::log1p(q_hi) / b);
                        }
                    }
                    if !b_lo.is_finite() || !b_hi.is_finite() || b_lo > b_hi {
                        return None;
                    }
                    let flb = [b_lo];
                    let fub = [b_hi];
                    let build = |free: &[f64]| -> Option<Vec<f64>> {
                        let b_rate = free[0];
                        let denom = libm::expm1(b_rate * b);
                        if denom == 0.0 || !denom.is_finite() {
                            return None;
                        }
                        let a = check_bound_tol(delta / denom, lb[0], ub[0])?;
                        Some(vec![a, b_rate])
                    };
                    let starts = vec![vec![mle_params[1].clamp(b_lo, b_hi)], vec![0.5 * (b_lo + b_hi)]];
                    best_profile_lm(model, sign, data, starts, &flb, &fub, &build, check).map(|(_, sse)| sse)
                }
                Model::Exp3 => {
                    let flb = [lb[1], lb[2]];
                    let fub = [ub[1], ub[2]];
                    let build = |free: &[f64]| -> Option<Vec<f64>> {
                        let (b_rate, p) = (free[0], free[1]);
                        let denom = libm::expm1(sign * libm::pow(b_rate.abs() * b, p));
                        if denom == 0.0 || !denom.is_finite() {
                            return None;
                        }
                        let a = check_bound_tol(delta / denom, lb[0], ub[0])?;
                        Some(vec![a, b_rate, p])
                    };
                    let starts = vec![vec![mle_params[1], mle_params[2]], vec![mle_params[1], 1.5]];
                    best_profile_lm(model, sign, data, starts, &flb, &fub, &build, check).map(|(_, sse)| sse)
                }
                Model::Exp4 => {
                    let flb = [lb[1], lb[2]];
                    let fub = [ub[1], ub[2]];
                    let build = |free: &[f64]| -> Option<Vec<f64>> {
                        let (b_rate, c) = (free[0], free[1]);
                        let denom = -(c - 1.0) * libm::expm1(-b_rate * b);
                        if denom == 0.0 || !denom.is_finite() {
                            return None;
                        }
                        let a = check_bound_tol(delta / denom, lb[0], ub[0])?;
                        Some(vec![a, b_rate, c])
                    };
                    let starts = vec![vec![mle_params[1], mle_params[2]], vec![(0.5 * mle_params[1]).max(lb[1]), mle_params[2]]];
                    best_profile_lm(model, sign, data, starts, &flb, &fub, &build, check).map(|(_, sse)| sse)
                }
                Model::Exp5 => {
                    let flb = [lb[1], lb[2], lb[3]];
                    let fub = [ub[1], ub[2], ub[3]];
                    let build = |free: &[f64]| -> Option<Vec<f64>> {
                        let (b_rate, c, p) = (free[0], free[1], free[2]);
                        let denom = -(c - 1.0) * libm::expm1(-libm::pow(b_rate * b, p));
                        if denom == 0.0 || !denom.is_finite() {
                            return None;
                        }
                        let a = check_bound_tol(delta / denom, lb[0], ub[0])?;
                        Some(vec![a, b_rate, c, p])
                    };
                    let starts = vec![vec![mle_params[1], mle_params[2], mle_params[3]], vec![mle_params[1], mle_params[2], 1.5]];
                    best_profile_lm(model, sign, data, starts, &flb, &fub, &build, check).map(|(_, sse)| sse)
                }
            }
        }
    }
}

fn profile_ll(
    model: Model,
    sign: f64,
    data: &BmdData,
    bmr: ProfileBmr,
    bmd: f64,
    mle: &ModelFit,
    check: &dyn Fn() -> Result<(), OpError>,
) -> Option<f64> {
    let sse = profile_sse(model, sign, data, bmr, bmd, &mle.params, check)?;
    let n_total = data.total_n();
    let sigma2 = (data.within_ss() + sse) / n_total;
    if !(sigma2 > 0.0) || !sigma2.is_finite() {
        return None;
    }
    Some(-0.5 * n_total * (libm::log(2.0 * std::f64::consts::PI) + libm::log(sigma2) + 1.0))
}

/// One-sided profile-likelihood bounds around the MLE BMD:
/// find b with 2·(LL_max − LL_profile(b)) = z_c² (equivalently LL_profile = LL_max − z_c²/2),
/// enforcing the candidate-dependent BMR constraint m_θ(b) = T(θ) at every b.
pub fn profile_interval(
    fit: &ModelFit,
    sign: f64,
    data: &BmdData,
    bmr: ProfileBmr,
    bmd: f64,
    confidence: f64,
    check: &dyn Fn() -> Result<(), OpError>,
) -> Result<(Option<f64>, Option<f64>), OpError> {
    let z = norm_inv(confidence);
    let ll_target = fit.log_likelihood - 0.5 * z * z;
    let eval_opt = |b: f64| -> Option<f64> {
        profile_ll(fit.model, sign, data, bmr, b, fit, check).map(|ll| ll - ll_target)
    };
    let f_mle = eval_opt(bmd).unwrap_or(0.5 * z * z);

    // Lower bound: walk down from bmd so we never hit a 1/b singularity prematurely.
    let mut bmdl = None;
    let mut last_pos = (bmd, f_mle);
    let mut lower_bracket: Option<(f64, f64, f64, f64)> = None;
    let mut lower_infeas: Option<(f64, f64)> = None;
    let factors = [0.95, 0.85, 0.7, 0.5, 0.35, 0.2, 0.1, 0.05, 0.02, 0.01, 1e-3, 1e-5, 1e-8, 1e-11];
    let mut hit_stop = false;
    for &fac in &factors {
        let b = bmd * fac;
        match eval_opt(b) {
            Some(v) if v <= 0.0 => {
                lower_bracket = Some((b, v, last_pos.0, last_pos.1));
                hit_stop = true;
                break;
            }
            Some(v) => last_pos = (b, v),
            None => {
                lower_infeas = Some((b, last_pos.0));
                hit_stop = true;
                break;
            }
        }
    }
    if let Some((mut lo, f_lo, mut hi, f_hi)) = lower_bracket {
        let _ = (&mut lo, &mut hi);
        let mut ff = |b: f64| -> Result<f64, Stop> {
            match eval_opt(b) {
                Some(v) if v.is_finite() => Ok(v),
                _ => Ok(-1e100),
            }
        };
        let xtol = 1e-10 * bmd.max(1e-300);
        let chk = || Ok(());
        if let Ok(r) = bracket::zeroin(&mut ff, lo, hi, f_lo, f_hi, xtol, &chk) {
            if r.x >= 0.0 && r.x <= bmd {
                bmdl = Some(r.x);
            }
        }
    } else if let Some((mut lo, mut hi)) = lower_infeas {
        let mut f_hi = last_pos.1;
        for _ in 0..60 {
            let mid = 0.5 * (lo + hi);
            match eval_opt(mid) {
                Some(v) if v <= 0.0 => {
                    lower_bracket = Some((mid, v, hi, f_hi));
                    break;
                }
                Some(v) => {
                    hi = mid;
                    f_hi = v;
                }
                None => lo = mid,
            }
        }
        if let Some((blo, flo, bhi, fhi)) = lower_bracket {
            let mut ff = |b: f64| -> Result<f64, Stop> {
                match eval_opt(b) {
                    Some(v) if v.is_finite() => Ok(v),
                    _ => Ok(-1e100),
                }
            };
            let xtol = 1e-10 * bmd.max(1e-300);
            let chk = || Ok(());
            if let Ok(r) = bracket::zeroin(&mut ff, blo, bhi, flo, fhi, xtol, &chk) {
                if r.x >= 0.0 && r.x <= bmd {
                    bmdl = Some(r.x);
                }
            }
        }
    } else if !hit_stop {
        match eval_opt(0.0) {
            Some(v) if v >= 0.0 => bmdl = Some(0.0),
            Some(v) => {
                let mut ff = |b: f64| -> Result<f64, Stop> {
                    match eval_opt(b) {
                        Some(x) if x.is_finite() => Ok(x),
                        _ => Ok(-1e100),
                    }
                };
                let xtol = 1e-10 * bmd.max(1e-300);
                let chk = || Ok(());
                if let Ok(r) = bracket::zeroin(&mut ff, 0.0, last_pos.0, v, last_pos.1, xtol, &chk) {
                    if r.x >= 0.0 && r.x <= bmd {
                        bmdl = Some(r.x);
                    }
                }
            }
            None => {
                // Profile stayed strictly above threshold all the way to 1e-11 * bmd,
                // while exact b = 0 is singular (e.g. FixedShift / Exp Relative).
                bmdl = Some(0.0);
            }
        }
    }

    // Upper bound: expand until the profile drops below the threshold or hits infeasibility.
    let mut bmdu = None;
    let hi_cap = 1e12 * data.max_dose().max(bmd).max(1.0);
    let mut last_pos = (bmd, f_mle);
    let mut upper_bracket: Option<(f64, f64, f64, f64)> = None;
    let mut upper_infeas: Option<(f64, f64)> = None;
    let mut hi_candidates = vec![bmd * 1.1, bmd * 1.25, bmd * 1.5, bmd * 2.0];
    let mut cur = bmd * 2.0;
    while cur < hi_cap {
        cur *= 2.0;
        hi_candidates.push(cur.min(hi_cap));
    }
    for hi in hi_candidates {
        if hi <= bmd {
            continue;
        }
        match eval_opt(hi) {
            Some(v) if v <= 0.0 => {
                upper_bracket = Some((last_pos.0, last_pos.1, hi, v));
                break;
            }
            Some(v) => last_pos = (hi, v),
            None => {
                upper_infeas = Some((last_pos.0, hi));
                break;
            }
        }
    }
    if let Some((lo, f_lo, hi, f_hi)) = upper_bracket {
        let mut ff = |b: f64| -> Result<f64, Stop> {
            match eval_opt(b) {
                Some(v) if v.is_finite() => Ok(v),
                _ => Ok(-1e100),
            }
        };
        let xtol = 1e-10 * hi.max(bmd).max(1e-300);
        let chk = || Ok(());
        if let Ok(r) = bracket::zeroin(&mut ff, lo, hi, f_lo, f_hi, xtol, &chk) {
            if r.x >= bmd && r.x.is_finite() {
                bmdu = Some(r.x);
            }
        }
    } else if let Some((mut lo, mut hi)) = upper_infeas {
        let mut f_lo = last_pos.1;
        for _ in 0..60 {
            let mid = 0.5 * (lo + hi);
            match eval_opt(mid) {
                Some(v) if v <= 0.0 => {
                    upper_bracket = Some((lo, f_lo, mid, v));
                    break;
                }
                Some(v) => {
                    lo = mid;
                    f_lo = v;
                }
                None => hi = mid,
            }
        }
        if let Some((blo, flo, bhi, fhi)) = upper_bracket {
            let mut ff = |b: f64| -> Result<f64, Stop> {
                match eval_opt(b) {
                    Some(v) if v.is_finite() => Ok(v),
                    _ => Ok(-1e100),
                }
            };
            let xtol = 1e-10 * bhi.max(bmd).max(1e-300);
            let chk = || Ok(());
            if let Ok(r) = bracket::zeroin(&mut ff, blo, bhi, flo, fhi, xtol, &chk) {
                if r.x >= bmd && r.x.is_finite() {
                    bmdu = Some(r.x);
                }
            }
        }
    }
    Ok((bmdl, bmdu))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ok() -> Result<(), OpError> {
        Ok(())
    }

    fn lin_data() -> BmdData {
        BmdData {
            dose: vec![0.0, 1.0, 2.0, 3.0],
            n: vec![5.0, 5.0, 5.0, 5.0],
            mean: vec![1.0, 2.0, 3.0, 4.0],
            sd: vec![0.2, 0.2, 0.2, 0.2],
            control_obs: None,
        }
    }

    fn check_profile_drop(fit: &ModelFit, sign: f64, data: &BmdData, bmr: ProfileBmr, b: f64, z: f64, label: &str) {
        let ll = profile_ll(fit.model, sign, data, bmr, b, fit, &ok).unwrap_or_else(|| panic!("{label}: profile_ll None at b={b}"));
        let drop = 2.0 * (fit.log_likelihood - ll);
        let want = z * z;
        assert!((drop - want).abs() <= 1e-5 * want.max(1.0), "{label}: drop={drop} vs want={want} at b={b}");
    }

    #[test]
    fn lin_relative_halves_exactly_and_bmdl_positive() {
        let data = lin_data();
        let fit = fit_model(Model::Lin, 1.0, &data, 400, &ok).unwrap().unwrap();
        let t1 = bmr_target(BmrKind::Relative, 0.1, &fit, 1.0, &data).unwrap();
        let b1 = bmd_root(Model::Lin, 1.0, &fit.params, t1, &data).unwrap();
        let (l1, u1) = profile_interval(&fit, 1.0, &data, ProfileBmr::Relative(0.1), b1, 0.95, &ok).unwrap();
        let (l1, u1) = (l1.unwrap(), u1.unwrap());

        let t2 = bmr_target(BmrKind::Relative, 0.05, &fit, 1.0, &data).unwrap();
        let b2 = bmd_root(Model::Lin, 1.0, &fit.params, t2, &data).unwrap();
        let (l2, u2) = profile_interval(&fit, 1.0, &data, ProfileBmr::Relative(0.05), b2, 0.95, &ok).unwrap();
        let (l2, u2) = (l2.unwrap(), u2.unwrap());

        assert!(l2 > 0.0, "relative 0.05 BMDL must be positive, got {l2}");
        assert!(((b2 * 2.0) - b1).abs() / b1 < 1e-9);
        assert!(((l2 * 2.0) - l1).abs() / l1 < 1e-9, "l1={l1} l2={l2}");
        assert!(((u2 * 2.0) - u1).abs() / u1 < 1e-9, "u1={u1} u2={u2}");
        let z = norm_inv(0.95);
        check_profile_drop(&fit, 1.0, &data, ProfileBmr::Relative(0.1), l1, z, "lin rel 0.1 bmdl");
        check_profile_drop(&fit, 1.0, &data, ProfileBmr::Relative(0.1), u1, z, "lin rel 0.1 bmdu");
    }

    #[test]
    fn lin_absolute_doubles_exactly() {
        let data = lin_data();
        let fit = fit_model(Model::Lin, 1.0, &data, 400, &ok).unwrap().unwrap();
        let t1 = bmr_target(BmrKind::Absolute, 0.5, &fit, 1.0, &data).unwrap();
        let b1 = bmd_root(Model::Lin, 1.0, &fit.params, t1, &data).unwrap();
        let (l1, u1) = profile_interval(&fit, 1.0, &data, ProfileBmr::FixedShift(0.5), b1, 0.95, &ok).unwrap();
        let (l1, u1) = (l1.unwrap(), u1.unwrap());

        let t2 = bmr_target(BmrKind::Absolute, 1.0, &fit, 1.0, &data).unwrap();
        let b2 = bmd_root(Model::Lin, 1.0, &fit.params, t2, &data).unwrap();
        let (l2, u2) = profile_interval(&fit, 1.0, &data, ProfileBmr::FixedShift(1.0), b2, 0.95, &ok).unwrap();
        let (l2, u2) = (l2.unwrap(), u2.unwrap());

        assert!(((b1 * 2.0) - b2).abs() / b2 < 1e-9);
        assert!(((l1 * 2.0) - l2).abs() / l2 < 1e-9, "l1={l1} l2={l2}");
        assert!(((u1 * 2.0) - u2).abs() / u2 < 1e-9, "u1={u1} u2={u2}");
    }

    #[test]
    fn lin_point_unchanged() {
        let data = lin_data();
        let fit = fit_model(Model::Lin, 1.0, &data, 400, &ok).unwrap().unwrap();
        let b = bmd_root(Model::Lin, 1.0, &fit.params, 2.5, &data).unwrap();
        let (l, u) = profile_interval(&fit, 1.0, &data, ProfileBmr::FixedTarget(2.5), b, 0.95, &ok).unwrap();
        let z = norm_inv(0.95);
        check_profile_drop(&fit, 1.0, &data, ProfileBmr::FixedTarget(2.5), l.unwrap(), z, "lin point bmdl");
        check_profile_drop(&fit, 1.0, &data, ProfileBmr::FixedTarget(2.5), u.unwrap(), z, "lin point bmdu");
    }

    #[test]
    fn nonlinear_models_profile_drop_matches_chi2() {
        let z = norm_inv(0.95);
        let dose5 = vec![0.0, 0.5, 1.0, 2.0, 4.0];
        let hill_data = BmdData {
            dose: dose5.clone(),
            n: vec![8.0; 5],
            mean: dose5.iter().map(|&d| 1.0 + 5.0 * d * d / (4.0 + d * d)).collect(),
            sd: vec![0.08; 5],
            control_obs: None,
        };
        let exp4_data = BmdData {
            dose: dose5.clone(),
            n: vec![8.0; 5],
            mean: dose5.iter().map(|&d| 4.0 - 3.0 * libm::exp(-0.6 * d)).collect(),
            sd: vec![0.08; 5],
            control_obs: None,
        };
        let pow_data = BmdData {
            dose: dose5.clone(),
            n: vec![8.0; 5],
            mean: dose5.iter().map(|&d| 1.0 + 2.0 * libm::pow(d, 1.5)).collect(),
            sd: vec![0.08; 5],
            control_obs: None,
        };
        let exp5_dec_data = BmdData {
            dose: vec![0.0, 1.0, 3.0, 6.0, 12.0],
            n: vec![10.0; 5],
            mean: vec![10.0, 9.8, 8.6, 5.8, 3.4],
            sd: vec![0.4; 5],
            control_obs: None,
        };
        let cases: Vec<(&str, Model, f64, &BmdData, ProfileBmr, BmrKind, f64)> = vec![
            ("Hill rel", Model::Hill, 1.0, &hill_data, ProfileBmr::Relative(0.1), BmrKind::Relative, 0.1),
            ("Power rel", Model::Power, 1.0, &pow_data, ProfileBmr::Relative(0.1), BmrKind::Relative, 0.1),
            ("Exp4 rel", Model::Exp4, 1.0, &exp4_data, ProfileBmr::Relative(0.1), BmrKind::Relative, 0.1),
            ("Exp4 abs", Model::Exp4, 1.0, &exp4_data, ProfileBmr::FixedShift(0.3), BmrKind::Absolute, 0.3),
            ("Exp4 sd", Model::Exp4, 1.0, &exp4_data, ProfileBmr::FixedShift(0.08), BmrKind::StdDev, 1.0),
            ("Exp2 rel", Model::Exp2, 1.0, &exp4_data, ProfileBmr::Relative(0.1), BmrKind::Relative, 0.1),
            ("Exp2 sd", Model::Exp2, 1.0, &exp4_data, ProfileBmr::FixedShift(0.08), BmrKind::StdDev, 1.0),
            ("Exp3 rel", Model::Exp3, 1.0, &pow_data, ProfileBmr::Relative(0.1), BmrKind::Relative, 0.1),
            ("Poly2 abs", Model::Poly2, 1.0, &pow_data, ProfileBmr::FixedShift(0.5), BmrKind::Absolute, 0.5),
            ("Exp5 dec rel", Model::Exp5, -1.0, &exp5_dec_data, ProfileBmr::Relative(0.1), BmrKind::Relative, 0.1),
        ];
        for (name, model, sign, data, pbmr, kind, val) in cases {
            let fit = fit_model(model, sign, data, 400, &ok).unwrap().unwrap_or_else(|| panic!("{name}: fit failed"));
            let t = bmr_target(kind, val, &fit, sign, data).unwrap();
            let b = bmd_root(model, sign, &fit.params, t, data).unwrap_or_else(|| panic!("{name}: bmd None"));
            let (l, u) = profile_interval(&fit, sign, data, pbmr, b, 0.95, &ok).unwrap();
            if let Some(bv) = l {
                if bv > 0.0 {
                    check_profile_drop(&fit, sign, data, pbmr, bv, z, &format!("{name} bmdl"));
                }
            }
            if let Some(uv) = u {
                check_profile_drop(&fit, sign, data, pbmr, uv, z, &format!("{name} bmdu"));
            }
        }
    }
}
