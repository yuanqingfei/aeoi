//! fit.poly.residue — partial-fraction expansion (spec 10.88, v0.4.60).
//!
//! Author's decisions (2026-12-16): forward direction only ([r, p, k] = residue(b, a)); no inverse
//! residue(r, p, k), no multiplicity output. Poles are ordered like fit.poly.roots (real part
//! ascending, then imaginary part descending), repeated poles are grouped, and their residues are
//! listed for powers 1, 2, …, m (lowest to highest, as MATLAB/Octave). The direct term k is empty
//! when deg b < deg a; otherwise it is the quotient of the long division. The confluent system is
//! solved in the real 2n×2n block form with the shared LU kernel (RI-1). The kernel is
//! `aeoi_core::poly::residue`.
use crate::interp1::vec1;
use aeoi_core::error::{OpError, Warning};
use aeoi_core::poly::{residue as poly_residue, strip, ResidueError};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Residue, "fit.poly.residue");

const RECON_TOL: f64 = 1e-8;

pub struct In {
    b: Vec<f64>,
    a: Vec<f64>,
    removed_b: usize,
    removed_a: usize,
}

fn fvec(v: &[f64]) -> Value {
    json!({"dtype": "f64", "shape": [v.len()], "data": v.iter().map(|x| num(*x)).collect::<Vec<_>>()})
}

fn cvec(v: &[aeoi_core::lti::C64]) -> Value {
    json!({"dtype": "c128", "shape": [v.len()], "data": v.iter().map(|z| json!([num(z.re), num(z.im)])).collect::<Vec<_>>()})
}

fn fixed(v: &Value, path: &str, host: &HostCtx, max_degree: usize) -> Result<(Vec<f64>, usize), OpError> {
    let (p, shape) = vec1(v, path, host)?;
    if shape.len() != 1 || p.is_empty() {
        return Err(OpError::new("E.VALIDATION.SHAPE", format!("{path} 的 shape 是 {shape:?}；多项式系数要是一维 [n]，至少一个元素。"), "把系数写成一维数组，最高次在前。").path(&format!("{path}/shape")));
    }
    if p.len() - 1 > max_degree {
        return Err(OpError::new("E.VALIDATION.RANGE", format!("{path} 的次数 {} 超过上限 {max_degree}。", p.len() - 1), "降低次数；高次多项式的部分分式展开本身就严重病态，通常也不可靠。").path(path));
    }
    let s = strip(&p);
    let removed = p.len() - s.len();
    Ok((s, removed))
}

impl Operator for Residue {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let max_degree = self.meta.manifest["limits"]["max_degree"].as_u64().unwrap() as usize;
        let (b, removed_b) = fixed(&args["b"], "/b", host, max_degree)?;
        let (a, removed_a) = fixed(&args["a"], "/a", host, max_degree)?;
        if a.len() == 1 && a[0] == 0.0 {
            return Err(OpError::new("E.VALIDATION.ZERO_DENOMINATOR", "a 的系数全为 0：分母是零多项式，分式 a 没有定义。", "检查 a 是否写错；分母至少要有一个非零系数。").path("/a"));
        }
        let mut w = Vec::new();
        if removed_b > 0 {
            w.push(Warning::new("W.VALIDATION.LEADING_ZEROS_STRIPPED", format!("b 去掉了 {removed_b} 个为 0 的最高次系数；次数按去掉后计。")).path("/b").details(json!({"removed": removed_b})));
        }
        if removed_a > 0 {
            w.push(Warning::new("W.VALIDATION.LEADING_ZEROS_STRIPPED", format!("a 去掉了 {removed_a} 个为 0 的最高次系数；次数按去掉后计。")).path("/a").details(json!({"removed": removed_a})));
        }
        Ok((In { b, a, removed_b, removed_a }, w))
    }
    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        ctx.check()?;
        let mut w = Vec::new();
        let d = match poly_residue(&i.b, &i.a) {
            Ok(d) => d,
            Err(ResidueError::Singular) => {
                return Err(OpError::new("E.NUMERICAL.SINGULAR", "部分分式的共轭 Vandermonde 系统奇异；分母的根无法按当前分组稳定求解。", "检查分母是否接近重根，或改用状态空间 / 零极点表示。").path("/a"));
            }
            Err(ResidueError::NonFinite) => {
                return Err(OpError::new("E.NUMERICAL.NON_FINITE_EVALUATION", "求极点、解共轭系统或重构分子时出现了非有限值（分母接近重根或系数量级极端）。", "检查分母的根与系数量级；高次 / 近重根问题建议改用状态空间或零极点表示。").path("/a"));
            }
        };
        let all_finite = d.r.iter().chain(d.p.iter()).all(|z| z.re.is_finite() && z.im.is_finite()) && d.k.iter().all(|x| x.is_finite());
        if !all_finite {
            return Err(OpError::new("E.NUMERICAL.OVERFLOW", "部分分式的留数、极点或直项超出了 f64 范围。", "检查分子 / 分母系数的量级；先把 b、a 按同一比例缩放再调用。").path("/b"));
        }
        if d.clusters > 0 {
            w.push(Warning::new("W.ACCURACY.CLUSTERED_ROOTS", format!("分母有 {} 个重极点簇；同一重极点的留数按 1/(s−p)、1/(s−p)² … 从低次到高次排列。重根处的留数通常比孤立极点更不可靠。", d.clusters)).path("/a").details(json!({"clusters": d.clusters})));
        }
        let reconstruction_small = d.reconstruction_error <= RECON_TOL;
        // Repeated / clustered poles are not individually resolved; the result is returned with
        // the cluster warning but is not claimed as verified (the partial fraction coefficients at
        // a near-multiple pole are ill-conditioned). Exact zero roots are not clusters.
        let residues_resolved = d.clusters == 0;
        let result = json!({"r": cvec(&d.r), "p": cvec(&d.p), "k": fvec(&d.k)});
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"reconstruction_error": num(d.reconstruction_error), "threshold": num(RECON_TOL),
                "definition": "‖B − (Σ rᵢ·A/(s−pᵢ) + A·k)‖∞ / max(1, ‖B‖∞)，B、A 同除分母首项系数；r 按输出顺序（同一重极点低次到高次）"},
            "condition": {"applicable": false},
            "error_estimate": {"applicable": true, "basis": "a_posteriori", "reconstruction_error": num(d.reconstruction_error),
                "note": "部分分式展开是病态问题（MATLAB residue 文档也如此说明）；系数重构残差是后验指标，不保证极点 / 留数对输入的敏感性"},
            "checks": {"reconstruction_small": reconstruction_small, "residues_resolved": residues_resolved, "all_finite": all_finite},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"algorithm": "roots (balanced companion + Newton) + confluent Vandermonde, real 2n×2n LU with refined solve", "clusters": d.clusters, "leading_zeros_removed": {"b": i.removed_b, "a": i.removed_a}}
        });
        Ok(Output { result, trust, warnings: w })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;
    fn v(d: &[f64]) -> Value {
        json!({"dtype": "f64", "shape": [d.len()], "data": d})
    }
    fn close(got: &Value, want: &[[f64; 2]], tol: f64) {
        let a = got.as_array().unwrap();
        assert_eq!(a.len(), want.len(), "{got}");
        for (g, w) in a.iter().zip(want) {
            let re = g[0].as_f64().unwrap();
            let im = g[1].as_f64().unwrap();
            assert!((re - w[0]).abs() <= tol && (im - w[1]).abs() <= tol, "{got} vs {want:?}");
        }
    }
    #[test]
    fn residue_examples() {
        let e = Residue::new().call(&json!({"b": v(&[1., 0.]), "a": v(&[1., 3., 2.])}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        close(&e["result"]["p"]["data"], &[[-2.0, 0.0], [-1.0, 0.0]], 1e-12);
        close(&e["result"]["r"]["data"], &[[2.0, 0.0], [-1.0, 0.0]], 1e-12);
        assert_eq!(e["result"]["k"]["shape"], json!([0]));
        let e = Residue::new().call(&json!({"b": v(&[1., 2., 3.]), "a": v(&[1., 4., 5., 2.])}), &HostCtx::default());
        assert_eq!(e["status"], "ok_with_warnings", "{e}");
        assert_eq!(e["warnings"][0]["code"], "W.ACCURACY.CLUSTERED_ROOTS");
        close(&e["result"]["p"]["data"], &[[-2.0, 0.0], [-1.0, 0.0], [-1.0, 0.0]], 1e-12);
        close(&e["result"]["r"]["data"], &[[3.0, 0.0], [-2.0, 0.0], [2.0, 0.0]], 1e-11);
        let e = Residue::new().call(&json!({"b": v(&[2., 3., 1.]), "a": v(&[1., 1.])}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        let k: Vec<f64> = e["result"]["k"]["data"].as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect();
        assert_eq!(k.len(), 2);
        assert!((k[0] - 2.0).abs() < 1e-12 && (k[1] - 1.0).abs() < 1e-12);
        let e = Residue::new().call(&json!({"b": v(&[1.]), "a": v(&[0., 0.])}), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.VALIDATION.ZERO_DENOMINATOR");
    }
}
