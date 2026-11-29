//! control.math.care, control.math.dare, control.design.kalman (spec v0.4.31, 10.47 – 10.49) against the
//! python-control / scipy golden cases (golden/python-control/<op>/0.4.0, scripts/golden/gen_golden_riccati.py;
//! reference solutions validated as stabilizing with residual ≤ 1e-10; scalar cases closed form). NOT MATLAB.
//! Tolerance (parity.yaml, same rule as lqr/dlqr): rel_fro ≤ 1e-10·max(1, cond/100) for X (P), 1e-9·max(1, cond/100)
//! for the gains, matched poles ≤ 1e-8·max(1, cond/100).
mod common;
use aeoi_core::HostCtx;
use common::*;
use serde_json::{json, Value};

fn cases(op: &str) -> Vec<Value> {
    let dir = spec_root().join(format!("golden/python-control/{op}/0.4.0"));
    let mut files: Vec<_> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    files.iter().map(|p| serde_json::from_str(&std::fs::read_to_string(p).unwrap()).unwrap()).collect()
}
fn relf(a: &[f64], b: &[f64]) -> f64 {
    assert_eq!(a.len(), b.len());
    let d: f64 = a.iter().zip(b).map(|(x, y)| (x - y) * (x - y)).sum::<f64>().sqrt();
    let n: f64 = b.iter().map(|y| y * y).sum::<f64>().sqrt();
    if d == 0.0 { 0.0 } else { d / n.max(f64::MIN_POSITIVE) }
}
fn cset(v: &Value) -> Vec<(f64, f64)> {
    let arr = if v.get("data").is_some() { &v["data"] } else { v };
    arr.as_array().unwrap().iter().map(|c| (f(&c[0]), f(&c[1]))).collect()
}
/// greedy nearest matching, max |Δ| / max(1, |p|)
fn poles_err(got: &[(f64, f64)], want: &[(f64, f64)]) -> f64 {
    assert_eq!(got.len(), want.len());
    let mut used = vec![false; got.len()];
    let mut worst = 0.0f64;
    for w in want {
        let (j, d) = got.iter().enumerate().filter(|(j, _)| !used[*j]).map(|(j, g)| (j, ((g.0 - w.0).powi(2) + (g.1 - w.1).powi(2)).sqrt())).fold((usize::MAX, f64::INFINITY), |b, c| if c.1 < b.1 { c } else { b });
        used[j] = true;
        worst = worst.max(d / (w.0 * w.0 + w.1 * w.1).sqrt().max(1.0));
    }
    worst
}
fn codes(env: &Value) -> Vec<String> {
    env["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap().to_string()).collect()
}

fn run(op: &str, sol: &str, gains: &[&str], poles: &str, cond: &str, post: &[&str]) {
    let reg = aeoi_control::registry();
    let o = aeoi_control::find(&reg, op).unwrap();
    let declared: Vec<String> = o.meta().manifest["warnings"].as_array().unwrap().iter().chain(o.meta().manifest["errors"].as_array().unwrap()).map(|x| x.as_str().unwrap().to_string()).collect();
    let (mut ok, mut err, mut worst) = (0, 0, 0.0f64);
    let mut rows = Vec::new();
    let mut fams = std::collections::BTreeMap::<String, usize>::new();
    for case in cases(op) {
        let fam = case["case_family"].as_str().unwrap().to_string();
        *fams.entry(fam.clone()).or_default() += 1;
        let env = o.call(&case["request"], &HostCtx::default());
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{op} {fam}: {}", env["error"]);
            assert!(declared.contains(&code.as_str().unwrap().to_string()), "{op}: {code} not declared");
            err += 1;
            continue;
        }
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{op} {fam}: {}", env["error"]);
        for c in codes(&env) {
            assert!(declared.contains(&c), "{op} {fam}: warning {c} not declared");
        }
        for k in post {
            assert!(env["trust"]["checks"][*k] == true || (env["trust"]["checks"][*k].is_null() && case["expected"]["weight_psd"] == false), "{op} {fam}: check {k} = {}", env["trust"]["checks"][*k]);
        }
        let (e, r) = (&case["expected"], &env["result"]);
        let c = (f(&e[cond]) / 100.0).max(1.0);
        let ds = relf(&fvec(&r[sol]["data"]), &fvec(&e[sol]["data"]));
        let dk = gains.iter().filter(|k| !e[**k].is_null()).map(|k| relf(&fvec(&r[*k]["data"]), &fvec(&e[*k]["data"]))).fold(0.0, f64::max);
        let dp = poles_err(&cset(&r[poles]), &cset(&e[poles]));
        let ratio = (ds / (1e-10 * c)).max(dk / (1e-9 * c)).max(dp / (1e-8 * c));
        assert!(ratio <= 1.0, "{op} {fam}: {sol} {ds:e}, gains {dk:e}, poles {dp:e} (cond {})", f(&e[cond]));
        if let Some(cm) = case.get("column_major_mistake_request") {
            let bad = o.call(cm, &HostCtx::default());
            if bad["status"] != "error" {
                let dm = relf(&fvec(&bad["result"][sol]["data"]), &fvec(&e[sol]["data"]));
                assert!(dm > 1e3 * 1e-10 * c, "{op} {fam}: the column-major request must be caught ({dm:e})");
            }
        }
        worst = worst.max(ratio);
        rows.push(json!({"family": fam, "solution_err": ds, "gain_err": dk, "pole_err": dp, "cond": e[cond], "warnings": codes(&env)}));
        ok += 1;
    }
    assert!(ok >= 10 && err >= 4, "{op}: {ok} ok, {err} errors");
    println!("{op} parity: {ok} success + {err} error cases; worst error / tolerance {worst:.2e}");
    let short = op.rsplit('.').next().unwrap();
    std::fs::write(spec_root().join(format!("reports/parity-{short}.json")), serde_json::to_string_pretty(&json!({
        "operator": op, "reference": "python-control 0.10.2 / scipy (validated: stabilizing, residual ≤ 1e-10); scalar cases closed form at 50 digits. Not MATLAB.",
        "cases": ok + err, "error_cases": err, "families": fams, "worst_error_over_tolerance": worst,
        "tolerance": format!("{sol}: rel_fro ≤ 1e-10·max(1, {cond}/100); gains {gains:?}: 1e-9·max(1, {cond}/100); {poles}: matched, 1e-8·max(1, {cond}/100)"),
        "cases_detail": rows})).unwrap() + "\n").unwrap();
}

#[test]
fn parity_care() {
    run("control.math.care", "X", &["K"], "L", "cond_X", &["X_psd", "closed_loop_stable", "residual_small"]);
}
#[test]
fn parity_dare() {
    run("control.math.dare", "X", &["K"], "L", "cond_X", &["X_psd", "closed_loop_stable", "residual_small"]);
}
#[test]
fn parity_kalman() {
    run("control.design.kalman", "P", &["L", "M", "Z"], "poles", "cond_P", &["P_psd", "estimator_stable", "residual_small"]);
}
