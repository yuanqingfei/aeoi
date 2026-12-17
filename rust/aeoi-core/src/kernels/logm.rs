//! Matrix square root and matrix logarithm kernels (spec 10.83 / 10.84, v0.4.55).
//!
//! Both functions share `kernels::schur::complex_schur` (real Schur + rsf2csf, the same kernel as
//! linalg.decomp.eig / linalg.decomp.schur) and one triangular square-root recurrence (Björck–Hammarling):
//!   * sqrtm: X = U·R·Uᴴ with R the principal (right-half-plane, +i on the negative real axis) square root of
//!     the upper-triangular Schur factor T.
//!   * logm: Higham's inverse scaling and squaring (Alg. 11.9 in *Functions of Matrices*): repeatedly take the
//!     principal square root of T until ‖T − I‖₁ ≤ θ₇, evaluate log(I + X) with the [m/m] Padé approximant
//!     written as an m-point Gauss–Legendre partial fraction (the construction of Higham's `logm_pade_pf`),
//!     then multiply by 2^s. The inverse residual ‖expm(L) − A‖₁/‖A‖₁ is computed with the shared real
//!     `linalg::expm_checked` through the 2n real block of a complex matrix.
//!
//! Branch choices (author's decision 2026-12-15): negative real eigenvalues use log = ln|λ| + iπ and
//! √λ = +i√|λ| (MATLAB's upper side; scipy.linalg agrees). Zero eigenvalues (within n·eps·max|λ|) are
//! singular: logm has no finite value there (`Singular`); sqrtm returns a root when the zero block is
//! semisimple and reports `NoSquareRoot` when the recurrence meets a nonzero numerator over 0.
use crate::kernels::nalg;
use crate::kernels::schur::complex_schur;
use crate::linalg;
use crate::lti::C64;
use nalgebra::DMatrix;

/// One step rounding unit used by the project's numeric thresholds.
const U: f64 = f64::EPSILON / 2.0;
/// Maximum number of inverse-scaling square roots (MATLAB's exitflag = 1 when this is reached).
pub const MAX_SQUARE_ROOTS: u32 = 100;
/// Al-Mohy–Higham / Higham Padé degree thresholds theta_m (1-based; only 3..7 can be reached for tau > 0).
const THETA: [f64; 7] = [0.0, 0.0, 1.61e-2, 5.38e-2, 1.13e-1, 1.86e-1, 2.6429608311114350e-1];
/// Gauss–Legendre nodes on [0, 1] and weights for m = 1..7 (hard-coded so the bits do not depend on a
/// quadrature routine; values are the double-precision nodes of the exact Gauss–Legendre rules).
const GL_NODES: [&[f64]; 7] = [
    &[5.00000000000000000e-01],
    &[2.11324865405187134e-01, 7.88675134594812866e-01],
    &[1.12701665379258298e-01, 5.00000000000000000e-01, 8.87298334620741702e-01],
    &[6.94318442029737137e-02, 3.30009478207571871e-01, 6.69990521792428129e-01, 9.30568155797026231e-01],
    &[4.69100770306680181e-02, 2.30765344947158446e-01, 5.00000000000000000e-01, 7.69234655052841498e-01, 9.53089922969331926e-01],
    &[3.37652428984239750e-02, 1.69395306766867759e-01, 3.80690406958401506e-01, 6.19309593041598494e-01, 8.30604693233132241e-01, 9.66234757101576025e-01],
    &[2.54460438286207569e-02, 1.29234407200302770e-01, 2.97077424311301408e-01, 5.00000000000000000e-01, 7.02922575688698537e-01, 8.70765592799697230e-01, 9.74553956171379188e-01],
];
const GL_WEIGHTS: [&[f64]; 7] = [
    &[1.00000000000000000e+00],
    &[5.00000000000000000e-01, 5.00000000000000000e-01],
    &[2.77777777777777846e-01, 4.44444444444444420e-01, 2.77777777777777846e-01],
    &[1.73927422568726842e-01, 3.26072577431273103e-01, 3.26072577431273103e-01, 1.73927422568726842e-01],
    &[1.18463442528094709e-01, 2.39314335249683097e-01, 2.84444444444444500e-01, 2.39314335249683097e-01, 1.18463442528094709e-01],
    &[8.56622461895848730e-02, 1.80380786524069470e-01, 2.33956967286345685e-01, 2.33956967286345685e-01, 1.80380786524069470e-01, 8.56622461895848730e-02],
    &[6.47424830844353233e-02, 1.39852695744638295e-01, 1.90915025252559156e-01, 2.08979591836734480e-01, 1.90915025252559156e-01, 1.39852695744638295e-01, 6.47424830844353233e-02],
];

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MatfunError {
    /// The Schur / square-root iteration exceeded its budget or a linear solve failed.
    Convergence,
    /// A zero eigenvalue block is not semisimple (sqrtm([0 1; 0 0]) and similar).
    NoSquareRoot,
    /// A zero eigenvalue makes the logarithm unbounded.
    Singular,
}

pub struct SqrtmResult {
    /// Principal square root X (complex; the caller drops a negligible imaginary part to return f64).
    pub x: DMatrix<C64>,
    /// ‖A − X²‖₁ / ‖A‖₁ (0 when A = 0, mirroring the limiting ratio).
    pub residual: f64,
    /// True when A has an eigenvalue within n·eps·max|λ| of zero.
    pub singular: bool,
    /// Number of eigenvalues counted as zero (singular block).
    pub zero_eigenvalues: usize,
    /// Imaginary part is above 10·n·u·‖X‖₁, i.e. the result must be returned as c128.
    pub complex_result: bool,
}

pub struct LogmResult {
    /// Matrix logarithm L (complex; the caller drops a negligible imaginary part to return f64).
    pub l: DMatrix<C64>,
    /// ‖expm(L) − A‖₁ / ‖A‖₁ (the inverse residual; uses the shared expm kernel through a 2n real block).
    pub residual: f64,
    /// Number of inverse-scaling square roots taken (0 for A = I).
    pub iterations: u32,
    /// 0 = scaled and evaluated; 1 = MAX_SQUARE_ROOTS reached (MATLAB's exitflag).
    pub exitflag: u32,
    /// True when an eigenvalue is on the negative real axis (the returned log is not the principal one).
    pub non_principal: bool,
    /// Eigenvalues on the negative real axis (the branch-cut eigenvalues).
    pub negative_real_eigenvalues: Vec<C64>,
    /// Imaginary part is not negligible up to 10·n·u·‖L‖₁.
    pub complex_result: bool,
}

pub fn norm1_c(a: &DMatrix<C64>) -> f64 {
    (0..a.ncols()).map(|j| (0..a.nrows()).map(|i| a[(i, j)].norm()).sum::<f64>()).fold(0.0, f64::max)
}

fn imag_norm1(a: &DMatrix<C64>) -> f64 {
    (0..a.ncols()).map(|j| (0..a.nrows()).map(|i| a[(i, j)].im.abs()).sum::<f64>()).fold(0.0, f64::max)
}

/// Principal complex square root: Re ≥ 0 and, on the negative real axis, +i√|λ|.
fn csqrt_principal(z: C64) -> C64 {
    if z.im == 0.0 {
        if z.re >= 0.0 {
            return C64::new(z.re.sqrt(), 0.0);
        }
        return C64::new(0.0, (-z.re).sqrt());
    }
    let r = z.norm();
    if z.re >= 0.0 {
        let re = ((r + z.re) / 2.0).sqrt();
        let im = z.im / (2.0 * re);
        C64::new(re, im)
    } else {
        let im = ((r - z.re) / 2.0).sqrt().copysign(z.im);
        let re = z.im / (2.0 * im);
        C64::new(re, im)
    }
}

/// Principal square root R of the upper-triangular T (Björck–Hammarling recurrence). Diagonal entries
/// within n·eps·max|T_ii| of zero are treated as zero; a zero denominator with a non-negligible numerator
/// means the primary root does not exist.
fn sqrt_triu(t: &DMatrix<C64>) -> Result<DMatrix<C64>, MatfunError> {
    let n = t.nrows();
    let mut r = DMatrix::from_element(n, n, C64::new(0.0, 0.0));
    let max_diag = (0..n).map(|i| t[(i, i)].norm()).fold(0.0, f64::max);
    let zero_tol = n as f64 * f64::EPSILON * max_diag;
    let noise = 32.0 * n as f64 * f64::EPSILON * norm1_c(t).max(f64::MIN_POSITIVE);
    for j in 0..n {
        let mut d = t[(j, j)];
        if d.norm() <= zero_tol {
            d = C64::new(0.0, 0.0);
        }
        r[(j, j)] = if d.norm() == 0.0 { C64::new(0.0, 0.0) } else { csqrt_principal(d) };
        for i in (0..j).rev() {
            let mut sum = C64::new(0.0, 0.0);
            for k in i + 1..j {
                sum += r[(i, k)] * r[(k, j)];
            }
            let num = t[(i, j)] - sum;
            if num.norm() == 0.0 {
                r[(i, j)] = C64::new(0.0, 0.0);
                continue;
            }
            let den = r[(i, i)] + r[(j, j)];
            if den.norm() == 0.0 {
                if num.norm() <= noise {
                    r[(i, j)] = C64::new(0.0, 0.0);
                } else {
                    return Err(MatfunError::NoSquareRoot);
                }
            } else {
                r[(i, j)] = num / den;
            }
        }
    }
    Ok(r)
}

fn real_from_c(a: &DMatrix<C64>) -> DMatrix<f64> {
    DMatrix::from_fn(a.nrows(), a.ncols(), |i, j| a[(i, j)].re)
}

/// Shared expm of a complex matrix through the 2n×2n real block identity. Uses `linalg::expm_checked`,
/// the same kernel as linalg.func.expm (RI-1); a non-finite intermediate returns None.
fn expm_complex(l: &DMatrix<C64>) -> Option<DMatrix<C64>> {
    let n = l.nrows();
    if n == 0 {
        return Some(DMatrix::from_element(0, 0, C64::new(0.0, 0.0)));
    }
    let mut blk = DMatrix::zeros(2 * n, 2 * n);
    for i in 0..n {
        for j in 0..n {
            let z = l[(i, j)];
            blk[(i, j)] = z.re;
            blk[(i, n + j)] = -z.im;
            blk[(n + i, j)] = z.im;
            blk[(n + i, n + j)] = z.re;
        }
    }
    let (e, _) = linalg::expm_checked(&blk)?;
    let mut out = DMatrix::from_element(n, n, C64::new(0.0, 0.0));
    for i in 0..n {
        for j in 0..n {
            out[(i, j)] = C64::new(e[(i, j)], e[(n + i, j)]);
        }
    }
    Some(out)
}

/// Principal matrix square root (Schur method, Björck–Hammarling). Input real square A.
pub fn sqrtm(a: &DMatrix<f64>) -> Result<SqrtmResult, MatfunError> {
    let n = a.nrows();
    let cs = complex_schur(a).ok_or(MatfunError::Convergence)?;
    let max_diag = (0..n).map(|i| cs.t[(i, i)].norm()).fold(0.0, f64::max);
    let zero_tol = n as f64 * f64::EPSILON * max_diag;
    let zero_eigenvalues = (0..n).filter(|&i| cs.t[(i, i)].norm() <= zero_tol).count();
    let singular = zero_eigenvalues > 0;
    let r = sqrt_triu(&cs.t)?;
    let x = &cs.u * &r * cs.u.adjoint();
    let x2 = &x * &x;
    let na = linalg::norm1(a);
    let residual = if na == 0.0 {
        0.0
    } else {
        let mut d = DMatrix::from_element(n, n, C64::new(0.0, 0.0));
        for i in 0..n {
            for j in 0..n {
                d[(i, j)] = x2[(i, j)] - C64::new(a[(i, j)], 0.0);
            }
        }
        norm1_c(&d) / na
    };
    let nx = norm1_c(&x);
    let complex_result = if nx == 0.0 { false } else { imag_norm1(&x) > 10.0 * n as f64 * U * nx };
    Ok(SqrtmResult { x, residual, singular, zero_eigenvalues, complex_result })
}

fn pade_log_quadrature(a: &DMatrix<C64>, m: usize) -> Result<DMatrix<C64>, MatfunError> {
    let n = a.nrows();
    let id = DMatrix::<C64>::identity(n, n);
    let mut s = DMatrix::from_element(n, n, C64::new(0.0, 0.0));
    for (&node, &w) in GL_NODES[m - 1].iter().zip(GL_WEIGHTS[m - 1].iter()) {
        let mj = &id + a * C64::new(node, 0.0);
        let xj = nalg::csolve(&mj, a).ok_or(MatfunError::Convergence)?;
        s += xj * C64::new(w, 0.0);
    }
    Ok(s)
}

/// Matrix logarithm (Schur + inverse scaling and squaring with Padé partial fractions). Input real square A.
pub fn logm(a: &DMatrix<f64>) -> Result<LogmResult, MatfunError> {
    let n = a.nrows();
    let cs = complex_schur(a).ok_or(MatfunError::Convergence)?;
    let max_diag = (0..n).map(|i| cs.t[(i, i)].norm()).fold(0.0, f64::max);
    let tol = n as f64 * f64::EPSILON * max_diag;
    let diag = |i: usize| cs.t[(i, i)];
    if (0..n).any(|i| diag(i).norm() <= tol) {
        return Err(MatfunError::Singular);
    }
    // A is real: eigenvalues from 1×1 blocks of the real Schur form are exactly real, those of 2×2 blocks
    // come in exact conjugate pairs (cs.lam). An eigenvalue is on the negative real axis exactly when its
    // imaginary part is 0 (zero eigenvalues were rejected above) — no tolerance, so a real matrix whose
    // eigenvalues are a conjugate pair near the axis keeps its real principal logarithm (as MATLAB).
    let negative_real_eigenvalues: Vec<C64> = cs.lam.iter().copied().filter(|z| z.im == 0.0 && z.re < 0.0).collect();
    let non_principal = !negative_real_eigenvalues.is_empty();
    let id = DMatrix::<C64>::identity(n, n);
    let mut t = cs.t.clone();
    let mut k = 0u32;
    let mut p = 0u32;
    let mut m = 7usize;
    let mut converged = false;
    while k < MAX_SQUARE_ROOTS {
        let tau = norm1_c(&(&t - &id));
        if tau <= THETA[6] {
            p += 1;
            let j1 = THETA.iter().position(|&th| tau <= th).unwrap_or(6) + 1;
            let j2 = THETA.iter().position(|&th| tau / 2.0 <= th).unwrap_or(6) + 1;
            if (j1 as i32 - j2 as i32) <= 1 || p == 2 {
                m = j1;
                converged = true;
                break;
            }
        }
        k += 1;
        t = sqrt_triu(&t)?;
    }
    let exitflag = if converged { 0 } else { 1 };
    let a_s = &t - &id;
    let s = if m > 1 { pade_log_quadrature(&a_s, m)? } else { DMatrix::from_element(n, n, C64::new(0.0, 0.0)) };
    let f = s * C64::new(2f64.powi(k as i32), 0.0);
    let l = &cs.u * &f * cs.u.adjoint();
    let na = linalg::norm1(a);
    let residual = if na == 0.0 {
        f64::INFINITY
    } else {
        match expm_complex(&l) {
            Some(e) => {
                let mut d = DMatrix::from_element(n, n, C64::new(0.0, 0.0));
                for i in 0..n {
                    for j in 0..n {
                        d[(i, j)] = e[(i, j)] - C64::new(a[(i, j)], 0.0);
                    }
                }
                norm1_c(&d) / na
            }
            None => f64::INFINITY,
        }
    };
    let nl = norm1_c(&l);
    // A is real: its principal logarithm is real exactly when no eigenvalue lies on the negative real
    // axis (Higham, Functions of Matrices, Thm 1.31; MATLAB returns real then). Any imaginary part of
    // L is then rounding from the complex Schur form, whose size is ~u·‖A‖·κ, not ~u·‖L‖: for A near I
    // (‖L‖ ≪ ‖A‖, e.g. A_d = e^{A·Ts} with small Ts) the old test `‖Im L‖ > 10·n·u·‖L‖` returned a
    // complex L and made d2c report no real continuous equivalent (v0.4.68).
    let _ = nl;
    let complex_result = non_principal;
    Ok(LogmResult { l, residual, iterations: k, exitflag, non_principal, negative_real_eigenvalues, complex_result })
}

/// Real part of a complex matrix (helper for operators returning f64 results).
pub fn real_part(a: &DMatrix<C64>) -> DMatrix<f64> {
    real_from_c(a)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn logm_near_identity_complex_pair_is_real() {
        // A = e^{B·1e-4} with a complex pair: ‖L‖ ≈ 3e-4 ≪ ‖A‖ ≈ 1, so rounding in Im L exceeded the
        // old 10·n·u·‖L‖ test (v0.4.68). The principal logarithm of a real matrix without negative
        // real eigenvalues is real.
        let b = DMatrix::from_row_slice(3, 3, &[-2.3, 1.9, 0.0, -1.9, -2.3, 0.0, 0.0, 1.0, -0.5]) * 1e-4;
        let a = crate::linalg::expm(&b).0;
        let r = logm(&a).unwrap();
        assert!(!r.complex_result && !r.non_principal);
        let l = real_part(&r.l);
        assert!((&l - &b).norm() <= 1e-11 * b.norm(), "{}", (&l - &b).norm() / b.norm());
    }

    #[test]
    fn sqrt_rotation_and_negative() {
        let a = DMatrix::from_row_slice(2, 2, &[0.0, -1.0, 1.0, 0.0]);
        let r = sqrtm(&a).unwrap();
        assert!(!r.complex_result);
        let x = real_from_c(&r.x);
        let want = DMatrix::from_row_slice(2, 2, &[0.7071067811865476, -0.7071067811865476, 0.7071067811865476, 0.7071067811865476]);
        assert!((x - want).norm() < 1e-15);
        let a = DMatrix::from_row_slice(2, 2, &[-4.0, 0.0, 0.0, 9.0]);
        let r = sqrtm(&a).unwrap();
        assert!(r.complex_result);
        assert!((r.x[(0, 0)] - C64::new(0.0, 2.0)).norm() < 1e-15);
        assert!((r.x[(1, 1)] - C64::new(3.0, 0.0)).norm() < 1e-15);
    }

    #[test]
    fn sqrt_jordan_and_no_root() {
        let a = DMatrix::from_row_slice(2, 2, &[-1.0, 1.0, 0.0, -1.0]);
        let r = sqrtm(&a).unwrap();
        assert!(r.complex_result);
        assert!((r.x[(0, 0)] - C64::new(0.0, 1.0)).norm() < 1e-15);
        assert!((r.x[(0, 1)] - C64::new(0.0, -0.5)).norm() < 1e-15);
        let a = DMatrix::from_row_slice(2, 2, &[0.0, 1.0, 0.0, 0.0]);
        assert_eq!(sqrtm(&a).err(), Some(MatfunError::NoSquareRoot));
    }

    #[test]
    fn log_basic_and_negative() {
        let a = DMatrix::from_row_slice(2, 2, &[4.0, 1.0, 0.0, 9.0]);
        let r = logm(&a).unwrap();
        assert!(!r.complex_result);
        let l = real_from_c(&r.l);
        let want = DMatrix::from_row_slice(
            2,
            2,
            &[4.0f64.ln(), (9.0f64.ln() - 4.0f64.ln()) / 5.0, 0.0, 9.0f64.ln()],
        );
        assert!((l - want).norm() < 1e-14);
        assert!(r.residual < 1e-13);
        let a = DMatrix::from_row_slice(2, 2, &[-1.0, 1.0, 0.0, -1.0]);
        let r = logm(&a).unwrap();
        assert!(r.complex_result && r.non_principal);
        assert!((r.l[(0, 0)] - C64::new(0.0, std::f64::consts::PI)).norm() < 1e-14);
        assert!((r.l[(0, 1)] - C64::new(-1.0, 0.0)).norm() < 1e-14);
        let zero = DMatrix::from_row_slice(2, 2, &[0.0, 0.0, 0.0, 1.0]);
        assert_eq!(logm(&zero).err(), Some(MatfunError::Singular));
    }

    #[test]
    fn schur_scaling_extreme_magnitudes() {
        // v0.4.56: the Householder norms used to underflow for ‖A‖ ≈ 1e-200 (eig returned 2.5e-200 twice)
        for s in [1e-200, 1e-300, 1e-310, 1e200, 1e300] {
            let a = DMatrix::from_row_slice(2, 2, &[2.0 * s, 0.0, 1.0 * s, 3.0 * s]);
            let mut lam = crate::lti::eigenvalues(&a);
            lam.sort_by(|x, y| x.re.partial_cmp(&y.re).unwrap());
            assert!((lam[0].re - 2.0 * s).abs() <= 1e-15 * 2.0 * s + 1e-323, "{s}: {lam:?}");
            assert!((lam[1].re - 3.0 * s).abs() <= 1e-15 * 3.0 * s + 1e-323, "{s}: {lam:?}");
        }
        let a = DMatrix::from_row_slice(2, 2, &[2e-200, 1e-200, 1e-200, 3e-200]);
        let r = sqrtm(&a).unwrap();
        assert!(r.residual < 1e-14 && !r.complex_result);
    }

    #[test]
    fn near_negative_axis_pair_is_not_split() {
        // v0.4.56: LAPACK's Ahues–Tisseur test keeps −1 ± 1e-17i a complex pair, so the principal
        // square root and logarithm of this real matrix are real (as MATLAB).
        let a = DMatrix::from_row_slice(2, 2, &[-1.0, -1e-17, 1e-17, -1.0]);
        let lam = crate::lti::eigenvalues(&a);
        assert!(lam.iter().all(|z| z.im.abs() == 1e-17), "{lam:?}");
        let r = sqrtm(&a).unwrap();
        assert!(!r.complex_result);
        assert!((r.x[(0, 1)].re + 1.0).abs() < 1e-15 && (r.x[(1, 0)].re - 1.0).abs() < 1e-15);
        let l = logm(&a).unwrap();
        assert!(!l.non_principal && !l.complex_result);
        assert!((l.l[(1, 0)].re - std::f64::consts::PI).abs() < 1e-14);
    }
}
