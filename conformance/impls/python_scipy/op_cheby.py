"""signal.design.cheby1 (profile 10.52 CH-1 .. CH-4) and signal.design.cheby2 (10.53 C2-1 .. C2-4), written from
the profiles and the butter clauses they reference (10.24 BW-1 .. BW-6).

One design module for both (aeoi_iir): analog prototype (cheb1ap / cheb2ap) -> lp2lp / lp2hp / lp2bp / lp2bs in
zpk form -> prewarp 4 tan(pi Wn / 2) and bilinear transform (fs = 2) -> b/a by aeoi_lti.zpk2tf (the code of
control.lti.convert here) and sos by the BW-4 pairing. Both operator classes share `_ChebyBase`; they differ
only in the prototype, the name of the dB parameter and the meaning of the cutoff.
"""
import math

import numpy as np

import aeoi_common as C
import aeoi_iir as I
from aeoi_common import Fail

VERSION = "0.5.0"
CUTOFF_KEYS = ("cutoff_hz", "cutoff_normalized", "cutoff_rad_s")
N_CHECK = 64
BA_THRESHOLD = 1e-8
EDGE_TOL = 1e-10
SOS_TOL = 1e-10


def _manifest(op_id, kind):
    one = kind == 1
    pname = "passband_ripple_db" if one else "stopband_attenuation_db"
    letter = "Rp" if one else "Rs"
    edge = "通带边缘（|H|² = 10^(−Rp/10)）" if one else "阻带边缘（|H|² = 10^(−Rs/10)，衰减在这里首次达到 Rs）"
    proto = ("p_m = −sinh(μ + iπm/(2n))，μ = asinh(1/ε)/n，k = Re Π(−p)，偶数阶再除以 √(1 + ε²)" if one else
             "零点 i/sin(πm/(2n))（奇数阶去掉 m = 0），极点 1/(sinh μ·Re q + i cosh μ·Im q)，q = −exp(iπm/(2n))，"
             "μ = asinh(ε)/n，k = Re(Π(−p)/Π(−z))")
    errors = ["E.VALIDATION.SCHEMA", "E.VALIDATION.SHAPE", "E.VALIDATION.RANGE", "E.VALIDATION.OPTION_CONFLICT",
              "E.DOMAIN.ABOVE_NYQUIST", "E.VALIDATION.METHOD_UNAVAILABLE", "E.INTERNAL.PANIC"]
    guards_all = ["/z", "/p", "/k", "/sos", "/b", "/a", "/system"]
    return C.base_manifest(
        op_id, VERSION,
        title=("Chebyshev type I" if one else "Chebyshev type II") + " filter design (Python second implementation)",
        description=(f"设计切比雪夫 {'I' if one else 'II'} 型滤波器（= MATLAB cheby{kind}）："
                     + ("通带等波纹（passband_ripple_db = Rp），阻带单调。" if one else "通带单调，阻带等波纹（stopband_attenuation_db = Rs 为阻带最小衰减）。")
                     + f"截止频率是{edge}，不是 −3 dB 点；结果回显 edge_meaning。低通、高通、带通、带阻；数字（缺省）或模拟。"
                       "截止频率必须显式给出：数字用 cutoff_hz + sample_rate_hz 或 cutoff_normalized（= MATLAB Wn，1 = Nyquist），"
                       "模拟用 cutoff_rad_s 或 cutoff_hz。同时给出 z/p/k、sos 与 b/a；b/a 失去精度时警告。"),
        category="design", tags=["signal", "filter", "iir", "chebyshev", f"cheby{kind}"],
        applicability={"preconditions": [f"order 1 … {I.MAX_ORDER}", f"{pname} > 0（dB）", "截止频率恰好用一种写法给出", "数字：0 < Wn < 1"],
                       "not_for": ["要求 −3 dB 截止点的设计（用 signal.design.butter；这里的截止频率是" + ("通带" if one else "阻带") + "边缘）",
                                   "高阶滤波器的 b/a 形式（用 sos 或 zpk）"],
                       "siso_only": True},
        provenance={"algorithm": f"模拟原型：{proto}；ε² = 10^({letter}/10) − 1 用 expm1(r·ln10/10) 计算。频率变换 lp2lp / lp2hp / lp2bp / lp2bs（零极点形式，"
                                 "带通/带阻 wo = √(w1·w2)、bw = w2 − w1）；数字：预畸变 w = 4·tan(π·Wn/2) 后双线性变换（fs = 2），"
                                 "多余的零点放到 z = −1。b/a 由零极点展开（共轭对合成实二次式，与 control.lti.convert 同一段代码）；"
                                 "sos：极点组（共轭对；实极点按离单位圆的距离两两成组）按离单位圆由远到近排列，各取最近的零点（单极点组先取实零点），"
                                 "增益乘进第一节。检查：64 个频点（数字 ω_j = π(j + 1/2)/64；模拟在 [min 边缘/100, max 边缘·100] 上几何等距）。",
                    "references": [
                        {"type": "textbook", "cite": "A. V. Oppenheim, R. W. Schafer, Discrete-Time Signal Processing, 3rd ed., Pearson 2010, §7.1–7.2"},
                        {"type": "textbook", "cite": "T. W. Parks, C. S. Burrus, Digital Filter Design, Wiley 1987, Ch. 7"},
                        {"type": "textbook", "cite": "A. Antoniou, Digital Filters: Analysis, Design, and Signal Processing Applications, McGraw-Hill 2018, Ch. 10"}]},
        backend={"library": "aeoi-pyscipy aeoi_iir (Python complex arithmetic; no scipy.signal)",
                 "routine": f"aeoi_iir.cheb{kind}ap + aeoi_iir.design", "version": C.IMPL_VERSION,
                 "binding": "native", "license": "MIT OR Apache-2.0"},
        determinism="platform_bitwise", tolerance_class="T1",
        sparse_support={},
        encodings={"input": ["json"], "output": ["json"]},
        limits={"max_order": I.MAX_ORDER, "check_points": N_CHECK},
        accuracy_grade={"target": "B", "current": "C"},
        conformance={"target": "L2", "current": "L1"},
        errors=errors, warnings=["W.NUMERICAL.ILL_CONDITIONED"],
        receipt={"method_id": f"pyscipy:cheby{kind}:prototype-zpk-bilinear",
                 "assumptions": [
                     {"id": "spec_from_user", "statement": f"阶数、类型、{letter} 与截止频率（含单位）来自用户", "enforced_by": "validation"},
                     {"id": "edge_meaning", "statement": f"截止频率是{edge}", "enforced_by": "caller"},
                     {"id": "below_nyquist", "statement": "数字：截止频率低于 Nyquist", "enforced_by": "error:E.DOMAIN.ABOVE_NYQUIST"},
                     {"id": "ba_accuracy", "statement": "b/a 未失去精度（否则用 sos 或 zpk）", "enforced_by": "warning:W.NUMERICAL.ILL_CONDITIONED"}],
                 "exactness": {"class": "approximate", "bound_kind": "a_posteriori_heuristic"},
                 "postconditions": ["stable", "edge_gain", "sos_consistent", "all_finite"],
                 "na_allowed": ["sos_consistent"],
                 "coverage": {"stable": "full", "edge_gain": "full", "sos_consistent": "test_points", "all_finite": "full"},
                 "guards": {"stable": guards_all, "edge_gain": guards_all, "sos_consistent": ["/sos"], "all_finite": guards_all}},
    )


def _as_list(v):
    return [float(x) for x in v] if isinstance(v, list) else [float(v)]


def _cz(v):
    return [[C.enc_float(x.real), C.enc_float(x.imag)] for x in v]


class _ChebyBase(C.Operator):
    VERSION = VERSION
    KIND = 1
    PARAM = "passband_ripple_db"
    EDGE_MEANING = "passband_edge"

    def prepare(self, args):
        order = int(args["order"])
        r_db = float(args[self.PARAM])
        domain = args.get("domain", "digital")
        analog = domain == "analog"
        given = [k for k in CUTOFF_KEYS if k in args]
        fs = args.get("sample_rate_hz")
        ask = C.ask_user("问清截止频率与单位：数字滤波器给 cutoff_hz + sample_rate_hz 或 cutoff_normalized；模拟滤波器给 cutoff_rad_s 或 cutoff_hz")
        if len(given) != 1:
            raise Fail("E.VALIDATION.OPTION_CONFLICT",
                       ("没有给出截止频率" if not given else f"截止频率给了 {len(given)} 种写法（{', '.join(given)}）") + "：必须恰好给一种（BW-1）",
                       "/" + (given[1] if len(given) > 1 else "cutoff_normalized"),
                       {"conflicting_fields": given or list(CUTOFF_KEYS), "domain": domain, "domain_given": "domain" in args}, [ask])
        key = given[0]
        bad, conf = None, None
        if analog and key == "cutoff_normalized":
            bad, conf = "模拟滤波器不用归一化频率：给 cutoff_rad_s 或 cutoff_hz", [key, "domain"]
        elif analog and fs is not None:
            bad, conf = "模拟滤波器没有采样率：去掉 sample_rate_hz", ["sample_rate_hz", "domain"]
        elif not analog and key == "cutoff_rad_s":
            bad, conf = "数字滤波器不用 rad/s：给 cutoff_hz + sample_rate_hz 或 cutoff_normalized", [key, "domain"]
        elif not analog and key == "cutoff_hz" and fs is None:
            bad, conf = "给了 cutoff_hz 但没有 sample_rate_hz", [key, "sample_rate_hz"]
        elif not analog and key == "cutoff_normalized" and fs is not None:
            bad, conf = "cutoff_normalized 已经是相对 Nyquist 的值，不能再给 sample_rate_hz", [key, "sample_rate_hz"]
        if bad:
            raise Fail("E.VALIDATION.OPTION_CONFLICT", bad + "（BW-1）", "/" + key,
                       {"conflicting_fields": conf, "domain": domain, "domain_given": "domain" in args}, [ask])
        vals = _as_list(args[key])
        ftype = args.get("type") or ("low" if len(vals) == 1 else "bandpass")
        need = 1 if ftype in ("low", "high") else 2
        if len(vals) != need:
            raise Fail("E.VALIDATION.SHAPE", f"type = {ftype} 需要 {need} 个截止频率，给了 {len(vals)} 个（BW-2）", "/" + key,
                       {"type": ftype, "expected": need, "got": len(vals)},
                       [C.ask_user("确认滤波器类型与截止频率个数（带通/带阻给 [下限, 上限]）")])
        if order > I.MAX_ORDER:
            raise Fail("E.VALIDATION.RANGE", f"order = {order} 超过上限 {I.MAX_ORDER}", "/order",
                       {"limit": I.MAX_ORDER, "order": order}, [C.ask_user("降低阶数")])
        if need == 2 and not vals[0] < vals[1]:
            raise Fail("E.VALIDATION.RANGE", f"频带 [{vals[0]}, {vals[1]}] 要求下限 < 上限", "/" + key,
                       {"values": vals},
                       [C.patch_remedy("swap", "交换两端", [{"op": "replace", "path": "/" + key, "value": [vals[1], vals[0]]}],
                                       confidence="medium", confirm=True), C.ask_user("确认频带两端")])
        hz = None
        if analog:
            edges = [2.0 * math.pi * v for v in vals] if key == "cutoff_hz" else vals
            cutoff = {"rad_s": edges}
            if key == "cutoff_hz":
                cutoff["hz"] = vals
                hz = vals
        else:
            if key == "cutoff_hz":
                edges = [v / (float(fs) / 2.0) for v in vals]
                hz = vals
                cutoff = {"normalized": edges, "hz": vals}
            else:
                edges = vals
                cutoff = {"normalized": edges}
            for i, wn in enumerate(edges):
                if wn >= 1.0:
                    raise Fail("E.DOMAIN.ABOVE_NYQUIST",
                               f"截止频率 {vals[i]}{' Hz' if key == 'cutoff_hz' else ''} 不低于 Nyquist（归一化 {wn} ≥ 1）（BW-1）",
                               "/" + key, {"normalized": wn, "nyquist_hz": (float(fs) / 2.0) if fs is not None else None},
                               [C.ask_user("确认截止频率与采样率；截止频率必须低于采样率的一半")], retryable=False)
        return dict(order=order, r_db=r_db, analog=analog, domain=domain, ftype=ftype, edges=edges, cutoff=cutoff,
                    key=key, fs=None if fs is None else float(fs))

    def estimate(self, P):
        return {"order": P["order"], "poles": P["order"] * (1 if P["ftype"] in ("low", "high") else 2)}

    def prototype(self, n, r_db):
        raise NotImplementedError

    def execute(self, P):
        n, analog, ftype, edges = P["order"], P["analog"], P["ftype"], P["edges"]
        z0, p0, k0, e2 = self.prototype(n, P["r_db"])
        z, p, k = I.design((z0, p0, k0), ftype, edges, analog)
        b, a = I.zpk_to_ba(z, p, k)
        if analog:
            lo, hi = min(edges) / 100.0, max(edges) * 100.0
            pts = 1j * np.array([lo * (hi / lo) ** (j / (N_CHECK - 1)) for j in range(N_CHECK)])
            edge_pts = 1j * np.array(edges)
            sos = None
        else:
            pts = np.exp(1j * np.pi * (np.arange(N_CHECK) + 0.5) / N_CHECK)
            edge_pts = np.array([complex(math.cos(math.pi * w), math.sin(math.pi * w)) for w in edges])
            sos = I.zpk_to_sos(z, p, k)
        hz = I.zpk_response(z, p, k, pts)
        hmax = float(np.max(np.abs(hz)))
        hb = I.ba_response(b, a, pts, analog)
        ba_dev = float(np.max(np.abs(hb - hz))) / hmax if hmax > 0 else math.inf
        if not math.isfinite(ba_dev):
            ba_dev = math.inf
        if sos is not None:
            hs = I.sos_response(sos, pts)
            sos_dev = float(np.max(np.abs(hs - hz))) / hmax if hmax > 0 else math.inf
        else:
            sos_dev = None
        he = I.zpk_response(z, p, k, edge_pts)
        edge_err = float(np.max(np.abs(np.abs(he) ** 2 * (1.0 + e2) - 1.0)))
        if analog:
            stable = all(x.real < 0 for x in p)
            radius = max(x.real for x in p)
            cond = {"max_pole_real_part": radius, "note": "最右极点的实部（模拟滤波器）"}
        else:
            stable = all(abs(x) < 1.0 for x in p)
            radius = max(abs(x) for x in p)
            cond = {"max_pole_radius": radius, "note": "极点最大模（越接近 1，滤波越敏感）"}
        allv = [k] + b + a + [t for x in z + p for t in (x.real, x.imag)] + ([t for row in sos for t in row] if sos else [])
        finite = all(math.isfinite(v) for v in allv)
        warnings = []
        if ba_dev > BA_THRESHOLD:
            warnings.append({"code": "W.NUMERICAL.ILL_CONDITIONED",
                             "message": f"b/a 多项式形式已失去精度：64 个频点上其响应与零极点形式相差 {ba_dev:.2g}（相对最大增益，阈值 1e-8，BW-4）。"
                                        "请用 sos 或 zpk，不要用 b/a。",
                             "path": "/order",
                             "details": {"ba_relative_deviation": C.enc_float(ba_dev), "threshold": BA_THRESHOLD,
                                         "unreliable_fields": ["/b", "/a"]}})
        result = {"z": _cz(z), "p": _cz(p), "k": C.enc_float(k),
                  "sos": C.dense_f64(np.array(sos)) if sos is not None else None,
                  "b": [C.enc_float(v) for v in b], "a": [C.enc_float(v) for v in a],
                  "system": (None if (not analog and P["fs"] is None) else
                             {"kind": "zpk", "z": _cz(z), "p": _cz(p), "k": C.enc_float(k),
                              "ts": 0.0 if analog else 1.0 / P["fs"], "time_unit": "s"}),
                  "type": ftype, "order": n, "domain": P["domain"], "cutoff": P["cutoff"],
                  self.PARAM: P["r_db"], "edge_meaning": self.EDGE_MEANING}
        trust = {
            "convergence": {"applicable": False},
            "residual": {"edge_gain_error": edge_err, "sos_relative_deviation": sos_dev, "ba_relative_deviation": ba_dev,
                         "definition": "edge_gain_error = max |‖H(边缘)‖²·(1 + ε²) − 1|（由 zpk 求值）；*_relative_deviation = 64 个频点上与零极点响应之差的最大值 / max|H|"},
            "condition": cond,
            "error_estimate": {"applicable": False},
            "checks": {"stable": bool(stable), "edge_gain": bool(edge_err <= EDGE_TOL),
                       "sos_consistent": (None if sos is None else bool(sos_dev <= SOS_TOL)), "all_finite": bool(finite)},
            "accuracy_grade": "C", "credentials": None,
            "derived": {"edge_meaning": self.EDGE_MEANING, "edge_gain_target": 1.0 / (1.0 + e2), "epsilon_squared": e2,
                        "cutoff_given_as": P["key"], "prewarp": "none" if analog else "4·tan(π·Wn/2)（fs = 2）"},
        }
        return result, trust, warnings


class Cheby1(_ChebyBase):
    OP_ID = "signal.design.cheby1"
    KIND = 1
    PARAM = "passband_ripple_db"
    EDGE_MEANING = "passband_edge"
    MANIFEST = _manifest("signal.design.cheby1", 1)

    def prototype(self, n, r_db):
        return I.cheb1ap(n, r_db)


class Cheby2(_ChebyBase):
    OP_ID = "signal.design.cheby2"
    KIND = 2
    PARAM = "stopband_attenuation_db"
    EDGE_MEANING = "stopband_edge"
    MANIFEST = _manifest("signal.design.cheby2", 2)

    def prototype(self, n, r_db):
        return I.cheb2ap(n, r_db)
