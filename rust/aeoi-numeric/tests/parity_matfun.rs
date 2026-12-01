//! linalg.func.expm, linalg.decomp.schur, linalg.system.lstsq (spec v0.4.38, 10.56–10.58)
//! against the 50-digit mpmath truth in golden/mpmath/<op>/0.4.0
//! (scripts/golden/gen_golden_expm_schur_lstsq.py; scipy used only as a V-11 cross-check). NOT MATLAB.
//!
//! expm: ‖ΔE‖_F/‖E‖_F ≤ 64·n·u·max(1, κ_est or ‖A‖_F).
//! schur: invariants only — reconstruction, orthogonality/unitarity, quasi-triangular structure,
//!        matched block-eigenvalue set (not elementwise U, T).
//! lstsq: ‖ΔX‖_F/‖X‖_F ≤ 64·max(m, n)·u·max(1, κ_r); rank equals the truth; residual norms agree.
mod common_nf {
    use serde_json::Value;
    pub fn f(v: &Value) -> f64 {
        match v.as_str() {
            Some("Inf") => f64::INFINITY,
            Some("-Inf") => f64::NEG_INFINITY,
            Some("NaN") => f64::NAN,
            _ => v.as_f64().unwrap(),
        }
    }
    pub fn fvec(v: &Value) -> Vec<f64> {
        v.as_array().unwrap().iter().map(f).collect()
    }
}
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::path::PathBuf;

const U: f64 = f64::EPSILON / 2.0;

fn spec_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}
fn cases(op: &str) -> Vec<Value> {
    let dir = spec_root().join(format!("golden/mpmath/{op}/0.4.0"));
    let mut files: Vec<_> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().path()).collect();
    files.sort();
    files.iter().map(|p| serde_json::from_str(&std::fs::read_to_string(p).unwrap()).unwrap()).collect()
}
fn codes(env: &Value) -> Vec<String> {
    env["warnings"].as_array().unwrap().iter().map(|w| w["code"].as_str().unwrap().to_string()).filter(|c| c != "W.EVIDENCE.POSTCONDITION_FAILED").collect()
}
fn declared(o: &dyn aeoi_core::DynOperator) -> Vec<String> {
    let m = &o.meta().manifest;
    m["warnings"].as_array().unwrap().iter().chain(m["errors"].as_array().unwrap()).map(|x| x.as_str().unwrap().to_string()).collect()
}
fn relf(a: &[f64], b: &[f64]) -> f64 {
    assert_eq!(a.len(), b.len());
    let d: f64 = a.iter().zip(b).map(|(x, y)| (x - y) * (x - y)).sum::<f64>().sqrt();
    let n: f64 = b.iter().map(|y| y * y).sum::<f64>().sqrt();
    if d == 0.0 { 0.0 } else { d / n.max(f64::MIN_POSITIVE) }
}
fn write_report(op: &str, v: Value) {
    let short = op.rsplit('.').next().unwrap();
    std::fs::write(spec_root().join(format!("reports/parity-{short}.json")), serde_json::to_string_pretty(&v).unwrap() + "\n").unwrap();
}

fn mat(v: &Value) -> (Vec<f64>, usize, usize) {
    let a = &v["A"];
    let sh = a["shape"].as_array().unwrap();
    let (m, n) = (sh[0].as_u64().unwrap() as usize, sh[1].as_u64().unwrap() as usize);
    (common_nf::fvec(&a["data"]), m, n)
}
fn fro(a: &[f64]) -> f64 {
    a.iter().map(|x| x * x).sum::<f64>().sqrt()
}
fn gemm(a: &[f64], m: usize, n: usize, b: &[f64], k: usize) -> Vec<f64> {
    let mut c = vec![0.0; m * k];
    for i in 0..m {
        for t in 0..n {
            let av = a[i * n + t];
            if av != 0.0 {
                for j in 0..k {
                    c[i * k + j] += av * b[t * k + j];
                }
            }
        }
    }
    c
}

#[test]
fn parity_expm() {
    let op = "linalg.func.expm";
    let reg = aeoi_numeric::registry();
    let o = aeoi_numeric::find(&reg, op).unwrap();
    let decl = declared(o);
    let (mut ok, mut err, mut worst) = (0, 0, 0.0f64);
    let mut fams = std::collections::BTreeMap::<String, usize>::new();
    let mut rows = Vec::new();
    for case in cases(op) {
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
        assert_eq!(env["trust"]["checks"]["residual_small"], true, "{fam}: residual_small");
        assert_eq!(env["trust"]["checks"]["all_finite"], true, "{fam}");
        let (e, r) = (&case["expected"], &env["result"]);
        let got = common_nf::fvec(&r["E"]["data"]);
        let want = common_nf::fvec(&e["E"]);
        let ds = relf(&got, &want);
        let n = e["shape"][0].as_u64().unwrap() as usize;
        // scale tolerance by a cheap proxy for κ: max(1, ‖A‖_F, reported estimate)
        let (a, n_, _) = mat(&case["request"]);
        assert_eq!(n, n_);
        // scale from the suite (kappa_lower stored with the case) and ‖A‖_F — not the implementation's estimate (CF-8)
        let kappa = match e.get("kappa_lower") {
            Some(Value::Null) | None => fro(&a).max(1.0),
            Some(v) => { let k = common_nf::f(&v); if k.is_finite() { k.max(1.0).max(fro(&a)) } else { fro(&a).max(1.0) } }
        };
        let ratio = ds / (64.0 * n as f64 * U * kappa);
        assert!(ratio <= 1.0, "{fam}: {ds:e} vs tol (κ={kappa})");
        worst = worst.max(ratio);
        rows.push(json!({"family": fam, "rel": ds, "ratio": ratio, "squarings": r["squarings"]}));
        ok += 1;
    }
    assert!(ok >= 15 && err >= 2, "{ok} ok, {err} errors");
    println!("{op} parity: {ok} success + {err} error cases; worst error / tolerance {worst:.2e}");
    write_report(op, json!({"operator": op, "reference": "mpmath 50-digit expm of the stored f64 data; scipy.linalg.expm cross-check (V-11). Not MATLAB.",
        "cases": ok + err, "error_cases": err, "families": fams, "worst_error_over_tolerance": worst,
        "tolerance": "‖ΔE‖_F/‖E‖_F ≤ 64·n·u·max(1, κ_est or ‖A‖_F)", "cases_detail": rows}));
}

fn unpack_real(m: &Value, n: usize) -> Vec<f64> {
    let d = common_nf::fvec(&m["data"]);
    assert_eq!(d.len(), n * n, "real matrix length");
    d
}
fn unpack_c(m: &Value, rows: usize, cols: usize) -> Vec<(f64, f64)> {
    let d = m["data"].as_array().unwrap();
    assert_eq!(d.len(), rows * cols);
    d.iter().map(|z| (z[0].as_f64().unwrap(), z[1].as_f64().unwrap())).collect()
}

#[test]
fn parity_schur() {
    let op = "linalg.decomp.schur";
    let reg = aeoi_numeric::registry();
    let o = aeoi_numeric::find(&reg, op).unwrap();
    let decl = declared(o);
    let (mut ok, mut err, mut worst) = (0, 0, 0.0f64);
    let mut fams = std::collections::BTreeMap::<String, usize>::new();
    let mut rows = Vec::new();
    for case in cases(op) {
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
        let r = &env["result"];
        let ch = &env["trust"]["checks"];
        assert_eq!(ch["reconstructs"], true, "{fam}: reconstructs {}", env["trust"]);
        assert_eq!(ch["all_finite"], true, "{fam}");
        let form = r["form"].as_str().unwrap();
        assert_eq!(form, case["expected"]["form"].as_str().unwrap());
        if form == "real" {
            assert_eq!(ch["orthogonal"], true, "{fam}: orthogonal");
            assert!(ch["unitary"].is_null(), "{fam}: unitary na");
        } else {
            assert_eq!(ch["unitary"], true, "{fam}: unitary");
            assert!(ch["orthogonal"].is_null(), "{fam}: orthogonal na");
        }
        let n = case["expected"]["n"].as_u64().unwrap() as usize;
        let (a, n_, _) = mat(&case["request"]);
        assert_eq!(n, n_);
        // reconstruction / orthogonality recomputed here
        let (recon, ortho) = if form == "real" {
            let u = unpack_real(&r["U"], n);
            let t = unpack_real(&r["T"], n);
            // quasi-triangular: below subdiagonal is 0
            for i in 0..n {
                for j in 0..i.saturating_sub(1) {
                    assert_eq!(t[i * n + j], 0.0, "{fam}: T[{i},{j}] below subdiagonal");
                }
            }
            let ut = gemm(&u, n, n, &t, n); // U T
            let utuh = { // (U T) Uᵀ
                let mut c = vec![0.0; n * n];
                for i in 0..n {
                    for k in 0..n {
                        let av = ut[i * n + k];
                        if av != 0.0 {
                            for j in 0..n {
                                c[i * n + j] += av * u[j * n + k]; // Uᵀ[k,j] = U[j,k]
                            }
                        }
                    }
                }
                c
            };
            let rec = relf(&utuh, &a);
            let mut gram = vec![0.0; n * n];
            for i in 0..n {
                for j in 0..n {
                    gram[i * n + j] = (0..n).map(|k| u[k * n + i] * u[k * n + j]).sum(); // Uᵀ U
                }
            }
            let mut eye = vec![0.0; n * n];
            for i in 0..n { eye[i * n + i] = 1.0; }
            let og = relf(&gram, &eye);
            (rec, og)
        } else {
            let u = unpack_c(&r["U"], n, n);
            let t = unpack_c(&r["T"], n, n);
            for i in 0..n {
                for j in 0..i {
                    let (re, im) = t[i * n + j];
                    assert!(re == 0.0 && im == 0.0, "{fam}: T[{i},{j}] not upper triangular ({re},{im})");
                }
            }
            // A ≈ U T Uᴴ
            // UT[i,j] = Σ_k U[i,k] T[k,j]
            let mut ut = vec![(0.0, 0.0); n * n];
            for i in 0..n {
                for j in 0..n {
                    let (mut re, mut im) = (0.0, 0.0);
                    for k in 0..n {
                        let (ur, ui) = u[i * n + k];
                        let (tr, ti) = t[k * n + j];
                        re += ur * tr - ui * ti;
                        im += ur * ti + ui * tr;
                    }
                    ut[i * n + j] = (re, im);
                }
            }
            let mut recs = 0.0f64;
            for i in 0..n {
                for j in 0..n {
                    let (mut re, mut im) = (0.0, 0.0);
                    for k in 0..n {
                        let (ur, ui) = ut[i * n + k];
                        let (vr, vi) = u[j * n + k]; // Uᴴ[k,j] = conj U[j,k]
                        re += ur * vr + ui * vi;
                        im += -ur * vi + ui * vr;
                    }
                    recs += (re - a[i * n + j]).powi(2) + im.powi(2);
                }
            }
            let rec = recs.sqrt() / fro(&a).max(f64::MIN_POSITIVE);
            // Uᴴ U ≈ I
            let mut og = 0.0f64;
            for i in 0..n {
                for j in 0..n {
                    let (mut re, mut im) = (0.0, 0.0);
                    for k in 0..n {
                        let (ur, ui) = u[k * n + i];
                        let (vr, vi) = u[k * n + j];
                        re += ur * vr + ui * vi;
                        im += -ui * vr + ur * vi;
                    }
                    let er = re - if i == j { 1.0 } else { 0.0 };
                    og += er * er + im * im;
                }
            }
            (rec, og.sqrt() / (n as f64).sqrt())
        };
        let thr = 100.0 * n as f64 * U;
        assert!(recon <= thr, "{fam}: reconstruction {recon:e} > {thr:e}");
        assert!(ortho <= thr, "{fam}: ortho/unitary {ortho:e} > {thr:e}");
        // matched eigenvalue set
        let got = unpack_c(&r["values"], n, 1);
        let want: Vec<(f64, f64)> = case["expected"]["values"].as_array().unwrap().iter().map(|z| (z[0].as_f64().unwrap(), z[1].as_f64().unwrap())).collect();
        assert_eq!(got.len(), want.len());
        let mut used = vec![false; got.len()];
        let mut pe = 0.0f64;
        for w in &want {
            let (j, d) = got.iter().enumerate().filter(|(j, _)| !used[*j]).map(|(j, g)| (j, ((g.0 - w.0).powi(2) + (g.1 - w.1).powi(2)).sqrt())).fold((usize::MAX, f64::INFINITY), |b, c| if c.1 < b.1 { c } else { b });
            used[j] = true;
            pe = pe.max(d / (w.0 * w.0 + w.1 * w.1).sqrt().max(1.0));
        }
        let pr = pe / (64.0 * n as f64 * U);
        assert!(pr <= 1.0, "{fam}: eig set {pe:e}");
        worst = worst.max(recon / thr).max(ortho / thr).max(pr);
        rows.push(json!({"family": fam, "recon": recon, "ortho": ortho, "eig_rel": pe, "form": form}));
        ok += 1;
    }
    assert!(ok >= 15 && err >= 2, "{ok} ok, {err} errors");
    println!("{op} parity: {ok} success + {err} error cases; worst invariant error / tolerance {worst:.2e}");
    write_report(op, json!({"operator": op, "reference": "mpmath 50-digit eigenvalues of the stored f64 data; invariants (reconstruction, orthogonality/unitarity, quasi-triangular structure, matched eig set). scipy.linalg.schur used only as a V-11 cross-check of the eig set. Not MATLAB.",
        "cases": ok + err, "error_cases": err, "families": fams, "worst_error_over_tolerance": worst,
        "tolerance": "recon/ortho ≤ 100·n·u; matched eig set |Δ|/max(1,|λ|) ≤ 64·n·u", "cases_detail": rows}));
}

#[test]
fn parity_lstsq() {
    let op = "linalg.system.lstsq";
    let reg = aeoi_numeric::registry();
    let o = aeoi_numeric::find(&reg, op).unwrap();
    let decl = declared(o);
    let (mut ok, mut err, mut worst) = (0, 0, 0.0f64);
    let mut fams = std::collections::BTreeMap::<String, usize>::new();
    let mut rows = Vec::new();
    for case in cases(op) {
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
            assert!(codes(&env).contains(&w.as_str().unwrap().to_string()), "{fam}: expected {w}, got {:?}", codes(&env));
        }
        let (e, r) = (&case["expected"], &env["result"]);
        let ambiguous = case.get("expect_warning").and_then(|v| v.as_str()) == Some("W.NUMERICAL.RANK_AMBIGUOUS");
        if !ambiguous {
            assert_eq!(r["rank"], e["rank"], "{fam}: rank");
            assert_eq!(env["trust"]["checks"]["rank_well_separated"], true, "{fam}");
            assert_eq!(env["trust"]["checks"]["residual_small"], true, "{fam}: residual_small {}", env["trust"]);
            assert_eq!(env["trust"]["checks"]["min_norm"], true, "{fam}: min_norm");
        } else {
            assert_eq!(env["trust"]["checks"]["rank_well_separated"], false, "{fam}: should flag ambiguous");
        }
        let got = common_nf::fvec(&r["X"]["data"]);
        let want = common_nf::fvec(&e["X"]);
        let ds = relf(&got, &want);
        let m = e["m"].as_u64().unwrap() as usize;
        let n = e["n"].as_u64().unwrap() as usize;
        let kappa = e["cond_r"].as_f64().unwrap_or(1.0).max(1.0);
        let ratio = ds / (64.0 * m.max(n) as f64 * U * kappa);
        if !ambiguous {
            assert!(ratio <= 1.0, "{fam}: {ds:e} vs tol (κ={kappa})");
            let rn = common_nf::fvec(&r["residual_norms"]["data"]);
            let rnw = common_nf::fvec(&e["residual_norms"]);
            let dr = relf(&rn, &rnw);
            assert!(dr <= 1e-10 || rn.iter().zip(&rnw).all(|(a, b)| (a - b).abs() <= 1e-12 * b.abs().max(1.0)), "{fam}: residual_norms {dr:e}");
        }
        worst = worst.max(if ambiguous { 0.0 } else { ratio });
        rows.push(json!({"family": fam, "rel": ds, "ratio": ratio, "rank": r["rank"], "warnings": codes(&env)}));
        ok += 1;
    }
    assert!(ok >= 15 && err >= 2, "{ok} ok, {err} errors");
    println!("{op} parity: {ok} success + {err} error cases; worst error / tolerance {worst:.2e}");
    write_report(op, json!({"operator": op, "reference": "mpmath 50-digit SVD of the stored f64 data, same rank cut as linalg.subspace.rank / pinv (X-4c); numpy.linalg.lstsq cross-check (V-11) when the rank is unambiguous. Not MATLAB.",
        "cases": ok + err, "error_cases": err, "families": fams, "worst_error_over_tolerance": worst,
        "tolerance": "‖ΔX‖_F/‖X‖_F ≤ 64·max(m, n)·u·max(1, κ_r); rank exact; residual norms agree", "cases_detail": rows}));
}
