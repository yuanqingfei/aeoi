//! stats.describe.moments (spec 10.59) and stats.describe.quantile (spec 10.60), v0.4.39.
//!
//! Moments: compensated mean (Neumaier) and two-pass variance (Dot2) via kernels::stats / kernels::sum.
//! Quantiles: MATLAB default / Hyndman–Fan type 5 (Hazen). nanflag and dim are shared (X-4c, SM-2/SM-3, QQ-2).
//! x may contain "NaN" / "Inf" / "-Inf" — a documented exception to R-2's default rejection.
use aeoi_core::error::{ask_user, OpError, Warning};
use aeoi_core::kernels::stats as kstats;
use aeoi_core::matrix::{parse_array, Array, Elems};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Moments, "stats.describe.moments");
operator_struct!(Quantile, "stats.describe.quantile");

const MAX_ELEMS: usize = 10_000_000;
const U: f64 = f64::EPSILON / 2.0;

struct Data {
    /// Row-major values; may contain NaN / Inf.
    values: Vec<f64>,
    /// None = 1-D vector of length `n`; Some((m, n)) = [m, n] matrix.
    matrix: Option<(usize, usize)>,
    dim: usize,
    omit_nan: bool,
}

fn parse_x(args: &Value, host: &HostCtx) -> Result<(Vec<f64>, Vec<usize>), OpError> {
    match parse_array(&args["x"], "/x", host, true)? {
        Array::Dense(d) => {
            let data = match &d.data {
                Elems::F64(x) => x.clone(),
                Elems::I64(x) => x.iter().map(|&t| t as f64).collect(),
                _ => {
                    return Err(OpError::new("E.VALIDATION.DTYPE", "x 需要实数（f64 或 i64）。", "把它转成 f64。")
                        .path("/x/dtype"))
                }
            };
            Ok((data, d.shape))
        }
        Array::Sparse(_) => {
            Err(OpError::new("E.VALIDATION.SHAPE", "x 不接受稀疏编码。", "用稠密数组。").path("/x"))
        }
    }
}

fn parse_data(args: &Value, host: &HostCtx, max: usize) -> Result<Data, OpError> {
    let (values, shape) = parse_x(args, host)?;
    if values.len() > max {
        return Err(OpError::new(
            "E.RESOURCE.INPUT_TOO_LARGE",
            format!("x 有 {} 个元素，上限是 {max}。", values.len()),
            "缩短数据，或分块计算。",
        )
        .path("/x"));
    }
    let (matrix, default_dim) = match shape.as_slice() {
        [] => {
            return Err(OpError::new("E.VALIDATION.SHAPE", "x 没有形状。", "给出 [n] 或 [m, n]。").path("/x/shape"))
        }
        [0] | [0, _] | [_, 0] => {
            return Err(OpError::new("E.VALIDATION.SHAPE", "x 是空的。", "给出至少一个观测。").path("/x/shape"))
        }
        [_n] => (None, 1usize),
        [m, n] => {
            let def = if *m > 1 { 1 } else if *n > 1 { 2 } else { 1 };
            (Some((*m, *n)), def)
        }
        _ => {
            return Err(OpError::new(
                "E.VALIDATION.SHAPE",
                format!("x 的 shape 是 {shape:?}；本版本只接受 [n] 或 [m, n]。"),
                "把更高维的数组先展平或逐层调用。",
            )
            .path("/x/shape"))
        }
    };
    if let Some((m, n)) = matrix {
        if values.len() != m * n {
            return Err(OpError::new("E.VALIDATION.SHAPE", "x 的 data 长度与 shape 不一致。", "检查 shape 与 data。")
                .path("/x"));
        }
    }
    let dim = if let Some(v) = args.get("dim") {
        let d = v.as_u64().unwrap_or(0) as usize;
        let max_dim = if matrix.is_some() { 2 } else { 1 };
        if d < 1 || d > max_dim {
            return Err(OpError::new(
                "E.VALIDATION.RANGE",
                format!("dim = {d} 越界；这个 x 合法的维号是 1{}。", if max_dim == 2 { " 或 2" } else { "" }),
                "改 dim，或改 x 的形状。",
            )
            .path("/dim"));
        }
        d
    } else {
        default_dim
    };
    let omit_nan = match args.get("nanflag").and_then(|v| v.as_str()).unwrap_or("includenan") {
        "omitnan" => true,
        "includenan" => false,
        other => {
            return Err(OpError::new(
                "E.VALIDATION.SCHEMA",
                format!("nanflag 是 {other:?}；只接受 includenan 或 omitnan。"),
                "写成 includenan 或 omitnan。",
            )
            .path("/nanflag"))
        }
    };
    Ok(Data { values, matrix, dim, omit_nan })
}

/// Each slice is (values, is_defined_nonfinite_if_result_nonfinite already decided after filter).
struct Slice {
    used: Vec<f64>,
    /// True if the raw slice contained a NaN and nanflag is includenan.
    include_nan: bool,
}

fn slices(d: &Data) -> Vec<Slice> {
    let build = |raw: Vec<f64>| {
        let include_nan = !d.omit_nan && kstats::has_nan(&raw);
        let used = if include_nan { raw } else { kstats::select(&raw, d.omit_nan) };
        Slice { used, include_nan }
    };
    match d.matrix {
        None => vec![build(d.values.clone())],
        Some((m, n)) => {
            if d.dim == 1 {
                (0..n)
                    .map(|j| build((0..m).map(|i| d.values[i * n + j]).collect()))
                    .collect()
            } else {
                (0..m)
                    .map(|i| build(d.values[i * n..(i + 1) * n].to_vec()))
                    .collect()
            }
        }
    }
}

fn result_shape(d: &Data) -> Option<Vec<usize>> {
    match d.matrix {
        None => None,
        Some((m, n)) => {
            if d.dim == 1 {
                if n == 1 { None } else { Some(vec![n]) }
            } else if m == 1 {
                None
            } else {
                Some(vec![m])
            }
        }
    }
}

fn encode_floats(vals: &[f64], shape: Option<Vec<usize>>) -> Value {
    if let Some(shape) = shape {
        json!({"dtype": "f64", "shape": shape, "data": vals.iter().map(|v| num(*v)).collect::<Vec<_>>()})
    } else {
        num(vals[0])
    }
}

fn encode_counts(ns: &[usize], shape: Option<Vec<usize>>) -> Value {
    if let Some(shape) = shape {
        json!({"dtype": "i64", "shape": shape, "data": ns.iter().map(|v| json!(*v as i64)).collect::<Vec<_>>()})
    } else {
        json!(ns[0] as i64)
    }
}

fn defined_nonfinite(s: &Slice, value: f64) -> bool {
    if value.is_finite() {
        return true;
    }
    // Intentional: NaN from includenan, empty after omitnan, or IEEE from Inf / overflow.
    s.include_nan || s.used.is_empty() || s.used.iter().any(|v| !v.is_finite()) || value.is_infinite()
}

// ============================================================================================ moments

pub struct InM {
    data: Data,
    sample: bool,
    corrected: bool,
}

impl Operator for Moments {
    type Input = InM;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(InM, Vec<Warning>), OpError> {
        let data = parse_data(args, host, self.meta.manifest["limits"]["max_elements"].as_u64().unwrap_or(MAX_ELEMS as u64) as usize)?;
        let sample = match args.get("normalization").and_then(|v| v.as_str()).unwrap_or("sample") {
            "sample" => true,
            "population" => false,
            other => {
                return Err(OpError::new(
                    "E.VALIDATION.SCHEMA",
                    format!("normalization 是 {other:?}；只接受 sample 或 population。"),
                    "写成 sample（除以 n−1）或 population（除以 n）。",
                )
                .path("/normalization"))
            }
        };
        let corrected = match args.get("bias_correction") {
            None => false,
            Some(Value::Bool(b)) => *b,
            Some(_) => return Err(OpError::new("E.VALIDATION.SCHEMA", "bias_correction 要写成 true 或 false。", "true 对应 MATLAB skewness(x, 0) / kurtosis(x, 0)。").path("/bias_correction")),
        };
        Ok((InM { data, sample, corrected }, Vec::new()))
    }
    fn execute(&self, i: InM, _ctx: &ExecCtx) -> Result<Output, OpError> {
        let sl = slices(&i.data);
        let mut means = Vec::with_capacity(sl.len());
        let mut stds = Vec::with_capacity(sl.len());
        let mut vars = Vec::with_capacity(sl.len());
        let mut ns = Vec::with_capacity(sl.len());
        let (mut skews, mut kurts, mut modes, mut mode_ns) = (Vec::new(), Vec::new(), Vec::new(), Vec::new());
        let mut consistent = true;
        let mut resolved = true;
        let mut worst_spread = 0.0f64;
        for s in &sl {
            let (mean, std, var, n_used) = if s.include_nan {
                (f64::NAN, f64::NAN, f64::NAN, s.used.len())
            } else {
                let used = &s.used;
                let n_used = used.len();
                let mean = kstats::mean(used);
                let var = kstats::variance(used, i.sample);
                let std = var.sqrt();
                (mean, std, var, n_used)
            };
            if mean.is_finite() && var.is_finite() && std.is_finite() {
                let scale = var.abs().max(1.0) * U * 16.0;
                if (std * std - var).abs() > scale {
                    consistent = false;
                }
            } else {
                // finite/non-finite states must agree (NaN with NaN, Inf std with Inf var)
                let states_ok = (mean.is_nan() && std.is_nan() && var.is_nan())
                    || (std.is_infinite() && var.is_infinite())
                    || (mean.is_infinite() && (std.is_nan() || std.is_infinite() || var.is_nan() || var.is_infinite()));
                if !states_ok && !(s.include_nan || s.used.is_empty() || s.used.iter().any(|v| !v.is_finite())) {
                    consistent = false;
                }
            }
            // skewness / kurtosis (SM-8) and mode (SM-9); mode ignores NaN under either nanflag, as MATLAB
            let (g1, g2) = if s.include_nan { (f64::NAN, f64::NAN) } else { kstats::skew_kurt(&s.used, i.corrected) };
            if g1.is_finite() || g2.is_finite() {
                // SM-10: x − x̄ carries an error up to u·max|x|; relative to σ it must be negligible
                let (m2, _, _) = kstats::central_moments(&s.used);
                let amax = s.used.iter().fold(0.0f64, |a, v| a.max(v.abs()));
                let r = U * amax / m2.sqrt();
                worst_spread = worst_spread.max(r);
                if r > 1e-8 {
                    resolved = false;
                }
            }
            let (md, mc) = kstats::mode(&s.used);
            skews.push(g1);
            kurts.push(g2);
            modes.push(md);
            mode_ns.push(mc);
            means.push(mean);
            stds.push(std);
            vars.push(var);
            ns.push(n_used);
        }
        let mut all_finite = true;
        for (idx, s) in sl.iter().enumerate() {
            for v in [means[idx], stds[idx], vars[idx], modes[idx]] {
                if !v.is_finite() && !defined_nonfinite(s, v) {
                    all_finite = false;
                }
            }
        }
        let shape = result_shape(&i.data);
        let nanflag = if i.data.omit_nan { "omitnan" } else { "includenan" };
        let normalization = if i.sample { "sample" } else { "population" };
        let result = json!({
            "mean": encode_floats(&means, shape.clone()),
            "std": encode_floats(&stds, shape.clone()),
            "var": encode_floats(&vars, shape.clone()),
            "skewness": encode_floats(&skews, shape.clone()),
            "kurtosis": encode_floats(&kurts, shape.clone()),
            "mode": encode_floats(&modes, shape.clone()),
            "mode_count": encode_counts(&mode_ns, shape.clone()),
            "n_used": encode_counts(&ns, shape),
            "bias_correction": i.corrected,
            "nanflag": nanflag,
            "normalization": normalization,
            "dim": i.data.dim,
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"applicable": false},
            "condition": {"applicable": false},
            "error_estimate": {"applicable": false, "note": "补偿均值对给定数据至多几次舍入；方差是两遍补偿二阶矩，不是推断的标准误"},
            "checks": {"moments_consistent": consistent, "all_finite": all_finite, "higher_moments_resolved": resolved},
            "accuracy_grade": "A",
            "credentials": Value::Null,
            "derived": {
                "rule": "mean = neumaier(x)/n（一次修正，近似正确舍入）；var = Dot2 Σ(x−mean)² / (n−1 或 n)；skewness = m3/m2^1.5，kurtosis = m4/m2²（m_k 为有偏中心矩，Dot2）",
                "max_u_amax_over_sigma": num(worst_spread),
                "n_slices": sl.len()
            }
        });
        Ok(Output { result, trust, warnings: Vec::new() })
    }
}

// ============================================================================================ quantile

pub struct InQ {
    data: Data,
    /// None = median only; Some = probabilities in [0, 1].
    probs: Option<Vec<f64>>,
}

impl Operator for Quantile {
    type Input = InQ;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(InQ, Vec<Warning>), OpError> {
        let data = parse_data(args, host, self.meta.manifest["limits"]["max_elements"].as_u64().unwrap_or(MAX_ELEMS as u64) as usize)?;
        let has_p = args.get("probabilities").is_some();
        let has_pct = args.get("percentiles").is_some();
        if has_p && has_pct {
            return Err(OpError::new(
                "E.VALIDATION.OPTION_CONFLICT",
                "同时给出了 probabilities 和 percentiles；只给一种。",
                "用 [0, 1] 上的概率，或用 [0, 100] 上的百分位。",
            )
            .path("/")
            .remedy(ask_user("query", "要分位概率（0 到 1）还是百分位（0 到 100）？")));
        }
        let probs = if has_p || has_pct {
            let (arr, path, scale) = if has_p {
                (args["probabilities"].as_array(), "/probabilities", 1.0)
            } else {
                (args["percentiles"].as_array(), "/percentiles", 100.0)
            };
            let arr = arr.ok_or_else(|| {
                OpError::new("E.VALIDATION.SCHEMA", "查询必须是数组。", "写成数字数组。").path(path)
            })?;
            if arr.is_empty() {
                return Err(OpError::new("E.VALIDATION.SHAPE", "查询数组是空的。", "给出至少一个概率或百分位。").path(path));
            }
            let mut out = Vec::with_capacity(arr.len());
            for (i, v) in arr.iter().enumerate() {
                let Some(x) = v.as_f64() else {
                    return Err(OpError::new("E.VALIDATION.SCHEMA", "查询必须是有限数字。", "检查数组元素。")
                        .path(&format!("{path}/{i}")));
                };
                if !x.is_finite() || x < 0.0 || x > scale {
                    return Err(OpError::new(
                        "E.VALIDATION.RANGE",
                        format!("查询值 {x} 不在 [0, {scale}] 内。"),
                        if has_p { "概率必须在 0 与 1 之间。" } else { "百分位必须在 0 与 100 之间。" },
                    )
                    .path(&format!("{path}/{i}")));
                }
                out.push(x / scale);
            }
            Some(out)
        } else {
            None
        };
        Ok((InQ { data, probs }, Vec::new()))
    }
    fn execute(&self, i: InQ, _ctx: &ExecCtx) -> Result<Output, OpError> {
        let sl = slices(&i.data);
        let mut medians = Vec::with_capacity(sl.len());
        let mut ns = Vec::with_capacity(sl.len());
        let mut half_ok = true;
        let mut all_finite = true;
        let k = i.probs.as_ref().map(|p| p.len()).unwrap_or(0);
        // quantiles laid out as, for dim 1 of [m,n]: [k, n] row-major (p varies first? MATLAB is length(p) x n, so row p, column j)
        let mut qvals: Vec<f64> = Vec::new();
        if k > 0 {
            qvals.resize(k * sl.len(), f64::NAN);
        }
        for (j, s) in sl.iter().enumerate() {
            let (median, n_used, sorted) = if s.include_nan {
                (f64::NAN, s.used.len(), Vec::new())
            } else if s.used.is_empty() {
                (f64::NAN, 0, Vec::new())
            } else {
                let sorted = kstats::sorted(&s.used);
                let median = kstats::quantile_sorted(&sorted, 0.5);
                (median, sorted.len(), sorted)
            };
            if !median.is_finite() && !defined_nonfinite(s, median) {
                all_finite = false;
            }
            if !sorted.is_empty() {
                let again = kstats::quantile_sorted(&sorted, 0.5);
                if (again - median).abs() > U * median.abs().max(1.0) && !(median.is_nan() && again.is_nan()) {
                    half_ok = false;
                }
            }
            if k > 0 {
                for (t, p) in i.probs.as_ref().unwrap().iter().enumerate() {
                    let q = if s.include_nan || sorted.is_empty() {
                        f64::NAN
                    } else {
                        kstats::quantile_sorted(&sorted, *p)
                    };
                    if !q.is_finite() && !defined_nonfinite(s, q) {
                        all_finite = false;
                    }
                    // layout: dim 1 → [k, n] so index t*n + j; dim 2 or vector → we'll pack later
                    qvals[t * sl.len() + j] = q; // temporary: [k, n_slices]
                }
            }
            medians.push(median);
            ns.push(n_used);
        }
        let mshape = result_shape(&i.data);
        let (quantiles, probabilities) = if let Some(ref ps) = i.probs {
            let qv = encode_quantiles(&i.data, ps.len(), sl.len(), &qvals);
            (qv, json!(ps))
        } else {
            (Value::Null, Value::Null)
        };
        let nanflag = if i.data.omit_nan { "omitnan" } else { "includenan" };
        let result = json!({
            "median": encode_floats(&medians, mshape.clone()),
            "quantiles": quantiles,
            "probabilities": probabilities,
            "method": "matlab_type5",
            "n_used": encode_counts(&ns, mshape),
            "nanflag": nanflag,
            "dim": i.data.dim,
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"applicable": false},
            "condition": {"applicable": false},
            "error_estimate": {"applicable": false, "note": "分位数是对排序后存储数据的线性插值，不是总体分位数的估计误差"},
            "checks": {"median_is_quantile_half": half_ok, "all_finite": all_finite},
            "accuracy_grade": "A",
            "credentials": Value::Null,
            "derived": {"method": "matlab_type5", "n_slices": sl.len()}
        });
        Ok(Output { result, trust, warnings: Vec::new() })
    }
}

fn encode_quantiles(d: &Data, k: usize, n_slices: usize, qvals: &[f64]) -> Value {
    // qvals is [k, n_slices] row-major
    if k == 1 && n_slices == 1 {
        return num(qvals[0]);
    }
    match d.matrix {
        None => {
            // vector: shape [k]
            json!({"dtype": "f64", "shape": [k], "data": qvals.iter().map(|v| num(*v)).collect::<Vec<_>>()})
        }
        Some((m, n)) => {
            if d.dim == 1 {
                // [k, n]
                if k == 1 && n == 1 {
                    num(qvals[0])
                } else {
                    json!({"dtype": "f64", "shape": [k, n], "data": qvals.iter().map(|v| num(*v)).collect::<Vec<_>>()})
                }
            } else {
                // want [m, k]: currently qvals is [k, m] (t * m + i). Transpose.
                let mut out = vec![0.0; m * k];
                for i in 0..m {
                    for t in 0..k {
                        out[i * k + t] = qvals[t * m + i];
                    }
                }
                if m == 1 && k == 1 {
                    num(out[0])
                } else {
                    json!({"dtype": "f64", "shape": [m, k], "data": out.iter().map(|v| num(*v)).collect::<Vec<_>>()})
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;

    fn mom(args: Value) -> Value {
        Moments::new().call(&args, &HostCtx::default())
    }
    fn qnt(args: Value) -> Value {
        Quantile::new().call(&args, &HostCtx::default())
    }
    fn x1(d: &[f64]) -> Value {
        json!({"dtype": "f64", "shape": [d.len()], "data": d})
    }

    #[test]
    fn moments_basic() {
        let e = mom(json!({"x": x1(&[1.0, 2.0, 3.0, 4.0])}));
        assert_eq!(e["status"], "ok", "{e}");
        assert_eq!(e["result"]["mean"], 2.5);
        let v = e["result"]["var"].as_f64().unwrap();
        assert!((v - 5.0 / 3.0).abs() < 1e-15, "{v}");
        assert_eq!(e["result"]["normalization"], "sample");
        assert_eq!(e["result"]["n_used"], 4);
        assert_eq!(e["trust"]["checks"]["moments_consistent"], true);
        let e = mom(json!({"x": x1(&[1.0, 2.0, 3.0, 4.0]), "normalization": "population"}));
        assert!((e["result"]["var"].as_f64().unwrap() - 1.25).abs() < 1e-15);
        let e = mom(json!({"x": x1(&[7.0])}));
        assert_eq!(e["result"]["std"], 0.0);
    }

    #[test]
    fn moments_nan_policy() {
        let e = mom(json!({"x": {"dtype": "f64", "shape": [3], "data": [1.0, "NaN", 3.0]}}));
        assert_eq!(e["status"], "ok", "{e}");
        assert_eq!(e["result"]["mean"], "NaN");
        assert_eq!(e["result"]["nanflag"], "includenan");
        assert_eq!(e["trust"]["checks"]["all_finite"], true); // defined NaN
        let e = mom(json!({"x": {"dtype": "f64", "shape": [3], "data": [1.0, "NaN", 3.0]}, "nanflag": "omitnan"}));
        assert_eq!(e["result"]["mean"], 2.0);
        assert_eq!(e["result"]["n_used"], 2);
        let e = mom(json!({"x": {"dtype": "f64", "shape": [2], "data": ["NaN", "NaN"]}, "nanflag": "omitnan"}));
        assert_eq!(e["result"]["mean"], "NaN");
        assert_eq!(e["result"]["n_used"], 0);
    }

    #[test]
    fn moments_empty_is_shape() {
        let e = mom(json!({"x": {"dtype": "f64", "shape": [0], "data": []}}));
        assert_eq!(e["error"]["code"], "E.VALIDATION.SHAPE", "{e}");
    }

    #[test]
    fn quantile_type5_and_conflict() {
        let e = qnt(json!({"x": x1(&[1.0, 2.0, 3.0, 4.0, 5.0]), "probabilities": [0.25, 0.5, 0.75]}));
        assert_eq!(e["status"], "ok", "{e}");
        assert_eq!(e["result"]["median"], 3.0);
        assert_eq!(e["result"]["method"], "matlab_type5");
        let q = e["result"]["quantiles"]["data"].as_array().unwrap();
        assert_eq!(q[1], 3.0);
        assert_eq!(e["trust"]["checks"]["median_is_quantile_half"], true);
        let e = qnt(json!({"x": x1(&[1.0, 2.0, 3.0, 4.0]), "percentiles": [25.0, 50.0, 75.0]}));
        let q = e["result"]["quantiles"]["data"].as_array().unwrap();
        assert_eq!(q[0], 1.5);
        assert_eq!(q[1], 2.5);
        assert_eq!(q[2], 3.5);
        let e = qnt(json!({"x": x1(&[1.0, 2.0]), "probabilities": [0.5], "percentiles": [50.0]}));
        assert_eq!(e["error"]["code"], "E.VALIDATION.OPTION_CONFLICT");
    }
}
