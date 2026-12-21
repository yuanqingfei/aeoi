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

fn compose(plan: &Value) -> Value {
    aeoi_ops::composition::run(&aeoi_ops::registry(), &HostCtx::default(), plan)
}
#[test]
fn dose_transfer_is_recorded_and_guarded() {
    let mut plan = example("stats.doseresponse.bmd", "compose.units.json");
    let trace = compose(&plan);
    assert_eq!(trace["status"], "ok", "{}", trace["error"]);
    let a = &trace["steps"][0]["envelope"]["result"]["bmd"];
    let b = &trace["steps"][1];
    assert_eq!(b["dependencies"][0]["unit_transfer"]["factor"], 1000.);
    assert!(
        (b["arguments"]["dose"][1].as_f64().unwrap() / a.as_f64().unwrap() - 1000.).abs() < 1e-10
    );
    assert_eq!(b["dependencies"][0]["unit_transfer"]["source"], "mg/kg");
    for (u, code) in [
        ("mg/kg/d", "unit_mismatch"),
        ("unknown", "unit_unknown"),
        ("1", "unit_mismatch"),
    ] {
        plan["steps"][1]["arguments"]["units"]["dose"] = json!(u);
        assert_eq!(compose(&plan)["error"]["code"], code);
    }
}

#[test]
fn grid_time_and_closed_loop_basis() {
    let mut plan = example("control.design.lqr", "compose.units.json");
    let trace = compose(&plan);
    assert_eq!(trace["status"], "ok", "{}", trace["error"]);
    let b = &trace["steps"][1];
    assert_eq!(
        b["dependencies"][0]["unit_transfer"]["factors"],
        json!([100., 1.])
    );
    assert_eq!(b["arguments"]["system"]["A"]["data"][1], 100.);
    assert_eq!(b["arguments"]["system"]["A"]["data"][2], -0.01);
    let j = compose(&example("control.design.lqr", "compose.step.json"));
    for k in 0..17 {
        let y = |v: &Value| {
            v["steps"][1]["envelope"]["result"]["y"]["value"]["data"][k]
                .as_f64()
                .unwrap()
        };
        assert!((y(&trace) - y(&j)).abs() < 1e-11);
    }
    plan["steps"][1]["arguments"]["units"]["state"][0] = json!("s");
    assert_eq!(compose(&plan)["error"]["code"], "unit_mismatch");
    let id = "pde.parabolic.pdepe";
    let mut step = example("control.lti.step", "request.units.json");
    step["time"]["dt"] = Value::Null;
    step["time"]["t_final"] = json!(0.001);
    let mut q = json!({"steps":[{"operator":id,"arguments":example(id,"request.units.json")},
        {"operator":"control.lti.step","arguments":step,"bindings":[{"source":0,"from":"/t/1","to":"/time/dt"}]}]});
    let v = compose(&q);
    assert_eq!(v["status"], "ok", "{}", v["error"]);
    assert_eq!(v["steps"][1]["arguments"]["time"]["dt"], 0.00001);
    q["steps"][1]["bindings"][0]["from"] = json!("/x/1");
    assert_eq!(compose(&q)["error"]["code"], "unit_mismatch");
}

#[test]
fn independent_uncertainty_categories() {
    for id in [
        "stats.doseresponse.bmd",
        "pde.parabolic.pdepe",
        "control.design.lqr",
        "control.lti.step",
    ] {
        let e = invoke(id, &example(id, "request.units.json"));
        let u = &e["trust"]["uncertainty"];
        assert_eq!(u, &e["receipt"]["evidence"]["uncertainty"]);
        assert_eq!(u.as_object().unwrap().len(), 5);
        assert_eq!(u["measurement"]["status"], "not_estimated");
        let r = &e["result"];
        match id {
            "stats.doseresponse.bmd" => {
                assert_eq!(u["statistical"]["lower"], r["bmdl"]);
                assert_eq!(u["statistical"]["upper"], r["bmdu"]);
                assert_eq!(u["statistical"]["unit"], "mg/kg");
                assert_eq!(u["statistical"]["sidedness"], "one_sided_each");
            }
            "pde.parabolic.pdepe" => {
                assert_eq!(u["discretization"]["unit"], "1");
                assert_eq!(u["discretization"]["space_abs"], r["space_error_estimate"]);
                assert_eq!(u["discretization"]["time_abs"], r["time_error_estimate"]);
            }
            "control.design.lqr" => assert_eq!(u["numerical"]["scope"], "/S"),
            _ => assert_eq!(u["numerical"]["status"], "not_estimated"),
        }
    }
}
#[test]
fn profile_limits_follow_the_bound_input_only() {
    let v = compose(&example("stats.doseresponse.bmd", "compose.units.json"));
    let a = &v["steps"][0]["envelope"]["result"];
    let b = &v["steps"][1];
    let bounds = &b["dependencies"][0]["unit_transfer"]["input_statistical"];
    assert_eq!(bounds["unit"], "ug/kg");
    assert_eq!(bounds["scope"], "/dose/1");
    assert_eq!(bounds["confidence_level"], a["confidence_level"]);
    for (side, field) in [("lower", "bmdl"), ("upper", "bmdu")] {
        assert_eq!(bounds[side], a[field].as_f64().unwrap() * 1000.);
        assert_ne!(bounds[side], b["envelope"]["result"][field]);
    }
}
