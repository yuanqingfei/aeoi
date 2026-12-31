//! Section 4.6 accuracy assessments, shared by every operator that accepts `target_relative_error`.
use crate::kernels::AccuracyReview;
use crate::num;
use serde_json::{json, Value};

/// Work estimate of an exact computation, or null if none was charged.
pub fn budget_json(review: &AccuracyReview) -> Value {
    review.budget().map_or(Value::Null, |(work, span)| json!({"estimated_work":work, "bit_span":span,
        "work_limit":AccuracyReview::WORK_LIMIT,
        "size_limit":AccuracyReview::SIZE_LIMIT}))
}

fn record_review(out: &mut Value, review: &AccuracyReview) {
    if review.budget().is_some() {
        out["review_budget"] = budget_json(review);
    }
    if let Some(reason) = review.trigger() {
        out["recheck"] = json!({
            "initial_verdict":"inconclusive", "reason":reason,
            "method": if reason == "unresolved_disks" { "refined_polynomial" } else if review.budget().is_some() { "adaptive_exact" } else { "extended_exact" }
        });
    }
}

pub fn assessment(field: &str, target: f64, check: Result<(bool, f64), &'static str>, review: &AccuracyReview) -> Value {
    let mut assessment = json!({"target_relative_error":target, "norm":"matrix_1",
        "field":field, "input_basis":"binary64",
        "verdict":"inconclusive", "recommended_action":"independent_verification"});
    match check {
        Ok((met, error)) => {
            assessment["verification"] = json!("exact_rational");
            assessment["relative_error_rounded"] = num(error);
            assessment["verdict"] = json!(if met { "satisfied" } else { "violated" });
            assessment["recommended_action"] = json!(if met { "check_other_guards" } else { "reject" });
        }
        Err(reason) => assessment["reason"] = json!(reason),
    }
    record_review(&mut assessment, review);
    assessment
}

pub fn spectral_assessment(field: &str, target: f64, check: Result<bool, &'static str>, review: &AccuracyReview) -> Value {
    let mut out = json!({"target_relative_error":target, "field":field, "input_basis":"binary64",
        "metric":"per_value_relative_with_multiplicity", "scope":"values_only",
        "verdict":"inconclusive", "recommended_action":"independent_verification"});
    match check {
        Ok(met) => {
            out["verification"] = json!("exact_polynomial_certificate");
            out["verdict"] = json!(if met { "satisfied" } else { "violated" });
            out["recommended_action"] = json!(if met { "check_other_guards" } else { "reject" });
        }
        Err(reason) => out["reason"] = json!(reason),
    }
    record_review(&mut out, review);
    if review.sturm_proof() {
        out["recheck"]["certificate"] = json!("tridiagonal_sturm");
    } else if review.block_proof() {
        out["recheck"]["certificate"] = json!("symmetric_blocks");
    } else if let Some(proof) = review.root_proof() {
        out["recheck"]["certificate"] = json!(proof);
    }
    out
}
