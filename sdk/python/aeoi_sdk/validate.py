"""Request validation against the declared input schema (spec §3.11 F-3, F-4).

A rejected request names the leaf that was wrong, so the caller can fix that one field instead
of re-reading the whole schema. Validation runs before the operator body, which is also what
makes MS-8 work: a request field the implementation does not support — `exec.method_policy` on
an implementation without method selection — is rejected rather than silently ignored.

`jsonschema` is used when it is installed; the built-in fallback covers the structural keywords
an AEOI input schema actually uses.
"""
from .errors import OperatorError

try:  # pragma: no cover - import shape depends on the environment
    from jsonschema import Draft202012Validator
except ImportError:  # pragma: no cover
    Draft202012Validator = None

_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool,
          "number": (int, float), "integer": int, "null": type(None)}


def _pointer(parts) -> str:
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in parts) or "/"


def validate_arguments(arguments, schema) -> None:
    """Raise OperatorError(E.VALIDATION.SCHEMA) for the first violation, with its JSON Pointer."""
    if not isinstance(arguments, dict):
        raise OperatorError("E.VALIDATION.SCHEMA", "arguments must be an object", path="/")
    if Draft202012Validator is not None:
        errors = sorted(Draft202012Validator(schema).iter_errors(arguments),
                        key=lambda e: list(e.absolute_path))
        if errors:
            first = errors[0]
            raise OperatorError(
                "E.VALIDATION.SCHEMA", first.message, path=_pointer(first.absolute_path),
                details={"violations": [{"path": _pointer(e.absolute_path), "message": e.message}
                                        for e in errors[:8]]},
            )
        return
    _fallback(arguments, schema, [])


def _fallback(value, schema, path) -> None:
    kind = schema.get("type")
    if kind and kind in _TYPES:
        expected = _TYPES[kind]
        if kind == "number" and isinstance(value, bool):
            raise OperatorError("E.VALIDATION.SCHEMA", "expected a number", path=_pointer(path))
        if not isinstance(value, expected):
            raise OperatorError("E.VALIDATION.SCHEMA", f"expected {kind}", path=_pointer(path))
    if "const" in schema and value != schema["const"]:
        raise OperatorError("E.VALIDATION.SCHEMA", f"expected {schema['const']!r}", path=_pointer(path))
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in value:
                raise OperatorError("E.VALIDATION.SCHEMA", f"{name} is required", path=_pointer(path + [name]))
        if schema.get("additionalProperties") is False:
            for name in value:
                if name not in props:
                    raise OperatorError("E.VALIDATION.SCHEMA", f"unknown field {name!r}",
                                        path=_pointer(path + [name]))
        for name, sub in props.items():
            if name in value:
                _fallback(value[name], sub, path + [name])
    elif isinstance(value, list) and isinstance(schema.get("items"), dict):
        for i, item in enumerate(value):
            _fallback(item, schema["items"], path + [i])
