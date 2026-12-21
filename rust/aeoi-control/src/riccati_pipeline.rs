//! Shared CARE / DARE solver pipelines (spec 11.5 RI-1, RI-1a): input parsing for the LQ / Riccati family,
//! cross-term elimination, existence tests (PBH stabilizability, imaginary-axis / unit-circle tests), the calls
//! into the Riccati kernel (`aeoi_core::kernels::riccati`), post-checks incl. the E-11b residual test, and trust.
//! Used by control.design.lqr, control.design.dlqr, control.math.care, control.math.dare and
//! control.design.kalman (dual problem). Not owned by any one operator (moved out of lqr.rs / dlqr.rs, v0.4.34).
use aeoi_core::error::{ask_user, modify_input, OpError, Warning};
use aeoi_core::linalg::{cond2, lyap_operator, norm1, rel_asym, sort_poles, symmetrize};
use aeoi_core::kernels::riccati::{care_newton_kleinman, care_sign, dare_residual, gain_refined, hamiltonian, newton_hewer, sda, symplectic_balance, SdaErr, SignErr};
use aeoi_core::sysalg::pbh;
use aeoi_core::lti::eigenvalues;
use aeoi_core::matrix::{complex_vector, dense_real, parse_array, to_real_matrix};
use aeoi_core::{num, opt_num, ExecCtx, HostCtx, OperatorMeta, Output};
use nalgebra::{DMatrix, DVector};
use serde_json::{json, Value};

/// E-11b (v0.4.34): scaled residual above which a computed solution is not returned, and the bound for the
/// `residual_small` post-condition. Same values for every Riccati / Lyapunov operator (10.3, 10.10, 10.12, 10.47 – 10.49).
pub(crate) const RES_FAIL: f64 = 1e-6;
pub(crate) const RES_OK: f64 = 1e-8;

/// E-11b: the error for a computed solution that does not satisfy its equation (scaled residual > RES_FAIL).
pub(crate) fn res_fail_err(eq: &str, key: &str, scaled: f64) -> OpError {
    OpError::new("E.NUMERICAL.NO_CONVERGENCE", format!("求得的解不满足 {eq}（缩放残差 {scaled:.2e} > {RES_FAIL:.0e}），不返回（E-11b）。"), "问题可能极度病态；尝试状态尺度归一化，或在 Q 中加正则项。")
        .detail(key, json!(scaled))
        .remedy(ask_user("ask", "与用户确认是否可以对模型做尺度归一化"))
}

/// Symmetry rule shared by lqr, dlqr, care, dare (Q, R) and kalman (Qn, Rn): relative asymmetry above `tol` is
/// E.VALIDATION.NOT_SYMMETRIC with a symmetrize patch; within `tol` the matrix is symmetrized with a warning.
pub(crate) fn symmetric_within(name: &str, mat: &mut DMatrix<f64>, tol: f64, msg_tail: &str, hint: &str, warnings: &mut Vec<Warning>) -> Result<(), OpError> {
    let asym = rel_asym(mat);
    if asym > tol {
        let s = symmetrize(mat);
        return Err(OpError::new("E.VALIDATION.NOT_SYMMETRIC", format!("{name} 不对称：‖X−Xᵀ‖_F/‖X‖_F = {asym:.3e} > {tol:.1e}。{msg_tail}"), hint)
            .path(&format!("/{name}"))
            .detail("relative_asymmetry", json!(asym))
            .remedy(modify_input("symmetrize", &format!("用 ({name}+{name}ᵀ)/2 替换"), "medium", true, json!([{"op": "replace", "path": format!("/{name}"), "value": dense_real(&s)}]))));
    } else if asym > 0.0 {
        *mat = symmetrize(mat);
        warnings.push(Warning::new("W.VALIDATION.SYMMETRIZED", format!("{name} 有 {asym:.2e} 的相对不对称（在容差内），已对称化。")).path(&format!("/{name}")));
    }
    Ok(())
}

/// Smallest eigenvalue and Frobenius norm of the joint weight / covariance [[Q, N], [Nᵀ, R]].
pub(crate) fn joint_min_eig(q: &DMatrix<f64>, n: &DMatrix<f64>, r: &DMatrix<f64>) -> (f64, f64) {
    let (a, b) = (q.nrows(), r.nrows());
    let mut w = DMatrix::zeros(a + b, a + b);
    w.view_mut((0, 0), (a, a)).copy_from(q);
    w.view_mut((0, a), (a, b)).copy_from(n);
    w.view_mut((a, 0), (b, a)).copy_from(&n.transpose());
    w.view_mut((a, a), (b, b)).copy_from(r);
    (aeoi_core::kernels::nalg::sym_eigenvalues(&w).iter().cloned().fold(f64::INFINITY, f64::min), w.norm())
}

pub struct LqrInput {
    pub a: DMatrix<f64>,
    pub b: DMatrix<f64>,
    pub q: DMatrix<f64>,
    pub r: DMatrix<f64>,
    pub n: DMatrix<f64>,
    pub has_n: bool,
}

fn shape_err(name: &str, want: String, got: &DMatrix<f64>) -> OpError {
    OpError::new("E.VALIDATION.SHAPE", format!("{name} 的形状应为 {want}，得到 [{}, {}]。", got.nrows(), got.ncols()), "检查维度；注意 data 按 row-major 展平（MATLAB 数据需先转置再展平）。")
        .path(&format!("/{name}"))
}

/// Shared LQ input parsing/validation (lqr and dlqr): shapes, symmetry, R ≻ 0, joint weight ⪰ 0.
pub(crate) fn parse_lq(meta: &OperatorMeta, args: &Value, host: &HostCtx) -> Result<(LqrInput, Vec<Warning>), OpError> {
    parse_lq_with(meta, args, host, "N", true).map(|(i, w, _)| (i, w))
}

/// As `parse_lq`, with the cross-term field name (`N` for lqr/dlqr, `S` for care/dare) and whether an
/// indefinite joint weight [[Q,N],[Nᵀ,R]] is an error (lqr, dlqr) or allowed (care, dare: spec 10.47 AR-2).
/// Returns the input, warnings, and whether the joint weight is positive semidefinite.
pub(crate) fn parse_lq_with(meta: &OperatorMeta, args: &Value, host: &HostCtx, cross: &str, require_psd: bool) -> Result<(LqrInput, Vec<Warning>, bool), OpError> {
    let mut warnings = Vec::new();
    let get = |k: &str, w: &mut Vec<Warning>| -> Result<DMatrix<f64>, OpError> {
        let p = format!("/{k}");
        let arr = parse_array(&args[k], &p, host, false)?;
        to_real_matrix(&arr, &p, w, meta.max_dense(&p))
    };
    let a = get("A", &mut warnings)?;
    let b = get("B", &mut warnings)?;
    let mut q = get("Q", &mut warnings)?;
    let mut r = get("R", &mut warnings)?;
    let (nx, m) = (a.nrows(), b.ncols());
    if a.ncols() != nx || nx == 0 {
        return Err(shape_err("A", "[n, n]（n ≥ 1）".into(), &a));
    }
    let max_n = meta.manifest["limits"]["max_states"].as_u64().unwrap() as usize;
    if nx > max_n {
        return Err(OpError::new("E.RESOURCE.INPUT_TOO_LARGE", format!("n = {nx} 超过该算子上限 {max_n}。"), "降阶后再设计，或等待支持大规模 Riccati 的算子。").path("/A"));
    }
    if b.nrows() != nx || m == 0 {
        return Err(shape_err("B", format!("[{nx}, m]（m ≥ 1）"), &b));
    }
    if q.shape() != (nx, nx) {
        return Err(shape_err("Q", format!("[{nx}, {nx}]"), &q));
    }
    if r.shape() != (m, m) {
        return Err(shape_err("R", format!("[{m}, {m}]"), &r));
    }
    let has_n = !args[cross].is_null();
    let nmat = if has_n { get(cross, &mut warnings)? } else { DMatrix::zeros(nx, m) };
    if nmat.shape() != (nx, m) {
        return Err(shape_err(cross, format!("[{nx}, {m}]"), &nmat));
    }
    let tol = args.get("symmetry_tolerance").and_then(|x| x.as_f64()).unwrap_or(1e-10);
    for (name, mat) in [("Q", &mut q), ("R", &mut r)] {
        symmetric_within(name, mat, tol, "", "权重矩阵必须对称。若这是录入错误（常见：行列顺序弄反），请修正；或使用对称化后的矩阵。", &mut warnings)?;
    }
    if aeoi_core::kernels::nalg::cholesky(&r).is_none() {
        let ev = DVector::from_vec(aeoi_core::kernels::nalg::sym_eigenvalues(&r));
        return Err(OpError::new("E.DOMAIN.R_NOT_POSITIVE_DEFINITE", if require_psd { format!("R 不是正定矩阵（最小特征值 {:.3e}）。LQR 要求每个控制输入都有正的代价。", ev.min()) } else { format!("R 不是正定矩阵（最小特征值 {:.3e}）。本算子要求 R 对称正定（R 不定的 Riccati 方程不在范围内）。", ev.min()) }, "R 必须对称正定，例如 R = ρI（ρ > 0）。调 Q 无法解决该问题。")
            .path("/R")
            .detail("min_eigenvalue", json!(ev.min()))
            .remedy(modify_input("identity_r", "用单位阵作为 R（随后再按需调权重）", "low", true, json!([{"op": "replace", "path": "/R", "value": dense_real(&DMatrix::<f64>::identity(m, m))}])))
            .remedy(ask_user("ask", "向用户确认控制量权重")));
    }
    // joint weight PSD
    let (wmin, wnorm) = joint_min_eig(&q, &nmat, &r);
    let weight_psd = wmin >= -1e-10 * wnorm.max(1e-300);
    if require_psd && !weight_psd {
        return Err(OpError::new("E.DOMAIN.WEIGHT_NOT_PSD", format!("代价权重 [[Q,N],[Nᵀ,R]] 不是半正定（最小特征值 {wmin:.3e}），代价函数无下界。"), "检查 Q（需半正定）与交叉项 N（过大会破坏半正定）。")
            .path(&if has_n { format!("/{cross}") } else { "/Q".to_string() })
            .detail("min_eigenvalue", json!(wmin))
            .remedy(ask_user("ask", "向用户确认权重矩阵")));
    }
    Ok((LqrInput { a, b, q, r, n: nmat, has_n }, warnings, weight_psd))
}

/// Shared solver pipeline (validation already done): also used by control.math.care and control.design.kalman.
/// `cross` is the JSON Pointer of the cross-term input ("/N" here, "/S" for care), used in remediation patches.
pub(crate) fn care_core(meta: &aeoi_core::OperatorMeta, inp: LqrInput, ctx: &ExecCtx, cross: &str) -> Result<Output, OpError> {
    let LqrInput { a, b, q, r, n: nm, has_n: inp_has_n } = inp;
    let nx = a.nrows();
    let mut warnings = Vec::new();
    let chol = aeoi_core::kernels::nalg::cholesky(&r).unwrap();
    let rinv_bt = aeoi_core::kernels::nalg::chol_solve(&chol, &b.transpose()); // R⁻¹Bᵀ
    let rinv_nt = aeoi_core::kernels::nalg::chol_solve(&chol, &nm.transpose()); // R⁻¹Nᵀ
    let abar = &a - &b * &rinv_nt;
    let qbar = symmetrize(&(&q - &nm * &rinv_nt));
    let g = symmetrize(&(&b * &rinv_bt));
    // --- stabilizability (PBH) ---
    let a_eigs = eigenvalues(&a);
    let mut pbh_unstable: Option<f64> = None;
    let mut pbh_all = f64::INFINITY;
    for lam in &a_eigs {
        let smin = pbh(&a, &b, *lam);
        pbh_all = pbh_all.min(smin);
        if lam.re >= -1e-10 * a.norm().max(1.0) {
            pbh_unstable = Some(pbh_unstable.unwrap_or(f64::INFINITY).min(smin));
            if smin <= 1e-10 {
                return Err(OpError::new(
                    "E.DOMAIN.NOT_STABILIZABLE",
                    format!("(A,B) 不可镇定：特征值 λ = {:.6}{:+.6}j（Re ≥ 0）对应的模态不受输入影响，不存在使闭环稳定的状态反馈，CARE 无稳定化解。", lam.re, lam.im),
                    "这是模型结构问题，调整 Q/R 无效。需要为该模态增加执行器（修改 B），或确认 A 是否录入有误（含行列顺序：row-major）。",
                )
                .retryable(false)
                .path("/B")
                .detail("uncontrollable_eigenvalue", json!([lam.re, lam.im]))
                .detail("pbh_min_singular_value_rel", json!(smin))
                .detail("pbh_test", json!("σ_min([A−λI, B]) / ‖[A, B]‖_F ≤ 1e-10"))
                .remedy({
                    let mut patch = vec![
                        json!({"op": "replace", "path": "/B", "value": dense_real(&DMatrix::<f64>::identity(nx, nx))}),
                        json!({"op": "replace", "path": "/R", "value": dense_real(&DMatrix::<f64>::identity(nx, nx))}),
                    ];
                    if inp_has_n {
                        patch.push(json!({"op": "remove", "path": cross}));
                    }
                    modify_input("add_actuator", "示例：为每个状态各加一路输入（B = I，R = I），仅用于确认问题出在执行器配置", "low", true, Value::Array(patch))
                })
                .remedy(ask_user("ask", "向用户确认 A 矩阵与执行器配置")));
            }
            if smin < 1e-6 {
                warnings.push(Warning::new("W.NUMERICAL.NEAR_UNCONTROLLABLE", format!("不稳定模态 λ = {:.4}{:+.4}j 接近不可控（PBH 相对最小奇异值 {smin:.2e}），所需增益可能极大。", lam.re, lam.im)).path("/B"));
            }
        }
    }
    // --- imaginary-axis test on the symplectically balanced Hamiltonian (scale-independent, X-4a) ---
    // state scaling x = D x̃ with D = diag(2^k) (exact in binary): Ã = D⁻¹ĀD, G̃ = D⁻¹GD⁻¹, Q̃ = DQ̄D, H̃ = diag(D⁻¹, D)·H·diag(D, D⁻¹)
    let d = symplectic_balance(&abar, &g, &qbar);
    let ab = DMatrix::from_fn(nx, nx, |i, j| abar[(i, j)] * d[j] / d[i]);
    let gb = DMatrix::from_fn(nx, nx, |i, j| g[(i, j)] / (d[i] * d[j]));
    let qb = DMatrix::from_fn(nx, nx, |i, j| qbar[(i, j)] * (d[i] * d[j]));
    let h = hamiltonian(&ab, &gb, &qb);
    let hn = norm1(&h).max(1e-300);
    let h_eigs = eigenvalues(&h);
    let min_re = h_eigs.iter().map(|l| l.re.abs()).fold(f64::INFINITY, f64::min);
    let imag_err = |why: &str, ratio: f64| {
        OpError::new(
            "E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG",
            format!("Hamiltonian 矩阵在虚轴上（或数值上极接近虚轴）有特征值（平衡后 min|Re λ| / ‖H̃‖₁ = {ratio:.2e}；{why}），等价于 (Q, A) 在虚轴上有不可观模态，不存在稳定化解。"),
            "在 Q 中给这些模态加权（例如 Q 加一个小的正定项 εI），或检查系统是否有纯虚极点未被 Q 观测。",
        )
        .path("/Q")
        .detail("min_abs_real_rel", json!(ratio))
        .detail("basis", json!(why))
        .remedy(modify_input("regularize_q", "Q ← Q + 1e-6·I（小正则项，改变优化目标，需确认）", "medium", true, json!([{"op": "replace", "path": "/Q", "value": dense_real(&(&q + DMatrix::<f64>::identity(nx, nx) * 1e-6))}])))
    };
    // Near-axis eigenvalue of the balanced H is only a suspicion: confirm it directly (PBH observability of
    // (Q̄, Ā) at near-axis eigenvalues of Ā), otherwise solve and decide post hoc on the closed loop.
    let imag_suspect = min_re <= 1e3 * f64::EPSILON * hn;
    if imag_suspect {
        let an = abar.norm().max(1e-300);
        for lam in eigenvalues(&abar) {
            if lam.re.abs() <= 1e-6 * an {
                let smin = pbh(&abar.transpose(), &qbar, lam.conj());
                if smin <= 1e-10 {
                    return Err(imag_err(&format!("Ā 的特征值 {:.6}{:+.6}j 在 Q̄ 下不可观（PBH 相对最小奇异值 {smin:.2e}）", lam.re, lam.im), min_re / hn)
                        .detail("unobservable_eigenvalue", json!([lam.re, lam.im])));
                }
            }
        }
        warnings.push(Warning::new("W.NUMERICAL.ILL_CONDITIONED", format!("平衡后 Hamiltonian 特征值接近虚轴（min|Re λ| / ‖H̃‖₁ = {:.2e}），已求解并事后检验闭环稳定性。", min_re / hn)).path("/Q"));
    }
    let sign = |h: &DMatrix<f64>| -> Result<(DMatrix<f64>, usize, f64), OpError> {
        // matrix sign function on the unbalanced H (the balanced H̃ is used only for the imaginary-axis test:
        // in the parity runs the sign iteration on H̃ lost stabilizability on a 100-state, 3-input case that
        // the unbalanced iteration + Newton–Kleinman solves)
        let max_it = meta.manifest["limits"]["max_sign_iterations"].as_u64().unwrap_or(100) as usize;
        care_sign(h, nx, max_it, &|| ctx.check()).map_err(|e| match e {
            SignErr::Abort(e) => e,
            SignErr::Singular => OpError::new("E.NUMERICAL.SINGULAR", "符号函数迭代中矩阵奇异。", "检查 Hamiltonian 是否有接近零的特征值（系统接近不可镇定/不可检测）；可在 Q 中加小正则项。").path("/Q"),
            SignErr::NoConvergence(iters, last_diff) => OpError::new("E.NUMERICAL.NO_CONVERGENCE", format!("矩阵符号函数迭代 {iters} 步未收敛（最后相对变化 {last_diff:.2e}）。"), "问题可能极度病态（Hamiltonian 特征值接近虚轴）。尝试对状态做尺度归一化、在 Q 中加正则项，或增大 exec.timeout_ms。")
                .detail("iterations", json!(iters))
                .detail("last_relative_change", json!(last_diff))
                .remedy(ask_user("ask", "与用户确认是否可以对模型做尺度归一化")),
            SignErr::Subspace => OpError::new("E.NUMERICAL.SINGULAR", "由符号函数求 S 的最小二乘问题失败。", "问题可能极度病态。"),
        })
    };
    let h0 = hamiltonian(&abar, &g, &qbar);
    let (mut s, iters, last_diff) = match sign(&h0) {
        Ok(v) => v,
        Err(e) if imag_suspect && e.code.starts_with("E.NUMERICAL") => return Err(imag_err("符号函数迭代失败", min_re / hn).detail("numerical_failure", json!(e.code))),
        Err(e) => return Err(e),
    };
    let asym_raw = rel_asym(&s);
    s = symmetrize(&s);
    let resid = |s: &DMatrix<f64>| symmetrize(&(abar.transpose() * s + s * &abar - s * &g * s + &qbar));
    let sign_res = resid(&s).norm();
    // --- Newton–Kleinman refinement in K-form, as defect correction (shared Riccati kernel) ---
    let max_ref = meta.manifest["limits"]["max_states_for_refinement"].as_u64().unwrap_or(200) as usize;
    let max_nk = meta.manifest["limits"]["max_newton_iterations"].as_u64().unwrap_or(20) as usize;
    let nk = care_newton_kleinman(&a, &b, &q, &r, &nm, &chol, s, nx <= max_ref, max_nk, &|| ctx.check())?;
    let (s, newton_steps, nk_change, res_dd) = (nk.s, nk.steps, nk.change, nk.res_dd);
    let res = resid(&s);
    // K MUST be computed from the returned S (LQ-3 / v0.4.42): do not fold the unapplied Newton
    // increment (nk.s_lo) into the gain. Iterative refinement of RK = BᵀS + Nᵀ still uses this S.
    let zero = DMatrix::<f64>::zeros(s.nrows(), s.ncols());
    let k = gain_refined(&chol, &r, &b, &nm, &s, &zero);
    let acl = aeoi_core::kernels::riccati::closed_loop(&a, &b, &k);
    let mut cl = eigenvalues(&acl);
    sort_poles(&mut cl);
    let cl_stable = cl.iter().all(|p| p.re < 0.0);
    let s_eigs = DVector::from_vec(aeoi_core::kernels::nalg::sym_eigenvalues(&s));
    let s_psd = s_eigs.min() >= -1e-10 * s.norm().max(1e-300);
    if imag_suspect {
        let margin = cl.iter().map(|p| -p.re).fold(f64::INFINITY, f64::min);
        if !cl_stable || margin <= 1e3 * f64::EPSILON * norm1(&acl).max(1e-300) {
            return Err(imag_err(&format!("求解后闭环最大实部 {:.2e}，没有稳定裕度", -margin), min_re / hn));
        }
    }
    if !cl_stable {
        return Err(OpError::new("E.NUMERICAL.NO_CONVERGENCE", "求得的解没有使闭环稳定（数值失败）。", "问题可能极度病态；尝试对状态做尺度归一化，或在 Q 中加正则项。")
            .detail("closed_loop_max_real", json!(cl.iter().map(|p| p.re).fold(f64::NEG_INFINITY, f64::max)))
            .remedy(ask_user("ask", "与用户确认是否可以对模型做尺度归一化")));
    }
    let res_f = res.norm();
    let s_f = s.norm().max(1e-300);
    let scaled = res_f / (qbar.norm() + 2.0 * abar.norm() * s_f + g.norm() * s_f * s_f).max(1e-300);
    // v0.4.31 (10.47 AR-3): an eigenvalue of H on the imaginary axis can leave the closed loop stable while the
    // computed subspace is not a graph [I; S] (seen with indefinite Q): the residual then tells.
    if imag_suspect && scaled > 1e-6 {
        return Err(imag_err(&format!("求解后 CARE 缩放残差 {scaled:.2e}：稳定不变子空间不能写成 [I; S] 的形式"), min_re / hn).detail("care_rel_scaled", json!(scaled)));
    }
    // E-11b (v0.4.34): a computed S whose scaled residual exceeds RES_FAIL is not a solution; do not return it
    if !(scaled <= RES_FAIL) {
        return Err(res_fail_err("CARE", "care_rel_scaled", scaled));
    }
    if scaled > 1e-8 {
        warnings.push(Warning::new("W.NUMERICAL.LARGE_RESIDUAL", format!("CARE 缩放残差 {scaled:.2e} 偏大，结果精度可能不足。")).path("/A"));
    }
    // first-order a-posteriori error estimate via sep of the closed-loop Lyapunov operator
    let (sep, est) = if nx <= 20 {
        let l = lyap_operator(&(&abar - &g * &s));
        let sv = aeoi_core::kernels::nalg::singular_values(&l);
        let sep = sv.iter().cloned().fold(f64::INFINITY, f64::min);
        // compensated residual after refinement (the f64 residual sits at its rounding floor), plus the f64 representation error of S
        let r_est = if res_dd.is_finite() { res_dd } else { res_f };
        (Some(sep), if sep > 0.0 { Some(r_est / sep + 0.5 * f64::EPSILON * s_f) } else { None })
    } else {
        (None, None)
    };
    let cond_r = cond2(&r);
    let cond_s = cond2(&s);
    if cond_r > 1e8 {
        warnings.push(Warning::new("W.NUMERICAL.ILL_CONDITIONED", format!("cond(R) = {cond_r:.2e}，R⁻¹ 的计算会放大误差。")).path("/R"));
    }
    if let Some(e) = est {
        if e / s_f > 1e-6 {
            warnings.push(Warning::new("W.NUMERICAL.ILL_CONDITIONED", format!("S 的相对误差估计 {:.2e} 偏大（CARE 病态）。", e / s_f)).path("/A"));
        }
    }
    let result = json!({"K": dense_real(&k), "S": dense_real(&s), "closed_loop_poles": complex_vector(&cl)});
    let trust = json!({
        "convergence": {"applicable": true, "converged": true, "iterations": iters, "criterion": "‖Z_{k+1}−Z_k‖₁/‖Z_{k+1}‖₁ ≤ 1e-13 或停滞", "final_value": last_diff,
                        "newton_kleinman_steps": newton_steps, "care_residual_compensated_fro": opt_num(if res_dd.is_finite() { Some(res_dd) } else { None }), "newton_kleinman_final_change_rel": opt_num(if nk_change.is_nan() { None } else { Some(nk_change) }), "sign_function_residual_fro": sign_res,
                        "symplectic_balancing_log2_range": [d.iter().map(|v| v.log2()).fold(f64::INFINITY, f64::min), d.iter().map(|v| v.log2()).fold(f64::NEG_INFINITY, f64::max)]},
        "residual": {"care_abs_fro": res_f, "care_rel": res_f / s_f, "care_rel_scaled": scaled, "S_asymmetry_before_symmetrization_rel": asym_raw,
                     "definition": "care_rel = ‖ĀᵀS+SĀ−SGS+Q̄‖_F/‖S‖_F；care_rel_scaled 分母为 ‖Q̄‖_F+2‖Ā‖_F‖S‖_F+‖G‖_F‖S‖_F²（Ā=A−BR⁻¹Nᵀ, G=BR⁻¹Bᵀ, Q̄=Q−NR⁻¹Nᵀ）"},
        "condition": {"cond_R": num(cond_r), "cond_S": num(cond_s), "pbh_min_sv_rel_unstable_modes": opt_num(pbh_unstable), "pbh_min_sv_rel_all_modes": num(pbh_all),
                      "sep_closed_loop_lyapunov": opt_num(sep), "hamiltonian_min_abs_real_rel": min_re / hn, "hamiltonian_balanced": true},
        "error_estimate": match est {
            Some(e) => json!({"S_abs_fro": e, "S_rel": e / s_f, "basis": "一阶后验估计：Newton 修正量 ‖δS‖_F ≈ ‖Res‖_F / σ_min(I⊗A_clᵀ + A_clᵀ⊗I) + u‖S‖_F（Res 在 Newton–Kleinman 修正后用补偿算术计算，否则为 f64 残差），忽略二次项；非严格上界"}),
            None => Value::Null
        },
        "checks": {"S_symmetric": asym_raw <= 1e-8, "S_psd": s_psd, "closed_loop_stable": cl_stable, "residual_small": scaled <= RES_OK},
        "accuracy_grade": "B",
        "credentials": Value::Null
    });
    Ok(Output { result, trust, warnings })
}

/// Shared solver pipeline (validation already done): also used by control.math.dare and control.design.kalman.
/// `cross` is the JSON Pointer of the cross-term input ("/N" here, "/S" for dare), used in remediation patches.
pub(crate) fn dare_core(meta: &aeoi_core::OperatorMeta, inp: LqrInput, ctx: &ExecCtx, cross: &str) -> Result<Output, OpError> {
    let LqrInput { a, b, q, r, n: nm, has_n } = inp;
    let nx = a.nrows();
    let mut warnings = Vec::new();
    let chol = aeoi_core::kernels::nalg::cholesky(&r).unwrap();
    let rinv_bt = aeoi_core::kernels::nalg::chol_solve(&chol, &b.transpose());
    let rinv_nt = aeoi_core::kernels::nalg::chol_solve(&chol, &nm.transpose());
    let abar = &a - &b * &rinv_nt;
    let qbar = symmetrize(&(&q - &nm * &rinv_nt));
    let g = symmetrize(&(&b * &rinv_bt));
    // stabilizability: modes with |λ| ≥ 1 must be controllable
    let mut pbh_unstable: Option<f64> = None;
    for lam in eigenvalues(&a) {
        if lam.norm() >= 1.0 - 1e-10 {
            let s = pbh(&a, &b, lam);
            pbh_unstable = Some(pbh_unstable.unwrap_or(f64::INFINITY).min(s));
            if s <= 1e-10 {
                let mut patch = vec![json!({"op": "replace", "path": "/B", "value": dense_real(&DMatrix::<f64>::identity(nx, nx))}), json!({"op": "replace", "path": "/R", "value": dense_real(&DMatrix::<f64>::identity(nx, nx))})];
                if has_n {
                    patch.push(json!({"op": "remove", "path": cross}));
                }
                return Err(OpError::new("E.DOMAIN.NOT_STABILIZABLE", format!("(A,B) 不可镇定：特征值 λ = {:.6}{:+.6}j（|λ| ≥ 1）对应的模态不受输入影响，DARE 无稳定化解。", lam.re, lam.im), "这是模型结构问题，调 Q/R 无效。需为该模态增加执行器（修改 B），或检查 A（含 row-major 顺序）。")
                    .retryable(false).path("/B").detail("uncontrollable_eigenvalue", json!([lam.re, lam.im])).detail("pbh_min_singular_value_rel", json!(s))
                    .remedy(modify_input("add_actuator", "示例：为每个状态各加一路输入（B = I，R = I），仅用于确认问题出在执行器配置", "low", true, serde_json::Value::Array(patch)))
                    .remedy(ask_user("ask", "向用户确认 A 矩阵与执行器配置")));
            }
            if s < 1e-6 {
                warnings.push(Warning::new("W.NUMERICAL.NEAR_UNCONTROLLABLE", format!("不稳定模态 λ = {:.4}{:+.4}j 接近不可控（PBH {s:.2e}）。", lam.re, lam.im)).path("/B"));
            }
        }
    }
    // unit-circle unobservable modes of (Q̄, Ā) ⇔ symplectic pencil eigenvalues on the unit circle
    let mut uc_min = f64::INFINITY;
    for lam in eigenvalues(&abar) {
        if (lam.norm() - 1.0).abs() <= 1e-6 {
            let s = pbh(&abar.transpose(), &qbar, lam);
            uc_min = uc_min.min(s);
            if s <= 1e-10 {
                return Err(OpError::new("E.DOMAIN.SYMPLECTIC_UNIT_CIRCLE_EIG", format!("Ā 在单位圆上有特征值 λ = {:.6}{:+.6}j 且该模态不被 Q 观测：辛矩阵束在单位圆上有特征值，不存在稳定化解。", lam.re, lam.im), "在 Q 中给该模态加权（例如 Q 加小正定项 εI），或检查系统是否有未被 Q 观测的单位圆极点（如积分器）。")
                    .path("/Q").detail("eigenvalue", json!([lam.re, lam.im])).detail("pbh_rel", json!(s))
                    .remedy(modify_input("regularize_q", "Q ← Q + 1e-6·I（小正则项，改变优化目标，需确认）", "medium", true, json!([{"op": "replace", "path": "/Q", "value": dense_real(&(&q + DMatrix::<f64>::identity(nx, nx) * 1e-6))}]))));
            }
        }
    }
    // SDA (shared Riccati kernel)
    let max_it = meta.manifest["limits"]["max_sda_iterations"].as_u64().unwrap_or(100) as usize;
    let (hk, iters, last) = sda(&abar, &g, &qbar, max_it, &|| ctx.check()).map_err(|e| match e {
        SdaErr::Abort(e) => e,
        SdaErr::Singular => OpError::new("E.NUMERICAL.SINGULAR", "SDA 迭代中 I + G·H 奇异。", "问题极度病态；尝试状态尺度归一化或在 Q 中加正则项。").path("/Q"),
        SdaErr::NoConvergence(iters, last) => OpError::new("E.NUMERICAL.NO_CONVERGENCE", format!("SDA 迭代 {iters} 步未收敛（最后相对变化 {last:.2e}）。"), "问题可能极度病态（闭环特征值接近单位圆）。尝试状态尺度归一化、在 Q 中加正则项，或增大 exec.timeout_ms。")
            .detail("iterations", json!(iters)).detail("last_relative_change", json!(last))
            .remedy(ask_user("ask", "与用户确认是否可以对模型做尺度归一化")),
    })?;
    let s = symmetrize(&hk);
    let (res, k) = dare_residual(&a, &b, &q, &r, &nm, &s).ok_or_else(|| OpError::new("E.NUMERICAL.SINGULAR", "R + BᵀSB 奇异。", "检查 R。").path("/R"))?;
    let sda_res = res.norm();
    // Newton–Hewer refinement (shared Riccati kernel)
    let (s, res, k, newton) = newton_hewer(&a, &b, &q, &r, &nm, s, res, k, &|| ctx.check())?;
    let acl = aeoi_core::kernels::riccati::closed_loop(&a, &b, &k);
    let mut cl = eigenvalues(&acl);
    sort_poles(&mut cl);
    let rho = cl.iter().map(|p| p.norm()).fold(0.0, f64::max);
    if !(rho < 1.0) {
        return Err(OpError::new("E.NUMERICAL.NO_CONVERGENCE", format!("求得的解没有使闭环稳定（谱半径 {rho:.6}，数值失败）。"), "问题可能极度病态；尝试状态尺度归一化，或在 Q 中加正则项。")
            .detail("closed_loop_spectral_radius", json!(rho)).remedy(ask_user("ask", "与用户确认是否可以对模型做尺度归一化")));
    }
    let s_f = s.norm().max(f64::MIN_POSITIVE);
    let res_f = res.norm();
    let scaled = res_f / (q.norm() + s_f * (1.0 + a.norm().powi(2)) + (a.norm() * s_f * b.norm() + nm.norm()).powi(2) / r.norm().max(f64::MIN_POSITIVE)).max(f64::MIN_POSITIVE);
    if !(scaled <= RES_FAIL) {
        return Err(res_fail_err("DARE", "dare_rel_scaled", scaled));
    }
    if scaled > 1e-8 {
        warnings.push(Warning::new("W.NUMERICAL.LARGE_RESIDUAL", format!("DARE 缩放残差 {scaled:.2e} 偏大。")).path("/A"));
    }
    let s_psd = aeoi_core::kernels::nalg::sym_eigenvalues(&s).iter().cloned().fold(f64::INFINITY, f64::min) >= -1e-10 * s_f;
    let cond_r = cond2(&r);
    let cond_s = cond2(&s);
    if cond_r > 1e8 {
        warnings.push(Warning::new("W.NUMERICAL.ILL_CONDITIONED", format!("cond(R) = {cond_r:.2e}，R⁻¹ 的计算会放大误差。")).path("/R"));
    }
    // a-posteriori estimate: discrete closed-loop Lyapunov sep (min |λ_i λ̄_j − 1| — heuristic for non-normal A_cl)
    let sep = cl.iter().flat_map(|x| cl.iter().map(move |y| (x * y.conj() - 1.0).norm())).fold(f64::INFINITY, f64::min);
    let est = res_f / sep;
    let result = json!({"K": dense_real(&k), "S": dense_real(&s), "closed_loop_poles": complex_vector(&cl)});
    let trust = json!({
        "convergence": {"applicable": true, "converged": true, "iterations": iters, "criterion": "SDA：‖H_{k+1}−H_k‖_F/‖H_{k+1}‖_F ≤ 1e-15 或停滞", "final_value": last, "newton_hewer_steps": newton, "sda_residual_fro": sda_res},
        "residual": {"dare_abs_fro": res_f, "dare_rel": res_f / s_f, "dare_rel_scaled": scaled,
                     "definition": "dare_rel = ‖AᵀSA − S − (AᵀSB+N)(R+BᵀSB)⁻¹(BᵀSA+Nᵀ) + Q‖_F / ‖S‖_F；dare_rel_scaled 分母为 ‖Q‖+‖S‖(1+‖A‖²)+(‖A‖‖S‖‖B‖+‖N‖)²/‖R‖"},
        "condition": {"cond_R": num(cond_r), "cond_S": num(cond_s), "pbh_min_sv_rel_unstable_modes": opt_num(pbh_unstable), "closed_loop_spectral_radius": rho,
                      "unit_circle_unobservable_pbh_min": num(uc_min), "sep_closed_loop_eig": num(sep)},
        "error_estimate": {"S_abs_fro": num(est), "S_rel": num(est / s_f), "basis": "启发式：‖Res‖_F / min|λ_iλ̄_j − 1|（λ ∈ eig(A_cl)），A_cl 非正规时偏乐观；非严格上界"},
        "checks": {"S_symmetric": true, "S_psd": s_psd, "closed_loop_stable": true, "residual_small": scaled <= RES_OK},
        "accuracy_grade": "B",
        "credentials": Value::Null
    });
    Ok(Output { result, trust, warnings })
}
