"""control.math.care (profile 10.47 AR-1 .. AR-6), written from the profile and lqr 10.3."""
import aeoi_common as C
import aeoi_kernels as K
import aeoi_riccati as R
from aeoi_common import Fail

OP_ID = "control.math.care"
VERSION = "0.5.2"
METHOD_ID = "pyscipy:care:hamiltonian-sign-newton-kleinman"


def _manifest():
    errors = ["E.VALIDATION.SCHEMA", "E.VALIDATION.SHAPE", "E.VALIDATION.DTYPE", "E.VALIDATION.NON_FINITE",
              "E.VALIDATION.DIGEST_MISMATCH", "E.VALIDATION.REF_UNSUPPORTED", "E.VALIDATION.REF_FORBIDDEN",
              "E.VALIDATION.METHOD_UNAVAILABLE", "E.VALIDATION.NOT_SYMMETRIC",
              "E.DOMAIN.R_NOT_POSITIVE_DEFINITE", "E.DOMAIN.NOT_STABILIZABLE",
              "E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG", "E.NUMERICAL.NO_CONVERGENCE",
              "E.RESOURCE.INPUT_TOO_LARGE", "E.INTERNAL.PANIC"]
    return C.base_manifest(
        OP_ID, VERSION,
        title="Continuous algebraic Riccati equation (Python second implementation)",
        description="连续代数 Riccati 方程的稳定化解 X、增益 K = R⁻¹(BᵀX+Sᵀ) 与闭环极点。Q 可以不定。",
        category="analysis", tags=["control", "riccati", "care"],
        applicability={"preconditions": ["R 对称正定", "Q、R 对称（或在 symmetry_tolerance 内）", "(A,B) 可镇定"],
                       "not_for": ["广义（E ≠ I）Riccati", "R 不定的 H∞ 形式"], "siso_only": False},
        provenance={"algorithm": "消去交叉项后作 PBH 可镇定性检验与辛平衡后的虚轴检验；对未平衡 Hamiltonian 做带行列式缩放的"
                                 "Newton 矩阵符号函数（Byers 1987），由 (sign(H)+I) 的列空间用 SVD 最小二乘得到 X（Roberts 1980），"
                                 "再做 K 型 Newton–Kleinman 缺陷校正（Bartels–Stewart 解 Lyapunov，自写实 Schur）。",
                    "references": [
                        {"type": "paper", "cite": "R. Byers, Solving the algebraic Riccati equation with the matrix sign function, Linear Algebra Appl. 85, 1987",
                         "doi": "10.1016/0024-3795(87)90222-9"},
                        {"type": "paper", "cite": "J. D. Roberts, Linear model reduction and solution of the algebraic Riccati equation by use of the sign function, IJC 32(4), 1980",
                         "doi": "10.1080/00207178008922881"},
                        {"type": "paper", "cite": "D. L. Kleinman, On an iterative technique for Riccati equation computations, IEEE TAC 13(1), 1968",
                         "doi": "10.1109/TAC.1968.1098829"},
                    ]},
        backend={"library": "aeoi-pyscipy aeoi_riccati + aeoi_schur (Python + numpy element-wise; no LAPACK)",
                 "routine": "aeoi_riccati.solve_care",
                 "version": C.IMPL_VERSION, "binding": "native", "license": "MIT OR Apache-2.0"},
        determinism="platform_bitwise", tolerance_class="T2",
        sparse_support={}, encodings={"input": ["json", "b64"], "output": ["json", "b64"]},
        limits={"max_states_for_refinement": 200, "max_newton_iterations": 20},
        accuracy_grade={"target": "B", "current": "C"},
        conformance={"target": "L2", "current": "L1"},
        errors=errors,
        warnings=["W.VALIDATION.SYMMETRIZED", "W.NUMERICAL.NEAR_UNCONTROLLABLE", "W.NUMERICAL.ILL_CONDITIONED"],
        receipt={"method_id": METHOD_ID,
                 "assumptions": [
                     {"id": "R_pd", "statement": "R 对称正定", "enforced_by": "error:E.DOMAIN.R_NOT_POSITIVE_DEFINITE"},
                     {"id": "stabilizable", "statement": "(A,B) 可镇定", "enforced_by": "error:E.DOMAIN.NOT_STABILIZABLE"},
                     {"id": "no_imag_hamiltonian", "statement": "Hamiltonian 在虚轴上没有特征值",
                      "enforced_by": "error:E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG"}],
                 "exactness": {"class": "approximate", "bound_kind": "a_posteriori_heuristic"},
                 "postconditions": ["closed_loop_stable", "residual_small", "X_psd"],
                 "na_allowed": ["X_psd"],
                 "coverage": {"closed_loop_stable": "full", "residual_small": "full", "X_psd": "full"},
                 "guards": {"closed_loop_stable": ["/X", "/K", "/L"], "residual_small": ["/X", "/K"],
                            "X_psd": ["/X"]}},
    )


class Care(C.Operator):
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
        if "S" in args:
            S = R.read_matrix(args, "S", "/S", n=n, m=m)
        else:
            S = None
        tol = float(args["symmetry_tolerance"]) if "symmetry_tolerance" in args else R.SYMM_TOL_DEFAULT
        return dict(A=A, B=B, Q=Q, R=Rv, S=S, tol=tol, n=n, m=m)

    def estimate(self, P):
        return {"states": P["n"], "inputs": P["m"]}

    def execute(self, P):
        warnings = []
        Q, wq = R.symmetrize(P["Q"], P["tol"], "/Q")
        Rv, wr = R.symmetrize(P["R"], P["tol"], "/R")
        if wq:
            warnings.append(wq)
        if wr:
            warnings.append(wr)
        S = P["S"] if P["S"] is not None else np_zeros(P["n"], P["m"])
        out = R.solve_care(P["A"], P["B"], Q, Rv, S)
        warnings.extend(out["warnings"])
        L = out["poles"]
        result = {"X": C.dense_f64(out["X"]), "K": C.dense_f64(out["K"]),
                  "L": C.dense_c128(L.real, L.imag), "weight_psd": bool(out["weight_psd"])}
        trust = {
            "convergence": {"applicable": True, "converged": True, **out["convergence"]},
            "residual": {"care_rel_scaled": out["residual"],
                         "definition": "‖ĀᵀX + XĀ − XGX + Q̄‖_F / (‖Q̄‖_F + 2‖Ā‖_F‖X‖_F + ‖G‖_F‖X‖_F²)"},
            "condition": out["condition"],
            "error_estimate": {"basis": "scaled CARE residual / cond(X)（非严格上界）"},
            "checks": {"closed_loop_stable": out["closed_loop_stable"],
                       "residual_small": bool(out["residual"] <= R.RES_SMALL),
                       "X_psd": out["X_psd"]},
            "accuracy_grade": "C", "credentials": None,
        }
        return result, trust, warnings


def np_zeros(n, m):
    import numpy as np
    return np.zeros((n, m))
