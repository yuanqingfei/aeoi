//! signal.rate.resample — rational-factor resampling (MATLAB resample(x, p, q, n, beta)), spec 10.81 (v0.4.54).
//!
//! Author's decision (2026-12-15): as MATLAB — the anti-aliasing filter is firls(2·n·max(p, q), [0 2fc 2fc 1],
//! [1 1 0 0]) · kaiser(L, β) scaled to Σh = p (defaults n = 10, β = 5); upfirdn with MATLAB's alignment (nz leading
//! zeros so the downsampler hits the centre tap; the first `delay` outputs dropped); output length ⌈Lx·p/q⌉.
//! p/q is reduced first (MATLAB rat). Rows of x are channels (the convention of the other signal operators;
//! MATLAB resamples columns). The filter, the alignment and the polyphase sums are aeoi-core::kernels::filter,
//! the sinc and the Kaiser window aeoi-core::kernels::window (RI-1).
use aeoi_core::error::{OpError, Warning};
use aeoi_core::kernels::filter::{resample_alignment, resample_filter, upfirdn_window};
use aeoi_core::matrix::{parse_array, Array, Elems};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Resample, "signal.rate.resample");

const U: f64 = f64::EPSILON / 2.0;
/// Upper limit on multiply–adds (output samples × taps per polyphase branch × channels × 2 for complex).
pub const MAX_WORK: f64 = 2e8;

pub struct In {
    re: Vec<Vec<f64>>,
    im: Option<Vec<Vec<f64>>>,
    one_d: bool,
    p: usize,
    q: usize,
    p_given: usize,
    q_given: usize,
    n: usize,
    beta: f64,
    fs: Option<f64>,
}

fn gcd(a: usize, b: usize) -> usize {
    if b == 0 {
        a
    } else {
        gcd(b, a % b)
    }
}

fn pos_int(args: &Value, key: &str, default: Option<usize>, max: usize) -> Result<usize, OpError> {
    let v = &args[key];
    if v.is_null() {
        return default.ok_or_else(|| OpError::new("E.VALIDATION.SCHEMA", format!("缺少 {key}。"), "resample(x, p, q)：输出采样率 = 输入采样率 × p / q，p、q 为正整数。").path(&format!("/{key}")));
    }
    let x = v.as_f64().unwrap_or(f64::NAN);
    if !(x.fract() == 0.0 && x >= 1.0 && x <= max as f64) {
        let hint = if x.is_finite() && x > 0.0 && x.fract() != 0.0 { format!("{key} 必须是整数；非整数的比值先化成分数 p/q（例如 1.5 = 3/2）。") } else { format!("{key} 是 1 到 {max} 的整数。") };
        return Err(OpError::new("E.VALIDATION.RANGE", format!("{key} = {v} 不是 1 到 {max} 之间的整数。"), hint).path(&format!("/{key}")));
    }
    Ok(x as usize)
}

impl Operator for Resample {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let w: Vec<Warning> = Vec::new();
        let (re, im, one_d) = match parse_array(&args["x"], "/x", host, false)? {
            Array::Dense(d) => {
                if d.shape.is_empty() || d.shape.len() > 2 {
                    return Err(OpError::new("E.VALIDATION.SHAPE", format!("x 的维数是 {}；resample 接受 [n] 或 [k, n]（每行一个通道）。", d.shape.len()), "把数据整理成每行一个通道。").path("/x/shape"));
                }
                let (k, len) = if d.shape.len() == 1 { (1, d.shape[0]) } else { (d.shape[0], d.shape[1]) };
                if k == 0 || len == 0 {
                    return Err(OpError::new("E.VALIDATION.SHAPE", "x 是空的。", "至少给出一个采样。").path("/x/shape"));
                }
                let (r, i): (Vec<f64>, Option<Vec<f64>>) = match &d.data {
                    Elems::F64(v) => (v.clone(), None),
                    Elems::I64(v) => (v.iter().map(|&t| t as f64).collect(), None),
                    Elems::C128(v) => (v.iter().map(|c| c.re).collect(), Some(v.iter().map(|c| c.im).collect())),
                    Elems::Bool(_) => return Err(OpError::new("E.VALIDATION.DTYPE", "x 的 dtype 是 bool，resample 需要数值。", "转成 f64。").path("/x/dtype")),
                };
                if let Some(pos) = r.iter().chain(i.iter().flatten()).position(|t| !t.is_finite()) {
                    let at = pos % r.len();
                    return Err(OpError::new("E.VALIDATION.NON_FINITE", format!("x 的第 {at} 个元素不是有限数。"), "滤波会把 NaN / Inf 扩散到附近的输出；先处理缺失值。").path(&format!("/x/data/{at}")));
                }
                let rows = |v: &Vec<f64>| (0..k).map(|j| v[j * len..(j + 1) * len].to_vec()).collect::<Vec<_>>();
                (rows(&r), i.as_ref().map(rows), d.shape.len() == 1)
            }
            Array::Sparse(_) => return Err(OpError::new("E.VALIDATION.SHAPE", "x 不接受稀疏编码。", "用稠密数组。").path("/x")),
        };
        let p_given = pos_int(args, "p", None, 100000)?;
        let q_given = pos_int(args, "q", None, 100000)?;
        let g = gcd(p_given, q_given);
        let (p, q) = (p_given / g, q_given / g);
        let n = match &args["n"] {
            Value::Null => 10,
            v => match v.as_f64() {
                Some(x) if x.fract() == 0.0 && (1.0..=1000.0).contains(&x) => x as usize,
                _ => return Err(OpError::new("E.VALIDATION.RANGE", format!("n = {v} 不是 1 到 1000 的整数。"), "n 是滤波器每侧覆盖的输入采样数（滤波器长度 2·n·max(p, q) + 1），缺省 10；越大过渡带越窄。本版本不支持 MATLAB 的 n = 0（零阶保持）。").path("/n")),
            },
        };
        let beta = match &args["beta"] {
            Value::Null => 5.0,
            v => match v.as_f64() {
                Some(b) if (0.0..=100.0).contains(&b) => b,
                _ => return Err(OpError::new("E.VALIDATION.RANGE", format!("beta = {v} 不在 [0, 100] 内。"), "Kaiser 窗参数 β，缺省 5；越大阻带衰减越大、过渡带越宽。").path("/beta")),
            },
        };
        let fs = match &args["sample_rate_hz"] {
            Value::Null => None,
            v => match v.as_f64() {
                Some(f) if f > 0.0 && f.is_finite() => Some(f),
                _ => return Err(OpError::new("E.VALIDATION.RANGE", "sample_rate_hz 必须是正数。", "给出输入的采样率（Hz），或省略。").path("/sample_rate_hz")),
            },
        };
        let len = re[0].len();
        let taps = (2 * n * p.max(q) + 1) as f64;
        let ly = (len * p).div_ceil(q) as f64;
        let work = ly * (taps / p as f64 + 1.0) * re.len() as f64 * if im.is_some() { 2.0 } else { 1.0 };
        if work > MAX_WORK || taps > 2e6 {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("约需 {work:.3e} 次乘加（滤波器 {taps} 阶），上限 {MAX_WORK:.0e}。"), "减小 n，或把 p/q 化成更小的整数比，或分段处理。").path("/x"));
        }
        Ok((In { re, im, one_d, p, q, p_given, q_given, n, beta, fs }, w))
    }

    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let len = i.re[0].len();
        let ly = (len * i.p).div_ceil(i.q);
        let identity = i.p == 1 && i.q == 1;
        let h = if identity { vec![1.0] } else { resample_filter(i.p, i.q, i.n, i.beta) };
        let (nz, delay) = if identity { (0, 0) } else { resample_alignment(h.len(), i.q) };
        let run = |rows: &Vec<Vec<f64>>| -> Result<Vec<Vec<f64>>, OpError> {
            let mut out = Vec::with_capacity(rows.len());
            for x in rows {
                ctx.check()?;
                out.push(if identity { x.clone() } else { upfirdn_window(x, &h, nz, i.p, i.q, delay, ly) });
            }
            Ok(out)
        };
        let yr = run(&i.re)?;
        let yi = match &i.im {
            Some(im) => Some(run(im)?),
            None => None,
        };
        // checks
        let mut hs = aeoi_core::kernels::sum::Neumaier::default();
        for &v in &h {
            hs.add(v);
        }
        let hsum = hs.value();
        let normalized = (hsum - i.p as f64).abs() <= 16.0 * U * (h.len() as f64) * i.p as f64;
        // spot check (indexing): ≤ 8 outputs per first channel recomputed from the textbook definition — upsample
        // by p (zeros between samples), convolve with [0…0 (nz), h], keep every q-th sample from `delay` — in plain
        // f64 sums; |Δ| ≤ (L + 2)·u·Σ|terms|.
        let mut spot_ok = true;
        let mut spot_n = 0;
        if !identity {
            let x = &i.re[0];
            let picks: Vec<usize> = if ly <= 8 { (0..ly).collect() } else { (0..8).map(|k| k * (ly - 1) / 7).collect() };
            for &m in &picks {
                let t = (m + delay) * i.q;
                let (mut s, mut a) = (0.0f64, 0.0f64);
                for j in 0..=t {
                    // upsampled sample u[t − j] is x[(t − j)/p] when divisible
                    if (t - j) % i.p != 0 {
                        continue;
                    }
                    let xi = (t - j) / i.p;
                    if xi >= x.len() || j < nz || j - nz >= h.len() {
                        continue;
                    }
                    let term = x[xi] * h[j - nz];
                    s += term;
                    a += term.abs();
                }
                if (s - yr[0][m]).abs() > (h.len() as f64 + 2.0) * U * a + f64::MIN_POSITIVE {
                    spot_ok = false;
                }
                spot_n += 1;
            }
        }
        let finite = yr.iter().flatten().all(|v| v.is_finite()) && yi.iter().flatten().flatten().all(|v| v.is_finite());
        let enc = |r: &Vec<Vec<f64>>, im: &Option<Vec<Vec<f64>>>| -> Value {
            let shape = if i.one_d { json!([ly]) } else { json!([r.len(), ly]) };
            match im {
                None => json!({"dtype": "f64", "shape": shape, "data": r.iter().flatten().map(|v| num(*v)).collect::<Vec<_>>()}),
                Some(im) => json!({"dtype": "c128", "shape": shape, "data": r.iter().flatten().zip(im.iter().flatten()).map(|(a, b)| json!([num(*a), num(*b)])).collect::<Vec<_>>()}),
            }
        };
        let result = json!({
            "y": enc(&yr, &yi),
            "p": i.p,
            "q": i.q,
            "p_given": i.p_given,
            "q_given": i.q_given,
            "n": i.n,
            "beta": i.beta,
            "filter": {"dtype": "f64", "shape": [h.len()], "data": h.iter().map(|v| num(*v)).collect::<Vec<_>>()},
            "filter_length": h.len(),
            "delay": delay,
            "leading_zeros": nz,
            "input_length": len,
            "output_length": ly,
            "channels": i.re.len(),
            "sample_rate_hz": i.fs.map(|f| json!(f * i.p as f64 / i.q as f64)).unwrap_or(Value::Null),
            "input_sample_rate_hz": i.fs.map(|f| json!(f)).unwrap_or(Value::Null),
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": Value::Null,
            "condition": Value::Null,
            "error_estimate": {"basis": "每个输出是有限项的补偿点积（Dot2）：|误差| ≲ 2u·|y| + O(u²)·Σ|项|；滤波器与 MATLAB 的差别只在舍入（firls 在这组频带上的闭式解、Kaiser 窗的 I0 级数）"},
            "checks": {"all_finite": finite, "filter_normalized": normalized, "upfirdn_spot_check": spot_ok},
            "accuracy_grade": "A",
            "credentials": Value::Null,
            "derived": {"filter_sum": num(hsum), "spot_checked_outputs": spot_n, "ratio": i.p as f64 / i.q as f64}
        });
        Ok(Output { result, trust, warnings: vec![] })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;

    fn call(args: Value) -> Value {
        Resample::new().call(&args, &HostCtx::default())
    }

    #[test]
    fn upsample_by_two_keeps_length_and_passes_dc() {
        let x: Vec<f64> = vec![1.0; 40];
        let e = call(json!({"x": {"dtype": "f64", "shape": [40], "data": x}, "p": 2, "q": 1}));
        assert_eq!(e["status"], "ok", "{}", e["error"]);
        let y: Vec<f64> = e["result"]["y"]["data"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        assert_eq!(y.len(), 80);
        // far from the ends the output of a constant is the constant (to the filter's passband ripple)
        for v in &y[30..50] {
            assert!((v - 1.0).abs() < 1e-3, "{v}");
        }
        assert_eq!(e["result"]["filter_length"], 41);
        assert_eq!(e["receipt"]["evidence"]["claim"], "spot_checked");
    }

    #[test]
    fn ratio_is_reduced_and_identity_is_exact() {
        let e = call(json!({"x": {"dtype": "f64", "shape": [5], "data": [1, 2, 3, 4, 5]}, "p": 6, "q": 4}));
        assert_eq!(e["result"]["p"], 3);
        assert_eq!(e["result"]["q"], 2);
        assert_eq!(e["result"]["output_length"], 8);
        let id = call(json!({"x": {"dtype": "f64", "shape": [3], "data": [1, 2, 3]}, "p": 7, "q": 7}));
        assert_eq!(id["result"]["y"]["data"], json!([1.0, 2.0, 3.0]));
        assert_eq!(call(json!({"x": {"dtype": "f64", "shape": [3], "data": [1, 2, 3]}, "p": 1.5, "q": 1}))["error"]["code"], "E.VALIDATION.SCHEMA", "the schema types p as integer");
    }
}
