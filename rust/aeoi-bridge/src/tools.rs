//! Tool bridge: AEOI operators ⇄ LLM function declarations, executed in-process.
//!
//! In-process (aeoi-control registry) rather than aeoi-mcp over stdio: it is the very same
//! `DynOperator::call` pipeline the MCP server wraps (schema validation → validate → execute →
//! envelope), so the envelope is byte-identical, but there is no child process to spawn/supervise
//! (simpler on Windows), no JSON-RPC framing, and latency is the operator's own.
use crate::schema_conv::{llm_surface, to_gemini, user_provenance_fields, Loss, USER_QUOTE};
use aeoi_core::{DynOperator, HostCtx};
use serde_json::{json, Map, Value};
use std::collections::BTreeMap;
use web_time::Instant;

static CALLS: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

#[derive(Clone)]
pub struct ToolDef {
    pub name: String,
    pub operator_id: String,
    /// English title from the operator manifest (UI); the model still sees `description`.
    pub title: String,
    pub description: String,
    /// Provider-independent JSON Schema (OpenAI-compatible providers use this as-is).
    pub json_schema: Value,
    /// Gemini OpenAPI-subset schema.
    pub gemini_schema: Value,
    pub losses: Vec<Loss>,
    /// Inputs that must be grounded in the user's words (`x-aeoi-provenance: "user"`, spec F-5).
    pub user_fields: Vec<String>,
    /// Declared unit of each user-provenance field (`x-aeoi-unit` or `_hz` / `_rad_s` suffix).
    pub user_units: BTreeMap<String, String>,
}

pub struct Bridge {
    reg: Vec<Box<dyn DynOperator>>,
    pub tools: Vec<ToolDef>,
    host: HostCtx,
    /// Host/deployment method policy (spec MS-10); merged into every call's `exec.method_policy`.
    host_method_policy: Option<Value>,
}

fn description_for(op: &dyn DynOperator) -> String {
    let m = &op.meta().manifest;
    let mut d = format!("[{}] {}", m["id"].as_str().unwrap_or(""), m["description"].as_str().unwrap_or(""));
    if let Some(pre) = m["applicability"]["preconditions"].as_array() {
        let p: Vec<&str> = pre.iter().filter_map(|x| x.as_str()).collect();
        if !p.is_empty() {
            d.push_str(" Preconditions: ");
            d.push_str(&p.join("; "));
            d.push('.');
        }
    }
    if let Some(nf) = m["applicability"]["not_for"].as_array() {
        let p: Vec<&str> = nf.iter().filter_map(|x| x.as_str()).collect();
        if !p.is_empty() {
            d.push_str(" Not for: ");
            d.push_str(&p.join("; "));
            d.push('.');
        }
    }
    if m["applicability"]["siso_only"] == true {
        d.push_str(" SISO only.");
    }
    // MS-11: tell the model which methods exist when there is a choice (single-method operators: unchanged text).
    let methods = aeoi_core::method::registered(m);
    if methods.len() > 1 {
        d.push_str(&format!(" Available methods (the first is the default): {}.", methods.iter().map(|x| x.id.as_str()).collect::<Vec<_>>().join(", ")));
    }
    d
}

impl Default for Bridge {
    fn default() -> Self {
        Self::new()
    }
}

impl Bridge {
    pub fn new() -> Bridge {
        let reg = aeoi_ops::registry();
        let tools = reg
            .iter()
            .map(|op| {
                let mut js = llm_surface(&op.meta().input_schema);
                // Detect inlined LtiSystem alternatives by their discriminator, not argument names.
                let passthrough = "Pass the system JSON returned by the previous tool through unchanged as this argument; do not retype or simplify coefficients.";
                let mut takes_system = false;
                for field in js["properties"].as_object_mut().unwrap().values_mut() {
                    if field["oneOf"].as_array().is_some_and(|branches| {
                        branches.iter().any(|v| v["properties"]["kind"]["const"] == "tf")
                    }) {
                        takes_system = true;
                        let d = field["description"].as_str().unwrap_or_default();
                        field["description"] = json!(format!("{d} {passthrough}"));
                    }
                }
                let mut losses = vec![];
                let g = to_gemini(&js, &mut losses);
                let schema = &op.meta().input_schema;
                let user_fields = user_provenance_fields(schema);
                let mut user_units = BTreeMap::new();
                for f in &user_fields {
                    let schema_u = schema["properties"][f].get("x-aeoi-unit").and_then(|x| x.as_str());
                    if let Some(u) = crate::answer::declared_unit(f, schema_u) {
                        let label = match u {
                            crate::answer::QtyUnit::Hz => "Hz",
                            crate::answer::QtyUnit::RadS => "rad/s",
                            crate::answer::QtyUnit::Seconds => "s",
                        };
                        user_units.insert(f.clone(), label.to_string());
                    }
                }
                let mut description = description_for(op.as_ref());
                if takes_system {
                    description.push(' ');
                    description.push_str(passthrough);
                }
                if !user_fields.is_empty() {
                    description.push_str(&format!(" Parameters the user must supply and that must not be assumed: {} (if the user did not provide them, ask first and do not call this tool).", user_fields.join(", ")));
                }
                ToolDef {
                    name: op.meta().manifest["mcp"]["tool_name"].as_str().unwrap().to_string(),
                    operator_id: op.meta().id.clone(),
                    title: op.meta().manifest["title"].as_str().unwrap_or("").to_string(),
                    description,
                    json_schema: js,
                    gemini_schema: g,
                    losses,
                    user_fields,
                    user_units,
                }
            })
            .collect();
        Bridge { reg, tools, host: HostCtx::default(), host_method_policy: None }
    }

    /// Set the host policy (MS-10): e.g. `{"constraints": {"backend_library_in": ["audited-lib"]}}`. The model cannot
    /// loosen it: a request-supplied `method_policy` is intersected with it, never the other way round.
    pub fn with_method_policy(mut self, policy: Value) -> Bridge {
        self.host_method_policy = Some(policy);
        self
    }

    pub fn tool(&self, name: &str) -> Option<&ToolDef> {
        self.tools.iter().find(|t| t.name == name || t.operator_id == name)
    }

    /// Run one tool call; always returns an AEOI envelope (bridge-level failures are wrapped in the
    /// same error shape so the model sees a uniform `isError` + remediation contract).
    /// Replay-verify an envelope's receipt (spec 4.3) for a tool call; `_user_quote` is stripped as in `call`.
    pub fn verify(&self, name_or_id: &str, args: &Value, envelope: &Value) -> Value {
        let mut args = args.clone();
        if let Some(o) = args.as_object_mut() {
            o.remove(USER_QUOTE);
        }
        let id = self.tool(name_or_id).map(|t| t.operator_id.clone()).unwrap_or_else(|| name_or_id.to_string());
        match self.reg.iter().find(|o| o.meta().id == id) {
            Some(op) => aeoi_core::receipt::verify(op.as_ref(), &args, envelope, &self.host),
            None => json!({"verdict": "unknown_operator", "operator": {"id": id}}),
        }
    }

    pub fn call(&self, name: &str, args: &Value) -> (Value, f64) {
        self.call_grounded(name, args, None)
    }

    /// Like [`Bridge::call`]; with `user_text` (everything the user said in this conversation) the
    /// F-5 grounding check runs first: each `x-aeoi-provenance: "user"` input must be quoted in
    /// `_user_quote`, the quote must occur in the user's text, and it must state the same number.
    /// Without `user_text` (direct UI calls) the quote is only stripped.
    pub fn call_grounded(&self, name: &str, args: &Value, user_text: Option<&str>) -> (Value, f64) {
        let t0 = Instant::now();
        let mut args = args.clone();
        let quotes = args.as_object_mut().and_then(|o| o.remove(USER_QUOTE));
        if let (Some(t), Some(text)) = (self.tool(name), user_text) {
            if let Some(err) = check_grounding(t, &args, quotes.as_ref(), text) {
                return (err, t0.elapsed().as_secs_f64() * 1e3);
            }
        }
        let args = &args;
        let env = match aeoi_ops::find(&self.reg, name) {
            None => bridge_error(
                "E.VALIDATION.UNKNOWN_TOOL",
                &format!("No tool named {name}."),
                &format!("Choose one of the available tools: {}", self.tools.iter().map(|t| t.name.as_str()).collect::<Vec<_>>().join(", ")),
            ),
            Some(op) => {
                if !args.is_object() {
                    bridge_error("E.VALIDATION.SCHEMA", "Tool arguments must be a JSON object.", "Pass an object matching the function declaration's parameters.")
                } else {
                    let mut a = args.clone();
                    let exec = a.as_object_mut().unwrap().entry("exec").or_insert_with(|| json!({}));
                    if let Some(e) = exec.as_object_mut() {
                        if let Some(p) = aeoi_core::method::merge_policies(self.host_method_policy.as_ref(), e.get("method_policy")) {
                            // Empty intersections cannot be sent on the wire (minItems: 1).
                            // Use the shared selector for MS-6 diagnostics before schema validation.
                            if self.host_method_policy.is_some()
                                && [&p["require"], &p["constraints"]["backend_library_in"]].iter().any(|v| v.as_array().is_some_and(Vec::is_empty))
                            {
                                if let Err(err) = aeoi_core::method::resolve(&op.meta().manifest, Some(&p)) {
                                    let env = json!({"spec": aeoi_core::SPEC, "status": "error", "result": null, "trust": null, "error": err.to_json()});
                                    return (env, t0.elapsed().as_secs_f64() * 1e3);
                                }
                            }
                            e.insert("method_policy".into(), p);
                        }
                        e.entry("request_id").or_insert_with(|| json!(format!("web-{}", CALLS.fetch_add(1, std::sync::atomic::Ordering::Relaxed) + 1)));
                    }
                    op.call(&a, &self.host)
                }
            }
        };
        (env, t0.elapsed().as_secs_f64() * 1e3)
    }
}

fn squash(s: &str) -> String {
    crate::answer::normalize(s).chars().filter(|c| !c.is_whitespace() && !"$*`\\{}".contains(*c)).collect::<String>().to_lowercase()
}

/// Split a quote into per-element pieces (array parameters may be quoted element-wise, F-5(c)).
fn quote_pieces(raw: &Value) -> Vec<String> {
    if let Some(s) = raw.as_str() {
        let seps = [',', '，', ';', '、', '–', '—'];
        let mut parts: Vec<String> = vec![s.to_string()];
        for sep in seps {
            parts = parts.into_iter().flat_map(|p| p.split(sep).map(|x| x.to_string()).collect::<Vec<_>>()).collect();
        }
        for word in [" and ", "及", "和", "至", "到"] {
            parts = parts.into_iter().flat_map(|p| p.split(word).map(|x| x.to_string()).collect::<Vec<_>>()).collect();
        }
        let parts: Vec<String> = parts.into_iter().map(|p| p.trim().to_string()).filter(|p| !p.is_empty()).collect();
        if parts.is_empty() { vec![s.trim().to_string()] } else { parts }
    } else if let Some(arr) = raw.as_array() {
        arr.iter().filter_map(|x| x.as_str().map(|s| s.trim().to_string())).filter(|s| !s.is_empty()).collect()
    } else {
        vec![]
    }
}

fn numeric_values(v: &Value) -> Option<Vec<f64>> {
    if let Some(x) = v.as_f64() {
        Some(vec![x])
    } else if let Some(a) = v.as_array() {
        let xs: Vec<f64> = a.iter().filter_map(|x| x.as_f64()).collect();
        if xs.len() == a.len() && !xs.is_empty() { Some(xs) } else { None }
    } else {
        None
    }
}

/// Spec F-5 grounding check (binding level). Returns an error envelope when a user-provenance
/// input is not backed by the user's own words.
pub fn check_grounding(t: &ToolDef, args: &Value, quotes: Option<&Value>, user_text: &str) -> Option<Value> {
    for f in &t.user_fields {
        let Some(v) = args.get(f.as_str()) else { continue }; // absent → operator reports the missing input
        let raw_q = quotes.and_then(|q| q.get(f.as_str()));
        let pieces = raw_q.map(quote_pieces).unwrap_or_default();
        let q_display = raw_q.and_then(|x| x.as_str()).unwrap_or("").trim();
        let unit = t.user_units.get(f).map(|s| s.as_str());
        let problem = if pieces.is_empty() || pieces.iter().all(|p| p.is_empty()) {
            Some(format!("Missing {USER_QUOTE}.{f}: nothing says which user sentence {f} = {v} comes from"))
        } else if let Some(p) = pieces.iter().find(|p| !squash(user_text).contains(&squash(p))) {
            Some(format!("The quote \"{p}\" for {USER_QUOTE}.{f} is not in the user message"))
        } else if let Some(xs) = numeric_values(v) {
            let joined = pieces.join(" ");
            let missing = xs.iter().copied().find(|x| !crate::answer::quote_states_number_in(&joined, *x, unit));
            if let Some(x) = missing {
                Some(format!("The quote \"{}\" for {USER_QUOTE}.{f} does not contain the number {x}", if q_display.is_empty() { joined } else { q_display.to_string() }))
            } else {
                None
            }
        } else {
            None
        };
        if let Some(p) = problem {
            let xs = numeric_values(v).unwrap_or_default();
            let suggested = if xs.len() == 1 {
                crate::answer::unique_source_span(user_text, xs[0], unit).map(|s| json!(s))
            } else if xs.len() > 1 {
                let spans: Vec<String> = xs.iter().filter_map(|x| crate::answer::unique_source_span(user_text, *x, unit)).collect();
                if spans.len() == xs.len() { Some(json!(spans)) } else { None }
            } else {
                None
            };
            let mut message = format!("{p}. {f} has a physical meaning and must not be assumed (spec F-5); the user must state it.");
            if let Some(span) = &suggested {
                let shown = span.as_str().map(|s| s.to_string()).unwrap_or_else(|| span.to_string());
                message = format!("{message} The user's words \"{shown}\" match this value after unit conversion; a patch can rewrite the quote.");
            }
            let mut e = aeoi_core::OpError::new(
                "E.VALIDATION.UNGROUNDED_INPUT",
                message,
                format!("Do not guess {f}. Ask the user for {f} (including the unit) and call again after they answer; do not retry with a \"usual\" value."),
            )
            .detail("source", json!("aeoi-web bridge"))
            .detail("field", json!(f))
            .detail("value", v.clone())
            .detail("quote", raw_q.cloned().unwrap_or(json!(q_display)))
            .path(&format!("/{f}"));
            if let Some(span) = suggested {
                e = e.remedy(aeoi_core::error::modify_input(
                    "replace_quote_with_source_span",
                    &format!("Rewrite {USER_QUOTE}.{f} to the span of the user's words that matches this number (including unit conversion); lossless"),
                    "high",
                    false,
                    if quotes.is_some_and(Value::is_object) {
                        let op = if raw_q.is_some() { "replace" } else { "add" };
                        json!([{"op": op, "path": format!("/{USER_QUOTE}/{f}"), "value": span}])
                    } else {
                        json!([{"op": "add", "path": format!("/{USER_QUOTE}"), "value": {(f): span}}])
                    },
                ));
            } else {
                let cands = crate::answer::candidate_source_spans(user_text, unit);
                e = e.detail("candidate_spans", json!(cands));
            }
            let e = e.remedy(aeoi_core::error::ask_user("ask_user_for_value", &format!("Ask the user for {f} (including the unit)")));
            return Some(json!({"spec": aeoi_core::SPEC, "status": "error", "result": null, "trust": null, "error": e.to_json()}));
        }
    }
    None
}

pub fn is_error(env: &Value) -> bool {
    env["status"] == "error" || env.get("error").map(|e| !e.is_null()).unwrap_or(false)
}

fn bridge_error(code: &str, msg: &str, fix: &str) -> Value {
    let e = aeoi_core::OpError::new(code, msg, fix).detail("source", json!("aeoi-web bridge"));
    json!({"spec": aeoi_core::SPEC, "status": "error", "result": null, "trust": null, "error": e.to_json()})
}

/// What the model gets back: the envelope with long numeric arrays down-sampled (the UI keeps the
/// full envelope). Arrays longer than `max_len` numbers are replaced by an evenly spaced subset plus
/// min/max, flagged with `_downsampled` so the model knows not to quote interpolated values.
pub fn compact_for_model(env: &Value, max_len: usize) -> Value {
    fn is_system(o: &Map<String, Value>) -> bool {
        matches!(o.get("kind").and_then(|k| k.as_str()), Some("tf" | "ss" | "zpk")) && (o.contains_key("num") || o.contains_key("A") || o.contains_key("z"))
    }
    fn walk(v: &Value, max_len: usize, n: &mut usize) -> Value {
        match v {
            Value::Object(o) => {
                // spec K-6 / F-6 (v0.3.6): an LtiSystem is a handle the model passes to the next call;
                // it is never downsampled (a thinned system could not be chained).
                if is_system(o) {
                    return v.clone();
                }
                if let (Some(Value::Array(data)), Some(shape)) = (o.get("data"), o.get("shape")) {
                    if data.len() > max_len && data.iter().all(|x| x.is_number()) {
                        *n += 1;
                        let nums: Vec<f64> = data.iter().filter_map(|x| x.as_f64()).collect();
                        let step = (nums.len() - 1) as f64 / (max_len - 1) as f64;
                        let idx: Vec<usize> = (0..max_len).map(|i| (i as f64 * step).round() as usize).collect();
                        let mut m = Map::new();
                        for (k, x) in o {
                            if k != "data" {
                                m.insert(k.clone(), x.clone());
                            }
                        }
                        m.insert("_downsampled".into(), json!({"original_shape": shape, "kept_flat_indices": idx, "min": nums.iter().cloned().fold(f64::INFINITY, f64::min), "max": nums.iter().cloned().fold(f64::NEG_INFINITY, f64::max), "note": "Array is too long; only evenly spaced samples are shown (a display view, not evidence, and not values that have been checked). For exact point values, call again with an explicit frequency or time grid"}));
                        m.insert("data".into(), Value::Array(idx.iter().map(|&i| json!(nums[i])).collect()));
                        return Value::Object(m);
                    }
                }
                Value::Object(o.iter().filter(|(k, _)| k.as_str() != "provenance").map(|(k, x)| (k.clone(), walk(x, max_len, n))).collect())
            }
            Value::Array(a) => Value::Array(a.iter().map(|x| walk(x, max_len, n)).collect()),
            _ => v.clone(),
        }
    }
    let mut n = 0;
    let mut out = walk(env, max_len, &mut n);
    if let Some(r) = env.get("receipt").filter(|r| r.is_object()) {
        let mut short = receipt_for_model(r);
        if n > 0 {
            // spec E-13: the evidence is about the full result the operator computed, not this view
            short["result_view"] = json!({"downsampled_arrays": n, "note": "Arrays in result marked _downsampled are a sampled view: claim refers to the full result the operator computed, and the sampled numbers must not be cited as checked evidence"});
        }
        out["receipt"] = short;
    }
    out
}

/// The model sees a short form of the receipt (spec 4.3): the evidence claim, failed post-conditions,
/// exactness class, the assumptions the operator does NOT check (the model must make sure they hold or
/// say so), and the result fingerprint to cite. v0.3.6: `coverage` when a check is not over the whole
/// result (E-12) and `unreliable_fields` when a failed check guards result fields (E-13).
pub fn receipt_for_model(r: &Value) -> Value {
    let caller: Vec<Value> = r["assumptions"].as_array().into_iter().flatten()
        .filter(|a| a["enforced_by"] == "caller").map(|a| a["statement"].clone()).collect();
    let mut out = json!({
        "claim": r["evidence"]["claim"], "failed_postconditions": r["evidence"]["failed"],
        "exactness": {"class": r["exactness"]["class"], "bound_kind": r["exactness"]["bound_kind"]},
        "unchecked_assumptions": caller, "method": r["method"]["id"], "fingerprint": r["fingerprint"]["result"],
    });
    if let Some(c) = r["evidence"].get("coverage") {
        out["coverage"] = c.clone();
    }
    if let Some(u) = r["evidence"].get("unreliable") {
        out["unreliable_fields"] = u.clone();
        out["unreliable_note"] = json!("These result fields are guarded by a failed postcondition; do not cite them as a conclusion or use them in the next step");
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn one_tool_per_operator_with_names_valid_for_all_providers() {
        let b = Bridge::new();
        assert_eq!(b.tools.len(), aeoi_ops::registry().len());
        for t in &b.tools {
            assert!(t.name.chars().all(|c| c.is_ascii_alphanumeric() || c == '_'), "{}", t.name);
            assert!(t.name.len() <= 64);
            assert!(t.description.len() > 20);
        }
    }

    #[test]
    fn receipt_short_form_and_verify() {
        let b = Bridge::new();
        let args = json!({"A":{"dtype":"f64","shape":[2,2],"data":[0,1,0,0]},"B":{"dtype":"f64","shape":[2,1],"data":[0,1]},"Q":{"dtype":"f64","shape":[2,2],"data":[1,0,0,1]},"R":{"dtype":"f64","shape":[1,1],"data":[1]}});
        let (env, _) = b.call("control_design_lqr", &args);
        let short = compact_for_model(&env, 120);
        assert_eq!(short["receipt"]["claim"], "verified");
        assert!(short["receipt"]["unchecked_assumptions"].as_array().unwrap().len() >= 1);
        assert!(short["receipt"].get("assumptions").is_none(), "model gets the short form only");
        let mut with_quote = args.clone();
        with_quote["_user_quote"] = json!({});
        assert_eq!(b.verify("control_design_lqr", &with_quote, &env)["verdict"], "bitwise_match");
    }

    #[test]
    fn call_success_error_unknown() {
        let b = Bridge::new();
        let (ok, ms) = b.call("control_design_lqr", &json!({"A":{"dtype":"f64","shape":[2,2],"data":[0,1,0,0]},"B":{"dtype":"f64","shape":[2,1],"data":[0,1]},"Q":{"dtype":"f64","shape":[2,2],"data":[1,0,0,1]},"R":{"dtype":"f64","shape":[1,1],"data":[1]}}));
        assert!(!is_error(&ok), "{ok}");
        assert!(ms >= 0.0);
        let k = ok["result"]["K"]["data"][1].as_f64().unwrap();
        assert!((k - 3f64.sqrt()).abs() < 1e-12);
        let (err, _) = b.call("control_design_lqr", &json!({"A":{"dtype":"f64","shape":[2,2],"data":[0,1,0]}}));
        assert!(is_error(&err));
        assert!(err["error"]["remediation"].is_array(), "{err}");
        let (unk, _) = b.call("nope", &json!({}));
        assert_eq!(unk["error"]["code"], "E.VALIDATION.UNKNOWN_TOOL");
    }

    #[test]
    fn compaction_downsamples_long_arrays() {
        let b = Bridge::new();
        let (env, _) = b.call("control_lti_impulse", &json!({"system":{"kind":"tf","num":[1],"den":[1,1],"ts":0},"time":{"mode":"uniform","t_final":10,"dt":0.01,"unit":"s"}}));
        assert!(!is_error(&env), "{env}");
        let c = compact_for_model(&env, 50);
        assert_eq!(c["result"]["y"]["value"]["data"].as_array().unwrap().len(), 50);
        assert!(c["result"]["y"]["value"]["_downsampled"].is_object());
        assert_eq!(env["result"]["y"]["value"]["data"].as_array().unwrap().len(), 1001);
    }

    #[test]
    fn k6_systems_are_never_downsampled_and_views_are_flagged() {
        let b = Bridge::new();
        // a 12-state series result: A has 144 entries > 120, but it is a handle for the next call
        let g = json!({"kind":"ss","A":{"dtype":"f64","shape":[6,6],"data":(0..36).map(|i| if i % 7 == 0 { -1.0 } else if i % 6 == 0 && i > 0 { 0.5 } else { 0.0 }).collect::<Vec<f64>>()},
            "B":{"dtype":"f64","shape":[6,1],"data":[1,0,0,0,0,1]},"C":{"dtype":"f64","shape":[1,6],"data":[1,0,0,0,0,1]},"D":{"dtype":"f64","shape":[1,1],"data":[0]},"ts":0});
        let (env, _) = b.call("control_lti_series", &json!({"sys1": g, "sys2": g}));
        assert!(!is_error(&env), "{env}");
        assert_eq!(env["result"]["system"]["A"]["data"].as_array().unwrap().len(), 144);
        let c = compact_for_model(&env, 120);
        assert_eq!(c["result"]["system"], env["result"]["system"], "LtiSystem must reach the model intact");
        assert!(c["receipt"].get("result_view").is_none());
        // a long response array is a view: flagged in the short receipt
        let (env, _) = b.call("control_lti_impulse", &json!({"system":{"kind":"tf","num":[1],"den":[1,1],"ts":0},"time":{"mode":"uniform","t_final":10,"dt":0.01,"unit":"s"}}));
        let c = compact_for_model(&env, 50);
        assert!(c["receipt"]["result_view"]["downsampled_arrays"].as_u64().unwrap() >= 1);
    }

    #[test]
    fn e13_ctrb_obsv_on_xg02_lists_unreliable_fields() {
        // EngDesign XG_02 7th-order plant: Krylov rank (4) disagrees with PBH → unverified, and the
        // rank / full_rank / minimal fields are named as unusable in the short receipt.
        let a: Vec<f64> = vec![-3360.27884342382, 24650.4407238876, -24650.4407238876, 24650.4407238876, -24650.4407238876, 24650.4407238876, -6162.6101809719, -3270.26403683917, 10278.7248098086, -7476.39347226054, 7476.39347226054, -7476.39347226054, 7476.39347226054, -1869.09836806513, -2657.10970968037, 10628.4388387215, -13430.7701762696, 16233.1015138177, -16233.1015138177, 16233.1015138177, -4058.27537845441, -3954.03177459846, 15816.1270983939, -15816.1270983939, 13013.7957608458, -10211.4644232977, 10211.4644232977, -2552.86610582443, -2325.45756017668, 9301.83024070671, -9301.83024070671, 9301.83024070671, -12104.1615782548, 14906.4929158029, -3726.62322895072, -1665.81075466004, 6663.24301864017, -6663.24301864017, 6663.24301864017, -6663.24301864017, 3860.9116810921, -264.645085886005, -1596.51916299641, 6386.07665198562, -6386.07665198562, 6386.07665198562, -6386.07665198562, 6386.07665198562, -4398.85050054448];
        let sys = json!({"kind":"ss","A":{"dtype":"f64","shape":[7,7],"data":a},"B":{"dtype":"f64","shape":[7,1],"data":[33.1501, 29.2147, 49.743, 55.4071, 43.2351, 22.8726, 24.9153]},
            "C":{"dtype":"f64","shape":[1,7],"data":[41.1585, -164.6342, 164.6342, -164.6342, 164.6342, -164.6342, 41.1585]},"D":{"dtype":"f64","shape":[1,1],"data":[0]},"ts":0});
        let (env, _) = b_call("control_analysis_ctrb_obsv", json!({"system": sys}));
        assert_eq!(env["receipt"]["evidence"]["claim"], "unverified");
        let short = compact_for_model(&env, 120);
        let u: Vec<&str> = short["receipt"]["unreliable_fields"].as_array().unwrap().iter().map(|x| x.as_str().unwrap()).collect();
        assert!(u.contains(&"/ctrb/rank") && u.contains(&"/minimal"), "{u:?}");
    }
    fn b_call(t: &str, a: Value) -> (Value, f64) {
        Bridge::new().call(t, &a)
    }

    #[test]
    fn k3_tool_descriptions_name_open_and_closed_loop() {
        let b = Bridge::new();
        let d = |t: &str| b.tool(t).unwrap().description.clone();
        let fb = d("control_lti_feedback").to_lowercase();
        assert!(fb.contains("closed_loop") && fb.contains("margin") && (fb.contains("do not") || fb.contains("don't") || fb.contains("not to margin")), "{fb}");
        assert!(d("control_lti_series").contains("open_loop"));
        assert!(d("control_analysis_loopsens").contains("gain_crossover") && d("control_analysis_loopsens").contains("Hz"));
        let m = b.tool("control_analysis_margin").unwrap().json_schema["properties"]["system"]["description"].as_str().unwrap().to_lowercase();
        assert!(m.contains("closed-loop") && m.contains("do not"), "{m}");
        // K-6: every LtiSystem parameter tells the model to paste result.system verbatim
        let bode = &b.tool("control_lti_bode").unwrap().json_schema["properties"]["system"]["description"];
        assert!(bode.as_str().unwrap().contains("result.system"));
    }

    #[test]
    fn ungrounded_sample_time_is_rejected() {
        let b = Bridge::new();
        let t = b.tool("control_lti_c2d").unwrap();
        assert_eq!(t.user_fields, vec!["ts".to_string()]);
        assert!(t.json_schema["required"].as_array().unwrap().contains(&json!(USER_QUOTE)));
        assert!(t.description.contains("must not be assumed"));
        let sys = json!({"kind":"tf","num":[1],"den":[1,1],"ts":0});
        let q = "G(s)=1/(s+1)，用 ZOH 离散化";
        // invented ts, no quote
        let (e, _) = b.call_grounded("control_lti_c2d", &json!({"system": sys, "ts": 0.1}), Some(q));
        assert_eq!(e["error"]["code"], "E.VALIDATION.UNGROUNDED_INPUT", "{e}");
        assert_eq!(e["error"]["remediation"][0]["kind"], "ask_user");
        // quote not in the user's text
        let (e, _) = b.call_grounded("control_lti_c2d", &json!({"system": sys, "ts": 0.1, "_user_quote": {"ts": "T = 0.1 s"}}), Some(q));
        assert_eq!(e["error"]["code"], "E.VALIDATION.UNGROUNDED_INPUT");
        // quote present but a different number
        let q2 = "G(s)=1/(s+1)，采样周期 T = 0.5 s，用 ZOH 离散化";
        let (e, _) = b.call_grounded("control_lti_c2d", &json!({"system": sys, "ts": 0.1, "_user_quote": {"ts": "采样周期 T = 0.5 s"}}), Some(q2));
        assert_eq!(e["error"]["code"], "E.VALIDATION.UNGROUNDED_INPUT");
        // grounded (also with ms and extra spacing/LaTeX)
        let (ok, _) = b.call_grounded("control_lti_c2d", &json!({"system": sys, "ts": 0.5, "_user_quote": {"ts": "采样周期 T = 0.5 s"}}), Some(q2));
        assert!(!is_error(&ok), "{ok}");
        let (ok, _) = b.call_grounded("control_lti_c2d", &json!({"system": sys, "ts": 0.02, "_user_quote": {"ts": "T=20ms"}}), Some("请按 T = 20 ms 离散化 1/(s+1)"));
        assert!(!is_error(&ok), "{ok}");
        // without user text (direct UI call) the quote is just stripped
        let (ok, _) = b.call("control_lti_c2d", &json!({"system": sys, "ts": 0.1, "_user_quote": {"ts": "x"}}));
        assert!(!is_error(&ok), "{ok}");
    }

    #[test]
    fn f5_si_prefixes_and_array_element_quotes() {
        let b = Bridge::new();
        // AV_03: the prompt writes 3.5kHz / 48kHz; the value is in Hz.
        let av03 = "The input signal is sampled at 48kHz. The useful frequency bandwidth of the original signal is between 0 and 3.5kHz.";
        let butter = json!({"order": 4, "type": "low", "domain": "digital", "cutoff_hz": 3500, "sample_rate_hz": 48000, "_user_quote": {"cutoff_hz": "3.5kHz", "sample_rate_hz": "48kHz"}});
        let (ok, _) = b.call_grounded("signal_design_butter", &butter, Some(av03));
        assert_ne!(ok["error"]["code"], "E.VALIDATION.UNGROUNDED_INPUT", "{ok}");
        let (e, _) = b.call_grounded("signal_design_butter", &json!({"order": 4, "type": "low", "domain": "digital", "cutoff_hz": 3500, "sample_rate_hz": 48000, "_user_quote": {"cutoff_hz": "3.5kHz", "sample_rate_hz": "48kHz"}}), Some("a 10 kHz clock and nothing else"));
        assert_eq!(e["error"]["code"], "E.VALIDATION.UNGROUNDED_INPUT", "{e}");
        // AV_02-style: 115Hz and 125Hz appear separately; a comma-joined quote is accepted per element.
        let av02 = "The sensor signal is being sampled at a rate of 2000Hz. Attenuation less than 3dB at 115Hz. Attenuation less than 3dB at 125Hz. The resonant frequency is 120Hz.";
        let (ok, _) = b.call_grounded("signal_design_butter", &json!({"order": 2, "type": "bandstop", "domain": "digital", "cutoff_hz": [115, 125], "sample_rate_hz": 2000, "_user_quote": {"cutoff_hz": "115Hz, 125Hz", "sample_rate_hz": "2000Hz"}}), Some(av02));
        assert_ne!(ok["error"]["code"], "E.VALIDATION.UNGROUNDED_INPUT", "{ok}");
        let (ok, _) = b.call_grounded("signal_design_butter", &json!({"order": 2, "type": "bandstop", "domain": "digital", "cutoff_hz": [115, 125], "sample_rate_hz": 2000, "_user_quote": {"cutoff_hz": ["115Hz", "125Hz"], "sample_rate_hz": "2000Hz"}}), Some(av02));
        assert_ne!(ok["error"]["code"], "E.VALIDATION.UNGROUNDED_INPUT", "{ok}");

        // A: "85 Hz" satisfies wc_rad_s = 534.07 (2π, within decimal rounding)
        let xg02 = "The gain crossover should be 85 Hz.";
        let (ok, _) = b.call_grounded("control_design_pidtune", &json!({"plant": {"kind": "tf", "num": [1.0], "den": [1.0, 1.0], "ts": 0.0}, "type": "PI", "wc_rad_s": 534.07, "_user_quote": {"wc_rad_s": "85 Hz"}}), Some(xg02));
        assert_ne!(ok["error"]["code"], "E.VALIDATION.UNGROUNDED_INPUT", "{ok}");
        // unitless "85" must not convert
        let (e, _) = b.call_grounded("control_design_pidtune", &json!({"plant": {"kind": "tf", "num": [1.0], "den": [1.0, 1.0], "ts": 0.0}, "type": "PI", "wc_rad_s": 534.07, "_user_quote": {"wc_rad_s": "85"}}), Some(xg02));
        assert_eq!(e["error"]["code"], "E.VALIDATION.UNGROUNDED_INPUT", "{e}");

        // B: AV_03 quote "3500" is not in the prompt; patch to "3.5kHz"
        let av03 = "The input signal is sampled at 48kHz. The useful frequency bandwidth of the original signal is between 0 and 3.5kHz.";
        let (e, _) = b.call_grounded("signal_design_butter", &json!({"order": 4, "type": "low", "domain": "digital", "cutoff_hz": 3500, "sample_rate_hz": 48000, "_user_quote": {"cutoff_hz": "3500", "sample_rate_hz": "48kHz"}}), Some(av03));
        assert_eq!(e["error"]["code"], "E.VALIDATION.UNGROUNDED_INPUT", "{e}");
        let rem = e["error"]["remediation"].as_array().cloned().unwrap_or_default();
        let patch = rem.iter().find(|r| r["id"] == "replace_quote_with_source_span").expect("missing quote patch");
        assert_eq!(patch["requires_user_confirmation"], false, "{patch}");
        assert_eq!(patch["patch"][0]["path"], "/_user_quote/cutoff_hz");
        assert_eq!(patch["patch"][0]["value"], "3.5kHz", "{patch}");

        // B: XG_02 quote "534.07" is not in the prompt; patch to "85 Hz"
        let (e, _) = b.call_grounded("control_design_pidtune", &json!({"plant": {"kind": "tf", "num": [1.0], "den": [1.0, 1.0], "ts": 0.0}, "type": "PI", "wc_rad_s": 534.07, "_user_quote": {"wc_rad_s": "534.07"}}), Some(xg02));
        assert_eq!(e["error"]["code"], "E.VALIDATION.UNGROUNDED_INPUT", "{e}");
        let rem = e["error"]["remediation"].as_array().cloned().unwrap_or_default();
        let patch = rem.iter().find(|r| r["id"] == "replace_quote_with_source_span").expect("missing wc patch");
        assert_eq!(patch["patch"][0]["path"], "/_user_quote/wc_rad_s");
        assert_eq!(patch["patch"][0]["value"], "85 Hz", "{patch}");

        // "between 0 and 3.5kHz" must not patch a computed Nyquist-normalized cutoff to "0".
        let (e, _) = b.call_grounded("signal_design_butter", &json!({"order": 4, "type": "low", "domain": "digital", "cutoff_hz": 3500, "sample_rate_hz": 48000, "cutoff_normalized": 0.14583333333333334, "_user_quote": {"cutoff_hz": "3.5kHz", "sample_rate_hz": "48kHz", "cutoff_normalized": "0.14583333333333334"}}), Some(av03));
        assert_eq!(e["error"]["code"], "E.VALIDATION.UNGROUNDED_INPUT", "{e}");
        assert_eq!(e["error"]["details"]["field"], "cutoff_normalized", "{e}");
        let rem = e["error"]["remediation"].as_array().cloned().unwrap_or_default();
        assert!(rem.iter().all(|r| r["id"] != "replace_quote_with_source_span" || r["patch"][0]["value"] != "0"), "{rem:?}");
    }
}
