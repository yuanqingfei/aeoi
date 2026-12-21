//! ode.bvp.solve: two-point BVP with forward AD and Lobatto IIIA.
use crate::expr::{eval_grad, expr_err, parse, Node};
use aeoi_core::{
    error::{OpError, Warning},
    kernels::bvp,
    ExecCtx, HostCtx, Operator, Output,
};
use serde_json::{json, Value};
operator_struct!(Bvp, "ode.bvp.solve");
pub struct In {
    x: Vec<f64>,
    y: Vec<f64>,
    rhs: Vec<Node>,
    bc: Vec<Node>,
    tol: f64,
}
fn eval(es: &[Node], v: &[f64], offset: usize) -> (Vec<f64>, Vec<f64>) {
    let n = v.len() - offset;
    let seeds: Vec<_> = (0..v.len()).map(|i| i.checked_sub(offset)).collect();
    let mut vals = vec![];
    let mut grads = vec![];
    for e in es {
        let (a, b) = eval_grad(e, v, &seeds, n);
        vals.push(a);
        grads.extend(b);
    }
    (vals, grads)
}
impl Operator for Bvp {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, a: &Value, _: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let arr = |name: &str| a[name].as_array().unwrap();
        let n = arr("rhs").len();
        let x: Vec<_> = arr("mesh").iter().map(|v| v.as_f64().unwrap()).collect();
        if x.windows(2)
            .any(|w| w[1] <= w[0] || !(w[1] - w[0]).is_finite())
        {
            return Err(OpError::new(
                "E.VALIDATION.RANGE",
                "mesh 应严格递增且间距有限。",
                "请检查网格。",
            )
            .path("/mesh"));
        }
        if n * x.len() > bvp::LIMIT {
            return Err(OpError::new(
                "E.RESOURCE.INPUT_TOO_LARGE",
                "未知量超过 512。",
                "请减少初始网格节点。",
            )
            .path("/mesh"));
        }
        if arr("bc").len() != n {
            return Err(
                OpError::new("E.VALIDATION.SHAPE", "边界条件数不符。", "bc 与 rhs 等长。")
                    .path("/bc"),
            );
        }
        if arr("guess").len() != x.len()
            || arr("guess")
                .iter()
                .any(|r| r.as_array().unwrap().len() != n)
        {
            return Err(OpError::new(
                "E.VALIDATION.SHAPE",
                "初猜形状不符。",
                "每行对应一个网格点，每列一个状态。",
            )
            .path("/guess"));
        }
        let y = arr("guess")
            .iter()
            .flat_map(|r| r.as_array().unwrap().iter().map(|v| v.as_f64().unwrap()))
            .collect();
        let parse_all = |key: &str, names: Vec<String>| {
            arr(key)
                .iter()
                .enumerate()
                .map(|(i, v)| {
                    let s = v.as_str().unwrap();
                    parse(s, &names).map_err(|e| expr_err(&format!("/{key}/{i}"), s, e))
                })
                .collect::<Result<Vec<_>, _>>()
        };
        let names = |prefix: &'static str| (1..=n).map(move |i| format!("{prefix}{i}"));
        let rhs = parse_all(
            "rhs",
            std::iter::once("x".to_string()).chain(names("y")).collect(),
        )?;
        let bc = parse_all("bc", names("a").chain(names("b")).collect())?;
        Ok((
            In {
                x,
                y,
                rhs,
                bc,
                tol: a["tol"].as_f64().unwrap_or(1e-4),
            },
            vec![],
        ))
    }
    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let n = i.rhs.len();
        let s = bvp::solve(
            i.x,
            i.y,
            n,
            i.tol,
            &|x, y| eval(&i.rhs, &[&[x], y].concat(), 1),
            &|_, y| eval(&i.bc, y, 0),
            &|| ctx.check(),
        )?;
        let threshold = self.meta.manifest["limits"]["min_jacobian_rcond"]
            .as_f64()
            .unwrap();
        let reliable = s.rcond >= threshold;
        let mut warnings = vec![];
        if !reliable {
            warnings.push(
                Warning::new(
                    "W.NUMERICAL.ILL_CONDITIONED",
                    "配置雅可比病态。请检查边界独立性、共振与变量尺度，勿依赖解或导数。",
                )
                .details(json!({"jacobian_rcond":s.rcond,"threshold":threshold})),
            );
        }
        let result = json!({"jacobian_rcond":s.rcond,"method":"lobatto3a","tol":i.tol,"mesh":s.x,"y":s.y.chunks(n).collect::<Vec<_>>(),"yp":s.slopes.chunks(n).collect::<Vec<_>>(),"max_defect":s.defect,"boundary_residual":s.boundary});
        let trust = json!({
        "convergence":{"applicable":true,"converged":true,"iterations":s.iterations,"criterion":"配置与边界残差、五点归一化微分残差均 ≤ tol"},
        "residual":{"max_defect":s.defect,"boundary_residual":s.boundary,"definition":"区间内三处四分点及 (1±√(3/7))/2 处的 max |S′−f|/(1+|f|)，边界为绝对无穷范数"},
        "condition":{"jacobian_rcond":s.rcond,"norm":"1","threshold":threshold}, "error_estimate":{"basis":"采样残差不保证全局误差界。"},
        "checks":{"well_conditioned":reliable,"boundary_satisfied":s.boundary<=i.tol,"defect_small":s.defect<=i.tol,"all_finite":s.y.iter().chain(&s.slopes).all(|a|a.is_finite())},
        "accuracy_grade":"B","credentials":null,"derived":{}
        });
        Ok(Output {
            result,
            trust,
            warnings,
        })
    }
}
