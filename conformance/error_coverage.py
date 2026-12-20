"""CF-9 inventory: never turn missing observations into successful tests."""
from collections import defaultdict

from domain_cases import EXCEPTIONS


def inventory(contracts, cases, results=(), manifests=None):
    expected = defaultdict(list)
    observed = defaultdict(list)
    for c in cases:
        if "expected_error" in c:
            expected[c["operator"], c["expected_error"]].append(c["_id"])
    for row in results:
        if row.get("error_code") and row["result"] == "pass":
            observed[row["operator"], row["error_code"]].append(row["case_id"])
    for op in contracts:
        expected[op, "E.VALIDATION.METHOD_UNAVAILABLE"].append("method-policy/unregistered-require")
    out = []
    for op, m in sorted(contracts.items()):
        impl = (manifests or {}).get(op)
        for code in sorted(set(m["errors"]) | set((impl or {}).get("errors", []))):
            ids = expected[op, code]
            exemption = EXCEPTIONS.get((op, code.removeprefix("E.DOMAIN."))) if not ids else None
            out.append(dict(operator=op, code=code, expected=ids, observed=observed[op, code],
                            exemption=exemption, implemented=impl is not None,
                            declared=code in impl["errors"] if impl is not None else None))
    return out
