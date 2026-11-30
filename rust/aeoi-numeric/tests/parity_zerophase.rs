//! signal.filter.filtfilt and signal.design.freqz (spec v0.4.32, 10.50, 10.51) against the truth (mpmath 40
//! digits: the FF-1 – FF-3 algorithm; B/A at the f64 frequency points). Golden: golden/mpmath/<op>/0.4.0
//! (scripts/golden/gen_golden_zerophase.py). Not MATLAB.
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::path::PathBuf;

const U: f64 = f64::EPSILON / 2.0;

fn spec_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}
fn fvec(v: &Value) -> Vec<f64> {
    v.as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect()
}
fn cases(op: &str) -> Vec<Value> {
    let dir = spec_root().join(format!("golden/mpmath/{op}/0.4.0"));
    let mut files: Vec<_> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    files.iter().map(|p| serde_json::from_str(&std::fs::read_to_string(p).unwrap()).unwrap()).collect()
}
fn codes(env: &Value) -> Vec<String> {
    env["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap().to_string()).filter(|c| c != "W.EVIDENCE.POSTCONDITION_FAILED").collect()
}
fn want(case: &Value) -> Vec<String> {
    match case.get("expect_warning") {
        Some(Value::String(s)) => vec![s.clone()],
        Some(Value::Array(a)) => a.iter().map(|s| s.as_str().unwrap().to_string()).collect(),
        _ => vec![],
    }
}

#[test]
fn parity_filtfilt() {
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, "signal.filter.filtfilt").unwrap();
    let (mut ok, mut err, mut worst) = (0, 0, 0.0f64);
    let mut rows = Vec::new();
    for case in cases("signal.filter.filtfilt") {
        let fam = case["case_family"].as_str().unwrap();
        let env = op.call(&case["request"], &HostCtx::default());
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            err += 1;
            continue;
        }
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{fam}: {}", env["error"]);
        assert_eq!(codes(&env), want(&case), "{fam}");
        assert_eq!(env["trust"]["checks"]["difference_equation"], true, "{fam}: {}", env["trust"]["residual"]);
        let (e, r) = (&case["expected"], &env["result"]);
        assert_eq!(r["pad_length"], e["pad_length"], "{fam}");
        let yt = fvec(&e["y_true"]);
        let y = fvec(&r["y"]["data"]);
        let scale = yt.iter().fold(1.0f64, |m, v| m.max(v.abs()));
        let d = y.iter().zip(&yt).map(|(a, b)| (a - b).abs()).fold(0.0, f64::max) / scale;
        // rounding of a recursion is amplified by at most the ℓ1 norm of its impulse response, twice (two passes)
        let l1 = e["l1_impulse"].as_f64().unwrap().max(1.0);
        let tol = 64.0 * U * l1 * l1 * (yt.len() as f64).sqrt();
        assert!(d <= tol, "{fam}: max|Δy|/max|y| = {d:e} > {tol:e}");
        worst = worst.max(d / tol);
        rows.push(json!({"family": fam, "rel_error": d, "l1_impulse": l1, "scipy_max_abs_diff": e["scipy_max_abs_diff"]}));
        ok += 1;
    }
    assert!(ok >= 7 && err >= 5, "{ok} ok, {err} errors");
    println!("filtfilt parity: {ok} success + {err} error cases; worst error / tolerance {worst:.2e}");
    std::fs::write(spec_root().join("reports/parity-filtfilt.json"), serde_json::to_string_pretty(&json!({
        "operator": "signal.filter.filtfilt", "reference": "FF-1 – FF-3 at 40 digits (mpmath); scipy.signal.filtfilt (padtype odd, padlen = nfact) recorded. Not MATLAB.",
        "cases": ok + err, "error_cases": err, "worst_error_over_tolerance": worst,
        "tolerance": "max|Δy|/max(1, max|y|) ≤ 64·u·L1²·√N (L1 = ℓ1 norm of the impulse response)", "cases_detail": rows})).unwrap() + "\n").unwrap();
}

#[test]
fn parity_freqz() {
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, "signal.design.freqz").unwrap();
    let (mut ok, mut err, mut worst) = (0, 0, 0.0f64);
    let mut rows = Vec::new();
    for case in cases("signal.design.freqz") {
        let fam = case["case_family"].as_str().unwrap();
        let env = op.call(&case["request"], &HostCtx::default());
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            err += 1;
            continue;
        }
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{fam}: {}", env["error"]);
        assert_eq!(codes(&env), want(&case), "{fam}");
        let (e, r) = (&case["expected"], &env["result"]);
        assert_eq!(fvec(&r["w"]["data"]), fvec(&e["w_true"]), "{fam}: frequency grid (bitwise)");
        if let Some(ft) = e["f_true"].as_array() {
            assert_eq!(fvec(&r["f"]["data"]), ft.iter().map(|v| v.as_f64().unwrap()).collect::<Vec<_>>(), "{fam}: Hz");
        }
        let (cn, cd) = (fvec(&e["cond_num"]), fvec(&e["cond_den"]));
        let ht = e["h_true"].as_array().unwrap();
        let hg = r["h"]["data"].as_array().unwrap();
        let mut ratio = 0.0f64;
        for (j, (g, t)) in hg.iter().zip(ht).enumerate() {
            let (gr, gi, tr, ti) = (g[0].as_f64().unwrap(), g[1].as_f64().unwrap(), t[0].as_f64().unwrap(), t[1].as_f64().unwrap());
            let d = (gr - tr).hypot(gi - ti);
            let m = tr.hypot(ti);
            let tol = (4.0 * (cn[j] + cd[j]) + 8.0 * U) * m + f64::MIN_POSITIVE;
            assert!(d <= tol, "{fam}: point {j}: |Δh| = {d:e} > {tol:e} (|h| = {m:e})");
            ratio = ratio.max(d / tol);
        }
        worst = worst.max(ratio);
        rows.push(json!({"family": fam, "worst_over_tolerance": ratio, "max_reported_bound": env["trust"]["error_estimate"]["h_rel_max"]}));
        ok += 1;
    }
    assert!(ok >= 7 && err >= 5, "{ok} ok, {err} errors");
    println!("freqz parity: {ok} success + {err} error cases; worst error / tolerance {worst:.2e}");
    std::fs::write(spec_root().join("reports/parity-freqz.json"), serde_json::to_string_pretty(&json!({
        "operator": "signal.design.freqz", "reference": "B/A at the f64 frequency points at 40 digits (mpmath). Not MATLAB.",
        "cases": ok + err, "error_cases": err, "worst_error_over_tolerance": worst,
        "tolerance": "frequencies bitwise; per point |Δh| ≤ (4·(c_num + c_den) + 8u)·|h|, c = 2m·u·Σ|coefficients|/|P(e^{jω})| from the truth", "cases_detail": rows})).unwrap() + "\n").unwrap();
}
