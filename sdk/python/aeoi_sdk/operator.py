"""Writing an operator: the manifest it publishes and the envelope it returns.

An operator declares its contract once (`Manifest`) and implements one method, `compute`.
The SDK does the rest: schema-shaped validation errors, hashing, the claim derived from the
postconditions, and the envelope. What the SDK deliberately does not do is decide whether your
result is good: `compute` returns the postcondition results and the SDK reports them as they are.
"""
from typing import Any

from . import envelope as env
from .errors import OperatorError
from .validate import validate_arguments

TOLERANCE_CLASSES = ("T0", "T1", "T2", "T3", "T4", "T5", "T6")
DETERMINISM = ("bitwise", "platform_bitwise", "tolerance", "seeded")


class Manifest:
    """The operator's contract (spec §2).

    `method_id` MUST carry your own implementation prefix, never `aeoi:` (MS-2).
    """

    def __init__(self, *, operator_id: str, version: str, title: str, description: str,
                 input_schema: dict, output_schema: dict, method_id: str, routine: str,
                 algorithm: str, references: list[dict], library: str, library_version: str,
                 license: str, preconditions: list[str], exactness: dict,
                 postconditions: list[str], determinism: str = "platform_bitwise",
                 tolerance_class: str = "T2", accuracy_grade: str = "U",
                 errors: list[str] | None = None, warnings: list[str] | None = None,
                 assumptions: list[dict] | None = None, coverage: dict | None = None,
                 not_for: list[str] | None = None, binding: str = "native"):
        if method_id.startswith("aeoi:"):
            raise ValueError("MS-2: the aeoi: method-id prefix belongs to the reference implementation")
        if tolerance_class not in TOLERANCE_CLASSES:
            raise ValueError(f"tolerance_class is one of {TOLERANCE_CLASSES}")
        if determinism not in DETERMINISM:
            raise ValueError(f"determinism is one of {DETERMINISM}")
        self.id = operator_id
        self.version = version
        self.title = title
        self.description = description
        self.input_schema = input_schema
        self.output_schema = output_schema
        self.method_id = method_id
        self.routine = routine
        self.algorithm = algorithm
        self.references = list(references)
        self.library = library
        self.library_version = library_version
        self.license = license
        self.binding = binding
        self.preconditions = list(preconditions)
        self.not_for = list(not_for or [])
        self.exactness = exactness
        self.postconditions = list(postconditions)
        self.determinism = determinism
        self.tolerance_class = tolerance_class
        self.accuracy_grade = accuracy_grade
        self.errors = list(errors or [])
        self.warnings = list(warnings or [])
        self.assumptions = list(assumptions or [])
        self.coverage = dict(coverage or {})

    def tool_name(self) -> str:
        """MCP tool name: the id with dots replaced, as §8.1 requires."""
        return self.id.replace(".", "_")

    def as_json(self) -> dict:
        """The manifest as published, in the shape of schemas/manifest.schema.json."""
        return {
            "spec": env.SPEC,
            "id": self.id,
            "version": self.version,
            "title": self.title,
            "description": self.description,
            "applicability": {"preconditions": self.preconditions,
                              **({"not_for": self.not_for} if self.not_for else {})},
            "provenance": {"algorithm": self.algorithm, "references": self.references,
                           "clean_room": {"declared": True}},
            "backend": {"library": self.library, "routine": self.routine,
                        "version": self.library_version, "binding": self.binding,
                        "license": self.license},
            "determinism": self.determinism,
            "tolerance_class": self.tolerance_class,
            "accuracy_grade": {"target": self.accuracy_grade, "current": self.accuracy_grade},
            "input_schema": self.input_schema,
            "output_schema": self.output_schema,
            "errors": self.errors,
            "warnings": self.warnings,
            "mcp": {"tool_name": self.tool_name()},
            "receipt": {
                "method_id": self.method_id,
                "assumptions": self.assumptions,
                # the manifest copy carries class and bound_kind only; `basis` is prose for the
                # receipt, which the envelope schema allows and the manifest schema does not
                "exactness": {k: v for k, v in self.exactness.items() if k in ("class", "bound_kind")},
                "postconditions": self.postconditions,
                **({"coverage": self.coverage} if self.coverage else {}),
            },
        }


class Result:
    """What `compute` returns.

    `checks` maps each declared postcondition to true, false or null (null only where the
    operator declares the check inapplicable). `sampled` names the checks that were evaluated
    on a sample, which caps the claim at `spot_checked` (E-12).
    """

    def __init__(self, *, output: dict, arrays: list[list[float]] | None = None,
                 scalars: Any = None, checks: dict[str, Any] | None = None,
                 sampled: set[str] | None = None, warnings: list[dict] | None = None,
                 grade: str | None = None, convergence: dict | None = None,
                 error_estimate: dict | None = None, residual: dict | None = None,
                 condition: dict | None = None):
        self.output = output
        self.arrays = arrays or []
        self.scalars = scalars
        self.checks = checks or {}
        self.sampled = sampled or set()
        self.warnings = warnings or []
        self.grade = grade
        self.convergence = convergence
        self.error_estimate = error_estimate
        self.residual = residual
        self.condition = condition


class Operator:
    """Subclass this, set `manifest`, and implement `compute`."""

    manifest: Manifest

    def compute(self, arguments: dict) -> Result:  # pragma: no cover - interface
        raise NotImplementedError

    # --- the SDK's part: turn compute() into an envelope ---------------------------------

    def call(self, arguments: dict, *, build: str, request_id: str | None = None) -> dict:
        m = self.manifest
        import time
        started = time.perf_counter()
        try:
            # F-3/F-4: validate against the declared schema before computing, and report the
            # offending leaf. MS-8 depends on this: a request field this implementation does not
            # support, such as exec.method_policy, MUST be rejected rather than ignored.
            validate_arguments(arguments, m.input_schema)
            res = self.compute(arguments)
        except OperatorError as e:
            return env.failure(operator_id=m.id, version=m.version, build=build,
                               err=e.payload, request_id=request_id)
        missing = [p for p in m.postconditions if p not in res.checks]
        checks = dict(res.checks)
        for p in missing:
            checks[p] = None
        claim = env.claim_for({k: checks[k] for k in m.postconditions}, res.sampled) if m.postconditions else "unchecked"
        failed = [p for p in m.postconditions if checks.get(p) is not True]
        warnings = list(res.warnings)
        if failed and claim != "unchecked":
            # E-13: say plainly which result fields the caller must not rely on.
            warnings.append({
                "code": "W.EVIDENCE.POSTCONDITION_FAILED",
                "message": "postconditions not satisfied: " + ", ".join(failed),
                "unreliable": ["/result"],
            })
        ih = env.input_hash(arguments)
        oh = env.output_hash_of(res.arrays, res.scalars)
        rec = env.receipt(
            method_id=m.method_id, routine=m.routine, provenance=m.algorithm,
            exactness=m.exactness, claim=claim,
            postconditions={k: checks[k] for k in m.postconditions}, failed=failed, build=build, platform_id="", input_hash=ih, output_hash=oh,
            assumptions=m.assumptions,
            coverage=m.coverage or None,
        )
        tr = env.trust(checks={k: checks[k] for k in m.postconditions} if m.postconditions else None,
                       grade=res.grade or m.accuracy_grade, sampled=res.sampled,
                       convergence=res.convergence, error_estimate=res.error_estimate,
                       residual=res.residual, condition=res.condition)
        return env.success(operator_id=m.id, version=m.version, build=build, result=res.output,
                           trust_block=tr, receipt_block=rec, determinism=m.determinism,
                           tolerance_class=m.tolerance_class, input_hash=ih, output_hash=oh,
                           warnings=warnings, request_id=request_id, started=started)
