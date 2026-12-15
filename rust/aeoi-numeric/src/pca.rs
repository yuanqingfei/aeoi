//! stats.multivariate.pca — principal component analysis (MATLAB pca), spec 10.82 (v0.4.54).
//!
//! Author's decision (2026-12-15): as MATLAB — [coeff, score, latent, tsquared, explained, mu] = pca(X): rows are
//! observations, columns variables; centred by default (DOF = n − 1, 'Centered', false → DOF = n); SVD algorithm,
//! economy size d = min(DOF, p); each column of coeff has its largest-magnitude entry positive (first on ties);
//! rows with NaN removed ('Rows','complete') and reinserted as NaN rows of score and tsquared; 'NumComponents' k
//! trims coeff and score to k columns (latent, explained and tsquared stay full); Hotelling's T² over the
//! components with latent > max(DOF, p)·eps(latent₁). The SVD is aeoi-core::kernels::svd (linalg.decomp.svd's
//! kernel), means aeoi-core::kernels::stats (RI-1).
use aeoi_core::error::{modify_input, OpError, Warning};
use aeoi_core::kernels::stats::mean;
use aeoi_core::kernels::svd::{eps_of, svd_thin, Svd};
use aeoi_core::matrix::{parse_array, Array, Elems};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Pca, "stats.multivariate.pca");

const U: f64 = f64::EPSILON / 2.0;

pub struct In {
    x: Vec<f64>, // row-major n × p, complete rows only
    n_all: usize,
    p: usize,
    kept: Vec<usize>,    // indices of the rows used
    removed: Vec<usize>, // rows with NaN
    centered: bool,
    k: Option<usize>,
}

impl Operator for Pca {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let (data, n_all, p) = match parse_array(&args["X"], "/X", host, true)? {
            Array::Dense(d) => {
                if d.shape.len() != 2 {
                    return Err(OpError::new("E.VALIDATION.SHAPE", format!("X 的 shape 是 {:?}；pca 要求矩阵 [n, p]：每行一个观测、每列一个变量。", d.shape), "单个变量写成 [n, 1]。").path("/X/shape"));
                }
                let v: Vec<f64> = match &d.data {
                    Elems::F64(v) => v.clone(),
                    Elems::I64(v) => v.iter().map(|&t| t as f64).collect(),
                    _ => return Err(OpError::new("E.VALIDATION.DTYPE", "X 需要实数（f64）。", "转成 f64。").path("/X/dtype")),
                };
                (v, d.shape[0], d.shape[1])
            }
            Array::Sparse(_) => return Err(OpError::new("E.VALIDATION.SHAPE", "X 不接受稀疏编码。", "用稠密矩阵。").path("/X")),
        };
        if n_all == 0 || p == 0 {
            return Err(OpError::new("E.VALIDATION.SHAPE", "X 是空的。", "至少给出两个观测。").path("/X/shape"));
        }
        if let Some(k) = data.iter().position(|v| v.is_infinite()) {
            return Err(OpError::new("E.VALIDATION.NON_FINITE", format!("X 的第 {} 行第 {} 列是 ±Inf；NaN 表示缺失（该行被剔除），Inf 没有意义。", k / p, k % p), "修正或删除这个观测。").path(&format!("/X/data/{k}")));
        }
        let rows_mode = args.get("rows").and_then(|v| v.as_str()).unwrap_or("complete");
        if rows_mode != "complete" && rows_mode != "all" {
            return Err(OpError::new("E.VALIDATION.SCHEMA", format!("rows = {rows_mode} 不是 complete 或 all。"), "complete（缺省）剔除含 NaN 的行；all 要求没有 NaN。").path("/rows"));
        }
        let (mut kept, mut removed) = (vec![], vec![]);
        for i in 0..n_all {
            if data[i * p..(i + 1) * p].iter().any(|v| v.is_nan()) {
                removed.push(i);
            } else {
                kept.push(i);
            }
        }
        if rows_mode == "all" && !removed.is_empty() {
            return Err(OpError::new("E.VALIDATION.NON_FINITE", format!("rows = all，但第 {} 行含 NaN。", removed[0]), "去掉 rows（缺省 complete 会剔除含 NaN 的行），或先补齐缺失值。").path(&format!("/X/data/{}", removed[0] * p))
                .remedy(modify_input("complete_rows", "改用 rows = complete，剔除含 NaN 的行", "medium", true, json!([{"op": "remove", "path": "/rows"}]))));
        }
        let centered = match &args["centered"] {
            Value::Null => true,
            Value::Bool(b) => *b,
            _ => return Err(OpError::new("E.VALIDATION.SCHEMA", "centered 要写成 true 或 false。", "true（缺省）先减去列均值。").path("/centered")),
        };
        let n = kept.len();
        let dof = if centered { n.saturating_sub(1) } else { n };
        if dof == 0 {
            return Err(OpError::new("E.VALIDATION.SHAPE", format!("可用的观测只有 {n} 个{}；中心化后没有自由度。", if removed.is_empty() { String::new() } else { format!("（{} 行含 NaN 被剔除）", removed.len()) }), "至少需要两个完整的观测（每行一个观测）。").path("/X"));
        }
        let d = dof.min(p);
        let k = match &args["num_components"] {
            Value::Null => None,
            v => match v.as_f64() {
                Some(x) if x.fract() == 0.0 && x >= 1.0 && x as usize <= d => Some(x as usize),
                _ => return Err(OpError::new("E.VALIDATION.RANGE", format!("num_components = {v} 不在 1 到 {d} 之间（d = min(自由度, 变量数)）。"), "省略则返回全部主成分。").path("/num_components")),
            },
        };
        let lim = self.meta.manifest["limits"]["max_elements"].as_u64().unwrap_or(4_000_000) as usize;
        if n_all * p > lim {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("X 有 {} 个元素，上限 {lim}。", n_all * p), "先抽样或分块。").path("/X"));
        }
        let x: Vec<f64> = kept.iter().flat_map(|&i| data[i * p..(i + 1) * p].iter().copied()).collect();
        Ok((In { x, n_all, p, kept, removed, centered, k }, vec![]))
    }

    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let (n, p) = (i.kept.len(), i.p);
        let dof = if i.centered { n - 1 } else { n };
        let d = dof.min(p);
        // column means (kernels::stats::mean), centred data
        let mu: Vec<f64> = (0..p).map(|j| if i.centered { mean(&(0..n).map(|r| i.x[r * p + j]).collect::<Vec<_>>()) } else { 0.0 }).collect();
        let xc: Vec<f64> = (0..n * p).map(|t| i.x[t] - mu[t % p]).collect();
        let Svd { s, mut u, mut v } = svd_thin(&xc, n, p, &|| ctx.check())?
            .ok_or_else(|| OpError::new("E.NUMERICAL.NO_CONVERGENCE", "Jacobi SVD 没有收敛。", "检查 X 的数值尺度；可先按列缩放（标准化）后重试。").path("/X"))?;
        // MATLAB sign rule on coeff (= V): largest |entry| of each column positive, first on ties
        for c in 0..s.len() {
            let (mut idx, mut best) = (0usize, -1.0f64);
            for (r, z) in v[c].iter().enumerate() {
                if z.abs() > best {
                    best = z.abs();
                    idx = r;
                }
            }
            if v[c][idx] < 0.0 {
                v[c].iter_mut().for_each(|z| *z = -*z);
                u[c].iter_mut().for_each(|z| *z = -*z);
            }
        }
        let latent: Vec<f64> = s[..d].iter().map(|sv| sv * sv / dof as f64).collect();
        let total: f64 = {
            let mut acc = aeoi_core::kernels::sum::Neumaier::default();
            latent.iter().for_each(|&l| acc.add(l));
            acc.value()
        };
        let explained: Vec<f64> = latent.iter().map(|l| if total > 0.0 { 100.0 * l / total } else { f64::NAN }).collect();
        // score = U·S (MATLAB), n × d
        let score: Vec<Vec<f64>> = (0..d).map(|c| u[c].iter().map(|z| z * s[c]).collect()).collect();
        // Hotelling T² over the components above max(DOF, p)·eps(latent₁)
        let q = if dof > 1 && !latent.is_empty() { latent.iter().filter(|&&l| l > dof.max(p) as f64 * eps_of(latent[0])).count() } else { 0 };
        let t2: Vec<f64> = (0..n).map(|r| (0..q).map(|c| score[c][r] * score[c][r] / latent[c]).sum()).collect();
        // checks
        let mut orth = 0.0f64;
        for a in 0..d {
            for b in 0..=a {
                let dot: f64 = (0..p).map(|r| v[a][r] * v[b][r]).sum();
                orth = orth.max((dot - if a == b { 1.0 } else { 0.0 }).abs());
            }
        }
        let orth_ok = orth <= 64.0 * (p.max(n) as f64) * U;
        let xnorm = xc.iter().map(|z| z * z).sum::<f64>().sqrt();
        let mut rec = 0.0f64;
        for r in 0..n {
            for j in 0..p {
                let back: f64 = (0..d).map(|c| score[c][r] * v[c][j]).sum();
                rec += (xc[r * p + j] - back).powi(2);
            }
        }
        let rec = rec.sqrt();
        let rec_ok = rec <= 64.0 * (n.max(p) as f64) * U * xnorm.max(f64::MIN_POSITIVE);
        let sorted = latent.windows(2).all(|w| w[0] >= w[1]) && latent.iter().all(|&l| l >= 0.0);
        let expl_ok = total == 0.0 || (explained.iter().sum::<f64>() - 100.0).abs() <= 1e-12 * 100.0 * (d as f64 + 1.0);
        // outputs: coeff [p, k], score [n_all, k] with NaN rows reinserted
        let k = i.k.unwrap_or(d);
        let coeff: Vec<f64> = (0..p).flat_map(|r| (0..k).map(move |c| (r, c))).map(|(r, c)| v[c][r]).collect();
        let mut row_of = vec![None; i.n_all];
        for (t, &orig) in i.kept.iter().enumerate() {
            row_of[orig] = Some(t);
        }
        let score_out: Vec<Value> = (0..i.n_all).flat_map(|r| (0..k).map(move |c| (r, c))).map(|(r, c)| row_of[r].map(|t| num(score[c][t])).unwrap_or(json!("NaN"))).collect();
        let t2_out: Vec<Value> = (0..i.n_all).map(|r| row_of[r].map(|t| num(t2[t])).unwrap_or(json!("NaN"))).collect();
        let mut warnings = vec![];
        if dof > 1 && q < d {
            // (MATLAB warns ColRankDefX only when DOF > 1; with one degree of freedom T² is identically 0)
            warnings.push(Warning::new("W.NUMERICAL.RANK_DEFICIENT_DATA", format!("中心化后的数据列秩约为 {q}，小于 min(自由度, 变量数) = {d}：后 {} 个主成分的方差在舍入噪声水平，T² 只用前 {q} 个主成分（同 MATLAB 的 ColRankDefX 警告）。", d - q)).details(json!({"rank": q, "components": d})));
        }
        let fv = |x: &[f64]| json!({"dtype": "f64", "shape": [x.len()], "data": x.iter().map(|z| num(*z)).collect::<Vec<_>>()});
        let result = json!({
            "coeff": {"dtype": "f64", "shape": [p, k], "data": coeff.iter().map(|z| num(*z)).collect::<Vec<_>>()},
            "score": {"dtype": "f64", "shape": [i.n_all, k], "data": score_out},
            "latent": fv(&latent),
            "tsquared": {"dtype": "f64", "shape": [i.n_all], "data": t2_out},
            "explained": fv(&explained),
            "mu": fv(&mu),
            "num_components": k,
            "components_total": d,
            "rank": q,
            "dof": dof,
            "centered": i.centered,
            "n_used": n,
            "rows_removed": i.removed,
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"reconstruction_frobenius": num(rec), "relative": num(if xnorm > 0.0 { rec / xnorm } else { 0.0 })},
            "condition": Value::Null,
            "error_estimate": {"basis": "latent 的相对误差约 u·σ₁²/σ_k²；第 k 个主成分方向的误差约 u·σ₁/gap_k（gap_k 为 σ_k 与相邻奇异值之差）。相邻 latent 很接近时，这两个方向只有张成的子空间可靠"},
            "checks": {"coeff_orthonormal": orth_ok, "reconstruction": rec_ok, "latent_sorted": sorted, "explained_sums_to_100": expl_ok},
            "accuracy_grade": "A",
            "credentials": Value::Null,
            "derived": {"orthonormality_error": num(orth), "singular_values": s.iter().map(|z| num(*z)).collect::<Vec<_>>()}
        });
        Ok(Output { result, trust, warnings })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;

    #[test]
    fn two_variable_example() {
        // y ≈ 2x: the first component is ±(1, 2)/√5 with the larger entry positive
        let x = json!({"dtype": "f64", "shape": [5, 2], "data": [1.0, 2.1, 2.0, 3.9, 3.0, 6.2, 4.0, 7.8, 5.0, 10.1]});
        let e = Pca::new().call(&json!({"X": x}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{}", e["error"]);
        let c = &e["result"]["coeff"]["data"];
        assert!(c[2].as_f64().unwrap() > 0.0 && c[0].as_f64().unwrap() > 0.0);
        assert!((c[0].as_f64().unwrap() - 1.0 / 5f64.sqrt()).abs() < 0.01);
        let ex = &e["result"]["explained"]["data"];
        assert!(ex[0].as_f64().unwrap() > 99.0);
        assert_eq!(e["receipt"]["evidence"]["claim"], "verified");
    }

    #[test]
    fn nan_rows_are_removed_and_reinserted() {
        let x = json!({"dtype": "f64", "shape": [4, 2], "data": [1.0, 2.0, "NaN", 1.0, 3.0, 1.0, 4.0, 5.0]});
        let e = Pca::new().call(&json!({"X": x, "num_components": 1}), &HostCtx::default());
        assert_eq!(e["status"], "ok", "{}", e["error"]);
        assert_eq!(e["result"]["rows_removed"], json!([1]));
        assert_eq!(e["result"]["score"]["shape"], json!([4, 1]));
        assert_eq!(e["result"]["score"]["data"][1], "NaN");
        assert_eq!(e["result"]["latent"]["shape"], json!([2]));
    }
}
