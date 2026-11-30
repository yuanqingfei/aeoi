//! control.design.lqr — continuous-time LQR via matrix sign function + K-form Newton–Kleinman defect
//! correction with compensated residuals; scale-independent (balanced) imaginary-axis test (spec 10.3).
//! The solver pipeline is shared with dlqr, care, dare and kalman: `crate::riccati_pipeline`.
use crate::riccati_pipeline::{care_core, parse_lq, LqrInput};
use aeoi_core::error::{OpError, Warning};
use aeoi_core::{ExecCtx, HostCtx, Operator, OperatorMeta, Output};
use serde_json::{json, Value};

pub struct Lqr {
    meta: OperatorMeta,
}

impl Lqr {
    pub fn new() -> Self {
        Lqr {
            meta: OperatorMeta::from_json(
                include_str!("../../../examples/control.design.lqr/manifest.json"),
                include_str!("../../../examples/control.design.lqr/input.schema.json"),
                include_str!("../../../examples/control.design.lqr/output.schema.json"),
            ),
        }
    }
}

impl Default for Lqr {
    fn default() -> Self {
        Self::new()
    }
}

impl Operator for Lqr {
    type Input = LqrInput;
    fn meta(&self) -> &OperatorMeta {
        &self.meta
    }

    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(LqrInput, Vec<Warning>), OpError> {
        parse_lq(&self.meta, args, host)
    }

    fn estimate(&self, i: &LqrInput) -> Option<Value> {
        let n = i.a.nrows();
        Some(json!({"states": n, "inputs": i.b.ncols(), "sign_iteration_flops_per_step": 2 * (2 * n).pow(3), "refinement": n <= self.meta.manifest["limits"]["max_states_for_refinement"].as_u64().unwrap_or(200) as usize}))
    }

    fn execute(&self, inp: LqrInput, ctx: &ExecCtx) -> Result<Output, OpError> {
        care_core(&self.meta, inp, ctx, "/N")
    }
}
