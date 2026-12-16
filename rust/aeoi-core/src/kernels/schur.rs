//! Real Schur decomposition A = Q·T·Qᵀ (v0.4.16, replaces nalgebra's Schur): Householder reduction to upper
//! Hessenberg form, then the implicit Francis double-shift QR iteration (Golub–Van Loan Alg. 7.5.1/7.5.2,
//! EISPACK hqr2 structure) with the full matrix updated so that T and Q stay consistent, deflation when
//! |h_{k,k−1}| ≤ ε·(|h_{k−1,k−1}| + |h_{k,k}|), and exceptional shifts after 10 and 20 iterations without
//! deflation (as EISPACK / LAPACK dlahqr). T is quasi-upper-triangular: 1×1 blocks and 2×2 blocks.
//! linalg.decomp.eig's kernel and every eigenvalue computation (poles, polynomial roots, Lyapunov, …) use it
//! (spec 11.5 RI-1).
use crate::lti::C64;
use nalgebra::DMatrix;

/// Returns (Q, T) row-major n×n, or None if the iteration budget (30 iterations per eigenvalue on average,
/// at least 100) is exhausted.
pub fn real_schur(a: &[f64], n: usize) -> Option<(Vec<f64>, Vec<f64>)> {
    let mut h = a.to_vec();
    let mut q = vec![0.0; n * n];
    for i in 0..n {
        q[i * n + i] = 1.0;
    }
    if n == 0 {
        return Some((q, h));
    }
    // ---- Hessenberg reduction
    for k in 0..n.saturating_sub(2) {
        let xnorm = (k + 2..n).map(|i| h[i * n + k] * h[i * n + k]).sum::<f64>();
        if xnorm == 0.0 {
            continue;
        }
        let alpha = h[(k + 1) * n + k];
        let norm = alpha.hypot(xnorm.sqrt());
        let beta = -norm.copysign(alpha);
        let mut v = vec![0.0; n];
        v[k + 1] = alpha - beta;
        for i in k + 2..n {
            v[i] = h[i * n + k];
        }
        let vtv: f64 = v[k + 1..].iter().map(|x| x * x).sum();
        let tau = 2.0 / vtv;
        // H ← P H P, Q ← Q P (P = I − τ v vᵀ, v supported on k+1..n)
        for j in 0..n {
            let s: f64 = (k + 1..n).map(|i| v[i] * h[i * n + j]).sum::<f64>() * tau;
            for i in k + 1..n {
                h[i * n + j] -= s * v[i];
            }
        }
        for i in 0..n {
            let s: f64 = (k + 1..n).map(|j| h[i * n + j] * v[j]).sum::<f64>() * tau;
            for j in k + 1..n {
                h[i * n + j] -= s * v[j];
            }
            let s: f64 = (k + 1..n).map(|j| q[i * n + j] * v[j]).sum::<f64>() * tau;
            for j in k + 1..n {
                q[i * n + j] -= s * v[j];
            }
        }
        h[(k + 1) * n + k] = beta;
        for i in k + 2..n {
            h[i * n + k] = 0.0;
        }
    }
    let hnorm = h.iter().map(|x| x * x).sum::<f64>().sqrt().max(f64::MIN_POSITIVE);
    let eps = f64::EPSILON;
    let budget = (30 * n).max(100);
    let mut total = 0usize;
    let mut hi = n - 1;
    let mut its = 0usize;
    // apply a reflector I − τ·v·vᵀ (v of length 2 or 3, starting at row/column k) to the full matrices
    let apply = |h: &mut Vec<f64>, q: &mut Vec<f64>, k: usize, v: &[f64], tau: f64, col_from: usize, row_to: usize| {
        let m = v.len();
        for j in col_from..n {
            let s = (0..m).map(|r| v[r] * h[(k + r) * n + j]).sum::<f64>() * tau;
            for r in 0..m {
                h[(k + r) * n + j] -= s * v[r];
            }
        }
        for i in 0..=row_to {
            let s = (0..m).map(|r| h[i * n + k + r] * v[r]).sum::<f64>() * tau;
            for r in 0..m {
                h[i * n + k + r] -= s * v[r];
            }
        }
        for i in 0..n {
            let s = (0..m).map(|r| q[i * n + k + r] * v[r]).sum::<f64>() * tau;
            for r in 0..m {
                q[i * n + k + r] -= s * v[r];
            }
        }
    };
    let reflector = |x: &[f64]| -> Option<(Vec<f64>, f64)> {
        let norm = x.iter().map(|v| v * v).sum::<f64>().sqrt();
        if norm == 0.0 || x[1..].iter().all(|v| *v == 0.0) {
            return None;
        }
        let beta = -norm.copysign(x[0]);
        let mut v = x.to_vec();
        v[0] -= beta;
        let vtv: f64 = v.iter().map(|t| t * t).sum();
        Some((v, 2.0 / vtv))
    };
    while hi > 0 {
        // deflation: find the start lo of the active unreduced block ending at hi
        let mut lo = 0;
        for k in (1..=hi).rev() {
            let mut s = h[(k - 1) * n + k - 1].abs() + h[k * n + k].abs();
            if s == 0.0 {
                s = hnorm;
            }
            let sub = h[k * n + k - 1].abs();
            // LAPACK dlahqr: the classical test |h(k,k−1)| ≤ ulp·(|h(k−1,k−1)| + |h(k,k)|), confirmed by the
            // Ahues–Tisseur test, so a tiny but significant coupling (a near-normal 2×2 block with nearly equal
            // diagonal, e.g. [[−1, −1e-17], [1e-17, −1]] with eigenvalues −1 ± 1e-17i) is not split into two real
            // eigenvalues. smlnum = safmin·(n/ulp) as in dlahqr.
            let smlnum = f64::MIN_POSITIVE * (n as f64 / eps);
            let deflate = sub <= smlnum
                || (sub <= eps * s && {
                    let h12 = h[(k - 1) * n + k].abs();
                    let (ab, ba) = (sub.max(h12), sub.min(h12));
                    let d = (h[(k - 1) * n + k - 1] - h[k * n + k]).abs();
                    let hkk = h[k * n + k].abs();
                    let (aa, bb) = (hkk.max(d), hkk.min(d));
                    let s2 = aa + ab;
                    ba * (ab / s2) <= smlnum.max(eps * (bb * (aa / s2)))
                });
            if deflate {
                h[k * n + k - 1] = 0.0;
                lo = k;
                break;
            }
        }
        if lo == hi {
            hi -= 1;
            its = 0;
            continue;
        }
        if lo + 1 == hi {
            if hi < 2 {
                break;
            }
            hi -= 2;
            its = 0;
            continue;
        }
        its += 1;
        total += 1;
        if total > budget {
            return None;
        }
        // shifts: eigenvalues of the trailing 2×2 (s = sum, t = product), exceptional after 10 / 20 iterations
        let (mut s, mut t) = {
            let (a11, a12, a21, a22) = (h[(hi - 1) * n + hi - 1], h[(hi - 1) * n + hi], h[hi * n + hi - 1], h[hi * n + hi]);
            (a11 + a22, a11 * a22 - a12 * a21)
        };
        if its == 10 || its == 20 {
            let ss = h[hi * n + hi - 1].abs() + h[(hi - 1) * n + hi - 2].abs();
            s = 1.5 * ss;
            t = ss * ss;
        }
        let h00 = h[lo * n + lo];
        let h10 = h[(lo + 1) * n + lo];
        let mut x = h00 * h00 + h[lo * n + lo + 1] * h10 - s * h00 + t;
        let mut y = h10 * (h00 + h[(lo + 1) * n + lo + 1] - s);
        let mut z = h10 * h[(lo + 2) * n + lo + 1];
        for k in lo..=hi - 2 {
            if let Some((v, tau)) = reflector(&[x, y, z]) {
                let col_from = if k > lo { k - 1 } else { lo };
                apply(&mut h, &mut q, k, &v, tau, col_from, (k + 3).min(hi));
                if k > lo {
                    h[(k + 1) * n + k - 1] = 0.0;
                    h[(k + 2) * n + k - 1] = 0.0;
                }
            }
            x = h[(k + 1) * n + k];
            y = h[(k + 2) * n + k];
            if k + 3 <= hi {
                z = h[(k + 3) * n + k];
            }
        }
        if let Some((v, tau)) = reflector(&[x, y]) {
            let k = hi - 1;
            apply(&mut h, &mut q, k, &v, tau, k - 1, hi);
            h[hi * n + k - 1] = 0.0;
        }
    }
    // standardise 2×2 blocks with real eigenvalues into upper-triangular form (LAPACK dlanv2, real case)
    let mut i = 0;
    while i + 1 < n {
        let c = h[(i + 1) * n + i];
        if c == 0.0 {
            i += 1;
            continue;
        }
        let (a, bb, d) = (h[i * n + i], h[i * n + i + 1], h[(i + 1) * n + i + 1]);
        let p = 0.5 * (a - d);
        let bcmax = bb.abs().max(c.abs());
        let bcmis = bb.abs().min(c.abs()) * 1f64.copysign(bb) * 1f64.copysign(c);
        let scale = p.abs().max(bcmax);
        let zz = p / scale * p + bcmax / scale * bcmis;
        if zz >= 4.0 * eps {
            let z = p + (scale.sqrt() * zz.sqrt()).copysign(p);
            let a_new = d + z;
            let d_new = d - bcmax / z * bcmis;
            let tau = c.hypot(z);
            let (cs, sn) = (z / tau, c / tau);
            // T ← Gᵀ T G, Q ← Q G with G = [cs −sn; sn cs], rows/columns i, i+1
            for j in 0..n {
                let (r1, r2) = (h[i * n + j], h[(i + 1) * n + j]);
                h[i * n + j] = cs * r1 + sn * r2;
                h[(i + 1) * n + j] = -sn * r1 + cs * r2;
            }
            for r in 0..n {
                let (c1, c2) = (h[r * n + i], h[r * n + i + 1]);
                h[r * n + i] = c1 * cs + c2 * sn;
                h[r * n + i + 1] = -c1 * sn + c2 * cs;
                let (q1, q2) = (q[r * n + i], q[r * n + i + 1]);
                q[r * n + i] = q1 * cs + q2 * sn;
                q[r * n + i + 1] = -q1 * sn + q2 * cs;
            }
            h[i * n + i] = a_new;
            h[(i + 1) * n + i + 1] = d_new;
            h[i * n + i + 1] = bb - c;
            h[(i + 1) * n + i] = 0.0;
        }
        i += 2;
    }
    // clean below the subdiagonal
    for i in 0..n {
        for j in 0..i.saturating_sub(1) {
            h[i * n + j] = 0.0;
        }
    }
    Some((q, h))
}

/// Apply a Givens rotation G = [cs, sn; −sn, cs] on rows/columns i, i+1 of T and the same columns of Q
/// (T ← Gᵀ T G, Q ← Q G). Used to put 2×2 blocks into LAPACK dlanv2 standard form.
fn apply_givens(t: &mut [f64], q: &mut [f64], n: usize, i: usize, cs: f64, sn: f64) {
    for j in 0..n {
        let (r1, r2) = (t[i * n + j], t[(i + 1) * n + j]);
        t[i * n + j] = cs * r1 + sn * r2;
        t[(i + 1) * n + j] = -sn * r1 + cs * r2;
    }
    for r in 0..n {
        let (c1, c2) = (t[r * n + i], t[r * n + i + 1]);
        t[r * n + i] = c1 * cs + c2 * sn;
        t[r * n + i + 1] = -c1 * sn + c2 * cs;
        let (q1, q2) = (q[r * n + i], q[r * n + i + 1]);
        q[r * n + i] = q1 * cs + q2 * sn;
        q[r * n + i + 1] = -q1 * sn + q2 * cs;
    }
}

/// Put every 2×2 diagonal block of the real Schur form into LAPACK `dlanv2` standard form, then fix the
/// sign of each 1×1 column of Q so its largest-modulus entry is positive (and update T consistently).
/// Complex blocks become [[α, β], [γ, α]] with β > 0 and βγ < 0 (eigenvalues α ± i√(−βγ)). Real blocks
/// become upper triangular. Used by linalg.decomp.schur; eig keeps the kernel output as-is (G-3).
pub fn standardize_real_schur(q: &mut [f64], t: &mut [f64], n: usize) {
    let eps = f64::EPSILON;
    let mut i = 0;
    while i < n {
        if i + 1 >= n || t[(i + 1) * n + i] == 0.0 {
            // 1×1: flip column i of Q (and row/column i of T) so the largest-modulus entry of Q[:, i] is ≥ 0
            let (mut kmax, mut best) = (0usize, -1.0f64);
            for r in 0..n {
                let a = q[r * n + i].abs();
                if a > best {
                    best = a;
                    kmax = r;
                }
            }
            if q[kmax * n + i] < 0.0 {
                for r in 0..n {
                    q[r * n + i] = -q[r * n + i];
                    t[i * n + r] = -t[i * n + r];
                    t[r * n + i] = -t[r * n + i];
                }
                // T_ii was flipped twice in the loop (row and column), so it stays the same (S T S)
            }
            i += 1;
            continue;
        }
        // 2×2 block. Discriminant of the characteristic polynomial: p = (a−d)/2, p² + bc.
        let (a, b, c, d) = (t[i * n + i], t[i * n + i + 1], t[(i + 1) * n + i], t[(i + 1) * n + i + 1]);
        let p = 0.5 * (a - d);
        let disc = p * p + b * c;
        if disc >= 0.0 {
            // real eigenvalues: triangularize (same rotation as the kernel's real dlanv2 case)
            let bcmax = b.abs().max(c.abs());
            let bcmis = b.abs().min(c.abs()) * 1f64.copysign(b) * 1f64.copysign(c);
            let scale = p.abs().max(bcmax).max(f64::MIN_POSITIVE);
            let zz = p / scale * p + bcmax / scale * bcmis;
            if zz >= 0.0 {
                let z = p + (scale.sqrt() * zz.max(0.0).sqrt()).copysign(p);
                if z != 0.0 {
                    let tau = c.hypot(z);
                    if tau != 0.0 {
                        apply_givens(t, q, n, i, z / tau, c / tau);
                    }
                }
            }
            t[(i + 1) * n + i] = 0.0;
        } else {
            // complex pair: equalize the diagonal, then make β > 0
            let sum = b + c;
            let (cs, sn) = if sum.abs() <= eps * (a.abs() + d.abs() + b.abs() + c.abs()) {
                // already almost equal diagonal, or tan(2θ) infinite → θ = π/4
                if (a - d).abs() <= eps * (a.abs() + d.abs()) {
                    (1.0, 0.0)
                } else {
                    (0.5f64.sqrt(), 0.5f64.sqrt())
                }
            } else {
                // tan(2θ) = (d − a) / (b + c)
                let two = (d - a) / sum;
                let den = (1.0 + two * two).sqrt();
                let c2 = 1.0 / den;
                let s2 = two / den;
                // cs = sqrt((1+cos2)/2), sn = sin2 / (2 cs)
                let cs = ((1.0 + c2) / 2.0).sqrt();
                let sn = if cs == 0.0 { 1.0 } else { s2 / (2.0 * cs) };
                (cs, sn)
            };
            apply_givens(t, q, n, i, cs, sn);
            // force equal diagonal (the mean is invariant) and β > 0
            let alpha = 0.5 * (t[i * n + i] + t[(i + 1) * n + i + 1]);
            t[i * n + i] = alpha;
            t[(i + 1) * n + i + 1] = alpha;
            if t[i * n + i + 1] < 0.0 {
                // S = diag(1, −1) on this block: flips β and γ (and the rest of row/col i+1), leaves α.
                // apply_givens(0, 1) is a π/2 rotation and can leave β negative on an already-standard block.
                for j in 0..n {
                    if j != i + 1 {
                        t[(i + 1) * n + j] = -t[(i + 1) * n + j];
                        t[j * n + i + 1] = -t[j * n + i + 1];
                    }
                }
                for r in 0..n {
                    q[r * n + i + 1] = -q[r * n + i + 1];
                }
            }
        }
        i += 2;
    }
}

/// Eigenvalues of the real 2×2 block [[a, b], [c, d]]: (first, second), first with Im ≥ 0.
pub fn block_eigs(a: f64, b: f64, c: f64, d: f64) -> (C64, C64) {
    let p = 0.5 * (a - d);
    let disc = p * p + b * c;
    let tr = 0.5 * (a + d);
    if disc < 0.0 {
        let s = (-disc).sqrt();
        (C64::new(tr, s), C64::new(tr, -s))
    } else {
        let s = disc.sqrt();
        (C64::new(tr + s, 0.0), C64::new(tr - s, 0.0))
    }
}

/// Real Schur form plus its complex Schur form: eigenvalues from the real 2×2 blocks (exact conjugate pairs,
/// Im > 0 first), `first[k]` marks the first row of a 2×2 block, (Uc, Tc) with A = Uc·Tc·Ucᴴ, Tc upper
/// triangular (MATLAB rsf2csf on the real Schur form). Shared by linalg.decomp.eig, control.math.lyap and
/// linalg.func.sqrtm / linalg.func.logm.
pub struct ComplexSchur {
    pub lam: Vec<C64>,
    pub first: Vec<bool>,
    pub u: DMatrix<C64>,
    pub t: DMatrix<C64>,
}

pub fn complex_schur(a: &DMatrix<f64>) -> Option<ComplexSchur> {
    let (q, t) = crate::lti::schur_robust(a)?;
    Some(rsf2csf(q, t))
}

/// MATLAB rsf2csf on a real Schur form (A = Q T Qᵀ, T quasi-upper-triangular). Used by
/// [`complex_schur`] and by linalg.decomp.schur (`form = "complex"`) after the 2×2 blocks are
/// put in dlanv2 standard form.
pub fn rsf2csf(q: DMatrix<f64>, t: DMatrix<f64>) -> ComplexSchur {
    let n = t.nrows();
    // eigenvalues from the real quasi-triangular T (exact conjugate pairs)
    let mut lam = vec![C64::new(0.0, 0.0); n];
    let mut is_block_first = vec![false; n];
    let mut k = 0;
    while k < n {
        if k + 1 < n && t[(k + 1, k)] != 0.0 {
            let (l1, l2) = block_eigs(t[(k, k)], t[(k, k + 1)], t[(k + 1, k)], t[(k + 1, k + 1)]);
            lam[k] = l1;
            lam[k + 1] = l2;
            is_block_first[k] = true;
            k += 2;
        } else {
            lam[k] = C64::new(t[(k, k)], 0.0);
            k += 1;
        }
    }
    // rsf2csf
    let mut tc: DMatrix<C64> = t.map(|x| C64::new(x, 0.0));
    let mut uc: DMatrix<C64> = q.map(|x| C64::new(x, 0.0));
    for m in (1..n).rev() {
        if t[(m, m - 1)] != 0.0 && is_block_first[m - 1] {
            let mu = lam[m - 1] - tc[(m, m)];
            let sub = tc[(m, m - 1)];
            let r = mu.norm().hypot(sub.norm());
            let c = mu / r;
            let s = sub / r;
            // G = [c̄ s; −s c]; T(k, m−1:n) = G·T(k, m−1:n); T(0:m, k) = T(0:m, k)·Gᴴ; U(:, k) = U(:, k)·Gᴴ
            for j in m - 1..n {
                let (x1, x2) = (tc[(m - 1, j)], tc[(m, j)]);
                tc[(m - 1, j)] = c.conj() * x1 + s * x2;
                tc[(m, j)] = -s * x1 + c * x2;
            }
            for i in 0..=m {
                let (x1, x2) = (tc[(i, m - 1)], tc[(i, m)]);
                tc[(i, m - 1)] = x1 * c + x2 * s.conj();
                tc[(i, m)] = -x1 * s.conj() + x2 * c.conj();
            }
            for i in 0..n {
                let (x1, x2) = (uc[(i, m - 1)], uc[(i, m)]);
                uc[(i, m - 1)] = x1 * c + x2 * s.conj();
                uc[(i, m)] = -x1 * s.conj() + x2 * c.conj();
            }
            tc[(m, m - 1)] = C64::new(0.0, 0.0);
        }
    }
    ComplexSchur { lam, first: is_block_first, u: uc, t: tc }
}

/// Real orthogonal stable / unstable split of a real matrix (spec 10.90 BL-2, v0.4.62).
///
/// Stable means Re(λ) < 0 for continuous time and |λ| < 1 for discrete time; eigenvalues on the
/// stability boundary are classified as unstable. `t_sep` is orthogonal with the stable basis in rows
/// `0..stable_dim` and the unstable basis in rows `stable_dim..n`; hence `t_sep A t_sepᵀ` is block
/// diagonal with the stable block first.
///
/// Algorithm: complex Schur form (reusing `complex_schur`, which is the real Schur kernel plus
/// rsf2csf), reorder the 1×1 diagonal blocks stable-first with unitary adjacent swaps, take a real
/// orthonormal basis of each invariant subspace from the real and imaginary parts of the Schur
/// vectors via the SVD kernel, and verify the cross blocks before returning.
pub struct StableSplit {
    pub t_sep: DMatrix<f64>,
    pub stable_dim: usize,
}

fn complex_swap_adjacent(u: &mut DMatrix<C64>, t: &mut DMatrix<C64>, i: usize) {
    let a = t[(i, i)];
    let b = t[(i, i + 1)];
    let d = t[(i + 1, i + 1)];
    let diff = a - d;
    let nrm = b.norm().hypot(diff.norm());
    if nrm == 0.0 {
        return;
    }
    // G = [[v0, -conj(v1)], [v1, conj(v0)]], v = [-b, a-d]/||[-b, a-d]||.
    // T G has first column d·g1, so Gᴴ T G is upper triangular with diagonal (d, a).
    let v0 = -b / nrm;
    let v1 = diff / nrm;
    let (g00, g01, g10, g11) = (v0, -v1.conj(), v1, v0.conj());
    for r in 0..t.nrows() {
        let (x, y) = (t[(r, i)], t[(r, i + 1)]);
        t[(r, i)] = x * g00 + y * g10;
        t[(r, i + 1)] = x * g01 + y * g11;
    }
    for c in 0..t.ncols() {
        let (x, y) = (t[(i, c)], t[(i + 1, c)]);
        t[(i, c)] = g00.conj() * x + g10.conj() * y;
        t[(i + 1, c)] = g01.conj() * x + g11.conj() * y;
    }
    t[(i + 1, i)] = C64::new(0.0, 0.0);
    for r in 0..u.nrows() {
        let (x, y) = (u[(r, i)], u[(r, i + 1)]);
        u[(r, i)] = x * g00 + y * g10;
        u[(r, i + 1)] = x * g01 + y * g11;
    }
}

fn real_realified_basis(u: &DMatrix<C64>, start: usize, rank: usize, n: usize) -> Option<DMatrix<f64>> {
    if rank == 0 {
        return Some(DMatrix::zeros(n, 0));
    }
    let mut m = DMatrix::zeros(n, 2 * rank);
    for k in 0..rank {
        for i in 0..n {
            let z = u[(i, start + k)];
            m[(i, 2 * k)] = z.re;
            m[(i, 2 * k + 1)] = z.im;
        }
    }
    let (s, sv, _) = crate::kernels::nalg::svd_thin(&m)?;
    // The real and imaginary parts of rank Schur vectors span the rank-dimensional real subspace;
    // require the first `rank` singular values to be clearly nonzero.
    if s.len() < rank || s[rank - 1] <= n.max(2 * rank) as f64 * f64::EPSILON * s[0] {
        return None;
    }
    let mut q = DMatrix::zeros(n, rank);
    for k in 0..rank {
        for i in 0..n {
            q[(i, k)] = sv[(i, k)];
        }
    }
    Some(q)
}

pub fn stable_unstable_split(a: &DMatrix<f64>, discrete: bool) -> Option<StableSplit> {
    let n = a.nrows();
    if n == 0 || a.ncols() != n {
        return None;
    }
    let mut cs = complex_schur(a)?;
    let is_stable = |z: C64| if discrete { z.norm() < 1.0 } else { z.re < 0.0 };
    let mut i = 0;
    while i < n {
        if is_stable(cs.t[(i, i)]) {
            i += 1;
            continue;
        }
        let Some(k) = (i + 1..n).find(|&k| is_stable(cs.t[(k, k)])) else {
            break;
        };
        let mut j = k;
        while j > i {
            complex_swap_adjacent(&mut cs.u, &mut cs.t, j - 1);
            j -= 1;
        }
        i += 1;
    }
    let ns = (0..n).filter(|&k| is_stable(cs.t[(k, k)])).count();
    if (0..ns).any(|k| !is_stable(cs.t[(k, k)])) || (ns..n).any(|k| is_stable(cs.t[(k, k)])) {
        return None;
    }
    let us = real_realified_basis(&cs.u, 0, ns, n)?;
    let uu = real_realified_basis(&cs.u, ns, n - ns, n)?;
    let mut t_sep = DMatrix::zeros(n, n);
    for i in 0..ns {
        for k in 0..n {
            t_sep[(i, k)] = us[(k, i)];
        }
    }
    for i in 0..n - ns {
        for k in 0..n {
            t_sep[(ns + i, k)] = uu[(k, i)];
        }
    }
    // Verify the real basis is orthogonal and block diagonalizes A (defensive; failures mean the
    // Schur reorder or the realification lost accuracy).
    let id = DMatrix::identity(n, n);
    let orth = (&t_sep * t_sep.transpose() - &id).norm();
    let an = a.norm().max(1.0);
    if !(orth <= 1e-8 * n as f64) {
        return None;
    }
    let sep = &t_sep * a * t_sep.transpose();
    let mut cross: f64 = 0.0;
    if ns > 0 && n > ns {
        cross = cross.max(sep.view((0, ns), (ns, n - ns)).norm());
        cross = cross.max(sep.view((ns, 0), (n - ns, ns)).norm());
    }
    if !(cross <= 1e-7 * an) {
        return None;
    }
    Some(StableSplit { t_sep, stable_dim: ns })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::lti::eigenvalues;

    fn check_split(a: &DMatrix<f64>, discrete: bool, want_ns: usize) {
        let sp = stable_unstable_split(a, discrete).expect("split");
        assert_eq!(sp.stable_dim, want_ns);
        let n = a.nrows();
        let sep = &sp.t_sep * a * sp.t_sep.transpose();
        let orth = (&sp.t_sep * sp.t_sep.transpose() - DMatrix::identity(n, n)).norm();
        assert!(orth < 1e-10, "orth {orth}");
        if want_ns > 0 && n > want_ns {
            assert!(sep.view((0, want_ns), (want_ns, n - want_ns)).norm() < 1e-9);
            assert!(sep.view((want_ns, 0), (n - want_ns, want_ns)).norm() < 1e-9);
        }
        let eig = eigenvalues(a);
        let stable = |z: C64| if discrete { z.norm() < 1.0 } else { z.re < 0.0 };
        assert_eq!(eig.iter().filter(|z| stable(**z)).count(), want_ns);
    }

    #[test]
    fn split_stable_mixed_defective_complex_and_boundary() {
        let d = |v: &[f64]| {
            let n = v.len();
            DMatrix::from_fn(n, n, |i, j| if i == j { v[i] } else { 0.0 })
        };
        check_split(&d(&[-1.0, -2.0, -3.0]), false, 3);
        check_split(&d(&[1.0, 2.0]), false, 0);
        check_split(&d(&[-1.0, 0.0, 2.0]), false, 1);
        // stable complex pair + unstable real
        check_split(&DMatrix::from_row_slice(3, 3, &[-1.0, 2.0, 0.0, -2.0, -1.0, 0.0, 0.0, 0.0, 1.0]), false, 2);
        // defective stable block (-1 Jordan) + unstable block (1 Jordan)
        check_split(&DMatrix::from_row_slice(4, 4, &[-1.0, 1.0, 0.0, 0.0, 0.0, -1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 0.0, 1.0]), false, 2);
        // discrete unit-circle boundary is unstable
        check_split(&d(&[0.5, 1.0, -1.0, 0.25]), true, 2);
        check_split(&d(&[-0.5, 0.75]), true, 2);
        check_split(&d(&[1.5, 2.0]), true, 0);
    }
}
