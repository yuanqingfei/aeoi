//! AEOI in the browser: the 12 control operators and the LLM tool bridge, exported through
//! wasm-bindgen with a JSON-string API (the JS side owns `fetch`, the agent loop and the UI).
//!
//! Everything a tool call goes through is the native code path: `aeoi_bridge::tools::Bridge::
//! call_grounded` → F-5 grounding check → `DynOperator::call` (schema validation, validate,
//! execute, envelope). Only the transport differs from `aeoi-web`.
use aeoi_bridge::llm::{self, ChatResponse, Msg};
use aeoi_bridge::select;
use aeoi_bridge::tools::{compact_for_model, is_error, Bridge};
use serde_json::{json, Value};
use wasm_bindgen::prelude::*;

thread_local! {
    static BRIDGE: Bridge = Bridge::new();
}

fn parse(s: &str, what: &str) -> Result<Value, JsError> {
    serde_json::from_str(s).map_err(|e| JsError::new(&format!("{what}: invalid JSON: {e}")))
}

fn history(s: &str) -> Result<Vec<Msg>, JsError> {
    serde_json::from_str(s).map_err(|e| JsError::new(&format!("history: {e}")))
}

/// `{spec, version, platform, tools: n}`.
#[wasm_bindgen]
pub fn info() -> String {
    BRIDGE.with(|b| json!({"spec": aeoi_core::SPEC, "version": env!("CARGO_PKG_VERSION"), "platform": aeoi_core::operator::platform(), "tools": b.tools.len()}).to_string())
}

#[wasm_bindgen]
pub fn system_prompt(lang: Option<String>) -> String {
    aeoi_bridge::system_prompt_for(aeoi_bridge::ui_lang(lang.as_deref())).to_string()
}

/// Tool declarations, same shape as `aeoi-web`'s `GET /api/tools`.
#[wasm_bindgen]
pub fn tools() -> String {
    BRIDGE.with(|b| {
        Value::Array(
            b.tools
                .iter()
                .map(|t| json!({"name": t.name, "operator_id": t.operator_id, "description": t.description, "title": t.title, "json_schema": t.json_schema, "gemini_schema": t.gemini_schema, "lossy_mappings": t.losses.iter().map(|l| json!({"path": l.path, "what": l.what})).collect::<Vec<_>>()}))
                .collect(),
        )
        .to_string()
    })
}

/// Provider request body for `history` (neutral messages: `{role:"user",text}`,
/// `{role:"assistant",text,calls,raw}`, `{role:"tool",call_id,name,response}`).
/// `provider` = `gemini` or any OpenAI-compatible name.
/// `selection_json` (optional, from `select_tools`): declare only those tool groups plus `aeoi_load_tools`.
#[wasm_bindgen]
pub fn build_request(provider: &str, model: &str, history_json: &str, selection_json: Option<String>, lang: Option<String>) -> Result<String, JsError> {
    let h = history(history_json)?;
    let sys = aeoi_bridge::system_prompt_for(aeoi_bridge::ui_lang(lang.as_deref()));
    let sel: select::Selection = match selection_json {
        Some(s) => serde_json::from_str(&s).map_err(|e| JsError::new(&format!("selection: {e}")))?,
        None => select::Selection::everything(),
    };
    Ok(BRIDGE.with(|b| {
        let tools = select::declared(&b.tools, &sel);
        if provider == "gemini" { llm::gemini_request_body(sys, &h, &tools) } else { llm::openai_request_body(model, sys, &h, &tools) }
    })
    .to_string())
}

/// Tool groups for `question` (+ the groups of tools already called in `history_json`):
/// `{selection: {groups, all}, count, total}`.
#[wasm_bindgen]
pub fn select_tools(question: &str, history_json: &str) -> Result<String, JsError> {
    let h = history(history_json)?;
    let called: Vec<String> = h.iter().flat_map(|m| if let Msg::Assistant { calls, .. } = m { calls.iter().map(|c| c.name.clone()).collect() } else { vec![] }).collect();
    Ok(BRIDGE.with(|b| {
        let sel = select::select(&b.tools, question, &called);
        let n = select::declared(&b.tools, &sel).iter().filter(|t| t.name != select::META_TOOL).count();
        json!({"selection": sel, "count": n, "total": b.tools.len()})
    })
    .to_string())
}

/// Apply an `aeoi_load_tools` call: `{selection, response (for the model), loaded, count, total}`.
#[wasm_bindgen]
pub fn load_tools(selection_json: &str, args_json: &str) -> Result<String, JsError> {
    let mut sel: select::Selection = serde_json::from_str(selection_json).map_err(|e| JsError::new(&format!("selection: {e}")))?;
    let args = parse(args_json, "args")?;
    Ok(BRIDGE.with(|b| {
        let r = select::load_tools(&b.tools, &mut sel, &args);
        let n = select::declared(&b.tools, &sel).iter().filter(|t| t.name != select::META_TOOL).count();
        json!({"selection": sel, "response": r, "loaded": r["loaded"], "count": n, "total": b.tools.len()})
    })
    .to_string())
}

/// Name of the meta tool (`aeoi_load_tools`).
#[wasm_bindgen]
pub fn meta_tool_name() -> String {
    select::META_TOOL.to_string()
}

/// Parse a provider response into the neutral `ChatResponse` JSON.
#[wasm_bindgen]
pub fn parse_response(provider: &str, body_json: &str) -> Result<String, JsError> {
    let v = parse(body_json, "response")?;
    let r: ChatResponse = if provider == "gemini" { llm::gemini_parse_response(&v) } else { llm::openai_parse_response(&v) }.map_err(|e| JsError::new(&e))?;
    Ok(serde_json::to_string(&r).unwrap())
}

/// Run one tool call through the bridge. With `history_json` the F-5 grounding check runs against
/// the user's own messages. Returns `{envelope, for_model, latency_ms, is_error, error_code, operator_id}`.
#[wasm_bindgen]
pub fn call_tool(name: &str, args_json: &str, history_json: Option<String>, max_array_for_model: Option<usize>) -> Result<String, JsError> {
    let args = parse(args_json, "args")?;
    let ut = match history_json {
        Some(h) => Some(llm::user_text(&history(&h)?)),
        None => None,
    };
    Ok(BRIDGE.with(|b| {
        let (env, ms) = b.call_grounded(name, &args, ut.as_deref());
        json!({
            "for_model": compact_for_model(&env, max_array_for_model.unwrap_or(120)),
            "latency_ms": ms,
            "is_error": is_error(&env),
            "error_code": env["error"]["code"],
            "operator_id": b.tool(name).map(|t| t.operator_id.clone()),
            "envelope": env,
        })
        .to_string()
    }))
}

/// Execute an AEOI composition with the same field guards as the native host.
#[wasm_bindgen]
pub fn compose(plan_json: &str) -> Result<String, JsError> {
    let plan = parse(plan_json, "composition")?;
    Ok(aeoi_ops::composition::run(&aeoi_ops::registry(), &aeoi_core::HostCtx::default(), &plan).to_string())
}

/// Raw operator call (operator id or tool name), no LLM layer: used by the wasm-vs-native parity run.
#[wasm_bindgen]
pub fn run_operator(id: &str, request_json: &str) -> Result<String, JsError> {
    let req = parse(request_json, "request")?;
    let reg = aeoi_ops::registry();
    let op = aeoi_ops::find(&reg, id).ok_or_else(|| JsError::new(&format!("unknown operator {id}")))?;
    Ok(op.call(&req, &aeoi_core::HostCtx::default()).to_string())
}

/// Bridge-level verify for a traced tool call (tool name, model args incl. `_user_quote`, envelope).
#[wasm_bindgen]
pub fn verify_tool_call(name: &str, args_json: &str, envelope_json: &str) -> Result<String, JsError> {
    let args = parse(args_json, "args")?;
    let env = parse(envelope_json, "envelope")?;
    Ok(BRIDGE.with(|b| b.verify(name, &args, &env)).to_string())
}

/// Replay-verify a receipt in the browser (spec 4.3): re-runs `request_json` on operator `id` and compares with
/// `envelope_json` (an envelope with `receipt`, or a bare receipt). A native-produced envelope typically yields
/// `bitwise_match` or `tolerance_match` (platform wasm32-unknown vs x86_64-linux).
#[wasm_bindgen]
pub fn verify(id: &str, request_json: &str, envelope_json: &str) -> Result<String, JsError> {
    let req = parse(request_json, "request")?;
    let claimed = parse(envelope_json, "envelope")?;
    let reg = aeoi_ops::registry();
    let op = aeoi_ops::find(&reg, id).ok_or_else(|| JsError::new(&format!("unknown operator {id}")))?;
    Ok(aeoi_core::receipt::verify(op, &req, &claimed, &aeoi_core::HostCtx::default()).to_string())
}

#[wasm_bindgen]
pub fn nudge_text(why: &str, lang: Option<String>) -> String {
    llm::nudge_text_for(why, aeoi_bridge::ui_lang(lang.as_deref()))
}

/// The `mock:demo` script (array of neutral `ChatResponse`).
#[wasm_bindgen]
pub fn demo_script(lang: Option<String>) -> String {
    serde_json::to_string(&llm::demo_script_for(aeoi_bridge::ui_lang(lang.as_deref()))).unwrap()
}
