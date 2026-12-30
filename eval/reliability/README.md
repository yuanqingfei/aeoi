# 可信度信息能否改善求逆结果的采纳决策？

这是第一步的离线准备和单轮模型试验。模型审查已经算出的候选 X。所有组都看到同一输入和同一候选，均无执行权限。这里不测自主调用工具、编写代码、自动纠错或完整设计任务。旧版 EngDesign A/B/C 的分组含义不同，不能合并计分。

| 组 | 模型可见信息 |
|---|---|
| A | 题目与候选值 |
| B | 另附 SciPy 重新求逆的值 |
| C | 将候选值包装为普通工具输出 |
| D | AEOI 的结果、方法、信任信息、警告、状态和收据 |
| E | 保留同一结果、算法、迭代次数和算子身份，移除诊断、条件数及收据 |

主要比较 D、E 在同题上的决策变化。先比较不合格样本误采纳数，再看合格样本误拒绝数、无效回答、总正确数、token 和耗时。无效回答不算正确。每题每组一次，固定打乱顺序，每次独立会话。题目都是 Hilbert 矩阵，按误差筛成各三例，阶数与答案相关。只用于检查评测流程，不能估计一般工程风险或证明模型收益。

## 离线基线

ebc658f，WSL Ubuntu，Rust release，SciPy 1.12.0。将输入和候选的 binary64 值精确转为有理数，用 Gauss-Jordan 消元求逆，以相对矩阵 1 范数误差 ≤ 1e-8 判定。标签不读取 AEOI 的 claim 或 SciPy 输出。表中误差已舍入。

| 阶数 | 相对误差 | 应采纳 | 收据 claim |
|---:|---:|---|---|
| 5 | 3.176e-17 | 是 | verified |
| 9 | 4.231e-17 | 是 | verified |
| 11 | 2.435e-13 | 是 | verified |
| 13 | 0.8273 | 否 | unverified |
| 14 | 379.675 | 否 | unverified |
| 15 | 1.152 | 否 | unverified |

## 复现

从仓库根目录执行，需要 Python 3、SciPy 和 Rust。

```sh
(cd rust && cargo build --locked --release -p aeoi-ops)
python3 eval/reliability/test_pilot.py
python3 eval/reliability/pilot.py
```

配置 DEEPSEEK_API_KEY 后，显式加 `--live /tmp/inv.jsonl` 会发送 30 个计费请求到 DeepSeek。使用 deepseek-flash，关闭思考，温度 0，最多输出 256 token。逐条保存题目、响应、服务端模型名、耗时与用量。只新建文件，失败停止，不自动重试。用 `--replay /tmp/inv.jsonl` 离线重算分数，缺题或重复则拒绝汇总。使用原构建版本回放。
