//! interp.grid.spline (spec v0.4.48, 10.75) against scipy CubicSpline (not-a-knot / clamped) and
//! PchipInterpolator: pp coefficients, node slopes, values and derivatives; plus exact answers where they exist
//! (cubic data, a straight line under pchip). Golden: golden/python-control/interp.grid.spline/0.4.0. Not MATLAB.
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::path::PathBuf;

fn spec_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}
fn fvec(v: &Value) -> Vec<f64> {
    v.as_array().unwrap().iter().map(|x| x.as_f64().unwrap_or(f64::NAN)).collect()
}
/// max |Δ| / max(1, max |want|) over one array; NaN must match NaN.
fn rel(fam: &str, what: &str, got: &[f64], want: &[f64]) -> f64 {
    assert_eq!(got.len(), want.len(), "{fam}: {what} length");
    let scale = want.iter().filter(|v| v.is_finite()).fold(1.0f64, |m, v| m.max(v.abs()));
    let mut worst = 0.0f64;
    for (k, (g, w)) in got.iter().zip(want).enumerate() {
        assert_eq!(g.is_nan(), w.is_nan(), "{fam}: {what}[{k}] NaN mismatch ({g} vs {w})");
        if w.is_finite() {
            worst = worst.max((g - w).abs() / scale);
        }
    }
    worst
}

#[test]
fn parity_spline() {
    let op_id = "interp.grid.spline";
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, op_id).unwrap();
    let dir = spec_root().join(format!("golden/python-control/{op_id}/0.4.0"));
    let mut files: Vec<_> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    let (mut n, mut n_err) = (0, 0);
    let mut worst = [0.0f64; 5]; // coefs, slopes, yq, dyq, d2yq (vs scipy)
    let mut worst_exact = 0.0f64;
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
        let x = &case["expected"];
        let r = &env["result"];
        assert_eq!(r["pp"]["coefs"]["shape"], x["coefs_shape"], "{fam}");
        assert_eq!(r["end_conditions"], x["end_conditions"], "{fam}");
        // T1: 1e-12 relative to the largest magnitude of the same quantity (coefficients: 1e-10, they divide by h²·h)
        let checks: [(&str, &Value, &Value, f64); 5] = [
            ("coefs", &r["pp"]["coefs"]["data"], &x["coefs"], 1e-10),
            ("slopes", &r["slopes"]["data"], &x["slopes"], 1e-11),
            ("yq", &r["yq"]["data"], &x["yq"], 1e-12),
            ("dyq", &r["dyq"]["data"], &x["dyq"], 1e-11),
            ("d2yq", &r["d2yq"]["data"], &x["d2yq"], 1e-10),
        ];
        for (k, (what, g, w, tol)) in checks.iter().enumerate() {
            if w.is_null() {
                assert!(g.is_null(), "{fam}: unexpected {what}");
                continue;
            }
            let e = rel(fam, what, &fvec(g), &fvec(w));
            assert!(e <= *tol, "{fam}: {what} off by {e:.2e} (relative)");
            worst[k] = worst[k].max(e);
        }
        for (what, ex) in [("yq", "yq_exact"), ("dyq", "dyq_exact"), ("d2yq", "d2yq_exact")] {
            if let Some(w) = x.get(ex) {
                let e = rel(fam, ex, &fvec(&r[what]["data"]), &fvec(w));
                assert!(e <= 1e-11, "{fam}: {ex} off by {e:.2e}");
                worst_exact = worst_exact.max(e);
            }
        }
        if r.get("yq").is_some() {
            assert_eq!(r["yq"]["shape"], x["shape"], "{fam}");
        }
        assert_eq!(env["trust"]["checks"]["all_finite"], true, "{fam}");
        assert_eq!(env["trust"]["checks"]["pieces_interpolate"], true, "{fam}: {}", env["trust"]["residual"]);
        if r["method"] == "spline" {
            assert_eq!(env["trust"]["checks"]["spline_c2"], true, "{fam}: {}", env["trust"]["residual"]);
            assert!(env["trust"]["checks"]["local_bounds"].is_null(), "{fam}");
        } else if r["method"] == "makima" {
            assert!(env["trust"]["checks"]["spline_c2"].is_null(), "{fam}");
            assert!(env["trust"]["checks"]["local_bounds"].is_null(), "{fam}");
        } else if r.get("yq").is_some() {
            assert!(env["trust"]["checks"]["spline_c2"].is_null(), "{fam}");
            assert_eq!(env["trust"]["checks"]["local_bounds"], true, "{fam}");
        }
        let codes: Vec<&str> = env["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap()).collect();
        match case.get("expect_warning").and_then(|v| v.as_str()) {
            Some(w) => assert!(codes.contains(&w), "{fam}: expected {w}, got {codes:?}"),
            None => assert!(codes.is_empty(), "{fam}: unexpected {codes:?}"),
        }
    }
    assert!(n >= 20 && n_err >= 5, "{n} cases, {n_err} errors");
    println!("{op_id} parity: {n} cases ({n_err} errors); worst relative Δ vs scipy: coefs {:.1e}, slopes {:.1e}, yq {:.1e}, dyq {:.1e}, d2yq {:.1e}; vs exact {worst_exact:.1e}", worst[0], worst[1], worst[2], worst[3], worst[4]);
    let report = json!({op_id: {"cases": n, "error_cases": n_err, "worst_rel_vs_scipy": {"coefs": worst[0], "slopes": worst[1], "yq": worst[2], "dyq": worst[3], "d2yq": worst[4]}, "worst_rel_vs_exact": worst_exact},
        "reference": "scipy CubicSpline (not-a-knot, clamped) and PchipInterpolator; exact polynomial values where they exist. Not MATLAB.",
        "tolerance": "relative to the largest magnitude of the same quantity: coefs 1e-10, slopes 1e-11, yq 1e-12, dyq 1e-11, d2yq 1e-10; exact 1e-11"});
    std::fs::write(spec_root().join("reports/parity-spline.json"), serde_json::to_string_pretty(&report).unwrap() + "\n").unwrap();
}
