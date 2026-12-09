//! signal.filter.conv (spec 10.68) and signal.spectral.xcorr (spec 10.69), v0.4.44.
//!
//! Author's decisions (2026-12-09): direct summation (no FFT) with a normative order and the Dot2
//! accumulator, so results are bitwise reproducible and each element carries a rigorous error bound;
//! real inputs only; conv's "same" is MATLAB's (length of u, starting at full index ⌊m/2⌋).
//! xcorr follows MATLAB: R_xy(m) = Σ_n x[n+m]·y[n]; lags −maxlag … maxlag; scale none / biased /
//! unbiased / normalized. The arithmetic is in aeoi_core::kernels::conv (RI-1).
use crate::findpeaks::real_vec;
use aeoi_core::error::{modify_input, OpError, Warning};
use aeoi_core::kernels::conv as kc;
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Conv, "signal.filter.conv");
operator_struct!(Xcorr, "signal.spectral.xcorr");

/// Upper limit on the number of multiply–adds (Σ over output elements of their term counts).
pub const MAX_WORK: f64 = 1e8;
const U: f64 = f64::EPSILON / 2.0;

fn vec_arg(args: &Value, key: &str, host: &HostCtx) -> Result<Vec<f64>, OpError> {
    let path = format!("/{key}");
    let (v, s) = real_vec(&args[key], &path, host, false)?;
    match s.as_slice() {
        [n] if *n >= 1 => Ok(v),
        [1, n] | [n, 1] if *n >= 1 => Err(OpError::new("E.VALIDATION.SHAPE", format!("{key} 的 shape 是 {s:?}；要求一维向量 [n]。"), format!("把 {key} 写成 shape [n]。")).path(&format!("{path}/shape"))
            .remedy(modify_input("flatten", "把 shape 改成一维", "high", false, json!([{"op": "replace", "path": format!("{path}/shape"), "value": [*n]}])))),
        _ => Err(OpError::new("E.VALIDATION.SHAPE", format!("{key} 的 shape 是 {s:?}；要求非空一维向量 [n]。"), "多通道请逐通道调用。").path(&format!("{path}/shape"))),
    }
}

fn f64v(d: &[f64]) -> Value {
    json!({"dtype": "f64", "shape": [d.len()], "data": d.iter().map(|v| num(*v)).collect::<Vec<_>>()})
}

fn too_large(work: f64, hint: &str) -> OpError {
    OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("直接求和需要约 {work:.3e} 次乘加，上限是 {MAX_WORK:.0e}。"), hint.to_string()).path("/")
}

// ------------------------------------------------------------------------------------------------ conv
pub struct InC {
    u: Vec<f64>,
    v: Vec<f64>,
    shape: String,
}

impl Operator for Conv {
    type Input = InC;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(InC, Vec<Warning>), OpError> {
        let u = vec_arg(args, "u", host)?;
        let v = vec_arg(args, "v", host)?;
        let work = u.len() as f64 * v.len() as f64;
        if work > MAX_WORK {
            return Err(too_large(work, "缩短序列，或分段计算（重叠相加）。本算子按作者决定只做直接求和，不提供 FFT 卷积。"));
        }
        let shape = args.get("shape").and_then(|s| s.as_str()).unwrap_or("full").to_string();
        Ok((InC { u, v, shape }, Vec::new()))
    }
    fn execute(&self, i: InC, _ctx: &ExecCtx) -> Result<Output, OpError> {
        let (n, m) = (i.u.len(), i.v.len());
        let full = n + m - 1;
        // CO-3: the slice of the full convolution that each shape returns.
        let (k0, len) = match i.shape.as_str() {
            "same" => (m / 2, n),
            "valid" => (m - 1, if n >= m { n - m + 1 } else { 0 }),
            _ => (0, full),
        };
        let (c, eb) = kc::conv_range(&i.u, &i.v, k0, k0 + len);
        let max_b = eb.iter().cloned().fold(0.0, f64::max);
        let all_finite = c.iter().all(|x| x.is_finite()) && eb.iter().all(|x| x.is_finite());
        let result = json!({
            "c": f64v(&c),
            "shape": i.shape,
            "full_length": full,
            "offset": k0
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"applicable": false},
            "condition": {"applicable": false},
            "error_estimate": {
                "max_abs_error_bound": num(max_b),
                "bound_kind": "rigorous",
                "basis": "每个元素是一次 Dot2 点积（CO-4）：|ĉ − c| ≤ u·|c| + γ_k²·Σ|u_j·v_{k−j}|（Ogita–Rump–Oishi 2005，k 为该元素的项数），在 f64 中向外放大后取各元素的最大值；相对“给定数据的精确卷积”"
            },
            "checks": {"all_finite": all_finite},
            "accuracy_grade": "A",
            "credentials": Value::Null,
            "derived": {"n_u": n, "n_v": m}
        });
        Ok(Output { result, trust, warnings: Vec::new() })
    }
}

// ------------------------------------------------------------------------------------------------ xcorr
pub struct InX {
    x: Vec<f64>,
    y: Vec<f64>,
    auto: bool,
    maxlag: usize,
    scale: String,
    padded: Option<String>,
}

impl Operator for Xcorr {
    type Input = InX;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(InX, Vec<Warning>), OpError> {
        let x = vec_arg(args, "x", host)?;
        let auto = args.get("y").is_none();
        let mut y = if auto { x.clone() } else { vec_arg(args, "y", host)? };
        let mut x = x;
        let scale = args.get("scale").and_then(|s| s.as_str()).unwrap_or("none").to_string();
        let mut padded = None;
        if x.len() != y.len() {
            if scale != "none" {
                return Err(OpError::new("E.VALIDATION.SHAPE", format!("x 有 {} 个点，y 有 {} 个；scale = \"{scale}\" 要求两者等长（与 MATLAB 相同）。", x.len(), y.len()), "截取或补零使两者等长，或用 scale = \"none\"（此时较短的一个自动补零）。")
                    .path("/y/shape")
                    .remedy(modify_input("scale_none", "改用 scale = \"none\"（较短的序列在末尾补零）", "medium", true, json!([{"op": "replace", "path": "/scale", "value": "none"}]))));
            }
            // XC-1: the shorter sequence is zero-padded at the end (MATLAB).
            let n = x.len().max(y.len());
            if x.len() < n {
                padded = Some("x".to_string());
                x.resize(n, 0.0);
            } else {
                padded = Some("y".to_string());
                y.resize(n, 0.0);
            }
        }
        let n = x.len();
        let maxlag = match args.get("maxlag") {
            Some(v) => v.as_u64().unwrap_or(0) as usize,
            None => n - 1,
        };
        let work = n as f64 * (2.0 * maxlag.min(n - 1) as f64 + 1.0);
        if work > MAX_WORK || maxlag > 10_000_000 {
            return Err(too_large(work.max(maxlag as f64), "减小 maxlag（只需要的滞后范围），或缩短序列。"));
        }
        Ok((InX { x, y, auto, maxlag, scale, padded }, Vec::new()))
    }
    fn execute(&self, i: InX, _ctx: &ExecCtx) -> Result<Output, OpError> {
        let n = i.x.len();
        let ml = i.maxlag as i64;
        let mut r = Vec::with_capacity(2 * i.maxlag + 1);
        let mut eb = Vec::with_capacity(2 * i.maxlag + 1);
        let lags: Vec<i64> = (-ml..=ml).collect();
        // XC-4 normalization denominators.
        let denom = if i.scale == "normalized" {
            let (ex, bx) = kc::energy(&i.x);
            let (ey, by) = if i.auto { (ex, bx) } else { kc::energy(&i.y) };
            if !(ex > 0.0) || !(ey > 0.0) {
                let which = if !(ex > 0.0) { "x" } else { "y" };
                return Err(OpError::new("E.DOMAIN.ZERO_ENERGY", format!("{which} 全为零，scale = \"normalized\" 的分母 √(Σx²·Σy²) 为 0，归一化互相关没有定义。"), "检查数据；或改用 scale = \"none\" / \"biased\"。")
                    .path(&format!("/{which}"))
                    .remedy(modify_input("scale_none", "改用 scale = \"none\"", "medium", true, json!([{"op": "replace", "path": "/scale", "value": "none"}]))));
            }
            // d = sqrt(ex·ey), in this order (XC-4); relative error of the energies from their bounds.
            let rel = bx / ex + by / ey;
            Some(((ex * ey).sqrt(), rel))
        } else {
            None
        };
        for &m in &lags {
            let (raw, abs, k) = kc::xcorr_lag(&i.x, &i.y, m);
            let b_raw = kc::dot2_bound(raw, abs, k);
            let (v, b) = match i.scale.as_str() {
                "biased" => {
                    let s = n as f64;
                    let v = raw / s;
                    (v, (b_raw / s + U * v.abs()) * (1.0 + 2.0 * U))
                }
                "unbiased" => {
                    if (m.unsigned_abs() as usize) >= n {
                        (0.0, 0.0)
                    } else {
                        let s = (n - m.unsigned_abs() as usize) as f64;
                        let v = raw / s;
                        (v, (b_raw / s + U * v.abs()) * (1.0 + 2.0 * U))
                    }
                }
                "normalized" => {
                    let (d, rel) = denom.unwrap();
                    let v = raw / d;
                    // d carries relative error ≤ rel/2 + 1.5u (product, sqrt); the division adds u.
                    let rd = 0.5 * rel + 1.5 * U;
                    (v, ((b_raw / d) * (1.0 + 2.0 * U) + v.abs() * (rd / (1.0 - rd) + U)) * (1.0 + 2.0 * U))
                }
                _ => (raw, b_raw),
            };
            r.push(v);
            eb.push(b);
        }
        let max_b = eb.iter().cloned().fold(0.0, f64::max);
        let all_finite = r.iter().all(|x| x.is_finite());
        let mut checks = json!({"all_finite": all_finite, "normalized_bounded": Value::Null});
        if i.scale == "normalized" {
            // Cauchy–Schwarz: |r(m)| ≤ 1 up to the error bound.
            let ok = r.iter().zip(&eb).all(|(v, b)| v.abs() <= 1.0 + b);
            checks["normalized_bounded"] = json!(ok);
        }
        let result = json!({
            "r": f64v(&r),
            "lags": lags,
            "maxlag": i.maxlag,
            "scale": i.scale,
            "autocorrelation": i.auto,
            "length": n,
            "zero_padded": i.padded
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"applicable": false},
            "condition": {"applicable": false},
            "error_estimate": {
                "max_abs_error_bound": num(max_b),
                "bound_kind": "rigorous",
                "basis": "每个滞后是一次 Dot2 点积（XC-3）：|R̂ − R| ≤ u·|R| + γ_k²·Σ|项|，再计入缩放的舍入（XC-4）；向外放大后取最大值；相对“给定数据的精确互相关”"
            },
            "checks": checks,
            "accuracy_grade": "A",
            "credentials": Value::Null,
            "derived": {"n_lags": lags.len()}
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
    fn conv_shapes() {
        let u = v(&[1.0, 2.0, 3.0, 4.0]);
        let w = v(&[1.0, 1.0, 1.0]);
        let e = Conv::new().call(&json!({"u": u, "v": w}), &HostCtx::default());
        assert_eq!(e["result"]["c"]["data"], json!([1.0, 3.0, 6.0, 9.0, 7.0, 4.0]), "{e}");
        let e = Conv::new().call(&json!({"u": u, "v": w, "shape": "same"}), &HostCtx::default());
        assert_eq!(e["result"]["c"]["data"], json!([3.0, 6.0, 9.0, 7.0]));
        let e = Conv::new().call(&json!({"u": u, "v": w, "shape": "valid"}), &HostCtx::default());
        assert_eq!(e["result"]["c"]["data"], json!([6.0, 9.0]));
        let e = Conv::new().call(&json!({"u": v(&[1.0]), "v": w, "shape": "valid"}), &HostCtx::default());
        assert_eq!(e["result"]["c"]["shape"], json!([0]));
    }
    #[test]
    fn xcorr_scales() {
        let x = v(&[1.0, 2.0, 3.0]);
        let e = Xcorr::new().call(&json!({"x": x}), &HostCtx::default());
        assert_eq!(e["result"]["r"]["data"], json!([3.0, 8.0, 14.0, 8.0, 3.0]), "{e}");
        assert_eq!(e["result"]["lags"], json!([-2, -1, 0, 1, 2]));
        let e = Xcorr::new().call(&json!({"x": x, "scale": "normalized"}), &HostCtx::default());
        assert_eq!(e["result"]["r"]["data"][2], 1.0);
        let e = Xcorr::new().call(&json!({"x": x, "y": v(&[1.0, 0.0]), "maxlag": 1}), &HostCtx::default());
        assert_eq!(e["result"]["zero_padded"], "y");
        // R_xy(m) = Σ x[n+m] y[n] with y = [1, 0, 0]: R(−1) = 0, R(0) = 1, R(1) = 2
        assert_eq!(e["result"]["r"]["data"], json!([0.0, 1.0, 2.0]));
        let e = Xcorr::new().call(&json!({"x": v(&[0.0, 0.0]), "scale": "normalized"}), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.DOMAIN.ZERO_ENERGY");
    }
}
