//! stats.doseresponse.bmd (spec v0.5.3, 10.97) against the independent SciPy golden reference.
//! Not BMDS output and not MATLAB.
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::path::PathBuf;

fn spec_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}

fn cases(op: &str) -> Vec<Value> {
    let dir = spec_root().join(format!("golden/mpmath/{op}/0.4.0"));
    let mut files: Vec<_> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    files.iter().map(|p| serde_json::from_str(&std::fs::read_to_string(p).unwrap()).unwrap()).collect()
}

fn write_report(name: &str, v: Value) {
    std::fs::write(spec_root().join(format!("reports/parity-{name}.json")), serde_json::to_string_pretty(&v).unwrap() + "\n").unwrap();
}

fn rel(got: f64, want: f64) -> f64 {
    (got - want).abs() / want.abs().max(1.0)
}

#[test]
fn parity_bmd() {
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, "stats.doseresponse.bmd").unwrap();
    let (mut n, mut n_err, mut worst) = (0usize, 0usize, 0.0f64);
    let mut rows = Vec::new();
    for case in cases("stats.doseresponse.bmd") {
        let fam = case["case_family"].as_str().unwrap();
        let env = op.call(&case["request"], &HostCtx::default());
        n += 1;
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            n_err += 1;
            rows.push(json!({"family": fam, "error": code}));
            continue;
        }
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{fam}: {} {}", env["error"], env["warnings"]);
        let e = &case["expected"];
        let r = &env["result"];
        assert_eq!(r["selected_model"], e["selected_model"], "{fam}");
        assert_eq!(r["direction"], e["direction"], "{fam}");
        let bmd = r["bmd"].as_f64().unwrap();
        let want = e["bmd"].as_f64().unwrap();
        let eb = rel(bmd, want) / 1e-6;
        assert!(eb <= 1.0, "{fam}: bmd {bmd} vs {want} (error/tol {eb})");
        let mut worst_ci = 0.0f64;
        for key in ["bmdl", "bmdu"] {
            match (r[key].as_f64(), e[key].as_f64()) {
                (Some(got), Some(w)) => {
                    let t = rel(got, w) / 1e-3;
                    assert!(t <= 1.0, "{fam}: {key} {got} vs {w} (error/tol {t})");
                    worst_ci = worst_ci.max(t);
                }
                (None, None) => {}
                (got, w) => panic!("{fam}: {key} got {got:?} vs want {w:?}"),
            }
        }
        assert_eq!(env["trust"]["checks"]["bmd_found"], true, "{fam}");
        assert_eq!(env["trust"]["checks"]["all_finite"], true, "{fam}");
        if let Some(w) = case.get("expected_warning") {
            let codes: Vec<&str> = env["warnings"].as_array().unwrap().iter().filter_map(|w| w["code"].as_str()).collect();
            assert!(codes.contains(&w.as_str().unwrap()), "{fam}: warnings {codes:?}");
            assert_eq!(r["bmd_within_observed_range"], false, "{fam}");
        }
        worst = worst.max(eb).max(worst_ci);
        rows.push(json!({"family": fam, "bmd_error_over_tol": eb, "ci_error_over_tol": worst_ci}));
    }
    println!("stats.doseresponse.bmd parity: {n} cases ({n_err} errors); worst error/tolerance {worst:.2e}");
    write_report("bmd", json!({"cases": n, "error_cases": n_err, "worst_error_over_tolerance": worst, "cases_detail": rows,
        "reference": "independent SciPy implementation of BMDS continuous definitions; NOT BMDS/MATLAB output; fastbmdR source cross-check only"}));
}
