# P8.1 · 缺失阈值证据的离线分析

本轮只分析 [P8 日志](p8-model.jsonl)和[本地证据](p8-local.jsonl)，比较旧版 1f9cc56 和新版 MCP 的实际输出。没有读取模型密钥，没有发起推理请求，没有新增模型费用。历史答卷没有经过改写。**本轮可以验证适配层是否正确表达证据，不能由此推断新提示会让模型少犯多少错误。**

## 旧答卷显示了什么

3,476 份成功响应中有 583 份 lstsq 回答，覆盖 168 道题的不同模型和条件。下面统计答卷，非独立题数。缺失指未提供 LM-9 阈值精确计数，应答 unknown。误报指在缺少证明时回答 consistent，即使该矩阵实际秩与阈值碰巧相符，仍然属于没有依据的判断。

|历史条件|收到|有证明且读对 / 有证明|缺失时误报一致 / 缺失|缺失时回答 unknown|
|---|---:|---:|---:|---:|
|Flash 结构化|146|61/61|85/85|0|
|Flash 前置摘要|149|62/62|87/87|0|
|V4 Pro 结构化|144|62/62|4/82|78|
|V4 Pro 前置摘要|144|58/58|13/86|73|
|合计|583|243/243|189/340|151|

缺失时误报占 55.59%。按原问题精度拆分，189 次误报中 80 次对应达标、106 次对应超标、3 次对应未决。无法从原问题精度推出阈值证据是否存在。仅看四条件都收到回答的 99 道 lstsq 题，57 道缺少证据，两组 Flash 各误报 57 道，Pro 结构化组误报 4 道，摘要组误报 10 道。

原始面板中，96 道缺失证明题均使用默认阈值，72 道有证明题均使用用户阈值且证明一致。阈值来源与证据缺失在该面板中完全重合，不能认定模型误报的唯一原因。新实现依据实际复核记录及触发条件，不按默认或用户阈值推断状态。

## 适配层如何表达

仅调整 Rust MCP 的成功 lstsq 工具响应。保留原有首行主判断及警告，摘要写出阈值复核状态。客户端可直接读取工具结果的 `_meta["aeoi/cutoff_review"]`，无需通过模型重建。原始 `structuredContent` 和对应 JSON 文本不增加字段。只读取计算信封的客户端须自行将缺少 cutoff_review 处理为未知，或读取 MCP 元数据。摘要或元数据缺失时也不应默认一致。

|state|conclusion|解释|
|---|---|---|
|not_performed|unknown|未请求精度目标，或没有触发秩复核|
|inconclusive|unknown|已尝试但无结论，或应有的证明缺失、内容不一致|
|consistent|consistent|精确计数与保留秩相同|
|inconsistent|inconsistent|精确计数与保留秩不同|

例如未触发检查时，摘要含 `Cutoff review: not_performed. Report cutoff=unknown.`，对应元数据如下。

```json
{"state":"not_performed","conclusion":"unknown","reason":"not_triggered"}
```

无目标时原因是 `no_target`。未决时保留 `work_budget` 等原因，应有的证明缺失或不自洽时标为 `missing_or_invalid_proof`。错误响应和 dry run 不产生该结论。阈值证明只针对保留秩，不能代替原问题精度、截断解误差或其他可靠性检查。

## 验证与复现

- 旧版二进制离线重建 P8 的 4,032 个计划哈希，包括历史失败和未发送条目。
- 新旧二进制逐题运行 1,008 道 P8 题。排除动态 timing 后，原始信封完全一致。840 道其他算子的摘要不变。96 道未触发题均输出 not_performed 和 unknown，72 道有证明题均输出 consistent。
- 168 道 lstsq 移除目标后均输出 no_target。40 阶单位阵取 tol=1 的附加测试触发预算未决，输出 inconclusive 和 unknown。负阈值错误响应不附加结论。Rust 测试另覆盖合成的不一致、缺失及冲突证据。
- MCP 单元及集成测试通过，4 项精度协议测试和 338 项六算子一致性检查通过。没有变更公共 schema、核心规范、算子版本或数值内核。

在仓库根目录执行。首条仅依赖 Python 标准库。第二、三条需旧版 release MCP 路径 $BASE，第二条还需当前 release MCP。第三条在离线回放模式下运行，不使用密钥。

```bash
python3 eval/reliability/p81_evidence.py
python3 eval/reliability/p81_evidence.py --baseline "$BASE"
python3 eval/reliability/p8_model.py --replay reports/p8-model.jsonl --replay-server "$BASE"
```

后续若验证模型行为，先按 [AGENTS.md](../AGENTS.md) 估算费用并取得新授权。优先使用交叉覆盖默认和用户阈值、未执行和已复核的少量边界样本。保留 unknown 对照，单独考察没有证明时的误报。
