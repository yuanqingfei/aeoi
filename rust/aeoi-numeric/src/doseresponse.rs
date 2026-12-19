//! stats.doseresponse.bmd — continuous dose-response / benchmark-dose analysis (spec 10.97, v0.5.3).
//!
//! Fits the eight EPA BMDS continuous models (Lin, Poly2, Power, Hill, Exp2–Exp5) by normal
//! constant-variance maximum likelihood through `kernels::bmd` (which uses the shared lsq kernel,
//! RI-1), tests lack of fit against the saturated-mean constant-variance model, selects the
//! smallest AIC among LOF-passing models, and computes the BMD and one-sided profile-likelihood
//! BMDL/BMDU at the BMR target. Failures that fastbmdR silently turns into 9999 / NA are explicit
//! statuses, warnings, or error codes here.
use aeoi_core::error::{ask_user, OpError, Warning};
use aeoi_core::kernels::bmd::{self, BmdData, BmrKind, BmrSpec, Model, ALL_MODELS};
use aeoi_core::kernels::dist::norm_pair;
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Bmd, "stats.doseresponse.bmd");

#[derive(Clone, Copy, PartialEq, Eq)]
enum Dir {
    Auto,
    Increasing,
    Decreasing,
}

pub struct In {
    models: Vec<Model>,
    sign: f64,
    direction: &'static str,
    direction_source: &'static str,
    bmr: BmrSpec,
    lof_threshold: f64,
    confidence: f64,
    max_iter: usize,
    data: BmdData,
}

fn bad(code: &str, msg: impl Into<String>, fix: impl Into<String>, path: &str) -> OpError {
    OpError::new(code, msg, fix).path(path)
}

fn num_array(args: &Value, key: &str, path: &str) -> Result<Vec<f64>, OpError> {
    let arr = args.get(key).and_then(|v| v.as_array()).ok_or_else(|| bad("E.VALIDATION.SCHEMA", format!("{key} 要是数组。"), "按 schema 给出数组。", path))?;
    let mut out = Vec::with_capacity(arr.len());
    for (i, v) in arr.iter().enumerate() {
        match v.as_f64() {
            Some(x) if x.is_finite() => out.push(x),
            Some(_) => return Err(bad("E.VALIDATION.NON_FINITE", format!("{key}[{i}] 非有限。"), "修正数据。", &format!("{path}/{i}"))),
            None => return Err(bad("E.VALIDATION.SCHEMA", format!("{key}[{i}] 要是有限数。"), "修正数据。", &format!("{path}/{i}"))),
        }
    }
    Ok(out)
}

fn sample_mean_sd(x: &[f64]) -> (f64, f64) {
    let n = x.len() as f64;
    let m = x.iter().sum::<f64>() / n;
    if x.len() < 2 {
        return (m, 0.0);
    }
    let ss = x.iter().map(|v| (v - m) * (v - m)).sum::<f64>();
    (m, (ss / (n - 1.0)).sqrt())
}

fn auto_direction(dose: &[f64], mean: &[f64], n: &[f64]) -> f64 {
    let sw: f64 = n.iter().sum();
    let dw: f64 = dose.iter().zip(n).map(|(d, w)| d * w).sum::<f64>() / sw;
    let yw: f64 = mean.iter().zip(n).map(|(y, w)| y * w).sum::<f64>() / sw;
    let mut sxy = 0.0;
    let mut sxx = 0.0;
    for i in 0..dose.len() {
        sxy += n[i] * (dose[i] - dw) * (mean[i] - yw);
        sxx += n[i] * (dose[i] - dw) * (dose[i] - dw);
    }
    if sxx > 0.0 && sxy >= 0.0 { 1.0 } else if sxx > 0.0 { -1.0 } else { 1.0 }
}

fn direction_name(sign: f64) -> &'static str {
    if sign >= 0.0 { "increasing" } else { "decreasing" }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::{DynOperator, HostCtx};
    use serde_json::json;

    #[test]
    fn lin_relative_bmd() {
        let e = Bmd::new().call(&json!({
            "dose": [0.0, 1.0, 2.0, 3.0], "n": [5, 5, 5, 5],
            "mean": [1.0, 2.0, 3.0, 4.0], "sd": [0.2, 0.2, 0.2, 0.2],
            "models": ["Lin"], "bmr": {"type": "relative", "value": 0.1}
        }), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        assert_eq!(e["result"]["selected_model"], "Lin", "{e}");
        assert!((e["result"]["bmd"].as_f64().unwrap() - 0.1).abs() < 1e-12, "{e}");
        assert!((e["result"]["bmr"]["target"].as_f64().unwrap() - 1.1).abs() < 1e-12, "{e}");
        assert_eq!(e["trust"]["checks"]["lof_pass"], true, "{e}");
    }

    #[test]
    fn relative_std_dev_and_point_targets() {
        let base = json!({"dose": [0.0, 1.0, 2.0, 3.0], "n": [5, 5, 5, 5], "mean": [1.0, 2.0, 3.0, 4.0], "sd": [0.2, 0.2, 0.2, 0.2], "models": ["Lin"]});
        for (ty, val, want) in [("absolute", 0.5, 0.5), ("std_dev", 1.0, 0.2), ("point", 2.5, 1.5)] {
            let mut q = base.clone();
            q["bmr"] = json!({"type": ty, "value": val});
            let e = Bmd::new().call(&q, &HostCtx::default());
            assert_eq!(e["status"], "ok", "{ty}: {e}");
            assert!((e["result"]["bmd"].as_f64().unwrap() - want).abs() < 1e-10, "{ty}: {e}");
        }
    }

    #[test]
    fn quantile_requires_raw_control() {
        let e = Bmd::new().call(&json!({"dose": [0.0, 1.0, 2.0, 3.0], "n": [5, 5, 5, 5], "mean": [1.0, 2.0, 3.0, 4.0], "sd": [0.2, 0.2, 0.2, 0.2], "models": ["Lin"], "bmr": {"type": "control_quantile", "value": 1.0}}), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.VALIDATION.OPTION_CONFLICT", "{e}");
        let e = Bmd::new().call(&json!({"dose": [0.0, 1.0, 2.0, 3.0], "response": [[0.8, 1.0, 1.2], [1.8, 2.0, 2.2], [2.8, 3.0, 3.2], [3.8, 4.0, 4.2]], "models": ["Lin"], "bmr": {"type": "control_quantile", "value": 1.0}}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        assert_eq!(e["result"]["selected_model"], "Lin", "{e}");
    }

    #[test]
    fn flat_and_lof_failures_are_explicit() {
        // A saturating Exp4 model (asymptote 1.05) cannot reach the relative +10% target 1.1.
        let mean: Vec<f64> = [0.0_f64, 0.5, 1.0, 2.0, 4.0].iter().map(|&d| 1.05 - 0.05 * (-0.5_f64 * d).exp()).collect();
        let e = Bmd::new().call(&json!({"dose": [0.0, 0.5, 1.0, 2.0, 4.0], "n": [8, 8, 8, 8, 8], "mean": mean, "sd": [0.01, 0.01, 0.01, 0.01, 0.01], "models": ["Exp4"], "bmr": {"type": "relative", "value": 0.1}}), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.DOMAIN.BMD_NOT_FOUND", "{e}");
        let e = Bmd::new().call(&json!({"dose": [0.0, 1.0, 2.0], "n": [5, 5, 5], "mean": [1.0, 3.0, 2.0], "sd": [0.01, 0.01, 0.01], "models": ["Lin"]}), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.DOMAIN.NO_ADEQUATE_MODEL", "{e}");
    }

    #[test]
    fn out_of_range_warns() {
        let e = Bmd::new().call(&json!({"dose": [0.0, 1.0, 2.0, 3.0], "n": [5, 5, 5, 5], "mean": [1.0, 2.0, 3.0, 4.0], "sd": [0.2, 0.2, 0.2, 0.2], "models": ["Lin"], "bmr": {"type": "absolute", "value": 5.0}}), &HostCtx::default());
        assert_eq!(e["status"], "ok_with_warnings", "{e}");
        assert!(e["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.DOMAIN.BMD_OUTSIDE_DOSE_RANGE"), "{e}");
        assert_eq!(e["result"]["bmd_within_observed_range"], false, "{e}");
    }
}

fn parse_bmr(args: &Value, data: &BmdData) -> Result<BmrSpec, OpError> {
    let default = json!({"type": "std_dev", "value": 1.0});
    let obj = args.get("bmr").unwrap_or(&default);
    let map = obj.as_object().ok_or_else(|| bad("E.VALIDATION.SCHEMA", "bmr 要是对象 {type, value}。", "按 schema 给出 bmr。", "/bmr"))?;
    let ty = map.get("type").and_then(|v| v.as_str()).ok_or_else(|| bad("E.VALIDATION.SCHEMA", "bmr.type 缺失。", "给出 BMR 类型。", "/bmr/type"))?;
    let kind = BmrKind::from_name(ty).ok_or_else(|| {
        bad("E.VALIDATION.SCHEMA", format!("未知 BMR 类型 '{ty}'。"), "用 relative / absolute / std_dev / point / sample_mean / model_mean / control_quantile。", "/bmr/type")
    })?;
    let value = match map.get("value").and_then(|v| v.as_f64()) {
        Some(v) if v.is_finite() => v,
        Some(_) => return Err(bad("E.VALIDATION.NON_FINITE", "bmr.value 非有限。", "给出有限数。", "/bmr/value")),
        None => kind.default_value().ok_or_else(|| {
            bad("E.VALIDATION.RANGE", format!("BMR 类型 {ty} 必须给出 bmr.value。"), "给出目标响应或变化量。", "/bmr/value")
                .remedy(ask_user("bmr_value", "这个终点的 BMR（目标响应/变化量/标准差倍数）取多少？"))
        })?,
    };
    if kind != BmrKind::Point && value <= 0.0 {
        return Err(bad("E.VALIDATION.RANGE", format!("BMR 类型 {ty} 的 value 必须 > 0（实际 {value}）。"), "给出正数；0 变化没有正 BMD。", "/bmr/value"));
    }
    if kind.needs_raw_control() && data.control_obs.is_none() {
        return Err(bad(
            "E.VALIDATION.OPTION_CONFLICT",
            "control_quantile 需要对照组的个体观测值来算经验分位数；汇总数据（mean/sd/n）没有原始对照值。",
            "改传 response 个体观测，或改用 std_dev / sample_mean / model_mean。",
            "/bmr/type",
        ).remedy(ask_user("bmr_type", "对照组没有原始观测：用 std_dev（对照 SD）还是改传个体数据？")));
    }
    Ok(BmrSpec { kind, value })
}

impl Operator for Bmd {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, _host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let warnings: Vec<Warning> = Vec::new();
        let lim_groups = self.meta.manifest["limits"]["max_groups"].as_u64().unwrap_or(60) as usize;
        let lim_total = self.meta.manifest["limits"]["max_observations"].as_u64().unwrap_or(100_000) as usize;
        let dose = num_array(args, "dose", "/dose")?;
        let g = dose.len();
        if g < 3 {
            return Err(bad("E.DOMAIN.INSUFFICIENT_DATA", format!("只有 {g} 个剂量组；至少需要 3 组（1 个对照 + 2 个剂量）。"), "增加剂量组。", "/dose"));
        }
        if g > lim_groups {
            return Err(bad("E.RESOURCE.INPUT_TOO_LARGE", format!("{g} 个剂量组超过上限 {lim_groups}。"), "合并高剂量组或分批分析。", "/dose"));
        }
        for i in 0..g {
            if dose[i] < 0.0 {
                return Err(bad("E.VALIDATION.RANGE", format!("dose[{i}] = {} 为负。", dose[i]), "剂量必须非负。", &format!("/dose/{i}")));
            }
            if i > 0 && dose[i] <= dose[i - 1] {
                return Err(bad("E.VALIDATION.RANGE", "dose 必须严格递增。", "按升序给出剂量组，且不能重复。", &format!("/dose/{i}")));
            }
        }
        if dose[0] != 0.0 {
            return Err(bad("E.VALIDATION.RANGE", "第一个剂量组必须是对照 dose[0] = 0。", "把对照放在最前面。", "/dose/0"));
        }
        let has_response = args.get("response").is_some();
        let has_summary = args.get("mean").is_some() || args.get("sd").is_some() || args.get("n").is_some();
        if has_response && has_summary {
            return Err(bad("E.VALIDATION.OPTION_CONFLICT", "response 与 mean/sd/n 不能同时给出。", "二选一：个体观测 response，或汇总 mean/sd/n。", "/response"));
        }
        if !has_response && !has_summary {
            return Err(bad("E.VALIDATION.SCHEMA", "缺少数据：要给出 response，或 mean/sd/n。", "按 schema 给出其中一种。", "/dose"));
        }
        let data = if has_response {
            let arr = args.get("response").and_then(|v| v.as_array()).ok_or_else(|| bad("E.VALIDATION.SCHEMA", "response 要是数组的数组。", "按剂量组给出观测。", "/response"))?;
            if arr.len() != g {
                return Err(bad("E.VALIDATION.SHAPE", format!("response 有 {} 组、dose 有 {g} 组。", arr.len()), "每组剂量给一个 response 数组。", "/response"));
            }
            let mut n = Vec::with_capacity(g);
            let mut mean = Vec::with_capacity(g);
            let mut sd = Vec::with_capacity(g);
            let mut total = 0usize;
            for i in 0..g {
                let row = arr[i].as_array().ok_or_else(|| bad("E.VALIDATION.SCHEMA", format!("response[{i}] 要是数组。"), "每组剂量给一个 response 数组。", &format!("/response/{i}")))?;
                if row.is_empty() {
                    return Err(bad("E.VALIDATION.SHAPE", format!("response[{i}] 是空的。"), "每组至少给一个观测。", &format!("/response/{i}")));
                }
                let mut xs = Vec::with_capacity(row.len());
                for (k, v) in row.iter().enumerate() {
                    match v.as_f64() {
                        Some(x) if x.is_finite() => xs.push(x),
                        _ => return Err(bad("E.VALIDATION.SCHEMA", format!("response[{i}][{k}] 要是有限数。"), "修正观测。", &format!("/response/{i}/{k}"))),
                    }
                }
                total += xs.len();
                if total > lim_total {
                    return Err(bad("E.RESOURCE.INPUT_TOO_LARGE", format!("总观测数超过上限 {lim_total}。"), "分批分析。", "/response"));
                }
                let (m, s) = sample_mean_sd(&xs);
                n.push(xs.len() as f64);
                mean.push(m);
                sd.push(s);
            }
            let control = args.get("response").and_then(|v| v.as_array()).and_then(|a| a[0].as_array()).map(|r| r.iter().filter_map(|v| v.as_f64()).collect::<Vec<_>>());
            BmdData { dose: dose.clone(), n, mean, sd, control_obs: control }
        } else {
            let n = num_array(args, "n", "/n")?;
            let mean = num_array(args, "mean", "/mean")?;
            let sd = num_array(args, "sd", "/sd")?;
            if n.len() != g || mean.len() != g || sd.len() != g {
                return Err(bad("E.VALIDATION.SHAPE", format!("n/mean/sd 的长度必须都等于剂量组数 {g}。"), "按组对齐。", "/n"));
            }
            let mut total = 0.0;
            for i in 0..g {
                if n[i] < 1.0 || n[i].fract() != 0.0 {
                    return Err(bad("E.VALIDATION.RANGE", format!("n[{i}] = {} 不是正整数。", n[i]), "每组样本量给正整数。", &format!("/n/{i}")));
                }
                if sd[i] < 0.0 {
                    return Err(bad("E.VALIDATION.RANGE", format!("sd[{i}] = {} 为负。", sd[i]), "标准差必须非负。", &format!("/sd/{i}")));
                }
                if n[i] == 1.0 && sd[i] != 0.0 {
                    return Err(bad("E.VALIDATION.OPTION_CONFLICT", format!("n[{i}] = 1 时 sd[{i}] 必须为 0（单个观测没有样本标准差）。"), "把该组 sd 改为 0。", &format!("/sd/{i}")));
                }
                total += n[i];
            }
            if total > lim_total as f64 {
                return Err(bad("E.RESOURCE.INPUT_TOO_LARGE", format!("总样本量 {total} 超过上限 {lim_total}。"), "分批分析。", "/n"));
            }
            BmdData { dose: dose.clone(), n, mean, sd, control_obs: None }
        };
        if data.within_ss() <= 0.0 {
            return Err(bad(
                "E.DOMAIN.INSUFFICIENT_DATA",
                "组内方差为 0：没有任何组同时满足 n ≥ 2 且 sd > 0，无法估计方差 / 做 lack-of-fit 检验。",
                "每组给至少 2 个重复观测（或 n ≥ 2 且 sd > 0），或改用能提供重复的原始数据。",
                "/sd",
            ));
        }
        let bmr = parse_bmr(args, &data)?;
        let raw_direction = match args.get("direction").and_then(|v| v.as_str()).unwrap_or("auto") {
            "auto" => Dir::Auto,
            "increasing" => Dir::Increasing,
            "decreasing" => Dir::Decreasing,
            other => return Err(bad("E.VALIDATION.SCHEMA", format!("direction 未知：{other}。"), "用 auto / increasing / decreasing。", "/direction")),
        };
        let (sign, source) = match raw_direction {
            Dir::Auto => (auto_direction(&data.dose, &data.mean, &data.n), "auto"),
            Dir::Increasing => (1.0, "supplied"),
            Dir::Decreasing => (-1.0, "supplied"),
        };
        let mut models: Vec<Model> = Vec::new();
        if let Some(v) = args.get("models") {
            let arr = v.as_array().ok_or_else(|| bad("E.VALIDATION.SCHEMA", "models 要是数组。", "用模型名数组。", "/models"))?;
            if arr.is_empty() {
                return Err(bad("E.VALIDATION.SHAPE", "models 是空的。", "至少给一个模型。", "/models"));
            }
            if arr.len() > bmd::MAX_MODELS {
                return Err(bad("E.VALIDATION.SHAPE", "models 超过 8 个。", "最多列 8 个候选模型。", "/models"));
            }
            for (i, s) in arr.iter().enumerate() {
                let name = s.as_str().ok_or_else(|| bad("E.VALIDATION.SCHEMA", "models 的元素要是字符串。", "用模型名。", &format!("/models/{i}")))?;
                let m = Model::from_name(name).ok_or_else(|| bad("E.VALIDATION.SCHEMA", format!("未知模型 '{name}'。"), "用 Lin/Poly2/Power/Hill/Exp2/Exp3/Exp4/Exp5。", &format!("/models/{i}")))?;
                if models.contains(&m) {
                    return Err(bad("E.VALIDATION.SCHEMA", format!("模型 {name} 重复。"), "每个模型只列一次。", &format!("/models/{i}")));
                }
                models.push(m);
            }
        } else {
            models = ALL_MODELS.to_vec();
        }
        let lof_threshold = match args.get("lof_threshold") {
            None => 0.1,
            Some(v) => v.as_f64().ok_or_else(|| bad("E.VALIDATION.SCHEMA", "lof_threshold 要是数。", "给出 [0,1) 内的阈值。", "/lof_threshold"))?,
        };
        if !(0.0..1.0).contains(&lof_threshold) || !lof_threshold.is_finite() {
            return Err(bad("E.VALIDATION.RANGE", format!("lof_threshold = {lof_threshold} 不在 [0,1) 内。"), "默认 0.1；越小越容易通过 LOF。", "/lof_threshold"));
        }
        let confidence = match args.get("confidence_level") {
            None => 0.95,
            Some(v) => v.as_f64().ok_or_else(|| bad("E.VALIDATION.SCHEMA", "confidence_level 要是数。", "给出 (0.5,1) 内的置信水平。", "/confidence_level"))?,
        };
        if !(confidence > 0.5 && confidence < 1.0) {
            return Err(bad("E.VALIDATION.RANGE", format!("confidence_level = {confidence} 不在 (0.5, 1) 内。"), "单侧置信水平，缺省 0.95。", "/confidence_level"));
        }
        let max_iter = self.meta.manifest["limits"]["max_iterations"].as_u64().unwrap_or(400) as usize;
        Ok((In { models, sign, direction: direction_name(sign), direction_source: source, bmr, lof_threshold, confidence, max_iter, data }, warnings))
    }

    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let data = &i.data;
        let sign = i.sign;
        let mut warnings: Vec<Warning> = Vec::new();
        let mut rows: Vec<Value> = Vec::new();
        let mut fits: Vec<Option<bmd::ModelFit>> = Vec::new();
        let mut impacts: Vec<Option<f64>> = Vec::new();
        let mut bmds: Vec<Option<f64>> = Vec::new();
        let mut statuses: Vec<&'static str> = Vec::new();
        for (mi, &model) in i.models.iter().enumerate() {
            let fit = match bmd::fit_model(model, sign, data, i.max_iter, &|| ctx.check())? {
                Some(f) => f,
                None => {
                    let reason = if model.requires_positive() && data.mean.iter().any(|&v| v <= 0.0) { "requires_positive_means" } else { "no_convergence" };
                    warnings.push(Warning::new("W.DOMAIN.MODEL_FAILED", format!("模型 {} 拟合失败（{reason}）。", model.name())).path(&format!("/models/{mi}")).details(json!({"model": model.name(), "reason": reason})));
                    rows.push(json!({"name": model.name(), "status": if reason == "requires_positive_means" { "not_applicable" } else { "failed" }, "reason": reason, "lof_pass": false}));
                    fits.push(None);
                    impacts.push(None);
                    bmds.push(None);
                    statuses.push(if reason == "requires_positive_means" { "not_applicable" } else { "failed" });
                    continue;
                }
            };
            let target = bmd::bmr_target(i.bmr.kind, i.bmr.value, &fit, sign, data);
            let root = match target {
                Ok(t) => bmd::bmd_root(fit.model, sign, &fit.params, t, data),
                Err(_) => None,
            };
            let lof_pass = fit.lof_pvalue.map(|p| p > i.lof_threshold).unwrap_or(false);
            let mut row = json!({
                "name": fit.model.name(),
                "status": "fitted",
                "parameters": fit.params.iter().enumerate().map(|(k, v)| (fit.model.param_names()[k].to_string(), num(*v))).collect::<serde_json::Map<String, Value>>(),
                "n_parameters": fit.model.mean_params(),
                "aic_parameters": fit.model.mean_params() + 1,
                "sse": num(fit.sse),
                "sigma2": num(fit.sigma2),
                "log_likelihood": num(fit.log_likelihood),
                "aic": num(fit.aic),
                "lof_chi2": fit.lof_chi2.map(num).unwrap_or(Value::Null),
                "lof_df": fit.lof_df.map(|d| json!(d)).unwrap_or(Value::Null),
                "lof_pvalue": fit.lof_pvalue.map(num).unwrap_or(Value::Null),
                "lof_pass": lof_pass,
                "on_bound": fit.on_bound,
                "iterations": fit.iterations,
                "bmr_target": target.ok().map(num).unwrap_or(Value::Null),
                "bmd": root.map(num).unwrap_or(Value::Null),
                "bmdl": Value::Null,
                "bmdu": Value::Null,
            });
            if root.is_none() {
                row["status"] = json!("no_bmd");
                row["reason"] = json!(if target.is_err() { "bmr_target_undefined" } else { "bmd_not_found" });
                warnings.push(Warning::new("W.DOMAIN.BMD_NOT_FOUND", format!("模型 {} 拟合成功，但在正剂量上没有达到 BMR 目标的根。", fit.model.name())).path(&format!("/models/{mi}")).details(json!({"model": fit.model.name()})));
            }
            if lof_pass && root.is_some() {
                // eligible for model selection
            }
            rows.push(row);
            fits.push(Some(fit));
            impacts.push(target.ok());
            bmds.push(root);
            statuses.push(if root.is_some() { "fitted" } else { "no_bmd" });
        }
        let eligible: Vec<usize> = (0..i.models.len())
            .filter(|&k| fits[k].is_some() && fits[k].as_ref().map(|f| f.lof_pvalue.map(|p| p > i.lof_threshold).unwrap_or(false)).unwrap_or(false))
            .collect();
        if eligible.is_empty() {
            let any_fit = fits.iter().any(|f| f.is_some());
            let code = if any_fit { "E.DOMAIN.NO_ADEQUATE_MODEL" } else { "E.NUMERICAL.NO_CONVERGENCE" };
            let msg = if any_fit {
                format!("没有模型通过 lack-of-fit 门限（p > {}）；没有可入选的模型。", i.lof_threshold)
            } else {
                "所有候选模型的非线性拟合都没有收敛。".to_string()
            };
            return Err(OpError::new(code, msg, "检查剂量-反应形状、组内方差与初值；可放宽 lof_threshold、换模型或增加剂量组。")
                .path("/models")
                .detail("lof_threshold", json!(i.lof_threshold))
                .detail("models", json!(rows))
                .remedy(ask_user("bmd_model", "没有模型通过 LOF：放宽 LOF 门限、换候选模型，还是检查数据？")));
        }
        let canonical = |m: Model| ALL_MODELS.iter().position(|&x| x == m).unwrap_or(99);
        let selected = *eligible
            .iter()
            .min_by(|&&a, &&b| {
                let fa = fits[a].as_ref().unwrap();
                let fb = fits[b].as_ref().unwrap();
                fa.aic.partial_cmp(&fb.aic).unwrap_or(std::cmp::Ordering::Equal)
                    .then_with(|| fa.model.mean_params().cmp(&fb.model.mean_params()))
                    .then_with(|| canonical(fa.model).cmp(&canonical(fb.model)))
            })
            .unwrap();
        let fit = fits[selected].as_ref().unwrap();
        let bmd = match bmds[selected] {
            Some(v) => v,
            None => {
                return Err(OpError::new(
                    "E.DOMAIN.BMD_NOT_FOUND",
                    format!("按 AIC 选中的模型 {} 在正剂量上没有达到 BMR 目标的根。", fit.model.name()),
                    "换一个模型 / 改变 BMR 定义（如 relative 或 absolute）/ 检查数据趋势；不要用 9999 或外推假根。",
                )
                .path("/bmd")
                .detail("selected_model", json!(fit.model.name()))
                .detail("bmr", json!({"type": i.bmr.kind.name(), "value": num(i.bmr.value)}))
                .detail("models", json!(rows))
                .remedy(ask_user("bmr", "选中的模型在正剂量上达不到 BMR：换模型、换 BMR 定义，还是检查剂量范围？")));
            }
        };
        let target = impacts[selected].unwrap();
        let residual_sd = bmd::residual_sd(fit);
        let profile_bmr = match i.bmr.kind {
            BmrKind::Point | BmrKind::ControlQuantile | BmrKind::SampleMean => bmd::ProfileBmr::FixedTarget(target),
            BmrKind::Relative => bmd::ProfileBmr::Relative(i.bmr.value),
            BmrKind::Absolute => bmd::ProfileBmr::FixedShift(sign * i.bmr.value),
            BmrKind::StdDev => bmd::ProfileBmr::FixedShift(sign * i.bmr.value * data.sd[0]),
            BmrKind::ModelMean => bmd::ProfileBmr::FixedShift(sign * i.bmr.value * residual_sd.unwrap()),
        };
        let (bmdl, bmdu) = bmd::profile_interval(fit, sign, data, profile_bmr, bmd, i.confidence, &|| ctx.check())?;
        if bmdl.is_none() {
            warnings.push(Warning::new("W.DOMAIN.BMDL_NOT_BRACKETED", "BMDL 的 profile likelihood 没有找到下根；bmdl 返回 null。").path("/bmdl").details(json!({"selected_model": fit.model.name()})));
        }
        if bmdu.is_none() {
            warnings.push(Warning::new("W.DOMAIN.BMDL_NOT_BRACKETED", "BMDU 的 profile likelihood 没有找到上根；bmdu 返回 null。").path("/bmdu").details(json!({"selected_model": fit.model.name()})));
        }
        let maxdose = data.max_dose();
        let within = bmd <= maxdose * (1.0 + 1e-12);
        if !within {
            warnings.push(Warning::new("W.DOMAIN.BMD_OUTSIDE_DOSE_RANGE", format!("BMD = {bmd} 超出观测最高剂量 {maxdose}；外推结果需谨慎。")).path("/bmd").details(json!({"bmd": num(bmd), "max_dose": num(maxdose)})));
        }
        if !fit.on_bound.is_empty() {
            warnings.push(Warning::new("W.DOMAIN.PARAMETER_ON_BOUND", format!("选中的模型 {} 有参数落在约束边界：{}。", fit.model.name(), fit.on_bound.join(", "))).path(&format!("/models/{selected}")).details(json!({"model": fit.model.name(), "on_bound": fit.on_bound})));
        }
        // Fill the selected row's interval and the top-level BMR echo.
        let m0 = bmd::model_eval(fit.model, sign, &fit.params, 0.0);
        let (sd_source, sd_used): (Value, Value) = match i.bmr.kind {
            BmrKind::StdDev => (json!("control"), num(data.sd[0])),
            BmrKind::SampleMean | BmrKind::ModelMean => (json!("residual"), residual_sd.map(num).unwrap_or(Value::Null)),
            _ => (Value::Null, Value::Null),
        };
        let quantile_probability: Value = if i.bmr.kind == BmrKind::ControlQuantile {
            let z = i.bmr.value.abs();
            let phi = norm_pair(z).0;
            num(if sign > 0.0 { phi } else { 1.0 - phi })
        } else {
            Value::Null
        };
        let definition = match i.bmr.kind {
            BmrKind::Relative => "|m(BMD) − m(0)| / |m(0)| = BMRF",
            BmrKind::Absolute => "|m(BMD) − m(0)| = BMRF",
            BmrKind::StdDev => "|m(BMD) − m(0)| = BMRF · SD(control group)",
            BmrKind::Point => "m(BMD) = BMRF (specified response point)",
            BmrKind::SampleMean => "|m(BMD) − mean(control observations)| = BMRF · residual SD",
            BmrKind::ModelMean => "|m(BMD) − m(0)| = BMRF · residual SD",
            BmrKind::ControlQuantile => "m(BMD) = empirical control quantile at p = Φ(±BMRF) (R type 7)",
        };
        let base = match i.bmr.kind {
            BmrKind::SampleMean => data.mean[0],
            BmrKind::ControlQuantile => {
                let raw = data.control_obs.as_ref().unwrap();
                let mut s = raw.clone();
                s.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
                let z = i.bmr.value.abs();
                let phi = norm_pair(z).0;
                let p = if sign > 0.0 { phi } else { 1.0 - phi };
                bmd::quantile_type7(&s, p)
            }
            _ => m0,
        };
        let bmr_echo = json!({
            "type": i.bmr.kind.name(),
            "value": num(i.bmr.value),
            "definition": definition,
            "direction": i.direction,
            "base": num(base),
            "target": num(target),
            "model_control": num(m0),
            "observed_control_mean": num(data.mean[0]),
            "sd_source": sd_source,
            "sd_used": sd_used,
            "residual_sd": residual_sd.map(num).unwrap_or(Value::Null),
            "quantile_probability": quantile_probability,
        });
        // insert interval into selected row
        if let Some(obj) = rows[selected].as_object_mut() {
            obj.insert("bmdl".into(), bmdl.map(num).unwrap_or(Value::Null));
            obj.insert("bmdu".into(), bmdu.map(num).unwrap_or(Value::Null));
        }
        let eligible_names: Vec<&str> = eligible.iter().map(|&k| i.models[k].name()).collect();
        let selected_name = fit.model.name();
        let lof_pass = fit.lof_pvalue.map(|p| p > i.lof_threshold).unwrap_or(false);
        let selection_consistent = eligible.iter().all(|&k| {
            let f = fits[k].as_ref().unwrap();
            if k == selected { true } else { f.aic >= fit.aic }
        });
        let bmd_found = bmd.is_finite() && bmd > 0.0;
        let all_finite = bmd.is_finite()
            && bmdl.map(|v| v.is_finite()).unwrap_or(true)
            && bmdu.map(|v| v.is_finite()).unwrap_or(true)
            && rows.iter().all(|r| {
                ["sse", "sigma2", "log_likelihood", "aic", "bmd"]
                    .iter()
                    .all(|k| r.get(*k).map(|v| v.is_null() || v.as_f64().map(|x| x.is_finite()).unwrap_or(true)).unwrap_or(true))
            });
        let bmdl_ok = bmdl.map(|v| v <= bmd * (1.0 + 1e-9) + 1e-12).unwrap_or(false);
        let bmdu_ok = bmdu.map(|v| v >= bmd * (1.0 - 1e-9) - 1e-12).unwrap_or(false);
        let profile_bracketed = bmdl.is_some() && bmdu.is_some();
        let z_c = bmd::norm_inv(i.confidence);
        let result = json!({
            "direction": i.direction,
            "direction_source": i.direction_source,
            "bmr": bmr_echo,
            "models": rows,
            "selected_model": selected_name,
            "selection": {
                "criterion": "minimum AIC among converged models with LOF p-value > lof_threshold and a positive BMD",
                "lof_threshold": num(i.lof_threshold),
                "eligible_models": eligible_names,
                "aic_counts_all_parameters": true,
                "aic_parameters_definition": "mean parameters + 1 constant-variance parameter (all counted, including parameters on bounds)",
                "tie_break": "fewer mean parameters, then canonical order Lin, Poly2, Power, Hill, Exp2, Exp3, Exp4, Exp5",
            },
            "bmd": num(bmd),
            "bmdl": bmdl.map(num).unwrap_or(Value::Null),
            "bmdu": bmdu.map(num).unwrap_or(Value::Null),
            "bmd_within_observed_range": within,
            "confidence_level": num(i.confidence),
            "bmdl_bmdu_definition": format!("one-sided {}% profile likelihood: 2·(LL_max − LL_profile(b)) = z_c², z_c = Φ⁻¹({}); BMDS convention", i.confidence * 100.0, i.confidence),
            "profile": {
                "ll_max": num(fit.log_likelihood),
                "z_c": num(z_c),
                "chi2_threshold": num(z_c * z_c),
                "ll_threshold": num(fit.log_likelihood - 0.5 * z_c * z_c),
                "bmdl_at_zero": bmdl.map(|v| v == 0.0).unwrap_or(false),
                "bmdu_bracketed": bmdu.is_some(),
            },
        });
        // A compact residual summary in trust (not an output field).
        let trust = json!({
            "convergence": {"applicable": true, "converged": true, "iterations": fit.iterations, "criterion": "shared LM kernel; scaled projected gradient / η_s ≤ 1e-10; selected model AIC minimal among eligible"},
            "residual": {"lof_pvalue": fit.lof_pvalue.map(num).unwrap_or(Value::Null), "lof_df": fit.lof_df.map(|d| json!(d)).unwrap_or(Value::Null), "lof_chi2": fit.lof_chi2.map(num).unwrap_or(Value::Null), "definition": "LOF: 2·(LL_saturated-mean-constant-variance − LL_fitted) ~ χ²_{G−p_mean}; a p-value can be null when G ≤ p_mean"},
            "checks": {
                "bmd_found": bmd_found,
                "lof_pass": lof_pass,
                "selection_consistent": selection_consistent,
                "bmdl_leq_bmd": bmdl_ok,
                "bmd_leq_bmdu": bmdu_ok,
                "profile_bracketed": profile_bracketed,
                "bmd_within_observed_range": within,
                "all_finite": all_finite,
            },
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "error_estimate": {"applicable": true, "note": "BMDL/BMDU are one-sided profile-likelihood bounds at the requested confidence level; BMD is the restricted-model MLE root"},
            "derived": {"method": "normal constant-variance MLE (restricted BMDS models) + LOF χ² + AIC + profile-likelihood BMDL/BMDU", "kernel": "kernels::bmd (lsq kernel)", "aic_counts_all_parameters": true}
        });
        Ok(Output { result, trust, warnings })
    }
}
