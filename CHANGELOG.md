# AEOI Changelog

## v0.8.0 — 精度目标、可信度修正与组合拦截

不增加算子，线协议标识仍是 `aeoi/0.4`。以下各节（至 v0.7.0 之前）是分步记录。

**修正**

- **稳定性误报。** poles_zeros、step、stepinfo、lsim、impulse、ctrb_obsv 改用精确证明判断严格稳定。v0.7.0 在贴近稳定边界时可能把不稳定系统报为稳定，且不一定给警告。6,000 个临界系统的误判已降为 0。
- **没有检查却报 `verified`。** 声明的后置条件全都不适用时改报 `unchecked`（E-11），只影响 dcgain。
- **数值秩不足被当成奇异。** solve 与 lstsq 区分两者，证明不了秩亏时报 `E.NUMERICAL.RANK_UNRELIABLE`。
- **ctrb_obsv 0.5.1**：稳定余量太小、解不出 Gramian 时，只把 `gramians` 置空并给警告，秩照常返回。此前整次调用报错，且该错误码未在 manifest 中声明。

**新增**

- **精度目标 `target_relative_error`**（§4.6）：solve、lstsq、inv、eig、svd、roots、poles_zeros 可选。返回达标、超标或未决。
- **组合计划**（CP-8、CP-9）：超标时在下一步使用前停止，未决时结论最高为 `unchecked`；顶层 `notices` 汇总各步警告。
- **solve 的 `fallback = exact`**（LS-10）：超定方程组因数值秩检查停止时，可选精确求解。缺省 `none`，作者 2026-12-31 确认保持。

**升级时注意**

- 多个算子升了版本，旧收据按既有规则返回 `request_mismatch`。涉及这些算子、dcgain 或 `unreliable` 排序的旧 `expected_chain` 需要重新记录。
- 稳定性证明超出工作量预算时，step 与 stepinfo 不给稳态指标，ctrb_obsv 把 `/gramians` 标为不可依赖。
- step 与 impulse 的自动时间窗在未证明稳定或贴近边界时，改用 10 秒或 100 个采样周期。

## P10.2 · 审计结论的修订（v0.8.0）

作者采纳对 P10.1 的复核意见，只做小修。规范新增 CP-8（精度目标超标时阻止下游，未决时最高 `unchecked`）与 CP-9（顶层 `notices`），修订 E-2、E-11、E-13、CP-3、UN-1。lsim 0.8.0、impulse 0.5.0、ctrb_obsv 0.5.0 接入精确稳定性证明，6,000 个临界系统的误判由 398 降为 0。dcgain 0.5.2 在没有适用检查时报告 `unchecked`。Python 第二实现不再公开未实现的 `target_relative_error` 与 `fallback`。3,169 条请求回放的 `output_hash` 不变。见[报告](reports/p102-fixes.md)。

## P10.1 · 可信计算架构审计（评审稿）

暂停 P9.3。完成核心规范、100 份契约与 105 个算子参考入口的[架构审计](reports/p101-audit.md)及[修订建议](reports/p101-proposals.md)。仅新增审计材料与离线复现脚本，未改变正式协议、算子或实现。

## P9.2 · 阶跃响应与稳态指标（v0.8.0）

step 与 stepinfo 0.5.0 复用严格稳定性证明，区分原始输入与仿真实现，临界时保护自动网格，未证明时不提供稳态指标。先纠正 398 道误判，6,000 题回归无冲突，固定网格采样及峰值未变。见[报告](reports/p92-step.md)。

## P9.1 · 严格稳定性复核（v0.8.0）

control.lti.poles_zeros 0.6.0 独立证明严格稳定性，边界返回 false，无法证明时保留浮点标志并标记不可依赖。6,000 个临界案例修正 169 个误判。P9 原 240 题的极点精度判断不变。见[校准和回归](reports/p9-stability.md)。

## P9 · 极点精度目标（v0.8.0）

`control.lti.poles_zeros` 0.5.0 新增可选 `target_relative_error`，对 SISO tf 与 ss 的 `/poles` 给出三态判断（PZ-1），复用 roots 与 eig 的证明和预算。zpk、MIMO tf 与静态增益返回未决及原因。先冻结 240 题再实现，216 题明确，误判 0。PZ-2 写明极点达标不等于稳定性判断正确：专门搜索的 3000 个边界系统中有 41 个极点达标而 `stable` 错误，为原有行为，尚未修改。§4.6 两版补充绑定。判断的报告函数移到 `aeoi-core::accuracy`。见[报告](reports/p9-poles.md)。

## P8.3 · 四环多项式根证明（v0.8.0）

roots 0.11.0 在常规复核超预算且恰有五个等间距非零系数时，共用 zᵏ 完成原有的相对圆盘证明，新证明名为 `quartic_power_disks`。128 次和 1,500,000 工作量上限不变。P8 的 7 道预算未决题全部判明，全套 994/1,008 明确，冲突 0。另用 600 个新构造多项式核验，568 个明确判断全部与独立参考一致。未调用模型。见[报告](reports/p83-rings.md)。

## P8.2 · 对称三对角精确计数（v0.8.0）

eig 0.10.0 在常规复核超预算时可用整数 Sturm 递推证明特征值精度。沿用原尺寸及工作量上限。P8 的 16 道链式矩阵题全部判明，全套 987/1,008 明确，独立核验未发现冲突。见[成本与回归](reports/p82-sturm.md)。

## P8.1 · 缺失阈值证据（v0.8.0）

Rust MCP 在 lstsq 摘要和结果元数据中区分未执行、未决、已证明一致与不一致。沿用原始计算信封。仅离线分析历史答卷，未验证新模型行为。见[报告](reports/p81-evidence.md)。AGENTS 和交接文档已记录付费前授权及单轮预算规则。

## P8 · 1,008 道新盲测及 Flash / V4 Pro 对照（v0.8.0）

冻结后独立判分，明确 971/1008，冲突 0/971。自动复核解决 371/372 个已触发样本，精度证据增量中位 0.443 ms。模型实验遇 HTTP 402 停止，收到 3476 份答卷。552 道完整配对上，两模型前置摘要均改善主判断，但对缺失的阈值证据仍可能误报。未改算子或规范。详见[P8 报告](reports/p8-1008.md)。

## P7.4 · lstsq 截断和原始最小范数目标（v0.8.0）

lstsq 0.10.0 将原问题的精度判断与阈值截断分开。LM-7 明确原始参考，LM-9 以精确 Gram 根计数核验严格阈值，宽矩阵按行空间复核调整预算。保持求解、用户阈值和警告。先解决 12 道未决题，再回归 504 题，496 个明确判断均与独立参考相符。见[报告](reports/p7-lstsq.md)。

## P7.3 · 分块逆矩阵精确复核（v0.8.0）

inv 0.9.0 复用非零图分块与精确消元，按全局 1 范数核对每列，包含块外误差。先解决 7 道工作量超限题，再完成 504 题回归。484 个明确判断全部与高精度参考一致。inv 的 84 道精度复核增量合计下降 93.72%，主要节省来自原先较慢的 12 道精确消元题。见[性能与回归报告](reports/p7-inverse.md)。

## P7.1 和 P7.2 · 分块谱与稀疏多项式证明（v0.8.0）

eig 0.9.0 对精确对称分块矩阵合并根计数。roots 0.10.0 对稀疏多项式使用相对圆盘和余项界。通用估算超预算时才尝试，保留原位宽、维度和工作量限制。先前 63 道目标题全部解决，504 题明确覆盖率从 82.14% 增至 94.64%，0/477 个明确判断与独立真值冲突。见[回归报告](reports/p7-structured.md)。

## P7 · 504 道新盲测与模型配对（v0.8.0）

先冻结题库和协议，再对 2ad99e6 独立复算。明确 414/504，未决 90，明确判断冲突 0。精度证据增量中位 0.315 ms，P95 8.514 ms。DeepSeek Flash 完成 500 对，前置摘要使三态遵循率从 86.4% 升至 100%。仅新增评测与数据，未改算子或核心规范。见[实验报告](reports/p7-504.md)。

## P6 · 根簇精度证明（v0.8.0）

`fit.poly.roots` 0.9.0 在预算内细化复数模长界，并用严格圆盘计数核验根簇内的逐根匹配与重数。保留原有根和警告。[回归报告](reports/cluster-300.md)记录了 `blind-roots-28` 的超标证明、300 题两种配置和 84 个专项请求。

## P5 · 宽矩阵最小二乘复核提速（v0.8.0）

Rust `lstsq` 宽矩阵精确复核改用行空间消元，复用整数法方程与最小范数误差比较。保持原有预算、秩不符时的未决语义及 P4 显式回退策略。[配对回归](reports/wide-lstsq.md)中，20 道宽矩阵题的中位数合计从 212.14 ms 降至 12.57 ms。另用 120 道已知秩样本与 120 位 SVD 核对，300 题两种回退配置的记录与 P4 一致。

## solve 精确求解回退（P4）

[回归报告](reports/fallback-300.md)。`linalg.system.solve` 升到 0.10.0，新增可选输入 `fallback = exact`（LS-10），缺省 `none`，原有行为不变。超定系统被 QR 秩检查停止且精确满列秩时，用精确法方程求解并逐分量舍入一次，再对返回的向量重新核验残差、误差和目标。两道保护性停止均达标，300 题的明确判断由 294 增至 296，误判 0。2000 个压力题与独立精确解一致。求解与核验共用一次消元。线协议不变，未发布。 新增 13 个 golden、一致性规则与两种代理变异，Python 第二实现同步支持 LS-9、LS-10。

## 低成本证明与自适应精确复核

[超限题回归](reports/extended-60.md)与[工作量规则](docs/adaptive-review.md)。旧版 f2f7180、低成本证明 e324384、完整版本的明确数依次是 0、8、60。全量 294/300 明确，120 位独立复算未发现冲突。DeepSeek Flash 120 次请求，2 次网络失败。完整配对 58 题中结构化组正确 55 道，摘要组 58 道。历史 rank-14 答卷请在 f2f7180 回放。solve 与 lstsq 升到 0.9.0，其余四个精度算子升到 0.8.0。未发布。

## solve 与 lstsq 自动精确秩复核

[十题回归和 DeepSeek 配对实验](reports/rank-14.md)。Rust 两个算子升至 0.8.0，LS-9 和 LM-8。LU/QR 数值秩检查失败时，只有确证秩亏才报 E.NUMERICAL.SINGULAR，否则报 E.NUMERICAL.RANK_UNRELIABLE，仍停止求解。SVD 保留秩与精确秩相符时可复核目标，警告和截断不变。十题全部满秩，五题超标、三题未决、两题停止。原 100 道系统题的明确判断 70 → 75。DeepSeek 原题两项一致 9/10 与 10/10，另有四道控制题。旧答卷保留动态计时哈希，回放限制见报告。未发布。

## 300 题盲测

[盲测报告](reports/blind-300.md)已完成。ef12c9f 冻结题目，eb32464 被测。自动复核将明确判断从 111 提升至 229，全量 76.33%，范围内 95.42%，明确结论与独立参考冲突 0/229。每新增判断约 4.28 ms。DeepSeek Flash 596 次尝试，16 次网络失败未补跑。完整配对 283 题，结构化与摘要组分别遵循 249、283 次。优先修正 solve 对数值秩和精确秩的混淆，盲测题已曝光，后续仅作回归。

## v0.8.0 · 自动精确复核

六个算子升至 0.7.0，线协议仍为 aeoi/0.4。指定精度时，17 至 24 扩大精确复核预算，首轮复圆盘未决时用二次根式比较或收紧模长界。最多升级一次，`accuracy_assessment.recheck` 记录原因和方法，仍无证明则保留未决。未打 tag。

[原题回归与 DeepSeek Flash 配对实验](reports/accuracy-review-108.md)先验证旧版 32 道未决题（17 达标、15 超标），再验证全部 108 题。明确判断 76 → 108，均与独立复算一致。216 次请求，结构化组 101/108、摘要组 108/108，误采纳均为零。此题集已经用于改进算法，下一轮泛化评估应另行冻结新题。Rust 278 项、六算子一致性 309 项和 2704 个 golden 请求通过。

## v0.8.0 · 三态精度判断进入核心协议

§4.6 AC-1 至 AC-4 定义可选精度目标、两类误差度量、三态结论与建议动作。§8.6 增加请求和信封能力标识，线协议按 G-7 维持 `aeoi/0.4`。沿用六个算子的现有字段路径，增加共享 schema、Python SDK 辅助函数及跨算子验收。省略目标的调用保持原语义。尚未发布。

## 未发布 · 多项式根的精度目标

`fit.poly.roots` 升至 0.6.0，线协议仍为 `aeoi/0.4`。RT-9 新增可选的逐根相对误差目标，复用一般特征值的多项式验证内核，支持非首一多项式与重复零根。根簇警告、包含半径和原有求根算法保留。旧 golden 继续验证未指定目标的调用。[DeepSeek 实验](eval/reliability/README.md)区分了遵循复核建议和数值达标。

## 未发布 · 特征值与奇异值的精度目标

`linalg.decomp.eig`、`linalg.decomp.svd` 升至 0.6.0，线协议仍为 `aeoi/0.4`。新增可选 `target_relative_error`，按重数验证所有谱值，以精确多项式计算判定达标、超标或证据不足。保留原向量、重构检查及警告。既有 golden 继续验证未指定目标的数值路径。[配对实验](eval/reliability/README.md)中两组均遵循了六道题的三态判断。

## 未发布 · 线性求解的精度判断

`linalg.system.solve`、`linalg.system.lstsq` 升至 0.6.0，线协议仍为 `aeoi/0.4`。新选项 `target_relative_error` 复用求逆的精确消元与三态判断，比较相对矩阵 1 范数误差。最小范数解额外验证零空间正交性。保留秩与精确秩不同或秩不明确时返回证据不足。原有 golden 未指定此选项，继续验证原数值路径。MCP 摘要按实际字段显示 `/x` 或 `/X`。[DeepSeek 对照实验](eval/reliability/README.md)记录了六个配对案例。

## 未发布 · 求逆的精度目标与三态判断

`linalg.matrix.inv` 0.6.0 新增可选 `target_relative_error`。按 IV-7 对至多 16 阶的有限结果精确复核，区分达标、超标和证据不足。保留 LU、警告与收据规则，线协议仍为 `aeoi/0.4`。既有 mpmath 数据不指定新选项，继续用于原路径。MCP 摘要前置判断并说明证据优先级。[DeepSeek 复测](eval/reliability/README.md)中单加结构化字段没有提高模型决策正确率。

> 从规范第 13 章移出（v0.4.18）。每个版本：起因、规范改动、已做的改动、开发中发现的问题、结果。最新的在前。

## v0.7.0 — 第三方接入：能力协商、SDK 与第二实现补到 30 个

**起因.** 规范要别人能照着实现，才算规范。此前第三方只能通读规范自己摸索：没有办法在建立连接时问清楚对方支持哪些可选特性（结果是先发请求、再看报错），也没有现成的骨架可抄。第二实现虽有 25 个算子，但统计与非线性两个领域一个都没有，这两块的契约从未被第二个人检验过。

**规范改动.**

| 条款 | 内容 |
|---|---|
| 8.6 NG-1 … NG-9（新增） | 能力协商：客户端在 `initialize` 的 `capabilities.experimental.aeoi` 声明理解的特性，服务端回自己的完整声明加本次会话的 `negotiated` 交集；未声明时按基线、逐字节与引入本节之前相同；协商不改变任何数值结果；服务端不得主动使用交集之外的特性；未协商的请求字段按既有规则处理、错误码不变；`spec` 无交集时不让 `initialize` 失败，`negotiated.spec` 置 null；`aeoi://capabilities` 资源镜像完整声明 |
| 导航表、12.2 | 新增「新建一个第三方实现」一行；12.2 第 2 条改为已完成，指向 SDK 与 8.6 |
| 9.2 G-7（新增）、版本表 | 线协议标识什么时候升：只在消息结构不兼容时，与规范草案号和算子版本无关；可选的新增由 8.6 协商告知，不升版本。此前没有任何条款规定这件事（作者 2026-12-21 问起） |
| 文件头 | v0.7.0（发布版）；线协议标识仍是 `aeoi/0.4`，文件名仍为 `spec-v0.4.md` |

**已做的改动.** `aeoi-core::capabilities` 给出声明与协商规则，`aeoi-mcp` 的 `initialize` 用它应答并提供 `aeoi://capabilities` 资源。`conformance/capability_check.py` 按条款独立实现检查（每条开一个会话，探针算子可用 `--probe` 指定，因此可用于任意实现）。`sdk/python` 是第三方 SDK：manifest、信封、收据、结构化错误、RFC 8785 哈希、请求校验与 8.6 协商，外加最小算子与数值算子两个示例；`sdk/python/test_sdk.py` 用仓库的 `schemas/*.schema.json` 校验它产出的 manifest 与信封。第二实现新增 `trapz`、`norm`、`conv`、`quantile`、`fzero`，共 30 个算子。CI 增加协商检查与 SDK 检查两步。

**开发中发现的问题.**
- 写 SDK 示例时发现 SDK 自己违反 MS-8：没有按声明的 input schema 校验请求，`exec.method_policy` 被静默忽略。硬约束被忽略比报错危险，已加校验层（F-3 / F-4 的叶子级报错）。
- SDK 最初产出的 manifest 与收据不符合 `schemas/*.schema.json`（缺 `applicability`、`provenance`、`backend`，`accuracy_grade` 形状不对，`receipt.evidence.postconditions` 应是映射而不是名字数组）。对真 schema 校验之后才发现，因此把这项校验做成了 SDK 的测试。
- `capability_check.py` 第一版把探针算子写死成参考实现的 `linalg_matrix_inv`，对别的实现直接失败；改为可指定、缺失时跳过相关条款。NG-2 的子检查同样写死了 `method_policy`，改为取服务端自己声明的第一项。
- 第二实现的 `trapz`：先按 x 网格相减得到步长，给了 `dx` 时合成网格再相减会引入一个舍入，与套件按精确有理数的重算差 8.9 个舍入单位；改为直接用 `dx`。两处补偿求和的 Neumaier 补偿项写错（应为 `(s − t) + v`），`norm` 因此在矩阵 1 / inf / fro 范数上全错。

**结果.** 一致性 5781 通过 / 0 失败；第二实现 2048 通过 / 0 失败（原 1837）；SDK 6 项测试通过；协商检查对参考实现 11 项通过、对 SDK 示例 10 项通过 1 项跳过（它不声明可选请求特性）。

## 工具声明改为英文（无算子版本变化）

`scripts/write_manifests.py` 里约 2079 条人类可读字符串（说明、前提、算法注记、字段描述）改为英文，并重新生成 `examples/*/manifest.json` 与 I/O schema。共享 `schemas/common.schema.json`、桥接层拼进 Gemini/OpenAI 参数的说明、有损映射、`aeoi_load_tools`、schema 诊断和设计评测附加提示一并改为英文。schema 结构、默认值、枚举、数值和算子行为不变。中文 UI 文案与中文规范保留。算子运行时错误/警告/trust 正文仍为中文。六条过长的英文 description 收短到 schema 的 1024 字符上限以内。

## 双语核心规范与同步检查（v0.6.2 草案，协议版本不变）

[中文规范](spec-v0.4.md)与[英文规范](spec-v0.4.en.md)共用章节和条款编号、105 个算子的索引、契约及示例。补充 LQR 闭环调用路径、单位与不确定度入口、测试台语言说明。修复 §7.2 容差表中断，更新精确性示例、抽样视图格式、CF-12 入口及已实现算法状态。独立 profiles 正文仍以中文维护。

以后改核心规范，在同一提交中更新 `spec-src.md` 和 `spec-src.en.md`，按[双语审校流程](docs/spec-editing.md)检查语义后运行 `python3 scripts/build_spec.py --sync`。一起提交两份构建版与 `docs/spec-sync.json`。CI 检查各节摘要、条款号、规范关键词、数字、行内代码、链接与结构，并重建两版。目标清单与两种语言的统计表均由 `roadmap/targets.py` 生成。核心规范与 profiles 的 486 条要求仍按同一份追踪矩阵计数。

## v0.6.2（草案）— CF-12 绑定层独立验收

新增 conformance/binding 与 JSON Lines 适配器，检查 Gemini 和 OpenAI 兼容声明、选组、来源、默认回显、补丁回放、长数组与系统传递、宿主策略和回合限制。修复 BMD 选组、系统参数提示、缺失引用的补丁、空交集误报 SCHEMA、仅一回合与末轮越界调用。未修改代理或算子数值内核。

本地 105 个算子两种声明、8 组离线检查及 8 个反例通过，桥接与 Web 测试 55 通过、1 忽略。486 条要求中自动映射从 51 增至 77。CI check 新增 binding 作业并分开上传离线和脚本演练报告。三道端到端题的脚本演练通过，未调用真实模型。真实评测用 model.py --model 或手动 CF-12 live model 工作流，需独立服务凭据，结果单独报告。下一步为 v0.7.0 第三方 SDK 和能力协商。

## v0.6.1-d（草案）— 组合验收与跨实现回归

v0.6.1 四批已实现。新增 BMD 剂量与条件置信界换算、LQR 状态坐标变换的 MCP 测试与 WASM 重放计划。套件核对单位回显、五类证据及收据，新增两种代理改写，分别误标置信界侧数与 PDE 加密差的单位。Python 第二实现的 step 仍为 0.3.0，移除从共享 schema 继承但未实现的单位扩展，并纳入基线。

本地 Rust 一致性 5792 通过、386 跳过，Python 1837 通过、1959 跳过，均 0 失败。4 项组合测试、227 种代理改写、8 种第二实现变异和 486 条要求映射校验通过。单位支持限于四个算子的登记字段，非线性下游误差界仍需专门模型。下一步为 v0.6.2 的 CF-12 独立绑定层套件。

## v0.6.1-c（草案）— 按来源报告五类不确定度

四算子报告 numerical、discretization、measurement、statistical、model，证据进入组合链指纹。BMD 统计界按绑定系数传至下游输入，保持单侧定义。候选模型范围为诊断量。PDEPE 分开报告两类加密差。未建模的测量不确定度标为 not_estimated。六项 Rust 专项测试通过。

## v0.6.1-b（草案）— 组合中的量纲检查和换算

显式单位绑定根据登记表检查语义分组并换算，拒绝未知、量纲冲突与未支持字段。LQR 闭环矩阵按状态基底相似变换。新增 mg/kg → ug/kg 的 BMD 示例和 m → cm 状态变换，逐点核对闭环输出。

## v0.6.1-a（草案）— 单位语义和逐通道声明

新增 U-6、U-7 和受限单位表，四算子支持可选 units。旧示例数值指纹不变，带单位的请求和结果分别参与指纹。BMD 0.8.0、PDEPE 0.9.0、LQR 0.6.0、step 0.4.0。新增单位示例和 Rust 测试。

## v0.6.0（草案）— 多步计算来源与可信度传播

新增可选扩展 aeoi-composition/1（§4.4 CP-1 至 CP-7），保留 aeoi/0.4 信封和 I-3 的 lineage 语义。MCP aeoi_compose、CLI aeoi-call compose 和 WASM compose 共用实现。按字段绑定收据指纹，阻止读取不可依赖的字段、其祖先或后代。复核只支持 pdepe 的常数定值边界标量，记录覆盖范围。结果保存本地收据、依赖、每步 effective_claim 和组合重放指纹。手工复制数值的独立请求没有来源信息，网页聊天层尚未自动创建计划。定量误差与单位传播留给 v0.6.1。

LQR 到闭环阶跃响应使用共享的 A−BK 内核。Python 经 MCP 独立重算指纹，用 SciPy CARE 和增广矩阵指数核对增益、闭环矩阵和 17 个响应值。负例覆盖指纹不符、无效引用、重叠写入、越界复核和不可依赖字段。组合扩展单独验收。Rust 单算子一致性 5792 通过、386 跳过、0 失败、0 偏差。规范追踪 480 项，45 项直接绑定自动检查，433 项人工，2 项部分覆盖。

## v0.5.10-d.1（草案）— 补齐反例的收据预期

全库收据回放发现共振和四个粗网格算例缺少预期失败声明。补上 expect_postcondition_failed，保持严格校验。四个 PDE 算例移入 0.8.0 参考目录，输入和原网格真值不变。独立 Radau 与 60 位矩阵指数复核平面、圆柱、球三类绝热网格的加密差。2802 个 golden 请求的收据与重放验证通过。

## v0.5.10-d（草案）— 诊断反例与规范验收

新增 OD-6 三方法两种失败的回归测试，以及伪造倒条件数、抹去空间误差和删除 /u 不可依赖标记三种变异。追踪矩阵 473 项，38 项直接绑定自动检查，433 项人工，2 项部分覆盖。领域错误 103/109，其余 6 项为既有例外。Rust 一致性 5792 通过、386 跳过，Python 第二实现 1837 通过、1959 跳过，均为 0 失败、0 偏差。225 个代理变异及 8 个 Python 变异符合预期。

## v0.5.10-c（草案）— 空间网格加密与可信度

pdepe 在一致的收紧时间容差下比较原网格和逐段二分网格。space_error_estimate 为共有节点最大绝对差。按 max(1,|z|) 缩放后超过 1e−3 时给出空间分辨率警告并保护 /u。热方程 11 点网格差约 0.00227，21 点通过。增补 Radau 与 60 位矩阵指数对照，验证 101 点输入和浮点分辨率限制。41 个一致性用例全部通过。

## v0.5.10-b（草案）— 边值问题病态诊断

复用配置雅可比的 LU 和共享逆 1-范数估计。共振反例的 jacobian_rcond 约 1.92e−8，阈值 1e−6，返回 W.NUMERICAL.ILL_CONDITIONED，收据为 unverified，/y 和 /yp 不可依赖。独立构造配置矩阵对照逆范数。

## v0.5.10-a（草案）— 严格抛物性与 ODE 失败语义

修正 OD-6 的爆破示例。pdepe 在每次内部面求值时用自动微分检查通量对梯度的导数，非正时报 E.DOMAIN.NON_PARABOLIC。新增短时倒向扩散、零扩散、随时间变号三例，14 个 PDE 对照用例通过。

## v0.5.9-d（草案）— 覆盖报告与 CI 验收

新增 reports/verification.md 与 reports/error-coverage.tsv。469 处 MUST / MUST NOT 中，34 处直接关联自动检查，433 处登记人工核验步骤，2 处部分覆盖（CF-9、CF-10）。人工项不计作通过。1445 个算子与错误码组合中有 534 个有用例，其中领域错误 102/108，另 6 个列明例外。CI 校验要求映射、生成报告与实际执行记录，删除一条强制方法记录的反例已验证会被拒绝。

Rust 全量 5781 通过、386 跳过、0 失败，105 个方法均执行，94 个完成数值验收。451 次修复重放中 441 次成功，10 次仅通过输入校验。Python 第二实现 1837 通过、1954 跳过、0 失败。8 个 Python 变异与 222 个代理变异均符合预期（修正 c2d 等价代理对 MIMO 系数的缩放后单独复测该项）。

## v0.5.9-c（草案）— CF-10 逐方法执行

对每个已登记方法强制 require 并执行全量参考和领域用例，核对默认、策略回显、实际方法、后端例程和拒绝原因，按方法报告覆盖。当前算子均只登记单一方法，多方法用测试夹具覆盖，未把选项算法当作登记方法。Rust 5781 通过、386 跳过、零失败，Python 1837 通过、1954 跳过、零失败。新增 3 种代理变异均检出。

## v0.5.9-b（草案）— CF-9 错误覆盖与补丁回放

新增 21 个契约反例，按算子和错误码记录预期与实测。108 项领域错误中 102 项触发，6 项例外见 conformance/domain_cases.py，例外不计通过。修正滤波器、初值、极点、回路、Riccati 与优化的无效建议。严格回放 schema 支持的三种 JSON Patch 操作。Rust 3145 通过、204 跳过、零失败，173 次回放中 168 次成功、5 次仅通过输入校验。

## v0.5.9-a（草案）— 规范要求追踪矩阵

scripts/trace_requirements.py 按章节、条款及出现顺序提取 MUST 与 MUST NOT，排除关键词定义、标题和等级索引。469 处要求分别登记到 conformance/requirements.tsv。自动映射需有检查位置，人工项需按源条文复核，不能视为已经通过。新增、删除或改写要求后须重新审查。

## v0.5.8-draft 编辑修订（2026-12-20）— 规范导读与契约核对

按调用、实现、绑定和验收组织入口，使用同一 LQR 算例串联请求、成功收据和修复建议。§10 按七个领域索引 100 份契约与 105 个算子。§12 的 25 个问题移入[开放问题](roadmap/open-questions.md)，历史取舍移入[设计记录](roadmap/design-notes.md)。保留原章节和条款号，跨节引用采用节号加短号。

同步 lsim、pidtune、fminsearch、fminbnd 的契约版本，补齐 griddata、bvp、pdepe 的版本与容差类。明确 V-3 的文件定位与 CF-2 的用例身份、V-6 的本地对照与 CF-6 的跨实现验收，以及 §8.4 的工具声明投影范围。未改线协议、schema 或计算行为。运行 `python3 scripts/build_spec.py` 会核对导航、节内条款号、契约索引、版本和容差类。

## v0.5.8-draft（2026-12-19）— P0 一致性套件身份与版本

套件 0.4.0 改用完整内容摘要，拒绝重复 ID 和无效偏差。报告区分数据、规则、schema 和偏差指纹，追踪派生来源、真实参考引擎与三个版本。新增 CI 身份检查。105 个算子的历史参考目录显式登记，6 份 ode15s 与 11 份 pdepe 文件按生成版本原样归档，补齐 griddata、pdepe 的 golden_store。迁移步骤见 [套件说明](conformance/README.md)。

校验脚本已遍历所有版本，2699 个请求通过 schema 校验，另 98 个预期 schema 错误由一致性运行器验证。Python 第二实现同步 fminbnd 的 sampled 声明，修复 fft2 行向量转换。25 个已实现算子中 969 通过、3 跳过、0 失败。新增两算子的 CI 回归。

全量 2797 份原始用例、426 个默认值变体、105 个方法变体，3328 个 ID 全部唯一。Rust 3124 通过、0 失败、0 偏差。204 个跳过含 182 个缺少数值规则的成功用例和 22 个模式不适用的默认值。下一步按 [路线图](roadmap/v1.md) 落实 CF-9/10。

## v0.5.7-draft（2026-12-19）— P0 抽查可信度

按 [v1.0 开发路线](roadmap/v1.md) 推进。审计 15 项 test_points，保留 10 项恒等式。BVP、lsim、fminsearch、fminbnd 改为 sampled，pidtune 指定目标为 full。PDE 新增时间加严抽查。六个算子升级次版本。BVP 每段增加两个非四分点，振荡反例终值从 0 改为 1.00000175（参考 1），113 节点。有限采样仍可能漏检。

2446 个请求通过 schema 校验。Rust 一致性 3124 通过、204 跳过、0 失败。BVP 与 PDE 的六种变异均被识别，含两种虚报 verified。

## v0.5.6-draft（2026-12-19）— 两点边值与一维抛物型方程

继续 v0.5 发布后推迟的工程计算目标。当前草案 v0.5.6-draft，已覆盖 115 项，105 个算子（含 BMD），45 个已实现内核。

- `ode.bvp.solve`（10.99）以三阶段 Lobatto IIIA 配置解两点边值问题。按节点给初猜，使用前向自动微分、共享 dogleg 和 LU。三次 Hermite 插值在区间内部检查缺陷，局部加密，最多 8 个状态和 512 个标量未知量。
- `pde.parabolic.pdepe`（10.100）支持一维标量平面、圆柱和球对称问题。有限体积离散，边界指定值或沿正 x 方向的通量，复用刚性时间内核。时间容差缩小十倍重解，误差估计不含空间离散误差。
- 新增 20 个 golden 和四种变异。边值参考为 SciPy，抛物型参考用 Radau，线性系统另以 60 位矩阵指数核对。四项合并定向一致性 113 通过、0 失败、1 跳过。
- 全量一致性 3122 通过、0 失败、0 偏差、204 跳过。正弦初值热方程在 11、21、41 个空间节点上的最大绝对误差分别为 0.003028、0.0007565、0.0001891。

## v0.5.5-draft（2026-12-19）— 二维散点插值与刚性初值问题

继续 v0.5 发布后推迟的工程计算目标。当前草案 v0.5.5-draft，已覆盖 113 项，103 个算子（含 BMD），43 个已实现内核。

- `interp.scattered.griddata`（10.98）支持二维线性与最近邻。Delaunay 方向和空圆判定、距离比较采用二进制坐标的精确整数表示，退化与共圆用例明确规则。线性模式凸包外返回 null。
- `ode.ivp.solve`（10.18，0.7.0）增加 method=ode15s，1–5 阶准等步长 NDF/BDF，表达式前向自动微分，修正 Newton 复用雅可比，共享 LU。默认 ode45 不变。仅支持显式形式右端，无质量矩阵、DAE 或事件。
- 新增 17 个 golden 和四种变异，参考来自 SciPy 和精确算术。griddata 定向一致性 16 通过，ode.ivp.solve 64 通过、1 跳过。全量一致性 3089 通过、0 失败、0 偏差、204 跳过。

## v0.5.4-draft（2026-12-18）

- 2026-12-19 修复 Gemini 在加载 BMD 时因 `anyOf` 分支跨层引用 `required` 返回 HTTP 400 的问题。仅在 Gemini 声明中将必填字段组合写入说明，保留原始 schema 和算子校验。回归测试递归检查所有算子的必填字段。

起因：v0.5.3 复核（2026-12-18，见 `HANDOFF.md` `e1c3c9f`）发现两处正确性问题：① **BMD-7 的 profile likelihood 把 BMR target 固定在 MLE 值**，导致 `relative` / `absolute` / `std_dev` / `model_mean` 的 BMDL / BMDU 严重偏离（`point` 不受影响），且 `rules_bmd.py` 照抄固定 target 未能抓住；② **`lsq` 收敛判据回归**：步长判据里的 `.max(1.0)` 绝对下限和偏紧的 `RESID_RED = 1e-12` 导致无噪声大数据量级（`1e9`/`1e12` 的指数拟合、`1e8*(y³+8)`）在参数已精确到 `1e-13` 时仍报 `E.NUMERICAL.NO_CONVERGENCE`。按 G-3，结果变化超出原容差，相关算子升 MINOR：`stats.doseresponse.bmd` **0.6.0 → 0.7.0**，`optim.lsq.lsqnonlin` / `fit.nonlinear.lsqcurvefit` **0.8.0 → 0.9.0**。

**1. BMD-7 候选参数依赖 profile likelihood（`stats.doseresponse.bmd` 0.6.0 → 0.7.0）**

- `rust/aeoi-core/src/kernels/bmd.rs`：新增 `ProfileBmr` 枚举（`FixedTarget` / `Relative` / `FixedShift`）与 `profile_sse`，在固定候选 BMD `b` 下强制满足候选参数自己的 BMR 约束 `m_θ(b) = T(θ)`（按 8 个模型 × BMR 类型消去对应参数并检查边界）：
  - `FixedTarget`（`point`、`control_quantile`、`sample_mean`）：消去 `g`/`a`（`Lin` 闭式 OLS）。
  - `Relative`（`relative`）：加性模型消去 `g = sign(g_MLE)·s·(m_θ(b) − g)/f`（`Lin` 闭式 OLS）；Exp 系约掉 `a`——`Exp2` 消去 `b`（`a` 闭式 OLS）、`Exp3` 消去 `b`（自由 `a, p`，解析收紧 `p` 边界）、`Exp4` 消去 `c`（自由 `a, b`，解析收紧 `b` 边界）、`Exp5` 用 `w = (bd)^p` 重参数化并消去 `c`（自由 `a, w, p`）。
  - `FixedShift`（`absolute`、`std_dev`、`model_mean`）：加性模型消去斜率/幅度（`Lin` 闭式 `β = Δ/b`、`Poly2` 消 `β₁`、`Power` 消 `v`、`Hill` 消 `v`），`g` 自由；Exp 系消去 `a`。**约定**：`model_mean` 与 `sample_mean` 在 profile 中把 `SD_res` 固定在 MLE 值 `SD_res(θ̂_MLE)`（`model_mean` 的 `m_θ(0)` 仍随候选参数变化），避免 `SSE(θ)` 抬高 `SD_res` 导致的不可行悬崖（例如 `lin_model_mean` 若连 `SD_res(θ)` 一并重算，在 `b_min ≈ 0.186194` 处即无解且 `2ΔLL ≈ 0.505556 < 2.70554`）。
- 全部超越函数统一改走 `aeoi_libm::libm`（M-7a 跨平台逐位确定性）。`profile_interval` 从 `bmd` 向两侧括区，避免 `b = 0` 处 `1/b` 奇点；`bmd_root` 与 `profile_interval` 的 `xtol` 改为剂量尺度不变形式。
- `rust/aeoi-numeric/src/doseresponse.rs`：按 `BmrKind` 构造 `ProfileBmr` 并传给 `bmd::profile_interval`。
- `scripts/golden/gen_golden_bmd.py`：独立实现候选参数依赖 `Profiler`，并新增不经任何代数消元的 **`scipy.optimize.minimize(..., method="SLSQP")`** 交叉核对（原始非线性等式约束 `m_θ(b) − T(θ) = 0`）。新增 5 个 golden 用例（`lin_relative_005`、`exp4_absolute_exact`、`exp4_std_dev_exact`、`exp4_point_exact`、`exp5_decreasing_relative`），共 **28** 个（17 数值 + 11 错误）。
- `conformance/rules_bmd.py`：独立复算候选参数依赖 profile likelihood，不再照抄固定 target；`proxy_mutant.py` 新增 `bmd_bmdl_fixed_target` 变异（复现 v0.5.3 固定 target 错误，在 13/13 受影响 BMD 用例上被抓住）。

**2. `lsq` 无噪声大尺度回归与 Higham `η_s`（`lsqnonlin` / `lsqcurvefit` 0.8.0 → 0.9.0）**

- `rust/aeoi-core/src/kernels/lsq.rs`：
  - 彻底删除无界与有界步长判据中的 `let rinf = ninf(&r).max(1.0);`，改为纯粹的 MINPACK 尺度不变步长 `‖Dδ‖∞ ≤ XTOL·‖Dx‖∞` + 逐变量 `|δ_j| ≤ XTOL·|x_j|`（`‖Dx‖∞ = 0` 时要求 `δ = 0`）。
  - `rred` 改为逐分量缩放梯度判据 `g_comp_ok`；内部容差收紧为 `GTOL = XTOL = 1e-11`、`RESID_RED = 1e-12`（确保 `rosenbrock_far` 与 `scale_invariance_ydata_*` 在分量相对误差下 ≤ 1e-8）。
  - `scaled_stationarity`（LN-5 / E-11b）分母补入 `‖D_F x_F‖₂`（Higham 后向误差形式：`‖D⁻¹g^P‖₂ / (‖(J D⁻¹)_F‖_F·(‖r‖₂ + ‖D_F x_F‖₂) + ‖r‖₂ + 1)`），避免 `ydata ~ 1e12` 无噪声舍入噪声被 `ETA_HARD = 1e-6` 误拒。
- `rust/aeoi-numeric/src/lsq.rs` 与 `tests/parity_lsq.rs`：同步信任收据描述；为曲线拟合 `resnorm` 容差增加 `rbound²·Σ yfit²` 项并新增跨尺度 `k` 一致性断言。
- `scripts/golden/gen_golden_lsq.py`：新增 `lsqnonlin` 的 `scale_invariance_y_1e8` / `1e12` 与 `lsqcurvefit` 的无噪声 `noiseless_scale_1` / `1e9` / `1e12`（共 +5 个）；同时用解析雅可比 + `x_scale="jac"` + `1e-15` 容差重算 4 个 `scale_invariance_ydata_*` 参考值（旧 SciPy 参考停在梯度 `2.8e-8`、SSE 高于 AEOI，被新的分量相对误差检查揭露）。
- `conformance/rules_numeric.py`：同步 `_scaled_eta`、按尺度归一化的 `kkt`/`rerr`/`yfit_err`，并把 `rule_lsqcurvefit` 的 `xchk` 改为逐分量相对误差 `max|Δx_j|/max(1, |x*_j|)`。

**规范与示例**

- 更新 `profiles/10.97-bmd.md`（0.7.0，BMD-4/BMD-7）、`profiles/10.61-lsqnonlin.md`（0.9.0，LN-4/LN-5）、`profiles/10.62-lsqcurvefit.md`（0.9.0）、`spec-src.md` → `spec-v0.4.md`、`README.md`、`conformance/README.md`、`HANDOFF.md`、`scripts/write_manifests.py`（`EXTRA_BUMP_75`）。仅重生成受影响的 3 个算子示例（含 `examples/stats.doseresponse.bmd/response.success.json`）。

**结果**

- `s·(y³+8)`（`s = 1e-12…1e12`）全部收敛到 `y = -2.000000000000015`（误差 `1.47e-14`，4 次迭代）；无噪声 `a + b·exp(-k·x)`（`s = 1…1e12`）全部收敛到 `k = 0.700000000002648`（相对误差 `3.78e-12`，14 次迭代）。
- `Lin` `relative 0.1` vs `0.05`：`bmdl` 分别为 `0.084196693315` 与 `0.0420983466575`（精确 1:2，均为正值、`bmdl_at_zero = false`）。
- 定向一致性 `stats.doseresponse.bmd` / `optim.lsq.lsqnonlin` / `fit.nonlinear.lsqcurvefit`：**100 通过 / 0 失败 / 0 跳过**；新变异 `bmd_bmdl_fixed_target` 在 13/13 受影响 BMD 用例上被抓住。
- 全量验证：`cargo test --workspace --release` 退出码 0（零失败）；`validate_examples.py` 退出码 0（**2408** 个请求）；全量一致性 **3067 通过 / 0 失败 / 0 偏差 / 204 跳过（3271 例）**（退出码 0）；全量 **209 种代理变异**本地通过（退出码 0）；golden **2759**（成功 2154 + 错误 605）；`spec-v0.4.md` 1011 行、100 documents、0 broken links、0 unresolved `{{`。

## v0.5.3-draft（2026-12-18）

起因：v0.5.0 之后的第一项工作——剂量-反应 / 基准剂量（BMD）领域算子（规范 12.3 末尾候选）。v0.5.1 / v0.5.2 已补齐 lsq 的边界与列缩放；本批实现 `stats.doseresponse.bmd`（10.97，0.6.0，102 个算子、44 个内核）。

作者 2026-12-18 的设计决定（一轮 AskUserQuestion）：① 汇总连续数据（dose/n/mean/sd）+ 可选个体 response；只做连续终点；② BMR 支持 BMDS `relative`（缺省 0.1）/`absolute`/`std_dev`（对照 SD）/`point` 与 fastbmdR `sample_mean`/`model_mean`/`control_quantile`（缺省 std_dev k=1；control_quantile 用个体对照观测与 R type 7）；③ 拟合 / LOF / AIC 按 BMDS 口径，**全参数 AIC**（均值参数 + 1 方差；不采纳 BMDS 边界参数不计入；不舍入）；选模 = LOF p > 0.1 的模型中最小 AIC；④ golden 用独立 Python/SciPy 复算 BMDS 定义（BMDS 3.x / pybmds 装不起来；不是 BMDS 实际输出），fastbmdR 只作源码交叉核对；BMDL/BMDU 用单侧 95% profile likelihood（z_c² 阈值）。

**实现**

- 新内核 `kernels::bmd`：8 个受限单调 BMDS 连续模型（Lin、Poly2、Power、Hill、Exp2–Exp5；Exp 按 BMDS 限制，Power/Hill n∈[1,18]、Hill k∈(0,5]，Poly2 系数同号，Lin 斜率随方向）；正态等方差 MLE、多初值、有限差分 Jacobian，走共享 `kernels::lsq` 的 `levenberg_marquardt_bounded_tol`（BMD 用 gtol=1e-8；lsq 算子仍 1e-10）；LOF χ² 对饱和均值等方差；全参数 AIC；BMD 根用 `bracket::zeroin`；固定 BMD 下解出 level 参数（g 或 a）再对其余参数做有界 LM，得 profile LL；`dist` 给 χ² 尾概率与 Φ⁻¹；`quantile_type7` 给 fastbmdR 分位数。
- 新算子 `stats.doseresponse.bmd`（`doseresponse.rs`）：校验（dose 严格递增、首组 0、至少 3 组、n/mean/sd 或 response 二选一、组内方差 > 0、control_quantile 需原始对照）；direction auto/increasing/decreasing；BMR 目标；逐模型状态（fitted / no_bmd / failed / not_applicable）、parameters、n_parameters、aic_parameters、SSE、σ²、LL、AIC、LOF χ²/df/p、on_bound、iterations、bmr_target、bmd（bmdl/bmdu 仅选中模型）；选模、profile BMDL/BMDU（BMDL=0 边界；BMDU 无上根时 null + 警告）；`bmr` 定义 / base / target / SD 来源 / 分位概率回显；`bmd_within_observed_range`；显式错误 / 警告（不用 9999/NA 哨兵）。
- 新警告（登记 5.1）：`W.DOMAIN.{MODEL_FAILED, BMD_NOT_FOUND, BMDL_NOT_BRACKETED, BMD_OUTSIDE_DOSE_RANGE, PARAMETER_ON_BOUND}`；新错误：`E.DOMAIN.{INSUFFICIENT_DATA, NO_ADEQUATE_MODEL, BMD_NOT_FOUND}`。
- 后置条件 `bmd_found`、`lof_pass`、`selection_consistent`、`all_finite`；诊断检查 `bmdl_leq_bmd`、`bmd_leq_bmdu`、`profile_bracketed`、`bmd_within_observed_range`。
- golden 23（12 成功 + 11 错误）；示例 `examples/stats.doseresponse.bmd/`（Hill 数据 all 8 模型，BMD=2/7）；规则 `rules_bmd.py`（独立复算 SSE/LL/AIC/LOF、选模、BMR target、BMD 根；SciPy 重拟合验证 profile BMDL/BMDU）；5 个新变异（`bmd_selected_wrong`、`bmd_bmd_wrong`、`bmd_bmdl_wrong`、`bmd_lof_wrong`、`bmd_aic_wrong`）；`parity_bmd.rs`；`bmd_example`；`roadmap/targets.py` 的 KERNELS 加 `bmd`（目标仍 111/111）。
- 规范：头 v0.5.3-draft；5.1 新错误 / 警告；10.97 新 profile；12.2 / 12.3 更新；README / AGENTS / HANDOFF / conformance README / reference-impl / 用户技能同步。

**v0.5.2 复核遗留的收敛尺度问题（本批同时修掉）**

- 复核指出 `‖D⁻¹g^P‖∞ ≤ 1e-10·max(1,‖r‖∞)` 与 η_s 的 `+1` 会让残差量级很小时过早停止：`s·(y³+8)` 在 s=1e-9 时 y 误差 2e-3；`a + b·x/(c+x)` 把 ydata 乘 1e-6 时 c 偏移 1.7e-5。修复：停止改用（a）无 `+1` 的残差相对驻定 `η_rel = ‖D⁻¹g^P‖₂/(‖(JD⁻¹)_F‖_F‖r‖₂)`；（b）零残差 / 线性保护 `r ≤ 1e-12·r0 且 ‖D⁻¹g^P‖∞ ≤ gtol·‖D⁻¹g^P(x0)‖∞`；（c）逐变量相对步长 `|δ_j| ≤ 1e-10·|x_j|` 且 `‖Dδ‖∞ ≤ 1e-10·max(1,‖r‖∞)`；或 `r = 0`。λ 初值/上限改为 `σ_max²` 的相对量（去掉 `max(1,·)`），使参数/残差尺度缩放不改变轨迹；`η_s`（带 `+1`）只保留在后置条件。lsq 两算子 **0.7.0 → 0.8.0**；golden 新增 5 个 lsqnonlin scale_invariance（s=1…1e9 的 y³）与 4 个 lsqcurvefit scale_invariance（ydata ×1…1e3，c 不变）；规则 `_fd_jacobian` 改为中心差分 + 相对步长（固定 1e-8 在大参数/大残差下 KKT 误报）。实测：y³ 的 y 误差 1.5e-14 全尺度一致；curvefit c 的跨尺度相对差 ≤ 2e-10；scale_disparity 仍到 (3, −2)。BMD 的拟合使用同一停止判据（gtol=1e-8），golden 23 仍全部通过。

**开发中发现的问题**

- **参数个数**：`Model::mean_params` 初版把 Lin 算成 3（应为 2），AIC 与 LOF df 全错；修后 Lin AIC 4.547 / Poly2 6.547 / Power 6.547（Hill 数据）。
- **共享 LM 的收敛阈值**：BMD 拟合用有限差分 Jacobian，1e-10 目标会在最优处 `stalled`（Lin/Exp 梯度 ~1e-9–1e-10）；新增 `levenberg_marquardt_bounded_tol`，BMD 用 1e-8，lsq 算子仍用 1e-10（不改变 v0.5.2 行为）。
- **规则实现**：serde_json::Map 默认按字母排序，规则必须按模型参数名取值（不能按 `.values()` 顺序）；profile 重构参数是 `[level, free...]` 而不是 `[free..., level]`；BMDL=0 是边界情形，验证 `2(LLmax−LL(0)) ≤ z²` 而不是等于。
- **数据边界**：flat Lin 不是 `BMD_NOT_FOUND`（beta≈2e-9 给出 BMD≈9e7，附 `W.DOMAIN.BMD_OUTSIDE_DOSE_RANGE` / `BMDL_NOT_BRACKETED` / `PARAMETER_ON_BOUND`）；`BMD_NOT_FOUND` 用 Exp4 渐近线（1.05）低于相对 +10% 目标（1.1）的数据。
- **BMDS 不可得**：`pip` 无 Python 3.10 的 pybmds；R 3.6.3 缺 drc/nls2；BMDS clone 太慢。golden 是独立实践，不是 BMDS 实际输出，已在 10.97 / parity / golden ENV 写明；取得 BMDS 3.x 输出后应补对照。fastbmdR 只作 BMR 约定与源码交叉核对。

**结果**

- 定向 BMD：35 通过（23 golden + 1 方法 + 11 默认值）；全量一致性 3057 通过 / 0 失败 / 204 跳过（3261 例）；全量 208 种代理变异本地通过。
- `cargo test --workspace --release` 退出码 0（新增 `doseresponse` 5 个单测、`parity_bmd`、`bmd_example`）；`validate_examples.py` 退出码 0（2398 个请求）；golden 2749（成功 2144 + 错误 605）；spec 100 documents；roadmap 111/111，102 个算子，44 个内核（41 已有、0 待新写、3 推迟）。
- 已知限制：BMDS 实际输出未取得；fastbmdR 未运行；受限单调模型与全参数 AIC 是有意选择（见 10.97 BMD-3 / BMD-9）；Exp4/Exp5 在少数错误模型数据上拟合失败并给 warning；BMDL/BMDU 仅对选中模型计算。

## v0.5.2-draft（2026-12-18）

起因：v0.5.1 的复核意见（另一会话，2026-12-17；见 HANDOFF 的 v0.5.1 复核条）。投影 LM 与边界输入都正确，但 BMD 前有三项约定要定：① 残差量级悬殊时小量级变量不动（加界前就有的问题）；② `x0` 越界报错而 MATLAB 是移到界内；③ `active_bounds` 是 0-based 下标，MATLAB 返回 `lambda.lower` / `lambda.upper`。作者 2026-12-18 确认按实现者的建议执行。

**改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | `aeoi-core::kernels::lsq` | **Marquardt 列缩放**（无界 / 有界都改）：`D_j = ‖J_{:,j}‖₂`（零列取 1）、`J_s = J D⁻¹`、`g_s = D⁻¹g`；阻尼 `(J_sᵀJ_s + λI)δ_s = −g_s`、`δ = D⁻¹δ_s`；有界时只对自由列；收敛用 `‖D⁻¹g^P‖∞ ≤ 1e-10·max(1, ‖r‖∞)` 或列缩放 `η_s ≤ 1e-10`（内部目标比 E-11b 的 1e-8 严，保 T2），`residual_small` 用 `η_s = ‖D⁻¹g^P‖₂ / (‖(J D⁻¹)_F‖_F·‖r‖₂ + ‖r‖₂ + 1)`；新增 `column_scales` / `scaled_projected_gradient` / `scaled_stationarity`；`κ₂` 也用缩放后的 Jacobian |
| 2 | 10.61 LN-1/LN-4/LN-5/LN-6、10.62 LC-1/LC-3/LC-4 | **`x0` / `p0` 越界改为 MATLAB 式投影**：回显 `x0_effective` / `p0_effective`，发 `W.VALIDATION.INITIAL_CLAMPED`（path `/x0` / `/p0`，details 带 indices / original / effective）；`E.VALIDATION.RANGE` 从 lsq 错误清单移除；**新增 `lambda`**（`lower` / `upper` 长度 n、非负，`g = Jᵀr = lambda.lower − lambda.upper`；固定变量按 g 的符号拆；`active_bounds` 保留）；`damping` 是缩放方程中的 λ |
| 3 | `scripts/write_manifests.py` | 输出 `x0_effective` / `p0_effective` / `lambda`；警告 `W.VALIDATION.INITIAL_CLAMPED`；`EXTRA_BUMP_72`（`_bump_minor_reset`，0.6.0 → 0.7.0）；guards / receipt / DESC 同步 |
| 4 | golden / 示例 / 规则 / 变异 | 新增 `scale_disparity_unbounded`、`scale_disparity_bounded`（`r = (1e6(x−3), 1e-6(y+2))`，真值 (3, −2)）与 `bounded_x0_clamped`、`bounded_curve_p0_clamped`；golden 2717；lsqnonlin 示例加 `request.scaled.json`；规则独立复算列缩放 η_s、`lambda`、`x0_effective` / `p0_effective`、警告与缩放 KKT；4 个新变异（`lsqnonlin_lambda_wrong`、`lsqnonlin_x0_effective_wrong`、`lsqcurvefit_lambda_wrong`、`lsqcurvefit_p0_effective_wrong`） |
| 5 | 规范头、5.1、12.2、12.3、文档 | 规范头 v0.5.2-draft；警告登记加 `W.VALIDATION.INITIAL_CLAMPED`；12.3 前置条件改为 v0.5.1 / v0.5.2 完成；README / AGENTS / HANDOFF / conformance README / reference-impl / 用户技能同步 |

**开发中发现的问题**

- **1e-8 阈值在列缩放下不够严。** 改成列缩放后，rosenbrock_far、bounded_rosenbrock、sine_offset 分别在 x 误差 6.9e-8、4.1e-8、1.2e-8 处被梯度判据停下（T2 要求 1e-8）。把内部梯度 / η 目标收紧到 1e-10（`residual_small` 的 E-11b 阈值仍是 1e-8）后全部通过；日志 / profile 要写清“内部目标 1e-10、后置条件 1e-8”。
- **警告码含数字。** 计划中的 `W.VALIDATION.X0_CLAMPED` 不匹配 envelope 的 `^W\.[A-Z_]+\.[A-Z_]+$`，改为 `W.VALIDATION.INITIAL_CLAMPED`；`x0_effective` / `p0_effective` 保留。
- **缩放回归的实现细节。** `r = [1e6(x−3), 1e-6(y+2)]` 在旧判据下 y 停在 1.5 且 η 很小；列缩放后 `D = (1e6, 1e-6)`，有界 / 无界都一步到 (3, −2)。lambdas 在求解时按未缩放 `g = Jᵀr` 计算（`½‖r‖²` 的梯度，不是 `Jᵀr` 乘 2）。

**结果**

- 定向一致性：lsqnonlin 24 golden + lsqcurvefit 14 golden + 2 方法 + 3 默认值通过（43 例）。全量一致性 3010 通过 / 0 失败 / 204 跳过（3214 例）；全量 203 种代理变异本地通过。
- `cargo test --workspace --release` 退出码 0（含新增 `lsqnonlin_column_scaling_moves_tiny_variable`、`lsqnonlin_x0_clamped_and_lambda`、`parity_lsq`、`lsq_bounded_example`）；`validate_examples.py` 退出码 0（2369 个请求）；golden 2717（成功 2123 + 错误 594）。
- 两算子 0.6.0 → **0.7.0**；算子仍 101 个、内核仍 43 个。
- 下一步：`stats.doseresponse.bmd`。

## v0.5.1-draft（2026-12-17）

起因：v0.5.0 发布后的第一项工作——BMD（剂量-反应 / 基准剂量）的前置条件：`optim.lsq.lsqnonlin` 与 `fit.nonlinear.lsqcurvefit` 原来没有边界，而 fastbmdR 的 Exp3、Exp4、Exp5、Power、Hill 都靠带边界的非线性最小二乘拟合（例如 Power 的指数限定在 [0.999, 18]、Exp4 的 c ≥ 1）。本次按作者 2026-12-16 已经写进规范 12.3 的方向：按已有算子加选项（MINOR），内核 `kernels::lsq` 支持边界，并给出活动集与一阶最优性的后置条件。

**规范与实现改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.61 LN-1…LN-7、`aeoi-core::kernels::lsq` | 新增可选 `lb` / `ub`（缺省 ±Inf；允许 `lb = ub` 固定变量；`lb > ub` 报 `E.DOMAIN.INFEASIBLE`）；`x0` / `p0` 必须在 `[lb, ub]` 内（`E.VALIDATION.RANGE`，不静默投影）；有界算法：投影 Levenberg–Marquardt + 活动集（冻结在有限边界上且梯度向外的变量与固定变量，只对自由列 `J_F` 做薄 SVD，试探点夹到界内，以 `−gᵀd − ½‖Jd‖²` 为模型下降）；无界时仍调用原 `levenberg_marquardt`，结果逐位不变。后置条件 `residual_small` 改用投影驻定残差 η^P = ‖g^P‖₂/(‖J‖_F‖r‖₂+‖r‖₂+1)（无界时退化为原 η），新增 `feasible`（`lb ≤ x ≤ ub`）；输出 `bounds_used` 与 `active_bounds`（0-based lower / upper / fixed） |
| 2 | 10.62 LC-1、LC-3、LC-4 | 与 10.61 同一套 `lb` / `ub`、活动集、投影 KKT 与输出；`p0` 必须在界内；版本 0.6.0 |
| 3 | `scripts/write_manifests.py` | 两个算子的输入 `lb` / `ub`（`BND`）、输出 `bounds_used` / `active_bounds`、错误码 `E.VALIDATION.RANGE` 与 `E.DOMAIN.INFEASIBLE`、`NONFINITE_ALLOWED`（`bounds_used` 的 ±Inf）、`feasible` 后置条件与 guards、`EXTRA_BUMP_70`（0.5.0 → 0.6.0） |
| 4 | golden / 示例 / 规则 / 变异 | `gen_golden_lsq.py` 增加有界用例（lsqnonlin 6 成功 + 3 错误；lsqcurvefit 3 成功 + 2 错误；含上界 / 下界 / 双侧 / 固定变量 / 内部 / Rosenbrock / 边界外 x0 / lb > ub / 长度）；两个算子的示例加 `request.bounded.json`，旧响应按新字段重生成；`rule_lsqnonlin` / `rule_lsqcurvefit` 独立复算投影 η^P、可行性与活动集；4 个新变异 `lsqnonlin_active_wrong`、`lsqnonlin_bounds_wrong`、`lsqcurvefit_active_wrong`、`lsqcurvefit_bounds_wrong` |
| 5 | 规范头、12.2、12.3、文档 | 规范头 v0.5.1-draft；12.2 记 BMD 前置条件完成；12.3 的 BMD 前置条件改为“v0.5.1 已完成”；README / AGENTS / HANDOFF / conformance README / docs/reference-impl / 用户技能同步 |

**开发中发现的问题**

- **有界 LM 的验收判据。** 投影 / 夹紧后的步 `d_eff = clip(x + d) − x` 不再是精确 LM 步；模型下降改用 `−gᵀd_eff − ½‖Jd_eff‖²`（对精确 LM 步等于 `½‖Jd‖² + λ‖d‖²`），避免用过时的 `pred` 误接受。活动集按「在有限边界上且梯度向外」判定；固定变量只列在 `fixed`；投影梯度把向外分量清零。
- **初值不可行。** 不静默投影：`x0` / `p0` 越界报 `E.VALIDATION.RANGE`（path `/x0` / `/p0`，带 index / lb / ub，附 ask_user）；`lb > ub` 复用 `optim::bounds` 的 `E.DOMAIN.INFEASIBLE`；界长度不对报 `E.VALIDATION.SHAPE`。
- **版本号。** `EXTRA_BUMP_70` 用 `_bump_minor_reset`：基础 0.5.0 → 0.6.0（避免 `_reset_patch` 把 0.5.0 复位成 0.5.0 的同类错误）。
- **golden 的初值。** 两个曲线拟合有界用例第一版把 `p0` 写在界外（固定参数 c = 1 而 p0 = 0；下界 c = 2 而 p0 = 0），被新校验拒绝；改成界内初值。
- **unbounded 逐位不变。** 无界请求仍调用原 LM；`residual_small` 用原 η；`finish_lm` 只在 `bounded` 时改用投影 η^P；现有 unbounded golden 的数值与 claim 不变，只是多了 `bounds_used` / `active_bounds`（±Inf 与空集）和 `feasible` 后置条件，示例响应按新字段重生成。

**结果**

- 定向一致性：lsqnonlin 22 golden + 1 方法 + 3 默认值；lsqcurvefit 14 golden + 1 方法 + 3 默认值；全部通过。全量一致性 3008 通过 / 0 失败 / 204 跳过（3212 例）；全量 199 种代理变异本地通过，CI 再运行。
- `cargo test --workspace --release` 退出码 0（含 `parity_lsq`、`lsq_bounded_example`）；`validate_examples.py` 退出码 0（2367 个请求）；golden 2715。
- 版本：`optim.lsq.lsqnonlin` 与 `fit.nonlinear.lsqcurvefit` 0.5.0 → **0.6.0**；无新算子、无新内核（`kernels::lsq` 扩展），算子仍 101 个、内核仍 43 个。
- 下一步：按 12.3 末尾做 `stats.doseresponse.bmd`（Exp2/Exp3/Exp4/Exp5/Poly2/Lin/Power/Hill、lack-of-fit、AIC 选模型、BMR 与 profile likelihood 的 BMD/BMDL/BMDU）；初值与约束、失败情况的错误 / 警告码在开工前按作者决定。

## v0.5.0（2026-12-16，发布版）

作者同意发布（2026-12-16）。v0.5 的目标清单（规范 12.3，`roadmap/targets.py`）的 111 个 MATLAB 函数全部覆盖，由 101 个 AEOI 算子提供；griddata、ode15s、bvp4c、pdepe 四个大项推迟到 v0.5 之后。上一个正式发布是 v0.4.41（70 个算子）。发布前复核与修正见 v0.4.68。

| 位置 | 改动 |
|---|---|
| 规范文件头、冻结条件、12.2 | 版本 v0.5.0（去掉 draft）；线协议标识仍为 `aeoi/0.4`，规范文件名仍为 `spec-v0.4.md`（协议没有不兼容改动）；12.2 记下一步：剂量-反应 / BMD，再做推迟的大项 |
| `rust/Cargo.toml` | 工作区版本 0.3.0 → 0.5.0（MCP `serverInfo.version`、`operator.build` 字符串）；各算子自己的版本不变 |
| `tools/write_mcpb_manifest.py`、`tools/write_server_json.py`、`release/NOTES.md` | 描述从“control、FFT、ODE”改为覆盖的全部领域与算子数 |
| README、AGENTS、HANDOFF | 最新发布 v0.5.0；不再写“等待发布指令” |

发布由 tag `v0.5.0` 触发 `release` 工作流：五个平台各自构建、跑全部测试与一致性套件，比较全部 golden 请求的 output_hash（M-7a）；通过后发 GitHub Release（压缩包、`aeoi.mcpb`、SHA256SUMS、构建来源证明）并登记官方 MCP 注册表。

## v0.4.68-draft（2026-12-16）

起因：发布 v0.5 前复核第 26–30 批（balreal；minreal、d2c；rlocus、decimate；ellip；lsim 的 initial、nichols，都由 DeepSeek Harness 实现）。全套验证在复核前通过（一致性 2987/0/204）。rlocus、decimate、ellip、nichols、lsim initial 与 numpy / scipy / python-control 对照无误（ellip 20 阶以上如实标为未验证）。balreal、minreal、d2c 有正确性问题；复核时还发现三处早已存在、经新算子暴露的问题。

**发现的问题**

1. **最小性按 Krylov 矩阵的秩判定，不随时间尺度不变。** `balreal`（BL-4）与 `minreal`（MN-3）都对 `[B, AB, …, A^{n−1}B]` 做 SVD：A 乘 1e8（或 1e-8）时，`balreal` 对最小系统报 `E.DOMAIN.NONMINIMAL_REALIZATION`，`minreal` 把 3 阶最小系统删成 1 阶且 claim 为 verified；40 阶随机最小系统被 `minreal` 删到 4 阶，`balreal` 报非最小；量级跨度大的 5 阶系统同样出错。
2. **`logm` 对接近 I 的实矩阵返回 c128。** 复特征值对的矩阵 `A_d = e^{A·Ts}`（Ts = 1e-4）的主对数是实矩阵，但“`‖Im L‖ > 10·n·u·‖L‖` 则返回复数”的判据把复 Schur 的舍入（量级 u·‖A‖，而 ‖L‖ ≪ ‖A‖）当成了真实虚部；`d2c` 因而对 Ts ≤ 1e-4 的 zoh / foh 报 `E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT`。（早已存在于 `linalg.func.logm`，v0.4.55。）
3. **增广矩阵指数在 B 块主导时丢失 A。** `kernels::timeresp::hold`（c2d、lsim、step、impulse、stepinfo、d2c 共用）：`‖B·h‖ ≫ max(‖A·h‖, 1)` 时 expm 平方很多次，A 的贡献被舍掉——`A = −1e-100、dt = 1e99` 的 lsim 输出恒为 C·x0（应按 e^{−0.1k}、e^{−0.2k} 衰减），claim 为 verified；`A = −1e-10、dt = 1e9` 相对误差 2.4e-8。（早已存在，v0.4.5 起。）
4. **`ctrb_obsv` 在 `A^k B` 溢出时 panic。** 4 阶系统的 A 乘 1e150 时数值秩排序遇到 NaN（`partial_cmp().unwrap()`），被框架兜底为 `E.INTERNAL.PANIC`；`balreal` 经同一函数也 panic。（早已存在。）
5. `minreal` 的 `response_consistent` 测试频率以 1 为下限：A·1e-8 时 9 个测试点都远高于极点，G ≈ C·B/s 只剩相消噪声，正确的约化被判失败。

**规范与实现改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | `aeoi-core::sysalg::ctrb_staircase`（新函数，不新增内核） | 可控性阶梯形（同 MATLAB `ctrbf` / `minreal`）：对 B、再对 A 的次对角块逐块 SVD 与正交变换；B 块的秩阈值相对 ‖B‖_F，A 的块相对 ‖A‖_F，A、B 各自乘任何常数结论不变。单元测试覆盖 A 乘 1e±8、1e±150、B 乘 1e100 |
| 2 | 10.91 MN-3 / MN-4 / MN-5 / MN-7，`minreal` | Kalman 分解与最小性改用阶梯形；`response_consistent` 的测试频率跟随极点（`sysalg::response_discrepancy_floor`，`convert` 仍用原函数，结果不变） |
| 3 | 10.90 BL-4，`balreal` | 最小性改用阶梯形（相对阈值 `1e3·n·ε`） |
| 4 | 10.84 LG-4，`kernels::logm` | 实矩阵没有负实轴特征值时一律返回 f64（主对数是实矩阵，Higham 定理 1.31；同 MATLAB），c128 只在有负实轴特征值时返回 |
| 5 | 10.08（c2d 的说明，适用于所有调用 `hold` 的算子），`kernels::timeresp::hold` | `‖B·h‖₁ > max(‖A·h‖₁, 1)` 时把 B·h 块除以精确的 2 的幂 σ，结果的 Γ 块乘回 σ（指数的首块行对 B 块线性）；σ = 1 时逐位不变（单元测试核对） |
| 6 | 10.06，`ctrb_obsv` | Krylov 矩阵非有限时报 `E.NUMERICAL.OVERFLOW`（manifest 增登记）；排序改用 `total_cmp` |
| 7 | 一致性规则 `rule_minreal` | 最小性改用独立实现的阶梯形维数（Python）；响应比较的测试点跟随极点 |
| 8 | golden | minreal、balreal 各加 A 乘 1e8 / 1e-8 两例（真值取自未缩放系统，balreal 的 g 用 60 位 mpmath 核对后按 1/s 换算）；d2c 加 Ts = 1e-4 的 zoh / foh；logm 加 `near_identity_rotation`。用原环境（py 3.10.13、numpy 1.26.3、scipy 1.12.0）生成，其余文件不变 |
| 9 | 版本（G-3，PATCH，`EXTRA_BUMP_68`） | balreal 0.5.1、minreal 0.5.1、d2c 0.5.1、logm 0.5.2、c2d 0.4.2、lsim 0.6.1、step 0.3.2、impulse 0.4.2、stepinfo 0.4.2、ctrb_obsv 0.4.2 |

**复核后的探针**：minreal 对随机非最小系统、A 乘 1e±8 / 1e±100、B·1e100 C·1e-100、量级跨度大的 5 阶、40 阶随机最小系统都给出正确阶数，响应误差 ≤ 1e-15；balreal 的 g 与 60 位 mpmath 相对差 ≤ 8e-10（7 阶随机系统最小 Hankel 奇异值），A 乘 1e±8、1e±20、1e-150、1e150 都正确；d2c 的 Ts = 1e-8 … 10 都返回（Ts = 1e-8 时误差 1.4e-8，与问题本身的条件数相称；Ts = 10 时极点虚部超过 Nyquist，按 MATLAB 取主分支，c2d 往返误差 2e-17）。

**已知限制（如实报错，未改）**：balreal 在 A 乘 1e±100 时稳定 / 不稳定子空间分离报 `E.NUMERICAL.NO_CONVERGENCE`，B 乘 1e100 且 C 乘 1e-100 时 Gramian 残差溢出报同一错误，`control.math.lyap` 在 A 乘 1e±100 时同样不收敛；40 阶随机系统的最小 Hankel 奇异值低于 u·g_max，balreal 报 `E.NUMERICAL.SINGULAR`；d2c 在 A_d 的特征值相对小于 u（例如 Ts = 100 时 e^{−231}）时按奇异处理。

**结果**

- 一致性 2994 通过 / 0 失败 / 204 跳过（3198 例）；变异测试 195 种全部按预期；`cargo test --workspace --release`、`validate_examples.py`、`write_manifests.py` 均退出码 0。

## v0.4.67-draft（2026-12-16）

起因：第 30 批（最后一批），第 7 层的 `initial`（MATLAB `initial`，roadmap 记为 `control.lti.lsim` 的 B 类选项）与 `control.lti.nichols`（SISO Nichols 图数据）。作者的决定（2026-12-16，一轮 AskUserQuestion）：`initial` 落在 `lsim`——`u` 可省略，省略时必须给 `x0`，按零输入；`time` 仍必填，`time.n` 或 `time.t_final` 给出网格；`x0` 仍只用于 ss；输出不变；`lsim` 升 0.6.0。`nichols`：SISO；`system` + `frequency`（与 bode 相同的 explicit / logspace 对象，rad/s 或 Hz）；`phase` 选项照搬 bode（unwrap 缺省 true、branch_center_deg 缺省 0）；输出 `w`、`magnitude_db`、`phase_deg`、`h`、`critical_point = {phase_deg: −180, magnitude_db: 0}`；不做 MIMO、自动选频或闭环稳定 / 裕度。**作者 2026-12-16 指示：最后一批做完后先不发布——不打 v0.5 tag、不触发 release。**

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.15（更新） | `lsim` 的 `initial` 形式：`u` 可选、`x0` 必填、`time.n` / `time.t_final`、`x0` 在 t0、错误码；算子版本 0.5.1 → 0.6.0 |
| 2 | 10.96（新） | NC-1 … NC-6：SISO / 频点 / 响应与幅值 / 相位约定 / 输出 / 后置条件 / 限制 |
| 3 | 文件头、第 10 章索引、12.2 | v0.4.67-draft；10.96；`initial`、`nichols` 完成；**111 / 111 目标齐，作者指示先不发布** |
| 4 | 12.3、roadmap | 111 / 111（100%），101 个算子，43 个内核（40 已有、0 待新写、3 推迟）；`initial` 为 lsim 选项、`nichols` 新算子；`nichols` 依赖 `freqresp`、`frpipe`；v0.5 剩 0 个 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-control::lsim` | `u` 可选：省略且给 `x0` 时为零输入（initial）；`time.n` / `time.t_final` 校验、与 u 长度一致、互斥、`t_final < t0` 报 `E.VALIDATION.RANGE`；`u` 省略无 `x0`、无网格长度报 `E.VALIDATION.OPTION_CONFLICT`；`E.VALIDATION.RANGE` 加入 lsim 错误清单；`EXTRA_BUMP_67` 用 `_bump_minor_reset` 把 lsim 从 0.5.1 升到 0.6.0；`u` 与 `x0` 都给时照旧 lsim |
| `aeoi-control::nichols`（新） | SISO Nichols：`parse_grid` / `evaluate` / `mag_phase` 与 bode 共用；输出 `w`、`magnitude_db`、`phase_deg`、`h`（c128 `[nw]`）、`critical_point`；SISO 检查、零响应 / 近极点警告、`phase_convention` / `branch_center_deg` 回显；注册 |
| `scripts/write_manifests.py` | lsim 输入 `u` 可选、`time.n` / `time.t_final`；`initial`、`RANGE`、版本 0.6.0；`nichols` manifest / schema / `RECEIPT` / `GUARDS` / `COVERAGE` / `NONFINITE_ALLOWED`（零响应 −Inf dB / NaN）；`DESC` |
| golden | lsim 47（29 成功 + 18 错误；新增 initial 的 n / t_final / zoh / t0 / 离散、`u_with_n` 与 8 个错误）；nichols 21（15 成功 + 6 错误；含 zero-on-grid、wrapped / center −180）；两个 golden 生成器 |
| 示例 | lsim 新增 `request.initial.json`；nichols 4 个请求 / 响应与 reference / parity；`lsim_example`、`nichols_example` |
| 一致性规则与变异 | `rule_nichols`（w / magnitude_db / phase_deg / h 对 numpy golden、相位约定、零响应警告、critical_point）；lsim 规则复用并覆盖 initial；4 个新变异 `nichols_mag_wrong`、`nichols_phase_wrong`、`nichols_h_wrong`、`nichols_critical_wrong` |
| 文档 | `profiles/10.15-lsim.md`（initial）、`profiles/10.96-nichols.md`；README（111 / 111、101 个算子、2694 个 golden、2987 通过）；`conformance/README.md`（90 / 101 个算子有规则，195 种代理改写）；`docs/reference-impl.md`、`docs/testbench.md`；用户技能 101 个；`aeoi-bridge::select` 的 101 工具注释；`spec-src.md`；roadmap 重新生成；`reports/receipts.json` 随测试更新 |

**开发中发现的问题**

- **`EXTRA_BUMP` 的版本算法。** 通用循环先把所有算子 MINOR 升一次（lsim 0.4.0 → 0.5.0），`EXTRA_BUMP_56` 再 PATCH（→ 0.5.1）；第一版 `EXTRA_BUMP_67` 用“复位 PATCH”得到 0.5.0。改用 `_bump_minor_reset` 后 0.5.1 → 0.6.0。
- **initial 的 `x0` 时刻。** AEOI `lsim` 把 `x0` 当作第一个采样 t0 的状态；scipy `lsim` 的 `X0` 是 t=0 的状态，t 从非零开始时结果不同。golden 对零输入 initial 在 `t − t0` 上求值，python-control 同样平移，两者与实现一致；profile 写明。
- **`missing_u` 的错误码。** 原来缺 `u` 是 schema 错误（`u` 必填）；`u` 变为可选后，缺 `u` 且无 `x0` 变成 `E.VALIDATION.OPTION_CONFLICT`；新增 `t_final < t0` 的 `E.VALIDATION.RANGE` 并加入 lsim 清单（否则 CF-8 报未声明错误码）。
- **nichols 的离散 tf。** 第一版把离散 tf 求值写成 z⁻¹ 形式，与 AEOI（以及 bode）的 z 多项式约定不符，h / phase 在离散用例上错；改为 `np.polyval(num, z)/np.polyval(den, z)`。零响应用例第一版用了 improper 的 `(s²+1)/(s+1)`，被 `E.DOMAIN.IMPROPER_SYSTEM` 拦住，改为 proper 的 `(s²+1)/(s²+2s+2)`。
- **`critical_point` 与形状。** SISO 输出用 1-D `[nw]`（w / magnitude_db / phase_deg / h），与 bode 的 MIMO 三维形状不同；`h` 用 c128 Matrix；`critical_point` 固定 `{phase_deg: −180, magnitude_db: 0}`。零响应点的 `magnitude_db` 为 `"-Inf"`、`phase_deg` 为 `"NaN"`，已登记 `NONFINITE_ALLOWED`。

**结果**

- 定向一致性：lsim 52 通过 / 0 失败 / 3 跳过（含 initial 与旧用例）；nichols 22 / 22（21 golden + 1 方法选择）。全量一致性 2987 通过 / 0 失败 / 204 跳过（3191 例）；全量 195 种代理变异（含 4 个新变异）本地通过，CI 再运行。
- `cargo test --workspace --release` 退出码 0（含 `lsim_example`、`nichols_example`）；`validate_examples.py` 退出码 0（2346 个 golden 请求）；roadmap **111 / 111（100%）**，101 个算子，43 个内核（40 已有、0 待新写、3 推迟）。
- **未发布**：按作者 2026-12-16 指示，未打 `v0.5` tag、未触发 release；最新 tag 仍为 `v0.4.41`。

## v0.4.66-draft（2026-12-16）

起因：第 29 批，`signal.design.ellip`（MATLAB `ellip` 的椭圆 / Cauer 滤波器）与新内核 `ellipfn`（原计划唯一待新写的内核）。作者的决定（2026-12-16，一轮 AskUserQuestion）：与 `butter` / `cheby1` 完全对齐——四种带型、数字 / 模拟、三种截止写法、order 1…30、Rp / Rs、z/p/k + sos + b/a + system + type/order/domain/cutoff；`cutoff` = 通带边缘（MATLAB 的 Wp），另返回导出的 `stopband_edge`（与 cutoff 同结构）和逐边缘 `transition_ratio`（stopband/passband；低通 / 高通一个数，带通 / 带阻两个数）；`edge_meaning = passband_edge`；要求 `0 < Rp < Rs`。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.95（新） | EL-1 … EL-5：输入与 `0 < Rp < Rs`、椭圆原型与频率变换（`ellipfn`）、输出（含 `stopband_edge` / `transition_ratio`）、后置条件与可信度、错误 / 警告 / 限制 |
| 2 | 文件头、第 10 章索引、12.2 | v0.4.66-draft；10.95；`ellip` 完成、`ellipfn` 转为已有；下一批 `initial` 与 `nichols` |
| 3 | 12.3、roadmap | 109 / 111（98%），100 个算子，43 个内核（40 已有、0 待新写、3 推迟）；`iir` 依赖增加 `ellipfn`；`ellipfn`、`ellip` 完成；v0.5 还剩 2 个（`initial`、`nichols`） |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::kernels::ellipfn`（新） | AGM 完全椭圆积分 `ellipk` / `ellipkm1`；theta 级数 Jacobi `ellipj`（sn/cn/dn）；阶数方程 `ellipdeg`（q 展开，7 项）；逆 `sc`（Landen + 复 asin）；单元测试 K 值、四分之一周期、阶数方程与逆 |
| `aeoi-core::kernels::iir` | 新增 `ellipap`（与 scipy `ellipap` 同构造的零极点 / k；偶数阶 k/√(1+ε²)；N=1 特例）与 `ellip_stop_ratio`（1/√m）；`iir` 依赖 `ellipfn` |
| `aeoi-numeric::butter` | 新增 `Ellip` 算子与 `Proto::Ellip`：复用 `validate_iir` / `design` / 边沿检查 / b/a 警告 / sos；校验 0 < Rp < Rs；`stopband_edge` 由原型比值经同一预畸变 / 频率变换 / 逆双线性导出，`transition_ratio` 逐边缘；`edge_meaning`、`passband_ripple_db`、`stopband_attenuation_db` 回显 |
| `scripts/write_manifests.py` | `ellip` 的 manifest / schema（输入 Rp/Rs、输出 stopband_edge / transition_ratio 等）；`RECEIPT`、`GUARDS`、`COVERAGE`、`NA_ALLOWED`（模拟域 `sos_consistent` 为 null）、`DESC`；`iir` / `ellipfn` 的 kernel 依赖在 roadmap |
| golden | `gen_golden_ellip.py`：16 成功 + 9 错误（数字低 / 高 / 带通 / 带阻、模拟、cutoff_hz + fs、单阶 / 二阶 / 8 / 10 / 20 / 30 阶；错误：Rs ≤ Rp、Rp/Rs = 0、order 31、缺截止、超 Nyquist、带通单边、normalized + fs、cutoff_hz 无 fs） |
| parity 与示例 | `examples/signal.design.ellip` 的请求 / 响应 / reference / `parity.yaml`；`examples_numeric.rs` 的 `ellip_example` |
| 一致性规则与变异 | `rule_ellip`：z/p/k 集合、通带边缘增益、cutoff / stopband_edge / transition_ratio 回显、导出阻带边缘处的 `|H|² = 10^(−Rs/10)`、b/a 偏差与警告；4 个代理变异 `ellip_z_wrong`、`ellip_k_wrong`、`ellip_stopband_wrong`、`ellip_transition_wrong` |
| 文档 | `profiles/10.95-ellip.md`；README（109 / 111、100 个算子、2659 个 golden、2952 通过）；`conformance/README.md`（89 / 100 个算子有规则，191 种代理改写）；`docs/reference-impl.md`、`docs/testbench.md`；用户技能 100 个；`aeoi-bridge::select` 的 100 工具注释；`spec-src.md`；roadmap 重新生成；`reports/receipts.json` 随测试更新 |

**开发中发现的问题**

- **theta 级数的 n = 0 项。** 第一版 θ3 / θ4 的 `1 + 2Σ_{n≥1}` 写成了 `1 + 2Σ_{n≥0}`，`dn(K)` 不对；改为 n ≥ 1 后 `ellipfn` 单元测试与 scipy `ellipap` 对照通过（z/p/k 相对差 ~1e-15）。
- **`arc_jac_sc1` 的实现。** 用 Landen 下降 + 复 `asin` 直接移植 Orfanidis / scipy 的逆 `sn`；`_ellipdeg` 的 q 展开取 7 项，与 scipy 相同。
- **模拟域的 `sos_consistent`。** 椭圆设计输出 `sos = null`（模拟）；第一版没把 `signal.design.ellip` 加入 `NA_ALLOWED`，模拟用例误报 `W.EVIDENCE.POSTCONDITION_FAILED`。加入后与 butter / cheby1 / cheby2 一致。
- **高阶椭圆极点的病态。** order 30 的 z/p/k 与 scipy 的相对差约 1.1e-12，超过 1e-12 的规则容差；规则对椭圆把 z/p/k 容差定为 1e-10（与 T1 的其余项一致），中等阶仍 ~1e-15。
- **示例文件名。** 第一版生成器给 `request.bandpass.json` 又加了一层 `.json`（`request.bandpass.json.json`）；改为直接使用键名，并重新生成 manifest / 示例（删除 examples 目录后必须重跑 `write_manifests.py`，否则 schema / manifest 缺失，默认值用例也会消失）。
- **`ellip` 的停止边缘定义。** 原型阻带边缘 `1/√m` 要经过与设计相同的预畸变、频率变换与逆双线性映射，不能直接用 `Wp/√m`；规则在导出的 `stopband_edge` 处重算 `|H|²` 并核对 `10^(−Rs/10)`。

**结果**

- 定向一致性 29 / 29（25 golden + 3 默认值 + 1 方法选择）；全量一致性 2952 通过 / 0 失败 / 203 跳过（3155 例）；全量 191 种代理变异（含 4 个新变异）在本地通过，CI 再运行。
- `cargo test --workspace --release` 退出码 0（含 `ellipfn` 单元测试、`ellip_example`）；`validate_examples.py` 退出码 0（2312 个 golden 请求）；roadmap 109 / 111（98%），100 个算子，43 个内核（40 已有、0 待新写、3 推迟），v0.5 还剩 2 个。

## v0.4.65-draft（2026-12-16）

起因：第 28 批，第 6 层的 `control.analysis.rlocus`（MATLAB `rlocus` 的 `[r,k]` 数据形式）与第 6 层的 `signal.rate.decimate`（MATLAB `decimate` 的缺省 IIR 形式）。作者的决定（2026-12-16，一轮 AskUserQuestion）：`rlocus` 只做 SISO、只返回 `gains` / `roots`（不做 breakaway / asymptotes、不接受 MIMO / 负增益）；`k` 可选，缺省为 `0` + 200 个系统尺度自适应的对数增益（`1e-3κ … 1e3κ`，`κ = ‖den‖₁ / max(‖num‖₁, tiny)`，`G = 0` 时 `κ = 1`）；`roots` 为 c128 `[n, m]`，每列对应一个增益，按 `(实部, 虚部)` 升序。`decimate` 只做 MATLAB 缺省 IIR：Chebyshev I 型 8 阶、0.05 dB、归一化截止 `0.8/r`，零相位 `filtfilt`（MATLAB 奇对称延拓），再每 `r` 点取一；`x` 为 `[n]` 或 `[k, n]`（每行一个通道）；`r` 为整数 `≥ 2`；输出 `y`、`r`、输入/输出长度、通道数与滤波器描述（order = 8、ripple = 0.05、cutoff = 0.8/r、form = sos）；不实现 FIR / `r = 1` / 自定义阶数 / 复数信号。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.93（新） | RL-1 … RL-6：输入与范围、缺省增益网格、特征多项式与根、有限极点约束（`1 + k·D = 0` 报 `E.VALIDATION.RANGE`）、后置条件、错误 / 警告 / 限制 |
| 2 | 10.94（新） | DC-1 … DC-7：输入与长度（`n > 24`）、`r` 规则、默认 Chebyshev I 设计、零相位滤波与下采样、输出回显、后置条件、错误 / 警告 / 限制 |
| 3 | 文件头、第 10 章索引、12.2 | v0.4.65-draft；10.93、10.94；`rlocus` / `decimate` 完成；下一批 `ellip`，最后 `initial` / `nichols` |
| 4 | 12.3、roadmap | 108 / 111（97%），99 个算子，43 个内核（39 已有、1 待新写、3 推迟）；`rlocus`、`decimate` 完成；v0.5 还剩 3 个（`ellip`、`initial`、`nichols`）；`rlocus` 依赖 `poly`、`lti`；`decimate` 依赖 `iir`、`op:filtfilt` |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-control::rlocus`（新） | `control.analysis.rlocus`：SISO ss/tf/zpk 的 `num/den`（ss 经 `ss2tf`，zpk 经 `zpk2tf`）；缺省 `[0] + 200` 个 `κ·10^{−3+6j/199}` 增益；用户 `k` 按原顺序使用；对每个 `k` 求 `den + k·num` 的根（`kernels::poly::roots`），按 `(实部, 虚部)` 排序为 `[n, m]` c128 Matrix；`1 + k·D = 0` 报 `E.VALIDATION.RANGE`；后置条件 `all_finite`、`shape_consistent`、`residual_small`；`W.NUMERICAL.ILL_CONDITIONED` 在残差超限时发出；注册 |
| `aeoi-numeric::decimate`（新） | `signal.rate.decimate`：`kernels::iir` 的 `cheb1ap(8, 0.05)` → `design(Band::Low, [0.8/r], digital)` → `zpk2sos`；调用 `signal.filter.filtfilt` 做零相位滤波（sos，MATLAB 奇对称延拓 24 点）；每 `r` 点取一；`x` 支持 `[n]` / `[k, n]` 实 f64/i64；`r` 2…100000；`n > 24`；输出 `y`、`r`、长度、通道、`filter_order`/`passband_ripple_db`/`cutoff_normalized`/`filter_form`；后置条件 `all_finite`、`length_consistent`；注册 |
| `scripts/write_manifests.py` | 两个新 manifest / schema；`max_states` 100 / `max_gains` 5000；`max_samples` 10000000 / `max_r` 100000；`RECEIPT`（`aeoi:rlocus:characteristic-polynomial-roots`、`aeoi:decimate:cheby1-sos-filtfilt`）、`GUARDS` / `COVERAGE`、`DESC`；`roots` 为 c128 Matrix、`gains` 为 f64 Matrix |
| golden | `gen_golden_rlocus.py`：13 成功 + 6 错误（numpy 对 `den + k·num` 求根；缺省网格含 201 个增益；tfs/ss/zpk/离散/静态增益/零传递/系数缩放/k 顺序；错误：MIMO、负 k、空 k、`1+jD=0`、improper、5001 个增益）；`gen_golden_decimate.py`：11 成功 + 6 错误（scipy `cheby1` + `sosfiltfilt(padlen=24)` + 下采样；1-D / 多通道 / 常数 / 冲激 / r=2…50；错误：短信号、r=1/0/100001、复数、3-D） |
| parity 与示例 | `examples/control.analysis.rlocus`、`examples/signal.rate.decimate` 的请求 / 响应、reference、`parity.yaml`；`examples.rs` 的 `rlocus_example`、`examples_numeric.rs` 的 `decimate_example` |
| 一致性规则与变异 | `rule_rlocus`（gains、roots 形状与逐列匹配、每列排序、重算特征残差）；`rule_decimate`（y 对 scipy 参考、r/长度/通道回显、滤波器描述）；5 个代理变异 `rlocus_gains_wrong`、`rlocus_roots_wrong`、`decimate_y_wrong`、`decimate_r_wrong`、`decimate_filter_order_wrong` |
| 文档 | `profiles/10.93-rlocus.md`、`profiles/10.94-decimate.md`；README（108 / 111、99 个算子、2634 个 golden、2923 通过）；`conformance/README.md`（88 / 99 个算子有规则，187 种代理改写）；`docs/reference-impl.md`、`docs/testbench.md`；用户技能 99 个；`aeoi-bridge::select` 的 99 工具注释；`spec-src.md`；roadmap 重新生成；`reports/receipts.json` 随测试更新 |

**开发中发现的问题**

- **`gains` 的编码。** 第一版输出 schema 把 `gains` 写成 JSON 数组，而实现和 AEOI 的向量约定用 f64 Matrix（`{dtype, shape, data}`）；一致性检查在 CF-8 报 `is not of type 'array'`。改为 Matrix 后通过；`rule_rlocus` 用 `arr` 解码两者。
- **schema 边界与错误码。** `k` 的负数 / 空 / 超过 5000 和 `r` 的 1 / 0 / 100001 先被 input schema 拦住，实际错误码是 `E.VALIDATION.SCHEMA` 而不是 operator validate 里的 `RANGE` / `SHAPE` / `INPUT_TOO_LARGE`；golden 与 profile 按 schema 的边界写。`rlocus` 的 `1 + k·D = 0` 不在 schema，仍由 operator 报 `E.VALIDATION.RANGE`。
- **`rule_rlocus` 的 check 元组。** 第一版有三处返回 2 / 3 元组，运行器读 `x[2]` 崩溃；统一用 `check` / `fail`（5 元组）后通过。
- **`rlocus` 的缺省网格与尺度。** `κ` 用 `‖den‖₁ / max(‖num‖₁, tiny)`，缺省 `0 + 200` 个对数点；`G = 1/(s(s+1)(s+2))` 的 `κ = 6`，`G = 1000/(s²+2s+2)` 的 `κ = 5e-3`；同一缺省协议用于 golden 和运行器核对。`k` 的顺序原样保留（用例 `[2, 0, 1]`）。
- **`decimate` 与 scipy `decimate` 的边界不同。** scipy `decimate` 的缺省 `sosfiltfilt` padlen 是 21（按零的个数缩短），MATLAB `filtfilt` 的 sos 奇对称延拓是 `3·2L = 24`；两者在两端可差约 0.02。golden 用 `sosfiltfilt(padlen=24)`，AEOI `filtfilt` 与它相差约 6e-15；不要用 scipy `decimate` 直接当参考。`r = 1` 不做抽取，按 schema 拒绝；`r` 与 `nfact` 无关，n = 25 也可抽取。
- **`decimate` 的滤波器与长度为硬约束。** 固定 8 阶 / 0.05 dB / 0.8/r，使用 4 个二阶节；信号短于 24 点报 `E.VALIDATION.SHAPE`。`n = 24` 恰好不够（filtfilt 要求 `n > nfact`），golden 覆盖这一边界；`n = 25` 成功。

**结果**

- 定向一致性 38 / 38（`rlocus` 19 golden + 1 方法选择；`decimate` 17 golden + 1 方法选择）；全量一致性 2923 通过 / 0 失败 / 203 跳过（3126 例）；全量 187 种代理变异（含 5 个新变异）在本地通过，CI 再运行。
- `cargo test --workspace --release` 退出码 0（含 `rlocus_example`、`decimate_example` 与 bridge / web 测试）；`validate_examples.py` 退出码 0（2289 个 golden 请求与全部示例）；roadmap 108 / 111（97%），99 个算子，43 个内核（39 已有、1 待新写、3 推迟），v0.5 还剩 3 个。

## v0.4.64-draft（2026-12-16）

起因：第 27 批，第 6 层的 `control.lti.minreal`（MATLAB `minreal(sys,tol)`）与 `control.lti.d2c`（MATLAB `d2c` 的 zoh/foh/tustin）。作者的决定（2026-12-16，一轮 AskUserQuestion）：`minreal` 保持表示（ss→ss；SISO tf→tf、zpk→zpk；MIMO tf 先转块对角实现再最小化并返回 ss，发 `W.DOMAIN.REALIZATION_DEPENDENT`）；输出 `system`、`U`、`removed`、`tolerance`；`tol` 缺省 `sqrt(eps)`、相对（ss 的 SVD 秩阈值 `tol·σ_max`；tf/zpk 的根距离 `≤ tol·max(1,|p|,|z|)`）。`d2c` 支持 `zoh` / `foh` / `tustin`（缺省 zoh；tustin 支持 prewarp），不实现 matched；输入 / 输出按 c2d 惯例（ss/tf/zpk、MIMO、`output_kind`）；连续输入报 `E.DOMAIN.NOT_DISCRETE`；zoh/foh 的负实轴 / 零特征值报 `E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT`（不模仿 MATLAB 加状态；tustin 仍可用）。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.91（新） | MN-1 … MN-8：输入与表示、SISO tf/zpk 对消、ss 的 Kalman 分解与 `U`、最小性、`tol`、输出字段、后置条件、错误 / 警告 / 限制 |
| 2 | 10.92（新） | D2-1 … D2-8：输入与表示、方法与采样、zoh/foh 的逆（主实对数 + F1/F2）、tustin 的逆、极点映射、输出比较、后置条件、错误 / 警告 / 限制 |
| 3 | 5.1 | 新错误码 `E.DOMAIN.NOT_DISCRETE`、`E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT`；`NOT_CONTINUOUS` 与 `NOT_DISCRETE` 对称 |
| 4 | 文件头、第 10 章索引、12.2 | v0.4.64-draft；10.91、10.92；`minreal` / `d2c` 完成；下一批第 6 层的 `rlocus` / `decimate`，再 `ellip`，最后第 7 层 |
| 5 | 12.3、roadmap | 106 / 111（95%），97 个算子，43 个内核（39 已有、1 待新写、3 推迟）；`minreal` 依赖 `lti`、`svd`、`poly`、`op:ctrb/obsv`；`d2c` 依赖 `logm`、`expm`、`dense`、`lti`；v0.5 还剩 5 个 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-control::minreal`（新） | `control.lti.minreal`：ss 用可控 / 可观矩阵的 SVD 做 Kalman 分解（复用 `ctrb_obsv::ctrb`），`U = blockdiag(T2, I)·T1` 为全阶正交变换；SISO tf/zpk 用 `poly::roots` 做相对容差零极对消（复共轭成对、实根配实根）；零分子视为零系统并删去全部极点；MIMO tf 先转块对角可控标准型再最小化并返回 ss；`removed`、`tolerance`、`U`；`minimal` / `response_consistent` / `all_finite` 后置条件；`U` 正交与相似关系记入 trust.residual；注册到 `aeoi-control::registry` |
| `aeoi-control::d2c`（新） | `control.lti.d2c`：zoh/foh 用 `kernels::logm` 的实主对数 + `timeresp::hold` 的 F1/F2 反解；tustin 用 `(A_d+I)⁻¹` 与 bilinear 逆（含 prewarp）；输出 `system`（ts = 0）、`method`、`effective_ts_for_formula`；`output_kind` 与 c2d 相同；MIMO tf 输出 ss 发非最小警告；负实轴 / 零特征值的 zoh/foh 报 `E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT`；连续输入报 `E.DOMAIN.NOT_DISCRETE`；`pole_mapping_consistent` / `all_finite` 后置条件；注册 |
| `scripts/write_manifests.py` | 两个新 manifest / schema；`max_states` 100 / 200；新错误码；`RECEIPT`（`aeoi:minreal:kalman-svd-or-polezero-cancel`、`aeoi:d2c:logm-hold-or-tustin-lu`）、`GUARDS` / `COVERAGE`、`DESC`；没有新内核 |
| golden | `gen_golden_minreal.py`：28 成功 + 5 错误；`gen_golden_d2c.py`：23 成功 + 9 错误。`minreal` 真值：numpy SVD Kalman 分解 + 相对容差根匹配，SISO tf 与 python-control 交叉核对；`d2c` 真值：已知连续系统（离散输入由 scipy `cont2discrete` / bilinear prewarp 公式构造）；ss 按等价实现比较，tf/zpk 按系数 / 根比较 |
| parity 与示例 | `examples/control.lti.minreal`、`examples/control.lti.d2c` 各 5 个请求 / 响应、`reference.python-control.json`、`parity.yaml`；`examples.rs` 的 `minreal_example`、`d2c_example` |
| 一致性规则与变异 | `rule_minreal`（removed / tolerance / kind、响应、最小性、U 正交与相似关系、tf/zpk 参考、ss 极点）；`rule_d2c`（method / effective_ts / output kind、连续参考的响应 / 极点 / D 或系数 / 根、连续极点映回离散极点）；6 个代理变异 `minreal_removed_wrong`、`minreal_U_wrong`、`minreal_system_wrong`、`d2c_A_wrong`、`d2c_method_wrong`、`d2c_tf_num_wrong` |
| 文档 | `profiles/10.91-minreal.md`、`profiles/10.92-d2c.md`；README（106 / 111、97 个算子、2598 个 golden、2885 通过）；`conformance/README.md`（86 / 97 个算子有规则，182 种代理改写）；`docs/reference-impl.md`、`docs/testbench.md`；用户技能 97 个；`aeoi-bridge::select` 的 97 工具注释与控制组标题 / 关键词；`spec-src.md`；roadmap 重新生成；`reports/receipts.json` 随测试更新 |

**开发中发现的问题**

- **`U` 在 `rc = n` 且 `ro < n` 时漏了 T1。** 可控性矩阵满秩时，可控性 SVD 仍给出一个非平凡正交基 `T1`；`minimal_ss` 先做 `T1` 变换、再做可观性 `T2`，但 `U` 只取了 `T2`。`ss_unobservable` 的一致性检查（`U·A·Uᵀ` 与返回的最小系统）立即失败。`U = T2·T1` 后正确。教训：全秩分解的基变换不是单位阵；运行器用 U 关系独立复算，比只看响应更容易抓到这类错。
- **`d2c` 的 zpk golden 把连续 z/p 当成了离散输入。** 第一版 `zpk_success` 把连续 zpk 的 `z`/`p` 直接写进 `system`（`ts = 0.1`），于是离散 A 有负实轴极点，zoh 正确地报了 `NO_REAL_CONTINUOUS_EQUIVALENT`。改为先由连续 zpk 经 `c2d_tf` 得到离散 tf，再取离散 zpk 作为输入；连续 zpk 只作参考。这个错误恰好验证了 zoh/foh 的负实轴检查。
- **自定义 `tol` 的 golden 没把 `tol` 写进 request。** `ss_near_keep_with_small_tol` 与 `tf_near_custom_tol_cancelled` 的 expected 用了 1e-12 / 1e-4，但 request 缺 `tol`，实现按缺省值处理；一致性检查的 `removed` / `tolerance` 不一致。生成器现在在 `tol != sqrt(eps)` 时写入 `request["tol"]`。
- **zoh/foh 的逆用 F1/F2 而不是 `A_c⁻¹`。** `B_c = F1⁻¹ B_d`（zoh）与 `M = F1 − F2 + A_d F2`（foh）在连续 `A_c` 有零特征值（即离散 A_d 有特征值 1、积分器型）时仍可定义：此时 logm 给出 0 特征值，F1 在 ts > 0 下可逆。主对数只要求 A_d 无负实轴 / 零特征值。foh 的 `D_c = D_d − C_d F2 B_c`；与 c2d 的 FOH 公式逐项对应。`scipy` 没有 `d2c` 参考，真值通过已知连续系统构造离散输入来闭合。
- **负实轴 / 零特征值。** 离散 A 有负实轴特征值时 `logm` 返回非主 / 复对数；本实现不返回复数系统、也不模仿 MATLAB 加状态，直接报 `E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT`。tustin 对这两类特征值仍可用（除 A_d + I 奇异）。tustin 的负 / 零特征值用例用连续系统经 bilinear 公式构造，验证 `A_c = (2/T_w)(A_d−I)(A_d+I)⁻¹` 能恢复。
- **MIMO tf 输出 ss 的表示变化。** `minreal` 对 MIMO tf 返回 ss（发 `W.DOMAIN.REALIZATION_DEPENDENT`）；`d2c` 对 MIMO tf 的 `output_kind = same/tf` 逐元素反变换后仍为 tf，只有 `output_kind = ss` 时才返回块对角非最小 ss 并发 `W.DOMAIN.NONMINIMAL_REALIZATION`（与 c2d 一致）。
- **`tol` 的相对语义。** `ss` 的秩阈值是 `tol·σ_max`；tf/zpk 的根距离是 `tol·max(1,|p|,|z|)`。默认 `sqrt(eps)` 下，`ss_near_default_removed` 删去一个相对耦合 1e-10 的模态；同一系统 `tol = 1e-12` 时保留。`tf_near_default_kept`（零点 -0.5、极点 -0.50001）默认不消，`tol = 1e-4` 时消去。这是容差语义，不是后置条件失败。

**结果**

- 定向一致性 76 / 76（`minreal` 33 golden + 1 方法选择 + 3 默认值；`d2c` 32 golden + 1 方法选择 + 6 默认值）；全量一致性 2885 通过 / 0 失败 / 203 跳过（3088 例）；全量 182 种代理变异（含 6 个新变异）在本地通过，CI 再运行。
- `cargo test --workspace --release` 退出码 0（含 `minreal_example`、`d2c_example` 与全部 bridge / web 测试）；`validate_examples.py` 退出码 0（2259 个 golden 请求与全部示例）；roadmap 106 / 111（95%），97 个算子，43 个内核（39 已有、1 待新写、3 推迟），v0.5 还剩 5 个。

## v0.4.63-draft（2026-12-16）

起因：作者对 v0.4.61 复核列出的五件事的决定（2026-12-16）：① `intlinprog` 的空 `intcon`、② `deconv` 的输出长度都跟 MATLAB 一致；③ `deconv` 商增长时给 `r` 加警告；④ `residue` 的近重根改成 MATLAB 的做法；⑤ 收紧 `residue` 的一致性规则。

**③ 没有加警告，复核时的说法有误。** 实现时核对发现：v0.4.61 说“200 项随机 `u` 除以 2 次 `v` 时 `r` 的前向误差达 1e67”，这个误差是相对于 `‖u‖` 算的；那个例子里 `r` 本身约 1e83，相对于自身的误差约 2e-16，是准确的。商增长时余数通常同样增长，长除法对 `r` 的相对精度没有问题。只有当真实余数远小于被相消的项时，`r` 才相对不准，而这时的问题本身（余数对 `u` 的扰动）就是病态的，与 MATLAB 相同。按“误差估计超过 `1e-8·‖u‖`”加警告，会在 `r` 准确的情形（如 `s^60 + 1` 除以 `s − 10`）误报。因此没有加，列给作者再定。

**规范与实现改动**

| # | 算子 | 改动 |
|---|---|---|
| 1 | `optim.linear.intlinprog`（10.87 IL-1、IL-5） | 接受空 `intcon`，按 LP 求解（`kernels::milp` 去掉了空 `intcon` 的拒绝分支：根松弛本身就是整数可行的，无界时零目标的可行性搜索立即成功，报 `E.DOMAIN.UNBOUNDED`）；不再因空 `intcon` 报 `E.VALIDATION.SHAPE`。golden：`intcon_empty`（原为 SHAPE 错误）改为 `intcon_empty_is_lp`（成功，含连续变量取非整数值）与 `intcon_empty_unbounded`（UNBOUNDED） |
| 2 | `fit.poly.deconv`（10.89 DV-1–DV-3） | `u` 的前导 0 保留：`q` 长 `len(u) − n + 1`（`len(u) < n` 时为 `[0]`）、`r` 长 `len(u)`，同 MATLAB；`deconv([0 0 1 2 3], [1 1])` 给 `q = [0 0 1 1]`、`r = [0 0 0 0 2]`。`v` 的前导 0 仍去掉并发警告（MATLAB 对此报错，这里保持宽松）。golden 的 3 例与示例 `leading_zeros` 改为 MATLAB 长度；一致性规则按 MATLAB 长度检查 |
| 3 | `fit.poly.residue`（10.88 RE-2、RE-4–RE-7） | 重极点按 MATLAB `mpoles` 分组：按模从大到小，相距 ≤ `1e-3·|z₀|` 的根并为一组，取均值，再对 `a^(m−1)` 做 Newton 修正（`(s+1)³` 的均值 −1.0000027 → −1）；每组的留数由 Laurent 展开求（同 MATLAB `resi2`）。删去后置条件 `residues_resolved` 与 `W.ACCURACY.CLUSTERED_ROOTS`。`reconstruction_small` 改用分组后的模型分母 `Ã` 检查：`Ã` 与 `A` 的差、以及分子的重构，任一超过 1e-8 即失败——两个相距 5e-4 的不同极点被并为二重极点时（MATLAB 不提示），claim 为 unverified |
| 4 | 一致性规则（`rule_residue`、`parity_residue.rs`） | p、r、k 按分量相对误差比较：`|x − ref| ≤ 1e-8·max(|ref|, 1e-12·max|ref|)`（原为 `1e-8·max(1, |ref|)`，对小留数不起作用：v0.4.60 的算法在 15 次随机分母上最小留数误差 6e-5，原规则仍通过）。4 个重复极点用例改为按数值比较；新增 `near_repeated_grouped`（只核对分组与未验证）。新代理变异 `residue_small_r_wrong`（把最小的留数改动 1e-6 相对误差，范数意义下看不出），只有分量规则能抓住；`residue_overclaim` 改为在近重根例上谎报 `reconstruction_small` |
| 5 | 版本 | 三个算子各升 MINOR（G-2 / G-4，`EXTRA_BUMP_63`）：intlinprog 0.5.0 → 0.6.0，deconv 0.5.0 → 0.6.0，residue 0.5.1 → 0.6.0 |
| 6 | 文件头、12.2 | v0.4.63-draft |

**复核探针（修改后）**：`(s+1)²(s+2)`、`(s+1)³(s+3)`、`(s+2)⁴`、二重复共轭对的留数与精确值逐位一致或差 1 ulp，claim verified；15 / 25 次随机分母、模拟 Butterworth 4–20 阶、`s^N + 1`（N ≤ 40）的留数分量误差与 v0.4.61 相同（≤ 2e-8，Butterworth 20 阶）；Wilkinson 型 20 次多项式 reconstruction_small 失败，claim unverified。

**结果**

- 一致性 2809 通过 / 0 失败 / 203 跳过（3012 例）；变异测试 176 种全部按预期；`cargo test --workspace --release`、`validate_examples.py`、`write_manifests.py` 均退出码 0。

## v0.4.62-draft（2026-12-16）

起因：第 26 批，第 5 层的 `control.lti.balreal`（MATLAB 当前形式 `[sysb,g,TL,TR]=balreal(sys)`），把 `kernels::schur` 扩展出稳定 / 不稳定不变子空间；不新增内核。作者的决定（2026-12-16，两轮 AskUserQuestion）：只做 `balreal` 一个算子；按 MATLAB 处理不稳定模态（分离稳定部分，不稳定 / 边界模态 g = Inf）；要求输入实现最小，非最小报错；接受 ss/tf/zpk、连续 + 离散、MIMO；输出用当前 MATLAB 的 `TL`/`TR`（不输出旧 `T`/`Ti`）；稳定块在前、`g = [稳定 Hankel 奇异值降序…, Inf…]`；边界模态（连续 `Re λ = 0`、离散 `|λ| = 1`）算不稳定并发 `W.DOMAIN.UNSTABLE_SYSTEM`；稳定 / 不稳定分离放在现有 `kernels::schur` 里（内核总数仍 43）。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.90（新） | BL-1 … BL-8：LTI 输入与 `max_states = 100`；tf/zpk 先按可控标准型（MIMO 为块对角）；严格稳定判据与边界；稳定块在前、全阶 `TL`/`TR`、`g` 降序 + `Inf`；Gramian / 平衡 / 相似关系；最小实现与 `E.DOMAIN.NONMINIMAL_REALIZATION`；`n = 0` 平凡情形；错误 / 警告与非有限输出；TL/TR 非唯一；后置条件与阈值；限制 |
| 2 | 5.1 | 新错误码 `E.DOMAIN.NONMINIMAL_REALIZATION`（非最小实现；`retryable: true`，先最小化） |
| 3 | 文件头、第 10 章索引、12.2 | v0.4.62-draft；10.90；`balreal` 完成；下一批第 6 层 |
| 4 | 12.3、roadmap | 104 / 111（94%），95 个算子，43 个内核（39 已有、1 待新写、3 推迟）；`balreal` 完成，v0.5 还剩 7 个；`balreal` 依赖 `schur`、`lyap`、`svd`、`dense`、`op:ctrb/obsv`；`schur` 内核描述加入稳定 / 不稳定子空间 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::kernels::schur` | 新增 `StableSplit` / `stable_unstable_split`：有序复 Schur（复用 `complex_schur`）+ 酉 2×2 相邻交换（`complex_swap_adjacent`）+ 实部 / 虚部经 `svd_thin` 的稳定 / 不稳定不变子空间实正交基；全稳定 / 全不稳定 / 混合、缺陷 Jordan、复共轭对、边界；单元测试 |
| `aeoi-control::ctrb_obsv` | `num_rank` 改为 `pub(crate)`，新增 `minimal` 助手（复用同一 Krylov 矩阵与 SVD 数值秩）；`balreal` 的 BL-4 复用，不另写 |
| `aeoi-control::balreal`（新） | `control.lti.balreal`：稳定 / 不稳定分离、稳定块 Lyapunov（`lyap_refined`）、Cholesky + SVD 平方根平衡、`g` 降序 + `Inf`、全阶 `TL`/`TR`、边界 / 不稳定警告、非最小错误、`n = 0`、trust / guards；注册到 `aeoi-control::registry` |
| `scripts/write_manifests.py` | manifest / schema、`max_states = 100`、errors、warnings、`RECEIPT`（`aeoi:balreal:ordered-schur-lyap-sqrt-balance`）、`GUARDS` / `COVERAGE`、`NONFINITE_ALLOWED["/g"]`、DESC；`E.DOMAIN.NONMINIMAL_REALIZATION` |
| golden | `gen_golden_balreal.py`：24 例（18 成功、6 错误）。真值：scipy 有序实 Schur + Lyapunov + Cholesky/SVD；小规模稳定块用 60 位 mpmath 的 Kronecker Lyapunov 解交叉核对（相对差 ≤ 1e-10）。成功覆盖稳定连续一 / 二 / 复共轭 / MIMO / 缺陷 Jordan、离散一 / MIMO、tf / zpk / 前导 0 / 纯增益、混合（对角 / 耦合 / 复共轭 + 不稳定）、全不稳定、连续零边界、离散单位圆边界；错误覆盖非最小 ss、tf 零极点对消、improper、缺 system、A 非方阵、n = 101 |
| parity 与示例 | `parity_balreal.rs` + `reports/parity-balreal.json`（24 例，worst g 误差 1.5e-15、最坏误差 / 容差 7.1e-7）；`examples/control.lti.balreal` 的 5 个请求 / 响应、reference、`parity.yaml`；`examples.rs` 的 `balreal_example` |
| 一致性规则与变异 | `rule_balreal`：g 对 golden、TL·TR=I、相似关系、分块、运行器由返回的 ss 重算稳定 Gramian、稳定 / 不稳定特征值位置、警告；3 个代理变异 `balreal_g_wrong`、`balreal_TL_wrong`、`balreal_unbalanced` |
| 文档 | `profiles/10.90-balreal.md`；README（104 / 111、95 个算子、2531 个 golden、2807 通过）；`conformance/README.md`（84 / 95 个算子有规则，175 种代理改写）；`docs/reference-impl.md`、`docs/testbench.md`；用户技能目录 95 个；`aeoi-bridge::select` 的 95 工具注释与控制组标题 / 关键词；`spec-src.md`；roadmap 重新生成；`reports/receipts.json` 随测试更新 |

**开发中发现的问题**

- **`g` 的输出编码。** 第一版把 `g` 写成裸数组 `[0.5, "Inf"]`，而 output schema 的 `g` 是 Matrix；定向一致性里 18 个成功用例全部在 schema 校验处失败。改为 `dense_real_nd(&[n], &g)`（`{"dtype":"f64","shape":[n],"data":[…]}`），与矩阵 / 向量输出约定一致；golden / 示例 / 一致性规则的 `g_ref` 仍是数组，由规则解码。
- **TL/TR 与 `sysb` 不唯一。** 状态符号、重奇异值对应的次序、平衡变换的左右约定都会改变它们；因此 golden 存 `g_ref`、`ss_ref`（原实现的 A/B/C/D），规则验证 `TL·TR=I`、`A_b=TL·A·TR` 等相似关系、稳定块在前且交叉块为零、稳定 Gramian = diag(g)、稳定 / 不稳定特征值位置，**不**逐元素比较 TL/TR。参考实现自身仍是 `bitwise`；一致性接受别的合法平衡实现。
- **稳定 / 不稳定的边界。** 按作者选择，稳定只取严格 `Re λ<0` / `|λ|<1`；虚轴 / 单位圆上的模态按不稳定处理，`g=Inf` 并发 `W.DOMAIN.UNSTABLE_SYSTEM`。全稳定时不重排（`TL` 就是平衡变换）；全不稳定时不重排、`TL=TR=I`、`g` 全 `Inf`；只有混合系统才走 `stable_unstable_split`。
- **最小实现的判定。** 输入最小性用与 `control.analysis.ctrb_obsv` 相同的 Krylov 矩阵 SVD 数值秩（`max(行,列)·ε·σ_max`）；稳定块再检查 `g_min ≤ max(n_s,1)·u·g_max`。MIMO tf 先转块对角可控标准型，通常非最小，会报 `E.DOMAIN.NONMINIMAL_REALIZATION`；需要 MIMO 时提供最小 ss。`n=0` 的纯增益允许（`g=[]`、`TL=TR=[]`、`B` 为 `[0,m]`、`C` 为 `[p,0]`）。
- **`op:ctrb/obsv` 的依赖名。** `roadmap/targets.py` 的 MATLAB 行名是 `ctrb/obsv`（不是 `ctrb_obsv`），依赖里写 `op:ctrb_obsv` 会被 roadmap 生成器报 `unknown dependency`；已改为 `op:ctrb/obsv`。内核总数不变（`schur` 仍是 43 个之一）。
- **truth 交叉核对。** scipy 的有序实 Schur / Lyapunov / Cholesky 是独立参考；对小规模稳定块另用 60 位 mpmath 解 Kronecker 形式的 Lyapunov 方程，算 `sqrt(eig(Wc·Wo))`，与 scipy 的 g 相对差 ≤ 1e-10（生成器内断言）。`control.lti.balreal` 的真值不是 MATLAB 的结果。
- **`g` 的 `"Inf"` 是合法输出。** 已在 `nonfinite_allowed` 登记 `/g`；`all_finite` 后置条件把 `+Inf` 的 `g` 视为合法，`TL`、`TR`、`system` 仍必须有限。`balanced` 只检查稳定块；`ns=0` 时为真（空稳定块）。
- **警告不使 claim 变成 unverified。** 有 `W.DOMAIN.UNSTABLE_SYSTEM` 时输出仍 verified；它是定义域 / 范围警告，不是后置条件失败。非 ss 输入的 `W.DOMAIN.REALIZATION_DEPENDENT` 同理。

**结果**

- 24 个新 golden：18 成功、6 错误。`parity_balreal` 24 / 24；最坏 g 相对误差 1.5e-15，最坏误差 / 容差 7.1e-7（TL·TR、相似关系、分块、平衡 Gramian 均在 1e-8 以内）。
- 定向一致性 25 / 25（24 golden + 1 方法选择；没有默认值字段）；全量一致性 2807 通过 / 0 失败 / 203 跳过（3010 例）；全量 175 种代理变异（含 3 个新变异 `balreal_g_wrong`、`balreal_TL_wrong`、`balreal_unbalanced`）在本地通过，CI 再运行。
- `cargo test --workspace --release` 退出码 0（含 `parity_balreal`、`balreal_example` 与 bridge/web 测试）；`validate_examples.py` 退出码 0（2194 个 golden 请求与全部示例）；roadmap 104 / 111（94%），95 个算子，43 个内核（39 已有、1 待新写、3 推迟），v0.5 还剩 7 个。

## v0.4.61-draft（2026-12-16）

起因：复核 v0.4.59（`intlinprog`）与 v0.4.60（`residue`、`deconv`），两批都由 DeepSeek Harness 实现。全套验证在复核前通过：一致性 2780/0/203，172 种变异全量运行全部按预期。`intlinprog` 与 `deconv` 没有发现正确性问题；`residue` 对小留数的精度不足，本版修正。

**复核结果**

- `intlinprog`：随机 300 题（2–8 个变量，混合整数 / 连续，含等式约束、非整数目标系数）与 scipy HiGHS `milp` 的最优值全部一致。边界情况也都正确：不可行、无界、`lb = ub`、`f = 0`、整数界非整数、系数 1e±8、1e6 背包、`f` 为 1e200（scipy 失败，本实现正确）、25 变量背包（12 万节点）。
- `deconv`：随机、前导 0、常数除式、量级 1e±300 都对精确有理数长除法一致（约 1e-16）。
- `residue`：极点与留数的范数意义上的精度都好（与 60 位真值的范数相对误差 ≤ 3e-11），但**小留数的分量相对精度会丢**：15 次随机实极点的分母，最小的留数（约 1e-8，最大约 6e4）相对误差 6e-5；24 次的一个分母，量级 1e-23 的留数相对误差 9e5；claim 都是 verified。原因是留数在系数空间的共轭 Vandermonde 系统上求，该系统对小留数病态，而重构后置条件同样在系数空间检查，查不出来。MATLAB `residue` 与 scipy 对单极点是逐个直接求的。另外重构后置条件的分母是 `max(1, ‖B‖∞)`，不随尺度变化：极点在 1e100 量级时正确结果也判失败。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.88 RE-2 | 单极点的留数直接按 `N(p_j)/Π_{g≠j}(p_j − p_g)^{m_g}` 求（乘积按尾数 × 2^e 累积），精确共轭极点取精确共轭留数；精确零根组由 `N/Q` 在 0 处的幂级数求；系统解只留给非精确簇（已标为未验证）与直接公式不有限的情形 |
| 2 | 10.88 RE-4 | `reconstruction_small` 的分母改为 `max(‖B‖∞, S)`，S 为各次系数上被求和项的模之和的最大值 |
| 3 | 文件头、12.2 | v0.4.61-draft |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::poly::residue` | 直接公式（`direct_simple_residue`）与零根组的幂级数；重构残差按被求和项的大小归一；新单元测试 `residue_simple_poles_componentwise`（`1/(s^24+1)` 的 24 个留数逐个 ≤ 1e-13 相对误差、共轭精确、`1/(s²(s+2))` 的零根组） |
| golden | `gen_golden_residue_deconv.py` 加 `random_coeffs_deg15`、`random_coeffs_deg15_numerator`：真值为存储系数的 60 位根与 `b(p)/a'(p)`；用原环境（py 3.10.13）生成，其余文件不变 |
| 版本 | `fit.poly.residue` 0.5.0 → 0.5.1（PATCH，G-3；`EXTRA_BUMP_61`） |

复核后的精度（与 60 位真值的分量相对误差，旧 → 新）：15 次随机 6.4e-5 → 9.4e-12；24 次 8.6e5 → 6.5e-12；25 次随机 4.1e4 → 3.4e-9（旧的重构后置条件失败，新的通过）；模拟 Butterworth 20 阶 5.0e-8 → 1.9e-8（scipy 2.3e-7）。`(s+1e100)(s+2e100)` 由误判未验证改为 verified。

**一致性规则未改**：`rule_residue` 的容差是 `1e-8·max(1, |ref|)`，旧实现的误差都落在小留数上，绝对值远小于 1e-8，所以新加的两例也抓不住旧实现；它们作为直接公式的回归用例保留。要让套件要求分量相对精度，需要改规则（列给作者）。

**列给作者的约定类事项（未改）**

1. `intlinprog` 的 `intcon` 为空时报 `E.VALIDATION.SHAPE`；MATLAB 允许空 `intcon`，按 LP 求解。
2. `deconv` 按 T-6 去掉 `u` 的前导 0 后再定长度：`deconv([0 0 1 2 3], [1 1])` 返回 `q` 长 3、`r` 长 3，MATLAB 返回长 4 与 5（profile DV-1 已写明这个差别）。
3. `deconv` 的 claim 依据的是后向重构残差：商的系数增长很快时（200 项随机 `u` 除以 2 次 `v`），`r` 的前向误差可达 1e67（相对于 `‖u‖`）而 claim 仍为 verified。MATLAB 的 `deconv`（`filter`）同样不稳定；可以在 `‖v‖‖q‖ ≫ ‖u‖` 时加警告。
4. `residue` 对非精确重极点簇标为未验证（实现者自定，超出作者原先的选项）；MATLAB 按 1e-3 的容差把近重根当作重根，返回重数形式的留数。
5. `intlinprog` 的已知边界（如实报错，不是错误结果）：变量取值接近 1e15 时，绝对整数容差 1e-5 失去意义，分支定界不收敛，报 `E.RESOURCE.COMPUTE_LIMIT`；连续域无界、整数不可行的等式（如 `2x − 2y = 1`）跑满节点约 11 秒后报 `E.RESOURCE.COMPUTE_LIMIT`，没有 MATLAB 预处理那样的 gcd 判定。

## v0.4.60-draft（2026-12-16）

起因：第 25 批，第 5 层的 `fit.poly.residue`（MATLAB `residue` 正向形式）与 `fit.poly.deconv`（两输入多项式长除法），都复用 `aeoi-core::poly`，不新增内核。作者的决定（2026-12-16，经 AskUserQuestion）：`residue` 只做正向 `[r,p,k]`，不返回重数、不做 `residue(r,p,k)` 逆向，极点按 `fit.poly.roots` 顺序、重极点相邻、同一重极点的留数按低次到高次；`deconv` 只做两输入长除法，字段用当前 MATLAB 文档的 `u`（被除式）/`v`（除式），去掉前导 0，q 长 `max(1, m−n+1)`、r 补零到 m。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.88（新） | RE-1 … RE-7：实数 b/a；`max_degree = 200`；`W.VALIDATION.LEADING_ZEROS_STRIPPED`；极点用 `poly::roots` 并按根包含圆盘分簇；重复极点留数低次到高次；直项 / 零分子 / 常数分母；`reconstruction_small`、`residues_resolved`、`all_finite`；非精确簇 `residues_resolved = false`、claim `unverified`；`E.NUMERICAL.SINGULAR` / `NON_FINITE_EVALUATION` / `OVERFLOW` |
| 2 | 10.89（新） | DV-1 … DV-6：实数 u/v；`max_degree = 500`；前导 0 去掉；q/r 长度与补零、m < n 与常数除式；`reconstruction_small`（≤ 1e-10）、`all_finite`；`E.NUMERICAL.OVERFLOW`；只做长除法（不支持 3 参数 least-squares） |
| 3 | 文件头、第 10 章索引、12.2 | v0.4.60-draft；10.88、10.89；下一批建议 `control.lti.balreal`，随后第 6 层 |
| 4 | 12.3、roadmap | 103 / 111（93%），94 个算子，43 个内核（39 已有、1 待新写、3 推迟）；`residue`、`deconv` 完成；`poly` 内核扩展长除法 / 部分分式；v0.5 还剩 8 个；没有新增错误 / 警告码 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::poly` | 新增 `deconv`（降幂长除法；q/r 长度与补零）、`ResidueResult` / `ResidueError` / `residue`（`roots` + `inclusion_radii` / `disc_components` 分簇；共轭 Vandermonde 系统用实 2n×2n 块形式 + `kernels::dense` LU / 精化；系数重构残差）；新增 deconv / residue 单元测试 |
| `aeoi-numeric::residue`（新） | `fit.poly.residue`：校验、前导 0 警告、极点 / 留数 / 直项、簇警告、`residues_resolved` / `reconstruction_small` / `all_finite`、trust / guards；只做正向、不返回重数 |
| `aeoi-numeric::deconv`（新） | `fit.poly.deconv`：`u/v` 校验、前导 0 警告、长度与补零、`conv(v,q)+r` 后验残差、trust / guards；零除式 `E.VALIDATION.ZERO_DENOMINATOR` |
| `scripts/write_manifests.py` | 两个 manifest / schema、limits（200 / 500）、errors、warnings、RECEIPT（`aeoi:residue:roots-confluent-vandermonde`、`aeoi:deconv:polynomial-long-division`）、GUARDS / COVERAGE、DESC；`residues_resolved` 后置条件 |
| golden | `gen_golden_residue_deconv.py`：deconv 29 例（17 成功、12 错误；精确有理数长除法 + 重构）；residue 29 例（14 未 flag 成功、4 个重复极点 flag、11 错误；已知整数根 / 共轭对 + 60 位 mpmath 留数 + 重构核对，简单极点用 scipy 交叉核对） |
| parity 与示例 | `parity_deconv.rs` / `parity_residue.rs` 与 `reports/parity-{deconv,residue}.json`；`examples/fit.poly.{residue,deconv}` 的请求 / 响应 / reference / `parity.yaml`；`examples_numeric` 的 `deconv_example`、`residue_example` |
| 一致性规则与变异 | `rule_deconv`（长度、`conv(v,q)+r`、精确真值、前导 0 警告）；`rule_residue`（极点分组、p/r/k 真值、B/A 重建恒等式、`residues_resolved` flag）；6 个代理变异 `deconv_q_wrong`、`deconv_r_wrong`、`residue_r_wrong`、`residue_p_wrong`、`residue_k_wrong`、`residue_overclaim` |
| 文档 | `profiles/10.88-residue.md`、`profiles/10.89-deconv.md`；README（103 / 111、94 个算子、2505 个 golden、2780 通过）；`conformance/README.md`（83 / 94 个算子有规则，172 种代理改写）；`docs/reference-impl.md`、`docs/testbench.md`；用户技能目录；`aeoi-bridge::select` 的 94 工具注释与 `fit` 标题；网页直接计算 `FN` 加 `residue` / `deconv`；roadmap 重新生成；`reports/receipts.json` 随测试更新 |

**开发中发现的问题**

- **重极点 / 近重根不能只靠系数重构残差判断。** 对 `a = (s+1)(s+1+1e-7)`，把两个根合成一个二重极点（中心 −1.00000005）时，系数重构残差只有 ~1e-15，但真正的留数是 ±1e7 量级、两个极点并未分辨。于是增加后置条件 `residues_resolved`：有非精确重极点簇时为 false，发 `W.ACCURACY.CLUSTERED_ROOTS`、claim `unverified`，r/p/k 仍返回但不可依赖；精确零根（末尾 0 系数组成的重根）不算簇，仍可 verified。这个 flag 是作者选项之外的实现决定，检查者需复核是否接受。
- **`deconv` 的前导 0 与长度按 T-6 处理。** 去掉最高次精确 0 后，q/r 长度按去掉后的 m、n 计算，r 补零到 m；MATLAB 对带前导 0 的输入可能按原始长度给出不同长度的 r。profile 已写明约定；不把原始长度当作结果。
- **零分子保留分母极点。** `b = 0`、`a` 非常数时返回 a 的极点与全 0 留数、直项为空（但 `residues_resolved` 仍按是否有簇判断）；常数分母时直项为 `[0]`。这是按“部分分式展开的极点集合由分母给出”的约定，已写进 profile；MATLAB 对零分子的具体输出未实跑核对。
- **重极点的极点值来自 roots 的簇平均。** `(s+1)²` 的 p 可能算成 −0.9999999999999998、`(s²+1)²` 的 p 实部可能 ~1e-9；这些用例已按 `residues_resolved = false` 只检查分组与 flag，不比较数值。孤立极点 / 精确零根的 p/r 与真值在 T2 内。
- **truth 的核对方式。** 初版用 `Σ r_i/(s−p_i)` 核对重极点，漏了幂次；改为按组使用 `r/(s−p)^k`，并在 60 位下核对 `B/A`。该错误只影响生成器的自检，不进入算子。
- **scipy `residue` 只用于简单极点交叉核对。** 重极点 / 聚簇不拿 scipy 当真值；golden 的重复极点真值来自已知整数分解 + 60 位留数，且这些用例按 flag 不比较数值。
- **直项 `k` 的乘法方向。** 重构时 `a_asc` 与 `k` 的幂次方向一开始相反，导致非真分式的重构残差为 1/3；已把 `k` 反转成升幂后再与 `a_asc` 卷积，非真分式现在 `reconstruction_small = true`。错误只在实现内部，golden 真值未依赖它。

**结果**

- 58 个新 golden 全部通过：deconv 29 例（17 成功、12 错误），residue 29 例（14 未 flag 成功、4 个重复极点 flag、11 错误）。`parity_deconv` 29 / 29，最大 q/r 误差只用了各自容差的 `3.3e-7`；`parity_residue` 29 / 29，未 flag 用例最大 p/r/k 误差只用了容差的 `2.0e-7`，4 个重复极点用例只核对分组与 flag。
- 定向一致性 60 / 60（29 + 29 golden 与 2 个方法选择用例；两个算子都没有默认值字段）；全量一致性 2780 通过 / 0 失败 / 203 跳过（2983 例）；6 个新增代理变异均按预期失败（全量 172 种由 CI 运行）。
- `cargo test --workspace --release` 退出码 0；`validate_examples.py` 退出码 0（2169 个 golden 请求与全部示例）；`cargo test --release -p aeoi-bridge -p aeoi-web` 通过；roadmap 103 / 111（93%），94 个算子，43 个内核（39 已有、1 待新写、3 推迟），v0.5 还剩 8 个。

## v0.4.59-draft（2026-12-16）

起因：第 24 批，`optim.linear.intlinprog`（MATLAB `intlinprog`，新内核 `milp` 复用 `lp`）。作者的决定（2026-12-16，经 AskUserQuestion）：输入用 MATLAB 字段 `f/intcon/A/b/Aeq/beq/lb/ub` + Matrix 编码，`intcon` 1-based；纯分支定界 + 平坦选项（`integer_tolerance`、`relative_gap_tolerance`、`max_nodes`，时间用 `exec.timeout_ms`），不支持 `x0` / MATLAB options 对象 / cuts / presolve；达到节点 / 时间上限且已有整数可行解时返回该解，`optimal=false`、claim `unverified`；输出用平坦字段并回显 `intcon` 与生效容差。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.87（新） | IL-1 … IL-6：MATLAB 字段与 Matrix 编码、`intcon` 1-based 且互异；缺省边界 ±Inf（同 MATLAB）；纯分支定界（复用 `kernels::lp`）；整数容差缺省 1e-5、相对间隙容差缺省 1e-4、`max_nodes` 缺省 1e7；根 LP 无界时用目标 0 的可行性 B&B 区分无界与不可行；`x/fval/relative_gap/absolute_gap/optimal/nodes/lp_iterations/bounds_used` 与容差回显；`primal_feasible` / `integer_feasible` / `proven_optimal` / `all_finite` 后置条件；无可行解时 `COMPUTE_LIMIT` / `TIMEOUT` |
| 2 | 文件头、第 10 章索引、12.2 | v0.4.59-draft；10.87；下一批建议第 5 层 `fit.poly.residue` / `fit.poly.deconv` / `control.lti.balreal` |
| 3 | 12.3、roadmap | 101 / 111（91%），92 个算子，43 个内核（39 已有、1 待新写、3 推迟）；`milp` 完成；v0.5 还剩 10 个；4 个大项仍在 v0.5 之后。没有新增错误 / 警告码 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::kernels::milp`（新） | 分支定界：复用 `kernels::lp` 的 LP 松弛；best-bound、most-fractional、并列取最小列号、低分支先；整数容差与相对间隙；无 cuts / presolve；根 LP 无界时用目标 0 的可行性分支定界（可行→UNBOUNDED，不可行→INFEASIBLE）；4 个单元测试（分支、上限、根 LP 无界、超时） |
| `aeoi-numeric::intlinprog`（新） | `optim.linear.intlinprog`：校验 Matrix 输入与 1-based `intcon`、稀疏 A/Aeq 稠密化并警告、`max_variables = 200` / `max_constraints = 400`；执行、后置条件、trust、节点 / 时间上限行为、整数 / 相对间隙容差、溢出与资源错误 |
| `scripts/write_manifests.py` | 两个 schema、`MAT_NF_F`（`bounds_used` 的 ±Inf）、`sparse_support`（A/Aeq）、limits、errors、RECEIPT（`aeoi:intlinprog:branch-and-bound-simplex`）、GUARDS / COVERAGE、`nonfinite_allowed`（`/bounds_used/lb`、`/bounds_used/ub`）、DESC |
| golden | `gen_golden_intlinprog.py`：43 例（22 最优、1 个 `max_nodes=2` 的 flagged 上限、20 错误：14 校验 / 5 域 / 1 个 `max_nodes=1` 资源上限）；真值用 scipy `optimize.milp`（HiGHS、`mip_rel_gap=0`），有界整数变量用枚举 + `linprog` 交叉核对；另有随机用例和 sparse A |
| parity 与示例 | `parity_intlinprog.rs` 与 `reports/parity-intlinprog.json`（43 例）；`examples/optim.linear.intlinprog` 的 4 个请求（MATLAB 示例、二元背包、`max_nodes=2` 上限、整数不可行）、`reference.python-control.json` 与响应；`examples_numeric` 的 `intlinprog_example` |
| 一致性规则与变异 | `rule_intlinprog`（fval = fᵀx、尺度化原始可行性、整数性、间隙公式、回显、上限 flag、与 scipy 最优值的间隙 / 整数容差比较）；3 个代理变异 `intlinprog_fval_wrong`、`intlinprog_x_infeasible`、`intlinprog_overclaim` |
| 文档 | `profiles/10.87-intlinprog.md`；README 进度（101 / 111、92 个算子、39 个已有内核、2447 个 golden、2720 通过）；`conformance/README.md`（81 / 92 个算子有规则，166 种代理改写）；`docs/reference-impl.md`、`docs/testbench.md`；用户技能目录；`aeoi-bridge::select` 的 92 工具注释；roadmap 重新生成 |

**开发中发现的问题**

- **scipy `milp` 对无界与不可行都返回 status 4。** 它不能区分 `E.DOMAIN.UNBOUNDED` 和 `E.DOMAIN.INFEASIBLE`；golden 的两个根 LP 无界用例按构造分类，并用接口的可行性分支定界行为验证，不把 scipy 的 status 当域错误真值。
- **根 LP 无界不等于整数问题无界。** 例如 `min −x₂, 2x₁ = 1, x₁ ∈ ℤ`：LP 松弛可行且无界，但 MILP 不可行。直接报 `E.DOMAIN.UNBOUNDED` 会错。本实现先用目标 0 的可行性分支定界判断整数可行性：可行→UNBOUNDED，不可行→INFEASIBLE；两个方向都有 golden。
- **整数容差是建模语义。** 根 LP 解里 `intcon` 分量可以只在 `integer_tolerance` 内接近整数；因此 `optimal=true` / `relative_gap=0` 是相对该容差与相对间隙容差的 a posteriori 证书，不是对 LP 舍入误差的形式化证明。profile 已写明；一致性规则在 golden 最优值的下侧允许 `integer_tolerance·Σ|f|`、上侧允许 `relative_gap_tolerance·(|fval|+1)`。
- **`lp_iterations` 的口径。** `lp::solve` 的 `Infeasible` / `Unbounded` 错误不带迭代数，因此该字段只累计成功 LP 松弛的单纯形迭代；`nodes` 则计入所有已求解节点。profile 写明，避免把它当“总迭代数”。
- **scipy 缺省边界是 x ≥ 0，MATLAB 是自由变量。** 生成器与算子都显式使用 ±Inf；`upper_bound_only`（缺省下界 −Inf）用例验证。
- **网页直接计算 `FN` 未加 `intlinprog`。** 这与现有 `linprog` / `fitlm` 一致：该小解释器目前不包含优化算子，且 `intlinprog` 的正常调用带矩阵 / 可选参数组。文档已注明。

**结果**

- 43 个新 golden 全部通过（22 最优、1 个 flagged 节点上限、20 错误）；`parity_intlinprog` 43 / 43，最大 fval 误差只用了各自容差的 `1.4e-7`。
- 定向一致性 53 / 53（43 golden + 9 默认值 + 1 方法选择）；全量一致性 2720 通过 / 0 失败 / 203 跳过（2923 例）；新增 3 个代理变异均按预期失败（全量变异 166 种由 CI 运行）。
- `cargo test --workspace --release` 退出码 0（含 `milp::tests` 4 / 4、`parity_intlinprog` 43 / 43、`intlinprog_example`）；`validate_examples.py` 退出码 0（2115 个 golden 请求与全部示例）；`write_manifests.py`、`roadmap/targets.py`、`build_spec.py` 一致，`spec-v0.4.md` 无未展开 include。参考实现一致性中的 golden 内核对：`golden/python-control` 1464、`golden/mpmath` 983、运行器派生 476（384 个默认值、92 个方法选择）。
- roadmap：101 / 111（91%），92 个算子，43 个内核（39 已有、1 待新写、3 推迟）；v0.5 还剩 10 个。

## v0.4.58-draft（2026-12-15）

起因：按分工（实现由别的 AI 做，Claude 会话检查）复核 v0.4.57（DeepSeek Harness 的 `geig` / `fitlm`）。全套验证通过，`fitlm` 在常规与边界输入上对 mpmath 真值约 1e-15（病态设计的误差与 κ·u 相称），没有发现问题；`geig` 发现三处正确性问题，本版修正。

**发现的问题（geig）**

1. **‖A‖/‖B‖ 极端的一般铅笔。** 只做整体缩放时，EISPACK `qzit` 的位移量对 `a/b` 是二次的：随机 5×5 铅笔 `A·1e80, B·1e-80`（特征值约 1e160，可表示）报 `E.NUMERICAL.OVERFLOW`；`A·1e-200, B` 的右特征向量下溢成 NaN。v0.4.57 自测的 `1e±100` 相对量级用例是 2×2 三角铅笔，碰不到这条路径。
2. **共轭对不精确共轭，GG-3 的“虚部为正在前”不成立。** `qzval` 给一对的两个成员不同的 `beta`，`alpha/beta` 只在舍入意义下共轭；排序按 `(Re, |Im|)` 时，实部小一个末位的负虚部成员排到前面。随机铅笔 225 对里 216 对不是精确共轭，其中约一半负虚部在前。一致性规则只做字典序比较，没抓到。
3. **`residual_small` 对 NaN 失明。** 残差取最大值用 `f64::max`，NaN 被跳过；上面第 1 条的 NaN 特征向量仍得到 `residual_small = true`（只是框架的 E-11c 兜底把结果标成了未验证）。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.85 GG-2 | 整体缩放改为 `A`、`B` 分别按 2 的偶数次幂缩放到 `[1/2, 2]`（同 LAPACK dggev / dhgeqz 的做法）；`beta > 0` 而 `alpha/beta` 超出 f64 范围时报 `E.NUMERICAL.OVERFLOW`，不报成 `Inf` |
| 2 | 10.85 GG-3 | 共轭对精确共轭：一对共用虚部为正成员的 `beta`，另一个 `alpha` 取精确共轭 |
| 3 | 10.85 GG-5 | 残差为 NaN 或无穷时 `residual_small` 为 false |
| 4 | 文件头、12.2 | v0.4.58-draft |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::kernels::qz` | 分别缩放（`scale_pow2` 分两步乘回，避免因子本身溢出）；输出时把共轭对规范为精确共轭；新单元测试 `separate_scaling_and_exact_conjugate_pairs`（四种量级组合）；EISPACK 状态机翻译留下的 unused-assignment 警告用 `#[allow]` 标注 |
| `aeoi-numeric::geig` | NaN 感知的残差最大值；有限特征值溢出的检查 |
| golden | `gen_golden_geig.py` 加 `general_ratio_huge`（4×4 一般铅笔 `A·1e80, B·1e-80`）、`general_A_tiny`（`A·1e-200, B`）；用原环境（py 3.10.13、numpy 1.26.3、scipy 1.12.0）生成，其余文件不变 |
| 一致性规则与变异 | `rule_geig` 的排序检查加上共轭对检查（非实值必须成对相邻、正虚部在前、第二个与第一个的共轭相差 ≤ 1e-10·\|λ\|）；新代理变异 `geig_pair_flipped`（把一对换成负虚部在前并把其实部压低一个末位，字典序仍成立）。用旧二进制验证：新规则下 `general_*` 两例失败 |
| 版本 | `linalg.decomp.geig` 0.5.0 → 0.5.1（PATCH，G-3；`EXTRA_BUMP_57`）：常规输入的结果只在共轭对成员的末位变化 |

**结果**

- 一致性 2667 通过 / 0 失败 / 203 跳过（2870 例）；变异测试 163 种全部按预期（本地全量运行；v0.4.57 只在本地定向跑了新增的 6 种）；`cargo test --workspace --release`、`validate_examples.py`、`write_manifests.py` 均退出码 0。
- 复核探针：`A`、`B` 各自 1e±300、相对 1e±300 的随机铅笔对 scipy 约 1e-15；奇异 B（末行 / 首列为 0、秩 2、`B = 0`）、奇异铅笔、`n = 1`、`n = 200` 正确；近奇异 B 的大特征值（条件差）与 mpmath 差 3.5e-3，scipy 差 5.7e-3，属问题本身的病态。
- 未改、列给作者的事项：`fitlm` 在 `y` 乘 1e±200 时 SSE / SST 下溢或上溢，统计量变为 0 / NaN 并如实标为未验证（MATLAB 同样会溢出），可以改为先按 `max|y|` 缩放（作者决定不改）。
- 依赖表（作者 2026-12-15 同意）：`qz` 内核在 `roadmap/targets.py` 里的依赖由 `dense`、`schur` 改为 `[]`——EISPACK 的 QZ 四个子程序自包含，不调用 Hessenberg / QR 内核；它与 schur 同属 Francis 型迭代，但每步变换要同时作用于 A、B 并保持 B 上三角，不能复用 schur。`qz` 落到第 0 层，`geig` 由第 4 层落到第 1 层。这不涉及 RI-1：QZ 内部的变换不是别的算子的计算。

## v0.4.57-draft（2026-12-15）

起因：第 23 批的两个目标：第 4 层的广义特征值 `linalg.decomp.geig`（`eig(A, B)`，新内核 `qz`）与线性回归模型摘要 `stats.regression.fitlm`（复用 `linreg` / `dist` / `sum`；依赖由 `op:regress` 改为这三个内核后位于层 3）。作者的决定（2026-12-15）：`geig` 取 MATLAB 语义（接受奇异 B；无穷/不定特征值用 `Inf` / `NaN`，另回显有限的 `alpha`、`beta`；默认返回右特征向量）；`fitlm` 默认自动加截距，支持 `intercept = false`，NaN 行整行跳过，输出系数、标准误、t、p、R²、调整 R²、RMSE、SSE、SST、SSR、残差自由度、F 与 p，并给出系数名。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.85（新） | GG-1 … GG-6：实方阵 `1 ≤ n ≤ 200`；EISPACK QZ（`qzhes` / `qzit` / `qzval` / `qzvec`）；整体按 2 的偶数次幂缩放；`beta ≤ n·epsb` 按 0 分类；`values = alpha/beta`，无穷为 `Inf`、不定为 `NaN`；排序为有限值 `(Re, |Im|)` 升序、共轭对正虚部在前，然后 Inf、NaN；`residual_small` 为后置条件（不定特征值存在时为 false） |
| 2 | 10.86（新） | FL-1 … FL-8：设计矩阵 `[1, X]` 或 `X`；NaN 行跳过；秩亏报 `E.VALIDATION.RANK_DEFICIENT`（`column` 从 0 起、`term`）；`SSE`、`SST`、`SSR`、`R²`、调整 R²、RMSE、t、F 与 p；无截距时 MATLAB 约定 `SST = Σy²`、F 对比零模型、分子自由度 `p`；`statistics_resolved`、`backward_stable`、`all_finite` 后置条件 |
| 3 | 12.2、12.3 | 下一步与 roadmap：100 / 111（90%），91 个算子，43 个内核（38 已有、2 待新写、3 推迟）；4 个大项仍在 v0.5 之后；`qz` 完成；`fitlm` 的依赖由 `op:regress` 改为 `linreg`、`dist`、`sum`（层从 4 变为 3） |
| 4 | 文件头、第 10 章索引 | v0.4.57-draft；10.85、10.86 两个新 profile。没有新增错误码或警告码 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::kernels::qz`（新） | EISPACK `qzhes` / `qzit` / `qzval` / `qzvec` 的 Rust 移植，内部数组 1-based；`max(|A|,|B|)` 超出 `[2^−450, 2^450]` 时按精确的 2 的偶数次幂整体缩放（指数从位模式取，不经数学库，同 v0.4.56 的 Schur 缩放）；`qzval` 后 `beta ≤ n·epsb` 按 0；返回 `alpha`、`beta` 与右特征向量。含旋转 / 奇异 B / 奇异铅笔单元测试 |
| `aeoi-numeric::geig`（新） | `linalg.decomp.geig`：校验、输出排序、`values` 的非有限编码（自定义 schema）、`alpha` / `beta`、结构 / 排序回显、`residual_small` 与 trust / guards |
| `aeoi-numeric::fitlm`（新） | `stats.regression.fitlm`：复用 `linreg::ls_fit`、`dist` 的 t / F 尾概率、`sum::neumaier`；设计矩阵与秩错误、无截距统计、`statistics_resolved`、trust / guards；`max_columns = 500`、`max_rows = 1 000 000` |
| `scripts/write_manifests.py` | 两个 manifest、输入输出 schema、`MAT_NF_C`（c128 分量的 NonFinite）、DESC、RECEIPT、GUARDS、COVERAGE、`nonfinite_allowed`（geig `/values`；fitlm `/t`、`/p_values`、`/r_squared`、`/adjusted_r_squared`、`/f_statistic`、`/f_p_value`）、错误 / 警告列表 |
| golden | `gen_golden_geig.py`：36 例（26 成功、10 错误）；`gen_golden_fitlm.py`：23 例（13 成功、10 错误）。真值用 mpmath 60 位：geig 用 `B⁻¹A` 或移位反演，奇异铅笔用正则子铅笔；fitlm 用正规方程与不完全 Beta。scipy / numpy 交叉核对；同时写示例请求与 reference |
| parity | `parity_geig.rs`、`parity_fitlm.rs`；报告 `reports/parity-geig.json`、`reports/parity-fitlm.json` |
| 一致性规则与变异 | `rule_geig`（值、排序、alpha/beta、从请求重算投影残差、非有限分类）；`rule_fitlm`（列缩放 `b` 扰动界、统计量、回显、flagged 情形）；6 个代理变异：`geig_value_wrong`、`geig_vectors_swapped`、`geig_beta_negative`、`fitlm_b_wrong`、`fitlm_se_wrong`、`fitlm_r2_wrong` |
| 示例与文档 | `examples/linalg.decomp.geig`（对称对、奇异 B、错误）；`examples/stats.regression.fitlm`（基本、无截距、NaN 行、错误）；两个 `parity.yaml`；`profiles/10.85-geig.md`、`profiles/10.86-fitlm.md`；`spec-src.md`、`README.md`、`conformance/README.md`、`docs/reference-impl.md`、用户技能目录；roadmap 重新生成 |
| 测试台与网页 | `aeoi-bridge::select` 的统计关键词加入 `fitlm`；网页直接计算 `FN` 的 `eig` 支持第二个参数 `B`（动态选择 `linalg_decomp_geig`）；`fitlm` 返回模型对象，直接计算器没有对应变量类型，因此没有加入 `FN` |

**开发中发现的问题**

- **EISPACK 对奇异 B 的 beta 分类比 LAPACK 宽松。** 对一个随机奇异 B（最后一行全 0），EISPACK 的 `beta` 可能是 `10·ε` 量级而不是精确 0，于是把无穷特征值算成很大的有限数；LAPACK（scipy）给出 `Inf`。按 `n·epsb`（`epsb` 为 `qzit` 的 B 缩减尺度）把这种 `beta` 归零后，随机奇异 B 与 LAPACK 一致，同时对角奇异 B、`B = 0`、上三角奇异 B 仍给出正确的 Inf / NaN。该阈值已写进 10.85 GG-2 和生成的 manifest。
- **奇异铅笔上 scipy 的整对结果不可靠。** 对带公共零向量的奇异铅笔，`scipy.linalg.eigvals` 给出的部分有限值与它的正则子铅笔不一致；本实现的 QZ 有限值与正则子铅笔一致，不定特征值给 `NaN`。golden 因此用正则子铅笔计算真值，并明确不把 scipy 的整对结果当真值；singular pencil 的 `residual_small` 为 false，claim 为 unverified。
- **`values` 里的非有限分量需要独立 schema。** 公共 `Complex` 定义只允许两个数，而 `values` 在 β = 0 时需要 `["Inf", 0]` / `["NaN", 0]`；新增 `MAT_NF_C` 并在 `nonfinite_allowed` 登记 `/values`。`vectors` 仍按有限值输出（测试到的奇异铅笔中，不定列是公共零空间的一列代表）。
- **`alpha` / `beta` 不是跨实现不变量。** 它们由 EISPACK 的 QZ 路径固定，只有 `beta ≥ 0`、`values = alpha/beta` 和零性（Inf / NaN）是约定的；profile 明确不要求其他实现给出相同的数值。
- **`fitlm` 的无截距约定。** 采用 MATLAB 2020b 之后的约定：`intercept = false` 时 `SST = Σy²`（不是中心化 SST），F 对比零模型且分子自由度为 `p`。这与 `regress`（要求 X 自带常数列）不同，因此 `fitlm` 不复用 `regress` 算子的流程，而直接调用三个内核；roadmap 的依赖也与之一致。
- **精确拟合与病态设计。** `exact_fit`、`constant_response` 与 `ill_conditioned_warns` 用例的 `statistics_resolved` 为 false（残差只剩舍入噪声，或 κ₁ 大到使统计量的舍入噪声超过残差）；这些用例只核对 flag、claim、b 与回显，不比较推断统计量。`fitlm` 的 `all_finite` 只检查系数和标准误；与 `regress` 一样，推断统计量的非有限值由 manifest 允许。
- **manifest 的 reference 类型。** 本轮一度把 EISPACK Guide 写成 `type = "book"`，manifest schema 只接受 `paper` / `textbook` / `standard` / `software`；定向一致性抓到后改为 `textbook`。这只是元数据错误，不影响数值。

**结果**

- 新增 59 个 golden 用例全部通过：geig 36 例（26 成功、10 错误），fitlm 23 例（13 成功、10 错误）。
- geig parity：有限值最大误差只用了各自容差的 `3.75e-6`；右特征向量投影残差最大 `2.96e-16`。fitlm parity：列缩放系数的最大误差约 `2.54e-11`（在扰动界内），标准误 / t / p / R² / F 的最大相对误差约 `1.1e-14`。
- 10.85 的奇异 B / 奇异铅笔、极端量级 `1e-300` 到 `1e300` 的定向测试通过；不依赖 MATLAB 运行结果。
- `cargo test --workspace --release` 退出码 0；`scripts/validate_examples.py` 退出码 0（2072 个 golden 请求与全部示例）。
- 参考实现一致性：2665 通过 / 0 失败 / 203 跳过（2868 例）；其中 1421 个来自 `golden/python-control`、981 个来自 `golden/mpmath`、466 个由运行器派生（375 个默认值、91 个方法选择）。新增 6 个代理变异均按预期失败（见 `conformance/README.md`）。
- roadmap：100 / 111（90%），91 个算子，43 个内核（38 已有、2 待新写、3 推迟）；4 个大项（griddata、ode15s、bvp4c、pdepe）推迟到 v0.5 之后。

## v0.5 的范围调整（2026-12-15，不改规范版本）

作者决定（2026-12-15）：griddata、ode15s、bvp4c、pdepe 四个大项推迟到 v0.5 之后；v0.5 的目标由 115 个改为 **111 个**，剩下的做完就发布 v0.5；v0.5 发布后先做剂量-反应 / BMD（见下一节），再回头做这四个。

| # | 位置 | 改动 |
|---|---|---|
| 1 | `roadmap/targets.py` | 新增状态 `later`（目标与内核都可用）：四个目标与它们专用的三个内核（`delaunay`、`stiff`、`bvp`）标为 `later`；总数、百分比与分类表只数 v0.5 的 111 个，摘要里点名推迟的 4 个；依赖图加一个灰色的 `later` 样式。进度现在是 98 / 111（88%），v0.5 还剩 13 个：eig(A,B)、fitlm、intlinprog、residue、deconv、balreal、ellip、decimate、rlocus、d2c、minreal、initial、nichols |
| 2 | 规范文件头、12.2、12.3 | 发布条件改为 111 个；12.3 末尾写明推迟的 4 个大项，以及 v0.5 之后先做 BMD 的次序 |
| 3 | `AGENTS.md`、`README.md`、`HANDOFF.md` | 同步目标数与发布条件 |

## 文档整理与 v0.5 之后的候选（2026-12-15，不改规范版本）

- **README 重写。** 原 README 有几处过时：最新发布写成 v0.4.9，实际是 v0.4.41（70 个算子）；浏览器版写的是 39 个算子；golden 用例数和 wasm 逐位比较的数字是旧的。新版的结构是：AEOI 解决什么问题（用 `inv(hilb(13))` 示例的真实信封说明）、进度、安装与使用（发布版、MCP 注册表、浏览器版、源码构建）、怎么保证算得对、仓库内容、测试台概要、参与开发（`AGENTS.md`、`HANDOFF.md`）、许可。
- **测试台的完整说明移到 `docs/testbench.md`。** 包括本地网页、Windows、provider 与免费额度、设计任务评测、浏览器版、设计要点。过时的数字已更新，或标明是哪个时点的数据。
- **规范 12.3 新增“v0.5 之后的候选”。** 剂量-反应建模与基准剂量（BMD），作者在评估 fastbmdR 的 8 个模型后决定记录：做成一个领域算子，不拆成单个模型；不进 115 个目标。理由与实现要点写在 12.3。
- **BMD 的前置条件记入 12.3**：lsqnonlin / lsqcurvefit 要先支持边界 `lb` / `ub`；其余内核已具备，与剩下的 4 个大项（ode15s、pdepe、bvp4c、griddata）无关。

## v0.4.56-draft（2026-12-15）

起因：复核另一个 AI 的 v0.4.55（sqrtm / logm）时发现三个问题，作者决定（2026-12-15）三处都修。另外，作者确认 v0.4.55 里“奇异矩阵的 logm 报 `E.DOMAIN.NO_LOGARITHM`”是他当时按推荐项做的选择。其中两处的根源在 Schur 内核，它由 eig、schur、lyap、sqrtm、logm 共用，而且问题早于 v0.4.55 就存在。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.84 LG-2 | 写明复 Schur 内核的收缩判据（LAPACK dlahqr：经典判据之外再要求 Ahues–Tisseur 判据成立）和极端量级的缩放 |
| 2 | 10.84 LG-3 | “在负实轴上”改为按实 Schur 形式精确判定，去掉容差 tol = n·eps·max\|λ\| |
| 3 | 10.84 引言、LG-7 | 更正“正常输入上 exitflag 恒为 0”：缩放次数由 ‖T − I‖₁ 决定，高度非正规的矩阵（`[1 1e30; 0 1]`）会用满 100 次、exitflag = 1，结果仍可能精确，可不可用看逆残差 |
| 4 | 10.83 SQ-2、SQ-6 | 引用上述内核说明；与真值的比较由 ‖ΔX‖_F / max(1, ‖X‖_F) 改为相对误差 ‖ΔX‖_F / ‖X‖_F（sqrtm 是齐次的，绝对下限 1 会让 ‖A‖ ≈ 1e-200 的结果不受检查） |

**已做的改动**

| # | 文件 | 改动 |
|---|---|---|
| 1 | `rust/aeoi-core/src/lti.rs` | `schur_robust`：max\|a_ij\| 在 [2^−450, 2^450] 之外时，先按 2 的偶数次幂缩放（对 f64 运算精确，开方也精确），算完再还原 T；指数从位模式取，不经数学库（M-7a），分段乘以免缩放因子本身溢出。范围内的输入不动，结果逐位不变 |
| 2 | `rust/aeoi-core/src/kernels/schur.rs` | 收缩判据改为 LAPACK dlahqr 的两步：次对角元 ≤ smlnum 时直接收缩，否则在经典判据成立之后还要求 Ahues–Tisseur 判据成立 |
| 3 | `rust/aeoi-core/src/kernels/logm.rs` | 负实轴特征值取 `cs.lam` 中虚部恰为 0 的负值，不用容差；加两个单元测试（极端量级的特征值与平方根；近负实轴的共轭对不被拆开） |
| 4 | `scripts/golden/gen_golden_sqrtm_logm.py` | 新增 sqrtm 4 例（`tiny_scale` ×2、`huge_scale`、`near_negative_axis_pair`），logm 4 例（`tiny_scale`、`huge_scale`、`near_negative_axis_pair`、`nonnormal_max_square_roots`，exitflag = 1 加警告）。在原用例的环境里运行（Python 3.10.13、numpy 1.26.3、scipy 1.12.0、mpmath 1.3.0），所以原有文件名与内容不变 |
| 5 | `conformance/rules_numeric.py` | `rule_sqrtm` 改用相对误差（按最大元缩放后求范数，不会下溢）；`rule_logm` 的独立分支判定改为看 LAPACK 实 Schur 形式的 1×1 块（精确，无容差） |
| 6 | `rust/aeoi-numeric/tests/parity_sqrtm_logm.rs` | sqrtm 用相对误差；Frobenius 范数用 hypot 累加，避免下溢 |
| 7 | `scripts/write_manifests.py`（`EXTRA_BUMP_56`）、28 个 profile 的文件头、示例信封 | 经过 Schur 内核的 28 个算子各升一个 PATCH（G-3，作者 2026-12-15 选择）：`ctrb_obsv`、`loopsens`、`margin`、`dlqr`、`kalman`、`lqr`、`pidtune`、`place`、`bode`、`c2d`、`convert`、`dcgain`、`impulse`、`lsim`、`nyquist`、`poles_zeros`、`step`、`stepinfo`、`care`、`dare`、`lyap`、`roots`、`eig`、`schur`、`logm`、`sqrtm`、`filter`、`filtfilt`。名单是用临时埋点把全部 golden 与示例请求跑一遍得到的。用 `aeoi-call` 重签这些算子的示例信封：只有版本、指纹和 build 字符串变了，示例的结果都逐位不变；golden 里 care、dare、kalman、roots、eig 有几例在舍入级别上变化（都在容差内） |

**开发中发现的问题**

- **Schur 内核的下溢（既有缺陷，v0.4.16 起就有）。** Householder 反射的范数用平方和再开方算，元素小于约 1e-154 时平方和下溢。eig 对 1e-200·`[[2, 0], [1, 3]]` 返回两个 2.5e-200，只附了一条关于特征向量的警告，特征值本身是错的；sqrtm / logm 报 NO_CONVERGENCE（如实失败，没有给错答案）。修正后这几个都正确。eig 的特征向量和 schur 的重构后置条件在极端量级下仍会如实标为未验证（向量和重构的检查各有自己的量级问题），留待以后。
- **收缩判据与 LAPACK 不同（既有缺陷）。** 内核只用 EISPACK 的经典判据，`[[−1, −1e-17], [1e-17, −1]]` 的特征值 −1 ± 1e-17i 被算成两个实的 −1。sqrtm 因此给出复的 i·I，logm 给出非主对数，而 MATLAB 给出实的主平方根 `[[0, −1], [1, 0]]` 与主对数 (π − 1e-17)·`[[0, −1], [1, 0]]`。复核时原以为原因是 logm 的容差，实际是内核的收缩判据，所以修内核，logm 的容差也一并去掉。
- **两个参考库在这个例子上都不对**：scipy 1.12 的 sqrtm 给出 i·I，scipy.linalg.logm 与 mpmath.logm 给出 ±iπ·I。golden 的真值用 mp.schur 加主分支三角开方，不受影响；这两例跳过 scipy 交叉核对，并在生成脚本里注明原因。另外，scipy 1.18.1 的 sqrtm 对 `mixed_negative_and_rotation` 给出残差为 1 的错误结果，这是用原环境重新生成的原因之一。
- 一致性规则 `rule_sqrtm` 原用 max(1, ‖X‖) 作分母，‖A‖ ≈ 1e-200 时任何结果都能通过；现在由相对误差和残差检查共同把关。

**结果**

- 新增 8 个 golden 用例全部通过：sqrtm 的 `tiny_scale`、`huge_scale` 与 `near_negative_axis_pair`（得到实的旋转矩阵）、logm 的 `nonnormal_max_square_roots`（exitflag = 1，结果精确）等。sqrtm 28 例、logm 28 例；原有 48 例照常通过。
- 修正后的实测：eig 对 1e-200·`[[2, 0], [1, 3]]`（以及 1e-300、1e-310、1e200、1e300 量级）给出正确的特征值；sqrtm / logm 在 1e-310 到 1e300 量级都能正常计算。
- `cargo test --workspace --release` 全部通过（e2e 测试里 lqr manifest 的 URI 同步为 0.5.2）；`scripts/validate_examples.py` 退出码 0；`{{` 剩 0 个。
- 参考实现一致性：2598 通过 / 0 失败 / 203 跳过（2801 例）。变异测试全部通过（第二实现缺陷 8 种、代理改写 156 种）。

## v0.4.55-draft（2026-12-15）

起因：第 22 批，第 4 层 A 类目标：矩阵平方根 `sqrtm`（10.83）与矩阵对数 `logm`（10.84）。作者的决定（2026-12-15）：实方阵输入；主平方根 / 主对数；需要时输出 c128；sqrtm 返回 `X` 与 `residual`，logm 返回 `L` 与 `exitflag`；负实轴特征值按 MATLAB 取上侧分支并警告；sqrtm 无主平方根报域错误；**logm 奇异矩阵报 `E.DOMAIN.NO_LOGARITHM`**（MATLAB 只警告并给不可靠的非主值，但奇异矩阵不存在有限对数）。`d2c` 以后复用这个 logm 内核。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.83（新） | SQ-1 … SQ-6：实方阵、1 ≤ n ≤ 200；复 Schur + Björck–Hammarling 三角递推；负实轴上侧分支 +i√|λ|；零特征值按 n·eps·max|λ| 判定；奇异但半单发 `W.DOMAIN.MATRIX_SINGULAR`，无主平方根报 `E.DOMAIN.NO_SQUARE_ROOT`；残差 ≤ 1e-8 为后置条件（> 1e-6 是错误）；X 的 dtype 按虚部大小判定；一致性用 50 位真值与 64·n·u |
| 2 | 10.84（新） | LG-1 … LG-7：实方阵、非奇异；复 Schur + Higham Alg. 11.9 的逆缩放平方（θ₄ … θ₇、Gauss–Legendre Padé 部分分式、2n 实块上的 expm 逆残差）；零特征值报 `E.DOMAIN.NO_LOGARITHM`；负实轴上侧分支 ln|λ| + iπ、`principal = false`、警告 `W.DOMAIN.NON_PRINCIPAL_BRANCH`；100 次平方根上限、`exitflag`、`W.NUMERICAL.MAX_SQUARE_ROOTS`；逆残差 ≤ 1e-8 为后置条件 |
| 3 | 5.1 | 登记 `E.DOMAIN.NO_SQUARE_ROOT`、`E.DOMAIN.NO_LOGARITHM`，警告 `W.DOMAIN.MATRIX_SINGULAR`、`W.DOMAIN.NON_PRINCIPAL_BRANCH`、`W.NUMERICAL.MAX_SQUARE_ROOTS` |
| 4 | 12.2、12.3 | 下一步与 roadmap：98 / 115（85%），89 个算子，43 个内核（37 已有、6 待新写）；logm 内核完成，复 Schur 归入 `kernels::schur` |
| 5 | 文件头、第 10 章索引 | v0.4.55-draft；两个新 profile |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::kernels::logm`（新） | `sqrtm`：复 Schur（`kernels::schur::complex_schur`）+ 三角平方根递推（Björck–Hammarling）+ 零对角元/无根判定；`logm`：逆缩放平方 + 硬编码 Gauss–Legendre 节点的 Padé 部分分式 + 2n 实块的 `linalg::expm_checked` 逆残差；上侧分支（负实轴 +i√|λ| / +iπ）、`SqrtmResult` / `LogmResult` |
| `aeoi-core::kernels::schur` | 从 `kernels::eig` 移入 `block_eigs`、`ComplexSchur`、`complex_schur`、`rsf2csf`；`eig` 重新导出同名项，eig / lyap / schur 的输出逐位不变（RI-1：sqrtm / logm 不另写复 Schur） |
| `aeoi-numeric::matfun`（新） | 两个算子 `linalg.func.sqrtm`、`linalg.func.logm`：校验、错误码与 remediation、警告、dtype（f64 / c128）、trust 与后置条件；logm 的 `exitflag`、`iterations`、`principal`，sqrtm 的 `singular`、`residual` |
| `scripts/write_manifests.py` | 两个 manifest、输入输出 schema、DESC、RECEIPT、COVERAGE、GUARDS、错误/警告列表 |
| golden | 新增 48 例（sqrtm 24 例：18 成功、6 错误；logm 24 例：17 成功、7 错误）。真值：mpmath 50 位，自行做复 Schur + 上侧分支的三角平方根 / 逆缩放平方；scipy.linalg.sqrtm / logm 交叉核对（V-11） |
| 一致性规则 | `rule_sqrtm`（对真值、dtype、singular、从 A 与 X 重算残差、`residual_small` 声明诚实性）、`rule_logm`（对真值、dtype、principal 由特征值独立判定、exitflag、用 scipy.linalg.expm 重算逆残差）；4 个代理变异（sqrtm 转置 X、sqrtm 下侧分支、logm 缩放 L、logm 下侧分支） |
| 示例与 parity | `examples/linalg.func.sqrtm`（差分算子、负实轴、奇异、无平方根错误）与 `examples/linalg.func.logm`（对称正定、负实轴、奇异错误）；`parity_sqrtm_logm.rs`、`reports/parity-sqrtm.json`、`reports/parity-logm.json` |
| 测试、文档与网页 | `examples_numeric.rs` 的示例测试；`README.md`、`conformance/README.md`、用户技能目录与陷阱；`docs/reference-impl.md` 的 RI-1；`aeoi-bridge::select` 的线性代数标题；网页直接计算 `FN` 加入 `sqrtm`、`logm` |

**开发中发现的问题**

- `mpmath.sqrtm` / `mpmath.logm` 对负实轴上的特征值取的是**下侧**分支（−i√|λ| / −iπ），scipy.linalg 与 MATLAB 取上侧。把 mpmath 的结果直接当 golden 真值会把整个分支写成相反的约定；因此生成脚本用 mpmath 的 Schur 分解，自己按 profile 的上侧分支做三角平方根 / 逆缩放平方，scipy 交叉核对。MATLAB 本身没有实跑对照。
- 实矩阵有负实部**共轭**特征值时，主平方根仍是实矩阵；迫使结果变成复数的是负**实轴**上的特征值。profile（SQ-4）按计算结果的虚部写 dtype 判据，而不是照抄“特征值有负实部”的说法。
- 奇异矩阵的 `logm`：MATLAB 文档说会警告并算非主对数，但奇异矩阵不存在有限对数（任何有限矩阵的 exp 都可逆），MATLAB 的输出实测不可依赖。作者决定报 `E.DOMAIN.NO_LOGARITHM`，不返回猜测值；`sqrtm` 的奇异矩阵则只要零特征值半单仍返回主根并发警告，零特征值块非半单（如 `[0 1; 0 0]`）才报 `E.DOMAIN.NO_SQUARE_ROOT`。
- 复 Schur helper 原来在 `kernels::eig` 里。sqrtm / logm 在 roadmap 里只登记了 `schur` 与 `expm` 两个依赖；若直接调用 `eig::complex_schur`，roadmap 还得把 `eig` 记进去并升层。把 `rsf2csf` / `complex_schur` 移到 `kernels::schur`（eig 重新导出）后，依赖图保持准确，eig / lyap / schur 的结果逐位不变。
- 逆缩放平方的 Gauss–Legendre 节点/权如果运行时现算，末位可能依赖求根过程的实现；硬编码 f64 常数使 `logm` 的结果只取决于输入。对 f64 非奇异矩阵，逆缩放最多约 13 次平方根，100 次上限不可达，所以 `exitflag` 在正常输入上恒为 0；该字段与警告仍然保留以对齐 MATLAB 并为更高精度后端留契约。
- 用 2n 实块 `[[Re L, −Im L],[Im L, Re L]]` 调共享的 `linalg::expm_checked` 求复矩阵的 expm，既复用了 expm 内核（RI-1）又不需要另写复指数；n ≤ 200 时逆残差是后置条件的一部分（coverage = full）。
- 一致性规则 `rule_distribution` 对 p = 0.5 的对称分位数用相对误差比较；正确实现返回精确 0，旧 scipy 返回 6.9e-17 时相对误差为 1.0。改为 `|Δ| ≤ 1e-12 + 1e-9·|ref|` 的混合判据（不改参考实现与 golden），消除一个环境相关的假失败。

**结果**

- parity：sqrtm 24 例（18 成功、6 错误），最坏误差用掉 64·n·u 容差的 0.043（相对误差 1.2e-15）；logm 24 例（17 成功、7 错误），最坏用掉容差的 0.090（相对误差 1.9e-15）。两个算子的残差 / 逆残差最大约 1.5e-14 与 1.5e-14。
- `cargo test --workspace --release` 全部通过；`scripts/validate_examples.py` 退出码 0（2008 个 golden 请求与全部示例）；`spec-v0.4.md` 构建成功、`{{` 剩 0 个。
- 参考实现一致性：2590 通过 / 0 失败 / 203 跳过（2793 例）；Python 第二实现 19 个算子 764 通过 / 0 失败 / 3 跳过；有数值规则的算子 78 / 89（87.6%）。
- 变异测试全部通过：第二实现缺陷 8 种、参考实现代理改写 156 种（新增 4 种）。
- roadmap：98 / 115（85%），89 个算子，43 个内核（37 已有、6 待新写）。

## v0.4.54-draft（2026-12-15）

起因：第 21 批，第 3 层剩下的两个目标：`resample`（10.81）与 A 类新增的 `pca`（10.82）。作者的决定（2026-12-15）：resample 的抗混叠滤波器同 MATLAB（firls × Kaiser）；pca 的输出与约定同 MATLAB。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.81（新） | RS-1 … RS-6：p/q 约分；输出长度 ⌈n·p/q⌉；滤波器 (1/P)·sinc(k/P)·kaiser(L, β)（firls 在这组频带、等权重下的闭式解），Σh = p；MATLAB 的对齐（nz 个前导零，余数为 0 时补 q 个；丢掉前 delay 个输出）；Dot2 多相求和；`upfirdn_spot_check`（抽查，收据最多 spot_checked） |
| 2 | 10.82（新） | PC-1 … PC-7：行是观测；缺省中心化（DOF = n − 1）；经济尺寸 d = min(DOF, p)；MATLAB 的符号规则；latent、explained、score = U·S；T² 只用 latent > max(DOF, p)·eps(latent₁) 的成分；含 NaN 的行剔除后以 NaN 行占位；num_components 只截 coeff 与 score |
| 3 | 5.1 | 新警告 `W.NUMERICAL.RANK_DEFICIENT_DATA`（数据的数值列秩小于主成分数，对应 MATLAB 的 ColRankDefX） |
| 4 | 第 10 章索引、版本 | 两个新 profile；roadmap 97 / 115 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::kernels::window` | `sinc`（从 fir1 移入，fir1 逐位不变）、`bessel_i0`、`kaiser` |
| `aeoi-core::kernels::filter` | `resample_filter`、`resample_alignment`、`upfirdn_window`（Dot2） |
| `aeoi-numeric::resample`、`pca`（新） | 两个算子；pca 用 `kernels::svd::svd_thin` 与 `kernels::stats::mean`（RI-1） |
| golden | resample：mpmath 50 位真值（滤波器与精确求和），scipy.signal.upfirdn 交叉核对，19 例（6 例错误）；pca：精确中心化 + mpmath.svd_r，numpy 交叉核对，16 例（6 例错误） |
| 一致性规则 | `rule_resample`（运行器用 numpy sinc / kaiser 重建 MATLAB 滤波器，scipy upfirdn 独立重算）、`rule_pca`（运行器独立做中心化与 SVD、检查重构、符号规则与 NaN 行）。代理改写 4 种 |
| 示例 | resample：48 Hz → 72 Hz 的正弦、44.1 kHz → 48 kHz；pca：8 名学生 4 门课成绩、含缺失值 |
| 测试台 | 工具筛选补“主成分”“降维”“升采样”“降采样”；直接计算加入 `resample`（矩阵按列，同 MATLAB）与 `pca`（NumComponents、Centered、Rows） |

**开发中发现的问题**

- MATLAB 的 `resample` 用 `firls` 设计滤波器，scipy 的 `resample_poly` 用 `firwin`，两者在通带边缘相差约 1e-3。等权重、频带 [0 2fc 2fc 1] 时 firls 的解有闭式：截断的理想低通 2fc·sinc(2fc·k)；已用 scipy.signal.firls 核对，差在 1e-16 量级，所以不必新增通用 firls 内核。
- MATLAB 对齐的一个边界情况：L_half 是 q 的倍数时，`floor(q − mod(Lhalf, q))` 等于 q（多补 q 个零，而不是 0 个）。golden 用例 `q_multiple_of_half` 专门覆盖这一点。
- pca 在只有两行数据（DOF = 1）时，MATLAB 的 T² 规则给 q = 0、不发警告；初版实现在这里误发了秩亏警告，golden 抓住后改为只在 DOF > 1 时警告。
- pca 的 X 要允许 NaN（缺失值），需要在解析数组时声明接受非有限值，框架缺省会拒绝 NaN。

**结果**

- parity：resample 19 例（6 例错误），y 最大偏差为 max|y| 的 3.8e-16，滤波器 8.9e-16，长度与 delay 全部一致；pca 16 例（6 例错误），coeff 4.4e-16，score 为 max|score| 的 1.5e-15，latent 为 latent₁ 的 1.2e-15，T² 相对 1.4e-15。
- `cargo test --workspace --release` 全部通过（fir1 逐位不变）；`scripts/validate_examples.py` 退出码 0；`{{` 剩 0 个。
- 参考实现一致性：2540 通过 / 0 失败 / 203 跳过（2743 例）。有数值规则的算子 76 / 87（87%）。
- 变异测试全部通过：第二实现缺陷 8 种、参考实现代理改写 152 种（新增 4 种）。
- roadmap：97 / 115（84%），87 个算子，43 个内核。

## v0.4.53 的后续修正（2026-12-15，不改版本号）

作者审阅第 20 批后决定：

| 位置 | 改动 |
|---|---|
| 10.17 FT-7 | `dimension = 2` 收到一维 `x`（shape `[n]`）时按行向量 `[1, n]` 计算，同 MATLAB `fft2` 对行向量的处理；此前报 `E.VALIDATION.SHAPE`。`fft` 仍是 0.6.0（尚未发布）。Rust、Python 第二实现、一致性规则同步 |
| golden | 删掉错误用例 `fft2_1d_input`，新增 `fft2_row_vector_1d`、`fft2_row_vector_1d_padded`（`n2 = [4, 8]` 把一行补成四行）；`fft2_norm_forward / fft2_norm_inverse` 改名为 `fft2_{forward,inverse}_norm_{backward,ortho,forward}`（原名里的 forward 是变换方向，容易误读成归一化）。fft 共 62 例（11 例错误） |
| 规范文件头 | 日期与 CHANGELOG 一致（2026-12-15） |

## v0.4.53-draft（2026-12-15）

起因：第 20 批，第 2 层最后一个目标与第 3 层 B 类目标（已有算子的选项，TG-1）：二维傅里叶变换 `fft2 / ifft2` 进 `signal.spectral.fft`（10.17），修正 Akima 三次插值 `makima` 进 `interp.grid.interp1`（10.20）与 `interp.grid.spline`（10.75）。作者的决定（2026-12-14）：`fft` 增加 `dimension: 1 | 2`（缺省 1）与可选二维尺寸 `n2: [m_fft, n_fft]`，先沿行再沿列变换，额外返回行向频率轴 `frequency_row`；`makima` 写入共享内核 `kernels::spline::makima_slopes`，同时加入 `interp1` 与 `spline`（与 `end_slopes` 互斥，`spline_c2` 与 `local_bounds` 置 `null`）。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.17 FT-7（新） | 二维 DFT（`dimension = 2`）：要求二维输入 `[m_in, n_in]`，`n2 = [m_fft, n_fft]` 截断或补零，与标量 `n` 及 `sides = one` 报 `OPTION_CONFLICT`（F-8）；先沿行后沿列各调 `kernels::fft` 并乘各轴缩放因子；输出 `n2`、`input_shape`、`frequency_row`、`frequency_row_resolution`；二维 Parseval 与分解旋转因子双层补偿求和直接 DFT 抽查 |
| 2 | 10.20 IP-2、IP-5、IP-6 | `method = makima`（Moler & Ionita 2019）：`n = 2` 退化为直线，两端二次外推补虚拟弦斜率，权重 `|Δm| + |Σm|/2`，`w₁ + w₂ = 0` 时 `s_k = 0`；不采用 scipy 沿袭经典 Akima 的 `1e-9·max(w₁ + w₂)` 全局截断；`local_bounds` 与 `spline_c2` 置 `null` |
| 3 | 10.75 SP-1、SP-2、SP-5、SP-6 | `method = makima`（与 `interp1` 同一内核，RI-1），`end_conditions = makima`，与 `end_slopes` 冲突报 `OPTION_CONFLICT` |
| 4 | 第 10 章索引、版本 | `fft`、`interp1`、`spline` 升为 0.6.0（MINOR，G-2）；roadmap 95 / 115（83%） |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::kernels::spline` | 新增 `makima_slopes` |
| `aeoi-numeric::fft`、`interp1`、`pp` | `fft` 二维模式（`dimension = 2`、`n2`）；`interp1` 与 `spline` 增加 `method = makima` |
| `conformance/impls/python_scipy` | `op_fft.py`、`op_interp1.py` 同步升至 0.6.0 并实现 `dimension = 2` 与 `makima` |
| golden | `fft` 新增 17 例（13 例成功含 2 例 mpmath 50 位直接二维 DFT、4 例错误）；`interp1` 新增 11 例 `makima`（50 位 mpmath 与 scipy `CubicHermiteSpline` 交叉核对，含三点平坦台阶、斜坡轻微过冲、10¹² 跨度局部性用例）；`spline` 新增 9 例 `makima`（1 例错误） |
| 一致性规则 | `rule_fft` 二维分支（Frobenius 范数、双轴频率、二维 Parseval 独立重算）；`rule_interp1`（makima 不查区间界）；`rule_spline`（由请求的 x、y 独立重算 makima 斜率）。代理改写新增 4 种 |
| 示例与测试台 | `fft` 二维平面波示例、`interp1` 与 `spline` 的 `makima` 台阶示例；`aeoi-bridge::select` 补 `ifft2`；网页直接计算 `FN` 加入 `fft2`、`ifft2`、`spline`、`pchip`、`makima` |

**开发中发现的问题**

- scipy `Akima1DInterpolator(method="makima")`（1.13 引入）沿用了经典 Akima 实现中的全局截断 `w₁ + w₂ ≤ 1e-9·max(w₁ + w₂)`，未过阈值时回退到 `0.5·(m_{k+1} + m_{k−2})`。`makima` 的修正权重本身已消除了非零等斜率处的 `0/0` 奇异（`w₁ + w₂ = 0` 当且仅当相邻四个弦斜率全为 0）；保留全局截断会让本应只依赖 5 点局部模板的插值失去局部性——序列远处出现一个 10¹² 尖峰时，平缓区的斜率会被静默改掉。此外 scipy 1.13–1.14 在 `n = 2` 时未初始化虚拟斜率槽位。规范按 Moler & Ionita 原定义只对 `w₁ + w₂ = 0` 置 `s_k = 0`，`n = 2` 退化为直线，并用 10¹² 跨度 golden 用例专门锁定局部性。
- 单一二维平面波的二维频谱中绝大部分行为全 0；若沿用一维多通道“逐行除以该行参考范数”的比较方式，全 0 行上的舍入噪声会被除以 `DBL_MIN` 而误报失败。二维模式改为按整个频谱矩阵的 Frobenius 范数比较。

**结果**

- parity：`fft` 61 例（12 例错误），与 numpy 最大相对差 1.0e-15，与 mpmath 50 位真值 5.3e-16；`interp1` 67 例（12 例错误，34 例与参考逐位相同），最大偏差 3.0e-16·max(1, max|y|)；`spline` 35 例（8 例错误），系数、斜率、值、导数与参考最大相对差 ≤ 1.1e-15。
- `cargo test --workspace --release` 全部通过；`scripts/validate_examples.py` 退出码 0；`{{` 剩 0 个。
- 参考实现一致性：2490 通过 / 0 失败 / 203 跳过（2693 例）；Python 第二实现 19 个算子 764 通过 / 0 失败 / 3 跳过。有数值规则的算子 74 / 85（87%）。
- 变异测试全部通过：第二实现缺陷 8 种、参考实现代理改写 148 种（新增 4 种）。

## 网页测试台：按问题筛选工具、重试说明、直接计算的提示（2026-12-13，不改规范版本号）

起因：作者问截图里的“空回合”是不是问题。那是 Gemini 3.1 flash-lite 把函数调用写成 `call:default_api:linalg_matrix_inv{…}` 被服务商退回（`MALFORMED_FUNCTION_CALL`），测试台重试后得到正确结果；但每一步都重发 85 个工具的声明（约 9 万输入 token），重试让一次求逆花了 18 万 token。作者同意按问题筛选工具，并保留直接计算模式里补充的提示。

| 位置 | 改动 |
|---|---|
| `aeoi-bridge::select`（新） | 七个类别（与 `roadmap/targets.py` 的类别一致）的关键词表：中文术语、英文术语、MATLAB 函数名（ASCII 词按整词匹配，“solution” 不会命中 lu）；问题里的 `[… ; …]` 矩阵字面量选中线性代数。对话里已调用过的工具所在类别保留。没有任何命中时声明全部工具。元工具 `aeoi_load_tools(categories)` 让模型加载缺少的类别，它不是算子，不进入工具调用统计 |
| `aeoi-web` agent、`aeoi-wasm`、`pages/browser.js` | 每个问题先选类别，每步只发送选中的声明（加元工具）；模型调用元工具时扩充下一步的声明；事件 `tools_selected` / `tools_loaded`；`AgentCfg.select_tools`（缺省 true），聊天请求的 `select_tools`，CLI 的 `--all-tools`，评测报告的 `settings.all_tools`。wasm 新增 `select_tools`、`load_tools`、`meta_tool_name`，`build_request` 增加可选的选择参数 |
| 前端 | 页头“筛选工具”开关（记在本地）；轨迹里显示“按问题向模型声明 n / 85 个工具：…”与加载记录。原来的“空回合”卡片改为“重试”：说明 `MALFORMED_FUNCTION_CALL` 是模型端的调用格式错误、不是 AEOI 的错误。直接计算模式里，inv / det / eig 等收到 k² 个元素的行或列向量时，在算子的 SHAPE 错误后补一句“行与行之间用分号：[1, 2; 3, 4]” |
| 测试 | `select` 的单元测试（每个算子都有类别、典型问题的类别、子集 + 元工具、加载、整词匹配）；agent 测试用 mock 检查每步声明的工具数（17 + 1 → 加载统计后 25 + 1）、追问保留类别、关闭筛选时声明全部 |

声明的大小（Gemini 格式的字节数）：全部 85 个 284 891；只选一个类别时，线性代数 17 个 25 268，信号 15 个 50 347，统计 8 个 21 048，控制 27 个 142 906（控制算子的 schema 最大）。

## 网页测试台：数学显示与 MATLAB 式输入（2026-12-13，不改规范版本号）

起因：作者反映浏览器版的回答很难读：模型输出的 LaTeX 显示成源码，工具结果里的矩阵是扁平数组。作者决定（2026-12-13）：三项都做，KaTeX 打包进站点。规范、算子、信封与工具声明都不变，只改测试台前端（`rust/aeoi-web/static/app.js`，本地版与浏览器版共用）。

| 位置 | 改动 |
|---|---|
| `rust/aeoi-web/static/vendor/katex-0.16.47/` | KaTeX 0.16.47（MIT）：katex.min.js、只引用 woff2 字体的 katex.min.css、20 个 woff2 字体。本地服务器经 `/vendor/katex-0.16.47/*` 提供（编译进二进制），`pages/build.sh` 复制到站点；THIRD_PARTY_NOTICES 与“关于”页已登记 |
| 回答 | `$…$`、`$$…$$`、`\(…\)`、`\[…\]` 用 KaTeX 排版（代码块与行内代码里的不动）；回答下方列出本轮各次工具调用的主要矩阵与标量（直接取自信封，带收据结论），数字不经模型转抄 |
| 轨迹 | 小矩阵（≤ 30 行、≤ 16 列）排版为数学矩阵，大数组仍显示摘要；数字格式同 MATLAB `format short` / `format long`，页头切换，已显示的结果随之重排 |
| 输入 | 输入框下实时预览 `A = [ … ]` 形式的矩阵；“直接计算”模式执行 MATLAB 语句：矩阵字面量、变量、`a:s:b`、`+ − * / ^ .* ./ .^ '`、`A\b`、多输出赋值，约 60 个函数映射到 AEOI 工具（线性代数、多项式、FFT、积分、插值、统计、九种分布的 pdf / cdf / inv、ttest / ttest2），出错时保留已执行的结果 |
| 后端 | 本地版用已有的 `/api/call`；浏览器版用 wasm 的 `call_tool`（不带对话历史，即不做 F-5 来源核对：输入就是用户亲手写的语句） |
| 测试 | `aeoi-web` 的 HTTP 冒烟测试检查 KaTeX 文件可取、404 正确；Pages 工作流检查站点里有 KaTeX；页面用无头 Chrome 手工核对过（直接计算 8 条语句、公式渲染、格式切换、mock 演示） |

## v0.4.52-draft（2026-12-13）

起因：第 19 批，第 2 层两个 B 类目标（已有算子的选项，TG-1）：skewness / kurtosis / mode 进 `stats.describe.moments`（10.59），periodogram 进 `signal.spectral.pwelch`（10.65）。作者的决定（2026-12-13）：偏度、峰度、众数总是与均值、标准差一起返回；约定同 MATLAB（缺省有偏，峰度不减 3）；periodogram 用 `method = periodogram`。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.59 SM-4 | 均值的补偿和保留 hi + lo，除法做一步修正，几乎总是正确舍入（常数数据的方差因此为 0） |
| 2 | 10.59 SM-8 … SM-10（新） | 偏度、峰度的定义与无偏修正（n < 3 / 4 为 NaN，常数切片为 NaN）；众数（忽略 NaN，并列取最小，−0 记为 +0）；后置条件 `higher_moments_resolved`（u·max|x|/σ ≤ 1e-8）与一致性预算 |
| 3 | 10.65 PW-7（新） | periodogram：整段、不重叠、缺省矩形窗，nfft 缺省同 MATLAB；noverlap 或整数段长报 OPTION_CONFLICT；窗向量长度须等于 n |
| 4 | 第 10 章索引、版本 | moments、pwelch 升为 0.6.0（新输入与输出，MINOR，G-2）；roadmap 93 / 115 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::kernels::stats` | `mean` 一步修正；新增 `central_moments`、`skew_kurt`、`mode`；`kernels::sum::Neumaier::hi_lo` |
| `aeoi-numeric::stats`（moments） | 新输入 `bias_correction`，新输出 `skewness`、`kurtosis`、`mode`、`mode_count`、`bias_correction`，后置条件 `higher_moments_resolved` |
| `aeoi-numeric::pwelch` | `method`；`segment_params` 增加整段模式（spectrogram 不受影响） |
| golden | moments 全部重新生成（32 例，新增 12 例：偏斜、厚尾、修正与小样本、众数并列 / −0 / NaN、矩阵、大偏移、近常数、常数），偏度、峰度为存储数据的精确中心矩加 60 位开方，scipy.stats 交叉核对；pwelch 新增 8 例 periodogram（3 例错误），scipy.signal.periodogram 交叉核对 |
| 一致性规则 | `rule_moments` 增加偏度、峰度（运行器精确重算，预算由数据给出）、众数、可分辨性预测；`rule_pwelch` 只看请求检查 periodogram 的段数、重叠与段长。代理改写 4 种 |
| 示例 | moments：日降雨量（右偏、厚尾、众数 0）；pwelch：120 / 123 Hz 两个正弦的周期图 |

**开发中发现的问题**

- 三个 0.1 的均值原来是 0.10000000000000002：补偿和舍入到 0.30000000000000004 后再除以 3，多了一次舍入。常数数据的方差因此是 2.9e-34 而不是 0，偏度会是两个舍入噪声之比。均值改为保留和的低位、除法做一步修正后，常数数据的方差为 0。这一修改也略微改变了 ttest（Welch 示例）与 cov 的末位。
- 即使均值正确舍入，离散程度只有几个 ulp 的数据（近常数）仍会给出无意义的偏度、峰度；MATLAB 照样输出。新增后置条件 `higher_moments_resolved`，golden 由生成脚本独立预测。

**结果**

- parity：moments 32 例（2 例错误），均值、方差在原有 ulp 预算的 0.06 以内，偏度、峰度最多用掉预算的 0.008，众数全部精确；pwelch 22 例（7 例错误），periodogram 与 50 位真值相差 ≤ 5e-16。
- `cargo test --workspace --release` 全部通过；`scripts/validate_examples.py` 退出码 0；`{{` 剩 0 个。
- 参考实现一致性：2450 通过 / 0 失败 / 203 跳过（2653 例）。有数值规则的算子 74 / 85（87%）。
- 变异测试全部通过：第二实现缺陷 8 种、参考实现代理改写 144 种（新增 4 种）。
- roadmap：93 / 115（81%），85 个算子，43 个内核。

## v0.4.51-draft（2026-12-13）

起因：第 18 批，第 2 层，按目标清单调整后新增的 A 类里最常用的两项：分布函数（10.79）与 ttest（10.80）。作者的决定（2026-12-13）：分布取四种常用连续分布（正态、t、χ²、F）加常用的指数、Gamma、Beta 与二项、Poisson；一个算子，带上尾选项，尾部保持相对精度；ttest 的输入、缺省值与输出同 MATLAB。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.79（新） | DF-1 … DF-7：九种分布、参数名与尺度约定同 MATLAB；pdf / cdf / inv；`tail = upper` 直接计算上尾，两侧概率各自保持相对精度；离散分位数取最小整数；分位数解较小一侧；后置条件 `complement_consistent`、`inverse_consistent` |
| 2 | 10.80（新） | TT-1 … TT-7：缺省检验同 MATLAB（给 y 即成对）；两样本须显式写出；m、vartype 与检验不符报 OPTION_CONFLICT；Welch 自由度；区间是均值或均值差的区间；h = (p ≤ alpha)；后置条件 `decision_consistent`（p 与区间分别计算，互相核对） |
| 3 | 文件头、12.2 | v0.5 的发布条件改为 115 个目标 |
| 4 | 第 10 章索引 | 两个新 profile；roadmap 91 / 115 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::kernels::dist` | 新增正则化不完全 Gamma（级数 / 连分式，前因子用 Loader 的 dpois_raw）、Loader 点概率（stirlerr、bd0、dpois_raw、dbinom_raw）、双字标准化的正态 cdf / pdf、t / F / Beta 两侧概率、t 分位数的单侧版本、对数尺度扩展括号的通用分位数求根 `tail_root`（RI-1：regress 的 t、F 函数同在此内核） |
| `aeoi-numeric::distfun`、`ttest`（新） | 两个算子；ttest 复用 `kernels::stats` 的均值与方差 |
| golden | 分布：mpmath 40 位真值（findroot 解较小一侧概率的对数方程），scipy.stats 交叉核对，44 例（7 例错误）；ttest：mpmath 40 位真值，scipy ttest_1samp / ttest_ind 交叉核对，23 例（7 例错误，1 例零方差） |
| 一致性规则 | `rule_distribution`（对真值；scipy 独立重算；inv 的 F(x̂) = p 由运行器用 scipy 回代）、`rule_ttest`（对真值；scipy 独立重算 t、p；h 与 p、区间的一致性）。代理改写 4 种 |
| 示例 | 分布：t 临界值、正态远尾、二项分位数、σ = 0；ttest：成对右侧、Welch、成对不等长 |

**开发中发现的问题**

- 正态远尾：z = (x − μ)/σ 舍入一次，36σ 处 Φ 的相对误差就有 1.5e-13（≈ z²·u），超过 Φ 本身的误差两个数量级。改为把 x − μ 与除法的舍入误差带在低位字里，erfc 的参数误差一阶修正，密度的 z² 用 FMA 展开；最坏误差降到 2.2e-16。
- mpmath 直接对 cdf − p 求根，在 p = 1e-300 处达不到容差；改为解较小一侧概率的对数方程。Beta 分布的 findroot 返回带 1e-66 虚部的复数，取实部。
- 改名补丁最初用 JSON Patch 的 `move`；错误信封 schema 只允许 add / remove / replace，一致性套件的信封校验（CF-8）抓住了它。改为 remove + add。
- manifest 给 `distribution` 与 `function` 写了缺省值，实现却把它们当必填；套件的默认值用例（省略缺省字段后结果必须不变）抓住了这一不一致。两者都没有自然的缺省（MATLAB 是不同的函数），改为必填。
- scipy 的离散 ppf(0) 返回 −1（支撑集起点减 1），MATLAB 的 binoinv(0) 为 0；本算子同 MATLAB，scipy 交叉核对排除 p = 0。
- ttest 区间端点接近 0 时（估计值与 t_q·se 相消），相对误差比较失败；改为相对于 max(|端点|, 半宽) 比较。

**结果**

- parity：分布函数在九种分布上最坏相对误差 7.0e-14（二项 n = 1000 的上尾），其余 ≤ 1e-14，正态 ≤ 2.2e-16；离散分位数全部精确。ttest 的 p 最坏 1.2e-13，区间 3.3e-14，t 1.3e-15。
- `cargo test --workspace --release` 全部通过；`scripts/validate_examples.py` 退出码 0；`{{` 剩 0 个。
- 参考实现一致性：2424 通过 / 0 失败 / 203 跳过（2627 例）。有数值规则的算子 74 / 85（87%）。
- 变异测试全部通过：第二实现缺陷 8 种、参考实现代理改写 140 种（新增 4 种）。
- roadmap：91 / 115（79%），85 个算子，43 个内核。

## 目标清单调整（2026-12-13，不改版本号）

作者问清单里为什么没有 pca。查 2026-11-25 的提交与 CHANGELOG，没有任何不收它的记录：起草清单时统计类只考虑了描述统计与回归，整块漏掉了降维；这份清单主要由 Claude 起草，这是 Claude 的遗漏。随后按 MATLAB 各工具箱的常用函数把清单复查了一遍，按“工程中是否常用、可信度信息是否有实际价值”分为四类，作者决定加入 A、B 两类：

- A 类（新算子，8 个）：pca、分布函数（normpdf / normcdf / norminv / tcdf / tinv / chi2cdf / fcdf，一个算子）、ttest / ttest2、广义特征值 eig(A, B)（新内核 qz）、sqrtm / logm（d2c 本来就要的 logm 内核）、residue、intlinprog（新内核 milp）、ellip（新内核 ellipfn）。
- B 类（已有算子的选项，TG-1，5 个）：skewness / kurtosis / mode（moments）、periodogram（pwelch）、initial（lsim）、makima（interp1 / spline）、fft2 / ifft2（fft）。
- C 类（10 个，v0.5 之后再评估）与 D 类（不收）见规范 12.3。

目标由 102 个变为 115 个，已覆盖 89 个（77%）；共享内核 43 个（新增 qz、milp、ellipfn 三个待新写）。实现顺序不变：按依赖层自底向上，同层按使用频率；大项（griddata、ode15s、bvp4c、pdepe）仍放在最后。

## v0.4.50-draft（2026-12-11）

起因：第 17 批，第 3 层：`regress`（10.77）与 `fminunc`（10.78）。作者的决定（2026-12-11）：regress 输出同 MATLAB 全套，另加每个系数的标准误、t、p 值；截距同 MATLAB，由 X 自带全 1 列，没有时发警告并给补丁；fminunc 用 BFGS + 自动微分梯度，缺省容差同 MATLAB。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.77（新） | RG-1 … RG-7：NaN 行跳过；秩不足报 RANK_DEFICIENT（不像 MATLAB 那样给基本解）；bint / t / p；MATLAB 的留一残差区间；R²、F 与常数项判定（含“隐含常数”）；后置条件 `statistics_resolved`（精确拟合时统计量只是舍入噪声）；t、F 分布的计算方法 |
| 2 | 10.78（新） | FU-1 … FU-7：MATLAB 缺省容差（梯度阈值相对 ‖∇f(x0)‖∞）与 ObjectiveLimit；BFGS + 强 Wolfe 线搜索；步长停止时一阶条件如实报告；Hessian 由精确梯度差分得到，`not_saddle` 列为后置条件 |
| 3 | 5.1 | 登记 `W.DOMAIN.NO_CONSTANT`、`W.DOMAIN.SADDLE_POINT` |
| 4 | 第 10 章索引、12.3 | 两个新 profile；roadmap 89 / 102，内核 40 个 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::kernels::linreg`（新） | polyfit 的最小二乘核心原样抽出（列缩放 QR、秩检验、精化、误差估计），另加 diag((XᵀX)⁻¹) 与 hat 对角；polyfit 改为调用它，结果逐位不变（RI-1） |
| `aeoi-core::kernels::dist`（新） | 正则化不完全 Beta（连分式）、t 双侧尾概率、F 上尾概率、t 分位数（zeroin）；大自由度下 ln B 用 Stirling 差分 |
| `aeoi-core::kernels::quasi`（新） | BFGS（逆 Hessian）与强 Wolfe 线搜索，带 ObjectiveLimit |
| `aeoi-numeric::regress`、`fminunc`（新） | 两个算子；fminunc 复用 fmincon 的 `optim::model` |
| golden | regress：mpmath 50 位真值（含全部统计量与留一区间），numpy / scipy 交叉核对，18 例（5 例错误，1 例精确拟合按 RG-6 预测）；fminunc：mpmath 40 位的 x*（∇f = 0 的 Newton），scipy BFGS 交叉核对，容许偏差由 H* 推出，14 例（5 例错误，1 例鞍点） |
| 一致性规则 | `rule_regress`（对真值；bint 由 scipy 的 t 分位数独立重算；R² 由返回的残差重算；b 的界由运行器自己算的 κ₂ 给出）、`rule_fminunc`（对 x*；梯度阈值；由运行器的表达式求值做四阶中心差分，独立检查 ‖∇f‖∞）。代理改写 4 种 |
| 示例 | regress：油耗对质量与功率、没有常数列、列共线；fminunc：Rosenbrock、鞍点、无下界 |

**开发中发现的问题**

- 精确拟合（数据恰好在模型上）时，残差只剩舍入噪声，σ̂、标准误、t、p 与 50 位真值相差 40%：这些量本身就是舍入误差的产物。MATLAB 照样输出。新增后置条件 `statistics_resolved`（RG-6），golden 由生成脚本根据精确残差独立预测。
- 只有截距的模型（p = 1）：真值 R² = 0，实现给出 1e-16，用相对误差比较会失败。R² 改为绝对误差比较（它是 [0, 1] 内的量）。
- 无下界的目标 −x：线搜索在 |x| ≈ 1e18 处步长低于 f 的分辨率，以“步长过小”停止，只靠后置条件标出。改为照 MATLAB 的 ObjectiveLimit（−1e20）：扩展阶段一旦低于它立即停下，报 `E.DOMAIN.UNBOUNDED`。
- 一致性规则最初用二阶中心差分独立检查梯度，截断误差（h² f‴）在 Rosenbrock 紧容差用例上超过阈值 20 倍；改为四阶中心差分。
- 收紧 optimality_tolerance 而不收紧 step_tolerance 时会先因步长停止（MATLAB 同样）；写进 FU-3，golden 的紧容差用例两者一起收紧。

**结果**

- parity：regress 的系数（列缩放后）与 50 位真值相差 1.2e-16，标准误、t、p 值最多 1e-11；fminunc 的 x 最多用掉容许偏差的 0.24，Rosenbrock 用 MATLAB 缺省容差 36 次迭代、46 次求值。
- polyfit 改用共享内核后结果逐位不变。`cargo test --workspace --release` 全部通过；`scripts/validate_examples.py` 退出码 0；`{{` 剩 0 个。
- 参考实现一致性：2344 通过 / 0 失败 / 199 跳过（2543 例）。有数值规则的算子 72 / 83（87%）。
- 变异测试全部通过：第二实现缺陷 8 种、参考实现代理改写 136 种（新增 4 种）。
- roadmap：89 / 102（87%），83 个算子，40 个内核（新增 linreg、dist；quasi 由“待新写”变为已有）。

## v0.4.49-draft（2026-12-11）

起因：作者转来另一个 AI 对剩余算子的建议，其中一条是“在信封层统一拦截 NaN / Inf”。现有机制（输入的 `NON_FINITE`、计算中的 `NON_FINITE_EVALUATION`、各算子的 `all_finite` 后置条件）已覆盖大部分情形，但都依赖每个算子自己声明检查；漏写或写错时，NaN / Inf 会以 `verified` 交给下游。作者同意补一道框架级兜底。“一律转成错误”不采纳：有些非有限值本身就是正确答案（无穿越时的裕度、带积分器的 DC 增益、`extrapolation = nan`、`includenan` 的统计量、回显的无穷界）。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 4.3 E-11c（新） | manifest `receipt.nonfinite_allowed` 列出允许非有限值的结果位置（按段前缀匹配，`*` 匹配一段）；其他位置出现时框架记 `result_finite = false`、追加 `W.EVIDENCE.POSTCONDITION_FAILED`（`details.nonfinite_fields`）、并入 `unreliable`、claim 为 `unverified`；只在失败时出现，其他收据逐字节不变 |
| 2 | 4.3 R-1 | manifest 的 `receipt` 新增可选字段 `nonfinite_allowed` |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::receipt` | `nonfinite_outside`（扫描结果，类型化数组按自身指针计）；`build_for` 接收它并按 E-11c 处理；单元测试 |
| `schemas/manifest.schema.json` | `receipt.nonfinite_allowed` |
| `scripts/write_manifests.py` | `NONFINITE_ALLOWED`：24 个算子，每项注明 profile 中的理由 |
| 一致性运行器 | 由响应自身重算未声明的非有限值；`recompute_claim` 据此给出 `unverified`；新检查 [E-11c]；数值规则因 NaN 无法评判（抛异常）时，也按 E-11c 指名报告 |
| 第二实现 | `aeoi_common` 同样实现 E-11c；六个可能给出非有限值的算子在 manifest 中声明位置 |
| 代理改写 | `nonfinite_hidden`：结果里混进一个 NaN，收据仍声称 verified |

**开发中发现的问题**

- 先对全部 golden 请求与示例跑了一遍，收集结果中出现非有限值的位置：共 24 个算子，全部属于正当情形（如 `margin` 的 Inf 裕度、`det` 奇异时的 −Inf 对数、`findpeaks` 的 `min_peak_height_effective = -Inf`、`linprog` 回显的无穷界），没有发现被掩盖的 NaN。
- 运行器原来在数值规则遇到 NaN 抛异常时只报“envelope could be judged”，看不出原因；现在会同时指出是哪个字段出现了未声明的非有限值。

**结果**

- 全部 golden 与示例的收据不变（`result_finite` 只在失败时出现）。
- 变异测试：参考实现代理改写 132 种（新增 1 种），全部按预期抓住。

## v0.4.48-draft（2026-12-10）

起因：第 16 批，第 3 层开始：`spline` / `pchip`（10.75，`interp.grid.spline`）与 `interp2`（10.76）。作者的决定（2026-12-10）：spline 返回 pp 形式 + 端点斜率 + 导数；interp2 用 MATLAB meshgrid 布局，查询支持散点与网格两种，方法 linear / nearest / cubic / spline，范围外同 interp1（缺省报错）。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.75（新） | SP-1 … SP-7：显式 `end_slopes` 代替 MATLAB 多给两个 y 值的写法；clamped 样条；pp 系数次序（最高次在前，同 mkpp）；节点处值取 y、导数取所在段；clamp 时导数为 0 |
| 2 | 10.76（新） | IT-1 … IT-7：meshgrid 布局与转置检测；一律先沿 x 后沿 y；Keys 三次卷积（a = −1/2，Keys 端点条件）及等距判据；张量积 not-a-knot 样条；网格查询与逐点查询逐位相同；范围外同 IP-3 |
| 3 | 第 10 章索引、12.3 | 两个新 profile；roadmap 87 / 102 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::kernels::spline` | 新增 `clamped_slopes`、`horner_d1` / `horner_d2`、`keys_weights` / `keys_eval_with`、`nonuniform_at`；interp1 的两个残差检查移入内核（`piece_end_rel`、`c2_rel`），interp1 的结果逐位不变 |
| `aeoi-numeric::interp1` | x、y 的校验与范围外错误抽成 `parse_xy`、`out_of_range`、`extrapolation_required`，供 spline 复用 |
| `aeoi-numeric::pp`、`interp2`（新） | `interp.grid.spline`、`interp.grid.interp2` |
| golden | `gen_golden_spline.py`：scipy CubicSpline（not-a-knot、clamped）与 PchipInterpolator，26 例（7 例错误）；`gen_golden_interp2.py`：RegularGridInterpolator（linear）、嵌套 CubicSpline（spline，与 RectBivariateSpline 交叉核对）、numpy 的 nearest-up 与 Keys，28 例（7 例错误）；都另有多项式数据的精确值 |
| 一致性规则 | `rule_spline`（系数、斜率、值与导数对参考；由返回的系数独立重建每段两端；节点取值）、`rule_interp2`（对参考；回显；网格节点处取 v；linear / nearest 落在四角之间）。代理改写 4 种（系数次序倒置、导数偏 1%、网格结果转置、节点值偏 1e-9） |
| 示例 | spline：小车位置求速度与加速度、台阶数据上的 pchip、pchip + end_slopes 冲突；interp2：peaks 散点（linear）、网格查询（spline）、v 转置 |
| `.claude/skills/aeoi-engineering-compute` | 目录加两个算子（81 个）与三条使用提示 |

**开发中发现的问题**

- scipy `RegularGridInterpolator(method = "cubic")` 不是 not-a-knot 张量积样条（与嵌套 CubicSpline 差 4e-5）；`RectBivariateSpline(s = 0)` 才是。参考改用嵌套 CubicSpline，并与 RectBivariateSpline 交叉核对（V-11）。
- 一致性运行器的默认值用例抓到 spline 的冲突错误缺 F-8 (a) 要求的 `details.conflicting_fields`：没有 xq 时写出 `derivatives: 0` 按 F-8 / H-1 应报冲突，运行器需要靠这个字段把它记为跳过。补上 `conflicting_fields`、`mode`、`mode_given`，并按 F-8 (b) 给两个补丁时另加 `ask_user`。
- 双三次方法要求的最少点数与等距性：MATLAB 文档说明 cubic 要求每个方向等距、至少 3 个点，spline 在 2、3 个点时退化为直线、抛物线；规范照此执行，不等距的 cubic 报 GRID 并给“改用 spline”的补丁。

**结果**

- parity：spline 的系数与 scipy 逐位相同，值、导数最大相对差 3.6e-16，对精确值 5.4e-14；interp2 最大差 1.2e-15·max|v|，21 个成功用例中 8 个与参考逐位相同。
- `cargo test --workspace --release` 全部通过；`scripts/validate_examples.py` 退出码 0；`{{` 剩 0 个。
- 参考实现一致性：2295 通过 / 0 失败 / 199 跳过（2494 例）。有数值规则的算子 70 / 81（86%）。
- 变异测试全部通过：第二实现缺陷 8 种、参考实现代理改写 131 种（新增 4 种）。
- roadmap：87 / 102（85%），81 个算子，38 个内核。

## v0.4.47-draft（2026-12-10）

起因：第 15 批，`ode23`（作为 `ode.ivp.solve` 的 `method` 选项）与 `integral2`（10.74）。作者的决定（2026-12-10）：integral2 用嵌套一维自适应（MATLAB 的 'iterated'），y 的积分限可以是 x 的表达式；缺省容差同 MATLAB（rel 1e-6、abs 1e-10）。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.18 OD-2a（新） | `method` ∈ {ode45, ode23}：Bogacki–Shampine 3(2)（同 scipy RK23），步长指数 −1/3、三次 Hermite 稠密输出、不做刚性检测；回显 `method`；算子版本 0.5.0 → 0.6.0（MINOR） |
| 2 | 10.74（新） | IG-1 … IG-7：变量与积分限（y 限只能用 x 与参数）、iterated 算法复用 integral 的内核、内层容差 = 外层 / 10、再二分一次的精度要求、两层误差相加的误差估计、非有限值优先于由它引起的不收敛 |
| 3 | 第 10 章索引、12.3 | 新 profile 一行、10.18 一行注明 ode23；roadmap 85 / 102 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::kernels::rk` | 改为 Butcher 表参数化的通用显式 RK 驱动 `explicit_rk`（`Tableau`：c、A、b、e、稠密输出矩阵 P、误差估计阶数、是否检测刚性）；`DOPRI54` 与新的 `BS32`；`dopri5` 成为它的包装，ode45 的全部示例与 golden 结果逐位不变（RI-1） |
| `aeoi-numeric::ode` | `method` 参数与回显；全局误差估计的说明按方法区分 |
| `aeoi-numeric::quad2`（新） | `Integral2`：两层都调用 `kernels::quad`（`adaptive`、`gk15`、`Map`），内层结果按 x 缓存 |
| golden | ode：8 个 ode23 用例与 1 个非法 method（scipy RK23；真值同前），共 43 例；integral2：`scripts/golden/gen_golden_integral2.py`（新），闭式真值与 30 位嵌套 mpmath 交叉核对，scipy dblquad 对照（V-11），17 例（6 例错误） |
| 一致性规则 | `rule_ode` 加 method 回显检查；`rule_integral2`（新）：对真值、容差与内层容差回显、变量与积分限回显、误差估计覆盖实际误差。代理改写 4 种（丢符号、隐藏误差、内层容差未收紧、ode23 标成 ode45） |
| 示例 | ode：`request.ode23.json`（同一个阻尼振子，rtol 1e-6，结果如实被标为不可依赖）；integral2：平面上的高斯积分、单位圆盘（y 限是表达式）、y 限里用了 y 的错误 |
| `.claude/skills/aeoi-engineering-compute` | 目录加 integral2、ode_ivp_solve 注明 ode23；两条使用提示（79 个算子） |

**开发中发现的问题**

- integral2 的 `y_limits` 元素最初用 `oneOf`：字符串 "Inf" 既匹配常量分支又匹配表达式分支，请求被判为 `E.VALIDATION.SCHEMA`。改为 `anyOf`。
- `log(x)·y` 在 x < 0 上：内层积分先因 NaN 达不到容差，报出的是内层 `NO_CONVERGENCE`，根本原因（非有限值）被掩盖。改为先检查非有限值，写进 IG-6。
- 1/(x·y) 在 [0, 1]² 上：二分到极小的子区间后，节点因舍入落在 y = 0 上，如实报 `NON_FINITE_EVALUATION`，而不是原先预期的 `NO_CONVERGENCE`。这是正确行为（IG-6 记了这种情况）；golden 的发散用例改为 1/(1 + x) 在 [0, ∞) × [0, 1] 上。
- y 限的表达式用一个占位名挡住内层变量，错误信息的“可用名字”里最初会露出这个占位符；已从信息中去掉，并在 `agent_hint` 里说明 y 限只能用外层变量。
- ode23 在 rtol 1e-6 下积阻尼振子 15 s，全局误差 3.2e-6，是容差的约 300 倍（scaled）；后验估计 2.9e-6 看到了这一点，结果被标为不可依赖。scipy RK23 同样设置下误差相同。这正是 OD-2a 要讲的：同一个 rtol 对两种方法意义不同。

**结果**

- parity：ode23 与 scipy RK23 的差别不超过容差的 6e-7 倍，对真值最坏用掉 T4 界的 0.50；integral2 最坏用掉容差的 1.25e-5，实际误差最多是报告误差估计的 5.7e-3 倍。
- `python3 scripts/build_spec.py`：`{{` 剩 0 个。`scripts/validate_examples.py` 退出码 0。`cargo test --workspace --release` 全部通过。
- 参考实现一致性：2222 通过 / 0 失败 / 198 跳过（2420 例）。有数值规则的算子 68 / 79（86%）。
- 变异测试全部通过：第二实现缺陷 8 种、参考实现代理改写 127 种（新增 4 种）。
- roadmap：85 / 102（83%），79 个算子，38 个内核。

## v0.4.46-draft（2026-12-10）

起因：第 14 批，第 2 层的 `cov/corrcoef`（10.72）与 `histcounts`（10.73）。作者的决定（2026-12-10）：cov 与 corrcoef 是一个算子（TG-1，`kind`），行是观测；NaN 处理 includenan + omitrows；不给 p 值（留到 regress / fitlm 与 t 分布一起）；histcounts 必须给 nbins 或 edges，不做 auto 分箱。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.72（新） | CC-1 … CC-7：形状约定（`[1, p]` 有歧义报错并给补丁）、includenan / omitrows、两遍法 + Dot2、对角线与 moments 的方差逐位相同（X-4c）、MATLAB corrcoef 的公式与截断、误差界（含均值舍入项）、后置条件 |
| 2 | 10.73（新） | HC-1 … HC-7：分箱方式必须显式、范围规则、等宽边界的 f64 公式、左闭右开且最后一箱右闭、六种归一化的定义与分母、计数守恒 |
| 3 | 5.1 | 新警告 `W.DOMAIN.ZERO_VARIANCE` |
| 4 | 第 10 章索引、12.3 | 两行新 profile；roadmap 83 / 102 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::kernels::stats` | 新增 `covariance`、`correlation`、`uniform_edges`、`bin_of` |
| `aeoi-numeric::stats2`（新） | `Cov`、`Histcounts`；半正定检查复用 `kernels::eig::sym_jacobi`（RI-1） |
| `scripts/golden/gen_golden_cov_hist.py`（新） | 真值：存储数据上的精确有理协方差（相关系数的平方根用 40 位 mpmath）；按 HC-3 公式得边界后精确计数。V-11：numpy.cov / corrcoef、numpy.histogram。cov 18 例（5 例错误），histcounts 19 例（7 例错误） |
| 一致性规则 | `rule_cov`：对照真值，另查逐位对称、相关系数单位对角与 |r| ≤ 1、半正定；`rule_histcounts`：运行器独立重算边界、计数、箱号与归一化，逐位比较。代理改写 4 种 |
| 示例 | cov：身高 / 体重 / 年龄的相关系数、协方差（对角线 = moments 的方差）、omitrows、`[1, 4]` 的歧义错误；histcounts：不等宽边界、pdf、缺分箱方式的错误 |
| `.claude/skills/aeoi-engineering-compute` | 目录加两行（78 个算子） |

**开发中发现的问题**

- 相关系数最初按 (c_ij/d_i)/d_j 逐元素计算，r_ij 与 r_ji 差 1 ulp（除法次序不同），矩阵不是逐位对称的。改为 i ≤ j 计算后镜像，写进 CC-4。
- 均值为 10⁹、标准差为 1 的用例，协方差误差超出最初的界：舍入后的均值使 Σd ≠ 0，留下 n·δ_i·δ_j 的二阶项（约 130u）。这是两遍法本身的性质；CC-5 的界补上了这一项（误差估计也随之更新），没有改算法——改用带修正项的两遍法会让对角线与 moments 的方差不再逐位相同。

**结果**

- parity：cov 最大误差 / 容差 = 0.08；histcounts 所有字段精确相等。
- `python3 scripts/build_spec.py`：`{{` 剩 0 个。`scripts/validate_examples.py` 退出码 0。`cargo test --workspace --release` 全部通过。
- 参考实现一致性：2183 通过 / 0 失败 / 198 跳过（2381 例）。有数值规则的算子 67 / 78（86%）。
- 变异测试全部通过：第二实现缺陷 8 种、参考实现代理改写 123 种（新增 4 种）。
- roadmap：83 / 102（81%），78 个算子，38 个内核。

## v0.4.45-draft（2026-12-09）

起因：第 13 批，第 2 层的 `spectrogram`（10.70）与 `hilbert`（10.71）。作者的决定（2026-12-09）：spectrogram 的参数与缺省值与 pwelch 完全一致、返回 MATLAB 的 [s, f, t, p]；hilbert 除解析信号外另给包络、展开相位与（有采样率时）瞬时频率。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.70（新） | SG-1 … SG-7：参数与缺省“同 PW-1/PW-2”，每段运算同 PW-3 但不取平均；s、p 的矩阵取向 [K, T] 同 MATLAB；段中心时间的 f64 次序；逐段的功率核对 |
| 2 | 10.71（新） | HB-1 … HB-7：复数输入报错（不像 MATLAB 静默丢虚部）、补零/截断、h 序列、包络与 BD-6 的弧度展开、瞬时频率的 f64 次序；相位按模 2π、瞬时频率按模 fs 比较 |
| 3 | 12.1 开放问题 37（新） | 展开相位在相邻差接近 ±π 时两个正确实现可能差 2π：hilbert 已写明按模 2π 比较，bode / freqz 是否统一留待决定 |
| 4 | 第 10 章索引、12.3 | 两行新 profile；roadmap 81 / 102 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::kernels::fft::segment_fft`（新） | 从 pwelch 抽出的“乘窗、补零、DFT”一段（RI-1），pwelch 与 spectrogram 共用；pwelch 的示例哈希不变（逐位相同） |
| `aeoi-core::kernels::freqresp::{wrap_rad, unwrap_arg_rad}`（新） | BD-6 展开规则的弧度版 |
| `aeoi-numeric::pwelch` | 参数解析抽成 `segment_params` / `SegParams`，供 spectrogram 调用；行为不变 |
| `aeoi-numeric::tfa`（新） | `Spectrogram`、`Hilbert` |
| `scripts/golden/gen_golden_spectro_hilbert.py`（新） | 真值：闭式窗与 40 位直接 DFT / 逆 DFT；V-11：scipy.signal.spectrogram（detrend=False）、scipy.signal.hilbert。spectrogram 12 例（5 例错误），hilbert 12 例（4 例错误） |
| 一致性规则 | `rule_spectrogram`：对照真值，时间轴由运行器按 SG-4 重算逐位比较，另查 p/|s|² 的单边因子；`rule_hilbert`：对照真值，另查包络 = |z|、相位 ≡ arg z（模 2π）且每步 ≤ π、瞬时频率由返回相位重算逐位相等。代理改写 4 种 |
| 示例 | spectrogram：线性调频的时频脊线、缺省参数、多通道错误；hilbert：调幅信号的包络与载频、线性调频的瞬时频率、复数输入错误 |
| `.claude/skills/aeoi-engineering-compute` | 目录加两行（76 个算子） |

**开发中发现的问题**

- hilbert 补零的用例里，展开相位在第 49 点与 40 位真值差 2π：那里包络只有 0.011，相邻 atan2 之差在舍入范围内接近 π，f64 与高精度各折到一边。z 本身的误差在 1e-15 量级。这是相位展开固有的不稳定，不是实现错误；HB-4 改为按模 2π 比较，并记为开放问题 37（bode、freqz 有同样的情况）。

**结果**

- parity：spectrogram 最大误差 / 容差 = 0.012，频率与时间轴逐位相等；hilbert 最大误差 / 容差 = 0.11。
- `python3 scripts/build_spec.py`：`{{` 剩 0 个。`scripts/validate_examples.py` 退出码 0。`cargo test --workspace --release` 全部通过（pwelch 的示例哈希未变）。
- 参考实现一致性：2131 通过 / 0 失败 / 198 跳过（2329 例）。有数值规则的算子 65 / 76（86%）。
- 变异测试全部通过：第二实现缺陷 8 种、参考实现代理改写 119 种（新增 4 种）。
- roadmap：81 / 102（79%），76 个算子，38 个内核。

## v0.4.44-draft（2026-12-09）

起因：第 12 批，第 2 层的 `conv`（10.68）与 `xcorr`（10.69）。作者的决定（2026-12-09）：本批只做这两个（hilbert、spectrogram 放下一批）；直接求和，不用 FFT；只接受实数；conv 的 same 按 MATLAB。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.68（新） | CO-1 … CO-6：输入、定义、三种 shape（same 起点 ⌊m/2⌋，与 numpy 不同）、规范性的 Dot2 求和次序与 Ogita–Rump–Oishi 误差界、输出与比较 |
| 2 | 10.69（新） | XC-1 … XC-6：补零规则（只在 scale = none 时）、MATLAB 的滞后约定 R_xy(m) = Σ x[n+m]·y[n]、求和次序、四种 scale 与 normalized 的分母次序、`normalized_bounded` 后置条件 |
| 3 | 5.1 | 新码 `E.DOMAIN.ZERO_ENERGY` |
| 4 | 第 10 章索引、12.3 | 两行新 profile；roadmap 79 / 102，新内核 `conv` |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::kernels::conv`（新） | 直接卷积、单个滞后的互相关、能量；每个元素一次 Dot2（复用 `kernels::sum`，RI-1），并给出向外放大的严格误差界 |
| `aeoi-numeric::conv`（新） | `Conv`、`Xcorr` 两个算子 |
| `scripts/write_manifests.py` | 两个 manifest；xcorr 的 `normalized_bounded` 登记进 `na_allowed` |
| `scripts/golden/gen_golden_conv_xcorr.py`（新） | 真值：存储数据上的精确有理和（normalized 的平方根用 mpmath 60 位）；V-11：numpy.convolve、numpy.correlate。conv 19 例（6 例错误），xcorr 23 例（7 例错误） |
| 一致性规则 | `rule_conv`、`rule_xcorr`：运行器用 Python 复现 Dot2（TwoSum、Veltkamp 拆分的 TwoProduct），按条款次序重算并要求逐位相等，再对照精确值检查误差界。代理改写 4 种（numpy 的 same 起点、普通求和、滞后方向反了、除数错） |
| 示例 | conv：多项式乘法、MATLAB 的 same、相消（numpy.convolve 得 0，这里得精确的 1）、行向量错误；xcorr：时延估计（峰在 +7）、自相关、长度不同又要 unbiased 的错误 |
| `.claude/skills/aeoi-engineering-compute` | 目录加两行（74 个算子） |

**开发中发现的问题**

- 条款前缀 `CV-` 已被 10.04 convert 使用，conv 改用 `CO-`。

**结果**

- parity：conv 300 个元素全部等于正确舍入的精确值；xcorr 186 个元素中 157 个等于正确舍入值（其余差在缩放那一次舍入），最大误差 / 容差 = 0.38。报告的误差界都覆盖实际误差。
- `python3 scripts/build_spec.py`：`{{` 剩 0 个。`scripts/validate_examples.py` 退出码 0。`cargo test --workspace --release` 全部通过。
- 参考实现一致性：2102 通过 / 0 失败 / 198 跳过（2300 例）。有数值规则的算子 63 / 74（85%）。
- 变异测试全部通过：第二实现缺陷 8 种、参考实现代理改写 115 种（新增 4 种）。
- roadmap：79 / 102（77%），74 个算子，38 个内核。

## v0.4.43-draft（2026-12-02）

起因：第 11 批，按依赖层自底向上做第 0 层的两个目标：`gradient`（10.66）与 `findpeaks`（10.67）。作者的决定（2026-12-02）：gradient 用 MATLAB 的差分公式（非等距坐标时内部只有一阶，不用 numpy 的二阶公式）；间距必须显式给出（与 trapz 同一条规则），支持一维与二维；findpeaks 按 MATLAB 的峰定义，第一版给出常用的全套选项，每个峰带 prominence 与宽度。

**规范改动**

| # | 位置 | 改动 |
|---|---|---|
| 1 | 10.66（新） | GR-1 … GR-6：输入与显式间距（OPTION_CONFLICT + ask_user）、MATLAB 公式、规范性的 f64 运算次序（两个实现逐位相同）、舍入界 3u·\|g\| 与截断阶数、输出与比较 |
| 2 | 10.67（新） | FP-1 … FP-10：位置单位、MATLAB 的峰定义（平顶取第一个样点，首尾与紧邻 NaN 不算峰）、高度 / 阈值 / prominence / 宽度 / 最小距离 / 排序的定义与次序。prominence 按“走到第一个严格更高的样点”定义，FP-5 说明它与 MATLAB 的“更高的峰”等价。halfheight 的半高线不与信号相交时的端点规则 MATLAB 没有写清，这里定义为基点并发警告 |
| 3 | 5.1 | 新警告 `W.ACCURACY.WIDTH_CLIPPED` |
| 4 | 第 10 章索引、12.3 | 两行新 profile；roadmap 77 / 102，新内核 `diff`、`peaks` |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::kernels::diff`、`kernels::peaks`（新） | 差分公式；局部极大、单调栈 O(n) 的 prominence 基点、宽度插值、最小距离筛选（RI-1：算子只做校验、过滤次序与后置条件） |
| `aeoi-numeric::gradient`、`findpeaks`（新） | 两个算子；后置条件从定义重新核对（`peaks_are_local_maxima`、`filters_satisfied`、`widths_bracket_peaks`、`all_finite`） |
| `scripts/write_manifests.py` | 两个算子的 manifest / schema / receipt / guards / coverage。另外补记 v0.4.42 手工改的 7 个 PATCH 版本号（lqr、dlqr、dare、nyquist、quadprog 0.5.1；care、kalman 0.5.2）：此前脚本重新生成会把它们改回去，违反“manifest 唯一来源”的约定 |
| `scripts/golden/gen_golden_gradient_findpeaks.py`（新） | 真值：按定义在存储数据上用有理数精确计算（findpeaks 是独立的暴力实现）；V-11：numpy.gradient（等间距）、scipy find_peaks / peak_prominences / peak_widths（无平顶、无等高的信号）。gradient 23 例（10 例错误），findpeaks 32 例（6 例错误） |
| 一致性规则 | `rule_gradient`：按 GR-3 次序重算并要求逐位相等，再对照精确差商；`rule_findpeaks`：独立暴力实现按 FP-2 … FP-8 与 FP-6 的次序重算，每个字段逐位相等。代理改写 4 种（端点用中心差分、gx / gy 对调、下标从 1 起算、prominence 改大） |
| 示例 | gradient：自由落体（等间距）、非等距、矩阵、缺间距的错误；findpeaks：带 prominence 门限、不加门限、半高宽被截断、x 与采样率冲突的错误 |
| `.claude/skills/aeoi-engineering-compute` | 目录加两行（72 个算子） |

**开发中发现的问题**

- 内核单元测试里我把 `[0, 2, NaN, 3, 1]` 的峰写成了下标 3；按 MATLAB 的定义紧邻 NaN 的样点不是峰，内核是对的，测试的预期错了。
- 示例测试里把 `[0, 5, 4, 6, 0]` 的 `width_clipped` 写成了一个元素；实际有两个峰（5 与 6），只有 5 被截断。

**结果**

- 两个算子的 parity：gradient 最大误差 / (3u·|g|) = 0.74；findpeaks 下标、峰高、prominence、位置全部精确相等，宽度最大误差 / 容差 = 0.25。
- `python3 scripts/build_spec.py`：`{{` 剩 0 个。`scripts/validate_examples.py` 退出码 0。`cargo test --workspace --release` 全部通过。
- 参考实现一致性：2052 通过 / 0 失败 / 198 跳过（2250 例；新增 golden 55 例，其中 16 例是错误用例，另有派生用例）。有数值规则的算子 61 / 72（85%）。
- 变异测试全部通过：第二实现缺陷 8 种、参考实现代理改写 111 种（新增 4 种）。
- roadmap：77 / 102（75%），72 个算子，37 个内核。未打 tag（v0.4.41 仍在 `0cc43bb`）。

## v0.4.42-draft（2026-12-02）

起因：第二实现第五轮。一个只读规范（请求视图，不含期望结果体）的实现写了 `lstsq`、`care`、`dare`、`kalman`、`quadprog`、`nyquist`：自写实 Schur / Lyapunov / 矩阵符号函数与 Riccati（不用 `scipy.linalg.solve_*_are`），以及与 bode 共用的频响流水线。六个算子在修正实现缺陷后 204 / 204 通过。它报告的 10 条发现（PY-101 – PY-110）全部成立。详见 `conformance/impls/python_scipy/SPEC_FINDINGS.md` 第五轮与处理表。

**规范改动**

| # | 位置 | 改动 | 发现 |
|---|---|---|---|
| 1 | 10.3 LQ-2，10.12、10.47 AR-2、10.48、10.49 KF-3 | 把 `symmetry_tolerance` 的缺省 1e-10 写入 profile 正文（以前只在 input schema 里） | PY-102 |
| 2 | 10.3 LQ-3 / LQ-4，10.12 DL-2，10.47 AR-1 / AR-6，10.48 DR-1 / DR-6，10.49 KF-8 | 输出的增益 MUST 由返回的解（S / X / P）按定义计算，废止把未施加的 Newton 增量只并入 K 的写法。`residual_small` 仍按 E-11b：Frobenius `care_rel_scaled` / `dare_rel_scaled` ≤ 1e-8，失败 > 1e-6。套件另用 2-范数残差与「K 与 X 一致」≤ 1e-12 做独立复核（CF-8）；1e-12 不是把 `residual_small` 改严 | PY-109 |
| 3 | 10.54 NQ-5 | 辐角核对改为沿完整缩进 D 围线，N_num = −Δarg/(2π)。当缺口落在实轴上（s = 0 或 z = 1）时，「上半 /π」会得到半整数，必须以完整围线为准 | PY-106 |
| 4 | 10.54 NQ-6 | MIMO 时 `contour` MUST 仍为对象，不得为 null；NQ-6 只把计数字段置空（与 output schema 一致） | PY-107 |
| 5 | 4.1 E-4 | 写明 `trust.error_estimate` 没有估计时 MUST 显式为 JSON `null`；省略该键与设为 null 不同，会让信封不符合 schema（CF-8）。算子 profile 不必复述 | PY-108 |
| 6 | 10.45 QP-3 | 第一阶段参考实现用 linprog 的零目标 LP / Bland 单纯形；实现 MAY 用任何能正确判定可行性的方法（例如交替投影），不相容时报 INFEASIBLE，相容时可行点须满足 QP-4 | PY-110 |
| 7 | 12.1 第 33 条 (c)、第 36 条（新） | 第二实现已覆盖 care / dare / kalman。新开放问题 36：NQ-2 的 τ = 1e-8 与其它 LTI 路径（含第二实现 `asymptotically_stable` 的 100u）是否统一，会改变已有稳定判定，不在本版本决定 | PY-105；顺带更新 OQ33(c) |
| — | （不改条款） | PY-101 是阅读范围的过程记录；PY-103 是已知的 V-3a（golden 目录 / 字段仍写 0.4.0）；PY-104 的 profile 上限本来就是 1000（与 pinv / rank 的 manifest 相同），第二实现的内部 500 改为 1000 | PY-101、PY-103、PY-104 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `kernels::riccati` / `riccati_pipeline` | 输出的 K 只由返回的 S 计算（`gain_refined(..., s_lo = 0)`）；未施加增量不再并入增益。迭代精化仍针对同一 S |
| `nyquist.rs` | NQ-5 改为完整 D 围线，N_num = −Δarg/(2π)。无虚轴极点时把 ω：−∞→+∞ 在 0 处拆成两段（避免两端都是无穷的参数化产生 NaN） |
| `parity_hp.rs` | S / lyap X 仍 ≤ 1e-12；K 容差改为 1e-10（LQ-3：K 由 f64 S 算出，不再要求与 50 位 K 逐位一致；本批最大相对误差 5.5e-11） |
| manifest / 示例信封 | lqr、dlqr、dare、nyquist、quadprog 0.5.0 → 0.5.1；care、kalman 0.5.1 → 0.5.2（G-3）。`e2e` 的 lqr manifest URI 同步。用 `aeoi-call` 重签上述算子的示例信封；仅 `lqr/response.ill_conditioned_R.json` 的 output_hash 因 K 末位 1 ulp 而改变 |
| 第二实现 | 上述算子 VERSION 同步；`op_rank` / `op_pinv` 的 `MAX_DIM` 500 → 1000（与 profile / 参考 manifest 一致）；nyquist 已按完整围线实现，care/dare/kalman 已按「K 由返回的 X 计算」实现 |
| `SPEC_FINDINGS.md` | 第五轮处理表 |

**结果**

- `python3 scripts/build_spec.py`：`spec-v0.4.md` 942 行、68 份文档、0 个断链。`scripts/validate_examples.py` 退出码 0（999 OK / 0 FAIL，1550 条 golden 请求）。`cargo test --workspace --release`（不含 `aeoi-wasm` / `aeoi-web`，由 Pages 工作流编 wasm）全部通过。
- 参考实现一致性：1980 通过 / 0 失败 / 198 跳过（2178 例）。Python 第二实现 25 个算子：937 通过 / 0 失败 / 1023 跳过（1960 例）。第五轮六个算子仍是 204 / 204。全库 golden 套件哈希 `sha256:18acc349bfd7836c8ba14b528a44b13d72a8aa45e1ffc0504c90714045d19033`（与 v0.4.41 相同，本版本未改 golden 文件）；六个算子子集 `sha256:744c3e72b07df44721d705c998a61d11cb52c08af62a8eba939646f8720f9489`。
- 高精度 `parity_hp`：S 仍与 50 位真值的 f64 舍入相对误差 0；K 最大相对误差 5.5e-11（容差改为 1e-10）。用 `aeoi-call` 重签已升 PATCH 的示例信封后，仅 `lqr/response.ill_conditioned_R.json` 的 `output_hash` 改变（K 末位 1 ulp）。nyquist 的 `result` / `output_hash` 不变；`winding_numeric` 由 −1.0000000000000002 变为 −1.0（完整围线，求值次数约加倍）。
- 变异测试全部通过：未改动的第二实现 1 次、第二实现缺陷 8 种、参考实现代理改写 107 种，全部按预期抓住或判定为等价。
- 未打 tag（v0.4.41 仍在 `0cc43bb`）。Pages CI 见推送后的 run。

## v0.4.41-draft（2026-12-01）


起因：第十批末（10c）目标函数 `fir1`、`pwelch`。设计问题沿用实现前已决定的 Q4 / Q6（窗内核同时提供 symmetric 与 periodic；fir1 缺省 symmetric，pwelch 缺省 periodic；黄金标准为闭式 / mpmath，scipy 只对照）。窗函数种类保持适度：rectangular、hann、hamming（MATLAB 缺省）、blackman、bartlett。本批不实现 `resample`；`spectrogram` 只在很小的时候才加（见结果）。

**规范改动**

| # | 位置 | 改动 | 发现 |
|---|---|---|---|
| 1 | 10.64（新） | `signal.design.fir1` 0.5.0：窗函数法 FIR；FI-2 窗公式与对称性；FI-4 奇数阶高通/带阻按 MATLAB 已写明的规则把阶数加 1 并警告 | — |
| 2 | 10.65（新） | `signal.spectral.pwelch` 0.5.0：Welch 谱；缺省 periodic Hamming；FFT 与频率轴复用 10.17（RI-1、X-4c）；本版本不去趋势、不接受 nfft < 段长 | — |

未新增开放问题：奇数阶高通/带阻加 1 是 MATLAB `fir1` 已写明的规则，沿用 TG-2 的命名对应，不是新的判定。截止频率单位沿用 butter（X-4c）。spectrogram 的时间轴、功率/STFT 与矩阵取向尚未规定，本批不做（见「结果」），不另开问题。

**已做的改动**

| 位置 | 改动 |
|---|---|
| `kernels::window`（新） | 五种窗，symmetric / periodic |
| `aeoi-numeric`：`fir1.rs`、`pwelch.rs` | `signal.design.fir1`、`signal.spectral.pwelch`（FFT 走 `kernels::fft`） |
| golden / 示例 | `scripts/golden/gen_golden_window.py`（计数见实现后的「结果」） |

**开发中发现的问题**

| 位置 | 问题 | 处理 |
|---|---|---|
| 10.65 PW-5（草稿） | 初稿把 spectrum 的 Parseval 也写成 Σ P·Δf = ‖xw‖₂² / ((Σw)²/nfft)，只在 fs = 1 时成立 | 改为：density 用 Σ P·Δf = mean ‖xw‖₂² / Σw²；spectrum 用 Σ P = mean nfft·‖xw‖₂² / (Σw)²（功率谱不乘 Δf）。这是公式笔误，不是新的判定 |
| 10.64 / 10.65 schema | `window_symmetry` 若在 schema 里写 default，一致性套件会把它填进自定义窗的请求，触发已规定的 OPTION_CONFLICT（F-7） | schema 去掉该字段的 default；省略时算子仍按 Q4 C 采用 fir1=symmetric、pwelch=periodic。不是新的判定 |
| 10.64 FI-2 | Q4 C 写「周期窗 = 长度 n+1 的对称窗去掉最后一个样点」，与 scipy `sym=False` 在 M ≥ 2 时一致；M = 1 时 scipy / MATLAB 都返回 [1]，按「n+1 再去掉末点」会得到 Hamming 的 0.08 | 写明 M = 1 两种对称都是 [1]（scipy `_len_guards`），不是新的判定 |


**结果**

- 102 个目标覆盖 75 个（74%），70 个算子；59 / 70 个算子（84%）有数值规则。共享内核 30 个已有、5 个待新写。`spectrogram` 没有做成：STFT 与功率谱、时间戳、矩阵取向和缩放都还没有规定，不是小的附加，本批不做，也不另开问题。`resample` 按计划不在本批。未新增开放问题。
- 黄金用例：`fir1` 15 个成功 + 5 个错误例，`pwelch` 10 个成功 + 4 个错误例（共 34）。parity 最坏相对误差 fir1 2.22e-16、pwelch 的 pxx 4.24e-16，频率轴与 FT-4 逐位相同。收据 1511 次成功 / 346 次错误。
- 参考实现一致性：1980 通过 / 0 失败 / 198 跳过（2178 例）；新增 4 种代理变异全部被抓住。
- 第一次推送后 Pages CI 的 wasm 示例重放失败：成功信封是在去掉 `window_symmetry` schema default 之前签发的，请求指纹含注入的缺省，与现行 schema 不一致（`request_mismatch` ×2）。已按现行 schema 重新签发 `response.success.json`。


## v0.4.40-draft（2026-12-01）

起因：第十批后半（10b）目标函数 `lsqnonlin`、`lsqcurvefit`、`lsqlin`。设计问题沿用实现前已决定的 Q5 / Q6（无约束 Levenberg–Marquardt，雅可比用已有自动微分，与 fsolve FS-2 相同；有界问题本版本不提供，留给随后的 trust-region-reflective；黄金标准为构造题的已知极小点或 mpmath，scipy 只对照）。`lsqlin` 走已有 `qp` 内核，不依赖新的非线性 `lsq` 内核；可行性判定与 `quadprog` 相同（X-4c）。本批不开始 10c（窗函数）。

**规范改动**

| # | 位置 | 改动 | 发现 |
|---|---|---|---|
| 1 | 10.61（新） | `optim.lsq.lsqnonlin` 0.5.0：无约束 LM；LN-2 自动微分雅可比；LN-5 驻定残差 E-11b；本版本无 lb/ub 字段 | — |
| 2 | 10.62（新） | `fit.nonlinear.lsqcurvefit` 0.5.0：同一内核的曲线拟合前端，判据全部引用 10.61（X-4c） | — |
| 3 | 10.63（新） | `optim.lsq.lsqlin` 0.5.0：等价严格凸 QP（H = 2CᵀC），与 quadprog 同一 `kernels::qp` 与同一套可行性 / KKT 规则 | — |
| 4 | E-11b | 默认阈值也适用于 lsqnonlin / lsqcurvefit 的驻定残差 ‖Jᵀr‖ | — |

未新增开放问题：有界非线性最小二乘已由 Q5 定为“本版本不做”；`lsqlin` 要求 C 列满秩是沿用 QP-1，不是新的判定。

**已做的改动**

| 位置 | 改动 |
|---|---|
| `kernels::lsq`（新） | 无约束 Levenberg–Marquardt；每步薄 SVD 走 `kernels::svd::svd_thin` |
| `aeoi-numeric`：`lsq.rs` | `optim.lsq.lsqnonlin`、`fit.nonlinear.lsqcurvefit`、`optim.lsq.lsqlin` |
| golden / 示例 | `scripts/golden/gen_golden_lsq.py`：lsqnonlin 13（11 成功 + 2 错误）、lsqcurvefit 9（6 成功 + 3 错误）、lsqlin 11（8 成功 + 3 错误） |

**开发中发现的问题**

- LN-4 初稿里「微小步长且梯度在一个数量级内」会在 η 略大于 1e-8 时提前停下，后置条件 `residual_small` 为 false，框架把 x 标成不可依赖。已把（b）收紧为：微小步长只有在 η ≤ 1e-8（与 E-11b 同一阈值）时才算收敛。
- 秩亏但元素为小整数的 C（例如两列成比例）在 f64 下 Cholesky 主元可能是极小的正数，PD 检验会放过去。这是沿用 QP-1 的 Cholesky 判定，不是新的规则；错误例改用零列，Cholesky 会稳定地失败。
- `r = exp(x)` 在 f64 下走到足够负时残差下溢成 0，不能作为可靠的 `NO_CONVERGENCE` 黄金用例，已从套件中去掉。

**结果**

- 102 个目标覆盖 73 个（72%），68 个算子；57 / 68 个算子（84%）有数值规则。共享内核 29 个已有、6 个待新写。
- 参考实现一致性：1935 通过 / 0 失败 / 198 跳过（2133 例）；新增 6 种代理变异全部被抓住。
- parity：lsqnonlin 11 个成功 + 2 个错误例，最坏误差 / 容差 2.04e-1；lsqcurvefit 6 个成功 + 3 个错误例，最坏 1.89e-2；lsqlin 8 个成功 + 3 个错误例，最坏 1.11e-4。
- 未开始 10c（窗函数）。未新增开放问题。

## v0.4.39-draft（2026-12-01）

起因：第十批前半（10a）目标函数 `mean`、`std` / `var`、`median`、`quantile` / `prctile`。设计问题 Q1 – Q6 由作者在实现前决定（全部取推荐方案：统计输入允许非有限值，缺省 `includenan`，提供 `omitnan`，并在 profile 里写明这是对 R-2 默认拒绝的例外；标准差缺省除以 N−1，可改除以 N；分位数按 MATLAB 缺省定义写死；窗函数的对称/周期缺省留给 10c；非线性最小二乘的 LM 与有界 TRR 留给 10b；黄金标准为 mpmath / 精确公式，scipy/numpy 只对照）。本批不实现 `cov` / `histcounts`（不算小），也不开始 10b。

**规范改动**

| # | 位置 | 改动 | 发现 |
|---|---|---|---|
| 1 | 10.59（新） | `stats.describe.moments` 0.5.0：SM-2 允许 `x` 中的 `"NaN"` / `"Inf"`，缺省 `includenan`；SM-5 缺省样本标准差（N−1），单点有限样本的 std/var 为 0 | — |
| 2 | 10.60（新） | `stats.describe.quantile` 0.5.0：QQ-3 固定为 MATLAB 缺省（Hyndman–Fan type 5）；QQ-4 中位数就是 p = 1/2 的同一条公式（X-4c） | — |
| 3 | 3.3 R-2 | 写明上述两个算子的 `x` 是输入拒绝非有限值的有意例外 | — |

未新增开放问题：NaN 策略、归一化、分位数定义均已由作者在实现前决定；没有与现有 MUST 冲突、需要另开问题的事项。

**已做的改动**

| 位置 | 改动 |
|---|---|
| `kernels::stats`（新） | 补偿均值 / 两遍补偿方差、排序、type 5 分位数；求和走已有 `kernels::sum`（RI-1） |
| `aeoi-numeric`：`stats.rs` | `stats.describe.moments`、`stats.describe.quantile` |
| golden / 示例 | `scripts/golden/gen_golden_stats.py`：moments 20（18 成功 + 2 错误）、quantile 19（15 成功 + 4 错误） |

**开发中发现的问题**

- 分位概率越出 [0, 1]（例如 1.5）由 inputSchema 的 `maximum` 拒绝，报 `E.VALIDATION.SCHEMA`，而不是 profile 初稿里的 `RANGE`。与 schur 的非法 `form` 相同，QQ-5 已改为以 SCHEMA 为准。
- 含 Inf 的切片不能先把元素转成 `Fraction`（会 `OverflowError`）；一致性规则要先走 IEEE 路径。numpy 在 [1e16, 1, −1e16] 上会丢掉低位，不能拿来当这类用例的 V-11 对照。

**结果**

- 102 个目标覆盖 70 个（69%），65 个算子；54 / 65 个算子（83%）有数值规则。共享内核 28 个已有、7 个待新写。
- 参考实现一致性：1896 通过 / 0 失败 / 198 跳过（2094 例）；新增 4 种代理变异全部被抓住。
- parity：moments 18 个成功 + 2 个错误例，最坏误差 / 容差 1.56e-2；quantile 15 个成功 + 4 个错误例，最坏 0（与 type 5 公式逐位一致）。
- 未做 `cov` / `histcounts`（不算小），未开始 10b。

## v0.4.38-draft（2026-12-01）

起因：第九批目标函数 `expm`、`schur`、`lsqminnorm`。设计问题 Q1 – Q6 由作者在实现前决定（全部取推荐方案：三个算子；独立的 `linalg.system.lstsq`，描述对应 MATLAB `lsqminnorm`；与 rank/pinv 同一 SVD 秩规则；schur 带 `form: real|complex`，无 ordschur，2×2 块为 dlanv2 标准形，一致性比较不变量；expm 以交换残差为 E-11b 后置条件，溢出报 `E.NUMERICAL.OVERFLOW`；mpmath 50 位黄金标准，入库前用 scipy 对照）。

**规范改动**

| # | 位置 | 改动 | 发现 |
|---|---|---|---|
| 1 | 10.56（新） | `linalg.func.expm` 0.5.0：EM-3 交换残差 E-11b（≤ 1e-8，> 1e-6 报 `NO_CONVERGENCE`）；EM-4 溢出报 `OVERFLOW`（`retryable: false`），不把 Inf 写入 E；EM-5 条件数估计是下界，n > 80 为 null | — |
| 2 | 10.57（新） | `linalg.decomp.schur` 0.5.0：SH-1 `form` 为 real\|complex，非法枚举报 SCHEMA；SH-2 2×2 块为 dlanv2 标准形；SH-3 复形式经已有 `rsf2csf`；SH-5 一致性比较不变量，不对 U、T 逐元素比较；本版本无 ordschur | — |
| 3 | 10.58（新） | `linalg.system.lstsq` 0.5.0：描述对应 MATLAB `lsqminnorm`（TG-2）；LM-3 与 rank/pinv 同一秩规则（X-4c）；LM-4 `residual_small` 针对截断算子 A_r 的法方程 | — |
| 4 | 5.1 | 新错误 `E.NUMERICAL.OVERFLOW` | — |
| 5 | E-11b | 阈值默认也适用于 expm 的交换残差与 lstsq 的截断法方程残差 | — |
| 6 | `docs/reference-impl.md` RI-1 | `expm_checked`、公开的 `rsf2csf`、仅 schur 算子使用的 `standardize_real_schur`、lstsq 与 pinv/rank 共用 `rank_decision` | — |

未新增开放问题：非法 `form` 走已有的 SCHEMA（枚举）；Q5 的非有限值表示已在 v0.4.37 按 R-2 关闭（OQ35）。

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::linalg::expm_checked` | 与既有 `expm` 同一算法，非有限或 Padé 分母奇异时返回 None；c2d/step/impulse/lsim 的成功路径不变 |
| `kernels::eig::rsf2csf` | 从 `complex_schur` 抽出并公开；`eig` 的复 Schur 路径意图上逐位不变 |
| `kernels::schur::standardize_real_schur` | dlanv2 标准 2×2 块、实 2×2 上三角化、1×1 列符号约定；只给 schur 算子调用 |
| `aeoi-numeric`：`expm.rs`、`schur.rs`、`subspace.rs` 中的 `Lstsq` | 三个新算子 |
| golden / 示例 | `scripts/golden/gen_golden_expm_schur_lstsq.py`：expm 23、schur 22、lstsq 23 |

**开发中发现的问题**

- 对角元 400 / 500 的矩阵指数在 f64 里仍有限（exp(500) ≈ 1.4×10¹⁷⁷），不能当作溢出用例；溢出约在 709.78。
- 非法 `form: "ordered"` 由 inputSchema 枚举拒绝，报 `E.VALIDATION.SCHEMA` 而不是 `RANGE`。
- 对构造的 SVD 做十进制舍入会把种植的奇异值推进歧义带；调用方给出较大 `tol` 时，完整法方程残差是 σ_dropped 量级，LM-4 改为检查 A_r。

## v0.4.37-draft（2026-12-01）

起因：作者决定开放问题 35（v0.4.36 新）：DC 增益等输出的非有限值按现有 3.3 R-2 / R-3、3.10 R-3 输出字符串 `"Inf"`、`"-Inf"`、`"NaN"`，不加 `{value: null, nonfinite: ...}` 标注。

**规范改动**

| # | 位置 | 改动 | 发现 |
|---|---|---|---|
| 1 | 12.1 第 35 条 | 关闭，移到本文件附录 | 作者决定 |
| 2 | 10.55 DG-2 | 写明不另加 `nonfinite` 标注 | — |

**已做的改动**：无代码改动；v0.4.36 的 `control.lti.dcgain` 已按 R-2 实现，算子版本与示例不变。

## v0.4.36-draft（2026-12-01）

起因：第八批目标函数 `nyquist`、`dcgain`。设计问题 Q1 – Q6 由作者在实现前决定（全部取推荐方案：SISO 给 N、P、Z 与闭环稳定性并自检；缩进围线上的解析计数、边界极点不计入 P；MIMO 只给曲线点；频点规则沿用 bode；积分器与 0/0 给 Inf / NaN；dcgain 与 step 共用一个内核并有 E-11b 残差）。

**规范改动**

| # | 位置 | 改动 | 发现 |
|---|---|---|---|
| 1 | 10.54（新） | `control.lti.nyquist` 0.5.0：NQ-1 频点与求值引用 BD-1、BD-2、BD-3、BD-5；NQ-2 边界带 τ = 1e-8，边界极点缩进、不计入 P；NQ-3 N = Z − P，顺时针；NQ-4 闭环根在边界上或闭环降阶时计数为 null；NQ-5 与求根无关的辐角原理核对 `winding_consistent`（`sampled`）；NQ-6 MIMO 只给点；NQ-7 与 margin、loopsens 的 `closed_loop_stable` 同一判定（X-4c） | — |
| 2 | 10.55（新） | `control.lti.dcgain` 0.5.0：DG-2 非有限值按 R-2 / D-2；DG-3 与 poles_zeros、step 共用一个内核；DG-4 E-11b 残差（≤ 1e-8，> 1e-6 报 `E.NUMERICAL.SINGULAR`）；DG-5 独立路径复查 `freqresp_agrees`；DG-6 与 python-control 的有意差别 | — |
| 3 | 5.1 | 新警告 `W.DOMAIN.NYQUIST_COUNT_UNAVAILABLE`（`details.reason`：`critical_point_on_curve` / `closed_loop_improper` / `mimo`） | — |
| 4 | 3.10 D-2，10.7，10.14，10.16 | 负单位反馈的闭环稳定性加边界带：距虚轴 / 单位圆 ≤ 1e-8 的闭环根算不稳定；margin 0.4.1、loopsens 0.5.1、pidtune 0.5.1（PATCH，G-3） | 写 golden 时发现：20/(s(s+1)(s+4)) 的闭环根恰为 ±2j，舍入后 Re ≈ −1e-16，margin 的严格判据给“稳定”，而 nyquist 报告曲线经过 −1 |
| 5 | 12.1 第 35 条（新） | Q5 中同意加入的 `{value: null, nonfinite: "+inf"}` 表示与 3.3 R-2 / R-3、3.10 R-3、D-2 的 MUST 冲突，没有加入；dcgain 按 R-2 输出 `"Inf"` / `"-Inf"` / `"NaN"`；是否修改 R-2 由作者决定 | 实现时发现 |
| 6 | `docs/reference-impl.md` RI-1a | 新的共享模块 `freq_pipeline`（roadmap `frpipe`）与 `kernels::freqresp::dcgain` | — |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-control/src/freq_pipeline.rs`（新） | 从 bode.rs、margin.rs 抽出：`parse_grid`、`evaluate`（tf Horner / zpk / ss LU 与 κ₂ 估计）、`near_pole_warning`、`siso_tf`、`closed_loop`、`on_boundary`、`strictly_stable` |
| `kernels::freqresp` | DC 增益从 poles_zeros 移入（`dcgain`、`dc_system_matrix`、`dc_solve`、`zpk_dc`、`dc_warnings`）；step 的稳态值改用 `dc_solve` |
| bode、margin、poles_zeros、step | 改调共享模块；8 个算子的 363 个 golden 输出与改动前逐位相同 |
| loopsens | `closed_loop_stable` 改用 `strictly_stable`（与 margin 判定一致） |
| `nyquist.rs`、`dcgain.rs`（新） | 两个算子；nyquist 的辐角跟踪自适应二分，单步 ≤ π/8，评估上限 200000，跟踪不完时 `winding_consistent` 为 null |
| golden | `scripts/golden/gen_golden_nyquist_dcgain.py`：nyquist 48 例（python-control，点经 50 位 mpmath 核对并替换，计数经 50 位求根的 Z − P 核对）；dcgain 37 例（`golden/mpmath`，精确有理数真值） |
| 测试 | `tests/parity_freq8.rs`（`reports/parity-nyquist.json`、`parity-dcgain.json`）；`tests/examples.rs::freq8_examples`（手算：2/(s − 1) 的 N = −1、P = 1、Z = 0；dcgain 0.75、积分器 `"-Inf"`） |
| 一致性套件 | `rule_nyquist`（κ(ω) 由运行器从请求的极点重算；计数相等；N = Z − P；P、Z 由运行器用 numpy 求根独立重算）、`rule_dcgain`（非有限字符串严格相等；SISO tf / zpk 由运行器重算 num(s0)/den(s0)）；代理变异 `nyquist_conjugate`、`nyquist_ccw_convention`、`nyquist_boundary_poles_in_P`、`dcgain_inf_sign` |
| roadmap | nyquist、dcgain 完成；新内核行 `frpipe`；bode、margin、loopsens、step、poles_zeros 的依赖补全 |

**结果**

- 102 个目标覆盖 63 个（62%），60 个算子；49 / 60 个算子（82%）有数值规则。
- 参考实现一致性：1772 通过 / 0 失败 / 198 跳过（1970 例）；变异测试：第二实现 8 种、代理 86 种，全部被抓住。
- parity：nyquist 44 + 4 错误例，最大点误差 / 容差 6.9e-6，计数全部一致；dcgain 35 + 2 错误例，最大误差 / 容差 2.8e-3，7 个非有限值全部一致。
- 与 python-control 的有意差别（D-2）：s/(s(s+1)) 的 DC 增益为 1（python-control NaN）；A 奇异的 MIMO 逐通道给值（python-control 全部 Inf）。

## v0.4.35-draft（2026-11-29）

起因：第二实现第四轮。一个只读规范的子代理在 Python 第二实现里写了 `filtfilt`、`freqz`、`cheby1`、`cheby2`、`fminbnd`：数字滤波层（转置 II 型递推、稳态初值、Horner 与误差界、切比雪夫原型、零极点变换、双线性变换、sos 配对）与 Brent 全部自写，结果路径上不调用 scipy.signal、scipy.optimize、numpy.linalg 或 LAPACK。五个算子第一次运行就全部通过，但它报告的 21 条发现（PY-80 – PY-100）全部成立：通过有一部分靠的是读参考示例与 golden 反推（Horner 的补齐方式、w 与 f 的运算次序、cheby 的阶数上限），不是靠条款。详见 `conformance/impls/python_scipy/SPEC_FINDINGS.md` 第四轮与处理表。

**规范改动**

| # | 位置 | 改动 | 发现 |
|---|---|---|---|
| 1 | 10.50 FF-2 | “Σa = 0”改为数值判据 \|Σa\| ≤ 4·m·u·Σ\|a\|（从左到右求和；离阈值远时与求和次序无关） | PY-82（真缺陷：a = [1, −0.1, −0.2, −0.7] 一个实现报错、另一个返回 1e33） |
| 2 | 10.50 FF-2 – FF-6 | sos 每节的初值用该节的 b、a 与该节输入；`difference_equation` 是相对量并写明不检验初值与延拓；一致性容差是 parity 的 4 倍；`bitwise` | PY-83、PY-84、PY-85、PY-80 |
| 3 | 10.25 FL-1、FL-5 | b、a 都必须给出（缺一个报 SCHEMA）；sos a0 = 0 的 path；单位圆上的极点按算出的根判定 | PY-86 |
| 4 | 10.51 FZ-1 – FZ-6 | w、f 的 f64 运算次序（一致性改为逐位比较）；显式 w 的约束；Horner 的补齐与方向、误差界与 sos 合并；POLE_ON_GRID 判据 c_den ≥ 1/2；parity.yaml 的阈值说明改正；`bitwise` | PY-87 – PY-91、PY-80 |
| 5 | 10.24 BW-1、BW-2、BW-4、BW-5 | 阶数上限 30 与 RANGE / SHAPE；`sample_rate_hz` 的冲突与 `cutoff` 回显；64 个频点的定义；sos 配对规则写全；`edge_gain` 用零极点形式求 | PY-93、PY-94、PY-95 |
| 6 | 10.52 CH-1、CH-3、CH-4，10.53 C2-1、C2-3、C2-4 | 只引用 BW-1 除第一款（−3 dB）以外的各款；edge_gain 的求值与判据；确定性按 M-7b | PY-92、PY-94、PY-80 |
| 7 | 10.46 FB-2、FB-4、FB-5 | Brent 细节 MUST 同 FMM fmin 并逐条列出；求值不超过上限；探测点的运算次序、非有限值跳过、警告给哪个点；`probe_local_minimum` 覆盖改为 `sampled` | PY-96 – PY-100 |
| 8 | 2.1 M-7b（新） | profile 写的确定性等级是参考实现的声明，各实现按 M-7a 自定；`tolerance_class` 则 MUST 与 profile 一致 | PY-80、PY-81 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `kernels::filter::lfilter_zi` | 上表第 1 条的判据；其余 golden 与示例逐位不变 |
| manifest | filtfilt 容差类 T1 → T2；fminbnd 的 `probe_local_minimum` 覆盖 `test_points` → `sampled`，描述与 provenance 的探测次数改正；filtfilt 的前提说明 |
| golden | filtfilt 新增 `pole_indistinguishable_from_one`（15 例） |
| `conformance/rules_numeric.py` | `rule_freqz` 的 w、f 改为逐位比较 |
| 第二实现 | 新文件 `aeoi_iir.py`、`op_filtfilt.py`、`op_freqz.py`、`op_cheby.py`、`op_fminbnd.py`；`steady_state_zi` 按新的 FF-2 判据改了一行（其余是子代理原样） |

**结果**

- 第二实现 19 个算子 733 通过 / 0 失败 / 3 跳过（新增五个算子 113 例）；四轮共 100 处规范问题。
- 参考实现：一致性 1685 通过 / 0 失败 / 198 跳过（新增 1 个 golden 用例）；代理改写 82 种不变；有第二实现检验的规则 19 / 47。

## v0.4.34-draft（2026-11-29）

起因：作者 2026-11-29 要求补上 lqr、dlqr、lyap 的残差检查（12.1 第 33 条 (a)），并审计第 7 批新算子是否尽量复用已有的内核与算子（对照 `roadmap/`）。工作期间第六批（v0.4.32 filtfilt / freqz、v0.4.33 cheby1 / cheby2）先推送，本版本在其后重新编号为 v0.4.34。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| A | 4.1 E-11b | 缩放残差 MUST 是后向误差形式，profile MUST 写出精确定义；没有特别理由时阈值取 1e-8（`residual_small`）/ 1e-6（报错）；lqr、dlqr、lyap 已满足 | 解决 12.1 第 33 条 (a)。lyap 的离散残差原来只写“离散类似”，第二实现据此用了不同的分母 |
| B | 10.3 LQ-1、10.12 DL-1、10.10 LY-1 / LY-2（新） | 三个算子的残差定义、`residual_small` 后置条件与 > 1e-6 报 `E.NUMERICAL.NO_CONVERGENCE`；lyap 含 `type = "discrete"`（= dlyap） | 同上。阈值与 care/dare 相同：都是后向误差形式；golden 成功用例的最大值 9.4e-13（lqr，cond(R) ≈ 1e12），其余 ≤ 6e-16，余量四个数量级以上 |
| C | 5.1 X-4c（新） | 解同一个数学问题的算子（lqr 与权重半正定时的 care、dlqr 与 dare、kalman 与对偶的 care/dare），存在性判定 MUST 一致 | 审计发现：roadmap 只登记数值内核，两个算子可以调同一个 Riccati 内核、却各写一份存在性检验 |
| D | 12.3 | roadmap 的依赖可以是共用的求解流程（`arepipe`） | 同上 |
| E | 10.47 AR-6、10.49 KF-7 / KF-8 | care、kalman 0.5.1：PBH 诊断值改由共享内核计算（末位 ≤ 1 ulp）；kalman 补上残差 > 1e-6 时报错（0.5.0 漏了） | 审计发现 |
| F | 12.1 第 33 条 | 删去已解决的 (a)，新增 (d)：X-4c 尚无机械检查 | |

**审计结果（对照 `roadmap/targets.py`）**

- kalman 确实复用了 lqr/dlqr 的求解流程（`care_core` / `dare_core`），care、dare 也是；数值部分（符号函数、Newton–Kleinman、SDA、Newton–Hewer、Stein 方程）全部来自 `kernels::riccati` 与 `sysalg::lyap_bs`，特征值来自 `eig`，Cholesky / SVD 来自 `kernels::nalg`。没有重写数值内核。
- 但有三处不符合 RI-1 的精神：(1) 共用的流程放在 `lqr.rs` / `dlqr.rs` 两个算子文件里，roadmap 只记了 `riccati`，看不出 care、dare、kalman 其实依赖 lqr/dlqr 的代码；(2) 连续流程里的 PBH 检验是 `sysalg::pbh` 的内联拷贝（v0.2 起就在 lqr 里，care、kalman 继承了它）；(3) kalman 的对称性检验与联合协方差半正定检验是 `parse_lq` 的拷贝。
- 另外：kalman 0.5.0 没有残差 > 1e-6 时的报错（care、dare 有），E-11b 只做了一半。
- lyap / dlyap：同一个算子、同一个 `sysalg::lyap_refined`，没有问题。

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-control/src/riccati_pipeline.rs`（新） | 从 `lqr.rs` / `dlqr.rs` 抽出 `parse_lq_with`、`care_core`、`dare_core`，加上共用的 `symmetric_within`、`joint_min_eig`、E-11b 判定（`RES_FAIL` / `RES_OK`、`res_fail_err`）；PBH 改调 `sysalg::pbh`。`lqr.rs`、`dlqr.rs` 只剩算子本身 |
| `are.rs`、`kalman.rs` | 残差判定交给共享流程；kalman 改用共享的对称性与协方差检验 |
| `lyap.rs` | 残差后置条件与报错 |
| `scripts/write_manifests.py` | lqr 0.4.0 → 0.5.0、dlqr 0.4.0 → 0.5.0、lyap 0.5.0 → 0.6.0（G-2）；care、kalman 0.5.0 → 0.5.1（G-3）；三个算子的 `receipt.postconditions` 加 `residual_small` |
| `roadmap/targets.py` | 新内核条目 `arepipe`（依赖 riccati、eig、cdense、dense）；lqr、dlqr、care、dare 依赖 `arepipe`，kalman 依赖 `arepipe`、`dense`；`riccati` 补记直接依赖 `eig`、`sum` |
| `conformance/rules_control.py`、`aeoi_conformance.py` | E-11b 检查（已声明、已报告、报 true 时与运行器重算的残差一致）用于 lqr、dlqr、lyap、care、dare、kalman；lyap 新增运行器重算残差；**dlqr 新增数值规则**（与 dare 同一组不变量） |
| `conformance/tests/` | 代理变异 +3：`lyap_residual_small_dropped`、`kalman_residual_overclaim`、`dlqr_S_wrong`；第二实现变异 `overclaims` 改为“声明的后置条件为 false 仍声称 verified”（lyap 有了后置条件，原来的缺陷不再是缺陷） |
| `conformance/impls/python_scipy/op_lyap.py` | 按 LY-1 改正离散残差的分母，补上 `residual_small` 与报错 |
| `docs/reference-impl.md` | RI-1a：解同一方程的算子共用整条求解流程，流程放在独立模块并登记到 roadmap |

**结果**

- 结果逐位不变：258 个 golden 用例（lqr、dlqr、lyap、care、dare、kalman）的状态、错误码、result、warning 与改动前逐位相同；唯一差别是 lqr、care、kalman 的 `condition.pbh_*` 末位（≤ 1 ulp），以及新增的 `residual_small`（全部为 true）。
- `cargo test --workspace --release` 全部通过；`validate_examples.py` 0；一致性套件 1684 通过 / 0 失败 / 198 跳过（共 1882；dlqr 的 22 个 golden 用例不再跳过）；有数值规则的算子 47 / 58；代理改写 82 种；变异测试全部按预期。

## v0.4.33-draft（2026-11-29）

起因：第六批的后半，`cheby1` 与 `cheby2`。两个原型加进 `kernels::iir`，校验、频率变换、双线性变换、b/a 与 sos、后置条件全部复用 butter 的代码。

作者的决定（2026-11-29）：

- 做成两个算子 `signal.design.cheby1`、`signal.design.cheby2`（参数不同：Rp 与 Rs；截止频率含义也不同），与 MATLAB 一一对应。roadmap 原写的单个 `signal.design.cheby` 作废。
- cheby2 的截止频率同 MATLAB、scipy：阻带边缘；结果回显 `edge_meaning`。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | `profiles/10.52-cheby1.md`（新） | CH-1 – CH-4；ε² 用 expm1；`edge_gain` 目标 10^(−Rp/10)，相对偏差 | 小波纹时 10^(Rp/10) − 1 直接相减丢有效数字 |
| 2 | `profiles/10.53-cheby2.md`（新） | C2-1 – C2-4；截止频率是阻带边缘，回显 `edge_meaning` | 同名参数在 butter、cheby1、cheby2 里含义各不相同 |
| 3 | 第 10 章索引 | 加 10.52、10.53 | — |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `kernels::iir` | 新增 `cheb1ap`、`cheb2ap`、`ripple_eps2`（expm1） |
| `aeoi-numeric/src/butter.rs` | 校验与执行抽成 `validate_iir` / `execute_iir`，三个算子按原型区分（butter 的输出不变） |
| `scripts/golden/gen_golden_cheby.py`（新） | 50 位真值；入库前按定义性质核对（V-11：稳定、边缘增益、1200 点上的等波纹界）；b/a 警告按 f64 展开的偏差预测 |
| `conformance/rules_numeric.py` | `rule_cheby`：对真值；运行器由返回的 sos / zpk 重算边缘增益与等波纹界、b/a 偏差 |
| 代理变异 | `cheby1_even_gain_uncorrected`、`cheby2_edge_mislabelled`（共 79 种） |

**开发中发现的问题**

- scipy 的 `cheb1ap` 用 `10**(0.1*rp) - 1`：Rp = 1e-6 dB 时零极点相对误差 9.4e-12；本实现用 expm1，1.3e-15。
- 4 阶 48–52 Hz 带阻（8 阶）的 b/a 已失去精度：原计划作为普通成功示例，改为“b/a 被标出、zpk 与 sos 可用”的示例。

**结果**

- 46 个新 golden 用例（34 个成功、12 个错误）全部通过；零极点最大相对误差 cheby1 1.3e-15、cheby2 3.6e-15。butter 的 golden 与示例逐位不变。
- 一致性：参考实现 1662 通过 / 0 失败 / 220 跳过（共 1882）；46 / 58 个算子有数值规则；代理改写 79 种。
- 目标进度 61 / 102（60%；信号 6 / 15），58 个算子。

## v0.4.32-draft（2026-11-29）

起因：第六批，`filtfilt` 与 `freqz`（与 v0.4.28 – v0.4.31 的第七批同时进行，推送时重新编号：本批原定的 v0.4.27、10.47、10.48、开放问题 33 已被占用）。前者在 filter 内核上加稳态初值与奇延拓，后者复用 bode 的 Horner 频率响应内核。

作者的决定（2026-11-27）：

- `filtfilt` 的两端处理同 MATLAB：奇延拓 3·(nfilt − 1) 个样本，稳态初值乘以每一趟输入的第一个样本。
- `freqz` 的缺省频点同 MATLAB：[0, π) 上 512 个点，不含 π。
- `freqz` 输出 h、幅度（dB）与展开的相位（rad）。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | `profiles/10.50-filtfilt.md`（新） | FF-1 – FF-6；`pad_length`、`padding` 回显 | 两端的值由延拓约定决定，MATLAB 与 scipy 的缺省不同（scipy 多延拓 3 个样本） |
| 2 | `profiles/10.51-freqz.md`（新） | FZ-1 – FZ-6；分子、分母的误差界分开；数值上为零的点也发 `W.NUMERICAL.ZERO_ON_GRID` | e^{jπ} 在 f64 里不是 −1，单位圆上的零点算出来是 1e-16 量级而不是 0 |
| 3 | 5.1 | 新码 `E.DOMAIN.NO_STEADY_STATE`（Σa = 0，没有稳态初值） | 问题本身不成立，不是数值失败 |
| 4 | 12.1 | 开放问题 34：bode（BD-4、BD-5）与 freqz（FZ-3、FZ-4）在零点附近的警告不统一 | 改 bode 会改变已有 golden 的警告集合，暂不动 |
| 5 | 第 10 章索引 | 加 10.50、10.51 | — |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `kernels::filter` | 新增 `lfilter_zi`（闭式稳态初值，不解方程组）、`odd_extend`、`filtfilt_ba` |
| `aeoi-numeric/src/filter.rs` | 滤波器形式的解析、`de_residual`、`unstable_poles` 改为 crate 内可见，供 filtfilt、freqz 复用 |
| `aeoi-numeric/src/zerophase.rs`（新） | 两个算子；freqz 用 `kernels::freqresp` 的 `horner`、`gamma`、`mag_phase` |
| `scripts/golden/gen_golden_zerophase.py`（新） | filtfilt 真值：同一算法 40 位；freqz 真值：同一组 f64 频点上的 B/A 40 位与分子、分母的条件数；警告由真值预测，用例避开阈值附近 |
| `conformance/rules_numeric.py` | `rule_filtfilt`（对真值；运行器用 Python 浮点独立重算 FF-1 – FF-3）、`rule_freqz`（对真值；幅度、相位与返回的 h 一致；相位展开） |
| 代理变异 | `filtfilt_y_delayed`、`filtfilt_padding_mislabelled`、`freqz_conjugate`、`freqz_phase_wrapped`（共 73 种） |

**开发中发现的问题**

- freqz 最初只有一个合并的误差界，零点阈值 1e-6：butter4 在 ω = π 处有四重零点，缺省网格离 π 只差一步，分子的界就有 1e-6 量级，结果却仍有 6 位以上有效数字，于是每个 Butterworth 低通都会警告。改为分子、分母分开估计，零点阈值取 1/2（连数量级都不能保证时才警告）。
- 接近极点的用例最初取 r = 1 − 1e-9，分母的界离 NEAR_POLE 的阈值太近，生成脚本的预测不稳；改为 r = 1 − 1e-13。
- 一致性运行器派生“写出默认值”的用例（n = 512 与显式 w 同时出现）时，freqz 报 OPTION_CONFLICT 但没有 `conflicting_fields`，运行器无法判定为跳过；补上该字段（F-8）。

**结果**

- 28 个新 golden 用例（16 个成功、12 个错误）全部通过；filtfilt 最坏用掉容差 0.016，freqz 0.032。
- 两个算子随 v0.4.27 的规则直接取版本 0.5.0、`bitwise`（与 v0.4.31 的 care / dare / kalman 相同）；尚未在 5 平台流水线上单独跑过，推送后由 CI 检查。示例响应用本容器的 rustc 1.97.0 生成，其余算子的示例仍是 1.85.1 的 build 字符串（结果哈希不受影响）。
- 一致性：参考实现 1608 通过 / 0 失败 / 220 跳过（共 1828）；44 / 56 个算子有数值规则；代理改写 77 种。
- 目标进度 60 / 102（59%；信号 5 / 15），56 个算子。

## v0.4.31-draft（2026-11-29）

起因：路线图第 7 批（`dlyap`、`care` / `dare`，之后 `kalman`）。作者 2026-11-29 指定本批由 Claude 做；同一时间另一个 agent 做第 6 批（信号）。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| A | 4.1 E-11b（新） | 解方程的算子 MUST 把方程残差列为后置条件；残差超过“不可用”阈值 MUST 报错而不是返回结果 | Q 不定的 CARE，Hamiltonian 有虚轴特征值时，参考实现按 lqr 流程返回了残差 4.2、不对称 1.4 的 X：闭环恰好稳定，声明的后置条件全部为 true，`claim` 为 `verified` |
| B | 7.1 V-11（新） | 参考值入库前 MUST 用与参考引擎无关的判据验证（残差、稳定化） | Q 不定时 `scipy.linalg.solve_continuous_are` 不报错地返回非稳定化解或残差 O(1) 的矩阵；照存会把正确报错的实现判为不一致 |
| C | 12.3 TG-1、TG-2（新） | MATLAB 函数若只是已有算子的参数变体（同内核、同输入输出、同错误码）MUST 映射为选项；`description` MUST 点名覆盖的 MATLAB 函数 | `dlyap` 与 `lyap` 同一个 Bartels–Stewart / Stein 内核，另立算子只会多一份 manifest；care 与 dare 算法、判据、错误码不同，分立 |
| D | 5.1 | 新码 `E.DOMAIN.NOT_DETECTABLE`、`E.DOMAIN.COVARIANCE_NOT_PSD`、`W.NUMERICAL.NEAR_UNDETECTABLE`；经由变换后的问题求解时，码与 path MUST 映射回本算子的输入（KF-6） | kalman 通过对偶 CARE/DARE 求解；对偶问题里的 `/B`、“加执行器”补丁对估计问题没有意义 |
| E | 第 10 章 | 新 profile 10.47 `control.math.care`（AR-1 – AR-6）、10.48 `control.math.dare`（DR-1 – DR-6）、10.49 `control.design.kalman`（KF-1 – KF-8） | 本批算子 |
| F | 12.1 第 33 条（新） | lqr/dlqr/lyap 尚无残差后置条件；不定权重 DARE 的不存在只能报 NUMERICAL；descriptor / icare G 项 / H ≠ 0 的 Kalman 不在范围；第二实现未覆盖 | 本批发现、未在本版本解决 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-control` `lqr.rs` / `dlqr.rs` | 求解流程抽成 `care_core` / `dare_core`（RI-1），`parse_lq_with` 支持交叉项改名与“权重可不定”；CARE 加残差守卫：疑似虚轴特征值且缩放残差 > 1e-6 时报 `HAMILTONIAN_IMAG_AXIS_EIG`。lqr、dlqr 的示例与 golden 输出逐位不变 |
| `aeoi-control` `are.rs`、`kalman.rs`（新） | `control.math.care`、`control.math.dare`、`control.design.kalman`（版本 0.5.0，bitwise） |
| `scripts/write_manifests.py` | 三个 manifest、收据（后置条件含 `residual_small`；`X_psd` 列入 `na_allowed`）；`lyap` 的 description 点名 MATLAB `lyap` / `dlyap`（TG-2） |
| `golden/python-control/control.{math.care, math.dare, design.kalman}/0.4.0/` | 31 / 30 / 41 例（`scripts/golden/gen_golden_riccati.py`，种子 20261129；每个参考值验证稳定化与残差 ≤ 1e-10，标量闭式解用 mpmath 50 位核对） |
| `rust/aeoi-control/tests/parity_riccati.rs`、`tests/examples.rs` | parity：0 失败，误差/容差最大 1.8e-3；报告 `reports/parity-{care,dare,kalman}.json` |
| `conformance/rules_control.py` | 三个算子的数值规则（运行器由请求重算残差、增益一致性、稳定性）；代理变异 +4（`care_X_wrong`、`dare_weight_psd_flipped`、`kalman_filter_gain_as_L`，以及等价变异 `dare_poles_reordered`） |
| `roadmap/targets.py` | `dlyap` → `control.math.lyap（type=discrete）`；care、dare、kalman 完成 |

**开发中发现的问题**

1. 按 lqr 流程求 Q 不定的 CARE 会静默返回错误的解（见 A）。lqr 本身要求权重半正定，不受影响，但它和 dlqr、lyap 同样没有残差后置条件（12.1 第 33 条）。
2. scipy 的 Riccati 求解器对不定 Q 不检查结果（见 B）。生成器丢弃了这类参考值；实现在这些输入上报错的，作为预期报错用例。
3. python-control 的 `lqe` / `dlqe` 不接受互协方差 Nn，部分形状也不支持；Nn ≠ 0 的 kalman 参考值改用 scipy 解对偶问题，Nn = 0 时与 python-control 互相核对。
4. 离散 Kalman 有预测型与滤波型两个增益；profile 规定 L 为预测型（与 MATLAB `kalman`、python-control `dlqe` 一致），另给 M、Z，并以变异 `kalman_filter_gain_as_L` 覆盖。

**结果**

- 目标覆盖 58 / 102（控制 28 / 35），54 个算子。
- `cargo test --workspace --release` 全部通过；`validate_examples.py` 0；一致性套件 1575 通过 / 0 失败 / 217 跳过（care 31、dare 30、kalman 41 个 golden 用例全过）；变异测试全部按预期。

## v0.4.30-draft（2026-11-28）

起因：v0.4.29 针对 XG_02、AV_03 的重跑表明，F-5(c) 仍不接受“85 Hz”对 `wc_rad_s = 534.07` 的 2π 换算；模型把引用写成转换后的 `"3500"` 或 `"534.07"` 时，错误里也没有把引用改回用户原话的补丁。作者批准落实这两条。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| A | 3.11 F-5(c)、8.4 来源核对 | 当引用带显式单位、且参数声明了单位（`x-aeoi-unit` 或 `_hz` / `_rad_s` 后缀）时，MUST 按 2π 做 Hz ↔ rad/s 换算，并可与 SI 词头叠加（`85 Hz` 满足 `wc_rad_s = 534.07`，`3.5kHz` 满足 21991 rad/s）。没有单位的引用 MUST NOT 换算。容差为相对 10^{-6}，或四舍五入到至多 8 位小数且相对误差不超过 10^{-4} | XG_02 把题目里的 85 Hz 写成 534.07 rad/s，引用仍是 “85 Hz”，被误拒 |
| B | 3.11 F-5(c)、5.1 `UNGROUNDED_INPUT`、8.4 | 引用不是用户原话的子串或数值不符时，若能在原话中唯一确定一段换算后与参数值相符的原文，MUST 给出把 `_user_quote` 改写成该片段的 `modify_input` 补丁（`replace_quote_with_source_span`）；否则在 `details.candidate_spans` 列出相容的带单位片段，并附 `ask_user` | AV_03 把引用写成 “3500” 而非原话里的 “3.5kHz” 后，模型没有可执行的改法 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-bridge` `answer.rs` / `tools.rs` | Hz↔rad/s 换算与十进制容差；失败时给出唯一来源片段补丁 |
| `conformance/aeoi_grounding.py`、`tests/test_grounding.py` | 同一规则的 Python 第二实现与 AV_03 / XG_02 测试 |
| `scripts/write_manifests.py` | 为 `ts`、`wc_rad_s`、`cutoff_hz`、`cutoff_rad_s`、`sample_rate_hz` 加上 `x-aeoi-unit` |

**开发中发现的问题**

- 相对容差只用 10^{-6} 会拒掉 `534.07`（相对误差约 1.4×10^{-6}）和整数 `21991`；必须同时允许按小数位数四舍五入。
- 只按个位四舍五入（`|x−y| ≤ 0.5`）会把 AV_03 题面 “between 0 and 3.5kHz” 里的 `0` 误判为归一化截止频率 0.1458 的来源；四舍五入分支须再加相对 10^{-4} 上限。
- 解析单位后缀时不得按字节切 UTF-8（中文提示里数字后面的 “用” 会踩到 `s[..4]`）。

**结果**

- 新增测试：`85 Hz` 满足 `wc_rad_s = 534.07`，无单位的 `85` 不满足；引用 `"3500"` / `"534.07"` 的错误带把引用改成 `"3.5kHz"` / `"85 Hz"` 的补丁；AV_03 题面里的 `0` 不得作为 0.1458 的来源片段。
- 测试：`cargo test --workspace --release` 全部通过；`validate_examples.py` 744 OK / 0 FAIL，1123 条 golden 请求；参考实现一致性 1458 / 0 / 217；Python 第二实现 620 / 0 / 860；变异全部抓住；Pages wasm 冒烟 51 个工具，149 个示例信封在 wasm 内复现或逐位相同（52 + 97）。
- 用 gemini-flash-lite-latest 只重跑 XG_02、AV_03（设置与 v0.3.6 / v0.4.27 / v0.4.29 相同）：两道仍未通过，分数为 XG_02 = 60（上次 0）、AV_03 = 80（上次 50）。引用 `"3500"` 的错误给出改成 `"3.5kHz"` 的补丁；题面里的 `0` 不再被误当成归一化截止频率的来源。记录见 `reports/design-live-v0427.md` 附录与 `reports/design-live-v0430-xg02-av03.json`。

## v0.4.29-draft（2026-11-28）

起因：用 gemini-flash-lite-latest 重跑 10 道 vendored EngDesign 题（见 `reports/design-live-v0427.md`）后，作者批准先落实建议 1、2、3、4、7（5、6、8 推迟）：矩阵 oneOf 误报缺少 `order`、F-5(c) 不接受 `3.5kHz`、bode 频率网格错误没有合法例子、pidtune 不可达目标没有计算得到的降 ωc 补丁、以及 butter 截止频率未写明是 −3 dB 点。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | 3.1 Matrix、3.11 F-3 / F-4 | oneOf 先按分支独有必填字段（`data` / `data_b64` / `uri` / `format`）判别，MUST NOT 把仅部分分支带有的 `order` 常量当成判别字段；`{dtype, shape, data}` 的失败 MUST NOT 报缺少 `order`。F-4 增加嵌套 `data` 展平（`flatten_matrix_data`）和频率网格扁平化（`flatten_frequency_grid`）的无损补丁 | XG_02 把 7×7 `A.data` 写成嵌套行列时，错误消息误导模型去补 `order` |
| 2 | 3.11 F-5(c)、8.4 来源核对 | 数值核对 MUST 接受至少 k/M/m/µ 等 SI 词头（后接 Hz、s、rad/s 等已识别单位；`3.5kHz` 满足 3500）；没有单位的词头不得换算。数组参数 MAY 按元素分别引用 | AV_03 提示写 `3.5kHz` / `48kHz`，核对只认字面 3500 而判 UNGROUNDED |
| 3 | 3.11 F-3 | 频率网格（`explicit` / `logspace`）的违规 `message` MUST 附带一个可粘贴的合法例子 | 模型把字段放进 `explicit` 子对象后，不知道正确写法 |
| 4 | 10.16 PT-3/4/5、`E.DOMAIN.TARGET_NOT_ACHIEVABLE` | 若存在更低的可达 ωc，MUST 给出计算得到（不得猜测）的 `modify_input` 补丁，把 `/wc_rad_s` 降到可达范围内（`requires_user_confirmation: true`），并附 `ask_user` | 只说“请降低 ωc”时模型只能猜 |
| 7 | 10.24 BW-1，butter 工具描述 | 写明 `cutoff_hz` / `cutoff_rad_s` / `cutoff_normalized` 都是 −3 dB 点（|H|² = 1/2，与 BW-5 `edge_gain` 一致）；通带边缘不得直接当作截止频率 | AV_03 一类题目把“衰减小于 3 dB 的通带边缘”误用作截止频率 |

推迟：建议 5（loopsens 的因子列表 / 延迟）、6（最终文字相对工具结果）、8（按领域过滤工具目录）。

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core` `schema.rs` / `operator.rs` | 按独有必填字段诊断 Matrix；嵌套 `data` 与频率网格给出无损 JSON Patch；频率错误附合法例子 |
| `aeoi-control` | XG_02 7 阶 ss 在 convert、ctrb_obsv、margin、loopsens、bode、poles_zeros、step 上的回归测试；pidtune 不可达目标给出网格上算出的更低 ωc |
| `aeoi-bridge` `answer.rs` / `tools.rs` | F-5(c) 接受 SI 词头与数组按元素引用（含 AV_03 / AV_02 用例） |
| `conformance/aeoi_grounding.py`、`tests/test_grounding.py`、`aeoi_common.py` | F-5(c) 与 F-3/F-4 的 Python 第二实现及测试 |
| `scripts/write_manifests.py`、`profiles/10.24-butter.md` | butter 截止频率写明是 −3 dB 点 |

**开发中发现的问题**

- 用 2×2 嵌套 `data` 测 Matrix 判别时，两列会被当成 Complex `[re, im]` 而通过；回归用例必须用不少于 3 列。
- F-5 词头必须大小写区分 M 与 m，并且必须后接已识别单位，否则 `3.5k` 会被误换成 3500。

**结果**

- 新增回归：XG_02 嵌套矩阵不得提及 `order`，展平补丁后各算子接受；bode 频率网格错误含合法例子；pidtune 不可达目标给出计算得到的更低 ωc；F-5 的 `3.5kHz` / `48kHz` 与 `"115Hz, 125Hz"` 通过核对。
- 测试：`cargo test --workspace --release` 全部通过；`validate_examples.py` 744 OK / 0 FAIL；参考实现一致性 1458 / 0 / 217；Python 第二实现 620 / 0 / 860；变异全部抓住；Pages wasm 冒烟 51 个工具，149 个示例信封在 wasm 内复现或逐位相同（52 + 97）。
- 用同一模型与设置只重跑 XG_02、AV_03：先前“缺 `order`”和“`3.5kHz` 不能换算成 3500”两类错误不再出现。详见 `reports/design-live-v0427.md` 文末与 `reports/design-live-v0429-xg02-av03.json`。

## v0.4.28-draft（2026-11-28）

起因：用真模型重跑 EngDesign 时，Gemini 对带齐 51 个算子的函数声明返回 HTTP 400：`ode.ivp.solve` 的必填字段 `initial` 是只有 `additionalProperties` 的自由映射，绑定层把它整项隐藏，却仍留在 `required` 里，provider 拒绝整份声明，10 道题全部无法开跑。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | 8.4 | 只有 `additionalProperties` 的自由映射改为收窄成无固定属性的 `object`，键名写在 description；并规定 `required` 的每个名字 MUST 出现在 `properties` 中 | 隐藏必填映射会使 Gemini 拒绝全部工具 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-bridge` `schema_conv.rs` | 自由映射不再隐藏；若仍有字段被隐藏，从 `required` 中去掉，以免 provider 拒收 |

**开发中发现的问题**

- 8 处自由映射被隐藏，其中只有 `ode.ivp.solve` 的 `initial` 是必填，所以错误在加上 ODE 算子之后才出现。先前 19 个算子的评测不受影响。

**结果**

- 新增测试：全部算子转换后 `required ⊆ properties`；`ode.ivp.solve` 的 `initial` 以 `object` 出现且仍为必填。

## v0.4.27-draft（2026-11-28）

起因：作者批准一次处理开放问题 24A、25A、26B、关闭 27、29B。不新增算子。升级 `bitwise` 声明之前，先在当前 main 上重跑 5 平台 + wasm 逐位流水线。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | 3.7 H-1、6 P-2、4.3 R-3、9.4 CF-2 | 计算 `input_hash` 前，按 input schema 补齐缺失的顶层 `default`（范围与 CF-2 相同；不覆盖已写出的值；嵌套默认值本批不做）。省略与写出顶层默认值是同一个问题，`input_hash` 与 `fingerprint.request` 相同。 | 开放问题 24A |
| 2 | 2.1 M-7 / M-7a、4.3 R-5、6 P-3 | 参考实现满足 M-7a 后，全部算子声明升为 `bitwise`（G-2 MINOR）。`aeoi_verify` 在 `bitwise`（或 `platform_bitwise` 且同 build、同平台）下，结果哈希不一致即为 `determinism_mismatch`，即使落在容差内。 | 开放问题 25A |
| 3 | 4.1 E-4、E-11、4.3 R-1、9.4 CF-8、`schemas/envelope.schema.json`、`schemas/manifest.schema.json` | `trust.checks` 允许 JSON `null`，仅当该名在 `receipt.na_allowed` 且 profile 写明何时不适用时表示“不适用”。缺失或 false 仍失败；不得用空真表示不适用。CF-8 机械拒绝未授权的 `null`。 | 开放问题 26B |
| 4 | 10.20 IP-6、10.22 EG-5、10.24 BW-5 | 不适用的后置条件改报 `null`，不再报空真。 | 随 26B |
| 5 | 10.21 PF-4 | 病态警告的修复建议放到已有的 `warning.remediation`（E-7），不再放 `details.suggested_remediation`。 | 开放问题 27（字段本来就有） |
| 6 | 10.31 IN-5、5 X-9、9.4 CF-9 | 放宽容差的补丁仅当按放宽后的容差探测仍 `refinement_consistent` 时才可给出；达到所请求容差但精化失败仍报 `NO_CONVERGENCE`，不得返回会掩盖发散的有限成功。套件在套用放宽补丁后检查 `refinement_consistent`。顺手去掉 X-9 标题里误留的 `****`。 | 开放问题 29B |
| 7 | 12.1 | 关闭 24、25、26、27、29，全文移入本文件附录 | — |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core` | 哈希前 `apply_top_level_defaults`；claim 承认 `na_allowed` 下的 `null`；`Warning.remediation`；verify 的 `determinism_mismatch` |
| `interp1` / `eig` / `butter` | 不适用的检查改报 `null` |
| `polyfit` | `ILL_CONDITIONED` 的补丁改挂在 `warnings[].remediation` |
| `integral` | 精化失败仍 `NO_CONVERGENCE`；放宽补丁先按 1e-6 探测；新增 1/x 在 [1, ∞) 上的测试 |
| `conformance/aeoi_hash.py`、Python 第二实现、运行器 | 同样的默认值补齐、CF-8 null 检查、CF-9 放宽补丁、CF-2 比较 `input_hash` / `fingerprint.request` |
| manifest | 51 个算子版本 MINOR +1，`determinism` 改为 `bitwise`；`interp1`/`eig`/`butter` 增加 `na_allowed`。golden 目录按 V-3a 不改 |
| 示例 | `scripts/regen_examples.py` 一次重生成（同时覆盖 24 与 25） |

**开发中发现的问题**

- 开放问题 27 的原文已过时：E-7 早就允许 `warning.remediation`，只是 `polyfit` 没用。关闭该问题只需把建议迁到这个字段。
- `parity_hp.rs` 按当前算子版本找 `golden/mpmath/<op>/<ver>/`，与 V-3a 冲突；改为钉在生成时的目录（lqr 0.3.0、lyap 0.4.0）。

**结果**

- 升级声明前的 5 平台流水线（当时 main v0.4.26-draft，[run 46195046155](https://github.com/yuanqingfei/aeoi/actions/runs/46195046155)）：1421 个 golden 用例在 linux-aarch64、linux-x86_64、macos-arm64、macos-x86_64、windows-x86_64 上 `output_hash` 全部相同，0 处不同。未打 tag，`release` 作业跳过。
- wasm 对位（同一份 main 的 pages 工作流，[run 45887937391](https://github.com/yuanqingfei/aeoi/actions/runs/45887937391)）：1570 / 1570 逐位相同。全部 51 个算子升 MINOR 并声明 `bitwise`。
- `cargo test --workspace --release` 通过；`scripts/validate_examples.py` 退出码 0（golden 请求 1123）；参考实现一致性 1458 通过 / 0 失败 / 217 跳过（共 1675，含 CF-2 默认值变体的指纹核对）；Python 第二实现 14 个算子 620 / 0 / 0；变异测试通过。
- 新增测试：`divergent_half_line_does_not_succeed_at_loose_tol`（29B，1/x 在 [1, ∞)）；`null_check_allowed_is_not_a_failure` 等（26B）。

## v0.4.26-draft（2026-11-26）

起因：第五批，`quadprog` 与 `fminbnd`。前者直接包装 fmincon 子问题已经在用的 QP 内核，后者在 bracket 内核里加 Brent 极小化。

作者的决定（2026-11-26）：

- `quadprog` 只接受正定的 H。
- `quadprog` 遇到不对称的 H 时按 (H + Hᵀ)/2 求解并发警告（目标不变）。
- `fminbnd` 的容差缺省同 MATLAB（1e-4，500 次求值）。
- `fminbnd` 结束后在端点与 101 个等距点上探测；发现更深的谷时警告。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | `profiles/10.45-quadprog.md`（新） | QP-1 – QP-6；严格凸 ⇒ `derived.optimum = global` | 与 fmincon 的“只是局部最优”区分开 |
| 2 | `profiles/10.46-fminbnd.md`（新） | FB-1 – FB-6；网格探测作为 `sampled` 后置条件，claim 最多 `spot_checked` | 结果只是局部极小，MATLAB 不提醒 |
| 3 | 5.1 | 新码 `W.ACCURACY.BETTER_POINT_FOUND` | — |
| 4 | 第 10 章索引 | 加 10.45、10.46 | — |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `kernels::bracket` | 新增 `fmin`（Brent 极小化，FMM fmin / MATLAB fminbnd） |
| `aeoi-numeric/src/minimize.rs`（新） | 两个算子；quadprog 用 linprog 的输入解析（`optim.rs` 的辅助函数改为 crate 内可见） |
| `scripts/golden/gen_golden_minimize.py`（新） | quadprog 真值：枚举起作用集、50 位 KKT（与有效集路径无关）；fminbnd 真值：全部局部极小点 |
| `conformance/rules_numeric.py` | `rule_quadprog`（对真值；运行器重算 KKT；fval 用有理数精确重算）、`rule_fminbnd`（返回点是真局部极小；不是全局时必须有警告） |
| 代理变异 | `quadprog_lambda_sign`、`quadprog_x_wrong`、`fminbnd_no_warning`（共 69 种） |

**开发中发现的问题**

- 极小在端点时（x·e⁻ˣ 在 [0, 1] 上），局部探测把探测点截到端点上，f(0) 更低，后置条件误判；改为跳过区间外的一侧（FB-5）。
- 生成脚本在 x = 1 处把 f′ 的数值舍入（−1e-50）当成“向内增大”，把一个极大点当成边界极小；端点判据加了余量。
- 收据测试要求 golden 的成功用例不得有失败的后置条件，除非用例写明 `expect_postcondition_failed`；而多谷用例上 `grid_probe` 是否失败取决于迭代路径，不能预测。新增 golden 字段 `postcondition_may_fail`（只供参考实现的收据测试读，列出允许失败的后置条件）。
- 运行器在浮点里重算 fval：x 量级 7e5、κ₂(H) = 1e6 时，重算本身差 6e-12，比算子还不准；改为有理数精确重算，并以各项绝对值之和归一。

**结果**

- 28 个新 golden 用例（16 个成功、12 个错误）全部通过；quadprog 最坏用掉容差 1.3e-3，fminbnd 0.22。
- 目标进度 54 / 102（53%），51 个算子。

## v0.4.25-draft（2026-11-26）

起因：第二实现第三轮。一个只读规范的子代理在 Python 第二实现里写了 `rank`、`pinv`、`qr`、`chol`、`det`，数值内核自写（Jacobi SVD、Householder QR、Cholesky、LU），结果路径上不调用 numpy.linalg / scipy.linalg。全部 14 个算子 620 / 0 / 0，变异测试通过。它报告了 14 处发现（PY-66 – PY-79），其中阻塞 2 处、矛盾 2 处，核实后都成立。

**规范改动**

| # | 位置 | 改动 | 发现 |
|---|---|---|---|
| 1 | 10.23 SV-2 | 新增旋转下限：‖g_p‖ 或 ‖g_q‖ ≤ max(m, n)·ε²·‖A‖_F 时不旋转 | PY-68（阻塞）：照字面写的 Jacobi 在秩亏矩阵上不收敛，参考实现靠下溢停下 |
| 2 | 10.37 RK-3 | 判定按算出的奇异值；多报秩不明确允许；列全不可依赖的字段 | PY-70（矛盾）、PY-71 |
| 3 | 10.43 QR-2、QR-3、QR-4 | 输出上限 MUST 为 2 000 000（Q + R）；full 模式补全列的构造；−0.0 的符号；分母为 0 | PY-73（阻塞）、PY-74、PY-67 |
| 4 | 10.36 DT-3、DT-5 | 超出范围按正规数范围、按算出的值判定；`sign` 为整数；主元为 0 时 trust 字段 | PY-78（矛盾）、PY-79 |
| 5 | 10.19 LS-5 | Hager–Higham 估计器写全 | PY-77 |
| 6 | 10.23 SV-4、SV-5 | eps 的方向与 eps(0)；分母为 0 时取绝对残差 | PY-69、PY-67 |
| 7 | 10.39 PI-1、PI-3、PI-4 | 输出字段；不可依赖的字段含 `/cond_r` | PY-72、PY-71 |
| 8 | 10.44 CH-2、CH-3 | 总是读上三角；补丁替换整个 `/A`；允许更精确的求和 | PY-75、PY-76 |
| 9 | 3.3 R-2a（新） | 校验顺序（SHOULD） | PY-66 |
| 10 | 12.1 | 开放问题 32 | — |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `kernels::svd::jacobi` | 显式旋转下限（上表第 1 条）。`lowrank_4x9_r1` 的 σ₂ 由 1.8e-172 变为 1.35e-31；其余 golden 与全部示例逐位不变 |
| `linalg.decomp.chol` | 不对称补丁替换整个 `/A` |
| manifest | rank、pinv 的 guards 补全；det 的 `sign`、lu 的 `perm_sign` 为 `type: integer` |
| parity.yaml | rank、basis、pinv 的警告规则改为“必须包含、多报允许”；rank 的 tol 逐位比较；det 的超出范围条件与 DT-3 一致 |
| `conformance/impls/python_scipy/` | 新增 5 个算子；`SPEC_FINDINGS.md` 第三轮与处理表 |

**开发中发现的问题**

修 PY-68 时先把旋转下限设为 max(m, n)·ε·‖A‖_F，结果冻结了 Hilbert 13 的 σ_min（cond 的病态警告消失），秩亏矩阵的噪声奇异值也落进了 RK-3 的区间——正好重现了 PY-70。改为 ε² 后，残余列两三次旋转就降到下限以下，真实的小奇异值照常旋转。

**结果**

- 第二实现：14 个算子 620 / 0 / 0（第三轮的 5 个共 92 个用例）。
- 参考实现：1419 / 0 / 217（不变），变异测试全部抓住。

## v0.4.24-draft（2026-11-26）

起因：第四批，三个分解：`lu`、`qr`、`chol`。三个内核早已被别的算子使用，这一批把它们直接交给调用方；逼出的是输出约定。

作者的决定（2026-11-26）：

- `lu` 返回 0 起始的 `perm`（A[perm, :] = L·U），不返回置换矩阵；只支持方阵。
- `qr` 缺省为经济型，`mode = "full"` 可选；R 的对角元归一化为非负。
- `chol` 缺省返回上三角，`triangle = "lower"` 可选；先检查对称；不正定时报新码并指出失败的列。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | `profiles/10.42-lu.md`（新） | LU-1 – LU-5；奇异时照常返回并发 `W.NUMERICAL.ZERO_PIVOT`；增长因子作结果字段 | 部分选主元在增长大时不是后向稳定的 |
| 2 | `profiles/10.43-qr.md`（新） | QR-1 – QR-5；经济型缺省；R_ii ≥ 0 使满秩时分解唯一 | Householder 的符号不唯一，不归一化就无法比较两个实现 |
| 3 | `profiles/10.44-chol.md`（新） | CH-1 – CH-5；只读上三角，但先检查对称 | MATLAB 悄悄忽略下三角，录错的元素不会被发现 |
| 4 | 5.1 | 新码 `E.DOMAIN.NOT_POSITIVE_DEFINITE`、`W.NUMERICAL.ZERO_PIVOT` | — |
| 5 | 第 10 章索引 | 加 10.42 – 10.44 | — |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `kernels::dense` | `qr_factor` 支持 m < n（k = min(m, n) 个反射；m ≥ n 逐位不变）；`cholesky_detail` 返回失败的列与主元（`cholesky` 改为调用它）；`Lu::perm` |
| `aeoi-numeric/src/decomp.rs`（新） | 三个算子；重构残差用补偿算术 |
| `scripts/golden/gen_golden_decomp.py`（新） | LU 真值按同一选主元规则逐步求出（近似并列的用例拒收）；QR 用 mpmath.qr（宽矩阵由前 m 列求 Q，再 R = QᵀA）并核对残差 < 1e-40；Cholesky 对上三角构成的矩阵求 |
| `conformance/rules_numeric.py` | `rule_lu`、`rule_qr`、`rule_chol`：对真值；结构（三角、单位对角、R_ii ≥ 0）；运行器用有理数精确重算重构残差 |
| 代理变异 | `lu_perm_swapped`、`qr_sign_not_normalised`、`chol_wrong_triangle`（共 66 种） |

**开发中发现的问题**

- Hilbert 矩阵的 LU 在部分选主元时有近似并列的候选主元（真值与浮点的选择可能不同），从 LU 的 golden 里去掉，换成 κ₁ = 2.1e10 的随机病态矩阵。
- QR 的输出上限最初是 10⁷ 个元素，而维数上限 2000 使完整 Q 最多 4×10⁶，这个错误码永远不会出现；改为 2×10⁶。

**结果**

- 39 个新 golden 用例（26 个成功、13 个错误）全部通过；最坏用掉容差：lu 4.9e-5、qr 2.8e-4、chol 1.1e-4。
- 目标进度 52 / 102（51%），49 个算子。

## v0.4.23-draft（2026-11-26）

起因：第三批，SVD 之上的五个函数：`rank`、`null`/`orth`、`pinv`、`norm`、`cond`。

作者的决定（2026-11-26）：

- 秩阈值缺省用 MATLAB 的 max(m, n)·eps(σ_max)，调用方可以给出 `tol`；有奇异值落在阈值附近时发 `W.NUMERICAL.RANK_AMBIGUOUS`。
- 秩不明确时，依赖秩的结果（rank、orth、null、pinv 的 X）标为不可依赖。
- `norm` 与 `cond` 分成两个算子。
- `null` 与 `orth` 合成一个算子 `linalg.subspace.basis`，一次给出两者。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | `profiles/10.37-rank.md`（新） | RK-1 – RK-5；秩不明确的区间 (tol/10, 100·tol]，后置条件 `rank_well_separated` | 数值秩取决于阈值；pinv 在阈值处不连续 |
| 2 | `profiles/10.38-basis.md`（新） | BS-1 – BS-5；基按投影矩阵比较；`orthonormal`、`null_residual` | 基不唯一 |
| 3 | `profiles/10.39-pinv.md`（新） | PI-1 – PI-5；Penrose 条件作后置条件，含被舍去部分 | — |
| 4 | `profiles/10.40-norm.md`（新） | NM-1 – NM-5；[1, n]、[n, 1] 按向量（同 MATLAB）；矩阵一般 p 报 RANGE | — |
| 5 | `profiles/10.41-cond.md`（新） | CN-1 – CN-6；p ≠ 2 用与 inv 同一的求逆 | σ_min 只有绝对精度，cond 的相对误差约 u·cond |
| 6 | `profiles/10.23-svd.md` SV-2 | σ_k ≤ max(m, n)·ε·σ_max 的奇异向量改由正交补全给出 | 见下面“开发中发现的问题”第 1 条 |
| 7 | 第 10 章索引 | 加 10.37 – 10.41 | — |

区间不对称（作者选的是“阈值附近 100 倍内”）的原因：精确秩亏矩阵算出的“零”奇异值约为缺省 tol 的 1/(2·max(m, n))，下沿取 tol/100 会把每个秩亏矩阵都报成秩不明确；golden 上的噪声全部低于 tol/10。

**已做的改动**

| 位置 | 改动 |
|---|---|
| `kernels::svd` | 新增 `rank_decision`（svd、rank、basis、pinv 共用）；数值零奇异值的处理（上表第 6 条） |
| `kernels::dense` | 新增 `inverse_refined`（inv 与 cond 共用；inv 的结果逐位不变） |
| `aeoi-numeric/src/subspace.rs`（新） | 五个算子 |
| `scripts/golden/gen_golden_subspace.py`（新） | 真值：mpmath 50 位 SVD（核对重构残差 < 1e-40）、求逆、p-范数；1、inf 范数与 Frobenius 平方另用有理数；警告只按真值预测，只收离每个阈值边沿至少 2 倍的用例 |
| `conformance/rules_numeric.py` | `rule_rank`、`rule_basis`、`rule_pinv`、`rule_norm`、`rule_cond`；运行器重算缺省 tol 与秩、基的正交性与 ‖A·N‖、Penrose 条件、rcond |
| 代理变异 | `rank_off_by_one`、`rank_overclaims`、`basis_null_scaled`、`pinv_scaled`、`norm_rel_1e12`、`cond_reciprocal`（共 63 种） |
| `examples/linalg.decomp.svd/response.full.json` | 第三个奇异值 1.5e-16 属于数值零，u₃ 改由补全给出（张成同一子空间） |

**开发中发现的问题**

1. **SVD 内核的缺陷。** 4×9 的秩 1 整数矩阵，Jacobi 留下 σ₂ = 1.8e-172 的“残余列”：它与其他列的内积下溢为 0，旋转判据被“满足”，归一化后与第一个奇异向量平行。`linalg.decomp.svd` 的后置条件 `orthonormal_v` 如实失败（所以从未被当作已验证），但结果是错的。新算子的 parity 测试首先撞上它。
2. pinv 的 Penrose 阈值最初没有算上被舍去的奇异值：调用方给出较大的 `tol` 时 ‖AXA − A‖ 本来就等于被舍去部分。
3. 生成脚本里 eps(0) 先下溢成 0，零矩阵的缺省 tol 与实现不一致；改用 `math.ldexp(1, −1074)`。

**结果**

- 82 个新 golden 用例（65 个成功、17 个错误），全部通过；最坏用掉容差：rank 2.3e-2、basis 2.3e-2、pinv 6e-3、norm 1.8e-2、cond 1e-3。
- 目标进度 49 / 102（48%），46 个算子。

## 仓库整理（2026-11-26，规范内容不变）

作者要求清理仓库。

| 改动 | 说明 |
|---|---|
| 删除 `spec-v0.1.md`、`spec-v0.2.md`、`spec-v0.3.md` | 已被 v0.4 取代；仍可在 tag [`v0.4.9`](https://github.com/yuanqingfei/aeoi/tree/v0.4.9) 中查看 |
| 删除 `legacy/` | v0.1 的构建脚本与源稿 |
| 删除 `reports/receipts-wasm-verify.json` | 只被 v0.3 规范引用，没有程序再生成它 |
| 根目录的 Python 脚本移到 `scripts/` | `write_manifests.py`、`regen_examples.py`、`validate_examples.py`、`build_spec.py`、`mcp_session_demo.py`；都从仓库根目录运行，例如 `python3 scripts/write_manifests.py` |
| golden 生成脚本移到 `scripts/golden/` | 22 个 `gen_golden_*.py`、`make_examples_b2.py`、`compute_examples.py` |
| `computed_values.json` 移到 `golden/` | v0.1 示例的 python-control 数值，`aeoi-control/tests/examples.rs` 使用 |

规范、AGENTS.md、skill、README、`docs/reference-impl.md`、各 `parity.yaml` 与测试注释里的路径已同步更新；本文件中更早的条目保留当时的文件名。全套验证结果不变（1278 / 0 / 217）。

## v0.4.22-draft（2026-11-26）

起因：按 12.3 的依赖层自底向上加算子，第二批是 `inv` + `det`。两者都建在 `kernels::dense` 的 LU 上，与 `linalg.system.solve` 同一内核（RI-1）。

作者的决定（2026-11-26）：

- `inv` 遇到病态矩阵（rcond < ε）仍返回结果并发警告；结果没有有效数字时把 X 标为不可依赖。
- `det` 同时返回 `det`、`log_abs_det` 与 `sign`，后两者不会溢出。
- `det` 带相对误差估计；估计 ≥ 1 时标为“与零不可区分”。
- 只支持实数矩阵，与 `linalg.system.solve` 0.4.0 一致。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | `profiles/10.35-inv.md`（新） | IV-1 – IV-6；后置条件 `backward_stable`（逐列）与 `forward_error_below_one`（κ₁·η < 1），后者不成立时 `/X` 不可依赖 | MATLAB 的 `inv(hilb(13))` 只打印一行警告，返回的矩阵一位有效数字也没有 |
| 2 | `profiles/10.36-det.md`（新） | DT-1 – DT-6；尾数/指数分开累乘；误差估计与 `zero_within_error`；后置条件 `significant` | MATLAB 的 `det(magic(4))` = −1.4495e-12，常被误读为可逆；150×150 的矩阵 det 就会溢出 |
| 3 | 5.1 | 新码 `W.NUMERICAL.DET_NOT_SIGNIFICANT`、`W.NUMERICAL.DET_OUT_OF_RANGE` | — |
| 4 | 第 10 章索引 | 加 10.35、10.36 | — |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `kernels::dense` | 新增 `lu_solve_refined`（LS-2 的精化循环从 `linsolve` 移入内核，`inv` 与 `linsolve` 共用；`linsolve` 的示例逐位不变）与 `Lu::perm_sign` |
| `aeoi-numeric/src/matrix.rs`（新） | `linalg.matrix.inv`、`linalg.matrix.det` |
| `gen_golden_matrix.py`（新） | 真值：mpmath 80 位；n ≤ 8 与全部奇异用例另用有理数精确计算并断言一致；警告与后置条件只按真值预测，只收明确落在一侧的用例 |
| golden | 放在 `golden/mpmath/linalg.matrix.{inv,det}/`（V-3：比较对象是 mpmath 真值；不再重复 PY-65 的问题） |
| `conformance/rules_numeric.py` | `rule_inv`（对真值、运行器用有理数重算逐列后向误差、重算 κ₁、核查 `forward_error_below_one` 是否虚报）、`rule_det`（ln|det|、det、符号对真值；奇异数据上 `zero_within_error = false` 是虚报） |
| 代理变异 | `inv_transposed`、`inv_overclaims`、`det_sign_flipped`、`det_never_zero`、`det_log_wrong`（共 57 种） |
| `roadmap/targets.py` | inv、det 完成：45 / 102 |

**结果**

- inv：23 个 golden（15 成功、8 错误），最坏用掉容差 2e-4；15 个成功用例中 13 个与真值逐位相同，10 个比 numpy 准（Hilbert 10：本算子 0，numpy 2.3e-6）。
- det：23 个 golden（18 成功、5 错误），ln|det| 最坏用掉容差 8e-3；非奇异用例的误差估计 15 / 15 不小于实际误差；三个奇异用例都标为与零不可区分。

## v0.4.21-draft（2026-11-26）

起因：第二实现第二轮。Python 实现只读规范，新增 `control.lti.bode`、`step`、`convert` 与 `fit.poly.roots`（共享层 `aeoi_lti.py`；数值内核自写，结果路径上没有 python-control、scipy.signal、numpy.roots、LAPACK 特征值）。它报告了 33 处发现（PY-33 – PY-65），其中阻塞 3 处：step 的指标定义只能去读 python-control 源码（PY-50）；convert 的 MIMO ss→tf 警告只出现在 parity.yaml 里（PY-57）；套件没有 convert 的数值规则，76 个成功用例全部记为跳过（PY-60）。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | `profiles/10.01-bode.md` | 不编号的“语义要点”改为 BD-1 – BD-8：频点生成与补丁、tf/zpk/ss 的求值与误差界、极点/零点判据、相对误差阈值、NaN 处的相位展开、后置条件 | PY-44 – PY-49 |
| 2 | `profiles/10.02-step.md` | 改为 ST-1 – ST-9：ZOH、网格与 dt 容差、计算量补丁、抽样舍入、稳定性与 y∞、全部阶跃指标的定义、info 字段、后置条件 | PY-50 – PY-56；此前定义的一半在 python-control 源码里 |
| 3 | `profiles/10.04-convert.md` | 改为 CV-1 – CV-8：improper 输入与目标无关、各路径与 `realization` 表（含 MIMO 块的顺序与位置、zpk→ss）、非最小实现警告的两种情形、G ≡ 0、前导零与归一化、测试点公式、一致性判定 | PY-37、PY-38、PY-42、PY-43、PY-57 – PY-60 |
| 4 | 3.1 表格、T-5 | `time_unit` 可省略；共轭配对判定写明（τ = 1e-12·max(1, \|c\|)，一一配对）；1×1 嵌套按 SISO；tf/zpk 与 ss 非有限值报不同的码是有意的 | PY-33 – PY-36 |
| 5 | 3.10 R-6、R-8、R-9 | R-6：MIMO 块顺序、zpk→ss、MIMO ss→tf 也是非最小；R-8：k = C·A^{r−1}·B，r 取自零点个数，不再判断 Markov 参数是否“非零”；R-9：只约束返回零点集合的算子，写明法秩检验与约化算法、容差 | PY-38、PY-41、PY-42 |
| 6 | 9.4 CF-7 | 逐元素的包含区域（如 roots 的半径）不与验收容差比大小，改由规则核查真值在区域内 | PY-64 |
| 7 | `profiles/10.34-roots.md` | RT-2 的内核名只约束参考实现；精确零根的 multiplicity 与簇的中心、半径写明；RT-4 引用 CF-7 的例外 | PY-61 – PY-64 |
| 8 | 12.1 | 开放问题 31：第二轮尚未处理的细节（零 DC 增益与稳定性的阈值、ss→tf 的 `normalize = false`、roots 的 golden 目录名） | — |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `conformance/rules_control.py` | `rule_convert`：运行器由请求独立重算被测结果相对输入系统的频率响应差（CV-7 的测试点），容差 max(1e-8, 10·d_ref)，d_ref 是 golden 期望系统的同一量；另查 `realization`、`ts`、ss 的状态数 |
| `examples/control.lti.convert/parity.yaml` | 加 `conformance_compare` |
| 代理变异 | `convert_gain_wrong`、`convert_realization_mislabeled`（共 52 种） |
| `write_manifests.py` | bode 的 `bound_kind` 由 `a_priori` 改为 `a_posteriori_heuristic`（ss 路径的估计是启发式，取最弱者）；示例响应随之更新（结果与指纹不变） |
| `conformance/impls/python_scipy/` | 新增 bode、step、convert、roots 与共享层 `aeoi_lti.py`、`aeoi_kernels.py`；`SPEC_FINDINGS.md` 第二轮与处理表 |

**开发中发现的问题**

- 参考实现的 convert 对 SISO 的 G ≡ 0 返回 k = 0，而 R-9 要求 `DEGENERATE_SYSTEM`：两者针对的对象不同（表示与零点集合），矛盾在措辞上，行为没有改。
- convert 的 profile 只在 MIMO tf→ss 处提到非最小实现警告，参考实现对 MIMO ss→tf 也发；规范落后于实现。

**结果**

- 参考实现：1227 通过 / 0 失败 / 217 跳过（共 1444 个用例；convert 的 76 个成功用例由跳过变为按数值判定）。
- 第二实现：9 个算子 528 通过 / 0 失败 / 0 跳过（第二轮报告时 454 / 0 / 74）。
- 有数值规则的算子：27 / 39。

## v0.4.20-draft（2026-11-26）

起因：按 12.3 的依赖层自底向上加算子，第一批是作者选定的 `polyval` + `roots`。两者都建在已有的 `aeoi-core::poly` 内核上（`roots` 用的求根代码与 `poles_zeros`、`filter` 相同），算子本身很薄；工作量在于把精度如实报告出来。

作者的决定（2026-11-26）：

- `roots` 的根按实部升序、实部相同按虚部降序，与 `poles_zeros` 相同。
- 根总是以 c128 返回。
- 每个根带误差半径；有重根或密集根时发簇警告，簇内的根标为不可单独依赖。
- `polyval` 用补偿 Horner，每个点带严格误差界。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | `profiles/10.33-polyval.md`（新） | PV-1 – PV-8 | 重根附近普通 Horner 一位也不剩（(x − 1)⁶ 在 1.001 处，numpy 给出 −2.2e-15，真值 1e-18） |
| 2 | `profiles/10.34-roots.md`（新） | RT-1 – RT-8 | MATLAB 的根顺序不可复现；重根精度只有 u^(1/m)，要告诉调用方哪些根不能单独相信 |
| 3 | 5.1 | 新码 `E.DOMAIN.ZERO_POLYNOMIAL`、`W.ACCURACY.CLUSTERED_ROOTS` | — |
| 4 | 第 10 章索引 | 加 10.33、10.34 | — |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `aeoi-core::poly` | `comp_horner`（补偿 Horner 与严格误差界）、`inclusion_radii`（Braess–Hadeler / Carstensen 包含半径，含重合近似值的处理）、`disc_components`、`gamma`；单元测试 |
| `aeoi-numeric/src/polynomial.rs`（新） | `fit.poly.polyval`、`fit.poly.roots` |
| `gen_golden_poly.py`（新） | 各 20 个 golden；polyval 的真值用有理数精确计算，roots 的真值用 mpmath 60 位；生成时独立核对包含定理 |
| `parity_poly.rs`、`examples_numeric.rs` | parity 与示例测试 |
| `conformance/rules_numeric.py` | `rule_polyval`（运行器用有理数重算真值，并核查误差界是否属实）、`rule_roots`（顺序、真根是否都在半径内、单根精度）；5 个代理改写 |
| `roadmap/targets.py` | polyval、roots 标为已完成：102 个里 43 个（42%） |

**开发中发现的问题**

| # | 问题 | 处理 |
|---|---|---|
| 1 | Newton 修正把二重根的两个近似值推到同一个 f64（都是 1.0），包含定理不能用，半径成了 ∞ | 先把重合的 k 个值放到半径 max(|c|, 1)·u^(1/k) 的小圆上，再用定理，半径加上放开的距离（RT-4） |
| 2 | 第一版 polyval 警告规则“误差界 ≥ |y|”在每个精确根上都会触发（y = 0，界 1e-29），没有信息量；第二版加了 u·p̃ 的下限，结果次数 < 4800 时永远不会触发 | 定为 y ≠ 0 且误差界 > 1e-8·|y|；算得恰为 0 的点不警告，界本身就是回答（PV-4）。golden 生成脚本按真值独立预测哪些用例该警告 |
| 3 | 单元测试在 x = 1 + 2⁻¹⁰ 上比较补偿与普通 Horner：二进位的点上普通 Horner 本身就是精确的 | 改用非二进位的点 |

**结果**

- polyval：177 个求值点都在套件容差内（最坏 2.7e-3），都在报告的误差界内；157 个点比 numpy 准，没有一个点不如 numpy。
- roots：75 个单根都在容差内（最坏 1.7e-2）；每个真根都在报告的半径内；7 个真重根都在报告的簇里。
- 一致性：有数值规则的算子 26 / 39；代理改写 50 种，全部被抓住。

## v0.4.19-draft（2026-11-25）

起因：作者同意用只读规范的第二实现检验规范。一个只能读核心协议、对应 profile、schemas 和 golden 请求的子 agent，用 Python 写了 `fft`、`linalg.system.solve`、`interp1`、`integral`。它不能读 Rust 代码、golden 生成脚本、一致性规则和参考实现说明，manifest 也要自己写。凡是规范没说清楚的地方，它都记成一条发现，而不是去反推参考实现。结果：四个算子都通过了一致性套件，同时找出 32 处规范问题（`conformance/impls/python_scipy/SPEC_FINDINGS.md`）。其中 3 处只读 profile 就会写错。

**规范改动**

| # | 位置 | 改动 | 发现 |
|---|---|---|---|
| 1 | 第 10 章、全部 profile | 开头写明算子版本与容差类（版本号进入 `fingerprint.request`） | PY-1、PY-2（阻塞） |
| 2 | 10.20 IP-1 | n < 2 报 `SHAPE`（参考实现与 golden 一直如此，profile 写成了 `GRID`） | PY-21（阻塞） |
| 3 | 10.31 IN-1 | 同一个无穷大报 `RANGE`；有限 a = b 结果为 0 | PY-26（阻塞） |
| 4 | 10.31 IN-2、IN-3、IN-5 | 二分哪个子区间、650 怎么数、变量替换的 t 范围、初始等分在 t 上、容差都为 0 的行为、溢出的报法 | PY-24、25、29 |
| 5 | 10.17 FT-4、FT-6 | 逆变换的频率轴；sc 的定义；抽查只取输出范围内的频点 | PY-16、17 |
| 6 | 10.19 LS-2、LS-6 | 精化的停止与计步写成算法；补偿算术是精度下限；`refinement` 的回显位置；`residual_norm` 编码；复数 b | PY-18、19、20 |
| 7 | 10.20 IP-2、IP-3、IP-5 | previous / next 的定义；引用改为 X-6；两种尺度的公式 | PY-22、23 |
| 8 | 3.15 EX-5 | 嵌套深度按语言结构定义 | PY-12 |
| 9 | 3.11 F-7 | `user` 只留测量值；问题给定的数是 `supplied`；有缺省的字段不能是 `user` | PY-28 |
| 10 | 2.1 M-6、7.3、8.1 | `binding` 的语言无关定义；没有凭证的实现报 C 或 U；`outputSchema` 允许 null | PY-4、3、7 |
| 11 | 4.1 E-11a（新） | profile 点名的后置条件是最小集合 | PY-32 |
| 12 | 9.4 CF-8、CF-11 | 运行器校验 manifest；同源的机械判定 | PY-31、30 |
| 13 | 12.1 | 新开放问题 28（7 处小的未规定细节）、29（放宽补丁掩盖发散）、30（估计常数写成先验界） | PY-5 等、27、15 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `conformance/impls/python_scipy/` | 第二实现从 1 个算子扩到 5 个：共享层 `aeoi_common.py`、表达式语言 `aeoi_expr.py`、每个算子一个模块；新算子的 manifest 是自己写的 |
| `conformance/tests/mutant_server.py` | 按新结构重写，8 种注入缺陷不变 |
| `conformance/aeoi_conformance.py` | CF-8 校验 manifest；CF-11 同源判定改为机械规则 |
| `rust/aeoi-numeric/src/expr.rs` | 嵌套深度按 EX-5 的新定义计（原先约 40 层括号就报 `too_deep`），加单元测试 |
| `write_manifests.py` | 13 处 `x-aeoi-provenance` 改为 `supplied` 或 `convention`；去掉从未发出的 `ENCODING`、`CANCELLED`，改为声明核心实际会发的 `DIGEST_MISMATCH`、`REF_UNSUPPORTED`、`REF_FORBIDDEN` |

**结果**

- 第二实现（Python）：5 个算子 233 通过 / 0 失败 / 0 跳过。fft、linsolve、interp1 第一次运行就全部通过。
- 同源判定改用机械规则以后，第二实现的 fft、linsolve、interp1、integral 都算独立通过，只有 lyap（scipy LAPACK，与 python-control 同族）仍算同源。
- 参考实现：示例输出逐位不变；一致性 1111 / 0 / 291；54 个变异检查全部通过。

## v0.4.18-draft（2026-11-25）

起因：规范源稿 3400 行，生成后 16000 行、819 KB（168 处把示例响应与 parity.yaml 整段内联），AI agent 和第二实现者都很难读完；版本历史、测量记录和参考实现细节混在规范性条款里。作者同意拆分，并同意把 Changelog 移成独立文件。没有条款被删除或改变含义。

**改动**

| # | 内容 | 去向 |
|---|---|---|
| 1 | 第 13 章 Changelog 与文件头的 22 段版本摘要 | `CHANGELOG.md`（摘要与各版本条目重复，只保留条目） |
| 2 | 第 10 章 32 节算子契约 | `profiles/10.NN-<op>.md`，条款编号不变；示例与 parity.yaml 改为链接；核心协议第 10 章是索引表 |
| 3 | 8.2 Rust trait、8.3 的实现状态表、8.4 中 `aeoi-web` 的说明与评测结果、8.5 浏览器版、第 11 章（含 RI-1 – RI-3）、2.1 M-7 里的两段实现记录 | `docs/reference-impl.md`，节号沿用 |
| 4 | 8.4 里约束所有 LLM 绑定的部分（函数声明的生成与有损映射、AL-1 – AL-3、F-5(c) 来源核对） | 留在核心协议 |
| 5 | 已解决的 6 个开放问题（15、19 – 23） | `CHANGELOG.md` 附录，编号保留 |
| 6 | 11.3 v0.3.2 的测试结果（已过时）、4.3 末尾的 v0.3.3 实测段 | 删除；当前结果见 `reports/` 与 `conformance/README.md` |
| 7 | 标题与条款里只记版本号的括注（“v0.2 新增”等，41 处） | 删除，历史见本文件 |
| 8 | 12.2 下一步重写；12.3 只留汇总表，完整清单链接到 `roadmap/layers.md` | — |
| 9 | 9.3 新算子接入清单加两步：写 `profiles/` 文件、记 CHANGELOG | — |
| 10 | `build_spec.py` 检查核心协议、profiles、docs、CHANGELOG 里的全部相对链接 | 断链时退出码 1 |

**结果**

- 核心协议 `spec-v0.4.md`：885 行、131 KB（原 16261 行、819 KB）。
- `profiles/`：32 个文件，合计 1298 行；`docs/reference-impl.md` 207 行；`CHANGELOG.md` 约 750 行。
- 35 个文档 0 个断链。

## v0.4.17-draft（2026-11-25）

起因：作者确认 12.3 的清单与“先抽出 10 个内核”的顺序，并决定 102 个函数全部完成后才发布 v0.5。12.3 里有 10 个内核还藏在单个算子里，下一层的算子（nyquist、kalman、cheby、integral2、ode23……）都要用到它们，所以先抽出来。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | 11.5 RI-1 | 列出 25 个内核；内核以闭包接收被积函数、右端与取消检查，不依赖表达式语言；能被复用的部分在第二个使用者出现前就放进内核 | 控制层（没有表达式）与数值层要共用同一个内核 |
| 2 | 12.2、12.3 | 10 个内核标为已有；发布计划改为“102 个完成后发布 v0.5” | 作者决定 |

**已做的改动**

| 内核 | 来自 | 内容 |
|---|---|---|
| `sum` | sysalg、fft | TwoSum、TwoProduct、Dot2、Neumaier |
| `bracket` | fzero | Brent zeroin |
| `newton` | fsolve | Powell dogleg 信赖域、后验 Newton 修正与 κ₁(J) |
| `quad` | integral | GK(7, 15)、全局自适应、变量替换、再二分检验 |
| `rk` | ode.ivp.solve | Dormand–Prince 5(4)、稠密输出、刚性检测 |
| `spline` | interp1 | pchip / not-a-knot 斜率、dgtsv、PPoly 系数 |
| `riccati` | lqr、dlqr | CARE 符号函数 + Newton–Kleinman + 精化增益；DARE 的 SDA + Newton–Hewer |
| `freqresp` | bode、margin | 求值点、Horner 误差界、zpk 乘积、预解式、相位卷绕/展开 |
| `timeresp` | step、lsim、c2d | 零阶/一阶保持离散化（增广 expm）、递推 |
| `iir` | butter（及 filter 内核） | 原型、频率变换、双线性变换、zpk→tf/sos、设计流程 |

**结果**

- 每抽一个内核都重新生成全部示例：`output_hash` 一个都没有变；全部 Rust 测试通过；一致性 1111 / 0 / 291；45 种代理改写都被抓住。

## v0.4.16-draft（2026-11-25）

起因：作者定下规则——算子之间有依赖时 MUST 用 AEOI 自己的实现，不得重写，也不得改调外部库；已有算子一次性检查并改正（11.5 RI-1 – RI-3）。本版没有新算子。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | 11.5 RI-3 | 迁移完成；写明仍在用的外部数值代码（nalgebra 只作容器与矩阵乘法，`libm`）和检查办法 | 让以后的审计可以机械地做 |
| 2 | 10.x FT-5、2.1 | 参考实现的 FFT 改为 `kernels::fft`；rustfft 补丁副本删除 | — |
| 3 | 12.2、12.3 | 12.3 改为逐函数清单（102 个 MATLAB 函数、33 个共享内核、依赖层），由 `roadmap/targets.py` 生成；下一步自底向上实现 | 作者建议：按依赖图从底层开始 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `kernels::dense` | 加 Cholesky 与 `chol_solve`、`Lu::entry` |
| `kernels::cdense`（新） | 复数 LU（按 cabs1 选主元）、复数 Jacobi 奇异值、复数 Householder QR 的完整 Q（zgeqr2/zlarfg 约定） |
| `kernels::svd` | 加 `svd_thin`；迭代内核改收一个检查闭包（不再依赖 ExecCtx），这样控制层也能调用 |
| `kernels::eig` | `complex_schur` 从 `general` 拆出，供 `sysalg` 的 Lyapunov 求解器复用 |
| `kernels::schur`（新） | 实 Schur：Householder 化为 Hessenberg 形，Francis 双位移 QR（第 10、20 次迭代用特例位移，预算 max(30n, 100)），之后按 LAPACK dlanv2 把实特征值的 2×2 块标准化为上三角 |
| `kernels::fft`（新） | 基 2、混合基按时间抽取、小素数直接 DFT、大素数 Bluestein；旋转因子用 `libm::cos/sin` 并按 (n, 方向) 缓存 |
| `kernels::nalg`（新） | nalgebra `DMatrix` 与内核之间的适配层（solve、inverse、Cholesky、奇异值、对称特征、QR、复数版本） |
| `aeoi-core` linalg、sysalg、lti | cond2、Padé、Lyapunov、补基、行压缩、PBH、Schur 全部改调内核 |
| `aeoi-control` | bode、c2d、connect、ctrb_obsv、dlqr、lqr、lyap、place、poles_zeros、step 全部改调内核 |
| `aeoi-numeric` | `fft` 改用 `kernels::fft`；`eig`、`svd` 改用新接口；去掉 rustfft 依赖 |

**开发中发现的问题**

| # | 问题 | 处理 |
|---|---|---|
| 1 | 自写 Schur 后 `eig` 的 parity `general_companion` 失败：实特征值的 2×2 块没有标准化，后续 rsf2csf 得到的向量与参考的取法不同 | 按 dlanv2 的实数情形旋转成上三角块 |
| 2 | Bluestein 的 Parseval 误差 3%：旋转因子缓存只按 n 作键，正变换与逆变换的旋转因子互相覆盖 | 缓存键改为 (n, 方向) |

**结果**

- 38 个示例的 `output_hash` 变了，数值差都在各自的容差类内（G-3）；parity 最坏值：`fft` 对 mpmath 5.3e-16，`eig` 值误差 / 容差 0.0013，`lqr` 的病态 R 极点相对差 6.4e-8（容差 2.0e-7）。
- 全部 Rust 测试通过；一致性 1111 / 0 / 291；45 种代理改写都被抓住。

## v0.4.15-draft（2026-11-25）

起因：四批中的最后一批，积分。作者定了两件事：
- integral 缺省 rel_tol = 1e-10，并回显容差、给出误差估计；
- 达不到容差时报错，附上当前估计值。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | 10.31 IN-1 – IN-6 | 新算子 `calculus.quadrature.integral` 0.4.0：自适应 GK(7, 15)，变量替换同 MATLAB；误差估计取 Kronrod 估计与“再二分一次的变化”中较大的那个 | 端点奇异时，单靠 Kronrod 估计会偏小 10 倍 |
| 2 | 10.32 TZ-1 – TZ-3 | 新算子 `calculus.quadrature.trapz` 0.4.0：补偿求和；x 或 dx 必须显式给出 | MATLAB 缺省步长 1，常被误用 |
| 3 | 3.15 EX-2（实现） | `t` 只在 ODE 里是保留名（规范原文就是这样写的，实现一直把它全局保留）；fzero、fsolve、integral、优化算子都可以用 t 作变量 | 积分、求根里用 t 作变量很常见；v0.4.13 记下的问题，这里修正 |

**开发中发现的问题**

| # | 问题 | 处理 |
|---|---|---|
| 1 | 无穷区间上，GK 节点在舍入后可能恰好落在 t = 1，映射到 x = ∞，得到 0·∞ = NaN | 该点的贡献记为 0（IN-3） |
| 2 | 1/x 在 [0, 1] 上会求值到 x = 0，得到 Inf，所以走的是 `NON_FINITE_EVALUATION`，不是不收敛 | 两种都是如实的报告；golden 的不收敛用例改用 1/x 在 [1, ∞) 上：处处有限，但积分发散 |

**结果**

- golden：`integral` 19 个（13 个成功 / 6 个错误），真值来自 mpmath，且与闭式交叉核对；`trapz` 12 个（7 / 5），全部与精确的有理数求和相同。
- 一致性：24 / 37 = 65% 的算子有数值规则，参考实现 1111 / 0 / 291；新增 3 种代理改写，都被抓住，其中包括“把误差估计少报 10⁶ 倍”。

## v0.4.14-draft（2026-11-25）

起因：四批中的第三批，优化。作者定了三件事：
- fmincon 一次支持边界、线性与非线性约束；
- 每个结果都声明只是局部最优，并以 KKT 残差作为后置条件；
- linprog 用单纯形法，给出顶点与乘子。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | 10.28 LP-1 – LP-4 | 新算子 `optim.linear.linprog` 0.4.0 与 LP 内核 | 变量缺省无界（同 MATLAB）并回显；scipy 缺省 x ≥ 0，同一请求可能得到相反的结论 |
| 2 | 10.29 FC-1 – FC-5 | 新算子 `optim.local.fmincon` 0.4.0：SQP + QP 内核 + 自动微分梯度；乘子按 MATLAB 的分组 | 只保证局部最优，写进 receipt 的前提 |
| 3 | 10.30 NM-1 – NM-4 | 新算子 `optim.local.fminsearch` 0.4.0：Nelder–Mead；用不依赖导数的探测检查做后置条件 | — |
| 4 | 11.5 | 新内核 `kernels::lp`、`kernels::qp`（QP 用 LP 求可行起点，用 LU、QR 内核） | RI-1；quadprog 以后只需加一层外壳 |
| 5 | 5.1 | 新码 `E.DOMAIN.INFEASIBLE`、`E.DOMAIN.UNBOUNDED` | — |

**开发中发现的问题**

| # | 问题 | 处理 |
|---|---|---|
| 1 | `fminsearch` 用例 `quadratic_3d` 的解析最优解手算错了（写成 (16/7, −11/7)，应为 (12/7, −10/7)），parity 测试抓到了 | 生成脚本里给每个手算的最优解加了独立的紧容差求解来交叉核对（AGENTS.md 第 6 条） |

**结果**

- golden：`linprog` 16 个（9 个成功 / 7 个错误），`fmincon` 13 个（7 / 6），`fminsearch` 10 个（5 / 5）。HS071 的 f* = 17.0140172891563。
- 一致性：22 / 35 = 63% 的算子有数值规则，参考实现 1066 / 0 / 291；新增 4 种代理改写，都被抓住，其中包括“乘子符号按 scipy 约定写反”。运行器从请求出发，自己重算 KKT 条件。

## v0.4.13-draft（2026-11-25）

起因：四批中的第二批，`fzero` + `fsolve`。作者为这一批定了三件事：
- fzero 优先用区间；也接受 x0，但回显搜到的区间并警告；
- fsolve 的雅可比用表达式自动微分；
- 不收敛时报错，并附上目前最好的点。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | 3.15 EX-8 | 表达式语言的前向自动微分；不可导点的约定 | 精确导数；以后 fmincon、ode15s 共用 |
| 2 | 10.26 FZ-1 – FZ-5 | 新算子 `nonlinear.root.fzero` 0.4.0：Brent 方法；用后置条件 `not_a_pole` 区分根与极点 | 变号点不一定是根 |
| 3 | 10.27 FS-1 – FS-7 | 新算子 `nonlinear.system.fsolve` 0.4.0：dogleg 信赖域 + 自动微分雅可比 + 共享 LU；用线性收敛判断重根 | 一维时 κ(J) 恒为 1，只能靠收敛速度 |
| 4 | 5.1 | 新码 `E.DOMAIN.NO_SIGN_CHANGE`、`E.NUMERICAL.LOCAL_MINIMUM`、`W.DOMAIN.BRACKET_SEARCHED` | — |

**开发中发现的问题**

| # | 问题 | 处理 |
|---|---|---|
| 1 | 3.15 把 `t` 保留给 ODE 的时间，所以 fzero 不能用 t 作变量名 | 维持保留（语言要简单），golden 改用 w；以后如果用户反映不便，再考虑按算子放开 |
| 3 | v0.4.12 的发布预演中，Windows 版在 8 个 `butter` golden 用例上的 `output_hash` 与其他平台不同：都是数字设计，都要用 tan 预畸变，而模拟设计都相同 | 滤波内核与表达式求值改为按名字直接调用编入的 `libm`（`aeoi_libm::libm::tan` 等）；复数平方根和整数次幂改为显式写出，不再依赖 `f64::tan`、num_complex 的极坐标开方和 `powi` 在各平台上解析到哪个符号（2.1 M-7a）。Linux、macOS 上的结果不变（原本就走同一个 libm）；Windows 上由发布流水线确认 |
| 2 | 从 (−1.2, 1) 出发解 Rosenbrock 梯度方程会失败，scipy 的 hybr 和 lm 也一样 | 作为错误用例收入 golden（`E.NUMERICAL.NO_CONVERGENCE`，附最好的点）；另从 (0.5, 0.2) 出发的用例能收敛 |

**结果**

- golden：`fzero` 24 个（15 个成功 / 9 个错误），`fsolve` 18 个（9 / 9），真值来自 mpmath。
- 一致性：19 / 32 = 59% 的算子有数值规则，参考实现 1012 / 0 / 291；新增 4 种代理改写，都被抓住。运行器用自己的求值器（Python）重算区间两端的 f 和 F(x)。

## v0.4.12-draft（2026-11-25）

起因：作者定下项目目标是约 100 个常用工程计算函数（12.3），并要求算子之间的复用必须调用同一内核（11.5 RI-1）。之后继续剩下的四批，这是第一批：`butter` + `filter`。作者为 `butter` 选了三件事：
- zpk 与 sos 为主，b/a 也给，但失真时警告；
- 截止频率必须显式二选一（Hz 加采样率，或 MATLAB 的 Wn），没有缺省；
- 支持模拟滤波器，并输出为 LTI 系统。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | 11.5 RI-1 – RI-3 | 共享内核 `aeoi-core::kernels`（dense、svd、eig、filter）；已知约 45 处违反列入迁移 | 同一计算两份实现会不一致 |
| 2 | 12.3 | 目标算子清单约 100 个，及完成顺序 | 作者决定 |
| 3 | 10.24 BW-1 – BW-6 | 新算子 `signal.design.butter` 0.4.0 | 频率单位必须显式；b/a 失真时警告，不判整个结果失败 |
| 4 | 10.25 FL-1 – FL-6 | 新算子 `signal.filter.filter` 0.4.0：b/a 或 sos，多通道，zi/zf，差分方程残差作为后置条件 | — |
| 5 | 开放问题 26 | 第三个实例（`butter` 的模拟滤波器没有 sos） | — |

**结果**

- golden：`butter` 33 个（20 个成功 / 13 个错误），真值来自 50 位精度的独立构造；`filter` 24 个（15 / 9），真值来自 50 位精度的差分方程。
- 高阶失真的两个例子里，我们和 scipy 的 b/a 响应偏差都是 1.0，我们的 sos 偏差 ≤ 1e-11。
- 一致性：17 / 30 = 57% 的算子有数值规则，参考实现 962 / 0 / 291；新增 4 种代理改写，都被抓住，其中包括“删掉 b/a 警告”：运行器自己重算偏差来判断该不该有警告。

## v0.4.11-draft（2026-11-25）

起因：按 MATLAB 使用频率继续加算子。作者选了 `polyfit` + `eig`/`svd`，并定了三件事：
- `polyfit` 病态时照原样拟合，警告并附中心化缩放的补丁，补丁须用户确认，不悄悄缩放；
- 直接给出每个系数的标准误差；
- `eig` 先做实对称与一般实矩阵，排序与规一化写死在规范里；`svd` 支持 thin 与 full。

线协议标识、核心 schema 和已有算子的版本都不变。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | 10.21 PF-1 – PF-7 | 新算子 `fit.poly.polyfit` 0.4.0：Householder QR 加修正半正规方程精化；输出标准误差、自由度、mu | 与 MATLAB `[p, S, mu]` 对应，但直接给出调用方真正要的标准误差 |
| 2 | 10.21 PF-3 | 秩判定、条件数、后向误差都在列缩放的 V·D⁻¹ 上计算 | 未缩放时，年份数据 3 次拟合就被误判为数值秩不足；缩放后只反映 x 的位置与跨度，与单位无关 |
| 3 | 10.21 PF-4、开放问题 27 | 病态警告的 `details.suggested_remediation` 带一个须用户确认的补丁 | 中心化缩放改变系数的含义，只能建议，不能代做；warning 目前没有 remediation 字段 |
| 4 | 10.22 EG-1 – EG-7 | 新算子 `linalg.decomp.eig` 0.4.0：对称 Jacobi / 一般 Schur + 三角回代；排序（对称升序；一般按 (Re, \|Im\|)，共轭对正虚部在前）与规一化（单位 2-范数，最大模分量为正实数）写死；报告每个特征值的条件数，> 1e8 时警告可能亏损 | 特征向量不唯一，不写死约定就无法比较、无法复现 |
| 5 | 10.22 EG-5、开放问题 26 | `orthonormal` 只适用于对称算法，一般算法按空真报告 | 开放问题 26 的第二个实例 |
| 6 | 10.23 SV-1 – SV-7 | 新算子 `linalg.decomp.svd` 0.4.0：单边 Jacobi；values / thin / full；u_k 的符号约定；数值秩用 MATLAB 的容差 | — |
| 8 | 11.5 RI-1 – RI-3、12.3 | 作者决定：目标是约 100 个常用工程计算函数（12.3）；算子之间复用 MUST 调用同一内核（`aeoi-core::kernels`），不得重写，也不得改调外部库；已知的约 45 处违反列入迁移计划 | 同一计算两份实现会不一致；nalgebra 的 SVD、对称特征分解刚被证明在分级矩阵上不准 |
| 7 | 9.4（`rules_numeric.py`） | 三个算子的一致性规则只比较不变量：特征值（最近匹配）、残差、正交性、规一化规则；运行器从请求重算残差 | 两个正确实现给出的 V 可以完全不同 |

**开发中发现的问题**

| # | 问题 | 处理 |
|---|---|---|
| 1 | nalgebra 的 SVD（双对角 QR）在行分级矩阵（行尺度 1e8 : 1 : 1e-8）上，重构残差为 8.7e-10，中间一行的信息丢了 | 后置条件 `reconstructs` 如实报了不成立；改用单边 Jacobi，残差降到 2.5e-16 |
| 2 | nalgebra 的 SymmetricEigen 在分级对称矩阵上的后向误差是 3e-13（≈ 1000u） | 后置条件 `residual_small` 如实报了不成立；改用循环 Jacobi |
| 3 | `polyfit` 的秩判定起初用未缩放的 R，年份数据 3 次就报 `E.NUMERICAL.SINGULAR` | 改为列缩放（PF-3） |
| 4 | `polyfit` 只做 QR 时，病态用例的误差比 numpy 大 10–20 倍 | 加了修正半正规方程精化，之后全部比 numpy 准 |

**结果**

- golden 用例数（成功 / 错误）：`polyfit` 24 个（14 / 10）；`eig` 28 个（22 / 6）；`svd` 20 个（15 / 5）。真值全部来自 mpmath。
- 最坏用例占容差的比例：`polyfit` 缩放后的前向误差 6.2e-4；`eig` 特征值 1.6e-3、特征向量 4.0e-6；`svd` 奇异值 2.3e-3、奇异向量 5.1e-6。
- 一致性套件：15 / 28 = 54% 的算子有数值规则；参考实现 900 / 0 / 291。新增 7 种代理改写，都被预期的检查抓住，其中包括两种约定类改写：共轭对顺序反了；u、v 同时变号，这个 SVD 本身等价，但违反了符号约定。

## v0.4.10-draft（2026-11-25）

起因：按 MATLAB 使用频率继续加算子，作者选了 `A\b` 与 `interp1`，并定了两件事：插值范围外缺省报错、外推要显式选择；线性方程组支持方阵与超定最小二乘，欠定报错。线协议标识（`aeoi/0.4`）、核心 schema 和已有算子的版本都不变。

**规范改动**

| # | 位置 | 改动 | 理由 |
|---|---|---|---|
| 1 | 10.19 LS-1 – LS-7 | 新算子 `linalg.system.solve` 0.4.0：方阵用 LU（部分选主元）加至多 3 步迭代精化，超定用 Householder QR；报告后向误差、κ₁ 估计和前向误差估计 | MATLAB 只在 rcond < ε 时打印警告；调用方需要从信封里看出解能信几位 |
| 2 | 10.19 LS-1 | 欠定报 `E.DOMAIN.UNDERDETERMINED`（新码），不返回 MATLAB 的“基本解” | 基本解不唯一，也不是最小范数解，悄悄返回会被当成“唯一答案” |
| 3 | 10.20 IP-1 – IP-7 | 新算子 `interp.grid.interp1` 0.4.0：linear、nearest、previous、next、pchip、spline，y 每行一个通道 | 与 `fft`、`lsim` 的通道约定一致 |
| 4 | 10.20 IP-3 | 范围外缺省 `E.DOMAIN.EXTRAPOLATION_REQUIRED`（新码），附 nan / clamp / extrapolate 三个须用户确认的补丁；实际外推时发 `W.ACCURACY.EXTRAPOLATED`（新码） | MATLAB 对不同方法的缺省行为不同（NaN 或外推），换方法会不声不响地改变结果的含义 |
| 5 | 10.20 IP-6、开放问题 26 | 只对部分方法有意义的后置条件按空真报告，`derived` 里注明是否适用 | E-11 把缺失的后置条件算作不成立；正式写法留作开放问题 |
| 6 | 5.1 | 登记上面三个新码 | — |

**实现与验证**

- golden：`linalg.system.solve` 30 个用例（10 个错误），真值来自 mpmath 60 位；`interp.grid.interp1` 56 个用例（12 个错误），参考值来自 numpy/scipy。
- 精化的效果：Hilbert 10 上 numpy 的相对误差为 7.2e-6，本算子为 0；Wilkinson 增长矩阵上 numpy 为 0.90，本算子为 1.3e-16。不做精化的 Wilkinson 用例如实报告 `backward_stable = false`（golden 标记 `expect_postcondition_failed`）。
- `interp1`：44 个成功用例中 29 个与 scipy 逐位相同，最大偏差 3.0e-16（相对）。
- 一致性套件：两个算子都有数值规则（12 / 25 = 48%），参考实现 813 / 0 / 291；新增 4 种代理改写，都被预期的检查抓住。

## v0.4.9-draft（2026-11-24）

起因：作者决定先做分发（12.2 第 6 项），并选定“全平台用同一个纯 Rust 数学库”。审计时发现，跨平台差异除了系统数学库，还有 `matrixmultiply` 按 CPU 选内核这第二个来源（2.1 早就记着，作者问起时我漏说了）。线协议标识、核心 schema、算子版本都不变。

**规范改动**

| # | 条款 | 改动 | 原因 |
|---|---|---|---|
| 1 | 2.1 | 记录参考实现消除了跨平台差异的两个来源：编入二进制的 Rust `libm`，以及固定使用通用内核的 `matrixmultiply`；`reproducibility.libm` 记为 `rust-libm 0.2.16` | 让同一请求在各平台上逐位相同；系统数学库还会随系统升级改变 |
| 2 | 2.1 M-7a（新） | 声明 `bitwise` 的前提：超越函数来自编入 build 的数学库，不在编译期用编译机的 C 库求值，任何运算路径都不按运行时 CPU 特性分派；证据是各平台 golden 哈希完全相同 | 把上面的做法变成对所有实现的要求；“编译期求值”是 CI 找出来的第三个来源 |
| 3 | 3.15 EX-4、10.18 OD-8 | “平台的 libm”改为“实现所用的数学库” | 与 M-7a 一致 |
| 4 | 12.2 第 6 项 | 分发：多平台发布、Claude Desktop 一键安装包、MCP 公开目录；不做独立 GUI 和聊天客户端 | 作者决定 |
| 5 | 12.1 第 25 项（新） | `platform_bitwise` 何时升为 `bitwise` | 全平台逐位相同已证实，但改声明要给所有算子升版本 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `rust/aeoi-libm`（新 crate） | 在二进制内定义 `sin`、`cos`、`tan`、反三角、双曲、`exp`/`exp2`/`expm1`、`log` 系列、`cbrt`、`atan2`、`pow`、`hypot`、`sincos`、`__sincos_stret`（Apple）、`_hypot`（MSVC），转给 `libm` 0.2.16。`tests/override.rs` 在每个平台上检查 `f64` 方法与 `libm` 逐位相同（6 万个自变量）。在本机，同一组函数下 glibc 2.39 与 `libm` 的不同率是 3%–26%，所以这个测试确实能区分两者 |
| `rust/vendor/matrixmultiply` | 0.3.11 的补丁副本，经 `[patch.crates-io]` 使用：`detect()` 固定选通用内核（`AEOI-PATCH.md`） |
| `rust/vendor/rustfft` | 6.4.1 的补丁副本：旋转因子用 `libm::cos/sin`，不受编译机 C 库影响（`AEOI-PATCH.md`）。Linux 上只有 1 个 golden 用例（n = 31）的哈希因此改变 |
| `aeoi-libm` | 另覆盖 `__exp10`、`exp10`（苹果平台上 `10f64.powf(x)` 被改写成它们；`pade` 在 macOS 上的 8 个差异由此而来） |
| `conformance/` | Windows 上统一用 UTF-8 读写文件与子进程管道；`suite_hash` 的路径统一用 `/`；`.gitattributes` 规定检出用 LF |
| `aeoi-call mathprobe` | 14 类数学函数调用的结果摘要；发布流水线每个平台都打印它和二进制从系统导入的数学符号（各平台摘要相同；Windows、macOS x86_64 只导入 `fma`，它是正确舍入的） |
| `aeoi-core::operator` | `libm()` 报告 `rust-libm 0.2.16`；`build` 字符串加上 `matrixmultiply-0.3.11-portable libm-0.2.16`；`blas` 写明是通用内核 |
| Linux 二进制 | 不再从 glibc 导入任何数学函数（`nm -D` 已核对） |
| `examples/*/response*.json` | 重新生成：9 / 43 个成功示例的 `output_hash` 变了（数值差在容差类内，最大为 `bode` 非对称 ss 示例的相对差 8.9e-12；fft 示例 3.7e-17·max|X|），其余逐位不变 |
| `aeoi-call hashes <golden-dir>`（新） | 输出每个 golden 请求的 `output_hash`（错误用例输出错误码），供发布流水线做跨平台比较 |
| `.github/workflows/release.yml`（新） | 5 个平台（Linux x86_64/aarch64 musl 静态、macOS arm64/x86_64、Windows x86_64）上分别跑测试、一致性套件和 `hashes`；`compare` 任务要求各平台的结果完全相同；生成 `aeoi.mcpb`（macOS 通用二进制 + Windows exe）；打 tag 时发布 Release（SHA256SUMS、构建来源证明），并用 GitHub OIDC 登记到 MCP 公开目录 |
| `tools/write_mcpb_manifest.py`、`tools/write_server_json.py`、`release/NOTES.md`（新） | MCPB manifest（工具清单从二进制的 `tools/list` 读取，已用 `mcpb validate` 和 `mcpb pack` 试过）；registry 的 server.json；发布说明 |
| `.github/workflows/pages.yml` | 修复冒烟测试：它把工具数写死为 19，所以从 v0.4.5（`b19feab`）起的 5 次推送 Pages 构建都失败了，一直没人发现。现在改为从 `examples/` 的目录数推出 |
| `README.md`、`THIRD_PARTY_NOTICES.md` | 安装说明；登记 `libm` 与 `matrixmultiply` 补丁副本 |

**结果**：`cargo test` 181 / 0；一致性 715 / 0 / 291（5 个平台都是）；变异 28 / 28；`validate_examples.py` 退出码 0。浏览器版与 Linux 原生版 925 / 925 逐位相同。第 3 次试运行时 Linux x86_64 与 aarch64 的 859 个 golden 哈希完全相同，macOS、Windows 只剩 FFT 不同，原因是上面的 (b)。第 4 次试运行（`8c0a13c`）：5 个平台的 859 个 golden 哈希完全相同，`compare` 通过，MCPB 打包通过。

## v0.4.8-draft（2026-11-24）

起因：按 MATLAB 使用频率排的第二个非控制算子 `ode45`。作者选定右端用“安全表达式语言”给出：规范定语法、优先级、函数表与求值顺序，不执行代码，以后的领域复用。线协议标识与核心 schema 不变；已有算子的结果不变。

**规范改动**

| # | 条款 | 改动 | 原因 |
|---|---|---|---|
| 1 | 3.15 EX-1 – EX-7（新节） | 表达式语言：EBNF、优先级（`^` 右结合且高于一元负号）、名字规则、函数表、逐节点 binary64 求值、规模上限、`E.VALIDATION.EXPRESSION`（`position`、`kind`） | 函数不能作为 JSON 数据传；执行代码既不安全也不可复现 |
| 2 | 10.18 OD-1 – OD-8 | 新算子 `ode.ivp.solve` 0.4.0（领域 `ode`）：Dormand–Prince 5(4)，步长决策与 scipy RK45 相同；状态与参数按名字给出 | 见上 |
| 3 | OD-4 | rtol < 100ε 报错，不像 scipy 那样悄悄抬高 | 达不到的精度要让调用方知道 |
| 4 | OD-5 | 用 tol/10 重解估计全局误差；`max_scaled` > 100 时 `tolerance_consistent` 不成立，`/y` 不可依赖 | rtol/atol 只控制局部误差；缺省容差下的 Van der Pol 误差 0.23 而求解器报告成功 |
| 5 | OD-6、OD-7、5.1 | 新码 `E.NUMERICAL.NON_FINITE_EVALUATION`、`E.NUMERICAL.STEP_SIZE_TOO_SMALL`、`W.NUMERICAL.STIFF_PROBLEM` | 爆破、步长失败与刚性需要不同的修复 |
| 6 | 9.4 CF-6 的应用 | ODE 的一致性对照精确解，界为 max(10·tol, 2·E_ref)；与参考求解器之差只记录 | 两个正确的 RK45 在折点处会因一次接受/拒绝决策不同而分岔：`functions` 用例两者差容差的 20.9 倍，相对精确解的误差却相同（1.60e-7、1.58e-7） |
| 7 | golden 约定 | 用例可写 `expect_postcondition_failed`：后置条件不成立就是正确答案（由生成脚本用 scipy 独立预测） | 原来的收据测试假定 golden 成功用例的后置条件全部成立；`pendulum`、`van_der_pol_mu1`、缺省容差的 Van der Pol 如实报告不成立 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `rust/aeoi-numeric/src/expr.rs`（新） | 3.15 的解析器与求值器（3 个单元测试） |
| `rust/aeoi-numeric/src/ode.rs`（新） | DOPRI5(4)、稠密输出、刚性检测、全局误差估计（5 个单元测试）；`tests/parity_ode.rs`（新）、`tests/examples_numeric.rs` 加 `ode_example` |
| `write_manifests.py` | `ode.ivp.solve` 的 manifest、schema、L-1 描述、receipt（`a_posteriori_heuristic`，后置条件 `all_finite`、`tolerance_consistent`） |
| `gen_golden_ode.py`（新）、`golden/python-control/ode.ivp.solve/0.4.0` | 34 个用例（17 成功、17 错误）；右端由独立的 Python 表达式实现求值；解析解另用 DOP853 交叉核对 |
| `conformance/rules_numeric.py`、`tests/proxy_mutant.py` | `rule_ode`；变异 `ode_y_wrong`、`ode_states_reordered`、`ode_overclaims` |
| `rust/aeoi-ops/tests/receipt.rs` | 认 `expect_postcondition_failed` |

开发中发现两处错误。第一处：`constant_rhs_precedence` 的精确解写错了（把 `- -2^2*3` 当成 −12，实际是 +12）。parity 测试没有报错，因为两个实现都按 3.15 正确求值，与 scipy 的误差相同，而界里含 2·E_ref。之后生成脚本对每个解析解都用 DOP853 交叉核对。第二处：第一版 parity 断言与 scipy 逐点相差 ≤ 10·tol，`functions` 用例因此失败（见规范改动第 6 条）。

**结果**：`cargo test` 180 / 0；parity 34 / 34（对精确解最坏用掉界的 0.50，估计误差 / 实际误差的中位数 0.92、最大 1.03）；参考实现一致性 715 通过 / 0 失败 / 291 跳过（`ode` 34 + 默认值 11 + 方法选择 1）；变异测试 28 / 28；`validate_examples.py` 退出码 0；有数值规则的算子 10 / 23 = 43%。

## v0.4.7-draft（2026-11-24）

起因：控制领域告一段落，作者决定按 MATLAB 的使用频率转向其他领域，先做 `fft` 与 `ode45`。这一版是 `fft`，以及为多领域做的结构调整。线协议标识与核心 schema 不变。

**规范改动**

| # | 条款 | 改动 | 原因 |
|---|---|---|---|
| 1 | 10.17 FT-1 – FT-6 | 新算子 `signal.spectral.fft` 0.4.0（领域 `signal`） | 见上 |
| 2 | FT-4 | 频率轴总是返回，顺序为 numpy `fftfreq`，不做 `fftshift` | 频点下标与频率的对应是最常见的用法错误 |
| 3 | FT-5 | 快速算法的运算路径不得依赖运行时 CPU 特性 | rustfft 缺省规划器按 AVX/SSE 分派，`platform_bitwise` 会因 CPU 不同而失效 |
| 4 | P-1 补充 | `operator.build` 与 `receipt.replay.build` 报告实现所在的 crate（`aeoi-control …`、`aeoi-numeric …`） | 原来写死为 `aeoi-control`，对其他领域的算子是错的；控制算子的输出不变 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `rust/aeoi-numeric`（新 crate） | `fft.rs`（4 个单元测试）、`tests/parity_fft.rs`、`tests/examples_numeric.rs`；依赖 rustfft 6.4（标量规划器） |
| `rust/aeoi-ops`（新 crate） | 跨领域注册表 `registry()` / `find()`；`aeoi-call` 与遍历全部 golden 的收据测试 `tests/receipt.rs` 从 `aeoi-control` 移来（它们需要看到所有领域） |
| `rust/aeoi-{mcp,bridge,web,wasm}` | 改用 `aeoi_ops::registry()`；控制 crate 的测试仍用 `aeoi_control::registry()` |
| `rust/aeoi-core/src/operator.rs` | `OperatorMeta.crate_name`、`build_string_for(crate)`；`operator_meta!` 宏传入 `env!("CARGO_PKG_NAME")` |
| `write_manifests.py` | `man(…, backend=)`；`fft` 的 manifest、schema、L-1 描述、receipt |
| `gen_golden_fft.py`（新）、`golden/{python-control,mpmath}/signal.spectral.fft/0.4.0` | 38 个 numpy 用例、6 个 mpmath 精确用例；同时生成示例请求与参考值 |
| `conformance/rules_numeric.py`（新）、`aeoi_conformance.py` | `fft` 的一致性规则（含运行器用请求的 x 与返回的 X 独立重算 Parseval，b64 输入也解码）；变异 `fft_bin_wrong`、`fft_shifted_frequencies`、`fft_scale_wrong` |
| `examples/control.design.pidtune/manifest.json` | 修正 v0.4.6 的一处 manifest 错误：`limits.td_scan_log10_range` 是数组，manifest schema 要求 `limits` 的值是数字，改为 `td_scan_log10_min`、`td_scan_log10_max`。`validate_examples.py` 在 `8a997b4` 上就报了这个错，当时检查时只看了它输出的最后一行（汇总），漏掉了前面的 FAIL 行；之后以退出码为准 |

写 `fft` 的 manifest 时两次用了 schema 枚举之外的值（`bound_kind = a_priori_normwise`、覆盖 `all`），一致性套件的信封校验（CF-8）和 `validate_examples.py` 都抓到了。

**结果**：`cargo test` 170 / 0；parity 44 / 44（与 numpy 8.4e-16，与 mpmath 精确值 2.9e-16）；参考实现一致性 669 通过 / 0 失败 / 290 跳过（`fft` 44 + 方法选择 1 + 默认值 14）；变异测试 24 / 24；`validate_examples.py` 退出码 0；有数值规则的算子 9 / 22 = 41%。

## v0.4.6-draft（2026-11-24）

起因：按用途广度补的第二个算子。工业回路绝大多数是 PID，“帮我把 PID 调好”是最常见的设计请求；此前 Agent 只能自己猜参数再交给 `pid`、`loopsens` 验证。A-4 要求的四项由作者选定：指标为穿越频率 + 相位裕度，ωc 必须由调用方给出，PID 用 Ti = 4·Td 固定多出的自由度并取最小 Td 根。线协议标识与核心 schema 不变。

**规范改动**

| # | 条款 | 改动 | 原因 |
|---|---|---|---|
| 1 | 10.16 PT-1 – PT-6、A-4 | 新算子 `control.design.pidtune` 0.4.0 | 见上 |
| 2 | PT-3 | ∠C* = 0°（纯 P）在舍入内 MUST 按 Ki = 0 处理 | 第一版在这个边界上报“不可达”，而错误消息又说所需相位 0° 在可达范围内 |
| 3 | PT-4 | Td 的求根法（扫描网格、二分终止条件、取最小根）是规范的一部分 | 方程可有多个根；规定取法后两个独立实现的增益相差 ≤ 7.3e-16 |
| 4 | PT-5 | 闭环不稳定报 `E.DOMAIN.TARGET_NOT_ACHIEVABLE`，额外穿越给 `W.DOMAIN.EXTRA_CROSSOVER`（两个新码） | 频率点条件只约束一个频率；golden 里两种情况都是从系统族中搜出来的真实例子 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `write_manifests.py` | `pidtune` 的 manifest、schema、L-1 描述、receipt（假设、后置条件、覆盖、guards） |
| `rust/aeoi-control/src/pidtune.rs`（新）、`lib.rs`、`loopsens.rs`（`sub` 改为 crate 内可见） | 实现与注册；4 个单元测试（PI 封闭解、需要超前时 PI 报错而 PID 成功、纯 P 边界、冲突与域错误） |
| `gen_golden_pidtune.py`（新）、`golden/python-control/control.design.pidtune/0.4.0` | 33 个用例，独立 numpy 实现 + python-control 核验；同时生成示例请求与参考值 |
| `rust/aeoi-control/tests/parity_pidtune.rs`（新）、`examples.rs` 的 `pidtune_example` | parity 与示例测试；示例测试同时核对 controller 与 `control.design.pid(gains)` 逐位相同（K-4） |
| `examples/control.design.pidtune/` | manifest、schema、三个示例请求与响应、`parity.yaml`（含 `conformance_compare`） |
| `conformance/rules_control.py`、`tests/proxy_mutant.py`、`test_runner_catches_mutants.py` | `pidtune` 的一致性规则（含运行器用返回的控制器重算 L(jωc)）；变异 `pidtune_kp_wrong`、`pidtune_controller_wrong` |

一致性套件在第一次运行时就查出一处 manifest 错误：`pidtune` 会发出 `E.DOMAIN.MIMO_NOT_SUPPORTED`，但没有声明（CF-8），已改正。

**结果**：`cargo test` 164 / 0；parity 33 / 33（增益 7.3e-16）；参考实现一致性 610 通过 / 0 失败 / 290 跳过（`pidtune` 33 + 方法选择 1 + 默认值 8 通过、6 跳过）；变异测试 21 / 21；有数值规则的算子 8 / 21 = 38%。

## v0.4.5-draft（2026-11-24）

起因：作者决定按用途广度补算子，第一个是 `lsim`（任意输入的响应）：`step`、`impulse` 只回答两种标准输入，实际工作里更常见的是斜坡、正弦、扰动和实测数据。线协议标识与核心 schema 不变。

**规范改动**

| # | 条款 | 改动 | 原因 |
|---|---|---|---|
| 1 | 10.15 LS-1 – LS-6 | 新算子 `control.lti.lsim` 0.4.0 | 见上 |
| 2 | LS-3 | 采样之间的输入解释有固定缺省（foh），实现不得按数据自动选择；离散系统写出即 F-8 冲突 | MATLAB 不给 method 时自动选择，同一个请求会因数据不同而换问题 |
| 3 | LS-4 | `x0` 只用于 ss；tf/zpk 报 `OPTION_CONFLICT` 并指向 `convert` | tf/zpk 没有状态坐标，`x0` 的含义取决于实现选哪个状态空间实现 |
| 4 | LS-5 | 后置条件 `half_step_consistent`（dt/2 重新离散化），覆盖记 `test_points` | 原先 `step` 只有 `all_finite`；这是对离散化矩阵的独立检查 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `write_manifests.py` | `lsim` 的 manifest、输入输出 schema、L-1 字段描述、receipt（假设、后置条件、覆盖、guards） |
| `rust/aeoi-control/src/lsim.rs`（新）、`lib.rs` | 实现与注册；6 个单元测试（斜坡 foh 精确到 1e-13、常值 zoh 等于阶跃、x0 规则、离散规则、转置的 u） |
| `rust/aeoi-{bridge,mcp,web}` | 三处写死的“19 个工具”改为跟注册表数量一致 |
| `gen_golden_lsim.py`（新）、`golden/python-control/control.lti.lsim/0.4.0` | 33 个用例；foh 用例与 python-control 交叉核对 ≤ 1e-11；同时生成示例请求与参考值 |
| `rust/aeoi-control/tests/parity_lsim.rs`（新）、`examples.rs` 的 `lsim_example` | parity 与示例测试 |
| `examples/control.lti.lsim/` | manifest、schema、三个示例请求与响应、`parity.yaml`（含 `conformance_compare`） |
| `conformance/rules_control.py`、`tests/proxy_mutant.py`、`test_runner_catches_mutants.py` | `lsim` 的一致性规则；变异 `lsim_y_wrong`、`lsim_interp_mislabeled` |

**结果**：`cargo test` 158 / 0；parity 33 / 33（y 9.2e-14）；参考实现一致性 568 通过 / 0 失败 / 284 跳过（`lsim` 33 + 方法选择 1 + 默认值 5 通过、2 跳过）；变异测试 19 / 19；有数值规则的算子 7 / 20 = 35%。

## v0.4.4-draft（2026-11-24）

起因：清理开放问题 20、21（一致性套件 v0.1 发现）。线协议标识与核心 schema 不变。

| # | 条款 | 改动 | 原因 |
|---|---|---|---|
| 1 | 10.10、12.1 第 20 项 | `lyap` 的 Q 可以不对称，MUST 按原样求解、MUST NOT 对称化 Q；Q 对称时 MAY 对称化 X，不发 warning；不声明 `W.VALIDATION.SYMMETRIZED` | input schema 说“对称”、算法说明说“非对称也可解”，manifest 声明了一个从不发出的码；第二实现照字面理解后在 4 个用例上失败 |
| 2 | 9.4 CF-2、12.1 第 21 项 | 默认值用例由运行器从 golden 派生，省略与写出默认值的结果必须逐位相同；F-8 不适用的字段跳过 | 19 个算子里有 15 个带默认值的字段，golden 几乎从不写出默认值，`lyap` 一个省略 `type` 的用例都没有 |
| 3 | 12.1 第 24 项 | 新开放问题：省略与写出默认值的请求指纹不同 | 写默认值用例时发现 |

**已做的改动**：`write_manifests.py`（`lyap` 的 Q 描述、前置条件，manifest 去掉 `W.VALIDATION.SYMMETRIZED`；重新生成 `examples/control.math.lyap/{manifest,input.schema}.json`）；`conformance/aeoi_conformance.py`（默认值变体，`--examples` 参数，报告里按 `defaults` 分组；运行器 0.3.0）；`conformance/tests/mutant_server.py` 与 `test_runner_catches_mutants.py`（变异 `wrong_default`）；`conformance/README.md`。`lyap` 算子版本不升：接受的输入、输出和发出的码都不变。

**结果**：参考实现 529 通过 / 0 失败 / 282 跳过（新增 73 个默认值用例通过、4 个跳过）；Python 第二实现 47 / 47；变异测试 17 / 17；`cargo test` 150 / 0。

## v0.4.3-draft（2026-11-24）

起因：清理 v0.4.2 写规则时发现的开放问题 22、23。线协议标识与 schema 不变。

| # | 条款 | 改动 | 原因 |
|---|---|---|---|
| 1 | 12.1 第 22 项、9.4 CF-6 | `bode` 相位按 10.x 的分支比较，不取模；只在参考值距分支边界 1e-6° 以内时取模 | 分支约定是规范性的；模 360 比较会放过相位整体差 360° 的实现 |
| 2 | 12.1 第 23 项、9.4 CF-6、CF-7 | 高精度参考与其他引擎用同一 κ 缩放容差；“1e-12 不放宽”是参考实现自己的目标；超差走 `known_deviations`，CF-7 加例子并写明只有数值偏差能登记 | 实测标准 SciPy 在病态用例上达不到 1e-12，这是后向稳定算法的正常表现 |

**已做的改动**：`conformance/rules_control.py`（`bode` 相位不取模；`lqr` 的 mpmath 分支改为 `cond_S` 缩放）；`conformance/tests/proxy_mutant.py` 与 `test_runner_catches_mutants.py` 新增变异 `bode_phase_360`（相位整体 +360°，必须失败）；`examples/{bode,lqr,lyap}/parity.yaml` 的 `conformance_compare`；`conformance/README.md`。

**结果**：参考实现仍为 456 通过 / 0 失败 / 278 跳过；Python 第二实现 44 / 44；变异测试 16 / 16。

## v0.4.2-draft（2026-11-24）

起因：作者定下目标，一致性数值规则覆盖的算子数不少于全部算子的 30%，以后再提高。v0.4.1 时只有 `lyap`（19 个中的 1 个）。这一版补 5 个，挑选标准是比较方式各不相同：复数集合（`poles_zeros`）、频率响应（`bode`）、时间响应与网格指标（`step`）、唯一解加独立残差复核（`lqr`）、实现不唯一的系统（`c2d`）。线协议标识与 schema 不变。

**规范改动**

| # | 条款 | 改动 | 原因 |
|---|---|---|---|
| 1 | 9.4 CF-2 | 列主序检查取全部数值检查里最大的“偏差 / 容差” | `poles_zeros`：eig(Aᵀ) = eig(A)，只看极点查不出错误 |
| 2 | 9.4 CF-6 | `parity.yaml` 的字段写法优先于默认的 `rel_fro`；运行器的公式写进 `conformance_compare`；容差类取自套件而不是被测实现的 manifest；κ 可由参考请求或参考值算，列出不得采信的自报量；状态空间实现比较哪些不变量，tf 系数先归一 | 写规则时这几处都要自己做决定，规范原来没写 |
| 3 | 9.4 CF-8 | 记录 `lqr` 的独立复核与残差归一方式 | 第一版按 R⁻¹ 计算残差，cond(R) = 1e12 时运行器自己误判 |
| 4 | 12.1 第 22、23 项；12.2 第 7 项 | 新开放问题：`bode` 相位分支不被检验；`lyap` 的 mpmath 容差与 `parity.yaml` 不一致 | 写规则时发现 |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `conformance/rules_control.py`（新） | 5 个算子的规则。`bode` 近极点用例的 κ(ω) = 1 + |s| / min |s − p|（p 为参考请求的极点），取代参考实现 parity 测试里用的自报误差估计；`lqr` 的 S 容差按参考解的 cond_S 缩放，mpmath 用例 1e-12 不放宽；`step` 的 dt 取参考网格；`c2d` 的 κ 由请求算（tustin：cond(I − αA)；zoh/foh：e^{‖A‖₁ts}），ss 结果比较单位圆上 7 个点的传递函数值、极点与 D |
| `conformance/aeoi_conformance.py` | 接入新规则；列主序检查改为最大比值；`lyap` 规则的容差类改为取自套件（值仍是 T2，结果不变）；运行器版本 0.2.0 |
| `conformance/tests/proxy_mutant.py`（新）、`test_runner_catches_mutants.py` | 包住参考实现的代理做 8 种改写：5 种错误答案必须失败、3 种等价答案（极点换序、相似变换、tf 分子分母同乘 3）必须通过 |
| `examples/{poles_zeros,bode,step,lqr,c2d}/parity.yaml` | 新增 `conformance_compare` |
| `conformance/README.md` | 状态、结果、限制与新发现的规范问题 |

**结果**：参考实现 456 通过 / 0 失败 / 278 跳过（v0.4.1 时 100 / 0 / 634）；有规则的 6 个算子全部通过，各检查的最大“偏差 / 容差”≤ 0.15。变异测试 15 / 15。

**仍未做**：新规则还没有被独立实现检验过；其余 13 个算子没有规则。

## v0.4.1-draft（2026-11-24）

起因：一致性套件 v0.1 发现输入、输出 schema 用 `aeoi://schemas/common/0.4/Matrix` 这种简写引用核心 schema（开放问题 19）。标准 JSON Schema 解析不了它，参考实现、`validate_examples.py` 和一致性运行器各自写了一段兼容代码才能用。作者决定先定这个问题，再扩充一致性规则。线协议标识保持 `aeoi/0.4`，核心 schema 的 `$id` 不变。

**规范改动**

| # | 条款 | 改动 | 原因 |
|---|---|---|---|
| 1 | 3.9 J-1 – J-3 | `$ref` MUST 是标准 2020-12 引用（`<$id>#/$defs/<Name>`），简写不合法；引用的 `$id` 版本与 manifest `spec` 一致；MCP 返回的 manifest 与工具 schema 内联 | 第三方实现和通用校验器不应需要专用解析器 |
| 2 | 12.1 第 19 项 | 标为已决定 | |

**已做的改动**

| 位置 | 改动 |
|---|---|
| `write_manifests.py` | 引用前缀改为 `aeoi://schemas/common/0.4#/$defs/`；`E.VALIDATION.METHOD_UNAVAILABLE` 改在写出前统一补到每个 manifest（v0.4 时 `bode`、`step`、`lqr` 三个 v0.2 算子是手改 manifest 文件加的，脚本重新生成会丢掉） |
| `examples/*/input.schema.json`、`output.schema.json` | 由 `write_manifests.py` 重新生成，只有引用写法改变（19 个算子，37 个文件） |
| `schemas/common.schema.json`、`envelope.schema.json` | `MethodPolicy` 的两处引用（文件内改为 `#/$defs/MethodPolicy`） |
| `aeoi-core/src/schema.rs` | 去掉 `resolve` 的简写分支；新单元测试 `shorthand_ref_rejected` |
| `validate_examples.py` | 去掉为简写注册的别名资源；新增检查：所有 schema 文件里的非本地 `$ref` 按原样解析 |
| `conformance/aeoi_conformance.py` | 去掉 `fix_refs`（自动改写）；manifest 内的 schema 有无法解析的 `$ref` 时，该算子的用例判失败并注明 J-1；运行器版本 0.1.1 |

指纹、`input_hash`、`output_hash` 都不含 schema 文本，示例响应不变。另：v0.4 一节所说“示例都没有 `libm`、逐位比较暂时跳过”已由 `3dada65` 解决（在 glibc 2.39 上重新生成，只改了元数据）。

## v0.4-draft（2026-11-23）

起因：准备写第二个实现（先 Python，再 C 的数值内核）时发现两处规范是空的：一个算子版本只能有一个方法 id，没有办法登记另一种算法，用户也没有办法要求“只用经过审计的库”；换一个实现是否等价于参考实现，没有判定规则，`parity.yaml` 只说明参考实现怎么测自己。这一版先改规范文本，随后补上 schema 与参考实现（见下“已做的改动”）；另加了一致性套件 v0.1（`conformance/`，只做了 `lyap` 的数值比较规则；在参考实现上的运行结果：734 个用例中 100 通过、0 失败，其余 634 个因没有比较规则而跳过）。线协议标识升为 `aeoi/0.4`（已决定，12.1 第 15 项）：`spec` 与核心 schema 的 `$id` 一起升，改动见下表第 7 行。

**规范改动**

| # | 条款 | 改动 | 原因 |
|---|---|---|---|
| 1 | 2.1 M-11、3.14 MS-1 – MS-4 | 方法登记：manifest `receipt` 描述 `default` 方法，其他方法登记在可选的 `receipt.alternatives[]`；非参考实现的方法 id 不得用 `aeoi:` 前缀；每个方法各自通过 parity；增删方法与改 `default` 的版本影响 | 换算法或换内核不应该只能靠发布新算子版本 |
| 2 | 3.14 MS-5 – MS-9、4.3 R-9 | `exec.method_policy`（`require`、`constraints`，都是硬约束；没有软偏好），放在 `exec` 里所以不进入 `input_hash`；硬约束无解报错而不是静默换方法；收据 `method_selection` 只在请求带策略时出现；重放以 `require: [used]` 进行，verify 新增 verdict `method_unavailable` | 用户要能约束计算方式，同时保持 R-3 “同一个问题 / 同一个答案”两层指纹的分工 |
| 3 | 3.14 MS-10、MS-11 | 生效策略 = 宿主策略 ∩ 请求策略，请求只能收紧；LLM 绑定默认隐藏 `exec`，允许的方法集合写进工具描述 | 约束要对模型有约束力 |
| 4 | 5.1 | 新错误码 `E.VALIDATION.METHOD_UNAVAILABLE`（类别仍是 5 个） | MS-6 |
| 5 | 9.4 CF-1 – CF-12 | 跨实现一致性：线级与内核级两种形态（避开 9.1 的 L1 – L3 命名）；套件沿用 golden 与 `parity.yaml`；精确字段与不要求相同的字段（`ok` 与 `ok_with_warnings`、结果指纹、方法 id 不要求相同）；范数比较；第二实现自报的 `error_estimate` 不得放宽验收；`rel_fro` 与 R-5 的 ‖·‖∞ 并存的说明；收据与 manifest 的机械核查；逐方法检验；声明区分“同源通过”与“独立通过” | 让“换实现”可以被检验，而不是只被声称 |
| 6 | 12、附录 A | 新开放问题 14 – 21（19 – 21 由一致性套件的第一次运行发现）；下一步 7；附录 A 加 `spec-v0.4.md` 与 `conformance/` | |
| 7 | 0、2.2、4.2、12.1 第 15 项 | 线协议标识升为 `aeoi/0.4`，核心 schema `$id` 升为 `/0.4`（与 v0.3 的做法相同） | 作者决定：新增字段后版本号与线标识保持同步 |

**已改（只涉及标识）**：`schemas/*`（`$id`、`$ref`、`spec` 的 const）、`examples/**`（manifest 的 `spec`、示例响应、输入输出 schema 里对核心 schema 的引用）、`write_manifests.py`、`validate_examples.py`、`rust/`（`aeoi_core::SPEC`、`schema.rs` 两处单元测试字面量、`aeoi-mcp` 的 e2e 断言与说明文字）、`conformance/`。没有改：`golden/`、`reports/`、`gen_golden_*.py`（它们只记录生成当时的版本）。`validate_examples.py`（459 个 golden 请求与全部示例校验通过）、一致性套件（44 个用例、7 个变异测试）通过；Rust 在 WSL（x86_64-linux）上，标识改动前后 `cargo test` 的结果相同，只有上面两个与平台有关的示例测试失败（见下）。

**已做的改动（参考实现与数据）**

| 位置 | 改动 |
|---|---|
| `schemas/common.schema.json` | `ExecOptions.method_policy`；新定义 `MethodPolicy`（`require`、`constraints.min_exactness`、`constraints.backend_library_in`，封闭对象，没有 `prefer`） |
| `schemas/manifest.schema.json` | `receipt.alternatives[]`（与 `receipt` 同形，另必填 `backend`、`algorithm`，可选 `determinism`、`tolerance_class`） |
| `schemas/envelope.schema.json` | `Receipt.method_selection`（`policy`、`used`） |
| `examples/*/manifest.json`、`write_manifests.py` | 19 个 manifest 的 `errors` 声明 `E.VALIDATION.METHOD_UNAVAILABLE`（CF-8：发出的码必须声明） |
| `aeoi-core` | 新模块 `method`：登记（`registered`）、解析（`resolve`，MS-6）、策略合并（`merge_policies`，MS-10）、重放策略（`replay_policy`，MS-9）；`operator.rs` 在语义校验前解析方法，收据按所用方法生成并在请求带策略时加 `method_selection`；`verify` 以 `require: [used]` 重放，缺方法时 verdict 为 `method_unavailable`；`ExecCtx.method` 把所选方法 id 交给算子 |
| `aeoi-mcp` | `aeoi_verify` 的 verdict 枚举加 `method_unavailable` |
| `aeoi-bridge` | `Bridge::with_method_policy`（宿主策略与请求策略合并后写入 `exec.method_policy`，请求只能收紧）；算子登记多于一个方法时，工具描述列出允许的方法（MS-11）；只登记一个方法的算子描述不变 |
| 测试 | `aeoi-core/src/method.rs` 单元测试（合成多方法 manifest：登记顺序与继承、`require` / `constraints`、无解报错与理由、策略合并）；`aeoi-control/tests/method_policy.rs`（对 `pade`：无策略时收据与 v0.3 相同、策略不改请求指纹与结果、无解策略报 `METHOD_UNAVAILABLE`、畸形策略报 `SCHEMA`、重放与 `method_unavailable`）；`aeoi-control` 与 `aeoi-mcp` 的示例测试只在示例所在平台（`reproducibility.platform` 与 `cpu_features` 相同）比较 `output_hash`，其余平台只跑数值检查（见下） |

**`platform_bitwise` 的示例测试与"平台"的定义**：在作者的 WSL（x86_64-linux，CPU 特性与生成示例的环境相同，glibc 2.31）上，`pade` 示例、`ctrb_obsv` 非对称示例与 MCP e2e 的 `output_hash` 与发布值不同；标识改动前后失败相同，所以与标识改动无关。逐字段比较：`pade` 只有 `approximation.certificate.value` 差 1 ulp（复数 `exp` 与模长，走 libm），`ctrb_obsv` 只有可观性矩阵的两个奇异值差 1–2 ulp（nalgebra 的 SVD 用到 libm）。先前按"CPU 特性不同"修过一次测试，判断错了：两边 CPU 特性相同。现在的改动：2.1 的"平台"加上 `libm`，`reproducibility` 与收据 `replay` 记录 `libm`（linux-gnu 上运行时读取 glibc 版本），`verify` 的同平台判定包含 `libm`；`build` 改为记录实际编译器版本（`aeoi-core/build.rs`），不再在缺环境变量时写死 `rustc-1.85`；示例测试只在 `platform`、`cpu_features`、`libm` 都相同时比较 `output_hash`，示例没有记录 `libm` 时只做数值检查。**目前所有示例都没有 `libm`，所以示例的逐位比较暂时全部跳过，需要在能编译的环境里重新生成示例后恢复**；同机重放（`deterministic_repeat_calls_bitwise_equal`）不受影响。哪个 libm 函数造成了这几位差异没有逐一确认。

**仍未做**：算子端没有任何一个真正登记第二个方法（`alternatives` 的路径只有合成 manifest 的单元测试）；`conformance/` 里只有 `lyap` 有数值比较规则。

## v0.3.6-draft（2026-11-23）

起因：EngDesign 7 题的真模型运行（`reports/design-live.md`，gemini-flash-lite-latest）。模型用对了算子，却在接口容易出错的地方出错：把控制器放进反馈通路、把闭环送进 `margin`；PID 的 `Ti: 0` 和混用字段连续报错；手抄、心算系统系数；读不到 plant×controller 的带宽；4 题回合用完没有提交；7 阶系统上一个失败的秩检查没有说明哪些字段不能用。线协议标识保持 `aeoi/0.3`；信封只增加可选字段（`receipt.evidence.coverage`、`unreliable`，claim 多一个取值 `spot_checked`）。

**规范改动**

| # | 条款 | 改动 | 原因 |
|---|---|---|---|
| 1 | 3.13 K-1–K-3 | 组合算子接受具名角色 `plant` / `controller` / `sensor`，拓扑固定为单回路负反馈，`controller` 永远在前向通路；结果标 `composition.loop_role`（`open_loop` / `closed_loop`）与 `topology`；与位置参数混用报 `OPTION_CONFLICT`；工具描述必须写明哪个是 L、哪个是 T | XG_13：`feedback(sys1=对象, sys2=控制器)` 把控制器放进了反馈通路；Ziheng_03 把 T 送进 `margin` |
| 2 | 3.13 K-4 | 新算子 `control.analysis.loopsens`：一次得到 L、T、S、闭环极点与稳定性、L 的裕度、带宽、T 的阶跃指标；必须等于串起原语的结果，子算子失败时该字段为 null 加 `W.DOMAIN.ANALYSIS_SKIPPED` | 一次调用就不会接错；也省回合 |
| 3 | 3.13 K-5 | 频率字段名带单位并两种都给：`gain_crossover_rad_s/_hz`、`bandwidth_rad_s/_hz`；带宽定义（drop_db、相对 DC 增益、闭环）必须回显；带宽算在 plant·controller 的闭环上 | XG_02：要求约 85 Hz 带宽，没有 plant×controller 的带宽读数，交了带宽 0 Hz 的增益还声称满足 |
| 4 | 3.13 K-6、F-6 | `LtiSystem` 永不抽样；系统提示词、工具描述必须要求原样传递上一步的系统 | XG_11 手拼分母丢了 169、Ziheng_03 心算展开错了对象，后面每一步都在算另一个系统 |
| 5 | 3.11 F-8 | 互斥选项由算子检查，统一 `E.VALIDATION.OPTION_CONFLICT`，`details.conflicting_fields`；补丁只删除请求里出现的字段；`Ti = 0` 给一句说明原因的话和 `omit_integral` 补丁；只属于某模式的字段在描述里标明 | XG_12 前 4 步耗在 PID 字段冲突与 “less than or equal to the minimum of 0”；XG_02 也因 `Ti=0` 报错一次；旧补丁还会删除不存在的 `/Td` |
| 6 | 4.1 E-11/E-12、R-4、R-7 | manifest `receipt.coverage`：`full` / `test_points` / `sampled`；有 `sampled` 的全通过结果 claim 为 `spot_checked`；绑定层的抽样视图不是证据；短收据带 `coverage` 与 `result_view` | 网格复查与抽样视图只能说明“没看到问题”，不能说“已验证” |
| 7 | 4.1 E-13 | manifest `receipt.guards`；检查失败时收据 `evidence.unreliable` 列出不可用的结果字段，警告与短收据同步，系统提示词禁止引用 | XG_02（7 阶）：`pbh_agrees_ctrb` 为 false，但没有说明 rank / minimal 不能用，模型看到的还是抽样后的矩阵 |
| 8 | 8.4 AL-1–AL-3 | 有上限的提交式循环必须告诉模型上限；剩 2 回合时提示，最后一回合只提供提交工具；绑定层不替模型提交，报告记录 `budget_notices` | 7 题里 4 题 10 回合内没有提交 |
| 9 | 7.1 V-3a | 只增加可选字段、旧请求结果逐位不变的 MINOR 升级可以沿用旧 golden 目录 | `series`/`feedback` 0.4.0 的位置参数结果与 0.3.0 相同 |
| 10 | §0 | 写明与 MATLAB 的关系：只沿用公开函数名与分类；所有参考数据来自开源实现，没有 MATLAB 生成的数据 | 避免读者以为有 MATLAB 对照数据 |
| 11 | 10.14、12 | 新示例；开放问题 6、7 更新，新增 13（`test_points` 的边界） | |

`pidtune` 仍不做（A-4）。

**参考实现改动**

| 模块 | 改动 |
|---|---|
| `aeoi-control` | `series`/`feedback`/`pid` 升到 0.4.0（G-2 MINOR）：具名角色与冲突检查；PID 冲突补丁只删出现的字段、`Ti = 0` 专门报错；新算子 `loopsens` 0.4.0（内部调用 series/feedback/margin/stepinfo；连续系统带宽用 ω² 偶多项式求根）。位置参数调用的结果与 `output_hash` 不变 |
| `aeoi-core` | `receipt::claim_of`；`coverage` → `spot_checked`；`guards` → `evidence.unreliable`；envelope / manifest schema 增加可选字段 |
| `write_manifests.py` | 新的角色描述、L/T 说明、K-6 句子、coverage 与 guards；清理来源说明的 MATLAB 措辞 |
| `aeoi-bridge` | `LtiSystem` 从不抽样；短收据加 `coverage`、`unreliable_fields`、`result_view`；系统提示词：具名角色、`loopsens`、带宽单位、原样传递、`spot_checked` |
| `aeoi-web design` | 评测提示词改用 `loopsens`；回合预算（AL-1–AL-3），报告新增 `budget_notices` |
| 测试与数据 | 新单元测试（K-1 角色、F-8 冲突、E-12/E-13、K-6 不抽样、AL 预算）；`gen_golden_loopsens.py` 12 例与 `tests/parity_loopsens.rs`；`loopsens` 示例；`validate_examples.py` 独立核对 E-12/E-13，并跳过本就应该 schema 报错的示例请求；工具数 18 → 19（网页、CI、MCP 测试） |

`control.analysis.margin`：网格复查每 256 点检查一次协作式截止时间；新增 `tests/margin_no_hang.rs`（看门狗线程，含一个旧构建上挂住过的离散输入和 8 个极端系统）。`loopsens`：闭环不稳定时带宽为 null（K-5）。

真模型重跑（`reports/design-live-v036.md`，同一模型与设置、同 7 题）：通过 0/7 → 0/7，提交 3/7 → 7/7，工具错误 4 → 0，7 题平均分（未提交记 0）26.9 → 56.9；16 次 `loopsens` 调用全部角色正确，4 道题在回合预算提示后提交。仍失败的原因是模型推理（心算展开对象、辨识公式、回路成形）。

## v0.3.5-draft（2026-11-23）

起因：设计试点（`reports/design-pilot.md`）里，模型把步数花在手乘多项式上。要把串联、反馈、PID、阶跃指标和 Padé 写成算子，规范有五处写不干净：返回的系统怎么接到下一次调用、收据能不能嵌套、阈值默认值算不算“编造用户输入”、网格上的时间指标该用哪一档容差、近似误差和舍入误差是不是同一件事。线协议标识保持 `aeoi/0.3`。已发布 12 个算子的 `result` 与 `output_hash` 不变；`receipt.evidence.approximation` 只在近似算子上出现。

| # | 改动 | 原因 |
|---|---|---|
| 1 | 新增 3.12（I-1–I-12、A-1–A-4）：`result.system` 可原样再输入；`composition` 带操作数哈希；收据不嵌套，`lineage` 只回显；采样周期必须相同；反馈方程与 `sign` 默认 −1；SISO 用多项式、含 ss 或 MIMO 用块公式且不对消；improper 操作数允许到给定相对阶，分析算子仍拒绝；代数环用尺度无关的 rcond | 否则“把控制器接到对象上”只能手算，或者靠一个规范里不存在的对象句柄 |
| 2 | F-7：`x-aeoi-provenance` 分为 `user`（引用核对）、`convention`（规范默认值，必须回显）、`supplied`（必填、无默认、不核对引用）。`_user_quote` 仍只覆盖 `user` | 阶跃阈值和 `sign = -1` 是定义，不是测量；Padé 的 θ 常常是算出来的，原话里没有这个数，硬要引用会把正确调用挡掉。阶次也没有安全默认，但不能因此去核对一句不存在的原话 |
| 3 | I-10–I-12：stepinfo 的时间量是网格定义，量化误差单独报告；不稳定与“窗口内没调节完”分开，后者不得写成 Inf | 把 ≤ dt 的定义差算进 T2，或者把没跑够的仿真说成永不调节，都会让下游误判 |
| 4 | A-1–A-3：近似算子必须给出 `approximation`（匹配阶、下一阶系数、写明网格的 certificate、没有证明时 bound 为 null）。收据只在有近似时多一个 `evidence.approximation`。Padé 用归一化后的 11.3.1 递推 | 未归一的乘积在 N ≳ 10 时会冲掉 f64 有效位；把逼近误差写进系数舍入界会让收据声称“算准了延迟” |
| 5 | A-4：不实现 pidtune。将来的整定算子必须声明对象类、指标和唯一性 | 没有这三条，整定只是某个实现的隐藏默认 |
| 6 | 新算子 `control.lti.series`、`control.lti.parallel`、`control.lti.feedback`（T1 / T1 / T2，B 级）、`control.design.pid`（T1，B）、`control.lti.stepinfo`（T2，时间量为网格定义，B）、`control.lti.pade`（T1 只约束系数，B）。无矩阵输入的 pid 与 pade 在 parity.yaml 声明 memory-order 不适用 | 见 `reports/design-pilot.md`：这四块挡住的设计题最多 |
| 7 | §0：memory-order 用例只要求输入里真有矩阵的算子 | 给 Padé 硬加一个矩阵参数并不能测出列优先错误 |
| 8 | 8.4 与 12.2：设计循环改用这些算子；`pidtune`、带宽、控制器离散化、MIMO 裕度留到下一步 | 试点的排序 |

## v0.3.4-draft（2026-11-23）

起因：问答评测只检查"会不会调用对的算子"。设计评测让模型迭代出一个控制器再提交，用独立评分器打分。线协议标识保持 `aeoi/0.3`，不新增算子，已发布示例的 `output_hash` 不变。

| # | 改动 | 原因 |
|---|---|---|
| 1 | 8.4 增加设计评测：`aeoi-web design`、`submit_design`、EngDesign（MIT，原文入库）与 ControlEval（无许可证，运行时下载，不入库） | 问答对了不等于能设计 |
| 2 | 循环有单次请求时限、单题时限、429/5xx 重试预算；每日配额立即停止；报告在每题开始和每个模型回合后落盘。离线路径 `mock:design` 与 `mock:script` | 一次 ControlEval 试跑在空报告上停了约一小时：单次 HTTP 超时 180 秒再重试 6 次，报告却要等整道题结束才写 |
| 3 | XG_02 按细则给部分分（带宽 40、增益裕度 30、相位裕度 30）；非有限裕度写成 `"Inf"` / `"NaN"` 而不是 JSON null | 试点里一个稳定但带宽不对的控制器被打成 0 分；无穷相位裕度在报告里变成 null，看起来像缺字段，比较时却已经算通过 |
| 4 | 11 章、12.2 与 `reports/design-pilot.md`：7 道 EngDesign 试点的失败分类，以及按影响排序的缺失能力（串联/反馈、pid、闭环 stepinfo、Padé、带宽、控制器 c2d、MIMO 裕度）。这些算子不在本版实现 | 0/7 通过。多数是模型没交或交错，不是评分器把对的判错；缺的是让模型少做多项式手算的算子 |

## v0.3.3-draft（2026-11-23）

起因：让每个成功结果自带"凭什么可信"的机器可读证据，并能被任何人离线重放复核（想法借鉴 bicmath（MIT）的可验证结果与 matlab-mcp-extensions 的"没有证据不声称成功"，未复制代码）；同时补齐许可证。线协议标识保持 `aeoi/0.3`：`receipt` 是新增的可选信封字段（旧消费者忽略即可），`W.EVIDENCE.POSTCONDITION_FAILED` 是新增 warning；12 个算子的计算与 `result` 不变（所有示例 `output_hash` 不变），manifest 只增加描述性的 `receipt` 块，因此算子版本不变（同 v0.3.1 增加 description 的先例）。

| # | 改动 | 原因 |
|---|---|---|
| 1 | 新增 4.3 结果收据（R-1 – R-8）、信封 `receipt`（`$defs/Receipt`）、manifest `receipt` 块；12 个算子都声明了方法 id、前提（含由谁保证）、精确性类与后置条件 | `trust` 只给数值诊断，没有说明前提由谁保证、结果属于哪个请求，也没法复核 |
| 2 | 两层指纹：request（跨平台、跨编码稳定）与 result（逐位相同才相同）；平台与 build 只写在 `replay` 中 | 原生与 wasm 只有约 3/4 的结果逐位相同；把平台放进指纹会使跨平台复核恒失败 |
| 3 | `verify` 重放比较（bitwise / 容差类 / 篡改 / 请求不符 / 错误码）；MCP `aeoi_verify`（C-6）、`aeoi-call verify`、wasm `verify`、网页"重放验证"按钮；CI 在 wasm 中重放全部原生示例信封 | 复核不依赖信任算子提供方 |
| 4 | E-11 没有证据不声称成功；E-7a 框架级码；系统提示词第 6 条与收据短形式（R-7） | 防止 Agent 把"算完了"说成"算对了"，以及把 `caller` 前提当作已检查 |
| 5 | 许可：代码 MIT OR Apache-2.0，规范与文档 CC-BY-4.0；`THIRD_PARTY_NOTICES.md` | 之前仓库没有许可文件 |

## v0.3.2-draft（2026-11-23）

起因：与 tpt-control 的交叉验证（`reports/parity-tpt-control.md`）发现 `lqr` 0.2.0 在 cond(R) = 1e12 时前向误差 3e-5，并把 7/10 个合法问题误报为 `E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG`；离散 `lyap` 在 ρ(A) → 1 时误差 6e-9。线协议标识保持 `aeoi/0.3`；input schema 不变，output 只增加 trust 字段。按 G-2 精度改进为 MINOR：`control.design.lqr` 0.2.0 → 0.3.0，`control.math.lyap` 0.3.0 → 0.4.0；其他算子（含 `dlqr`）不变。

| # | 改动 | 原因 |
|---|---|---|
| 1 | `lqr` 虚轴检验在辛对角平衡后的 H̃ 上做，只作怀疑；由 PBH 不可观检验确认，或在求解后由闭环稳定裕度判定（10.3、X-4a 补充） | ‖H‖₁ 被 ‖BR⁻¹Bᵀ‖ 主导，阈值随 R 的尺度变化；复现 A = diag(−0.1, −1)、B = diag(0.1, 1)、Q = I、R = diag(1, 1e-12) 被误报 |
| 2 | `lqr` 的修正改为 K 形式 Newton–Kleinman 缺陷校正：Cholesky 求 K 并迭代精化、Dot2 补偿残差、Bartels–Stewart 解 ΔX，n ≤ 200、至多 20 步，按 ‖ΔX‖/‖X‖ 停止；输出 K 由 S 加未施加的修正量求得 | 原实现的 S·G·S 残差在 cond(R) 大时到舍入底；Kronecker 形式 O(n⁶) 只能用于 n ≤ 32 |
| 3 | `lyap` 0.4.0：近奇异时（‖R‖/(sep·‖X‖) > 1e-12）用补偿残差做至多 4 步迭代精化，复用 Schur 分解；trust.convergence 与 `residual.abs_fro_compensated` | 离散 ρ → 1、连续近虚轴时 f64 残差的舍入被 1/sep 放大 |
| 4 | 新增 V-3a（golden 的版本归属）与高精度参考引擎 `golden/mpmath/`：`gen_golden_mpmath.py` 生成 28 例（lqr 0.3.0：16，lyap 0.4.0：12），`parity_hp.rs` 用 1e-12 容差检验；`lqr` 0.3.0 / `lyap` 0.4.0 的 python-control golden 沿用 0.2.0 / 0.3.0 目录，parity.yaml 写明 | 病态用例上 scipy 本身的误差（最大 3.7e-9）大于本实现，不能再作这类用例的参考 |
| 5 | 新示例 `lqr/request.ill_conditioned_R.json`（复现例）与 `lyap/request.discrete_near_unit.json`（解析解 X = I/(2⁻²⁰ − 2⁻⁴⁰)） | 回归 |
| 6 | wasm/原生 parity：lqr 由 35/74 逐位相同（最大差 4.7e-6，1 例 warning 不一致）变为 91/91 逐位相同；CI 的 `AEOI_PARITY_ALLOW_MISMATCH` 由 1 改为 0 | 结果收敛到真值的 f64 舍入后，平台间舍入路径的差异消失 |

实测（50 位真值，`tools/hp_compare.py`，误差 = max|Δ|/max|ref|）：

| 族 | 用例 | 0.2.0 / 0.3.0 | 0.3.0 / 0.4.0 | scipy |
|---|---|---|---|---|
| lqr cond(R) 1e10–1e12 | 8 | 2.3e-4，3 例误报错 | ≤ 2.9e-16 | 3.7e-9 |
| lqr cond(R) 1e6–1e9（同 python-control 病态 R 用例） | 5 | 2.5e-6 | 0 | 3.2e-13 |
| lqr cond(R) 大 + 交叉项 N | 2 | 8.6e-7 | 0 | 1.1e-11 |
| lqr 复现例 | 1 | `E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG` | 0 | — |
| lyap 离散 ρ = 1 − 1e-4 … 1 − 1e-8 | 8 | 8.2e-8 | 6.7e-15 | 6.2e-9 |
| lyap 连续近虚轴 | 3 | 1.8e-10 | 4.4e-15 | 7.5e-9 |
| lyap 离散非对称 Q | 1 | 1.0e-11 | 0 | 1.6e-12 |

python-control golden 上 `lqr` 的输出普遍有末位变化（修正后的 S、K 是真值的 f64 舍入），最大变化在病态用例上（向真值靠近）；已发布的 lqr success 示例 S、K 逐位不变；`lyap` 未触发精化的用例逐位不变。

## v0.3.1-draft（2026-11-22）

起因：新增 LLM 端到端测试台 `aeoi-web`（8.4），用 Gemini 函数调用实际驱动 12 个算子后，发现规范里有几处对 LLM 不够清楚。线协议标识保持 `aeoi/0.3`，所有改动向后兼容（只增加描述、改进错误详情）；已发布示例的成功响应与 `output_hash` 不变。

| # | 改动 | 原因 |
|---|---|---|
| 1 | 新增 3.11 F-1：input schema 每个顶层属性 MUST 有 description（含义、维数、单位、默认值、枚举逐值说明）；12 个算子的 input schema 已补齐（如 `lqr.A` "状态矩阵 A，[n,n]"、`c2d.ts` "用户未给出时必须询问"、`lyap.type` 写出方程） | v0.3 的 `A`、`B`、`Q`、`R`、`system`、`method`、`type` 等没有描述；模型只能从字段名猜维数与方程约定 |
| 2 | F-2：`x-aeoi-shape-constraints` 等扩展关键字 MUST 同时写进 description | Gemini 的函数参数只接受 OpenAPI 子集，扩展关键字被丢弃，维数约束对模型不可见 |
| 3 | F-3：`E.VALIDATION.SCHEMA` 的 violations MUST 是叶子级；`oneOf` 失败按判别字段（`kind`/`mode`）或最少违规分支递归诊断；`message` 带首条违规（参考实现 `aeoi_core::schema::diagnose`） | 模型把 tf 的 `ts` 漏掉、把矩阵写成嵌套数组时，原错误只有"is not valid under any of the schemas listed in the 'oneOf' keyword"并附上整段输入，模型无从修正 |
| 4 | F-4：嵌套数组矩阵 → row-major DenseMatrix 的无损补丁（`modify_input`，`requires_user_confirmation: false`）；一维数组不自动补丁 | 嵌套数组是 LLM 最常见的矩阵写法；补丁可直接应用、数值不变；向量方向有歧义，不能代填 |
| 5 | F-5：有物理含义且无法安全默认的输入（`ts`、频率单位）MUST 必填，缺失时只给 `ask_user` | 评测中的"缺采样周期"陷阱：算子或绑定层若代填默认值，会把猜测包装成结果 |
| 6 | F-6 与 8.4：LLM 绑定层可收窄输入面（DenseMatrix only、隐藏 exec 等），MUST 公开有损映射；回传模型的长数组可抽样并标注 `_downsampled`，用户可见信封不变 | 给出 Gemini OpenAPI 子集的完整映射表；控制 token（上千点的时间响应原样回传会占用数千 token） |
| 7 | Agent 循环：模型返回空回合（如 Gemini `finishReason = MALFORMED_FUNCTION_CALL`）时，最多 2 次追加用户提示要求按 schema 重写调用或向用户提问，计入报告 `nudges_after_empty_turn` | 评测中 `gemini-3.1-flash-lite` 在 ctrb 题上一次生成了不合法的函数调用，原循环直接以空答案结束 |
| 8 | `ctrb_obsv.system` 描述写明：只判断可控性时 C、D 不影响结果，可取 C = [[1,0,…]]、D = [[0]] | 用户只给 A、B 时，模型因 ss 要求 C、D 而放弃调用 |
| 9 | 3.11 条款由 M-1 – M-6 改名为 F-1 – F-6 | 与第 2 章 manifest 规则 M-1 – M-6 重号 |
| 10 | F-5 改写为规范性的四条（a–d）：input schema 用 `x-aeoi-provenance: "user"` 标出不能假设的输入（`c2d.ts`），description 写明"先询问"；绑定层与系统提示词 MUST NOT 代填；绑定层 SHOULD 要求 `_user_quote` 引用并核对；新错误码 `E.VALIDATION.UNGROUNDED_INPUT`（绑定层，remediation 只有 `ask_user`） | 评测中 `gemini-3.1-flash-lite` 遇到缺采样周期的题时自行假设 Ts = 0.1 s 并给出"结果"。另外发现 `c2d.ts` 原有的短描述"采样周期，unit s"挡住了 `write_manifests.py` 里带"必须询问"的描述（只在没有描述时才补），这一句此前从未到达模型 |
| 11 | `ctrb_obsv` 的 manifest 描述以用途开头（"判断是否可控、是否可观……只给 A、B 时也用本工具"），system 描述给出补零的 C、D 的 DenseMatrix 写法；系统提示词的工具选择表同步 | `ctrb-01` 只给了 A、B，模型构造 C、D 时生成了不合法的函数调用 |
| 12 | 评测（8.4）：回答评分识别 LaTeX、unicode、`±`、分数与 `√`，容差取相对 2% 与印出精度半个末位中的较大者，去掉一律 1e-3 的绝对容差（会把 0.004 判成 0.0048）；澄清题要求最终消息是一个问题；新增 `aeoi-web rescore` 用当前评分器重算旧报告（重新执行记录的工具请求，不调用模型） | 第一轮的 4 道失败中有 2 道是评分器误判 |
| 13 | OpenRouter 免费模型的真实评测与每日额度识别（`free-models-per-day` → 立即停止并写 `aborted`） | 第一轮只用 Mock 测过 OpenAI 兼容 provider |
| 14 | 8.2 管线第 1 步、8.3 绑定表、第 11 章（结构、运行、测试、限制）、12.2 下一步（评测、Tauri）更新 | 反映 `aeoi-web` 与上述改动 |
| 15 | 新增 8.5 浏览器绑定与 8.3 表中一行：算子与工具桥编译为 WebAssembly，GitHub Pages 发布，BYOK（key 只在浏览器 `localStorage`，直接发给 provider） | 让没有 Rust 工具链的人也能试用测试台 |
| 16 | 参考实现拆出 `aeoi-bridge`（schema 转换、工具桥、provider 线格式、评分；无 tokio/reqwest），`aeoi-web` 与 `aeoi-wasm` 共用 | 保证浏览器版与本地版的函数声明、F-5 核对、系统提示词是同一份代码 |
| 17 | 2.1 确定性说明："平台"含 wasm32；wasm 构建的 `platform` 记为 `wasm32-unknown`（`aeoi_core::operator::platform()`，目标三元组无 OS 时补 `unknown`）；`platform_bitwise` 不延伸到 wasm ↔ 原生 | 实测 651 例中 66% 逐位相同，其余末几位不同（Rust `libm` vs glibc、无 AVX/FMA 内核） |
| 18 | 8.5：基于阈值的 warning 可能跨平台翻转；解不唯一的算子（多输入 `place`）跨平台比较 MUST 用不变量 | parity 中 1 个病态 `lqr` 用例的 `W.NUMERICAL.ILL_CONDITIONED` 只在原生出现；多输入 `place` 的 K 相差 2.4e-2 但闭环极点相同 |
| 19 | `aeoi-core` 用 `web-time` 代替 `std::time::Instant` | `Instant::now()` 在 `wasm32-unknown-unknown` 上 panic |
| 20 | Plotly 改为仓库内置（basic 包，MIT），本地版与浏览器版都不走 CDN | BYOK 页面不应加载第三方脚本；离线可用 |

## v0.3-draft（2026-11-21）

新增 9 个控制算子（10.4–10.12），实现过程中暴露的规范缺口与对应修订：

| # | 改动 | 原因 |
|---|---|---|
| 1 | spec 标识升为 `aeoi/0.3`，schema `$id` 升为 `/0.3`；新算子版本 0.3.0，v0.2 三个算子保持 0.2.0（行为与输出逐位不变，示例 `output_hash` 未变） | 新增错误码、输出约定与比较规则属实质性改动；信封结构未变 |
| 2 | 新增 3.10 多输出结果约定（R-1 – R-4）：具名字段、复数集合按集合比较、`"Inf"`/`"NaN"` 与 `null` 的区分、"代表值"必须同时返回全部候选 | `poles_zeros`、`margin`、`ctrb_obsv` 都有多个输出；`margin` 的 GM/PM 选择规则会让 Agent 误解，必须给出全部交越点 |
| 3 | 返回系统的算子用 `result.system`（完整 LtiSystem，可直接串联）；新增 `realization` 枚举；ss→tf 约定写明（R-5 – R-7） | 状态空间实现不唯一，不写明则 Agent 无法判断两个 ss 是否等价；首项系数的浮点残留曾产生伪前导 0 |
| 4 | zpk 在 v0.3 只表示 SISO；ss→zpk 的增益取 Markov 参数（R-8） | MIMO 的零极点表示需要逐元素或 Smith–McMillan 形式，v0.3 不定义 |
| 5 | 零点定义为不变零点；非满法秩 MUST 报 `E.DOMAIN.DEGENERATE_SYSTEM`，不得返回空集（R-9） | 初版对 C = 0 的系统返回空零点集，被 parity 用例发现——"没有零点"与"零点无定义"对 Agent 是完全不同的结论 |
| 6 | 离散时间约定 D-1 – D-6：频段、DC 增益在 z = 1、脉冲幅值 `discrete_scaling`、D·δ 的处理、c2d 公式、离散 margin 的搜索区间与端点 | v0.2 只有 `step` 一个离散相关约定；脉冲幅值（1/ts 还是 1）与 Nyquist 端点在不同软件间不一致，必须显式 |
| 7 | 选项枚举 O-1 – O-3：改变数学定义的选项必须是带默认值的枚举并回显；矛盾组合报 `E.VALIDATION.OPTION_CONFLICT`；方程符号写明 | `c2d` 的 `prewarp_frequency` 只对 tustin 有意义，静默忽略会给出错误模型；Lyapunov 方程的符号约定在 scipy 与 python-control 之间不同 |
| 8 | 登记新错误码 `OPTION_CONFLICT`、`RANK_DEFICIENT`、`MIMO_NOT_SUPPORTED`、`DEGENERATE_SYSTEM`、`NOT_CONTINUOUS`、`NOT_CONTROLLABLE`、`POLE_MULTIPLICITY`、`LYAP_SINGULAR`、`SYMPLECTIC_UNIT_CIRCLE_EIG` 与 11 个 warning（5.1） | 新算子的失败模式；全部是 DOMAIN/VALIDATION，告诉 Agent 调数值参数无效（X-1） |
| 9 | V-6 增加根、系数、DC 增益、离散化的条件数缩放规则 | 多项式根与由特征值展开的系数天生病态，固定 rtol 会在合法用例上误报，或者被迫放宽到失去意义 |
| 10 | 新增 V-5a：非唯一设计结果（MIMO `place` 的 K）用参考请求重算 eig(A − BK) 比较 | 初版只比较算子自报的达成极点，column-major 错误请求同样"配置成功"，内存序回归断言失败——这正是第 0 章警告的静默错误 |
| 11 | 新增 V-9（参考值后处理须写明）与 V-10（参考是局部优化结果时的比较规则） | python-control 无 slycot 时把无穷远零点返回为 ~1e17 的有限数；其离散稳定裕度来自 L-BFGS-B，自身只有 ~1e-4 的频率精度 |
| 12 | T2/T3 容差类的适用算子表扩充（7.2） | 覆盖新算子 |

实现中发现并修正的问题：

| # | 改动 | 原因（发现过程） |
|---|---|---|
| 13 | `c2d` tustin：Dd = D + ½·C·Bd（初版多乘了 T） | parity：D ≠ 0 的 18 个 tustin 用例偏差 ~0.1–1 |
| 14 | 离散 `margin` 的稳定裕度候选加入 θ = 0、π 端点（D-6） | parity：6 个离散用例 python-control 的最小值在 Nyquist 端点 |
| 15 | 实 Schur 分解改为带迭代上限与确定性回退的 `schur_robust`，`eigenvalues()` 与 `lyap` 共用 | nalgebra 0.33 的 QR 迭代在偶多项式的伴随矩阵上死循环（`margin` 调用挂起）；v0.2 算子示例输出逐位不变 |
| 16 | `place` 在 m = n 时直接取酉矩阵 X | 初版的初始向量选择使 X 奇异，1 个 MIMO 用例报 `E.NUMERICAL.SINGULAR` |
| 17 | `lyap` 的 Schur 不收敛映射为 `E.NUMERICAL.NO_CONVERGENCE`（不再与奇异混为一谈） | 区分 DOMAIN 与 NUMERICAL（X-1） |
| 18 | `impulse` 与 `step` 共用实现（`control.lti.impulse` 为独立 manifest），warning 文案按算子区分 | 网格、规模限制、ZOH 递推完全相同；`step_info` 文案不适用于冲激响应 |
| 19 | 示例目录新增 `reference.python-control.json`（示例请求的 python-control/scipy 参考值）；`regen_examples.py` 覆盖全部算子与全部 `request*.json` | 让每个示例都能独立核对，且 MCP 端到端测试按已发布响应的 `output_hash` 比对 |

## v0.2-draft（2026-11-21）

规范性改动（PART A，按需求补充）：

| # | 改动 | 原因 |
|---|---|---|
| 1 | spec 标识升为 `aeoi/0.2`，schema `$id` 升为 `/0.2`，三个算子升为 0.2.0 | 以下多项为破坏性改动（G-4） |
| 2 | 新增第 0 章醒目的内存序规则与 3.4 节；MATLAB 生成 MUST `reshape(A.',1,[])`；parity 集 MUST 含 `memory_order_nonsymmetric` 用例并断言 column-major 请求被检出；修正 `matlab/gen_golden_bode.m`（加 `aeoi_dense` + 往返自检 + 非对称 ss 用例） | v0.1 只说了 row-major，没有警告 MATLAB 侧的静默转置；对称矩阵用例无法发现此错误 |
| 3 | 新增 `SparseMatrix`（CSR/CSC）与校验规则（3.5）；manifest 新增 `sparse_support`（M-9）；新错误码 `E.VALIDATION.SPARSE_STRUCTURE`、warning `W.PERFORMANCE.SPARSE_DENSIFIED` | 用户要求；工程矩阵常为稀疏 |
| 4 | 新增 `DenseMatrixB64`、`MatrixRef` 与规模阈值（3.6）、安全规则（3.8）；manifest 新增 `encodings`、`limits`（M-10）；新错误码 `DIGEST_MISMATCH`、`REF_UNSUPPORTED`、`REF_FORBIDDEN`、`E.RESOURCE.INPUT_TOO_LARGE`；`exec.output_encoding` | 用户要求；v0.1 开放问题 1 |

实现中发现并修正的问题（PART B）：

| # | 改动 | 原因（发现过程） |
|---|---|---|
| 5 | v0.2 的 `ref` 只支持 data root 下的 `file://`（L-3、L-4） | 实现时确认 MCP resources 是 server→client 方向，客户端无法借此上传大输入；网络 URI 有 SSRF 风险 |
| 6 | 哈希改为对数组内容摘要计算（3.7、P-2） | 否则同一矩阵用 json/b64/ref 传入会得到不同 `input_hash`，重放与缓存失效 |
| 7 | 三个算子 `determinism` 由 `bitwise` 改为 `platform_bitwise`；"平台"定义含 CPU 特性；`reproducibility` 新增 `cpu_features`；P-3 允许做不到锁定内核时降级声明 | nalgebra 的 matrixmultiply 在运行时按 CPU 特性分派内核，跨机器不能保证逐位相同 |
| 8 | 后端由 SLICOT FFI 改为纯 Rust；`lqr` 算法由有序 Schur 改为矩阵符号函数 + Newton–Kleinman（10.3），manifest 的 provenance/backend 相应更新 | nalgebra 没有有序实 Schur 分解；保持纯 Rust、无 Fortran 依赖 |
| 9 | 阶跃指标明确为网格定义、不插值（10.2）；v0.1 示例的 info 数值作废 | v0.1 示例的 info 来自 python-control 自动网格，与请求的 dt = 0.01 网格不符 |
| 10 | `step` 规模错误拆分为 `COMPUTE_LIMIT` 与 `OUTPUT_TOO_LARGE`（X-4b） | v0.1 示例对 dt = 1e-7 给出"抽样返回"的 remediation，但抽样不减少计算量，是无效修复 |
| 11 | `call_operator` remediation MUST 引用已注册算子（X-9）；删除 v0.1 示例中的 `ctrb_decomp` | v0.1 示例引用了不存在的算子，Agent 照做会失败 |
| 12 | `bode` 显式频点 MUST 严格递增；相位约定明确（`branch_center_deg` + numpy 一致的 unwrap）；`Hz` 输入、`rad/s` 输出 | unwrap 结果依赖频点顺序；v0.1 开放问题 4 |
| 13 | 多项式前导零由报错改为去除 + warning（T-6） | 前导零常由上游数值计算产生，报错对 Agent 不友好 |
| 14 | 离散系统 `step` 要求 dt = ts；网格点数公式 N = floor(t_final/dt + 1e-9) + 1 | 避免 t_final/dt 的浮点舍入导致多/少一个点；离散系统没有"任意 dt"的定义 |
| 15 | golden 目录包含引擎名 `golden/<engine>/<op>/<ver>/`（V-3） | 防止把 python-control 数据误当作 MATLAB ground truth |
| 16 | `validate()` 返回解析后的 Input（8.2） | 解析（b64 解码、稀疏稠密化）与校验交织，分开会重复解码 |
| 17 | 信封新增必填 `dry_run` 与 `estimate`（E-9）；`trust`/`reproducibility` 在错误信封中可为 null（E-3） | v0.1 提到 dry_run 但信封中无字段表达；错误时不存在有意义的 trust |
| 18 | `trust.credentials` 在 L3 以下可为 null；三个算子当前精度等级 B | 尚无 MATLAB golden，不能声称 A 级 |
| 19 | parity 容差的两种放宽规则（V-6）：cond(S) 缩放与"自报估计 × 10"，且须单独统计 | 近极点频点、病态 R 用例在固定容差下不可能通过，需要有据可查的放宽规则 |
| 20 | 新增 warning `W.DOMAIN.ZERO_DC_GAIN`（零 DC 增益通道 info 为 null）及其余 v0.2 码（5.1 表） | python-control 对零 DC 增益通道的 step_info 会除零并给出无意义数值 |
| 21 | `step` 输出 `t`/`y` 可为 null（`return_samples: "none"`），新增 `n_grid_points` | 支持只要指标的调用，配合 `OUTPUT_TOO_LARGE` 的 remediation |
| 22 | 数值判据 MUST 与尺度无关（X-4a）；`lqr` 虚轴判据由 `1e-8·‖H‖₁` 改为 `10³·u·‖H‖₁`；cond(R) 告警阈值由 1e10 降为 1e8 | parity 测试中 3 个 cond(R) = 10⁸–10⁹ 的合法用例被误报为 `HAMILTONIAN_IMAG_AXIS_EIG`；实测 cond(R) ≥ 10⁸ 时精度已明显下降 |
| 23 | `trust.checks` 只允许布尔值（E-4），数值诊断移至 `residual` | 实现初版把对称性偏差数值放进 `checks`，被信封 schema 拒绝（示例测试发现） |
| 24 | 算子 MUST 在 manifest 声明所有 warning（E-7），并由测试断言所有实际返回的 code 已声明 | 实现中发现 `step` 会返回 manifest 未声明的 `E.VALIDATION.RANGE` 与 `W.DOMAIN.ZERO_DC_GAIN` |
| 25 | `LtiSystem` 的 `ts` 与 `time_unit` 必填 | 避免连续/离散的静默假设（与 U-4 一致） |
| 26 | MCP 映射：tool result 的 `content` 同时给摘要与信封 JSON 文本（E-8）；`_meta` 增加 `aeoi/spec`、`aeoi/manifest`；协议版本协商（C-5）；JSON-RPC 错误码约定（C-1） | 实现 `aeoi-mcp` 时确定的细节 |
| 27 | 绑定层：`aeoi-mcp` 为手写最小 stdio 实现，不依赖 `rmcp`（8.3） | 依赖最少、兼容 Rust 1.85；`rmcp` 可在 HTTP 传输时再引入 |

## v0.1（2026-11-21）

初稿：manifest、类型、信封、错误、可复现性、验证凭证、MCP 映射、治理与三个示例算子。原文见 `spec-v0.1.md`。

## 附录：已解决的开放问题（原规范 12.1，编号保留）

15. ~~**（v0.4 新）线协议标识**~~ **已决定：升为 `aeoi/0.4`，核心 schema 的 `$id` 升为 `/0.4`。** 作者先决定保持 `aeoi/0.3`（理由是新增字段全部可选，与 v0.3.1、v0.3.5、v0.3.6 的做法一致），随后改为随版本升级。做法与 v0.3 相同（第 13 章 v0.3-draft 第 1 行）：`spec` 与 `$id` 一起升；`golden/` 不改（文件名是内容哈希，V-3；其中的 `spec` 记录生成时的版本，没有测试或脚本比较它）；`reports/` 是历史运行记录，不改。没有兼容层：v0.4 的实现只发 `aeoi/0.4`，是否同时接受 `aeoi/0.3` 的 manifest/信封留给消费者。`input_hash`、`fingerprint` 不含 `spec`，不受影响。
19. ~~**（v0.4 新，一致性套件发现）`$ref` 约定**~~ **已决定（v0.4.1）：改写所有 schema 为标准引用，见 3.9 J-1 – J-3。** 没有选“在 3.9 写明简写约定”：那会要求每个实现和每个通用校验器都先写专用解析器。原问题：manifest 的输入、输出 schema 用 `aeoi://schemas/common/0.4/Matrix` 引用通用类型，标准 JSON Schema 解析不了（应为 `aeoi://schemas/common/0.4#/$defs/Matrix`），3.9 也没有说明这种写法。要么改写所有 schema，要么在 3.9 写明约定。
20. ~~**（v0.4 新，一致性套件发现）`lyap` 的 Q 对称性**~~ **已决定（v0.4.4）：Q 可以不对称，按原样求解，不得对称化 Q；Q 对称时 MAY 对称化 X，不发 warning；`lyap` 不声明 `W.VALIDATION.SYMMETRIZED`（10.10）。** 参考实现的行为本来就是这样，改的是 input schema 的描述（原写“对称”）与 manifest 的声明（声明了从不发出的码）；接受的输入、输出和发出的码都不变，所以算子版本不升。原问题：：input schema 把 Q 描述为“对称”，10.10 的算法说明写“Q 非对称也可解”，二者要统一；`W.VALIDATION.SYMMETRIZED` 已在 manifest 声明，但规范没有规定触发条件（Q 非对称？结果被对称化？）。第二实现第一版因把非对称 Q 对称化，在 golden 的 4 个用例上失败。
21. ~~**（v0.4 新，一致性套件发现）默认值没有用例**~~ **已决定（v0.4.4）：运行器派生默认值用例（9.4 CF-2）。** 参考实现 77 个变体中 73 个通过、4 个按 F-8 跳过（PID 的模式专属字段）；`lyap` 有了 3 个省略 `type` 的用例；变异“缺省 `type` 当作 discrete”在这 3 个用例上全部失败。原问题：：`lyap` 的 `type` 默认 `continuous`，golden 里没有省略它的用例，F-7 的“默认值回显”也无人检验。套件需要“省略可选字段”的用例族。
22. ~~**（v0.4.2 新，一致性规则发现）`bode` 的相位分支不被检验**~~ **已决定（v0.4.3）：检验。** 10.x 的分支约定是规范性的，套件按它比较（不取模）；参考值距分支边界 1e-6° 以内时才取模，因为那里舍入就可能让正确的实现落到另一边（unwrap 时整条通道，否则单点）。参考实现不取模的最大误差为容差的 3e-12 倍，现有 golden 首点距边界最近 0.027°。原问题：：`parity.yaml` 按“模 360”比较相位，`branch_center_deg` 与 unwrap 规则规定的分支（v0.2，12.1 第 4 项）因此不进入一致性判定，相位整体差 360° 的实现能通过。要么在套件里加分支检查（同一 `branch_center_deg` 下逐点差 < 180°），要么写明分支只是参考实现约定。
23. ~~**（v0.4.2 新，一致性规则发现）`lyap` 的 mpmath 容差不一致**~~ **已决定（v0.4.3）：一致性对所有参考引擎用同一个 κ 缩放容差。** 高精度参考（mpmath）只是更准的参考值，不是更严的要求。`parity.yaml` 里的“1e-12 不放宽”是参考实现自己的精度目标，由它的 `cargo test` 检验：参考实现带精化，实测 `lyap` ≤ 7e-15；而没有精化的后向稳定算法达不到，SciPy 在 `lyap`（κ ≈ 1.6e8）上为 7.5e-9，在 `lqr`（cond(R) = 1e11）上为 3.7e-9。把它当门槛会让标准实现无法通过。`lqr` 的 mpmath 分支同样改为 `cond_S` 缩放（v0.4.2 时误设为 1e-12）。试过用 CARE 的一阶条件数（闭环 Lyapunov 算子）缩放，最病态的用例容差 ≥ 1，等于不检查，所以没有采用；剩下的个别超差（上面 SciPy 的 `lqr` 用例超出 6.5 倍）按 CF-7 登记 `known_deviations`。原问题：：`parity.yaml` 对 mpmath 用例写“rel_fro ≤ 1e-12，不放宽”，运行器的 `lyap` 规则对所有引擎都用 T2 × max(1, κ/100)。`lqr` 的新规则对 mpmath 用 1e-12。改 `lyap` 规则会影响 Python 第二实现在病态用例上的结果，需要先重跑。
24. ~~**（v0.4.4 新，写默认值用例时发现）默认值与请求指纹**~~ **已决定（v0.4.27）：计算 `input_hash` 前按 input schema 补齐缺失的顶层 `default`（H-1、P-2，范围与 CF-2 相同）；省略与写出顶层默认值是同一个问题，`fingerprint.request` 相同（R-3）。嵌套默认值本批不做。已发布的、省略了默认值的 `input_hash` 会变，随算子 MINOR 升级与示例重生成一起迁移。** 原问题：H-1 按请求原样计算 `input_hash`，不补默认值，所以“省略 `type`”与“写出 `type: continuous`”的请求指纹不同，而 4.3 R-3 说请求指纹表示“同一个问题”。要么在哈希前补齐 schema 默认值，要么在 R-3 写明指纹只认字面相同的请求。一致性套件当时只要求结果相同，不比较这两个指纹。
25. ~~**（v0.4.9 新，发布流水线证实全平台逐位相同后）`platform_bitwise` 升为 `bitwise`**~~ **已决定（v0.4.27）：在当前 main 上重跑 5 平台 + wasm 流水线，全部 golden `output_hash` 逐位相同后，51 个算子一起升 MINOR 并声明 `bitwise`（G-2）。`aeoi_verify` 在 `bitwise`（或 `platform_bitwise` 且同 build、同平台）下，哈希不一致即为 `determinism_mismatch`，即使落在容差内（R-5）。** 原问题：参考实现已在 5 个平台上对全部 golden 逐位相同（2.1、M-7a），但 manifest 仍声明较弱的 `platform_bitwise`。改声明是新的承诺，要一起升版本、重新生成 manifest 与示例；还要决定 `aeoi_verify` 在 `bitwise` 下遇到跨平台差异时的判定（当时跨平台只给 `tolerance_match`）。
26. ~~**（v0.4.10 新）只对部分方法有意义的后置条件**~~ **已决定（v0.4.27）：`trust.checks` 允许 JSON `null` 表示“不适用”，但仅当该名列入 `receipt.na_allowed` 且 profile 写明何时不适用（E-4、E-11、CF-8）。缺失或 false 仍失败；不得用空真表示不适用。** 用于 `interp1` 的 `spline_c2`/`local_bounds`（IP-6）、`eig` 的 `orthonormal`（EG-5）、`butter` 的 `sos_consistent`（BW-5）。原问题：E-11 把缺失的后置条件算作不成立，所以只能按空真报告。可选做法是按 method 条件列出，或允许 `null`。两种都改核心 schema（MINOR）。
27. ~~**（v0.4.11 新）警告附修复建议**~~ **已决定（v0.4.27）：使用 E-7 已有的 `warning.remediation`。`polyfit` 的病态警告把补丁从 `details.suggested_remediation` 迁到该字段（PF-4）。不新增字段。** 原问题：当时以为 5.1 的 warning 没有 `remediation` 字段，把与错误 remediation 同形的对象放在 `details`。可选做法是给 warning 增加可选的 `remediation` 数组，或维持放在 `details` 的约定。核实后字段本来就有。
29. ~~**（v0.4.19 新，PY-27）放宽容差的补丁可能掩盖发散**~~ **已决定（v0.4.27）：放宽补丁 MUST 只在套用后 `refinement_consistent` 仍成立时给出，否则 MUST NOT 给出（IN-5、X-9、CF-9）。达到所请求容差但精化失败，仍报 `NO_CONVERGENCE`，不得返回 `unverified` 的有限成功。** 原问题：IN-5 的“放宽到 1e-6”补丁套到发散积分（1/x 在 [1, ∞)）上，结果“收敛”为 36.62，只靠 `refinement_consistent` 不成立把 claim 降为 `unverified`。CF-9 只要求套用补丁后通过校验，套件会接受。
35. ~~**（v0.4.36 新）DC 增益非有限值的另一种表示**~~ **已决定（v0.4.37）：按 3.3 R-2 / R-3、3.10 R-3 与 D-2，非有限值写成字符串 `"Inf"`、`"-Inf"`、`"NaN"`，不加 `{value: null, nonfinite: "+inf"}` 标注，R-2 不改。** 第八批设计时（问题 Q5）曾同意加这种表示，实现时发现它与 R-2 的 MUST 冲突；`control.lti.dcgain`（10.55 DG-2）按 R-2 实现，与 poles_zeros 的 `dcgain`、bode 的 `"-Inf"` dB 一致。
