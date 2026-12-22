#!/usr/bin/env python3
"""Print server.json for the official MCP registry (spec 12.2 step 6, v0.4.9).

    python3 tools/write_server_json.py <tag> <sha256-of-aeoi.mcpb>

The registry stores metadata only; the package is the MCPB file of the GitHub Release for <tag>. Clients
check fileSha256 before installing. Published by .github/workflows/release.yml with GitHub OIDC.
"""
import json
import pathlib
import re
import sys

tag, sha = sys.argv[1], sys.argv[2]
m = re.fullmatch(r"v(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)", tag)
if not m or not re.fullmatch(r"[0-9a-f]{64}", sha):
    sys.exit(f"usage: write_server_json.py v<semver> <sha256>   (got {tag!r}, {sha!r})")
version = m.group(1)
# The tag drives the published version, so a stale rust/Cargo.toml would ship a manifest that
# disagrees with the binary it points at. v0.7.0 was tagged with Cargo still at 0.5.0; fail here instead.
_cargo = (pathlib.Path(__file__).resolve().parent.parent / "rust" / "Cargo.toml").read_text(encoding="utf-8")
_cm = re.search(r'^version\s*=\s*"([^"]+)"', _cargo, re.M)
if not _cm:
    sys.exit("rust/Cargo.toml: no workspace version found")
if _cm.group(1) != version:
    sys.exit(f"version mismatch: tag {tag} says {version}, rust/Cargo.toml says {_cm.group(1)}")
DESC_MAX = 100  # registry schema 2025-12-11
# Checked against the real value, not a copy of it: a stale literal would assert nothing.
DESC = "Engineering computation with evidence: 105 MATLAB-style operators, checked accuracy, receipts."
assert len(DESC) <= DESC_MAX, f"description is {len(DESC)} characters, limit {DESC_MAX}"
print(json.dumps({
    "$schema": "https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json",
    "name": "io.github.yuanqingfei/aeoi",
    "title": "AEOI engineering operators",
    "description": DESC,
    "version": version,
    "repository": {"url": "https://github.com/yuanqingfei/aeoi", "source": "github"},
    "packages": [{
        "registryType": "mcpb",
        "identifier": f"https://github.com/yuanqingfei/aeoi/releases/download/{tag}/aeoi.mcpb",
        "fileSha256": sha,
        "transport": {"type": "stdio"},
    }],
}, indent=2))
