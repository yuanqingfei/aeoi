"""control.math.dare (profile 10.48 DR-1 .. DR-6), written from the profile and dlqr 10.12."""
import aeoi_common as C
import aeoi_riccati as R
from aeoi_common import Fail

OP_ID = "control.math.dare"
VERSION = "0.5.0"
METHOD_ID = "pyscipy:dare:sda-newton-hewer"


def _manifest():
    errors = ["E.VALIDATION.SCHEMA", "E.VALIDATION.SHAPE", "E.VALIDATION.DTYPE", "E.VALIDATION.NON_FINITE",
              "E.VALIDATION.DIGEST_MISMATCH", "E.VALIDATION.REF_UNSUPPORTED", "E.VALIDATION.REF_FORBIDDEN",
              "E.VALIDATION.METHOD_UNAVAILABLE", "E.VALIDATION.NOT_SYMMETRIC",
              "E.DOMAIN.R_NOT_POSITIVE_DEFINITE", "E.DOMAIN.NOT_STABILIZABLE",
              "E.DOMAIN.SYMPLECTIC_UNIT_CIRCLE_EIG", "E.NUMERICAL.NO_CONVERGENCE",
              "E.RESOURCE.INPUT_TOO_LARGE", "E.INTERNAL.PANIC"]
    return C.base_manifest(
        OP_ID, VERSION,
        title="Discrete algebraic Riccati equation (Python second implementation)",
        description="离散代数 Riccati 方程的稳定化解 X、增益 K = (R+BᵀXB)⁻¹(BᵀXA+Sᵀ) 与闭环极点。Q 可以不定。",
        category="analysis", tags=["control", "riccati", "dare"],
        applicability={"preconditions": ["R 对称正定", "(A,B) 可镇定（|λ|≥1 的模态可控）"],
                       "not_for": ["广义（E ≠ I）Riccati"], "siso_only": False},
        provenance={"algorithm": "消去交叉项后作 PBH 可镇定性与单位圆可观性检验；结构保持倍增算法（SDA）求 DARE，"
                                 "再做至多 3 步 Newton–Hewer（自写实 Schur Bartels–Stewart 解离散 Lyapunov）。",
                    "references": [
                        {"type": "paper", "cite": "E. K.-W. Chu, H.-Y. Fan, W.-W. Lin, C.-S. Wang, Structure-preserving algorithms for periodic discrete-time algebraic Riccati equations, IJC 77(8), 2004",
                         "doi": "10.1080/00207170410001714988"},
                        {"type": "paper", "cite": "G. A. Hewer, An iterative technique for the computation of the steady state gains for the discrete optimal regulator, IEEE TAC 16(4), 1971",
                         "doi": "10.1109/TAC.1971.1099744"},
                    ]},
        backend={"library": "aeoi-pyscipy aeoi_riccati + aeoi_schur (Python + numpy element-wise; no LAPACK)",
                 "routine": "aeoi_riccati.solve_dare",
                 "version": C.IMPL_VERSION, "binding": "native", "license": "MIT OR Apache-2.0"},
        determinism="platform_bitwise", tolerance_class="T2",
        sparse_support={}, encodings={"input": ["json", "b64"], "output": ["json", "b64"]},
        limits={"max_newton_iterations": 3},
        accuracy_grade={"target": "B", "current": "C"},
        conformance={"target": "L2", "current": "L1"},
        errors=errors,
        warnings=["W.VALIDATION.SYMMETRIZED", "W.NUMERICAL.NEAR_UNCONTROLLABLE"],
        receipt={"method_id": METHOD_ID,
                 "assumptions": [
                     {"id": "R_pd", "statement": "R 对称正定", "enforced_by": "error:E.DOMAIN.R_NOT_POSITIVE_DEFINITE"},
                     {"id": "stabilizable", "statement": "(A,B) 可镇定", "enforced_by": "error:E.DOMAIN.NOT_STABILIZABLE"},
                     {"id": "no_unit_circle_pencil", "statement": "辛矩阵束在单位圆上没有特征值",
                      "enforced_by": "error:E.DOMAIN.SYMPLECTIC_UNIT_CIRCLE_EIG"}],
                 "exactness": {"class": "approximate", "bound_kind": "a_posteriori_heuristic"},
                 "postconditions": ["closed_loop_stable", "residual_small", "X_psd"],
                 "na_allowed": ["X_psd"],
                 "coverage": {"closed_loop_stable": "full", "residual_small": "full", "X_psd": "full"},
                 "guards": {"closed_loop_stable": ["/X", "/K", "/L"], "residual_small": ["/X", "/K"],
                            "X_psd": ["/X"]}},
    )


class Dare(C.Operator):
    OP_ID = OP_ID
    VERSION = VERSION
    MANIFEST = _manifest()

    def prepare(self, args):
        A = R.read_matrix(args, "A", "/A", square=True)
        n = A.shape[0]
        B = R.read_matrix(args, "B", "/B", n=n)
        m = B.shape[1]
        Q = R.read_matrix(args, "Q", "/Q", square=True, n=n, m=n)
        Rv = R.read_matrix(args, "R", "/R", square=True, n=m, m=m)
        S = R.read_matrix(args, "S", "/S", n=n, m=m) if "S" in args else None
        tol = float(args["symmetry_tolerance"]) if "symmetry_tolerance" in args else R.SYMM_TOL_DEFAULT
        return dict(A=A, B=B, Q=Q, R=Rv, S=S, tol=tol, n=n, m=m)

    def estimate(self, P):
        return {"states": P["n"], "inputs": P["m"]}

    def execute(self, P):
        import numpy as np
        warnings = []
        Q, wq = R.symmetrize(P["Q"], P["tol"], "/Q")
        Rv, wr = R.symmetrize(P["R"], P["tol"], "/R")
        if wq:
            warnings.append(wq)
        if wr:
            warnings.append(wr)
        S = P["S"] if P["S"] is not None else np.zeros((P["n"], P["m"]))
        out = R.solve_dare(P["A"], P["B"], Q, Rv, S)
        warnings.extend(out["warnings"])
        L = out["poles"]
        result = {"X": C.dense_f64(out["X"]), "K": C.dense_f64(out["K"]),
                  "L": C.dense_c128(L.real, L.imag), "weight_psd": bool(out["weight_psd"])}
        trust = {
            "convergence": {"applicable": True, "converged": True, **out["convergence"]},
            "residual": {"dare_rel_scaled": out["residual"],
                         "definition": "‖AᵀXA − X − (AᵀXB+S)(R+BᵀXB)⁻¹(BᵀXA+Sᵀ) + Q‖_F / (‖Q‖ + ‖X‖(1+‖A‖²) + (‖A‖‖X‖‖B‖+‖S‖)²/‖R‖)"},
            "condition": out["condition"],
            "error_estimate": {"basis": "scaled DARE residual / min|λ_i λ̄_j − 1|（非严格上界）"},
            "checks": {"closed_loop_stable": out["closed_loop_stable"],
                       "residual_small": bool(out["residual"] <= R.RES_SMALL),
                       "X_psd": out["X_psd"]},
            "accuracy_grade": "C", "credentials": None,
        }
        return result, trust, warnings
