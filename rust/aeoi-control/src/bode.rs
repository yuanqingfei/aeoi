//! control.lti.bode — frequency response (spec 10.1).
use aeoi_core::kernels::freqresp as fr;
use aeoi_core::error::{OpError, Warning};
use aeoi_core::linalg::sort_poles;
use aeoi_core::lti::{parse_lti, Lti};
use aeoi_core::matrix::{complex_vector, dense_real_nd};
use aeoi_core::{num, opt_num, ExecCtx, HostCtx, Operator, OperatorMeta, Output};
use serde_json::{json, Value};

pub struct Bode {
    meta: OperatorMeta,
}

impl Bode {
    pub fn new() -> Self {
        Bode {
            meta: OperatorMeta::from_json(
                include_str!("../../../examples/control.lti.bode/manifest.json"),
                include_str!("../../../examples/control.lti.bode/input.schema.json"),
                include_str!("../../../examples/control.lti.bode/output.schema.json"),
            ),
        }
    }
}

impl Default for Bode {
    fn default() -> Self {
        Self::new()
    }
}

pub struct BodeInput {
    pub sys: Lti,
    pub w: Vec<f64>,
    pub unwrap: bool,
    pub center: f64,
}

pub use aeoi_core::kernels::freqresp::wrap_to;

impl Operator for Bode {
    type Input = BodeInput;
    fn meta(&self) -> &OperatorMeta {
        &self.meta
    }

    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(BodeInput, Vec<Warning>), OpError> {
        let mut warnings = Vec::new();
        let sys = parse_lti(&args["system"], "/system", host, &mut warnings, self.meta.max_dense("/system/A"))?;
        let w = crate::freq_pipeline::parse_grid(&args["frequency"], sys.ts())?;
        let ph = &args["phase"];
        Ok((
            BodeInput { sys, w, unwrap: ph.get("unwrap").and_then(|x| x.as_bool()).unwrap_or(true), center: ph.get("branch_center_deg").and_then(|x| x.as_f64()).unwrap_or(0.0) },
            warnings,
        ))
    }

    fn estimate(&self, i: &BodeInput) -> Option<Value> {
        let (ny, nu) = i.sys.dims();
        Some(json!({"frequency_points": i.w.len(), "output_values": 2 * ny * nu * i.w.len()}))
    }

    fn execute(&self, inp: BodeInput, ctx: &ExecCtx) -> Result<Output, OpError> {
        let (ny, nu) = inp.sys.dims();
        let nw = inp.w.len();
        let mut warnings = Vec::new();
        let ev = crate::freq_pipeline::evaluate(&inp.sys, &inp.w, &self.meta, ctx)?;
        let (h, max_cond_ss, estimate_kind, basis) = (&ev.h, ev.max_cond_ss, ev.estimate_kind, ev.basis);
        // magnitude & phase
        let mut mag = vec![0.0; h.len()];
        let mut phase = vec![0.0; h.len()];
        let mut zero_hits = 0usize;
        for ch in 0..ny * nu {
            let r = ch * nw..(ch + 1) * nw;
            zero_hits += fr::mag_phase(&h[r.clone()], inp.unwrap, inp.center, &mut mag[r.clone()], &mut phase[r]);
        }
        if zero_hits > 0 {
            warnings.push(Warning::new("W.NUMERICAL.ZERO_ON_GRID", format!("{zero_hits} 个点的频率响应恰为 0（频率点落在传输零点上），幅值记为 \"-Inf\" dB，相位记为 \"NaN\"。")).path("/frequency"));
        }
        let (worst_k, worst) = ev.worst();
        if let Some(wn) = ev.near_pole_warning(&inp.w) {
            warnings.push(wn);
        }
        let mut poles = inp.sys.poles();
        sort_poles(&mut poles);
        let all_finite = mag.iter().all(|x| x.is_finite()) && phase.iter().all(|x| x.is_finite());
        let est = if estimate_kind == "none" {
            Value::Null
        } else {
            json!({"kind": estimate_kind, "rel_max": worst, "magnitude_db_abs": 20.0 / std::f64::consts::LN_10 * worst, "phase_deg_abs": worst.to_degrees(), "worst_frequency_rad_s": inp.w[worst_k], "basis": basis})
        };
        let result = json!({
            "w": {"unit": "rad/s", "value": dense_real_nd(&[nw], &inp.w)},
            "magnitude": {"unit": "dB", "value": dense_real_nd(&[ny, nu, nw], &mag)},
            "phase": {"unit": "deg", "value": dense_real_nd(&[ny, nu, nw], &phase)},
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": Value::Null,
            "condition": {"representation": inp.sys.kind(), "max_cond_sI_minus_A": opt_num(max_cond_ss), "max_rel_error_estimate": num(worst)},
            "error_estimate": est,
            "checks": {"all_finite": all_finite, "frequencies_strictly_increasing": true},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"poles": complex_vector(&poles), "phase_convention": if inp.unwrap {"unwrapped"} else {"wrapped"}, "branch_center_deg": inp.center}
        });
        Ok(Output { result, trust, warnings })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn wrap() {
        assert_eq!(wrap_to(180.0, 0.0), 180.0);
        assert_eq!(wrap_to(-180.0, 0.0), 180.0);
        assert_eq!(wrap_to(190.0, 0.0), -170.0);
        assert_eq!(wrap_to(-90.0, -180.0), -90.0);
        assert_eq!(wrap_to(10.0, -180.0), -350.0);
    }
}
