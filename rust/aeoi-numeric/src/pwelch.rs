//! signal.spectral.pwelch — Welch power spectral density (spec 10.65, v0.4.41).
//!
//! Overlapped windowed segments, unnormalised FFT via kernels::fft (RI-1), then averaged
//! periodograms. Default window is periodic Hamming (Q4 C). Frequency axis is
//! `fft::frequencies` (FT-4, X-4c). No detrend in this version.
use aeoi_core::error::{modify_input, OpError, Warning};
use aeoi_core::kernels::fft::segment_fft;
use aeoi_core::kernels::sum::neumaier;
use aeoi_core::kernels::window::{window, Symmetry, WindowKind};
use aeoi_core::lti::C64;
use aeoi_core::matrix::{parse_array, to_real_matrix, Array, Elems};
use aeoi_core::{num, opt_num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

use crate::fft::frequencies;

operator_struct!(Pwelch, "signal.spectral.pwelch");

const U: f64 = f64::EPSILON / 2.0;

fn present(args: &Value, k: &str) -> bool {
    args.get(k).is_some()
}

pub(crate) enum WinSpec {
    Named(WindowKind, usize, Symmetry),
    Custom(Vec<f64>),
}

/// Segmenting parameters shared by pwelch and spectrogram (10.70 SG-2: "same as pwelch", RI-1).
pub(crate) struct SegParams {
    pub win: WinSpec,
    pub noverlap: usize,
    pub nfft: usize,
    pub one_sided: bool,
    pub density: bool,
    pub fs: Option<f64>,
}

pub struct In {
    rows: Vec<Vec<C64>>,
    one_d: bool,
    complex_input: bool,
    win: WinSpec,
    noverlap: usize,
    nfft: usize,
    one_sided: bool,
    density: bool,
    fs: Option<f64>,
    periodogram: bool,
}

fn parse_custom_window(v: &Value) -> Result<Vec<f64>, OpError> {
    let arr = v.as_array().ok_or_else(|| OpError::new("E.VALIDATION.SCHEMA", "window 向量要是一个实数数组。", "给出窗向量，或改用名字 / 段长（正整数）。").path("/window"))?;
    let mut w = Vec::with_capacity(arr.len());
    for (i, x) in arr.iter().enumerate() {
        let f = x.as_f64().ok_or_else(|| OpError::new("E.VALIDATION.DTYPE", format!("window[{i}] 不是实数。"), "窗向量的每个元素都要是有限实数。").path(&format!("/window/{i}")))?;
        if !f.is_finite() {
            return Err(OpError::new("E.VALIDATION.NON_FINITE", format!("window[{i}] 不是有限数。"), "去掉非有限值。").path(&format!("/window/{i}")));
        }
        w.push(f);
    }
    if w.is_empty() {
        return Err(OpError::new("E.VALIDATION.SHAPE", "window 向量是空的。", "给出非空窗向量。").path("/window"));
    }
    Ok(w)
}

fn parse_symmetry(args: &Value, default: Symmetry) -> Result<Symmetry, OpError> {
    match args.get("window_symmetry").and_then(|v| v.as_str()) {
        None => Ok(default),
        Some("symmetric") => Ok(Symmetry::Symmetric),
        Some("periodic") => Ok(Symmetry::Periodic),
        Some(other) => Err(OpError::new("E.VALIDATION.SCHEMA", format!("window_symmetry = {other} 不是 symmetric 或 periodic。"), "写成 symmetric 或 periodic。").path("/window_symmetry")),
    }
}

/// Default segment length: ⌊2n/9⌋ (eight 50%-overlapped segments), or n when that is 0.
fn default_segment_length(n: usize) -> usize {
    let l = (2 * n) / 9;
    if l == 0 { n } else { l }
}

fn next_pow2(n: usize) -> usize {
    if n <= 1 {
        1
    } else {
        1usize << (usize::BITS - (n - 1).leading_zeros())
    }
}

fn default_nfft(l: usize) -> usize {
    next_pow2(l).max(256)
}

fn dense(shape: &[usize], v: &[f64]) -> Value {
    json!({"dtype": "f64", "shape": shape, "data": v.iter().map(|&x| num(x)).collect::<Vec<_>>()})
}

/// PW-1 … PW-3 parameter parsing (window, noverlap, nfft, sides, scaling, sample rate) for a record of n samples.
/// `whole` = MATLAB periodogram (PW-7): one segment of the whole record, no overlap, rectangular by default.
pub(crate) fn segment_params(args: &Value, n: usize, complex_input: bool, whole: bool) -> Result<SegParams, OpError> {
        let conflict = |field: &str, why: &str| {
            OpError::new("E.VALIDATION.OPTION_CONFLICT", format!("method = periodogram 用整段记录、不分段：{why}"), format!("删掉 {field}，或改用 method = welch。"))
                .path(&format!("/{field}"))
                .detail("conflicting_fields", json!(["method", field]))
                .detail("mode", json!("periodogram"))
                .detail("mode_given", json!(true))
                .remedy(modify_input(&format!("drop_{field}"), &format!("删除 {field}"), "high", false, json!([{"op": "remove", "path": format!("/{field}")}])))
                .remedy(modify_input("welch", "改用 Welch 分段平均（结果含义不同）", "low", true, json!([{"op": "replace", "path": "/method", "value": "welch"}])))
        };
        if whole && present(args, "noverlap") {
            return Err(conflict("noverlap", "没有重叠可言。"));
        }
        if whole && matches!(args.get("window"), Some(Value::Number(_))) {
            return Err(conflict("window", "段长就是记录长度，不能给整数段长；要换窗就写窗名或长度为 n 的窗向量。"));
        }
        let seg_len = if whole { n } else { default_segment_length(n) };
        let win = match args.get("window") {
            None => WinSpec::Named(if whole { WindowKind::Rectangular } else { WindowKind::Hamming }, seg_len, parse_symmetry(args, Symmetry::Periodic)?),
            Some(Value::String(s)) => {
                let kind = WindowKind::parse(s).ok_or_else(|| OpError::new("E.VALIDATION.SCHEMA", format!("window = {s} 不是本版本提供的窗名字（rectangular、hann、hamming、blackman、bartlett；以及别名 hanning、rectwin、boxcar）。"), "换一个名字，传入段长（正整数，缺省 Hamming），或传入窗向量。").path("/window"))?;
                WinSpec::Named(kind, seg_len, parse_symmetry(args, Symmetry::Periodic)?)
            }
            Some(Value::Number(numv)) => {
                let l = numv.as_u64().ok_or_else(|| OpError::new("E.VALIDATION.SCHEMA", "window 作为段长必须是正整数。", "给出正整数段长，或窗向量 / 名字。").path("/window"))? as usize;
                if l == 0 {
                    return Err(OpError::new("E.VALIDATION.RANGE", "window 作为段长必须 ≥ 1。", "给出正整数段长。").path("/window"));
                }
                WinSpec::Named(WindowKind::Hamming, l, parse_symmetry(args, Symmetry::Periodic)?)
            }
            Some(v) => {
                if args.get("window_symmetry").is_some() {
                    return Err(OpError::new("E.VALIDATION.OPTION_CONFLICT", "给出窗向量时按原样使用，不能再写 window_symmetry。", "删掉 window_symmetry，或改用名字 / 段长。").path("/window_symmetry").remedy(modify_input("drop_sym", "删除 window_symmetry", "medium", true, json!([{"op": "remove", "path": "/window_symmetry"}]))));
                }
                WinSpec::Custom(parse_custom_window(v)?)
            }
        };
        let l = match &win {
            WinSpec::Named(_, len, _) => *len,
            WinSpec::Custom(w) => w.len(),
        };
        if whole && l != n {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("periodogram 的窗向量长度 {l} 必须等于记录长度 {n}。"), "给出长度为 n 的窗向量，或写窗名。").path("/window").detail("n", json!(n)));
        }
        if n < l {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("记录长度 {n} 短于段长 {l}。"), "缩短窗 / 段长，或加长记录。").path("/x"));
        }
        let noverlap = if whole {
            0
        } else if present(args, "noverlap") {
            args["noverlap"].as_u64().ok_or_else(|| OpError::new("E.VALIDATION.SCHEMA", "noverlap 必须是整数。", "给出 0 ≤ noverlap < 段长 的整数。").path("/noverlap"))? as usize
        } else {
            l / 2
        };
        if noverlap >= l {
            return Err(OpError::new("E.VALIDATION.RANGE", format!("noverlap = {noverlap} 必须小于段长 {l}。"), "减小 noverlap（缺省是 ⌊L/2⌋）。").path("/noverlap"));
        }
        let nfft = if present(args, "nfft") {
            let v = args["nfft"].as_u64().ok_or_else(|| OpError::new("E.VALIDATION.SCHEMA", "nfft 必须是正整数。", "给出 ≥ 段长的 DFT 长度，或不给（用缺省）。").path("/nfft"))? as usize;
            if v < l {
                return Err(OpError::new("E.VALIDATION.RANGE", format!("nfft = {v} 短于段长 {l}；本版本不把段绕回缩短的 DFT。"), "把 nfft 设为至少 {l}，或不给 nfft（缺省 max(256, 2^⌈log₂ L⌉)）。").path("/nfft"));
            }
            v
        } else {
            default_nfft(l)
        };
        let one_sided = match args.get("sides").and_then(|v| v.as_str()) {
            Some("one") => true,
            Some("two") => false,
            None => !complex_input,
            Some(_) => return Err(OpError::new("E.VALIDATION.SCHEMA", "sides 必须是 one 或 two。", "实数缺省 one，复数缺省 two。").path("/sides")),
        };
        if one_sided && complex_input {
            return Err(OpError::new("E.VALIDATION.OPTION_CONFLICT", "sides = one 只用于实数输入（负频率是正频率的共轭，才可以省略）；这里是复数输入（dtype c128）。不能静默改成双边（F-8）。", "去掉 sides（双边）；实数信号的单边谱请用 dtype f64。")
                .path("/sides")
                .detail("conflicting_fields", json!(["sides", "x"]))
                .remedy(modify_input("two_sided", "去掉 sides，返回双边谱", "high", false, json!([{"op": "remove", "path": "/sides"}]))));
        }
        let density = match args.get("scaling").and_then(|v| v.as_str()) {
            None | Some("density") => true,
            Some("spectrum") => false,
            Some(other) => return Err(OpError::new("E.VALIDATION.SCHEMA", format!("scaling = {other} 不是 density 或 spectrum。"), "density 是功率谱密度（MATLAB 'psd'），spectrum 是功率谱（MATLAB 'power'）。").path("/scaling")),
        };
        let fs = if present(args, "sample_rate_hz") {
            let f = args["sample_rate_hz"].as_f64().ok_or_else(|| OpError::new("E.VALIDATION.SCHEMA", "sample_rate_hz 必须是正数。", "给出正的采样率（Hz）。").path("/sample_rate_hz"))?;
            if !(f > 0.0) || !f.is_finite() {
                return Err(OpError::new("E.VALIDATION.RANGE", format!("sample_rate_hz = {f} 必须为正且有限。"), "给出正的采样率。").path("/sample_rate_hz"));
            }
            Some(f)
        } else {
            None
        };
        Ok(SegParams { win, noverlap, nfft, one_sided, density, fs })
}

impl Operator for Pwelch {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let mut warnings = Vec::new();
        let arr = parse_array(&args["x"], "/x", host, false)?;
        let (rows, one_d, complex_input): (Vec<Vec<C64>>, bool, bool) = match &arr {
            Array::Dense(d) => {
                if d.shape.is_empty() || d.shape.len() > 2 {
                    return Err(OpError::new("E.VALIDATION.SHAPE", format!("x 的维数是 {}，pwelch 只接受 [n] 或 [m, n]（沿最后一维估计）。", d.shape.len()), "高维数据先展成 [m, n]：每行一个通道。").path("/x"));
                }
                let (m, len) = if d.shape.len() == 1 { (1, d.shape[0]) } else { (d.shape[0], d.shape[1]) };
                let vals: Vec<C64> = match &d.data {
                    Elems::F64(v) => v.iter().map(|&r| C64::new(r, 0.0)).collect(),
                    Elems::C128(v) => v.clone(),
                    Elems::I64(v) => v.iter().map(|&r| C64::new(r as f64, 0.0)).collect(),
                    Elems::Bool(_) => return Err(OpError::new("E.VALIDATION.DTYPE", "x 的 dtype 是 bool，pwelch 需要数值（f64、c128 或 i64）。", "把 x 转成 f64。").path("/x/dtype")),
                };
                let rows = (0..m).map(|i| vals[i * len..(i + 1) * len].to_vec()).collect();
                (rows, d.shape.len() == 1, matches!(d.data, Elems::C128(_)))
            }
            Array::Sparse(_) => {
                let mm = to_real_matrix(&arr, "/x", &mut warnings, self.meta.max_dense("/x"))?;
                ((0..mm.nrows()).map(|i| mm.row(i).iter().map(|&r| C64::new(r, 0.0)).collect()).collect(), false, false)
            }
        };
        let n = rows.first().map(|r| r.len()).unwrap_or(0);
        if rows.is_empty() || n == 0 {
            return Err(OpError::new("E.VALIDATION.SHAPE", "x 是空的（没有要估计的采样）。", "至少给出一个采样。").path("/x"));
        }

        let periodogram = match args.get("method").and_then(|v| v.as_str()) {
            None | Some("welch") => false,
            Some("periodogram") => true,
            Some(other) => return Err(OpError::new("E.VALIDATION.SCHEMA", format!("method = {other} 不是 welch 或 periodogram。"), "welch（缺省）分段平均；periodogram 整段一次（= MATLAB periodogram）。").path("/method")),
        };
        let SegParams { win, noverlap, nfft, one_sided, density, fs } = segment_params(args, n, complex_input, periodogram)?;
        let m = rows.len();
        let n_out = if one_sided { nfft / 2 + 1 } else { nfft };
        let lim_in = self.meta.manifest["limits"]["max_input_elements"].as_u64().unwrap() as usize;
        if m.saturating_mul(n) > lim_in {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("{m} × {n} 个采样超过单次上限 {lim_in}。"), "分批估计（按通道分组）。").path("/x"));
        }
        let lim_out = self.meta.manifest["limits"]["max_output_values"].as_u64().unwrap() as usize;
        if m.saturating_mul(n_out) > lim_out {
            return Err(OpError::new("E.RESOURCE.OUTPUT_TOO_LARGE", format!("输出 {m} × {n_out} 个频点超过单次上限 {lim_out}。"), "分批估计，或对实数信号用 sides = one。").path("/nfft"));
        }
        if nfft > lim_out {
            return Err(OpError::new("E.RESOURCE.OUTPUT_TOO_LARGE", format!("nfft = {nfft} 超过单次上限 {lim_out}。"), "减小 nfft。").path("/nfft"));
        }
        Ok((In { rows, one_d, complex_input, win, noverlap, nfft, one_sided, density, fs, periodogram }, warnings))
    }

    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let (w, win_name, win_sym) = match &i.win {
            WinSpec::Named(kind, len, sym) => (window(*kind, *len, *sym), kind.name(), Some(*sym)),
            WinSpec::Custom(v) => (v.clone(), "custom", None),
        };
        let l = w.len();
        let hop = l - i.noverlap;
        let n = i.rows[0].len();
        let n_segments = 1 + (n - l) / hop;
        let sum_w = neumaier(w.iter().copied());
        let sum_w2 = neumaier(w.iter().map(|v| v * v));
        let fs = i.fs.unwrap_or(1.0);
        let denom = if i.density { fs * sum_w2 } else { sum_w * sum_w };
        let nfft = i.nfft;
        let n_out = if i.one_sided { nfft / 2 + 1 } else { nfft };
        let m = i.rows.len();
        let lg = (nfft.max(2) as f64).log2().ceil();
        let tol = 64.0 * (lg + 1.0) * U;
        let df = fs / nfft as f64;

        let mut pxx = Vec::with_capacity(m * n_out);
        let mut power_worst = 0.0f64;
        for row in &i.rows {
            let mut acc = vec![0.0f64; n_out];
            let mut power_ref = 0.0f64;
            for s in 0..n_segments {
                let (xform, e_xw) = segment_fft(row, &w, s * hop, nfft);
                for k in 0..n_out {
                    let mut p = xform[k].norm_sqr() / denom;
                    if i.one_sided && k != 0 && !(nfft % 2 == 0 && k == nfft / 2) {
                        p *= 2.0;
                    }
                    acc[k] += p;
                }
                power_ref += e_xw;
                ctx.check()?;
            }
            let ns = n_segments as f64;
            for k in 0..n_out {
                acc[k] /= ns;
            }
            power_ref /= ns;
            let got_power = if i.density {
                neumaier(acc.iter().map(|&p| p * df))
            } else {
                neumaier(acc.iter().copied())
            };
            let want = if i.density { power_ref / sum_w2 } else { power_ref * nfft as f64 / (sum_w * sum_w) };
            let rel = if want.abs() > 0.0 { (got_power - want).abs() / want.abs() } else { got_power.abs() };
            power_worst = power_worst.max(rel);
            pxx.extend_from_slice(&acc);
        }
        let finite = pxx.iter().all(|v| v.is_finite());
        let nonnegative = pxx.iter().all(|v| *v >= 0.0 || *v == -0.0);
        let power_ok = power_worst <= tol;
        let freq = frequencies(nfft, n_out, i.one_sided, fs);
        let unit = if i.fs.is_some() { "Hz" } else { "cycles/sample" };
        let shape: Vec<usize> = if i.one_d { vec![n_out] } else { vec![m, n_out] };
        let result = json!({
            "pxx": dense(&shape, &pxx),
            "frequency": {"unit": unit, "value": dense(&[n_out], &freq)},
            "sides": if i.one_sided { "one" } else { "two" },
            "scaling": if i.density { "density" } else { "spectrum" },
            "window": win_name,
            "window_symmetry": match win_sym { Some(Symmetry::Symmetric) => json!("symmetric"), Some(Symmetry::Periodic) => json!("periodic"), None => Value::Null },
            "segment_length": l,
            "noverlap": i.noverlap,
            "nfft": nfft,
            "n_segments": n_segments,
            "sample_rate_hz": opt_num(i.fs),
            "method": if i.periodogram { "periodogram" } else { "welch" }
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"power_matches_rel": num(power_worst),
                         "definition": if i.density { "Σ pxx·Δf 与各段 ‖x⊙w‖₂² / Σw² 的平均之比的相对差（单边谱的内部频点已乘 2）" } else { "Σ pxx 与各段 nfft·‖x⊙w‖₂² / (Σw)² 的平均之比的相对差（单边谱的内部频点已乘 2）" }},
            "condition": {"n": n, "segment_length": l, "n_segments": n_segments, "nfft": nfft, "complex_input": i.complex_input},
            "error_estimate": {"pxx_rel": num(tol), "basis": "Welch 平均未归一化 FFT 周期图；与 FT-6 同一量级的 Parseval 相对容差"},
            "checks": {"all_finite": finite, "psd_nonnegative": nonnegative, "power_matches": power_ok},
            "accuracy_grade": "A",
            "credentials": Value::Null,
            "derived": {"window": win_name, "sum_w2": num(sum_w2), "n_segments": n_segments, "tolerances": {"power_matches_rel": tol}}
        });
        Ok(Output { result, trust, warnings: Vec::new() })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;

    fn call(args: Value) -> Value {
        Pwelch::new().call(&args, &HostCtx::default())
    }

    fn tone() -> Value {
        // 40 Hz cosine, fs = 200 Hz, 256 samples (exactly 4 samples/cycle, 51.2 cycles)
        let fs = 200.0;
        let x: Vec<f64> = (0..256).map(|j| (2.0 * std::f64::consts::PI * 40.0 * j as f64 / fs).cos()).collect();
        json!({"dtype": "f64", "shape": [256], "data": x})
    }

    #[test]
    fn default_hamming_periodic_and_parseval() {
        let e = call(json!({"x": tone(), "window": 64, "noverlap": 32, "sample_rate_hz": 200.0}));
        assert!(e["status"] == "ok" || e["status"] == "ok_with_warnings", "{e}");
        assert_eq!(e["result"]["window"], "hamming");
        assert_eq!(e["result"]["window_symmetry"], "periodic");
        assert_eq!(e["result"]["segment_length"], 64);
        assert_eq!(e["result"]["nfft"], 256);
        assert_eq!(e["result"]["sides"], "one");
        assert_eq!(e["trust"]["checks"]["power_matches"], true);
        assert_eq!(e["trust"]["checks"]["psd_nonnegative"], true);
        let pxx = e["result"]["pxx"]["data"].as_array().unwrap();
        let freq = e["result"]["frequency"]["value"]["data"].as_array().unwrap();
        // peak near 40 Hz
        let mut kmax = 0usize;
        let mut pmax = -1.0f64;
        for (k, p) in pxx.iter().enumerate() {
            let v = p.as_f64().unwrap();
            if v > pmax {
                pmax = v;
                kmax = k;
            }
        }
        assert!((freq[kmax].as_f64().unwrap() - 40.0).abs() < 1.0, "peak at {}", freq[kmax]);
    }

    #[test]
    fn noverlap_too_large() {
        let e = call(json!({"x": tone(), "window": 64, "noverlap": 64}));
        assert_eq!(e["error"]["code"], "E.VALIDATION.RANGE", "{e}");
    }

    #[test]
    fn nfft_shorter_than_segment_rejected() {
        let e = call(json!({"x": tone(), "window": 64, "nfft": 32}));
        assert_eq!(e["error"]["code"], "E.VALIDATION.RANGE", "{e}");
    }

    #[test]
    fn complex_one_sided_conflict() {
        let x = json!({"dtype": "c128", "shape": [16], "data": (0..16).map(|j| json!([j as f64, 0.0])).collect::<Vec<_>>()});
        let e = call(json!({"x": x, "sides": "one"}));
        assert_eq!(e["error"]["code"], "E.VALIDATION.OPTION_CONFLICT", "{e}");
    }

    #[test]
    fn short_record_uses_whole_length() {
        let x = json!({"dtype": "f64", "shape": [4], "data": [1.0, 2.0, 3.0, 4.0]});
        let e = call(json!({"x": x}));
        assert_eq!(e["status"], "ok", "{e}");
        assert_eq!(e["result"]["segment_length"], 4);
        assert_eq!(e["result"]["n_segments"], 1);
        assert_eq!(e["result"]["nfft"], 256);
        assert_eq!(e["trust"]["checks"]["power_matches"], true);
    }
}
