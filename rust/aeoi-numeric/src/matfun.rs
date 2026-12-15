//! linalg.func.sqrtm (spec 10.83, v0.4.55) and linalg.func.logm (spec 10.84, v0.4.55).
//!
//! Both operators are thin wrappers over `aeoi_core::kernels::logm`:
//!   * sqrtm: principal Schur square root (Björck–Hammarling), residual ‖A − X²‖₁/‖A‖₁, complex result
//!     only when the principal root genuinely has an imaginary part (negative real eigenvalues).
//!   * logm: Schur + inverse scaling and squaring, exitflag = 1 when 100 square roots are exceeded,
//!     the non-principal branch (negative real eigenvalues → ln|λ| + iπ) is warned about, and a singular
//!     matrix is E.DOMAIN.NO_LOGARITHM (no finite logarithm exists). The inverse residual uses the shared
//!     real expm kernel through a 2n real block.
//!
//! Author's decisions (2026-12-15): real square input (like expm), MATLAB's branch and output fields
//! (sqrtm: X + residual; logm: L + exitflag), negative real eigenvalues are a non-principal logarithm with
//! a warning, singular logm is an error rather than MATLAB's unreliable non-principal value.
use aeoi_core::error::{ask_user, OpError, Warning};
use aeoi_core::kernels::logm::{self as k, MatfunError, MAX_SQUARE_ROOTS};
use aeoi_core::lti::C64;
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use nalgebra::DMatrix;
use serde_json::{json, Value};

use crate::matrix::square_real as sq;

const U: f64 = f64::EPSILON / 2.0;

operator_struct!(Sqrtm, "linalg.func.sqrtm");
operator_struct!(Logm, "linalg.func.logm");

pub struct In {
    n: usize,
    a: Vec<f64>,
}

fn mat_f64(x: &DMatrix<f64>) -> Value {
    let (m, n) = x.shape();
    let mut d = Vec::with_capacity(m * n);
    for i in 0..m {
        for j in 0..n {
            d.push(num(x[(i, j)]));
        }
    }
    json!({"dtype": "f64", "shape": [m, n], "data": d})
}

fn mat_c(x: &DMatrix<C64>) -> Value {
    let (m, n) = x.shape();
    let mut d = Vec::with_capacity(m * n);
    for i in 0..m {
        for j in 0..n {
            d.push(json!([num(x[(i, j)].re), num(x[(i, j)].im)]));
        }
    }
    json!({"dtype": "c128", "shape": [m, n], "data": d})
}

fn convergence_error(op: &str) -> OpError {
    OpError::new(
        "E.NUMERICAL.NO_CONVERGENCE",
        format!("{op}：Schur 分解或三角平方根的迭代未在预算内完成。"),
        "检查 A 的数值尺度（极大/极小元素）；可先缩放或平衡 A 后重试。",
    )
    .path("/A")
    .retryable(true)
}

impl Operator for Sqrtm {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let lim = self.meta.manifest["limits"]["max_dimension"].as_u64().unwrap() as usize;
        let (n, a) = sq(args, host, "linalg.func.sqrtm", lim)?;
        Ok((In { n, a }, Vec::new()))
    }
    fn estimate(&self, i: &In) -> Option<Value> {
        Some(json!({"n": i.n, "flops": 10.0 * (i.n as f64).powi(3)}))
    }
    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let n = i.n;
        let a = DMatrix::from_row_slice(n, n, &i.a);
        ctx.check()?;
        let r = k::sqrtm(&a).map_err(|e| match e {
            MatfunError::Convergence => convergence_error("sqrtm"),
            MatfunError::NoSquareRoot => OpError::new(
                "E.DOMAIN.NO_SQUARE_ROOT",
                "A 的主平方根不存在：零特征值对应的 Schur 块不是半单的（例如 A = [0 1; 0 0] 没有平方根）。",
                "检查 A 是否录入正确（含行列顺序：row-major）；这类矩阵没有实数或复数平方根，不能通过调参得到。",
            )
            .path("/A")
            .retryable(false)
            .remedy(ask_user("square_root_exists", "这个矩阵是否本应有平方根？还是 A 录入有误、应为另一个矩阵？")),
            MatfunError::Singular => unreachable!("sqrtm never returns Singular"),
        })?;
        let x_finite = r.x.iter().all(|z| z.re.is_finite() && z.im.is_finite());
        if !x_finite || !r.residual.is_finite() {
            return Err(OpError::new(
                "E.NUMERICAL.OVERFLOW",
                "sqrtm 的结果或残差超出 f64 范围（X² 或 X 的某个中间量无法表示为有限数）。",
                "先缩放 A 的尺度（例如 A ← c²·A 再算 c⁻¹·sqrtm(c²A)）；这是换了一个数值表示，不是对同一问题的重试。",
            )
            .path("/A")
            .retryable(false));
        }
        if r.residual > 1e-6 {
            return Err(OpError::new(
                "E.NUMERICAL.NO_CONVERGENCE",
                format!("sqrtm 的残差 ‖A − X²‖₁/‖A‖₁ = {:.3e}，超过 1e-6，结果不可依赖（E-11b）。", r.residual),
                "检查 A 是否接近负实轴（平方根在分支割线上条件恶化）；可先平衡或缩放 A 后重试。",
            )
            .path("/A")
            .retryable(true));
        }
        let mut warnings = Vec::new();
        if r.singular {
            warnings.push(
                Warning::new(
                    "W.DOMAIN.MATRIX_SINGULAR",
                    format!(
                        "A 有 {} 个零特征值（按 n·eps·max|λ| 判定）：平方根可能不唯一，或只是在极限意义下存在；返回的是 Schur 递推得到的那个根。",
                        r.zero_eigenvalues
                    ),
                )
                .path("/A")
                .details(json!({"zero_eigenvalues": r.zero_eigenvalues})),
            );
        }
        ctx.check()?;
        let x_json = if r.complex_result {
            mat_c(&r.x)
        } else {
            mat_f64(&k::real_part(&r.x))
        };
        let result = json!({
            "X": x_json,
            "residual": num(r.residual),
            "method": "schur_bjorck_hammarling",
            "singular": r.singular,
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"square_residual": num(r.residual), "threshold": num(1e-8), "definition": "‖A − X²‖₁ / ‖A‖₁"},
            "condition": {"note": "not estimated in this version"},
            "error_estimate": {"square_residual": num(r.residual), "basis": "‖A − X²‖₁/‖A‖₁ is the backward error of the computed square root"},
            "checks": {"residual_small": r.residual <= 1e-8, "all_finite": true},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"complex_result": r.complex_result, "singular": r.singular, "zero_eigenvalues": r.zero_eigenvalues}
        });
        Ok(Output { result, trust, warnings })
    }
}

impl Operator for Logm {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let lim = self.meta.manifest["limits"]["max_dimension"].as_u64().unwrap() as usize;
        let (n, a) = sq(args, host, "linalg.func.logm", lim)?;
        Ok((In { n, a }, Vec::new()))
    }
    fn estimate(&self, i: &In) -> Option<Value> {
        Some(json!({"n": i.n, "flops": 12.0 * (i.n as f64).powi(3)}))
    }
    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let n = i.n;
        let a = DMatrix::from_row_slice(n, n, &i.a);
        ctx.check()?;
        let r = k::logm(&a).map_err(|e| match e {
            MatfunError::Convergence => convergence_error("logm"),
            MatfunError::Singular => OpError::new(
                "E.DOMAIN.NO_LOGARITHM",
                "A 奇异（有零特征值）：矩阵对数不存在有限值（任何有限矩阵的 exp 都可逆，因此奇异的 A 不可能是 exp(L)）。",
                "检查 A 是否录入正确（含行列顺序：row-major），或是否应对数据做正则化/去掉共线性；奇异矩阵的对数不能通过换算法得到。",
            )
            .path("/A")
            .retryable(false)
            .remedy(ask_user("nonsingular", "A 是否本应为非奇异矩阵？是录入有误（含行列顺序）还是模型本身允许奇异？")),
            MatfunError::NoSquareRoot => unreachable!("logm never returns NoSquareRoot"),
        })?;
        let l_finite = r.l.iter().all(|z| z.re.is_finite() && z.im.is_finite());
        if !l_finite {
            return Err(OpError::new(
                "E.NUMERICAL.OVERFLOW",
                "logm 的结果 L 含非有限值（f64 无法表示）。",
                "检查 A 的谱是否离零极近（对数会有很大的负实部）；可先缩放 A 后重试。",
            )
            .path("/A")
            .retryable(false));
        }
        if !r.residual.is_finite() || r.residual > 1e-6 {
            return Err(OpError::new(
                "E.NUMERICAL.NO_CONVERGENCE",
                if r.residual.is_finite() {
                    format!("logm 的逆残差 ‖expm(L) − A‖₁/‖A‖₁ = {:.3e}，超过 1e-6，结果不可依赖（E-11b）。", r.residual)
                } else {
                    "logm 的逆残差无法计算：expm(L) 溢出或含非有限值（E-11b）。".to_string()
                },
                "检查 A 是否严重非正规或接近分支割线（负实轴）；可先平衡/缩放 A 或改用 expm 的方案。",
            )
            .path("/A")
            .retryable(true));
        }
        let mut warnings = Vec::new();
        if r.non_principal {
            let eig: Vec<Value> = r.negative_real_eigenvalues.iter().map(|z| json!([num(z.re), num(z.im)])).collect();
            warnings.push(
                Warning::new(
                    "W.DOMAIN.NON_PRINCIPAL_BRANCH",
                    "A 有位于负实轴上的特征值：主对数不存在（特征值的虚部应在 (−π, π) 内严格小于 π）；本算子按上侧分支取 ln|λ| + iπ，返回的是非主对数（同 MATLAB 的警告）。",
                )
                .path("/A")
                .details(json!({"negative_real_eigenvalues": eig, "branch": "upper"})),
            );
        }
        if r.exitflag != 0 {
            warnings.push(
                Warning::new(
                    "W.NUMERICAL.MAX_SQUARE_ROOTS",
                    format!("逆缩放平方达到 {MAX_SQUARE_ROOTS} 次平方根仍未满足缩放判据（= MATLAB 的 exitflag = 1）；结果可能仍有部分精度，见 inverse_consistent。"),
                )
                .path("/A")
                .details(json!({"iterations": r.iterations, "max_square_roots": MAX_SQUARE_ROOTS})),
            );
        }
        ctx.check()?;
        let l_json = if r.complex_result { mat_c(&r.l) } else { mat_f64(&k::real_part(&r.l)) };
        let result = json!({
            "L": l_json,
            "exitflag": r.exitflag,
            "iterations": r.iterations,
            "principal": !r.non_principal,
            "residual": num(r.residual),
            "method": "schur_inverse_scaling_squaring",
        });
        let trust = json!({
            "convergence": {"applicable": true, "iterations": r.iterations, "exitflag": r.exitflag, "max_square_roots": MAX_SQUARE_ROOTS},
            "residual": {"inverse_residual": num(r.residual), "threshold": num(1e-8), "definition": "‖expm(L) − A‖₁ / ‖A‖₁"},
            "condition": {"note": "not estimated in this version"},
            "error_estimate": {"inverse_residual": num(r.residual), "basis": "‖expm(L) − A‖₁/‖A‖₁ is the inverse consistency residual computed with the shared expm kernel"},
            "checks": {"inverse_consistent": r.residual <= 1e-8, "all_finite": true},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"principal": !r.non_principal, "complex_result": r.complex_result, "negative_real_eigenvalues": r.negative_real_eigenvalues.len()}
        });
        let _ = U;
        Ok(Output { result, trust, warnings })
    }
}
