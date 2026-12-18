//! optim.lsq.lsqnonlin and fit.nonlinear.lsqcurvefit (spec 10.61–10.62, v0.4.40) plus
//! optim.lsq.lsqlin (spec 10.63). The first two share kernels::lsq (Levenberg–Marquardt, thin SVD,
//! automatic-differentiation Jacobian — the same AD rule as fsolve FS-2). lsqlin does not use that
//! kernel: it rewrites the problem as the strictly convex QP that quadprog already solves (RI-1, X-4c).
use crate::expr::{check_name, eval_grad, expr_err, parse, parse_params, Node};
use crate::linsolve::real_rows;
use crate::optim::{bounds, infeasible, linear};
use aeoi_core::error::{ask_user, OpError, Warning};
use aeoi_core::kernels::dense::cholesky_detail;
use aeoi_core::kernels::lsq::{self, cond2, frobenius, jt_times, n2, ninf};
use aeoi_core::kernels::qp;
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Lsqnonlin, "optim.lsq.lsqnonlin");
operator_struct!(Lsqcurvefit, "fit.nonlinear.lsqcurvefit");
operator_struct!(Lsqlin, "optim.lsq.lsqlin");

const U: f64 = f64::EPSILON / 2.0;
const COND_WARN: f64 = 1e8;
const ETA_OK: f64 = 1e-8;
const ETA_HARD: f64 = 1e-6;

fn vj(v: &[f64]) -> Value {
    json!(v.iter().map(|x| num(*x)).collect::<Vec<_>>())
}
fn dot(a: &[f64], b: &[f64]) -> f64 {
    a.iter().zip(b).map(|(x, y)| x * y).sum()
}

/// Rectangular residual Jacobian: seed only the first `n` slots (the unknowns / parameters).
fn eval_fj(eqs: &[Node], vars: &[f64], n: usize) -> (Vec<f64>, Vec<f64>) {
    let m = eqs.len();
    let seed: Vec<Option<usize>> = (0..vars.len()).map(|k| if k < n { Some(k) } else { None }).collect();
    let mut f = Vec::with_capacity(m);
    let mut j = vec![0.0; m * n];
    for (r, e) in eqs.iter().enumerate() {
        let (v, g) = eval_grad(e, vars, &seed, n);
        f.push(v);
        j[r * n..(r + 1) * n].copy_from_slice(&g);
    }
    (f, j)
}

fn names_ok(names: &[String], path: &str) -> Result<(), OpError> {
    for (k, u) in names.iter().enumerate() {
        check_name(u).map_err(|m| OpError::new("E.VALIDATION.EXPRESSION", m, "换一个名字。").path(&format!("{path}/{k}")).detail("kind", json!("bad_name")))?;
        if names[..k].contains(u) {
            return Err(OpError::new("E.VALIDATION.EXPRESSION", format!("名字 '{u}' 重复。"), "每个名字只写一次。").path(&format!("{path}/{k}")).detail("kind", json!("duplicate_name")));
        }
    }
    Ok(())
}

fn finish_lm(
    x: &[f64],
    r: &[f64],
    j: &[f64],
    m: usize,
    n: usize,
    s: &lsq::LsqSolution,
    names: &[String],
    extra: serde_json::Map<String, Value>,
    method: &str,
    lb: &[f64],
    ub: &[f64],
) -> Result<Output, OpError> {
    let g = jt_times(j, r, m, n);
    let gs = lsq::scaled_projected_gradient(j, r, x, lb, ub, m, n);
    let eta = lsq::scaled_stationarity(j, r, x, lb, ub, m, n);
    let rn = n2(r);
    let resnorm = rn * rn;
    let feasible = x.iter().zip(lb).zip(ub).all(|((&v, &l), &u)| v >= l && v <= u);
    let (lo, up, fixed) = lsq::active_bounds(x, lb, ub);
    let mut lam_lo = vec![0.0; n];
    let mut lam_up = vec![0.0; n];
    for i in 0..n {
        let at_lo = lb[i] == ub[i] || (lb[i].is_finite() && x[i] <= lb[i]);
        let at_up = lb[i] == ub[i] || (ub[i].is_finite() && x[i] >= ub[i]);
        if at_lo && g[i] > 0.0 {
            lam_lo[i] = g[i];
        }
        if at_up && g[i] < 0.0 {
            lam_up[i] = -g[i];
        }
    }
    let best = json!({
        "x": x.iter().map(|v| num(*v)).collect::<Vec<_>>(),
        "residual_2": num(rn),
        "resnorm": num(resnorm),
        "iterations": s.iters,
        "stationarity": num(eta),
    });
    if s.svd_failed {
        return Err(OpError::new("E.NUMERICAL.NO_CONVERGENCE", "当前雅可比的薄 SVD 没有收敛，无法继续 Levenberg–Marquardt 迭代。", "换一个初值再试；details.best 是目前最好的点。").path("/").detail("best", best).remedy(ask_user("better_x0", "能否给一个更接近解的初值？")));
    }
    if !s.converged || eta > ETA_HARD {
        let why = if eta > ETA_HARD && s.converged {
            format!("迭代停在驻定残差 η = {eta:.3e} > 1e-6 的点上（E-11b），不能当作已收敛的驻点返回。")
        } else if s.stalled {
            format!("阻尼 λ 已增大到无法再下降，当前 ‖r‖₂ = {rn:.3e}，η = {eta:.3e}。")
        } else {
            format!("{} 次迭代后仍未收敛，当前 ‖r‖₂ = {rn:.3e}，η = {eta:.3e}。", s.iters)
        };
        return Err(OpError::new("E.NUMERICAL.NO_CONVERGENCE", why, "换一个初值（details.best 是目前最好的点）；或检查残差是否有有限的驻点。").path("/").detail("best", best).remedy(ask_user("better_x0", "能否给一个更接近解的初值，或说明参数大概在什么范围？")));
    }
    let mut warnings = Vec::new();
    if let Some(k2) = cond2(&s.singular_values) {
        if k2 > COND_WARN {
            warnings.push(Warning::new("W.NUMERICAL.ILL_CONDITIONED", format!("驻点处雅可比的 κ₂ ≈ {k2:.3e} > 1e8：拟合可能对数据或初值敏感，有效数字会减少。")).path("/").details(json!({"jacobian_kappa2": num(k2), "threshold": COND_WARN})));
        }
    }
    let finite = x.iter().chain(r.iter()).all(|v| v.is_finite()) && resnorm.is_finite();
    let small = eta <= ETA_OK;
    let solution: serde_json::Map<String, Value> = names.iter().zip(x).map(|(k, v)| (k.clone(), num(*v))).collect();
    let mut result = json!({
        "x": vj(x),
        "solution": solution,
        "residual": vj(r),
        "resnorm": num(resnorm),
        "iterations": s.iters,
        "evaluations": 1 + s.evals,
        "damping": num(s.damping),
        "jacobian": "automatic_differentiation",
        "bounds_used": {"lb": vj(lb), "ub": vj(ub)},
        "active_bounds": {"lower": lo, "upper": up, "fixed": fixed},
        "lambda": {"lower": vj(&lam_lo), "upper": vj(&lam_up)},
    });
    if let Value::Object(map) = &mut result {
        map.extend(extra);
    }
    let trust = json!({
        "convergence": {"applicable": true, "converged": true, "iterations": s.iters, "criterion": "尺度不变停止：η_rel = ‖D⁻¹g^P‖₂/(‖(JD⁻¹)_F‖_F‖r‖₂) ≤ gtol，或 r 与 g_s 同时相对 x0 下降（r ≤ 1e-12·r0 且 ‖D⁻¹g^P‖∞ ≤ gtol·‖D⁻¹g^P(x0)‖∞），或逐变量 |δ_j| ≤ 1e-10·|x_j| 且 ‖Dδ‖∞ ≤ 1e-10·max(1,‖r‖∞)，或 r = 0；D_j = ‖J_{:,j}‖₂，g^P 为投影梯度"},
        "residual": {"residual_2": num(rn), "resnorm": num(resnorm), "stationarity": num(eta), "grad_inf": num(ninf(&gs)), "definition": "η_s = ‖D⁻¹g^P‖₂ / (‖(J D⁻¹)_F‖_F·‖r‖₂ + ‖r‖₂ + 1)，D_j = ‖J_{:,j}‖₂（零列取 1），F 为自由列（未冻结）；无界时即 ‖D⁻¹Jᵀr‖₂ / (‖J D⁻¹‖_F‖r‖₂+‖r‖₂+1)，见 e-11b"},
        "condition": {"jacobian_kappa2": cond2(&s.singular_values).map(num).unwrap_or(Value::Null), "jacobian_frobenius": num(frobenius(j)), "jacobian_scaling": "column (D_j = ||J_{:,j}||_2)"},
        "error_estimate": {"applicable": false, "note": "成功是 ½‖r‖² 的驻点，不是 r = 0；驻定残差见 residual.stationarity"},
        "checks": {"residual_small": small, "feasible": feasible, "all_finite": finite},
        "accuracy_grade": "B",
        "credentials": Value::Null,
        "derived": {"method": method, "jacobian_scaling": "column", "damping_definition": "λ in (J_sᵀJ_s + λI)δ_s = −g_s, J_s = J D⁻¹（有界时只取自由列）"}
    });
    Ok(Output { result, trust, warnings })
}

// ======================================================================================== lsqnonlin
pub struct InLn {
    unknowns: Vec<String>,
    eqs: Vec<Node>,
    vars0: Vec<f64>,
    lb: Vec<f64>,
    ub: Vec<f64>,
    x0_effective: Vec<f64>,
    max_iter: usize,
}

impl Operator for Lsqnonlin {
    type Input = InLn;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, _host: &HostCtx) -> Result<(InLn, Vec<Warning>), OpError> {
        let mut w: Vec<Warning> = Vec::new();
        let unknowns: Vec<String> = args["unknowns"].as_array().unwrap().iter().map(|v| v.as_str().unwrap().to_string()).collect();
        let lim_n = self.meta.manifest["limits"]["max_unknowns"].as_u64().unwrap() as usize;
        if unknowns.len() > lim_n {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("{} 个未知量超过上限 {lim_n}。", unknowns.len()), "减少未知量。").path("/unknowns"));
        }
        if unknowns.is_empty() {
            return Err(OpError::new("E.VALIDATION.SHAPE", "未知量是空的。", "至少给出一个未知量。").path("/unknowns"));
        }
        names_ok(&unknowns, "/unknowns")?;
        let n = unknowns.len();
        let srcs: Vec<String> = args["residuals"].as_array().unwrap().iter().map(|v| v.as_str().unwrap().to_string()).collect();
        let lim_m = self.meta.manifest["limits"]["max_residuals"].as_u64().unwrap() as usize;
        if srcs.is_empty() {
            return Err(OpError::new("E.VALIDATION.SHAPE", "残差是空的。", "至少给出一个残差表达式。").path("/residuals"));
        }
        if srcs.len() > lim_m {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("{} 个残差超过上限 {lim_m}。", srcs.len()), "减少残差个数。").path("/residuals"));
        }
        let x0: Vec<f64> = args["x0"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        if x0.len() != n {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("x0 有 {} 个值、{n} 个未知量。", x0.len()), "x0 按 unknowns 的顺序给出每个未知量的初值。").path("/x0").detail("expected_length", json!(n)));
        }
        let (pn, pv) = parse_params(&args["params"], &unknowns)?;
        let (lb, ub) = bounds(args, n)?;
        let mut x0_eff = Vec::with_capacity(n);
        let mut clamped = Vec::new();
        for j in 0..n {
            let v = x0[j].clamp(lb[j], ub[j]);
            x0_eff.push(v);
            if v != x0[j] {
                clamped.push(j);
            }
        }
        if !clamped.is_empty() {
            let details = json!({"indices": clamped, "original": clamped.iter().map(|&j| num(x0[j])).collect::<Vec<_>>(), "effective": clamped.iter().map(|&j| num(x0_eff[j])).collect::<Vec<_>>()});
            w.push(Warning::new("W.VALIDATION.INITIAL_CLAMPED", format!("x0 有 {} 个分量越界，已按 MATLAB 的做法投影到 [lb, ub] 内再求解；结果对应投影后的初值。", clamped.len())).path("/x0").details(details));
        }
        let mut names = unknowns.clone();
        names.extend(pn);
        let mut eqs = Vec::with_capacity(srcs.len());
        for (k, s) in srcs.iter().enumerate() {
            eqs.push(parse(s, &names).map_err(|e| expr_err(&format!("/residuals/{k}"), s, e))?);
        }
        let mut vars0 = x0_eff.clone();
        vars0.extend(pv);
        let max_iter = self.meta.manifest["limits"]["max_iterations"].as_u64().unwrap() as usize;
        Ok((InLn { unknowns, eqs, vars0, lb, ub, x0_effective: x0_eff, max_iter }, w))
    }
    fn execute(&self, i: InLn, ctx: &ExecCtx) -> Result<Output, OpError> {
        let n = i.unknowns.len();
        let m = i.eqs.len();
        let mut vars = i.vars0.clone();
        let (r, j) = eval_fj(&i.eqs, &vars, n);
        if r.iter().chain(j.iter()).any(|v| !v.is_finite()) {
            let k = r.iter().position(|v| !v.is_finite()).unwrap_or(0);
            return Err(OpError::new("E.NUMERICAL.NON_FINITE_EVALUATION", format!("残差（或其导数）在 x0 处不是有限值（第 {k} 个残差附近）。"), "检查残差在初值处是否有除零、log 或 sqrt 的负参数；换一个初值。").path("/x0"));
        }
        let params = vars[n..].to_vec();
        let eqs = &i.eqs;
        let s = lsq::levenberg_marquardt_bounded(
            &mut |x: &[f64]| {
                let mut v = x.to_vec();
                v.extend_from_slice(&params);
                eval_fj(eqs, &v, n)
            },
            vars[..n].to_vec(),
            r,
            j,
            &i.lb,
            &i.ub,
            i.max_iter,
            &|| ctx.check(),
        )?;
        vars[..n].copy_from_slice(&s.x);
        let method = if i.lb.iter().zip(&i.ub).any(|(l, u)| l.is_finite() || u.is_finite()) { "投影 Levenberg–Marquardt + 活动集 + 自动微分雅可比 + 薄 SVD（共享内核）" } else { "Levenberg–Marquardt + 自动微分雅可比 + 薄 SVD（共享内核）" };
        let mut extra = serde_json::Map::new();
        extra.insert("x0_effective".into(), vj(&i.x0_effective));
        finish_lm(&s.x, &s.residual, &s.jacobian, m, n, &s, &i.unknowns, extra, method, &i.lb, &i.ub)
    }
}

// ======================================================================================== lsqcurvefit
pub struct InLc {
    parameters: Vec<String>,
    expr: Node,
    var_index: usize,
    xdata: Vec<f64>,
    ydata: Vec<f64>,
    vars0: Vec<f64>, // [parameters…, variable, extra params…]
    lb: Vec<f64>,
    ub: Vec<f64>,
    p0_effective: Vec<f64>,
    max_iter: usize,
}

fn eval_curve(expr: &Node, vars: &mut [f64], var_index: usize, xdata: &[f64], ydata: &[f64], n: usize) -> (Vec<f64>, Vec<f64>) {
    let m = xdata.len();
    let seed: Vec<Option<usize>> = (0..vars.len()).map(|k| if k < n { Some(k) } else { None }).collect();
    let mut r = Vec::with_capacity(m);
    let mut j = vec![0.0; m * n];
    for i in 0..m {
        vars[var_index] = xdata[i];
        let (v, g) = eval_grad(expr, vars, &seed, n);
        r.push(v - ydata[i]);
        j[i * n..(i + 1) * n].copy_from_slice(&g);
    }
    (r, j)
}

impl Operator for Lsqcurvefit {
    type Input = InLc;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, _host: &HostCtx) -> Result<(InLc, Vec<Warning>), OpError> {
        let mut w: Vec<Warning> = Vec::new();
        let parameters: Vec<String> = args["parameters"].as_array().unwrap().iter().map(|v| v.as_str().unwrap().to_string()).collect();
        let lim_n = self.meta.manifest["limits"]["max_parameters"].as_u64().unwrap() as usize;
        if parameters.len() > lim_n {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("{} 个参数超过上限 {lim_n}。", parameters.len()), "减少参数个数。").path("/parameters"));
        }
        if parameters.is_empty() {
            return Err(OpError::new("E.VALIDATION.SHAPE", "参数是空的。", "至少给出一个参数。").path("/parameters"));
        }
        names_ok(&parameters, "/parameters")?;
        let n = parameters.len();
        let variable = args.get("variable").and_then(|v| v.as_str()).unwrap_or("x").to_string();
        check_name(&variable).map_err(|m| OpError::new("E.VALIDATION.EXPRESSION", m, "换一个自变量名。").path("/variable").detail("kind", json!("bad_name")))?;
        if parameters.iter().any(|p| p == &variable) {
            return Err(OpError::new("E.VALIDATION.EXPRESSION", format!("自变量名 '{variable}' 与参数名重复。"), "给自变量或参数换一个名字。").path("/variable").detail("kind", json!("duplicate_name")));
        }
        let xdata: Vec<f64> = args["xdata"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        let ydata: Vec<f64> = args["ydata"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        if xdata.len() != ydata.len() {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("xdata 有 {} 个点、ydata 有 {} 个点。", xdata.len(), ydata.len()), "xdata 与 ydata 必须一样长。").path("/ydata").detail("expected_length", json!(xdata.len())));
        }
        if xdata.is_empty() {
            return Err(OpError::new("E.VALIDATION.SHAPE", "xdata 是空的。", "至少给出一个数据点。").path("/xdata"));
        }
        let lim_m = self.meta.manifest["limits"]["max_data_points"].as_u64().unwrap() as usize;
        if xdata.len() > lim_m {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("{} 个数据点超过上限 {lim_m}。", xdata.len()), "减少数据点，或分批拟合。").path("/xdata"));
        }
        let p0: Vec<f64> = args["p0"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        if p0.len() != n {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("p0 有 {} 个值、{n} 个参数。", p0.len()), "p0 按 parameters 的顺序给出每个参数的初值。").path("/p0").detail("expected_length", json!(n)));
        }
        let mut reserved = parameters.clone();
        reserved.push(variable.clone());
        let (pn, pv) = parse_params(&args["params"], &reserved)?;
        let (lb, ub) = bounds(args, n)?;
        let mut p0_eff = Vec::with_capacity(n);
        let mut clamped = Vec::new();
        for j in 0..n {
            let v = p0[j].clamp(lb[j], ub[j]);
            p0_eff.push(v);
            if v != p0[j] {
                clamped.push(j);
            }
        }
        if !clamped.is_empty() {
            let details = json!({"indices": clamped, "original": clamped.iter().map(|&j| num(p0[j])).collect::<Vec<_>>(), "effective": clamped.iter().map(|&j| num(p0_eff[j])).collect::<Vec<_>>()});
            w.push(Warning::new("W.VALIDATION.INITIAL_CLAMPED", format!("p0 有 {} 个分量越界，已按 MATLAB 的做法投影到 [lb, ub] 内再求解；结果对应投影后的初值。", clamped.len())).path("/p0").details(details));
        }
        let mut names = reserved;
        names.extend(pn);
        let src = args["expression"].as_str().unwrap();
        let expr = parse(src, &names).map_err(|e| expr_err("/expression", src, e))?;
        let mut vars0 = p0_eff.clone();
        vars0.push(0.0); // placeholder for the independent variable
        vars0.extend(pv);
        let var_index = n;
        let max_iter = self.meta.manifest["limits"]["max_iterations"].as_u64().unwrap() as usize;
        Ok((InLc { parameters, expr, var_index, xdata, ydata, vars0, lb, ub, p0_effective: p0_eff, max_iter }, w))
    }
    fn execute(&self, i: InLc, ctx: &ExecCtx) -> Result<Output, OpError> {
        let n = i.parameters.len();
        let m = i.xdata.len();
        let mut vars = i.vars0.clone();
        let (r, j) = eval_curve(&i.expr, &mut vars, i.var_index, &i.xdata, &i.ydata, n);
        if r.iter().chain(j.iter()).any(|v| !v.is_finite()) {
            let k = r.iter().position(|v| !v.is_finite()).unwrap_or(0);
            return Err(OpError::new("E.NUMERICAL.NON_FINITE_EVALUATION", format!("模型（或其导数）在 p0 处对第 {k} 个数据点不是有限值。"), "检查模型在初值与该 xdata 处是否有除零、log 或 sqrt 的负参数；换一个初值。").path("/p0"));
        }
        // freeze everything except the first n slots (the parameters)
        let frozen = vars.clone();
        let expr = i.expr;
        let var_index = i.var_index;
        let xdata = i.xdata.clone();
        let ydata = i.ydata.clone();
        let s = lsq::levenberg_marquardt_bounded(
            &mut |p: &[f64]| {
                let mut v = frozen.clone();
                v[..n].copy_from_slice(p);
                eval_curve(&expr, &mut v, var_index, &xdata, &ydata, n)
            },
            vars[..n].to_vec(),
            r,
            j,
            &i.lb,
            &i.ub,
            i.max_iter,
            &|| ctx.check(),
        )?;
        let yfit: Vec<f64> = s.residual.iter().zip(&i.ydata).map(|(ri, yi)| ri + yi).collect();
        let mut extra = serde_json::Map::new();
        extra.insert("yfit".into(), vj(&yfit));
        extra.insert("p0_effective".into(), vj(&i.p0_effective));
        let method = if i.lb.iter().zip(&i.ub).any(|(l, u)| l.is_finite() || u.is_finite()) { "投影 Levenberg–Marquardt 曲线拟合 + 活动集 + 自动微分雅可比 + 薄 SVD（与 lsqnonlin 同一内核）" } else { "Levenberg–Marquardt 曲线拟合 + 自动微分雅可比 + 薄 SVD（与 lsqnonlin 同一内核）" };
        finish_lm(&s.x, &s.residual, &s.jacobian, m, n, &s, &i.parameters, extra, method, &i.lb, &i.ub)
    }
}

// ======================================================================================== lsqlin
pub struct InLl {
    m: usize,
    n: usize,
    c: Vec<f64>, // row-major m×n
    d: Vec<f64>, // length m
    h: Vec<f64>, // 2 CᵀC, n×n
    f: Vec<f64>, // −2 Cᵀd
    a: Vec<Vec<f64>>,
    b: Vec<f64>,
    aeq: Vec<Vec<f64>>,
    beq: Vec<f64>,
    lb: Vec<f64>,
    ub: Vec<f64>,
}

impl Operator for Lsqlin {
    type Input = InLl;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(InLl, Vec<Warning>), OpError> {
        let (cm, cn, c, c_1d) = real_rows(&args["C"], "/C", host)?;
        if c_1d {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("C 是一维的（长度 {cm}）；系数矩阵要写成 [m, n]。"), "按 row-major 给出 shape [m, n]。").path("/C/shape"));
        }
        if cm == 0 || cn == 0 {
            return Err(OpError::new("E.VALIDATION.SHAPE", "C 是空的。", "给出非空的 C。").path("/C/shape"));
        }
        let lim_n = self.meta.manifest["limits"]["max_variables"].as_u64().unwrap() as usize;
        let lim_m = self.meta.manifest["limits"]["max_rows"].as_u64().unwrap() as usize;
        if cn > lim_n {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("{cn} 个变量超过上限 {lim_n}（稠密有效集法）。"), "大规模问题需要稀疏 / 内点法（以后的方法）。").path("/C"));
        }
        if cm > lim_m {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("{cm} 行超过上限 {lim_m}。"), "减少方程个数。").path("/C"));
        }
        let (dm, dk, d, d_1d) = real_rows(&args["d"], "/d", host)?;
        let (d_rows, d_cols) = if d_1d { (dm, 1usize) } else { (dm, dk) };
        if !d_1d && dk != 1 {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("d 的 shape 是 [{dm}, {dk}]；本版本只接受一个右端项（[m] 或 [m, 1]）。"), "把多个右端项分成多次调用。").path("/d/shape"));
        }
        if d_rows != cm || d_cols != 1 && !d_1d && dk != 1 {
            // d_rows compared to m
        }
        if d_rows != cm {
            let shape = if d_1d { format!("[{dm}]") } else { format!("[{dm}, {dk}]") };
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("d 的 shape 是 {shape}，与 C 的行数 m = {cm} 不一致。"), "d 必须是 [m] 或 [m, 1]。").path("/d/shape"));
        }
        // H = 2 CᵀC, f = −2 Cᵀd
        let mut h = vec![0.0; cn * cn];
        for i in 0..cn {
            for k in i..cn {
                let mut s = 0.0;
                for r in 0..cm {
                    s += c[r * cn + i] * c[r * cn + k];
                }
                h[i * cn + k] = 2.0 * s;
                h[k * cn + i] = 2.0 * s;
            }
        }
        let mut f = vec![0.0; cn];
        for i in 0..cn {
            let mut s = 0.0;
            for r in 0..cm {
                s += c[r * cn + i] * d[r];
            }
            f[i] = -2.0 * s;
        }
        if let Err((j, pv)) = cholesky_detail(&h, cn) {
            return Err(OpError::new("E.DOMAIN.NOT_POSITIVE_DEFINITE", format!("C 不是列满秩：等价 Hessian H = 2CᵀC 不是正定的（Cholesky 第 {j} 列的主元 d = {pv:.3e} ≤ 0）。本版本只解严格凸问题（与 quadprog QP-1 相同）；秩亏或欠定的无约束问题请用 linalg.system.lstsq。"), "检查 C 的列是否线性相关，或补上能把解定唯一的约束；无约束秩亏时改用 lstsq。")
                .path("/C")
                .detail("failed_column", json!(j))
                .detail("pivot", num(pv))
                .remedy(ask_user("rank", "C 是否本来就秩亏？无约束时是否应改用 linalg.system.lstsq？")));
        }
        let (a, b, aeq, beq) = linear(args, cn)?;
        let (lb, ub) = bounds(args, cn)?;
        Ok((InLl { m: cm, n: cn, c, d, h, f, a, b, aeq, beq, lb, ub }, Vec::new()))
    }
    fn execute(&self, i: InLl, ctx: &ExecCtx) -> Result<Output, OpError> {
        let n = i.n;
        let m = i.m;
        let mut a = i.a.clone();
        let mut b = i.b.clone();
        let mut lrow = vec![None; n];
        let mut urow = vec![None; n];
        for j in 0..n {
            if i.lb[j].is_finite() {
                let mut r = vec![0.0; n];
                r[j] = -1.0;
                lrow[j] = Some(a.len());
                a.push(r);
                b.push(-i.lb[j]);
            }
            if i.ub[j].is_finite() {
                let mut r = vec![0.0; n];
                r[j] = 1.0;
                urow[j] = Some(a.len());
                a.push(r);
                b.push(i.ub[j]);
            }
        }
        let max_it = self.meta.manifest["limits"]["max_iterations"].as_u64().unwrap() as usize;
        let s = match qp::solve(&i.h, &i.f, &a, &b, &i.aeq, &i.beq, max_it.min(50 * (n + a.len() + i.aeq.len()).max(10))) {
            Ok(s) => s,
            Err(qp::QpError::Infeasible) => return Err(infeasible("约束没有可行解（线性规划第一阶段找不到可行点）。".into())),
            Err(qp::QpError::IterationLimit) => return Err(OpError::new("E.NUMERICAL.NO_CONVERGENCE", "有效集迭代达到上限。", "问题可能高度退化（许多约束在最优点同时起作用且线性相关）；删去多余的约束后重试。").path("/")),
        };
        ctx.check()?;
        let x = s.p;
        let m0 = i.a.len();
        let ineqlin: Vec<f64> = s.lam_ineq[..m0].to_vec();
        let lower: Vec<f64> = (0..n).map(|j| lrow[j].map(|r| s.lam_ineq[r]).unwrap_or(0.0)).collect();
        let upper: Vec<f64> = (0..n).map(|j| urow[j].map(|r| s.lam_ineq[r]).unwrap_or(0.0)).collect();
        let eqlin = s.lam_eq.clone();
        // residual Cx − d and resnorm
        let residual: Vec<f64> = (0..m).map(|r| dot(&i.c[r * n..(r + 1) * n], &x) - i.d[r]).collect();
        let resnorm = residual.iter().map(|v| v * v).sum::<f64>();
        // KKT of the equivalent QP (QP-4, same thresholds)
        let hx: Vec<f64> = (0..n).map(|r| dot(&i.h[r * n..(r + 1) * n], &x)).collect();
        let grad: Vec<f64> = (0..n).map(|r| hx[r] + i.f[r]).collect();
        let mut st = grad.clone();
        for (r, row) in i.a.iter().enumerate() {
            for j in 0..n {
                st[j] += row[j] * ineqlin[r];
            }
        }
        for (r, row) in i.aeq.iter().enumerate() {
            for j in 0..n {
                st[j] += row[j] * eqlin[r];
            }
        }
        for j in 0..n {
            st[j] += upper[j] - lower[j];
        }
        let gscale = grad.iter().chain(&i.f).fold(1.0f64, |m, v| m.max(v.abs()));
        let stat = st.iter().fold(0.0f64, |m, v| m.max(v.abs())) / gscale;
        let mut primal = 0.0f64;
        let mut comp = 0.0f64;
        for (r, row) in i.a.iter().enumerate() {
            let sl = i.b[r] - dot(row, &x);
            let sc = i.b[r].abs().max(1.0);
            primal = primal.max((-sl).max(0.0) / sc);
            comp = comp.max((ineqlin[r] * sl).abs() / (sc * gscale));
        }
        for (r, row) in i.aeq.iter().enumerate() {
            primal = primal.max((dot(row, &x) - i.beq[r]).abs() / i.beq[r].abs().max(1.0));
        }
        for j in 0..n {
            if i.lb[j].is_finite() {
                let sl = x[j] - i.lb[j];
                primal = primal.max((-sl).max(0.0) / i.lb[j].abs().max(1.0));
                comp = comp.max((lower[j] * sl).abs() / (i.lb[j].abs().max(1.0) * gscale));
            }
            if i.ub[j].is_finite() {
                let sl = i.ub[j] - x[j];
                primal = primal.max((-sl).max(0.0) / i.ub[j].abs().max(1.0));
                comp = comp.max((upper[j] * sl).abs() / (i.ub[j].abs().max(1.0) * gscale));
            }
        }
        let dual = ineqlin.iter().chain(&lower).chain(&upper).fold(0.0f64, |m, v| m.max((-v).max(0.0))) / gscale;
        let tol = 1e-9;
        let recomputed = residual.iter().map(|v| v * v).sum::<f64>();
        let matches = (resnorm - recomputed).abs() <= 16.0 * U * resnorm.max(1.0);
        let finite = x.iter().chain(&residual).all(|v| v.is_finite()) && resnorm.is_finite();
        let result = json!({
            "x": vj(&x), "resnorm": num(resnorm), "residual": vj(&residual),
            "lambda": {"ineqlin": vj(&ineqlin), "eqlin": vj(&eqlin), "lower": vj(&lower), "upper": vj(&upper)},
            "iterations": s.iterations, "bounds_used": {"lb": vj(&i.lb), "ub": vj(&i.ub)},
        });
        let trust = json!({
            "convergence": {"applicable": true, "converged": true, "iterations": s.iterations},
            "residual": {"primal_infeasibility": num(primal), "dual_infeasibility": num(dual), "complementarity": num(comp), "stationarity": num(stat), "threshold": tol, "resnorm": num(resnorm),
                "definition": "等价二次规划的 KKT 残差（与 quadprog QP-4 相同）：Hx + f + Aᵀλ_ineqlin + Aeqᵀλ_eqlin − λ_lower + λ_upper = 0，H = 2CᵀC，f = −2Cᵀd"},
            "condition": {"applicable": false},
            "error_estimate": {"applicable": false, "note": "H 正定：最优解唯一且是全局最优；KKT 残差就是验证"},
            "checks": {"kkt": primal <= tol && dual <= tol && comp <= tol && stat <= tol, "residual_matches": matches, "all_finite": finite},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"optimum": "global", "method": "等价严格凸 QP（H = 2CᵀC），与 quadprog 同一有效集内核"}
        });
        Ok(Output { result, trust, warnings: Vec::new() })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;

    fn mat(m: usize, n: usize, d: &[f64]) -> Value {
        json!({"dtype": "f64", "shape": [m, n], "data": d})
    }
    fn vec1(d: &[f64]) -> Value {
        json!({"dtype": "f64", "shape": [d.len()], "data": d})
    }

    #[test]
    fn lsqnonlin_rosenbrock() {
        let e = Lsqnonlin::new().call(&json!({"unknowns": ["x", "y"], "residuals": ["10*(y - x^2)", "1 - x"], "x0": [-1.2, 1.0]}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        let x = e["result"]["x"][0].as_f64().unwrap();
        let y = e["result"]["x"][1].as_f64().unwrap();
        assert!((x - 1.0).abs() < 1e-8 && (y - 1.0).abs() < 1e-8, "{e}");
        assert_eq!(e["result"]["jacobian"], "automatic_differentiation");
        assert_eq!(e["trust"]["checks"]["residual_small"], true);
    }

    #[test]
    fn lsqnonlin_nonfinite_at_x0() {
        let e = Lsqnonlin::new().call(&json!({"unknowns": ["x"], "residuals": ["1/x"], "x0": [0.0]}), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.NUMERICAL.NON_FINITE_EVALUATION", "{e}");
    }

    #[test]
    fn lsqnonlin_bounds_lb_only_and_infeasible() {
        // v0.5.1: lb / ub are accepted; a lower bound alone works, lb > ub is a domain error.
        let e = Lsqnonlin::new().call(&json!({"unknowns": ["x"], "residuals": ["x + 1"], "x0": [0.0], "lb": [0.0]}), &HostCtx::default());
        assert!(e["status"].as_str().unwrap().starts_with("ok"), "{e}");
        assert_eq!(e["result"]["x"][0].as_f64().unwrap(), 0.0, "{e}");
        assert_eq!(e["result"]["active_bounds"]["lower"], json!([0]), "{e}");
        let e = Lsqnonlin::new().call(&json!({"unknowns": ["x"], "residuals": ["x - 1"], "x0": [0.0], "lb": [1.0], "ub": [0.0]}), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.DOMAIN.INFEASIBLE", "{e}");
    }

    #[test]
    fn lsqnonlin_column_scaling_moves_tiny_variable() {
        // Marquardt column scaling: y has a 1e-6 column but must reach -2, not stay at x0 = 1.5.
        let e = Lsqnonlin::new().call(&json!({"unknowns": ["x", "y"], "residuals": ["1e6*(x - 3)", "1e-6*(y + 2)"], "x0": [0.0, 1.5]}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        assert!((e["result"]["x"][0].as_f64().unwrap() - 3.0).abs() < 1e-8, "{e}");
        assert!((e["result"]["x"][1].as_f64().unwrap() + 2.0).abs() < 1e-8, "{e}");
        // bounded version as well
        let e = Lsqnonlin::new().call(&json!({"unknowns": ["x", "y"], "residuals": ["1e6*(x - 3)", "1e-6*(y + 2)"], "x0": [0.0, 1.5], "lb": [0.0, -3.0], "ub": [4.0, 3.0]}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        assert!((e["result"]["x"][1].as_f64().unwrap() + 2.0).abs() < 1e-8, "{e}");
    }

    #[test]
    fn lsqnonlin_x0_clamped_and_lambda() {
        let e = Lsqnonlin::new().call(&json!({"unknowns": ["x"], "residuals": ["x - 1"], "x0": [-1.0], "lb": [0.0], "ub": [10.0]}), &HostCtx::default());
        assert!(e["status"].as_str().unwrap().starts_with("ok"), "{e}");
        assert_eq!(e["warnings"][0]["code"], "W.VALIDATION.INITIAL_CLAMPED", "{e}");
        assert_eq!(e["result"]["x0_effective"], json!([0.0]), "{e}");
        assert!((e["result"]["x"][0].as_f64().unwrap() - 1.0).abs() < 1e-8, "{e}");
        // upper active: g = x - 1 = -0.75, so lambda.upper = 0.75
        let e = Lsqnonlin::new().call(&json!({"unknowns": ["x"], "residuals": ["x - 1"], "x0": [0.2], "lb": [0.0], "ub": [0.25]}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        assert!((e["result"]["lambda"]["upper"][0].as_f64().unwrap() - 0.75).abs() < 1e-12, "{e}");
        assert_eq!(e["result"]["lambda"]["lower"], json!([0.0]), "{e}");
        // fixed variable: g = 1, lambda.lower = 1
        let e = Lsqnonlin::new().call(&json!({"unknowns": ["x"], "residuals": ["x - 1"], "x0": [2.0], "lb": [2.0], "ub": [2.0]}), &HostCtx::default());
        assert!((e["result"]["lambda"]["lower"][0].as_f64().unwrap() - 1.0).abs() < 1e-12, "{e}");
        assert_eq!(e["result"]["active_bounds"]["fixed"], json!([0]), "{e}");
    }

    #[test]
    fn lsqcurvefit_exponential() {
        // y = 2 e^{-0.5 t} at t = 0,1,2,3 (exact)
        let t = [0.0, 1.0, 2.0, 3.0];
        let y: Vec<f64> = t.iter().map(|ti| 2.0 * (-0.5_f64 * *ti).exp()).collect();
        let e = Lsqcurvefit::new().call(&json!({"parameters": ["a", "b"], "expression": "a * exp(-b * t)", "variable": "t", "xdata": t, "ydata": y, "p0": [1.0, 0.2]}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        let a = e["result"]["x"][0].as_f64().unwrap();
        let b = e["result"]["x"][1].as_f64().unwrap();
        assert!((a - 2.0).abs() < 1e-8 && (b - 0.5).abs() < 1e-8, "{e}");
        assert_eq!(e["result"]["yfit"].as_array().unwrap().len(), 4);
    }

    #[test]
    fn lsqcurvefit_length_mismatch() {
        let e = Lsqcurvefit::new().call(&json!({"parameters": ["a"], "expression": "a * x", "xdata": [0.0, 1.0], "ydata": [0.0], "p0": [1.0]}), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.VALIDATION.SHAPE", "{e}");
    }

    #[test]
    fn lsqlin_unconstrained_full_rank() {
        // C = [[1,0],[0,1],[1,1]], d = [1,1,1] → x = (2/3, 2/3), resnorm = 1/3
        let e = Lsqlin::new().call(&json!({"C": mat(3, 2, &[1.0, 0.0, 0.0, 1.0, 1.0, 1.0]), "d": vec1(&[1.0, 1.0, 1.0])}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        let x0 = e["result"]["x"][0].as_f64().unwrap();
        let x1 = e["result"]["x"][1].as_f64().unwrap();
        assert!((x0 - 2.0 / 3.0).abs() < 1e-12 && (x1 - 2.0 / 3.0).abs() < 1e-12, "{e}");
        assert!((e["result"]["resnorm"].as_f64().unwrap() - 1.0 / 3.0).abs() < 1e-12, "{e}");
        assert_eq!(e["trust"]["checks"]["kkt"], true);
        assert_eq!(e["trust"]["derived"]["optimum"], "global");
    }

    #[test]
    fn lsqlin_rank_deficient() {
        let e = Lsqlin::new().call(&json!({"C": mat(2, 2, &[1.0, 0.0, 2.0, 0.0]), "d": vec1(&[1.0, 2.0])}), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.DOMAIN.NOT_POSITIVE_DEFINITE", "{e}");
    }

    #[test]
    fn lsqlin_infeasible() {
        let e = Lsqlin::new().call(&json!({
            "C": mat(2, 1, &[1.0, 1.0]), "d": vec1(&[0.0, 0.0]),
            "lb": [1.0], "ub": [0.0]
        }), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.DOMAIN.INFEASIBLE", "{e}");
    }
}
