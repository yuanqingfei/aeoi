//! calculus.quadrature.integral2 (spec v0.4.47, 10.74) against analytic values cross-checked by nested
//! mpmath.quad at 30 digits (or nested mpmath alone); scipy dblquad is a V-11 cross-check in the generator. Not MATLAB.
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::path::PathBuf;

fn spec_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}

#[test]
fn parity_integral2() {
    let op_id = "calculus.quadrature.integral2";
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, op_id).unwrap();
    let dir = spec_root().join(format!("golden/mpmath/{op_id}/0.4.0"));
    let mut files: Vec<_> = std::fs::read_dir(dir).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    let (mut n, mut n_err, mut worst, mut worst_est) = (0, 0, 0.0f64, 0.0f64);
    let mut rows = Vec::new();
    for p in files {
        let case: Value = serde_json::from_str(&std::fs::read_to_string(&p).unwrap()).unwrap();
        let fam = case["case_family"].as_str().unwrap().to_string();
        let env = op.call(&case["request"], &HostCtx::default());
        n += 1;
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            n_err += 1;
            continue;
        }
        assert_eq!(env["status"], "ok", "{fam}: {} {}", env["error"], env["trust"]);
        let x = &case["expected"];
        let v = env["result"]["value"].as_f64().unwrap();
        let t = x["value_true"].as_f64().unwrap();
        let tol = x["abs_tol"].as_f64().unwrap().max(x["rel_tol"].as_f64().unwrap() * t.abs());
        let floor = 8.0 * f64::EPSILON * t.abs();
        let e = (v - t).abs() / tol.max(floor);
        assert!(e <= 1.0, "{fam}: {v:e} vs {t:e} (tolerance {tol:e})");
        let est = env["result"]["error_estimate"].as_f64().unwrap();
        // the estimate may be pessimistic, but must not understate the actual error by more than 10x
        let miss = (v - t).abs() / (est.max(floor) * 10.0);
        assert!(miss <= 1.0, "{fam}: error estimate {est:e} misses the actual error {:e}", (v - t).abs());
        for c in env["trust"]["checks"].as_array().into_iter().flatten() {
            if c["id"] == "tolerance_met" {
                assert_eq!(c["passed"], true, "{fam}: tolerance_met false on a case the reference solves");
            }
        }
        worst = worst.max(e);
        worst_est = worst_est.max(miss);
        rows.push(json!({"family": fam, "error_over_tolerance": e, "actual_over_10x_estimate": miss, "evaluations": env["result"]["evaluations"]}));
    }
    println!("{op_id} parity: {n} cases ({n_err} errors); worst error / tolerance {worst:.2e}; worst actual / (10·estimate) {worst_est:.2e}");
    let report = json!({op_id: {"cases": n, "error_cases": n_err, "worst_error_over_tolerance": worst, "worst_actual_over_10x_estimate": worst_est, "cases_detail": rows},
        "reference": "analytic values cross-checked by nested mpmath.quad at 30 digits, or nested mpmath.quad alone; scipy dblquad cross-check in the generator. Not MATLAB.",
        "tolerance": "|I − I*| ≤ max(abs_tol, rel_tol·|I*|, 8ε|I*|), and the reported error estimate ≥ the actual error / 10"});
    std::fs::write(spec_root().join("reports/parity-integral2.json"), serde_json::to_string_pretty(&report).unwrap() + "\n").unwrap();
}
