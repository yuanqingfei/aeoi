//! Linear least squares with a given design matrix: Householder QR, column-scaled rank test, corrected
//! semi-normal-equation refinement, backward error, condition and forward error estimates, and the quantities
//! regression statistics need (diag((VᵀV)⁻¹), hat diagonal). Moved unchanged out of polyfit (v0.4.50) so that
//! polyfit and regress run the same code (spec 11.5 RI-1); polyfit's results are bitwise unchanged.
use crate::kernels::dense::{at_r_dd, inv_norm1_estimate, norm2, qr_factor, residual_dd, Qr};

const U: f64 = f64::EPSILON / 2.0;
const MAX_REFINE: usize = 3;

pub struct LsFit {
    pub qr: Qr,
    /// column 2-norms D of the design matrix
    pub cn: Vec<f64>,
    pub p: Vec<f64>,
    /// residual y − V·p (compensated)
    pub r: Vec<f64>,
    pub rn: f64,
    /// backward error ‖Vsᵀr‖ / (‖Vs‖_F (‖r‖ + ‖Vs‖_F ‖D·p‖)), Vs = V·D⁻¹
    pub eta: f64,
    pub threshold: f64,
    /// Hager–Higham estimate of κ₁(R·D⁻¹)
    pub kappa1: f64,
    /// first-order bound on ‖D(p̂ − p)‖/‖D·p‖
    pub fwd: f64,
    pub refine_steps: usize,
}

/// Rank test failure: the first column j whose scaled diagonal |r_jj|/‖V[:, j]‖ ≤ max(m, c)·u·max_k |r_kk|/‖V[:, k]‖,
/// and the numerical rank.
pub struct RankDeficient {
    pub column: usize,
    pub rank: usize,
}

/// Fit V·p ≈ y, V row-major m×c (m ≥ c).
pub fn ls_fit(v: &[f64], m: usize, c: usize, y: &[f64]) -> Result<LsFit, RankDeficient> {
    let qr = qr_factor(v, m, c);
    // Column scaling D = diag(‖V[:, j]‖₂): rank test, condition and backward error are measured on
    // V·D⁻¹ (= R·D⁻¹ after QR), so they do not depend on the units of the columns.
    let cn: Vec<f64> = (0..c).map(|j| (0..m).map(|r| v[r * c + j] * v[r * c + j]).sum::<f64>().sqrt()).collect();
    let rs = |i: usize, j: usize| qr.r(i, j) / cn[j];
    let rmax = (0..c).map(|j| rs(j, j).abs()).fold(0.0, f64::max);
    let tol_rank = m.max(c) as f64 * U * rmax;
    if let Some(j) = (0..c).find(|&j| rs(j, j).abs() <= tol_rank) {
        let rank = (0..c).filter(|&j| rs(j, j).abs() > tol_rank).count();
        return Err(RankDeficient { column: j, rank });
    }
    let mut p = qr.solve_r(&qr.qt(y));
    // Corrected semi-normal equations (Björck): δ = R⁻¹R⁻ᵀ·(Vᵀr) with Vᵀr in compensated arithmetic,
    // at most MAX_REFINE steps while the correction keeps halving.
    let mut refine_steps = 0usize;
    let mut prev = f64::INFINITY;
    for _ in 0..MAX_REFINE {
        let r = residual_dd(v, m, c, &p, y);
        let delta = qr.solve_r(&qr.solve_rt(&at_r_dd(v, m, c, &r)));
        let dn = norm2(&delta.iter().zip(&cn).map(|(a, n)| a * n).collect::<Vec<_>>());
        let pn = norm2(&p.iter().zip(&cn).map(|(a, n)| a * n).collect::<Vec<_>>());
        if !dn.is_finite() || dn > prev / 2.0 {
            break;
        }
        for (pj, dj) in p.iter_mut().zip(&delta) {
            *pj += dj;
        }
        refine_steps += 1;
        prev = dn;
        if dn <= 2.0 * U * pn {
            break;
        }
    }
    let r = residual_dd(v, m, c, &p, y);
    let atr = at_r_dd(v, m, c, &r);
    // scaled quantities: Vs = V·D⁻¹ (‖Vs‖_F = sqrt(c)), ps = D·p, Vsᵀr = D⁻¹·Vᵀr
    let vfro = (c as f64).sqrt();
    let atr_s: Vec<f64> = atr.iter().zip(&cn).map(|(a, n)| a / n).collect();
    let ps: Vec<f64> = p.iter().zip(&cn).map(|(a, n)| a * n).collect();
    let (rn, pn) = (norm2(&r), norm2(&ps));
    let eta = norm2(&atr_s) / (vfro * (rn + vfro * pn)).max(f64::MIN_POSITIVE);
    let threshold = 10.0 * m as f64 * U;
    // (R·D⁻¹)⁻¹ = D·R⁻¹ ; (R·D⁻¹)⁻ᵀ c = R⁻ᵀ·(D·c)
    let inv1 = inv_norm1_estimate(c, &|b| qr.solve_r(b).iter().zip(&cn).map(|(z, n)| z * n).collect(), &|b| qr.solve_rt(&b.iter().zip(&cn).map(|(z, n)| z * n).collect::<Vec<_>>()));
    let rnorm1 = (0..c).map(|j| (0..=j).map(|k| rs(k, j).abs()).sum::<f64>()).fold(0.0, f64::max);
    let kappa1 = rnorm1 * inv1;
    let fwd = eta * (2.0 * kappa1 + kappa1 * kappa1 * rn / (vfro * pn).max(f64::MIN_POSITIVE));
    Ok(LsFit { qr, cn, p, r, rn, eta, threshold, kappa1, fwd, refine_steps })
}

impl LsFit {
    /// diag((VᵀV)⁻¹)_j = ‖row j of R⁻¹‖², R⁻¹ built column by column.
    pub fn diag_inv_normal(&self) -> Vec<f64> {
        let c = self.p.len();
        let mut rowsq = vec![0.0f64; c];
        for col in 0..c {
            let mut e = vec![0.0; c];
            e[col] = 1.0;
            let z = self.qr.solve_r(&e);
            for (j, zj) in z.iter().enumerate() {
                rowsq[j] += zj * zj;
            }
        }
        rowsq
    }
    /// Hat diagonal h_i = ‖row i of the thin Q‖² (the leverage of observation i); Q e_j built column by column.
    pub fn hat_diag(&self, m: usize) -> Vec<f64> {
        let c = self.p.len();
        let mut h = vec![0.0f64; m];
        for col in 0..c {
            let mut e = vec![0.0; m];
            e[col] = 1.0;
            let q = self.qr.q_apply(&e);
            for (i, qi) in q.iter().enumerate() {
                h[i] += qi * qi;
            }
        }
        h
    }
}
