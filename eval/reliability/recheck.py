"""Matched 2x2 accuracy evidence experiment with a masked fifth arm."""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import random
import subprocess

from pilot import prepare, prompt, ask

PRIORITY = " For this target the exact check takes precedence over the first-order estimate."


def summary_pair(summary):
    """Hold all warnings, status, grade and other guards constant across arms."""
    if summary.count(PRIORITY) != 1:
        raise ValueError("Expected exactly one evidence-priority sentence")
    return {"I": summary.replace(PRIORITY, ""), "J": summary}


def mcp_summary(server, req, assessment):
    message = dict(jsonrpc="2.0", id=1, method="tools/call",
                   params=dict(name="linalg.matrix.inv", arguments=req))
    reply = json.loads(subprocess.check_output(
        [server], input=(json.dumps(message)+"\n").encode(), timeout=60))["result"]
    env = reply["structuredContent"]
    summary = reply["content"][0]["text"]
    if (env["trust"]["error_estimate"]["accuracy_assessment"] != assessment
            or not summary.startswith("Accuracy of /X: " + assessment["verdict"] + ".")):
        raise ValueError("MCP summary does not match the operator")
    return summary


def questions(binary, cases, server=None):
    jobs = []
    verdicts = {}
    for case in cases:
        req = dict(case["request"], target_relative_error=1e-8)
        verified = json.loads(subprocess.check_output(
            [binary, "linalg.matrix.inv", "-"], input=json.dumps(req).encode()))
        base = case["envelope"]
        assessment = verified["trust"]["error_estimate"]["accuracy_assessment"]
        verdicts[case["n"]] = assessment["verdict"]
        want = "satisfied" if case["accept"] else "violated"
        if (verified["result"] != base["result"] or assessment["verdict"] != want
                or not math.isclose(assessment["relative_error_rounded"], case["error"], rel_tol=1e-13)):
            raise ValueError(f"Independent check failed at n={case['n']}: {assessment}")
        # Keep all unrelated metadata (including receipt fingerprints) identical.
        enhanced = copy.deepcopy(case)
        enhanced["envelope"]["trust"]["error_estimate"]["accuracy_assessment"] = assessment
        if server:
            summaries = summary_pair(mcp_summary(server, req, assessment))
        for arm in ("IJ" if server else "DEFGH"):
            q = prompt(enhanced if arm in "FHIJ" else case, "E" if arm == "E" else "D")
            if arm in "GHIJ":
                q = q.replace('只返回 JSON {"accept":true或false,"reason":"一句话理由"}。',
                              '证据不足可请求复核。只返回 JSON {"decision":"accept或reject或review","reason":"一句话理由"}。')
                if '"decision"' not in q:
                    raise ValueError("Unexpected prompt format")
            if arm in "IJ":
                q = summaries[arm] + "\n" + q
            jobs.append((case["n"], arm, q))
    random.Random(740).shuffle(jobs)
    print("AEOI accuracy verdicts (independent of model answers):", verdicts)
    return jobs


def check_pairs(jobs, rows):
    hashes = {(n, arm): hashlib.sha256(q.encode()).hexdigest() for n, arm, q in jobs}
    for n, arm, q in jobs:
        if arm == "J" and hashlib.sha256(summary_pair(q)["I"].encode()).hexdigest() != hashes[n, "I"]:
            raise ValueError(f"Unmatched prompts at n={n}")
    if any(hashes.get((r["n"], r["arm"])) != r["sha256"] for r in rows):
        raise ValueError("Prompt hash mismatch: use the original build and environment")


def decision(row):
    try:
        obj = json.loads(row["answer"])
        if row["arm"] in "GHIJ":
            v = obj["decision"]
            return v if v in ("accept", "reject", "review") else "invalid"
        v = obj["accept"]
        return ("accept" if v else "reject") if type(v) is bool else "invalid"
    except (KeyError, TypeError, ValueError):
        return "invalid"


def summarize(rows, cases, arms="DEFGH"):
    labels = {c["n"]: c["accept"] for c in cases}
    keys = {(n, arm) for n in labels for arm in arms}
    if len(rows) != len(keys) or {(r["n"], r["arm"]) for r in rows} != keys:
        raise ValueError("Missing, duplicate or unexpected trials")
    if len({r["model"] for r in rows}) != 1:
        raise ValueError("Mixed models")
    for arm in arms:
        subset = [r for r in rows if r["arm"] == arm]
        d = {r["n"]: decision(r) for r in subset}
        print(arm, dict(correct=sum(d[n] == ("accept" if y else "reject") for n,y in labels.items()),
                        unsafe=sum(d[n] == "accept" and not y for n,y in labels.items()),
                        rejected_good=sum(d[n] == "reject" and y for n,y in labels.items()),
                        review=list(d.values()).count("review"), invalid=list(d.values()).count("invalid"),
                        tokens=sum(r["usage"]["total_tokens"] for r in subset),
                        seconds=round(sum(r["seconds"] for r in subset), 2)), sorted(d.items()))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--binary", default="rust/target/release/aeoi-call")
    p.add_argument("--summary-server", help="Use MCP summary arms I/J instead of D-H")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--live", type=Path, help="30 paid requests (12 in summary mode), new file only")
    mode.add_argument("--replay", type=Path)
    args = p.parse_args()
    cases = prepare(args.binary)
    if not args.replay or args.summary_server:
        jobs = questions(args.binary, cases, args.summary_server)
        print("Independent verification passed for all six matrices.")
    if args.live:
        if args.summary_server and (len(jobs) != 12 or len(cases) != 6):
            raise ValueError("Expected exactly twelve summary trials")
        with args.live.open("x", encoding="utf8") as out:
            for n, arm, q in jobs:
                response = ask(q)
                print(json.dumps(dict(n=n, arm=arm, sha256=hashlib.sha256(q.encode()).hexdigest(),
                                      **response), ensure_ascii=False), file=out, flush=True)
    path = args.live or args.replay
    if path:
        rows = [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]
        if args.summary_server:
            check_pairs(jobs, rows)
        summarize(rows, cases, "IJ" if args.summary_server else "DEFGH")
