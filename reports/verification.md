# 规范可验证性

由 `python3 -I scripts/trace_requirements.py --write` 生成。CI 按仓库内容重新计算。

## 要求追踪

统计核心规范和全部算子契约中的 MUST 与 MUST NOT，每次出现计一项。排除代码块、关键词释义、标题与等级索引。同一条款可含多项要求。编号最后一段表示该条款内的出现顺序，text 表示未编号正文。

自动映射表示已指定检查入口，实际结果以同一提交的 CI 报告为准。人工项仅分配了核验任务，没有计入自动验证。缺口包括仅有部分适用范围得到验证的条款。

| 章节 | 要求 | 自动 | 人工 | 不适用 | 缺口 |
|---|---:|---:|---:|---:|---:|
| [§0](../spec-v0.4.md#sec-0) | 10 | 1 | 9 | 0 | 0 |
| [§2.1](../spec-v0.4.md#sec-2-1) | 25 | 3 | 22 | 0 | 0 |
| [§3.1](../spec-v0.4.md#sec-3-1) | 15 | 0 | 15 | 0 | 0 |
| [§3.2](../spec-v0.4.md#sec-3-2) | 9 | 4 | 5 | 0 | 0 |
| [§3.3](../spec-v0.4.md#sec-3-3) | 4 | 0 | 4 | 0 | 0 |
| [§3.4](../spec-v0.4.md#sec-3-4) | 1 | 0 | 1 | 0 | 0 |
| [§3.5](../spec-v0.4.md#sec-3-5) | 3 | 0 | 3 | 0 | 0 |
| [§3.6](../spec-v0.4.md#sec-3-6) | 5 | 0 | 5 | 0 | 0 |
| [§3.7](../spec-v0.4.md#sec-3-7) | 2 | 1 | 1 | 0 | 0 |
| [§3.8](../spec-v0.4.md#sec-3-8) | 9 | 0 | 9 | 0 | 0 |
| [§3.9](../spec-v0.4.md#sec-3-9) | 3 | 0 | 3 | 0 | 0 |
| [§3.10](../spec-v0.4.md#sec-3-10) | 16 | 0 | 16 | 0 | 0 |
| [§3.11](../spec-v0.4.md#sec-3-11) | 41 | 14 | 27 | 0 | 0 |
| [§3.12](../spec-v0.4.md#sec-3-12) | 19 | 0 | 19 | 0 | 0 |
| [§3.13](../spec-v0.4.md#sec-3-13) | 12 | 3 | 9 | 0 | 0 |
| [§3.14](../spec-v0.4.md#sec-3-14) | 14 | 4 | 10 | 0 | 0 |
| [§3.15](../spec-v0.4.md#sec-3-15) | 10 | 0 | 10 | 0 | 0 |
| [§4.1](../spec-v0.4.md#sec-4-1) | 33 | 5 | 28 | 0 | 0 |
| [§4.3](../spec-v0.4.md#sec-4-3) | 3 | 0 | 3 | 0 | 0 |
| [§4.4](../spec-v0.4.md#sec-4-4) | 7 | 7 | 0 | 0 | 0 |
| [§4.5](../spec-v0.4.md#sec-4-5) | 2 | 2 | 0 | 0 | 0 |
| [§5.1](../spec-v0.4.md#sec-5-1) | 17 | 0 | 17 | 0 | 0 |
| [§5.2](../spec-v0.4.md#sec-5-2) | 7 | 1 | 6 | 0 | 0 |
| [§6](../spec-v0.4.md#sec-6) | 14 | 1 | 13 | 0 | 0 |
| [§7.1](../spec-v0.4.md#sec-7-1) | 21 | 2 | 19 | 0 | 0 |
| [§7.2](../spec-v0.4.md#sec-7-2) | 1 | 0 | 1 | 0 | 0 |
| [§7.3](../spec-v0.4.md#sec-7-3) | 2 | 0 | 2 | 0 | 0 |
| [§7.4](../spec-v0.4.md#sec-7-4) | 3 | 0 | 3 | 0 | 0 |
| [§8.1](../spec-v0.4.md#sec-8-1) | 4 | 0 | 4 | 0 | 0 |
| [§8.3](../spec-v0.4.md#sec-8-3) | 3 | 0 | 3 | 0 | 0 |
| [§8.4](../spec-v0.4.md#sec-8-4) | 9 | 8 | 1 | 0 | 0 |
| [§9.2](../spec-v0.4.md#sec-9-2) | 2 | 0 | 2 | 0 | 0 |
| [§9.3](../spec-v0.4.md#sec-9-3) | 1 | 0 | 1 | 0 | 0 |
| [§9.4](../spec-v0.4.md#sec-9-4) | 27 | 16 | 9 | 0 | 2 |
| [§10](../spec-v0.4.md#sec-10) | 1 | 0 | 1 | 0 | 0 |
| [§12.3](../spec-v0.4.md#sec-12-3) | 4 | 0 | 4 | 0 | 0 |
| **第 10 章** | 127 | 5 | 122 | 0 | 0 |
| **总计** | 486 | 77 | 407 | 0 | 2 |

自动映射占 15.8%。可下载[追踪矩阵](../conformance/requirements.tsv)按证据类型筛选。

## CF-9 错误触发用例

按算子和错误码去重。统计 golden、领域反例和方法拒绝用例的静态预期，回放产生的次生错误不计入覆盖。运行报告的 error_coverage.observed 记录实测通过的用例 ID。详见[逐项清单](error-coverage.tsv)。

| 类别 | 声明 | 有用例 | 例外 | 缺口 |
|---|---:|---:|---:|---:|
| DOMAIN | 109 | 103 | 6 | 0 |
| INTERNAL | 104 | 0 | 0 | 104 |
| NUMERICAL | 94 | 31 | 0 | 63 |
| RESOURCE | 218 | 8 | 0 | 210 |
| VALIDATION | 921 | 393 | 0 | 528 |
| 总计 | 1446 | 535 | 6 | 905 |

### 领域例外

- `control.analysis.loopsens` · `E.DOMAIN.IMPROPER_SYSTEM`。非真有理操作数走多项式路径，无强制状态空间输出选项。
- `control.lti.balreal` · `E.DOMAIN.LYAP_SINGULAR`。稳定子空间的数值分离度保护，尚无跨平台可重复触发输入。
- `control.lti.c2d` · `E.DOMAIN.DEGENERATE_SYSTEM`。零传递函数在共享 ss2zpk_siso 中合法返回 k=0，尚无其他可重复退化输入。
- `control.lti.convert` · `E.DOMAIN.DEGENERATE_SYSTEM`。零传递函数在共享 ss2zpk_siso 中合法返回 k=0，尚无其他可重复退化输入。
- `control.lti.d2c` · `E.DOMAIN.DEGENERATE_SYSTEM`。零传递函数在共享 ss2zpk_siso 中合法返回 k=0，尚无其他可重复退化输入。
- `signal.rate.decimate` · `E.DOMAIN.NO_STEADY_STATE`。降采样使用内部设计的稳定滤波器，外部无法直接指定奇异分母。

## CF-10 方法验收

运行报告的 method_coverage 按实现实际登记的方法列出预期和执行数、数值通过数、失败和跳过。没有数值通过项或存在跳过时，complete 为 false。算法输入选项与实现注册的方法分别处理。

## 自动证据与缺口

| 要求 | 类型 | 检查位置或原因 |
|---|---|---|
| [0/text/3](../spec-src.md#L53) | auto | [`"const": true`](../schemas/manifest.schema.json#L133) |
| [2.1/M-1/1](../spec-src.md#L112) | auto | [`man_validator.iter_errors(m)`](../conformance/aeoi_conformance.py#L484) |
| [2.1/M-1/2](../spec-src.md#L112) | auto | [`manifest resource not readable`](../conformance/aeoi_conformance.py#L479) |
| [2.1/M-2/1](../spec-src.md#L113) | auto | [`domain.subdomain.name`](../schemas/manifest.schema.json#L27) |
| [3.2/U-6/1](../spec-src.md#L191) | auto | [`fn unknown_is_not_dimensionless`](../rust/aeoi-ops/tests/units.rs#L53) |
| [3.2/U-7/1](../spec-src.md#L192) | auto | [`fn declarations_and_legacy_values`](../rust/aeoi-ops/tests/units.rs#L21) |
| [3.2/U-8/1](../spec-src.md#L194) | auto | [`fn dose_transfer_is_recorded_and_guarded`](../rust/aeoi-ops/tests/units.rs#L78) |
| [3.2/U-9/1](../spec-src.md#L197) | auto | [`fn grid_time_and_closed_loop_basis`](../rust/aeoi-ops/tests/units.rs#L100) |
| [3.7/H-1/2](../spec-src.md#L256) | auto | [`same_in =`](../conformance/aeoi_conformance.py#L596) |
| [3.11/F-5/9](../spec-src.md#L347) | auto | [`def grounding(`](../conformance/binding/run.py#L121) |
| [3.11/F-5/10](../spec-src.md#L347) | auto | [`def grounding(`](../conformance/binding/run.py#L121) |
| [3.11/F-5/11](../spec-src.md#L347) | auto | [`def grounding(`](../conformance/binding/run.py#L121) |
| [3.11/F-5/12](../spec-src.md#L347) | auto | [`def grounding(`](../conformance/binding/run.py#L121) |
| [3.11/F-5/14](../spec-src.md#L347) | auto | [`def grounding(`](../conformance/binding/run.py#L121) |
| [3.11/F-5/15](../spec-src.md#L347) | auto | [`def grounding(`](../conformance/binding/run.py#L121) |
| [3.11/F-6/1](../spec-src.md#L349) | auto | [`def catalog(`](../conformance/binding/run.py#L45) |
| [3.11/F-6/2](../spec-src.md#L349) | auto | [`def repairs(`](../conformance/binding/run.py#L161) |
| [3.11/F-6/3](../spec-src.md#L349) | auto | [`def compact(`](../conformance/binding/run.py#L178) |
| [3.11/F-7/2](../spec-src.md#L352) | auto | [`def convention(`](../conformance/binding/run.py#L155) |
| [3.11/F-7/3](../spec-src.md#L352) | auto | [`def catalog(`](../conformance/binding/run.py#L45) |
| [3.11/F-7/5](../spec-src.md#L353) | auto | [`def catalog(`](../conformance/binding/run.py#L45) |
| [3.11/F-8/3](../spec-src.md#L356) | auto | [`def repairs(`](../conformance/binding/run.py#L161) |
| [3.11/F-8/4](../spec-src.md#L357) | auto | [`def repairs(`](../conformance/binding/run.py#L161) |
| [3.13/K-6/1](../spec-src.md#L406) | auto | [`def compact(`](../conformance/binding/run.py#L178) |
| [3.13/K-6/2](../spec-src.md#L406) | auto | [`def catalog(`](../conformance/binding/run.py#L45) |
| [3.13/K-6/3](../spec-src.md#L406) | auto | [`def catalog(`](../conformance/binding/run.py#L45) |
| [3.14/MS-6/1](../spec-src.md#L431) | auto | [`method rejection lists available methods`](../conformance/method_cases.py#L77) |
| [3.14/MS-6/2](../spec-src.md#L431) | auto | [`hard constraint not honoured`](../conformance/aeoi_conformance.py#L340) |
| [3.14/MS-7/1](../spec-src.md#L433) | auto | [`method_selection echoes policy`](../conformance/method_cases.py#L69) |
| [3.14/MS-10/1](../spec-src.md#L438) | auto | [`def policy(`](../conformance/binding/run.py#L199) |
| [4.1/E-1/1](../spec-src.md#L508) | auto | [`envelope validates against envelope schema`](../conformance/aeoi_conformance.py#L332) |
| [4.1/E-2/2](../spec-src.md#L509) | auto | [`"const": null`](../schemas/envelope.schema.json#L148) |
| [4.1/E-3/1](../spec-src.md#L510) | auto | [`"reproducibility"`](../schemas/envelope.schema.json#L81) |
| [4.1/E-12/2](../spec-src.md#L543) | auto | [`receipt claim equals`](../conformance/aeoi_conformance.py#L407) |
| [4.1/E-12/3](../spec-src.md#L543) | auto | [`receipt coverage matches manifest`](../conformance/aeoi_conformance.py#L405) |
| [4.4/CP-1/1](../spec-src.md#L604) | auto | [`fn reject_forged_or_ambiguous_bindings`](../rust/aeoi-ops/tests/composition.rs#L85) |
| [4.4/CP-2/1](../spec-src.md#L605) | auto | [`overlapping_targets`](../rust/aeoi-ops/tests/composition.rs#L101) |
| [4.4/CP-3/1](../spec-src.md#L606) | auto | [`fn guard_descendants_and_recheck`](../rust/aeoi-ops/tests/composition.rs#L40) |
| [4.4/CP-4/1](../spec-src.md#L607) | auto | [`def test_block_and_recheck`](../conformance/tests/test_composition.py#L126) |
| [4.4/CP-5/1](../spec-src.md#L608) | auto | [`fn non_overlapping_field`](../rust/aeoi-ops/tests/composition.rs#L66) |
| [4.4/CP-6/1](../spec-src.md#L609) | auto | [`solve_continuous_are(A`](../conformance/tests/test_composition.py#L76) |
| [4.4/CP-7/1](../spec-src.md#L610) | auto | [`self.assertEqual(node["chain"]`](../conformance/tests/test_composition.py#L66) |
| [4.5/UN-1/1](../spec-src.md#L634) | auto | [`fn independent_uncertainty_categories`](../rust/aeoi-ops/tests/units.rs#L136) |
| [4.5/UN-2/1](../spec-src.md#L635) | auto | [`fn profile_limits_follow_the_bound_input_only`](../rust/aeoi-ops/tests/units.rs#L167) |
| [5.2/X-5/1](../spec-src.md#L712) | auto | [`def apply_json_patch`](../conformance/remediation.py#L6) |
| [6/P-7/1](../spec-src.md#L728) | auto | [`repeat run gives the same output_hash`](../conformance/aeoi_conformance.py#L413) |
| [7.1/V-7/1](../spec-src.md#L750) | auto | [`expected error {exp_err}`](../conformance/aeoi_conformance.py#L345) |
| [7.1/V-7/2](../spec-src.md#L750) | auto | [`expected warning {w}`](../conformance/aeoi_conformance.py#L353) |
| [8.4/text/2](../spec-src.md#L859) | auto | [`def catalog(`](../conformance/binding/run.py#L45) |
| [8.4/AL-1/1](../spec-src.md#L862) | auto | [`def budget(`](../conformance/binding/run.py#L214) |
| [8.4/AL-2/1](../spec-src.md#L863) | auto | [`def budget(`](../conformance/binding/run.py#L214) |
| [8.4/AL-2/2](../spec-src.md#L863) | auto | [`def budget(`](../conformance/binding/run.py#L214) |
| [8.4/AL-3/1](../spec-src.md#L864) | auto | [`def budget(`](../conformance/binding/run.py#L214) |
| [8.4/AL-3/2](../spec-src.md#L864) | auto | [`def budget(`](../conformance/binding/run.py#L214) |
| [8.4/text/3](../spec-src.md#L866) | auto | [`def grounding(`](../conformance/binding/run.py#L121) |
| [8.4/text/4](../spec-src.md#L866) | auto | [`def grounding(`](../conformance/binding/run.py#L121) |
| [9.4/CF-2/2](../spec-src.md#L942) | auto | [`SI.unique(results)`](../conformance/aeoi_conformance.py#L612) |
| [9.4/CF-2/3](../spec-src.md#L942) | auto | [`def derived_id(`](../conformance/suite_identity.py#L26) |
| [9.4/CF-2/4](../spec-src.md#L942) | auto | [`unknown or unselected deviation IDs`](../conformance/aeoi_conformance.py#L458) |
| [9.4/CF-2/5](../spec-src.md#L943) | auto | [`same_out =`](../conformance/aeoi_conformance.py#L595) |
| [9.4/CF-2/6](../spec-src.md#L943) | auto | [`same_fp =`](../conformance/aeoi_conformance.py#L598) |
| [9.4/CF-3/1](../spec-src.md#L944) | auto | [`repeat run gives the same output_hash`](../conformance/aeoi_conformance.py#L413) |
| [9.4/CF-4/1](../spec-src.md#L949) | auto | [`operator identity matches manifest`](../conformance/aeoi_conformance.py#L328) |
| [9.4/CF-4/2](../spec-src.md#L950) | auto | [`expected warning {w}`](../conformance/aeoi_conformance.py#L353) |
| [9.4/CF-4/3](../spec-src.md#L951) | auto | [`fingerprint.request equals`](../conformance/aeoi_conformance.py#L362) |
| [9.4/CF-8/1](../spec-src.md#L971) | auto | [`every emitted E./W. code`](../conformance/aeoi_conformance.py#L335) |
| [9.4/CF-8/2](../spec-src.md#L972) | auto | [`receipt claim equals`](../conformance/aeoi_conformance.py#L407) |
| [9.4/CF-8/3](../spec-src.md#L974) | auto | [`receipt.method.id is a registered method`](../conformance/aeoi_conformance.py#L368) |
| [9.4/CF-9/1](../spec-src.md#L976) | gap | 部分覆盖，逐项见错误清单。未触发的声明须补反例或审核声明范围 |
| [9.4/CF-9/2](../spec-src.md#L976) | auto | [`passes validation [CF-9]`](../conformance/aeoi_conformance.py#L315) |
| [9.4/CF-9/3](../spec-src.md#L976) | auto | [`yields refinement_consistent`](../conformance/aeoi_conformance.py#L319) |
| [9.4/CF-10/1](../spec-src.md#L978) | auto | [`for mid in entries:`](../conformance/method_cases.py#L34) |
| [9.4/CF-10/2](../spec-src.md#L978) | gap | 运行器对全部方法使用同一规则，仍有算子缺数值规则，详见 method_coverage |
| [9.4/CF-11a/1](../spec-src.md#L995) | auto | [`test_component_sensitivity`](../conformance/tests/test_suite_identity.py#L63) |
| [10.100/PD-3/1](../profiles/10.100-pdepe.md#L7) | auto | [`E.DOMAIN.NON_PARABOLIC`](../rust/aeoi-numeric/tests/parity_pdepe.rs#L24) |
| [10.100/PD-5/1](../profiles/10.100-pdepe.md#L9) | auto | [`PDE spatial consistency reporting`](../conformance/rules_numeric.py#L39) |
| [10.18/OD-6/1](../profiles/10.18-ode.md#L36) | auto | [`fn od6_failure_depends_on_last_trial`](../rust/aeoi-numeric/tests/examples_numeric.rs#L1371) |
| [10.97/BMD-7/1](../profiles/10.97-bmd.md#L15) | auto | [`prof = _bmd_profile_ll`](../conformance/rules_bmd.py#L626) |
| [10.99/BV-6/1](../profiles/10.99-bvp.md#L10) | auto | [`BVP condition diagnostic`](../conformance/rules_bvp.py#L24) |
