// Replay-verify every published example envelope (produced natively, x86_64-linux) inside wasm (spec 4.3):
// usage: node verify_examples.mjs <pkg-node dir> <repo root> [report.json]
// Exit 1 unless every verdict is bitwise_match / tolerance_match / error_reproduced.
import { createRequire } from "module";
import { readdirSync, readFileSync, writeFileSync } from "fs";
const [pkg, root, out] = process.argv.slice(2);
const w = createRequire(import.meta.url)(`${pkg}/aeoi_wasm.js`);
const rows = [], counts = {};
for (const op of readdirSync(`${root}/examples`).sort()) {
  for (const f of readdirSync(`${root}/examples/${op}`).filter((f) => f.startsWith("request")).sort()) {
    const resp = f === "request.json" ? "response.success.json" : f === "request.error.json" ? "response.error.json" : "response." + f.slice(8);
    const v = JSON.parse(w.verify(op, readFileSync(`${root}/examples/${op}/${f}`, "utf8"), readFileSync(`${root}/examples/${op}/${resp}`, "utf8")));
    counts[v.verdict] = (counts[v.verdict] || 0) + 1;
    rows.push({ operator: op, request: f, verdict: v.verdict, max_rel_diff: v.max_rel_diff ?? null });
  }
}
// Exercise the exported composition entrypoint, including fail-closed behavior.
for (const [file, stop] of [["control.design.lqr/compose.step.json", false],
                            ["control.design.lqr/compose.units.json", false],
                            ["stats.doseresponse.bmd/compose.units.json", false],
                            ["pde.parabolic.pdepe/compose.blocked.json", true],
                            ["pde.parabolic.pdepe/compose.boundary.json", false]]) {
  const plan = JSON.parse(readFileSync(`${root}/examples/${file}`, "utf8"));
  const trace = JSON.parse(w.compose(JSON.stringify(plan)));
  if (stop) {
    if (trace.error?.code !== "unreliable_source" || trace.steps.length !== 1) throw Error(file);
  } else {
    if (trace.status !== "ok" || trace.steps.length !== 2 || !trace.chain) throw Error(file);
    const pinned = JSON.parse(w.compose(JSON.stringify({ ...plan, expected_chain: trace.chain })));
    if (pinned.status !== "ok" || pinned.chain !== trace.chain) throw Error(file);
  }
}
const report = { generated_by: "rust/aeoi-wasm/parity/verify_examples.mjs", platform: JSON.parse(w.info()).platform, node: process.version, counts, rows };
console.log(JSON.stringify({ ...report, rows: rows.length }, null, 1));
if (out) writeFileSync(out, JSON.stringify(report, null, 1) + "\n");
process.exit(rows.every((r) => ["bitwise_match", "tolerance_match", "error_reproduced"].includes(r.verdict)) ? 0 : 1);
