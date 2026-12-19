//! 2-D scattered interpolation, profile 10.98.
use aeoi_core::error::{modify_input, OpError, Warning};
use aeoi_core::kernels::delaunay;
use aeoi_core::{ExecCtx, HostCtx, Operator, Output};
use serde_json::{json, Value};

operator_struct!(GridData, "interp.scattered.griddata");
pub struct In {
    p: Vec<[f64; 2]>,
    v: Vec<f64>,
    q: Vec<[f64; 2]>,
    nearest: bool,
}
impl Operator for GridData {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, _: &HostCtx) -> Result<(In, Vec<Warning>), OpError> {
        let read = |name: &str| -> Result<Vec<f64>, OpError> {
            let a = args[name].as_array().ok_or_else(|| {
                OpError::new("E.VALIDATION.SCHEMA", "需要数组", "输入非空数值数组")
                    .path(&format!("/{name}"))
            })?;
            if a.is_empty() || a.len() > if name.ends_with('q') { 4096 } else { 512 } {
                return Err(OpError::new(
                    "E.VALIDATION.SHAPE",
                    "数组长度超出限制",
                    "输入 1 至 512 个样点和 1 至 4096 个查询点",
                )
                .path(&format!("/{name}")));
            }
            a.iter()
                .enumerate()
                .map(|(i, x)| {
                    x.as_f64().ok_or_else(|| {
                        OpError::new("E.VALIDATION.SCHEMA", "需要数值", "输入有限实数")
                            .path(&format!("/{name}/{i}"))
                    })
                })
                .collect()
        };
        let pairs = |a: &str, b: &str| -> Result<Vec<[f64; 2]>, OpError> {
            let (x, y) = (read(a)?, read(b)?);
            if x.len() != y.len() {
                return Err(
                    OpError::new("E.VALIDATION.SHAPE", "坐标个数不同", "横纵坐标必须等长")
                        .path(&format!("/{b}")),
                );
            }
            Ok(x.into_iter().zip(y).map(|(x, y)| [x, y]).collect())
        };
        let (p, q, v) = (pairs("x", "y")?, pairs("xq", "yq")?, read("v")?);
        if p.len() != v.len() {
            return Err(OpError::new(
                "E.VALIDATION.SHAPE",
                "散点与数值个数不同",
                "每个散点提供一个值",
            )
            .path("/v"));
        }
        for (i, pt) in p.iter().enumerate() {
            if p[..i].contains(pt) {
                return Err(
                    OpError::new("E.VALIDATION.GRID", "散点重复", "先合并重合的散点")
                        .path(&format!("/x/{i}")),
                );
            }
        }
        let nearest = match args.get("method") {
            None => false,
            Some(m) if m == "nearest" => true,
            Some(m) if m == "linear" => false,
            _ => {
                return Err(OpError::new(
                    "E.VALIDATION.SCHEMA",
                    "未知插值方法",
                    "选择 linear 或 nearest",
                )
                .path("/method"))
            }
        };
        Ok((In { p, v, q, nearest }, vec![]))
    }
    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let s = delaunay::interpolate(&i.p, &i.v, &i.q, i.nearest, &|| ctx.check())?.ok_or_else(
            || {
                OpError::new(
                    "E.VALIDATION.GRID",
                    "无法构造二维三角形",
                    "提供至少三个不共线散点，或选择最近邻",
                )
                .path("/x")
                .remedy(modify_input(
                    "method_nearest",
                    "改用最近邻",
                    "medium",
                    true,
                    json!([{"op":"add","path":"/method","value":"nearest"}]),
                ))
            },
        )?;
        let count = s.values.iter().filter(|v| v.is_none()).count();
        let result = json!({"vq":s.values,"method":if i.nearest{"nearest"}else{"linear"},"outside_count":count});
        let trust = json!({"convergence":{"applicable":false},"residual":null,"condition":{"points":i.p.len()},
 "error_estimate":{"kind":"rounding_only","note":"仅含舍入误差，无法推断未知函数的插值误差"},
 "checks":{"local_bounds":s.bounded},"accuracy_grade":"B","credentials":null});
        Ok(Output {
            result,
            trust,
            warnings: vec![],
        })
    }
}
