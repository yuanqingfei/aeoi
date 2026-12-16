//! control.lti.d2c — discrete → continuous (zoh / foh / tustin with optional prewarp) (spec 10.92).
//!
//! zoh/foh invert through the principal real matrix logarithm and the same `hold` F1/F2 block
//! exponential used by c2d; tustin uses the bilinear inverse with (A_d + I)⁻¹. Negative real or
//! zero discrete eigenvalues have no real finite zoh/foh inverse and are reported as a domain
//! error (tustin remains valid).
use crate::{check_states, mimo_err};
use aeoi_core::error::{ask_user, modify_input, OpError, Warning};
use aeoi_core::kernels::logm::{logm, MatfunError};
use aeoi_core::kernels::nalg::solve;
use aeoi_core::kernels::timeresp::hold;
use aeoi_core::linalg::{cond2, norm1};
use aeoi_core::lti::{eigenvalues, parse_lti, tf2ss_siso, Lti, SsData, C64};
use aeoi_core::sysalg::{convert, lti_json, ss2tf, tf_normalize};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use nalgebra::DMatrix;
use serde_json::{json, Value};
use std::f64::consts::PI;

operator_struct!(D2c, "control.lti.d2c");

pub struct D2cInput {
    pub sys: Lti,
    pub ts: f64,
    pub method: String,
    pub prewarp: Option<f64>,
    pub out_kind: String,
}

struct InvResult {
    ss: SsData,
    log_residual: Option<f64>,
    log_iterations: Option<u32>,
    log_exitflag: Option<u32>,
    cond_ad_plus_i: Option<f64>,
}

fn no_real_err(ts: f64, method: &str) -> OpError {
    OpError::new(
        "E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT",
        format!("离散矩阵 A_d 含零特征值或负实轴特征值：{method} 需要实数主对数 logm(A_d)/ts，这个离散系统没有有限的实连续等价（MATLAB 会引入共轭对 / 额外状态）。"),
        "改用 tustin（可保留负实轴 / 零特征值，除 A_d + I 奇异外），或修改离散模型。",
    )
    .retryable(true)
    .path("/system/A")
    .detail("method", json!(method))
    .detail("ts", json!(ts))
    .remedy(modify_input("use_tustin", "改用 tustin 反变换", "medium", true, json!([{"op": "replace", "path": "/method", "value": "tustin"}])))
}

fn inverse_ss(ss: &SsData, ts: f64, method: &str, tw: f64) -> Result<InvResult, OpError> {
    let n = ss.a.nrows();
    if n == 0 {
        return Ok(InvResult { ss: SsData { a: DMatrix::zeros(0, 0), b: DMatrix::zeros(0, ss.b.ncols()), c: DMatrix::zeros(ss.c.nrows(), 0), d: ss.d.clone(), ts: 0.0 }, log_residual: None, log_iterations: None, log_exitflag: None, cond_ad_plus_i: None });
    }
    let eye = DMatrix::identity(n, n);
    if method == "tustin" {
        let a_plus_i = &ss.a + &eye;
        let cond = cond2(&a_plus_i);
        if !cond.is_finite() || cond > 1e14 {
            return Err(OpError::new("E.NUMERICAL.SINGULAR", format!("tustin 反变换奇异：A_d + I 不可逆（A_d 有特征值 ≈ −1；κ = {cond:.2e}）。"), "A_d 有 −1 特征值时 tustin 逆没有有限结果；可改用 zoh/foh 或修改模型。").retryable(true).path("/system/A").detail("cond", json!(cond)));
        }
        let inv = solve(&a_plus_i, &eye).ok_or_else(|| OpError::new("E.NUMERICAL.SINGULAR", "tustin 反变换中 (A_d + I)⁻¹ 求解失败。", "检查系统尺度或改用 zoh/foh。").path("/system/A"))?;
        let s = 2.0 / tw;
        let a = (&ss.a - &eye) * &inv * s;
        let b = &inv * &ss.b * s;
        let c = &ss.c * &inv * 2.0;
        let d = &ss.d - &ss.c * &inv * &ss.b;
        return Ok(InvResult { ss: SsData { a, b, c, d, ts: 0.0 }, log_residual: None, log_iterations: None, log_exitflag: None, cond_ad_plus_i: Some(cond) });
    }
    let lr = logm(&ss.a).map_err(|e| match e {
        MatfunError::Convergence => OpError::new("E.NUMERICAL.NO_CONVERGENCE", "logm(A_d) 的 Schur / 逆缩放平方未收敛，无法求连续等价。", "检查 A_d 的数值尺度；可改用 tustin。").path("/system/A"),
        _ => no_real_err(ts, method),
    })?;
    if lr.non_principal || lr.complex_result {
        return Err(no_real_err(ts, method));
    }
    let ac = DMatrix::from_fn(n, n, |i, j| lr.l[(i, j)].re / ts);
    let (a, b, c, d) = if method == "foh" {
        let (phi, f1, f2_opt, _) = hold(&ac, &eye, ts, true);
        let f2 = f2_opt.ok_or_else(|| OpError::new("E.INTERNAL.PANIC", "foh 的 F2 块缺失。", "报告实现缺陷。").path("/system/A"))?;
        let m = &f1 - &f2 + &phi * &f2;
        let bc = solve(&m, &ss.b).ok_or_else(|| OpError::new("E.NUMERICAL.SINGULAR", "foh 反变换的 B_c 方程奇异（M = F1 − F2 + A_d·F2 不可逆）。", "检查系统尺度或改用 zoh / tustin。").path("/system/A"))?;
        let f2b = &f2 * &bc;
        let dc = &ss.d - &ss.c * &f2b;
        (ac, bc, ss.c.clone(), dc)
    } else {
        let (_, f1, _, _) = hold(&ac, &eye, ts, false);
        let bc = solve(&f1, &ss.b).ok_or_else(|| OpError::new("E.NUMERICAL.SINGULAR", "zoh 反变换的 B_c 方程奇异（∫₀ᵗˢ e^{A_c s} ds 不可逆）。", "检查系统尺度或改用 tustin。").path("/system/A"))?;
        (ac, bc, ss.c.clone(), ss.d.clone())
    };
    if !(lr.residual <= 1e-6) {
        return Err(OpError::new("E.NUMERICAL.NO_CONVERGENCE", format!("logm(A_d) 的逆残差 ‖expm(L) − A_d‖₁/‖A_d‖₁ = {:.2e} > 1e-6，不返回（E-11b）。", lr.residual), "检查 A_d 的数值尺度；可改用 tustin。").path("/system/A").detail("log_residual", json!(lr.residual)));
    }
    Ok(InvResult { ss: SsData { a, b, c, d, ts: 0.0 }, log_residual: Some(lr.residual), log_iterations: Some(lr.iterations), log_exitflag: Some(lr.exitflag), cond_ad_plus_i: None })
}

fn matched_err(a: &[C64], b: &[C64]) -> f64 {
    let mut used = vec![false; b.len()];
    let mut worst: f64 = 0.0;
    for x in a {
        let mut best = (usize::MAX, f64::INFINITY);
        for (j, y) in b.iter().enumerate() {
            if !used[j] && (x - y).norm() < best.1 {
                best = (j, (x - y).norm());
            }
        }
        if best.0 == usize::MAX {
            return f64::INFINITY;
        }
        used[best.0] = true;
        worst = worst.max(best.1 / b[best.0].norm().max(1.0));
    }
    worst
}

fn lti_finite(sys: &Lti) -> bool {
    match sys {
        Lti::Tf { num, den, .. } => num.iter().flatten().flatten().all(|x| x.is_finite()) && den.iter().flatten().flatten().all(|x| x.is_finite()),
        Lti::Zpk { z, p, k, .. } => z.iter().all(|c| c.re.is_finite() && c.im.is_finite()) && p.iter().all(|c| c.re.is_finite() && c.im.is_finite()) && k.is_finite(),
        Lti::Ss { a, b, c, d, .. } => a.iter().all(|x| x.is_finite()) && b.iter().all(|x| x.is_finite()) && c.iter().all(|x| x.is_finite()) && d.iter().all(|x| x.is_finite()),
    }
}

impl Operator for D2c {
    type Input = D2cInput;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(D2cInput, Vec<Warning>), OpError> {
        let mut w = Vec::new();
        let sys = parse_lti(&args["system"], "/system", host, &mut w, self.meta.max_dense("/system/A"))?;
        check_states(&self.meta, sys.to_ss().a.nrows(), "/system")?;
        let ts = sys.ts();
        if ts <= 0.0 {
            return Err(OpError::new("E.DOMAIN.NOT_DISCRETE", format!("system 是连续系统（ts = 0），d2c 只接受离散系统。"), "确认 system 的采样周期 ts（> 0），或改用 c2d。").retryable(true).path("/system/ts")
                .remedy(ask_user("ask", "向用户确认 system 的采样周期 ts 与离散模型")));
        }
        let method = args.get("method").and_then(|x| x.as_str()).unwrap_or("zoh").to_string();
        let prewarp = args.get("prewarp_frequency").and_then(|x| x.as_f64());
        if let Some(wp) = prewarp {
            if method != "tustin" {
                return Err(OpError::new("E.VALIDATION.OPTION_CONFLICT", format!("prewarp_frequency 只对 tustin 有意义，method = {method}。"), "删除 prewarp_frequency，或把 method 改为 tustin。").path("/prewarp_frequency")
                    .remedy(modify_input("drop_prewarp", "删除 prewarp_frequency", "high", false, json!([{"op": "remove", "path": "/prewarp_frequency"}])))
                    .remedy(modify_input("use_tustin", "method 改为 tustin", "medium", false, json!([{"op": "replace", "path": "/method", "value": "tustin"}]))));
            }
            if wp * ts >= PI {
                return Err(OpError::new("E.DOMAIN.ABOVE_NYQUIST", format!("预畸变频率 {wp} rad/s ≥ Nyquist 频率 π/ts = {:.6} rad/s。", PI / ts), "选择低于 π/ts 的预畸变频率（通常为关心的穿越 / 谐振频率）。").path("/prewarp_frequency"));
            }
        }
        let out_kind = match args.get("output_kind").and_then(|x| x.as_str()).unwrap_or("same") {
            "same" => sys.kind().to_string(),
            k => k.to_string(),
        };
        let (ny, nu) = sys.dims();
        if out_kind == "zpk" && ny * nu != 1 {
            return Err(mimo_err("/output_kind", "zpk 输出（v0.3）", ny, nu).remedy(modify_input("tf_out", "输出改为 tf", "high", false, json!([{"op": "replace", "path": "/output_kind", "value": "tf"}]))));
        }
        Ok((D2cInput { sys, ts, method, prewarp, out_kind }, w))
    }
    fn estimate(&self, i: &D2cInput) -> Option<Value> {
        let n = i.sys.to_ss().a.nrows();
        Some(json!({"states": n, "flops_estimate": 80 * n.pow(3)}))
    }
    fn execute(&self, inp: D2cInput, _ctx: &ExecCtx) -> Result<Output, OpError> {
        let mut warnings = Vec::new();
        let t = inp.ts;
        let tw = match inp.prewarp {
            Some(wp) => 2.0 * (wp * t / 2.0).tan() / wp,
            None => t,
        };
        let (ny, nu) = inp.sys.dims();
        let ss = inp.sys.to_ss();
        let inv = inverse_ss(&ss, t, &inp.method, tw)?;
        let pc = eigenvalues(&inv.ss.a);
        let mapped: Vec<C64> = pc.iter().map(|l| if inp.method == "tustin" { (C64::new(1.0, 0.0) + l * (tw / 2.0)) / (C64::new(1.0, 0.0) - l * (tw / 2.0)) } else { (l * t).exp() }).collect();
        let pd = eigenvalues(&ss.a);
        let pole_map_err = matched_err(&pd, &mapped);
        if inv.cond_ad_plus_i.map(|c| c > 1e8).unwrap_or(false) {
            warnings.push(Warning::new("W.NUMERICAL.ILL_CONDITIONED", format!("tustin 反变换的 κ(A_d + I) = {:.2e} 偏大，结果对 A_d 扰动敏感。", inv.cond_ad_plus_i.unwrap())).path("/system/A"));
        }
        if inv.log_exitflag == Some(1) {
            warnings.push(Warning::new("W.NUMERICAL.ILL_CONDITIONED", "logm 的逆缩放平方达到 100 次上限（exitflag = 1），连续等价可能不准确。").path("/system/A"));
        }
        let mimo_tf = matches!(inp.sys, Lti::Tf { .. }) && ny * nu > 1;
        let out = match inp.out_kind.as_str() {
            "ss" => {
                if mimo_tf {
                    warnings.push(Warning::new("W.DOMAIN.NONMINIMAL_REALIZATION", "MIMO tf 先按逐元素可控标准型块对角实现（非最小）再反变换；返回的是 ss。").path("/system"));
                }
                Lti::Ss { a: inv.ss.a.clone(), b: inv.ss.b.clone(), c: inv.ss.c.clone(), d: inv.ss.d.clone(), ts: 0.0 }
            }
            "tf" if mimo_tf => {
                let Lti::Tf { num, den, .. } = &inp.sys else { unreachable!() };
                let mut nn = vec![vec![Vec::new(); nu]; ny];
                let mut dd = vec![vec![Vec::new(); nu]; ny];
                for i in 0..ny {
                    for j in 0..nu {
                        let (a, b, c, dm) = tf2ss_siso(&num[i][j], &den[i][j]);
                        let e = inverse_ss(&SsData { a, b, c, d: dm, ts: t }, t, &inp.method, tw)?;
                        let (n1, d1) = ss2tf(&e.ss);
                        nn[i][j] = n1[0][0].clone();
                        dd[i][j] = d1;
                    }
                }
                Lti::Tf { num: nn, den: dd, ts: 0.0, siso: false }
            }
            k => {
                let s = Lti::Ss { a: inv.ss.a.clone(), b: inv.ss.b.clone(), c: inv.ss.c.clone(), d: inv.ss.d.clone(), ts: 0.0 };
                convert(&s, k)
                    .map_err(|_| OpError::new("E.DOMAIN.DEGENERATE_SYSTEM", "反变换后的系统传递函数恒为零或结构退化，无法写成 zpk。", "改用 output_kind = tf 或 ss。").path("/output_kind"))?
                    .0
            }
        };
        let mut out = out;
        tf_normalize(&mut out);
        let finite = lti_finite(&out) && pole_map_err.is_finite() && tw.is_finite() && tw > 0.0 && inv.ss.a.iter().all(|x| x.is_finite()) && inv.ss.b.iter().all(|x| x.is_finite()) && inv.ss.c.iter().all(|x| x.is_finite()) && inv.ss.d.iter().all(|x| x.is_finite());
        if !finite {
            return Err(OpError::new("E.NUMERICAL.OVERFLOW", "反变换后的矩阵 / 系数含非有限值，不返回。", "检查系统尺度与 ts；可先归一化状态后重试。").path("/system/A"));
        }
        let result = json!({"system": lti_json(&out), "method": inp.method, "effective_ts_for_formula": tw});
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {
                "pole_mapping_max_rel": num(pole_map_err),
                "log_inverse_residual": inv.log_residual.map(num).unwrap_or(Value::Null),
                "log_iterations": inv.log_iterations.map(|x| json!(x)).unwrap_or(Value::Null),
                "log_exitflag": inv.log_exitflag.map(|x| json!(x)).unwrap_or(Value::Null),
                "definition": if inp.method == "tustin" { "eig(A_d) 与 (1+λT_w/2)/(1−λT_w/2)（λ ∈ eig(A_c)）逐个最近匹配的最大相对差（以 max(1,|·|) 归一）" } else { "eig(A_d) 与 exp(λ·ts)（λ ∈ eig(A_c)）逐个最近匹配的最大相对差（以 max(1,|·|) 归一）；log_inverse_residual = ‖expm(L) − A_d‖₁/‖A_d‖₁" }
            },
            "condition": {"norm1_A_ts": num(norm1(&inv.ss.a) * t), "cond_Ad_plus_I": inv.cond_ad_plus_i.map(num).unwrap_or(Value::Null), "log_iterations": inv.log_iterations.map(|x| json!(x)).unwrap_or(Value::Null),
                          "realization": if matches!(inp.sys, Lti::Ss { .. }) { "given ss" } else { "controllable canonical form (scipy tf2ss convention)" }, "method": inp.method, "effective_ts_for_formula": num(tw)},
            "error_estimate": {"basis": "zoh/foh：logm（逆缩放平方，Higham 2011）+ expm（Padé-13）的舍入；tustin：κ(A_d+I) 与 LU；极点映射残差为后验旁证"},
            "checks": {"pole_mapping_consistent": pole_map_err <= 1e-8, "all_finite": finite},
            "accuracy_grade": "B",
            "credentials": Value::Null
        });
        Ok(Output { result, trust, warnings })
    }
}
