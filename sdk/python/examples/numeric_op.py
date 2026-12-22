"""A numeric operator: solve a 2x2 linear system.

This is the interesting case. The answer is approximate, its accuracy depends on the
conditioning of the matrix, and the operator can check its own work: it reports the scaled
residual as a postcondition and the condition number as context. When the residual check fails
the operator still returns the vector, but the claim drops to `unverified` and the envelope
says which field not to trust — an honest wrong answer is more useful than a silent one.
"""
import math

from aeoi_sdk import Manifest, Operator, Result
from aeoi_sdk import errors, matrix

U = 2.0 ** -53  # unit roundoff

MANIFEST = Manifest(
    operator_id="demo.linalg.solve2",
    version="0.1.0",
    title="Solve a 2x2 linear system",
    description="Solve A x = b for a 2x2 matrix by Cramer's rule with a residual check.",
    input_schema={
        "type": "object",
        "required": ["A", "b"],
        "additionalProperties": False,
        "properties": {
            "A": {"type": "object", "description": "Dense 2x2 f64 matrix, row-major",
                  "required": ["shape", "data"],
                  "properties": {"dtype": {"const": "f64"},
                                 "shape": {"type": "array", "items": {"type": "integer"}},
                                 "data": {"type": "array", "items": {"type": "number"}}}},
            "b": {"type": "object", "description": "Dense right-hand side of length 2",
                  "required": ["shape", "data"],
                  "properties": {"dtype": {"const": "f64"},
                                 "shape": {"type": "array", "items": {"type": "integer"}},
                                 "data": {"type": "array", "items": {"type": "number"}}}},
        },
    },
    output_schema={
        "type": "object",
        "required": ["x", "determinant"],
        "properties": {"x": {"type": "object", "description": "Solution vector of length 2"},
                       "determinant": {"type": "number", "description": "det(A), as computed"}},
    },
    method_id="demo:solve2:cramer",
    routine="Cramer's rule in binary64",
    algorithm="Compute det(A) and the two numerator determinants, then divide (Cramer's rule).",
    references=[{"type": "textbook", "cite": "Golub and Van Loan, Matrix Computations, 4th ed., \u00a73.4"}],
    library='python-stdlib',
    library_version="3",
    license="MIT",
    preconditions=["A is 2x2 and nonsingular", "b has length 2"],
    exactness={"class": "approximate", "bound_kind": "a_posteriori_heuristic",
               "basis": "scaled residual ||Ax - b||_inf / (||A||_inf ||x||_inf + ||b||_inf)"},
    postconditions=["all_finite", "residual_small"],
    determinism="bitwise",
    tolerance_class="T1",
    accuracy_grade="B",
    errors=["E.VALIDATION.SCHEMA", "E.VALIDATION.SHAPE", "E.VALIDATION.DTYPE", "E.DOMAIN.SINGULAR"],
    assumptions=[{"id": "A1", "statement": "A is nonsingular.",
                  "enforced_by": "error:E.DOMAIN.SINGULAR"}],
)


class Solve2(Operator):
    manifest = MANIFEST

    def compute(self, arguments):
        for key in ("A", "b"):
            if key not in arguments:
                raise errors.OperatorError("E.VALIDATION.SCHEMA", f"{key} is required", path=f"/{key}")
        a, a_shape = matrix.decode(arguments["A"], "/A")
        b, b_shape = matrix.decode(arguments["b"], "/b")
        if a_shape != [2, 2]:
            raise errors.OperatorError("E.VALIDATION.SHAPE", f"A must be 2x2, got {a_shape}", path="/A/shape",
                                       details={"expected_shape": [2, 2], "actual_shape": a_shape})
        if b_shape not in ([2], [2, 1]):
            raise errors.OperatorError("E.VALIDATION.SHAPE", f"b must have length 2, got {b_shape}", path="/b/shape",
                                       details={"expected_shape": [2], "actual_shape": b_shape})
        det = a[0] * a[3] - a[1] * a[2]
        norm_a = max(abs(a[0]) + abs(a[1]), abs(a[2]) + abs(a[3]))
        # A determinant below the rounding level of the entries carries no information about
        # the solution, so this is a domain error rather than a number we hand back (X-4a).
        if not math.isfinite(det) or abs(det) <= U * norm_a * norm_a:
            raise errors.OperatorError(
                "E.DOMAIN.SINGULAR",
                "A is singular or numerically indistinguishable from singular",
                path="/A",
                details={"determinant": det, "threshold": U * norm_a * norm_a},
                remediation=[errors.ask_user("A has no usable inverse. Should the system be solved in "
                                             "the least-squares sense instead?")],
            )
        x = [(b[0] * a[3] - a[1] * b[1]) / det, (a[0] * b[1] - b[0] * a[2]) / det]
        r = [a[0] * x[0] + a[1] * x[1] - b[0], a[2] * x[0] + a[3] * x[1] - b[1]]
        norm_x = max(abs(v) for v in x)
        norm_b = max(abs(v) for v in b)
        scale = norm_a * norm_x + norm_b
        residual = max(abs(v) for v in r) / scale if scale > 0 else 0.0
        # Cramer's rule in binary64 should land within a small multiple of u for a well-scaled
        # system; a larger residual means the caller should not rely on x.
        ok = residual <= 16 * U
        cond = norm_a * max(abs(a[3]) + abs(a[1]), abs(a[2]) + abs(a[0])) / abs(det)
        return Result(
            output={"x": matrix.encode(x, [2]), "determinant": det},
            arrays=[x],
            scalars={"determinant": det},
            checks={"all_finite": matrix.all_finite(x), "residual_small": ok},
            residual={"scaled": residual, "norm": "inf"},
            condition={"estimate": cond, "norm": "inf"} if math.isfinite(cond) else None,
            error_estimate={"basis": "a-posteriori scaled residual", "value": residual},
            grade="B",
        )
