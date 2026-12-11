//! stats.regression.regress (spec v0.4.50, 10.77) against a 50-digit mpmath truth (b and every statistic,
//! incl. MATLAB regress's leave-one-out residual intervals and the t / F probabilities), cross-checked in the
//! generator against numpy lstsq and scipy.stats. Golden: golden/mpmath/stats.regression.regress/0.4.0. Not MATLAB.
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::path::PathBuf;

fn spec_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}
fn fv(v: &Value) -> Vec<f64> {
    match v {
        Value::Array(a) => a.iter().map(|x| x.as_f64().unwrap_or(match x.as_str() { Some("Inf") => f64::INFINITY, Some("-Inf") => f64::NEG_INFINITY, _ => f64::NAN })).collect(),
        Value::Object(o) => fv(&o["data"]),
        x => vec![x.as_f64().unwrap_or(f64::NAN)],
    }
}
/// max |g − w| / max(|w|, floor); NaN and ±Inf must match exactly.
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

#[test]
fn parity_regress() {
    let op_id = "stats.regression.regress";
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, op_id).unwrap();
    let dir = spec_root().join(format!("golden/mpmath/{op_id}/0.4.0"));
    let mut files: Vec<_> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    let (mut n, mut n_err) = (0, 0);
    let mut worst: std::collections::BTreeMap<&str, f64> = Default::default();
    for p in &files {
        let case: Value = serde_json::from_str(&std::fs::read_to_string(p).unwrap()).unwrap();
        let fam = case["case_family"].as_str().unwrap();
        let env = op.call(&case["request"], &HostCtx::default());
        n += 1;
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            n_err += 1;
            continue;
        }
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{fam}: {}", env["error"]);
        let (x, r) = (&case["expected"], &env["result"]);
        // b: scaled forward error ‖D(b̂ − b)‖/‖D b‖ against the truth, D = column norms of the used rows
        let req = &case["request"];
        let xs = fv(&req["X"]["data"]);
        let ys = fv(&req["y"]["data"]);
        let ncol = fv(&x["b"]).len();
        let rows: Vec<usize> = (0..ys.len()).filter(|&i| ys[i].is_finite() && (0..ncol).all(|j| xs[i * ncol + j].is_finite())).collect();
        let d: Vec<f64> = (0..ncol).map(|j| rows.iter().map(|&i| xs[i * ncol + j] * xs[i * ncol + j]).sum::<f64>().sqrt()).collect();
        let (bg, bw) = (fv(&r["b"]), fv(&x["b"]));
        let num: f64 = (0..ncol).map(|j| (d[j] * (bg[j] - bw[j])).powi(2)).sum::<f64>().sqrt();
        let den: f64 = (0..ncol).map(|j| (d[j] * bw[j]).powi(2)).sum::<f64>().sqrt();
        let eb = num / den;
        let tol_b = 1e-12f64.max(10.0 * env["trust"]["error_estimate"]["Db_rel_forward_2"].as_f64().unwrap());
        assert!(eb <= tol_b, "{fam}: b off by {eb:.2e} (bound {tol_b:.2e})");
        let wb = worst.get("b").copied().unwrap_or(0.0).max(eb);
        worst.insert("b", wb);
        let rscale = fv(&x["r"]).iter().filter(|v| v.is_finite()).fold(0.0f64, |m, v| m.max(v.abs()));
        let checks: [(&str, Vec<f64>, Vec<f64>, f64, f64); 11] = [
            ("bint", fv(&r["bint"]), fv(&x["bint"]), 1e-9, 1e-300),
            ("std_errors", fv(&r["std_errors"]), fv(&x["std_errors"]), 1e-9, 1e-300),
            ("t", fv(&r["t"]), fv(&x["t"]), 1e-9, 1e-300),
            ("p_values", fv(&r["p_values"]), fv(&x["p_values"]), 1e-8, 1e-300),
            ("r", fv(&r["r"]), fv(&x["r"]), 1e-9, rscale),
            ("rint", fv(&r["rint"]), fv(&x["rint"]), 1e-9, rscale),
            ("r_squared", fv(&r["stats"]["r_squared"]), fv(&x["r_squared"]), 1e-11, 1.0),
            ("f_statistic", fv(&r["stats"]["f_statistic"]), fv(&x["f_statistic"]), 1e-9, 1e-300),
            ("f_p_value", fv(&r["stats"]["f_p_value"]), fv(&x["f_p_value"]), 1e-8, 1e-300),
            ("error_variance", fv(&r["stats"]["error_variance"]), fv(&x["error_variance"]), 1e-9, 1e-300),
            ("t_critical", fv(&r["t_critical"]), fv(&x["t_critical"]), 1e-13, 1e-300),
        ];
        // RG-6: an exact fit leaves only rounding noise in r; the statistics built on it are flagged, not compared
        let unresolved = case.get("expect_postcondition_failed").is_some();
        if unresolved {
            assert_eq!(env["trust"]["checks"]["statistics_resolved"], false, "{fam}");
            assert_eq!(env["receipt"]["evidence"]["claim"], "unverified", "{fam}");
        }
        for (what, g, w, tol, floor) in checks.iter() {
            if unresolved && *what != "t_critical" {
                continue;
            }
            let e = rel(fam, what, g, w, *floor);
            assert!(e <= *tol, "{fam}: {what} off by {e:.2e} (relative)");
            let k = *what;
            *worst.entry(k).or_default() = worst.get(k).copied().unwrap_or(0.0).max(e);
        }
        assert_eq!(r["dof"], x["dof"], "{fam}");
        assert_eq!(r["rows_used"], x["rows_used"], "{fam}");
        if !unresolved {
            assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{fam}: {}", env["warnings"]);
        }
        let codes: Vec<&str> = env["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap()).filter(|c| *c != "W.EVIDENCE.POSTCONDITION_FAILED" || !unresolved).collect();
        match case.get("expect_warning").and_then(|v| v.as_str()) {
            Some(w) => assert!(codes.contains(&w), "{fam}: expected {w}, got {codes:?}"),
            None => assert!(codes.is_empty(), "{fam}: unexpected {codes:?}"),
        }
    }
    assert!(n >= 15 && n_err >= 4, "{n} cases, {n_err} errors");
    println!("{op_id} parity: {n} cases ({n_err} errors); worst relative errors: {worst:?}");
    let report = json!({op_id: {"cases": n, "error_cases": n_err, "worst": worst},
        "reference": "mpmath 50 digits (normal equations; every statistic; betainc); numpy lstsq and scipy.stats cross-checks in the generator. Not MATLAB.",
        "tolerance": "b: ‖D(b̂ − b)‖/‖Db‖ ≤ max(1e-12, 10·error_estimate); statistics relative 1e-9 (p values 1e-8, R² 1e-11, t_critical 1e-13); residuals relative to max|r|"});
    std::fs::write(spec_root().join("reports/parity-regress.json"), serde_json::to_string_pretty(&report).unwrap() + "\n").unwrap();
}
