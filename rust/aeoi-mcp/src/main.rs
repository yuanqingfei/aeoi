//! aeoi-mcp: minimal MCP server (stdio, newline-delimited JSON-RPC 2.0) exposing AEOI operators as MCP tools.
//!
//! Usage: aeoi-mcp [--data-root DIR] [--namespace PREFIX]
//!   --data-root DIR    enable file:// MatrixRef inputs under DIR (canonicalized; symlink escapes rejected)
//!   --namespace PREFIX only expose operators whose id starts with PREFIX (e.g. "control.lti")
//!
//! Implemented: initialize (with §8.6 capability negotiation), notifications/*, ping, tools/list,
//! tools/call, resources/list, resources/read.
//! tools/call returns the AEOI envelope as structuredContent, plus the same JSON as a text block (for clients
//! that ignore structuredContent). isError = (envelope.status == "error").
use aeoi_core::{schema, HostCtx};
use serde_json::{json, Value};
use std::io::{BufRead, Write};

mod cutoff;

const SUPPORTED: [&str; 3] = ["2025-06-18", "2025-03-26", "2024-11-05"];

struct Server {
    reg: Vec<Box<dyn aeoi_core::operator::DynOperator>>,
    host: HostCtx,
}

fn rpc_err(id: &Value, code: i64, msg: &str) -> Value {
    json!({"jsonrpc": "2.0", "id": id, "error": {"code": code, "message": msg}})
}
fn ok(id: &Value, result: Value) -> Value {
    json!({"jsonrpc": "2.0", "id": id, "result": result})
}

const VERIFY_TOOL: &str = "aeoi_verify";

impl Server {
    fn tool_name(o: &dyn aeoi_core::operator::DynOperator) -> String {
        o.meta().manifest["mcp"]["tool_name"].as_str().map(String::from).unwrap_or_else(|| o.meta().id.replace('.', "_"))
    }

    fn tools_list(&self) -> Value {
        let tools: Vec<Value> = self
            .reg
            .iter()
            .map(|o| {
                let m = o.meta();
                let ann = m.manifest["mcp"]["annotations"].clone();
                json!({
                    "name": Self::tool_name(o.as_ref()),
                    "title": m.manifest["title"],
                    "description": format!("{}\n[AEOI {} v{} · tolerance {} · grade {} · determinism {}]",
                        m.manifest["description"].as_str().unwrap_or(""), m.id, m.version, m.tolerance_class,
                        m.manifest["accuracy_grade"]["current"].as_str().unwrap_or("?"), m.determinism),
                    "inputSchema": m.input_schema,
                    "outputSchema": schema::envelope_with_result(&m.output_schema),
                    "annotations": if ann.is_null() { json!({"readOnlyHint": true, "idempotentHint": true, "openWorldHint": false}) } else { ann },
                    "_meta": {"aeoi/id": m.id, "aeoi/version": m.version, "aeoi/spec": aeoi_core::SPEC,
                              "aeoi/grade": m.manifest["accuracy_grade"]["current"],
                              "aeoi/manifest": format!("aeoi://operators/{}/{}/manifest", m.id, m.version)},
                })
            })
            .collect();
        let mut tools = tools;
        tools.push(Self::verify_tool());
        tools.push(json!({
            "name":"aeoi_compose","title":"Run a checked AEOI composition",
            "description":"按顺序运行最多 16 步。bindings 从先前步骤（source 从 0 起）的 result 指针 from 填入 arguments 中值为 null 的 to 指针。默认阻止不可依赖字段。检查 effective_claim 和每步警告。",
            "inputSchema":aeoi_ops::composition::schema(),
            "outputSchema":aeoi_ops::composition::result_schema(),
            "annotations":{"readOnlyHint":true,"idempotentHint":true,"openWorldHint":false},
            "_meta":{"aeoi/spec":aeoi_core::SPEC,"aeoi/kind":"composition"}
        }));
        json!({"tools": tools})
    }

    /// spec 4.3 R-5: replay a request and compare with a claimed envelope / receipt.
    fn verify_tool() -> Value {
        json!({
            "name": VERIFY_TOOL,
            "title": "Verify an AEOI result receipt",
            "description": "重新运行一次 AEOI 算子调用，并与给出的信封（或其中的 receipt）比较：请求指纹必须一致；结果指纹一致为 bitwise_match，否则按算子容差类逐字段比较（tolerance_match / mismatch）；信封中的 result 与收据 output_hash 不符时为 result_tampered。错误信封比较错误码（error_reproduced / status_mismatch）。",
            "inputSchema": {"type": "object", "additionalProperties": false, "required": ["operator", "arguments", "envelope"],
                "properties": {"operator": {"type": "string", "description": "算子 id（如 control.design.lqr）或 MCP 工具名"},
                               "arguments": {"type": "object", "description": "原调用的 arguments（与产生该收据时相同）"},
                               "envelope": {"type": "object", "description": "被验证的 AEOI 信封（含 receipt 与 result），或单独的 receipt 对象"}}},
            "outputSchema": {"type": "object", "required": ["verdict", "operator"],
                "properties": {"verdict": {"enum": ["bitwise_match", "tolerance_match", "mismatch", "request_mismatch", "result_tampered", "error_reproduced", "status_mismatch", "method_unavailable"]},
                               "operator": {"type": "object"}, "max_rel_diff": {"type": "number"}, "note": {"type": "string"}}},
            "annotations": {"readOnlyHint": true, "idempotentHint": true, "openWorldHint": false},
            "_meta": {"aeoi/spec": aeoi_core::SPEC, "aeoi/kind": "verifier"},
        })
    }

    fn tools_call(&self, id: &Value, params: &Value) -> Value {
        let name = params["name"].as_str().unwrap_or("");
        if name == "aeoi_compose" {
            let v = aeoi_ops::composition::run(&self.reg, &self.host, &params["arguments"]);
            return ok(id, json!({"content":[{"type":"text","text":v.to_string()}],
                "structuredContent":v,"isError":v["status"]=="error"}));
        }
        if name == VERIFY_TOOL {
            let a = &params["arguments"];
            let target = a["operator"].as_str().unwrap_or("");
            let Some(op) = self.reg.iter().find(|o| Self::tool_name(o.as_ref()) == target || o.meta().id == target) else {
                return ok(id, json!({"content": [{"type": "text", "text": format!("unknown operator: {target}")}], "isError": true}));
            };
            let v = aeoi_core::receipt::verify(op.as_ref(), &a["arguments"], &a["envelope"], &self.host);
            let good = matches!(v["verdict"].as_str(), Some("bitwise_match" | "tolerance_match" | "error_reproduced"));
            return ok(id, json!({
                "content": [{"type": "text", "text": format!("AEOI verify {} → {}", op.meta().id, v["verdict"].as_str().unwrap_or("?"))},
                            {"type": "text", "text": serde_json::to_string(&v).unwrap()}],
                "structuredContent": v, "isError": !good,
            }));
        }
        let Some(op) = self.reg.iter().find(|o| Self::tool_name(o.as_ref()) == name || o.meta().id == name) else {
            return rpc_err(id, -32602, &format!("Unknown tool: {name}"));
        };
        let args = if params["arguments"].is_null() { json!({}) } else { params["arguments"].clone() };
        let env = op.call(&args, &self.host);
        let is_error = env["status"] == "error";
        let summary = if is_error {
            format!("AEOI {} → error {}: {}", op.meta().id, env["error"]["code"].as_str().unwrap_or(""), env["error"]["message"].as_str().unwrap_or(""))
        } else {
            let w: Vec<&str> = env["warnings"].as_array().map(|a| a.iter().filter_map(|x| x["code"].as_str()).collect()).unwrap_or_default();
            format!("AEOI {} → {} (grade {}, warnings: {})", op.meta().id, env["status"].as_str().unwrap_or(""),
                env["trust"]["accuracy_grade"].as_str().unwrap_or("-"), if w.is_empty() { "none".into() } else { w.join(", ") })
        };
        let summary = match env["trust"]["condition"]["stability"]["proved"].as_bool() {
            Some(proved) => {
                let id = op.meta().id.as_str();
                let in_result = !env["result"]["stable"].is_null();
                let (name, flag) = if in_result { ("/stable", &env["result"]["stable"]) }
                                   else { ("asymptotically_stable", &env["trust"]["checks"]["asymptotically_stable"]) };
                if proved {
                    format!("Strict stability proved: {name} = {flag}. Check boundary warnings separately. {summary}")
                } else if in_result {
                    format!("Unproved /stable: do not rely on the rounded flag. {summary}")
                } else {
                    let also = match id {
                        "control.lti.step" => " or steady-state metrics",
                        "control.analysis.ctrb_obsv" => " or /gramians",
                        _ => "",
                    };
                    format!("Unproved stability. Do not rely on the rounded check{also}. {summary}")
                }
            }
            None => summary,
        };
        let rank = if is_error { &env["error"]["details"]["rank_assessment"] }
                   else { &env["trust"]["error_estimate"]["rank_assessment"] };
        let summary = match rank["verdict"].as_str() {
            Some("inconclusive") => format!("Stored matrix rank: inconclusive. Numerical rank alone is not proof. {summary}"),
            Some(v) => format!("Stored matrix rank: {v} (exact {} of {}). This does not certify a solution or override numerical guards. {summary}",
                               rank["exact_rank"], rank["max_rank"]),
            None => summary,
        };
        let fallback = if is_error { &env["error"]["details"]["fallback"] } else { &env["trust"]["derived"]["fallback"] };
        let summary = match fallback["status"].as_str() {
            Some("used") => format!("Exact fallback used: {} stopped at {}, so the result was solved exactly from the stored binary64 data and rounded once. The problem remains ill-conditioned with respect to input errors. {summary}",
                                    fallback["original_method"].as_str().unwrap_or("?"), fallback["trigger"].as_str().unwrap_or("?")),
            Some(s) => format!("Exact fallback {}: {}. No solution returned. {summary}", s.replace('_', " "), fallback["reason"].as_str().unwrap_or("?")),
            None => summary,
        };
        let assessment = &env["trust"]["error_estimate"]["accuracy_assessment"];
        let cutoff = cutoff::evidence(&env, &args);
        let field = assessment["field"].as_str().unwrap_or("/X");
        let summary = match assessment["verdict"].as_str() {
            Some(verdict) if assessment["reference_problem"] == "original_minimum_norm" => {
                let basis = if verdict == "inconclusive" {
                    format!("Request independent verification ({}).", assessment["reason"])
                } else {
                    format!("Exact comparison with target {}, relative matrix 1-norm error {} (rounded).",
                            assessment["target_relative_error"], assessment["relative_error_rounded"])
                };
                format!("Accuracy of {field}: {verdict}. Original untruncated minimum-norm problem only. {basis} Check truncated residual, minimum norm and rank guards separately. {summary}")
            }
            Some(verdict) if assessment["scope"] == "values_only" => {
                let basis = if verdict == "inconclusive" {
                    format!("Request independent verification ({}).", assessment["reason"])
                } else {
                    "Exact polynomial certificate takes precedence over estimates for this target.".into()
                };
                let guard = if field == "/roots" {
                    "Root values only. Keep cluster warnings and inclusion radii. Cluster size does not establish exact multiplicity."
                } else if field == "/poles" {
                    "Pole values only. This does not certify /stable, zeros, DC gain or damping. A pole near the stability boundary can meet a relative target with the wrong sign of its margin."
                } else {
                    "Values only. Keep vector, subspace and rank checks separate."
                };
                format!("Accuracy of {field}: {verdict}. Per-value relative target {} including multiplicities. {basis} {guard} {summary}", assessment["target_relative_error"])
            }
            Some("inconclusive") => format!("Accuracy of {field}: inconclusive ({}). Request independent verification. A first-order estimate cannot establish failure. {summary}", assessment["reason"]),
            Some(verdict) if assessment["verification"] == "exact_residual_bounds" => format!(
                "Accuracy of {field}: {verdict}. Exact residual bounds certify the comparison with target {}. Displayed endpoints are rounded, not the actual error. Keep all other reliability guards. {summary}",
                assessment["target_relative_error"]),
            Some(verdict @ ("satisfied" | "violated")) => format!(
                "Accuracy of {field}: {verdict}. Exact rational check for binary64 inputs: relative matrix 1-norm error {} (rounded), target {}. For this target the exact check takes precedence over the first-order estimate. Keep all other reliability guards. {summary}",
                assessment["relative_error_rounded"], assessment["target_relative_error"]),
            _ => summary,
        };
        let summary = match &cutoff {
            Some(detail) => format!("{summary} {}", cutoff::summary(detail)),
            None => summary,
        };
        let mut result = json!({
            "content": [{"type": "text", "text": summary}, {"type": "text", "text": serde_json::to_string(&env).unwrap()}],
            "structuredContent": env,
            "isError": is_error,
        });
        if let Some(detail) = cutoff {
            result["_meta"] = json!({"aeoi/cutoff_review":detail});
        }
        ok(id, result)
    }

    fn resources_list(&self) -> Value {
        let mut r: Vec<Value> = vec![json!({"uri": "aeoi://operators", "name": "operators", "title": "AEOI operator catalog", "mimeType": "application/json"})];
        r.extend(self
            .reg
            .iter()
            .map(|o| json!({"uri": format!("aeoi://operators/{}/{}/manifest", o.meta().id, o.meta().version), "name": o.meta().id,
                            "title": format!("AEOI manifest: {}", o.meta().id), "mimeType": "application/json"}))
            .collect::<Vec<Value>>());
        for s in ["common", "envelope", "error", "manifest"] {
            r.push(json!({"uri": format!("aeoi://schemas/{s}/0.3"), "name": format!("{s}.schema.json"), "mimeType": "application/schema+json"}));
        }
        r.push(json!({"uri": "aeoi://capabilities", "name": "capabilities", "title": "AEOI capability declaration", "mimeType": "application/json"}));
        for s in ["composition", "composition-result"] {
            r.push(json!({"uri":format!("aeoi://schemas/{s}/1"),"name":format!("{s}.schema.json"),"mimeType":"application/schema+json"}));
        }
        json!({"resources": r})
    }

    fn resources_read(&self, id: &Value, params: &Value) -> Value {
        let uri = params["uri"].as_str().unwrap_or("");
        let body = if uri == "aeoi://operators" {
            Some(json!({"spec": aeoi_core::SPEC, "operators": self.reg.iter().map(|o| json!({"id": o.meta().id, "version": o.meta().version,
                "tool_name": Self::tool_name(o.as_ref()), "manifest": format!("aeoi://operators/{}/{}/manifest", o.meta().id, o.meta().version)})).collect::<Vec<_>>()}))
        } else if let Some(rest) = uri.strip_prefix("aeoi://operators/") {
            let parts: Vec<&str> = rest.split('/').collect();
            match parts.as_slice() {
                [id, ver, "manifest"] => self.reg.iter().find(|o| o.meta().id == *id && o.meta().version == *ver).map(|o| o.meta().manifest_resolved()),
                _ => None,
            }
        } else if uri == "aeoi://capabilities" {
            Some(aeoi_core::capabilities::declaration()) // NG-9: the declaration, without the session's negotiated set
        } else if uri == "aeoi://schemas/composition/1" {
            Some(aeoi_ops::composition::schema())
        } else if uri == "aeoi://schemas/composition-result/1" {
            Some(aeoi_ops::composition::result_schema())
        } else if let Some(rest) = uri.strip_prefix("aeoi://schemas/") {
            let name = rest.split('/').next().unwrap_or("");
            if ["common", "envelope", "error", "manifest"].contains(&name) { Some(schema::doc(name).clone()) } else { None }
        } else {
            None
        };
        match body {
            Some(b) => ok(id, json!({"contents": [{"uri": uri, "mimeType": "application/json", "text": serde_json::to_string_pretty(&b).unwrap()}]})),
            None => rpc_err(id, -32002, &format!("Resource not found: {uri}")),
        }
    }

    fn handle(&self, msg: &Value) -> Option<Value> {
        let id = msg.get("id").cloned();
        let method = msg["method"].as_str().unwrap_or("");
        let Some(id) = id else { return None }; // notification: no response
        let p = &msg["params"];
        Some(match method {
            "initialize" => {
                let req = p["protocolVersion"].as_str().unwrap_or("");
                let v = if SUPPORTED.contains(&req) { req } else { SUPPORTED[0] };
                // §8.6 NG-1/NG-3: the client declares under capabilities.experimental.aeoi and we
                // answer with our declaration plus the negotiated set. Absent declaration = baseline.
                let aeoi_caps = aeoi_core::capabilities::negotiate(&p["capabilities"]["experimental"]["aeoi"]);
                ok(&id, json!({
                    "protocolVersion": v,
                    "capabilities": {"tools": {"listChanged": false}, "resources": {"listChanged": false, "subscribe": false},
                                     "experimental": {"aeoi": aeoi_caps}},
                    "serverInfo": {"name": "aeoi-mcp", "title": "AEOI engineering operators", "version": env!("CARGO_PKG_VERSION")},
                    "instructions": "Tools return AEOI envelopes (spec aeoi/0.4) in structuredContent. Matrices are row-major. \
                                     On status=error, read error.remediation (RFC 6902 patches) before retrying; \
                                     check trust.accuracy_grade and warnings before relying on a result.",
                }))
            }
            "ping" => ok(&id, json!({})),
            "tools/list" => ok(&id, self.tools_list()),
            "tools/call" => self.tools_call(&id, p),
            "resources/list" => ok(&id, self.resources_list()),
            "resources/read" => self.resources_read(&id, p),
            _ => rpc_err(&id, -32601, &format!("Method not found: {method}")),
        })
    }
}

fn main() {
    let mut host = HostCtx::default();
    let mut ns: Option<String> = None;
    let a: Vec<String> = std::env::args().collect();
    let mut i = 1;
    while i < a.len() {
        match a[i].as_str() {
            "--data-root" => { host.data_root = Some(std::path::PathBuf::from(&a[i + 1])); i += 1; }
            "--namespace" => { ns = Some(a[i + 1].clone()); i += 1; }
            "-h" | "--help" => { eprintln!("usage: aeoi-mcp [--data-root DIR] [--namespace PREFIX]"); return; }
            x => { eprintln!("unknown argument {x}"); std::process::exit(2); }
        }
        i += 1;
    }
    let mut reg = aeoi_ops::registry();
    if let Some(n) = &ns {
        reg.retain(|o| o.meta().id.starts_with(n.as_str()));
    }
    let server = Server { reg, host };
    let stdin = std::io::stdin();
    let mut out = std::io::stdout().lock();
    for line in stdin.lock().lines() {
        let Ok(line) = line else { break };
        if line.trim().is_empty() {
            continue;
        }
        let resp = match serde_json::from_str::<Value>(&line) {
            Ok(Value::Array(batch)) => {
                let r: Vec<Value> = batch.iter().filter_map(|m| server.handle(m)).collect();
                if r.is_empty() { None } else { Some(Value::Array(r)) }
            }
            Ok(m) => server.handle(&m),
            Err(e) => Some(rpc_err(&Value::Null, -32700, &format!("Parse error: {e}"))),
        };
        if let Some(r) = resp {
            writeln!(out, "{}", serde_json::to_string(&r).unwrap()).unwrap();
            out.flush().unwrap();
        }
    }
}
