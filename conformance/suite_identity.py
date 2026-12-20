"""Identity and reviewed reference compatibility for the wire suite (CF-11)."""
from hashlib import sha256
import json
from pathlib import Path
import re

VERSION = "0.5.0"
ROOT = Path(__file__).resolve().parent


def digest(obj):
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False,
                     separators=(",", ":")).encode("utf-8")
    return "sha256:" + sha256(raw).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def case_id(engine, case):
    return "/".join((engine, case["operator"], case["operator_version"],
                     case["case_family"], digest(case)))


def derived_id(group, parent, *args):
    return f"{group}/{parent['operator']}/{digest([group, parent['_id'], *args])}"


def unique(items):
    out = {}
    for row in items:
        key = row["case_id"]
        if key in out:
            raise ValueError(f"duplicate case_id: {key}")
        out[key] = row
    return out


def load_cases(golden, examples, schemas, operators=None, engines=None, root=ROOT):
    golden, examples, schemas = map(Path, (golden, examples, schemas))
    index = read(root / "reference_versions.json")
    selected = {op: entry for op, entry in index.items() if not operators or op in operators}
    if operators and operators - selected.keys():
        raise ValueError(f"unknown operators: {sorted(operators - selected.keys())}")
    expected = {(op, s) for op, entry in selected.items() for s in entry["stores"]
                if not engines or s.split("/")[0] in engines}
    if engines and engines - {s.split("/")[0] for _, s in expected}:
        raise ValueError("unknown or empty engine selection")
    cases, stores, dataset = [], set(), {}
    for path in sorted(golden.glob("*/*/*/*.json")):
        rel = path.relative_to(golden)
        engine, op, version, name = rel.parts
        if name.endswith("INDEX.json") or (operators and op not in operators) or (engines and engine not in engines):
            continue
        c = read(path)
        if (c["operator"], c["operator_version"]) != (op, version):
            raise ValueError(f"reference version or operator mismatch: {path}")
        stores.add((op, f"{engine}/{version}"))
        cid = case_id(engine, c)
        dataset[rel.as_posix()] = cid
        cases.append(dict(c, _id=cid, _file=str(path), _engine=engine))
    if not cases or stores != expected:
        raise ValueError(f"empty suite or incompatible stores: {sorted(stores ^ expected)}")
    unique({"case_id": c["_id"]} for c in cases)
    rules = {p.name: p.read_text(encoding="utf-8") for p in root.glob("*.py")}
    contracts = {p.relative_to(schemas).as_posix(): read(p) for p in schemas.rglob("*.json")}
    manifests = {}
    for op in sorted({o for o, _ in stores}):
        folder = examples / op
        parity = (folder / "parity.yaml").read_text(encoding="utf-8")
        rules[op + "/parity.yaml"] = parity
        rules[op + "/versions"] = selected[op]
        for store in selected[op]["stores"]:
            engine, version = store.split("/")
            pattern = re.escape(f"golden/{engine}/{op}/{version}/*.json")
            if not re.search(r"""(?:^|[,{ \t])golden_store:\s*["']?""" + pattern + r"""(?=["',}\s]|$)""",
                             re.sub(r"(?m)^\s*#.*$", "", parity), re.M):
                raise ValueError(f"missing golden_store in {op}/parity.yaml: {store}")
        for name in ("manifest.json", "input.schema.json", "output.schema.json"):
            contracts[f"examples/{op}/{name}"] = read(folder / name)
        m = manifests[op] = contracts[f"examples/{op}/manifest.json"]
        if (m["id"], m["version"]) != (op, selected[op]["version"]):
            raise ValueError(f"review reference compatibility for {op}@{m['version']}")
    if not engines and root == ROOT:
        import domain_cases
        for case in domain_cases.cases(manifests):
            cid = case_id("contract", case)
            dataset[cid] = cid
            cases.append(dict(case, _engine="contract", _id=cid))
        unique({"case_id": c["_id"]} for c in cases)
    parts = dict(suite_version=VERSION, dataset_hash=digest(dataset),
                 schema_hash=digest(contracts), rules_hash=digest(rules))
    return cases, manifests, dict(parts, suite_hash=digest(parts))
