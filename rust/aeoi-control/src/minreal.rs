//! control.lti.minreal — minimal realization / pole-zero cancellation (spec 10.91).
//!
//! State-space models: orthogonal Kalman decomposition via the SVD of the controllability matrix
//! (reachable subspace) and, on the reachable part, the observability matrix. SISO tf/zpk: cancel
//! pole-zero pairs within the relative tolerance. MIMO tf converts to its block-diagonal ss
//! realization first and returns the minimal ss (spec 10.91 MN-2).
use crate::check_states;
use crate::ctrb_obsv::ctrb;
use aeoi_core::error::{OpError, Warning};
use aeoi_core::kernels::nalg::svd_thin;
use aeoi_core::lti::{parse_lti, Lti, SsData, C64};
use aeoi_core::matrix::dense_real;
use aeoi_core::sysalg::{lti_json, response_discrepancy, tf2zpk, tf_normalize, zpk2tf};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use nalgebra::DMatrix;
use serde_json::{json, Value};

operator_struct!(Minreal, "control.lti.minreal");

const DEFAULT_TOL: f64 = 1.4901161193847656e-8; // sqrt(f64::EPSILON)

pub struct MinrealInput {
    pub sys: Lti,
    pub tol: f64,
}

fn rank_basis(m: &DMatrix<f64>, tol: f64) -> Option<(DMatrix<f64>, usize)> {
    if m.nrows() == 0 || m.ncols() == 0 {
        return Some((DMatrix::identity(m.nrows(), m.nrows()), 0));
    }
    let (s, u, _v) = svd_thin(m)?;
    if s.is_empty() || s.iter().any(|x| !x.is_finite()) {
        return None;
    }
    let thr = tol * s[0];
    let r = s.iter().filter(|x| **x > thr).count();
    Some((u, r))
}

fn rank_of(m: &DMatrix<f64>, tol: f64) -> Option<usize> {
    rank_basis(m, tol).map(|(_, r)| r)
}

fn minimal_ss(ss: &SsData, tol: f64) -> Result<(SsData, DMatrix<f64>, usize), OpError> {
    let n = ss.a.nrows();
    if n == 0 {
        return Ok((ss.clone(), DMatrix::identity(0, 0), 0));
    }
    let kc = ctrb(&ss.a, &ss.b);
    let (uc, rc) = rank_basis(&kc, tol).ok_or_else(|| OpError::new("E.NUMERICAL.NO_CONVERGENCE", "可控性矩阵的 SVD 未收敛，无法做 Kalman 分解。", "检查系统尺度；可先缩放状态后重试。").path("/system/A"))?;
    if rc == 0 {
        return Ok((SsData { a: DMatrix::zeros(0, 0), b: DMatrix::zeros(0, ss.b.ncols()), c: DMatrix::zeros(ss.c.nrows(), 0), d: ss.d.clone(), ts: ss.ts }, DMatrix::identity(n, n), n));
    }
    let t1 = uc.transpose();
    let a1 = &t1 * &ss.a * &t1.transpose();
    let b1 = &t1 * &ss.b;
    let c1 = &ss.c * &t1.transpose();
    let a_r = a1.view((0, 0), (rc, rc)).into_owned();
    let b_r = b1.rows(0, rc).into_owned();
    let c_r = c1.columns(0, rc).into_owned();
    let ko = ctrb(&a_r.transpose(), &c_r.transpose());
    let (uo, ro) = rank_basis(&ko, tol).ok_or_else(|| OpError::new("E.NUMERICAL.NO_CONVERGENCE", "可观性矩阵的 SVD 未收敛，无法做 Kalman 分解。", "检查系统尺度；可先缩放状态后重试。").path("/system/A"))?;
    if rc == n && ro == n {
        return Ok((ss.clone(), DMatrix::identity(n, n), 0));
    }
    let t2 = uo.transpose();
    let a2 = &t2 * &a_r * &t2.transpose();
    let b2 = &t2 * &b_r;
    let c2 = &c_r * &t2.transpose();
    let a_m = a2.view((0, 0), (ro, ro)).into_owned();
    let b_m = b2.rows(0, ro).into_owned();
    let c_m = c2.columns(0, ro).into_owned();
    let out = SsData { a: a_m, b: b_m, c: c_m, d: ss.d.clone(), ts: ss.ts };
    let u = if ro == rc && rc == n {
        DMatrix::identity(n, n)
    } else if rc == n {
        t2 * &t1
    } else {
        let mut blk = DMatrix::identity(n, n);
        for i in 0..rc {
            for j in 0..rc {
                blk[(i, j)] = t2[(i, j)];
            }
        }
        blk * &t1
    };
    Ok((out, u, n - ro))
}

fn is_real_like(z: C64, tol: f64) -> bool {
    z.im.abs() <= 1e-12 * z.norm().max(1.0) * (1.0 + tol)
}

fn near(a: C64, b: C64, tol: f64) -> bool {
    (a - b).norm() <= tol * a.norm().max(b.norm()).max(1.0)
}

fn nearest(target: C64, roots: &[C64], used: &[bool], tol: f64) -> Option<usize> {
    let mut best: Option<(usize, f64)> = None;
    for (j, r) in roots.iter().enumerate() {
        if used[j] || !near(target, *r, tol) {
            continue;
        }
        let d = (target - *r).norm();
        if best.map(|b| d < b.1).unwrap_or(true) {
            best = Some((j, d));
        }
    }
    best.map(|b| b.0)
}

fn cancel_pairs(z: &[C64], p: &[C64], tol: f64) -> (Vec<C64>, Vec<C64>, usize) {
    let (mut uz, mut up) = (vec![false; z.len()], vec![false; p.len()]);
    let mut n = 0usize;
    for i in 0..z.len() {
        if uz[i] {
            continue;
        }
        let zi = z[i];
        let j = match nearest(zi, p, &up, tol) {
            Some(j) => j,
            None => continue,
        };
        if is_real_like(zi, tol) {
            if !is_real_like(p[j], tol) {
                continue;
            }
            uz[i] = true;
            up[j] = true;
            n += 1;
            continue;
        }
        if p[j].im * zi.im <= 0.0 {
            continue;
        }
        let Some(ic) = nearest(zi.conj(), z, &uz, tol) else { continue };
        if ic == i || is_real_like(z[ic], tol) {
            continue;
        }
        let Some(jc) = nearest(p[j].conj(), p, &up, tol) else { continue };
        if jc == j || is_real_like(p[jc], tol) {
            continue;
        }
        uz[i] = true;
        uz[ic] = true;
        up[j] = true;
        up[jc] = true;
        n += 2;
    }
    let zr: Vec<C64> = z.iter().enumerate().filter(|(i, _)| !uz[*i]).map(|(_, x)| *x).collect();
    let pr: Vec<C64> = p.iter().enumerate().filter(|(j, _)| !up[*j]).map(|(_, x)| *x).collect();
    (zr, pr, n)
}

fn count_cancelable(z: &[C64], p: &[C64], tol: f64) -> usize {
    cancel_pairs(z, p, tol).2
}

fn tf_zpk_cancel(kind: &str, sys: &Lti, tol: f64) -> Result<(Lti, usize), OpError> {
    let ts = sys.ts();
    let (z, p, k, orig_p) = match sys {
        Lti::Tf { num, den, .. } => {
            let (z, p, k) = tf2zpk(&num[0][0], &den[0][0]);
            (z, p, k, p_len(&den[0][0]))
        }
        Lti::Zpk { z, p, k, .. } => (z.clone(), p.clone(), *k, p.len()),
        _ => unreachable!(),
    };
    if k == 0.0 {
        let out = if kind == "tf" {
            Lti::Tf { num: vec![vec![vec![0.0]]], den: vec![vec![vec![1.0]]], ts, siso: true }
        } else {
            Lti::Zpk { z: vec![], p: vec![], k: 0.0, ts }
        };
        return Ok((out, orig_p));
    }
    let (zr, pr, removed) = cancel_pairs(&z, &p, tol);
    let out = if kind == "tf" {
        let (n, d) = zpk2tf(&zr, &pr, k);
        Lti::Tf { num: vec![vec![n]], den: vec![vec![d]], ts, siso: true }
    } else {
        Lti::Zpk { z: zr, p: pr, k, ts }
    };
    Ok((out, removed))
}

fn p_len(den: &[f64]) -> usize {
    den.iter().position(|x| *x != 0.0).map(|k| den.len() - 1 - k).unwrap_or(0)
}

fn lti_finite(sys: &Lti) -> bool {
    match sys {
        Lti::Tf { num, den, .. } => num.iter().flatten().flatten().all(|x| x.is_finite()) && den.iter().flatten().flatten().all(|x| x.is_finite()),
        Lti::Zpk { z, p, k, .. } => z.iter().all(|c| c.re.is_finite() && c.im.is_finite()) && p.iter().all(|c| c.re.is_finite() && c.im.is_finite()) && k.is_finite(),
        Lti::Ss { a, b, c, d, .. } => a.iter().all(|x| x.is_finite()) && b.iter().all(|x| x.is_finite()) && c.iter().all(|x| x.is_finite()) && d.iter().all(|x| x.is_finite()),
    }
}

fn ss_is_minimal(ss: &SsData, tol: f64) -> bool {
    let n = ss.a.nrows();
    if n == 0 {
        return true;
    }
    let rc = rank_of(&ctrb(&ss.a, &ss.b), tol);
    let ro = rank_of(&ctrb(&ss.a.transpose(), &ss.c.transpose()), tol);
    rc == Some(n) && ro == Some(n)
}

fn out_is_minimal(sys: &Lti, tol: f64) -> bool {
    match sys {
        Lti::Ss { a, b, c, d, ts } => ss_is_minimal(&SsData { a: a.clone(), b: b.clone(), c: c.clone(), d: d.clone(), ts: *ts }, tol),
        Lti::Tf { num, den, .. } => {
            let (z, p, k) = tf2zpk(&num[0][0], &den[0][0]);
            k == 0.0 || count_cancelable(&z, &p, tol) == 0
        }
        Lti::Zpk { z, p, k, .. } => *k == 0.0 || count_cancelable(z, p, tol) == 0,
    }
}

impl Operator for Minreal {
    type Input = MinrealInput;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(MinrealInput, Vec<Warning>), OpError> {
        let mut w = Vec::new();
        let sys = parse_lti(&args["system"], "/system", host, &mut w, self.meta.max_dense("/system/A"))?;
        let n = sys.to_ss().a.nrows();
        check_states(&self.meta, n, "/system")?;
        let tol = args.get("tol").and_then(|x| x.as_f64()).unwrap_or(DEFAULT_TOL);
        Ok((MinrealInput { sys, tol }, w))
    }
    fn estimate(&self, i: &MinrealInput) -> Option<Value> {
        let n = i.sys.to_ss().a.nrows();
        Some(json!({"states": n, "flops_estimate": 80 * n.pow(3)}))
    }
    fn execute(&self, inp: MinrealInput, _ctx: &ExecCtx) -> Result<Output, OpError> {
        let MinrealInput { sys, tol } = inp;
        let mut warnings = Vec::new();
        let (out, u_opt, removed) = match &sys {
            Lti::Ss { .. } => {
                let ss = sys.to_ss();
                let (m, u, r) = minimal_ss(&ss, tol)?;
                (Lti::Ss { a: m.a, b: m.b, c: m.c, d: m.d, ts: m.ts }, Some(u), r)
            }
            Lti::Tf { num, den: _, siso, .. } => {
                if !*siso && (num.len() > 1 || num[0].len() > 1) {
                    warnings.push(Warning::new("W.DOMAIN.REALIZATION_DEPENDENT", "MIMO tf 先按逐元素可控标准型块对角实现（非最小）再最小化；返回的是 ss，U 是相对于该块对角实现的 Kalman 变换。").path("/system"));
                    let ss = sys.to_ss();
                    let (m, u, r) = minimal_ss(&ss, tol)?;
                    (Lti::Ss { a: m.a, b: m.b, c: m.c, d: m.d, ts: m.ts }, Some(u), r)
                } else {
                    let (m, r) = tf_zpk_cancel("tf", &sys, tol)?;
                    (m, None, r)
                }
            }
            Lti::Zpk { .. } => {
                let (m, r) = tf_zpk_cancel("zpk", &sys, tol)?;
                (m, None, r)
            }
        };
        let mut out = out;
        tf_normalize(&mut out);
        let resp = response_discrepancy(&sys, &out).unwrap_or(0.0);
        let resp_tol = (10.0 * tol).max(1e-8);
        let minimal = out_is_minimal(&out, tol);
        let finite = lti_finite(&out) && removed <= 1000 && tol.is_finite() && tol > 0.0 && u_opt.as_ref().map(|u| u.iter().all(|x| x.is_finite())).unwrap_or(true);
        let u_orth_err = u_opt.as_ref().map(|u| {
            let n = u.nrows();
            (&u.transpose() * u - DMatrix::identity(n, n)).norm()
        }).unwrap_or(0.0);
        let u_ok = u_orth_err <= 1e-8 * (u_opt.as_ref().map(|u| u.nrows().max(1) as f64).unwrap_or(1.0));
        let transformed = match (&sys, &out, u_opt.as_ref()) {
            (Lti::Ss { .. }, Lti::Ss { a, b, c, d, .. }, Some(u)) | (Lti::Tf { .. }, Lti::Ss { a, b, c, d, .. }, Some(u)) => {
                let aa = u * &sys.to_ss().a * u.transpose();
                let bb = u * &sys.to_ss().b;
                let cc = &sys.to_ss().c * u.transpose();
                let n = a.nrows();
                let e = (aa.view((0, 0), (n, n)).into_owned() - a).norm()
                    + (bb.rows(0, n).into_owned() - b).norm()
                    + (cc.columns(0, n).into_owned() - c).norm()
                    + (d - &sys.to_ss().d).norm();
                e / (sys.to_ss().a.norm().max(1.0))
            }
            _ => 0.0,
        };
        let checks = json!({"minimal": minimal, "response_consistent": resp <= resp_tol, "all_finite": finite,
            "transformation_valid": u_ok && transformed <= 1e-8});
        let result = json!({
            "system": lti_json(&out),
            "U": u_opt.as_ref().map(dense_real).unwrap_or(Value::Null),
            "removed": removed,
            "tolerance": num(tol),
        });
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": {
                "response": {"rel": num(resp), "threshold": num(resp_tol), "definition": "response_discrepancy 在虚轴 / 单位圆上 9 个测试点上的 max|ΔG|/max|G|"},
                "transformation": {"rel": num(transformed), "u_orthogonal_abs": num(u_orth_err), "u_orthogonal_threshold": 1e-8 * (u_opt.as_ref().map(|u| u.nrows().max(1)).unwrap_or(1)) as f64,
                    "definition": "U·A·Uᵀ 的前 r×r 块与 A_m，U·B / C·Uᵀ 与 B_m/C_m 的相对差；U 正交；tf/zpk 不适用时为 0"},
                "minimality_removed": removed,
            },
            "condition": {"state_dim": sys.to_ss().a.nrows(), "minimal_dimension": out.to_ss().a.nrows(), "removed": removed, "tolerance": num(tol),
                "definition": "removed = 删去状态数（ss / MIMO tf）或对消零极对数（tf/zpk）；tolerance 为生效的相对容差"},
            "error_estimate": {"basis": "Kalman 分解 / 零极对消的容差是建模选择；response 残差为后验旁证；U 与最小实现只在状态符号 / 正交基内唯一"},
            "checks": checks,
            "accuracy_grade": "B",
            "credentials": Value::Null,
        });
        Ok(Output { result, trust, warnings })
    }
}
