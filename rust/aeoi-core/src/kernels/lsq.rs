//! Unconstrained nonlinear least squares by Levenberg–Marquardt (spec 10.61 LN-3).
//! Each damped step uses the shared thin SVD kernel (`svd_thin`, RI-1). The Jacobian is supplied by
//! the caller (lsqnonlin / lsqcurvefit: forward-mode automatic differentiation, same rule as fsolve FS-2).
//! Matrices are row-major m×n. This kernel does not handle bounds (trust-region-reflective is later).
use crate::error::OpError;
use crate::kernels::svd::svd_thin;

pub fn n2(v: &[f64]) -> f64 {
    v.iter().map(|x| x * x).sum::<f64>().sqrt()
}
pub fn ninf(v: &[f64]) -> f64 {
    v.iter().fold(0.0f64, |m, x| m.max(x.abs()))
}
pub fn half_sq(r: &[f64]) -> f64 {
    0.5 * r.iter().map(|v| v * v).sum::<f64>()
}
fn dot(a: &[f64], b: &[f64]) -> f64 {
    a.iter().zip(b).map(|(x, y)| x * y).sum()
}

/// J is m×n row-major; returns J δ.
pub fn j_times(j: &[f64], d: &[f64], m: usize, n: usize) -> Vec<f64> {
    (0..m).map(|r| (0..n).map(|c| j[r * n + c] * d[c]).sum()).collect()
}
/// J is m×n row-major; returns Jᵀ r.
pub fn jt_times(j: &[f64], r: &[f64], m: usize, n: usize) -> Vec<f64> {
    (0..n).map(|c| (0..m).map(|row| j[row * n + c] * r[row]).sum()).collect()
}
pub fn frobenius(j: &[f64]) -> f64 {
    n2(j)
}

/// Levenberg–Marquardt step from the thin SVD J = U Σ Vᵀ:
/// δ = − Σ_i [σ_i / (σ_i² + λ)] (u_iᵀ r) v_i.
pub fn lm_step(s: &[f64], u: &[Vec<f64>], v: &[Vec<f64>], r: &[f64], lambda: f64, n: usize) -> Vec<f64> {
    let mut d = vec![0.0; n];
    for (k, &sk) in s.iter().enumerate() {
        if sk == 0.0 {
            continue;
        }
        let coeff = -sk / (sk * sk + lambda) * dot(&u[k], r);
        for j in 0..n {
            d[j] += coeff * v[k][j];
        }
    }
    d
}

/// Predicted reduction of ½‖r‖² for the LM step: ½‖Jδ‖² + λ‖δ‖².
pub fn predicted_reduction(j: &[f64], d: &[f64], lambda: f64, m: usize, n: usize) -> f64 {
    let jd = j_times(j, d, m, n);
    0.5 * dot(&jd, &jd) + lambda * dot(d, d)
}

/// Stationarity residual of LN-5 / E-11b: η = ‖Jᵀr‖₂ / (‖J‖_F·‖r‖₂ + ‖r‖₂ + 1).
pub fn stationarity(j: &[f64], r: &[f64], m: usize, n: usize) -> f64 {
    let g = jt_times(j, r, m, n);
    let rn = n2(r);
    n2(&g) / (frobenius(j) * rn + rn + 1.0)
}

/// κ₂(J) = σ_max / σ_min over the positive singular values; `None` when the rank is 0.
pub fn cond2(s: &[f64]) -> Option<f64> {
    let pos: Vec<f64> = s.iter().copied().filter(|&x| x > 0.0).collect();
    match (pos.first(), pos.last()) {
        (Some(&smax), Some(&smin)) if smin > 0.0 => Some(smax / smin),
        _ => None,
    }
}

/// Outcome of `levenberg_marquardt`. `x`, `residual`, `jacobian` are the last accepted point;
/// `evals` counts trial evaluations (not the initial one); `damping` is λ at the last accepted step
/// (the initial λ if no step was accepted).
pub struct LsqSolution {
    pub x: Vec<f64>,
    pub residual: Vec<f64>,
    pub jacobian: Vec<f64>,
    pub iters: usize,
    pub evals: usize,
    pub damping: f64,
    pub converged: bool,
    pub stalled: bool,
    pub svd_failed: bool,
    pub singular_values: Vec<f64>,
}

const GTOL: f64 = 1e-8;
const XTOL: f64 = 1e-8;
const LAMBDA0: f64 = 1e-3;
const LAMBDA_CAP: f64 = 1e16;

/// Unconstrained Levenberg–Marquardt from x0 with r(x0) = r0, J(x0) = j0 (finite, m×n row-major).
/// `fj(x)` returns (r, J) at x; a non-finite value there rejects the trial step.
/// Converged when ‖Jᵀr‖_∞ ≤ 1e-8·max(1, ‖r‖_∞), or a full step satisfies ‖δ‖_∞ ≤ 1e-8·max(1, ‖x‖_∞)
/// and the gradient test holds to within an order of magnitude, or r = 0.
/// Stalled when λ grows past 1e16·max(σ_max², 1) without an accepted decrease.
/// `check` is called once per iteration.
pub fn levenberg_marquardt(
    fj: &mut dyn FnMut(&[f64]) -> (Vec<f64>, Vec<f64>),
    x0: Vec<f64>,
    r0: Vec<f64>,
    j0: Vec<f64>,
    max_iter: usize,
    check: &dyn Fn() -> Result<(), OpError>,
) -> Result<LsqSolution, OpError> {
    let n = x0.len();
    let m = r0.len();
    debug_assert_eq!(j0.len(), m * n);
    let (mut x, mut r, mut j) = (x0, r0, j0);
    let mut evals = 0usize;
    let mut iters = 0usize;
    let mut phi = half_sq(&r);
    let mut lambda = 0.0;
    let mut lambda_init = false;
    let mut nu = 2.0;
    let mut damping = 0.0;
    let mut converged = false;
    let mut stalled = false;
    let mut svd_failed = false;
    let mut singular_values: Vec<f64> = Vec::new();

    while iters < max_iter {
        check()?;
        if r.iter().all(|&v| v == 0.0) {
            converged = true;
            break;
        }
        let Some(svd) = svd_thin(&j, m, n, check)? else {
            svd_failed = true;
            break;
        };
        singular_values = svd.s.clone();
        if !lambda_init {
            let smax = svd.s.first().copied().unwrap_or(0.0);
            lambda = LAMBDA0 * (smax * smax).max(1.0);
            // keep a strictly positive damper so a singular J still has a well-defined step
            if lambda == 0.0 {
                lambda = LAMBDA0;
            }
            damping = lambda;
            lambda_init = true;
        }
        let g = jt_times(&j, &r, m, n);
        let ginf = ninf(&g);
        let rinf = ninf(&r).max(1.0);
        let eta = stationarity(&j, &r, m, n);
        // (a) inf-norm gradient test, or E-11b η ≤ 1e-8 — both are first-order stationarity
        if ginf <= GTOL * rinf || eta <= 1e-8 {
            converged = true;
            break;
        }
        iters += 1;
        let d = lm_step(&svd.s, &svd.u, &svd.v, &r, lambda, n);
        let dinf = ninf(&d);
        let xinf = ninf(&x).max(1.0);
        // (b) tiny full step only counts as convergence when η already meets residual_small
        if dinf <= XTOL * xinf && eta <= 1e-8 {
            converged = true;
            break;
        }
        let pred = predicted_reduction(&j, &d, lambda, m, n);
        let cap = LAMBDA_CAP * svd.s.first().copied().unwrap_or(0.0).powi(2).max(1.0);
        if !d.iter().all(|v| v.is_finite()) || pred <= 0.0 || lambda > cap {
            stalled = true;
            break;
        }
        let x_try: Vec<f64> = x.iter().zip(&d).map(|(a, b)| a + b).collect();
        if !x_try.iter().all(|v| v.is_finite()) {
            lambda *= nu;
            nu *= 2.0;
            if lambda > cap {
                stalled = true;
                break;
            }
            continue;
        }
        let (r_try, j_try) = fj(&x_try);
        evals += 1;
        if r_try.iter().chain(j_try.iter()).any(|v| !v.is_finite()) {
            lambda *= nu;
            nu *= 2.0;
            if lambda > cap {
                stalled = true;
                break;
            }
            continue;
        }
        let phi_try = half_sq(&r_try);
        let actual = phi - phi_try;
        let rho = actual / pred;
        if rho > 0.0 {
            x = x_try;
            r = r_try;
            j = j_try;
            phi = phi_try;
            damping = lambda;
            // Nielsen update
            let t = (2.0 * rho - 1.0).max(-1.0);
            lambda *= (1.0 / 3.0_f64).max(1.0 - t * t * t);
            if lambda == 0.0 {
                lambda = LAMBDA0 * f64::EPSILON;
            }
            nu = 2.0;
        } else {
            lambda *= nu;
            nu *= 2.0;
            if lambda > cap {
                stalled = true;
                break;
            }
        }
    }
    if !converged && !stalled && !svd_failed && iters >= max_iter {
        // hit the iteration cap
    }
    Ok(LsqSolution { x, residual: r, jacobian: j, iters, evals, damping, converged, stalled, svd_failed, singular_values })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::error::OpError;

    fn ok() -> Result<(), OpError> {
        Ok(())
    }

    fn rosen(x: &[f64]) -> (Vec<f64>, Vec<f64>) {
        let (a, b) = (x[0], x[1]);
        (vec![10.0 * (b - a * a), 1.0 - a], vec![-20.0 * a, 10.0, -1.0, 0.0])
    }

    #[test]
    fn rosenbrock_from_classic_start() {
        let x0 = vec![-1.2, 1.0];
        let (r0, j0) = rosen(&x0);
        let s = levenberg_marquardt(&mut rosen, x0, r0, j0, 200, &ok).unwrap();
        assert!(s.converged, "iters {} stalled {} svd {}", s.iters, s.stalled, s.svd_failed);
        assert!((s.x[0] - 1.0).abs() < 1e-8 && (s.x[1] - 1.0).abs() < 1e-8, "{:?}", s.x);
        assert!(n2(&s.residual) < 1e-8, "{:?}", s.residual);
        assert!(stationarity(&s.jacobian, &s.residual, 2, 2) <= 1e-8);
    }

    #[test]
    fn linear_overdetermined() {
        // r = (x-1, 2(x-1), 3(x-1)); unique min at x = 1, r = 0
        let mut fj = |x: &[f64]| {
            let d = x[0] - 1.0;
            (vec![d, 2.0 * d, 3.0 * d], vec![1.0, 2.0, 3.0])
        };
        let x0 = vec![4.0];
        let (r0, j0) = fj(&x0);
        let s = levenberg_marquardt(&mut fj, x0, r0, j0, 50, &ok).unwrap();
        assert!(s.converged);
        assert!((s.x[0] - 1.0).abs() < 1e-8, "{:?}", s.x);
    }

    #[test]
    fn constant_residual_is_already_stationary() {
        // r = 1, J = 0: unique min of ½‖r‖², residual does not vanish
        let mut fj = |_: &[f64]| (vec![1.0], vec![0.0]);
        let x0 = vec![3.0];
        let (r0, j0) = fj(&x0);
        let s = levenberg_marquardt(&mut fj, x0, r0, j0, 20, &ok).unwrap();
        assert!(s.converged, "iters {} stalled {}", s.iters, s.stalled);
        assert_eq!(s.x[0], 3.0);
        assert_eq!(s.residual[0], 1.0);
        assert_eq!(stationarity(&s.jacobian, &s.residual, 1, 1), 0.0);
    }
}
