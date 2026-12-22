#!/usr/bin/env python3
"""Run the two example operators as an MCP server over stdio.

    python3 sdk/python/examples/server.py

Point any MCP client at this command, or check it against the spec with

    python3 -I conformance/capability_check.py --impl "python3 sdk/python/examples/server.py"
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))   # the aeoi_sdk package
sys.path.insert(0, str(HERE))          # the example operators

from aeoi_sdk import Capabilities, Server  # noqa: E402
from minimal_op import VectorScale  # noqa: E402
from numeric_op import Solve2  # noqa: E402


def build_server() -> Server:
    # Declare only what this server really supports (NG-2): these two operators have one method
    # each and emit no optional envelope sections, so the lists stay short and honest.
    caps = Capabilities(request=[], envelope=[], verifier=False)
    return Server([VectorScale(), Solve2()], name="aeoi-sdk-demo", version="0.1.0", capabilities=caps)


if __name__ == "__main__":
    build_server().serve()
