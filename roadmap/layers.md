v0.5 的目标共 111 个 MATLAB 函数，已覆盖 111 个（100%），由 101 个 AEOI 算子提供。另有 4 个（griddata、ode15s、bvp4c、pdepe）推迟到 v0.5 之后（作者 2026-12-15），仍列在清单里，不计入上面的数。共享内核 44 个：已有 41，待从算子中抽出 0，待新写 0，推迟 3。层号 = 1 + 依赖中最大的层号（无依赖为 0）；由 `roadmap/targets.py` 生成，改清单只改那个文件。

**共享内核**

| 层 | 内核 | 状态 | 依赖 | 内容 |
|---|---|---|---|---|
| 0 | `bracket` | 已有 | — | kernels::bracket：Brent zeroin（fminbnd 时加 Brent 极小） |
| 0 | `delaunay` | v0.5 之后 | — | 二维 Delaunay 三角剖分（稳健谓词） |
| 0 | `diff` | 已有 | — | kernels::diff：MATLAB gradient 的差分公式（两端单侧、内部中心），规定 f64 运算次序（v0.4.43） |
| 0 | `filter` | 已有 | — | kernels::filter：直接 II 转置型、SOS 级联、稳态初值与奇延拓（filtfilt）；MATLAB resample 的滤波器、对齐与多相求和（v0.4.54） |
| 0 | `libm` | 已有 | — | aeoi-libm：C 数学符号转给编入的 Rust libm |
| 0 | `peaks` | 已有 | — | kernels::peaks：局部极大（MATLAB 平顶规则）、单调栈 O(n) 求 prominence 基点、半高/半 prominence 宽度插值、最小距离筛选（v0.4.43） |
| 0 | `qz` | 已有 | — | 广义 Schur（QZ）：eig(A, B)，含无穷与不定特征值（EISPACK qzhes/qzit/qzval/qzvec，v0.4.57）；自包含移植：与 schur 同属 Francis 型迭代，但变换须同时作用于 A、B，不能复用（v0.4.58 复核改依赖） |
| 0 | `rk` | 已有 | — | kernels::rk：通用显式 Runge–Kutta 驱动（Butcher 表参数化）；Dormand–Prince 5(4)（同 scipy RK45）与 Bogacki–Shampine 3(2)（同 scipy RK23，v0.4.47）、稠密输出、刚性检测 |
| 0 | `sum` | 已有 | — | kernels::sum：TwoSum、TwoProduct、Dot2、Neumaier 补偿求和 |
| 1 | `conv` | 已有 | `sum` | kernels::conv：直接卷积与互相关，每个元素一次 Dot2 点积、规定求和次序，带 Ogita–Rump–Oishi 误差界（v0.4.44） |
| 1 | `dense` | 已有 | `sum` | kernels::dense：LU、QR、Cholesky、范数、1-范数逆估计、双倍精度残差 |
| 1 | `dist` | 已有 | `bracket` | kernels::dist：正则化不完全 Beta、t / F 分布尾概率与 t 分位数（v0.4.50） |
| 1 | `ellipfn` | 已有 | `libm` | kernels::ellipfn：AGM 完全椭圆积分 K(m)/K'(m)、theta 级数 Jacobi sn/cn/dn、阶数方程与逆 sc（ellip 原型，v0.4.66） |
| 1 | `expr` | 已有 | `libm` | aeoi-numeric::expr：表达式求值与自动微分 |
| 1 | `fft` | 已有 | `libm` | kernels::fft：基 2 / 混合基 / Bluestein |
| 1 | `quad` | 已有 | `sum` | kernels::quad：GK(7,15)、全局自适应二分、MATLAB integral 的变量替换 |
| 1 | `stats` | 已有 | `sum` | kernels::stats：补偿均值 / 两遍补偿方差（走 kernels::sum）、排序、MATLAB 缺省 type 5 分位数；协方差（Dot2）与相关系数、直方图等宽边界与归箱（v0.4.46） |
| 1 | `window` | 已有 | `libm` | kernels::window：rectangular / hann / hamming / blackman / bartlett，symmetric 与 periodic（Q4 C）；sinc、Bessel I0、Kaiser 窗（v0.4.54） |
| 2 | `cdense` | 已有 | `dense` | kernels::cdense：复数 LU、复数奇异值、复数 QR |
| 2 | `expm` | 已有 | `dense` | linalg::expm：Padé 缩放平方 |
| 2 | `linreg` | 已有 | `dense` | kernels::linreg：列缩放 QR 最小二乘、秩检验、精化、hat 对角（polyfit 与 regress 共用，v0.4.50） |
| 2 | `lp` | 已有 | `dense` | kernels::lp：单纯形 |
| 2 | `newton` | 已有 | `dense` | kernels::newton：Powell dogleg 信赖域、后验 Newton 修正与 κ₁(J) |
| 2 | `quasi` | 已有 | `dense` | kernels::quasi：BFGS（逆 Hessian）+ 强 Wolfe 线搜索（v0.4.50） |
| 2 | `schur` | 已有 | `dense` | kernels::schur：Hessenberg + Francis 双位移 QR；复 Schur（rsf2csf、complex_schur，v0.4.55 从 eig 移入）；稳定 / 不稳定不变子空间（有序复 Schur + 实基，v0.4.62） |
| 2 | `spline` | 已有 | `dense` | kernels::spline：pchip / not-a-knot / clamped 斜率、dgtsv、PPoly 系数与导数、Keys 三次卷积（v0.4.48） |
| 2 | `svd` | 已有 | `dense` | kernels::svd：单边 Jacobi SVD |
| 3 | `bvp` | v0.5 之后 | `newton`, `dense` | 边值问题：三阶段 Lobatto 配置 |
| 3 | `eig` | 已有 | `schur`, `cdense` | kernels::eig：对称 Jacobi、一般特征向量（复 Schur 来自 kernels::schur） |
| 3 | `logm` | 已有 | `schur`, `expm` | kernels::logm：矩阵平方根（Schur + Björck–Hammarling）与矩阵对数（逆缩放平方 + Padé），逆残差用 expm（v0.4.55） |
| 3 | `lsq` | 已有 | `dense`, `svd` | kernels::lsq：Levenberg–Marquardt（每步薄 SVD 走 kernels::svd）；有界投影 LM + 活动集、Marquardt 列缩放（v0.5.1 / v0.5.2）；lsqnonlin / lsqcurvefit / bmd 共用 |
| 3 | `milp` | 已有 | `lp` | kernels::milp：分支定界（复用 kernels::lp；根 LP 无界时用目标 0 的可行性分支定界区分无界/不可行，v0.4.59） |
| 3 | `qp` | 已有 | `lp`, `dense` | kernels::qp：有效集 QP |
| 3 | `stiff` | v0.5 之后 | `newton`, `dense` | 刚性 ODE：NDF / BDF，带 Jacobian 复用 |
| 4 | `bmd` | 已有 | `lsq`, `bracket`, `dist` | kernels::bmd：8 个 BMDS 连续受限模型、正态等方差 MLE、LOF χ²、AIC、BMD 根与 profile-likelihood BMDL/BMDU（v0.5.3，领域内核，不计入 v0.5 的 111 个目标） |
| 4 | `lyap` | 已有 | `eig`, `cdense`, `sum` | sysalg：Bartels–Stewart Lyapunov / Stein，双倍精度残差精化 |
| 4 | `poly` | 已有 | `eig`, `sum` | aeoi-core::poly：Horner 与补偿 Horner、乘法、求导、友矩阵求根、包含半径；长除法与部分分式（residue、deconv，v0.4.60） |
| 5 | `iir` | 已有 | `poly`, `ellipfn` | kernels::iir：Butterworth、切比雪夫 I/II 与椭圆原型、频率变换、双线性变换、zpk→tf/sos、设计流程 |
| 5 | `lti` | 已有 | `poly`, `eig`, `dense` | aeoi-core lti/sysalg：tf/ss/zpk 表示与互转、不变零点 |
| 5 | `riccati` | 已有 | `schur`, `svd`, `lyap`, `eig`, `sum` | kernels::riccati：CARE 符号函数 + Newton–Kleinman（Dot2 补偿残差），DARE 的 SDA + Newton–Hewer（每步一个 Stein 方程，用 lyap） |
| 6 | `arepipe` | 已有 | `riccati`, `eig`, `cdense`, `dense` | aeoi-control::riccati_pipeline：LQ/Riccati 输入校验、消去交叉项、存在性检验（PBH、虚轴/单位圆）、调用 riccati、残差判定（E-11b）与 trust；lqr、dlqr、care、dare、kalman 共用（v0.4.34 从 lqr.rs / dlqr.rs 抽出） |
| 6 | `freqresp` | 已有 | `lti`, `cdense` | kernels::freqresp：jω / e^{jωT} 求值、Horner 误差界、zpk、预解式、相位约定；DC 增益（D-2，v0.4.36 从 poles_zeros 移入，poles_zeros、step、dcgain 共用） |
| 6 | `timeresp` | 已有 | `lti`, `expm` | kernels::timeresp：零阶/一阶保持离散化（增广 expm）与递推 |
| 7 | `frpipe` | 已有 | `freqresp`, `lti`, `poly` | aeoi-control::freq_pipeline：频点校验（BD-1）、频率响应求值与误差估计（BD-2/3/5）、SISO tf 化、闭环根与边界带稳定判定（NQ-2）；bode、nyquist、margin、loopsens 共用（v0.4.36 从 bode.rs / margin.rs 抽出） |

**目标函数**（同一层内的先后以后按 MATLAB 使用频率排）

| 层 | 类别 | MATLAB | AEOI 算子 | 状态 | 依赖 |
|---|---|---|---|---|---|
| 1 | 信号 | filter | `signal.filter.filter` | 已有 | `filter` |
| 1 | 信号 | filtfilt | `signal.filter.filtfilt` | 已有 | `filter` |
| 1 | 信号 | findpeaks | `signal.measure.findpeaks` | 已有 | `peaks` |
| 1 | 微积分与 ODE | trapz | `calculus.quadrature.trapz` | 已有 | `sum` |
| 1 | 微积分与 ODE | cumtrapz | `calculus.quadrature.trapz` | 已有 | `sum` |
| 1 | 微积分与 ODE | gradient | `calculus.diff.gradient` | 已有 | `diff` |
| 1 | 线性代数 | eig(A,B) | `linalg.decomp.geig` | 已有 | `qz` |
| 1 | 多项式、插值、拟合 | griddata | `interp.scattered.griddata` | v0.5 之后 | `delaunay` |
| 2 | 信号 | fft/ifft | `signal.spectral.fft` | 已有 | `fft` |
| 2 | 信号 | fft2/ifft2 | `signal.spectral.fft（二维）` | 已有 | `fft` |
| 2 | 信号 | conv | `signal.filter.conv` | 已有 | `conv`, `sum` |
| 2 | 信号 | xcorr | `signal.spectral.xcorr` | 已有 | `conv`, `sum` |
| 2 | 信号 | pwelch | `signal.spectral.pwelch` | 已有 | `window`, `fft` |
| 2 | 信号 | periodogram | `signal.spectral.pwelch（periodogram）` | 已有 | `window`, `fft` |
| 2 | 信号 | spectrogram | `signal.spectral.spectrogram` | 已有 | `window`, `fft` |
| 2 | 信号 | fir1 | `signal.design.fir1` | 已有 | `window` |
| 2 | 微积分与 ODE | ode45 | `ode.ivp.solve` | 已有 | `rk`, `expr` |
| 2 | 微积分与 ODE | ode23 | `ode.ivp.solve（method）` | 已有 | `rk`, `expr` |
| 2 | 微积分与 ODE | integral | `calculus.quadrature.integral` | 已有 | `quad`, `expr` |
| 2 | 微积分与 ODE | integral2 | `calculus.quadrature.integral2` | 已有 | `quad`, `expr` |
| 2 | 线性代数 | mldivide/linsolve | `linalg.system.solve` | 已有 | `dense` |
| 2 | 线性代数 | lu | `linalg.decomp.lu` | 已有 | `dense` |
| 2 | 线性代数 | qr | `linalg.decomp.qr` | 已有 | `dense` |
| 2 | 线性代数 | chol | `linalg.decomp.chol` | 已有 | `dense` |
| 2 | 线性代数 | inv | `linalg.matrix.inv` | 已有 | `dense` |
| 2 | 线性代数 | det | `linalg.matrix.det` | 已有 | `dense` |
| 2 | 统计 | mean | `stats.describe.moments` | 已有 | `stats` |
| 2 | 统计 | std/var | `stats.describe.moments` | 已有 | `stats` |
| 2 | 统计 | median | `stats.describe.quantile` | 已有 | `stats` |
| 2 | 统计 | quantile/prctile | `stats.describe.quantile` | 已有 | `stats` |
| 2 | 统计 | histcounts | `stats.describe.histcounts` | 已有 | `stats` |
| 2 | 统计 | normpdf/normcdf/norminv/tcdf/tinv/chi2cdf/fcdf | `stats.distribution.eval` | 已有 | `dist` |
| 2 | 统计 | ttest/ttest2 | `stats.test.ttest` | 已有 | `dist`, `stats` |
| 2 | 统计 | skewness/kurtosis/mode | `stats.describe.moments（skewness、kurtosis、mode）` | 已有 | `stats` |
| 2 | 非线性方程与优化 | fzero | `nonlinear.root.fzero` | 已有 | `bracket`, `expr` |
| 2 | 非线性方程与优化 | fminbnd | `optim.scalar.fminbnd` | 已有 | `bracket`, `expr` |
| 2 | 非线性方程与优化 | fminsearch | `optim.local.fminsearch` | 已有 | `expr` |
| 3 | 信号 | resample | `signal.rate.resample` | 已有 | **fir1**, `filter`, `window` |
| 3 | 多项式、插值、拟合 | polyfit | `fit.poly.polyfit` | 已有 | `linreg` |
| 3 | 多项式、插值、拟合 | interp1 | `interp.grid.interp1` | 已有 | `spline` |
| 3 | 多项式、插值、拟合 | makima | `interp.grid.interp1 / interp.grid.spline（makima）` | 已有 | `spline` |
| 3 | 多项式、插值、拟合 | spline/pchip | `interp.grid.spline` | 已有 | `spline` |
| 3 | 多项式、插值、拟合 | interp2 | `interp.grid.interp2` | 已有 | `spline` |
| 3 | 控制 | ctrb/obsv | `control.analysis.ctrb_obsv` | 已有 | `svd` |
| 3 | 线性代数 | svd | `linalg.decomp.svd` | 已有 | `svd` |
| 3 | 线性代数 | schur | `linalg.decomp.schur` | 已有 | `schur` |
| 3 | 线性代数 | norm/cond | `linalg.matrix.norm / linalg.matrix.cond` | 已有 | `svd`, `dense` |
| 3 | 线性代数 | rank | `linalg.subspace.rank` | 已有 | `svd` |
| 3 | 线性代数 | null/orth | `linalg.subspace.basis` | 已有 | `svd` |
| 3 | 线性代数 | pinv | `linalg.matrix.pinv` | 已有 | `svd` |
| 3 | 线性代数 | lsqminnorm | `linalg.system.lstsq` | 已有 | `dense`, `svd` |
| 3 | 线性代数 | expm | `linalg.func.expm` | 已有 | `expm` |
| 3 | 统计 | regress | `stats.regression.regress` | 已有 | `linreg`, `dist` |
| 3 | 统计 | pca | `stats.multivariate.pca` | 已有 | `svd`, `stats` |
| 3 | 统计 | fitlm | `stats.regression.fitlm` | 已有 | `linreg`, `dist`, `sum` |
| 3 | 非线性方程与优化 | fsolve | `nonlinear.system.fsolve` | 已有 | `newton`, `expr` |
| 3 | 非线性方程与优化 | fminunc | `optim.local.fminunc` | 已有 | `quasi`, `expr` |
| 3 | 非线性方程与优化 | linprog | `optim.linear.linprog` | 已有 | `lp` |
| 4 | 多项式、插值、拟合 | lsqcurvefit | `fit.nonlinear.lsqcurvefit` | 已有 | `lsq`, `expr` |
| 4 | 控制 | place | `control.design.place` | 已有 | `cdense`, `svd`, `eig` |
| 4 | 线性代数 | eig | `linalg.decomp.eig` | 已有 | `eig` |
| 4 | 线性代数 | sqrtm/logm | `linalg.func.sqrtm / linalg.func.logm` | 已有 | `logm` |
| 4 | 统计 | cov/corrcoef | `stats.describe.cov` | 已有 | `stats`, `sum`, `eig` |
| 4 | 非线性方程与优化 | fmincon | `optim.local.fmincon` | 已有 | `qp`, `expr` |
| 4 | 非线性方程与优化 | intlinprog | `optim.linear.intlinprog` | 已有 | `milp` |
| 4 | 非线性方程与优化 | quadprog | `optim.quadratic.quadprog` | 已有 | `qp` |
| 4 | 非线性方程与优化 | lsqnonlin | `optim.lsq.lsqnonlin` | 已有 | `lsq`, `expr` |
| 4 | 非线性方程与优化 | lsqlin | `optim.lsq.lsqlin` | 已有 | `qp`, `dense` |
| 4 | 微积分与 ODE | ode15s | `ode.ivp.solve（stiff）` | v0.5 之后 | `stiff`, `expr` |
| 4 | 微积分与 ODE | bvp4c | `ode.bvp.solve` | v0.5 之后 | `bvp`, `expr` |
| 4 | 微积分与 ODE | pdepe | `pde.parabolic.pdepe` | v0.5 之后 | `stiff` |
| 5 | 多项式、插值、拟合 | polyval | `fit.poly.polyval` | 已有 | `poly`, `sum` |
| 5 | 多项式、插值、拟合 | roots | `fit.poly.roots` | 已有 | `poly` |
| 5 | 多项式、插值、拟合 | residue | `fit.poly.residue` | 已有 | `poly` |
| 5 | 多项式、插值、拟合 | deconv | `fit.poly.deconv` | 已有 | `poly` |
| 5 | 控制 | balreal | `control.lti.balreal` | 已有 | `schur`, `lyap`, `svd`, `dense`, **ctrb/obsv** |
| 5 | 控制 | lyap | `control.math.lyap` | 已有 | `lyap` |
| 5 | 控制 | dlyap | `control.math.lyap（type=discrete）` | 已有 | `lyap` |
| 6 | 信号 | butter | `signal.design.butter` | 已有 | `iir` |
| 6 | 信号 | cheby1/cheby2 | `signal.design.cheby1 / signal.design.cheby2` | 已有 | `iir` |
| 6 | 信号 | ellip | `signal.design.ellip` | 已有 | `iir`, `ellipfn` |
| 6 | 信号 | decimate | `signal.rate.decimate` | 已有 | `iir`, **filtfilt** |
| 6 | 控制 | tf | `control.lti.convert` | 已有 | `lti` |
| 6 | 控制 | ss | `control.lti.convert` | 已有 | `lti` |
| 6 | 控制 | zpk | `control.lti.convert` | 已有 | `lti` |
| 6 | 控制 | rlocus | `control.analysis.rlocus` | 已有 | `poly`, `lti` |
| 6 | 控制 | zero | `control.lti.poles_zeros` | 已有 | `lti` |
| 6 | 控制 | feedback | `control.lti.feedback` | 已有 | `lti` |
| 6 | 控制 | series | `control.lti.series` | 已有 | `lti` |
| 6 | 控制 | parallel | `control.lti.parallel` | 已有 | `lti` |
| 6 | 控制 | c2d | `control.lti.c2d` | 已有 | `expm`, `lti` |
| 6 | 控制 | d2c | `control.lti.d2c` | 已有 | `logm`, `expm`, `dense`, `lti` |
| 6 | 控制 | pade | `control.lti.pade` | 已有 | `lti`, `dense` |
| 6 | 控制 | minreal | `control.lti.minreal` | 已有 | `lti`, `svd`, `poly`, **ctrb/obsv** |
| 6 | 控制 | pid | `control.design.pid` | 已有 | `lti` |
| 7 | 信号 | freqz | `signal.design.freqz` | 已有 | `poly`, `freqresp` |
| 7 | 信号 | hilbert | `signal.spectral.hilbert` | 已有 | `fft`, `freqresp` |
| 7 | 控制 | step | `control.lti.step` | 已有 | `timeresp`, `freqresp` |
| 7 | 控制 | impulse | `control.lti.impulse` | 已有 | `timeresp` |
| 7 | 控制 | lsim | `control.lti.lsim` | 已有 | `timeresp` |
| 7 | 控制 | initial | `control.lti.lsim（initial）` | 已有 | `timeresp` |
| 7 | 控制 | pole | `control.lti.poles_zeros` | 已有 | `lti`, `freqresp` |
| 7 | 控制 | dcgain | `control.lti.dcgain` | 已有 | `lti`, `freqresp` |
| 7 | 控制 | care/icare | `control.math.care` | 已有 | `arepipe` |
| 7 | 控制 | dare/idare | `control.math.dare` | 已有 | `arepipe` |
| 7 | 控制 | lqr | `control.design.lqr` | 已有 | `arepipe` |
| 7 | 控制 | dlqr | `control.design.dlqr` | 已有 | `arepipe` |
| 7 | 控制 | kalman/lqe | `control.design.kalman` | 已有 | `arepipe`, `dense` |
| 8 | 控制 | bode | `control.lti.bode` | 已有 | `freqresp`, `frpipe` |
| 8 | 控制 | nyquist | `control.lti.nyquist` | 已有 | `frpipe`, `poly` |
| 8 | 控制 | nichols | `control.lti.nichols` | 已有 | `freqresp`, `frpipe` |
| 8 | 控制 | margin | `control.analysis.margin` | 已有 | `freqresp`, `poly`, `frpipe` |
| 8 | 控制 | stepinfo | `control.lti.stepinfo` | 已有 | **step** |
| 9 | 控制 | pidtune | `control.design.pidtune` | 已有 | **margin**, **pid** |
| 9 | 控制 | loopsens | `control.analysis.loopsens` | 已有 | **feedback**, **margin**, **stepinfo**, `frpipe` |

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
