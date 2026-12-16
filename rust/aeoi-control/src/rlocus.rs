//! control.analysis.rlocus — SISO root locus (spec 10.93, v0.4.65).
//!
//! Closed-loop poles are the roots of `den(s) + k·num(s)` (or `den(z) + k·num(z)` for a
//! discrete system), for nonnegative gains k. The default gain grid is deterministic and
//! adapted to the system's coefficient scale; a caller-supplied k is used verbatim. Roots are
//! returned as a c128 [n, m] matrix (one column per gain), sorted by (real, imag) in each
//! column. No breakaway / asymptote analysis is done (author's decision, 2026-12-16).
use crate::{check_states, mimo_err};
use aeoi_core::error::{modify_input, OpError, Warning};
use aeoi_core::lti::{parse_lti, Lti, C64};
use aeoi_core::matrix::dense_real_nd;
use aeoi_core::poly::{roots, strip};
use aeoi_core::sysalg::{ss2tf, zpk2tf};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Rlocus, "control.analysis.rlocus");

const DEFAULT_GAINS: usize = 200;
const MIN_TOL: f64 = 1e-8;

pub struct RlocusInput {
    sys: Lti,
    k: Option<Vec<f64>>,
}

fn coeffs_of(sys: &Lti) -> Result<(Vec<f64>, Vec<f64>), OpError> {
    match sys {
        Lti::Ss { .. } => {
            let s = sys.to_ss();
            let (num, den) = ss2tf(&s);
            Ok((strip(&num[0][0]), strip(&den)))
        }
        Lti::Tf { num, den, .. } => Ok((strip(&num[0][0]), strip(&den[0][0]))),
        Lti::Zpk { z, p, k, .. } => {
            let (n, d) = zpk2tf(z, p, *k);
            Ok((strip(&n), strip(&d)))
        }
    }
}

fn gain_scale(num: &[f64], den: &[f64]) -> f64 {
    let sn: f64 = num.iter().map(|x| x.abs()).sum();
    if sn == 0.0 {
        return 1.0;
    }
    let sd: f64 = den.iter().map(|x| x.abs()).sum();
    let k = sd / sn;
    if k.is_finite() && k > 0.0 { k } else { 1.0 }
}

fn default_gains(kappa: f64) -> Vec<f64> {
    let mut g = Vec::with_capacity(DEFAULT_GAINS + 1);
    g.push(0.0);
    for j in 0..DEFAULT_GAINS {
        let t = -3.0 + 6.0 * j as f64 / (DEFAULT_GAINS - 1) as f64;
        g.push(kappa * 10f64.powf(t));
    }
    g
}

fn cmp_root(a: &C64, b: &C64) -> std::cmp::Ordering {
    a.re.partial_cmp(&b.re).unwrap_or(std::cmp::Ordering::Equal)
        .then_with(|| a.im.partial_cmp(&b.im).unwrap_or(std::cmp::Ordering::Equal))
}

fn eval_residual(p: &[f64], r: C64) -> f64 {
    let mut val = C64::new(0.0, 0.0);
    for &c in p {
        val = val * r + C64::new(c, 0.0);
    }
    let mut sc = 0.0f64;
    let ar = r.norm();
    for &c in p {
        sc = sc * ar + c.abs();
    }
    if sc == 0.0 { 0.0 } else { val.norm() / sc }
}

impl Operator for Rlocus {
    type Input = RlocusInput;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(RlocusInput, Vec<Warning>), OpError> {
        let mut w = Vec::new();
        let sys = parse_lti(&args["system"], "/system", host, &mut w, self.meta.max_dense("/system/A"))?;
        let (ny, nu) = sys.dims();
        if ny * nu != 1 {
            return Err(mimo_err("/system", "rlocus（SISO）", ny, nu));
        }
        check_states(&self.meta, sys.to_ss().a.nrows(), "/system")?;
        let max_gains = self.meta.manifest["limits"]["max_gains"].as_u64().unwrap_or(5000) as usize;
        let k = match args.get("k") {
            None | Some(Value::Null) => None,
            Some(v) => {
                let a = v.as_array().ok_or_else(|| OpError::new("E.VALIDATION.SCHEMA", "k 必须是数值数组。", "给出非负增益向量，或省略以使用默认网格。").path("/k"))?;
                if a.is_empty() {
                    return Err(OpError::new("E.VALIDATION.SHAPE", "k 是空数组。", "至少给一个增益，或省略 k 使用默认网格。").path("/k"));
                }
                if a.len() > max_gains {
                    return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("k 有 {} 个增益，上限 {max_gains}。", a.len()), "减少增益点数，或分段计算。").path("/k"));
                }
                let mut out = Vec::with_capacity(a.len());
                for (i, x) in a.iter().enumerate() {
                    let v = x.as_f64().ok_or_else(|| OpError::new("E.VALIDATION.DTYPE", "k 的元素必须是实数。", "给出非负实数增益。").path(&format!("/k/{i}")))?;
                    if !v.is_finite() {
                        return Err(OpError::new("E.VALIDATION.NON_FINITE", format!("k[{i}] 不是有限数。"), "增益必须有限；k → ∞ 用默认网格或更大的有限 k 近似。").path(&format!("/k/{i}")));
                    }
                    if v < 0.0 {
                        return Err(OpError::new("E.VALIDATION.RANGE", format!("k[{i}] = {v} < 0；rlocus 只计算非负反馈增益。"), "负增益对应互补根轨迹（1 − k·G = 0），本版本不计算；给出 k ≥ 0。").path(&format!("/k/{i}"))
                            .remedy(modify_input("abs_k", "把 k 改成正数", "medium", true, json!([{"op": "replace", "path": &format!("/k/{i}"), "value": v.abs()}]))));
                    }
                    out.push(v);
                }
                Some(out)
            }
        };
        Ok((RlocusInput { sys, k }, w))
    }
    fn estimate(&self, inp: &RlocusInput) -> Option<Value> {
        let (_num, den) = coeffs_of(&inp.sys).ok()?;
        let n = den.len().saturating_sub(1);
        let m = inp.k.as_ref().map(|v| v.len()).unwrap_or(DEFAULT_GAINS + 1);
        Some(json!({"closed_loop_poles": n, "gains": m, "flops_estimate": (n as f64).powi(3) * m as f64}))
    }
    fn execute(&self, inp: RlocusInput, ctx: &ExecCtx) -> Result<Output, OpError> {
        let (numv, denv) = coeffs_of(&inp.sys)?;
        let n = denv.len().saturating_sub(1);
        let kappa = gain_scale(&numv, &denv);
        let default = inp.k.is_none();
        let gains = inp.k.unwrap_or_else(|| default_gains(kappa));
        let m = gains.len();
        let mut num_pad = vec![0.0; n + 1];
        if numv.len() <= n + 1 {
            let off = n + 1 - numv.len();
            for (i, &v) in numv.iter().enumerate() {
                num_pad[off + i] = v;
            }
        } else {
            return Err(OpError::new("E.INTERNAL.PANIC", "rlocus 的分子次数高于分母（proper 检查未生效）。", "报告实现缺陷。").path("/system"));
        }
        let mut cols: Vec<Vec<C64>> = Vec::with_capacity(m);
        let mut max_res = 0.0f64;
        for (j, &k) in gains.iter().enumerate() {
            ctx.check()?;
            let lead = denv[0] + k * num_pad[0];
            if lead == 0.0 {
                return Err(OpError::new("E.VALIDATION.RANGE", format!("k[{j}] = {k} 使 1 + k·D = 0：闭环特征多项式降次，有一个极点位于无穷远；本算子的 roots 只返回有限极点。"), "去掉这个 k，或改用状态空间 / 直接分析该增益下的闭环。").path(&format!("/k/{j}")).detail("k", json!(num(k))));
            }
            let p: Vec<f64> = (0..=n).map(|i| denv[i] + k * num_pad[i]).collect();
            let mut r = roots(&p);
            if r.len() != n {
                return Err(OpError::new("E.NUMERICAL.NO_CONVERGENCE", format!("k[{j}] = {k}：特征多项式次数 {n}，但求根返回 {} 个根。", r.len()), "检查是否接近极点无穷远（1 + k·D ≈ 0）；可换一个 k。").path("/k").detail("gain_index", json!(j)));
            }
            r.sort_by(cmp_root);
            for &z in &r {
                if !z.re.is_finite() || !z.im.is_finite() {
                    return Err(OpError::new("E.NUMERICAL.OVERFLOW", format!("k[{j}] = {k} 的闭环根不是有限数。"), "降低最大增益或先缩放系统。").path("/k").detail("gain_index", json!(j)));
                }
                max_res = max_res.max(eval_residual(&p, z));
            }
            cols.push(r);
        }
        let mut roots_data = Vec::with_capacity(n * m);
        for i in 0..n {
            for j in 0..m {
                let r = cols[j][i];
                roots_data.push(json!([num(r.re), num(r.im)]));
            }
        }
        let mut warnings = Vec::new();
        if max_res > MIN_TOL {
            warnings.push(Warning::new("W.NUMERICAL.ILL_CONDITIONED", format!("特征多项式求根的最大相对残差 {max_res:.2e} 超过 {MIN_TOL:.0e}：闭环极点可能对系数 / 增益扰动敏感（共振或重根附近）。"), ).path("/roots"));
        }
        let all_finite = gains.iter().all(|x| x.is_finite()) && roots_data.iter().all(|z| {
            z[0].as_f64().map(|x| x.is_finite()).unwrap_or(false) && z[1].as_f64().map(|x| x.is_finite()).unwrap_or(false)
        });
        let shape_ok = cols.len() == m && cols.iter().all(|c| c.len() == n);
        let result = json!({
            "gains": dense_real_nd(&[m], &gains),
            "roots": {"dtype": "c128", "shape": [n, m], "data": roots_data},
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"max_relative_characteristic": num(max_res), "threshold": num(MIN_TOL),
                "definition": "逐个 k、逐个根 r 取 |p(r)| / Σ|p_i|·|r|^{n−i} 的最大值，p = den + k·num；由 poly::roots 的 Newton 精修与包含半径内核求得"},
            "condition": {"closed_loop_poles": n, "gains": m, "default_gains": default, "k_scale": num(kappa), "gain_min": num(gains.first().copied().unwrap_or(0.0)), "gain_max": num(gains.last().copied().unwrap_or(0.0)),
                "definition": "n = den 次数；k_scale = ‖den‖₁ / max(‖num‖₁, tiny)，G = 0 时取 1；用户给的 k 按原顺序使用"},
            "error_estimate": {"basis": "闭环极点 = den + k·num 的根（kernels::poly：平衡友矩阵 Schur + Newton）；Δp 对根的放大由根的条件数决定，残差为后验旁证"},
            "checks": {"all_finite": all_finite, "shape_consistent": shape_ok, "residual_small": max_res <= MIN_TOL},
            "accuracy_grade": "B",
            "credentials": Value::Null
        });
        Ok(Output { result, trust, warnings })
    }
}
