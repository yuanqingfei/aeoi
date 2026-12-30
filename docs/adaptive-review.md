# 24 阶以上的精确复核 / Adaptive exact review

Rust 参考实现对六个算子采用以下确定性策略。没有精度目标时不作解的精度判断，求解器的秩保护仍生效。24 以内保持原路径。以下扩展不会修改浮点结果、警告、用户阈值和可靠性标记。

The reference implementation keeps the original path through size 24. Accuracy checks are opt-in. Rank guards also apply without an accuracy target. Review never replaces the floating-point result, warning, user cutoff or guard.

唯一的例外是 `linalg.system.solve` 的显式选项 `fallback = exact`（[LS-10](../profiles/10.19-linsolve.md)）：QR 秩检查停止后，同一套精确消元用来**产生**候选解。此时尚无 x，位宽只计 A、b 和 1，且 24 以内也计算预算，因为小矩阵的指数范围极大时消元同样昂贵。消元中逐行检查超时。

The one exception is the explicit `fallback = exact` option of `linalg.system.solve` (LS-10). After a QR rank stop the same elimination produces the candidate. The bit span then covers A, b and 1 only, and the budget applies below size 24 too, since a huge exponent range makes small systems expensive. The deadline is polled per row.

## 低成本证据 / Inexpensive certificates

- 仅需判断秩时，最多扫描 8192 个元素。对超过 24 的轴删除零向量，以首个非零元素作精确有理归一化，保留每组相同行向量或列向量的一个代表。保留轴仍超过 24 时放弃此路径；否则对剩余子矩阵精确消元。删除的向量不改变秩。满秩仍按原形状判断。已有精确法方程秩时直接复用。
- For rank-only review, scan at most 8192 entries. On oversized axes remove zeros and keep one representative per exact proportionality class using rational normalization. Certify the reduced minor only if both dimensions fit 24. Compare with the original maximum rank. Reuse exact normal-equation rank when already known.
- 对 25–64 阶逆矩阵，令 R=I−AX，r=‖R‖₁。若 r<1，AX 可逆，因而 A 可逆。由 A⁻¹−X=A⁻¹R 可得相对误差 e≤r，又有 ‖X‖₁≥(1−r)‖A⁻¹‖₁ 和 r≤‖A‖₁‖A⁻¹−X‖₁，因此 e≥r(1−r)/(‖A‖₁‖X‖₁)。用整数清分母及精确有理数比较，上界≤目标判达标，下界>目标判超标。其余情形转预算判断。显示的两个端点均经过舍入，不用于判定。
- For inverses of order 25–64, compute the residual exactly. When r<1 the inverse exists and the inequalities above bound the relative error. Compare rational endpoints before rounding. If neither endpoint decides, consider budgeted elimination.

## 扩展预算 / Admission policy

设 m、n、k 为行数、列数和右端数，d=min(m,n)，p 为有效多项式次数。任何相关维度或次数超过 128 时，常规扩展直接返回 dimension_limit 或 degree_limit。此上限不限制上面的结构秩证明。

Let m, n and k denote rows, columns and right-hand sides, d=min(m,n), p the effective degree. General expansion stops above 128 on any relevant axis. Structural rank reduction has its own bound.

|复核 / Check|基础工作量 / Base units|
|---|---:|
|inv|2n³|
|solve, lstsq|n(n+k)(m+2n)|
|独立秩 / rank only|mnd|
|eig|d⁴|
|svd|d⁴+mnd|
|roots|24p³|

对存储的输入系数、右端和待核验的解或谱值（含实部、虚部）以及常数 1，取所有非零二进制位从最低到最高的跨度 b，含两端。目标值不参与。基础工作量乘 ceil(b/128)²，超过 1,500,000 时以 work_budget 保留未决。精度判断的 review_budget 记录估算、跨度和上限。通过准入仍需原数学证明成功。此计数用于限制工作量，不预测毫秒数或保证截止时间。

Take the inclusive bit span b across set bits of coefficients, RHS, candidate values (including real and imaginary parts) and 1, excluding the target. Multiply the base units by ceil(b/128)². Above 1,500,000 units abstain with work_budget. Accuracy assessments expose the estimate, bit span and limits in review_budget. Admission still requires a successful proof. Work units are deterministic proxies, not time guarantees.
