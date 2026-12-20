"""CF-10: execute each registered method against the same independent oracles."""
from copy import deepcopy
import suite_identity as si


def registered(manifest):
    r = manifest["receipt"]
    methods = {r["method_id"]: manifest}
    for alt in r.get("alternatives", []):
        mid = alt["method_id"]
        if mid in methods:
            raise ValueError(f"duplicate method {mid} [MS-2]")
        effective = dict(manifest, backend=alt["backend"], receipt=alt)
        for field in ("determinism", "tolerance_class"):
            if field in alt:
                effective[field] = alt[field]
        methods[mid] = effective
    return methods


def with_policy(req, policy):
    req = deepcopy(req)
    req.setdefault("exec", {})["method_policy"] = policy
    return req


def variants(cases, methods):
    negative = set()
    for case in cases:
        op = case["operator"]
        if op not in methods:
            continue
        entries = methods[op]
        for mid in entries:
            policy = {"require": [mid]}
            item = dict(case, _id=si.derived_id("require", case, mid), _parent=case["_id"],
                        _required=mid, request=with_policy(case["request"], policy))
            if "column_major_mistake_request" in item:
                item["column_major_mistake_request"] = with_policy(item["column_major_mistake_request"], policy)
            yield item
        if op in negative or "expected" not in case:
            continue
        negative.add(op)
        unknown = "conformance:unregistered:method"
        while unknown in entries:
            unknown += "x"
        policies = [("unregistered-require", {"require": [unknown]})]
        if len(entries) > 1:
            library = "conformance-unavailable"
            while any(m["backend"]["library"] == library for m in entries.values()):
                library += "x"
            policies.append(("unsatisfiable", {"constraints": {"backend_library_in": [library]}}))
        for kind, policy in policies:
            yield dict(operator=op, _engine="conformance", _parent=case["_id"], _negative=kind,
                       _id=si.derived_id("method-policy", case, kind, policy),
                       request=with_policy(case["request"], policy),
                       expected_error="E.VALIDATION.METHOD_UNAVAILABLE")


def check_selection(add, case, receipt, manifest):
    policy = case["request"].get("exec", {}).get("method_policy")
    method = receipt.get("method") or {}
    mid = manifest["receipt"]["method_id"]
    add("method matches default or required id [CF-10]", method.get("id") == mid, mid)
    add("method routine matches registered backend [MS-7]",
        method.get("routine") == manifest["backend"]["routine"], mid)
    matches = ("method_selection" not in receipt if policy is None else
               receipt.get("method_selection") == {"used": mid, "policy": policy})
    add("method_selection echoes policy and used method [MS-7, CF-10]", matches, str(policy))


def check_rejection(add, error, manifest):
    details = error.get("details") or {}
    methods = details.get("allowed_methods", details.get("available_methods", []))
    ids = [m.get("method_id") for m in methods]
    expected = registered(manifest)
    add("method rejection lists available methods [MS-6, CF-10]",
        set(ids) == set(expected) and len(ids) == len(expected), str(ids))
    remedies = error.get("remediation") or []
    changes = [r for r in remedies if r.get("kind") == "modify_input"]
    add("method change requires confirmation [MS-6, X-6]",
        bool(changes) and all(r.get("requires_user_confirmation") is True for r in changes)
        and any(r.get("kind") == "ask_user" for r in remedies), str(ids))


def coverage(registrations, cases, results):
    """Report per-method scope separately from the numeric verdict."""
    from collections import Counter, defaultdict
    counts = Counter(c["operator"] for c in cases)
    by_method = defaultdict(Counter)
    for row in results:
        if row.get("group") == "require":
            stats = by_method[row["operator"], row["requested_method"]]
            stats[row["result"]] += 1
            if row["result"] == "pass" and not row.get("error_code"):
                stats["numeric_pass"] += 1
    for op, entries in sorted(registrations.items()):
        for mid in entries:
            stats = by_method[op, mid]
            total = sum(stats[k] for k in ("pass", "fail", "skip", "pass_with_deviation"))
            yield dict(operator=op, method=mid, expected=counts[op], executed=total,
                       numeric_pass=stats["numeric_pass"], failed=stats["fail"], skipped=stats["skip"],
                       complete=total == counts[op] and not stats["fail"] and not stats["skip"]
                       and stats["numeric_pass"] > 0)
