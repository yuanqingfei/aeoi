"""Structured errors and remediation (spec §5.1, §5.2 X-5 ... X-8).

An AEOI error is data the caller can act on: a code in one of five categories, the JSON Pointer
to the offending input, and a remediation that is either a patch to apply or a question to ask.
"""
from typing import Any, Iterable

CATEGORIES = ("validation", "domain", "numerical", "resource", "internal")


def category_of(code: str) -> str:
    """`E.VALIDATION.SHAPE` -> `validation`. Raises for a code outside the five categories."""
    parts = code.split(".")
    if len(parts) < 3 or parts[0] != "E":
        raise ValueError(f"not an AEOI error code: {code!r}")
    cat = parts[1].lower()
    if cat not in CATEGORIES:
        raise ValueError(f"unknown error category in {code!r}; expected one of {CATEGORIES}")
    return cat


def patch(ops: Iterable[dict], description: str, *, rid: str = "fix", confirm: bool = False,
          confidence: str = "medium") -> dict:
    """A `modify_input` remediation carrying RFC 6902 operations.

    Set `confirm=True` when applying the patch would change the physical meaning of the request
    (X-6): the caller must then ask the user rather than retrying on its own.
    """
    ops = list(ops)
    for op in ops:
        if op.get("op") not in ("add", "remove", "replace"):
            raise ValueError("remediation patches use add, remove or replace only (X-7)")
    return {"id": rid, "kind": "modify_input", "description": description, "confidence": confidence,
            "requires_user_confirmation": confirm, "patch": ops}


def ask_user(question: str, *, rid: str = "ask") -> dict:
    """An `ask_user` remediation: the operator cannot choose for the caller."""
    return {"id": rid, "kind": "ask_user", "description": question, "requires_user_confirmation": True}


def error(code: str, message: str, *, path: str | None = None, details: dict | None = None,
          remediation: list[dict] | None = None, retryable: bool = False,
          agent_hint: str | None = None) -> dict:
    """Build the `error` object of an error envelope (§5.1).

    `path` goes into `details` as a JSON Pointer into the request, so a caller can show the user
    exactly which input was rejected instead of re-reading the whole request. `agent_hint` tells
    an agent what to do next; without one the caller is left guessing, so the schema requires it.
    """
    det = dict(details or {})
    if path is not None:
        det.setdefault("path", path)
    rem = list(remediation or [])
    if not rem:
        rem = [ask_user(f"{message}. How should this input be corrected?", rid="clarify")]
    return {
        "code": code,
        "category": category_of(code),
        "retryable": retryable,
        "message": message,
        "agent_hint": agent_hint or ("Apply the remediation patch and retry." if any(
            r["kind"] == "modify_input" for r in rem) else "Ask the user before retrying."),
        "details": det,
        "remediation": rem,
    }


class OperatorError(Exception):
    """Raise from an operator body to return an error envelope instead of a result."""

    def __init__(self, code: str, message: str, **kw):
        super().__init__(message)
        self.payload = error(code, message, **kw)
