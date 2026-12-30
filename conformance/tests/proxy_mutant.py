"""MCP stdio proxy that rewrites one operator's results, chosen by $AEOI_MUTANT (see MUTANTS below).
Wraps the reference implementation ($AEOI_IMPL, default rust/target/release/aeoi-mcp).

Two kinds of mutant, both used by test_runner_catches_mutants.py:
  * "wrong" mutants: a small numeric error above the suite tolerance; the runner must fail them;
  * "equivalent" mutants: a different but equally correct answer (another pole order, another state-space
    realization, a tf with num and den scaled by the same factor); the runner must pass them, otherwise the
    rules would reject a legitimate second implementation.
output_hash and the result fingerprint are recomputed, so only the numbers differ from a real answer."""
import json, math
import os
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(HERE, ".."))
import aeoi_hash as H  # noqa: E402
import numpy as np  # noqa: E402


def _data(o):
    return o["value"]["data"] if "value" in o else o["data"]


def _ss_similarity(sysd):
    """A' = T⁻¹AT, B' = T⁻¹B, C' = CT with a fixed, well-conditioned T (same transfer function)."""
    A = np.array(sysd["A"]["data"], dtype=float).reshape(sysd["A"]["shape"])
    B = np.array(sysd["B"]["data"], dtype=float).reshape(sysd["B"]["shape"])
    C = np.array(sysd["C"]["data"], dtype=float).reshape(sysd["C"]["shape"])
    n = A.shape[0]
    T = np.eye(n) + 0.3 * np.triu(np.ones((n, n)), 1) + np.diag(np.linspace(0.5, 1.5, n)) - np.eye(n)
    Ti = np.linalg.inv(T)
    for k, M in (("A", Ti @ A @ T), ("B", Ti @ B), ("C", C @ T)):
        sysd[k]["data"] = [float(x) for x in M.ravel()]


def _reverse_c128(o):
    d = o["data"]
    d.reverse()


def _bump(lst, i, rel):
    lst[i] = lst[i] * (1 + rel) if lst[i] != 0 else rel


def m_pz_pole_wrong(r):                     # one pole moved by 1e-6 relative
    _bump(r["poles"]["data"][0], 0, 1e-6)


def m_pz_reordered(r):                      # same sets, other order; per-pole attributes follow their pole
    _reverse_c128(r["poles"]); _reverse_c128(r["zeros"])
    _data(r["natural_frequency"]).reverse(); r["damping_ratio"]["data"].reverse()


def m_bode_mag_wrong(r):                    # 1e-6 dB on one point
    _data(r["magnitude"])[0] += 1e-6


def m_bode_phase_360(r):                    # every phase + 360 deg: equal modulo 360, wrong branch (10.x)
    d = _data(r["phase"])
    d[:] = [x + 360.0 for x in d]


def m_step_y_wrong(r):                      # y scaled by 1 + 1e-8
    d = _data(r["y"])
    d[:] = [x * (1 + 1e-8) for x in d]


def m_lqr_S_wrong(r):                       # symmetric relative error 1e-7 in S
    d = r["S"]["data"]
    d[:] = [x * (1 + 1e-7) for x in d]


def m_lqr_poles_reordered(r):
    _reverse_c128(r["closed_loop_poles"])


def m_c2d_A_wrong(r):                       # 1e-6 relative on A[0,0] (ss) or on num[0] (tf)
    s = r["system"]
    if s["kind"] == "ss":
        _bump(s["A"]["data"], 0, 1e-6)
    else:
        _bump(s["num"], 0, 1e-6)


def m_c2d_equivalent(r):                    # similarity transform (ss) or num, den × 3 (tf)
    s = r["system"]
    if s["kind"] == "ss":
        _ss_similarity(s)
    else:
        # A replayed tf_out remedy may return a MIMO coefficient array.
        def scale(x):
            return [scale(v) for v in x] if isinstance(x, list) else 3.0 * x
        s["num"], s["den"] = scale(s["num"]), scale(s["den"])


def m_lsim_y_wrong(r):                      # y scaled by 1 + 1e-8
    d = _data(r["y"])
    d[:] = [x * (1 + 1e-8) for x in d]


def m_lsim_zoh_as_foh(r):                   # claims the other interpolation (result otherwise unchanged)
    if r.get("interpolation") in ("foh", "zoh"):
        r["interpolation"] = "zoh" if r["interpolation"] == "foh" else "foh"


def m_pidtune_kp_wrong(r):                  # reported Kp off by 1e-6 (controller untouched)
    r["gains"]["Kp"] *= 1 + 1e-6


def m_pidtune_controller_wrong(r):          # controller numerator scaled by 1.001, gains untouched
    r["controller"]["num"] = [x * 1.001 for x in r["controller"]["num"]]


def m_fft_bin_wrong(r):                     # one bin off by 1e-9 relative to the largest bin
    d = r["X"]["data"]
    big = max(abs(complex(*z)) for z in d) or 1.0
    d[len(d) // 3][0] += 1e-9 * big


def m_fft_shifted_frequencies(r):           # frequencies relabelled in fftshift order (the classic mistake)
    f = r["frequency"]["value"]["data"]
    if r.get("sides") == "two" and len(f) > 2:
        f[:] = sorted(f)                    # ascending = fftshift order for the numpy fftfreq labels


def m_fft_scale_wrong(r):                   # X scaled by 1/n (another normalization than the one echoed)
    n = r["n"]
    for z in r["X"]["data"]:
        z[0] /= n; z[1] /= n


def m_ode_y_wrong(r):                       # one output value off by 100 × its own tolerance (atol + rtol·|y|)
    tol = r["tolerance"]; d = r["y"]["data"]; i = len(d) // 2
    d[i] += 100 * (tol["atol"] + tol["rtol"] * abs(d[i]))


def m_ode_states_reordered(r):              # state labels reversed, rows of y untouched (rows no longer match the names)
    if len(r["states"]) > 1:
        r["states"] = list(reversed(r["states"]))


def m_ode_overclaims(r, env):               # always claims tolerance_consistent, whatever the estimate said
    env["trust"]["checks"]["tolerance_consistent"] = True


def m_linsolve_x_wrong(r):                 # one solution component off by 1e-9 (relative)
    d = r["x"]["data"]; d[0] = d[0] * (1 + 1e-9) + 1e-9


def m_linsolve_fallback_ulp(r):            # exact fallback off by one ulp: far inside any condition-scaled tolerance
    if r["method"] == "exact_normal_equations":
        d = r["x"]["data"]; d[0] = math.nextafter(d[0], math.inf)


def m_linsolve_fallback_hidden(r):         # solved exactly, but still labelled as the QR result
    r["method"] = r["method"].replace("exact_normal_equations", "householder_qr")


def m_linsolve_overclaims(r, env):          # always claims a backward-stable solution
    env["trust"]["checks"]["backward_stable"] = True


def m_inv_transposed(r):                   # returns Xᵀ (a row/column-major mix-up); exact only for symmetric A
    n = r["X"]["shape"][0]; d = r["X"]["data"]
    r["X"]["data"] = [d[j * n + i] for i in range(n) for j in range(n)]


def m_inv_overclaims(r, env):               # always claims the result has correct digits
    env["trust"]["checks"]["forward_error_below_one"] = True


def m_det_sign_flipped(r):                  # sign of det reversed (det negated, |det| unchanged)
    if isinstance(r["det"], (int, float)):
        r["det"] = -r["det"]
    r["sign"] = -r["sign"]


def m_det_never_zero(r):                    # never admits that det is indistinguishable from 0
    r["zero_within_error"] = False


def m_det_log_wrong(r):                     # log|det| off by 1e-9 (absolute)
    if isinstance(r["log_abs_det"], float):
        r["log_abs_det"] += 1e-9


def m_rank_off_by_one(r):                  # reports one more than the numerical rank
    r["rank"] = r["rank"] + 1


def m_rank_overclaims(r, env):              # never admits an ambiguous rank
    env["trust"]["checks"]["rank_well_separated"] = True


def m_basis_null_scaled(r):                 # null-space basis no longer orthonormal (columns scaled by 1 + 1e-6)
    r["null"]["data"] = [v * (1 + 1e-6) for v in r["null"]["data"]]


def m_pinv_scaled(r):                       # pseudoinverse off by a factor 1 + 1e-9
    r["X"]["data"] = [v * (1 + 1e-9) for v in r["X"]["data"]]


def m_norm_rel_1e12(r):                     # norm off by 1e-12 (relative): beyond a compensated sum's accuracy
    r["norm"] = r["norm"] * (1 + 1e-12)


def m_cond_reciprocal(r):                   # returns rcond in the cond field
    if isinstance(r["cond"], float) and r["cond"] != 0:
        r["cond"], r["rcond"] = 1.0 / r["cond"], r["cond"]


def m_lu_perm_swapped(r):                  # first two entries of perm exchanged (factors unchanged)
    if len(r["perm"]) > 1:
        r["perm"][0], r["perm"][1] = r["perm"][1], r["perm"][0]


def m_qr_sign_not_normalised(r):            # Q column 0 and R row 0 negated: still A = QR, but R_00 < 0
    n = r["R"]["shape"][1]; qc = r["Q"]["shape"][1]
    r["R"]["data"][:n] = [-v for v in r["R"]["data"][:n]]
    r["Q"]["data"] = [-v if i % qc == 0 else v for i, v in enumerate(r["Q"]["data"])]


def m_chol_wrong_triangle(r):               # returns the transpose of what was asked for
    n = r["R"]["shape"][0]; d = r["R"]["data"]
    r["R"]["data"] = [d[j * n + i] for i in range(n) for j in range(n)]


def m_quadprog_lambda_sign(r):             # inequality multipliers with scipy's sign (negated)
    r["lambda"]["ineqlin"] = [-v for v in r["lambda"]["ineqlin"]]


def m_quadprog_x_wrong(r):                  # first component off by 1e-8 (relative)
    r["x"][0] = r["x"][0] * (1 + 1e-8) + 1e-8


def m_fminbnd_no_warning(r, env):           # drops the better-point warning and claims the grid probe passed
    env["warnings"] = [w for w in env["warnings"] if w.get("code") != "W.ACCURACY.BETTER_POINT_FOUND"]
    env["trust"]["checks"]["grid_probe"] = True


def m_filtfilt_y_delayed(r):               # one-sample delay (a phase error filtfilt exists to remove)
    d = r["y"]["data"]; r["y"]["data"] = [d[0]] + d[:-1]


def m_filtfilt_padding_mislabelled(r):     # claims even padding and scipy's default length
    r["padding"] = "even"; r["pad_length"] = r["pad_length"] + 3


def m_freqz_conjugate(r):                  # e^{+jω} convention: h conjugated, phase negated (self-consistent, wrong sign)
    r["h"]["data"] = [[re, -im] for re, im in r["h"]["data"]]
    r["phase"]["data"] = [-v if isinstance(v, float) else v for v in r["phase"]["data"]]


def m_freqz_phase_wrapped(r):              # phase wrapped to (−π, π] instead of unwrapped
    import math
    r["phase"]["data"] = [math.atan2(math.sin(v), math.cos(v)) if isinstance(v, float) else v for v in r["phase"]["data"]]


def m_cheby1_even_gain_uncorrected(r):     # even order without the 1/√(1 + ε²) gain correction: passband peak above 0 dB
    if r["order"] % 2 == 0:
        import math
        f = math.sqrt(10 ** (r["passband_ripple_db"] / 10))
        r["k"] = r["k"] * f
        if r.get("sos"):
            r["sos"]["data"][:3] = [v * f for v in r["sos"]["data"][:3]]
        r["b"] = [v * f for v in r["b"]]


def m_cheby2_edge_mislabelled(r):          # claims the cutoff is the passband edge
    r["edge_meaning"] = "passband_edge"


def m_interp1_one_ulp(r):                   # every value one ulp up: inside the tolerance, but node hits are no longer exact
    import math
    r["yq"]["data"] = [math.nextafter(v, math.inf) if isinstance(v, float) else v for v in r["yq"]["data"]]


def m_interp1_count_wrong(r):               # out_of_range_count off by one
    r["out_of_range_count"] = r["out_of_range_count"] + 1



def m_polyfit_coef_wrong(r):                # leading coefficient off by 1e-6 (relative)
    d = r["p"]["data"]; d[0] = d[0] * (1 + 1e-6) + 1e-12


def m_polyfit_mu_wrong(r):                  # centering mean shifted by 1e-9 of its size (p untouched)
    if r.get("mu"):
        r["mu"][0] = r["mu"][0] * (1 + 1e-9) + 1e-12


def m_polyval_value_wrong(r):               # every value off by 1e-12 (relative)
    r["y"]["data"] = [v * (1 + 1e-12) + 1e-300 if isinstance(v, float) else v for v in r["y"]["data"]]


def m_polyval_bound_zeroed(r):              # claims an error bound of 0 everywhere
    r["error_bound"]["data"] = [0.0 for _ in r["error_bound"]["data"]]


def m_roots_value_wrong(r):                 # first root off by 1e-9 (relative)
    d = r["roots"]["data"]
    if d:
        d[0][0] = d[0][0] * (1 + 1e-9) + 1e-12


def m_roots_radius_understated(r):          # error radii a million times too small
    r["error_radius"]["data"] = [v / 1e6 if isinstance(v, float) else v for v in r["error_radius"]["data"]]


def m_roots_unsorted(r):                    # roots in reverse order (radii and multiplicities follow)
    for k in ("roots", "error_radius"):
        r[k]["data"] = r[k]["data"][::-1]
    r["multiplicity"] = r["multiplicity"][::-1]


def m_convert_gain_wrong(r):               # returned system off by a factor 1 + 1e-6 (one coefficient set scaled)
    g = r["system"]
    if g["kind"] == "zpk":
        g["k"] = g["k"] * (1 + 1e-6)
    elif g["kind"] == "ss":
        g["C"]["data"] = [v * (1 + 1e-6) if isinstance(v, float) else v for v in g["C"]["data"]]
    else:
        g["num"] = [[[c * (1 + 1e-6) for c in e] for e in row] for row in g["num"]] if isinstance(g["num"][0], list) else [c * (1 + 1e-6) for c in g["num"]]


def m_convert_realization_mislabeled(r):    # correct system, wrong realization label
    r["realization"] = "identity" if r.get("realization") != "identity" else "controllable_canonical"


def m_eig_vectors_swapped(r):               # eigenvector columns 0 and 1 exchanged (labels no longer match)
    v = r.get("vectors")
    if v and v["shape"][0] > 1:
        n = v["shape"][0]; d = v["data"]
        for i in range(n):
            d[i * n], d[i * n + 1] = d[i * n + 1], d[i * n]


def m_eig_pair_order(r):                    # conjugate pairs listed with Im < 0 first (values only)
    d = r["values"]["data"]
    for k in range(len(d) - 1):
        if isinstance(d[k], list) and isinstance(d[k][1], float) and d[k][1] > 0 and d[k + 1][1] == -d[k][1]:
            d[k], d[k + 1] = d[k + 1], d[k]


def m_eig_value_wrong(r):                   # one eigenvalue off by 1e-8 (relative to its size)
    d = r["values"]["data"]
    if isinstance(d[0], list):
        d[0][0] = d[0][0] * (1 + 1e-8) + 1e-8
    else:
        d[0] = d[0] * (1 + 1e-8) + 1e-8


def m_svd_u_sign_only(r):                   # u_0 negated without v_0: factors no longer reproduce A
    u = r.get("U")
    if u:
        c = u["shape"][1]
        for i in range(u["shape"][0]):
            u["data"][i * c] = -u["data"][i * c]


def m_svd_both_signs(r):                    # u_0 and v_0 both negated: an equivalent SVD that breaks the sign rule
    for key in ("U", "V"):
        f = r.get(key)
        if f:
            c = f["shape"][1]
            for i in range(f["shape"][0]):
                f["data"][i * c] = -f["data"][i * c]



def m_butter_pole_wrong(r):                 # first pole moved by 1e-9
    r["p"][0][0] = r["p"][0][0] + 1e-9


def m_butter_warning_dropped(r, env):       # the b/a warning removed (b/a still useless)
    env["warnings"] = [w for w in env.get("warnings", []) if w.get("code") != "W.NUMERICAL.ILL_CONDITIONED"]


def m_filter_y_wrong(r):                    # one output sample off by 1e-9 of the signal scale
    d = r["y"]["data"]; i = len(d) // 2
    d[i] = d[i] + 1e-9 * max(abs(v) for v in d if isinstance(v, float))


def m_filter_state_dropped(r):              # final state reported as zero
    r["zf"]["data"] = [0.0 for _ in r["zf"]["data"]]



def m_fzero_x_wrong(r):                     # root moved by 1e-12 (relative)
    r["x"] = r["x"] * (1 + 1e-12) + 1e-300 if isinstance(r["x"], float) else r["x"]


def m_fzero_warning_dropped(r, env):        # the searched-bracket warning removed
    env["warnings"] = [w for w in env.get("warnings", []) if w.get("code") != "W.DOMAIN.BRACKET_SEARCHED"]


def m_fsolve_x_wrong(r):                    # first unknown off by 1e-10 (relative)
    r["x"][0] = r["x"][0] * (1 + 1e-10) + 1e-12


def m_fsolve_residual_zeroed(r):            # residual reported as exactly zero
    r["residual"] = [0.0 for _ in r["residual"]]



def m_linprog_lambda_sign(r):               # inequality multipliers negated (MATLAB vs scipy sign convention mix-up)
    r["lambda"]["ineqlin"] = [-v for v in r["lambda"]["ineqlin"]]


def m_fmincon_x_wrong(r):                   # optimum moved by 1e-4 (relative)
    r["x"] = [v * (1 + 1e-4) + 1e-6 for v in r["x"]]


def m_fmincon_lambda_dropped(r):            # all multipliers reported as zero
    for k in r["lambda"]:
        r["lambda"][k] = [0.0 for _ in r["lambda"][k]]


def m_fminsearch_x_shifted(r):              # optimum shifted by 100·tol_x
    r["x"][0] = r["x"][0] + 1e-2



def m_integral_value_wrong(r):              # value off by 1e-8 (relative)
    r["value"] = r["value"] * (1 + 1e-8) if isinstance(r["value"], float) else r["value"]


def m_integral_error_understated(r):        # error estimate reported a million times too small
    r["value"] = r["value"] * (1 + 1e-12) if isinstance(r["value"], float) else r["value"]
    r["error_estimate"] = r["error_estimate"] / 1e6 if isinstance(r["error_estimate"], float) else r["error_estimate"]


def m_trapz_value_ulps(r):                  # value 8 ulps off (a naive sum would do this on large inputs)
    import math
    v = r["value"]
    if isinstance(v, float):
        for _ in range(8):
            v = math.nextafter(v, math.inf)
        r["value"] = v


def m_care_X_wrong(r):                      # symmetric relative error 1e-7 in X
    d = r["X"]["data"]
    d[:] = [x * (1 + 1e-7) for x in d]


def m_dare_poles_reordered(r):              # same closed-loop spectrum, other order: equivalent answer
    _reverse_c128(r["L"])


def m_dare_weight_psd_flipped(r):           # echoes the wrong definiteness of the joint weight
    r["weight_psd"] = not r["weight_psd"]


def m_kalman_filter_gain_as_L(r):           # discrete: innovation (filter) gain M returned as the predictor gain L
    if r.get("M") is not None:
        r["L"] = json.loads(json.dumps(r["M"]))


def m_lyap_residual_small_dropped(r, env):  # v0.4.34 E-11b: the residual post-condition not reported
    env["trust"]["checks"].pop("residual_small", None)


def m_kalman_residual_overclaim(r, env):    # P off by 1e-5 relative while still claiming residual_small = true
    d = r["P"]["data"]
    d[:] = [x * (1 + 1e-5) for x in d]
    env["trust"]["checks"]["residual_small"] = True


def m_dlqr_S_wrong(r):                      # v0.4.34: dlqr now has a numeric rule; symmetric relative error 1e-7 in S
    d = r["S"]["data"]
    d[:] = [x * (1 + 1e-7) for x in d]


def m_nyquist_conjugate(r):                 # e^{+jω} / G(−jω) convention: the mirrored half of the curve
    r["imag"]["value"]["data"] = [-v if isinstance(v, float) else v for v in r["imag"]["value"]["data"]]


def m_nyquist_ccw_convention(r):            # counter-clockwise encirclements reported (N = P − Z): sign of N reversed
    if isinstance(r.get("encirclements"), int):
        r["encirclements"] = -r["encirclements"]


def m_nyquist_boundary_poles_in_P(r):       # integrators / jω poles counted as unstable (contour indented to the left), self-consistent N
    b = r.get("boundary_poles")
    if isinstance(b, int) and b and isinstance(r.get("encirclements"), int):
        r["open_loop_unstable_poles"] += b
        r["encirclements"] -= b


def m_tf_num(r):
    r["system"]["num"][0] += 1.


def m_tf_den(r):
    r["system"]["den"][-1] *= 1.001


def m_dcgain_inf_sign(r):                   # sign of an infinite DC gain reversed; finite entries off by 1e-9 (relative)
    flip = {"Inf": "-Inf", "-Inf": "Inf"}
    r["dcgain"]["value"]["data"] = [flip.get(v, v) if isinstance(v, str) else v * (1 + 1e-9) + 1e-12 for v in r["dcgain"]["value"]["data"]]



# name -> (operator, transform)

def m_expm_E_scaled(r):                     # E scaled by 1 + 1e-8
    d = r["E"]["data"]
    d[:] = [x * (1 + 1e-8) for x in d]


def m_expm_E_transposed(r):                 # returns Eᵀ (row/column-major mix-up)
    n = r["E"]["shape"][0]; d = r["E"]["data"]
    r["E"]["data"] = [d[j * n + i] for i in range(n) for j in range(n)]


def m_schur_T_below_subdiag(r):             # breaks quasi-triangular / dlanv2 form
    T = r["T"]; n = T["shape"][0]; d = T["data"]
    if T.get("dtype") == "c128":
        # complex: put a nonzero below the diagonal
        if n >= 2:
            d[1 * n + 0] = [1e-3, 0.0] if d[1 * n + 0] == [0, 0] or d[1 * n + 0] == [0.0, 0.0] else [d[1 * n + 0][0] + 1e-3, d[1 * n + 0][1]]
    else:
        if n >= 3:
            d[2 * n + 0] = (d[2 * n + 0] or 0.0) + 1e-3
        elif n == 2:
            # flip the sign of β (T[0,1]) to leave dlanv2 form, or fill a zero subdiag
            d[0 * n + 1] = -d[0 * n + 1] if d[0 * n + 1] != 0 else 1e-3


def m_schur_values_wrong(r):                # one reported eigenvalue moved
    v = r["values"]["data"][0]
    v[0] = v[0] + 1e-6


def m_schur_similar_signflip(r):            # U ← −U, T unchanged: still a Schur form (invariants only)
    U = r["U"]; d = U["data"]
    if U.get("dtype") == "c128":
        for z in d:
            z[0] = -z[0]; z[1] = -z[1]
    else:
        U["data"] = [-x for x in d]


def m_lstsq_X_scaled(r):                    # X scaled by 1 + 1e-8
    d = r["X"]["data"]
    d[:] = [x * (1 + 1e-8) for x in d]


def m_lstsq_rank_off_by_one(r):             # reports one more than the numerical rank
    r["rank"] = r["rank"] + 1




def m_moments_mean_scaled(r):              # mean scaled by 1 + 1e-8 (well above 8 ulps on O(1) values)
    v = r["mean"]
    if isinstance(v, (int, float)):
        r["mean"] = v * (1 + 1e-8)
    elif isinstance(v, dict) and "data" in v:
        v["data"] = [x * (1 + 1e-8) if isinstance(x, (int, float)) else x for x in v["data"]]


def m_moments_var_zero(r):                 # reports var = 0 (breaks the exact second-moment check)
    v = r["var"]
    if isinstance(v, (int, float)):
        r["var"] = 0.0
    elif isinstance(v, dict) and "data" in v:
        v["data"] = [0.0 for _ in v["data"]]


def m_quantile_median_shifted(r):          # median moved by 1e-6
    v = r["median"]
    if isinstance(v, (int, float)):
        r["median"] = v + 1e-6
    elif isinstance(v, dict) and "data" in v:
        v["data"] = [(x + 1e-6) if isinstance(x, (int, float)) else x for x in v["data"]]


def m_quantile_type7(r):                   # overwrite p-quantiles with a 1e-3 shift (wrong definition)
    q = r.get("quantiles")
    if isinstance(q, (int, float)):
        r["quantiles"] = q + 1e-3
    elif isinstance(q, dict) and "data" in q:
        q["data"] = [(x + 1e-3) if isinstance(x, (int, float)) else x for x in q["data"]]


def m_lsqnonlin_x_shifted(r):
    r["x"][0] = r["x"][0] * (1 + 1e-6) + 1e-6


def m_lsqnonlin_residual_zeroed(r):
    r["residual"] = [0.0 for _ in r["residual"]]


def m_lsqcurvefit_x_shifted(r):
    r["x"][0] = r["x"][0] * (1 + 1e-6) + 1e-6


def m_lsqcurvefit_yfit_wrong(r):
    r["yfit"] = [v * (1 + 1e-4) if isinstance(v, (int, float)) else v for v in r["yfit"]]


def m_lsqnonlin_active_wrong(r):           # drop one reported active bound
    ab = r.get("active_bounds") or {}
    for k in ("lower", "upper", "fixed"):
        if ab.get(k):
            ab[k] = ab[k][:-1]
            return


def m_lsqnonlin_bounds_wrong(r):           # mis-echo bounds_used
    bu = r.get("bounds_used") or {}
    if isinstance(bu.get("lb"), list) and bu["lb"]:
        bu["lb"][0] = 123.0


def m_lsqcurvefit_active_wrong(r):         # drop one reported active bound
    m_lsqnonlin_active_wrong(r)


def m_lsqcurvefit_bounds_wrong(r):         # mis-echo bounds_used
    m_lsqnonlin_bounds_wrong(r)


def m_lsqnonlin_lambda_wrong(r):           # perturb reported bound multipliers
    lam = r.get("lambda") or {}
    if isinstance(lam.get("lower"), list) and lam["lower"]:
        lam["lower"][0] = lam["lower"][0] + 1.0


def m_lsqnonlin_x0_effective_wrong(r):     # mis-echo the effective initial point
    if isinstance(r.get("x0_effective"), list) and r["x0_effective"]:
        r["x0_effective"][0] = r["x0_effective"][0] + 1.0


def m_lsqcurvefit_lambda_wrong(r):         # perturb reported bound multipliers
    m_lsqnonlin_lambda_wrong(r)


def m_lsqcurvefit_p0_effective_wrong(r):   # mis-echo the effective initial point
    if isinstance(r.get("p0_effective"), list) and r["p0_effective"]:
        r["p0_effective"][0] = r["p0_effective"][0] + 1.0


def m_griddata_values(r):
    r["vq"] = [x + 1 if x is not None else 0 for x in r["vq"]]


def m_griddata_count(r):
    r["outside_count"] += 1


def m_pde_conflated(r, env):
    for section in (env["trust"], env["receipt"]["evidence"]):
        section["uncertainty"]["discretization"]["unit"] = "s"


def m_profile_sides(r, env):
    for section in (env["trust"], env["receipt"]["evidence"]):
        section["uncertainty"]["statistical"]["sidedness"] = "two_sided"


def m_sample_overclaims(r, env):
    env["receipt"]["evidence"]["claim"] = "verified"


def m_bvp_condition(r):
    if r["jacobian_rcond"] < 1e-6:
        r["jacobian_rcond"] = 0.5


def m_pde_space(r, env):
    # Claim perfect spatial convergence, keeping the returned fields consistent.
    r["space_error_estimate"] = 0.
    env["trust"]["error_estimate"]["space_abs"] = 0.
    env["trust"]["residual"].update(space_difference=0., space_scaled=0.)


def m_pde_guard(r, env):
    if not env["trust"]["checks"]["space_consistent"]:
        env["receipt"]["evidence"].pop("unreliable", None)


def m_bvp_y(r):
    r["y"][0][0] += 0.125


def m_bvp_derivative(r):
    r["yp"][-1][0] += 0.125


def m_pde_value(r):
    r["u"]["data"][-2] += 0.05


def m_pde_mesh(r):
    r["x"][1] += 0.01


def m_bmd_selected_wrong(r):               # report a different selected model
    cur = r.get("selected_model")
    r["selected_model"] = "Lin" if cur != "Lin" else "Power"


def m_bmd_bmd_wrong(r):                    # perturb the BMD
    r["bmd"] = r["bmd"] * 1.01 if isinstance(r.get("bmd"), (int, float)) else r.get("bmd")


def m_bmd_bmdl_wrong(r):                   # perturb the lower profile likelihood bound
    if isinstance(r.get("bmdl"), (int, float)):
        r["bmdl"] = r["bmdl"] * 0.9


def m_bmd_lof_wrong(r):                    # mis-report every LOF p-value
    for m in r.get("models", []):
        if isinstance(m.get("lof_pvalue"), (int, float)):
            m["lof_pvalue"] = 0.5


def m_bmd_aic_wrong(r):                    # perturb one model's AIC
    for m in r.get("models", []):
        if m.get("status") == "fitted" and isinstance(m.get("aic"), (int, float)):
            m["aic"] = m["aic"] + 1.0
            break


_LAST_ARGS = None


def m_bmd_bmdl_fixed_target(r):            # v0.5.3 regression: pin BMR target at the MLE value
    """Recompute BMDL/BMDU using the buggy v0.5.3 fixed-target profile likelihood."""
    req = _LAST_ARGS
    if not isinstance(req, dict):
        return
    bmr = r.get("bmr") or {}
    if bmr.get("type") not in ("relative", "absolute", "std_dev", "model_mean"):
        return
    sel = r.get("selected_model")
    row = next((m for m in r.get("models", []) if m.get("name") == sel), None)
    bmd_val = r.get("bmd")
    if row is None or not isinstance(bmd_val, (int, float)):
        return
    import math
    import numpy as np
    from scipy.optimize import brentq, least_squares
    from scipy.stats import norm
    pnames = {
        "Lin": ["g", "beta"], "Poly2": ["g", "beta1", "beta2"], "Power": ["g", "v", "n"],
        "Hill": ["g", "v", "k", "n"], "Exp2": ["a", "b"], "Exp3": ["a", "b", "d"],
        "Exp4": ["a", "b", "c"], "Exp5": ["a", "b", "c", "d"],
    }
    params = [float(row["parameters"][k]) for k in pnames[sel]]
    dose = [float(v) for v in req["dose"]]
    if "response" in req:
        rr = [[float(v) for v in g] for g in req["response"]]
        n = [float(len(g)) for g in rr]
        mean = [float(np.mean(g)) for g in rr]
        sd = [float(np.std(g, ddof=1)) if len(g) > 1 else 0.0 for g in rr]
    else:
        n = [float(v) for v in req["n"]]
        mean = [float(v) for v in req["mean"]]
        sd = [float(v) for v in req["sd"]]
    sign = 1.0 if r.get("direction") == "increasing" else -1.0
    target = float(bmr["target"])
    within = sum((n[i] - 1.0) * sd[i] ** 2 for i in range(len(dose)))
    N = float(sum(n))
    conf = float(req.get("confidence_level", 0.95))
    z = float(norm.ppf(conf))
    ll_max = float(row["log_likelihood"])
    thr = ll_max - 0.5 * z * z
    big = 1e12
    s_lo, s_hi = (0.0, big) if sign > 0 else (-big, 0.0)
    b_lo, b_hi = (1e-9, 100.0) if sign > 0 else (-100.0, -1e-9)
    c_lo, c_hi = (1.0 + 1e-9, 1e6) if sign > 0 else (1e-9, 1.0 - 1e-9)
    lb, ub = {
        "Lin": ([-big, s_lo], [big, s_hi]),
        "Poly2": ([-big, s_lo, s_lo], [big, s_hi, s_hi]),
        "Power": ([-big, s_lo, 1.0], [big, s_hi, 18.0]),
        "Hill": ([-big, s_lo, 1e-6, 1.0], [big, s_hi, 5.0, 18.0]),
        "Exp2": ([1e-12, b_lo], [big, b_hi]),
        "Exp3": ([1e-12, b_lo, 1.0], [big, b_hi, 18.0]),
        "Exp4": ([1e-12, 1e-9, c_lo], [big, 100.0, c_hi]),
        "Exp5": ([1e-12, 1e-9, c_lo, 1.0], [big, 100.0, c_hi, 18.0]),
    }[sel]

    def meval(p, d):
        if sel == "Lin": return p[0] + p[1] * d
        if sel == "Poly2": return p[0] + p[1] * d + p[2] * d * d
        if sel == "Power": return p[0] + p[1] * (d ** p[2])
        if sel == "Hill":
            dn = d ** p[3]
            return p[0] + p[1] * (dn / (p[2] ** p[3] + dn) if d > 0 else 0.0)
        if sel == "Exp2": return p[0] * math.exp(p[1] * d)
        if sel == "Exp3": return p[0] * math.exp(sign * ((abs(p[1]) * d) ** p[2]))
        if sel == "Exp4": return p[0] * (p[2] - (p[2] - 1.0) * math.exp(-p[1] * d))
        return p[0] * (p[2] - (p[2] - 1.0) * math.exp(-((p[1] * d) ** p[3])))

    def recon(b, free):
        p = [0.0] + list(free)
        if sel == "Lin": lv = target - p[1] * b
        elif sel == "Poly2": lv = target - p[1] * b - p[2] * b * b
        elif sel == "Power": lv = target - p[1] * (b ** p[2])
        elif sel == "Hill":
            dn = b ** p[3]
            lv = target - p[1] * (dn / (p[2] ** p[3] + dn) if b > 0 else 0.0)
        elif sel == "Exp2": lv = target / math.exp(p[1] * b)
        elif sel == "Exp3": lv = target / math.exp(sign * ((abs(p[1]) * b) ** p[2]))
        elif sel == "Exp4": lv = target / (p[2] - (p[2] - 1.0) * math.exp(-p[1] * b))
        else: lv = target / (p[2] - (p[2] - 1.0) * math.exp(-((p[1] * b) ** p[3])))
        if not math.isfinite(lv) or lv < lb[0] or lv > ub[0]:
            return None
        p[0] = lv
        return p

    def h(b):
        x0 = [min(max(params[k], lb[k]), ub[k]) for k in range(1, len(params))]
        def resid(free):
            full = recon(b, free)
            if full is None:
                return np.full(len(dose), 1e6)
            return np.sqrt(n) * (np.array([meval(full, d) for d in dose]) - np.array(mean))
        try:
            res = least_squares(resid, x0, bounds=(lb[1:], ub[1:]), method="trf", x_scale="jac", xtol=1e-12, ftol=1e-12, gtol=1e-12)
        except Exception:
            return -1e100
        sse = float(np.sum(res.fun ** 2))
        sig = (within + sse) / N
        return -0.5 * N * (math.log(2 * math.pi) + math.log(sig) + 1.0) - thr

    h0 = h(0.0)
    if h0 >= 0.0:
        bmdl_bad = 0.0
    else:
        try:
            bmdl_bad = float(brentq(h, 0.0, float(bmd_val), xtol=1e-10 * max(1.0, bmd_val)))
        except Exception:
            return
    r["bmdl"] = bmdl_bad
    row["bmdl"] = bmdl_bad
    if isinstance(r.get("profile"), dict):
        r["profile"]["bmdl_at_zero"] = (bmdl_bad == 0.0)
    hi = max(float(bmd_val) * 2.0, float(bmd_val) + 1.0)
    while h(hi) > 0.0 and hi < 1e12 * max(dose):
        hi *= 2.0
    if h(hi) <= 0.0:
        try:
            bmdu_bad = float(brentq(h, float(bmd_val), hi, xtol=1e-10 * max(1.0, hi)))
            r["bmdu"] = bmdu_bad
            row["bmdu"] = bmdu_bad
        except Exception:
            pass


def m_lsqlin_x_scaled(r):
    r["x"][0] = r["x"][0] * (1 + 1e-6) + 1e-6


def m_lsqlin_resnorm_wrong(r):
    r["resnorm"] = (r["resnorm"] * 1.5 + 0.1) if isinstance(r["resnorm"], (int, float)) else r["resnorm"]


def m_fir1_b_scaled(r):
    r["b"][0] = r["b"][0] * (1 + 1e-6) + 1e-6


def m_fir1_order_wrong(r):
    r["order"] = int(r["order"]) + 1


def m_pwelch_pxx_scaled(r):
    d = r["pxx"]["data"]
    d[0] = d[0] * (1 + 1e-6) + 1e-6


def m_pwelch_freq_shifted(r):
    d = r["frequency"]["value"]["data"]
    d[0] = d[0] + 0.25



def m_gradient_edge_central(r):            # end point copied from its neighbour (a "central" edge instead of GR-2's one-sided)
    for k in ("g", "gx"):
        v = r.get(k)
        if isinstance(v, dict) and len(v["data"]) >= 3:
            v["data"][0] = v["data"][1]
            return


def m_gradient_axes_swapped(r):            # gx / gy exchanged (MATLAB FX is along the second index)
    if r.get("gx") is not None and r.get("gy") is not None:
        r["gx"], r["gy"] = r["gy"], r["gx"]
    elif isinstance(r.get("g"), dict):
        r["g"]["data"] = [-x if isinstance(x, (int, float)) else x for x in r["g"]["data"]]


def m_findpeaks_one_based(r):              # MATLAB's 1-based indices leak into the 0-based field
    r["indices"] = [i + 1 for i in r["indices"]]


def m_findpeaks_prominence_low_base(r):    # prominence measured from the lower base instead of the higher one
    d = r["prominences"]["data"]
    if d:
        d[-1] = d[-1] * 1.5 + 0.1


def m_conv_numpy_same(r):                  # numpy's "same" (start ⌊(m−1)/2⌋) instead of MATLAB's ⌊m/2⌋: shift by one
    d = r["c"]["data"]
    if r.get("shape") == "same" and len(d) >= 2:
        r["c"]["data"] = [0.0] + d[:-1]
    elif len(d) >= 1:
        d[-1] = d[-1] + 1e-9 * (abs(d[-1]) + 1.0)


def m_conv_plain_sum(r):                   # plain summation loses the small term in cancellation
    d = r["c"]["data"]
    for i, x in enumerate(d):
        if isinstance(x, float) and x != 0.0:
            d[i] = x * (1 + 2.0 ** -50)
            return


def m_xcorr_lags_reversed(r):              # R_yx instead of R_xy (lag sign convention)
    r["r"]["data"] = list(reversed(r["r"]["data"]))
    if r["r"]["data"] == list(reversed(r["r"]["data"])) and r["r"]["data"]:
        r["r"]["data"][0] = r["r"]["data"][0] + 1e-6 * (abs(r["r"]["data"][0]) + 1.0)


def m_xcorr_unbiased_as_biased(r):         # wrong divisor
    if r.get("scale") in ("unbiased", "biased"):
        n = r["length"]
        r["r"]["data"] = [x * n / (n + 1) if isinstance(x, float) else x for x in r["r"]["data"]]
    else:
        r["r"]["data"] = [x * 1.001 if isinstance(x, float) else x for x in r["r"]["data"]]


def m_spectrogram_onesided_not_doubled(r):   # forgets the one-sided factor 2 on interior bins
    K, T = r["p"]["shape"]
    d = r["p"]["data"]
    for k in range(1, K - 1):
        for j in range(T):
            if isinstance(d[k * T + j], float):
                d[k * T + j] = d[k * T + j] / 2


def m_spectrogram_time_left_edge(r):         # segment start instead of segment centre
    t = r["time"]["value"]["data"]
    L = r["segment_length"]
    fs = r["sample_rate_hz"] or 1.0
    r["time"]["value"]["data"] = [v - (L / 2.0) / fs for v in t]


def m_hilbert_conjugate(r):                  # H{x} sign flipped (z̄ instead of z)
    r["z"]["data"] = [[a, -b] if isinstance(b, float) else [a, b] for a, b in r["z"]["data"]]


def m_hilbert_wrapped_phase(r):              # principal value instead of the unwrapped phase
    d = r["phase"]["data"]
    r["phase"]["data"] = [x - 2 * math.pi * math.ceil((x - math.pi) / (2 * math.pi)) if isinstance(x, float) else x for x in d]
    if r["phase"]["data"] == d and d:
        r["phase"]["data"][-1] = d[-1] + 2 * math.pi


def m_cov_population_as_sample(r):         # divides by n instead of n − 1 (MATLAB w = 1 vs w = 0 mixed up)
    n = r["n_observations"]
    if r["kind"] == "covariance" and n > 1:
        r["matrix"]["data"] = [v * (n - 1) / n if isinstance(v, float) else v for v in r["matrix"]["data"]]
    else:
        d = r["matrix"]["data"]
        p = r["n_variables"]
        if p > 1 and isinstance(d[1], float):
            d[1] = d[1] * 0.999
            d[p] = d[p] * 0.999


def m_cov_asymmetric(r):                   # correlation computed both ways, not mirrored
    d = r["matrix"]["data"]
    p = r["n_variables"]
    if p > 1 and isinstance(d[1], float):
        d[1] = d[1] * (1 + 2.0 ** -52)


def m_hist_right_open_last(r):             # last bin open on the right (value on the last edge dropped)
    if r["counts"] and r["counts"][-1] > 0:
        r["counts"][-1] -= 1
        r["n_above"] += 1
    else:
        r["counts"][0] += 1


def m_hist_probability_wrong_denominator(r):   # probability over counted values only
    d = r["values"]["data"]
    r["values"]["data"] = [v * 1.01 if isinstance(v, float) and v != 0 else (v + 1e-9 if isinstance(v, float) else v) for v in d]


def m_integral2_sign_dropped(r):             # |I| returned: reversed x-limits lose their sign
    r["value"] = abs(r["value"])


def m_integral2_estimate_hidden(r):          # a small real error with the error estimate reported as zero
    r["value"] = r["value"] * (1 + 1e-9) + 1e-12
    r["error_estimate"] = 0.0


def m_integral2_inner_tol_not_tightened(r):  # inner integrals at the outer tolerance (IG-3 says outer / 10)
    t = r["tolerances"]
    t["inner_rel_tol"] = t["rel_tol"]
    t["inner_abs_tol"] = t["abs_tol"]


def m_ode15s_no_rhs(r):
    if r.get("method") == "ode15s":
        r["stats"]["n_rhs_evals"] = 0


def m_ode15s_shifted_output(r):
    if r.get("method") == "ode15s":
        r["y"]["data"][-1] += 1.0


def m_ode23_labelled_ode45(r):               # method echo lost: always reports the default
    if r.get("method") == "ode23":
        r["method"] = "ode45"


def m_spline_coefs_lowest_first(r):        # pp coefficients in numpy.polyval-reversed order (lowest power first)
    c = r["pp"]["coefs"]
    d = c["data"]
    c["data"] = [v for k in range(0, len(d), 4) for v in reversed(d[k:k + 4])]


def m_spline_derivative_scaled(r):         # first derivative off by 1 %
    if "dyq" in r:
        r["dyq"]["data"] = [v * 1.01 if isinstance(v, (int, float)) else v for v in r["dyq"]["data"]]


def m_interp2_grid_transposed(r):          # grid result laid out xq-major instead of meshgrid (rows = yq)
    if r.get("query") == "grid":
        ny, nx = r["vq"]["shape"]
        d = r["vq"]["data"]
        r["vq"]["data"] = [d[(k % ny) * nx + k // ny] for k in range(ny * nx)]


def m_interp2_off_node(r):                 # values perturbed by 1e-9 relative (as if nodes were not hit exactly)
    r["vq"]["data"] = [v * (1 + 1e-9) + 1e-12 if isinstance(v, (int, float)) else v for v in r["vq"]["data"]]


def m_nonfinite_hidden(r):                 # a NaN slipped into the result while the receipt still says verified (E-11c)
    for v in r.values():
        if isinstance(v, dict) and v.get("dtype") == "f64" and v.get("data"):
            v["data"][0] = "NaN"
            return


def m_regress_se_population(r):          # standard errors with σ̂² = SSE/n instead of SSE/(n − p)
    if isinstance(r.get("std_errors"), dict) and r.get("rows_used"):
        k = (r["dof"] / r["rows_used"]) ** 0.5
        r["std_errors"]["data"] = [v * k if isinstance(v, (int, float)) else v for v in r["std_errors"]["data"]]


def m_regress_rint_naive(r):              # residual intervals r ± t·σ̂ without the leave-one-out correction
    s = r["stats"]["error_variance"]
    if isinstance(s, (int, float)):
        sd = s ** 0.5 * r["t_critical"] if isinstance(r["t_critical"], (int, float)) else 0.0
        d = r["rint"]["data"]; rr = r["r"]["data"]
        for i, v in enumerate(rr):
            if isinstance(v, (int, float)):
                d[2 * i], d[2 * i + 1] = v - sd, v + sd


def m_fminunc_x_perturbed(r):             # a point 1e-3 away from the minimiser
    r["x"] = [v + 1e-3 if isinstance(v, (int, float)) else v for v in r["x"]]


def m_fminunc_threshold_absolute(r):      # the gradient threshold reported without the max(1, ‖∇f(x0)‖∞) scaling
    t = r["tolerances"]
    t["gradient_threshold"] = t["optimality_tolerance"]


def _dist_map(r, f):
    v = r["values"]
    if isinstance(v, dict):
        v["data"] = [f(x) if isinstance(x, (int, float)) else x for x in v["data"]]
    elif isinstance(v, (int, float)):
        r["values"] = f(v)


def m_dist_upper_complement(r):          # upper tail as 1 − cdf: the far tail cancels to 0
    if r.get("function") == "cdf" and r.get("tail") == "upper":
        _dist_map(r, lambda q: 1.0 - (1.0 - q))


def m_dist_inv_shifted(r):               # continuous quantiles 1e-10 relative off
    if r.get("function") == "inv" and not r.get("discrete"):
        _dist_map(r, lambda x: x * (1 + 1e-10))


def m_ttest_ci_about_zero(r):            # interval about est − null value instead of est
    nv = r.get("null_value")
    if isinstance(nv, (int, float)) and nv != 0:
        r["ci"] = [c - nv if isinstance(c, (int, float)) else c for c in r["ci"]]


def m_ttest_welch_pooled_dof(r):         # Welch test reported with the pooled dof n_x + n_y − 2
    if r.get("vartype") == "unequal":
        r["df"] = float(sum(r["n"]) - 2)


def _mom_map(r, key, f):
    v = r.get(key)
    if isinstance(v, dict):
        v["data"] = [f(x, i) if isinstance(x, (int, float)) else x for i, x in enumerate(v["data"])]
    elif isinstance(v, (int, float)):
        r[key] = f(v, 0)


def m_moments_kurtosis_excess(r):        # excess kurtosis (normal = 0) instead of MATLAB's (normal = 3)
    _mom_map(r, "kurtosis", lambda k, i: k - 3.0)


def m_moments_skew_always_corrected(r):  # the bias correction applied although bias_correction = false
    if r.get("bias_correction") is False:
        nu = r["n_used"]
        ns = nu["data"] if isinstance(nu, dict) else [nu]
        _mom_map(r, "skewness", lambda g, i: g * (ns[i] * (ns[i] - 1)) ** 0.5 / (ns[i] - 2) if ns[i] > 2 else g)


def m_moments_mode_count_off(r):         # mode_count off by one
    _mom_map(r, "mode_count", lambda c, i: c + 1)


def m_pwelch_method_echo(r):             # method echo always "welch"
    if "method" in r:
        r["method"] = "welch"


def m_fft2_row_freq_shifted(r):          # fftshift applied to frequency_row on 2-D FFT
    if r.get("dimension") == 2 and "frequency_row" in r:
        d = r["frequency_row"]["value"]["data"]
        k = len(d) // 2
        r["frequency_row"]["value"]["data"] = d[k:] + d[:k]


def m_fft2_1d_scale(r):                  # 2-D inverse/ortho uses 1-D factor instead of (m*n)
    if r.get("dimension") == 2 and (r.get("direction") == "inverse" or r.get("normalization") != "backward"):
        m = r["n2"][0]
        fac = m ** 0.5 if r.get("normalization") == "ortho" else float(m)
        r["X"]["data"] = [[z[0] * fac, z[1] * fac] for z in r["X"]["data"]]


def m_interp1_makima_as_pchip(r):        # makima mis-echoed as pchip
    if r.get("method") == "makima":
        r["method"] = "pchip"


def m_spline_makima_slopes_perturbed(r): # makima slopes nudged away from Moler–Ionita weights
    if r.get("method") == "makima" and "slopes" in r:
        d = r["slopes"]["data"]
        if len(d) >= 3:
            d[len(d) // 2] = float(d[len(d) // 2]) + 0.05 * max(1.0, max(abs(float(v)) for v in d))


def m_resample_shift(r):                 # delay compensation off by one output sample
    d = r["y"]["data"]
    if len(d) > 1 and r.get("p", 1) * r.get("q", 1) > 1:
        sh = r["y"]["shape"]
        L = sh[-1]
        rows = [d[i * L:(i + 1) * L] for i in range(len(d) // L)]
        r["y"]["data"] = [v for row in rows for v in (row[1:] + row[:1])]


def m_resample_gain(r):                  # filter normalised to Σh = 1 instead of p (output scaled by 1/p)
    p = r.get("p", 1)
    if p > 1:
        r["y"]["data"] = [[v[0] / p, v[1] / p] if isinstance(v, list) else (v / p if isinstance(v, (int, float)) else v) for v in r["y"]["data"]]


def m_pca_sign(r):                       # first component with the opposite sign (sign rule ignored)
    p, k = r["coeff"]["shape"]
    r["coeff"]["data"] = [(-v if (i % k == 0 and isinstance(v, (int, float))) else v) for i, v in enumerate(r["coeff"]["data"])]
    n, k2 = r["score"]["shape"]
    r["score"]["data"] = [(-v if (i % k2 == 0 and isinstance(v, (int, float))) else v) for i, v in enumerate(r["score"]["data"])]


def m_pca_latent_n(r):                   # latent divided by n instead of DOF = n − 1
    dof = r.get("dof", 1)
    if r.get("centered", True) and dof >= 1:
        r["latent"]["data"] = [v * dof / (dof + 1) if isinstance(v, (int, float)) else v for v in r["latent"]["data"]]


def _transpose_dense(M):                 # in-place transpose of a square dense matrix (row/column-major mix-up)
    rr, cc = M["shape"]
    if rr != cc:
        return
    d = M["data"]
    M["data"] = [d[j * cc + i] for i in range(cc) for j in range(rr)]


def m_sqrtm_X_transposed(r):             # Xᵀ returned instead of X
    _transpose_dense(r["X"])


def m_sqrtm_branch_conjugate(r):         # lower branch (conjugate) on negative real eigenvalues
    if r["X"].get("dtype") == "c128":
        for z in r["X"]["data"]:
            z[1] = -z[1]


def m_logm_L_scaled(r):                  # L scaled by 1 + 1e-8
    if r["L"].get("dtype") == "c128":
        r["L"]["data"] = [[z[0] * (1 + 1e-8), z[1] * (1 + 1e-8)] for z in r["L"]["data"]]
    else:
        r["L"]["data"] = [v * (1 + 1e-8) if isinstance(v, (int, float)) else v for v in r["L"]["data"]]


def m_logm_branch_conjugate(r):          # −iπ (lower side) instead of +iπ on the negative real axis
    if r["L"].get("dtype") == "c128":
        for z in r["L"]["data"]:
            z[1] = -z[1]


def m_geig_value_wrong(r):               # first finite generalized eigenvalue off by 1e-6 relative
    for z in r["values"]["data"]:
        if isinstance(z[0], (int, float)) and isinstance(z[1], (int, float)):
            z[0] = z[0] * (1 + 1e-6) + 1e-9
            break


def m_geig_vectors_swapped(r):           # eigenvector columns 0 and 1 exchanged (labels no longer match)
    v = r.get("vectors")
    if v and v["shape"][0] > 1:
        n = v["shape"][0]; d = v["data"]
        for i in range(n):
            d[i * n], d[i * n + 1] = d[i * n + 1], d[i * n]


def m_geig_beta_negative(r):             # the first positive beta is negated (alpha/beta no longer a probability ratio)
    b = r["beta"]["data"]
    for k, v in enumerate(b):
        if isinstance(v, (int, float)) and v > 0:
            b[k] = -v
            break


def m_geig_pair_flipped(r):             # first conjugate pair emitted negative-Im first, its Re nudged down so (Re, |Im|) still ascends
    d = r["values"]["data"]; n = len(d)
    for k in range(n - 1):
        z = d[k]
        if all(isinstance(x, (int, float)) for x in z) and z[1] > 0:
            for key in ("values", "alpha"):
                a = r[key]["data"]; a[k], a[k + 1] = a[k + 1], a[k]
            r["values"]["data"][k][0] = r["values"]["data"][k][0] - abs(r["values"]["data"][k][0]) * 1e-15 - 1e-300
            b = r["beta"]["data"]; b[k], b[k + 1] = b[k + 1], b[k]
            v = r.get("vectors")
            if v:
                vd = v["data"]
                for i in range(n):
                    vd[i * n + k], vd[i * n + k + 1] = vd[i * n + k + 1], vd[i * n + k]
            break


def m_fitlm_b_wrong(r):                  # first coefficient off by 1e-6 relative
    d = r["b"]["data"]
    if d:
        d[0] = d[0] * (1 + 1e-6) + 1e-9


def m_fitlm_se_wrong(r):                 # first standard error scaled by 0.9
    d = r["std_errors"]["data"]
    if d:
        d[0] = d[0] * 0.9


def m_fitlm_r2_wrong(r):                 # R² shifted by 1e-5 (should fail the R² comparison)
    if isinstance(r.get("r_squared"), (int, float)):
        r["r_squared"] = r["r_squared"] * (1 + 1e-5) + 1e-9


def m_intlinprog_fval_wrong(r):          # objective value off by 1e-6 relative
    if isinstance(r.get("fval"), (int, float)):
        r["fval"] = r["fval"] * (1 + 1e-6) + 1e-9


def m_intlinprog_x_infeasible(r):        # first variable far outside the feasible region
    x = r.get("x")
    if isinstance(x, dict) and x.get("data"):
        x["data"][0] = x["data"][0] + 1e6


def m_intlinprog_overclaim(r):           # a node-limit result is declared optimal
    if r.get("optimal") is False:
        r["optimal"] = True


def m_deconv_q_wrong(r):                 # quotient coefficient shifted by 1
    q = r.get("q")
    if isinstance(q, dict) and q.get("data"):
        q["data"][0] = q["data"][0] + 1.0


def m_deconv_r_wrong(r):                 # remainder coefficient shifted by 1
    rem = r.get("r")
    if isinstance(rem, dict) and rem.get("data"):
        rem["data"][0] = rem["data"][0] + 1.0


def m_residue_r_wrong(r):                # first residue real part shifted by 1
    rr = r.get("r")
    if isinstance(rr, dict) and rr.get("data"):
        rr["data"][0][0] = rr["data"][0][0] + 1.0


def m_residue_p_wrong(r):                # first pole real part shifted by 1
    pp = r.get("p")
    if isinstance(pp, dict) and pp.get("data"):
        pp["data"][0][0] = pp["data"][0][0] + 1.0


def m_residue_k_wrong(r):                # direct-term coefficient shifted by 1
    kk = r.get("k")
    if isinstance(kk, dict) and kk.get("data"):
        kk["data"][0] = kk["data"][0] + 1.0


def m_residue_overclaim(r, env):         # a grouped near-repeated result claims reconstruction_small
    checks = (env.get("trust") or {}).get("checks") or {}
    if checks.get("reconstruction_small") is False:
        checks["reconstruction_small"] = True


def m_residue_small_r_wrong(r):          # the smallest residue off by 1e-6 relative (normwise invisible)
    rr = r.get("r")
    if isinstance(rr, dict) and len(rr.get("data") or []) > 1:
        d = rr["data"]
        mags = [abs(complex(x[0], x[1])) if isinstance(x[0], (int, float)) and isinstance(x[1], (int, float)) else float("inf") for x in d]
        nz = [i for i, m in enumerate(mags) if 0 < m < float("inf")]
        if nz and max(mags[i] for i in nz) > 1e3 * min(mags[i] for i in nz):
            i = min(nz, key=lambda j: mags[j])
            d[i][0] = d[i][0] * (1 + 1e-6) + mags[i] * 1e-6


def m_balreal_g_wrong(r):                # first finite Hankel singular value shifted by 1e-6 relative
    g = r.get("g")
    if isinstance(g, dict) and isinstance(g.get("data"), list):
        for i, x in enumerate(g["data"]):
            if isinstance(x, (int, float)) and math.isfinite(x):
                g["data"][i] = x * (1 + 1e-6) + 1e-9
                break


def m_balreal_TL_wrong(r):               # TL[0,0] shifted; TL·TR = I and the similarity both break
    tl = r.get("TL")
    if isinstance(tl, dict) and tl.get("data"):
        tl["data"][0] = tl["data"][0] + 1e-6


def m_balreal_unbalanced(r):             # stable-block B rows scaled by 1+1e-6; Gramians no longer = diag(g)
    g, b = r.get("g"), r.get("B")
    sysd = r.get("system")
    b = sysd.get("B") if isinstance(sysd, dict) else b
    if not (isinstance(g, dict) and isinstance(b, dict) and isinstance(b.get("data"), list)):
        return
    ns = sum(1 for x in g.get("data", []) if isinstance(x, (int, float)) and math.isfinite(x))
    if ns <= 0 or len(b.get("shape", [])) != 2:
        return
    m = b["shape"][1]
    for i in range(ns):
        for j in range(m):
            b["data"][i * m + j] = b["data"][i * m + j] * (1 + 1e-6)


def _bump_num_leaf(x):
    """Multiply the first numeric coefficient of a (possibly nested) tf num list."""
    if isinstance(x, list):
        if x and isinstance(x[0], (int, float)):
            x[0] = x[0] * (1 + 1e-3) + 1e-6
            return True
        for y in x:
            if _bump_num_leaf(y):
                return True
    return False


def m_minreal_removed_wrong(r):          # removed count off by one
    if isinstance(r.get("removed"), int):
        r["removed"] += 1


def m_minreal_U_wrong(r):                # U[0,0] shifted; orthogonality and the similarity break
    u = r.get("U")
    if isinstance(u, dict) and isinstance(u.get("data"), list) and u["data"]:
        u["data"][0] = u["data"][0] + 1e-3


def m_minreal_system_wrong(r):           # perturb the returned minimal system
    sysd = r.get("system")
    if not isinstance(sysd, dict):
        return
    k = sysd.get("kind")
    if k == "ss":
        b = sysd.get("B")
        if isinstance(b, dict) and b.get("data"):
            b["data"][0] = b["data"][0] * (1 + 1e-3) + 1e-6
    elif k == "tf":
        _bump_num_leaf(sysd.get("num"))
    elif k == "zpk":
        sysd["k"] = float(sysd.get("k", 0.0)) * (1 + 1e-3) + 1e-6


def m_d2c_A_wrong(r):                    # perturb continuous A (ss results only)
    sysd = r.get("system")
    if isinstance(sysd, dict) and sysd.get("kind") == "ss":
        a = sysd.get("A")
        if isinstance(a, dict) and a.get("data"):
            a["data"][0] = a["data"][0] + 1e-3


def m_d2c_method_wrong(r):               # echo a different method
    m = r.get("method")
    if isinstance(m, str):
        r["method"] = "foh" if m == "zoh" else "zoh"


def m_d2c_tf_num_wrong(r):               # perturb tf numerator (tf results only)
    sysd = r.get("system")
    if isinstance(sysd, dict) and sysd.get("kind") == "tf":
        _bump_num_leaf(sysd.get("num"))


def m_rlocus_gains_wrong(r):             # perturb the first echoed gain
    g = r.get("gains")
    if isinstance(g, dict) and isinstance(g.get("data"), list) and g["data"]:
        g["data"][0] = g["data"][0] + 1e-3


def m_rlocus_roots_wrong(r):             # perturb the first root's real part
    roots = r.get("roots")
    if isinstance(roots, dict) and isinstance(roots.get("data"), list) and roots["data"]:
        first = roots["data"][0]
        if isinstance(first, list) and first:
            first[0] = first[0] + 1e-3


def m_decimate_y_wrong(r):               # perturb the first output sample
    y = r.get("y")
    if isinstance(y, dict) and isinstance(y.get("data"), list) and y["data"]:
        y["data"][0] = y["data"][0] + 1e-3


def m_decimate_r_wrong(r):               # echo a wrong decimation factor
    if isinstance(r.get("r"), int):
        r["r"] = r["r"] + 1


def m_decimate_filter_order_wrong(r):    # wrong Chebyshev order in the descriptor
    if "filter_order" in r:
        r["filter_order"] = 7


def m_ellip_z_wrong(r):                  # perturb the first zero
    z = r.get("z")
    if isinstance(z, list) and z and isinstance(z[0], list):
        z[0][0] = z[0][0] + 1e-3


def m_ellip_k_wrong(r):                  # perturb the gain
    if isinstance(r.get("k"), (int, float)):
        r["k"] = r["k"] * 1.001


def m_ellip_stopband_wrong(r):           # perturb the derived stopband edge
    so = r.get("stopband_edge")
    if isinstance(so, dict):
        key = "normalized" if isinstance(so.get("normalized"), list) else "rad_s"
        if isinstance(so.get(key), list) and so[key]:
            so[key][0] = so[key][0] * 1.001


def m_ellip_transition_wrong(r):         # perturb the transition ratio
    tr = r.get("transition_ratio")
    if isinstance(tr, list) and tr:
        tr[0] = tr[0] * 1.001
    elif isinstance(tr, (int, float)):
        r["transition_ratio"] = tr * 1.001


def m_nichols_mag_wrong(r):              # perturb the first magnitude sample
    d = _data(r["magnitude_db"])
    if d:
        d[0] = d[0] + 1e-3


def m_nichols_phase_wrong(r):            # perturb the first phase sample
    d = _data(r["phase_deg"])
    if d:
        d[0] = d[0] + 1e-3


def m_nichols_h_wrong(r):                # perturb the complex response
    d = _data(r["h"])
    if d and isinstance(d[0], list):
        d[0][0] = d[0][0] + 1e-3


def m_nichols_critical_wrong(r):         # wrong critical point
    cp = r.get("critical_point")
    if isinstance(cp, dict):
        cp["phase_deg"] = -170.0


def m_selection_lie(r, env):
    if "method_selection" in env["receipt"]:
        env["receipt"]["method_selection"]["used"] = "wrong"


def m_policy_missing(r, env):
    env["receipt"].pop("method_selection", None)


MUTANTS = {
    "selection_lie": ("control.math.lyap", m_selection_lie),
    "policy_missing": ("control.math.lyap", m_policy_missing),
    "broken_patch": ("control.math.lyap", None),
    "pz_pole_wrong": ("control.lti.poles_zeros", m_pz_pole_wrong),
    "pz_reordered": ("control.lti.poles_zeros", m_pz_reordered),
    "bode_mag_wrong": ("control.lti.bode", m_bode_mag_wrong),
    "bode_phase_360": ("control.lti.bode", m_bode_phase_360),
    "step_y_wrong": ("control.lti.step", m_step_y_wrong),
    "lqr_S_wrong": ("control.design.lqr", m_lqr_S_wrong),
    "lqr_poles_reordered": ("control.design.lqr", m_lqr_poles_reordered),
    "care_X_wrong": ("control.math.care", m_care_X_wrong),
    "dare_poles_reordered": ("control.math.dare", m_dare_poles_reordered),
    "dare_weight_psd_flipped": ("control.math.dare", m_dare_weight_psd_flipped),
    "kalman_filter_gain_as_L": ("control.design.kalman", m_kalman_filter_gain_as_L),
    "lyap_residual_small_dropped": ("control.math.lyap", m_lyap_residual_small_dropped),
    "kalman_residual_overclaim": ("control.design.kalman", m_kalman_residual_overclaim),
    "dlqr_S_wrong": ("control.design.dlqr", m_dlqr_S_wrong),
    "nyquist_conjugate": ("control.lti.nyquist", m_nyquist_conjugate),
    "nyquist_ccw_convention": ("control.lti.nyquist", m_nyquist_ccw_convention),
    "nyquist_boundary_poles_in_P": ("control.lti.nyquist", m_nyquist_boundary_poles_in_P),
    "dcgain_inf_sign": ("control.lti.dcgain", m_dcgain_inf_sign),
    "pid_num": ("control.design.pid", m_tf_num),
    "pade_den": ("control.lti.pade", m_tf_den),
    "c2d_A_wrong": ("control.lti.c2d", m_c2d_A_wrong),
    "c2d_equivalent": ("control.lti.c2d", m_c2d_equivalent),
    "lsim_y_wrong": ("control.lti.lsim", m_lsim_y_wrong),
    "lsim_interp_mislabeled": ("control.lti.lsim", m_lsim_zoh_as_foh),
    "pidtune_kp_wrong": ("control.design.pidtune", m_pidtune_kp_wrong),
    "pidtune_controller_wrong": ("control.design.pidtune", m_pidtune_controller_wrong),
    "fft_bin_wrong": ("signal.spectral.fft", m_fft_bin_wrong),
    "fft_shifted_frequencies": ("signal.spectral.fft", m_fft_shifted_frequencies),
    "fft_scale_wrong": ("signal.spectral.fft", m_fft_scale_wrong),
    "ode_y_wrong": ("ode.ivp.solve", m_ode_y_wrong),
    "ode_states_reordered": ("ode.ivp.solve", m_ode_states_reordered),
    "ode_overclaims": ("ode.ivp.solve", m_ode_overclaims),
    "linsolve_x_wrong": ("linalg.system.solve", m_linsolve_x_wrong),
    "linsolve_overclaims": ("linalg.system.solve", m_linsolve_overclaims),
    "linsolve_fallback_ulp": ("linalg.system.solve", m_linsolve_fallback_ulp),
    "linsolve_fallback_hidden": ("linalg.system.solve", m_linsolve_fallback_hidden),
    "quadprog_lambda_sign": ("optim.quadratic.quadprog", m_quadprog_lambda_sign),
    "quadprog_x_wrong": ("optim.quadratic.quadprog", m_quadprog_x_wrong),
    "fminbnd_no_warning": ("optim.scalar.fminbnd", m_fminbnd_no_warning),
    "filtfilt_y_delayed": ("signal.filter.filtfilt", m_filtfilt_y_delayed),
    "filtfilt_padding_mislabelled": ("signal.filter.filtfilt", m_filtfilt_padding_mislabelled),
    "freqz_conjugate": ("signal.design.freqz", m_freqz_conjugate),
    "freqz_phase_wrapped": ("signal.design.freqz", m_freqz_phase_wrapped),
    "cheby1_even_gain_uncorrected": ("signal.design.cheby1", m_cheby1_even_gain_uncorrected),
    "cheby2_edge_mislabelled": ("signal.design.cheby2", m_cheby2_edge_mislabelled),
    "lu_perm_swapped": ("linalg.decomp.lu", m_lu_perm_swapped),
    "qr_sign_not_normalised": ("linalg.decomp.qr", m_qr_sign_not_normalised),
    "chol_wrong_triangle": ("linalg.decomp.chol", m_chol_wrong_triangle),
    "rank_off_by_one": ("linalg.subspace.rank", m_rank_off_by_one),
    "rank_overclaims": ("linalg.subspace.rank", m_rank_overclaims),
    "basis_null_scaled": ("linalg.subspace.basis", m_basis_null_scaled),
    "pinv_scaled": ("linalg.matrix.pinv", m_pinv_scaled),
    "norm_rel_1e12": ("linalg.matrix.norm", m_norm_rel_1e12),
    "cond_reciprocal": ("linalg.matrix.cond", m_cond_reciprocal),
    "inv_transposed": ("linalg.matrix.inv", m_inv_transposed),
    "inv_overclaims": ("linalg.matrix.inv", m_inv_overclaims),
    "det_sign_flipped": ("linalg.matrix.det", m_det_sign_flipped),
    "det_never_zero": ("linalg.matrix.det", m_det_never_zero),
    "det_log_wrong": ("linalg.matrix.det", m_det_log_wrong),
    "interp1_one_ulp": ("interp.grid.interp1", m_interp1_one_ulp),
    "interp1_count_wrong": ("interp.grid.interp1", m_interp1_count_wrong),
    "polyfit_coef_wrong": ("fit.poly.polyfit", m_polyfit_coef_wrong),
    "polyfit_mu_wrong": ("fit.poly.polyfit", m_polyfit_mu_wrong),
    "polyval_value_wrong": ("fit.poly.polyval", m_polyval_value_wrong),
    "polyval_bound_zeroed": ("fit.poly.polyval", m_polyval_bound_zeroed),
    "roots_value_wrong": ("fit.poly.roots", m_roots_value_wrong),
    "roots_radius_understated": ("fit.poly.roots", m_roots_radius_understated),
    "roots_unsorted": ("fit.poly.roots", m_roots_unsorted),
    "convert_gain_wrong": ("control.lti.convert", m_convert_gain_wrong),
    "convert_realization_mislabeled": ("control.lti.convert", m_convert_realization_mislabeled),
    "eig_vectors_swapped": ("linalg.decomp.eig", m_eig_vectors_swapped),
    "eig_pair_order": ("linalg.decomp.eig", m_eig_pair_order),
    "eig_value_wrong": ("linalg.decomp.eig", m_eig_value_wrong),
    "svd_u_sign_only": ("linalg.decomp.svd", m_svd_u_sign_only),
    "svd_both_signs": ("linalg.decomp.svd", m_svd_both_signs),
    "butter_pole_wrong": ("signal.design.butter", m_butter_pole_wrong),
    "butter_warning_dropped": ("signal.design.butter", m_butter_warning_dropped),
    "filter_y_wrong": ("signal.filter.filter", m_filter_y_wrong),
    "filter_state_dropped": ("signal.filter.filter", m_filter_state_dropped),
    "fzero_x_wrong": ("nonlinear.root.fzero", m_fzero_x_wrong),
    "fzero_warning_dropped": ("nonlinear.root.fzero", m_fzero_warning_dropped),
    "fsolve_x_wrong": ("nonlinear.system.fsolve", m_fsolve_x_wrong),
    "fsolve_residual_zeroed": ("nonlinear.system.fsolve", m_fsolve_residual_zeroed),
    "linprog_lambda_sign": ("optim.linear.linprog", m_linprog_lambda_sign),
    "fmincon_x_wrong": ("optim.local.fmincon", m_fmincon_x_wrong),
    "fmincon_lambda_dropped": ("optim.local.fmincon", m_fmincon_lambda_dropped),
    "fminsearch_x_shifted": ("optim.local.fminsearch", m_fminsearch_x_shifted),
    "integral_value_wrong": ("calculus.quadrature.integral", m_integral_value_wrong),
    "integral_error_understated": ("calculus.quadrature.integral", m_integral_error_understated),
    "trapz_value_ulps": ("calculus.quadrature.trapz", m_trapz_value_ulps),
    "expm_E_scaled": ("linalg.func.expm", m_expm_E_scaled),
    "expm_E_transposed": ("linalg.func.expm", m_expm_E_transposed),
    "schur_T_below_subdiag": ("linalg.decomp.schur", m_schur_T_below_subdiag),
    "schur_values_wrong": ("linalg.decomp.schur", m_schur_values_wrong),
    "schur_similar_signflip": ("linalg.decomp.schur", m_schur_similar_signflip),
    "lstsq_X_scaled": ("linalg.system.lstsq", m_lstsq_X_scaled),
    "lstsq_rank_off_by_one": ("linalg.system.lstsq", m_lstsq_rank_off_by_one),
    "moments_mean_scaled": ("stats.describe.moments", m_moments_mean_scaled),
    "moments_var_zero": ("stats.describe.moments", m_moments_var_zero),
    "quantile_median_shifted": ("stats.describe.quantile", m_quantile_median_shifted),
    "quantile_type7": ("stats.describe.quantile", m_quantile_type7),
    "lsqnonlin_x_shifted": ("optim.lsq.lsqnonlin", m_lsqnonlin_x_shifted),
    "lsqnonlin_residual_zeroed": ("optim.lsq.lsqnonlin", m_lsqnonlin_residual_zeroed),
    "lsqnonlin_active_wrong": ("optim.lsq.lsqnonlin", m_lsqnonlin_active_wrong),
    "lsqnonlin_bounds_wrong": ("optim.lsq.lsqnonlin", m_lsqnonlin_bounds_wrong),
    "lsqnonlin_lambda_wrong": ("optim.lsq.lsqnonlin", m_lsqnonlin_lambda_wrong),
    "lsqnonlin_x0_effective_wrong": ("optim.lsq.lsqnonlin", m_lsqnonlin_x0_effective_wrong),
    "lsqcurvefit_x_shifted": ("fit.nonlinear.lsqcurvefit", m_lsqcurvefit_x_shifted),
    "lsqcurvefit_yfit_wrong": ("fit.nonlinear.lsqcurvefit", m_lsqcurvefit_yfit_wrong),
    "lsqcurvefit_active_wrong": ("fit.nonlinear.lsqcurvefit", m_lsqcurvefit_active_wrong),
    "lsqcurvefit_bounds_wrong": ("fit.nonlinear.lsqcurvefit", m_lsqcurvefit_bounds_wrong),
    "lsqcurvefit_lambda_wrong": ("fit.nonlinear.lsqcurvefit", m_lsqcurvefit_lambda_wrong),
    "lsqcurvefit_p0_effective_wrong": ("fit.nonlinear.lsqcurvefit", m_lsqcurvefit_p0_effective_wrong),
    "griddata_values": ("interp.scattered.griddata", m_griddata_values),
    "griddata_count": ("interp.scattered.griddata", m_griddata_count),
    "bvp_condition": ("ode.bvp.solve", m_bvp_condition),
    "pde_conflated": ("pde.parabolic.pdepe", m_pde_conflated),
    "profile_sides": ("stats.doseresponse.bmd", m_profile_sides),
    "pde_space": ("pde.parabolic.pdepe", m_pde_space),
    "pde_guard": ("pde.parabolic.pdepe", m_pde_guard),
    "pde_value": ("pde.parabolic.pdepe", m_pde_value),
    "pde_mesh": ("pde.parabolic.pdepe", m_pde_mesh),
    "bmd_selected_wrong": ("stats.doseresponse.bmd", m_bmd_selected_wrong),
    "bvp_overclaims": ("ode.bvp.solve", m_sample_overclaims),
    "pde_overclaims": ("pde.parabolic.pdepe", m_sample_overclaims),
    "bvp_y": ("ode.bvp.solve", m_bvp_y),
    "bvp_derivative": ("ode.bvp.solve", m_bvp_derivative),
    "bmd_bmd_wrong": ("stats.doseresponse.bmd", m_bmd_bmd_wrong),
    "bmd_bmdl_wrong": ("stats.doseresponse.bmd", m_bmd_bmdl_wrong),
    "bmd_lof_wrong": ("stats.doseresponse.bmd", m_bmd_lof_wrong),
    "bmd_aic_wrong": ("stats.doseresponse.bmd", m_bmd_aic_wrong),
    "bmd_bmdl_fixed_target": ("stats.doseresponse.bmd", m_bmd_bmdl_fixed_target),
    "lsqlin_x_scaled": ("optim.lsq.lsqlin", m_lsqlin_x_scaled),
    "lsqlin_resnorm_wrong": ("optim.lsq.lsqlin", m_lsqlin_resnorm_wrong),
    "fir1_b_scaled": ("signal.design.fir1", m_fir1_b_scaled),
    "fir1_order_wrong": ("signal.design.fir1", m_fir1_order_wrong),
    "pwelch_pxx_scaled": ("signal.spectral.pwelch", m_pwelch_pxx_scaled),
    "pwelch_freq_shifted": ("signal.spectral.pwelch", m_pwelch_freq_shifted),
    "gradient_edge_central": ("calculus.diff.gradient", m_gradient_edge_central),
    "gradient_axes_swapped": ("calculus.diff.gradient", m_gradient_axes_swapped),
    "findpeaks_one_based": ("signal.measure.findpeaks", m_findpeaks_one_based),
    "findpeaks_prominence_low_base": ("signal.measure.findpeaks", m_findpeaks_prominence_low_base),
    "conv_numpy_same": ("signal.filter.conv", m_conv_numpy_same),
    "conv_plain_sum": ("signal.filter.conv", m_conv_plain_sum),
    "xcorr_lags_reversed": ("signal.spectral.xcorr", m_xcorr_lags_reversed),
    "xcorr_unbiased_as_biased": ("signal.spectral.xcorr", m_xcorr_unbiased_as_biased),
    "spectrogram_onesided_not_doubled": ("signal.spectral.spectrogram", m_spectrogram_onesided_not_doubled),
    "spectrogram_time_left_edge": ("signal.spectral.spectrogram", m_spectrogram_time_left_edge),
    "hilbert_conjugate": ("signal.spectral.hilbert", m_hilbert_conjugate),
    "hilbert_wrapped_phase": ("signal.spectral.hilbert", m_hilbert_wrapped_phase),
    "cov_population_as_sample": ("stats.describe.cov", m_cov_population_as_sample),
    "cov_asymmetric": ("stats.describe.cov", m_cov_asymmetric),
    "hist_right_open_last": ("stats.describe.histcounts", m_hist_right_open_last),
    "hist_probability_wrong_denominator": ("stats.describe.histcounts", m_hist_probability_wrong_denominator),
    "integral2_sign_dropped": ("calculus.quadrature.integral2", m_integral2_sign_dropped),
    "integral2_estimate_hidden": ("calculus.quadrature.integral2", m_integral2_estimate_hidden),
    "integral2_inner_tol_not_tightened": ("calculus.quadrature.integral2", m_integral2_inner_tol_not_tightened),
    "ode15s_no_rhs": ("ode.ivp.solve", m_ode15s_no_rhs),
    "ode15s_shifted_output": ("ode.ivp.solve", m_ode15s_shifted_output),
    "ode23_labelled_ode45": ("ode.ivp.solve", m_ode23_labelled_ode45),
    "spline_coefs_lowest_first": ("interp.grid.spline", m_spline_coefs_lowest_first),
    "spline_derivative_scaled": ("interp.grid.spline", m_spline_derivative_scaled),
    "interp2_grid_transposed": ("interp.grid.interp2", m_interp2_grid_transposed),
    "interp2_off_node": ("interp.grid.interp2", m_interp2_off_node),
    "nonfinite_hidden": ("linalg.matrix.inv", m_nonfinite_hidden),
    "regress_se_population": ("stats.regression.regress", m_regress_se_population),
    "regress_rint_naive": ("stats.regression.regress", m_regress_rint_naive),
    "fminunc_x_perturbed": ("optim.local.fminunc", m_fminunc_x_perturbed),
    "fminunc_threshold_absolute": ("optim.local.fminunc", m_fminunc_threshold_absolute),
    "dist_upper_complement": ("stats.distribution.eval", m_dist_upper_complement),
    "dist_inv_shifted": ("stats.distribution.eval", m_dist_inv_shifted),
    "ttest_ci_about_zero": ("stats.test.ttest", m_ttest_ci_about_zero),
    "ttest_welch_pooled_dof": ("stats.test.ttest", m_ttest_welch_pooled_dof),
    "resample_shift": ("signal.rate.resample", m_resample_shift),
    "resample_gain": ("signal.rate.resample", m_resample_gain),
    "pca_sign": ("stats.multivariate.pca", m_pca_sign),
    "pca_latent_n": ("stats.multivariate.pca", m_pca_latent_n),
    "sqrtm_X_transposed": ("linalg.func.sqrtm", m_sqrtm_X_transposed),
    "sqrtm_branch_conjugate": ("linalg.func.sqrtm", m_sqrtm_branch_conjugate),
    "logm_L_scaled": ("linalg.func.logm", m_logm_L_scaled),
    "logm_branch_conjugate": ("linalg.func.logm", m_logm_branch_conjugate),
    "geig_value_wrong": ("linalg.decomp.geig", m_geig_value_wrong),
    "geig_vectors_swapped": ("linalg.decomp.geig", m_geig_vectors_swapped),
    "geig_beta_negative": ("linalg.decomp.geig", m_geig_beta_negative),
    "geig_pair_flipped": ("linalg.decomp.geig", m_geig_pair_flipped),
    "fitlm_b_wrong": ("stats.regression.fitlm", m_fitlm_b_wrong),
    "fitlm_se_wrong": ("stats.regression.fitlm", m_fitlm_se_wrong),
    "fitlm_r2_wrong": ("stats.regression.fitlm", m_fitlm_r2_wrong),
    "intlinprog_fval_wrong": ("optim.linear.intlinprog", m_intlinprog_fval_wrong),
    "intlinprog_x_infeasible": ("optim.linear.intlinprog", m_intlinprog_x_infeasible),
    "intlinprog_overclaim": ("optim.linear.intlinprog", m_intlinprog_overclaim),
    "deconv_q_wrong": ("fit.poly.deconv", m_deconv_q_wrong),
    "deconv_r_wrong": ("fit.poly.deconv", m_deconv_r_wrong),
    "residue_r_wrong": ("fit.poly.residue", m_residue_r_wrong),
    "residue_p_wrong": ("fit.poly.residue", m_residue_p_wrong),
    "residue_k_wrong": ("fit.poly.residue", m_residue_k_wrong),
    "residue_small_r_wrong": ("fit.poly.residue", m_residue_small_r_wrong),
    "residue_overclaim": ("fit.poly.residue", m_residue_overclaim),
    "balreal_g_wrong": ("control.lti.balreal", m_balreal_g_wrong),
    "balreal_TL_wrong": ("control.lti.balreal", m_balreal_TL_wrong),
    "balreal_unbalanced": ("control.lti.balreal", m_balreal_unbalanced),
    "minreal_removed_wrong": ("control.lti.minreal", m_minreal_removed_wrong),
    "minreal_U_wrong": ("control.lti.minreal", m_minreal_U_wrong),
    "minreal_system_wrong": ("control.lti.minreal", m_minreal_system_wrong),
    "d2c_A_wrong": ("control.lti.d2c", m_d2c_A_wrong),
    "d2c_method_wrong": ("control.lti.d2c", m_d2c_method_wrong),
    "d2c_tf_num_wrong": ("control.lti.d2c", m_d2c_tf_num_wrong),
    "rlocus_gains_wrong": ("control.analysis.rlocus", m_rlocus_gains_wrong),
    "rlocus_roots_wrong": ("control.analysis.rlocus", m_rlocus_roots_wrong),
    "decimate_y_wrong": ("signal.rate.decimate", m_decimate_y_wrong),
    "decimate_r_wrong": ("signal.rate.decimate", m_decimate_r_wrong),
    "decimate_filter_order_wrong": ("signal.rate.decimate", m_decimate_filter_order_wrong),
    "ellip_z_wrong": ("signal.design.ellip", m_ellip_z_wrong),
    "ellip_k_wrong": ("signal.design.ellip", m_ellip_k_wrong),
    "ellip_stopband_wrong": ("signal.design.ellip", m_ellip_stopband_wrong),
    "ellip_transition_wrong": ("signal.design.ellip", m_ellip_transition_wrong),
    "nichols_mag_wrong": ("control.lti.nichols", m_nichols_mag_wrong),
    "nichols_phase_wrong": ("control.lti.nichols", m_nichols_phase_wrong),
    "nichols_h_wrong": ("control.lti.nichols", m_nichols_h_wrong),
    "nichols_critical_wrong": ("control.lti.nichols", m_nichols_critical_wrong),
    "moments_kurtosis_excess": ("stats.describe.moments", m_moments_kurtosis_excess),
    "moments_skew_always_corrected": ("stats.describe.moments", m_moments_skew_always_corrected),
    "moments_mode_count_off": ("stats.describe.moments", m_moments_mode_count_off),
    "pwelch_method_echo": ("signal.spectral.pwelch", m_pwelch_method_echo),
    "fft2_row_freq_shifted": ("signal.spectral.fft", m_fft2_row_freq_shifted),
    "fft2_1d_scale": ("signal.spectral.fft", m_fft2_1d_scale),
    "interp1_makima_as_pchip": ("interp.grid.interp1", m_interp1_makima_as_pchip),
    "spline_makima_slopes_perturbed": ("interp.grid.spline", m_spline_makima_slopes_perturbed),
}


def rewrite(line, op, f):
    try:
        msg = json.loads(line)
    except ValueError:
        return line
    res = msg.get("result") if isinstance(msg, dict) else None
    env = res.get("structuredContent") if isinstance(res, dict) else None
    if f is None:
        if isinstance(env, dict) and (env.get("operator") or {}).get("id") == op:
            for remedy in (env.get("error") or {}).get("remediation", []):
                if remedy["kind"] == "modify_input":
                    remedy["patch"] = [{"op": "remove", "path": "/missing"}]
                    return json.dumps(msg, ensure_ascii=False) + "\n"
        return line
    if not (isinstance(env, dict) and env.get("status") in ("ok", "ok_with_warnings") and (env.get("operator") or {}).get("id") == op):
        return line
    f(env["result"], env) if f.__code__.co_argcount == 2 else f(env["result"])
    oh = H.output_hash(env["result"])
    env["reproducibility"]["output_hash"] = oh
    fp = (env.get("receipt") or {}).get("fingerprint")
    if fp:
        fp["output_hash"] = oh
        fp["result"] = H.result_fingerprint(fp["request"], oh)
    for c in res.get("content", []):
        if c.get("type") == "text":
            try:
                if "status" in json.loads(c["text"]):
                    c["text"] = json.dumps(env, ensure_ascii=False)
            except (ValueError, TypeError):
                pass
    return json.dumps(msg, ensure_ascii=False) + "\n"


def main():
    for st in (sys.stdin, sys.stdout):
        st.reconfigure(encoding="utf-8")   # Windows: the console code page would mangle non-ASCII JSON
    op, f = MUTANTS[os.environ["AEOI_MUTANT"]]
    impl = os.environ.get("AEOI_IMPL", os.path.join(ROOT, "rust", "target", "release", "aeoi-mcp"))
    p = subprocess.Popen([impl], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8", bufsize=1)

    def pump_in():
        global _LAST_ARGS
        for line in sys.stdin:
            try:
                msg = json.loads(line)
                if isinstance(msg, dict) and msg.get("method") == "tools/call":
                    _LAST_ARGS = (msg.get("params") or {}).get("arguments")
            except ValueError:
                pass
            p.stdin.write(line); p.stdin.flush()
        p.stdin.close()
    threading.Thread(target=pump_in, daemon=True).start()
    for line in p.stdout:
        sys.stdout.write(rewrite(line, op, f)); sys.stdout.flush()


if __name__ == "__main__":
    main()
