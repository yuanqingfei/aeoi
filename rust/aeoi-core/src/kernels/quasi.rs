//! Quasi-Newton minimisation (v0.4.50, fminunc): BFGS on the inverse Hessian with a line search that satisfies
//! the strong Wolfe conditions (Nocedal–Wright 2006, Algorithms 3.5/3.6 and 6.1; c1 = 1e-4, c2 = 0.9). The caller
//! supplies f and its gradient (fminunc: forward-mode automatic differentiation). Deterministic: no randomness,
//! fixed operation order. Later users: fminunc's alternatives and any smooth unconstrained subproblem (RI-1).
//!
//! H₀ = I; the first step length is min(1, 1/‖g₀‖∞); before the first update H is rescaled to (yᵀs / yᵀy)·I
//! (N–W eq. 6.20). The update is skipped when yᵀs ≤ 0 (cannot happen after a strong-Wolfe step in exact
//! arithmetic). A non-descent direction resets H to I.
use crate::error::OpError;

const C1: f64 = 1e-4;
const C2: f64 = 0.9;

pub struct Opts {
    /// stop when ‖g‖∞ ≤ tol_opt·max(1, ‖g₀‖∞)
    pub tol_opt: f64,
    /// stop when ‖Δx‖∞ ≤ tol_x·(1 + ‖x‖∞)
    pub tol_x: f64,
    pub max_iter: usize,
    pub max_evals: usize,
    /// stop with `Fail::BelowLimit` when f falls below this (MATLAB ObjectiveLimit, −1e20)
    pub f_limit: f64,
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Reason {
    /// first-order optimality reached
    Gradient,
    /// the step became smaller than the step tolerance (gradient criterion not met)
    Step,
}

pub struct Out {
    pub x: Vec<f64>,
    pub f: f64,
    pub g: Vec<f64>,
    pub g0_inf: f64,
    pub iters: usize,
    pub evals: usize,
    pub reason: Reason,
}

pub enum Fail {
    /// f or ∇f not finite at the start point
    NonFiniteStart,
    MaxIter(Box<Out>),
    MaxEvals(Box<Out>),
    /// no step along the search direction gives sufficient decrease
    LineSearch(Box<Out>),
    /// f fell below `f_limit`: the problem is taken to be unbounded below
    BelowLimit(Box<Out>),
    Abort(OpError),
}

fn inf_norm(v: &[f64]) -> f64 {
    v.iter().fold(0.0f64, |m, x| m.max(x.abs()))
}
fn dot(a: &[f64], b: &[f64]) -> f64 {
    a.iter().zip(b).map(|(x, y)| x * y).sum()
}

/// Minimiser of the cubic interpolating φ, φ′ at a and b (N–W eq. 3.59), or None when it does not exist.
fn cubic_min(a: f64, fa: f64, da: f64, b: f64, fb: f64, db: f64) -> Option<f64> {
    let d1 = da + db - 3.0 * (fa - fb) / (a - b);
    let disc = d1 * d1 - da * db;
    if !(disc >= 0.0) {
        return None;
    }
    let d2 = (b - a).signum() * disc.sqrt();
    let t = b - (b - a) * (db + d2 - d1) / (db - da + 2.0 * d2);
    if t.is_finite() { Some(t) } else { None }
}

struct Pt {
    a: f64,
    f: f64,
    d: f64,
    x: Vec<f64>,
    g: Vec<f64>,
}

/// Strong-Wolfe line search along p from (x, f0, g0). Returns the accepted point, or the best point with
/// sufficient decrease seen (None if there is none). The expansion phase doubles the step while f keeps
/// decreasing steeply, and stops at once below `f_limit`.
#[allow(clippy::too_many_arguments)]
fn wolfe(fg: &mut dyn FnMut(&[f64]) -> (f64, Vec<f64>), x: &[f64], f0: f64, g0: &[f64], p: &[f64], a0: f64, evals: &mut usize, max_evals: usize, f_limit: f64) -> Option<Pt> {
    let d0 = dot(g0, p);
    let mut eval = |a: f64, evals: &mut usize| -> Pt {
        let xa: Vec<f64> = x.iter().zip(p).map(|(xi, pi)| xi + a * pi).collect();
        let (f, g) = fg(&xa);
        *evals += 1;
        let d = dot(&g, p);
        Pt { a, f, d, x: xa, g }
    };
    let armijo = |q: &Pt| q.f <= f0 + C1 * q.a * d0;
    let curv = |q: &Pt| q.d.abs() <= -C2 * d0;
    let mut best: Option<Pt> = None;
    let keep = |best: &mut Option<Pt>, q: &Pt| {
        if q.f.is_finite() && q.d.is_finite() && armijo(q) && best.as_ref().map_or(true, |b| q.f < b.f) {
            *best = Some(Pt { a: q.a, f: q.f, d: q.d, x: q.x.clone(), g: q.g.clone() });
        }
    };
    let mut prev = Pt { a: 0.0, f: f0, d: d0, x: x.to_vec(), g: g0.to_vec() };
    let mut a = a0;
    let (mut lo, mut hi);
    let mut i = 0;
    loop {
        if *evals >= max_evals {
            return best;
        }
        let q = eval(a, evals);
        if !(q.f.is_finite() && q.d.is_finite()) {
            // step into a region where f is not finite: shrink towards the last good point
            a = prev.a + (a - prev.a) / 4.0;
            i += 1;
            if i > 60 {
                return best;
            }
            continue;
        }
        keep(&mut best, &q);
        if q.f < f_limit {
            // below the objective limit: stop here, the caller reports an unbounded problem
            return Some(q);
        }
        if !armijo(&q) || (i > 0 && q.f >= prev.f) {
            lo = prev;
            hi = q;
            break;
        }
        if curv(&q) {
            return Some(q);
        }
        if q.d >= 0.0 {
            lo = q;
            hi = prev;
            break;
        }
        prev = q;
        a *= 2.0;
        i += 1;
        if i > 1100 || !a.is_finite() {
            return best;
        }
    }
    // zoom (N–W Alg. 3.6) with safeguarded cubic interpolation
    for _ in 0..40 {
        if *evals >= max_evals {
            return best;
        }
        let (l, h) = (lo.a.min(hi.a), lo.a.max(hi.a));
        let w = h - l;
        let mut t = cubic_min(lo.a, lo.f, lo.d, hi.a, hi.f, hi.d).unwrap_or(l + w / 2.0);
        if !(t > l + 0.1 * w && t < h - 0.1 * w) {
            t = l + w / 2.0;
        }
        if w <= f64::EPSILON * h.abs() {
            return best;
        }
        let q = eval(t, evals);
        if !(q.f.is_finite() && q.d.is_finite()) {
            hi = q;
            continue;
        }
        keep(&mut best, &q);
        if !armijo(&q) || q.f >= lo.f {
            hi = q;
        } else {
            if curv(&q) {
                return Some(q);
            }
            if q.d * (hi.a - lo.a) >= 0.0 {
                hi = lo;
            }
            lo = q;
        }
    }
    best
}

/// BFGS from x0. `check` is called once per iteration.
pub fn bfgs(fg: &mut dyn FnMut(&[f64]) -> (f64, Vec<f64>), x0: &[f64], o: &Opts, check: &dyn Fn() -> Result<(), OpError>) -> Result<Out, Fail> {
    let n = x0.len();
    let (mut f, mut g) = fg(x0);
    let mut evals = 1usize;
    if !(f.is_finite() && g.iter().all(|v| v.is_finite())) {
        return Err(Fail::NonFiniteStart);
    }
    let g0_inf = inf_norm(&g);
    let tolg = o.tol_opt * g0_inf.max(1.0);
    let mut x = x0.to_vec();
    let mut h = vec![0.0; n * n];
    for k in 0..n {
        h[k * n + k] = 1.0;
    }
    let mut iters = 0usize;
    let out = |x: &[f64], f: f64, g: &[f64], iters, evals, reason| Out { x: x.to_vec(), f, g: g.to_vec(), g0_inf, iters, evals, reason };
    loop {
        if inf_norm(&g) <= tolg {
            return Ok(out(&x, f, &g, iters, evals, Reason::Gradient));
        }
        if iters >= o.max_iter {
            return Err(Fail::MaxIter(Box::new(out(&x, f, &g, iters, evals, Reason::Step))));
        }
        if evals >= o.max_evals {
            return Err(Fail::MaxEvals(Box::new(out(&x, f, &g, iters, evals, Reason::Step))));
        }
        check().map_err(Fail::Abort)?;
        let mut p: Vec<f64> = (0..n).map(|i| -(0..n).map(|j| h[i * n + j] * g[j]).sum::<f64>()).collect();
        if !(dot(&p, &g) < 0.0) {
            for i in 0..n {
                for j in 0..n {
                    h[i * n + j] = if i == j { 1.0 } else { 0.0 };
                }
            }
            p = g.iter().map(|v| -v).collect();
        }
        let a0 = if iters == 0 { (1.0 / inf_norm(&g)).min(1.0) } else { 1.0 };
        let q = match wolfe(fg, &x, f, &g, &p, a0, &mut evals, o.max_evals, o.f_limit) {
            Some(q) => q,
            None => {
                if evals >= o.max_evals {
                    return Err(Fail::MaxEvals(Box::new(out(&x, f, &g, iters, evals, Reason::Step))));
                }
                return Err(Fail::LineSearch(Box::new(out(&x, f, &g, iters, evals, Reason::Step))));
            }
        };
        let s: Vec<f64> = q.x.iter().zip(&x).map(|(a, b)| a - b).collect();
        let y: Vec<f64> = q.g.iter().zip(&g).map(|(a, b)| a - b).collect();
        let step_small = inf_norm(&s) <= o.tol_x * (1.0 + inf_norm(&x));
        let ys = dot(&y, &s);
        if ys > 0.0 {
            if iters == 0 {
                let sc = ys / dot(&y, &y);
                for v in h.iter_mut() {
                    *v *= sc;
                }
            }
            // H ← H − ρ(s·(Hy)ᵀ + (Hy)·sᵀ) + (ρ²·yᵀHy + ρ)·s·sᵀ
            let rho = 1.0 / ys;
            let hy: Vec<f64> = (0..n).map(|i| (0..n).map(|j| h[i * n + j] * y[j]).sum::<f64>()).collect();
            let yhy = dot(&y, &hy);
            let c = rho * rho * yhy + rho;
            for i in 0..n {
                for j in 0..n {
                    h[i * n + j] += -rho * (s[i] * hy[j] + hy[i] * s[j]) + c * s[i] * s[j];
                }
            }
        }
        x = q.x;
        f = q.f;
        g = q.g;
        iters += 1;
        if f < o.f_limit {
            return Err(Fail::BelowLimit(Box::new(out(&x, f, &g, iters, evals, Reason::Step))));
        }
        if step_small && inf_norm(&g) > tolg {
            return Ok(out(&x, f, &g, iters, evals, Reason::Step));
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rosenbrock() {
        let mut fg = |x: &[f64]| {
            let (a, b) = (x[0], x[1]);
            let f = 100.0 * (b - a * a).powi(2) + (1.0 - a).powi(2);
            (f, vec![-400.0 * a * (b - a * a) - 2.0 * (1.0 - a), 200.0 * (b - a * a)])
        };
        let o = Opts { tol_opt: 1e-10, tol_x: 1e-14, max_iter: 400, max_evals: 2000, f_limit: -1e20 };
        let r = bfgs(&mut fg, &[-1.2, 1.0], &o, &|| Ok(())).ok().unwrap();
        assert_eq!(r.reason, Reason::Gradient);
        assert!((r.x[0] - 1.0).abs() < 1e-8 && (r.x[1] - 1.0).abs() < 1e-8, "{:?} after {} iterations", r.x, r.iters);
    }
}
