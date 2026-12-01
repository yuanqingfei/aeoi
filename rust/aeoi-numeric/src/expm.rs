//! linalg.func.expm (spec 10.56, v0.4.38): matrix exponential, the same Higham 2005 scaling-and-squaring
//! Padé-13 kernel used by c2d / step / lsim / impulse (RI-1, `aeoi_core::linalg::expm_checked`).
//!
//! Post-condition `residual_small`: the commutation residual ‖A·E − E·A‖_F / (‖A‖_F·‖E‖_F) ≤ 1e-8 (E-11b).
//! A residual above 1e-6 is not returned (`E.NUMERICAL.NO_CONVERGENCE`). Overflow of a large-positive
//! spectrum is `E.NUMERICAL.OVERFLOW`. The condition estimate is a lower bound obtained from the
//! Fréchet derivative L(A, ·) in a few deterministic directions, via the 2n block identity.
use aeoi_core::error::OpError;
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use nalgebra::DMatrix;
use serde_json::{json, Value};

operator_struct!(Expm, "linalg.func.expm");

const U: f64 = f64::EPSILON / 2.0;

pub struct In {
    n: usize,
    a: Vec<f64>,
}

// square_real is private in matrix.rs — re-implement a thin wrapper here via a pub(crate) export.
// (see the `pub(crate) use` at the bottom of matrix.rs)
use crate::matrix::square_real as sq;

impl Operator for Expm {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<aeoi_core::error::Warning>), OpError> {
        let lim = self.meta.manifest["limits"]["max_dimension"].as_u64().unwrap() as usize;
        let (n, a) = sq(args, host, "linalg.func.expm", lim)?;
        Ok((In { n, a }, Vec::new()))
    }
    fn estimate(&self, i: &In) -> Option<Value> {
        Some(json!({"n": i.n, "flops": 8.0 * (i.n as f64).powi(3)}))
    }
    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let n = i.n;
        let a = DMatrix::from_row_slice(n, n, &i.a);
        ctx.check()?;
        let (e, squarings) = aeoi_core::linalg::expm_checked(&a).ok_or_else(|| {
            OpError::new(
                "E.NUMERICAL.OVERFLOW",
                format!("expm(A) 溢出：A 的谱在正半平面上太大（或 Padé 分母在缩放后奇异），f64 无法表示 exp(A)。"),
                "先缩放问题（例如算 exp(tA) 时改用更小的 t，或先平移 A ← A − μI、再乘 e^μ）；要的是 exp(−tA) 且 A 稳定时，结果应趋向 0，检查 A 的符号。",
            )
            .path("/A")
            .retryable(false)
        })?;
        let ev: Vec<f64> = { let mut v = Vec::with_capacity(n * n); for r in 0..n { for c in 0..n { v.push(e[(r, c)]); } } v };
        if ev.iter().any(|x| !x.is_finite()) {
            return Err(OpError::new("E.NUMERICAL.OVERFLOW", "expm(A) 的结果含非有限值。", "缩小 A 的尺度后重试。").path("/A").retryable(false));
        }
        // commutation residual ‖AE − EA‖_F / (‖A‖_F · ‖E‖_F)
        let af = a.norm().max(f64::MIN_POSITIVE);
        let ef = e.norm().max(f64::MIN_POSITIVE);
        let comm = (&a * &e - &e * &a).norm() / (af * ef);
        if comm > 1e-6 {
            return Err(OpError::new(
                "E.NUMERICAL.NO_CONVERGENCE",
                format!("expm 的交换残差 ‖A·E − E·A‖_F/(‖A‖_F·‖E‖_F) = {comm:.3e}，超过 1e-6，结果不可依赖（E-11b）。"),
                "检查 A 的数值尺度；可先平衡或缩放后再求指数。",
            )
            .path("/A")
            .retryable(true));
        }
        ctx.check()?;
        let (kappa, n_dirs) = cond_estimate(&a, &e);
        let result = json!({
            "E": {"dtype": "f64", "shape": [n, n], "data": ev.iter().map(|x| num(*x)).collect::<Vec<_>>()},
            "method": "scaling_squaring_pade13",
            "squarings": squarings,
            "condition_estimate": kappa.map(num).unwrap_or(Value::Null)
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"commutation": num(comm), "threshold": num(1e-8), "definition": "‖A·E − E·A‖_F / (‖A‖_F·‖E‖_F)"},
            "condition": {"expm_estimate": kappa.map(num).unwrap_or(Value::Null), "directions": n_dirs,
                          "one_norm_A": num(aeoi_core::linalg::norm1(&a)), "squarings": squarings,
                          "basis": "lower bound of κ_exp(A) = ‖L(A,·)‖·‖A‖/‖exp(A)‖ from the 2n block identity in a few deterministic directions (Higham 2005, §2)"},
            "error_estimate": {"commutation": num(comm), "basis": "a nonzero commutation residual is a lower bound on the backward error"},
            "checks": {"residual_small": comm <= 1e-8, "all_finite": true},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"commutation": num(comm), "frobenius_A": num(af), "frobenius_E": num(ef)}
        });
        let _ = U;
        Ok(Output { result, trust, warnings: vec![] })
    }
}

/// Lower bound of κ_exp(A) from L(A, E_k) in a few deterministic directions, via
/// expm([[A, E], [0, A]]) = [[exp(A), L(A,E)], [0, exp(A)]].
fn cond_estimate(a: &DMatrix<f64>, e: &DMatrix<f64>) -> (Option<f64>, usize) {
    let n = a.nrows();
    let af = a.norm();
    let ef = e.norm();
    if af == 0.0 {
        return (Some(0.0), 0);
    }
    if ef == 0.0 || !ef.is_finite() || n > 80 {
        return (None, 0);
    }
    // deterministic directions: A itself; a signed ones-matrix; a coordinate bump
    let mut dirs: Vec<DMatrix<f64>> = Vec::new();
    dirs.push(a / af);
    let mut ones = DMatrix::<f64>::from_fn(n, n, |i, j| if (i + j) % 2 == 0 { 1.0 } else { -1.0 });
    let on = ones.norm();
    if on > 0.0 {
        ones /= on;
        dirs.push(ones);
    }
    if n >= 1 {
        let mut e01 = DMatrix::<f64>::zeros(n, n);
        e01[(0, n - 1)] = 1.0;
        dirs.push(e01);
    }
    let mut best = 0.0f64;
    let mut used = 0usize;
    for d in &dirs {
        let mut blk = DMatrix::<f64>::zeros(2 * n, 2 * n);
        blk.view_mut((0, 0), (n, n)).copy_from(a);
        blk.view_mut((n, n), (n, n)).copy_from(a);
        blk.view_mut((0, n), (n, n)).copy_from(d);
        let Some((eb, _)) = aeoi_core::linalg::expm_checked(&blk) else { continue };
        let l = eb.view((0, n), (n, n)).into_owned();
        if !l.iter().all(|x| x.is_finite()) {
            return (Some(f64::INFINITY), used + 1);
        }
        best = best.max(l.norm());
        used += 1;
    }
    if used == 0 {
        return (None, 0);
    }
    let k = best * af / ef;
    (if k.is_finite() { Some(k) } else { Some(f64::INFINITY) }, used)
}
