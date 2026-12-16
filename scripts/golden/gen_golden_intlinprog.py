"""Golden cases for optim.linear.intlinprog (spec v0.4.59, 10.87).

Truth: scipy.optimize.milp (HiGHS, mip_rel_gap = 0) on the stored f64 data, cross-checked by
brute-force enumeration of the bounded integer variables (each integer assignment solved with
scipy.optimize.linprog) where the product of the integer domains is small.  The limit cases assert
the requested node limit and mark the result as not proven optimal; they cannot be produced by scipy.
NOT MATLAB output.
"""
import hashlib
import itertools
import json
import math
import os
import platform
import shutil

import numpy as np
import scipy
from scipy import optimize
from scipy.optimize import Bounds, LinearConstraint

OP = "optim.linear.intlinprog"
VER = "0.4.0"
ROOT = "golden/python-control/%s/%s" % (OP, VER)
ENV = {
    "engine": "scipy.optimize.milp (HiGHS) with brute-force integer-domain enumeration cross-check",
    "scipy": scipy.__version__,
    "numpy": np.__version__,
    "python": platform.python_version(),
    "note": "NOT MATLAB output",
}
NF = {"Inf": float("inf"), "-Inf": float("-inf"), "NaN": float("nan")}

shutil.rmtree(ROOT, ignore_errors=True)
os.makedirs(ROOT)
count = {}


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def save(family, request, expected=None, expected_error=None, **extra):
    case = {
        "spec": "aeoi/0.4",
        "operator": OP,
        "operator_version": VER,
        "case_family": family,
        "request": request,
        "reference_env": ENV,
    }
    if expected is not None:
        case["expected"] = expected
    if expected_error is not None:
        case["expected_error"] = expected_error
    case.update(extra)
    h = hashlib.sha256(canon(case).encode()).hexdigest()[:12]
    with open(f"{ROOT}/{family}_{h}.json", "w") as f:
        json.dump(case, f, indent=1, ensure_ascii=False, allow_nan=False)
    count[OP] = count.get(OP, 0) + 1


def vec(v):
    return {"dtype": "f64", "shape": [len(v)], "data": [float(x) for x in v]}


def mat(m):
    a = np.asarray(m, dtype=float)
    return {"dtype": "f64", "shape": list(a.shape), "data": [float(x) for x in a.ravel()]}


def bound_vec(v):
    data = []
    for x in v:
        if x is None:
            data.append("-Inf")
        elif isinstance(x, str):
            data.append(x)
        elif math.isinf(x):
            data.append("Inf" if x > 0 else "-Inf")
        else:
            data.append(float(x))
    return {"dtype": "f64", "shape": [len(v)], "data": data}


def request(f, intcon, A=None, b=None, Aeq=None, beq=None, lb=None, ub=None, **opts):
    r = {"f": vec(f), "intcon": vec(intcon)}
    if A is not None:
        r["A"] = mat(A)
    if b is not None:
        r["b"] = vec(b)
    if Aeq is not None:
        r["Aeq"] = mat(Aeq)
    if beq is not None:
        r["beq"] = vec(beq)
    if lb is not None:
        r["lb"] = bound_vec(lb)
    if ub is not None:
        r["ub"] = bound_vec(ub)
    for k, v in opts.items():
        r[k] = v
    return r


def vals(o):
    return np.array([NF[x] if isinstance(x, str) else float(x) for x in o["data"]], float)


def mat_any(o):
    if "format" in o:
        m, n = o["shape"]
        a = np.zeros((m, n), float)
        ip = o["indptr"]
        ix = o["indices"]
        d = [NF[x] if isinstance(x, str) else float(x) for x in o["data"]]
        if o["format"] == "csr":
            for i in range(m):
                for k in range(ip[i], ip[i + 1]):
                    a[i, ix[k]] += d[k]
        else:
            for j in range(n):
                for k in range(ip[j], ip[j + 1]):
                    a[ix[k], j] += d[k]
        return a
    return vals(o).reshape(o["shape"])


def arrays(req):
    f = vals(req["f"])
    n = len(f)
    intcon = [int(round(x)) - 1 for x in vals(req["intcon"])]
    A = mat_any(req["A"]) if "A" in req else None
    b = vals(req["b"]) if "b" in req else None
    Aeq = mat_any(req["Aeq"]) if "Aeq" in req else None
    beq = vals(req["beq"]) if "beq" in req else None
    lb = vals(req["lb"]) if "lb" in req else np.full(n, -np.inf)
    ub = vals(req["ub"]) if "ub" in req else np.full(n, np.inf)
    return f, intcon, A, b, Aeq, beq, lb, ub


def truth(req):
    f, intcon, A, b, Aeq, beq, lb, ub = arrays(req)
    integ = np.zeros(len(f), dtype=int)
    integ[intcon] = 1
    cons = []
    if A is not None and A.shape[0]:
        cons.append(LinearConstraint(A, -np.inf, b))
    if Aeq is not None and Aeq.shape[0]:
        cons.append(LinearConstraint(Aeq, beq, beq))
    res = optimize.milp(
        c=f,
        integrality=integ,
        bounds=Bounds(lb, ub),
        constraints=cons,
        options={"mip_rel_gap": 0.0, "presolve": True},
    )
    return res


def enumerate_check(req, res):
    """Brute-force the bounded integer variables; each assignment is an independent LP."""
    if res.status != 0:
        return None
    f, intcon, A, b, Aeq, beq, lb, ub = arrays(req)
    ranges = []
    for j in intcon:
        if not np.isfinite(lb[j]) or not np.isfinite(ub[j]):
            return None
        lo, hi = int(math.ceil(lb[j])), int(math.floor(ub[j]))
        if lo > hi:
            return None
        ranges.append(range(lo, hi + 1))
    prod = 1
    for r in ranges:
        prod *= len(r)
    if prod > 50000:
        return None
    best = math.inf
    for assignment in itertools.product(*ranges):
        bnds = list(zip(lb, ub))
        for j, v in zip(intcon, assignment):
            bnds[j] = (float(v), float(v))
        r = optimize.linprog(
            f,
            A_ub=A if A is not None and A.shape[0] else None,
            b_ub=b if A is not None and A.shape[0] else None,
            A_eq=Aeq if Aeq is not None and Aeq.shape[0] else None,
            b_eq=beq if Aeq is not None and Aeq.shape[0] else None,
            bounds=bnds,
            method="highs",
        )
        if r.status == 0 and r.fun is not None:
            best = min(best, float(r.fun))
        elif r.status == 3:
            return None
    if not np.isfinite(best):
        return None
    if abs(best - float(res.fun)) > 1e-7 * (1.0 + abs(float(res.fun))):
        raise AssertionError((req, best, res.fun))
    return best


def case(family, req, **extra):
    res = truth(req)
    if res.status != 0:
        raise AssertionError((family, res.status, res.message))
    enum = enumerate_check(req, res)
    expected = {
        "fval_opt": float(res.fun),
        "x_ref": [float(x) for x in res.x],
        "optimal": True,
        "enumeration_fval": enum,
    }
    save(family, req, expected, **extra)
    return expected


# ------------------------------------------------------------------ examples and ordinary cases
matlab_example = request(
    [8.0, 1.0],
    [2],
    A=[[-1.0, -2.0], [-4.0, -1.0], [2.0, 1.0]],
    b=[14.0, -33.0, 20.0],
)
case("matlab_example", matlab_example)

case(
    "matlab_all_constraints",
    request(
        [-3.0, -2.0, -1.0],
        [3],
        A=[[1.0, 1.0, 1.0]],
        b=[7.0],
        Aeq=[[4.0, 2.0, 1.0]],
        beq=[12.0],
        lb=[0.0, 0.0, 0.0],
        ub=[float("inf"), float("inf"), 1.0],
    ),
)

binary_knapsack = request(
    [-5.0, -4.0, -3.0],
    [1, 2, 3],
    A=[[2.0, 3.0, 4.0]],
    b=[5.0],
    lb=[0.0, 0.0, 0.0],
    ub=[1.0, 1.0, 1.0],
)
case("binary_knapsack", binary_knapsack)

branching_gap = request(
    [-1.0, 0.1],
    [1, 2],
    A=[[1.0, 2.0]],
    b=[2.5],
    lb=[0.0, 0.0],
    ub=[10.0, 10.0],
)
case("branching_gap", branching_gap)
case("branching_gap_exact", dict(branching_gap, relative_gap_tolerance=0.0))
case("branching_gap_max_nodes_3", dict(branching_gap, max_nodes=3))

case(
    "integer_assignment",
    request(
        [4.0, 3.0, 5.0, 2.0],
        [1, 2, 3, 4],
        A=[[2.0, 2.0, 3.0, 1.0], [1.0, 2.0, 1.0, 2.0]],
        b=[10.0, 8.0],
        lb=[0.0, 0.0, 0.0, 0.0],
        ub=[5.0, 5.0, 5.0, 5.0],
    ),
)

case(
    "equality_and_bounds",
    request(
        [2.0, 3.0, 1.0],
        [1, 2, 3],
        A=[[-1.0, 0.0, 0.0]],
        b=[-2.0],
        Aeq=[[1.0, 1.0, 1.0]],
        beq=[10.0],
        lb=[0.0, 0.0, 0.0],
        ub=[8.0, 8.0, 5.0],
    ),
)

case(
    "no_constraints",
    request(
        [1.0, -2.0],
        [2],
        lb=[0.0, 0.0],
        ub=[3.0, 5.0],
    ),
)

case(
    "zero_objective",
    request(
        [0.0, 0.0],
        [1, 2],
        A=[[1.0, 1.0]],
        b=[2.0],
        lb=[0.0, 0.0],
        ub=[2.0, 2.0],
    ),
)

case(
    "multiple_optima",
    request(
        [0.0, 1.0],
        [1, 2],
        A=[[1.0, 1.0]],
        b=[2.0],
        lb=[0.0, 0.0],
        ub=[2.0, 2.0],
    ),
)

case(
    "unsorted_intcon",
    request(
        [-1.0, -2.0, -3.0],
        [3, 1],
        A=[[1.0, 1.0, 1.0]],
        b=[2.5],
        lb=[0.0, 0.0, 0.0],
        ub=[2.5, 2.5, 2.5],
    ),
)

case(
    "upper_bound_only",
    request(
        [-1.0, -2.0],
        [1, 2],
        A=[[1.0, 1.0]],
        b=[4.5],
        ub=[3.0, 3.0],
    ),
)

case(
    "large_bounds",
    request(
        [-1.0, -1.0],
        [1, 2],
        A=[[1.0, 1.0]],
        b=[1000.0],
        lb=[0.0, 0.0],
        ub=[1000.0, 1000.0],
    ),
)

case(
    "fixed_bounds",
    request(
        [-1.0, -2.0],
        [1, 2],
        lb=[1.0, 3.0],
        ub=[1.0, 3.0],
    ),
)

case(
    "equality_continuous",
    request(
        [1.0, 1.0],
        [1],
        Aeq=[[1.0, 2.0]],
        beq=[5.0],
        lb=[0.0, 0.0],
        ub=[10.0, 10.0],
    ),
)

case(
    "float_data",
    request(
        [-1.3, -0.7],
        [1, 2],
        A=[[2.0, 3.0]],
        b=[10.0],
        lb=[0.0, 0.0],
        ub=[10.0, 10.0],
    ),
)

case(
    "equality_continuous_integral",
    request(
        [1.0, 2.0],
        [2],
        Aeq=[[1.0, 1.0]],
        beq=[3.5],
        lb=[0.0, 0.0],
        ub=[10.0, 10.0],
    ),
)

case(
    "sparse_A",
    {
        "f": vec([-1.0, -2.0]),
        "intcon": vec([1, 2]),
        "A": {"dtype": "f64", "shape": [1, 2], "format": "csr", "indptr": [0, 2], "indices": [0, 1], "data": [1.0, 1.0]},
        "b": vec([3.5]),
        "lb": bound_vec([0.0, 0.0]),
        "ub": bound_vec([3.0, 3.0]),
    },
    expect_warning="W.PERFORMANCE.SPARSE_DENSIFIED",
)

# deterministic random instances (small integer domains; enumeration cross-checks them)
rng = np.random.default_rng(20261216)
for name, n, nint, ncons in [("random_mixed_1", 5, 3, 2), ("random_binary_2", 6, 6, 2), ("random_integer_3", 4, 4, 2)]:
    for attempt in range(100):
        f = [float(v) for v in rng.uniform(-3.0, 3.0, n)]
        intcon = list(range(1, nint + 1))
        A = [[float(v) for v in rng.uniform(0.5, 3.0, n)] for _ in range(ncons)]
        b = [float(v) for v in rng.uniform(4.0, 8.0, ncons)]
        if name == "random_binary_2":
            lb = [0.0] * n
            ub = [1.0] * n
        else:
            lb = [0.0] * n
            ub = [3.0 if j < nint else 4.0 for j in range(n)]
        req = request(f, intcon, A=A, b=b, lb=lb, ub=ub)
        res = truth(req)
        if res.status == 0:
            enum = enumerate_check(req, res)
            save(name, req, {"fval_opt": float(res.fun), "x_ref": [float(x) for x in res.x], "optimal": True, "enumeration_fval": enum})
            break
    else:
        raise AssertionError("could not generate " + name)

# ------------------------------------------------------------------ limit cases
# same problem as branching_gap: root LP x = (2.5, 0), first child (x1 <= 2) is integer.
truth_limit = truth(branching_gap)
save(
    "limit_with_incumbent",
    dict(branching_gap, max_nodes=2),
    {"fval_opt": float(truth_limit.fun), "x_ref": [float(x) for x in truth_limit.x], "optimal": False, "limit_reason": "node_limit"},
    expect_postcondition_failed=["proven_optimal"],
)
save(
    "limit_no_incumbent",
    dict(branching_gap, max_nodes=1),
    expected_error="E.RESOURCE.COMPUTE_LIMIT",
)

# ------------------------------------------------------------------ domain errors
save(
    "infeasible_integrality_gap",
    request([0.0], [1], Aeq=[[2.0]], beq=[1.0]),
    expected_error="E.DOMAIN.INFEASIBLE",
)
save(
    "infeasible_lp",
    request([1.0], [1], A=[[1.0]], b=[-1.0], lb=[0.0]),
    expected_error="E.DOMAIN.INFEASIBLE",
)
save(
    "unbounded_lp_feasible_milp",
    request([0.0, -1.0], [1]),
    expected_error="E.DOMAIN.UNBOUNDED",
)
save(
    "unbounded_lp_infeasible_milp",
    request([0.0, -1.0], [1], Aeq=[[2.0, 0.0]], beq=[1.0]),
    expected_error="E.DOMAIN.INFEASIBLE",
)
save(
    "bounds_infeasible",
    request([1.0], [1], lb=[2.0], ub=[1.0]),
    expected_error="E.DOMAIN.INFEASIBLE",
)

# ------------------------------------------------------------------ validation errors
save("missing_f", {"intcon": vec([1])}, expected_error="E.VALIDATION.SCHEMA")
save("missing_intcon", {"f": vec([1.0])}, expected_error="E.VALIDATION.SCHEMA")
save("f_empty", {"f": {"dtype": "f64", "shape": [0], "data": []}, "intcon": vec([1])}, expected_error="E.VALIDATION.SHAPE")
# v0.4.63 (author 2026-12-16): an empty intcon is accepted, as in MATLAB, and the problem is solved as an LP.
EMPTY = {"dtype": "f64", "shape": [0], "data": []}
case("intcon_empty_is_lp", {"f": vec([1.0, -1.0]), "intcon": EMPTY, "A": mat([[1.0, 1.0]]), "b": vec([2.5]),
                            "lb": vec([0.5, 0.0]), "ub": vec([3.0, 3.0])})
save("intcon_empty_unbounded", {"f": vec([1.0]), "intcon": EMPTY}, expected_error="E.DOMAIN.UNBOUNDED")
save("A_without_b", {"f": vec([1.0]), "intcon": vec([1]), "A": mat([[1.0]])}, expected_error="E.VALIDATION.SHAPE")
save("b_without_A", {"f": vec([1.0]), "intcon": vec([1]), "b": vec([1.0])}, expected_error="E.VALIDATION.SHAPE")
save("A_col_mismatch", {"f": vec([1.0, 1.0]), "intcon": vec([1]), "A": mat([[1.0, 1.0, 1.0]]), "b": vec([1.0])}, expected_error="E.VALIDATION.SHAPE")
save("b_length_mismatch", {"f": vec([1.0]), "intcon": vec([1]), "A": mat([[1.0]]), "b": vec([1.0, 2.0])}, expected_error="E.VALIDATION.SHAPE")
save("intcon_out_of_range", {"f": vec([1.0]), "intcon": vec([3])}, expected_error="E.VALIDATION.RANGE")
save("intcon_duplicate", {"f": vec([1.0]), "intcon": vec([1, 1])}, expected_error="E.VALIDATION.RANGE")
save("intcon_noninteger", {"f": vec([1.0]), "intcon": vec([1.5])}, expected_error="E.VALIDATION.RANGE")
save("f_nonfinite", {"f": {"dtype": "f64", "shape": [1], "data": ["Inf"]}, "intcon": vec([1])}, expected_error="E.VALIDATION.NON_FINITE")
save("lb_nan", {"f": vec([1.0]), "intcon": vec([1]), "lb": {"dtype": "f64", "shape": [1], "data": ["NaN"]}}, expected_error="E.VALIDATION.NON_FINITE")
save("complex_f", {"f": {"dtype": "c128", "shape": [2], "data": [[1.0, 0.0], [2.0, 0.0]]}, "intcon": vec([1])}, expected_error="E.VALIDATION.DTYPE")

# ------------------------------------------------------------------ examples
E = f"examples/{OP}"
os.makedirs(E, exist_ok=True)
ex = {
    "request.json": matlab_example,
    "request.binary.json": binary_knapsack,
    "request.limit.json": dict(branching_gap, max_nodes=2),
    "request.error.json": request([0.0], [1], Aeq=[[2.0]], beq=[1.0]),
}
for name, req in ex.items():
    with open(f"{E}/{name}", "w") as f:
        json.dump(req, f, indent=2, ensure_ascii=False)
        f.write("\n")

ref = {"note": "scipy.optimize.milp (HiGHS) mip_rel_gap=0, cross-checked by enumeration; NOT MATLAB output"}
for name in ("request.json", "request.binary.json", "request.limit.json"):
    res = truth(ex[name])
    ref[name] = {"fval_opt": float(res.fun), "x_ref": [float(x) for x in res.x], "optimal": True}
if "request.limit.json" in ref:
    ref["request.limit.json"]["optimal"] = False
    ref["request.limit.json"]["limit_reason"] = "node_limit"
    ref["request.limit.json"]["note"] = "max_nodes=2 stops after the first integer incumbent; not proven optimal"
ref["request.error.json"] = {"expected_error": "E.DOMAIN.INFEASIBLE", "note": "LP relaxation (2*x1 = 1) is feasible, but x1 cannot be integer"}
with open(f"{E}/reference.python-control.json", "w") as f:
    json.dump(ref, f, indent=1, ensure_ascii=False)
    f.write("\n")

print("intlinprog golden:", count.get(OP, 0))
