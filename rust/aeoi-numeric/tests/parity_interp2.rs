//! interp.grid.interp2 (spec v0.4.48, 10.76) against scipy RegularGridInterpolator (linear), nested scipy
//! CubicSpline not-a-knot (spline; cross-checked against RectBivariateSpline in the generator), and numpy
//! references for nearest-up and Keys cubic convolution; plus exact answers on bilinear / quadratic / cubic data.
//! Golden: golden/python-control/interp.grid.interp2/0.4.0. Not MATLAB.
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::path::PathBuf;

fn spec_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}
fn fvec(v: &Value) -> Vec<f64> {
    v.as_array().unwrap().iter().map(|x| x.as_f64().unwrap_or(f64::NAN)).collect()
}

#[test]
fn parity_interp2() {
    let op_id = "interp.grid.interp2";
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, op_id).unwrap();
    let dir = spec_root().join(format!("golden/python-control/{op_id}/0.4.0"));
    let mut files: Vec<_> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    let (mut n, mut n_err, mut n_bit) = (0, 0, 0);
    let (mut worst, mut worst_exact) = (0.0f64, 0.0f64);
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
        assert_eq!(r["vq"]["shape"], x["shape"], "{fam}");
        let got = fvec(&r["vq"]["data"]);
        let want = fvec(&x["vq"]);
        let scale = x["v_scale"].as_f64().unwrap().max(1.0);
        let mut e = 0.0f64;
        let mut bit = true;
        for (k, (g, w)) in got.iter().zip(&want).enumerate() {
            assert_eq!(g.is_nan(), w.is_nan(), "{fam}[{k}]: NaN mismatch");
            if w.is_finite() {
                e = e.max((g - w).abs() / scale);
                bit &= g.to_bits() == w.to_bits();
            }
        }
        assert!(e <= 1e-12, "{fam}: off by {e:.2e} (relative to max|v|)"); // T1
        if let Some(ex) = x.get("vq_exact") {
            for (g, w) in got.iter().zip(fvec(ex)) {
                let d = (g - w).abs() / scale;
                assert!(d <= 1e-12, "{fam}: exact {g} vs {w}");
                worst_exact = worst_exact.max(d);
            }
        }
        n_bit += bit as usize;
        worst = worst.max(e);
        let m = r["method"].as_str().unwrap();
        assert_eq!(env["trust"]["checks"]["all_finite"], true, "{fam}");
        if m == "linear" || m == "nearest" {
            assert_eq!(env["trust"]["checks"]["local_bounds"], true, "{fam}");
        }
        if m == "spline" {
            assert_eq!(env["trust"]["checks"]["pieces_interpolate"], true, "{fam}: {}", env["trust"]["residual"]);
        }
        let codes: Vec<&str> = env["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap()).collect();
        match case.get("expect_warning").and_then(|v| v.as_str()) {
            Some(w) => assert!(codes.contains(&w), "{fam}: expected {w}, got {codes:?}"),
            None => assert!(codes.is_empty(), "{fam}: unexpected {codes:?}"),
        }
        rows.push(json!({"family": fam, "method": m, "worst_rel": e, "bitwise": bit}));
    }
    assert!(n >= 25 && n_err >= 6, "{n} cases, {n_err} errors");
    println!("{op_id} parity: {n} cases ({n_err} errors); bitwise equal in {n_bit}; worst |Δ|/max(1, max|v|): reference {worst:.1e}, exact {worst_exact:.1e}");
    let report = json!({op_id: {"cases": n, "error_cases": n_err, "bitwise_equal": n_bit, "worst_rel": worst, "worst_rel_exact": worst_exact, "cases_detail": rows},
        "reference": "linear: scipy RegularGridInterpolator; spline: nested scipy CubicSpline not-a-knot (= RectBivariateSpline s = 0); nearest-up and Keys cubic convolution: numpy. Not MATLAB.",
        "tolerance": "T1: |Δ| ≤ 1e-12 · max(1, max|v|)"});
    std::fs::write(spec_root().join("reports/parity-interp2.json"), serde_json::to_string_pretty(&report).unwrap() + "\n").unwrap();
}
