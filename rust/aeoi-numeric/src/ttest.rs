//! stats.test.ttest — Student t tests (MATLAB ttest one-sample / paired, ttest2 two-sample), spec 10.80 (v0.4.51).
//!
//! Author's decisions (2026-12-13): as MATLAB — one-sample and paired (ttest), two-sample with equal variances
//! by default or Welch (ttest2 'Vartype','unequal'); tail both / right / left; outputs h, p, ci, tstat, df, sd;
//! NaN ignored (paired: the pair). Means and variances: aeoi-core::kernels::stats (compensated, two-pass);
//! t probabilities and quantiles: aeoi-core::kernels::dist (RI-1).
use aeoi_core::error::{modify_input, OpError, Warning};
use aeoi_core::kernels::dist::{t_pair, t_two_sided, t_upper_quantile};
use aeoi_core::kernels::stats::{mean, variance};
use aeoi_core::matrix::{parse_array, Array, Elems};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Ttest, "stats.test.ttest");

#[derive(Clone, Copy, PartialEq)]
enum Test {
    One,
    Paired,
    Two,
}
#[derive(Clone, Copy, PartialEq)]
enum Tail {
    Both,
    Right,
    Left,
}

pub struct In {
    test: Test,
    x: Vec<f64>,
    y: Vec<f64>,
    m: f64,
    alpha: f64,
    tail: Tail,
    unequal: bool,
}

fn vec1(v: &Value, path: &str, host: &HostCtx) -> Result<Vec<f64>, OpError> {
    match parse_array(v, path, host, true)? {
        Array::Dense(d) => {
            if d.shape.len() != 1 {
                return Err(OpError::new("E.VALIDATION.SHAPE", format!("{path} 的 shape 是 {:?}；要求一维样本 [n]。", d.shape), "把样本展成一维向量。").path(&format!("{path}/shape")));
            }
            let data: Vec<f64> = match &d.data {
                Elems::F64(x) => x.clone(),
                Elems::I64(x) => x.iter().map(|&t| t as f64).collect(),
                _ => return Err(OpError::new("E.VALIDATION.DTYPE", format!("{path} 需要实数。"), "转成 f64。").path(&format!("{path}/dtype"))),
            };
            if let Some(k) = data.iter().position(|t| t.is_infinite()) {
                return Err(OpError::new("E.VALIDATION.NON_FINITE", format!("{path}[{k}] 是 ±Inf；NaN 表示缺失（被忽略），Inf 没有意义。"), "修正或删除这个观测。").path(&format!("{path}/data/{k}")));
            }
            Ok(data)
        }
        Array::Sparse(_) => Err(OpError::new("E.VALIDATION.SHAPE", format!("{path} 不接受稀疏编码。"), "用稠密向量。").path(path)),
    }
}

fn conflict(field: &str, test: &str, why: &str) -> OpError {
    OpError::new("E.VALIDATION.OPTION_CONFLICT", why.to_string(), format!("删掉 {field}，或换一种检验。"))
        .path(&format!("/{field}"))
        .detail("conflicting_fields", json!(["test", field]))
        .detail("mode", json!(test))
        .detail("mode_given", json!(true))
        .remedy(modify_input(&format!("remove_{field}"), &format!("删除 {field}"), "medium", true, json!([{"op": "remove", "path": format!("/{field}")}])))
}

impl Operator for Ttest {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let x = vec1(&args["x"], "/x", host)?;
        let y = match args.get("y") {
            Some(v) => vec1(v, "/y", host)?,
            None => Vec::new(),
        };
        let has_y = args.get("y").is_some();
        // TT-1: default test follows MATLAB ttest(x) / ttest(x, y)
        let test = match args.get("test").and_then(|v| v.as_str()) {
            Some("two_sample") => Test::Two,
            Some("paired") => Test::Paired,
            Some(_) => Test::One,
            None => if has_y { Test::Paired } else { Test::One },
        };
        let tname = match test { Test::One => "one_sample", Test::Paired => "paired", Test::Two => "two_sample" };
        if test != Test::One && !has_y {
            return Err(OpError::new("E.VALIDATION.SCHEMA", format!("{tname} 检验需要第二个样本 y。"), "给出 y，或改用 test = one_sample。").path("/y"));
        }
        if test == Test::One && has_y {
            return Err(conflict("y", tname, "单样本检验不用 y；要比较两个样本，用 test = paired（成对）或 two_sample（独立）。"));
        }
        if test == Test::Two && args.get("m").is_some() {
            return Err(conflict("m", tname, "两样本检验的原假设是两均值相等（同 MATLAB ttest2），没有 m。"));
        }
        if test != Test::Two && args.get("vartype").is_some() {
            return Err(conflict("vartype", tname, "vartype（等方差 / Welch）只用于 two_sample。"));
        }
        if test == Test::Paired && x.len() != y.len() {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("成对检验要求 x 与 y 等长，现在是 {} 与 {}。", x.len(), y.len()), "检查配对；两组独立样本用 test = two_sample。").path("/y")
                .remedy(modify_input("two_sample", "改为独立两样本检验（结论的含义不同）", "low", true, json!([{"op": "add", "path": "/test", "value": "two_sample"}]))));
        }
        let tail = match args.get("tail").and_then(|v| v.as_str()) {
            Some("right") => Tail::Right,
            Some("left") => Tail::Left,
            _ => Tail::Both,
        };
        let (xs, ys): (Vec<f64>, Vec<f64>) = match test {
            Test::Paired => x.iter().zip(&y).filter(|(a, b)| !a.is_nan() && !b.is_nan()).map(|(a, b)| (*a, *b)).unzip(),
            _ => (x.iter().copied().filter(|v| !v.is_nan()).collect(), y.iter().copied().filter(|v| !v.is_nan()).collect()),
        };
        let need = |n: usize, path: &str, k: usize| -> Result<(), OpError> {
            if n < k {
                Err(OpError::new("E.VALIDATION.SHAPE", format!("去掉 NaN 后 {path} 只有 {n} 个观测；至少要 {k} 个才能估计方差。"), "补充观测。").path(path).detail("n", json!(n)))
            } else {
                Ok(())
            }
        };
        let unequal = args.get("vartype").and_then(|v| v.as_str()) == Some("unequal");
        match test {
            Test::Two => {
                need(xs.len(), "/x", if unequal { 2 } else { 1 })?;
                need(ys.len(), "/y", if unequal { 2 } else { 1 })?;
                if xs.len() + ys.len() < 3 {
                    need(xs.len() + ys.len(), "/x", 3)?;
                }
            }
            _ => need(xs.len(), "/x", 2)?,
        }
        Ok((In { test, x: xs, y: ys, m: args.get("m").and_then(|v| v.as_f64()).unwrap_or(0.0), alpha: args.get("alpha").and_then(|v| v.as_f64()).unwrap_or(0.05), tail, unequal }, Vec::new()))
    }

    fn execute(&self, i: In, _ctx: &ExecCtx) -> Result<Output, OpError> {
        // estimate, its standard error, degrees of freedom, the sd output, the null value
        let (est, se, df, sd, null, counts) = match i.test {
            Test::One | Test::Paired => {
                let d: Vec<f64> = if i.test == Test::Paired { i.x.iter().zip(&i.y).map(|(a, b)| a - b).collect() } else { i.x.clone() };
                let n = d.len() as f64;
                let s = variance(&d, true).sqrt();
                (mean(&d), s / n.sqrt(), n - 1.0, json!(num(s)), i.m, json!([d.len()]))
            }
            Test::Two => {
                let (nx, ny) = (i.x.len() as f64, i.y.len() as f64);
                let (vx, vy) = (if nx > 1.0 { variance(&i.x, true) } else { 0.0 }, if ny > 1.0 { variance(&i.y, true) } else { 0.0 });
                let est = mean(&i.x) - mean(&i.y);
                if i.unequal {
                    let (a, b) = (vx / nx, vy / ny);
                    let se2 = a + b;
                    let df = se2 * se2 / (a * a / (nx - 1.0) + b * b / (ny - 1.0));
                    (est, se2.sqrt(), df, json!([num(vx.sqrt()), num(vy.sqrt())]), 0.0, json!([i.x.len(), i.y.len()]))
                } else {
                    let df = nx + ny - 2.0;
                    let sp = (((nx - 1.0) * vx + (ny - 1.0) * vy) / df).sqrt();
                    (est, sp * (1.0 / nx + 1.0 / ny).sqrt(), df, json!(num(sp)), 0.0, json!([i.x.len(), i.y.len()]))
                }
            }
        };
        let t = (est - null) / se;
        let p = match i.tail {
            Tail::Both => t_two_sided(t, df),
            Tail::Right => t_pair(t, df).1,
            Tail::Left => t_pair(t, df).0,
        };
        // TT-4: the interval is for the mean (one-sample) or the mean difference, not for est − null
        let (lo, hi) = match i.tail {
            Tail::Both => {
                let c = t_upper_quantile(i.alpha / 2.0, df);
                (est - c * se, est + c * se)
            }
            Tail::Right => (est - t_upper_quantile(i.alpha, df) * se, f64::INFINITY),
            Tail::Left => (f64::NEG_INFINITY, est + t_upper_quantile(i.alpha, df) * se),
        };
        let mut warnings = Vec::new();
        if se == 0.0 {
            warnings.push(Warning::new("W.DOMAIN.ZERO_VARIANCE", "样本方差为 0（所有值相同）：t 统计量为 ±Inf 或 NaN，检验没有意义。").path("/x"));
        }
        let h = if p.is_nan() { Value::Null } else { json!(p <= i.alpha) };
        // TT-5: p and ci, computed through different functions (tail probability vs quantile), must agree
        let decision = if p.is_nan() || !lo.is_finite() && !hi.is_finite() {
            Value::Null
        } else {
            let outside = null < lo || null > hi;
            let near = (p - i.alpha).abs() <= 1e-10 * i.alpha;
            json!(near || outside == (p <= i.alpha))
        };
        let tn = match i.test { Test::One => "one_sample", Test::Paired => "paired", Test::Two => "two_sample" };
        let result = json!({
            "h": h,
            "p": num(p),
            "ci": [num(lo), num(hi)],
            "tstat": num(t),
            "df": num(df),
            "sd": sd,
            "estimate": num(est),
            "null_value": num(null),
            "n": counts,
            "test": tn,
            "tail": match i.tail { Tail::Both => "both", Tail::Right => "right", Tail::Left => "left" },
            "alpha": i.alpha,
            "vartype": if i.test == Test::Two { json!(if i.unequal { "unequal" } else { "equal" }) } else { Value::Null },
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": Value::Null,
            "condition": Value::Null,
            "error_estimate": {"basis": "无先验界：p 由不完全 Beta 函数直接计算（保持尾部相对精度），区间端点用 zeroin 解 t 分位数；golden 上的相对误差见 profile 10.80"},
            "checks": {"all_finite": est.is_finite() && se.is_finite(), "decision_consistent": decision},
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"standard_error": num(se), "model": "样本独立、来自正态总体（Welch 不要求等方差）"}
        });
        Ok(Output { result, trust, warnings })
    }
}
