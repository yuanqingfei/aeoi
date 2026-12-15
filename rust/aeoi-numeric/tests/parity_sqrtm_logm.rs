//! linalg.func.sqrtm, linalg.func.logm (spec v0.4.55, 10.83–10.84) against the 50-digit mpmath truth in
//! golden/mpmath/<op>/0.4.0 (scripts/golden/gen_golden_sqrtm_logm.py; scipy cross-check only). NOT MATLAB.
//!
//! Tolerance: ‖ΔX‖_F / ‖X_true‖_F ≤ 64·n·u (relative: sqrtm is homogeneous); ‖ΔL‖_F / max(1, ‖L_true‖_F) ≤ 64·n·u. The branch, dtype and warning are echoed
//! and checked; the residual / inverse-residual are recomputed by the conformance rule.
mod common_nf {
    use serde_json::Value;
    pub fn f(v: &Value) -> f64 {
        match v.as_str() {
            Some("Inf") => f64::INFINITY,
            Some("-Inf") => f64::NEG_INFINITY,
            Some("NaN") => f64::NAN,
            _ => v.as_f64().unwrap(),
        }
    }
}
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::path::PathBuf;

const U: f64 = f64::EPSILON / 2.0;

fn spec_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}
fn cases(op: &str) -> Vec<Value> {
    let dir = spec_root().join(format!("golden/mpmath/{op}/0.4.0"));
    let mut files: Vec<_> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    files.iter().map(|p| serde_json::from_str(&std::fs::read_to_string(p).unwrap()).unwrap()).collect()
}
fn codes(env: &Value) -> Vec<String> {
    env["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap().to_string())
        .filter(|c| c != "W.EVIDENCE.POSTCONDITION_FAILED").collect()
}
fn declared(o: &dyn aeoi_core::DynOperator) -> Vec<String> {
    let m = &o.meta().manifest;
    m["warnings"].as_array().unwrap().iter().chain(m["errors"].as_array().unwrap())
        .map(|x| x.as_str().unwrap().to_string()).collect()
}
fn write_report(op: &str, v: Value) {
    let short = op.rsplit('.').next().unwrap();
    std::fs::write(spec_root().join(format!("reports/parity-{short}.json")), serde_json::to_string_pretty(&v).unwrap() + "\n").unwrap();
}
fn mat_data(obj: &Value) -> Vec<(f64, f64)> {
    let d = obj["data"].as_array().unwrap();
    if obj["dtype"] == "c128" {
        d.iter().map(|z| (z[0].as_f64().unwrap(), z[1].as_f64().unwrap())).collect()
    } else {
        d.iter().map(|x| (common_nf::f(x), 0.0)).collect()
    }
}
fn expected_data(v: &Value) -> Vec<(f64, f64)> {
    v.as_array().unwrap().iter().map(|x| {
        if x.is_array() {
            (x[0].as_f64().unwrap(), x[1].as_f64().unwrap())
        } else {
            (x.as_f64().unwrap(), 0.0)
        }
    }).collect()
}
fn norm_fro(v: &[(f64, f64)]) -> f64 {
    // hypot accumulation: no underflow for the 1e-100-scale roots of the tiny_scale cases
    v.iter().fold(0.0f64, |acc, (a, b)| acc.hypot(a.hypot(*b)))
}
/// ‖got − want‖_F / max(floor, ‖want‖_F): floor = 1 for logm (L near 0 is limited by T − I), and the
/// smallest normal number for sqrtm, whose relative error is scale-invariant (sqrtm(cA) = √c·sqrtm(A)).
fn rel_fro(got: &[(f64, f64)], want: &[(f64, f64)], floor: f64) -> f64 {
    assert_eq!(got.len(), want.len());
    let d: Vec<(f64, f64)> = got.iter().zip(want).map(|((ar, ai), (br, bi))| (ar - br, ai - bi)).collect();
    norm_fro(&d) / norm_fro(want).max(floor)
}

#[test]
fn parity_sqrtm() {
    let op = "linalg.func.sqrtm";
    let reg = aeoi_numeric::registry();
    let o = aeoi_numeric::find(&reg, op).unwrap();
    let decl = declared(o);
    let (mut ok, mut err, mut worst) = (0, 0, 0.0f64);
    let mut fams = std::collections::BTreeMap::<String, usize>::new();
    let mut rows = Vec::new();
    for case in cases(op) {
        let fam = case["case_family"].as_str().unwrap().to_string();
        *fams.entry(fam.clone()).or_default() += 1;
        let env = o.call(&case["request"], &HostCtx::default());
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            assert!(decl.contains(&code.as_str().unwrap().to_string()), "{code} not declared");
            err += 1;
            continue;
        }
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{fam}: {}", env["error"]);
        let wc = codes(&env);
        match case.get("expect_warning") {
            Some(w) => assert_eq!(wc, vec![w.as_str().unwrap().to_string()], "{fam}: warnings {wc:?}"),
            None => assert!(wc.is_empty(), "{fam}: unexpected warnings {wc:?}"),
        }
        for c in &wc {
            assert!(decl.contains(c), "{fam}: warning {c} not declared");
        }
        let ch = &env["trust"]["checks"];
        assert_eq!(ch["residual_small"], true, "{fam}: residual_small {}", env["trust"]);
        assert_eq!(ch["all_finite"], true, "{fam}");
        let e = &case["expected"];
        let r = &env["result"];
        let want = expected_data(&e["X"]);
        let got = mat_data(&r["X"]);
        let n = e["shape"][0].as_u64().unwrap() as usize;
        assert_eq!(r["X"]["dtype"].as_str().unwrap() == "c128", e["complex_result"].as_bool().unwrap(), "{fam}: dtype");
        assert_eq!(r["singular"], e["singular"], "{fam}: singular");
        assert_eq!(r["method"], "schur_bjorck_hammarling", "{fam}: method");
        let rel = rel_fro(&got, &want, f64::MIN_POSITIVE);
        let ratio = rel / (64.0 * n as f64 * U);
        assert!(ratio <= 1.0, "{fam}: rel {rel:e}, ratio {ratio:e}");
        worst = worst.max(ratio);
        rows.push(json!({"family": fam, "rel": rel, "ratio": ratio, "residual": r["residual"]}));
        ok += 1;
    }
    assert!(ok >= 15 && err >= 4, "{ok} ok, {err} errors");
    println!("{op} parity: {ok} success + {err} error cases; worst error / tolerance {worst:.2e}");
    write_report(op, json!({"operator": op, "reference": "mpmath 50-digit Schur + triangular sqrt of the stored f64 data; scipy.linalg.sqrtm cross-check (V-11). Not MATLAB.",
        "cases": ok + err, "error_cases": err, "families": fams, "worst_error_over_tolerance": worst,
        "tolerance": "‖ΔX‖_F / ‖X_true‖_F ≤ 64·n·u (0 when X_true = 0)", "cases_detail": rows}));
}

#[test]
fn parity_logm() {
    let op = "linalg.func.logm";
    let reg = aeoi_numeric::registry();
    let o = aeoi_numeric::find(&reg, op).unwrap();
    let decl = declared(o);
    let (mut ok, mut err, mut worst) = (0, 0, 0.0f64);
    let mut fams = std::collections::BTreeMap::<String, usize>::new();
    let mut rows = Vec::new();
    for case in cases(op) {
        let fam = case["case_family"].as_str().unwrap().to_string();
        *fams.entry(fam.clone()).or_default() += 1;
        let env = o.call(&case["request"], &HostCtx::default());
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            assert!(decl.contains(&code.as_str().unwrap().to_string()), "{code} not declared");
            err += 1;
            continue;
        }
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{fam}: {}", env["error"]);
        let wc = codes(&env);
        match case.get("expect_warning") {
            Some(w) => assert_eq!(wc, vec![w.as_str().unwrap().to_string()], "{fam}: warnings {wc:?}"),
            None => assert!(wc.is_empty(), "{fam}: unexpected warnings {wc:?}"),
        }
        for c in &wc {
            assert!(decl.contains(c), "{fam}: warning {c} not declared");
        }
        let ch = &env["trust"]["checks"];
        assert_eq!(ch["inverse_consistent"], true, "{fam}: inverse_consistent {}", env["trust"]);
        assert_eq!(ch["all_finite"], true, "{fam}");
        let e = &case["expected"];
        let r = &env["result"];
        let want = expected_data(&e["L"]);
        let got = mat_data(&r["L"]);
        let n = e["shape"][0].as_u64().unwrap() as usize;
        assert_eq!(r["L"]["dtype"].as_str().unwrap() == "c128", e["complex_result"].as_bool().unwrap(), "{fam}: dtype");
        assert_eq!(r["principal"], e["principal"], "{fam}: principal");
        assert_eq!(r["exitflag"], e["exitflag"], "{fam}: exitflag");
        assert!(r["iterations"].as_u64().is_some(), "{fam}: iterations");
        assert_eq!(r["method"], "schur_inverse_scaling_squaring", "{fam}: method");
        let rel = rel_fro(&got, &want, 1.0);
        let ratio = rel / (64.0 * n as f64 * U);
        assert!(ratio <= 1.0, "{fam}: rel {rel:e}, ratio {ratio:e}");
        worst = worst.max(ratio);
        rows.push(json!({"family": fam, "rel": rel, "ratio": ratio, "iterations": r["iterations"], "residual": r["residual"]}));
        ok += 1;
    }
    assert!(ok >= 15 && err >= 5, "{ok} ok, {err} errors");
    println!("{op} parity: {ok} success + {err} error cases; worst error / tolerance {worst:.2e}");
    write_report(op, json!({"operator": op, "reference": "mpmath 50-digit Schur + inverse scaling and squaring of the stored f64 data; scipy.linalg.logm cross-check (V-11). Not MATLAB.",
        "cases": ok + err, "error_cases": err, "families": fams, "worst_error_over_tolerance": worst,
        "tolerance": "‖ΔL‖_F / max(1, ‖L_true‖_F) ≤ 64·n·u", "cases_detail": rows}));
}
