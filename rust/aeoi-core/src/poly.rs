//! Real polynomials in descending powers (spec T-5) and root finding.
use crate::lti::{eigenvalues, poly_from_roots, C64};
use crate::kernels::dense::{lu_factor, lu_solve_refined};
use aeoi_libm::libm;
use nalgebra::DMatrix;

/// Remove leading zeros; the zero polynomial is `[0.0]`.
pub fn strip(p: &[f64]) -> Vec<f64> {
    match p.iter().position(|x| *x != 0.0) {
        None => vec![0.0],
        Some(k) => p[k..].to_vec(),
    }
}

/// Degree; -1 for the zero polynomial.
pub fn degree(p: &[f64]) -> isize {
    let s = strip(p);
    if s.len() == 1 && s[0] == 0.0 {
        -1
    } else {
        s.len() as isize - 1
    }
}

pub fn polyval(p: &[f64], s: C64) -> C64 {
    p.iter().fold(C64::new(0.0, 0.0), |acc, &a| acc * s + a)
}

pub fn polyval_r(p: &[f64], x: f64) -> f64 {
    p.iter().fold(0.0, |acc, &a| acc * x + a)
}

pub fn polymul(a: &[f64], b: &[f64]) -> Vec<f64> {
    let mut r = vec![0.0; a.len() + b.len() - 1];
    for (i, x) in a.iter().enumerate() {
        for (j, y) in b.iter().enumerate() {
            r[i + j] += x * y;
        }
    }
    r
}

/// a + s·b, right-aligned (same power for the last coefficient).
pub fn polyadd_scaled(a: &[f64], b: &[f64], s: f64) -> Vec<f64> {
    let n = a.len().max(b.len());
    let mut r = vec![0.0; n];
    for (k, x) in a.iter().enumerate() {
        r[n - a.len() + k] += x;
    }
    for (k, x) in b.iter().enumerate() {
        r[n - b.len() + k] += s * x;
    }
    r
}

pub fn polyder(p: &[f64]) -> Vec<f64> {
    let n = p.len();
    if n <= 1 {
        return vec![0.0];
    }
    (0..n - 1).map(|k| p[k] * (n - 1 - k) as f64).collect()
}

/// Polynomial long division (descending powers): u = conv(v, q) + r, with deg r < deg v.
/// Leading zero coefficients of both inputs are removed. Returns q with length max(1, m−n+1) and
/// r padded to length m (the quotient positions are exact zeros), where m = len(strip(u)),
/// n = len(strip(v)). The zero divisor is not handled here; callers must reject it.
pub fn deconv(u: &[f64], v: &[f64]) -> (Vec<f64>, Vec<f64>) {
    let u = strip(u);
    let v = strip(v);
    let (m, n) = (u.len(), v.len());
    if n == 1 && v[0] == 0.0 {
        return (vec![0.0], u);
    }
    if m < n {
        return (vec![0.0], u);
    }
    let mut r = u.clone();
    let qlen = m - n + 1;
    let mut q = vec![0.0; qlen];
    for k in 0..qlen {
        let factor = r[k] / v[0];
        q[k] = factor;
        if factor != 0.0 {
            for j in 0..n {
                r[k + j] -= factor * v[j];
            }
        }
    }
    let mut rem = vec![0.0; m];
    if n > 1 {
        rem[m - (n - 1)..].copy_from_slice(&r[m - (n - 1)..]);
    }
    (q, rem)
}

/// Real polynomial with the given (conjugate-closed) roots, monic.
pub fn poly_real(roots: &[C64]) -> Vec<f64> {
    poly_from_roots(roots).iter().map(|c| c.re).collect()
}

/// Parlett–Reinsch diagonal balancing with powers of 2 (exact similarity, no rounding error).
pub fn balance(a: &mut DMatrix<f64>) {
    let n = a.nrows();
    if !a.iter().all(|x| x.is_finite()) {
        return;
    }
    let (radix, sqrdx) = (2.0f64, 4.0f64);
    for _sweep in 0..100 {
        let mut done = true;
        for i in 0..n {
            let (mut c, mut r) = (0.0, 0.0);
            for j in 0..n {
                if j != i {
                    c += a[(j, i)].abs();
                    r += a[(i, j)].abs();
                }
            }
            if c != 0.0 && r != 0.0 {
                let s = c + r;
                let mut f = 1.0;
                let mut g = r / radix;
                let mut guard = 0;
                while c < g && guard < 2100 {
                    f *= radix;
                    c *= sqrdx;
                    guard += 1;
                }
                g = r * radix;
                while c > g && guard < 4200 {
                    guard += 1;
                    f /= radix;
                    c /= sqrdx;
                }
                if (c + r) / f < 0.95 * s {
                    done = false;
                    for j in 0..n {
                        a[(i, j)] /= f;
                    }
                    for j in 0..n {
                        a[(j, i)] *= f;
                    }
                }
            }
        }
        if done {
            break;
        }
    }
}

fn polish(q: &[f64], dq: &[f64], z0: C64) -> C64 {
    let mut z = z0;
    let mut v = polyval(q, z).norm();
    for _ in 0..4 {
        let d = polyval(dq, z);
        if d.norm() == 0.0 || v == 0.0 {
            break;
        }
        let z1 = z - polyval(q, z) / d;
        let v1 = polyval(q, z1).norm();
        if v1 < v {
            z = z1;
            v = v1;
        } else {
            break;
        }
    }
    z
}

/// Roots of a real polynomial: exact zero roots for trailing zero coefficients, the rest from the
/// eigenvalues of the balanced companion matrix, polished by ≤ 4 Newton steps (accepted only if
/// |p(z)| decreases), conjugate pairs kept exactly conjugate. Order: as produced (callers sort).
pub fn roots(p: &[f64]) -> Vec<C64> {
    let p = strip(p);
    if p.len() <= 1 || !p.iter().all(|x| x.is_finite()) {
        return vec![];
    }
    let nz = p.iter().rev().take_while(|x| **x == 0.0).count();
    let q = &p[..p.len() - nz];
    let n = q.len() - 1;
    let mut out = vec![C64::new(0.0, 0.0); nz];
    if n == 0 {
        return out;
    }
    let mut c = DMatrix::zeros(n, n);
    for j in 0..n {
        c[(0, j)] = -q[j + 1] / q[0];
    }
    for i in 1..n {
        c[(i, i - 1)] = 1.0;
    }
    balance(&mut c);
    let ev = eigenvalues(&c);
    let dq = polyder(q);
    let mut polished = Vec::with_capacity(n);
    for z in &ev {
        if z.im < 0.0 {
            continue;
        }
        if z.im == 0.0 {
            let r = polish(q, &dq, *z);
            polished.push(C64::new(r.re, 0.0));
        } else {
            let mut r = polish(q, &dq, *z);
            if r.im <= 0.0 {
                r = *z;
            }
            polished.push(r);
            polished.push(r.conj());
        }
    }
    if polished.len() == n {
        out.extend(polished);
    } else {
        out.extend(ev);
    }
    out
}

/// Synthetic division by (s − p) for a polynomial in *ascending* powers; returns the quotient,
/// discarding the remainder. The input must be non-empty.
fn div_linear_asc(p: &[C64], root: C64) -> Vec<C64> {
    let d = p.len() - 1;
    let mut q = vec![C64::new(0.0, 0.0); d];
    if d == 0 {
        return q;
    }
    let mut c = p[d];
    q[d - 1] = c;
    for k in (1..d).rev() {
        c = p[k] + root * c;
        q[k - 1] = c;
    }
    q
}

/// Coefficients of a descending polynomial as an ascending vector of length n (higher degrees
/// dropped, lower degrees right-aligned to degree 0).
fn asc_pad(p: &[f64], n: usize) -> Vec<f64> {
    let mut out = vec![0.0; n];
    for (i, &v) in p.iter().enumerate() {
        let deg = p.len() - 1 - i;
        if deg < n {
            out[deg] = v;
        }
    }
    out
}

/// High-precision-style result of `residue` (all fields are f64/C64; the kernel is deterministic).
pub struct ResidueResult {
    pub r: Vec<C64>,
    pub p: Vec<C64>,
    /// Direct polynomial term (empty when deg b < deg a after stripping leading zeros).
    pub k: Vec<f64>,
    /// Multiplicity of the pole for each entry of r/p (entries of a repeated pole are consecutive,
    /// with residues ordered for powers 1, 2, …, m).
    pub multiplicity: Vec<usize>,
    /// Number of non-exact pole clusters (components of overlapping root inclusion discs with >1 root).
    pub clusters: usize,
    /// Relative coefficient residual ‖B − (Σ rᵢ·A/(s−pᵢ) + A·k)‖∞ / max(1, ‖B‖∞), with B/A
    /// normalized by the leading denominator coefficient.
    pub reconstruction_error: f64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ResidueError {
    /// The confluent system is singular (including an all-zero denominator).
    Singular,
    /// Roots, scaling, the linear solve or the reconstruction produced a non-finite value.
    NonFinite,
}

/// Partial-fraction expansion B(s)/A(s) = Σ rᵢ/(s−pᵢ) + k(s) for real polynomials in descending
/// powers. Forward direction only. Poles follow the `roots`/`poles_zeros` order (real part
/// ascending, imaginary part descending), repeated poles are grouped and listed with residues for
/// powers 1..m. Clusters are formed from the overlapping inclusion discs of the roots (the same
/// clusters that `fit.poly.roots` reports). Returns None for a zero denominator, non-finite input,
/// or a numerically singular confluent system. Leading zeros must be stripped by the caller.
pub fn residue(b: &[f64], a: &[f64]) -> Result<ResidueResult, ResidueError> {
    let b = strip(b);
    let a = strip(a);
    if a.len() == 1 && a[0] == 0.0 {
        return Err(ResidueError::Singular);
    }
    if !b.iter().all(|x| x.is_finite()) || !a.iter().all(|x| x.is_finite()) || a[0] == 0.0 {
        return Err(ResidueError::NonFinite);
    }
    let scale = a[0];
    let an: Vec<f64> = a.iter().map(|x| x / scale).collect();
    let bn: Vec<f64> = b.iter().map(|x| x / scale).collect();
    if !an.iter().all(|x| x.is_finite()) || !bn.iter().all(|x| x.is_finite()) {
        return Err(ResidueError::NonFinite);
    }
    let n = an.len() - 1;
    let nz = an.iter().rev().take_while(|x| **x == 0.0).count();
    let q = &an[..an.len() - nz];
    let mq = q.len() - 1;

    struct Group {
        p: C64,
        m: usize,
        cluster: bool,
        exact_zero: bool,
    }
    let mut groups: Vec<Group> = Vec::new();
    if nz > 0 {
        groups.push(Group { p: C64::new(0.0, 0.0), m: nz, cluster: false, exact_zero: true });
    }
    if mq > 0 {
        let zq = roots(q);
        if zq.len() != mq || zq.iter().any(|z| !(z.re.is_finite() && z.im.is_finite())) {
            return Err(ResidueError::NonFinite);
        }
        // MATLAB `residue` / `mpoles` grouping (author 2026-12-16, v0.4.63): roots taken in order of
        // decreasing modulus; every unassigned root within MPOLES_TOL·|z0| of the first unassigned
        // root z0 (within MPOLES_TOL when z0 = 0) joins its group; the group's pole is the mean.
        let mut order: Vec<usize> = (0..zq.len()).collect();
        order.sort_by(|&i, &j| zq[j].norm().partial_cmp(&zq[i].norm()).unwrap_or(std::cmp::Ordering::Equal).then(i.cmp(&j)));
        let mut assigned = vec![false; zq.len()];
        for oi in 0..order.len() {
            let i0 = order[oi];
            if assigned[i0] {
                continue;
            }
            let z0 = zq[i0];
            let tol = if z0.norm() > 0.0 { MPOLES_TOL * z0.norm() } else { MPOLES_TOL };
            let mut mem = Vec::new();
            for &j in &order[oi..] {
                if !assigned[j] && (zq[j] - z0).norm() <= tol {
                    assigned[j] = true;
                    mem.push(j);
                }
            }
            let m = mem.len();
            let mut c = C64::new(0.0, 0.0);
            let mut im_abs = 0.0f64;
            for &i in &mem {
                c += zq[i];
                im_abs += zq[i].im.abs();
            }
            let mut p = c / m as f64;
            // A group that holds a conjugate-closed set of roots (a real multiple root that the
            // root finder split into a complex pair) has a real mean.
            if p.im.abs() <= 8.0 * f64::EPSILON * im_abs {
                p.im = 0.0;
            }
            // A merged group's mean inherits the O(u^(1/m)) spread of the computed roots only partly
            // ((s+1)^3 gave −1.0000027); refine it as the simple root of A^(m−1) by Newton steps that
            // reduce |A^(m−1)| and stay inside the group's tolerance disc.
            if m > 1 {
                let real_group = p.im == 0.0;
                p = refine_multiple_root(q, m, p, tol);
                if real_group {
                    p.im = 0.0;
                }
            }
            if !(p.re.is_finite() && p.im.is_finite()) {
                return Err(ResidueError::NonFinite);
            }
            groups.push(Group { p, m, cluster: m > 1, exact_zero: false });
        }
        // Exactly conjugate groups: the negative-imaginary group takes the conjugate of its partner.
        for gi in 0..groups.len() {
            if groups[gi].p.im < 0.0 {
                let (pg, mg) = (groups[gi].p, groups[gi].m);
                if let Some(h) = groups.iter().position(|h| h.m == mg && h.p.im > 0.0 && (h.p.conj() - pg).norm() <= MPOLES_TOL * pg.norm()) {
                    groups[gi].p = groups[h].p.conj();
                }
            }
        }
    }
    groups.sort_by(|a, b| {
        a.p.re.partial_cmp(&b.p.re).unwrap_or(std::cmp::Ordering::Equal).then(b.p.im.partial_cmp(&a.p.im).unwrap_or(std::cmp::Ordering::Equal)).then(b.m.cmp(&a.m))
    });
    // Groups that merged more than one computed root (MATLAB treats them as one repeated pole).
    let clusters = groups.iter().filter(|g| g.cluster).count();
    let total: usize = groups.iter().map(|g| g.m).sum();
    if total != n {
        return Err(ResidueError::Singular);
    }

    // Direct term: empty for a proper fraction (length(b) < length(a)), otherwise the quotient.
    let mut k: Vec<f64> = Vec::new();
    let proper_src: Vec<f64>;
    if bn.len() >= an.len() {
        let (quot, rem) = deconv(&bn, &an);
        k = quot;
        proper_src = rem;
    } else {
        proper_src = bn.clone();
    }
    // The confluent system has n rows (degrees 0..n−1) and n unknowns.
    let mut b_asc = asc_pad(&proper_src, n);
    if b_asc.iter().any(|x| !x.is_finite()) || k.iter().any(|x| !x.is_finite()) {
        return Err(ResidueError::NonFinite);
    }

    let a_asc: Vec<f64> = an.iter().rev().copied().collect();
    let mut mcols: Vec<(usize, usize, Vec<C64>)> = Vec::with_capacity(n); // (group, power, basis asc)
    let mut mat = vec![C64::new(0.0, 0.0); n * n];
    let mut col = 0usize;
    for (gi, g) in groups.iter().enumerate() {
        let mut basis: Vec<C64> = a_asc.iter().map(|&v| C64::new(v, 0.0)).collect();
        for r in 1..=g.m {
            basis = div_linear_asc(&basis, g.p);
            for (deg, &v) in basis.iter().enumerate() {
                if deg < n {
                    mat[deg * n + col] = v;
                }
            }
            mcols.push((gi, r, basis.clone()));
            col += 1;
        }
    }
    if col != n {
        return Err(ResidueError::Singular);
    }

    let residuals_zero = b_asc.iter().all(|x| *x == 0.0);
    let mut residues = vec![C64::new(0.0, 0.0); n];
    if !residuals_zero {
        // Row equilibration keeps the real block system from being dominated by one basis column.
        for i in 0..n {
            let d = (0..n).map(|j| mat[i * n + j].norm()).fold(0.0, f64::max);
            if d > 0.0 {
                for j in 0..n {
                    mat[i * n + j] /= d;
                }
                b_asc[i] /= d;
            }
        }
        let nn = 2 * n;
        let mut real = vec![0.0; nn * nn];
        let mut rhs = vec![0.0; nn];
        for i in 0..n {
            rhs[i] = b_asc[i];
            for j in 0..n {
                let c = mat[i * n + j];
                real[i * nn + j] = c.re;
                real[i * nn + (n + j)] = -c.im;
                real[(n + i) * nn + j] = c.im;
                real[(n + i) * nn + (n + j)] = c.re;
            }
        }
        let lu = lu_factor(&real, nn);
        if lu.zero_pivot.is_some() {
            return Err(ResidueError::Singular);
        }
        let (sol, _steps) = lu_solve_refined(&lu, &real, nn, &rhs, 2);
        if sol.iter().any(|x| !x.is_finite()) {
            return Err(ResidueError::NonFinite);
        }
        for j in 0..n {
            residues[j] = C64::new(sol[j], sol[n + j]);
        }
    }

    // Review of v0.4.60 / v0.4.63: the confluent system above is solved in coefficient space and is
    // badly conditioned for small residues even when the poles are well separated. Every group is
    // therefore evaluated from its Laurent expansion: for a pole p of multiplicity m,
    // N(s)/A(s) = F(s)/(s−p)^m with F = N / Π_{h≠g}(s−p_h)^{m_h}, and the coefficient of (s−p)^-k is
    // the Taylor coefficient F_{m−k}(p) (this is MATLAB's resi2 for repeated poles; m = 1 gives
    // N(p)/Π(p−p_h)^{m_h}). The exact zero-root group uses the exact coefficients of Q = A/s^m.
    // The system's values remain only where a Laurent value is not finite.
    if !residuals_zero {
        let num_asc = asc_pad(&proper_src, n);
        let poles: Vec<(C64, usize)> = groups.iter().map(|h| (h.p, h.m)).collect();
        let col_of = |gi: usize, r: usize| mcols.iter().position(|(g, rr, _)| *g == gi && *rr == r);
        let mut direct: Vec<Option<C64>> = vec![None; n];
        let fill = |gi: usize, vals: &[C64], direct: &mut Vec<Option<C64>>| {
            for (k, v) in vals.iter().enumerate() {
                if let Some(c) = col_of(gi, k + 1) {
                    direct[c] = Some(*v);
                }
            }
        };
        for (gi, g) in groups.iter().enumerate() {
            if g.exact_zero {
                // Exact zero root of multiplicity m = nz: N(s)/(s^m Q(s)), Q(0) ≠ 0; the coefficient of
                // s^-r is c_{m-r} of the power series N/Q.
                let q_asc: Vec<f64> = q.iter().rev().copied().collect();
                let m = g.m;
                let mut c = vec![0.0f64; m];
                for i in 0..m {
                    let mut t = if i < num_asc.len() { num_asc[i] } else { 0.0 };
                    for j in 1..=i {
                        if j < q_asc.len() {
                            t -= q_asc[j] * c[i - j];
                        }
                    }
                    c[i] = t / q_asc[0];
                }
                if c.iter().all(|x| x.is_finite()) {
                    let vals: Vec<C64> = (1..=m).map(|r| C64::new(c[m - r], 0.0)).collect();
                    fill(gi, &vals, &mut direct);
                }
            } else if g.p.im >= 0.0 {
                if let Some(vals) = laurent_residues(&num_asc, &poles, gi) {
                    fill(gi, &vals, &mut direct);
                }
            }
        }
        // Conjugate groups get exactly conjugate residues.
        for (gi, g) in groups.iter().enumerate() {
            if g.p.im >= 0.0 {
                continue;
            }
            let partner = groups.iter().position(|h| h.m == g.m && h.p == g.p.conj());
            let vals: Option<Vec<C64>> = match partner {
                Some(h) => (1..=g.m).map(|r| col_of(h, r).and_then(|c| direct[c]).map(|v| v.conj())).collect(),
                None => laurent_residues(&num_asc, &poles, gi),
            };
            if let Some(vals) = vals {
                fill(gi, &vals, &mut direct);
            }
        }
        for j in 0..n {
            if let Some(v) = direct[j] {
                residues[j] = v;
            }
        }
    }

    // Reconstruct the expansion with the model denominator Ã = Π (s − p_g)^{m_g} (v0.4.63): MATLAB-style
    // grouping replaces nearby roots by their mean, so the check has two parts: Ã must match the
    // normalized input denominator, and Σ r·Ã/(s−p)^k + Ã·k must match the numerator. Both are judged
    // relative to the size of what is summed (scale-invariant). The quotients Ã/(s−p)^k are exact up to
    // rounding because p is a root of Ã.
    let one = C64::new(1.0, 0.0);
    let mut at = vec![one];
    let mut at_mag = vec![1.0f64];
    for g in groups.iter() {
        for _ in 0..g.m {
            let mut nx = vec![C64::new(0.0, 0.0); at.len() + 1];
            let mut nm = vec![0.0f64; at_mag.len() + 1];
            for (i, &c) in at.iter().enumerate() {
                nx[i] -= c * g.p;
                nx[i + 1] += c;
            }
            for (i, &c) in at_mag.iter().enumerate() {
                nm[i] += c * g.p.norm();
                nm[i + 1] += c;
            }
            at = nx;
            at_mag = nm;
        }
    }
    let mut den_err = 0.0f64;
    for (i, &c) in at.iter().enumerate() {
        let want = if i < a_asc.len() { a_asc[i] } else { 0.0 };
        den_err = den_err.max((c - C64::new(want, 0.0)).norm());
    }
    let den_scale = at_mag.iter().copied().fold(0.0, f64::max);
    let den_rel = if den_scale > 0.0 { den_err / den_scale } else { den_err };

    let cmp_len = bn.len().max(an.len());
    let mut bhat = vec![C64::new(0.0, 0.0); cmp_len];
    // mag[deg] = Σ |term coefficients|: the size of what is summed.
    let mut mag = vec![0.0f64; cmp_len];
    for (gi, g) in groups.iter().enumerate() {
        let mut basis = at.clone();
        for r in 1..=g.m {
            basis = div_linear_asc(&basis, g.p);
            if let Some(j) = mcols.iter().position(|(gg, rr, _)| *gg == gi && *rr == r) {
                for (deg, &v) in basis.iter().enumerate() {
                    if deg < cmp_len {
                        bhat[deg] += residues[j] * v;
                        mag[deg] += residues[j].norm() * v.norm();
                    }
                }
            }
        }
    }
    if !k.is_empty() {
        let k_asc: Vec<f64> = k.iter().rev().copied().collect();
        for (i, &av) in at.iter().enumerate() {
            for (j, &kv) in k_asc.iter().enumerate() {
                if i + j < cmp_len {
                    bhat[i + j] += av * kv;
                    mag[i + j] += av.norm() * kv.abs();
                }
            }
        }
    }
    let bn_asc = asc_pad(&bn, cmp_len);
    let mut err = 0.0f64;
    let mut bmax = 0.0f64;
    for (i, &v) in bn_asc.iter().enumerate() {
        bmax = bmax.max(v.abs());
        let d = (bhat[i] - C64::new(v, 0.0)).norm();
        err = err.max(d);
    }
    let scale_ref = bmax.max(mag.iter().copied().fold(0.0, f64::max));
    let num_rel = if scale_ref > 0.0 { err / scale_ref } else { err };
    let reconstruction_error = num_rel.max(den_rel);
    if !reconstruction_error.is_finite() {
        return Err(ResidueError::NonFinite);
    }

    let mut r = Vec::with_capacity(n);
    let mut p = Vec::with_capacity(n);
    let mut multiplicity = Vec::with_capacity(n);
    for (j, (gi, _r, _basis)) in mcols.iter().enumerate() {
        let g = &groups[*gi];
        r.push(residues[j]);
        p.push(g.p);
        multiplicity.push(g.m);
    }
    Ok(ResidueResult { r, p, k, multiplicity, clusters, reconstruction_error })
}

/// Newton refinement of the centre p of a group of m computed roots of q (descending, q[0] ≠ 0) as a
/// simple root of the (m−1)-th derivative of q. A step is accepted only when it reduces |q^(m−1)| and
/// keeps p within `tol` of the starting mean.
fn refine_multiple_root(q: &[f64], m: usize, p0: C64, tol: f64) -> C64 {
    let deg = q.len() - 1;
    if m == 0 || m > deg {
        return p0;
    }
    // d = q^(m−1), descending; dd = d'.
    let mut d: Vec<f64> = q.to_vec();
    for _ in 0..(m - 1) {
        let n = d.len() - 1;
        d = d[..n].iter().enumerate().map(|(i, &c)| c * (n - i) as f64).collect();
    }
    let n = d.len() - 1;
    if n == 0 {
        return p0;
    }
    let dd: Vec<f64> = d[..n].iter().enumerate().map(|(i, &c)| c * (n - i) as f64).collect();
    let ev = |c: &[f64], z: C64| c.iter().fold(C64::new(0.0, 0.0), |acc, &a| acc * z + C64::new(a, 0.0));
    let mut p = p0;
    let mut fp = ev(&d, p).norm();
    for _ in 0..6 {
        let g = ev(&dd, p);
        if !(g.norm() > 0.0) {
            break;
        }
        let cand = p - ev(&d, p) / g;
        let fc = ev(&d, cand).norm();
        if !(cand.re.is_finite() && cand.im.is_finite()) || (cand - p0).norm() > tol || !(fc < fp) {
            break;
        }
        p = cand;
        fp = fc;
    }
    p
}

/// MATLAB's relative tolerance for treating computed roots as one repeated pole (`mpoles`, 1e-3).
pub const MPOLES_TOL: f64 = 1e-3;

/// Laurent coefficients r_1..r_m of N(s)/A(s) at the pole p = poles[j].0 of multiplicity m, for a
/// monic A = Π (s − p_h)^{m_h}: r_k = [t^{m−k}] N(p+t) / Π_{h≠j}(p − p_h + t)^{m_h}. The constant
/// Π (p − p_h)^{m_h} is kept as mantissa × 2^e (no overflow or underflow at high degree); the
/// remaining factor Π (1 + t/(p − p_h))^{m_h} is a truncated power series. None if not finite.
fn laurent_residues(num_asc: &[f64], poles: &[(C64, usize)], j: usize) -> Option<Vec<C64>> {
    let (p, m) = poles[j];
    // Taylor coefficients of N at p (repeated synthetic division), orders 0..m−1.
    let mut coef: Vec<C64> = num_asc.iter().rev().map(|&c| C64::new(c, 0.0)).collect(); // descending
    let mut nt = vec![C64::new(0.0, 0.0); m];
    for k in 0..m {
        if coef.is_empty() {
            break;
        }
        let mut h = C64::new(0.0, 0.0);
        let mut quot = Vec::with_capacity(coef.len().saturating_sub(1));
        for (i, &c) in coef.iter().enumerate() {
            h = h * p + c;
            if i + 1 < coef.len() {
                quot.push(h);
            }
        }
        nt[k] = h;
        coef = quot;
    }
    // Constant and series of Π_{h≠j} (d_h + t)^{m_h}, d_h = p − p_h.
    let mut mant = C64::new(1.0, 0.0);
    let mut e: i32 = 0;
    let mut ser = vec![C64::new(0.0, 0.0); m];
    ser[0] = C64::new(1.0, 0.0);
    for (h, &(ph, mh)) in poles.iter().enumerate() {
        if h == j {
            continue;
        }
        let d = p - ph;
        if !(d.norm() > 0.0) {
            return None;
        }
        let inv = C64::new(1.0, 0.0) / d;
        for _ in 0..mh {
            mant *= d;
            let mx = mant.re.abs().max(mant.im.abs());
            if !(mx.is_finite() && mx > 0.0) {
                return None;
            }
            let k = ((mx.to_bits() >> 52) & 0x7ff) as i32 - 1023;
            if !(-500..=500).contains(&k) {
                let f = f64::from_bits(((1023 - k) as u64) << 52);
                mant = C64::new(mant.re * f, mant.im * f);
                e += k;
            }
            // ser ← ser · (1 + t·inv), truncated to m terms.
            for i in (1..m).rev() {
                let prev = ser[i - 1];
                ser[i] += prev * inv;
            }
        }
    }
    // F = N / series, then divide by the constant.
    let mut f = vec![C64::new(0.0, 0.0); m];
    for i in 0..m {
        let mut t = nt[i];
        for k in 1..=i {
            t -= ser[k] * f[i - k];
        }
        f[i] = t; // ser[0] = 1
    }
    let mut out = Vec::with_capacity(m);
    for k in 1..=m {
        let mut v = f[m - k] / mant;
        let mut rem = -e;
        while rem != 0 {
            let step = rem.clamp(-1000, 1000);
            let fct = f64::from_bits(((step + 1023) as u64) << 52);
            v = C64::new(v.re * fct, v.im * fct);
            rem -= step;
        }
        if !(v.re.is_finite() && v.im.is_finite()) {
            return None;
        }
        out.push(v);
    }
    Some(out)
}

/// γ_k = k·u/(1 − k·u) (Higham 2002 §3.1).
pub fn gamma(k: usize) -> f64 {
    let ku = k as f64 * (f64::EPSILON / 2.0);
    ku / (1.0 - ku)
}

/// Compensated Horner (Graillat, Langlois & Louvet 2005, "Compensated Horner scheme"): p(x) as accurate
/// as if computed in twice the working precision and then rounded. Returns (value, bound, p̃) with
/// p̃ = Σ|a_i||x|^i and |value − p(x)| ≤ bound, where bound = (u|value| + γ_{2n}²·p̃)/(1 − u)·(1 + 4u)
/// covers the theorem |CompHorner − p(x)| ≤ u|p(x)| + γ_{2n}²·p̃(x) together with the rounding of the
/// bound itself (p̃ is evaluated upward-safe via the factor 1/(1 − γ_{2n})). Valid without underflow or
/// overflow; a non-finite value or bound means overflow. No FMA: bitwise identical on every platform.
pub fn comp_horner(p: &[f64], x: f64) -> (f64, f64, f64) {
    use crate::kernels::sum::{two_prod, two_sum};
    let n = p.len().saturating_sub(1);
    if p.is_empty() {
        return (0.0, 0.0, 0.0);
    }
    let mut s = p[0];
    let mut c = 0.0f64;
    let mut pt = p[0].abs();
    let ax = x.abs();
    for &a in &p[1..] {
        let (pi, pe) = two_prod(s, x);
        let (si, se) = two_sum(pi, a);
        s = si;
        c = c * x + (pe + se);
        pt = pt * ax + a.abs();
    }
    let r = s + c;
    if n == 0 {
        return (r, 0.0, pt);
    }
    let u = f64::EPSILON / 2.0;
    let g = gamma(2 * n);
    let ptu = pt / (1.0 - g);
    let bound = (u * r.abs() + g * g * ptu) / (1.0 - u) * (1.0 + 4.0 * u);
    (r, bound, pt)
}

/// Inclusion discs for the roots of q (degree m ≥ 1, q[0] ≠ 0) from distinct approximations z
/// (Braess & Hadeler 1973; Carstensen 1991): every root of q lies in ∪ D(z_i, m·|W_i|) with the Weierstrass
/// correction W_i = q(z_i) / (q[0]·Π_{j≠i}(z_i − z_j)), and a connected component of k discs contains exactly
/// k roots (with multiplicity). The radii include the rounding of q(z_i) (complex Horner, ≤ γ_{4m+4}·q̃(|z_i|))
/// and of the product. Approximations that coincide exactly (Newton polishing can drive the two halves of a
/// double root onto the same f64) are first split onto a circle of radius max(|c|, 1)·u^(1/k) around their
/// common value c (the natural spread of a k-fold root); the theorem is applied to the split set and each
/// radius is enlarged by the split distance, so the discs around the original z_i stay valid. Returns
/// (radii, componentwise backward errors |q(z_i)|/q̃(|z_i|) at the original z_i).
pub fn inclusion_radii(q: &[f64], z: &[C64]) -> (Vec<f64>, Vec<f64>) {
    let m = q.len() - 1;
    let g = gamma(4 * m + 4);
    let u = f64::EPSILON / 2.0;
    // split exactly coincident approximations (deterministic: angles 2πj/k in order of appearance)
    let mut zs: Vec<C64> = z.to_vec();
    let mut done = vec![false; z.len()];
    for i in 0..z.len() {
        if done[i] {
            continue;
        }
        let grp: Vec<usize> = (i..z.len()).filter(|&j| z[j] == z[i]).collect();
        if grp.len() > 1 {
            let k = grp.len();
            let eps = z[i].norm().max(1.0) * libm::pow(u, 1.0 / k as f64);
            for (t, &j) in grp.iter().enumerate() {
                let th = 2.0 * std::f64::consts::PI * t as f64 / k as f64;
                zs[j] = z[i] + C64::new(eps * libm::cos(th), eps * libm::sin(th));
            }
        }
        for &j in &grp {
            done[j] = true;
        }
    }
    let mut radii = Vec::with_capacity(z.len());
    let mut eta = Vec::with_capacity(z.len());
    for (i, zi) in z.iter().enumerate() {
        let shift = (zs[i] - zi).norm();
        let zi = &zs[i];
        let mut v = C64::new(0.0, 0.0);
        let mut qt = 0.0f64;
        let az = zi.norm();
        for &a in q {
            v = v * zi + a;
            qt = qt * az + a.abs();
        }
        let num = v.norm() + g * qt;
        let mut prod = C64::new(q[0], 0.0);
        for (j, zj) in zs.iter().enumerate() {
            if j != i {
                prod *= zi - zj;
            }
        }
        let den = prod.norm() * (1.0 - g);
        radii.push(if den > 0.0 { (m as f64 * num / den + shift) * (1.0 + 8.0 * u) } else { f64::INFINITY });
        // backward error at the original approximation
        let (mut v0, mut qt0) = (C64::new(0.0, 0.0), 0.0f64);
        let az0 = z[i].norm();
        for &a in q {
            v0 = v0 * z[i] + a;
            qt0 = qt0 * az0 + a.abs();
        }
        eta.push(if qt0 > 0.0 { v0.norm() / qt0 } else { 0.0 });
    }
    (radii, eta)
}

/// Connected components of overlapping discs (|z_i − z_j| ≤ r_i + r_j): component id per disc, ids 0, 1, …
/// in order of first appearance.
pub fn disc_components(z: &[C64], r: &[f64]) -> Vec<usize> {
    let n = z.len();
    let mut parent: Vec<usize> = (0..n).collect();
    fn find(p: &mut Vec<usize>, i: usize) -> usize {
        let mut i = i;
        while p[i] != i {
            p[i] = p[p[i]];
            i = p[i];
        }
        i
    }
    for i in 0..n {
        for j in i + 1..n {
            if (z[i] - z[j]).norm() <= r[i] + r[j] {
                let (a, b) = (find(&mut parent, i), find(&mut parent, j));
                if a != b {
                    parent[b.max(a)] = a.min(b);
                }
            }
        }
    }
    let mut ids = vec![usize::MAX; n];
    let mut next = 0;
    let mut out = vec![0; n];
    for i in 0..n {
        let root = find(&mut parent, i);
        if ids[root] == usize::MAX {
            ids[root] = next;
            next += 1;
        }
        out[i] = ids[root];
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn comp_horner_beats_horner_near_multiple_root() {
        // (x − 1)^6 expanded at x = 1.001 (x − 1 is exact by Sterbenz, so d^6 is the truth to ~6u)
        let p = [1.0, -6.0, 15.0, -20.0, 15.0, -6.0, 1.0];
        let x = 1.001f64;
        let (r, b, _) = comp_horner(&p, x);
        let truth = (x - 1.0).powi(6);
        assert!((r - truth).abs() <= b + 8.0 * f64::EPSILON * truth, "{r:e} vs {truth:e}, bound {b:e}");
        assert!((r - truth).abs() <= 1e-3 * truth, "{r:e}");
        assert!((polyval_r(&p, x) - truth).abs() > 10.0 * truth);
        assert_eq!(comp_horner(&[3.5], 1e300), (3.5, 0.0, 3.5));
    }
    #[test]
    fn inclusion_discs_contain_roots() {
        let q = [1.0, -6.0, 11.0, -6.0];
        let z = [C64::new(1.0 + 1e-9, 0.0), C64::new(2.0, 1e-10), C64::new(3.0 - 1e-9, 0.0)];
        let (r, _) = inclusion_radii(&q, &z);
        for (zi, w) in z.iter().zip([1.0, 2.0, 3.0]) {
            assert!(r.iter().zip(&z).any(|(ri, zj)| (zj - C64::new(w, 0.0)).norm() <= *ri), "{zi}");
        }
        assert_eq!(disc_components(&z, &r), vec![0, 1, 2]);
        // double root: the two discs overlap
        let q = [1.0, -2.0, 1.0];
        let z = [C64::new(1.0 - 1e-8, 0.0), C64::new(1.0 + 1e-8, 0.0)];
        let (r, _) = inclusion_radii(&q, &z);
        assert_eq!(disc_components(&z, &r), vec![0, 0]);
    }
    #[test]
    fn roots_basic() {
        let mut r = roots(&[1.0, -6.0, 11.0, -6.0]);
        r.sort_by(|a, b| a.re.partial_cmp(&b.re).unwrap());
        for (x, w) in r.iter().zip([1.0, 2.0, 3.0]) {
            assert!((x.re - w).abs() < 1e-13 && x.im == 0.0);
        }
        let r = roots(&[1.0, 2.0, 5.0, 0.0]);
        assert_eq!(r.len(), 3);
        assert!(r.iter().any(|z| z.norm() == 0.0));
        assert!(r.iter().any(|z| (z - C64::new(-1.0, 2.0)).norm() < 1e-14));
        assert!(r.iter().any(|z| (z - C64::new(-1.0, -2.0)).norm() < 1e-14));
        assert!(roots(&[0.0, 3.0]).is_empty());
    }
    #[test]
    fn poly_ops() {
        assert_eq!(polymul(&[1.0, 1.0], &[1.0, -1.0]), vec![1.0, 0.0, -1.0]);
        assert_eq!(polyadd_scaled(&[1.0, 0.0, 0.0], &[1.0, 2.0], -1.0), vec![1.0, -1.0, -2.0]);
        assert_eq!(polyder(&[3.0, 2.0, 1.0]), vec![6.0, 2.0]);
    }
    fn cz(z: C64, re: f64, im: f64) -> bool {
        (z.re - re).abs() < 1e-11 && (z.im - im).abs() < 1e-11
    }
    fn eqd(a: &[f64], b: &[f64]) -> bool {
        a.len() == b.len() && a.iter().zip(b).all(|(x, y)| (x - y).abs() <= 1e-11 * y.abs().max(1.0))
    }
    #[test]
    fn deconv_basic() {
        assert_eq!(deconv(&[3.0, 6.0, 9.0, 9.0], &[1.0, 2.0, 3.0]), (vec![3.0, 0.0], vec![0.0, 0.0, 0.0, 9.0]));
        let (q, r) = deconv(&[1.0, 2.0, 3.0], &[1.0, 1.0]);
        assert!(eqd(&q, &[1.0, 1.0]) && eqd(&r, &[0.0, 0.0, 2.0]));
        assert_eq!(deconv(&[3.0, 6.0], &[1.0, 2.0, 3.0]), (vec![0.0], vec![3.0, 6.0]));
        assert_eq!(deconv(&[2.0, 4.0, 6.0], &[2.0]), (vec![1.0, 2.0, 3.0], vec![0.0, 0.0, 0.0]));
        // leading zeros are ignored by the kernel (callers warn and strip)
        assert_eq!(deconv(&[0.0, 0.0, 3.0, 6.0, 9.0, 9.0], &[0.0, 1.0, 2.0, 3.0]), (vec![3.0, 0.0], vec![0.0, 0.0, 0.0, 9.0]));
    }
    #[test]
    fn residue_distinct_repeated_improper_and_zero() {
        let d = residue(&[1.0, 0.0], &[1.0, 3.0, 2.0]).unwrap();
        assert_eq!(d.p.len(), 2);
        assert!(cz(d.p[0], -2.0, 0.0) && cz(d.p[1], -1.0, 0.0));
        assert!(cz(d.r[0], 2.0, 0.0) && cz(d.r[1], -1.0, 0.0));
        assert!(d.k.is_empty() && d.clusters == 0 && d.reconstruction_error < 1e-12, "{}", d.reconstruction_error);
        assert_eq!(d.multiplicity, vec![1, 1]);

        let d = residue(&[1.0, 2.0, 3.0], &[1.0, 4.0, 5.0, 2.0]).unwrap();
        assert_eq!(d.multiplicity, vec![1, 2, 2]);
        assert!(cz(d.p[0], -2.0, 0.0) && cz(d.p[1], -1.0, 0.0) && d.p[1] == d.p[2]);
        assert!(cz(d.r[0], 3.0, 0.0) && cz(d.r[1], -2.0, 0.0) && cz(d.r[2], 2.0, 0.0));
        assert!(d.clusters == 1 && d.reconstruction_error < 1e-11, "{}", d.reconstruction_error);

        let d = residue(&[1.0], &[1.0, 0.0, 2.0, 0.0, 1.0]).unwrap();
        assert_eq!(d.multiplicity, vec![2, 2, 2, 2]);
        // A double complex pair is ill-conditioned: roots of a real polynomial are ~1e-9 away from ±i.
        assert!(d.p.iter().zip([1.0, 1.0, -1.0, -1.0]).all(|(p, im)| (p.re).abs() < 1e-6 && (p.im - im).abs() < 1e-6));
        assert!(cz(d.r[0], 0.0, -0.25) && cz(d.r[1], -0.25, 0.0) && cz(d.r[2], 0.0, 0.25) && cz(d.r[3], -0.25, 0.0));
        assert!(d.clusters == 2 && d.reconstruction_error < 1e-11, "{}", d.reconstruction_error);

        let d = residue(&[1.0], &[1.0, 0.0, 0.0]).unwrap();
        assert_eq!(d.multiplicity, vec![2, 2]);
        assert!(cz(d.p[0], 0.0, 0.0) && cz(d.p[1], 0.0, 0.0));
        assert!(cz(d.r[0], 0.0, 0.0) && cz(d.r[1], 1.0, 0.0));

        let d = residue(&[2.0, 3.0, 1.0], &[1.0, 1.0]).unwrap();
        assert!(d.k.len() == 2 && eqd(&d.k, &[2.0, 1.0]) && d.p.len() == 1 && cz(d.p[0], -1.0, 0.0) && cz(d.r[0], 0.0, 0.0));

        let d = residue(&[0.0], &[1.0, 1.0]).unwrap();
        assert!(d.k.is_empty() && d.p.len() == 1 && cz(d.p[0], -1.0, 0.0) && cz(d.r[0], 0.0, 0.0));

        let d = residue(&[1.0, 2.0], &[2.0]).unwrap();
        assert!(d.p.is_empty() && d.r.is_empty() && eqd(&d.k, &[0.5, 1.0]));
    }

    #[test]
    fn residue_simple_poles_componentwise() {
        // Review of v0.4.60: 1/(s^24 + 1) has r_j = 1/(24 p_j^23) = −p_j/24; every residue must be
        // accurate relative to itself (the coefficient-space system lost small residues).
        let mut a = vec![0.0; 25];
        a[0] = 1.0;
        a[24] = 1.0;
        let res = residue(&[1.0], &a).unwrap();
        assert_eq!(res.clusters, 0);
        for (r, p) in res.r.iter().zip(res.p.iter()) {
            let want = -*p / 24.0;
            assert!((*r - want).norm() <= 1e-13 * want.norm(), "{r:?} vs {want:?}");
        }
        // Exact conjugate poles get exactly conjugate residues.
        for i in 0..res.p.len() {
            if res.p[i].im < 0.0 {
                let j = res.p.iter().position(|q| *q == res.p[i].conj()).unwrap();
                assert_eq!(res.r[i], res.r[j].conj());
            }
        }
        // Exact zero root of multiplicity 2 plus a simple pole:
        // = (−1/4)/s + (1/2)/s^2 + (1/4)/(s+2).
        let z = residue(&[1.0], &[1.0, 2.0, 0.0, 0.0]).unwrap();
        let get = |p: f64, k: usize| {
            z.p.iter().zip(z.r.iter()).filter(|(q, _)| q.re == p).nth(k).map(|(_, r)| *r).unwrap()
        };
        assert_eq!(get(-2.0, 0), C64::new(0.25, 0.0));
        assert_eq!(get(0.0, 0), C64::new(-0.25, 0.0));
        assert_eq!(get(0.0, 1), C64::new(0.5, 0.0));
    }
}
