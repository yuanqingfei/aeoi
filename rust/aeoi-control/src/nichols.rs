//! control.lti.nichols — SISO Nichols chart data (spec 10.96, v0.4.67).
//!
//! Same frequency grid, response evaluation and phase convention as control.lti.bode: the
//! open-loop response G(jω) on the requested grid, returned as magnitude (dB) against phase
//! (deg), together with the complex response h and the critical point (−180°, 0 dB). The
//! phase option (unwrap / branch_center_deg) is identical to bode; no closed-loop stability
//! or margin analysis is done (use control.analysis.margin for that).
use aeoi_core::error::{OpError, Warning};
use aeoi_core::kernels::freqresp as fr;
use aeoi_core::linalg::sort_poles;
use aeoi_core::lti::{parse_lti, Lti};
use aeoi_core::matrix::{complex_vector, dense_real_nd};
use aeoi_core::{num, opt_num, ExecCtx, HostCtx, Operator, OperatorMeta, Output};
use serde_json::{json, Value};

pub struct Nichols {
    meta: OperatorMeta,
}

impl Nichols {
    pub fn new() -> Self {
        Nichols {
            meta: OperatorMeta::from_json(
                include_str!("../../../examples/control.lti.nichols/manifest.json"),
                include_str!("../../../examples/control.lti.nichols/input.schema.json"),
                include_str!("../../../examples/control.lti.nichols/output.schema.json"),
            ),
        }
    }
}

impl Default for Nichols {
    fn default() -> Self {
        Self::new()
    }
}

pub struct NicholsInput {
    pub sys: Lti,
    pub w: Vec<f64>,
    pub unwrap: bool,
    pub center: f64,
}

const CRITICAL_PHASE_DEG: f64 = -180.0;
const CRITICAL_MAGNITUDE_DB: f64 = 0.0;

impl Operator for Nichols {
    type Input = NicholsInput;
    fn meta(&self) -> &OperatorMeta {
        &self.meta
    }

    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(NicholsInput, Vec<Warning>), OpError> {
        let mut warnings = Vec::new();
        let sys = parse_lti(&args["system"], "/system", host, &mut warnings, self.meta.max_dense("/system/A"))?;
        let (ny, nu) = sys.dims();
        if ny * nu != 1 {
            return Err(crate::mimo_err("/system", "nichols（SISO）", ny, nu));
        }
        let w = crate::freq_pipeline::parse_grid(&args["frequency"], sys.ts())?;
        let ph = &args["phase"];
        Ok((
            NicholsInput { sys, w, unwrap: ph.get("unwrap").and_then(|x| x.as_bool()).unwrap_or(true), center: ph.get("branch_center_deg").and_then(|x| x.as_f64()).unwrap_or(0.0) },
            warnings,
        ))
    }

    fn estimate(&self, i: &NicholsInput) -> Option<Value> {
        let nw = i.w.len();
        Some(json!({"frequency_points": nw, "output_values": 3 * nw}))
    }

    fn execute(&self, inp: NicholsInput, ctx: &ExecCtx) -> Result<Output, OpError> {
        let nw = inp.w.len();
        let mut warnings = Vec::new();
        let ev = crate::freq_pipeline::evaluate(&inp.sys, &inp.w, &self.meta, ctx)?;
        let (h, max_cond_ss, estimate_kind, basis) = (&ev.h, ev.max_cond_ss, ev.estimate_kind, ev.basis);
        let mut mag = vec![0.0; nw];
        let mut phase = vec![0.0; nw];
        let zero_hits = fr::mag_phase(h, inp.unwrap, inp.center, &mut mag, &mut phase);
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
            "magnitude_db": {"unit": "dB", "value": dense_real_nd(&[nw], &mag)},
            "phase_deg": {"unit": "deg", "value": dense_real_nd(&[nw], &phase)},
            "h": complex_vector(h),
            "critical_point": {"phase_deg": CRITICAL_PHASE_DEG, "magnitude_db": CRITICAL_MAGNITUDE_DB},
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": Value::Null,
            "condition": {"representation": inp.sys.kind(), "max_cond_sI_minus_A": opt_num(max_cond_ss), "max_rel_error_estimate": num(worst)},
            "error_estimate": est,
            "checks": {"all_finite": all_finite, "frequencies_strictly_increasing": true},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"poles": complex_vector(&poles), "phase_convention": if inp.unwrap {"unwrapped"} else {"wrapped"}, "branch_center_deg": inp.center,
                "critical_point": {"phase_deg": CRITICAL_PHASE_DEG, "magnitude_db": CRITICAL_MAGNITUDE_DB}}
        });
        Ok(Output { result, trust, warnings })
    }
}
