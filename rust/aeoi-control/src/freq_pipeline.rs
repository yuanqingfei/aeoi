//! Shared frequency-response pipeline (RI-1a; roadmap kernel `frpipe`): frequency-grid validation, evaluation
//! of G(jω) / G(e^{jωts}) on the grid with the per-point error bound, and the SISO loop algebra used by the
//! Nyquist stability count (open-loop tf, closed-loop characteristic roots). Used by control.lti.bode,
//! control.lti.nyquist (grid + evaluation) and control.analysis.margin, control.lti.nyquist (loop algebra),
//! so that the grid rules, the pole-on-grid decision and the closed-loop stability decision are the same
//! code in every operator (spec X-4c). Extracted from bode.rs / margin.rs in v0.4.36 (outputs unchanged).
use crate::U;
use aeoi_core::error::{modify_input, OpError, Warning};
use aeoi_core::kernels::freqresp as fr;
use aeoi_core::linalg::cond2_c;
use aeoi_core::lti::{Lti, C64};
use aeoi_core::poly::{polyadd_scaled, roots, strip};
use aeoi_core::sysalg::{ss2tf, zpk2tf};
use aeoi_core::{ExecCtx, OperatorMeta};
use serde_json::{json, Value};
use std::f64::consts::PI;

/// Frequency grid in rad/s from the bode-style `frequency` object (explicit, strictly increasing, or logspace;
/// rad/s or Hz). Discrete systems: every point ≤ π/ts (E.DOMAIN.ABOVE_NYQUIST with a patch).
pub fn parse_grid(f: &Value, ts: f64) -> Result<Vec<f64>, OpError> {
    let scale = if f["unit"] == "Hz" { 2.0 * PI } else { 1.0 };
    let mut w: Vec<f64> = match f["mode"].as_str() {
        Some("explicit") => {
            let v: Vec<f64> = f["values"].as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect();
            if let Some(i) = (1..v.len()).find(|&i| v[i] <= v[i - 1]) {
                let mut sorted = v.clone();
                sorted.sort_by(|a, b| a.partial_cmp(b).unwrap());
                sorted.dedup();
                return Err(OpError::new("E.VALIDATION.GRID", format!("频率点必须严格递增（第 {i} 个点不大于前一个）；相位展开依赖频率顺序。"), "对频率点升序排序并去重后重试。")
                    .path(&format!("/frequency/values/{i}"))
                    .remedy(modify_input("sort", "升序排序并去重", "high", false, json!([{"op": "replace", "path": "/frequency/values", "value": sorted}]))));
            }
            v
        }
        _ => {
            let (lo, hi, n) = (f["min"].as_f64().unwrap(), f["max"].as_f64().unwrap(), f["n"].as_u64().unwrap() as usize);
            if lo >= hi {
                return Err(OpError::new("E.VALIDATION.RANGE", "logspace 要求 min < max。", "交换 min 与 max。")
                    .path("/frequency")
                    .remedy(modify_input("swap", "交换 min 与 max", "high", false, json!([{"op": "replace", "path": "/frequency/min", "value": hi}, {"op": "replace", "path": "/frequency/max", "value": lo}]))));
            }
            let (a, b) = (lo.log10(), hi.log10());
            (0..n).map(|k| 10f64.powf(a + (b - a) * k as f64 / (n - 1) as f64)).collect()
        }
    };
    for x in w.iter_mut() {
        *x *= scale;
    }
    if ts > 0.0 {
        let nyq = PI / ts;
        if let Some(i) = w.iter().position(|&x| x > nyq * (1.0 + 1e-12)) {
            let mut e = OpError::new("E.DOMAIN.ABOVE_NYQUIST", format!("离散系统（ts = {ts} s）的频率响应只定义到 Nyquist 频率 π/ts = {nyq:.6} rad/s，第 {i} 个频率点超出。"), "去掉高于 π/ts 的频率点，或把上限设为 π/ts。")
                .path("/frequency")
                .detail("nyquist_rad_s", json!(nyq));
            e = if f["mode"] == "explicit" {
                let kept: Vec<Value> = f["values"].as_array().unwrap().iter().filter(|x| x.as_f64().unwrap() * scale <= nyq).cloned().collect();
                e.remedy(modify_input("drop", "删除高于 Nyquist 的频率点", "high", false, json!([{"op": "replace", "path": "/frequency/values", "value": kept}])))
            } else {
                e.remedy(modify_input("cap", "把上限设为 Nyquist 频率", "high", false, json!([{"op": "replace", "path": "/frequency/max", "value": nyq / scale}])))
            };
            return Err(e);
        }
    }
    Ok(w)
}

/// G on the grid: h[(i·nu + j)·nw + k], per-point first-order relative error bound / estimate.
pub struct FreqEval {
    pub h: Vec<C64>,
    pub rel_bound: Vec<f64>,
    pub max_cond_ss: Option<f64>,
    pub estimate_kind: &'static str,
    pub basis: &'static str,
}

/// E.NUMERICAL.POLE_ON_GRID for grid point k.
pub fn pole_err(k: usize, w: f64) -> OpError {
    OpError::new("E.NUMERICAL.POLE_ON_GRID", format!("频率点 ω = {w} rad/s 与系统极点重合（或在数值上无法区分），该点频率响应为无穷大。"), "去掉或微移该频率点后重试；若需要谐振峰值，使用相邻频率。")
        .path(&format!("/frequency/values/{k}"))
        .detail("frequency_rad_s", json!(w))
}

/// Evaluate the system on the grid (tf: Horner with a priori bound; zpk: product with a priori bound;
/// ss: complex LU of sI − A with the 4·n·u·κ₂ heuristic when n ≤ limits.max_states_for_svd_condition).
pub fn evaluate(sys: &Lti, w: &[f64], meta: &OperatorMeta, ctx: &ExecCtx) -> Result<FreqEval, OpError> {
    let (ny, nu) = sys.dims();
    let nw = w.len();
    let ts = sys.ts();
    let s_of = |w: f64| fr::s_of(w, ts);
    let mut h = vec![C64::new(0.0, 0.0); ny * nu * nw];
    let mut rel_bound = vec![0.0f64; nw];
    let mut max_cond_ss: Option<f64> = None;
    let (estimate_kind, basis) = match sys {
        Lti::Tf { num, den, .. } => {
            for k in 0..nw {
                let s = s_of(w[k]);
                for i in 0..ny {
                    for j in 0..nu {
                        let (v, bnd) = fr::tf_point(&num[i][j], &den[i][j], s).ok_or_else(|| pole_err(k, w[k]))?;
                        h[(i * nu + j) * nw + k] = v;
                        rel_bound[k] = rel_bound[k].max(bnd + U);
                    }
                }
                if k % 4096 == 0 {
                    ctx.check()?;
                }
            }
            ("a_priori_bound", "Horner 先验误差界（一阶）：|Δp/p| ≤ γ_{2n}·Σ|a_k||s|^k/|p(s)|（Higham 2002 §5.1），分子分母相加；dB 误差 ≈ 8.686×相对误差，相位误差 ≈ 57.30°×相对误差")
        }
        Lti::Zpk { z, p, k: gain, .. } => {
            for k in 0..nw {
                let s = s_of(w[k]);
                let (v, bnd) = fr::zpk_point(z, p, *gain, s).ok_or_else(|| pole_err(k, w[k]))?;
                h[k] = v;
                rel_bound[k] = bnd;
            }
            ("a_priori_bound", "乘积形式先验误差界（一阶）：Σ u·(|s|+|r|)/|s−r| + (n_z+n_p+1)·u；dB 误差 ≈ 8.686×相对误差，相位误差 ≈ 57.30°×相对误差")
        }
        Lti::Ss { a, b, c, d, .. } => {
            let n = a.nrows();
            let ac = a.map(|x| C64::new(x, 0.0));
            let bc = b.map(|x| C64::new(x, 0.0));
            let cc = c.map(|x| C64::new(x, 0.0));
            let dc = d.map(|x| C64::new(x, 0.0));
            let use_svd = n <= meta.manifest["limits"]["max_states_for_svd_condition"].as_u64().unwrap_or(64) as usize;
            for k in 0..nw {
                let s = s_of(w[k]);
                let g = if n == 0 {
                    dc.clone()
                } else {
                    let (x, m) = fr::resolvent(&ac, &bc, s).ok_or_else(|| pole_err(k, w[k]))?;
                    if use_svd {
                        let kappa = cond2_c(&m);
                        if !kappa.is_finite() || kappa * U * n as f64 >= 0.5 {
                            return Err(pole_err(k, w[k]));
                        }
                        max_cond_ss = Some(max_cond_ss.unwrap_or(0.0).max(kappa));
                        rel_bound[k] = 4.0 * n as f64 * U * kappa;
                    }
                    &cc * x + &dc
                };
                for i in 0..ny {
                    for j in 0..nu {
                        h[(i * nu + j) * nw + k] = g[(i, j)];
                    }
                }
                if k % 256 == 0 {
                    ctx.check()?;
                }
            }
            if use_svd {
                ("heuristic", "启发式估计 4·n·u·κ₂(sI−A)（逐频点），不是严格上界；dB 误差 ≈ 8.686×相对误差")
            } else {
                ("none", "n 超过 max_states_for_svd_condition，未估计")
            }
        }
    };
    Ok(FreqEval { h, rel_bound, max_cond_ss, estimate_kind, basis })
}

impl FreqEval {
    /// (index, value) of the largest per-point bound.
    pub fn worst(&self) -> (usize, f64) {
        self.rel_bound.iter().cloned().enumerate().fold((0, 0.0), |a, (k, b)| if b > a.1 { (k, b) } else { a })
    }
    /// W.NUMERICAL.NEAR_POLE when the worst estimate exceeds 1e-6.
    pub fn near_pole_warning(&self, w: &[f64]) -> Option<Warning> {
        let (worst_k, worst) = self.worst();
        if self.estimate_kind != "none" && worst > 1e-6 {
            Some(Warning::new("W.NUMERICAL.NEAR_POLE", format!("ω = {} rad/s 附近求值条件差，相对误差估计 {:.2e}。", w[worst_k], worst)).path("/frequency").details(json!({"frequency_rad_s": w[worst_k], "rel_error_estimate": worst})))
        } else {
            None
        }
    }
}

/// SISO open loop as a real tf (num, den), stripped: tf as given, zpk expanded, ss by ss2tf (scipy convention).
/// The caller has checked SISO and the state limit.
pub fn siso_tf(sys: &Lti) -> (Vec<f64>, Vec<f64>) {
    let (n, d) = match sys {
        Lti::Tf { num, den, .. } => (num[0][0].clone(), den[0][0].clone()),
        Lti::Zpk { z, p, k, .. } => zpk2tf(z, p, *k),
        Lti::Ss { .. } => {
            let (n, d) = ss2tf(&sys.to_ss());
            (n[0][0].clone(), d)
        }
    };
    (strip(&n), strip(&d))
}

/// NQ-2 boundary band: a root r is on the stability boundary when |Re r| ≤ τ·max(1, |r|) (continuous) or
/// ||r| − 1| ≤ τ (discrete), τ = 1e-8.
pub const BOUNDARY_TOL: f64 = 1e-8;
pub fn on_boundary(r: &C64, disc: bool) -> bool {
    if disc { (r.norm() - 1.0).abs() <= BOUNDARY_TOL } else { r.re.abs() <= BOUNDARY_TOL * r.norm().max(1.0) }
}
/// strictly inside the stable region and not on the boundary band
pub fn strictly_stable(r: &C64, disc: bool) -> bool {
    !on_boundary(r, disc) && if disc { r.norm() < 1.0 } else { r.re < 0.0 }
}

/// Closed-loop characteristic roots of negative unity feedback, roots(num + den), and the stability decision:
/// every root strictly stable and outside the NQ-2 boundary band (v0.4.36; before, margin used Re < 0 / |r| < 1
/// without a band, so a root exactly on the axis could be called stable after rounding). margin and nyquist
/// both use this (X-4c).
pub fn closed_loop(num: &[f64], den: &[f64], disc: bool) -> (Vec<C64>, bool) {
    let clp = roots(&strip(&polyadd_scaled(num, den, 1.0)));
    let stable = clp.iter().all(|p| strictly_stable(p, disc));
    (clp, stable)
}
