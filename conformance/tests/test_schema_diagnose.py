#!/usr/bin/env python3
"""F-3 / F-4 second-implementation tests: Matrix oneOf must not report missing `order`;
frequency-grid errors include a valid example; nested data is flattenable."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "impls", "python_scipy"))
from aeoi_common import Fail, schema_check, frequency_example_note

MATRIX = {
    "oneOf": [
        {"type": "object", "required": ["dtype", "shape", "data"],
         "properties": {"dtype": {"type": "string"}, "shape": {"type": "array"}, "data": {"type": "array", "items": {"type": "number"}}},
         "additionalProperties": False},
        {"type": "object",
         "required": ["dtype", "shape", "order", "byte_order", "data_b64", "sha256"],
         "properties": {
             "dtype": {"type": "string"}, "shape": {"type": "array"},
             "order": {"const": "C"}, "byte_order": {"const": "little"},
             "data_b64": {"type": "string"}, "sha256": {"type": "string"},
         }, "additionalProperties": False},
        {"type": "object", "required": ["dtype", "shape", "order", "byte_order", "uri"],
         "properties": {
             "dtype": {"type": "string"}, "shape": {"type": "array"},
             "order": {"const": "C"}, "byte_order": {"const": "little"}, "uri": {"type": "string"},
         }, "additionalProperties": False},
        {"type": "object", "required": ["format", "shape", "indices", "values"],
         "properties": {"format": {"type": "string"}, "shape": {"type": "array"},
                        "indices": {"type": "array"}, "values": {"type": "array"}},
         "additionalProperties": False},
    ]
}

FREQ = {
    "oneOf": [
        {"type": "object", "required": ["mode", "values", "unit"],
         "properties": {"mode": {"const": "explicit"}, "values": {"type": "array"}, "unit": {"type": "string"}},
         "additionalProperties": False},
        {"type": "object", "required": ["mode", "min", "max", "n", "unit"],
         "properties": {"mode": {"const": "logspace"}, "min": {"type": "number"}, "max": {"type": "number"},
                        "n": {"type": "integer"}, "unit": {"type": "string"}},
         "additionalProperties": False},
    ]
}

SCHEMA = {
    "type": "object",
    "required": ["A", "frequency"],
    "properties": {"A": MATRIX, "frequency": FREQ},
    "additionalProperties": False,
}

def _fail(args):
    try:
        schema_check(args, SCHEMA)
    except Fail as e:
        return e
    raise AssertionError("expected SCHEMA failure")

def test_nested_data_does_not_report_order():
    # 2×3 nested rows (2×2 can be mistaken for Complex [re,im]).
    args = {
        "A": {"dtype": "f64", "shape": [2, 3], "data": [[1, 2, 3], [4, 5, 6]]},
        "frequency": {"mode": "logspace", "min": 0.1, "max": 100, "n": 50, "unit": "Hz"},
    }
    e = _fail(args)
    blob = e.message + str(e.details) + str(e.remediation)
    assert "order" not in blob, blob
    assert any(r.get("id") in ("flatten_matrix_data", "lossless_schema_fix") for r in e.remediation), e.remediation
    patch = next(p for r in e.remediation if r.get("patch") for p in r["patch"])
    assert patch["value"] == [1, 2, 3, 4, 5, 6]

def test_frequency_wrapper_includes_example():
    args = {
        "A": {"dtype": "f64", "shape": [1, 1], "data": [1.0]},
        "frequency": {"logspace": {"min": 0.1, "max": 100, "n": 50, "unit": "Hz"}},
    }
    e = _fail(args)
    note = frequency_example_note()
    assert "Valid examples" in e.message or note in e.message, e.message
    assert note in (e.agent_hint or "") or "Valid examples" in (e.agent_hint or "")
    assert any(r.get("id") in ("flatten_frequency_grid", "lossless_schema_fix") for r in e.remediation), e.remediation
    patch = next(p for r in e.remediation if r.get("patch") for p in r["patch"])
    assert patch["value"]["mode"] == "logspace"
    assert patch["value"]["min"] == 0.1

if __name__ == "__main__":
    test_nested_data_does_not_report_order()
    test_frequency_wrapper_includes_example()
    print("ok")
