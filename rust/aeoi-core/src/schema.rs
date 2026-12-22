//! Embedded spec schemas, `$ref` inlining (spec 8.1: MCP inputSchema MUST be fully dereferenced) and validation.
use serde_json::{json, Map, Value};
use std::sync::OnceLock;

pub const COMMON: &str = include_str!("../../../schemas/common.schema.json");
pub const ENVELOPE: &str = include_str!("../../../schemas/envelope.schema.json");
pub const ERROR: &str = include_str!("../../../schemas/error.schema.json");
pub const MANIFEST: &str = include_str!("../../../schemas/manifest.schema.json");

fn docs() -> &'static Vec<Value> {
    static D: OnceLock<Vec<Value>> = OnceLock::new();
    D.get_or_init(|| [COMMON, ENVELOPE, ERROR, MANIFEST].iter().map(|s| serde_json::from_str(s).expect("embedded schema")).collect())
}

pub fn doc(name: &str) -> &'static Value {
    docs().iter().find(|d| d["$id"].as_str().map(|i| i.contains(&format!("/{name}/"))).unwrap_or(false)).expect("schema doc")
}

fn pointer<'a>(v: &'a Value, frag: &str) -> Option<&'a Value> {
    if frag.is_empty() {
        Some(v)
    } else {
        v.pointer(frag)
    }
}

fn resolve(r: &str, cur: &Value) -> (Value, Value) {
    if let Some(frag) = r.strip_prefix('#') {
        return (pointer(cur, frag).unwrap_or_else(|| panic!("bad ref {r}")).clone(), cur.clone());
    }
    let (base, frag) = r.split_once('#').unwrap_or((r, ""));
    for d in docs() {
        let id = d["$id"].as_str().unwrap();
        // spec 3.9 J-1: only standard 2020-12 refs (`<$id>` or `<$id>#<JSON Pointer>`); the pre-v0.4
        // `<$id>/<Def>` shorthand is rejected so it cannot creep back into published schemas.
        if base == id {
            return (pointer(d, frag).unwrap_or_else(|| panic!("bad ref {r}")).clone(), d.clone());
        }
    }
    panic!("unresolvable $ref {r}")
}

fn inline_in(v: &Value, cur: &Value, depth: usize) -> Value {
    assert!(depth < 64, "schema $ref recursion too deep");
    match v {
        Value::Object(o) => {
            if let Some(r) = o.get("$ref").and_then(|r| r.as_str()) {
                let (target, tdoc) = resolve(r, cur);
                let mut t = inline_in(&target, &tdoc, depth + 1);
                if let Value::Object(tm) = &mut t {
                    for (k, x) in o {
                        if k != "$ref" {
                            tm.insert(k.clone(), inline_in(x, cur, depth + 1));
                        }
                    }
                }
                return t;
            }
            let mut m = Map::new();
            for (k, x) in o {
                if k == "$defs" || k == "$id" || k == "$schema" {
                    continue;
                }
                m.insert(k.clone(), inline_in(x, cur, depth + 1));
            }
            Value::Object(m)
        }
        Value::Array(a) => Value::Array(a.iter().map(|x| inline_in(x, cur, depth + 1)).collect()),
        _ => v.clone(),
    }
}

/// Fully inline all `$ref`s (internal and aeoi://schemas/...), dropping `$defs`/`$id`.
pub fn inline(schema: &Value) -> Value {
    let mut out = inline_in(schema, schema, 0);
    if let Value::Object(m) = &mut out {
        m.insert("$schema".into(), Value::from("https://json-schema.org/draft/2020-12/schema"));
    }
    out
}

pub struct Validator(jsonschema::JSONSchema);

impl Validator {
    pub fn new(inlined: &Value) -> Validator {
        Validator(jsonschema::JSONSchema::options().with_draft(jsonschema::Draft::Draft202012).compile(inlined).expect("schema compiles"))
    }
    /// (JSON Pointer, message) for each violation, at most `limit`.
    pub fn violations(&self, v: &Value, limit: usize) -> Vec<(String, String)> {
        match self.0.validate(v) {
            Ok(()) => vec![],
            Err(errs) => errs.take(limit).map(|e| (e.instance_path.to_string(), e.to_string())).collect(),
        }
    }
}

/// Result of [`diagnose`]: leaf-level violations (oneOf failures resolved to the intended branch) and
/// lossless RFC 6902 fixes the caller may apply without asking the user.
pub struct Diagnosis {
    pub violations: Vec<(String, String)>,
    pub patches: Vec<Value>,
}

fn raw_errors(schema: &Value, inst: &Value) -> Vec<(String, String, String, bool)> {
    let Ok(c) = jsonschema::JSONSchema::options().with_draft(jsonschema::Draft::Draft202012).compile(schema) else { return vec![] };
    let out = match c.validate(inst) {
        Ok(()) => vec![],
        Err(errs) => errs.map(|e| (e.instance_path.to_string(), e.schema_path.to_string(), e.to_string(), matches!(e.kind, jsonschema::error::ValidationErrorKind::OneOfNotValid))).collect(),
    };
    out
}

/// Nested numeric array → DenseMatrix (row-major), if rectangular.
fn nested_to_dense(v: &Value) -> Option<Value> {
    let rows = v.as_array()?;
    if rows.is_empty() {
        return None;
    }
    let ncol = rows[0].as_array()?.len();
    let mut data = vec![];
    for r in rows {
        let r = r.as_array()?;
        if r.len() != ncol {
            return None;
        }
        for x in r {
            data.push(Value::from(x.as_f64()?));
        }
    }
    Some(serde_json::json!({"dtype": "f64", "shape": [rows.len(), ncol], "data": data}))
}

fn is_dense_matrix_branch(b: &Value) -> bool {
    b["properties"].get("data").is_some() && b["properties"].get("shape").is_some() && b["required"].as_array().map(|r| r.iter().any(|x| x == "data")).unwrap_or(false)
}

/// Required keys that belong to exactly one branch (Matrix: data / data_b64 / uri / format).
fn unique_required_keys(branches: &[Value]) -> Vec<(String, usize)> {
    let mut owners: Vec<(String, Vec<usize>)> = vec![];
    for (i, b) in branches.iter().enumerate() {
        let Some(req) = b.get("required").and_then(|r| r.as_array()) else { continue };
        for k in req.iter().filter_map(|x| x.as_str()) {
            if let Some(e) = owners.iter_mut().find(|(n, _)| n == k) {
                e.1.push(i);
            } else {
                owners.push((k.to_string(), vec![i]));
            }
        }
    }
    owners.into_iter().filter(|(_, v)| v.len() == 1).map(|(k, v)| (k, v[0])).collect()
}

/// String `const` keys that appear on every branch (true tagged unions: `kind`, `mode`).
/// Keys that exist only on some branches (Matrix `order` / `byte_order`) are not discriminators.
fn common_const_keys(branches: &[Value]) -> Vec<String> {
    if branches.is_empty() {
        return vec![];
    }
    let keys_of = |b: &Value| -> Vec<String> {
        b["properties"].as_object().map(|props| {
            props.iter().filter(|(k, p)| p.get("const").map(|c| c.is_string()).unwrap_or(false) && *k != "time_unit" && *k != "unit").map(|(k, _)| k.clone()).collect()
        }).unwrap_or_default()
    };
    let first = keys_of(&branches[0]);
    first.into_iter().filter(|k| branches.iter().all(|b| keys_of(b).contains(k))).collect()
}

fn is_frequency_grid_oneof(branches: &[Value]) -> bool {
    !branches.is_empty() && branches.iter().all(|b| matches!(b["properties"]["mode"]["const"].as_str(), Some("explicit" | "logspace")))
}

pub const FREQ_EXPLICIT_EXAMPLE: &str = r#"{"mode":"explicit","values":[0.1,1,10],"unit":"rad/s"}"#;
pub const FREQ_LOGSPACE_EXAMPLE: &str = r#"{"mode":"logspace","min":0.1,"max":100,"n":50,"unit":"Hz"}"#;

pub fn frequency_example_note() -> String {
    format!("Valid examples: `{FREQ_EXPLICIT_EXAMPLE}` or `{FREQ_LOGSPACE_EXAMPLE}`")
}

/// Lift a nested `explicit`/`logspace` wrapper, or drop a duplicate wrapper when top-level fields are already present.
fn flatten_frequency(v: &Value) -> Option<Value> {
    let o = v.as_object()?;
    for key in ["explicit", "logspace"] {
        let Some(Value::Object(inner)) = o.get(key) else { continue };
        let mut lifted = inner.clone();
        if let Some(m) = o.get("mode") {
            lifted.entry("mode".to_string()).or_insert_with(|| m.clone());
        } else {
            lifted.entry("mode".to_string()).or_insert(json!(key));
        }
        if let Some(u) = o.get("unit") {
            lifted.entry("unit".to_string()).or_insert_with(|| u.clone());
        }
        for k in ["values", "min", "max", "n", "unit", "mode"] {
            if o.contains_key(k) {
                lifted.insert(k.to_string(), o[k].clone());
            }
        }
        lifted.remove("explicit");
        lifted.remove("logspace");
        if lifted.get("mode").and_then(|m| m.as_str()) == Some("explicit") && lifted.get("values").is_some() && lifted.get("unit").is_some() {
            return Some(Value::Object(lifted));
        }
        if lifted.get("mode").and_then(|m| m.as_str()) == Some("logspace") && lifted.get("min").is_some() && lifted.get("max").is_some() && lifted.get("n").is_some() && lifted.get("unit").is_some() {
            return Some(Value::Object(lifted));
        }
    }
    if o.get("mode").and_then(|m| m.as_str()) == Some("explicit") && o.get("values").is_some() && o.get("unit").is_some() && (o.contains_key("explicit") || o.contains_key("logspace")) {
        let mut m = o.clone();
        m.remove("explicit");
        m.remove("logspace");
        return Some(Value::Object(m));
    }
    None
}

/// If `data` is a rectangular nested array (rows), flatten it row-major. Returns the flat `data` array.
fn flatten_nested_data(o: &Map<String, Value>) -> Option<Value> {
    let data = o.get("data")?;
    if !data.as_array()?.first()?.is_array() {
        return None;
    }
    let flat = nested_to_dense(data)?;
    if let Some(shape) = o.get("shape").and_then(|s| s.as_array()) {
        let prod: usize = shape.iter().map(|x| x.as_u64().unwrap_or(0) as usize).product();
        if flat["data"].as_array().map(|a| a.len()).unwrap_or(0) != prod {
            return None;
        }
    }
    Some(flat["data"].clone())
}

fn diagnose_in(schema: &Value, inst: &Value, base: &str, out: &mut Diagnosis, depth: usize) {
    for (ipath, spath, msg, is_oneof) in raw_errors(schema, inst) {
        let full = format!("{base}{ipath}");
        if out.violations.len() >= 20 {
            return;
        }
        if !is_oneof || depth > 8 {
            out.violations.push((full, msg));
            continue;
        }
        let sub_ptr = spath.strip_suffix("/oneOf").unwrap_or(&spath);
        let (Some(sub), Some(sub_inst)) = (schema.pointer(sub_ptr), inst.pointer(&ipath)) else {
            out.violations.push((full, msg));
            continue;
        };
        let branches = sub["oneOf"].as_array().cloned().unwrap_or_default();
        // 1. nested array where a matrix is expected (the most common LLM mistake)
        if branches.iter().any(is_dense_matrix_branch) && sub_inst.is_array() {
            match nested_to_dense(sub_inst) {
                Some(dense) => {
                    out.violations.push((full.clone(), "A matrix must be an object {\"dtype\":\"f64\",\"shape\":[rows,cols],\"data\":[...]} with data flattened row-major (row by row); a nested array was received.".into()));
                    out.patches.push(serde_json::json!({"op": "replace", "path": full, "value": dense}));
                }
                None => out.violations.push((full, "A matrix must be an object {\"dtype\",\"shape\",\"data\"} with data a 1-D row-major array; a vector also needs a 2-D shape (column [n,1], row [1,n]).".into())),
            }
            continue;
        }
        // 2. Frequency-grid wrappers: `{explicit:{...}}` or mixed top-level + nested fields.
        if is_frequency_grid_oneof(&branches) {
            if let Some(flat) = flatten_frequency(sub_inst) {
                out.violations.push((full.clone(), format!("A frequency grid must be an object with mode at the top level; do not nest the fields under explicit/logspace. {}", frequency_example_note())));
                out.patches.push(json!({"op": "replace", "path": full, "value": flat}));
                continue;
            }
        }
        // 3. Discriminate Matrix by unique required keys (data / data_b64 / uri / format), then
        //    tagged unions by const keys that exist on every branch (kind, mode). Never require
        //    a const that only some branches have (e.g. order on the b64/uri encodings).
        let mut chosen: Option<&Value> = None;
        if let Some(o) = sub_inst.as_object() {
            if let Some((_, idx)) = unique_required_keys(&branches).into_iter().find(|(k, _)| o.contains_key(k)) {
                chosen = Some(&branches[idx]);
            }
            let disc_keys = common_const_keys(&branches);
            if chosen.is_none() {
                for k in &disc_keys {
                    if let Some(val) = o.get(k) {
                        chosen = branches.iter().find(|b| b["properties"][k]["const"] == *val);
                        if chosen.is_none() {
                            let allowed: Vec<Value> = branches.iter().filter_map(|b| b["properties"][k].get("const").cloned()).collect();
                            let mut m = format!("{k} = {val} is invalid; it must be one of {}.", Value::Array(allowed));
                            if is_frequency_grid_oneof(&branches) {
                                m = format!("{m}{}", frequency_example_note());
                            }
                            out.violations.push((format!("{full}/{k}"), m));
                        }
                        break;
                    }
                }
            }
            if chosen.is_none() && !disc_keys.is_empty() && !disc_keys.iter().any(|k| o.contains_key(k)) {
                let allowed: Vec<Value> = branches.iter().filter_map(|b| b["properties"][&disc_keys[0]].get("const").cloned()).collect();
                let mut m = format!("Missing discriminator \"{}\" (one of {}).", disc_keys[0], Value::Array(allowed));
                if is_frequency_grid_oneof(&branches) {
                    m = format!("{m}{}", frequency_example_note());
                }
                out.violations.push((full.clone(), m));
                continue;
            }
            if chosen.is_none() && disc_keys.iter().any(|k| o.contains_key(k)) {
                continue;
            }
            // DenseMatrix written with nested rows in `data` — flatten losslessly.
            if let Some(flat) = flatten_nested_data(o) {
                out.violations.push((format!("{full}/data"), "Matrix data must be a 1-D row-major array; nested rows and columns were received.".into()));
                out.patches.push(json!({"op": "replace", "path": format!("{full}/data"), "value": flat}));
                continue;
            }
        }
        // 4. fall back to the branch with the fewest violations
        let b = chosen.cloned().or_else(|| branches.iter().min_by_key(|b| raw_errors(b, sub_inst).len()).cloned());
        match b {
            Some(b) => {
                if is_frequency_grid_oneof(&branches) {
                    let before = out.violations.len();
                    diagnose_in(&b, sub_inst, &full, out, depth + 1);
                    for v in out.violations.iter_mut().skip(before) {
                        if !v.1.contains("Valid examples") {
                            v.1 = format!("{}{}", v.1, frequency_example_note());
                        }
                    }
                } else {
                    diagnose_in(&b, sub_inst, &full, out, depth + 1);
                }
            }
            None => {
                let m = if is_frequency_grid_oneof(&branches) { format!("{msg}{}", frequency_example_note()) } else { msg };
                out.violations.push((full, m));
            }
        }
    }
}

/// Explain why `inst` violates `schema` (inlined) at leaf level, resolving `oneOf` failures to the
/// branch the caller evidently meant (discriminator `kind`/`mode`, else fewest violations).
pub fn diagnose(schema: &Value, inst: &Value) -> Diagnosis {
    let mut d = Diagnosis { violations: vec![], patches: vec![] };
    diagnose_in(schema, inst, "", &mut d, 0);
    d
}

/// Envelope schema with `result` replaced by an operator's output schema (MCP outputSchema).
pub fn envelope_with_result(output_schema_inlined: &Value) -> Value {
    let mut env = inline(doc("envelope"));
    env["properties"]["result"] = serde_json::json!({"oneOf": [{"type": "null"}, output_schema_inlined.clone()]});
    if let Value::Object(m) = &mut env {
        m.remove("$schema");
    }
    env
}

/// Fill missing top-level `default` values from the operator's input schema (spec H-1 / P-2, v0.4.27).
/// Only top-level properties are filled (same scope as 9.4 CF-2). `exec` is not a schema default and is
/// left untouched; callers typically strip it before hashing.
pub fn apply_top_level_defaults(schema: &Value, args: &Value) -> Value {
    let mut out = args.clone();
    let Some(obj) = out.as_object_mut() else {
        return out;
    };
    let Some(props) = schema.get("properties").and_then(|p| p.as_object()) else {
        return out;
    };
    for (k, spec) in props {
        if !obj.contains_key(k) {
            if let Some(d) = spec.get("default") {
                obj.insert(k.clone(), d.clone());
            }
        }
    }
    out
}


#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn inline_has_no_refs() {
        let s = inline(doc("envelope"));
        assert!(!serde_json::to_string(&s).unwrap().contains("$ref"));
        let m = inline(&serde_json::json!({"$ref": "aeoi://schemas/common/0.4#/$defs/Matrix"}));
        assert!(!serde_json::to_string(&m).unwrap().contains("$ref"));
        let v = Validator::new(&m);
        assert!(v.violations(&serde_json::json!({"dtype":"f64","shape":[1],"data":[1]}), 5).is_empty());
        assert!(!v.violations(&serde_json::json!({"dtype":"f64","shape":[1],"data":[1],"bogus":1}), 5).is_empty());
        let sp = serde_json::json!({"dtype":"f64","shape":[1,1],"format":"csr","indptr":[0,1],"indices":[0],"data":[2]});
        assert!(v.violations(&sp, 5).is_empty());
    }

    #[test]
    #[should_panic(expected = "unresolvable $ref")]
    fn shorthand_ref_rejected() {
        // spec 3.9 J-1: `<$id>/<Def>` is not standard JSON Schema and must not resolve
        inline(&serde_json::json!({"$ref": "aeoi://schemas/common/0.4/Matrix"}));
    }

    #[test]
    fn diagnose_resolves_oneof() {
        let s = inline(&serde_json::json!({"type":"object","properties":{"A":{"$ref":"aeoi://schemas/common/0.4#/$defs/Matrix"},"system":{"$ref":"aeoi://schemas/common/0.4#/$defs/LtiSystem"}}}));
        let d = diagnose(&s, &serde_json::json!({"A":[[0,1],[2,3]]}));
        assert_eq!(d.patches.len(), 1);
        assert_eq!(d.patches[0]["value"]["data"], serde_json::json!([0.0,1.0,2.0,3.0]));
        assert_eq!(d.patches[0]["path"], "/A");
        let d = diagnose(&s, &serde_json::json!({"system":{"kind":"tf","num":[1],"den":[1,1]}}));
        assert_eq!(d.violations.len(), 1, "{:?}", d.violations);
        assert!(d.violations[0].1.contains("ts"), "{:?}", d.violations);
        let d = diagnose(&s, &serde_json::json!({"system":{"kind":"transfer","num":[1],"den":[1,1],"ts":0}}));
        assert_eq!(d.violations[0].0, "/system/kind");
        let d = diagnose(&s, &serde_json::json!({"system":{"kind":"ss","A":{"dtype":"f64","shape":[1,1],"data":[1]},"B":[[1]],"C":{"dtype":"f64","shape":[1,1],"data":[1]},"D":{"dtype":"f64","shape":[1,1],"data":[0]},"ts":0}}));
        assert_eq!(d.patches[0]["path"], "/system/B", "{:?}", d.violations);
    }

    #[test]
    fn apply_top_level_defaults_fills_missing_only() {
        let schema = serde_json::json!({"type":"object","properties":{
            "type": {"type":"string","default":"continuous"},
            "rel_tol": {"type":"number","default":1e-10},
            "Q": {"type":"object"}
        }});
        let omitted = serde_json::json!({"Q": 1});
        let filled = apply_top_level_defaults(&schema, &omitted);
        assert_eq!(filled["type"], "continuous");
        assert_eq!(filled["rel_tol"], 1e-10);
        assert_eq!(filled["Q"], 1);
        let written = serde_json::json!({"Q": 1, "type": "discrete", "rel_tol": 1e-10});
        let filled2 = apply_top_level_defaults(&schema, &written);
        assert_eq!(filled2["type"], "discrete", "must not overwrite an explicit value");
        assert_eq!(filled2["rel_tol"], 1e-10);
        // omit vs write-the-default must produce the same canonical object for hashing
        let a = apply_top_level_defaults(&schema, &serde_json::json!({"Q": 1}));
        let b = apply_top_level_defaults(&schema, &serde_json::json!({"Q": 1, "type": "continuous", "rel_tol": 1e-10}));
        assert_eq!(a, b);
        // exec is not filled from the schema; it is stripped by the hasher, not here
        let with_exec = apply_top_level_defaults(&schema, &serde_json::json!({"Q": 1, "exec": {"dry_run": true}}));
        assert_eq!(with_exec["exec"]["dry_run"], true);
        assert_eq!(with_exec["type"], "continuous");
    }

    #[test]
    fn matrix_oneof_uses_data_not_order() {
        let s = inline(&serde_json::json!({"type":"object","properties":{"A":{"$ref":"aeoi://schemas/common/0.4#/$defs/Matrix"}}}));
        // already-flat DenseMatrix is valid — no diagnosis
        let ok = serde_json::json!({"A":{"dtype":"f64","shape":[2,2],"data":[0.0,1.0,2.0,3.0]}});
        assert!(Validator::new(&s).violations(&ok, 5).is_empty());
        let d = diagnose(&s, &ok);
        assert!(d.violations.is_empty(), "{:?}", d.violations);
        // nested rows (3 columns so a row cannot be mistaken for Complex [re, im])
        let nested = serde_json::json!({"A":{"dtype":"f64","shape":[2,3],"data":[[0.0,1.0,2.0],[3.0,4.0,5.0]]}});
        let d = diagnose(&s, &nested);
        assert!(!d.violations.is_empty(), "expected a violation for nested data");
        for (_, msg) in &d.violations {
            assert!(!msg.contains("order"), "must not report missing order: {msg}");
        }
        assert_eq!(d.patches.len(), 1, "{:?}", d.patches);
        assert_eq!(d.patches[0]["path"], "/A/data");
        assert_eq!(d.patches[0]["value"], serde_json::json!([0.0, 1.0, 2.0, 3.0, 4.0, 5.0]));
    }

    #[test]
    fn frequency_grid_errors_include_example_and_flatten() {
        // mimic bode's frequency oneOf
        let freq = serde_json::json!({"oneOf":[
            {"type":"object","additionalProperties":false,"required":["mode","values","unit"],
             "properties":{"mode":{"const":"explicit"},"values":{"type":"array","items":{"type":"number"},"minItems":1},"unit":{"enum":["rad/s","Hz"]}}},
            {"type":"object","additionalProperties":false,"required":["mode","min","max","n","unit"],
             "properties":{"mode":{"const":"logspace"},"min":{"type":"number"},"max":{"type":"number"},"n":{"type":"integer"},"unit":{"enum":["rad/s","Hz"]}}}
        ]});
        let s = serde_json::json!({"type":"object","properties":{"frequency": freq}, "required":["frequency"]});
        let wrapped = serde_json::json!({"frequency":{"explicit":{"values":[1,2,3],"mode":"explicit","unit":"rad/s"}}});
        let d = diagnose(&s, &wrapped);
        assert!(!d.violations.is_empty());
        assert!(d.violations.iter().any(|(_, m)| m.contains("Valid examples") && m.contains("mode\":\"explicit")), "{:?}", d.violations);
        assert_eq!(d.patches[0]["path"], "/frequency");
        assert_eq!(d.patches[0]["value"]["mode"], "explicit");
        assert_eq!(d.patches[0]["value"]["values"], serde_json::json!([1,2,3]));
        let mixed = serde_json::json!({"frequency":{"mode":"explicit","values":[1,2],"unit":"rad/s","explicit":{"values":[1,2],"mode":"explicit","unit":"rad/s"}}});
        let d = diagnose(&s, &mixed);
        assert!(d.patches.iter().any(|p| p["path"] == "/frequency"), "{:?}", d.patches);
        let missing = serde_json::json!({"frequency":{"values":[1,2],"unit":"rad/s"}});
        let d = diagnose(&s, &missing);
        assert!(d.violations.iter().any(|(_, m)| m.contains("Valid examples")), "{:?}", d.violations);
    }

}
