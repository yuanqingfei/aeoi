//! signal.measure.findpeaks (spec 10.67), v0.4.43.
//!
//! Local maxima of a sampled signal with MATLAB findpeaks' filters (MinPeakHeight, Threshold,
//! MinPeakProminence, MinPeakDistance, NPeaks, SortStr) and per-peak prominence and width
//! (WidthReference halfprom / halfheight). Author's decisions (2026-12-02): the peak definition is MATLAB's
//! (strictly above both neighbours after collapsing equal runs; a plateau is reported at its first sample;
//! ends and samples next to NaN are never peaks; NaN separates segments). The computation is in
//! aeoi_core::kernels::peaks; this module validates, applies the filters in MATLAB's order and checks.
use aeoi_core::error::{modify_input, OpError, Warning};
use aeoi_core::kernels::peaks;
use aeoi_core::matrix::{parse_array, Array, Elems};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Findpeaks, "signal.measure.findpeaks");

const MAX_N: usize = 1_000_000;

#[derive(Clone, Copy, PartialEq)]
enum Loc {
    Index,
    X,
    Seconds,
}

pub struct InP {
    y: Vec<f64>,
    x: Vec<f64>,
    loc: Loc,
    min_h: f64,
    threshold: f64,
    min_prom: f64,
    min_dist: f64,
    npeaks: Option<usize>,
    sort: String,
    halfheight: bool,
}

pub(crate) fn real_vec(v: &Value, path: &str, host: &HostCtx, allow_nan: bool) -> Result<(Vec<f64>, Vec<usize>), OpError> {
    match parse_array(v, path, host, allow_nan)? {
        Array::Dense(d) => {
            let data = match &d.data {
                Elems::F64(x) => x.clone(),
                Elems::I64(x) => x.iter().map(|&t| t as f64).collect(),
                _ => return Err(OpError::new("E.VALIDATION.DTYPE", format!("{path} 需要实数（f64 或 i64）。"), "把它转成 f64。").path(&format!("{path}/dtype"))),
            };
            Ok((data, d.shape.clone()))
        }
        Array::Sparse(_) => Err(OpError::new("E.VALIDATION.SHAPE", format!("{path} 不接受稀疏编码。"), "用稠密向量。").path(path)),
    }
}

fn f64v(d: &[f64]) -> Value {
    json!({"dtype": "f64", "shape": [d.len()], "data": d.iter().map(|v| num(*v)).collect::<Vec<_>>()})
}

impl Operator for Findpeaks {
    type Input = InP;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(InP, Vec<Warning>), OpError> {
        let (y, ys) = real_vec(&args["y"], "/y", host, true)?;
        let n = match ys.as_slice() {
            [n] if *n >= 1 => *n,
            [1, n] | [n, 1] if *n >= 1 => {
                return Err(OpError::new("E.VALIDATION.SHAPE", format!("y 的 shape 是 {ys:?}；findpeaks 只接受一维向量 [n]。"), "把 y 写成 shape [n]。").path("/y/shape")
                    .remedy(modify_input("flatten", "把 shape 改成一维", "high", false, json!([{"op": "replace", "path": "/y/shape", "value": [*n]}]))))
            }
            _ => return Err(OpError::new("E.VALIDATION.SHAPE", format!("y 的 shape 是 {ys:?}；要求非空一维向量 [n]。"), "多通道数据请逐通道调用。").path("/y/shape")),
        };
        if n > MAX_N {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("y 有 {n} 个点，上限是 {MAX_N}。"), "分段处理，或先降采样。").path("/y"));
        }
        if let Some(k) = y.iter().position(|v| v.is_infinite()) {
            return Err(OpError::new("E.VALIDATION.NON_FINITE", format!("y[{k}] 是 {}；findpeaks 接受 NaN（缺失值，把信号分段），不接受 ±Inf。", y[k]), "把 Inf 换成实际的有限值，或换成 NaN 表示缺失。").path(&format!("/y/data/{k}")));
        }
        let has_x = args.get("x").is_some();
        let has_fs = args.get("sample_rate_hz").is_some();
        if has_x && has_fs {
            return Err(OpError::new("E.VALIDATION.OPTION_CONFLICT", "同时给出了 x 和 sample_rate_hz；只给一种。", "用 x（每个点的位置）或 sample_rate_hz（等间距采样），不要同时给。").path("/sample_rate_hz")
                .detail("conflicting_fields", json!(["x", "sample_rate_hz"]))
                .remedy(modify_input("drop_rate", "删除 sample_rate_hz，只用 x", "medium", true, json!([{"op": "remove", "path": "/sample_rate_hz"}]))));
        }
        let (x, loc) = if has_x {
            let (x, xs) = real_vec(&args["x"], "/x", host, false)?;
            if xs.len() != 1 || x.len() != n {
                return Err(OpError::new("E.VALIDATION.SHAPE", format!("x 有 {} 个点，y 有 {n} 个。", x.len()), "x 与 y 等长。").path("/x/shape"));
            }
            if let Some(k) = (0..n.saturating_sub(1)).find(|&k| x[k + 1] <= x[k]) {
                return Err(OpError::new("E.VALIDATION.GRID", format!("x 不是严格递增：x[{k}] = {}，x[{}] = {}。", x[k], k + 1, x[k + 1]), "x 必须严格递增（与 MATLAB findpeaks(y, x) 相同）。").path(&format!("/x/data/{}", k + 1)));
            }
            (x, Loc::X)
        } else if has_fs {
            let fs = args["sample_rate_hz"].as_f64().unwrap_or(f64::NAN);
            // t_k = k / fs (MATLAB: (0:N−1)/Fs); one rounding per sample.
            ((0..n).map(|k| k as f64 / fs).collect(), Loc::Seconds)
        } else {
            ((0..n).map(|k| k as f64).collect(), Loc::Index)
        };
        let g = |k: &str, d: f64| args.get(k).and_then(|v| v.as_f64()).unwrap_or(d);
        let npeaks = args.get("npeaks").and_then(|v| v.as_u64()).map(|v| v as usize);
        Ok((
            InP {
                y,
                x,
                loc,
                min_h: g("min_peak_height", f64::NEG_INFINITY),
                threshold: g("threshold", 0.0),
                min_prom: g("min_peak_prominence", 0.0),
                min_dist: g("min_peak_distance", 0.0),
                npeaks,
                sort: args.get("sort").and_then(|v| v.as_str()).unwrap_or("none").to_string(),
                halfheight: args.get("width_reference").and_then(|v| v.as_str()) == Some("halfheight"),
            },
            Vec::new(),
        ))
    }
    fn execute(&self, i: InP, _ctx: &ExecCtx) -> Result<Output, OpError> {
        let y = &i.y;
        let x = &i.x;
        let n = y.len();
        // FP-2 candidates.
        let cand = peaks::local_maxima(y);
        // FP-3 height (strict) and threshold (≥), on all candidates. Half height has no width for y ≤ 0.
        let min_h_eff = if i.halfheight { i.min_h.max(0.0) } else { i.min_h };
        let mut pk: Vec<usize> = cand
            .iter()
            .cloned()
            .filter(|&p| y[p] > min_h_eff)
            .filter(|&p| y[p] - y[p - 1].max(y[p + 1]) >= i.threshold)
            .collect();
        // FP-4 / FP-5 prominence against every sample of the signal (not only surviving peaks).
        let bs = peaks::bases(y, &pk);
        let mut prom: Vec<f64> = pk.iter().zip(&bs).map(|(&p, b)| peaks::prominence(y[p], b)).collect();
        let keep: Vec<bool> = prom.iter().map(|&q| q >= i.min_prom).collect();
        let mut bs2 = Vec::new();
        let mut pk2 = Vec::new();
        let mut prom2 = Vec::new();
        for k in 0..pk.len() {
            if keep[k] {
                pk2.push(pk[k]);
                bs2.push(bs[k]);
                prom2.push(prom[k]);
            }
        }
        pk = pk2;
        prom = prom2;
        // FP-6 widths.
        let mut wl = Vec::new();
        let mut wr = Vec::new();
        let mut clip = Vec::new();
        for (k, &p) in pk.iter().enumerate() {
            let base = if i.halfheight { 0.0 } else { bs2[k].0 .0.max(bs2[k].1 .0) };
            let r = 0.5 * (y[p] + base);
            let (l, rr, c) = peaks::width_at(y, x, p, r, &bs2[k]);
            wl.push(l);
            wr.push(rr);
            clip.push(c);
        }
        // FP-7 distance.
        let keep = peaks::separate(y, x, &pk, i.min_dist);
        let mut sel: Vec<usize> = (0..pk.len()).filter(|&k| keep[k]).collect();
        // FP-8 order and count.
        match i.sort.as_str() {
            "descend" => sel.sort_by(|&a, &b| y[pk[b]].partial_cmp(&y[pk[a]]).unwrap()),
            "ascend" => sel.sort_by(|&a, &b| y[pk[a]].partial_cmp(&y[pk[b]]).unwrap()),
            _ => {}
        }
        if let Some(m) = i.npeaks {
            sel.truncate(m);
        }
        let idx: Vec<usize> = sel.iter().map(|&k| pk[k]).collect();
        let vals: Vec<f64> = idx.iter().map(|&p| y[p]).collect();
        let proms: Vec<f64> = sel.iter().map(|&k| prom[k]).collect();
        let widths: Vec<f64> = sel.iter().map(|&k| wr[k] - wl[k]).collect();
        let bounds: Vec<f64> = sel.iter().flat_map(|&k| [wl[k], wr[k]]).collect();
        let clipped: Vec<bool> = sel.iter().map(|&k| clip[k]).collect();

        // Post-conditions, re-derived from the definitions (not from the kernel's intermediate state).
        let is_peak = |p: usize| -> bool {
            if p == 0 || p + 1 >= n || y[p].is_nan() || !(y[p - 1] < y[p]) {
                return false;
            }
            let mut j = p + 1;
            while j < n && y[j] == y[p] {
                j += 1;
            }
            j < n && y[j] < y[p]
        };
        let local_ok = idx.iter().all(|&p| is_peak(p));
        let mut filters_ok = sel.iter().all(|&k| {
            let p = pk[k];
            y[p] > min_h_eff && y[p] - y[p - 1].max(y[p + 1]) >= i.threshold && prom[k] >= i.min_prom && prom[k] > 0.0
        });
        if i.min_dist > 0.0 {
            for a in 0..idx.len() {
                for b in a + 1..idx.len() {
                    if (x[idx[a]] - x[idx[b]]).abs() <= i.min_dist {
                        filters_ok = false;
                    }
                }
            }
        }
        let widths_ok = sel.iter().all(|&k| {
            let p = pk[k];
            wl[k].is_finite() && wr[k].is_finite() && wl[k] <= x[p] && x[p] <= wr[k]
        });
        let n_clipped = clipped.iter().filter(|&&c| c).count();
        let mut warnings = Vec::new();
        if n_clipped > 0 {
            warnings.push(Warning::new("W.ACCURACY.WIDTH_CLIPPED", format!("{n_clipped} 个峰在半高处没有与信号相交（信号在到达更高的峰或端点之前没有降到半高）；这些峰的宽度量到基点为止（FP-6），偏小。"))
                .path("/width_clipped")
                .details(json!({"count": n_clipped})));
        }
        let location_unit = match i.loc {
            Loc::Index => "sample_index",
            Loc::X => "x",
            Loc::Seconds => "s",
        };
        let locations = if i.loc == Loc::Index { Value::Null } else { f64v(&idx.iter().map(|&p| x[p]).collect::<Vec<_>>()) };
        let result = json!({
            "peaks": f64v(&vals),
            "indices": idx,
            "locations": locations,
            "location_unit": location_unit,
            "prominences": f64v(&proms),
            "widths": f64v(&widths),
            "width_bounds": {"dtype": "f64", "shape": [sel.len(), 2], "data": bounds.iter().map(|v| num(*v)).collect::<Vec<_>>()},
            "width_clipped": clipped,
            "width_reference": if i.halfheight { "halfheight" } else { "halfprom" },
            "sort": i.sort,
            "min_peak_height_effective": num(min_h_eff),
            "n_local_maxima": cand.len()
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"applicable": false},
            "condition": {"applicable": false},
            "error_estimate": {
                "applicable": false,
                "note": "峰的位置与高度直接取自数据（精确）；prominence 是一次减法（至多一次舍入）；宽度端点由线性插值得到（FP-6，几次舍入，相对位置坐标的尺度）。它们与数据背后连续信号的峰之差取决于采样，算子无法估计"
            },
            "checks": {"peaks_are_local_maxima": local_ok, "filters_satisfied": filters_ok, "widths_bracket_peaks": widths_ok},
            "accuracy_grade": "A",
            "credentials": Value::Null,
            "derived": {"n_after_height_threshold": bs.len(), "n_after_prominence": pk.len(), "n_after_distance": keep.iter().filter(|&&k| k).count()}
        });
        Ok(Output { result, trust, warnings })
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
    fn basic_and_filters() {
        let y = v(&[0.0, 2.0, 0.0, 3.0, 0.0, 1.0, 0.0]);
        let e = Findpeaks::new().call(&json!({"y": y}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        assert_eq!(e["result"]["indices"], json!([1, 3, 5]));
        assert_eq!(e["result"]["prominences"]["data"], json!([2.0, 3.0, 1.0]));
        let e = Findpeaks::new().call(&json!({"y": y, "min_peak_distance": 2, "sort": "descend"}), &HostCtx::default());
        assert_eq!(e["result"]["indices"], json!([3]), "{e}");
        let e = Findpeaks::new().call(&json!({"y": y, "min_peak_height": 1.0}), &HostCtx::default());
        assert_eq!(e["result"]["indices"], json!([1, 3]));
        assert_eq!(e["trust"]["checks"]["filters_satisfied"], true);
    }
    #[test]
    fn nan_and_inf() {
        let e = Findpeaks::new().call(&json!({"y": {"dtype": "f64", "shape": [5], "data": [0.0, 2.0, "NaN", 3.0, 1.0]}}), &HostCtx::default());
        assert_eq!(e["result"]["indices"], json!([]), "{e}");
        let e = Findpeaks::new().call(&json!({"y": {"dtype": "f64", "shape": [6], "data": [0.0, 2.0, 1.0, "NaN", 3.0, 1.0]}}), &HostCtx::default());
        assert_eq!(e["result"]["indices"], json!([1]), "{e}");
        let e = Findpeaks::new().call(&json!({"y": {"dtype": "f64", "shape": [3], "data": [0.0, "Inf", 1.0]}}), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.VALIDATION.NON_FINITE", "{e}");
    }
}
