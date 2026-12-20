//! optim.local.fminunc — unconstrained local minimisation (MATLAB fminunc, 'quasi-newton'), spec 10.78 (v0.4.50).
//!
//! Author's decisions (2026-12-11): BFGS with a strong-Wolfe line search (aeoi-core::kernels::quasi) and the
//! gradient by forward-mode automatic differentiation of the objective (3.15 EX-8) instead of MATLAB's finite
//! differences; MATLAB's default tolerances (optimality 1e-6, step 1e-6, 400 iterations, 100·n evaluations).
//! The unknowns / objective / params / x0 model is fmincon's (optim::model). After convergence the Hessian is
//! formed by central differences of the exact gradient and tested for a negative direction (a saddle point
//! or maximum also has ∇f = 0).
use crate::optim::{model, solution_obj, Model};
use aeoi_core::error::{ask_user, modify_input, OpError, Warning};
use aeoi_core::kernels::dense::cholesky;
use aeoi_core::kernels::quasi::{bfgs, Fail, Opts, Out, Reason};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Fminunc, "optim.local.fminunc");

const U: f64 = f64::EPSILON / 2.0;

pub struct In {
    m: Model,
    x0: Vec<f64>,
    o: Opts,
}

fn vj(v: &[f64]) -> Value {
    json!(v.iter().map(|x| num(*x)).collect::<Vec<_>>())
}

/// Central-difference Hessian of the exact gradient, symmetrised; h_j = u^(1/3)·max(1, |x_j|).
fn hessian(m: &Model, x: &[f64]) -> (Vec<f64>, usize) {
    let n = x.len();
    let mut h = vec![0.0; n * n];
    for j in 0..n {
        let step = U.cbrt() * x[j].abs().max(1.0);
        let (mut xp, mut xm) = (x.to_vec(), x.to_vec());
        xp[j] += step;
        xm[j] -= step;
        let d = xp[j] - xm[j];
        let (_, gp) = m.fg(&xp);
        let (_, gm) = m.fg(&xm);
        for i in 0..n {
            h[i * n + j] = (gp[i] - gm[i]) / d;
        }
    }
    for i in 0..n {
        for j in 0..i {
            let s = (h[i * n + j] + h[j * n + i]) / 2.0;
            h[i * n + j] = s;
            h[j * n + i] = s;
        }
    }
    (h, 2 * n)
}

impl Operator for Fminunc {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, _host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let (m, x0) = model(args, false)?;
        let n = m.n;
        let lim = self.meta.manifest["limits"]["max_unknowns"].as_u64().unwrap() as usize;
        if n > lim {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("{n} 个未知量超过上限 {lim}（稠密 BFGS）。"), "减少未知量。").path("/unknowns"));
        }
        let o = Opts {
            tol_opt: args.get("optimality_tolerance").and_then(|v| v.as_f64()).unwrap_or(1e-6),
            tol_x: args.get("step_tolerance").and_then(|v| v.as_f64()).unwrap_or(1e-6),
            max_iter: args.get("max_iterations").and_then(|v| v.as_u64()).map(|v| v as usize).unwrap_or(400),
            max_evals: args.get("max_function_evaluations").and_then(|v| v.as_u64()).map(|v| v as usize).unwrap_or(100 * n),
            f_limit: args.get("objective_limit").and_then(|v| v.as_f64()).unwrap_or(-1e20),
        };
        Ok((In { m, x0, o }, Vec::new()))
    }

    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let n = i.m.n;
        let mut fg = |x: &[f64]| i.m.fg(x);
        let best = |o: &Out| json!({"x": vj(&o.x), "fval": num(o.f), "first_order_optimality": num(o.g.iter().fold(0.0f64, |a, v| a.max(v.abs()))), "iterations": o.iters, "evaluations": o.evals});
        let out = match bfgs(&mut fg, &i.x0, &i.o, &|| ctx.check()) {
            Ok(o) => o,
            Err(Fail::NonFiniteStart) => {
                return Err(OpError::new("E.NUMERICAL.NON_FINITE_EVALUATION", "目标函数或其梯度在 x0 处不是有限值。", "换一个在定义域内的初值（检查 log、sqrt、除法的定义域）。").path("/x0").remedy(ask_user("x0", "能否给一个在目标函数定义域内的初值？")));
            }
            Err(Fail::Abort(e)) => return Err(e),
            Err(Fail::MaxIter(o)) => {
                return Err(OpError::new("E.NUMERICAL.NO_CONVERGENCE", format!("{} 次迭代后一阶最优性 ‖∇f‖∞ 仍未降到容差以内（f = {:.6e}）。", o.iters, o.f), "增大 max_iterations，或换初值；目标函数可能无下界。")
                    .path("/x0")
                    .detail("best", best(&o))
                    .remedy(if i.o.max_iter < 100_000 {
                        let limit = (i.o.max_iter * 4).clamp(400, 100_000);
                        modify_input("more_iterations", &format!("把 max_iterations 提高到 {limit}"), "medium", false,
                                     json!([{"op": "add", "path": "/max_iterations", "value": limit}]))
                    } else {
                        ask_user("start", "迭代次数已达上限，请确认变量尺度和初值")
                    })
                    .remedy(ask_user("unbounded", "目标函数是否可能无下界？能否换一个初值？")));
            }
            Err(Fail::MaxEvals(o)) => {
                return Err(OpError::new("E.NUMERICAL.NO_CONVERGENCE", format!("函数求值次数达到上限 {}（{} 次迭代），一阶最优性仍未满足（f = {:.6e}）。", i.o.max_evals, o.iters, o.f), "增大 max_function_evaluations，或换初值。")
                    .path("/x0")
                    .detail("best", best(&o))
                    .remedy(modify_input("more_evaluations", "把 max_function_evaluations 加到 4 倍", "medium", false, json!([{"op": "add", "path": "/max_function_evaluations", "value": (i.o.max_evals * 4).min(10_000_000)}])))
                    .remedy(ask_user("unbounded", "目标函数是否可能无下界？能否换一个初值？")));
            }
            Err(Fail::BelowLimit(o)) => {
                return Err(OpError::new("E.DOMAIN.UNBOUNDED", format!("目标函数值降到 {:.3e}，低于 objective_limit = {:.0e}（同 MATLAB 的 ObjectiveLimit）：目标在这个方向上看来没有下界。", o.f, i.o.f_limit), "检查目标函数是否写错（符号、缺项）；若确实有下界，降低 objective_limit。")
                    .path("/objective")
                    .detail("best", best(&o))
                    .remedy(ask_user("bounded", "目标函数是否应当有下界？是否需要约束（fmincon）？")));
            }
            Err(Fail::LineSearch(o)) => {
                return Err(OpError::new("E.NUMERICAL.NO_CONVERGENCE", format!("线搜索找不到满足充分下降的步长（第 {} 次迭代，f = {:.6e}）：沿搜索方向函数值不再下降，常见原因是目标函数在这里不光滑，或已到舍入噪声的水平。", o.iters, o.f), "检查目标函数是否光滑（abs、max、min 的折点）；或放宽 optimality_tolerance。")
                    .path("/objective")
                    .detail("best", best(&o))
                    .remedy(ask_user("nonsmooth", "目标函数是否在最优点附近不光滑？")));
            }
        };
        let gnorm = out.g.iter().fold(0.0f64, |a, v| a.max(v.abs()));
        let tolg = i.o.tol_opt * out.g0_inf.max(1.0);
        let first_order = gnorm <= tolg;
        let (hess, hev) = hessian(&i.m, &out.x);
        let hmax = hess.iter().fold(0.0f64, |a, v| a.max(v.abs()));
        let delta = 1e-8 * hmax.max(1.0);
        let shifted: Vec<f64> = (0..n * n).map(|k| hess[k] + if k / n == k % n { delta } else { 0.0 }).collect();
        let not_saddle = hess.iter().all(|v| v.is_finite()) && cholesky(&shifted, n).is_some();
        let pd = cholesky(&(0..n * n).map(|k| hess[k] - if k / n == k % n { delta } else { 0.0 }).collect::<Vec<_>>(), n).is_some();
        let mut warnings = Vec::new();
        if !not_saddle {
            warnings.push(Warning::new("W.DOMAIN.SADDLE_POINT", "梯度为零，但有限差分 Hessian 有明显的负曲率方向：这一点是鞍点或极大值，不是极小值。").path("/x"));
        }
        let finite = out.x.iter().all(|v| v.is_finite()) && out.f.is_finite();
        let result = json!({
            "x": vj(&out.x),
            "solution": solution_obj(&i.m.names, &out.x),
            "fval": num(out.f),
            "gradient": vj(&out.g),
            "first_order_optimality": num(gnorm),
            "hessian": {"dtype": "f64", "shape": [n, n], "data": hess.iter().map(|v| num(*v)).collect::<Vec<_>>()},
            "iterations": out.iters,
            "evaluations": out.evals,
            "exit_reason": match out.reason { Reason::Gradient => "first_order_optimality", Reason::Step => "step_tolerance" },
            "tolerances": {"optimality_tolerance": i.o.tol_opt, "step_tolerance": i.o.tol_x, "max_iterations": i.o.max_iter, "max_function_evaluations": i.o.max_evals, "objective_limit": num(i.o.f_limit), "gradient_threshold": num(tolg)},
        });
        let trust = json!({
            "convergence": {"applicable": true, "converged": first_order, "iterations": out.iters, "criterion": "‖∇f‖∞ ≤ optimality_tolerance·max(1, ‖∇f(x0)‖∞)，或步长 ‖Δx‖∞ ≤ step_tolerance·(1 + ‖x‖∞)"},
            "residual": {"gradient_inf": num(gnorm), "threshold": num(tolg), "definition": "‖∇f(x)‖∞，梯度由自动微分精确求得（不含截断误差）"},
            "condition": {"hessian_positive_definite": pd, "hessian_basis": "精确梯度的中心差分，h_j = u^(1/3)·max(1, |x_j|)，对称化"},
            "error_estimate": {"basis": "无先验界：局部极小点的精度取决于 Hessian 的条件；一阶最优性见 residual"},
            "checks": {"first_order_optimal": first_order, "not_saddle": not_saddle, "all_finite": finite},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"optimum": "local", "method": "BFGS（逆 Hessian 更新）+ 强 Wolfe 线搜索（c1 = 1e-4，c2 = 0.9）；梯度由自动微分（3.15 EX-8）", "hessian_evaluations": hev}
        });
        Ok(Output { result, trust, warnings })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;

    fn call(args: Value) -> Value {
        Fminunc::new().call(&args, &HostCtx::default())
    }

    #[test]
    fn rosenbrock_and_saddle() {
        let e = call(json!({"unknowns": ["x", "y"], "objective": "100*(y - x^2)^2 + (1 - x)^2", "x0": [-1.2, 1.0], "max_function_evaluations": 1000}));
        assert_eq!(e["status"], "ok", "{}", e);
        let x: Vec<f64> = e["result"]["x"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        assert!((x[0] - 1.0).abs() < 1e-3 && (x[1] - 1.0).abs() < 1e-3, "{x:?}");
        // x² − y² from a point on the x axis: the line search walks to the saddle (0, 0)
        let e = call(json!({"unknowns": ["x", "y"], "objective": "x^2 - y^2", "x0": [1.0, 0.0]}));
        assert_eq!(e["trust"]["checks"]["not_saddle"], false, "{}", e);
    }
}
