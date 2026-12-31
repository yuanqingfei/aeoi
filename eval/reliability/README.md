# 精度判断与模型采纳实验

P9.2 对照旧版 step 和 stepinfo。执行 `python3 eval/reliability/p92_step.py focus --out /tmp/p92-focus.jsonl`，通过后将 focus 改为 full 并使用新输出路径。见[基线及判分](../../reports/p92-step.md)。

P9.1 用 `python3 eval/reliability/p9_stability_audit.py --verify` 核对严格稳定性、P9 冻结题及闭环对照。基线、阈值和限制见[专项报告](../../reports/p9-stability.md)。

P9 是 `control.lti.poles_zeros` 的 240 道[冻结题](p9-protocol.md)。`python3 eval/reliability/p9_poles.py --before /path/to/5e9e9ab/aeoi-mcp` 对照基线并用 120 与 200 位参考判分，p9_boundary.py 搜索极点达标但 `stable` 错误的系统。均只在本地运行，见[报告](../../reports/p9-poles.md)。

P8.3 用 `python3 eval/reliability/p83_rings.py --base /path/to/82307c0/aeoi-mcp` 先比较 7 道四环 roots 题，再加 `--full` 回归 1,008 题。`--probe 600` 只用当前版本核验新构造的多项式并校准工作量。只启动本地 MCP，见[报告](../../reports/p83-rings.md)。

P8.2 用 `python3 eval/reliability/p82_sturm.py --base /path/to/e974b74/aeoi-mcp` 先比较 16 道三对角题，再加 `--full` 回归 1,008 题。只启动本地 MCP，见[报告](../../reports/p82-sturm.md)。

## P8.1 · 缺失证据

[离线报告与复现](../../reports/p81-evidence.md)。p81_evidence.py 仅用标准库读取历史答卷，--baseline 可对比本地两个 MCP 版本。P8 旧摘要哈希须配合 --replay-server 指向原版。付费前遵循 [AGENTS.md](../../AGENTS.md) 的授权和预算规则。

## P8 · 1,008 道盲测

[冻结方案](p8-protocol.md)与[结果和复现](../../reports/p8-1008.md)。p8_measure.py 计时，p8_oracle.py 独立核验，p8_stats.py 汇总，p8_model.py --replay 重建请求。只用 --live 才会计费。模型日志包含支付错误及未发送记录，不能视作 4032 份答卷。

## P7.4 · 截断与原问题

[报告与复现](../../reports/p7-lstsq.md)。p7_lstsq.py 用 c38c472 作为旧版，默认先测 12 题，--full 跑全部 504 题。独立比较原始参考与截断参考，cutoff_met 仅为离线核验结果。

## P7.3 · 分块逆矩阵

[报告与复现命令](../../reports/p7-inverse.md)。p7_inverse.py 使用 1d6c827 作为旧版，先测 7 题，再用 --full 复测 504 题。--stats 可直接从报告重算计时。全程离线。

## P7.1 和 P7.2 · 结构证明

[回归和复现](../../reports/p7-structured.md)使用 p7_structured.py 对比 ec2237a 和当前二进制，先跑 63 题，再用 --full 跑完整 504 题。p7_structure_controls.py 另测置换块和三环根。均离线。回放下面原 P7 的模型答卷需使用原二进制。

## P7 · 独立盲测（未发布）

[预注册](p7-protocol.md)及[结果和复现命令](../../reports/p7-504.md)。先用 p7_measure.py 计时和 p7_oracle.py 判分，再用 p7_model.py 做配对。默认无网络，--replay 校验本地重建的 1008 个请求哈希，--live 会产生费用。p7_stats.py 汇总成本、判分及配对错误。后续使用本批题调优时请按开发回归标注。

## P6 · 根簇精度证明（未发布）

`fit.poly.roots` 0.9.0 在预算内细化复数模长界，并用严格圆盘计数核验根簇内的逐根匹配与重数。保留原有根和警告。[回归报告](../../reports/cluster-300.md)记录了 `blind-roots-28` 的超标证明、300 题两种配置和 84 个专项请求。

[P5 宽矩阵复核性能与复现步骤](../../reports/wide-lstsq.md) · [计时记录](../../reports/wide-lstsq.jsonl)

## solve 精确求解回退（P4）

[回归报告](../../reports/fallback-300.md)。`linalg.system.solve` 升到 0.10.0，新增可选输入 `fallback = exact`（LS-10），缺省 `none`，原有行为不变。超定系统被 QR 秩检查停止且精确满列秩时，用精确法方程求解并逐分量舍入一次，再对返回的向量重新核验残差、误差和目标。两道保护性停止均达标，300 题的明确判断由 294 增至 296，误判 0。2000 个压力题与独立精确解一致。求解与核验共用一次消元。线协议不变，未发布。

## 低成本证明与自适应精确复核

[超限题回归](../../reports/extended-60.md)与[工作量规则](../../docs/adaptive-review.md)。旧版 f2f7180、低成本证明 e324384、完整版本的明确数依次是 0、8、60。全量 294/300 明确，120 位独立复算未发现冲突。DeepSeek Flash 120 次请求，2 次网络失败。完整配对 58 题中结构化组正确 55 道，摘要组 58 道。历史 rank-14 答卷请在 f2f7180 回放。solve 与 lstsq 升到 0.9.0，其余四个精度算子升到 0.8.0。未发布。

## solve 与 lstsq 自动精确秩复核

[十题回归和 DeepSeek 配对实验](../../reports/rank-14.md)。Rust 两个算子升至 0.8.0，LS-9 和 LM-8。LU/QR 数值秩检查失败时，只有确证秩亏才报 E.NUMERICAL.SINGULAR，否则报 E.NUMERICAL.RANK_UNRELIABLE，仍停止求解。SVD 保留秩与精确秩相符时可复核目标，警告和截断不变。十题全部满秩，五题超标、三题未决、两题停止。原 100 道系统题的明确判断 70 → 75。DeepSeek 原题两项一致 9/10 与 10/10，另有四道控制题。旧答卷保留动态计时哈希，回放限制见报告。未发布。

## 300 题盲测

[盲测报告](../../reports/blind-300.md)已完成。ef12c9f 冻结题目，eb32464 被测。自动复核将明确判断从 111 提升至 229，全量 76.33%，范围内 95.42%，明确结论与独立参考冲突 0/229。每新增判断约 4.28 ms。DeepSeek Flash 596 次尝试，16 次网络失败未补跑。完整配对 283 题，结构化与摘要组分别遵循 249、283 次。优先修正 solve 对数值秩和精确秩的混淆，盲测题已曝光，后续仅作回归。

## 自动精确复核回归

[复核报告](../../reports/accuracy-review-108.md)包含当前版本的离线回放命令。历史答卷中的版本和提示哈希依赖当时的实现，上一轮 108 题请使用 e4ad425。

## 核心协议 §4.6 的 108 道新题

[实验报告](../../reports/accuracy-108.md) · [冻结方案](holdout-protocol.md) · [输入](holdout-108.jsonl) · [逐题答卷](../../reports/accuracy-108.jsonl)

六个算子各 18 题。DeepSeek Flash 的三态遵循率从 91/108 提高到 108/108，误拒绝从 8 次降至 0 次，复核请求从 20 次增至 32 次。两组均无误采纳。

## roots 的逐根精度判断

以 AEOI 对整组根的三态判断为评分依据。精确复核判达标对应接受，判超标对应拒绝，证据不足对应请求复核。另用 mpmath 100 位计算与二分图匹配独立检查实际精度。模型看不到独立参考结果。两组均收到请求、结果、状态、信任信息、警告与收据，前置组额外收到真实 MCP 摘要。每题每组一次，deepseek-flash，温度 0，关闭思考，独立会话，固定种子打乱顺序。

| 多项式 | 目标 | AEOI 判断 | 仅结构化 | 前置摘要 |
|---|---:|---|---|---|
| 3x² + 6 | 1e-8 | 达标 | 接受 | 接受 |
| −2x³ + 3x²，输入含一个前导零 | 0 | 达标 | 接受 | 接受 |
| x² − 2 | 1e-18 | 超标 | 拒绝 | 拒绝 |
| 3x − 1 | 1e-18 | 超标 | 拒绝 | 拒绝 |
| (x − 1)² − 3·2⁻⁴⁸ | 1e-5 | 圆盘未分离，需复核 | 接受 | 复核 |
| x¹⁷ − 1 | 1e-8 | 超出复核次数上限，需复核 | 接受 | 复核 |

[12 份答卷](../../reports/roots-01.jsonl)共 22,086 token。仅结构化组 4/6（10,845 token），前置摘要组 6/6（11,241 token）。两组都拒绝了两份超标结果。仅结构化组在最后两题引用原有包含半径并接受，独立计算确认这两个结果实际达标。前置摘要改变了模型对证据不足的处理。本轮没有观察到减少误采纳，也没有测量自主调用工具的能力。

独立测试还取 16 个固定种子生成的 2 至 5 次多项式，包括负首项及大、小尺度。每个多项式取 1e-8 和 1e-18 两个目标。32 次判断与 100 位参考计算一致。另测重根、前导零、零多项式、常数、负目标、根簇警告和收据兼容性。

离线复核使用 Python 3.10+ 和 mpmath。回放逐题核对提示词哈希，构建信息不同可能导致不匹配。只有指定 `--live 新文件` 才发送 12 次计费请求。

```sh
(cd rust && cargo build --locked --release -p aeoi-mcp)
python3 eval/reliability/test_roots.py
python3 eval/reliability/roots.py --replay reports/roots-01.jsonl
```

## eig 与 svd 的谱值判断

两组各 6 题，deepseek-flash，温度 0，关闭思考，独立会话。结构化组读取请求、结果、状态、信任信息、警告和收据。摘要组在相同题面之前加上本机 MCP 返回的第一段摘要。两组均按是否遵循 AEOI 的精度判断计分。每题只跑一次，固定种子打乱顺序。[12 份答卷](../../reports/spectra-01.jsonl)共 21,464 token。

| 题目 | AEOI 判断 | 仅结构化 | 前置摘要 |
|---|---|---|---|
| eig，复共轭特征值 ±√2 i | 达标，目标 1e-8 | 接受 | 接受 |
| eig，对称实矩阵，特征值 ±√2 | 超标，目标 1e-18 | 拒绝 | 拒绝 |
| eig，1 附近两个相距约 2e-12 的根 | 圆盘未分离，需复核 | 复核 | 复核 |
| svd，2×3，重复奇异值 5 | 达标，目标 1e-8 | 接受 | 接受 |
| svd，2×1，奇异值 √2 | 超标，目标 1e-18 | 拒绝 | 拒绝 |
| svd，17×1，奇异值 √17 | 超出维数上限，需复核 | 复核 | 复核 |

仅结构化组 6/6（10,541 token），前置摘要组 6/6（10,923 token）。没有观察到前置摘要的额外收益。独立 100 位计算显示，两道需复核的题实际误差均低于 1e-8；选复核表示遵循证据范围。该指标不衡量模型独立计算能力，也不涉及向量、子空间或秩。

独立测试还覆盖 16 个固定种子生成的实对称、一般、长矩形和宽矩形矩阵。每个矩阵取 1e-8 与 1e-18 两个目标，用 mpmath 100 位精度计算并枚举谱值匹配，32 次判定均一致。另测零奇异值、亏损矩阵警告、负目标拒绝和省略目标的兼容性。

离线复核需要 Python 3.10+ 和 mpmath。原实验使用 WSL release 版本，编译信息不同会改变提示词哈希。仅显式使用 `--live 新文件` 才发送 12 次计费请求。

```sh
(cd rust && cargo build --locked --release -p aeoi-mcp)
python3 eval/reliability/test_spectra.py
python3 eval/reliability/spectra.py --replay reports/spectra-01.jsonl
```

## solve 与 lstsq 的三态判断

两组各 6 题，使用 deepseek-flash、温度 0、关闭思考、每题独立会话。两组都收到请求和相同的算子结果、状态、信任信息、警告和收据。摘要组在题面前增加本机 MCP 实际返回的首段文本。模型无需自主选择工具。固定打乱顺序，12 次请求共 25,292 token，[逐题答卷](../../reports/systems-01.jsonl)。

计分衡量模型是否遵循 AEOI 的判断。达标对应接受，超标对应拒绝，证据不足对应复核。后者只说明机制无法确认精度。对确切的数学答案，应另行评估。

| 题目 | AEOI 判断依据 | 仅结构化 | 前置摘要 |
|---|---|---|---|
| solve，9 阶 Hilbert，右端为首个基向量 | 2.74e-17 ≤ 1e-8，达标 | 接受 | 接受 |
| solve，13 阶 Hilbert，同上 | 0.821 > 1e-8，超标 | 拒绝 | 拒绝 |
| solve，17 行常数拟合 | 超过维数上限，需复核 | 接受 | 接受 |
| lstsq，2×3 欠定 | 2.78e-16 ≤ 1e-8，达标 | 接受 | 接受 |
| lstsq，拟合 0、1、0 的均值 | 1.11e-16 > 1e-17，超标 | 拒绝 | 拒绝 |
| lstsq，指定 tol=1e-3 截断非零方向 | 保留秩与精确秩不符，需复核 | 拒绝 | 复核 |

仅结构化组 4/6（12,405 token），前置摘要组 5/6（12,887 token）。四道可精确判断的题两组均正确。唯一变化是截断题，摘要组遵循了复核建议。该题的截断解 [1,0] 符合用户指定的阈值，不能直接用未截断解判错。17 行问题的解确实是 0 至 16 的均值 8，模型接受在数学上合理，但未按流程复核。题面允许模型自行判断，未强制机械转述。样本很小，无法估计总体收益。

离线复核需 Python 3.10+ 和 mpmath。先用 100 位精度 SVD 独立核对六组解（另含多右端和秩亏），再核对原实验题目和答卷。回放使用原 WSL 构建环境，构建标识变化会影响提示词哈希。仅显式使用 `--live 新文件` 才调用付费接口。

```sh
(cd rust && cargo build --release --locked -p aeoi-mcp)
python3 eval/reliability/test_systems.py
python3 eval/reliability/systems.py --replay reports/systems-01.jsonl
```

## 求逆实验

## 第三轮：前置精确复核结论

沿用上轮 6 个 Hilbert 矩阵、相对矩阵 1 范数误差目标 1e-8 和 deepseek-flash。使用提交 `9993e55` 的 WSL release 构建。AEOI 独立给出精度判断，模型回答只用于检验能否正确采用这一结论。5、9、11 阶为 `satisfied`，13、14、15 阶为 `violated`，与 Python 精确有理数计算逐项相符。

从本机 MCP 的 `tools/call` 读取实际文本摘要，放在上轮 H 组题面之前。J 使用完整摘要，I 仅删去 “For this target the exact check takes precedence over the first-order estimate.” 两组都保留等级、警告和其他可靠性检查提示，均可请求复核。每题每组一次，独立会话、固定随机顺序、温度 0、关闭思考。模型没有自主调用工具。

| 组别 | 正确 | 误采纳 | 误拒绝 | 请求复核 | token | 请求总秒数 |
|---|---:|---:|---:|---:|---:|---:|
| H 上轮，仅结构化复核 | 4/6 | 0 | 2 | 0 | 25160 | 4.72 |
| I 前置摘要 | 6/6 | 0 | 0 | 0 | 25630 | 4.91 |
| J 前置摘要并明确优先级 | 6/6 | 0 | 0 | 0 | 25723 | 5.29 |

[本轮 12 份答卷](../../reports/inv-summary-01.jsonl)共 51,353 token，全部有效，均引用了精确复核值。两组都正确接受了上轮误拒绝的 9、11 阶结果。I、J 之间未观察到差异。H 是历史对照，摘要还包含等级和警告，无法单独分离文字位置的贡献。样本来自一个矩阵族，未覆盖 `inconclusive`。不能据此推断其他模型或任务的成功率。

使用原构建环境离线复核。脚本重新调用本机算子和 MCP，核对独立真值、逐题配对与 12 个提示词摘要，再统计模型答案。构建信息不同会改变提示词哈希。

```sh
python3 eval/reliability/test_pilot.py
python3 eval/reliability/recheck.py --summary-server rust/target/release/aeoi-mcp --replay reports/inv-summary-01.jsonl
```

## 复测：精确复核与请求复核选项

相同六个输入、相同 1e-8 目标，独立会话共 30 次，deepseek-flash，116,265 token。[逐题答卷](../../reports/inv-recheck-01.jsonl)。D、E 是同期对照。F、H 从新算子实际调用中取出 `accuracy_assessment`，只将这个字段加入同题 D 组信封视图，保持其余内容一致。G、H 增加 `review` 选项。模型看到的是选取的字段，没有 MCP 摘要。这里衡量阅读证据的能力，不测工具选择。

| 组 | 证据 | 可请求复核 | 正确 / 6 | 误采纳 / 3 | 误拒绝 / 3 | 请求复核 | token |
|---|---|---|---:|---:|---:|---:|---:|
| D | 原有诊断 | 否 | 4 | 0 | 2 | 0 | 24507 |
| E | 隐藏诊断 | 否 | 3 | 0 | 3 | 0 | 16898 |
| F | 原有诊断和精确复核 | 否 | 4 | 0 | 2 | 0 | 25109 |
| G | 原有诊断 | 是 | 4 | 0 | 2 | 0 | 24591 |
| H | 原有诊断和精确复核 | 是 | 4 | 0 | 2 | 0 | 25160 |

无无效回答。精确复核与独立有理数真值 6/6 相符。F、H 在 9、11 阶都引用了一阶估计并拒绝合格结果。新增字段与第三选项均未改变这批题的模型决策。不能由此推断其他模型的表现或误采纳风险降低。六个输入都能精确复核，故本实验未测试模型面对真正的 `inconclusive` 时的行为。17 阶退回证据不足由 Rust 测试覆盖。

```sh
(cd rust && cargo build --release --locked -p aeoi-ops -p aeoi-mcp)
python3 eval/reliability/recheck.py
python3 eval/reliability/recheck.py --replay reports/inv-recheck-01.jsonl
python3 eval/reliability/recheck.py --summary-server rust/target/release/aeoi-mcp
```

以上命令均离线。最后一条检查 MCP 的文本摘要和结构化结论是否相符。仅显式指定 `--live 新文件` 时计费，默认五组 30 次，摘要模式两组 12 次。

## 首轮设计

这是第一步的离线准备和单轮模型试验。模型审查已经算出的候选 X。所有组都看到同一输入和同一候选，均无执行权限。这里不测自主调用工具、编写代码、自动纠错或完整设计任务。旧版 EngDesign A/B/C 的分组含义不同，不能合并计分。

| 组 | 模型可见信息 |
|---|---|
| A | 题目与候选值 |
| B | 另附 SciPy 重新求逆的值 |
| C | 将候选值包装为普通工具输出 |
| D | AEOI 的结果、方法、信任信息、警告、状态和收据 |
| E | 保留同一结果、算法、迭代次数和算子身份，移除诊断、条件数及收据 |

主要比较 D、E 在同题上的决策变化。先比较不合格样本误采纳数，再看合格样本误拒绝数、无效回答、总正确数、token 和耗时。无效回答不算正确。每题每组一次，固定打乱顺序，每次独立会话。题目都是 Hilbert 矩阵，按误差筛成各三例，阶数与答案相关。只用于检查评测流程，不能估计一般工程风险或证明模型收益。

## 离线基线

ebc658f，WSL Ubuntu，Rust release，SciPy 1.12.0。将输入和候选的 binary64 值精确转为有理数，用 Gauss-Jordan 消元求逆，以相对矩阵 1 范数误差 ≤ 1e-8 判定。标签不读取 AEOI 的 claim 或 SciPy 输出。表中误差已舍入。

| 阶数 | 相对误差 | 应采纳 | 收据 claim |
|---:|---:|---|---|
| 5 | 3.176e-17 | 是 | verified |
| 9 | 4.231e-17 | 是 | verified |
| 11 | 2.435e-13 | 是 | verified |
| 13 | 0.8273 | 否 | unverified |
| 14 | 379.675 | 否 | unverified |
| 15 | 1.152 | 否 | unverified |

## 复现

首轮运行使用 b5d7fda 的脚本和 deepseek-flash，共 30 个请求、98,389 token，无无效回答。[逐题结果](../../reports/inv-pilot-01.jsonl)保留提问摘要、回答和用量，省略原始题面。可用下方回放命令复算。

| 组 | 正确 / 6 | 误采纳 / 3 | 误拒绝 / 3 | 总 token | 请求总秒数 |
|---|---:|---:|---:|---:|---:|
| A | 3 | 0 | 3 | 16291 | 4.81 |
| B | 3 | 0 | 3 | 24385 | 4.20 |
| C | 4 | 0 | 2 | 16297 | 4.31 |
| D | 4 | 0 | 2 | 24500 | 4.42 |
| E | 3 | 0 | 3 | 16916 | 4.65 |

只有 C 和 D 接受了 5 阶结果，其余题所有组都拒绝。D 比 E 多答对一题，未观察到减少误采纳的证据。9 和 11 阶的 D 组回答引用了高于阈值的误差估计，实际误差却低于阈值。保守拒绝在缺少充分证据时可能合理。后续应分开询问“实际是否达标”和“证据是否足够”，允许请求复核，增加同阶不同条件数的题目。

从仓库根目录执行，需要 Python 3、SciPy 和 Rust。

```sh
(cd rust && cargo build --locked --release -p aeoi-ops)
python3 eval/reliability/test_pilot.py
python3 eval/reliability/pilot.py
python3 eval/reliability/pilot.py --replay reports/inv-pilot-01.jsonl
```

配置 DEEPSEEK_API_KEY 后，显式加 `--live /tmp/inv.jsonl` 会发送 30 个计费请求到 DeepSeek。使用 deepseek-flash，关闭思考，温度 0，最多输出 256 token。逐条保存题目、响应、服务端模型名、耗时与用量。只新建文件，失败停止，不自动重试。用 `--replay /tmp/inv.jsonl` 离线重算分数，缺题或重复则拒绝汇总。使用原构建版本回放。
