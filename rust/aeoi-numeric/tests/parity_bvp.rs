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
    let dir = root().join("golden/mpmath/ode.bvp.solve/0.5.0");
    let mut paths: Vec<_> = fs::read_dir(dir)
        .unwrap()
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
        let r = &env["result"];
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
    assert!(rows.len() >= 9);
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
