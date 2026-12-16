//! linalg.decomp.geig — generalized eigenvalues and right eigenvectors (spec 10.85, v0.4.57).
//!
//! MATLAB: `eig(A,B)` and `[V,D] = eig(A,B)` for A·v = λ·B·v. The numerical kernel is EISPACK's QZ
//! (kernels::qz, ported from netlib; Moler & Stewart 1973). A and B must be real square matrices of
//! the same order. B may be singular: beta = 0 gives an infinite eigenvalue when alpha != 0 and an
//! indeterminate eigenvalue (values = NaN, alpha = beta = 0) otherwise. Values are c128 and may
//! contain Inf / NaN; alpha and beta stay finite. Ordering is the eig convention extended to
//! non-finite values: finite values by (Re, |Im|, negative imag last), then Inf, then NaN.
use aeoi_core::error::OpError;
use aeoi_core::kernels::qz::qz_geig;
use aeoi_core::lti::C64;
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use nalgebra::DMatrix;
use serde_json::{json, Value};

use crate::linsolve::real_rows;

operator_struct!(Geig, "linalg.decomp.geig");

const U: f64 = f64::EPSILON / 2.0;

pub struct In {
    n: usize,
    a: Vec<f64>,
    b: Vec<f64>,
    vectors: bool,
}

fn square_at(args: &Value, key: &str, path: &str, host: &HostCtx, op: &str, max_dim: usize) -> Result<(usize, Vec<f64>), OpError> {
    if args[key].get("dtype").and_then(|d| d.as_str()) == Some("c128") {
        return Err(OpError::new(
            "E.VALIDATION.DTYPE",
            format!("{path} 是复数（c128）；{op} 0.4.0 只支持实矩阵对。"),
            "复数矩阵对以后作为另一个方法提供；目前可以把 A、B 分别写成 2n 维实块 [Re −Im; Im Re]。",
        )
        .path(&format!("{path}/dtype")));
    }
    let (m, n, a, one_d) = real_rows(&args[key], path, host)?;
    if one_d || m != n || n == 0 {
        let shape = if one_d { json!([m]) } else { json!([m, n]) };
        return Err(OpError::new(
            "E.VALIDATION.SHAPE",
            format!("{path} 的 shape 是 {shape}；{op} 需要非空方阵 [n, n]。"),
            "A 与 B 必须是同阶方阵（row-major，shape [n, n]）。",
        )
        .path(&format!("{path}/shape"))
        .detail("shape", shape));
    }
    if n > max_dim {
        return Err(OpError::new(
            "E.RESOURCE.INPUT_TOO_LARGE",
            format!("{path} 是 {n}×{n}，超过单次上限 {max_dim}（稠密 QZ）。"),
            "减少维数，或先在数值上化简广义特征问题。",
        )
        .path(&format!("{path}/shape")));
    }
    Ok((n, a))
}

fn fro_norm(v: &[C64]) -> f64 {
    let m = v.iter().map(|z| z.re.abs().max(z.im.abs())).fold(0.0f64, f64::max);
    if m == 0.0 {
        return 0.0;
    }
    let s: f64 = v.iter().map(|z| (z.re / m).powi(2) + (z.im / m).powi(2)).sum();
    m * s.sqrt()
}

fn ratio(alpha: C64, beta: f64) -> C64 {
    if beta == 0.0 {
        if alpha.re == 0.0 && alpha.im == 0.0 {
            C64::new(f64::NAN, 0.0)
        } else {
            C64::new(f64::INFINITY, 0.0)
        }
    } else {
        C64::new(alpha.re / beta, alpha.im / beta)
    }
}

fn finite(z: C64) -> bool {
    z.re.is_finite() && z.im.is_finite()
}

impl Operator for Geig {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<aeoi_core::error::Warning>), OpError> {
        let lim = self.meta.manifest["limits"]["max_dimension"].as_u64().unwrap() as usize;
        let (n, a) = square_at(args, "A", "/A", host, "linalg.decomp.geig", lim)?;
        let (nb, b) = square_at(args, "B", "/B", host, "linalg.decomp.geig", lim)?;
        if nb != n {
            return Err(OpError::new(
                "E.VALIDATION.SHAPE",
                format!("A 是 {n}×{n}，B 是 {nb}×{nb}；广义特征问题要求同阶方阵。"),
                "检查 A、B 的维数与行列顺序（row-major）。",
            )
            .path("/B/shape")
            .detail("n_A", json!(n))
            .detail("n_B", json!(nb)));
        }
        let vectors = args.get("vectors").and_then(|v| v.as_bool()).unwrap_or(true);
        Ok((In { n, a, b, vectors }, Vec::new()))
    }
    fn estimate(&self, i: &In) -> Option<Value> {
        Some(json!({"n": i.n, "flops": 40.0 * (i.n as f64).powi(3)}))
    }
    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let n = i.n;
        let am = DMatrix::from_row_slice(n, n, &i.a);
        let bm = DMatrix::from_row_slice(n, n, &i.b);
        let ac: DMatrix<C64> = am.map(|x| C64::new(x, 0.0));
        let bc: DMatrix<C64> = bm.map(|x| C64::new(x, 0.0));
        ctx.check()?;
        let r = qz_geig(&am, &bm, true).ok_or_else(|| {
            OpError::new(
                "E.NUMERICAL.NO_CONVERGENCE",
                "QZ 迭代未在 30n 次预算内收敛（广义 Schur 形未得到）。",
                "检查 A、B 的数值尺度；可先整体缩放（乘同一个非零常数不改变广义特征值）或平衡后再试。",
            )
            .path("/A")
            .retryable(true)
        })?;
        if r.alpha.iter().any(|z| !finite(*z)) || r.beta.iter().any(|x| !x.is_finite()) {
            return Err(OpError::new(
                "E.NUMERICAL.OVERFLOW",
                "QZ 的 alpha / beta 对角对出现非有限值，无法返回可靠的广义特征值。",
                "先整体缩放 A、B 的尺度（乘同一个非零常数）再试。",
            )
            .path("/A")
            .retryable(false));
        }
        let mut values: Vec<C64> = (0..n).map(|k| ratio(r.alpha[k], r.beta[k])).collect();
        // alpha and beta are finite, but alpha/beta itself can leave the f64 range; such a finite
        // eigenvalue must not be reported as Inf (which GG-4 reserves for beta = 0).
        if (0..n).any(|k| r.beta[k] > 0.0 && !finite(values[k])) {
            return Err(OpError::new(
                "E.NUMERICAL.OVERFLOW",
                "某个有限广义特征值 alpha/beta 超出 f64 范围（|λ| > 1.8e308），无法用数表示。",
                "把 A 乘以一个较小的常数（或 B 乘以较大的常数）后再算；特征值随之按同一比例缩放。",
            )
            .path("/A")
            .retryable(false));
        }
        let mut order: Vec<usize> = (0..n).collect();
        order.sort_by(|&x, &y| {
            let (a, b) = (values[x], values[y]);
            a.re.total_cmp(&b.re)
                .then(a.im.abs().total_cmp(&b.im.abs()))
                .then((a.im < 0.0).cmp(&(b.im < 0.0)))
                .then(x.cmp(&y))
        });
        let alpha: Vec<C64> = order.iter().map(|&k| r.alpha[k]).collect();
        let beta: Vec<f64> = order.iter().map(|&k| r.beta[k]).collect();
        values = order.iter().map(|&k| values[k]).collect();
        let vectors: Vec<Vec<C64>> = order.iter().map(|&k| r.vectors[k].clone()).collect();
        // residuals for each eigenpair (alpha, beta, v):
        // finite: ‖β A v − α B v‖₂ / (‖A‖_F |β| + ‖B‖_F |α|); infinite: ‖B v‖₂ / ‖B‖_F;
        // indeterminate (α = β = 0): no vector is determined, so residual_small fails.
        let afro = fro_norm(&ac.iter().copied().collect::<Vec<_>>());
        let bfro = fro_norm(&bc.iter().copied().collect::<Vec<_>>());
        let mut worst = 0.0f64;
        let mut indeterminate = false;
        for k in 0..n {
            let v = &vectors[k];
            if alpha[k].re == 0.0 && alpha[k].im == 0.0 && beta[k] == 0.0 {
                indeterminate = true;
                continue;
            }
            let mut av = vec![C64::new(0.0, 0.0); n];
            let mut bv = vec![C64::new(0.0, 0.0); n];
            for row in 0..n {
                let mut sa = C64::new(0.0, 0.0);
                let mut sb = C64::new(0.0, 0.0);
                for col in 0..n {
                    sa += ac[(row, col)] * v[col];
                    sb += bc[(row, col)] * v[col];
                }
                av[row] = sa;
                bv[row] = sb;
            }
            let (res, den) = if beta[k] == 0.0 {
                (fro_norm(&bv), bfro.max(f64::MIN_POSITIVE))
            } else {
                let mut diff = vec![C64::new(0.0, 0.0); n];
                for row in 0..n {
                    diff[row] = av[row] * beta[k] - bv[row] * alpha[k];
                }
                let den = afro * beta[k].abs() + bfro * alpha[k].norm();
                (fro_norm(&diff), den.max(f64::MIN_POSITIVE))
            };
            let q = res / den;
            // NaN-aware maximum: a NaN or infinite residual (e.g. an eigenvector lost to
            // under/overflow) must fail residual_small, not be skipped by f64::max.
            if !(q <= worst) {
                worst = if q.is_nan() { f64::INFINITY } else { q };
            }
        }
        let threshold = 100.0 * n as f64 * U;
        let residual_small = !indeterminate && worst <= threshold;
        ctx.check()?;
        let values_json = {
            let mut d = Vec::with_capacity(n);
            for z in &values {
                d.push(json!([num(z.re), num(z.im)]));
            }
            json!({"dtype": "c128", "shape": [n], "data": d})
        };
        let alpha_json = {
            let mut d = Vec::with_capacity(n);
            for z in &alpha {
                d.push(json!([num(z.re), num(z.im)]));
            }
            json!({"dtype": "c128", "shape": [n], "data": d})
        };
        let beta_json = json!({"dtype": "f64", "shape": [n], "data": beta.iter().map(|x| num(*x)).collect::<Vec<_>>()});
        let vectors_json = if i.vectors {
            let mut data = Vec::with_capacity(n * n);
            for row in 0..n {
                for col in 0..n {
                    data.push(json!([num(vectors[col][row].re), num(vectors[col][row].im)]));
                }
            }
            json!({"dtype": "c128", "shape": [n, n], "data": data})
        } else {
            Value::Null
        };
        let result = json!({
            "values": values_json,
            "vectors": vectors_json,
            "alpha": alpha_json,
            "beta": beta_json,
            "structure": "qz",
            "ordering": "real_ascending_then_abs_imag_conjugate_pairs_positive_first_nonfinite_last",
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"worst": num(worst), "threshold": num(threshold),
                "definition": "finite λ: ‖β·A·v − α·B·v‖₂/(‖A‖_F·|β| + ‖B‖_F·|α|); infinite λ: ‖B·v‖₂/‖B‖_F; indeterminate: not applicable"},
            "condition": {"note": "generalized eigenvalue condition numbers are not estimated in this version"},
            "error_estimate": {"residual": num(worst), "basis": "the returned residual is a backward error of the eigenpair; it is not a forward bound on λ"},
            "checks": {"residual_small": residual_small},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"indeterminate": indeterminate, "values_nonfinite": values.iter().filter(|z| !finite(**z)).count()}
        });
        Ok(Output { result, trust, warnings: Vec::new() })
    }
}
