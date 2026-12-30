"""AEOI SDK: build a conforming AEOI server in Python.

The SDK covers the plumbing every implementation needs — manifests, envelopes, receipts,
structured errors, hashing and capability negotiation — so that a new implementation can start
from its own numerics. It makes no numerical claims of its own: the operator decides what its
postconditions are and whether they hold, and the SDK reports that unchanged.

    from aeoi_sdk import Manifest, Operator, Result, Server

See sdk/python/README.md and the two examples next to it.
"""
from .accuracy import accuracy_assessment
from .capabilities import Capabilities
from .envelope import SPEC, claim_for, default_build
from .errors import OperatorError, ask_user, error, patch
from .operator import Manifest, Operator, Result
from .server import Server

__all__ = ["Capabilities", "Manifest", "Operator", "OperatorError", "Result", "Server", "SPEC",
           "accuracy_assessment", "ask_user", "claim_for", "default_build", "error", "patch"]
__version__ = "0.1.0"
