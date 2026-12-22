# AEOI 跨实现一致性套件（v0.5）

算子运行器覆盖规范 9.4 的 CF-1 至 CF-11。[CF-12 绑定层套件](binding/README.md)独立运行并单独报告。标题里的 v0.5 是套件格式的版本，规范本身已到 v0.6.2-draft。

**状态（2026-12-21，规范 v0.6.2-draft）**

- 94 / 105 个算子（89.5%）有数值规则：
  - 控制：`lyap`、`poles_zeros`、`bode`、`step`、`convert`、`lqr`、`c2d`、`d2c`、`minreal`、`rlocus`、`lsim`（含 initial）、`nichols`、`pidtune`、`care`、`dare`、`kalman`、`dlqr`、`nyquist`、`dcgain`、`balreal`
  - 信号：`fft`、`butter`、`cheby1`、`cheby2`、`ellip`、`filter`、`filtfilt`、`freqz`、`resample`、`decimate`
  - 线性代数：`linalg.system.{solve, lstsq}`、`linalg.func.{expm, sqrtm, logm}`、`linalg.matrix.{inv, det, pinv, norm, cond}`、`linalg.subspace.{rank, basis}`、`linalg.decomp.{lu, qr, chol, eig, svd, schur, geig}`
  - 插值、拟合与多项式：`interp1`、`spline`、`interp2`、`griddata`、`polyfit`、`polyval`、`roots`、`residue`、`deconv`
  - 微积分与微分方程：`ode.bvp.solve`、`pde.parabolic.pdepe`、`ode.ivp.solve`（含 ode23、ode15s）、`integral`、`integral2`、`trapz`
  - 非线性方程与优化：`fzero`、`fsolve`、`linprog`、`intlinprog`、`quadprog`、`fmincon`、`fminsearch`、`fminunc`、`fminbnd`
  - 统计：`regress`、`fitlm`、`distribution.eval`、`ttest`、`pca`
  - 领域：`stats.doseresponse.bmd`（连续终点 BMDS 8 模型、LOF、AIC、BMD 与 profile BMDL/BMDU；规则在 `rules_bmd.py`）
- 参考实现（Rust）：5792 通过 / 0 失败 / 386 跳过（6178 例）。
- 变异测试：第二实现 8 种缺陷；参考实现 227 种改写。
- Python 第二实现：`lyap`；v0.4.19 只读规范写成的 `fft`、`linalg.system.solve`、`interp1`、`integral`；v0.4.21 第二轮的 `bode`、`step`、`convert`、`roots`；v0.4.25 第三轮的 `rank`、`pinv`、`qr`、`chol`、`det`；v0.4.35 第四轮的 `filtfilt`、`freqz`、`cheby1`、`cheby2`、`fminbnd`。后续增加 lstsq、care、dare、kalman、quadprog、nyquist；v0.7.0 第五轮补 `trapz`、`norm`、`conv`、`quantile`、`fzero`，覆盖此前空白的统计与非线性领域，共 30 个算子（v1.0 的目标线）。其中 step 仍为 0.3.0，未声明逐通道单位扩展。已实现范围内 2048 通过 / 0 失败。四轮共找出 100 处规范问题，见 `impls/python_scipy/SPEC_FINDINGS.md`。

## 内容

| 路径 | 作用 |
|---|---|
| `aeoi_conformance.py` | 运行器。只通过 MCP stdio 驱动被测实现（CF-3），用例直接读 `golden/`（CF-2） |
| `aeoi_hash.py` | 规范 3.7 / 4.3 R-3 / P-2 的独立重写（RFC 8785 JCS、数组摘要、请求指纹）。运行器用它重算指纹，不采信被测实现自报的值 |
| `rules_numeric.py` | 控制以外的 70 个算子：`fft`（规范 v0.4.7，含运行器从请求的 x 与返回的 X 独立重算 Parseval）；`ode.ivp.solve`（规范 v0.4.8：对照精确解而不是参考求解器的步长序列；运行器用精确解检查 `tolerance_consistent = true` 的声明是否属实）；`linalg.system.solve`（规范 v0.4.10：运行器用有理数精确重算后向误差，并检查 `backward_stable = true` 的声明是否属实）；`interp.grid.interp1`（规范 v0.4.10：节点处必须精确、范围外点数由运行器重数）；`fit.poly.polyfit`、`linalg.decomp.eig`、`linalg.decomp.svd`（规范 v0.4.11：特征向量、奇异向量不唯一，只比较不变量——特征值最近匹配、运行器从请求重算残差、正交性与规一化规则）；`butter`、`filter`（v0.4.12：零极点按集合对照精确构造，运行器从返回的 sos / zpk 重算截止点增益与 b/a 偏差，并从请求重算差分方程残差）；`fzero`、`fsolve`（v0.4.13：运行器用自己的表达式求值器重算残差与变号）；`linprog`、`quadprog`、`fmincon`、`fminsearch`、`fminbnd`（v0.4.14：对照独立核对过的最优点，运行器从请求重算可行性与乘子的 KKT 条件）；`integral`、`trapz`（v0.4.15：对照 50 位真值并核查误差估计是否覆盖真实误差，`trapz` 对照精确有理数求和）；v0.4.57 增加 `linalg.decomp.geig`（QZ 值、向量残差、alpha/beta、非有限分类）与 `stats.regression.fitlm`（系数、推断、R²/F、无截距约定）；v0.4.59 增加 `optim.linear.intlinprog`（LP 松弛下界、可行性、整数性、间隙公式、整数容差与 limit flag）；v0.4.60 增加 `fit.poly.deconv`（长度、`conv(v,q)+r−u`、精确真值、前导 0 警告）与 `fit.poly.residue`（极点顺序 / 分组、留数与直项真值、B/A 重建恒等式、`residues_resolved` 簇 flag）；v0.4.65 增加 `signal.rate.decimate`（y 对 scipy cheby1 + sosfiltfilt(padlen=24) 参考、长度 / 通道 / 滤波器描述回显）；v0.4.66 增加 `signal.design.ellip`（z/p/k 对 scipy、通带 / 导出阻带边缘上的增益、stopband_edge / transition_ratio、b/a 偏差与警告）；v0.5.1 给 `lsqnonlin` / `lsqcurvefit` 增加有界检查（投影 η^P、可行性与主动集、bounds_used 回显）；v0.5.2 改为列缩放 η_s，并独立核对 `lambda`、`x0_effective`/`p0_effective`、`W.VALIDATION.INITIAL_CLAMPED` 与缩放 KKT |
| `rules_control.py` | `poles_zeros`、`bode`、`step`、`lqr`、`c2d` 的数值规则（v0.2），`lsim`（规范 v0.4.5；v0.4.67 含 initial 的 u 省略 / time.n / time.t_final 用例）、`pidtune`（规范 v0.4.6，含运行器用返回的控制器重算 L(jωc)）、`convert`（规范 v0.4.21，运行器由请求重算被测结果与输入系统的响应差）；`lyap` 的规则在运行器里；`care`、`dare`、`kalman`（规范 v0.4.31：运行器由请求重算方程残差，核对增益与 X/P 一致、闭环或估计器稳定、`weight_psd`，以及离散 Kalman 的 M、Z）；`dlqr`（规范 v0.4.34，与 `dare` 同一组不变量）；`balreal`（规范 v0.4.62：g 对 golden、TL·TR=I、相似关系、分块、运行器由返回的 ss 重算稳定 Gramian；TL/TR 不唯一）；`minreal`（规范 v0.4.64：removed/tolerance/kind、响应、最小性、U 正交与相似关系、tf/zpk 对消参考）；`d2c`（规范 v0.4.64：方法/effective_ts、连续参考的响应/极点/D、tf/zpk 系数与根、连续极点映回离散极点）；`rlocus`（规范 v0.4.65：gains、roots 形状与逐列匹配、排序、重算特征残差）；`nichols`（规范 v0.4.67：w / magnitude_db / phase_deg / h 对 numpy golden、相位约定、零响应警告、critical_point）；E-11b：`lqr`、`dlqr`、`lyap`、`care`、`dare`、`kalman` 都检查 `residual_small` 已声明并报告，且报 true 时与运行器重算的残差（≤ 1e-8）一致 |
| `aeoi_grounding.py`、`tests/test_grounding.py` | F-5(c) 来源核对的 Python 第二实现（SI 词头与数组按元素引用；含 AV_03 用例）。不属于算子实现（CF-12） |
| `impls/python_scipy/` | 第二实现：Python + numpy/scipy，线级（MCP stdio）。`server.py` 提供 30 个工具；共享层 `aeoi_common.py`（信封、收据、指纹、method_policy、数组编码）、表达式语言 `aeoi_expr.py`、LTI 表示 `aeoi_lti.py`、自写数值内核 `aeoi_kernels.py`、数字滤波层 `aeoi_iir.py`、每个算子一个 `op_*.py`；`SPEC_FINDINGS.md` 是只读规范时发现的问题及处理结果 |
| `tests/test_runner_catches_mutants.py` | 证明规则既不太松也不太严：对第二实现注入 8 种缺陷，再经 `proxy_mutant.py` 对参考实现做 227 种改写（v0.4.8 加了 `ode_y_wrong`、`ode_states_reordered`、`ode_overclaims`；v0.4.10 加了 `linsolve_x_wrong`、`linsolve_overclaims`、`interp1_one_ulp`、`interp1_count_wrong`；v0.4.11 加了 `polyfit_coef_wrong`、`polyfit_mu_wrong`、`eig_vectors_swapped`、`eig_pair_order`、`eig_value_wrong`、`svd_u_sign_only`、`svd_both_signs`；v0.4.12 加了 `butter_pole_wrong`、`butter_warning_dropped`、`filter_y_wrong`、`filter_state_dropped`；v0.4.13 加了 `fzero_x_wrong`、`fzero_warning_dropped`、`fsolve_x_wrong`、`fsolve_residual_zeroed`；v0.4.14 加了 `linprog_lambda_sign`、`fmincon_x_wrong`、`fmincon_lambda_dropped`、`fminsearch_x_shifted`；v0.4.15 加了 `integral_value_wrong`、`integral_error_understated`、`trapz_value_ulps`；v0.4.55 加了 `sqrtm_X_transposed`、`sqrtm_branch_conjugate`、`logm_L_scaled`、`logm_branch_conjugate`；v0.4.57 加了 `geig_value_wrong`、`geig_vectors_swapped`、`geig_beta_negative`、`fitlm_b_wrong`、`fitlm_se_wrong`、`fitlm_r2_wrong`；v0.4.58 加了 `geig_pair_flipped`；v0.4.59 加了 `intlinprog_fval_wrong`、`intlinprog_x_infeasible`、`intlinprog_overclaim`；v0.4.60 加了 `deconv_q_wrong`、`deconv_r_wrong`、`residue_r_wrong`、`residue_p_wrong`、`residue_k_wrong`、`residue_overclaim`；v0.4.62 加了 `balreal_g_wrong`、`balreal_TL_wrong`、`balreal_unbalanced`；v0.4.63 加了 `residue_small_r_wrong`；v0.4.64 加了 `minreal_removed_wrong`、`minreal_U_wrong`、`minreal_system_wrong`、`d2c_A_wrong`、`d2c_method_wrong`、`d2c_tf_num_wrong`；v0.4.65 加了 `rlocus_gains_wrong`、`rlocus_roots_wrong`、`decimate_y_wrong`、`decimate_r_wrong`、`decimate_filter_order_wrong`；v0.4.66 加了 `ellip_z_wrong`、`ellip_k_wrong`、`ellip_stopband_wrong`、`ellip_transition_wrong`；v0.4.67 加了 `nichols_mag_wrong`、`nichols_phase_wrong`、`nichols_h_wrong`、`nichols_critical_wrong`；v0.5.1 加了 `lsqnonlin_active_wrong`、`lsqnonlin_bounds_wrong`、`lsqcurvefit_active_wrong`、`lsqcurvefit_bounds_wrong`；v0.5.2 加了 `lsqnonlin_lambda_wrong`、`lsqnonlin_x0_effective_wrong`、`lsqcurvefit_lambda_wrong`、`lsqcurvefit_p0_effective_wrong`；v0.5.3 加了 `bmd_selected_wrong`、`bmd_bmd_wrong`、`bmd_bmdl_wrong`、`bmd_lof_wrong`、`bmd_aic_wrong`；v0.5.4 加了 `bmd_bmdl_fixed_target`），错误答案（含相位整体加 360°）必须失败，等价答案（换极点顺序、相似变换、tf 分子分母同乘常数）必须通过 |
| `tests/proxy_mutant.py` | 包住参考实现的 MCP 代理，按 `$AEOI_MUTANT` 改写一个算子的结果并重算 `output_hash` |

## 运行

依赖：Python ≥ 3.10、`numpy`、`scipy`、`jsonschema`（≥ 4.18，含 `referencing`）。在仓库根目录执行：

```
python3 conformance/aeoi_conformance.py run --impl "python3 conformance/impls/python_scipy/server.py" \
    --operators control.math.lyap --report report.json
python3 conformance/aeoi_conformance.py run --impl rust/target/release/aeoi-mcp --report ref.json   # 参考实现，先 cargo build --release -p aeoi-mcp
python3 conformance/tests/test_runner_catches_mutants.py
```

`--impl` 是启动被测实现的命令（它必须在 stdin/stdout 上说 MCP，参考实现是 `rust/target/release/aeoi-mcp`）。退出码 0 = 没有失败用例。报告格式见 CF-11。

## 套件升级与报告迁移

- 运行 `python3 -I conformance/tests/test_suite_identity.py` 校验全库。增加算子、升级契约或增加参考目录时，按 V-3a 核对兼容性，再更新 `reference_versions.json` 的 version 和 stores，以及 parity.yaml 的 golden_store。新目录每行使用 `golden_store: "golden/<engine>/<op>/<ver>/*.json"`。运行器只核对该声明，数值规则由 Python 执行。
- 套件 0.5.0 对 JSON 使用 Python json.dumps（sort_keys=True、ensure_ascii=False、allow_nan=False、紧凑分隔符），UTF-8 后取完整 SHA-256。原始 ID 以引擎、算子、版本、族为前缀，摘要覆盖整个文件对象。重排键或改缩进保持 ID。派生摘要输入为 [组名, 父 ID, ...参数]。旧报告的 12 字符文件名前缀可能冲突，须按原请求与参考值重新确认偏差。仅传入当前筛选范围的原始 ID，拒绝未知、重复和旧 ID。
- 数据摘要绑定相对路径与 ID。规则摘要含本目录顶层 Python 源码、所选算子 parity.yaml 和版本登记，文本统一换行。schema 摘要含公共 JSON 和所选算子的 manifest、输入、输出 schema。suite_hash 对三个带名称的摘要与 suite_version 组成的对象取摘要。偏差按 ID 映射另算 deviations_hash。对比报告时同时核对筛选范围、偏差、实现版本与跳过项。
- 参考目录记录于 engine，具体方法见 reference_engine 与 by_engine。报告区分 reference_version、contract_version、operator_version。跨实现版本不同时在 notes 标出，不据此推断语义兼容。

## 运行器检查什么

每个用例：isError 与 `status` 一致（C-1）；信封通过 envelope schema；结果通过 manifest 的 output schema；出现的 `E.`/`W.` 码都在 manifest 里声明；预期错误码精确匹配、预期警告出现；`fingerprint.request` 与 `input_hash` 等于运行器重算值（CF-4）；`output_hash` 是所返回结果的哈希；收据的方法 id 在 manifest 登记的集合里；收据 `claim` 等于运行器按 E-11/E-12 重新推出的值；声明了 `bitwise`/`platform_bitwise`/`seeded` 的算子，同一请求运行两次 `output_hash` 相同（P-7）。

数值比较：只有 `RULES` 里的算子有规则，每条规则的公式写在该算子 `parity.yaml` 的 `conformance_compare` 里（`lyap` 写在 `compare`）。**没有规则的算子，成功用例记为 `skip`**，它们的错误码与预期警告仍会检查。共同约定（CF-6）：

- 容差类取自套件（`parity.yaml`），不取被测实现 manifest 里自报的 `tolerance_class`；
- κ 只由运行器从参考请求或参考值算出；被测实现报告的 `trust.error_estimate`、`trust.condition`、`trust.derived` 一概不用。参考实现自己的 parity 测试（`cargo test`）对 `bode` 近极点用例与病态 `lqr` 用自报误差估计放宽，套件改用运行器算的 κ，实测参考实现照样全部通过；
- 无序量按集合匹配（V-5）；`c2d` 返回的状态空间实现只比较不变量（单位圆上若干点的传递函数值、极点、D），返回 tf 时分子分母先除以 den[0]；
- `lqr` 另由运行器用返回的 S、K 独立复核 CARE 残差、K 与 S 的一致性、S 对称、A − BK 稳定（CF-8 推荐项）；残差按各项大小归一，不对 R 求逆，所以 cond(R) 到 1e12 也不会因运行器自身的舍入误判；
- 第 0 章的列主序检查：错误展平的请求在所有数值检查里的最大“偏差/容差”> 1e3 才算查出。单看一个字段可能看不出：eig(Aᵀ) = eig(A)，极点不动，零点与 DC 增益会动。

默认值用例（v0.3，规范 9.4 CF-2）：运行器从成功的 golden 用例派生“省略默认值”与“写出默认值”的变体（默认值取自套件的 `examples/<op>/input.schema.json`，不取被测实现的 manifest；每个算子、字段、方向至多 3 个），结果必须与原请求逐位相同。写出的字段在该模式下不适用（F-8 的 `OPTION_CONFLICT` 点名该字段）时跳过。

### CF-9 与 CF-10

- 默认全量选择包括 21 个由契约直接推出的领域反例。指定 `--engines` 只选择对应存储目录。每个 `modify_input` 补丁独立回放，`replays` 区分成功、通过输入校验但出现新数学错误、回放失败。通过与预期错误码匹配的测试才计入 `error_coverage.observed`。领域例外见 `domain_cases.py`，需要理由，出现新缺口或例外过期时 CI 失败。
- 对注册表的每个算子和方法执行全部原始用例及领域反例。缺省执行和强制 `require` 走相同数值规则，另检查策略回显、所用方法和后端例程。未登记方法必须明确拒绝并给出可用方法，多个方法时再构造无解的后端约束。协议不支持策略的旧实现仅返回 schema 错误无法证明 CF-10 合规。
- `method_coverage` 单列强制执行结果。计数中的 skip 包含缺少数值规则的成功输入。使用规则的参考实现不根据自报误差放宽跨实现验收。

### 更新追踪矩阵

1. 用 `python3 -I scripts/trace_requirements.py --list` 查看当前 ID、文本摘要、位置和要求。复核 `conformance/requirements.tsv` 的新增、删除及改写项，逐项选择 `auto`（文件路径#检查标记）、`manual`（人工步骤）、`na`（不适用理由）或 `gap`（具体缺口）。按原文审查同一段内的每次出现。
2. 运行 `python3 -I scripts/trace_requirements.py --write` 生成[验证覆盖报告](../reports/verification.md)和[错误触发清单](../reports/error-coverage.tsv)。生成器不会自动批准新条款。
3. CI 的示例校验调用 `--check`。完整 Rust 一致性运行后，变异测试入口执行 `--run-report conformance-report.json`，检查套件指纹、每个预期错误是否真正触发，以及方法和用例是否逐一配对。

## 组合扩展验收

`python3 -I conformance/tests/test_composition.py` 通过 MCP 独立检查 §4.4。需要先构建 rust/target/release/aeoi-mcp。测试对照 SciPy 连续 Riccati 解和增广矩阵指数，用 Python 重算来源指纹，检查粗网格拦截、边界复核及重放不匹配。CI 随变异测试执行。此扩展单独验收，不计入单算子用例数。Python 第二实现目前仅提供单算子。

## 结果

参考实现：`rust/target/release/aeoi-mcp`，规范 v0.6.2-draft，x86_64-linux 上 5792 通过 / 0 失败 / 386 跳过，共 6178 个用例。

- 1734 个来自 `golden/python-control`，参考值出自 python-control、NumPy、SciPy 或 mpmath。
- 1068 个来自 `golden/mpmath`，具体参考方法见各算子的 parity.yaml。
- 21 个来自领域契约，2823 个强制方法变体、427 个默认值变体、105 个方法拒绝用例由运行器派生。

94 个算子有数值规则。下表按算子列出历史用例数，当前结果以全量报告为准。

| 算子 | 通过 | 算子 | 通过 |
|---|---|---|---|
| `control.lti.bode` | 103 | `interp.grid.interp1` | 67 |
| `control.lti.step` | 89 | `signal.spectral.fft` | 62（mpmath 8） |
| `control.design.lqr` | 88（mpmath 16） | `ode.ivp.solve` | 43（含 ode23 9 个，v0.4.47） |
| `control.lti.poles_zeros` | 47 | `signal.design.butter` | 33 |
| `control.lti.c2d` | 47 | `linalg.system.solve` | 30 |
| `control.math.lyap` | 43（mpmath 12） | `linalg.decomp.eig` | 28 |
| `control.lti.lsim` | 47（v0.4.67 含 initial） | `fit.poly.polyfit` | 24 |
| `control.design.pidtune` | 33 | `signal.filter.filter` | 24 |
| `nonlinear.root.fzero` | 24 | `linalg.decomp.svd` | 20 |
| `calculus.quadrature.integral` | 19 | `nonlinear.system.fsolve` | 18 |
| `optim.linear.linprog` | 16 | `optim.local.fmincon` | 13 |
| `calculus.quadrature.trapz` | 12 | `optim.local.fminsearch` | 10 |
| `fit.poly.polyval` | 20 | `fit.poly.roots` | 20 |
| `control.lti.convert` | 76 | `linalg.matrix.inv` | 23（mpmath） |
| `linalg.matrix.det` | 18（mpmath） | `linalg.subspace.rank` | 14（mpmath） |
| `linalg.subspace.basis` | 13（mpmath） | `linalg.matrix.pinv` | 12（mpmath） |
| `linalg.matrix.norm` | 16（mpmath） | `linalg.matrix.cond` | 10（mpmath） |
| `linalg.decomp.lu` | 10（mpmath） | `linalg.decomp.qr` | 9（mpmath） |
| `linalg.decomp.chol` | 7（mpmath） | `optim.quadratic.quadprog` | 7（mpmath） |
| `optim.scalar.fminbnd` | 9（mpmath） | `control.math.care` | 31（v0.4.31） |
| `control.math.dare` | 30（v0.4.31） | `control.design.kalman` | 41（v0.4.31） |
| `signal.filter.filtfilt` | 15（mpmath） | `signal.design.freqz` | 14（mpmath） |
| `signal.design.cheby1` | 23（mpmath） | `signal.design.cheby2` | 23（mpmath） |
| `control.design.dlqr` | 25（v0.4.34） | `control.lti.nyquist` | 48（v0.4.36） |
| `control.lti.dcgain` | 37（mpmath，v0.4.36） | `linalg.func.expm` | 23（v0.4.38） |
| `linalg.decomp.schur` | 22（v0.4.38） | `linalg.system.lstsq` | 23（v0.4.38） |
| `calculus.diff.gradient` | 23（mpmath，v0.4.43） | `signal.measure.findpeaks` | 32（mpmath，v0.4.43） |
| `signal.filter.conv` | 19（mpmath，v0.4.44） | `signal.spectral.xcorr` | 23（mpmath，v0.4.44） |
| `signal.spectral.spectrogram` | 12（mpmath，v0.4.45） | `signal.spectral.hilbert` | 12（mpmath，v0.4.45） |
| `stats.describe.cov` | 18（mpmath，v0.4.46） | `stats.describe.histcounts` | 19（mpmath，v0.4.46） |
| `calculus.quadrature.integral2` | 17（mpmath，v0.4.47） | `interp.grid.spline` | 35（v0.4.48；makima v0.4.53） |
| `interp.grid.interp2` | 28（v0.4.48） | `stats.regression.regress` | 18（mpmath，v0.4.50） |
| `optim.local.fminunc` | 14（mpmath，v0.4.50） | `stats.distribution.eval` | 44（mpmath，v0.4.51） |
| `stats.test.ttest` | 23（mpmath，v0.4.51） | `signal.rate.resample` | 19（mpmath，v0.4.54） |
| `stats.multivariate.pca` | 16（mpmath，v0.4.54） | | |
| `linalg.func.sqrtm` | 28（mpmath，v0.4.55；4 例 v0.4.56） | `linalg.func.logm` | 29（mpmath，v0.4.55；4 例 v0.4.56；1 例 v0.4.68） |
| `linalg.decomp.geig` | 38（mpmath，v0.4.57；v0.4.58 +2） | `stats.regression.fitlm` | 23（mpmath，v0.4.57） |
| `optim.linear.intlinprog` | 44（python-control，v0.4.59；v0.4.63 空 intcon +1） | | |
| `fit.poly.residue` | 32（python-control，v0.4.60；v0.4.61 +2；v0.4.63 重复极点按数值比较，+1 近重根） | `fit.poly.deconv` | 29（python-control，v0.4.60） |
| `control.lti.balreal` | 26（python-control，v0.4.62；20 成功 + 6 错误，2 例 v0.4.68） | | |
| `control.lti.minreal` | 35（numpy，v0.4.64；30 成功 + 5 错误，2 例 v0.4.68） | | |
| `control.lti.d2c` | 34（scipy，v0.4.64；25 成功 + 9 错误，2 例 v0.4.68） | | |
| `control.analysis.rlocus` | 19（numpy，v0.4.65；13 成功 + 6 错误） | | |
| `signal.rate.decimate` | 17（scipy，v0.4.65；11 成功 + 6 错误） | | |
| `signal.design.ellip` | 25（scipy，v0.4.66；16 成功 + 9 错误） | | |
| `control.lti.nichols` | 21（numpy，v0.4.67；15 成功 + 6 错误） | | |

跳过的 204 个用例，是其余 11 个算子的 golden 成功用例，以及少数只对某种模式适用的默认值用例（F-8，例如 PID 的 `Ti`/`Td`、离散系统上的 `interpolation`）。没有数值规则的算子，错误码、警告、指纹、收据照样检查。

第二实现（Python，`impls/python_scipy/`）覆盖 25 个算子。全库运行 1837 通过、0 失败、1959 跳过，其中 1956 个用例未实现对应算子，另 3 个是 F-8 模式冲突。跨实现比较时同时查看 notes 中的版本差异。

- `fft`、`linalg.system.solve`、`interp1`、`integral` 是 v0.4.19 由一个只读规范的子 agent 写的：它不能看 Rust 代码、golden 生成脚本和本套件的规则文件，manifest 也是自己写的。FFT 是自写的混合基加 Bluestein，没有用 numpy 的 pocketfft；线性方程组是自写的 LU 与 Householder QR，残差用正确舍入内积；积分用自写的表达式解析器与 Gauss–Kronrod。按 CF-11 的机械判定，这四个算子的通过都算独立通过。
- `bode`、`step`、`convert`、`roots` 是 v0.4.21 第二轮，条件相同：共享层 `aeoi_lti.py`，数值内核自写（Parlett–Reinsch 平衡、Householder Hessenberg、Francis 双位移 QR、Padé 缩放平方 expm），结果路径上没有 python-control、scipy.signal、numpy.roots 或 LAPACK 特征值。第一次运行就全部通过，但其中两处靠的是 profile 正文以外的东西（step 的指标细节、convert 的 MIMO 警告），已写回 profile（ST-6、CV-3）。
- `lyap` 是 v0.2 时的第一版：数值用 scipy 的 Bartels–Stewart，与 python-control 同族，所以它的 31 个 python-control 用例算同源，只能说明套件可移植；mpmath 的 12 个用例是独立的。它的 manifest 仍是从参考 manifest 改写的。

## 已知限制

- 94 个算子有数值规则；其余 11 个算子（`ctrb_obsv`、`margin`、`impulse`、`place`、`series`、`parallel`、`feedback`、`pid`、`stepinfo`、`pade`、`loopsens`）的成功用例是 `skip`。
- 25 个算子有第二实现检验。其余 80 个算子仍需独立实现验证。
- 哈希只支持 `json` 编码的稠密数组；`b64` / `ref` / 稀疏数组的请求不重算指纹。
- 当前参考实现每个算子登记一个方法。替代方法和无解约束由双方法测试夹具覆盖。
- 第二实现里 `lyap` 的 manifest 复用参考实现的 manifest，只替换了方法、后端、构建与精度等级，不是在“只看规范”的条件下写出来的；其余 13 个是自己写的。
- E-11a（profile 点名的后置条件是最小集合）还没有机械检查。

## 用这个套件发现的规范问题

1. ~~已解决（规范 v0.4.1，3.9 J-1）：所有 schema 改为标准引用，运行器不再改写，遇到无法解析的引用判失败。~~ 原问题：输出（和输入）schema 里的引用写成 `aeoi://schemas/common/0.4/Matrix`，按标准 JSON Schema 解析不了（应为 `…/0.3#/$defs/Matrix`），3.9 也没有说明这种约定。运行器自己改写后才能校验。
2. ~~已解决（规范 v0.4.4，10.10）：Q 可以不对称，按原样求解，不得对称化 Q；`lyap` 不声明 `W.VALIDATION.SYMMETRIZED`。~~ 原问题：`lyap`：input schema 把 Q 描述为“对称”，算法说明却写“Q 非对称也可解”；`W.VALIDATION.SYMMETRIZED` 在 manifest 里声明了，但没有规定什么时候发。第二实现第一版就是因为把非对称 Q 对称化而在 4 个用例上失败。
3. ~~已解决（规范 v0.4.4，CF-2）：运行器派生默认值用例，变异 `wrong_default` 必须失败。~~ 原问题：`lyap` 的 `type` 有默认值 `continuous`，golden 里没有一个用例省略它，所以套件不检验默认值。第二实现第一版因此把它当必填也没被发现（读 input schema 时才发现）。
4. ~~已解决（规范 v0.4.3，12.1 第 22 项）：相位改为在 10.x 规定的分支上比较，不取模；只在参考值距分支边界 1e-6° 以内时取模。变异测试 `bode_phase_360` 必须失败。~~ 原问题：`bode` 的 `parity.yaml` 按“模 360”比较相位，分支约定不被检验。
5. ~~已解决（规范 v0.4.3，12.1 第 23 项）：1e-12 是参考实现自己的精度目标（它做精化，实测 ≤ 7e-15），不是一致性门槛；一致性对所有引擎用同一个 κ 缩放容差，`lqr` 的 mpmath 分支也改成这样。标准 SciPy 在 `lyap` κ ≈ 1.6e8 时误差 7.5e-9、在 `lqr` cond(R) = 1e11 时 3.7e-9，属于后向稳定算法的正常表现；超出容差的个别用例走 CF-7 的 `known_deviations`。~~ 原问题：`lyap` 的 mpmath 用例 `parity.yaml` 写 1e-12，规则用 T2 × max(1, κ/100)。
6. （v0.2 规则发现）CF-6 说每个顶层字段默认按 `rel_fro` 比较，而 `bode`（dB 与度的绝对差）、`step`（相对 max|y_ref| 的最大差）在 `parity.yaml` 里另有写法；规则按 `parity.yaml`。规范 v0.4.2 已写明以 `parity.yaml` 为准。
7. （v0.3 发现）省略与写出默认值的请求，`fingerprint.request` 不同（H-1 按原样哈希），套件只比较结果。见规范 12.1 第 24 项。
