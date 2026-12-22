"""Dense matrices on the wire (spec §3.1, §3.6).

A dense array is `{"dtype": "f64", "shape": [...], "data": [...]}` in row-major order. Decoding
checks that the element count matches the shape, because a mismatch silently reinterprets the
caller's data as a different matrix.
"""
import math
from typing import Sequence

from .errors import OperatorError


def decode(value, path: str) -> tuple[list[float], list[int]]:
    """Return (flat data, shape) for a dense f64 array, or raise OperatorError with `path`."""
    if not isinstance(value, dict):
        raise OperatorError("E.VALIDATION.SCHEMA", "expected a dense array object", path=path)
    shape = value.get("shape")
    data = value.get("data")
    if not isinstance(shape, list) or not all(isinstance(n, int) and n >= 0 for n in shape):
        raise OperatorError("E.VALIDATION.SHAPE", "shape must be a list of non-negative integers", path=path + "/shape")
    if not isinstance(data, list):
        raise OperatorError("E.VALIDATION.SCHEMA", "data must be an array", path=path + "/data")
    dtype = value.get("dtype", "f64")
    if dtype != "f64":
        raise OperatorError("E.VALIDATION.DTYPE", f"this operator reads f64, not {dtype!r}", path=path + "/dtype")
    want = math.prod(shape) if shape else 0
    if len(data) != want:
        raise OperatorError(
            "E.VALIDATION.SHAPE",
            f"shape {shape} needs {want} elements, got {len(data)}",
            path=path + "/data",
            details={"expected_elements": want, "actual_elements": len(data)},
        )
    out = []
    for i, x in enumerate(data):
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            raise OperatorError("E.VALIDATION.DTYPE", "elements must be numbers", path=f"{path}/data/{i}")
        out.append(float(x))
    return out, list(shape)


def encode(data: Sequence[float], shape: Sequence[int]) -> dict:
    """Build a dense f64 array for the response."""
    data = [float(x) for x in data]
    want = math.prod(shape) if len(shape) else 0
    if len(data) != want:
        raise ValueError(f"shape {list(shape)} needs {want} elements, got {len(data)}")
    return {"dtype": "f64", "shape": list(shape), "data": data}


def all_finite(values) -> bool:
    """True when every element is finite: the usual `all_finite` postcondition."""
    return all(math.isfinite(float(v)) for v in values)
