"""The runner must pass the unmodified second implementation and fail every mutant for the stated reason.

    python3 -I conformance/tests/test_runner_catches_mutants.py      (from the repository root)
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUNNER = os.path.join(ROOT, "conformance", "aeoi_conformance.py")
MUTANT = os.path.join(ROOT, "conformance", "tests", "mutant_server.py")
SERVER = os.path.join(ROOT, "conformance", "impls", "python_scipy", "server.py")
PROXY = os.path.join(ROOT, "conformance", "tests", "proxy_mutant.py")
REF = os.path.join(ROOT, "rust", "target", "release", "aeoi-mcp")

# proxy mutants over the reference implementation (rules_control.py): needle that must appear among the failed
# checks, or None for an equivalent answer that must pass on every case
PROXY_EXPECT = {
    "selection_lie": ("control.math.lyap", "method_selection echoes policy"),
    "policy_missing": ("control.math.lyap", "method_selection echoes policy"),
    "broken_patch": ("control.math.lyap", "applies as a JSON Patch"),
    "pz_pole_wrong": ("control.lti.poles_zeros", "poles: matched set"),
    "pz_reordered": ("control.lti.poles_zeros", None),
    "bode_mag_wrong": ("control.lti.bode", "magnitude"),
    "bode_phase_360": ("control.lti.bode", "phase on the spec's branch"),
    "step_y_wrong": ("control.lti.step", "y: max"),
    "lqr_S_wrong": ("control.design.lqr", "S: rel_fro"),
    "lqr_poles_reordered": ("control.design.lqr", None),
    "care_X_wrong": ("control.math.care", "X: rel_fro"),
    "dare_poles_reordered": ("control.math.dare", None),
    "dare_weight_psd_flipped": ("control.math.dare", "weight_psd equals"),
    "kalman_filter_gain_as_L": ("control.design.kalman", "L: rel_fro"),
    "lyap_residual_small_dropped": ("control.math.lyap", "E-11b: residual_small declared"),
    "kalman_residual_overclaim": ("control.design.kalman", "E-11b: residual_small = true agrees"),
    "dlqr_S_wrong": ("control.design.dlqr", "S: rel_fro"),
    "nyquist_conjugate": ("control.lti.nyquist", "points: |ΔH|/|H|"),
    "nyquist_ccw_convention": ("control.lti.nyquist", "N = Z − P"),
    "nyquist_boundary_poles_in_P": ("control.lti.nyquist", "open_loop_unstable_poles equals"),
    "dcgain_inf_sign": ("control.lti.dcgain", "dcgain: |Δ|"),
    "pid_num": ("control.design.pid", "tf num: max absolute"),
    "pade_den": ("control.lti.pade", "tf den: max absolute"),
    "c2d_A_wrong": ("control.lti.c2d", "transfer-function values"),
    "c2d_equivalent": ("control.lti.c2d", None),
    "lsim_y_wrong": ("control.lti.lsim", "y: max"),
    "lsim_interp_mislabeled": ("control.lti.lsim", "interpolation equals"),
    "pidtune_kp_wrong": ("control.design.pidtune", "gains Kp"),
    "pidtune_controller_wrong": ("control.design.pidtune", "recomputed by the runner"),
    "fft_bin_wrong": ("signal.spectral.fft", "X: per channel"),
    "fft_shifted_frequencies": ("signal.spectral.fft", "frequency: |Δ|"),
    "fft_scale_wrong": ("signal.spectral.fft", "Parseval, recomputed by the runner"),
    "ode_y_wrong": ("ode.ivp.solve", "y vs truth"),
    "ode_states_reordered": ("ode.ivp.solve", "states echo the request"),
    "ode_overclaims": ("ode.ivp.solve", "tolerance_consistent = true ⇒"),
    "linsolve_x_wrong": ("linalg.system.solve", "x vs exact answer"),
    "linsolve_overclaims": ("linalg.system.solve", "backward_stable = true ⇒"),
    "linsolve_fallback_ulp": ("linalg.system.solve", "correctly rounded exact solution"),
    "linsolve_fallback_hidden": ("linalg.system.solve", "method echoes"),
    "interp1_one_ulp": ("interp.grid.interp1", "node hits exact"),
    "interp1_count_wrong": ("interp.grid.interp1", "out_of_range_count recomputed"),
    "polyfit_coef_wrong": ("fit.poly.polyfit", "p vs exact answer"),
    "polyfit_mu_wrong": ("fit.poly.polyfit", "mu vs exact mean"),
    "polyval_value_wrong": ("fit.poly.polyval", "y vs the exact value"),
    "polyval_bound_zeroed": ("fit.poly.polyval", "claim: |y − p(t)| ≤ error_bound"),
    "roots_value_wrong": ("fit.poly.roots", "simple roots vs mpmath truth"),
    "roots_radius_understated": ("fit.poly.roots", "claim: every true root lies within error_radius"),
    "roots_unsorted": ("fit.poly.roots", "roots sorted"),
    "quadprog_lambda_sign": ("optim.quadratic.quadprog", "multipliers"),
    "quadprog_x_wrong": ("optim.quadratic.quadprog", "x vs the true optimum"),
    "fminbnd_no_warning": ("optim.scalar.fminbnd", "BETTER_POINT_FOUND"),
    "filtfilt_y_delayed": ("signal.filter.filtfilt", "FF-1 – FF-3 at 40 digits"),
    "filtfilt_padding_mislabelled": ("signal.filter.filtfilt", "padding = odd echoed"),
    "freqz_conjugate": ("signal.design.freqz", "h vs B/A at 40 digits"),
    "freqz_phase_wrapped": ("signal.design.freqz", "phase unwrapped"),
    "cheby1_even_gain_uncorrected": ("signal.design.cheby1", "z, p, k vs the exact construction"),
    "cheby2_edge_mislabelled": ("signal.design.cheby2", "edge_meaning = stopband_edge"),
    "lu_perm_swapped": ("linalg.decomp.lu", "perm equals"),
    "qr_sign_not_normalised": ("linalg.decomp.qr", "R_ii ≥ 0"),
    "chol_wrong_triangle": ("linalg.decomp.chol", "triangle as requested"),
    "rank_off_by_one": ("linalg.subspace.rank", "rank equals the true rank"),
    "rank_overclaims": ("linalg.subspace.rank", "claim: rank_well_separated"),
    "basis_null_scaled": ("linalg.subspace.basis", "orthonormality of the returned bases"),
    "pinv_scaled": ("linalg.matrix.pinv", "X vs the true pseudoinverse"),
    "norm_rel_1e12": ("linalg.matrix.norm", "norm vs the truth"),
    "cond_reciprocal": ("linalg.matrix.cond", "cond vs the truth"),
    "inv_transposed": ("linalg.matrix.inv", "X vs exact inverse"),
    "inv_overclaims": ("linalg.matrix.inv", "claim: forward_error_below_one"),
    "det_sign_flipped": ("linalg.matrix.det", "sign equals"),
    "det_never_zero": ("linalg.matrix.det", "singular data"),
    "det_log_wrong": ("linalg.matrix.det", "ln|det| vs exact"),
    "convert_gain_wrong": ("control.lti.convert", "response of the returned system vs the INPUT"),
    "convert_realization_mislabeled": ("control.lti.convert", "realization as fixed by CV-2"),
    "eig_vectors_swapped": ("linalg.decomp.eig", "recomputed by the runner"),
    "eig_pair_order": ("linalg.decomp.eig", "ordering"),
    "eig_value_wrong": ("linalg.decomp.eig", "values vs exact eigenvalues"),
    "svd_u_sign_only": ("linalg.decomp.svd", "U·diag(s)·Vᵀ"),
    "svd_both_signs": ("linalg.decomp.svd", "sign rule"),
    "butter_pole_wrong": ("signal.design.butter", "z, p, k vs the exact"),
    "butter_warning_dropped": ("signal.design.butter", "exactly when the b/a"),
    "filter_y_wrong": ("signal.filter.filter", "y, zf vs the exact"),
    "filter_state_dropped": ("signal.filter.filter", "y, zf vs the exact"),
    "fzero_x_wrong": ("nonlinear.root.fzero", "nearest exact root"),
    "fzero_warning_dropped": ("nonlinear.root.fzero", "BRACKET_SEARCHED exactly"),
    "fsolve_x_wrong": ("nonlinear.system.fsolve", "x vs the exact root"),
    "fsolve_residual_zeroed": ("nonlinear.system.fsolve", "recomputed by the runner"),
    "linprog_lambda_sign": ("optim.linear.linprog", "KKT recomputed"),
    "fmincon_x_wrong": ("optim.local.fmincon", "x vs the analytic"),
    "fmincon_lambda_dropped": ("optim.local.fmincon", "Lagrangian stationarity"),
    "fminsearch_x_shifted": ("optim.local.fminsearch", "x vs the analytic"),
    "integral_value_wrong": ("calculus.quadrature.integral", "value vs the 50-digit truth"),
    "integral_error_understated": ("calculus.quadrature.integral", "error estimate covers"),
    "trapz_value_ulps": ("calculus.quadrature.trapz", "exact rational trapezoidal"),
    "expm_E_scaled": ("linalg.func.expm", "E vs the true expm"),
    "expm_E_transposed": ("linalg.func.expm", "E vs the true expm"),
    "schur_T_below_subdiag": ("linalg.decomp.schur", "quasi-triangular in dlanv2"),
    "schur_values_wrong": ("linalg.decomp.schur", "values: matched set"),
    "schur_similar_signflip": ("linalg.decomp.schur", None),
    "lstsq_X_scaled": ("linalg.system.lstsq", "X vs the true min-norm"),
    "lstsq_rank_off_by_one": ("linalg.system.lstsq", "rank equals the true rank"),
    "moments_mean_scaled": ("stats.describe.moments", "exact rational mean"),
    "moments_var_zero": ("stats.describe.moments", "exact second moment"),
    "quantile_median_shifted": ("stats.describe.quantile", "type-5 quantile at p = 1/2"),
    "quantile_type7": ("stats.describe.quantile", "type-5 formula"),
    "lsqnonlin_x_shifted": ("optim.lsq.lsqnonlin", "known minimiser"),
    "lsqnonlin_residual_zeroed": ("optim.lsq.lsqnonlin", "returned residual equals"),
    "lsqnonlin_active_wrong": ("optim.lsq.lsqnonlin", "active_bounds"),
    "lsqnonlin_bounds_wrong": ("optim.lsq.lsqnonlin", "bounds_used echoes"),
    "lsqnonlin_lambda_wrong": ("optim.lsq.lsqnonlin", "lambda.lower"),
    "lsqnonlin_x0_effective_wrong": ("optim.lsq.lsqnonlin", "x0_effective"),
    "lsqcurvefit_x_shifted": ("fit.nonlinear.lsqcurvefit", "known minimiser"),
    "lsqcurvefit_yfit_wrong": ("fit.nonlinear.lsqcurvefit", "yfit equals"),
    "lsqcurvefit_active_wrong": ("fit.nonlinear.lsqcurvefit", "active_bounds"),
    "lsqcurvefit_bounds_wrong": ("fit.nonlinear.lsqcurvefit", "bounds_used echoes"),
    "lsqcurvefit_lambda_wrong": ("fit.nonlinear.lsqcurvefit", "lambda.lower"),
    "lsqcurvefit_p0_effective_wrong": ("fit.nonlinear.lsqcurvefit", "p0_effective"),
    "griddata_values": ("interp.scattered.griddata", "griddata values"),
    "griddata_count": ("interp.scattered.griddata", "griddata method and outside_count"),
    "bvp_condition": ("ode.bvp.solve", "BVP condition diagnostic"),
    "pde_conflated": ("pde.parabolic.pdepe", "PDE refinement uncertainty"),
    "profile_sides": ("stats.doseresponse.bmd", "BMD conditional profile limits"),
    "pde_space": ("pde.parabolic.pdepe", "PDE grid refinement difference"),
    "pde_guard": ("pde.parabolic.pdepe", "PDE spatial consistency reporting"),
    "pde_value": ("pde.parabolic.pdepe", "PDE solution vs Radau"),
    "pde_mesh": ("pde.parabolic.pdepe", "PDE mesh and geometry"),
    "bmd_selected_wrong": ("stats.doseresponse.bmd", "selected model minimises"),
    "bvp_overclaims": ("ode.bvp.solve", "receipt claim equals"),
    "pde_overclaims": ("pde.parabolic.pdepe", "receipt claim equals"),
    "bvp_y": ("ode.bvp.solve", "BVP nodal values"),
    "bvp_derivative": ("ode.bvp.solve", "BVP nodal derivatives"),
    "bmd_bmd_wrong": ("stats.doseresponse.bmd", "BMD = positive root"),
    "bmd_bmdl_wrong": ("stats.doseresponse.bmd", "profile likelihood at lower bound"),
    "bmd_lof_wrong": ("stats.doseresponse.bmd", "recomputed LOF p-value"),
    "bmd_aic_wrong": ("stats.doseresponse.bmd", "recomputed AIC"),
    "bmd_bmdl_fixed_target": ("stats.doseresponse.bmd", "profile likelihood at lower bound"),
    "lsqlin_x_scaled": ("optim.lsq.lsqlin", "true optimum"),
    "lsqlin_resnorm_wrong": ("optim.lsq.lsqlin", "resnorm equals"),
    "fir1_b_scaled": ("signal.design.fir1", "windowed-sinc truth"),
    "fir1_order_wrong": ("signal.design.fir1", "used order"),
    "pwelch_pxx_scaled": ("signal.spectral.pwelch", "Welch truth"),
    "gradient_edge_central": ("calculus.diff.gradient", "GR-3 recomputation"),
    "gradient_axes_swapped": ("calculus.diff.gradient", "GR-3 recomputation"),
    "findpeaks_one_based": ("signal.measure.findpeaks", "FP-2 … FP-8 re-derivation"),
    "findpeaks_prominence_low_base": ("signal.measure.findpeaks", "prominences"),
    "conv_numpy_same": ("signal.filter.conv", "CO-4 order"),
    "conv_plain_sum": ("signal.filter.conv", "CO-4 order"),
    "xcorr_lags_reversed": ("signal.spectral.xcorr", "XC-3 order"),
    "xcorr_unbiased_as_biased": ("signal.spectral.xcorr", "XC-3 order"),
    "spectrogram_onesided_not_doubled": ("signal.spectral.spectrogram", "SG-3"),
    "spectrogram_time_left_edge": ("signal.spectral.spectrogram", "SG-4"),
    "hilbert_conjugate": ("signal.spectral.hilbert", "HB-3"),
    "hilbert_wrapped_phase": ("signal.spectral.hilbert", "HB-4"),
    "cov_population_as_sample": ("stats.describe.cov", "CC-5"),
    "cov_asymmetric": ("stats.describe.cov", "symmetric"),
    "hist_right_open_last": ("stats.describe.histcounts", "HC-4"),
    "hist_probability_wrong_denominator": ("stats.describe.histcounts", "HC-5"),
    "integral2_sign_dropped": ("calculus.quadrature.integral2", "IG-4"),
    "integral2_estimate_hidden": ("calculus.quadrature.integral2", "IG-5"),
    "integral2_inner_tol_not_tightened": ("calculus.quadrature.integral2", "IG-3"),
    "ode15s_no_rhs": ("ode.ivp.solve", "OD-2b"),
    "ode15s_shifted_output": ("ode.ivp.solve", "T4"),
    "ode23_labelled_ode45": ("ode.ivp.solve", "OD-2a"),
    "spline_coefs_lowest_first": ("interp.grid.spline", "SP-2"),
    "spline_derivative_scaled": ("interp.grid.spline", "SP-3"),
    "interp2_grid_transposed": ("interp.grid.interp2", "IT-2"),
    "interp2_off_node": ("interp.grid.interp2", "IT-3"),
    "nonfinite_hidden": ("linalg.matrix.inv", "E-11c"),
    "regress_se_population": ("stats.regression.regress", "RG-3"),
    "regress_rint_naive": ("stats.regression.regress", "RG-4"),
    "fminunc_x_perturbed": ("optim.local.fminunc", "FU-4"),
    "fminunc_threshold_absolute": ("optim.local.fminunc", "FU-3"),
    "dist_upper_complement": ("stats.distribution.eval", "DF-3"),
    "dist_inv_shifted": ("stats.distribution.eval", "DF-5"),
    "ttest_ci_about_zero": ("stats.test.ttest", "TT-4"),
    "ttest_welch_pooled_dof": ("stats.test.ttest", "TT-3"),
    "resample_shift": ("signal.rate.resample", "RS-4"),
    "resample_gain": ("signal.rate.resample", "RS-4"),
    "pca_sign": ("stats.multivariate.pca", "PC-3"),
    "pca_latent_n": ("stats.multivariate.pca", "PC-2"),
    "sqrtm_X_transposed": ("linalg.func.sqrtm", "SQ-6"),
    "sqrtm_branch_conjugate": ("linalg.func.sqrtm", "SQ-6"),
    "logm_L_scaled": ("linalg.func.logm", "LG-6"),
    "logm_branch_conjugate": ("linalg.func.logm", "LG-6"),
    "moments_kurtosis_excess": ("stats.describe.moments", "SM-8"),
    "moments_skew_always_corrected": ("stats.describe.moments", "SM-8"),
    "moments_mode_count_off": ("stats.describe.moments", "SM-9"),
    "pwelch_method_echo": ("signal.spectral.pwelch", "PW-7"),
    "pwelch_freq_shifted": ("signal.spectral.pwelch", "FT-4 grid"),
    "fft2_row_freq_shifted": ("signal.spectral.fft", "FT-7"),
    "fft2_1d_scale": ("signal.spectral.fft", "Parseval, recomputed by the runner"),
    "interp1_makima_as_pchip": ("interp.grid.interp1", "O-1"),
    "spline_makima_slopes_perturbed": ("interp.grid.spline", "makima slopes recomputed"),
    "geig_value_wrong": ("linalg.decomp.geig", "finite generalized eigenvalues"),
    "geig_vectors_swapped": ("linalg.decomp.geig", "vectors: projective residual"),
    "geig_beta_negative": ("linalg.decomp.geig", "alpha, beta"),
    "geig_pair_flipped": ("linalg.decomp.geig", "ordering"),
    "fitlm_b_wrong": ("stats.regression.fitlm", "b vs the 60-digit truth"),
    "fitlm_se_wrong": ("stats.regression.fitlm", "std_errors vs the 60-digit truth"),
    "fitlm_r2_wrong": ("stats.regression.fitlm", "r_squared vs the 60-digit truth"),
    "intlinprog_fval_wrong": ("optim.linear.intlinprog", "fval vs golden optimum"),
    "intlinprog_x_infeasible": ("optim.linear.intlinprog", "primal feasibility"),
    "intlinprog_overclaim": ("optim.linear.intlinprog", "optimal=false"),
    "deconv_q_wrong": ("fit.poly.deconv", "q vs golden truth"),
    "deconv_r_wrong": ("fit.poly.deconv", "r vs golden truth"),
    "residue_r_wrong": ("fit.poly.residue", "r vs golden truth"),
    "residue_p_wrong": ("fit.poly.residue", "p vs golden truth"),
    "residue_k_wrong": ("fit.poly.residue", "k vs golden truth"),
    "residue_overclaim": ("fit.poly.residue", "grouped near-repeated case"),
    "residue_small_r_wrong": ("fit.poly.residue", "r vs golden truth (componentwise)"),
    "balreal_g_wrong": ("control.lti.balreal", "g vs golden reference"),
    "balreal_TL_wrong": ("control.lti.balreal", "TL·TR = I"),
    "balreal_unbalanced": ("control.lti.balreal", "balanced stable Gramians"),
    "minreal_removed_wrong": ("control.lti.minreal", "removed equals the reference count"),
    "minreal_U_wrong": ("control.lti.minreal", "U orthogonal"),
    "minreal_system_wrong": ("control.lti.minreal", "response of the returned system"),
    "d2c_A_wrong": ("control.lti.d2c", "transfer-function values"),
    "d2c_method_wrong": ("control.lti.d2c", "method matches the request"),
    "d2c_tf_num_wrong": ("control.lti.d2c", "response vs the continuous reference"),
    "rlocus_gains_wrong": ("control.analysis.rlocus", "gains: m values equal"),
    "rlocus_roots_wrong": ("control.analysis.rlocus", "roots per gain"),
    "decimate_y_wrong": ("signal.rate.decimate", "y vs scipy reference"),
    "decimate_r_wrong": ("signal.rate.decimate", "r echo"),
    "decimate_filter_order_wrong": ("signal.rate.decimate", "filter descriptor"),
    "ellip_z_wrong": ("signal.design.ellip", "z, p, k vs the exact construction"),
    "ellip_k_wrong": ("signal.design.ellip", "z, p, k vs the exact construction"),
    "ellip_stopband_wrong": ("signal.design.ellip", "derived stopband_edge"),
    "ellip_transition_wrong": ("signal.design.ellip", "transition_ratio"),
    "nichols_mag_wrong": ("control.lti.nichols", "magnitude_db = 20"),
    "nichols_phase_wrong": ("control.lti.nichols", "phase_deg follows"),
    "nichols_h_wrong": ("control.lti.nichols", "h = G(jω) c128"),
    "nichols_critical_wrong": ("control.lti.nichols", "critical_point"),
}

# mutant -> substring that must appear among the names of the failed checks
EXPECT = {
    "transposed_A": "X",
    "bad_request_fingerprint": "fingerprint.request",
    "ignores_method_policy": "hard constraint not honoured",
    "undeclared_warning": "declared in the manifest",
    "wrong_error_code": "expected error",
    "overclaims": "claim equals",
    "nondeterministic": "repeat run",
    "wrong_default": "gives the same result",
}


def run(command, env=None, operators="control.math.lyap"):
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as t:
        rp = t.name
    p = subprocess.run([sys.executable, "-I", RUNNER, "run", "--impl", command, "--operators", operators, "--report", rp],
                       cwd=ROOT, capture_output=True, text=True, encoding="utf-8", env={**os.environ, **(env or {})})
    rep = json.load(open(rp, encoding="utf-8")); os.unlink(rp)
    return p.returncode, rep


def failed_text(rep):
    return " | ".join(f["check"] + " " + f["detail"] for c in rep["cases"] for f in c.get("failed_checks", [])) + " | " + " | ".join(c.get("detail", "") for c in rep["cases"] if c["result"] == "fail")


def main():
    bad = 0
    if os.environ.get("GITHUB_WORKFLOW") == "check":
        subprocess.run([sys.executable, "-I", "scripts/trace_requirements.py", "--run-report",
                        "conformance-report.json"], cwd=ROOT, check=True)
    subprocess.run([sys.executable, "-I", "conformance/tests/test_suite_identity.py"], cwd=ROOT, check=True)
    subprocess.run([sys.executable, "-I", "conformance/tests/test_traceability.py"], cwd=ROOT, check=True)
    subprocess.run([sys.executable, "-I", "conformance/tests/test_contracts.py"], cwd=ROOT, check=True)
    baseline = {"control.lti.step", "control.math.lyap", "optim.scalar.fminbnd", "signal.spectral.fft"}
    rc, rep = run(f"{sys.executable} -I {SERVER}", operators=",".join(sorted(baseline)))
    ok = rc == 0 and {c["operator"] for c in rep["cases"] if c["result"] == "pass"} == baseline
    print(("ok   " if ok else "FAIL ") + "unmodified implementation passes"); bad += not ok
    for name, needle in EXPECT.items():
        rc, rep = run(f"{sys.executable} -I {MUTANT}", {"AEOI_MUTANT": name})
        nfail = sum(1 for c in rep["cases"] if c["result"] == "fail")
        ok = rc == 1 and nfail > 0 and needle in failed_text(rep)
        print(("ok   " if ok else "FAIL ") + f"mutant {name:26s} -> exit {rc}, {nfail} failing case(s), reason contains {needle!r}")
        bad += not ok
    if not os.path.exists(REF):
        print(f"skip proxy mutants: {REF} not built (cargo build --release -p aeoi-mcp)")
    else:
        subprocess.run([sys.executable, "-I", "conformance/tests/test_composition.py"], cwd=ROOT, check=True)
        for name, (op, needle) in PROXY_EXPECT.items():
            rc, rep = run(f"{sys.executable} -I {PROXY}", {"AEOI_MUTANT": name}, operators=op)
            nfail = sum(1 for c in rep["cases"] if c["result"] == "fail")
            if needle is None:
                ok = rc == 0 and nfail == 0
                what = "equivalent answer passes"
            else:
                ok = rc == 1 and nfail > 0 and needle in failed_text(rep)
                what = f"reason contains {needle!r}"
            print(("ok   " if ok else "FAIL ") + f"proxy {name:23s} -> exit {rc}, {nfail} failing case(s), {what}")
            bad += not ok
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
