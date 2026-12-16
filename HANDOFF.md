# AEOI 交接文档（HANDOFF）

> 2026-12-16，v0.4.60 之后（v0.5 的 111 个目标，见下）。给接手本仓库的 AI agent：当前状态、作者的规则与决定、待办、教训。**每个里程碑后更新本文件并随提交推送**（作者 2026-12-15）。历史细节以 `CHANGELOG.md` 为准；不变的做法见 `AGENTS.md` 与 `.claude/skills/aeoi-operator-workflow/SKILL.md`。


仓库：github.com/yuanqingfei/aeoi，分支 `main`，最新版本 `v0.4.61-draft`（复核 v0.4.59 / v0.4.60 后修 `residue`，本会话）。**最新 tag 是 `v0.4.41`（`0cc43bb`，2026-12-02 作者当次同意后发布：GitHub Release + `aeoi.mcpb` + 官方 MCP 注册表）**。新 agent 先读 `AGENTS.md` 和 `.claude/skills/aeoi-operator-workflow/SKILL.md`。只有 `main` 一个分支。

**注意：可能有两个 agent 同时往 main 推送。** 下文的“本会话”指 Claude 会话 0112VEKm，“另一会话 / 另一个 AI”指其他实现者。另一会话做了 v0.4.27–v0.4.31、v0.4.34、v0.4.36–v0.4.42，以及 v0.4.53（fft2 / ifft2 + makima）、v0.4.55（sqrtm / logm）、v0.4.57（eig(A,B) / fitlm，DeepSeek Harness）、v0.4.59（intlinprog，DeepSeek Harness）、v0.4.60（residue / deconv，DeepSeek Harness）（2026-12-15/16）。本会话做 v0.4.32/33/35、v0.4.43–v0.4.52、v0.4.54、v0.4.56、v0.4.58、CI `check` 工作流与按类别的依赖图。**提交前先 `git fetch` 看远端最新的版本号、profile 编号（现到 10.89）、开放问题编号（现到 37）；以仓库 CHANGELOG 为准，本文档可能落后。** 开工前在 `roadmap/targets.py` 对应行加注释“进行中：会话 …”并推送，作为认领。

## 作者的规则与决定
- **分工（作者 2026-12-15）：以后由别的 AI 做实现，Claude 会话负责检查。** 实现者完成一批后在本文件“最近完成”里写一条（做了什么、作者做了哪些选择、自测了哪些边界输入），供检查者核对。 检查清单：构建并跑全套验证；自己构造边界输入实测（极小 / 极大量级、奇异 / 近奇异、退化、分支割线附近）并与独立实现对比；核对规范里的每条断言；看共用内核的改动对其他算子的影响；按 G-3 检查版本号。正确性问题修掉或退回，约定类问题列给作者定。
- 提交、推送不必等作者确认；不留未推送的提交。作者说“暂停”时立即停下（停掉后台验证），说明状态，等“继续”。
- 发布：**v0.5 的 111 个目标**完成后发 v0.5（2026-12-13 由 102 改为 115；**2026-12-15 作者决定把 griddata、ode15s、bvp4c、pdepe 四个大项推迟到 v0.5 之后，目标改为 111，状态在 targets.py 里是 `later`**；v0.5 发布后先做剂量-反应 / BMD）；作者 2026-12-02 例外地让发了 v0.4.41。打 tag 仍要作者当次同意。本会话的 git 代理不允许推 tag、不允许删远端分支（403），要作者自己做。
- 开放问题先放着。一次 1–2 个算子。顺序：按依赖层自底向上，同层按使用频率；大项（griddata、ode15s、bvp4c、pdepe）原定放最后，2026-12-15 改为推迟到 v0.5 之后。
- 目标清单 `roadmap/targets.py`：v0.5 的 111 个（另 4 个 later），已覆盖 103（93%），94 个算子，43 个内核（39 已有、1 待新写、3 推迟）。2026-12-13 复查清单加入 A 类 8 个新算子、B 类 5 个已有算子的选项（见 CHANGELOG“目标清单调整”与规范 12.3）。
- v0.5 还剩 8 个（按层）：
  - 5 层：balreal；6 层：ellip（新内核 ellipfn）、decimate、rlocus、d2c、minreal；7 层：initial（lsim 选项）、nichols
- 下一批建议：做第 5 层的 `control.lti.balreal`，再按层做 6、7 层的小项。推迟的 4 个大项（griddata、ode15s、bvp4c、pdepe）不在 v0.5 里。
- v0.5 之后的候选（规范 12.3 末尾，作者 2026-12-15）：剂量-反应 / BMD 领域算子（暂名 `stats.doseresponse.bmd`），来源是评估 fastbmdR 的 8 个模型。不在 v0.5 的目标内；v0.5 发布后先做它（作者 2026-12-15 决定），再做推迟的 4 个大项。前置条件：先给 lsqnonlin / lsqcurvefit 加 `lb` / `ub`（现在没有；fastbmdR 的模型靠带边界的 nls）；其余内核都已具备，与推迟的 4 个大项无关。
- 其他待作者决定的建议：找 MATLAB 实跑关键约定用例；第二实现第六轮；每加约 10 个算子发一个 v0.4.x；工具数量（94 个）对客户端上下文的影响。
- 每批开始前，真正的设计选择用 AskUserQuestion 问作者（给推荐项）；作者至今都选推荐项。
- 用户技能 `.claude/skills/aeoi-engineering-compute`（算子目录，94 个）：每加一个算子就更新它，并用 propose_skills 提给作者。propose 失败时报错会给出账户现行内容，按它重写 edits。v0.4.57 / v0.4.59 / v0.4.60 的本地 SKILL.md 已更新；DeepSeek Harness 环境没有 propose_skills 工具，待有该工具时再提给作者。
- 依赖图：`roadmap/deps.md` 按 7 个类别各一张 mermaid 图，`roadmap/deps/*.mmd` 是单独文件，`deps.mmd` 只画内核；都由 targets.py 生成。

## CI（v0.4.44 起）
- `check` 工作流：`generated` 作业（约 35 秒）检查 manifest / schema、spec-v0.4.md、roadmap（含 deps/）与各自唯一来源一致、schema 校验；`conformance` 作业（约 13 分钟）在 Rust 1.85.1 上跑全部测试、一致性与变异测试。改 targets.py 后一定要再跑 `python3 roadmap/targets.py`。
- `pages`：网页版构建与 wasm 逐位比较。`release`：tag 触发。

## 最近完成
- v0.4.61（本会话，复核 v0.4.59 与 v0.4.60）：`intlinprog`（随机 300 题对 HiGHS 全部一致）与 `deconv` 无正确性问题。`residue` 的单极点留数改为直接按 `N(p)/Π(p−p_g)^{m_g}` 求：原来在系数空间的共轭 Vandermonde 系统上求，范数精度好但小留数的分量精度丢失（15 次随机分母最小留数 6e-5、24 次多项式 1e-23 的留数 9e5，claim 仍为 verified）；重构后置条件改为相对于被求和项（原分母 `max(1,‖B‖)` 不随尺度，极点 1e100 时误判）。residue 升 0.5.1（PATCH，`EXTRA_BUMP_61`），golden +2。列给作者：intlinprog 空 `intcon` 报错（MATLAB 当 LP）；deconv 去掉 `u` 前导 0 后的长度与 MATLAB 不同；deconv 商增长时 `r` 前向误差大但 claim verified；residue 近重根标未验证（MATLAB 按 1e-3 当重根）；rule_residue 的容差 `1e-8·max(1,|ref|)` 不要求分量相对精度。**给实现者的教训：留数、特征向量这类逐个使用的量要按分量相对误差测；后置条件与算法在同一个病态空间里检查时查不出前向误差。**
- v0.4.60（DeepSeek Harness，2026-12-16；已由本会话复核，见上）：第 25 批，第 5 层 `fit.poly.residue`（正向）与 `fit.poly.deconv`（两输入长除法）。作者的决定（2026-12-16，经 AskUserQuestion）：`residue` 只做正向 `[r,p,k]`，不返回重数、不做逆向，极点按 `fit.poly.roots` 顺序、重极点相邻、留数按低次到高次；`deconv` 只做长除法，字段 `u`（被除式）/`v`（除式），去前导 0，q 长 `max(1, m−n+1)`、r 补零到 m。实现：`aeoi-core::poly` 扩展 `deconv` 与 `residue`（`roots` + 包含圆盘分簇；共轭 Vandermonde 用实 2n×2n 块 + `kernels::dense` LU / 精化；重构残差）；`aeoi-numeric` 两个算子与 trust / guards；没有新内核（`poly` 仍是已完成的 43 个内核之一），没有新错误 / 警告码。golden 58 例（deconv 17 成功 / 12 错误；residue 14 未 flag 成功 / 4 个重复极点 flag / 11 错误）；deconv 真值用精确有理数长除法 + 有理重构；residue 真值用已知整数根 / 共轭对 + 60 位 mpmath 留数 + 60 位重构，简单极点用 scipy 交叉核对。**实现决定（超出作者选项，请检查者复核）**：residue 对非精确重极点簇（含近重根）设 `residues_resolved = false`、发 `W.ACCURACY.CLUSTERED_ROOTS`、claim `unverified`，r/p/k 照常返回但不可依赖；精确零根（末尾 0 系数）不算簇。这样处理是因为 `(s+1)(s+1+1e-7)` 之类近重根合成二重极点时系数残差可以很小，但留数实际相差很多；不能只靠 `reconstruction_small`。golden 的 4 个重复极点用例按 flag 只核对分组 / warning，不比较数值；孤立极点 / 精确零根与真值在 T2 内。`deconv` 的前导 0 长度按 T-6 去掉后计（与 MATLAB 对原始长度可能不同）；零分子保留分母极点（常数分母直项 [0]）；这两点已写进 profile。测试：`cargo test -p aeoi-core poly::tests` 6/6；`parity_deconv` 29/29、`parity_residue` 29/29（最大误差/容差 3.3e-7 / 2.0e-7）；`deconv_example` / `residue_example` 通过；定向一致性 60/60（58 golden + 2 方法选择，无默认值字段）；全量一致性 2780 通过 / 0 失败 / 203 跳过（2983 例）；6 个新代理变异 `deconv_q_wrong`、`deconv_r_wrong`、`residue_r_wrong`、`residue_p_wrong`、`residue_k_wrong`、`residue_overclaim` 定向按预期失败（全量 172 种由 CI 运行）。`cargo test --workspace --release` 退出码 0；`validate_examples.py` 退出码 0（2169 个 golden 请求）；`cargo test --release -p aeoi-bridge -p aeoi-web` 通过；用户技能本地更新到 94 个；网页直接计算 `FN` 加了 `residue`（r/p/k）与 `deconv`（q/r）；待有 propose_skills 时再提给作者。
- v0.4.59（DeepSeek Harness，2026-12-16；已由本会话复核，见上）：第 24 批，`optim.linear.intlinprog`（MATLAB `intlinprog`，新内核 `milp` 复用 `lp`）。作者的决定（2026-12-16，经 AskUserQuestion）：输入用 MATLAB 字段 `f/intcon/A/b/Aeq/beq/lb/ub` + Matrix 编码，`intcon` 1-based；纯分支定界 + 平坦选项（`integer_tolerance` 1e-5、`relative_gap_tolerance` 1e-4、`max_nodes` 1e7，时间用 `exec.timeout_ms`），不支持 `x0` / options 对象；达到节点 / 时间上限且已有整数可行解时返回该解、`optimal=false`、claim `unverified`；输出 `x/fval/relative_gap/absolute_gap/optimal/nodes/lp_iterations/bounds_used`，回显 `intcon` 与生效容差。实现：`kernels::milp` 纯分支定界（best-bound、most-fractional、低分支先、无 cuts / presolve），根 LP 无界时先用目标 0 的可行性 B&B 判断整数可行性（可行→UNBOUNDED，不可行→INFEASIBLE）；`intlinprog` 校验 Matrix、1-based `intcon`、稀疏 A / Aeq 稠密化；后置条件 `primal_feasible`、`integer_feasible`、`proven_optimal`、`all_finite`。golden 43 例（22 最优、1 个 `max_nodes=2` 的 flagged 上限、20 错误），真值用 scipy HiGHS `milp` + 有界整数变量枚举交叉核对；另有 sparse A 和随机用例。一致性规则 `rule_intlinprog` 重算可行性 / 整数性 / 间隙 / 回显；3 个代理变异 `intlinprog_fval_wrong`、`intlinprog_x_infeasible`、`intlinprog_overclaim` 均按预期失败。本地：`cargo test --workspace --release` 退出码 0（含 `milp::tests` 4/4、`parity_intlinprog` 43/43、`intlinprog_example`）；`validate_examples.py` 退出码 0（2115 个 golden 请求）；定向一致性 53/53（43 golden + 9 defaults + 1 method）；全部一致性 2720 通过 / 0 失败 / 203 跳过（2923 例）；生成文件与 `write_manifests.py` / `targets.py` / `build_spec.py` 一致。已知边界：`lp_iterations` 只累计成功 LP 松弛的迭代数（`lp::solve` 的 Infeasible / Unbounded 错误不带迭代数）；`optimal=true` 是容差意义下（整数容差 + 相对间隙）的后验证书，不是对 LP 舍入误差的形式化证明；本版本无 x0 / options / cuts / presolve，稠密上限 200 变量、400 约束；网页直接计算 `FN` 未加 `intlinprog`（与现有 `linprog` / `fitlm` 一致，优化算子不在该小解释器里）。scipy `milp` 对无界 / 不可行都返回 status 4，这两个域错误的 golden 分类由构造和可行性 B&B 决定，不靠 scipy 的状态。用户技能本地更新到 92 个；待有 propose_skills 时再提给作者。
- v0.4.58（本会话，复核 v0.4.57）：`fitlm` 无问题。`geig` 三处已修：① ‖A‖/‖B‖ 极端的一般铅笔（`A·1e80, B·1e-80` 报 OVERFLOW；`A·1e-200, B` 特征向量 NaN）——改为 A、B 分别按 2 的幂缩放；② 共轭对不精确共轭、负虚部常排在前（GG-3）——一对共用一个 beta、alpha 精确共轭，一致性规则加了共轭对检查和变异 `geig_pair_flipped`；③ `residual_small` 对 NaN 失明。geig 升 0.5.1（PATCH，`EXTRA_BUMP_57`）。golden +2，一致性 2667/0/203（2870 例），变异 163 种全量通过。**给实现者的教训：极端量级要用一般（非三角）矩阵测；排序 / 配对约定要用随机输入统计检查。** 作者决定：fitlm 的 y 1e±200 溢出不改（如实标未验证）；qz 内核的依赖改为 `[]`（EISPACK 自包含，不能复用 schur），qz 在第 0 层、geig 在第 1 层。
- v0.4.57（DeepSeek Harness，2026-12-15；已由本会话复核，见上）：第 23 批，第 4 层 A 类目标 `eig(A,B)` 与统计目标 `fitlm`。作者的决定（2026-12-15）：`geig` 按 MATLAB 语义接受奇异 B，无穷 / 不定特征值用 `Inf` / `NaN` 放进 `values`，另回显有限的 `alpha`、`beta`，默认返回右特征向量；`fitlm` 默认自动加截距，`intercept = false` 时按 MATLAB 的无截距约定（`SST = Σy²`、F 对比零模型、分子自由度 `p`），NaN 行整行跳过，输出系数 / 标准误 / t / p / R² / 调整 R² / RMSE / SSE / SST / SSR / df / F 与 p。实现：新增 `kernels::qz`（EISPACK `qzhes`/`qzit`/`qzval`/`qzvec` 的 1-based Rust 移植，极端整体量级按 2 的偶数次幂缩放；`beta ≤ n·epsb` 按 0 分类）；`fitlm` 直接复用 `linreg::ls_fit`、`dist` 的 t/F 尾概率与 `sum::neumaier`，不调用 `regress` 算子，roadmap 依赖由 `op:regress` 改为 `linreg`、`dist`、`sum`（层从 4 变为 3）。golden 新增 36 + 23 例（geig 26 成功 / 10 错误，fitlm 13 成功 / 10 错误），真值用 mpmath 60 位；奇异铅笔的有限部分用正则子铅笔求，因为 scipy 对整对奇异铅笔的有限值不可靠；`alpha` / `beta` 的数值只约定比值与零性。自测了奇异 B（对角、随机、`B = 0`、上三角）、奇异铅笔、`1e-200`/`1e200` 整体缩放与 `1e-100`/`1e100` 相对量级、精确拟合 / 常数响应 / 病态设计。`cargo test --workspace --release` 退出码 0；`validate_examples.py` 退出码 0（2072 个 golden 请求与全部示例）；全量一致性 2665 通过 / 0 失败 / 203 跳过（2868 例），新增 6 个代理变异均按预期失败。网页直接计算 `FN` 的 `eig` 支持 `eig(A,B)`；`fitlm` 返回模型对象，直接计算器没有模型变量类型，未加入 `FN`。用户技能本地已更新到 91 个；DeepSeek Harness 环境没有 `propose_skills` 工具，待有该工具时再提给作者。待复核点：`qz` 内核依赖表仍按计划登记 `dense` / `schur`（层 3，geig 仍在层 4），但实现是 EISPACK 自包含移植；检查者需确认这是否可接受，或改为实际依赖 `[]`。
- 2026-12-15（本会话）：README 重写为精简的入口页（发布版是 v0.4.41 / 70 个算子；浏览器版含全部算子）；测试台的完整说明移到 `docs/testbench.md`。**README 里的进度表、算子列表、golden 数、一致性数字要随每批更新。**
- v0.4.56（本会话）：按作者决定修了复核 v0.4.55 发现的三处。Schur 内核的收缩判据改为 LAPACK dlahqr 的两步判据（经典判据 + Ahues–Tisseur）；max|a_ij| 在 [2^−450, 2^450] 之外时先按 2 的偶数次幂缩放；logm 的负实轴判定改为精确判定；LG-7 更正。经过 Schur 内核的 28 个算子各升 PATCH（G-3，作者选择；名单靠临时埋点跑全部请求得到，记在 `EXTRA_BUMP_56`）。golden 加了 8 例，是用原环境（py 3.10.13、numpy 1.26.3、scipy 1.12.0，`uv python install`）生成的，所以旧文件名不变；scipy 1.18.1 的 sqrtm 对 `mixed_negative_and_rotation` 给出错误结果。e2e 测试里写死了 lqr 的 manifest URI，升版本时要同步。一致性 2598/0/203（2801 例）。遗留：eig 的特征向量和 schur 的重构后置条件在极端量级下仍会如实标为未验证。
- v0.4.55（另一个 AI）：sqrtm（10.83，SQ-）、logm（10.84，LG-），`kernels::logm`，复 Schur 移到 `kernels::schur`。本会话复核：常规与边界输入对 scipy 约 1e-15，正确。发现的问题（已在 v0.4.56 修掉）：① **既有缺陷**：`kernels::schur::real_schur` 的 Householder 范数用 Σv² 开方，‖A‖ ≲ 1e-155 时下溢，eig 对 1e-200·[[2,0],[1,3]] 静默给出错误特征值，sqrtm / logm 报 NO_CONVERGENCE；建议在 schur_robust 里对超出范围的输入按 2 的幂缩放（正常输入逐位不变）。② LG-7 说正常输入平方根最多约 13 次、exitflag 恒为 0，不对：[[1,1e30],[0,1]] 用满 100 次、exitflag = 1（结果仍精确）。③ 实矩阵用容差把近负实轴的共轭对（如 −1 ± 1e-17i）判成负实轴，sqrtm 给 c128 的 i·I、logm 给非主对数，MATLAB 给实的主根 / 主对数；实输入可按实 Schur 的 1×1 块精确判定。
- v0.4.54：`signal.rate.resample`（10.81，RS-；MATLAB 的 firls × Kaiser 滤波器——等权重、这组频带下 firls 是截断理想低通的闭式解；MATLAB 对齐，L_half mod q = 0 时补 q 个零；`upfirdn_spot_check` 抽查 → spot_checked）、`stats.multivariate.pca`（10.82，PC-；MATLAB 六个输出、符号规则、NaN 行剔除再占位、T² 用数值秩、新警告 `W.NUMERICAL.RANK_DEFICIENT_DATA`）。`sinc` 从 fir1 移到 `kernels::window`（fir1 逐位不变），加 Kaiser、I0。一致性 2540/0/203（2743 例），数值规则 76/87，代理改写 152。
- v0.4.53（另一个 AI）：fft 0.6.0 加 `dimension = 2`（fft2 / ifft2，FT-7）；interp1、spline 0.6.0 加 `method = makima`（`kernels::spline::makima_slopes`，权重和严格为 0 才特判，不跟 scipy 的 1e-9 截断）。本会话复核数值（对 numpy fft2、scipy makima）无误；后续修正：一维 x 做 fft2 按行向量 [1, n]（作者决定，同 MATLAB），golden 改名 `fft2_{forward,inverse}_norm_*`，文件头日期。
- 测试台按问题筛选工具（`aeoi-bridge::select`，缺省开启）：七个类别的关键词表 + 元工具 `aeoi_load_tools`；**新算子要归到某个类别（`GROUPS` 的 prefixes），并把它对应的 MATLAB 函数名加进该类别的 `words`**，单元测试会检查每个算子都有类别。“空回合”卡片改为“重试”，说明 MALFORMED_FUNCTION_CALL 是模型端格式错误。
- 网页测试台（2026-12-13，不改规范版本）：KaTeX 0.16.47 内置（`rust/aeoi-web/static/vendor/katex-0.16.47/`），回答公式排版、工具结果矩阵排版、format short / long、输入预览、MATLAB 语法“直接计算”模式（`app.js` 里的小解释器，函数到工具的映射表 `FN`；新算子若对应常用 MATLAB 函数，顺手加进 `FN`）。第一次 Pages deploy 遇到 GitHub 端“Deployment failed, try again later”，已重跑。
- v0.4.52：moments 0.6.0 加 skewness / kurtosis / mode（SM-8 … SM-10；`kernels::stats::mean` 改为一步修正的近似正确舍入，ttest / cov 末位随之变化；`higher_moments_resolved` 后置条件）；pwelch 0.6.0 加 `method = periodogram`（PW-7）。一致性 2450/0/203（2653 例），代理改写 144。已有算子加选项用 `EXTRA_BUMP_52`（MINOR）。
- v0.4.51：分布函数 `stats.distribution.eval`（10.79，DF-；九种分布，pdf / cdf / inv，`tail = upper` 直接算，正态用双字标准化，离散分位数取最小整数）、`stats.test.ttest`（10.80，TT-；同 MATLAB ttest / ttest2，Welch，`decision_consistent` 后置条件）。`kernels::dist` 扩充（不完全 Gamma、Loader 点概率、`tail_root`）。一致性 2424/0/203（2627 例），数值规则 74/85，代理改写 140。
- v0.4.50：regress（10.77）、fminunc（10.78）。v0.4.49：E-11c 框架级 NaN / Inf 兜底（新算子合法的非有限输出要在 write_manifests.py 的 `NONFINITE_ALLOWED` 登记）。
- v0.4.48：spline、interp2。v0.4.47：ode23、integral2。v0.4.46：cov、histcounts。v0.4.45：spectrogram、hilbert。v0.4.44：conv、xcorr。v0.4.43：gradient、findpeaks。

## 另一会话引入、新算子必须遵守的规则
- `write_manifests.py` 末尾对所有算子统一升 MINOR（0.4.0 → 0.5.0）并声明 `bitwise`；golden 目录仍按 0.4.0（V-3a）。profile 头写 0.5.0。已有算子加选项时另加一次 MINOR（`EXTRA_BUMP_*`），profile 头同步。
- E-11b 残差后置条件；X-4c；V-11；TG-1/TG-2；`receipt.na_allowed`；input_hash 前补齐顶层默认值（H-1）；M-7b。
- manifest 里每个可能发出的错误码都要声明（CF-8 会查）；新的 warning 码登记到规范 5.1 的列表。
- F-8：OPTION_CONFLICT 必须带 `details.conflicting_fields`、`mode`、`mode_given`；两个补丁都要猜意图时另给 `ask_user`。
- schema 里写了 `default` 的字段，实现必须真的有这个缺省（套件会省略它比较结果）；没有自然缺省的字段设为必填。
- 补丁只能用 add / remove / replace（错误 schema 不收 move）。
- 一致性规则（`conformance/`）不得 import mpmath：CI 的 conformance 作业只装 numpy、scipy、jsonschema、referencing。高精度用 Fraction 或标准库 decimal（v0.4.52 曾因此让 CI 失败 30 例，`672b75d` 修正）。

## 写 profile 的教训
- 运算次序会影响逐位结果时写出 f64 次序；对称矩阵按 i ≤ j 算再镜像；二维插值写明先沿哪一维。
- 条款前缀先 grep 全规范确认没被用过（CV- 已被 convert 用；DF-、TT- 已被 v0.4.51 用）。
- 相位类输出按模 2π / 模 fs 比较。误差界要考虑二阶项。
- schema 联合类型用 `anyOf`，不用 `oneOf`。多层算法的错误要报根本原因。
- 参考库的同名方法不一定是同一个算法（scipy RGI "cubic" ≠ not-a-knot 张量积样条；scipy 离散 ppf(0) = −1 ≠ MATLAB 的 0）；用第二个库交叉核对。
- 统计量在“精确数据”上是舍入噪声：要有后置条件，golden 由生成脚本独立预测。落在 [0, 1] 的量用绝对误差比较；区间端点相消时相对半宽比较。
- 尾概率：两侧各自直接算；输入的舍入（z = (x − μ)/σ）在远尾也会放大 z² 倍，要带低位字。mpmath 求小概率的分位数时解对数方程。
- 一致性规则里独立的数值导数检查用四阶中心差分。
- “= 0”一类判据写成数值阈值。引用别的 profile 写明哪几款。阶数上限、错误码要进 profile。

## 环境注意
- 容器里 rustc 1.97.0，旧示例 build 字符串是 1.85.1：`regen_examples.py` 会改写所有示例的 build 行；只提交新算子（及被改动算子）的示例，其余 `git checkout`。regen 有时超过 2 分钟，放后台跑。
- 全套验证约 25 分钟（/tmp/verify.sh），用 run_in_background 跑并轮询（单次等待不超过 10 分钟）。验证在跑时不要改 rust/ 下的文件。
- `conformance/README.md` 的数字由做新算子的会话更新（v0.4.56 已更新到最新）。
- 解析允许 NaN 的数组输入要 `parse_array(..., allow_nonfinite = true)`（框架缺省拒绝 NaN）。
- 要让 golden 文件名不变，可以用 uv 装出 reference_env 里记录的 Python / numpy / scipy 版本再跑生成脚本（`uv python install 3.10.13`；`uv pip install numpy==… scipy==…`）。
- 重新跑旧的 golden 生成脚本会因 numpy / python 版本写进 reference_env 而改掉全部文件名：只保留本批新增或真正改动的用例，其余 `git checkout`、删掉新文件。
