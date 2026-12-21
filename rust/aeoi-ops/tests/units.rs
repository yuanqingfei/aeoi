//! Unit declarations do not change numeric coordinates.
use aeoi_core::HostCtx;
use serde_json::{json, Value};

fn example(op: &str, name: &str) -> Value {
    let path = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../examples")
        .join(op)
        .join(name);
    serde_json::from_slice(&std::fs::read(path).unwrap()).unwrap()
}

fn invoke(op: &str, q: &Value) -> Value {
    let reg = aeoi_ops::registry();
    aeoi_ops::find(&reg, op)
        .unwrap()
        .call(q, &HostCtx::default())
}

#[test]
fn declarations_and_legacy_values() {
    for op in [
        "stats.doseresponse.bmd",
        "pde.parabolic.pdepe",
        "control.design.lqr",
        "control.lti.step",
    ] {
        let mut q = example(op, "request.units.json");
        let env = invoke(op, &q);
        assert_eq!(env["result"]["units"], q["units"], "{op}: {}", env["error"]);
        assert_eq!(env["result"], example(op, "response.units.json")["result"]);
        q.as_object_mut().unwrap().remove("units");
        let old = invoke(op, &q);
        assert!(old["result"].get("units").is_none());
        assert_ne!(
            env["receipt"]["fingerprint"]["request"],
            old["receipt"]["fingerprint"]["request"]
        );
        if op == "control.lti.step" {
            let y = &env["result"]["y"];
            assert!(y.get("unit").is_none());
            assert_eq!(y["channel_units"], json!(["m", "m/s"]));
            assert_eq!(y["value"], old["result"]["y"]["value"]);
        } else {
            let mut r = env["result"].clone();
            r.as_object_mut().unwrap().remove("units");
            assert_eq!(r, old["result"]);
        }
    }
}

#[test]
fn unknown_is_not_dimensionless() {
    let id = "pde.parabolic.pdepe";
    let mut q = example(id, "request.units.json");
    q["units"]["u"] = json!("unknown");
    let unknown = invoke(id, &q);
    assert_eq!(unknown["result"]["units"]["u"], "unknown");
    q["units"]["u"] = json!("1");
    assert_ne!(
        unknown["receipt"]["fingerprint"],
        invoke(id, &q)["receipt"]["fingerprint"]
    );
    for unit in ["cm", "MS", ""] {
        q["units"]["t"] = json!(unit);
        assert_eq!(invoke(id, &q)["error"]["code"], "E.VALIDATION.SCHEMA");
    }
    let id = "control.design.lqr";
    let mut q = example(id, "request.units.json");
    q["units"]["state"] = json!(["m"]);
    assert_eq!(invoke(id, &q)["error"]["code"], "E.VALIDATION.SHAPE");
}
