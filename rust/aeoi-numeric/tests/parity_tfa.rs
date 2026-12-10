//! signal.spectral.spectrogram / signal.spectral.hilbert (spec v0.4.45, 10.70–10.71) against closed-form
//! windows and direct DFTs at 40 mpmath digits. scipy is a V-11 cross-check in the generator only. Not MATLAB.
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

fn f(v: &Value) -> f64 {
    v.as_f64().unwrap()
}
fn fl(v: &Value) -> Vec<f64> {
    v.as_array().unwrap().iter().map(f).collect()
}
fn cl(v: &Value) -> Vec<(f64, f64)> {
    v.as_array().unwrap().iter().map(|p| (f(&p[0]), f(&p[1]))).collect()
}

const U: f64 = f64::EPSILON / 2.0;
fn wrap(p: f64) -> f64 {
    aeoi_core::kernels::freqresp::wrap_rad(p)
}
fn fft_tol(n: usize) -> f64 {
    64.0 * ((n.max(2) as f64).log2().ceil() + 1.0) * U
}

#[test]
fn parity_spectrogram() {
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, "signal.spectral.spectrogram").unwrap();
    let (mut n, mut ne, mut worst) = (0, 0, 0.0f64);
    for case in cases("signal.spectral.spectrogram") {
        let fam = case["case_family"].as_str().unwrap().to_string();
        let env = op.call(&case["request"], &HostCtx::default());
        n += 1;
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            ne += 1;
            continue;
        }
        assert_eq!(env["status"], "ok", "{fam}: {}", env["error"]);
        let x = &case["expected"];
        let r = &env["result"];
        for k in ["segment_length", "noverlap", "nfft", "n_segments"] {
            assert_eq!(r[k], x[k], "{fam}: {k}");
        }
        assert_eq!(fl(&r["frequency"]["value"]["data"]), fl(&x["frequency"]), "{fam}: frequency bitwise (FT-4)");
        assert_eq!(fl(&r["time"]["value"]["data"]), fl(&x["time"]), "{fam}: time bitwise (SG-4)");
        assert_eq!(r["s"]["shape"], x["s"]["shape"], "{fam}");
        let tol = fft_tol(x["nfft"].as_u64().unwrap() as usize);
        let (gs, ws) = (cl(&r["s"]["data"]), cl(&x["s"]["data"]));
        let smax = ws.iter().fold(0.0f64, |a, (re, im)| a.max(re.hypot(*im)));
        let mut e = 0.0f64;
        for (g, w) in gs.iter().zip(&ws) {
            e = e.max((g.0 - w.0).hypot(g.1 - w.1) / (tol * smax.max(1e-300)));
        }
        let (gp, wp) = (fl(&r["p"]["data"]), fl(&x["p"]["data"]));
        let pmax = wp.iter().cloned().fold(0.0f64, f64::max);
        for (g, w) in gp.iter().zip(&wp) {
            e = e.max((g - w).abs() / (tol * pmax.max(1e-300)));
        }
        assert!(e <= 1.0, "{fam}: error / tol = {e}");
        for c in ["all_finite", "psd_nonnegative", "segment_power_matches"] {
            assert_eq!(env["trust"]["checks"][c], true, "{fam}: {c}");
        }
        worst = worst.max(e);
    }
    println!("spectrogram parity: {n} cases ({ne} errors); worst error / tolerance {worst:.2e}");
    write_report("spectrogram", json!({"signal.spectral.spectrogram": {"cases": n, "error_cases": ne, "worst_error_over_tolerance": worst},
        "reference": "closed-form window + direct DFT per segment at 40 mpmath digits; scipy.signal.spectrogram (detrend=False) is a V-11 cross-check. Not MATLAB.",
        "tolerance": "s and p: 64(⌈log₂ nfft⌉+1)u relative to max|s| / max p; frequency and time bitwise"}));
}

#[test]
fn parity_hilbert() {
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, "signal.spectral.hilbert").unwrap();
    let (mut n, mut ne, mut worst) = (0, 0, 0.0f64);
    for case in cases("signal.spectral.hilbert") {
        let fam = case["case_family"].as_str().unwrap().to_string();
        let env = op.call(&case["request"], &HostCtx::default());
        n += 1;
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            ne += 1;
            continue;
        }
        assert_eq!(env["status"], "ok", "{fam}: {}", env["error"]);
        let x = &case["expected"];
        let r = &env["result"];
        let nn = x["n"].as_u64().unwrap() as usize;
        assert_eq!(r["n"], x["n"], "{fam}");
        let xin = fl(&case["request"]["x"]["data"]);
        let norm_x = xin.iter().take(nn).map(|v| v * v).sum::<f64>().sqrt().max(1e-300);
        let tol = fft_tol(nn);
        let a = tol * norm_x; // absolute budget per element of z (HB-6)
        let (gz, wz) = (cl(&r["z"]["data"]), cl(&x["z"]["data"]));
        let (ge, we) = (fl(&r["envelope"]["data"]), fl(&x["envelope"]));
        let (gp, wp) = (fl(&r["phase"]["data"]), fl(&x["phase"]));
        let mut e = 0.0f64;
        for k in 0..nn {
            e = e.max((gz[k].0 - wz[k].0).hypot(gz[k].1 - wz[k].1) / a);
            e = e.max((ge[k] - we[k]).abs() / a);
            // HB-4: phase is compared modulo 2π (an unwrap step whose wrapped difference is within rounding of
            // ±π may go either way in two correct implementations); error ≈ |Δz| / |z| plus rounding.
            e = e.max(wrap(gp[k] - wp[k]).abs() / (2.0 * a / we[k].max(1e-300) + 4.0 * U * wp[k].abs() + 1e-15));
        }
        if !x["inst_frequency"].is_null() {
            let fs = f(&case["request"]["sample_rate_hz"]);
            let (gf, wf) = (fl(&r["inst_frequency"]["data"]), fl(&x["inst_frequency"]));
            for k in 0..nn - 1 {
                let b = fs / std::f64::consts::TAU * (2.0 * a / we[k].max(1e-300) + 2.0 * a / we[k + 1].max(1e-300) + 8.0 * U * (wp[k].abs() + wp[k + 1].abs())) + 4.0 * U * wf[k].abs();
                // modulo fs, for the same reason as the phase (HB-5)
                let d = gf[k] - wf[k];
                let d = d - fs * (d / fs).round();
                e = e.max(d.abs() / b);
            }
        } else {
            assert!(r["inst_frequency"].is_null(), "{fam}");
        }
        assert!(e <= 1.0, "{fam}: error / tol = {e}");
        for c in ["all_finite", "real_part_matches", "one_sided_spectrum"] {
            assert_eq!(env["trust"]["checks"][c], true, "{fam}: {c}");
        }
        worst = worst.max(e);
    }
    println!("hilbert parity: {n} cases ({ne} errors); worst error / tolerance {worst:.2e}");
    write_report("hilbert", json!({"signal.spectral.hilbert": {"cases": n, "error_cases": ne, "worst_error_over_tolerance": worst},
        "reference": "direct DFT, the HB-3 h sequence and inverse DFT / N at 40 mpmath digits; envelope, BD-6 unwrap and instantaneous frequency in mpmath; scipy.signal.hilbert is a V-11 cross-check. Not MATLAB.",
        "tolerance": "z, envelope: 64(⌈log₂ N⌉+1)u·‖x‖₂ absolute; phase and instantaneous frequency: the induced bound |Δz|/|z|"}));
}

fn write_report(name: &str, v: Value) {
    std::fs::write(spec_root().join(format!("reports/parity-{name}.json")), serde_json::to_string_pretty(&v).unwrap() + "\n").unwrap();
}
