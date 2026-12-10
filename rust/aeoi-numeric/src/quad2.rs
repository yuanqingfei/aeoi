//! calculus.quadrature.integral2 (spec 10.74), v0.4.47.
//!
//! I = ∫_{xa}^{xb} ∫_{ya(x)}^{yb(x)} f(x, y) dy dx by nested one-dimensional global adaptive Gauss–Kronrod
//! (7, 15) on MATLAB integral's transformations — MATLAB integral2's 'iterated' method. Both levels call
//! kernels::quad (adaptive, gk15, Map) exactly as integral does (RI-1). Author's decisions (2026-12-10):
//! iterated method; y limits may be expressions in x; default tolerances MATLAB's (rel 1e-6, abs 1e-10).
//! The inner integrals use rel_tol/10 and abs_tol/10 (IG-3); their error estimates are integrated over the
//! outer partition and added to the reported error (IG-5).
use crate::expr::{check_name, eval, expr_err, parse, parse_params, Node};
use aeoi_core::error::{ask_user, OpError, Warning};
use aeoi_core::kernels::quad::{adaptive, gk15, total, AdaptErr, Map};
use aeoi_core::kernels::sum::Dot2;
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};
use std::cell::{Cell, RefCell};
use std::collections::HashMap;

operator_struct!(Integral2, "calculus.quadrature.integral2");

/// A y limit: a constant (possibly ±∞) or an expression in the outer variable (and parameters).
enum YLim {
    Const(f64),
    Expr(Node),
}

pub struct In2 {
    f: Node,
    vars: Vec<f64>, // [x, y, params…]
    xa: f64,
    xb: f64,
    xmap: Map,
    xsign: f64,
    ya: YLim,
    yb: YLim,
    rel_tol: f64,
    abs_tol: f64,
    max_intervals: usize,
    max_evals: usize,
    names: (String, String),
    limits_echo: Value,
}

fn map_for(a: f64, b: f64) -> Result<(Map, f64, f64, f64), &'static str> {
    let (mut a, mut b, mut sign) = (a, b, 1.0);
    if a > b {
        std::mem::swap(&mut a, &mut b);
        sign = -1.0;
    }
    let m = match (a.is_finite(), b.is_finite()) {
        (true, true) => Map::Finite(a, b),
        (false, false) => {
            if a == b {
                return Err("两个积分限是同一个无穷大");
            }
            Map::Both
        }
        (true, false) => Map::Upper(a),
        (false, true) => Map::Lower(b),
    };
    Ok((m, sign, a, b))
}

impl Operator for Integral2 {
    type Input = In2;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, _host: &HostCtx) -> Result<(In2, Vec<Warning>), OpError> {
        let vs: Vec<String> = match args.get("variables") {
            Some(v) => v.as_array().unwrap().iter().map(|s| s.as_str().unwrap().to_string()).collect(),
            None => vec!["x".into(), "y".into()],
        };
        for (k, n) in vs.iter().enumerate() {
            check_name(n).map_err(|m| OpError::new("E.VALIDATION.EXPRESSION", m, "换一个变量名。").path(&format!("/variables/{k}")).detail("kind", json!("bad_name")))?;
        }
        if vs[0] == vs[1] {
            return Err(OpError::new("E.VALIDATION.EXPRESSION", "两个积分变量同名。", "外层变量与内层变量要不同的名字。").path("/variables/1").detail("kind", json!("duplicate_name")));
        }
        let (pn, pv) = parse_params(&args["params"], &vs)?;
        let mut names = vs.clone();
        names.extend(pn.iter().cloned());
        let src = args["expression"].as_str().unwrap();
        let f = parse(src, &names).map_err(|e| expr_err("/expression", src, e))?;
        // y limits may use x and the parameters, never y (IG-1)
        let mut ynames = vec![vs[0].clone(), "\u{0}".to_string()];
        ynames.extend(pn.iter().cloned());
        let num_lim = |v: &Value| match v {
            Value::Number(n) => n.as_f64(),
            Value::String(s) if s == "Inf" => Some(f64::INFINITY),
            Value::String(s) if s == "-Inf" => Some(f64::NEG_INFINITY),
            _ => None,
        };
        let xl = args["x_limits"].as_array().unwrap();
        let (xa0, xb0) = (num_lim(&xl[0]).unwrap(), num_lim(&xl[1]).unwrap());
        if !(xa0.is_finite() || xb0.is_finite()) && xa0 == xb0 {
            return Err(OpError::new("E.VALIDATION.RANGE", "x 的两个积分限是同一个无穷大。", "检查 x_limits。").path("/x_limits"));
        }
        let (xmap, xsign, xa, xb) = map_for(xa0, xb0).map_err(|m| OpError::new("E.VALIDATION.RANGE", m, "检查 x_limits。").path("/x_limits"))?;
        let yl = args["y_limits"].as_array().unwrap();
        let mut ylim = Vec::new();
        for (k, v) in yl.iter().enumerate() {
            let path = format!("/y_limits/{k}");
            let l = match num_lim(v) {
                Some(c) => YLim::Const(c),
                None => {
                    let s = v.as_str().unwrap();
                    YLim::Expr(parse(s, &ynames).map_err(|mut e| {
                        // the inner variable is hidden behind a placeholder name: keep it out of the message
                        e.message = e.message.replace(", \u{0}", "").replace("\u{0}", "");
                        let mut err = expr_err(&path, s, e);
                        err.agent_hint = format!("y 的积分限只能用外层变量 {}、参数和常数，不能用内层变量 {}。", vs[0], vs[1]);
                        err
                    })?)
                }
            };
            ylim.push(l);
        }
        let yb = ylim.pop().unwrap();
        let ya = ylim.pop().unwrap();
        if let (YLim::Const(a), YLim::Const(b)) = (&ya, &yb) {
            if a.is_infinite() && a == b {
                return Err(OpError::new("E.VALIDATION.RANGE", "y 的两个积分限是同一个无穷大。", "检查 y_limits。").path("/y_limits"));
            }
        }
        let rel_tol = args.get("rel_tol").and_then(|v| v.as_f64()).unwrap_or(1e-6);
        let abs_tol = args.get("abs_tol").and_then(|v| v.as_f64()).unwrap_or(1e-10);
        let lim = |k: &str| self.meta.manifest["limits"][k].as_u64().unwrap() as usize;
        let mut vars = vec![0.0, 0.0];
        vars.extend(pv);
        Ok((In2 { f, vars, xa, xb, xmap, xsign, ya, yb, rel_tol, abs_tol, max_intervals: lim("max_intervals"), max_evals: lim("max_evaluations"), names: (vs[0].clone(), vs[1].clone()), limits_echo: json!({"x": xl, "y": yl}) }, Vec::new()))
    }

    fn execute(&self, i: In2, ctx: &ExecCtx) -> Result<Output, OpError> {
        let evals = Cell::new(0usize);
        let inner_count = Cell::new(0usize);
        let bad: Cell<Option<(f64, f64)>> = Cell::new(None);
        let inner_fail: RefCell<Option<OpError>> = RefCell::new(None);
        // inner results by x (bit pattern): (value with sign, error estimate)
        let cache: RefCell<HashMap<u64, (f64, f64)>> = RefCell::new(HashMap::new());
        let (in_rel, in_abs) = (i.rel_tol / 10.0, i.abs_tol / 10.0);
        let vars0 = i.vars.clone();
        let ylim_at = |l: &YLim, x: f64| -> f64 {
            match l {
                YLim::Const(c) => *c,
                YLim::Expr(n) => {
                    let mut v = vars0.clone();
                    v[0] = x;
                    eval(n, &v)
                }
            }
        };
        // F(x) = ∫ f(x, y) dy over [ya(x), yb(x)] (IG-3), with its error estimate.
        let inner = |x: f64| -> (f64, f64) {
            if let Some(r) = cache.borrow().get(&x.to_bits()) {
                return *r;
            }
            let (a, b) = (ylim_at(&i.ya, x), ylim_at(&i.yb, x));
            let r = if a.is_nan() || b.is_nan() {
                if bad.get().is_none() {
                    bad.set(Some((x, f64::NAN)));
                }
                (f64::NAN, 0.0)
            } else if a == b {
                (0.0, 0.0)
            } else {
                match map_for(a, b) {
                    Err(_) => (0.0, 0.0),
                    Ok((ymap, ysign, _, _)) => {
                        inner_count.set(inner_count.get() + 1);
                        let mut vars = vars0.clone();
                        vars[0] = x;
                        let mut g = |t: f64| -> f64 {
                            let (y, dy) = ymap.x_dx(t);
                            evals.set(evals.get() + 1);
                            if dy == 0.0 || !y.is_finite() || !dy.is_finite() {
                                return 0.0;
                            }
                            vars[1] = y;
                            let v = eval(&i.f, &vars) * dy;
                            if !v.is_finite() && bad.get().is_none() {
                                bad.set(Some((x, y)));
                            }
                            v
                        };
                        let (t0, t1) = ymap.t_range();
                        match adaptive(&mut g, t0, t1, in_abs, in_rel, i.max_intervals, &|| Ok(()), &|| Ok(())) {
                            Ok(segs) => {
                                let (v, e) = total(&segs);
                                (ysign * v, e)
                            }
                            Err(AdaptErr::Budget { value, error, .. }) => {
                                if inner_fail.borrow().is_none() {
                                    *inner_fail.borrow_mut() = Some(OpError::new("E.NUMERICAL.NO_CONVERGENCE", format!("x = {x:e} 处的内层积分（对 {}）在 {} 个子区间后误差估计 {error:.3e} 仍大于容差；当前估计 {:.15e}。", i.names.1, i.max_intervals, ysign * value), "被积函数在这条线上可能奇异或剧烈振荡：把 x 区间在这里分开，或检查表达式。").path("/expression").detail("x", json!(num(x))).detail("inner_estimate", json!(num(ysign * value))));
                                }
                                (ysign * value, error)
                            }
                            Err(AdaptErr::Stopped(e)) => {
                                if inner_fail.borrow().is_none() {
                                    *inner_fail.borrow_mut() = Some(e);
                                }
                                (f64::NAN, 0.0)
                            }
                        }
                    }
                }
            };
            cache.borrow_mut().insert(x.to_bits(), r);
            r
        };
        // outer integrand in t (with the Jacobian of the x map) and the integrand of the inner errors
        let mut g = |t: f64| -> f64 {
            let (x, dx) = i.xmap.x_dx(t);
            if dx == 0.0 || !x.is_finite() || !dx.is_finite() {
                return 0.0;
            }
            inner(x).0 * dx
        };
        let poll = || -> Result<(), OpError> {
            // a non-finite value is the root cause of a failed inner integral: report it first
            if let Some((x, y)) = bad.get() {
                let at = if y.is_nan() { format!("{} = {x:e} 处的 y 积分限", i.names.0) } else { format!("({}, {}) = ({x:e}, {y:e})", i.names.0, i.names.1) };
                return Err(OpError::new("E.NUMERICAL.NON_FINITE_EVALUATION", format!("{at} 不是有限值（NaN 或 Inf）。"), "区域内有奇点或定义域问题：分段积分，或检查表达式与 y 积分限。").path("/expression").detail("x", json!(num(x))).detail("y", json!(num(y))));
            }
            if let Some(e) = inner_fail.borrow().as_ref() {
                return Err(e.clone());
            }
            if evals.get() > i.max_evals {
                return Err(OpError::new("E.RESOURCE.COMPUTE_LIMIT", format!("被积函数已求值 {} 次，超过上限 {}。", evals.get(), i.max_evals), "放宽容差、缩小区域，或在难点处分块。").path("/"));
            }
            ctx.check()
        };
        let (t0, t1) = i.xmap.t_range();
        let tol = |v: f64| i.abs_tol.max(i.rel_tol * v.abs());
        let segs = match adaptive(&mut g, t0, t1, i.abs_tol, i.rel_tol, i.max_intervals, &poll, &|| ctx.check()) {
            Ok(s) => s,
            Err(AdaptErr::Stopped(e)) => return Err(e),
            Err(AdaptErr::Budget { segs, value, error }) => {
                let worst = segs.iter().max_by(|a, b| a.err.partial_cmp(&b.err).unwrap()).unwrap();
                let (xl, xh) = (i.xmap.x(worst.lo), i.xmap.x(worst.hi));
                return Err(OpError::new("E.NUMERICAL.NO_CONVERGENCE", format!("外层（对 {}）{} 个子区间后误差估计 {error:.3e} 仍大于容差 {:.3e}；当前估计 {:.15e}。", i.names.0, segs.len(), tol(value), i.xsign * value), "区域内可能有奇点或剧烈振荡：在难点处把 x 区间分开分别积分。")
                    .path("/expression").detail("estimate", json!(num(i.xsign * value))).detail("error_estimate", json!(num(error))).detail("hardest_x_interval", json!([num(xl.min(xh)), num(xl.max(xh))]))
                    .remedy(ask_user("singularity", "被积函数在区域内哪里有奇点或剧烈变化？积分是否存在？")));
            }
        };
        poll()?;
        let (v, e_outer) = total(&segs);
        // IG-5: inner errors integrated over the final outer partition (cached nodes, no new inner integrals)
        let mut ge = |t: f64| -> f64 {
            let (x, dx) = i.xmap.x_dx(t);
            if dx == 0.0 || !x.is_finite() || !dx.is_finite() {
                return 0.0;
            }
            inner(x).1 * dx.abs()
        };
        let mut dsum = Dot2::default();
        for s in &segs {
            dsum.add(gk15(&mut ge, s.lo, s.hi).0);
        }
        let e_inner = { let (h, l) = dsum.hi_lo(); (h + l).abs() };
        // post-condition: every outer subinterval split once more (new inner integrals at the new nodes)
        let mut d2 = Dot2::default();
        for s in &segs {
            let mid = 0.5 * (s.lo + s.hi);
            d2.add(gk15(&mut g, s.lo, mid).0);
            d2.add(gk15(&mut g, mid, s.hi).0);
        }
        poll()?;
        let v2 = { let (h, l) = d2.hi_lo(); h + l };
        let e_rep = e_outer.max((v2 - v).abs()) + e_inner;
        let consistent = (v2 - v).abs() <= tol(v);
        if !consistent {
            return Err(OpError::new("E.NUMERICAL.NO_CONVERGENCE", format!("外层子区间再二分一次后积分值变化 {:.3e}，大于容差 {:.3e}；当前估计 {:.15e}。", (v2 - v).abs(), tol(v), i.xsign * v), "积分可能发散，或被积函数在区域内奇异：分段积分。").path("/expression")
                .detail("estimate", json!(num(i.xsign * v))).detail("error_estimate", json!(num(e_rep))).remedy(ask_user("singularity", "被积函数在区域内哪里有奇点？积分是否存在？")));
        }
        let value = i.xsign * v;
        let result = json!({
            "value": num(value),
            "error_estimate": num(e_rep),
            "tolerances": {"rel_tol": i.rel_tol, "abs_tol": i.abs_tol, "inner_rel_tol": in_rel, "inner_abs_tol": in_abs},
            "limits": i.limits_echo,
            "variables": [i.names.0, i.names.1],
            "method": "iterated",
            "outer_intervals": segs.len(),
            "inner_integrals": inner_count.get(),
            "evaluations": evals.get()
        });
        let trust = json!({
            "convergence": {"applicable": true, "converged": true, "criterion": "外层 Σ 子区间误差估计 ≤ max(abs_tol, rel_tol·|I|)；每个内层积分以 rel_tol/10、abs_tol/10 收敛"},
            "residual": {"refined_value": num(i.xsign * v2), "refined_difference": num((v2 - v).abs()), "definition": "外层每个子区间再二分一次（新节点上重算内层积分）后的积分值与返回值之差"},
            "condition": {"applicable": false},
            "error_estimate": {"value_abs": num(e_rep), "outer_kronrod_sum": num(e_outer), "inner_error_integral": num(e_inner),
                               "basis": "max(外层 Σ Gauss–Kronrod (7, 15) 误差估计, |外层再二分一次后的变化|) + ∫ 内层误差估计 dx（启发式，非严格上界）"},
            "checks": {"tolerance_met": e_outer <= tol(v), "refinement_consistent": consistent, "all_finite": value.is_finite() && e_rep.is_finite()},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"outer_transform": match i.xmap { Map::Finite(..) => "x = (a+b)/2 + (b−a)/4·t(3 − t²)", Map::Both => "x = t/(1 − t²)", Map::Upper(_) => "x = a + t/(1 − t)", Map::Lower(_) => "x = b − t/(1 − t)" }, "x_range": [num(i.xa), num(i.xb)]}
        });
        Ok(Output { result, trust, warnings: Vec::new() })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;
    fn q(a: Value) -> Value {
        Integral2::new().call(&a, &HostCtx::default())
    }
    #[test]
    fn rectangle_triangle_infinite() {
        let e = q(json!({"expression": "x*y", "x_limits": [0, 1], "y_limits": [0, 2]}));
        assert_eq!(e["status"], "ok", "{e}");
        assert!((e["result"]["value"].as_f64().unwrap() - 1.0).abs() < 1e-12);
        // triangle 0 ≤ y ≤ x ≤ 1 of 1: area 1/2
        let e = q(json!({"expression": "1", "x_limits": [0, 1], "y_limits": [0, "x"]}));
        assert!((e["result"]["value"].as_f64().unwrap() - 0.5).abs() < 1e-12, "{e}");
        // Gaussian over the plane: π
        let e = q(json!({"expression": "exp(-x^2 - y^2)", "x_limits": ["-Inf", "Inf"], "y_limits": ["-Inf", "Inf"]}));
        assert!((e["result"]["value"].as_f64().unwrap() - std::f64::consts::PI).abs() < 1e-8, "{e}");
    }
    #[test]
    fn y_limit_cannot_use_y() {
        let e = q(json!({"expression": "1", "x_limits": [0, 1], "y_limits": [0, "y"]}));
        assert_eq!(e["error"]["code"], "E.VALIDATION.EXPRESSION", "{e}");
    }
}
