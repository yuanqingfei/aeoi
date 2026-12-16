//! signal.rate.decimate — MATLAB's default decimation (spec 10.94, v0.4.65).
//!
//! Default filter (author's decision, 2026-12-16): Chebyshev type I, order 8, passband ripple
//! 0.05 dB, normalised cutoff 0.8/r; zero-phase filtering with signal.filter.filtfilt (MATLAB
//! odd extension, nfact = 3·2L = 24 for the four second-order sections), then keep every r-th
//! sample. No FIR / order options, no r = 1 shortcut; x is [n] or [k, n] (rows are channels).
//! The filter design is aeoi_core::kernels::iir; the zero-phase pass reuses the signal.filter.filtfilt
//! operator (same sos loop, edge handling and residual checks; RI-1).
use crate::zerophase::Filtfilt;
use aeoi_core::error::{OpError, Warning};
use aeoi_core::kernels::iir::{cheb1ap, design, zpk2sos, Band};
use aeoi_core::matrix::{parse_array, Array, Elems};
use aeoi_core::{num, DynOperator, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Decimate, "signal.rate.decimate");

pub const ORDER: usize = 8;
pub const RIPPLE_DB: f64 = 0.05;

pub struct In {
    rows: Vec<Vec<f64>>,
    one_d: bool,
    n: usize,
    r: usize,
}

fn dense_rows(d: &aeoi_core::matrix::Dense) -> Result<(Vec<Vec<f64>>, bool), OpError> {
    if d.shape.is_empty() || d.shape.len() > 2 {
        return Err(OpError::new("E.VALIDATION.SHAPE", format!("x 的维数是 {}；decimate 接受 [n] 或 [k, n]（每行一个通道）。", d.shape.len()), "把数据整理成每行一个通道。").path("/x/shape"));
    }
    let (k, n) = if d.shape.len() == 1 { (1, d.shape[0]) } else { (d.shape[0], d.shape[1]) };
    if k == 0 || n == 0 {
        return Err(OpError::new("E.VALIDATION.SHAPE", "x 是空的。", "至少给出一个采样。").path("/x/shape"));
    }
    let (re, im) = match &d.data {
        Elems::F64(v) => (v.clone(), None),
        Elems::I64(v) => (v.iter().map(|&t| t as f64).collect::<Vec<f64>>(), None),
        Elems::C128(v) => (v.iter().map(|c| c.re).collect::<Vec<f64>>(), Some(v.iter().map(|c| c.im).collect::<Vec<f64>>())),
        Elems::Bool(_) => return Err(OpError::new("E.VALIDATION.DTYPE", "x 的 dtype 是 bool，decimate 需要实数。", "转成 f64。").path("/x/dtype")),
    };
    if im.is_some() {
        return Err(OpError::new("E.VALIDATION.DTYPE", "decimate 当前只接受实信号（f64 / i64）。", "把实部、虚部分开抽取，或改用 signal.filter.filtfilt。").path("/x/dtype"));
    }
    if let Some(pos) = re.iter().position(|t| !t.is_finite()) {
        return Err(OpError::new("E.VALIDATION.NON_FINITE", format!("x 的第 {pos} 个元素不是有限数。"), "滤波会把 NaN / Inf 扩散到附近的输出；先处理缺失值。").path(&format!("/x/data/{pos}")));
    }
    let rows = (0..k).map(|i| re[i * n..(i + 1) * n].to_vec()).collect::<Vec<_>>();
    Ok((rows, d.shape.len() == 1))
}

impl Operator for Decimate {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let (rows, one_d) = match parse_array(&args["x"], "/x", host, false)? {
            Array::Dense(d) => dense_rows(&d)?,
            Array::Sparse(_) => return Err(OpError::new("E.VALIDATION.SHAPE", "x 不接受稀疏编码。", "用稠密数组。").path("/x")),
        };
        let n = rows[0].len();
        let max_samples = self.meta.manifest["limits"]["max_samples"].as_u64().unwrap_or(10_000_000) as usize;
        let max_r = self.meta.manifest["limits"]["max_r"].as_u64().unwrap_or(100_000) as usize;
        if n * rows.len() > max_samples {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("x 共有 {} 个采样，上限 {max_samples}。", n * rows.len()), "分段抽取或减少通道数。").path("/x"));
        }
        let rv = args["r"].as_f64().unwrap_or(f64::NAN);
        if !rv.is_finite() || rv.fract() != 0.0 || rv < 2.0 || rv > max_r as f64 {
            return Err(OpError::new("E.VALIDATION.RANGE", format!("r = {} 不是 2 到 {max_r} 之间的整数。", args["r"]), "抽样因子 r 是正整数；本算子支持 r ≥ 2（r = 1 不做抽取）。").path("/r"));
        }
        let nfact = 3 * 2 * (ORDER / 2); // four second-order sections, MATLAB filtfilt's 3·2L
        if n <= nfact {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("信号只有 {n} 个采样，必须多于零相位滤波的延拓长度 nfact = {nfact}（3·2L，L = {ORDER}/2 节，同 MATLAB filtfilt）。"), "加长信号；抽取因子 r 与 nfact 无关。").path("/x/shape").detail("min_length", json!(nfact + 1)));
        }
        Ok((In { rows, one_d, n, r: rv as usize }, Vec::new()))
    }
    fn estimate(&self, inp: &In) -> Option<Value> {
        let work = inp.rows.len() as f64 * inp.n as f64 * (ORDER as f64) * 2.0;
        Some(json!({"input_length": inp.n, "output_length": (inp.n + inp.r - 1) / inp.r, "channels": inp.rows.len(), "flops_estimate": work}))
    }
    fn execute(&self, inp: In, _ctx: &ExecCtx) -> Result<Output, OpError> {
        let r = inp.r;
        let cutoff = 0.8 / r as f64;
        let proto = cheb1ap(ORDER, RIPPLE_DB);
        let f = design(&proto, Band::Low, &[cutoff], false);
        let sos = zpk2sos(&f);
        let nsec = sos.len();
        let sos_json = json!({"dtype": "f64", "shape": [nsec, 6], "data": sos.iter().flatten().map(|v| num(*v)).collect::<Vec<_>>()});
        let x_json = if inp.one_d {
            json!({"dtype": "f64", "shape": [inp.n], "data": inp.rows[0].iter().map(|v| num(*v)).collect::<Vec<_>>()})
        } else {
            json!({"dtype": "f64", "shape": [inp.rows.len(), inp.n], "data": inp.rows.iter().flatten().map(|v| num(*v)).collect::<Vec<_>>()})
        };
        let req = json!({"x": x_json, "sos": sos_json});
        let env = Filtfilt::new().call(&req, &HostCtx::default());
        if env["status"] == "error" {
            let code = env["error"]["code"].as_str().unwrap_or("E.INTERNAL.PANIC");
            let msg = env["error"]["message"].as_str().unwrap_or("filtfilt 子调用失败。");
            let hint = env["error"]["agent_hint"].as_str().unwrap_or("检查输入长度与滤波器。");
            return Err(OpError::new(code, msg.to_string(), hint).path("/x"));
        }
        let mut warnings = Vec::new();
        for w in env["warnings"].as_array().map(|a| a.as_slice()).unwrap_or(&[]) {
            if let Some(code) = w["code"].as_str() {
                warnings.push(Warning::new(code, w["message"].as_str().unwrap_or("").to_string()));
            }
        }
        let y_val = &env["result"]["y"];
        let yarr = match parse_array(y_val, "/x", &HostCtx::default(), false)? {
            Array::Dense(d) => d,
            Array::Sparse(_) => return Err(OpError::new("E.INTERNAL.PANIC", "filtfilt 返回了稀疏输出。", "报告实现缺陷。").path("/y")),
        };
        let yrows: Vec<Vec<f64>> = match &yarr.data {
            Elems::F64(v) => v.chunks_exact(inp.n).map(|c| c.to_vec()).collect(),
            _ => return Err(OpError::new("E.INTERNAL.PANIC", "filtfilt 返回的 y 不是 f64。", "报告实现缺陷。").path("/y")),
        };
        let ly = (inp.n + r - 1) / r;
        let mut out_rows = Vec::with_capacity(yrows.len());
        for row in &yrows {
            let yy: Vec<f64> = row.iter().step_by(r).copied().collect();
            if yy.len() != ly {
                return Err(OpError::new("E.INTERNAL.PANIC", format!("decimate 输出长度 {} 与预期 {ly} 不符。", yy.len()), "报告实现缺陷。").path("/y"));
            }
            out_rows.push(yy);
        }
        let all_finite = out_rows.iter().flatten().all(|v| v.is_finite());
        let length_ok = out_rows.len() == inp.rows.len() && out_rows.iter().all(|row| row.len() == ly);
        let y_out = if inp.one_d {
            json!({"dtype": "f64", "shape": [ly], "data": out_rows[0].iter().map(|v| num(*v)).collect::<Vec<_>>()})
        } else {
            json!({"dtype": "f64", "shape": [out_rows.len(), ly], "data": out_rows.iter().flatten().map(|v| num(*v)).collect::<Vec<_>>()})
        };
        let result = json!({
            "y": y_out, "r": r, "input_length": inp.n, "output_length": ly, "channels": inp.rows.len(),
            "filter_order": ORDER, "passband_ripple_db": num(RIPPLE_DB), "cutoff_normalized": num(cutoff), "filter_form": "sos",
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"filter_form": "sos", "nfact": 3 * 2 * nsec, "definition": "零相位滤波的差分方程残差由 signal.filter.filtfilt 的内部检查（FL-4）承担；本算子只做抽样与长度核对"},
            "condition": {"input_length": inp.n, "output_length": ly, "channels": inp.rows.len(), "r": r, "filter_order": ORDER, "passband_ripple_db": num(RIPPLE_DB), "cutoff_normalized": num(cutoff), "sections": nsec, "definition": "Chebyshev I 低通（8 阶、0.05 dB、归一化截止 0.8/r），零相位 filtfilt（MATLAB 奇对称延拓），再每 r 点取一"},
            "error_estimate": {"basis": "Chebyshev I 8 阶（kernels::iir）+ 两次转置直接 II 型（filtfilt，kernels::filter）；误差由滤波舍入与两端延拓决定；参考实现用 scipy.signal.cheby1 + sosfiltfilt(padlen=24) 交叉核对"},
            "checks": {"all_finite": all_finite, "length_consistent": length_ok},
            "accuracy_grade": "B",
            "credentials": Value::Null
        });
        Ok(Output { result, trust, warnings })
    }
}
