//! Compare the original nodes of the refined mesh against independent SciPy values.
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::{fs, path::PathBuf};
fn root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..")
}
fn read(p: PathBuf) -> Value {
    serde_json::from_str(&fs::read_to_string(p).unwrap()).unwrap()
}
#[test]
fn parity_bvp() {
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, "ode.bvp.solve").unwrap();
    let dir = root().join("golden/mpmath/ode.bvp.solve");
    let mut paths: Vec<_> = ["0.5.0", "0.7.0", "0.8.0"].iter()
        .flat_map(|version| fs::read_dir(dir.join(version)).unwrap())
        .map(|p| p.unwrap().path())
        .collect();
    paths.sort();
    let mut rows = vec![];
    for path in paths {
        let c = read(path);
        let q = &c["request"];
        let env = op.call(q, &HostCtx::default());
        if !c["expected_error"].is_null() {
            assert_eq!(env["error"]["code"], c["expected_error"], "{env}");
            rows.push(json!({"family":c["case_family"],"error":c["expected_error"]}));
            continue;
        }
        assert_ne!(env["status"], "error", "{env}");
        let rc = env["result"]["jacobian_rcond"].as_f64().unwrap();
        if c["case_family"] == "resonance" {
            assert!(rc > 0. && rc < 1e-6, "{rc}");
            assert_eq!(env["status"], "ok_with_warnings");
            assert_eq!(env["receipt"]["evidence"]["claim"], "unverified");
            assert_eq!(env["receipt"]["evidence"]["unreliable"], json!(["/y","/yp"]));
            rows.push(json!({"family":"resonance","jacobian_rcond":rc}));
            continue;
        }
        assert!(rc >= 1e-6);
        assert_eq!(env["receipt"]["evidence"]["claim"], "spot_checked");
        let r = &env["result"];
        if c["case_family"] == "quarter_alias" {
            assert!(r["mesh"].as_array().unwrap().len() > 2);
        }
        let mut err = 0.0_f64;
        for (k, x) in q["mesh"].as_array().unwrap().iter().enumerate() {
            let i = r["mesh"]
                .as_array()
                .unwrap()
                .iter()
                .position(|z| z.as_f64() == x.as_f64())
                .unwrap();
            for field in ["y", "yp"] {
                for j in 0..q["rhs"].as_array().unwrap().len() {
                    err = err.max(
                        (r[field][i][j].as_f64().unwrap()
                            - c["expected"][field][k][j].as_f64().unwrap())
                        .abs(),
                    );
                }
            }
        }
        assert!(err <= q["tol"].as_f64().unwrap_or(1e-4), "{err}");
        rows.push(json!({"family":c["case_family"],"max_abs":err}));
    }
    assert_eq!(rows.len(), 11);
    fs::write(
        root().join("reports/parity-bvp.json"),
        serde_json::to_string_pretty(&rows).unwrap() + "\n",
    )
    .unwrap();
}
#[test]
fn bvp_example() {
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, "ode.bvp.solve").unwrap();
    let dir = root().join("examples/ode.bvp.solve");
    for (input, output) in [
        ("request", "response.success"),
        ("request.error", "response.error"),
        ("request.coupled", "response.coupled"),
        ("request.oscillatory", "response.oscillatory"),
    ] {
        let current = op.call(
            &read(dir.join(format!("{input}.json"))),
            &HostCtx::default(),
        );
        let saved = read(dir.join(format!("{output}.json")));
        assert_eq!(current["status"], saved["status"]);
        if input == "request.error" {
            assert_eq!(current["error"]["code"], "E.VALIDATION.SHAPE");
            assert!(current["error"]["remediation"].is_array());
        } else {
            assert_eq!(current["status"], "ok");
            if current["operator"]["build"] == saved["operator"]["build"] {
                assert_eq!(
                    current["reproducibility"]["output_hash"],
                    saved["reproducibility"]["output_hash"]
                );
            }
        }
    }
}
