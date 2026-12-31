//! Adapter-only evidence for the LM-9 cutoff. Never infer it from LM-7.
use serde_json::{json, Value};

pub(super) fn evidence(env: &Value, args: &Value) -> Option<Value> {
    if env["operator"]["id"] != "linalg.system.lstsq"
        || !matches!(env["status"].as_str(), Some("ok" | "ok_with_warnings"))
        || env["dry_run"] == true
    {
        return None;
    }
    let retained = env["result"]["rank"].as_u64()?;
    let rank = &env["trust"]["error_estimate"]["rank_assessment"];
    let detail = &rank["cutoff_review"];
    // The reference operator attempts LM-9 only when a target and a
    // rank assessment are both present. Missing expected proof fails closed.
    if detail.is_null() && (args.get("target_relative_error").is_none() || rank.is_null()) {
        let reason = if args.get("target_relative_error").is_none() {
            "no_target"
        } else {
            "not_triggered"
        };
        return Some(json!({"state":"not_performed","conclusion":"unknown","reason":reason}));
    }
    if detail["verdict"] == "inconclusive" {
        return Some(json!({"state":"inconclusive","conclusion":"unknown",
                           "reason":detail["reason"].as_str().unwrap_or("unresolved")}));
    }
    if let (Some(above), Some(equal), Some(max)) = (
        detail["rank_above_tol"].as_u64(),
        detail["at_tol"].as_u64(),
        rank["max_rank"].as_u64(),
    ) {
        let state = if retained == above {
            "consistent"
        } else {
            "inconsistent"
        };
        if detail["verification"] == "exact_gram_count"
            && detail["verdict"] == state
            && detail["tol"].is_number()
            && detail["tol"] == env["result"]["tol"]
            && rank["numerical_rank"].as_u64() == Some(retained)
            && retained <= max
            && above <= max
            && equal <= max - above
        {
            return Some(json!({"state":state,"conclusion":state}));
        }
    }
    Some(json!({"state":"inconclusive","conclusion":"unknown","reason":"missing_or_invalid_proof"}))
}

pub(super) fn summary(detail: &Value) -> &'static str {
    match detail["state"].as_str() {
        Some("consistent") => "Cutoff review: consistent. Exact count matches retained rank.",
        Some("inconsistent") => {
            "Cutoff review: inconsistent. Exact count differs from retained rank."
        }
        Some("not_performed") => {
            "Cutoff review: not_performed. Report cutoff=unknown. Rank consistency is unverified."
        }
        _ => "Cutoff review: inconclusive. Report cutoff=unknown. Rank consistency is unverified.",
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn separate_absent_unresolved_and_exact_counts() {
        let mut env = json!({"operator":{"id":"linalg.system.lstsq"},"status":"ok",
            "result":{"rank":1,"tol":0.5},"trust":{"error_estimate":{}}});
        let args = json!({"target_relative_error":1e-6});
        let read = |env: &Value| evidence(env, &args).unwrap();
        assert_eq!(read(&env)["state"], "not_performed");
        env["trust"]["error_estimate"]["rank_assessment"] =
            json!({"max_rank":2,"numerical_rank":1,"verdict":"full_rank"});
        assert_eq!(read(&env)["reason"], "missing_or_invalid_proof");
        assert_eq!(evidence(&env, &json!({})).unwrap()["reason"], "no_target");
        let path = "/trust/error_estimate/rank_assessment/cutoff_review";
        env["trust"]["error_estimate"]["rank_assessment"]["cutoff_review"] =
            json!({"verdict":"inconclusive","reason":"work_budget"});
        assert_eq!(read(&env)["conclusion"], "unknown");
        assert_eq!(read(&env)["reason"], "work_budget");
        for (above, state) in [(1, "consistent"), (2, "inconsistent")] {
            *env.pointer_mut(path).unwrap() = json!({"verification":"exact_gram_count",
                "tol":0.5,"rank_above_tol":above,"at_tol":0,"verdict":state});
            assert_eq!(read(&env)["conclusion"], state);
            assert!(summary(&read(&env)).contains(state));
            env.pointer_mut(path).unwrap()["tol"] = json!(0.25);
            assert_eq!(read(&env)["conclusion"], "unknown");
        }
        env["status"] = json!("error");
        assert!(evidence(&env, &args).is_none());
        env["status"] = json!("ok");
        env["operator"]["id"] = json!("linalg.system.solve");
        assert!(evidence(&env, &args).is_none());
    }
}
