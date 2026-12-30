# AEOI Python SDK · AEOI Python SDK

## [精度目标与三态判断 · Accuracy targets](../../spec-v0.4.md#sec-4-6)

支持该扩展的实现可按下例声明能力，在相应算子的输入 schema 中声明可选非负数 `target_relative_error`。成功计算且收到目标时，把判断放入 `Result(error_estimate=...)`。辅助函数只组织算子提供的证据，不执行验证。

Declare support only for implemented features. An operator accepting the optional target supplies evidence in its successful response. This example reports insufficient evidence.

```python
from aeoi_sdk import Capabilities, accuracy_assessment

caps = Capabilities(request=["target_relative_error"], envelope=["accuracy_assessment"])
estimate = {"accuracy_assessment": accuracy_assessment(
    "/x", 1e-8, "matrix_1", "inconclusive", "dimension_limit")}
```

[中文规范](../../spec-v0.4.md) · [English specification](../../spec-v0.4.en.md) · [能力协商 / Capability negotiation §8.6](../../spec-v0.4.en.md#sec-8-6)

用这个 SDK 可以在 Python 里实现一个符合 AEOI 的服务端。它只做每个实现都要做的那部分：manifest、信封、收据、结构化错误、哈希与能力协商。**数值结论由算子自己给出**：SDK 不替算子判断结果好不好，算子报告哪些后置条件成立，SDK 原样转述。

This SDK implements the parts of AEOI that every server needs — manifests, envelopes, receipts,
structured errors, hashing and capability negotiation — so that a new implementation starts from
its own numerics. **It makes no numerical claim of its own**: the operator reports which
postconditions hold and the SDK passes that through unchanged.

## 为什么用它 · Why use it

一个符合规范的服务端要做对的事情比看上去多：错误要带 JSON Pointer 和可执行的修复补丁，收据里的 claim 要由后置条件推出而不是自己选，请求哈希要排除 `exec`，不支持的请求字段必须报错而不是忽略。这些都在 SDK 里，照 [`examples/`](examples/) 写算子即可。

A conforming server has more to get right than it looks: errors carry a JSON Pointer and an
actionable patch, the claim in the receipt is derived from the postconditions rather than chosen,
the request hash excludes `exec`, and an unsupported request field must be rejected rather than
ignored. The SDK does these; write operators the way [`examples/`](examples/) does.

## 快速开始 · Quick start

```sh
pip install jsonschema          # the only dependency; without it a built-in fallback is used
python3 sdk/python/examples/server.py      # speaks MCP over stdio
```

```python
from aeoi_sdk import Manifest, Operator, Result, Server, errors, matrix

MANIFEST = Manifest(
    operator_id="demo.vector.scale", version="0.1.0",
    title="Scale a vector", description="Multiply every element by a factor.",
    input_schema={...}, output_schema={...},
    method_id="demo:vector_scale:elementwise",   # your own prefix, never aeoi: (MS-2)
    routine="python float multiplication",
    algorithm="Multiply each element by the factor in binary64.",
    references=[{"type": "textbook", "cite": "..."}],
    library="python-stdlib", library_version="3", license="MIT",
    preconditions=["x is a dense f64 array"],
    exactness={"class": "correctly_rounded", "bound_kind": "rigorous"},
    postconditions=["all_finite"], determinism="bitwise", tolerance_class="T0",
    accuracy_grade="A", errors=["E.VALIDATION.SCHEMA", "E.VALIDATION.SHAPE"],
)

class VectorScale(Operator):
    manifest = MANIFEST
    def compute(self, arguments):
        data, shape = matrix.decode(arguments["x"], "/x")
        y = [v * float(arguments["factor"]) for v in data]
        return Result(output={"y": matrix.encode(y, shape)}, arrays=[y],
                      checks={"all_finite": matrix.all_finite(y)})

Server([VectorScale()], name="my-impl", version="0.1.0").serve()
```

## 两个示例 · Two examples

| 文件 / File | 说明 / What it shows |
|---|---|
| [`examples/minimal_op.py`](examples/minimal_op.py) | 最小算子：契约、指向出错输入的校验错误、带补丁的修复建议、一个后置条件。<br>The smallest operator: a contract, validation errors that point at the offending input, a remediation patch, one postcondition. |
| [`examples/numeric_op.py`](examples/numeric_op.py) | 数值算子：后验残差、条件数、奇异判据按量级表达、后置条件不成立时如实降级。<br>A numeric operator: an a-posteriori residual, a condition estimate, a scale-aware singularity test, and an honest downgrade when a postcondition fails. |

## 自己检查 · Checking your server

```sh
python3 -I sdk/python/test_sdk.py                      # manifests and envelopes against schemas/
python3 -I conformance/capability_check.py \
        --impl "python3 sdk/python/examples/server.py" \
        --probe '{"name":"demo_linalg_solve2","arguments":{"A":{"dtype":"f64","shape":[2,2],"data":[4,7,2,6]},"b":{"dtype":"f64","shape":[2],"data":[1,1]}}}'
```

第一条用仓库里的 `schemas/*.schema.json` 校验你的 manifest 与信封，第二条按 §8.6 检查能力协商。要做算子级的数值对照，见[一致性套件](../../conformance/README.md)与[接入清单](../../spec-v0.4.md#sec-9-3)。

The first validates your manifests and envelopes against this repository's schemas; the second
checks capability negotiation against §8.6. For numerical comparison of operators see the
[conformance suite](../../conformance/README.md) and the [checklist](../../spec-v0.4.en.md#sec-9-3).

## SDK 不做什么 · What the SDK does not do

- **不做数值。** 算法、误差界和后置条件由你来写；SDK 不提供任何算子实现。
- **不替你声明能力。** `Capabilities(...)` 里写你真正支持的特性；声明了却不支持比不声明更糟。
- **不是第二实现。** 仓库里的[第二实现](../../conformance/impls/python_scipy/)是照规范独立重写的，不依赖本 SDK；两者共用代码就失去了交叉验证的意义。

- **No numerics.** You write the algorithm, the error bounds and the postconditions; the SDK ships no operator.
- **No capabilities on your behalf.** Declare in `Capabilities(...)` only what you support; declaring more is worse than declaring nothing.
- **Not the second implementation.** The repository's [second implementation](../../conformance/impls/python_scipy/) is an independent rewrite from the spec and does not use this SDK; sharing code between them would defeat the cross-check.

## 版本 · Versioning

SDK 版本与规范版本相互独立。本 SDK 产出 `aeoi/0.4` 线协议的信封。算子版本按 [§9.2 的 G-1 … G-3](../../spec-v0.4.md#sec-9-2) 递进：改变缺省结果升 MAJOR/MINOR，修 bug 升 PATCH。

The SDK version is independent of the specification version. This SDK emits `aeoi/0.4`
envelopes. Version your operators by [§9.2 G-1 … G-3](../../spec-v0.4.en.md#sec-9-2).

## 许可 · License

与仓库一致：代码 MIT OR Apache-2.0，规范 CC-BY-4.0。
Same as the repository: code under MIT OR Apache-2.0, specification under CC-BY-4.0.
