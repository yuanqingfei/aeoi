//! signal.design.fir1 — window-method FIR design (spec 10.64, v0.4.41).
//!
//! Ideal brick-wall impulse (MATLAB sinc, group delay n/2) times a named or supplied window
//! (kernels::window; default Hamming, symmetric — Q4 C), then optional passband scaling.
use aeoi_core::error::{ask_user, modify_input, OpError, Warning};
use aeoi_core::kernels::window::{window, Symmetry, WindowKind};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use aeoi_libm::libm;
use serde_json::{json, Value};

operator_struct!(Fir1, "signal.design.fir1");

const ULP: f64 = f64::EPSILON;

#[derive(Clone, Copy, PartialEq)]
enum Kind {
    Low,
    High,
    BandPass,
    BandStop,
}

impl Kind {
    fn name(self) -> &'static str {
        match self {
            Kind::Low => "low",
            Kind::High => "high",
            Kind::BandPass => "bandpass",
            Kind::BandStop => "bandstop",
        }
    }
    fn two_edges(self) -> bool {
        matches!(self, Kind::BandPass | Kind::BandStop)
    }
    fn needs_type_i(self) -> bool {
        matches!(self, Kind::High | Kind::BandStop)
    }
}

enum WinSpec {
    Named(WindowKind, Symmetry),
    Custom(Vec<f64>),
}

pub struct In {
    order: usize,
    kind: Kind,
    edges: Vec<f64>,
    win: WinSpec,
    scale: bool,
}

fn nums(v: &Value) -> Option<Vec<f64>> {
    match v {
        Value::Number(x) => Some(vec![x.as_f64()?]),
        Value::Array(a) => a.iter().map(|x| x.as_f64()).collect(),
        _ => None,
    }
}

fn parse_custom_window(v: &Value) -> Result<Vec<f64>, OpError> {
    let arr = v.as_array().ok_or_else(|| OpError::new("E.VALIDATION.SCHEMA", "window 向量要是一个实数数组。", "给出长度等于系数个数的窗，或改用窗的名字。").path("/window"))?;
    let mut w = Vec::with_capacity(arr.len());
    for (i, x) in arr.iter().enumerate() {
        let f = x.as_f64().ok_or_else(|| OpError::new("E.VALIDATION.DTYPE", format!("window[{i}] 不是实数。"), "窗向量的每个元素都要是有限实数。").path(&format!("/window/{i}")))?;
        if !f.is_finite() {
            return Err(OpError::new("E.VALIDATION.NON_FINITE", format!("window[{i}] 不是有限数。"), "去掉非有限值，或改用名字窗。").path(&format!("/window/{i}")));
        }
        w.push(f);
    }
    if w.is_empty() {
        return Err(OpError::new("E.VALIDATION.SHAPE", "window 向量是空的。", "给出长度等于系数个数的窗。").path("/window"));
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

use aeoi_core::kernels::window::sinc;

/// Ideal windowed-sinc impulse of length n+1 (order n) at normalised cutoffs (1 = Nyquist).
fn ideal(n: usize, kind: Kind, edges: &[f64]) -> Vec<f64> {
    let alpha = n as f64 / 2.0;
    let low = |wn: f64| -> Vec<f64> { (0..=n).map(|k| wn * sinc(wn * (k as f64 - alpha))).collect() };
    match kind {
        Kind::Low => low(edges[0]),
        Kind::High => {
            // n is even here (Type I): α is an integer index
            let a = n / 2;
            let mut h = low(edges[0]);
            for v in &mut h {
                *v = -*v;
            }
            h[a] += 1.0;
            h
        }
        Kind::BandPass => {
            let h2 = low(edges[1]);
            let h1 = low(edges[0]);
            h2.into_iter().zip(h1).map(|(a, b)| a - b).collect()
        }
        Kind::BandStop => {
            let h2 = low(edges[1]);
            let h1 = low(edges[0]);
            let mut h: Vec<f64> = h2.into_iter().zip(h1).map(|(a, b)| b - a).collect(); // −bandpass = low(w1)−low(w2)
            let a = n / 2;
            h[a] += 1.0;
            h
        }
    }
}

fn freq_resp_abs(b: &[f64], omega: f64) -> f64 {
    let (mut re, mut im) = (0.0, 0.0);
    for (k, &bk) in b.iter().enumerate() {
        let th = omega * k as f64;
        re += bk * libm::cos(th);
        im -= bk * libm::sin(th);
    }
    libm::hypot(re, im)
}

fn palindrome_dev(b: &[f64]) -> f64 {
    let n = b.len();
    let scale = b.iter().fold(1.0f64, |m, v| m.max(v.abs()));
    (0..n).map(|k| (b[k] - b[n - 1 - k]).abs() / scale).fold(0.0, f64::max)
}

impl Operator for Fir1 {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, _host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let mut warnings = Vec::new();
        let order0 = args["order"].as_u64().unwrap() as usize;
        let lim = self.meta.manifest["limits"]["max_order"].as_u64().unwrap() as usize;
        if order0 > lim {
            return Err(OpError::new("E.VALIDATION.RANGE", format!("order = {order0} 超过上限 {lim}。"), "降低阶数，或分段设计。").path("/order"));
        }
        let has = |k: &str| args.get(k).is_some();
        let present: Vec<&str> = ["cutoff_hz", "cutoff_normalized", "cutoff_rad_s"].into_iter().filter(|k| has(k)).collect();
        if present.iter().any(|k| *k == "cutoff_rad_s") {
            return Err(OpError::new(
                "E.VALIDATION.OPTION_CONFLICT",
                "cutoff_rad_s 是模拟频率；本算子只做数字 FIR。",
                "改用 cutoff_hz（加 sample_rate_hz）或 cutoff_normalized（= MATLAB 的 Wn，1 = Nyquist）。",
            )
            .path("/cutoff_rad_s")
            .remedy(ask_user("cutoff_and_unit", "请确认截止频率和单位，按目标滤波器类型重新指定频率")));
        }
        if present.len() != 1 {
            let msg = if present.is_empty() { "没有给出截止频率。".to_string() } else { format!("同时给出了 {}；截止频率只能用一种写法。", present.join(" 和 ")) };
            let mut e = OpError::new("E.VALIDATION.OPTION_CONFLICT", format!("{msg}本算子要求显式二选一：cutoff_hz（加 sample_rate_hz）或 cutoff_normalized（MATLAB 的 Wn，0 < Wn < 1，1 = Nyquist）。"), "问清用户的截止频率与单位，不要猜（Hz 与归一化频率经常被混淆）。").path("/");
            for k in &present {
                let mut patch = vec![json!({"op": "remove", "path": format!("/{k}")})];
                let has_fs = args.get("sample_rate_hz").is_some();
                if *k == "cutoff_hz" && has_fs {
                    patch.push(json!({"op": "remove", "path": "/sample_rate_hz"}));
                } else if *k == "cutoff_normalized" && !has_fs {
                    continue;
                }
                e = e.remedy(modify_input(&format!("keep_other_than_{k}"), "只保留另一种截止频率及其适用的采样率", "low", true, json!(patch)));
            }
            return Err(e.remedy(ask_user("cutoff_and_unit", "截止频率是多少，单位是什么（Hz，还是相对 Nyquist 的归一化频率）？")));
        }
        let key = present[0];
        let raw = nums(&args[key]).ok_or_else(|| OpError::new("E.VALIDATION.SCHEMA", format!("{key} 要是一个数或两个数的数组。"), "低通/高通给一个数，带通/带阻给 [下限, 上限]。").path(&format!("/{key}")))?;
        let fs = args.get("sample_rate_hz").and_then(|v| v.as_f64());
        if key == "cutoff_hz" && fs.is_none() {
            return Err(OpError::new("E.VALIDATION.OPTION_CONFLICT", "cutoff_hz 需要 sample_rate_hz 才能换算成数字频率。", "给出采样率（Hz），或改用 cutoff_normalized。").path("/sample_rate_hz").remedy(ask_user("sample_rate", "采样率是多少 Hz？")));
        }
        if key == "cutoff_normalized" && fs.is_some() {
            return Err(OpError::new("E.VALIDATION.OPTION_CONFLICT", "sample_rate_hz 与 cutoff_normalized 一起给出没有意义。", "删掉 sample_rate_hz，或改用 cutoff_hz。").path("/sample_rate_hz").remedy(modify_input("drop_fs", "删除 sample_rate_hz", "medium", true, json!([{"op": "remove", "path": "/sample_rate_hz"}]))));
        }
        let kind = match args.get("type").and_then(|v| v.as_str()) {
            Some("high") => Kind::High,
            Some("bandpass") => Kind::BandPass,
            Some("bandstop") => Kind::BandStop,
            Some(_) => Kind::Low,
            None => {
                if raw.len() == 2 {
                    Kind::BandPass
                } else {
                    Kind::Low
                }
            }
        };
        let want = if kind.two_edges() { 2 } else { 1 };
        if raw.len() != want {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("{key} 有 {} 个值；该类型要 {want} 个（低通/高通一个，带通/带阻 [下限, 上限]）。", raw.len()), "按滤波器类型给出截止频率。").path(&format!("/{key}")));
        }
        if raw.iter().any(|v| !(*v > 0.0) || !v.is_finite()) || (want == 2 && !(raw[0] < raw[1])) {
            return Err(OpError::new("E.VALIDATION.RANGE", format!("{key} = {raw:?}：截止频率必须为正，带通/带阻要求下限 < 上限。"), "检查截止频率。").path(&format!("/{key}")));
        }
        let edges: Vec<f64> = if key == "cutoff_hz" { raw.iter().map(|f| f / (fs.unwrap() / 2.0)).collect() } else { raw.clone() };
        if let Some(&bad) = edges.iter().find(|v| **v >= 1.0) {
            let detail = if key == "cutoff_hz" { format!("{} Hz ≥ Nyquist {} Hz", bad * fs.unwrap() / 2.0, fs.unwrap() / 2.0) } else { format!("Wn = {bad} ≥ 1") };
            return Err(OpError::new("E.DOMAIN.ABOVE_NYQUIST", format!("截止频率达到或超过 Nyquist 频率：{detail}。"), "数字滤波器的截止频率必须低于采样率的一半；检查采样率，或 Wn 是否误用了 Hz / rad/sample。").path(&format!("/{key}")).remedy(ask_user("cutoff_units", "截止频率与采样率是否写对了单位？")));
        }

        let mut order = order0;
        if kind.needs_type_i() && order % 2 == 1 {
            order += 1;
            warnings.push(Warning::new("W.VALIDATION.ORDER_INCREMENTED", format!("奇数阶的高通/带阻是 Type II，Nyquist 处响应为 0，不能做该类型；已把阶数从 {order0} 加 1 到 {order}。")).path("/order").details(json!({"requested_order": order0, "used_order": order})));
        }

        let win = match args.get("window") {
            None => WinSpec::Named(WindowKind::Hamming, parse_symmetry(args, Symmetry::Symmetric)?),
            Some(Value::String(s)) => {
                let kind_w = WindowKind::parse(s).ok_or_else(|| OpError::new("E.VALIDATION.SCHEMA", format!("window = {s} 不是本版本提供的窗名字（rectangular、hann、hamming、blackman、bartlett；以及别名 hanning、rectwin、boxcar）。"), "换一个名字，或传入自定义窗向量。").path("/window"))?;
                WinSpec::Named(kind_w, parse_symmetry(args, Symmetry::Symmetric)?)
            }
            Some(v) => {
                if args.get("window_symmetry").is_some() {
                    return Err(OpError::new("E.VALIDATION.OPTION_CONFLICT", "给出窗向量时按原样使用，不能再写 window_symmetry。", "删掉 window_symmetry，或改用窗的名字。").path("/window_symmetry").remedy(modify_input("drop_sym", "删除 window_symmetry", "medium", true, json!([{"op": "remove", "path": "/window_symmetry"}]))));
                }
                let w = parse_custom_window(v)?;
                if w.len() != order + 1 {
                    return Err(OpError::new("E.VALIDATION.SHAPE", format!("窗向量长度是 {}，与系数个数 {}（阶数 {order}）不一致。", w.len(), order + 1), if order != order0 { "奇数阶高通/带阻会把阶数加 1，窗向量的长度必须等于加 1 之后的系数个数。" } else { "窗向量长度必须等于 order + 1。" }).path("/window"));
                }
                WinSpec::Custom(w)
            }
        };
        let scale = args.get("scale").and_then(|v| v.as_bool()).unwrap_or(true);
        Ok((In { order, kind, edges, win, scale }, warnings))
    }

    fn execute(&self, i: In, _ctx: &ExecCtx) -> Result<Output, OpError> {
        let n = i.order;
        let w = match &i.win {
            WinSpec::Named(kind, sym) => window(*kind, n + 1, *sym),
            WinSpec::Custom(v) => v.clone(),
        };
        let mut b: Vec<f64> = ideal(n, i.kind, &i.edges).into_iter().zip(&w).map(|(h, ww)| h * ww).collect();
        if i.scale {
            let omega0 = match i.kind {
                Kind::Low | Kind::BandStop => 0.0,
                Kind::High => std::f64::consts::PI,
                Kind::BandPass => std::f64::consts::PI * (i.edges[0] + i.edges[1]) / 2.0,
            };
            let g = freq_resp_abs(&b, omega0);
            if !(g > 0.0) || !g.is_finite() {
                return Err(OpError::new("E.NUMERICAL.NO_CONVERGENCE", format!("代表频率处 |H| = {g}，无法把通带幅值归一到 1。"), "检查截止频率与窗；或设 scale = false。").path("/scale"));
            }
            for v in &mut b {
                *v /= g;
            }
        }
        let g0 = {
            let omega0 = match i.kind {
                Kind::Low | Kind::BandStop => 0.0,
                Kind::High => std::f64::consts::PI,
                Kind::BandPass => std::f64::consts::PI * (i.edges[0] + i.edges[1]) / 2.0,
            };
            freq_resp_abs(&b, omega0)
        };
        let pal = palindrome_dev(&b);
        let expect_sym = match &i.win {
            WinSpec::Named(_, Symmetry::Symmetric) => true,
            WinSpec::Named(_, Symmetry::Periodic) => false,
            WinSpec::Custom(_) => pal <= 16.0 * ULP,
        };
        let linear_phase = if expect_sym {
            json!(pal <= 16.0 * ULP)
        } else {
            Value::Null
        };
        let passband_gain = if i.scale { json!((g0 - 1.0).abs() <= 16.0 * ULP) } else { Value::Null };
        let finite = b.iter().all(|v| v.is_finite());
        let (win_name, win_sym) = match &i.win {
            WinSpec::Named(k, s) => (k.name(), Some(*s)),
            WinSpec::Custom(_) => ("custom", None),
        };
        let cutoff = if i.edges.len() == 1 { json!(num(i.edges[0])) } else { json!([num(i.edges[0]), num(i.edges[1])]) };
        let result = json!({
            "b": b.iter().map(|&v| num(v)).collect::<Vec<_>>(),
            "order": n,
            "type": i.kind.name(),
            "window": win_name,
            "window_symmetry": match win_sym { Some(Symmetry::Symmetric) => json!("symmetric"), Some(Symmetry::Periodic) => json!("periodic"), None => Value::Null },
            "scaled": i.scale,
            "cutoff_normalized": cutoff
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"passband_gain_abs": num((g0 - 1.0).abs()), "linear_phase_dev": num(pal),
                         "definition": "passband_gain_abs = ||H(e^{jω₀})| − 1|；linear_phase_dev = max_k |b[k]−b[n−k]| / max(1, |b|)"},
            "condition": {"order": n, "taps": n + 1},
            "error_estimate": {"b_rel": num(16.0 * ULP), "basis": "窗函数公式与 sinc 都是闭式；缩放是一次复数 Horner 求和后相除"},
            "checks": {"all_finite": finite, "linear_phase": linear_phase, "passband_gain": passband_gain},
            "accuracy_grade": "A",
            "credentials": Value::Null,
            "derived": {"window": win_name, "scale": i.scale}
        });
        Ok(Output { result, trust, warnings: Vec::new() })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;

    fn call(args: Value) -> Value {
        Fir1::new().call(&args, &HostCtx::default())
    }

    #[test]
    fn lowpass_default_hamming_scales_at_dc() {
        let e = call(json!({"order": 10, "cutoff_normalized": 0.4}));
        assert_eq!(e["status"], "ok", "{e}");
        assert_eq!(e["result"]["window"], "hamming");
        assert_eq!(e["result"]["window_symmetry"], "symmetric");
        assert_eq!(e["result"]["type"], "low");
        assert_eq!(e["result"]["order"], 10);
        let b: Vec<f64> = e["result"]["b"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        assert_eq!(b.len(), 11);
        let dc: f64 = b.iter().sum();
        assert!((dc - 1.0).abs() < 1e-14, "dc={dc}");
        assert_eq!(e["trust"]["checks"]["linear_phase"], true);
        assert_eq!(e["trust"]["checks"]["passband_gain"], true);
    }

    #[test]
    fn odd_highpass_increments_order() {
        let e = call(json!({"order": 5, "type": "high", "cutoff_normalized": 0.4}));
        assert_eq!(e["status"], "ok_with_warnings", "{e}");
        assert_eq!(e["result"]["order"], 6);
        assert_eq!(e["warnings"][0]["code"], "W.VALIDATION.ORDER_INCREMENTED");
        let b: Vec<f64> = e["result"]["b"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect();
        assert_eq!(b.len(), 7);
        let nyq: f64 = b.iter().enumerate().map(|(k, v)| v * if k % 2 == 0 { 1.0 } else { -1.0 }).sum();
        assert!((nyq.abs() - 1.0).abs() < 1e-12, "nyq={nyq}");
    }

    #[test]
    fn odd_highpass_short_window_is_shape() {
        let e = call(json!({"order": 5, "type": "high", "cutoff_normalized": 0.4, "window": [1, 1, 1, 1, 1, 1]}));
        assert_eq!(e["error"]["code"], "E.VALIDATION.SHAPE", "{e}");
    }

    #[test]
    fn above_nyquist() {
        let e = call(json!({"order": 10, "cutoff_normalized": 1.0}));
        assert_eq!(e["error"]["code"], "E.DOMAIN.ABOVE_NYQUIST", "{e}");
    }

    #[test]
    fn custom_window_rejects_symmetry_field() {
        let e = call(json!({"order": 2, "cutoff_normalized": 0.4, "window": [1.0, 1.0, 1.0], "window_symmetry": "symmetric"}));
        assert_eq!(e["error"]["code"], "E.VALIDATION.OPTION_CONFLICT", "{e}");
    }
}
