//! Time-response kernel: exact hold discretisation of ẋ = Ax + Bu by one augmented matrix exponential
//! (Van Loan), zero-order and first-order (triangle) hold, and the discrete recursion with interpolated
//! input. Shared by step, impulse, lsim and c2d (spec 11.5 RI-1).
use crate::error::OpError;
use crate::linalg::expm;
use nalgebra::{DMatrix, DVector};

/// expm of [[A h, B h, 0], [0, 0, I], [0, 0, 0]] (the last block row/column only for foh). Returns
/// (Φ = e^{Ah}, F1 = ∫₀ʰ e^{As} ds B, F2 (foh: (1/h)∫₀ʰ e^{As}(h − s) ds B; zoh: None), squarings).
pub fn hold(a: &DMatrix<f64>, b: &DMatrix<f64>, h: f64, foh: bool) -> (DMatrix<f64>, DMatrix<f64>, Option<DMatrix<f64>>, u32) {
    let (nx, nu) = (a.nrows(), b.ncols());
    let size = nx + if foh { 2 * nu } else { nu };
    let mut m = DMatrix::zeros(size, size);
    let ah = a * h;
    let bh = b * h;
    // The top block row of the exponential is linear in the B block, so B·h may be divided by an
    // exact power of two σ and F1, F2 multiplied back by σ. Without this, ‖B·h‖ ≫ max(‖A·h‖, 1) makes
    // expm square many times and A's contribution is lost: A = −1e-100, h = 1e99 gave Φ = I exactly
    // (v0.4.68). σ = 1 (bit-identical results) whenever ‖B·h‖₁ ≤ max(‖A·h‖₁, 1).
    let nrm1 = |x: &DMatrix<f64>| (0..x.ncols()).map(|j| x.column(j).iter().map(|v| v.abs()).sum::<f64>()).fold(0.0, f64::max);
    let (na, nb) = (nrm1(&ah), nrm1(&bh));
    let target = na.max(1.0);
    let mut sigma_exp: i32 = 0;
    if nb.is_finite() && nb > target {
        let r = nb / target;
        sigma_exp = ((r.to_bits() >> 52) & 0x7ff) as i32 - 1022; // 2^sigma_exp ≥ r
        sigma_exp = sigma_exp.clamp(0, 1000);
    }
    let sigma = f64::from_bits(((sigma_exp + 1023) as u64) << 52);
    m.view_mut((0, 0), (nx, nx)).copy_from(&ah);
    if sigma_exp == 0 {
        m.view_mut((0, nx), (nx, nu)).copy_from(&bh);
    } else {
        m.view_mut((0, nx), (nx, nu)).copy_from(&(bh / sigma));
    }
    if foh {
        m.view_mut((nx, nx + nu), (nu, nu)).copy_from(&DMatrix::identity(nu, nu));
    }
    let (e, sq) = expm(&m);
    let phi = e.view((0, 0), (nx, nx)).into_owned();
    let mut f1 = e.view((0, nx), (nx, nu)).into_owned();
    let mut f2 = if foh { Some(e.view((0, nx + nu), (nx, nu)).into_owned()) } else { None };
    if sigma_exp != 0 {
        f1 *= sigma;
        if let Some(f) = f2.as_mut() {
            *f *= sigma;
        }
    }
    (phi, f1, f2, sq)
}

/// (Φ, Γ0, Γ1, squarings) with x_{k+1} = Φ x_k + Γ0 u_k + Γ1 u_{k+1}; Γ1 = 0 for zoh.
pub fn hold_gammas(a: &DMatrix<f64>, b: &DMatrix<f64>, h: f64, foh: bool) -> (DMatrix<f64>, DMatrix<f64>, DMatrix<f64>, u32) {
    let (phi, f1, f2, sq) = hold(a, b, h, foh);
    match f2 {
        Some(f2) => (phi, &f1 - &f2, f2, sq),
        None => {
            let (nx, nu) = (a.nrows(), b.ncols());
            (phi, f1, DMatrix::zeros(nx, nu), sq)
        }
    }
}

/// y_k = C x_k + D u_k, x_{k+1} = Φ x_k + Γ0 u_k (+ Γ1 u_{k+1} when `foh`), u is nu × nt. Returns y
/// (row-major ny × nt) and the first `keep` states. `check` every 20000 steps.
#[allow(clippy::too_many_arguments)]
pub fn propagate(phi: &DMatrix<f64>, g0: &DMatrix<f64>, g1: &DMatrix<f64>, c: &DMatrix<f64>, d: &DMatrix<f64>, u: &DMatrix<f64>, x0: &DVector<f64>, foh: bool, keep: usize, check: &dyn Fn() -> Result<(), OpError>) -> Result<(Vec<f64>, Vec<DVector<f64>>), OpError> {
    let ny = c.nrows();
    let nt = u.ncols();
    let mut y = vec![0.0f64; ny * nt];
    let mut xs: Vec<DVector<f64>> = Vec::with_capacity(keep);
    let mut x = x0.clone();
    for k in 0..nt {
        let uk = u.column(k);
        let yk = c * &x + d * uk;
        for r in 0..ny {
            y[r * nt + k] = yk[r];
        }
        if k < keep {
            xs.push(x.clone());
        }
        if k + 1 < nt {
            let mut xn = phi * &x + g0 * uk;
            if foh {
                xn += g1 * u.column(k + 1);
            }
            x = xn;
        }
        if k % 20000 == 0 {
            check()?;
        }
    }
    Ok((y, xs))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn hold_b_dominated_scaling() {
        // A = −1e-100, B = 1, h = 1e99: Φ = e^{−0.1}, F1 = (1 − e^{−0.1})·1e100. Before v0.4.68 the
        // B block forced ~330 squarings and Φ came out as exactly 1.
        let a = DMatrix::from_element(1, 1, -1e-100);
        let b = DMatrix::from_element(1, 1, 1.0);
        let (phi, f1, f2, _) = hold(&a, &b, 1e99, true);
        let e = (-0.1f64).exp();
        assert!((phi[(0, 0)] - e).abs() < 1e-15, "{}", phi[(0, 0)]);
        assert!((f1[(0, 0)] / 1e100 - (1.0 - e)).abs() < 1e-14 * (1.0 - e), "{}", f1[(0, 0)]);
        // foh: F2 = (1/h)∫₀ʰ e^{as}(h − s) ds·b = (e^{ah} − 1 − ah) / (h·a²) with a = −1e-100.
        let want_f2 = (e - 1.0 + 0.1) / (1e99 * 1e-200);
        let got = f2.unwrap()[(0, 0)];
        assert!((got - want_f2).abs() < 1e-13 * want_f2.abs(), "{got} vs {want_f2}");
        // Ordinary inputs are untouched (σ = 1): bit-identical to the unscaled construction.
        let a = DMatrix::from_row_slice(2, 2, &[-1.0, 2.0, 0.0, -3.0]);
        let b = DMatrix::from_row_slice(2, 1, &[0.0, 1.0]);
        let (p1, g1, _, _) = hold(&a, &b, 0.1, false);
        let mut m = DMatrix::zeros(3, 3);
        m.view_mut((0, 0), (2, 2)).copy_from(&(&a * 0.1));
        m.view_mut((0, 2), (2, 1)).copy_from(&(&b * 0.1));
        let (e2, _) = expm(&m);
        assert_eq!(p1, e2.view((0, 0), (2, 2)).into_owned());
        assert_eq!(g1, e2.view((0, 2), (2, 1)).into_owned());
    }
}
