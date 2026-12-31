# P10.1 · AEOI 可信计算架构审计

**结论：建议先打通精度目标与组合调用之间的规则，再扩大数学证明覆盖面。** 本次在 Rust 参考实现中实测，逆矩阵已明确超出调用方目标，收据和整条计算链仍显示 `verified`。现行规则允许这两个结论同时出现，调用方不能只看其中一个。

审计基线为 `81d91b8`，线协议 `aeoi/0.4`。本文为设计评审，未修改规范、契约、schema、生成器、算子或运行器。P9.3 暂停。未调用模型。

[附录 A · 105 项逐算子表](p101-operators.md) ｜ [附录 B · 修订建议与验收用例](p101-proposals.md) ｜ [机器可读清单](p101-inventory.json) ｜ [运行记录](p101-probes.json)

## 1. 审计范围与证据强度

- **文档与静态核对**。对照中英文核心源稿的第 10 章索引、100 份 profile、105 份 manifest、输入输出 schema、参考版本登记及 76 个 Rust 注册入口文件。105 个 ID 均能唯一定位到契约与入口，版本及容差类一致。共用文件会出现多行。逐项表最后一列是审计意见。仅核对了 guard 指针首段是否出现在输出定义中，嵌套路径、条件分支和作用域完整性需要专门验证。
- **运行核对**。构建本地 release MCP，回放所有 354 个请求示例，含 247 个成功、107 个错误，状态与示例一致。成功收据中 211 次 verified、21 次 spot_checked、15 次 unverified。检查值 600 次真、15 次假、26 次不适用。12 个带目标的成功示例均有三态判断，覆盖 7 个算子。另有一个带目标请求报错。示例回放本身只核对状态与证据结构，数值验收使用独立套件。
- **独立检查**。全量一致性套件 5,853 通过、0 偏差、0 失败、354 跳过。105 个登记方法中 96 个达到本次 CF-10 完整条件。能力协商 11 项通过。要求追踪脚本对同一份运行报告校验成功。运行中 SciPy 提示近等样本的统计精度损失，未造成测试失败。
- **第二实现抽查**。直接调用仓库 Python/SciPy 服务的 JSON-RPC 处理函数，对其 30 个工具各试一次，声明目标的三个请求额外给定精度。未对这 30 项重跑完整跨实现验收。
- **边界**。这是全量架构盘点、静态对应和有针对性的动态审计。未逐行证明每条数值内核，未覆盖所有输入组合、平台、绑定或模型行为。已有测试和下列诊断样本都不能作为真实错误率或 L3 认证依据。

## 2. 系统现状

| 领域 | 算子 | 有数值规则 | 后置条件 | 有非空字段保护的条件 | 精度目标 |
|---|---:|---:|---:|---:|---:|
| calculus | 4 | 4 | 7 | 5 | 0 |
| control | 31 | 22 | 75 | 32 | 1 |
| fit | 6 | 6 | 12 | 11 | 1 |
| interp | 4 | 4 | 12 | 9 | 0 |
| linalg | 19 | 19 | 48 | 40 | 5 |
| nonlinear | 2 | 2 | 5 | 3 | 0 |
| ode | 2 | 2 | 6 | 5 | 0 |
| optim | 9 | 9 | 24 | 17 | 0 |
| pde | 1 | 1 | 4 | 4 | 0 |
| signal | 17 | 17 | 47 | 39 | 0 |
| stats | 10 | 10 | 28 | 20 | 0 |
| 合计 | 105 | 96 | 268 | 185 | 7 |

**三个比例回答不同问题。** 96/105 有一致性数值规则，7/105 接受调用方指定的相对误差目标，185/268 个后置条件有非空失败保护路径。没有一个比例代表全库计算正确率。

- 105 个算子都有后置条件。44 个算子的每项条件均有非空保护，45 个部分有，16 个完全没有。83 项没有非空路径，其中 82 项缺少映射，另 1 项有意声明空数组。48 项为 `all_finite`，E-11c 已另设非有限值保护，不能把 83 项直接认定为缺陷。
- 按 E-12 缺省规则，244 项为 full、14 项 sampled、10 项 test_points。full 描述某项检查的覆盖范围。例如整张矩阵元素均有限，不能证明矩阵满足请求精度。18 个算子声明了允许不适用的条件。
- manifest 的 bound_kind 为 69 个后验启发式、23 个先验、4 个 rigorous、9 个 none。该粒度与特定输出的运行时证明不同。应保留误差来源、检查覆盖、精度目标和可使用字段四个维度，避免把它们压成单一可信分数。
- 15 个算子的示例含未列为后置条件的诊断项，包括稳定性、对称性等。按 E-11，描述问题性质的布尔值不能直接当成验收条件。可要求证明有效，不能要求所有合法输入都稳定。

## 3. 关键发现与复现

优先级按误用后果、影响范围、复现强度确定。P0 优先阻断明确相悖的消费行为，P1 影响语义或一致性，P2 影响审阅与维护。下列编号对应[建议稿](p101-proposals.md)。

### A · P0 · 超标字段仍可进入已验证的组合链

**规范衔接缺口，已复现。** 取 [inv 示例](../examples/linalg.matrix.inv/request.accuracy.json)的矩阵，第二步把 `/X` 绑定到 norm 的 `/x`。前两次仅改变目标。实际相对误差的展示值为 6.056×10⁻¹⁷，判定用精确有理数。

| 请求 | 上游精度 | 建议动作 | 已执行步数 | 最终 effective_claim |
|---|---|---|---:|---|
| 目标 1e-8 | satisfied | check_other_guards | 2 | verified |
| 目标 1e-18 | violated | reject | 2 | verified |
| 省略目标 | 无 | 无 | 2 | verified |
| 129 阶单位阵，目标 1e-18 | inconclusive | independent_verification | 2 | verified |

[§4.6 AC-4](../spec-src.md#sec-4-6)规定动作，[§4.4 CP-3 至 CP-5](../spec-src.md#sec-4-4)按 unreliable 和 claim 传播。[组合实现](../rust/aeoi-ops/src/composition.rs#L104)没有按目标判断消费路径，[收据](../rust/aeoi-core/src/receipt.rs#L219)与精度判断也处于不同位置。不能据此断定 norm 算错或结果不可用于所有目的。风险在于用户要求的目标没有随字段传递。对照组中 PDE 受保护字段成功被阻止，限定的边界复核可放行。建议扩展已有依赖检查，不再新增一套组合引擎。

### B · P0 · 可选输入已公开，成功时却缺少结论

**第二实现的能力与响应不一致。** Python 端 solve 0.6.0、lstsq 0.5.0、roots 0.5.0 在 tools/list 公开 `target_relative_error`。对各自默认示例加入 1e-14 均成功，均没有 `accuracy_assessment`。显式协商时 [initialize](../conformance/impls/python_scipy/server.py#L160) 也未返回 experimental.aeoi。依照现行 AC-1、NG-3 和 NG-7，旧实现能力必须被准确描述。不能由同名算子的参考 schema 推断另一版本已经实现该功能。该结论限于仓库内这三个版本。建议首先校验发布的 schema 与实际响应，允许明确不支持。

### C · P1 · 相同系统的严格稳定性与浮点诊断混用

**跨算子语义差异，已复现。** 使用 [P9.2](p92-step.md) 第 1、2 题的原始分母和独立有理 Routh 条件，替换六个算子默认示例的 system。其余参数保留，因此比较范围仅限于稳定性。

| 原输入严格稳定 | poles_zeros、step、stepinfo | lsim | impulse | ctrb_obsv |
|---|---|---|---|---|
| 第 1 题，真 | 真 | 假 | 假 | 假，提示 Gramian 不可用 |
| 第 2 题，假 | 假 | 真 | 真 | E.NUMERICAL.SINGULAR，未返回判断 |

[lsim](../rust/aeoi-control/src/lsim.rs#L225)、[ctrb_obsv](../rust/aeoi-control/src/ctrb_obsv.rs#L119) 和 [impulse 共用路径](../rust/aeoi-control/src/step.rs)仍用仿真实现极点。impulse 两次的 claim 均为 verified，其后置条件为 all_finite，不能用它证明稳定性。应区分原始分母、派生实现、闭环特征多项式及使用保护带的 NQ-2 语义。两个反例足以反驳无条件互用，不能估计发生率。P9.3 未启动。

### D · P1 · 不适用、未证明与事实为假缺乏清晰边界

[dcgain 积分器](../examples/control.lti.dcgain/response.integrator.json) 两个条件 residual_small 和 freqresp_agrees 都为 null，符合 [DG-4/5](../profiles/10.55-dcgain.md)，仍返回 verified。[claim_of](../rust/aeoi-core/src/receipt.rs#L22)区分了零声明与无失败，没有区分零适用。E-11 对空适用集合存在歧义。结果中的无穷增益可以有物理意义，不能把“没有可做的检查”展示为有正面验证证据。

反方向也存在歧义。[intlinprog](../profiles/10.87-intlinprog.md) 的限额示例有可行解，最优性未证，显式 `proven_optimal: []`。回执没有 unreliable，组合把 `/x` 传到 norm 时返回 unreliable_source。此行为符合 CP-3 保守回退，契约允许读取不代表允许传递。若希望支持“只需要可行性”，需要保留目的和正面可行证据，不能仅凭空列表放行。

### E · P1 · 文本要求与可执行检查不完全对齐

1. **E-13 顺序**。14 份含受保护字段的样例都无重复且警告列表与回执一致，其中 8 份并非按路径字典序排列，涉及 det、pinv、rank、lstsq、fzero、fminunc、fminbnd。例 [det](../examples/linalg.matrix.det/response.singular.json) 为 /det、/sign、/log_abs_det。[实现](../rust/aeoi-core/src/receipt.rs#L190)按遇到顺序去重。E-13 已写“排序去重”，需确定规范顺序并增加断言。没有观察到因此漏掉字段。
2. **E-11b 方程残差**。核心点名非线性方程。[FS-3/5](../profiles/10.27-fsolve.md)与 [Rust](../rust/aeoi-numeric/src/roots.rs#L310) 记录牛顿步长和有限性，示例另报 residual_inf，却没有明示按缩放方程残差验收的后置条件。这是契约与核心要求的差距，不能据此断言求出的根错误。对 fzero 的括区和不连续点也应专门判定条款适用性。
3. **E-2 错误优先级**。上表第 2 题 ctrb_obsv 同时给出 error 和 W.DOMAIN.REALIZATION_DEPENDENT。E-2 的“只要 warnings 非空”未排除 error。应保留错误状态及诊断，避免强制把失败当作成功加警告。
4. **UN-1 版本指向**。中英文均点名 step 0.4.0，当前 0.5.0。新版延续五类记录。建议区分首次适用版本和当前声明，不从旧版本号推断义务已经失效。

### F · P1 · 验收盲区集中在控制域

332 项成功输入因无数值规则跳过，分别为 margin 88、impulse 54、ctrb_obsv 52、place 50、loopsens 22、feedback 20、series 18、parallel 16、stepinfo 12。另 22 项属于 F-8 当前模式不适用。数值规则覆盖 96/105（91.43%）并不表示每个输出字段都有独立参考。特别是 stepinfo 已有专题回归，仍没有全套运行器中的数值规则。

[已有追踪](verification.md)按 MUST 出现次数登记 502 项，88 项自动映射、412 项人工分配、2 项显式缺口（CF-9、CF-10）。自动映射仅说明有检查入口。按算子与错误码的 1,448 个声明计，本次触发 537 个，另有 6 个已登记例外，905 个缺少对应静态用例。建议分开统计领域错误、资源边界及难注入的内部故障，优先补会改变下游行为的反例。

## 4. 核心规范分层意见

| 章节 | 可保留的机制 | 审计后的建议 |
|---|---|---|
| §0–2、§11 | 算子身份、确定性声明、共享内核 RI-1 | 同一内核允许多种主张，公开主张对象和参数。共享代码不自动带来同一语义 |
| §3 | 类型、单位、表达式、存储输入 | 区分原始值、变换后模型与网格，显式标出有效秩、容差和表示 |
| §4.1–4.3 | trust、收据、后置条件及重放 | 记录适用数量、证明范围、用途与失败保护。重放一致只说明可复现 |
| §4.4–4.6 | 依赖链、独立复核、五类不确定度及三态 | 在绑定时核对字段目标，保留上游限制，禁止自动推导下游误差界 |
| §5–7 | 错误、凭证与复现 | 规定失败优先；按方法、版本和输入模式区分证据与产品等级 |
| §8 | 能力协商与模型视图 | 验收初始化、逐算子 schema、实际信封与精简视图的一致性 |
| §9–10 | 治理、profile 和套件 | 建立跨算子反例与适用性清单，按 G-7 审查不兼容项 |
| §12–13、附录 | 路线图和历史 | 只作背景，未将规划和历史版本视为当前强制条款 |

## 5. 重现

在基线代码上使用本次新增的只读脚本。使用项目的 Python 测试环境，工作目录为仓库根目录。输出先写到新临时目录。库存脚本使用 Python 断言，勿用 -O。运行记录保留精简证据，不包含密钥或模型答卷。

```bash
set -e
out=$(mktemp -d)
(cd rust && cargo build --locked --offline --release -p aeoi-mcp)
bin=rust/target/release/aeoi-mcp
python3 -I conformance/aeoi_conformance.py run --impl "$bin" --report "$out/conf.json"
python3 -I conformance/capability_check.py --impl "$bin"
python3 -I scripts/trace_requirements.py --check --run-report "$out/conf.json"
python3 eval/reliability/p101_probe.py "$bin" > "$out/probes.json"
python3 eval/reliability/p101_inventory.py "$out/conf.json" "$out/probes.json" > "$out/inventory.json"
```

算子表的链接和数量来自机器清单，末列为逐项书面评审。新版本需重新审查意见，不能仅刷新计数。
