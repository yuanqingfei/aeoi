#!/usr/bin/env python3
"""F-5(c) source-quote check (binding layer). This is the Python second implementation
of the rule implemented in rust/aeoi-bridge (tools.rs / answer.rs). It is not an operator.

  - SI prefixes k/K, M, m, µ/μ/u (and kilo/mega/milli/micro) on Hz, s, rad/s
  - Array parameters may be quoted per element (string list, or a comma-separated string)
"""
from __future__ import annotations
import math, re, unicodedata

_NUM = re.compile(r"(?:^|[^A-Za-z0-9_.])(-?)(\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)")

def normalize(text: str) -> str:
    t = text.replace("−", "-").replace("–", "-").replace("—", "-")
    return t

def squash(s: str) -> str:
    t = normalize(s)
    return "".join(c for c in t if not c.isspace() and c not in "$*`\\{}").lower()

def _si_unit_scale(suffix: str):
    s = suffix.lstrip()
    if not s:
        return None
    prefix, rest = 1.0, s
    low = s
    if low[:4].lower() == "kilo":
        prefix, rest = 1e3, s[4:].lstrip()
    elif low[:4].lower() == "mega":
        prefix, rest = 1e6, s[4:].lstrip()
    elif low[:5].lower() == "milli":
        prefix, rest = 1e-3, s[5:].lstrip()
    elif low[:5].lower() == "micro":
        prefix, rest = 1e-6, s[5:].lstrip()
    elif s[0] in "kK":
        prefix, rest = 1e3, s[1:].lstrip()
    elif s[0] == "M":
        prefix, rest = 1e6, s[1:].lstrip()
    elif s[0] == "G":
        prefix, rest = 1e9, s[1:].lstrip()
    elif s[0] in ("µ", "μ"):
        prefix, rest = 1e-6, s[1:].lstrip()
    elif s[0] == "u":
        prefix, rest = 1e-6, s[1:].lstrip()
    elif s[0] == "m":
        prefix, rest = 1e-3, s[1:].lstrip()
    elif s[0] == "n":
        prefix, rest = 1e-9, s[1:].lstrip()
    rest_lc = rest.lower()
    is_unit = (
        rest_lc.startswith(("hz", "hertz", "rad/s", "rad/sec", "rads", "rad", "sec"))
        or rest.startswith("秒")
        or (rest_lc.startswith("s") and (len(rest_lc) == 1 or not rest_lc[1].isalpha()))
    )
    return prefix if is_unit else None

def _half_ulp(s: str) -> float:
    s = s.rstrip(".")
    if "e" in s.lower():
        mant, _, exp = s.lower().partition("e")
        try:
            e = int(exp)
        except ValueError:
            e = 0
    else:
        mant, e = s, 0
    mant = mant.lstrip("+-")
    decimals = len(mant.split(".")[1]) if "." in mant else 0
    return 0.5 * 10 ** (e - decimals)

def numbers_with_si(quote: str):
    t = normalize(quote)
    out = []
    for m in _NUM.finditer(t):
        s = m.group(1) + m.group(2)
        try:
            val = float(s.rstrip("."))
        except ValueError:
            continue
        scale = _si_unit_scale(t[m.end(2):]) or 1.0
        out.append((val, scale, _half_ulp(s)))
    return out

def quote_states_number(quote: str, x: float) -> bool:
    for val, scale, ulp in numbers_with_si(quote):
        if abs(val * scale - x) <= 1e-9 * max(abs(x), 1e-12) + ulp * abs(scale):
            return True
    return False

def quote_pieces(raw):
    if isinstance(raw, str):
        parts = [raw]
        for sep in [",", "，", ";", "、", "–", "—"]:
            parts = [p for chunk in parts for p in chunk.split(sep)]
        for word in (" and ", "及", "和", "至", "到"):
            parts = [p for chunk in parts for p in chunk.split(word)]
        parts = [p.strip() for p in parts if p.strip()]
        return parts or [raw.strip()]
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    return []

def _numeric_values(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return [float(v)]
    if isinstance(v, list) and v and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
        return [float(x) for x in v]
    return None

def check_grounding(args: dict, quotes, user_text: str, user_fields: list[str]):
    """Return an error dict or None. `quotes` is the `_user_quote` object (or None)."""
    for f in user_fields:
        if f not in args:
            continue
        v = args[f]
        raw_q = (quotes or {}).get(f) if isinstance(quotes, dict) else None
        pieces = quote_pieces(raw_q) if raw_q is not None else []
        if not pieces:
            return {"field": f, "reason": "missing_quote", "value": v, "quote": raw_q}
        for p in pieces:
            if squash(p) not in squash(user_text):
                return {"field": f, "reason": "quote_not_in_user_text", "value": v, "quote": p}
        xs = _numeric_values(v)
        if xs is not None:
            joined = " ".join(pieces)
            for x in xs:
                if not quote_states_number(joined, x):
                    return {"field": f, "reason": "number_not_in_quote", "value": v, "quote": raw_q, "missing": x}
    return None
