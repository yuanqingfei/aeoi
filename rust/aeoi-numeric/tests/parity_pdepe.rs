//! Scalar PDE against independently integrated spatial semi-discretizations.
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::{fs, path::PathBuf};
#[test]
fn parity_pdepe() {
    let id = "pde.parabolic.pdepe";
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..");
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, id).unwrap();
    let mut paths: Vec<_> = ["0.6.0", "0.8.0"]
        .iter()
        .flat_map(|v| fs::read_dir(root.join(format!("golden/mpmath/{id}/{v}"))).unwrap())
        .map(|x| x.unwrap().path())
        .collect();
    paths.sort();
    let mut rows = vec![];
    for path in paths {
        let c: Value = serde_json::from_slice(&fs::read(path).unwrap()).unwrap();
        let env = op.call(&c["request"], &HostCtx::default());
        let fam = &c["case_family"];
        if let Some(code) = c.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{fam}: {env}");
            if code == "E.DOMAIN.NON_PARABOLIC" {
                assert_eq!(env["error"]["details"]["path"], "/f");
                assert!(env["error"]["details"]["df_dux"].as_f64().unwrap() <= 0.);
                if fam == "sign_change" {
                    assert!(env["error"]["details"]["t"].as_f64().unwrap() >= 0.005);
                }
            }
            rows.push(json!({"family":fam,"error":code}));
            continue;
        }
        assert_ne!(env["status"], "error", "{fam}: {env}");
        let ok = env["trust"]["checks"]["space_consistent"]
            .as_bool()
            .unwrap();
        assert_eq!(env["status"], if ok { "ok" } else { "ok_with_warnings" });
        if !ok {
            assert_eq!(env["receipt"]["evidence"]["unreliable"], json!(["/u"]));
            assert_eq!(env["receipt"]["evidence"]["claim"], "unverified");
        }
        assert_eq!(!ok, c.get("expect_postcondition_failed").is_some(), "{fam}");
        if fam == "heat_refined" {
            assert!(ok);
        }
        if fam == "heat" {
            assert!(!ok);
            let estimate = env["result"]["space_error_estimate"].as_f64().unwrap();
            assert!((0.0022..0.0024).contains(&estimate), "{estimate}");
        }
        let r = &env["result"]["u"];
        let q = &c["request"];
        assert_eq!(
            r["shape"],
            json!([
                q["t"].as_array().unwrap().len(),
                q["x"].as_array().unwrap().len()
            ])
        );
        let mut worst = 0f64;
        let mut values = r["data"].as_array().unwrap().iter();
        for row in c["expected"]["u"].as_array().unwrap() {
            for z in row.as_array().unwrap() {
                let diff = (values.next().unwrap().as_f64().unwrap() - z.as_f64().unwrap()).abs();
                worst = worst.max(diff);
            }
        }
        assert!(values.next().is_none() && worst <= 1e-5, "{fam}: {worst}");
        rows.push(json!({"family":fam,"max_abs":worst}));
    }
    assert_eq!(rows.len(), 15);
    fs::write(
        root.join("reports/parity-pdepe.json"),
        serde_json::to_string_pretty(&rows).unwrap() + "\n",
    )
    .unwrap();
}

#[test]
fn maximum_input_grid_and_midpoint_resolution() {
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, "pde.parabolic.pdepe").unwrap();
    let mut q = json!({"x":(0..=100).collect::<Vec<i32>>(), "t":[0,0.01], "initial":"1",
        "c":"1","f":"ux","s":"0","left":{"kind":"flux","expr":"0"},"right":{"kind":"flux","expr":"0"}});
    let env = op.call(&q, &HostCtx::default());
    assert_eq!(env["status"], "ok");
    assert_eq!(env["trust"]["derived"]["refined_spatial_nodes"], 201);
    assert_eq!(env["result"]["space_error_estimate"], 0.);
    q["x"] = json!([1., 1. + f64::EPSILON, 2.]);
    let env = op.call(&q, &HostCtx::default());
    assert_eq!(env["error"]["code"], "E.VALIDATION.RANGE");
}
