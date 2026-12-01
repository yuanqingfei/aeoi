//! control.lti.nyquist and control.lti.dcgain (spec v0.4.36, 10.54 / 10.55) against the golden cases
//! (scripts/golden/gen_golden_nyquist_dcgain.py). NOT MATLAB.
//! nyquist: golden/python-control/control.lti.nyquist/0.4.0. Points are python-control values validated and
//! replaced by 50-digit mpmath values; counts are python-control's, validated by 50-digit root counting (Z − P).
//! Tolerance (parity.yaml): w relative ≤ 1e-14; each point |ΔH| / |H| ≤ 1e-10·κ(ω), κ = 1 + |s| / min_p |s − p|
//! (bode's CF-6 factor); encirclements, P, Z, boundary poles and closed_loop_stable exactly equal (null where the
//! golden is null: critical cases and MIMO, NQ-4 / NQ-6).
//! dcgain: golden/mpmath/control.lti.dcgain/0.4.0, exact rational truth following D-2. Finite values relative
//! ≤ 1e-12 (T2, absolute 1e-14 at 0); "Inf" / "-Inf" / "NaN" exactly equal.
mod common;
use aeoi_core::HostCtx;
use common::*;
use serde_json::{json, Value};

fn cases(root: &str, op: &str) -> Vec<Value> {
    let dir = spec_root().join(format!("golden/{root}/{op}/0.4.0"));
    let mut files: Vec<_> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    files.iter().map(|p| serde_json::from_str(&std::fs::read_to_string(p).unwrap()).unwrap()).collect()
}
fn codes(env: &Value) -> Vec<String> {
    env["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap().to_string()).collect()
}
fn declared(o: &dyn aeoi_core::DynOperator) -> Vec<String> {
    let m = &o.meta().manifest;
    m["warnings"].as_array().unwrap().iter().chain(m["errors"].as_array().unwrap()).map(|x| x.as_str().unwrap().to_string()).collect()
}
/// "Inf" / "-Inf" / "NaN" strings or numbers
fn nf(v: &Value) -> f64 {
    match v.as_str() {
        Some("Inf") => f64::INFINITY,
        Some("-Inf") => f64::NEG_INFINITY,
        Some("NaN") => f64::NAN,
        _ => v.as_f64().unwrap(),
    }
}
fn write_report(op: &str, v: Value) {
    let short = op.rsplit('.').next().unwrap();
    std::fs::write(spec_root().join(format!("reports/parity-{short}.json")), serde_json::to_string_pretty(&v).unwrap() + "\n").unwrap();
}

#[test]
fn parity_nyquist() {
    let op = "control.lti.nyquist";
    let reg = aeoi_control::registry();
    let o = aeoi_control::find(&reg, op).unwrap();
    let decl = declared(o);
    let (mut ok, mut err, mut worst, mut counted) = (0, 0, 0.0f64, 0);
    let mut fams = std::collections::BTreeMap::<String, usize>::new();
    let mut rows = Vec::new();
    for case in cases("python-control", op) {
        let fam = case["case_family"].as_str().unwrap().to_string();
        *fams.entry(fam.clone()).or_default() += 1;
        let env = o.call(&case["request"], &HostCtx::default());
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            assert!(decl.contains(&code.as_str().unwrap().to_string()), "{code} not declared");
            err += 1;
            continue;
        }
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{fam}: {}", env["error"]);
        for c in codes(&env) {
            assert!(decl.contains(&c), "{fam}: warning {c} not declared");
        }
        if let Some(w) = case.get("expect_warning") {
            assert!(codes(&env).contains(&w.as_str().unwrap().to_string()), "{fam}: expected warning {w}");
        }
        for k in ["all_finite", "frequencies_strictly_increasing"] {
            assert_eq!(env["trust"]["checks"][k], true, "{fam}: check {k}");
        }
        let (e, r) = (&case["expected"], &env["result"]);
        // winding_consistent: true when the count is defined, null (na_allowed) otherwise
        let wc = &env["trust"]["checks"]["winding_consistent"];
        if e["encirclements"].is_null() { assert!(wc.is_null(), "{fam}: winding_consistent {wc}") } else { assert_eq!(wc, true, "{fam}: winding check") }
        let (w, we) = (fvec(&r["w"]["value"]["data"]), fvec(&e["w"]));
        assert_eq!(w.len(), we.len());
        let dw = w.iter().zip(&we).map(|(a, b)| (a - b).abs() / b.abs()).fold(0.0, f64::max);
        assert!(dw <= 1e-14, "{fam}: w {dw:e}");
        assert_eq!(r["real"]["value"]["shape"], e["shape"], "{fam}: shape");
        let (re, im) = (fvec(&r["real"]["value"]["data"]), fvec(&r["imag"]["value"]["data"]));
        let (ree, ime, kap) = (fvec(&e["real"]), fvec(&e["imag"]), fvec(&e["kappa"]));
        let nw = we.len();
        let mut ratio = 0.0f64;
        for i in 0..re.len() {
            let d = ((re[i] - ree[i]).powi(2) + (im[i] - ime[i]).powi(2)).sqrt();
            let h = (ree[i] * ree[i] + ime[i] * ime[i]).sqrt().max(f64::MIN_POSITIVE);
            ratio = ratio.max(d / h / (1e-10 * kap[i % nw]));
        }
        assert!(ratio <= 1.0, "{fam}: point error / tolerance {ratio:e}");
        for k in ["encirclements", "open_loop_unstable_poles", "closed_loop_unstable_poles", "boundary_poles", "closed_loop_stable"] {
            assert_eq!(r[k], e[k], "{fam}: {k}");
        }
        if !e["encirclements"].is_null() {
            counted += 1;
            assert_eq!(r["encirclements"].as_i64().unwrap(), r["closed_loop_unstable_poles"].as_i64().unwrap() - r["open_loop_unstable_poles"].as_i64().unwrap(), "{fam}: N = Z − P");
        }
        if let Some(cm) = case.get("column_major_mistake_request") {
            let bad = o.call(cm, &HostCtx::default());
            if bad["status"] != "error" {
                let (bre, bim) = (fvec(&bad["result"]["real"]["value"]["data"]), fvec(&bad["result"]["imag"]["value"]["data"]));
                let dm = (0..bre.len()).map(|i| ((bre[i] - ree[i]).powi(2) + (bim[i] - ime[i]).powi(2)).sqrt() / (ree[i] * ree[i] + ime[i] * ime[i]).sqrt()).fold(0.0, f64::max);
                assert!(dm > 1e3 * 1e-10 * kap.iter().cloned().fold(1.0, f64::max), "{fam}: the column-major request must be caught ({dm:e})");
            }
        }
        worst = worst.max(ratio);
        rows.push(json!({"family": fam, "point_err_over_tol": ratio, "encirclements": r["encirclements"], "Z": r["closed_loop_unstable_poles"], "P": r["open_loop_unstable_poles"], "warnings": codes(&env)}));
        ok += 1;
    }
    assert!(ok >= 30 && err >= 4 && counted >= 30, "{ok} ok, {err} errors, {counted} counted");
    println!("{op} parity: {ok} success + {err} error cases ({counted} with a defined count); worst point error / tolerance {worst:.2e}");
    write_report(op, json!({
        "operator": op,
        "reference": "python-control 0.10.2 nyquist_response / __call__; points validated and replaced by 50-digit mpmath values, counts validated by 50-digit root counting (N = Z − P). Not MATLAB.",
        "cases": ok + err, "error_cases": err, "cases_with_count": counted, "families": fams, "worst_error_over_tolerance": worst,
        "tolerance": "w relative ≤ 1e-14; points |ΔH|/|H| ≤ 1e-10·κ(ω), κ = 1 + |s|/min_p|s − p|; encirclements, P, Z, boundary poles, closed_loop_stable exactly equal",
        "cases_detail": rows}));
}

#[test]
fn parity_dcgain() {
    let op = "control.lti.dcgain";
    let reg = aeoi_control::registry();
    let o = aeoi_control::find(&reg, op).unwrap();
    let decl = declared(o);
    let (mut ok, mut err, mut worst, mut nonfinite, mut differs) = (0, 0, 0.0f64, 0, 0);
    let mut fams = std::collections::BTreeMap::<String, usize>::new();
    let mut rows = Vec::new();
    for case in cases("mpmath", op) {
        let fam = case["case_family"].as_str().unwrap().to_string();
        *fams.entry(fam.clone()).or_default() += 1;
        let env = o.call(&case["request"], &HostCtx::default());
        if let Some(code) = case.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {}", env["error"]);
            assert!(decl.contains(&code.as_str().unwrap().to_string()), "{code} not declared");
            err += 1;
            continue;
        }
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{fam}: {}", env["error"]);
        for c in codes(&env) {
            assert!(decl.contains(&c), "{fam}: warning {c} not declared");
        }
        if let Some(w) = case.get("expect_warning") {
            assert!(codes(&env).contains(&w.as_str().unwrap().to_string()), "{fam}: expected warning {w}");
        }
        for k in ["residual_small", "freqresp_agrees"] {
            let c = &env["trust"]["checks"][k];
            assert!(c == true || c.is_null(), "{fam}: check {k} = {c}");
        }
        let (e, r) = (&case["expected"], &env["result"]);
        assert_eq!(r["dcgain"]["value"]["shape"], e["shape"], "{fam}: shape");
        let got: Vec<f64> = r["dcgain"]["value"]["data"].as_array().unwrap().iter().map(nf).collect();
        let want: Vec<f64> = e["dcgain"].as_array().unwrap().iter().map(nf).collect();
        let mut ratio = 0.0f64;
        for (g, w) in got.iter().zip(&want) {
            if w.is_finite() {
                ratio = ratio.max((g - w).abs() / (1e-12 * w.abs()).max(1e-14));
            } else {
                nonfinite += 1;
                assert!((w.is_nan() && g.is_nan()) || g == w, "{fam}: {g} vs {w}");
            }
        }
        assert!(ratio <= 1.0, "{fam}: error / tolerance {ratio:e}");
        assert_eq!(r["evaluated_at"]["value"].as_f64().unwrap(), f(&e["evaluated_at"]), "{fam}: s0");
        differs += case.get("python_control_differs").is_some() as usize;
        worst = worst.max(ratio);
        rows.push(json!({"family": fam, "err_over_tol": ratio, "method": r["method"], "warnings": codes(&env)}));
        ok += 1;
    }
    assert!(ok >= 30 && err >= 2 && nonfinite >= 5, "{ok} ok, {err} errors, {nonfinite} non-finite entries");
    println!("{op} parity: {ok} success + {err} error cases; {nonfinite} non-finite entries; worst error / tolerance {worst:.2e}");
    write_report(op, json!({
        "operator": op,
        "reference": "exact rational arithmetic (Python fractions) / mpmath following D-2; cross-checked with python-control 0.10.2 where it is defined. Not MATLAB.",
        "cases": ok + err, "error_cases": err, "families": fams, "nonfinite_entries": nonfinite, "cases_where_python_control_differs": differs,
        "worst_error_over_tolerance": worst, "tolerance": "finite: |Δ| ≤ max(1e-12·|ref|, 1e-14); Inf / -Inf / NaN exactly equal",
        "cases_detail": rows}));
}
