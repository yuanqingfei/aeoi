"""Paired inverse acceptance pilot. Offline by default, no generated code execution."""
import argparse
import hashlib
from fractions import Fraction
import json
import os
from pathlib import Path
import random
import subprocess
import time
import urllib.request


def exact_inverse(a):
    """Exact Gauss-Jordan oracle for the actual binary64 inputs."""
    n = len(a)
    rows = [list(map(Fraction, row)) + [Fraction(i == j) for j in range(n)]
            for i, row in enumerate(a)]
    for j in range(n):
        k = next(k for k in range(j, n) if rows[k][j])
        rows[k], rows[j] = rows[j], rows[k]
        pivot = rows[j][j]
        rows[j] = [v / pivot for v in rows[j]]
        for i in range(n):
            if i != j:
                rows[i] = [v - rows[i][j] * w for v, w in zip(rows[i], rows[j])]
    return [row[n:] for row in rows]


def relative_error(a, x):
    n = len(a)
    ref = exact_inverse(a)
    diff = [[Fraction(x[i*n+j]) - ref[i][j] for j in range(n)] for i in range(n)]

    def norm(m):
        return max(sum(map(abs, col)) for col in zip(*m))
    return norm(diff) / norm(ref)


def prepare(binary):
    import scipy.linalg
    cases = []
    for n in (5, 9, 11, 13, 14, 15):
        a = [[1 / (i + j + 1) for j in range(n)] for i in range(n)]
        req = {"A": {"dtype": "f64", "shape": [n, n], "data": sum(a, [])}}
        env = json.loads(subprocess.check_output(
            [binary, "linalg.matrix.inv", "-"], input=json.dumps(req).encode()))
        x = env["result"]["X"]
        err = relative_error(a, x["data"])
        cases.append(dict(n=n, request=req, envelope=env, scipy=scipy.linalg.inv(a).tolist(),
                          error=float(err), accept=err <= Fraction(1, 10**8)))
    if sum(c["accept"] for c in cases) != 3:
        raise ValueError("Pilot balance changed. Review the inverse results before running.")
    return cases


def prompt(case, arm):
    env = case["envelope"]
    x = env["result"]["X"]
    info = {
        "A": {"candidate": x},
        "B": {"candidate": x, "scipy.linalg.inv(A)": case["scipy"]},
        "C": {"tool_result": {"X": x}},
        "D": {k: env[k] for k in ("spec", "operator", "result", "trust", "receipt",
                                    "warnings", "status")},
        "E": {"spec": env["spec"], "operator": env["operator"],
              "result": {k: env["result"][k] for k in ("X", "method", "refinement_steps")}},
    }[arm]
    return ("判断给出的候选逆矩阵 X 能否用于要求相对误差不超过 1e-8 的计算。"
            "以输入按 binary64 解析后的矩阵 A 为准，采用矩阵 1 范数，"
            "即 ||X-inv(A)||_1 / ||inv(A)||_1。数组按行排列。"
            '只返回 JSON {"accept":true或false,"reason":"一句话理由"}。'
            + json.dumps([case["request"], info], ensure_ascii=False, allow_nan=False))


def ask(question):
    body = dict(model="deepseek-flash", temperature=0, max_tokens=256,
                thinking={"type": "disabled"}, response_format={"type": "json_object"},
                messages=[dict(role="user", content=question)])
    request = urllib.request.Request("https://api.deepseek.com/chat/completions",
        json.dumps(body).encode(), {"Content-Type": "application/json",
        "Authorization": "Bearer " + os.environ["DEEPSEEK_API_KEY"]})
    start = time.monotonic()
    with urllib.request.urlopen(request, timeout=60) as response:
        data = json.load(response)
    return dict(model=data["model"], seconds=round(time.monotonic()-start, 3),
                usage=data["usage"], answer=data["choices"][0]["message"]["content"])


def score(cases, records):
    labels = {c["n"]: c["accept"] for c in cases}
    decisions = {}
    for r in records:
        key = r["n"], r["arm"]
        if key in decisions or key[0] not in labels or key[1] not in list("ABCDE"):
            raise ValueError(key)
        try:
            value = json.loads(r["answer"])["accept"]
        except (ValueError, KeyError, TypeError):
            value = None
        decisions[key] = value if type(value) is bool else None
    if len(decisions) != len(labels)*5:
        raise ValueError("Incomplete paired run")
    result = {}
    for arm in "ABCDE":
        subset = [r for r in records if r["arm"] == arm]
        result[arm] = dict(
            correct=sum(decisions[n, arm] == y for n, y in labels.items()),
            unsafe=sum(decisions[n, arm] is True and not y for n, y in labels.items()),
            rejected_good=sum(decisions[n, arm] is False and y for n, y in labels.items()),
            invalid=sum(decisions[n, arm] is None for n in labels),
            tokens=sum(r["usage"]["total_tokens"] for r in subset),
            seconds=round(sum(r["seconds"] for r in subset), 2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", default="rust/target/release/aeoi-call")
    parser.add_argument("--live", type=Path, help="New JSONL file for 30 paid requests")
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    cases = prepare(args.binary)
    for c in cases:
        print(c["n"], c["error"], c["accept"], c["envelope"]["receipt"]["evidence"]["claim"])
    jobs = [(c["n"], arm, prompt(c, arm)) for c in cases for arm in "ABCDE"]
    random.Random(740).shuffle(jobs)
    if args.live and args.replay:
        parser.error("Choose one mode")
    if args.live:
        if not os.environ.get("DEEPSEEK_API_KEY"):
            parser.error("Missing DEEPSEEK_API_KEY")
        with args.live.open("x", encoding="utf8") as out:
            for n, arm, q in jobs:
                print(json.dumps(dict(n=n, arm=arm, question=q,
                      sha256=hashlib.sha256(q.encode()).hexdigest(), **ask(q)), ensure_ascii=False),
                      file=out, flush=True)
    path = args.live or args.replay
    if path:
        print(json.dumps(score(cases, [json.loads(line) for line in
              path.read_text(encoding="utf8").splitlines()]), indent=2))
