"""SciPy scattered interpolation and exact nearest-neighbour tie checks, 10.98."""
import hashlib
import json
from pathlib import Path
from fractions import Fraction
import scipy
from scipy.interpolate import griddata
import numpy as np

OP = "interp.scattered.griddata"
VER = "0.4.0"
DIR = Path("golden/python-control") / OP / VER
DIR.mkdir(parents=True, exist_ok=True)
EX = Path("examples") / OP
ENV = {"engine": "scipy.interpolate.griddata, fractions.Fraction", "scipy": scipy.__version__,
       "numpy": np.__version__, "note": "NOT MATLAB output"}


def write(p, data):
    p.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf8")


def save(family, r, error=None, example=None):
    case = dict(spec="aeoi/0.4", operator=OP, operator_version=VER, case_family=family,
                request=r, reference_env=ENV)
    if error:
        case["expected_error"] = error
    else:
        xy = list(zip(r["x"], r["y"]))
        qq = list(zip(r["xq"], r["yq"]))
        method = r.get("method", "linear")
        values = griddata(np.array(xy), r["v"], np.array(qq), method=method)
        if method == "nearest":
            for k, (x, y) in enumerate(qq):
                d = [(Fraction(x)-a)**2 + (Fraction(y)-b)**2 for a, b in xy]
                tied = [r["v"][j] for j, z in enumerate(d) if z == min(d)]
                assert values[k] in tied
                values[k] = tied[0]
        case["expected"] = {"vq": [None if np.isnan(v) else float(v) for v in values]}
    key = hashlib.sha256(json.dumps(case, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:12]
    out = DIR / f"{family}_{key}.json"
    for old in DIR.glob(f"{family}_????????????.json"):
        if old != out:
            old.unlink()
    write(out, case)
    if example is not None:
        write(EX / f"request{example}.json", r)


r = dict(x=[0, 3, 0, 2, 1], y=[0, 0, 3, 2, 1], v=[2, 5, 10, 4, 9],
         xq=[0, 1, 1.5, 2, 3], yq=[0, 1, 0, 1, 3])
save("scattered", r, example="")
save("nearest", dict(r, method="nearest"), example=".nearest")
line = dict(x=[2, 0, 4], y=[1, 1, 1], v=[3, 4, 5], xq=[1, 3], yq=[2, 0])
save("ties", dict(line, method="nearest"))
save("collinear", line, "E.VALIDATION.GRID", ".error")
save("duplicates", dict(line, x=[1, 1, 2], method="nearest"), "E.VALIDATION.GRID")
save("shape", dict(r, yq=[0]), "E.VALIDATION.SHAPE")
save("singleton", dict(x=[1], y=[0], v=[8], xq=[-1], yq=[2], method="nearest"))
rng = np.random.default_rng(981)
for n in [3, 12, 45, 110]:
    x, y, v = rng.normal(size=(3, n)).tolist()
    xq, yq = rng.normal(size=(2, 30)).tolist()
    save(f"random_{n}", dict(x=x, y=y, v=v, xq=xq, yq=yq, method="linear"))
