//! signal.rate.resample (spec v0.4.54, 10.81) and stats.multivariate.pca (10.82) against 50-digit mpmath truth
//! (MATLAB's resample filter and alignment; exact centring + mpmath SVD with MATLAB's sign rule), cross-checked in
//! the generators against scipy.signal.upfirdn and numpy.linalg.svd. Not MATLAB.
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::path::PathBuf;

fn root() -> PathBuf {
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
    v.as_array().unwrap().iter().flat_map(|x| if let Some(a) = x.as_array() { vec![f(&a[0]), f(&a[1])] } else { vec![f(x)] }).collect()
}
fn cases(op: &str) -> Vec<Value> {
    let mut files: Vec<_> = std::fs::read_dir(root().join(format!("golden/mpmath/{op}/0.4.0"))).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    files.iter().map(|p| serde_json::from_str(&std::fs::read_to_string(p).unwrap()).unwrap()).collect()
}

#[test]
fn parity_resample() {
    let op_id = "signal.rate.resample";
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, op_id).unwrap();
    let (mut n, mut n_err, mut worst_y, mut worst_h) = (0, 0, 0.0f64, 0.0f64);
    for case in cases(op_id) {
        let fam = case["case_family"].as_str().unwrap();
        let env = op.call(&case["request"], &HostCtx::default());
        n += 1;
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            n_err += 1;
            continue;
        }
        assert_eq!(env["status"], "ok", "{fam}: {}", env["error"]);
        let (r, x) = (&env["result"], &case["expected"]);
        assert_eq!(r["y"]["shape"], x["y_shape"], "{fam}");
        for k in ["p", "q", "output_length", "delay", "leading_zeros"] {
            assert_eq!(r[k], x[k], "{fam}: {k}");
        }
        let (g, w) = (fv(&r["y"]["data"]), fv(&x["y"]));
        let scale = w.iter().fold(0.0f64, |a, b| a.max(b.abs())).max(f64::MIN_POSITIVE);
        let e = g.iter().zip(&w).map(|(a, b)| (a - b).abs()).fold(0.0, f64::max) / scale;
        assert!(e <= 4e-15, "{fam}: y relative to max|y| {e:.2e}");
        worst_y = worst_y.max(e);
        let (gh, wh) = (fv(&r["filter"]["data"]), fv(&x["filter"]));
        assert_eq!(gh.len(), wh.len(), "{fam}");
        let hs = wh.iter().fold(0.0f64, |a, b| a.max(b.abs()));
        let eh = gh.iter().zip(&wh).map(|(a, b)| (a - b).abs()).fold(0.0, f64::max) / hs;
        assert!(eh <= 4e-15, "{fam}: filter {eh:.2e}");
        worst_h = worst_h.max(eh);
        assert_eq!(r["sample_rate_hz"], x["sample_rate_hz"], "{fam}");
        assert!(matches!(env["receipt"]["evidence"]["claim"].as_str(), Some("spot_checked")), "{fam}: {}", env["trust"]["checks"]);
    }
    assert!(n >= 18 && n_err >= 6);
    println!("{op_id} parity: {n} cases ({n_err} errors); worst y {worst_y:.2e}, filter {worst_h:.2e} (relative to max)");
    let rep = json!({op_id: {"cases": n, "error_cases": n_err, "worst_y_relative_to_max": worst_y, "worst_filter_relative_to_max": worst_h},
        "reference": "mpmath 50 digits (MATLAB resample algorithm: firls × kaiser, upfirdn, delay compensation); scipy.signal.upfirdn cross-check. Not MATLAB.",
        "tolerance": "y and filter: 4e-15 relative to their max |value|; p, q, lengths, delay exact"});
    std::fs::write(root().join("reports/parity-resample.json"), serde_json::to_string_pretty(&rep).unwrap() + "\n").unwrap();
}

#[test]
fn parity_pca() {
    let op_id = "stats.multivariate.pca";
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, op_id).unwrap();
    let (mut n, mut n_err) = (0, 0);
    let mut worst: std::collections::BTreeMap<&str, f64> = Default::default();
    for case in cases(op_id) {
        let fam = case["case_family"].as_str().unwrap();
        let env = op.call(&case["request"], &HostCtx::default());
        n += 1;
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            n_err += 1;
            continue;
        }
        assert!(env["status"] != "error", "{fam}: {}", env["error"]);
        let (r, x) = (&env["result"], &case["expected"]);
        for k in ["rank", "dof", "components_total", "num_components", "rows_removed"] {
            assert_eq!(r[k], x[k], "{fam}: {k}");
        }
        assert_eq!(r["coeff"]["shape"], x["coeff_shape"], "{fam}");
        assert_eq!(r["score"]["shape"], x["score_shape"], "{fam}");
        let q = x["rank"].as_u64().unwrap() as usize;
        let kk = x["num_components"].as_u64().unwrap() as usize;
        let p = x["coeff_shape"][0].as_u64().unwrap() as usize;
        let nr = x["score_shape"][0].as_u64().unwrap() as usize;
        // coeff and score: the first min(q, k) components (beyond the numerical rank the directions are noise)
        let (gc, wc) = (fv(&r["coeff"]["data"]), fv(&x["coeff"]));
        let (gs, ws) = (fv(&r["score"]["data"]), fv(&x["score"]));
        let smax = ws.iter().filter(|v| v.is_finite()).fold(0.0f64, |a, b| a.max(b.abs())).max(f64::MIN_POSITIVE);
        let (mut ec, mut es) = (0.0f64, 0.0f64);
        for c in 0..q.min(kk) {
            for row in 0..p {
                ec = ec.max((gc[row * kk + c] - wc[row * kk + c]).abs());
            }
            for row in 0..nr {
                let (a, b) = (gs[row * kk + c], ws[row * kk + c]);
                assert_eq!(a.is_nan(), b.is_nan(), "{fam}: NaN rows");
                if b.is_finite() {
                    es = es.max((a - b).abs() / smax);
                }
            }
        }
        let (gl, wl) = (fv(&r["latent"]["data"]), fv(&x["latent"]));
        let el = gl.iter().zip(&wl).map(|(a, b)| (a - b).abs()).fold(0.0, f64::max) / wl[0].max(f64::MIN_POSITIVE);
        let (gt, wt) = (fv(&r["tsquared"]["data"]), fv(&x["tsquared"]));
        let et = gt.iter().zip(&wt).map(|(a, b)| if b.is_nan() { if a.is_nan() { 0.0 } else { f64::INFINITY } } else { (a - b).abs() / b.abs().max(1.0) }).fold(0.0, f64::max);
        let (ge, we) = (fv(&r["explained"]["data"]), fv(&x["explained"]));
        let ee = ge.iter().zip(&we).map(|(a, b)| (a - b).abs() / 100.0).fold(0.0, f64::max);
        let (gm, wm) = (fv(&r["mu"]["data"]), fv(&x["mu"]));
        let em = gm.iter().zip(&wm).map(|(a, b)| (a - b).abs() / b.abs().max(f64::MIN_POSITIVE)).fold(0.0, f64::max);
        for (k, e, tol) in [("coeff", ec, 1e-13), ("score", es, 1e-13), ("latent", el, 1e-14), ("tsquared", et, 1e-13), ("explained", ee, 1e-14), ("mu", em, 4.0 * f64::EPSILON)] {
            assert!(e <= tol, "{fam}: {k} {e:.2e} > {tol:e}");
            let w = worst.get(k).copied().unwrap_or(0.0).max(e);
            worst.insert(k, w);
        }
        let codes: Vec<&str> = env["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap()).collect();
        match case.get("expect_warning").and_then(|v| v.as_str()) {
            Some(w) => assert!(codes.contains(&w), "{fam}: {codes:?}"),
            None => assert!(codes.is_empty(), "{fam}: {codes:?}"),
        }
        assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{fam}: {}", env["trust"]["checks"]);
    }
    assert!(n >= 15 && n_err >= 6);
    println!("{op_id} parity: {n} cases ({n_err} errors); worst {worst:?}");
    let rep = json!({op_id: {"cases": n, "error_cases": n_err, "worst": worst},
        "reference": "mpmath 50 digits (exact centring, svd_r, MATLAB sign rule); numpy.linalg.svd cross-check. Not MATLAB.",
        "tolerance": "coeff 1e-13 absolute, score 1e-13 of max|score| (components within the numerical rank), latent 1e-14 of latent₁, tsquared 1e-13 relative (floor 1), explained 1e-14 of 100, mu 4ε relative"});
    std::fs::write(root().join("reports/parity-pca.json"), serde_json::to_string_pretty(&rep).unwrap() + "\n").unwrap();
}
