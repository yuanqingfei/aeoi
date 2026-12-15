//! Piecewise-cubic interpolation kernel: pchip slopes (Fritsch–Butland, scipy PchipInterpolator = MATLAB
//! pchip), makima slopes (Moler–Ionita modified Akima, MATLAB makima; v0.4.53), not-a-knot cubic spline slopes
//! (scipy CubicSpline = MATLAB spline) with a LAPACK dgtsv tridiagonal solve, Hermite coefficients in scipy PPoly
//! order, and interval search. Shared by interp1, spline and interp2 (spec 11.5 RI-1). v0.4.48: clamped (complete)
//! spline slopes, derivatives of a piece, the residual checks of interp1 (moved here unchanged), and Keys cubic
//! convolution (MATLAB interp2 'cubic').

/// LAPACK dgtsv (tridiagonal, partial pivoting), single right-hand side. dl, d, du are overwritten.
pub fn gtsv(mut dl: Vec<f64>, mut d: Vec<f64>, mut du: Vec<f64>, mut b: Vec<f64>) -> Option<Vec<f64>> {
    let n = d.len();
    if n == 1 {
        return if d[0] == 0.0 { None } else { Some(vec![b[0] / d[0]]) };
    }
    for i in 0..n - 1 {
        if d[i].abs() >= dl[i].abs() {
            if d[i] == 0.0 {
                return None;
            }
            let fact = dl[i] / d[i];
            d[i + 1] -= fact * du[i];
            b[i + 1] -= fact * b[i];
            dl[i] = 0.0;
        } else {
            let fact = d[i] / dl[i];
            d[i] = dl[i];
            let temp = d[i + 1];
            d[i + 1] = du[i] - fact * temp;
            if i < n - 2 {
                dl[i] = du[i + 1];
                du[i + 1] = -fact * dl[i];
            }
            du[i] = temp;
            let tb = b[i];
            b[i] = b[i + 1];
            b[i + 1] = tb - fact * b[i + 1];
        }
    }
    if d[n - 1] == 0.0 {
        return None;
    }
    // back substitution; after an interchange dl[i] holds the second superdiagonal (dgtsv)
    b[n - 1] /= d[n - 1];
    if n > 1 {
        b[n - 2] = (b[n - 2] - du[n - 2] * b[n - 1]) / d[n - 2];
    }
    for i in (0..n.saturating_sub(2)).rev() {
        b[i] = (b[i] - du[i] * b[i + 1] - dl[i] * b[i + 2]) / d[i];
    }
    Some(b)
}

/// Slopes for pchip (scipy PchipInterpolator._find_derivatives).
pub fn pchip_slopes(x: &[f64], y: &[f64]) -> Vec<f64> {
    let n = x.len();
    let h: Vec<f64> = (0..n - 1).map(|i| x[i + 1] - x[i]).collect();
    let m: Vec<f64> = (0..n - 1).map(|i| (y[i + 1] - y[i]) / h[i]).collect();
    if n == 2 {
        return vec![m[0], m[0]];
    }
    let sign = |v: f64| if v > 0.0 { 1.0 } else if v < 0.0 { -1.0 } else { 0.0 };
    let mut d = vec![0.0; n];
    for k in 1..n - 1 {
        let cond = sign(m[k]) != sign(m[k - 1]) || m[k] == 0.0 || m[k - 1] == 0.0;
        if !cond {
            let w1 = 2.0 * h[k] + h[k - 1];
            let w2 = h[k] + 2.0 * h[k - 1];
            let whmean = (w1 / m[k - 1] + w2 / m[k]) / (w1 + w2);
            d[k] = 1.0 / whmean;
        }
    }
    let edge = |h0: f64, h1: f64, m0: f64, m1: f64| {
        let dd = ((2.0 * h0 + h1) * m0 - h0 * m1) / (h0 + h1);
        if sign(dd) != sign(m0) {
            0.0
        } else if sign(m0) != sign(m1) && dd.abs() > 3.0 * m0.abs() {
            3.0 * m0
        } else {
            dd
        }
    };
    d[0] = edge(h[0], h[1], m[0], m[1]);
    d[n - 1] = edge(h[n - 2], h[n - 3], m[n - 2], m[n - 3]);
    d
}

/// Slopes for modified Akima cubic Hermite interpolation (Moler & Ionita 2019, MATLAB `makima`).
/// For n = 2, degenerates to the single secant slope [m_0, m_0]. For n ≥ 3, pads two virtual secant slopes on each
/// side by Akima's quadratic extrapolation (m_{-1} = 2m_0 − m_1, m_{-2} = 2m_{-1} − m_0, and symmetrically at the
/// right end), and forms weights w_1 = |m_{k+1} − m_k| + |m_{k+1} + m_k|/2, w_2 = |m_{k−1} − m_{k−2}| + |m_{k−1} + m_{k−2}|/2.
/// When w_1 + w_2 = 0 (all four surrounding slopes vanish), s_k = 0; otherwise s_k = (w_1/(w_1+w_2))·m_{k−1} + (w_2/(w_1+w_2))·m_k.
pub fn makima_slopes(x: &[f64], y: &[f64]) -> Vec<f64> {
    let n = x.len();
    if n == 2 {
        let m0 = (y[1] - y[0]) / (x[1] - x[0]);
        return vec![m0, m0];
    }
    let mut m = vec![0.0; n + 3];
    for k in 0..n - 1 {
        m[k + 2] = (y[k + 1] - y[k]) / (x[k + 1] - x[k]);
    }
    m[1] = 2.0 * m[2] - m[3];
    m[0] = 2.0 * m[1] - m[2];
    m[n + 1] = 2.0 * m[n] - m[n - 1];
    m[n + 2] = 2.0 * m[n + 1] - m[n];
    let mut d = vec![0.0; n];
    for k in 0..n {
        let w1 = (m[k + 3] - m[k + 2]).abs() + 0.5 * (m[k + 3] + m[k + 2]).abs();
        let w2 = (m[k + 1] - m[k]).abs() + 0.5 * (m[k + 1] + m[k]).abs();
        let w12 = w1 + w2;
        d[k] = if w12 == 0.0 { 0.0 } else { (w1 / w12) * m[k + 1] + (w2 / w12) * m[k + 2] };
    }
    d
}

/// Slopes of the not-a-knot cubic spline (scipy CubicSpline, bc_type = not-a-knot).
pub fn spline_slopes(x: &[f64], y: &[f64]) -> Option<Vec<f64>> {
    let n = x.len();
    let dx: Vec<f64> = (0..n - 1).map(|i| x[i + 1] - x[i]).collect();
    let slope: Vec<f64> = (0..n - 1).map(|i| (y[i + 1] - y[i]) / dx[i]).collect();
    if n == 2 {
        return Some(vec![slope[0], slope[0]]);
    }
    if n == 3 {
        // the parabola through the three points: 3×3 system solved by LU with partial pivoting
        let a = [1.0, 1.0, 0.0, dx[1], 2.0 * (dx[0] + dx[1]), dx[0], 0.0, 1.0, 1.0];
        let b = [2.0 * slope[0], 3.0 * (dx[0] * slope[1] + dx[1] * slope[0]), 2.0 * slope[1]];
        let lu = super::dense::lu_factor(&a, 3);
        if lu.zero_pivot.is_some() {
            return None;
        }
        return Some(lu.solve(&b));
    }
    let mut diag = vec![0.0; n];
    let mut upper = vec![0.0; n - 1]; // A[i, i+1]
    let mut lower = vec![0.0; n - 1]; // A[i+1, i]
    let mut b = vec![0.0; n];
    for i in 1..n - 1 {
        diag[i] = 2.0 * (dx[i - 1] + dx[i]);
        upper[i] = dx[i - 1];
        lower[i - 1] = dx[i];
        b[i] = 3.0 * (dx[i] * slope[i - 1] + dx[i - 1] * slope[i]);
    }
    // not-a-knot start
    diag[0] = dx[1];
    let d0 = x[2] - x[0];
    upper[0] = d0;
    b[0] = ((dx[0] + 2.0 * d0) * dx[1] * slope[0] + dx[0] * dx[0] * slope[1]) / d0;
    // not-a-knot end
    diag[n - 1] = dx[n - 3];
    let d1 = x[n - 1] - x[n - 3];
    lower[n - 2] = d1;
    b[n - 1] = (dx[n - 2] * dx[n - 2] * slope[n - 3] + (2.0 * d1 + dx[n - 2]) * dx[n - 3] * slope[n - 2]) / d1;
    gtsv(lower, diag, upper, b)
}

/// Slopes of the clamped ("complete") cubic spline with prescribed end slopes s0, sn (scipy CubicSpline
/// bc_type = ((1, s0), (1, sn)); MATLAB spline with y of length n + 2). Interior rows as for not-a-knot; the
/// first and last rows are identities. Works for every n ≥ 2 (n = 2: the Hermite cubic).
pub fn clamped_slopes(x: &[f64], y: &[f64], s0: f64, sn: f64) -> Option<Vec<f64>> {
    let n = x.len();
    let dx: Vec<f64> = (0..n - 1).map(|i| x[i + 1] - x[i]).collect();
    let slope: Vec<f64> = (0..n - 1).map(|i| (y[i + 1] - y[i]) / dx[i]).collect();
    let mut diag = vec![0.0; n];
    let mut upper = vec![0.0; n - 1];
    let mut lower = vec![0.0; n - 1];
    let mut b = vec![0.0; n];
    for i in 1..n - 1 {
        diag[i] = 2.0 * (dx[i - 1] + dx[i]);
        upper[i] = dx[i - 1];
        lower[i - 1] = dx[i];
        b[i] = 3.0 * (dx[i] * slope[i - 1] + dx[i - 1] * slope[i]);
    }
    diag[0] = 1.0;
    b[0] = s0;
    diag[n - 1] = 1.0;
    b[n - 1] = sn;
    gtsv(lower, diag, upper, b)
}

/// Cubic Hermite coefficients of piece i (scipy CubicHermiteSpline / PPoly order).
pub fn coeffs(x: &[f64], y: &[f64], s: &[f64], i: usize) -> [f64; 4] {
    let h = x[i + 1] - x[i];
    let m = (y[i + 1] - y[i]) / h;
    let t = (s[i] + s[i + 1] - 2.0 * m) / h;
    [t / h, (m - s[i]) / h - t, s[i], y[i]]
}
pub fn horner(c: &[f64; 4], d: f64) -> f64 {
    ((c[0] * d + c[1]) * d + c[2]) * d + c[3]
}

/// First derivative of a piece: (3c0·d + 2c1)·d + c2.
pub fn horner_d1(c: &[f64; 4], d: f64) -> f64 {
    (3.0 * c[0] * d + 2.0 * c[1]) * d + c[2]
}
/// Second derivative of a piece: 6c0·d + 2c1.
pub fn horner_d2(c: &[f64; 4], d: f64) -> f64 {
    6.0 * c[0] * d + 2.0 * c[1]
}

/// Largest relative mismatch of a piece at its right end (interp1 IP-5 `pieces_interpolate`):
/// |p_k(h_k) − y_{k+1}| / (|y_k| + |y_{k+1}| + (|s_k| + |s_{k+1}|)·h_k).
pub fn piece_end_rel(x: &[f64], y: &[f64], s: &[f64]) -> f64 {
    let n = x.len();
    let mut e = 0.0f64;
    for k in 0..n - 1 {
        let c = coeffs(x, y, s, k);
        let h = x[k + 1] - x[k];
        let scale = y[k].abs() + y[k + 1].abs() + (s[k].abs() + s[k + 1].abs()) * h;
        e = e.max((horner(&c, h) - y[k + 1]).abs() / scale.max(f64::MIN_POSITIVE));
    }
    e
}

/// Largest jump of the second derivative at interior knots relative to a global scale (interp1 IP-5
/// `spline_c2`): g = max(max|y|/max(h)², |6c0·h| + |2c1| of the left piece, |2c1| of the right piece).
pub fn c2_rel(x: &[f64], y: &[f64], s: &[f64]) -> f64 {
    let n = x.len();
    if n < 3 {
        return 0.0;
    }
    let hmax = (0..n - 1).map(|k| x[k + 1] - x[k]).fold(0.0, f64::max);
    let ymax = y.iter().fold(0.0f64, |m, v| m.max(v.abs()));
    let mut g = ymax / (hmax * hmax);
    let mut diffs = Vec::with_capacity(n - 2);
    for k in 1..n - 1 {
        let a = coeffs(x, y, s, k - 1);
        let b = coeffs(x, y, s, k);
        let h = x[k] - x[k - 1];
        let lhs = 6.0 * a[0] * h + 2.0 * a[1];
        let rhs = 2.0 * b[1];
        g = g.max((6.0 * a[0] * h).abs() + (2.0 * a[1]).abs()).max(rhs.abs());
        diffs.push((lhs - rhs).abs());
    }
    diffs.into_iter().fold(0.0f64, |m, d| m.max(d / g.max(f64::MIN_POSITIVE)))
}

/// Keys (1981) cubic convolution weights, a = −1/2, for the samples i−1, i, i+1, i+2 at t = (v − x_i)/h_i.
pub fn keys_weights(t: f64) -> [f64; 4] {
    let t2 = t * t;
    let t3 = t2 * t;
    [(-t3 + 2.0 * t2 - t) / 2.0, (3.0 * t3 - 5.0 * t2 + 2.0) / 2.0, (-3.0 * t3 + 4.0 * t2 + t) / 2.0, (t3 - t2) / 2.0]
}

/// Keys cubic convolution of n ≥ 3 samples f(0..n) in interval i at t. Missing neighbours at the ends are Keys'
/// boundary values f_{−1} = 3f_0 − 3f_1 + f_2 and f_n = 3f_{n−1} − 3f_{n−2} + f_{n−3} (exact for quadratics),
/// computed in that order. Sum order: ((w0·f_{i−1} + w1·f_i) + w2·f_{i+1}) + w3·f_{i+2}. The samples are read
/// through `f` so that a caller (interp2) evaluates only the rows it needs.
pub fn keys_eval_with(n: usize, i: usize, t: f64, f: impl Fn(usize) -> f64) -> f64 {
    let at = |j: isize| -> f64 {
        if j < 0 {
            3.0 * f(0) - 3.0 * f(1) + f(2)
        } else if j as usize >= n {
            3.0 * f(n - 1) - 3.0 * f(n - 2) + f(n - 3)
        } else {
            f(j as usize)
        }
    };
    let w = keys_weights(t);
    let i = i as isize;
    ((w[0] * at(i - 1) + w[1] * at(i)) + w[2] * at(i + 1)) + w[3] * at(i + 2)
}
pub fn keys_eval(f: &[f64], i: usize, t: f64) -> f64 {
    keys_eval_with(f.len(), i, t, |j| f[j])
}

/// Uniform spacing test for Keys cubic convolution: max |h_i − h̄| ≤ 64u·max(|x_0|, |x_{n−1}|, h̄),
/// h̄ = (x_{n−1} − x_0)/(n − 1). Returns the first offending interval, if any.
pub fn nonuniform_at(x: &[f64]) -> Option<usize> {
    let n = x.len();
    let hbar = (x[n - 1] - x[0]) / (n - 1) as f64;
    let tol = 64.0 * (f64::EPSILON / 2.0) * x[0].abs().max(x[n - 1].abs()).max(hbar);
    (0..n - 1).find(|&i| ((x[i + 1] - x[i]) - hbar).abs() > tol)
}

/// Index i with x[i] ≤ v < x[i+1], clamped to [0, n−2].
pub fn interval(x: &[f64], v: f64) -> usize {
    let n = x.len();
    let i = x.partition_point(|&t| t <= v);
    i.saturating_sub(1).min(n - 2)
}

/// Value of the cubic Hermite interpolant with slopes `s` at v (piece by `interval`, evaluated from x_i).
pub fn eval_cubic(x: &[f64], y: &[f64], s: &[f64], v: f64) -> f64 {
    let i = interval(x, v);
    horner(&coeffs(x, y, s, i), v - x[i])
}
