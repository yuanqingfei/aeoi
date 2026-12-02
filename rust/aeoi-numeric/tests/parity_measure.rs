//! calculus.diff.gradient / signal.measure.findpeaks (spec v0.4.43, 10.66–10.67) against exact rational
//! evaluation of the definitions on the stored f64 data. numpy / scipy are V-11 cross-checks in the
//! generator only. Not MATLAB.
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

fn to_f64(v: &Value) -> f64 {
    match v {
        Value::Number(n) => n.as_f64().unwrap(),
        Value::String(s) if s == "NaN" => f64::NAN,
        Value::String(s) if s == "Inf" => f64::INFINITY,
        Value::String(s) if s == "-Inf" => f64::NEG_INFINITY,
        _ => panic!("not a number: {v}"),
    }
}

fn data(v: &Value) -> Vec<f64> {
    v["data"].as_array().unwrap().iter().map(to_f64).collect()
}

const U: f64 = f64::EPSILON / 2.0;

#[test]
fn parity_gradient() {
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, "calculus.diff.gradient").unwrap();
    let (mut n, mut n_err, mut worst) = (0, 0, 0.0f64);
    let mut rows = Vec::new();
    for case in cases("calculus.diff.gradient") {
        let fam = case["case_family"].as_str().unwrap().to_string();
        let env = op.call(&case["request"], &HostCtx::default());
        n += 1;
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            n_err += 1;
            continue;
        }
        assert_eq!(env["status"], "ok", "{fam}: {}", env["error"]);
        let x = &case["expected"];
        let r = &env["result"];
        let mut e = 0.0f64;
        for k in ["g", "gx", "gy"] {
            if x[k].is_null() {
                assert!(r[k].is_null(), "{fam}: {k} should be null");
                continue;
            }
            assert_eq!(r[k]["shape"], x[k]["shape"], "{fam} {k} shape");
            for (g, w) in data(&r[k]).iter().zip(data(&x[k])) {
                // GR-4: at most three roundings of the exact difference quotient of the stored data.
                let tol = 3.0 * U * w.abs();
                let d = (g - w).abs();
                let ratio = if tol == 0.0 { if d == 0.0 { 0.0 } else { f64::INFINITY } } else { d / tol };
                e = e.max(ratio);
            }
        }
        assert!(e <= 1.0, "{fam}: error / (3u|g|) = {e}: {} vs {}", r, x);
        assert_eq!(r["spacing"], x["spacing"], "{fam} spacing echo");
        assert_eq!(env["trust"]["checks"]["all_finite"], true, "{fam}");
        worst = worst.max(e);
        rows.push(json!({"family": fam, "error_over_tolerance": e}));
    }
    println!("gradient parity: {n} cases ({n_err} errors); worst error / tolerance {worst:.2e}");
    write_report("gradient", json!({"calculus.diff.gradient": {"cases": n, "error_cases": n_err, "worst_error_over_tolerance": worst, "cases_detail": rows},
        "reference": "exact rational evaluation of GR-2 on the stored f64 data; numpy.gradient is a V-11 cross-check on uniform grids. Not MATLAB.",
        "tolerance": "3u·|exact| per element (GR-4)"}));
}

#[test]
fn parity_findpeaks() {
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, "signal.measure.findpeaks").unwrap();
    let (mut n, mut n_err, mut worst) = (0, 0, 0.0f64);
    let mut rows = Vec::new();
    for case in cases("signal.measure.findpeaks") {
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
        // exact fields (FP-2, FP-4: prominence is one subtraction, correctly rounded)
        for k in ["indices", "width_clipped", "location_unit", "width_reference", "sort", "n_local_maxima", "min_peak_height_effective"] {
            assert_eq!(r[k], x[k], "{fam}: {k}");
        }
        for k in ["peaks", "prominences"] {
            assert_eq!(data(&r[k]), data(&x[k]), "{fam}: {k}");
        }
        if x["locations"].is_null() {
            assert!(r["locations"].is_null(), "{fam}");
        } else {
            assert_eq!(data(&r["locations"]), data(&x["locations"]), "{fam}: locations");
        }
        // widths: a few roundings in the interpolation (FP-6), relative to the position scale
        let pos_scale = data(&x["width_bounds"]).iter().fold(1.0f64, |a, v| a.max(v.abs()));
        let tol = 16.0 * U * pos_scale;
        let mut e = 0.0f64;
        for k in ["widths", "width_bounds"] {
            for (g, w) in data(&r[k]).iter().zip(data(&x[k])) {
                e = e.max((g - w).abs() / tol);
            }
            assert_eq!(r[k]["shape"], x[k]["shape"], "{fam}: {k} shape");
        }
        assert!(e <= 1.0, "{fam}: width error / tol {e}: {} vs {}", r["width_bounds"], x["width_bounds"]);
        let got_w: Vec<&str> = env["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap()).collect();
        if let Some(ws) = case.get("expected_warnings") {
            for w in ws.as_array().unwrap() {
                assert!(got_w.contains(&w.as_str().unwrap()), "{fam}: expected warning {w}, got {got_w:?}");
            }
        } else {
            assert!(got_w.is_empty(), "{fam}: unexpected warnings {got_w:?}");
        }
        for c in ["peaks_are_local_maxima", "filters_satisfied", "widths_bracket_peaks"] {
            assert_eq!(env["trust"]["checks"][c], true, "{fam}: {c}");
        }
        worst = worst.max(e);
        rows.push(json!({"family": fam, "width_error_over_tolerance": e}));
    }
    println!("findpeaks parity: {n} cases ({n_err} errors); worst width error / tolerance {worst:.2e}");
    write_report("findpeaks", json!({"signal.measure.findpeaks": {"cases": n, "error_cases": n_err, "worst_width_error_over_tolerance": worst, "cases_detail": rows},
        "reference": "brute-force evaluation of the 10.67 definitions in exact rational arithmetic on the stored f64 data; scipy.signal find_peaks / peak_prominences / peak_widths are V-11 cross-checks where conventions coincide. Not MATLAB.",
        "tolerance": "indices, peaks, prominences, locations: exact; widths and bounds: 16u·max(1, |position|)"}));
}

fn write_report(name: &str, v: Value) {
    std::fs::write(spec_root().join(format!("reports/parity-{name}.json")), serde_json::to_string_pretty(&v).unwrap() + "\n").unwrap();
}
