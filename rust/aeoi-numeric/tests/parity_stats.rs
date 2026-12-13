//! stats.describe.moments / stats.describe.quantile (spec v0.4.39, 10.59–10.60) against exact
//! rational mean / variance and Hyndman–Fan type 5 interpolation of the stored f64 data.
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

fn to_f64(v: &Value) -> f64 {
    match v {
        Value::Number(n) => n.as_f64().unwrap(),
        Value::String(s) if s == "NaN" => f64::NAN,
        Value::String(s) if s == "Inf" => f64::INFINITY,
        Value::String(s) if s == "-Inf" => f64::NEG_INFINITY,
        _ => panic!("not a number: {v}"),
    }
}

fn flatten(v: &Value) -> Vec<f64> {
    match v {
        Value::Null => Vec::new(),
        Value::Number(_) | Value::String(_) => vec![to_f64(v)],
        Value::Array(a) => a.iter().flat_map(flatten).collect(),
        Value::Object(_) if v.get("data").is_some() => flatten(&v["data"]),
        Value::Object(_) if v.get("value").is_some() => flatten(&v["value"]),
        other => panic!("cannot flatten {other}"),
    }
}

fn flatten_int(v: &Value) -> Vec<i64> {
    match v {
        Value::Number(n) => vec![n.as_i64().unwrap()],
        Value::Array(a) => a.iter().flat_map(flatten_int).collect(),
        Value::Object(_) if v.get("data").is_some() => flatten_int(&v["data"]),
        other => panic!("cannot flatten int {other}"),
    }
}

fn worst_ulps(got: &[f64], want: &[f64], budget: f64, scale_abs: bool) -> f64 {
    assert_eq!(got.len(), want.len(), "len {got:?} vs {want:?}");
    let u = f64::EPSILON / 2.0;
    got.iter().zip(want).map(|(g, w)| {
        if g.is_nan() && w.is_nan() {
            0.0
        } else if g.is_infinite() && w.is_infinite() && g.is_sign_positive() == w.is_sign_positive() {
            0.0
        } else if !g.is_finite() || !w.is_finite() {
            f64::INFINITY
        } else {
            let scale = if scale_abs { w.abs().max(1.0) } else { w.abs().max(f64::MIN_POSITIVE) };
            (g - w).abs() / (budget * u * scale).max(f64::MIN_POSITIVE)
        }
    }).fold(0.0, f64::max)
}

fn write_report(name: &str, v: Value) {
    std::fs::write(spec_root().join(format!("reports/parity-{name}.json")), serde_json::to_string_pretty(&v).unwrap() + "\n").unwrap();
}

#[test]
fn parity_stats() {
    let reg = aeoi_numeric::registry();
    let mut report = json!({});
    // moments: mean 8 ulps, var/std 32 n u (use 32 as the budget, n baked into scale via max(1,|truth|)*32)
    for (op_id, kind) in [
        ("stats.describe.moments", "moments"),
        ("stats.describe.quantile", "quantile"),
    ] {
        let op = aeoi_numeric::find(&reg, op_id).unwrap();
        let (mut n, mut n_err, mut worst) = (0, 0, 0.0f64);
        let mut higher_worst = 0.0f64;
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
            let mut e = 0.0f64;
            if kind == "moments" {
                e = e.max(worst_ulps(&flatten(&r["mean"]), &flatten(&x["mean"]), 8.0, true));
                e = e.max(worst_ulps(&flatten(&r["var"]), &flatten(&x["var"]), 32.0, true));
                e = e.max(worst_ulps(&flatten(&r["std"]), &flatten(&x["std"]), 32.0, true));
                assert!(e <= 1.0, "{fam}: error/tol {e}, mean {:?} vs {:?} var {:?} vs {:?}", r["mean"], x["mean"], r["var"], x["var"]);
                assert_eq!(flatten_int(&r["n_used"]), flatten_int(&x["n_used"]).into_iter().map(|v| v).collect::<Vec<_>>(), "{fam} n_used");
                assert_eq!(r["nanflag"], x["nanflag"]);
                assert_eq!(r["normalization"], x["normalization"]);
                assert_eq!(r["dim"], x["dim"]);
                assert_eq!(env["trust"]["checks"]["moments_consistent"], true, "{fam}");
                // v0.4.52 SM-8 … SM-10: skewness / kurtosis against 60-digit truth with the generator's per-slice budget;
                // mode and its count exactly; unresolved spreads must be flagged instead
                let unresolved = case.get("expect_postcondition_failed").is_some();
                assert_eq!(env["trust"]["checks"]["higher_moments_resolved"], !unresolved, "{fam}");
                let tol: Vec<f64> = x["higher_tol"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
                if !unresolved {
                    for key in ["skewness", "kurtosis"] {
                        let (g, w) = (flatten(&r[key]), flatten(&x[key]));
                        assert_eq!(g.len(), w.len(), "{fam} {key}");
                        for k in 0..g.len() {
                            if w[k].is_nan() {
                                assert!(g[k].is_nan(), "{fam} {key}[{k}]: {} vs NaN", g[k]);
                                continue;
                            }
                            let rel = (g[k] - w[k]).abs() / tol[k];
                            assert!(rel <= 1.0, "{fam} {key}[{k}]: {} vs {} (budget {:e})", g[k], w[k], tol[k]);
                            higher_worst = higher_worst.max(rel);
                        }
                    }
                }
                let (gm, wm) = (flatten(&r["mode"]), flatten(&x["mode"]));
                assert!(gm.iter().zip(&wm).all(|(a, b)| a == b || (a.is_nan() && b.is_nan())), "{fam} mode {gm:?} vs {wm:?}");
                assert_eq!(flatten_int(&r["mode_count"]), flatten_int(&x["mode_count"]), "{fam} mode_count");
                assert_eq!(r["bias_correction"], x["bias_correction"], "{fam}");
            } else {
                e = e.max(worst_ulps(&flatten(&r["median"]), &flatten(&x["median"]), 4.0, true));
                if !x["quantiles"].is_null() {
                    let got = flatten(&r["quantiles"]);
                    let want = flatten(&x["quantiles"]);
                    assert_eq!(got.len(), want.len(), "{fam} quantiles len {got:?} vs {want:?} raw {} vs {}", r["quantiles"], x["quantiles"]);
                    e = e.max(worst_ulps(&got, &want, 4.0, true));
                } else {
                    assert!(r["quantiles"].is_null(), "{fam}");
                }
                assert!(e <= 1.0, "{fam}: error/tol {e}, median {:?} vs {:?} q {:?} vs {:?}", r["median"], x["median"], r["quantiles"], x["quantiles"]);
                assert_eq!(flatten_int(&r["n_used"]), flatten_int(&x["n_used"]), "{fam} n_used");
                assert_eq!(r["method"], "matlab_type5");
                assert_eq!(r["nanflag"], x["nanflag"]);
                assert_eq!(r["dim"], x["dim"]);
                assert_eq!(env["trust"]["checks"]["median_is_quantile_half"], true, "{fam}");
            }
            worst = worst.max(e);
            rows.push(json!({"family": fam, "error_over_tolerance": e}));
        }
        println!("{op_id} parity: {n} cases ({n_err} errors); worst error / tolerance {worst:.2e}");
        report[op_id] = json!({"cases": n, "error_cases": n_err, "worst_error_over_tolerance": worst, "cases_detail": rows});
        if kind == "moments" {
            println!("  skewness / kurtosis: worst error / budget {higher_worst:.2e}");
            report[op_id]["skew_kurt_worst_error_over_budget"] = json!(higher_worst);
        }
    }
    report["reference"] = json!("exact rational arithmetic on the stored f64 data (type-5 / Hazen quantile). numpy used only as a V-11 cross-check in the generator. Not MATLAB.");
    report["tolerance"] = json!({"mean": "8 ulps", "std_var": "32 ulps · max(1, |truth|)", "quantile": "4 ulps",
        "skewness_kurtosis": "64u·(1 + max|x|/σ)·(4 + |g1| + |g2|), × the bias-correction factor (SM-10); mode exact"});
    write_report("stats", report);
}
