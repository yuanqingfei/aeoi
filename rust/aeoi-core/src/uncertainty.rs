//! Separate evidence by origin. Never add error estimates or invent a probability model.
use serde_json::{json, Value};

fn unknown(reason: &str) -> Value {
    json!({"status":"not_estimated","reason":reason})
}

fn unit(r: &Value, key: &str) -> Value {
    r["units"].get(key).cloned().unwrap_or(json!("unknown"))
}

pub fn describe(op: &str, r: &Value, trust: &mut Value) {
    if !matches!(
        op,
        "stats.doseresponse.bmd"
            | "pde.parabolic.pdepe"
            | "control.design.lqr"
            | "control.lti.step"
    ) {
        return;
    }
    let e = &trust["error_estimate"];
    let mut u = json!({
        "numerical":unknown("Solver or rounding error was not estimated separately."),
        "discretization":unknown("There is no separate discretization-error estimate."),
        "measurement":unknown("There is no instrument-calibration or measurement-error model. A sample standard deviation is not a measurement uncertainty."),
        "statistical":unknown("There is no statistical interval to report."),
        "model":unknown("There is no separate estimate of model bias or of the spread across candidate models.")
    });
    match op {
        "stats.doseresponse.bmd" => {
            let dose = unit(r, "dose");
            if r["bmdl"].is_number() || r["bmdu"].is_number() {
                u["statistical"] = json!({"status":"estimated","scope":"/bmd","unit":dose,
                    "method":"profile_likelihood","sidedness":"one_sided_each",
                    "model":r["selected_model"],"confidence_level":r["confidence_level"],
                    "lower":r["bmdl"],"upper":r["bmdu"]});
            }
            let mut values = Vec::new();
            for m in r["models"].as_array().into_iter().flatten() {
                if m["status"] == "fitted" && m["lof_pass"] == true {
                    if let Some(d) = m["bmd"].as_f64() {
                        values.push(d);
                    }
                }
            }
            if values.len() >= 2 {
                values.sort_by(f64::total_cmp);
                u["model"] = json!({"status":"diagnostic","scope":"/bmd","unit":dose,
                    "method":"lof_passing_bmd_range","count":values.len(),"min":values[0],
                    "max":values.last(),"basis":"Range of BMDs over candidates that pass lack-of-fit and have a finite BMD; not a probability statement."});
            }
        }
        "pde.parabolic.pdepe" => {
            u["discretization"] = json!({"status":"diagnostic","scope":"/u","unit":unit(r,"u"),
                "method":"mesh_and_time_refinement","time_abs":r["time_error_estimate"],
                "space_abs":r["space_error_estimate"],"basis":e["basis"]});
        }
        "control.design.lqr" if e["S_rel"].is_number() => {
            u["numerical"] = json!({"status":"estimated","scope":"/S","method":"first_order",
                "relative":e["S_rel"],"coordinate_frobenius":e["S_abs_fro"],"basis":e["basis"]});
        }
        "control.lti.step" => {
            if e["y_abs"].is_number() && !r["y"].is_null() {
                if r["y"]["unit"].is_string() {
                    u["numerical"] = json!({"status":"estimated","scope":"/y","unit":r["y"]["unit"],
                        "method":"heuristic","absolute":e["y_abs"],"basis":e["basis"]});
                } else {
                    u["numerical"] = unknown("Channels with mixed units have no single absolute error scale.");
                }
            }
            if e["info_time_metrics_abs_s"].is_number() && !r["info"].is_null() {
                u["discretization"] = json!({"status":"diagnostic","scope":"/info","unit":"s",
                    "method":"time_grid","time_metrics_abs":e["info_time_metrics_abs_s"],"basis":e["info_basis"]});
            }
        }
        _ => {}
    }
    trust["uncertainty"] = u;
}
