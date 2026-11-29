//! control.design.kalman — steady-state Kalman estimator (MATLAB kalman / lqe / dlqe naming; spec 10.49).
//! Solved as the dual Riccati problem through the same pipelines as lqr / dlqr (`care_core`, `dare_core`, shared
//! Riccati kernel, spec 11.5 RI-1): Ad = Aᵀ, Bd = Cᵀ, Qd = G·Qn·Gᵀ, Rd = Rn, Nd = G·Nn. The dual gain transposed is
//! the estimator gain L; the dual closed loop Aᵀ − CᵀLᵀ has the spectrum of A − LC. Errors and warnings of the dual
//! problem are mapped back to the estimator's own inputs (KF-6).
use crate::are::rename_solution_keys;
use crate::dlqr::dare_core;
use crate::lqr::{care_core, LqrInput};
use aeoi_core::error::{ask_user, modify_input, OpError, Warning};
use aeoi_core::linalg::{rel_asym, symmetrize};
use aeoi_core::matrix::{dense_real, parse_array, to_real_matrix};
use aeoi_core::{ExecCtx, HostCtx, Operator, Output};
use nalgebra::{DMatrix, DVector};
use serde_json::{json, Value};

operator_struct!(Kalman, "control.design.kalman");

pub struct KalmanInput {
    a: DMatrix<f64>,
    c: DMatrix<f64>,
    g: DMatrix<f64>,
    qn: DMatrix<f64>,
    rn: DMatrix<f64>,
    nn: DMatrix<f64>,
    has_g: bool,
    has_nn: bool,
    disc: bool,
}

fn shape_err(name: &str, want: String, got: &DMatrix<f64>) -> OpError {
    OpError::new("E.VALIDATION.SHAPE", format!("{name} 的形状应为 {want}，得到 [{}, {}]。", got.nrows(), got.ncols()), "检查维度；data 按 row-major 展平（MATLAB 数据需先转置再展平）。")
        .path(&format!("/{name}"))
}

/// Map a JSON Pointer of the dual problem to the estimator's input.
fn map_path(p: &str) -> String {
    match p {
        "/B" => "/C".into(),
        "/Q" => "/Qn".into(),
        "/R" => "/Rn".into(),
        "/N" => "/Nn".into(),
        _ => p.into(),
    }
}

impl Kalman {
    fn map_err(&self, e: OpError, i: &KalmanInput) -> OpError {
        let nx = i.a.nrows();
        let cont = !i.disc;
        let ev = e.details.get("uncontrollable_eigenvalue").cloned();
        let mut e = match e.code.as_str() {
            "E.DOMAIN.NOT_STABILIZABLE" => {
                let mut patch = vec![json!({"op": "replace", "path": "/C", "value": dense_real(&DMatrix::<f64>::identity(nx, nx))}), json!({"op": "replace", "path": "/Rn", "value": dense_real(&DMatrix::<f64>::identity(nx, nx))})];
                if i.has_nn {
                    patch.push(json!({"op": "remove", "path": "/Nn"}));
                }
                let mut ne = OpError::new(
                    "E.DOMAIN.NOT_DETECTABLE",
                    format!("(C, A) 不可检测：A 的特征值 {}（{}）对应的模态不出现在量测 y = Cx + v 中，任何观测器增益都不能使估计误差稳定，稳态 Kalman 滤波器不存在。", ev.as_ref().and_then(|v| Some(format!("λ = {:.6}{:+.6}j", v[0].as_f64()?, v[1].as_f64()?))).unwrap_or_default(), if cont { "Re ≥ 0" } else { "|λ| ≥ 1" }),
                    "这是传感器配置问题，调 Qn/Rn 无效。需要增加能看到该模态的量测（修改 C），或确认 A、C 的录入（含 row-major 顺序）。",
                )
                .retryable(false)
                .path("/C")
                .remedy(modify_input("add_sensor", "示例：量测全部状态（C = I，Rn = I），仅用于确认问题出在传感器配置", "low", true, Value::Array(patch)))
                .remedy(ask_user("ask", "向用户确认 A、C 与传感器配置"));
                for (k, v) in &e.details {
                    let (nk, nv) = match k.as_str() {
                        "path" => continue,
                        "uncontrollable_eigenvalue" => ("undetectable_eigenvalue".to_string(), v.clone()),
                        "pbh_test" => (k.clone(), json!("σ_min([Aᵀ−λ̄I, Cᵀ]) / ‖[Aᵀ, Cᵀ]‖_F ≤ 1e-10（对偶问题的 PBH）")),
                        _ => (k.clone(), v.clone()),
                    };
                    ne.details.insert(nk, nv);
                }
                ne
            }
            "E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG" | "E.DOMAIN.SYMPLECTIC_UNIT_CIRCLE_EIG" => {
                let mut ne = OpError::new(
                    &e.code,
                    format!("过程噪声不激励 A 在{}上的某个模态（(A, G·Qn^½) 在该处不可镇定），对偶 Riccati 方程没有稳定化解，稳态 Kalman 滤波器不存在。原始诊断：{}", if cont { "虚轴" } else { "单位圆" }, e.message),
                    "给该模态加过程噪声（Qn 加小正定项或修改 G），或检查 A 是否有未被噪声激励的纯虚（离散：单位圆上的）极点，例如积分器。",
                )
                .path(if i.has_g { "/G" } else { "/Qn" });
                for (k, v) in &e.details {
                    if k != "path" {
                        ne.details.insert(k.clone(), v.clone());
                    }
                }
                if !i.has_g {
                    let w = i.qn.nrows();
                    ne = ne.remedy(modify_input("regularize_qn", "Qn ← Qn + 1e-6·I（小正则项，改变噪声模型，需确认）", "medium", true, json!([{"op": "replace", "path": "/Qn", "value": dense_real(&(&i.qn + DMatrix::<f64>::identity(w, w) * 1e-6))}])));
                }
                ne.remedy(ask_user("ask", "向用户确认过程噪声模型（G、Qn）"))
            }
            _ => {
                let mut ne = e.clone();
                if let Some(Value::String(pp)) = e.details.get("path") {
                    ne.details.insert("path".into(), json!(map_path(pp)));
                }
                ne.remediation.retain(|r| r["kind"] != "modify_input"); // patches name the dual problem's inputs
                ne
            }
        };
        if e.remediation.is_empty() {
            e = e.remedy(ask_user("ask", "向用户确认系统与噪声模型"));
        }
        e
    }
}

impl Operator for Kalman {
    type Input = KalmanInput;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(KalmanInput, Vec<Warning>), OpError> {
        let mut warnings = Vec::new();
        let meta = &self.meta;
        let get = |k: &str, w: &mut Vec<Warning>| -> Result<DMatrix<f64>, OpError> {
            let p = format!("/{k}");
            let arr = parse_array(&args[k], &p, host, false)?;
            to_real_matrix(&arr, &p, w, meta.max_dense(&p))
        };
        let a = get("A", &mut warnings)?;
        let c = get("C", &mut warnings)?;
        let nx = a.nrows();
        if a.ncols() != nx || nx == 0 {
            return Err(shape_err("A", "[n, n]（n ≥ 1）".into(), &a));
        }
        let max_n = meta.manifest["limits"]["max_states"].as_u64().unwrap() as usize;
        if nx > max_n {
            return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("n = {nx} 超过该算子上限 {max_n}。"), "降阶后再设计。").path("/A"));
        }
        let p = c.nrows();
        if c.ncols() != nx || p == 0 {
            return Err(shape_err("C", format!("[p, {nx}]（p ≥ 1）"), &c));
        }
        let has_g = !args["G"].is_null();
        let g = if has_g { get("G", &mut warnings)? } else { DMatrix::identity(nx, nx) };
        if g.nrows() != nx || g.ncols() == 0 {
            return Err(shape_err("G", format!("[{nx}, w]（w ≥ 1）"), &g));
        }
        let wdim = g.ncols();
        let mut qn = get("Qn", &mut warnings)?;
        let mut rn = get("Rn", &mut warnings)?;
        if qn.shape() != (wdim, wdim) {
            return Err(shape_err("Qn", format!("[{wdim}, {wdim}]（与 G 的列数一致{}）", if has_g { "" } else { "；未给 G 时 G = I，w = n" }), &qn));
        }
        if rn.shape() != (p, p) {
            return Err(shape_err("Rn", format!("[{p}, {p}]（与 C 的行数一致）"), &rn));
        }
        let has_nn = !args["Nn"].is_null();
        let nn = if has_nn { get("Nn", &mut warnings)? } else { DMatrix::zeros(wdim, p) };
        if nn.shape() != (wdim, p) {
            return Err(shape_err("Nn", format!("[{wdim}, {p}]"), &nn));
        }
        let tol = args.get("symmetry_tolerance").and_then(|x| x.as_f64()).unwrap_or(1e-10);
        for (name, mat) in [("Qn", &mut qn), ("Rn", &mut rn)] {
            let asym = rel_asym(mat);
            if asym > tol {
                let s = symmetrize(mat);
                return Err(OpError::new("E.VALIDATION.NOT_SYMMETRIC", format!("{name} 不对称：‖X−Xᵀ‖_F/‖X‖_F = {asym:.3e} > {tol:.1e}。协方差矩阵必须对称。"), "若这是录入错误（常见：行列顺序弄反），请修正；或使用对称化后的矩阵。")
                    .path(&format!("/{name}"))
                    .detail("relative_asymmetry", json!(asym))
                    .remedy(modify_input("symmetrize", &format!("用 ({name}+{name}ᵀ)/2 替换"), "medium", true, json!([{"op": "replace", "path": format!("/{name}"), "value": dense_real(&s)}]))));
            } else if asym > 0.0 {
                *mat = symmetrize(mat);
                warnings.push(Warning::new("W.VALIDATION.SYMMETRIZED", format!("{name} 有 {asym:.2e} 的相对不对称（在容差内），已对称化。")).path(&format!("/{name}")));
            }
        }
        if aeoi_core::kernels::nalg::cholesky(&rn).is_none() {
            let ev = DVector::from_vec(aeoi_core::kernels::nalg::sym_eigenvalues(&rn));
            return Err(OpError::new("E.DOMAIN.R_NOT_POSITIVE_DEFINITE", format!("量测噪声协方差 Rn 不是正定矩阵（最小特征值 {:.3e}）。稳态 Kalman 滤波要求每路量测都有正的噪声。", ev.min()), "Rn 必须对称正定。某路量测真的无噪声时，给它一个很小的正方差，或把它当作约束另行处理。")
                .path("/Rn")
                .detail("min_eigenvalue", json!(ev.min()))
                .remedy(ask_user("ask", "向用户确认量测噪声协方差")));
        }
        // KF-3: the joint noise covariance [[Qn, Nn], [Nnᵀ, Rn]] is a covariance: positive semidefinite
        let mut w = DMatrix::zeros(wdim + p, wdim + p);
        w.view_mut((0, 0), (wdim, wdim)).copy_from(&qn);
        w.view_mut((0, wdim), (wdim, p)).copy_from(&nn);
        w.view_mut((wdim, 0), (p, wdim)).copy_from(&nn.transpose());
        w.view_mut((wdim, wdim), (p, p)).copy_from(&rn);
        let wmin = aeoi_core::kernels::nalg::sym_eigenvalues(&w).iter().cloned().fold(f64::INFINITY, f64::min);
        if wmin < -1e-10 * w.norm().max(1e-300) {
            return Err(OpError::new("E.DOMAIN.COVARIANCE_NOT_PSD", format!("噪声协方差 [[Qn, Nn], [Nnᵀ, Rn]] 不是半正定（最小特征值 {wmin:.3e}），不是一个合法的协方差矩阵。"), "检查 Qn（需半正定）与互协方差 Nn（|Nn| 过大会破坏半正定）。")
                .retryable(false)
                .path(if has_nn { "/Nn" } else { "/Qn" })
                .detail("min_eigenvalue", json!(wmin))
                .remedy(ask_user("ask", "向用户确认噪声协方差")));
        }
        let disc = args.get("type").and_then(|x| x.as_str()) == Some("discrete");
        Ok((KalmanInput { a, c, g, qn, rn, nn, has_g, has_nn, disc }, warnings))
    }
    fn estimate(&self, i: &KalmanInput) -> Option<Value> {
        let n = i.a.nrows();
        Some(json!({"states": n, "outputs": i.c.nrows(), "flops_per_iteration": if i.disc { 8 * n.pow(3) } else { 2 * (2 * n).pow(3) }}))
    }
    fn execute(&self, inp: KalmanInput, ctx: &ExecCtx) -> Result<Output, OpError> {
        let dual = LqrInput {
            a: inp.a.transpose(),
            b: inp.c.transpose(),
            q: symmetrize(&(&inp.g * &inp.qn * inp.g.transpose())),
            r: inp.rn.clone(),
            n: &inp.g * &inp.nn,
            has_n: inp.has_nn,
        };
        let out = if inp.disc { dare_core(&self.meta, dual, ctx, "/N") } else { care_core(&self.meta, dual, ctx, "/N") }.map_err(|e| self.map_err(e, &inp))?;
        let Output { result, trust, warnings } = out;
        let pmat = to_mat(&result["S"]);
        let k = to_mat(&result["K"]);
        let l = k.transpose();
        // discrete: measurement update (innovation gain M, posterior covariance Z); correlation Nn enters only the time update
        let (m, z) = if inp.disc {
            let cp = &inp.c * &pmat;
            let sinn = symmetrize(&(&cp * inp.c.transpose() + &inp.rn));
            let chol = aeoi_core::kernels::nalg::cholesky(&sinn).ok_or_else(|| OpError::new("E.NUMERICAL.SINGULAR", "新息协方差 C P Cᵀ + Rn 数值上不正定。", "检查 Rn 的尺度。").path("/Rn"))?;
            let mt = aeoi_core::kernels::nalg::chol_solve(&chol, &cp); // (CPCᵀ+Rn)⁻¹ C P = Mᵀ
            let m = mt.transpose();
            let z = symmetrize(&(&pmat - &m * &cp));
            (Some(m), Some(z))
        } else {
            (None, None)
        };
        let warnings: Vec<Warning> = warnings
            .into_iter()
            .map(|mut w| {
                if w.code == "W.NUMERICAL.NEAR_UNCONTROLLABLE" {
                    w.code = "W.NUMERICAL.NEAR_UNDETECTABLE".into();
                    w.message = format!("对偶问题：{}（即 (C, A) 的该模态接近不可检测，所需观测器增益可能极大）", w.message);
                }
                w.path = w.path.map(|p| map_path(&p));
                w
            })
            .collect();
        let mut trust = rename_solution_keys(&trust, "P");
        let checks = trust["checks"].take();
        let scaled = trust["residual"][if inp.disc { "dare_rel_scaled" } else { "care_rel_scaled" }].as_f64().unwrap_or(f64::INFINITY);
        trust["checks"] = json!({"P_symmetric": checks["P_symmetric"], "P_psd": checks["P_psd"], "estimator_stable": checks["closed_loop_stable"], "residual_small": scaled <= 1e-8});
        trust["residual"]["definition"] = json!(if inp.disc {
            "dare_rel = ‖A P Aᵀ − P − (A P Cᵀ + G Nn)(C P Cᵀ + Rn)⁻¹(C P Aᵀ + Nnᵀ Gᵀ) + G Qn Gᵀ‖_F / ‖P‖_F（对偶 DARE；dare_rel_scaled 的分母按对偶问题 Ad = Aᵀ、Bd = Cᵀ、Qd = G Qn Gᵀ、Rd = Rn、Nd = G Nn 计算，同 control.math.dare）"
        } else {
            "care_rel = ‖A P + P Aᵀ − (P Cᵀ + G Nn) Rn⁻¹ (C P + Nnᵀ Gᵀ) + G Qn Gᵀ‖_F / ‖P‖_F（对偶 CARE；care_rel_scaled 的分母按对偶问题计算，同 control.math.care）"
        });
        if let Some(cl) = trust["condition"].get_mut("closed_loop_spectral_radius").map(|v| v.take()) {
            trust["condition"].as_object_mut().unwrap().remove("closed_loop_spectral_radius");
            trust["condition"]["estimator_spectral_radius"] = cl;
        }
        let result = json!({
            "L": dense_real(&l),
            "P": result["S"],
            "poles": result["closed_loop_poles"],
            "M": m.as_ref().map(dense_real),
            "Z": z.as_ref().map(dense_real),
            "type": if inp.disc { "discrete" } else { "continuous" },
        });
        Ok(Output { result, trust, warnings })
    }
}

fn to_mat(v: &Value) -> DMatrix<f64> {
    let s = v["shape"].as_array().unwrap();
    let (r, c) = (s[0].as_u64().unwrap() as usize, s[1].as_u64().unwrap() as usize);
    let d: Vec<f64> = v["data"].as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect();
    DMatrix::from_row_slice(r, c, &d)
}
