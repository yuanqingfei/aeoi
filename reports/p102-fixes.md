# P10.2 · 审计结论的复核与修订

作者 2026-12-31 采纳对 [P10.1 审计](p101-audit.md)的复核意见：不建新的协议层，也不设"严格模式"协商，只做一轮小修。基线 `190096e`。全程离线，未调用模型。逐项数据见 [p102-regression.json](p102-regression.json)，由[脚本](../eval/reliability/p102_regression.py)比较新旧两个程序得出。

## 改了什么

| 审计项 | 处理 |
|---|---|
| A 超标结果进入下一步 | 新增 CP-8：源步骤给了精度目标且证明超标时，在调用下游前阻止，返回 `accuracy_violated`。未决时继续，但该依赖最高为 `unchecked`（作者决定）。新增 CP-9：顶层 `notices` 汇总各步警告与未达标的目标 |
| B 第二实现忽略目标 | Python 的 solve 0.7.0、lstsq 0.6.0、roots 0.6.0 不再公开 `target_relative_error`，solve 同时去掉同样被忽略的 `fallback`。新增测试：两个实现的每个工具，公开目标就要给出判断，否则拒绝该字段 |
| C 稳定性结论不一致 | lsim 0.8.0、impulse 0.5.0、ctrb_obsv 0.5.0 接入 P9.1 的精确证明 |
| D 零适用检查 | E-11：没有任何一项适用时 claim 为 `unchecked`。只有 dcgain（0.5.2）会出现这种情况。CP-3：任一失败检查没有保护范围时保护整个结果 |
| E 文字与排序 | E-13 按字节序排序并由一致性运行器核对；E-2 写明失败优先；UN-1 适用于后续版本；FS-5 写明 `newton_step_small` 已蕴含 E-11b 的残差界，不另设检查 |
| F 覆盖率 | 不单独立项，改到哪个算子补哪个 |

## A · 组合执行

12 阶 Hilbert 矩阵求逆再取范数，实际相对误差约 7.1e-6。

| 目标 | 修订前 | 修订后 |
|---|---|---|
| 1e-8 | 执行两步，`verified` | 第 1 步后停止，`accuracy_violated` |
| 1e-3 | 执行两步，`verified` | 不变 |
| 未给 | `verified`，顶层看不到病态警告 | 执行与 claim 不变，`notices` 列出 `W.NUMERICAL.ILL_CONDITIONED` |
| 129 阶单位矩阵，1e-8（超尺寸，未决） | `verified` | 执行，`unchecked` |

`notices` 由各步信封导出，不进入 `chain`。没有给出目标的计划，执行与 claim 不受 CP-8 影响。

## C · 6,000 个临界系统

沿用 P9.1 的系统和精确真值。样本刻意贴近稳定边界，不能用来估计日常错误率。

| 算子 | 样本 | 修订前误判 | 修订后误判 |
|---|---:|---:|---:|
| lsim | 6,000 | 398（误报稳定 229，误报不稳定 169） | 0 |
| impulse | 6,000 | 398（同上） | 0 |
| ctrb_obsv（请求 Gramian） | 6,000 | 169，另有 2,696 次报错 | 0，另有 2,467 次报错 |

- 修订前 lsim 与 impulse 各有 116 个离散系统误报稳定而没有任何警告。
- lsim 与 impulse 的采样结果 6,000 题全部逐位不变。
- ctrb_obsv 减少的 229 次报错都是不稳定系统，现在返回空 Gramian 与原因。其余 2,467 次是稳定系统离边界太近，Lyapunov 方程数值奇异，行为未改。
- 169 个稳定而浮点极点落在另一侧的系统，Gramian 仍为空，理由改为"存在但无法可靠计算"。

证明有工作预算（128 阶、150 万单位），MIMO 传递函数不支持。未证明时 lsim 与 impulse 保留浮点判断并注明，ctrb_obsv 把 `/gramians` 标为不可依赖。因此较大系统的 Gramian 会从 `verified` 变为 `unverified`，数值不变。impulse 的自动网格改为与 step 相同的规则：未证明或贴近边界时缺省窗口为 10 秒或 100 个采样周期。

## 历史收据

重放 2,815 条 golden 请求和 354 条示例请求：状态、错误码与 `output_hash` 全部相同，claim 只有 dcgain 的 11 条由 `verified` 变为 `unchecked`，另有 26 条仅 `unreliable` 的顺序改变。

- 单次收据的 request、result 指纹不含 evidence，排序不影响它们。升版的四个算子，旧收据按既有规则返回 `request_mismatch`。
- 组合计划的 `chain` 含 evidence 与 effective_claim。引用了上述步骤的旧 `expected_chain` 会返回 `chain_mismatch`，需要重新执行后记录。

## 没有做

- 没有给普通单次调用加拦截：超标仍由 `accuracy_assessment` 告知，claim 的含义不变。
- 闭环算子的 NQ-2 保护带保持独立。
- fsolve 的残差界由推导得出，未改实现。
