//! Nonlinear least squares by Levenberg–Marquardt (spec 10.61 LN-3): the unconstrained
//! solver and a box-constrained projected variant sharing the same thin-SVD step.
//! Each damped step uses the shared thin SVD kernel (`svd_thin`, RI-1). The Jacobian is supplied by
//! the caller (lsqnonlin / lsqcurvefit: forward-mode automatic differentiation, same rule as fsolve FS-2).
//! Matrices are row-major m×n. Unconstrained LM and box-constrained projected LM (v0.5.1) share
//! the thin-SVD step; both use Marquardt column scaling (v0.5.2).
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

/// KKT active set at a feasible x: variables fixed by lb == ub, variables at a finite lower
/// bound, and variables at a finite upper bound (0-based, ascending; a fixed variable is only
/// listed under `fixed`). "At bound" is exact; the projected LM clips accepted steps exactly to
/// the bounds.
pub fn active_bounds(x: &[f64], lb: &[f64], ub: &[f64]) -> (Vec<usize>, Vec<usize>, Vec<usize>) {
    let mut lo = Vec::new();
    let mut up = Vec::new();
    let mut fx = Vec::new();
    for i in 0..x.len() {
        if lb[i] == ub[i] {
            fx.push(i);
        } else if lb[i].is_finite() && x[i] <= lb[i] {
            lo.push(i);
        } else if ub[i].is_finite() && x[i] >= ub[i] {
            up.push(i);
        }
    }
    (lo, up, fx)
}

/// Projected gradient g^P = Jᵀr with the outward components on active bounds zeroed:
/// g_i^P = 0 when x_i = lb_i and g_i > 0, when x_i = ub_i and g_i < 0, or when lb_i = ub_i.
pub fn projected_gradient(j: &[f64], r: &[f64], x: &[f64], lb: &[f64], ub: &[f64], m: usize, n: usize) -> Vec<f64> {
    let g = jt_times(j, r, m, n);
    (0..n)
        .map(|i| {
            if lb[i] == ub[i] {
                0.0
            } else if lb[i].is_finite() && x[i] <= lb[i] && g[i] > 0.0 {
                0.0
            } else if ub[i].is_finite() && x[i] >= ub[i] && g[i] < 0.0 {
                0.0
            } else {
                g[i]
            }
        })
        .collect()
}

/// First-order optimality residual for box constraints (E-11b): the unconstrained η with
/// Jᵀr replaced by the projected gradient g^P. It reduces exactly to `stationarity` when no
/// bound is finite.
pub fn projected_stationarity(j: &[f64], r: &[f64], x: &[f64], lb: &[f64], ub: &[f64], m: usize, n: usize) -> f64 {
    let gp = projected_gradient(j, r, x, lb, ub, m, n);
    let rn = n2(r);
    n2(&gp) / (frobenius(j) * rn + rn + 1.0)
}

/// Marquardt column scaling D_j = ‖J_{:,j}‖₂ (zero columns use 1 so the variable is left alone).
pub fn column_scales(j: &[f64], m: usize, n: usize) -> Vec<f64> {
    (0..n)
        .map(|c| {
            let s = (0..m).map(|row| j[row * n + c] * j[row * n + c]).sum::<f64>().sqrt();
            if s == 0.0 { 1.0 } else { s }
        })
        .collect()
}

fn blocked_mask(x: &[f64], g: &[f64], lb: &[f64], ub: &[f64]) -> Vec<bool> {
    (0..x.len())
        .map(|i| lb[i] == ub[i] || (lb[i].is_finite() && x[i] <= lb[i] && g[i] > 0.0) || (ub[i].is_finite() && x[i] >= ub[i] && g[i] < 0.0))
        .collect()
}

/// Column-scaled projected gradient g_s = D⁻¹ g^P, where D_j = ‖J_{:,j}‖₂ and g^P is the
/// projected gradient. Fixed / outward-active variables have zero scaled component.
pub fn scaled_projected_gradient(j: &[f64], r: &[f64], x: &[f64], lb: &[f64], ub: &[f64], m: usize, n: usize) -> Vec<f64> {
    let g = jt_times(j, r, m, n);
    let d = column_scales(j, m, n);
    let blocked = blocked_mask(x, &g, lb, ub);
    (0..n).map(|i| if blocked[i] { 0.0 } else { g[i] / d[i] }).collect()
}

/// Column-scaled projected stationarity (E-11b):
/// η_s = ‖D⁻¹g^P‖₂ / (‖(J D⁻¹)_F‖_F·‖r‖₂ + ‖r‖₂ + 1),
/// with the Frobenius norm over the free (non-blocked) columns only. Without bounds this is
/// Column-scaled projected stationarity residual (Higham backward-error denominator):
/// η_s = ‖D⁻¹g^P‖₂ / (‖(J D⁻¹)_F‖_F·(‖r‖₂ + ‖D_F x_F‖₂) + ‖r‖₂ + 1).
pub fn scaled_stationarity(j: &[f64], r: &[f64], x: &[f64], lb: &[f64], ub: &[f64], m: usize, n: usize) -> f64 {
    let g = jt_times(j, r, m, n);
    let d = column_scales(j, m, n);
    let blocked = blocked_mask(x, &g, lb, ub);
    let mut gp = vec![0.0; n];
    let mut jsf = 0.0;
    let mut dx2 = 0.0;
    for i in 0..n {
        if !blocked[i] {
            gp[i] = g[i] / d[i];
            let dx = d[i] * x[i];
            dx2 += dx * dx;
            for row in 0..m {
                let v = j[row * n + i] / d[i];
                jsf += v * v;
            }
        }
    }
    let rn = n2(r);
    let dxn = dx2.sqrt();
    n2(&gp) / (jsf.sqrt() * (rn + dxn) + rn + 1.0)
}

/// Residual-scale-invariant relative stationarity used for stopping:
/// η_rel = ‖D⁻¹g^P‖₂ / (‖(J D⁻¹)_F‖_F·‖r‖₂), without the absolute "+1". It is 0 for r = 0 or
/// zero Jacobian; for a linear model it equals 1 at every non-stationary point, so the
/// x0-relative scaled-gradient test remains the primary criterion.
pub fn scaled_relative_stationarity(j: &[f64], r: &[f64], x: &[f64], lb: &[f64], ub: &[f64], m: usize, n: usize) -> f64 {
    let g = jt_times(j, r, m, n);
    let d = column_scales(j, m, n);
    let blocked = blocked_mask(x, &g, lb, ub);
    let mut gp = vec![0.0; n];
    let mut jsf = 0.0;
    for i in 0..n {
        if !blocked[i] {
            gp[i] = g[i] / d[i];
            for row in 0..m {
                let v = j[row * n + i] / d[i];
                jsf += v * v;
            }
        }
    }
    let rn = n2(r);
    let den = jsf.sqrt() * rn;
    if den == 0.0 {
        0.0
    } else {
        n2(&gp) / den
    }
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

// Scale-invariant stopping: the scaled gradient must shrink by GTOL relative to its value at
// x0 (so multiplying every residual by a constant changes nothing), and the scaled step must
// satisfy the MINPACK-style test ‖Dδ‖∞ ≤ XTOL·‖Dx‖∞.  η_s with its "+1" stays a post-condition
// threshold only; it is not used for stopping.
const GTOL: f64 = 1e-11;
const XTOL: f64 = 1e-11;
const RESID_RED: f64 = 1e-12;
const LAMBDA0: f64 = 1e-3;
const LAMBDA_CAP: f64 = 1e16;

/// Unconstrained Levenberg–Marquardt from x0 with r(x0) = r0, J(x0) = j0 (finite, m×n row-major).
/// Marquardt column scaling: D_j = ‖J_{:,j}‖₂, J_s = J D⁻¹, damping (J_sᵀJ_s + λI)δ_s = −g_s,
/// δ = D⁻¹δ_s; convergence uses the scaled gradient relative to x0 and the scaled step.
/// `fj(x)` returns (r, J) at x; a non-finite value there rejects the trial step.
/// Converged when r = 0, ‖D⁻¹Jᵀr‖_∞ ≤ GTOL·‖D⁻¹Jᵀr‖_∞|x0, or ‖Dδ‖_∞ ≤ XTOL·‖Dx‖_∞.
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
    let empty_lb = vec![f64::NEG_INFINITY; n];
    let empty_ub = vec![f64::INFINITY; n];
    let g0s = scaled_projected_gradient(&j, &r, &x, &empty_lb, &empty_ub, m, n);
    let g0inf = ninf(&g0s);
    let r0n = n2(&r);

    while iters < max_iter {
        check()?;
        if r.iter().all(|&v| v == 0.0) {
            converged = true;
            break;
        }
        let d = column_scales(&j, m, n);
        let mut js = vec![0.0; m * n];
        for row in 0..m {
            for c in 0..n {
                js[row * n + c] = j[row * n + c] / d[c];
            }
        }
        let Some(svd) = svd_thin(&js, m, n, check)? else {
            svd_failed = true;
            break;
        };
        singular_values = svd.s.clone();
        if !lambda_init {
            let smax = svd.s.first().copied().unwrap_or(0.0);
            // Scale-invariant damping: λ0 and the cap follow σ_max² (no absolute floor);
            // multiplying all residuals by a constant leaves λ relative to JᵀJ unchanged.
            lambda = LAMBDA0 * smax * smax;
            // keep a strictly positive damper so a singular J still has a well-defined step
            if lambda == 0.0 {
                lambda = LAMBDA0;
            }
            damping = lambda;
            lambda_init = true;
        }
        let g = jt_times(&j, &r, m, n);
        let gs = scaled_projected_gradient(&j, &r, &x, &empty_lb, &empty_ub, m, n);
        let ginf = ninf(&gs);
        let eta_rel = scaled_relative_stationarity(&j, &r, &x, &empty_lb, &empty_ub, m, n);
        // (a) nonlinear residual-relative stationarity, or the zero-residual linear safeguard:
        // both the residual and every scaled gradient component have dropped relative to x0.
        let g_comp_ok = (0..n).all(|k| {
            let ref_k = if g0s[k] != 0.0 { g0s[k].abs() } else { g0inf.max(1e-300) };
            gs[k].abs() <= GTOL * ref_k
        });
        let rred = n2(&r) <= RESID_RED * r0n && ginf <= GTOL * g0inf.max(1e-300) && g_comp_ok;
        if eta_rel <= GTOL || rred {
            converged = true;
            break;
        }
        iters += 1;
        let ds = lm_step(&svd.s, &svd.u, &svd.v, &r, lambda, n);
        let step: Vec<f64> = ds.iter().zip(&d).map(|(a, b)| a / b).collect();
        // (b) MINPACK-style scale-invariant step test: ‖Dδ‖∞ ≤ XTOL·‖Dx‖∞ AND per-variable
        // relative step (so a tiny-scale variable cannot hide behind a huge-scale one).
        let dinf = (0..n).map(|k| (d[k] * step[k]).abs()).fold(0.0f64, f64::max);
        let dxinf = (0..n).map(|k| (d[k] * x[k]).abs()).fold(0.0f64, f64::max);
        let step_ok = if dxinf > 0.0 {
            dinf <= XTOL * dxinf && (0..n).all(|k| step[k].abs() <= XTOL * x[k].abs())
        } else {
            step.iter().all(|&s| s == 0.0)
        };
        if step_ok {
            converged = true;
            break;
        }
        let jd = j_times(&j, &step, m, n);
        let pred = -dot(&g, &step) - 0.5 * dot(&jd, &jd);
        let cap = LAMBDA_CAP * svd.s.first().copied().unwrap_or(0.0).powi(2);
        if !d.iter().all(|v| v.is_finite()) || pred <= 0.0 || lambda > cap {
            stalled = true;
            break;
        }
        let x_try: Vec<f64> = x.iter().zip(&step).map(|(a, b)| a + b).collect();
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

/// Box-constrained projected Levenberg–Marquardt from a feasible x0, with Marquardt column
/// scaling on the free columns.
///
/// At each iteration the variables that are at a bound with the negative gradient pointing
/// outward (plus fixed variables lb == ub) are held; the LM step is computed on the free columns
/// of J only, the trial point is clipped to [lb, ub], and the step is accepted when it lowers
/// ½‖r‖² with a positive model-reduction ratio. Convergence uses the scaled projected gradient:
/// ‖D⁻¹g^P‖_∞ ≤ 1e-8·max(1, ‖r‖_∞) or the scaled projected η_s ≤ 1e-8 (E-11b); the same
/// thresholds as the unconstrained solver. The unconstrained `levenberg_marquardt` is used when
/// every bound is infinite.
pub fn levenberg_marquardt_bounded(
    fj: &mut dyn FnMut(&[f64]) -> (Vec<f64>, Vec<f64>),
    x0: Vec<f64>,
    r0: Vec<f64>,
    j0: Vec<f64>,
    lb: &[f64],
    ub: &[f64],
    max_iter: usize,
    check: &dyn Fn() -> Result<(), OpError>,
) -> Result<LsqSolution, OpError> {
    levenberg_marquardt_bounded_tol(fj, x0, r0, j0, lb, ub, max_iter, check, GTOL)
}

/// Same projected LM with an explicit convergence tolerance for domain kernels whose Jacobian is
/// finite-differenced (BMD model fits stop at 1e-8; lsq operators keep the stricter 1e-10).
pub fn levenberg_marquardt_bounded_tol(
    fj: &mut dyn FnMut(&[f64]) -> (Vec<f64>, Vec<f64>),
    x0: Vec<f64>,
    r0: Vec<f64>,
    j0: Vec<f64>,
    lb: &[f64],
    ub: &[f64],
    max_iter: usize,
    check: &dyn Fn() -> Result<(), OpError>,
    gtol: f64,
) -> Result<LsqSolution, OpError> {
    if !(0..x0.len()).any(|i| lb[i].is_finite() || ub[i].is_finite()) {
        return levenberg_marquardt(fj, x0, r0, j0, max_iter, check);
    }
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
    let g0s = scaled_projected_gradient(&j, &r, &x, lb, ub, m, n);
    let g0inf = ninf(&g0s);
    let r0n = n2(&r);

    while iters < max_iter {
        check()?;
        if r.iter().all(|&v| v == 0.0) {
            converged = true;
            break;
        }
        let g = jt_times(&j, &r, m, n);
        let gs = scaled_projected_gradient(&j, &r, &x, lb, ub, m, n);
        // scale-invariant scaled gradient reduced by gtol relative to x0
        let eta_rel = scaled_relative_stationarity(&j, &r, &x, lb, ub, m, n);
        let g_comp_ok = (0..n).all(|k| {
            let ref_k = if g0s[k] != 0.0 { g0s[k].abs() } else { g0inf.max(1e-300) };
            gs[k].abs() <= gtol * ref_k
        });
        let rred = n2(&r) <= RESID_RED * r0n && ninf(&gs) <= gtol * g0inf.max(1e-300) && g_comp_ok;
        if eta_rel <= gtol || rred {
            converged = true;
            break;
        }
        iters += 1;
        // Variables held by an active bound whose gradient pushes outward, plus fixed variables.
        let blocked: Vec<bool> = (0..n)
            .map(|i| lb[i] == ub[i] || (lb[i].is_finite() && x[i] <= lb[i] && g[i] > 0.0) || (ub[i].is_finite() && x[i] >= ub[i] && g[i] < 0.0))
            .collect();
        let free: Vec<usize> = (0..n).filter(|&i| !blocked[i]).collect();
        if free.is_empty() {
            stalled = true;
            break;
        }
        // Reduced Jacobian on the free variables.
        let nf = free.len();
        let mut jf = vec![0.0; m * nf];
        for row in 0..m {
            for (c, &col) in free.iter().enumerate() {
                jf[row * nf + c] = j[row * n + col];
            }
        }
        let dcol = column_scales(&jf, m, nf);
        let mut js = vec![0.0; m * nf];
        for row in 0..m {
            for c in 0..nf {
                js[row * nf + c] = jf[row * nf + c] / dcol[c];
            }
        }
        let Some(svd) = svd_thin(&js, m, nf, check)? else {
            svd_failed = true;
            break;
        };
        singular_values = svd.s.clone();
        let smax = svd.s.first().copied().unwrap_or(0.0);
        if !lambda_init {
            lambda = LAMBDA0 * smax * smax;
            if lambda == 0.0 {
                lambda = LAMBDA0;
            }
            damping = lambda;
            lambda_init = true;
        }
        let ds = lm_step(&svd.s, &svd.u, &svd.v, &r, lambda, nf);
        let mut d = vec![0.0; n];
        for (c, &col) in free.iter().enumerate() {
            d[col] = ds[c] / dcol[c];
        }
        if !d.iter().all(|v| v.is_finite()) {
            lambda *= nu;
            nu *= 2.0;
            if lambda > LAMBDA_CAP * smax * smax {
                stalled = true;
                break;
            }
            continue;
        }
        let x_try: Vec<f64> = x.iter().enumerate().map(|(i, &v)| (v + d[i]).clamp(lb[i], ub[i])).collect();
        let d_eff: Vec<f64> = x_try.iter().zip(&x).map(|(a, b)| a - b).collect();
        let deff_inf = ninf(&d_eff);
        let mut dscale = vec![1.0; n];
        for (c, &col) in free.iter().enumerate() {
            dscale[col] = dcol[c];
        }
        let dinf = (0..n).map(|k| (dscale[k] * d_eff[k]).abs()).fold(0.0f64, f64::max);
        let dxinf = (0..n).map(|k| (dscale[k] * x[k]).abs()).fold(0.0f64, f64::max);
        let step_ok = if dxinf > 0.0 {
            dinf <= XTOL * dxinf && (0..n).all(|k| d_eff[k].abs() <= XTOL * x[k].abs())
        } else {
            d_eff.iter().all(|&s| s == 0.0)
        };
        if step_ok {
            converged = true;
            break;
        }
        if deff_inf == 0.0 {
            stalled = true;
            break;
        }
        // Model reduction for the clipped step: −gᵀd − ½‖Jd‖².
        let jd = j_times(&j, &d_eff, m, n);
        let pred = -dot(&g, &d_eff) - 0.5 * dot(&jd, &jd);
        let cap = LAMBDA_CAP * smax * smax;
        if !pred.is_finite() || pred <= 0.0 || lambda > cap {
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

    #[test]
    fn lsq_noiseless_large_scale_y3() {
        let lb = [-1e12];
        let ub = [1e12];
        for s in [1e-12, 1e-6, 1.0, 1e8, 1e12] {
            let mut fj = |x: &[f64]| {
                let y = x[0];
                (vec![s * (y * y * y + 8.0)], vec![s * 3.0 * y * y])
            };
            let x0 = vec![1.0];
            let (r0, j0) = fj(&x0);
            let sol = levenberg_marquardt(&mut fj, x0.clone(), r0.clone(), j0.clone(), 200, &ok).unwrap();
            assert!(sol.converged, "unbounded s={s:e}: iters={} stalled={}", sol.iters, sol.stalled);
            assert!((sol.x[0] + 2.0).abs() <= 1e-11, "unbounded s={s:e}: x={:?}", sol.x);
            let eta = scaled_stationarity(&sol.jacobian, &sol.residual, &sol.x, &[-f64::INFINITY], &[f64::INFINITY], 1, 1);
            assert!(eta <= 1e-8, "unbounded s={s:e}: eta={eta:e}");

            let sol_b = levenberg_marquardt_bounded(&mut fj, x0, r0, j0, &lb, &ub, 200, &ok).unwrap();
            assert!(sol_b.converged, "bounded s={s:e}: iters={} stalled={}", sol_b.iters, sol_b.stalled);
            assert!((sol_b.x[0] + 2.0).abs() <= 1e-11, "bounded s={s:e}: x={:?}", sol_b.x);
            let eta_b = scaled_stationarity(&sol_b.jacobian, &sol_b.residual, &sol_b.x, &lb, &ub, 1, 1);
            assert!(eta_b <= 1e-8, "bounded s={s:e}: eta={eta_b:e}");
        }
    }

    #[test]
    fn lsq_noiseless_exp_large_scale() {
        let xs: [f64; 6] = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0];
        let m = xs.len();
        for s in [1.0, 1e9, 1e12] {
            let ys: Vec<f64> = xs.iter().map(|&x| (2.0 + 5.0 * (-0.7 * x).exp()) * s).collect();
            let mut fj = |p: &[f64]| {
                let (a, b, k) = (p[0], p[1], p[2]);
                let mut r = Vec::with_capacity(m);
                let mut j = Vec::with_capacity(m * 3);
                for (&x, &y) in xs.iter().zip(&ys) {
                    let e = (-k * x).exp();
                    r.push(a + b * e - y);
                    j.push(1.0);
                    j.push(e);
                    j.push(-b * x * e);
                }
                (r, j)
            };
            let p0 = vec![s, s, 0.5];
            let (r0, j0) = fj(&p0);
            let sol = levenberg_marquardt(&mut fj, p0.clone(), r0.clone(), j0.clone(), 200, &ok).unwrap();
            assert!(sol.converged, "unbounded s={s:e}: iters={} stalled={}", sol.iters, sol.stalled);
            assert!((sol.x[2] - 0.7).abs() / 0.7 <= 1e-10, "unbounded s={s:e}: p={:?}", sol.x);
            let eta = scaled_stationarity(
                &sol.jacobian,
                &sol.residual,
                &sol.x,
                &[f64::NEG_INFINITY; 3],
                &[f64::INFINITY; 3],
                m,
                3,
            );
            assert!(eta <= 1e-8, "unbounded s={s:e}: eta={eta:e}");

            let lb = [0.0, 0.0, 0.01];
            let ub = [1e15, 1e15, 10.0];
            let sol_b = levenberg_marquardt_bounded(&mut fj, p0, r0, j0, &lb, &ub, 200, &ok).unwrap();
            assert!(sol_b.converged, "bounded s={s:e}: iters={} stalled={}", sol_b.iters, sol_b.stalled);
            assert!((sol_b.x[2] - 0.7).abs() / 0.7 <= 1e-10, "bounded s={s:e}: p={:?}", sol_b.x);
            let eta_b = scaled_stationarity(&sol_b.jacobian, &sol_b.residual, &sol_b.x, &lb, &ub, m, 3);
            assert!(eta_b <= 1e-8, "bounded s={s:e}: eta={eta_b:e}");
        }
    }

    #[test]
    fn lsq_scale_disparity_converges() {
        let mut fj = |x: &[f64]| {
            (vec![1e6 * (x[0] - 3.0), 1e-6 * (x[1] + 2.0)], vec![1e6, 0.0, 0.0, 1e-6])
        };
        let x0 = vec![0.0, 0.0];
        let (r0, j0) = fj(&x0);
        let sol = levenberg_marquardt(&mut fj, x0, r0, j0, 200, &ok).unwrap();
        assert!(sol.converged, "iters={} stalled={}", sol.iters, sol.stalled);
        assert!((sol.x[0] - 3.0).abs() <= 1e-9 && (sol.x[1] + 2.0).abs() <= 1e-9, "{:?}", sol.x);
    }
}
