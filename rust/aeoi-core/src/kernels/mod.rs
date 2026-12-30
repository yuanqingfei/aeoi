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

/// One bounded escalation per assessment. The default keeps the original
/// single-pass API available to callers with the smaller work budget.
#[derive(Default)]
pub struct AccuracyReview {
    enabled: bool,
    trigger: Option<&'static str>,
    pub(super) system_rank: Option<usize>,
}

impl AccuracyReview {
    pub fn automatic() -> Self {
        Self { enabled: true, ..Self::default() }
    }

    /// Rank of the stored matrix, available even if the retained rank differs.
    pub fn system_rank(&self) -> Option<usize> {
        self.system_rank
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

    fn check_size(&mut self, size: usize, reason: &'static str) -> Result<(), &'static str> {
        if size <= 16 || (size <= 24 && self.escalate(reason)) {
            Ok(())
        } else {
            Err(reason)
        }
    }
}
