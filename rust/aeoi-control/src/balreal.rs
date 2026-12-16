//! control.lti.balreal — balanced realization of the stable portion (spec 10.90).
//!
//! Stable and unstable modes are split with ordered complex Schur plus real invariant-subspace bases
//! (kernels::schur::stable_unstable_split); the stable block is balanced with the square-root method
//! (Lyapunov Gramians, Cholesky factors, SVD). Unstable / boundary modes are left unbalanced and get
//! g = Inf; the full-order TL / TR remain exact inverses.
use crate::check_states;
use crate::ctrb_obsv::minimal;
use crate::riccati_pipeline::{RES_FAIL, RES_OK};
use aeoi_core::error::{ask_user, OpError, Warning};
use aeoi_core::kernels::nalg::{cholesky, inverse, svd_thin};
use aeoi_core::kernels::schur::stable_unstable_split;
use aeoi_core::linalg::symmetrize;
use aeoi_core::lti::{parse_lti, Lti, SsData};
use aeoi_core::matrix::{dense_real, dense_real_nd};
use aeoi_core::sysalg::{lti_json, lyap_refined, lyap_residual, LyapKind};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use nalgebra::DMatrix;
use serde_json::{json, Value};

operator_struct!(Balreal, "control.lti.balreal");

const BAL_TOL: f64 = 1e-8;
const REFINE_TRIGGER_REL: f64 = 1e-12;
const MAX_REFINE_STEPS: usize = 4;

pub struct BalrealInput {
    pub ss: SsData,
    pub discrete: bool,
}

struct BalanceOut {
    t: DMatrix<f64>,
    ti: DMatrix<f64>,
    g: Vec<f64>,
    wc: DMatrix<f64>,
    wo: DMatrix<f64>,
    lyap_c_rel: f64,
    lyap_o_rel: f64,
}

fn lyap_error(sep: f64, discrete: bool, which: &str) -> OpError {
    if sep.is_nan() {
        return OpError::new(
            "E.NUMERICAL.NO_CONVERGENCE",
            format!("稳定部分（{which}）的 Lyapunov 方程：Schur 分解未在迭代预算内收敛。"),
            "检查 A 的数值尺度（极大 / 极小元素）；可先做平衡或缩放后重试。",
        )
        .path("/system/A")
        .remedy(ask_user("ask", "向用户确认系统矩阵 A 的数值是否合理"));
    }
    OpError::new(
        "E.DOMAIN.LYAP_SINGULAR",
        if discrete {
            format!("稳定部分（{which}）的离散 Lyapunov 方程数值奇异（分离度 {sep:.2e}）：特征值对 λ_i·λ̄_j 太接近 1。")
        } else {
            format!("稳定部分（{which}）的连续 Lyapunov 方程数值奇异（分离度 {sep:.2e}）：特征值对 λ_i + λ̄_j 太接近 0。")
        },
        "稳定部分本应严格稳定；请检查 A 是否接近稳定边界，或先做状态尺度归一化。",
    )
    .retryable(false)
    .path("/system/A")
    .detail("separation_min", json!(sep))
    .remedy(ask_user("ask", "向用户确认系统 A 及连续 / 离散类型是否正确"))
}

fn nonminimal_g_error(g_min: f64, g_max: f64, ns: usize) -> OpError {
    OpError::new(
        "E.DOMAIN.NONMINIMAL_REALIZATION",
        format!(
            "稳定部分的 Hankel 奇异值相对过小（g_min = {g_min:.3e}, g_max = {g_max:.3e}, 比 {:.1e}），实现按数值判据不是最小实现（n_stable = {ns}）。",
            g_min / g_max.max(f64::MIN_POSITIVE)
        ),
        "先化为最小实现（例如 control.lti.minreal），或提供最小状态空间实现后重试。",
    )
    .retryable(true)
    .path("/system")
    .detail("g_min", json!(g_min))
    .detail("g_max", json!(g_max))
    .detail("stable_dim", json!(ns))
    .remedy(ask_user("ask", "向用户确认是否先做最小实现；非最小实现不属于 balreal 的定义域"))
}

fn balance_stable(a: &DMatrix<f64>, b: &DMatrix<f64>, c: &DMatrix<f64>, discrete: bool) -> Result<BalanceOut, OpError> {
    let ns = a.nrows();
    let kind = if discrete { LyapKind::Discrete } else { LyapKind::Continuous };
    let qc = b * b.transpose();
    let qo = c.transpose() * c;
    let sc = lyap_refined(a, &qc, kind, REFINE_TRIGGER_REL, MAX_REFINE_STEPS).map_err(|sep| lyap_error(sep, discrete, "可控 Gramian"))?;
    let so = lyap_refined(&a.transpose(), &qo, kind, REFINE_TRIGGER_REL, MAX_REFINE_STEPS).map_err(|sep| lyap_error(sep, discrete, "可观 Gramian"))?;
    let wc = symmetrize(&sc.x);
    let wo = symmetrize(&so.x);
    let (rc_res, rc_scale) = lyap_residual(a, &qc, &wc, kind);
    let (ro_res, ro_scale) = lyap_residual(&a.transpose(), &qo, &wo, kind);
    let lyap_c_rel = rc_res / rc_scale.max(f64::MIN_POSITIVE);
    let lyap_o_rel = ro_res / ro_scale.max(f64::MIN_POSITIVE);
    for (rel, which) in [(lyap_c_rel, "可控"), (lyap_o_rel, "可观")] {
        if !(rel <= RES_FAIL) {
            return Err(OpError::new(
                "E.NUMERICAL.NO_CONVERGENCE",
                format!("稳定部分{which} Gramian 不满足 Lyapunov 方程（相对残差 {rel:.2e} > {RES_FAIL:.0e}）。"),
                "检查系统数值尺度；可先做状态尺度归一化后重试。",
            )
            .path("/system/A")
            .detail("rel", json!(rel)));
        }
    }
    let rc = cholesky(&wc).ok_or_else(|| {
        OpError::new("E.NUMERICAL.SINGULAR", "稳定部分可控 Gramian 的 Cholesky 分解失败（不是正定矩阵）；实现可能数值上非最小或病态。", "先化为最小实现，或对状态做尺度归一化。").retryable(true).path("/system/A")
    })?;
    let ro = cholesky(&wo).ok_or_else(|| {
        OpError::new("E.NUMERICAL.SINGULAR", "稳定部分可观 Gramian 的 Cholesky 分解失败（不是正定矩阵）；实现可能数值上非最小或病态。", "先化为最小实现，或对状态做尺度归一化。").retryable(true).path("/system/A")
    })?;
    let rc_inv = inverse(&rc).ok_or_else(|| OpError::new("E.NUMERICAL.SINGULAR", "可控 Gramian 的 Cholesky 因子不可逆。", "先化为最小实现，或对状态做尺度归一化。").retryable(true).path("/system/A"))?;
    let (g, u, _v) = svd_thin(&(rc.transpose() * &ro)).ok_or_else(|| OpError::new("E.NUMERICAL.NO_CONVERGENCE", "平衡变换所需的 SVD 未在迭代预算内收敛。", "检查系统数值尺度；可先做状态尺度归一化。").path("/system/A"))?;
    if g.len() != ns || g.iter().any(|x| !x.is_finite()) {
        return Err(OpError::new("E.NUMERICAL.NO_CONVERGENCE", "平衡变换的奇异值计算失败或含非有限值。", "检查系统数值尺度；可先做状态尺度归一化。").path("/system/A"));
    }
    let g_max = g[0];
    if !(g_max > 0.0) {
        return Err(nonminimal_g_error(0.0, g_max, ns));
    }
    let g_min = g[ns - 1];
    // Same scale-aware nonminimality threshold as the rank test: n·u·g_max.
    if g_min <= (ns.max(1) as f64) * crate::U * g_max {
        return Err(nonminimal_g_error(g_min, g_max, ns));
    }
    let d = DMatrix::from_fn(ns, ns, |i, j| if i == j { g[i].sqrt() } else { 0.0 });
    let d_inv = DMatrix::from_fn(ns, ns, |i, j| if i == j { 1.0 / g[i].sqrt() } else { 0.0 });
    let t = &d * u.transpose() * &rc_inv;
    let ti = &rc * &u * &d_inv;
    Ok(BalanceOut { t, ti, g, wc: wc.clone(), wo: wo.clone(), lyap_c_rel, lyap_o_rel })
}

fn all_finite(m: &DMatrix<f64>) -> bool {
    m.iter().all(|x| x.is_finite())
}

impl Operator for Balreal {
    type Input = BalrealInput;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(BalrealInput, Vec<Warning>), OpError> {
        let mut w = Vec::new();
        let sys = parse_lti(&args["system"], "/system", host, &mut w, self.meta.max_dense("/system/A"))?;
        let ss = sys.to_ss();
        check_states(&self.meta, ss.a.nrows(), "/system")?;
        if !matches!(sys, Lti::Ss { .. }) {
            w.push(Warning::new("W.DOMAIN.REALIZATION_DEPENDENT", format!("输入为 {}，已按可控标准型实现（MIMO 为逐元素可控标准型块对角）；TL/TR 是相对于该实现的变换。", sys.kind())).path("/system"));
        }
        let discrete = ss.ts > 0.0;
        Ok((BalrealInput { ss, discrete }, w))
    }
    fn estimate(&self, i: &BalrealInput) -> Option<Value> {
        let n = i.ss.a.nrows();
        Some(json!({"states": n, "flops_estimate": 60 * n.pow(3)}))
    }
    fn execute(&self, inp: BalrealInput, _ctx: &ExecCtx) -> Result<Output, OpError> {
        let BalrealInput { ss, discrete } = inp;
        let n = ss.a.nrows();
        if n > 0 && !minimal(&ss.a, &ss.b, &ss.c) {
            return Err(OpError::new(
                "E.DOMAIN.NONMINIMAL_REALIZATION",
                "状态空间实现不是最小实现：可控性矩阵或可观性矩阵在 SVD 数值秩下不满秩。",
                "先化为最小实现（例如 control.lti.minreal），或提供最小状态空间实现后重试。",
            )
            .retryable(true)
            .path("/system")
            .remedy(ask_user("ask", "向用户确认是否先做最小实现；非最小实现不属于 balreal 的定义域")));
        }
        let mut warnings = Vec::new();
        let mut t_full = DMatrix::identity(n, n);
        let mut ti_full = DMatrix::identity(n, n);
        let mut g = vec![f64::INFINITY; n];
        let mut bo: Option<BalanceOut> = None;
        let mut a_b = ss.a.clone();
        let mut b_b = ss.b.clone();
        let mut c_b = ss.c.clone();
        let mut stable_dim = 0usize;

        if n > 0 {
            let split = stable_unstable_split(&ss.a, discrete).ok_or_else(|| {
                OpError::new(
                    "E.NUMERICAL.NO_CONVERGENCE",
                    "稳定 / 不稳定不变子空间的分离失败（Schur 重排或实基正交化未达到精度要求）。",
                    "检查 A 的数值尺度；稳定边界附近的模态会放大这种失败。",
                )
                .path("/system/A")
            })?;
            stable_dim = split.stable_dim;
            if stable_dim == n {
                // All modes stable: no separation reordering is needed.
                let b = balance_stable(&ss.a, &ss.b, &ss.c, discrete)?;
                a_b = &b.t * &ss.a * &b.ti;
                b_b = &b.t * &ss.b;
                c_b = &ss.c * &b.ti;
                t_full = b.t.clone();
                ti_full = b.ti.clone();
                g = b.g.clone();
                bo = Some(b);
            } else if stable_dim == 0 {
                // All modes unstable: identity transformation, g all Inf, nothing to balance.
                a_b = ss.a.clone();
                b_b = ss.b.clone();
                c_b = ss.c.clone();
            } else {
                let ns = stable_dim;
                let nu = n - ns;
                let tc = &split.t_sep;
                let sep = tc * &ss.a * tc.transpose();
                let b_sep = tc * &ss.b;
                let c_sep = &ss.c * tc.transpose();
                let a_s = sep.view((0, 0), (ns, ns)).into_owned();
                let b_s = b_sep.rows(0, ns).into_owned();
                let c_s = c_sep.columns(0, ns).into_owned();
                let b = balance_stable(&a_s, &b_s, &c_s, discrete)?;
                let mut blk = DMatrix::identity(n, n);
                let mut blk_i = DMatrix::identity(n, n);
                for i in 0..ns {
                    for j in 0..ns {
                        blk[(i, j)] = b.t[(i, j)];
                        blk_i[(i, j)] = b.ti[(i, j)];
                    }
                }
                t_full = &blk * tc;
                ti_full = tc.transpose() * &blk_i;
                a_b = &t_full * &ss.a * &ti_full;
                b_b = &t_full * &ss.b;
                c_b = &ss.c * &ti_full;
                let mut gs = b.g.clone();
                gs.extend(std::iter::repeat(f64::INFINITY).take(nu));
                g = gs;
                bo = Some(b);
            }
        }

        if stable_dim < n {
            warnings.push(Warning::new(
                "W.DOMAIN.UNSTABLE_SYSTEM",
                format!(
                    "系统有 {} 个不稳定或稳定边界模态；只平衡了 {} 个严格稳定模态，g 对应位置为 Inf，状态排在稳定块之后（不稳定模态未平衡）。",
                    n - stable_dim,
                    stable_dim
                ),
            ).path("/system/A"));
        }

        let identity = DMatrix::identity(n, n);
        let transform_err = if n == 0 { 0.0 } else { (&t_full * &ti_full - &identity).norm() };
        let transform_rel = transform_err / (t_full.norm() * ti_full.norm()).max(1.0);
        let mut cross: f64 = 0.0;
        if stable_dim > 0 && stable_dim < n {
            cross = cross.max(a_b.view((0, stable_dim), (stable_dim, n - stable_dim)).norm());
            cross = cross.max(a_b.view((stable_dim, 0), (n - stable_dim, stable_dim)).norm());
        }
        let cross_rel = cross / a_b.norm().max(1.0);
        let (bal_abs, bal_rel) = if let Some(b) = &bo {
            let dg = DMatrix::from_fn(b.g.len(), b.g.len(), |i, j| if i == j { b.g[i] } else { 0.0 });
            let wcb = &b.t * &b.wc * b.t.transpose();
            let wob = b.ti.transpose() * &b.wo * &b.ti;
            let e = (wcb - &dg).norm().max((wob - &dg).norm());
            (e, e / b.g[0].max(f64::MIN_POSITIVE))
        } else {
            (0.0, 0.0)
        };
        let finite = all_finite(&a_b) && all_finite(&b_b) && all_finite(&c_b) && all_finite(&ss.d) && all_finite(&t_full) && all_finite(&ti_full) && g.iter().all(|x| x.is_finite() || *x == f64::INFINITY);
        let balanced = stable_dim == 0 || bal_rel <= BAL_TOL;
        let block_diagonal = cross_rel <= BAL_TOL;
        let transform_invertible = transform_rel <= BAL_TOL;
        let (lyap_c_rel, lyap_o_rel) = bo.as_ref().map(|b| (b.lyap_c_rel, b.lyap_o_rel)).unwrap_or((0.0, 0.0));
        let (g_min, g_max) = bo.as_ref().map(|b| (b.g[b.g.len() - 1], b.g[0])).unwrap_or((f64::NAN, f64::NAN));

        let result = json!({
            "system": lti_json(&Lti::Ss { a: a_b, b: b_b, c: c_b, d: ss.d, ts: ss.ts }),
            "g": dense_real_nd(&[n], &g),
            "TL": dense_real(&t_full),
            "TR": dense_real(&ti_full),
        });
        let checks = json!({
            "balanced": balanced,
            "block_diagonal": block_diagonal,
            "transform_invertible": transform_invertible,
            "all_finite": finite,
        });
        let residual = json!({
            "gramian_balance": {"abs_fro": num(bal_abs), "rel": num(bal_rel), "threshold": BAL_TOL,
                "definition": "max(‖T Wc Tᵀ − diag(g)‖_F, ‖T⁻ᵀ Wo T⁻¹ − diag(g)‖_F) / g_max（只对稳定块；ns = 0 时为 0）"},
            "transform_identity": {"abs_fro": num(transform_err), "rel": num(transform_rel), "threshold": BAL_TOL,
                "definition": "‖TL·TR − I‖_F / max(‖TL‖_F·‖TR‖_F, 1)"},
            "block_coupling": {"abs_fro": num(cross), "rel": num(cross_rel), "threshold": BAL_TOL,
                "definition": "max(‖A_b[0:ns, ns:n]‖_F, ‖A_b[ns:n, 0:ns]‖_F) / max(‖A_b‖_F, 1)"},
            "lyap_controllability": {"rel": num(lyap_c_rel), "ok_threshold": RES_OK, "failure_threshold": RES_FAIL,
                "definition": "‖A_s Wc + Wc A_sᵀ + B_s B_sᵀ‖_F / (2‖A_s‖_F‖Wc‖_F + ‖B_s B_sᵀ‖_F)（离散同理）"},
            "lyap_observability": {"rel": num(lyap_o_rel), "ok_threshold": RES_OK, "failure_threshold": RES_FAIL,
                "definition": "‖A_sᵀ Wo + Wo A_s + C_sᵀ C_s‖_F / (2‖A_s‖_F‖Wo‖_F + ‖C_sᵀ C_s‖_F)（离散同理）"},
        });
        let condition = if stable_dim > 0 {
            json!({"g_min": num(g_min), "g_max": num(g_max), "g_ratio": num(g_min / g_max.max(f64::MIN_POSITIVE)),
                "definition": "稳定块的 Hankel 奇异值（降序）；g_min/g_max 反映数值非最小化的距离"})
        } else {
            json!({"applicable": false})
        };
        let error_estimate = if stable_dim > 0 {
            json!({"g_min": num(g_min), "g_max": num(g_max),
                "basis": "后验：Hankel 奇异值由 Lyapunov Gramian 与 SVD 得到；平衡 Gramian 的相对残差见 residual.gramian_balance。平衡实现本身不唯一（状态符号 / 重奇异值次序）。"})
        } else {
            json!({"applicable": false})
        };
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": residual,
            "condition": condition,
            "error_estimate": error_estimate,
            "checks": checks,
            "accuracy_grade": "B",
            "credentials": Value::Null,
        });
        Ok(Output { result, trust, warnings })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::HostCtx;
    use serde_json::json;

    fn call(req: Value) -> Value {
        let op = Balreal::new();
        let (inp, _w) = op.validate(&req, &HostCtx::default()).expect("validate");
        let out = op.execute(inp, &ExecCtx::new(5000)).expect("execute");
        json!({"result": out.result, "trust": out.trust, "warnings": out.warnings.iter().map(|w| w.code.clone()).collect::<Vec<_>>()})
    }

    #[test]
    fn stable_unstable_and_nonminimal() {
        let ss = |a: &[f64], b: &[f64], c: &[f64], n: usize, m: usize, p: usize| {
            let (a, b, c) = (DMatrix::from_row_slice(n, n, a), DMatrix::from_row_slice(n, m, b), DMatrix::from_row_slice(p, n, c));
            json!({"kind":"ss","A":dense_real(&a),"B":dense_real(&b),"C":dense_real(&c),"D":dense_real(&DMatrix::zeros(p, m)),"ts":0.0})
        };
        // stable 2x2 with full rank ctrb/obsv
        let out = call(json!({"system": ss(&[-2.0, 1.0, 0.0, -3.0], &[0.0, 1.0], &[1.0, 0.0], 2, 1, 1)}));
        assert_eq!(out["trust"]["checks"]["balanced"], true);
        assert_eq!(out["trust"]["checks"]["transform_invertible"], true);
        // mixed stable/unstable 2x2 (minimal), g has one finite and one Inf
        let out = call(json!({"system": ss(&[-2.0, 0.0, 0.0, 1.0], &[1.0, 1.0], &[1.0, 1.0], 2, 1, 1)}));
        assert_eq!(out["result"]["g"]["data"][1], "Inf");
        assert!(out["warnings"].as_array().unwrap().iter().any(|w| w == "W.DOMAIN.UNSTABLE_SYSTEM"));
        assert_eq!(out["trust"]["checks"]["block_diagonal"], true);
        // nonminimal: second state unreachable and unobservable
        let op = Balreal::new();
        let req = json!({"system": ss(&[-1.0, 0.0, 0.0, -2.0], &[1.0, 0.0], &[1.0, 0.0], 2, 1, 1)});
        let (inp, _w) = op.validate(&req, &HostCtx::default()).expect("validate");
        let err = op.execute(inp, &ExecCtx::new(5000)).err().expect("error");
        assert_eq!(err.code, "E.DOMAIN.NONMINIMAL_REALIZATION");
    }
}
