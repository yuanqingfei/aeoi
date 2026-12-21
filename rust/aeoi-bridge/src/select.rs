//! Tool selection: give the model only the tool groups a question needs.
//!
//! With every operator declared (101 tools, ≈ 104 k input tokens on Gemini), each model step re-sends
//! all declarations; small models also misformat calls more often when the list is long. Here the
//! question is matched against keyword lists of seven groups (the categories of `roadmap/targets.py`):
//! Chinese terms, English terms and MATLAB function names. The groups whose tools already appear in
//! the conversation stay loaded (follow-up questions without keywords). A meta tool,
//! `aeoi_load_tools`, lets the model add a group it finds missing; when nothing matches, every tool
//! is declared, as before. Selection changes only which declarations the model sees: any call is
//! still executed by the same bridge, and no operator, schema or envelope changes.
use crate::schema_conv::to_gemini;
use crate::tools::ToolDef;
use serde_json::{json, Value};
use std::collections::BTreeMap;

pub const META_TOOL: &str = "aeoi_load_tools";

fn short_title(title: &str) -> &str {
    title.split(['（', '(']).next().unwrap_or(title).trim()
}

pub struct Group {
    pub id: &'static str,
    pub title: &'static str,
    /// Operator id prefixes (`control.` …) belonging to the group.
    pub prefixes: &'static [&'static str],
    /// Substrings (CJK and multi-word phrases) matched anywhere.
    pub phrases: &'static [&'static str],
    /// ASCII words (MATLAB names, English terms) matched as whole words, case-insensitive.
    pub words: &'static [&'static str],
}

pub const GROUPS: &[Group] = &[
    Group {
        id: "control",
        title: "Control (transfer functions, state space, time and frequency response, stability margins, LQR / pole placement / PID, Lyapunov, balanced and minimal realization, discretization)",
        prefixes: &["control."],
        phrases: &["传递函数", "传函", "状态空间", "极点", "零点", "阶跃", "冲激", "脉冲响应", "伯德", "波特", "奈奎斯特", "裕度", "闭环", "开环", "反馈", "极点配置", "控制器", "可控", "可观", "能控", "能观", "李雅普诺夫", "平衡实现", "Hankel", "离散化", "零阶保持", "时滞", "超调", "调节时间", "上升时间", "峰值时间", "稳态误差", "根轨迹", "灵敏度", "控制系统", "频率响应", "(s)", "(z)", "s^2"],
        words: &["bode", "nyquist", "margin", "allmargin", "lqr", "dlqr", "place", "acker", "pid", "pidtune", "ctrb", "obsv", "lyap", "dlyap", "c2d", "d2c", "zoh", "tustin", "pade", "step", "impulse", "lsim", "initial", "stepinfo", "tf", "ss", "zpk", "feedback", "series", "parallel", "pole", "zero", "rlocus", "minreal", "balreal", "nichols", "loopsens"],
    },
    Group {
        id: "linalg",
        title: "Linear algebra (inverse, determinant, eigenvalues, SVD, rank, norms, condition number, LU / QR / Cholesky / Schur, matrix exponential / square root / logarithm, linear systems)",
        prefixes: &["linalg."],
        phrases: &["矩阵", "逆", "行列式", "特征值", "特征向量", "奇异值", "秩", "伪逆", "条件数", "范数", "分解", "矩阵指数", "线性方程", "方程组", "零空间", "正交", "子空间", "最小二乘", "\\b", "A\\"],
        words: &["matrix", "inv", "det", "eig", "eigenvalue", "eigenvalues", "svd", "rank", "pinv", "cond", "norm", "chol", "cholesky", "lu", "qr", "schur", "expm", "logm", "sqrtm", "linsolve", "mldivide", "null", "orth", "trace"],
    },
    Group {
        id: "signal",
        title: "Signal processing (FFT, power spectra, filter design and filtering, convolution, correlation, peaks, time-frequency analysis, Hilbert transform, resampling)",
        prefixes: &["signal."],
        phrases: &["信号", "滤波", "巴特沃斯", "切比雪夫", "椭圆滤波", "频谱", "傅里叶", "功率谱", "周期图", "窗函数", "卷积", "互相关", "自相关", "峰值", "时频", "包络", "采样率", "采样频率", "重采样", "升采样", "降采样", "抽取", "截止频率", "通带", "阻带"],
        words: &["fft", "ifft", "fft2", "ifft2", "filter", "filtfilt", "butter", "cheby1", "cheby2", "ellip", "fir1", "freqz", "iir", "fir", "psd", "pwelch", "periodogram", "spectrogram", "window", "hann", "hamming", "conv", "xcorr", "findpeaks", "hilbert", "resample", "decimate", "signal"],
    },
    Group {
        id: "fit",
        title: "Polynomials, interpolation and fitting (roots / polyval / polyfit / residue / deconv, interp1 / interp2 / spline / griddata, nonlinear curve fitting)",
        prefixes: &["fit.", "interp."],
        phrases: &["多项式", "插值", "散点", "样条", "拟合", "曲线拟合", "多项式的根"],
        words: &["poly", "polyfit", "polyval", "roots", "residue", "deconv", "interp", "interp1", "interp2", "spline", "pchip", "makima", "griddata", "lsqcurvefit", "fit"],
    },
    Group {
        id: "calculus",
        title: "Calculus and differential equations (numerical integration, double integrals, trapezoidal rule, numerical derivatives / gradients, ODE initial- and boundary-value problems, scalar parabolic PDEs)",
        prefixes: &["calculus.", "ode.", "pde."],
        phrases: &["积分", "梯形", "导数", "微分", "梯度", "边值问题", "偏微分", "热传导", "抛物型", "微分方程", "常微分", "初值问题", "数值解"],
        words: &["integral", "integral2", "quad", "trapz", "cumtrapz", "gradient", "diff", "ode", "ode45", "ode23", "ode15s", "bvp", "bvp4c", "pdepe", "pde", "derivative"],
    },
    Group {
        id: "optim",
        title: "Nonlinear equations and optimization (fzero / fsolve, fminbnd / fminsearch / fminunc / fmincon, linprog / intlinprog / quadprog, least squares)",
        prefixes: &["nonlinear.", "optim."],
        phrases: &["优化", "最小化", "最大化", "极小", "极大", "最小值", "最大值", "线性规划", "二次规划", "整数规划", "约束", "非线性方程", "求根", "解方程", "方程的根", "函数的零点", "最小二乘"],
        words: &["fzero", "fsolve", "fminbnd", "fminsearch", "fminunc", "fmincon", "linprog", "quadprog", "intlinprog", "lsqnonlin", "lsqlin", "lsqnonneg", "minimize", "optimize", "optimization"],
    },
    Group {
        id: "stats",
        title: "Statistics (mean / standard deviation / variance / skewness / kurtosis / mode, quantiles, covariance and correlation, histograms, regression, probability distributions, t-tests, principal components)",
        prefixes: &["stats."],
        phrases: &["基准剂量", "剂量反应", "剂量响应", "统计", "均值", "平均", "标准差", "方差", "偏度", "峰度", "众数", "中位数", "分位数", "百分位", "协方差", "相关系数", "直方图", "回归", "分布", "正态", "概率", "检验", "显著", "p 值", "p值", "置信区间", "卡方", "泊松", "二项", "样本", "主成分", "降维"],
        words: &["bmd", "bmdl", "bmdu", "mean", "std", "var", "skewness", "kurtosis", "mode", "median", "quantile", "prctile", "cov", "corrcoef", "histcounts", "histogram", "regress", "fitlm", "normcdf", "normpdf", "norminv", "tcdf", "tinv", "chi2cdf", "chi2inv", "fcdf", "finv", "expcdf", "gamcdf", "betacdf", "binocdf", "binopdf", "poisscdf", "poisspdf", "cdf", "pdf", "ttest", "ttest2", "pca", "statistics"],
    },
];

pub fn group(id: &str) -> Option<&'static Group> {
    GROUPS.iter().find(|g| g.id == id)
}

/// The group an operator belongs to (by id prefix).
pub fn group_of(operator_id: &str) -> Option<&'static str> {
    GROUPS.iter().find(|g| g.prefixes.iter().any(|p| operator_id.starts_with(p))).map(|g| g.id)
}

fn ascii_words(text: &str) -> Vec<String> {
    text.split(|c: char| !(c.is_ascii_alphanumeric() || c == '_')).filter(|w| !w.is_empty()).map(|w| w.to_ascii_lowercase()).collect()
}

/// Groups whose keywords occur in `text`, in `GROUPS` order. A MATLAB-style matrix literal
/// (`[1 2; 3 4]`) also selects linear algebra.
pub fn match_groups(text: &str) -> Vec<&'static str> {
    let words = ascii_words(text);
    let lower = text.to_lowercase();
    let mut out: Vec<&'static str> = GROUPS
        .iter()
        .filter(|g| g.phrases.iter().any(|p| lower.contains(&p.to_lowercase())) || g.words.iter().any(|w| words.iter().any(|x| x == w)))
        .map(|g| g.id)
        .collect();
    let literal = text.find('[').and_then(|i| text[i..].find(']').map(|j| &text[i..i + j])).map(|s| s.contains(';')).unwrap_or(false);
    if literal && !out.contains(&"linalg") {
        out.push("linalg");
        out.sort_by_key(|id| GROUPS.iter().position(|g| g.id == *id));
    }
    out
}

/// Which groups to declare for a question.
#[derive(Debug, Clone, PartialEq, serde::Serialize, serde::Deserialize)]
pub struct Selection {
    /// Selected group ids (empty when `all`).
    pub groups: Vec<String>,
    /// Every tool is declared (nothing matched, or selection is off).
    pub all: bool,
}

impl Selection {
    pub fn everything() -> Selection {
        Selection { groups: vec![], all: true }
    }
    pub fn includes(&self, operator_id: &str) -> bool {
        self.all || group_of(operator_id).map(|g| self.groups.iter().any(|x| x == g)).unwrap_or(true)
    }
}

/// Select for `question`, keeping the groups of tools already called in the conversation
/// (`called_tools`: tool names or operator ids). No match at all → every tool.
pub fn select(tools: &[ToolDef], question: &str, called_tools: &[String]) -> Selection {
    let mut groups: Vec<String> = match_groups(question).into_iter().map(String::from).collect();
    for name in called_tools {
        if let Some(t) = tools.iter().find(|t| &t.name == name || &t.operator_id == name) {
            if let Some(g) = group_of(&t.operator_id) {
                if !groups.iter().any(|x| x == g) {
                    groups.push(g.to_string());
                }
            }
        }
    }
    if groups.is_empty() {
        return Selection::everything();
    }
    groups.sort_by_key(|id| GROUPS.iter().position(|g| g.id == id.as_str()));
    Selection { groups, all: false }
}

/// The declarations to send: the selected tools plus the meta tool (when not everything is loaded).
pub fn declared(tools: &[ToolDef], sel: &Selection) -> Vec<ToolDef> {
    if sel.all {
        return tools.to_vec();
    }
    let mut out: Vec<ToolDef> = tools.iter().filter(|t| sel.includes(&t.operator_id)).cloned().collect();
    out.push(meta_tool(sel));
    out
}

/// `aeoi_load_tools`: lists the groups not yet loaded; the model calls it to add them.
pub fn meta_tool(sel: &Selection) -> ToolDef {
    let missing: Vec<&Group> = GROUPS.iter().filter(|g| !sel.groups.iter().any(|x| x == g.id)).collect();
    let loaded: Vec<&str> = sel.groups.iter().filter_map(|id| group(id).map(|g| short_title(g.title))).collect();
    let description = format!(
        "[aeoi.meta] To save context, this turn includes only some AEOI tools (loaded: {}). If the calculation you need is not among them, call this tool to load that category; the new tools are available on the next turn. Do not compute the result yourself or invent numbers because a tool is missing. Categories you can load: {}. This tool does not compute anything.",
        loaded.join(", "),
        missing.iter().map(|g| format!("{} = {}", g.id, g.title)).collect::<Vec<_>>().join("; ")
    );
    let ids: Vec<&str> = missing.iter().map(|g| g.id).collect();
    let js = json!({
        "type": "object",
        "properties": {"categories": {"type": "array", "items": {"type": "string", "enum": if ids.is_empty() { GROUPS.iter().map(|g| g.id).collect() } else { ids }}, "description": "Category ids to load"}},
        "required": ["categories"]
    });
    let mut losses = vec![];
    let g = to_gemini(&js, &mut losses);
    ToolDef {
        name: META_TOOL.into(),
        operator_id: "aeoi.meta.load_tools".into(),
        title: "Load tool groups".into(),
        description,
        json_schema: js,
        gemini_schema: g,
        losses,
        user_fields: vec![],
        user_units: BTreeMap::new(),
    }
}

/// Apply a model's `aeoi_load_tools` call: returns the tool response for the model and the event
/// payload for the trace; `sel` is extended in place.
pub fn load_tools(tools: &[ToolDef], sel: &mut Selection, args: &Value) -> Value {
    let asked: Vec<String> = args["categories"].as_array().map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect()).unwrap_or_default();
    let mut added = vec![];
    let mut unknown = vec![];
    for id in &asked {
        if group(id).is_none() {
            unknown.push(id.clone());
        } else if !sel.groups.iter().any(|x| x == id) {
            sel.groups.push(id.clone());
            added.push(id.clone());
        }
    }
    sel.groups.sort_by_key(|id| GROUPS.iter().position(|g| g.id == id.as_str()));
    let new_tools: Vec<&str> = tools.iter().filter(|t| group_of(&t.operator_id).map(|g| added.iter().any(|a| a == g)).unwrap_or(false)).map(|t| t.name.as_str()).collect();
    let mut r = json!({
        "status": "ok",
        "loaded": added,
        "now_available": new_tools,
        "note": if added.is_empty() { "No new category to load (already loaded, or the category id is unknown)." } else { "Loaded; you can call these tools on the next turn." },
    });
    if !unknown.is_empty() {
        r["unknown_categories"] = json!(unknown);
        r["valid_categories"] = json!(GROUPS.iter().map(|g| g.id).collect::<Vec<_>>());
    }
    r
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::tools::Bridge;

    #[test]
    fn every_operator_has_a_group() {
        let b = Bridge::new();
        for t in &b.tools {
            assert!(group_of(&t.operator_id).is_some(), "{} has no tool group", t.operator_id);
        }
    }

    #[test]
    fn questions_select_their_groups() {
        for question in ["ode15s", "bvp4c", "pdepe", "热传导", "两点边值问题"] {
            assert!(match_groups(question).contains(&"calculus"), "{question}");
        }
        assert!(match_groups("griddata").contains(&"fit"));
        assert_eq!(match_groups("如果A= [1 2; 3 4]; 那么它的逆矩阵是多少"), vec!["linalg"]);
        assert_eq!(match_groups("开环传递函数 G(s) = 4/(s(s+1)(s+2)) 的相位裕度是多少？"), vec!["control"]);
        assert_eq!(match_groups("x 的 fft 和功率谱"), vec!["signal"]);
        assert_eq!(match_groups("normcdf(3, 'upper') 是多少"), vec!["stats"]);
        assert_eq!(match_groups("用 polyfit 拟合三次多项式"), vec!["fit"]);
        assert_eq!(match_groups("求 ∫_0^1 x^2 dx 的积分"), vec!["calculus"]);
        assert_eq!(match_groups("最小化 (x-2)^2，用 fminsearch"), vec!["optim"]);
        assert!(match_groups("你好").is_empty());
        // whole words only: "lu" inside "solution" does not select linear algebra
        assert!(match_groups("a solution please").is_empty());
    }

    #[test]
    fn selection_declares_a_subset_plus_the_meta_tool() {
        let b = Bridge::new();
        let s = select(&b.tools, "A = [1 2; 3 4] 的特征值", &[]);
        assert_eq!(s, Selection { groups: vec!["linalg".into()], all: false });
        let d = declared(&b.tools, &s);
        assert!(d.len() < b.tools.len() / 2, "{} of {}", d.len(), b.tools.len());
        assert!(d.iter().any(|t| t.name == META_TOOL));
        assert!(d.iter().all(|t| t.name == META_TOOL || t.operator_id.starts_with("linalg.")));
        // nothing matched → everything, no meta tool
        let all = select(&b.tools, "随便算点什么", &[]);
        assert!(all.all);
        assert_eq!(declared(&b.tools, &all).len(), b.tools.len());
        // follow-up without keywords keeps the group of the tools already used
        let f = select(&b.tools, "那它的转置呢", &["control_lti_bode".into()]);
        assert_eq!(f.groups, vec!["control"]);
    }

    #[test]
    fn meta_tool_loads_groups() {
        let b = Bridge::new();
        let mut s = select(&b.tools, "矩阵的逆", &[]);
        let r = load_tools(&b.tools, &mut s, &json!({"categories": ["stats", "nope", "linalg"]}));
        assert_eq!(s.groups, vec!["linalg", "stats"]);
        assert_eq!(r["loaded"], json!(["stats"]));
        assert!(r["now_available"].as_array().unwrap().iter().any(|x| x == "stats_test_ttest"));
        assert_eq!(r["unknown_categories"], json!(["nope"]));
        let m = meta_tool(&s);
        assert!(!m.description.contains("stats ="), "loaded groups are not offered again");
        assert!(m.gemini_schema.is_object());
    }
}

#[cfg(test)]
mod size {
    use super::*;
    use crate::tools::Bridge;
    #[test]
    #[ignore]
    fn print_sizes() {
        let b = Bridge::new();
        let sz = |d: &[ToolDef]| d.iter().map(|t| json!({"name": t.name, "description": t.description, "parameters": t.gemini_schema}).to_string().len()).sum::<usize>();
        println!("all {} tools {} bytes", b.tools.len(), sz(&b.tools));
        for g in GROUPS {
            let s = Selection { groups: vec![g.id.into()], all: false };
            let d = declared(&b.tools, &s);
            println!("{} {} tools {} bytes", g.id, d.len(), sz(&d));
        }
    }
}
