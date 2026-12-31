# 精度目标的适用范围与复用建议

105 个算子中有 7 个接受 `target_relative_error`（[§4.6](../spec-v0.4.md)）：`solve`、`lstsq`、`inv`、`eig`、`svd`、`roots`，以及 P9 接入的 `control.lti.poles_zeros`（仅 `/poles`）。P8 的 994/1,008 只描述前 6 个算子在一套已知题上的明确判断比例，**不是全库覆盖率**。

本页根据各算子的输出定义与源码作初步归类。它是待作者决定的建议，不是规范条款，除已接入的 7 个算子外都没有实现或验证。

## 能否接入，看三个条件

1. **真值由存储的输入唯一确定**，不依赖迭代起点、网格或未说明的约定。
2. **能用有限次精确运算证明**：有理运算，或像特征值那样可以精确计数。
3. **有合适的度量**：指定字段、范数或匹配方式，并写明零参考值的规则。

三态判断、预算、位宽估算和 `recheck` 记录都可以复用。参考对象、度量和零值规则必须逐个算子定义，并配独立参考验证。

## 归类

| 类别 | 算子 | 说明 |
|---|---|---|
| 已接入 | `solve` `lstsq` `inv` `eig` `svd` `roots`，`control.lti.poles_zeros` 的 `poles`（SISO tf 与 ss） | 见各自 profile |
| 甲 · 现有证明基本可直接用 | `linalg.decomp.schur` 的 `values` | 与 `eig` 同一参考，按多重集匹配 |
| 甲 | `linalg.subspace.rank`、`linalg.subspace.basis` 的 `s` | 与 `svd` 同一参考；秩本身可用 LM-9 的阈值计数核验 |
| 乙 · 需先定义参考对象 | `linalg.matrix.pinv` | 截断改变秩时，原矩阵伪逆与截断伪逆不同，须像 LM-7 与 LM-9 那样分开 |
| 乙 | `stats.regression.regress`、`fitlm` 的 `b`，`fit.poly.polyfit` 的 `p` | 可归结为精确最小二乘，但要先定缺失行、秩亏列、截距和中心化的约定 |
| 乙 | `control.math.lyap` | 是线性方程组，展开后未知量为 n²，预算只容得下很小的 n |
| 乙 | `linalg.matrix.cond` | p = 1、∞ 可由精确逆得到；p = 2 是两个奇异值之比，须另作区间比较 |
| 丙 · 有理运算即可得真值 | `det` `polyval` `conv` `deconv` `xcorr` `trapz` `gradient` `norm`（1、∞）`cov` `mean` 等 | 无需谱证明，但多数已有误差界或补偿求和，先确认有实际需求 |
| 丁 · 不适合此机制 | 积分、ODE、PDE、优化、非线性求根、`expm`、`logm`、FFT、滤波器设计、Riccati、分布函数、BMD | 真值含超越函数、离散化或迭代极限，有限次有理运算得不到。继续用各自的误差估计与后置条件 |

`poles_zeros` 中需另行处理的部分：状态空间的 `zeros` 是不变零点，属广义特征值问题；`zpk` 的极点直接来自输入；MIMO tf 的极点取决于实现。这三种都没有接入。`lqr`、`place` 等返回的闭环极点依赖先算出的 K，参考对象应是哪一个 K 须先说清，也不列入甲类。

## P9.1 后续

[严格稳定性复核](../reports/p9-stability.md)已在 poles_zeros 0.6.0 完成。[P9.2](../reports/p92-step.md) 将同一证明接入 step 和 stepinfo，保留闭环算子的 NQ-2 语义。[P10.2](../reports/p102-fixes.md) 再接入 lsim、impulse 和 ctrb_obsv。

## P9 时的方案比较（历史）

`poles_zeros` 的极点已在 [P9](../reports/p9-poles.md) 完成，复用成本低，冻结题中误判 0。但它暴露了一个更值得先处理的问题：**极点全部达标时，`stable` 仍可能是错的，而且没有任何提示。**

因此建议先不再扩展精度目标，改为处理稳定性判断：

- **甲方案 · 余量警告**：最靠近边界的极点，其余量与已知误差或舍入水平相当时发警告，并把 `/stable` 标为不可依赖。改动小，但阈值需要约定。
- **乙方案 · 精确判定**：对存储的分母或特征多项式作精确 Routh–Hurwitz（离散用 Jury 或 Schur–Cohn）计数，直接证明稳定、不稳定或在边界上。沿用现有整数运算与预算，超预算时退回甲方案。
- 返回 `stable` 或 `closed_loop_stable` 的其他算子（如 `margin`、`nyquist`、`loopsens`、`stepinfo`）是否有同样问题，需要先排查。

即使作了精确判定，余量在 1e-16 量级的系统在工程上仍不应视为稳定，警告应保留。

`schur.values` 与 `rank.s` 改动更小，但调用方已能用 `eig`、`svd` 得到同样的证明，收益较低。
