//! stats.regression.fitlm (spec v0.4.57, 10.86) against the 60-digit mpmath truth in
//! golden/mpmath/stats.regression.fitlm/0.4.0 (scripts/golden/gen_golden_fitlm.py), cross-checked in
//! the generator against numpy/scipy. NOT MATLAB.
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::path::PathBuf;

fn spec_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}

fn fv(v: &Value) -> Vec<f64> {
    match v {
        Value::Array(a) => a
            .iter()
            .map(|x| {
                x.as_f64().unwrap_or(match x.as_str() {
                    Some("Inf") => f64::INFINITY,
                    Some("-Inf") => f64::NEG_INFINITY,
                    _ => f64::NAN,
                })
            })
            .collect(),
        Value::Object(o) => fv(&o["data"]),
        x => vec![x.as_f64().unwrap_or(match x.as_str() {
            Some("Inf") => f64::INFINITY,
            Some("-Inf") => f64::NEG_INFINITY,
            _ => f64::NAN,
        })],
    }
}

fn rel(fam: &str, what: &str, g: &[f64], w: &[f64], floor: f64) -> f64 {
    assert_eq!(g.len(), w.len(), "{fam}: {what} length");
    let mut e = 0.0f64;
    for (k, (a, b)) in g.iter().zip(w).enumerate() {
        if !b.is_finite() {
            assert!(a.is_nan() && b.is_nan() || a == b, "{fam}: {what}[{k}] {a} vs {b}");
            continue;
        }
        e = e.max((a - b).abs() / b.abs().max(floor));
    }
    e
}

fn fvals(v: &Value) -> Vec<f64> {
    fv(v)
}

#[test]
fn parity_fitlm() {
    let op_id = "stats.regression.fitlm";
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, op_id).unwrap();
    let dir = spec_root().join(format!("golden/mpmath/{op_id}/0.4.0"));
    let mut files: Vec<_> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    let (mut n, mut n_err) = (0usize, 0usize);
    let mut worst: std::collections::BTreeMap<&str, f64> = Default::default();
    let mut families = std::collections::BTreeMap::<String, usize>::new();
    for p in &files {
        let case: Value = serde_json::from_str(&std::fs::read_to_string(p).unwrap()).unwrap();
        let fam = case["case_family"].as_str().unwrap().to_string();
        *families.entry(fam.clone()).or_default() += 1;
        let env = op.call(&case["request"], &HostCtx::default());
        n += 1;
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            n_err += 1;
            continue;
        }
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{fam}: {}", env["error"]);
        let (x, r) = (&case["expected"], &env["result"]);
        let req = &case["request"];
        let ys = fvals(&req["y"]);
        let xv = fvals(&req["X"]);
        let xshape = req["X"]["shape"].as_array().unwrap();
        let (_, ncol) = if xshape.len() == 1 {
            (xshape[0].as_u64().unwrap() as usize, 1)
        } else {
            (xshape[0].as_u64().unwrap() as usize, xshape[1].as_u64().unwrap() as usize)
        };
        let intercept = req.get("intercept").and_then(|v| v.as_bool()).unwrap_or(true);
        let rows: Vec<usize> = (0..ys.len())
            .filter(|&i| ys[i].is_finite() && (0..ncol).all(|j| xv[i * ncol + j].is_finite()))
            .collect();
        let p_est = ncol + intercept as usize;
        let v: Vec<f64> = rows
            .iter()
            .flat_map(|&i| {
                let mut row = Vec::with_capacity(p_est);
                if intercept {
                    row.push(1.0);
                }
                row.extend_from_slice(&xv[i * ncol..(i + 1) * ncol]);
                row
            })
            .collect();
        let d: Vec<f64> = (0..p_est)
            .map(|j| rows.iter().enumerate().map(|(k, _)| v[k * p_est + j] * v[k * p_est + j]).sum::<f64>().sqrt())
            .collect();
        let bg = fvals(&r["b"]);
        let bw = fvals(&x["b"]);
        let (num, den) = (
            (0..p_est).map(|j| (d[j] * (bg[j] - bw[j])).powi(2)).sum::<f64>().sqrt(),
            (0..p_est).map(|j| (d[j] * bw[j]).powi(2)).sum::<f64>().sqrt(),
        );
        let eb = if den == 0.0 { (bg.iter().zip(&bw).map(|(a, b)| (a - b).powi(2)).sum::<f64>()).sqrt() } else { num / den };
        let tol_b = 1e-12f64.max(10.0 * env["trust"]["error_estimate"]["Db_rel_forward_2"].as_f64().unwrap());
        assert!(eb <= tol_b, "{fam}: b off by {eb:.2e} (bound {tol_b:.2e})");
        *worst.entry("b").or_default() = worst.get("b").copied().unwrap_or(0.0).max(eb);
        assert_eq!(r["terms"], x["terms"], "{fam}: terms");
        assert_eq!(r["has_intercept"], x["has_intercept"], "{fam}: has_intercept");
        assert_eq!(r["dof"], x["dof"], "{fam}: dof");
        assert_eq!(r["n_parameters"], x["n_parameters"], "{fam}: n_parameters");
        assert_eq!(r["rows_used"], x["rows_used"], "{fam}: rows_used");
        assert_eq!(r["skipped_rows"], x["skipped_rows"], "{fam}: skipped_rows");
        let unresolved = case.get("expect_postcondition_failed").is_some();
        let codes: Vec<&str> = env["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap()).collect();
        let non_post: Vec<&str> = codes.iter().copied().filter(|c| *c != "W.EVIDENCE.POSTCONDITION_FAILED").collect();
        match case.get("expect_warning").and_then(|v| v.as_str()) {
            Some(w) => assert_eq!(non_post, vec![w], "{fam}: warnings {codes:?}"),
            None => assert!(non_post.is_empty(), "{fam}: unexpected warnings {codes:?}"),
        }
        if unresolved {
            assert_eq!(env["trust"]["checks"]["statistics_resolved"], false, "{fam}");
            assert_eq!(env["receipt"]["evidence"]["claim"], "unverified", "{fam}");
            assert!(codes.contains(&"W.EVIDENCE.POSTCONDITION_FAILED"), "{fam}: missing postcondition warning");
            continue;
        }
        assert!(!codes.contains(&"W.EVIDENCE.POSTCONDITION_FAILED"), "{fam}: unexpected postcondition warning");
        let stat_tol = x.get("stat_tolerance").and_then(|v| v.as_f64()).unwrap_or(1e-9);
        let checks: [(&str, Vec<f64>, Vec<f64>, f64, f64); 11] = [
            ("std_errors", fvals(&r["std_errors"]), fvals(&x["std_errors"]), stat_tol.max(1e-9), 1e-300),
            ("t", fvals(&r["t"]), fvals(&x["t"]), stat_tol.max(1e-9), 1e-300),
            ("p_values", fvals(&r["p_values"]), fvals(&x["p_values"]), stat_tol.max(1e-8), 1e-300),
            ("r_squared", fvals(&r["r_squared"]), fvals(&x["r_squared"]), stat_tol.max(1e-9), 1.0),
            ("adjusted_r_squared", fvals(&r["adjusted_r_squared"]), fvals(&x["adjusted_r_squared"]), stat_tol.max(1e-9), 1.0),
            ("rmse", fvals(&r["rmse"]), fvals(&x["rmse"]), stat_tol.max(1e-9), 1e-300),
            ("sse", fvals(&r["sse"]), fvals(&x["sse"]), stat_tol.max(1e-9), 1e-300),
            ("sst", fvals(&r["sst"]), fvals(&x["sst"]), stat_tol.max(1e-9), 1e-300),
            ("ssr", fvals(&r["ssr"]), fvals(&x["ssr"]), stat_tol.max(1e-9), 1e-300),
            ("f_statistic", fvals(&r["f_statistic"]), fvals(&x["f_statistic"]), stat_tol.max(1e-9), 1e-300),
            ("f_p_value", fvals(&r["f_p_value"]), fvals(&x["f_p_value"]), stat_tol.max(1e-8), 1e-300),
        ];
        for (what, g, w, tol, floor) in checks.iter() {
            let e = rel(&fam, what, g, w, *floor);
            assert!(e <= *tol, "{fam}: {what} off by {e:.2e} > {tol:.2e}");
            *worst.entry(*what).or_default() = worst.get(*what).copied().unwrap_or(0.0).max(e);
        }
        assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{fam}: {}", env["warnings"]);
    }
    assert!(n >= 20 && n_err >= 8, "{n} cases, {n_err} errors");
    println!("{op_id} parity: {n} cases ({n_err} errors); worst relative errors: {worst:?}");
    let report = json!({
        "operator": op_id,
        "cases": n,
        "error_cases": n_err,
        "families": families,
        "worst": worst,
        "reference": "mpmath 60 digits (normal equations; every statistic; regularized incomplete beta); numpy lstsq and scipy.stats cross-checks in the generator. Not MATLAB.",
        "tolerance": "b: ‖D(b̂ − b)‖/‖Db‖ ≤ max(1e-12, 10·error_estimate); standard errors/t relative 1e-9, p values 1e-8, summary statistics relative 1e-9; exact-fit and ill-conditioned golden cases are flagged statistics_resolved = false and their inference/summary fields are not compared"
    });
    std::fs::write(spec_root().join("reports/parity-fitlm.json"), serde_json::to_string_pretty(&report).unwrap() + "\n").unwrap();
}
