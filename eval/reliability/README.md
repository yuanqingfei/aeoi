# 可信度信息能否改善求逆结果的采纳决策？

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
