//! fir1 / pwelch (spec v0.4.41, 10.64–10.65) against closed-form windows and
//! 50-digit sinc / direct DFT. scipy is a V-11 cross-check in the generator only.
//! Not MATLAB.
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

fn vecf(v: &Value) -> Vec<f64> {
    v.as_array().unwrap().iter().map(to_f64).collect()
}

fn rel_inf(got: &[f64], want: &[f64]) -> f64 {
    let scale = want.iter().fold(1.0f64, |m, w| m.max(w.abs()));
    got.iter().zip(want).map(|(g, w)| (g - w).abs() / scale).fold(0.0, f64::max)
}

fn write_report(name: &str, v: Value) {
    std::fs::write(spec_root().join(format!("reports/parity-{name}.json")), serde_json::to_string_pretty(&v).unwrap() + "\n").unwrap();
}

#[test]
fn parity_window() {
    let reg = aeoi_numeric::registry();
    let mut report = json!({});
    // fir1
    {
        let op_id = "signal.design.fir1";
        let op = aeoi_numeric::find(&reg, op_id).unwrap();
        let (mut n, mut n_err, mut worst) = (0, 0, 0.0f64);
        let mut rows = Vec::new();
        for case in cases(op_id) {
            let fam = case["case_family"].as_str().unwrap();
            let env = op.call(&case["request"], &HostCtx::default());
            n += 1;
            if let Some(code) = case.get("expected_error") {
                assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
                n_err += 1;
                continue;
            }
            assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{fam}: {} {}", env["error"], env["trust"]);
            if let Some(w) = case.get("expected_warning") {
                let empty: Vec<Value> = Vec::new();
                let codes: Vec<_> = env["warnings"].as_array().unwrap_or(&empty).iter().map(|x| x["code"].as_str().unwrap_or("")).collect();
                assert!(codes.contains(&w.as_str().unwrap()), "{fam}: expected warning {w}, got {codes:?}");
            }
            let x = &case["expected"];
            let r = &env["result"];
            let got = vecf(&r["b"]);
            let want = vecf(&x["b_true"]);
            assert_eq!(got.len(), want.len(), "{fam}: length");
            let e = rel_inf(&got, &want);
            worst = worst.max(e);
            assert!(e <= 1e-12, "{fam}: rel_inf={e}");
            assert_eq!(r["order"], x["order_true"], "{fam} order");
            assert_eq!(r["type"], x["type"], "{fam} type");
            assert_eq!(r["window"], x["window"], "{fam} window");
            rows.push(json!({"family": fam, "rel_inf": e}));
        }
        report[op_id] = json!({"n": n, "n_err": n_err, "worst_rel_inf": worst, "cases": rows});
        eprintln!("{op_id}: {n} cases ({n_err} errors), worst rel_inf = {worst:.3e}");
    }
    // pwelch
    {
        let op_id = "signal.spectral.pwelch";
        let op = aeoi_numeric::find(&reg, op_id).unwrap();
        let (mut n, mut n_err, mut worst_p, mut worst_f) = (0, 0, 0.0f64, 0.0f64);
        let mut rows = Vec::new();
        for case in cases(op_id) {
            let fam = case["case_family"].as_str().unwrap();
            let env = op.call(&case["request"], &HostCtx::default());
            n += 1;
            if let Some(code) = case.get("expected_error") {
                assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
                n_err += 1;
                continue;
            }
            assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{fam}: {} {}", env["error"], env["trust"]);
            let x = &case["expected"];
            let r = &env["result"];
            let got = vecf(&r["pxx"]["data"]);
            let want = vecf(&x["pxx_true"]);
            assert_eq!(got.len(), want.len(), "{fam}: pxx length");
            let nfft = r["nfft"].as_u64().unwrap().max(2) as f64;
            let bound = 1e-12 * (nfft.log2().ceil() + 1.0);
            let ep = rel_inf(&got, &want);
            worst_p = worst_p.max(ep);
            assert!(ep <= bound, "{fam}: pxx rel_inf={ep} bound={bound}");
            let gf = vecf(&r["frequency"]["value"]["data"]);
            let wf = vecf(&x["frequency_true"]);
            assert_eq!(gf.len(), wf.len(), "{fam}: freq length");
            let ef = rel_inf(&gf, &wf);
            worst_f = worst_f.max(ef);
            assert!(ef <= 4.0 * f64::EPSILON, "{fam}: freq rel_inf={ef}");
            if let Some(shape) = x.get("pxx_shape") {
                assert_eq!(&r["pxx"]["shape"], shape, "{fam} shape");
            }
            assert_eq!(r["nfft"], x["nfft"], "{fam} nfft");
            assert_eq!(r["segment_length"], x["segment_length"], "{fam} L");
            // v0.4.52 PW-7: method echo; periodogram = one segment, no overlap, the golden's window
            assert_eq!(r["method"], x.get("method").cloned().unwrap_or(json!("welch")), "{fam} method");
            assert_eq!(r["n_segments"], x["n_segments"], "{fam} n_segments");
            assert_eq!(r["noverlap"], x["noverlap"], "{fam} noverlap");
            assert_eq!(r["window"], x["window"], "{fam} window");
            rows.push(json!({"family": fam, "pxx_rel_inf": ep, "freq_rel_inf": ef}));
        }
        report[op_id] = json!({"n": n, "n_err": n_err, "worst_pxx_rel_inf": worst_p, "worst_freq_rel_inf": worst_f, "cases": rows});
        eprintln!("{op_id}: {n} cases ({n_err} errors), worst pxx={worst_p:.3e} freq={worst_f:.3e}");
    }
    write_report("window", report);
}
