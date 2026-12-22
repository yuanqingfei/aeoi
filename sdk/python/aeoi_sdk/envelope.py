"""Envelopes, trust and receipts (spec §4.1 E-1 ... E-13, §4.3 R-1 ... R-4).

Every call returns the same envelope whether it succeeded or failed, so a caller always reads
the same fields. The claim is derived from the postconditions rather than chosen by the
operator: a result is `verified` only when every declared postcondition came out true and none
of them was checked on a sample (E-11, E-12).
"""
import platform
import sys
import time
from typing import Any

from . import jcs

SPEC = "aeoi/0.4"


def claim_for(checks: dict[str, Any], sampled: set[str] | None = None) -> str:
    """Derive the evidence claim from the postcondition results (E-11, E-12).

    `unchecked` when the operator declares no postconditions, `unverified` when any is false or
    missing, `spot_checked` when all hold but at least one was checked on a sample only, and
    `verified` when all hold on the whole result.
    """
    if not checks:
        return "unchecked"
    sampled = sampled or set()
    values = list(checks.values())
    if any(v is not True for v in values):
        return "unverified"
    return "spot_checked" if sampled & set(checks) else "verified"


def trust(*, checks: dict[str, Any] | None = None, grade: str = "U", sampled: set[str] | None = None,
          convergence: dict | None = None, error_estimate: dict | None = None,
          residual: dict | None = None, condition: dict | None = None) -> dict:
    """Build the `trust` block. `grade` is the operator's accuracy grade (A, B, C or U)."""
    if grade not in ("A", "B", "C", "U"):
        raise ValueError("accuracy_grade is A, B, C or U")
    out = {
        "convergence": convergence or {"applicable": False},
        "error_estimate": error_estimate,
        "accuracy_grade": grade,
    }
    if checks is not None:
        out["checks"] = checks
    if residual is not None:
        out["residual"] = residual
    if condition is not None:
        out["condition"] = condition
    return out


def receipt(*, method_id: str, routine: str, provenance: str, exactness: dict,
            claim: str, postconditions: dict[str, Any], failed: list[str],
            build: str, platform_id: str, input_hash: str, output_hash: str,
            assumptions: list[dict] | None = None, request_hash: str | None = None,
            coverage: dict | None = None, guards: list[str] | None = None) -> dict:
    """Build the receipt (R-1 ... R-4): what was computed, under what assumptions, and how to replay it."""
    # `postconditions` maps each declared check to its result, so a reader of the receipt alone
    # sees what was checked and how it came out (R-2).
    evidence: dict[str, Any] = {"claim": claim, "postconditions": dict(postconditions), "failed": failed}
    if coverage:
        evidence["coverage"] = coverage
    if guards:
        evidence["guards"] = guards
    return {
        "format": "aeoi-receipt/1",
        "method": {"id": method_id, "routine": routine, "provenance": provenance},
        "assumptions": assumptions or [],
        "exactness": exactness,
        "evidence": evidence,
        "fingerprint": {
            "request": request_hash or input_hash,
            "result": output_hash,
            "output_hash": output_hash,
            "scheme": "sha256-jcs/1",
        },
        "replay": {"build": build, "platform": platform_id},
    }


def default_build(name: str, version: str) -> str:
    """A build string identifying the implementation and its interpreter (P-1)."""
    return f"{name} {version} python-{platform.python_version()}-{sys.platform}"


def success(*, operator_id: str, version: str, build: str, result: Any, trust_block: dict,
            receipt_block: dict, determinism: str, tolerance_class: str,
            input_hash: str, output_hash: str, warnings: list[dict] | None = None,
            request_id: str | None = None, started: float | None = None) -> dict:
    """A success envelope. `result` is the operator's output object."""
    env = {
        "spec": SPEC,
        "status": "ok",
        "operator": {"id": operator_id, "version": version, "build": build},
        "request_id": request_id,
        "result": result,
        "trust": trust_block,
        "warnings": warnings or [],
        "error": None,
        "reproducibility": {
            "determinism": determinism,
            "tolerance_class": tolerance_class,
            "input_hash": input_hash,
            "output_hash": output_hash,
            "platform": f"{platform.machine()}-{sys.platform}",
        },
        "receipt": receipt_block,
        "dry_run": False,
    }
    if started is not None:
        env["timing"] = {"wall_ms": round((time.perf_counter() - started) * 1000, 3)}
    return env


def failure(*, operator_id: str, version: str, build: str, err: dict,
            request_id: str | None = None) -> dict:
    """An error envelope: same shape, `result` null, `error` carrying the code and remediation (E-2)."""
    return {
        "spec": SPEC,
        "status": "error",
        "operator": {"id": operator_id, "version": version, "build": build},
        "request_id": request_id,
        "result": None,
        "trust": None,
        "warnings": [],
        "error": err,
        "reproducibility": None,
        "receipt": None,
        "dry_run": False,
    }


def input_hash(arguments: dict) -> str:
    """Hash of the request without `exec` (P-2): execution options do not change the question."""
    return jcs.digest({k: v for k, v in arguments.items() if k != "exec"})


def output_hash_of(arrays: list[list[float]], scalars: Any = None) -> str:
    """Hash of the numeric result, independent of the encoding used on the wire (§3.7)."""
    flat: list[float] = []
    for a in arrays:
        flat.extend(a)
    if scalars is None:
        return jcs.array_digest(flat)
    return jcs.digest({"arrays": jcs.array_digest(flat), "scalars": scalars})
