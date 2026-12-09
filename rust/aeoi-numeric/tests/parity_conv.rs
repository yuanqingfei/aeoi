//! signal.filter.conv / signal.spectral.xcorr (spec v0.4.44, 10.68–10.69) against exact rational sums of the
//! stored f64 data (mpmath 60 digits for the normalized square root). numpy is a V-11 cross-check in the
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

fn data(v: &Value) -> Vec<f64> {
    v["data"].as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect()
}

const U: f64 = f64::EPSILON / 2.0;

fn gamma(k: usize) -> f64 {
    let ku = k as f64 * U;
    ku / (1.0 - ku)
}

/// Compare one operator: every element within 5u·|exact| + 2γ_{k+1}²·Σ|terms|/s (CO-4 / XC-4, with the
/// stored truth itself rounded once), and the reported max bound covers the actual error.
fn run(op_id: &str, out_key: &str, divisor: impl Fn(&Value, usize) -> f64) -> (usize, usize, usize, usize, f64) {
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, op_id).unwrap();
    let (mut n, mut n_err, mut n_elem, mut n_bitwise, mut worst) = (0, 0, 0, 0, 0.0f64);
    for case in cases(op_id) {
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
        for (k, v) in x.as_object().unwrap() {
            if k != out_key {
                assert_eq!(&r[k], v, "{fam}: {k}");
            }
        }
        let got = data(&r[out_key]);
        let want = data(&x[out_key]);
        assert_eq!(got.len(), want.len(), "{fam}");
        let abs: Vec<f64> = case["abs_sums"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        let cnt: Vec<usize> = case["term_counts"].as_array().unwrap().iter().map(|v| v.as_u64().unwrap() as usize).collect();
        let reported = env["trust"]["error_estimate"]["max_abs_error_bound"].as_f64().unwrap();
        for i in 0..got.len() {
            let s = divisor(&case, i);
            let g = gamma(cnt[i] + 1);
            let tol = 5.0 * U * want[i].abs() + 2.0 * g * g * abs[i] / s;
            let d = (got[i] - want[i]).abs();
            let ratio = if tol == 0.0 { if d == 0.0 { 0.0 } else { f64::INFINITY } } else { d / tol };
            assert!(ratio <= 1.0, "{fam}[{i}]: {} vs {} (tol {tol:e})", got[i], want[i]);
            // reported bound is about the exact value; the stored truth is within ½ulp of it
            assert!(d <= reported + U * want[i].abs() * 1.0001 + 1e-300, "{fam}[{i}]: error {d:e} above reported bound {reported:e}");
            worst = worst.max(ratio);
            n_elem += 1;
            n_bitwise += (got[i] == want[i]) as usize;
        }
        assert_eq!(env["trust"]["checks"]["all_finite"], true, "{fam}");
    }
    (n, n_err, n_elem, n_bitwise, worst)
}

#[test]
fn parity_conv() {
    let (n, e, m, b, w) = run("signal.filter.conv", "c", |_, _| 1.0);
    println!("conv parity: {n} cases ({e} errors), {m} elements, {b} equal to the correctly rounded exact value; worst error / tolerance {w:.2e}");
    write_report("conv", json!({"signal.filter.conv": {"cases": n, "error_cases": e, "elements": m, "correctly_rounded": b, "worst_error_over_tolerance": w},
        "reference": "exact rational sums of products of the stored f64 data; numpy.convolve is a V-11 cross-check. Not MATLAB.",
        "tolerance": "5u·|exact| + 2γ_{k+1}²·Σ|terms| per element (CO-4)"}));
}

#[test]
fn parity_xcorr() {
    let div = |case: &Value, i: usize| -> f64 {
        let sc = case["expected"]["scale"].as_str().unwrap();
        let nn = case["expected"]["length"].as_f64().unwrap();
        let lag = case["expected"]["lags"][i].as_i64().unwrap().unsigned_abs() as f64;
        match sc {
            "biased" => nn,
            "unbiased" => (nn - lag).max(1.0),
            "normalized" => {
                let x = data(&case["request"]["x"]);
                let y = case["request"].get("y").map(data).unwrap_or_else(|| x.clone());
                (x.iter().map(|v| v * v).sum::<f64>() * y.iter().map(|v| v * v).sum::<f64>()).sqrt() * (1.0 - 1e-12)
            }
            _ => 1.0,
        }
    };
    let (n, e, m, b, w) = run("signal.spectral.xcorr", "r", div);
    println!("xcorr parity: {n} cases ({e} errors), {m} elements, {b} equal to the correctly rounded exact value; worst error / tolerance {w:.2e}");
    write_report("xcorr", json!({"signal.spectral.xcorr": {"cases": n, "error_cases": e, "elements": m, "correctly_rounded": b, "worst_error_over_tolerance": w},
        "reference": "exact rational sums of the stored f64 data, one exact division (biased / unbiased) or a 60-digit square root (normalized); numpy.correlate is a V-11 cross-check. Not MATLAB.",
        "tolerance": "5u·|exact| + 2γ_{k+1}²·Σ|terms|/divisor per element (XC-4)"}));
}

fn write_report(name: &str, v: Value) {
    std::fs::write(spec_root().join(format!("reports/parity-{name}.json")), serde_json::to_string_pretty(&v).unwrap() + "\n").unwrap();
}
