#!/usr/bin/env python3
"""AEOI second implementation (v0.3): Python + numpy/scipy, wire level (MCP over stdio, spec 9.4 CF-1).

Operators
  control.math.lyap              (10.10)  scipy Bartels-Stewart; manifest derived from the reference manifest
  signal.spectral.fft            (10.17)  own mixed-radix DIT FFT + Bluestein, not numpy.fft
  linalg.system.solve            (10.19)  own LU / Householder QR with exact-dot residuals and refinement
  interp.grid.interp1            (10.20)  own linear/nearest/previous/next/pchip; spline slopes via LAPACK dgtsv
  calculus.quadrature.integral   (10.31)  own expression language (3.15) and adaptive Gauss-Kronrod (7, 15)
  control.lti.bode               (10.1)   own Horner / zpk product / batched complex LU (aeoi_lti.freqresp)
  control.lti.step               (10.2)   own Pade-13 scaling-squaring expm (Van Loan ZOH) + recursion
  control.lti.convert            (10.4)   own canonical realizations, R-7 ss2tf, zero dynamics for ss -> zpk
  fit.poly.roots                 (10.34)  own balanced companion + Francis double-shift QR + Newton, inclusion radii
  linalg.subspace.rank           (10.37)  own one-sided Hestenes Jacobi SVD (aeoi_kernels.jacobi_svd) + rank decision
  linalg.matrix.pinv             (10.39)  same SVD kernel and rank decision as rank
  linalg.decomp.qr               (10.43)  own Householder QR (dlarfg convention) + R_ii >= 0 sign fix
  linalg.decomp.chol             (10.44)  own column Cholesky on the upper triangle, correctly rounded dots
  linalg.matrix.det              (10.36)  LU of op_linsolve + frexp mantissa/exponent product + Hager-Higham estimate
  signal.filter.filtfilt         (10.50)  odd extension + FF-2 steady state + own transposed DF-II (aeoi_iir.df2t), twice
  signal.design.freqz            (10.51)  Horner in z (aeoi_kernels.polyval_c via aeoi_iir.horner_tf) + FZ-3 bounds
  signal.design.cheby1           (10.52)  own cheb1ap + zpk transforms + prewarped bilinear (aeoi_iir.design), BW-4 sos
  signal.design.cheby2           (10.53)  own cheb2ap, same design path as cheby1
  optim.scalar.fminbnd           (10.46)  own Brent / FMM fmin on the 3.15 expression language (aeoi_expr) + grid probe
  linalg.system.lstsq            (10.58)  same Jacobi SVD + rank_decision as rank/pinv (LM-1..6)
  control.math.care              (10.47)  own Hamiltonian matrix sign (Byers) + Roberts SVD + Newton–Kleinman
  control.math.dare              (10.48)  own SDA (Chu–Fan–Lin–Xu) + at most 3 Newton–Hewer steps
  control.design.kalman          (10.49)  dual of care/dare (KF-6); discrete also returns M, Z
  optim.quadratic.quadprog       (10.45)  own primal active-set QP; H must be PD (Cholesky); Phase I projections
  control.lti.nyquist            (10.54)  bode's frequency grid + freqresp; NQ-2 band; full-contour winding NQ-5

  aeoi_lti.py      shared LtiSystem parsing / validation / conversion / frequency response (all control operators)
  aeoi_kernels.py  shared numerics: balance, Hessenberg, Francis QR (hqr), LU, batched complex LU, expm, polynomials
  aeoi_iir.py      shared digital-filter layer (round 4): b/a / sos parsing, the filter recursion, FL-4 residual,
                   Horner frequency response, Chebyshev prototypes, frequency transforms, bilinear, zpk -> sos
  aeoi_schur.py    shared real Schur (eigvals + inverse iteration + Householder QR deflation), Bartels–Stewart
                   Lyapunov (continuous and discrete), Byers matrix sign
  aeoi_riccati.py  CARE / DARE solvers used by care, dare and kalman (no scipy.linalg.solve_*_are)

What is independent and what is not
  * fft, linsolve, interp1, integral (round 1) and bode, step, convert, roots (round 2) were written only from
    spec-v0.4.md, profiles/, examples/<op>/, schemas/ and golden files; the Rust reference (rust/), the golden
    generators and the conformance rule files were not read. Their manifests are written here (own method ids,
    backend, algorithm text, accuracy claims, codes actually emitted); I/O schemas are the profiles' linked
    schemas, inlined.
  * No python-control, no scipy.signal, no numpy.roots / numpy.linalg.eig / LAPACK on the round-2 result paths:
    eigenvalues, LU and expm are aeoi_kernels' own code; step uses numpy matmul (OpenBLAS) for small products.
  * Same lineage with the golden values, admitted:
      - the step-metric details (settling_min / settling_max include y_inf, overshoot / undershoot / peak
        formulas) follow python-control 0.10 step_info as I know it from its public source, because the profile
        defines these only by reference to python-control (SPEC_FINDINGS PY-50);
      - the realizations follow the scipy tf2ss / ss2tf conventions the spec names (3.10 R-6, R-7);
      - interp1 (spline uses LAPACK dgtsv, same published formulas as scipy) and lyap (scipy LAPACK).
  * Round 3 (rank, pinv, qr, chol, det) under the same rules; no numpy.linalg / scipy.linalg / LAPACK on the
    result paths (SVD, QR, Cholesky, LU are own code).
  * Round 4 (filtfilt, freqz, cheby1, cheby2, fminbnd) under the same rules: no scipy.signal, no scipy.optimize,
    no numpy.linalg / LAPACK; Python math / cmath and numpy element-wise arithmetic only. cheby1 and cheby2 share
    one design module; filtfilt's poles use the polynomial-root code of fit.poly.roots (aeoi_lti._roots).
  * Round 5 (lstsq, care, dare, kalman, quadprog, nyquist): written from the protocol spec, the relevant
    profiles, schemas, conformance/README.md, aeoi_hash.py, existing python_scipy modules, and golden/example
    REQUESTS only (shapes, defaults, error codes) — not expected result bodies, rust/, generators, rule
    files, conformance/tests/, or docs/reference-impl.md (author Q3 B). No scipy.linalg.solve_*_are and no
    numpy.linalg / LAPACK on the result path; Riccati uses the self-written Hamiltonian / Schur-vector
    kernels in aeoi_schur.py and aeoi_riccati.py (author Q4 A). nyquist reuses bode's frequency grid and
    aeoi_lti.freqresp so G is bitwise identical on a shared request.
  * Envelope, receipt, fingerprints, errors and method_policy live in aeoi_common.py; JCS and the
    json array digest are reused from conformance/aeoi_hash.py (itself an independent rewrite).
"""
import json
import os
import sys

# P-3: single-threaded BLAS for the small matrix products (must precede the numpy import)
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import aeoi_common as C  # noqa: E402
import op_fft  # noqa: E402
import op_trapz  # noqa: E402
import op_norm  # noqa: E402
import op_conv  # noqa: E402
import op_quantile  # noqa: E402
import op_fzero  # noqa: E402
import op_integral  # noqa: E402
import op_interp1  # noqa: E402
import op_linsolve  # noqa: E402
import op_lyap  # noqa: E402
import op_bode  # noqa: E402
import op_step  # noqa: E402
import op_convert  # noqa: E402
import op_roots  # noqa: E402
import op_rank  # noqa: E402
import op_pinv  # noqa: E402
import op_qr  # noqa: E402
import op_chol  # noqa: E402
import op_det  # noqa: E402
import op_filtfilt  # noqa: E402
import op_freqz  # noqa: E402
import op_cheby  # noqa: E402
import op_fminbnd  # noqa: E402
import op_lstsq  # noqa: E402
import op_care  # noqa: E402
import op_dare  # noqa: E402
import op_kalman  # noqa: E402
import op_quadprog  # noqa: E402
import op_nyquist  # noqa: E402

OPERATORS = [op_lyap.Lyap(), op_fft.FFT(), op_linsolve.LinSolve(), op_interp1.Interp1(), op_integral.Integral(),
             op_bode.Bode(), op_step.Step(), op_convert.Convert(), op_roots.Roots(),
             op_rank.Rank(), op_pinv.Pinv(), op_qr.QR(), op_chol.Chol(), op_det.Det(),
             op_filtfilt.FiltFilt(), op_freqz.Freqz(), op_cheby.Cheby1(), op_cheby.Cheby2(), op_fminbnd.Fminbnd(),
             op_lstsq.Lstsq(), op_care.Care(), op_dare.Dare(), op_kalman.Kalman(),
             op_quadprog.Quadprog(), op_nyquist.Nyquist(), op_trapz.Trapz(), op_norm.Norm(), op_conv.Conv(), op_quantile.Quantile(), op_fzero.Fzero()]
for _op in OPERATORS:   # E-11c: publish where a non-finite result is legitimate (v0.4.49)
    if _op.OP_ID in C.NONFINITE_ALLOWED:
        _op.MANIFEST["receipt"].setdefault("nonfinite_allowed", C.NONFINITE_ALLOWED[_op.OP_ID])
BY_TOOL = {op.tool_name: op for op in OPERATORS}
PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")


def _manifest_uri(op):
    return f"aeoi://operators/{op.OP_ID}/{op.VERSION}/manifest"


def resources():
    out = [{"uri": "aeoi://operators", "name": "operator catalog", "mimeType": "application/json"}]
    for op in OPERATORS:
        out.append({"uri": _manifest_uri(op), "name": f"{op.OP_ID} manifest", "mimeType": "application/json"})
    for sid in C.CORE:
        out.append({"uri": sid, "name": sid, "mimeType": "application/schema+json"})
    return out


def read_resource(uri):
    if uri == "aeoi://operators":
        return {"spec": C.SPEC, "implementation": {"name": C.IMPL_NAME, "version": C.IMPL_VERSION, "form": "wire"},
                "operators": [{"id": op.OP_ID, "version": op.VERSION, "tool": op.tool_name, "manifest": _manifest_uri(op)}
                              for op in OPERATORS]}
    for op in OPERATORS:
        if uri == _manifest_uri(op):
            return op.MANIFEST
    if uri in C.CORE:
        return C.CORE[uri]
    return None


def handle(msg):
    method, mid, p = msg.get("method"), msg.get("id"), msg.get("params") or {}
    if mid is None:
        return None     # notification

    def ok(r):
        return {"jsonrpc": "2.0", "id": mid, "result": r}

    def err(c, m):
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": c, "message": m}}

    if method == "initialize":
        pv = p.get("protocolVersion")
        return ok({"protocolVersion": pv if pv in PROTOCOLS else PROTOCOLS[0],
                   "capabilities": {"tools": {}, "resources": {}},
                   "serverInfo": {"name": C.IMPL_NAME, "version": C.IMPL_VERSION}})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": [C.mcp_tool_entry(op) for op in OPERATORS]})
    if method == "tools/call":
        op = BY_TOOL.get(p.get("name"))
        if op is None:
            return err(-32602, f"Unknown tool: {p.get('name')}")
        args = p.get("arguments")
        env = C.call_operator(op, {} if args is None else args)
        return ok({"content": C.summary_content(env), "structuredContent": env, "isError": env["status"] == "error"})
    if method == "resources/list":
        return ok({"resources": resources()})
    if method == "resources/read":
        uri = p.get("uri", "")
        doc = read_resource(uri)
        if doc is None:
            return err(-32002, f"Resource not found: {uri}")
        return ok({"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(doc, ensure_ascii=False)}]})
    return err(-32601, f"Method not found: {method}")


def main():
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as e:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"parse error: {e}"}}
        else:
            try:
                resp = handle(msg)
            except Exception as e:  # last resort: never crash the stdio loop
                resp = {"jsonrpc": "2.0", "id": msg.get("id") if isinstance(msg, dict) else None,
                        "error": {"code": -32603, "message": f"internal error: {e}"}}
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
