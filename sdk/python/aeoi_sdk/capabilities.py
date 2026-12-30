"""Capability negotiation (spec §8.6, NG-1 ... NG-9).

The server declares what it supports, the client declares what it understands, and the
negotiated intersection governs one session. Negotiation never changes a computed result
(NG-5); it states which optional request fields a client may send and which encoding the
server may choose on its own.
"""
from typing import Any

SPEC_IDS = ["aeoi/0.4"]
REQUEST_FEATURES = ["method_policy", "output_encoding_b64", "sparse", "units", "target_relative_error"]
ENVELOPE_FEATURES = ["method_selection", "composition", "units", "guards", "accuracy_assessment"]

# What a client that declared nothing may already rely on (NG-4).
BASELINE = {"spec": SPEC_IDS[0], "request": [], "envelope": [], "verifier": False}


class Capabilities:
    """A server's declaration. Pass the features your implementation actually supports."""

    def __init__(self, *, spec_ids=None, request=None, envelope=None, verifier=False):
        self.spec_ids = list(spec_ids or SPEC_IDS)
        self.request = [f for f in (request if request is not None else []) if f in REQUEST_FEATURES]
        self.envelope = [f for f in (envelope if envelope is not None else []) if f in ENVELOPE_FEATURES]
        self.verifier = bool(verifier)

    def declaration(self) -> dict:
        """The full declaration, without `negotiated`: what `aeoi://capabilities` serves (NG-9)."""
        return {"spec": list(self.spec_ids), "request": list(self.request),
                "envelope": list(self.envelope), "verifier": self.verifier}

    def negotiate(self, client: Any) -> dict:
        """The reply for `initialize`: the declaration plus the set in force for this session.

        `client` is `capabilities.experimental.aeoi` from the request, or None. Unknown feature
        ids in the client list are ignored rather than rejected (NG-2), and no overlap in `spec`
        leaves `negotiated.spec` null instead of failing the connection (NG-8).
        """
        out = self.declaration()
        if not isinstance(client, dict):
            out["negotiated"] = dict(BASELINE)  # NG-4
            return out
        wanted_spec = client.get("spec")
        if isinstance(wanted_spec, list):
            spec = next((s for s in wanted_spec if s in self.spec_ids), None)
        else:
            spec = self.spec_ids[0]
        out["negotiated"] = {
            "spec": spec,
            "request": _intersect(self.request, client.get("request")),
            "envelope": _intersect(self.envelope, client.get("envelope")),
            "verifier": self.verifier and bool(client.get("verifier", False)),
        }
        return out


def _intersect(offered: list[str], client: Any) -> list[str]:
    """Keep the server's declaration order (NG-3); ignore ids the server never offered (NG-2)."""
    if not isinstance(client, list):
        return []
    return [f for f in offered if f in client]
