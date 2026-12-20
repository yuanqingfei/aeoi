#!/usr/bin/env python3
"""spec-src.md → spec-v0.4.md, and a link check over the split documents (profiles/, docs/, CHANGELOG.md).
{{file:path}}  inlines a file verbatim.
{{jsonc:path}} inlines a JSON file re-indented, with numeric arrays longer than 16 elements shortened
               for readability (marked "…(+N)…"; the full content is in the file)."""
import json, re, pathlib
root = pathlib.Path(__file__).resolve().parents[1]

def compact(v, ind=0):
    pad = "  " * ind
    if isinstance(v, dict):
        if not v: return "{}"
        items = [f'{pad}  {json.dumps(k, ensure_ascii=False)}: {compact(x, ind + 1)}' for k, x in v.items()]
        return "{\n" + ",\n".join(items) + "\n" + pad + "}"
    if isinstance(v, list):
        if all(not isinstance(x, (dict, list)) for x in v) or all(isinstance(x, list) and len(x) == 2 and all(not isinstance(y, (dict, list)) for y in x) for x in v):
            el = [json.dumps(x, ensure_ascii=False, separators=(", ", ": ")) for x in v]
            if len(el) > 16:
                el = el[:6] + [f'"…(+{len(el) - 8})…"'] + el[-2:]
            line = "[" + ", ".join(el) + "]"
            if len(line) < 160 or len(el) <= 9: return line
        return "[\n" + ",\n".join(pad + "  " + compact(x, ind + 1) for x in v) + "\n" + pad + "]"
    return json.dumps(v, ensure_ascii=False)

src = (root / "spec-src.md").read_text(encoding="utf-8")
def sub(m):
    kind, path = m.group(1), m.group(2)
    text = (root / path).read_text(encoding="utf-8")
    return text.rstrip("\n") if kind == "file" else compact(json.loads(text))
out = re.sub(r"\{\{(file|jsonc):([^}]+)\}\}", sub, src)
# Check explicit navigation anchors and relative files before replacing the built spec.
bad = []
built = root / "spec-v0.4.md"
profiles = sorted((root / "profiles").glob("10.*.md"))
docs = {built: out}
for path in [root / "CHANGELOG.md", root / "docs/reference-impl.md",
             root / "roadmap/open-questions.md", root / "roadmap/design-notes.md",
             root / "roadmap/v1.md", *profiles]:
    docs[path] = path.read_text(encoding="utf-8")
anchors = re.findall(r'<a id="([^"]+)"></a>', out)
if len(set(anchors)) != len(anchors):
    bad.append("duplicate navigation anchor")
for section in re.findall(r"^#{2,3} (\d+(?:\.\d+)?)\.? ", out, re.M):
    if "sec-" + section.replace(".", "-") not in anchors:
        bad.append(f"section {section}: missing navigation anchor")
if "{{" in out:
    bad.append("unexpanded include")
for d, text in docs.items():
    # Short codes are local to a section. A profile is one section, even
    # when it contains several operators or internal subheadings.
    if d == built or d in profiles:
        seen, section = set(), d.stem
        for line in text.splitlines():
            heading = re.match(r"^#{2,3} (\d+(?:\.\d+)?)\.? ", line)
            if d == built and heading:
                section = heading[1]
            clause = re.match(r"^- (?:\*\*)?([A-Z]+-\d+[a-z]?)\b", line)
            if clause:
                key = (section, clause[1])
                if key in seen:
                    bad.append(f"{d.name}: duplicate clause {section} {clause[1]}")
                seen.add(key)
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if "://" in target or target.startswith("mailto:"):
            continue
        name, _, fragment = target.partition("#")
        dest = (d.parent / name).resolve() if name else d
        if dest == built:
            if fragment and fragment not in anchors:
                bad.append(f"{d.relative_to(root)}: unknown anchor {target}")
        elif dest == root / "roadmap/open-questions.md" and fragment:
            if f"### {fragment.upper()}" not in docs[dest].splitlines():
                bad.append(f"{d.relative_to(root)}: unknown question {target}")
        elif not dest.exists():
            bad.append(f"{d.relative_to(root)}: {target}")

# Cross-check the chapter 10 index, contract headers and generated manifests.
registered = {}
index = {}
for section, file, links in re.findall(r"^\| \[(10\.\d+)\]\((profiles/[^)]+)\) \| ([^|]+) \|", out, re.M):
    if section in index:
        bad.append(f"duplicate section {section}")
    index[section] = (file, re.findall(r"\[`([\w.]+)`\]\(examples/\1/\)", links))
for p in profiles:
    section = f"10.{int(p.name.split('.')[1].split('-')[0])}"
    header = docs[p].splitlines()[:8]
    if not header or not re.match(r"^#+ " + re.escape(section) + r"\b", header[0]):
        bad.append(f"{p.name}: expected section {section} in title")
    entries = re.findall(r"`([\w.]+)` (\d+\.\d+\.\d+)（容差类 (T\d+)", "\n".join(header))
    if not entries or index.pop(section, None) != (p.relative_to(root).as_posix(), [k for k, _, _ in entries]):
        bad.append(f"{p.name}: operator list differs from chapter 10 or missing version header")
    for op, version, tolerance in entries:
        if op in registered:
            bad.append(f"{op}: duplicate contract in {registered[op]} and {p.name}")
        registered[op] = p.name
        path = root / "examples" / op / "manifest.json"
        if not path.is_file():
            bad.append(f"{p.name}: missing {op} manifest")
            continue
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if (op, version, tolerance) != (manifest["id"], manifest["version"], manifest["tolerance_class"]):
            bad.append(f"{p.name}: {op} id, version or tolerance differs from manifest")
for section in index:
    bad.append(f"{section}: no matching profile")
for path in sorted((root / "examples").glob("*/manifest.json")):
    if path.parent.name not in registered:
        bad.append(f"{path.parent.name}: missing profile")
print(len(docs), "documents,", len(registered), "operators,", len(bad), "problems")
for b in bad:
    print("  error:", b)
if bad:
    raise SystemExit(1)
built.write_text(out, encoding="utf-8")
print("spec-v0.4.md", len(out.splitlines()), "lines")
