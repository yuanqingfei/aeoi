//! control.lti.balreal (spec v0.4.61, 10.90) against scipy ordered-Schur / Lyapunov / SVD golden
//! cases. Golden: golden/python-control/control.lti.balreal/0.4.0
//! (scripts/golden/gen_golden_balreal.py). TL/TR are not unique: this parity test checks g and the
//! structural invariants (TL·TR = I, similarity, block diagonal, balanced Gramians), not TL/TR
//! element-wise against a reference transformation. NOT MATLAB output.
mod common;
use aeoi_core::sysalg::{lyap_bs, LyapKind};
use aeoi_core::HostCtx;
use common::*;
use nalgebra::DMatrix;
use serde_json::{json, Value};

fn load() -> Vec<(String, Value)> {
    let dir = spec_root().join("golden/python-control/control.lti.balreal/0.4.0");
    let mut v: Vec<(String, Value)> = std::fs::read_dir(&dir)
        .unwrap_or_else(|_| panic!("missing {}", dir.display()))
        .map(|e| e.unwrap().path())
        .filter(|p| p.extension().map(|x| x == "json").unwrap_or(false))
        .map(|p| {
            let name = p.file_name().unwrap().to_string_lossy().into_owned();
            (name, serde_json::from_str(&std::fs::read_to_string(&p).unwrap()).unwrap())
        })
        .collect();
    v.sort_by(|a, b| a.0.cmp(&b.0));
    v
}

fn mat(o: &Value) -> DMatrix<f64> {
    let shape = o["shape"].as_array().unwrap();
    let (m, n) = (shape[0].as_u64().unwrap() as usize, shape[1].as_u64().unwrap() as usize);
    let data: Vec<f64> = o["data"].as_array().unwrap().iter().map(f).collect();
    DMatrix::from_row_slice(m, n, &data)
}

fn gvec(o: &Value) -> Vec<f64> {
    o["data"].as_array().unwrap().iter().map(f).collect()
}

fn rel(a: &DMatrix<f64>, b: &DMatrix<f64>) -> f64 {
    if a.shape() != b.shape() {
        return f64::INFINITY;
    }
    let d = (a - b).norm();
    if d == 0.0 {
        0.0
    } else {
        d / b.norm().max(1.0)
    }
}

fn call(req: &Value) -> Value {
    let reg = aeoi_control::registry();
    let o = aeoi_control::find(&reg, "control.lti.balreal").unwrap();
    let env = o.call(req, &HostCtx::default());
    let m = &o.meta().manifest;
    if env["status"] == "error" {
        assert!(m["errors"].as_array().unwrap().iter().any(|c| c == &env["error"]["code"]), "undeclared error {}", env["error"]["code"]);
    }
    for w in env["warnings"].as_array().unwrap() {
        let code = &w["code"];
        assert!(code == "W.EVIDENCE.POSTCONDITION_FAILED" || m["warnings"].as_array().unwrap().iter().any(|c| c == code), "undeclared warning {code}");
    }
    env
}

#[test]
fn parity_balreal() {
    let mut cases = 0usize;
    let mut errors = 0usize;
    let mut worst_ratio = 0.0f64;
    let mut worst_g = 0.0f64;
    for (file, case) in load() {
        cases += 1;
        let fam = case["case_family"].as_str().unwrap();
        let name = format!("{fam}/{}", &file[..12.min(file.len())]);
        let env = call(&case["request"]);
        if let Some(code) = case.get("expected_error") {
            assert_eq!(env["status"], "error", "{name}: expected error {code}");
            assert_eq!(env["error"]["code"], *code, "{name}");
            errors += 1;
            continue;
        }
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{name}: {}", env["error"]);
        for w in case.get("expected_warnings").and_then(|x| x.as_array()).cloned().unwrap_or_default() {
            assert!(env["warnings"].as_array().unwrap().iter().any(|x| x["code"] == w), "{name}: missing {w}");
        }
        assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{name}");
        for k in ["balanced", "block_diagonal", "transform_invertible", "all_finite"] {
            assert_eq!(env["trust"]["checks"][k], true, "{name}: {k}");
        }
        let e = &case["expected"];
        let r = &env["result"];
        let g = gvec(&r["g"]);
        let gref: Vec<f64> = e["g_ref"].as_array().unwrap().iter().map(f).collect();
        assert_eq!(g.len(), gref.len(), "{name}: g length");
        let ns = e["stable_count"].as_u64().unwrap() as usize;
        assert_eq!(ns, gref.iter().filter(|x| x.is_finite()).count(), "{name}: stable count");
        let gmax = gref.iter().cloned().filter(|x| x.is_finite()).fold(0.0_f64, f64::max);
        let gmin = gref.iter().cloned().filter(|x| x.is_finite()).fold(f64::INFINITY, f64::min);
        let gtol = 1e-10 * if ns == 0 { 1.0 } else { (gmax / gmin).max(1.0) };
        let mut gerr = 0.0f64;
        for (a, b) in g.iter().zip(&gref) {
            if b.is_finite() {
                assert!(a.is_finite(), "{name}: finite g expected at stable slot");
                gerr = gerr.max((a - b).abs() / b.abs().max(1.0));
            } else {
                assert!(a.is_infinite() && *a > 0.0, "{name}: Inf expected at unstable slot");
            }
        }
        worst_g = worst_g.max(gerr);
        worst_ratio = worst_ratio.max(gerr / gtol);
        let (tl, tr) = (mat(&r["TL"]), mat(&r["TR"]));
        let (a_ref, b_ref, c_ref, d_ref) = (mat(&e["ss_ref"]["A"]), mat(&e["ss_ref"]["B"]), mat(&e["ss_ref"]["C"]), mat(&e["ss_ref"]["D"]));
        let (a_b, b_b, c_b, d_b) = (mat(&r["system"]["A"]), mat(&r["system"]["B"]), mat(&r["system"]["C"]), mat(&r["system"]["D"]));
        let n = a_ref.nrows();
        let id = DMatrix::identity(n, n);
        let e_tr = (tl.clone() * tr.clone() - &id).norm() / (tl.norm() * tr.norm()).max(1.0);
        assert!(e_tr <= 1e-8, "{name}: TL*TR {e_tr:.2e}");
        worst_ratio = worst_ratio.max(e_tr / 1e-8);
        let e_sim = rel(&a_b, &(&tl * &a_ref * &tr)).max(rel(&b_b, &(&tl * &b_ref))).max(rel(&c_b, &(&c_ref * &tr))).max(rel(&d_b, &d_ref));
        assert!(e_sim <= 1e-8, "{name}: similarity {e_sim:.2e}");
        worst_ratio = worst_ratio.max(e_sim / 1e-8);
        let cross = if ns > 0 && ns < n {
            a_b.view((0, ns), (ns, n - ns)).norm().max(a_b.view((ns, 0), (n - ns, ns)).norm())
        } else {
            0.0
        };
        let e_cross = cross / a_b.norm().max(1.0);
        assert!(e_cross <= 1e-8, "{name}: cross blocks {e_cross:.2e}");
        worst_ratio = worst_ratio.max(e_cross / 1e-8);
        if ns > 0 {
            let a_s = a_b.view((0, 0), (ns, ns)).into_owned();
            let b_s = b_b.rows(0, ns).into_owned();
            let c_s = c_b.columns(0, ns).into_owned();
            let kind = if case["request"]["system"].get("ts").and_then(|x| x.as_f64()).unwrap_or(0.0) > 0.0 { LyapKind::Discrete } else { LyapKind::Continuous };
            let qc = &b_s * b_s.transpose();
            let qo = c_s.transpose() * &c_s;
            let (wc, _) = lyap_bs(&a_s, &qc, kind).expect("Wc");
            let (wo, _) = lyap_bs(&a_s.transpose(), &qo, kind).expect("Wo");
            let (wc, wo) = ((&wc + wc.transpose()) * 0.5, (&wo + wo.transpose()) * 0.5);
            let dg = DMatrix::from_fn(ns, ns, |i, j| if i == j { g[i] } else { 0.0 });
            let e_bal = (wc - &dg).norm().max((wo - &dg).norm()) / g[0].max(f64::MIN_POSITIVE);
            assert!(e_bal <= 1e-8, "{name}: balanced Gramians {e_bal:.2e}");
            worst_ratio = worst_ratio.max(e_bal / 1e-8);
        }
    }
    let report = json!({
        "operator": "control.lti.balreal",
        "cases": cases,
        "success_cases": cases - errors,
        "error_cases": errors,
        "worst_g_error": worst_g,
        "worst_error_over_tolerance": worst_ratio,
        "reference": "scipy ordered real Schur + Lyapunov + Cholesky/SVD, 60-digit mpmath cross-check on small cases; TL/TR are not unique; NOT MATLAB output",
        "tolerance": "g relative ≤ 1e-10·max(1, g_max/g_min); TL·TR=I, similarity, block structure and balanced Gramians ≤ 1e-8; non-minimal inputs must be E.DOMAIN.NONMINIMAL_REALIZATION"
    });
    std::fs::write(spec_root().join("reports/parity-balreal.json"), serde_json::to_string_pretty(&report).unwrap() + "\n").unwrap();
    println!("control.lti.balreal parity: {cases} cases ({errors} errors); worst g {worst_g:.2e}; worst error/tol {worst_ratio:.2e}");
}
