//! Regression for the v0.4.27 EngDesign XG_02 failure: a 7th-order ss plant written as
//! `{dtype, shape, data}` with *nested* rows was diagnosed as “missing discriminator `order`”
//! and every analysis operator rejected it (spec F-3 / F-4, v0.4.29).
mod common;
use aeoi_core::HostCtx;
use common::spec_root;
use serde_json::{json, Value};

fn call(op: &str, req: &Value) -> Value {
    let reg = aeoi_control::registry();
    let o = aeoi_control::find(&reg, op).expect(op);
    o.call(req, &HostCtx::default())
}

fn plant_nested() -> Value {
    serde_json::from_str(&std::fs::read_to_string(spec_root().join("rust/aeoi-control/tests/data/xg02_plant_nested.json")).unwrap()).unwrap()
}

fn flatten_plant(p: &Value) -> Value {
    let mut p = p.clone();
    for k in ["A", "B", "C", "D"] {
        let m = p[k].as_object().unwrap();
        if m["data"].as_array().and_then(|a| a.first()).is_some_and(|x| x.is_array()) {
            let rows = m["data"].as_array().unwrap();
            let flat: Vec<Value> = rows.iter().flat_map(|r| r.as_array().unwrap().iter().cloned()).collect();
            p[k]["data"] = Value::Array(flat);
        }
    }
    p
}

fn apply_patches(mut req: Value, env: &Value) -> Value {
    for rem in env["error"]["remediation"].as_array().unwrap_or(&vec![]) {
        let Some(patch) = rem.get("patch").and_then(|p| p.as_array()) else { continue };
        for p in patch {
            if p["op"] != "replace" {
                continue;
            }
            let path = p["path"].as_str().unwrap();
            *req.pointer_mut(path).unwrap_or_else(|| panic!("path {path} not in request")) = p["value"].clone();
        }
    }
    req
}

fn requests(plant: Value) -> Vec<(&'static str, Value)> {
    let unity = json!({"kind": "tf", "num": [1.0], "den": [1.0], "ts": 0.0});
    vec![
        ("control.analysis.loopsens", json!({"plant": plant.clone(), "controller": unity})),
        ("control.lti.convert", json!({"system": plant.clone(), "to": "tf"})),
        ("control.analysis.ctrb_obsv", json!({"system": plant.clone()})),
        ("control.analysis.margin", json!({"system": plant.clone()})),
        ("control.lti.bode", json!({"system": plant.clone(), "frequency": {"mode": "logspace", "min": 1.0, "max": 1.0e4, "n": 40, "unit": "Hz"}})),
        ("control.lti.poles_zeros", json!({"system": plant.clone()})),
        ("control.lti.step", json!({"system": plant, "time": {"mode": "uniform", "dt": 0.001, "t_final": 0.05, "unit": "s"}})),
    ]
}

fn no_order_complaint(env: &Value) {
    let msg = format!("{} {}", env["error"]["message"], env["error"]["details"]);
    assert!(!msg.contains("order") && !msg.contains("判别字段"), "must not report missing order: {msg}");
}

#[test]
fn xg02_flat_ss_is_accepted() {
    let plant = flatten_plant(&plant_nested());
    for (op, req) in requests(plant) {
        let env = call(op, &req);
        if env["status"] == "error" {
            let code = env["error"]["code"].as_str().unwrap_or("");
            assert!(!code.contains("VALIDATION.SCHEMA"), "{op} schema error: {}", env["error"]);
        }
    }
}

#[test]
fn xg02_nested_data_has_flatten_patch_not_order() {
    let plant = plant_nested();
    assert!(plant["A"]["data"][0].is_array(), "fixture must keep nested rows");
    for (op, req) in requests(plant) {
        let env = call(op, &req);
        assert_eq!(env["error"]["code"], "E.VALIDATION.SCHEMA", "{op}: expected SCHEMA, got {}", env["error"]["code"]);
        no_order_complaint(&env);
        let empty: Vec<Value> = vec![];
        let rem = env["error"]["remediation"].as_array().unwrap_or(&empty);
        let has_patch = rem.iter().any(|r| r.get("patch").and_then(|p| p.as_array()).is_some_and(|a| !a.is_empty()));
        assert!(has_patch, "{op}: missing lossless patch: {}", env["error"]);
        let fixed = apply_patches(req, &env);
        let env2 = call(op, &fixed);
        if env2["status"] == "error" {
            let code = env2["error"]["code"].as_str().unwrap_or("");
            assert!(!code.contains("VALIDATION.SCHEMA"), "{op} still schema after patch: {}", env2["error"]);
        }
    }
}
