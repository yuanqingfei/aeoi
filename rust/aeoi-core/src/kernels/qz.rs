//! Generalized Schur (QZ) decomposition and generalized eigenpairs (spec 10.85, v0.4.57).
//!
//! Real pencils (A, B) are reduced by the classic EISPACK QZ routines (Moler & Stewart 1973):
//! `qzhes` reduces B to upper triangular and A to upper Hessenberg; `qzit` iterates (single / double
//! shifts, 30n budget) to make A quasi-upper-triangular while keeping B triangular; `qzval` standardises
//! the remaining 2×2 blocks and produces the (alpha, beta) pairs; `qzvec` computes the right
//! eigenvectors and transforms them back with Z. EISPACK is public domain (netlib); this is a direct
//! Rust translation with 1-based internal storage so the index conventions stay auditable.
//!
//! A and B are scaled separately by exact even powers of two so that max|a_ij| and max|b_ij| lie in
//! [1/2, 2]; the Householder norm sums and qzit's shift quantities then neither underflow nor
//! overflow, the eigenvectors are unchanged, and alpha and beta are scaled back separately.
//! Infinite eigenvalues (beta == 0, alpha != 0) and indeterminate ones (alpha == beta == 0) are
//! represented by the caller as Inf / NaN in `values` while `alpha` and `beta` stay finite.
use crate::lti::C64;
use nalgebra::DMatrix;

pub struct QzResult {
    /// alpha = alfr + i*alfi, in original units, in EISPACK order.
    pub alpha: Vec<C64>,
    /// Non-negative beta, in original units, in EISPACK order.
    pub beta: Vec<f64>,
    /// Right eigenvectors in original coordinates, normalized to 2-norm 1 with the largest-modulus
    /// component positive real; complex pairs are conjugate and adjacent.
    pub vectors: Vec<Vec<C64>>,
    /// Number of QZ sweeps performed (approximate; EISPACK's 30n budget is the convergence limit).
    pub sweeps: u64,
}

/// Reduce the pencil and compute alpha/beta (and, if `need_vectors`, right eigenvectors).
/// Returns None when the QZ iteration exhausts its 30n budget.
pub fn qz_geig(a0: &DMatrix<f64>, b0: &DMatrix<f64>, need_vectors: bool) -> Option<QzResult> {
    let n = a0.nrows();
    if n == 0 {
        return Some(QzResult { alpha: vec![], beta: vec![], vectors: vec![], sweeps: 0 });
    }
    if b0.nrows() != n || b0.ncols() != n || a0.ncols() != n {
        return None;
    }
    // A and B are scaled separately by exact even powers of two that bring max|a_ij| and max|b_ij|
    // into [1/2, 2] (LAPACK dggev / dhgeqz scale A and B separately too). EISPACK's qzit forms shift
    // quantities quadratic in a/b, so a pencil with ‖A‖/‖B‖ ≳ 1e154 overflowed and one with
    // ‖A‖/‖B‖ ≲ 1e-190 lost its eigenvectors to underflow (review of v0.4.57). Scaling by 2^-ka and
    // 2^-kb is exact; λ' = λ·2^(kb−ka), and alpha, beta are scaled back separately afterwards.
    let pow2 = |p: i32| f64::from_bits(((p + 1023) as u64) << 52);
    let even_exp = |m: &DMatrix<f64>| -> i32 {
        let mx = m.iter().fold(0.0f64, |acc, x| acc.max(x.abs()));
        if !(mx.is_finite() && mx > 0.0) {
            return 0;
        }
        // The exponent comes from the bit pattern (same convention as lti::schur_robust, v0.4.56).
        let e = binary_exponent(mx);
        let k = if e % 2 == 0 { e } else { e - 1 };
        k.clamp(-1020, 1020)
    };
    let (ka, kb) = (even_exp(a0), even_exp(b0));
    let (sa, sb) = (pow2(-ka), pow2(-kb));
    let nm = n + 1;
    let mut a = vec![0.0f64; nm * nm];
    let mut b = vec![0.0f64; nm * nm];
    let mut z = vec![0.0f64; nm * nm];
    for i in 1..=n {
        for j in 1..=n {
            a[i * nm + j] = scale_pow2(a0[(i - 1, j - 1)], -ka, sa);
            b[i * nm + j] = scale_pow2(b0[(i - 1, j - 1)], -kb, sb);
        }
    }
    for i in 1..=n {
        z[i * nm + i] = 1.0;
    }
    qzhes(&mut a, &mut b, &mut z, n, nm);
    let (epsb, sweeps) = qzit(&mut a, &mut b, &mut z, n, nm)?;
    let mut alfr = vec![0.0f64; n + 1];
    let mut alfi = vec![0.0f64; n + 1];
    let mut beta = vec![0.0f64; n + 1];
    qzval(&mut a, &mut b, &mut alfr, &mut alfi, &mut beta, &mut z, n, nm, epsb);
    // LAPACK-style singular-B classification: the QZ iteration's deflation scale is epsb, and a
    // diagonal beta within n·epsb is an infinite (or indeterminate, if alpha is also zero) eigenvalue.
    // EISPACK leaves a 1×1 beta slightly above epsb in some exactly singular pencils; this restores
    // the MATLAB/LAPACK convention without touching ordinary finite eigenvalues.
    let beta_tol = n as f64 * epsb;
    for i in 1..=n {
        if beta[i] <= beta_tol {
            beta[i] = 0.0;
        }
    }
    if need_vectors {
        qzvec(&a, &mut b, &mut z, &alfr, &alfi, &beta, n, nm, epsb);
    }
    let mut alpha = Vec::with_capacity(n);
    let mut betas = Vec::with_capacity(n);
    let mut i = 1usize;
    while i <= n {
        if alfi[i] == 0.0 || i == n {
            alpha.push(C64::new(scale_pow2(alfr[i], ka, pow2(ka)), scale_pow2(alfi[i], ka, pow2(ka))));
            betas.push(scale_pow2(beta[i], kb, pow2(kb)));
            i += 1;
        } else {
            // qzval gives the two members of a complex pair different betas, so alpha/beta of the
            // pair were conjugate only up to rounding and the GG-3 ordering (positive imaginary part
            // first) failed for most pairs. The pair now shares the beta of its positive-imaginary
            // member and the other alpha is its exact conjugate (as LAPACK dhgeqz returns them).
            let p = if alfi[i] > 0.0 { i } else { i + 1 };
            let a = C64::new(scale_pow2(alfr[p], ka, pow2(ka)), scale_pow2(alfi[p], ka, pow2(ka)));
            let bt = scale_pow2(beta[p], kb, pow2(kb));
            alpha.push(a);
            alpha.push(a.conj());
            betas.push(bt);
            betas.push(bt);
            i += 2;
        }
    }
    let mut vectors = Vec::with_capacity(n);
    if need_vectors {
        let mut i = 1usize;
        while i <= n {
            if alfi[i] == 0.0{
                let mut v: Vec<C64> = (1..=n).map(|r| C64::new(z[r * nm + i], 0.0)).collect();
                normalise(&mut v);
                vectors.push(v);
                i += 1;
            } else {
                // EISPACK stores the eigenvector of the first (positive imaginary part) member of a
                // complex pair as real part in column i and imaginary part in column i+1.
                let mut v: Vec<C64> =
                    (1..=n).map(|r| C64::new(z[r * nm + i], z[r * nm + i + 1])).collect();
                normalise(&mut v);
                let w: Vec<C64> = v.iter().map(|c| c.conj()).collect();
                vectors.push(v);
                vectors.push(w);
                i += 2;
            }
        }
    }
    Some(QzResult { alpha, beta: betas, vectors, sweeps })
}

/// x·2^k for k ∈ [−2040, 2040]: `f` is 2^k when k is a normal exponent; otherwise the product is
/// formed in two exact power-of-two steps so neither factor under- or overflows.
fn scale_pow2(x: f64, k: i32, f: f64) -> f64 {
    if (-1022..=1023).contains(&k) && f != 0.0 && f.is_finite() {
        return x * f;
    }
    let h = k / 2;
    let p = |q: i32| f64::from_bits(((q + 1023) as u64) << 52);
    x * p(h) * p(k - h)
}

/// e with x ∈ [2^(e−1), 2^e) for finite x > 0 (subnormals included), read from the bits.
fn binary_exponent(x: f64) -> i32 {
    let bits = x.to_bits();
    let ex = ((bits >> 52) & 0x7ff) as i32;
    if ex == 0 {
        let m = bits & ((1u64 << 52) - 1);
        return 64 - m.leading_zeros() as i32 - 1074;
    }
    ex - 1022
}

fn normalise(v: &mut [C64]) {
    let nrm = v.iter().map(|z| z.norm_sqr()).sum::<f64>().sqrt();
    if nrm == 0.0 || !nrm.is_finite() {
        return;
    }
    let (mut idx, mut best) = (0usize, -1.0f64);
    for (i, z) in v.iter().enumerate() {
        let a = z.norm();
        if a > best {
            best = a;
            idx = i;
        }
    }
    if best == 0.0 {
        return;
    }
    let ph = v[idx].conj() / v[idx].norm();
    for z in v.iter_mut() {
        *z = *z * ph / nrm;
    }
    v[idx] = C64::new(v[idx].norm(), 0.0);
}

/// EISPACK qzhes: reduce B to upper triangular and A to upper Hessenberg (1-based internal storage).
fn qzhes(a: &mut [f64], b: &mut [f64], z: &mut [f64], n: usize, nm: usize) {
    if n <= 1 {
        return;
    }
    let nm1 = n - 1;
    for l in 1..=nm1 {
        let l1 = l + 1;
        let mut s = 0.0;
        for i in l1..=n {
            s += b[i * nm + l].abs();
        }
        if s == 0.0 {
            continue;
        }
        s += b[l * nm + l].abs();
        let mut r = 0.0;
        for i in l..=n {
            b[i * nm + l] /= s;
            r += b[i * nm + l] * b[i * nm + l];
        }
        r = r.sqrt().copysign(b[l * nm + l]);
        b[l * nm + l] += r;
        let rho = r * b[l * nm + l];
        for j in l1..=n {
            let mut t = 0.0;
            for i in l..=n {
                t += b[i * nm + l] * b[i * nm + j];
            }
            t = -t / rho;
            for i in l..=n {
                b[i * nm + j] += t * b[i * nm + l];
            }
        }
        for j in 1..=n {
            let mut t = 0.0;
            for i in l..=n {
                t += b[i * nm + l] * a[i * nm + j];
            }
            t = -t / rho;
            for i in l..=n {
                a[i * nm + j] += t * b[i * nm + l];
            }
        }
        b[l * nm + l] = -s * r;
        for i in l1..=n {
            b[i * nm + l] = 0.0;
        }
    }
    if n == 2 {
        return;
    }
    let nm2 = n - 2;
    for k in 1..=nm2 {
        let nk1 = nm1 - k;
        for lb in 1..=nk1 {
            let l = n - lb;
            let l1 = l + 1;
            let mut s = a[l * nm + k].abs() + a[l1 * nm + k].abs();
            if s == 0.0 {
                continue;
            }
            let u1 = a[l * nm + k] / s;
            let u2 = a[l1 * nm + k] / s;
            let r = (u1 * u1 + u2 * u2).sqrt().copysign(u1);
            let v1 = -(u1 + r) / r;
            let v2 = -u2 / r;
            let u2b = v2 / v1;
            for j in k..=n {
                let t = a[l * nm + j] + u2b * a[l1 * nm + j];
                a[l * nm + j] += t * v1;
                a[l1 * nm + j] += t * v2;
            }
            a[l1 * nm + k] = 0.0;
            for j in l..=n {
                let t = b[l * nm + j] + u2b * b[l1 * nm + j];
                b[l * nm + j] += t * v1;
                b[l1 * nm + j] += t * v2;
            }
            s = b[l1 * nm + l1].abs() + b[l1 * nm + l].abs();
            if s == 0.0 {
                continue;
            }
            let u1 = b[l1 * nm + l1] / s;
            let u2 = b[l1 * nm + l] / s;
            let r = (u1 * u1 + u2 * u2).sqrt().copysign(u1);
            let v1 = -(u1 + r) / r;
            let v2 = -u2 / r;
            let u2b = v2 / v1;
            for i in 1..=l1 {
                let t = b[i * nm + l1] + u2b * b[i * nm + l];
                b[i * nm + l1] += t * v1;
                b[i * nm + l] += t * v2;
            }
            b[l1 * nm + l] = 0.0;
            for i in 1..=n {
                let t = a[i * nm + l1] + u2b * a[i * nm + l];
                a[i * nm + l1] += t * v1;
                a[i * nm + l] += t * v2;
            }
            for i in 1..=n {
                let t = z[i * nm + l1] + u2b * z[i * nm + l];
                z[i * nm + l1] += t * v1;
                z[i * nm + l] += t * v2;
            }
        }
    }
}

/// EISPACK qzit: reduce the Hessenberg-triangular pencil to quasi-triangular form.
/// Returns (epsb, number of QZ sweeps) or None on failure to converge in 30n iterations.
// EISPACK's goto structure is a state machine here; some initial values are never read.
#[allow(unused_assignments)]
fn qzit(a: &mut [f64], b: &mut [f64], z: &mut [f64], n: usize, nm: usize) -> Option<(f64, u64)> {
    let mut anorm = 0.0f64;
    let mut bnorm = 0.0f64;
    for i in 1..=n {
        let mut ani = if i != 1 { a[i * nm + i - 1].abs() } else { 0.0 };
        let mut bni = 0.0;
        for j in i..=n {
            ani += a[i * nm + j].abs();
            bni += b[i * nm + j].abs();
        }
        if ani > anorm {
            anorm = ani;
        }
        if bni > bnorm {
            bnorm = bni;
        }
    }
    if anorm == 0.0 {
        anorm = 1.0;
    }
    if bnorm == 0.0 {
        bnorm = 1.0;
    }
    let ep = f64::EPSILON;
    let epsa = ep * anorm;
    let epsb = ep * bnorm;
    let mut en = n;
    let mut itn: i64 = 30 * n as i64;
    let mut sweeps = 0u64;
    let mut state = 60u32;
    let mut ierr = false;
    let mut its: i64 = 0;
    let mut na = 0usize;
    let mut enm2 = 0usize;
    let mut ish = 2i32;
    let mut l = 1usize;
    let mut lm1 = 0usize;
    let mut ld = 1usize;
    let mut l1 = 2usize;
    let mut a1 = 0.0f64;
    let mut a2 = 0.0f64;
    let mut a3 = 0.0f64;
    let mut sh = 0.0f64;
    let mut a11 = 0.0f64;
    let mut a21 = 0.0f64;
    let mut a33 = 0.0f64;
    let mut a34 = 0.0f64;
    let mut a43 = 0.0f64;
    let mut a44 = 0.0f64;
    let mut b22 = 0.0f64;
    let mut b33 = 0.0f64;
    let mut b44 = 0.0f64;
    let mut b34 = 0.0f64;
    let mut a12 = 0.0f64;
    let mut a22 = 0.0f64;
    let mut b12 = 0.0f64;
    loop {
        match state {
            60 => {
                if en <= 2 {
                    state = 1001;
                } else {
                    its = 0;
                    na = en - 1;
                    enm2 = na - 1;
                    state = 70;
                }
            }
            70 => {
                ish = 2;
                state = 80;
            }
            80 => {
                let mut next = 95;
                for ll in 1..=en {
                    lm1 = en - ll;
                    l = lm1 + 1;
                    if l == 1 {
                        next = 95;
                        break;
                    }
                    if a[l * nm + lm1].abs() <= epsa {
                        next = 90;
                        break;
                    }
                }
                state = next;
            }
            90 => {
                a[l * nm + lm1] = 0.0;
                if l < na {
                    state = 95;
                } else {
                    en = lm1;
                    state = 60;
                }
            }
            95 => {
                ld = l;
                state = 100;
            }
            100 => {
                l1 = l + 1;
                let b11 = b[l * nm + l];
                if b11.abs() > epsb {
                    state = 120;
                } else {
                    b[l * nm + l] = 0.0;
                    let s = a[l * nm + l].abs() + a[l1 * nm + l].abs();
                    if s != 0.0 {
                        let u1 = a[l * nm + l] / s;
                        let u2 = a[l1 * nm + l] / s;
                        let r = (u1 * u1 + u2 * u2).sqrt().copysign(u1);
                        let v1 = -(u1 + r) / r;
                        let v2 = -u2 / r;
                        let u2b = v2 / v1;
                        for j in l..=n {
                            let t = a[l * nm + j] + u2b * a[l1 * nm + j];
                            a[l * nm + j] += t * v1;
                            a[l1 * nm + j] += t * v2;
                            let t = b[l * nm + j] + u2b * b[l1 * nm + j];
                            b[l * nm + j] += t * v1;
                            b[l1 * nm + j] += t * v2;
                        }
                    }
                    if l != 1 {
                        a[l * nm + lm1] = -a[l * nm + lm1];
                    }
                    lm1 = l;
                    l = l1;
                    state = 90;
                }
            }
            120 => {
                a11 = a[l * nm + l] / b[l * nm + l];
                a21 = a[l1 * nm + l] / b[l * nm + l];
                if ish == 1 {
                    state = 140;
                } else if itn == 0 {
                    ierr = true;
                    state = 1001;
                } else if its == 10 {
                    state = 155;
                } else {
                    b22 = b[l1 * nm + l1];
                    if b22.abs() < epsb {
                        b22 = epsb;
                    }
                    b33 = b[na * nm + na];
                    if b33.abs() < epsb {
                        b33 = epsb;
                    }
                    b44 = b[en * nm + en];
                    if b44.abs() < epsb {
                        b44 = epsb;
                    }
                    a33 = a[na * nm + na] / b33;
                    a34 = a[na * nm + en] / b44;
                    a43 = a[en * nm + na] / b33;
                    a44 = a[en * nm + en] / b44;
                    b34 = b[na * nm + en] / b44;
                    let t = 0.5 * (a43 * b34 - a33 - a44);
                    let r = t * t + a34 * a43 - a33 * a44;
                    if r < 0.0 {
                        state = 150;
                    } else {
                        ish = 1;
                        let r = r.sqrt();
                        sh = -t + r;
                        let s = -t - r;
                        if (s - a44).abs() < (sh - a44).abs() {
                            sh = s;
                        }
                        state = 130;
                    }
                }
            }
            130 => {
                let mut next = 140;
                let mut ll = ld;
                while ll <= enm2 {
                    l = enm2 + ld - ll;
                    if l == ld {
                        next = 140;
                        break;
                    }
                    lm1 = l - 1;
                    l1 = l + 1;
                    let mut t = a[l * nm + l];
                    if b[l * nm + l].abs() > epsb {
                        t -= sh * b[l * nm + l];
                    }
                    if a[l * nm + lm1].abs() <= (t / a[l1 * nm + l]).abs() * epsa {
                        next = 100;
                        break;
                    }
                    ll += 1;
                }
                state = next;
            }
            140 => {
                a1 = a11 - sh;
                a2 = a21;
                if l != ld {
                    a[l * nm + lm1] = -a[l * nm + lm1];
                }
                state = 160;
            }
            150 => {
                a12 = a[l * nm + l1] / b22;
                a22 = a[l1 * nm + l1] / b22;
                b12 = b[l * nm + l1] / b22;
                a1 = ((a33 - a11) * (a44 - a11) - a34 * a43 + a43 * b34 * a11) / a21 + a12 - a11 * b12;
                a2 = (a22 - a11) - a21 * b12 - (a33 - a11) - (a44 - a11) + a43 * b34;
                a3 = a[(l1 + 1) * nm + l1] / b22;
                state = 160;
            }
            155 => {
                a1 = 0.0;
                a2 = 1.0;
                a3 = 1.1605;
                state = 160;
            }
            160 => {
                its += 1;
                itn -= 1;
                sweeps += 1;
                let mut k = l;
                while k <= na {
                    let notlas = k != na && ish == 2;
                    let k1 = k + 1;
                    let k2 = k + 2;
                    let km1 = if k > l { k - 1 } else { l };
                    let ll = en.min(k1 + ish as usize);
                    if notlas {
                        if k != l {
                            a1 = a[k * nm + km1];
                            a2 = a[k1 * nm + km1];
                            a3 = a[k2 * nm + km1];
                        }
                        let s = a1.abs() + a2.abs() + a3.abs();
                        if s == 0.0 {
                            k += 1;
                            continue;
                        }
                        let u1 = a1 / s;
                        let u2 = a2 / s;
                        let u3 = a3 / s;
                        let r = (u1 * u1 + u2 * u2 + u3 * u3).sqrt().copysign(u1);
                        let v1 = -(u1 + r) / r;
                        let v2 = -u2 / r;
                        let v3 = -u3 / r;
                        let u2b = v2 / v1;
                        let u3b = v3 / v1;
                        for j in km1..=n {
                            let t = a[k * nm + j] + u2b * a[k1 * nm + j] + u3b * a[k2 * nm + j];
                            a[k * nm + j] += t * v1;
                            a[k1 * nm + j] += t * v2;
                            a[k2 * nm + j] += t * v3;
                            let t = b[k * nm + j] + u2b * b[k1 * nm + j] + u3b * b[k2 * nm + j];
                            b[k * nm + j] += t * v1;
                            b[k1 * nm + j] += t * v2;
                            b[k2 * nm + j] += t * v3;
                        }
                        if k != l {
                            a[k1 * nm + km1] = 0.0;
                            a[k2 * nm + km1] = 0.0;
                        }
                        let s2 = b[k2 * nm + k2].abs() + b[k2 * nm + k1].abs() + b[k2 * nm + k].abs();
                        if s2 != 0.0 {
                            let u1 = b[k2 * nm + k2] / s2;
                            let u2 = b[k2 * nm + k1] / s2;
                            let u3 = b[k2 * nm + k] / s2;
                            let r = (u1 * u1 + u2 * u2 + u3 * u3).sqrt().copysign(u1);
                            let v1 = -(u1 + r) / r;
                            let v2 = -u2 / r;
                            let v3 = -u3 / r;
                            let u2b = v2 / v1;
                            let u3b = v3 / v1;
                            for i in 1..=ll {
                                let t = a[i * nm + k2] + u2b * a[i * nm + k1] + u3b * a[i * nm + k];
                                a[i * nm + k2] += t * v1;
                                a[i * nm + k1] += t * v2;
                                a[i * nm + k] += t * v3;
                                let t = b[i * nm + k2] + u2b * b[i * nm + k1] + u3b * b[i * nm + k];
                                b[i * nm + k2] += t * v1;
                                b[i * nm + k1] += t * v2;
                                b[i * nm + k] += t * v3;
                            }
                            b[k2 * nm + k] = 0.0;
                            b[k2 * nm + k1] = 0.0;
                            for i in 1..=n {
                                let t = z[i * nm + k2] + u2b * z[i * nm + k1] + u3b * z[i * nm + k];
                                z[i * nm + k2] += t * v1;
                                z[i * nm + k1] += t * v2;
                                z[i * nm + k] += t * v3;
                            }
                        }
                    } else {
                        if k != l {
                            a1 = a[k * nm + km1];
                            a2 = a[k1 * nm + km1];
                        }
                        let s = a1.abs() + a2.abs();
                        if s == 0.0 {
                            break;
                        }
                        let u1 = a1 / s;
                        let u2 = a2 / s;
                        let r = (u1 * u1 + u2 * u2).sqrt().copysign(u1);
                        let v1 = -(u1 + r) / r;
                        let v2 = -u2 / r;
                        let u2b = v2 / v1;
                        for j in km1..=n {
                            let t = a[k * nm + j] + u2b * a[k1 * nm + j];
                            a[k * nm + j] += t * v1;
                            a[k1 * nm + j] += t * v2;
                            let t = b[k * nm + j] + u2b * b[k1 * nm + j];
                            b[k * nm + j] += t * v1;
                            b[k1 * nm + j] += t * v2;
                        }
                        if k != l {
                            a[k1 * nm + km1] = 0.0;
                        }
                    }
                    let s = b[k1 * nm + k1].abs() + b[k1 * nm + k].abs();
                    if s != 0.0 {
                        let u1 = b[k1 * nm + k1] / s;
                        let u2 = b[k1 * nm + k].abs().copysign(b[k1 * nm + k]) / s;
                        let r = (u1 * u1 + u2 * u2).sqrt().copysign(u1);
                        let v1 = -(u1 + r) / r;
                        let v2 = -u2 / r;
                        let u2b = v2 / v1;
                        for i in 1..=ll {
                            let t = a[i * nm + k1] + u2b * a[i * nm + k];
                            a[i * nm + k1] += t * v1;
                            a[i * nm + k] += t * v2;
                            let t = b[i * nm + k1] + u2b * b[i * nm + k];
                            b[i * nm + k1] += t * v1;
                            b[i * nm + k] += t * v2;
                        }
                        b[k1 * nm + k] = 0.0;
                        for i in 1..=n {
                            let t = z[i * nm + k1] + u2b * z[i * nm + k];
                            z[i * nm + k1] += t * v1;
                            z[i * nm + k] += t * v2;
                        }
                    }
                    k += 1;
                }
                state = 70;
            }
            1000 => {
                ierr = true;
                state = 1001;
            }
            1001 => {
                if ierr {
                    return None;
                }
                return Some((epsb, sweeps));
            }
            _ => unreachable!(),
        }
    }
}

/// EISPACK qzval: standardise 2×2 blocks and compute (alpha, beta).
fn qzval(
    a: &mut [f64],
    b: &mut [f64],
    alfr: &mut [f64],
    alfi: &mut [f64],
    beta: &mut [f64],
    z: &mut [f64],
    n: usize,
    nm: usize,
    epsb: f64,
) {
    let mut isw = 1i32;
    for nn in 1..=n {
        let en = n + 1 - nn;
        let na = en - 1;
        if isw == 2 {
            isw = 3 - isw;
            continue;
        }
        let mut state: u32 = if en == 1 || a[en * nm + na] == 0.0 { 410 } else { 420 };
        let mut i = 1i32;
        let mut a1 = 0.0;
        let mut a1i = 0.0;
        let mut a2 = 0.0;
        let mut a2i = 0.0;
        let mut a11 = 0.0;
        let mut a12 = 0.0;
        let mut a21 = 0.0;
        let mut a22 = 0.0;
        let mut b11 = 0.0;
        let mut b12 = 0.0;
        let mut b22 = 0.0;
        let mut an = 0.0;
        let mut bn = 0.0;
        let mut e = 0.0;
        let mut ei = 0.0;
        let mut s = 0.0;
        let mut t = 0.0;
        let mut c = 0.0;
        let mut d = 0.0;
        let mut cz = 0.0;
        let mut szr = 0.0;
        let mut szi = 0.0;
        let mut cq = 0.0;
        let mut sqr = 0.0;
        let mut sqi = 0.0;
        let mut tr = 0.0;
        let mut ti = 0.0;
        let mut dr = 0.0;
        let mut di = 0.0;
        loop {
            match state {
                410 => {
                    alfr[en] = a[en * nm + en];
                    if b[en * nm + en] < 0.0 {
                        alfr[en] = -alfr[en];
                    }
                    beta[en] = b[en * nm + en].abs();
                    alfi[en] = 0.0;
                    state = 510;
                }
                420 => {
                    if b[na * nm + na].abs() <= epsb {
                        state = 455;
                    } else if b[en * nm + en].abs() > epsb {
                        state = 430;
                    } else {
                        a1 = a[en * nm + en];
                        a2 = a[en * nm + na];
                        bn = 0.0;
                        state = 435;
                    }
                }
                430 => {
                    an = a[na * nm + na].abs() + a[na * nm + en].abs() + a[en * nm + na].abs() + a[en * nm + en].abs();
                    bn = b[na * nm + na].abs() + b[na * nm + en].abs() + b[en * nm + en].abs();
                    a11 = a[na * nm + na] / an;
                    a12 = a[na * nm + en] / an;
                    a21 = a[en * nm + na] / an;
                    a22 = a[en * nm + en] / an;
                    b11 = b[na * nm + na] / bn;
                    b12 = b[na * nm + en] / bn;
                    b22 = b[en * nm + en] / bn;
                    e = a11 / b11;
                    ei = a22 / b22;
                    s = a21 / (b11 * b22);
                    t = (a22 - e * b22) / b22;
                    if e.abs() <= ei.abs() {
                        state = 431;
                    } else {
                        e = ei;
                        t = (a11 - e * b11) / b11;
                        state = 431;
                    }
                }
                431 => {
                    c = 0.5 * (t - s * b12);
                    d = c * c + s * (a12 - e * b12);
                    if d < 0.0 {
                        state = 480;
                    } else {
                        e += c + d.sqrt().copysign(c);
                        a11 -= e * b11;
                        a12 -= e * b12;
                        a22 -= e * b22;
                        if a11.abs() + a12.abs() < a21.abs() + a22.abs() {
                            a1 = a22;
                            a2 = a21;
                        } else {
                            a1 = a12;
                            a2 = a11;
                        }
                        state = 435;
                    }
                }
                435 => {
                    s = a1.abs() + a2.abs();
                    if s != 0.0 {
                        let u1 = a1 / s;
                        let u2 = a2 / s;
                        let r = (u1 * u1 + u2 * u2).sqrt().copysign(u1);
                        let v1 = -(u1 + r) / r;
                        let v2 = -u2 / r;
                        let u2b = v2 / v1;
                        for irow in 1..=en {
                            let t = a[irow * nm + en] + u2b * a[irow * nm + na];
                            a[irow * nm + en] += t * v1;
                            a[irow * nm + na] += t * v2;
                            let t = b[irow * nm + en] + u2b * b[irow * nm + na];
                            b[irow * nm + en] += t * v1;
                            b[irow * nm + na] += t * v2;
                        }
                        for irow in 1..=n {
                            let t = z[irow * nm + en] + u2b * z[irow * nm + na];
                            z[irow * nm + en] += t * v1;
                            z[irow * nm + na] += t * v2;
                        }
                    }
                    if bn == 0.0 {
                        state = 475;
                    } else if an < e.abs() * bn {
                        state = 455;
                    } else {
                        a1 = b[na * nm + na];
                        a2 = b[en * nm + na];
                        state = 460;
                    }
                }
                455 => {
                    a1 = a[na * nm + na];
                    a2 = a[en * nm + na];
                    state = 460;
                }
                460 => {
                    s = a1.abs() + a2.abs();
                    if s != 0.0 {
                        let u1 = a1 / s;
                        let u2 = a2 / s;
                        let r = (u1 * u1 + u2 * u2).sqrt().copysign(u1);
                        let v1 = -(u1 + r) / r;
                        let v2 = -u2 / r;
                        let u2b = v2 / v1;
                        for j in na..=n {
                            let t = a[na * nm + j] + u2b * a[en * nm + j];
                            a[na * nm + j] += t * v1;
                            a[en * nm + j] += t * v2;
                            let t = b[na * nm + j] + u2b * b[en * nm + j];
                            b[na * nm + j] += t * v1;
                            b[en * nm + j] += t * v2;
                        }
                    }
                    state = 475;
                }
                475 => {
                    a[en * nm + na] = 0.0;
                    b[en * nm + na] = 0.0;
                    alfr[na] = a[na * nm + na];
                    alfr[en] = a[en * nm + en];
                    if b[na * nm + na] < 0.0 {
                        alfr[na] = -alfr[na];
                    }
                    if b[en * nm + en] < 0.0 {
                        alfr[en] = -alfr[en];
                    }
                    beta[na] = b[na * nm + na].abs();
                    beta[en] = b[en * nm + en].abs();
                    alfi[en] = 0.0;
                    alfi[na] = 0.0;
                    state = 505;
                }
                480 => {
                    e += c;
                    ei = (-d).sqrt();
                    let a11r = a11 - e * b11;
                    let a11i = ei * b11;
                    let a12r = a12 - e * b12;
                    let a12i = ei * b12;
                    let a22r = a22 - e * b22;
                    let a22i = ei * b22;
                    if a11r.abs() + a11i.abs() + a12r.abs() + a12i.abs() < a21.abs() + a22r.abs() + a22i.abs() {
                        a1 = a22r;
                        a1i = a22i;
                        a2 = -a21;
                        a2i = 0.0;
                    } else {
                        a1 = a12r;
                        a1i = a12i;
                        a2 = -a11r;
                        a2i = -a11i;
                    }
                    state = 485;
                }
                485 => {
                    cz = (a1 * a1 + a1i * a1i).sqrt();
                    if cz == 0.0 {
                        szr = 1.0;
                        szi = 0.0;
                    } else {
                        szr = (a1 * a2 + a1i * a2i) / cz;
                        szi = (a1 * a2i - a1i * a2) / cz;
                        let r = (cz * cz + szr * szr + szi * szi).sqrt();
                        cz /= r;
                        szr /= r;
                        szi /= r;
                    }
                    state = 490;
                }
                490 => {
                    if an < (e.abs() + ei) * bn {
                        a1 = cz * a11 + szr * a12;
                        a1i = szi * a12;
                        a2 = cz * a21 + szr * a22;
                        a2i = szi * a22;
                    } else {
                        a1 = cz * b11 + szr * b12;
                        a1i = szi * b12;
                        a2 = szr * b22;
                        a2i = szi * b22;
                    }
                    state = 495;
                }
                495 => {
                    cq = (a1 * a1 + a1i * a1i).sqrt();
                    if cq == 0.0 {
                        sqr = 1.0;
                        sqi = 0.0;
                    } else {
                        sqr = (a1 * a2 + a1i * a2i) / cq;
                        sqi = (a1 * a2i - a1i * a2) / cq;
                        let r = (cq * cq + sqr * sqr + sqi * sqi).sqrt();
                        cq /= r;
                        sqr /= r;
                        sqi /= r;
                    }
                    state = 500;
                }
                500 => {
                    let ssr = sqr * szr + sqi * szi;
                    let ssi = sqr * szi - sqi * szr;
                    tr = cq * cz * a11 + cq * szr * a12 + sqr * cz * a21 + ssr * a22;
                    ti = cq * szi * a12 - sqi * cz * a21 + ssi * a22;
                    dr = cq * cz * b11 + cq * szr * b12 + ssr * b22;
                    di = cq * szi * b12 + ssi * b22;
                    i = 1;
                    state = 503;
                }
                502 => {
                    let ssr = sqr * szr + sqi * szi;
                    let ssi = sqr * szi - sqi * szr;
                    tr = ssr * a11 - sqr * cz * a12 - cq * szr * a21 + cq * cz * a22;
                    ti = -ssi * a11 - sqi * cz * a12 + cq * szi * a21;
                    dr = ssr * b11 - sqr * cz * b12 + cq * cz * b22;
                    di = -ssi * b11 - sqi * cz * b12;
                    i = 2;
                    state = 503;
                }
                503 => {
                    let t = ti * dr - tr * di;
                    let j = if t < 0.0 { en } else { na };
                    let r = (dr * dr + di * di).sqrt();
                    beta[j] = bn * r;
                    alfr[j] = an * (tr * dr + ti * di) / r;
                    alfi[j] = an * t / r;
                    state = if i == 1 { 502 } else { 505 };
                }
                505 => {
                    isw = 3 - isw;
                    break;
                }
                510 => break,
                _ => unreachable!(),
            }
        }
    }
}

/// EISPACK qzvec: right eigenvectors of the quasi-triangular pencil, transformed back with Z.
/// The output is left in `z`: for a real eigenvalue column i is real; for a complex pair the column
/// with the positive imaginary part holds real part and the next column holds imaginary part.
// EISPACK's goto structure is a state machine here; some initial values are never read.
#[allow(unused_assignments)]
fn qzvec(
    a: &[f64],
    b: &mut [f64],
    z: &mut [f64],
    alfr: &[f64],
    alfi: &[f64],
    beta: &[f64],
    n: usize,
    nm: usize,
    epsb: f64,
) {
    let mut isw = 1i32;
    for nn in 1..=n {
        let en = n + 1 - nn;
        let na = en - 1;
        if isw == 2 {
            isw = 3 - isw;
            continue;
        }
        if alfi[en] != 0.0 {
            // complex vector
            let mut state: u32 = 710;
            let mut mm = 0usize;
            let mut w = 0.0;
            let mut w1 = 0.0;
            let mut ra = 0.0;
            let mut sa = 0.0;
            let mut x = 0.0;
            let mut x1 = 0.0;
            let mut y = 0.0;
            let mut r = 0.0;
            let mut s = 0.0;
            let mut zz = 0.0;
            let mut z1 = 0.0;
            let mut tr = 0.0;
            let mut ti = 0.0;
            let mut dr = 0.0;
            let mut di = 0.0;
            let mut t1 = 0.0;
            let mut t2 = 0.0;
            let mut i = 0usize;
            let mut almr = 0.0;
            let mut almi = 0.0;
            let mut betm = 0.0;
            loop {
                match state {
                    710 => {
                        if na == 0 {
                            state = 795;
                            continue;
                        }
                        mm = na;
                        almr = alfr[mm];
                        almi = alfi[mm];
                        betm = beta[mm];
                        y = betm * a[en * nm + na];
                        b[na * nm + na] = -almi * b[en * nm + en] / y;
                        b[na * nm + en] = (almr * b[en * nm + en] - betm * a[en * nm + en]) / y;
                        b[en * nm + na] = 0.0;
                        b[en * nm + en] = 1.0;
                        if na <= 1 {
                            state = 795;
                        } else {
                            i = na - 1;
                            state = 705;
                        }
                    }
                    705 => {
                        // top of the i loop (Fortran do 790 ii = 1, enm2; i = na - ii)
                        if i == 0 {
                            // loop finished (i runs from na-1 down to 1)
                            state = 795;
                            continue;
                        }
                        w = betm * a[i * nm + i] - almr * b[i * nm + i];
                        w1 = -almi * b[i * nm + i];
                        ra = 0.0;
                        sa = 0.0;
                        for j in mm..=en {
                            x = betm * a[i * nm + j] - almr * b[i * nm + j];
                            x1 = -almi * b[i * nm + j];
                            ra += x * b[j * nm + na] - x1 * b[j * nm + en];
                            sa += x * b[j * nm + en] + x1 * b[j * nm + na];
                        }
                        if i == 1 || isw == 2 || betm * a[i * nm + i - 1] == 0.0 {
                            state = 770;
                        } else {
                            zz = w;
                            z1 = w1;
                            r = ra;
                            s = sa;
                            isw = 2;
                            state = 790;
                        }
                    }
                    770 => {
                        mm = i;
                        if isw == 2 {
                            state = 780;
                        } else {
                            tr = -ra;
                            ti = -sa;
                            state = 773;
                        }
                    }
                    773 => {
                        dr = w;
                        di = w1;
                        state = 775;
                    }
                    775 => {
                        if di.abs() > dr.abs() {
                            state = 777;
                        } else {
                            let rr = di / dr;
                            let d = dr + di * rr;
                            t1 = (tr + ti * rr) / d;
                            t2 = (ti - tr * rr) / d;
                            state = if isw == 1 { 787 } else { 782 };
                        }
                    }
                    777 => {
                        let rr = dr / di;
                        let d = dr * rr + di;
                        t1 = (tr * rr + ti) / d;
                        t2 = (ti * rr - tr) / d;
                        state = if isw == 1 { 787 } else { 782 };
                    }
                    780 => {
                        x = betm * a[i * nm + i + 1] - almr * b[i * nm + i + 1];
                        x1 = -almi * b[i * nm + i + 1];
                        y = betm * a[(i + 1) * nm + i];
                        tr = y * ra - w * r + w1 * s;
                        ti = y * sa - w * s - w1 * r;
                        dr = w * zz - w1 * z1 - x * y;
                        di = w * z1 + w1 * zz - x1 * y;
                        if dr == 0.0 && di == 0.0 {
                            dr = epsb;
                        }
                        state = 775;
                    }
                    782 => {
                        b[(i + 1) * nm + na] = t1;
                        b[(i + 1) * nm + en] = t2;
                        isw = 1;
                        if y.abs() > w.abs() + w1.abs() {
                            state = 785;
                        } else {
                            tr = -ra - x * b[(i + 1) * nm + na] + x1 * b[(i + 1) * nm + en];
                            ti = -sa - x * b[(i + 1) * nm + en] - x1 * b[(i + 1) * nm + na];
                            state = 773;
                        }
                    }
                    785 => {
                        t1 = (-r - zz * b[(i + 1) * nm + na] + z1 * b[(i + 1) * nm + en]) / y;
                        t2 = (-s - zz * b[(i + 1) * nm + en] - z1 * b[(i + 1) * nm + na]) / y;
                        state = 787;
                    }
                    787 => {
                        b[i * nm + na] = t1;
                        b[i * nm + en] = t2;
                        state = 790;
                    }
                    790 => {
                        i = i.saturating_sub(1);
                        state = 705;
                    }
                    795 => {
                        isw = 3 - isw;
                        break;
                    }
                    _ => unreachable!(),
                }
            }
            continue;
        }
        // real vector
        let mut m = en;
        b[en * nm + en] = 1.0;
        if na == 0 {
            continue;
        }
        let alfm = alfr[m];
        let betm = beta[m];
        let mut zz = 0.0;
        let mut s = 0.0;
        for ii in 1..=na {
            let i = en - ii;
            let w = betm * a[i * nm + i] - alfm * b[i * nm + i];
            let mut r = 0.0;
            for j in m..=en {
                r += (betm * a[i * nm + j] - alfm * b[i * nm + j]) * b[j * nm + en];
            }
            let mut state = if i == 1 || isw == 2 || betm * a[i * nm + i - 1] == 0.0 { 630 } else { 690 };
            if state == 690 {
                zz = w;
                s = r;
            }
            loop {
                match state {
                    630 => {
                        m = i;
                        if isw == 2 {
                            state = 640;
                        } else {
                            let t = if w == 0.0 { epsb } else { w };
                            b[i * nm + en] = -r / t;
                            state = 700;
                        }
                    }
                    640 => {
                        let x = betm * a[i * nm + i + 1] - alfm * b[i * nm + i + 1];
                        let y = betm * a[(i + 1) * nm + i];
                        let q = w * zz - x * y;
                        let t = (x * s - zz * r) / q;
                        b[i * nm + en] = t;
                        if x.abs() <= zz.abs() {
                            state = 650;
                        } else {
                            b[(i + 1) * nm + en] = (-r - w * t) / x;
                            state = 690;
                        }
                    }
                    650 => {
                        let x = betm * a[i * nm + i + 1] - alfm * b[i * nm + i + 1];
                        let y = betm * a[(i + 1) * nm + i];
                        b[(i + 1) * nm + en] = (-s - y * ((x * s - zz * r) / (w * zz - x * y))) / zz;
                        state = 690;
                    }
                    690 => {
                        isw = 3 - isw;
                        state = 700;
                    }
                    700 => break,
                    _ => unreachable!(),
                }
            }
        }
    }
    // transform to original coordinates
    for jj in 1..=n {
        let j = n + 1 - jj;
        for i in 1..=n {
            let mut zz = 0.0;
            for k in 1..=j {
                zz += z[i * nm + k] * b[k * nm + j];
            }
            z[i * nm + j] = zz;
        }
    }
    // normalize (largest modulus of each vector / complex pair is 1)
    let mut iswn = isw;
    for j in 1..=n {
        if iswn == 2 {
            let mut d = 0.0f64;
            for i in 1..=n {
                let mut r = z[i * nm + j - 1].abs() + z[i * nm + j].abs();
                if r != 0.0 {
                    let u1 = z[i * nm + j - 1] / r;
                    let u2 = z[i * nm + j] / r;
                    r *= (u1 * u1 + u2 * u2).sqrt();
                }
                if r > d {
                    d = r;
                }
            }
            if d != 0.0 {
                for i in 1..=n {
                    z[i * nm + j - 1] /= d;
                    z[i * nm + j] /= d;
                }
            }
            iswn = 3 - iswn;
        } else if alfi[j] != 0.0 {
            iswn = 3 - iswn;
        } else {
            let mut d = 0.0f64;
            for i in 1..=n {
                if z[i * nm + j].abs() > d {
                    d = z[i * nm + j].abs();
                }
            }
            if d != 0.0 {
                for i in 1..=n {
                    z[i * nm + j] /= d;
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use nalgebra::DMatrix;

    fn ratio(r: &QzResult, i: usize) -> C64 {
        if r.beta[i] == 0.0 {
            if r.alpha[i] == C64::new(0.0, 0.0) {
                C64::new(f64::NAN, 0.0)
            } else {
                C64::new(f64::INFINITY, 0.0)
            }
        } else {
            r.alpha[i] / r.beta[i]
        }
    }

    fn residual(a: &DMatrix<f64>, b: &DMatrix<f64>, lam: C64, v: &[C64]) -> f64 {
        let n = a.nrows();
        if !lam.re.is_finite() && !lam.im.is_finite() {
            // indeterminate: no vector is determined
            return 0.0;
        }
        let mut worst = 0.0f64;
        for i in 0..n {
            let mut av = C64::new(0.0, 0.0);
            let mut bv = C64::new(0.0, 0.0);
            for j in 0..n {
                av += C64::new(a[(i, j)], 0.0) * v[j];
                bv += C64::new(b[(i, j)], 0.0) * v[j];
            }
            let (r, want) = if lam.re.is_infinite() { (bv.norm(), 1.0) } else { ((av - lam * bv).norm(), av.norm().max(bv.norm()).max(1.0)) };
            worst = worst.max(r / want);
        }
        worst
    }

    #[test]
    fn rotation_and_singular() {
        let id = DMatrix::identity(2, 2);
        let rot = DMatrix::from_row_slice(2, 2, &[0.0, -1.0, 1.0, 0.0]);
        let r = qz_geig(&rot, &id, true).unwrap();
        let vals: Vec<C64> = (0..2).map(|i| ratio(&r, i)).collect();
        assert!(vals.iter().any(|z| (z - C64::new(0.0, 1.0)).norm() < 1e-12), "{vals:?}");
        assert!(vals.iter().any(|z| (z - C64::new(0.0, -1.0)).norm() < 1e-12), "{vals:?}");
        for i in 0..2 {
            assert!(residual(&rot, &id, vals[i], &r.vectors[i]) < 1e-10, "{i}");
        }
        let b = DMatrix::from_row_slice(2, 2, &[1.0, 0.0, 0.0, 0.0]);
        let r = qz_geig(&id, &b, true).unwrap();
        let vals: Vec<C64> = (0..2).map(|i| ratio(&r, i)).collect();
        assert!(vals.iter().any(|z| z.re == 1.0 && z.im == 0.0), "{vals:?}");
        assert!(vals.iter().any(|z| z.re.is_infinite()), "{vals:?}");
        let a = DMatrix::from_row_slice(2, 2, &[0.0, 1.0, 0.0, 2.0]);
        let b = DMatrix::from_row_slice(2, 2, &[0.0, 0.0, 0.0, 1.0]);
        let r = qz_geig(&a, &b, true).unwrap();
        let vals: Vec<C64> = (0..2).map(|i| ratio(&r, i)).collect();
        assert!(vals.iter().any(|z| z.re.is_nan()), "{vals:?}");
        assert!(vals.iter().any(|z| (z.re - 2.0).abs() < 1e-12 && z.im == 0.0), "{vals:?}");
    }

    #[test]
    fn random_residuals() {
        let a = DMatrix::from_row_slice(3, 3, &[1.0, 2.0, 3.0, 8.0, 1.0, 4.0, 3.0, 2.0, 3.0]);
        let b = DMatrix::from_row_slice(3, 3, &[5.0, 1.0, 1.0, 1.0, 5.0, 1.0, 1.0, 1.0, 5.0]);
        let r = qz_geig(&a, &b, true).unwrap();
        for i in 0..3 {
            let lam = ratio(&r, i);
            let v = &r.vectors[i];
            let res = residual(&a, &b, lam, v);
            assert!(res < 1e-9, "i={i} lam={lam:?} residual={res}");
        }
    }

    #[test]
    fn separate_scaling_and_exact_conjugate_pairs() {
        // Review of v0.4.57: ‖A‖/‖B‖ = 1e160 overflowed in qzit and ‖A‖/‖B‖ = 1e-200 lost the
        // eigenvectors; complex pairs were conjugate only up to rounding.
        let a1 = [1.0, 2.0, 0.0, 1.0, -3.0, 1.0, 1.0, 0.0, 0.0, 1.0, 2.0, -1.0, 1.0, 0.0, 1.0, 3.0];
        let b1 = [2.0, 1.0, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 1.0, 0.0, 3.0, 1.0, 0.0, 1.0, 0.0, 2.0];
        let base = qz_geig(&DMatrix::from_row_slice(4, 4, &a1), &DMatrix::from_row_slice(4, 4, &b1), true).unwrap();
        for (sa, sb) in [(1e80, 1e-80), (1e-200, 1.0), (1.0, 1e250), (1e300, 1e300)] {
            let a = DMatrix::from_row_slice(4, 4, &a1).map(|x| x * sa);
            let b = DMatrix::from_row_slice(4, 4, &b1).map(|x| x * sb);
            let r = qz_geig(&a, &b, true).unwrap();
            for i in 0..4 {
                let lam = ratio(&r, i);
                let want = ratio(&base, i) * (sa / sb);
                assert!((lam - want).norm() <= 1e-13 * want.norm(), "scale ({sa},{sb}) i={i}: {lam:?} vs {want:?}");
                assert!(r.vectors[i].iter().all(|z| z.re.is_finite() && z.im.is_finite()));
                let res = residual(&a, &b, lam, &r.vectors[i]);
                assert!(res < 1e-12, "scale ({sa},{sb}) i={i} residual={res}");
            }
            let mut i = 0;
            while i < 4 {
                if r.alpha[i].im != 0.0 {
                    assert!(r.alpha[i].im > 0.0 && r.alpha[i + 1] == r.alpha[i].conj() && r.beta[i + 1] == r.beta[i]);
                    i += 2;
                } else {
                    i += 1;
                }
            }
        }
    }
}
