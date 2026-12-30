"""Section 4.6 serialization. Evidence and the decision come from the operator."""
import re


def accuracy_assessment(field, target, metric, verdict, evidence):
    """Build the accuracy_assessment entry inside Result(error_estimate=...)."""
    if not isinstance(field, str) or not re.fullmatch(r"/(?:[^~]|~[01])*", field):
        raise ValueError("Expected a result-relative JSON Pointer")
    if type(target) not in (int, float) or not 0 <= target <= 1.7976931348623157e308:
        raise ValueError("Expected a nonnegative finite target")
    if not isinstance(evidence, str) or not evidence.strip():
        raise ValueError("Missing verification method or reason")
    actions = {"satisfied": "check_other_guards", "violated": "reject",
               "inconclusive": "independent_verification"}
    if verdict not in actions:
        raise ValueError("Unknown verdict")
    out = dict(field=field, target_relative_error=float(target), input_basis="binary64",
               verdict=verdict, recommended_action=actions[verdict])
    out["reason" if verdict == "inconclusive" else "verification"] = evidence
    if metric == "matrix_1":
        out["norm"] = metric
    elif metric == "per_value_relative_with_multiplicity":
        out.update(metric=metric, scope="values_only")
    else:
        raise ValueError("Unknown metric")
    return out
