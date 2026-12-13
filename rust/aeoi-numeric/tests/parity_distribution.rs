//! stats.distribution.eval (spec v0.4.51, 10.79) and stats.test.ttest (10.80) against 40-digit mpmath truth
//! (betainc, gammainc, ncdf, exact discrete sums, findroot quantiles), cross-checked in the generators against
//! scipy.stats. Golden: golden/mpmath/stats.{distribution.eval, test.ttest}/0.4.0. Not MATLAB.
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::path::PathBuf;

fn spec_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}
fn f(v: &Value) -> f64 {
    v.as_f64().unwrap_or(match v.as_str() {
        Some("Inf") => f64::INFINITY,
        Some("-Inf") => f64::NEG_INFINITY,
        _ => f64::NAN,
    })
}
fn fv(v: &Value) -> Vec<f64> {
    match v {
        Value::Array(a) => a.iter().map(f).collect(),
        Value::Object(o) => fv(&o["data"]),
        x => vec![f(x)],
    }
}
/// relative error; exact match required for non-finite; values below 1e-290 compared absolutely
fn rel(g: f64, w: f64) -> f64 {
    if !w.is_finite() {
        return if (g.is_nan() && w.is_nan()) || g == w { 0.0 } else { f64::INFINITY };
    }
    if w.abs() < 1e-290 {
        return (g - w).abs() / 1e-290;
    }
    (g - w).abs() / w.abs()
}

fn cases(op_id: &str) -> Vec<Value> {
    let dir = spec_root().join(format!("golden/mpmath/{op_id}/0.4.0"));
    let mut files: Vec<_> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    files.iter().map(|p| serde_json::from_str(&std::fs::read_to_string(p).unwrap()).unwrap()).collect()
}

#[test]
fn parity_distribution() {
    let op_id = "stats.distribution.eval";
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, op_id).unwrap();
    let (mut n, mut n_err) = (0, 0);
    let mut worst: std::collections::BTreeMap<String, f64> = Default::default();
    for case in cases(op_id) {
        let fam = case["case_family"].as_str().unwrap();
        let env = op.call(&case["request"], &HostCtx::default());
        n += 1;
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            n_err += 1;
            continue;
        }
        assert_eq!(env["status"], "ok", "{fam}: {} {}", env["error"], env["warnings"]);
        let got = fv(&env["result"]["values"]);
        let want = fv(&case["expected"]["values"]);
        assert_eq!(got.len(), want.len(), "{fam}");
        let discrete_inv = case["request"]["function"] == "inv" && matches!(case["request"]["distribution"].as_str(), Some("binomial") | Some("poisson"));
        let tol = if case["request"]["function"] == "inv" { 4e-14 } else { 2e-13 };
        let mut e = 0.0f64;
        for (k, (g, w)) in got.iter().zip(&want).enumerate() {
            let r = rel(*g, *w);
            if discrete_inv {
                assert_eq!(g, w, "{fam}[{k}]");
            }
            assert!(r <= tol, "{fam}[{k}]: {g:e} vs {w:e} (relative {r:.2e} > {tol:e})");
            e = e.max(r);
        }
        assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{fam}: {}", env["trust"]["checks"]);
        let key = format!("{}_{}", case["request"]["distribution"].as_str().unwrap(), case["request"]["function"].as_str().unwrap());
        let w = worst.get(&key).copied().unwrap_or(0.0).max(e);
        worst.insert(key, w);
    }
    assert!(n >= 40 && n_err >= 6, "{n} cases, {n_err} errors");
    println!("{op_id} parity: {n} cases ({n_err} errors); worst relative error by law and function: {worst:?}");
    let report = json!({op_id: {"cases": n, "error_cases": n_err, "worst_relative": worst},
        "reference": "mpmath 40 digits; scipy.stats cross-check in the generator. Not MATLAB.",
        "tolerance": "relative 2e-13 (pdf, cdf, upper tail), 4e-14 (quantiles); discrete quantiles exact; values below 1e-290 absolute"});
    std::fs::write(spec_root().join("reports/parity-distribution.json"), serde_json::to_string_pretty(&report).unwrap() + "\n").unwrap();
}

#[test]
fn parity_ttest() {
    let op_id = "stats.test.ttest";
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, op_id).unwrap();
    let (mut n, mut n_err) = (0, 0);
    let mut worst: std::collections::BTreeMap<&str, f64> = Default::default();
    for case in cases(op_id) {
        let fam = case["case_family"].as_str().unwrap().to_string();
        let env = op.call(&case["request"], &HostCtx::default());
        n += 1;
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            n_err += 1;
            continue;
        }
        assert!(env["status"] != "error", "{fam}: {}", env["error"]);
        let (x, r) = (&case["expected"], &env["result"]);
        for (k, tol) in [("p", 1e-11), ("tstat", 1e-12), ("df", 1e-13), ("estimate", 1e-13), ("ci", 1e-12), ("sd", 1e-13)] {
            let (g, w) = (fv(&r[k]), fv(&x[k]));
            assert_eq!(g.len(), w.len(), "{fam}: {k}");
            // an interval end near zero (est ± c·se cancels) is compared relative to the interval's half-width
            let scale = if k == "ci" { fv(&x["ci"]).iter().zip(std::iter::repeat(fv(&x["estimate"])[0])).map(|(c, e)| (c - e).abs()).filter(|v| v.is_finite()).fold(0.0f64, f64::max) } else { 0.0 };
            let e = g.iter().zip(&w).map(|(a, b)| if b.is_finite() && scale > b.abs() { (a - b).abs() / scale } else { rel(*a, *b) }).fold(0.0f64, f64::max);
            assert!(e <= tol, "{fam}: {k} {g:?} vs {w:?} (relative {e:.2e})");
            let v = worst.get(k).copied().unwrap_or(0.0).max(e);
            worst.insert(k, v);
        }
        assert_eq!(r["h"], x["h"], "{fam}");
        assert_eq!(r["n"], x["n"], "{fam}");
        assert_eq!(r["test"], x["test"], "{fam}");
        let codes: Vec<&str> = env["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap()).collect();
        match case.get("expect_warning").and_then(|v| v.as_str()) {
            Some(w) => assert!(codes.contains(&w), "{fam}: expected {w}, got {codes:?}"),
            None => {
                assert!(codes.is_empty(), "{fam}: unexpected {codes:?}");
                assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{fam}");
            }
        }
    }
    assert!(n >= 20 && n_err >= 6, "{n} cases, {n_err} errors");
    println!("{op_id} parity: {n} cases ({n_err} errors); worst relative errors {worst:?}");
    let report = json!({op_id: {"cases": n, "error_cases": n_err, "worst_relative": worst},
        "reference": "mpmath 40 digits from the f64 data; scipy.stats ttest_* cross-check in the generator. Not MATLAB.",
        "tolerance": "relative: p 1e-11, tstat 1e-12, ci 1e-12 (of max(|end|, half-width)), df / estimate / sd 1e-13"});
    std::fs::write(spec_root().join("reports/parity-ttest.json"), serde_json::to_string_pretty(&report).unwrap() + "\n").unwrap();
}
