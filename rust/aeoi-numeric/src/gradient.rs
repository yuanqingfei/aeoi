//! calculus.diff.gradient (spec 10.66), v0.4.43.
//!
//! Numerical gradient of sampled data (MATLAB gradient). Author's decisions (2026-12-02): the formulas are
//! MATLAB's — one-sided first differences at the two ends, central differences (f[i+1] − f[i−1]) /
//! (x[i+1] − x[i−1]) inside (second order only on a uniform grid); the spacing must be given explicitly
//! (x or dx, and for a matrix also y or dy), as for trapz; 1-D vectors and 2-D matrices.
//! The f64 operation order is fixed by GR-3 so that two implementations agree bit for bit.
use crate::interp1::vec1;
use aeoi_core::error::{ask_user, OpError, Warning};
use aeoi_core::kernels::diff::{diff_line, Spacing};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Gradient, "calculus.diff.gradient");

const MAX_ELEMS: usize = 10_000_000;
const U: f64 = f64::EPSILON / 2.0;

pub struct InG {
    f: Vec<f64>,
    /// None = vector [n]; Some((m, n)) = matrix [m, n].
    matrix: Option<(usize, usize)>,
    sx: Spacing,
    sy: Option<Spacing>,
}

fn spacing(args: &Value, coord: &str, step: &str, len: usize, host: &HostCtx) -> Result<Spacing, OpError> {
    let has_c = args.get(coord).is_some();
    let has_s = args.get(step).is_some();
    if has_c == has_s {
        let (msg, fields) = if has_c {
            (format!("同时给出了 {coord} 和 {step}；只给一种。"), json!([coord, step]))
        } else {
            (format!("没有给出这个方向的采样位置：要 {coord}（每个点的坐标）或 {step}（等间距步长）。MATLAB 的 gradient(F) 缺省步长为 1，常被误用。"), json!([coord, step]))
        };
        return Err(OpError::new("E.VALIDATION.OPTION_CONFLICT", msg, format!("给出 {coord}，或给出带单位意义的 {step}。"))
            .path("/")
            .detail("conflicting_fields", fields)
            .remedy(ask_user("spacing", &format!("这个方向上数据点之间的间距是多少（单位）？或者给出每个点的坐标（{coord}）。"))));
    }
    if has_s {
        let h = args[step].as_f64().unwrap_or(f64::NAN);
        if !h.is_finite() || h == 0.0 {
            return Err(OpError::new("E.VALIDATION.RANGE", format!("{step} = {h}：步长必须是非零有限数。"), "给出实际的采样间隔。").path(&format!("/{step}")));
        }
        return Ok(Spacing::Step(h));
    }
    let (x, xs) = vec1(&args[coord], &format!("/{coord}"), host)?;
    if xs.len() != 1 || x.len() != len {
        return Err(OpError::new("E.VALIDATION.SHAPE", format!("{coord} 有 {} 个点，数据在这个方向上有 {len} 个。", x.len()), format!("{coord} 是长度 {len} 的向量。")).path(&format!("/{coord}/shape")));
    }
    if len >= 2 {
        let inc = x[1] > x[0];
        if let Some(k) = (0..len - 1).find(|&k| if inc { x[k + 1] <= x[k] } else { x[k + 1] >= x[k] }) {
            return Err(OpError::new("E.VALIDATION.GRID", format!("{coord} 不是严格单调：{coord}[{k}] = {}，{coord}[{}] = {}。", x[k], k + 1, x[k + 1]), "坐标必须严格递增或严格递减（重复的坐标会让差商分母为 0）。").path(&format!("/{coord}/data/{}", k + 1)));
        }
    }
    Ok(Spacing::Coords(x))
}

fn echo(s: &Spacing, coord: &str, step: &str) -> Value {
    match s {
        Spacing::Coords(_) => json!(coord),
        Spacing::Step(h) => json!({ step: num(*h) }),
    }
}

fn mat(m: usize, n: usize, d: &[f64]) -> Value {
    json!({"dtype": "f64", "shape": [m, n], "data": d.iter().map(|v| num(*v)).collect::<Vec<_>>()})
}

impl Operator for Gradient {
    type Input = InG;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(InG, Vec<Warning>), OpError> {
        let (f, fs) = vec1(&args["f"], "/f", host)?;
        if f.len() > MAX_ELEMS {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("f 有 {} 个元素，上限是 {MAX_ELEMS}。", f.len()), "缩短数据或分块计算。").path("/f"));
        }
        match fs.as_slice() {
            [n] if *n >= 1 => {
                for k in ["y", "dy"] {
                    if args.get(k).is_some() {
                        return Err(OpError::new("E.VALIDATION.OPTION_CONFLICT", format!("f 是向量，没有第二个方向，不能给 {k}。"), format!("删去 {k}；矩阵数据才需要 y / dy。")).path(&format!("/{k}")).detail("conflicting_fields", json!(["f", k])).remedy(aeoi_core::error::modify_input("drop_second_direction", &format!("删除 {k}"), "high", false, json!([{"op": "remove", "path": format!("/{k}")}]))));
                    }
                }
                let sx = spacing(args, "x", "dx", *n, host)?;
                Ok((InG { f, matrix: None, sx, sy: None }, Vec::new()))
            }
            [m, n] if *m >= 1 && *n >= 1 => {
                if f.len() != m * n {
                    return Err(OpError::new("E.VALIDATION.SHAPE", "f 的 data 长度与 shape 不一致。", "检查 shape 与 data。").path("/f"));
                }
                // x runs along the columns (second index, MATLAB FX); y along the rows (first index, FY).
                let sx = spacing(args, "x", "dx", *n, host)?;
                let sy = spacing(args, "y", "dy", *m, host)?;
                Ok((InG { f, matrix: Some((*m, *n)), sx, sy: Some(sy) }, Vec::new()))
            }
            _ => Err(OpError::new("E.VALIDATION.SHAPE", format!("f 的 shape 是 {fs:?}；要求 [n] 或 [m, n]，且非空。"), "三维及以上的数组本版本不支持；逐层调用。").path("/f/shape")),
        }
    }
    fn execute(&self, i: InG, _ctx: &ExecCtx) -> Result<Output, OpError> {
        let (result, all_finite, max_abs) = match i.matrix {
            None => {
                let g = diff_line(&i.f, &i.sx);
                let fin = g.iter().all(|v| v.is_finite());
                let ma = g.iter().fold(0.0f64, |a, v| a.max(v.abs()));
                let gv = json!({"dtype": "f64", "shape": [g.len()], "data": g.iter().map(|v| num(*v)).collect::<Vec<_>>()});
                (json!({"g": gv, "gx": Value::Null, "gy": Value::Null, "spacing": {"x": echo(&i.sx, "x", "dx")}, "formula": "matlab_central"}), fin, ma)
            }
            Some((m, n)) => {
                let mut gx = vec![0.0; m * n];
                for r in 0..m {
                    let line = diff_line(&i.f[r * n..(r + 1) * n], &i.sx);
                    gx[r * n..(r + 1) * n].copy_from_slice(&line);
                }
                let mut gy = vec![0.0; m * n];
                let sy = i.sy.as_ref().unwrap();
                let mut col = vec![0.0; m];
                for c in 0..n {
                    for r in 0..m {
                        col[r] = i.f[r * n + c];
                    }
                    let line = diff_line(&col, sy);
                    for r in 0..m {
                        gy[r * n + c] = line[r];
                    }
                }
                let fin = gx.iter().chain(gy.iter()).all(|v| v.is_finite());
                let ma = gx.iter().chain(gy.iter()).fold(0.0f64, |a, v| a.max(v.abs()));
                (json!({"g": Value::Null, "gx": mat(m, n, &gx), "gy": mat(m, n, &gy), "spacing": {"x": echo(&i.sx, "x", "dx"), "y": echo(sy, "y", "dy")}, "formula": "matlab_central"}), fin, ma)
            }
        };
        let uniform = matches!(i.sx, Spacing::Step(_)) && i.sy.as_ref().map_or(true, |s| matches!(s, Spacing::Step(_)));
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"applicable": false},
            "condition": {"applicable": false},
            "error_estimate": {
                "rounding_rel": num(3.0 * U),
                "basis": "相对“给定数据的差商”的舍入误差（GR-4）：每个元素至多三次舍入，|ĝ − g| ≤ 3u·|g|（上溢为 Inf 时不成立，见 all_finite）。差商与数据背后真实导数之差（截断误差）取决于采样，算子无法估计",
                "truncation_order": if uniform { json!(2) } else { json!(1) },
                "truncation_note": if uniform { "等间距：内部点二阶、两端一阶" } else { "非等距坐标：内部中心差分只有一阶精度（与 MATLAB 相同），两端一阶" }
            },
            "checks": {"all_finite": all_finite},
            "accuracy_grade": "A",
            "credentials": Value::Null,
            "derived": {"max_abs_derivative": num(max_abs)}
        });
        Ok(Output { result, trust, warnings: Vec::new() })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;
    fn v(d: &[f64]) -> Value {
        json!({"dtype": "f64", "shape": [d.len()], "data": d})
    }
    #[test]
    fn vector_uniform_and_coords() {
        let e = Gradient::new().call(&json!({"f": v(&[1.0, 4.0, 9.0, 16.0]), "dx": 1.0}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        assert_eq!(e["result"]["g"]["data"], json!([3.0, 4.0, 6.0, 7.0]));
        let e = Gradient::new().call(&json!({"f": v(&[0.0, 1.0, 4.0]), "x": v(&[0.0, 1.0, 2.0])}), &HostCtx::default());
        assert_eq!(e["result"]["g"]["data"], json!([1.0, 2.0, 3.0]));
        let e = Gradient::new().call(&json!({"f": v(&[5.0]), "dx": 0.1}), &HostCtx::default());
        assert_eq!(e["result"]["g"]["data"], json!([0.0]));
    }
    #[test]
    fn matrix_directions() {
        // f = x + 10 y on a 2×3 grid: gx = 1, gy = 10 everywhere.
        let f = json!({"dtype": "f64", "shape": [2, 3], "data": [0.0, 1.0, 2.0, 10.0, 11.0, 12.0]});
        let e = Gradient::new().call(&json!({"f": f, "dx": 1.0, "dy": 1.0}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        assert_eq!(e["result"]["gx"]["data"], json!([1.0, 1.0, 1.0, 1.0, 1.0, 1.0]));
        assert_eq!(e["result"]["gy"]["data"], json!([10.0, 10.0, 10.0, 10.0, 10.0, 10.0]));
    }
    #[test]
    fn errors() {
        let e = Gradient::new().call(&json!({"f": v(&[1.0, 2.0])}), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.VALIDATION.OPTION_CONFLICT", "{e}");
        let e = Gradient::new().call(&json!({"f": v(&[1.0, 2.0, 3.0]), "x": v(&[0.0, 1.0, 1.0])}), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.VALIDATION.GRID", "{e}");
        let e = Gradient::new().call(&json!({"f": json!({"dtype": "f64", "shape": [2, 2], "data": [1.0, 2.0, 3.0, 4.0]}), "dx": 1.0}), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.VALIDATION.OPTION_CONFLICT", "{e}");
    }
}
