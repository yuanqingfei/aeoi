//! linalg.system.solve — A·X = B for dense real A (spec 10.19, v0.4.10).
//!
//! Square A: LU with partial pivoting (row interchanges, first maximal |pivot|, LAPACK dgetf2 order),
//! then at most 3 steps of fixed-precision iterative refinement with the residual computed in compensated
//! arithmetic (Dot2). Overdetermined A (m > n): Householder QR (LAPACK dgeqr2 convention), least-squares
//! solution R x = Qᵀ b. Underdetermined A (m < n): E.DOMAIN.UNDERDETERMINED (author's decision, 2026-11-25).
//! Own implementations (no nalgebra LU/QR) so that the transposed solves needed by the 1-norm condition
//! estimator (Hager/Higham, LAPACK dlacn2 without the parallel-vector heuristic) use the same factors.
//!
//! With fallback = "exact" (LS-10), an overdetermined system stopped by the QR rank test is solved from
//! exact normal equations of the stored binary64 data, and each component is rounded once. Off by default.
use aeoi_core::error::{ask_user, modify_input, OpError, Warning};
use aeoi_core::matrix::{parse_array, Array, Elems};
use aeoi_core::kernels::dense::*;
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(LinSolve, "linalg.system.solve");

const U: f64 = f64::EPSILON / 2.0;
const MAX_REFINE: usize = 3;

pub(crate) fn rank_assessment(a: &[f64], m: usize, n: usize, known: Option<usize>,
                              estimate: Option<usize>, trigger: &str) -> Value {
    let mut out = json!({"input_basis":"binary64", "max_rank":m.min(n),
                         "numerical_rank":estimate, "trigger":trigger});
    let compressed = if known.is_none() { structural_rank(a, m, n) } else { None };
    match known.or(compressed).map(Ok).unwrap_or_else(|| exact_rank(a, m, n)) {
        Ok(rank) => {
            out["exact_rank"] = json!(rank);
            out["verification"] = json!(if compressed.is_some() { "exact_proportional_reduction" } else { "exact_rational" });
            out["verdict"] = json!(if rank == m.min(n) { "full_rank" } else { "rank_deficient" });
        }
        Err(reason) => {
            out["verdict"] = json!("inconclusive");
            out["reason"] = json!(reason);
        }
    }
    out
}

fn rank_stop(a: &[f64], m: usize, n: usize, known: Option<usize>, estimate: Option<usize>, trigger: &str) -> OpError {
    let evidence = rank_assessment(a, m, n, known, estimate, trigger);
    let (code, message) = match evidence["exact_rank"].as_u64() {
        Some(r) if r < n as u64 => ("E.NUMERICAL.SINGULAR",
            format!("存储矩阵的精确秩为 {r}，小于列数 {n}，无法确定唯一解。")),
        Some(_) => ("E.NUMERICAL.RANK_UNRELIABLE",
            format!("存储矩阵精确满列秩（{n}），但浮点分解未通过数值秩检查，停止求解。")),
        None => ("E.NUMERICAL.RANK_UNRELIABLE",
            "浮点分解未通过数值秩检查，精确秩未确定，停止求解。".to_string()),
    };
    OpError::new(code, message, "检查输入尺度与数据精度，必要时用高精度求解。不能仅凭数值秩估计删列。")
        .path("/A").detail("rank_assessment", evidence)
        .remedy(ask_user("check_rank", "请核对输入精度与变量尺度，是否需要最小范数解？"))
}

pub struct In {
    target: Option<f64>,
    m: usize,
    n: usize,
    k: usize,
    a: Vec<f64>, // row-major m×n
    b: Vec<f64>, // row-major m×k
    b_vector: bool,
    refine: bool,
    exact_fallback: bool,
}

const EXACT_METHOD: &str = "exact_normal_equations";

/// Row-major dense real matrix from a parsed array: (rows, cols, data, was_1d).
pub(crate) fn real_rows(v: &Value, path: &str, host: &HostCtx) -> Result<(usize, usize, Vec<f64>, bool), OpError> {
    let arr = parse_array(v, path, host, false)?;
    match arr {
        Array::Dense(d) => {
            let (r, c, one_d) = match d.shape.as_slice() {
                [r, c] => (*r, *c, false),
                [r] => (*r, 1, true),
                _ => return Err(OpError::new("E.VALIDATION.SHAPE", format!("{path} 的维数是 {}，这里只接受向量或二维矩阵。", d.shape.len()), "传入 [m, n] 矩阵或 [m] 向量。").path(path)),
            };
            let data = match &d.data {
                Elems::F64(x) => x.clone(),
                Elems::I64(x) => x.iter().map(|&t| t as f64).collect(),
                Elems::C128(_) => return Err(OpError::new("E.VALIDATION.DTYPE", format!("{path} 是复数（c128）；linalg.system.solve 0.4.0 只解实数方程组。"), "复数方程组可写成 2n 维实数方程组 [Re −Im; Im Re]，或等以后的复数版本。").path(&format!("{path}/dtype"))),
                Elems::Bool(_) => return Err(OpError::new("E.VALIDATION.DTYPE", format!("{path} 的 dtype 是 bool，需要数值。"), "把它转成 f64。").path(&format!("{path}/dtype"))),
            };
            Ok((r, c, data, one_d))
        }
        Array::Sparse(s) => {
            let dm = s.to_dense_f64();
            let mut data = Vec::with_capacity(dm.len());
            for i in 0..dm.nrows() {
                for j in 0..dm.ncols() {
                    data.push(dm[(i, j)]);
                }
            }
            Ok((dm.nrows(), dm.ncols(), data, false))
        }
    }
}

impl Operator for LinSolve {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let (m, n, a, a_1d) = real_rows(&args["A"], "/A", host)?;
        if a_1d && m > 1 {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("A 是一维的（长度 {m}）；系数矩阵要写成 [m, n]。"), "按 row-major 给出 shape [m, n]；1×1 方程写 shape [1, 1]。").path("/A/shape"));
        }
        let (bm, k, b, b_1d) = real_rows(&args["b"], "/b", host)?;
        if m == 0 || n == 0 || k == 0 {
            return Err(OpError::new("E.VALIDATION.SHAPE", "A 或 b 是空的。", "给出非空的 A 与 b。").path("/A"));
        }
        if bm != m {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("A 有 {m} 行，b 有 {bm} 行；A·X = b 要求行数相同。"), "检查 b 是否需要转置（列向量写成 shape [m] 或 [m, 1]），以及 A 是否按 row-major 录入。")
                .path("/b/shape")
                .detail("A_shape", json!([m, n]))
                .detail("b_shape", json!(if b_1d { vec![bm] } else { vec![bm, k] })));
        }
        if m < n {
            return Err(OpError::new("E.DOMAIN.UNDERDETERMINED", format!("A 是 {m}×{n}（方程少于未知数），解不唯一。本算子只解方阵与超定（最小二乘）方程组。"), "补足方程（增加约束），或说明要哪一个解（例如最小范数解）；最小范数解将来作为另一个方法提供。")
                .path("/A/shape")
                .detail("m", json!(m))
                .detail("n", json!(n))
                .remedy(ask_user("which_solution", "方程不够：要补充哪些约束，或要哪一种解（最小范数、稀疏……）")));
        }
        let lim = self.meta.manifest["limits"]["max_dimension"].as_u64().unwrap() as usize;
        if m > lim || n > lim {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("A 是 {m}×{n}，超过单次上限 {lim}（稠密 O(n³) 求解）。"), "大型稀疏方程组需要迭代法或稀疏分解（另设算子）。").path("/A/shape"));
        }
        let lim_k = self.meta.manifest["limits"]["max_rhs"].as_u64().unwrap() as usize;
        if k > lim_k {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("b 有 {k} 列，超过上限 {lim_k}。"), "分批求解。").path("/b/shape"));
        }
        let refine = args.get("refinement").and_then(|v| v.as_str()).unwrap_or("auto") == "auto";
        let exact_fallback = args.get("fallback").and_then(|v| v.as_str()) == Some("exact");
        Ok((In { target: args["target_relative_error"].as_f64(), m, n, k, a, b, b_vector: b_1d, refine, exact_fallback }, Vec::new()))
    }

    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let (m, n, k) = (i.m, i.n, i.k);
        let col = |v: &[f64], j: usize| -> Vec<f64> { (0..m).map(|r| v[r * k + j]).collect() };
        let mut x_all = vec![0.0f64; n * k];
        let mut warnings = Vec::new();
        let anorm1 = norm1(&i.a, m, n);
        let anorm_inf = norm_inf_mat(&i.a, m, n);
        let afro = i.a.iter().map(|v| v * v).sum::<f64>().sqrt();
        let (mut eta_worst, mut fwd_worst, mut res2): (f64, f64, Vec<f64>) = (0.0, 0.0, Vec::with_capacity(k));
        let mut refine_steps = 0usize;
        let method;
        let kappa1;
        let backward_ok;
        let threshold;
        if m == n {
            method = "lu_partial_pivoting";
            let lu = lu_factor(&i.a, n);
            if let Some(p) = lu.zero_pivot {
                let mut e = rank_stop(&i.a, m, n, None, None, "lu_zero_pivot")
                    .detail("zero_pivot_step", json!(p));
                if i.exact_fallback {
                    e = e.detail("fallback", json!({"policy": "exact", "status": "not_applicable", "reason": "square_system"}));
                }
                return Err(e);
            }
            let inv1 = inv_norm1_estimate(n, &|v| lu.solve(v), &|v| lu.solve_t(v));
            kappa1 = anorm1 * inv1;
            threshold = 10.0 * n as f64 * U;
            for j in 0..k {
                let b = col(&i.b, j);
                let (x, steps) = lu_solve_refined(&lu, &i.a, n, &b, if i.refine { MAX_REFINE } else { 0 });
                refine_steps = refine_steps.max(steps);
                let r = residual_dd(&i.a, m, n, &x, &b);
                let eta = norm_inf(&r) / (anorm_inf * norm_inf(&x) + norm_inf(&b)).max(f64::MIN_POSITIVE);
                eta_worst = eta_worst.max(eta);
                fwd_worst = fwd_worst.max(kappa1 * eta);
                res2.push(norm2(&r));
                for (r_i, v) in x.iter().enumerate() {
                    x_all[r_i * k + j] = *v;
                }
                ctx.check()?;
            }
            backward_ok = eta_worst <= threshold;
            let rcond = 1.0 / kappa1;
            if !(rcond >= f64::EPSILON) {
                warnings.push(Warning::new("W.NUMERICAL.ILL_CONDITIONED", format!("A 接近奇异：rcond = {rcond:.3e} < ε（κ₁ ≈ {kappa1:.3e}）。解的相对误差可能达到 κ·η ≈ {fwd_worst:.1e}，结果可能没有有效数字。")).path("/A").details(json!({"rcond": num(rcond), "kappa1_estimate": num(kappa1)})));
            }
        } else {
            method = "householder_qr";
            let qr = qr_factor(&i.a, m, n);
            let rmax = (0..n).map(|j| qr.r(j, j).abs()).fold(0.0, f64::max);
            let tol_rank = m.max(n) as f64 * U * rmax;
            if let Some(j) = (0..n).find(|&j| qr.r(j, j).abs() <= tol_rank) {
                let rank = (0..n).filter(|&j| qr.r(j, j).abs() > tol_rank).count();
                let stop = |known| rank_stop(&i.a, m, n, known, Some(rank), "qr_threshold")
                    .detail("rank_estimate", json!(rank)).detail("n", json!(n))
                    .detail("diagonal_index", json!(j)).detail("threshold", num(tol_rank));
                if i.exact_fallback {
                    return exact_solution(&i, ctx, &qr, rank, j, tol_rank, &stop);
                }
                let e = stop(None);
                let proven = e.details["rank_assessment"]["verdict"] == "full_rank";
                return Err(if proven {
                    e.remedy(modify_input("exact_fallback", "Solve the same least-squares problem in exact rational arithmetic (same mathematical definition; bounded work)",
                        "medium", false, json!([{"op": "add", "path": "/fallback", "value": "exact"}])))
                } else { e });
            }
            let inv1 = inv_norm1_estimate(n, &|v| qr.solve_r(v), &|v| qr.solve_rt(v));
            let rnorm1 = (0..n).map(|j| (0..=j).map(|ii| qr.r(ii, j).abs()).sum::<f64>()).fold(0.0, f64::max);
            kappa1 = rnorm1 * inv1;
            threshold = 10.0 * m as f64 * U;
            for j in 0..k {
                let b = col(&i.b, j);
                let c = qr.qt(&b);
                let x = qr.solve_r(&c);
                let r = residual_dd(&i.a, m, n, &x, &b);
                let atr = at_r_dd(&i.a, m, n, &r);
                let (rn, xn) = (norm2(&r), norm2(&x));
                // optimality of the least-squares solution: ‖Aᵀr‖₂ / (‖A‖_F·(‖r‖₂ + ‖A‖_F‖x‖₂))
                let eta = norm2(&atr) / (afro * (rn + afro * xn)).max(f64::MIN_POSITIVE);
                eta_worst = eta_worst.max(eta);
                // first-order LS sensitivity (Golub–Van Loan 5.3.8): ε(2κ + κ²·‖r‖/(‖A‖‖x‖)), ε = η
                fwd_worst = fwd_worst.max(eta * (2.0 * kappa1 + kappa1 * kappa1 * rn / (afro * xn).max(f64::MIN_POSITIVE)));
                res2.push(rn);
                for (r_i, v) in x.iter().enumerate() {
                    x_all[r_i * k + j] = *v;
                }
                ctx.check()?;
            }
            backward_ok = eta_worst <= threshold;
            if !(1.0 / kappa1 >= f64::EPSILON) {
                warnings.push(Warning::new("W.NUMERICAL.ILL_CONDITIONED", format!("A 的列接近线性相关：κ₁(R) ≈ {kappa1:.3e}，rcond < ε。")).path("/A").details(json!({"rcond": num(1.0 / kappa1), "kappa1_estimate": num(kappa1)})));
            }
        }
        let finite = x_all.iter().all(|v| v.is_finite());
        let x_val = if i.b_vector { json!({"dtype": "f64", "shape": [n], "data": x_all.iter().map(|v| num(*v)).collect::<Vec<_>>()}) } else { json!({"dtype": "f64", "shape": [n, k], "data": x_all.iter().map(|v| num(*v)).collect::<Vec<_>>()}) };
        let res_val = if i.b_vector { num(res2[0]) } else { json!({"dtype": "f64", "shape": [k], "data": res2.iter().map(|v| num(*v)).collect::<Vec<_>>()}) };
        let result = json!({
            "x": x_val,
            "residual_norm": res_val,
            "method": method,
            "shape": {"m": m, "n": n, "rhs": k, "kind": if m == n { "square" } else { "overdetermined" }},
            "refinement_steps": refine_steps, // max over right-hand sides
        });
        let eta_def = if m == n { "‖b − A·x‖∞ / (‖A‖∞‖x‖∞ + ‖b‖∞)（范数后向误差，Rigal–Gaches）" } else { "‖Aᵀ(b − A·x)‖₂ / (‖A‖_F·(‖r‖₂ + ‖A‖_F‖x‖₂))（最小二乘最优性）" };
        let mut trust = json!({
            "convergence": {"applicable": false},
            "residual": {"backward_error": num(eta_worst), "threshold": num(threshold), "definition": format!("{eta_def}；残差用补偿算术（Dot2）计算，取各列最大")},
            "condition": {"kappa1_estimate": num(kappa1), "rcond": num(1.0 / kappa1), "of": if m == n { "A" } else { "R（A = QR）" }, "estimator": "Hager–Higham 1-范数估计（LAPACK dlacn2 思路），下界，通常与真值相差不到 3 倍"},
            "error_estimate": {"x_rel_forward_inf": num(fwd_worst), "basis": if m == n { "一阶界 ‖Δx‖/‖x‖ ≲ κ₁·η" } else { "一阶界 η·(2κ + κ²·‖r‖/(‖A‖‖x‖))（Golub–Van Loan 5.3.8）" }},
            "checks": {"backward_stable": backward_ok, "all_finite": finite},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"refinement": if i.refine { "auto" } else { "none" }, "norm1_A": num(anorm1)}
        });
        if let Some(target) = i.target {
            ctx.check()?;
            let mut review = aeoi_core::kernels::AccuracyReview::automatic();
            let check = review_system(&i.a, &i.b, &x_all, (m, n, k), None, target, &mut review);
            if check == Err("rank_mismatch") {
                trust["error_estimate"]["rank_assessment"] =
                    rank_assessment(&i.a, m, n, review.system_rank(), Some(n), "rank_mismatch");
            }
            trust["error_estimate"]["accuracy_assessment"] = crate::matrix::assessment("/x", target, check, &review);
            ctx.check()?;
        }
        Ok(Output { result, trust, warnings })
    }
}

/// LS-10: solve a full-column-rank system the QR rank test refused. Everything reported about /x is
/// recomputed for the rounded vector that is returned; only the condition estimate comes from the QR.
fn exact_solution(i: &In, ctx: &ExecCtx, qr: &Qr, rank: usize, diagonal: usize, tol_rank: f64,
                  stop: &dyn Fn(Option<usize>) -> OpError) -> Result<Output, OpError> {
    let (m, n, k) = (i.m, i.n, i.k);
    let mut review = aeoi_core::kernels::AccuracyReview::automatic();
    let solved = exact_least_squares(&i.a, &i.b, (m, n, k), &mut review, &|| ctx.check().is_ok());
    let failed = |e: OpError, reason: &str| e.detail("fallback", json!({
        "policy": "exact", "status": "failed", "reason": reason, "review_budget": crate::matrix::budget_json(&review)}));
    let exact = match solved {
        Ok(s) => s,
        Err(INTERRUPTED) => {
            ctx.check()?; // E.RESOURCE.TIMEOUT
            return Err(failed(stop(None), INTERRUPTED));
        }
        Err(reason) => return Err(failed(stop(review.system_rank()), reason)),
    };
    let overflow = || failed(OpError::new("E.NUMERICAL.OVERFLOW",
        "精确最小二乘解或其残差超出 binary64 的有限范围，不返回。", "把 A 或 b 按 2 的幂缩放后重新求解，再还原尺度。")
        .path("/A").detail("rank_assessment", rank_assessment(&i.a, m, n, Some(n), Some(rank), "qr_threshold"))
        .remedy(ask_user("rescale", "解超出双精度范围，能否改用更合适的单位或变量尺度？")), "not_representable");
    let x = exact.nearest().ok_or_else(&overflow)?;
    ctx.check()?;
    let (eta, res2) = exact.optimality(&x).ok_or_else(&overflow)?;
    if res2.iter().any(|v| !v.is_finite()) {
        return Err(overflow());
    }
    let forward = exact.relative_inf(&x).unwrap_or(f64::INFINITY);
    let threshold = 10.0 * m as f64 * U;
    // The refused R is evidence of near dependence, never of accuracy.
    let kappa1 = if (0..n).all(|j| qr.r(j, j) != 0.0) {
        let inv1 = inv_norm1_estimate(n, &|v| qr.solve_r(v), &|v| qr.solve_rt(v));
        (0..n).map(|j| (0..=j).map(|r| qr.r(r, j).abs()).sum::<f64>()).fold(0.0, f64::max) * inv1
    } else {
        f64::INFINITY
    };
    let kappa1 = if kappa1.is_finite() { kappa1 } else { f64::INFINITY };
    let warnings = vec![Warning::new("W.NUMERICAL.ILL_CONDITIONED", format!(
        "浮点 QR 的数值秩为 {rank}，小于 n = {n}，已按 fallback = exact 改用精确有理求解。返回的是存储数据的解，但 A 的微小改动就可能大幅改变它。"))
        .path("/A").details(json!({"rcond": num(1.0 / kappa1), "kappa1_estimate": num(kappa1), "numerical_rank": rank}))];
    let data = |v: &[f64]| v.iter().map(|t| num(*t)).collect::<Vec<_>>();
    let result = json!({
        "x": {"dtype": "f64", "shape": if i.b_vector { vec![n] } else { vec![n, k] }, "data": data(&x)},
        "residual_norm": if i.b_vector { num(res2[0]) } else { json!({"dtype": "f64", "shape": [k], "data": data(&res2)}) },
        "method": EXACT_METHOD,
        "shape": {"m": m, "n": n, "rhs": k, "kind": "overdetermined"},
        "refinement_steps": 0,
    });
    let mut trust = json!({
        "convergence": {"applicable": false},
        "residual": {"backward_error": num(eta), "threshold": num(threshold), "definition": "‖Aᵀ(b − A·x)‖₂ / (‖A‖_F·(‖r‖₂ + ‖A‖_F‖x‖₂))（最小二乘最优性）；对返回的 x 用精确整数求和，取各列最大"},
        "condition": {"kappa1_estimate": num(kappa1), "rcond": num(1.0 / kappa1), "of": "R（A = QR，未通过秩检查）", "estimator": "Hager–Higham 1-范数估计，仅说明病态程度，不作为解的精度依据"},
        "error_estimate": {"x_rel_forward_inf": num(forward), "basis": "返回的 x 与精确最小二乘解逐列比较的 ∞-范数相对误差（精确计算，显示值经舍入）",
            "rank_assessment": rank_assessment(&i.a, m, n, Some(n), Some(rank), "qr_threshold")},
        "checks": {"backward_stable": eta <= threshold, "all_finite": true},
        "accuracy_grade": "B",
        "credentials": Value::Null,
        "derived": {"refinement": if i.refine { "auto" } else { "none" }, "norm1_A": num(norm1(&i.a, m, n)),
            "fallback": {"policy": "exact", "status": "used", "original_method": "householder_qr", "trigger": "qr_threshold",
                "diagonal_index": diagonal, "threshold": num(tol_rank), "method": EXACT_METHOD,
                "rounding": "nearest_binary64_per_component", "review_budget": crate::matrix::budget_json(&review)}}
    });
    if let Some(target) = i.target {
        trust["error_estimate"]["accuracy_assessment"] = crate::matrix::assessment("/x", target, exact.compare(&x, target), &review);
    }
    ctx.check()?;
    Ok(Output { result, trust, warnings })
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;

    fn call(args: Value) -> Value {
        LinSolve::new().call(&args, &HostCtx::default())
    }
    fn mat(r: usize, c: usize, d: &[f64]) -> Value {
        json!({"dtype": "f64", "shape": [r, c], "data": d})
    }
    fn xs(env: &Value) -> Vec<f64> {
        env["result"]["x"]["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect()
    }

    #[test]
    fn square_3x3() {
        // x = [1, -2, 3]
        let a = [4.0, -2.0, 1.0, -2.0, 4.0, -2.0, 1.0, -2.0, 4.0];
        let b = [4.0 * 1.0 + -2.0 * -2.0 + 3.0, -2.0 - 8.0 - 6.0, 1.0 + 4.0 + 12.0];
        let env = call(json!({"A": mat(3, 3, &a), "b": {"dtype": "f64", "shape": [3], "data": b}}));
        assert_eq!(env["status"], "ok", "{}", env["error"]);
        let x = xs(&env);
        assert_eq!(x, vec![1.0, -2.0, 3.0]);
        assert_eq!(env["result"]["method"], "lu_partial_pivoting");
        assert_eq!(env["trust"]["checks"]["backward_stable"], true);
    }

    #[test]
    fn least_squares_line_fit() {
        // fit y = c0 + c1 t through (0,1), (1,3), (2,5), (3,7.5)
        let a = [1.0, 0.0, 1.0, 1.0, 1.0, 2.0, 1.0, 3.0];
        let env = call(json!({"A": mat(4, 2, &a), "b": {"dtype": "f64", "shape": [4], "data": [1.0, 3.0, 5.0, 7.5]}}));
        assert_eq!(env["status"], "ok", "{}", env["error"]);
        let x = xs(&env);
        assert!((x[0] - 0.9).abs() < 1e-14 && (x[1] - 2.15).abs() < 1e-14, "{x:?}");
        assert_eq!(env["result"]["method"], "householder_qr");
        assert_eq!(env["trust"]["checks"]["backward_stable"], true);
    }

    #[test]
    fn errors() {
        let e = call(json!({"A": mat(2, 3, &[1.0; 6]), "b": {"dtype": "f64", "shape": [2], "data": [1.0, 2.0]}}));
        assert_eq!(e["error"]["code"], "E.DOMAIN.UNDERDETERMINED");
        let e = call(json!({"A": mat(2, 2, &[1.0, 2.0, 2.0, 4.0]), "b": {"dtype": "f64", "shape": [2], "data": [1.0, 2.0]}}));
        assert_eq!(e["error"]["code"], "E.NUMERICAL.SINGULAR");
        let e = call(json!({"A": mat(2, 2, &[1.0, 0.0, 0.0, 1.0]), "b": {"dtype": "f64", "shape": [3], "data": [1.0, 2.0, 3.0]}}));
        assert_eq!(e["error"]["code"], "E.VALIDATION.SHAPE");
        let e = call(json!({"A": mat(3, 2, &[1.0, 2.0, 2.0, 4.0, 3.0, 6.0]), "b": {"dtype": "f64", "shape": [3], "data": [1.0, 2.0, 3.0]}}));
        assert_eq!(e["error"]["code"], "E.NUMERICAL.SINGULAR");
    }

    #[test]
    fn rank_stop_distinguishes_proof_from_threshold() {
        for (m, small, verdict, code) in [
            (3, 0., "rank_deficient", "E.NUMERICAL.SINGULAR"),
            (3, 1e-20, "full_rank", "E.NUMERICAL.RANK_UNRELIABLE"),
            (25, 1e-20, "full_rank", "E.NUMERICAL.RANK_UNRELIABLE"),
        ] {
            let mut a = vec![0.; 2*m];
            a[0] = 1.;
            a[3] = small;
            let e = call(json!({"A":mat(m,2,&a),"b":mat(m,1,&vec![1.;m])}));
            assert_eq!(e["error"]["code"], code, "{e}");
            assert_eq!(e["error"]["details"]["rank_assessment"]["verdict"], verdict);
            assert!(e["result"].is_null());
        }
    }

    /// Full column rank exactly, but the second column is far below the QR threshold.
    fn near_dependent(k: usize) -> Value {
        json!({"A": mat(3, 2, &[1., 1., 1., 1. + f64::EPSILON, 1., 1.]),
               "b": mat(3, k, &(0..3 * k).map(|t| [1., 2., 4., 0.5, 0., 3.][t % 6]).collect::<Vec<_>>())})
    }

    #[test]
    fn exact_fallback_is_opt_in_and_verified() {
        let mut args = near_dependent(1);
        let off = call(args.clone());
        assert_eq!(off["error"]["code"], "E.NUMERICAL.RANK_UNRELIABLE");
        assert!(off["result"].is_null() && off["error"]["details"].get("fallback").is_none());
        args["fallback"] = json!("none");
        assert_eq!(call(args.clone())["error"], off["error"], "explicit default");
        // The advertised patch is exactly the opt-in.
        let patch = off["error"]["remediation"].as_array().unwrap().iter().find(|r| r["id"] == "exact_fallback").unwrap();
        assert_eq!(patch["patch"], json!([{"op": "add", "path": "/fallback", "value": "exact"}]));
        args["fallback"] = json!("exact");
        args["target_relative_error"] = json!(0.);
        let on = call(args.clone());
        assert_eq!(on["status"], "ok_with_warnings", "{}", on["error"]);
        // Rows 1 and 3 share x0 + x1 = 5/2 (mean of 1 and 4); row 2 adds eps*x1 = -1/2.
        let t = 2f64.powi(51);
        assert_eq!(xs(&on), vec![t + 2.5, -t]);
        assert_eq!(on["result"]["method"], EXACT_METHOD);
        assert_eq!(on["warnings"][0]["code"], "W.NUMERICAL.ILL_CONDITIONED");
        assert_eq!(on["trust"]["derived"]["fallback"]["status"], "used");
        assert_eq!(on["trust"]["error_estimate"]["rank_assessment"]["numerical_rank"], 1);
        assert_eq!(on["trust"]["error_estimate"]["rank_assessment"]["exact_rank"], 2);
        assert_eq!(on["trust"]["checks"], json!({"backward_stable": true, "all_finite": true}));
        let a = &on["trust"]["error_estimate"]["accuracy_assessment"];
        // Component 2^51 + 5/2 needs one bit below binary64's spacing of 1/2: representable, so exact.
        assert_eq!((&a["verdict"], &a["relative_error_rounded"]), (&json!("satisfied"), &json!(0.0)));
    }

    #[test]
    fn exact_fallback_reports_unattainable_targets_and_zero_reference() {
        let mut args = near_dependent(1);
        args["fallback"] = json!("exact");
        args["b"] = mat(3, 1, &[0.1, 0.2, 0.7]);
        args["target_relative_error"] = json!(0.);
        let e = call(args.clone());
        let a = &e["trust"]["error_estimate"]["accuracy_assessment"];
        assert_eq!(a["verdict"], "violated", "{a}");
        assert!(a["relative_error_rounded"].as_f64().unwrap() <= U);
        args["b"] = mat(3, 1, &[0.; 3]);
        let e = call(args.clone());
        assert_eq!(xs(&e), vec![0., 0.]);
        assert_eq!(e["trust"]["error_estimate"]["accuracy_assessment"]["verdict"], "satisfied");
        let mut two = near_dependent(2);
        two["fallback"] = json!("exact");
        let e = call(two.clone());
        assert_eq!(e["result"]["x"]["shape"], json!([2, 2]));
        assert_eq!(e["result"]["residual_norm"]["shape"], json!([2]));
        // Each column equals its own single-right-hand-side solve.
        let b = two["b"]["data"].as_array().unwrap().clone();
        for j in 0..2 {
            let col: Vec<f64> = (0..3).map(|r| b[2 * r + j].as_f64().unwrap()).collect();
            let one = call(json!({"A": two["A"], "b": mat(3, 1, &col), "fallback": "exact"}));
            assert_eq!(xs(&one), vec![xs(&e)[j], xs(&e)[2 + j]]);
        }
    }

    #[test]
    fn exact_fallback_failures_return_no_solution() {
        let run = |a: Value, b: Value| call(json!({"A": a, "b": b, "fallback": "exact"}));
        let check = |e: Value, code: &str, status: &str, reason: &str| {
            assert_eq!(e["error"]["code"], code, "{}", e["error"]);
            assert_eq!(e["error"]["details"]["fallback"]["status"], status);
            assert_eq!(e["error"]["details"]["fallback"]["reason"], reason);
            assert!(e["result"].is_null());
        };
        check(run(mat(3, 2, &[1., 2., 2., 4., 3., 6.]), mat(3, 1, &[1.; 3])), "E.NUMERICAL.SINGULAR", "failed", "rank_deficient");
        check(run(mat(2, 2, &[1., 2., 2., 4.]), mat(2, 1, &[1.; 2])), "E.NUMERICAL.SINGULAR", "not_applicable", "square_system");
        check(run(mat(3, 2, &[1., 0., 0., 1e-300, 0., 0.]), mat(3, 1, &[1., 1e20, 0.])), "E.NUMERICAL.OVERFLOW", "failed", "not_representable");
        let mut a = vec![0.; 130 * 2];
        a[0] = 1.;
        a[3] = 1e-20;
        check(run(mat(130, 2, &a), mat(130, 1, &[1.; 130])), "E.NUMERICAL.RANK_UNRELIABLE", "failed", "dimension_limit");
        let mut a = vec![0.; 24 * 23];
        for t in 0..23 { a[t * 24] = if t % 2 == 0 { 1e300 } else { 1e-300 }; }
        check(run(mat(24, 23, &a), mat(24, 1, &[1.; 24])), "E.NUMERICAL.RANK_UNRELIABLE", "failed", "work_budget");
    }

    #[test]
    fn exact_fallback_honours_the_deadline() {
        let op = LinSolve::new();
        let mut args = near_dependent(1);
        args["fallback"] = json!("exact");
        let (input, _) = op.validate(&args, &HostCtx::default()).ok().unwrap();
        let mut ctx = ExecCtx::new(0);
        ctx.deadline = std::time::Instant::now() - std::time::Duration::from_millis(1);
        assert_eq!(op.execute(input, &ctx).err().unwrap().code, "E.RESOURCE.TIMEOUT");
    }

    #[test]
    fn exact_fallback_leaves_accepted_solutions_unchanged() {
        for (m, n) in [(4, 2), (3, 3)] {
            let a: Vec<f64> = (0..m * n).map(|t| ((t * t + 3 * t) % 7) as f64 + if t % (n + 1) == 0 { 9. } else { 0. }).collect();
            let mut args = json!({"A": mat(m, n, &a), "b": mat(m, 1, &vec![1.; m]), "target_relative_error": 1e-12});
            let off = call(args.clone());
            args["fallback"] = json!("exact");
            let on = call(args);
            for key in ["status", "result", "trust", "warnings"] {
                assert_eq!(off[key], on[key], "{key}");
            }
        }
    }

    #[test]
    fn hilbert_is_flagged() {
        let n = 13;
        let a: Vec<f64> = (0..n * n).map(|t| 1.0 / ((t / n + t % n + 1) as f64)).collect();
        let env = call(json!({"A": mat(n, n, &a), "b": {"dtype": "f64", "shape": [n], "data": vec![1.0; n]}}));
        assert_eq!(env["status"], "ok_with_warnings", "{}", env["error"]);
        assert!(env["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.NUMERICAL.ILL_CONDITIONED"));
        let k = env["trust"]["condition"]["kappa1_estimate"].as_f64().unwrap();
        assert!(k > 1e17, "κ₁(H13) ≈ 4e18, estimate {k:e}");
    }
}
