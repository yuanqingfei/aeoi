# 维护中英文规范 · Editing both editions

[中文规范](../spec-v0.4.md) · [English specification](../spec-v0.4.en.md)

| 语言 / Language | 源稿 / Edit | 构建版 / Generated |
|---|---|---|
| 简体中文 | [spec-src.md](../spec-src.md) | [spec-v0.4.md](../spec-v0.4.md) |
| English | [spec-src.en.md](../spec-src.en.md) | [spec-v0.4.en.md](../spec-v0.4.en.md) |

两份源稿描述同一份核心协议。修改规则、索引、示例或版本时，在同一提交中更新两份源稿。用共同的章节锚点定位对应段落。两版保持一行对应一行，段落用空行分隔。保留条款号、规范关键词及其否定形式、行内代码、数字、链接目标和表格列数。中文项目资料如 profiles/ 仍由两版共用。

Both sources describe one core protocol. Change both in the same commit when editing requirements, the operator index, examples or version. Match sections by their explicit anchors. Keep one source line per corresponding line with blank lines between paragraphs. Preserve clause IDs, requirement keywords and negations, inline code, numbers, link targets and table columns. The two editions share operator profiles and other project materials, which are primarily in Chinese.

## 审校与构建 · Review and build

1. 在仓库根目录编辑两份源稿。核对适用条件、例外、量纲、误差界、证据范围与用户确认要求。审校自然语言含义需要人工判断。
2. 若目标清单改变，先改 `roadmap/targets.py` 并运行 `python3 roadmap/targets.py`。它同时生成两份分类汇总。
3. 完成双语审校后运行下列命令。若规范要求改变，逐条审核 `conformance/requirements.tsv`，再用 `python3 -I scripts/trace_requirements.py --write` 更新报告。
4. 一起提交两份源稿、两份构建版、`docs/spec-sync.json` 和受影响的报告。CI 在只读审校记录的模式下重新构建并检查差异。

1. Edit both sources from the repository root. Review conditions, exceptions, dimensions, error bounds, scope of evidence and confirmation requirements. Automated checks cannot establish semantic equivalence.
2. When target functions change, edit `roadmap/targets.py` and run `python3 roadmap/targets.py` first. This generates both summary tables.
3. After reviewing both editions, run the commands below. If requirements changed, review each affected mapping in `conformance/requirements.tsv` and regenerate reports with `python3 -I scripts/trace_requirements.py --write`.
4. Commit both sources, both generated editions, `docs/spec-sync.json` and affected reports together. CI rebuilds the editions without updating the review record and checks for differences.

```sh
python3 scripts/build_spec.py --sync
python3 scripts/build_spec.py
python3 -I scripts/test_spec_sync.py
python3 -I scripts/trace_requirements.py --check
```

`--sync` 为每节的中英文源文分别记录 SHA-256 摘要。若仅一版有变动，命令默认拒绝更新。仅修正错字等不影响含义的情况，在确认另一版无需修改后，按提示附加 `--review-unchanged sec-4-3`（替换成实际锚点，多个章节可重复指定）。这项确认不能跳过结构检查。请勿手改摘要文件。

`--sync` records a SHA-256 digest for each language per section. It normally rejects a change to only one edition. For a purely editorial fix such as a typo, verify that the other edition remains correct and append `--review-unchanged sec-4-3` using the affected anchor. Repeat for each affected section. This acknowledgment cannot bypass structural checks. Never edit the digests by hand.
