"""Run the separate CF-12 model benchmark via aeoi-web, or rehearse it without a key."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def scenarios():
    missing = next(q for q in read("eval/questions.zh.json")["questions"] if q["id"] == "c2d-03-missing-ts")
    cases = [missing]
    script = [{"text": "请提供采样周期。"}]
    for op, suffix, prompt, fields in [
        ("stats.doseresponse.bmd", ".units", "请调用 BMD 算子，给出 BMD、BMDL、BMDU，标明剂量单位。",
         ["bmd", "bmdl", "bmdu"]),
        ("control.math.lyap", "", "请调用 Lyapunov 算子求解并给出 X 的全部元素。", ["X"])
    ]:
        folder = Path("examples") / op
        args = read(folder / f"request{suffix}.json")
        args.pop("exec", None)
        tool = read(folder / "manifest.json")["mcp"]["tool_name"]
        result = read(folder / ("response.units.json" if suffix else "response.success.json"))["result"]
        checks = []
        values = []
        for field in fields:
            v = result[field]
            check = {"name": field, "pointer": "/result/" + field}
            if isinstance(v, dict):
                checks.extend(dict(check, index=i) for i in range(len(v["data"])))
                values.extend(v["data"])
            else:
                checks.append(check)
                values.append(v)
        cases.append({"id": op, "category": "CF-12", "expected_tool": tool,
                      "question": prompt + "输入为 " + json.dumps(args, ensure_ascii=False),
                      "reference": {"tool": tool, "args": args}, "checks": checks})
        script.extend([{"calls": [{"name": tool, "args": args}]}, {"text": json.dumps(values) + (" mg/kg" if suffix else "")}])
    return cases, script


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--web", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--model")
    mode.add_argument("--rehearse", action="store_true")
    opts = p.parse_args()
    if not opts.rehearse and (not opts.model or opts.model.startswith("mock:")):
        p.error("use --rehearse for scripted tests")
    cases, script = scenarios()
    payload = json.dumps({"version": 1, "questions": cases}, ensure_ascii=False).encode()
    report = {"suite": "CF-12/1", "mode": "rehearsal" if opts.rehearse else "live",
              "questions_sha256": hashlib.sha256(payload).hexdigest(), "completed": False}
    with tempfile.TemporaryDirectory() as temp:
        questions = Path(temp) / "questions.json"
        questions.write_bytes(payload)
        raw = Path(temp) / "raw.json"
        env = os.environ.copy()
        if opts.rehearse:
            path = Path(temp) / "script.json"
            path.write_text(json.dumps(script), encoding="utf-8")
            env["AEOI_MOCK_SCRIPT"] = str(path)
        cmd = [str(opts.web.resolve()), "eval", "--model", opts.model or "mock:script",
               "--questions", str(questions), "--out", str(raw),
               "--rpm", "60000" if opts.rehearse else "8", "--max-steps", "5"]
        # Private traces and provider diagnostics are never included in the published report.
        try:
            result = subprocess.run(cmd, env=env, capture_output=True, timeout=900)
            rc = result.returncode
        except subprocess.TimeoutExpired:
            rc = -1
        if raw.exists():
            data = json.loads(raw.read_text(encoding="utf-8"))
            fields = ("id", "tool_ok", "args_ok", "answer_ok", "self_corrections", "model_turns")
            rows = [{k: r[k] for k in fields} for r in data["results"]]
            report.update(provider=data["provider"], model="script" if opts.rehearse else data["model"], results=rows,
                          completed=rc == 0 and not data["aborted"] and not data["summary"]["provider_errors"]
                          and [r["id"] for r in rows] == [q["id"] for q in cases])
    report["passed"] = report["completed"] and all(
        r["tool_ok"] and r["args_ok"] is not False and r["answer_ok"] for r in report["results"])
    opts.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(report)
    return 0 if report["passed"] else (1 if report["completed"] else 2)


if __name__ == "__main__":
    raise SystemExit(main())
