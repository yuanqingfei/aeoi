---
name: aeoi-engineering-compute
description: 做工程数值计算（控制、信号处理、线性代数、优化、拟合、积分、ODE、统计，或任何 MATLAB 函数式的计算）时，用 AEOI MCP 工具来算，并按结果里的可信度信息作答。
---

# 用 AEOI 工具做工程计算

AEOI 是一个 MCP 服务器（Claude Desktop 扩展 `aeoi.mcpb`，或 `aeoi-mcp` 二进制）。它提供 105 个工程算子，每个算子覆盖一个或几个 MATLAB 函数。每次调用都返回一个“信封”：结果、误差估计、后置条件检查、可复现的收据。

**原则：数值结果由工具算出，不要心算或凭记忆给。** 回答时要说清结果有多可信：误差估计、警告、哪些字段不可依赖。

## 工具名与调用

- MCP 工具名就是算子 id 把点换成下划线，例如 `control.lti.bode` → `control_lti_bode`。工具名可能带服务器前缀，比如 `…AEOI_engineering_operators__control_lti_bode`。
- 每个工具的 inputSchema 都很严格（`additionalProperties: false`）。拿不准时先看工具的 schema，不要猜字段名。
- 工具列表里没有某个算子，说明装的版本较旧（v0.4.9 只有 19 个算子）。请用户从 https://github.com/yuanqingfei/aeoi/releases 安装最新的 `aeoi.mcpb`。
- 另有 `aeoi_verify`：给它原调用的 `operator`、`arguments` 和返回的 `envelope`，它重新运行一次并比较。返回 `bitwise_match` / `tolerance_match` 表示一致，`mismatch` 表示不一致，`result_tampered` 表示信封里的结果被改过。

## 数据怎么写

- **数组与矩阵**：`{"dtype": "f64", "shape": [m, n], "data": [...]}`，data 按 **row-major** 展平。MATLAB 是列优先，抄 MATLAB 矩阵时要按行写。向量用 `shape: [n]`。
- **复数**：`[re, im]`。**非有限值**：字符串 `"NaN"`、`"Inf"`、`"-Inf"`。
- **LTI 系统**（`system`、`plant`、`controller`、`sensor`、`sys1`、`sys2` 都用这个格式）：
  - `{"kind": "tf", "num": [...], "den": [...], "ts": 0}`：系数按降幂排列。
  - `{"kind": "ss", "A": M, "B": M, "C": M, "D": M, "ts": 0}`
  - `{"kind": "zpk", "z": [[re, im], …], "p": [...], "k": 1.0, "ts": 0}`：复数必须共轭成对。
  - `ts = 0` 表示连续系统，`ts > 0` 表示采样周期为 ts 秒的离散系统。
  - **上一个工具返回的 `result.system` 要原样传给下一个工具**，不要手抄或改写系数。
- **多项式**：系数从最高次到常数项，与 MATLAB 相同。
- **频率网格**（bode、nyquist）：`{"mode": "logspace", "min": 0.01, "max": 100, "n": 200, "unit": "rad/s"}` 或 `{"mode": "explicit", "values": [...], "unit": "Hz"}`。unit 必须与用户给的单位一致。
- **时间网格**（step、impulse、stepinfo）：`{"mode": "uniform", "t_final": 10, "dt": 0.01, "unit": "s"}`。
- **函数用表达式语言写成字符串**（ODE 右端、fzero、fsolve、integral、各类优化目标、拟合模型）：
  - 运算 `+ - * / ^`。乘方只能写 `^`，不能写 `**` 或 `.^`。`-x^2` 的意思是 `-(x^2)`。
  - 函数有 `sin cos tan asin acos atan sinh cosh tanh exp log log10 sqrt abs atan2(y,x) hypot min max sign`，常量只有 `pi`。`log` 是自然对数。
  - 变量和参数要在请求里用名字声明（`states`、`unknowns`、`variable`、`params`），名字区分大小写，只能用 ASCII 字符。
  - 例子：`{"states": ["x", "v"], "rhs": ["v", "-k*x - c*v"], "params": {"k": 4, "c": 0.4}, "initial": {"x": 1, "v": 0}, "t_span": [0, 15]}`

## 读结果

- `status` 有三种：`ok`、`ok_with_warnings`、`error`。**有警告时必须向用户说明。**
- `trust`：
  - `error_estimate`：要看它的 `basis`，写着“非严格上界”就只是估计。
  - `condition`：条件数等。
  - `residual`：残差。
  - `checks`：后置条件检查的结果。
- `receipt.evidence`：
  - `claim` 有四档：`verified` > `spot_checked` > `unverified` / `unchecked`。
  - `unreliable` 列出**不可依赖的结果字段**，以 JSON Pointer 给出（如 `/X`）。这些字段的数值不能当作可靠答案报给用户，只能说“算出来了但不可靠”，并解释原因。
- 收到 `W.EVIDENCE.POSTCONDITION_FAILED` 时，说明结果没有通过验证。
- **需要保证精度时**，给 solve、lstsq、inv、eig、svd、roots、poles_zeros 加 `target_relative_error`（v0.8.0 起），再看 `trust.error_estimate.accuracy_assessment.verdict`：
  - `satisfied`：达标，但仍要看警告和 `unreliable`。
  - `violated`：已证明超标，不要采用该字段。
  - `inconclusive`：证据不足，要独立复核，不能说成达标。
- **稳定性**：把 `stable` 或 `trust.checks.asymptotically_stable` 与 `trust.condition.stability.proved` 一起看。`proved` 为 false 时不要下稳定性结论。
- **多步计算用 `aeoi_compose`**，不要手抄上一步的数。先看顶层 `status`、`effective_claim` 和 `notices`。`accuracy_violated` 表示源步骤没达到精度目标，计划已停止；不要删掉目标重跑来绕过它。
- 返回错误时：
  - 读 `error.code`、`message`、`agent_hint`、`details.path`。
  - `remediation` 里的 `modify_input` 带有 JSON Patch。补丁只要不改变物理含义（`requires_user_confirmation: false`），就可以直接应用后重试；要求用户确认的补丁先问用户。
  - `E.DOMAIN.*` 表示问题本身不成立，比如无解、不稳定、不可控，调参数没有用，要向用户说明。
  - `E.NUMERICAL.*` 表示换一种数值处理可能会成功。
  - `E.VALIDATION.OPTION_CONFLICT` 表示请求里有互斥的选项，删掉其中一个即可。

## 常见陷阱（与 MATLAB / numpy 的差别）

- **缺省值与 MATLAB 不同的地方，结果里都会回显出来。** 回答时说明用了哪个约定。
- 有些参数故意不给缺省值，必须显式写出：
  - trapz、gradient 要给 `x` 或 `dx`（MATLAB 缺省步长是 1）；
  - pade 的 `delay` 和 `order`；
  - 滤波器的截止频率；
  - interp1、spline、interp2 超出数据范围时缺省报错，要显式选择 `nan`、`clamp` 或 `extrapolate`（MATLAB interp2 缺省给 NaN）。
  - interp2 的 v 是 meshgrid 布局 [len(y), len(x)]（行对应 y）；scipy / ndgrid 的 [nx, ny] 要先转置。
  - spline 的端点斜率写成 `end_slopes = [s0, sn]`，不要像 MATLAB 那样把它们拼进 y。
- 求解精度：
  - integral 缺省容差 rel 1e-10、abs 1e-12，比 MATLAB 严；integral2 缺省同 MATLAB（rel 1e-6、abs 1e-10）。
  - ode23 在同样的 rtol 下全局误差比 ode45 大得多；看 `trust.checks.tolerance_consistent`，为 false 时收紧容差或改用 ode45。
  - fminsearch、fminbnd 的缺省容差与 MATLAB 相同（1e-4），结果只在这个分辨率下准确。
  - fminunc 的缺省梯度阈值是相对的（1e-6·max(1, ‖∇f(x0)‖∞)），x 通常只准到 1e-6 左右；要更准，同时收紧 optimality_tolerance 和 step_tolerance。
  - regress 不自动加截距：X 要自己带一列全 1（同 MATLAB）；精确拟合时统计量会被标为不可依赖。
  - fitlm 默认自动加截距（`intercept = false` 可关闭），X 不要自带常数列；含 NaN 的行整行跳过。`intercept = false` 时 R² 的 SST 用 `Σy²`、F 对比零模型（MATLAB 的无截距约定）；精确拟合或极端病态时 `statistics_resolved = false`，标准误、t、p、R²、F 不可依赖。不返回残差、预测区间或模型对象。
  - intlinprog 的 `intcon` 是从 1 起算的列下标；变量缺省无界（同 MATLAB，不是 scipy 的 0）；本实现只做纯分支定界（无 cuts / presolve）。达到 `max_nodes` / `exec.timeout_ms` 且已有整数可行解时会返回 `optimal = false`、claim 为 `unverified`，此时 `fval` 不是已证明的最小值；整数容差缺省 1e-5、相对间隙容差缺省 1e-4。
  - residue 只做正向 `[r,p,k]=residue(b,a)`，不返回重数 e；极点按 roots 顺序、重极点相邻，同一重极点的留数按 1/(s−p)、1/(s−p)² … 从低次到高次。近重极点按相对 1e-3 分组（同 MATLAB `mpoles`），重构检查不过时 claim 为 `unverified`；高次/病态分式不要依赖留数。deconv 是两输入多项式长除法（u 被除式、v 除式，不是信号最小二乘反卷积），`u` 的前导 0 保留，长度同 MATLAB；q 长 max(1, len(u)−len(v)+1)，r 补零到 len(u)。
  - balreal 只平衡严格稳定部分（连续 Re λ < 0，离散 |λ| < 1）；不稳定和边界（虚轴 / 单位圆）模态不做平衡，排在稳定块之后，g 对应位置为 `"Inf"`，并警告 `W.DOMAIN.UNSTABLE_SYSTEM`。输出用当前 MATLAB 的 `TL` / `TR`（不是旧 `T` / `Ti`）；它们不是逐元素唯一的。输入必须最小，否则 `E.DOMAIN.NONMINIMAL_REALIZATION`；MIMO tf 的块对角实现通常非最小，需要先给最小 ss。非 ss 输入会发 `W.DOMAIN.REALIZATION_DEPENDENT`。
  - minreal 保持输入表示：ss→ss、SISO tf→tf、zpk→zpk；MIMO tf 先转块对角实现再最小化并返回 ss（发 `W.DOMAIN.REALIZATION_DEPENDENT`）。输出 `U`（仅 ss / MIMO tf 的 Kalman 正交变换）、`removed`（删去状态数或对消零极对数）、`tolerance`（缺省 sqrt(eps)，相对；可传 `tol`）。零分子视为零系统并删去全部分母极点；`U` 不唯一，不要逐元素比较。
  - d2c 接受离散系统（ts > 0）；连续输入报 `E.DOMAIN.NOT_DISCRETE`。方法 zoh（缺省）/foh/tustin；tustin 可配 `prewarp_frequency`；不实现 matched。zoh/foh 要求 A_d 无零特征值、无负实轴特征值，否则报 `E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT`（可改用 tustin）；tustin 要求 A_d + I 可逆。输出 `method`、`effective_ts_for_formula` 与连续 `system`（ts = 0）。
  - rlocus 只做 SISO 根轨迹（1 + k·G = 0 的闭环极点）；k 可选、非负，缺省 0 + 200 个系统尺度自适应对数增益；`roots` 是 c128 [n, m]（每列一个增益，按实部 / 虚部升序）；不做 breakaway / asymptotes，不接受 MIMO / 负增益；1 + k·D = 0 报 `E.VALIDATION.RANGE`。
  - decimate 是 MATLAB 缺省 IIR 抽取：Chebyshev I 8 阶、0.05 dB、0.8/r，零相位 filtfilt（MATLAB 奇对称延拓），再每 r 点取一；r ≥ 2；x 为 [n] 或 [k, n]（每行一个通道），n > 24；输出 y 与 r、长度、通道、滤波器描述；不实现 FIR / r = 1 / 自定义阶数 / 复数信号。
  - 分布函数的尾概率用 `tail = upper` 直接算，不要用 1 − cdf（远尾会变成 0）；指数分布参数是均值 mu、Gamma 是尺度 b（同 MATLAB，不是速率）。
  - ttest 只给 y 时是成对检验（同 MATLAB ttest(x, y)）；独立两样本要写 `test = two_sample`，方差不等再加 `vartype = unequal`。报告时给 p 和区间，不要只说 h。
- 线性代数：
  - 解方程组用 `linalg_system_solve`，不要先求逆再相乘。
  - 判断矩阵是否奇异要看条件数或 rcond，不要看 det 的大小。
  - qr 的 R 对角元规定为非负，符号可能与 MATLAB 不同。
  - eig、svd 的特征向量 / 奇异向量有符号约定，schur 分解不唯一。比较时比较不变量。
  - 广义特征值用 `linalg_decomp_geig`（MATLAB `eig(A,B)`）：B 可以奇异，`values` 可能出现 `"Inf"` / `"NaN"`（分别表示无穷 / 不定特征值），同时用有限的 `alpha`、`beta` 区分；不定特征值或奇异铅笔会使 `residual_small = false`，整个结果不可依赖。`alpha`、`beta` 的数值随算法约定，跨实现只比较比值和零性。
  - sqrtm 取主平方根：A 有负实轴上的特征值时返回 c128（上侧分支 +i√|λ|）；奇异但零特征值半单时发 `W.DOMAIN.MATRIX_SINGULAR`，没有主平方根（如 `[0 1; 0 0]`）报 `E.DOMAIN.NO_SQUARE_ROOT`。
  - logm 有负实轴特征值时返回非主对数（ln|λ| + iπ，`principal = false`，警告 `W.DOMAIN.NON_PRINCIPAL_BRANCH`）；**奇异矩阵报 `E.DOMAIN.NO_LOGARITHM`**（与 MATLAB 的“警告 + 不可靠非主值”不同，因为不存在有限对数）；`exitflag` 对 f64 非奇异输入恒为 0。
- 控制：
  - margin 要用**开环** L：用 `series`（controller + plant），或用 `loopsens` 一步算完。
  - stepinfo 和 step 要用**闭环** T：用 `feedback`。
- 滤波器设计：
  - butter 的截止频率是 −3 dB 点；cheby1 的是通带边缘（−Rp dB）；**cheby2 的是阻带边缘**。
  - 数字滤波器用 `cutoff_hz` 加 `sample_rate_hz`，或用 `cutoff_normalized`（= MATLAB 的 Wn，1 表示 Nyquist 频率）。
  - 数字滤波推荐用 sos 形式。
- linprog 与 MATLAB 一样，变量缺省没有界（scipy 缺省是 x ≥ 0）。
- 局部优化（fmincon、fminsearch、fminbnd、lsqnonlin）只保证得到局部最优。fminbnd 探测到更低的点时会发警告。
- lsqnonlin、lsqcurvefit 支持可选 `lb` / `ub`（缺省 ±Inf；可固定变量 `lb = ub`；`lb > ub` 报 `E.DOMAIN.INFEASIBLE`）；`x0`/`p0` 越界时按 MATLAB 投影到界内，回显 `x0_effective` / `p0_effective` 并发 `W.VALIDATION.INITIAL_CLAMPED`；有界时投影 LM + 活动集；阻尼与停止判据都做 Marquardt 列缩放并尺度不变（对残差 / ydata 乘常数、参数量级悬殊都不改变解；v0.5.3）；回显 `bounds_used` / `active_bounds` / `lambda`（`g = lambda.lower − lambda.upper`）；有界的线性最小二乘用 lsqlin。
- 剂量-反应 / BMD：`stats.doseresponse.bmd` 做连续终点（剂量含 0、至少 3 组、组内有方差）的 8 个 BMDS 受限模型、LOF χ²、全参数 AIC 选模、BMR 目标、BMD 正根与单侧 profile BMDL/BMDU；支持汇总 n/mean/sd 或个体 response；BMR 可用 BMDS relative/absolute/std_dev/point 或 fastbmdR sample_mean/model_mean/control_quantile（后者需个体对照观测）；二分类、lognormal、非常数方差、hybrid BMR、模型平均不做。
- std、var 缺省除以 n−1；分位数用 MATLAB 缺省的 type 5 定义。
- findpeaks 的 indices 从 0 起算（MATLAB 从 1 起算）；min_peak_distance 删掉距离 ≤ d 的较低峰（含边界）。
- 参考值来自 python-control、numpy、scipy、mpmath，**不是 MATLAB**。不要说“与 MATLAB 结果一致”，除非用户自己核对过。

## 算子目录（105 个）

每行依次是：工具名、对应的 MATLAB 函数、必填字段、要点。

### 控制系统（31）
| 工具 | MATLAB | 必填 | 要点 |
|---|---|---|---|
| control_lti_convert | tf / ss / zpk | system, to | 在三种表示之间互转，并给出转换残差 |
| control_lti_poles_zeros | pole / zero / damp | system | 给出极点、不变零点、DC 增益、每个极点的 ωn 与 ζ。0.5.0 起可设 `target_relative_error` 核验极点；达标不代表 `stable` 正确，极点贴近边界时要如实说明 |
| control_lti_dcgain | dcgain | system | 有积分器的通道为 "Inf" / "-Inf"，0/0 为 "NaN" |
| control_lti_bode | bode | system, frequency | 幅值单位 dB，相位单位 deg；支持 MIMO 和离散系统 |
| control_lti_nyquist | nyquist | system, frequency | SISO 时另给 Nyquist 判据 P、Z、N 和闭环稳定性 |
| control_lti_step | step | system, time | 可同时给出阶跃指标（step_info） |
| control_lti_impulse | impulse | system, time | 每个输入通道分别施加脉冲 |
| control_lti_lsim | lsim | system, u, time | 任意输入；采样之间按 foh（缺省）或 zoh 解释；可给初始状态 x0 |
| control_lti_nichols | nichols | system, frequency | SISO Nichols 数据；频点 / 求值 / 相位约定同 bode；输出 w / magnitude_db / phase_deg / h / critical_point（−180°, 0 dB）；不做 MIMO / 裕度 |
| control_lti_stepinfo | stepinfo | system, time | 不稳定的通道，依赖稳态值的指标为 null |
| control_lti_c2d | c2d | system, ts | 方法有 zoh、foh、tustin，tustin 可预畸变 |
| control_lti_pade | pade | delay, order | 时延的 [N/N] 近似，两个参数都没有缺省值 |
| control_lti_series | series | controller+plant 或 sys1+sys2 | 用具名角色时结果是开环 L |
| control_lti_parallel | parallel | sys1, sys2 | 结果是 sys1 + sys2 |
| control_lti_feedback | feedback | plant（可再给 controller、sensor） | 结果是闭环 T，不要把它送给 margin |
| control_analysis_margin | margin / allmargin | system | 输入是开环系统；给出 GM、PM、稳定裕度和各交越频率 |
| control_analysis_loopsens | loopsens | plant | 一步给出 L、T、S、裕度、闭环极点和阶跃指标 |
| control_analysis_ctrb_obsv | ctrb / obsv / gram | system | 用数值秩判断可控、可观，并用 PBH 交叉核对 |
| control_design_pid | pid / pidstd | Kp | parallel 与 standard 形式的字段不能混用；不用的项直接省略，不要填 0 |
| control_design_pidtune | pidtune | plant, type, wc_rad_s | 按给定的穿越频率和相位裕度整定 PI 或 PID |
| control_design_place | place | A, B, poles | 多输入时用 KNV 鲁棒极点配置 |
| control_design_lqr | lqr | A, B, Q, R | 连续 Riccati 方程；u = −Kx |
| control_design_dlqr | dlqr | A, B, Q, R | 离散 Riccati 方程 |
| control_design_kalman | kalman / lqe / dlqe | A, C, Qn, Rn | 连续或离散由 type 指定 |
| control_math_care / control_math_dare | care / icare、dare / idare | A, B, Q, R | Q 可以不定 |
| control_math_lyap | lyap / dlyap | A, Q | 离散方程用 type = "discrete" |
| control_lti_balreal | balreal | system | 平衡状态空间实现；稳定块在前，g 为稳定 Hankel 奇异值降序 + 不稳定 / 边界模态 "Inf"；输出 TL/TR（当前 MATLAB 命名）；要求最小实现，否则报 `E.DOMAIN.NONMINIMAL_REALIZATION`；MIMO tf 先转块对角实现、通常非最小 |
| control_lti_minreal | minreal | system | 最小实现 / 零极点对消；保持 ss→ss、SISO tf/zpk→同类型，MIMO tf→ss；输出 U/removed/tolerance；缺省相对容差 sqrt(eps)，可传 tol |
| control_lti_d2c | d2c | system | 离散→连续；zoh（缺省）/foh/tustin + 可选 prewarp；连续输入报 `E.DOMAIN.NOT_DISCRETE`；zoh/foh 的负实轴 / 零特征值报 `E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT` |
| control_analysis_rlocus | rlocus | system, k（可选） | SISO 根轨迹；roots 为 c128 [n,m]（每列一个增益），缺省 0 + 200 个自适应对数增益；不做 breakaway，MIMO / 负增益不支持 |

### 信号处理（17）
| 工具 | MATLAB | 必填 | 要点 |
|---|---|---|---|
| signal_spectral_fft | fft / ifft / fft2 / ifft2 | x | 缺省 backward 归一化，给出频率轴；dimension = 1（缺省，可选单边谱）或 2（二维 fft2/ifft2，可选 n2 = [m, n]，另给行向频率轴 frequency_row） |
| signal_spectral_pwelch | pwelch / periodogram | x | 缺省 periodic Hamming 窗；不去趋势；method = periodogram 即 MATLAB periodogram（整段、缺省矩形窗） |
| signal_spectral_spectrogram | spectrogram | x | 参数与缺省同 pwelch；返回复数 STFT s 与每段 PSD p（均为 [频点, 段]，同 MATLAB）、frequency、段中心 time |
| signal_spectral_hilbert | hilbert | x | 返回解析信号 z（不是 H{x} 本身）、包络、展开相位；给 sample_rate_hz 才有瞬时频率；只收实数；两端有周期延拓失真 |
| signal_spectral_xcorr | xcorr | x（y 可省，省略即自相关） | R_xy(m) = Σ x[n+m]·y[n]，峰在 +延迟；scale none / biased / unbiased / normalized（= coeff）；只收实数 |
| signal_design_butter | butter | order + 截止频率 | 截止频率是 −3 dB 点；同时给出 zpk、sos、b/a |
| signal_design_cheby1 | cheby1 | order, passband_ripple_db + 截止频率 | 截止频率是通带边缘 |
| signal_design_cheby2 | cheby2 | order, stopband_attenuation_db + 截止频率 | 截止频率是阻带边缘 |
| signal_design_fir1 | fir1 | order + 截止频率 | 缺省对称 Hamming 窗；奇数阶的高通、带阻会自动把阶数加 1 |
| signal_design_freqz | freqz | b/a 或 sos | 缺省在 [0, π) 上取 512 点；每点带误差界 |
| signal_filter_filter | filter / sosfilt | x + 滤波器 | 可给初始状态 zi，返回末状态 zf；x 每行一个通道 |
| signal_filter_conv | conv | u, v | 也是多项式乘法；shape full / same / valid，same 同 MATLAB（与 numpy 不同）；补偿求和，相消也准；只收实数 |
| signal_filter_filtfilt | filtfilt | x + 滤波器 | 零相位滤波；两端按 MATLAB 的方式奇延拓 |
| signal_measure_findpeaks | findpeaks | y | 峰定义同 MATLAB（平顶取第一个样点，首尾不算峰）；每个峰带 prominence 与宽度；indices 从 0 起算；给 x 或 sample_rate_hz 时报告位置 |
| signal_rate_resample | resample | x, p, q | 滤波器同 MATLAB（firls × Kaiser，n = 10、β = 5），输出长度 ⌈n·p/q⌉；x 每行一个通道；两端有边缘效应 |
| signal_rate_decimate | decimate | x, r | MATLAB 缺省 Chebyshev I 8 阶、0.05 dB、0.8/r + 零相位 filtfilt + 每 r 点取一；r ≥ 2；n > 24；输出长度 ⌈n/r⌉；不做 FIR / r=1 / 自定义阶数 / 复数 |
| signal_design_ellip | ellip | order, passband_ripple_db, stopband_attenuation_db, cutoff... | 椭圆（Cauer）滤波器；四带型 + 数字/模拟；cutoff 是通带边缘（Wp）；另返回导出的 stopband_edge / transition_ratio；要求 0 < Rp < Rs；不做 ellipord |

### 线性代数（19）
| 工具 | MATLAB | 必填 | 要点 |
|---|---|---|---|
| linalg_system_solve | A\b / linsolve | A, b | 方阵用 LU 加迭代精化，超定用 QR；给出后向误差和条件数。超定且报 `RANK_UNRELIABLE` 时可设 `fallback = "exact"`（0.10.0 起）精确求解；答案仍对输入误差极敏感，要如实转告 |
| linalg_system_lstsq | lsqminnorm | A, B | 最小范数最小二乘解，秩亏也可以 |
| linalg_matrix_inv | inv | A | 接近奇异时发警告，并把 X 标为不可依赖 |
| linalg_matrix_det | det | A | 另给 log\|det\| 和符号，不会溢出 |
| linalg_matrix_pinv | pinv | A | 秩不明确时结果不可依赖 |
| linalg_matrix_norm | norm | x | 支持 1、2、inf、fro 和任意 p |
| linalg_matrix_cond | cond | A | p 缺省为 2 |
| linalg_subspace_rank | rank | A | 阈值附近有奇异值时发 RANK_AMBIGUOUS |
| linalg_subspace_basis | orth / null | A | 一次给出值域和零空间的基 |
| linalg_decomp_lu | lu | A | perm 从 0 开始计 |
| linalg_decomp_qr | qr | A | 缺省经济型；R 对角元非负 |
| linalg_decomp_chol | chol | A | 缺省返回上三角 R；会检查对称性 |
| linalg_decomp_eig | eig | A | 对称矩阵特征值升序；一般矩阵按实部升序 |
| linalg_decomp_geig | eig(A,B) | A, B | 广义特征值与右特征向量；B 可奇异；`values` 可含 Inf / NaN；另回显 alpha、beta；默认返回向量 |
| linalg_decomp_svd | svd | A | mode 可选 values、thin（缺省）、full |
| linalg_decomp_schur | schur | A | form 可选 real 或 complex |
| linalg_func_expm | expm | A | 用 Padé 13 阶缩放平方 |
| linalg_func_sqrtm | sqrtm | A | 主平方根（Schur）；负实轴特征值返回 c128，奇异但可开方时发警告，无主平方根报域错误 |
| linalg_func_logm | logm | A | 主对数（Schur + 逆缩放平方）；负实轴特征值返回非主对数并警告，奇异矩阵报 `E.DOMAIN.NO_LOGARITHM`；`exitflag` 通常为 0 |

### 多项式、插值与拟合（10）
| 工具 | MATLAB | 必填 | 要点 |
|---|---|---|---|
| fit_poly_polyval | polyval | p, x | 补偿 Horner；可带 polyfit 返回的 mu |
| fit_poly_roots | roots | p | 每个根带包含半径；重根和密集根簇单独报告 |
| fit_poly_polyfit | polyfit | x, y, degree | 病态时建议用 center_scale |
| fit_poly_residue | residue | b, a | 仅正向 r/p/k；重复极点簇 `residues_resolved = false`（unverified）；重极点按低次到高次 |
| fit_poly_deconv | deconv | u, v | 两输入长除法；去前导 0；q 长 max(1, len(u)−len(v)+1)，r 补零到 len(u)；无 least-squares |
| fit_nonlinear_lsqcurvefit | lsqcurvefit | parameters, expression, xdata, ydata, p0；可选 lb, ub | 列缩放 LM（无界）/ 投影 LM + 活动集（有界）；p0 越界投影到界内；回显 p0_effective / bounds_used / active_bounds / lambda |
| interp_grid_interp1 | interp1 | x, y, xq | 方法有 linear、nearest、previous、next、pchip、makima（修正 Akima，平坦段不过冲）、spline |
| interp_grid_spline | spline / pchip / makima | x, y | 返回 pp 形式（breaks、coefs 最高次在前，同 mkpp）与节点斜率；spline 可给 end_slopes（固定端点斜率）；给 xq 时求值，derivatives = 1、2 另给导数 |
| interp_scattered_griddata | griddata | x, y, v, xq, yq | 二维配对查询；linear 在凸包外返回 null，nearest 外推 |
| interp_grid_interp2 | interp2 | x, y, v, xq, yq | v 为 [len(y), len(x)]；方法 linear / nearest / cubic（要求等距）/ spline；query = grid 时结果为 [len(yq), len(xq)] |

### 方程求解、积分与微分方程（9）
| 工具 | MATLAB | 必填 | 要点 |
|---|---|---|---|
| nonlinear_root_fzero | fzero | expression | 最好给出变号区间 bracket，也可以只给初值 x0 |
| nonlinear_system_fsolve | fsolve | unknowns, equations, x0 | 用自动微分算雅可比；dogleg 信赖域 |
| calculus_quadrature_integral | integral | expression, limits | 积分限可以是 ±Inf |
| calculus_quadrature_integral2 | integral2 | expression, x_limits, y_limits | 嵌套一维自适应（MATLAB 的 'iterated'）；y 的积分限可以是 x 的表达式（如 "sqrt(1 - x^2)"），不能用 y；积分限可以是 ±Inf |
| calculus_quadrature_trapz | trapz / cumtrapz | y + (x 或 dx) | 累积积分用 cumulative = true |
| calculus_diff_gradient | gradient | f + (x 或 dx)，矩阵另需 (y 或 dy) | MATLAB 公式：非等距坐标只有一阶精度；矩阵给 gx（= FX）、gy（= FY） |
| ode_bvp_solve | bvp4c | mesh, guess, rhs, bc | 两点边界残差用 a1…an、b1…bn；初猜按节点排成行。残差只在有限点抽查，振荡问题需独立加密网格复核 |
| pde_parabolic_pdepe | pdepe | x, t, c, f, s, initial, left, right | 一维标量，flux 沿正 x 方向。u 的行是时间，列是空间。时间误差不含空间离散误差，需另做空间网格加密 |
| ode_ivp_solve | ode45 / ode23 / ode15s | states, rhs, initial, t_span | 默认 ode45，刚性显式形式指定 method=ode15s；无质量矩阵或 DAE |

### 优化（9）
| 工具 | MATLAB | 必填 | 要点 |
|---|---|---|---|
| optim_linear_linprog | linprog | c | 变量缺省没有界；给出全部乘子 |
| optim_linear_intlinprog | intlinprog | f, intcon | `intcon` 1-based；变量缺省无界；纯分支定界（无 cuts / presolve）；整数容差 / 相对间隙 / max_nodes；上限时已有可行解会返回 `optimal = false` |
| optim_quadratic_quadprog | quadprog | H, f | H 必须正定 |
| optim_lsq_lsqlin | lsqlin | C, d | C 必须列满秩 |
| optim_lsq_lsqnonlin | lsqnonlin | unknowns, residuals, x0；可选 lb, ub | 列缩放 LM（无界）/ 投影 LM + 活动集（有界）；x0 越界投影到界内；回显 x0_effective / bounds_used / active_bounds / lambda |
| stats_doseresponse_bmd | —（BMDS / fastbmdR 流程） | dose；n+mean+sd 或 response；可选 bmr, direction, models, lof_threshold, confidence_level | 8 个受限连续模型；LOF + 全参数 AIC 选模；BMD 正根 + profile BMDL/BMDU；BMR 定义与选模回显；无根 / 无合格模型显式报错 |
| optim_local_fmincon | fmincon | unknowns, objective, x0 | SQP；用 KKT 残差验证 |
| optim_local_fminsearch | fminsearch | unknowns, objective, x0 | Nelder–Mead，不需要导数 |
| optim_local_fminunc | fminunc | unknowns, objective, x0 | BFGS，梯度由自动微分；收敛后检查不是鞍点；目标低于 −1e20 报无下界 |
| optim_scalar_fminbnd | fminbnd | expression, interval | 求得极小后在 101 个点上探测更低的值 |

### 统计（10）
| 工具 | MATLAB | 必填 | 要点 |
|---|---|---|---|
| stats_describe_moments | mean / std / var / skewness / kurtosis / mode | x | 缺省 includenan，样本方差除以 n−1；偏度、峰度同 MATLAB（缺省有偏，峰度不减 3，bias_correction = true 为无偏）；众数忽略 NaN、并列取最小 |
| stats_describe_quantile | median / quantile / prctile | x | 用 Hazen（type 5）定义 |
| stats_describe_cov | cov / corrcoef | x（[n, p] 行是观测；或两个等长向量 x、y） | kind = correlation 即 corrcoef；nanflag includenan / omitrows；[1, p] 有歧义会报错；不给 p 值 |
| stats_describe_histcounts | histcounts | x + (nbins 或 edges) | 没有 auto 分箱；最后一箱右闭；normalization count / probability / pdf / cdf / countdensity / cumcount；bin 从 0 起算，−1 = 未计入 |
| stats_regression_regress | regress | y, X | 同 MATLAB 的 b、bint、r、rint、stats，另给标准误、t、p 值；X 自带常数列；含 NaN 的行跳过；列共线报 RANK_DEFICIENT |
| stats_doseresponse_bmd | BMD | dose，另给 response 或 n, mean, sd | 连续终点，八模型拟合与选模，报告 BMD 和单侧置信限 |
| stats_regression_fitlm | fitlm | y, X | 缺省自动加截距（intercept = false 关闭）；NaN 行跳过；给系数、标准误、t、p、R²、调整 R²、RMSE、SSE、SST、SSR、df、F 与 p；精确拟合/极端病态时推断统计量不可依赖 |
| stats_distribution_eval | normpdf / normcdf / norminv、tcdf / tinv、chi2cdf、fcdf、expcdf、gamcdf、betacdf、binocdf、poisscdf 及其 pdf / inv | distribution, function, x（inv 用 p） | 九种分布；tail = upper 直接算上尾，保持相对精度；参数约定同 MATLAB；离散分位数是满足 F(k) ≥ p 的最小整数 |
| stats_test_ttest | ttest / ttest2 | x（成对或两样本另给 y） | 只给 x 为单样本，给 y 为成对，test = two_sample 为 ttest2（vartype = unequal 即 Welch）；返回 h、p、ci、tstat、df、sd；NaN 忽略 |
| stats_multivariate_pca | pca | X（行是观测） | 同 MATLAB 的 coeff、score、latent、tsquared、explained、mu；每列 coeff 绝对值最大的分量为正；含 NaN 的行剔除；变量量纲不同时先标准化 |

## 典型流程

- **设计并校核 PID**：
  1. `control_design_pidtune`（plant, type, wc_rad_s）；
  2. `control_analysis_loopsens`（plant + 第 1 步返回的 controller，原样传入），读出裕度、闭环极点和阶跃指标；
  3. 报告结果和警告。
- **数据滤波**：
  1. `signal_design_butter`（指定 sample_rate_hz）；
  2. `signal_design_freqz`（sos）核对通带和阻带；
  3. `signal_filter_filtfilt`（sos, x）。
- **拟合并预测**：`fit_poly_polyfit` → `fit_poly_polyval`（同一个 p，有 mu 时一起传）。
- **线性方程组**：`linalg_system_solve`，同时报告条件数和前向误差估计。
