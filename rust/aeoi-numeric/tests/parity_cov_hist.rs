//! stats.describe.cov / stats.describe.histcounts (spec v0.4.46, 10.72–10.73) against exact rational
//! covariance (mpmath square roots for correlation) and exact counting on the HC-3 edges.
//! numpy is a V-11 cross-check in the generator only. Not MATLAB.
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
fn n(v: &Value) -> f64 {
    match v {
        Value::Number(x) => x.as_f64().unwrap(),
        Value::String(s) if s == "NaN" => f64::NAN,
        Value::String(s) if s == "Inf" => f64::INFINITY,
        Value::String(s) if s == "-Inf" => f64::NEG_INFINITY,
        _ => panic!("{v}"),
    }
}
fn nl(v: &Value) -> Vec<f64> {
    v.as_array().unwrap().iter().map(n).collect()
}
const U: f64 = f64::EPSILON / 2.0;

#[test]
fn parity_cov() {
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, "stats.describe.cov").unwrap();
    let (mut cnt, mut ne, mut worst) = (0, 0, 0.0f64);
    for case in cases("stats.describe.cov") {
        let fam = case["case_family"].as_str().unwrap().to_string();
        let env = op.call(&case["request"], &HostCtx::default());
        cnt += 1;
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            ne += 1;
            continue;
        }
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{fam}: {}", env["error"]);
        let x = &case["expected"];
        let r = &env["result"];
        for k in ["kind", "n_observations", "n_rows_omitted", "n_variables", "two_vectors", "normalization", "nanflag"] {
            assert_eq!(r[k], x[k], "{fam}: {k}");
        }
        let p = x["n_variables"].as_u64().unwrap() as usize;
        let got = nl(&r["matrix"]["data"]);
        let want = nl(&x["matrix"]["data"]);
        let corr = x["kind"] == "correlation";
        let mut e = 0.0f64;
        for i in 0..p {
            for j in 0..p {
                let (g, w) = (got[i * p + j], want[i * p + j]);
                if w.is_nan() {
                    assert!(g.is_nan(), "{fam}[{i},{j}]: {g} should be NaN");
                    continue;
                }
                // CC-5: covariance on the Cauchy–Schwarz scale √(c_ii c_jj); correlation absolute
                let scale = if corr { 1.0 } else { (want[i * p + i] * want[j * p + j]).abs().sqrt().max(1e-300) };
                // plus the CC-5 mean-rounding term n·(2u|μ_i|)(2u|μ_j|)/div, relative to the same scale
                let (mi, mj) = (n(&x["means"][i]).abs(), n(&x["means"][j]).abs());
                let nobs = x["n_observations"].as_f64().unwrap();
                let mean_term = nobs * (2.0 * U * mi) * (2.0 * U * mj) / (nobs - 1.0).max(1.0);
                let tol = 32.0 * U * scale + if corr { 2.0 * mean_term / ((want[i * p + i]).abs().max(1e-300)) } else { 2.0 * mean_term };
                e = e.max((g - w).abs() / tol);
                assert_eq!(g.to_bits(), got[j * p + i].to_bits(), "{fam}: symmetric");
            }
        }
        assert!(e <= 1.0, "{fam}: error / tol = {e}");
        let (gm, wm) = (nl(&r["means"]["data"]), nl(&x["means"]));
        for (a, b) in gm.iter().zip(&wm) {
            assert!((a.is_nan() && b.is_nan()) || (a - b).abs() <= 4.0 * U * b.abs().max(1e-300), "{fam}: mean {a} vs {b}");
        }
        let gw: Vec<&str> = env["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap()).collect();
        let ww: Vec<&str> = case.get("expected_warnings").map(|v| v.as_array().unwrap().iter().map(|w| w.as_str().unwrap()).collect()).unwrap_or_default();
        assert_eq!(gw, ww, "{fam}: warnings");
        assert_eq!(env["trust"]["checks"]["symmetric"], true, "{fam}");
        assert_ne!(env["trust"]["checks"]["positive_semidefinite"], false, "{fam}");
        assert_ne!(env["trust"]["checks"]["correlation_bounded"], false, "{fam}");
        worst = worst.max(e);
    }
    println!("cov parity: {cnt} cases ({ne} errors); worst error / tolerance {worst:.2e}");
    write_report("cov", json!({"stats.describe.cov": {"cases": cnt, "error_cases": ne, "worst_error_over_tolerance": worst},
        "reference": "exact rational covariance of the stored f64 data; correlation with mpmath square roots; numpy.cov / corrcoef are V-11 cross-checks. Not MATLAB.",
        "tolerance": "covariance 32u·√(c_ii c_jj); correlation 32u absolute; means 4u relative; symmetric bitwise"}));
}

#[test]
fn parity_histcounts() {
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, "stats.describe.histcounts").unwrap();
    let (mut cnt, mut ne) = (0, 0);
    for case in cases("stats.describe.histcounts") {
        let fam = case["case_family"].as_str().unwrap().to_string();
        let env = op.call(&case["request"], &HostCtx::default());
        cnt += 1;
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            ne += 1;
            continue;
        }
        assert_eq!(env["status"], "ok", "{fam}: {}", env["error"]);
        let x = &case["expected"];
        let r = &env["result"];
        for k in ["counts", "bin", "normalization", "edges_source", "n_counted", "n_nan", "n_below", "n_above"] {
            assert_eq!(r[k], x[k], "{fam}: {k}");
        }
        let bits = |v: Vec<f64>| v.iter().map(|f| f.to_bits()).collect::<Vec<_>>();
        assert_eq!(bits(nl(&r["edges"]["data"])), bits(nl(&x["edges"])), "{fam}: edges bitwise (HC-3)");
        assert_eq!(bits(nl(&r["values"]["data"])), bits(nl(&x["values"]["data"])), "{fam}: values bitwise (HC-5)");
        assert_eq!(n(&r["normalization_denominator"]), n(&x["normalization_denominator"]), "{fam}");
        assert_eq!(env["trust"]["checks"]["counts_conserved"], true, "{fam}");
    }
    println!("histcounts parity: {cnt} cases ({ne} errors); all fields exact");
    write_report("histcounts", json!({"stats.describe.histcounts": {"cases": cnt, "error_cases": ne},
        "reference": "edges by the normative HC-3 f64 formula and exact counting; numpy.histogram is a V-11 cross-check. Not MATLAB.",
        "tolerance": "all fields exact (edges and normalized values bitwise)"}));
}

fn write_report(name: &str, v: Value) {
    std::fs::write(spec_root().join(format!("reports/parity-{name}.json")), serde_json::to_string_pretty(&v).unwrap() + "\n").unwrap();
}
