# AEOI — AI Engineering Operator Interface

[中文规范](spec-v0.4.md) · [English specification](spec-v0.4.en.md) · [算子契约索引](spec-v0.4.md#sec-10) · [规范可验证性](reports/verification.md) · [v1.0 开发路线](roadmap/v1.md) · [维护状态](#maintenance)

> **维护状态（2026-12-22 起）**：v0.7.0 之后本项目转入维护，不再主动增加算子。用于正式结论之前，请先看[已知限制](#maintenance)。
>
> **Maintenance mode**: no new operators are planned after v0.7.0. Bug reports are welcome. Read the [known limitations](#maintenance) before relying on results for formal decisions.

AEOI 是面向 AI Agent 的工程计算接口规范（当前草案 v0.8.0，已发布 v0.7.0，线协议 `aeoi/0.4`），叠加在 MCP 之上；仓库里同时有它的 Rust 参考实现，以一个 MCP stdio 服务器提供。

让 AI 做工程计算，难点不在"算出一个数"，而在于知道这个数能不能信。AEOI 的每个算子除了返回结果，还要说明：

- **可信度**：容差类、后验误差估计、条件数、后置条件检查；哪些结果字段不可依赖，会逐一标出。
- **出错了怎么办**：结构化错误码，附带 JSON Patch 形式的修复建议；会改变物理含义的修复，标明要先问用户。
- **能否复核**：结果收据记下方法、前提、误差界和两层指纹，任何人都可以重放验证。
- **约定**：归一化、轴顺序、分支、缺省值，一律写死在规范里并在结果中回显，不靠模型去猜。

例如对 13 阶 Hilbert 矩阵求逆（`examples/linalg.matrix.inv/request.ill.json`），AEOI 照样返回 X，同时给出以下信息：

```jsonc
"status": "ok_with_warnings",
"warnings": [
  { "code": "W.NUMERICAL.ILL_CONDITIONED",
    "message": "A 接近奇异：rcond = 1.130e-18 < ε（κ₁ = 8.848e17）。逆矩阵的相对误差可能达到 κ₁·η ≈ 7.7e0，结果可能没有有效数字。" },
  { "code": "W.EVIDENCE.POSTCONDITION_FAILED",
    "details": { "failed": ["forward_error_below_one"], "unreliable": ["/X"] } }
],
"trust": { "residual": { "backward_error": 8.7e-18 }, "condition": { "kappa1": 8.8e17 },
           "error_estimate": { "X_rel_forward_1": 7.7 }, "accuracy_grade": "B" },
"receipt": { "method": { "id": "aeoi:inv:lu-refine" }, "evidence": { "claim": "unverified" } }
```

也就是说：这是一个后向稳定的计算（残差 8.7e-18），但矩阵病态到结果里很可能没有一位有效数字，所以 X 被明确标为不可依赖。

## 进度

[108 道新题的配对实验](reports/accuracy-108.md)中，DeepSeek Flash 加入 MCP 前置摘要后三态遵循次数由 91 次增至 108 次，复核请求由 20 次增至 32 次。两组都没有误采纳超标结果。

[核心协议 §4.6](spec-v0.4.md#sec-4-6) 定义可选的三态精度判断。通过 §8.6 协商 `target_relative_error` 和 `accuracy_assessment`，再查具体算子的输入 schema。读取 `trust.error_estimate.accuracy_assessment` 的字段范围、结论、证据和建议动作。达标时还要检查其余守卫，超标时拒绝该用途，证据不足时请求独立复核。

七个支持精度目标的算子在 24 阶以上支持[自适应精确复核](docs/adaptive-review.md)。预算依据维度、算子和输入位宽确定。

[roots 求根示例](examples/fit.poly.roots/request.accuracy.json)展示可选的 `target_relative_error`。对 1 至 24 次多项式，目标小于 1 时可按重数逐根复核。读取 [返回示例](examples/fit.poly.roots/response.accuracy.json) 的 `trust.error_estimate.accuracy_assessment.verdict`，并保留根簇警告和包含半径。详见 [RT-9](profiles/10.34-roots.md)。

[eig](examples/linalg.decomp.eig/request.accuracy.json) 和 [svd](examples/linalg.decomp.svd/request.accuracy.json) 也支持 `target_relative_error`。按重数匹配每个谱值，判断范围仅限 `/values` 和 `/s`。向量、重构和秩仍需单独检查。超出复核预算、目标不小于 1 或不能确认匹配时，返回 `inconclusive`。见 [EG-8](profiles/10.22-eig.md)、[SV-8](profiles/10.23-svd.md) 和 [配对实验](eval/reliability/README.md)。

解线性方程和最小二乘问题也可给出 `target_relative_error`。查看 [solve 示例](examples/linalg.system.solve/request.accuracy.json) 和 [lstsq 示例](examples/linalg.system.lstsq/request.accuracy.json)。解的精度目标与截断秩阈值 `tol` 分开设置。行数、列数、右端数均不超过 24 时可精确复核，数值秩不明确时自动复核精确秩，截断改变秩时仍需另行验证。详见 [LS-8](profiles/10.19-linsolve.md) 和 [LM-7](profiles/10.58-lstsq.md)。

求逆时可指定 `target_relative_error`，例如 [请求](examples/linalg.matrix.inv/request.accuracy.json) 和 [返回](examples/linalg.matrix.inv/response.accuracy.json)。检查 `trust.error_estimate.accuracy_assessment.verdict`。至多 24 阶时对存储值做精确有理数复核，`satisfied` 表示达到目标，`violated` 表示超标，`inconclusive` 表示需另行验证。保留原有警告和不可依赖标记。详见 [IV-7](profiles/10.35-inv.md)。

v0.5.0 于 2026-12-16 发布，覆盖下表的 111 项。发布后新增连续剂量反应算子 `stats.doseresponse.bmd`，随后分批实现推迟的工程计算目标。

| 类别 | 目标 | 已覆盖 |
|---|---|---|
| 控制 | 36 | 36 |
| 线性代数 | 17 | 17 |
| 信号 | 18 | 18 |
| 多项式、插值、拟合 | 10 | 10 |
| 微积分与 ODE | 7 | 7 |
| 非线性方程与优化 | 11 | 11 |
| 统计 | 12 | 12 |
| 合计 | 111 | 111（100%） |

**发布后新增的四项**（v0.7.0 共覆盖 115 项）

| 功能 | 调用方式 | 可运行的请求 |
|---|---|---|
| [二维散点插值](profiles/10.98-griddata.md) | `interp.scattered.griddata`，linear 或 nearest | [griddata](examples/interp.scattered.griddata/request.json) |
| [刚性初值问题](profiles/10.18-ode.md) | `ode.ivp.solve`，指定 `method="ode15s"` | [ode15s](examples/ode.ivp.solve/request.ode15s.json) |
| [两点边值问题](profiles/10.99-bvp.md) | `ode.bvp.solve`，给出网格与初猜 | [bvp4c](examples/ode.bvp.solve/request.json) |
| [一维标量抛物型方程](profiles/10.100-pdepe.md) | `pde.parabolic.pdepe`，定值或通量边界 | [pdepe](examples/pde.parabolic.pdepe/request.json) |

v0.5.0 的 111 个函数由 101 个 AEOI 算子提供（几个 MATLAB 函数可以是同一个算子的选项，例如 `dlyap` 就是 `lyap` 的 `type = "discrete"`，`initial` 就是 `lsim` 的零输入选项）：

- 控制（31 个）：`control.lti.{convert, step, impulse, lsim, bode, nyquist, poles_zeros, dcgain, c2d, d2c, minreal, pade, series, parallel, feedback, stepinfo, balreal, nichols}`、`control.analysis.{margin, ctrb_obsv, loopsens, rlocus}`、`control.design.{lqr, dlqr, place, pid, pidtune, kalman}`、`control.math.{lyap, care, dare}`
- 线性代数（19 个）：`linalg.system.{solve, lstsq}`、`linalg.func.{expm, sqrtm, logm}`、`linalg.matrix.{inv, det, pinv, norm, cond}`、`linalg.subspace.{rank, basis}`、`linalg.decomp.{lu, qr, chol, eig, svd, schur, geig}`
- 信号（17 个）：`signal.spectral.{fft, pwelch, xcorr, spectrogram, hilbert}`、`signal.design.{butter, cheby1, cheby2, ellip, freqz, fir1}`、`signal.filter.{filter, filtfilt, conv}`、`signal.measure.findpeaks`、`signal.rate.{resample, decimate}`
- 多项式、插值与拟合（9 个）：`interp.grid.{interp1, spline, interp2}`、`fit.poly.{polyfit, polyval, roots, residue, deconv}`、`fit.nonlinear.lsqcurvefit`
- 微积分与 ODE（5 个）：`ode.ivp.solve`（ode45、ode23）、`calculus.quadrature.{integral, integral2, trapz}`、`calculus.diff.gradient`
- 非线性方程与优化（11 个）：`nonlinear.root.fzero`、`nonlinear.system.fsolve`、`optim.linear.{linprog, intlinprog}`、`optim.quadratic.quadprog`、`optim.local.{fmincon, fminsearch, fminunc}`、`optim.scalar.fminbnd`、`optim.lsq.{lsqnonlin, lsqlin}`
- 统计（9 个）：`stats.describe.{moments, quantile, cov, histcounts}`、`stats.regression.{regress, fitlm}`、`stats.distribution.eval`、`stats.test.ttest`、`stats.multivariate.pca`

清单、每个函数依赖的共享内核和依赖层都在 `roadmap/targets.py` 里，由它生成 [`roadmap/layers.md`](roadmap/layers.md) 和依赖图 [`roadmap/deps.md`](roadmap/deps.md)（按类别分 7 张图）。

## 安装与使用

**最新正式发布是 [v0.7.0](https://github.com/yuanqingfei/aeoi/releases/tag/v0.7.0)（2026-12-21），覆盖 115 项、105 个算子（含 BMD）、45 个内核，并带[能力协商](spec-v0.4.md#sec-8-6)与[第三方 SDK](sdk/python/README.md)**（上一个是 v0.5.0，101 个算子）。线协议标识仍是 `aeoi/0.4`：v0.4 以来的新增都是可选的（§9.2 G-7）。

- **Claude Desktop（macOS、Windows）**：从 Releases 下载 `aeoi.mcpb`，双击安装。双击没反应时，在 设置 → 桌面应用（Desktop app）→ Extensions 旁的"管理" → 高级设置 → 安装扩展（Install Extension…）里选中它；也可以直接把文件拖进窗口。注意不是"插件"页。
- **任何 MCP 客户端**（Claude Code、Cursor、VS Code 等）：下载对应平台的压缩包，把 `aeoi-mcp` 登记为 stdio 服务器，例如 `claude mcp add aeoi -- /path/to/aeoi-mcp`；Cursor、VS Code 在各自的 MCP 配置里写 `{"command": "/path/to/aeoi-mcp"}`。也已登记在官方 MCP 注册表（`io.github.yuanqingfei/aeoi`）。
- **浏览器版，不用安装**：https://yuanqingfei.me/aeoi/ 。全部算子编译成 WebAssembly 在页面里运行；可以用自己的 Gemini / OpenRouter key 对话，也可以用"直接计算"模式输入 MATLAB 语句（`inv(A)`、`[V, D] = eig(A)`、`ttest(x, 5)` 等），不经过模型。
- **绑定层验证**。v0.6.2 新增 [CF-12 独立套件](conformance/binding/README.md)，离线检查工具声明、选组、引文、补丁、长数组、策略和回合限制。真实模型评测单独运行。
- **单位与不确定度**。v0.6.1 起支持 BMD、PDEPE、LQR 和 step。可从 [BMD 单次请求](examples/stats.doseresponse.bmd/request.units.json) 或[剂量换算计划](examples/stats.doseresponse.bmd/compose.units.json)开始。后者把第一步的 BMD 从 `mg/kg` 换成 `ug/kg`，作为第二步的一个剂量。查看 `trust.uncertainty` 时，请区分所选模型的单侧置信界和候选模型之间的差异，详见[规范 §4.5](spec-v0.4.md#sec-4-5)。
- **多步计算**。v0.6.0 起可用 MCP 工具 `aeoi_compose`、CLI `aeoi-call compose` 或 WASM 函数 `compose(plan_json)` 执行同一份计划。把 [LQR → 阶跃响应](examples/control.design.lqr/compose.step.json) 的 JSON 作为参数，读取 `steps[1].envelope.result.y`，先检查顶层 `effective_claim` 和汇总各步警告的 `notices`。步骤带 `target_relative_error` 且证明超标时，计划在下一步使用前停止。把返回的 `chain` 放到原计划的 `expected_chain` 再执行即可核对重放。详见[规范 §4.4](spec-v0.4.md#sec-4-4)。网页对话层没有自动把分开的调用合并为计划。
- **从源码构建**：

  ```
  cd rust
  cargo build --release -p aeoi-mcp -p aeoi-ops
  ./target/release/aeoi-mcp                                              # MCP stdio 服务器
  ./target/release/aeoi-call linalg.matrix.inv ../examples/linalg.matrix.inv/request.ill.json   # 不经过 LLM，直接输出结果信封
  ./target/release/aeoi-call compose ../examples/control.design.lqr/compose.step.json
  ./target/release/aeoi-call compose ../examples/stats.doseresponse.bmd/compose.units.json
  ./target/release/aeoi-call verify linalg.matrix.inv ../examples/linalg.matrix.inv/request.ill.json ../examples/linalg.matrix.inv/response.ill.json   # 重放收据
  ```

同一请求在各平台上的结果逐位相同（规范 2.1 M-7a）：数学库编入二进制，矩阵乘法固定用通用内核，发布流水线会在五个平台上比较全部 golden 用例的结果哈希。

## 怎么保证算得对

- **参考值**：golden 用例共 2818 个。`golden/python-control/` 的参考值来自 python-control / numpy / scipy / mpmath（`fit.poly.residue` 与 `deconv` 用已知分解 + 60 位高精度和精确有理数；`control.lti.balreal` 用有序 Schur + Lyapunov + Cholesky/SVD，小规模稳定块再用 60 位 mpmath 的 Kronecker Lyapunov 解交叉核对；`control.lti.minreal` 用 numpy SVD Kalman 分解 + 根匹配；`control.lti.d2c` 用 scipy `cont2discrete` 构造已知连续系统的离散输入；`control.analysis.rlocus` 用 numpy 求 `den + k·num` 的根；`signal.rate.decimate` 用 scipy `cheby1` + `sosfiltfilt(padlen=24)`；`signal.design.ellip` 用 scipy `ellip` 的 z/p/k 与原型比值 `1/√m` 导出的阻带边缘；`control.lti.nichols` 用 numpy 求 G(jω) 并按 bode 的展开规则算相位；`control.lti.lsim` 的 initial 用例用 scipy 零输入响应并与 python-control 交叉核对；有界 lsq 用例用已知的边界极小点，scipy `least_squares(method='trf')` 只作 V-11 对照；缩放回归用例 `r = (1e6(x−3), 1e-6(y+2))` 的真值是 (3, −2)；BMD 的 23 个 golden 是独立的 Python/SciPy 对 BMDS 连续定义的复算，不是 BMDS 实际输出；lsq 的 9 个 scale_invariance 用例把残差 / ydata 乘 1e±3 到 1e±9 并断言解不变（v0.5.3 收敛尺度修正，见 10.97 与 10.61 LN-4）），`golden/mpmath/` 收录高精度参考、精确有理数和独立数值求解器对照。**参考值都不是 MATLAB 算的**；约定按 MATLAB 的文档定，还没在 MATLAB 里实跑核对（`matlab/` 下有待运行的脚本）。
- **一致性套件**（`conformance/`，规范 9.4）：只经 MCP 驱动被测实现，容差来自套件，不来自实现自报的值。参考实现的验证结果见 [一致性套件](conformance/README.md)。有覆盖 30 个算子的 Python 第二实现，还有两百多种代理变异，用来证明规则抓得住错误。
- **第三方 SDK**（`sdk/python/`，v0.7.0）：别人要写一个符合规范的实现时，manifest、信封、收据、结构化错误、哈希与[能力协商](spec-v0.4.md#sec-8-6)都在这里，数值部分留给实现者自己。带最小算子与数值算子两个示例，产出的 manifest 与信封用仓库的 schema 校验。
- **共享内核**：所有算子的数值计算都调用 `aeoi-core::kernels` 里的 45 个已有共享内核与求解流程（LU / QR / Cholesky、SVD、实 / 复 Schur、广义 Schur（QZ）、FFT、Riccati、自适应积分、Runge–Kutta、BFGS、分支定界（MILP）、椭圆函数、BMD 拟合 / profile likelihood 等）。一个算子用到另一个算子的计算时，调用同一段代码（规范 11.5）。Delaunay 几何判定使用任意精度整数，超越函数使用编入的 Rust `libm`。
- **CI**：每次推送都检查生成文件与唯一来源一致，并跑全部 Rust 测试、一致性套件、变异测试，以及浏览器版与原生版的逐位比较。

## 仓库内容

| 路径 | 内容 |
|---|---|
| [English](spec-v0.4.en.md) | English core specification and operator index. Edit [both source editions together](docs/spec-editing.md). |
| `spec-v0.4.md` | 核心协议（约定、manifest、类型、信封与收据、错误、可复现性、凭证、绑定、治理与一致性），由 `spec-src.md` 经 `scripts/build_spec.py` 生成。v0.1 – v0.3 见 tag [`v0.4.9`](https://github.com/yuanqingfei/aeoi/tree/v0.4.9) |
| `profiles/` | 算子契约（规范第 10 章，规范性），每个算子一个文件 |
| `docs/reference-impl.md` | 参考实现说明（结构、内核复用、绑定、评测） |
| `docs/testbench.md` | LLM 端到端测试台、命令行评测、设计任务评测、浏览器版 |
| `examples/` | 每个算子一个目录：manifest、输入输出 schema（由 `scripts/write_manifests.py` 生成）、示例请求与响应、`parity.yaml` |
| `golden/`、`scripts/golden/` | 参考用例及其生成脚本 |
| `conformance/` | 一致性套件与 Python 第二实现，见 `conformance/README.md` |
| `sdk/python/` | 第三方 Python SDK 与两个算子示例，见 `sdk/python/README.md` |
| `roadmap/` | 目标函数与内核的清单、依赖层、依赖图 |
| `rust/` | cargo workspace：`aeoi-core`（信封、校验、收据、共享内核）、`aeoi-libm`、`aeoi-control`、`aeoi-numeric`、`aeoi-ops`（注册表与 `aeoi-call`）、`aeoi-mcp`、`aeoi-bridge` / `aeoi-web`（测试台）、`aeoi-wasm`（浏览器版） |
| `schemas/` | JSON Schema（common / manifest / envelope / error） |
| `eval/`、`reports/` | LLM 评测题库；parity、一致性、评测报告 |
| `CHANGELOG.md` | 每个版本的起因、改动与结果 |

## LLM 测试台

`aeoi-web` 是一个本地网页：云端 LLM（默认 Gemini，也支持 OpenRouter、Groq、Ollama、OpenAI 兼容端点）通过函数调用使用 AEOI 算子。左侧是对话，右侧是调用轨迹：选了哪个工具、请求、响应、可信度信息、收据，并附自动画图。具体功能：

- 回答里的公式用 KaTeX 排版，矩阵按 MATLAB 的 `format short` / `format long` 显示；
- 工具结果直接来自算子，单独列出，不经模型转述；
- 按问题的关键词只声明需要的那一类工具，节省 token；
- 支持命令行批量评测和设计任务评测。

运行：`cd rust && cargo run --release -p aeoi-web`，再打开 http://127.0.0.1:8787/ 。API key 只放环境变量，不要写进仓库。完整说明见 [`docs/testbench.md`](docs/testbench.md)。

<a id="maintenance"></a>
## 维护状态与已知限制

v0.7.0 之后，项目转入维护。

- **会处理**：计算结果错误、可信度误报（结果不可信却没有标出）、安全问题、安装或构建失败，以及规范中的错误和歧义。
- **暂不计划**：新算子、新的规范机制。v1.0 冻结评审等有真实用户或第三方实现的反馈后再定，清单见 [v1.0 开发路线](roadmap/v1.md)。
- **兼容性**：只有消息结构出现不兼容改动时，线协议标识 `aeoi/0.4` 才会升级（规范 9.2 G-7）。v1.0 之前，规范条款仍可能修改。
- **报告问题**：请提交 [GitHub Issue](https://github.com/yuanqingfei/aeoi/issues)，附上算子名与版本、完整请求、返回的信封（含 `receipt`），以及你认为正确的值和依据。

使用前请了解这些限制：

- **没有与 MATLAB 实跑比对**。约定按 MATLAB 文档确定，参考值来自 python-control、numpy、scipy 和 mpmath。
- **BMD 没有与 EPA BMDS 的实际输出比对**。参考值是按 BMDS 定义独立复算的。补上对照之前，不要把 `stats.doseresponse.bmd` 用于正式的风险评估结论。
- **多数规范要求没有自动检查**。502 条强制要求中，88 条有自动检查，412 条登记为人工核验（不代表已经通过），2 条有缺口，见[规范可验证性](reports/verification.md)。
- **9 个算子没有数值一致性规则**。105 个算子中有 96 个（91.4%）有规则，其余名单见[一致性套件](conformance/README.md)。
- **独立性有限**。第二实现只覆盖 30 个算子，且与 SDK 一样出自本项目，目前没有已知的第三方实现。
- **`verified` 不是数学证明**。它表示声明的数值检查已通过；请同时查看警告和 `receipt.evidence.unreliable`。

## 参与开发

- 给 AI agent（及人）的入口：[`AGENTS.md`](AGENTS.md)。里面有必须遵守的规则和完整的验证步骤。
- 当前状态、作者的决定、待办与教训：[`HANDOFF.md`](HANDOFF.md)。
- 加新算子的流程：`.claude/skills/aeoi-operator-workflow/SKILL.md`。

与独立的纯 Rust 实现 [tpt-control](https://github.com/tpt-solutions/tpt-control) 的交叉验证见 `reports/parity-tpt-control.md`。

## 许可（License）

- 代码（`rust/`、`pages/`、`tools/`、Python 脚本、schemas、examples、golden 数据）：**MIT OR Apache-2.0** 双许可，任选其一——见 [`LICENSE-MIT`](LICENSE-MIT)（Copyright (c) 2026 Qingfei Yuan）与 [`LICENSE-APACHE`](LICENSE-APACHE)。
- 规范与文档（`spec-src.md`、`spec-v*.md`、`profiles/`、`docs/`、`CHANGELOG.md`、`reports/*.md`、本 README 的文字部分）：**CC-BY-4.0**，见 [`LICENSE-CC-BY-4.0`](LICENSE-CC-BY-4.0)。
- 除非另行明确声明，你有意提交给本项目的贡献按上述同样条款许可（Apache-2.0 第 5 条）。
- 第三方组件（内置的 Plotly.js basic 与 KaTeX，MIT；编译进二进制的 Rust crate；参考数据来源）见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。
