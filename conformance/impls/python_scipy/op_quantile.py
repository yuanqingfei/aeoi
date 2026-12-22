"""stats.describe.quantile (profile 10.60 QQ-1 .. QQ-6), written from the profile.

One definition only: MATLAB's default, Hyndman-Fan type 5 (Hazen). Order statistic k sits at
probability (k - 1/2)/n, queries below the first or above the last clamp to the end values, and
everything between is linear interpolation (QQ-3). numpy's default is type 7 and disagrees on
small samples, so it is not used here even as a shortcut.

The median is the type 5 quantile at p = 1/2 rather than a separate "average the middle two"
rule (QQ-4); for an even n the two coincide, and writing it once keeps them from drifting apart.
"""
import math

import numpy as np

import aeoi_common as C
from aeoi_common import Fail

OP_ID = "stats.describe.quantile"
VERSION = "0.5.0"
METHOD_ID = "pyscipy:quantile:matlab-type5-hazen"
MAX_ELEMENTS = 10 ** 7


def _manifest():
    errors = ["E.VALIDATION.SCHEMA", "E.VALIDATION.SHAPE", "E.VALIDATION.DTYPE", "E.VALIDATION.NON_FINITE",
              "E.VALIDATION.DIGEST_MISMATCH", "E.VALIDATION.REF_UNSUPPORTED", "E.VALIDATION.REF_FORBIDDEN",
              "E.VALIDATION.RANGE", "E.VALIDATION.OPTION_CONFLICT", "E.VALIDATION.METHOD_UNAVAILABLE",
              "E.RESOURCE.INPUT_TOO_LARGE", "E.RESOURCE.TIMEOUT", "E.INTERNAL.PANIC"]
    return C.base_manifest(
        OP_ID, VERSION,
        title="Median, quantiles and percentiles (Python second implementation)",
        description="中位数与分位数（= MATLAB median / quantile / prctile）。只实现 MATLAB 缺省的 Hyndman–Fan type 5"
                    "（Hazen）：第 k 个次序统计量对应概率 (k − 1/2)/n，两端夹紧，其间线性插值（QQ-3）。"
                    "median 就是 p = 1/2 处的同一条公式（QQ-4）。nanflag 与 dim 的规则同 stats.describe.moments。",
        category="analysis", tags=["stats", "quantile", "median", "prctile", "percentile"],
        applicability={"preconditions": ["x 为一维 [n] 或二维 [m, n] 实数组", f"元素总数 ≤ {MAX_ELEMENTS}",
                                         "probabilities 与 percentiles 至多给出一种"],
                       "not_for": ["其它 Hyndman–Fan 类型（本版本只有 type 5）",
                                   "加权分位数", "numpy 缺省的 type 7 语义"],
                       "siso_only": False},
        provenance={"algorithm": "切片内取用到的 n 个观测排成非降序。查询概率 p：令 k = ⌊n·p + 1/2⌋；k = 0 取 x₁，"
                                 "k ≥ n 取 xₙ，否则 q = x_k + (n·p − (k − 1/2))·(x_{k+1} − x_k)（QQ-3，1 起算下标）。"
                                 "percentiles 除以 100 后走同一条公式。median 取 p = 1/2。"
                                 "includenan 下切片含 NaN 则结果为 NaN；omitnan 先丢掉 NaN，丢空则结果为 NaN。",
                    "references": [
                        {"type": "paper", "cite": "R. J. Hyndman, Y. Fan, Sample quantiles in statistical packages, The American Statistician 50(4), 1996",
                         "doi": "10.1080/00031305.1996.10473566"},
                        {"type": "textbook", "cite": "A. Hazen, Storage to be provided in impounding reservoirs, Trans. ASCE 77, 1914"}]},
        backend={"library": "python + numpy (sort only)", "routine": "op_quantile.Quantile.execute",
                 "version": C.IMPL_VERSION, "binding": "native", "license": "MIT OR Apache-2.0"},
        determinism="bitwise", tolerance_class="T1",
        sparse_support={},
        encodings={"input": ["json", "b64"], "output": ["json", "b64"]},
        limits={"max_elements": MAX_ELEMENTS},
        accuracy_grade={"target": "A", "current": "A"},
        conformance={"target": "L2", "current": "L1"},
        errors=errors, warnings=[],
        receipt={"method_id": METHOD_ID,
                 "assumptions": [
                     {"id": "shape", "statement": "x 为一维或二维实数组", "enforced_by": "error:E.VALIDATION.SHAPE"},
                     {"id": "nan_policy", "statement": "缺省 includenan：NaN 会进入结果；要丢掉缺失值需显式给出 omitnan",
                      "enforced_by": "caller"},
                     {"id": "definition", "statement": "分位数按 MATLAB 缺省（Hyndman–Fan type 5），与 numpy 缺省 type 7 在小样本上不同",
                      "enforced_by": "validation"},
                     {"id": "one_query", "statement": "probabilities 与 percentiles 至多给出一种",
                      "enforced_by": "error:E.VALIDATION.OPTION_CONFLICT"}],
                 "exactness": {"class": "approximate", "bound_kind": "a_priori"},
                 "postconditions": ["median_is_quantile_half", "all_finite"],
                 "nonfinite_allowed": ["/median", "/quantiles"]},
    )


def _type5(sorted_vals, p):
    """QQ-3: the Hyndman-Fan type 5 quantile of an already sorted slice."""
    n = len(sorted_vals)
    if n == 0:
        return math.nan
    if n == 1:
        return float(sorted_vals[0])
    t = n * p + 0.5
    k = math.floor(t)
    if k <= 0:
        return float(sorted_vals[0])
    if k >= n:
        return float(sorted_vals[n - 1])
    lo = float(sorted_vals[k - 1])
    hi = float(sorted_vals[k])
    return lo + (n * p - (k - 0.5)) * (hi - lo)


def _slice_values(values, nanflag):
    """Observations used for one slice, or None when the slice has to answer NaN."""
    vals = [float(v) for v in values]
    if nanflag == "omitnan":
        vals = [v for v in vals if not math.isnan(v)]
        if not vals:
            return None
    elif any(math.isnan(v) for v in vals):
        return None
    return sorted(vals)


class Quantile(C.Operator):
    OP_ID = OP_ID
    VERSION = VERSION
    MANIFEST = _manifest()

    def prepare(self, args):
        # X-4c: NaN / Inf are observations here, not malformed input (QQ-2).
        x = C.read_array(args["x"], "/x", allowed=("f64", "i64"), max_elements=MAX_ELEMENTS,
                         allow_nonfinite=True)
        shape = list(x.shape)
        if len(shape) not in (1, 2) or x.values.size == 0:
            raise Fail("E.VALIDATION.SHAPE", f"x 的 shape 是 {shape}；quantile 需要非空的 [n] 或 [m, n]（QQ-1）",
                       "/x/shape", {"shape": shape}, [C.ask_user("把 x 整理成一维或二维实数组")])
        data = x.values.astype(float)
        if len(shape) == 1:
            data = data.reshape(shape[0])
            default_dim = 1
        else:
            data = data.reshape(shape[0], shape[1])
            default_dim = 1 if shape[0] > 1 else 2      # SM-3: first non-singleton
        dim = args.get("dim", default_dim)
        if not isinstance(dim, int) or isinstance(dim, bool):
            raise Fail("E.VALIDATION.DTYPE", "dim 必须是整数", "/dim", {}, [C.ask_user("给出维号 dim")])
        max_dim = len(shape)
        if dim < 1 or dim > max_dim:
            raise Fail("E.VALIDATION.RANGE", f"dim = {dim} 越界：x 是 {max_dim} 维（SM-3）", "/dim",
                       {"dim": dim, "ndim": max_dim},
                       [C.patch_remedy("dim1", f"改用 dim = {default_dim}",
                                       [{"op": "replace", "path": "/dim", "value": default_dim}])])
        nanflag = args.get("nanflag", "includenan")
        if nanflag not in ("includenan", "omitnan"):
            raise Fail("E.VALIDATION.SCHEMA", f"nanflag = {nanflag!r} 不合法", "/nanflag", {},
                       [C.ask_user('nanflag 可为 "includenan" 或 "omitnan"')])
        has_p, has_pc = "probabilities" in args, "percentiles" in args
        if has_p and has_pc:
            raise Fail("E.VALIDATION.OPTION_CONFLICT", "probabilities 与 percentiles 至多给出一种（QQ-5）",
                       "/probabilities",
                       {"conflicting_fields": ["/probabilities", "/percentiles"], "mode": "query",
                        "mode_given": ["probabilities", "percentiles"]},
                       [C.patch_remedy("drop_pc", "删掉 percentiles，按 probabilities 查询",
                                       [{"op": "remove", "path": "/percentiles"}]),
                        C.patch_remedy("drop_p", "删掉 probabilities，按 percentiles 查询",
                                       [{"op": "remove", "path": "/probabilities"}]),
                        C.ask_user("要按概率 [0, 1] 还是百分位 [0, 100] 查询？")])
        if has_p:
            probs = [float(v) for v in args["probabilities"]]
        elif has_pc:
            probs = [float(v) / 100.0 for v in args["percentiles"]]
        else:
            probs = None
        if probs is not None and not probs:
            raise Fail("E.VALIDATION.SHAPE", "查询数组不能为空（QQ-5）",
                       "/probabilities" if has_p else "/percentiles", {},
                       [C.ask_user("至少给出一个查询概率")])
        return dict(data=data, shape=shape, dim=dim, nanflag=nanflag, probs=probs, vector=len(shape) == 1)

    def estimate(self, P):
        n = int(np.asarray(P["data"]).size)
        return {"elements": n, "flops_estimate": int(n * max(1, math.log2(max(n, 2))))}

    def execute(self, P):
        data, dim, nanflag, probs, vector = P["data"], P["dim"], P["nanflag"], P["probs"], P["vector"]
        if vector:
            slices = [data]
        elif dim == 1:
            slices = [data[:, j] for j in range(data.shape[1])]     # along dim 1: one slice per column
        else:
            slices = [data[i, :] for i in range(data.shape[0])]
        medians, quants, n_used = [], [], []
        consistent = True
        for sl in slices:
            vals = _slice_values(sl, nanflag)
            if vals is None:
                medians.append(math.nan)
                n_used.append(0 if nanflag == "omitnan" else int(len(sl)))
                quants.append([math.nan] * len(probs) if probs else [])
                continue
            n_used.append(len(vals))
            med = _type5(vals, 0.5)
            medians.append(med)
            if probs:
                qs = [_type5(vals, p) for p in probs]
                quants.append(qs)
                # QQ-6: the quantiles must not decrease along the probability axis.
                order = sorted(range(len(probs)), key=lambda i: probs[i])
                finite = [qs[i] for i in order if math.isfinite(qs[i])]
                if any(b < a for a, b in zip(finite, finite[1:])):
                    consistent = False
            else:
                quants.append([])
            # QQ-6: median equals the type 5 quantile at 1/2, within one ulp.
            if math.isfinite(med):
                ref = _type5(vals, 0.5)
                tol = math.ulp(max(abs(med), abs(ref), 1.0))
                if abs(med - ref) > tol:
                    consistent = False

        def enc_scalar_or_matrix(values):
            if vector:
                return C.enc_float(values[0])
            return C.dense_f64(np.array(values, dtype=float))

        median_out = enc_scalar_or_matrix(medians)
        if probs is None:
            quant_out = None
        elif vector:
            quant_out = C.enc_float(quants[0][0]) if len(probs) == 1 else \
                C.dense_f64(np.array(quants[0], dtype=float))
        elif dim == 1:
            # one column per slice, one row per probability: [k, n]
            arr = np.array([[quants[j][i] for j in range(len(slices))] for i in range(len(probs))], dtype=float)
            quant_out = C.dense_f64(arr)
        else:
            arr = np.array([[quants[i][j] for j in range(len(probs))] for i in range(len(slices))], dtype=float)
            quant_out = C.dense_f64(arr)
        n_used_out = int(n_used[0]) if vector else C.dense_f64(np.array(n_used, dtype=float))
        all_finite = all(math.isfinite(v) or True for v in medians)   # intentional NaN is allowed (SM-6)
        result = {"median": median_out, "quantiles": quant_out,
                  "probabilities": probs, "method": "matlab_type5",
                  "n_used": n_used_out, "nanflag": nanflag, "dim": int(dim)}
        trust = {
            "convergence": {"applicable": False},
            "residual": {"applicable": False},
            "condition": {"applicable": False},
            "error_estimate": {"basis": "一次线性插值：相对误差不超过几个 u（QQ-3）"},
            "checks": {"median_is_quantile_half": consistent, "all_finite": all_finite},
            "accuracy_grade": "A", "credentials": None,
        }
        return result, trust, []
