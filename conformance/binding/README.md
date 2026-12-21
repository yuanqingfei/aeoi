# CF-12 绑定层一致性

本套件把工具声明、模型输入、调用和结果呈现当作可观察接口。算子的数值一致性仍由 [CF-1 至 CF-11](../README.md) 单独报告。以下命令在仓库根目录运行，Python 仅使用标准库。

## 离线检查

```sh
(cd rust && cargo build --locked --release -p aeoi-web --example cf12 --bin aeoi-web)
python3 -I conformance/binding/run.py --adapter rust/target/release/examples/cf12 --report binding-offline.json
python3 -I conformance/binding/model.py --web rust/target/release/aeoi-web --rehearse --report binding-rehearsal.json
```

Windows 直接运行编译产物时追加 `.exe`。适配器构建后，两条测试都不需要网络或 API Key。CI 的 `binding` 作业分别上传两个 JSON。第一份记录套件与适配器的 SHA-256、各组判定和反例结果。每组从真实响应中改坏一处并重新判定，未发现反例也算失败。第二份用脚本代替模型，验证真实评测程序的调用与计分路径。两份均不代表任何模型的答题能力。

| 组 | 检查内容 |
|---|---|
| catalog | 遍历所有 manifest 和输入 schema，对照 Gemini 与 OpenAI 兼容声明、参数来源、系统原样传递提示、Gemini 局部 required 和有损映射，包括 BMD 二选一 |
| selection | BMD 中英文选组、历史保留、无匹配回退、按需加载 |
| grounding | 用户引文、排除系统提示、SI 词头、角频率换算、数组多段引文、候选片段与补丁回放 |
| convention | feedback.sign 默认 −1 与覆盖为 +1 的回显 |
| repairs | PID 冲突与 Lyapunov 嵌套矩阵的补丁回放、BMD 完整输入校验 |
| compact | 系统 JSON 原样传递、长数组抽样下标与完整用户信封 |
| policy | 宿主和请求对方法、后端库与精确性的交集，空集返回 METHOD_UNAVAILABLE |
| budget | 1、2、4 回合的提示与末轮限制，禁止代提交，保留模型提交 |

## 接入其他绑定

`--adapter` 接受可执行文件路径。进程使用 UTF-8 JSON Lines，每行一个请求，依次向标准输出写一行 JSON 并刷新，诊断写标准错误，输入关闭后退出。一次套件使用同一进程，各请求独立。超时为 180 秒。参考[适配器](../../rust/aeoi-web/examples/cf12.rs)和[判定代码](run.py)。

| action | 其他输入字段 | 返回对象 |
|---|---|---|
| catalog | 无 | gemini 为 functionDeclarations 数组，openai 为 tools 数组，prompt 为系统提示，losses 为按 name 列出的 changes 数组，每项是路径和说明二元组 |
| select | text、prior 工具名列表、可选 load.categories | selection 含 groups 和 all，tools 为可见名称 |
| call | name、args、history（role 和 text）、可选 host 方法策略 | envelope 为原始信封，view 为模型视图（抽样上限 16） |
| view | envelope、limit | 模型可见的信封 |
| budget | limit、可选 submit 对象 | 模拟每轮请求 poles_zeros，只有收到 submit 且仅可提交时才提交。返回 turns（每轮 system、last 用户提示或空串、tools 名称）、budget_notices、executed 普通工具执行数、submission、stopped |

首版针对 AEOI 中文参考绑定，校验部分固定中文提示、组名与策略，第三方实现如有不同的传输格式可在适配器里转换。抽查的算例与反例不能证明所有语义或提供商版本兼容。

## 单独运行真实模型评测

显式指定模型会使用对应服务的额度。设置提供商环境变量后运行，例如使用 `GEMINI_API_KEY` 并把 `MODEL` 设为账号可用的模型 ID。

```sh
python3 -I conformance/binding/model.py --web rust/target/release/aeoi-web --model "gemini:$MODEL" --report binding-live.json
```

也可用 `openai:模型ID` 或配置 `OPENAI_COMPAT_BASE_URL` 和 `OPENAI_COMPAT_API_KEY` 后使用 `compat:模型ID`。GitHub Actions 的 **CF-12 live model** 只在 main 上手动运行，需要仓库 secret `GEMINI_API_KEY`。仅上传 `binding-live.json`，不使用网页演示代理。

三道题分别要求在采样周期缺失时追问、从分组数据计算 BMD 及置信界、求解 Lyapunov 矩阵。每题最多 5 回合。报告按题列出工具选择、参数产生的数值与参考调用是否相符、答案是否命中、纠错与回合数。追问题参数项为 null。数值命中不保证自然语言中的单位与解释正确。模型模式与脚本模式共用题目指纹，原始对话仅在临时目录处理。退出码 0 表示全部通过，1 表示有题未通过，2 表示评测未完成。配额用尽或提供商报错不会被计为通过。
