use aeoi_core::HostCtx;
use aeoi_ops::{composition::run, registry};
use serde_json::{json, Value};
fn plan(name: &str) -> Value {
    let p = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../examples")
        .join(name);
    serde_json::from_slice(&std::fs::read(p).unwrap()).unwrap()
}
fn execute(q: &Value) -> Value {
    run(&registry(), &HostCtx::default(), q)
}

#[test]
fn lqr_step_and_replay() {
    let mut q = plan("control.design.lqr/compose.step.json");
    let v = execute(&q);
    assert_eq!(v["status"], "ok", "{v}");
    let s = &v["steps"][1];
    let dep = &s["dependencies"][0];
    assert_eq!(dep["from"], "/K");
    assert_eq!(dep["to"], "/system/A");
    assert_eq!(dep["source_chain"], v["steps"][0]["chain"]);
    assert_eq!(s["arguments"]["system"]["A"]["data"][2], -1.);
    assert_eq!(
        s["envelope"]["result"]["y"]["value"]["shape"],
        json!([1, 1, 17])
    );
    assert_eq!(v["effective_claim"], "verified");
    q["expected_chain"] = v["chain"].clone();
    q["steps"][1]["bindings"][0]["expected_result"] = dep["fingerprint"]["result"].clone();
    assert_eq!(execute(&q)["status"], "ok");
    q["steps"][1]["arguments"]["time"]["t_final"] = json!(5);
    assert_eq!(execute(&q)["error"]["code"], "chain_mismatch");
    q["steps"][0]["arguments"]["Q"]["data"][0] = json!(2);
    assert_eq!(execute(&q)["error"]["code"], "source_mismatch");
}

#[test]
fn guard_descendants_and_recheck_only_the_prescribed_scalar() {
    let mut q = plan("pde.parabolic.pdepe/compose.blocked.json");
    for path in ["/u", "/u/data", "/u/data/11", "/u/data/12"] {
        q["steps"][1]["bindings"][0]["from"] = json!(path);
        let v = execute(&q);
        assert_eq!(v["error"]["code"], "unreliable_source", "{v}");
        assert_eq!(v["steps"].as_array().unwrap().len(), 1);
    }
    let mut q = plan("pde.parabolic.pdepe/compose.boundary.json");
    let v = execute(&q);
    assert_eq!(v["status"], "ok", "{v}");
    assert_eq!(v["steps"][0]["effective_claim"], "unverified");
    let s = &v["steps"][1];
    let proof = &s["dependencies"][0]["recheck"];
    assert_eq!(proof["coverage"], "full");
    assert_eq!(proof["scope"], "/u/data/11");
    assert_eq!(s["arguments"]["limits"][0], 0.);
    assert_eq!(s["envelope"]["result"]["value"], 0.5);
    assert_eq!(s["input_claim"], "verified");
    q["steps"][1]["bindings"][0]["from"] = json!("/u/data/12");
    assert_eq!(execute(&q)["error"]["code"], "recheck_failed");
    q["steps"][1]["bindings"][0]["recheck"] = json!("trust_me");
    assert_eq!(execute(&q)["error"]["code"], "invalid_plan");
}

#[test]
fn non_overlapping_field_does_not_erase_the_upstream_claim() {
    let mut q = plan("pde.parabolic.pdepe/compose.blocked.json");
    q["steps"][1]["bindings"][0]["from"] = json!("/x/0");
    q["steps"]
        .as_array_mut()
        .unwrap()
        .push(json!({"operator":"calculus.quadrature.integral",
        "arguments":{"limits":[null,1],"expression":"x"},
        "bindings":[{"source":1,"from":"/value","to":"/limits/0"}]}));
    let v = execute(&q);
    assert_eq!(v["status"], "ok", "{v}");
    assert_eq!(v["steps"][2]["arguments"]["limits"][0], 0.5);
    assert_eq!(v["effective_claim"], "unverified");
    q["steps"][0]["arguments"] = plan("pde.parabolic.pdepe/request.robin.json");
    let sampled = execute(&q);
    assert_eq!(sampled["steps"][2]["input_claim"], "spot_checked");
}

#[test]
fn reject_forged_or_ambiguous_bindings() {
    let mut q = plan("control.design.lqr/compose.step.json");
    let original = q["steps"][1]["bindings"][0].clone();
    for (key, value, code) in [
        ("source", json!(1), "invalid_source"),
        ("from", json!("/missing"), "missing_field"),
        ("from", json!("/K~2"), "invalid_pointer"),
        ("from", json!("/S"), "invalid_transform"),
        ("claim", json!("verified"), "invalid_plan"),
    ] {
        let mut b = original.clone();
        b[key] = value;
        q["steps"][1]["bindings"][0] = b;
        assert_eq!(execute(&q)["error"]["code"], code);
    }
    q["steps"][1]["bindings"] = json!([original, original]);
    assert_eq!(execute(&q)["error"]["code"], "overlapping_targets");
    q["steps"][1]["bindings"] = json!([original]);
    q["steps"][1]["arguments"]["system"]["A"] = json!(42);
    assert_eq!(execute(&q)["error"]["code"], "target_not_placeholder");
    let restricted: Vec<_> = registry()
        .into_iter()
        .filter(|op| op.meta().id != "control.design.lqr")
        .collect();
    assert_eq!(
        run(&restricted, &HostCtx::default(), &q)["error"]["code"],
        "unknown_operator"
    );
    q["steps"][0]["arguments"]["exec"] = json!({"dry_run":true});
    assert_eq!(execute(&q)["error"]["code"], "step_failed");
}

#[test]
fn cli_stops_before_a_consumer_of_an_unreliable_solution() {
    let path = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../examples/pde.parabolic.pdepe/compose.blocked.json");
    let run = std::process::Command::new(env!("CARGO_BIN_EXE_aeoi-call"))
        .arg("compose").arg(path).output().unwrap();
    assert_eq!(run.status.code(), Some(1));
    let trace: Value = serde_json::from_slice(&run.stdout).unwrap();
    assert_eq!(trace["error"]["code"], "unreliable_source");
    assert_eq!(trace["error"]["step"], 1);
    assert_eq!(trace["steps"].as_array().unwrap().len(), 1);
}

fn hilbert(n: usize) -> Value {
    let d: Vec<f64> = (0..n * n).map(|k| 1. / ((k / n + k % n + 1) as f64)).collect();
    json!({"dtype":"f64","shape":[n,n],"data":d})
}

fn inv_norm(a: Value, target: Option<f64>) -> Value {
    let mut args = json!({"A": a});
    if let Some(t) = target {
        args["target_relative_error"] = json!(t);
    }
    execute(&json!({"steps":[{"operator":"linalg.matrix.inv","arguments":args},
        {"operator":"linalg.matrix.norm","arguments":{"x":null},"bindings":[{"source":0,"from":"/X","to":"/x"}]}]}))
}

/// CP-8 and CP-9 (P10.1 finding A): the inverse of the 12 x 12 Hilbert matrix is off by 7e-6.
#[test]
fn accuracy_target_gates_the_consumer() {
    let bad = inv_norm(hilbert(12), Some(1e-8));
    assert_eq!(bad["error"]["code"], "accuracy_violated", "{bad}");
    assert_eq!(bad["steps"].as_array().unwrap().len(), 1);
    assert_eq!(bad["notices"][0]["accuracy"], "violated");
    assert_eq!(bad["steps"][0]["envelope"]["receipt"]["evidence"]["claim"], "verified");
    // Without a target nothing is blocked, but the source warning now reaches the top level.
    let plain = inv_norm(hilbert(12), None);
    assert_eq!(plain["effective_claim"], "verified");
    assert_eq!(plain["notices"], json!([{"step":0,"operator":"linalg.matrix.inv","warnings":["W.NUMERICAL.ILL_CONDITIONED"]}]));
    let met = inv_norm(hilbert(12), Some(1e-3));
    assert_eq!(met["effective_claim"], "verified");
    assert!(met["notices"][0].get("accuracy").is_none());
    // Over the 128 size cap: undecided, so it runs but cannot be better than unchecked.
    let n = 129;
    let eye: Vec<f64> = (0..n * n).map(|k| if k / n == k % n { 1. } else { 0. }).collect();
    let open = inv_norm(json!({"dtype":"f64","shape":[n,n],"data":eye}), Some(1e-8));
    assert_eq!(open["status"], "ok");
    assert_eq!(open["effective_claim"], "unchecked");
    assert_eq!(open["steps"][0]["effective_claim"], "verified");
    assert_eq!(open["notices"][0]["accuracy"], "inconclusive");
}

/// The verdict covers its own field and everything above or below it, not siblings.
#[test]
fn accuracy_gate_follows_the_assessed_field() {
    let plan = |from: &str| json!({"steps":[
        {"operator":"linalg.matrix.inv","arguments":{"A":hilbert(12),"target_relative_error":1e-8}},
        {"operator":"calculus.quadrature.integral","arguments":{"limits":[0,null],"expression":"x"},
         "bindings":[{"source":0,"from":from,"to":"/limits/1"}]}]});
    assert_eq!(execute(&plan("/X/data/0"))["error"]["code"], "accuracy_violated");
    let v = execute(&json!({"steps":[{"operator":"linalg.matrix.inv","arguments":{"A":hilbert(12)}}]}));
    let sibling = v["steps"][0]["envelope"]["result"].as_object().unwrap().iter()
        .find(|(k, x)| *k != "X" && x.is_number()).map(|(k, _)| format!("/{k}"));
    if let Some(s) = sibling {
        assert_eq!(execute(&plan(&s))["status"], "ok", "{s}");
    }
}
