//! Shared numerical kernels (spec 11, RI-1). An operator that needs another operator's computation calls the
//! kernel that operator is built on — never a second implementation and never an outside library's equivalent.
pub mod cdense;
pub mod bmd;
pub mod dense;
pub mod eig;
pub mod spectral_check;
pub mod fft;
pub mod filter;
pub mod lp;
pub mod milp;
pub mod logm;
pub mod qp;
pub mod qz;
pub mod schur;
pub mod nalg;
pub mod svd;
pub mod sum;
pub mod stats;
pub mod lsq;
pub mod bracket;
pub mod bvp;
pub mod newton;
pub mod quad;
pub mod rk;
pub mod parabolic;
pub mod stiff;
pub mod spline;
pub mod riccati;
pub mod freqresp;
pub mod timeresp;
pub mod iir;
pub mod ellipfn;
pub mod window;
pub mod diff;
pub mod peaks;
pub mod conv;
pub mod linreg;
pub mod dist;
pub mod quasi;
pub mod delaunay;

// Connected components under simultaneous row/column permutation.
// Even one nonzero in either direction joins the two indices.
fn diagonal_blocks(a: &[f64], n: usize) -> Option<Vec<Vec<usize>>> {
    let mut seen = vec![false; n];
    let mut blocks = Vec::new();
    for i in 0..n {
        if seen[i] {
            continue;
        }
        seen[i] = true;
        let mut block = vec![i];
        let mut next = 0;
        while next < block.len() {
            let row = block[next];
            for j in 0..n {
                if !seen[j] && (a[row * n + j] != 0. || a[j * n + row] != 0.) {
                    seen[j] = true;
                    block.push(j);
                }
            }
            next += 1;
        }
        blocks.push(block);
    }
    (blocks.len() > 1).then_some(blocks)
}

/// One bounded escalation per assessment. The default keeps the original
/// single-pass API available to callers with the smaller work budget.
#[derive(Default)]
pub struct AccuracyReview {
    enabled: bool,
    budget: Option<(u64, usize)>,
    trigger: Option<&'static str>,
    pub(super) system_rank: Option<usize>,
    block_proof: bool,
    sturm_proof: bool,
    root_proof: Option<&'static str>,
}

impl AccuracyReview {
    pub fn automatic() -> Self {
        Self { enabled: true, ..Self::default() }
    }

    /// Rank of the stored matrix, available even if the retained rank differs.
    pub fn system_rank(&self) -> Option<usize> {
        self.system_rank
    }

    pub fn block_proof(&self) -> bool {
        self.block_proof
    }

    /// Exact tridiagonal Sturm counts certified the eigenvalue comparison.
    pub fn sturm_proof(&self) -> bool {
        self.sturm_proof
    }

    /// Additional certificate for polynomial roots.
    pub fn root_proof(&self) -> Option<&'static str> {
        self.root_proof
    }

    pub fn trigger(&self) -> Option<&'static str> {
        self.trigger
    }

    fn escalate(&mut self, reason: &'static str) -> bool {
        if !self.enabled || self.trigger.is_some() {
            return false;
        }
        self.trigger = Some(reason);
        true
    }

    pub const WORK_LIMIT: u64 = 1_500_000;
    pub const SIZE_LIMIT: usize = 128;

    /// (scaled work estimate, bit span). None on the original <=24 path
    /// and on a hard size stop, which never scans input values.
    pub fn budget(&self) -> Option<(u64, usize)> {
        self.budget
    }

    // Scores are deterministic work proxies, not elapsed-time limits. Lazy
    // evaluation ensures dimension products are bounded even on 32-bit hosts.
    fn admit(
        &mut self,
        size: usize,
        reason: &'static str,
        work: impl FnOnce() -> usize,
        values: impl Iterator<Item = f64>,
    ) -> Result<(), &'static str> {
        if size <= 24 || !self.enabled {
            return self.check_size(size, reason);
        }
        self.charge(size, reason, work, values)?;
        if self.escalate(reason) { Ok(()) } else { Err(reason) }
    }

    // Charge the budget at every size. Used directly when exact arithmetic produces a solution,
    // where even a small system with a huge bit span must be bounded before elimination starts.
    fn charge(
        &mut self,
        size: usize,
        reason: &'static str,
        work: impl FnOnce() -> usize,
        values: impl Iterator<Item = f64>,
    ) -> Result<(), &'static str> {
        if size > Self::SIZE_LIMIT {
            return Err(reason);
        }
        // Width of integer words after clearing binary denominators, including
        // a unit entry for identity matrices and implicit monic coefficients.
        let (mut low, mut high) = (0i32, 0i32);
        for x in values {
            if !x.is_finite() { return Err("non_finite"); }
            if x == 0. { continue; }
            let bits = x.to_bits();
            let exp = ((bits >> 52) & 2047) as i32;
            let sig = (bits & ((1u64 << 52) - 1)) | (u64::from(exp != 0) << 52);
            let shift = exp.max(1) - 1075;
            low = low.min(shift + sig.trailing_zeros() as i32);
            high = high.max(shift + 63 - sig.leading_zeros() as i32);
        }
        let span = (high - low + 1) as usize;
        let cost = work() as u64 * ((span as u64 + 127) / 128).pow(2);
        self.budget = Some((cost, span));
        if cost > Self::WORK_LIMIT { return Err("work_budget"); }
        Ok(())
    }

    fn check_size(&mut self, size: usize, reason: &'static str) -> Result<(), &'static str> {
        if size <= 16 || (size <= 24 && self.escalate(reason)) {
            Ok(())
        } else {
            Err(reason)
        }
    }
}
