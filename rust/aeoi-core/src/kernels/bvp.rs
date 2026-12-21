//! Fourth-order three-stage Lobatto IIIA collocation with cubic Hermite defect control.
use super::{
    dense::{inv_norm1_estimate, lu_factor, norm1, norm_inf},
    newton::dogleg,
};
use crate::error::OpError;
type Eval<'a> = dyn Fn(f64, &[f64]) -> (Vec<f64>, Vec<f64>) + 'a;
pub const LIMIT: usize = 512;
pub struct Solution {
    pub x: Vec<f64>,
    pub y: Vec<f64>,
    pub slopes: Vec<f64>,
    pub iterations: usize,
    pub defect: f64,
    pub boundary: f64,
    pub rcond: f64,
}
fn fail(msg: &str) -> OpError {
    OpError::new(
        "E.NUMERICAL.NO_CONVERGENCE",
        msg,
        "检查边界条件的独立性、初猜和容差。",
    )
    .path("/guess")
}
fn cubic(y: &[f64], z: &[f64], u: &[f64], v: &[f64], h: f64, t: f64) -> (Vec<f64>, Vec<f64>) {
    (0..y.len())
        .map(|i| {
            let d = (z[i] - y[i]) / h;
            let a = 3. * d - 2. * u[i] - v[i];
            let b = u[i] + v[i] - 2. * d;
            (
                y[i] + h * t * (u[i] + t * (a + t * b)),
                u[i] + t * (2. * a + t * 3. * b),
            )
        })
        .unzip()
}
/// Boundary callback gets [left,right] and returns residuals with row-major gradients.
pub fn solve(
    mut x: Vec<f64>,
    mut y: Vec<f64>,
    n: usize,
    tol: f64,
    f: &Eval,
    bc: &Eval,
    check: &dyn Fn() -> Result<(), OpError>,
) -> Result<Solution, OpError> {
    let mut iterations = 0;
    loop {
        check()?;
        let size = y.len();
        let mut system = |w: &[f64]| {
            let mut r = vec![0.; size];
            let mut j = vec![0.; size * size];
            let (g, b) = bc(0., &[&w[..n], &w[size - n..]].concat());
            r[..n].copy_from_slice(&g);
            for i in 0..n {
                for k in 0..n {
                    j[i * size + k] = b[i * 2 * n + k];
                    j[(i + 1) * size - n + k] = b[i * 2 * n + n + k];
                }
            }
            let nodes: Vec<_> = x.iter().zip(w.chunks(n)).map(|(&t, s)| f(t, s)).collect();
            for q in 0..x.len() - 1 {
                let h = x[q + 1] - x[q];
                let l = q * n;
                let a = &w[l..l + n];
                let z = &w[l + n..l + 2 * n];
                let (u, ju) = &nodes[q];
                let (v, jv) = &nodes[q + 1];
                let mid: Vec<_> = (0..n)
                    .map(|i| a[i] + 0.5 * (z[i] - a[i]) + h / 8. * (u[i] - v[i]))
                    .collect();
                let (m, jm) = f(x[q] + h / 2., &mid);
                for i in 0..n {
                    let row = l + n + i;
                    r[row] = z[i] - a[i] - h / 6. * (u[i] + 4. * m[i] + v[i]);
                    for (offset, sign, grad) in [(0, -1., ju), (n, 1., jv)] {
                        for k in 0..n {
                            // Chain rule through the eliminated midpoint.
                            let dm = 0.5 * jm[i * n + k]
                                - sign * h / 8.
                                    * (0..n).map(|c| jm[i * n + c] * grad[c * n + k]).sum::<f64>();
                            j[row * size + l + offset + k] = sign * ((i == k) as u8 as f64)
                                - h / 6. * (grad[i * n + k] + 4. * dm);
                        }
                    }
                }
            }
            (r, j)
        };
        let (r, j) = system(&y);
        if !r.iter().chain(&j).all(|a| a.is_finite()) {
            return Err(fail("初猜处表达式或导数非有限。"));
        }
        let sol = dogleg(&mut system, y, r, j, 40, check)?;
        iterations += sol.iters;
        let boundary = norm_inf(&sol.f[..n]);
        let lu = lu_factor(&sol.j, size);
        if boundary > tol || norm_inf(&sol.f) > tol || lu.zero_pivot.is_some() {
            return Err(fail("配置方程残差超限或雅可比奇异。"));
        }
        y = sol.x;
        let slopes: Vec<_> = x
            .iter()
            .zip(y.chunks(n))
            .flat_map(|(&t, s)| f(t, s).0)
            .collect();
        let mut xx = vec![x[0]];
        let mut yy = y[..n].to_vec();
        let mut defect = 0.0_f64;
        for q in 0..x.len() - 1 {
            check()?;
            let h = x[q + 1] - x[q];
            let l = q * n;
            let interp = |t| {
                cubic(
                    &y[l..l + n],
                    &y[l + n..l + 2 * n],
                    &slopes[l..l + n],
                    &slopes[l + n..l + 2 * n],
                    h,
                    t,
                )
            };
            let mut err = 0.0_f64;
            // The quarter grid alone aliases e.g. 1-cos(8*pi*x). Add the two
            // off-centre interior nodes of the five-point Gauss-Lobatto rule.
            let offset = (3.0_f64 / 7.0).sqrt();
            for t in [(1. - offset) / 2., 0.25, 0.5, 0.75, (1. + offset) / 2.] {
                let (s, d) = interp(t);
                let rhs = f(x[q] + t * h, &s).0;
                for i in 0..n {
                    let e = (d[i] - rhs[i]).abs() / (1. + rhs[i].abs());
                    if !e.is_finite() || !s[i].is_finite() {
                        return Err(fail("区间内部表达式或残差非有限。"));
                    }
                    err = err.max(e);
                }
            }
            defect = defect.max(err);
            if err > tol {
                let mid = x[q] + h / 2.;
                if mid <= x[q] || mid >= x[q + 1] {
                    return Err(fail("网格已达到浮点分辨率。"));
                }
                xx.push(mid);
                yy.extend(interp(0.5).0);
            }
            xx.push(x[q + 1]);
            yy.extend_from_slice(&y[l + n..l + 2 * n]);
        }
        if defect <= tol {
            // Reuse the pivot check's LU for a 1-norm estimate on the accepted mesh.
            let inverse = inv_norm1_estimate(size, &|b| lu.solve(b), &|b| lu.solve_t(b));
            let condition = norm1(&sol.j, size, size) * inverse;
            let rcond = if condition.is_finite() && condition > 0. {
                condition.recip().min(1.)
            } else {
                0.
            };
            return Ok(Solution {
                rcond,
                x,
                y,
                slopes,
                iterations,
                defect,
                boundary,
            });
        }
        if yy.len() > LIMIT {
            return Err(fail("细分网格将超过 512 个标量未知量。"));
        }
        x = xx;
        y = yy;
    }
}
