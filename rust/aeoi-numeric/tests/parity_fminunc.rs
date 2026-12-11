//! optim.local.fminunc (spec v0.4.50, 10.78) against the local minimiser x* computed by mpmath (Newton on the
//! gradient at 40 digits; scipy BFGS as V-11 cross-check). Each case carries the distance to x* a correct run must
//! meet, derived in the generator from H* and the effective gradient threshold. Golden:
//! golden/mpmath/optim.local.fminunc/0.4.0. Not MATLAB.
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::path::PathBuf;

fn spec_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}
fn fv(v: &Value) -> Vec<f64> {
    v.as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect()
}

#[test]
fn parity_fminunc() {
    let op_id = "optim.local.fminunc";
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, op_id).unwrap();
    let dir = spec_root().join(format!("golden/mpmath/{op_id}/0.4.0"));
    let mut files: Vec<_> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    let (mut n, mut n_err, mut worst) = (0, 0, 0.0f64);
    let mut rows = Vec::new();
    for p in &files {
        let case: Value = serde_json::from_str(&std::fs::read_to_string(p).unwrap()).unwrap();
        let fam = case["case_family"].as_str().unwrap().to_string();
        let env = op.call(&case["request"], &HostCtx::default());
        n += 1;
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            n_err += 1;
            continue;
        }
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{fam}: {}", env["error"]);
        let x = &case["expected"];
        let r = &env["result"];
        let got = fv(&r["x"]);
        let xs = fv(&x["x_star"]);
        let d = got.iter().zip(&xs).fold(0.0f64, |m, (a, b)| m.max((a - b).abs()));
        let bound = x["x_tolerance"].as_f64().unwrap();
        assert!(d <= bound, "{fam}: ‖x − x*‖∞ = {d:.2e} > {bound:.2e} ({got:?} vs {xs:?})");
        let tg = x["gradient_threshold"].as_f64().unwrap();
        let rt = r["tolerances"]["gradient_threshold"].as_f64().unwrap();
        assert!((rt - tg).abs() <= 1e-9 * tg, "{fam}: gradient threshold {rt} vs {tg} (‖∇f(x0)‖∞ is the AD gradient)");
        match case.get("expect_postcondition_failed") {
            Some(pf) => assert_eq!(&env["receipt"]["evidence"]["failed"], pf, "{fam}"),
            None => assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{fam}: {}", env["warnings"]),
        }
        let codes: Vec<&str> = env["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap()).filter(|c| *c != "W.EVIDENCE.POSTCONDITION_FAILED").collect();
        match case.get("expect_warning").and_then(|v| v.as_str()) {
            Some(w) => assert!(codes.contains(&w), "{fam}: expected {w}, got {codes:?}"),
            None => assert!(codes.is_empty(), "{fam}: unexpected {codes:?}"),
        }
        worst = worst.max(d / bound);
        rows.push(json!({"family": fam, "x_error": d, "x_tolerance": bound, "iterations": r["iterations"], "evaluations": r["evaluations"]}));
    }
    assert!(n >= 12 && n_err >= 4, "{n} cases, {n_err} errors");
    println!("{op_id} parity: {n} cases ({n_err} errors); worst ‖x − x*‖∞ / tolerance {worst:.2e}");
    let report = json!({op_id: {"cases": n, "error_cases": n_err, "worst_x_error_over_tolerance": worst, "cases_detail": rows},
        "reference": "mpmath 40 digits: Newton on ∇f = 0 (mp.diff), from scipy BFGS's answer; scipy BFGS within 1e-4 as V-11. Not MATLAB.",
        "tolerance": "‖x − x*‖∞ ≤ 4‖H*⁻¹‖∞·tol_g + 1e-9(1 + ‖x*‖∞), tol_g = optimality_tolerance·max(1, ‖∇f(x0)‖∞); degenerate and saddle cases carry their own bound"});
    std::fs::write(spec_root().join("reports/parity-fminunc.json"), serde_json::to_string_pretty(&report).unwrap() + "\n").unwrap();
}
