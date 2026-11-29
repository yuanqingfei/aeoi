//! control.math.care / control.math.dare — algebraic Riccati equations as equations (spec 10.47, 10.48).
//! Same solver pipelines as lqr / dlqr (`lqr::care_core`, `dlqr::dare_core`, which call the shared Riccati kernel,
//! spec 11.5 RI-1); differences: the cross term is called S (MATLAB icare/idare naming), the joint weight
//! [[Q,S],[Sᵀ,R]] may be indefinite (AR-2), and the result is named X, K, L.
use crate::dlqr::dare_core;
use crate::lqr::{care_core, parse_lq_with, LqrInput};
use aeoi_core::error::{ask_user, OpError, Warning};
use aeoi_core::{ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Map, Value};

operator_struct!(Care, "control.math.care");
operator_struct!(Dare, "control.math.dare");

pub struct AreInput {
    pub inner: LqrInput,
    pub weight_psd: bool,
}

/// Rename trust keys from the lqr/dlqr vocabulary (S = Riccati solution) to `to` (X for care/dare, P for kalman):
/// keys starting with "S_" and the key "cond_S". Values are kept; JSON strings are not touched.
pub(crate) fn rename_solution_keys(v: &Value, to: &str) -> Value {
    match v {
        Value::Object(m) => {
            let mut o = Map::new();
            for (k, x) in m {
                let nk = if let Some(rest) = k.strip_prefix("S_") { format!("{to}_{rest}") } else if k == "cond_S" { format!("cond_{to}") } else { k.clone() };
                o.insert(nk, rename_solution_keys(x, to));
            }
            Value::Object(o)
        }
        _ => v.clone(),
    }
}

/// Scaled residual above which a returned X is not a solution at all (AR-3); `residual_small` uses 1e-8.
const RES_FAIL: f64 = 1e-6;
const RES_OK: f64 = 1e-8;

/// Post-process the lqr/dlqr pipeline output into the care/dare result (AR-4, AR-5).
fn finish(out: Output, weight_psd: bool, disc: bool) -> Result<Output, OpError> {
    let Output { result, trust, warnings } = out;
    let mut trust = rename_solution_keys(&trust, "X");
    let key = if disc { "dare_rel_scaled" } else { "care_rel_scaled" };
    let scaled = trust["residual"][key].as_f64().unwrap_or(f64::INFINITY);
    if !(scaled <= RES_FAIL) {
        return Err(OpError::new("E.NUMERICAL.NO_CONVERGENCE", format!("求得的 X 不满足{}（缩放残差 {scaled:.2e} > {RES_FAIL:.0e}），不返回。", if disc { " DARE" } else { " CARE" }), "问题可能极度病态；尝试状态尺度归一化。")
            .detail("rel_scaled", json!(scaled)));
    }
    // AR-5: X ⪰ 0 is a theorem only for a PSD joint weight; otherwise the check is not applicable (null, na_allowed)
    if !weight_psd {
        trust["checks"]["X_psd"] = Value::Null;
    }
    trust["checks"]["residual_small"] = json!(scaled <= RES_OK);
    let def = if disc {
        "dare_rel = ‖AᵀXA − X − (AᵀXB+S)(R+BᵀXB)⁻¹(BᵀXA+Sᵀ) + Q‖_F / ‖X‖_F；dare_rel_scaled 分母为 ‖Q‖+‖X‖(1+‖A‖²)+(‖A‖‖X‖‖B‖+‖S‖)²/‖R‖"
    } else {
        "care_rel = ‖ĀᵀX+XĀ−XGX+Q̄‖_F/‖X‖_F；care_rel_scaled 分母为 ‖Q̄‖_F+2‖Ā‖_F‖X‖_F+‖G‖_F‖X‖_F²（Ā=A−BR⁻¹Sᵀ, G=BR⁻¹Bᵀ, Q̄=Q−SR⁻¹Sᵀ）"
    };
    trust["residual"]["definition"] = json!(def);
    trust["condition"]["weight_psd"] = json!(weight_psd);
    let result = json!({"X": result["S"], "K": result["K"], "L": result["closed_loop_poles"], "weight_psd": weight_psd});
    Ok(Output { result, trust, warnings })
}

/// AR-3: with an indefinite joint weight a stabilizing solution need not exist, and the pipeline cannot tell
/// non-existence from numerical failure; the NUMERICAL code stays, but it is marked not retryable.
fn adapt_err(e: OpError, weight_psd: bool) -> OpError {
    if weight_psd {
        return e;
    }
    if e.code == "E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG" || e.code == "E.DOMAIN.SYMPLECTIC_UNIT_CIRCLE_EIG" {
        // the pipeline's wording assumes Q ⪰ 0 (an eigenvalue on the axis / circle = an unobservable mode)
        let mut e = e.detail("weight_indefinite", json!(true));
        e.message = e.message.replace("等价于 (Q, A) 在虚轴上有不可观模态，", "");
        e.message.push_str("（Q 不定时这不一定意味着有不被 Q 观测的模态；Hamiltonian / 辛矩阵束的特征值落在稳定边界上，本身就说明不存在稳定化解。）");
        return e;
    }
    if !e.code.starts_with("E.NUMERICAL.") {
        return e;
    }
    let mut e = e.retryable(false).detail("weight_indefinite", json!(true));
    e.message.push_str("联合权重 [[Q,S],[Sᵀ,R]] 不定：此时稳定化解可能根本不存在，本实现无法区分“不存在”与数值失败（10.47 AR-3）。");
    e.remediation.retain(|r| r["kind"] != "modify_input");
    e.remedy(ask_user("ask_existence", "向用户确认 Q、S 的符号与来源（例如 H∞/有界实引理的 Riccati 方程本身可能无稳定化解）"))
}

impl Operator for Care {
    type Input = AreInput;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(AreInput, Vec<Warning>), OpError> {
        parse_lq_with(&self.meta, args, host, "S", false).map(|(inner, w, weight_psd)| (AreInput { inner, weight_psd }, w))
    }
    fn estimate(&self, i: &AreInput) -> Option<Value> {
        let n = i.inner.a.nrows();
        Some(json!({"states": n, "inputs": i.inner.b.ncols(), "sign_iteration_flops_per_step": 2 * (2 * n).pow(3)}))
    }
    fn execute(&self, inp: AreInput, ctx: &ExecCtx) -> Result<Output, OpError> {
        let wp = inp.weight_psd;
        care_core(&self.meta, inp.inner, ctx, "/S").and_then(|o| finish(o, wp, false)).map_err(|e| adapt_err(e, wp))
    }
}

impl Operator for Dare {
    type Input = AreInput;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(AreInput, Vec<Warning>), OpError> {
        parse_lq_with(&self.meta, args, host, "S", false).map(|(inner, w, weight_psd)| (AreInput { inner, weight_psd }, w))
    }
    fn estimate(&self, i: &AreInput) -> Option<Value> {
        let n = i.inner.a.nrows();
        Some(json!({"states": n, "inputs": i.inner.b.ncols(), "sda_flops_per_step": 8 * n.pow(3)}))
    }
    fn execute(&self, inp: AreInput, ctx: &ExecCtx) -> Result<Output, OpError> {
        let wp = inp.weight_psd;
        dare_core(&self.meta, inp.inner, ctx, "/S").and_then(|o| finish(o, wp, true)).map_err(|e| adapt_err(e, wp))
    }
}
