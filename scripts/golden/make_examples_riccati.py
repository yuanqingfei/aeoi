"""Example requests and python-control/scipy reference values for control.math.care, control.math.dare and
control.design.kalman (spec v0.4.31, 10.47 – 10.49). References: python-control 0.10.2 / scipy, NOT MATLAB.
Responses are written by scripts/regen_examples.py (Rust reference implementation)."""
import json, os
import numpy as np, scipy.linalg as sla, control as ct


def M(a):
    a = np.atleast_2d(np.asarray(a, dtype=float))
    return {"dtype": "f64", "shape": list(a.shape), "data": [float(x) for x in a.flatten(order="C")]}


def cl(v):
    v = sorted(np.asarray(v, dtype=complex).ravel(), key=lambda z: (z.real, -z.imag))
    return [[float(z.real), float(z.imag)] for z in v]


def W(op, name, obj):
    d = f"examples/{op}"; os.makedirs(d, exist_ok=True)
    json.dump(obj, open(f"{d}/{name}", "w"), indent=2, ensure_ascii=False); open(f"{d}/{name}", "a").write("\n")


def ex(rid, **kw):
    return dict(kw, exec={"request_id": rid})


# ---- care: double integrator (X = [[√3, 1], [1, √3]], K = [1, √3]); indefinite Q (X = diag(√2 − 1, √3 − 2)); no solution
op = "control.math.care"
A = np.array([[0., 1.], [0., 0.]]); B = np.array([[0.], [1.]])
W(op, "request.json", ex("req-care-001", A=M(A), B=M(B), Q=M(np.eye(2)), R=M([[1.0]])))
X, E, K = ct.care(A, B, np.eye(2), np.eye(1), method="scipy")
assert np.allclose(X, [[3 ** .5, 1], [1, 3 ** .5]], rtol=1e-14) and np.allclose(K, [[1, 3 ** .5]], rtol=1e-14)
ref = {"request.json": {"X": M(X), "K": M(K), "L": cl(E)}}
Ai = np.diag([-1., -2.]); Qi = np.diag([1., -1.])
W(op, "request.indefinite.json", ex("req-care-002-indefinite", A=M(Ai), B=M(np.eye(2)), Q=M(Qi), R=M(np.eye(2))))
X = sla.solve_continuous_are(Ai, np.eye(2), Qi, np.eye(2))
assert np.allclose(X, np.diag([2 ** .5 - 1, 3 ** .5 - 2]), rtol=1e-14, atol=1e-15)
ref["request.indefinite.json"] = {"X": M(X), "K": M(X), "L": cl(np.linalg.eigvals(Ai - X))}
W(op, "request.error.json", ex("req-care-003-no-solution", A=M([[0.0]]), B=M([[1.0]]), Q=M([[-1.0]]), R=M([[1.0]])))
W(op, "reference.python-control.json", ref)

# ---- dare: ZOH double integrator ts = 0.1 (same as the dlqr example); unit-circle unobservable mode
op = "control.math.dare"
T = 0.1; A = np.array([[1, T], [0, 1.]]); B = np.array([[T * T / 2], [T]])
W(op, "request.json", ex("req-dare-001", A=M(A), B=M(B), Q=M(np.eye(2)), R=M([[1.0]])))
X, E, K = ct.dare(A, B, np.eye(2), np.eye(1), method="scipy")
ref = {"request.json": {"X": M(X), "K": M(K), "L": cl(E)}}
th = 0.3
W(op, "request.error.json", ex("req-dare-002", A=M([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]]), B=M([[0.0], [1.0]]), Q=M(np.zeros((2, 2))), R=M([[1.0]])))
W(op, "reference.python-control.json", ref)

# ---- kalman: continuous double integrator with force noise (P = [[√2, 1], [1, √2]], L = [√2, 1]);
#      discrete ZOH double integrator; undetectable mode
op = "control.design.kalman"
A = np.array([[0., 1.], [0., 0.]]); C = np.array([[1., 0.]]); G = np.array([[0.], [1.]])
W(op, "request.json", ex("req-kalman-001", A=M(A), C=M(C), G=M(G), Qn=M([[1.0]]), Rn=M([[1.0]])))
L, P, E = ct.lqe(A, G, C, np.eye(1), np.eye(1))
assert np.allclose(P, [[2 ** .5, 1], [1, 2 ** .5]], rtol=1e-14) and np.allclose(L.ravel(), [2 ** .5, 1], rtol=1e-14)
ref = {"request.json": {"L": M(L), "P": M(P), "poles": cl(E)}}
Ad = np.array([[1, T], [0, 1.]]); Gd = np.array([[T * T / 2], [T]])
W(op, "request.discrete.json", ex("req-kalman-002-discrete", A=M(Ad), C=M(C), G=M(Gd), Qn=M([[1.0]]), Rn=M([[0.01]]), type="discrete"))
L, P, E = ct.dlqe(Ad, Gd, C, np.eye(1), 0.01 * np.eye(1))
Mi = P @ C.T @ np.linalg.inv(C @ P @ C.T + 0.01); Z = P - Mi @ C @ P
ref["request.discrete.json"] = {"L": M(L), "P": M(P), "poles": cl(E), "M": M(Mi), "Z": M((Z + Z.T) / 2)}
W(op, "request.error.json", ex("req-kalman-003-undetectable", A=M(np.diag([1., -2.])), C=M([[0., 1.]]), Qn=M(np.eye(2)), Rn=M([[1.0]])))
W(op, "reference.python-control.json", ref)
print("ok")
