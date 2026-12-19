//! lsqnonlin / lsqcurvefit / lsqlin (spec v0.4.40, 10.61–10.63) against known minimisers
//! or 50-digit KKT of the equivalent QP. scipy / numpy are a V-11 cross-check in the generator only.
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
fn parity_lsq() {
    let reg = aeoi_numeric::registry();
    let mut report = json!({});
    for (op_id, tol, kind) in [
        ("optim.lsq.lsqnonlin", 1e-8, "nlls"),
        ("fit.nonlinear.lsqcurvefit", 1e-8, "curve"),
        ("optim.lsq.lsqlin", 1e-12, "lin"),
    ] {
        let op = aeoi_numeric::find(&reg, op_id).unwrap();
        let (mut n, mut n_err, mut worst) = (0, 0, 0.0f64);
        let mut rows = Vec::new();
        let mut noiseless_k: Vec<(String, f64)> = Vec::new();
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
            let got = vecf(&r["x"]);
            let want = vecf(&x["x_true"]);
            let bound = if kind == "lin" {
                let k = x["kappa2_H"].as_f64().unwrap_or(1.0);
                1e-12 * (k / 100.0).max(1.0)
            } else {
                tol
            };
            let mut e = rel_inf(&got, &want) / bound;
            if x.get("manifold").is_some() {
                // underdetermined: any global min is fine; require a vanishing residual
                let resid: Vec<f64> = vecf(&r["residual"]);
                let rn = resid.iter().map(|v| v * v).sum::<f64>().sqrt();
                e = rn / 1e-8;
            }
            assert!(e <= 1.0, "{fam}: error/tol {e}, x {:?} vs {:?} residual {}", got, want, r["residual"]);
            if kind != "nlls" || x.get("manifold").is_none() {
                let rn_got = to_f64(&r["resnorm"]);
                let rn_want = to_f64(&x["resnorm_true"]);
                let rbound: f64 = if kind == "lin" { 1e-12 } else { 1e-8 };
                let rtol = if let Some(rest) = fam.strip_prefix("scale_invariance_y_") {
                    let s: f64 = rest.parse().unwrap_or(1.0);
                    rbound * rn_want.abs().max(1.0) + 1e-24 * s * s
                } else {
                    let y2 = if kind == "curve" {
                        vecf(&x["yfit_true"]).iter().map(|v| v * v).sum::<f64>()
                    } else {
                        0.0
                    };
                    rbound.max(16.0 * f64::EPSILON) * rn_want.abs().max(1.0) + rbound * rbound * y2
                };
                assert!((rn_got - rn_want).abs() <= rtol, "{fam}: resnorm {rn_got} vs {rn_want} (tol {rtol:e})");
            }
            if kind == "nlls" || kind == "curve" {
                assert_eq!(r["jacobian"], "automatic_differentiation", "{fam}");
                assert_eq!(env["trust"]["checks"]["residual_small"], true, "{fam}");
                assert_eq!(env["trust"]["checks"]["feasible"], true, "{fam}");
                assert!(r["bounds_used"]["lb"].is_array() && r["active_bounds"]["lower"].is_array(), "{fam}: bounds echo");
                assert!(r["lambda"]["lower"].is_array() && r["lambda"]["upper"].is_array(), "{fam}: lambda echo");
                let init = if kind == "curve" { &r["p0_effective"] } else { &r["x0_effective"] };
                assert!(init.is_array(), "{fam}: effective initial point echo");
            }
            if kind == "lin" {
                assert_eq!(env["trust"]["checks"]["kkt"], true, "{fam}");
                assert_eq!(env["trust"]["checks"]["residual_matches"], true, "{fam}");
            }
            if kind == "curve" {
                assert_eq!(vecf(&r["yfit"]).len(), vecf(&x["yfit_true"]).len(), "{fam} yfit len");
                if fam.starts_with("noiseless_scale_") {
                    noiseless_k.push((fam.to_string(), got[2]));
                }
            }
            worst = worst.max(e);
            rows.push(json!({"family": fam, "error_over_tolerance": e}));
        }
        if kind == "curve" && noiseless_k.len() >= 2 {
            let k0 = noiseless_k[0].1;
            for (fam, kv) in &noiseless_k[1..] {
                let rel = (kv - k0).abs() / k0.abs().max(1.0);
                assert!(rel <= 1e-8, "cross-scale k mismatch: {} ({kv}) vs {} ({k0}), rel={rel:e}", fam, noiseless_k[0].0);
            }
        }
        println!("{op_id} parity: {n} cases ({n_err} errors); worst error / tolerance {worst:.2e}");
        report[op_id] = json!({"cases": n, "error_cases": n_err, "worst_error_over_tolerance": worst, "cases_detail": rows});
    }
    report["reference"] = json!("known analytic minimisers, or 50-digit KKT of the equivalent QP. scipy/numpy used only as a V-11 cross-check in the generator. Not MATLAB.");
    report["tolerance"] = json!({"lsqnonlin": "T2, 1e-8 relative", "lsqcurvefit": "T2, 1e-8 relative", "lsqlin": "T1, 1e-12·max(1, κ₂(H)/100)"});
    write_report("lsq", report);
}
