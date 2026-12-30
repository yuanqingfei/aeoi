//! Published examples of the aeoi-numeric operators (examples/<id>/): each request reproduces its published
//! response bit-for-bit on the same platform (platform + cpu_features + libm, spec P-1), agrees with the
//! reference values in reference.python-control.json, and the error example gives its published code with a
//! remediation. Not MATLAB.
use aeoi_core::HostCtx;
use serde_json::Value;
use std::path::PathBuf;

fn root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}

#[test]
fn pdepe_example() {
    let id = "pde.parabolic.pdepe";
    for (req, response) in [("request.json","response.success.json"), ("request.robin.json","response.robin.json")] {
        let env = call(id, &read(&format!("examples/{id}/{req}")));
        assert_eq!(env["status"], if req == "request.json" { "ok_with_warnings" } else { "ok" }, "{}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("examples/{id}/{response}")), id);
    }
    let e = call(id, &read(&format!("examples/{id}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.GRID");
    assert!(!e["error"]["remediation"].is_null());
}
fn read(rel: &str) -> Value {
    serde_json::from_str(&std::fs::read_to_string(root().join(rel)).unwrap_or_else(|e| panic!("{rel}: {e}"))).unwrap()
}
fn call(op: &str, req: &Value) -> Value {
    let reg = aeoi_numeric::registry();
    aeoi_numeric::find(&reg, op).unwrap().call(req, &HostCtx::default())
}
fn same_platform(a: &Value, b: &Value) -> bool {
    ["platform", "cpu_features", "libm"].iter().all(|k| a["reproducibility"][k] == b["reproducibility"][k] && !a["reproducibility"][k].is_null())
}
fn assert_hash_on_same_platform(env: &Value, published: &Value, what: &str) {
    if same_platform(env, published) {
        assert_eq!(env["reproducibility"]["output_hash"], published["reproducibility"]["output_hash"], "{what}");
    } else {
        println!("{what}: bitwise comparison skipped (different platform / cpu_features / libm)");
    }
}
fn cmax(a: &Value, b: &Value) -> f64 {
    let (a, b) = (a.as_array().unwrap(), b.as_array().unwrap());
    assert_eq!(a.len(), b.len());
    a.iter().zip(b).map(|(x, y)| (x[0].as_f64().unwrap() - y[0].as_f64().unwrap()).hypot(x[1].as_f64().unwrap() - y[1].as_f64().unwrap())).fold(0.0, f64::max)
}

/// v0.4.7: request.json (50 Hz + 120 Hz, one-sided, 1 kHz) and request.complex.json (complex exponential,
/// ortho) against numpy.fft; request.error.json (complex input with sides = one) is an F-8 option conflict.
#[test]
fn fft_example() {
    let op = "signal.spectral.fft";
    let dir = format!("examples/{op}");
    let rf = read(&format!("{dir}/reference.python-control.json"));
    for (rq, rs) in [("request.json", "response.success.json"), ("request.complex.json", "response.complex.json"), ("request.fft2.json", "response.fft2.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert_eq!(env["status"], "ok", "{rq}: {}", env["error"]);
        assert_eq!(env["operator"]["build"].as_str().unwrap().split(' ').next(), Some("aeoi-numeric"), "build names the implementing crate");
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        assert!(cmax(&env["result"]["X"]["data"], &rf[rq]["X"]) <= 1e-12, "{rq}: X vs numpy");
        assert_eq!(env["result"]["frequency"]["value"]["data"].as_array().unwrap().len(), rf[rq]["frequency"].as_array().unwrap().len());
        if rq == "request.fft2.json" {
            assert_eq!(env["result"]["dimension"], 2);
            assert_eq!(env["result"]["frequency_row"]["value"]["data"].as_array().unwrap().len(), rf[rq]["frequency_row"].as_array().unwrap().len());
        }
    }
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.OPTION_CONFLICT");
    assert_eq!(e["error"]["code"], read(&format!("{dir}/response.error.json"))["error"]["code"]);
    assert!(!e["error"]["remediation"].as_array().unwrap().is_empty(), "remediation");
}

/// v0.4.8: request.json (damped oscillator, rtol 1e-8) agrees with scipy RK45 within T4; request.vdp.json
/// (Van der Pol μ = 1 at the default rtol 1e-3, like ode45's defaults) is flagged by the a-posteriori estimate:
/// tolerance_consistent fails and /y is declared unreliable (W.EVIDENCE.POSTCONDITION_FAILED); request.error.json
/// is an E.VALIDATION.EXPRESSION with the 0-based position of the syntax error (spec 3.15).
#[test]
fn ode_example() {
    let op = "ode.ivp.solve";
    let dir = format!("examples/{op}");
    let rf = read(&format!("{dir}/reference.python-control.json"));
    for (rq, rs, rtol, atol) in [("request.json", "response.success.json", 1e-8, 1e-6), ("request.ode15s.json", "response.ode15s.json", 1e-6, 1e-9), ("request.ode23.json", "response.ode23.json", 1e-6, 1e-9), ("request.vdp.json", "response.vdp.json", 1e-3, 1e-6)] {
        let req = read(&format!("{dir}/{rq}"));
        let env = call(op, &req);
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{rq}: {}", env["error"]);
        assert_eq!(env["operator"]["build"].as_str().unwrap().split(' ').next(), Some("aeoi-numeric"));
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        let got: Vec<f64> = env["result"]["y"]["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        let want: Vec<f64> = rf[rq]["y"].as_array().unwrap().iter().flat_map(|r| r.as_array().map(|a| a.clone()).unwrap_or_else(|| vec![r.clone()])).map(|v| v.as_f64().unwrap()).collect();
        assert_eq!(got.len(), want.len(), "{rq}: y size");
        let rtol = req.get("rtol").and_then(|v| v.as_f64()).unwrap_or(rtol);
        let atol = req.get("atol").and_then(|v| v.as_f64()).unwrap_or(atol);
        let d = got.iter().zip(&want).map(|(a, b)| (a - b).abs() / (atol + rtol * b.abs())).fold(0.0, f64::max);
        assert!(d <= 10.0, "{rq}: vs scipy RK45/RK23 {d:.3e} × tol");
        assert_eq!(env["result"]["method"], if rq == "request.ode15s.json" { "ode15s" } else if rq == "request.ode23.json" { "ode23" } else { "ode45" }, "{rq}: method echo");
    }
    // v0.4.47: ode23 at rtol 1e-6 over 15 s: the actual global error (3.2e-6) is ~300× the tolerance; the a-posteriori
    // estimate (2.9e-6) sees it and the result is flagged, exactly like the reference RK23 would be
    let o23 = call(op, &read(&format!("{dir}/request.ode23.json")));
    assert_eq!(o23["trust"]["checks"]["tolerance_consistent"], false, "ode23 example is flagged");
    let vdp = call(op, &read(&format!("{dir}/request.vdp.json")));
    assert_eq!(vdp["trust"]["checks"]["tolerance_consistent"], false, "default tolerances on Van der Pol are flagged");
    assert!(vdp["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.EVIDENCE.POSTCONDITION_FAILED"));
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.EXPRESSION");
    assert_eq!(e["error"]["code"], read(&format!("{dir}/response.error.json"))["error"]["code"]);
    assert_eq!(e["error"]["details"]["position"], 12);
    assert!(!e["error"]["remediation"].as_array().unwrap().is_empty(), "remediation");
}

/// v0.4.10: request.json (3×3, x = [1, −2, 3] exactly), request.lsq.json (straight-line least squares),
/// request.ill.json (Hilbert 13: W.NUMERICAL.ILL_CONDITIONED, rcond < ε), request.error.json (2×3:
/// E.DOMAIN.UNDERDETERMINED with an ask_user remedy).
#[test]
fn linsolve_example() {
    let op = "linalg.system.solve";
    let dir = format!("examples/{op}");
    let rf = read(&format!("{dir}/reference.python-control.json"));
    for (rq, rs) in [("request.json", "response.success.json"), ("request.lsq.json", "response.lsq.json"), ("request.ill.json", "response.ill.json")] {
        let req = read(&format!("{dir}/{rq}"));
        let env = call(op, &req);
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{rq}: {}", env["error"]);
        assert_eq!(env["operator"]["build"].as_str().unwrap().split(' ').next(), Some("aeoi-numeric"));
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        if rq == "request.ill.json" {
            assert!(env["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.NUMERICAL.ILL_CONDITIONED"));
            continue;
        }
        let got: Vec<f64> = env["result"]["x"]["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        let want: Vec<f64> = rf[rq]["x_true"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        for (g, w) in got.iter().zip(&want) {
            assert!((g - w).abs() <= 1e-14 * w.abs().max(1.0), "{rq}: {g} vs {w}");
        }
    }
    // LS-10: refused by the QR rank test, solved exactly on request.
    let mut req = read(&format!("{dir}/request.fallback.json"));
    let env = call(op, &req);
    assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.fallback.json")), "exact fallback example");
    assert_eq!(env["result"]["method"], "exact_normal_equations");
    assert_eq!(env["trust"]["error_estimate"]["accuracy_assessment"]["verdict"], "satisfied");
    req.as_object_mut().unwrap().remove("fallback");
    assert_eq!(call(op, &req)["error"]["code"], "E.NUMERICAL.RANK_UNRELIABLE");
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.DOMAIN.UNDERDETERMINED");
    assert_eq!(e["error"]["code"], read(&format!("{dir}/response.error.json"))["error"]["code"]);
    assert_eq!(e["error"]["remediation"][0]["kind"], "ask_user");
}

/// v0.4.10: the same step-like data through pchip (request.json: stays within each interval, monotone) and
/// spline (request.spline.json: overshoots below 0 and above 4); request.error.json has a query outside the
/// data range → E.DOMAIN.EXTRAPOLATION_REQUIRED with three patches, each needing the user's confirmation.
#[test]
fn interp1_example() {
    let op = "interp.grid.interp1";
    let dir = format!("examples/{op}");
    let rf = read(&format!("{dir}/reference.python-control.json"));
    for (rq, rs) in [("request.json", "response.success.json"), ("request.makima.json", "response.makima.json"), ("request.spline.json", "response.spline.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert_eq!(env["status"], "ok", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        let got: Vec<f64> = env["result"]["yq"]["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        let want: Vec<f64> = rf[rq]["yq"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        for (g, w) in got.iter().zip(&want) {
            assert!((g - w).abs() <= 1e-12 * 4.0, "{rq}: {g} vs {w}");
        }
        let (lo, hi) = got.iter().fold((f64::INFINITY, f64::NEG_INFINITY), |(a, b), &v| (a.min(v), b.max(v)));
        if rq == "request.json" {
            assert!(lo >= 0.0 && hi <= 4.0, "pchip stays in the data range");
        } else if rq == "request.spline.json" {
            assert!(lo < 0.0 && hi > 4.0, "spline overshoots on step data");
        }
    }
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.DOMAIN.EXTRAPOLATION_REQUIRED");
    let rem = e["error"]["remediation"].as_array().unwrap();
    assert_eq!(rem.len(), 3);
    assert!(rem.iter().all(|r| r["requires_user_confirmation"] == true));
}

/// v0.4.11: polyfit — request.json (quadratic, std errors), request.ill.json (years, degree 4: warns with a
/// center_scale suggestion), request.error.json (two distinct x for degree 2 → UNDERDETERMINED).
#[test]
fn polyfit_example() {
    let op = "fit.poly.polyfit";
    let dir = format!("examples/{op}");
    let rf = read(&format!("{dir}/reference.python-control.json"));
    for (rq, rs) in [("request.json", "response.success.json"), ("request.ill.json", "response.ill.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        let got: Vec<f64> = env["result"]["p"]["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        let want: Vec<f64> = rf[rq]["p_true"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        let tol = if rq == "request.ill.json" { 1e-9 } else { 1e-14 };
        for (g, w) in got.iter().zip(&want) {
            assert!((g - w).abs() <= tol * w.abs().max(1e-300), "{rq}: {g} vs {w}");
        }
        if rq == "request.ill.json" {
            let w = env["warnings"].as_array().unwrap().iter().find(|w| w["code"] == "W.NUMERICAL.ILL_CONDITIONED").unwrap();
            assert_eq!(w["remediation"][0]["requires_user_confirmation"], true);
            assert_eq!(w["remediation"][0]["patch"][0]["value"], "center_scale");
        }
    }
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.DOMAIN.UNDERDETERMINED");
    assert_eq!(e["error"]["remediation"][0]["requires_user_confirmation"], true);
}

/// v0.4.11: eig — symmetric tridiagonal (request.json), companion matrix with a conjugate pair
/// (request.general.json), Jordan block (request.defective.json: warns, the three vectors coincide).
#[test]
fn eig_example() {
    let op = "linalg.decomp.eig";
    let dir = format!("examples/{op}");
    let rf = read(&format!("{dir}/reference.python-control.json"));
    for (rq, rs) in [("request.json", "response.success.json"), ("request.general.json", "response.general.json"), ("request.defective.json", "response.defective.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        let got = &env["result"]["values"]["data"];
        let want = &rf[rq]["values_true"];
        for k in 0..want.as_array().unwrap().len() {
            let (gr, gi) = match &got[k] {
                Value::Array(p) => (p[0].as_f64().unwrap(), p[1].as_f64().unwrap()),
                v => (v.as_f64().unwrap(), 0.0),
            };
            let (wr, wi) = (want[k][0].as_f64().unwrap(), want[k][1].as_f64().unwrap());
            assert!((gr - wr).hypot(gi - wi) <= 1e-13, "{rq}: λ_{k}");
        }
        assert_eq!(env["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.NUMERICAL.ILL_CONDITIONED"), rq == "request.defective.json", "{rq}");
    }
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.SHAPE");
}

/// v0.4.11: svd — thin (request.json) and full with a rank-deficient matrix (request.full.json: rank 2).
#[test]
fn svd_example() {
    let op = "linalg.decomp.svd";
    let dir = format!("examples/{op}");
    let rf = read(&format!("{dir}/reference.python-control.json"));
    for (rq, rs) in [("request.json", "response.success.json"), ("request.full.json", "response.full.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert_eq!(env["status"], "ok", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        let got: Vec<f64> = env["result"]["s"]["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        let want: Vec<f64> = rf[rq]["s_true"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        for (g, w) in got.iter().zip(&want) {
            assert!((g - w).abs() <= 1e-14 * want[0], "{rq}: {g} vs {w}");
        }
    }
    assert_eq!(call(op, &read(&format!("{dir}/request.full.json")))["result"]["rank"], 2);
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.SHAPE");
}

/// v0.4.12: butter — digital low-pass from Hz + sample rate, analog low-pass (an LTI system), order 20 at
/// Wn = 0.01 (b/a useless: warns); request.error.json gives cutoff_hz without a sample rate.
#[test]
fn butter_example() {
    let op = "signal.design.butter";
    let dir = format!("examples/{op}");
    let rf = read(&format!("{dir}/reference.python-control.json"));
    for (rq, rs) in [("request.json", "response.success.json"), ("request.analog.json", "response.analog.json"), ("request.ill.json", "response.ill.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        if rq == "request.ill.json" {
            assert!(env["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.NUMERICAL.ILL_CONDITIONED"));
            continue;
        }
        for key in ["b", "a"] {
            let got: Vec<f64> = env["result"][key].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
            let want: Vec<f64> = rf[rq][format!("{key}_true")].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
            let m = want.iter().fold(0.0f64, |m, v| m.max(v.abs()));
            for (g, w) in got.iter().zip(&want) {
                assert!((g - w).abs() <= 1e-13 * m, "{rq} {key}: {g} vs {w}");
            }
        }
    }
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.OPTION_CONFLICT");
}

/// v0.4.12: filter — a butter sos on a test signal, a first-order IIR impulse response (0.1·0.9^n), and an
/// unstable recursion (warns); request.error.json has a0 = 0.
#[test]
fn filter_example() {
    let op = "signal.filter.filter";
    let dir = format!("examples/{op}");
    let rf = read(&format!("{dir}/reference.python-control.json"));
    for (rq, rs) in [("request.json", "response.success.json"), ("request.ba.json", "response.ba.json"), ("request.unstable.json", "response.unstable.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        assert_eq!(env["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.DOMAIN.UNSTABLE_SYSTEM"), rq == "request.unstable.json");
    }
    let env = call(op, &read(&format!("{dir}/request.ba.json")));
    let got: Vec<f64> = env["result"]["y"]["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
    let want: Vec<f64> = rf["request.ba.json"]["y_true"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
    for (g, w) in got.iter().zip(&want) {
        assert!((g - w).abs() <= 1e-16, "{g} vs {w}");
    }
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.ZERO_DENOMINATOR");
}

/// v0.4.13: fzero — Kepler's equation on a bracket, cos(x) = x from x0 alone (bracket searched: warns), tan(x)
/// on [1, 2] (the sign change is a pole: post-condition not_a_pole fails); no sign change → error.
#[test]
fn fzero_example() {
    let op = "nonlinear.root.fzero";
    let dir = format!("examples/{op}");
    let rf = read(&format!("{dir}/reference.python-control.json"));
    for (rq, rs) in [("request.json", "response.success.json"), ("request.x0.json", "response.x0.json"), ("request.pole.json", "response.pole.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        match rq {
            "request.json" => assert!((env["result"]["x"].as_f64().unwrap() - rf[rq]["x_true"].as_f64().unwrap()).abs() <= 4.0 * f64::EPSILON),
            "request.x0.json" => assert_eq!(env["warnings"][0]["code"], "W.DOMAIN.BRACKET_SEARCHED"),
            _ => assert_eq!(env["trust"]["checks"]["not_a_pole"], false),
        }
    }
    assert_eq!(call(op, &read(&format!("{dir}/request.error.json")))["error"]["code"], "E.DOMAIN.NO_SIGN_CHANGE");
}

/// v0.4.13: fsolve — predator–prey equilibrium (exact (3, 2)), a double root (warns), x² + 1 = 0 (no real
/// root: LOCAL_MINIMUM with the best point).
#[test]
fn fsolve_example() {
    let op = "nonlinear.system.fsolve";
    let dir = format!("examples/{op}");
    for (rq, rs) in [("request.json", "response.success.json"), ("request.double_root.json", "response.double_root.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
    }
    let env = call(op, &read(&format!("{dir}/request.json")));
    assert!((env["result"]["x"][0].as_f64().unwrap() - 3.0).abs() <= 1e-15 && (env["result"]["x"][1].as_f64().unwrap() - 2.0).abs() <= 1e-15);
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.NUMERICAL.LOCAL_MINIMUM");
    assert!(e["error"]["details"]["best"]["x"].is_array());
}

/// v0.4.14: linprog (vertex (1.6, 1.2) with multipliers; no default bounds → UNBOUNDED), fmincon (HS071,
/// f = 17.014017…; infeasible disk → NO_CONVERGENCE with the best point), fminsearch (non-smooth |x − 1| + 2|y + 2|;
/// iteration limit → NO_CONVERGENCE).
#[test]
fn optim_examples() {
    for (op, code) in [("optim.linear.linprog", "E.DOMAIN.UNBOUNDED"), ("optim.local.fmincon", "E.NUMERICAL.NO_CONVERGENCE"), ("optim.local.fminsearch", "E.NUMERICAL.NO_CONVERGENCE")] {
        let dir = format!("examples/{op}");
        let env = call(op, &read(&format!("{dir}/request.json")));
        assert_eq!(env["status"], "ok", "{op}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.success.json")), &format!("{op}: bitwise example"));
        assert_eq!(call(op, &read(&format!("{dir}/request.error.json")))["error"]["code"], code, "{op}");
    }
    let f = call("optim.local.fmincon", &read("examples/optim.local.fmincon/request.json"))["result"]["fval"].as_f64().unwrap();
    assert!((f - 17.0140172891563).abs() < 1e-9, "{f}");
}

/// v0.4.15: integral (∫ exp(−x²) over ℝ = √π; 1/√x on [0, 1] = 2; 1/x² across 0 → NON_FINITE_EVALUATION),
/// trapz (sin on 11 points of [0, π] with cumulative sums; no spacing → OPTION_CONFLICT).
#[test]
fn quad_examples() {
    let op = "calculus.quadrature.integral";
    for (rq, rs, want) in [("request.json", "response.success.json", std::f64::consts::PI.sqrt()), ("request.singular.json", "response.singular.json", 2.0)] {
        let env = call(op, &read(&format!("examples/{op}/{rq}")));
        assert_hash_on_same_platform(&env, &read(&format!("examples/{op}/{rs}")), &format!("{op} {rq}"));
        assert!((env["result"]["value"].as_f64().unwrap() - want).abs() <= 1e-10 * want, "{rq}");
    }
    assert_eq!(call(op, &read(&format!("examples/{op}/request.error.json")))["error"]["code"], "E.NUMERICAL.NON_FINITE_EVALUATION");
    let op = "calculus.quadrature.trapz";
    let env = call(op, &read(&format!("examples/{op}/request.json")));
    assert_hash_on_same_platform(&env, &read(&format!("examples/{op}/response.success.json")), op);
    assert_eq!(env["result"]["cumulative"]["shape"], serde_json::json!([11]));
    assert_eq!(call(op, &read(&format!("examples/{op}/request.error.json")))["error"]["code"], "E.VALIDATION.OPTION_CONFLICT");
}

/// v0.4.20: polyval — request.json (cubic at four points), request.ill.json ((x − 1)⁶ expanded, near the
/// sixfold root: compensated Horner is exact to the last bit where numpy loses every digit), request.error.json
/// (complex x → DTYPE).
#[test]
fn polyval_example() {
    let op = "fit.poly.polyval";
    let dir = format!("examples/{op}");
    let rf = read(&format!("{dir}/reference.python-control.json"));
    for (rq, rs) in [("request.json", "response.success.json"), ("request.ill.json", "response.ill.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert_eq!(env["status"], "ok", "{rq}: {env}");
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        let y = env["result"]["y"]["data"].as_array().unwrap();
        let b = env["result"]["error_bound"]["data"].as_array().unwrap();
        for (k, t) in rf[rq]["y_true"].as_array().unwrap().iter().enumerate() {
            let (y, b, t) = (y[k].as_f64().unwrap(), b[k].as_f64().unwrap(), t.as_f64().unwrap());
            assert!((y - t).abs() <= b + f64::EPSILON * t.abs(), "{rq}[{k}]: {y} vs {t}");
        }
    }
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.DTYPE");
}

/// v0.4.20: roots — request.json (x³ − 6x² + 11x − 6: roots 1, 2, 3), request.cluster.json ((x − 1)²(x + 2):
/// the double root is reported as a cluster), request.error.json (zero polynomial).
#[test]
fn roots_example() {
    let op = "fit.poly.roots";
    let dir = format!("examples/{op}");
    let rf = read(&format!("{dir}/reference.python-control.json"));
    for (rq, rs) in [("request.json", "response.success.json"), ("request.cluster.json", "response.cluster.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        let got = env["result"]["roots"]["data"].as_array().unwrap();
        let rad = env["result"]["error_radius"]["data"].as_array().unwrap();
        for t in rf[rq]["roots_true"].as_array().unwrap() {
            let (tr, ti) = (t[0].as_f64().unwrap(), t[1].as_f64().unwrap());
            assert!(got.iter().zip(rad).any(|(z, r)| (z[0].as_f64().unwrap() - tr).hypot(z[1].as_f64().unwrap() - ti) <= r.as_f64().unwrap()), "{rq}: {t}");
        }
        assert_eq!(env["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.ACCURACY.CLUSTERED_ROOTS"), rq == "request.cluster.json", "{rq}");
    }
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.DOMAIN.ZERO_POLYNOMIAL");
}

/// v0.4.22: inv — request.json ([[4, 7], [2, 6]]: inverse [[0.6, −0.7], [−0.2, 0.4]]), request.ill.json (Hilbert 13:
/// a result with W.NUMERICAL.ILL_CONDITIONED and /X listed as unreliable), request.error.json (rank 1 → SINGULAR).
#[test]
fn inv_example() {
    let op = "linalg.matrix.inv";
    let dir = format!("examples/{op}");
    let rf = read(&format!("{dir}/reference.python-control.json"));
    for (rq, rs) in [("request.json", "response.success.json"), ("request.ill.json", "response.ill.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        if rq == "request.ill.json" {
            assert!(env["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.NUMERICAL.ILL_CONDITIONED"));
            assert_eq!(env["trust"]["checks"]["forward_error_below_one"], false);
            continue;
        }
        let got = env["result"]["X"]["data"].as_array().unwrap();
        for (g, w) in got.iter().zip(rf[rq]["X_true"].as_array().unwrap()) {
            let (g, w) = (g.as_f64().unwrap(), w.as_f64().unwrap());
            assert!((g - w).abs() <= 1e-15 * w.abs().max(1.0), "{rq}: {g} vs {w}");
        }
    }
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.NUMERICAL.SINGULAR");
    assert_eq!(e["error"]["remediation"][0]["kind"], "ask_user");
}

/// v0.4.22: det — request.json (det = −16), request.singular.json (magic(4): the computed det is a tiny non-zero
/// number, flagged zero_within_error), request.error.json (3×2 → SHAPE).
#[test]
fn det_example() {
    let op = "linalg.matrix.det";
    let dir = format!("examples/{op}");
    let rf = read(&format!("{dir}/reference.python-control.json"));
    for (rq, rs) in [("request.json", "response.success.json"), ("request.singular.json", "response.singular.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        let t = rf[rq]["det_true"].as_f64().unwrap();
        assert_eq!(env["result"]["zero_within_error"], t == 0.0, "{rq}");
        if t != 0.0 {
            assert!((env["result"]["det"].as_f64().unwrap() - t).abs() <= 1e-13 * t.abs(), "{rq}");
        }
    }
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.SHAPE");
}

/// v0.4.23: rank / basis / pinv / norm / cond examples — bitwise on the same platform, plus the facts each
/// example is there to show.
#[test]
fn subspace_examples() {
    let cases: [(&str, &[(&str, &str)], &str); 5] = [
        ("linalg.subspace.rank", &[("request.json", "response.success.json"), ("request.ambiguous.json", "response.ambiguous.json")], "E.VALIDATION.SHAPE"),
        ("linalg.subspace.basis", &[("request.json", "response.success.json")], "E.VALIDATION.DTYPE"),
        ("linalg.matrix.pinv", &[("request.json", "response.success.json"), ("request.ambiguous.json", "response.ambiguous.json")], "E.VALIDATION.SHAPE"),
        ("linalg.matrix.norm", &[("request.json", "response.success.json"), ("request.matrix.json", "response.matrix.json")], "E.VALIDATION.RANGE"),
        ("linalg.matrix.cond", &[("request.json", "response.success.json"), ("request.ill.json", "response.ill.json")], "E.VALIDATION.SHAPE"),
    ];
    for (op, pairs, err) in cases {
        let dir = format!("examples/{op}");
        for (rq, rs) in pairs.iter() {
            let env = call(op, &read(&format!("{dir}/{rq}")));
            assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{op} {rq}: {}", env["error"]);
            assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
            let warned = |c: &str| env["warnings"].as_array().unwrap().iter().any(|w| w["code"] == c);
            if rq.contains("ambiguous") {
                assert!(warned("W.NUMERICAL.RANK_AMBIGUOUS"), "{op} {rq}");
            }
            if rq.contains("ill") {
                assert!(warned("W.NUMERICAL.ILL_CONDITIONED"), "{op} {rq}");
            }
        }
        let e = call(op, &read(&format!("{dir}/request.error.json")));
        assert_eq!(e["error"]["code"], err, "{op}");
    }
    assert_eq!(call("linalg.subspace.rank", &read("examples/linalg.subspace.rank/request.json"))["result"]["rank"], 2);
    assert_eq!(call("linalg.matrix.norm", &read("examples/linalg.matrix.norm/request.json"))["result"]["norm"], 5.0);
    assert_eq!(call("linalg.matrix.norm", &read("examples/linalg.matrix.norm/request.matrix.json"))["result"]["norm"], 7.0);
}

/// v0.4.24: lu / qr / chol examples — bitwise on the same platform, plus what each example shows.
#[test]
fn decomp_examples() {
    let cases: [(&str, &[(&str, &str)], &str); 3] = [
        ("linalg.decomp.lu", &[("request.json", "response.success.json"), ("request.singular.json", "response.singular.json")], "E.VALIDATION.SHAPE"),
        ("linalg.decomp.qr", &[("request.json", "response.success.json"), ("request.full.json", "response.full.json")], "E.VALIDATION.SHAPE"),
        ("linalg.decomp.chol", &[("request.json", "response.success.json")], "E.DOMAIN.NOT_POSITIVE_DEFINITE"),
    ];
    for (op, pairs, err) in cases {
        let dir = format!("examples/{op}");
        for (rq, rs) in pairs.iter() {
            let env = call(op, &read(&format!("{dir}/{rq}")));
            assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{op} {rq}: {}", env["error"]);
            assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        }
        let e = call(op, &read(&format!("{dir}/request.error.json")));
        assert_eq!(e["error"]["code"], err, "{op}");
    }
    let s = call("linalg.decomp.lu", &read("examples/linalg.decomp.lu/request.singular.json"));
    assert!(s["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.NUMERICAL.ZERO_PIVOT"));
    let a = call("linalg.decomp.chol", &read("examples/linalg.decomp.chol/request.asymmetric.json"));
    assert_eq!(a["error"]["code"], "E.VALIDATION.NOT_SYMMETRIC");
    assert_eq!(a["error"]["remediation"][0]["requires_user_confirmation"], true);
}

/// v0.4.26: quadprog (MATLAB's documentation example; indefinite H → NOT_POSITIVE_DEFINITE) and fminbnd
/// (sin on [0, 2π] → 3π/2; two valleys on [−2.5, 3]: the shallow one is returned and the probe flags the deeper).
#[test]
fn minimize_examples() {
    let op = "optim.quadratic.quadprog";
    let env = call(op, &read(&format!("examples/{op}/request.json")));
    assert_eq!(env["status"], "ok", "{}", env["error"]);
    assert_hash_on_same_platform(&env, &read(&format!("examples/{op}/response.success.json")), "quadprog example");
    let x: Vec<f64> = env["result"]["x"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
    assert!((x[0] - 2.0 / 3.0).abs() < 1e-14 && (x[1] - 4.0 / 3.0).abs() < 1e-14, "{x:?}");
    assert_eq!(call(op, &read(&format!("examples/{op}/request.error.json")))["error"]["code"], "E.DOMAIN.NOT_POSITIVE_DEFINITE");
    let op = "optim.scalar.fminbnd";
    for (rq, rs) in [("request.json", "response.success.json"), ("request.valleys.json", "response.valleys.json")] {
        let env = call(op, &read(&format!("examples/{op}/{rq}")));
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("examples/{op}/{rs}")), &format!("{op} {rq}"));
        let warned = env["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.ACCURACY.BETTER_POINT_FOUND");
        assert_eq!(warned, rq == "request.valleys.json", "{rq}");
    }
    let x = call(op, &read(&format!("examples/{op}/request.json")))["result"]["x"].as_f64().unwrap();
    assert!((x - 1.5 * std::f64::consts::PI).abs() < 1e-4);
    assert_eq!(call(op, &read(&format!("examples/{op}/request.error.json")))["error"]["code"], "E.VALIDATION.RANGE");
}

/// v0.4.32: filtfilt (2nd-order Butterworth b/a on a noisy step; 8th-order Butterworth sos; integrator a = [1, −1]
/// has no steady state → NO_STEADY_STATE) and freqz (4th-order Butterworth on 8 points of [0, π); b = [1, 1] on the
/// whole circle hits its zero at ω = π → ZERO_ON_GRID; a = [1, −1] puts a pole on ω = 0 → POLE_ON_GRID).
#[test]
fn zerophase_examples() {
    let op = "signal.filter.filtfilt";
    for (rq, rs) in [("request.json", "response.success.json"), ("request.sos.json", "response.sos.json")] {
        let env = call(op, &read(&format!("examples/{op}/{rq}")));
        assert_eq!(env["status"], "ok", "{rq}: {}", env["error"]);
        assert_eq!(env["trust"]["checks"]["difference_equation"], true, "{rq}");
        assert_hash_on_same_platform(&env, &read(&format!("examples/{op}/{rs}")), &format!("{op} {rq}"));
    }
    let e = call(op, &read(&format!("examples/{op}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.DOMAIN.NO_STEADY_STATE", "{}", e["error"]);
    let op = "signal.design.freqz";
    for (rq, rs, warn) in [("request.json", "response.success.json", false), ("request.zero.json", "response.zero.json", true)] {
        let env = call(op, &read(&format!("examples/{op}/{rq}")));
        assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("examples/{op}/{rs}")), &format!("{op} {rq}"));
        let z = env["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.NUMERICAL.ZERO_ON_GRID");
        assert_eq!(z, warn, "{rq}: {}", env["warnings"]);
    }
    let h = call(op, &read(&format!("examples/{op}/request.json")))["result"]["h"]["data"][0].clone();
    assert!((h[0].as_f64().unwrap() - 1.0).abs() < 1e-14 && h[1].as_f64().unwrap().abs() < 1e-14, "DC gain {h}");
    assert_eq!(call(op, &read(&format!("examples/{op}/request.error.json")))["error"]["code"], "E.NUMERICAL.POLE_ON_GRID");
}

/// v0.4.33: cheby1 (4th order, 0.5 dB ripple, passband edge 50 Hz at 1 kHz; 3rd-order analog; missing ripple →
/// SCHEMA) and cheby2 (6th order, 60 dB, stopband edge 100 Hz; 4th-order 48–52 Hz band-stop, whose b/a is flagged;
/// edge above Nyquist).
#[test]
fn cheby_examples() {
    for (op, files, err) in [
        ("signal.design.cheby1", [("request.json", "response.success.json"), ("request.analog.json", "response.analog.json")], "E.VALIDATION.SCHEMA"),
        ("signal.design.cheby2", [("request.json", "response.success.json"), ("request.bandstop.json", "response.bandstop.json")], "E.DOMAIN.ABOVE_NYQUIST"),
    ] {
        for (rq, rs) in files {
            let env = call(op, &read(&format!("examples/{op}/{rq}")));
            // the narrow 48–52 Hz band-stop is 8th order: b/a loses accuracy and is flagged (BW-4); zpk and sos stay good
            let want = if rq == "request.bandstop.json" { "ok_with_warnings" } else { "ok" };
            assert_eq!(env["status"], want, "{op} {rq}: {} {}", env["error"], env["warnings"]);
            assert_eq!(env["trust"]["checks"]["edge_gain"], true, "{op} {rq}");
            assert_eq!(env["trust"]["checks"]["sos_consistent"], if rq == "request.analog.json" { Value::Null } else { Value::Bool(true) }, "{op} {rq}");
            assert_hash_on_same_platform(&env, &read(&format!("examples/{op}/{rs}")), &format!("{op} {rq}"));
        }
        assert_eq!(call(op, &read(&format!("examples/{op}/request.error.json")))["error"]["code"], err, "{op}");
    }
    // cheby1 even order: DC gain −Rp dB (b/a sums)
    let r = call("signal.design.cheby1", &read("examples/signal.design.cheby1/request.json"))["result"].clone();
    let s = |v: &Value| v.as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).sum::<f64>();
    let dc = s(&r["b"]) / s(&r["a"]);
    assert!((20.0 * dc.log10() + 0.5).abs() < 1e-9, "DC gain {dc}");
}

/// v0.4.38: expm / schur / lstsq examples — bitwise on the same platform, plus the facts each
/// example is there to show.
#[test]
fn matfun_examples() {
    let cases: [(&str, &[(&str, &str)], &str); 3] = [
        ("linalg.func.expm", &[("request.json", "response.success.json"), ("request.jordan.json", "response.jordan.json")], "E.NUMERICAL.OVERFLOW"),
        ("linalg.decomp.schur", &[("request.json", "response.success.json"), ("request.complex.json", "response.complex.json")], "E.VALIDATION.SHAPE"),
        ("linalg.system.lstsq", &[("request.json", "response.success.json"), ("request.underdetermined.json", "response.underdetermined.json")], "E.VALIDATION.SHAPE"),
    ];
    for (op, pairs, err) in cases {
        let dir = format!("examples/{op}");
        for (rq, rs) in pairs.iter() {
            let env = call(op, &read(&format!("{dir}/{rq}")));
            assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{op} {rq}: {}", env["error"]);
            assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        }
        let e = call(op, &read(&format!("{dir}/request.error.json")));
        assert_eq!(e["error"]["code"], err, "{op}");
        assert!(!e["error"]["remediation"].as_array().unwrap().is_empty(), "{op}: remediation");
    }
    // rotation: exp((π/2)·[[0, 1], [−1, 0]]) = [[0, 1], [−1, 0]]
    let e = call("linalg.func.expm", &read("examples/linalg.func.expm/request.json"));
    let d = e["result"]["E"]["data"].as_array().unwrap();
    let at = |i: usize| d[i].as_f64().unwrap();
    assert!((at(0)).abs() < 1e-14 && (at(1) - 1.0).abs() < 1e-14 && (at(2) + 1.0).abs() < 1e-14 && (at(3)).abs() < 1e-14, "rotation expm {d:?}");
    assert_eq!(e["trust"]["checks"]["residual_small"], true);
    // Jordan: exp([[2, 1], [0, 2]]) = e² · [[1, 1], [0, 1]]
    let e = call("linalg.func.expm", &read("examples/linalg.func.expm/request.jordan.json"));
    let d = e["result"]["E"]["data"].as_array().unwrap();
    let c = 2.0f64.exp();
    let at = |i: usize| d[i].as_f64().unwrap();
    assert!((at(0) - c).abs() / c < 1e-12 && (at(1) - c).abs() / c < 1e-12 && at(2).abs() < 1e-12 && (at(3) - c).abs() / c < 1e-12, "jordan expm {d:?}");
    // overflow must not be returned as Inf entries
    let e = call("linalg.func.expm", &read("examples/linalg.func.expm/request.error.json"));
    assert_eq!(e["error"]["code"], "E.NUMERICAL.OVERFLOW");
    assert_eq!(e["error"]["retryable"], false);
    // schur of the rotation: eigenvalues ±i
    let s = call("linalg.decomp.schur", &read("examples/linalg.decomp.schur/request.json"));
    assert_eq!(s["trust"]["checks"]["reconstructs"], true);
    assert_eq!(s["trust"]["checks"]["orthogonal"], true);
    assert!(s["trust"]["checks"]["unitary"].is_null());
    let v = s["result"]["values"]["data"].as_array().unwrap();
    // two values, {i, −i}, order follows T
    let ev: Vec<(f64, f64)> = v.iter().map(|z| (z[0].as_f64().unwrap(), z[1].as_f64().unwrap())).collect();
    assert_eq!(ev.len(), 2);
    let ok = ev.iter().all(|(re, im)| re.abs() < 1e-12 && (im.abs() - 1.0).abs() < 1e-12) && ev[0].1 * ev[1].1 < 0.0;
    assert!(ok, "schur values {ev:?}");
    let c = call("linalg.decomp.schur", &read("examples/linalg.decomp.schur/request.complex.json"));
    assert_eq!(c["result"]["form"], "complex");
    assert_eq!(c["trust"]["checks"]["unitary"], true);
    assert!(c["trust"]["checks"]["orthogonal"].is_null());
    // lstsq overdetermined: X = [3.5, 1.4]
    let l = call("linalg.system.lstsq", &read("examples/linalg.system.lstsq/request.json"));
    let x = l["result"]["X"]["data"].as_array().unwrap();
    assert!((x[0].as_f64().unwrap() - 3.5).abs() < 1e-12 && (x[1].as_f64().unwrap() - 1.4).abs() < 1e-12, "lstsq {x:?}");
    assert_eq!(l["result"]["rank"], 2);
    assert_eq!(l["trust"]["checks"]["min_norm"], true);
    // underdetermined min-norm: [−1, 1, 0]
    let u = call("linalg.system.lstsq", &read("examples/linalg.system.lstsq/request.underdetermined.json"));
    let x = u["result"]["X"]["data"].as_array().unwrap();
    assert!((x[0].as_f64().unwrap() + 1.0).abs() < 1e-12 && (x[1].as_f64().unwrap() - 1.0).abs() < 1e-12 && x[2].as_f64().unwrap().abs() < 1e-12, "underdetermined {x:?}");
}


/// v0.4.39: moments / quantile examples — bitwise on the same platform, plus the facts each
/// example is there to show.
#[test]
fn stats_examples() {
    let op = "stats.describe.moments";
    let dir = format!("examples/{op}");
    let env = call(op, &read(&format!("{dir}/request.json")));
    assert_eq!(env["status"], "ok", "{env}");
    assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.success.json")), "moments request: bitwise example");
    assert_eq!(env["result"]["mean"], 2.5);
    let v = env["result"]["var"].as_f64().unwrap();
    assert!((v - 5.0 / 3.0).abs() < 1e-15, "var {v}");
    assert_eq!(env["result"]["normalization"], "sample");
    assert_eq!(env["trust"]["checks"]["moments_consistent"], true);
    let o = call(op, &read(&format!("{dir}/request.omitnan.json")));
    assert_eq!(o["status"], "ok", "{o}");
    assert_hash_on_same_platform(&o, &read(&format!("{dir}/response.omitnan.json")), "moments omitnan: bitwise example");
    assert_eq!(o["result"]["mean"], 2.0);
    assert_eq!(o["result"]["n_used"], 2);
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.SHAPE");
    assert!(!e["error"]["remediation"].as_array().unwrap().is_empty());
    // v0.4.52: daily rainfall with a missing day — right-skewed, heavy-tailed, mode 0 (10 dry days)
    let sh = call(op, &read(&format!("{dir}/request.shape.json")));
    assert_eq!(sh["status"], "ok", "{sh}");
    assert_hash_on_same_platform(&sh, &read(&format!("{dir}/response.shape.json")), "moments shape: bitwise example");
    assert!(sh["result"]["skewness"].as_f64().unwrap() > 2.5 && sh["result"]["kurtosis"].as_f64().unwrap() > 10.0);
    assert_eq!(sh["result"]["mode"], 0.0);
    assert_eq!(sh["result"]["mode_count"], 10);
    assert_eq!(sh["result"]["bias_correction"], true);
    assert_eq!(sh["trust"]["checks"]["higher_moments_resolved"], true);

    let op = "stats.describe.quantile";
    let dir = format!("examples/{op}");
    let env = call(op, &read(&format!("{dir}/request.json")));
    assert!(env["status"] == "ok" || env["status"] == "ok_with_warnings", "{env}");
    assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.success.json")), "quantile request: bitwise example");
    assert_eq!(env["result"]["median"], 3.0);
    assert_eq!(env["result"]["method"], "matlab_type5");
    assert_eq!(env["trust"]["checks"]["median_is_quantile_half"], true);
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.OPTION_CONFLICT");
    assert!(!e["error"]["remediation"].as_array().unwrap().is_empty());
}

/// v0.4.43: gradient / findpeaks examples — bitwise on the same platform, plus the facts each
/// example is there to show.
#[test]
fn measure_examples() {
    let op = "calculus.diff.gradient";
    let dir = format!("examples/{op}");
    let env = call(op, &read(&format!("{dir}/request.json")));
    assert_eq!(env["status"], "ok", "{env}");
    assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.success.json")), "gradient request: bitwise example");
    // positions 4.9 t² sampled every 0.1 s: interior central differences are exact for a quadratic (9.8 t)
    let g: Vec<f64> = env["result"]["g"]["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
    for (k, want) in [(1usize, 0.98), (2, 1.96), (4, 3.92)] {
        assert!((g[k] - want).abs() < 1e-12, "g[{k}] = {}", g[k]);
    }
    assert_eq!(env["trust"]["error_estimate"]["truncation_order"], 2);
    let nu = call(op, &read(&format!("{dir}/request.nonuniform.json")));
    assert_hash_on_same_platform(&nu, &read(&format!("{dir}/response.nonuniform.json")), "gradient nonuniform: bitwise example");
    assert_eq!(nu["trust"]["error_estimate"]["truncation_order"], 1, "non-uniform coordinates are first order (MATLAB formula)");
    let mx = call(op, &read(&format!("{dir}/request.matrix.json")));
    assert_hash_on_same_platform(&mx, &read(&format!("{dir}/response.matrix.json")), "gradient matrix: bitwise example");
    assert_eq!(mx["result"]["gy"]["data"][0], 20.0, "f rows differ by 10 with dy = 0.5");
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.OPTION_CONFLICT");
    assert!(!e["error"]["remediation"].as_array().unwrap().is_empty());

    let op = "signal.measure.findpeaks";
    let dir = format!("examples/{op}");
    let env = call(op, &read(&format!("{dir}/request.json")));
    assert_eq!(env["status"], "ok", "{env}");
    assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.success.json")), "findpeaks request: bitwise example");
    assert_eq!(env["result"]["indices"], serde_json::json!([12, 62]));
    assert_eq!(env["result"]["location_unit"], "s");
    let all = call(op, &read(&format!("{dir}/request.all.json")));
    assert_hash_on_same_platform(&all, &read(&format!("{dir}/response.all.json")), "findpeaks all: bitwise example");
    assert!(all["result"]["indices"].as_array().unwrap().len() > 2, "without a prominence limit the ripple peaks are reported too");
    let c = call(op, &read(&format!("{dir}/request.clipped.json")));
    assert_eq!(c["status"], "ok_with_warnings", "{c}");
    assert_hash_on_same_platform(&c, &read(&format!("{dir}/response.clipped.json")), "findpeaks clipped: bitwise example");
    assert_eq!(c["warnings"][0]["code"], "W.ACCURACY.WIDTH_CLIPPED");
    assert_eq!(c["result"]["width_clipped"], serde_json::json!([true, false]), "peak 5 never drops to 2.5 before the higher peak 6");
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.OPTION_CONFLICT");
    assert!(!e["error"]["remediation"].as_array().unwrap().is_empty());
}

/// v0.4.44: conv / xcorr examples — bitwise on the same platform, plus what each example shows.
#[test]
fn conv_xcorr_examples() {
    let op = "signal.filter.conv";
    let dir = format!("examples/{op}");
    let env = call(op, &read(&format!("{dir}/request.json")));
    assert_eq!(env["status"], "ok", "{env}");
    assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.success.json")), "conv request: bitwise example");
    // (x² − 3x + 2)(2x³ − x + 5) = 2x⁵ − 6x⁴ + 3x³ + 8x² − 17x + 10
    assert_eq!(env["result"]["c"]["data"], serde_json::json!([2.0, -6.0, 3.0, 8.0, -17.0, 10.0]));
    let same = call(op, &read(&format!("{dir}/request.same.json")));
    assert_hash_on_same_platform(&same, &read(&format!("{dir}/response.same.json")), "conv same: bitwise example");
    assert_eq!(same["result"]["offset"], 2, "MATLAB same starts at ⌊m/2⌋ = 2 for m = 4 (numpy would start at 1)");
    let cancel = call(op, &read(&format!("{dir}/request.cancel.json")));
    assert_hash_on_same_platform(&cancel, &read(&format!("{dir}/response.cancel.json")), "conv cancel: bitwise example");
    assert_eq!(cancel["result"]["c"]["data"][2], 1.0, "Dot2 keeps the 1 that plain summation loses");
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.SHAPE");
    assert_eq!(e["error"]["remediation"][0]["id"], "flatten");

    let op = "signal.spectral.xcorr";
    let dir = format!("examples/{op}");
    let env = call(op, &read(&format!("{dir}/request.json")));
    assert_eq!(env["status"], "ok", "{env}");
    assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.success.json")), "xcorr request: bitwise example");
    let r: Vec<f64> = env["result"]["r"]["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
    let imax = (0..r.len()).max_by(|&a, &b| r[a].partial_cmp(&r[b]).unwrap()).unwrap();
    assert_eq!(env["result"]["lags"][imax], 7, "x is y delayed by 7 samples");
    let auto = call(op, &read(&format!("{dir}/request.auto.json")));
    assert_hash_on_same_platform(&auto, &read(&format!("{dir}/response.auto.json")), "xcorr auto: bitwise example");
    assert_eq!(auto["result"]["autocorrelation"], true);
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.SHAPE");
    assert_eq!(e["error"]["remediation"][0]["requires_user_confirmation"], true);
}

/// v0.4.45: spectrogram / hilbert examples — bitwise on the same platform, plus what each example shows.
#[test]
fn spectrogram_hilbert_examples() {
    let fl = |v: &serde_json::Value| -> Vec<f64> { v.as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect() };
    let op = "signal.spectral.spectrogram";
    let dir = format!("examples/{op}");
    let env = call(op, &read(&format!("{dir}/request.json")));
    assert_eq!(env["status"], "ok", "{env}");
    assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.success.json")), "spectrogram request: bitwise example");
    // chirp f(t) = 10 + 40 t Hz: the ridge of p follows it within one bin (fs / nfft = 3.125 Hz) plus the in-segment sweep
    let r = &env["result"];
    let (k, t) = (r["p"]["shape"][0].as_u64().unwrap() as usize, r["p"]["shape"][1].as_u64().unwrap() as usize);
    let p = fl(&r["p"]["data"]);
    let f = fl(&r["frequency"]["value"]["data"]);
    let tm = fl(&r["time"]["value"]["data"]);
    for j in 0..t {
        let kmax = (0..k).max_by(|&a, &b| p[a * t + j].partial_cmp(&p[b * t + j]).unwrap()).unwrap();
        assert!((f[kmax] - (10.0 + 40.0 * tm[j])).abs() <= 4.0, "segment {j}: ridge {} Hz at t = {}", f[kmax], tm[j]);
    }
    let d = call(op, &read(&format!("{dir}/request.defaults.json")));
    assert_hash_on_same_platform(&d, &read(&format!("{dir}/response.defaults.json")), "spectrogram defaults: bitwise example");
    assert_eq!(d["result"]["n_segments"], 8, "pwelch's default: eight 50%-overlapped segments");
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.SHAPE");

    let op = "signal.spectral.hilbert";
    let dir = format!("examples/{op}");
    let env = call(op, &read(&format!("{dir}/request.json")));
    assert_eq!(env["status"], "ok", "{env}");
    assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.success.json")), "hilbert request: bitwise example");
    // AM signal (1 + 0.5 cos 2π·8t)·cos 2π·125t: envelope between 0.5 and 1.5, carrier 125 Hz away from the ends
    let envl = fl(&env["result"]["envelope"]["data"]);
    let inst = fl(&env["result"]["inst_frequency"]["data"]);
    for k in 64..192 {
        let want = 1.0 + 0.5 * (2.0 * std::f64::consts::PI * 8.0 * k as f64 / 1000.0).cos();
        assert!((envl[k] - want).abs() < 0.05, "envelope[{k}] = {} vs {want}", envl[k]);
        assert!((inst[k] - 125.0).abs() < 2.0, "inst_frequency[{k}] = {}", inst[k]);
    }
    let c = call(op, &read(&format!("{dir}/request.chirp.json")));
    assert_hash_on_same_platform(&c, &read(&format!("{dir}/response.chirp.json")), "hilbert chirp: bitwise example");
    let ci = fl(&c["result"]["inst_frequency"]["data"]);
    assert!((ci[100] - 90.0).abs() < 1.0, "chirp 50 + 400 t Hz at t = 0.1 s: {}", ci[100]);
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.DTYPE");
}

/// v0.4.46: cov / histcounts examples — bitwise on the same platform, plus what each example shows.
#[test]
fn cov_histcounts_examples() {
    let op = "stats.describe.cov";
    let dir = format!("examples/{op}");
    let env = call(op, &read(&format!("{dir}/request.json")));
    assert_eq!(env["status"], "ok", "{env}");
    assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.success.json")), "cov correlation: bitwise example");
    let r = &env["result"]["matrix"]["data"];
    assert_eq!(r[0], 1.0);
    assert_eq!(r[1], r[3], "exactly symmetric");
    let c = call(op, &read(&format!("{dir}/request.cov.json")));
    assert_hash_on_same_platform(&c, &read(&format!("{dir}/response.cov.json")), "cov covariance: bitwise example");
    let m = call("stats.describe.moments", &serde_json::json!({"x": read(&format!("{dir}/request.cov.json"))["x"]}));
    assert_eq!(c["result"]["matrix"]["data"][0], m["result"]["var"]["data"][0], "diag(cov) = var bit for bit (X-4c)");
    let o = call(op, &read(&format!("{dir}/request.omitrows.json")));
    assert_hash_on_same_platform(&o, &read(&format!("{dir}/response.omitrows.json")), "cov omitrows: bitwise example");
    assert_eq!(o["result"]["n_rows_omitted"], 2);
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.SHAPE");
    assert_eq!(e["error"]["remediation"][0]["requires_user_confirmation"], true);

    let op = "stats.describe.histcounts";
    let dir = format!("examples/{op}");
    let env = call(op, &read(&format!("{dir}/request.json")));
    assert_eq!(env["status"], "ok", "{env}");
    assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.success.json")), "histcounts edges: bitwise example");
    assert_eq!(env["result"]["n_counted"], 60);
    let p = call(op, &read(&format!("{dir}/request.pdf.json")));
    assert_hash_on_same_platform(&p, &read(&format!("{dir}/response.pdf.json")), "histcounts pdf: bitwise example");
    let v: Vec<f64> = p["result"]["values"]["data"].as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect();
    let ed: Vec<f64> = p["result"]["edges"]["data"].as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect();
    let integral: f64 = v.iter().zip(ed.windows(2)).map(|(a, w)| a * (w[1] - w[0])).sum();
    assert!((integral - 1.0).abs() < 1e-14, "pdf integrates to 1: {integral}");
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.OPTION_CONFLICT");
}

/// v0.4.47: integral2 — request.json (exp(−x² − y²) over the plane = π), request.region.json (x² + y² over the
/// unit disk with y-limits ±sqrt(1 − x²) = π/2), request.error.json (a y-limit that refers to y → EXPRESSION).
#[test]
fn integral2_example() {
    let op = "calculus.quadrature.integral2";
    let dir = format!("examples/{op}");
    for (rq, rs, want) in [("request.json", "response.success.json", std::f64::consts::PI), ("request.region.json", "response.region.json", std::f64::consts::FRAC_PI_2)] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert_eq!(env["status"], "ok", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        let v = env["result"]["value"].as_f64().unwrap();
        assert!((v - want).abs() <= 1e-6 * want, "{rq}: {v} vs {want}");
        assert!((v - want).abs() <= 10.0 * env["result"]["error_estimate"].as_f64().unwrap(), "{rq}: error estimate");
    }
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.EXPRESSION");
    assert_eq!(e["error"]["code"], read(&format!("{dir}/response.error.json"))["error"]["code"]);
    assert!(!e["error"]["remediation"].as_array().unwrap().is_empty(), "remediation");
}

/// v0.4.48: spline — request.json (positions of a cart: velocity and acceleration from the not-a-knot spline),
/// request.pchip.json (step data: pchip stays within [0, 1]), request.error.json (pchip + end_slopes → OPTION_CONFLICT).
#[test]
fn spline_example() {
    let op = "interp.grid.spline";
    let dir = format!("examples/{op}");
    for (rq, rs) in [("request.json", "response.success.json"), ("request.pchip.json", "response.pchip.json"), ("request.makima.json", "response.makima.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert_eq!(env["status"], "ok", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{rq}");
    }
    for rq in ["request.pchip.json", "request.makima.json"] {
        let p = call(op, &read(&format!("{dir}/{rq}")));
        assert!(p["result"]["yq"]["data"].as_array().unwrap().iter().all(|v| (0.0..=1.0).contains(&v.as_f64().unwrap())), "{rq} does not overshoot on 3-flat step");
    }
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.OPTION_CONFLICT");
    assert_eq!(e["error"]["details"]["conflicting_fields"], serde_json::json!(["method", "end_slopes"]));
    assert_eq!(e["error"]["remediation"].as_array().unwrap().len(), 3, "two patches and ask_user (F-8 (b))");
}

#[test]
fn griddata_example() {
    let op = "interp.scattered.griddata";
    let dir = format!("examples/{op}");
    for (rq, rs) in [("request.json", "response.success.json"), ("request.nearest.json", "response.nearest.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert_eq!(env["status"], "ok", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), op);
    }
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.GRID");
    assert!(e["error"]["remediation"].is_object() || e["error"]["remediation"].is_array());
}

/// v0.4.48: interp2 — request.json (peaks on a 7 × 7 grid, linear, scattered points), request.grid.json (spline,
/// query = grid → [len(yq), len(xq)]), request.error.json (v given as [nx, ny] → SHAPE with details.transposed).
#[test]
fn interp2_example() {
    let op = "interp.grid.interp2";
    let dir = format!("examples/{op}");
    for (rq, rs) in [("request.json", "response.success.json"), ("request.grid.json", "response.grid.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert_eq!(env["status"], "ok", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
    }
    let g = call(op, &read(&format!("{dir}/request.grid.json")));
    assert_eq!(g["result"]["vq"]["shape"], serde_json::json!([2, 3]));
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.SHAPE");
    assert_eq!(e["error"]["details"]["transposed"], true);
}

/// v0.4.50: regress — request.json (fuel consumption against mass and power, with a constant column),
/// request.no_constant.json (W.DOMAIN.NO_CONSTANT with an add-intercept patch), request.error.json (a column
/// proportional to another → E.VALIDATION.RANK_DEFICIENT).
#[test]
fn regress_example() {
    let op = "stats.regression.regress";
    let dir = format!("examples/{op}");
    for (rq, rs) in [("request.json", "response.success.json"), ("request.no_constant.json", "response.no_constant.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert!(env["status"] != "error", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{rq}");
    }
    let nc = call(op, &read(&format!("{dir}/request.no_constant.json")));
    let w = &nc["warnings"][0];
    assert_eq!(w["code"], "W.DOMAIN.NO_CONSTANT");
    assert_eq!(w["remediation"][0]["patch"][0]["value"]["shape"], serde_json::json!([12, 3]), "patch adds a column of ones");
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.RANK_DEFICIENT");
    assert_eq!(e["error"]["details"]["column"], 2);
}

/// v0.4.50: fminunc — request.json (Rosenbrock from (−1.2, 1) with MATLAB's default tolerances), request.saddle.json
/// (started on the x axis of x² − y² + y⁴: reaches the saddle (0, 0), flagged), request.error.json (unbounded below).
#[test]
fn fminunc_example() {
    let op = "optim.local.fminunc";
    let dir = format!("examples/{op}");
    let env = call(op, &read(&format!("{dir}/request.json")));
    assert_eq!(env["status"], "ok", "{}", env["error"]);
    assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.success.json")), &format!("{op}: bitwise example"));
    let x = env["result"]["x"].as_array().unwrap();
    assert!(x.iter().all(|v| (v.as_f64().unwrap() - 1.0).abs() < 1e-5));
    let s = call(op, &read(&format!("{dir}/request.saddle.json")));
    assert_hash_on_same_platform(&s, &read(&format!("{dir}/response.saddle.json")), &format!("{op} saddle: bitwise example"));
    assert_eq!(s["trust"]["checks"]["not_saddle"], false);
    assert_eq!(s["receipt"]["evidence"]["claim"], "unverified");
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.DOMAIN.UNBOUNDED");
}

/// v0.4.51: distribution functions — request.json (two-sided 95 % t critical values, ν = 12), request.upper_tail.json
/// (normal upper tail to 30σ: relative accuracy where 1 − cdf would be 0), request.discrete.json (binomial quantiles:
/// smallest integer with cdf ≥ p), request.error.json (σ = 0 → E.VALIDATION.RANGE at /parameters/sigma).
#[test]
fn distribution_example() {
    let op = "stats.distribution.eval";
    let dir = format!("examples/{op}");
    for (rq, rs) in [("request.json", "response.success.json"), ("request.upper_tail.json", "response.upper_tail.json"), ("request.discrete.json", "response.discrete.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert_eq!(env["status"], "ok", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{rq}");
    }
    let t = call(op, &read(&format!("{dir}/request.json")));
    assert!((t["result"]["values"]["data"][2].as_f64().unwrap() - 2.178812829667228).abs() < 1e-14);
    let u = call(op, &read(&format!("{dir}/request.upper_tail.json")));
    let far = u["result"]["values"]["data"][3].as_f64().unwrap();
    assert!((far / 4.906713927148187e-198 - 1.0).abs() < 1e-12, "{far:e}");
    let d = call(op, &read(&format!("{dir}/request.discrete.json")));
    assert_eq!(d["result"]["values"]["data"], serde_json::json!([3.0, 6.0, 9.0]));
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.RANGE");
    assert_eq!(e["error"]["details"]["path"], "/parameters/sigma");
}

/// v0.4.51: ttest — request.json (paired, right tail: blood pressure before vs after), request.welch.json (two
/// samples with unequal variances), request.error.json (paired lengths differ → SHAPE with a two_sample patch that
/// needs the user's confirmation).
#[test]
fn ttest_example() {
    let op = "stats.test.ttest";
    let dir = format!("examples/{op}");
    for (rq, rs) in [("request.json", "response.success.json"), ("request.welch.json", "response.welch.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert_eq!(env["status"], "ok", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{rq}");
    }
    let p = call(op, &read(&format!("{dir}/request.json")));
    assert_eq!(p["result"]["test"], "paired");
    assert_eq!(p["result"]["h"], true);
    assert_eq!(p["result"]["ci"][1], "Inf");
    let w = call(op, &read(&format!("{dir}/request.welch.json")));
    let df = w["result"]["df"].as_f64().unwrap();
    assert!(df > 10.0 && df < 11.0, "Welch dof {df}");
    let e = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(e["error"]["code"], "E.VALIDATION.SHAPE");
    assert_eq!(e["error"]["remediation"][0]["patch"][0]["value"], "two_sample");
    assert_eq!(e["error"]["remediation"][0]["requires_user_confirmation"], true);
}

/// v0.4.52: pwelch method = periodogram — two tones 3 Hz apart (120 and 123 Hz, fs = 1 kHz, 500 samples): one
/// rectangular segment resolves them (resolution fs/n = 2 Hz), where the default Welch segments would not.
#[test]
fn periodogram_example() {
    let op = "signal.spectral.pwelch";
    let dir = format!("examples/{op}");
    let env = call(op, &read(&format!("{dir}/request.periodogram.json")));
    assert_eq!(env["status"], "ok", "{}", env["error"]);
    assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.periodogram.json")), "periodogram: bitwise example");
    let r = &env["result"];
    assert_eq!(r["method"], "periodogram");
    assert_eq!(r["n_segments"], 1);
    assert_eq!(r["window"], "rectangular");
    let p: Vec<f64> = r["pxx"]["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
    let f: Vec<f64> = r["frequency"]["value"]["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
    let mut peaks: Vec<usize> = (1..p.len() - 1).filter(|&i| p[i] > p[i - 1] && p[i] > p[i + 1]).collect();
    peaks.sort_by(|&a, &b| p[b].total_cmp(&p[a]));
    assert!((f[peaks[0]] - 120.0).abs() < 0.5 && (f[peaks[1]] - 123.0).abs() < 0.5, "{} {}", f[peaks[0]], f[peaks[1]]);
}

/// v0.4.54: resample — request.json (a 3 Hz sine sampled at 48 Hz, p/q = 3/2 → 72 Hz), request.audio.json (1 kHz at
/// 44.1 kHz → 48 kHz, p/q = 160/147, n = 4), request.error.json (NaN in x → E.VALIDATION.NON_FINITE).
#[test]
fn resample_example() {
    let op = "signal.rate.resample";
    let dir = format!("examples/{op}");
    for (rq, rs) in [("request.json", "response.success.json"), ("request.audio.json", "response.audio.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert_eq!(env["status"], "ok", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        assert_eq!(env["receipt"]["evidence"]["claim"], "spot_checked", "{rq}");
    }
    let e = call(op, &read(&format!("{dir}/request.json")));
    assert_eq!(e["result"]["output_length"], 72);
    assert_eq!(e["result"]["sample_rate_hz"], 72.0);
    // interior samples follow the 3 Hz sine at the new rate (edges carry the zero-padding transient)
    let y: Vec<f64> = e["result"]["y"]["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
    for (k, v) in y.iter().enumerate().take(56).skip(16) {
        let want = (2.0 * std::f64::consts::PI * 3.0 * k as f64 / 72.0).sin();
        assert!((v - want).abs() < 0.01, "y[{k}] = {v}, sine {want}");
    }
    let a = call(op, &read(&format!("{dir}/request.audio.json")));
    assert_eq!(a["result"]["output_length"], 480);
    assert_eq!(a["result"]["filter_length"], 1281);
    let er = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(er["error"]["code"], "E.VALIDATION.NON_FINITE");
}

/// v0.4.54: pca — request.json (8 students × 4 test scores: math, physics, Chinese, English), request.missing.json
/// (one score missing → that row removed and reinserted as NaN, num_components = 2), request.error.json
/// (rows = all with a NaN → E.VALIDATION.NON_FINITE with a patch back to rows = complete).
#[test]
fn pca_example() {
    let op = "stats.multivariate.pca";
    let dir = format!("examples/{op}");
    for (rq, rs) in [("request.json", "response.success.json"), ("request.missing.json", "response.missing.json")] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert_eq!(env["status"], "ok", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{rq}");
    }
    let e = call(op, &read(&format!("{dir}/request.json")));
    let ex = e["result"]["explained"]["data"][0].as_f64().unwrap();
    assert!(ex > 95.0, "first component explains {ex}%");
    // the first component contrasts the sciences with the languages: math and physics same sign, Chinese and English the other
    let c = &e["result"]["coeff"]["data"];
    let pc1: Vec<f64> = (0..4).map(|r| c[r * 4].as_f64().unwrap()).collect();
    assert!(pc1[0] * pc1[1] > 0.0 && pc1[2] * pc1[3] > 0.0 && pc1[0] * pc1[2] < 0.0, "{pc1:?}");
    let m = call(op, &read(&format!("{dir}/request.missing.json")));
    assert_eq!(m["result"]["rows_removed"], serde_json::json!([3]));
    assert_eq!(m["result"]["score"]["shape"], serde_json::json!([8, 2]));
    assert_eq!(m["result"]["score"]["data"][6], "NaN");
    let er = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(er["error"]["code"], "E.VALIDATION.NON_FINITE");
    assert_eq!(er["error"]["remediation"][0]["patch"][0]["op"], "remove");
}

/// v0.4.55: sqrtm — request.json ([[5,−4],[−4,5]] → [[2,−1],[−1,2]]), request.negative.json (negative real
/// eigenvalues → complex principal root), request.singular.json (zero eigenvalue → warning), request.error.json
/// ([0 1; 0 0] has no square root).
#[test]
fn sqrtm_example() {
    let op = "linalg.func.sqrtm";
    let dir = format!("examples/{op}");
    for (rq, rs) in [
        ("request.json", "response.success.json"),
        ("request.negative.json", "response.negative.json"),
    ] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert_eq!(env["status"], "ok", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{rq}");
    }
    let e = call(op, &read(&format!("{dir}/request.json")));
    let x: Vec<f64> = e["result"]["X"]["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
    assert_eq!(e["result"]["X"]["dtype"], "f64");
    assert!((x[0] - 2.0).abs() < 1e-14 && (x[1] + 1.0).abs() < 1e-14 && (x[2] + 1.0).abs() < 1e-14 && (x[3] - 2.0).abs() < 1e-14, "{x:?}");
    let n = call(op, &read(&format!("{dir}/request.negative.json")));
    assert_eq!(n["result"]["X"]["dtype"], "c128");
    assert_eq!(n["result"]["X"]["data"][0], serde_json::json!([0.0, 2.0]));
    let s = call(op, &read(&format!("{dir}/request.singular.json")));
    assert_eq!(s["status"], "ok_with_warnings");
    assert_eq!(s["result"]["singular"], true);
    assert!(s["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.DOMAIN.MATRIX_SINGULAR"));
    let er = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(er["error"]["code"], "E.DOMAIN.NO_SQUARE_ROOT");
    assert_eq!(er["error"]["retryable"], false);
}

/// v0.4.55: logm — request.json (SPD [[2,1],[1,2]] → (ln 3)/2 · ones), request.negative.json (negative real
/// eigenvalues → non-principal ln|λ| + iπ and the branch warning), request.error.json (singular → no logarithm).
#[test]
fn logm_example() {
    let op = "linalg.func.logm";
    let dir = format!("examples/{op}");
    let env = call(op, &read(&format!("{dir}/request.json")));
    assert_eq!(env["status"], "ok", "{}", env["error"]);
    assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.success.json")), &format!("{op} request: bitwise example"));
    let l: Vec<f64> = env["result"]["L"]["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
    let c = 3f64.ln() / 2.0;
    assert!((l[0] - c).abs() < 1e-14 && (l[1] - c).abs() < 1e-14 && (l[2] - c).abs() < 1e-14 && (l[3] - c).abs() < 1e-14, "{l:?}");
    assert_eq!(env["result"]["principal"], true);
    let n = call(op, &read(&format!("{dir}/request.negative.json")));
    assert_eq!(n["status"], "ok_with_warnings");
    assert_hash_on_same_platform(&n, &read(&format!("{dir}/response.negative.json")), &format!("{op} negative: bitwise example"));
    assert_eq!(n["result"]["principal"], false);
    assert_eq!(n["result"]["L"]["dtype"], "c128");
    let w = n["warnings"].as_array().unwrap();
    assert!(w.iter().any(|x| x["code"] == "W.DOMAIN.NON_PRINCIPAL_BRANCH"));
    let er = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(er["error"]["code"], "E.DOMAIN.NO_LOGARITHM");
    assert_eq!(er["error"]["retryable"], false);
}

/// v0.4.59: intlinprog — request.json (MATLAB example, (6.5, 7), fval 59), request.binary.json
/// (binary knapsack, fval −9), request.limit.json (max_nodes = 2 → optimal=false, claim unverified),
/// request.error.json (LP 2x₁ = 1 feasible, integer x₁ impossible → E.DOMAIN.INFEASIBLE).
#[test]
fn intlinprog_example() {
    let op = "optim.linear.intlinprog";
    let dir = format!("examples/{op}");
    let rf = read(&format!("{dir}/reference.python-control.json"));
    for (rq, rs) in [
        ("request.json", "response.success.json"),
        ("request.binary.json", "response.binary.json"),
    ] {
        let env = call(op, &read(&format!("{dir}/{rq}")));
        assert_eq!(env["status"], "ok", "{rq}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/{rs}")), &format!("{op} {rq}: bitwise example"));
        assert_eq!(env["result"]["optimal"], true, "{rq}");
        assert_eq!(env["receipt"]["evidence"]["claim"], "verified", "{rq}");
        let f = env["result"]["fval"].as_f64().unwrap();
        let want = rf[rq]["fval_opt"].as_f64().unwrap();
        assert!((f - want).abs() <= 1e-9 * want.abs().max(1.0), "{rq}: {f} vs {want}");
    }
    let lim = call(op, &read(&format!("{dir}/request.limit.json")));
    assert_eq!(lim["status"], "ok_with_warnings");
    assert_hash_on_same_platform(&lim, &read(&format!("{dir}/response.limit.json")), &format!("{op} request.limit: bitwise example"));
    assert_eq!(lim["result"]["optimal"], false);
    assert_eq!(lim["trust"]["checks"]["proven_optimal"], false);
    assert_eq!(lim["trust"]["convergence"]["reason"], "node_limit");
    assert_eq!(lim["receipt"]["evidence"]["claim"], "unverified");
    assert!(lim["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.EVIDENCE.POSTCONDITION_FAILED"));
    let er = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(er["error"]["code"], "E.DOMAIN.INFEASIBLE");
    assert!(!er["error"]["remediation"].as_array().unwrap().is_empty());
}

/// v0.4.60: fit.poly.deconv — exact division, leading-zero warning, proper case, zero divisor.
#[test]
fn deconv_example() {
    let op = "fit.poly.deconv";
    let dir = format!("examples/{op}");
    let rt = call(op, &read(&format!("{dir}/request.json")));
    assert_eq!(rt["status"], "ok", "{}", rt["error"]);
    assert_hash_on_same_platform(&rt, &read(&format!("{dir}/response.success.json")), &format!("{op} request: bitwise example"));
    assert_eq!(rt["result"]["q"]["data"], serde_json::json!([3.0, 0.0]));
    assert_eq!(rt["result"]["r"]["data"], serde_json::json!([0.0, 0.0, 0.0, 9.0]));
    assert_eq!(rt["receipt"]["evidence"]["claim"], "verified");
    let lz = call(op, &read(&format!("{dir}/request.leading_zeros.json")));
    assert_eq!(lz["status"], "ok_with_warnings");
    assert_hash_on_same_platform(&lz, &read(&format!("{dir}/response.leading_zeros.json")), &format!("{op} leading zeros: bitwise example"));
    assert!(lz["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.VALIDATION.LEADING_ZEROS_STRIPPED"));
    // MATLAB lengths (v0.4.63): u keeps its two leading zeros.
    assert_eq!(lz["result"]["q"]["data"], serde_json::json!([0.0, 0.0, 3.0, 0.0]));
    assert_eq!(lz["result"]["r"]["data"], serde_json::json!([0.0, 0.0, 0.0, 0.0, 0.0, 9.0]));
    let pr = call(op, &read(&format!("{dir}/request.proper.json")));
    assert_eq!(pr["status"], "ok");
    assert_hash_on_same_platform(&pr, &read(&format!("{dir}/response.proper.json")), &format!("{op} proper: bitwise example"));
    assert_eq!(pr["result"]["q"]["data"], serde_json::json!([0.0]));
    assert_eq!(pr["result"]["r"]["data"], serde_json::json!([3.0, 6.0]));
    let er = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(er["error"]["code"], "E.VALIDATION.ZERO_DENOMINATOR");
}

/// v0.4.60: fit.poly.residue — distinct poles, improper with direct term, repeated poles (grouped like
/// MATLAB since v0.4.63), zero denominator.
#[test]
fn residue_example() {
    let op = "fit.poly.residue";
    let dir = format!("examples/{op}");
    let rt = call(op, &read(&format!("{dir}/request.json")));
    assert_eq!(rt["status"], "ok", "{}", rt["error"]);
    assert_hash_on_same_platform(&rt, &read(&format!("{dir}/response.success.json")), &format!("{op} request: bitwise example"));
    assert_eq!(rt["result"]["p"]["data"], serde_json::json!([[-2.0, 0.0], [-1.0, 0.0]]));
    assert_eq!(rt["result"]["r"]["data"], serde_json::json!([[2.0, 0.0], [-1.0, 0.0]]));
    assert_eq!(rt["result"]["k"]["shape"], serde_json::json!([0]));
    assert_eq!(rt["receipt"]["evidence"]["claim"], "verified");
    let im = call(op, &read(&format!("{dir}/request.improper.json")));
    assert_eq!(im["status"], "ok", "{}", im["error"]);
    assert_hash_on_same_platform(&im, &read(&format!("{dir}/response.improper.json")), &format!("{op} improper: bitwise example"));
    assert_eq!(im["result"]["k"]["data"], serde_json::json!([2.0, 1.0]));
    // (s+1)^2 (s+2): grouped like MATLAB mpoles (v0.4.63), verified.
    let rp = call(op, &read(&format!("{dir}/request.repeated.json")));
    assert_eq!(rp["status"], "ok", "{}", rp["warnings"]);
    assert_hash_on_same_platform(&rp, &read(&format!("{dir}/response.repeated.json")), &format!("{op} repeated: bitwise example"));
    for (g, w) in rp["result"]["r"]["data"].as_array().unwrap().iter().zip([3.0, -2.0, 2.0]) {
        assert!((g[0].as_f64().unwrap() - w).abs() <= 1e-14 && g[1].as_f64().unwrap() == 0.0, "{g} vs {w}");
    }
    assert_eq!(rp["receipt"]["evidence"]["claim"], "verified");
    let er = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(er["error"]["code"], "E.VALIDATION.ZERO_DENOMINATOR");
}

#[test]
fn decimate_example() {
    let op = "signal.rate.decimate";
    let dir = format!("examples/{op}");
    for (rq, resp) in [("request.json", "response.success.json"), ("request.multi.json", "response.multi.json"), ("request.constant.json", "response.constant.json")] {
        let e = call(op, &read(&format!("{dir}/{rq}")));
        assert_eq!(e["status"], "ok", "{rq}: {}", e["error"]);
        assert_hash_on_same_platform(&e, &read(&format!("{dir}/{resp}")), &format!("{op} {rq}: bitwise example"));
        let rf = read(&format!("{dir}/reference.python-control.json"))[rq].clone();
        assert_eq!(e["result"]["r"], rf["r"]);
        assert_eq!(e["result"]["input_length"], rf["input_length"]);
        assert_eq!(e["result"]["output_length"], rf["output_length"]);
        assert_eq!(e["result"]["channels"], rf["channels"]);
        assert_eq!(e["result"]["filter_order"], 8);
        assert_eq!(e["result"]["filter_form"], "sos");
        assert_eq!(e["trust"]["checks"]["all_finite"], true);
        // y vs the scipy reference; SOS filtfilt agrees to ~1e-14, tolerance 1e-9
        let (a, b) = (e["result"]["y"]["data"].as_array().unwrap(), rf["y"]["data"].as_array().unwrap());
        assert_eq!(a.len(), b.len());
        let worst = a.iter().zip(b).map(|(x, y)| (x.as_f64().unwrap() - y.as_f64().unwrap()).abs()).fold(0.0, f64::max);
        assert!(worst <= 1e-9, "{rq}: y diff {worst}");
    }
    let er = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(er["status"], "error");
    assert_eq!(er["error"]["code"], "E.VALIDATION.SCHEMA");
    assert_eq!(er["error"]["code"], read(&format!("{dir}/response.error.json"))["error"]["code"]);
}

#[test]
fn ellip_example() {
    let op = "signal.design.ellip";
    let dir = format!("examples/{op}");
    for (rq, resp) in [("request.json", "response.success.json"), ("request.bandpass.json", "response.bandpass.json"), ("request.analog.json", "response.analog.json")] {
        let e = call(op, &read(&format!("{dir}/{rq}")));
        assert_eq!(e["status"], "ok", "{rq}: {}", e["error"]);
        assert_hash_on_same_platform(&e, &read(&format!("{dir}/{resp}")), &format!("{op} {rq}: bitwise example"));
        let rf = read(&format!("{dir}/reference.python-control.json"))[rq].clone();
        assert_eq!(e["result"]["order"], rf["order"]);
        assert_eq!(e["result"]["type"], rf["type"]);
        assert_eq!(e["result"]["edge_meaning"], "passband_edge");
        assert_eq!(e["result"]["passband_ripple_db"].as_f64(), rf["rp"].as_f64());
        assert_eq!(e["result"]["stopband_attenuation_db"].as_f64(), rf["rs"].as_f64());
        assert_eq!(e["trust"]["checks"]["edge_gain"], true);
        assert_eq!(e["trust"]["checks"]["stable"], true);
        // zero / pole sets vs the scipy reference
        for (key, refkey) in [("z", "z_true"), ("p", "p_true")] {
            let got: Vec<[f64; 2]> = e["result"][key].as_array().unwrap().iter().map(|x| [x[0].as_f64().unwrap(), x[1].as_f64().unwrap()]).collect();
            let want: Vec<[f64; 2]> = rf[refkey].as_array().unwrap().iter().map(|x| [x[0].as_f64().unwrap(), x[1].as_f64().unwrap()]).collect();
            assert_eq!(got.len(), want.len());
            let worst = got.iter().map(|g| want.iter().map(|w| ((g[0] - w[0]).powi(2) + (g[1] - w[1]).powi(2)).sqrt()).fold(f64::MAX, f64::min)).fold(0.0, f64::max);
            assert!(worst <= 1e-10, "{rq} {key}: {worst}");
        }
        let tr = &e["result"]["transition_ratio"];
        let want_tr = rf["transition_ratio"].as_array().unwrap();
        assert_eq!(tr.as_array().map(|a| a.len()).unwrap_or(1), want_tr.len());
        let se = &e["result"]["stopband_edge"][if rf["analog"].as_bool().unwrap() { "rad_s" } else { "normalized" }];
        assert_eq!(se.as_array().unwrap().len(), want_tr.len());
    }
    let er = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(er["status"], "error");
    assert_eq!(er["error"]["code"], "E.VALIDATION.RANGE");
    assert_eq!(er["error"]["code"], read(&format!("{dir}/response.error.json"))["error"]["code"]);
}

#[test]
fn lsq_bounded_example() {
    for (op, want_active) in [("optim.lsq.lsqnonlin", "lower"), ("fit.nonlinear.lsqcurvefit", "upper")] {
        let dir = format!("examples/{op}");
        let env = call(op, &read(&format!("{dir}/request.bounded.json")));
        assert_eq!(env["status"], "ok", "{op}: {}", env["error"]);
        assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.bounded.json")), &format!("{op} bounded: bitwise example"));
        assert_eq!(env["trust"]["checks"]["feasible"], true);
        assert_eq!(env["trust"]["checks"]["residual_small"], true);
        assert!(!env["result"]["active_bounds"][want_active].as_array().unwrap().is_empty(), "{op}: expected an active {want_active} bound: {}", env["result"]["active_bounds"]);
        assert!(env["result"]["bounds_used"]["lb"].is_array() && env["result"]["bounds_used"]["ub"].is_array());
        assert!(env["result"]["lambda"]["lower"].is_array() && env["result"]["lambda"]["upper"].is_array());
        let init = if op.starts_with("optim.lsq") { &env["result"]["x0_effective"] } else { &env["result"]["p0_effective"] };
        assert!(init.is_array(), "{op}: effective initial point echo");
    }
    let dir = "examples/optim.lsq.lsqnonlin";
    let env = call("optim.lsq.lsqnonlin", &read(&format!("{dir}/request.scaled.json")));
    assert_eq!(env["status"], "ok", "{}", env["error"]);
    assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.scaled.json")), "optim.lsq.lsqnonlin scaled: bitwise example");
    let xs = env["result"]["x"].as_array().unwrap();
    assert!((xs[0].as_f64().unwrap() - 3.0).abs() < 1e-8 && (xs[1].as_f64().unwrap() + 2.0).abs() < 1e-8, "{}", env["result"]["x"]);
}

#[test]
fn bmd_example() {
    let dir = "examples/stats.doseresponse.bmd";
    let op = "stats.doseresponse.bmd";
    let env = call(op, &read(&format!("{dir}/request.json")));
    assert_eq!(env["status"], "ok", "{op}: {}", env["error"]);
    assert_hash_on_same_platform(&env, &read(&format!("{dir}/response.json")), "bmd example: bitwise");
    let r = &env["result"];
    assert_eq!(r["selected_model"], "Hill", "{r}");
    assert!((r["bmd"].as_f64().unwrap() - 0.285714285714).abs() < 1e-8, "{r}");
    assert!(r["bmdl"].is_number() && r["bmdu"].is_number(), "{r}");
    assert_eq!(env["trust"]["checks"]["bmd_found"], true);
    assert_eq!(env["trust"]["checks"]["lof_pass"], true);
    assert_eq!(env["trust"]["checks"]["selection_consistent"], true);
    assert_eq!(env["warnings"].as_array().unwrap().is_empty(), true, "{}", env["warnings"]);
    let er = call(op, &read(&format!("{dir}/request.error.json")));
    assert_eq!(er["error"]["code"], "E.VALIDATION.RANGE", "{er}");
    assert_eq!(er["error"]["code"], read(&format!("{dir}/response.error.json"))["error"]["code"]);
}

#[test]
fn od6_failure_depends_on_last_trial() {
    for method in ["ode45", "ode23", "ode15s"] {
        for (rhs, end, nonfinite, code) in [
            ("y*y", 2., false, "E.NUMERICAL.STEP_SIZE_TOO_SMALL"),
            ("sqrt(y)", -3., true, "E.NUMERICAL.NON_FINITE_EVALUATION"),
        ] {
            let q = serde_json::json!({"states":["y"],"rhs":[rhs],"initial":{"y":1},
                "t_span":[0,end],"method":method,"n_out":21});
            let env = call("ode.ivp.solve", &q);
            assert_eq!(env["error"]["code"], code, "{method}: {rhs}");
            assert_eq!(env["error"]["details"]["non_finite_rhs"], nonfinite);
            assert!(env["result"].is_null());
        }
    }
}
