//! control.design.dlqr — discrete-time LQR via the structure-preserving doubling algorithm (SDA)
//! plus Newton–Hewer refinement (spec 10.12).
use crate::riccati_pipeline::{dare_core, parse_lq, LqrInput};
use aeoi_core::error::{OpError, Warning};
use aeoi_core::{ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Dlqr, "control.design.dlqr");

impl Operator for Dlqr {
    type Input = LqrInput;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(LqrInput, Vec<Warning>), OpError> {
        parse_lq(&self.meta, args, host)
    }
    fn estimate(&self, i: &LqrInput) -> Option<Value> {
        let n = i.a.nrows();
        Some(json!({"states": n, "inputs": i.b.ncols(), "sda_flops_per_step": 8 * n.pow(3)}))
    }
    fn execute(&self, inp: LqrInput, ctx: &ExecCtx) -> Result<Output, OpError> {
        dare_core(&self.meta, inp, ctx, "/N")
    }
}
