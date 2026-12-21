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
    let mut paths: Vec<_> = ["0.6.0","0.8.0"].iter().flat_map(|v| fs::read_dir(root.join(format!("golden/mpmath/{id}/{v}"))).unwrap())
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
            rows.push(json!({"family":fam,"error":code}));
            continue;
        }
        assert_eq!(env["status"], "ok", "{fam}: {env}");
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
    assert_eq!(rows.len(), 14);
    fs::write(
        root.join("reports/parity-pdepe.json"),
        serde_json::to_string_pretty(&rows).unwrap() + "\n",
    )
    .unwrap();
}
