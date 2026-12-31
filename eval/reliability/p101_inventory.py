"""P10.1 architecture inventory. Run from repository root with the full conformance JSON."""
import collections
import json
from pathlib import Path
import re
import sys

sys.path[:0] = ["conformance", "conformance/impls/python_scipy"]
from aeoi_conformance import RULES
import server as scipy_server


def read(p):
    return Path(p).read_text(encoding="utf8")


def secondary():
    def rpc(method, **params):
        return scipy_server.handle(dict(id=1,method=method,params=params))["result"]

    out = {}
    for tool in rpc("tools/list")["tools"]:
        op = scipy_server.BY_TOOL[tool["name"]]
        advertised = "target_relative_error" in tool["inputSchema"]["properties"]
        args = json.loads(read(f"examples/{op.OP_ID}/request.json"))
        if advertised:
            args["target_relative_error"] = 1e-14
        e = rpc("tools/call", name=tool["name"], arguments=args)["structuredContent"]
        estimate = (e.get("trust") or {}).get("error_estimate") or {}
        out[op.OP_ID] = dict(version=op.VERSION,target=advertised,status=e["status"],
                            assessment=estimate.get("accuracy_assessment"))
    return out


def main():
    conf = json.loads(read(sys.argv[1]))
    probes = json.loads(read(sys.argv[2]))["examples"]
    profiles = {}
    for lang in ("",".en"):
        links = {}
        for line in read("spec-src"+lang+".md").splitlines():
            if not line.startswith("| [10.") or "(profiles/" not in line:
                continue
            path = re.search(r"\((profiles/[^)]+)\)",line)[1]
            for name in re.findall(r"\(examples/([^/)]+)/\)",line):
                assert name not in links
                links[name] = path
        profiles[lang] = links
    assert profiles[""] == profiles[".en"], (len(profiles[""]),len(profiles[".en"]))
    sources = {}
    for crate in ("aeoi-numeric","aeoi-control"):
        for path in Path("rust",crate,"src").rglob("*.rs"):
            for i,line in enumerate(read(path).splitlines(),1):
                if not any(s in line for s in ("operator_struct!","operator_meta!","/manifest.json","operator!")):
                    continue
                for name in re.findall(r'"(?:[^"]*/examples/)?([a-z0-9_]+(?:\.[a-z0-9_]+){2})(?:/manifest.json)?"',line):
                    sources.setdefault(name,set()).add((path.as_posix(),i))
    py = secondary()
    init = scipy_server.handle(dict(id=1,method="initialize",params=dict(
        protocolVersion="2025-06-18", capabilities=dict(experimental=dict(aeoi=dict(
            spec=["aeoi/0.4"],request=["target_relative_error"],envelope=["accuracy_assessment"]))))))["result"]
    print("Python experimental.aeoi",init["capabilities"].get("experimental",{}).get("aeoi"),file=sys.stderr)
    versions = json.loads(read("conformance/reference_versions.json"))
    rows = []
    for f in sorted(Path("examples").glob("*/manifest.json")):
        m = json.loads(read(f))
        op = m["id"]
        path = profiles[""][op]
        body = read(path)
        hdr = next(l for l in body.splitlines() if "算子版本" in l)
        assert f'`{op}` {m["version"]}（容差类 {m["tolerance_class"]}' in hdr, (op,hdr)
        assert versions[op]["version"] == m["version"]
        src = sorted(sources.get(op,[]))
        assert len({p for p,i in src})==1,(op,src)
        inp,output = [json.loads(read(f.parent/(k+".schema.json"))) for k in ("input","output")]
        r = m["receipt"]
        post = r["postconditions"]
        guards = r.get("guards",{})
        coverage = {k:r.get("coverage",{}).get(k,"full") for k in post}
        for key in ("guards","coverage","na_allowed"):
            assert set(r.get(key,[]))<=set(post),(op,key)
        runs = [x for x in probes if x["id"]==op]
        assert runs and all(x["version"]==m["version"] and x["expected"]==x["status"] for x in runs)
        cases = [x for x in conf["cases"] if x["operator"]==op]
        errors = [x for x in conf["error_coverage"] if x["operator"]==op and x["declared"]]
        assert cases and any(x["claim"] for x in runs)
        rows.append(dict(id=op,version=m["version"],profile=path,source=src[0][0],line=src[0][1],
            tolerance=m["tolerance_class"],bound=r["exactness"]["bound_kind"],method=r["method_id"],
            target="target_relative_error" in inp["properties"],output=list(output.get("properties",{})),
            post=post,guards=guards,coverage=coverage,na=r.get("na_allowed",[]),
            diagnostics=sorted(set(k for x in runs for k in x["diagnostics"])),
            unknown_guard_roots=sorted({p for v in guards.values() for p in v if p.split("/")[1] not in output.get("properties",{})}),
            examples=len(runs),claims=collections.Counter(x["claim"] or "error" for x in runs),
            numeric=op in RULES,cf=collections.Counter(x["result"] for x in cases),
            methods=[x for x in conf["method_coverage"] if x["operator"]==op],
            errors=len(errors),errors_observed=sum(bool(x["observed"]) for x in errors),
            python=py.get(op)))
    assert len(rows)==len(profiles[""])==105 and len(py)==30
    assert {r["id"] for r in rows} == set(profiles[""]) == {x["operator"] for x in conf["cases"]}
    print(json.dumps(rows,ensure_ascii=False,indent=1))


if __name__=="__main__":
    main()
