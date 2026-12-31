# P10.1 附录 A · 105 个算子逐项审计

基线 `81d91b8`。按算子 ID 排序，点 ID 阅读契约，点文件定位 Rust 注册入口。入口可能委托公共内核。后置条件列给出非空字段映射数 / 声明总数，括号中列出没有非空字段映射的检查，星号表示显式空数组。映射数衡量声明粒度，不评价证明强度。AC 表示接受相对精度目标。样例为本次回放数，CF 为全套通过 / 跳过，全部失败数为零。† 标示缺少数值规则。末列是审查意见及后续验收要点，不能一概当成已证实的缺陷。

[主报告](p101-audit.md) · [逐项方法、字段、覆盖、守卫、诊断及 Python 对照数据](p101-inventory.json) · [运行记录](p101-probes.json)


## calculus

| 序号 | 契约与版本 | Rust 入口 | 后置条件 | AC | 样例 | CF | 审查要点 |
|---:|---|---|---|---|---:|---|---|
| 1 | [calculus.diff.gradient](../profiles/10.66-gradient.md) 0.5.0 | [gradient.rs](../rust/aeoi-numeric/src/gradient.rs#L14) | 1/1 | — | 4 | 47/0 | 记录差分方向、边界模板和步长，有限值不能界定截断误差 |
| 2 | [calculus.quadrature.integral](../profiles/10.31-integral.md) 0.5.0 | [quad.rs](../rust/aeoi-numeric/src/quad.rs#L19) | 2/3（`all_finite`） | — | 3 | 48/0 | 分开报告求积容差与加密检查，标出奇点处理和节点预算 |
| 3 | [calculus.quadrature.integral2](../profiles/10.74-integral2.md) 0.5.0 | [quad2.rs](../rust/aeoi-numeric/src/quad2.rs#L18) | 2/2 | — | 3 | 44/0 | 分开内外层容差及失败范围，避免内层误差被外层成功掩盖 |
| 4 | [calculus.quadrature.trapz](../profiles/10.32-trapz.md) 0.5.0 | [quad.rs](../rust/aeoi-numeric/src/quad.rs#L20) | 0/1（`all_finite`） | — | 2 | 28/0 | 区分给定样本的梯形和与未知连续积分，记录坐标方向 |

## control

| 序号 | 契约与版本 | Rust 入口 | 后置条件 | AC | 样例 | CF | 审查要点 |
|---:|---|---|---|---|---:|---|---|
| 5 | [control.analysis.ctrb_obsv](../profiles/10.06-ctrb_obsv.md) 0.4.2 | [ctrb_obsv.rs](../rust/aeoi-control/src/ctrb_obsv.rs#L11) | 2/2 | — | 3 | 6/52† | 分开实现相关的秩、PBH 一致性与稳定性，检查 Gramian 可用性 |
| 6 | [control.analysis.loopsens](../profiles/10.14-loopsens.md) 0.5.2 | [loopsens.rs](../rust/aeoi-control/src/loopsens.rs#L20) | 3/4（`all_finite`） | — | 2 | 18/22† | 保留子算子失败到具体通道的映射，区分闭环保护带与阶跃严格稳定 |
| 7 | [control.analysis.margin](../profiles/10.07-margin.md) 0.4.2 | [margin.rs](../rust/aeoi-control/src/margin.rs#L11) | 0/1（`grid_audit_clean`） | — | 3 | 5/88† | 标明穿越搜索范围，网格抽查不能排除全部漏根 |
| 8 | [control.analysis.rlocus](../profiles/10.93-rlocus.md) 0.5.0 | [rlocus.rs](../rust/aeoi-control/src/rlocus.rs#L17) | 3/3 | — | 4 | 39/0 | 每个增益的根残差与相邻增益的分支匹配分开报告 |
| 9 | [control.design.dlqr](../profiles/10.12-dlqr.md) 0.5.2 | [dlqr.rs](../rust/aeoi-control/src/dlqr.rs#L8) | 0/3（`S_psd`、`closed_loop_stable`、`residual_small`） | — | 3 | 56/0 | 标明离散闭环矩阵及其生成增益，分别保护残差与稳定性 |
| 10 | [control.design.kalman](../profiles/10.49-kalman.md) 0.5.3 | [kalman.rs](../rust/aeoi-control/src/kalman.rs#L15) | 0/3（`P_psd`、`estimator_stable`、`residual_small`） | — | 3 | 89/0 | 明确估计器误差动力学，勿照搬调节器的闭环结论 |
| 11 | [control.design.lqr](../profiles/10.03-lqr.md) 0.6.0 | [lqr.rs](../rust/aeoi-control/src/lqr.rs#L17) | 0/3（`S_psd`、`closed_loop_stable`、`residual_small`） | — | 4 | 182/0 | 分开 S 的误差、K 的可用性及 A−BK 的稳定性 |
| 12 | [control.design.pid](../profiles/10.13-composition-pid-stepinfo-pade.md) 0.5.0 | [pid.rs](../rust/aeoi-control/src/pid.rs#L15) | 0/2（`formula_matches`、`all_finite`） | — | 2 | 37/4 | 固定频点公式核对只覆盖该表示，不能担保闭环性能 |
| 13 | [control.design.pidtune](../profiles/10.16-pidtune.md) 0.6.0 | [pidtune.rs](../rust/aeoi-control/src/pidtune.rs#L18) | 2/4（`closed_loop_stable`、`all_finite`） | — | 3 | 77/6 | 记录调参目标、候选筛选及下游裕度检查各自失败范围 |
| 14 | [control.design.place](../profiles/10.11-place.md) 0.4.1 | [place.rs](../rust/aeoi-control/src/place.rs#L12) | 0/2（`poles_placed`、`conjugate_closed`） | — | 3 | 10/50† | 区分极点指派误差、共轭闭合与增益敏感度 |
| 15 | [control.lti.balreal](../profiles/10.90-balreal.md) 0.5.1 | [balreal.rs](../rust/aeoi-control/src/balreal.rs#L21) | 4/4 | — | 5 | 53/0 | 标明平衡变换的可逆性和截断后模型所需的独立证据 |
| 16 | [control.lti.bode](../profiles/10.01-bode.md) 0.3.1 | [bode.rs](../rust/aeoi-control/src/bode.rs#L18) | 0/2（`all_finite`、`frequencies_strictly_increasing`） | — | 3 | 209/0 | 区分网格频响、相位展开和连续频带结论 |
| 17 | [control.lti.c2d](../profiles/10.08-c2d.md) 0.4.2 | [c2d.rs](../rust/aeoi-control/src/c2d.rs#L13) | 0/1（`pole_mapping_consistent`） | — | 3 | 107/0 | 明确采样周期与变换方法，极点对应不等于全部输入响应等价 |
| 18 | [control.lti.convert](../profiles/10.04-convert.md) 0.4.1 | [convert.rs](../rust/aeoi-control/src/convert.rs#L9) | 0/1（`response_consistent`） | — | 3 | 156/0 | 固定频点等价不能推出最小实现或抵消前的内部稳定 |
| 19 | [control.lti.d2c](../profiles/10.92-d2c.md) 0.5.1 | [d2c.rs](../rust/aeoi-control/src/d2c.rs#L20) | 2/2 | — | 5 | 77/0 | 记录对数分支与采样条件，极点回代不保证连续模型唯一 |
| 20 | [control.lti.dcgain](../profiles/10.55-dcgain.md) 0.5.1 | [dcgain.rs](../rust/aeoi-control/src/dcgain.rs#L14) | 2/2 | — | 4 | 75/0 | 区分奇点极限、无穷值和未定义通道，保留各自原因 |
| 21 | [control.lti.feedback](../profiles/10.13-composition-pid-stepinfo-pade.md) 0.5.0 | [connect.rs](../rust/aeoi-control/src/connect.rs#L25) | 1/3（`sample_times_equal`、`all_finite`） | — | 3 | 15/20† | 先核验互联可解，再区分响应一致与闭环稳定 |
| 22 | [control.lti.impulse](../profiles/10.09-impulse.md) 0.4.2 | [step.rs](../rust/aeoi-control/src/step.rs#L25) | 0/1（`all_finite`） | — | 3 | 8/54† | 核对输入稳定性与实现极点的分歧，保持直通冲激项单独报告 |
| 23 | [control.lti.lsim](../profiles/10.15-lsim.md) 0.7.0 | [lsim.rs](../rust/aeoi-control/src/lsim.rs#L22) | 1/2（`all_finite`） | — | 4 | 99/3 | 区分自由响应稳定性与有限时域采样值，保留半步抽查范围 |
| 24 | [control.lti.minreal](../profiles/10.91-minreal.md) 0.5.1 | [minreal.rs](../rust/aeoi-control/src/minreal.rs#L17) | 3/3 | — | 5 | 74/0 | 标明抵消阈值及前后阶数，单独核验删去模态的影响 |
| 25 | [control.lti.nichols](../profiles/10.96-nichols.md) 0.5.0 | [nichols.rs](../rust/aeoi-control/src/nichols.rs#L24) | 2/2 | — | 4 | 43/0 | 沿用频响来源并标相位分支，有限值不能证明裕度 |
| 26 | [control.lti.nyquist](../profiles/10.54-nyquist.md) 0.5.2 | [nyquist.rs](../rust/aeoi-control/src/nyquist.rs#L18) | 2/3（`frequencies_strictly_increasing`） | — | 3 | 97/0 | 边界绕行、开闭环计数与 NQ-2 保护带必须有独立作用域 |
| 27 | [control.lti.pade](../profiles/10.13-composition-pid-stepinfo-pade.md) 0.4.0 | [pade.rs](../rust/aeoi-control/src/pade.rs#L15) | 0/3（`taylor_matched`、`dc_is_one`、`all_finite`） | — | 2 | 21/0 | 展开系数匹配和直流一致不能外推至任意频带 |
| 28 | [control.lti.parallel](../profiles/10.13-composition-pid-stepinfo-pade.md) 0.4.0 | [connect.rs](../rust/aeoi-control/src/connect.rs#L24) | 1/3（`sample_times_equal`、`all_finite`） | — | 3 | 10/16† | 核对采样时间和单位后再组合，区分相消与实现模态 |
| 29 | [control.lti.poles_zeros](../profiles/10.05-poles_zeros.md) 0.6.0 | [poles_zeros.rs](../rust/aeoi-control/src/poles_zeros.rs#L16) | 1/1 | 是 | 5 | 100/0 | 明确分母、A 或给定极点，极点相对误差与严格稳定分别判断 |
| 30 | [control.lti.series](../profiles/10.13-composition-pid-stepinfo-pade.md) 0.5.0 | [connect.rs](../rust/aeoi-control/src/connect.rs#L23) | 1/3（`sample_times_equal`、`all_finite`） | — | 3 | 10/18† | 跟踪前后级次序、通道映射及子模型证据 |
| 31 | [control.lti.step](../profiles/10.02-step.md) 0.5.0 | [step.rs](../rust/aeoi-control/src/step.rs#L21) | 1/2（`all_finite`） | — | 3 | 179/0 | 记录原始输入证明与仿真矩阵，隔离时间窗、稳态指标及采样误差 |
| 32 | [control.lti.stepinfo](../profiles/10.13-composition-pid-stepinfo-pade.md) 0.5.0 | [stepinfo.rs](../rust/aeoi-control/src/stepinfo.rs#L14) | 1/3（`samples_finite`、`settling_matches_definition`） | — | 3 | 9/12† | 传递稳定性和窗口限制，区分未达稳态与无法证明 |
| 33 | [control.math.care](../profiles/10.47-care.md) 0.5.3 | [are.rs](../rust/aeoi-control/src/are.rs#L10) | 0/3（`X_psd`、`closed_loop_stable`、`residual_small`） | — | 3 | 66/0 | 区分 Riccati 残差、半正定性及稳定化解分支 |
| 34 | [control.math.dare](../profiles/10.48-dare.md) 0.5.2 | [are.rs](../rust/aeoi-control/src/are.rs#L11) | 0/3（`X_psd`、`closed_loop_stable`、`residual_small`） | — | 2 | 64/0 | 检查离散 Riccati 解分支，单位圆判断须绑定实际闭环矩阵 |
| 35 | [control.math.lyap](../profiles/10.10-lyap.md) 0.6.1 | [lyap.rs](../rust/aeoi-control/src/lyap.rs#L14) | 0/1（`residual_small`） | — | 4 | 90/0 | 残差、唯一性条件、A 稳定及 X 正定分别表达 |

## fit

| 序号 | 契约与版本 | Rust 入口 | 后置条件 | AC | 样例 | CF | 审查要点 |
|---:|---|---|---|---|---:|---|---|
| 36 | [fit.nonlinear.lsqcurvefit](../profiles/10.62-lsqcurvefit.md) 0.9.0 | [lsq.rs](../rust/aeoi-numeric/src/lsq.rs#L16) | 3/3 | — | 3 | 49/0 | 固定样本筛选、参数尺度和活动约束，区分拟合误差与最优性 |
| 37 | [fit.poly.deconv](../profiles/10.89-deconv.md) 0.6.0 | [deconv.rs](../rust/aeoi-numeric/src/deconv.rs#L15) | 2/2 | — | 4 | 59/0 | 保护商和余式，重建误差不能单独保证商的前向精度 |
| 38 | [fit.poly.polyfit](../profiles/10.21-polyfit.md) 0.5.0 | [polyfit.rs](../rust/aeoi-numeric/src/polyfit.rs#L19) | 1/2（`all_finite`） | — | 3 | 52/0 | 记录中心化坐标及有效秩，避免把缩放系数误作原坐标系数 |
| 39 | [fit.poly.polyval](../profiles/10.33-polyval.md) 0.5.0 | [polynomial.rs](../rust/aeoi-numeric/src/polynomial.rs#L18) | 1/1 | — | 3 | 41/0 | Horner 一致性与抵消导致的小函数值相对误差分开 |
| 40 | [fit.poly.residue](../profiles/10.88-residue.md) 0.6.0 | [residue.rs](../rust/aeoi-numeric/src/residue.rs#L17) | 2/2 | — | 4 | 65/0 | 保留近重极点分组阈值，重建正确不保证单项留数可靠 |
| 41 | [fit.poly.roots](../profiles/10.34-roots.md) 0.11.0 | [polynomial.rs](../rust/aeoi-numeric/src/polynomial.rs#L19) | 2/2 | 是 | 5 | 41/0 | 以存储系数和重数匹配为准，根簇、单根精度与稳定性分开 |

## interp

| 序号 | 契约与版本 | Rust 入口 | 后置条件 | AC | 样例 | CF | 审查要点 |
|---:|---|---|---|---|---:|---|---|
| 42 | [interp.grid.interp1](../profiles/10.20-interp1.md) 0.6.0 | [interp1.rs](../rust/aeoi-numeric/src/interp1.rs#L17) | 3/4（`all_finite`） | — | 4 | 142/0 | 按方法和区间标出外推，节点重现不等于区间精度 |
| 43 | [interp.grid.interp2](../profiles/10.76-interp2.md) 0.5.0 | [interp2.rs](../rust/aeoi-numeric/src/interp2.rs#L16) | 2/3（`all_finite`） | — | 3 | 66/0 | 标明轴次序和网格方向，局部范围检查限于对应单元 |
| 44 | [interp.grid.spline](../profiles/10.75-spline.md) 0.6.0 | [pp.rs](../rust/aeoi-numeric/src/pp.rs#L16) | 3/4（`all_finite`） | — | 4 | 79/1 | 边界条件、节点插值、二阶连续与外推分别核验 |
| 45 | [interp.scattered.griddata](../profiles/10.98-griddata.md) 0.6.0 | [griddata.rs](../rust/aeoi-numeric/src/griddata.rs#L7) | 1/1 | — | 3 | 27/0 | 记录凸包、退化三角形和并列规则，限定局部范围 |

## linalg

| 序号 | 契约与版本 | Rust 入口 | 后置条件 | AC | 样例 | CF | 审查要点 |
|---:|---|---|---|---|---:|---|---|
| 46 | [linalg.decomp.chol](../profiles/10.44-chol.md) 0.5.0 | [decomp.rs](../rust/aeoi-numeric/src/decomp.rs#L19) | 1/2（`all_finite`） | — | 3 | 28/0 | 区分重建残差与输入正定判断，临界主元需明确证据 |
| 47 | [linalg.decomp.eig](../profiles/10.22-eig.md) 0.10.0 | [eig.rs](../rust/aeoi-numeric/src/eig.rs#L22) | 2/3（`all_finite`） | 是 | 5 | 63/0 | 特征值集合证明不覆盖向量或聚簇子空间 |
| 48 | [linalg.decomp.geig](../profiles/10.85-geig.md) 0.5.1 | [geig.rs](../rust/aeoi-numeric/src/geig.rs#L18) | 1/1 | — | 3 | 80/0 | 保留矩阵对、无穷特征值及奇异情形，不复用普通谱结论 |
| 49 | [linalg.decomp.lu](../profiles/10.42-lu.md) 0.5.0 | [decomp.rs](../rust/aeoi-numeric/src/decomp.rs#L17) | 1/2（`all_finite`） | — | 3 | 29/0 | 记录置换、增长和重建范围，不能由残差直接推秩 |
| 50 | [linalg.decomp.qr](../profiles/10.43-qr.md) 0.5.0 | [decomp.rs](../rust/aeoi-numeric/src/decomp.rs#L18) | 2/3（`all_finite`） | — | 3 | 30/0 | 记录置换、正交性与重建，列秩阈值单独判断 |
| 51 | [linalg.decomp.schur](../profiles/10.57-schur.md) 0.5.1 | [schur.rs](../rust/aeoi-numeric/src/schur.rs#L14) | 5/5 | — | 3 | 48/0 | 分离相似变换与谱值集合，实块顺序不充当精度证明 |
| 52 | [linalg.decomp.svd](../profiles/10.23-svd.md) 0.8.0 | [svd.rs](../rust/aeoi-numeric/src/svd.rs#L18) | 3/4（`all_finite`） | 是 | 4 | 44/0 | 奇异值目标不保证单个向量方向，重复值按子空间解释 |
| 53 | [linalg.func.expm](../profiles/10.56-expm.md) 0.5.0 | [expm.rs](../rust/aeoi-numeric/src/expm.rs#L13) | 2/2 | — | 3 | 47/0 | 区分恒等式残差与前向误差，关注非正规放大 |
| 54 | [linalg.func.logm](../profiles/10.84-logm.md) 0.5.2 | [matfun.rs](../rust/aeoi-numeric/src/matfun.rs#L26) | 2/2 | — | 3 | 59/0 | 指明主分支和谱边界，指数回代只验证一致性 |
| 55 | [linalg.func.sqrtm](../profiles/10.83-sqrtm.md) 0.5.1 | [matfun.rs](../rust/aeoi-numeric/src/matfun.rs#L25) | 2/2 | — | 4 | 57/0 | 检查平方残差之外的根分支和谱条件 |
| 56 | [linalg.matrix.cond](../profiles/10.41-cond.md) 0.5.0 | [subspace.rs](../rust/aeoi-numeric/src/subspace.rs#L22) | 1/1 | — | 3 | 30/0 | 记录范数、估计方法和奇异分支，区分估计与上界 |
| 57 | [linalg.matrix.det](../profiles/10.36-det.md) 0.5.0 | [matrix.rs](../rust/aeoi-numeric/src/matrix.rs#L22) | 1/1 | — | 3 | 47/0 | 分离符号、对数模和舍入下溢，失败保护列表规范排序 |
| 58 | [linalg.matrix.inv](../profiles/10.35-inv.md) 0.9.0 | [matrix.rs](../rust/aeoi-numeric/src/matrix.rs#L21) | 2/3（`all_finite`） | 是 | 4 | 50/0 | 分开逆残差与目标前向误差，优先测试超标后下游绑定 |
| 59 | [linalg.matrix.norm](../profiles/10.40-norm.md) 0.5.0 | [subspace.rs](../rust/aeoi-numeric/src/subspace.rs#L21) | 1/2（`all_finite`） | — | 3 | 44/0 | 标明向量与矩阵度量及谱分解依赖，核对上游目标限制 |
| 60 | [linalg.matrix.pinv](../profiles/10.39-pinv.md) 0.5.0 | [subspace.rs](../rust/aeoi-numeric/src/subspace.rs#L20) | 3/3 | — | 3 | 31/0 | 明确截断阈值、参考矩阵与 Penrose 条件的作用范围 |
| 61 | [linalg.subspace.basis](../profiles/10.38-basis.md) 0.5.0 | [subspace.rs](../rust/aeoi-numeric/src/subspace.rs#L19) | 4/4 | — | 2 | 33/0 | 分开子空间维数、正交性和零空间残差，避免按列直接比 |
| 62 | [linalg.subspace.rank](../profiles/10.37-rank.md) 0.5.0 | [subspace.rs](../rust/aeoi-numeric/src/subspace.rs#L18) | 2/2 | — | 3 | 37/0 | 记录阈值、等号及谱间隙，区分数学秩与有效秩 |
| 63 | [linalg.system.lstsq](../profiles/10.58-lstsq.md) 0.10.0 | [subspace.rs](../rust/aeoi-numeric/src/subspace.rs#L528) | 4/4 | 是 | 6 | 47/0 | 原始最小范数解、截断秩及残差各自保留独立证据 |
| 64 | [linalg.system.solve](../profiles/10.19-linsolve.md) 0.10.0 | [linsolve.rs](../rust/aeoi-numeric/src/linsolve.rs#L18) | 1/2（`all_finite`） | 是 | 7 | 93/0 | 区分残差、前向目标与精确回退，对输入敏感性另作警告 |

## nonlinear

| 序号 | 契约与版本 | Rust 入口 | 后置条件 | AC | 样例 | CF | 审查要点 |
|---:|---|---|---|---|---:|---|---|
| 65 | [nonlinear.root.fzero](../profiles/10.26-fzero.md) 0.5.0 | [roots.rs](../rust/aeoi-numeric/src/roots.rs#L19) | 2/3（`all_finite`） | — | 4 | 55/0 | 用连续性和极点排除限定变号结论 |
| 66 | [nonlinear.system.fsolve](../profiles/10.27-fsolve.md) 0.5.0 | [roots.rs](../rust/aeoi-numeric/src/roots.rs#L20) | 1/2（`all_finite`） | — | 3 | 37/0 | 分开步长、残差与收敛状态，复查 E-11b 适用条件 |

## ode

| 序号 | 契约与版本 | Rust 入口 | 后置条件 | AC | 样例 | CF | 审查要点 |
|---:|---|---|---|---|---:|---|---|
| 67 | [ode.bvp.solve](../profiles/10.99-bvp.md) 0.8.0 | [bvp.rs](../rust/aeoi-numeric/src/bvp.rs#L9) | 4/4 | — | 5 | 26/0 | 边界残差、区间缺陷和条件抽查按网格绑定 |
| 68 | [ode.ivp.solve](../profiles/10.18-ode.md) 0.7.0 | [ode.rs](../rust/aeoi-numeric/src/ode.rs#L15) | 1/2（`all_finite`） | — | 5 | 113/1 | 区分局部容差、终点和全局轨迹误差 |

## optim

| 序号 | 契约与版本 | Rust 入口 | 后置条件 | AC | 样例 | CF | 审查要点 |
|---:|---|---|---|---|---:|---|---|
| 69 | [optim.linear.intlinprog](../profiles/10.87-intlinprog.md) 0.6.0 | [intlinprog.rs](../rust/aeoi-numeric/src/intlinprog.rs#L13) | 3/4（`proven_optimal`∗） | — | 4 | 98/0 | 区分可行 incumbent 与已证最优，空保护范围需显式语义 |
| 70 | [optim.linear.linprog](../profiles/10.28-linprog.md) 0.5.0 | [optim.rs](../rust/aeoi-numeric/src/optim.rs#L13) | 1/2（`all_finite`） | — | 2 | 33/0 | KKT、原始可行与对偶证据分列，记录停止原因 |
| 71 | [optim.local.fmincon](../profiles/10.29-fmincon.md) 0.5.0 | [optim.rs](../rust/aeoi-numeric/src/optim.rs#L14) | 1/2（`all_finite`） | — | 2 | 33/0 | 约束可行和一阶最优性不能推出全局解 |
| 72 | [optim.local.fminsearch](../profiles/10.30-fminsearch.md) 0.6.0 | [optim.rs](../rust/aeoi-numeric/src/optim.rs#L15) | 1/2（`all_finite`） | — | 2 | 27/0 | 明确探测半径及方向，有限探测只支持局部结论 |
| 73 | [optim.local.fminunc](../profiles/10.78-fminunc.md) 0.5.0 | [fminunc.rs](../rust/aeoi-numeric/src/fminunc.rs#L16) | 2/3（`all_finite`） | — | 3 | 41/0 | 梯度与非鞍点检查分别记录，限定退化曲率结论 |
| 74 | [optim.lsq.lsqlin](../profiles/10.63-lsqlin.md) 0.5.0 | [lsq.rs](../rust/aeoi-numeric/src/lsq.rs#L17) | 3/3 | — | 2 | 23/0 | 区分约束 KKT 与残差回算，保留活动集 |
| 75 | [optim.lsq.lsqnonlin](../profiles/10.61-lsqnonlin.md) 0.9.0 | [lsq.rs](../rust/aeoi-numeric/src/lsq.rs#L15) | 3/3 | — | 4 | 63/0 | 区分投影一阶条件、可行性和数据拟合残差 |
| 76 | [optim.quadratic.quadprog](../profiles/10.45-quadprog.md) 0.5.1 | [minimize.rs](../rust/aeoi-numeric/src/minimize.rs#L18) | 1/2（`all_finite`） | — | 2 | 27/0 | 记录凸性前提和乘子，限制 KKT 推论 |
| 77 | [optim.scalar.fminbnd](../profiles/10.46-fminbnd.md) 0.6.0 | [minimize.rs](../rust/aeoi-numeric/src/minimize.rs#L19) | 2/3（`all_finite`） | — | 3 | 40/0 | 区分网格探测与全局极小值证明，多谷反例需保留 |

## pde

| 序号 | 契约与版本 | Rust 入口 | 后置条件 | AC | 样例 | CF | 审查要点 |
|---:|---|---|---|---|---:|---|---|
| 78 | [pde.parabolic.pdepe](../profiles/10.100-pdepe.md) 0.9.0 | [pdepe.rs](../rust/aeoi-numeric/src/pdepe.rs#L14) | 4/4 | — | 4 | 41/0 | 空间与时间加密分列，独立复核边界点不得放行整张网格 |

## signal

| 序号 | 契约与版本 | Rust 入口 | 后置条件 | AC | 样例 | CF | 审查要点 |
|---:|---|---|---|---|---:|---|---|
| 79 | [signal.design.butter](../profiles/10.24-butter.md) 0.5.0 | [butter.rs](../rust/aeoi-numeric/src/butter.rs#L18) | 3/4（`all_finite`） | — | 4 | 70/0 | 设计目标、系数形式和 SOS 稳定性分别标记 |
| 80 | [signal.design.cheby1](../profiles/10.52-cheby1.md) 0.5.0 | [butter.rs](../rust/aeoi-numeric/src/butter.rs#L19) | 3/4（`all_finite`） | — | 3 | 50/0 | 限定通带纹波和边缘频点，不能替代全频带检查 |
| 81 | [signal.design.cheby2](../profiles/10.53-cheby2.md) 0.5.0 | [butter.rs](../rust/aeoi-numeric/src/butter.rs#L20) | 3/4（`all_finite`） | — | 3 | 50/0 | 区分阻带衰减与零点附近的相对误差 |
| 82 | [signal.design.ellip](../profiles/10.95-ellip.md) 0.5.0 | [butter.rs](../rust/aeoi-numeric/src/butter.rs#L21) | 3/4（`all_finite`） | — | 4 | 54/0 | 通阻带约束、极点稳定及表示一致性各自给出范围 |
| 83 | [signal.design.fir1](../profiles/10.64-fir1.md) 0.5.0 | [fir1.rs](../rust/aeoi-numeric/src/fir1.rs#L11) | 3/3 | — | 2 | 47/0 | 分离线性相位和归一化频点，不保证所有频点增益 |
| 84 | [signal.design.freqz](../profiles/10.51-freqz.md) 0.5.0 | [zerophase.rs](../rust/aeoi-numeric/src/zerophase.rs#L18) | 1/1 | — | 3 | 32/3 | 记录频响表示及临界分母，有限性不等于误差界 |
| 85 | [signal.filter.conv](../profiles/10.68-conv.md) 0.5.0 | [conv.rs](../rust/aeoi-numeric/src/conv.rs#L14) | 1/1 | — | 4 | 42/0 | 区分边界裁剪与算术误差，说明索引范围 |
| 86 | [signal.filter.filter](../profiles/10.25-filter.md) 0.5.1 | [filter.rs](../rust/aeoi-numeric/src/filter.rs#L12) | 1/2（`all_finite`） | — | 4 | 49/0 | 明确初态和因果差分方程，递推一致不证明长期稳定 |
| 87 | [signal.filter.filtfilt](../profiles/10.50-filtfilt.md) 0.5.1 | [zerophase.rs](../rust/aeoi-numeric/src/zerophase.rs#L17) | 1/2（`all_finite`） | — | 3 | 31/0 | 记录双向滤波边界延拓和初态，独立于内部递推检查 |
| 88 | [signal.measure.findpeaks](../profiles/10.67-findpeaks.md) 0.5.0 | [findpeaks.rs](../rust/aeoi-numeric/src/findpeaks.rs#L15) | 3/3 | — | 4 | 80/0 | 明确并列峰、筛选顺序与宽度括区 |
| 89 | [signal.rate.decimate](../profiles/10.94-decimate.md) 0.5.0 | [decimate.rs](../rust/aeoi-numeric/src/decimate.rs#L16) | 2/2 | — | 4 | 35/0 | 区分降采样长度与抗混叠滤波效果 |
| 90 | [signal.rate.resample](../profiles/10.81-resample.md) 0.5.0 | [resample.rs](../rust/aeoi-numeric/src/resample.rs#L15) | 2/3（`all_finite`） | — | 3 | 45/0 | 多相抽查需标子集，区分归一化与边缘时延 |
| 91 | [signal.spectral.fft](../profiles/10.17-fft.md) 0.6.0 | [fft.rs](../rust/aeoi-numeric/src/fft.rs#L16) | 2/3（`all_finite`） | — | 4 | 142/0 | 能量守恒与单频抽查分开，不承诺逐频精度 |
| 92 | [signal.spectral.hilbert](../profiles/10.71-hilbert.md) 0.5.0 | [tfa.rs](../rust/aeoi-numeric/src/tfa.rs#L21) | 3/3 | — | 3 | 25/0 | 实部重建和单边谱按直流及 Nyquist 约定检查 |
| 93 | [signal.spectral.pwelch](../profiles/10.65-pwelch.md) 0.6.0 | [pwelch.rs](../rust/aeoi-numeric/src/pwelch.rs#L17) | 3/3 | — | 3 | 51/0 | 标窗与段平均，功率一致不代表统计置信度 |
| 94 | [signal.spectral.spectrogram](../profiles/10.70-spectrogram.md) 0.5.0 | [tfa.rs](../rust/aeoi-numeric/src/tfa.rs#L20) | 3/3 | — | 3 | 28/0 | 分帧索引、窗和各段能量检查不能代替逐点精度 |
| 95 | [signal.spectral.xcorr](../profiles/10.69-xcorr.md) 0.5.0 | [conv.rs](../rust/aeoi-numeric/src/conv.rs#L15) | 2/2 | — | 3 | 50/0 | 区分归一化范围、时延符号和零能量情形 |

## stats

| 序号 | 契约与版本 | Rust 入口 | 后置条件 | AC | 样例 | CF | 审查要点 |
|---:|---|---|---|---|---:|---|---|
| 96 | [stats.describe.cov](../profiles/10.72-cov.md) 0.5.0 | [stats2.rs](../rust/aeoi-numeric/src/stats2.rs#L14) | 3/3 | — | 4 | 47/0 | 分开缺失样本策略、半正定性与统计不确定度 |
| 97 | [stats.describe.histcounts](../profiles/10.73-histcounts.md) 0.5.0 | [stats2.rs](../rust/aeoi-numeric/src/stats2.rs#L15) | 1/1 | — | 3 | 42/0 | 计数守恒不保证边界归属，记录区间闭合规则 |
| 98 | [stats.describe.moments](../profiles/10.59-moments.md) 0.6.0 | [stats.rs](../rust/aeoi-numeric/src/stats.rs#L12) | 1/3（`moments_consistent`、`all_finite`） | — | 4 | 74/0 | 高阶矩可辨识性与低阶量保护分开 |
| 99 | [stats.describe.quantile](../profiles/10.60-quantile.md) 0.5.0 | [stats.rs](../rust/aeoi-numeric/src/stats.rs#L13) | 0/2（`median_is_quantile_half`、`all_finite`） | — | 2 | 42/0 | 标明分位数定义及缺失值规则，中位数仅为特例 |
| 100 | [stats.distribution.eval](../profiles/10.79-distribution.md) 0.5.0 | [distfun.rs](../rust/aeoi-numeric/src/distfun.rs#L14) | 2/3（`all_finite`） | — | 4 | 91/1 | 尾部互补与逆函数一致不能替代极小概率相对误差 |
| 101 | [stats.doseresponse.bmd](../profiles/10.97-bmd.md) 0.8.0 | [doseresponse.rs](../rust/aeoi-numeric/src/doseresponse.rs#L15) | 4/4 | — | 3 | 68/0 | 记录选模、拟合优度、剂量范围与单侧置信界 |
| 102 | [stats.multivariate.pca](../profiles/10.82-pca.md) 0.5.0 | [pca.rs](../rust/aeoi-numeric/src/pca.rs#L17) | 4/4 | — | 3 | 39/0 | 重复特征值按主子空间核验，区分载荷方向与解释方差 |
| 103 | [stats.regression.fitlm](../profiles/10.86-fitlm.md) 0.5.0 | [fitlm.rs](../rust/aeoi-numeric/src/fitlm.rs#L19) | 2/3（`all_finite`） | — | 4 | 50/0 | 系数精度与推断统计量分离，保留模型矩阵约定 |
| 104 | [stats.regression.regress](../profiles/10.77-regress.md) 0.5.0 | [regress.rs](../rust/aeoi-numeric/src/regress.rs#L17) | 2/3（`all_finite`） | — | 3 | 40/0 | 分开有效秩、残差和统计量，记录实际参与拟合的行 |
| 105 | [stats.test.ttest](../profiles/10.80-ttest.md) 0.5.0 | [ttest.rs](../rust/aeoi-numeric/src/ttest.rs#L14) | 1/2（`all_finite`） | — | 3 | 56/3 | 决策与阈值一致不能推出模型假设成立 |
