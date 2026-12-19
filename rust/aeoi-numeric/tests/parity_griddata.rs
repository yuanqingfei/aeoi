//! Scattered interpolation against SciPy and exact tie references.
use aeoi_core::HostCtx;
use serde_json::{json, Value};
use std::path::PathBuf;
#[test]
fn parity_griddata() {
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..");
    let id = "interp.scattered.griddata";
    let reg = aeoi_numeric::registry();
    let op = aeoi_numeric::find(&reg, id).unwrap();
    let mut report = Vec::new();
    let mut files: Vec<_> =
        std::fs::read_dir(root.join(format!("golden/python-control/{id}/0.4.0")))
            .unwrap()
            .map(|e| e.unwrap().path())
            .collect();
    files.sort();
    for path in files {
        let c: Value = serde_json::from_slice(&std::fs::read(path).unwrap()).unwrap();
        let r = &c["request"];
        let env = op.call(r, &HostCtx::default());
        let name = &c["case_family"];
        if let Some(code) = c.get("expected_error") {
            assert_eq!(&env["error"]["code"], code, "{name}: {env}");
            report.push(json!({"family":name,"error":code}));
            continue;
        }
        assert_eq!(env["status"], "ok", "{name}: {env}");
        let scale = r["v"]
            .as_array()
            .unwrap()
            .iter()
            .map(|v| v.as_f64().unwrap().abs())
            .fold(0., f64::max);
        let want = c["expected"]["vq"].as_array().unwrap();
        let v = env["result"]["vq"].as_array().unwrap();
        assert_eq!(v.len(), want.len());
        let mut worst = 0f64;
        for (x, y) in v.iter().zip(want) {
            if y.is_null() {
                assert!(x.is_null());
            } else {
                worst = worst.max((x.as_f64().unwrap() - y.as_f64().unwrap()).abs());
            }
        }
        assert!(worst <= scale * 1e-12, "{name}: {worst}");
        report.push(json!({"family":name,"max_abs":worst}));
    }
    assert_eq!(report.len(), 11);
    std::fs::write(
        root.join("reports/parity-griddata.json"),
        serde_json::to_string_pretty(&report).unwrap() + "\n",
    )
    .unwrap();
}
