"""Read P8 responses and compare local MCP adapters. No model or HTTP client."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import copy
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
PANEL = Path(__file__).with_name("p8-1008.jsonl")
SERVER = ROOT/"rust/target/release/aeoi-mcp"
META = "aeoi/cutoff_review"
MODELS = ("deepseek-flash","deepseek-v4-pro")
ARMS = ("structured","summary")


def records(path):
    return list(map(json.loads,path.read_bytes().splitlines()))


def expected(ref):
    v = ref["cutoff"].get("verdict")
    return v if v in ("consistent","inconsistent") else "unknown"


def analyze(refs):
    logs = records(ROOT/"reports/p8-model.jsonl")
    trials = {(r["case"],r["requested"],r["arm"]) for r in logs}
    if len(logs)!=4032 or trials!={(c,m,a) for c in refs for m in MODELS for a in ARMS}:
        raise ValueError("Incomplete P8 log")
    answered = [r for r in logs if "failure" not in r]
    sizes = Counter(r["case"] for r in answered)
    print("All responses",len(answered),"tokens",sum(r["usage"]["total_tokens"] for r in answered))
    print("lstsq inputs",Counter((v["tol_source"],expected(v)) for v in refs.values() if v["op"]=="lstsq"))
    for complete in (False,True):
        counts = defaultdict(Counter)
        by_verdict = Counter()
        for r in answered:
            case = r["case"]
            ref = refs[case]
            if ref["op"]!="lstsq" or (complete and sizes[case]!=4):
                continue
            try:
                answer = json.loads(r["answer"])
            except (TypeError,ValueError):
                answer = {}
            got = answer.get("cutoff") if isinstance(answer,dict) else None
            if got not in ("consistent","inconsistent","unknown"):
                got = "invalid"
            counts[r["requested"],r["arm"]][expected(ref),got] += 1
            if expected(ref)=="unknown" and got=="consistent":
                by_verdict[ref["verdict"]] += 1
        print("Complete only" if complete else "All lstsq responses")
        for key in sorted(counts):
            print(key,counts[key])
        print("Unsupported consistency by primary verdict",by_verdict)


def invoke(proc,row):
    command = dict(jsonrpc="2.0",id=row["id"],method="tools/call",params=row["params"])
    proc.stdin.write(json.dumps(command).encode()+b"\n")
    proc.stdin.flush()
    reply = json.loads(proc.stdout.readline())
    if reply["id"]!=row["id"]:
        raise ValueError("Response ID")
    result = reply["result"]
    if json.loads(result["content"][1]["text"])!=result["structuredContent"]:
        raise ValueError(("Envelope text",row["id"]))
    return result


def verify(baseline,refs):
    if hashlib.sha256(PANEL.read_bytes().replace(b"\r\n",b"\n")).hexdigest()!=(
            "335397cc30c2b3e6dac6caa54bc17f5cfbf78d9ffb60577ba3b9c6544835af02"):
        raise ValueError("Panel changed")
    rows = records(PANEL)
    if {r["id"] for r in rows}!=refs.keys():
        raise ValueError("Reference mismatch")
    counts = Counter()
    with ExitStack() as stack:
        procs = [stack.enter_context(subprocess.Popen([str(path)],stdin=subprocess.PIPE,
                 stdout=subprocess.PIPE)) for path in (baseline,SERVER)]
        for row in rows:
            case = row["id"]
            old,new = [invoke(proc,row) for proc in procs]
            for result in (old,new):
                result["structuredContent"].pop("timing",None)
            if old["structuredContent"]!=new["structuredContent"] or old["isError"]!=new["isError"]:
                raise ValueError(("Envelope changed",case))
            text = new["content"][0]["text"]
            detail = new.get("_meta",{}).get(META)
            if row["op"]!="lstsq":
                if text!=old["content"][0]["text"] or detail is not None:
                    raise ValueError(("Other operator",case))
                counts["other"] += 1
                continue
            ref = refs[case]
            state = ref["cutoff"].get("verdict","not_performed")
            if (detail["state"]!=state or detail["conclusion"]!=expected(ref)
                    or "Cutoff review: "+state+"." not in text
                    or not text.startswith("Accuracy of /X: "+ref["verdict"]+".")
                    or ("cutoff=unknown" in text)!=(expected(ref)=="unknown")):
                raise ValueError(("Evidence mismatch",case))
            counts[state] += 1
            plain = copy.deepcopy(row)
            del plain["params"]["arguments"]["target_relative_error"]
            off = invoke(procs[1],plain)
            if off["_meta"][META]!={"state":"not_performed","conclusion":"unknown","reason":"no_target"}:
                raise ValueError(("No target",case))
            counts["no_target"] += 1
        # Exact cutoff count exceeds the budget for a 40x40 Gram polynomial.
        args = dict(A=dict(dtype="f64",shape=[40,40],data=[float(i%41==0) for i in range(1600)]),
                    B=dict(dtype="f64",shape=[40],data=[1.]*40),tol=1.,target_relative_error=0.1)
        probe = dict(id="budget",params=dict(name="linalg.system.lstsq",arguments=args))
        result = invoke(procs[1],probe)
        if (result["_meta"][META]!={"state":"inconclusive","conclusion":"unknown","reason":"work_budget"}
                or "cutoff=unknown" not in result["content"][0]["text"]):
            raise ValueError("Over-budget evidence")
        args["tol"] = -1.
        error = invoke(procs[1],probe)
        if not error["isError"] or META in error.get("_meta",{}):
            raise ValueError("Error envelope acquired evidence")
        for proc in procs:
            proc.stdin.close()
            if proc.wait(timeout=30):
                raise RuntimeError("MCP failure")
    print("P8 adapter",counts,"plus budget and invalid-input probes passed")


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline",type=Path,help="Pre-P8.1 MCP binary for offline regression")
    args = parser.parse_args()
    refs = {r["case"]:r for r in records(ROOT/"reports/p8-local.jsonl")}
    analyze(refs)
    if args.baseline:
        verify(args.baseline,refs)
