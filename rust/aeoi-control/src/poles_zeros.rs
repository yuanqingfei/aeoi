//! control.lti.poles_zeros — poles, zeros, DC gain, damping (spec 10.5).
use crate::check_states;
use aeoi_core::error::{OpError, Warning};
use aeoi_core::linalg::sort_poles;
use aeoi_core::lti::{eigenvalues, parse_lti, Lti};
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
        Ok((PzInput { sys, dcgain: args.get("dcgain").and_then(|x| x.as_bool()).unwrap_or(true) }, w))
    }
    fn execute(&self, inp: PzInput, _ctx: &ExecCtx) -> Result<Output, OpError> {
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
        let stable = if ts > 0.0 { poles.iter().all(|p| p.norm() < 1.0) } else { poles.iter().all(|p| p.re < 0.0) };
        let np = poles.len();
        let result = json!({
            "poles": complex_vector(&poles), "zeros": complex_vector(&zeros), "zero_definition": zdef,
            "dcgain": dc.as_ref().map(|g| json!({"unit": "1", "value": dense_real(g)})).unwrap_or(Value::Null),
            "natural_frequency": {"unit": "rad/s", "value": dense_real_nd(&[np], &wn)},
            "damping_ratio": dense_real_nd(&[np], &zeta),
            "stable": stable
        });
        let mut checks = json!({"stable": stable});
        if let Some(g) = &dc {
            checks["dcgain_finite"] = json!(g.iter().all(|v| v.is_finite()));
        }
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": Value::Null,
            "condition": {
                "zero_reduction": zinfo.as_ref().map(|i| json!({"reduced_order": i.reduced_order, "rank_tolerance": i.rank_tolerance, "cond_D_reduced": num(i.cond_d_reduced)})).unwrap_or(Value::Null),
                "dcgain_method": dc_method,
                "max_pole_modulus": num(poles.iter().map(|p| p.norm()).fold(0.0, f64::max))
            },
            "error_estimate": {"basis": "未给出逐根误差界：特征值/多项式根对扰动的敏感度取决于（未计算的）特征向量条件数；重根的误差可达 O(u^{1/k})"},
            "checks": checks,
            "accuracy_grade": "B",
            "credentials": Value::Null
        });
        Ok(Output { result, trust, warnings })
    }
}

#[cfg(test)]
mod tests {
    use aeoi_core::kernels::freqresp::zpk_dc;
    use aeoi_core::lti::C64;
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
