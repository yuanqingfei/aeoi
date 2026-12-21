//! Scalar parabolic method of lines. Dirichlet nodes are eliminated exactly.
use crate::expr::{eval, eval_grad, expr_err, parse, parse_params, Node};
use aeoi_core::{
    error::{OpError, Warning},
    kernels::{
        parabolic::{Field, Mesh},
        rk::Fail,
        stiff,
    },
    ExecCtx, HostCtx, Operator, Output,
};
use serde_json::{json, Value};

operator_struct!(Pdepe, "pde.parabolic.pdepe");

pub struct Problem {
    mesh: Mesh,
    times: Vec<f64>,
    initial: Vec<f64>,
    ic: Node,
    fields: Vec<Node>,
    params: Vec<f64>,
    rtol: f64,
    atol: f64,
}

impl Problem {
    fn refined(&self) -> Result<Self, OpError> {
        let mut x = Vec::with_capacity(2 * self.mesh.x.len() - 1);
        let mut initial = Vec::with_capacity(x.capacity());
        for (i, pair) in self.mesh.x.windows(2).enumerate() {
            let mid = 0.5 * pair[0] + 0.5 * pair[1];
            if !(pair[0] < mid && mid < pair[1]) {
                return Err(bad("/x", "区间无法以浮点数二分，请调整网格尺度。"));
            }
            let mut vars = vec![mid];
            vars.extend_from_slice(&self.params);
            // Evaluate the initial function itself, not a linear interpolation.
            let value = eval(&self.ic, &vars);
            if !value.is_finite() {
                return Err(nonfinite().path("/initial"));
            }
            x.extend([pair[0], mid]);
            initial.extend([self.initial[i], value]);
        }
        x.push(*self.mesh.x.last().unwrap());
        initial.push(*self.initial.last().unwrap());
        Ok(Self {
            mesh: Mesh {
                x,
                m: self.mesh.m,
                fixed: self.mesh.fixed,
            },
            initial,
            ic: self.ic.clone(),
            times: self.times.clone(),
            fields: self.fields.clone(),
            params: self.params.clone(),
            rtol: self.rtol,
            atol: self.atol,
        })
    }

    fn values(&self, t: f64, y: &[f64]) -> Vec<f64> {
        let mut u = vec![0.; self.mesh.x.len()];
        u[self.mesh.range()].copy_from_slice(y);
        for (side, k) in [0, u.len() - 1].into_iter().enumerate() {
            if self.mesh.fixed[side] {
                let mut vars = vec![self.mesh.x[k], t];
                vars.extend_from_slice(&self.params);
                u[k] = eval(&self.fields[3 + side], &vars);
            }
        }
        u
    }

    fn system(
        &self,
        t: f64,
        y: &[f64],
        out: &mut [f64],
        jac: bool,
        invalid: &std::cell::Cell<Option<(f64, f64, f64)>>,
    ) -> bool {
        let v = self.values(t, y);
        if !v.iter().all(|z| z.is_finite()) {
            return false;
        }
        let mut vars = vec![0., t, 0., 0.];
        vars.extend_from_slice(&self.params);
        let mut seed = vec![None; vars.len()];
        seed[2] = Some(0);
        seed[3] = Some(1);
        self.mesh.assemble(&v, jac, out, |field, x, u, ux| {
            vars[0] = x;
            vars[2] = u;
            vars[3] = ux;
            let k = match field {
                Field::Capacity => 0,
                Field::Flux => 1,
                Field::Source => 2,
                Field::Left => 3,
                Field::Right => 4,
            };
            let e = &self.fields[k];
            let flux = k == 1;
            if jac || flux {
                let (f, g) = eval_grad(e, &vars, &seed, 2);
                if flux && f.is_finite() {
                    if !g[1].is_finite() {
                        return [f64::NAN; 3];
                    }
                    if g[1] <= 0. {
                        invalid.set(Some((x, t, g[1])));
                        return [f64::NAN; 3];
                    }
                }
                [f, g[0], g[1]]
            } else {
                [eval(e, &vars), 0., 0.]
            }
        })
    }
}

fn bad(path: &str, msg: &str) -> OpError {
    OpError::new(
        "E.VALIDATION.RANGE",
        msg,
        "按定义检查空间、时间网格与初边值。",
    )
    .path(path)
}
fn nonfinite() -> OpError {
    OpError::new(
        "E.NUMERICAL.NON_FINITE_EVALUATION",
        "方程、导数或解非有限，或热容量 c 非正。",
        "检查 c>0、表达式及网格间距。",
    )
    .path("/c")
}
impl Operator for Pdepe {
    type Input = Problem;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, a: &Value, _: &HostCtx) -> Result<(Problem, Vec<Warning>), OpError> {
        let grid = |key: &str| -> Result<Vec<f64>, OpError> {
            let x: Vec<_> = a[key]
                .as_array()
                .unwrap()
                .iter()
                .map(|v| v.as_f64().unwrap())
                .collect();
            if !x.windows(2).all(|w| w[0] < w[1]) || !(x[x.len() - 1] - x[0]).is_finite() {
                return Err(OpError::new(
                    "E.VALIDATION.GRID",
                    "网格必须严格递增，跨度有限。",
                    "检查重复节点及顺序。",
                )
                .path(&format!("/{key}")));
            }
            Ok(x)
        };
        let x = grid("x")?;
        let times = grid("t")?;
        // JSON Schema accepts e.g. 2.0 as an integer as well as 2.
        let m = a["m"].as_f64().unwrap_or(0.) as usize;
        if m > 0 && x[0] < 0. {
            return Err(bad("/x", "径向坐标不得为负。"));
        }
        let fixed = [a["left"]["kind"] == "value", a["right"]["kind"] == "value"];
        if m > 0 && x[0] == 0. && (fixed[0] || a["left"]["expr"] != "0") {
            return Err(bad(
                "/left",
                "径向原点要求对称边界，使用 flux 且表达式为 0。",
            ));
        }
        let mut names = vec!["x".to_string(), "t".into(), "u".into(), "ux".into()];
        let (pn, params) = parse_params(&a["params"], &names)?;
        names.extend(pn.clone());
        let mut xt = names[..2].to_vec();
        xt.extend(pn.clone());
        let mut xn = vec!["x".to_string()];
        xn.extend(pn);
        let read = |path: &str, ns: &[String]| {
            let src = a.pointer(path).unwrap().as_str().unwrap();
            parse(src, ns).map_err(|e| expr_err(path, src, e))
        };
        let ic = read("/initial", &xn)?;
        let mut initial = Vec::new();
        for &z in &x {
            let mut vars = vec![z];
            vars.extend_from_slice(&params);
            let y = eval(&ic, &vars);
            if !y.is_finite() {
                return Err(OpError::new(
                    "E.NUMERICAL.NON_FINITE_EVALUATION",
                    "初值非有限。",
                    "检查 initial 的定义域。",
                )
                .path("/initial"));
            }
            initial.push(y);
        }
        let mut fields = vec![
            read("/c", &names)?,
            read("/f", &names)?,
            read("/s", &names)?,
        ];
        // A prescribed boundary flux depends on u but cannot refer to its unknown gradient.
        names[3].clear();
        for (side, key) in ["left", "right"].into_iter().enumerate() {
            let path = format!("/{key}/expr");
            let e = read(&path, if fixed[side] { &xt } else { &names })?;
            if fixed[side] {
                let k = if side == 0 { 0 } else { x.len() - 1 };
                let mut vars = vec![x[k], times[0]];
                vars.extend_from_slice(&params);
                let b = eval(&e, &vars);
                if !b.is_finite()
                    || (initial[k] - b).abs()
                        > 128. * f64::EPSILON * b.abs().max(initial[k].abs()).max(1.)
                {
                    return Err(bad(&path, "定值边界在起始时刻与初值不相容。"));
                }
            }
            fields.push(e);
        }
        let p = Problem {
            mesh: Mesh { x, m, fixed },
            times,
            initial,
            ic,
            fields,
            params,
            rtol: a["rtol"].as_f64().unwrap_or(1e-6),
            atol: a["atol"].as_f64().unwrap_or(1e-9),
        };
        Ok((p, vec![]))
    }
    fn execute(&self, p: Problem, ctx: &ExecCtx) -> Result<Output, OpError> {
        let y0 = &p.initial[p.mesh.range()];
        let dense = p.refined()?;
        let nt = p.times.len();
        let solve = |p: &Problem, factor: f64| {
            let y0 = &p.initial[p.mesh.range()];
            let n = y0.len();
            let invalid = std::cell::Cell::new(None);
            let integrated = stiff::bdf(
                &mut |t, y, out| p.system(t, y, out, false, &invalid),
                &mut |t, y, out| p.system(t, y, out, true, &invalid),
                n,
                y0,
                p.times[0],
                p.times[nt - 1],
                &p.times,
                p.rtol / factor,
                p.atol / factor,
                f64::INFINITY,
                None,
                self.meta.manifest["limits"]["max_steps"].as_u64().unwrap() as usize,
                &|| ctx.check(),
            );
            if let Some((x, t, d)) = invalid.get() {
                return Err(OpError::new(
                    "E.DOMAIN.NON_PARABOLIC",
                    "内部面通量对梯度的导数非正，超出严格抛物型范围。",
                    "请核对通量符号和扩散系数。",
                )
                .path("/f")
                .detail("x", json!(x))
                .detail("t", json!(t))
                .detail("df_dux", json!(d)));
            }
            integrated.map_err(|f| match f {
                Fail::Cancelled(e) => e,
                Fail::StepLimit { .. } => OpError::new(
                    "E.RESOURCE.COMPUTE_LIMIT",
                    "时间积分超过步数限制。",
                    "缩短时间跨度。",
                )
                .path("/t"),
                Fail::NonFiniteAtStart(_)
                | Fail::StepTooSmall {
                    last_non_finite: true,
                    ..
                } => nonfinite(),
                Fail::StepTooSmall { .. } => OpError::new(
                    "E.NUMERICAL.STEP_SIZE_TOO_SMALL",
                    "时间步过小。",
                    "检查抛物性和方程奇点。",
                )
                .path("/t"),
            })
        };
        let sol = solve(&p, 1.)?;
        let fine = solve(&p, 10.)?;
        let space = solve(&dense, 10.)?;
        let mut space_err = 0f64;
        let mut space_scaled = 0f64;
        let mut data = vec![];
        let mut err = 0f64;
        let mut scaled = 0f64;
        for (j, &t) in p.times.iter().enumerate() {
            let row = p.values(t, &sol.y[j]);
            let refined = p.values(t, &fine.y[j]);
            let fine_x = dense.values(t, &space.y[j]);
            if !fine_x.iter().all(|u| u.is_finite()) {
                return Err(nonfinite());
            }
            for ((&u, &z), &w) in row.iter().zip(&refined).zip(fine_x.iter().step_by(2)) {
                let dx = (w - z).abs();
                if !dx.is_finite() {
                    return Err(nonfinite());
                }
                space_err = space_err.max(dx);
                space_scaled = space_scaled.max(dx / z.abs().max(1.));
                let d = (u - z).abs();
                if !d.is_finite() {
                    return Err(nonfinite());
                }
                err = err.max(d);
                scaled = scaled.max(d / (p.atol + p.rtol * u.abs()));
                data.push(u);
            }
        }
        let threshold = self.meta.manifest["limits"]["space_consistency_tol"]
            .as_f64()
            .unwrap();
        let consistent = space_scaled <= threshold;
        let mut warnings = vec![];
        if !consistent {
            warnings.push(
                Warning::new(
                    "W.NUMERICAL.SPATIAL_RESOLUTION",
                    "空间网格加密后解的变化超限，当前 /u 不可依赖。请加密网格并检查收敛性。",
                )
                .path("/x")
                .details(json!({"space_scaled":space_scaled,"threshold":threshold})),
            );
        }
        let result = json!({"space_error_estimate":space_err,"x":p.mesh.x,"t":p.times,"m":p.mesh.m,
            "u":{"dtype":"f64","shape":[nt,p.mesh.x.len()],"data":data},
            "method":"finite_volume_bdf","time_error_estimate":err,"n_steps":sol.n_steps,
            "rtol":p.rtol,"atol":p.atol});
        let trust = json!({"convergence":{"applicable":false},
            "residual":{"definition":"时间差按 atol + rtol·|u| 归一，空间差按 max(1,|收紧时间容差的原网格解|) 归一，分别取最大值","space_difference":space_err,"space_scaled":space_scaled,"time_difference":err,"time_scaled":aeoi_core::num(scaled)},
            "condition":{},"error_estimate":{"time_abs":err,"space_abs":space_err,"basis":"时间容差缩小十倍。空间比较在同一收紧容差下二分各区间，取共有节点最大差。均为采样差，不能保证误差上界。"},
            "checks":{"space_consistent":consistent,"all_finite":data.iter().all(|v|v.is_finite()),"initial_consistent":sol.y[0]==y0,
                      "time_consistent":scaled<=self.meta.manifest["limits"]["tolerance_consistency_factor"].as_f64().unwrap()},
            "accuracy_grade":"B","credentials":null,"derived":{"refined_spatial_nodes":dense.mesh.x.len(),"space_steps":space.n_steps,"spatial_nodes":p.mesh.x.len(),"refined_steps":fine.n_steps}});
        Ok(Output {
            result,
            trust,
            warnings,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn radial_geometry_and_flux_jacobian() {
        let op = Pdepe::new();
        let q = json!({
            "x":[0, 1, 2], "t":[0, 0.1], "m":2.0,
            "c":"1+u", "f":"ux", "s":"u", "initial":"1",
            "left":{"kind":"flux","expr":"0"},
            "right":{"kind":"flux","expr":"-u"}
        });
        let (p, _) = op.validate(&q, &HostCtx::default()).unwrap();
        assert_eq!(p.mesh.m, 2);
        // At u=1 the spherical origin has divergence 6*(u1-u0).
        // The outer half-cell has volume (2^3-1.5^3)/3 = 37/24.
        let mut j = [0.; 9];
        assert!(p.system(0., &p.initial, &mut j, true, &std::cell::Cell::new(None)));
        assert_eq!(j[..3], [-2.75, 3., 0.]);
        assert!((j[7] - 27. / 37.).abs() < 1e-14);
        assert!((j[8] - (0.25 - 51. / 37.)).abs() < 1e-14);
    }
}
