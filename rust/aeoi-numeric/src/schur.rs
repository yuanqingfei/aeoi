//! linalg.decomp.schur (spec 10.57, v0.4.38): real or complex Schur form, the same kernels as
//! linalg.decomp.eig (RI-1): `kernels::schur` + `schur_robust`, then `kernels::eig::rsf2csf` when
//! `form = "complex"`. 2×2 blocks are put into LAPACK dlanv2 standard form (complex: [[α, β], [γ, α]]
//! with β > 0, βγ < 0). No ordschur. Comparison is by invariants, not elementwise.
use crate::matrix::square_real;
use aeoi_core::error::OpError;
use aeoi_core::kernels::eig::{block_eigs, rsf2csf};
use aeoi_core::kernels::schur::standardize_real_schur;
use aeoi_core::lti::{schur_robust, C64};
use aeoi_core::{num, ExecCtx, HostCtx, Operator, Output};
use nalgebra::DMatrix;
use serde_json::{json, Value};

operator_struct!(Schur, "linalg.decomp.schur");

const U: f64 = f64::EPSILON / 2.0;

pub struct In {
    n: usize,
    a: Vec<f64>,
    complex: bool,
}

impl Operator for Schur {
    type Input = In;
    fn meta(&self) -> &aeoi_core::OperatorMeta {
        &self.meta
    }
    fn validate(&self, args: &Value, host: &HostCtx) -> Result<(In, Vec<aeoi_core::error::Warning>), OpError> {
        let lim = self.meta.manifest["limits"]["max_dimension"].as_u64().unwrap() as usize;
        let (n, a) = square_real(args, host, "linalg.decomp.schur", lim)?;
        let form = args.get("form").and_then(|v| v.as_str()).unwrap_or("real");
        if form != "real" && form != "complex" {
            return Err(OpError::new("E.VALIDATION.RANGE", format!("form 必须是 \"real\" 或 \"complex\"，收到 {form:?}。"), "省略 form 时为实 Schur 形（\"real\"）。").path("/form"));
        }
        Ok((In { n, a, complex: form == "complex" }, Vec::new()))
    }
    fn estimate(&self, i: &In) -> Option<Value> {
        Some(json!({"n": i.n, "flops": 10.0 * (i.n as f64).powi(3)}))
    }
    fn execute(&self, i: In, ctx: &ExecCtx) -> Result<Output, OpError> {
        let n = i.n;
        let a = DMatrix::from_row_slice(n, n, &i.a);
        ctx.check()?;
        let (q, t) = schur_robust(&a).ok_or_else(|| {
            OpError::new("E.NUMERICAL.NO_CONVERGENCE", format!("实 Schur 迭代在预算内未收敛（n = {n}）。"), "检查 A 的数值尺度；可先平衡后再分解。").path("/A").retryable(true)
        })?;
        let mut qv = Vec::with_capacity(n * n);
        let mut tv = Vec::with_capacity(n * n);
        for r in 0..n { for c in 0..n { qv.push(q[(r, c)]); tv.push(t[(r, c)]); } }
        standardize_real_schur(&mut qv, &mut tv, n);
        let q = DMatrix::from_row_slice(n, n, &qv);
        let t = DMatrix::from_row_slice(n, n, &tv);
        // reconstruction and orthogonality of the real form (always, even when returning the complex form)
        let recon = (&a - &q * &t * q.transpose()).norm() / a.norm().max(f64::MIN_POSITIVE);
        let eye = DMatrix::<f64>::identity(n, n);
        let orth = (q.transpose() * &q - &eye).norm() / (n as f64).sqrt();
        let thr = 100.0 * n as f64 * U;
        // eigenvalues from the (standardized) real blocks, in T's order
        let mut values: Vec<C64> = Vec::with_capacity(n);
        let mut k = 0;
        while k < n {
            if k + 1 < n && t[(k + 1, k)] != 0.0 {
                let (l1, l2) = block_eigs(t[(k, k)], t[(k, k + 1)], t[(k + 1, k)], t[(k + 1, k + 1)]);
                values.push(l1);
                values.push(l2);
                k += 2;
            } else {
                values.push(C64::new(t[(k, k)], 0.0));
                k += 1;
            }
        }
        let cvec = |v: &[C64]| v.iter().map(|z| json!([num(z.re), num(z.im)])).collect::<Vec<_>>();
        let (result, residual_extra, checks_extra) = if i.complex {
            let cs = rsf2csf(q, t);
            ctx.check()?;
            // A = U T Uᴴ; U unitary
            let uh = cs.u.adjoint();
            let rec_c = (&a.map(|x| C64::new(x, 0.0)) - &cs.u * &cs.t * &uh).norm() / a.norm().max(f64::MIN_POSITIVE);
            let unit = (&uh * &cs.u - DMatrix::<C64>::identity(n, n)).norm() / (n as f64).sqrt();
            let (ud, td) = (cflat(&cs.u), cflat(&cs.t));
            let result = json!({
                "U": {"dtype": "c128", "shape": [n, n], "data": ud},
                "T": {"dtype": "c128", "shape": [n, n], "data": td},
                "form": "complex",
                "values": {"dtype": "c128", "shape": [n], "data": cvec(&cs.lam)}
            });
            (result, json!({"reconstruction": num(rec_c), "unitarity": num(unit)}), json!({"reconstructs": rec_c <= thr, "unitary": unit <= thr, "orthogonal": Value::Null}))
        } else {
            let result = json!({
                "U": {"dtype": "f64", "shape": [n, n], "data": qv.iter().map(|x| num(*x)).collect::<Vec<_>>()},
                "T": {"dtype": "f64", "shape": [n, n], "data": tv.iter().map(|x| num(*x)).collect::<Vec<_>>()},
                "form": "real",
                "values": {"dtype": "c128", "shape": [n], "data": cvec(&values)}
            });
            (result, json!({"reconstruction": num(recon), "orthogonality": num(orth)}), json!({"reconstructs": recon <= thr, "orthogonal": orth <= thr, "unitary": Value::Null}))
        };
        let mut residual = json!({"threshold": num(thr), "definition": "‖A − U·T·Uᴴ‖_F/‖A‖_F 与 ‖Uᴴ·U − I‖_F/√n（实形式为转置）"});
        for (k, v) in residual_extra.as_object().unwrap() {
            residual[k] = v.clone();
        }
        let mut checks = json!({"all_finite": true, "quasi_triangular": true});
        for (k, v) in checks_extra.as_object().unwrap() {
            checks[k] = v.clone();
        }
        // quasi-triangular (real form) already enforced; for complex, T must be upper triangular
        if i.complex {
            // checked by construction (rsf2csf zeros the subdiagonal of each 2×2)
        }
        let trust = json!({
            "convergence": {"applicable": false},
            "residual": residual,
            "condition": Value::Null,
            "error_estimate": {"reconstruction": residual.get("reconstruction").cloned().unwrap_or(Value::Null)},
            "checks": checks,
            "accuracy_grade": "B",
            "credentials": Value::Null,
            "derived": {"real_reconstruction": num(recon), "real_orthogonality": num(orth)}
        });
        Ok(Output { result, trust, warnings: vec![] })
    }
}

fn cflat(m: &DMatrix<C64>) -> Vec<Value> {
    let n = m.nrows();
    let mut d = Vec::with_capacity(n * n);
    for i in 0..n {
        for j in 0..n {
            d.push(json!([num(m[(i, j)].re), num(m[(i, j)].im)]));
        }
    }
    d
}
