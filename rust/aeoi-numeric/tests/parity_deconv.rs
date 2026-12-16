//! fit.poly.deconv (spec v0.4.60, 10.89) against exact rational polynomial long division.
//! Golden: golden/python-control/fit.poly.deconv/0.4.0 (scripts/golden/gen_golden_residue_deconv.py).
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::path::PathBuf;

fn root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}

fn fvec(o: &Value) -> Vec<f64> {
    o["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect()
}

fn plain_f(v: &Value) -> Vec<f64> {
    v.as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect()
}

#[test]
fn parity_deconv() {
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, "fit.poly.deconv").unwrap();
    let dir = root().join("golden/python-control/fit.poly.deconv/0.4.0");
    let mut files: Vec<_> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    let mut cases = 0usize;
    let mut errors = 0usize;
    let mut worst = 0.0f64;
    for p in files {
        let case: Value = serde_json::from_str(&std::fs::read_to_string(&p).unwrap()).unwrap();
        let fam = case["case_family"].as_str().unwrap();
        let env = op.call(&case["request"], &HostCtx::default());
        cases += 1;
        if let Some(code) = case.get("expected_error") {
            assert_eq!(env["status"], "error", "{fam}: {env}");
            assert_eq!(env["error"]["code"], *code, "{fam}: {}", env["error"]);
            errors += 1;
            continue;
        }
        let want_warnings = case.get("expected_warnings").and_then(|w| w.as_array()).cloned().unwrap_or_default();
        let warned = !want_warnings.is_empty();
        let got_w: Vec<&str> = env["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap()).collect();
        for w in &want_warnings {
            assert!(got_w.contains(&w.as_str().unwrap()), "{fam}: expected warning {w}, got {got_w:?}");
        }
        assert_eq!(env["status"], if warned { "ok_with_warnings" } else { "ok" }, "{fam}: {} {}", env["error"], env["warnings"]);
        assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{fam}");
        assert_eq!(env["trust"]["checks"]["reconstruction_small"], true, "{fam}: {}", env["trust"]);
        assert_eq!(env["trust"]["checks"]["all_finite"], true, "{fam}");
        let q = fvec(&env["result"]["q"]);
        let r = fvec(&env["result"]["r"]);
        let qr = plain_f(&case["expected"]["q_ref"]);
        let rr = plain_f(&case["expected"]["r_ref"]);
        assert_eq!(q.len(), qr.len(), "{fam}: q length");
        assert_eq!(r.len(), rr.len(), "{fam}: r length");
        for (got, want) in q.iter().zip(&qr).chain(r.iter().zip(&rr)) {
            let e = (got - want).abs() / (1e-9 * want.abs().max(1.0));
            assert!(e <= 1.0, "{fam}: {got} vs {want}");
            worst = worst.max(e);
        }
    }
    let report = json!({
        "operator": "fit.poly.deconv",
        "cases": cases,
        "error_cases": errors,
        "worst_value_error_over_tolerance": worst,
        "reference": "exact rational polynomial long division of the stored f64 coefficients, verified by exact reconstruction; not MATLAB",
        "tolerance": "q/r ≤ 1e-9·max(1, |ref|); reconstruction_small and all_finite true"
    });
    std::fs::write(root().join("reports/parity-deconv.json"), serde_json::to_string_pretty(&report).unwrap() + "\n").unwrap();
    println!("fit.poly.deconv parity: {cases} cases ({errors} errors); worst error/tolerance {worst:.2e}");
}
