"""Independent scalar finite-volume references: SciPy Radau and high-precision matrix exponential."""
import hashlib
import json
from pathlib import Path

import mpmath as mp
import numpy as np
from scipy.integrate import solve_ivp

ROOT = Path(__file__).resolve().parents[2]
OP = "pde.parabolic.pdepe"
OUT = ROOT / "golden" / "mpmath" / OP / "0.6.0"
EX = ROOT / "examples" / OP
OUT.mkdir(parents=True, exist_ok=True)
mp.mp.dps = 60


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def case(family, req, expected=None, error=None):
    doc = dict(spec="aeoi/0.4", operator=OP, operator_version="0.6.0", case_family=family,
               request=req, reference_env={"engine": "SciPy Radau / mpmath", "dps": mp.mp.dps})
    if error:
        doc["expected_error"] = error
    else:
        doc["expected"] = {"u": expected.tolist()}
    # Independently predicted coarse-grid failures, including insulated geometries.
    if family == "heat" or family.startswith("insulated_"):
        doc["expect_postcondition_failed"] = ["space_consistent"]
        doc["expected_warnings"] = ["W.NUMERICAL.SPATIAL_RESOLUTION"]
    dest = OUT
    if error == "E.DOMAIN.NON_PARABOLIC" or "expected_warnings" in doc or family == "heat_refined":
        doc["operator_version"] = "0.8.0"
        dest = OUT.parent / "0.8.0"
        dest.mkdir(exist_ok=True)
    key = hashlib.sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest()[:12]
    dump(dest / f"{family}_{key}.json", doc)


def reference(t, rhs, y0, linear=False):
    sol = solve_ivp(rhs, (t[0], t[-1]), y0, t_eval=t, method="Radau", rtol=2e-12, atol=1e-14)
    assert sol.success
    if linear:
        A = mp.matrix(np.column_stack([rhs(0, v) for v in np.eye(len(y0))]).tolist())
        check = np.array([list(mp.expm(A * (s-t[0])) * mp.matrix(y0.tolist())) for s in t], float)
        np.testing.assert_allclose(check, sol.y.T, atol=2e-12, rtol=2e-12)
    return sol.y.T


zero = dict(kind="value", expr="0")
wall = dict(kind="flux", expr="0")
x = np.linspace(0, 1, 11)
t = [0, 0.01, 0.04, 0.1, 0.3]
base = dict(x=x.tolist(), t=t, c="1", f="ux", s="0", initial="sin(pi*x)", left=zero, right=zero)
heat = reference(t, lambda _, y: np.diff(np.pad(y, 1), 2)*100, np.sin(np.pi*x[1:-1]), True)
case("heat", base, np.pad(heat, ((0, 0), (1, 1))))
# Independent Radau and matrix exponential references after one spatial refinement.
xf = np.linspace(0, 1, 21)
fine = reference(t, lambda _, y: np.diff(np.pad(y, 1), 2)*400, np.sin(np.pi*xf[1:-1]), True)
case("heat_refined", dict(base,x=xf.tolist()), np.pad(fine, ((0,0),(1,1))))
assert np.max(abs(fine[:, 1::2] - heat)) > 1e-3
dump(EX / "request.json", base)
dump(EX / "request.error.json", dict(base, x=[0, 0.5, 0.5]))
dump(EX / "reference.scipy.json", {"u": np.pad(heat, ((0, 0), (1, 1))).tolist()})

# Non-uniform cells, insulated at both ends, including the singular radial origin.
z = np.array([0, 0.04, 0.1, 0.25, 0.5, 0.75, 1.])
edges = np.r_[0, (z[1:] + z[:-1])/2, 1]
for m in (0, 1, 2):
    volume = np.diff(edges**(m+1))/(m+1)
    def radial(_, y):
        return np.diff(edges**m * np.pad(np.diff(y)/np.diff(z), 1))/volume
    q = dict(base, x=z.tolist(), initial="1+x^2", left=wall, right=wall, m=m)
    coarse = reference(t, radial, 1+z**2, True)
    doubled = np.sort(np.r_[z, edges[1:-1]])
    faces = np.r_[0, (doubled[:-1]+doubled[1:])/2, 1]
    volumes = np.diff(faces**(m+1))/(m+1)
    def refined(_, y):
        return np.diff(faces**m * np.pad(np.diff(y)/np.diff(doubled), 1))/volumes
    fine = reference(t, refined, 1+doubled**2, True)
    assert np.max(abs(fine[:, ::2]-coarse)/np.maximum(1,abs(coarse))) > 1e-3
    case(f"insulated_m{m}", q, coarse)

q = dict(base, left=dict(kind="value", expr="1+t"), right=dict(kind="flux", expr="-k*u"),
         initial="1", params={"k": 0.2}, c="1+u^2", f="(1+u)*ux", s="-u")
def nonlinear(time, y):
    v = np.r_[1+time, y]
    flux = 10*np.diff(v+v*v/2)
    return (np.diff(np.r_[flux, -0.2*y[-1]])/np.r_[np.full(9, 0.1), 0.05]-y)/(1+y*y)
case("nonlinear_robin", q, np.column_stack((1+np.array(t), reference(t, nonlinear, np.ones(10)))))
dump(EX / "request.robin.json", q)
for name, changes, code in [
        ("backward", dict(f="-ux", t=[0,0.01]), "DOMAIN.NON_PARABOLIC"),
        ("degenerate", dict(f="0"), "DOMAIN.NON_PARABOLIC"),
        ("sign_change", dict(f="(0.005-t)*ux", t=[0,0.01]), "DOMAIN.NON_PARABOLIC"),
        ("duplicate", dict(x=[0, 0.5, 0.5]), "VALIDATION.GRID"),
        ("time_order", dict(t=[1, 0]), "VALIDATION.GRID"),
        ("radial_origin", dict(m=2), "VALIDATION.RANGE"),
        ("incompatible", dict(initial="1"), "VALIDATION.RANGE"),
        ("unknown", dict(f="D*ux"), "VALIDATION.EXPRESSION"),
        ("zero_c", dict(c="0"), "NUMERICAL.NON_FINITE_EVALUATION")]:
    case(name, dict(base, **changes), error="E."+code)
