//! control.lti.nyquist — Nyquist frequency response and the Nyquist stability count (spec 10.54).
//! Points: the shared frequency-response pipeline (freq_pipeline, same grid rules and evaluation as bode).
//! SISO stability count: Z (closed-loop roots outside the stable region, same closed-loop algebra as margin,
//! X-4c), P (open-loop poles outside), N = Z − P clockwise encirclements of −1 (NQ-3); verified by an
//! independent argument-principle winding of 1 + L along the full indented D-contour (NQ-5).
use crate::freq_pipeline::{closed_loop, evaluate, on_boundary, parse_grid, siso_tf, BOUNDARY_TOL};
use crate::check_states;
use aeoi_core::error::{OpError, Warning};
use aeoi_core::kernels::freqresp as fr;
use aeoi_core::linalg::sort_poles;
use aeoi_core::lti::{parse_lti, Lti, C64};
use aeoi_core::matrix::{complex_vector, dense_real_nd};
use aeoi_core::poly::{polyadd_scaled, roots, strip};
use aeoi_core::{num, opt_num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};
use std::f64::consts::PI;

operator_struct!(Nyquist, "control.lti.nyquist");

pub struct NyquistInput {
    pub sys: Lti,
    pub w: Vec<f64>,
}

/// NQ-5: indentation radius factor, winding step limit and evaluation budget.
const INDENT: f64 = 1e-3;
const MAX_STEP: f64 = PI / 8.0;
const MAX_EVALS: usize = 200_000;
const MIN_PIECES: usize = 32;

fn boundary_dist(r: &C64, disc: bool) -> f64 {
    if disc { r.norm() - 1.0 } else { r.re }
}
fn outside(r: &C64, disc: bool) -> bool {
    !on_boundary(r, disc) && boundary_dist(r, disc) > 0.0
}

/// One smooth piece of the indented D-contour, s(t), t ∈ [0, 1].
enum Piece {
    /// continuous axis segment s = jω, ω from a to b (a = −∞ or b = +∞ allowed)
    Axis { a: f64, b: f64 },
    /// circular arc s = c + r·e^{jψ}, ψ from p0 to p1
    Arc { c: C64, r: f64, p0: f64, p1: f64 },
    /// discrete unit-circle segment z = e^{jθ}, θ from a to b
    Circle { a: f64, b: f64 },
}

impl Piece {
    fn at(&self, t: f64) -> Option<C64> {
        match *self {
            Piece::Axis { a, b } => {
                if a.is_infinite() && b.is_infinite() {
                    // whole axis: t=0 → −∞, t=0.5 → 0, t=1 → +∞
                    if t <= 0.0 || t >= 1.0 {
                        None
                    } else {
                        let u = 2.0 * t - 1.0;
                        Some(C64::new(0.0, u / (1.0 - u.abs())))
                    }
                } else if a.is_infinite() && a.is_sign_negative() {
                    if t <= 0.0 {
                        None // the point at −∞
                    } else {
                        let sc = b.abs().max(1.0);
                        Some(C64::new(0.0, b - sc * (1.0 - t) / t))
                    }
                } else if b.is_infinite() {
                    if t >= 1.0 {
                        None // the point at +∞
                    } else {
                        let sc = a.abs().max(1.0);
                        Some(C64::new(0.0, a + sc * t / (1.0 - t)))
                    }
                } else {
                    Some(C64::new(0.0, a + (b - a) * t))
                }
            }
            Piece::Arc { c, r, p0, p1 } => Some(c + C64::from_polar(r, p0 + (p1 - p0) * t)),
            Piece::Circle { a, b } => Some(C64::from_polar(1.0, a + (b - a) * t)),
        }
    }
    /// parameter value of a feature location (frequency or angle) inside the piece, if any
    fn param_of(&self, x: f64) -> Option<f64> {
        match *self {
            Piece::Axis { a, b } => {
                if a.is_infinite() && b.is_infinite() {
                    if !x.is_finite() {
                        None
                    } else {
                        let u = x / (1.0 + x.abs()); // in (−1, 1)
                        Some(0.5 * (u + 1.0))
                    }
                } else if a.is_infinite() && a.is_sign_negative() {
                    if !x.is_finite() || x >= b {
                        None
                    } else {
                        let sc = b.abs().max(1.0);
                        Some(sc / (sc + (b - x)))
                    }
                } else if b.is_infinite() {
                    if x <= a || !x.is_finite() {
                        None
                    } else {
                        let u = (x - a) / a.abs().max(1.0);
                        Some(u / (1.0 + u))
                    }
                } else if x <= a || x >= b {
                    None
                } else {
                    Some((x - a) / (b - a))
                }
            }
            Piece::Circle { a, b } => if x > a && x < b { Some((x - a) / (b - a)) } else { None },
            Piece::Arc { .. } => None,
        }
    }
}

struct Winding<'a> {
    num: &'a [f64],
    den: &'a [f64],
    f_inf: C64,
    evals: usize,
}

impl<'a> Winding<'a> {
    fn f(&mut self, s: Option<C64>) -> Option<C64> {
        self.evals += 1;
        match s {
            None => Some(self.f_inf),
            Some(s) => fr::tf_point(self.num, self.den, s).map(|(l, _)| l + 1.0),
        }
    }
    /// Δarg F over [t0, t1] by adaptive bisection (NQ-5); None when the budget is exhausted or F = 0 / a pole.
    fn track(&mut self, p: &Piece, t0: f64, t1: f64, f0: C64, f1: C64, depth: usize, ctx: &ExecCtx) -> Option<f64> {
        if self.evals > MAX_EVALS || f0.norm() == 0.0 || f1.norm() == 0.0 {
            return None;
        }
        if self.evals % 4096 == 0 && ctx.check().is_err() {
            return None;
        }
        let d = (f1 / f0).arg();
        let tm = 0.5 * (t0 + t1);
        let fm = self.f(p.at(tm))?;
        if fm.norm() == 0.0 {
            return None;
        }
        let (d1, d2) = ((fm / f0).arg(), (f1 / fm).arg());
        if d.abs() <= MAX_STEP && d1.abs() <= MAX_STEP && d2.abs() <= MAX_STEP && (d1 + d2 - d).abs() <= 1e-9 {
            return Some(d);
        }
        if depth >= 60 {
            return None;
        }
        Some(self.track(p, t0, tm, f0, fm, depth + 1, ctx)? + self.track(p, tm, t1, fm, f1, depth + 1, ctx)?)
    }
    fn piece(&mut self, p: &Piece, features: &[f64], ctx: &ExecCtx) -> Option<f64> {
        let mut ts: Vec<f64> = (0..=MIN_PIECES).map(|k| k as f64 / MIN_PIECES as f64).collect();
        ts.extend(features.iter().filter_map(|x| p.param_of(*x)));
        ts.sort_by(|a, b| a.total_cmp(b));
        ts.dedup();
        let mut total = 0.0;
        let mut prev = self.f(p.at(ts[0]))?;
        for k in 1..ts.len() {
            let cur = self.f(p.at(ts[k]))?;
            total += self.track(p, ts[k - 1], ts[k], prev, cur, 0, ctx)?;
            prev = cur;
        }
        Some(total)
    }
}

fn wrap_arg(p: &C64) -> f64 {
    let t = p.arg();
    if t < 0.0 { t + 2.0 * PI } else { t }
}

/// Boundary poles projected onto the contour (signed ω, or θ ∈ [0, 2π)) and clustered.
fn boundary_centres(poles: &[C64], disc: bool) -> Vec<f64> {
    let mut x: Vec<f64> = poles.iter().filter(|p| on_boundary(p, disc)).map(|p| if disc { wrap_arg(p) } else { p.im }).collect();
    x.sort_by(|a, b| a.partial_cmp(b).unwrap());
    let mut out: Vec<f64> = Vec::new();
    for v in x {
        if let Some(l) = out.last() {
            if (v - l).abs() <= 1e-6 * v.abs().max(1.0) {
                continue;
            }
        }
        out.push(v);
    }
    out
}

/// NQ-5 winding of F = 1 + L along the full indented D-contour; returns (N_numeric, evaluations).
/// N_num = −Δarg / (2π). Equivalent to the upper-half /π form when conjugate symmetry holds and
/// no indent sits on the real axis (a pole at s = 0 or z = 1).
fn winding(num: &[f64], den: &[f64], poles: &[C64], zeros: &[C64], clp: &[C64], disc: bool, ctx: &ExecCtx) -> (Option<f64>, usize) {
    let lead = if num.len() == den.len() { num[0] / den[0] } else { 0.0 };
    let mut wd = Winding { num, den, f_inf: C64::new(1.0 + lead, 0.0), evals: 0 };
    let centres = boundary_centres(poles, disc);
    let point = |x: f64| if disc { C64::from_polar(1.0, x) } else { C64::new(0.0, x) };
    let proj = |r: &C64| if disc { wrap_arg(r) } else { r.im };
    let radius = |x: f64| {
        let c = point(x);
        let mut d = x.abs().max(1.0);
        let in_cluster = |r: &C64| on_boundary(r, disc) && (proj(r) - x).abs() <= 1e-6 * x.abs().max(1.0);
        for r in poles.iter().filter(|r| !in_cluster(r)).chain(zeros).chain(clp) {
            d = d.min((r - c).norm());
        }
        for y in &centres {
            if *y != x {
                d = d.min((point(*y) - c).norm());
            }
        }
        INDENT * d
    };
    let features: Vec<f64> = poles.iter().chain(zeros).chain(clp).map(|r| if disc { wrap_arg(r) } else { r.im }).collect();
    let mut pieces: Vec<Piece> = Vec::new();
    if disc {
        let pole_at_one = centres.iter().any(|x| *x <= 1e-12 || (2.0 * PI - *x) <= 1e-12);
        let mut pos = 0.0;
        if pole_at_one {
            let r = radius(0.0);
            let dl = 2.0 * (r / 2.0).asin();
            pieces.push(Piece::Arc { c: point(0.0), r, p0: -PI / 2.0, p1: PI / 2.0 });
            pos = dl;
        }
        for &x in &centres {
            if x <= 1e-12 || (2.0 * PI - x) <= 1e-12 {
                continue;
            }
            let r = radius(x);
            let dl = 2.0 * (r / 2.0).asin();
            if pos < x - dl {
                pieces.push(Piece::Circle { a: pos, b: x - dl });
            }
            pieces.push(Piece::Arc { c: point(x), r, p0: x - PI / 2.0, p1: x + PI / 2.0 });
            pos = x + dl;
        }
        let end = if pole_at_one {
            let r = radius(0.0);
            2.0 * PI - 2.0 * (r / 2.0).asin()
        } else {
            2.0 * PI
        };
        if pos < end {
            pieces.push(Piece::Circle { a: pos, b: end });
        }
    } else {
        // Split the unbounded axis at 0 when there is no indent there, so a piece
        // never has both ends at infinity (at() compactifies one infinite end).
        let mut pos = f64::NEG_INFINITY;
        let split_at_zero = !centres.iter().any(|x| x.abs() <= 1e-12);
        for &x in &centres {
            if split_at_zero && pos < 0.0 && x - radius(x) > 0.0 {
                pieces.push(Piece::Axis { a: pos, b: 0.0 });
                pos = 0.0;
            }
            let r = radius(x);
            pieces.push(Piece::Axis { a: pos, b: x - r });
            pieces.push(Piece::Arc { c: point(x), r, p0: -PI / 2.0, p1: PI / 2.0 });
            pos = x + r;
        }
        if split_at_zero && pos < 0.0 {
            pieces.push(Piece::Axis { a: pos, b: 0.0 });
            pos = 0.0;
        }
        pieces.push(Piece::Axis { a: pos, b: f64::INFINITY });
        // Large RHP arc at infinity contributes Δarg ≈ 0 for a strictly proper real system
        // (1 + L(∞) ≈ 1). The ±∞ axis ends already evaluate as f_inf, so the arc is omitted.
    }
    let mut total = 0.0;
    for p in &pieces {
        match wd.piece(p, &features, ctx) {
            Some(d) => total += d,
            None => return (None, wd.evals),
        }
    }
    (Some(-total / (2.0 * PI)), wd.evals)
}

impl Operator for Nyquist {
    type Input = NyquistInput;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(NyquistInput, Vec<Warning>), OpError> {
        let mut warnings = Vec::new();
        let sys = parse_lti(&args["system"], "/system", host, &mut warnings, self.meta.max_dense("/system/A"))?;
        if let Lti::Ss { a, .. } = &sys {
            check_states(&self.meta, a.nrows(), "/system/A")?;
        }
        let w = parse_grid(&args["frequency"], sys.ts())?;
        Ok((NyquistInput { sys, w }, warnings))
    }
    fn estimate(&self, i: &NyquistInput) -> Option<Value> {
        let (ny, nu) = i.sys.dims();
        Some(json!({"frequency_points": i.w.len(), "output_values": 2 * ny * nu * i.w.len()}))
    }
    fn execute(&self, inp: NyquistInput, ctx: &ExecCtx) -> Result<Output, OpError> {
        let (ny, nu) = inp.sys.dims();
        let nw = inp.w.len();
        let disc = inp.sys.ts() > 0.0;
        let mut warnings = Vec::new();
        let ev = evaluate(&inp.sys, &inp.w, &self.meta, ctx)?;
        if let Some(wn) = ev.near_pole_warning(&inp.w) {
            warnings.push(wn);
        }
        let re: Vec<f64> = ev.h.iter().map(|c| c.re).collect();
        let im: Vec<f64> = ev.h.iter().map(|c| c.im).collect();
        let all_finite = re.iter().chain(&im).all(|x| x.is_finite());
        let (worst_k, worst) = ev.worst();
        // ---- SISO stability count (NQ-2 – NQ-5)
        let mut count = json!({"encirclements": null, "open_loop_unstable_poles": null, "closed_loop_unstable_poles": null, "closed_loop_stable": null, "boundary_poles": null});
        let mut winding_ok = Value::Null;
        let mut derived_extra = json!({});
        if ny * nu == 1 {
            let (n, d) = siso_tf(&inp.sys);
            let mut poles = roots(&d);
            let mut zeros = if n.len() == 1 && n[0] == 0.0 { vec![] } else { roots(&n) };
            let (mut clp, cl_stable) = closed_loop(&n, &d, disc);
            sort_poles(&mut poles);
            sort_poles(&mut zeros);
            sort_poles(&mut clp);
            let p_out = poles.iter().filter(|p| outside(p, disc)).count();
            let p_bnd = poles.iter().filter(|p| on_boundary(p, disc)).count();
            let critical_root = clp.iter().any(|r| on_boundary(r, disc));
            let cl_deg_drop = strip(&polyadd_scaled(&n, &d, 1.0)).len() < d.len();
            count["closed_loop_stable"] = json!(cl_stable);
            count["open_loop_unstable_poles"] = json!(p_out);
            count["boundary_poles"] = json!(p_bnd);
            if critical_root || cl_deg_drop {
                warnings.push(Warning::new("W.DOMAIN.NYQUIST_COUNT_UNAVAILABLE", if cl_deg_drop {
                    "1 + L 的最高次项抵消（1 + D = 0）：Nyquist 曲线在 ω → ∞ 处经过 −1 点，闭环不 proper，包围次数无定义；encirclements、closed_loop_unstable_poles 为 null。".to_string()
                } else {
                    format!("闭环特征根落在{}上（NQ-2 阈值 {BOUNDARY_TOL:e}）：Nyquist 曲线经过 −1 点，包围次数无定义；encirclements、closed_loop_unstable_poles 为 null，closed_loop_stable 仍按闭环特征根判定。", if disc { "单位圆" } else { "虚轴" })
                }).path("/system").details(json!({"reason": if cl_deg_drop { "closed_loop_improper" } else { "critical_point_on_curve" }})));
            } else {
                let z_out = clp.iter().filter(|r| outside(r, disc)).count();
                let nn = z_out as i64 - p_out as i64;
                count["encirclements"] = json!(nn);
                count["closed_loop_unstable_poles"] = json!(z_out);
                let (wn, evals) = winding(&n, &d, &poles, &zeros, &clp, disc, ctx);
                ctx.check()?;
                // null when the tracking could not finish (evaluation budget, NQ-5): not evidence either way
                winding_ok = wn.map(|x| json!((x - nn as f64).abs() <= 0.25)).unwrap_or(Value::Null);
                derived_extra = json!({"winding_numeric": opt_num(wn), "winding_evaluations": evals});
            }
            derived_extra["open_loop_poles"] = complex_vector(&poles);
            derived_extra["closed_loop_poles"] = complex_vector(&clp);
        } else {
            warnings.push(Warning::new("W.DOMAIN.NYQUIST_COUNT_UNAVAILABLE", format!("{ny}×{nu} MIMO 系统：只给出各通道的频率响应；包围次数与闭环稳定性判定只对 SISO 定义（NQ-6），相应字段为 null。")).path("/system").details(json!({"reason": "mimo"})));
        }
        let est = if ev.estimate_kind == "none" {
            Value::Null
        } else {
            json!({"kind": ev.estimate_kind, "rel_max": worst, "worst_frequency_rad_s": inp.w[worst_k], "basis": ev.basis})
        };
        let mut result = json!({
            "w": {"unit": "rad/s", "value": dense_real_nd(&[nw], &inp.w)},
            "real": {"unit": "1", "value": dense_real_nd(&[ny, nu, nw], &re)},
            "imag": {"unit": "1", "value": dense_real_nd(&[ny, nu, nw], &im)},
            "contour": {"kind": if disc { "unit_circle" } else { "imaginary_axis" },
                        "boundary_poles": if disc { "indented outward (not counted in P)" } else { "indented to the right (not counted in P)" },
                        "encirclement_direction": "clockwise", "relation": "Z = N + P"}
        });
        for (k, v) in count.as_object().unwrap() {
            result[k] = v.clone();
        }
        let mut derived = json!({"poles_source": "siso tf (zpk expanded, ss by ss2tf)"});
        for (k, v) in derived_extra.as_object().unwrap() {
            derived[k] = v.clone();
        }
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": Value::Null,
            "condition": {"representation": inp.sys.kind(), "max_cond_sI_minus_A": opt_num(ev.max_cond_ss), "max_rel_error_estimate": num(worst)},
            "error_estimate": est,
            "checks": {"all_finite": all_finite, "frequencies_strictly_increasing": true, "winding_consistent": winding_ok},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": derived
        });
        Ok(Output { result, trust, warnings })
    }
}
