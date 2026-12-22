"""JSON Canonicalization Scheme (RFC 8785) and the AEOI digests built on it (spec §3.7).

Self-contained on purpose: a third party vendoring this SDK gets the hashing rules without
depending on anything else in this repository.
"""
import hashlib
import json
import math
import struct


def _number(x):
    """RFC 8785 number serialization: ECMAScript Number::toString for a finite double."""
    if isinstance(x, bool):  # bool is an int subclass; callers should never reach here
        raise TypeError("bool is not a number")
    f = float(x)
    if not math.isfinite(f):
        raise ValueError("JCS has no representation for NaN or Infinity; AEOI encodes them as strings")
    if f == 0:
        return "0"  # RFC 8785 folds -0 to 0
    if f == int(f) and abs(f) < 1e21:
        return str(int(f))
    r = repr(f)
    if "e" in r or "E" in r:
        mant, _, exp = r.partition("e")
        e = int(exp)
        mant = mant.rstrip("0").rstrip(".") if "." in mant else mant
        return f"{mant}e{'+' if e >= 0 else '-'}{abs(e)}"
    return r


def canonical(value):
    """Return the RFC 8785 canonical JSON text of `value`."""
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, (int, float)):
        return _number(value)
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(canonical(v) for v in value) + "]"
    if isinstance(value, dict):
        # Keys sort by their UTF-16 code units, which for the BMP equals sorting by code point.
        items = sorted(value.items(), key=lambda kv: kv[0].encode("utf-16-be"))
        return "{" + ",".join(f"{canonical(k)}:{canonical(v)}" for k, v in items) + "}"
    raise TypeError(f"not JSON: {type(value).__name__}")


def sha256_hex(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def digest(value) -> str:
    """`sha256:<hex>` over the canonical JSON of `value` (§3.7)."""
    return sha256_hex(canonical(value).encode("utf-8"))


def array_digest(values) -> str:
    """Digest of a dense f64 array by its IEEE-754 little-endian bytes.

    Used for `output_hash` so that the hash does not depend on how the array was encoded
    (plain JSON or base64), which §3.7 requires.
    """
    buf = bytearray()
    for v in values:
        buf += struct.pack("<d", float(v))
    return sha256_hex(bytes(buf))
