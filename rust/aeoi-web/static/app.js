// AEOI × LLM test bench — plain JS, no build step.
"use strict";
const i18n = (k, v) => (window.AEOI_I18N ? window.AEOI_I18N.t(k, v) : k);
const uiLang = () => (window.AEOI_I18N ? window.AEOI_I18N.lang() : "zh");
const opText = (s) => (window.AEOI_I18N ? window.AEOI_I18N.opText(s) : String(s ?? ""));
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const fmtMs = (ms) => (ms >= 1000 ? (ms / 1000).toFixed(2) + " s" : ms.toFixed(ms < 10 ? 2 : 0) + " ms");
let sessionId = newSession();
let busy = false;
let plotSeq = 0;

// ---------------------------------------------------------------- backends
// The same page runs against the local axum server (aeoi-web: /api/*, SSE) or, on GitHub Pages,
// against an in-browser backend (pages/browser.js: operators in WebAssembly, LLM called directly
// with the visitor's own key). The browser backend publishes itself as window.AEOI_BACKEND_READY.
const serverBackend = {
  kind: "server",
  config: () => fetch("/api/config?lang=" + encodeURIComponent(uiLang())).then((r) => r.json()),
  tools: () => fetch("/api/tools").then((r) => r.json()),
  verify: (tool, args, envelope) => fetch("/api/verify", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ tool, args, envelope }) }).then((r) => r.json()),
  call: (tool, args) => fetch("/api/call", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ tool, args }) }).then((r) => r.json()),
  reset: (sid) => fetch("/api/reset", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ session_id: sid }) }),
  async chat(req, onEvent) {
    const resp = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(req) });
    if (!resp.ok) { const e = await resp.json().catch(() => ({})); throw new Error(e.error || resp.statusText); }
    const reader = resp.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf("\n\n")) >= 0) {
        const chunk = buf.slice(0, i); buf = buf.slice(i + 2);
        const data = chunk.split("\n").filter((l) => l.startsWith("data:")).map((l) => l.slice(5).replace(/^ /, "")).join("\n");
        if (data) onEvent(JSON.parse(data));
      }
    }
  },
};
let B = serverBackend;

function newSession() { return "s-" + Math.random().toString(36).slice(2) + Date.now().toString(36); }

function examples() { return window.AEOI_I18N ? window.AEOI_I18N.examples() : []; }

// ---------------------------------------------------------------- minimal markdown
function md(text) {
  const math = [];
  text = extractMath(String(text ?? ""), (src, display) => { math.push(tex(src.trim(), display)); return `\u0000M${math.length - 1}\u0000`; });
  const lines = esc(text).split(/\n/);
  let html = "", inList = false, inCode = false;
  for (let l of lines) {
    if (l.trim().startsWith("```")) { html += inCode ? "</pre>" : "<pre>"; inCode = !inCode; continue; }
    if (inCode) { html += l + "\n"; continue; }
    l = l.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>");
    const li = l.match(/^\s*(?:[-*]|\d+\.)\s+(.*)$/);
    if (li) { if (!inList) { html += "<ul>"; inList = true; } html += "<li>" + li[1] + "</li>"; continue; }
    if (inList) { html += "</ul>"; inList = false; }
    const h = l.match(/^(#{1,4})\s+(.*)$/);
    if (h) { html += `<div><b>${h[2]}</b></div>`; continue; }
    html += l.trim() === "" ? "<div style='height:6px'></div>" : `<div>${l}</div>`;
  }
  if (inList) html += "</ul>";
  if (inCode) html += "</pre>";
  return html.replace(/\u0000M(\d+)\u0000/g, (_, i) => math[+i]);
}

// ---------------------------------------------------------------- chat
function addMsg(kind, html, meta) {
  const d = document.createElement("div");
  d.className = "msg " + kind;
  d.innerHTML = html + (meta ? `<div class="meta">${meta}</div>` : "");
  $("#chat").appendChild(d);
  $("#chat").scrollTop = 1e9;
  return d;
}

function currentModel() { return $("#model-custom").value.trim() || $("#model").value; }

async function send(text) {
  if (busy || !text.trim()) return;
  busy = true; $("#send").disabled = true;
  addMsg("user", md(text));
  const pending = addMsg("bot", '<span class="spinner"></span> ' + i18n("chat.thinking"));
  const traceHeader = document.createElement("div");
  traceHeader.className = "muted";
  traceHeader.style.margin = "14px 0 6px";
  traceHeader.textContent = i18n("trace.question", { q: text.slice(0, 80) });
  const trace = $("#trace");
  if (trace.querySelector("p.muted")) trace.innerHTML = "";
  trace.appendChild(traceHeader);
  const t0 = performance.now();
  let tokens = 0, toolsN = 0, gotFinal = false;
  const toolSteps = [];
  try {
    const selectTools = !$("#select-tools") || $("#select-tools").checked;
    await B.chat({ session_id: sessionId, model: currentModel(), message: text, max_steps: +$("#max-steps").value || 8, select_tools: selectTools, lang: uiLang() }, (ev) => {
      if (ev.type === "thinking") pending.innerHTML = `<span class="spinner"></span> ${i18n("chat.stepWait", { step: ev.step })}`;
      else if (ev.type === "model") { tokens += ev.turn.usage.total_tokens || 0; renderModelTurn(ev.turn); if (ev.turn.tool_calls.length) pending.innerHTML = `<span class="spinner"></span> ${i18n("chat.calling", { names: ev.turn.tool_calls.map(esc).join(", ") })}`; }
      else if (ev.type === "tool") { toolsN++; renderTool(ev.step); toolSteps.push(ev.step); }
      else if (ev.type === "nudge") { $("#trace").insertAdjacentHTML("beforeend", nudgeCard(ev)); }
      else if (ev.type === "tools_selected" || ev.type === "tools_loaded") { $("#trace").insertAdjacentHTML("beforeend", toolsCard(ev)); }
      else if (ev.type === "final") { gotFinal = true; pending.innerHTML = md(ev.text || i18n("chat.noText")) + toolResultsBlock(toolSteps); }
      else if (ev.type === "error") { pending.className = "msg err"; pending.innerHTML = i18n("chat.modelFail", { msg: esc(ev.message) }); gotFinal = true; }
      else if (ev.type === "stopped") { pending.className = "msg err"; pending.innerHTML = i18n("chat.maxSteps", { n: ev.max_steps }); gotFinal = true; }
      else if (ev.type === "done") {
        const meta = i18n("chat.meta", { model: currentModel(), tools: toolsN, corr: ev.self_corrections, tokens: tokens || "?", sec: ((performance.now() - t0) / 1000).toFixed(1) });
        pending.insertAdjacentHTML("beforeend", `<div class="meta">${esc(meta)}</div>`);
      }
      $("#trace-col .tab.active").scrollTop = 1e9;
    });
    if (!gotFinal) pending.innerHTML = i18n("chat.ended");
  } catch (e) {
    pending.className = "msg err"; pending.textContent = i18n("chat.reqFail", { msg: e.message });
  } finally { busy = false; $("#send").disabled = false; $("#chat").scrollTop = 1e9; }
}

// A model turn with neither text nor a call. MALFORMED_FUNCTION_CALL is the provider saying the model wrote a call
// that is not valid function-call syntax (often call:name{...} instead of JSON): a model-side formatting slip,
// not an AEOI error; the bench re-prompts once or twice.
function nudgeCard(ev) {
  const malformed = /MALFORMED_FUNCTION_CALL/.test(ev.reason || "");
  const head = malformed ? i18n("nudge.malformed") : i18n("nudge.empty");
  const why = malformed
    ? i18n("nudge.malformedWhy")
    : i18n("nudge.emptyWhy");
  return `<div class="card"><h4><span class="badge warn">${i18n("nudge.retry")}</span> ${i18n("nudge.step", { step: ev.step, head })}</h4><div class="muted">${esc(why)}<br>${i18n("nudge.reason")}<code>${esc(ev.reason || "")}</code></div></div>`;
}
const groupTitle = (g) => i18n("group." + g) !== "group." + g ? i18n("group." + g) : g;
// Which tool groups the model was given (aeoi_bridge::select): fewer declarations, fewer tokens per step.
function toolsCard(ev) {
  const names = (ev.groups || []).map((g) => groupTitle(g)).join(uiLang()==="en"?", ": "、");
  if (ev.type === "tools_loaded") {
    const added = (ev.loaded || []).map((g) => groupTitle(g)).join(uiLang()==="en"?", ": "、") || i18n("tools.none");
    return `<div class="card"><h4><span class="badge">${i18n("tools.loaded")}</span> ${i18n("tools.loadedHead", { step: ev.step, added: esc(added) })}</h4><div class="muted">${i18n("tools.now", { count: ev.count, total: ev.total, names: esc(names) })}</div></div>`;
  }
  const text = ev.all
    ? i18n("tools.all", { total: ev.total, why: $("#select-tools") && !$("#select-tools").checked ? i18n("tools.all.off") : i18n("tools.all.unknown") })
    : i18n("tools.some", { count: ev.count, total: ev.total, names });
  return `<div class="muted" style="margin:2px 0 8px">${esc(text)}</div>`;
}

// ---------------------------------------------------------------- math display (vendored KaTeX)
// Numbers are shown the way MATLAB's `format short` / `format long` shows them; matrices are typeset
// with KaTeX (vendor/katex-0.16.47, MIT) so a result reads like the matrix on paper. Display only:
// the operators, the envelopes and the tool declarations are unchanged.
let numFormat = (() => { try { return localStorage.getItem("aeoi.format") === "long" ? "long" : "short"; } catch { return "short"; } })();
const MAX_TEX_ENTRIES = 400, MAX_TEX_COLS = 16, MAX_TEX_ROWS = 30;

function padExp(s) { return s.replace(/e([+-])(\d)$/, "e$10$2"); }
function fmtNum(x, asInt) {
  if (typeof x === "string") return x === "Inf" ? "Inf" : x === "-Inf" ? "-Inf" : x;
  if (typeof x !== "number") return String(x);
  if (Number.isNaN(x)) return "NaN";
  if (!Number.isFinite(x)) return x > 0 ? "Inf" : "-Inf";
  if (asInt && Number.isInteger(x) && Math.abs(x) < 1e15) return String(x);
  const a = Math.abs(x), long = numFormat === "long";
  if (x === 0) return long ? "0" : "0";
  if (a >= 1e-3 && a < 1e5) return x.toFixed(long ? Math.max(0, 15 - Math.floor(Math.log10(a))) : 4);
  return padExp(x.toExponential(long ? 15 : 4));
}
function texNum(s) {
  // s: formatted number text; exponents and NaN / Inf are set upright, a minus sign as a real minus
  if (s === "NaN") return "\\text{NaN}";
  if (s === "Inf") return "\\infty";
  if (s === "-Inf") return "-\\infty";
  if (/e/.test(s)) { const [m, e] = s.split("e"); return `${m}\\text{e}${e.replace("+", "{+}")}`; }
  return s;
}
// AEOI Matrix ({dtype, shape, data}) → {r, c, cells: [[text]], complex}
function matOf(m) {
  if (!m || typeof m !== "object" || !Array.isArray(m.data) || !Array.isArray(m.shape)) return null;
  const sh = m.shape;
  if (sh.length > 2) return null;
  const [r, c] = sh.length === 0 ? [1, 1] : sh.length === 1 ? [1, sh[0]] : sh;
  const d = m.data;
  if (d.length !== r * c) return null;
  // complex with every imaginary part zero is shown as real (MATLAB does the same)
  const cplx = d.some((v) => Array.isArray(v) && numv(v[1]) !== 0);
  const asInt = !cplx && d.every((v) => { const x = Array.isArray(v) ? v[0] : v; return typeof x !== "number" || Number.isInteger(x); });
  const one = (v) => {
    if (Array.isArray(v) && !cplx) v = v[0];
    if (Array.isArray(v)) {
      const re = fmtNum(v[0], asInt), im = v[1];
      const ims = fmtNum(Math.abs(im), false);
      return `${re} ${im < 0 || Object.is(im, -0) ? "-" : "+"} ${ims}i`;
    }
    return fmtNum(v, asInt);
  };
  const cells = [];
  for (let i = 0; i < r; i++) cells.push(d.slice(i * c, i * c + c).map(one));
  return { r, c, cells, complex: cplx };
}
function tex(src, display) {
  if (window.katex) {
    try { return window.katex.renderToString(src, { displayMode: !!display, throwOnError: false, output: "html", strict: false }); } catch { /* fall through */ }
  }
  return `<code>${esc(src)}</code>`;
}
function texCell(s) {
  const m = s.match(/^(\S+) ([+-]) (\S+)i$/);
  if (m) return `${texNum(m[1])} ${m[2]} ${texNum(m[3])}\\,i`;
  return texNum(s);
}
function matTex(mm) {
  if (mm.r === 1 && mm.c === 1) return texCell(mm.cells[0][0]);
  return "\\begin{bmatrix}" + mm.cells.map((row) => row.map(texCell).join(" & ")).join(" \\\\ ") + "\\end{bmatrix}";
}
// HTML for an AEOI Matrix: typeset when small, a bracketed scrolling grid when large.
function matHtml(m, name) {
  const mm = matOf(m);
  if (!mm) return null;
  const label = name ? `${name} = ` : "";
  if (texable(mm)) return `<span class="mat">${tex((name ? texName(name) + " = " : "") + matTex(mm), false)}</span>`;
  const rows = mm.cells.slice(0, 60).map((row) => `<tr>${row.slice(0, 40).map((v) => `<td>${esc(v)}</td>`).join("")}${mm.c > 40 ? "<td>…</td>" : ""}</tr>`).join("");
  return `<div class="bigmat"><span class="muted">${esc(label)}[${mm.r}×${mm.c}]${mm.r > 60 || mm.c > 40 ? i18n("mat.truncated") : ""}</span><table>${rows}</table></div>`;
}
function texable(mm) { return mm.r * mm.c <= MAX_TEX_ENTRIES && mm.c <= MAX_TEX_COLS && mm.r <= MAX_TEX_ROWS; }
function isSmallMat(m) { const mm = matOf(m); return !!mm && texable(mm); }
function texName(n) { return /^[A-Za-z]\w*$/.test(n) ? (n.length === 1 ? n : `\\mathrm{${n.replace(/_/g, "\\_")}}`) : `\\text{${n}}`; }
function scalarHtml(v) { return typeof v === "number" || v === "NaN" || v === "Inf" || v === "-Inf" ? `<span class="num">${esc(fmtNum(v, true))}</span>` : null; }

// Elements that show numbers are re-rendered when the format changes (format short / long).
const formatHosts = new Map();
let hostSeq = 0;
function formatHost(render) {
  const id = "fh" + (++hostSeq);
  formatHosts.set(id, render);
  return `<div class="fmt-host" data-fh="${id}">${render()}</div>`;
}
function setFormat(f) {
  numFormat = f === "long" ? "long" : "short";
  try { localStorage.setItem("aeoi.format", numFormat); } catch { /* storage disabled */ }
  const sel = $("#num-format"); if (sel) sel.value = numFormat;
  document.querySelectorAll(".fmt-host").forEach((el) => { const r = formatHosts.get(el.dataset.fh); if (r) el.innerHTML = r(); });
}

// Math in model text: $$…$$, \[…\], \(…\), $…$ (not inside ``` blocks or `inline code`).
function extractMath(text, keep) {
  return text.split(/(```[\s\S]*?```|`[^`\n]+`)/).map((seg, i) => i % 2 ? seg : seg
    .replace(/\$\$([\s\S]+?)\$\$/g, (_, s) => keep(s, true))
    .replace(/\\\[([\s\S]+?)\\\]/g, (_, s) => keep(s, true))
    .replace(/\\\(([\s\S]+?)\\\)/g, (_, s) => keep(s, false))
    .replace(/(^|[^\\$\w])\$([^\s$](?:[^$\n]*?[^\s$\\])?)\$(?![\w$])/g, (m, pre, s) => pre + keep(s, false))).join("");
}

// ---------------------------------------------------------------- MATLAB-style input (direct mode and preview)
// A small MATLAB subset: matrix literals, variables, ranges a:s:b, + - * / ^ .* ./ .^ ' \, and
// function calls. Arithmetic on literals runs in the page (plain IEEE doubles, like MATLAB);
// every named numerical function is an AEOI tool call, shown in the trace with its receipt.
class MErr extends Error {}
function mlex(src) {
  const t = [];
  let i = 0, br = 0, par = [];
  const prevVal = () => { const p = t[t.length - 1]; return p && (p.k === "num" || p.k === "id" || p.v === ")" || p.v === "]" || p.v === "'" || p.k === "str"); };
  while (i < src.length) {
    const ch = src[i];
    if (ch === "%") break;
    if (ch === " " || ch === "\t") {
      let j = i; while (j < src.length && (src[j] === " " || src[j] === "\t")) j++;
      if (br > 0 && par[par.length - 1] === "[") t.push({ k: "sp" });
      i = j; continue;
    }
    if (/[0-9.]/.test(ch) && (/[0-9]/.test(ch) || /[0-9]/.test(src[i + 1] || ""))) {
      const m = src.slice(i).match(/^(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?/);
      t.push({ k: "num", v: parseFloat(m[0]) }); i += m[0].length;
      if (src[i] === "i" || src[i] === "j") { if (!/\w/.test(src[i + 1] || "")) { t[t.length - 1].imag = true; i++; } }
      continue;
    }
    if (/[A-Za-z_]/.test(ch)) { const m = src.slice(i).match(/^[A-Za-z_]\w*/); t.push({ k: "id", v: m[0] }); i += m[0].length; continue; }
    if (ch === "'" || ch === '"') {
      if (ch === "'" && prevVal() && t[t.length - 1].k !== "sp") { t.push({ k: "op", v: "'" }); i++; continue; }
      const j = src.indexOf(ch, i + 1); if (j < 0) throw new MErr(i18n("m.unclosedStr"));
      t.push({ k: "str", v: src.slice(i + 1, j) }); i = j + 1; continue;
    }
    const two = src.slice(i, i + 2);
    if ([".*", "./", ".^", ".'", "==", "~=", "<=", ">="].includes(two)) { t.push({ k: "op", v: two }); i += 2; continue; }
    if ("+-*/\\^()[],;=:<>{}".includes(ch)) {
      if (ch === "[" || ch === "(" || ch === "{") { par.push(ch === "{" ? "[" : ch); if (ch !== "(") br++; }
      if (ch === "]" || ch === ")" || ch === "}") { const o = par.pop(); if (o === "[") br--; }
      t.push({ k: "op", v: ch === "{" ? "[" : ch === "}" ? "]" : ch }); i++; continue;
    }
    throw new MErr(i18n("m.badChar", { ch }));
  }
  // inside [...]: whitespace separates elements, except around binary operators ("[1 - 2]" is one element,
  // "[1 -2]" two); drop the spaces that do not separate
  const out = [];
  for (let k = 0; k < t.length; k++) {
    const x = t[k];
    if (x.k !== "sp") { out.push(x); continue; }
    const p = out[out.length - 1], n = t[k + 1], n2 = t[k + 2];
    if (!p || !n || n.k === "sp") continue;
    const pv = p.k === "num" || p.k === "id" || p.k === "str" || p.v === ")" || p.v === "]" || p.v === "'";
    if (!pv) continue;
    if (n.k === "op" && [",", ";", "]", ")", "*", "/", "\\", "^", ".*", "./", ".^", "'", ":", "=", "==", "<", ">"].includes(n.v)) continue;
    if (n.k === "op" && (n.v === "+" || n.v === "-") && n2 && n2.k === "sp") continue;
    out.push({ k: "op", v: "," });
  }
  return out;
}

// values: {r, c, re: number[], im: number[] | null} (row-major) | {str} | {struct: {...}}
const M = {
  of: (r, c, re, im = null) => ({ r, c, re, im }),
  scalar: (x) => ({ r: 1, c: 1, re: [x], im: null }),
  isNum: (v) => v && Array.isArray(v.re),
};
function mParse(tokens) {
  let p = 0;
  const peek = () => tokens[p], next = () => tokens[p++];
  const isOp = (v) => peek() && peek().k === "op" && peek().v === v;
  const expect = (v) => { if (!isOp(v)) throw new MErr(i18n("m.expect", { v })); p++; };
  function statement() {
    // [a, b] = f(...)  |  name = expr  |  expr
    const save = p;
    if (isOp("[")) {
      p++;
      const names = [];
      while (peek() && peek().k === "id") { names.push(next().v); if (isOp(",")) p++; }
      if (isOp("]") && tokens[p + 1] && tokens[p + 1].v === "=" && names.length) { p += 2; return { assign: names, expr: expr() }; }
      p = save;
    }
    if (peek() && peek().k === "id" && tokens[p + 1] && tokens[p + 1].k === "op" && tokens[p + 1].v === "=") { const n = next().v; p++; return { assign: [n], expr: expr() }; }
    return { assign: null, expr: expr() };
  }
  function expr() { return range(); }
  function range() {
    const a = additive();
    if (isOp(":")) { p++; const b = additive(); if (isOp(":")) { p++; const c = additive(); return { op: "range", a, s: b, b: c }; } return { op: "range", a, s: null, b }; }
    return a;
  }
  function additive() { let l = mult(); while (isOp("+") || isOp("-")) { const o = next().v; l = { op: o, l, r: mult() }; } return l; }
  function mult() { let l = unary(); while (["*", "/", "\\", ".*", "./"].some(isOp)) { const o = next().v; l = { op: o, l, r: unary() }; } return l; }
  function unary() { if (isOp("-")) { p++; return { op: "neg", a: unary() }; } if (isOp("+")) { p++; return unary(); } return power(); }
  function power() { let b = postfix(); if (isOp("^") || isOp(".^")) { const o = next().v; return { op: o, l: b, r: unary() }; } return b; }
  function postfix() { let e = primary(); while (isOp("'") || isOp(".'")) { p++; e = { op: "'", a: e }; } return e; }
  function primary() {
    const t = next();
    if (!t) throw new MErr(i18n("m.incomplete"));
    if (t.k === "num") return { num: t.v, imag: !!t.imag };
    if (t.k === "str") return { str: t.v };
    if (t.k === "id") {
      if (isOp("(")) { p++; const args = []; if (!isOp(")")) { args.push(expr()); while (isOp(",")) { p++; args.push(expr()); } } expect(")"); return { call: t.v, args }; }
      return { id: t.v };
    }
    if (t.v === "(") { const e = expr(); expect(")"); return e; }
    if (t.v === "[") {
      const rows = [[]];
      while (!isOp("]")) {
        if (!peek()) throw new MErr(i18n("m.unclosedBr"));
        if (isOp(";")) { p++; rows.push([]); continue; }
        if (isOp(",")) { p++; continue; }
        rows[rows.length - 1].push(expr());
      }
      p++;
      return { mat: rows.filter((r, i) => r.length || i < rows.length - 1 || rows.length === 1) };
    }
    throw new MErr(i18n("m.unexpected", { v: t.v }));
  }
  const s = statement();
  if (p < tokens.length) throw new MErr(i18n("m.extra", { v: tokens[p].v ?? tokens[p].k }));
  return s;
}
// split a line at top-level ';' / ',' (outside brackets); ';' suppresses display like MATLAB
function mStatements(line) {
  const out = []; let depth = 0, cur = "", q = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === "%" && !q) break;
    if (ch === "'" && depth === 0 && !/[\w)\].']/.test(line[i - 1] || "")) q = !q;
    if (!q && "([{".includes(ch)) depth++;
    if (!q && ")]}".includes(ch)) depth--;
    if (!q && depth === 0 && (ch === ";" || ch === ",")) { if (cur.trim()) out.push({ src: cur, show: ch === "," }); cur = ""; continue; }
    cur += ch;
  }
  if (cur.trim()) out.push({ src: cur, show: true });
  return out;
}

// ---- local arithmetic (building inputs)
function bcast(a, b, f, what) {
  if (!M.isNum(a) || !M.isNum(b)) throw new MErr(i18n("m.needNum", { what }));
  if (a.im || b.im) throw new MErr(i18n("m.realOnly", { what }));
  const sa = a.r * a.c === 1, sb = b.r * b.c === 1;
  if (!sa && !sb && (a.r !== b.r || a.c !== b.c)) throw new MErr(i18n("m.dim", { what, a: a.r+"×"+a.c, b: b.r+"×"+b.c }));
  const r = sa ? b.r : a.r, c = sa ? b.c : a.c;
  const re = []; for (let k = 0; k < r * c; k++) re.push(f(sa ? a.re[0] : a.re[k], sb ? b.re[0] : b.re[k]));
  return M.of(r, c, re);
}
function matmul(a, b) {
  if (a.r * a.c === 1 || b.r * b.c === 1) return bcast(a, b, (x, y) => x * y, "*");
  if (a.im || b.im) throw new MErr(i18n("m.matmulReal"));
  if (a.c !== b.r) throw new MErr(i18n("m.matmulDim", { a: a.r+"×"+a.c, b: b.r+"×"+b.c }));
  const re = new Array(a.r * b.c).fill(0);
  for (let i = 0; i < a.r; i++) for (let j = 0; j < b.c; j++) { let s = 0; for (let k = 0; k < a.c; k++) s += a.re[i * a.c + k] * b.re[k * b.c + j]; re[i * b.c + j] = s; }
  return M.of(a.r, b.c, re);
}
function transpose(a) {
  const re = [], im = a.im ? [] : null;
  for (let j = 0; j < a.c; j++) for (let i = 0; i < a.r; i++) { re.push(a.re[i * a.c + j]); if (im) im.push(-a.im[i * a.c + j]); }
  return M.of(a.c, a.r, re, im);
}
function concat(rows) {
  const blockRows = rows.map((row) => {
    if (!row.length) return null;
    const h = row[0].r;
    for (const v of row) if (v.r !== h) throw new MErr(i18n("m.rowMismatch"));
    const c = row.reduce((s, v) => s + v.c, 0), re = [], anyIm = row.some((v) => v.im), im = anyIm ? [] : null;
    for (let i = 0; i < h; i++) for (const v of row) for (let j = 0; j < v.c; j++) { re.push(v.re[i * v.c + j]); if (im) im.push(v.im ? v.im[i * v.c + j] : 0); }
    return M.of(h, c, re, im);
  }).filter(Boolean);
  if (!blockRows.length) return M.of(0, 0, []);
  const c = blockRows[0].c;
  for (const b of blockRows) if (b.c !== c) throw new MErr(i18n("m.colMismatch", { cols: blockRows.map((b) => b.c).join(uiLang()==="en"?", ": "、") }));
  const anyIm = blockRows.some((b) => b.im);
  return M.of(blockRows.reduce((s, b) => s + b.r, 0), c, blockRows.flatMap((b) => b.re), anyIm ? blockRows.flatMap((b) => b.im || b.re.map(() => 0)) : null);
}
const ELEMENTWISE = { sqrt: Math.sqrt, exp: Math.exp, log: Math.log, log10: Math.log10, abs: Math.abs, sin: Math.sin, cos: Math.cos, tan: Math.tan, atan: Math.atan, asin: Math.asin, acos: Math.acos, sinh: Math.sinh, cosh: Math.cosh, tanh: Math.tanh, floor: Math.floor, ceil: Math.ceil, round: Math.round };
const CONSTS = { pi: Math.PI, e: Math.E, Inf: Infinity, inf: Infinity, NaN: NaN, nan: NaN, eps: 2 ** -52 };

// ---- AEOI encodings
function toAeoi(v, vector) {
  if (!M.isNum(v)) throw new MErr(i18n("m.needArr"));
  const shape = vector && (v.r === 1 || v.c === 1) ? [v.r * v.c] : [v.r, v.c];
  if (v.im) return { dtype: "c128", shape, data: v.re.map((x, k) => [x, v.im[k]]) };
  return { dtype: "f64", shape, data: v.re.map((x) => (Number.isFinite(x) ? x : Number.isNaN(x) ? "NaN" : x > 0 ? "Inf" : "-Inf")) };
}
const numv = (x) => (typeof x === "string" ? ({ NaN: NaN, Inf: Infinity, "-Inf": -Infinity }[x] ?? NaN) : x);
function fromAeoi(o, orient) {
  if (o === null || o === undefined) return null;
  if (typeof o === "number" || typeof o === "string" && ["NaN", "Inf", "-Inf"].includes(o)) return M.scalar(numv(o));
  if (typeof o === "boolean") return M.scalar(o ? 1 : 0);
  if (o && typeof o === "object" && "value" in o && "unit" in o) return fromAeoi(o.value, orient);
  if (Array.isArray(o) && o.every((x) => typeof x === "number")) return orient === "col" ? M.of(o.length, 1, o.slice()) : M.of(1, o.length, o.slice());
  if (!o || !Array.isArray(o.data)) return null;
  const sh = o.shape || [o.data.length];
  let [r, c] = sh.length === 0 ? [1, 1] : sh.length === 1 ? (orient === "col" ? [sh[0], 1] : [1, sh[0]]) : sh;
  const cplx = o.data.some((x) => Array.isArray(x) && numv(x[1]) !== 0);
  return M.of(r, c, o.data.map((x) => (Array.isArray(x) ? numv(x[0]) : numv(x))), cplx ? o.data.map((x) => (Array.isArray(x) ? numv(x[1]) : 0)) : null);
}
function diagM(v) { const n = v.r * v.c, re = new Array(n * n).fill(0); for (let i = 0; i < n; i++) re[i * n + i] = v.re[i]; let im = null; if (v.im) { im = new Array(n * n).fill(0); for (let i = 0; i < n; i++) im[i * n + i] = v.im[i]; } return M.of(n, n, re, im); }
const sval = (v, what) => { if (!M.isNum(v) || v.r * v.c !== 1) throw new MErr(i18n("m.needScalar", { what })); return v.re[0]; };
const strArg = (v) => (v && typeof v.str === "string" ? v.str : null);
function nameValue(args, from) {
  const o = {};
  for (let k = from; k + 1 < args.length; k += 2) { const n = strArg(args[k]); if (!n) throw new MErr(i18n("m.nameValue")); o[n.toLowerCase()] = args[k + 1]; }
  return o;
}

// MATLAB function → AEOI tool. build(args, nargout) → tool args; out(result, nargout) → output values.
const DIST = {
  norm: ["normal", ["mu", "sigma"]], t: ["t", ["nu"]], chi2: ["chi2", ["nu"]], f: ["f", ["nu1", "nu2"]], exp: ["exponential", ["mu"]],
  gam: ["gamma", ["a", "b"]], beta: ["beta", ["a", "b"]], bino: ["binomial", ["n", "p"]], poiss: ["poisson", ["lambda"]],
};
const FN = {
  inv: { tool: "linalg_matrix_inv", build: (a) => ({ A: toAeoi(a[0]) }), out: (r) => [fromAeoi(r.X)] },
  det: { tool: "linalg_matrix_det", build: (a) => ({ A: toAeoi(a[0]) }), out: (r) => [M.scalar(numv(r.det))] },
  eig: { tool: (a) => (a.length >= 2 ? "linalg_decomp_geig" : "linalg_decomp_eig"),
    build: (a, n) => (a.length >= 2 ? { A: toAeoi(a[0]), B: toAeoi(a[1]), vectors: n > 1 } : { A: toAeoi(a[0]), vectors: n > 1 }),
    out: (r, n) => (n > 1 ? [fromAeoi(r.vectors), diagM(fromAeoi(r.values, "col"))] : [fromAeoi(r.values, "col")]) },
  svd: { tool: "linalg_decomp_svd", build: (a, n) => ({ A: toAeoi(a[0]), mode: n > 1 ? (strArg(a[1]) === "econ" || strArg(a[1]) === "0" ? "thin" : "full") : "values" }),
    out: (r, n) => { const s = fromAeoi(r.s, "col"); if (n < 2) return [s]; const U = fromAeoi(r.U), V = fromAeoi(r.V); const S = M.of(U.c, V.c, new Array(U.c * V.c).fill(0)); for (let i = 0; i < Math.min(U.c, V.c, s.re.length); i++) S.re[i * V.c + i] = s.re[i]; return [U, S, V]; } },
  rank: { tool: "linalg_subspace_rank", build: (a) => ({ A: toAeoi(a[0]), ...(a[1] ? { tol: sval(a[1], "tol") } : {}) }), out: (r) => [M.scalar(r.rank)] },
  pinv: { tool: "linalg_matrix_pinv", build: (a) => ({ A: toAeoi(a[0]), ...(a[1] ? { tol: sval(a[1], "tol") } : {}) }), out: (r) => [fromAeoi(r.X)] },
  cond: { tool: "linalg_matrix_cond", build: (a) => ({ A: toAeoi(a[0]), ...(a[1] ? { p: pArg(a[1]) } : {}) }), out: (r) => [M.scalar(numv(r.cond))] },
  norm: { tool: "linalg_matrix_norm", build: (a) => ({ x: toAeoi(a[0], true), ...(a[1] ? { p: pArg(a[1]) } : {}) }), out: (r) => [M.scalar(numv(r.norm))] },
  chol: { tool: "linalg_decomp_chol", build: (a) => ({ A: toAeoi(a[0]) }), out: (r) => [fromAeoi(r.R)] },
  lu: { tool: "linalg_decomp_lu", build: (a) => ({ A: toAeoi(a[0]) }),
    out: (r, n) => { const L = fromAeoi(r.L), U = fromAeoi(r.U), m = r.perm.length, P = M.of(m, m, new Array(m * m).fill(0)); r.perm.forEach((j, i) => { P.re[i * m + j] = 1; }); return n >= 3 ? [L, U, P] : [matmul(transpose(P), L), U]; } },
  qr: { tool: "linalg_decomp_qr", build: (a) => ({ A: toAeoi(a[0]), mode: strArg(a[1]) === "econ" || (a[1] && M.isNum(a[1]) && a[1].re[0] === 0) ? "econ" : "full" }), out: (r, n) => (n > 1 ? [fromAeoi(r.Q), fromAeoi(r.R)] : [fromAeoi(r.R)]) },
  schur: { tool: "linalg_decomp_schur", build: (a) => ({ A: toAeoi(a[0]) }), out: (r, n) => (n > 1 ? [fromAeoi(r.U), fromAeoi(r.T)] : [fromAeoi(r.T)]) },
  expm: { tool: "linalg_func_expm", build: (a) => ({ A: toAeoi(a[0]) }), out: (r) => [fromAeoi(r.E)] },
  sqrtm: { tool: "linalg_func_sqrtm", build: (a) => ({ A: toAeoi(a[0]) }), out: (r) => [fromAeoi(r.X)] },
  logm: { tool: "linalg_func_logm", build: (a) => ({ A: toAeoi(a[0]) }), out: (r) => [fromAeoi(r.L)] },
  "\\": { tool: "linalg_system_solve", build: (a) => ({ A: toAeoi(a[0]), b: toAeoi(a[1], a[1].c === 1) }), out: (r) => [fromAeoi(r.x, "col")] },
  roots: { tool: "fit_poly_roots", build: (a) => ({ p: toAeoi(a[0], true) }), out: (r) => [fromAeoi(r.roots, "col")] },
  polyval: { tool: "fit_poly_polyval", build: (a) => ({ p: toAeoi(a[0], true), x: toAeoi(a[1], true) }), out: (r, n, a) => [reshapeLike(fromAeoi(r.y), a[1])] },
  polyfit: { tool: "fit_poly_polyfit", build: (a) => ({ x: toAeoi(a[0], true), y: toAeoi(a[1], true), degree: sval(a[2], "n") }), out: (r) => [fromAeoi(r.p)] },
  residue: { tool: "fit_poly_residue", build: (a) => ({ b: toAeoi(a[0], true), a: toAeoi(a[1], true) }),
    out: (r, n) => { const rr = fromAeoi(r.r, "col"), pp = fromAeoi(r.p, "col"), kk = fromAeoi(r.k); return n >= 3 ? [rr, pp, kk] : n === 2 ? [rr, pp] : [rr]; } },
  deconv: { tool: "fit_poly_deconv", build: (a) => ({ u: toAeoi(a[0], true), v: toAeoi(a[1], true) }),
    out: (r, n, a) => { const ori = a[0] && a[0].r > 1 && a[0].c === 1 ? "col" : "row"; const q = fromAeoi(r.q, ori), rem = fromAeoi(r.r, ori); return n > 1 ? [q, rem] : [q]; } },
  conv: { tool: "signal_filter_conv", build: (a) => ({ u: toAeoi(a[0], true), v: toAeoi(a[1], true), ...(strArg(a[2]) ? { shape: strArg(a[2]) } : {}) }), out: (r, n, a) => [a[0].c === 1 && a[0].r > 1 ? transpose(fromAeoi(r.c)) : fromAeoi(r.c)] },
  fft: { tool: "signal_spectral_fft", build: (a) => ({ x: toAeoi(a[0], true), sides: "two", ...(a[1] ? { n: sval(a[1], "n") } : {}) }), out: (r, n, a) => [reshapeLike(fromAeoi(r.X), a[0])] },
  ifft: { tool: "signal_spectral_fft", build: (a) => ({ x: toAeoi(a[0], true), direction: "inverse", sides: "two", ...(a[1] ? { n: sval(a[1], "n") } : {}) }), out: (r, n, a) => [reshapeLike(fromAeoi(r.X), a[0])] },
  fft2: { tool: "signal_spectral_fft", build: (a) => ({ x: toAeoi(a[0]), dimension: 2, ...(a[1] && a[2] ? { n2: [sval(a[1], "m"), sval(a[2], "n")] } : {}) }), out: (r) => [fromAeoi(r.X)] },
  ifft2: { tool: "signal_spectral_fft", build: (a) => ({ x: toAeoi(a[0]), dimension: 2, direction: "inverse", ...(a[1] && a[2] ? { n2: [sval(a[1], "m"), sval(a[2], "n")] } : {}) }), out: (r) => [fromAeoi(r.X)] },
  trapz: { tool: "calculus_quadrature_trapz", build: (a) => (a.length > 1 ? { x: toAeoi(a[0], true), y: toAeoi(a[1], true) } : { y: toAeoi(a[0], true), dx: 1 }), out: (r) => [fromAeoi(r.value)] },
  interp1: { tool: "interp_grid_interp1", build: (a) => ({ x: toAeoi(a[0], true), y: toAeoi(a[1], true), xq: toAeoi(a[2], true), ...(strArg(a[3]) ? { method: strArg(a[3]) } : {}), ...(strArg(a[4]) === "extrap" ? { extrapolation: "extrapolate" } : {}) }), out: (r, n, a) => [reshapeLike(fromAeoi(r.yq), a[2])] },
  spline: { tool: "interp_grid_spline", build: (a) => ({ x: toAeoi(a[0], true), y: toAeoi(a[1], true), ...(a[2] ? { xq: toAeoi(a[2], true) } : {}) }), out: (r, n, a) => [a[2] ? reshapeLike(fromAeoi(r.yq), a[2]) : fromAeoi(r.pp.coefs)] },
  pchip: { tool: "interp_grid_spline", build: (a) => ({ x: toAeoi(a[0], true), y: toAeoi(a[1], true), method: "pchip", ...(a[2] ? { xq: toAeoi(a[2], true) } : {}) }), out: (r, n, a) => [a[2] ? reshapeLike(fromAeoi(r.yq), a[2]) : fromAeoi(r.pp.coefs)] },
  makima: { tool: "interp_grid_spline", build: (a) => ({ x: toAeoi(a[0], true), y: toAeoi(a[1], true), method: "makima", ...(a[2] ? { xq: toAeoi(a[2], true) } : {}) }), out: (r, n, a) => [a[2] ? reshapeLike(fromAeoi(r.yq), a[2]) : fromAeoi(r.pp.coefs)] },
  cov: { tool: "stats_describe_cov", build: (a) => (a.length > 1 && M.isNum(a[1]) ? { x: toAeoi(a[0], true), y: toAeoi(a[1], true) } : { x: toAeoi(colIfRow(a[0])) }), out: (r) => [fromAeoi(r.matrix)] },
  corrcoef: { tool: "stats_describe_cov", build: (a) => ({ ...(a.length > 1 ? { x: toAeoi(a[0], true), y: toAeoi(a[1], true) } : { x: toAeoi(colIfRow(a[0])) }), kind: "correlation" }), out: (r) => [fromAeoi(r.matrix)] },
  median: { tool: "stats_describe_quantile", build: (a) => statArgs(a), out: (r) => [fromAeoi(r.median)] },
  quantile: { tool: "stats_describe_quantile", build: (a) => ({ ...statArgs([a[0]]), probabilities: Array.from(a[1].re) }), out: (r) => [fromAeoi(r.quantiles)] },
  prctile: { tool: "stats_describe_quantile", build: (a) => ({ ...statArgs([a[0]]), percentiles: Array.from(a[1].re) }), out: (r) => [fromAeoi(r.quantiles)] },
  mean: { tool: "stats_describe_moments", build: (a) => statArgs(a), out: (r) => [fromAeoi(r.mean)] },
  std: { tool: "stats_describe_moments", build: (a) => ({ ...statArgs([a[0]]), ...(a[1] && M.isNum(a[1]) && a[1].re[0] === 1 ? { normalization: "population" } : {}) }), out: (r) => [fromAeoi(r.std)] },
  var: { tool: "stats_describe_moments", build: (a) => ({ ...statArgs([a[0]]), ...(a[1] && M.isNum(a[1]) && a[1].re[0] === 1 ? { normalization: "population" } : {}) }), out: (r) => [fromAeoi(r.var)] },
  skewness: { tool: "stats_describe_moments", build: (a) => ({ ...statArgs([a[0]]), ...(a[1] && M.isNum(a[1]) && a[1].re[0] === 0 ? { bias_correction: true } : {}) }), out: (r) => [fromAeoi(r.skewness)] },
  kurtosis: { tool: "stats_describe_moments", build: (a) => ({ ...statArgs([a[0]]), ...(a[1] && M.isNum(a[1]) && a[1].re[0] === 0 ? { bias_correction: true } : {}) }), out: (r) => [fromAeoi(r.kurtosis)] },
  mode: { tool: "stats_describe_moments", build: (a) => statArgs(a), out: (r) => [fromAeoi(r.mode), fromAeoi(r.mode_count)] },
  // MATLAB resamples the columns of a matrix; the tool takes rows as channels, so a matrix goes over transposed
  resample: { tool: "signal_rate_resample", build: (a) => ({ x: a[0].r > 1 && a[0].c > 1 ? toAeoi(transpose(a[0])) : toAeoi(a[0], true), p: sval(a[1], "p"), q: sval(a[2], "q"), ...(a[3] ? { n: sval(a[3], "n") } : {}), ...(a[4] ? { beta: sval(a[4], "beta") } : {}) }),
    out: (r, n, a) => [a[0].r > 1 ? transpose(fromAeoi(r.y)) : fromAeoi(r.y), fromAeoi(r.filter)] },
  pca: { tool: "stats_multivariate_pca", build: (a) => ({ X: toAeoi(a[0]), ...nameValuePca(a) }), out: (r) => [fromAeoi(r.coeff), fromAeoi(r.score), fromAeoi(r.latent, "col"), fromAeoi(r.tsquared, "col"), fromAeoi(r.explained, "col"), fromAeoi(r.mu)] },
  ttest: { tool: "stats_test_ttest", build: (a) => ttestArgs(a, false), out: ttestOut },
  ttest2: { tool: "stats_test_ttest", build: (a) => ttestArgs(a, true), out: ttestOut },
};
for (const [pre, [dist, names]] of Object.entries(DIST)) {
  for (const [suf, func] of [["pdf", "pdf"], ["cdf", "cdf"], ["inv", "inv"]]) {
    FN[pre + suf] = {
      tool: "stats_distribution_eval",
      build: (a) => {
        const upper = a.some((v) => strArg(v) === "upper");
        const nums = a.filter((v) => !strArg(v));
        const parameters = {};
        names.forEach((k, i) => { if (nums[i + 1]) parameters[k] = sval(nums[i + 1], k); });
        const x = nums[0], arr = x.r * x.c === 1 ? x.re[0] : toAeoi(x);
        return { distribution: dist, function: func, [func === "inv" ? "p" : "x"]: arr, ...(Object.keys(parameters).length ? { parameters } : {}), ...(upper ? { tail: "upper" } : {}) };
      },
      out: (r, n, a) => [reshapeLike(fromAeoi(r.values), a.find((v) => !strArg(v)))],
    };
  }
}
function pArg(v) { const s = strArg(v); if (s) return s.toLowerCase(); const x = sval(v, "p"); return x === Infinity ? "inf" : x === -Infinity ? "-inf" : x; }
function colIfRow(v) { return v.r === 1 ? transpose(v) : v; }
function reshapeLike(v, like) { if (!v || !like || !M.isNum(like) || v.r * v.c !== like.r * like.c) return v; return M.of(like.r, like.c, v.re, v.im); }
function statArgs(a) {
  const x = a[0];
  const o = { x: toAeoi(x, x.r === 1 || x.c === 1) };
  for (const v of a.slice(1)) { const s = strArg(v); if (s === "omitnan" || s === "includenan") o.nanflag = s; else if (M.isNum(v) && v.r * v.c === 1) o.dim = v.re[0]; }
  return o;
}
function nameValuePca(a) {
  const nv = nameValue(a, 1), o = {};
  if (nv.numcomponents) o.num_components = sval(nv.numcomponents, "NumComponents");
  if (nv.centered) o.centered = sval(nv.centered, "Centered") !== 0;
  if (nv.rows) o.rows = strArg(nv.rows);
  return o;
}
function ttestArgs(a, two) {
  const nums = []; let k = 0;
  while (k < a.length && !strArg(a[k])) nums.push(a[k++]);
  const nv = nameValue(a, k);
  const o = { x: toAeoi(nums[0], true) };
  if (nums[1] && nums[1].r * nums[1].c > 1) o.y = toAeoi(nums[1], true); else if (nums[1]) o.m = sval(nums[1], "m");
  if (two) o.test = "two_sample";
  if (nv.alpha) o.alpha = sval(nv.alpha, "Alpha");
  if (nv.tail) o.tail = strArg(nv.tail);
  if (nv.vartype) o.vartype = strArg(nv.vartype);
  return o;
}
function ttestOut(r) {
  return [M.scalar(r.h === null ? NaN : r.h ? 1 : 0), M.scalar(numv(r.p)), M.of(1, 2, r.ci.map(numv)),
    { struct: { tstat: M.scalar(numv(r.tstat)), df: M.scalar(numv(r.df)), sd: fromAeoi(Array.isArray(r.sd) ? r.sd : [r.sd]) } }];
}

function matlabHelp() { return i18n("direct.help"); }

const workspace = new Map();
let toolIndex = new Map();
async function mEval(node, nargout, ctx) {
  if ("num" in node) return node.imag ? M.of(1, 1, [0], [node.num]) : M.scalar(node.num);
  if ("str" in node) return { str: node.str };
  if ("id" in node) {
    if (workspace.has(node.id)) return workspace.get(node.id);
    if (node.id === "i" || node.id === "j") return M.of(1, 1, [0], [1]);
    if (node.id in CONSTS) return M.scalar(CONSTS[node.id]);
    if (FN[node.id] || node.id in LOCAL) return mCall(node.id, [], nargout, ctx);
    throw new MErr(i18n("m.undef", { id: node.id }));
  }
  if ("mat" in node) {
    const rows = [];
    for (const r of node.mat) { const vals = []; for (const e of r) { const v = await mEval(e, 1, ctx); if (!M.isNum(v)) throw new MErr(i18n("m.matNum")); vals.push(v); } rows.push(vals); }
    return concat(rows);
  }
  if ("call" in node) {
    if (workspace.has(node.call)) throw new MErr(i18n("m.isVar", { name: node.call }));
    const args = []; for (const a of node.args) args.push(await mEval(a, 1, ctx));
    return mCall(node.call, args, nargout, ctx);
  }
  const ev = (x) => mEval(x, 1, ctx);
  switch (node.op) {
    case "neg": { const a = await ev(node.a); return M.of(a.r, a.c, a.re.map((x) => -x), a.im ? a.im.map((x) => -x) : null); }
    case "'": return transpose(await ev(node.a));
    case "+": return bcast(await ev(node.l), await ev(node.r), (x, y) => x + y, "+");
    case "-": return bcast(await ev(node.l), await ev(node.r), (x, y) => x - y, "−");
    case ".*": return bcast(await ev(node.l), await ev(node.r), (x, y) => x * y, ".*");
    case "./": return bcast(await ev(node.l), await ev(node.r), (x, y) => x / y, "./");
    case ".^": return bcast(await ev(node.l), await ev(node.r), (x, y) => x ** y, ".^");
    case "*": return matmul(await ev(node.l), await ev(node.r));
    case "/": { const a = await ev(node.l), b = await ev(node.r); if (b.r * b.c !== 1) throw new MErr(i18n("m.divScalar")); return bcast(a, b, (x, y) => x / y, "/"); }
    case "^": {
      const a = await ev(node.l), b = await ev(node.r);
      if (a.r * a.c === 1) return bcast(a, b, (x, y) => x ** y, "^");
      const k = sval(b, i18n("m.exp"));
      if (a.r !== a.c || !Number.isInteger(k) || k < 0) throw new MErr(i18n("m.pow"));
      let res = M.of(a.r, a.r, Array.from({ length: a.r * a.r }, (_, q) => (q % (a.r + 1) === 0 ? 1 : 0)));
      for (let q = 0; q < k; q++) res = matmul(res, a);
      return res;
    }
    case "\\": { const a = await ev(node.l), b = await ev(node.r); if (a.r * a.c === 1) return bcast(b, a, (x, y) => x / y, "\\"); return mCall("\\", [a, b], 1, ctx); }
    case "range": {
      const a = sval(await ev(node.a), i18n("m.start")), s = node.s ? sval(await ev(node.s), i18n("m.step")) : 1, b = sval(await ev(node.b), i18n("m.end"));
      if (s === 0) return M.of(1, 0, []);
      const n = Math.floor((b - a) / s + 1e-10) + 1;
      if (n > 1e6) throw new MErr(i18n("m.rangeLong"));
      return M.of(1, Math.max(0, n), Array.from({ length: Math.max(0, n) }, (_, q) => a + q * s));
    }
  }
  throw new MErr(i18n("m.unsupported"));
}
const LOCAL = {
  zeros: (a) => fill(a, 0), ones: (a) => fill(a, 1),
  eye: (a) => { const [r, c] = dims(a); return M.of(r, c, Array.from({ length: r * c }, (_, q) => (Math.floor(q / c) === q % c ? 1 : 0))); },
  linspace: (a) => { const x0 = sval(a[0], "a"), x1 = sval(a[1], "b"), n = a[2] ? sval(a[2], "n") : 100; return M.of(1, n, Array.from({ length: n }, (_, q) => (q === n - 1 ? x1 : x0 + (q * (x1 - x0)) / (n - 1)))); },
  diag: (a) => { const v = a[0]; if (v.r === 1 || v.c === 1) return diagM(v); const n = Math.min(v.r, v.c); return M.of(n, 1, Array.from({ length: n }, (_, q) => v.re[q * v.c + q])); },
  size: (a) => M.of(1, 2, [a[0].r, a[0].c]), numel: (a) => M.scalar(a[0].r * a[0].c), length: (a) => M.scalar(a[0].r * a[0].c ? Math.max(a[0].r, a[0].c) : 0),
  transpose: (a) => transpose(a[0]),
  sum: (a) => { const v = a[0]; if (v.r === 1 || v.c === 1) return M.scalar(v.re.reduce((s, x) => s + x, 0)); return M.of(1, v.c, Array.from({ length: v.c }, (_, j) => { let s = 0; for (let i = 0; i < v.r; i++) s += v.re[i * v.c + j]; return s; })); },
};
for (const [k, f] of Object.entries(ELEMENTWISE)) LOCAL[k] = (a) => { const v = a[0]; if (!M.isNum(v) || v.im) throw new MErr(i18n("m.needReal", { k })); return M.of(v.r, v.c, v.re.map(f)); };
function dims(a) { if (!a.length) return [1, 1]; const r = sval(a[0], i18n("m.rows")); return [r, a[1] ? sval(a[1], i18n("m.cols")) : r]; }
function fill(a, x) { const [r, c] = dims(a); return M.of(r, c, new Array(r * c).fill(x)); }

// A vector of k² numbers given to a function that needs a square matrix is almost always a k×k matrix written
// with commas only: say how MATLAB separates rows (the operator's error is right; this only adds the fix).
const SQUARE_FNS = new Set(["inv", "det", "eig", "chol", "lu", "schur", "expm", "sqrtm", "logm", "\\"]);
function squareHint(name, e, args) {
  const a = args[0];
  if (e.code !== "E.VALIDATION.SHAPE" || !SQUARE_FNS.has(name) || !M.isNum(a) || (a.r !== 1 && a.c !== 1) || a.im) return "";
  const n = a.r * a.c, k = Math.round(Math.sqrt(n));
  if (k < 2 || k * k !== n) return "";
  const rows = []; for (let i = 0; i < k; i++) rows.push(a.re.slice(i * k, i * k + k).map((x) => fmtNum(x, true)).join(", "));
  return i18n("m.squareHint", { r: a.r, c: a.c, kind: a.r === 1 ? i18n("m.row") : i18n("m.col"), k, rows: rows.join("; ") });
}

async function mCall(name, args, nargout, ctx) {
  if (name in LOCAL) return LOCAL[name](args);
  const f = FN[name];
  if (!f) throw new MErr(i18n("direct.unknownFn", { name, help: matlabHelp() }));
  if (!args.length) throw new MErr(i18n("direct.needArgs", { name }));
  const toolArgs = f.build(args, nargout);
  if (!B.call) throw new MErr(i18n("direct.noBackend"));
  const t0 = performance.now();
  const tool = typeof f.tool === "function" ? f.tool(args, nargout) : f.tool;
  const r = await B.call(tool, toolArgs);
  const env = r.response || {};
  const step = { direct: true, tool, operator_id: (toolIndex.get(tool) || {}).operator_id || "", request: toolArgs, response: env,
    latency_ms: r.latency_ms ?? performance.now() - t0, is_error: env.status === "error" };
  renderTool(step);
  ctx.calls.push(step);
  if (step.is_error) {
    const e = env.error || {};
    throw new MErr(`${name}: ${e.code || i18n("err.generic")}: ${opText(e.message || "")}${e.agent_hint ? " (" + opText(e.agent_hint) + ")" : ""}${squareHint(name, e, args)}`);
  }
  const outs = f.out(env.result, nargout, args);
  if (env.receipt && env.receipt.evidence && env.receipt.evidence.claim === "unverified") ctx.notes.push(i18n("direct.unverified", { name }));
  for (const w of env.warnings || []) ctx.notes.push(`${name}: ${w.code}: ${opText(w.message)}`);
  return nargout > 1 ? outs : outs[0];
}

function mValueHtml(name, v) {
  if (v && v.struct) return `<div><b>${esc(name)}</b> = ${i18n("direct.struct")}</div>` + Object.entries(v.struct).map(([k, x]) => `<div style="margin-left:1.5em">${mValueHtml(k, x)}</div>`).join("");
  if (v && "str" in v) return `<div>${esc(name)} = '${esc(v.str)}'</div>`;
  if (v.r * v.c === 0) return `<div>${esc(name)} = []</div>`;
  const m = { dtype: v.im ? "c128" : "f64", shape: [v.r, v.c], data: v.im ? v.re.map((x, k) => [x, v.im[k]]) : v.re };
  return `<div class="mres">${matHtml(m, name)}</div>`;
}

async function runDirect(text) {
  const user = addMsg("user", `<pre class="mcode">${esc(text)}</pre>`);
  const bot = addMsg("bot", '<span class="spinner"></span> ' + i18n("direct.computing"));
  const trace = $("#trace");
  if (trace.querySelector("p.muted")) trace.innerHTML = "";
  trace.insertAdjacentHTML("beforeend", `<div class="muted" style="margin:14px 0 6px">${i18n("trace.direct", { q: esc(text.slice(0, 80)) })}</div>`);
  const shown = [], ctx = { calls: [], notes: [] };
  const t0 = performance.now();
  try {
    for (const line of text.split(/\n/)) {
      for (const st of mStatements(line)) {
        const s = st.src.trim();
        if (/^format\s+(short|long)\b/.test(s)) { setFormat(s.split(/\s+/)[1]); continue; }
        if (/^(clear|clc)\b/.test(s)) { workspace.clear(); continue; }
        if (s === "help") { shown.push(() => `<div class="muted">${esc(matlabHelp())}</div>`); continue; }
        const ast = mParse(mlex(s));
        const nout = ast.assign ? ast.assign.length : 1;
        const val = await mEval(ast.expr, nout, ctx);
        const vals = nout > 1 ? val : [val];
        const bare = !ast.assign && ast.expr.id !== undefined && workspace.has(ast.expr.id);
        const names = ast.assign || [bare ? ast.expr.id : "ans"];
        names.forEach((n, i) => { if (vals[i] !== undefined && vals[i] !== null) workspace.set(n, vals[i]); });
        if (st.show) names.forEach((n, i) => { const v = vals[i]; if (v !== undefined && v !== null) shown.push(() => mValueHtml(n, v)); });
      }
    }
    const notes = ctx.notes.map((n) => `<div class="warn-box">${esc(n)}</div>`).join("");
    bot.innerHTML = (shown.length ? formatHost(() => shown.map((f) => f()).join("")) : '<span class="muted">' + i18n("direct.silent") + '</span>') + notes +
      `<div class="meta">${i18n("direct.meta", { n: ctx.calls.length, sec: ((performance.now() - t0) / 1000).toFixed(2) })}</div>`;
  } catch (e) {
    // like MATLAB: what ran before the error stays shown
    const done = shown.length ? formatHost(() => shown.map((f) => f()).join("")) : "";
    bot.innerHTML = done + `<div class="err-box">${esc(e instanceof MErr ? e.message : i18n("direct.error", { msg: e.message || e }))}</div>`;
  }
  $("#chat").scrollTop = 1e9;
}

// live preview of the input: in direct mode the parsed statements; in chat mode the matrix literals
// that appear as "A = [ … ]", so a typo shows before the question is sent
async function updatePreview() {
  const el = $("#input-preview");
  if (!el) return;
  const text = $("#input").value;
  const direct = $("#direct-mode") && $("#direct-mode").checked;
  const parts = [];
  try {
    if (direct) {
      for (const line of text.split(/\n/)) for (const st of mStatements(line)) {
        const s = st.src.trim();
        if (!s || /^(format|clear|clc|help)\b/.test(s)) continue;
        const ast = mParse(mlex(s));
        const lit = await literalValue(ast.expr);
        if (lit && ast.assign && ast.assign.length === 1) parts.push(mValueHtml(ast.assign[0], lit));
      }
    } else {
      const re = /([A-Za-z]\w*)\s*=\s*(\[[^\]]*\])/g;
      let m;
      while ((m = re.exec(text))) {
        try { const ast = mParse(mlex(m[2])); const v = await literalValue(ast.expr); if (v) parts.push(mValueHtml(m[1], v)); } catch { /* not a MATLAB literal */ }
      }
    }
    el.innerHTML = parts.length ? `<span class="muted">${direct ? i18n("direct.preview") : i18n("direct.detected")}:</span>` + parts.join("") : "";
  } catch (e) {
    el.innerHTML = direct && text.trim() ? `<span class="warn-box">${esc(e.message || e)}</span>` : "";
  }
}
// value of an expression made only of numbers, brackets, unary minus, + − * / ^ ' and ranges (no calls, no
// variables): never reaches an operator
async function literalValue(node) {
  const pure = (n) => "num" in n || ("mat" in n && n.mat.every((r) => r.every(pure))) || (n.op === "neg" && pure(n.a)) ||
    (["+", "-", "*", "/", "^", ".*", "./", ".^"].includes(n.op) && pure(n.l) && pure(n.r)) || (n.op === "range" && pure(n.a) && pure(n.b) && (!n.s || pure(n.s))) ||
    (n.op === "'" && pure(n.a)) || (n.id !== undefined && n.id in CONSTS && !workspace.has(n.id));
  if (!pure(node)) return null;
  return mEval(node, 1, { calls: [], notes: [] });
}

// The answer's numbers, straight from the operators (not retyped by the model): the main matrix / scalar
// fields of each successful tool call of this turn, typeset; the full envelope stays in the trace.
function toolResultsBlock(steps) {
  const ok = steps.filter((s) => !s.is_error && s.response && s.response.result);
  if (!ok.length) return "";
  const one = (s) => {
    const r = s.response.result, rows = [];
    for (const [k, v] of Object.entries(r)) {
      if (rows.length >= 4) break;
      const h = v && typeof v === "object" && "data" in v ? (isSmallMat(v) ? matHtml(v, k) : `${esc(k)}：[${esc((v.shape || []).join("×"))}] ${i18n("see.trace")}`) : v && typeof v === "object" && "unit" in v && "value" in v ? (typeof v.value === "number" ? `${esc(k)} = ${esc(fmtNum(v.value, true))} ${esc(v.unit)}` : v.value && v.value.data ? (isSmallMat(v.value) ? `${matHtml(v.value, k)} <span class="muted">${esc(v.unit)}</span>` : `${esc(k)}：[${esc((v.value.shape || []).join("×"))}] ${esc(v.unit)} ${i18n("see.trace")}`) : null) : typeof v === "number" ? `${esc(k)} = ${esc(fmtNum(v, true))}` : null;
      if (h) rows.push(`<div class=\"mres\">${h}</div>`);
    }
    const claim = s.response.receipt && s.response.receipt.evidence ? s.response.receipt.evidence.claim : null;
    const badge = claim ? `<span class=\"badge ${claimInfo(claim)[0]}\">${esc(claim)}</span>` : "";
    return rows.length ? `<div class=\"tr-item\"><div class=\"muted\"><code>${esc(s.tool)}</code> ${badge}</div>${rows.join("")}</div>` : "";
  };
  const body = () => ok.map(one).join("");
  return `<details class=\"toolres\" open><summary>${i18n("toolres.summary")}</summary>${formatHost(body)}</details>`;
}

// ---------------------------------------------------------------- trace rendering
function usageStr(u) {
  if (!u) return "";
  const p = [];
  if (u.prompt_tokens != null) p.push(i18n("usage.in", { n: u.prompt_tokens }));
  if (u.completion_tokens != null) p.push(i18n("usage.out", { n: u.completion_tokens }));
  if (u.thought_tokens) p.push(i18n("usage.think", { n: u.thought_tokens }));
  if (u.total_tokens != null) p.push(i18n("usage.total", { n: u.total_tokens }));
  return p.length ? p.join(" / ") + " tokens" : i18n("usage.none");
}

function renderModelTurn(t) {
  const c = document.createElement("div");
  c.className = "card";
  const calls = t.tool_calls.length ? i18n("turn.call", { names: t.tool_calls.map((x) => `<code>${esc(x)}</code>`).join(", ") }) : i18n("turn.final");
  c.innerHTML = `<h4><span class="badge model">${i18n("turn.badge", { step: t.step })}</span> ${calls}</h4>
    <div class="kv">${i18n("turn.latency")} <b>${fmtMs(t.latency_ms)}</b> · ${usageStr(t.usage)}${t.model_version ? " · " + esc(t.model_version) : ""}${t.finish_reason ? " · " + esc(t.finish_reason) : ""}${t.http_retries ? ` · <span class="badge warn">${i18n("turn.retry", { n: t.http_retries })}</span>` : ""}</div>
    ${t.text && t.tool_calls.length ? `<details><summary>${i18n("turn.aside")}</summary><div>${md(t.text)}</div></details>` : ""}`;
  $("#trace").appendChild(c);
}

function quantityStr(q) {
  if (q === null || q === undefined) return "null";
  if (typeof q === "number") return esc(fmtNum(q, true));
  if (typeof q !== "object") return esc(JSON.stringify(q));
  if ("unit" in q && "value" in q) {
    const v = q.value;
    if (v && typeof v === "object" && "data" in v) return arrStr(v) + " " + esc(q.unit);
    return esc(typeof v === "number" ? fmtNum(v, true) : JSON.stringify(v)) + " " + esc(q.unit);
  }
  if ("data" in q && "shape" in q) return arrStr(q);
  return null;
}
function arrStr(m) {
  if (isSmallMat(m)) return `<span class="muted">[${(m.shape || []).join("×") || "1×1"}]</span> ${matHtml(m)}`;
  const d = m.data || [];
  const fmt = (x) => (Array.isArray(x) ? `${+x[0].toPrecision(6)}${x[1] >= 0 ? "+" : "−"}${Math.abs(+x[1].toPrecision(6))}j` : typeof x === "number" ? +x.toPrecision(6) : JSON.stringify(x));
  const head = d.slice(0, 12).map(fmt).join(", ");
  return `<span class="muted">[${(m.shape || []).join("×")}]</span> ${esc(head)}${d.length > 12 ? i18n("arr.more", { n: d.length }) : ""}`;
}
function resultTable(r) {
  if (!r || typeof r !== "object") return "";
  const rows = [];
  const walk = (o, path, depth) => {
    for (const [k, v] of Object.entries(o)) {
      const p = path ? path + "." + k : k;
      const qs = quantityStr(v);
      if (qs !== null && (typeof v !== "object" || v === null || "unit" in v || "data" in v)) rows.push(`<tr><td><code>${esc(p)}</code></td><td>${qs}</td></tr>`);
      else if (v && typeof v === "object" && !Array.isArray(v) && depth < 3) walk(v, p, depth + 1);
      else rows.push(`<tr><td><code>${esc(p)}</code></td><td>${esc(JSON.stringify(v).slice(0, 160))}</td></tr>`);
    }
  };
  walk(r, "", 0);
  return `<table class="res">${rows.join("")}</table>`;
}

function renderTool(s) {
  const env = s.response || {};
  const ok = !s.is_error;
  const c = document.createElement("div");
  c.className = "card";
  const warns = env.warnings || [];
  let body = `<h4><span class="badge ${ok ? "ok" : "bad"}">${ok ? i18n("tool.ok") : i18n("tool.err")}</span> <code>${esc(s.tool)}</code>
    <span class="muted">${esc(s.operator_id || "")}</span> <span class="kv">${i18n("turn.latency")} <b>${fmtMs(s.latency_ms)}</b></span>
    ${warns.length ? `<span class="badge warn">${i18n("tool.warns", { n: warns.length })}</span>` : ""}</h4>`;
  body += `<details><summary>${i18n("tool.req", { src: s.direct ? i18n("tool.req.direct") : i18n("tool.req.model") })}</summary><pre>${esc(JSON.stringify(s.request, null, 2))}</pre></details>`;
  if (!ok && env.error) {
    const e = env.error;
    body += `<div class="err-box"><b>${esc(e.code)}</b>: ${esc(opText(e.message))}${e.agent_hint ? `<br><span class="muted">${i18n("tool.hint")}</span>${esc(opText(e.agent_hint))}` : ""}${e.details && e.details.path ? `<br><span class="muted">${i18n("tool.path")}</span><code>${esc(e.details.path)}</code>` : ""}</div>`;
    if (e.remediation && e.remediation.length) body += `<details open><summary>${i18n("tool.remediation")}</summary><pre>${esc(JSON.stringify(e.remediation, null, 2))}</pre></details>`;
  }
  for (const w of warns) body += `<div class="warn-box"><b>${esc(w.code)}</b>: ${esc(opText(w.message))}</div>`;
  if (ok && env.result) {
    const pid = "plot-" + (++plotSeq);
    const plot = plotKind(env.result);
    if (plot) body += `<div id="${pid}" class="plot"></div>`;
    const res = env.result;
    body += `<details open><summary>result</summary>${formatHost(() => resultTable(res))}</details>`;
    c.dataset.plot = pid;
    setTimeout(() => plot && drawPlot(pid, plot, env.result, s.tool), 0);
  }
  if (env.receipt) body += receiptBox(env.receipt);
  if (env.trust) body += `<details><summary>${i18n("tool.trust")}</summary><pre>${esc(JSON.stringify(env.trust, null, 2))}</pre></details>`;
  body += `<details><summary>${i18n("tool.envelope")}</summary><pre>${esc(JSON.stringify(env, null, 2))}</pre></details>`;
  c.innerHTML = body;
  const vb = c.querySelector(".verify-btn");
  if (vb) vb.addEventListener("click", async () => {
    const out = c.querySelector(".verify-out");
    vb.disabled = true; out.textContent = i18n("verify.running");
    try {
      const v = await B.verify(s.tool, s.request, env);
      const good = ["bitwise_match", "tolerance_match", "error_reproduced"].includes(v.verdict);
      out.innerHTML = `<span class="badge ${good ? "ok" : "bad"}">${esc(v.verdict)}</span> ` +
        `<span class="muted">${i18n("verify.sameBuild", { v: v.same_build ? i18n("yes") : i18n("no") })} · ${i18n("verify.samePlat", { v: v.same_platform ? i18n("yes") : i18n("no") })}${v.max_rel_diff != null ? " · " + i18n("verify.maxRel", { v: Number(v.max_rel_diff).toExponential(1) }) : ""}${v.note ? " · " + esc(opText(v.note)) : ""}</span>`;
    } catch (e) { out.textContent = i18n("verify.fail", { msg: e.message || e }); }
    vb.disabled = false;
  });
  $("#trace").appendChild(c);
}

// spec 4.3: result receipt — evidence claim, exactness, unchecked assumptions, fingerprint, replay button
function claimInfo(claim) { const cls = { verified: "ok", spot_checked: "warn", unchecked: "warn", unverified: "bad" }[claim] || "warn"; return [cls, i18n("claim." + claim) !== "claim." + claim ? i18n("claim." + claim) : claim]; }
function receiptBox(r) {
  const ev = r.evidence || {}, ex = r.exactness || {}, fp = r.fingerprint || {};
  const [cls, txt] = claimInfo(ev.claim);
  const post = Object.entries(ev.postconditions || {}).map(([k, v]) => `<code>${esc(k)}</code> ${v === true ? "✓" : "✗"}`).join("　");
  const caller = (r.assumptions || []).filter((a) => a.enforced_by === "caller").map((a) => `<li>${esc(uiLang()==="en" ? (a.id || a.enforced_by) : a.statement)}</li>`).join("");
  const checked = (r.assumptions || []).filter((a) => a.enforced_by !== "caller").map((a) => `<li>${esc(uiLang()==="en" ? (a.id || "") : a.statement)} <span class="muted">← ${esc(a.enforced_by)}</span></li>`).join("");
  const bound = ex.bound ? Object.entries(ex.bound).map(([k, v]) => `${esc(k)} ≈ ${Number(v).toExponential(1)}`).join(uiLang()==="en"? ", ": "，") : i18n("receipt.noBound");
  return `<details class="receipt" open><summary>${i18n("receipt.summary")}<span class="badge ${cls}">${esc(txt)}</span></summary>
    <div class="kvs"><div><span class="muted">${i18n("receipt.method")}</span> <code>${esc(r.method && r.method.id)}</code></div>
    <div><span class="muted">${i18n("receipt.exact")}</span> ${esc(ex.class)} · ${esc(ex.bound_kind)} · ${bound}</div>
    ${post ? `<div><span class="muted">${i18n("receipt.post")}</span> ${post}</div>` : ""}
    <div><span class="muted">${i18n("receipt.fp")}</span> <code title="${esc(fp.scheme)}">${esc((fp.result || "").slice(0, 23))}…</code> <span class="muted">${esc(r.replay && r.replay.platform)}</span></div></div>
    ${caller ? `<div class="muted">${i18n("receipt.caller")}</div><ul>${caller}</ul>` : ""}
    ${checked ? `<details><summary>${i18n("receipt.checked")}</summary><ul>${checked}</ul></details>` : ""}
    <div><button class="verify-btn" type="button">${i18n("receipt.verify")}</button> <span class="verify-out muted"></span></div></details>`;
}

// ---------------------------------------------------------------- plots
function plotKind(r) {
  if (r.w && r.magnitude && r.phase) return "bode";
  if (r.t && r.y && r.y.value && r.y.value.data && r.y.value.data.length > 1) return "time";
  return null;
}
function channels(q) {
  // value: {shape:[ny,nu,n], data:[...]} row-major
  const m = q.value, sh = m.shape, d = m.data, n = sh[sh.length - 1];
  const out = [];
  const nch = d.length / n;
  for (let c = 0; c < nch; c++) {
    const label = sh.length === 3 ? `y${Math.floor(c / sh[1]) + 1}←u${(c % sh[1]) + 1}` : `ch${c + 1}`;
    out.push({ label, y: d.slice(c * n, (c + 1) * n) });
  }
  return out;
}
// Plotly (vendored, loaded with defer); wait for it a little, then fall back to a built-in SVG plot.
function whenPlotly(timeoutMs) {
  return new Promise((res) => {
    const t0 = performance.now();
    (function poll() { if (window.Plotly) return res(true); if (performance.now() - t0 > timeoutMs) return res(false); setTimeout(poll, 100); })();
  });
}
function svgPlot(el, panels) {
  // panels: [{title, xlog, xlabel, ylabel, series:[{x, y}]}]
  const W = el.clientWidth || 600, H = 200, m = { l: 56, r: 10, t: 18, b: 30 };
  const colors = ["#2f5bd8", "#d9534f", "#2a9d58", "#e0a800", "#7a3fd8"];
  let html = "";
  for (const p of panels) {
    const xs = p.series.flatMap((s) => s.x).map((x) => (p.xlog ? Math.log10(x) : x)), ys = p.series.flatMap((s) => s.y).filter(Number.isFinite);
    let [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    if (y1 - y0 < 1e-12) { y0 -= 1; y1 += 1; }
    const X = (x) => m.l + ((p.xlog ? Math.log10(x) : x) - x0) / (x1 - x0 || 1) * (W - m.l - m.r);
    const Y = (y) => H - m.b - (y - y0) / (y1 - y0) * (H - m.t - m.b);
    const paths = p.series.map((s, i) => `<path fill="none" stroke="${colors[i % 5]}" stroke-width="1.5" d="${s.x.map((x, k) => (k ? "L" : "M") + X(x).toFixed(1) + "," + Y(s.y[k]).toFixed(1)).join("")}"/>`).join("");
    const fmt = (v) => +v.toPrecision(3);
    const xt = p.xlog ? [x0, x1].map((v) => "1e" + fmt(v)) : [fmt(x0), fmt(x1)];
    html += `<svg width="${W}" height="${H}" style="display:block"><text x="${m.l}" y="12" font-size="11" font-weight="600">${esc(p.title)}</text>
      <rect x="${m.l}" y="${m.t}" width="${W - m.l - m.r}" height="${H - m.t - m.b}" fill="none" stroke="#ccd3e0"/>${paths}
      <text x="${m.l - 4}" y="${m.t + 8}" font-size="10" text-anchor="end">${fmt(y1)}</text><text x="${m.l - 4}" y="${H - m.b}" font-size="10" text-anchor="end">${fmt(y0)}</text>
      <text x="${m.l}" y="${H - 14}" font-size="10">${xt[0]}</text><text x="${W - m.r}" y="${H - 14}" font-size="10" text-anchor="end">${xt[1]}</text>
      <text x="${(W + m.l) / 2}" y="${H - 3}" font-size="10" text-anchor="middle">${esc(p.xlabel)}</text>
      <text x="12" y="${(H - m.b + m.t) / 2}" font-size="10" transform="rotate(-90 12 ${(H - m.b + m.t) / 2})" text-anchor="middle">${esc(p.ylabel)}</text></svg>`;
  }
  el.style.height = "auto";
  el.innerHTML = html + '<div class="muted">' + i18n("plot.fallback") + '</div>';
}
async function drawPlot(id, kind, r, tool) {
  const el = document.getElementById(id);
  if (!el) return;
  if (!(await whenPlotly(6000))) {
    if (kind === "bode") {
      const w = r.w.value.data;
      svgPlot(el, [
        { title: i18n("plot.bodeMag"), xlog: true, xlabel: `ω (${r.w.unit})`, ylabel: "dB", series: channels(r.magnitude).map((c) => ({ x: w, y: c.y })) },
        { title: i18n("plot.bodePhase"), xlog: true, xlabel: `ω (${r.w.unit})`, ylabel: "deg", series: channels(r.phase).map((c) => ({ x: w, y: c.y })) },
      ]);
    } else {
      const t = r.t.value.data;
      svgPlot(el, [{ title: tool.includes("impulse") ? i18n("plot.impulse") : i18n("plot.step"), xlog: false, xlabel: `t (${r.t.unit})`, ylabel: "y", series: channels(r.y).map((c) => ({ x: t, y: c.y })) }]);
    }
    return;
  }
  const layout = { margin: { l: 55, r: 15, t: 28, b: 40 }, font: { size: 11 }, showlegend: false };
  if (kind === "bode") {
    const w = r.w.value.data;
    const mag = channels(r.magnitude), ph = channels(r.phase);
    const traces = [];
    mag.forEach((c) => traces.push({ x: w, y: c.y, name: "|G| " + c.label, xaxis: "x", yaxis: "y", mode: "lines" }));
    ph.forEach((c) => traces.push({ x: w, y: c.y, name: "∠G " + c.label, xaxis: "x2", yaxis: "y2", mode: "lines" }));
    if (w.length < 8) traces.forEach((t) => (t.mode = "lines+markers"));
    Object.assign(layout, {
      title: { text: i18n("plot.bode"), font: { size: 12 } }, grid: { rows: 2, columns: 1, pattern: "independent" },
      xaxis: { type: "log", title: "" }, yaxis: { title: i18n("plot.mag") },
      xaxis2: { type: "log", title: `ω (${r.w.unit})` }, yaxis2: { title: i18n("plot.phase") },
    });
    el.style.height = "420px";
    Plotly.newPlot(el, traces, layout, { responsive: true, displaylogo: false });
  } else {
    const t = r.t.value.data;
    const traces = channels(r.y).map((c) => ({ x: t, y: c.y, name: c.label, mode: t.length < 30 ? "lines+markers" : "lines" }));
    const title = tool.includes("impulse") ? i18n("plot.impulse") : tool.includes("step") ? i18n("plot.step") : i18n("plot.time");
    Object.assign(layout, { title: { text: title, font: { size: 12 } }, xaxis: { title: `t (${r.t.unit})` }, yaxis: { title: "y" } });
    if (r.info && r.info.steady_state && typeof r.info.steady_state.value === "number") {
      layout.shapes = [{ type: "line", x0: t[0], x1: t[t.length - 1], y0: r.info.steady_state.value, y1: r.info.steady_state.value, line: { dash: "dot", color: "#999", width: 1 } }];
    }
    Plotly.newPlot(el, traces, layout, { responsive: true, displaylogo: false });
  }
}

let lastCfg = null, lastTools = null;
function renderExamples() {
  const box = $("#examples");
  if (!box) return;
  box.innerHTML = "";
  for (const ex of examples()) { const b = document.createElement("button"); b.textContent = ex.length > 28 ? ex.slice(0, 28) + "…" : ex; b.title = ex; b.onclick = () => { $("#input").value = ex; $("#input").focus(); }; box.appendChild(b); }
}
function renderToolsTab(tools) {
  $("#tab-tools").innerHTML = tools.map((t) => `<div class="card"><h4><code>${esc(t.name)}</code><span class="muted">${esc(t.operator_id)}</span>${t.lossy_mappings.length ? `<span class="badge warn">${i18n("tools.lossy", { n: t.lossy_mappings.length })}</span>` : ""}</h4>
      <div class="kv">${esc(uiLang()==="en" && t.title ? t.title : t.description)}</div>
      <details><summary>${i18n("tools.gemini")}</summary><pre>${esc(JSON.stringify(t.gemini_schema, null, 2))}</pre></details>
      <details><summary>${i18n("tools.json")}</summary><pre>${esc(JSON.stringify(t.json_schema, null, 2))}</pre></details>
      <details><summary>${i18n("tools.lossyDetail")}</summary><pre>${esc(t.lossy_mappings.map((l) => l.path + "  " + (uiLang()==="en" ? "" : l.what)).join("\n"))}</pre></details></div>`).join("");
}
function renderProviders(cfg) {
  const note = cfg.note ? (uiLang() === "en" && window.AEOI_I18N && window.AEOI_I18N.hasCjk(cfg.note) ? i18n("cfg.note.browser") : cfg.note) + " · " : "";
  $("#providers").textContent = note + i18n("cfg.configured", { list: cfg.providers.filter((p) => p.configured).map((p) => p.provider).join(", ") || i18n("tools.none") }) + ` · ${cfg.spec} · ${i18n("cfg.tools", { n: cfg.tools.length })}`;
}
function refreshMathUiLabels() {
  const fmt = $("#num-format");
  if (fmt && fmt.parentElement) {
    fmt.parentElement.childNodes[0].textContent = i18n("hdr.format") + " ";
    fmt.title = i18n("hdr.format.title");
  }
  const selLab = $("#select-tools") && $("#select-tools").parentElement;
  if (selLab) {
    selLab.title = i18n("hdr.select.title");
    const box = $("#select-tools");
    selLab.innerHTML = "";
    selLab.appendChild(box);
    selLab.appendChild(document.createTextNode(" " + i18n("hdr.select")));
  }
  const bar = $("#direct-bar");
  if (bar) {
    const checked = $("#direct-mode") && $("#direct-mode").checked;
    bar.innerHTML = '<label title="' + i18n("direct.title") + '"><input type="checkbox" id="direct-mode"> ' + i18n("direct.label") + '</label> <span class="muted">' + i18n("direct.example") + '</span><div id="input-preview"></div>';
    $("#direct-mode").checked = !!checked;
    $("#direct-mode").addEventListener("change", (e) => {
      $("#input").placeholder = e.target.checked ? i18n("direct.ph") : i18n("ask.ph");
      updatePreview();
    });
    $("#input").placeholder = checked ? i18n("direct.ph") : i18n("ask.ph");
  } else if ($("#input") && !($("#direct-mode") && $("#direct-mode").checked)) {
    $("#input").placeholder = i18n("ask.ph");
  }
}
async function refreshLangUi() {
  if (window.AEOI_I18N) window.AEOI_I18N.applyDom();
  const n = $("#op-count");
  const saved = n ? n.textContent : "";
  if (window.AEOI_I18N) window.AEOI_I18N.applyDom();
  if (n && saved && saved !== "{n}") n.textContent = saved;
  refreshMathUiLabels();
  renderExamples();
  try {
    lastCfg = await B.config();
    renderProviders(lastCfg);
    $("#prompt").textContent = lastCfg.system_prompt;
  } catch { /* keep previous prompt */ }
  if (lastTools) renderToolsTab(lastTools);
  const empty = $("#trace p.muted");
  if (empty && $("#trace").children.length === 1) empty.innerHTML = i18n(document.getElementById("keys") ? "trace.empty.pages" : "trace.empty");
  if (window.AEOI_REFRESH_PROXY) window.AEOI_REFRESH_PROXY();
}

// ---------------------------------------------------------------- init
async function init() {
  if (window.AEOI_BACKEND_READY) B = await window.AEOI_BACKEND_READY;
  const cfg = await B.config();
  lastCfg = cfg;
  const sel = $("#model");
  for (const m of cfg.models) { const o = document.createElement("option"); o.value = o.textContent = m; sel.appendChild(o); }
  sel.value = cfg.default_model;
  $("#max-steps").value = cfg.max_steps;
  renderProviders(cfg);
  $("#prompt").textContent = cfg.system_prompt;
  const tools = await B.tools();
  lastTools = tools;
  renderToolsTab(tools);
  // deep link: /?model=mock:demo&ask=... preselects a model and sends a question (demos, smoke tests)
  const qp = new URLSearchParams(location.search);
  if (qp.get("model")) $("#model-custom").value = qp.get("model");
  if (qp.get("ask")) setTimeout(() => send(qp.get("ask")), 0);
  toolIndex = new Map(tools.map((t) => [t.name, t]));
  setupMathUi();
  renderExamples();
  document.querySelectorAll(".lang-toggle button").forEach((b) => b.addEventListener("click", () => {
    if (window.AEOI_I18N) window.AEOI_I18N.setLang(b.dataset.lang);
  }));
  window.addEventListener("aeoi:lang", () => { refreshLangUi(); });
}

$("#ask").addEventListener("submit", (e) => {
  e.preventDefault();
  const t = $("#input").value;
  $("#input").value = ""; updatePreview();
  if ($("#direct-mode") && $("#direct-mode").checked) { if (t.trim()) runDirect(t); } else send(t);
});
let previewTimer = 0;
$("#input").addEventListener("input", () => { clearTimeout(previewTimer); previewTimer = setTimeout(updatePreview, 150); });
// header: number format (MATLAB format short / long); under the input: direct-compute switch and live preview
function setupMathUi() {
  if (!$("#num-format")) {
    const lab = document.createElement("label");
    lab.innerHTML = i18n("hdr.format") + ' <select id="num-format" title="' + i18n("hdr.format.title") + '"><option value="short">format short</option><option value="long">format long</option></select>';
    $("#reset").before(lab);
    $("#num-format").value = numFormat;
    $("#num-format").addEventListener("change", (e) => setFormat(e.target.value));
  }
  if (!$("#select-tools")) {
    const lab = document.createElement("label");
    lab.title = i18n("hdr.select.title");
    lab.innerHTML = '<input type="checkbox" id="select-tools"> ' + i18n("hdr.select");
    $("#reset").before(lab);
    let on = true;
    try { on = localStorage.getItem("aeoi.selectTools") !== "off"; } catch { /* storage disabled */ }
    $("#select-tools").checked = on;
    $("#select-tools").addEventListener("change", (e) => { try { localStorage.setItem("aeoi.selectTools", e.target.checked ? "on" : "off"); } catch { /* storage disabled */ } });
  }
  if (!$("#direct-bar")) {
    const bar = document.createElement("div");
    bar.id = "direct-bar";
    bar.innerHTML = '<label title="' + i18n("direct.title") + '"><input type="checkbox" id="direct-mode"> ' + i18n("direct.label") + '</label> <span class="muted">' + i18n("direct.example") + '</span><div id="input-preview"></div>';
    $("#ask").before(bar);
    const ph = $("#input").placeholder;
    $("#direct-mode").addEventListener("change", (e) => {
      $("#input").placeholder = e.target.checked ? i18n("direct.ph") : i18n("ask.ph");
      updatePreview();
    });
  }
}
$("#input").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); $("#ask").requestSubmit(); } });
$("#reset").addEventListener("click", async () => {
  await B.reset(sessionId);
  workspace.clear(); formatHosts.clear();
  sessionId = newSession(); $("#chat").innerHTML = ""; $("#trace").innerHTML = '<p class="muted">' + i18n("trace.new") + '</p>';
});
document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll(".tabs button, .tab").forEach((x) => x.classList.remove("active"));
  b.classList.add("active"); $("#tab-" + b.dataset.tab).classList.add("active");
}));
init();
