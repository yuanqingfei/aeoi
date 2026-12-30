//! Capability negotiation (spec §8.6, NG-1 … NG-9).
//!
//! The server declares what it supports; the client declares what it understands; `negotiate`
//! returns the declaration plus the `negotiated` intersection that is in force for one session.
//! Negotiation never changes a computed result (NG-5): it only states which optional request
//! fields a client may send and which encoding the server may choose on its own.

use serde_json::{json, Value};

/// Optional request-side features this implementation accepts (NG-2).
pub const REQUEST_FEATURES: [&str; 5] = ["method_policy", "output_encoding_b64", "sparse", "units", "target_relative_error"];

/// Optional envelope sections this implementation can emit (NG-2).
pub const ENVELOPE_FEATURES: [&str; 5] = ["method_selection", "composition", "units", "guards", "accuracy_assessment"];

/// Wire protocol identifiers this implementation understands, most preferred first (NG-2).
pub const SPEC_IDS: [&str; 1] = [crate::SPEC];

/// The server's full declaration, without `negotiated` (NG-9: this is what the resource mirrors).
pub fn declaration() -> Value {
    json!({
        "spec": SPEC_IDS,
        "request": REQUEST_FEATURES,
        "envelope": ENVELOPE_FEATURES,
        "verifier": true,
    })
}

/// The baseline in force when the client declares nothing (NG-4): what every v0.4 client may
/// already rely on, so behaviour is unchanged for clients that never heard of this section.
fn baseline() -> Value {
    json!({
        "spec": crate::SPEC,
        "request": [],
        "envelope": [],
        "verifier": false,
    })
}

fn string_list(v: &Value, key: &str) -> Option<Vec<String>> {
    v.get(key)?.as_array().map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
}

/// Intersect `offered` with the client's list, keeping the server's declaration order (NG-3).
/// Unknown ids in the client list are ignored rather than rejected (NG-2).
fn intersect(offered: &[&str], client: &[String]) -> Vec<String> {
    offered.iter().filter(|f| client.iter().any(|c| c == *f)).map(|f| f.to_string()).collect()
}

/// Build the server reply for `initialize` from the client's `capabilities.experimental.aeoi`.
///
/// `client` is that object, or `Value::Null` when the client sent none. The result is the server
/// declaration with `negotiated` added. `initialize` never fails here: with no overlap in `spec`,
/// `negotiated.spec` is null and the client decides whether to go on (NG-8).
pub fn negotiate(client: &Value) -> Value {
    let mut out = declaration();
    let negotiated = if client.is_object() {
        // NG-3: pick the first identifier in the client's preference order that we also support.
        let spec = match string_list(client, "spec") {
            Some(list) => list.iter().find(|c| SPEC_IDS.contains(&c.as_str())).cloned().map(Value::from).unwrap_or(Value::Null),
            None => Value::from(crate::SPEC),
        };
        let req = string_list(client, "request").map(|c| intersect(&REQUEST_FEATURES, &c)).unwrap_or_default();
        let env = string_list(client, "envelope").map(|c| intersect(&ENVELOPE_FEATURES, &c)).unwrap_or_default();
        json!({
            "spec": spec,
            "request": req,
            "envelope": env,
            "verifier": client.get("verifier").and_then(Value::as_bool).unwrap_or(false),
        })
    } else {
        baseline() // NG-4
    };
    out["negotiated"] = negotiated;
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accuracy_is_opt_in() {
        let client = json!({"spec":[crate::SPEC], "request":["target_relative_error"],
                            "envelope":["accuracy_assessment"]});
        let r = negotiate(&client);
        assert_eq!(r["negotiated"]["request"], client["request"]);
        assert_eq!(r["negotiated"]["envelope"], client["envelope"]);
    }

    #[test]
    fn no_client_declaration_is_the_baseline() {
        let r = negotiate(&Value::Null);
        assert_eq!(r["negotiated"], baseline(), "NG-4");
        assert_eq!(r["spec"], json!(SPEC_IDS), "the declaration is still complete");
    }

    #[test]
    fn negotiated_is_the_intersection() {
        let client = json!({"spec": ["aeoi/0.5", crate::SPEC], "request": ["method_policy", "no_such_feature"],
                            "envelope": ["units"], "verifier": true});
        let r = negotiate(&client);
        assert_eq!(r["negotiated"]["spec"], crate::SPEC, "NG-3: first supported id in client order");
        assert_eq!(r["negotiated"]["request"], json!(["method_policy"]), "NG-2: unknown ids are ignored");
        assert_eq!(r["negotiated"]["envelope"], json!(["units"]));
        assert_eq!(r["negotiated"]["verifier"], json!(true));
    }

    #[test]
    fn no_spec_overlap_yields_null_without_failing() {
        let r = negotiate(&json!({"spec": ["aeoi/0.9"]}));
        assert_eq!(r["negotiated"]["spec"], Value::Null, "NG-8");
        assert_eq!(r["spec"], json!(SPEC_IDS));
    }

    #[test]
    fn declaration_has_no_negotiated_section() {
        assert!(declaration().get("negotiated").is_none(), "NG-9");
    }

    #[test]
    fn server_order_is_kept() {
        let client = json!({"request": ["units", "sparse", "method_policy"]});
        let r = negotiate(&client);
        assert_eq!(r["negotiated"]["request"], json!(["method_policy", "sparse", "units"]), "NG-3");
    }
}
