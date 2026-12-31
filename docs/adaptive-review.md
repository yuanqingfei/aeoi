# 24 阶以上的精确复核 / Adaptive exact review

Rust 参考实现对七个算子采用以下确定性策略。没有精度目标时不作解的精度判断，求解器的秩保护仍生效。24 以内保持原路径。以下扩展不会修改浮点结果、警告、用户阈值和可靠性标记。

The reference implementation keeps the original path through size 24. Accuracy checks are opt-in. Rank guards also apply without an accuracy target. Review never replaces the floating-point result, warning, user cutoff or guard.

唯一的例外是 `linalg.system.solve` 的显式选项 `fallback = exact`（[LS-10](../profiles/10.19-linsolve.md)）：QR 秩检查停止后，同一套精确消元用来**产生**候选解。此时尚无 x，位宽只计 A、b 和 1，且 24 以内也计算预算，因为小矩阵的指数范围极大时消元同样昂贵。消元中逐行检查超时。

The one exception is the explicit `fallback = exact` option of `linalg.system.solve` (LS-10). After a QR rank stop the same elimination produces the candidate. The bit span then covers A, b and 1 only, and the budget applies below size 24 too, since a huge exponent range makes small systems expensive. The deadline is polled per row.

`control.lti.poles_zeros` 的 `/poles`（[PZ-1](../profiles/10.05-poles_zeros.md)）直接调用 roots（SISO tf 分母）或 eig（ss 的 A）的复核，下文相应的工作量、上限和证书名原样适用。

For `/poles` of `control.lti.poles_zeros` (PZ-1), reuse the roots review on a SISO denominator or the eig review on A. The work estimates, limits and certificate names below apply unchanged.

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
|inv|2n³，分块时 / for direct sums 2n² + 2Σb³|
|solve, lstsq|n(n+k)(m+2n)，宽矩阵 lstsq 另见下文 / see below for wide lstsq|
|独立秩 / rank only|mnd|
|eig|d⁴|
|svd|d⁴+mnd|
|roots|24p³|

对存储的输入系数、右端和待核验的解或谱值（含实部、虚部）以及常数 1，取所有非零二进制位从最低到最高的跨度 b，含两端。目标值不参与。基础工作量乘 ceil(b/128)²，超过 1,500,000 时以 work_budget 保留未决。精度判断的 review_budget 记录估算、跨度和上限。通过准入仍需原数学证明成功。此计数用于限制工作量，不预测毫秒数或保证截止时间。

Take the inclusive bit span b across set bits of coefficients, RHS, candidate values (including real and imaginary parts) and 1, excluding the target. Multiply the base units by ceil(b/128)². Above 1,500,000 units abstain with work_budget. Accuracy assessments expose the estimate, bit span and limits in review_budget. Admission still requires a successful proof. Work units are deterministic proxies, not time guarantees.

## 最小范数解与阈值 / Minimum-norm solution and cutoff

lstsq 从 0.10.0 起，按原矩阵精确最小范数解核验返回值。宽矩阵 m<n 复用行空间消元，取原估算与 mn(m+k)+5m²(m+k)+nk 中较小者，再乘原位宽因子。后者覆盖形成 AAᵀ、投影到 Aᵀ 的值域、可能不相容时的附加法方程、两次消元及输出比较。solve 保持原规则。

From lstsq 0.10.0, check against the original minimum-norm minimizer. For m<n, reuse row-space elimination and take the smaller of the previous estimate and mn(m+k)+5m²(m+k)+nk before applying the bit multiplier. This accounts for AAᵀ, projection, possible inconsistent-RHS normal equations, two eliminations and output comparison. The solve policy is unchanged.

LM-9 独立预算按 d⁴+mnd 计费，位宽包含 A 和实际 tol，所有尺寸均检查预算。对清分母整数矩阵 D·A，取较小的 Gram 矩阵。用其特征多项式在 (D·tol)² 处的精确根计数，得到高于和等于阈值的奇异值个数。默认阈值使用求解时的存储值。两项复核可各自未决，不得互相替代。

LM-9 separately charges d⁴+mnd at every size with bit span over A and the actual cutoff. For integer-scaled D·A, count roots of the smaller Gram characteristic polynomial at and above (D·tol)², separating equality. Use the stored solver cutoff even for a default. Either review may abstain independently.

## 逆矩阵分块复核 / Block inverse review

25–64 阶仍优先尝试残差界。需精确消元时，25–128 阶对 A 的非零图求连通分量，只要 Aᵢⱼ 或 Aⱼᵢ 非零就连接 i 和 j。与 eig 复用同一分块逻辑，inv 无须对称。单块沿用原路径。多块时按实际块大小 b 计费，2n² 覆盖结构识别和返回值扫描，位宽仍计完整 A、X 和 1。

Orders 25–64 retain the residual test first. For exact elimination at orders 25–128, connect i and j if either direction in A is nonzero. Share component detection with eig without requiring symmetry. Keep the dense path for one component. Otherwise charge by block size b plus 2n² for detection and candidate scanning. The bit span covers all of A, X and 1.

每块用原无分数消元得到逆 B/d。对块内第 j 列，真值列和为 Σᵢ|Bᵢⱼ|/|d|，误差列和为 Σᵢ|dXᵢⱼ−Bᵢⱼ|/|d| 加上该列块外所有 |Xᵢⱼ|。分别在全矩阵上取最大误差列和及最大真值列和，再以精确有理数比较比值和目标。两列可以分属不同块。

Reuse fraction-free elimination to obtain B/d per block. For each column, divide the absolute numerator sum by |d| for the reference norm contribution. Divide the absolute sum of dX−B inside the block by |d| and add all off-block absolute candidate entries for the error contribution. Take the two global maxima independently before comparing their ratio to the target using exact arithmetic.

## 谱与根的结构证明 / Structured certificates for spectra and roots

仅当常规 eig 或 roots 估算超过工作量上限时才考虑下列替代估算。仍用相同的 128 上限、位宽乘数和 1,500,000 单位预算。准入后仍须证明，证据不足保留未决。结构从实际输入识别。

These alternative estimates apply only when the ordinary eig or roots estimate exceeds the work limit. The same size cap, bit multiplier and work ceiling apply. Discover structure from the actual input and abstain if the proof fails.

**eig · tridiagonal_sturm** 输入必须逐项对称且三条对角线以外全零。基础估算为 16n²（至多 2n 个端点，每个至多 n 步），与分块估算取较小者。对统一放大的整数矩阵及同尺度端点 u/q（q > 0），按零耦合分链，各链从 D₋₁ = 0、D₀ = 1 开始，令 Dₖ = (qaₖₖ − u)Dₖ₋₁ − (qaₖ,ₖ₋₁)²Dₖ₋₂，首步省略第二项。去掉零项后的变号数为严格小于端点的个数。链内零项的两邻项异号，末项为零则该链恰有一个特征值等于端点。各链求和，按下述全局序位检验。

For exactly symmetric tridiagonal inputs, compare the base estimate 16n² (up to 2n endpoints and n steps each) with the block estimate and use the cheaper path. For the scaled integer matrix A and correspondingly scaled endpoint u/q with positive q, split at zero couplings. Compute the leading determinants of qA − uI by the recurrence above, starting at 1. Ignoring zeros, sign changes count strictly smaller eigenvalues. Internal zeros have opposite-sign neighbours. Each chain ending in zero contributes one equality. Sum across chains before testing global ranks.

**eig** 对精确对称的 n 阶矩阵，以非零元素连接行列下标，求无向连通分量。至少两块时，基础工作量为 n² + Σ[b⁴ + 2n(b+1)²]，b 为各块大小。同步置换不改变特征值。分块特征多项式的实根按重数并集即全谱。对每个排序候选值允许区间的两端点，分别将各块严格小于、等于该点的根数相加，用全局序位检验。不得按返回次序将候选值分给块。

For an exactly symmetric matrix, form connected components of the nonzero graph. For two or more blocks of orders b charge n² + Σ[b⁴ + 2n(b+1)²]. Simultaneous permutation preserves the spectrum. Add strict and equality counts over the real-rooted factors at each interval endpoint before testing global order statistics, including repeated and interleaved eigenvalues.

**roots** 对次数 n、非零系数 s ≤ 4 的多项式，基础工作量为 24n²s。先核对并剥离零根。对非零返回值 z 展开 P(z(1+w))，常数项 C = Σaₖzᵏ，一次项系数 D = Σkaₖzᵏ。若 nr ≤ 1/2，则在 |w|=r 上高阶项总模长 ≤ Br²，其中 B = Σk(k−1)|aₖzᵏ|₁，复数的 1 范数为实虚部绝对值之和。从二次项开始的二项式上界按比率至多 1/2 递减。常数和一次项用整数平方根取模长向外界。

For degree n with s ≤ 4 nonzero coefficients charge 24n²s. After checking and stripping zeros, expand P(z(1+w)) around each nonzero candidate z. Compute C and D exactly as above. At nr ≤ 1/2, consecutive binomial majorants from the quadratic term onward decrease by at least a factor of two. Bound the tail by Br² using the complex 1-norm, and bound |C| and |D| outwards with integer square roots.

外半径 r=t/(1−t) 覆盖所有可能匹配，满足上面的半径限制且 |C| > |D|r + Br² 时由 Rouché 定理排除匹配。内半径取 min(t/(1+t),1/(2n))。若 |D|r > |C| + Br²，内盘恰含一根。每个内盘均成功且在原坐标中两两分离才判达标。t=0 时直接检查互异的精确单根。

Every possible match lies within relative radius t/(1−t). When eligible, strict constant dominance there disproves matching. At radius min(t/(1+t),1/(2n)), strict linear dominance gives one root by Rouché. Require all inner disks to be disjoint in the original coordinates. At zero tolerance require distinct exact simple roots for this acceptance path.

**roots · quartic_power_disks** 仅当 s = 5 且指数恰为 0、k、2k、3k、4k 时，P(z) = Q(zᵏ)，Q 为四次式。基础工作量为 48n²。先用二进制幂求 zᵏ，再由它组合四个非常数项。C、D 和 B 仍用原指数 k、2k、3k、4k 计算，因此上述判据、半径限制和分离要求都不变，也不假定 Q 的四个根互异或模长不同。每个返回根用自身坐标的公分母求值，两边同乘 2 的幂不影响严格不等式；比较圆盘间距时还原到全体根的公共尺度。只要多出一个非零系数或间距不等，就不走此路径。

48 是工作量估值，不是运算次数的推导。依据是共享 zᵏ 后每根只需约 2log₂k + 5 次复数大整数乘法，少于按 s = 5 逐项求幂。[实测](../reports/p83-rings.md)中每单位耗时低于 24n²s 路径，但它仍不预测毫秒数。

Only when s = 5 with exponents exactly 0, k, 2k, 3k and 4k, P(z) = Q(zᵏ) for a quartic Q. Charge 48n². Compute zᵏ once by binary powering and combine it for the four nonconstant terms. C, D and B keep the original exponents, so the criteria, radius cap and separation test above are unchanged, and nothing is assumed about the roots of Q being distinct. Evaluate each candidate on its own dyadic denominator, which scales both sides of every strict inequality by the same power of two. Restore the common scale before comparing disks. Any extra nonzero coefficient or unequal spacing disables this path. The factor 48 is an estimate supported by measurement, not a derived operation count or a time guarantee.

## 根簇细化 / Cluster refinement

对 [RT-9](../profiles/10.34-roots.md) 原有检查后仍未决的请求，另以 64p³ 为基础工作量，按上文位宽因子和同一上限决定是否允许追加证明。该检查也用于 24 次以内，超出预算时保留原有未决结论。已扩展次数的请求可先做紧模长界检查。根簇证明在每个不同的非零返回值以及满足 |Im z| ≤ t|Re z| 的共轭对中点尝试至多 5 个外盘和 9 个内盘。外盘从 t|c|/(1−t) 的向上界开始倍增，内盘从 t|c|/(1+t) 的向下界开始减半。无递归或无限重试。

After the original RT-9 checks abstain, an additional 64p³ estimate uses the same bit-span multiplier and work ceiling at every degree. If denied, retain the original abstention. Per distinct nonzero candidate and eligible conjugate midpoint, try at most five doubling outer radii and nine halving inner radii. Use outward modulus bounds and strict comparisons for root counts. This is a separate bounded stage within the review.
