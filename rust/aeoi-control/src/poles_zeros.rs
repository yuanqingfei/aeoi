//! control.lti.poles_zeros — poles, zeros, DC gain, damping (spec 10.5).
use crate::check_states;
use aeoi_core::accuracy::spectral_assessment;
use aeoi_core::error::{OpError, Warning};
use aeoi_core::kernels::spectral_check::{review_roots, review_spectrum};
use aeoi_core::kernels::AccuracyReview;
use aeoi_core::linalg::sort_poles;
use aeoi_core::lti::{eigenvalues, parse_lti, Lti, C64};
use aeoi_core::matrix::{complex_vector, dense_real, dense_real_nd};
use aeoi_core::poly::roots;
use aeoi_core::sysalg::invariant_zeros;
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use nalgebra::DMatrix;
use serde_json::{json, Value};

operator_struct!(PolesZeros, "control.lti.poles_zeros");

pub struct PzInput {
    pub sys: Lti,
    pub dcgain: bool,
    /// PZ-1: optional relative target for /poles only.
    pub target: Option<f64>,
}

/// PZ-1. The reference is the stored binary64 denominator (SISO tf) or A (ss), never a derived realization.
fn assess_poles(sys: &Lti, poles: &[C64], target: f64) -> Value {
    let mut review = AccuracyReview::automatic();
    let check = match sys {
        _ if poles.is_empty() => Err("no_poles"),
        Lti::Tf { den, .. } if den.len() * den[0].len() == 1 => {
            let p = &den[0][0];
            let lead = p.iter().take_while(|c| **c == 0.0).count();
            review_roots(&p[lead..], poles, target, &mut review)
        }
        Lti::Ss { a, .. } => {
            let n = a.nrows();
            let rows: Vec<f64> = (0..n * n).map(|k| a[(k / n, k % n)]).collect();
            review_spectrum(&rows, n, n, poles, false, target, &mut review)
        }
        // zpk poles are inputs; MIMO tf poles depend on the chosen realization.
        _ => Err("unsupported_representation"),
    };
    spectral_assessment("/poles", target, check, &review)
}

impl Operator for PolesZeros {
    type Input = PzInput;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(PzInput, Vec<Warning>), OpError> {
        let mut w = Vec::new();
        let sys = parse_lti(&args["system"], "/system", host, &mut w, self.meta.max_dense("/system/A"))?;
        if let Lti::Ss { a, .. } = &sys {
            check_states(&self.meta, a.nrows(), "/system/A")?;
        }
        Ok((PzInput { sys, dcgain: args.get("dcgain").and_then(|x| x.as_bool()).unwrap_or(true), target: args["target_relative_error"].as_f64() }, w))
    }
    fn execute(&self, inp: PzInput, ctx: &ExecCtx) -> Result<Output, OpError> {
        let mut warnings = Vec::new();
        let ts = inp.sys.ts();
        let (ny, nu) = inp.sys.dims();
        let degenerate = || OpError::new("E.DOMAIN.DEGENERATE_SYSTEM", "Rosenbrock 系统矩阵不是满法秩（例如某输出恒为零或输入全部不起作用），此时每个复数都是“零点”，零点无定义。", "检查 B、C、D 中是否有全零行/列；去掉恒零通道后再求零点。").path("/system");
        let mut zinfo = None;
        let (mut poles, mut zeros, zdef) = match &inp.sys {
            Lti::Tf { num: n, den, .. } if ny * nu == 1 => (roots(&den[0][0]), roots(&n[0][0]), "polynomial_roots"),
            Lti::Zpk { z, p, .. } => (p.clone(), z.clone(), "polynomial_roots"),
            _ => {
                let ss = inp.sys.to_ss();
                if matches!(inp.sys, Lti::Tf { .. }) {
                    warnings.push(Warning::new("W.DOMAIN.NONMINIMAL_REALIZATION", "MIMO tf 的极点取各元素分母根的并集（块对角实现，非最小），零点为该实现的不变零点（可能包含与极点对消的解耦零点）。").path("/system"));
                }
                let (z, info) = invariant_zeros(&ss).map_err(|_| degenerate())?;
                zinfo = Some(info);
                (eigenvalues(&ss.a), z, "invariant_zeros")
            }
        };
        sort_poles(&mut poles);
        sort_poles(&mut zeros);
        if let Some(i) = &zinfo {
            if i.cond_d_reduced > 1e10 {
                warnings.push(Warning::new("W.NUMERICAL.ILL_CONDITIONED", format!("零点计算中约化后的 D_r 条件数 {:.2e} 偏大，零点精度可能下降。", i.cond_d_reduced)).path("/system"));
            }
        }
        // DC gain
        // DC gain: shared kernel (kernels::freqresp::dcgain, also control.lti.dcgain), spec D-2
        let mut dc_method = "none";
        let dc: Option<DMatrix<f64>> = if !inp.dcgain {
            None
        } else {
            let r = aeoi_core::kernels::freqresp::dcgain(&inp.sys);
            dc_method = r.method;
            Some(r.g)
        };
        if let Some(g) = &dc {
            warnings.extend(aeoi_core::kernels::freqresp::dc_warnings(g, ts));
        }
        // damping
        let (mut wn, mut zeta) = (Vec::new(), Vec::new());
        for p in &poles {
            let s = if ts > 0.0 { p.ln() / ts } else { *p };
            let w = s.norm();
            wn.push(w);
            zeta.push(if w == 0.0 { f64::NAN } else { -s.re / w });
        }
        ctx.check()?;
        let (stable, proof) = stability_review(&inp.sys, &poles, &mut warnings);
        ctx.check()?;
        let np = poles.len();
        let result = json!({
            "poles": complex_vector(&poles), "zeros": complex_vector(&zeros), "zero_definition": zdef,
            "dcgain": dc.as_ref().map(|g| json!({"unit": "1", "value": dense_real(g)})).unwrap_or(Value::Null),
            "natural_frequency": {"unit": "rad/s", "value": dense_real_nd(&[np], &wn)},
            "damping_ratio": dense_real_nd(&[np], &zeta),
            "stable": stable
        });
        let mut checks = json!({"stable": stable, "stability_proved": proof["proved"]});
        if let Some(g) = &dc {
            checks["dcgain_finite"] = json!(g.iter().all(|v| v.is_finite()));
        }
        let mut trust = json!({
            "convergence": {"applicable": false},
            "residual": Value::Null,
            "condition": {
                "stability": proof,
                "zero_reduction": zinfo.as_ref().map(|i| json!({"reduced_order": i.reduced_order, "rank_tolerance": i.rank_tolerance, "cond_D_reduced": num(i.cond_d_reduced)})).unwrap_or(Value::Null),
                "dcgain_method": dc_method,
                "max_pole_modulus": num(poles.iter().map(|p| p.norm()).fold(0.0, f64::max))
            },
            "error_estimate": {"basis": "未给出逐根误差界：特征值/多项式根对扰动的敏感度取决于（未计算的）特征向量条件数；重根的误差可达 O(u^{1/k})"},
            "checks": checks,
            "accuracy_grade": "B",
            "credentials": Value::Null
        });
        if let Some(target) = inp.target {
            ctx.check()?;
            trust["error_estimate"]["accuracy_assessment"] = assess_poles(&inp.sys, &poles, target);
            ctx.check()?;
        }
        Ok(Output { result, trust, warnings })
    }
}

pub(crate) fn stability_review(sys: &Lti, poles: &[C64], warnings: &mut Vec<Warning>) -> (bool, Value) {
    use aeoi_core::kernels::spectral_check::stability;
    let disc = sys.ts() > 0.;
    let rounded = poles.iter().all(|p| if disc { p.norm() < 1. } else { p.re < 0. });
    let mut radii = Vec::new();
    let method = if disc { "schur" } else { "routh" };
    let (source, test, exact) = match sys {
        Lti::Tf { den, .. } if den.len() == 1 && den[0].len() == 1 => {
            let p = aeoi_core::poly::strip(&den[0][0]);
            if p.len() == poles.len()+1 && !poles.is_empty() {
                radii = aeoi_core::poly::inclusion_radii(&p, poles).0;
            }
            ("denominator", method, stability::denominator(&p,disc))
        }
        Lti::Ss { a, .. } => {
            // Column-major storage reads as A^T, with identical characteristic polynomial.
            ("A", method, stability::matrix(a.as_slice(),a.nrows(),disc))
        }
        Lti::Zpk { p, .. } => ("stored_poles", "exact_comparison", stability::stored_poles(p,disc)),
        _ => ("realization", "none", Err("unsupported_representation")),
    };
    let stable = exact.unwrap_or(rounded);
    let near = poles.iter().enumerate().any(|(i,p)| {
        let r = p.norm();
        let gap = if disc { (r-1.).abs() } else { p.re.abs() };
        let bound = radii.get(i).copied().unwrap_or(0.);
        !bound.is_finite() || gap <= bound.max(64.*f64::EPSILON*r.max(1.))
    });
    let proof = json!({"source":source, "method":test, "proved":exact.is_ok(),
        "reason":exact.err(), "rounded_stable":rounded, "near_boundary":near,
        "corrected":stable!=rounded});
    if near || stable!=rounded {
        warnings.push(Warning::new("W.NUMERICAL.ILL_CONDITIONED",
            "极点接近稳定边界或浮点判断与证明不一致。请核对稳定余量及输入扰动，勿仅凭 stable 判断工程鲁棒性。")
            .path("/system").details(proof.clone()));
    }
    (stable,proof)
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::kernels::freqresp::zpk_dc;

    fn verdict(system: Value, poles: &[(f64, f64)], target: f64) -> Value {
        let sys = parse_lti(&system, "/system", &HostCtx::default(), &mut Vec::new(), 1000).ok().unwrap();
        let poles: Vec<C64> = poles.iter().map(|&(a, b)| C64::new(a, b)).collect();
        assess_poles(&sys, &poles, target)
    }

    #[test]
    fn pole_targets_use_the_stored_denominator_or_a() {
        // Leading zero stripped, integrator matched to an exact zero, order irrelevant.
        let tf = json!({"kind": "tf", "num": [1.0], "den": [0.0, 2.0, 6.0, 4.0, 0.0], "ts": 0.0});
        let a = verdict(tf.clone(), &[(0., 0.), (-2., 0.), (-1., 0.)], 0.);
        assert_eq!((&a["verdict"], &a["field"]), (&json!("satisfied"), &json!("/poles")));
        assert_eq!(verdict(tf.clone(), &[(-1e-300, 0.), (-2., 0.), (-1., 0.)], 0.5)["verdict"], "violated");
        assert_eq!(verdict(tf, &[(0., 0.), (-2.5, 0.), (-1., 0.)], 0.2)["verdict"], "violated");
        // A = [[0, 1], [-5, -2]] has poles -1 ± 2i. Conjugates are distinct entries.
        let m = |n: usize, d: &[f64]| json!({"dtype": "f64", "shape": [n, d.len() / n], "data": d});
        let ss = |a: &[f64]| json!({"kind": "ss", "A": m(2, a), "B": m(2, &[1., 1.]), "C": m(1, &[1., 1.]), "D": m(1, &[1.]), "ts": 0.0});
        assert_eq!(verdict(ss(&[0., 1., -5., -2.]), &[(-1., 2.), (-1., -2.)], 0.)["verdict"], "satisfied");
        assert_eq!(verdict(ss(&[0., 1., -5., -2.]), &[(-1., 2.), (-1., 2.)], 1e-3)["verdict"], "violated");
    }

    #[test]
    fn met_pole_target_does_not_certify_stability() {
        // PZ-2: exactly unstable by Routh (a*b < c), yet the rounded pair lands on the other side.
        let den = [1.0, 3.799163253375344, 2.849556806540946, 10.825931507815955];
        let tf = json!({"kind": "tf", "num": [1.0], "den": den, "ts": 0.0});
        let re = 7.6765e-18;
        for side in [-re, re] {
            let p = [(-3.799163253375344, 0.), (side, 1.6880630339359208), (side, -1.6880630339359208)];
            assert_eq!(verdict(tf.clone(), &p, 1e-15)["verdict"], "satisfied");
        }
    }

    #[test]
    fn pole_targets_abstain_with_a_reason() {
        let reason = |s: Value, p: &[(f64, f64)]| {
            let a = verdict(s, p, 1e-9);
            assert_eq!((&a["verdict"], &a["recommended_action"]), (&json!("inconclusive"), &json!("independent_verification")));
            a["reason"].as_str().unwrap().to_string()
        };
        assert_eq!(reason(json!({"kind": "tf", "num": [2.0], "den": [4.0], "ts": 0.0}), &[]), "no_poles");
        assert_eq!(reason(json!({"kind": "zpk", "z": [], "p": [[-1.0, 0.0]], "k": 1.0, "ts": 0.0}), &[(-1., 0.)]), "unsupported_representation");
        let mimo = json!({"kind": "tf", "num": [[[1.0], [1.0]]], "den": [[[1.0, 1.0], [1.0, 2.0]]], "ts": 0.0});
        assert_eq!(reason(mimo, &[(-1., 0.), (-2., 0.)]), "unsupported_representation");
        assert_eq!(reason(json!({"kind": "tf", "num": [1.0], "den": [1.0, 1.0], "ts": 0.0}), &[(f64::NAN, 0.)]), "non_finite");
    }

    #[test]
    fn dc_cancel() {
        // s(s+2)/(s(s+1)) at 0 -> 2
        let z = [C64::new(0.0, 0.0), C64::new(-2.0, 0.0)];
        let p = [C64::new(0.0, 0.0), C64::new(-1.0, 0.0)];
        assert!((zpk_dc(&z, &p, 1.0, 0.0, 1e-12) - 2.0).abs() < 1e-15);
        assert_eq!(zpk_dc(&[], &p, 1.0, 0.0, 1e-12), f64::INFINITY);
        assert_eq!(zpk_dc(&[], &[C64::new(0.0, 0.0), C64::new(1.0, 0.0)], 1.0, 0.0, 1e-12), f64::NEG_INFINITY);
        // complex pair (s^2+2s+5) -> dc 1/5
        assert!((zpk_dc(&[], &[C64::new(-1.0, 2.0), C64::new(-1.0, -2.0)], 1.0, 0.0, 1e-12) - 0.2).abs() < 1e-15);
    }
}
