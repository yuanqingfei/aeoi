//! signal.filter.filtfilt (spec 10.50) and signal.design.freqz (spec 10.51), v0.4.32.
//!
//! filtfilt runs the transposed direct form II of signal.filter.filter twice (kernels::filter, RI-1). Author's
//! decision (2026-11-27): MATLAB's edge handling — odd reflection of nfact = 3·(nfilt − 1) samples (sos: 3·2L),
//! steady-state initial state scaled by the first sample. freqz evaluates b/a (or each section) as polynomials in
//! z with the error-bounded Horner of control.lti.bode's tf path (kernels::freqresp::tf_point). Author's decisions:
//! MATLAB's default grid (512 points on [0, π), π excluded) and the output h + magnitude (dB) + unwrapped phase (rad).
use crate::filter::{de_residual, parse_form, unstable_poles, Form};
use crate::interp1::vec1;
use aeoi_core::error::{modify_input, OpError, Warning};
use aeoi_core::kernels::filter::{filtfilt_ba, lfilter, lfilter_zi, odd_extend};
use aeoi_core::kernels::freqresp::{gamma, horner, mag_phase, s_of};
use aeoi_core::lti::C64;
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Filtfilt, "signal.filter.filtfilt");
operator_struct!(Freqz, "signal.design.freqz");

const U: f64 = f64::EPSILON / 2.0;

fn row(v: &[f64]) -> Vec<Value> {
    v.iter().map(|x| num(*x)).collect()
}

// ============================================================================================= filtfilt
pub struct InFf {
    x: Vec<Vec<f64>>,
    x_1d: bool,
    form: Form,
    nfact: usize,
}

fn no_steady(path: &str, what: &str) -> OpError {
    OpError::new("E.DOMAIN.NO_STEADY_STATE", format!("{what}的分母系数之和为 0：滤波器在 z = 1 处有极点（例如积分器），常数输入没有稳态，filtfilt 的初始状态无定义。"), "积分型滤波器不适合零相位滤波；检查 a 的系数，或改用 signal.filter.filter。").path(path)
}

impl Operator for Filtfilt {
    type Input = InFf;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(InFf, Vec<Warning>), OpError> {
        let form = parse_form(args, host)?;
        let (xv, xs) = vec1(&args["x"], "/x", host)?;
        let (x, x_1d): (Vec<Vec<f64>>, bool) = match xs.as_slice() {
            [_] => (vec![xv], true),
            [k, n] if *k >= 1 => ((0..*k).map(|r| xv[r * n..(r + 1) * n].to_vec()).collect(), false),
            _ => return Err(OpError::new("E.VALIDATION.SHAPE", format!("x 的 shape 是 {xs:?}；要求 [n] 或 [k, n]（每行一个通道）。"), "MATLAB 按列存通道，这里按行：若 x 是 [n, k]，先转置。").path("/x/shape")),
        };
        let nfact = match &form {
            Form::Ba(b, a) => (3 * (b.len().max(a.len()) - 1)).max(1),
            Form::Sos(s) => 6 * s.len(),
        };
        let n = x[0].len();
        if n <= nfact {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("信号只有 {n} 个样本，必须多于延拓长度 nfact = {nfact}（3 × 滤波器阶数，同 MATLAB filtfilt）。"), "加长信号，或降低滤波器阶数。").path("/x/shape").detail("min_length", json!(nfact + 1)));
        }
        match &form {
            Form::Ba(b, a) => {
                if lfilter_zi(b, a).is_none() {
                    return Err(no_steady("/a", "a "));
                }
            }
            Form::Sos(s) => {
                if let Some(r) = s.iter().position(|sec| lfilter_zi(&sec[..3], &sec[3..]).is_none()) {
                    return Err(no_steady(&format!("/sos/data/{}", r * 6 + 3), &format!("sos 第 {r} 节")));
                }
            }
        }
        Ok((InFf { x, x_1d, form, nfact }, Vec::new()))
    }
    fn execute(&self, i: InFf, ctx: &ExecCtx) -> Result<Output, OpError> {
        let mut ys = Vec::new();
        let mut worst = 0.0f64;
        for x in &i.x {
            let y = match &i.form {
                Form::Ba(b, a) => {
                    let zi = lfilter_zi(b, a).unwrap();
                    let (y, ext, y1, y2) = filtfilt_ba(b, a, &zi, x, i.nfact);
                    let r: Vec<f64> = y1.iter().rev().copied().collect();
                    let m = b.len().max(a.len());
                    worst = worst.max(de_residual(b, a, &ext, &y1, m - 1)).max(de_residual(b, a, &r, &y2, m - 1));
                    y
                }
                Form::Sos(s) => {
                    // each section in turn, its zi scaled by the first sample of that section's input (MATLAB)
                    let mut cur = odd_extend(x, i.nfact);
                    for pass in 0..2 {
                        for sec in s {
                            let zi = lfilter_zi(&sec[..3], &sec[3..]).unwrap();
                            let z0: Vec<f64> = zi.iter().map(|v| v * cur[0]).collect();
                            let (out, _) = lfilter(&sec[..3], &sec[3..], &cur, Some(&z0));
                            worst = worst.max(de_residual(&sec[..3], &sec[3..], &cur, &out, 2));
                            cur = out;
                        }
                        if pass == 0 {
                            cur.reverse();
                        }
                    }
                    cur.reverse();
                    cur[i.nfact..i.nfact + x.len()].to_vec()
                }
            };
            ys.push(y);
            ctx.check()?;
        }
        let mut warnings = Vec::new();
        let up = unstable_poles(&i.form);
        if !up.is_empty() {
            let mx = up.iter().cloned().fold(0.0, f64::max);
            warnings.push(Warning::new("W.DOMAIN.UNSTABLE_SYSTEM", format!("滤波器不稳定：{} 个极点在单位圆上或圆外（最大模 {mx:.6}）。正反两次递推都可能无界增长。", up.len())).path(if matches!(i.form, Form::Sos(_)) { "/sos" } else { "/a" }).details(json!({"max_pole_radius": num(mx)})));
        }
        let m_order = match &i.form { Form::Ba(b, a) => b.len().max(a.len()), Form::Sos(_) => 3 };
        let thr = 10.0 * m_order as f64 * U;
        let n = i.x[0].len();
        let k = i.x.len();
        let y_val = if i.x_1d { json!({"dtype": "f64", "shape": [n], "data": row(&ys[0])}) } else { json!({"dtype": "f64", "shape": [k, n], "data": ys.iter().flat_map(|y| row(y)).collect::<Vec<_>>()}) };
        let finite = ys.iter().flatten().all(|v| v.is_finite());
        let result = json!({"y": y_val, "form": if matches!(i.form, Form::Sos(_)) { "sos" } else { "ba" }, "pad_length": i.nfact, "padding": "odd"});
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"difference_equation": num(worst), "threshold": num(thr), "definition": "正向与反向两次递推（在延拓后的序列上）的差分方程残差，同 FL-4；前 m − 1 个样本（有初始状态）不查"},
            "condition": {"unstable_pole_count": up.len()},
            "error_estimate": {"applicable": false, "note": "每次递推满足差分方程到舍入量级；两端的值取决于延拓方式（FF-2）"},
            "checks": {"difference_equation": worst <= thr, "all_finite": finite},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"effective_response": "|H(e^{jω})|²，零相位", "nfact_rule": if matches!(i.form, Form::Sos(_)) { "3·(2L)" } else { "max(1, 3·(nfilt − 1))" }}
        });
        Ok(Output { result, trust, warnings })
    }
}

// ================================================================================================ freqz
/// num(z)/den(z) by the Horner of kernels::freqresp with the numerator and denominator bounds kept apart
/// (FZ-3): γ(2m)·Σ|c_i||z|^i/|P(z)| each. None at a pole (|den| = 0 or its bound ≥ 1/2). Same rule as tf_point.
fn point(num: &[f64], den: &[f64], z: C64) -> Option<(C64, f64, f64)> {
    let (nv, nm) = horner(num, z);
    let (dv, dm) = horner(den, z);
    let bd = gamma(2 * den.len()) * dm / dv.norm();
    if dv.norm() == 0.0 || bd >= 0.5 {
        return None;
    }
    let bn = if nv.norm() == 0.0 { 0.0 } else { gamma(2 * num.len()) * nm / nv.norm() };
    Some((nv / dv, bn, bd))
}

pub struct InFz {
    form: Form,
    w: Vec<f64>,
    f: Option<Vec<f64>>,
    grid: Value,
}

impl Operator for Freqz {
    type Input = InFz;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(InFz, Vec<Warning>), OpError> {
        // a omitted with b given: FIR, a = [1] (as MATLAB freqz(b))
        let mut args2 = args.clone();
        if args.get("b").is_some() && args.get("a").is_none() && args.get("sos").is_none() {
            args2["a"] = json!([1.0]);
        }
        let form = parse_form(&args2, host)?;
        let fs = args.get("fs").and_then(|v| v.as_f64());
        let explicit = args.get("w").is_some();
        if explicit && (args.get("n").is_some() || args.get("whole").is_some()) {
            let mut patch = Vec::new();
            let mut fields = vec!["w"];
            for k in ["n", "whole"] {
                if args.get(k).is_some() {
                    patch.push(json!({"op": "remove", "path": format!("/{k}")}));
                    fields.push(k);
                }
            }
            return Err(OpError::new("E.VALIDATION.OPTION_CONFLICT", "给了显式频点 w，又给了 n 或 whole：频点只能用一种方式指定。", "用 w 时删去 n、whole。").path("/w").detail("conflicting_fields", json!(fields)).remedy(modify_input("drop_grid", "删除 n、whole，只用 w", "high", false, json!(patch))));
        }
        let lim = self.meta.manifest["limits"]["max_points"].as_u64().unwrap() as usize;
        let (w, grid) = if explicit {
            let wv: Vec<f64> = args["w"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
            if wv.len() > lim {
                return Err(OpError::new("E.RESOURCE.OUTPUT_TOO_LARGE", format!("{} 个频点超过上限 {lim}。", wv.len()), "分段计算。").path("/w"));
            }
            let w: Vec<f64> = match fs { Some(f) => wv.iter().map(|v| 2.0 * std::f64::consts::PI * v / f).collect(), None => wv };
            (w, json!({"explicit": true}))
        } else {
            let n = args.get("n").and_then(|v| v.as_u64()).unwrap_or(512) as usize;
            if n > lim {
                return Err(OpError::new("E.RESOURCE.OUTPUT_TOO_LARGE", format!("n = {n} 超过上限 {lim}。"), "减少频点数。").path("/n").remedy(modify_input("cap_n", "改用上限点数", "high", false, json!([{"op": "replace", "path": "/n", "value": lim}]))));
            }
            let whole = args.get("whole").and_then(|v| v.as_bool()).unwrap_or(false);
            let span = if whole { 2.0 * std::f64::consts::PI } else { std::f64::consts::PI };
            ((0..n).map(|k| span * k as f64 / n as f64).collect(), json!({"n": n, "whole": whole}))
        };
        let f = fs.map(|f| w.iter().map(|v| v * f / (2.0 * std::f64::consts::PI)).collect());
        Ok((InFz { form, w, f, grid }, Vec::new()))
    }
    fn execute(&self, i: InFz, ctx: &ExecCtx) -> Result<Output, OpError> {
        let k = i.w.len();
        let mut h = Vec::with_capacity(k);
        let mut bound = Vec::with_capacity(k);
        let mut bnum = Vec::with_capacity(k);
        let mut bden = Vec::with_capacity(k);
        for (idx, &w) in i.w.iter().enumerate() {
            let z = s_of(w, 1.0);
            let pt = match &i.form {
                Form::Ba(b, a) => {
                    let m = b.len().max(a.len());
                    let bp: Vec<f64> = (0..m).map(|t| b.get(t).copied().unwrap_or(0.0)).collect();
                    let ap: Vec<f64> = (0..m).map(|t| a.get(t).copied().unwrap_or(0.0)).collect();
                    point(&bp, &ap, z)
                }
                Form::Sos(s) => s.iter().try_fold((C64::new(1.0, 0.0), 0.0, 0.0), |(v, en, ed), sec| point(&sec[..3], &sec[3..], z).map(|(hv, hn, hd)| (v * hv, en + hn, ed + hd))),
            };
            match pt {
                Some((hv, en, ed)) => {
                    h.push(hv);
                    bound.push(en + ed);
                    bnum.push(en);
                    bden.push(ed);
                }
                None => {
                    return Err(OpError::new("E.NUMERICAL.POLE_ON_GRID", format!("频点 ω = {w}（rad/sample）落在单位圆上的极点上（或与它在数值上不可区分）：响应没有有限值。"), "去掉或微移这个频点（用显式 w，或换一个 n）；单位圆上的极点说明滤波器临界稳定。").path(&if i.grid["explicit"] == true { format!("/w/{idx}") } else { "/n".to_string() }).detail("w", num(w)).detail("index", json!(idx)));
                }
            }
            if idx % 4096 == 0 {
                ctx.check()?;
            }
        }
        let mut mag = vec![0.0; k];
        let mut ph = vec![0.0; k];
        let zeros = mag_phase(&h, true, 0.0, &mut mag, &mut ph);
        let ph: Vec<f64> = ph.iter().map(|d| d.to_radians()).collect();
        let mut warnings = Vec::new();
        let worst = bound.iter().cloned().fold(0.0f64, f64::max);
        let (pi_, pw) = bden.iter().enumerate().fold((0, 0.0f64), |b, (j, v)| if *v > b.1 { (j, *v) } else { b });
        if pw > 1e-6 {
            warnings.push(Warning::new("W.NUMERICAL.NEAR_POLE", format!("ω = {:.6} 处分母的相对误差界 {pw:.2e} > 1e-6：频点离单位圆附近的极点太近，幅度与相位只有约 {:.0} 位有效数字。", i.w[pi_], (-pw.log10()).max(0.0))).path("/").details(json!({"w": num(i.w[pi_]), "relative_error_bound": num(pw)})));
        }
        // numerically on a zero (FZ-4): e^{jω} is not exact (sin π = 1.2e-16), so a unit-circle zero gives a tiny
        // non-zero h. The threshold is the pole criterion's 1/2, not 1e-6: near a zero h is tiny, and a relative error
        // of 2e-5 at −180 dB (butter(4) on the default grid next to π) is 2e-4 dB — not worth a warning
        let near_zero: Vec<usize> = (0..k).filter(|&j| bnum[j] >= 0.5 || h[j].norm() == 0.0).collect();
        if !near_zero.is_empty() {
            let j = near_zero[0];
            warnings.push(Warning::new("W.NUMERICAL.ZERO_ON_GRID", format!("{} 个频点落在单位圆上的零点上或其附近（第一个 ω = {:.6}）：那里 |h| 只有绝对精度（≈ 舍入量级），幅度（dB）与相位不可靠；恰为 0 时幅度记 -Inf dB、相位记 NaN。", near_zero.len(), i.w[j], )).path("/").details(json!({"count": near_zero.len(), "first_w": num(i.w[j]), "numerator_relative_error_bound": num(bnum[j])})));
        }
        let finite = h.iter().all(|v| v.re.is_finite() && v.im.is_finite()) && zeros == 0;
        let _ = zeros;
        let result = json!({
            "h": {"dtype": "c128", "shape": [k], "data": h.iter().map(|v| json!([num(v.re), num(v.im)])).collect::<Vec<_>>()},
            "w": {"dtype": "f64", "shape": [k], "data": row(&i.w)},
            "f": i.f.as_ref().map(|f| json!({"dtype": "f64", "shape": [k], "data": row(f)})).unwrap_or(Value::Null),
            "magnitude_db": {"dtype": "f64", "shape": [k], "data": row(&mag)},
            "phase": {"dtype": "f64", "shape": [k], "data": row(&ph)},
            "grid": i.grid,
            "error_bound": {"dtype": "f64", "shape": [k], "data": row(&bound)},
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"applicable": false},
            "error_estimate": {"h_rel_max": num(worst), "numerator_rel_max": num(bnum.iter().cloned().fold(0.0, f64::max)), "denominator_rel_max": num(pw), "basis": "Horner 的一阶误差界 γ(2m)·Σ|c_i||z|^i/|P(z)|，分子与分母分别计算后相加；sos 各节相加（先验界，同 control.lti.bode 的 tf 路径）"},
            "checks": {"all_finite": finite},
            "accuracy_grade": "A",
            "credentials": Value::Null,
            "derived": {"phase_unit": "rad", "phase_unwrap": "同 bode BD-6：相邻点之差折到 (−π, π]，NaN 点不更新参考", "evaluation": "Horner（不用 FFT）"}
        });
        Ok(Output { result, trust, warnings })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;
    #[test]
    fn filtfilt_moving_average_constant() {
        // a constant signal passes a DC-gain-1 filter unchanged (steady-state initial conditions, no edge transient)
        let x = json!({"dtype": "f64", "shape": [20], "data": vec![3.0; 20]});
        let e = Filtfilt::new().call(&json!({"x": x, "b": [0.25, 0.5, 0.25], "a": [1.0]}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        for v in e["result"]["y"]["data"].as_array().unwrap() {
            assert!((v.as_f64().unwrap() - 3.0).abs() < 1e-14, "{v}");
        }
        assert_eq!(e["result"]["pad_length"], 6);
        let short = json!({"dtype": "f64", "shape": [6], "data": vec![1.0; 6]});
        assert_eq!(Filtfilt::new().call(&json!({"x": short, "b": [0.25, 0.5, 0.25], "a": [1.0]}), &HostCtx::default())["error"]["code"], "E.VALIDATION.SHAPE");
        let x = json!({"dtype": "f64", "shape": [10], "data": vec![1.0; 10]});
        assert_eq!(Filtfilt::new().call(&json!({"x": x, "b": [1.0], "a": [1.0, -1.0]}), &HostCtx::default())["error"]["code"], "E.DOMAIN.NO_STEADY_STATE");
    }
    #[test]
    fn freqz_grid_and_values() {
        let e = Freqz::new().call(&json!({"b": [0.5, 0.5], "n": 4}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        let h = &e["result"]["h"]["data"];
        assert_eq!(h[0], json!([1.0, 0.0]));
        let w2 = e["result"]["w"]["data"][2].as_f64().unwrap();
        assert_eq!(w2, std::f64::consts::PI / 2.0);
        // zero at z = −1 hit by the whole grid
        // zero at z = −1 hit by the whole grid: e^{jπ} is not exactly −1, h ≈ 1.2e-16, flagged as on a zero
        let e = Freqz::new().call(&json!({"b": [1.0, 1.0], "n": 4, "whole": true}), &HostCtx::default());
        let codes: Vec<&str> = e["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap()).collect();
        assert_eq!(codes, vec!["W.NUMERICAL.ZERO_ON_GRID"], "{e}");
        let e = Freqz::new().call(&json!({"b": [1.0], "a": [1.0, -1.0]}), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.NUMERICAL.POLE_ON_GRID");
    }
}
