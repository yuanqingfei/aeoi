//! calculus.quadrature.integral (spec 10.31) and calculus.quadrature.trapz (spec 10.32), v0.4.15.
//!
//! integral: global adaptive Gauss–Kronrod (7, 15) with QUADPACK's error estimate, on MATLAB integral's
//! transformations (finite [a, b]: x = (a+b)/2 + (b−a)/4·t(3 − t²), which weakens endpoint singularities;
//! infinite limits: x = t/(1 − t²) or a ± t/(1 − t)). Author's decisions (2026-11-25): default rel_tol 1e-10
//! (MATLAB: 1e-6), tolerances echoed with an error estimate; not reaching the tolerance is an error carrying
//! the current estimate (E.NUMERICAL.NO_CONVERGENCE). Post-condition: every subinterval split once more must
//! agree with the returned value within the tolerance.
//! trapz: trapezoidal rule on data (MATLAB trapz / cumtrapz) with compensated summation; the spacing must be
//! given explicitly (x or dx).
use crate::expr::{check_name, eval, expr_err, parse, parse_params, Node};
use crate::interp1::vec1;
use aeoi_core::error::{ask_user, modify_input, OpError, Warning};
use aeoi_core::kernels::quad::{adaptive, bisected_value, total, AdaptErr, Map};
use aeoi_core::kernels::sum::Dot2;
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Integral, "calculus.quadrature.integral");
operator_struct!(Trapz, "calculus.quadrature.trapz");

pub struct InQ {
    expr: Node,
    vars: Vec<f64>,
    a: f64,
    b: f64,
    map: Map,
    sign: f64,
    rel_tol: f64,
    abs_tol: f64,
    rel_tol_given: bool,
    max_intervals: usize,
}

impl Operator for Integral {
    type Input = InQ;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, _host: &HostCtx) -> Result<(InQ, Vec<Warning>), OpError> {
        let var = args.get("variable").and_then(|v| v.as_str()).unwrap_or("x").to_string();
        check_name(&var).map_err(|m| OpError::new("E.VALIDATION.EXPRESSION", m, "换一个变量名。").path("/variable").detail("kind", json!("bad_name")))?;
        let (pn, pv) = parse_params(&args["params"], std::slice::from_ref(&var))?;
        let mut names = vec![var];
        names.extend(pn);
        let src = args["expression"].as_str().unwrap();
        let expr = parse(src, &names).map_err(|e| expr_err("/expression", src, e))?;
        let lim = |v: &Value| match v {
            Value::Number(n) => n.as_f64(),
            Value::String(s) if s == "Inf" => Some(f64::INFINITY),
            Value::String(s) if s == "-Inf" => Some(f64::NEG_INFINITY),
            _ => None,
        };
        let l = args["limits"].as_array().unwrap();
        let (mut a, mut b) = (lim(&l[0]).unwrap(), lim(&l[1]).unwrap());
        let mut sign = 1.0;
        if a > b {
            std::mem::swap(&mut a, &mut b);
            sign = -1.0;
        }
        let map = match (a.is_finite(), b.is_finite()) {
            (true, true) => Map::Finite(a, b),
            (false, false) => {
                if a == b {
                    return Err(OpError::new("E.VALIDATION.RANGE", "两个积分限是同一个无穷大。", "检查积分限。").path("/limits"));
                }
                Map::Both
            }
            (true, false) => Map::Upper(a),
            (false, true) => Map::Lower(b),
        };
        let rel_tol_given = args.get("rel_tol").is_some();
        let rel_tol = args.get("rel_tol").and_then(|v| v.as_f64()).unwrap_or(1e-10);
        let abs_tol = args.get("abs_tol").and_then(|v| v.as_f64()).unwrap_or(1e-12);
        let max_intervals = self.meta.manifest["limits"]["max_intervals"].as_u64().unwrap() as usize;
        let mut vars = vec![0.0];
        vars.extend(pv);
        Ok((InQ { expr, vars, a, b, map, sign, rel_tol, abs_tol, rel_tol_given, max_intervals }, Vec::new()))
    }

    fn execute(&self, i: InQ, ctx: &ExecCtx) -> Result<Output, OpError> {
        let mut vars = i.vars.clone();
        let evals = std::cell::Cell::new(0usize);
        let bad: std::cell::Cell<Option<f64>> = std::cell::Cell::new(None);
        // integrand in t, including the Jacobian of the map
        let mut g = |t: f64| -> f64 {
            let (x, dx) = i.map.x_dx(t);
            evals.set(evals.get() + 1);
            // dx = 0 at the ends of a finite interval; x = ±∞ when a node rounds onto t = ±1 of an infinite map
            // (the integrand's tail must vanish there for the integral to exist)
            if dx == 0.0 || !x.is_finite() || !dx.is_finite() {
                return 0.0;
            }
            vars[0] = x;
            let v = eval(&i.expr, &vars) * dx;
            if !v.is_finite() && bad.get().is_none() {
                bad.set(Some(x));
            }
            v
        };
        let (t0, t1) = i.map.t_range();
        let tol = |v: f64| i.abs_tol.max(i.rel_tol * v.abs());
        let poll = || match bad.get() {
            Some(x) => Err(OpError::new("E.NUMERICAL.NON_FINITE_EVALUATION", format!("被积函数在 x = {x:e} 处不是有限值（NaN 或 Inf）。"), "积分区间内有奇点或定义域问题：把区间在奇点处分开，或检查表达式。").path("/expression").detail("at", json!(num(x)))),
            None => Ok(()),
        };
        let segs = match adaptive(&mut g, t0, t1, i.abs_tol, i.rel_tol, i.max_intervals, &poll, &|| ctx.check()) {
            Ok(s) => s,
            Err(AdaptErr::Stopped(e)) => return Err(e),
            Err(AdaptErr::Budget { segs, value: v, error: e }) => {
                return Err(no_convergence(&i, &mut g, t0, t1, &poll, ctx, &segs, v, e, false));
            }
        };
        let (v, e) = total(&segs);
        let n_int = segs.len();
        // post-condition: split every subinterval once more and compare
        let v2 = bisected_value(&mut g, &segs);
        let consistent = (v2 - v).abs() <= tol(v);
        // IN-5 / open question 29: a result that does not survive one further bisection is not a
        // success, even if the interval budget appeared to meet the tolerance (e.g. a divergent
        // integral at a loosened 1e-6). Return NO_CONVERGENCE rather than an unverified finite value.
        if !consistent {
            return Err(no_convergence(&i, &mut g, t0, t1, &poll, ctx, &segs, v, e.max((v2 - v).abs()), true));
        }
        // reported error: the larger of the Kronrod estimate and the change under one more bisection everywhere
        // (the Kronrod estimate alone under-reports near endpoint singularities)
        let e_rep = e.max((v2 - v).abs());
        let value = i.sign * v;
        let transform = match i.map {
            Map::Finite(..) => "x = (a+b)/2 + (b−a)/4·t(3 − t²)",
            Map::Both => "x = t/(1 − t²)",
            Map::Upper(_) => "x = a + t/(1 − t)",
            Map::Lower(_) => "x = b − t/(1 − t)",
        };
        let result = json!({
            "value": num(value), "error_estimate": num(e_rep),
            "tolerances": {"rel_tol": i.rel_tol, "abs_tol": i.abs_tol},
            "limits": [num(if i.sign > 0.0 { i.a } else { i.b }), num(if i.sign > 0.0 { i.b } else { i.a })],
            "intervals": n_int, "evaluations": evals.get(),
        });
        let trust = json!({
            "convergence": {"applicable": true, "converged": true, "criterion": "Σ 子区间误差估计 ≤ max(abs_tol, rel_tol·|I|)"},
            "residual": {"refined_value": num(i.sign * v2), "refined_difference": num((v2 - v).abs()), "definition": "每个子区间再二分一次后的积分值与返回值之差"},
            "condition": {"applicable": false},
            "error_estimate": {"value_abs": num(e_rep), "kronrod_sum": num(e), "basis": "max(Σ Gauss–Kronrod (7, 15) 误差估计, |全部子区间再二分一次后的变化|)（启发式；前者在端点奇异处会偏小）"},
            "checks": {"tolerance_met": e <= tol(v), "refinement_consistent": consistent, "all_finite": value.is_finite() && e.is_finite()},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"transform": transform}
        });
        Ok(Output { result, trust, warnings: Vec::new() })
    }
}


/// Build E.NUMERICAL.NO_CONVERGENCE. The "loosen rel_tol to 1e-6" patch is offered only when a
/// probe at 1e-6 would itself be `refinement_consistent` (spec IN-5, CF-9, v0.4.27).
fn no_convergence<G, P>(
    i: &InQ,
    g: &mut G,
    t0: f64,
    t1: f64,
    poll: &P,
    ctx: &ExecCtx,
    segs: &[aeoi_core::kernels::quad::Seg],
    v: f64,
    e: f64,
    refinement_failed: bool,
) -> OpError
where
    G: FnMut(f64) -> f64,
    P: Fn() -> Result<(), OpError>,
{
    let tol = i.abs_tol.max(i.rel_tol * v.abs());
    let worst = segs.iter().max_by(|a, b| a.err.partial_cmp(&b.err).unwrap()).unwrap();
    let back = |t: f64| i.map.x(t);
    let reason = if refinement_failed {
        format!("再二分一次后积分值变化 {e:.3e}，大于容差 {tol:.3e}；当前估计值 {:.15e}。", i.sign * v)
    } else {
        format!("{} 个子区间后误差估计 {e:.3e} 仍大于容差 {tol:.3e}；当前估计值 {:.15e}。", segs.len(), i.sign * v)
    };
    let mut err = OpError::new("E.NUMERICAL.NO_CONVERGENCE", reason, "被积函数可能在某处奇异、剧烈振荡或积分发散：在难点处分段积分。不要在没有加密分一致性的情况下只放宽容差。")
        .path("/expression")
        .detail("estimate", json!(num(i.sign * v)))
        .detail("error_estimate", json!(num(e)))
        .detail("hardest_subinterval", json!([num(back(worst.lo).min(back(worst.hi))), num(back(worst.lo).max(back(worst.hi)))]));
    if i.rel_tol < 1e-6 && probe_loose(g, t0, t1, i.abs_tol, i.max_intervals, poll, ctx) {
        let op = if i.rel_tol_given { "replace" } else { "add" };
        err = err.remedy(modify_input("loosen", "把 rel_tol 放宽到 1e-6（MATLAB 的缺省），须用户确认；放宽后必须仍满足 refinement_consistent", "medium", true, json!([{"op": op, "path": "/rel_tol", "value": 1e-6}])));
    }
    err.remedy(ask_user("singularity", "被积函数在哪里有奇点或剧烈变化？可以在那里分段。积分是否存在？"))
}

fn probe_loose<G, P>(g: &mut G, t0: f64, t1: f64, abs_tol: f64, max_intervals: usize, poll: &P, ctx: &ExecCtx) -> bool
where
    G: FnMut(f64) -> f64,
    P: Fn() -> Result<(), OpError>,
{
    match adaptive(g, t0, t1, abs_tol, 1e-6, max_intervals, poll, &|| ctx.check()) {
        Ok(segs) => {
            let (v, _) = total(&segs);
            let v2 = bisected_value(g, &segs);
            (v2 - v).abs() <= abs_tol.max(1e-6 * v.abs())
        }
        _ => false,
    }
}

// ============================================================================================ trapz
pub struct InT {
    y: Vec<Vec<f64>>,
    y_1d: bool,
    x: Option<Vec<f64>>,
    dx: f64,
    cumulative: bool,
}

impl Operator for Trapz {
    type Input = InT;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(InT, Vec<Warning>), OpError> {
        let (yv, ys) = vec1(&args["y"], "/y", host)?;
        let (y, y_1d): (Vec<Vec<f64>>, bool) = match ys.as_slice() {
            [n] => (vec![yv], *n >= 1),
            [k, n] if *k >= 1 => ((0..*k).map(|r| yv[r * n..(r + 1) * n].to_vec()).collect(), false),
            _ => return Err(OpError::new("E.VALIDATION.SHAPE", format!("y 的 shape 是 {ys:?}；要求 [n] 或 [k, n]（每行一个通道）。"), "MATLAB 按列积分，这里按行：若 y 是 [n, k]，先转置。").path("/y/shape")),
        };
        let n = y[0].len();
        if n < 1 {
            return Err(OpError::new("E.VALIDATION.SHAPE", "y 是空的。", "给出数据。").path("/y"));
        }
        let has_x = args.get("x").is_some();
        let has_dx = args.get("dx").is_some();
        if has_x == has_dx {
            return Err(OpError::new("E.VALIDATION.OPTION_CONFLICT", if has_x { "同时给出了 x 和 dx；只给一种。" } else { "没有给出采样位置：要 x（每个点的位置）或 dx（等间距的步长）。MATLAB 的 trapz(y) 默认步长为 1，常被误用。" }, "给出 x，或给出带单位意义的 dx。").path("/").remedy(ask_user("spacing", "数据点之间的间距是多少（单位）？或者给出每个点的位置。")));
        }
        let x = if has_x {
            let (xv, xs) = vec1(&args["x"], "/x", host)?;
            if xs.len() != 1 || xv.len() != n {
                return Err(OpError::new("E.VALIDATION.SHAPE", format!("x 有 {} 个点，y 每行有 {n} 个。", xv.len()), "x 与 y 的最后一维等长。").path("/x/shape"));
            }
            Some(xv)
        } else {
            None
        };
        let dx = args.get("dx").and_then(|v| v.as_f64()).unwrap_or(1.0);
        Ok((InT { y, y_1d, x, dx, cumulative: args.get("cumulative").and_then(|v| v.as_bool()).unwrap_or(false) }, Vec::new()))
    }
    fn execute(&self, i: InT, _ctx: &ExecCtx) -> Result<Output, OpError> {
        let n = i.y[0].len();
        let h = |k: usize| match &i.x { Some(x) => x[k + 1] - x[k], None => i.dx };
        let mut totals = Vec::new();
        let mut cums = Vec::new();
        for row in &i.y {
            let mut d = Dot2::default();
            let mut cum = vec![0.0];
            for k in 0..n.saturating_sub(1) {
                // (x_{k+1} − x_k)·(y_k + y_{k+1})/2 as two exact-product terms
                d.add_prod(0.5 * h(k), row[k]);
                d.add_prod(0.5 * h(k), row[k + 1]);
                if i.cumulative {
                    let (a, b) = d.hi_lo();
                    cum.push(a + b);
                }
            }
            let (a, b) = d.hi_lo();
            totals.push(a + b);
            cums.push(cum);
        }
        let finite = totals.iter().all(|v| v.is_finite());
        let value = if i.y_1d { num(totals[0]) } else { json!({"dtype": "f64", "shape": [totals.len()], "data": totals.iter().map(|v| num(*v)).collect::<Vec<_>>()}) };
        let cumulative = if !i.cumulative { Value::Null } else if i.y_1d { json!({"dtype": "f64", "shape": [n], "data": cums[0].iter().map(|v| num(*v)).collect::<Vec<_>>()}) } else { json!({"dtype": "f64", "shape": [cums.len(), n], "data": cums.iter().flatten().map(|v| num(*v)).collect::<Vec<_>>()}) };
        let result = json!({"value": value, "cumulative": cumulative, "spacing": match &i.x { Some(_) => json!("x"), None => json!({"dx": num(i.dx)}) }});
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"applicable": false},
            "condition": {"applicable": false},
            "error_estimate": {"applicable": false, "note": "梯形公式对给定数据是精确的求和（补偿算术，至多一次舍入）；它与数据背后真实函数的积分之差取决于采样，算子无法估计"},
            "checks": {"all_finite": finite},
            "accuracy_grade": "A",
            "credentials": Value::Null,
            "derived": {"rule": "Σ (x_{k+1} − x_k)·(y_k + y_{k+1})/2，补偿求和"}
        });
        Ok(Output { result, trust, warnings: Vec::new() })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;
    fn q(args: Value) -> Value {
        Integral::new().call(&args, &HostCtx::default())
    }
    #[test]
    fn integral_cases() {
        let e = q(json!({"expression": "exp(-x^2)", "limits": ["-Inf", "Inf"]}));
        assert_eq!(e["status"], "ok", "{e}");
        assert!((e["result"]["value"].as_f64().unwrap() - std::f64::consts::PI.sqrt()).abs() < 1e-13, "{e}");
        let e = q(json!({"expression": "1/sqrt(x)", "limits": [0.0, 1.0]}));
        assert!((e["result"]["value"].as_f64().unwrap() - 2.0).abs() < 1e-9, "{e}");
        let e = q(json!({"expression": "sin(x)", "limits": [3.141592653589793, 0.0]}));
        assert!((e["result"]["value"].as_f64().unwrap() + 2.0).abs() < 1e-13, "{e}");
        let e = q(json!({"expression": "1/x", "limits": [0.0, 1.0]}));
        assert!(e["error"]["code"] == "E.NUMERICAL.NO_CONVERGENCE" || e["error"]["code"] == "E.NUMERICAL.NON_FINITE_EVALUATION", "{e}");
    }
    #[test]
    fn divergent_half_line_does_not_succeed_at_loose_tol() {
        // 1/x on [1, ∞) is divergent (open question 29 / PY-27). A loosened rel_tol = 1e-6 must not
        // produce a finite "success" (previously 36.62 with refinement_consistent = false).
        let loose = q(json!({"expression": "1/x", "limits": [1.0, "Inf"], "rel_tol": 1e-6}));
        assert_eq!(loose["error"]["code"], "E.NUMERICAL.NO_CONVERGENCE", "rel_tol=1e-6 must still be NO_CONVERGENCE, got {loose}");
        assert!(loose["trust"].is_null() || loose["status"] == "error");
        let tight = q(json!({"expression": "1/x", "limits": [1.0, "Inf"]}));
        assert_eq!(tight["error"]["code"], "E.NUMERICAL.NO_CONVERGENCE", "{tight}");
        let kinds: Vec<&str> = tight["error"]["remediation"].as_array().unwrap().iter().map(|r| r["id"].as_str().unwrap()).collect();
        assert!(!kinds.contains(&"loosen"), "must not offer a relax-tolerance patch that would still fail refinement, got {kinds:?} {}", tight["error"]);
        assert!(kinds.contains(&"singularity"), "{kinds:?}");
    }
    #[test]
    fn trapz_cases() {
        let e = Trapz::new().call(&json!({"y": {"dtype": "f64", "shape": [3], "data": [1.0, 2.0, 3.0]}, "dx": 0.5, "cumulative": true}), &HostCtx::default());
        assert_eq!(e["result"]["value"], 2.0, "{e}");
        assert_eq!(e["result"]["cumulative"]["data"], json!([0.0, 0.75, 2.0]));
        let e = Trapz::new().call(&json!({"y": {"dtype": "f64", "shape": [3], "data": [1.0, 2.0, 3.0]}}), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.VALIDATION.OPTION_CONFLICT");
    }
}
