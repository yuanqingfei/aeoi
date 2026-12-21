//! Unit binding for the supported typed coordinates. Never infer a dimension from a number.
use serde_json::{json, Value};
use std::sync::OnceLock;

type Checked<T> = Result<T, &'static str>;

fn scale(a: &Value, b: &Value) -> Checked<f64> {
    static TABLE: OnceLock<Value> = OnceLock::new();
    let table = TABLE
        .get_or_init(|| serde_json::from_str(include_str!("../../../schemas/units.json")).unwrap());
    let code = |u: &Value| {
        u.as_str()
            .filter(|s| *s != "unknown")
            .map(str::to_owned)
            .ok_or("unit_unknown")
    };
    let (a, b) = (code(a)?, code(b)?);
    for group in table.as_object().unwrap().values() {
        if let Some(x) = group[&a].as_f64() {
            return Ok(x / group[&b].as_f64().ok_or("unit_mismatch")?);
        }
    }
    Err("unit_unknown")
}

fn physical(op: &str, q: &Value, path: &str, input: bool) -> Checked<Value> {
    let units = &q["units"];
    let parts: Vec<_> = path.trim_start_matches('/').split('/').collect();
    let key = match (op, input, parts.as_slice()) {
        ("stats.doseresponse.bmd", false, ["bmd" | "bmdl" | "bmdu"] | ["models", _, "bmd"]) => {
            "dose"
        }
        ("stats.doseresponse.bmd", true, ["dose", ..]) => "dose",
        ("stats.doseresponse.bmd", true, ["mean" | "sd" | "response", ..]) => "response",
        ("pde.parabolic.pdepe", _, ["x", ..]) => "x",
        ("pde.parabolic.pdepe", _, ["t", ..]) => "t",
        (
            "pde.parabolic.pdepe",
            false,
            ["u", "data", ..] | ["time_error_estimate" | "space_error_estimate"],
        ) => "u",
        ("control.lti.step", false, ["t", "value", "data", ..])
        | ("control.lti.step", true, ["time", "dt" | "t_final"]) => return Ok(json!("s")),
        ("control.lti.step", false, ["y", "value", "data", i]) => {
            let shape = &q["y"]["value"]["shape"];
            let idx = i.parse::<usize>().map_err(|_| "unit_unknown")?;
            let stride = shape[1]
                .as_u64()
                .and_then(|n| n.checked_mul(shape[2].as_u64()?))
                .filter(|&n| n > 0)
                .ok_or("unit_unknown")?;
            return Ok(units["output"][(idx as u64 / stride) as usize].clone());
        }
        _ => return Err("unit_unsupported"),
    };
    Ok(units[key].clone())
}

fn rescale(x: &mut Value, factor: f64) -> Checked<()> {
    if let Some(xs) = x.as_array_mut() {
        for v in xs {
            rescale(v, factor)?;
        }
    } else {
        let raw = x.as_f64().ok_or("unit_non_numeric")?;
        if factor != 1. {
            let y = raw * factor;
            if !y.is_finite() || (raw != 0. && y == 0.) {
                return Err("unit_range");
            }
            *x = json!(y);
        }
    }
    Ok(())
}

pub fn convert(
    src: &Value,
    target: &str,
    args: &Value,
    b: &Value,
    v: &mut Value,
) -> Checked<Option<Value>> {
    let r = &src["envelope"]["result"];
    let from = b["from"].as_str().unwrap();
    let to = b["to"].as_str().unwrap();
    if to == "/units" || to.starts_with("/units/") {
        return Err("unit_declaration_target");
    }
    if r.get("units").is_none() && args.get("units").is_none() {
        return Ok(None);
    }
    if b["transform"] == "lqr_closed_loop" {
        let a = r["units"]["state"].as_array().ok_or("unit_unknown")?;
        let z = args["units"]["state"].as_array().ok_or("unit_unknown")?;
        if a.len() != z.len() || a.is_empty() {
            return Err("unit_channel_count");
        }
        let factors = a
            .iter()
            .zip(z)
            .map(|(a, b)| scale(a, b))
            .collect::<Checked<Vec<_>>>()?;
        // x_target = D x_source, so A_target = D A_source D^-1.
        for (i, row) in v["data"]
            .as_array_mut()
            .unwrap()
            .chunks_mut(a.len())
            .enumerate()
        {
            for (j, x) in row.iter_mut().enumerate() {
                rescale(x, factors[i] / factors[j])?;
            }
        }
        return Ok(Some(
            json!({"kind":"state_basis","source":a,"target":z,"factors":factors}),
        ));
    }
    let a = physical(src["operator"].as_str().unwrap(), r, from, false)?;
    let z = physical(target, args, to, true)?;
    let factor = scale(&a, &z)?;
    rescale(v, factor)?;
    let mut record = json!({"kind":"scale","source":a,"target":z,"factor":factor});
    // Only propagate the bound quantity. A downstream estimator needs its own error model.
    if from == "/bmd" && src["operator"] == "stats.doseresponse.bmd" {
        let mut bounds = src["envelope"]["trust"]["uncertainty"]["statistical"].clone();
        if bounds["status"] == "estimated" {
            for side in ["lower", "upper"] {
                if bounds[side].is_number() {
                    rescale(&mut bounds[side], factor)?;
                }
            }
            bounds["unit"] = z;
            bounds["scope"] = json!(to);
            record["input_statistical"] = bounds;
        }
    }
    Ok(Some(record))
}
