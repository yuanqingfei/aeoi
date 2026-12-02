"""Shared continuous / discrete algebraic Riccati solvers (profiles 10.47–10.49, 10.3, 10.12).

Algorithms from the profiles: Hamiltonian matrix sign (Byers / Roberts) + Newton–Kleinman
for CARE; structure-preserving doubling (SDA) + Newton–Hewer for DARE. Lyapunov steps use
the self-written real Schur / Bartels–Stewart kernel (aeoi_schur). No scipy.linalg.solve_*_are
and no numpy.linalg / LAPACK on the result path.
"""
from __future__ import annotations

import math

import numpy as np

import aeoi_common as C
import aeoi_kernels as K
import aeoi_schur as Schur
from aeoi_common import Fail
from aeoi_kernels import NoConvergence, Singular

# lqr 0.3.0 / AR-3 thresholds
PBH_FAIL = 1e-10
PBH_WARN = 1e-6
IMAG_SUSPECT_U = 1e3          # 10^3 u ||H||_1 after symplectic balancing
NEAR_IMAG_REL = 1e-6          # |Re λ| ≤ 1e-6 ||Ā||_F
MARGIN_U = 1e3                # closed-loop margin: max Re λ ≥ -10^3 u ||Acl||_1
WEIGHT_PSD_REL = 1e-10
RES_SMALL = 1e-8
RES_FAIL = 1e-6
SYMM_TOL_DEFAULT = 1e-10      # input-schema default (profile cites lqr.symmetry_tolerance)


class RiccatiError(Fail):
    """A structured AEOI error raised from the shared solver (path already mapped)."""


def read_matrix(args, name, path, square=False, allow_rect=False, n=None, m=None):
    arr = C.read_array(args[name], path, allowed=("f64", "i64"))
    A = arr.values.astype(float)
    if A.ndim != 2:
        raise Fail("E.VALIDATION.SHAPE", f"{path} 的 shape 是 {arr.shape}；要求二维矩阵",
                   path + "/shape", {"shape": arr.shape}, [C.ask_user("提供二维矩阵（row-major）")])
    r, c = A.shape
    if square and r != c:
        raise Fail("E.VALIDATION.SHAPE", f"{path} 应为方阵，这里是 {arr.shape}",
                   path + "/shape", {"shape": arr.shape}, [C.ask_user("提供方阵")])
    if n is not None and r != n:
        raise Fail("E.VALIDATION.SHAPE", f"{path} 的行数是 {r}，与期望的 {n} 不一致",
                   path + "/shape", {"shape": arr.shape, "expected_rows": n},
                   [C.ask_user("使各矩阵维数一致")])
    if m is not None and c != m:
        raise Fail("E.VALIDATION.SHAPE", f"{path} 的列数是 {c}，与期望的 {m} 不一致",
                   path + "/shape", {"shape": arr.shape, "expected_cols": m},
                   [C.ask_user("使各矩阵维数一致")])
    return A


def symmetrize(M, tol, path):
    """AR-2 / lqr symmetry rule. Returns (Ms, warning_or_None)."""
    M = np.asarray(M, dtype=float)
    d = M - M.T
    mad = float(np.max(np.abs(d))) if d.size else 0.0
    scale = float(np.max(np.abs(M))) if M.size else 0.0
    rel = mad / scale if scale > 0 else mad
    if rel > tol:
        # locate the worst entry
        idx = np.unravel_index(int(np.argmax(np.abs(d))), d.shape)
        raise Fail("E.VALIDATION.NOT_SYMMETRIC",
                   f"{path} 不对称：max|a_ij−a_ji| = {mad:.3e}，相对 {rel:.3e}，超过 symmetry_tolerance = {tol:g}",
                   path, {"max_abs_diff": mad, "relative": rel, "i": int(idx[0]), "j": int(idx[1]),
                          "symmetry_tolerance": tol},
                   [C.patch_remedy("symmetrize", f"把 {path} 换成 (A+Aᵀ)/2",
                                   [{"op": "replace", "path": path,
                                     "value": C.dense_f64(0.5 * (M + M.T))}],
                                   confidence="high", confirm=True),
                    C.ask_user("确认矩阵是否录错（含行列顺序）")])
    Ms = 0.5 * (M + M.T)
    warn = None
    if mad > 0.0:
        warn = {"code": "W.VALIDATION.SYMMETRIZED",
                "message": f"{path} 不对称（相对 {rel:.3e}）已按 (A+Aᵀ)/2 对称化，未超出 symmetry_tolerance = {tol:g}",
                "path": path,
                "details": {"max_abs_diff": mad, "relative": rel, "symmetry_tolerance": tol}}
    return Ms, warn


def require_pd(M, path, code="E.DOMAIN.R_NOT_POSITIVE_DEFINITE"):
    """Cholesky test (same kernel as linalg.decomp.chol). Returns the upper factor R."""
    R, fail = K.cholesky_upper(M)
    if fail is not None:
        j, d = fail
        raise Fail(code,
                   f"{path} 不是正定的：Cholesky 在第 {j} 列失败，主元 d = {d:.3e}",
                   path, {"column": int(j), "pivot": float(d)},
                   [C.ask_user("确认该权重矩阵为正定；必要时增大对角")],
                   retryable=False)
    return R


def min_eig_sym(W):
    """Smallest eigenvalue of a real symmetric matrix (via the Francis eigvals kernel)."""
    ev = K.eigvals(0.5 * (W + W.T))
    return float(np.min(ev.real)) if ev.size else 0.0


def is_psd(W, rel=WEIGHT_PSD_REL):
    nrm = K.norm_fro(W)
    return min_eig_sym(W) >= -rel * max(nrm, 0.0)


def chol_solve(Rfac, B):
    """Solve (R^T R) X = B given the upper Cholesky factor, with up to 4 residual refinements."""
    # forward: R^T Y = B, back: R X = Y
    def solve_once(rhs):
        # R is upper
        n = Rfac.shape[0]
        vec = rhs.ndim == 1
        b = rhs.reshape(n, -1).copy()
        y = np.zeros_like(b)
        for i in range(n):
            y[i] = (b[i] - Rfac[:i, i] @ y[:i]) / Rfac[i, i]
        x = np.zeros_like(b)
        for i in range(n - 1, -1, -1):
            x[i] = (y[i] - Rfac[i, i + 1:] @ x[i + 1:]) / Rfac[i, i]
        return x[:, 0] if vec else x

    x = solve_once(B)
    RtR = Rfac.T @ Rfac
    for _ in range(4):
        r = B - RtR @ x if B.ndim == 2 else B - RtR @ x
        if (K.norm_fro(r) if r.ndim == 2 else math.sqrt(float(np.dot(r, r)))) == 0.0:
            break
        x = x + solve_once(r)
    return x


def inv_via_chol(Rmat):
    """Inverse of a SPD matrix given as the original matrix (factor inside)."""
    fac = require_pd(Rmat, "/R")
    return chol_solve(fac, np.eye(Rmat.shape[0]))


def pbh_min(A, B, lam):
    """σ_min([A−λI, B]) for possibly complex λ."""
    n = A.shape[0]
    M = np.concatenate([A - lam * np.eye(n), B], axis=1)
    if abs(np.asarray(lam).imag) == 0 and np.isrealobj(A) and np.isrealobj(B):
        return Schur.sigma_min_real(np.real(M))
    return Schur.sigma_min_complex(M)


def pbh_obs_min(A, Q, lam):
    """σ_min([A−λI; Q])."""
    n = A.shape[0]
    top = A - lam * np.eye(n)
    M = np.concatenate([top, Q], axis=0)
    if abs(np.asarray(lam).imag) == 0 and np.isrealobj(A) and np.isrealobj(Q):
        return Schur.sigma_min_real(np.real(M))
    return Schur.sigma_min_complex(M)


def pbh_stabilizable(A, B, discrete=False):
    """Return (ok, min_margin, near, bad_lambda)."""
    ev = K.eigvals(A)
    nrm = K.norm_fro(np.concatenate([A, B], axis=1)) or 1.0
    margin = math.inf
    near = False
    bad = None
    for lam in ev:
        unstable = (abs(lam) >= 1.0) if discrete else (lam.real >= 0.0)
        # also check near-unstable modes for the warning
        check = unstable or ((abs(abs(lam) - 1.0) <= 1e-8) if discrete else (lam.real >= -1e-8 * max(1.0, abs(lam))))
        if not check and not unstable:
            # still record a margin for unstable-side only
            pass
        if not (unstable or (abs(lam.real) <= 1e-6 * (K.norm_fro(A) or 1.0) and not discrete)
                or (discrete and abs(abs(lam) - 1.0) <= 1e-6)):
            continue
        smin = pbh_min(A, B, lam)
        rel = smin / nrm
        if rel < margin:
            margin = rel
            bad = lam
        if rel <= PBH_FAIL and unstable:
            return False, rel, False, lam
        if rel < PBH_WARN:
            near = True
    if margin is math.inf:
        margin = 1.0
    return True, float(margin), near, bad


def pbh_observable_on_boundary(A, Q, discrete=False):
    """Confirm Hamiltonian / symplectic boundary eigenvalues: unobservable mode on the imag axis / unit circle."""
    ev = K.eigvals(A)
    nA = K.norm_fro(A) or 1.0
    nrm = K.norm_fro(np.concatenate([A, Q], axis=0)) or 1.0
    for lam in ev:
        if discrete:
            if abs(abs(lam) - 1.0) > NEAR_IMAG_REL:
                continue
        else:
            if abs(lam.real) > NEAR_IMAG_REL * nA:
                continue
        smin = pbh_obs_min(A, Q, lam)
        if smin / nrm <= PBH_FAIL:
            return True, lam, smin / nrm
    return False, None, None


def symplectic_balance(H, n, max_passes=8):
    """D = diag(2^k); H̃ = blkdiag(D^{-1}, D) H blkdiag(D, D^{-1}). Coordinate descent on elementwise ℓ1."""
    Dlog = np.zeros(n, dtype=int)
    def apply(H0, Dlog):
        # x = D x̃, scales: rows 0:n *= 2^{-k}, rows n: *= 2^{k}, cols opposite
        s = np.array([2.0 ** int(k) for k in Dlog])
        Ht = H0.copy()
        # blkdiag(D^{-1}, D) H blkdiag(D, D^{-1})
        Ht[:n, :] = Ht[:n, :] / s[:, None]
        Ht[n:, :] = Ht[n:, :] * s[:, None]
        Ht[:, :n] = Ht[:, :n] * s[None, :]
        Ht[:, n:] = Ht[:, n:] / s[None, :]
        return Ht
    H0 = np.array(H, dtype=float, copy=True)
    Ht = apply(H0, Dlog)
    best = float(np.sum(np.abs(Ht)))
    improved = True
    passes = 0
    while improved and passes < max_passes:
        improved = False
        passes += 1
        for i in range(n):
            for step in (1, -1):
                Dlog[i] += step
                cand = apply(H0, Dlog)
                cost = float(np.sum(np.abs(cand)))
                if cost < 0.995 * best:
                    best = cost
                    Ht = cand
                    improved = True
                else:
                    Dlog[i] -= step
    log_range = int(np.max(Dlog) - np.min(Dlog)) if n else 0
    return Ht, Dlog, log_range


def care_residual_scaled(A, B, Q, R, S, X):
    """care_rel_scaled (LQ-1 / AR-5): Ā = A−BR^{-1}Sᵀ, G=BR^{-1}Bᵀ, Q̄=Q−SR^{-1}Sᵀ."""
    Rinv = inv_via_chol(R)
    Abar = A - B @ Rinv @ S.T
    G = B @ Rinv @ B.T
    Qbar = Q - S @ Rinv @ S.T
    res = Abar.T @ X + X @ Abar - X @ G @ X + Qbar
    num = K.norm_fro(res)
    den = K.norm_fro(Qbar) + 2 * K.norm_fro(Abar) * K.norm_fro(X) + K.norm_fro(G) * (K.norm_fro(X) ** 2)
    eta = num / den if den > 0 else num
    return eta, res, Abar, G, Qbar


def dare_residual_scaled(A, B, Q, R, S, X):
    """dare_rel_scaled (DL-1 / DR-5). All norms Frobenius."""
    # residual = AᵀXA − X − (AᵀXB + S)(R + BᵀXB)^{-1}(BᵀXA + Sᵀ) + Q
    AXB = A.T @ X @ B + S
    Gx = R + B.T @ X @ B
    try:
        mid = K.lu_solve(Gx, AXB.T)
    except Singular:
        return math.inf, None
    res = A.T @ X @ A - X - AXB @ mid + Q
    num = K.norm_fro(res)
    nQ, nX, nA, nB, nS, nR = (K.norm_fro(Q), K.norm_fro(X), K.norm_fro(A),
                               K.norm_fro(B), K.norm_fro(S), K.norm_fro(R))
    den = nQ + nX * (1.0 + nA ** 2) + ((nA * nX * nB + nS) ** 2) / (nR if nR > 0 else 1.0)
    eta = num / den if den > 0 else num
    return eta, res


def gain_care(B, R, S, X):
    """K = R^{-1}(BᵀX + Sᵀ), Cholesky + residual refinement (lqr 0.3.0)."""
    fac = require_pd(R, "/R")
    P = B.T @ X + S.T
    return chol_solve(fac, P)


def gain_dare(A, B, R, S, X):
    """K = (R + BᵀXB)^{-1}(BᵀXA + Sᵀ)."""
    M = R + B.T @ X @ B
    rhs = B.T @ X @ A + S.T
    try:
        fac, fail = K.cholesky_upper(0.5 * (M + M.T))
        if fail is None:
            return chol_solve(fac, rhs)
        return K.lu_solve(M, rhs)
    except Singular as e:
        raise Fail("E.NUMERICAL.NO_CONVERGENCE", f"增益公式中 R+BᵀXB 奇异：{e}", "/R",
                   retryable=False)


def newton_kleinman(A, B, Q, R, S, X, max_iter=20):
    """K-form Newton–Kleinman defect correction (lqr 0.3.0). Returns (X, K, info).

    K is always R^{-1}(BᵀX+Sᵀ) for the returned X (not the "unapplied" increment),
    so K and the CARE residual AᵀX+XA−KᵀRK+Q stay consistent with X.
    """
    n = A.shape[0]
    info = {"iterations": 0, "final_change_rel": 0.0, "reverted": False}
    X = 0.5 * (X + X.T)
    last = math.inf
    Xbest = X
    for it in range(1, max_iter + 1):
        Kk = gain_care(B, R, S, X)
        Acl = A - B @ Kk
        ev = K.eigvals(Acl)
        if ev.size and float(np.max(ev.real)) >= 0.0:
            info["reverted"] = True
            info["iterations"] = it - 1
            break
        # E = (A−BK)ᵀX + X(A−BK) + Q − S K − Kᵀ Sᵀ + Kᵀ R K
        E = Acl.T @ X + X @ Acl + Q - S @ Kk - Kk.T @ S.T + Kk.T @ R @ Kk
        try:
            dX = Schur.lyap_bartels_stewart(Acl, E, discrete=False)
        except (Singular, NoConvergence):
            info["iterations"] = it - 1
            break
        nX = K.norm_fro(X) or 1.0
        ch = K.norm_fro(dX) / nX
        info["iterations"] = it
        info["final_change_rel"] = ch
        if ch <= 2 * C.U or (ch < 1e-8 and ch >= last):
            Xbest = X
            return Xbest, gain_care(B, R, S, Xbest), info
        X = 0.5 * ((X + dX) + (X + dX).T)
        Xbest = X
        last = ch
    K_final = gain_care(B, R, S, Xbest)
    return Xbest, K_final, info


def newton_hewer(A, B, Q, R, S, X, max_iter=3):
    """At most 3 Newton–Hewer steps (discrete Lyapunov)."""
    info = {"iterations": 0, "final_change_rel": 0.0, "reverted": False}
    X = 0.5 * (X + X.T)
    Xbest = X
    last = math.inf
    for it in range(1, max_iter + 1):
        Kk = gain_dare(A, B, R, S, X)
        Acl = A - B @ Kk
        ev = K.eigvals(Acl)
        if ev.size and float(np.max(np.abs(ev))) >= 1.0:
            info["reverted"] = True
            info["iterations"] = it - 1
            break
        # discrete residual of the DARE in Hewer form:
        # Acl^T X Acl - X + Q_cl = 0 with Q_cl = Q - S K - K^T S^T + K^T R K
        Qcl = Q - S @ Kk - Kk.T @ S.T + Kk.T @ R @ Kk
        E = Acl.T @ X @ Acl - X + Qcl
        try:
            dX = Schur.lyap_bartels_stewart(Acl, E, discrete=True)
        except (Singular, NoConvergence):
            info["iterations"] = it - 1
            break
        nX = K.norm_fro(X) or 1.0
        ch = K.norm_fro(dX) / nX
        info["iterations"] = it
        info["final_change_rel"] = ch
        if ch <= 2 * C.U or (ch < 1e-8 and ch >= last):
            Xbest = X
            return Xbest, gain_dare(A, B, R, S, Xbest), info
        X = 0.5 * ((X + dX) + (X + dX).T)
        Xbest = X
        last = ch
    return Xbest, gain_dare(A, B, R, S, Xbest), info


def _sign_to_X(W, n):
    """Roberts: (sign(H)+I) [I; X] ≈ 0 ⇒ X = −pinv(P_right) P_left."""
    P = W + np.eye(2 * n)
    left, right = P[:, :n], P[:, n:]
    # least squares: right X = -left
    U, s, V, _ = K.jacobi_svd(right)
    # right is [2n, n]; thin SVD
    tol = max(right.shape) * K.spacing(float(s[0]) if s.size else 0.0)
    r = int(np.sum(s > tol))
    if r == 0:
        raise Singular("sign(H)+I has a zero right block; cannot form X")
    X = (V[:, :r] * (1.0 / s[:r])) @ (U[:, :r].T @ (-left))
    return 0.5 * (X + X.T)


def solve_care(A, B, Q, R, S, *, max_newton=20):
    """Stabilizing solution of the continuous ARE. Returns a dict or raises Fail."""
    n, m = A.shape[0], B.shape[1]
    warnings = []
    Rfac = require_pd(R, "/R")
    Rinv = chol_solve(Rfac, np.eye(m))
    Abar = A - B @ Rinv @ S.T
    G = B @ Rinv @ B.T
    Qbar = Q - S @ Rinv @ S.T
    # joint weight
    W = np.block([[Q, S], [S.T, R]]) if n + m else np.zeros((0, 0))
    weight_psd = is_psd(W) if W.size else True
    # PBH
    ok, margin, near, bad = pbh_stabilizable(A, B, discrete=False)
    if not ok:
        rem = [C.ask_user("不稳定且不可控的模态无法镇定；检查 B 是否漏了该方向的执行器（含行列顺序，O-3）")]
        raise Fail("E.DOMAIN.NOT_STABILIZABLE",
                   f"(A,B) 不可镇定：模态 λ = {complex(bad)!r} 的 PBH 相对裕度 {margin:.3e}",
                   "/B", {"lambda": [float(bad.real), float(bad.imag)], "pbh_rel": margin,
                           "agent_hint_memory_order": "含行列顺序：row-major"},
                   rem, retryable=False, agent_hint="含行列顺序：row-major")
    if near:
        warnings.append({"code": "W.NUMERICAL.NEAR_UNCONTROLLABLE",
                         "message": f"(A,B) 接近不可控，PBH 相对裕度 {margin:.3e}",
                         "path": "/B", "details": {"pbh_rel": margin}})
    # Hamiltonian
    H = np.block([[Abar, -G], [-Qbar, -Abar.T]])
    Ht, Dlog, log_range = symplectic_balance(H, n)
    evH = K.eigvals(Ht)
    min_re = float(np.min(np.abs(evH.real))) if evH.size else 0.0
    n1 = Schur.one_norm(Ht)
    suspect = evH.size > 0 and min_re <= IMAG_SUSPECT_U * C.U * max(n1, 1.0)
    confirmed, blam, brel = pbh_observable_on_boundary(Abar, Qbar, discrete=False)
    if suspect and confirmed:
        raise Fail("E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG",
                   f"Hamiltonian 在虚轴上有特征值（PBH 可观性确认，λ ≈ {complex(blam)!r}）",
                   "/Q", {"lambda": [float(blam.real), float(blam.imag)], "pbh_obs_rel": brel,
                           "basis": "pbh_unobservable_on_imag_axis",
                           "min_re_balanced": min_re},
                   [C.ask_user("该问题没有稳定化解；检查 (Q,A) 在虚轴模态上是否可观测")],
                   retryable=False)
    if suspect and not confirmed:
        warnings.append({"code": "W.NUMERICAL.ILL_CONDITIONED",
                         "message": f"平衡后 Hamiltonian 接近虚轴（min|Re λ| = {min_re:.3e}），未由 PBH 确认，继续求解",
                         "path": "/A", "details": {"min_re_balanced": min_re, "one_norm": n1}})
    # sign function on the UNBALANCED H (lqr 0.3.0)
    try:
        Wsign, sit, srel = Schur.matrix_sign(H)
        X0 = _sign_to_X(Wsign, n)
    except (Singular, NoConvergence) as e:
        if suspect:
            raise Fail("E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG",
                       f"Hamiltonian 疑似有虚轴特征值，且矩阵符号函数失败：{e}",
                       "/Q", {"min_re_balanced": min_re, "basis": "sign_function_failed"},
                       [C.ask_user("该问题可能没有稳定化解")], retryable=False)
        if not weight_psd:
            raise Fail("E.NUMERICAL.NO_CONVERGENCE",
                       f"权重不定且符号函数失败，无法区分解不存在与数值失败：{e}",
                       "/Q", {"weight_indefinite": True},
                       [C.ask_user("检查权重或改用有下界的设计问题（lqr）")], retryable=False)
        raise Fail("E.NUMERICAL.NO_CONVERGENCE", f"Hamiltonian 符号函数失败：{e}", "/A", retryable=True)
    X, Kg, nk = newton_kleinman(A, B, Q, R, S, X0, max_iter=max_newton)
    # closed-loop margin after sign / Newton
    Acl = A - B @ Kg
    evcl = K.eigvals(Acl)
    max_re = float(np.max(evcl.real)) if evcl.size else -math.inf
    acl_n1 = Schur.one_norm(Acl)
    no_margin = evcl.size > 0 and max_re >= -MARGIN_U * C.U * max(acl_n1, 1.0)
    eta, _, _, _, _ = care_residual_scaled(A, B, Q, R, S, X)
    if eta > RES_FAIL or no_margin:
        if suspect or no_margin:
            raise Fail("E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG",
                       f"求得的解没有稳定裕度或缩放残差 {eta:.3e} > 1e-6（AR-3）",
                       "/Q", {"care_rel_scaled": eta, "max_re_closed_loop": max_re,
                               "basis": "closed_loop_or_residual"},
                       [C.ask_user("该问题没有可用的稳定化解")], retryable=False)
        if not weight_psd:
            raise Fail("E.NUMERICAL.NO_CONVERGENCE",
                       f"权重不定且缩放残差 {eta:.3e} > 1e-6，无法区分解不存在与数值失败",
                       "/Q", {"weight_indefinite": True, "care_rel_scaled": eta},
                       [C.ask_user("检查权重或改用有下界的设计问题")], retryable=False)
        raise Fail("E.NUMERICAL.NO_CONVERGENCE",
                   f"CARE 缩放残差 {eta:.3e} > 1e-6，结果不可用（E-11b）",
                   "/A", {"care_rel_scaled": eta}, retryable=False)
    poles = K.sort_complex(evcl)[0]
    closed_loop_stable = bool(evcl.size == 0 or np.all(evcl.real < 0.0))
    x_psd = (is_psd(X) if weight_psd else None)
    return dict(X=X, K=Kg, poles=poles, weight_psd=weight_psd, residual=eta,
                closed_loop_stable=closed_loop_stable, X_psd=x_psd,
                warnings=warnings, condition={
                    "pbh_rel": margin, "weight_psd": weight_psd,
                    "cond_X": _cond_via_svd(X), "cond_R": _cond_via_svd(R),
                    "X_asymmetry_before_symmetrization_rel": 0.0,
                    "X_abs_fro": K.norm_fro(X),
                    "hamiltonian_balanced": min_re,
                    "symplectic_balancing_log2_range": log_range,
                },
                convergence={"sign_iterations": sit, "sign_rel_change": srel,
                             "newton_kleinman_iterations": nk["iterations"],
                             "newton_kleinman_final_change_rel": nk["final_change_rel"]},
                max_re_closed_loop=max_re)


def sda_dare(A, B, Q, R, S, tol=1e-13, max_iter=40):
    """Structure-preserving doubling for the discrete ARE (Chu–Fan–Lin–Xu form)."""
    n, m = A.shape[0], B.shape[1]
    Rfac = require_pd(R, "/R")
    Rinv = chol_solve(Rfac, np.eye(m))
    Ak = A - B @ Rinv @ S.T
    Gk = B @ Rinv @ B.T
    Hk = Q - S @ Rinv @ S.T
    last = math.inf
    for it in range(1, max_iter + 1):
        IGH = np.eye(n) + Gk @ Hk
        try:
            invA = K.lu_solve(IGH, Ak)
            invG = K.lu_solve(IGH, Gk @ Ak.T)
            invH = Hk @ K.lu_solve(IGH, Ak)
        except Singular as e:
            raise NoConvergence(f"SDA: I + G H is singular at iteration {it}: {e}") from e
        Anew = Ak @ invA
        Gnew = Gk + Ak @ invG
        Hnew = Hk + Ak.T @ invH
        nH = K.norm_fro(Hnew) or 1.0
        ch = K.norm_fro(Hnew - Hk) / nH
        if ch <= tol or (it > 4 and ch >= last and ch < 1e-10):
            return 0.5 * (Hnew + Hnew.T), it, ch
        last = ch
        Ak, Gk, Hk = Anew, Gnew, 0.5 * (Hnew + Hnew.T)
        if not np.all(np.isfinite(Hk)):
            raise NoConvergence(f"SDA overflow at iteration {it}")
    return 0.5 * (Hk + Hk.T), max_iter, last


def solve_dare(A, B, Q, R, S, *, max_newton=3):
    n, m = A.shape[0], B.shape[1]
    warnings = []
    require_pd(R, "/R")
    W = np.block([[Q, S], [S.T, R]]) if n + m else np.zeros((0, 0))
    weight_psd = is_psd(W) if W.size else True
    ok, margin, near, bad = pbh_stabilizable(A, B, discrete=True)
    if not ok:
        raise Fail("E.DOMAIN.NOT_STABILIZABLE",
                   f"(A,B) 不可镇定：|λ| ≥ 1 的模态 λ = {complex(bad)!r} 的 PBH 相对裕度 {margin:.3e}",
                   "/B", {"lambda": [float(bad.real), float(bad.imag)], "pbh_rel": margin},
                   [C.ask_user("单位圆上或圆外不可控的模态无法镇定；检查 B（含行列顺序）")],
                   retryable=False, agent_hint="含行列顺序：row-major")
    if near:
        warnings.append({"code": "W.NUMERICAL.NEAR_UNCONTROLLABLE",
                         "message": f"(A,B) 接近不可控，PBH 相对裕度 {margin:.3e}",
                         "path": "/B", "details": {"pbh_rel": margin}})
    # unit-circle unobservable modes of (Abar, Qbar)
    Rfac = require_pd(R, "/R")
    Rinv = chol_solve(Rfac, np.eye(m))
    Abar = A - B @ Rinv @ S.T
    Qbar = Q - S @ Rinv @ S.T
    confirmed, blam, brel = pbh_observable_on_boundary(Abar, Qbar, discrete=True)
    if confirmed:
        raise Fail("E.DOMAIN.SYMPLECTIC_UNIT_CIRCLE_EIG",
                   f"单位圆上的模态 λ ≈ {complex(blam)!r} 不被 Q 观测，辛矩阵束在单位圆上有特征值（DR-3）",
                   "/Q", {"lambda": [float(blam.real), float(blam.imag)], "pbh_obs_rel": brel},
                   [C.ask_user("该离散问题没有稳定化解；检查 Q 是否覆盖单位圆上的模态")],
                   retryable=False)
    try:
        X0, sit, srel = sda_dare(A, B, Q, R, S)
    except (Singular, NoConvergence) as e:
        if not weight_psd:
            raise Fail("E.NUMERICAL.NO_CONVERGENCE",
                       f"权重不定且 SDA 失败，无法区分解不存在与数值失败：{e}",
                       "/Q", {"weight_indefinite": True},
                       [C.ask_user("检查权重；直接检验辛矩阵束是开放问题 33 的一部分")], retryable=False)
        raise Fail("E.NUMERICAL.NO_CONVERGENCE", f"DARE 的 SDA 失败：{e}", "/A", retryable=True)
    X, Kg, nh = newton_hewer(A, B, Q, R, S, X0, max_iter=max_newton)
    eta, _ = dare_residual_scaled(A, B, Q, R, S, X)
    Acl = A - B @ Kg
    evcl = K.eigvals(Acl)
    rho = float(np.max(np.abs(evcl))) if evcl.size else 0.0
    if eta > RES_FAIL:
        if not weight_psd:
            raise Fail("E.NUMERICAL.NO_CONVERGENCE",
                       f"权重不定且缩放残差 {eta:.3e} > 1e-6，无法区分解不存在与数值失败",
                       "/Q", {"weight_indefinite": True, "dare_rel_scaled": eta},
                       [C.ask_user("检查权重")], retryable=False)
        raise Fail("E.NUMERICAL.NO_CONVERGENCE",
                   f"DARE 缩放残差 {eta:.3e} > 1e-6，结果不可用（E-11b）",
                   "/A", {"dare_rel_scaled": eta}, retryable=False)
    poles = K.sort_complex(evcl)[0]
    closed_loop_stable = bool(evcl.size == 0 or np.all(np.abs(evcl) < 1.0))
    x_psd = (is_psd(X) if weight_psd else None)
    return dict(X=X, K=Kg, poles=poles, weight_psd=weight_psd, residual=eta,
                closed_loop_stable=closed_loop_stable, X_psd=x_psd,
                warnings=warnings, condition={
                    "pbh_rel": margin, "weight_psd": weight_psd,
                    "cond_X": _cond_via_svd(X), "cond_R": _cond_via_svd(R),
                    "X_abs_fro": K.norm_fro(X),
                    "closed_loop_spectral_radius": rho,
                },
                convergence={"sda_iterations": sit, "sda_rel_change": srel,
                             "newton_hewer_iterations": nh["iterations"],
                             "newton_hewer_final_change_rel": nh["final_change_rel"]},
                spectral_radius=rho)


def _cond_via_svd(M):
    if M.size == 0:
        return None
    try:
        _, s, _, _ = K.jacobi_svd(np.asarray(M, dtype=float))
    except NoConvergence:
        return None
    if s.size == 0 or s[-1] == 0.0:
        return math.inf
    return float(s[0] / s[-1])
