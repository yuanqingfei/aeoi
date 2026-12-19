//! Quasi-constant step NDF/BDF, orders 1–5, for explicit-form stiff systems.
//! Shampine & Reichelt (1997), The MATLAB ODE Suite. No mass matrices.
use super::{
    dense::lu_factor,
    rk::{Fail, Solution},
};
use crate::error::OpError;
use aeoi_libm::libm::pow;

const KAPPA: [f64; 6] = [0., -0.185, -1. / 9., -0.0823, -0.0415, 0.];
const GAMMA: [f64; 6] = [0., 1., 1.5, 11. / 6., 25. / 12., 137. / 60.];

fn err_coeff(q: usize) -> f64 {
    KAPPA[q] * GAMMA[q] + 1. / ((q + 1) as f64)
}

// Evaluate the increment of the Newton backward polynomial at offset x in steps.
fn increment(d: &[Vec<f64>], q: usize, x: f64) -> Vec<f64> {
    let mut y = vec![0.; d[0].len()];
    let mut w = 1.;
    for j in 1..=q {
        w *= (x + (j - 1) as f64) / j as f64;
        for (a, b) in y.iter_mut().zip(&d[j]) {
            *a += w * b;
        }
    }
    y
}

// Rebuild differences from the same polynomial on a new mesh. Subtract the
// level first so that large constant components do not pollute differences.
fn rescale(d: &mut [Vec<f64>], q: usize, r: f64) {
    let mut samples: Vec<_> = (0..=q).map(|j| increment(d, q, -(j as f64) * r)).collect();
    for k in 1..=q {
        for j in 0..=q - k {
            let (a, b) = samples.split_at_mut(j + 1);
            for (v, w) in a[j].iter_mut().zip(&b[0]) {
                *v -= w;
            }
        }
        d[k].copy_from_slice(&samples[0]);
    }
}

fn norm(v: &[f64], y: &[f64], rtol: f64, atol: f64) -> f64 {
    let mut sum = 0.;
    for (a, b) in v.iter().zip(y) {
        let z = a / (atol + rtol * b.abs());
        sum += z * z;
    }
    (sum / v.len() as f64).sqrt()
}

#[allow(clippy::too_many_arguments)]
pub fn bdf(
    rhs: &mut dyn FnMut(f64, &[f64], &mut [f64]) -> bool,
    jac: &mut dyn FnMut(f64, &[f64], &mut [f64]) -> bool,
    n: usize,
    y0: &[f64],
    t0: f64,
    tf: f64,
    t_eval: &[f64],
    rtol: f64,
    atol: f64,
    max_step: f64,
    first_step: Option<f64>,
    max_steps: usize,
    check: &dyn Fn() -> Result<(), OpError>,
) -> Result<Solution, Fail> {
    let dir = if tf > t0 { 1. } else { -1. };
    let mut sol = Solution {
        y: Vec::with_capacity(t_eval.len()),
        n_steps: 0,
        n_rejected: 0,
        n_rhs: 1,
        stiff_at: None,
    };
    let mut f = vec![0.; n];
    let mut j = vec![0.; n * n];
    if !rhs(t0, y0, &mut f) || !jac(t0, y0, &mut j) {
        return Err(Fail::NonFiniteAtStart(t0));
    }
    let mut t = t0;
    let interval = (tf - t0).abs();
    let mut h = first_step
        .unwrap_or_else(|| {
            let a = norm(y0, y0, rtol, atol);
            let b = norm(&f, y0, rtol, atol);
            let probe = if a < 1e-5 || b < 1e-5 {
                1e-6
            } else {
                0.01 * a / b
            }
            .min(interval)
            .min(max_step);
            let yp: Vec<_> = y0
                .iter()
                .zip(&f)
                .map(|(y, v)| y + dir * probe * v)
                .collect();
            let mut df = vec![0.; n];
            sol.n_rhs += 1;
            if !rhs(t0 + dir * probe, &yp, &mut df) {
                return 0.1 * probe;
            }
            for i in 0..n {
                df[i] -= f[i];
            }
            let scale = b.max(norm(&df, y0, rtol, atol) / probe);
            (100. * probe).min((0.01 / scale).sqrt())
        })
        .min(interval)
        .min(max_step);
    let mut d = vec![vec![0.; n]; 8];
    d[0].copy_from_slice(y0);
    for i in 0..n {
        d[1][i] = dir * h * f[i];
    }
    let mut q = 1;
    let mut run = 0;
    let mut last_non_finite = false;
    let mut stale = false;
    let newton_tol = (10. * f64::EPSILON / rtol).max(rtol.sqrt().min(0.03));
    if t_eval.first() == Some(&t0) {
        sol.y.push(y0.to_vec());
    }
    while dir * (tf - t) > 0. {
        check().map_err(Fail::Cancelled)?;
        let steps = sol.n_steps + sol.n_rejected;
        if steps >= max_steps {
            return Err(Fail::StepLimit { t, steps });
        }
        let end = if h >= (tf - t).abs() { tf } else { t + dir * h };
        if end == t || h <= 0. || !h.is_finite() {
            return Err(Fail::StepTooSmall {
                t,
                h,
                last_non_finite,
            });
        }
        let dt = end - t;
        if h > (tf - t).abs() {
            rescale(&mut d, q, dt.abs() / h);
            h = dt.abs();
            run = 0;
        }
        let alpha = (1. - KAPPA[q]) * GAMMA[q];
        let c = dt / alpha;
        let mut pred = d[0].clone();
        let mut psi = vec![0.; n];
        for k in 1..=q {
            for i in 0..n {
                pred[i] += d[k][i];
                psi[i] += GAMMA[k] * d[k][i] / alpha;
            }
        }
        // Modified Newton: retain the Jacobian across accepted steps and
        // refresh it at the current predictor on first convergence failure.
        let mut y = pred.clone();
        let mut corr = vec![0.; n];
        let mut converged = false;
        last_non_finite = false;
        let mut nit = 0;
        for retry in 0..=1 {
            if retry == 1 {
                if !stale {
                    break;
                }
                let mut updated = vec![0.; n * n];
                if !jac(end, &pred, &mut updated) {
                    last_non_finite = true;
                    break;
                }
                j = updated;
                stale = false;
                y.clone_from(&pred);
                corr.fill(0.);
            }
            let mut mat: Vec<_> = j.iter().map(|v| -c * v).collect();
            for i in 0..n {
                mat[i * n + i] += 1.;
            }
            let lu = lu_factor(&mat, n);
            if lu.zero_pivot.is_some() {
                continue;
            }
            for k in 1..=5 {
                nit = k;
                sol.n_rhs += 1;
                if !rhs(end, &y, &mut f) {
                    last_non_finite = true;
                    break;
                }
                for i in 0..n {
                    f[i] = c * f[i] - psi[i] - corr[i];
                }
                let step = lu.solve(&f);
                for i in 0..n {
                    corr[i] += step[i];
                    y[i] = pred[i] + corr[i];
                }
                let e = norm(&step, &y, rtol, atol);
                if !e.is_finite() || y.iter().any(|x| !x.is_finite()) {
                    last_non_finite = true;
                    break;
                }
                if e <= newton_tol {
                    converged = true;
                    break;
                }
            }
            if converged {
                break;
            }
        }
        stale = true;
        let err = err_coeff(q) * norm(&corr, &y, rtol, atol);
        let safety = 0.9 * 11. / (10. + nit as f64);
        let factor = |e: f64, k: usize| pow(e, -1. / ((k + 1) as f64));
        if !converged || !err.is_finite() || err > 1. {
            let r = if converged && err.is_finite() {
                (safety * factor(err, q)).max(0.2)
            } else {
                0.5
            };
            h *= r;
            rescale(&mut d, q, r);
            sol.n_rejected += 1;
            run = 0;
            continue;
        }
        for i in 0..n {
            d[q + 2][i] = corr[i] - d[q + 1][i];
            d[q + 1][i] = corr[i];
            for k in (1..=q).rev() {
                d[k][i] += d[k + 1][i];
            }
        }
        d[0] = y;
        sol.n_steps += 1;
        t = end;
        while let Some(&te) = t_eval.get(sol.y.len()) {
            if dir * (te - t) > 0. {
                break;
            }
            let mut v = increment(&d, q, (te - t) / dt);
            for i in 0..n {
                v[i] += d[0][i];
            }
            if v.iter().any(|x| !x.is_finite()) {
                return Err(Fail::StepTooSmall {
                    t,
                    h,
                    last_non_finite: true,
                });
            }
            sol.y.push(v);
        }
        if t == tf {
            break;
        }
        run += 1;
        if run > q {
            let mut best = factor(err, q);
            let mut order = q;
            for k in [q - 1, q + 1] {
                if (1..=5).contains(&k) {
                    let gain = factor(err_coeff(k) * norm(&d[k + 1], &d[0], rtol, atol), k);
                    if gain > best {
                        order = k;
                        best = gain;
                    }
                }
            }
            q = order;
            let next = (h * (safety * best).clamp(0.2, 10.)).min(max_step);
            rescale(&mut d, q, next / h);
            h = next;
            run = 0;
        }
    }
    Ok(sol)
}
