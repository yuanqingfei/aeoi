# 开放问题

[返回规范 §12.1](../spec-v0.4.md#sec-12-1) · [开发路线](v1.md) · [已解决问题](../CHANGELOG.md)

编号沿用原编号，缺号表示已移出。问题中的历史方案不构成新增协议要求。

## 数据、单位与传输

### Q1

~~大数组传输~~（v0.2 已定义 b64 与 file:// 引用）；剩余：网络引用（HTTP/对象存储）的 SSRF 防护与凭据模型，以及基于 resource link 的大输出。

### Q2

**单位的深度**：v0.6.1 已支持 LQR 和 step 逐通道声明，以及 BMD 和 PDEPE 的物理尺度。后续应覆盖哪些算子？表达式的量纲推导需要哪些限制？

### Q7

**会话/对象句柄**：是否允许"创建系统对象、返回句柄、后续按句柄调用"？会破坏纯函数性。v0.3.6 的结论（K-6）：句柄就是完整的系统 JSON，绑定层保证不改写它；服务端对象 id 仍不引入。

### Q11

**稀疏 vs 稠密的哈希等价**（新）：是否应让同一矩阵的稀疏/稠密表示 `input_hash` 相同？代价是哈希大型稀疏矩阵时需要逻辑稠密化。

## 数值判断与可信度

### Q4

~~相位分支约定~~（v0.2 已用 `branch_center_deg` + numpy 一致的 unwrap 规则定义）；剩余：MATLAB `bode` 的分支选择与此是否一致，需 MATLAB golden 验证。

### Q5

**κ 缩放的容差**：v0.2 给出了 `lqr` 的 cond(S) 缩放与"自报估计 × 10"两种规则；v0.3 增加了根（Wilkinson κ）、系数（Π(1+|λ|)）、DC 增益、离散化的缩放（V-6）。实测误差都远低于缩放后的容差，说明这些界偏保守；其合理性还需 MATLAB golden 与更大规模、更病态的用例标定。

### Q6

**组合调用的可信度传播**　v0.6.0 的[§4.4](../spec-v0.4.md#sec-4-4)已定义显式计算计划、字段保护、限定范围的独立复核和来源重放。LQR 到闭环阶跃响应已通过独立对照。v0.6.1 支持在 BMD 剂量换算时同步缩放条件置信界。如何从上游误差估计推导非线性下游结果的定量误差界仍待解决。

### Q12

**（v0.3 新）参考实现自身的约定是否应成为规范**：例如 python-control 不报告恰在 Nyquist 频率的相位交越、离散 SM 用局部优化。v0.3 为了 parity 采用了相同约定并写明（D-6、V-10），但数学上更完整的定义可能不同；待 MATLAB golden 对照后再决定。

### Q13

v0.5.7 已按 E-12 收紧 test_points 并审计现有声明。恒等式检查点数量与系统阶次的关系仍待规定。

### Q14

**（v0.4 新）两种范数并存**：`parity.yaml` 的 `compare` 用相对 Frobenius 范数，4.3 R-5 的 `verify` 用 ‖·‖∞（近零字段另有下限）。一致性套件沿用前者（9.4 CF-6）。是否统一？统一会改变已发布 `verify` 的判定，需要重跑已有测试。

### Q30

**（v0.4.19 新，PY-15）用估计常数写成的“先验界”**：FT-6 把 c = 10 的估计归为 `bound_kind = a_priori`，强于实际（对 Bluestein 与混合基没有证明）。可选：改为 `a_posteriori_heuristic`，或给出有证明的常数。

### Q33

**（v0.4.31 新，care / dare / kalman；v0.4.34 原 (a) 已解决：lqr、dlqr、lyap 补上残差后置条件，见 E-11b）**：(a) 权重不定的 DARE 在辛矩阵束有单位圆特征值时，参考实现报 `E.NUMERICAL.NO_CONVERGENCE`（`retryable: false`）而不是 `E.DOMAIN.SYMPLECTIC_UNIT_CIRCLE_EIG`（DR-3），直接检验需要广义特征值；CARE 的不定情形也只能部分区分“解不存在”与数值失败（AR-3）；(b) 广义（descriptor，E ≠ I）Riccati 方程、MATLAB `icare` 的 G 项（R 不定的 H∞ 形式）、量测含过程噪声直通的 Kalman（H ≠ 0）与时变 Kalman 不在本版本范围内；(c) 第二实现（`conformance/impls/python_scipy/`）在 v0.4.42 / 第五轮已覆盖 care、dare、kalman（及 lstsq、quadprog、nyquist）；(d) X-4c 的跨算子一致性还没有机械检查（例如由 lqr 的 golden 请求派生 care 请求，比较两者的成败与解）。

### Q34

**（v0.4.32 新）频率响应在零点附近的警告不统一**：`signal.design.freqz`（FZ-3、FZ-4）把分子、分母的误差界分开，分子的界 ≥ 1/2 就发 `W.NUMERICAL.ZERO_ON_GRID`；`control.lti.bode`（BD-4、BD-5）只有合并的界，ZERO_ON_GRID 只在响应恰为 0 时发，数值上为零（例如 e^{jπ} 不精确）的点得到的是 NEAR_POLE 或什么都没有。是否把 bode 改成 freqz 的做法（会改变已有的 golden 警告集合）留待以后。

### Q36

**（v0.4.42 新，PY-105）稳定边界带宽不统一**：`control.lti.nyquist` 的 NQ-2（以及 v0.4.36 起 margin / loopsens 经 `freq_pipeline::strictly_stable` 共用的）边界带是 τ = 1e-8；step 等其它 LTI 路径与第二实现里已有的 `aeoi_lti.asymptotically_stable` 用的是 100u ≈ 1.11e-14。落在 (100u, 1e-8] 内的根，两个算子会对「是否严格稳定 / 是否在边界上」给出不同结论。是否把所有 LTI 稳定判据统一到 NQ-2 的 τ（会改变已有 step / 其它 golden 的稳定判定），还是写明各算子使用各自条款的带宽，留待以后决定。

### Q37

**（v0.4.45 新）展开相位的比较约定**：bode（BD-6）、freqz（ZP-*）与 hilbert（HB-4）都按“相邻点 atan2 之差折到 (−π, π]”展开相位。差值在舍入范围内接近 ±π 时，两个正确的实现可能各折到一边，展开结果从该点起差 2π。hilbert 的 profile 已写明按模 2π 比较（补零段的包络很小、相位旋转快，golden 里实际遇到）；bode 与 freqz 的一致性规则仍按绝对值比较，只是 golden 避开了这种点。是否在核心规范里统一规定“展开相位一律按模 2π 比较，另查每步 |Δφ| ≤ π”，留待以后决定。

## 实现、绑定与合规

### Q3

**时滞系统**：`InputDelay`/`OutputDelay`/内部时滞的表示与 Padé 近似策略未定义。

### Q8

**MATLAB 版本漂移**：建议凭证中锁定参考版本，并做版本间 diff 报告。

### Q9

**许可合规**：MATLAB 许可条款对"用输出做对比测试"本身是否有限制，需要法务确认。

### Q10

**Agent 可用性评估**：建立一组 Agent 回归任务（故意给错输入，测自我修复成功率）。

### Q16

**（v0.4 新）`method_policy` 的细节**：~~`prefer` 是否保留~~ 已决定去掉（3.14 MS-5），以后若有“偏好但不强制”的需求再加，届时要同时定义回退顺序与收据里的回显。仍待定：字段名；`constraints` 还需要哪些键（例如对 `bound_kind` 的要求）；`METHOD_UNAVAILABLE` 归 `VALIDATION` 还是 `DOMAIN`；`receipt.alternatives` 是否要求 `backend` 与 `algorithm` 必填。

### Q17

**（v0.4 新）内核级接入的接口**：数值内核如何挂到宿主（输入输出是否限于数值数组加元数据、错误如何跨 ABI 表达、内存归属、收据由哪一层生成）。需要先对照 `aeoi-core` 现有的 `validate`/`execute` 分层（8.2）再设计；它不是 8.3 的 `aeoi-capi`。

### Q18

**（v0.4 新）宿主策略的表达与注入**：3.14 MS-10 规定了合并语义，但宿主策略从哪里来（配置文件、MCP 客户端、会话参数）、如何审计，属于绑定层设计，尚未写。参考实现的 `Bridge::with_method_policy` 只提供合并这一步，策略的来源（目前只能由嵌入方在代码里设置）、持久化与审计都没有设计。

## 第二实现反馈

### Q28

**（v0.4.19 新，第二实现发现）尚未规定的细节**：见 `conformance/impls/python_scipy/SPEC_FINDINGS.md`。未处理的有：未配置 data root 时拒绝 `ref` 的码（PY-5，参考实现用 `REF_FORBIDDEN` / `REF_UNSUPPORTED`）；缺必填字段时违规 path 指向哪里（PY-6）；各 `DOMAIN` 码的 `retryable`（PY-8）；dry-run 信封的 `status` 等字段（PY-9）；manifest 的 `bound_kind: none` 与收据 `none_reported` 的关系（PY-10）；一般语法错误给不出补丁时 EX-6 与 X-5 的冲突（PY-13）；`variable`/`params` 的名字错误该填哪个 path 与 position（PY-14）。

### Q31

**（v0.4.21 新，第二实现第二轮）尚未规定的细节**：bode、step、convert、roots 的 profile 与 3.1/3.10 已按第二轮发现改写（BD-1 – BD-8、ST-1 – ST-9、CV-1 – CV-8、T-5、R-6、R-8、R-9、CF-7，处理表见 `SPEC_FINDINGS.md`）。仍未处理的有：零 DC 增益与稳定性用算出的值、不设容差（ST-5，PY-39/40：确定但不与尺度无关，X-4a 要求的阈值留待以后）；R-7 的 `normalize = false` 对 ss→tf 无意义（PY-43 后半）；roots 的 golden 目录名不符合 V-3（PY-65，与 PY-30 同类，等统一迁移 golden 时处理）。

### Q32

**（v0.4.25 新，第二实现第三轮）尚未处理的细节**：校验顺序只定为 SHOULD（R-2a，PY-66）；秩不明确的判定依赖实现的舍入（RK-3 允许多报，PY-70），是否改用与实现无关的判据（例如按 SV-5 的残差放宽区间下沿）留待以后；第二实现内部有两份 QR（第一轮 linsolve 与本轮 qr），对第二实现而言不满足 RI-1，暂不处理。
