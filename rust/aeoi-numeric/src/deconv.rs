//! fit.poly.deconv — polynomial long division (spec 10.89, v0.4.60).
//!
//! Author's decisions (2026-12-16): only the two-input polynomial long division
//! [q, r] = deconv(u, v) (u is the dividend, v the divisor; MATLAB R2023a names). Lengths follow
//! MATLAB (author, v0.4.63): u keeps its leading zeros, q has length len(u) − n + 1 (or [0] when
//! len(u) < n) and r has length len(u), so conv(v, q) + r = u. Leading exact zeros of v are removed
//! with W.VALIDATION.LEADING_ZEROS_STRIPPED (T-6; MATLAB rejects them) and n is the stripped length. The 3-argument least-squares
//! deconvolution is not implemented. The kernel is `aeoi_core::poly::deconv`.
use crate::interp1::vec1;
use aeoi_core::error::{OpError, Warning};
use aeoi_core::poly::{deconv as poly_deconv, strip};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Deconv, "fit.poly.deconv");

const RECON_TOL: f64 = 1e-10;

pub struct In {
    u: Vec<f64>,
    u_full: Vec<f64>,
    v: Vec<f64>,
    removed_u: usize,
    removed_v: usize,
}

fn fvec(v: &[f64]) -> Value {
    json!({"dtype": "f64", "shape": [v.len()], "data": v.iter().map(|x| num(*x)).collect::<Vec<_>>()})
}

fn fixed(v: &Value, path: &str, host: &HostCtx, max_degree: usize) -> Result<(Vec<f64>, usize, Vec<f64>), OpError> {
    let (p, shape) = vec1(v, path, host)?;
    if shape.len() != 1 || p.is_empty() {
        return Err(OpError::new("E.VALIDATION.SHAPE", format!("{path} 的 shape 是 {shape:?}；多项式系数要是一维 [n]，至少一个元素。"), "把系数写成一维数组，最高次在前。").path(&format!("{path}/shape")));
    }
    if p.len() - 1 > max_degree {
        return Err(OpError::new("E.VALIDATION.RANGE", format!("{path} 的次数 {} 超过上限 {max_degree}。", p.len() - 1), "降低次数，或把多项式拆成低阶商的乘积。").path(path));
    }
    let s = strip(&p);
    let removed = p.len() - s.len();
    Ok((s, removed, p))
}

impl Operator for Deconv {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let max_degree = self.meta.manifest["limits"]["max_degree"].as_u64().unwrap() as usize;
        let (u, removed_u, u_full) = fixed(&args["u"], "/u", host, max_degree)?;
        let (v, removed_v, _) = fixed(&args["v"], "/v", host, max_degree)?;
        if v.len() == 1 && v[0] == 0.0 {
            return Err(OpError::new("E.VALIDATION.ZERO_DENOMINATOR", "v 的系数全为 0：除式是零多项式，长除法没有定义。", "检查 v 是否写错；除式至少要有一个非零系数。").path("/v"));
        }
        let mut w = Vec::new();
        if removed_v > 0 {
            w.push(Warning::new("W.VALIDATION.LEADING_ZEROS_STRIPPED", format!("v 去掉了 {removed_v} 个为 0 的最高次系数；次数按去掉后计。")).path("/v").details(json!({"removed": removed_v})));
        }
        Ok((In { u, u_full, v, removed_u, removed_v }, w))
    }
    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        ctx.check()?;
        let (qs, rs) = poly_deconv(&i.u, &i.v);
        if qs.iter().chain(rs.iter()).any(|x| !x.is_finite()) {
            return Err(OpError::new("E.NUMERICAL.OVERFLOW", "长除法出现了非有限系数（输入量级相差过大）。", "检查 u、v 的系数尺度；先把两者按同一比例缩放再调用。").path("/u"));
        }
        // MATLAB lengths: q has len(u_full) − n + 1 entries (or [0]), r has len(u_full) entries.
        let (nb, n) = (i.u_full.len(), i.v.len());
        let (q, r) = if nb < n {
            (vec![0.0], i.u_full.clone())
        } else if i.u.len() < n {
            (vec![0.0; nb - n + 1], i.u_full.clone())
        } else {
            let mut q = vec![0.0; i.removed_u];
            q.extend_from_slice(&qs);
            let mut r = vec![0.0; i.removed_u];
            r.extend_from_slice(&rs);
            (q, r)
        };
        let mut err = 0.0f64;
        let umax = i.u_full.iter().map(|x| x.abs()).fold(0.0, f64::max);
        let vmax = i.v.iter().map(|x| x.abs()).fold(0.0, f64::max);
        let qmax = q.iter().map(|x| x.abs()).fold(0.0, f64::max);
        let scale = 1.0f64.max(umax).max(vmax * qmax);
        if nb < n {
            // q = 0, r = u exactly.
            for (a, b) in i.u_full.iter().zip(&r) {
                err = err.max((a - b).abs());
            }
        } else {
            let mut c = vec![0.0; nb];
            for (j, &vj) in i.v.iter().enumerate() {
                for (k, &qk) in q.iter().enumerate() {
                    c[j + k] += vj * qk;
                }
            }
            for k in 0..nb {
                err = err.max((c[k] + r[k] - i.u_full[k]).abs());
            }
        }
        let reconstruction_error = err / scale;
        let reconstruction_small = reconstruction_error <= RECON_TOL;
        let all_finite = q.iter().chain(r.iter()).all(|x| x.is_finite());
        let result = json!({"q": fvec(&q), "r": fvec(&r)});
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"reconstruction_error": num(reconstruction_error), "threshold": num(RECON_TOL),
                "definition": "‖conv(v,q) + r − u‖∞ / max(1, ‖u‖∞, ‖v‖∞‖q‖∞)；u 为原始系数（含前导 0），v 去掉前导 0 后的 f64 系数"},
            "condition": {"applicable": false},
            "error_estimate": {"applicable": false},
            "checks": {"reconstruction_small": reconstruction_small, "all_finite": all_finite},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"algorithm": "polynomial long division (descending powers)", "leading_zeros_removed": {"u": i.removed_u, "v": i.removed_v}}
        });
        Ok(Output { result, trust, warnings: Vec::new() })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;
    fn v(d: &[f64]) -> Value {
        json!({"dtype": "f64", "shape": [d.len()], "data": d})
    }
    #[test]
    fn deconv_examples() {
        let e = Deconv::new().call(&json!({"u": v(&[3., 6., 9., 9.]), "v": v(&[1., 2., 3.])}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        assert_eq!(e["result"]["q"]["data"], json!([3.0, 0.0]));
        assert_eq!(e["result"]["r"]["data"], json!([0.0, 0.0, 0.0, 9.0]));
        assert_eq!(e["trust"]["checks"]["reconstruction_small"], true);
        // MATLAB lengths: deconv([0 0 1 2], [1 1]) gives q = [0 0 1], r = [0 0 0 1].
        let e = Deconv::new().call(&json!({"u": v(&[0., 0., 1., 2.]), "v": v(&[1., 1.])}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        assert_eq!(e["result"]["q"]["data"], json!([0.0, 0.0, 1.0]));
        assert_eq!(e["result"]["r"]["data"], json!([0.0, 0.0, 0.0, 1.0]));
        let e = Deconv::new().call(&json!({"u": v(&[0., 0., 1.]), "v": v(&[1., 1.])}), &HostCtx::default());
        assert_eq!(e["result"]["q"]["data"], json!([0.0, 0.0]));
        assert_eq!(e["result"]["r"]["data"], json!([0.0, 0.0, 1.0]));
        let e = Deconv::new().call(&json!({"u": v(&[1., 2., 3., 4.]), "v": v(&[0., 1., 1.])}), &HostCtx::default());
        assert_eq!(e["warnings"][0]["code"], "W.VALIDATION.LEADING_ZEROS_STRIPPED");
        assert_eq!(e["result"]["q"]["data"].as_array().unwrap().len(), 3);
        let e = Deconv::new().call(&json!({"u": v(&[1.]), "v": v(&[0., 0.])}), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.VALIDATION.ZERO_DENOMINATOR");
        let e = Deconv::new().call(&json!({"u": v(&[3., 6.]), "v": v(&[1., 2., 3.])}), &HostCtx::default());
        assert_eq!(e["result"]["q"]["data"], json!([0.0]));
        assert_eq!(e["result"]["r"]["data"], json!([3.0, 6.0]));
    }
}

