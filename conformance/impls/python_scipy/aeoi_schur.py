"""Real Schur form, matrix sign function, and Bartels–Stewart Lyapunov solvers.

Written for second-implementation round 5 from the care / dare / lqr / dlqr profiles.
Orthogonal / LU kernels only; no numpy.linalg decompositions, no scipy, no LAPACK.
"""
from __future__ import annotations

import math

import numpy as np

import aeoi_kernels as K
from aeoi_kernels import NoConvergence, Singular, U, jacobi_svd, lu_solve, norm_fro


def _norm2(x):
    x = np.asarray(x, dtype=float).ravel()
    return math.sqrt(float(np.dot(x, x)))


def hessenberg_q(a):
    """Householder reduction A = Q H Q^T, H upper Hessenberg, Q orthogonal."""
    h = np.array(a, dtype=float, copy=True)
    n = h.shape[0]
    q = np.eye(n)
    for k in range(n - 2):
        x = h[k + 1:, k].copy()
        nx = _norm2(x)
        if nx == 0.0:
            continue
        alpha = -math.copysign(nx, x[0]) if x[0] != 0 else -nx
        v = x
        v[0] -= alpha
        nv = _norm2(v)
        if nv == 0.0:
            continue
        v /= nv
        h[k + 1:, k:] -= 2.0 * np.outer(v, v @ h[k + 1:, k:])
        h[:, k + 1:] -= 2.0 * np.outer(h[:, k + 1:] @ v, v)
        q[:, k + 1:] -= 2.0 * np.outer(q[:, k + 1:] @ v, v)
        h[k + 2:, k] = 0.0
        h[k + 1, k] = alpha
    return h, q


def _givens(a, b):
    if b == 0.0:
        return (1.0, 0.0, a) if a >= 0 else (-1.0, 0.0, -a)
    if a == 0.0:
        return (0.0, 1.0 if b >= 0 else -1.0, abs(b))
    r = math.copysign(math.hypot(a, b), a)
    return a / r, b / r, r


def _apply_g_right(M, i, j, c, s, q=None):
    col_i, col_j = M[:, i].copy(), M[:, j].copy()
    M[:, i] = c * col_i + s * col_j
    M[:, j] = -s * col_i + c * col_j
    if q is not None:
        qi, qj = q[:, i].copy(), q[:, j].copy()
        q[:, i] = c * qi + s * qj
        q[:, j] = -s * qi + c * qj


def _apply_g_left(M, i, j, c, s):
    row_i, row_j = M[i, :].copy(), M[j, :].copy()
    M[i, :] = c * row_i + s * row_j
    M[j, :] = -s * row_i + c * row_j



def _inverse_iter_real(A, lam, niter=12):
    """Inverse iteration for a real eigenvalue of a real matrix. Returns a unit real vector."""
    n = A.shape[0]
    M = A - lam * np.eye(n)
    # a tiny shift if A-λI is exactly singular (zero pivot)
    shift = 0.0
    v = np.ones(n)
    v = v / _norm2(v)
    for k in range(niter):
        try:
            w = K.lu_solve(M + shift * np.eye(n), v)
        except K.Singular:
            shift = (shift + 1.0) * 16 * U * max(1.0, float(np.max(np.abs(A))))
            continue
        nrm = _norm2(w)
        if nrm == 0.0:
            break
        v = w / nrm
    return v


def _inverse_iter_complex(A, lam, niter=12):
    """Inverse iteration for a complex eigenvalue. Returns unit real (p, q) = (Re v, Im v)."""
    n = A.shape[0]
    # Real 2n system for (A - αI) p + β q = rhs_p, -β p + (A-αI) q = rhs_q
    alpha, beta = lam.real, lam.imag
    Am = A - alpha * np.eye(n)
    # block M = [[Am, beta I], [-beta I, Am]]
    top = np.concatenate([Am, beta * np.eye(n)], axis=1)
    bot = np.concatenate([-beta * np.eye(n), Am], axis=1)
    M = np.concatenate([top, bot], axis=0)
    v = np.ones(2 * n)
    v = v / _norm2(v)
    shift = 0.0
    for k in range(niter):
        try:
            w = K.lu_solve(M + shift * np.eye(2 * n), v)
        except K.Singular:
            shift = (shift + 1.0) * 16 * U * max(1.0, float(np.max(np.abs(A))) + abs(beta))
            continue
        nrm = _norm2(w)
        if nrm == 0.0:
            break
        v = w / nrm
    p, q = v[:n], v[n:]
    # orthonormalize the pair
    np_ = _norm2(p)
    if np_ == 0.0:
        p, q = q, p
        np_ = _norm2(p)
    p = p / np_
    q = q - p * float(np.dot(p, q))
    nq = _norm2(q)
    if nq < 8 * U:
        # degenerate: treat as real
        return p, None
    q = q / nq
    return p, q


def _complete_basis(cols):
    """Orthonormal Q whose first columns span the given independent columns (Householder QR)."""
    n, k = cols.shape[0], cols.shape[1]
    B = np.eye(n)
    B[:, :k] = cols
    Q, _R = K.householder_qr(B, full=True)
    # Make sure the first k columns still span `cols` (they do) and are orthonormal.
    return Q




def _apply_deflation(T, Q, i, Qi):
    """Similarity by blkdiag(I_i, Qi): also update the coupling block T[:i, i:]."""
    T[i:, i:] = Qi.T @ T[i:, i:] @ Qi
    if i > 0:
        T[:i, i:] = T[:i, i:] @ Qi
        T[i:, :i] = Qi.T @ T[i:, :i]
    Q[:, i:] = Q[:, i:] @ Qi


def schur_real(a, max_its=60):
    """Real Schur form A = Q T Q^T.

    Eigenvalues from the existing Francis `hqr` kernel; each 1x1 or 2x2 invariant subspace is
    obtained by inverse iteration and deflated with a Householder QR basis (small n).
    """
    a = np.asarray(a, dtype=float)
    n = a.shape[0]
    if n == 0:
        return np.zeros((0, 0)), np.zeros((0, 0))
    if n == 1:
        return np.array(a, dtype=float, copy=True), np.eye(1)
    T = np.array(a, dtype=float, copy=True)
    Q = np.eye(n)
    i = 0
    guard = 0
    while i < n:
        guard += 1
        if guard > n + 4:
            raise K.NoConvergence("real Schur deflation did not finish")
        m = n - i
        if m == 1:
            break
        sub = T[i:, i:]
        ev = K.eigvals(sub)
        ev = ev[np.argsort(np.abs(ev.imag))]
        pick = ev[0]
        real_tol = 100 * U * max(1.0, float(np.max(np.abs(sub))))
        used_pair = False
        if abs(pick.imag) <= real_tol or m == 1:
            v = _inverse_iter_real(sub, float(pick.real))
            r = sub @ v - float(pick.real) * v
            if _norm2(r) > 1e-6 * max(1.0, _norm2(sub @ v)) and len(ev) > 1:
                pick = ev[1]
                if abs(pick.imag) > real_tol and m >= 2:
                    p, qv = _inverse_iter_complex(sub, pick)
                    if qv is not None:
                        Qi = _complete_basis(np.column_stack([p, qv]))
                        _apply_deflation(T, Q, i, Qi)
                        T[i + 2:, i:i + 2] = 0.0
                        i += 2
                        used_pair = True
            if not used_pair:
                Qi = _complete_basis(v.reshape(m, 1))
                _apply_deflation(T, Q, i, Qi)
                T[i + 1:, i] = 0.0
                i += 1
        else:
            p, qv = _inverse_iter_complex(sub, pick)
            if qv is None:
                Qi = _complete_basis(p.reshape(m, 1))
                _apply_deflation(T, Q, i, Qi)
                T[i + 1:, i] = 0.0
                i += 1
            else:
                Qi = _complete_basis(np.column_stack([p, qv]))
                _apply_deflation(T, Q, i, Qi)
                T[i + 2:, i:i + 2] = 0.0
                i += 2
    # flush tiny subdiagonals (1x1 blocks)
    anorm = float(np.sum(np.abs(T))) if T.size else 0.0
    j = 1
    while j < n:
        s = abs(T[j - 1, j - 1]) + abs(T[j, j])
        if s == 0.0:
            s = anorm
        # keep 2x2 blocks; only flush if the 2x2 has real eigenvalues (disc >= 0) or is tiny
        if abs(T[j, j - 1]) <= U * max(s, 1.0):
            T[j, j - 1] = 0.0
            j += 1
            continue
        disc = (T[j - 1, j - 1] - T[j, j]) ** 2 + 4.0 * T[j - 1, j] * T[j, j - 1]
        if disc >= 0.0:
            # two real eigenvalues left in a 2x2: triangularize
            a11, a21 = T[j - 1, j - 1], T[j, j - 1]
            c, s, _ = _givens(a11 - T[j, j], a21)
            _apply_g_right(T, j - 1, j, c, s, Q)
            _apply_g_left(T, j - 1, j, c, s)
            T[j, j - 1] = 0.0
        j += 1
    return T, Q


def schur_blocks(T):
    n = T.shape[0]
    out = []
    i = 0
    while i < n:
        if i + 1 < n and T[i + 1, i] != 0.0:
            out.append((i, 2))
            i += 2
        else:
            out.append((i, 1))
            i += 1
    return out


def _sylvester_small(Ti, Tj, rhs, discrete=False):
    isz, jsz = Ti.shape[0], Tj.shape[0]
    dim = isz * jsz
    M = np.zeros((dim, dim))
    for a in range(isz):
        for b in range(jsz):
            row = a * jsz + b
            if not discrete:
                for c in range(isz):
                    M[row, c * jsz + b] += Ti[c, a]
                for d in range(jsz):
                    M[row, a * jsz + d] += Tj[d, b]
            else:
                for c in range(isz):
                    for d in range(jsz):
                        M[row, c * jsz + d] += Ti[c, a] * Tj[d, b]
                M[row, row] -= 1.0
    b = rhs.reshape(dim)
    x = lu_solve(M, b)
    return x.reshape(isz, jsz)


def lyap_bartels_stewart(A, Q, discrete=False):
    """A^T X + X A + Q = 0 (continuous) or A^T X A − X + Q = 0 (discrete)."""
    A = np.asarray(A, dtype=float)
    Q = np.asarray(Q, dtype=float)
    n = A.shape[0]
    if n == 0:
        return np.zeros((0, 0))
    T, Z = schur_real(A)
    Qh = Z.T @ Q @ Z
    blocks = schur_blocks(T)
    Y = np.zeros((n, n))
    for jb, (j0, jsz) in enumerate(blocks):
        j1 = j0 + jsz
        for ib, (i0, isz) in enumerate(blocks):
            i1 = i0 + isz
            rhs = -Qh[i0:i1, j0:j1].copy()
            if not discrete:
                for kb in range(ib):
                    k0, ksz = blocks[kb]
                    k1 = k0 + ksz
                    rhs -= T[k0:k1, i0:i1].T @ Y[k0:k1, j0:j1]
                for kb in range(jb):
                    k0, ksz = blocks[kb]
                    k1 = k0 + ksz
                    rhs -= Y[i0:i1, k0:k1] @ T[k0:k1, j0:j1]
            else:
                # T^T Y T known terms: Y[p,q] for (p < i) or (p == i and q < j)
                for pb, (p0, psz) in enumerate(blocks):
                    if pb > ib:
                        continue
                    p1 = p0 + psz
                    for qb, (q0, qsz) in enumerate(blocks):
                        if qb > jb or (pb == ib and qb == jb):
                            continue
                        q1 = q0 + qsz
                        rhs -= T[p0:p1, i0:i1].T @ Y[p0:p1, q0:q1] @ T[q0:q1, j0:j1]
            Ti = T[i0:i1, i0:i1]
            Tj = T[j0:j1, j0:j1]
            Y[i0:i1, j0:j1] = _sylvester_small(Ti, Tj, rhs, discrete=discrete)
    X = Z @ Y @ Z.T
    return 0.5 * (X + X.T)


def lu_det(a):
    a = np.array(a, dtype=float, copy=True)
    n = a.shape[0]
    det = 1.0
    for k in range(n):
        p = k + int(np.argmax(np.abs(a[k:, k])))
        if a[p, k] == 0.0:
            return 0.0
        if p != k:
            a[[k, p]] = a[[p, k]]
            det = -det
        det *= a[k, k]
        if k + 1 < n:
            f = a[k + 1:, k] / a[k, k]
            a[k + 1:, k:] -= np.outer(f, a[k, k:])
    return float(det)


def inv_lu(a):
    n = a.shape[0]
    return lu_solve(a, np.eye(n))


def matrix_sign(H, tol=1e-13, max_iter=60):
    """Newton sign iteration with det-scaling (Byers 1987). Returns (sign, iters, rel_change)."""
    z = np.array(H, dtype=float, copy=True)
    n = z.shape[0]
    last = math.inf
    it = 0
    rel = math.inf
    for it in range(1, max_iter + 1):
        d = lu_det(z)
        if d == 0.0:
            raise Singular("matrix sign: Z is singular")
        c = abs(d) ** (1.0 / n)
        if c == 0.0 or not math.isfinite(c):
            raise NoConvergence("matrix sign: determinant scaling overflow")
        zs = z / c
        zinv = inv_lu(zs)
        znew = 0.5 * (zs + zinv)
        den = float(np.sum(np.abs(znew)))
        num = float(np.sum(np.abs(znew - zs)))
        rel = num / den if den > 0 else num
        z = znew
        # residual of the defining equation sign^2 = I
        res = float(np.sum(np.abs(z @ z - np.eye(n)))) / n
        if rel <= tol or res <= tol * n:
            return z, it, rel
        if it > 6 and rel >= last and rel < 1e-8:
            return z, it, rel
        last = rel
    return z, it, rel


def sigma_min_real(M):
    M = np.asarray(M, dtype=float)
    if M.size == 0:
        return 0.0
    if M.ndim == 1:
        M = M.reshape(1, -1)
    _, s, _, _ = jacobi_svd(M)
    return float(s[-1]) if s.size else 0.0


def sigma_min_complex(M):
    M = np.asarray(M, dtype=complex)
    if M.size == 0:
        return 0.0
    if M.ndim == 1:
        M = M.reshape(1, -1)
    P, Qm = np.real(M), np.imag(M)
    R = np.concatenate([np.concatenate([P, -Qm], axis=1),
                        np.concatenate([Qm, P], axis=1)], axis=0)
    return sigma_min_real(R)


def one_norm(a):
    a = np.asarray(a, dtype=float)
    if a.size == 0:
        return 0.0
    return float(np.max(np.sum(np.abs(a), axis=0)))
