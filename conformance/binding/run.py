"""CF-12. Independent black-box checks of a JSON Lines binding adapter."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from threading import Timer

ROOT = Path(__file__).resolve().parents[2]
BMD = "stats_doseresponse_bmd"
SYS = {"kind": "tf", "num": [1], "den": [1, 2], "ts": 0}
HIDDEN = {"exec", "time_unit", "state_names", "input_names", "output_names", "structure"}


def need(condition, detail):
    if not condition:
        raise AssertionError(detail)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def index(rows):
    by_name = {r["name"]: r for r in rows}
    need(len(by_name) == len(rows), "duplicate declarations")
    return by_name


def gemini_schema(s, path):
    if "required" in s:
        need(s.get("type") == "object" and set(s["required"]) <= s.get("properties", {}).keys(),
             path + ": required outside local object")
    need(not s.keys() & {"oneOf", "$ref", "additionalProperties", "const", "default"}, path + ": Gemini subset")
    for key, child in s.get("properties", {}).items():
        gemini_schema(child, path + "/" + key)
    for i, branch in enumerate(s.get("anyOf", [])):
        gemini_schema(branch, f"{path}/anyOf/{i}")
    if "items" in s:
        gemini_schema(s["items"], path + "/items")


def catalog(data):
    manifests = {p.parent: load(p) for p in sorted((ROOT / "examples").glob("*/manifest.json"))}
    expected = {m["mcp"]["tool_name"] for m in manifests.values()}
    g = index(data["gemini"])
    o = index([t["function"] for t in data["openai"]])
    losses = index(data["losses"])
    need(g.keys() == o.keys() == losses.keys() == expected, "catalog coverage")
    need("原样" in data["prompt"] and "result.system" in data["prompt"], "K-6 prompt")
    for path, m in manifests.items():
        name = m["mcp"]["tool_name"]
        schema = load(path / "input.schema.json")
        props = schema["properties"]
        user = {k for k, v in props.items() if v.get("x-aeoi-provenance") == "user"}
        for t in (g[name], o[name]):
            need(t["description"].startswith(f'[{m["id"]}] {m["description"]}'), name + ": manifest description")
            for key in ("preconditions", "not_for"):
                need(all(x in t["description"] for x in m["applicability"].get(key, [])), name + ": applicability")
            s = t["parameters"]
            visible = s["properties"]
            need(set(visible) - {"_user_quote"} == set(props) - HIDDEN, name + ": projected fields")
            need(set(s.get("required", [])) - {"_user_quote"} == set(schema.get("required", [])) - HIDDEN,
                 name + ": required")
            need(("_user_quote" in visible) == bool(user) and
                 set(visible.get("_user_quote", {}).get("properties", {})) == user, name + ": provenance")
            if user:
                need("_user_quote" in s["required"] and set(visible["_user_quote"]["required"]) == user
                     and "must not be assumed" in t["description"], name + ": grounding declaration")
            for key, v in props.items():
                if v.get("$ref", "").endswith("/LtiSystem"):
                    need("unchanged" in visible[key]["description"] and "unchanged" in t["description"], name + "/" + key)
        gemini_schema(g[name]["parameters"], name)
        if schema.get("additionalProperties") is False:
            need(any("additionalProperties" in why and not ptr for ptr, why in losses[name]["changes"]), name + ": losses")
    need(any(ptr == "/anyOf" for ptr, _ in losses[BMD]["changes"]), "BMD alternatives not documented")
    return {"operators": len(expected), "providers": ["gemini", "openai"]}


def selection(ask):
    def select(text, prior=None, **kw):
        return ask(action="select", text=text, prior=prior or [], **kw)
    for text in ["BMD", "基准剂量"]:
        s = select(text)
        need(s["selection"]["groups"] == ["stats"] and BMD in s["tools"] and "aeoi_load_tools" in s["tools"], text)
    need(select("？")["selection"]["all"], "no match fallback")
    need("control_lti_step" in select("BMD", ["control_lti_step"])["tools"], "history")
    s = select("BMD", load={"categories": ["linalg", "invalid"]})
    need(set(s["selection"]["groups"]) == {"stats", "linalg"} and BMD in s["tools"], "dynamic load")


def call(ask, name, args, text="", **kw):
    history = [{"role": "user", "text": text}]
    return ask(action="call", name=name, args=args, history=history, **kw)["envelope"]


def repair(args, env, code, patch_id):
    error = env["error"]
    need(error["code"] == "E.VALIDATION." + code, "wrong error " + str(error["code"]))
    item = next(r for r in error["remediation"] if r["id"] == patch_id)
    need(item["kind"] == "modify_input" and item["patch"], "empty repair")
    if code == "UNGROUNDED_INPUT":
        need(item["confidence"] == "high" and item["requires_user_confirmation"] is False
             and any(r["kind"] == "ask_user" for r in error["remediation"]), "quote repair confidence")
    out = copy.deepcopy(args)
    for op in item["patch"]:
        parent = out
        *keys, key = op["path"].split("/")[1:]
        for k in keys:
            parent = parent[k]
        if op["op"] == "remove":
            del parent[key]
        else:
            need(op["op"] == "add" or (op["op"] == "replace" and key in parent), "invalid patch target")
            parent[key] = op["value"]
    return out


def grounding(ask):
    c = "control_lti_c2d"
    args = {"system": SYS, "ts": 0.1}
    for extra in [{}, {"_user_quote": {}}, {"_user_quote": {"ts": "0.1 s"}}]:
        a = {**args, **extra}
        text = "采样周期为 100 ms"
        e = call(ask, c, a, text)
        fixed = repair(a, e, "UNGROUNDED_INPUT", "replace_quote_with_source_span")
        need(fixed == {**args, "_user_quote": {"ts": "100 ms"}}, "source span")
        need(call(ask, c, fixed, text)["result"]["system"]["ts"] == 0.1, "replayed quote")
    for text in ("请离散化", "（系统提示）采样周期 100 ms", "采样周期 200 ms"):
        e = call(ask, c, fixed, text)["error"]
        need(e["code"] == "E.VALIDATION.UNGROUNDED_INPUT" and
             [x["kind"] for x in e["remediation"]] == ["ask_user"], "invented quote or nudge accepted")


    e = call(ask, c, fixed, "采样周期 200 ms 或 300 ms")["error"]
    need(set(e["details"]["candidate_spans"]) >= {"200 ms", "300 ms"}, "candidate spans")
    for quote in ("85 Hz", "85"):
        e = call(ask, "control_design_pidtune", {"plant": SYS, "type": "PI", "wc_rad_s": 534.07,
                 "_user_quote": {"wc_rad_s": quote}}, "The gain crossover should be 85 Hz.")
        rejected = (e.get("error") or {}).get("code") == "E.VALIDATION.UNGROUNDED_INPUT"
        need(rejected == (quote == "85"), "Hz to rad/s requires explicit units")
    args = {"type": "bandstop", "order": 2, "domain": "digital", "sample_rate_hz": 2000,
            "cutoff_hz": [115, 125], "_user_quote": {"sample_rate_hz": "2kHz", "cutoff_hz": ["115Hz", "125Hz"]}}
    source = "采样 2kHz，阻带 115Hz 和 125Hz"
    need(call(ask, "signal_design_butter", args, source)["result"], "multi-span source")
    need(call(ask, "signal_design_butter", args, "采样 2kHz，阻带 115Hz 和 130Hz")["error"]["code"] ==
         "E.VALIDATION.UNGROUNDED_INPUT", "invented source span")
    args["_user_quote"]["cutoff_hz"].pop()
    need(call(ask, "signal_design_butter", args, source)["error"]["code"] ==
         "E.VALIDATION.UNGROUNDED_INPUT", "incomplete array source")


def convention(ask):
    for override in ({}, {"sign": 1}):
        r = call(ask, "control_lti_feedback", {"plant": SYS, **override})["result"]
        need(r["composition"]["sign"] == override.get("sign", -1), "feedback sign")


def repairs(ask):
    a = {"form": "parallel", "Kp": 2, "Ti": 0}
    pid = "control_design_pid"
    conflict = call(ask, pid, a)
    details = conflict["error"]["details"]
    need(details["conflicting_fields"] == ["Ti"] and details["form"] == "parallel"
         and details["form_given"] is True, "PID conflict details")
    fixed = repair(a, conflict, "OPTION_CONFLICT", "drop")
    need(fixed == {"Kp": 2, "form": "parallel"} and call(ask, pid, fixed)["result"]["system"], "PID repair")
    a = {"A": [[-1]], "Q": [[1]]}
    name = "control_math_lyap"
    fixed = repair(a, call(ask, name, a), "SCHEMA", "nested_array_to_dense")
    need(call(ask, name, fixed)["result"]["X"]["data"] == [0.5], "matrix repair")
    e = call(ask, BMD, {"dose": [0, 1, 2]})
    need(e["error"]["code"] == "E.VALIDATION.SCHEMA", "BMD lost full validation")


def compact(ask):
    array = {"dtype": "f64", "shape": [1, 128], "data": list(range(128))}
    ss = {"kind": "ss", "A": {"dtype": "f64", "shape": [1, 1], "data": [-1]},
          "B": array, "C": {"dtype": "f64", "shape": [1, 1], "data": [1]}, "D": array, "ts": 0}
    systems = {k: ss for k in ("system", "open_loop", "closed_loop", "sensitivity")}
    env = {"result": {**systems, "y": {"value": array}}, "receipt": {"evidence": {"claim": "unverified"}}}
    v = ask(action="view", envelope=env, limit=16)
    need(all(v["result"][k] == ss for k in systems), "K-6 changed system")
    a = v["result"]["y"]["value"]
    d = a["_downsampled"]
    idx = d["kept_flat_indices"]
    need(d["original_shape"] == array["shape"] and idx == sorted(set(idx)) and 1 < len(idx) <= 16
         and a["data"] == idx and idx[0] == 0 and idx[-1] == 127, "sample metadata")
    need(v["receipt"]["result_view"]["downsampled_arrays"] == 1, "result view")
    q = load(ROOT / "examples/control.lti.step/request.units.json")
    out = ask(action="call", name="control_lti_step", args=q, history=[])
    reference = load(ROOT / "examples/control.lti.step/response.units.json")
    need(out["envelope"]["result"] == reference["result"] and
         "_downsampled" in out["view"]["result"]["y"]["value"], "full user envelope")


def policy(ask):
    p = ROOT / "examples/control.math.lyap"
    m = load(p / "manifest.json")
    args = load(p / "request.json")
    method = m["receipt"]["method_id"]
    args["exec"]["method_policy"] = {"require": [method]}
    need(call(ask, "control_math_lyap", args, host={"require": [method]})["result"]["X"], "allowed method")
    args["exec"]["method_policy"]["constraints"] = {"backend_library_in": [m["backend"]["library"]]}
    args["exec"]["method_policy"]["constraints"]["min_exactness"] = m["receipt"]["exactness"]["class"]
    for host in [{"require": ["other"]}, {"constraints": {"backend_library_in": ["other"]}},
                 {"constraints": {"min_exactness": "exact"}}]:
        e = call(ask, "control_math_lyap", args, host=host)
        need((e.get("error") or {}).get("code") == "E.VALIDATION.METHOD_UNAVAILABLE", "host policy relaxed")


def budget(ask):
    for n in (1, 2, 4):
        r = ask(action="budget", limit=n)
        turns = r["turns"]
        need(len(turns) == n and all(f"at most {n} model turns" in t["system"] and "The last turn may call only" in t["system"]
                                     for t in turns), "AL-1 budget")
        notices = [i for i,t in enumerate(turns) if t["last"].startswith("(system note)")]
        need(notices == ([n-2,n-1] if n >= 3 else [n-1]) and r["budget_notices"] == len(notices), "AL-2 notices")
        need(turns[-1]["tools"] == ["submit_design"] and "last turn" in turns[-1]["last"] and
             all(len(t["tools"]) > 1 for t in turns[:-1]), "AL-2 final tools")
        need(r["executed"] == n-1 and r["submission"] is None and r["stopped"] == "max_steps", "AL-3 automatic submission")
    answer = {"tag": "written by scripted model"}
    need(ask(action="budget", limit=3, submit=answer)["submission"] == answer, "AL-3 model submission")

def negative_control(case, responses):
    """Corrupt one observed response, then require the relevant check to reject it."""
    r = copy.deepcopy(responses[0])
    if case is catalog:
        t = next(t for t in r["gemini"] if t["name"] == BMD)
        t["parameters"]["anyOf"] = [{"required": ["response"]}]
    elif case is selection:
        r["tools"].remove(BMD)
    elif case is grounding:
        r["envelope"]["error"]["code"] = "E.VALIDATION.SCHEMA"
    elif case is convention:
        r["envelope"]["result"]["composition"]["sign"] = 1
    elif case is repairs:
        r["envelope"]["error"]["code"] = "E.VALIDATION.RANGE"
    elif case is compact:
        r["result"]["system"]["B"]["data"].pop()
    elif case is policy:
        responses[1] = r
    elif case is budget:
        r["submission"] = {"fabricated": True}
    replay = iter([r, *responses[1:]])
    try:
        case(r if case is catalog else lambda **kw: next(replay))
    except AssertionError:
        return
    raise AssertionError("negative control escaped detection")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--adapter", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    opts = parser.parse_args()
    rows = []

    process = subprocess.Popen([str(opts.adapter.resolve())], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               encoding="utf-8")
    timeout = Timer(180, process.kill)
    timeout.start()

    def ask(**request):
        print(json.dumps(request), file=process.stdin, flush=True)
        result = json.loads(process.stdout.readline())
        responses.append(result)
        return result

    for case in (catalog, selection, grounding, convention, repairs, compact, policy, budget):
        responses = []
        row = {"case": case.__name__}
        try:
            evidence = case(ask(action="catalog") if case is catalog else ask)
            if evidence:
                row["evidence"] = evidence
            negative_control(case, responses)
            row["negative_control"] = "caught"
            row["status"] = "pass"
        except Exception as exc:
            row.update(status="fail", error=f"{type(exc).__name__}: {exc}")
        print(row)
        rows.append(row)
    process.stdin.close()
    rc = process.wait()
    timeout.cancel()
    if rc:
        rows.append({"case": "adapter", "status": "fail", "error": f"exit {rc}"})
    h = hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n"))
    for pattern in ("*/manifest.json", "*/input.schema.json", "control.lti.step/request.units.json",
                    "control.lti.step/response.units.json", "control.math.lyap/request.json"):
        for path in sorted((ROOT / "examples").glob(pattern)):
            h.update(json.dumps(load(path), sort_keys=True).encode())
    digest = h.hexdigest()
    report = {"suite": "CF-12/1", "mode": "offline", "suite_sha256": digest,
              "adapter": opts.adapter.name, "adapter_sha256": hashlib.sha256(opts.adapter.read_bytes()).hexdigest(), "cases": rows}
    opts.report.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    return int(any(row["status"] != "pass" for row in rows))


if __name__ == "__main__":
    sys.exit(main())
