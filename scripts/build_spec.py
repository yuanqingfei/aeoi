#!/usr/bin/env python3
"""Build the Chinese and English editions and check links in related documents (profiles/, docs/, CHANGELOG.md).
{{file:path}}  inlines a file verbatim.
{{jsonc:path}} inlines a JSON file re-indented, with numeric arrays longer than 16 elements shortened
               for readability (marked "…(+N)…"; the full content is in the file)."""
import argparse
import hashlib
import json
import pathlib
import re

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

# The two sources follow the same Markdown blocks. Prose may differ in length.
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--sync", action="store_true", help="record reviewed bilingual section changes")
parser.add_argument("--review-unchanged", action="append", default=[], metavar="ANCHOR",
                    help="acknowledge an editorial change requiring no change in the other language")
args = parser.parse_args()
if args.review_unchanged and not args.sync:
    parser.error("--review-unchanged requires --sync")

sources = {root / f"spec-v0.4{lang}.md": (root / f"spec-src{lang}.md").read_text(encoding="utf-8")
           for lang in ("", ".en")}
built = root / "spec-v0.4.md"
bad = []


def signature(line):
    # Compare protocol tokens even when ordinary English word order differs.
    links = re.findall(r"\]\(([^)\s]+)\)", line)
    aliases = {"spec-v0.4.en.md": "spec-v0.4.md", "roadmap/summary.en.md": "roadmap/summary.md"}
    return {
        "anchors": re.findall(r'<a id="([^"]+)"></a>', line),
        "headings": re.findall(r"^(#{1,6})(?: (\d+(?:\.\d+)*)\.?(?= ))?", line),
        "clauses": re.findall(r"^\s*- (?:\*\*)?([A-Z]+-\d+[a-z]?)\b", line),
        "keywords": re.findall(r"\b(?:MUST|SHOULD)(?: NOT)?\b|\bMAY\b", line),
        "code": sorted(re.findall(r"`([^`\n]+)`", line)),
        "numbers": sorted(re.findall(r"\d+(?:\.\d+)*", line)),
        "links": [aliases.get(link, link) for link in links],
        "fences": re.findall(r"^\s*(```.*|~~~.*)$", line),
        "tables": len(re.findall(r"(?<!\\)\|", line)) if line.startswith("|") else 0,
        "includes": re.findall(r"\{\{(.*?)\}\}", line.replace("roadmap/summary.en.md", "roadmap/summary.md")),
    }


def sections(text):
    chunks = {"intro": []}
    key = "intro"
    for line in text.splitlines():
        anchor = re.fullmatch(r'<a id="([^"]+)"></a>', line)
        if anchor:
            key = anchor[1]
            chunks[key] = []
        chunks[key].append(line)
    return chunks


def digest(lines):
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


zh, en = map(sections, sources.values())
if list(zh) != list(en):
    bad.append("Chinese and English section anchors or their order differ")
lock = root / "docs/spec-sync.json"
previous = json.loads(lock.read_text(encoding="utf-8")) if lock.exists() else {}
current = {}
review = set(args.review_unchanged)
for key, left in zh.items():
    if key not in en:
        continue
    right = en[key]
    if len(left) != len(right):
        bad.append(f"{key}: source line counts differ ({len(left)} vs {len(right)})")
    for i, (a, b) in enumerate(zip(left, right), 1):
        sa, sb = signature(a), signature(b)
        mismatch = [k for k in sa if sa[k] != sb[k]]
        if bool(a.strip()) != bool(b.strip()):
            mismatch.append("missing text")
        if mismatch:
            bad.append(f"{key} +{i}: bilingual mismatch in {', '.join(mismatch)}")
    current[key] = pair = {"zh": digest(left), "en": digest(right)}
    old = previous.get(key)
    if pair != old:
        if not args.sync:
            bad.append(f"{key}: unreviewed translation, run scripts/build_spec.py --sync after review")
        elif old and any(pair[k] == old[k] for k in pair):
            if key not in review:
                bad.append(f"{key}: one edition changed. Update both or review with --review-unchanged {key}")
            review.discard(key)
if review:
    bad.append(f"unused --review-unchanged: {sorted(review)}")
if not args.sync and previous.keys() - current.keys():
    bad.append("removed sections require a bilingual review with --sync")

def sub(m):
    kind, path = m.group(1), m.group(2)
    text = (root / path).read_text(encoding="utf-8")
    return text.rstrip("\n") if kind == "file" else compact(json.loads(text))
docs = {path: re.sub(r"\{\{(file|jsonc):([^}]+)\}\}", sub, src) for path, src in sources.items()}
# Check explicit navigation anchors and relative files before replacing the built spec.
out = docs[built]
profiles = sorted((root / "profiles").glob("10.*.md"))

for path in [root / "CHANGELOG.md", root / "docs/reference-impl.md",
             root / "roadmap/open-questions.md", root / "roadmap/design-notes.md",
             root / "roadmap/v1.md", *profiles]:
    docs[path] = path.read_text(encoding="utf-8")
anchors = {}
for path in sources:
    text = docs[path]
    ids = re.findall(r'<a id="([^"]+)"></a>', text)
    anchors[path] = set(ids)
    if len(ids) != len(anchors[path]):
        bad.append(f"{path.name}: duplicate navigation anchor")
    for section in re.findall(r"^#{2,3} (\d+(?:\.\d+)?)\.? ", text, re.M):
        if "sec-" + section.replace(".", "-") not in anchors[path]:
            bad.append(f"{path.name}: section {section} missing navigation anchor")
    if "{{" in text:
        bad.append(f"{path.name}: unexpanded include")
for d, text in docs.items():
    # Short codes are local to a section. A profile is one section, even
    # when it contains several operators or internal subheadings.
    if d in sources or d in profiles:
        seen, section = set(), d.stem
        for line in text.splitlines():
            heading = re.match(r"^#{2,3} (\d+(?:\.\d+)?)\.? ", line)
            if d in sources and heading:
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
        if dest in sources:
            if fragment and fragment not in anchors[dest]:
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
if args.sync:
    lock.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8")
for path in sources:
    path.write_text(docs[path], encoding="utf-8")
    print(path.name, len(docs[path].splitlines()), "lines")
