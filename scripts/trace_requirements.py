"""Extract normative occurrences. Only reviewed rows count as mapped."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "conformance/requirements.tsv"
HEADER = ["id", "digest", "mode", "evidence"]
REPORT = ROOT / "reports/verification.md"
ERRORS = ROOT / "reports/error-coverage.tsv"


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
                source = (ROOT / file).resolve()
                if (not sep or not marker or not source.is_relative_to(ROOT) or
                        marker not in source.read_text(encoding="utf-8")):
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


def artifacts(rows, mapping):
    sys.path.insert(0, str(ROOT / "conformance"))
    import suite_identity as suite
    from error_coverage import inventory
    cases, contracts, _ = suite.load_cases(ROOT / "golden", ROOT / "examples", ROOT / "schemas")
    errors = inventory(contracts, cases)
    lines = ["operator\tcode\tstatus\tcases\texemption"]
    categories = {}
    for r in errors:
        category = r["code"].split(".")[1]
        state = "covered" if r["expected"] else "exempt" if r["exemption"] else "gap"
        categories.setdefault(category, Counter())[state] += 1
        lines.append("\t".join([r["operator"], r["code"], state, str(len(r["expected"])), r["exemption"] or "-"]))
    modes = ["auto", "manual", "na", "gap"]
    counts = Counter(mode for _, mode, _ in mapping.values())
    body = ["# 规范可验证性", "",
            "由 `python3 -I scripts/trace_requirements.py --write` 生成。CI 按仓库内容重新计算。", "",
            "## 要求追踪", "",
            "统计核心规范和全部算子契约中的 MUST 与 MUST NOT，每次出现计一项。排除代码块、关键词释义、标题与等级索引。"
            "同一条款可含多项要求。编号最后一段表示该条款内的出现顺序，text 表示未编号正文。", "",
            "自动映射表示已指定检查入口，实际结果以同一提交的 CI 报告为准。人工项仅分配了核验任务，"
            "没有计入自动验证。缺口包括仅有部分适用范围得到验证的条款。", "",
            "| 章节 | 要求 | 自动 | 人工 | 不适用 | 缺口 |", "|---|---:|---:|---:|---:|---:|"]
    for chapter in sorted({k.split("/")[0] for k in mapping}, key=lambda k: list(map(int, k.split(".")))):
        if chapter.startswith("10."):
            continue
        tally = Counter(v[1] for k, v in mapping.items() if k.startswith(chapter + "/"))
        body.append(f"| [§{chapter}](../spec-v0.4.md#sec-{chapter.replace('.', '-')}) | {sum(tally.values())} | "
                    + " | ".join(str(tally[m]) for m in modes) + " |")
    for label, tally in [("第 10 章", Counter(v[1] for k, v in mapping.items() if k.startswith("10."))),
                         ("总计", counts)]:
        body.append(f"| **{label}** | {sum(tally.values())} | " + " | ".join(str(tally[m]) for m in modes) + " |")
    body.extend(["", f"自动映射占 {counts['auto'] / len(mapping):.1%}。"
                 "可下载[追踪矩阵](../conformance/requirements.tsv)按证据类型筛选。", "",
                 "## CF-9 错误触发用例", "",
                 "按算子和错误码去重。统计 golden、领域反例和方法拒绝用例的静态预期，"
                 "回放产生的次生错误不计入覆盖。运行报告的 error_coverage.observed 记录实测通过的用例 ID。"
                 "详见[逐项清单](error-coverage.tsv)。", "",
                 "| 类别 | 声明 | 有用例 | 例外 | 缺口 |", "|---|---:|---:|---:|---:|"])
    categories["总计"] = sum(categories.values(), Counter())
    for category, tally in sorted(categories.items()):
        body.append(f"| {category} | {sum(tally.values())} | {tally['covered']} | {tally['exempt']} | {tally['gap']} |")
    body.extend(["", "### 领域例外", ""])
    body.extend(f"- `{r['operator']}` · `{r['code']}`。{r['exemption']}。" for r in errors if r["exemption"])
    body.extend(["", "## CF-10 方法验收", "",
                 "运行报告的 method_coverage 按实现实际登记的方法列出预期和执行数、数值通过数、失败和跳过。"
                 "没有数值通过项或存在跳过时，complete 为 false。算法输入选项与实现注册的方法分别处理。", "",
                 "## 自动证据与缺口", "", "| 要求 | 类型 | 检查位置或原因 |", "|---|---|---|"])
    for k, _, file, n, *_ in rows:
        _, mode, evidence = mapping[k]
        if mode == "manual":
            continue
        if mode == "auto":
            path, marker = evidence.split("#", 1)
            line = next(i for i, t in enumerate((ROOT / path).read_text(encoding="utf-8").splitlines(), 1) if marker in t)
            evidence = f"[`{marker}`](../{path}#L{line})"
        body.append(f"| [{k}](../{file}#L{n}) | {mode} | {evidence} |")
    return {REPORT: "\n".join(body) + "\n", ERRORS: "\n".join(lines) + "\n"}


def verify_run(path):
    sys.path.insert(0, str(ROOT / "conformance"))
    import suite_identity as suite
    from error_coverage import inventory
    cases, contracts, identity = suite.load_cases(ROOT / "golden", ROOT / "examples", ROOT / "schemas")
    report = json.loads(path.read_text(encoding="utf-8"))
    if report["suite_hash"] != identity["suite_hash"]:
        raise ValueError("report was produced by another suite or selection")
    results = suite.unique(report["cases"])
    missing = [r for r in inventory(contracts, cases, report["cases"]) if r["expected"] and not r["observed"]]
    methods = report["method_coverage"]
    expected = {(op, decl["method_id"]) for op, m in contracts.items()
                for decl in [m["receipt"], *m["receipt"].get("alternatives", [])]}
    if {(row["operator"], row["method"]) for row in methods} != expected:
        raise ValueError("expected a full reference implementation run")
    for case in cases:
        if case["_id"] not in results:
            raise ValueError(f"missing original case {case['_id']}")
        for op, mid in expected:
            if op != case["operator"]:
                continue
            trial = results.get(suite.derived_id("require", case, mid), {})
            if trial.get("requested_method") != mid or trial.get("parent_id") != case["_id"]:
                raise ValueError(f"missing method trial {mid}: {case['_id']}")
    if missing or any(row["expected"] != row["executed"] or row["failed"] for row in methods):
        raise ValueError(f"incomplete method execution or unobserved fixtures: {missing[:2]}")
    if any(c["result"] == "fail" for c in report["cases"]):
        raise ValueError("failed conformance cases")


def main():
    parser = argparse.ArgumentParser()
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--write", action="store_true", help="regenerate reports after matrix review")
    action.add_argument("--check", action="store_true", help="verify committed coverage reports")
    parser.add_argument("--run-report", type=Path, help="check full reference implementation observations")
    parser.add_argument("--list", action="store_true", help="show current requirements before review")
    args = parser.parse_args()
    rows = list(requirements())
    if args.list:
        for k, d, p, n, pos, text in rows:
            print(f"{k}\t{d}\t{p}:{n}\t{text[max(0, pos-24):pos+55]}")
        return
    mapping = load(rows)
    print(f"{len(mapping)} reviewed requirement mappings")
    if args.write or args.check:
        for path, expected in artifacts(rows, mapping).items():
            if args.write:
                path.write_text(expected, encoding="utf-8")
            elif path.read_text(encoding="utf-8") != expected:
                raise ValueError(f"stale report {path.name}: review and regenerate with --write")
    if args.run_report:
        verify_run(args.run_report)


if __name__ == "__main__":
    main()
