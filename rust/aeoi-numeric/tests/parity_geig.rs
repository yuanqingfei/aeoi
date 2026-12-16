//! linalg.decomp.geig (spec v0.4.57, 10.85) against the 60-digit mpmath truth in
//! golden/mpmath/linalg.decomp.geig/0.4.0 (scripts/golden/gen_golden_geig.py). NOT MATLAB.
//!
//! Finite generalized eigenvalues are matched to the truth with the tolerance stored in each golden
//! case; Inf / NaN counts must agree exactly.  Eigenvectors are checked for unit norm, phase, and the
//! projective residual ‖β·A·v − α·B·v‖ / (‖A‖_F·|β| + ‖B‖_F·|α|) (finite λ) or ‖B·v‖ / ‖B‖_F
//! (infinite λ).  alpha/beta consistency is checked for every pair.
use aeoi_core::HostCtx;
use aeoi_core::lti::C64;
use serde_json::{json, Value};
use std::path::PathBuf;

const U: f64 = f64::EPSILON / 2.0;

fn spec_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}

fn num(v: &Value) -> f64 {
    match v {
        Value::String(s) if s == "Inf" => f64::INFINITY,
        Value::String(s) if s == "-Inf" => f64::NEG_INFINITY,
        Value::String(s) if s == "NaN" => f64::NAN,
        Value::String(s) => panic!("unknown nonfinite {s}"),
        x => x.as_f64().expect("number"),
    }
}

fn farr(v: &Value) -> Vec<f64> {
    if v.is_object() {
        v["data"].as_array().unwrap().iter().map(num).collect()
    } else {
        v.as_array().unwrap().iter().map(num).collect()
    }
}

fn carr(v: &Value) -> Vec<C64> {
    if v.is_object() {
        v["data"].as_array().unwrap().iter().map(|z| C64::new(num(&z[0]), num(&z[1]))).collect()
    } else {
        v.as_array().unwrap().iter().map(|z| C64::new(num(&z[0]), num(&z[1]))).collect()
    }
}

fn truth_carr(v: &Value) -> Vec<C64> {
    v.as_array().unwrap().iter().map(|z| C64::new(num(&z[0]), num(&z[1]))).collect()
}

fn key(z: C64) -> (u8, f64, f64, bool) {
    if z.re.is_nan() || z.im.is_nan() {
        (2, 0.0, 0.0, false)
    } else if !z.re.is_finite() || !z.im.is_finite() {
        (1, z.re, z.im.abs(), z.im < 0.0)
    } else {
        (0, z.re, z.im.abs(), z.im < 0.0)
    }
}

fn fro(v: &[C64]) -> f64 {
    v.iter().fold(0.0f64, |acc, z| acc.hypot(z.re.hypot(z.im)))
}

fn matrix_c(v: &Value, n: usize) -> Vec<C64> {
    let c = carr(v);
    assert_eq!(c.len(), n * n, "vectors shape");
    c
}

fn residual(a: &[f64], b: &[f64], n: usize, lam: C64, v: &[C64]) -> f64 {
    let afro = fro(&a.iter().map(|&x| C64::new(x, 0.0)).collect::<Vec<_>>());
    let bfro = fro(&b.iter().map(|&x| C64::new(x, 0.0)).collect::<Vec<_>>());
    let av: Vec<C64> = (0..n).map(|i| {
        let mut s = C64::new(0.0, 0.0);
        for j in 0..n {
            s += C64::new(a[i * n + j], 0.0) * v[j];
        }
        s
    }).collect();
    let bv: Vec<C64> = (0..n).map(|i| {
        let mut s = C64::new(0.0, 0.0);
        for j in 0..n {
            s += C64::new(b[i * n + j], 0.0) * v[j];
        }
        s
    }).collect();
    if !lam.re.is_finite() && !lam.im.is_finite() {
        return 0.0;
    }
    if lam.re.is_infinite() || lam.im.is_infinite() {
        return fro(&bv) / bfro.max(f64::MIN_POSITIVE);
    }
    let d: Vec<C64> = av.iter().zip(&bv).map(|(x, y)| *x - lam * *y).collect();
    fro(&d) / (afro + lam.norm() * bfro).max(f64::MIN_POSITIVE)
}

#[test]
fn parity_geig() {
    let op_id = "linalg.decomp.geig";
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, op_id).unwrap();
    let dir = spec_root().join(format!("golden/mpmath/{op_id}/0.4.0"));
    let mut files: Vec<_> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    let (mut n_cases, mut n_err, mut work) = (0usize, 0usize, 0.0f64);
    let mut worst_res = 0.0f64;
    let mut families = std::collections::BTreeMap::<String, usize>::new();
    for p in &files {
        let case: Value = serde_json::from_str(&std::fs::read_to_string(p).unwrap()).unwrap();
        let fam = case["case_family"].as_str().unwrap().to_string();
        *families.entry(fam.clone()).or_default() += 1;
        let env = op.call(&case["request"], &HostCtx::default());
        n_cases += 1;
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            n_err += 1;
            continue;
        }
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{fam}: {}", env["error"]);
        let case_expected = &case["expected"];
        let r = &env["result"];
        let req = &case["request"];
        let n = req["A"]["shape"][0].as_u64().unwrap() as usize;
        assert_eq!(n * n, farr(&req["A"]).len());
        let a = farr(&req["A"]);
        let b = farr(&req["B"]);
        let got = carr(&r["values"]);
        let want = truth_carr(&case_expected["values_true"]);
        assert_eq!(got.len(), n, "{fam}: values length");
        // ordering
        for k in 1..n {
            assert!(key(got[k - 1]) <= key(got[k]), "{fam}: ordering {:?}", got);
        }
        // classification counts
        let count = |v: &[C64], f: fn(C64) -> bool| v.iter().filter(|&&z| f(z)).count();
        assert_eq!(count(&got, |z| z.re.is_finite() && z.im.is_finite()), count(&want, |z| z.re.is_finite() && z.im.is_finite()), "{fam}: finite count");
        assert_eq!(count(&got, |z| (z.re.is_infinite() || z.im.is_infinite()) && !z.re.is_nan() && !z.im.is_nan()), count(&want, |z| (z.re.is_infinite() || z.im.is_infinite()) && !z.re.is_nan() && !z.im.is_nan()), "{fam}: Inf count");
        assert_eq!(count(&got, |z| z.re.is_nan() || z.im.is_nan()), count(&want, |z| z.re.is_nan() || z.im.is_nan()), "{fam}: NaN count");
        let rel_tol = case_expected["value_rel_tol"].as_f64().unwrap();
        let abs_tol = case_expected["value_abs_tol"].as_f64().unwrap();
        let mut used = vec![false; want.len()];
        for g in &got {
            if !g.re.is_finite() || !g.im.is_finite() {
                continue;
            }
            let j = (0..want.len())
                .filter(|&j| !used[j] && want[j].re.is_finite() && want[j].im.is_finite())
                .min_by(|&x, &y| (g - want[x]).norm().total_cmp(&(g - want[y]).norm()))
                .expect("finite match");
            used[j] = true;
            let tol = (rel_tol * want[j].norm()).max(abs_tol);
            let err = (g - want[j]).norm();
            assert!(err <= tol, "{fam}: value {g:?} vs {:?}, err {err:e} > {tol:e}", want[j]);
            work = work.max(if tol > 0.0 { err / tol } else { 0.0 });
        }
        // alpha / beta consistency
        let al = carr(&r["alpha"]);
        let be = farr(&r["beta"]);
        assert_eq!(al.len(), n, "{fam}: alpha length");
        assert_eq!(be.len(), n, "{fam}: beta length");
        for k in 0..n {
            assert!(al[k].re.is_finite() && al[k].im.is_finite(), "{fam}: alpha nonfinite");
            assert!(be[k].is_finite() && be[k] >= 0.0, "{fam}: beta {}", be[k]);
            let g = got[k];
            if g.re.is_nan() || g.im.is_nan() {
                assert!(al[k].re == 0.0 && al[k].im == 0.0 && be[k] == 0.0, "{fam}: NaN class");
            } else if g.re.is_infinite() || g.im.is_infinite() {
                assert!(be[k] == 0.0 && (al[k].re != 0.0 || al[k].im != 0.0), "{fam}: Inf class");
            } else {
                assert!(be[k] > 0.0, "{fam}: finite beta");
                let ratio = al[k] / be[k];
                assert!((ratio - g).norm() <= 1e-12 * g.norm().max(1e-300), "{fam}: alpha/beta {ratio:?} vs {g:?}");
            }
        }
        // vectors
        let vectors_requested = req.get("vectors").and_then(|v| v.as_bool()).unwrap_or(true);
        if !vectors_requested {
            assert!(r["vectors"].is_null(), "{fam}: vectors should be null");
        } else {
            let vm = matrix_c(&r["vectors"], n);
            for k in 0..n {
                let v: Vec<C64> = (0..n).map(|i| vm[i * n + k]).collect();
                if got[k].re.is_nan() || got[k].im.is_nan() {
                    continue;
                }
                let nrm = v.iter().map(|z| z.norm_sqr()).sum::<f64>().sqrt();
                assert!((nrm - 1.0).abs() < 1e-14, "{fam}: ‖v_{k}‖ = {nrm}");
                let big = v.iter().position(|z| z.norm() == v.iter().map(|x| x.norm()).fold(0.0, f64::max)).unwrap();
                assert!(v[big].im == 0.0 && v[big].re > 0.0, "{fam}: vector {k} phase {:?}", v[big]);
                let res = residual(&a, &b, n, got[k], &v);
                worst_res = worst_res.max(res);
                assert!(res <= 100.0 * n as f64 * U, "{fam}: residual {res:e}");
            }
        }
        let ch = &env["trust"]["checks"];
        assert_eq!(ch["residual_small"], case_expected["residual_small"], "{fam}: residual_small");
        if case_expected["residual_small"] == false {
            assert_eq!(env["receipt"]["evidence"]["claim"], "unverified", "{fam}: claim");
            assert!(env["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.EVIDENCE.POSTCONDITION_FAILED"), "{fam}: missing postcondition warning");
        } else {
            assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{fam}: claim {}", env["warnings"]);
        }
        let codes: Vec<&str> = env["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap()).filter(|c| *c != "W.EVIDENCE.POSTCONDITION_FAILED").collect();
        assert!(codes.is_empty(), "{fam}: unexpected warnings {codes:?}");
        assert_eq!(r["structure"], "qz", "{fam}: structure");
        assert_eq!(r["ordering"], "real_ascending_then_abs_imag_conjugate_pairs_positive_first_nonfinite_last", "{fam}: ordering");
    }
    assert!(n_cases >= 30 && n_err >= 8, "{n_cases} cases, {n_err} errors");
    println!("{op_id} parity: {n_cases} cases ({n_err} errors), worst value error/tolerance {work:.2e}, worst vector residual {worst_res:.2e}");
    let report = json!({
        "operator": op_id,
        "cases": n_cases,
        "error_cases": n_err,
        "families": families,
        "worst_value_error_over_tolerance": work,
        "worst_vector_residual": worst_res,
        "reference": "mpmath 60-digit generalized eigenvalues of the stored f64 pencil (B^-1 A or shift-invert); scipy.linalg.eigvals cross-check where the pencil is regular. Not MATLAB.",
        "tolerance": "finite values: |Δλ| ≤ max(value_rel_tol·|λ_true|, value_abs_tol) (per-case; 1e-9 default, zero eigenvalues 1e-12); Inf/NaN counts exact; vectors residual ≤ 100·n·u"
    });
    std::fs::write(spec_root().join("reports/parity-geig.json"), serde_json::to_string_pretty(&report).unwrap() + "\n").unwrap();
}
