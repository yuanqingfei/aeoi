# AGENTS.md

给在本仓库工作的 AI agent（Claude Code、Codex 等）的入口说明。完整流程见 [`.claude/skills/aeoi-operator-workflow/SKILL.md`](.claude/skills/aeoi-operator-workflow/SKILL.md)；本文件只列最要紧的几条。

## 这是什么
AEOI（AI Engineering Operator Interface Spec）是叠加在 MCP 之上的工程计算语义层：规范（核心协议 `spec-src.md` / `spec-src.en.md` → `spec-v0.4.md` / `spec-v0.4.en.md`，算子契约 `profiles/`，参考实现说明 `docs/reference-impl.md`，历史 `CHANGELOG.md`）、Rust 参考实现（`rust/`）、golden 参考数据（`golden/`）、示例（`examples/`）和跨实现一致性套件（`conformance/`）。参考值来自 python-control / numpy / scipy / mpmath，**不是 MATLAB**。

## 当前状态从哪里看
- `CHANGELOG.md` 的最新一节（做了什么、为什么、结果数字）和规范 12.2「下一步」。
- **交接文档 [`HANDOFF.md`](HANDOFF.md)**：当前状态、作者的规则与决定、待办、教训。动手前先读；每个里程碑后更新并随提交推送（作者 2026-12-15：交接文档放进仓库，方便任何 AI 接手）。claude.ai Project 里的 `claude/aeoi-handoff.md` 是它的副本。

## 必须遵守
1. **提交、推送不必等作者确认（作者 2026-11-25 授权），但每个里程碑都要提交并推送，不留未推送的提交。打 tag / 正式发布（GitHub Release、MCP 目录）仍要作者当次同意。**
2. 每个新算子同时带：schema（经 `scripts/write_manifests.py`）、Rust 实现、golden（`scripts/golden/gen_golden_<op>.py`）、示例与 `parity.yaml`、一致性规则与代理变异；它逼出的规范问题写进规范和 Changelog。一次 1–2 个算子。
3. 一致性容差来自套件，不来自被测实现自报的值（CF-6）。有数值规则的算子 ≥ 全部算子的 30%。
4. 验证一律看**退出码**，不要只看输出的最后一行。
5. `scripts/write_manifests.py` 是 manifest 与 I/O schema 的唯一来源；不要手改 `examples/*/manifest.json`、`*.schema.json`。
6. 手写的解析解（golden 的真值）要用独立的高精度方法交叉核对。
7. 推送后查看 CI 结果（`gh api repos/yuanqingfei/aeoi/actions/runs`）。Pages 的冒烟测试曾连续失败 5 次没人发现。`check` 工作流（`.github/workflows/check.yml`，v0.4.44 起）在每次推送时检查：生成文件（manifest / schema、`spec-v0.4.md`、roadmap）与各自的唯一来源一致、示例与 golden 通过 schema 校验，并跑全部 Rust 测试、一致性套件与变异测试。它失败时先修好再继续；手改生成文件会被它拦下。
8. 不要引入依赖系统数学库或按 CPU 分派内核的计算路径（规范 2.1 M-7a）：超越函数经 `aeoi-libm` 走编入的 Rust `libm`，矩阵乘法用 `rust/vendor/matrixmultiply` 的通用内核。
9. **算子之间复用必须调用同一内核**（规范 11.5 RI-1，作者 2026-11-25）：一个算子用到另一个算子的计算（线性方程组、QR、SVD、特征分解……），调用 `aeoi-core::kernels` 里那个算子所基于的代码，不得另写一份，也不得改调 nalgebra 等外部库的同类功能。新内核放进 `aeoi-core::kernels`，算子只做校验、输出与后置条件。
10. 目标：约 100 个常用工程计算函数（规范 12.3 的清单与依赖层，唯一来源 `roadmap/targets.py`），按依赖层自底向上实现。v0.5.0 已于 2026-12-16 发布（111 个目标全部完成）；之后打 tag 仍要作者当次同意（作者 2026-11-25；2026-12-13 目标由 102 个增至 115 个；2026-12-15 把 griddata、ode15s、bvp4c、pdepe 四个大项推迟到 v0.5 之后，目标改为 111 个）。v0.5 发布后先做剂量-反应 / BMD（规范 12.3 末尾）；v0.5.1 / v0.5.2 完成其前置条件（`lsqnonlin`/`lsqcurvefit` 的边界、活动集、列缩放、初值投影与 `lambda`）；**v0.5.3 已实现 `stats.doseresponse.bmd`（10.97，102 个算子、44 个内核）**。v0.5.5 / v0.5.6 草案已完成 griddata、ode15s、bvp4c、pdepe 首版（115 项、105 个算子）。**v0.7.0 于 2026-12-21 发布：规范 8.6 能力协商、`sdk/python` 第三方 SDK、第二实现补到 30 个算子；9.2 G-7 规定线协议标识何时升（仍是 `aeoi/0.4`）。**BMDS 3.x/pybmds 实际输出待补 golden 对照。

## 验证
```bash
cd rust && cargo test --workspace --release && cargo build --release -p aeoi-mcp -p aeoi-ops && cd ..
python3 scripts/write_manifests.py && git status          # 不应有意外改动
python3 scripts/validate_examples.py; echo $?             # 0
python3 -I conformance/aeoi_conformance.py run --impl rust/target/release/aeoi-mcp --report /tmp/c.json; echo $?
python3 -I conformance/tests/test_runner_catches_mutants.py; echo $?
python3 scripts/build_spec.py && python3 -I scripts/test_spec_sync.py
git checkout reports/parity-python-control*.json  # 测试会改写它们
```

## 语言
与作者用中文交流，代码注释英文。核心规范中英文同步维护，适用于正文、条款、示例、版本及第 10 章索引。编辑 `spec-src.md` 与 `spec-src.en.md`，按 [双语维护流程](docs/spec-editing.md) 逐节审校，再运行 `python3 scripts/build_spec.py --sync`。同一提交包含两份源稿、两份构建版及 `docs/spec-sync.json`。不要直接修改构建版或摘要文件。
