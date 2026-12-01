//! control.lti.dcgain — steady-state (DC) gain G(0) / G(z = 1) (spec 10.55). The value is the shared DC-gain
//! kernel (kernels::freqresp::dcgain, the same code as control.lti.poles_zeros' dcgain field and the steady state
//! of step / stepinfo, RI-1, X-4c); checks: E-11b residual of the linear solve (ss direct path) and agreement
//! with the frequency-response kernel evaluated at s0 (DG-4).
use crate::{check_states, U};
use aeoi_core::error::{OpError, Warning};
use aeoi_core::kernels::freqresp as fr;
use aeoi_core::linalg::cond2_c;
use aeoi_core::lti::{parse_lti, Lti, C64};
use aeoi_core::matrix::dense_real;
use aeoi_core::{num, opt_num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(DcGain, "control.lti.dcgain");

pub struct DcInput {
    pub sys: Lti,
}

/// E-11b thresholds (DG-3)
const RES_SMALL: f64 = 1e-8;
const RES_ERROR: f64 = 1e-6;

fn fro(m: &nalgebra::DMatrix<f64>) -> f64 {
    m.iter().map(|x| x * x).sum::<f64>().sqrt()
}

impl Operator for DcGain {
    type Input = DcInput;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(DcInput, Vec<Warning>), OpError> {
        let mut w = Vec::new();
        let sys = parse_lti(&args["system"], "/system", host, &mut w, self.meta.max_dense("/system/A"))?;
        if let Lti::Ss { a, .. } = &sys {
            check_states(&self.meta, a.nrows(), "/system/A")?;
        }
        Ok((DcInput { sys }, w))
    }
    fn estimate(&self, i: &DcInput) -> Option<Value> {
        let (ny, nu) = i.sys.dims();
        Some(json!({"output_values": ny * nu}))
    }
    fn execute(&self, inp: DcInput, ctx: &ExecCtx) -> Result<Output, OpError> {
        let ts = inp.sys.ts();
        let (ny, nu) = inp.sys.dims();
        let s0 = fr::dc_point(ts);
        let r = fr::dcgain(&inp.sys);
        ctx.check()?;
        let mut warnings = fr::dc_warnings(&r.g, ts);
        // DG-3 (E-11b): backward error of M X = B on the direct ss path
        let ss = if matches!(inp.sys, Lti::Ss { .. }) { Some(inp.sys.to_ss()) } else { None };
        let mut residual: Option<f64> = None;
        if let (Some(sol), Some(ss)) = (&r.solve, &ss) {
            let res = fro(&(&sol.m * &sol.x - &ss.b)) / (fro(&sol.m) * fro(&sol.x) + fro(&ss.b)).max(f64::MIN_POSITIVE);
            if res > RES_ERROR {
                return Err(OpError::new("E.NUMERICAL.SINGULAR", format!("线性方程 (s0·I − A)X = B 的后向误差 {res:.2e} 超过 1e-6，DC 增益不可用（A − s0·I 在数值上接近奇异）。"), "检查 A 是否有接近 s = 0（离散 z = 1）的极点；必要时先做最小实现或换成 tf/zpk 表示。")
                    .path("/system/A")
                    .detail("backward_error", json!(res)));
            }
            residual = Some(res);
        }
        // DG-4: frequency-response kernel at s0, compared on channels with a finite gain
        let sc = C64::new(s0, 0.0);
        let mut worst_ratio: Option<f64> = None;
        let mut compared = 0usize;
        let mut cmp = |h: C64, bnd: f64, g: f64| {
            let tol = 2.0 * bnd + 8.0 * U;
            let ratio = (h - g).norm() / (tol * h.norm().max(f64::MIN_POSITIVE));
            worst_ratio = Some(worst_ratio.unwrap_or(0.0).max(ratio));
            compared += 1;
        };
        match &inp.sys {
            Lti::Tf { num: n, den, .. } => {
                for i in 0..ny {
                    for j in 0..nu {
                        if r.g[(i, j)].is_finite() {
                            if let Some((h, b)) = fr::tf_point(&n[i][j], &den[i][j], sc) {
                                cmp(h, b, r.g[(i, j)]);
                            }
                        }
                    }
                }
            }
            Lti::Zpk { z, p, k, .. } => {
                if r.g[(0, 0)].is_finite() {
                    if let Some((h, b)) = fr::zpk_point(z, p, *k, sc) {
                        cmp(h, b, r.g[(0, 0)]);
                    }
                }
            }
            Lti::Ss { .. } => {
                let ss = ss.as_ref().unwrap();
                let n = ss.a.nrows();
                if n == 0 {
                    for i in 0..ny {
                        for j in 0..nu {
                            cmp(C64::new(ss.d[(i, j)], 0.0), 0.0, r.g[(i, j)]);
                        }
                    }
                } else if r.solve.is_some() {
                    let ac = ss.a.map(|x| C64::new(x, 0.0));
                    let bc = ss.b.map(|x| C64::new(x, 0.0));
                    if let Some((x, m)) = fr::resolvent(&ac, &bc, sc) {
                        let kappa = cond2_c(&m);
                        let hm = ss.c.map(|v| C64::new(v, 0.0)) * x + ss.d.map(|v| C64::new(v, 0.0));
                        for i in 0..ny {
                            for j in 0..nu {
                                cmp(hm[(i, j)], 4.0 * n as f64 * U * kappa, r.g[(i, j)]);
                            }
                        }
                    }
                }
            }
        }
        let agrees: Value = match worst_ratio {
            Some(x) => json!(x <= 1.0),
            None => Value::Null,
        };
        let residual_small: Value = match residual {
            Some(x) => json!(x <= RES_SMALL),
            None => Value::Null,
        };
        let result = json!({
            "dcgain": {"unit": "1", "value": dense_real(&r.g)},
            "evaluated_at": {"variable": if ts > 0.0 { "z" } else { "s" }, "value": s0},
            "method": r.method
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": match residual { Some(x) => json!({"kind": "backward_error", "definition": "‖M·X − B‖_F / (‖M‖_F·‖X‖_F + ‖B‖_F), M = s0·I − A", "value": x}), None => Value::Null },
            "condition": {"representation": inp.sys.kind(), "rcond_M": opt_num(r.rcond)},
            "error_estimate": {"basis": "tf/zpk：与频率响应内核在 s0 处的值比较，容差 2·(Horner / 乘积先验界) + 8u；ss 直接解：与复 LU 预解式比较，容差 2·4·n·u·κ₂(M) + 8u（DG-4）"},
            "checks": {"residual_small": residual_small, "freqresp_agrees": agrees},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"channels_compared": compared, "worst_agreement_ratio": opt_num(worst_ratio), "finite": r.g.iter().all(|v| v.is_finite()), "s0": num(s0)}
        });
        Ok(Output { result, trust, warnings: std::mem::take(&mut warnings) })
    }
}
