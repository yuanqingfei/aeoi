//! stats.describe.cov (spec 10.72; MATLAB cov and corrcoef) and stats.describe.histcounts (spec 10.73), v0.4.46.
//!
//! Author's decisions (2026-12-10): one operator for cov / corrcoef (`kind`, TG-1); rows are observations and
//! columns variables (MATLAB); NaN handling includenan (default) or omitrows; no p-values in this version;
//! histcounts needs nbins or edges (no "auto" heuristic), last bin closed on the right.
//! Arithmetic in aeoi_core::kernels::stats (covariance via Dot2, correlation, edges, binning) — RI-1.
use aeoi_core::error::{ask_user, modify_input, OpError, Warning};
use aeoi_core::kernels::eig::sym_jacobi;
use aeoi_core::kernels::stats as ks;
use aeoi_core::matrix::{parse_array, Array, Elems};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Cov, "stats.describe.cov");
operator_struct!(Histcounts, "stats.describe.histcounts");

const U: f64 = f64::EPSILON / 2.0;

/// Real array (NaN / ±Inf allowed, R-2 exception as in 10.59) → (values, shape).
fn real_any(v: &Value, path: &str, host: &HostCtx) -> Result<(Vec<f64>, Vec<usize>), OpError> {
    match parse_array(v, path, host, true)? {
        Array::Dense(d) => {
            let data = match &d.data {
                Elems::F64(x) => x.clone(),
                Elems::I64(x) => x.iter().map(|&t| t as f64).collect(),
                _ => return Err(OpError::new("E.VALIDATION.DTYPE", format!("{path} 需要实数（f64 或 i64）。"), "把它转成 f64。").path(&format!("{path}/dtype"))),
            };
            Ok((data, d.shape.clone()))
        }
        Array::Sparse(_) => Err(OpError::new("E.VALIDATION.SHAPE", format!("{path} 不接受稀疏编码。"), "用稠密数组。").path(path)),
    }
}

fn mat(r: usize, c: usize, d: &[f64]) -> Value {
    json!({"dtype": "f64", "shape": [r, c], "data": d.iter().map(|v| num(*v)).collect::<Vec<_>>()})
}
fn vecv(d: &[f64]) -> Value {
    json!({"dtype": "f64", "shape": [d.len()], "data": d.iter().map(|v| num(*v)).collect::<Vec<_>>()})
}
fn gamma(k: usize) -> f64 {
    let ku = k as f64 * U;
    ku / (1.0 - ku)
}

// ------------------------------------------------------------------------------------------------ cov
pub struct InC {
    cols: Vec<Vec<f64>>,
    two_vectors: bool,
    correlation: bool,
    sample: bool,
    omit_rows: bool,
}

impl Operator for Cov {
    type Input = InC;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(InC, Vec<Warning>), OpError> {
        let (x, xs) = real_any(&args["x"], "/x", host)?;
        let max_vars = self.meta.manifest["limits"]["max_variables"].as_u64().unwrap() as usize;
        let max_el = self.meta.manifest["limits"]["max_elements"].as_u64().unwrap() as usize;
        if x.len() > max_el {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("x 有 {} 个元素，上限 {max_el}。", x.len()), "分批计算。").path("/x"));
        }
        let mut cols: Vec<Vec<f64>> = match xs.as_slice() {
            [n] if *n >= 1 => vec![x.clone()],
            [1, p] if *p >= 2 => {
                return Err(OpError::new("E.VALIDATION.SHAPE", format!("x 的 shape 是 [1, {p}]：一行意味着 1 次观测、{p} 个变量，样本协方差无意义；MATLAB 会把行向量当作一个变量的 {p} 次观测。"), "一个变量的数据写成 [n]；多个变量写成 [n, p]（行是观测）。").path("/x/shape")
                    .remedy(modify_input("as_one_variable", "按 MATLAB 的方式当作一个变量：shape 改为一维", "medium", true, json!([{"op": "replace", "path": "/x/shape", "value": [*p]}]))))
            }
            [n, p] if *n >= 1 && *p >= 1 => (0..*p).map(|j| (0..*n).map(|i| x[i * p + j]).collect()).collect(),
            _ => return Err(OpError::new("E.VALIDATION.SHAPE", format!("x 的 shape 是 {xs:?}；要求非空的 [n]（一个变量）或 [n, p]（行是观测、列是变量）。"), "检查 x 的形状。").path("/x/shape")),
        };
        let two_vectors = args.get("y").is_some();
        if two_vectors {
            if xs.len() != 1 {
                return Err(OpError::new("E.VALIDATION.OPTION_CONFLICT", "给了 y 时 x 必须是一维向量（cov(x, y) 把 x、y 当作两个变量）；x 是矩阵。", "去掉 y，或把 x 写成一维。").path("/y")
                    .detail("conflicting_fields", json!(["x", "y"]))
                    .remedy(modify_input("drop_y", "删除 y，只计算 x 各列之间的协方差", "medium", true, json!([{"op": "remove", "path": "/y"}]))));
            }
            let (y, ys) = real_any(&args["y"], "/y", host)?;
            if ys.len() != 1 || y.len() != x.len() {
                return Err(OpError::new("E.VALIDATION.SHAPE", format!("y 的 shape 是 {ys:?}；要求与 x 等长的一维向量（{} 个）。", x.len()), "x、y 是同一组观测的两个变量，长度必须相同。").path("/y/shape"));
            }
            cols.push(y);
        }
        if cols.len() > max_vars {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("{} 个变量，上限 {max_vars}。", cols.len()), "减少变量数，或分块计算。").path("/x"));
        }
        let correlation = args.get("kind").and_then(|v| v.as_str()) == Some("correlation");
        let sample = args.get("normalization").and_then(|v| v.as_str()) != Some("population");
        let omit_rows = args.get("nanflag").and_then(|v| v.as_str()) == Some("omitrows");
        Ok((InC { cols, two_vectors, correlation, sample, omit_rows }, Vec::new()))
    }
    fn execute(&self, i: InC, ctx: &ExecCtx) -> Result<Output, OpError> {
        let p = i.cols.len();
        let n_all = i.cols[0].len();
        // CC-2: omitrows removes every observation (row) with a NaN in any variable; ±Inf stays.
        let cols: Vec<Vec<f64>> = if i.omit_rows {
            let keep: Vec<bool> = (0..n_all).map(|k| i.cols.iter().all(|c| !c[k].is_nan())).collect();
            i.cols.iter().map(|c| c.iter().zip(&keep).filter(|(_, &k)| k).map(|(v, _)| *v).collect()).collect()
        } else {
            i.cols.clone()
        };
        let n = cols[0].len();
        let (c, means, abs) = ks::covariance(&cols, i.sample);
        ctx.check()?;
        let mut warnings = Vec::new();
        // Error bound per element (CC-5): Dot2 bound u|c| + γ_{n+1}²·Σ|d d|/div, plus the rounding of the
        // division and of the centred deviations (2u·Σ|d d|/div), inflated outward; max over elements.
        // The rounded means μ̂ = μ + δ (|δ| ≤ 2u|μ|) add n·δ_i·δ_j / div to the centred sum (Σ d = 0 exactly
        // for the true mean): a second-order term that matters when |μ| ≫ σ (CC-5).
        let g = gamma(n + 1);
        let div = if i.sample && n > 1 { (n - 1) as f64 } else { n.max(1) as f64 };
        let mut bound = 0.0f64;
        for a in 0..p {
            for b in 0..p {
                let k = a * p + b;
                if c[k].is_finite() {
                    let mean_term = n as f64 * (2.0 * U * means[a].abs()) * (2.0 * U * means[b].abs()) / div;
                    bound = bound.max((2.0 * U * c[k].abs() + (2.0 * U + g * g) * abs[k] + mean_term) * (1.0 + 4.0 * U));
                }
            }
        }
        let (matrix, zero_var) = if i.correlation {
            let (r, z) = ks::correlation(&c, p);
            (r, z)
        } else {
            (c.clone(), vec![false; p])
        };
        let zero_idx: Vec<usize> = (0..p).filter(|&j| zero_var[j]).collect();
        if !zero_idx.is_empty() {
            warnings.push(Warning::new("W.DOMAIN.ZERO_VARIANCE", format!("变量 {zero_idx:?}（从 0 起算）的方差为 0（常数列），相关系数没有定义；矩阵中这些行与列为 NaN。"))
                .path("/matrix")
                .details(json!({"variables": zero_idx})));
        }
        // Post-conditions (CC-6), re-derived from the returned matrix.
        let finite_all = matrix.iter().all(|v| v.is_finite());
        let symmetric = (0..p).all(|a| (0..p).all(|b| matrix[a * p + b].to_bits() == matrix[b * p + a].to_bits() || (matrix[a * p + b].is_nan() && matrix[b * p + a].is_nan())));
        let psd = if finite_all && p >= 1 {
            let tr: f64 = (0..p).map(|k| matrix[k * p + k].abs()).sum();
            match sym_jacobi(&matrix, p, &|| ctx.check())? {
                Some((ev, _)) => {
                    let mn = ev.iter().cloned().fold(f64::INFINITY, f64::min);
                    json!(mn >= -(64.0 * p as f64 * U * tr.max(f64::MIN_POSITIVE) + bound * p as f64))
                }
                None => Value::Null,
            }
        } else {
            Value::Null
        };
        let bounded = if i.correlation { json!(matrix.iter().all(|v| v.is_nan() || v.abs() <= 1.0)) } else { Value::Null };
        let result = json!({
            "matrix": mat(p, p, &matrix),
            "kind": if i.correlation { "correlation" } else { "covariance" },
            "means": vecv(&means),
            "n_observations": n,
            "n_rows_omitted": n_all - n,
            "n_variables": p,
            "two_vectors": i.two_vectors,
            "normalization": if i.sample { "sample" } else { "population" },
            "nanflag": if i.omit_rows { "omitrows" } else { "includenan" }
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"applicable": false},
            "condition": {"applicable": false},
            "error_estimate": {
                "max_abs_error_bound_covariance": num(bound),
                "bound_kind": "a_priori",
                "basis": "协方差元素：两遍法，中心化后 Dot2 点积（CC-3）；|Ĉ − C| ≤ 2u·|C| + (2u + γ_{n+1}²)·Σ|d_i d_j|/除数 + n·(2u|μ_i|)(2u|μ_j|)/除数（最后一项来自均值的舍入，|μ| ≫ σ 时起作用），取各有限元素的最大值。相关系数再经两次除法与开方（CC-4），误差相对 1 量级为几 u 加上上式除以 √(C_ii C_jj)"
            },
            "checks": {"symmetric": symmetric, "positive_semidefinite": psd, "correlation_bounded": bounded},
            "accuracy_grade": "A",
            "credentials": Value::Null,
            "derived": {"zero_variance_variables": zero_idx}
        });
        Ok(Output { result, trust, warnings })
    }
}

// ------------------------------------------------------------------------------------------------ histcounts
pub struct InH {
    x: Vec<f64>,
    edges: Vec<f64>,
    edges_source: &'static str,
    normalization: String,
}

impl Operator for Histcounts {
    type Input = InH;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(InH, Vec<Warning>), OpError> {
        let (x, _) = real_any(&args["x"], "/x", host)?;
        let max_el = self.meta.manifest["limits"]["max_elements"].as_u64().unwrap() as usize;
        let max_bins = self.meta.manifest["limits"]["max_bins"].as_u64().unwrap() as usize;
        if x.len() > max_el {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("x 有 {} 个元素，上限 {max_el}。", x.len()), "分批计数后相加。").path("/x"));
        }
        let has_n = args.get("nbins").is_some();
        let has_e = args.get("edges").is_some();
        let has_l = args.get("bin_limits").is_some();
        if has_n == has_e {
            let msg = if has_n { "同时给出了 nbins 和 edges；只给一种。" } else { "没有给出分箱方式：要 nbins（等宽箱数）或 edges（箱边界）。本算子不提供 MATLAB 的 auto 分箱（其边界取整规则没有公开，无法核对）。" };
            return Err(OpError::new("E.VALIDATION.OPTION_CONFLICT", msg, "给出 nbins（可加 bin_limits），或给出 edges。").path("/")
                .detail("conflicting_fields", json!(["nbins", "edges"]))
                .remedy(ask_user("binning", "要分成几个等宽箱（nbins）？还是给出具体的箱边界（edges）？")));
        }
        if has_e && has_l {
            return Err(OpError::new("E.VALIDATION.OPTION_CONFLICT", "edges 已经决定了范围，不能再给 bin_limits。", "删去 bin_limits。").path("/bin_limits")
                .detail("conflicting_fields", json!(["edges", "bin_limits"]))
                .remedy(modify_input("drop_limits", "删除 bin_limits", "high", false, json!([{"op": "remove", "path": "/bin_limits"}]))));
        }
        let (edges, src) = if has_e {
            let (e, es) = real_any(&args["edges"], "/edges", host)?;
            if es.len() != 1 || e.len() < 2 {
                return Err(OpError::new("E.VALIDATION.SHAPE", "edges 要求至少 2 个元素的一维向量。", "给出 nbins + 1 个边界。").path("/edges/shape"));
            }
            if e.len() - 1 > max_bins {
                return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("{} 个箱，上限 {max_bins}。", e.len() - 1), "减少箱数。").path("/edges"));
            }
            if let Some(k) = e.iter().position(|v| v.is_nan()) {
                return Err(OpError::new("E.VALIDATION.NON_FINITE", format!("edges[{k}] 是 NaN。"), "边界可以是 ±Inf，不能是 NaN。").path(&format!("/edges/data/{k}")));
            }
            if let Some(k) = (0..e.len() - 1).find(|&k| e[k + 1] <= e[k]) {
                return Err(OpError::new("E.VALIDATION.GRID", format!("edges 不是严格递增：edges[{k}] = {}，edges[{}] = {}。", e[k], k + 1, e[k + 1]), "边界必须严格递增。").path(&format!("/edges/data/{}", k + 1)));
            }
            (e, "edges")
        } else {
            let nb = args["nbins"].as_u64().unwrap_or(0) as usize;
            if nb > max_bins {
                return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("nbins = {nb}，上限 {max_bins}。"), "减少箱数。").path("/nbins"));
            }
            let (lo, hi, src) = if has_l {
                let l: Vec<f64> = args["bin_limits"].as_array().unwrap().iter().map(|v| v.as_f64().unwrap_or(f64::NAN)).collect();
                if !(l[0].is_finite() && l[1].is_finite()) || l[1] <= l[0] {
                    return Err(OpError::new("E.VALIDATION.RANGE", format!("bin_limits = [{}, {}]：要求有限且下限 < 上限。", l[0], l[1]), "给出 [lo, hi]，lo < hi。").path("/bin_limits"));
                }
                (l[0], l[1], "bin_limits")
            } else {
                let fin: Vec<f64> = x.iter().cloned().filter(|v| v.is_finite()).collect();
                if fin.is_empty() {
                    return Err(OpError::new("E.VALIDATION.SHAPE", "x 里没有有限值，无法由数据决定箱的范围。", "给出 bin_limits 或 edges。").path("/x")
                        .remedy(ask_user("bin_limits", "箱的范围（下限、上限）是多少？")));
                }
                let lo = fin.iter().cloned().fold(f64::INFINITY, f64::min);
                let hi = fin.iter().cloned().fold(f64::NEG_INFINITY, f64::max);
                // HC-3: all finite data equal → [v − 0.5, v + 0.5].
                if lo == hi { (lo - 0.5, hi + 0.5, "data_range") } else { (lo, hi, "data_range") }
            };
            let e = ks::uniform_edges(lo, hi, nb);
            if let Some(k) = (0..e.len() - 1).find(|&k| e[k + 1] <= e[k]) {
                return Err(OpError::new("E.VALIDATION.RANGE", format!("在 [{lo}, {hi}] 上分 {nb} 箱时，相邻边界在 f64 中不可区分（edges[{k}] = edges[{}]）。", k + 1), "减少 nbins，或给出更宽的 bin_limits。").path("/nbins"));
            }
            (e, src)
        };
        let normalization = args.get("normalization").and_then(|v| v.as_str()).unwrap_or("count").to_string();
        Ok((InH { x, edges, edges_source: src, normalization }, Vec::new()))
    }
    fn execute(&self, i: InH, ctx: &ExecCtx) -> Result<Output, OpError> {
        let nb = i.edges.len() - 1;
        let mut counts = vec![0u64; nb];
        let mut bin = Vec::with_capacity(i.x.len());
        let (mut n_nan, mut n_below, mut n_above) = (0usize, 0usize, 0usize);
        for (k, &v) in i.x.iter().enumerate() {
            match ks::bin_of(&i.edges, v) {
                Some(b) => {
                    counts[b] += 1;
                    bin.push(b as i64);
                }
                None => {
                    bin.push(-1);
                    if v.is_nan() {
                        n_nan += 1;
                    } else if v < i.edges[0] {
                        n_below += 1;
                    } else {
                        n_above += 1;
                    }
                }
            }
            if k % 1_000_000 == 0 {
                ctx.check()?;
            }
        }
        // HC-5: denominators. N = number of non-NaN elements of x (in range or not).
        let n_tot = (i.x.len() - n_nan) as f64;
        let widths: Vec<f64> = (0..nb).map(|k| i.edges[k + 1] - i.edges[k]).collect();
        let mut cum = 0u64;
        let values: Vec<f64> = (0..nb)
            .map(|k| {
                let c = counts[k] as f64;
                cum += counts[k];
                match i.normalization.as_str() {
                    "probability" => c / n_tot,
                    "pdf" => c / (n_tot * widths[k]),
                    "countdensity" => c / widths[k],
                    "cumcount" => cum as f64,
                    "cdf" => cum as f64 / n_tot,
                    _ => c,
                }
            })
            .collect();
        let total: u64 = counts.iter().sum();
        let conserved = total as usize + n_nan + n_below + n_above == i.x.len();
        let result = json!({
            "values": vecv(&values),
            "counts": counts,
            "edges": vecv(&i.edges),
            "bin": bin,
            "normalization": i.normalization,
            "edges_source": i.edges_source,
            "n_counted": total,
            "n_nan": n_nan,
            "n_below": n_below,
            "n_above": n_above,
            "normalization_denominator": num(n_tot)
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"applicable": false},
            "condition": {"applicable": false},
            "error_estimate": {
                "applicable": false,
                "note": "计数是精确整数；边界按 HC-3 的公式计算，归一化后的值各一次舍入（HC-5）"
            },
            "checks": {"counts_conserved": conserved},
            "accuracy_grade": "A",
            "credentials": Value::Null,
            "derived": {"n_bins": nb}
        });
        Ok(Output { result, trust, warnings: Vec::new() })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;
    #[test]
    fn cov_and_corr() {
        let x = json!({"dtype": "f64", "shape": [4, 2], "data": [1.0, 2.0, 2.0, 4.0, 3.0, 6.0, 4.0, 8.0]});
        let e = Cov::new().call(&json!({"x": x}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        assert_eq!(e["result"]["matrix"]["data"], json!([5.0 / 3.0, 10.0 / 3.0, 10.0 / 3.0, 20.0 / 3.0]));
        let e = Cov::new().call(&json!({"x": x, "kind": "correlation"}), &HostCtx::default());
        assert_eq!(e["result"]["matrix"]["data"], json!([1.0, 1.0, 1.0, 1.0]), "{e}");
        let c = json!({"dtype": "f64", "shape": [3, 2], "data": [1.0, 5.0, 2.0, 5.0, 3.0, 5.0]});
        let e = Cov::new().call(&json!({"x": c, "kind": "correlation"}), &HostCtx::default());
        assert_eq!(e["warnings"][0]["code"], "W.DOMAIN.ZERO_VARIANCE", "{e}");
    }
    #[test]
    fn histogram() {
        let x = json!({"dtype": "f64", "shape": [6], "data": [0.0, 1.0, 1.0, 2.0, 3.0, "NaN"]});
        let e = Histcounts::new().call(&json!({"x": x, "nbins": 3}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{e}");
        assert_eq!(e["result"]["counts"], json!([1, 2, 2]));
        assert_eq!(e["result"]["n_nan"], 1);
        let e = Histcounts::new().call(&json!({"x": x, "edges": {"dtype": "f64", "shape": [3], "data": [0.5, 1.5, 2.5]}, "normalization": "cdf"}), &HostCtx::default());
        assert_eq!(e["result"]["counts"], json!([2, 1]));
        assert_eq!(e["result"]["values"]["data"], json!([0.4, 0.6]));
        let e = Histcounts::new().call(&json!({"x": x}), &HostCtx::default());
        assert_eq!(e["error"]["code"], "E.VALIDATION.OPTION_CONFLICT");
    }
}
