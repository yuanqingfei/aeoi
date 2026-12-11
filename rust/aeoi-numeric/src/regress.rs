//! stats.regression.regress — multiple linear regression (MATLAB [b, bint, r, rint, stats] = regress(y, X, alpha)),
//! spec 10.77 (v0.4.50).
//!
//! Author's decisions (2026-12-11): the full MATLAB output plus per-coefficient standard errors, t values and
//! p values; no automatic intercept — X carries its own column of ones, as in MATLAB, and a model without an
//! (implied) constant gets W.DOMAIN.NO_CONSTANT because R² and F assume one. The least-squares fit is polyfit's
//! (aeoi-core::kernels::linreg: Householder QR, column-scaled rank test, refinement, RI-1); t and F
//! probabilities come from aeoi-core::kernels::dist. Rows with NaN in y or X are skipped (MATLAB); their
//! residuals and residual intervals are NaN.
use aeoi_core::error::{ask_user, modify_input, OpError, Warning};
use aeoi_core::kernels::dist::{f_upper, t_critical, t_two_sided};
use aeoi_core::kernels::linreg::{ls_fit, RankDeficient};
use aeoi_core::matrix::{parse_array, Array, Elems};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Regress, "stats.regression.regress");

/// κ₁ above which the fit warns (same threshold as polyfit).
const COND_WARN: f64 = 1e10;
const U: f64 = f64::EPSILON / 2.0;
/// ‖r‖ must exceed this multiple of the rounding level sqrt(m)·u·‖y‖∞·max(1, κ₁) for the statistics to mean anything.
const RESOLVE: f64 = 1e4;

pub struct In {
    y: Vec<f64>,
    x: Vec<f64>, // row-major n×p
    n: usize,
    p: usize,
    alpha: f64,
    used: Vec<usize>,
}

fn dense(v: &Value, path: &str, host: &HostCtx) -> Result<(Vec<f64>, Vec<usize>), OpError> {
    match parse_array(v, path, host, true)? {
        Array::Dense(d) => {
            let data = match &d.data {
                Elems::F64(x) => x.clone(),
                Elems::I64(x) => x.iter().map(|&t| t as f64).collect(),
                _ => return Err(OpError::new("E.VALIDATION.DTYPE", format!("{path} 需要实数（f64 或 i64）。"), "把它转成 f64。").path(&format!("{path}/dtype"))),
            };
            if let Some(k) = data.iter().position(|t| t.is_infinite()) {
                return Err(OpError::new("E.VALIDATION.NON_FINITE", format!("{path} 的第 {k} 个元素是 ±Inf；NaN 表示缺失（该行被跳过），Inf 没有意义。"), "修正或删除这个观测。").path(&format!("{path}/data/{k}")));
            }
            Ok((data, d.shape.clone()))
        }
        Array::Sparse(_) => Err(OpError::new("E.VALIDATION.SHAPE", format!("{path} 不接受稀疏编码。"), "用稠密矩阵。").path(path)),
    }
}

impl Operator for Regress {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let (y, ys) = dense(&args["y"], "/y", host)?;
        let (x, xs) = dense(&args["X"], "/X", host)?;
        if ys.len() != 1 {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("y 的 shape 是 {ys:?}；要求一维 [n]。"), "y 是 n 个观测的响应向量。").path("/y/shape"));
        }
        let n = y.len();
        let p = match xs.as_slice() {
            [r, c] if *r == n => *c,
            [r] if *r == n => 1,
            _ => {
                return Err(OpError::new("E.VALIDATION.SHAPE", format!("X 的 shape 是 {xs:?}，y 有 {n} 个观测；X 要是 [n, p]：每行一个观测，每列一个自变量（含常数列）。"), "检查 X 是否转置了，以及 y 与 X 的行是否一一对应。").path("/X/shape").detail("n", json!(n)));
            }
        };
        if p == 0 {
            return Err(OpError::new("E.VALIDATION.SHAPE", "X 没有列。", "至少给一列（例如全 1 列：只估计均值）。").path("/X/shape"));
        }
        let lim = self.meta.manifest["limits"]["max_columns"].as_u64().unwrap() as usize;
        if p > lim {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("{p} 列超过上限 {lim}（稠密 QR）。"), "减少自变量。").path("/X/shape"));
        }
        let used: Vec<usize> = (0..n).filter(|&i| y[i].is_finite() && (0..p).all(|j| x[i * p + j].is_finite())).collect();
        if used.len() <= p {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("有效观测（y 与 X 都不含 NaN 的行）只有 {} 个，自变量 {p} 个；至少要 p + 1 = {} 个才能估计误差方差与置信区间。", used.len(), p + 1), "补充观测，或减少自变量。").path("/y").detail("rows_used", json!(used.len())).detail("columns", json!(p)));
        }
        let alpha = args.get("alpha").and_then(|v| v.as_f64()).unwrap_or(0.05);
        Ok((In { y, x, n, p, alpha, used }, Vec::new()))
    }

    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let (n, p, m) = (i.n, i.p, i.used.len());
        let xu: Vec<f64> = i.used.iter().flat_map(|&r| (0..p).map(move |j| (r, j))).map(|(r, j)| i.x[r * p + j]).collect();
        let yu: Vec<f64> = i.used.iter().map(|&r| i.y[r]).collect();
        ctx.check()?;
        let fit = ls_fit(&xu, m, p, &yu).map_err(|RankDeficient { column, rank }| {
            OpError::new("E.VALIDATION.RANK_DEFICIENT", format!("X 的列线性相关（列缩放后的数值秩 {rank} < {p}；第 {column} 列可由前面的列表示）：系数不唯一，回归统计量没有意义。"), "删除冗余的列（例如重复的自变量、与常数列共线的虚拟变量），再调用。")
                .path("/X")
                .detail("rank", json!(rank))
                .detail("column", json!(column))
                .remedy(ask_user("drop_column", &format!("第 {column} 列与前面的列共线：要删掉哪一列？")))
        })?;
        let nu = (m - p) as f64;
        let b = fit.p.clone();
        let rn = fit.rn;
        let s2 = rn * rn / nu;
        let rmse = s2.sqrt();
        let tval = t_critical(i.alpha, nu);
        let dg = fit.diag_inv_normal();
        let se: Vec<f64> = dg.iter().map(|q| rmse * q.sqrt()).collect();
        let tstat: Vec<f64> = b.iter().zip(&se).map(|(bj, sj)| bj / sj).collect();
        let pval: Vec<f64> = tstat.iter().map(|&t| t_two_sided(t, nu)).collect();
        let bint: Vec<f64> = b.iter().zip(&se).flat_map(|(bj, sj)| [bj - tval * sj, bj + tval * sj]).collect();
        // residual intervals (MATLAB regress; Chatterjee–Hadi, Belsley et al. eq. 2.26)
        let mut hat = fit.hat_diag(m);
        let ok: Vec<bool> = hat.iter().map(|h| (1.0 - h) > (2.0 * U).sqrt()).collect();
        for (h, o) in hat.iter_mut().zip(&ok) {
            if !o {
                *h = 1.0;
            }
        }
        let (ser, tr): (Vec<f64>, f64) = if nu > 1.0 {
            let tr = t_critical(i.alpha, nu - 1.0);
            let ser = (0..m)
                .map(|k| {
                    if !ok[k] {
                        return f64::INFINITY;
                    }
                    let denom = (nu - 1.0) * (1.0 - hat[k]);
                    let sigmai = (nu * s2 / (nu - 1.0) - fit.r[k] * fit.r[k] / denom).max(0.0).sqrt();
                    (1.0 - hat[k]).sqrt() * sigmai
                })
                .collect();
            (ser, tr)
        } else {
            ((0..m).map(|k| if ok[k] { (1.0 - hat[k]).sqrt() * rmse } else { f64::INFINITY }).collect(), tval)
        };
        let mut r_full = vec![f64::NAN; n];
        let mut rint = vec![f64::NAN; 2 * n];
        let mut outliers = Vec::new();
        for (k, &row) in i.used.iter().enumerate() {
            let rk = fit.r[k];
            r_full[row] = rk;
            rint[2 * row] = rk - tr * ser[k];
            rint[2 * row + 1] = rk + tr * ser[k];
            if rint[2 * row] > 0.0 || rint[2 * row + 1] < 0.0 {
                outliers.push(row);
            }
        }
        // R², F (MATLAB: RSS = ‖ŷ − ȳ‖², TSS = ‖y − ȳ‖²)
        let ybar = yu.iter().sum::<f64>() / m as f64;
        let yhat: Vec<f64> = yu.iter().zip(&fit.r).map(|(y, r)| y - r).collect();
        let tss: f64 = yu.iter().map(|v| (v - ybar) * (v - ybar)).sum();
        let rss: f64 = yhat.iter().map(|v| (v - ybar) * (v - ybar)).sum();
        let r2 = 1.0 - rn * rn / tss;
        let (fstat, pf) = if p > 1 {
            let f = (rss / (p - 1) as f64) / s2;
            (f, f_upper(f, (p - 1) as f64, nu))
        } else {
            (f64::NAN, f64::NAN)
        };
        // constant term: a column of ones, or ones in the column space (MATLAB's implied-constant test)
        let ones_col = (0..p).any(|j| (0..m).all(|k| xu[k * p + j] == 1.0));
        let has_constant = ones_col || {
            let b0 = fit.qr.solve_r(&fit.qr.qt(&vec![1.0; m]));
            let dev: f64 = (0..m).map(|k| (1.0 - (0..p).map(|j| xu[k * p + j] * b0[j]).sum::<f64>()).abs()).sum();
            dev <= m as f64 * f64::EPSILON.sqrt()
        };
        let mut warnings = Vec::new();
        if !has_constant {
            let mut w = Warning::new("W.DOMAIN.NO_CONSTANT", "X 没有常数列（也不能组合出常数）：R²、F 与其 p 值按“含截距”的定义计算，对过原点的模型没有通常的含义（R² 可能为负）。系数、置信区间与残差不受影响。")
                .path("/X")
                .details(json!({"affects": ["/stats", "/stats_vector"]}));
            if n * (p + 1) <= 20_000 {
                let aug: Vec<Value> = (0..n).flat_map(|r| std::iter::once(json!(1.0)).chain((0..p).map(move |j| (r, j)).map(|(r, j)| num(i.x[r * p + j])))).collect();
                w = w.remedy(modify_input("add_intercept", "在 X 前面加一列全 1（模型增加截距项，系数含义改变）", "medium", true, json!([{"op": "replace", "path": "/X", "value": {"dtype": "f64", "shape": [n, p + 1], "data": aug}}])));
            }
            warnings.push(w.remedy(ask_user("intercept", "模型是否应当有截距项？")));
        }
        if !(fit.kappa1 <= COND_WARN) {
            warnings.push(Warning::new("W.NUMERICAL.ILL_CONDITIONED", format!("X 的列近似共线：κ₁(X·D⁻¹) ≈ {:.3e} > {COND_WARN:.0e}。对给定数据算得的系数仍然准确，但它们的标准误很大、彼此高度相关，单个系数的解释不可靠。", fit.kappa1)).path("/X").details(json!({"kappa1_estimate": num(fit.kappa1), "threshold": COND_WARN})));
        }
        let finite = b.iter().chain(&se).all(|v| v.is_finite());
        // RG-6: the inferential statistics rest on ‖r‖; when ‖r‖ is at the level of rounding noise (an exact fit)
        // they are rounding artefacts
        let yinf = yu.iter().fold(0.0f64, |a, v| a.max(v.abs()));
        let noise = (m as f64).sqrt() * U * yinf * fit.kappa1.max(1.0);
        let resolved = rn > RESOLVE * noise;
        let col = |v: &[f64]| v.iter().map(|x| num(*x)).collect::<Vec<_>>();
        let result = json!({
            "b": {"dtype": "f64", "shape": [p], "data": col(&b)},
            "bint": {"dtype": "f64", "shape": [p, 2], "data": col(&bint)},
            "r": {"dtype": "f64", "shape": [n], "data": col(&r_full)},
            "rint": {"dtype": "f64", "shape": [n, 2], "data": col(&rint)},
            "stats": {"r_squared": num(r2), "f_statistic": num(fstat), "f_p_value": num(pf), "error_variance": num(s2)},
            "stats_vector": [num(r2), num(fstat), num(pf), num(s2)],
            "std_errors": {"dtype": "f64", "shape": [p], "data": col(&se)},
            "t": {"dtype": "f64", "shape": [p], "data": col(&tstat)},
            "p_values": {"dtype": "f64", "shape": [p], "data": col(&pval)},
            "dof": m - p,
            "rows_used": m,
            "alpha": i.alpha,
            "t_critical": num(tval),
            "has_constant": has_constant,
            "outliers": outliers,
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"backward_error": num(fit.eta), "threshold": num(fit.threshold), "residual_norm": num(rn), "rounding_level": num(noise), "resolved_factor": RESOLVE, "definition": "‖Xsᵀ(y − X·b)‖₂ / (‖Xs‖_F·(‖r‖₂ + ‖Xs‖_F‖D·b‖₂))，Xs = X·D⁻¹，D = X 的列 2-范数（与 polyfit 同一内核）"},
            "condition": {"kappa1_estimate": num(fit.kappa1), "of": "R·D⁻¹（X = QR，只含有效行）", "estimator": "Hager–Higham 1-范数估计，下界"},
            "error_estimate": {"Db_rel_forward_2": num(fit.fwd), "basis": "‖D·(b̂ − b)‖₂/‖D·b‖₂ 的一阶界（Golub–Van Loan 5.3.8）；统计量的抽样误差见 bint、std_errors"},
            "checks": {"backward_stable": fit.eta <= fit.threshold, "all_finite": finite, "statistics_resolved": resolved},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"refinement_steps": fit.refine_steps, "model": "y = X·b + ε，ε 独立同分布 N(0, σ²)；σ̂² = ‖r‖²/(n − p)", "rint": "留一残差区间（MATLAB regress）：r_i ± t_{1−α/2, ν−1}·sqrt(1 − h_i)·σ̂_(i)", "skipped_rows": n - m}
        });
        Ok(Output { result, trust, warnings })
    }
}
