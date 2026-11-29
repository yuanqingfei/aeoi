#!/usr/bin/env python3
"""F-5(c) source-quote check (binding layer). Python second implementation of
rust/aeoi-bridge (tools.rs / answer.rs). Not an operator.

  - SI prefixes k/K, M, m, µ/μ/u (and kilo/mega/milli/micro) on Hz, s, rad/s
  - Hz ↔ rad/s via 2π when the quote has an explicit unit and the parameter
    declares its unit (`x-aeoi-unit` or `_hz` / `_rad_s` suffix)
  - Unitless quotes never convert (a bare "85" is not 534.07 rad/s)
  - Array parameters may be quoted per element
  - A failed quote can be replaced by a unique original span that converts to the value
"""
from __future__ import annotations
import math, re, unicodedata

_NUM = re.compile(r"(?:^|[^A-Za-z0-9_.])(-?)(\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)")

HZ, RAD_S, SECONDS = "Hz", "rad/s", "s"

def normalize(text: str) -> str:
    return text.replace("−", "-").replace("–", "-").replace("—", "-")

def squash(s: str) -> str:
    t = normalize(s)
    return "".join(c for c in t if not c.isspace() and c not in "$*`\\{}").lower()

def parse_qty_unit(s: str):
    s = (s or "").strip()
    lc = s.lower().replace("_", "/")
    if lc in ("hz", "hertz"):
        return HZ
    if lc in ("rad/s", "rad/sec", "rads", "radian/s", "radians/s"):
        return RAD_S
    if lc in ("s", "sec", "second", "seconds") or s == "秒":
        return SECONDS
    return None

def unit_from_field_suffix(field: str):
    if field.endswith("_rad_s") or field.endswith("_rad_per_s"):
        return RAD_S
    if field.endswith("_hz"):
        return HZ
    return None

def declared_unit(field: str, schema_unit=None):
    if schema_unit and str(schema_unit).strip():
        u = parse_qty_unit(str(schema_unit))
        if u:
            return u
    return unit_from_field_suffix(field)

def conversion_factor(fr, to):
    if fr is None or to is None:
        return None
    if fr == to:
        return 1.0
    if fr == HZ and to == RAD_S:
        return 2.0 * math.pi
    if fr == RAD_S and to == HZ:
        return 1.0 / (2.0 * math.pi)
    return None

def converted_matches(x: float, y: float) -> bool:
    scale = max(abs(x), abs(y), 1e-12)
    if abs(x - y) <= 1e-6 * scale:
        return True
    # d=0 rounding alone would accept |x-y|<=0.5 (e.g. "0" vs 0.1458).
    if abs(x - y) > 1e-4 * scale:
        return False
    for d in range(0, 9):
        fac = 10.0 ** d
        rounded = round(y * fac) / fac
        half = 0.5 / fac
        if abs(x - rounded) <= 1e-12 * max(scale, 1.0) and abs(x - y) <= half + 1e-15 * max(scale, 1.0):
            return True
    return False

def _parse_unit_suffix(suffix: str):
    """Return (si_scale, unit, consumed) or None if no recognised unit."""
    ws = len(suffix) - len(suffix.lstrip())
    s = suffix[ws:]
    if not s:
        return None
    prefix, rest = 1.0, s
    low = s
    if low[:4].lower() == "kilo":
        prefix, rest = 1e3, s[4:]
    elif low[:4].lower() == "mega":
        prefix, rest = 1e6, s[4:]
    elif low[:5].lower() == "milli":
        prefix, rest = 1e-3, s[5:]
    elif low[:5].lower() == "micro":
        prefix, rest = 1e-6, s[5:]
    elif s[0] in "kK":
        prefix, rest = 1e3, s[1:]
    elif s[0] == "M":
        prefix, rest = 1e6, s[1:]
    elif s[0] == "G":
        prefix, rest = 1e9, s[1:]
    elif s[0] in ("µ", "μ"):
        prefix, rest = 1e-6, s[1:]
    elif s[0] == "u" and not s.lower().startswith("unit"):
        prefix, rest = 1e-6, s[1:]
    elif s[0] == "m":
        prefix, rest = 1e-3, s[1:]
    elif s[0] == "n":
        prefix, rest = 1e-9, s[1:]
    else:
        prefix, rest = 1.0, s
    rest_stripped = rest.lstrip()
    consumed_before = ws + (len(s) - len(rest_stripped))
    unit, ulen = _parse_unit_token(rest_stripped)
    if unit is None:
        return None
    return prefix, unit, consumed_before + ulen

def _parse_unit_token(rest: str):
    if not rest:
        return None, 0
    lc = rest.lower()
    tokens = [
        ("hertz", HZ), ("hz", HZ),
        ("rad/sec", RAD_S), ("rad/s", RAD_S), ("rad_s", RAD_S), ("rads", RAD_S),
        ("seconds", SECONDS), ("second", SECONDS), ("sec", SECONDS), ("秒", SECONDS),
        ("s", SECONDS),
    ]
    for tok, u in tokens:
        if tok == "秒":
            if rest.startswith(tok):
                return u, len(tok)
            continue
        if lc.startswith(tok):
            if tok == "s" and len(lc) > 1 and lc[1].isalpha():
                continue
            return u, len(tok)
    return None, 0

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

def measured_in(text: str):
    t = normalize(text)
    out = []
    for m in _NUM.finditer(t):
        s = m.group(1) + m.group(2)
        try:
            val = float(s.rstrip("."))
        except ValueError:
            continue
        end = m.end(2)
        parsed = _parse_unit_suffix(t[end:])
        if parsed:
            scale, unit, n = parsed
        else:
            scale, unit, n = 1.0, None, 0
        span = t[m.start(1):end + n].strip()
        out.append({"value": val, "si_scale": scale, "unit": unit, "half_ulp": _half_ulp(s), "span": span})
    return out

def _in_unit(m, param):
    if m["unit"] is None:
        return m["value"]
    if param is None:
        return m["value"] * m["si_scale"]
    c = conversion_factor(m["unit"], param)
    if c is None:
        return None
    return m["value"] * m["si_scale"] * c

def _matches(m, x, param) -> bool:
    y = _in_unit(m, param)
    if y is None:
        return False
    if m["unit"] is None or param is None or m["unit"] == param:
        scale = m["si_scale"] if m["unit"] is not None else 1.0
        abs_err = abs(y - x)
        if abs_err <= 1e-9 * max(abs(x), 1e-12) + m["half_ulp"] * abs(scale) and abs_err <= 1e-4 * max(abs(x), abs(y), 1e-12):
            return True
    return converted_matches(x, y)

def quote_states_number(quote: str, x: float, param_unit: str | None = None) -> bool:
    pu = parse_qty_unit(param_unit) if param_unit else None
    return any(_matches(m, x, pu) for m in measured_in(quote))

def matching_source_spans(user_text: str, x: float, param_unit: str | None = None):
    pu = parse_qty_unit(param_unit) if param_unit else None
    spans = []
    for m in measured_in(user_text):
        if _matches(m, x, pu) and m["span"] not in spans:
            spans.append(m["span"])
    return spans

def candidate_source_spans(user_text: str, param_unit: str | None = None):
    pu = parse_qty_unit(param_unit) if param_unit else None
    spans = []
    for m in measured_in(user_text):
        if m["unit"] is None:
            continue
        if pu is not None and conversion_factor(m["unit"], pu) is None:
            continue
        if m["span"] not in spans:
            spans.append(m["span"])
    return spans

def unique_source_span(user_text: str, x: float, param_unit: str | None = None):
    matches = matching_source_spans(user_text, x, param_unit)
    if not matches:
        return None
    pu = parse_qty_unit(param_unit) if param_unit else None
    with_unit = []
    for m in measured_in(user_text):
        if _matches(m, x, pu) and m["unit"] is not None and m["span"] not in with_unit:
            with_unit.append(m["span"])
    pool = with_unit if len(with_unit) == 1 else (matches if not with_unit else with_unit)
    return pool[0] if len(pool) == 1 else None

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

def _field_unit(field: str, user_units):
    if user_units and field in user_units:
        return user_units[field]
    return unit_from_field_suffix(field)

def check_grounding(args: dict, quotes, user_text: str, user_fields: list[str], user_units=None):
    """Return an error dict or None. `quotes` is the `_user_quote` object (or None)."""
    for f in user_fields:
        if f not in args:
            continue
        v = args[f]
        raw_q = (quotes or {}).get(f) if isinstance(quotes, dict) else None
        pieces = quote_pieces(raw_q) if raw_q is not None else []
        unit = _field_unit(f, user_units)
        if not pieces:
            return _fail(f, "missing_quote", v, raw_q, user_text, unit)
        for p in pieces:
            if squash(p) not in squash(user_text):
                return _fail(f, "quote_not_in_user_text", v, p, user_text, unit)
        xs = _numeric_values(v)
        if xs is not None:
            joined = " ".join(pieces)
            for x in xs:
                if not quote_states_number(joined, x, unit):
                    return _fail(f, "number_not_in_quote", v, raw_q, user_text, unit, missing=x)
    return None

def _fail(field, reason, value, quote, user_text, unit, missing=None):
    err = {"field": field, "reason": reason, "value": value, "quote": quote}
    if missing is not None:
        err["missing"] = missing
    xs = _numeric_values(value) or ([] if missing is None else [missing])
    suggested = None
    if len(xs) == 1:
        suggested = unique_source_span(user_text, xs[0], unit)
    elif len(xs) > 1:
        spans = [unique_source_span(user_text, x, unit) for x in xs]
        if all(spans):
            suggested = spans
    if suggested is not None:
        err["remediation"] = [{
            "id": "replace_quote_with_source_span",
            "kind": "modify_input",
            "description": f"把 _user_quote.{field} 改写为用户原话中与该数值（含单位换算）相符的片段（无损）",
            "confidence": "high",
            "requires_user_confirmation": False,
            "patch": [{"op": "replace", "path": f"/_user_quote/{field}", "value": suggested}],
        }]
        err["suggested_quote"] = suggested
    else:
        cands = candidate_source_spans(user_text, unit)
        if cands:
            err["candidate_spans"] = cands
    return err
