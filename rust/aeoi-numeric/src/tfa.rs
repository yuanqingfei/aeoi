//! signal.spectral.spectrogram (spec 10.70) and signal.spectral.hilbert (spec 10.71), v0.4.45.
//!
//! Author's decisions (2026-12-09): spectrogram uses exactly pwelch's parameters, defaults and
//! segment pipeline (pwelch::segment_params, kernels::fft::segment_fft — RI-1) without averaging and
//! returns MATLAB's [s, f, t, p]; hilbert returns MATLAB's analytic signal plus the envelope, the
//! unwrapped instantaneous phase (kernels::freqresp::unwrap_arg_rad, the bode BD-6 rule in radians) and,
//! when a sample rate is given, the instantaneous frequency.
use crate::fft::frequencies;
use crate::pwelch::{segment_params, SegParams, WinSpec};
use aeoi_core::error::{OpError, Warning};
use aeoi_core::kernels::fft::{fft, segment_fft};
use aeoi_core::kernels::freqresp::unwrap_arg_rad;
use aeoi_core::kernels::sum::neumaier;
use aeoi_core::kernels::window::{window, Symmetry};
use aeoi_core::lti::C64;
use aeoi_core::matrix::{parse_array, Array, Elems};
use aeoi_core::{num, opt_num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Spectrogram, "signal.spectral.spectrogram");
operator_struct!(Hilbert, "signal.spectral.hilbert");

const U: f64 = f64::EPSILON / 2.0;

fn dense(shape: &[usize], v: &[f64]) -> Value {
    json!({"dtype": "f64", "shape": shape, "data": v.iter().map(|&x| num(x)).collect::<Vec<_>>()})
}

fn cdense(shape: &[usize], v: &[C64]) -> Value {
    json!({"dtype": "c128", "shape": shape, "data": v.iter().map(|c| json!([num(c.re), num(c.im)])).collect::<Vec<_>>()})
}

/// FT-6-scale relative tolerance for an n-point FFT pipeline: 64·(⌈log₂ n⌉ + 1)·u (same constant as pwelch).
fn fft_tol(n: usize) -> f64 {
    let lg = (n.max(2) as f64).log2().ceil();
    64.0 * (lg + 1.0) * U
}

fn limit(meta: &aeoi_core::OperatorMeta, key: &str) -> usize {
    meta.manifest["limits"][key].as_u64().unwrap() as usize
}

// ------------------------------------------------------------------------------------------------ spectrogram
pub struct InS {
    x: Vec<C64>,
    complex_input: bool,
    p: SegParams,
}

impl Operator for Spectrogram {
    type Input = InS;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(InS, Vec<Warning>), OpError> {
        let arr = parse_array(&args["x"], "/x", host, false)?;
        let (x, complex_input) = match &arr {
            Array::Dense(d) if d.shape.len() == 1 && d.shape[0] >= 1 => match &d.data {
                Elems::F64(v) => (v.iter().map(|&r| C64::new(r, 0.0)).collect::<Vec<_>>(), false),
                Elems::I64(v) => (v.iter().map(|&r| C64::new(r as f64, 0.0)).collect(), false),
                Elems::C128(v) => (v.clone(), true),
                Elems::Bool(_) => return Err(OpError::new("E.VALIDATION.DTYPE", "x 的 dtype 是 bool，spectrogram 需要数值（f64、c128 或 i64）。", "把 x 转成 f64。").path("/x/dtype")),
            },
            Array::Dense(d) => return Err(OpError::new("E.VALIDATION.SHAPE", format!("x 的 shape 是 {:?}；spectrogram 只接受非空一维向量 [n]（与 MATLAB 相同）。", d.shape), "多通道请逐通道调用。").path("/x/shape")),
            Array::Sparse(_) => return Err(OpError::new("E.VALIDATION.SHAPE", "x 不接受稀疏编码。", "用稠密向量。").path("/x")),
        };
        let n = x.len();
        if n > limit(&self.meta, "max_input_elements") {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("x 有 {n} 个采样，超过单次上限。"), "分段计算。").path("/x"));
        }
        let p = segment_params(args, n, complex_input, false)?;
        let l = match &p.win {
            WinSpec::Named(_, len, _) => *len,
            WinSpec::Custom(w) => w.len(),
        };
        let n_seg = 1 + (n - l) / (l - p.noverlap);
        let n_out = if p.one_sided { p.nfft / 2 + 1 } else { p.nfft };
        if n_out.saturating_mul(n_seg) > limit(&self.meta, "max_output_values") {
            return Err(OpError::new("E.RESOURCE.OUTPUT_TOO_LARGE", format!("输出 {n_out} 个频点 × {n_seg} 段超过单次上限。"), "加大段长与步长（减小 noverlap），或减小 nfft。").path("/nfft"));
        }
        Ok((InS { x, complex_input, p }, Vec::new()))
    }
    fn execute(&self, i: InS, ctx: &ExecCtx) -> Result<Output, OpError> {
        let p = &i.p;
        let (w, win_name, win_sym) = match &p.win {
            WinSpec::Named(kind, len, sym) => (window(*kind, *len, *sym), kind.name(), Some(*sym)),
            WinSpec::Custom(v) => (v.clone(), "custom", None),
        };
        let l = w.len();
        let hop = l - p.noverlap;
        let n = i.x.len();
        let n_seg = 1 + (n - l) / hop;
        let sum_w = neumaier(w.iter().copied());
        let sum_w2 = neumaier(w.iter().map(|v| v * v));
        let fs = p.fs.unwrap_or(1.0);
        let denom = if p.density { fs * sum_w2 } else { sum_w * sum_w };
        let nfft = p.nfft;
        let n_out = if p.one_sided { nfft / 2 + 1 } else { nfft };
        let df = fs / nfft as f64;
        let tol = fft_tol(nfft);
        // S and P are [n_out, n_seg] (frequency × time, as MATLAB's s and p), row-major.
        let mut s_mat = vec![C64::new(0.0, 0.0); n_out * n_seg];
        let mut p_mat = vec![0.0f64; n_out * n_seg];
        let mut power_worst = 0.0f64;
        for s in 0..n_seg {
            let (xf, e_xw) = segment_fft(&i.x, &w, s * hop, nfft);
            let mut col = Vec::with_capacity(n_out);
            for k in 0..n_out {
                // SG-3: the same periodogram arithmetic as PW-3, per segment (no averaging).
                let mut pk = xf[k].norm_sqr() / denom;
                if p.one_sided && k != 0 && !(nfft % 2 == 0 && k == nfft / 2) {
                    pk *= 2.0;
                }
                s_mat[k * n_seg + s] = xf[k];
                p_mat[k * n_seg + s] = pk;
                col.push(pk);
            }
            let got = if p.density { neumaier(col.iter().map(|&v| v * df)) } else { neumaier(col.iter().copied()) };
            let want = if p.density { e_xw / sum_w2 } else { e_xw * nfft as f64 / (sum_w * sum_w) };
            let rel = if want.abs() > 0.0 { (got - want).abs() / want.abs() } else { got.abs() };
            power_worst = power_worst.max(rel);
            ctx.check()?;
        }
        // SG-4: segment centres t_s = (s·H + L/2) / fs, in this f64 order (samples when fs is not given).
        let t: Vec<f64> = (0..n_seg).map(|s| ((s * hop) as f64 + (l as f64) / 2.0) / fs).collect();
        let freq = frequencies(nfft, n_out, p.one_sided, fs);
        let finite = p_mat.iter().all(|v| v.is_finite()) && s_mat.iter().all(|c| c.re.is_finite() && c.im.is_finite());
        let nonneg = p_mat.iter().all(|v| *v >= 0.0);
        let result = json!({
            "s": cdense(&[n_out, n_seg], &s_mat),
            "p": dense(&[n_out, n_seg], &p_mat),
            "frequency": {"unit": if p.fs.is_some() { "Hz" } else { "cycles/sample" }, "value": dense(&[n_out], &freq)},
            "time": {"unit": if p.fs.is_some() { "s" } else { "samples" }, "value": dense(&[n_seg], &t)},
            "sides": if p.one_sided { "one" } else { "two" },
            "scaling": if p.density { "density" } else { "spectrum" },
            "window": win_name,
            "window_symmetry": match win_sym { Some(Symmetry::Symmetric) => json!("symmetric"), Some(Symmetry::Periodic) => json!("periodic"), None => Value::Null },
            "segment_length": l,
            "noverlap": p.noverlap,
            "nfft": nfft,
            "n_segments": n_seg,
            "sample_rate_hz": opt_num(p.fs)
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"segment_power_matches_rel": num(power_worst),
                         "definition": "每段：Σ_k p·Δf（density）或 Σ_k p（spectrum）与该段 ‖x⊙w‖₂² / Σw²（或 nfft·‖x⊙w‖₂² / (Σw)²）之比的最大相对差（单边谱的内部频点已乘 2）"},
            "condition": {"n": n, "segment_length": l, "n_segments": n_seg, "nfft": nfft, "complex_input": i.complex_input},
            "error_estimate": {"p_rel": num(tol), "basis": "每段未归一化 FFT 周期图，与 pwelch PW-3 同一套运算；与 FT-6 同一量级的 Parseval 相对容差"},
            "checks": {"all_finite": finite, "psd_nonnegative": nonneg, "segment_power_matches": power_worst <= tol},
            "accuracy_grade": "A",
            "credentials": Value::Null,
            "derived": {"sum_w2": num(sum_w2), "tolerances": {"segment_power_matches_rel": tol}}
        });
        Ok(Output { result, trust, warnings: Vec::new() })
    }
}

// ------------------------------------------------------------------------------------------------ hilbert
pub struct InH {
    rows: Vec<Vec<f64>>,
    one_d: bool,
    nfft: usize,
    fs: Option<f64>,
}

impl Operator for Hilbert {
    type Input = InH;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(InH, Vec<Warning>), OpError> {
        let arr = parse_array(&args["x"], "/x", host, false)?;
        let (vals, shape) = match &arr {
            Array::Dense(d) => {
                let v: Vec<f64> = match &d.data {
                    Elems::F64(v) => v.clone(),
                    Elems::I64(v) => v.iter().map(|&r| r as f64).collect(),
                    Elems::C128(_) => return Err(OpError::new("E.VALIDATION.DTYPE", "x 是复数（c128）；hilbert 的输入是实信号，它的虚部由变换构造（MATLAB 会丢掉输入的虚部并警告，这里不静默丢弃）。", "只传实部（dtype f64）。").path("/x/dtype")),
                    Elems::Bool(_) => return Err(OpError::new("E.VALIDATION.DTYPE", "x 的 dtype 是 bool，hilbert 需要实数（f64 或 i64）。", "把 x 转成 f64。").path("/x/dtype")),
                };
                (v, d.shape.clone())
            }
            Array::Sparse(_) => return Err(OpError::new("E.VALIDATION.SHAPE", "x 不接受稀疏编码。", "用稠密数组。").path("/x")),
        };
        let (m, len, one_d) = match shape.as_slice() {
            [n] if *n >= 1 => (1, *n, true),
            [m, n] if *m >= 1 && *n >= 1 => (*m, *n, false),
            _ => return Err(OpError::new("E.VALIDATION.SHAPE", format!("x 的 shape 是 {shape:?}；要求非空的 [n] 或 [m, n]（每行一个通道，沿最后一维变换，与 fft 的 FT-2 相同）。"), "高维数据先展成 [m, n]。").path("/x/shape")),
        };
        let nfft = match args.get("n") {
            Some(v) => v.as_u64().unwrap_or(0) as usize,
            None => len,
        };
        let fs = args.get("sample_rate_hz").and_then(|v| v.as_f64());
        if m.saturating_mul(nfft) > limit(&self.meta, "max_output_values") || m.saturating_mul(len) > limit(&self.meta, "max_input_elements") {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("{m} 个通道 × {} 点超过单次上限。", nfft.max(len)), "分批计算（按通道分组）。").path("/x"));
        }
        let rows = (0..m).map(|i| vals[i * len..(i + 1) * len].to_vec()).collect();
        Ok((InH { rows, one_d, nfft, fs }, Vec::new()))
    }
    fn execute(&self, i: InH, ctx: &ExecCtx) -> Result<Output, OpError> {
        let nn = i.nfft;
        let tol = fft_tol(nn);
        let nf = nn as f64;
        let (mut z_all, mut env_all, mut ph_all, mut if_all) = (Vec::new(), Vec::new(), Vec::new(), Vec::new());
        let (mut re_worst, mut neg_worst) = (0.0f64, 0.0f64);
        for row in &i.rows {
            // HB-2: pad with zeros or truncate to N.
            let buf: Vec<C64> = (0..nn).map(|k| C64::new(if k < row.len() { row[k] } else { 0.0 }, 0.0)).collect();
            let norm_x = neumaier(buf.iter().map(|c| c.re * c.re)).sqrt();
            let mut xf = fft(&buf, false);
            // HB-3: h[0] = 1; h[k] = 2 for 1 ≤ k < ⌈N/2⌉; h[N/2] = 1 when N is even; 0 above.
            let half = nn.div_ceil(2);
            for (k, v) in xf.iter_mut().enumerate() {
                if k == 0 || (nn % 2 == 0 && k == nn / 2) {
                } else if k < half {
                    *v = C64::new(2.0 * v.re, 2.0 * v.im);
                } else {
                    *v = C64::new(0.0, 0.0);
                }
            }
            let zi = fft(&xf, true);
            let z: Vec<C64> = zi.iter().map(|c| C64::new(c.re / nf, c.im / nf)).collect();
            let env: Vec<f64> = z.iter().map(|c| c.norm()).collect();
            let ph = unwrap_arg_rad(&z);
            // Post-conditions: Re z reproduces x; the spectrum of z has no negative-frequency content.
            for k in 0..nn {
                let d = (z[k].re - buf[k].re).abs();
                re_worst = re_worst.max(if norm_x > 0.0 { d / norm_x } else { d });
            }
            let zf = fft(&z, false);
            for k in (nn / 2 + 1)..nn {
                let a = zf[k].norm();
                neg_worst = neg_worst.max(if norm_x > 0.0 { a / (nf.sqrt() * norm_x) } else { a });
            }
            if let Some(fs) = i.fs {
                // HB-5: f_k = ((φ_{k+1} − φ_k) / 2π) · fs, in this order.
                if_all.extend((0..nn.saturating_sub(1)).map(|k| ((ph[k + 1] - ph[k]) / std::f64::consts::TAU) * fs));
            }
            z_all.extend(z);
            env_all.extend(env);
            ph_all.extend(ph);
            ctx.check()?;
        }
        let m = i.rows.len();
        let sh: Vec<usize> = if i.one_d { vec![nn] } else { vec![m, nn] };
        let sh_f: Vec<usize> = if i.one_d { vec![nn.saturating_sub(1)] } else { vec![m, nn.saturating_sub(1)] };
        let finite = z_all.iter().all(|c| c.re.is_finite() && c.im.is_finite());
        let result = json!({
            "z": cdense(&sh, &z_all),
            "envelope": dense(&sh, &env_all),
            "phase": dense(&sh, &ph_all),
            "inst_frequency": if i.fs.is_some() { dense(&sh_f, &if_all) } else { Value::Null },
            "n": nn,
            "sample_rate_hz": opt_num(i.fs),
            "phase_unit": "rad"
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"real_part_rel": num(re_worst), "negative_frequency_rel": num(neg_worst),
                         "definition": "max|Re z − x| / ‖x‖₂；z 的 DFT 在负频率 (N/2, N) 上的最大幅值 / (√N·‖x‖₂)"},
            "condition": {"applicable": false},
            "error_estimate": {"z_rel": num(tol), "basis": "两次未归一化 FFT（kernels::fft）与一次精确的乘 2 / 置零；与 FT-6 同一量级，相对 ‖x‖₂"},
            "checks": {"all_finite": finite, "real_part_matches": re_worst <= tol, "one_sided_spectrum": neg_worst <= 2.0 * tol},
            "accuracy_grade": "A",
            "credentials": Value::Null,
            "derived": {"tolerances": {"real_part_rel": tol, "negative_frequency_rel": 2.0 * tol}, "phase_unwrap": "同 bode BD-6（弧度）：相邻点 atan2 之差折到 (−π, π]，零点相位为 NaN、不更新参考"}
        });
        Ok(Output { result, trust, warnings: Vec::new() })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;
    #[test]
    fn hilbert_cosine() {
        // x = cos(2π·4k/64): z = e^{iθ}, envelope 1, phase increases by 2π·4/64 per sample.
        let n = 64;
        let x: Vec<f64> = (0..n).map(|k| (2.0 * std::f64::consts::PI * 4.0 * k as f64 / n as f64).cos()).collect();
        let e = Hilbert::new().call(&json!({"x": {"dtype": "f64", "shape": [n], "data": x}, "sample_rate_hz": 64.0}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        for v in e["result"]["envelope"]["data"].as_array().unwrap() {
            assert!((v.as_f64().unwrap() - 1.0).abs() < 1e-13);
        }
        for v in e["result"]["inst_frequency"]["data"].as_array().unwrap() {
            assert!((v.as_f64().unwrap() - 4.0).abs() < 1e-11, "{v}");
        }
        assert_eq!(e["trust"]["checks"]["real_part_matches"], true);
        assert_eq!(e["trust"]["checks"]["one_sided_spectrum"], true);
    }
    #[test]
    fn spectrogram_defaults_match_pwelch() {
        let n = 400;
        let x: Vec<f64> = (0..n).map(|k| (0.3 * k as f64).sin() + 0.1 * (1.7 * k as f64).cos()).collect();
        let xv = json!({"dtype": "f64", "shape": [n], "data": x});
        let s = Spectrogram::new().call(&json!({"x": xv, "sample_rate_hz": 100.0}), &HostCtx::default());
        assert_eq!(s["status"], "ok", "{s}");
        let w = crate::pwelch::Pwelch::new().call(&json!({"x": xv, "sample_rate_hz": 100.0}), &HostCtx::default());
        for k in ["segment_length", "noverlap", "nfft", "n_segments", "window", "window_symmetry"] {
            assert_eq!(s["result"][k], w["result"][k], "{k}");
        }
        // mean over segments of P equals pwelch's pxx (same arithmetic; the order of the sum differs by rounding only)
        let ns = s["result"]["n_segments"].as_u64().unwrap() as usize;
        let p = s["result"]["p"]["data"].as_array().unwrap();
        let pxx = w["result"]["pxx"]["data"].as_array().unwrap();
        for (k, want) in pxx.iter().enumerate() {
            let mean = (0..ns).map(|j| p[k * ns + j].as_f64().unwrap()).sum::<f64>() / ns as f64;
            let want = want.as_f64().unwrap();
            assert!((mean - want).abs() <= 1e-13 * want.abs().max(1e-300) + 1e-300, "bin {k}: {mean} vs {want}");
        }
        assert_eq!(s["trust"]["checks"]["segment_power_matches"], true);
    }
}
