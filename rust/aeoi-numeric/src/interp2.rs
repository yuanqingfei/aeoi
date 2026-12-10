//! interp.grid.interp2 — interpolation of gridded 2-D data in MATLAB meshgrid layout, spec 10.76 (v0.4.48).
//!
//! v is [ny, nx]: v[j][i] is the value at (x_i, y_j) (MATLAB V(j, i)). Methods (author's decision 2026-12-10):
//! linear (default), nearest, cubic (Keys cubic convolution, a = −1/2, uniform grid, MATLAB 'cubic'), spline
//! (tensor-product not-a-knot spline, MATLAB 'spline'). Every method interpolates along x first (on each row it
//! needs), then along y through those row values; a coordinate equal to a grid node selects that node exactly.
//! The 1-D pieces are the interp1 / spline kernels (aeoi-core::kernels::spline, RI-1). Queries are points
//! (xq[k], yq[k]) or the grid xq × yq (result [len(yq), len(xq)], meshgrid). Outside the grid: extrapolation =
//! error (default, as interp1) | nan | clamp (coordinates clamped to the grid) | extrapolate.
use crate::interp1::{vec1, Extrap};
use aeoi_core::error::{modify_input, OpError, Warning};
use aeoi_core::kernels::spline::{coeffs, horner, interval, keys_eval_with, nonuniform_at, piece_end_rel, spline_slopes};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Interp2, "interp.grid.interp2");

const U: f64 = f64::EPSILON / 2.0;

#[derive(Clone, Copy, PartialEq)]
enum Method {
    Linear,
    Nearest,
    Cubic,
    Spline,
}
impl Method {
    fn name(self) -> &'static str {
        match self {
            Method::Linear => "linear",
            Method::Nearest => "nearest",
            Method::Cubic => "cubic",
            Method::Spline => "spline",
        }
    }
}

pub struct In {
    x: Vec<f64>,
    y: Vec<f64>,
    v: Vec<f64>, // row-major [ny, nx]
    xq: Vec<f64>,
    yq: Vec<f64>,
    grid: bool,
    method: Method,
    extrap: Extrap,
}

fn axis(args: &Value, name: &str, host: &HostCtx, min_n: usize, method: Method) -> Result<Vec<f64>, OpError> {
    let p = format!("/{name}");
    let (a, sh) = vec1(&args[name], &p, host)?;
    if sh.len() != 1 {
        return Err(OpError::new("E.VALIDATION.SHAPE", format!("{name} 的 shape 是 {sh:?}；网格坐标要是一维向量（MATLAB meshgrid 的 X、Y 矩阵在这里只写一行 / 一列）。"), format!("把 {name} 写成 shape [n] 的坐标向量。")).path(&format!("{p}/shape")));
    }
    if a.len() < min_n {
        let mut e = OpError::new("E.VALIDATION.SHAPE", format!("{name} 只有 {} 个点；method = {} 每个方向至少要 {min_n} 个。", a.len(), method.name()), "增加网格点，或换一个需要点数更少的方法。").path(&p);
        if a.len() >= 2 && method == Method::Cubic {
            e = e.remedy(modify_input("method_linear", "改用 linear（每个方向 2 个点就够）", "medium", true, json!([{"op": "add", "path": "/method", "value": "linear"}])));
        }
        return Err(e);
    }
    if let Some(j) = (0..a.len() - 1).find(|&j| a[j + 1] <= a[j]) {
        let decreasing = (0..a.len() - 1).all(|t| a[t + 1] < a[t]);
        let hint = if decreasing { format!("{name} 是严格递减的：把 {name} 和 v 沿这一维一起倒序后再调用。") } else { format!("{name} 必须严格递增：排序（v 跟着同样重排），并合并重复点。") };
        return Err(OpError::new("E.VALIDATION.GRID", format!("{name} 不是严格递增：{name}[{}] = {} ≥ {name}[{}] = {}。", j, a[j], j + 1, a[j + 1]), hint).path(&format!("{p}/data/{}", j + 1)).detail("index", json!(j + 1)).detail("decreasing", json!(decreasing)));
    }
    if method == Method::Cubic {
        if let Some(j) = nonuniform_at(&a) {
            return Err(OpError::new("E.VALIDATION.GRID", format!("method = cubic（三次卷积）要求每个方向等间距；{name} 的第 {j} 个间隔是 {}，平均间隔是 {}。", a[j + 1] - a[j], (a[a.len() - 1] - a[0]) / (a.len() - 1) as f64), "非等距网格用 spline（MATLAB 在这种情况下也要求改用 spline）。")
                .path(&format!("{p}/data/{}", j + 1))
                .remedy(modify_input("method_spline", "改用 spline（张量积 not-a-knot 样条，允许非等距）", "medium", true, json!([{"op": "add", "path": "/method", "value": "spline"}]))));
        }
    }
    Ok(a)
}

/// Interval and exact-node index of v on axis a (interp1's location rule).
fn locate(a: &[f64], v: f64) -> (usize, Option<usize>) {
    let exact = if v >= a[0] && v <= a[a.len() - 1] { a.binary_search_by(|t| t.partial_cmp(&v).unwrap()).ok() } else { None };
    (interval(a, v), exact)
}

fn lin(a: &[f64], i: usize, v: f64, f0: f64, f1: f64) -> f64 {
    let slope = (f1 - f0) / (a[i + 1] - a[i]);
    slope * (v - a[i]) + f0
}

struct Grid<'a> {
    x: &'a [f64],
    y: &'a [f64],
    v: &'a [f64],
    sx: Vec<Vec<f64>>, // spline: slopes along x of every row
}
impl<'a> Grid<'a> {
    fn at(&self, j: usize, i: usize) -> f64 {
        self.v[j * self.x.len() + i]
    }
    /// The value of row j at xv (along x only).
    fn row(&self, m: Method, j: usize, xv: f64) -> f64 {
        let (i, ex) = locate(self.x, xv);
        if let Some(e) = ex {
            return self.at(j, e);
        }
        match m {
            Method::Linear => lin(self.x, i, xv, self.at(j, i), self.at(j, i + 1)),
            Method::Nearest => {
                if xv >= self.x[i] / 2.0 + self.x[i + 1] / 2.0 {
                    self.at(j, i + 1)
                } else {
                    self.at(j, i)
                }
            }
            Method::Cubic => {
                let t = (xv - self.x[i]) / (self.x[i + 1] - self.x[i]);
                keys_eval_with(self.x.len(), i, t, |c| self.at(j, c))
            }
            Method::Spline => {
                let n = self.x.len();
                let row = &self.v[j * n..(j + 1) * n];
                horner(&coeffs(self.x, row, &self.sx[j], i), xv - self.x[i])
            }
        }
    }
    /// The interpolated value at (xv, yv) (already clamped if extrapolation = clamp). For spline, also returns
    /// the piece-end residual of the y-direction spline that was built.
    fn eval(&self, m: Method, xv: f64, yv: f64, col: Option<&(Vec<f64>, Vec<f64>)>) -> (f64, f64) {
        let (j, ey) = locate(self.y, yv);
        if let Some(e) = ey {
            return (self.row(m, e, xv), 0.0);
        }
        match m {
            Method::Linear => (lin(self.y, j, yv, self.row(m, j, xv), self.row(m, j + 1, xv)), 0.0),
            Method::Nearest => {
                let r = if yv >= self.y[j] / 2.0 + self.y[j + 1] / 2.0 { j + 1 } else { j };
                (self.row(m, r, xv), 0.0)
            }
            Method::Cubic => {
                let t = (yv - self.y[j]) / (self.y[j + 1] - self.y[j]);
                (keys_eval_with(self.y.len(), j, t, |r| self.row(m, r, xv)), 0.0)
            }
            Method::Spline => {
                let owned;
                let (r, s) = match col {
                    Some(c) => (&c.0, &c.1),
                    None => {
                        owned = self.column(xv);
                        (&owned.0, &owned.1)
                    }
                };
                (horner(&coeffs(self.y, r, s, j), yv - self.y[j]), 0.0)
            }
        }
    }
    /// Spline: the row values at xv and the y-direction not-a-knot slopes through them.
    fn column(&self, xv: f64) -> (Vec<f64>, Vec<f64>) {
        let r: Vec<f64> = (0..self.y.len()).map(|j| self.row(Method::Spline, j, xv)).collect();
        let s = spline_slopes(self.y, &r).unwrap_or_else(|| vec![f64::NAN; self.y.len()]);
        (r, s)
    }
}

impl Operator for Interp2 {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let method = match args.get("method").and_then(|v| v.as_str()).unwrap_or("linear") {
            "nearest" => Method::Nearest,
            "cubic" => Method::Cubic,
            "spline" => Method::Spline,
            _ => Method::Linear,
        };
        let min_n = if method == Method::Cubic { 3 } else { 2 };
        let x = axis(args, "x", host, min_n, method)?;
        let y = axis(args, "y", host, min_n, method)?;
        let (nx, ny) = (x.len(), y.len());
        let (v, vsh) = vec1(&args["v"], "/v", host)?;
        if vsh != vec![ny, nx] {
            let transposed = vsh == vec![nx, ny];
            let hint = if transposed { "v 看起来是 [nx, ny]（ndgrid / scipy 的布局）；这里同 MATLAB meshgrid：行对应 y、列对应 x，先转置。".to_string() } else { format!("v 的 shape 要是 [len(y), len(x)] = [{ny}, {nx}]：v[j][i] 是 (x_i, y_j) 处的值。") };
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("v 的 shape 是 {vsh:?}；要求 [{ny}, {nx}]（行对应 y，列对应 x，同 MATLAB meshgrid）。"), hint).path("/v/shape").detail("expected", json!([ny, nx])).detail("transposed", json!(transposed)));
        }
        let grid = args.get("query").and_then(|v| v.as_str()) == Some("grid");
        let mut q = Vec::new();
        for name in ["xq", "yq"] {
            let (a, sh) = vec1(&args[name], &format!("/{name}"), host)?;
            if sh.len() != 1 {
                return Err(OpError::new("E.VALIDATION.SHAPE", format!("{name} 的 shape 是 {sh:?}；查询坐标要是一维向量。"), "散点查询：xq、yq 是等长的坐标列表；网格查询：加 query = grid，xq、yq 是两个方向的坐标向量。").path(&format!("/{name}/shape")));
            }
            q.push(a);
        }
        let (yq, xq) = (q.pop().unwrap(), q.pop().unwrap());
        if !grid && xq.len() != yq.len() {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("散点查询要求 xq 与 yq 等长，现在是 {} 与 {}。", xq.len(), yq.len()), "若想要 xq × yq 的网格（MATLAB 传一个行向量和一个列向量的写法），加 query = grid。")
                .path("/yq")
                .remedy(modify_input("query_grid", "按 xq × yq 网格查询（结果 [len(yq), len(xq)]）", "medium", true, json!([{"op": "add", "path": "/query", "value": "grid"}]))));
        }
        let nout = if grid { xq.len().saturating_mul(yq.len()) } else { xq.len() };
        let lim = self.meta.manifest["limits"]["max_output_values"].as_u64().unwrap() as usize;
        if nout > lim {
            return Err(OpError::new("E.RESOURCE.OUTPUT_TOO_LARGE", format!("输出 {nout} 个值超过上限 {lim}。"), "分批查询。").path("/xq"));
        }
        let extrap = match args.get("extrapolation").and_then(|v| v.as_str()).unwrap_or("error") {
            "nan" => Extrap::Nan,
            "clamp" => Extrap::Clamp,
            "extrapolate" => Extrap::Extrapolate,
            _ => Extrap::Error,
        };
        if extrap == Extrap::Error {
            let bad = |a: &[f64], g: &[f64]| a.iter().position(|&t| t < g[0] || t > g[g.len() - 1]);
            let (bx, by) = (bad(&xq, &x), bad(&yq, &y));
            if bx.is_some() || by.is_some() {
                let count = if grid {
                    let cx = xq.iter().filter(|&&t| t < x[0] || t > x[nx - 1]).count();
                    let cy = yq.iter().filter(|&&t| t < y[0] || t > y[ny - 1]).count();
                    cx * yq.len() + cy * xq.len() - cx * cy
                } else {
                    (0..xq.len()).filter(|&k| xq[k] < x[0] || xq[k] > x[nx - 1] || yq[k] < y[0] || yq[k] > y[ny - 1]).count()
                };
                let (name, k, val) = match bx { Some(k) => ("xq", k, xq[k]), None => ("yq", by.unwrap(), yq[by.unwrap()]) };
                let patch = |v: &str| json!([{"op": "add", "path": "/extrapolation", "value": v}]);
                return Err(OpError::new("E.DOMAIN.EXTRAPOLATION_REQUIRED", format!("{count} 个查询点在网格 [{}, {}] × [{}, {}] 之外（第一个是 {name}[{k}] = {val}）。插值只在网格范围内有依据；范围外要不要给值、怎么给，需要调用方决定。", x[0], x[nx - 1], y[0], y[ny - 1]), "问用户范围外要哪种处理，再加上 extrapolation：nan（标成缺失）、clamp（坐标截到网格边界）或 extrapolate（把边上那一段延长）。")
                    .path(&format!("/{name}/data/{k}"))
                    .detail("count", json!(count))
                    .detail("x_range", json!([num(x[0]), num(x[nx - 1])]))
                    .detail("y_range", json!([num(y[0]), num(y[ny - 1])]))
                    .remedy(modify_input("extrapolation_nan", "范围外给 NaN（标成缺失）", "medium", true, patch("nan")))
                    .remedy(modify_input("extrapolation_clamp", "范围外把坐标截到网格边界", "medium", true, patch("clamp")))
                    .remedy(modify_input("extrapolation_extrapolate", "把边上那一段延长", "low", true, patch("extrapolate"))));
            }
        }
        Ok((In { x, y, v, xq, yq, grid, method, extrap }, Vec::new()))
    }

    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let (nx, ny) = (i.x.len(), i.y.len());
        let m = i.method;
        let mut sx = Vec::new();
        let mut piece_err = 0.0f64;
        if m == Method::Spline {
            for j in 0..ny {
                let row = &i.v[j * nx..(j + 1) * nx];
                let s = spline_slopes(&i.x, row).ok_or_else(|| OpError::new("E.NUMERICAL.SINGULAR", "x 方向样条的斜率方程组奇异（网格间距异常）。", "检查 x 是否有极近的点；或改用 linear。").path("/x"))?;
                piece_err = piece_err.max(piece_end_rel(&i.x, row, &s));
                sx.push(s);
            }
        }
        let g = Grid { x: &i.x, y: &i.y, v: &i.v, sx };
        let inside = |xv: f64, yv: f64| xv >= i.x[0] && xv <= i.x[nx - 1] && yv >= i.y[0] && yv <= i.y[ny - 1];
        let (mut n_out, mut viol) = (0usize, 0usize);
        let mut one = |xv: f64, yv: f64, col: Option<&(Vec<f64>, Vec<f64>)>| -> f64 {
            let ins = inside(xv, yv);
            if !ins {
                n_out += 1;
            }
            let (mut a, mut b) = (xv, yv);
            if !ins {
                match i.extrap {
                    Extrap::Nan | Extrap::Error => return f64::NAN,
                    Extrap::Clamp => {
                        a = xv.clamp(i.x[0], i.x[nx - 1]);
                        b = yv.clamp(i.y[0], i.y[ny - 1]);
                    }
                    Extrap::Extrapolate if m == Method::Nearest => {
                        a = xv.clamp(i.x[0], i.x[nx - 1]);
                        b = yv.clamp(i.y[0], i.y[ny - 1]);
                    }
                    Extrap::Extrapolate => {}
                }
            }
            let col = if col.is_some() && (a, b) == (xv, yv) { col } else { None };
            let (r, _) = g.eval(m, a, b, col);
            if ins && matches!(m, Method::Linear | Method::Nearest) {
                let (ci, cj) = (interval(&i.x, a), interval(&i.y, b));
                let c = [g.at(cj, ci), g.at(cj, ci + 1), g.at(cj + 1, ci), g.at(cj + 1, ci + 1)];
                let lo = c.iter().fold(f64::INFINITY, |s, &t| s.min(t));
                let hi = c.iter().fold(f64::NEG_INFINITY, |s, &t| s.max(t));
                let slack = 4.0 * U * lo.abs().max(hi.abs());
                if r < lo - slack || r > hi + slack {
                    viol += 1;
                }
            }
            r
        };
        let mut out = Vec::new();
        let mut col_err = 0.0f64;
        if i.grid {
            out = vec![0.0; i.xq.len() * i.yq.len()];
            for (c, &xv) in i.xq.iter().enumerate() {
                let col = if m == Method::Spline && xv >= i.x[0] && xv <= i.x[nx - 1] {
                    let cc = g.column(xv);
                    col_err = col_err.max(piece_end_rel(&i.y, &cc.0, &cc.1));
                    Some(cc)
                } else {
                    None
                };
                for (r, &yv) in i.yq.iter().enumerate() {
                    out[r * i.xq.len() + c] = one(xv, yv, col.as_ref());
                }
                ctx.check()?;
            }
        } else {
            for k in 0..i.xq.len() {
                out.push(one(i.xq[k], i.yq[k], None));
                if k % 4096 == 4095 {
                    ctx.check()?;
                }
            }
            if m == Method::Spline {
                // the y-direction spline of every in-range point: the same residual check as the rows
                for k in (0..i.xq.len()).filter(|&k| inside(i.xq[k], i.yq[k])) {
                    let cc = g.column(i.xq[k]);
                    col_err = col_err.max(piece_end_rel(&i.y, &cc.0, &cc.1));
                }
            }
        }
        let tol = 64.0 * U;
        let pts: Vec<(f64, f64)> = if i.grid { i.yq.iter().flat_map(|&b| i.xq.iter().map(move |&a| (a, b))).collect() } else { i.xq.iter().copied().zip(i.yq.iter().copied()).collect() };
        let finite = out.iter().zip(&pts).all(|(r, &(a, b))| r.is_finite() || (i.extrap == Extrap::Nan && !inside(a, b)));
        let checks = json!({
            "all_finite": finite,
            "local_bounds": if matches!(m, Method::Linear | Method::Nearest) { json!(viol == 0) } else { Value::Null },
            "pieces_interpolate": if m == Method::Spline { json!(piece_err.max(col_err) <= tol) } else { Value::Null },
        });
        let mut warnings = Vec::new();
        if n_out > 0 && i.extrap == Extrap::Extrapolate {
            warnings.push(Warning::new("W.ACCURACY.EXTRAPOLATED", format!("{n_out} 个查询点在网格外，按 {} 的边上那一段外推；外推值没有数据支持，误差无界。", m.name())).path("/xq"));
        }
        let shape = if i.grid { vec![i.yq.len(), i.xq.len()] } else { vec![i.xq.len()] };
        let result = json!({
            "vq": {"dtype": "f64", "shape": shape, "data": out.iter().map(|v| num(*v)).collect::<Vec<_>>()},
            "method": m.name(),
            "query": if i.grid { "grid" } else { "points" },
            "extrapolation": i.extrap.name(),
            "out_of_range_count": n_out,
            "layout": "meshgrid",
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": if m == Method::Spline { json!({"piece_end_rel": num(piece_err.max(col_err)), "definition": "x 方向各行样条与 y 方向样条在每段右端点处与数据之差（同 interp1 IP-5）"}) } else { Value::Null },
            "condition": {"nx": nx, "ny": ny},
            "error_estimate": {"kind": "rounding_only", "note": "只含舍入误差；插值曲面相对未知函数的误差取决于数据，算子无法估计"},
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
        Interp2::new().call(&args, &HostCtx::default())
    }
    fn v(d: &[f64]) -> Value {
        json!({"dtype": "f64", "shape": [d.len()], "data": d})
    }
    fn m(r: usize, c: usize, d: &[f64]) -> Value {
        json!({"dtype": "f64", "shape": [r, c], "data": d})
    }
    fn vq(env: &Value) -> Vec<f64> {
        env["result"]["vq"]["data"].as_array().unwrap().iter().map(|t| t.as_f64().unwrap_or(f64::NAN)).collect()
    }
    fn table(f: impl Fn(f64, f64) -> f64, x: &[f64], y: &[f64]) -> Vec<f64> {
        y.iter().flat_map(|&b| x.iter().map(move |&a| (a, b))).map(|(a, b)| f(a, b)).collect()
    }

    #[test]
    fn methods_reproduce_their_polynomials() {
        let x = [0.0, 0.5, 1.0, 1.5, 2.0];
        let y = [-1.0, 0.0, 1.0, 2.0];
        let (qx, qy) = ([0.3, 1.7, 0.5, 2.0], [-0.4, 1.9, 0.25, -1.0]);
        // bilinear data: every method except nearest is exact
        let fl = |a: f64, b: f64| 1.0 + 2.0 * a - b + 0.5 * a * b;
        for meth in ["linear", "cubic", "spline"] {
            let env = call(json!({"x": v(&x), "y": v(&y), "v": m(4, 5, &table(fl, &x, &y)), "xq": v(&qx), "yq": v(&qy), "method": meth}));
            assert_eq!(env["status"], "ok", "{meth}: {}", env["error"]);
            for (k, r) in vq(&env).iter().enumerate() {
                assert!((r - fl(qx[k], qy[k])).abs() < 1e-13, "{meth}[{k}]: {r}");
            }
        }
        // quadratic: cubic (Keys, incl. boundary) and spline are exact; cubic data: spline exact
        let fq = |a: f64, b: f64| a * a - 2.0 * a * b + 3.0 * b * b;
        let fc = |a: f64, b: f64| a * a * a - a * b * b + b * b * b;
        for (meth, f) in [("cubic", &fq as &dyn Fn(f64, f64) -> f64), ("spline", &fc)] {
            let env = call(json!({"x": v(&x), "y": v(&y), "v": m(4, 5, &table(f, &x, &y)), "xq": v(&qx), "yq": v(&qy), "method": meth}));
            for (k, r) in vq(&env).iter().enumerate() {
                assert!((r - f(qx[k], qy[k])).abs() < 1e-12, "{meth}[{k}]: {r} vs {}", f(qx[k], qy[k]));
            }
        }
    }

    #[test]
    fn grid_equals_points_and_errors() {
        let x = [0.0, 1.0, 2.0, 3.0];
        let y = [0.0, 2.0, 3.0];
        let d = table(|a, b| (a * 0.7).sin() + b * b * 0.1, &x, &y);
        let (gx, gy) = ([0.2, 1.4, 2.9], [0.5, 2.5]);
        for meth in ["linear", "nearest", "spline"] {
            let g = call(json!({"x": v(&x), "y": v(&y), "v": m(3, 4, &d), "xq": v(&gx), "yq": v(&gy), "method": meth, "query": "grid"}));
            assert_eq!(g["result"]["vq"]["shape"], json!([2, 3]));
            let px: Vec<f64> = gy.iter().flat_map(|_| gx.iter().copied()).collect();
            let py: Vec<f64> = gy.iter().flat_map(|&b| gx.iter().map(move |_| b)).collect();
            let p = call(json!({"x": v(&x), "y": v(&y), "v": m(3, 4, &d), "xq": v(&px), "yq": v(&py), "method": meth}));
            assert_eq!(vq(&g).iter().map(|t| t.to_bits()).collect::<Vec<_>>(), vq(&p).iter().map(|t| t.to_bits()).collect::<Vec<_>>(), "{meth}");
        }
        let e = call(json!({"x": v(&x), "y": v(&y), "v": m(4, 3, &d), "xq": v(&[1.0]), "yq": v(&[1.0])}));
        assert_eq!(e["error"]["code"], "E.VALIDATION.SHAPE");
        assert_eq!(e["error"]["details"]["transposed"], true);
        let e = call(json!({"x": v(&[0.0, 1.0, 3.0]), "y": v(&y), "v": m(3, 3, &d[..9]), "xq": v(&[1.0]), "yq": v(&[1.0]), "method": "cubic"}));
        assert_eq!(e["error"]["code"], "E.VALIDATION.GRID");
        let e = call(json!({"x": v(&x), "y": v(&y), "v": m(3, 4, &d), "xq": v(&[4.0]), "yq": v(&[1.0])}));
        assert_eq!(e["error"]["code"], "E.DOMAIN.EXTRAPOLATION_REQUIRED");
        let e = call(json!({"x": v(&x), "y": v(&y), "v": m(3, 4, &d), "xq": v(&[1.0, 2.0]), "yq": v(&[1.0])}));
        assert_eq!(e["error"]["code"], "E.VALIDATION.SHAPE");
    }
}
