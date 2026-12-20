"""Extract normative occurrences. Only reviewed rows count as mapped."""
import argparse
import csv
import hashlib
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "conformance/requirements.tsv"
HEADER = ["id", "digest", "mode", "evidence"]


def requirements(root=ROOT):
    docs = [root / "spec-src.md", *sorted((root / "profiles").glob("10.*.md"))]
    for p in docs:
        core = p.name == "spec-src.md"
        section = "intro" if core else "10." + str(int(p.name.split(".")[1].split("-")[0]))
        clause, fence, counts = "", None, {}
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if re.match(r"^\s*(?:~~~|```)", line):
                fence = not fence
                continue
            if fence:
                continue
            heading = re.match(r"^#{2,3} (\d+(?:\.\d+)?)\.? ", line)
            if core and heading:
                section, clause = heading[1], ""
            tag = re.match(r"^- (?:\*\*)?([A-Z]+-\d+[a-z]?)\b", line)
            if tag:
                clause = tag[1]
            elif line and not line.startswith(" "):
                clause = ""
            text = " ".join(line.split())
            for token in re.finditer(r"\bMUST(?: NOT)?\b", text):
                # Include unnumbered paragraphs and table cells. Do not count
                # the keyword definition, heading and cross-reference as obligations.
                if text.startswith(("- 关键词 MUST /", "> ### ⚠ 内存序", "| L2 Trusted |")):
                    continue
                prefix = f"{section}/{clause or 'text'}"
                counts[prefix] = counts.get(prefix, 0) + 1
                key = f"{prefix}/{counts[prefix]}"
                digest = hashlib.sha256(text.encode()).hexdigest()[:20]
                yield key, digest, p.relative_to(root).as_posix(), n, token.start(), text


def load(rows, path=MATRIX):
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f, delimiter="\t")
        if next(reader, []) != HEADER:
            raise ValueError("invalid traceability matrix header")
        mapped = {}
        for key, digest, mode, evidence in reader:
            if key in mapped or mode not in {"auto", "manual", "na", "gap"} or not evidence.strip():
                raise ValueError(f"invalid or duplicate mapping: {key}")
            if mode == "auto":
                file, sep, marker = evidence.partition("#")
                if not sep or not marker or marker not in (ROOT / file).read_text(encoding="utf-8"):
                    raise ValueError(f"missing automatic check for {key}: {evidence}")
            mapped[key] = (digest, mode, evidence)
    actual = {k: d for k, d, *_ in rows}
    if len(actual) != len(rows):
        raise ValueError("duplicate requirement id")
    changed = [k for k, d in actual.items() if k not in mapped or mapped[k][0] != d]
    stale = sorted(mapped.keys() - actual.keys())
    if changed or stale:
        raise ValueError(f"review required: new/changed={changed}, removed={stale}")
    return mapped


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--list", action="store_true", help="show current requirements before review")
    args = parser.parse_args()
    rows = list(requirements())
    if args.list:
        for k, d, p, n, pos, text in rows:
            print(f"{k}\t{d}\t{p}:{n}\t{text[max(0, pos-24):pos+55]}")
        return
    mapping = load(rows)
    print(f"{len(mapping)} reviewed requirement mappings")


if __name__ == "__main__":
    main()
