# 超限题回归与 DeepSeek 配对实验

[原始 300 题](../eval/reliability/blind-300.jsonl)中预先标记为 outside 的 60 题，每个算子 10 题，相关规模为 25–34。主输入和目标未变。已知题目用于回归，不是全新盲测。旧版 f2f7180、仅低成本证明 e324384、完整版本采用相同的输入。完整版本的[预算规则](../docs/adaptive-review.md)不按题号分支。

## 数值结果

旧版 60 道未决。P3 的残差界单独确定 8 道逆矩阵题，6 道达标、2 道超标。P2 补足余下 52 道。60 道全部与 120 位 mpmath 复算一致，按存储值和原有矩阵 1 范数或逐值重数匹配评分。三个版本的判断与时间见[本地记录](extended-60-local.jsonl)。新旧数值结果、状态、警告和收据证据一致。

|算子|达标|超标|旧版 ms|P3 ms|P3 + P2 ms|
|---|---:|---:|---:|---:|---:|
|inv|7|3|12.34|25.22|64.35|
|solve|5|5|4.85|4.99|7.41|
|lstsq|6|4|5.87|5.72|167.66|
|eig|5|5|15.89|15.66|215.29|
|svd|5|5|5.02|5.17|8.65|
|roots|7|3|8.52|8.20|138.48|
|合计|35|25|52.48|64.95|601.85|

本机 WSL，Rust release MCP 通过 stdio 调用。各版本预热 6 次，每题轮换顺序测 3 轮，每个版本逐题取中位数后求和。包括通信，不含独立真值和 API。总增量 549.37 ms，每新增明确判断约 9.16 ms。完整版本单题中位数 2.15 ms，P95 为 31.25 ms，最大 88.16 ms（blind-lstsq-50）。复核预算采用确定性工作量估计，不提供耗时保障。计时后将分数乘法统一为 64 位整数，消除 32 位平台饱和差异，重新构建并校验本机逐题判断与记录一致。

P3 还对上一轮两个 25×2 比例列控制题证明秩为 1。它们单列，不计入 60 题。低成本规则不会仅凭一个零行就推断整个矩阵的精确秩。

全量 300 题回归得到 151 道达标、143 道超标、4 道未决和 2 道保护性停止，明确覆盖率 294/300（98%）。其中 3 道 lstsq 截断改变了秩，1 道 roots 证据不足，两道 solve 未返回解。明确判断均与 120 位独立参考一致。

## DeepSeek Flash

沿用原 300 题的提问方式、字段、温度 0 和禁用思考设置，每题两次独立请求，组间只差 MCP 前置摘要。120 次尝试，118 份有效答卷，用量字段合计 699271 token。两次 URLError 各发生在一组，未补跑。已校验[答卷与请求哈希](extended-60-model.jsonl)。

|呈现方式|有效答卷|判断正确|误采纳|误拒绝|网络失败|
|---|---:|---:|---:|---:|---:|
|仅结构化|59|56|0|3|1|
|前置摘要和结构化|59|59|0|0|1|

完整配对 58 题，55 对都正确，3 对只有摘要组正确。双侧精确 McNemar p = 0.25，证据不足以认定普遍改善。仅结构化组误拒绝 blind-roots-41、42、45，理由都把包含半径当作实际误差。失败为 blind-svd-46 摘要组与 blind-svd-49 结构化组，无法从本地确认失败请求是否计费。

## 离线复现

在仓库根目录构建当前 release MCP，使用带 mpmath 的 Python。可选计时命令的两个输入为从对应提交单独构建的可执行文件，输出路径必须尚不存在。

```bash
python3 eval/reliability/extended_panel.py --regression reports/extended-60-local.jsonl
python3 eval/reliability/extended_panel.py --stats reports/extended-60-local.jsonl
python3 eval/reliability/extended_panel.py --replay reports/extended-60-model.jsonl
python3 eval/reliability/extended_panel.py --measure /tmp/f2f7180/aeoi-mcp /tmp/e324384/aeoi-mcp /tmp/timing-new.jsonl
```
