"""The smallest operator worth shipping: scale a vector by a factor.

It shows the parts every operator needs even when the arithmetic is trivial — a declared
contract, validation errors that point at the offending input, and a postcondition the caller
can check. The arithmetic is exact in binary64 only when no element overflows, so the operator
says so in its postcondition rather than assuming it.
"""
import math

from aeoi_sdk import Manifest, Operator, Result
from aeoi_sdk import errors, matrix

MANIFEST = Manifest(
    operator_id="demo.vector.scale",
    version="0.1.0",
    title="Scale a vector",
    description="Multiply every element of a vector by a scalar factor.",
    input_schema={
        "type": "object",
        "required": ["x", "factor"],
        "additionalProperties": False,
        "properties": {
            "x": {"type": "object", "description": "Dense f64 vector",
                  "required": ["shape", "data"],
                  "properties": {"dtype": {"const": "f64"},
                                 "shape": {"type": "array", "items": {"type": "integer"}},
                                 "data": {"type": "array", "items": {"type": "number"}}}},
            "factor": {"type": "number", "description": "Scalar multiplier"},
        },
    },
    output_schema={
        "type": "object",
        "required": ["y"],
        "properties": {"y": {"type": "object", "description": "Dense f64 vector of the same shape"}},
    },
    method_id="demo:vector_scale:elementwise",
    routine="python float multiplication",
    algorithm='Multiply each element by the factor in binary64.',
    references=[{"type": "textbook", "cite": "Higham, Accuracy and Stability of Numerical Algorithms, 2nd ed., \u00a72.2"}],
    library='python-stdlib',
    library_version="3",
    license="MIT",
    preconditions=["x is a dense f64 array", "factor is finite"],
    # One rounding per element, so the result is correctly rounded elementwise.
    exactness={"class": "correctly_rounded", "bound_kind": "rigorous",
               "basis": "one binary64 multiplication per element, relative error <= u"},
    postconditions=["all_finite"],
    determinism="bitwise",
    tolerance_class="T0",
    accuracy_grade="A",
    errors=["E.VALIDATION.SCHEMA", "E.VALIDATION.SHAPE", "E.VALIDATION.DTYPE", "E.VALIDATION.RANGE"],
)


class VectorScale(Operator):
    manifest = MANIFEST

    def compute(self, arguments):
        if "x" not in arguments:
            raise errors.OperatorError("E.VALIDATION.SCHEMA", "x is required", path="/x")
        if "factor" not in arguments:
            raise errors.OperatorError("E.VALIDATION.SCHEMA", "factor is required", path="/factor")
        factor = arguments["factor"]
        if isinstance(factor, bool) or not isinstance(factor, (int, float)):
            raise errors.OperatorError("E.VALIDATION.DTYPE", "factor must be a number", path="/factor")
        if not math.isfinite(float(factor)):
            # A non-finite factor makes every element non-finite: reject it rather than
            # returning a vector of infinities the caller has to discover for itself.
            raise errors.OperatorError(
                "E.VALIDATION.RANGE", "factor must be finite", path="/factor",
                remediation=[errors.patch(
                    [{"op": "replace", "path": "/factor", "value": 1.0}],
                    "1.0 leaves the vector unchanged; replace it with the factor you meant.",
                    rid="finite_factor", confirm=True)],
            )
        data, shape = matrix.decode(arguments["x"], "/x")
        y = [v * float(factor) for v in data]
        return Result(
            output={"y": matrix.encode(y, shape)},
            arrays=[y],
            checks={"all_finite": matrix.all_finite(y)},
        )
