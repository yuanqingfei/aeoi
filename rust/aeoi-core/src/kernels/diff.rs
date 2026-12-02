//! kernels::diff — finite differences of sampled data (spec 10.66 GR-3; calculus.diff.gradient).
//! MATLAB gradient's formulas: one-sided first differences at the two ends, central differences inside
//! (second order on a uniform grid, first order on non-uniform coordinates). The f64 operation order
//! is normative (GR-3) so that independent implementations agree bit for bit.

/// Sample positions along one direction: explicit coordinates or a uniform step.
#[derive(Clone, Debug)]
pub enum Spacing {
    Coords(Vec<f64>),
    Step(f64),
}

/// Derivative of one line of samples `v` (length n) with the given spacing.
/// n = 1 → 0 (MATLAB); ends: (v[1] − v[0]) / h0 and (v[n−1] − v[n−2]) / h_{n−2};
/// inside: (v[i+1] − v[i−1]) / (x[i+1] − x[i−1]), or / (2·dx) on a uniform step (2·dx is exact).
pub fn diff_line(v: &[f64], s: &Spacing) -> Vec<f64> {
    let n = v.len();
    let mut g = vec![0.0; n];
    if n < 2 {
        return g;
    }
    match s {
        Spacing::Step(h) => {
            g[0] = (v[1] - v[0]) / h;
            g[n - 1] = (v[n - 1] - v[n - 2]) / h;
            let h2 = 2.0 * h;
            for i in 1..n - 1 {
                g[i] = (v[i + 1] - v[i - 1]) / h2;
            }
        }
        Spacing::Coords(x) => {
            g[0] = (v[1] - v[0]) / (x[1] - x[0]);
            g[n - 1] = (v[n - 1] - v[n - 2]) / (x[n - 1] - x[n - 2]);
            for i in 1..n - 1 {
                g[i] = (v[i + 1] - v[i - 1]) / (x[i + 1] - x[i - 1]);
            }
        }
    }
    g
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn quadratic() {
        assert_eq!(diff_line(&[1.0, 4.0, 9.0, 16.0], &Spacing::Step(1.0)), vec![3.0, 4.0, 6.0, 7.0]);
        assert_eq!(diff_line(&[0.0, 1.0, 4.0], &Spacing::Coords(vec![0.0, 1.0, 2.0])), vec![1.0, 2.0, 3.0]);
        assert_eq!(diff_line(&[5.0], &Spacing::Step(0.1)), vec![0.0]);
    }
}
