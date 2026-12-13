//! stats.distribution.eval — probability distribution functions (MATLAB normpdf / normcdf / norminv, tpdf /
//! tcdf / tinv, chi2*, f*, exp*, gam*, beta*, bino*, poiss*), spec 10.79 (v0.4.51).
//!
//! Author's decisions (2026-12-13): one operator; normal, t, chi-square, F, exponential, gamma, beta, binomial
//! and Poisson; pdf / cdf / inv, with tail = upper computing the upper tail directly (MATLAB 'upper') so that
//! small tail probabilities keep their relative accuracy. All arithmetic is aeoi-core::kernels::dist (RI-1).
use aeoi_core::error::{modify_input, OpError, Warning};
use aeoi_core::kernels::dist::{beta_pair, dbinom_raw, dpois_raw, f_pair, gamma_pair, ln_beta, norm_pair_dw, norm_pdf_dw, standardize, t_pair, tail_root};
use aeoi_core::matrix::{parse_array, Array, Elems};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use aeoi_libm::libm;
use serde_json::{json, Map, Value};

operator_struct!(DistEval, "stats.distribution.eval");

const U: f64 = f64::EPSILON / 2.0;

#[derive(Clone, Copy, PartialEq)]
pub enum D {
    Normal { mu: f64, sigma: f64 },
    T { nu: f64 },
    Chi2 { nu: f64 },
    F { nu1: f64, nu2: f64 },
    Exp { mu: f64 },
    Gamma { a: f64, b: f64 },
    Beta { a: f64, b: f64 },
    Binomial { n: f64, p: f64 },
    Poisson { lambda: f64 },
}

#[derive(Clone, Copy, PartialEq)]
enum Func {
    Pdf,
    Cdf,
    Inv,
}

impl D {
    fn discrete(&self) -> bool {
        matches!(self, D::Binomial { .. } | D::Poisson { .. })
    }
    /// support [lo, hi]
    fn support(&self) -> (f64, f64) {
        match *self {
            D::Normal { .. } | D::T { .. } => (f64::NEG_INFINITY, f64::INFINITY),
            D::Beta { .. } => (0.0, 1.0),
            D::Binomial { n, .. } => (0.0, n),
            _ => (0.0, f64::INFINITY),
        }
    }
    /// (P(X ≤ x), P(X > x)), both computed directly (DF-3).
    pub fn cdf_pair(&self, x: f64) -> (f64, f64) {
        if x.is_nan() {
            return (f64::NAN, f64::NAN);
        }
        match *self {
            D::Normal { mu, sigma } => {
                let (z, zl) = standardize(x, mu, sigma);
                norm_pair_dw(z, zl)
            }
            D::T { nu } => t_pair(x, nu),
            D::Chi2 { nu } => gamma_pair(nu / 2.0, x / 2.0),
            D::F { nu1, nu2 } => f_pair(x, nu1, nu2),
            D::Exp { mu } => {
                if x <= 0.0 {
                    (0.0, 1.0)
                } else {
                    (-libm::expm1(-x / mu), libm::exp(-x / mu))
                }
            }
            D::Gamma { a, b } => gamma_pair(a, x / b),
            D::Beta { a, b } => beta_pair(x, a, b),
            D::Binomial { n, p } => {
                let k = x.floor();
                if k < 0.0 {
                    (0.0, 1.0)
                } else if k >= n {
                    (1.0, 0.0)
                } else {
                    // P(X ≤ k) = I_{1−p}(n − k, k + 1); P(X > k) = I_p(k + 1, n − k)
                    let (lo, up) = beta_pair(p, k + 1.0, n - k);
                    (up, lo)
                }
            }
            D::Poisson { lambda } => {
                let k = x.floor();
                if k < 0.0 {
                    (0.0, 1.0)
                } else if lambda == 0.0 {
                    (1.0, 0.0)
                } else {
                    // P(X ≤ k) = Q(k + 1, λ)
                    let (p, q) = gamma_pair(k + 1.0, lambda);
                    (q, p)
                }
            }
        }
    }
    pub fn pdf(&self, x: f64) -> f64 {
        if x.is_nan() {
            return f64::NAN;
        }
        let (lo, hi) = self.support();
        if x < lo || x > hi {
            return 0.0;
        }
        match *self {
            D::Normal { mu, sigma } => {
                let (z, zl) = standardize(x, mu, sigma);
                norm_pdf_dw(z, zl) / sigma
            }
            D::T { nu } => {
                if x.is_infinite() {
                    return 0.0;
                }
                libm::exp(-(nu + 1.0) / 2.0 * libm::log1p(x * x / nu) - ln_beta(nu / 2.0, 0.5)) / libm::sqrt(nu)
            }
            D::Chi2 { nu } => gamma_pdf(nu / 2.0, 2.0, x),
            D::Gamma { a, b } => gamma_pdf(a, b, x),
            D::Exp { mu } => libm::exp(-x / mu) / mu,
            D::F { nu1, nu2 } => {
                if x == 0.0 {
                    return if nu1 < 2.0 { f64::INFINITY } else if nu1 == 2.0 { 1.0 } else { 0.0 };
                }
                if x.is_infinite() {
                    return 0.0;
                }
                // f(x) = (ν1/ν2)^(ν1/2) x^(ν1/2 − 1) (1 + ν1 x/ν2)^(−(ν1+ν2)/2) / B(ν1/2, ν2/2), in logs
                let l = 0.5 * nu1 * libm::log(nu1 / nu2) + (0.5 * nu1 - 1.0) * libm::log(x) - 0.5 * (nu1 + nu2) * libm::log1p(nu1 * x / nu2) - ln_beta(nu1 / 2.0, nu2 / 2.0);
                libm::exp(l)
            }
            D::Beta { a, b } => {
                if x == 0.0 {
                    return if a < 1.0 { f64::INFINITY } else if a == 1.0 { b } else { 0.0 };
                }
                if x == 1.0 {
                    return if b < 1.0 { f64::INFINITY } else if b == 1.0 { a } else { 0.0 };
                }
                libm::exp((a - 1.0) * libm::log(x) + (b - 1.0) * libm::log1p(-x) - ln_beta(a, b))
            }
            D::Binomial { n, p } => {
                if x != x.floor() {
                    0.0
                } else {
                    dbinom_raw(x, n, p, 1.0 - p)
                }
            }
            D::Poisson { lambda } => {
                if x != x.floor() || x.is_infinite() {
                    0.0
                } else {
                    dpois_raw(x, lambda)
                }
            }
        }
    }
    /// Quantile for a lower-tail probability (upper = false) or an upper-tail probability (upper = true) q.
    pub fn inv(&self, q: f64, upper: bool) -> f64 {
        if q.is_nan() {
            return f64::NAN;
        }
        let (lo, hi) = self.support();
        // the probability of the side that is ≤ 1/2 is the one solved for (DF-4)
        let lower_p = if upper { 1.0 - q } else { q };
        if (!upper && q == 0.0) || (upper && q == 1.0) {
            return if self.discrete() { 0.0 } else { lo };
        }
        if (!upper && q == 1.0) || (upper && q == 0.0) {
            return hi;
        }
        if self.discrete() {
            return self.discrete_inv(q, upper);
        }
        if let D::Exp { mu } = *self {
            return if upper { -mu * libm::log(q) } else { -mu * libm::log1p(-q) };
        }
        let start = match *self {
            D::Normal { mu, .. } => mu,
            D::T { .. } => 0.0,
            D::Chi2 { nu } => nu.max(0.5),
            D::F { .. } => 1.0,
            D::Gamma { a, b } => a * b,
            D::Beta { a, b } => a / (a + b),
            _ => 1.0,
        };
        let solve_upper = if upper { q <= 0.5 } else { lower_p > 0.5 };
        if solve_upper {
            let target = if upper { q } else { 1.0 - q };
            tail_root(&|x| self.cdf_pair(x).1, false, target, start, lo, hi)
        } else {
            let target = if upper { 1.0 - q } else { q };
            tail_root(&|x| self.cdf_pair(x).0, true, target, start, lo, hi)
        }
    }
    /// Smallest integer k with P(X ≤ k) ≥ p (lower), or with P(X > k) ≤ q (upper) — MATLAB binoinv / poissinv.
    fn discrete_inv(&self, q: f64, upper: bool) -> f64 {
        let ok = |k: f64| {
            let (l, u) = self.cdf_pair(k);
            if upper { u <= q } else { l >= q }
        };
        let (mut a, mut b) = (-1.0f64, 1.0f64); // ok(a) false, ok(b) true after the search
        let hi = self.support().1;
        while !ok(b) {
            a = b;
            b = if hi.is_finite() { (2.0 * b).min(hi) } else { 2.0 * b };
            if b >= hi {
                b = hi;
                break;
            }
        }
        while b - a > 1.0 {
            let m = ((a + b) / 2.0).floor();
            if ok(m) {
                b = m;
            } else {
                a = m;
            }
        }
        b
    }
}

/// Gamma(a, scale b) density through Loader's dpois_raw (no lgamma cancellation for large a).
fn gamma_pdf(a: f64, b: f64, x: f64) -> f64 {
    if x == 0.0 {
        return if a < 1.0 { f64::INFINITY } else if a == 1.0 { 1.0 / b } else { 0.0 };
    }
    if x.is_infinite() {
        return 0.0;
    }
    if a < 1.0 {
        dpois_raw(a, x / b) * a / x
    } else {
        dpois_raw(a - 1.0, x / b) / b
    }
}

pub struct In {
    d: D,
    name: &'static str,
    params: Map<String, Value>,
    f: Func,
    upper: bool,
    vals: Vec<f64>,
    shape: Vec<usize>,
}

fn arr(v: &Value, path: &str, host: &HostCtx) -> Result<(Vec<f64>, Vec<usize>), OpError> {
    if let Some(x) = v.as_f64() {
        return Ok((vec![x], vec![]));
    }
    match parse_array(v, path, host, true)? {
        Array::Dense(d) => {
            let data = match &d.data {
                Elems::F64(x) => x.clone(),
                Elems::I64(x) => x.iter().map(|&t| t as f64).collect(),
                _ => return Err(OpError::new("E.VALIDATION.DTYPE", format!("{path} 需要实数。"), "转成 f64。").path(&format!("{path}/dtype"))),
            };
            Ok((data, d.shape.clone()))
        }
        Array::Sparse(_) => Err(OpError::new("E.VALIDATION.SHAPE", format!("{path} 不接受稀疏编码。"), "用稠密数组。").path(path)),
    }
}

fn range(name: &str, v: f64, why: &str) -> OpError {
    OpError::new("E.VALIDATION.RANGE", format!("参数 {name} = {v} 不合法：{why}。"), "检查分布参数（不同软件对尺度参数的约定可能不同：本算子同 MATLAB）。").path(&format!("/parameters/{name}"))
}

impl Operator for DistEval {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let dist = args["distribution"].as_str().unwrap_or("normal");
        let given = args.get("parameters").and_then(|v| v.as_object()).cloned().unwrap_or_default();
        let get = |k: &str, def: Option<f64>| -> Result<f64, OpError> {
            match given.get(k).and_then(|v| v.as_f64()).or(def) {
                Some(v) => Ok(v),
                None => Err(OpError::new("E.VALIDATION.SCHEMA", format!("{dist} 分布需要参数 {k}。"), format!("在 parameters 里给出 {k}。")).path(&format!("/parameters/{k}"))),
            }
        };
        let allowed: &[&str] = match dist {
            "normal" => &["mu", "sigma"],
            "t" | "chi2" => &["nu"],
            "f" => &["nu1", "nu2"],
            "exponential" => &["mu"],
            "gamma" | "beta" => &["a", "b"],
            "binomial" => &["n", "p"],
            _ => &["lambda"],
        };
        if let Some(k) = given.keys().find(|k| !allowed.contains(&k.as_str())) {
            return Err(OpError::new("E.VALIDATION.SCHEMA", format!("{dist} 分布没有参数 {k}；它的参数是 {}。", allowed.join("、")), "删掉这个参数。").path(&format!("/parameters/{k}"))
                .remedy(modify_input("remove_param", &format!("删除 parameters.{k}"), "medium", true, json!([{"op": "remove", "path": format!("/parameters/{k}")}]))));
        }
        let pos = |k: &str, v: f64| if v > 0.0 && v.is_finite() { Ok(v) } else { Err(range(k, v, "必须是正的有限数")) };
        let (d, name, params) = match dist {
            "normal" => {
                let (mu, sigma) = (get("mu", Some(0.0))?, pos("sigma", get("sigma", Some(1.0))?)?);
                (D::Normal { mu, sigma }, "normal", json!({"mu": mu, "sigma": sigma}))
            }
            "t" => {
                let nu = pos("nu", get("nu", None)?)?;
                (D::T { nu }, "t", json!({"nu": nu}))
            }
            "chi2" => {
                let nu = pos("nu", get("nu", None)?)?;
                (D::Chi2 { nu }, "chi2", json!({"nu": nu}))
            }
            "f" => {
                let (nu1, nu2) = (pos("nu1", get("nu1", None)?)?, pos("nu2", get("nu2", None)?)?);
                (D::F { nu1, nu2 }, "f", json!({"nu1": nu1, "nu2": nu2}))
            }
            "exponential" => {
                let mu = pos("mu", get("mu", Some(1.0))?)?;
                (D::Exp { mu }, "exponential", json!({"mu": mu}))
            }
            "gamma" => {
                let (a, b) = (pos("a", get("a", None)?)?, pos("b", get("b", Some(1.0))?)?);
                (D::Gamma { a, b }, "gamma", json!({"a": a, "b": b}))
            }
            "beta" => {
                let (a, b) = (pos("a", get("a", None)?)?, pos("b", get("b", None)?)?);
                (D::Beta { a, b }, "beta", json!({"a": a, "b": b}))
            }
            "binomial" => {
                let (n, p) = (get("n", None)?, get("p", None)?);
                if !(n >= 0.0 && n == n.floor() && n <= 1e15) {
                    return Err(range("n", n, "试验次数必须是非负整数"));
                }
                if !(0.0..=1.0).contains(&p) {
                    return Err(range("p", p, "成功概率必须在 [0, 1] 内"));
                }
                (D::Binomial { n, p }, "binomial", json!({"n": n, "p": p}))
            }
            _ => {
                let lambda = get("lambda", None)?;
                if !(lambda >= 0.0 && lambda.is_finite()) {
                    return Err(range("lambda", lambda, "必须是非负的有限数"));
                }
                (D::Poisson { lambda }, "poisson", json!({"lambda": lambda}))
            }
        };
        let f = match args["function"].as_str().unwrap_or("cdf") {
            "pdf" => Func::Pdf,
            "inv" => Func::Inv,
            _ => Func::Cdf,
        };
        let upper = args.get("tail").and_then(|v| v.as_str()) == Some("upper");
        if f == Func::Pdf && args.get("tail").is_some() {
            return Err(OpError::new("E.VALIDATION.OPTION_CONFLICT", "tail 只用于 cdf 与 inv；密度函数没有上下尾之分。", "删掉 tail。").path("/tail")
                .detail("conflicting_fields", json!(["function", "tail"])).detail("mode", json!("pdf")).detail("mode_given", json!(true))
                .remedy(modify_input("remove_tail", "删除 tail", "high", false, json!([{"op": "remove", "path": "/tail"}]))));
        }
        let (key, other) = if f == Func::Inv { ("p", "x") } else { ("x", "p") };
        if args.get(other).is_some() || args.get(key).is_none() {
            let why = if f == Func::Inv { "function = inv 的输入是概率 p，不是 x。" } else { "pdf / cdf 的输入是 x；概率 p 只用于 inv。" };
            let mut e = OpError::new("E.VALIDATION.SCHEMA", why.to_string(), format!("把输入写在 {key} 里。")).path(&format!("/{key}"));
            if args.get(other).is_some() && args.get(key).is_none() {
                e = e.remedy(modify_input("rename", &format!("把 {other} 改名为 {key}"), "medium", true, json!([{"op": "remove", "path": format!("/{other}")}, {"op": "add", "path": format!("/{key}"), "value": args[other].clone()}])));
            }
            return Err(e);
        }
        let (vals, shape) = arr(&args[key], &format!("/{key}"), host)?;
        if f == Func::Inv {
            if let Some(k) = vals.iter().position(|v| !(v.is_nan() || (0.0..=1.0).contains(v))) {
                return Err(OpError::new("E.VALIDATION.RANGE", format!("p[{k}] = {} 不在 [0, 1] 内。", vals[k]), "概率必须在 [0, 1] 内。").path(&format!("/p/data/{k}")));
            }
        }
        let lim = self.meta.manifest["limits"]["max_values"].as_u64().unwrap() as usize;
        if vals.len() > lim {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("{} 个值超过上限 {lim}。", vals.len()), "分批计算。").path(&format!("/{key}")));
        }
        Ok((In { d, name, params: params.as_object().unwrap().clone(), f, upper, vals, shape }, Vec::new()))
    }

    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let mut out = Vec::with_capacity(i.vals.len());
        let (mut worst_inv, mut worst_comp) = (0.0f64, 0.0f64);
        let mut inv_ok = true;
        for (k, &v) in i.vals.iter().enumerate() {
            let r = match i.f {
                Func::Pdf => i.d.pdf(v),
                Func::Cdf => {
                    let (l, u) = i.d.cdf_pair(v);
                    if l.is_finite() && u.is_finite() {
                        worst_comp = worst_comp.max((l + u - 1.0).abs());
                    }
                    if i.upper { u } else { l }
                }
                Func::Inv => {
                    let x = i.d.inv(v, i.upper);
                    // DF-5: the quantile reproduces its probability
                    if x.is_finite() && v > 0.0 && v < 1.0 {
                        let (l, u) = i.d.cdf_pair(x);
                        if i.d.discrete() {
                            let (lp, up) = i.d.cdf_pair(x - 1.0);
                            let good = if i.upper { u <= v && !(up <= v && x > 0.0) } else { l >= v && !(lp >= v && x > 0.0) };
                            inv_ok &= good;
                        } else {
                            let got = if i.upper { u } else { l };
                            // slack: the probability moves by pdf(x)·ulp(x) when x moves by one ulp
                            let slack = 64.0 * U * v + i.d.pdf(x) * x.abs().max(f64::MIN_POSITIVE) * 8.0 * U;
                            let e = (got - v).abs() / slack;
                            worst_inv = worst_inv.max(e);
                            inv_ok &= e <= 1.0;
                        }
                    }
                    x
                }
            };
            out.push(r);
            if k % 4096 == 4095 {
                ctx.check()?;
            }
        }
        let comp_ok = worst_comp <= 8.0 * U;
        let finite = out.iter().zip(&i.vals).all(|(r, v)| r.is_finite() || v.is_nan() || v.is_infinite() || i.f == Func::Inv || (i.f == Func::Pdf && *v == 0.0));
        let fname = match i.f {
            Func::Pdf => if i.d.discrete() { "pmf" } else { "pdf" },
            Func::Cdf => "cdf",
            Func::Inv => "inv",
        };
        let values = if i.shape.is_empty() { num(out[0]) } else { json!({"dtype": "f64", "shape": i.shape, "data": out.iter().map(|v| num(*v)).collect::<Vec<_>>()}) };
        let (lo, hi) = i.d.support();
        let result = json!({
            "values": values,
            "distribution": i.name,
            "parameters": i.params,
            "function": fname,
            "tail": if i.f == Func::Pdf { Value::Null } else { json!(if i.upper { "upper" } else { "lower" }) },
            "support": [num(lo), num(hi)],
            "discrete": i.d.discrete(),
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {"complement_max": num(worst_comp), "inverse_max_over_slack": num(worst_inv),
                         "definition": "cdf：|P(X ≤ x) + P(X > x) − 1|（两者分别计算）；inv：|F(x̂) − p| / (64u·p + pdf(x̂)·|x̂|·8u)"},
            "condition": Value::Null,
            "error_estimate": {"basis": "无先验界：尾概率由不完全 Beta / Gamma 函数或 erfc 直接计算，保持相对精度；golden 上相对误差见 profile 10.79"},
            "checks": {
                "all_finite": finite,
                "complement_consistent": if i.f == Func::Cdf { json!(comp_ok) } else { Value::Null },
                "inverse_consistent": if i.f == Func::Inv { json!(inv_ok) } else { Value::Null },
            },
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {}
        });
        Ok(Output { result, trust, warnings: Vec::new() })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aeoi_core::DynOperator;

    fn call(args: Value) -> Value {
        DistEval::new().call(&args, &HostCtx::default())
    }

    #[test]
    fn spot_values() {
        let v = |e: Value| e["result"]["values"].as_f64().unwrap();
        // Φ(−1.96)·2, Φ⁻¹(0.975), upper tail of N(0,1) at 10, χ²(3) cdf at 2, Poisson(4) cdf at 2
        assert!((v(call(json!({"distribution": "normal", "function": "cdf", "x": -1.959963984540054}))) - 0.025).abs() < 1e-15);
        assert!((v(call(json!({"distribution": "normal", "function": "inv", "p": 0.975}))) - 1.959963984540054).abs() < 2e-15);
        let up = v(call(json!({"distribution": "normal", "function": "cdf", "x": 10.0, "tail": "upper"})));
        assert!((up / 7.619853024160527e-24 - 1.0).abs() < 1e-13, "{up:e}");
        let c = v(call(json!({"distribution": "chi2", "parameters": {"nu": 3}, "function": "cdf", "x": 2.0})));
        assert!((c - 0.42759329552912023).abs() < 1e-15, "{c}");
        let p = v(call(json!({"distribution": "poisson", "parameters": {"lambda": 4}, "function": "cdf", "x": 2.0})));
        assert!((p - 13.0 * (-4.0f64).exp()).abs() < 1e-15, "{p}");
        let k = v(call(json!({"distribution": "binomial", "parameters": {"n": 10, "p": 0.3}, "function": "inv", "p": 0.5})));
        assert_eq!(k, 3.0);
    }
}
