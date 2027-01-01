//! control.analysis.ctrb_obsv — controllability / observability matrices, numerical rank, Gramians (spec 10.6).
use crate::check_states;
use crate::poles_zeros::stability_review;
use aeoi_core::error::{OpError, Warning};
use aeoi_core::lti::{eigenvalues, parse_lti, Lti, SsData};
use aeoi_core::matrix::{dense_real, dense_real_nd};
use aeoi_core::sysalg::{lyap_bs, lyap_residual, pbh, LyapKind};
use aeoi_core::{num, opt_num, ExecCtx, HostCtx, Operator, Output};
use nalgebra::DMatrix;
use serde_json::{json, Value};

operator_struct!(CtrbObsv, "control.analysis.ctrb_obsv");

pub struct CoInput {
    pub sys: Lti,
    pub ss: SsData,
    pub kind: &'static str,
    pub gramians: bool,
    pub rtol: Option<f64>,
}

pub fn ctrb(a: &DMatrix<f64>, b: &DMatrix<f64>) -> DMatrix<f64> {
    let (n, m) = (a.nrows(), b.ncols());
    let mut k = DMatrix::zeros(n, n * m);
    let mut blk = b.clone();
    for i in 0..n {
        k.view_mut((0, i * m), (n, m)).copy_from(&blk);
        blk = a * blk;
    }
    k
}

/// (rank, singular values descending, tol used, gap ratio σ_r/σ_{r+1})
pub(crate) fn num_rank(m: &DMatrix<f64>, rtol: Option<f64>) -> (usize, Vec<f64>, f64, Option<f64>) {
    if m.is_empty() {
        return (0, vec![], 0.0, None);
    }
    let mut sv: Vec<f64> = aeoi_core::kernels::nalg::singular_values(&m);
    sv.sort_by(|a, b| b.total_cmp(a));
    let rt = rtol.unwrap_or(m.nrows().max(m.ncols()) as f64 * f64::EPSILON);
    let tol = sv[0] * rt;
    let r = sv.iter().filter(|s| **s > tol).count();
    let gap = if r > 0 && r < sv.len() { Some(sv[r - 1] / sv[r].max(f64::MIN_POSITIVE)) } else { None };
    (r, sv, tol, gap)
}

/// Minimality of a state-space realization, for `control.lti.balreal` (spec 10.90 BL-4): the
/// controllability and observability staircase forms (`sysalg::ctrb_staircase`) both have full
/// dimension. v0.4.68: the Krylov-matrix rank used by this operator's own report is not scale
/// invariant (A·1e8 was declared non-minimal), so minimality no longer uses it.
pub(crate) fn minimal(a: &DMatrix<f64>, b: &DMatrix<f64>, c: &DMatrix<f64>) -> bool {
    let n = a.nrows();
    if n == 0 {
        return true;
    }
    let rtol = MINIMAL_RTOL * n as f64;
    let rc = aeoi_core::sysalg::ctrb_staircase(a, b, rtol).map(|(_, r)| r);
    let ro = aeoi_core::sysalg::ctrb_staircase(&a.transpose(), &c.transpose(), rtol).map(|(_, r)| r);
    rc == Some(n) && ro == Some(n)
}

/// Relative rank tolerance per state for balreal's minimality test (n·1e3·eps ≈ 2.2e-13·n).
const MINIMAL_RTOL: f64 = 1e3 * f64::EPSILON;

impl Operator for CtrbObsv {
    type Input = CoInput;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(CoInput, Vec<Warning>), OpError> {
        let mut w = Vec::new();
        let sys = parse_lti(&args["system"], "/system", host, &mut w, self.meta.max_dense("/system/A"))?;
        let ss = sys.to_ss();
        check_states(&self.meta, ss.a.nrows(), "/system")?;
        if !matches!(sys, Lti::Ss { .. }) {
            w.push(Warning::new("W.DOMAIN.REALIZATION_DEPENDENT", format!("输入为 {}，已按可控标准型实现；可控/可观矩阵与 Gramian 依赖于所选实现（可控性在该实现下恒成立）。", sys.kind())).path("/system"));
        }
        if ss.a.nrows() == 0 {
            return Err(OpError::new("E.VALIDATION.SHAPE", "系统没有状态（n = 0），可控/可观矩阵无定义。", "这是纯增益系统，无需该分析。").path("/system"));
        }
        Ok((CoInput { ss, kind: sys.kind(), sys, gramians: args.get("gramians").and_then(|x| x.as_bool()).unwrap_or(false), rtol: args.get("rank_rtol").and_then(|x| x.as_f64()) }, w))
    }
    fn execute(&self, inp: CoInput, ctx: &ExecCtx) -> Result<Output, OpError> {
        let ss = &inp.ss;
        let n = ss.a.nrows();
        let mut warnings = Vec::new();
        let kc = ctrb(&ss.a, &ss.b);
        let ko = ctrb(&ss.a.transpose(), &ss.c.transpose()).transpose();
        ctx.check()?;
        // A^k B overflows for large ‖A‖ (A·1e150 with n = 4 panicked in the rank sort, v0.4.68).
        if kc.iter().chain(ko.iter()).any(|x| !x.is_finite()) {
            return Err(OpError::new(
                "E.NUMERICAL.OVERFLOW",
                "可控 / 可观矩阵 [B AB … A^(n−1)B] 的元素超出 f64 范围（‖A‖^(n−1) 溢出），无法计算数值秩。",
                "先对系统做时间尺度缩放（A 乘以一个小常数），可控性 / 可观性不变；或用 control.lti.minreal（阶梯形算法，与尺度无关）判断最小性。",
            )
            .path("/system/A"));
        }
        let (rc, svc, tolc, gapc) = num_rank(&kc, inp.rtol);
        let (ro, svo, tolo, gapo) = num_rank(&ko, inp.rtol);
        // PBH cross-check
        let eig = eigenvalues(&ss.a);
        let pbh_c = eig.iter().map(|l| pbh(&ss.a, &ss.b, *l)).fold(f64::INFINITY, f64::min);
        let pbh_o = eig.iter().map(|l| pbh(&ss.a.transpose(), &ss.c.transpose(), *l)).fold(f64::INFINITY, f64::min);
        let pbh_thr = 1e-10;
        for (name, full, p, gap) in [("可控", rc == n, pbh_c, gapc), ("可观", ro == n, pbh_o, gapo)] {
            if full != (p > pbh_thr) {
                warnings.push(Warning::new("W.NUMERICAL.RANK_AMBIGUOUS", format!("{name}性判定不一致：Krylov 矩阵数值秩判为{}，但 PBH 最小相对奇异值为 {p:.2e}（阈值 {pbh_thr:.0e}）。Krylov 矩阵通常病态，PBH 更可信。", if full { "满秩" } else { "降秩" })).path("/system"));
            } else if let Some(g) = gap {
                if g < 1e3 {
                    warnings.push(Warning::new("W.NUMERICAL.RANK_AMBIGUOUS", format!("{name}性矩阵的奇异值在秩阈值附近没有明显间隙（σ_r/σ_(r+1) = {g:.2e}），数值秩对容差敏感。")).path("/system"));
                }
            }
        }
        let condc = svc[0] / svc[n - 1].max(f64::MIN_POSITIVE);
        if rc == n && condc > 1e12 {
            warnings.push(Warning::new("W.NUMERICAL.ILL_CONDITIONED", format!("可控性矩阵条件数 {condc:.2e} 很大：系统“接近不可控”，或状态尺度差异大；请参考 trust 中的 PBH 值。")).path("/system"));
        }
        // Gramians
        let continuous = ss.ts == 0.0;
        let (stable, proof) = stability_review(&inp.sys, &eig, &mut warnings);
        let proved = proof["proved"] == true;
        ctx.check()?;
        let mut gram_trust = Value::Null;
        let gram = if inp.gramians {
            if !stable {
                warnings.push(Warning::new("W.DOMAIN.GRAMIAN_UNDEFINED", if proved { "已证明系统不满足严格渐近稳定条件，无限时域 Gramian 不存在，gramians 置为 null。" } else { "浮点极点显示系统不是渐近稳定的（未取得证明），gramians 置为 null。" }).path("/gramians"));
                Value::Null
            } else {
                let kind = if continuous { LyapKind::Continuous } else { LyapKind::Discrete };
                let qc = &ss.b * ss.b.transpose();
                let qo = ss.c.transpose() * &ss.c;
                // Too close to the boundary for binary64: only the Gramians are withheld, ranks and minimality stand.
                let solved = if proof["rounded_stable"] == false {
                    None
                } else {
                    lyap_bs(&ss.a, &qc, kind).ok().zip(lyap_bs(&ss.a.transpose(), &qo, kind).ok())
                };
                if let Some(((wc, ic), (wo, io))) = solved {
                    let wc = (&wc + wc.transpose()) * 0.5;
                    let wo = (&wo + wo.transpose()) * 0.5;
                    let (rcn, rcs) = lyap_residual(&ss.a, &qc, &wc, kind);
                    let (ron, ros) = lyap_residual(&ss.a.transpose(), &qo, &wo, kind);
                    gram_trust = json!({"controllability_rel_residual": rcn / rcs.max(f64::MIN_POSITIVE), "observability_rel_residual": ron / ros.max(f64::MIN_POSITIVE),
                        "separation_min": num(ic.separation.min(io.separation)), "definition": "‖A W + W Aᵀ + BBᵀ‖_F / (2‖A‖_F‖W‖_F + ‖BBᵀ‖_F)（离散：‖A W Aᵀ − W + BBᵀ‖_F / (‖A‖²‖W‖+‖W‖+‖BBᵀ‖)），可观同理"});
                    json!({"controllability": dense_real(&wc), "observability": dense_real(&wo)})
                } else {
                    warnings.push(Warning::new("W.NUMERICAL.ILL_CONDITIONED", if proved { "系统已证明严格稳定，Gramian 存在；但稳定余量小于双精度计算的分辨力，无法给出可信数值，gramians 置为 null。秩与最小性不受影响。" } else { "系统极点过于接近稳定边界，Gramian 的 Lyapunov 方程数值奇异，gramians 置为 null。秩与最小性不受影响。" }).path("/gramians"));
                    Value::Null
                }
            }
        } else {
            Value::Null
        };
        let pack = |k: &DMatrix<f64>, r: usize, sv: &Vec<f64>| json!({"matrix": dense_real(k), "rank": r, "singular_values": dense_real_nd(&[sv.len()], sv), "full_rank": r == n});
        let result = json!({"ctrb": pack(&kc, rc, &svc), "obsv": pack(&ko, ro, &svo), "gramians": gram, "minimal": rc == n && ro == n});
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": gram_trust,
            "condition": {"ctrb_rank_tolerance": tolc, "obsv_rank_tolerance": tolo, "ctrb_sv_gap_at_rank": opt_num(gapc), "obsv_sv_gap_at_rank": opt_num(gapo),
                          "pbh_ctrb_min_rel_sv": num(pbh_c), "pbh_obsv_min_rel_sv": num(pbh_o), "pbh_threshold": pbh_thr, "ctrb_condition": num(condc),
                          "realization": if inp.kind == "ss" { "given ss" } else { "controllable canonical form (scipy tf2ss convention)" }, "stability": proof},
            "error_estimate": {"basis": "秩为整数判定（T0）；Krylov 矩阵元素为精确的矩阵乘积（T1）；Gramian 见 residual"},
            "checks": {"pbh_agrees_ctrb": (rc == n) == (pbh_c > pbh_thr), "pbh_agrees_obsv": (ro == n) == (pbh_o > pbh_thr), "asymptotically_stable": stable,
                       // Post-condition for /gramians only. The proof itself is in condition.stability.
                       "stability_proved": if inp.gramians { json!(proved) } else { Value::Null }},
            "accuracy_grade": "B",
            "credentials": Value::Null
        });
        Ok(Output { result, trust, warnings })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{find, registry};

    fn tf(den: Value, ts: f64) -> Value {
        json!({"kind": "tf", "num": [1.0], "den": den, "ts": ts})
    }
    fn call(op: &str, args: Value) -> Value {
        find(&registry(), op).unwrap().call(&args, &HostCtx::default())
    }
    fn has(e: &Value, code: &str) -> bool {
        e["warnings"].as_array().unwrap().iter().any(|w| w["code"] == code)
    }

    /// P9.2 cases 1 and 2: the rounded poles of the realization sit on the wrong side of the axis.
    #[test]
    fn six_operators_agree_on_the_same_denominator() {
        let time = json!({"mode": "uniform", "t_final": 5.0, "dt": 1.0, "unit": "s"});
        for (den, truth) in [
            (json!([1.0, 1.4147809768276745, 3.862197355873858, 5.464163347844476]), true),
            (json!([1.0, 4.931023723353537, 1080.8463048369872, 5329.678770450194]), false),
        ] {
            let sys = tf(den, 0.0);
            for op in ["poles_zeros", "step", "stepinfo", "impulse", "lsim", "ctrb_obsv"] {
                let (id, args) = match op {
                    "poles_zeros" => ("control.lti.poles_zeros", json!({"system": sys})),
                    "ctrb_obsv" => ("control.analysis.ctrb_obsv", json!({"system": sys, "gramians": true})),
                    "lsim" => ("control.lti.lsim", json!({"system": sys, "time": {"dt": 1.0, "unit": "s"},
                        "u": {"dtype": "f64", "shape": [6], "data": [1.0, 1.0, 1.0, 1.0, 1.0, 1.0]}})),
                    "step" => ("control.lti.step", json!({"system": sys, "time": time})),
                    "stepinfo" => ("control.lti.stepinfo", json!({"system": sys, "time": time})),
                    _ => ("control.lti.impulse", json!({"system": sys, "time": time})),
                };
                let e = call(id, args);
                assert_ne!(e["status"], "error", "{op}: {}", e["error"]);
                let flag = if e["result"]["stable"].is_null() { &e["trust"]["checks"]["asymptotically_stable"] } else { &e["result"]["stable"] };
                assert_eq!(flag, truth, "{op}");
                assert_eq!(e["trust"]["condition"]["stability"]["proved"], true, "{op}");
                // poles_zeros takes roots of the denominator, the others eigenvalues of the realization.
                if op != "poles_zeros" {
                    assert_eq!(e["trust"]["condition"]["stability"]["corrected"], true, "{op}");
                }
                assert!(has(&e, "W.NUMERICAL.ILL_CONDITIONED"), "{op}");
                if op == "ctrb_obsv" {
                    // No Gramian either way: it does not exist, or its size is below what binary64 poles resolve.
                    assert!(e["result"]["gramians"].is_null());
                    assert_eq!(has(&e, "W.DOMAIN.GRAMIAN_UNDEFINED"), !truth);
                    assert_ne!(e["receipt"]["evidence"]["claim"], "unverified");
                } else if op == "lsim" || op == "impulse" {
                    assert_eq!(has(&e, "W.DOMAIN.UNSTABLE_SYSTEM"), !truth, "{op}");
                }
            }
        }
    }

    /// A proved stable system whose Lyapunov equation is singular in binary64 used to fail as a whole.
    #[test]
    fn unresolvable_gramian_keeps_the_ranks() {
        let a = json!({"dtype": "f64", "shape": [2, 2], "data": [-1e-17, 0.0, 0.0, -1.0]});
        let sys = json!({"kind": "ss", "A": a, "B": {"dtype": "f64", "shape": [2, 1], "data": [1.0, 1.0]},
                         "C": {"dtype": "f64", "shape": [1, 2], "data": [1.0, 1.0]},
                         "D": {"dtype": "f64", "shape": [1, 1], "data": [0.0]}, "ts": 0.0});
        let e = call("control.analysis.ctrb_obsv", json!({"system": sys, "gramians": true}));
        assert_eq!(e["status"], "ok_with_warnings", "{}", e["error"]);
        assert_eq!(e["trust"]["checks"]["asymptotically_stable"], true);
        assert!(e["result"]["gramians"].is_null());
        assert_eq!(e["result"]["ctrb"]["rank"], 2);
        assert_eq!(e["result"]["obsv"]["rank"], 2);
        assert!(e["warnings"].as_array().unwrap().iter().any(|w| w["code"] == "W.NUMERICAL.ILL_CONDITIONED" && w["path"] == "/gramians"));
    }

    /// Without a proof only what depends on stability is withheld from reuse.
    #[test]
    fn unproved_stability_guards_the_gramians_only() {
        // z^40 is stable, but a degree of 40 exceeds the proof budget.
        let mut den = vec![0.0; 41];
        den[0] = 1.0;
        let q = json!({"system": tf(json!(den), 1.0), "gramians": true});
        let e = call("control.analysis.ctrb_obsv", q.clone());
        assert_eq!(e["trust"]["condition"]["stability"]["proved"], false);
        assert!(e["receipt"]["evidence"]["unreliable"].as_array().unwrap().contains(&json!("/gramians")));
        let mut plain = q;
        plain["gramians"] = json!(false);
        let e = call("control.analysis.ctrb_obsv", plain);
        assert!(e["trust"]["checks"]["stability_proved"].is_null());
        assert!(!e["receipt"]["evidence"]["failed"].as_array().unwrap().contains(&json!("stability_proved")));
        let imp = call("control.lti.impulse", json!({"system": tf(json!(den), 1.0), "time": {"mode": "uniform", "t_final": 5.0, "dt": 1.0, "unit": "s"}}));
        assert_eq!(imp["trust"]["checks"]["stability_proved"], false);
        assert_eq!(imp["receipt"]["evidence"]["claim"], "verified");
    }
}
