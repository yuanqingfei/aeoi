"""CF-9: RFC 6902 subset advertised by schemas/error.schema.json."""
from copy import deepcopy
import re


def apply_json_patch(doc, patch):
    if not isinstance(patch, list) or not patch:
        raise ValueError("empty patch")
    out = deepcopy(doc)
    for step in patch:
        op, path = step["op"], step["path"]
        if op not in ("add", "replace", "remove"):
            raise ValueError(f"unsupported patch operation {op}")
        value = deepcopy(step["value"]) if op != "remove" else None
        if path == "" and op != "remove":
            out = value
            continue
        if not path.startswith("/") or re.search(r"~(?![01])", path):
            raise ValueError(f"invalid pointer {path}")
        parts = [p.replace("~1", "/").replace("~0", "~") for p in path.split("/")[1:]]
        cur = out
        for i, key in enumerate(parts):
            last = i == len(parts) - 1
            if isinstance(cur, list):
                if last and op == "add" and key == "-":
                    cur.append(value)
                    break
                if not re.fullmatch("0|[1-9][0-9]*", key):
                    raise ValueError(f"invalid array index {key}")
                key = int(key)
                if last and op == "add":
                    if key > len(cur):
                        raise IndexError(path)
                    cur.insert(key, value)
                    break
            elif not isinstance(cur, dict):
                raise ValueError(f"scalar parent: {path}")
            if not last:
                cur = cur[key]
            elif op == "remove":
                del cur[key]
            else:
                if op == "replace" and isinstance(cur, dict) and key not in cur:
                    raise KeyError(path)
                cur[key] = value
    if not isinstance(out, dict):
        raise ValueError("patched arguments must be an object")
    return out
