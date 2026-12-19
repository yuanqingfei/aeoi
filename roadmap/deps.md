# 依赖图（按类别）

由 `roadmap/targets.py` 生成，不要手改。每张图是一个类别：蓝色圆角 = 已完成的 AEOI 算子（标 MATLAB 函数名），虚线圆角 = 它调用的别的类别的算子，方框 = 共享内核与求解流程（绿 = 已有，黄 = 待从算子中抽出，红 = 待新写），箭头从使用者指向被依赖者。内核之间的完整依赖见 [`deps.mmd`](deps.mmd)；未完成的目标见 [`layers.md`](layers.md)。

## 1. 控制

31 个算子（覆盖本类 36 / 36 个目标函数），用到 16 个内核。单独的文件：[`deps/1-control.mmd`](deps/1-control.mmd)

```mermaid
graph BT
  o_control_lti_convert(["tf / ss / zpk"]):::op
  o_control_lti_step(["step"]):::op
  o_control_lti_impulse(["impulse"]):::op
  o_control_lti_lsim(["lsim / initial"]):::op
  o_control_lti_bode(["bode"]):::op
  o_control_lti_nyquist(["nyquist"]):::op
  o_control_lti_nichols(["nichols"]):::op
  o_control_analysis_margin(["margin"]):::op
  o_control_analysis_rlocus(["rlocus"]):::op
  o_control_lti_poles_zeros(["pole / zero"]):::op
  o_control_lti_feedback(["feedback"]):::op
  o_control_lti_series(["series"]):::op
  o_control_lti_parallel(["parallel"]):::op
  o_control_lti_dcgain(["dcgain"]):::op
  o_control_lti_c2d(["c2d"]):::op
  o_control_lti_d2c(["d2c"]):::op
  o_control_lti_pade(["pade"]):::op
  o_control_lti_minreal(["minreal"]):::op
  o_control_lti_balreal(["balreal"]):::op
  o_control_analysis_ctrb_obsv(["ctrb/obsv"]):::op
  o_control_math_lyap(["lyap / dlyap"]):::op
  o_control_math_care(["care/icare"]):::op
  o_control_math_dare(["dare/idare"]):::op
  o_control_design_lqr(["lqr"]):::op
  o_control_design_dlqr(["dlqr"]):::op
  o_control_design_kalman(["kalman/lqe"]):::op
  o_control_design_place(["place"]):::op
  o_control_design_pid(["pid"]):::op
  o_control_lti_stepinfo(["stepinfo"]):::op
  o_control_design_pidtune(["pidtune"]):::op
  o_control_analysis_loopsens(["loopsens"]):::op
  sum["sum"]:::done
  dense["dense"]:::done
  cdense["cdense"]:::done
  svd["svd"]:::done
  schur["schur"]:::done
  eig["eig"]:::done
  poly["poly"]:::done
  expm["expm"]:::done
  logm["logm"]:::done
  lti["lti"]:::done
  lyap["lyap"]:::done
  riccati["riccati"]:::done
  arepipe["arepipe"]:::done
  freqresp["freqresp"]:::done
  frpipe["frpipe"]:::done
  timeresp["timeresp"]:::done
  o_control_lti_convert --> lti
  o_control_lti_step --> freqresp
  o_control_lti_step --> timeresp
  o_control_lti_impulse --> timeresp
  o_control_lti_lsim --> timeresp
  o_control_lti_bode --> freqresp
  o_control_lti_bode --> frpipe
  o_control_lti_nyquist --> frpipe
  o_control_lti_nyquist --> poly
  o_control_lti_nichols --> freqresp
  o_control_lti_nichols --> frpipe
  o_control_analysis_margin --> freqresp
  o_control_analysis_margin --> frpipe
  o_control_analysis_margin --> poly
  o_control_analysis_rlocus --> lti
  o_control_analysis_rlocus --> poly
  o_control_lti_poles_zeros --> freqresp
  o_control_lti_poles_zeros --> lti
  o_control_lti_feedback --> lti
  o_control_lti_series --> lti
  o_control_lti_parallel --> lti
  o_control_lti_dcgain --> freqresp
  o_control_lti_dcgain --> lti
  o_control_lti_c2d --> expm
  o_control_lti_c2d --> lti
  o_control_lti_d2c --> dense
  o_control_lti_d2c --> expm
  o_control_lti_d2c --> logm
  o_control_lti_d2c --> lti
  o_control_lti_pade --> dense
  o_control_lti_pade --> lti
  o_control_lti_minreal --> o_control_analysis_ctrb_obsv
  o_control_lti_minreal --> lti
  o_control_lti_minreal --> poly
  o_control_lti_minreal --> svd
  o_control_lti_balreal --> o_control_analysis_ctrb_obsv
  o_control_lti_balreal --> dense
  o_control_lti_balreal --> lyap
  o_control_lti_balreal --> schur
  o_control_lti_balreal --> svd
  o_control_analysis_ctrb_obsv --> svd
  o_control_math_lyap --> lyap
  o_control_math_care --> arepipe
  o_control_math_dare --> arepipe
  o_control_design_lqr --> arepipe
  o_control_design_dlqr --> arepipe
  o_control_design_kalman --> arepipe
  o_control_design_kalman --> dense
  o_control_design_place --> cdense
  o_control_design_place --> eig
  o_control_design_place --> svd
  o_control_design_pid --> lti
  o_control_lti_stepinfo --> o_control_lti_step
  o_control_design_pidtune --> o_control_analysis_margin
  o_control_design_pidtune --> o_control_design_pid
  o_control_analysis_loopsens --> o_control_analysis_margin
  o_control_analysis_loopsens --> o_control_lti_feedback
  o_control_analysis_loopsens --> o_control_lti_stepinfo
  o_control_analysis_loopsens --> frpipe
  dense --> sum
  cdense --> dense
  svd --> dense
  schur --> dense
  eig --> schur
  eig --> cdense
  poly --> eig
  poly --> sum
  expm --> dense
  logm --> schur
  logm --> expm
  lti --> poly
  lti --> eig
  lti --> dense
  lyap --> eig
  lyap --> cdense
  lyap --> sum
  riccati --> schur
  riccati --> svd
  riccati --> lyap
  riccati --> eig
  riccati --> sum
  arepipe --> riccati
  arepipe --> eig
  arepipe --> cdense
  arepipe --> dense
  freqresp --> lti
  freqresp --> cdense
  frpipe --> freqresp
  frpipe --> lti
  frpipe --> poly
  timeresp --> lti
  timeresp --> expm
  classDef op fill:#dbe9ff,stroke:#1f4e9c,color:#0b2a5b
  classDef opx fill:#eef3fb,stroke:#1f4e9c,stroke-dasharray:4 3,color:#0b2a5b
  classDef done fill:#d4edda,stroke:#2e7d32
  classDef extract fill:#fff3cd,stroke:#b8860b
  classDef new fill:#f8d7da,stroke:#b71c1c
  classDef later fill:#e2e3e5,stroke:#6c757d
```

## 2. 线性代数

19 个算子（覆盖本类 17 / 17 个目标函数），用到 9 个内核。单独的文件：[`deps/2-linalg.mmd`](deps/2-linalg.mmd)

```mermaid
graph BT
  o_linalg_system_solve(["mldivide/linsolve"]):::op
  o_linalg_decomp_eig(["eig"]):::op
  o_linalg_decomp_svd(["svd"]):::op
  o_linalg_decomp_lu(["lu"]):::op
  o_linalg_decomp_qr(["qr"]):::op
  o_linalg_decomp_chol(["chol"]):::op
  o_linalg_decomp_schur(["schur"]):::op
  o_linalg_matrix_inv(["inv"]):::op
  o_linalg_matrix_det(["det"]):::op
  o_linalg_matrix_norm(["norm/cond"]):::op
  o_linalg_matrix_cond(["norm/cond"]):::op
  o_linalg_subspace_rank(["rank"]):::op
  o_linalg_subspace_basis(["null/orth"]):::op
  o_linalg_matrix_pinv(["pinv"]):::op
  o_linalg_system_lstsq(["lsqminnorm"]):::op
  o_linalg_func_expm(["expm"]):::op
  o_linalg_decomp_geig(["eig(A,B)"]):::op
  o_linalg_func_sqrtm(["sqrtm/logm"]):::op
  o_linalg_func_logm(["sqrtm/logm"]):::op
  sum["sum"]:::done
  dense["dense"]:::done
  cdense["cdense"]:::done
  svd["svd"]:::done
  schur["schur"]:::done
  eig["eig"]:::done
  expm["expm"]:::done
  logm["logm"]:::done
  qz["qz"]:::done
  o_linalg_system_solve --> dense
  o_linalg_decomp_eig --> eig
  o_linalg_decomp_svd --> svd
  o_linalg_decomp_lu --> dense
  o_linalg_decomp_qr --> dense
  o_linalg_decomp_chol --> dense
  o_linalg_decomp_schur --> schur
  o_linalg_matrix_inv --> dense
  o_linalg_matrix_det --> dense
  o_linalg_matrix_norm --> dense
  o_linalg_matrix_norm --> svd
  o_linalg_matrix_cond --> dense
  o_linalg_matrix_cond --> svd
  o_linalg_subspace_rank --> svd
  o_linalg_subspace_basis --> svd
  o_linalg_matrix_pinv --> svd
  o_linalg_system_lstsq --> dense
  o_linalg_system_lstsq --> svd
  o_linalg_func_expm --> expm
  o_linalg_decomp_geig --> qz
  o_linalg_func_sqrtm --> logm
  o_linalg_func_logm --> logm
  dense --> sum
  cdense --> dense
  svd --> dense
  schur --> dense
  eig --> schur
  eig --> cdense
  expm --> dense
  logm --> schur
  logm --> expm
  classDef op fill:#dbe9ff,stroke:#1f4e9c,color:#0b2a5b
  classDef opx fill:#eef3fb,stroke:#1f4e9c,stroke-dasharray:4 3,color:#0b2a5b
  classDef done fill:#d4edda,stroke:#2e7d32
  classDef extract fill:#fff3cd,stroke:#b8860b
  classDef new fill:#f8d7da,stroke:#b71c1c
  classDef later fill:#e2e3e5,stroke:#6c757d
```

## 3. 信号

17 个算子（覆盖本类 18 / 18 个目标函数），用到 16 个内核。单独的文件：[`deps/3-signal.mmd`](deps/3-signal.mmd)

```mermaid
graph BT
  o_signal_spectral_fft(["fft/ifft / fft2/ifft2"]):::op
  o_signal_filter_filter(["filter"]):::op
  o_signal_design_butter(["butter"]):::op
  o_signal_design_cheby1(["cheby1/cheby2"]):::op
  o_signal_design_cheby2(["cheby1/cheby2"]):::op
  o_signal_filter_filtfilt(["filtfilt"]):::op
  o_signal_design_freqz(["freqz"]):::op
  o_signal_filter_conv(["conv"]):::op
  o_signal_spectral_xcorr(["xcorr"]):::op
  o_signal_spectral_pwelch(["pwelch / periodogram"]):::op
  o_signal_design_ellip(["ellip"]):::op
  o_signal_spectral_spectrogram(["spectrogram"]):::op
  o_signal_spectral_hilbert(["hilbert"]):::op
  o_signal_design_fir1(["fir1"]):::op
  o_signal_rate_resample(["resample"]):::op
  o_signal_rate_decimate(["decimate"]):::op
  o_signal_measure_findpeaks(["findpeaks"]):::op
  libm["libm"]:::done
  sum["sum"]:::done
  dense["dense"]:::done
  cdense["cdense"]:::done
  schur["schur"]:::done
  eig["eig"]:::done
  fft["fft"]:::done
  poly["poly"]:::done
  filter["filter"]:::done
  lti["lti"]:::done
  freqresp["freqresp"]:::done
  iir["iir"]:::done
  window["window"]:::done
  ellipfn["ellipfn"]:::done
  peaks["peaks"]:::done
  conv["conv"]:::done
  o_signal_spectral_fft --> fft
  o_signal_filter_filter --> filter
  o_signal_design_butter --> iir
  o_signal_design_cheby1 --> iir
  o_signal_design_cheby2 --> iir
  o_signal_filter_filtfilt --> filter
  o_signal_design_freqz --> freqresp
  o_signal_design_freqz --> poly
  o_signal_filter_conv --> conv
  o_signal_filter_conv --> sum
  o_signal_spectral_xcorr --> conv
  o_signal_spectral_xcorr --> sum
  o_signal_spectral_pwelch --> fft
  o_signal_spectral_pwelch --> window
  o_signal_design_ellip --> ellipfn
  o_signal_design_ellip --> iir
  o_signal_spectral_spectrogram --> fft
  o_signal_spectral_spectrogram --> window
  o_signal_spectral_hilbert --> fft
  o_signal_spectral_hilbert --> freqresp
  o_signal_design_fir1 --> window
  o_signal_rate_resample --> o_signal_design_fir1
  o_signal_rate_resample --> filter
  o_signal_rate_resample --> window
  o_signal_rate_decimate --> o_signal_filter_filtfilt
  o_signal_rate_decimate --> iir
  o_signal_measure_findpeaks --> peaks
  dense --> sum
  cdense --> dense
  schur --> dense
  eig --> schur
  eig --> cdense
  fft --> libm
  poly --> eig
  poly --> sum
  lti --> poly
  lti --> eig
  lti --> dense
  freqresp --> lti
  freqresp --> cdense
  iir --> poly
  iir --> ellipfn
  window --> libm
  ellipfn --> libm
  conv --> sum
  classDef op fill:#dbe9ff,stroke:#1f4e9c,color:#0b2a5b
  classDef opx fill:#eef3fb,stroke:#1f4e9c,stroke-dasharray:4 3,color:#0b2a5b
  classDef done fill:#d4edda,stroke:#2e7d32
  classDef extract fill:#fff3cd,stroke:#b8860b
  classDef new fill:#f8d7da,stroke:#b71c1c
  classDef later fill:#e2e3e5,stroke:#6c757d
```

## 4. 多项式、插值、拟合

10 个算子（覆盖本类 11 / 11 个目标函数），用到 13 个内核。单独的文件：[`deps/4-fit.mmd`](deps/4-fit.mmd)

```mermaid
graph BT
  o_fit_poly_polyfit(["polyfit"]):::op
  o_fit_poly_polyval(["polyval"]):::op
  o_fit_poly_roots(["roots"]):::op
  o_fit_poly_residue(["residue"]):::op
  o_fit_poly_deconv(["deconv"]):::op
  o_interp_grid_interp1(["interp1 / makima"]):::op
  o_interp_grid_spline(["makima / spline/pchip"]):::op
  o_interp_grid_interp2(["interp2"]):::op
  o_interp_scattered_griddata(["griddata"]):::op
  o_fit_nonlinear_lsqcurvefit(["lsqcurvefit"]):::op
  libm["libm"]:::done
  sum["sum"]:::done
  dense["dense"]:::done
  cdense["cdense"]:::done
  svd["svd"]:::done
  schur["schur"]:::done
  eig["eig"]:::done
  expr["expr"]:::done
  poly["poly"]:::done
  spline["spline"]:::done
  lsq["lsq"]:::done
  linreg["linreg"]:::done
  delaunay["delaunay"]:::done
  o_fit_poly_polyfit --> linreg
  o_fit_poly_polyval --> poly
  o_fit_poly_polyval --> sum
  o_fit_poly_roots --> poly
  o_fit_poly_residue --> poly
  o_fit_poly_deconv --> poly
  o_interp_grid_interp1 --> spline
  o_interp_grid_spline --> spline
  o_interp_grid_interp2 --> spline
  o_interp_scattered_griddata --> delaunay
  o_fit_nonlinear_lsqcurvefit --> expr
  o_fit_nonlinear_lsqcurvefit --> lsq
  dense --> sum
  cdense --> dense
  svd --> dense
  schur --> dense
  eig --> schur
  eig --> cdense
  expr --> libm
  poly --> eig
  poly --> sum
  spline --> dense
  lsq --> dense
  lsq --> svd
  linreg --> dense
  classDef op fill:#dbe9ff,stroke:#1f4e9c,color:#0b2a5b
  classDef opx fill:#eef3fb,stroke:#1f4e9c,stroke-dasharray:4 3,color:#0b2a5b
  classDef done fill:#d4edda,stroke:#2e7d32
  classDef extract fill:#fff3cd,stroke:#b8860b
  classDef new fill:#f8d7da,stroke:#b71c1c
  classDef later fill:#e2e3e5,stroke:#6c757d
```

## 5. 微积分与 ODE

7 个算子（覆盖本类 10 / 10 个目标函数），用到 11 个内核。单独的文件：[`deps/5-calculus-ode.mmd`](deps/5-calculus-ode.mmd)

```mermaid
graph BT
  o_ode_ivp_solve(["ode45 / ode23 / ode15s"]):::op
  o_calculus_quadrature_integral(["integral"]):::op
  o_calculus_quadrature_integral2(["integral2"]):::op
  o_calculus_quadrature_trapz(["trapz / cumtrapz"]):::op
  o_calculus_diff_gradient(["gradient"]):::op
  o_ode_bvp_solve(["bvp4c"]):::op
  o_pde_parabolic_pdepe(["pdepe"]):::op
  libm["libm"]:::done
  sum["sum"]:::done
  dense["dense"]:::done
  expr["expr"]:::done
  newton["newton"]:::done
  quad["quad"]:::done
  rk["rk"]:::done
  stiff["stiff"]:::done
  parabolic["parabolic"]:::done
  bvp["bvp"]:::done
  diff["diff"]:::done
  o_ode_ivp_solve --> expr
  o_ode_ivp_solve --> rk
  o_ode_ivp_solve --> stiff
  o_calculus_quadrature_integral --> expr
  o_calculus_quadrature_integral --> quad
  o_calculus_quadrature_integral2 --> expr
  o_calculus_quadrature_integral2 --> quad
  o_calculus_quadrature_trapz --> sum
  o_calculus_diff_gradient --> diff
  o_ode_bvp_solve --> bvp
  o_ode_bvp_solve --> expr
  o_pde_parabolic_pdepe --> expr
  o_pde_parabolic_pdepe --> parabolic
  o_pde_parabolic_pdepe --> stiff
  dense --> sum
  expr --> libm
  newton --> dense
  quad --> sum
  stiff --> dense
  stiff --> libm
  bvp --> newton
  bvp --> dense
  classDef op fill:#dbe9ff,stroke:#1f4e9c,color:#0b2a5b
  classDef opx fill:#eef3fb,stroke:#1f4e9c,stroke-dasharray:4 3,color:#0b2a5b
  classDef done fill:#d4edda,stroke:#2e7d32
  classDef extract fill:#fff3cd,stroke:#b8860b
  classDef new fill:#f8d7da,stroke:#b71c1c
  classDef later fill:#e2e3e5,stroke:#6c757d
```

## 6. 非线性方程与优化

11 个算子（覆盖本类 11 / 11 个目标函数），用到 12 个内核。单独的文件：[`deps/6-optim.mmd`](deps/6-optim.mmd)

```mermaid
graph BT
  o_nonlinear_root_fzero(["fzero"]):::op
  o_nonlinear_system_fsolve(["fsolve"]):::op
  o_optim_scalar_fminbnd(["fminbnd"]):::op
  o_optim_local_fminsearch(["fminsearch"]):::op
  o_optim_local_fminunc(["fminunc"]):::op
  o_optim_local_fmincon(["fmincon"]):::op
  o_optim_linear_linprog(["linprog"]):::op
  o_optim_linear_intlinprog(["intlinprog"]):::op
  o_optim_quadratic_quadprog(["quadprog"]):::op
  o_optim_lsq_lsqnonlin(["lsqnonlin"]):::op
  o_optim_lsq_lsqlin(["lsqlin"]):::op
  libm["libm"]:::done
  sum["sum"]:::done
  dense["dense"]:::done
  svd["svd"]:::done
  expr["expr"]:::done
  lp["lp"]:::done
  qp["qp"]:::done
  bracket["bracket"]:::done
  newton["newton"]:::done
  lsq["lsq"]:::done
  quasi["quasi"]:::done
  milp["milp"]:::done
  o_nonlinear_root_fzero --> bracket
  o_nonlinear_root_fzero --> expr
  o_nonlinear_system_fsolve --> expr
  o_nonlinear_system_fsolve --> newton
  o_optim_scalar_fminbnd --> bracket
  o_optim_scalar_fminbnd --> expr
  o_optim_local_fminsearch --> expr
  o_optim_local_fminunc --> expr
  o_optim_local_fminunc --> quasi
  o_optim_local_fmincon --> expr
  o_optim_local_fmincon --> qp
  o_optim_linear_linprog --> lp
  o_optim_linear_intlinprog --> milp
  o_optim_quadratic_quadprog --> qp
  o_optim_lsq_lsqnonlin --> expr
  o_optim_lsq_lsqnonlin --> lsq
  o_optim_lsq_lsqlin --> dense
  o_optim_lsq_lsqlin --> qp
  dense --> sum
  svd --> dense
  expr --> libm
  lp --> dense
  qp --> lp
  qp --> dense
  newton --> dense
  lsq --> dense
  lsq --> svd
  quasi --> dense
  milp --> lp
  classDef op fill:#dbe9ff,stroke:#1f4e9c,color:#0b2a5b
  classDef opx fill:#eef3fb,stroke:#1f4e9c,stroke-dasharray:4 3,color:#0b2a5b
  classDef done fill:#d4edda,stroke:#2e7d32
  classDef extract fill:#fff3cd,stroke:#b8860b
  classDef new fill:#f8d7da,stroke:#b71c1c
  classDef later fill:#e2e3e5,stroke:#6c757d
```

## 7. 统计

9 个算子（覆盖本类 12 / 12 个目标函数），用到 10 个内核。单独的文件：[`deps/7-stats.mmd`](deps/7-stats.mmd)

```mermaid
graph BT
  o_stats_describe_moments(["mean / std/var / skewness/kurtosis/mode"]):::op
  o_stats_describe_quantile(["median / quantile/prctile"]):::op
  o_stats_describe_cov(["cov/corrcoef"]):::op
  o_stats_describe_histcounts(["histcounts"]):::op
  o_stats_regression_regress(["regress"]):::op
  o_stats_multivariate_pca(["pca"]):::op
  o_stats_distribution_eval(["normpdf/normcdf/norminv/tcdf/tinv/chi2cdf/fcdf"]):::op
  o_stats_test_ttest(["ttest/ttest2"]):::op
  o_stats_regression_fitlm(["fitlm"]):::op
  sum["sum"]:::done
  dense["dense"]:::done
  cdense["cdense"]:::done
  svd["svd"]:::done
  schur["schur"]:::done
  eig["eig"]:::done
  bracket["bracket"]:::done
  linreg["linreg"]:::done
  dist["dist"]:::done
  stats["stats"]:::done
  o_stats_describe_moments --> stats
  o_stats_describe_quantile --> stats
  o_stats_describe_cov --> eig
  o_stats_describe_cov --> stats
  o_stats_describe_cov --> sum
  o_stats_describe_histcounts --> stats
  o_stats_regression_regress --> dist
  o_stats_regression_regress --> linreg
  o_stats_multivariate_pca --> stats
  o_stats_multivariate_pca --> svd
  o_stats_distribution_eval --> dist
  o_stats_test_ttest --> dist
  o_stats_test_ttest --> stats
  o_stats_regression_fitlm --> dist
  o_stats_regression_fitlm --> linreg
  o_stats_regression_fitlm --> sum
  dense --> sum
  cdense --> dense
  svd --> dense
  schur --> dense
  eig --> schur
  eig --> cdense
  linreg --> dense
  dist --> bracket
  stats --> sum
  classDef op fill:#dbe9ff,stroke:#1f4e9c,color:#0b2a5b
  classDef opx fill:#eef3fb,stroke:#1f4e9c,stroke-dasharray:4 3,color:#0b2a5b
  classDef done fill:#d4edda,stroke:#2e7d32
  classDef extract fill:#fff3cd,stroke:#b8860b
  classDef new fill:#f8d7da,stroke:#b71c1c
  classDef later fill:#e2e3e5,stroke:#6c757d
```
