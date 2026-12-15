//! interp.grid.spline — piecewise-cubic interpolant as a pp form (MATLAB spline / pchip / makima), spec 10.75 (v0.4.48; makima v0.4.53).
//!
//! method = spline (default): not-a-knot cubic spline, or with `end_slopes` the clamped ("complete") spline
//! (MATLAB spline(x, [s0, y, sn])); method = pchip: Fritsch–Butland shape-preserving slopes; method = makima:
//! Moler–Ionita modified Akima slopes. The slopes come from aeoi-core::kernels::spline, the same code as interp1
//! (RI-1). The result is the pp form: breaks and, per piece, the coefficients [c0, c1, c2, c3] of
//! c0·d³ + c1·d² + c2·d + c3, d = x − breaks[i] (MATLAB mkpp order, highest power first). Optional xq: values and
//! up to the second derivative, with interp1's rules for nodes (exact y) and for points outside the data
//! (extrapolation = error | nan | clamp | extrapolate).
use crate::interp1::{extrapolation_required, out_of_range, parse_xy, vec1, Extrap};
use aeoi_core::error::{ask_user, modify_input, OpError, Warning};
use aeoi_core::kernels::spline::{c2_rel, clamped_slopes, coeffs, horner, horner_d1, horner_d2, interval, makima_slopes, pchip_slopes, piece_end_rel, spline_slopes};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Spline, "interp.grid.spline");

const U: f64 = f64::EPSILON / 2.0;

#[derive(Clone, Copy, PartialEq)]
enum CubicMethod {
    Spline,
    Pchip,
    Makima,
}
impl CubicMethod {
    fn name(self) -> &'static str {
        match self {
            CubicMethod::Spline => "spline",
            CubicMethod::Pchip => "pchip",
            CubicMethod::Makima => "makima",
        }
    }
}

pub struct In {
    x: Vec<f64>,
    ys: Vec<Vec<f64>>,
    y_1d: bool,
    method: CubicMethod,
    ends: Option<Vec<(f64, f64)>>,
    xq: Option<Vec<f64>>,
    deriv: usize,
    extrap: Extrap,
    n_out: usize,
}

fn conflict(field: &str, why: &str, fix: &str) -> OpError {
    OpError::new("E.VALIDATION.OPTION_CONFLICT", why.to_string(), fix.to_string())
        .path(&format!("/{field}"))
        .detail("conflicting_fields", json!([field, "xq"]))
        .detail("mode", json!("pp_only"))
        .detail("mode_given", json!(false))
        .remedy(modify_input(&format!("remove_{field}"), &format!("删除 {field}"), "medium", true, json!([{"op": "remove", "path": format!("/{field}")}])))
}

/// Value and derivatives (orders 0..=deriv) at v; SP-4.
fn eval_at(x: &[f64], y: &[f64], s: &[f64], extrap: Extrap, deriv: usize, v: f64) -> [f64; 3] {
    let n = x.len();
    let (lo, hi) = (x[0], x[n - 1]);
    let outside = v < lo || v > hi;
    if outside {
        match extrap {
            Extrap::Nan | Extrap::Error => return [f64::NAN; 3],
            Extrap::Clamp => return [if v < lo { y[0] } else { y[n - 1] }, 0.0, 0.0],
            Extrap::Extrapolate => {}
        }
    }
    let i = interval(x, v);
    let c = coeffs(x, y, s, i);
    let d = v - x[i];
    let mut r = [horner(&c, d), 0.0, 0.0];
    if !outside {
        if let Ok(j) = x.binary_search_by(|t| t.partial_cmp(&v).unwrap()) {
            r[0] = y[j];
        }
    }
    if deriv >= 1 {
        r[1] = horner_d1(&c, d);
    }
    if deriv >= 2 {
        r[2] = horner_d2(&c, d);
    }
    r
}

impl Operator for Spline {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let (x, ys, y_1d) = parse_xy(args, host)?;
        let n = x.len();
        let method = match args.get("method").and_then(|v| v.as_str()).unwrap_or("spline") {
            "pchip" => CubicMethod::Pchip,
            "makima" => CubicMethod::Makima,
            _ => CubicMethod::Spline,
        };
        let ends = match args.get("end_slopes") {
            None => None,
            Some(v) => {
                if method != CubicMethod::Spline {
                    let mn = method.name();
                    return Err(OpError::new("E.VALIDATION.OPTION_CONFLICT", format!("end_slopes 只用于 method = spline（固定端点斜率的样条）；{mn} 的端点斜率由局部公式决定。"), format!("二选一：删掉 end_slopes 用 {mn}，或删掉 method 用带端点斜率的样条。"))
                        .path("/end_slopes")
                        .detail("conflicting_fields", json!(["method", "end_slopes"]))
                        .detail("mode", json!(mn))
                        .detail("mode_given", json!(true))
                        .remedy(ask_user("which_curve", &format!("问用户要用 {mn}，还是端点斜率固定的三次样条")))
                        .remedy(modify_input("remove_end_slopes", &format!("删除 end_slopes，用 {mn}"), "medium", true, json!([{"op": "remove", "path": "/end_slopes"}])))
                        .remedy(modify_input("remove_method", "删除 method（缺省 spline），保留端点斜率", "medium", true, json!([{"op": "remove", "path": "/method"}]))));
                }
                let (e, sh) = vec1(v, "/end_slopes", host)?;
                let k = ys.len();
                let ok = if y_1d { sh == vec![2] } else { sh == vec![k, 2] };
                if !ok {
                    let want = if y_1d { "[2]".to_string() } else { format!("[{k}, 2]") };
                    return Err(OpError::new("E.VALIDATION.SHAPE", format!("end_slopes 的 shape 是 {sh:?}；要求 {want}：每个通道一对 [起点斜率, 终点斜率]。"), "MATLAB 的写法 spline(x, [s0 y sn]) 在这里写成 end_slopes = [s0, sn]。").path("/end_slopes/shape"));
                }
                Some((0..k).map(|r| (e[2 * r], e[2 * r + 1])).collect())
            }
        };
        let xq = match args.get("xq") {
            None => {
                // F-8 / H-1: a field that does not apply without xq is rejected even when it holds its default
                for (f, why) in [("derivatives", "没有 xq 时 derivatives 不起作用。"), ("extrapolation", "没有 xq 时 extrapolation 不起作用。")] {
                    if args.get(f).is_some() {
                        return Err(conflict(f, why, "要求值就给出 xq；只要 pp 形式就删掉这个字段。"));
                    }
                }
                None
            }
            Some(v) => {
                let (q, qsh) = vec1(v, "/xq", host)?;
                if qsh.len() != 1 {
                    return Err(OpError::new("E.VALIDATION.SHAPE", format!("xq 的 shape 是 {qsh:?}；查询点要是一维 [q]。"), "把 xq 展成 shape [q]。").path("/xq/shape"));
                }
                Some(q)
            }
        };
        let deriv = args.get("derivatives").and_then(|v| v.as_u64()).unwrap_or(0) as usize;
        let extrap = match args.get("extrapolation").and_then(|v| v.as_str()).unwrap_or("error") {
            "nan" => Extrap::Nan,
            "clamp" => Extrap::Clamp,
            "extrapolate" => Extrap::Extrapolate,
            _ => Extrap::Error,
        };
        let lim = self.meta.manifest["limits"]["max_output_values"].as_u64().unwrap() as usize;
        let nq = xq.as_ref().map_or(0, |q| q.len());
        if ys.len().saturating_mul(nq.saturating_mul(deriv + 1) + 5 * n) > lim {
            return Err(OpError::new("E.RESOURCE.OUTPUT_TOO_LARGE", format!("输出超过上限 {lim} 个值。"), "分批查询，或减少通道数。").path(if nq > 0 { "/xq" } else { "/y" }));
        }
        let mut n_out = 0;
        if let Some(q) = &xq {
            let outside = out_of_range(&x, q);
            if extrap == Extrap::Error && !outside.is_empty() {
                return Err(extrapolation_required(&x, q, &outside));
            }
            n_out = outside.len();
        }
        Ok((In { x, ys, y_1d, method, ends, xq, deriv, extrap, n_out }, Vec::new()))
    }

    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let n = i.x.len();
        let k = i.ys.len();
        let (mut node_err, mut c2_err, mut viol) = (0.0f64, 0.0f64, 0usize);
        let (mut coefs, mut slopes) = (Vec::with_capacity(k * (n - 1) * 4), Vec::with_capacity(k * n));
        let nq = i.xq.as_ref().map_or(0, |q| q.len());
        let mut outs: [Vec<f64>; 3] = [Vec::with_capacity(k * nq), Vec::new(), Vec::new()];
        for (r, y) in i.ys.iter().enumerate() {
            let s = match i.method {
                CubicMethod::Pchip => pchip_slopes(&i.x, y),
                CubicMethod::Makima => makima_slopes(&i.x, y),
                CubicMethod::Spline => {
                    let s = match &i.ends {
                        Some(e) => clamped_slopes(&i.x, y, e[r].0, e[r].1),
                        None => spline_slopes(&i.x, y),
                    };
                    s.ok_or_else(|| OpError::new("E.NUMERICAL.SINGULAR", "三次样条的斜率方程组奇异（采样点间距异常）。", "检查 x 是否有极近的重复点；或改用 pchip/makima。").path("/x"))?
                }
            };
            for p in 0..n - 1 {
                coefs.extend(coeffs(&i.x, y, &s, p));
            }
            node_err = node_err.max(piece_end_rel(&i.x, y, &s));
            if i.method == CubicMethod::Spline {
                c2_err = c2_err.max(c2_rel(&i.x, y, &s));
            }
            if let Some(q) = &i.xq {
                for &v in q {
                    let e = eval_at(&i.x, y, &s, i.extrap, i.deriv, v);
                    if i.method == CubicMethod::Pchip && v >= i.x[0] && v <= i.x[n - 1] {
                        let p = interval(&i.x, v);
                        let (a, b) = (y[p].min(y[p + 1]), y[p].max(y[p + 1]));
                        let slack = 4.0 * U * a.abs().max(b.abs());
                        if e[0] < a - slack || e[0] > b + slack {
                            viol += 1;
                        }
                    }
                    for d in 0..=i.deriv {
                        outs[d].push(e[d]);
                    }
                }
            }
            slopes.extend(s);
            ctx.check()?;
        }
        let arr = |shape: Vec<usize>, d: &[f64]| json!({"dtype": "f64", "shape": shape, "data": d.iter().map(|v| num(*v)).collect::<Vec<_>>()});
        let ch = |inner: Vec<usize>| -> Vec<usize> { if i.y_1d { inner } else { [vec![k], inner].concat() } };
        let tol = 64.0 * U;
        let in_range_nan = |v: f64, q: f64| v.is_finite() || (i.extrap == Extrap::Nan && (q < i.x[0] || q > i.x[n - 1]));
        let finite = coefs.iter().all(|v| v.is_finite())
            && i.xq.as_ref().map_or(true, |q| (0..=i.deriv).all(|d| outs[d].iter().zip(q.iter().cycle()).all(|(v, &t)| in_range_nan(*v, t))));
        let checks = json!({
            "all_finite": finite,
            "pieces_interpolate": node_err <= tol,
            "spline_c2": if i.method == CubicMethod::Spline { json!(c2_err <= 1e3 * tol) } else { Value::Null },
            "local_bounds": if i.method == CubicMethod::Pchip && i.xq.is_some() { json!(viol == 0) } else { Value::Null },
        });
        let mut warnings = Vec::new();
        if i.n_out > 0 && i.extrap == Extrap::Extrapolate {
            warnings.push(Warning::new("W.ACCURACY.EXTRAPOLATED", format!("{} 个查询点在数据范围外，按端点那一段三次多项式外推；外推值没有数据支持，误差无界。", i.n_out)).path("/xq"));
        }
        let end_cond = match i.method {
            CubicMethod::Pchip => "pchip",
            CubicMethod::Makima => "makima",
            CubicMethod::Spline => if i.ends.is_some() { "clamped" } else { "not-a-knot" },
        };
        let mut result = json!({
            "pp": {"form": "pp", "breaks": arr(vec![n], &i.x), "coefs": arr(ch(vec![n - 1, 4]), &coefs), "pieces": n - 1, "order": 4, "dim": k},
            "slopes": arr(ch(vec![n]), &slopes),
            "method": i.method.name(),
            "end_conditions": end_cond,
        });
        if i.xq.is_some() {
            result["yq"] = arr(ch(vec![nq]), &outs[0]);
            if i.deriv >= 1 {
                result["dyq"] = arr(ch(vec![nq]), &outs[1]);
            }
            if i.deriv >= 2 {
                result["d2yq"] = arr(ch(vec![nq]), &outs[2]);
            }
            result["derivatives"] = json!(i.deriv);
            result["extrapolation"] = json!(i.extrap.name());
            result["out_of_range_count"] = json!(i.n_out);
        }
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"piece_end_rel": num(node_err), "spline_c2_rel": if i.method == CubicMethod::Spline { num(c2_err) } else { Value::Null }, "definition": "同 interp1 IP-5：每段在右端点处与数据之差 / (|y_k| + |y_{k+1}| + (|s_k| + |s_{k+1}|)·h)；样条：内部节点两侧二阶导之差 / 全局尺度"},
            "condition": {"n": n, "min_spacing": num((0..n - 1).map(|t| i.x[t + 1] - i.x[t]).fold(f64::INFINITY, f64::min))},
            "error_estimate": {"kind": "rounding_only", "note": "只含舍入误差；插值曲线相对未知函数的误差取决于数据，算子无法估计"},
            "checks": checks,
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"local_bounds_violations": viol}
        });
        Ok(Output { result, trust, warnings })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;

    fn call(args: Value) -> Value {
        Spline::new().call(&args, &HostCtx::default())
    }
    fn v(d: &[f64]) -> Value {
        json!({"dtype": "f64", "shape": [d.len()], "data": d})
    }
    fn data(env: &Value, k: &str) -> Vec<f64> {
        env["result"][k]["data"].as_array().unwrap().iter().map(|t| t.as_f64().unwrap_or(f64::NAN)).collect()
    }

    #[test]
    fn clamped_reproduces_cubic_with_derivatives() {
        let f = |t: f64| t * t * t - 2.0 * t * t + 0.5;
        let df = |t: f64| 3.0 * t * t - 4.0 * t;
        let x = [0.0, 0.7, 1.5, 2.0];
        let y: Vec<f64> = x.iter().map(|&t| f(t)).collect();
        let q = [0.1, 1.0, 1.9];
        let env = call(json!({"x": v(&x), "y": v(&y), "end_slopes": v(&[df(0.0), df(2.0)]), "xq": v(&q), "derivatives": 2}));
        assert_eq!(env["status"], "ok", "{}", env["error"]);
        assert_eq!(env["result"]["end_conditions"], "clamped");
        for (j, &t) in q.iter().enumerate() {
            assert!((data(&env, "yq")[j] - f(t)).abs() < 1e-14);
            assert!((data(&env, "dyq")[j] - df(t)).abs() < 1e-13);
            assert!((data(&env, "d2yq")[j] - (6.0 * t - 4.0)).abs() < 1e-12);
        }
        assert_eq!(env["result"]["pp"]["coefs"]["shape"], json!([3, 4]));
        assert!((data_pp(&env)[0] - 1.0).abs() < 1e-13, "leading coefficient of a cubic");
    }
    fn data_pp(env: &Value) -> Vec<f64> {
        env["result"]["pp"]["coefs"]["data"].as_array().unwrap().iter().map(|t| t.as_f64().unwrap()).collect()
    }

    #[test]
    fn conflicts_and_shapes() {
        let base = json!({"x": v(&[0.0, 1.0, 2.0]), "y": v(&[0.0, 1.0, 0.0])});
        let mut a = base.clone();
        a["method"] = json!("pchip");
        a["end_slopes"] = v(&[0.0, 0.0]);
        assert_eq!(call(a)["error"]["code"], "E.VALIDATION.OPTION_CONFLICT");
        let mut a = base.clone();
        a["method"] = json!("makima");
        a["end_slopes"] = v(&[0.0, 0.0]);
        assert_eq!(call(a)["error"]["code"], "E.VALIDATION.OPTION_CONFLICT");
        let mut a = base.clone();
        a["method"] = json!("makima");
        a["xq"] = v(&[0.5, 1.5]);
        a["derivatives"] = json!(1);
        let mk = call(a);
        assert_eq!(mk["status"], "ok", "{}", mk["error"]);
        assert_eq!(mk["result"]["end_conditions"], "makima");
        assert!(mk["trust"]["checks"]["spline_c2"].is_null());
        assert!(mk["trust"]["checks"]["local_bounds"].is_null());
        let mut a = base.clone();
        a["derivatives"] = json!(1);
        assert_eq!(call(a)["error"]["code"], "E.VALIDATION.OPTION_CONFLICT");
        let mut a = base.clone();
        a["end_slopes"] = v(&[0.0, 0.0, 1.0]);
        assert_eq!(call(a)["error"]["code"], "E.VALIDATION.SHAPE");
        let env = call(base);
        assert_eq!(env["status"], "ok");
        assert!(env["result"].get("yq").is_none());
    }
}
