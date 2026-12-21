#!/usr/bin/env python3
"""Target operator list (spec 12.3) and its dependency graph.

Single source for: which ~100 MATLAB functions AEOI targets, which AEOI operator
covers each, which shared kernels (aeoi-core::kernels and friends) each one
needs, and in which order they get built (bottom-up by dependency layer).

Run:  python3 roadmap/targets.py      -> writes roadmap/layers.md, roadmap/summary.md, roadmap/deps.mmd (kernel graph) and
      roadmap/deps.md + roadmap/deps/*.mmd (one graph per category: done operators and what they call)
Fails (exit 1) on unknown dependencies, cycles, or a "done" item that depends
on a kernel that is not done.

Rule (spec 11.5 RI-1): an operator never re-implements another operator's
numerics; it depends on the kernel. Where today's code keeps a reusable piece
inside one operator, the kernel is listed with status "extract" and the
operator that holds it in `src`.
"""
import os, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------------------
# Kernels.  status: done | extract (exists inside an operator, must move to a
# kernel before a second user appears) | new | later (only needed by targets deferred past v0.5)
# (id, status, deps, where / what)
KERNELS = [
    ("libm",     "done",    [],                       "aeoi-libm：C 数学符号转给编入的 Rust libm"),
    ("sum",      "done",    [],                       "kernels::sum：TwoSum、TwoProduct、Dot2、Neumaier 补偿求和"),
    ("dense",    "done",    ["sum"],                  "kernels::dense：LU、QR、Cholesky、范数、1-范数逆估计、双倍精度残差"),
    ("cdense",   "done",    ["dense"],                "kernels::cdense：复数 LU、复数奇异值、复数 QR"),
    ("svd",      "done",    ["dense"],                "kernels::svd：单边 Jacobi SVD"),
    ("schur",    "done",    ["dense"],                "kernels::schur：Hessenberg + Francis 双位移 QR；复 Schur（rsf2csf、complex_schur，v0.4.55 从 eig 移入）；稳定 / 不稳定不变子空间（有序复 Schur + 实基，v0.4.62）"),
    ("eig",      "done",    ["schur", "cdense"],      "kernels::eig：对称 Jacobi、一般特征向量（复 Schur 来自 kernels::schur）"),
    ("fft",      "done",    ["libm"],                 "kernels::fft：基 2 / 混合基 / Bluestein"),
    ("expr",     "done",    ["libm"],                 "aeoi-numeric::expr：表达式求值与自动微分"),
    ("poly",     "done",    ["eig", "sum"],           "aeoi-core::poly：Horner 与补偿 Horner、乘法、求导、友矩阵求根、包含半径；长除法与部分分式（residue、deconv，v0.4.60）"),
    ("filter",   "done",    [],                       "kernels::filter：直接 II 转置型、SOS 级联、稳态初值与奇延拓（filtfilt）；MATLAB resample 的滤波器、对齐与多相求和（v0.4.54）"),
    ("lp",       "done",    ["dense"],                "kernels::lp：单纯形"),
    ("qp",       "done",    ["lp", "dense"],          "kernels::qp：有效集 QP"),
    ("expm",     "done",    ["dense"],                "linalg::expm：Padé 缩放平方"),
    ("logm",     "done",    ["schur", "expm"],        "kernels::logm：矩阵平方根（Schur + Björck–Hammarling）与矩阵对数（逆缩放平方 + Padé），逆残差用 expm（v0.4.55）"),
    ("lti",      "done",    ["poly", "eig", "dense"], "aeoi-core lti/sysalg：tf/ss/zpk 表示与互转、不变零点"),
    ("lyap",     "done",    ["eig", "cdense", "sum"], "sysalg：Bartels–Stewart Lyapunov / Stein，双倍精度残差精化"),
    ("riccati",  "done",    ["schur", "svd", "lyap", "eig", "sum"], "kernels::riccati：CARE 符号函数 + Newton–Kleinman（Dot2 补偿残差），DARE 的 SDA + Newton–Hewer（每步一个 Stein 方程，用 lyap）"),
    ("arepipe",  "done",    ["riccati", "eig", "cdense", "dense"], "aeoi-control::riccati_pipeline：LQ/Riccati 输入校验、消去交叉项、存在性检验（PBH、虚轴/单位圆）、调用 riccati、残差判定（E-11b）与 trust；lqr、dlqr、care、dare、kalman 共用（v0.4.34 从 lqr.rs / dlqr.rs 抽出）"),
    ("freqresp", "done",    ["lti", "cdense"],        "kernels::freqresp：jω / e^{jωT} 求值、Horner 误差界、zpk、预解式、相位约定；DC 增益（D-2，v0.4.36 从 poles_zeros 移入，poles_zeros、step、dcgain 共用）"),
    ("frpipe",   "done",    ["freqresp", "lti", "poly"], "aeoi-control::freq_pipeline：频点校验（BD-1）、频率响应求值与误差估计（BD-2/3/5）、SISO tf 化、闭环根与边界带稳定判定（NQ-2）；bode、nyquist、margin、loopsens 共用（v0.4.36 从 bode.rs / margin.rs 抽出）"),
    ("timeresp", "done",    ["lti", "expm"],          "kernels::timeresp：零阶/一阶保持离散化（增广 expm）与递推"),
    ("bracket",  "done",    [],                       "kernels::bracket：Brent zeroin（fminbnd 时加 Brent 极小）"),
    ("newton",   "done",    ["dense"],                "kernels::newton：Powell dogleg 信赖域、后验 Newton 修正与 κ₁(J)"),
    ("quad",     "done",    ["sum"],                  "kernels::quad：GK(7,15)、全局自适应二分、MATLAB integral 的变量替换"),
    ("rk",       "done",    [],                       "kernels::rk：通用显式 Runge–Kutta 驱动（Butcher 表参数化）；Dormand–Prince 5(4)（同 scipy RK45）与 Bogacki–Shampine 3(2)（同 scipy RK23，v0.4.47）、稠密输出、刚性检测"),
    ("spline",   "done",    ["dense"],                "kernels::spline：pchip / not-a-knot / clamped 斜率、dgtsv、PPoly 系数与导数、Keys 三次卷积（v0.4.48）"),
    ("iir",      "done",    ["poly", "ellipfn"],      "kernels::iir：Butterworth、切比雪夫 I/II 与椭圆原型、频率变换、双线性变换、zpk→tf/sos、设计流程"),
    ("lsq",      "done",    ["dense", "svd"], "kernels::lsq：Levenberg–Marquardt（每步薄 SVD 走 kernels::svd）；有界投影 LM + 活动集、Marquardt 列缩放（v0.5.1 / v0.5.2）；lsqnonlin / lsqcurvefit / bmd 共用"),
    ("bmd",      "done",    ["lsq", "bracket", "dist"], "kernels::bmd：8 个 BMDS 连续受限模型、正态等方差 MLE、LOF χ²、AIC、BMD 根与 profile-likelihood BMDL/BMDU（v0.5.3，领域内核，不计入 v0.5 的 111 个目标）"),
    ("quasi",    "done",    ["dense"],        "kernels::quasi：BFGS（逆 Hessian）+ 强 Wolfe 线搜索（v0.4.50）"),
    ("linreg",   "done",    ["dense"],        "kernels::linreg：列缩放 QR 最小二乘、秩检验、精化、hat 对角（polyfit 与 regress 共用，v0.4.50）"),
    ("dist",     "done",    ["bracket"],      "kernels::dist：正则化不完全 Beta、t / F 分布尾概率与 t 分位数（v0.4.50）"),
    ("stiff",    "done",     ["dense", "libm"],      "刚性 ODE：NDF / BDF，带 Jacobian 复用"),
    ("parabolic", "done",    [], "一维标量抛物型方程：节点中心有限体积、几何权重与通量雅可比"),
    ("bvp",      "done",     ["newton", "dense"],      "边值问题：三阶段 Lobatto 配置"),
    ("window",   "done",    ["libm"],                 "kernels::window：rectangular / hann / hamming / blackman / bartlett，symmetric 与 periodic（Q4 C）；sinc、Bessel I0、Kaiser 窗（v0.4.54）"),
    ("stats",    "done",    ["sum"],                  "kernels::stats：补偿均值 / 两遍补偿方差（走 kernels::sum）、排序、MATLAB 缺省 type 5 分位数；协方差（Dot2）与相关系数、直方图等宽边界与归箱（v0.4.46）"),
    ("delaunay", "done",     [],                       "二维 Delaunay 三角剖分（稳健谓词）"),
    ("qz",       "done",    [],                       "广义 Schur（QZ）：eig(A, B)，含无穷与不定特征值（EISPACK qzhes/qzit/qzval/qzvec，v0.4.57）；自包含移植：与 schur 同属 Francis 型迭代，但变换须同时作用于 A、B，不能复用（v0.4.58 复核改依赖）"),
    ("milp",     "done",    ["lp"],                   "kernels::milp：分支定界（复用 kernels::lp；根 LP 无界时用目标 0 的可行性分支定界区分无界/不可行，v0.4.59）"),
    ("ellipfn",  "done",    ["libm"],                 "kernels::ellipfn：AGM 完全椭圆积分 K(m)/K'(m)、theta 级数 Jacobi sn/cn/dn、阶数方程与逆 sc（ellip 原型，v0.4.66）"),
    ("diff",     "done",    [],                       "kernels::diff：MATLAB gradient 的差分公式（两端单侧、内部中心），规定 f64 运算次序（v0.4.43）"),
    ("peaks",    "done",    [],                       "kernels::peaks：局部极大（MATLAB 平顶规则）、单调栈 O(n) 求 prominence 基点、半高/半 prominence 宽度插值、最小距离筛选（v0.4.43）"),
    ("conv",     "done",    ["sum"],                  "kernels::conv：直接卷积与互相关，每个元素一次 Dot2 点积、规定求和次序，带 Ogita–Rump–Oishi 误差界（v0.4.44）"),
]

# ---------------------------------------------------------------------------
# Targets: one row per MATLAB function (aliases after "/").
# (category, matlab, aeoi operator id, status done|todo|later, deps)
# later = 推迟到 v0.5 之后（作者 2026-12-15）：不计入 v0.5 的目标数，仍留在清单里
# deps may name kernels or other MATLAB rows (prefix "op:").
T = []
def _done_ops(T):
    """distinct operator ids of the done rows: "a / b" names two operators, "op（option）" is op"""
    return {o.split("（")[0].strip() for t in T if t[3] == "done" for o in t[2].split(" / ")}


def add(cat, rows):
    for r in rows:
        T.append((cat,) + r)

add("控制", [
    ("tf",        "control.lti.convert",       "done", ["lti"]),
    ("ss",        "control.lti.convert",       "done", ["lti"]),
    ("zpk",       "control.lti.convert",       "done", ["lti"]),
    ("step",      "control.lti.step",          "done", ["timeresp", "freqresp"]),
    ("impulse",   "control.lti.impulse",       "done", ["timeresp"]),
    ("lsim",      "control.lti.lsim",          "done", ["timeresp"]),
    ("initial",   "control.lti.lsim（initial）", "done", ["timeresp"]),  # v0.4.67 (batch 30)
    ("bode",      "control.lti.bode",          "done", ["freqresp", "frpipe"]),
    ("nyquist",   "control.lti.nyquist",       "done", ["frpipe", "poly"]),
    ("nichols",   "control.lti.nichols",       "done", ["freqresp", "frpipe"]),  # v0.4.67 (batch 30)
    ("margin",    "control.analysis.margin",   "done", ["freqresp", "poly", "frpipe"]),
    ("rlocus",    "control.analysis.rlocus",   "done", ["poly", "lti"]),  # v0.4.65 (batch 28)
    ("pole",      "control.lti.poles_zeros",   "done", ["lti", "freqresp"]),
    ("zero",      "control.lti.poles_zeros",   "done", ["lti"]),
    ("feedback",  "control.lti.feedback",      "done", ["lti"]),
    ("series",    "control.lti.series",        "done", ["lti"]),
    ("parallel",  "control.lti.parallel",      "done", ["lti"]),
    ("dcgain",    "control.lti.dcgain",        "done", ["lti", "freqresp"]),
    ("c2d",       "control.lti.c2d",           "done", ["expm", "lti"]),
    ("d2c",       "control.lti.d2c",           "done", ["logm", "expm", "dense", "lti"]),  # v0.4.64 (batch 27)
    ("pade",      "control.lti.pade",          "done", ["lti", "dense"]),
    ("minreal",   "control.lti.minreal",       "done", ["lti", "svd", "poly", "op:ctrb/obsv"]),  # v0.4.64 (batch 27)
    ("balreal",   "control.lti.balreal",       "done", ["schur", "lyap", "svd", "dense", "op:ctrb/obsv"]),  # v0.4.62 (batch 26)
    ("ctrb/obsv", "control.analysis.ctrb_obsv","done", ["svd"]),
    ("lyap",      "control.math.lyap",         "done", ["lyap"]),
    ("dlyap",     "control.math.lyap（type=discrete）", "done", ["lyap"]),
    ("care/icare","control.math.care",         "done", ["arepipe"]),
    ("dare/idare","control.math.dare",         "done", ["arepipe"]),
    ("lqr",       "control.design.lqr",        "done", ["arepipe"]),
    ("dlqr",      "control.design.dlqr",       "done", ["arepipe"]),
    ("kalman/lqe","control.design.kalman",     "done", ["arepipe", "dense"]),
    ("place",     "control.design.place",      "done", ["cdense", "svd", "eig"]),
    ("pid",       "control.design.pid",        "done", ["lti"]),
    ("stepinfo",  "control.lti.stepinfo",      "done", ["op:step"]),
    ("pidtune",   "control.design.pidtune",    "done", ["op:margin", "op:pid"]),
    ("loopsens",  "control.analysis.loopsens", "done", ["op:feedback", "op:margin", "op:stepinfo", "frpipe"]),
])
add("线性代数", [
    ("mldivide/linsolve", "linalg.system.solve", "done", ["dense"]),
    ("eig",       "linalg.decomp.eig",         "done", ["eig"]),
    ("svd",       "linalg.decomp.svd",         "done", ["svd"]),
    ("lu",        "linalg.decomp.lu",          "done", ["dense"]),
    ("qr",        "linalg.decomp.qr",          "done", ["dense"]),
    ("chol",      "linalg.decomp.chol",        "done", ["dense"]),
    ("schur",     "linalg.decomp.schur",       "done", ["schur"]),
    ("inv",       "linalg.matrix.inv",         "done", ["dense"]),
    ("det",       "linalg.matrix.det",         "done", ["dense"]),
    ("norm/cond", "linalg.matrix.norm / linalg.matrix.cond",        "done", ["svd", "dense"]),
    ("rank",      "linalg.subspace.rank",      "done", ["svd"]),
    ("null/orth", "linalg.subspace.basis",     "done", ["svd"]),
    ("pinv",      "linalg.matrix.pinv",        "done", ["svd"]),
    ("lsqminnorm","linalg.system.lstsq",       "done", ["dense", "svd"]),
    ("expm",      "linalg.func.expm",          "done", ["expm"]),
    ("eig(A,B)",  "linalg.decomp.geig",        "done", ["qz"]),  # A 类（作者 2026-12-13；v0.4.57）
    ("sqrtm/logm","linalg.func.sqrtm / linalg.func.logm", "done", ["logm"]),  # A 类（v0.4.55）
])
add("信号", [
    ("fft/ifft",  "signal.spectral.fft",       "done", ["fft"]),
    ("fft2/ifft2","signal.spectral.fft（二维）", "done", ["fft"]),  # B 类（作者 2026-12-13）
    ("filter",    "signal.filter.filter",      "done", ["filter"]),
    ("butter",    "signal.design.butter",      "done", ["iir"]),
    ("cheby1/cheby2", "signal.design.cheby1 / signal.design.cheby2", "done", ["iir"]),
    ("filtfilt",  "signal.filter.filtfilt",    "done", ["filter"]),
    ("freqz",     "signal.design.freqz",       "done", ["poly", "freqresp"]),
    ("conv",      "signal.filter.conv",        "done", ["conv", "sum"]),
    ("xcorr",     "signal.spectral.xcorr",     "done", ["conv", "sum"]),
    ("pwelch",    "signal.spectral.pwelch",    "done", ["window", "fft"]),
    ("periodogram","signal.spectral.pwelch（periodogram）", "done", ["window", "fft"]),  # B 类
    ("ellip",     "signal.design.ellip",       "done", ["iir", "ellipfn"]),  # v0.4.66 (batch 29)
    ("spectrogram","signal.spectral.spectrogram","done", ["window", "fft"]),
    ("hilbert",   "signal.spectral.hilbert",   "done", ["fft", "freqresp"]),
    ("fir1",      "signal.design.fir1",        "done", ["window"]),
    ("resample",  "signal.rate.resample",      "done", ["op:fir1", "filter", "window"]),
    ("decimate",  "signal.rate.decimate",      "done", ["iir", "op:filtfilt"]),  # v0.4.65 (batch 28)
    ("findpeaks", "signal.measure.findpeaks",  "done", ["peaks"]),
])
add("多项式、插值、拟合", [
    ("polyfit",   "fit.poly.polyfit",          "done", ["linreg"]),
    ("polyval",   "fit.poly.polyval",          "done", ["poly", "sum"]),
    ("roots",     "fit.poly.roots",            "done", ["poly"]),
    ("residue",   "fit.poly.residue",          "done", ["poly"]),  # A 类（v0.4.60）
    ("deconv",    "fit.poly.deconv",           "done", ["poly"]),  # v0.4.60
    ("interp1",   "interp.grid.interp1",       "done", ["spline"]),
    ("makima",    "interp.grid.interp1 / interp.grid.spline（makima）", "done", ["spline"]),  # B 类
    ("spline/pchip","interp.grid.spline",      "done", ["spline"]),
    ("interp2",   "interp.grid.interp2",       "done", ["spline"]),
    ("griddata",  "interp.scattered.griddata", "done", ["delaunay"]),
    ("lsqcurvefit","fit.nonlinear.lsqcurvefit","done", ["lsq", "expr"]),
])
add("微积分与 ODE", [
    ("ode45",     "ode.ivp.solve",             "done", ["rk", "expr"]),
    ("ode23",     "ode.ivp.solve（method）",   "done", ["rk", "expr"]),
    ("ode15s",    "ode.ivp.solve（ode15s）",    "done", ["stiff", "expr"]),
    ("integral",  "calculus.quadrature.integral","done", ["quad", "expr"]),
    ("integral2", "calculus.quadrature.integral2","done", ["quad", "expr"]),
    ("trapz",     "calculus.quadrature.trapz", "done", ["sum"]),
    ("cumtrapz",  "calculus.quadrature.trapz", "done", ["sum"]),
    ("gradient",  "calculus.diff.gradient",    "done", ["diff"]),
    ("bvp4c",     "ode.bvp.solve",             "done", ["bvp", "expr"]),
    ("pdepe",     "pde.parabolic.pdepe",       "done", ["stiff", "parabolic", "expr"]),
])
add("非线性方程与优化", [
    ("fzero",     "nonlinear.root.fzero",      "done", ["bracket", "expr"]),
    ("fsolve",    "nonlinear.system.fsolve",   "done", ["newton", "expr"]),
    ("fminbnd",   "optim.scalar.fminbnd",      "done", ["bracket", "expr"]),
    ("fminsearch","optim.local.fminsearch",    "done", ["expr"]),
    ("fminunc",   "optim.local.fminunc",       "done", ["quasi", "expr"]),
    ("fmincon",   "optim.local.fmincon",       "done", ["qp", "expr"]),
    ("linprog",   "optim.linear.linprog",      "done", ["lp"]),
    ("intlinprog","optim.linear.intlinprog",   "done", ["milp"]),  # A 类（v0.4.59）
    ("quadprog",  "optim.quadratic.quadprog",  "done", ["qp"]),
    ("lsqnonlin", "optim.lsq.lsqnonlin",       "done", ["lsq", "expr"]),
    ("lsqlin",    "optim.lsq.lsqlin",          "done", ["qp", "dense"]),
])
add("统计", [
    ("mean",      "stats.describe.moments",    "done", ["stats"]),
    ("std/var",   "stats.describe.moments",    "done", ["stats"]),
    ("median",    "stats.describe.quantile",   "done", ["stats"]),
    ("quantile/prctile","stats.describe.quantile","done", ["stats"]),
    ("cov/corrcoef","stats.describe.cov",      "done", ["stats", "sum", "eig"]),
    ("histcounts","stats.describe.histcounts", "done", ["stats"]),
    ("regress",   "stats.regression.regress",  "done", ["linreg", "dist"]),
    ("pca",       "stats.multivariate.pca",    "done", ["svd", "stats"]),  # A 类（作者 2026-12-13）
    ("normpdf/normcdf/norminv/tcdf/tinv/chi2cdf/fcdf", "stats.distribution.eval", "done", ["dist"]),  # A 类
    ("ttest/ttest2","stats.test.ttest",        "done", ["dist", "stats"]),  # A 类
    ("skewness/kurtosis/mode","stats.describe.moments（skewness、kurtosis、mode）", "done", ["stats"]),  # B 类
    ("fitlm",     "stats.regression.fitlm",    "done", ["linreg", "dist", "sum"]),  # v0.4.57（复用 linreg/dist/sum，不调用 regress 算子）
])


def main():
    kid = {k[0]: k for k in KERNELS}
    rows = {t[1]: t for t in T}
    assert len(rows) == len(T), "duplicate MATLAB names"
    errs = []
    deps = {}
    for k, st, d, _ in KERNELS:
        deps["k:" + k] = ["k:" + x for x in d]
    for cat, m, op, st, d in T:
        deps["m:" + m] = [("m:" + x[3:]) if x.startswith("op:") else "k:" + x for x in d]
    for n, ds in deps.items():
        for x in ds:
            if x not in deps:
                errs.append(f"{n}: unknown dependency {x}")
    layer = {}
    def L(n, stack=()):
        if n in layer:
            return layer[n]
        if n in stack:
            errs.append("cycle: " + " -> ".join(stack + (n,)))
            return 0
        v = 0 if not deps[n] else 1 + max(L(x, stack + (n,)) for x in deps[n] if x in deps)
        layer[n] = v
        return v
    for n in deps:
        L(n)
    status = {"k:" + k: st for k, st, _, _ in KERNELS}
    status.update({"m:" + m: st for _, m, _, st, _ in T})
    for n, ds in deps.items():
        if status[n] == "done":
            for x in ds:
                if status.get(x) == "new":
                    errs.append(f"{n} is done but depends on new kernel {x}")
    if errs:
        print("\n".join(errs)); sys.exit(1)

    # ---- markdown --------------------------------------------------------
    done = sum(1 for t in T if t[3] == "done")
    active = [t for t in T if t[3] != "later"]      # targets included so far
    LATER = [t for t in T if t[3] == "later"]
    out = []
    out.append(f"v0.5.0 发布时的 111 项加上后续完成项，当前共 {len(active)} 个 MATLAB 函数，已覆盖 {done} 个（{round(100*done/len(active))}%），"
               f"由 {len(_done_ops(T))} 个 AEOI 算子提供。"
               + (f"后续仍有 {len(LATER)} 项待做（{'、'.join(t[1] for t in LATER)}）。" if LATER else "") +
               f"共享内核 {len(KERNELS)} 个：已有 {sum(k[1]=='done' for k in KERNELS)}，"
               f"待从算子中抽出 {sum(k[1]=='extract' for k in KERNELS)}，待新写 {sum(k[1]=='new' for k in KERNELS)}，"
               f"推迟 {sum(k[1]=='later' for k in KERNELS)}。"
               "层号 = 1 + 依赖中最大的层号（无依赖为 0）；由 `roadmap/targets.py` 生成，改清单只改那个文件。\n")
    out.append("**共享内核**\n")
    out.append("| 层 | 内核 | 状态 | 依赖 | 内容 |")
    out.append("|---|---|---|---|---|")
    ST = {"done": "已有", "extract": "待抽出", "new": "待新写", "todo": "待做", "later": "v0.5 之后"}
    for k, st, d, what in sorted(KERNELS, key=lambda k: (layer["k:" + k[0]], k[0])):
        out.append(f"| {layer['k:'+k]} | `{k}` | {ST[st]} | {', '.join('`'+x+'`' for x in d) or '—'} | {what} |")
    out.append("")
    out.append("**目标函数**（同一层内的先后以后按 MATLAB 使用频率排）\n")
    out.append("| 层 | 类别 | MATLAB | AEOI 算子 | 状态 | 依赖 |")
    out.append("|---|---|---|---|---|---|")
    for cat, m, op, st, d in sorted(T, key=lambda t: (layer["m:" + t[1]], t[3] != "done", t[0])):
        dd = ", ".join(("**" + x[3:] + "**") if x.startswith("op:") else "`" + x + "`" for x in d) or "—"
        out.append(f"| {layer['m:'+m]} | {cat} | {m} | `{op}` | {ST[st]} | {dd} |")
    out.append("")
    cats = defaultdict(lambda: [0, 0])
    for cat, m, op, st, d in active:
        cats[cat][0] += 1; cats[cat][1] += st == "done"
    out.append("| 类别 | 目标 | 已覆盖 |")
    out.append("|---|---|---|")
    for c, (a, b) in cats.items():
        out.append(f"| {c} | {a} | {b} |")
    out.append(f"| 合计 | {len(active)} | {done}（{round(100*done/len(active))}%） |")
    open(os.path.join(HERE, "layers.md"), "w").write("\n".join(out) + "\n")
    # short summary for spec 12.3 (the full tables stay in layers.md)
    summ = [out[0], "| 类别 | 目标 | 已覆盖 |", "|---|---|---|"]
    for c, (a, b) in cats.items():
        summ.append(f"| {c} | {a} | {b} |")
    summ.append(f"| 合计 | {len(active)} | {done}（{round(100*done/len(active))}%） |")
    open(os.path.join(HERE, "summary.md"), "w").write("\n".join(summ) + "\n")
    # Both editions use the same computed counts and layer conventions.
    labels = {"控制": "Control", "线性代数": "Linear algebra", "信号": "Signal processing",
              "多项式、插值、拟合": "Polynomials, interpolation and fitting", "微积分与 ODE": "Calculus and ODEs",
              "非线性方程与优化": "Nonlinear equations and optimization", "统计": "Statistics"}
    en = [f"The v0.5.0 release covered 111 targets. Today {len(_done_ops(T))} AEOI operators cover "
          f"{done} of {len(active)} MATLAB functions ({round(100*done/len(active))}%). "
          + (f"Deferred functions ({len(LATER)}): {', '.join(t[1] for t in LATER)}. " if LATER else "")
          + f"Of {len(KERNELS)} shared kernels, {sum(k[1]=='done' for k in KERNELS)} are implemented, "
          f"{sum(k[1]=='extract' for k in KERNELS)} await extraction, {sum(k[1]=='new' for k in KERNELS)} "
          f"await implementation and {sum(k[1]=='later' for k in KERNELS)} are deferred. "
          "A node with no dependencies is at layer 0. Otherwise its layer is 1 plus the highest dependency layer. "
          "Edit `roadmap/targets.py` to change the generated inventory.\n",
          "| Domain | Targets | Covered |", "|---|---|---|"]
    en.extend(f"| {labels[c]} | {a} | {b} |" for c, (a, b) in cats.items())
    en.append(f"| Total | {len(active)} | {done} ({round(100*done/len(active))}%) |")
    with open(os.path.join(HERE, "summary.en.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(en) + "\n")

    # ---- mermaid -------------------------------------------------------
    # deps.mmd: the kernel graph alone. deps/<n>-<cat>.mmd (and all of them in deps.md): one graph per category,
    # with that category's done AEOI operators (blue rounded nodes labelled with the MATLAB functions they
    # cover), every kernel they reach (rectangles coloured by status, with the kernel-to-kernel edges), and any
    # operator of another category they call (dashed). Operators that are not done yet are left out.
    CLASSES = ["  classDef op fill:#dbe9ff,stroke:#1f4e9c,color:#0b2a5b",
               "  classDef opx fill:#eef3fb,stroke:#1f4e9c,stroke-dasharray:4 3,color:#0b2a5b",
               "  classDef done fill:#d4edda,stroke:#2e7d32",
               "  classDef extract fill:#fff3cd,stroke:#b8860b",
               "  classDef new fill:#f8d7da,stroke:#b71c1c",
               "  classDef later fill:#e2e3e5,stroke:#6c757d"]
    kdeps = {k: d for k, _, d, _ in KERNELS}
    kst = {k: st for k, st, _, _ in KERNELS}
    mm = ["%% generated by roadmap/targets.py -- do not edit",
          "%% shared kernels only; per-category graphs with the operators: roadmap/deps.md, roadmap/deps/*.mmd",
          "graph BT"]
    for k, st, d, _ in KERNELS:
        mm.append(f'  {k}["{k}"]:::{st}')
        for x in d:
            mm.append(f"  {k} --> {x}")
    mm += CLASSES[2:]
    open(os.path.join(HERE, "deps.mmd"), "w").write("\n".join(mm) + "\n")

    def oid(op):
        return "o_" + op.split("（")[0].strip().replace(".", "_")
    ops = {}          # node id -> [category, [matlab names], set(deps: kernel ids or operator node ids)]
    row_nodes = {}    # matlab name -> operator node ids
    for cat, m, op, st, d in T:
        if st != "done":
            continue
        for o in op.split(" / "):
            e = ops.setdefault(oid(o), [cat, [], set()])
            if m not in e[1]:
                e[1].append(m)
            row_nodes.setdefault(m, []).append(oid(o))
    for cat, m, op, st, d in T:
        if st != "done":
            continue
        for n in row_nodes[m]:
            for x in d:
                if x.startswith("op:"):
                    ops[n][2].update(t for t in row_nodes[x[3:]] if t != n)
                else:
                    ops[n][2].add(x)
    SLUG = {"控制": "control", "线性代数": "linalg", "信号": "signal", "多项式、插值、拟合": "fit",
            "微积分与 ODE": "calculus-ode", "非线性方程与优化": "optim", "统计": "stats"}
    cats = list(dict.fromkeys(t[0] for t in T))
    os.makedirs(os.path.join(HERE, "deps"), exist_ok=True)
    md = ["# 依赖图（按类别）", "",
          "由 `roadmap/targets.py` 生成，不要手改。每张图是一个类别：蓝色圆角 = 已完成的 AEOI 算子（标 MATLAB 函数名），"
          "虚线圆角 = 它调用的别的类别的算子，方框 = 共享内核与求解流程（绿 = 已有，黄 = 待从算子中抽出，红 = 待新写），"
          "箭头从使用者指向被依赖者。内核之间的完整依赖见 [`deps.mmd`](deps.mmd)；未完成的目标见 [`layers.md`](layers.md)。", ""]
    for ci, cat in enumerate(cats, 1):
        mine = [n for n, e in ops.items() if e[0] == cat]
        foreign = sorted({x for n in mine for x in ops[n][2] if x in ops and ops[x][0] != cat})
        ks, todo = set(), [x for n in mine for x in ops[n][2] if x in kdeps]
        while todo:
            k = todo.pop()
            if k not in ks:
                ks.add(k); todo.extend(kdeps[k])
        g = ["graph BT"]
        for n in mine:
            g.append(f'  {n}(["{" / ".join(ops[n][1])}"]):::op')
        for n in foreign:
            g.append(f'  {n}(["{" / ".join(ops[n][1])}"]):::opx')
        for k, st, d, _ in KERNELS:
            if k in ks:
                g.append(f'  {k}["{k}"]:::{st}')
        for n in mine:
            for x in sorted(ops[n][2], key=lambda x: (x not in ops, x)):
                g.append(f"  {n} --> {x}")
        for k, st, d, _ in KERNELS:
            if k in ks:
                for x in d:
                    g.append(f"  {k} --> {x}")
        g += CLASSES
        fn = f"{ci}-{SLUG[cat]}.mmd"
        open(os.path.join(HERE, "deps", fn), "w").write(f"%% generated by roadmap/targets.py -- do not edit\n%% {cat}: {len(mine)} done operators, {len(ks)} kernels\n" + "\n".join(g) + "\n")
        nf = sum(1 for t in T if t[0] == cat and t[3] == "done")
        md += [f"## {ci}. {cat}", "",
               f"{len(mine)} 个算子（覆盖本类 {nf} / {sum(1 for t in T if t[0] == cat and t[3] != 'later')} 个目标函数），用到 {len(ks)} 个内核。单独的文件：[`deps/{fn}`](deps/{fn})", "",
               "```mermaid"] + g + ["```", ""]
    open(os.path.join(HERE, "deps.md"), "w").write("\n".join(md))
    print(f"{len(active)} active targets ({len(LATER)} later), {done} done; {len(KERNELS)} kernels; max layer {max(layer.values())}")


if __name__ == "__main__":
    main()
