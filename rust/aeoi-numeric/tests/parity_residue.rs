//! fit.poly.residue (spec v0.4.60, 10.88) against known-root mpmath 60-digit Taylor residues.
//! Golden: golden/python-control/fit.poly.residue/0.4.0 (scripts/golden/gen_golden_residue_deconv.py).
//! Repeated poles are grouped like MATLAB mpoles and compared numerically (v0.4.63); a near-repeated case
//! merged by the grouping must fail reconstruction_small;
//! their values are not compared numerically here (only the pole grouping and flags are).
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::path::PathBuf;

fn root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}

fn cvec(o: &Value) -> Vec<(f64, f64)> {
    o["data"].as_array().unwrap().iter().map(|z| (z[0].as_f64().unwrap(), z[1].as_f64().unwrap())).collect()
}

fn fvec(o: &Value) -> Vec<f64> {
    o["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect()
}

fn plain_c(v: &Value) -> Vec<(f64, f64)> {
    v.as_array().unwrap().iter().map(|z| (z[0].as_f64().unwrap(), z[1].as_f64().unwrap())).collect()
}

fn plain_f(v: &Value) -> Vec<f64> {
    v.as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect()
}

fn groups(v: &[(f64, f64)]) -> Vec<usize> {
    let mut out = Vec::new();
    let mut i = 0;
    while i < v.len() {
        let mut j = i + 1;
        while j < v.len() && v[j] == v[i] {
            j += 1;
        }
        out.push(j - i);
        i = j;
    }
    out
}

/// Componentwise relative error over the 1e-8 tolerance (author 2026-12-16, v0.4.63); `floor` keeps exact
/// zeros comparable (1e-12·max|ref| of the vector).
fn one(got: f64, want: f64, floor: f64) -> f64 {
    (got - want).abs() / (1e-8 * want.abs().max(floor).max(1e-300))
}

fn cfloor(v: &[(f64, f64)]) -> f64 {
    1e-12 * v.iter().map(|z| z.0.hypot(z.1)).fold(0.0, f64::max)
}

#[test]
fn parity_residue() {
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, "fit.poly.residue").unwrap();
    let dir = root().join("golden/python-control/fit.poly.residue/0.4.0");
    let mut files: Vec<_> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    let mut cases = 0usize;
    let mut errors = 0usize;
    let mut flagged_n = 0usize;
    let mut worst = 0.0f64;
    for p in files {
        let case: Value = serde_json::from_str(&std::fs::read_to_string(&p).unwrap()).unwrap();
        let fam = case["case_family"].as_str().unwrap();
        let env = op.call(&case["request"], &HostCtx::default());
        cases += 1;
        if let Some(code) = case.get("expected_error") {
            assert_eq!(env["status"], "error", "{fam}: {env}");
            assert_eq!(env["error"]["code"], *code, "{fam}: {}", env["error"]);
            errors += 1;
            continue;
        }
        let want_warnings = case.get("expected_warnings").and_then(|w| w.as_array()).cloned().unwrap_or_default();
        let got_w: Vec<&str> = env["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap()).collect();
        for w in &want_warnings {
            assert!(got_w.contains(&w.as_str().unwrap()), "{fam}: expected warning {w}, got {got_w:?}");
        }
        let flagged = case.get("expect_postcondition_failed").is_some();
        let p = cvec(&env["result"]["p"]);
        let r = cvec(&env["result"]["r"]);
        let k = fvec(&env["result"]["k"]);
        let pref = plain_c(&case["expected"]["p_ref"]);
        let rref = plain_c(&case["expected"]["r_ref"]);
        let kref = plain_f(&case["expected"]["k_ref"]);
        assert_eq!(p.len(), pref.len(), "{fam}: pole count");
        assert_eq!(r.len(), rref.len(), "{fam}: residue count");
        assert_eq!(k.len(), kref.len(), "{fam}: direct-term count");
        assert_eq!(groups(&p), groups(&pref), "{fam}: pole grouping");
        if flagged {
            // v0.4.63: distinct poles merged by MATLAB's grouping; the reconstruction must fail honestly.
            flagged_n += 1;
            assert_eq!(env["status"], "ok_with_warnings", "{fam}: {}", env["error"]);
            assert_eq!(env["trust"]["checks"]["reconstruction_small"], false, "{fam}: {}", env["trust"]);
            assert_eq!(env["receipt"]["evidence"]["claim"], "unverified", "{fam}");
            continue;
        }
        let warned = !want_warnings.is_empty();
        assert_eq!(env["status"], if warned { "ok_with_warnings" } else { "ok" }, "{fam}: {} {}", env["error"], env["warnings"]);
        assert_eq!(env["trust"]["checks"]["reconstruction_small"], true, "{fam}: {}", env["trust"]);
        assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{fam}");
        let (fp, fr) = (cfloor(&pref), cfloor(&rref));
        let fk = 1e-12 * kref.iter().map(|x| x.abs()).fold(0.0, f64::max);
        let cw = |g: (f64, f64), w: (f64, f64), f: f64| -> f64 {
            ((g.0 - w.0).hypot(g.1 - w.1)) / (1e-8 * w.0.hypot(w.1).max(f).max(1e-300))
        };
        for (g, w) in p.iter().zip(&pref) {
            worst = worst.max(cw(*g, *w, fp));
        }
        for (g, w) in r.iter().zip(&rref) {
            worst = worst.max(cw(*g, *w, fr));
        }
        for (g, w) in k.iter().zip(&kref) {
            worst = worst.max(one(*g, *w, fk));
        }
    }
    let report = json!({
        "operator": "fit.poly.residue",
        "cases": cases,
        "error_cases": errors,
        "flagged_cases": flagged_n,
        "worst_value_error_over_tolerance": worst,
        "reference": "known integer roots + 60-digit mpmath Taylor residues, verified by reconstruction; scipy.signal.residue cross-check for simple poles; not MATLAB",
        "tolerance": "componentwise: |x − ref| ≤ 1e-8·max(|ref|, 1e-12·max|ref|) for p, r, k; grouped near-repeated case: reconstruction_small=false, claim unverified, pole grouping checked, values not compared"
    });
    std::fs::write(root().join("reports/parity-residue.json"), serde_json::to_string_pretty(&report).unwrap() + "\n").unwrap();
    println!("fit.poly.residue parity: {cases} cases ({errors} errors, {flagged_n} flagged); worst error/tolerance {worst:.2e}");
}
