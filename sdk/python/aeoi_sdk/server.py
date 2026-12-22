"""A minimal MCP server over stdio (spec §8.1 C-1 ... C-6, §8.6).

Line-delimited JSON-RPC 2.0 on stdin/stdout, which is what MCP stdio transport expects.
Operator errors come back as a normal tool result with `isError: true` and the envelope in
`structuredContent` (C-1); JSON-RPC errors are reserved for protocol problems, so an agent
never loses the remediation.
"""
import json
import sys
from typing import Iterable

from . import envelope as env
from .capabilities import Capabilities
from .operator import Operator

PROTOCOL_VERSIONS = ["2025-06-18", "2025-03-26", "2024-11-05"]


class Server:
    def __init__(self, operators: Iterable[Operator], *, name: str, version: str,
                 capabilities: Capabilities | None = None, build: str | None = None):
        self.ops = {op.manifest.tool_name(): op for op in operators}
        self.name = name
        self.version = version
        self.caps = capabilities or Capabilities()
        self.build = build or env.default_build(name, version)

    # --- JSON-RPC plumbing ---------------------------------------------------------------

    @staticmethod
    def _ok(mid, result):
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    @staticmethod
    def _err(mid, code, message):
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}

    def handle(self, msg: dict):
        mid = msg.get("id")
        method = msg.get("method", "")
        params = msg.get("params") or {}
        if mid is None:
            return None  # a notification needs no reply
        if method == "initialize":
            asked = params.get("protocolVersion", "")
            version = asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
            client = (params.get("capabilities") or {}).get("experimental", {}).get("aeoi")
            return self._ok(mid, {
                "protocolVersion": version,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"listChanged": False, "subscribe": False},
                    "experimental": {"aeoi": self.caps.negotiate(client)},  # NG-1, NG-3
                },
                "serverInfo": {"name": self.name, "version": self.version},
                "instructions": "Tools return AEOI envelopes in structuredContent. On status=error read "
                                "error.remediation before retrying; check trust and warnings before "
                                "relying on a result.",
            })
        if method == "ping":
            return self._ok(mid, {})
        if method == "tools/list":
            return self._ok(mid, {"tools": [self._tool(op) for op in self.ops.values()]})
        if method == "tools/call":
            return self._call(mid, params)
        if method == "resources/list":
            return self._ok(mid, {"resources": self._resources()})
        if method == "resources/read":
            return self._read(mid, params.get("uri", ""))
        return self._err(mid, -32601, f"Method not found: {method}")

    # --- MCP surfaces --------------------------------------------------------------------

    def _tool(self, op: Operator) -> dict:
        m = op.manifest
        return {
            "name": m.tool_name(),
            "title": m.title,
            "description": f"{m.description} Accuracy grade {m.accuracy_grade}; tolerance class "
                           f"{m.tolerance_class}; determinism {m.determinism}.",
            "inputSchema": m.input_schema,
            "annotations": {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False},
            "_meta": {"aeoi/id": m.id, "aeoi/version": m.version, "aeoi/spec": env.SPEC,
                      "aeoi/manifest": f"aeoi://operators/{m.id}/{m.version}/manifest"},
        }

    def _resources(self) -> list[dict]:
        out = [{"uri": "aeoi://operators", "name": "operators", "mimeType": "application/json"},
               {"uri": "aeoi://capabilities", "name": "capabilities", "mimeType": "application/json"}]
        for op in self.ops.values():
            m = op.manifest
            out.append({"uri": f"aeoi://operators/{m.id}/{m.version}/manifest", "name": m.id,
                        "mimeType": "application/json"})
        return out

    def _read(self, mid, uri: str):
        body = None
        if uri == "aeoi://capabilities":
            body = self.caps.declaration()  # NG-9: no `negotiated`, which belongs to a session
        elif uri == "aeoi://operators":
            body = {"spec": env.SPEC, "operators": [
                {"id": op.manifest.id, "version": op.manifest.version, "tool_name": name}
                for name, op in self.ops.items()]}
        elif uri.startswith("aeoi://operators/"):
            parts = uri[len("aeoi://operators/"):].split("/")
            if len(parts) == 3 and parts[2] == "manifest":
                for op in self.ops.values():
                    if op.manifest.id == parts[0] and op.manifest.version == parts[1]:
                        body = op.manifest.as_json()
        if body is None:
            return self._err(mid, -32002, f"Resource not found: {uri}")
        return self._ok(mid, {"contents": [{"uri": uri, "mimeType": "application/json",
                                            "text": json.dumps(body, ensure_ascii=False, indent=2)}]})

    def _call(self, mid, params: dict):
        name = params.get("name", "")
        op = self.ops.get(name)
        if op is None:
            return self._err(mid, -32602, f"Unknown tool: {name}")
        envelope = op.call(params.get("arguments") or {}, build=self.build)
        return self._ok(mid, {
            "content": [{"type": "text", "text": json.dumps(envelope, ensure_ascii=False)}],
            "structuredContent": envelope,
            "isError": envelope["status"] == "error",  # C-1: an operator error is a normal result
        })

    # --- loop ----------------------------------------------------------------------------

    def serve(self, stdin=None, stdout=None):
        stdin = stdin or sys.stdin
        stdout = stdout or sys.stdout
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                stdout.write(json.dumps(self._err(None, -32700, "Parse error")) + "\n")
                stdout.flush()
                continue
            reply = self.handle(msg)
            if reply is not None:
                stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
                stdout.flush()
