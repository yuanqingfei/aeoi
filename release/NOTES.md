AEOI reference implementation: an MCP server for engineering computation whose results carry accuracy, post-condition checks and replayable receipts. v0.8.0 has 105 operators covering the 115 most common MATLAB functions of the target list (control, signal processing, linear algebra, optimization, fitting, calculus, ODEs and PDEs, statistics and dose-response).

**Upgrade recommended.** v0.7.0 could report an unstable system as stable, sometimes without a warning, when its poles lie extremely close to the stability boundary. Poles, step, step info, lsim, impulse and controllability analysis now decide strict stability by exact proof and say so when they have none.

Also new: an optional accuracy target (`target_relative_error`) on seven operators, answered with satisfied, violated or inconclusive; multi-step plans stop before using a result shown to miss its target and list every step's warnings at the top; an opt-in exact fallback for overdetermined systems. Operator versions changed, so receipts and composition chains recorded with v0.7.0 may need to be recorded again.

Full list of changes: [`CHANGELOG.md`](https://github.com/yuanqingfei/aeoi/blob/main/CHANGELOG.md). Reference values come from python-control, numpy, scipy and mpmath, not from MATLAB.

## Install

**Claude Desktop (macOS, Windows)**: download `aeoi.mcpb` and double-click it. If nothing happens, open Settings → Desktop app → Extensions ("Manage") → Advanced settings → Install Extension… and pick the file (older layout: Settings → Extensions; not the Plugins page), or drag the file onto the Claude Desktop window. It adds the AEOI tools to Claude; nothing else changes and you can disable it at any time.

**Any MCP client** (Claude Code, Cursor, VS Code, …): download the archive for your platform, unpack it, and register the `aeoi-mcp` binary as a stdio server, for example

```bash
claude mcp add aeoi -- /path/to/aeoi-mcp
```

**Without an LLM**: `aeoi-call <operator-id> request.json` prints the result envelope; `aeoi-call verify …` replays a receipt.

| Archive | Platform |
|---|---|
| `aeoi-linux-x86_64.tar.gz`, `aeoi-linux-aarch64.tar.gz` | Linux (static, any distribution) |
| `aeoi-macos-arm64.tar.gz`, `aeoi-macos-x86_64.tar.gz` | macOS |
| `aeoi-windows-x86_64.zip` | Windows |

The same request gives the same bits on every platform (spec 2.1 M-7a): the release CI compared the `output_hash` of every golden request across them. `conformance-<platform>.json` are the conformance reports of each binary. Check downloads with `SHA256SUMS` or `gh attestation verify <file> --repo yuanqingfei/aeoi`.

The binaries are not code-signed yet; macOS may ask you to allow `aeoi-mcp` the first time it runs from a downloaded archive.
