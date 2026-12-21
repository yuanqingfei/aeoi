//! Optional unit declarations. Numerical kernels work in the supplied coordinates.
use crate::error::OpError;
use serde_json::{json, Value};

pub fn validate(op: &str, args: &Value) -> Result<(), OpError> {
    let Some(units) = args.get("units") else {
        return Ok(());
    };
    let system = match op {
        "control.design.lqr" => args,
        "control.lti.step" => &args["system"],
        _ => return Ok(()),
    };
    if op == "control.lti.step" && system["kind"] != "ss" {
        return Err(OpError::new(
            "E.VALIDATION.SHAPE",
            "逐通道单位需要状态空间模型。",
            "使用 ss 并逐项提供状态、输入和输出单位。",
        )
        .path("/units"));
    }
    for (field, matrix, axis) in [("state", "A", 0), ("input", "B", 1), ("output", "C", 0)] {
        if field == "output" && op == "control.design.lqr" {
            continue;
        }
        let n = system[matrix]["shape"][axis].as_f64().unwrap_or(1.) as usize;
        if units[field].as_array().map(Vec::len) != Some(n) {
            return Err(OpError::new(
                "E.VALIDATION.SHAPE",
                "单位数量与通道数不符。",
                "每个通道声明一个单位，未知用 unknown。",
            )
            .path(&format!("/units/{field}"))
            .detail("expected", json!(n)));
        }
    }
    Ok(())
}

fn mark_info(info: &mut Value, unit: &Value) {
    for key in ["settling_min", "settling_max", "peak", "steady_state"] {
        if let Some(v) = info.pointer_mut(&format!("/{key}/unit")) {
            *v = unit.clone();
        }
    }
}

pub fn annotate(op: &str, args: &Value, r: &mut Value) {
    let Some(units) = args.get("units") else {
        return;
    };
    r["units"] = units.clone();
    if op != "control.lti.step" {
        return;
    }
    let outputs = units["output"].as_array().unwrap();
    if !r["y"].is_null() {
        if outputs.iter().all(|u| u == &outputs[0]) {
            r["y"]["unit"] = outputs[0].clone();
        } else {
            r["y"].as_object_mut().unwrap().remove("unit");
            r["y"]["channel_units"] = json!(outputs);
        }
    }
    if let Some(rows) = r["info"].as_array_mut() {
        for (row, unit) in rows.iter_mut().zip(outputs) {
            for channel in row.as_array_mut().into_iter().flatten() {
                mark_info(channel, unit);
            }
        }
    } else {
        mark_info(&mut r["info"], &outputs[0]);
    }
}
