//! optim.linear.intlinprog — mixed-integer linear programming (spec 10.87, v0.4.59).
//!
//! MATLAB: `x = intlinprog(f, intcon, A, b, Aeq, beq, lb, ub)`.  Objective vectors and matrices use
//! the Matrix encoding.  `intcon` is a 1-based vector of integer-variable indices; internally it is
//! converted to zero-based and sorted.  The solver is the branch-and-bound kernel on the shared
//! two-phase simplex (`kernels::milp` + `kernels::lp`); see that kernel for the search rules.
use aeoi_core::error::{ask_user, modify_input, OpError, Warning};
use aeoi_core::kernels::milp;
use aeoi_core::matrix::{parse_array, to_real_matrix, Array, Elems};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(Intlinprog, "optim.linear.intlinprog");

const PRIMAL_TOL: f64 = 1e-8;
const DEFAULT_MAX_NODES: usize = 10_000_000;

pub struct In {
    f: Vec<f64>,
    a: Vec<Vec<f64>>,
    b: Vec<f64>,
    aeq: Vec<Vec<f64>>,
    beq: Vec<f64>,
    lb: Vec<f64>,
    ub: Vec<f64>,
    intcon: Vec<usize>,      // zero-based, sorted
    intcon_echo: Vec<usize>, // one-based, input order
    integer_tolerance: f64,
    relative_gap_tolerance: f64,
    max_nodes: usize,
    max_lp_iterations: usize,
}

fn vector(
    v: &Value,
    path: &str,
    host: &HostCtx,
    allow_inf: bool,
    expected: Option<usize>,
) -> Result<Vec<f64>, OpError> {
    let arr = parse_array(v, path, host, allow_inf)?;
    let d = match arr {
        Array::Dense(d) => d,
        Array::Sparse(_) => {
            return Err(OpError::new(
                "E.VALIDATION.DTYPE",
                "这个字段不接受稀疏编码；只有 A / Aeq 支持稀疏稠密化。",
                "把该向量写成稠密 Matrix 对象（{dtype, shape, data}）。",
            )
            .path(path))
        }
    };
    if d.shape.len() != 1 {
        return Err(OpError::new(
            "E.VALIDATION.SHAPE",
            format!("{path} 的 shape 是 {:?}；要求一维 [k]。", d.shape),
            "把向量写成 shape [k] 的 Matrix 对象。",
        )
        .path(&format!("{path}/shape"))
        .detail("shape", json!(d.shape)));
    }
    let data: Vec<f64> = match &d.data {
        Elems::F64(x) => x.clone(),
        Elems::I64(x) => x.iter().map(|&t| t as f64).collect(),
        Elems::C128(_) => {
            return Err(OpError::new(
                "E.VALIDATION.DTYPE",
                format!("{path} 是复数（c128）；intlinprog 只接受实数数据。"),
                "把实部和虚部分别作为不同变量，或用 2n 维实块重写。",
            )
            .path(&format!("{path}/dtype")))
        }
        Elems::Bool(_) => {
            return Err(OpError::new(
                "E.VALIDATION.DTYPE",
                format!("{path} 的 dtype 是 bool，需要数值。"),
                "把它转成 f64。",
            )
            .path(&format!("{path}/dtype")))
        }
    };
    if let Some(n) = expected {
        if data.len() != n {
            return Err(OpError::new(
                "E.VALIDATION.SHAPE",
                format!("{path} 有 {} 个元素，应为 {n} 个。", data.len()),
                "检查向量长度。",
            )
            .path(&format!("{path}/shape"))
            .detail("expected_length", json!(n)));
        }
    }
    if allow_inf {
        if let Some(k) = data.iter().position(|x| x.is_nan()) {
            return Err(OpError::new(
                "E.VALIDATION.NON_FINITE",
                format!("{path} 的第 {k} 个元素是 NaN；边界无界请写 \"Inf\" / \"-Inf\"。"),
                "把 NaN 改成数值或 ±Inf。",
            )
            .path(&format!("{path}/data/{k}")));
        }
    }
    Ok(data)
}

fn matrix(
    v: &Value,
    path: &str,
    host: &HostCtx,
    warnings: &mut Vec<Warning>,
    max_dense: usize,
) -> Result<(usize, usize, Vec<Vec<f64>>), OpError> {
    let arr = parse_array(v, path, host, false)?;
    match &arr {
        Array::Dense(d) if d.shape.len() != 2 => {
            return Err(OpError::new(
                "E.VALIDATION.SHAPE",
                format!("{path} 的 shape 是 {:?}；要求二维矩阵 [m, n]。", d.shape),
                "按 row-major 写成 shape [m, n] 的 Matrix 对象。",
            )
            .path(&format!("{path}/shape")))
        }
        _ => {}
    }
    let m = to_real_matrix(&arr, path, warnings, max_dense)?;
    let rows = m.nrows();
    let cols = m.ncols();
    let data = (0..rows)
        .map(|i| (0..cols).map(|j| m[(i, j)]).collect())
        .collect();
    Ok((rows, cols, data))
}

fn opt_f64(args: &Value, key: &str, default: f64) -> Result<f64, OpError> {
    match args.get(key) {
        None => Ok(default),
        Some(v) => v.as_f64().ok_or_else(|| {
            OpError::new(
                "E.VALIDATION.SCHEMA",
                format!("/{key} 要是数。"),
                "按 schema 给出数值。",
            )
            .path(&format!("/{key}"))
        }),
    }
}

fn opt_u64(args: &Value, key: &str, default: usize) -> Result<usize, OpError> {
    match args.get(key) {
        None => Ok(default),
        Some(v) => v.as_u64().map(|x| x as usize).ok_or_else(|| {
            OpError::new(
                "E.VALIDATION.SCHEMA",
                format!("/{key} 要是非负整数。"),
                "按 schema 给出整数。",
            )
            .path(&format!("/{key}"))
        }),
    }
}

fn mat_vec(v: &[f64]) -> Value {
    json!({
        "dtype": "f64",
        "shape": [v.len()],
        "data": v.iter().map(|x| num(*x)).collect::<Vec<_>>()
    })
}

fn dot(a: &[f64], x: &[f64]) -> f64 {
    aeoi_core::kernels::sum::neumaier(a.iter().zip(x).map(|(p, q)| p * q))
}

/// Scaled primal violation used by the operator and the conformance rule:
///   inequality |max(0, a·x − b)| / max(1, |b|, ‖a‖∞·‖x‖∞),
///   equality   |a·x − b| / max(1, |b|, ‖a‖∞·‖x‖∞),
///   bounds     max(0, lb − x) / max(1, |lb|, |x|), etc.
fn primal_violation(i: &In, x: &[f64]) -> f64 {
    let xmax = x.iter().fold(0.0f64, |m, v| m.max(v.abs()));
    let mut worst = 0.0f64;
    let row_scale = |row: &[f64], rhs: f64| {
        let r = row.iter().fold(0.0f64, |m, v| m.max(v.abs()));
        rhs.abs().max(1.0).max(r * xmax)
    };
    for (row, rhs) in i.a.iter().zip(&i.b) {
        let ax = dot(row, x);
        worst = worst.max((ax - rhs).max(0.0) / row_scale(row, *rhs));
    }
    for (row, rhs) in i.aeq.iter().zip(&i.beq) {
        let ax = dot(row, x);
        worst = worst.max((ax - rhs).abs() / row_scale(row, *rhs));
    }
    for j in 0..x.len() {
        if i.lb[j].is_finite() {
            let d = (i.lb[j] - x[j]).max(0.0);
            worst = worst.max(d / i.lb[j].abs().max(x[j].abs()).max(1.0));
        }
        if i.ub[j].is_finite() {
            let d = (x[j] - i.ub[j]).max(0.0);
            worst = worst.max(d / i.ub[j].abs().max(x[j].abs()).max(1.0));
        }
    }
    worst
}

impl Operator for Intlinprog {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let mut warnings = Vec::new();
        let f = vector(&args["f"], "/f", host, false, None)?;
        let n = f.len();
        if n == 0 {
            return Err(OpError::new(
                "E.VALIDATION.SHAPE",
                "f 是空的；目标向量至少有一个分量。",
                "给出 f [n]，n ≥ 1。",
            )
            .path("/f/shape"));
        }
        let max_vars = self.meta.manifest["limits"]["max_variables"].as_u64().unwrap() as usize;
        if n > max_vars {
            return Err(OpError::new(
                "E.RESOURCE.INPUT_TOO_LARGE",
                format!("变量数 {n} 超过上限 {max_vars}（稠密分支定界）。"),
                "减少变量，或先把问题化简；本版本不做稀疏 / cuts / presolve。",
            )
            .path("/f/shape"));
        }
        let intcon_v = vector(&args["intcon"], "/intcon", host, false, None)?;
        if intcon_v.is_empty() {
            return Err(OpError::new(
                "E.VALIDATION.SHAPE",
                "intcon 是空的；至少指定一个整数变量。",
                "只含连续变量的问题请直接用 optim.linear.linprog。",
            )
            .path("/intcon/shape"));
        }
        let mut seen = vec![false; n];
        let mut intcon0 = Vec::with_capacity(intcon_v.len());
        let mut intcon_echo = Vec::with_capacity(intcon_v.len());
        for (k, &v) in intcon_v.iter().enumerate() {
            if !v.is_finite() {
                return Err(OpError::new(
                    "E.VALIDATION.NON_FINITE",
                    format!("intcon 的第 {k} 个元素不是有限数。"),
                    "整数下标必须是 1..n 内的整数。",
                )
                .path(&format!("/intcon/data/{k}")));
            }
            let r = v.round();
            if (v - r).abs() > 1e-12 * r.abs().max(1.0) {
                return Err(OpError::new(
                    "E.VALIDATION.RANGE",
                    format!("intcon 的第 {k} 个元素 {v} 不是整数。"),
                    "intcon 是 1-based 的列下标列表。",
                )
                .path(&format!("/intcon/data/{k}")));
            }
            if r < 1.0 || r > n as f64 {
                return Err(OpError::new(
                    "E.VALIDATION.RANGE",
                    format!("intcon 的第 {k} 个元素 {r} 不在 1..{n} 内。"),
                    "intcon 是 1-based 的列下标列表。",
                )
                .path(&format!("/intcon/data/{k}"))
                .detail("n", json!(n)));
            }
            let j = r as usize - 1;
            if seen[j] {
                return Err(OpError::new(
                    "E.VALIDATION.RANGE",
                    format!("intcon 的第 {k} 个元素 {r} 重复。"),
                    "每个整数变量只列一次。",
                )
                .path(&format!("/intcon/data/{k}")));
            }
            seen[j] = true;
            intcon0.push(j);
            intcon_echo.push(r as usize);
        }
        intcon0.sort_unstable();

        // A / b and Aeq / beq: either both are absent or both are present.  Empty matrices
        // (0 rows) are accepted without the matching right-hand side.
        let a_present = args.get("A").is_some_and(|v| !v.is_null());
        let b_present = args.get("b").is_some_and(|v| !v.is_null());
        let aeq_present = args.get("Aeq").is_some_and(|v| !v.is_null());
        let beq_present = args.get("beq").is_some_and(|v| !v.is_null());
        let mut a = Vec::new();
        let mut b = Vec::new();
        let mut aeq = Vec::new();
        let mut beq = Vec::new();
        if a_present {
            let (m, cols, rows) =
                matrix(&args["A"], "/A", host, &mut warnings, self.meta.max_dense("/A"))?;
            if cols != n {
                return Err(OpError::new(
                    "E.VALIDATION.SHAPE",
                    format!("A 有 {cols} 列，f 有 {n} 个分量。"),
                    "A 的列数必须等于变量数。",
                )
                .path("/A/shape")
                .detail("columns", json!(cols))
                .detail("n", json!(n)));
            }
            a = rows;
            if b_present {
                b = vector(&args["b"], "/b", host, false, Some(m))?;
            } else if m != 0 {
                return Err(OpError::new(
                    "E.VALIDATION.SHAPE",
                    "给了 A 但没给 b。",
                    "每条不等式约束需要一个右端项；或把 A、b 都省略。",
                )
                .path("/b"));
            }
        } else if b_present {
            let bv = vector(&args["b"], "/b", host, false, None)?;
            if !bv.is_empty() {
                return Err(OpError::new(
                    "E.VALIDATION.SHAPE",
                    "给了 b 但没给 A。",
                    "给出对应的 A，或把 b 也省略。",
                )
                .path("/A"));
            }
            b = bv;
        }
        if aeq_present {
            let (m, cols, rows) =
                matrix(&args["Aeq"], "/Aeq", host, &mut warnings, self.meta.max_dense("/Aeq"))?;
            if cols != n {
                return Err(OpError::new(
                    "E.VALIDATION.SHAPE",
                    format!("Aeq 有 {cols} 列，f 有 {n} 个分量。"),
                    "Aeq 的列数必须等于变量数。",
                )
                .path("/Aeq/shape")
                .detail("columns", json!(cols))
                .detail("n", json!(n)));
            }
            aeq = rows;
            if beq_present {
                beq = vector(&args["beq"], "/beq", host, false, Some(m))?;
            } else if m != 0 {
                return Err(OpError::new(
                    "E.VALIDATION.SHAPE",
                    "给了 Aeq 但没给 beq。",
                    "每条等式约束需要一个右端项；或把 Aeq、beq 都省略。",
                )
                .path("/beq"));
            }
        } else if beq_present {
            let bv = vector(&args["beq"], "/beq", host, false, None)?;
            if !bv.is_empty() {
                return Err(OpError::new(
                    "E.VALIDATION.SHAPE",
                    "给了 beq 但没给 Aeq。",
                    "给出对应的 Aeq，或把 beq 也省略。",
                )
                .path("/Aeq"));
            }
            beq = bv;
        }
        let max_cons = self.meta.manifest["limits"]["max_constraints"].as_u64().unwrap() as usize;
        if a.len() + aeq.len() > max_cons {
            return Err(OpError::new(
                "E.RESOURCE.INPUT_TOO_LARGE",
                format!("不等式与等式约束共 {} 行，超过上限 {max_cons}（稠密分支定界）。", a.len() + aeq.len()),
                "减少约束；本版本不做稀疏处理。",
            )
            .path("/A/shape"));
        }

        let lb = match args.get("lb").filter(|v| !v.is_null()) {
            Some(v) => vector(v, "/lb", host, true, Some(n))?,
            None => vec![f64::NEG_INFINITY; n],
        };
        let ub = match args.get("ub").filter(|v| !v.is_null()) {
            Some(v) => vector(v, "/ub", host, true, Some(n))?,
            None => vec![f64::INFINITY; n],
        };
        if let Some(j) = (0..n).find(|&j| {
            lb[j] > ub[j] || lb[j] == f64::INFINITY || ub[j] == f64::NEG_INFINITY
        }) {
            return Err(OpError::new(
                "E.DOMAIN.INFEASIBLE",
                format!("第 {j} 个变量的边界不相容：lb = {}，ub = {}。", lb[j], ub[j]),
                "检查边界；无界写 \"Inf\" / \"-Inf\"。",
            )
            .path(&format!("/lb/data/{j}"))
            .remedy(ask_user("bounds", "这个变量的取值范围是什么？")));
        }

        let integer_tolerance = opt_f64(args, "integer_tolerance", 1e-5)?;
        if !(integer_tolerance > 0.0 && integer_tolerance < 0.5) {
            return Err(OpError::new(
                "E.VALIDATION.RANGE",
                "integer_tolerance 必须在 (0, 0.5) 内。",
                "整数容差是判定 x_j 已接近整数的最大偏差；缺省 1e-5。",
            )
            .path("/integer_tolerance"));
        }
        let relative_gap_tolerance = opt_f64(args, "relative_gap_tolerance", 1e-4)?;
        if !(0.0..=1.0).contains(&relative_gap_tolerance) {
            return Err(OpError::new(
                "E.VALIDATION.RANGE",
                "relative_gap_tolerance 必须在 [0, 1] 内。",
                "缺省 1e-4，同 MATLAB；0 表示必须精确证明最优。",
            )
            .path("/relative_gap_tolerance"));
        }
        let max_nodes_limit = self.meta.manifest["limits"]["max_nodes"].as_u64().unwrap() as usize;
        let max_nodes = opt_u64(args, "max_nodes", DEFAULT_MAX_NODES.min(max_nodes_limit))?;
        if max_nodes == 0 || max_nodes > max_nodes_limit {
            return Err(OpError::new(
                "E.VALIDATION.RANGE",
                format!("max_nodes 必须在 1..={max_nodes_limit} 内。"),
                "缺省 10000000。",
            )
            .path("/max_nodes"));
        }
        let max_lp_iterations =
            self.meta.manifest["limits"]["max_lp_iterations"].as_u64().unwrap() as usize;
        Ok((
            In {
                f,
                a,
                b,
                aeq,
                beq,
                lb,
                ub,
                intcon: intcon0,
                intcon_echo,
                integer_tolerance,
                relative_gap_tolerance,
                max_nodes,
                max_lp_iterations,
            },
            warnings,
        ))
    }
    fn estimate(&self, i: &In) -> Option<Value> {
        Some(json!({
            "variables": i.f.len(),
            "constraints": i.a.len() + i.aeq.len(),
            "max_nodes": i.max_nodes,
            "note": "branch-and-bound over dense LP relaxations; actual work depends on the tree"
        }))
    }
    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let p = milp::MilpProblem {
            c: &i.f,
            a: &i.a,
            b: &i.b,
            aeq: &i.aeq,
            beq: &i.beq,
            lb: &i.lb,
            ub: &i.ub,
            intcon: &i.intcon,
        };
        let opts = milp::MilpOptions {
            integer_tolerance: i.integer_tolerance,
            relative_gap_tolerance: i.relative_gap_tolerance,
            max_nodes: i.max_nodes,
            max_lp_iterations: i.max_lp_iterations,
        };
        let time_exceeded = || ctx.check().is_err();
        let sol = match milp::solve(&p, &opts, &time_exceeded) {
            Ok(s) => s,
            Err(milp::MilpError::Infeasible) => {
                return Err(OpError::new(
                    "E.DOMAIN.INFEASIBLE",
                    "没有满足约束和整数要求的解。",
                    "检查约束、边界与 intcon 是否互相矛盾；可以先用 linprog 看 LP 松弛是否可行。",
                )
                .path("/")
                .remedy(ask_user("relax", "哪些约束或整数要求可以放宽？")))
            }
            Err(milp::MilpError::Unbounded) => {
                return Err(OpError::new(
                    "E.DOMAIN.UNBOUNDED",
                    "目标函数在整数可行域上没有下界。",
                    "检查是否漏了整数变量或连续变量的上下界；本算子和 MATLAB 一样，变量缺省没有下界。",
                )
                .path("/f")
                .remedy(ask_user("bounded", "是否漏了变量的上下界或某个约束？")))
            }
            Err(milp::MilpError::LpIterationLimit) => {
                return Err(OpError::new(
                    "E.NUMERICAL.NO_CONVERGENCE",
                    "某个 LP 松弛的单纯形迭代达到上限。",
                    "问题可能高度退化；缩小规模或改写约束。",
                )
                .path("/")
                .remedy(ask_user("degenerate", "约束是否高度退化或线性相关？")))
            }
            Err(milp::MilpError::NodeLimitNoIncumbent { nodes, lp_iterations }) => {
                let new = (i.max_nodes.saturating_mul(2)).min(10_000_000);
                let mut e = OpError::new(
                    "E.RESOURCE.COMPUTE_LIMIT",
                    format!(
                        "分支定界达到 max_nodes = {} 时还没有找到整数可行解（已求解 {nodes} 个节点）。",
                        i.max_nodes
                    ),
                    "增大 max_nodes，或增加更强的约束 / 上下界；本版本没有 cuts / presolve。",
                )
                .path("/max_nodes")
                .detail("nodes", json!(nodes))
                .detail("lp_iterations", json!(lp_iterations));
                if new > i.max_nodes {
                    e = e.remedy(modify_input(
                        "more_nodes",
                        "把 max_nodes 加倍",
                        "medium",
                        false,
                        json!([{"op": "add", "path": "/max_nodes", "value": new}]),
                    ));
                }
                return Err(e.remedy(ask_user("hard_milp", "问题是否很难，或约束之间是否存在隐藏矛盾？")));
            }
            Err(milp::MilpError::TimeLimitNoIncumbent { nodes, lp_iterations }) => {
                return Err(OpError::new(
                    "E.RESOURCE.TIMEOUT",
                    format!(
                        "达到 exec.timeout_ms 时还没有找到整数可行解（已求解 {nodes} 个节点）。"
                    ),
                    "增大 exec.timeout_ms，或增加更强的约束 / 上下界；本版本没有 cuts / presolve。",
                )
                .path("/exec/timeout_ms")
                .detail("nodes", json!(nodes))
                .detail("lp_iterations", json!(lp_iterations))
                .remedy(ask_user("longer", "是否可以把 exec.timeout_ms 调大后重试？")))
            }
            Err(milp::MilpError::Overflow) => {
                return Err(OpError::new(
                    "E.NUMERICAL.OVERFLOW",
                    "目标值或中间量超出 f64 的表示范围。",
                    "缩放目标系数 / 约束，或收紧变量边界后重试。",
                )
                .path("/f"))
            }
        };
        let primal = primal_violation(&i, &sol.x);
        let integer = i
            .intcon
            .iter()
            .map(|&j| (sol.x[j] - sol.x[j].round()).abs())
            .fold(0.0f64, f64::max);
        let all_finite = sol.x.iter().all(|v| v.is_finite())
            && sol.fval.is_finite()
            && sol.relative_gap.is_finite()
            && sol.absolute_gap.is_finite();
        if !sol.fval.is_finite() || !sol.relative_gap.is_finite() || !sol.absolute_gap.is_finite() {
            return Err(OpError::new(
                "E.NUMERICAL.OVERFLOW",
                "分支定界的上界或间隙溢出 f64。",
                "缩放问题数据或收紧边界后重试。",
            )
            .path("/f"));
        }
        let proven = sol.optimal && sol.relative_gap <= i.relative_gap_tolerance;
        let reason = match sol.status {
            milp::MilpStatus::Optimal => "optimal",
            milp::MilpStatus::NodeLimit => "node_limit",
            milp::MilpStatus::TimeLimit => "time_limit",
        };
        let result = json!({
            "x": mat_vec(&sol.x),
            "fval": num(sol.fval),
            "relative_gap": num(sol.relative_gap),
            "absolute_gap": num(sol.absolute_gap),
            "optimal": sol.optimal,
            "nodes": sol.nodes,
            "lp_iterations": sol.lp_iterations,
            "bounds_used": {"lb": mat_vec(&i.lb), "ub": mat_vec(&i.ub)},
            "intcon": i.intcon_echo,
            "integer_tolerance": num(i.integer_tolerance),
            "relative_gap_tolerance": num(i.relative_gap_tolerance),
            "max_nodes": i.max_nodes
        });
        let trust = json!({
            "convergence": {"applicable": true, "converged": sol.optimal, "iterations": sol.nodes, "reason": reason},
            "residual": {
                "primal_violation": num(primal),
                "integer_violation": num(integer),
                "primal_threshold": PRIMAL_TOL,
                "integer_tolerance": num(i.integer_tolerance),
                "definition": "max of scaled (A x - b), |Aeq x - beq| and bound violations; integer_violation = max |x_j - round(x_j)| over intcon"
            },
            "condition": {"applicable": false},
            "error_estimate": {
                "applicable": true,
                "basis": "a_posteriori",
                "relative_gap": num(sol.relative_gap),
                "absolute_gap": num(sol.absolute_gap),
                "note": "相对间隙 (U - L) / (|U| + 1)，U 为当前最好整数可行解，L 为分支定界的 LP 下界"
            },
            "checks": {
                "primal_feasible": primal <= PRIMAL_TOL,
                "integer_feasible": integer <= i.integer_tolerance,
                "proven_optimal": proven,
                "all_finite": all_finite
            },
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {
                "method": "分支定界（best-bound、most-fractional、无 cuts / presolve）+ 两阶段稠密单纯形；整数容差与相对间隙容差",
                "nodes": sol.nodes,
                "lp_iterations": sol.lp_iterations,
                "lower_bound": num(sol.lower_bound),
                "upper_bound": num(sol.upper_bound)
            }
        });
        Ok(Output { result, trust, warnings: Vec::new() })
    }
}
