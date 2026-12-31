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
| [§4.1](../spec-v0.4.md#sec-4-1) | 33 | 6 | 27 | 0 | 0 |
| [§4.3](../spec-v0.4.md#sec-4-3) | 3 | 0 | 3 | 0 | 0 |
| [§4.4](../spec-v0.4.md#sec-4-4) | 9 | 9 | 0 | 0 | 0 |
| [§4.5](../spec-v0.4.md#sec-4-5) | 2 | 2 | 0 | 0 | 0 |
| [§4.6](../spec-v0.4.md#sec-4-6) | 4 | 3 | 1 | 0 | 0 |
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
| [§8.6](../spec-v0.4.md#sec-8-6) | 9 | 8 | 1 | 0 | 0 |
| [§9.2](../spec-v0.4.md#sec-9-2) | 5 | 0 | 5 | 0 | 0 |
| [§9.3](../spec-v0.4.md#sec-9-3) | 1 | 0 | 1 | 0 | 0 |
| [§9.4](../spec-v0.4.md#sec-9-4) | 27 | 16 | 9 | 0 | 2 |
| [§10](../spec-v0.4.md#sec-10) | 1 | 0 | 1 | 0 | 0 |
| [§12.3](../spec-v0.4.md#sec-12-3) | 4 | 0 | 4 | 0 | 0 |
| **第 10 章** | 127 | 5 | 122 | 0 | 0 |
| **总计** | 504 | 91 | 411 | 0 | 2 |

自动映射占 18.1%。可下载[追踪矩阵](../conformance/requirements.tsv)按证据类型筛选。

## CF-9 错误触发用例

按算子和错误码去重。统计 golden、领域反例和方法拒绝用例的静态预期，回放产生的次生错误不计入覆盖。运行报告的 error_coverage.observed 记录实测通过的用例 ID。详见[逐项清单](error-coverage.tsv)。

| 类别 | 声明 | 有用例 | 例外 | 缺口 |
|---|---:|---:|---:|---:|
| DOMAIN | 109 | 103 | 6 | 0 |
| INTERNAL | 104 | 0 | 0 | 104 |
| NUMERICAL | 96 | 33 | 0 | 63 |
| RESOURCE | 218 | 8 | 0 | 210 |
| VALIDATION | 921 | 393 | 0 | 528 |
| 总计 | 1448 | 537 | 6 | 905 |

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
| [0/text/3](../spec-src.md#L54) | auto | [`"const": true`](../schemas/manifest.schema.json#L133) |
| [2.1/M-1/1](../spec-src.md#L113) | auto | [`man_validator.iter_errors(m)`](../conformance/aeoi_conformance.py#L493) |
| [2.1/M-1/2](../spec-src.md#L113) | auto | [`manifest resource not readable`](../conformance/aeoi_conformance.py#L488) |
| [2.1/M-2/1](../spec-src.md#L114) | auto | [`domain.subdomain.name`](../schemas/manifest.schema.json#L27) |
| [3.2/U-6/1](../spec-src.md#L192) | auto | [`fn unknown_is_not_dimensionless`](../rust/aeoi-ops/tests/units.rs#L53) |
| [3.2/U-7/1](../spec-src.md#L193) | auto | [`fn declarations_and_legacy_values`](../rust/aeoi-ops/tests/units.rs#L21) |
| [3.2/U-8/1](../spec-src.md#L195) | auto | [`fn dose_transfer_is_recorded_and_guarded`](../rust/aeoi-ops/tests/units.rs#L78) |
| [3.2/U-9/1](../spec-src.md#L198) | auto | [`fn grid_time_and_closed_loop_basis`](../rust/aeoi-ops/tests/units.rs#L100) |
| [3.7/H-1/2](../spec-src.md#L257) | auto | [`same_in =`](../conformance/aeoi_conformance.py#L605) |
| [3.11/F-5/9](../spec-src.md#L348) | auto | [`def grounding(`](../conformance/binding/run.py#L121) |
| [3.11/F-5/10](../spec-src.md#L348) | auto | [`def grounding(`](../conformance/binding/run.py#L121) |
| [3.11/F-5/11](../spec-src.md#L348) | auto | [`def grounding(`](../conformance/binding/run.py#L121) |
| [3.11/F-5/12](../spec-src.md#L348) | auto | [`def grounding(`](../conformance/binding/run.py#L121) |
| [3.11/F-5/14](../spec-src.md#L348) | auto | [`def grounding(`](../conformance/binding/run.py#L121) |
| [3.11/F-5/15](../spec-src.md#L348) | auto | [`def grounding(`](../conformance/binding/run.py#L121) |
| [3.11/F-6/1](../spec-src.md#L350) | auto | [`def catalog(`](../conformance/binding/run.py#L45) |
| [3.11/F-6/2](../spec-src.md#L350) | auto | [`def repairs(`](../conformance/binding/run.py#L161) |
| [3.11/F-6/3](../spec-src.md#L350) | auto | [`def compact(`](../conformance/binding/run.py#L178) |
| [3.11/F-7/2](../spec-src.md#L353) | auto | [`def convention(`](../conformance/binding/run.py#L155) |
| [3.11/F-7/3](../spec-src.md#L353) | auto | [`def catalog(`](../conformance/binding/run.py#L45) |
| [3.11/F-7/5](../spec-src.md#L354) | auto | [`def catalog(`](../conformance/binding/run.py#L45) |
| [3.11/F-8/3](../spec-src.md#L357) | auto | [`def repairs(`](../conformance/binding/run.py#L161) |
| [3.11/F-8/4](../spec-src.md#L358) | auto | [`def repairs(`](../conformance/binding/run.py#L161) |
| [3.13/K-6/1](../spec-src.md#L407) | auto | [`def compact(`](../conformance/binding/run.py#L178) |
| [3.13/K-6/2](../spec-src.md#L407) | auto | [`def catalog(`](../conformance/binding/run.py#L45) |
| [3.13/K-6/3](../spec-src.md#L407) | auto | [`def catalog(`](../conformance/binding/run.py#L45) |
| [3.14/MS-6/1](../spec-src.md#L432) | auto | [`method rejection lists available methods`](../conformance/method_cases.py#L77) |
| [3.14/MS-6/2](../spec-src.md#L432) | auto | [`hard constraint not honoured`](../conformance/aeoi_conformance.py#L342) |
| [3.14/MS-7/1](../spec-src.md#L434) | auto | [`method_selection echoes policy`](../conformance/method_cases.py#L69) |
| [3.14/MS-10/1](../spec-src.md#L439) | auto | [`def policy(`](../conformance/binding/run.py#L199) |
| [4.1/E-1/1](../spec-src.md#L509) | auto | [`envelope validates against envelope schema`](../conformance/aeoi_conformance.py#L334) |
| [4.1/E-2/2](../spec-src.md#L510) | auto | [`"const": null`](../schemas/envelope.schema.json#L148) |
| [4.1/E-3/1](../spec-src.md#L511) | auto | [`"reproducibility"`](../schemas/envelope.schema.json#L81) |
| [4.1/E-12/2](../spec-src.md#L544) | auto | [`receipt claim equals`](../conformance/aeoi_conformance.py#L409) |
| [4.1/E-12/3](../spec-src.md#L544) | auto | [`receipt coverage matches manifest`](../conformance/aeoi_conformance.py#L407) |
| [4.1/E-13/1](../spec-src.md#L545) | auto | [`E-13 unreliable fields`](../scripts/validate_examples.py#L30) |
| [4.4/CP-1/1](../spec-src.md#L605) | auto | [`fn reject_forged_or_ambiguous_bindings`](../rust/aeoi-ops/tests/composition.rs#L85) |
| [4.4/CP-2/1](../spec-src.md#L606) | auto | [`overlapping_targets`](../rust/aeoi-ops/tests/composition.rs#L101) |
| [4.4/CP-3/1](../spec-src.md#L607) | auto | [`fn guard_descendants_and_recheck`](../rust/aeoi-ops/tests/composition.rs#L40) |
| [4.4/CP-4/1](../spec-src.md#L608) | auto | [`def test_block_and_recheck`](../conformance/tests/test_composition.py#L126) |
| [4.4/CP-5/1](../spec-src.md#L609) | auto | [`fn non_overlapping_field`](../rust/aeoi-ops/tests/composition.rs#L66) |
| [4.4/CP-6/1](../spec-src.md#L610) | auto | [`solve_continuous_are(A`](../conformance/tests/test_composition.py#L76) |
| [4.4/CP-7/1](../spec-src.md#L611) | auto | [`self.assertEqual(node["chain"]`](../conformance/tests/test_composition.py#L66) |
| [4.4/CP-8/1](../spec-src.md#L612) | auto | [`fn accuracy_target_gates_the_consumer`](../rust/aeoi-ops/tests/composition.rs#L146) |
| [4.4/CP-9/1](../spec-src.md#L613) | auto | [`def test_accuracy_target_and_notices`](../conformance/tests/test_composition.py#L138) |
| [4.5/UN-1/1](../spec-src.md#L637) | auto | [`fn independent_uncertainty_categories`](../rust/aeoi-ops/tests/units.rs#L136) |
| [4.5/UN-2/1](../spec-src.md#L638) | auto | [`fn profile_limits_follow_the_bound_input_only`](../rust/aeoi-ops/tests/units.rs#L167) |
| [4.6/AC-1/1](../spec-src.md#L652) | auto | [`test_requests`](../conformance/tests/test_accuracy.py#L36) |
| [4.6/AC-2/1](../spec-src.md#L653) | auto | [`test_scope`](../conformance/tests/test_accuracy.py#L121) |
| [4.6/AC-4/1](../spec-src.md#L655) | auto | [`test_actions`](../conformance/tests/test_accuracy.py#L129) |
| [5.2/X-5/1](../spec-src.md#L726) | auto | [`def apply_json_patch`](../conformance/remediation.py#L6) |
| [6/P-7/1](../spec-src.md#L742) | auto | [`repeat run gives the same output_hash`](../conformance/aeoi_conformance.py#L418) |
| [7.1/V-7/1](../spec-src.md#L764) | auto | [`expected error {exp_err}`](../conformance/aeoi_conformance.py#L347) |
| [7.1/V-7/2](../spec-src.md#L764) | auto | [`expected warning {w}`](../conformance/aeoi_conformance.py#L355) |
| [8.4/text/2](../spec-src.md#L873) | auto | [`def catalog(`](../conformance/binding/run.py#L45) |
| [8.4/AL-1/1](../spec-src.md#L876) | auto | [`def budget(`](../conformance/binding/run.py#L214) |
| [8.4/AL-2/1](../spec-src.md#L877) | auto | [`def budget(`](../conformance/binding/run.py#L214) |
| [8.4/AL-2/2](../spec-src.md#L877) | auto | [`def budget(`](../conformance/binding/run.py#L214) |
| [8.4/AL-3/1](../spec-src.md#L878) | auto | [`def budget(`](../conformance/binding/run.py#L214) |
| [8.4/AL-3/2](../spec-src.md#L878) | auto | [`def budget(`](../conformance/binding/run.py#L214) |
| [8.4/text/3](../spec-src.md#L880) | auto | [`def grounding(`](../conformance/binding/run.py#L121) |
| [8.4/text/4](../spec-src.md#L880) | auto | [`def grounding(`](../conformance/binding/run.py#L121) |
| [8.6/NG-2/1](../spec-src.md#L895) | auto | [`NG-2`](../conformance/capability_check.py#L107) |
| [8.6/NG-3/1](../spec-src.md#L896) | auto | [`NG-3`](../conformance/capability_check.py#L80) |
| [8.6/NG-4/1](../spec-src.md#L897) | auto | [`NG-4`](../conformance/capability_check.py#L61) |
| [8.6/NG-4/2](../spec-src.md#L897) | auto | [`NG-4/call`](../conformance/capability_check.py#L67) |
| [8.6/NG-5/1](../spec-src.md#L898) | auto | [`NG-5`](../conformance/capability_check.py#L20) |
| [8.6/NG-6/1](../spec-src.md#L899) | auto | [`NG-6`](../conformance/capability_check.py#L19) |
| [8.6/NG-7/1](../spec-src.md#L900) | auto | [`NG-7`](../conformance/capability_check.py#L129) |
| [8.6/NG-8/1](../spec-src.md#L901) | auto | [`NG-8`](../conformance/capability_check.py#L123) |
| [9.4/CF-2/2](../spec-src.md#L973) | auto | [`SI.unique(results)`](../conformance/aeoi_conformance.py#L621) |
| [9.4/CF-2/3](../spec-src.md#L973) | auto | [`def derived_id(`](../conformance/suite_identity.py#L26) |
| [9.4/CF-2/4](../spec-src.md#L973) | auto | [`unknown or unselected deviation IDs`](../conformance/aeoi_conformance.py#L467) |
| [9.4/CF-2/5](../spec-src.md#L974) | auto | [`same_out =`](../conformance/aeoi_conformance.py#L604) |
| [9.4/CF-2/6](../spec-src.md#L974) | auto | [`same_fp =`](../conformance/aeoi_conformance.py#L607) |
| [9.4/CF-3/1](../spec-src.md#L975) | auto | [`repeat run gives the same output_hash`](../conformance/aeoi_conformance.py#L418) |
| [9.4/CF-4/1](../spec-src.md#L980) | auto | [`operator identity matches manifest`](../conformance/aeoi_conformance.py#L330) |
| [9.4/CF-4/2](../spec-src.md#L981) | auto | [`expected warning {w}`](../conformance/aeoi_conformance.py#L355) |
| [9.4/CF-4/3](../spec-src.md#L982) | auto | [`fingerprint.request equals`](../conformance/aeoi_conformance.py#L364) |
| [9.4/CF-8/1](../spec-src.md#L1002) | auto | [`every emitted E./W. code`](../conformance/aeoi_conformance.py#L337) |
| [9.4/CF-8/2](../spec-src.md#L1003) | auto | [`receipt claim equals`](../conformance/aeoi_conformance.py#L409) |
| [9.4/CF-8/3](../spec-src.md#L1005) | auto | [`receipt.method.id is a registered method`](../conformance/aeoi_conformance.py#L370) |
| [9.4/CF-9/1](../spec-src.md#L1007) | gap | 部分覆盖，逐项见错误清单。未触发的声明须补反例或审核声明范围 |
| [9.4/CF-9/2](../spec-src.md#L1007) | auto | [`passes validation [CF-9]`](../conformance/aeoi_conformance.py#L317) |
| [9.4/CF-9/3](../spec-src.md#L1007) | auto | [`yields refinement_consistent`](../conformance/aeoi_conformance.py#L321) |
| [9.4/CF-10/1](../spec-src.md#L1009) | auto | [`for mid in entries:`](../conformance/method_cases.py#L34) |
| [9.4/CF-10/2](../spec-src.md#L1009) | gap | 运行器对全部方法使用同一规则，仍有算子缺数值规则，详见 method_coverage |
| [9.4/CF-11a/1](../spec-src.md#L1026) | auto | [`test_component_sensitivity`](../conformance/tests/test_suite_identity.py#L63) |
| [10.100/PD-3/1](../profiles/10.100-pdepe.md#L7) | auto | [`E.DOMAIN.NON_PARABOLIC`](../rust/aeoi-numeric/tests/parity_pdepe.rs#L24) |
| [10.100/PD-5/1](../profiles/10.100-pdepe.md#L9) | auto | [`PDE spatial consistency reporting`](../conformance/rules_numeric.py#L39) |
| [10.18/OD-6/1](../profiles/10.18-ode.md#L36) | auto | [`fn od6_failure_depends_on_last_trial`](../rust/aeoi-numeric/tests/examples_numeric.rs#L1379) |
| [10.97/BMD-7/1](../profiles/10.97-bmd.md#L15) | auto | [`prof = _bmd_profile_ll`](../conformance/rules_bmd.py#L626) |
| [10.99/BV-6/1](../profiles/10.99-bvp.md#L10) | auto | [`BVP condition diagnostic`](../conformance/rules_bvp.py#L24) |
