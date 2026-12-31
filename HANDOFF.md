# AEOI 交接文档（HANDOFF）

## 模型实验成本控制（长期有效）

1. 本地数值核验、性能测试、回归和离线回放不限题量。优先复用已有答卷与本地工具，先确认是否确实需要新模型响应。
2. 任何新付费模型实验都须先得到作者对本轮的明确授权。历史授权、已有密钥、脚本可用或低于预算均不代表已授权。禁止自动续跑、补发或切换到未授权模型。
3. 默认选低价模型。协议迭代优先选 20–50 道代表题，跨模型比较建议 30–100 道，重要版本发布前建议 100–200 道。常规示例为 30 题、单模型、两个条件，每请求约 1,000 输入和 100 输出 token，共约 66,000 token。精简输入前确认必要证据完整，小样本不能用于声称极低错误率。
4. 单轮默认上限为 **100,000 个输入加输出 token**，跨模型、条件、试调用和重试合计。超出须事先获得作者明确的更高预算。作者指定的请求、金额、模型和 token 限制同时生效，先到即停。
5. 调用前向作者列出题量、模型、条件、最大请求数、输入估算、输出上限、合计 token 和按当前费率估算的费用及币种。费率或计数有不确定性须说明，不能假设缓存优惠。授权后按剩余预算分批执行，为在途请求和输出预留额度，无法保证不超限时停止。
6. 遇支付错误或持续限流暂停并报告，不自动重试。结束时记录实发、失败、未发送、实际返回用量和费用依据，区分估算与账单。不得记录密钥。

## 接手入口

### P8.3 交接中 · 2026-12-30

作者要求先做 7 道 roots 预算未决，再跑 1,008 题，**暂时禁止调用 DeepSeek**。作者随后要求交接。已完成两轮专项，**全量尚未运行**，没有后台任务。最后完成的代码里程碑为 P8.2 `82307c0`。本次仅提交交接说明，P8.3 仍在本机工作区。

**先确认工作区**。在 `C:\D\projects\aeoi` 查看 `git status --short`。若已有 `eval/reliability/p83_rings.py` 和下述改动，直接继续，不要重复应用补丁。异机只拉 main 不含草稿，需一并取得本地 `p83-handoff-82307c0.patch`。在代码与 82307c0 一致的干净工作区先 `git apply --check p83-handoff-82307c0.patch`，通过后再 `git apply p83-handoff-82307c0.patch`。补丁含以下 10 个文件，勿把补丁本身或其他未跟踪文件一起提交。

- `rust/aeoi-core/src/kernels/spectral_check.rs` 和同目录的 `spectral_check/structured.rs`。常规超预算且仅有五个非零项，指数为 0、k、2k、3k、4k 时复用 zᵏ。沿用 Rouché 相对盘，导数和余项用原指数。按单根清分母，比较盘间距时还原公共尺度。严格证明才能给出 `quartic_power_disks`，不假定四个半径互异。估算 48n² 乘已有位宽因子，维持 128 次和 150 万上限。48 是工作量估值，需在报告说明依据及局限。
- `scripts/write_manifests.py`、`conformance/reference_versions.json`、`examples/fit.poly.roots/{manifest,input.schema}.json`。草稿版本 0.11.0，已由生成器更新，**响应示例和契约仍是 0.10.0**，提交前必须同步。
- `eval/reliability/p82_sturm.py` 抽出共用 paired，`eval/reliability/p83_rings.py` 对照 `reports/p82-sturm.jsonl`。沿用冻结题库哈希、120 位解析因子核验，专项再由 200 位 mpmath 独立从系数求四次方程、展开全部分支、检查残差和按重数匹配。
- `reports/p83-focus.jsonl` 为初版，`reports/p83-local.jsonl` 为优化版。各轮每版每题交替测 5 次，先算每题中位数，再算配对增量。两轮均 4 达标（100、128、136、144）、3 超标（124、132、140），冲突 0/7。增量中位数 3.46 → 1.75 ms，最大 48.96 → 15.00 ms。优化轮 7 题耗时中位数合计，旧版 20.21 ms，新版 47.88 ms。旧版直接未决。release 构建通过，aeoi-core 130、aeoi-numeric 128 项库测试通过。

**下一步先跑全量**。以下命令在仓库根目录 WSL bash 运行。本机临时环境和旧版二进制可能随重启消失。若缺失，重建 P8 Python 环境，用独立目录从 82307c0 构建 release aeoi-mcp 作为 BASE，切勿用当前新版冒充基线。

```bash
set -e
source /tmp/aeoi-testing/bin/activate
BASE=/tmp/aeoi-four.nB0Alp/base
test -x "$BASE"
(cd rust && cargo build --offline --release -p aeoi-mcp -p aeoi-ops)
out=$(mktemp -d)
python3 eval/reliability/p83_rings.py --base "$BASE" --out "$out/focus.jsonl"
python3 eval/reliability/p83_rings.py --base "$BASE" --full --out "$out/full.jsonl"
echo "$out"
```

1. 核对 1,001 道非专项精度记录不变，全部结果、状态、警告和精度以外的 trust 不变，逐题与独立参考比对。若通过，预计 474 达标、520 超标、14 未决（994/1,008）。**这是推算，未实测**。保存全量 JSONL 和报告，区分回归与全新盲测。
2. 更新 `profiles/10.34-roots.md`、`docs/adaptive-review.md` 双语说明。用 release aeoi-call 对 5 个 roots 请求重新生成响应，核对 status 和 result 不变，保留原 timing。运行生成器、示例校验、精度协议测试和六算子一致性套件，参照 AGENTS.md。补 CHANGELOG、实验 README 及本节，按文件提交、推送并检查 CI。
3. 作者关心适用范围。105 个算子输入 schema 中只有 solve、lstsq、inv、eig、svd、roots 六个声明 `target_relative_error`。P8 覆盖率只针对这六个的样本。§4.6 的三态、证据和预算机制可复用，每个接入算子还需指定字段、度量、参考与零值规则并验证。共享求根内核的 `control.lti.poles_zeros` 尚未接入该证明。建议下一步先梳理同类算子的复用范围，避免逐个照搬或宣称全库覆盖。

### 已完成的里程碑

P8.2 已完成[三对角精确 Sturm 复核](reports/p82-sturm.md)。先测 16 题，后回归 1,008 题，470 达标、517 超标、21 未决，明确判断冲突 0/987。eig 剩余两道超尺寸及稠密 p8-eig-106。维持 128 阶和 150 万工作量上限。全程离线，未调用模型。下一步建议 P8.3 先验证 7 道四环 roots 预算未决，再做全套本地回归。

P8.1 已完成[离线分析和 MCP 适配](reports/p81-evidence.md)，本轮没有任何付费模型调用。583 份旧 lstsq 答卷中 340 份对应缺失阈值证明，其中 189 份误报一致。成功的 lstsq MCP 响应在摘要和 `_meta["aeoi/cutoff_review"]` 标明状态，未执行和未决均输出 unknown。1,008 道本地对照确认原始信封除计时外一致。模型行为改善未实测。旧 P8 请求哈希回放须使用 1f9cc56 对应的旧二进制和 --replay-server。禁止使用旧付费授权。

P8 已完成本地盲测，模型试验因 HTTP 402 提前停止。见[结果和复现](reports/p8-1008.md)。07168e7 先冻结 1008 题，随后测试 e0c6598。465 达标、506 超标、37 未决，覆盖率 96.33%，明确判断冲突 0/971，120 与 200 位一致。复核证据增量中位数 0.443 ms，P95 16.133 ms。新增评测未改核心规范或算子。

Flash 与 V4 Pro 计划各 2016 次，实际发出 1770 和 1796 次。收到 3476 份，四组完整 552 题，摘要前置使三态遵循分别从 509 和 535 提高至 552。缺少阈值证明时 Flash 两组都在 57/57 题误称一致。只用 --replay，不补发、不复用本轮授权。两款均为 DeepSeek，跨厂商仍待验证。

P8 已公开，不再用于新盲测。下文为历次回归记录。

P7 已完成。[504 题和判分方案](eval/reliability/p7-protocol.md)于 c3a446f 先冻结，被测实现 2ad99e6。[结果与复现](reports/p7-504.md)显示 414/504 明确，错误 0/414，90 未决。120 和 200 位参考一致。自动复核解决 163/171，精度证据增量中位 0.315 ms，P95 8.514 ms。DeepSeek Flash 调用 1008 次，4 次网络失败，500 完整配对中遵循率从 86.4% 提高至 100%。保留前置摘要。回放使用 --replay，不要重复计费。

[P7.1 和 P7.2 结构证明](reports/p7-structured.md)已完成，先验证 63 题，再回归 504 题。新增 eig 36 和 roots 27 个明确判断，合计 235 达标、242 超标、27 未决，0/477 与独立参考冲突。旧 P7 模型回放要用 ec2237a 对应二进制。P7 数据已用于开发，后续衡量泛化须冻结新题。

[P7.3 分块逆矩阵](reports/p7-inverse.md)已完成。以 1d6c827 为基线，7 道超预算题全部解决（6 达标、1 超标）。504 题回归 241 达标、243 超标、20 未决，明确 96.03%，与 120 位参考冲突 0/484。inv 的 84 道复核增量合计降低 93.72%，增量中位数略升。实现保留 25–64 阶残差界优先级，使用实际非零图和全局列和。不要把块内相对误差取最大作为全局相对误差。

[P7.4 截断和原问题精度](reports/p7-lstsq.md)已完成。基线 c38c472。先验证 12 题（1 达标、11 超标），再回归 504 题（242 达标、254 超标、8 未决），明确 98.41%，冲突 0/496。lstsq 0.10.0 的 `accuracy_assessment.reference_problem=original_minimum_norm` 始终针对原矩阵。LM-9 检查阈值保留秩，LM-4 截断残差和最小范数检查继续生效。8 个秩不符样本全部按阈值正确保留。原问题误差都超标，独立截断参考仅 4 个超标。不要把这两种误差混用。

P7 回归余 6 道 129 阶边界及 2 道根盘未决。旧实验重放请使用各自版本的二进制。

**P0 至 P7 已完成，均未发布。** 本页下半部保留历次记录，旧的“下一步”、上限和版本号按当时背景理解。

先读 [AGENTS.md](AGENTS.md) 和[算子工作流](.claude/skills/aeoi-operator-workflow/SKILL.md)，再检查 `git status --short` 和 `git log -5 --oneline`。多人可能同时更新 main。不要覆盖工作区未跟踪文件，不要把外部交接副本当作仓库现状。每个里程碑更新本文件和变更记录，提交、推送并检查 CI。打 tag 和正式发布仍需作者当次同意。

### 当前可验证的状态

- 线协议为 `aeoi/0.4`，核心精度判断见 [§4.6](spec-src.md)。本轮尚未正式发布。`solve`、`roots`、`lstsq`、`eig` 算子版本为 0.10.0，`inv` 为 0.9.0，`svd` 为 0.8.0。算子、规范草案、线协议分别版本化。
- P4 之前的 [300 题回归](reports/extended-60.md)中 151 道达标、143 道超标、4 道未决、2 道保护性停止。294 个明确判断均与 120 位独立参考一致。**98% 是已知题的覆盖率**。这套题已用于开发，不再作为新盲测。上轮本地通过 284 项 Rust 测试、309 项六算子一致性检查和 2704 个 golden 请求校验。基线 [check](https://github.com/yuanqingfei/aeoi/actions/runs/52772364442) 和 [pages](https://github.com/yuanqingfei/aeoi/actions/runs/52772364501) 均通过。
- [P0/P1 精确秩](reports/rank-14.md)区分数学秩和数值秩。[P3/P2 预算](docs/adaptive-review.md)先尝试低成本证明，再按形状、运算量与位宽决定是否精算。普通扩展上限 128，预算 1,500,000 单位，不保证毫秒时限。
- P6 后旧 300 题只剩 `blind-lstsq-20/39/40` 因截断改变秩而未决。不要为提高覆盖率而取消截断或放宽目标。

## P6 已完成 · 多项式根簇证明

[回归报告](reports/cluster-300.md)和[脚本](eval/reliability/cluster_panel.py)。与 P5 的 `cc94c7d` 对比，原 300 题只有 `blind-roots-28` 从未决变为超标。该题为 24 次，实际瓶颈是模长界和精度边界。默认明确 295/300，开启 solve 精确回退后 297/300。另用 21 个精确构造的多项式、84 个请求验证根簇内外盘计数和共轭中点，全部与有理数枚举一致。保留原求根器、警告及证据。历史 DeepSeek 提示哈希包含算子版本，应在对应历史提交回放。

下一项建议 P7。先冻结至少 500 道新题及判分规则，再运行候选实现。覆盖 35–128 阶预算边界、密集根簇、实重根、误差阈值附近和应当弃权的输入。原 300 题和本次 84 个请求都是开发回归。

## P5 已完成 · 宽矩阵精确复核性能

[报告](reports/wide-lstsq.md)和[离线脚本](eval/reliability/wide_panel.py)。以 P4 的 `6bf6eb8` 为基线。Rust `review_system` 对 m < n 走 `review_wide`，在行空间内对 AAᵀ 做精确消元，存在不相容右端时再解较小的整数法方程。保留原准入预算、秩检查、SVD 解和告警，算子版本与 P4 开关均不变。

- 20 道宽矩阵题各测 7 轮，中位数合计 212.14 → 12.57 ms。120 道构造题含 60 道秩亏，判定与 120 位 SVD 一致。两种回退配置的 300 题记录与 P4 字节相同。Rust core、numeric 与数值示例共 294 项通过，一致性检查 5853 项通过、354 项跳过、0 失败。

## P4 已完成 · solve 精确求解回退

`linalg.system.solve` 0.10.0 新增 `fallback: none | exact`，缺省 `none`（[LS-10](profiles/10.19-linsolve.md)，[报告](reports/fallback-300.md)）。

- **触发**：只在显式开启、m > n 且 QR 秩检查停止时。`target_relative_error` 单独给出不启用，方阵、欠定、`lstsq` 与已接受的解都不变。接口按任务卡的建议定为显式选项，**待作者确认**。
- **内核**：`inverse_check.rs` 的 `exact_least_squares` 返回共享的精确解（分子矩阵、公分母、秩），同一次消元用于求解、舍入和核验。`review_system` 与它共用 `normal_system` 和 `reduce`。预算在任何阶数都先计算，消元逐行检查超时。
- **结果**：两题由停止变为达标，误差 3.62e-17 与 2.96e-17，返回值与独立 Fraction 解逐位相同。300 题关闭时与 `262ffe4` 相同，开启后 153 / 143 / 4 / 0，误判 0。
- **验证入口**：`PYTHONPATH=eval/reliability python3 eval/reliability/fallback_panel.py`，加 `--before <262ffe4 的二进制>` 跑 300 题配对，加 `--stress N`、`--timing` 跑压力与计时。`rank_panel.py`、`extended_panel.py` 仍验证缺省停止。
- **已知限制**：接近预算上限的 100×70 约 2.1 秒。精确求解不降低对输入误差的敏感性，始终附病态警告。
- **第二实现**：LS-9、LS-10 部分由本次参考实现的同一作者另写，算法与代码独立，但不是隔离编写，已在其 manifest 注明。
- 仓库内的 `aeoi-engineering-compute` 技能已加说明。该选项尚未发布，账户技能等发布后再更新。

后续候选：P7 新冻结至少 500 题、P8 跨模型验证。

## 历史记录

以下按原文保留历次结论、作者决定和环境经验。需要继续精度工作时，以文首任务卡和当前仓库为准。

P3、P2 已完成

[超限题回归](reports/extended-60.md)与[工作量规则](docs/adaptive-review.md)。旧版 f2f7180、低成本证明 e324384、完整版本的明确数依次是 0、8、60。全量 294/300 明确，120 位独立复算未发现冲突。DeepSeek Flash 120 次请求，2 次网络失败。完整配对 58 题中结构化组正确 55 道，摘要组 58 道。历史 rank-14 答卷请在 f2f7180 回放。solve 与 lstsq 升到 0.9.0，其余四个精度算子升到 0.8.0。未发布。

P3 阶段对照快照。精确比例消去确认两个 25×2 对照矩阵秩为 1。60 道旧超限题中，逆矩阵残差界确证 6 道达标、2 道超标。此提交用于分阶段计时，六算子的契约和生成产物随 P2 统一升级，尚未发布。

2026-12-30 · 精确秩复核

[十题回归和 DeepSeek 配对实验](reports/rank-14.md)。Rust 两个算子升至 0.8.0，LS-9 和 LM-8。LU/QR 数值秩检查失败时，只有确证秩亏才报 E.NUMERICAL.SINGULAR，否则报 E.NUMERICAL.RANK_UNRELIABLE，仍停止求解。SVD 保留秩与精确秩相符时可复核目标，警告和截断不变。十题全部满秩，五题超标、三题未决、两题停止。原 100 道系统题的明确判断 70 → 75。DeepSeek 原题两项一致 9/10 与 10/10，另有四道控制题。旧答卷保留动态计时哈希，回放限制见报告。未发布。

2026-12-30

[盲测报告](reports/blind-300.md)已完成。ef12c9f 冻结题目，eb32464 被测。自动复核将明确判断从 111 提升至 229，全量 76.33%，范围内 95.42%，明确结论与独立参考冲突 0/229。每新增判断约 4.28 ms。DeepSeek Flash 596 次尝试，16 次网络失败未补跑。完整配对 283 题，结构化与摘要组分别遵循 249、283 次。优先修正 solve 对数值秩和精确秩的混淆，盲测题已曝光，后续仅作回归。

2026-12-30：在运行前冻结[300 题盲测与计时方案](eval/reliability/blind-protocol.md)，被测实现 eb32464。60 道越界题纳入全量分母。

2026-12-30

六个算子升至 0.7.0，线协议仍为 aeoi/0.4。指定精度时，17 至 24 扩大精确复核预算，首轮复圆盘未决时用二次根式比较或收紧模长界。最多升级一次，`accuracy_assessment.recheck` 记录原因和方法，仍无证明则保留未决。未打 tag。

[原题回归与 DeepSeek Flash 配对实验](reports/accuracy-review-108.md)先验证旧版 32 道未决题（17 达标、15 超标），再验证全部 108 题。明确判断 76 → 108，均与独立复算一致。216 次请求，结构化组 101/108、摘要组 108/108，误采纳均为零。此题集已经用于改进算法，下一轮泛化评估应另行冻结新题。Rust 278 项、六算子一致性 309 项和 2704 个 golden 请求通过。

2026-12-29：[108 题实验](reports/accuracy-108.md)已完成。协议 f7fa0fa、冻结方案 4663dbf。DeepSeek Flash 216 次调用共 504296 token，无补跑。离线回放哈希和评分一致。仅结构化与前置摘要的三态遵循次数分别为 91、108，误采纳均 0，误拒绝 8、0，复核 20、32。独立 100 位复算确认 76 个明确结论，32 个未决中 17 达标、15 超标。不要把遵循度当成数值正确率。

2026-12-29：按作者要求冻结 108 道新题，每个算子 18 道。见 [配对实验方案](eval/reliability/holdout-protocol.md)。离线核验通过，实际达标 57 道、超标 51 道。此提交在模型调用前创建。

2026-12-29：按作者要求，三态精度判断进入 v0.8.0-draft 核心协议 §4.6，增补 §8.6 能力协商、共享 schema、SDK 构造函数和 CI 测试。沿用六个算子现有路径和 aeoi/0.4。规范 502 项中 88 项有自动入口，AC-3 数学证据充分性仍需逐项审核。Rust core 105 项、SDK 6 项、能力协商 11 项、跨算子 3 项、双语同步、示例和 2704 个 golden 请求校验通过。未打 tag，未发布。

2026-12-29：roots 0.6.0 完成 RT-9，六个算子均已支持可选精度判断。共享多项式内核保留非单位首项，逐根匹配重数，复核范围为 1 至 16 次且目标小于 1。225 项 Rust 单测、50 项示例、148 项相关一致性、2704 个 golden 请求、双语同步及 roots 32 组和 eig/svd 32 组独立参考对照均通过。DeepSeek Flash 12 次，三态遵循率仅结构化 4/6、摘要 6/6；差异两题均实际达标，详见[答卷与说明](eval/reliability/README.md)。

2026-12-29：eig、svd 0.6.0 增加谱值精度目标（EG-8、SV-8），范围为 /values 与 /s。逐项相对误差，真零要求精确零，维度 ≤ 16 且目标小于 1。一般矩阵圆盘无法分离时保留 inconclusive。向量和子空间沿用原检查，没有新增前向精度保证。两库 224 项单测、50 项示例、107 项一致性、2704 个 golden 请求、双语同步及 32 组独立高精度对照通过。DeepSeek Flash 共 12 次，结构化和前置摘要各 6/6，详见[报告](eval/reliability/README.md)。后续 roots 待实施。

2026-12-29：精度目标首批推广到 solve 和 lstsq 0.6.0（LS-8、LM-7）。维数及右端数上限 16，按相对矩阵 1 范数精确比较。最小范数用零空间约束，秩截断改变问题时弃权。两库 221 项单测、50 项数值示例、三算子 161 项一致性、2704 个 golden 请求及双语同步校验通过。100 位 SVD 交叉检查含多右端与秩亏。DeepSeek Flash 共 12 次，按三态遵循度计分 4/6 和 5/6，17 行均值题模型实际算对但未按流程复核。[实验与局限](eval/reliability/README.md)。后续 eig、svd、roots 需各自定义精度目标，尚未实现。

2026-12-29 补记：已按作者授权完成 DeepSeek Flash 前置摘要实验 12 次，未追加调用。精度由 AEOI 直接判定，模型只作采纳评测。I 组仅删去证据优先级句，J 组保留完整 MCP 摘要，均 6/6，上轮 H 组 4/6。离线重算 6 个精度判断、12 个提示词哈希及得分通过，4 项单测通过。见[实验与局限](eval/reliability/README.md)。

2026-12-29：按作者要求优先在求逆算子实现三态精度判断和独立复核。见 IV-7，算子 0.6.0，协议不变。16 阶上限为此次实现选择，超限返回 inconclusive。精确比较不改变原始 X 与可信度守卫。Rust 两库 220 项单测、50 项示例测试、求逆一致性 50 例通过；示例指纹按新版本重建，校验通过。新增 DeepSeek Flash 30 次复测，精确复核 6/6 与独立真值一致，模型 D/F/G/H 均 4/6，E 为 3/6。MCP 摘要前置结论已离线验证，模型效果另计。[复测记录](eval/reliability/README.md)。暂未推广到其他算子。

2026-12-29 补记：DeepSeek Flash 首轮 30 次已用完本次授权，离线回放一致。D、C 各 4/6，A、B、E 各 3/6，无误采纳，详见 [实验与局限](eval/reliability/README.md)。第二步先补 pid、pade 的系数检查和两个代理变异，按各自 parity.yaml 的 T1 比较。两个变异各导致 16 例按预期失败。全量参考实现 5824 通过、354 跳过、0 失败，追踪检查通过。覆盖 96/105，余 9 项见 conformance/README.md。尚未本地重跑全部变异。

2026-12-29：作者同意启动七步工作。顺序为 AI 对照实验、补齐数值规则、MATLAB/BMDS 对照、三个工程案例、工具发现评测、独立开发者接入、v1.0 评审。第一步见 [逆矩阵采纳试验](eval/reliability/README.md)。WSL release 构建通过，精确有理数核验 6 例，3 例合格、3 例不合格，3 项单测通过。尚未计入任何真模型成绩。后续还需自主工具调用评测。保留原有发布授权边界。

2026-12-21：算子 manifest / I/O schema 以及发给模型的工具声明（含 Gemini 有损映射说明、`aeoi_load_tools`、schema 诊断与设计评测附加提示）的人类可读文字改为英文。中文界面文案（`i18n.js` 的 zh）和中文规范/交接文档保留。算子运行时的错误、警告和 trust 说明仍有中文，不在工具声明里。

2026-12-19 补记（v0.5.4-draft）：修复在线测试台 Gemini 加载 BMD 工具的 HTTP 400。仅含 `required` 的组合分支引用外层字段，Gemini 要求在本层声明。桥接层将组合改写为参数说明，保留 `dose` 必填和两种数据输入，算子继续校验二选一。新增全算子递归检查和 BMD 回归测试。核查线上时要检查 Gemini 工具声明，直接运行 WASM 算子无法发现此类错误。

> 2026-12-22，**项目转入维护（作者同意）**，最新版本 v0.7.0，已覆盖 115 项，105 个算子（含 BMD），45 个已实现内核。给接手本仓库的 AI agent：当前状态、作者的规则与决定、待办、教训。**每个里程碑后更新本文件并随提交推送**（作者 2026-12-15）。历史细节以 `CHANGELOG.md` 为准；不变的做法见 `AGENTS.md` 与 `.claude/skills/aeoi-operator-workflow/SKILL.md`。


仓库：github.com/yuanqingfei/aeoi，分支 `main`，最新发布 `v0.7.0`（2026-12-21 作者同意并打 tag；tag 指向 `bd21acc`），上一个发布是 `v0.5.0`（2026-12-16；111 / 111 个目标、101 个算子；发布前复核与修正是 v0.4.68），已覆盖 115 项，105 个算子（含 BMD），45 个已实现内核。**作者 2026-12-16 同意发布 v0.5.0**：发布提交 `b5950fa`、release 工作流修正 `fa300d1`；dry run（run 49965853218）五平台通过；**tag `v0.5.0` 已由作者推送（指向 `fa300d1`）**；release 工作流 run 50054241688 于 2026-12-17 完成（mcpb 任务两次因 GitHub 分配不到 macOS arm64 机器被取消，重跑失败任务后通过）：GitHub Release `v0.5.0` 已发布（五平台包、`aeoi.mcpb`、四平台一致性报告、SHA256SUMS、构建来源证明），MCP 注册表 `io.github.yuanqingfei/aeoi` 0.5.0 已登记；上一个 tag 是 `v0.4.41`（`0cc43bb`，2026-12-02）。新 agent 先读 `AGENTS.md` 和 `.claude/skills/aeoi-operator-workflow/SKILL.md`。只有 `main` 一个分支。

**注意：可能有两个 agent 同时往 main 推送。** 下文的“本会话”指 Claude 会话 0112VEKm，“另一会话 / 另一个 AI”指其他实现者。另一会话做了 v0.4.27–v0.4.31、v0.4.34、v0.4.36–v0.4.42，以及 v0.4.53（fft2 / ifft2 + makima）、v0.4.55（sqrtm / logm）、v0.4.57（eig(A,B) / fitlm，DeepSeek Harness）、v0.4.59（intlinprog，DeepSeek Harness）、v0.4.60（residue / deconv，DeepSeek Harness）、v0.4.62（balreal，DeepSeek Harness）、v0.4.64（minreal / d2c，DeepSeek Harness）、v0.4.65（rlocus / decimate，DeepSeek Harness）、v0.4.66（ellip + ellipfn，DeepSeek Harness）、v0.4.67（lsim initial + nichols，DeepSeek Harness）（2026-12-15/16）。本会话做 v0.4.32/33/35、v0.4.43–v0.4.52、v0.4.54、v0.4.56、v0.4.58、v0.4.61（复核 v0.4.59/v0.4.60 后修 residue）、v0.4.63（按作者决定把 intlinprog / deconv / residue 改为 MATLAB 约定）、CI `check` 工作流与按类别的依赖图。**提交前先 `git fetch` 看远端最新的版本号、profile 编号（现到 10.96）、开放问题编号（现到 37）；以仓库 CHANGELOG 为准，本文档可能落后。** 开工前在 `roadmap/targets.py` 对应行加注释“进行中：会话 …”并推送，作为认领。

## 作者的规则与决定
- **分工（作者 2026-12-15）：以后由别的 AI 做实现，Claude 会话负责检查。** 实现者完成一批后在本文件“最近完成”里写一条（做了什么、作者做了哪些选择、自测了哪些边界输入），供检查者核对。 检查清单：构建并跑全套验证；自己构造边界输入实测（极小 / 极大量级、奇异 / 近奇异、退化、分支割线附近）并与独立实现对比；核对规范里的每条断言；看共用内核的改动对其他算子的影响；按 G-3 检查版本号。正确性问题修掉或退回，约定类问题列给作者定。
- 提交、推送不必等作者确认；不留未推送的提交。作者说“暂停”时立即停下（停掉后台验证），说明状态，等“继续”。
- 发布：**v0.5.0 已发布（2026-12-16，作者同意）**；`v0.5.0` tag 已推，GitHub Release 与 MCP 注册表都已于 2026-12-17 完成。之后的版本号按 v0.5.x 草案递增：v0.5.1 是 BMD 的前置条件（lsqnonlin / lsqcurvefit 加 `lb` / `ub`、活动集、投影 KKT 后置条件）；**v0.5.2 是复核后的修正**（列缩放、初值投影与警告、`lambda`；两算子 0.7.0）；**v0.5.3 实现剂量-反应 / BMD**（`stats.doseresponse.bmd`，102 个算子、44 个内核）。下一步补 BMDS 3.x / pybmds 实测对照并复核四项首版。打 tag 仍要作者当次同意；本会话的 git 代理不允许推 tag、不允许删远端分支（403），要作者自己做。
- 开放问题先放着。一次 1–2 个算子。顺序：按依赖层自底向上，同层按使用频率；大项（griddata、ode15s、bvp4c、pdepe）原定放最后，2026-12-15 改为推迟到 v0.5 之后。
- 目标清单 `roadmap/targets.py`：v0.5.0 的发布范围为 111 项。v0.7.0 已覆盖 115 项，105 个算子（含 BMD），45 个已实现内核。
- 下一步补 BMDS 3.x / pybmds 实测对照并复核四项首版。
- v0.5 之后的候选（规范 12.3 末尾，作者 2026-12-15）：剂量-反应 / BMD 领域算子（暂名 `stats.doseresponse.bmd`），来源是评估 fastbmdR 的 8 个模型。不在 v0.5 的目标内；v0.5 发布后先做它（作者 2026-12-15 决定），再做推迟的 4 个大项。已在 v0.5.3 实现（`stats.doseresponse.bmd`，10.97）；其余内核已具备，与推迟的 4 个大项无关。
- 其他待作者决定的建议：找 MATLAB 实跑关键约定用例；第二实现第六轮；工具数量（105 个）对客户端上下文的影响。
- 每批开始前，真正的设计选择用 AskUserQuestion 问作者（给推荐项）；作者至今都选推荐项。
- 用户技能 `.claude/skills/aeoi-engineering-compute`（算子目录，101 个）：每加一个算子就更新它，并用 propose_skills 提给作者。propose 失败时报错会给出账户现行内容，按它重写 edits。v0.4.57 / v0.4.59 / v0.4.60 / v0.4.62 / v0.4.64 / v0.4.65 / v0.4.66 / v0.4.67 的本地 SKILL.md 已更新；DeepSeek Harness 环境没有 propose_skills 工具，待有该工具时再提给作者。
- 依赖图：`roadmap/deps.md` 按 7 个类别各一张 mermaid 图，`roadmap/deps/*.mmd` 是单独文件，`deps.mmd` 只画内核；都由 targets.py 生成。

## CI（v0.4.44 起）
- `check` 工作流：`generated` 作业（约 35 秒）检查 manifest / schema、spec-v0.4.md、roadmap（含 deps/）与各自唯一来源一致、schema 校验；`conformance` 作业（约 13 分钟）在 Rust 1.85.1 上跑全部测试、一致性与变异测试。改 targets.py 后一定要再跑 `python3 roadmap/targets.py`。
- `pages`：网页版构建与 wasm 逐位比较。`release`：tag 触发。

## 最近完成
- **转入维护（本会话，2026-12-22）。** 作者同意 v0.7.0 之后收尾，README 新增“维护状态与已知限制”。只处理计算错误、可信度误报、安全、安装构建问题和规范错误；不主动加算子或规范机制，v1.0 等外部反馈再定。
  - 作者已合并 PR #5（`959f38a`，算子工具声明译成英文）。合并后机械核对了 `examples/` 的 JSON：键、数组长度、数值与类型都没变，只有文字变化，没有残留中文；**译文语义未逐条复核**。
  - **v0.7.0 首次 release（run 51068031637，tag 在 `03f38c9`）失败，没有发布任何东西。** ① Windows：一致性用例跑完后，运行器打印汇总时因控制台编码 cp1252 打不出 `ω` 而崩溃；已改为输出固定用 UTF-8，`check` 加了模拟 cp1252 的回归步骤。② macOS 两个作业没等到 GitHub 的 arm64 机器，与代码无关，重跑即可。修正在 tag 之后，作者已把 tag 重打在 `bd21acc`，PR #5 的英文工具声明因此也在 v0.7.0 里。**2026-12-22 发布成功**（run 51154407946，第 4 次尝试；前几次都是 macOS 机器没分配到）：GitHub Release `v0.7.0` 含五平台包、`aeoi.mcpb`、一致性报告与 SHA256SUMS。**教训：打 tag 前先用 workflow_dispatch 跑一次 dry run，`check` 只覆盖 Linux。**
- **v0.7.0 发布准备（本会话，2026-12-22，提交 `8e37f45`）。** 作者已在 `b27c08d` 上打了 tag `v0.7.0`，但那棵树的版本串还停在 0.5.0（`rust/Cargo.toml` 0.5.0、规范文件头 v0.6.2-draft、README 写“最新发布 v0.5.0”、`release/NOTES.md` 写 101 个算子），而 `tools/write_server_json.py` 的版本取自 tag，所以发布出去的注册表清单会和二进制自报的版本对不上。作者同意取消那次 release 运行（run 50968326510，8 个作业全部 cancelled，没有发布任何东西），本提交把版本串对齐：Cargo 0.7.0、规范两版文件头 v0.7.0（发布版）、README / CHANGELOG / NOTES / AGENTS 改为已发布、mcpb 与 server.json 描述改为 105 个算子 / 115 项。
  - 同时补上**规范 9.2 G-7 与版本表对应的一行**：线协议标识 `aeoi/<MAJOR>.<MINOR>` 只在消息结构**不兼容**时才升，与规范草案号、算子版本无关；可选的新增（单位、不确定度、组合、方法选择、能力协商）由 8.6 能力协商告知，不升标识。此前规范里没有任何条款说明这件事——是作者 2026-12-21 问“规范是否也要从 v0.4 改成 v0.7”时才发现的空缺。按 G-7，标识**仍是 `aeoi/0.4`**，构建版文件名仍为 `spec-v0.4.md` / `spec-v0.4.en.md`。
  - 两处新增的一致性检查，都已对着 0.5.0 的旧二进制确认会失败（不是只看通过）：`write_server_json.py` 比对 tag 与 `rust/Cargo.toml`；`write_mcpb_manifest.py` 比对 tag 与二进制自报的 `serverInfo.version`。另外把 `write_server_json.py` 里那条**死断言**改活：它原本断言一个写死的字符串副本的长度，改了描述也不会报。
  - 验证（均看退出码）：cargo test --workspace --release=0、一致性 5792 通过 / 0 失败 / 386 跳过、变异测试=0、write_manifests=0、validate_examples=0、spec sync=0、trace --check=0、构建版 `{{` 计数 0；CI `check` 在 `8e37f45` 上 success。
  - （已完成，2026-12-22：作者已把 tag 重打在 `03f38c9`）原待办：tag `v0.7.0` 当时指向 `b27c08d`（版本串不一致的那棵树），需要删掉重打在 main 当前 head（`8e37f45` 之后还有本文件这一条提交）上，重打后 release 工作流会自己跑（5 平台构建、一致性、跨平台哈希比对、mcpb、GitHub Release、MCP 注册表）。Claude 的 git 代理不能推 tag 也不能删远程引用。
- **v0.7.0（本会话，2026-12-21）——第三方接入三件事全部完成，等作者打 tag。** 作者 2026-12-21 经 AskUserQuestion 决定：SDK 做成 Python 包、能力协商放在 `initialize` 并加资源镜像、第二实现补到 30 个。
  - **规范 8.6 能力协商（NG-1 … NG-9，中英双语同一提交）**：客户端在 `capabilities.experimental.aeoi` 声明，服务端回完整声明 + 本次会话的 `negotiated` 交集；未声明时按基线、与引入本节前逐字节相同；**协商不改变任何数值结果**；服务端不得主动用交集外的特性；未协商的请求字段错误码不变（仍按 MS-8）；`spec` 无交集时不让 `initialize` 失败。实现在 `aeoi-core::capabilities` + `aeoi-mcp`，资源 `aeoi://capabilities`。
  - **`conformance/capability_check.py`**：按条款独立写的检查，每条开一个会话；探针算子用 `--probe` 指定，所以可用于任意实现。参考实现 11 项全过。CI 已接。
  - **`sdk/python` 第三方 SDK**：manifest、信封、收据（claim 由后置条件推出）、结构化错误（JSON Pointer + RFC 6902 补丁）、RFC 8785 哈希、请求校验、8.6 协商；两个示例（最小算子、数值算子，后者报后验残差并在后置条件不成立时如实降级）。`sdk/python/test_sdk.py` 用仓库的 `schemas/*.schema.json` 校验它产出的 manifest 与信封，CI 已接。**SDK 不与第二实现共用代码**，否则第二实现就不独立了。
  - **第二实现补到 30 个算子**（v1.0 的目标线）：新增 `trapz`、`norm`、`conv`、`quantile`、`fzero`，补上此前完全空白的统计与非线性领域。全部按 profile 独立写，不看参考实现代码。第二实现一致性 2048 通过 / 0 失败（原 1837）。
  - 全套验证：cargo test 0、write_manifests 无改动、validate_examples 0、一致性 5792 通过 / 0 失败 / 386 跳过、变异全部按预期失败、spec 花括号 0、双语同步检查 0、需求追踪 0。CI `check` 在 `b27c08d` 通过。
  - **开发中发现并修掉的问题（都是自己写的代码）：**
    ① SDK 自己违反 MS-8：没按声明的 input schema 校验请求，`exec.method_policy` 被静默忽略。加了校验层（F-3 / F-4 叶子级报错）。
    ② SDK 最初产出的 manifest 与收据不符合 `schemas/*.schema.json`（缺 `applicability` / `provenance` / `backend`，`accuracy_grade` 形状错，`receipt.evidence.postconditions` 应为映射）。**教训：产出物要用仓库的真 schema 校验，不能只看自己的定义**，所以这项校验做成了 SDK 的测试。
    ③ `capability_check.py` 第一版把探针算子与 NG-2 的特性名写死成参考实现的，对别的实现直接失败；改为可配置 / 取服务端自己的声明。
    ④ 第二实现 `trapz`：给了 `dx` 时合成 x 网格再相减，每个步长差一个舍入，与套件按精确有理数的重算差 8.9 个舍入单位；改为直接用 `dx`。
    ⑤ Neumaier 补偿项写成 `(s − (t − v)) + v`（把 v 加了两次），`norm` 的矩阵 1 / inf / fro 范数因此全错。**教训：补偿求和写完要用相消数据单测，否则常规数据上看不出来。**
  - **待作者做：打 tag `v0.7.0`。** 本会话的 git 代理推不了 tag（403），要作者本机执行：`git fetch origin && git tag -a v0.7.0 b27c08d -m "AEOI v0.7.0: capability negotiation, third-party SDK, 30-operator second implementation" && git push origin v0.7.0`。推上去后 release 工作流自动发 GitHub Release 与 mcpb 并登记 MCP 注册表。
  - **下一步：v1.0 冻结评审**（`roadmap/v1.md` 的清单）：兼容性、证据分级与认证规则；数值规则覆盖率目标 ≥90%（当前见 conformance/README）。

### 双语核心规范与同步检查（v0.6.2 草案，协议版本不变）

[中文规范](spec-v0.4.md)与[英文规范](spec-v0.4.en.md)共用章节和条款编号、105 个算子的索引、契约及示例。补充 LQR 闭环调用路径、单位与不确定度入口、测试台语言说明。修复 §7.2 容差表中断，更新精确性示例、抽样视图格式、CF-12 入口及已实现算法状态。独立 profiles 正文仍以中文维护。

以后改核心规范，在同一提交中更新 `spec-src.md` 和 `spec-src.en.md`，按[双语审校流程](docs/spec-editing.md)检查语义后运行 `python3 scripts/build_spec.py --sync`。一起提交两份构建版与 `docs/spec-sync.json`。CI 检查各节摘要、条款号、规范关键词、数字、行内代码、链接与结构，并重建两版。目标清单与两种语言的统计表均由 `roadmap/targets.py` 生成。核心规范与 profiles 的 486 条要求仍按同一份追踪矩阵计数。

### 测试台中英界面（未改规范版本）

本地 `aeoi-web` 与 GitHub Pages 测试台增加英文界面。语言由 `?lang=`、`localStorage`、`navigator.language` 决定，页头可切换且不丢当前对话。系统提示词有英文译本，模型默认用界面语言回答。算子信封字段未改，golden / 一致性不受影响。

### v0.6.2（草案）— CF-12 绑定层独立验收

新增 conformance/binding 与 JSON Lines 适配器，检查 Gemini 和 OpenAI 兼容声明、选组、来源、默认回显、补丁回放、长数组与系统传递、宿主策略和回合限制。修复 BMD 选组、系统参数提示、缺失引用的补丁、空交集误报 SCHEMA、仅一回合与末轮越界调用。未修改代理或算子数值内核。

本地 105 个算子两种声明、8 组离线检查及 8 个反例通过，桥接与 Web 测试 55 通过、1 忽略。486 条要求中自动映射从 51 增至 77。CI check 新增 binding 作业并分开上传离线和脚本演练报告。三道端到端题的脚本演练通过，未调用真实模型。真实评测用 model.py --model 或手动 CF-12 live model 工作流，需独立服务凭据，结果单独报告。下一步为 v0.7.0 第三方 SDK 和能力协商。

### v0.6.1-d（草案）— 组合验收与跨实现回归

v0.6.1 四批已实现。新增 BMD 剂量与条件置信界换算、LQR 状态坐标变换的 MCP 测试与 WASM 重放计划。套件核对单位回显、五类证据及收据，新增两种代理改写，分别误标置信界侧数与 PDE 加密差的单位。Python 第二实现的 step 仍为 0.3.0，移除从共享 schema 继承但未实现的单位扩展，并纳入基线。

本地 Rust 一致性 5792 通过、386 跳过，Python 1837 通过、1959 跳过，均 0 失败。4 项组合测试、227 种代理改写、8 种第二实现变异和 486 条要求映射校验通过。单位支持限于四个算子的登记字段，非线性下游误差界仍需专门模型。下一步为 v0.6.2 的 CF-12 独立绑定层套件。


### v0.6.1-c（草案）— 按来源报告五类不确定度

四算子报告 numerical、discretization、measurement、statistical、model，证据进入组合链指纹。BMD 统计界按绑定系数传至下游输入，保持单侧定义。候选模型范围为诊断量。PDEPE 分开报告两类加密差。未建模的测量不确定度标为 not_estimated。六项 Rust 专项测试通过。


### v0.6.1-b（草案）— 组合中的量纲检查和换算

显式单位绑定根据登记表检查语义分组并换算，拒绝未知、量纲冲突与未支持字段。LQR 闭环矩阵按状态基底相似变换。新增 mg/kg → ug/kg 的 BMD 示例和 m → cm 状态变换，逐点核对闭环输出。


### v0.6.1-a（草案）— 单位语义和逐通道声明

新增 U-6、U-7 和受限单位表，四算子支持可选 units。旧示例数值指纹不变，带单位的请求和结果分别参与指纹。BMD 0.8.0、PDEPE 0.9.0、LQR 0.6.0、step 0.4.0。新增单位示例和 Rust 测试。


### v0.6.0（草案）— 多步计算来源与可信度传播

新增可选扩展 aeoi-composition/1（§4.4 CP-1 至 CP-7），保留 aeoi/0.4 信封和 I-3 的 lineage 语义。MCP aeoi_compose、CLI aeoi-call compose 和 WASM compose 共用实现。按字段绑定收据指纹，阻止读取不可依赖的字段、其祖先或后代。复核只支持 pdepe 的常数定值边界标量，记录覆盖范围。结果保存本地收据、依赖、每步 effective_claim 和组合重放指纹。手工复制数值的独立请求没有来源信息，网页聊天层尚未自动创建计划。定量误差与单位传播留给 v0.6.1。

LQR 到闭环阶跃响应使用共享的 A−BK 内核。Python 经 MCP 独立重算指纹，用 SciPy CARE 和增广矩阵指数核对增益、闭环矩阵和 17 个响应值。负例覆盖指纹不符、无效引用、重叠写入、越界复核和不可依赖字段。组合扩展单独验收。Rust 单算子一致性 5792 通过、386 跳过、0 失败、0 偏差。规范追踪 480 项，45 项直接绑定自动检查，433 项人工，2 项部分覆盖。


**v0.5.10 更新**　下方四算子复核记录中的 OD-6 和三条建议均已处理，详见本节 v0.5.10-a 至 d。原始复核数据描述修复前的行为。

- **v0.5.5 / v0.5.6 复核（本会话，2026-12-20）——四个大项全部通过，只有一处规范文字要改、三条建议。**
  - **griddata 正确。** 60 组随机散点对 scipy（QHull）：linear 最大相对差 1.7e-15、nearest 逐位相同，991 个凸包外点的 null 判定与 scipy 的 NaN 完全一致。**“精确符号”这个断言用两种方式验证：** ① 坐标整体放大 / 缩小到 1e-300…1e300（朴素的 incircle 行列式在此必定上溢）结果逐位相同；② 12 个严格共圆的整点（半径 5）做 30 次随机置换，结果全同；把其中一点挪动 ±1 ulp 时三角剖分干净地切换、同侧一致（这正是精确判定应有的表现）；ulp 级近共线点列 20 次置换也全同。GD-3 的共圆约定（不移除、按 x 后 y 的插入序）实测与文字一致且与输入顺序无关。重复点 / 共线 linear / 规模上限都按规范报错，512 点 × 4096 查询 1.07 秒。
  - **ode15s 正确，自我报告诚实。** 对严容差 Radau：自带算例（k=1e5，rtol 1e-6）2.7e-7、Robertson（rtol 1e-8）8.5e-8、刚性线性（λ=−1e6）8.1e-9、反向积分 6.3e-8、长区间 0…1e8 正确。**van der Pol μ=1000 全局误差 2.7e-4（约为容差的 500 倍），算子自报 `global_error.max_scaled = 497.6`、`tolerance_consistent = false`、发 `W.EVIDENCE.POSTCONDITION_FAILED` 并标 `/y` 不可依赖**——自报值与我实测的量级一致。质量矩阵 / 事件按 OD-2b 拒收；`stiffness_detected_at` 为 null（符合 OD-2b 不做刚性检测）。
  - **bvp4c 正确。** tol=1e-4 时对 scipy 与解析解：Bratu 下支 2.6e-7、`y″=−π²sin(πx)` 6.1e-7、耦合边界 `y″+y=0` 2.6e-6；边界层 `εy″+y′=0` 到 ε=1e-3（199 节点，对解析解 7.5e-7）。BV-5 提到的混叠回归例 `y′=1−cos(8πx)` 现在会细分到 113 节点并给出 y(1)=1.0000018（四分点以外的两个采样点起了作用，文字描述的失败模式实际已被避免）。网格 / 形状 / 未知量上限 / 表达式错误都按规范报错，x=0 处 1/x 奇异报 NO_CONVERGENCE。
  - **pdepe 正确，三种几何都是二阶收敛**（对独立级数解：m=0 精确解、m=1 Fourier–Bessel 级数 + 积分、m=2 用 v=xu 化为热方程的正弦级数）：nx 加倍误差降 4 倍，m=0 3.0e-3→4.7e-5、m=1 5.2e-4→3.3e-5、m=2 7.7e-4→4.8e-5，原点（x=0）处也准确，PD-3 的“无需除以零”成立。**守恒是精确的**：绝热算例按控制体权重 ∫x^m dx 计的守恒量相对漂移 1e-16（m=0/1/2）。Robin、非线性 f=u·ux、源项、全部错误路径（网格、负半径、原点边界类型、初边不相容、c ≤ 0）都正确。
  - 全套验证：cargo test 0、write_manifests 无改动、validate_examples 0、一致性 5781 通过 / 0 失败 / 386 跳过、变异全部按预期失败、spec 花括号 0。版本 griddata 0.6.0、bvp 0.7.0、pdepe 0.7.0 为新算子，`ode.ivp.solve` 0.6.0 → 0.7.0（加 ode15s 选项，MINOR，符合 G-3）。
  - **要改的一处规范文字：** OD-6 举例说“解爆破或碰到奇点，例如 y′ = y²、y(0) = 1 在 t = 1 处”会报 `NON_FINITE_EVALUATION`。实测 ode45 / ode23 / ode15s 这三种方法在该例上全部报 `E.NUMERICAL.STEP_SIZE_TOO_SMALL`，`details.non_finite_rhs = false`——步长在溢出之前就已塌缩到 1e-15 量级。`NON_FINITE_EVALUATION` 这条路径本身是通的（例如反向积分 `y′=√y` 过零点就走它）。建议换一个真正会触发的例子，或说明爆破问题通常以步长过小报出。
  - **三条建议（都不是实现错误）：**
    ① **bvp 对无解问题会给出伪解。** 共振问题 `y″+y=0, y(0)=0, y(π)=1` 连续意义下无解，算子返回 `ok`：振幅 6e5，`boundary_residual = 0`，相对残差 8.3e-5 ≤ tol，三个后置条件全过。原因是 BV-4 的残差按 `/(1+|f|)` 归一，解的振幅越大越容易通过。scipy `solve_bvp` 在同一问题上也“成功”（振幅 6.8e10），所以这是配置法的固有现象，不是本实现独有。但本算子没有给出任何条件数信号。建议输出最终配置方程雅可比的条件数估计（LU 已经在算，代价很小），或在解的幅度远超初猜 / 边界值量级时发警告。
    ② **pdepe 完全没有空间误差估计。** `time_error_estimate` 只含时间离散（PD-4 已声明），但 nx=11 时真实误差 3e-3、自报时间误差 1.3e-6，而 `time_consistent` 为真、claim 为 spot_checked——调用方容易把它读成“结果准确”。建议照时间误差的做法，用加密一次空间网格的差值给一个空间误差估计（或至少在输出里给一条加密提示）。
    ③ **PD-1 的前提“f 随 ux 递增”没有被检查。** 取 f=−ux（倒向扩散，病态）时，t 较大后 `time_consistent` 会判否并标 `/u` 不可依赖（T=0.05 时自报值已失败，返回 7.5e6 对真值 1.6），这一点是好的；但短时间窗内（T=0.01）结果看起来正常且全部通过。`∂f/∂ux` 本来就由前向自动微分算出，加一个符号检查很便宜。
  - **尚未复核：** v0.5.7–v0.5.9（规范按实现任务重排、需求索引、覆盖率与方法选择收据）。
- **v0.5.4 复核（本会话，2026-12-20）——两个退回的错误都确认修好，通过。**
  - **BMDL / BMDU 正确。** 用本会话独立重写的 profile 参考（每个候选点按 BMD-2 重算 target，用数值求根消去参数、Nelder-Mead 对每个可消去的槽位各优化一次，完全不参考实现的消元式）核对：上一轮出错的 7 组（hill-ish / linear / linear 0.05 / shallow / decreasing-Exp5 × relative、linear × absolute / std_dev / point）现在 BMDL、BMDU 相对差 ≤ 1.4e-13，而且把实现给的 BMDL / BMDU 代回独立 profile，`2(LL_max − LL_profile)` 都正好等于阈值 2.7055（上一轮是 4.56 / 2.15）。上次返回 `bmdl = 0` 的那例现在给 0.19959366697，与参考差 1.4e-16。BMDL / BMDU 对响应单位不变（mean、sd 同乘 1e-6…1e9，相对差 ≤ 4e-14）；置信水平 0.9 / 0.95 / 0.99 区间单调变宽。
  - **lsq 的回归修好且尺度完全不变。** 无噪声拟合 `a + b·exp(−k·x)` 在单位 1e-12…1e15 全部成功，k 的相对误差都是 1.1e-12、迭代数都是 6；lsqnonlin `s·(y³+8)` 在 s = 1e-12…1e12 全部收敛，误差都是 4.42e-12、迭代数都是 22。如实失败的路径仍在（`NON_FINITE_EVALUATION`；BMD 里 Exp4 对近线性数据仍报 no_convergence）。
  - **一致性规则已独立化。** `rules_bmd.py` 的 `_bmd_profile_ll` 按 BMR 类型自行分类（固定目标 / 相对 / 固定增量）推导约束，不再照抄实现的固定 target；新增代理变异 `bmd_bmdl_fixed_target` 复刻 v0.5.3 的错误，全量变异运行中被抓到（26 个用例失败）。
  - 新增 golden：BMD 16 例覆盖全部七种 BMR（relative / absolute / std_dev / point / model_mean / sample_mean / control_quantile）+ 多模型与越界用例，真值用实现者自己的独立 SciPy 实现；lsq 9 例覆盖 ydata × 1e-6…1e12。版本 bmd 0.7.0、lsqnonlin / lsqcurvefit 0.9.0（行为变化升 MINOR，符合 G-3）。
  - 全套验证：cargo test 0、write_manifests 无改动、validate_examples 0、一致性 5781 通过 / 0 失败 / 386 跳过、231 个代理变异全部按预期失败、spec 花括号 0。
  - **列给作者的约定问题（都不是实现错误）：**
    ① **结果依赖剂量单位。** Hill 的 `k ∈ (0,5]`、Exp 系的 `b ∈ (0,100]` 是剂量单位下的绝对数值；同一组数据改用更小的剂量单位（×1e-3）时 Exp4 被 `b = 100` 顶住（AIC 从 201.2 恶化到 245.8），选模从 Exp4 变成 Hill，BMD 差 22%；剂量 ×1e3 时 Hill 被 `k = 5`、`n = 1` 顶住（AIC 293.8）而退出竞争。本会话查过 EPA BMDS 2024 用户指南 Table 7，这两个界确实是 BMDS 自己的规定（连续 Hill `0 < k < 5`、`0 < n < 18`；Exponential `0 < b < 100`、`1 < d < 18`、increasing `c > 1`），所以实现是忠实的，profile 的出处声明属实。但后果是“单位换了结论就变”，与规范别处“阈值与尺度无关”（X-4a）的原则相悖。BMDExpress 的做法是另加一条与剂量范围相关的护栏（k 小于最低正剂量的 1/3 时给 Hill 打 flag）。建议：保持 BMDS 的界不变，但当剂量范围使这两个界成为硬约束时（例如最高剂量 > 5 使 Hill 的 k 无法取到合理值、或所需速率 > 100）发一条警告，让调用方知道模型集被单位选择限制了。
    ② **边界参数的 LOF 自由度。** BMDS 在参数顶到界时把自由度加 1（同时影响拟合优度 p 值与 AIC）；本算子 `df = G − p_mean` 不做这个调整。BMD-4 / BMD-9 只声明了 AIC 的偏离（计全部参数），没有声明自由度这一处。实测剂量 ×1e3 的 Hill 顶住 k 与 n，本算子 `lof_df = 2`，按 BMDS 应为 4，p 值与是否进入候选集都可能因此不同。建议把它加进 BMD-9 的“有意偏离”清单。
    ③ BMD-8 的措辞是“参数落在边界时给 `W.DOMAIN.PARAMETER_ON_BOUND`”，实现只对**选中**模型发（`doseresponse.rs:451`），实测未选中的模型顶界时不发警告。实现的做法合理，建议把条款改成“选中模型的参数落在边界时”。
  - **尚未复核：** v0.5.5（griddata、ode15s）、v0.5.6（bvp4c、pdepe）、v0.5.7–v0.5.9（规范按实现任务重排、需求索引、覆盖率与方法选择收据）。

### v0.5.10-d.1（草案）— 补齐反例的收据预期

全库收据回放发现共振和四个粗网格算例缺少预期失败声明。补上 expect_postcondition_failed，保持严格校验。四个 PDE 算例移入 0.8.0 参考目录，输入和原网格真值不变。独立 Radau 与 60 位矩阵指数复核平面、圆柱、球三类绝热网格的加密差。2802 个 golden 请求的收据与重放验证通过。

### v0.5.10-d（草案）— 诊断反例与规范验收

新增 OD-6 三方法两种失败的回归测试，以及伪造倒条件数、抹去空间误差和删除 /u 不可依赖标记三种变异。追踪矩阵 473 项，38 项直接绑定自动检查，433 项人工，2 项部分覆盖。领域错误 103/109，其余 6 项为既有例外。Rust 一致性 5792 通过、386 跳过，Python 第二实现 1837 通过、1959 跳过，均为 0 失败、0 偏差。225 个代理变异及 8 个 Python 变异符合预期。

### v0.5.10-c（草案）— 空间网格加密与可信度

pdepe 在一致的收紧时间容差下比较原网格和逐段二分网格。space_error_estimate 为共有节点最大绝对差。按 max(1,|z|) 缩放后超过 1e−3 时给出空间分辨率警告并保护 /u。热方程 11 点网格差约 0.00227，21 点通过。增补 Radau 与 60 位矩阵指数对照，验证 101 点输入和浮点分辨率限制。41 个一致性用例全部通过。

### v0.5.10-b（草案）— 边值问题病态诊断

复用配置雅可比的 LU 和共享逆 1-范数估计。共振反例的 jacobian_rcond 约 1.92e−8，阈值 1e−6，返回 W.NUMERICAL.ILL_CONDITIONED，收据为 unverified，/y 和 /yp 不可依赖。独立构造配置矩阵对照逆范数。

### v0.5.10-a（草案）— 严格抛物性与 ODE 失败语义

修正 OD-6 的爆破示例。pdepe 在每次内部面求值时用自动微分检查通量对梯度的导数，非正时报 E.DOMAIN.NON_PARABOLIC。新增短时倒向扩散、零扩散、随时间变号三例，14 个 PDE 对照用例通过。

### v0.5.9-d（草案）— 覆盖报告与 CI 验收

新增 reports/verification.md 与 reports/error-coverage.tsv。469 处 MUST / MUST NOT 中，34 处直接关联自动检查，433 处登记人工核验步骤，2 处部分覆盖（CF-9、CF-10）。人工项不计作通过。1445 个算子与错误码组合中有 534 个有用例，其中领域错误 102/108，另 6 个列明例外。CI 校验要求映射、生成报告与实际执行记录，删除一条强制方法记录的反例已验证会被拒绝。

Rust 全量 5781 通过、386 跳过、0 失败，105 个方法均执行，94 个完成数值验收。451 次修复重放中 441 次成功，10 次仅通过输入校验。Python 第二实现 1837 通过、1954 跳过、0 失败。8 个 Python 变异与 222 个代理变异均符合预期（修正 c2d 等价代理对 MIMO 系数的缩放后单独复测该项）。

### v0.5.9-c（草案）— CF-10 逐方法执行

对每个已登记方法强制 require 并执行全量参考和领域用例，核对默认、策略回显、实际方法、后端例程和拒绝原因，按方法报告覆盖。当前算子均只登记单一方法，多方法用测试夹具覆盖，未把选项算法当作登记方法。Rust 5781 通过、386 跳过、零失败，Python 1837 通过、1954 跳过、零失败。新增 3 种代理变异均检出。

### v0.5.9-b（草案）— CF-9 错误覆盖与补丁回放

新增 21 个契约反例，按算子和错误码记录预期与实测。108 项领域错误中 102 项触发，6 项例外见 conformance/domain_cases.py，例外不计通过。修正滤波器、初值、极点、回路、Riccati 与优化的无效建议。严格回放 schema 支持的三种 JSON Patch 操作。Rust 3145 通过、204 跳过、零失败，173 次回放中 168 次成功、5 次仅通过输入校验。

### v0.5.9-a（草案）— 规范要求追踪矩阵

scripts/trace_requirements.py 按章节、条款及出现顺序提取 MUST 与 MUST NOT，排除关键词定义、标题和等级索引。469 处要求分别登记到 conformance/requirements.tsv。自动映射需有检查位置，人工项需按源条文复核，不能视为已经通过。新增、删除或改写要求后须重新审查。

### v0.5.8-draft 编辑修订（2026-12-20）— 规范导读与契约核对

按调用、实现、绑定和验收组织入口，使用同一 LQR 算例串联请求、成功收据和修复建议。§10 按七个领域索引 100 份契约与 105 个算子。§12 的 25 个问题移入[开放问题](roadmap/open-questions.md)，历史取舍移入[设计记录](roadmap/design-notes.md)。保留原章节和条款号，跨节引用采用节号加短号。

同步 lsim、pidtune、fminsearch、fminbnd 的契约版本，补齐 griddata、bvp、pdepe 的版本与容差类。明确 V-3 的文件定位与 CF-2 的用例身份、V-6 的本地对照与 CF-6 的跨实现验收，以及 §8.4 的工具声明投影范围。未改线协议、schema 或计算行为。运行 `python3 scripts/build_spec.py` 会核对导航、节内条款号、契约索引、版本和容差类。

### v0.5.8-draft（2026-12-19）— P0 一致性套件身份与版本

套件 0.4.0 改用完整内容摘要，拒绝重复 ID 和无效偏差。报告区分数据、规则、schema 和偏差指纹，追踪派生来源、真实参考引擎与三个版本。新增 CI 身份检查。105 个算子的历史参考目录显式登记，6 份 ode15s 与 11 份 pdepe 文件按生成版本原样归档，补齐 griddata、pdepe 的 golden_store。迁移步骤见 [套件说明](conformance/README.md)。

校验脚本已遍历所有版本，2699 个请求通过 schema 校验，另 98 个预期 schema 错误由一致性运行器验证。Python 第二实现同步 fminbnd 的 sampled 声明，修复 fft2 行向量转换。25 个已实现算子中 969 通过、3 跳过、0 失败。新增两算子的 CI 回归。

全量 2797 份原始用例、426 个默认值变体、105 个方法变体，3328 个 ID 全部唯一。Rust 3124 通过、0 失败、0 偏差。204 个跳过含 182 个缺少数值规则的成功用例和 22 个模式不适用的默认值。下一步按 [路线图](roadmap/v1.md) 落实 CF-9/10。

### v0.5.7-draft（2026-12-19）— P0 抽查可信度

按 [v1.0 开发路线](roadmap/v1.md) 推进。审计 15 项 test_points，保留 10 项恒等式。BVP、lsim、fminsearch、fminbnd 改为 sampled，pidtune 指定目标为 full。PDE 新增时间加严抽查。六个算子升级次版本。BVP 每段增加两个非四分点，振荡反例终值从 0 改为 1.00000175（参考 1），113 节点。有限采样仍可能漏检。

2446 个请求通过 schema 校验。Rust 一致性 3124 通过、204 跳过、0 失败。BVP 与 PDE 的六种变异均被识别，含两种虚报 verified。

### v0.5.6-draft（2026-12-19）— 两点边值与一维抛物型方程

- 合并验证：2445 个 golden 请求通过 schema 校验。全量一致性 3122 通过、0 失败、0 偏差、204 跳过。8 种新增代理变异均按预期被识别。第一批提交 `5e71b84` 的 check、Pages 均通过。
- `ode.bvp.solve`（10.99）以三阶段 Lobatto IIIA 配置解两点边值问题。按节点给初猜，使用前向自动微分、共享 dogleg 和 LU。三次 Hermite 插值在区间内部检查缺陷，局部加密，最多 8 个状态和 512 个标量未知量。
- `pde.parabolic.pdepe`（10.100）支持一维标量平面、圆柱和球对称问题。有限体积离散，边界指定值或沿正 x 方向的通量，复用刚性时间内核。时间容差缩小十倍重解，误差估计不含空间离散误差。
- 新增 20 个 golden 和四种变异。边值参考为 SciPy，抛物型参考用 Radau，线性系统另以 60 位矩阵指数核对。四项合并定向一致性 113 通过、0 失败、1 跳过。

### v0.5.5-draft（2026-12-19）— 二维散点插值与刚性初值问题

- `interp.scattered.griddata`（10.98）支持二维线性与最近邻。Delaunay 方向和空圆判定、距离比较采用二进制坐标的精确整数表示，退化与共圆用例明确规则。线性模式凸包外返回 null。
- `ode.ivp.solve`（10.18，0.7.0）增加 method=ode15s，1–5 阶准等步长 NDF/BDF，表达式前向自动微分，修正 Newton 复用雅可比，共享 LU。默认 ode45 不变。仅支持显式形式右端，无质量矩阵、DAE 或事件。
- 新增 17 个 golden 和四种变异，参考来自 SciPy 和精确算术。griddata 定向一致性 16 通过，ode.ivp.solve 64 通过、1 跳过。全量一致性 3089 通过、0 失败、0 偏差、204 跳过。
- **v0.5.4-draft（2026-12-18，响应 v0.5.3 复核 `e1c3c9f`）——已修 BMD-7 候选参数依赖 profile likelihood 与 `lsq` 大尺度无噪声回归。**
  - **（1）BMD-7 profile（`stats.doseresponse.bmd` 0.6.0 → 0.7.0，G-3 MINOR）**：`kernels::bmd` 新增 `ProfileBmr`（`FixedTarget` / `Relative` / `FixedShift`）与 `profile_sse`，固定 BMD `b` 时强制满足 `m_θ(b) = T(θ)`（`Lin` 与 `Exp2` `relative` 走闭式 OLS；`Exp3` 消 `b`、`Exp4` 消 `c`、`Exp5` 用 `w = (bd)^p` 重参数化消 `c`；`FixedShift` 下加性模型消斜率/幅度、`g` 自由，Exp 系消 `a`；所有消元参数均校验边界）。全部超越函数改走 `aeoi_libm::libm`（M-7a）。`profile_interval` 从 `bmd` 向两侧括区避开 `b = 0` 处 `1/b` 奇点。**供检查者确认的约定**：`model_mean` 与 `sample_mean` 在 profile 中把 `SD_res` 固定在 MLE 值 `SD_res(θ̂_MLE)`（`model_mean` 的 `m_θ(0)` 仍随候选参数变化）；若连 `SD_res(θ)` 一并重算，在 `lin_model_mean` 上 `b_min = 0.186194`（`β = 1.0256`, `sse = 0.016384`, `2ΔLL = 0.505556 < 2.70554`）处即出现不可行悬崖。已写明于 `profiles/10.97-bmd.md` BMD-7。
  - **（2）`lsq` 无噪声大尺度回归（`optim.lsq.lsqnonlin` / `fit.nonlinear.lsqcurvefit` 0.8.0 → 0.9.0，G-3 MINOR）**：去掉无界与有界步长判据中的 `let rinf = ninf(&r).max(1.0);`，改为纯 MINPACK `‖Dδ‖∞ ≤ XTOL·‖Dx‖∞` + 逐变量 `|δ_j| ≤ XTOL·|x_j|`（`‖Dx‖∞ = 0` 时要求 `δ = 0`）；`rred` 增加逐分量 `g_comp_ok`；内部容差设为 `GTOL = XTOL = 1e-11`、`RESID_RED = 1e-12`；LN-5 / E-11b `η_s` 分母补入 `‖D_F x_F‖₂`（Higham 后向误差形式），避免 `ydata ~ 1e12` 的舍入噪声被 `ETA_HARD = 1e-6` 误拒。
  - **（3）golden / 规则 / 变异**：`gen_golden_bmd.py` 独立实现候选参数依赖 `Profiler` 并加不经代数消元的 `SLSQP` 交叉核对（17 数值用例全过），新增 `lin_relative_005`、`exp4_absolute_exact`、`exp4_std_dev_exact`、`exp4_point_exact`、`exp5_decreasing_relative`（共 28 例）；`conformance/rules_bmd.py` 改为独立复算候选参数依赖 profile；新增变异 `bmd_bmdl_fixed_target`（13/13 受影响 BMD 用例被抓住，共 209 种变异）。`gen_golden_lsq.py` 新增 `scale_invariance_y_1e8/1e12` 与无噪声 `noiseless_scale_1/1e9/1e12`；用解析雅可比 + `x_scale="jac"` + `1e-15` 修正了 4 个 `scale_invariance_ydata_*` 的旧 SciPy 参考值（旧参考梯度 `2.8e-8`、SSE 高于 AEOI，被 `rule_lsqcurvefit` 新改的逐分量相对误差检查揭露）。
  - **（4）自测边界输入与全量验证**：`s·(y³+8)`（`s = 1e-12…1e12`）全部收敛到 `y = -2.000000000000015`（误差 `1.47e-14`，4 次迭代）；无噪声 `a + b·exp(-k·x)`（`s = 1…1e12`）全部收敛到 `k = 0.700000000002648`（相对误差 `3.78e-12`，14 次迭代）；`Lin` `relative 0.1` vs `0.05` 的 `bmdl` 为 `0.084196693315` vs `0.0420983466575`（精确 1:2、`bmdl_at_zero = false`）。定向一致性 100/100 通过（0 失败 / 0 跳过）；全量验证：`cargo test --workspace --release` 退出码 0、`validate_examples.py` 退出码 0（2408 个请求）、全量一致性 **3067 通过 / 0 失败 / 0 偏差 / 204 跳过（3271 例）**、全量 **209 种代理变异**本地通过（含 `bmd_bmdl_fixed_target` 抓住 13/13 受影响 BMD 用例）、golden **2759**（成功 2154 + 错误 605）、`spec-v0.4.md` 100 documents / 0 broken links / 0 unresolved `{{`。
- **v0.5.3 复核（本会话，2026-12-18）——BMDL / BMDU 算错，退回重做；缩放问题已确认修好。**
  **（1）先确认上一轮退回的问题已修：** lsqnonlin `s·(y³+8)` 在 s = 1e-12…1e3 全部给出同一个解（误差 4.4e-12，迭代数都是 22）；lsqcurvefit 把 ydata 乘 1e-9…1e6，拟合出的 c 相对差 ≤ 1.1e-11；BMD 把 mean / sd 同乘 1e-6…1e9，BMD 相对差 ≤ 3.4e-9。
  **（2）BMD 的拟合本身正确。** 独立 scipy 实现（八个模型、同样的受限边界、x_scale='jac'、多初值）对 6 组数据逐模型比较：SSE 相对差 ≤ 8.6e-14、AIC 差 ≤ 8.5e-14、LOF 的 p 值差 ≤ 3e-15、各模型 BMD 相对差 ≤ 5.6e-8。方向判定、BMR target、选模、`E.DOMAIN.NO_ADEQUATE_MODEL` / `INSUFFICIENT_DATA` 都对。Exp4 / Exp5 在近线性数据上报 `failed`（no_convergence）是参数发散（c → ∞，我的参考停在 c ≈ 2355，SSE 与 Lin 相同、AIC 更差），如实报失败、不影响选模，可以接受。
  **（3）正确性错误：BMD-7 的 profile 把 BMR target 固定在 MLE 的值。** `profile_interval` 只收一个 `target: f64`（由 MLE 参数算出），`reconstruct_fixed` 再用这个固定 target 反解 level 参数。但 BMD-2 里 target 是候选参数自己的 m(0) 的函数，profile 的每个点都要重算。后果，用独立实现核对（把 AEOI 的 bmdl / bmdu 代回 `2(LL_max − LL_profile(b)) = z_c²`）：
    | 数据 / BMR | 选中 | AEOI BMDL | 正确 BMDL | 误差 | AEOI BMDU | 正确 BMDU | 误差 |
    |---|---|---|---|---|---|---|---|
    | hill-ish, relative 0.1 | Exp4 | 0.127732 | 0.142624 | 10.4% | 0.276622 | 0.287276 | 3.7% |
    | linear, relative 0.1 | Lin | 0.166391 | 0.399187 | 58.3% | 0.742635 | 0.593928 | 25.0% |
    | linear, relative 0.05 | Lin | **0（报 bmdl_at_zero）** | 0.199594 | 100% | 0.521886 | 0.296964 | 75.7% |
    | linear, absolute 0.5 | Lin | 0.168569 | 0.426968 | 60.5% | 0.744415 | 0.562461 | 32.3% |
    | linear, std_dev 1 | Lin | 0.493766 | 0.683148 | 27.7% | 1.01287 | 0.899937 | 12.5% |
    | shallow, relative 0.1 | Lin | 40.8252 | 35.8146 | 14.0% | 106.342 | 125.312 | 15.1% |
    | decreasing, relative 0.1 | Exp5 | 4.31809 | 3.860917 | 11.8% | 7.12659 | 7.896612 | 9.8% |
    | linear, **point** 6.0 | Lin | 0.729999 | 0.729999 | **0** | 1.21199 | 1.21199 | **0** |
    AEOI 的 BMDL 按它自己的定义落在置信域之外（hill-ish：2(LL_max − LL_profile) = 4.56 > 阈值 2.706），BMDU 落在域内（2.15 < 2.706），两端都错。把参考实现改成“target 固定在 MLE 值”后，能复现 AEOI 的数字到 4e-12 / 1.8e-10，病因确定。**只有 `point` 不受影响**（target 与参数无关）；`relative`（缺省）、`absolute`、`std_dev`、`model_mean` 都受影响，`sample_mean` 经 SD_res 部分受影响。BMDL 是本算子对外的主结论，必须修。
    **修法（固定 BMD = b 时，约束是 m_θ(b) = T(m_θ(0))，按模型和 BMR 类型消去不同的参数）：** relative（比例 s = ±1、幅度 f）——Lin `g = β·b/(s·f)`、Poly2 `g = (β₁b+β₂b²)/(s·f)`、Power `g = v·b^n/(s·f)`、Hill `g = v·h/(s·f)`（h = b^n/(k^n+b^n)），即仍消 level，但右端改成相对式；Exp 系的 a 会约掉，改消别的参数——Exp2 `b_rate = ln(1+s·f)/b`、Exp3 `|b_rate| = ln(1+s·f)^{1/p}/b`、Exp4 / Exp5 `c = (1+s·f−E)/(1−E)`（E = e^{−b_rate·b} 或 e^{−(b_rate·b)^p}），a 自由。absolute / std_dev / model_mean（target = m(0) + Δ，Δ 与 θ 无关）——加性模型反过来消形状参数（Lin `β = Δ/b`，其余类推）、g 自由；Exp 系可消 a（Exp2 `a = Δ/(e^{b_rate·b}−1)`，其余类推）。消去哪个参数要连同它的边界一起检查。
    **一致性规则抓不到这个错：** `rules_bmd.py` 的 `_bmd_reconstruct` 照抄实现的消元式、并用同一个固定 target（`_bmd_profile_ll(..., target, bmd)`），等于复制实现的约束而不是按 BMD-7 的定义独立复算，违反 CF-6 的精神。规则要按“target 随候选参数重算”独立实现，并加变异 `bmd_bmdl_fixed_target`（把 target 钉死在 MLE 值）——现在这个变异会被漏过。golden 要加：同一数据 `relative` / `absolute` / `std_dev` / `point` 各一例，BMDL / BMDU 用独立实现的真值（≥ 1e-3 相对）。
  **（4）lsq 的回归（v0.5.3 改的收敛判据，与 BMD 无关）：** 新判据全是相对量，没有下限，残差能降到舍入噪声时反而停不下来。`fit.nonlinear.lsqcurvefit` 拟合无噪声数据 `a + b·exp(−k·x)`：单位为 1 / 1e3 / 1e6 时 k 精确到 1.1e-12，单位为 1e9 / 1e12 时报 `E.NUMERICAL.NO_CONVERGENCE`，而 `details.best` 里的 k 已经精确到 4.5e-13；lsqnonlin `1e8·(y³+8)` 同样（x 精确到 2e-15 仍被拒绝）。带噪声的数据任何单位都正常，所以命中的是“模型几乎精确拟合 + 数据量级大”。原因在 `kernels::lsq` 的步长判据：`let rinf = ninf(&r).max(1.0)`（第 306、502 行）里的 `.max(1.0)` 又是一个绝对下限——正是上一轮要求去掉的那类；`RESID_RED = 1e-12` 这个硬比值也偏紧（上例实测 ‖r‖/‖r0‖ ≈ 2e-12，差一点点）。建议把步长判据改成 MINPACK 的 `‖Dδ‖∞ ≤ XTOL·‖Dx‖∞`（两边同乘 D，完全不含 r，对残差缩放不变），零分量用按变量的相对式兜底；`rred` 的硬比值换成相对初始梯度的判据。golden 加：同一无噪声拟合的 ydata ×1、×1e9、×1e12 三例，断言都成功且参数相对差 ≤ T2。
- **v0.5.2 复核（本会话，2026-12-18）——退回给实现者，做 BMD 前先修：** 列缩放、初值投影（`W.VALIDATION.INITIAL_CLAMPED`）、`lambda` 都对（r = [1e6(x−3), 1e-6(y+2)] 现在收敛到 (3, −2)；x0 越界被夹到界内；lambda 数值与 g = Jᵀr 一致；CI 通过）。**剩下一个正确性问题：收敛判据与 y 的单位有关。** LN-4 的 `‖g_s^P‖∞ ≤ 1e-10·max(1, ‖r‖∞)` 和 LN-5 η_s 分母的 “+1” 是绝对下限：残差量级小时，‖r‖ 一旦低于 ~1e-10 就判收敛，不管 x 还差多少。实测：① lsqnonlin 单变量 `s·(y³+8)`，s = 1 / 1e-3 / 1e-6 / 1e-9 时 y 的误差 4e-12 / 3e-9 / 9e-7 / **2e-3**，都报 converged、等级 B；② lsqcurvefit `a + b·x/(c+x)`（x = 0,1,3,10,30,100，2% 噪声，带界），只把 ydata 乘 1 / 1e-3 / 1e-6——最优 c 理论上完全不变（问题对 y 的缩放等变）——得到 c 的相对偏差 0 / 5e-8 / **1.7e-5**。BMD 的响应单位（mg、µg、比例）随意，这会让同一数据换单位得到不同的 BMD。**建议修法**：判据对 r 的缩放不变——梯度判据相对于初始点（MATLAB 的 OptimalityTolerance 是相对 ‖g(x0)‖∞ 的）或相对于 ‖r‖₂·‖J D⁻¹‖ 而不是 max(1, ·)；补一条 MINPACK 式步长判据 `‖Dδ‖ ≤ xtol·‖Dx‖`；η_s 的 “+1” 若是 E-11b 的全局约定，就只在后置条件里保留、不用于停止。加 golden：同一问题 ydata ×1、×1e-3、×1e-6、×1e3 四例，断言 x 相对差 ≤ T2（这一条能抓住回归）。行为变化，按 G-3 升 MINOR。另：`lambda` 用 ½‖r‖² 约定（g = Jᵀr），MATLAB 的 `lsqnonlin` 文档没写明是否差因子 2，profile 已写明约定，待有 MATLAB 时核对。
- v0.5.3-draft（DeepSeek Harness，2026-12-18）：**剂量-反应 / BMD 领域算子 `stats.doseresponse.bmd`（10.97，0.6.0）**。作者 2026-12-18 一轮 AskUserQuestion 决定：① 数据 = 汇总连续（dose/n/mean/sd）+ 可选个体 response，只做连续终点；② BMR 两套都支持：BMDS `relative`（缺省 0.1）/`absolute`/`std_dev`（对照 SD）/`point` + fastbmdR `sample_mean`/`model_mean`/`control_quantile`（缺省 std_dev k=1；control_quantile 需个体对照观测，R type 7）；③ 拟合/LOF/AIC = BMDS 口径 + **全参数 AIC**（计全部均值参数 + 1 方差；不采用 BMDS 边界参数不计入；AIC 不舍入）；LOF = 拟合 vs 饱和均值等方差 χ²，df=G−p_mean；选模 = LOF p > 0.1 的模型中最小 AIC；④ golden = 独立 Python/SciPy 复算 BMDS 定义（**不是 BMDS 实际输出**；BMDS/pybmds 装不起来，R 3.6 缺 drc；fastbmdR 只作源码/BMR 交叉核对）；BMDL/BMDU = 单侧 95% profile likelihood（z_c²，c=0.95 时 2.70554）。实现：新内核 `kernels::bmd`（8 个 **受限单调** BMDS 模型：Exp 按 BMDS 限制，Power/Hill n∈[1,18]、Hill k∈(0,5]，Poly2 系数同号，Lin 斜率随方向；正态等方差 MLE，多初值 + 有限差分 Jacobian 走共享 `kernels::lsq` 的 `levenberg_marquardt_bounded_tol`，BMD 内部 gtol=1e-8）；BMD 根用 `bracket::zeroin`；profile 在固定 BMD 下解出 level 参数（g 或 a）再对其余参数做有界 LM；`kernels::dist` 给 χ² 尾概率与 Φ⁻¹；算子 `doseresponse.rs` 做输入校验、方向（auto = n 加权斜率）、BMR 目标、LOF/AIC/选模、警告与错误。输出：`direction`/`direction_source`/`bmr`（定义、base、target、SD 来源、残差 SD、分位概率）/`models`（逐模型参数、n_parameters、aic_parameters、sse、sigma2、LL、AIC、LOF χ²/df/p、lof_pass、on_bound、iterations、bmr_target、bmd、bmdl/bmdu 仅选中）/`selected_model`/`selection`/`bmd`/`bmdl`/`bmdu`/`bmd_within_observed_range`/`confidence_level`/`bmdl_bmdu_definition`/`profile`。后置条件 `bmd_found`/`lof_pass`/`selection_consistent`/`all_finite`；诊断 `bmdl_leq_bmd`/`bmd_leq_bmdu`/`profile_bracketed`/`bmd_within_observed_range`。错误：`E.DOMAIN.{INSUFFICIENT_DATA,NO_ADEQUATE_MODEL,BMD_NOT_FOUND}` 等；警告：`W.DOMAIN.{MODEL_FAILED,BMD_NOT_FOUND,BMDL_NOT_BRACKETED,BMD_OUTSIDE_DOSE_RANGE,PARAMETER_ON_BOUND}`（已登记 5.1）。**开发中修掉的问题**：① 初版 `mean_params` 把 Lin 算成 3，AIC/LOF df 全错；② 共享 LM 的 1e-10 对有限差分 BMD 拟合过严，Lin/Exp 在最优处 `stalled`，新增 `levenberg_marquardt_bounded_tol`（BMD 用 1e-8；lsq 仍 1e-10）；③ 规则里参数对象被 serde_json::Map（BTreeMap）按字母排序，必须按模型参数名取值；profile 重构曾把 free 放在 index 0；④ flat Lin 不是 `BMD_NOT_FOUND`（beta≈2e-9，BMD≈9e7 + 警告），BMD_NOT_FOUND 改用 Exp4 渐近线低于 BMR 的数据；⑤ 规则 BMDL=0 边界要检查 profile drop ≤ z² 而不是 = z²。golden 23（12 成功 + 11 错误；含 Lin 四种 BMR、decreasing、sample/model mean、control_quantile（个体）、全 8 模型 Hill/Exp4、7 模型 Power、BMD 超范围、Exp4 无根、各类输入错误）；示例 `examples/stats.doseresponse.bmd/`（Hill 数据 all 8 模型，BMD=2/7；错误无对照）；规则 `rules_bmd.py`（独立复算每个拟合模型 SSE/LL/AIC/LOF、选模、BMR target、BMD 根；用 SciPy 重拟合选中模型验证 profile BMDL/BMDU 的 z² 阈值；BMD 对 golden 1e-6、BMDL/BMDU 1e-3）；5 个新变异（`bmd_selected_wrong`、`bmd_bmd_wrong`、`bmd_bmdl_wrong`、`bmd_lof_wrong`、`bmd_aic_wrong`）；`parity_bmd.rs`（最坏误差/容差 9e-5）与 `bmd_example`。验证：定向 BMD 35（23 golden + 1 方法 + 11 默认值）全过；全量 3057 通过 / 0 失败 / 204 跳过（3261 例）；208 种变异本地通过；`cargo test --workspace --release` 退出码 0；`validate_examples.py` 退出码 0（2398 个请求）；golden 2749；spec 100 documents；算子 102、内核 44（41 已有 + 3 推迟）；`roadmap/targets.py` 的 KERNELS 加 `bmd`，目标仍 111/111。**待复核 / 已知限制**：BMDS 实际输出未取得（独立参考不是 BMDS 输出；取得后补 golden）；fastbmdR 未运行（R 3.6 缺 drc）；模型用受限单调形式（与 BMDS restricted 选项/EPA 推荐一致）、AIC 全参数计数是有意偏离 BMDS 报表；Exp4/Exp5 在部分错误模型数据集上拟合失败并显式 warning；本版本只对选中模型算 BMDL/BMDU。**另按 v0.5.2 复核修掉收敛的残差尺度依赖（lsq 0.7.0→0.8.0）**：停止改用 η_rel（无 `+1`）、x0 相对的 r/g 保护、逐变量相对步长 + `Dδ` 绝对保护；λ 初值/上限用 σ_max² 的相对量；`η_s` 的 `+1` 仅留后置条件；规则 FD 改中心差分 + 相对步长。y³（s=1…1e9）y 误差 1.5e-14；curvefit c 跨尺度差 ≤ 2e-10；新增 9 个 scale_invariance golden（golden 2749、全量 3057/204；validate 2398）。下一步：推迟的 4 个大项；BMDS 输出对照。
- v0.5.1 复核（本会话，2026-12-17）：投影 LM 正确。随机 150 个有界线性问题（列尺度 1e±3）对 scipy BVLS、80 个有界指数拟合对 scipy trf（三个初值取最好）代价全部一致（相对差 ≤ 1e-6）；lb = ub、全部固定、±Inf、NaN、x0 越界、lb > ub、-0 / 0 都正确。曾怀疑“截断后有效步长为 0 即判停滞”会误停，已排除（LM 步是下降方向，至少一个分量向内）。唯一问题：单元测试 `lsqnonlin_rejects_bounds_as_schema` 仍断言 lb 被 schema 拒绝，CI `check` 因此失败——改为 lb-only 成功 + lb > ub 报 INFEASIBLE。**给实现者的教训：报告“cargo test 退出码 0”前确认跑的是 `--workspace` 全部（含各 crate 的 lib 单元测试），并看推送后的 CI。** 列给作者：① 既有问题（与界无关）：残差量级悬殊时（r = [1e6(x−3), 1e-6(y+2)]）收敛判据 ‖g‖∞ ≤ 1e-8·‖r‖∞ 让小量级变量原地不动，仍报 converged / residual_small，只附 ILL_CONDITIONED 警告；BMD 的参数量级差别大，可能需要按列缩放或改判据；② x0 越界报错（MATLAB 会移到界内）；③ `active_bounds` 用 0-based 下标（MATLAB 返回乘子向量 lambda.lower / upper）；④ lsq 的 golden 全部用 py3.10 重新生成，文件名都变了（不影响正确性）。
- v0.5.2-draft（DeepSeek Harness，2026-12-18；作者 2026-12-18 确认按复核建议执行）：① **Marquardt 列缩放**（无界 / 有界都改）：`D_j = ‖J_{:,j}‖₂`（零列取 1）、`J_s = J D⁻¹`、`g_s = D⁻¹g`，阻尼 `(J_sᵀJ_s + λI)δ_s = −g_s`、`δ = D⁻¹δ_s`；收敛 `‖D⁻¹g^P‖∞ ≤ 1e-10·max(1,‖r‖∞)` 或列缩放 η_s ≤ 1e-10（内部目标比 E-11b 的 1e-8 严，保 T2）；`residual_small` 改为 `η_s = ‖D⁻¹g^P‖₂/(‖(JD⁻¹)_F‖_F‖r‖₂+‖r‖₂+1)`；缩放回归 `r = (1e6(x−3), 1e-6(y+2))` 无界 / 有界都到 (3, −2)。② **`x0` / `p0` 越界改为 MATLAB 式投影**：回显 `x0_effective` / `p0_effective`，发新警告 `W.VALIDATION.INITIAL_CLAMPED`（原计划名 `X0_CLAMPED` 含数字，不满足警告码正则 `^W\.[A-Z_]+\.[A-Z_]+$`，改名）；`E.VALIDATION.RANGE` 从 lsq 错误清单移除。③ **新增 `lambda.lower` / `lambda.upper`**（长度 n、非负，`g = Jᵀr = lambda.lower − lambda.upper`；固定变量按 g 符号拆；`active_bounds` 保留）。两算子 0.6.0 → 0.7.0；`EXTRA_BUMP_72` 用 `_bump_minor_reset`。**开发中发现的问题**：旧的 1e-8 阈值在列缩放后把 rosenbrock / bounded_rosenbrock / sine_offset 停在 x 误差 1.2e-8–6.9e-8，收紧到 1e-10 后通过；警告码含数字被 envelope schema 拒绝。golden：lsqnonlin 24（20 成功 + 4 错误）、lsqcurvefit 14（10 + 4），新增 scale_disparity_unbounded / scale_disparity_bounded 与 x0 / p0 clamp；示例 lsqnonlin 加 `request.scaled.json`，旧响应重生成；规则独立复算列缩放 η_s、lambda、x0_effective / p0_effective、警告与缩放 KKT；4 个新变异（`lsqnonlin_lambda_wrong`、`lsqnonlin_x0_effective_wrong`、`lsqcurvefit_lambda_wrong`、`lsqcurvefit_p0_effective_wrong`）；`parity_lsq` 与 `lsq_bounded_example` 覆盖新字段。定向一致性 43；全量 3010 通过 / 0 失败 / 204 跳过（3214 例）；203 种代理变异本地通过；`cargo test --workspace --release` 退出码 0；`validate_examples.py` 退出码 0（2369 个请求）；golden 2717；`spec` 99 documents。待复核：列缩放 + 1e-10 内部阈值对旧 unbounded 用例数值轨迹的影响（x 仍在 T2 内）；`W.VALIDATION.INITIAL_CLAMPED` 新警告码；`lambda` 的符号与固定变量拆分；`x0` / `p0` 投影语义。下一步：`stats.doseresponse.bmd`。
- v0.5.1-draft（DeepSeek Harness，2026-12-17；已由本会话复核，见上）：BMD 前置条件——给 `optim.lsq.lsqnonlin` 与 `fit.nonlinear.lsqcurvefit` 加可选 `lb` / `ub`。按 12.3 已写明的方向：`lb` / `ub` 缺省 ±Inf；允许 `lb = ub` 固定变量；`lb > ub` 报 `E.DOMAIN.INFEASIBLE`；`x0` / `p0` 必须在界内（`E.VALIDATION.RANGE`，不静默投影）。内核 `kernels::lsq` 新增 `levenberg_marquardt_bounded`（投影 LM + 活动集：在有限边界上且梯度向外 / 固定变量冻结，只对自由列 J_F 做薄 SVD，试探点夹到界内，模型下降 `−gᵀd_eff − ½‖Jd_eff‖²`；无界时仍调用原 LM，逐位不变）与 `active_bounds` / `projected_gradient` / `projected_stationarity`；`finish_lm` 的 `residual_small` 用投影 η^P（无界退化为原 η），新增 `feasible`；输出 `bounds_used`（±Inf 回显）与 `active_bounds`（0-based lower / upper / fixed）；`EXTRA_BUMP_70` 用 `_bump_minor_reset` 把两个算子从 0.5.0 升到 0.6.0。**实现决定（需检查者复核）**：采用投影 LM 而非 trust-region-reflective（12.3 允许二者之一）；`x0` 越界报错不投影；`active_bounds` 只列在边界上的变量（固定变量只在 fixed）；投影 η^P 的分母仍用全 J 与 r（无界时与原 η 一致）；`bounds_used` 用 `"-Inf"` / `"Inf"` 字符串并登记 `NONFINITE_ALLOWED`。**开发中修掉的问题**：夹紧后模型下降不能用未夹紧的 δ；有界曲线拟合 golden 的 p0 第一版在界外；`_reset_patch` 会把 0.5.0 复位，改用 `_bump_minor_reset`。golden：lsqnonlin 22（17 成功 + 5 错误）、lsqcurvefit 14（9 + 5）；新增有界用例（上界 / 下界 / 双侧 / 固定 / 内部 / Rosenbrock / 界外 x0 / lb > ub / 长度）；示例各加 `request.bounded.json`，旧响应按新字段重生成；规则独立复算投影 η^P、可行性与活动集；4 个新变异（`lsqnonlin_active_wrong`、`lsqnonlin_bounds_wrong`、`lsqcurvefit_active_wrong`、`lsqcurvefit_bounds_wrong`）；`parity_lsq.rs` 增加 feasible / bounds 检查。定向一致性 lsqnonlin 22 + lsqcurvefit 14 golden 全部通过；全量一致性 3008 通过 / 0 失败 / 204 跳过（3212 例）；全量 199 种代理变异本地通过；`cargo test --workspace --release` 退出码 0；`validate_examples.py` 退出码 0（2367 个请求）；golden 2715；算子仍 101 个、内核仍 43 个。待复核：投影 LM 的收敛稳健性（随机线性 / 非线性有界问题对 scipy trf 的 x 差 ≤ 1e-6、resnorm 一致）；`active_bounds` 的 0-based 约定；`x0` 越界不投影；`residual_small` 改为投影 KKT 对旧 unbounded 收据的影响（数值不变，新增 feasible / bounds 字段）。下一步：`stats.doseresponse.bmd`。
- v0.5.0（本会话，2026-12-16）：发布准备（另修 release 工作流缺 scipy：v0.4.62 起 rules_control 引入 scipy，release 只装 numpy，dry run 在 macOS / Windows 失败）——规范头改为 v0.5.0（线协议仍 `aeoi/0.4`，文件名仍 `spec-v0.4.md`）、Cargo 工作区版本 0.5.0、mcpb / server.json / 发布说明的描述更新、README 与 AGENTS 改为已发布。**下一步：剂量-反应 / BMD（先给 lsqnonlin / lsqcurvefit 加 `lb` / `ub`），再做推迟的 griddata、ode15s、bvp4c、pdepe。**
- v0.4.68（本会话，复核第 26–30 批）：rlocus、decimate、ellip、nichols、lsim initial 无问题。已修：① balreal / minreal 的最小性用 Krylov 矩阵秩，不随尺度不变（A·1e8 时 balreal 误报非最小、minreal 把 3 阶删成 1 阶且 verified；40 阶随机最小系统被删到 4 阶）——新增 `sysalg::ctrb_staircase`（阶梯形，B 块相对 ‖B‖、A 块相对 ‖A‖），rule_minreal 用独立的 Python 阶梯形；② logm 对接近 I 的实矩阵返回 c128（d2c 在 Ts ≤ 1e-4 误报无实连续等价）——实矩阵无负实轴特征值时一律实数；③ `timeresp::hold` 在 B·h 主导时丢失 A（lsim A=−1e-100、dt=1e99 恒为初值，verified）——B 块按 2 的幂缩放；④ ctrb_obsv 在 A^k B 溢出时 panic——报 OVERFLOW；⑤ minreal 的响应检查频率跟随极点。10 个算子升 PATCH（`EXTRA_BUMP_68`）。golden +7，一致性 2994/0/204（3198 例），变异 195 全量通过。**给实现者的教训：秩判定不能用 Krylov 矩阵（不随尺度不变）；“接近 I / 接近 0”的输入要测（相对阈值的分母会变得很小）。**
- v0.4.67（DeepSeek Harness，2026-12-16；已由本会话复核，见 v0.4.68；作者指示先不发布）：第 30 批（最后一批），`control.lti.lsim` 的 `initial` 形式与 `control.lti.nichols`。作者的决定（2026-12-16，一轮 AskUserQuestion）：`initial` 落在 `lsim`——`u` 可省略，省略时必须给 `x0`，按零输入（= MATLAB initial）；`time` 仍必填，`time.n` 或 `time.t_final` 给出网格（u 给定时若给须与 u 长度一致；n 与 t_final 互斥）；输出字段不变，连续零输入 `interpolation` 缺省 foh、离散 none；`x0` 仍只用于 ss；`lsim` 升 0.6.0。`nichols`：SISO；`system` + `frequency`（与 bode/nyquist 相同的 explicit / logspace 对象，rad/s 或 Hz；目标依赖 `freqresp` + `frpipe`）；`phase` 选项照搬 bode（unwrap 缺省 true、branch_center_deg 缺省 0）；输出 `w`、`magnitude_db`、`phase_deg`、`h`（c128）、`critical_point = {phase_deg: −180, magnitude_db: 0}`；不做 MIMO、不自动选频、不做闭环稳定 / 裕度。实现：`lsim.rs` 的 `u` 可选与 time.n/t_final 校验；`nichols.rs` 复用 `freq_pipeline::parse_grid` / `evaluate` / `freqresp::mag_phase`；没有新内核（仍 43 个 / 40 已有）。golden：lsim 47（29 成功 + 18 错误；含 initial 的 n / t_final / zoh / t0 / 离散与 8 个新错误；`u_with_n`）；nichols 21（15 成功 + 6 错误；含 zero-on-grid −Inf/NaN 与相位 wrapped / center −180；zero-on-grid 按 `expect_postcondition_failed:["all_finite"]` 标注）；示例：lsim 加 `request.initial.json`，nichols 4 个请求 / 响应；规则 `rule_nichols`（lsim 规则复用并覆盖 initial）；4 个新变异（`nichols_mag_wrong`、`nichols_phase_wrong`、`nichols_h_wrong`、`nichols_critical_wrong`）。**实现决定（需检查者复核）**：`x0` 是第一个采样时刻 t0 的状态（initial 也用 t0；scipy `lsim` 把 X0 当 t=0，golden 对 zero input 在 t−t0 上求值并与 AEOI 对齐）；`initial` 只支持 ss（与现有 x0 规则一致）；`time.n` / `t_final` 可同时用于 u（须一致）；`nichols` 的 SISO 输出用 1-D `[nw]`，unit 为 rad/s / dB / deg；`magnitude_db` 的 |G|=0 为 `-Inf`、相位 `NaN` 并回显 `critical_point`。**开发中修掉的问题**：`EXTRA_BUMP_67` 第一版用 `_reset_patch` 把 lsim 从 0.5.1 重置成 0.5.0，改用 `_bump_minor_reset` 得 0.6.0；`missing_u` 从 SCHEMA 变 OPTION_CONFLICT，并新增 `E.VALIDATION.RANGE` 到 lsim 清单（t_final < t0）；lsim golden 的 zero-input t0 交叉核对把 scipy 的 X0 起点按 t−t0 处理；nichols 离散 tf golden 第一版误用了 z⁻¹ 形式（AEOI/bode 用 z 多项式）；zero-on-grid 第一版用了 improper tf（改为 proper，否则 IMPROPER_SYSTEM）；examples 文件名沿用上一批经验。定向一致性：lsim 52 通过 / 0 失败 / 3 跳过（initial 与旧用例）、nichols 22 通过 / 0 失败；全量一致性 2987 通过 / 0 失败 / 204 跳过（3191 例）；全量 195 种代理变异本地通过；`cargo test --workspace --release` 首次因 nichols zero-on-grid 成功用例的 `all_finite=false` 未标注而 receipt 失败，补 `expect_postcondition_failed` 后重跑通过；`validate_examples.py` 退出码 0（2346 个 golden 请求）；roadmap 111 / 111（100%），101 个算子，43 个内核（40 已有、0 待新写、3 推迟）。用户技能本地更新到 101 个；网页 `FN` 未加 `nichols`（`lsim` initial 也不在 `FN`）。**作者 2026-12-16 指示：做完后先不发布，不打 v0.5 tag、不触发 release。** 待复核：initial 的 time.n / t_final 约定与「x0 在 t0」语义、nichols 的 1-D 形状 / 相位约定 / critical_point、lsim 的 E.VALIDATION.RANGE 新错误码清单。
- v0.4.66（DeepSeek Harness，2026-12-16；已由本会话复核，见 v0.4.68）：第 29 批，`signal.design.ellip` 与新内核 `ellipfn`（原计划唯一待新写的内核，现已完成；43 个内核 40 已有 / 0 待新写 / 3 推迟）。作者的决定（2026-12-16，一轮 AskUserQuestion）：与 `butter` / `cheby1` 完全对齐（四带型、数字 / 模拟、三种截止写法、order 1…30、Rp/Rs、z/p/k + sos + b/a + system + type/order/domain/cutoff 等）；`cutoff` = 通带边缘（MATLAB Wp），另返回导出的 `stopband_edge`（与 cutoff 同结构）与逐边缘 `transition_ratio`（stopband/passband；低通/高通一个数，带通/带阻两个数）；`edge_meaning = passband_edge`；要求 0 < Rp < Rs。实现：`kernels::ellipfn`（AGM 的 K(m)/K'(m)、theta 级数 Jacobi sn/cn/dn、`ellipdeg`、逆 `sc`；全部经 libm）；`iir::ellipap` 与 `ellip_stop_ratio`；`butter.rs` 的 `Ellip` 算子与 `Proto::Ellip` 复用同一频率变换 / 双线性 / 边沿检查 / b/a 警告。**实现决定（需检查者复核）**：`ellipdeg` 的 q 展开取 7 项、theta 级数 200 项（与 scipy 相同的构造）；stopband edge 用原型比值 `1/√m` 经同一预畸变 / 频率变换 / 逆双线性导出；`transition_ratio` 按对应边缘的 stop/pass 比定义；z/p/k 的规则容差 1e-10（order 30 椭圆极点病态，scipy 对照差约 1.1e-12）；参考为 scipy `ellip` 的 z/p/k + 导出的阻带边缘，不是 MATLAB 的输出。**开发中修掉的问题**：theta 级数 n=0 项误加两次（θ3/θ4 恒等式错，dn(K) 失败）；`arc_jac_sc1` 走 Landen + 复 asin；`sos_consistent` 在模拟域为 null，未加入 `NA_ALLOWED` 导致误报 `W.EVIDENCE.POSTCONDITION_FAILED`；examples 文件名第一版多写了一层 `.json`；`gains` 之前的同类 schema 经验。golden：16 成功 + 9 错误；示例 4 个请求 / 响应；规则 `rule_ellip`；4 个新变异（`ellip_z_wrong`、`ellip_k_wrong`、`ellip_stopband_wrong`、`ellip_transition_wrong`）。定向一致性 29 / 29（25 golden + 3 默认值 + 1 方法选择）；全量一致性 2952 通过 / 0 失败 / 203 跳过（3155 例）；全量 191 种代理变异本地通过；`cargo test --workspace --release` 退出码 0；`validate_examples.py` 退出码 0（2312 个 golden 请求）。用户技能本地更新到 100 个；网页 `FN` 未加 `ellip`。待复核：`ellipfn` 的数值精度与 theta 级数参数、stopband_edge / transition_ratio 的定义、z/p/k 容差 1e-10、模拟域 sos=null 的 NA 处理。下一步只剩 `initial` 与 `nichols`。
- v0.4.65（DeepSeek Harness，2026-12-16；已由本会话复核，见 v0.4.68）：第 28 批，第 6 层 `control.analysis.rlocus` 与 `signal.rate.decimate`。作者的决定（2026-12-16，一轮 AskUserQuestion）：`rlocus` 只做 SISO、只返回 `gains` / `roots`（不做 breakaway / asymptotes、不接受 MIMO / 负增益）；`k` 可选，缺省 `0 + 200` 个系统尺度自适应的对数增益（`κ = ‖den‖₁/max(‖num‖₁,tiny)`，`G=0` 时 `κ=1`）；`roots` 为 c128 `[n,m]`，每列对应一个增益、按 `(实部, 虚部)` 升序；`1+k·D=0` 报 `E.VALIDATION.RANGE`。`decimate` 只做 MATLAB 缺省 IIR：Chebyshev I 8 阶、0.05 dB、`0.8/r`，零相位 `filtfilt`（MATLAB 奇对称延拓 `3·2L=24`），每 `r` 点取一；`x` 为 `[n]` / `[k,n]`（每行一个通道），`r` 为整数 ≥ 2，`n > 24`；输出 `y`、`r`、长度、通道与滤波器描述（order=8、ripple=0.05、cutoff=0.8/r、form=sos）；不实现 FIR / r=1 / 自定义阶数 / 复数。实现：`rlocus.rs` 用 `kernels::poly::roots`，缺省网格 201 个增益；`decimate.rs` 用 `kernels::iir` 设计 sos 并调用 `signal.filter.filtfilt`；README / conformance / profiles 10.93、10.94。golden：`rlocus` 13 成功 + 6 错误；`decimate` 11 成功 + 6 错误；examples 各 4 个请求 / 响应；规则 `rule_rlocus`、`rule_decimate`；5 个新变异（`rlocus_gains_wrong`、`rlocus_roots_wrong`、`decimate_y_wrong`、`decimate_r_wrong`、`decimate_filter_order_wrong`）。**实现决定（需检查者复核）**：`rlocus` 缺省网格是确定性的系统尺度自适应，不是 MATLAB 的自适应；`roots` 列为增益（同 MATLAB `r`），不做分支跟踪；`1+kD=0` 不返回无穷根；`decimate` 的参考是 `cheby1 + sosfiltfilt(padlen=24)`，scipy `decimate` 的缺省 padlen=21 在两端差约 0.02，不用它当参考。**开发中修掉的问题**：`gains` 输出 schema 误写为 JSON array（应为 Matrix）；`k` / `r` 的边界先被 schema 拦截，错误码按 `E.VALIDATION.SCHEMA` 写；`rule_rlocus` 的三处 check 元组长度不对导致运行器崩溃。定向一致性 38 / 38（19 + 17 golden + 2 方法选择）；全量一致性 2923 通过 / 0 失败 / 203 跳过（3126 例）；全量 187 种代理变异本地通过；`cargo test --workspace --release` 退出码 0；`validate_examples.py` 退出码 0（2289 个 golden 请求）。用户技能本地更新到 99 个；网页 `FN` 未加这两个算子。待复核：`rlocus` 缺省网格 / 形状 / `1+kD=0` 约定；`decimate` 的 padlen=24 与固定滤波器范围。
- v0.4.64（DeepSeek Harness，2026-12-16；已由本会话复核，见 v0.4.68）：第 27 批，第 6 层 `control.lti.minreal` 与 `control.lti.d2c`。作者的决定（2026-12-16，一轮 AskUserQuestion）：`minreal` 保持表示（ss→ss；SISO tf→tf、zpk→zpk；MIMO tf 先转块对角实现再最小化并返回 ss，发 `W.DOMAIN.REALIZATION_DEPENDENT`）；输出 `system`、`U`（ss / MIMO tf 的正交 Kalman 变换；tf/zpk 为 null）、`removed`、`tolerance`；`tol` 缺省 `sqrt(eps)`、相对（ss 为 `tol·σ_max`，tf/zpk 为根距离 `≤ tol·max(1,|p|,|z|)`）。`d2c` 支持 `zoh` / `foh` / `tustin`（缺省 zoh；tustin 支持 prewarp），不实现 matched；输入 / 输出按 c2d 惯例（ss/tf/zpk、MIMO、`output_kind`）；连续输入报 `E.DOMAIN.NOT_DISCRETE`；zoh/foh 的负实轴 / 零特征值报 `E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT`（不模仿 MATLAB 加状态；tustin 仍可用）。实现：`minreal.rs` 用 `kernels::svd` 做可控 / 可观矩阵的 Kalman 分解（复用 `ctrb_obsv::ctrb`），SISO tf/zpk 用 `poly::roots` 做相对容差零极对消，零分子视为零系统；`d2c.rs` 用 `kernels::logm`（主实对数）+ `timeresp::hold` 的 F1/F2 反解 zoh/foh，tustin 用 `(A_d+I)⁻¹`；没有新增内核（仍 43 个）。golden：`minreal` 28 成功 + 5 错误；`d2c` 23 成功 + 9 错误；examples 各 5 个请求 / 响应；`d2c` 的真值是已知连续系统（离散输入由 scipy `cont2discrete` / prewarp 公式构造），`minreal` 的 ss 真值是 numpy SVD Kalman 分解，tf/zpk 是根匹配参考（SISO tf 与 python-control 交叉核对）。一致性规则 `rule_minreal`、`rule_d2c`；6 个新代理变异（`minreal_removed_wrong`、`minreal_U_wrong`、`minreal_system_wrong`、`d2c_A_wrong`、`d2c_method_wrong`、`d2c_tf_num_wrong`）。**实现决定（需检查者复核）**：`U` 与最小实现的状态次序 / 正交基不唯一，golden 存 `removed`、最小维数、最小极点、tf/zpk 的 `system_ref`，规则只验不变量与 U 关系；`tol` 为相对容差；MIMO tf 返回 ss；`d2c` 的负实轴 / 零特征值报错而非加状态；`d2c` 不支持 matched；`d2c` 输出 ss 的比较按转移函数值 / 极点 / D，不要求逐元素等于参考。**开发中修掉的问题**：`minreal` 在 `rc = n` 但 `ro < n` 时漏乘可控性 SVD 的 T1，导致 U 关系错（被一致性规则抓到）；`d2c` 的 zpk golden 第一版把连续 z/p 当成离散输入，导致 zoh 误报负实轴；自定义 `tol` 的 golden 第一版没把 `tol` 写进 request。定向一致性 76 / 76（d2c 39 + minreal 37；含 golden、方法选择与默认值用例）；全量一致性 2885 通过 / 0 失败 / 203 跳过（3088 例）；全量 182 种代理变异本地通过；`cargo test --workspace --release` 退出码 0；`validate_examples.py` 退出码 0（2259 个 golden 请求）。用户技能本地更新到 97 个；网页 `FN` 未加这两个算子（`FN` 仍不含控制算子）。待复核：`U` 约定、`tol` 相对语义、MIMO tf→ss、`E.DOMAIN.NOT_DISCRETE` / `E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT` 两个新码、`d2c` 不实现 matched 与不加状态。
- v0.4.63（本会话，作者 2026-12-16 的决定）：intlinprog 接受空 `intcon`（按 LP）；deconv 保留 `u` 的前导 0，长度同 MATLAB；residue 按 MATLAB `mpoles`（相对 1e-3）分组重极点、Laurent 展开求留数、组中心对 `a^(m−1)` 做 Newton 修正，删去 `residues_resolved` 与 CLUSTERED 警告，重构检查改用分组后的模型分母（近重根被并时如实失败）；rule_residue 与 parity 改为分量相对误差，新变异 `residue_small_r_wrong`。三个算子升 MINOR 到 0.6.0（`EXTRA_BUMP_63`）。**deconv 的“商增长时 r 不可信”是本会话 v0.4.61 的误判（误差是相对 ‖u‖ 算的，r 相对自身是准的），没有加警告，已告诉作者。** 一致性 2809/0/203（3012 例），变异 176。
- v0.4.62（DeepSeek Harness，2026-12-16；已由本会话复核，见 v0.4.68）：第 26 批，第 5 层 `control.lti.balreal`（MATLAB 当前 `[sysb,g,TL,TR]=balreal(sys)`）。作者的决定（2026-12-16，两轮 AskUserQuestion）：只做 `balreal`；按 MATLAB 处理不稳定模态（分离稳定部分；不稳定 / 边界模态 g=Inf）；要求最小实现（非最小报错）；接受 ss/tf/zpk、连续+离散、MIMO；输出用当前 MATLAB 的 `TL`/`TR`（不输出旧 `T`/`Ti`）；稳定块在前、`g=[稳定 Hankel 奇异值降序…, Inf…]`；边界（连续 Re λ=0、离散 |λ|=1）算不稳定并发 `W.DOMAIN.UNSTABLE_SYSTEM`；稳定/不稳定子空间放进现有 `kernels::schur`（内核总数仍 43）。实现：`kernels::schur::stable_unstable_split`（有序复 Schur + 酉相邻交换 + 实部/虚部经 SVD 的实正交基）；`ctrb_obsv` 暴露 `minimal` / `num_rank` 供 BL-4 复用；`aeoi-control::balreal` 稳定块 Lyapunov（`lyap_refined`）+ Cholesky + SVD 平方根平衡、全阶 TL/TR、边界/不稳定警告、非最小错误、`n=0` 纯增益；新错误码 `E.DOMAIN.NONMINIMAL_REALIZATION`，无新警告码，`g` 的 `"Inf"` 登记为合法非有限输出。golden 24 例（18 成功 / 6 错误）：scipy 有序实 Schur + Lyapunov + Cholesky/SVD，小规模稳定块用 60 位 mpmath 的 Kronecker Lyapunov 解交叉核对（相对差 ≤ 1e-10）；成功覆盖连续稳定一二阶 / 复共轭 / MIMO / 缺陷 Jordan、离散一阶 / MIMO、tf / zpk / 前导 0 / 纯增益、混合（对角 / 耦合 / 复共轭+不稳定）、全不稳定、连续零边界、离散单位圆边界；错误覆盖非最小 ss、tf 零极点对消、improper、缺 system、A 非方阵、n=101。**实现决定（需检查者复核）**：TL/TR 与平衡 ss 不唯一，golden 存 `g_ref` / `ss_ref`，规则与 parity 只验 `TL·TR=I`、相似关系、分块、稳定 Gramian、特征值位置，不逐元素比较 TL/TR；边界严格按不稳定；MIMO tf 的块对角实现通常非最小而报错；`n=0` 允许。定向一致性 25/25（24 golden + 1 method）；全量一致性 2807 通过 / 0 失败 / 203 跳过（3010 例）；全量 175 种代理变异（含 3 个新变异）本地通过；`cargo test --workspace --release` 退出码 0；`validate_examples.py` 退出码 0（2194 个 golden 请求）。用户技能本地更新到 95 个；网页直接计算 `FN` 未加 `balreal`（当前 `FN` 只覆盖数值/多项式/统计等，控制算子都不在其中）；待有 propose_skills 时再提给作者。已知待复核：`balreal` 不在 `FN`；`E.DOMAIN.NONMINIMAL_REALIZATION` 为新码；`g` 输出是 Matrix（`shape=[n]`）。
- v0.4.61（本会话，复核 v0.4.59 与 v0.4.60）：`intlinprog`（随机 300 题对 HiGHS 全部一致）与 `deconv` 无正确性问题。`residue` 的单极点留数改为直接按 `N(p)/Π(p−p_g)^{m_g}` 求：原来在系数空间的共轭 Vandermonde 系统上求，范数精度好但小留数的分量精度丢失（15 次随机分母最小留数 6e-5、24 次多项式 1e-23 的留数 9e5，claim 仍为 verified）；重构后置条件改为相对于被求和项（原分母 `max(1,‖B‖)` 不随尺度，极点 1e100 时误判）。residue 升 0.5.1（PATCH，`EXTRA_BUMP_61`），golden +2。列给作者：intlinprog 空 `intcon` 报错（MATLAB 当 LP）；deconv 去掉 `u` 前导 0 后的长度与 MATLAB 不同；deconv 商增长时 `r` 前向误差大但 claim verified；residue 近重根标未验证（MATLAB 按 1e-3 当重根）；rule_residue 的容差 `1e-8·max(1,|ref|)` 不要求分量相对精度。**给实现者的教训：留数、特征向量这类逐个使用的量要按分量相对误差测；后置条件与算法在同一个病态空间里检查时查不出前向误差。**
- v0.4.60（DeepSeek Harness，2026-12-16；已由本会话复核，见上）：第 25 批，第 5 层 `fit.poly.residue`（正向）与 `fit.poly.deconv`（两输入长除法）。作者的决定（2026-12-16，经 AskUserQuestion）：`residue` 只做正向 `[r,p,k]`，不返回重数、不做逆向，极点按 `fit.poly.roots` 顺序、重极点相邻、留数按低次到高次；`deconv` 只做长除法，字段 `u`（被除式）/`v`（除式），去前导 0，q 长 `max(1, m−n+1)`、r 补零到 m。实现：`aeoi-core::poly` 扩展 `deconv` 与 `residue`（`roots` + 包含圆盘分簇；共轭 Vandermonde 用实 2n×2n 块 + `kernels::dense` LU / 精化；重构残差）；`aeoi-numeric` 两个算子与 trust / guards；没有新内核（`poly` 仍是已完成的 43 个内核之一），没有新错误 / 警告码。golden 58 例（deconv 17 成功 / 12 错误；residue 14 未 flag 成功 / 4 个重复极点 flag / 11 错误）；deconv 真值用精确有理数长除法 + 有理重构；residue 真值用已知整数根 / 共轭对 + 60 位 mpmath 留数 + 60 位重构，简单极点用 scipy 交叉核对。**实现决定（超出作者选项，请检查者复核）**：residue 对非精确重极点簇（含近重根）设 `residues_resolved = false`、发 `W.ACCURACY.CLUSTERED_ROOTS`、claim `unverified`，r/p/k 照常返回但不可依赖；精确零根（末尾 0 系数）不算簇。这样处理是因为 `(s+1)(s+1+1e-7)` 之类近重根合成二重极点时系数残差可以很小，但留数实际相差很多；不能只靠 `reconstruction_small`。golden 的 4 个重复极点用例按 flag 只核对分组 / warning，不比较数值；孤立极点 / 精确零根与真值在 T2 内。`deconv` 的前导 0 长度按 T-6 去掉后计（与 MATLAB 对原始长度可能不同）；零分子保留分母极点（常数分母直项 [0]）；这两点已写进 profile。测试：`cargo test -p aeoi-core poly::tests` 6/6；`parity_deconv` 29/29、`parity_residue` 29/29（最大误差/容差 3.3e-7 / 2.0e-7）；`deconv_example` / `residue_example` 通过；定向一致性 60/60（58 golden + 2 方法选择，无默认值字段）；全量一致性 2780 通过 / 0 失败 / 203 跳过（2983 例）；6 个新代理变异 `deconv_q_wrong`、`deconv_r_wrong`、`residue_r_wrong`、`residue_p_wrong`、`residue_k_wrong`、`residue_overclaim` 定向按预期失败（全量 172 种由 CI 运行）。`cargo test --workspace --release` 退出码 0；`validate_examples.py` 退出码 0（2169 个 golden 请求）；`cargo test --release -p aeoi-bridge -p aeoi-web` 通过；用户技能本地更新到 94 个；网页直接计算 `FN` 加了 `residue`（r/p/k）与 `deconv`（q/r）；待有 propose_skills 时再提给作者。
- v0.4.59（DeepSeek Harness，2026-12-16；已由本会话复核，见上）：第 24 批，`optim.linear.intlinprog`（MATLAB `intlinprog`，新内核 `milp` 复用 `lp`）。作者的决定（2026-12-16，经 AskUserQuestion）：输入用 MATLAB 字段 `f/intcon/A/b/Aeq/beq/lb/ub` + Matrix 编码，`intcon` 1-based；纯分支定界 + 平坦选项（`integer_tolerance` 1e-5、`relative_gap_tolerance` 1e-4、`max_nodes` 1e7，时间用 `exec.timeout_ms`），不支持 `x0` / options 对象；达到节点 / 时间上限且已有整数可行解时返回该解、`optimal=false`、claim `unverified`；输出 `x/fval/relative_gap/absolute_gap/optimal/nodes/lp_iterations/bounds_used`，回显 `intcon` 与生效容差。实现：`kernels::milp` 纯分支定界（best-bound、most-fractional、低分支先、无 cuts / presolve），根 LP 无界时先用目标 0 的可行性 B&B 判断整数可行性（可行→UNBOUNDED，不可行→INFEASIBLE）；`intlinprog` 校验 Matrix、1-based `intcon`、稀疏 A / Aeq 稠密化；后置条件 `primal_feasible`、`integer_feasible`、`proven_optimal`、`all_finite`。golden 43 例（22 最优、1 个 `max_nodes=2` 的 flagged 上限、20 错误），真值用 scipy HiGHS `milp` + 有界整数变量枚举交叉核对；另有 sparse A 和随机用例。一致性规则 `rule_intlinprog` 重算可行性 / 整数性 / 间隙 / 回显；3 个代理变异 `intlinprog_fval_wrong`、`intlinprog_x_infeasible`、`intlinprog_overclaim` 均按预期失败。本地：`cargo test --workspace --release` 退出码 0（含 `milp::tests` 4/4、`parity_intlinprog` 43/43、`intlinprog_example`）；`validate_examples.py` 退出码 0（2115 个 golden 请求）；定向一致性 53/53（43 golden + 9 defaults + 1 method）；全部一致性 2720 通过 / 0 失败 / 203 跳过（2923 例）；生成文件与 `write_manifests.py` / `targets.py` / `build_spec.py` 一致。已知边界：`lp_iterations` 只累计成功 LP 松弛的迭代数（`lp::solve` 的 Infeasible / Unbounded 错误不带迭代数）；`optimal=true` 是容差意义下（整数容差 + 相对间隙）的后验证书，不是对 LP 舍入误差的形式化证明；本版本无 x0 / options / cuts / presolve，稠密上限 200 变量、400 约束；网页直接计算 `FN` 未加 `intlinprog`（与现有 `linprog` / `fitlm` 一致，优化算子不在该小解释器里）。scipy `milp` 对无界 / 不可行都返回 status 4，这两个域错误的 golden 分类由构造和可行性 B&B 决定，不靠 scipy 的状态。用户技能本地更新到 92 个；待有 propose_skills 时再提给作者。
- v0.4.58（本会话，复核 v0.4.57）：`fitlm` 无问题。`geig` 三处已修：① ‖A‖/‖B‖ 极端的一般铅笔（`A·1e80, B·1e-80` 报 OVERFLOW；`A·1e-200, B` 特征向量 NaN）——改为 A、B 分别按 2 的幂缩放；② 共轭对不精确共轭、负虚部常排在前（GG-3）——一对共用一个 beta、alpha 精确共轭，一致性规则加了共轭对检查和变异 `geig_pair_flipped`；③ `residual_small` 对 NaN 失明。geig 升 0.5.1（PATCH，`EXTRA_BUMP_57`）。golden +2，一致性 2667/0/203（2870 例），变异 163 种全量通过。**给实现者的教训：极端量级要用一般（非三角）矩阵测；排序 / 配对约定要用随机输入统计检查。** 作者决定：fitlm 的 y 1e±200 溢出不改（如实标未验证）；qz 内核的依赖改为 `[]`（EISPACK 自包含，不能复用 schur），qz 在第 0 层、geig 在第 1 层。
- v0.4.57（DeepSeek Harness，2026-12-15；已由本会话复核，见上）：第 23 批，第 4 层 A 类目标 `eig(A,B)` 与统计目标 `fitlm`。作者的决定（2026-12-15）：`geig` 按 MATLAB 语义接受奇异 B，无穷 / 不定特征值用 `Inf` / `NaN` 放进 `values`，另回显有限的 `alpha`、`beta`，默认返回右特征向量；`fitlm` 默认自动加截距，`intercept = false` 时按 MATLAB 的无截距约定（`SST = Σy²`、F 对比零模型、分子自由度 `p`），NaN 行整行跳过，输出系数 / 标准误 / t / p / R² / 调整 R² / RMSE / SSE / SST / SSR / df / F 与 p。实现：新增 `kernels::qz`（EISPACK `qzhes`/`qzit`/`qzval`/`qzvec` 的 1-based Rust 移植，极端整体量级按 2 的偶数次幂缩放；`beta ≤ n·epsb` 按 0 分类）；`fitlm` 直接复用 `linreg::ls_fit`、`dist` 的 t/F 尾概率与 `sum::neumaier`，不调用 `regress` 算子，roadmap 依赖由 `op:regress` 改为 `linreg`、`dist`、`sum`（层从 4 变为 3）。golden 新增 36 + 23 例（geig 26 成功 / 10 错误，fitlm 13 成功 / 10 错误），真值用 mpmath 60 位；奇异铅笔的有限部分用正则子铅笔求，因为 scipy 对整对奇异铅笔的有限值不可靠；`alpha` / `beta` 的数值只约定比值与零性。自测了奇异 B（对角、随机、`B = 0`、上三角）、奇异铅笔、`1e-200`/`1e200` 整体缩放与 `1e-100`/`1e100` 相对量级、精确拟合 / 常数响应 / 病态设计。`cargo test --workspace --release` 退出码 0；`validate_examples.py` 退出码 0（2072 个 golden 请求与全部示例）；全量一致性 2665 通过 / 0 失败 / 203 跳过（2868 例），新增 6 个代理变异均按预期失败。网页直接计算 `FN` 的 `eig` 支持 `eig(A,B)`；`fitlm` 返回模型对象，直接计算器没有模型变量类型，未加入 `FN`。用户技能本地已更新到 91 个；DeepSeek Harness 环境没有 `propose_skills` 工具，待有该工具时再提给作者。待复核点：`qz` 内核依赖表仍按计划登记 `dense` / `schur`（层 3，geig 仍在层 4），但实现是 EISPACK 自包含移植；检查者需确认这是否可接受，或改为实际依赖 `[]`。
- 2026-12-15（本会话）：README 重写为精简的入口页（发布版是 v0.4.41 / 70 个算子；浏览器版含全部算子）；测试台的完整说明移到 `docs/testbench.md`。**README 里的进度表、算子列表、golden 数、一致性数字要随每批更新。**
- v0.4.56（本会话）：按作者决定修了复核 v0.4.55 发现的三处。Schur 内核的收缩判据改为 LAPACK dlahqr 的两步判据（经典判据 + Ahues–Tisseur）；max|a_ij| 在 [2^−450, 2^450] 之外时先按 2 的偶数次幂缩放；logm 的负实轴判定改为精确判定；LG-7 更正。经过 Schur 内核的 28 个算子各升 PATCH（G-3，作者选择；名单靠临时埋点跑全部请求得到，记在 `EXTRA_BUMP_56`）。golden 加了 8 例，是用原环境（py 3.10.13、numpy 1.26.3、scipy 1.12.0，`uv python install`）生成的，所以旧文件名不变；scipy 1.18.1 的 sqrtm 对 `mixed_negative_and_rotation` 给出错误结果。e2e 测试里写死了 lqr 的 manifest URI，升版本时要同步。一致性 2598/0/203（2801 例）。遗留：eig 的特征向量和 schur 的重构后置条件在极端量级下仍会如实标为未验证。
- v0.4.55（另一个 AI）：sqrtm（10.83，SQ-）、logm（10.84，LG-），`kernels::logm`，复 Schur 移到 `kernels::schur`。本会话复核：常规与边界输入对 scipy 约 1e-15，正确。发现的问题（已在 v0.4.56 修掉）：① **既有缺陷**：`kernels::schur::real_schur` 的 Householder 范数用 Σv² 开方，‖A‖ ≲ 1e-155 时下溢，eig 对 1e-200·[[2,0],[1,3]] 静默给出错误特征值，sqrtm / logm 报 NO_CONVERGENCE；建议在 schur_robust 里对超出范围的输入按 2 的幂缩放（正常输入逐位不变）。② LG-7 说正常输入平方根最多约 13 次、exitflag 恒为 0，不对：[[1,1e30],[0,1]] 用满 100 次、exitflag = 1（结果仍精确）。③ 实矩阵用容差把近负实轴的共轭对（如 −1 ± 1e-17i）判成负实轴，sqrtm 给 c128 的 i·I、logm 给非主对数，MATLAB 给实的主根 / 主对数；实输入可按实 Schur 的 1×1 块精确判定。
- v0.4.54：`signal.rate.resample`（10.81，RS-；MATLAB 的 firls × Kaiser 滤波器——等权重、这组频带下 firls 是截断理想低通的闭式解；MATLAB 对齐，L_half mod q = 0 时补 q 个零；`upfirdn_spot_check` 抽查 → spot_checked）、`stats.multivariate.pca`（10.82，PC-；MATLAB 六个输出、符号规则、NaN 行剔除再占位、T² 用数值秩、新警告 `W.NUMERICAL.RANK_DEFICIENT_DATA`）。`sinc` 从 fir1 移到 `kernels::window`（fir1 逐位不变），加 Kaiser、I0。一致性 2540/0/203（2743 例），数值规则 76/87，代理改写 152。
- v0.4.53（另一个 AI）：fft 0.6.0 加 `dimension = 2`（fft2 / ifft2，FT-7）；interp1、spline 0.6.0 加 `method = makima`（`kernels::spline::makima_slopes`，权重和严格为 0 才特判，不跟 scipy 的 1e-9 截断）。本会话复核数值（对 numpy fft2、scipy makima）无误；后续修正：一维 x 做 fft2 按行向量 [1, n]（作者决定，同 MATLAB），golden 改名 `fft2_{forward,inverse}_norm_*`，文件头日期。
- 测试台按问题筛选工具（`aeoi-bridge::select`，缺省开启）：七个类别的关键词表 + 元工具 `aeoi_load_tools`；**新算子要归到某个类别（`GROUPS` 的 prefixes），并把它对应的 MATLAB 函数名加进该类别的 `words`**，单元测试会检查每个算子都有类别。“空回合”卡片改为“重试”，说明 MALFORMED_FUNCTION_CALL 是模型端格式错误。
- 网页测试台（2026-12-13，不改规范版本）：KaTeX 0.16.47 内置（`rust/aeoi-web/static/vendor/katex-0.16.47/`），回答公式排版、工具结果矩阵排版、format short / long、输入预览、MATLAB 语法“直接计算”模式（`app.js` 里的小解释器，函数到工具的映射表 `FN`；新算子若对应常用 MATLAB 函数，顺手加进 `FN`）。第一次 Pages deploy 遇到 GitHub 端“Deployment failed, try again later”，已重跑。
- v0.4.52：moments 0.6.0 加 skewness / kurtosis / mode（SM-8 … SM-10；`kernels::stats::mean` 改为一步修正的近似正确舍入，ttest / cov 末位随之变化；`higher_moments_resolved` 后置条件）；pwelch 0.6.0 加 `method = periodogram`（PW-7）。一致性 2450/0/203（2653 例），代理改写 144。已有算子加选项用 `EXTRA_BUMP_52`（MINOR）。
- v0.4.51：分布函数 `stats.distribution.eval`（10.79，DF-；九种分布，pdf / cdf / inv，`tail = upper` 直接算，正态用双字标准化，离散分位数取最小整数）、`stats.test.ttest`（10.80，TT-；同 MATLAB ttest / ttest2，Welch，`decision_consistent` 后置条件）。`kernels::dist` 扩充（不完全 Gamma、Loader 点概率、`tail_root`）。一致性 2424/0/203（2627 例），数值规则 74/85，代理改写 140。
- v0.4.50：regress（10.77）、fminunc（10.78）。v0.4.49：E-11c 框架级 NaN / Inf 兜底（新算子合法的非有限输出要在 write_manifests.py 的 `NONFINITE_ALLOWED` 登记）。
- v0.4.48：spline、interp2。v0.4.47：ode23、integral2。v0.4.46：cov、histcounts。v0.4.45：spectrogram、hilbert。v0.4.44：conv、xcorr。v0.4.43：gradient、findpeaks。

## 另一会话引入、新算子必须遵守的规则
- `write_manifests.py` 末尾对所有算子统一升 MINOR（0.4.0 → 0.5.0）并声明 `bitwise`；golden 目录仍按 0.4.0（V-3a）。profile 头写 0.5.0。已有算子加选项时另加一次 MINOR（`EXTRA_BUMP_*`），profile 头同步。
- E-11b 残差后置条件；X-4c；V-11；TG-1/TG-2；`receipt.na_allowed`；input_hash 前补齐顶层默认值（H-1）；M-7b。
- manifest 里每个可能发出的错误码都要声明（CF-8 会查）；新的 warning 码登记到规范 5.1 的列表。
- F-8：OPTION_CONFLICT 必须带 `details.conflicting_fields`、`mode`、`mode_given`；两个补丁都要猜意图时另给 `ask_user`。
- schema 里写了 `default` 的字段，实现必须真的有这个缺省（套件会省略它比较结果）；没有自然缺省的字段设为必填。
- 补丁只能用 add / remove / replace（错误 schema 不收 move）。
- 一致性规则（`conformance/`）不得 import mpmath：CI 的 conformance 作业只装 numpy、scipy、jsonschema、referencing。高精度用 Fraction 或标准库 decimal（v0.4.52 曾因此让 CI 失败 30 例，`672b75d` 修正）。

## 写 profile 的教训
- 运算次序会影响逐位结果时写出 f64 次序；对称矩阵按 i ≤ j 算再镜像；二维插值写明先沿哪一维。
- 条款前缀先 grep 全规范确认没被用过（CV- 已被 convert 用；DF-、TT- 已被 v0.4.51 用）。
- 相位类输出按模 2π / 模 fs 比较。误差界要考虑二阶项。
- schema 联合类型用 `anyOf`，不用 `oneOf`。多层算法的错误要报根本原因。
- 参考库的同名方法不一定是同一个算法（scipy RGI "cubic" ≠ not-a-knot 张量积样条；scipy 离散 ppf(0) = −1 ≠ MATLAB 的 0）；用第二个库交叉核对。
- 统计量在“精确数据”上是舍入噪声：要有后置条件，golden 由生成脚本独立预测。落在 [0, 1] 的量用绝对误差比较；区间端点相消时相对半宽比较。
- 尾概率：两侧各自直接算；输入的舍入（z = (x − μ)/σ）在远尾也会放大 z² 倍，要带低位字。mpmath 求小概率的分位数时解对数方程。
- 一致性规则里独立的数值导数检查用四阶中心差分。
- “= 0”一类判据写成数值阈值。引用别的 profile 写明哪几款。阶数上限、错误码要进 profile。

## 环境注意
- 容器里 rustc 1.97.0，旧示例 build 字符串是 1.85.1：`regen_examples.py` 会改写所有示例的 build 行；只提交新算子（及被改动算子）的示例，其余 `git checkout`。regen 有时超过 2 分钟，放后台跑。
- 全套验证约 25 分钟（/tmp/verify.sh），用 run_in_background 跑并轮询（单次等待不超过 10 分钟）。验证在跑时不要改 rust/ 下的文件。
- `conformance/README.md` 的数字由做新算子的会话更新（v0.4.56 已更新到最新）。
- 解析允许 NaN 的数组输入要 `parse_array(..., allow_nonfinite = true)`（框架缺省拒绝 NaN）。
- 要让 golden 文件名不变，可以用 uv 装出 reference_env 里记录的 Python / numpy / scipy 版本再跑生成脚本（`uv python install 3.10.13`；`uv pip install numpy==… scipy==…`）。
- 重新跑旧的 golden 生成脚本会因 numpy / python 版本写进 reference_env 而改掉全部文件名：只保留本批新增或真正改动的用例，其余 `git checkout`、删掉新文件。
