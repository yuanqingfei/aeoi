//! optim.linear.intlinprog (spec v0.4.59, 10.87) against scipy.optimize.milp (HiGHS) and
//! brute-force enumeration cross-checks. Golden: golden/python-control/optim.linear.intlinprog/0.4.0
//! (scripts/golden/gen_golden_intlinprog.py). Not MATLAB.
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::path::PathBuf;

fn root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}

fn data_vec(o: &Value) -> Vec<f64> {
    o["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect()
}

fn dot(a: &[f64], x: &[f64]) -> f64 {
    a.iter().zip(x).map(|(p, q)| p * q).sum()
}

#[test]
fn parity_intlinprog() {
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, "optim.linear.intlinprog").unwrap();
    let dir = root().join("golden/python-control/optim.linear.intlinprog/0.4.0");
    let mut files: Vec<_> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    let mut cases = 0usize;
    let mut errors = 0usize;
    let mut limits = 0usize;
    let mut worst = 0.0f64;
    let mut families: BTreeMap<String, usize> = BTreeMap::new();
    for p in files {
        let case: Value = serde_json::from_str(&std::fs::read_to_string(&p).unwrap()).unwrap();
        let fam = case["case_family"].as_str().unwrap().to_string();
        *families.entry(fam.clone()).or_default() += 1;
        cases += 1;
        let env = op.call(&case["request"], &HostCtx::default());
        if let Some(code) = case.get("expected_error") {
            assert_eq!(env["status"], "error", "{fam}: {env}");
            assert_eq!(env["error"]["code"], *code, "{fam}: {}", env["error"]);
            errors += 1;
            continue;
        }
        let expected = &case["expected"];
        let opt = expected["optimal"].as_bool().expect("expected.optimal");
        if let Some(w) = case.get("expect_warning") {
            assert!(env["warnings"].as_array().unwrap().iter().any(|x| x["code"] == *w), "{fam}: expected warning {w}, got {}", env["warnings"]);
        }
        if opt {
            let status = env["status"].as_str().unwrap();
            assert!(status == "ok" || (status == "ok_with_warnings" && case.get("expect_warning").is_some()), "{fam}: {} {}", env["error"], env["warnings"]);
            assert_eq!(env["result"]["optimal"], true, "{fam}");
            assert_eq!(env["trust"]["checks"]["proven_optimal"], true, "{fam}: {}", env["trust"]);
            assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{fam}");
            let f = data_vec(&case["request"]["f"]);
            let x = data_vec(&env["result"]["x"]);
            let fx = dot(&f, &x);
            let fval = env["result"]["fval"].as_f64().unwrap();
            let self_err = (fval - fx).abs() / (1e-9 * fval.abs().max(1.0));
            assert!(self_err <= 1.0, "{fam}: fval {fval} vs fᵀx {fx}");
            let tv = expected["fval_opt"].as_f64().unwrap();
            let err = (fval - tv).abs() / (1e-9 * tv.abs().max(1.0));
            assert!(err <= 1.0, "{fam}: fval {fval} vs scipy {tv}");
            worst = worst.max(err.max(self_err));
        } else {
            limits += 1;
            assert_eq!(env["status"], "ok_with_warnings", "{fam}: {}", env["error"]);
            assert_eq!(env["result"]["optimal"], false, "{fam}");
            assert_eq!(env["trust"]["checks"]["proven_optimal"], false, "{fam}");
            assert_eq!(env["trust"]["checks"]["primal_feasible"], true, "{fam}: {}", env["trust"]);
            assert_eq!(env["trust"]["checks"]["integer_feasible"], true, "{fam}: {}", env["trust"]);
            assert_eq!(env["receipt"]["evidence"]["claim"], "unverified", "{fam}");
            assert!(env["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.EVIDENCE.POSTCONDITION_FAILED"), "{fam}: {}", env["warnings"]);
            if let Some(reason) = expected.get("limit_reason") {
                assert_eq!(env["trust"]["convergence"]["reason"], *reason, "{fam}");
            }
        }
    }
    let report = json!({
        "operator": "optim.linear.intlinprog",
        "cases": cases,
        "error_cases": errors,
        "limit_cases": limits,
        "families": families,
        "worst_fval_error_over_tolerance": worst,
        "reference": "scipy.optimize.milp (HiGHS) mip_rel_gap=0, brute-force enumeration cross-checks; not MATLAB",
        "tolerance": "fval vs the golden optimum ≤ 1e-9·max(1, |f*|); limit cases: optimal=false, claim unverified, x feasible and integer"
    });
    std::fs::write(
        root().join("reports/parity-intlinprog.json"),
        serde_json::to_string_pretty(&report).unwrap() + "\n",
    )
    .unwrap();
    println!("optim.linear.intlinprog parity: {cases} cases ({errors} errors, {limits} limits); worst fval error / tolerance {worst:.2e}");
}
