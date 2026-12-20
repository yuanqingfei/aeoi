# 目标范围与 BMD 设计记录

以下保留选型时的背景与备选方案。当前行为以[第 10 章](../spec-v0.4.md#sec-10)及 [BMD 契约](../profiles/10.97-bmd.md)为准，后续计划见[开发路线](v1.md)。

## 目标范围

本项目的目标是覆盖工程计算中最常用的约 100 个 MATLAB 函数（作者决定，v0.4.11）。逐元素运算、绘图、文件读写、字符串和数据结构不在其中，它们不需要 AEOI 的信任信息。清单是作者与 Claude 的判断，不是统计结果。2026-12-13 复查清单时发现漏了 pca 等常用函数：作者决定加入 13 个，目标由 102 个变为 115 个；2026-12-15 又把 griddata、ode15s、bvp4c、pdepe 四个大项推迟到 v0.5 之后，目标变为 111 个。其中 8 个是新算子（pca、分布函数、ttest、广义特征值 eig(A, B)、sqrtm / logm、residue、intlinprog、ellip），5 个是已有算子的选项（TG-1：skewness / kurtosis / mode、periodogram、initial、makima、fft2）。另有 10 个中等常用的函数（kmeans、anova1、movmean、medfilt1、sgolayfilt、tfestimate、lsqnonneg、H2 / H∞ 范数、interpn、integral3）留到 v0.5 之后再评估。随机算法（ga、particleswarm）、系统辨识、大规模稀疏方法与符号计算不收。v0.5 在 111 个全部完成后发布。

**v0.5 之后（作者 2026-12-15 记录）**

- **v0.5 发布后**：已完成 griddata（二维散点）和 ode15s（刚性显式形式 ODE）。bvp4c 采用三阶段 Lobatto 配置，pdepe 采用有限体积并复用 ode15s 的刚性内核。当前共覆盖 115 项。历史发布范围保持 111 项。

**候选：剂量-反应 / BMD**（不在 v0.5 的 111 个目标内；**v0.5.3 已实现**，见 10.97）

- **剂量-反应建模与基准剂量（BMD）**，建议做成一个领域算子（暂名 `stats.doseresponse.bmd`），不拆成单个模型。
  - 来源：毒理学与组学的 BMD 分析（EPA BMDS、NTP 流程；fastbmdR 是一个 R 实现，github.com/jessica-ewald/fastbmdR，MIT）。
  - 候选模型：Exp2、Exp3、Exp4、Exp5、Poly2、Lin、Power、Hill。单个模型的拟合用现有的 `fit.nonlinear.lsqcurvefit` 已经能做；这个算子的价值在整条流程：拟合全部候选模型、lack-of-fit 检验、按 AIC 选模型、按 BMR 定义求 BMD，并用 profile likelihood 求 BMDL / BMDU。
  - 不放进 v0.5 目标的原因：这是领域专用模型，MATLAB 核心里没有对应函数；拆成 8 个算子粒度不对。
  - 适合 AEOI 的原因：收敛与否、区间宽度、BMD 是否超出剂量范围、候选模型之间的差距，都直接影响监管结论，正是收据和后置条件要表达的东西。
  - 实现要点（2026-12-15 读 fastbmdR 源码时记下）：
    - golden 按 EPA BMDS 3.x 的定义；fastbmdR 只作交叉核对（它在初值、约束、lack-of-fit 检验上各有自己的选择）。2026-12-18 查证：BMDS 3.x / pybmds 在本机装不起来，因此 golden 是独立的 Python/SciPy 复算，不是 BMDS 实际输出；取得 BMDS 输出后补对照。
    - 复用 lsqnonlin / lsqcurvefit 内核（RI-1）。
    - 把 fastbmdR 里静默吞掉的失败都变成明确的警告或错误码：初值不可算、拟合不收敛、BMD 无正根，以及用 9999 表示失败的做法。
    - 不要把 AIC 先舍入再比较。
    - 各模型的 lack-of-fit 检验要统一口径。
    - 把 BMR 的定义（对照均值 ± k·SD、模型值、分位数）回显在结果里（O-1）。
  - **前置条件（v0.5.1 / v0.5.2 已完成）**：给 `optim.lsq.lsqnonlin` 与 `fit.nonlinear.lsqcurvefit` 加边界约束 `lb` / `ub`；内核 `kernels::lsq` 加投影 Levenberg–Marquardt + 活动集、Marquardt 列缩放、`x0`/`p0` 越界投影、`lambda` 乘子与投影 KKT 后置条件。
  - **v0.5.3 已完成**：`stats.doseresponse.bmd`（10.97）——连续终点 8 个 BMDS 受限单调模型、正态等方差 MLE、LOF χ²、全参数 AIC 选模、BMDS + fastbmdR 两套 BMR、BMD 正根、单侧 profile likelihood BMDL/BMDU；复用 `kernels::lsq`，新增共享内核 `kernels::bmd`（第 44 个内核）。**BMDS 3.x / pybmds 在本机装不起来**：golden 是独立 Python/SciPy 复算，不是 BMDS 实际输出，已在 10.97 / parity 如实写明；取得 BMDS 输出后应补对照。fastbmdR 只作 BMR 约定与源码交叉核对。
  - 其他内核已具备：F / t / χ² 分布（`kernels::dist`）、求根（`bracket`）、线性回归（`kernels::linreg`）、表达式语言；另新增共享内核 `kernels::bmd`（8 个受限模型的拟合 / LOF / AIC / BMD 根 / profile likelihood）。BMD 与推迟的 ode15s、pdepe、bvp4c、griddata 没有共用的内核，它们带不带进 v0.5 不影响 BMD。
