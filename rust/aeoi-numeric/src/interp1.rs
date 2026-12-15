//! interp.grid.interp1 — 1-D interpolation of tabulated data (spec 10.20, v0.4.10).
//!
//! Methods: linear (numpy.interp arithmetic), nearest (ties → right neighbour, scipy "nearest-up": choose
//! x[i+1] iff xq ≥ x[i]/2 + x[i+1]/2), previous, next, pchip (Fritsch–Butland slopes, scipy
//! PchipInterpolator = MATLAB pchip), makima (Moler–Ionita modified Akima = MATLAB makima, v0.4.53),
//! spline (cubic, not-a-knot ends = MATLAB spline / scipy CubicSpline).
//! Cubic pieces are evaluated like scipy PPoly: c = [t/h, (m − s_i)/h − t, s_i, y_i], t = (s_i + s_{i+1} − 2m)/h,
//! p = ((c0·d + c1)·d + c2)·d + c3, d = xq − x_i. A query equal to a node returns that node's y exactly.
//! Outside [x_0, x_{n−1}]: extrapolation = error (default, author's decision 2026-11-25) | nan | clamp |
//! extrapolate (linear/cubic: the end piece continued; nearest/previous/next: the end value).
use aeoi_core::error::{modify_input, OpError, Warning};
use aeoi_core::kernels::spline::{c2_rel, coeffs, horner, interval, makima_slopes, pchip_slopes, piece_end_rel, spline_slopes};
use aeoi_core::matrix::{parse_array, Array, Elems};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Interp1, "interp.grid.interp1");

const U: f64 = f64::EPSILON / 2.0;

#[derive(Clone, Copy, PartialEq)]
enum Method {
    Linear,
    Nearest,
    Previous,
    Next,
    Pchip,
    Makima,
    Spline,
}
impl Method {
    fn name(self) -> &'static str {
        match self {
            Method::Linear => "linear",
            Method::Nearest => "nearest",
            Method::Previous => "previous",
            Method::Next => "next",
            Method::Pchip => "pchip",
            Method::Makima => "makima",
            Method::Spline => "spline",
        }
    }
    fn cubic(self) -> bool {
        matches!(self, Method::Pchip | Method::Makima | Method::Spline)
    }
    fn has_local_bounds(self) -> bool {
        !matches!(self, Method::Spline | Method::Makima)
    }
}

#[derive(Clone, Copy, PartialEq)]
pub(crate) enum Extrap {
    Error,
    Nan,
    Clamp,
    Extrapolate,
}
impl Extrap {
    pub(crate) fn name(self) -> &'static str {
        match self {
            Extrap::Error => "error",
            Extrap::Nan => "nan",
            Extrap::Clamp => "clamp",
            Extrap::Extrapolate => "extrapolate",
        }
    }
}

pub struct In {
    x: Vec<f64>,
    ys: Vec<Vec<f64>>,
    y_1d: bool,
    xq: Vec<f64>,
    method: Method,
    extrap: Extrap,
    n_out: usize,
}

pub(crate) fn vec1(v: &Value, path: &str, host: &HostCtx) -> Result<(Vec<f64>, Vec<usize>), OpError> {
    match parse_array(v, path, host, false)? {
        Array::Dense(d) => {
            let data = match &d.data {
                Elems::F64(x) => x.clone(),
                Elems::I64(x) => x.iter().map(|&t| t as f64).collect(),
                _ => return Err(OpError::new("E.VALIDATION.DTYPE", format!("{path} 需要实数（f64 或 i64）。"), "把它转成 f64。").path(&format!("{path}/dtype"))),
            };
            Ok((data, d.shape.clone()))
        }
        Array::Sparse(_) => Err(OpError::new("E.VALIDATION.SHAPE", format!("{path} 不接受稀疏编码。"), "用稠密向量。").path(path)),
    }
}

/// x [n] strictly increasing (n ≥ 2) and y [n] or [k, n] (one channel per row): IP-1, shared with spline (SP-1).
pub(crate) fn parse_xy(args: &Value, host: &HostCtx) -> Result<(Vec<f64>, Vec<Vec<f64>>, bool), OpError> {
    let (x, xs) = vec1(&args["x"], "/x", host)?;
    if xs.len() != 1 {
        return Err(OpError::new("E.VALIDATION.SHAPE", format!("x 的 shape 是 {xs:?}；采样点要是一维 [n]。"), "把 x 写成 shape [n]。").path("/x/shape"));
    }
    let n = x.len();
    if n < 2 {
        return Err(OpError::new("E.VALIDATION.SHAPE", format!("x 只有 {n} 个点；插值至少要 2 个。"), "至少给出两个采样点。").path("/x"));
    }
    if let Some(j) = (0..n - 1).find(|&j| x[j + 1] <= x[j]) {
        let decreasing = (0..n - 1).all(|t| x[t + 1] < x[t]);
        let hint = if decreasing { "x 是严格递减的：把 x 与 y（沿采样那一维）一起倒序后再调用。" } else { "x 必须严格递增：排序（y 跟着同样重排），并合并重复的 x。" };
        return Err(OpError::new("E.VALIDATION.GRID", format!("x 不是严格递增：x[{}] = {} ≥ x[{}] = {}。", j, x[j], j + 1, x[j + 1]), hint).path(&format!("/x/data/{}", j + 1)).detail("index", json!(j + 1)).detail("decreasing", json!(decreasing)));
    }
    let (yv, ysh) = vec1(&args["y"], "/y", host)?;
    let (ys, y_1d): (Vec<Vec<f64>>, bool) = match ysh.as_slice() {
        [len] if *len == n => (vec![yv], true),
        [k, len] if *len == n && *k >= 1 => ((0..*k).map(|r| yv[r * n..(r + 1) * n].to_vec()).collect(), false),
        _ => {
        return Err(OpError::new("E.VALIDATION.SHAPE", format!("y 的 shape 是 {ysh:?}；要求 [n] 或 [k, n]（n = len(x) = {n}，每行一个通道）。"), "MATLAB 习惯按列存通道；这里按行存：[k, n]。若 y 是 [n, k]，先转置。").path("/y/shape").detail("n", json!(n)));
        }
    };
    Ok((x, ys, y_1d))
}

pub(crate) fn out_of_range(x: &[f64], xq: &[f64]) -> Vec<usize> {
    let (lo, hi) = (x[0], x[x.len() - 1]);
    (0..xq.len()).filter(|&t| xq[t] < lo || xq[t] > hi).collect()
}

/// IP-3: E.DOMAIN.EXTRAPOLATION_REQUIRED with the three confirmation-required patches (shared with spline SP-4).
pub(crate) fn extrapolation_required(x: &[f64], xq: &[f64], outside: &[usize]) -> OpError {
    let (lo, hi) = (x[0], x[x.len() - 1]);
    let first = outside[0];
    let (qmin, qmax) = xq.iter().fold((f64::INFINITY, f64::NEG_INFINITY), |(a, b), &v| (a.min(v), b.max(v)));
    let patch = |v: &str| json!([{"op": "add", "path": "/extrapolation", "value": v}]);
    OpError::new("E.DOMAIN.EXTRAPOLATION_REQUIRED", format!("{} 个查询点在数据范围 [{lo}, {hi}] 之外（第一个是 xq[{first}] = {}；xq 范围 [{qmin}, {qmax}]）。插值只在数据范围内有依据；范围外要不要给值、怎么给，需要调用方决定。", outside.len(), xq[first]), "问用户范围外要哪种处理，再加上 extrapolation：nan（标成缺失）、clamp（取端点值）或 extrapolate（把端点那一段延长）。")
        .path(&format!("/xq/data/{first}"))
        .detail("count", json!(outside.len()))
        .detail("x_range", json!([num(lo), num(hi)]))
        .detail("xq_range", json!([num(qmin), num(qmax)]))
        .remedy(modify_input("extrapolation_nan", "范围外给 NaN（标成缺失）", "medium", true, patch("nan")))
        .remedy(modify_input("extrapolation_clamp", "范围外取最近端点的值", "medium", true, patch("clamp")))
        .remedy(modify_input("extrapolation_extrapolate", "把端点那一段（直线或三次多项式）延长", "low", true, patch("extrapolate")))
}

fn eval_one(x: &[f64], y: &[f64], s: Option<&[f64]>, method: Method, extrap: Extrap, v: f64) -> f64 {
    let n = x.len();
    let (lo, hi) = (x[0], x[n - 1]);
    let outside = v < lo || v > hi;
    if outside {
        match extrap {
            Extrap::Nan | Extrap::Error => return f64::NAN,
            Extrap::Clamp => return if v < lo { y[0] } else { y[n - 1] },
            Extrap::Extrapolate => {
                if matches!(method, Method::Nearest | Method::Previous | Method::Next) {
                    return if v < lo { y[0] } else { y[n - 1] };
                }
            }
        }
    }
    // exact node → its value
    if !outside {
        if let Ok(j) = x.binary_search_by(|t| t.partial_cmp(&v).unwrap()) {
            return y[j];
        }
    }
    let i = interval(x, v);
    match method {
        Method::Linear => {
            let slope = (y[i + 1] - y[i]) / (x[i + 1] - x[i]);
            slope * (v - x[i]) + y[i]
        }
        Method::Nearest => {
            let bound = x[i] / 2.0 + x[i + 1] / 2.0;
            if v >= bound {
                y[i + 1]
            } else {
                y[i]
            }
        }
        Method::Previous => y[i],
        Method::Next => y[i + 1],
        Method::Pchip | Method::Makima | Method::Spline => horner(&coeffs(x, y, s.unwrap(), i), v - x[i]),
    }
}

impl Operator for Interp1 {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let (x, ys, y_1d) = parse_xy(args, host)?;
        let (xq, qsh) = vec1(&args["xq"], "/xq", host)?;
        if qsh.len() != 1 {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("xq 的 shape 是 {qsh:?}；查询点要是一维 [q]。"), "把 xq 展成 shape [q]。").path("/xq/shape"));
        }
        let method = match args.get("method").and_then(|v| v.as_str()).unwrap_or("linear") {
            "nearest" => Method::Nearest,
            "previous" => Method::Previous,
            "next" => Method::Next,
            "pchip" => Method::Pchip,
            "makima" => Method::Makima,
            "spline" => Method::Spline,
            _ => Method::Linear,
        };
        let extrap = match args.get("extrapolation").and_then(|v| v.as_str()).unwrap_or("error") {
            "nan" => Extrap::Nan,
            "clamp" => Extrap::Clamp,
            "extrapolate" => Extrap::Extrapolate,
            _ => Extrap::Error,
        };
        let lim = self.meta.manifest["limits"]["max_output_values"].as_u64().unwrap() as usize;
        if ys.len().saturating_mul(xq.len()) > lim {
            return Err(OpError::new("E.RESOURCE.OUTPUT_TOO_LARGE", format!("输出 {} × {} 个值超过上限 {lim}。", ys.len(), xq.len()), "分批查询。").path("/xq"));
        }
        let outside = out_of_range(&x, &xq);
        if extrap == Extrap::Error && !outside.is_empty() {
            return Err(extrapolation_required(&x, &xq, &outside));
        }
        Ok((In { x, ys, y_1d, xq, method, extrap, n_out: outside.len() }, Vec::new()))
    }

    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let n = i.x.len();
        let q = i.xq.len();
        let mut out = Vec::with_capacity(i.ys.len() * q);
        let (mut node_err, mut c2_err, mut shape_viol) = (0.0f64, 0.0f64, 0usize);
        let mut warnings = Vec::new();
        for y in &i.ys {
            let s: Option<Vec<f64>> = match i.method {
                Method::Pchip => Some(pchip_slopes(&i.x, y)),
                Method::Makima => Some(makima_slopes(&i.x, y)),
                Method::Spline => Some(spline_slopes(&i.x, y).ok_or_else(|| OpError::new("E.NUMERICAL.SINGULAR", "三次样条的斜率方程组奇异（采样点间距异常）。", "检查 x 是否有极近的重复点；或改用 pchip/makima/linear。").path("/x"))?),
                _ => None,
            };
            if let Some(s) = &s {
                node_err = node_err.max(piece_end_rel(&i.x, y, s));
                if i.method == Method::Spline && n >= 3 {
                    c2_err = c2_err.max(c2_rel(&i.x, y, s));
                }
            }
            for &v in &i.xq {
                let r = eval_one(&i.x, y, s.as_deref(), i.method, i.extrap, v);
                if i.method.has_local_bounds() && v >= i.x[0] && v <= i.x[n - 1] {
                    let k = interval(&i.x, v);
                    let (a, b) = (y[k].min(y[k + 1]), y[k].max(y[k + 1]));
                    let slack = 4.0 * U * (a.abs().max(b.abs()));
                    if r < a - slack || r > b + slack {
                        shape_viol += 1;
                    }
                }
                out.push(r);
            }
            ctx.check()?;
        }
        let tol = 64.0 * U;
        let finite = out.iter().zip(i.xq.iter().cycle()).all(|(r, &v)| r.is_finite() || (i.extrap == Extrap::Nan && (v < i.x[0] || v > i.x[n - 1])));
        // IP-6 / open question 26: checks that do not apply to this method are JSON null (not a vacuous true).
        // pieces_interpolate is a universal claim over cubic pieces and is genuinely true when there are none.
        let checks = json!({
            "all_finite": finite,
            "pieces_interpolate": node_err <= tol,
            "spline_c2": if i.method == Method::Spline { json!(c2_err <= 1e3 * tol) } else { Value::Null },
            "local_bounds": if i.method.has_local_bounds() { json!(shape_viol == 0) } else { Value::Null },
        });
        if i.n_out > 0 && i.extrap == Extrap::Extrapolate {
            warnings.push(Warning::new("W.ACCURACY.EXTRAPOLATED", format!("{} 个查询点在数据范围外，按 {} 的端点那一段外推；外推值没有数据支持，误差无界。", i.n_out, i.method.name())).path("/xq"));
        }
        let shape: Vec<usize> = if i.y_1d { vec![q] } else { vec![i.ys.len(), q] };
        let result = json!({
            "yq": {"dtype": "f64", "shape": shape, "data": out.iter().map(|v| num(*v)).collect::<Vec<_>>()},
            "method": i.method.name(),
            "extrapolation": i.extrap.name(),
            "out_of_range_count": i.n_out,
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": if i.method.cubic() { json!({"piece_end_rel": num(node_err), "spline_c2_rel": if i.method == Method::Spline { num(c2_err) } else { Value::Null }, "definition": "每段三次多项式在右端点处与数据之差 / (|y_k| + |y_{k+1}| + (|s_k| + |s_{k+1}|)·h)；样条：内部节点两侧二阶导之差 / 全局尺度（最大的二阶导项与 max|y|/max(h)² 中的较大者）"}) } else { Value::Null },
            "condition": {"n": n, "min_spacing": num((0..n - 1).map(|k| i.x[k + 1] - i.x[k]).fold(f64::INFINITY, f64::min))},
            "error_estimate": {"kind": "rounding_only", "note": "只含舍入误差（相对量级 ~10u）；插值本身相对未知函数的误差取决于数据，算子无法估计"},
            "checks": checks,
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"local_bounds_violations": shape_viol, "local_bounds_applies": i.method.has_local_bounds(), "spline_c2_applies": i.method == Method::Spline}
        });
        Ok(Output { result, trust, warnings })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;

    fn call(args: Value) -> Value {
        Interp1::new().call(&args, &HostCtx::default())
    }
    fn v(d: &[f64]) -> Value {
        json!({"dtype": "f64", "shape": [d.len()], "data": d})
    }
    fn yq(env: &Value) -> Vec<f64> {
        env["result"]["yq"]["data"].as_array().unwrap().iter().map(|t| t.as_f64().unwrap_or(f64::NAN)).collect()
    }

    #[test]
    fn linear_and_nodes() {
        let env = call(json!({"x": v(&[0.0, 1.0, 3.0]), "y": v(&[0.0, 2.0, 6.0]), "xq": v(&[0.5, 1.0, 2.0, 3.0])}));
        assert_eq!(env["status"], "ok", "{}", env["error"]);
        assert_eq!(yq(&env), vec![1.0, 2.0, 4.0, 6.0]);
        assert!(env["trust"]["checks"]["spline_c2"].is_null(), "linear: spline_c2 must be null, got {}", env["trust"]);
        assert_eq!(env["trust"]["checks"]["local_bounds"], true);
        assert_eq!(env["receipt"]["evidence"]["claim"], "verified");
    }

    #[test]
    fn spline_reproduces_cubic() {
        let x: Vec<f64> = (0..7).map(|t| t as f64 * 0.5).collect();
        let y: Vec<f64> = x.iter().map(|t| t * t * t - 2.0 * t + 1.0).collect();
        let q = [0.1, 0.77, 1.3, 2.9];
        let env = call(json!({"x": v(&x), "y": v(&y), "xq": v(&q), "method": "spline"}));
        assert_eq!(env["status"], "ok", "{}", env["error"]);
        for (got, t) in yq(&env).iter().zip(q) {
            let want = t * t * t - 2.0 * t + 1.0;
            assert!((got - want).abs() < 1e-13, "{t}: {got} vs {want}");
        }
        assert_eq!(env["trust"]["checks"]["spline_c2"], true);
        assert!(env["trust"]["checks"]["local_bounds"].is_null(), "spline: local_bounds must be null, got {}", env["trust"]);
        assert_eq!(env["receipt"]["evidence"]["claim"], "verified");
    }

    #[test]
    fn extrapolation_rules() {
        let base = json!({"x": v(&[0.0, 1.0]), "y": v(&[0.0, 1.0]), "xq": v(&[-1.0, 0.5, 2.0])});
        let e = call(base.clone());
        assert_eq!(e["error"]["code"], "E.DOMAIN.EXTRAPOLATION_REQUIRED");
        assert_eq!(e["error"]["remediation"].as_array().unwrap().len(), 3);
        let mut a = base.clone();
        a["extrapolation"] = json!("clamp");
        assert_eq!(yq(&call(a)), vec![0.0, 0.5, 1.0]);
        let mut a = base.clone();
        a["extrapolation"] = json!("extrapolate");
        let env = call(a);
        assert_eq!(yq(&env), vec![-1.0, 0.5, 2.0]);
        assert!(env["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.ACCURACY.EXTRAPOLATED"));
        let mut a = base;
        a["extrapolation"] = json!("nan");
        let r = yq(&call(a));
        assert!(r[0].is_nan() && r[2].is_nan() && r[1] == 0.5);
    }

    #[test]
    fn nearest_ties_go_right_and_grid_errors() {
        let env = call(json!({"x": v(&[0.0, 1.0, 2.0]), "y": v(&[10.0, 20.0, 30.0]), "xq": v(&[0.5, 1.49, 1.5]), "method": "nearest"}));
        assert_eq!(yq(&env), vec![20.0, 20.0, 30.0]);
        let e = call(json!({"x": v(&[0.0, 1.0, 1.0]), "y": v(&[1.0, 2.0, 3.0]), "xq": v(&[0.5])}));
        assert_eq!(e["error"]["code"], "E.VALIDATION.GRID");
    }

    #[test]
    fn pchip_is_monotone() {
        let x = [0.0, 1.0, 2.0, 3.0, 4.0];
        let y = [0.0, 0.0, 1.0, 1.0, 5.0];
        let q: Vec<f64> = (0..=40).map(|t| t as f64 * 0.1).collect();
        let env = call(json!({"x": v(&x), "y": v(&y), "xq": v(&q), "method": "pchip"}));
        assert_eq!(env["trust"]["checks"]["local_bounds"], true);
        let r = yq(&env);
        assert!(r.windows(2).all(|w| w[1] >= w[0] - 1e-15));
    }

    #[test]
    fn makima_avoids_flat_overshoot() {
        let x = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0];
        let y = [-1.0, -1.0, -1.0, 0.0, 1.0, 1.0, 1.0];
        let q: Vec<f64> = (10..=70).map(|t| t as f64 * 0.1).collect();
        let env = call(json!({"x": v(&x), "y": v(&y), "xq": v(&q), "method": "makima"}));
        assert_eq!(env["status"], "ok", "{}", env["error"]);
        assert!(env["trust"]["checks"]["spline_c2"].is_null());
        assert!(env["trust"]["checks"]["local_bounds"].is_null());
        assert_eq!(env["receipt"]["evidence"]["claim"], "verified");
        let r = yq(&env);
        assert!(r.iter().all(|&t| (-1.0 - 1e-15..=1.0 + 1e-15).contains(&t)), "makima flat step stays in [-1, 1]: {r:?}");
    }
}
