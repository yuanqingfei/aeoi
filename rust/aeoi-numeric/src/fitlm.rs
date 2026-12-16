//! stats.regression.fitlm — linear regression model summary (spec 10.86, v0.4.57).
//!
//! MATLAB: `mdl = fitlm(X, y)` (default intercept) and `fitlm(X, y, 'Intercept', false)`.
//! The design matrix is [1, X] when the intercept is on, else X. The least-squares fit is the same
//! `kernels::linreg` fit as regress/polyfit (RI-1); coefficient t-tests and the model F-test use
//! `kernels::dist`. Rows with NaN in y or X are skipped (MATLAB); ±Inf is rejected. The response is
//! centered for R² / adjusted R² / F when the model has an intercept, and uncentered (sum y²) when
//! intercept = false, matching MATLAB's no-intercept convention. The F-test uses the number of
//! predictors as numerator degrees of freedom in both cases; for intercept = false it tests the
//! no-intercept model against the zero model.
use aeoi_core::error::{ask_user, OpError, Warning};
use aeoi_core::kernels::dist::{f_upper, t_two_sided};
use aeoi_core::kernels::linreg::{ls_fit, RankDeficient};
use aeoi_core::kernels::sum::neumaier;
use aeoi_core::matrix::{parse_array, Array, Elems};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Fitlm, "stats.regression.fitlm");

const COND_WARN: f64 = 1e10;
const U: f64 = f64::EPSILON / 2.0;
const RESOLVE: f64 = 1e4;

pub struct In {
    y: Vec<f64>,
    x: Vec<f64>,
    n: usize,
    p: usize,
    intercept: bool,
    used: Vec<usize>,
}

fn dense(v: &Value, path: &str, host: &HostCtx) -> Result<(Vec<f64>, Vec<usize>), OpError> {
    match parse_array(v, path, host, true)? {
        Array::Dense(d) => {
            let data = match &d.data {
                Elems::F64(x) => x.clone(),
                Elems::I64(x) => x.iter().map(|&t| t as f64).collect(),
                Elems::C128(_) => {
                    return Err(OpError::new(
                        "E.VALIDATION.DTYPE",
                        format!("{path} 是复数（c128）；stats.regression.fitlm 0.4.0 只支持实数数据。"),
                        "把实部和虚部分别作为两个自变量。",
                    )
                    .path(&format!("{path}/dtype")))
                }
                Elems::Bool(_) => {
                    return Err(OpError::new(
                        "E.VALIDATION.DTYPE",
                        format!("{path} 的 dtype 是 bool，需要数值。"),
                        "把它转成 f64。",
                    )
                    .path(&format!("{path}/dtype")))
                }
            };
            if let Some(k) = data.iter().position(|t| t.is_infinite()) {
                return Err(OpError::new(
                    "E.VALIDATION.NON_FINITE",
                    format!("{path} 的第 {k} 个元素是 ±Inf；NaN 表示缺失（该行被跳过），±Inf 没有意义。"),
                    "修正或删除这个观测。",
                )
                .path(&format!("{path}/data/{k}")));
            }
            Ok((data, d.shape.clone()))
        }
        Array::Sparse(_) => Err(OpError::new(
            "E.VALIDATION.SHAPE",
            format!("{path} 不接受稀疏编码。"),
            "用稠密矩阵。",
        )
        .path(path)),
    }
}

impl Operator for Fitlm {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let (y, ys) = dense(&args["y"], "/y", host)?;
        let (x, xs) = dense(&args["X"], "/X", host)?;
        if ys.len() != 1 {
            return Err(OpError::new(
                "E.VALIDATION.SHAPE",
                format!("y 的 shape 是 {ys:?}；要求一维 [n]。"),
                "y 是 n 个观测的响应向量。",
            )
            .path("/y/shape"));
        }
        let n = y.len();
        let lim_rows = self.meta.manifest["limits"]["max_rows"].as_u64().unwrap() as usize;
        if n > lim_rows {
            return Err(OpError::new(
                "E.RESOURCE.INPUT_TOO_LARGE",
                format!("观测数 {n} 超过上限 {lim_rows}。"),
                "分批拟合或先汇总数据。",
            )
            .path("/y/shape"));
        }
        let p = match xs.as_slice() {
            [r, c] if *r == n => *c,
            [r] if *r == n => 1,
            _ => {
                return Err(OpError::new(
                    "E.VALIDATION.SHAPE",
                    format!("X 的 shape 是 {xs:?}，y 有 {n} 个观测；X 要是 [n, p]：每行一个观测，每列一个自变量（不含截距）。"),
                    "检查 X 是否转置了，以及 y 与 X 的行是否一一对应。",
                )
                .path("/X/shape")
                .detail("n", json!(n)))
            }
        };
        if p == 0 {
            return Err(OpError::new(
                "E.VALIDATION.SHAPE",
                "X 没有列。",
                "至少给一个自变量；只要截距的模型请显式给出一个非常数列或改用其他算子。",
            )
            .path("/X/shape"));
        }
        let lim = self.meta.manifest["limits"]["max_columns"].as_u64().unwrap() as usize;
        let intercept = args.get("intercept").and_then(|v| v.as_bool()).unwrap_or(true);
        let p_est = p + intercept as usize;
        if p_est > lim {
            return Err(OpError::new(
                "E.RESOURCE.INPUT_TOO_LARGE",
                format!("模型系数个数 {p_est}（含截距 {intercept}）超过上限 {lim}（稠密 QR）。"),
                "减少自变量。",
            )
            .path("/X/shape"));
        }
        let used: Vec<usize> = (0..n).filter(|&i| y[i].is_finite() && (0..p).all(|j| x[i * p + j].is_finite())).collect();
        if used.len() <= p_est {
            return Err(OpError::new(
                "E.VALIDATION.SHAPE",
                format!("有效观测（y 与 X 都不含 NaN 的行）只有 {} 个，模型系数 {p_est} 个（含截距 {intercept}）；至少要有 {} 个才可估计误差方差。", used.len(), p_est + 1),
                "增加观测或减少自变量；也可以把 intercept 设为 false（少一个系数）。",
            )
            .path("/X/shape")
            .detail("rows_used", json!(used.len()))
            .detail("n_parameters", json!(p_est)));
        }
        Ok((In { y, x, n, p, intercept, used }, Vec::new()))
    }
    fn estimate(&self, i: &In) -> Option<Value> {
        let p_est = i.p + i.intercept as usize;
        Some(json!({"n": i.n, "p": p_est, "flops": 2.0 * (i.used.len() as f64) * (p_est as f64).powi(2)}))
    }
    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let (n, p, m) = (i.n, i.p, i.used.len());
        let p_est = p + i.intercept as usize;
        let mut terms = Vec::with_capacity(p_est);
        if i.intercept {
            terms.push("(Intercept)".to_string());
        }
        for j in 1..=p {
            terms.push(format!("x{j}"));
        }
        let yu: Vec<f64> = i.used.iter().map(|&r| i.y[r]).collect();
        let mut v = Vec::with_capacity(m * p_est);
        for &r in &i.used {
            if i.intercept {
                v.push(1.0);
            }
            for j in 0..p {
                v.push(i.x[r * p + j]);
            }
        }
        ctx.check()?;
        let fit = ls_fit(&v, m, p_est, &yu).map_err(|RankDeficient { column, rank }| {
            let term = terms.get(column).cloned().unwrap_or_else(|| format!("column {}", column));
            let advice = if i.intercept && column > 0 {
                "删除与前面列共线的自变量；如果 X 已含常数列，也可以把 intercept 设为 false。"
            } else {
                "删除冗余的自变量（例如与前面列共线的列）。"
            };
            OpError::new(
                "E.VALIDATION.RANK_DEFICIENT",
                format!("设计矩阵的列线性相关（列缩放后的数值秩 {rank} < {p_est}；第 {} 列 {term} 可由前面的列表示）：系数不唯一，回归统计量没有意义。", column + 1),
                advice,
            )
            .path("/X")
            .detail("rank", json!(rank))
            .detail("column", json!(column))
            .detail("term", json!(term))
            .remedy(ask_user("fitlm_drop_column", &format!("设计矩阵第 {} 列（{term}）与前面的列共线：要删除哪个自变量，或是否把 intercept 设为 false？", column + 1)))
        })?;
        let df = m - p_est;
        let sse = fit.rn * fit.rn;
        let s2 = sse / df as f64;
        let rmse = s2.sqrt();
        let b = fit.p.clone();
        let dg = fit.diag_inv_normal();
        let std_errors: Vec<f64> = dg.iter().map(|q| rmse * q.sqrt()).collect();
        let t: Vec<f64> = b.iter().zip(&std_errors).map(|(bj, sj)| bj / sj).collect();
        let p_values: Vec<f64> = t.iter().map(|&tv| t_two_sided(tv, df as f64)).collect();
        // Response decomposition. With an intercept, SST is centered; without it, MATLAB uses the
        // uncentered SST = Σ y² (the "no intercept" convention, fixed in MATLAB 2020b).
        let ybar = if i.intercept { neumaier(yu.iter().copied()) / m as f64 } else { 0.0 };
        let tss = if i.intercept {
            neumaier(yu.iter().map(|y| (y - ybar) * (y - ybar)))
        } else {
            neumaier(yu.iter().map(|y| y * y))
        };
        let yhat: Vec<f64> = yu.iter().zip(&fit.r).map(|(y, r)| y - r).collect();
        let ssr = if i.intercept {
            neumaier(yhat.iter().map(|yh| (yh - ybar) * (yh - ybar)))
        } else {
            neumaier(yhat.iter().map(|yh| yh * yh))
        };
        let r_squared = if tss > 0.0 { 1.0 - sse / tss } else { f64::NAN };
        let adjusted_r_squared = if tss > 0.0 {
            1.0 - ((m - 1) as f64 / (m - p_est) as f64) * (sse / tss)
        } else {
            f64::NAN
        };
        let f_statistic = if s2 > 0.0 {
            (ssr / p as f64) / s2
        } else if ssr > 0.0 {
            f64::INFINITY
        } else {
            f64::NAN
        };
        let f_p_value = f_upper(f_statistic, p as f64, df as f64);
        let yinf = yu.iter().fold(0.0f64, |a, y| a.max(y.abs()));
        let noise = (m as f64).sqrt() * U * yinf * fit.kappa1.max(1.0);
        let resolved = fit.rn > RESOLVE * noise;
        let finite = b.iter().chain(&std_errors).all(|v| v.is_finite());
        let col = |v: &[f64]| v.iter().map(|x| num(*x)).collect::<Vec<_>>();
        let result = json!({
            "b": {"dtype": "f64", "shape": [p_est], "data": col(&b)},
            "std_errors": {"dtype": "f64", "shape": [p_est], "data": col(&std_errors)},
            "t": {"dtype": "f64", "shape": [p_est], "data": col(&t)},
            "p_values": {"dtype": "f64", "shape": [p_est], "data": col(&p_values)},
            "terms": terms,
            "has_intercept": i.intercept,
            "r_squared": num(r_squared),
            "adjusted_r_squared": num(adjusted_r_squared),
            "rmse": num(rmse),
            "sse": num(sse),
            "sst": num(tss),
            "ssr": num(ssr),
            "dof": df,
            "n_parameters": p_est,
            "f_statistic": num(f_statistic),
            "f_p_value": num(f_p_value),
            "rows_used": m,
            "skipped_rows": n - m,
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"backward_error": num(fit.eta), "threshold": num(fit.threshold), "residual_norm": num(fit.rn), "rounding_level": num(noise), "resolved_factor": RESOLVE, "definition": "‖Vsᵀ(y − V·b)‖₂ / (‖Vs‖_F·(‖r‖₂ + ‖Vs‖_F‖D·b‖₂))，Vs = V·D⁻¹，D = V 的列 2-范数（与 regress/polyfit 同一内核）"},
            "condition": {"kappa1_estimate": num(fit.kappa1), "of": "R·D⁻¹（V = QR，只含有效行）", "estimator": "Hager–Higham 1-范数估计，下界"},
            "error_estimate": {"Db_rel_forward_2": num(fit.fwd), "basis": "‖D·(b̂ − b)‖₂/‖D·b‖₂ 的一阶界（Golub–Van Loan 5.3.8）；统计量的抽样误差见 std_errors"},
            "checks": {"backward_stable": fit.eta <= fit.threshold, "all_finite": finite, "statistics_resolved": resolved},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"refinement_steps": fit.refine_steps, "n_parameters": p_est, "terms": terms, "model": if i.intercept { "y = β0 + X·β + ε，ε 独立同分布 N(0, σ²)；σ̂² = SSE/(n − p − 1)" } else { "y = X·β + ε，ε 独立同分布 N(0, σ²)；σ̂² = SSE/(n − p)" }, "skipped_rows": n - m, "r_squared_definition": if i.intercept { "1 − SSE/Σ(y − ȳ)²" } else { "1 − SSE/Σy²（无截距的 MATLAB 约定）" }, "f_test": if i.intercept { "H0: 所有斜率 = 0（对比含截距的常数模型）" } else { "H0: 所有系数 = 0（对比零模型）" }}
        });
        let mut warnings = Vec::new();
        if !(fit.kappa1 <= COND_WARN) {
            warnings.push(Warning::new("W.NUMERICAL.ILL_CONDITIONED", format!("设计矩阵的列近似共线：κ₁(V·D⁻¹) ≈ {:.3e} > {COND_WARN:.0e}。对给定数据算得的系数仍然准确，但标准误很大、单个系数的解释不可靠。", fit.kappa1)).path("/X").details(json!({"kappa1_estimate": num(fit.kappa1), "threshold": COND_WARN})));
        }
        Ok(Output { result, trust, warnings })
    }
}
