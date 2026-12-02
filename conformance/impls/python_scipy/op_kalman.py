"""control.design.kalman (profile 10.49 KF-1 .. KF-8), written from the profile.

The estimator is the dual of care / dare (KF-4) on the same Riccati kernels. Error codes and
paths are mapped back to this operator's inputs (KF-6).
"""
import numpy as np

import aeoi_common as C
import aeoi_kernels as K
import aeoi_riccati as R
from aeoi_common import Fail

OP_ID = "control.design.kalman"
VERSION = "0.5.1"
METHOD_ID = "pyscipy:kalman:dual-care-dare"


def _manifest():
    errors = ["E.VALIDATION.SCHEMA", "E.VALIDATION.SHAPE", "E.VALIDATION.DTYPE", "E.VALIDATION.NON_FINITE",
              "E.VALIDATION.DIGEST_MISMATCH", "E.VALIDATION.REF_UNSUPPORTED", "E.VALIDATION.REF_FORBIDDEN",
              "E.VALIDATION.METHOD_UNAVAILABLE", "E.VALIDATION.NOT_SYMMETRIC", "E.VALIDATION.SHAPE",
              "E.DOMAIN.R_NOT_POSITIVE_DEFINITE", "E.DOMAIN.COVARIANCE_NOT_PSD", "E.DOMAIN.NOT_DETECTABLE",
              "E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG", "E.DOMAIN.SYMPLECTIC_UNIT_CIRCLE_EIG",
              "E.NUMERICAL.NO_CONVERGENCE", "E.RESOURCE.INPUT_TOO_LARGE", "E.INTERNAL.PANIC"]
    return C.base_manifest(
        OP_ID, VERSION,
        title="Steady-state Kalman estimator (Python second implementation)",
        description="稳态 Kalman 估计器：连续用 care 的对偶，离散用 dare 的对偶。离散返回预测型增益 L 以及新息增益 M 与后验协方差 Z。",
        category="design", tags=["control", "kalman", "estimator"],
        applicability={"preconditions": ["Rn 对称正定", "[[Qn,Nn],[Nnᵀ,Rn]] 半正定", "(C,A) 可检测"],
                       "not_for": ["量测含过程噪声直通（H ≠ 0）", "时变 Kalman"], "siso_only": False},
        provenance={"algorithm": "对偶问题 Ad=Aᵀ、Bd=Cᵀ、Qd=G Qn Gᵀ、Rd=Rn、Nd=G Nn，分别走 care / dare 的求解流程；"
                                 "L = Kdᵀ，P = Xd。离散预测型增益 L = (A P Cᵀ + G Nn)(C P Cᵀ + Rn)⁻¹，M = P Cᵀ(C P Cᵀ+Rn)⁻¹，Z = P − M C P。",
                    "references": [
                        {"type": "textbook", "cite": "B. D. O. Anderson, J. B. Moore, Optimal Filtering, Prentice-Hall 1979"}]},
        backend={"library": "aeoi-pyscipy aeoi_riccati (Python + numpy element-wise; no LAPACK)",
                 "routine": "op_kalman.Kalman.execute -> aeoi_riccati.solve_care / solve_dare",
                 "version": C.IMPL_VERSION, "binding": "native", "license": "MIT OR Apache-2.0"},
        determinism="platform_bitwise", tolerance_class="T2",
        sparse_support={}, encodings={"input": ["json", "b64"], "output": ["json", "b64"]},
        limits={"max_states_for_refinement": 200},
        accuracy_grade={"target": "B", "current": "C"},
        conformance={"target": "L2", "current": "L1"},
        errors=errors,
        warnings=["W.VALIDATION.SYMMETRIZED", "W.NUMERICAL.NEAR_UNDETECTABLE", "W.NUMERICAL.ILL_CONDITIONED"],
        receipt={"method_id": METHOD_ID,
                 "assumptions": [
                     {"id": "Rn_pd", "statement": "Rn 对称正定", "enforced_by": "error:E.DOMAIN.R_NOT_POSITIVE_DEFINITE"},
                     {"id": "cov_psd", "statement": "[[Qn,Nn],[Nnᵀ,Rn]] 半正定", "enforced_by": "error:E.DOMAIN.COVARIANCE_NOT_PSD"},
                     {"id": "detectable", "statement": "(C,A) 可检测", "enforced_by": "error:E.DOMAIN.NOT_DETECTABLE"}],
                 "exactness": {"class": "approximate", "bound_kind": "a_posteriori_heuristic"},
                 "postconditions": ["P_psd", "estimator_stable", "residual_small"],
                 "coverage": {"P_psd": "full", "estimator_stable": "full", "residual_small": "full"},
                 "guards": {"P_psd": ["/P"], "estimator_stable": ["/L", "/P", "/poles"], "residual_small": ["/P", "/L"]}},
    )


def _map_fail(e, discrete):
    """KF-6: map dual-problem paths and codes back to this operator."""
    code = e.code
    path = e.path or ""
    details = dict(e.details or {})
    rem = e.remediation
    # remap paths
    table = {"/B": "/C", "/Q": "/Qn", "/R": "/Rn", "/N": "/Nn", "/S": "/Nn", "/A": "/A"}
    for src, dst in table.items():
        if path == src or path.startswith(src + "/"):
            path = dst + path[len(src):]
            break
    if code == "E.DOMAIN.NOT_STABILIZABLE":
        code = "E.DOMAIN.NOT_DETECTABLE"
        msg = (e.args[0] if e.args else "").replace("不可镇定", "不可检测").replace("(A,B)", "(C,A)")
        # drop actuator-themed patches; keep ask_user, add C=I patch
        rem = [C.patch_remedy("measure_all_states", "用量测全部状态的补丁：C = I，Rn = I（要用户确认）",
                              [{"op": "replace", "path": "/C",
                                "value": C.dense_f64(np.eye(int((details.get("expected_rows") or 0) or 0)))}],
                              confidence="low", confirm=True)] if False else [C.ask_user("量测全部状态的示例补丁 C = I、Rn = I，要用户确认")]
        # simpler: don't invent a dimension-wrong patch
        rem = [C.ask_user("该不稳定（或 |λ|≥1）模态不出现在量测中；确认 C，或用量测全部状态的补丁 C = I、Rn = I"),
               C.ask_user("向用户确认量测矩阵")]
        e2 = Fail(code, msg or " (C,A) 不可检测", "/C", details, rem, retryable=False,
                  agent_hint="含行列顺序：row-major")
        raise e2
    if code == "E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG":
        # path /G or /Qn
        p = "/G"  # may be remapped below by caller if G was default
        raise Fail(code, e.args[0] if e.args else "过程噪声不激励虚轴上的模态",
                   p, details, [C.ask_user("未给 G 时可尝试 Qn ← Qn + 1e-6·I（要用户确认）"),
                                C.ask_user("确认过程噪声是否激励该模态")], retryable=False)
    if code == "E.DOMAIN.SYMPLECTIC_UNIT_CIRCLE_EIG":
        raise Fail(code, e.args[0] if e.args else "过程噪声不激励单位圆上的模态",
                   "/G", details, [C.ask_user("未给 G 时可尝试 Qn ← Qn + 1e-6·I（要用户确认）")], retryable=False)
    if code == "E.DOMAIN.R_NOT_POSITIVE_DEFINITE":
        raise Fail(code, (e.args[0] if e.args else "Rn 不是正定的").replace("/R", "/Rn"),
                   "/Rn", details, e.remediation, retryable=False)
    # rewrite any leftover /B /Q /R in message
    msg = e.args[0] if e.args else ""
    raise Fail(code, msg, path, details, rem, retryable=e.retryable, agent_hint=e.agent_hint)


class Kalman(C.Operator):
    OP_ID = OP_ID
    VERSION = VERSION
    MANIFEST = _manifest()

    def prepare(self, args):
        typ = args.get("type", "continuous")
        A = R.read_matrix(args, "A", "/A", square=True)
        n = A.shape[0]
        Cmat = R.read_matrix(args, "C", "/C", m=n)
        p = Cmat.shape[0]
        if "G" in args:
            G = R.read_matrix(args, "G", "/G", n=n)
            g_given = True
        else:
            G = np.eye(n)
            g_given = False
        w = G.shape[1]
        Qn = R.read_matrix(args, "Qn", "/Qn", square=True, n=w, m=w)
        Rn = R.read_matrix(args, "Rn", "/Rn", square=True, n=p, m=p)
        Nn = R.read_matrix(args, "Nn", "/Nn", n=w, m=p) if "Nn" in args else None
        tol = float(args["symmetry_tolerance"]) if "symmetry_tolerance" in args else R.SYMM_TOL_DEFAULT
        return dict(A=A, C=Cmat, G=G, Qn=Qn, Rn=Rn, Nn=Nn, type=typ, tol=tol,
                    n=n, p=p, w=w, g_given=g_given)

    def estimate(self, P):
        return {"states": P["n"], "outputs": P["p"], "type": P["type"]}

    def execute(self, P):
        warnings = []
        Qn, wq = R.symmetrize(P["Qn"], P["tol"], "/Qn")
        Rn, wr = R.symmetrize(P["Rn"], P["tol"], "/Rn")
        if wq:
            warnings.append(wq)
        if wr:
            warnings.append(wr)
        Nn = P["Nn"] if P["Nn"] is not None else np.zeros((P["w"], P["p"]))
        # KF-3: joint covariance MUST be PSD
        W = np.block([[Qn, Nn], [Nn.T, Rn]])
        if not R.is_psd(W):
            path = "/Nn" if P["Nn"] is not None else "/Qn"
            raise Fail("E.DOMAIN.COVARIANCE_NOT_PSD",
                       "噪声协方差 [[Qn, Nn], [Nnᵀ, Rn]] 不是半正定的（KF-3）",
                       path, {"min_eig": R.min_eig_sym(W), "fro": K.norm_fro(W)},
                       [C.ask_user("Qn、Rn、Nn 必须组成一个协方差；检查符号与尺度")],
                       retryable=False)
        # dual
        Ad = P["A"].T
        Bd = P["C"].T
        Qd = P["G"] @ Qn @ P["G"].T
        Rd = Rn
        Nd = P["G"] @ Nn
        discrete = P["type"] == "discrete"
        try:
            if discrete:
                out = R.solve_dare(Ad, Bd, Qd, Rd, Nd)
            else:
                out = R.solve_care(Ad, Bd, Qd, Rd, Nd)
        except Fail as e:
            # remap NEAR_UNCONTROLLABLE warning is inside out; errors here
            if e.code == "E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG" or e.code == "E.DOMAIN.SYMPLECTIC_UNIT_CIRCLE_EIG":
                path = "/G" if P["g_given"] else "/Qn"
                rem = [C.ask_user("过程噪声不激励该虚轴 / 单位圆模态")]
                if not P["g_given"]:
                    rem.insert(0, C.patch_remedy("regularize_Qn", "Qn ← Qn + 1e-6·I（要用户确认）",
                                                 [{"op": "replace", "path": "/Qn",
                                                   "value": C.dense_f64(Qn + 1e-6 * np.eye(Qn.shape[0]))}],
                                                 confidence="low", confirm=True))
                raise Fail(e.code, e.args[0] if e.args else e.code, path, e.details, rem, retryable=False)
            _map_fail(e, discrete)
        # map warnings
        for w in out["warnings"]:
            if w["code"] == "W.NUMERICAL.NEAR_UNCONTROLLABLE":
                w = dict(w)
                w["code"] = "W.NUMERICAL.NEAR_UNDETECTABLE"
                w["path"] = "/C"
                w["message"] = w["message"].replace("不可控", "不可检测").replace("(A,B)", "(C,A)")
            warnings.append(w)
        Pmat = out["X"]
        Kd = out["K"]          # row gain of the dual
        L = Kd.T
        typ = P["type"]
        if typ == "continuous":
            M = None
            Z = None
        else:
            # KF-2 discrete: L is the predictor gain (already Kd^T if the dual DARE used
            # K = (R + Bd^T X Bd)^{-1}(Bd^T X Ad + Nd^T), which transposes to
            # L = (A P C^T + G Nn) (C P C^T + Rn)^{-1}. Good.
            # Innovation gain M = P C^T (C P C^T + Rn)^{-1}; Z = P - M C P.
            Syy = P["C"] @ Pmat @ P["C"].T + Rn
            try:
                M = K.lu_solve(Syy, (Pmat @ P["C"].T).T).T
            except K.Singular:
                raise Fail("E.NUMERICAL.NO_CONVERGENCE", "新息协方差 C P Cᵀ + Rn 奇异", "/Rn", retryable=False)
            Z = Pmat - M @ P["C"] @ Pmat
            Z = 0.5 * (Z + Z.T)
        poles = K.sort_complex(K.eigvals(P["A"] - L @ P["C"]))[0]
        result = {"L": C.dense_f64(L), "P": C.dense_f64(Pmat),
                  "poles": C.dense_c128(poles.real, poles.imag),
                  "M": None if M is None else C.dense_f64(M),
                  "Z": None if Z is None else C.dense_f64(Z),
                  "type": typ}
        cond = dict(out["condition"])
        if "closed_loop_spectral_radius" in cond:
            cond["estimator_spectral_radius"] = cond.pop("closed_loop_spectral_radius")
        # rename X -> P in condition keys
        cond2 = {}
        for k, v in cond.items():
            cond2[k.replace("X", "P").replace("cond_P", "cond_P")] = v
        trust = {
            "convergence": {"applicable": True, "converged": True, **out["convergence"]},
            "residual": {"dual_rel_scaled": out["residual"],
                         "definition": "对偶 CARE/DARE 的缩放残差（KF-7，E-11b）"},
            "condition": cond2,
            "error_estimate": {"basis": "dual scaled residual（非严格上界）"},
            "checks": {"P_psd": bool(R.is_psd(Pmat)),
                       "estimator_stable": out["closed_loop_stable"],
                       "residual_small": bool(out["residual"] <= R.RES_SMALL),
                       "P_symmetric": bool(K.norm_fro(Pmat - Pmat.T) <= 1e-12 * (K.norm_fro(Pmat) or 1.0))},
            "accuracy_grade": "C", "credentials": None,
        }
        return result, trust, warnings
