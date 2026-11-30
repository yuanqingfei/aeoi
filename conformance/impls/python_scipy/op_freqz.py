"""signal.design.freqz (profile 10.51 FZ-1 .. FZ-6), written from the profile and the bode clauses it references
(10.1 BD-4, BD-6).

Grid omega_k = (span * k) / n (FZ-1), or explicit w (rad/sample; Hz when fs is given: omega = (2 pi v) / fs).
B and A by Horner in z = cos(omega) + i sin(omega) (aeoi_iir.horner_tf -> aeoi_kernels.polyval_c, the Horner of
control.lti.bode's tf path here), b and a padded to the same length; sos = product of the sections.
First-order bounds c = gamma(2m) sum|c_i| / |P(z)| for numerator and denominator separately (FZ-3).
"""
import math

import numpy as np

import aeoi_common as C
import aeoi_iir as I
from aeoi_common import Fail

OP_ID = "signal.design.freqz"
VERSION = "0.5.0"
METHOD_ID = "pyscipy:freqz:horner"
MAX_POINTS = 10 ** 6
NEAR_POLE = 1e-6
ZERO_BOUND = 0.5
POLE_BOUND = 0.5
TWO_PI = 2.0 * math.pi


def _manifest():
    errors = ["E.VALIDATION.SCHEMA", "E.VALIDATION.SHAPE", "E.VALIDATION.DTYPE", "E.VALIDATION.NON_FINITE",
              "E.VALIDATION.DIGEST_MISMATCH", "E.VALIDATION.REF_UNSUPPORTED", "E.VALIDATION.REF_FORBIDDEN",
              "E.VALIDATION.OPTION_CONFLICT", "E.VALIDATION.ZERO_DENOMINATOR", "E.NUMERICAL.POLE_ON_GRID",
              "E.RESOURCE.OUTPUT_TOO_LARGE", "E.RESOURCE.INPUT_TOO_LARGE", "E.VALIDATION.METHOD_UNAVAILABLE", "E.INTERNAL.PANIC"]
    return C.base_manifest(
        OP_ID, VERSION,
        title="Frequency response of a digital filter (Python second implementation)",
        description="数字滤波器的频率响应（= MATLAB freqz）：H(e^{jω}) = B(e^{jω})/A(e^{jω})，ω 以 rad/sample 计。滤波器给 b（可带 a，缺省 [1]）或 sos。"
                    "缺省 [0, π) 上 512 个等距点（不含 π）；可给 n、whole = true（[0, 2π)）、采样率 fs（另返回 Hz 的 f），或显式频点 w（给了 fs 时以 Hz 计）。"
                    "返回复数 h、幅度（dB）、展开的相位（rad）与逐点相对误差界；用 Horner 求值（不用 FFT）。",
        category="analysis", tags=["signal", "filter", "freqz", "frequency-response", "iir", "fir"],
        applicability={"preconditions": ["b/a 或 sos 恰好给出一种", "频点不落在单位圆上的极点上", f"频点数 ≤ {MAX_POINTS}"],
                       "not_for": ["连续时间系统的频率响应（用 control.lti.bode）",
                                   "在零点附近读幅度（dB）或相位：那里 h 只有绝对精度（W.NUMERICAL.ZERO_ON_GRID）"],
                       "siso_only": True},
        provenance={"algorithm": "频点：ω_k = (span·k)/n，span = π（whole 时 2·π），k = 0 … n − 1；显式 w 原样使用（给了 fs 时 ω = (2π·v)/fs）；"
                                 "给 fs 时 f = (ω·fs)/(2π)。z = cos ω + i·sin ω（numpy，平台数学库）。b、a 补齐到同长 m，作为 z 的降幂多项式 Horner 求值，"
                                 "h = B/A；sos 为各节之积。误差界 c = γ(2m)·Σ|c_i|/|P(z)|，分子、分母分别计算，error_bound = c_num + c_den（sos 各节相加）。"
                                 "A = 0 或 c_den ≥ 1/2 的频点报 E.NUMERICAL.POLE_ON_GRID；max c_den > 1e-6 发 W.NUMERICAL.NEAR_POLE；"
                                 "c_num ≥ 1/2 或 h 恰为 0 的点发 W.NUMERICAL.ZERO_ON_GRID（h = 0 时幅度 −Inf dB、相位 NaN）。"
                                 "相位：第一个点取 atan2 的主值，之后加上与前一点 atan2 之差折到 (−π, π] 的值；NaN 点不更新参考（BD-6）。",
                    "references": [
                        {"type": "textbook", "cite": "A. V. Oppenheim, R. W. Schafer, Discrete-Time Signal Processing, 3rd ed., Pearson 2010, §5.1"},
                        {"type": "textbook", "cite": "N. J. Higham, Accuracy and Stability of Numerical Algorithms, 2nd ed., SIAM 2002, §5.1（Horner 的误差界）",
                         "doi": "10.1137/1.9780898718027"}]},
        backend={"library": "aeoi-pyscipy aeoi_iir / aeoi_kernels.polyval_c (numpy element-wise; no scipy.signal)",
                 "routine": "aeoi_iir.horner_tf", "version": C.IMPL_VERSION, "binding": "native", "license": "MIT OR Apache-2.0"},
        determinism="platform_bitwise", tolerance_class="T1",
        sparse_support={},
        encodings={"input": ["json", "b64"], "output": ["json", "b64"]},
        limits={"max_points": MAX_POINTS},
        accuracy_grade={"target": "A", "current": "B"},
        conformance={"target": "L2", "current": "L1"},
        errors=errors, warnings=["W.NUMERICAL.NEAR_POLE", "W.NUMERICAL.ZERO_ON_GRID"],
        receipt={"method_id": METHOD_ID,
                 "assumptions": [
                     {"id": "finite", "statement": "系数有限", "enforced_by": "error:E.VALIDATION.NON_FINITE"},
                     {"id": "no_pole", "statement": "频点不落在（数值上的）极点上", "enforced_by": "error:E.NUMERICAL.POLE_ON_GRID"},
                     {"id": "near_pole", "statement": "分母的相对误差界 ≤ 1e-6", "enforced_by": "warning:W.NUMERICAL.NEAR_POLE"},
                     {"id": "near_zero", "statement": "分子的相对误差界 < 1/2（否则 h 只有绝对精度）", "enforced_by": "warning:W.NUMERICAL.ZERO_ON_GRID"}],
                 "exactness": {"class": "approximate", "bound_kind": "a_priori"},
                 "postconditions": ["all_finite"],
                 "coverage": {"all_finite": "full"},
                 "guards": {"all_finite": ["/h", "/magnitude_db", "/phase"]}},
    )


def _wrap(d):
    """Principal value in (-pi, pi]."""
    if d > math.pi or d <= -math.pi:
        d = d - TWO_PI * math.ceil((d - math.pi) / TWO_PI)
        if d <= -math.pi:
            d += TWO_PI
        elif d > math.pi:
            d -= TWO_PI
    return d


def unwrap_phase(h):
    out = np.empty(len(h))
    prev_raw = None
    prev = None
    for k, v in enumerate(h):
        if v == 0 or not (math.isfinite(v.real) and math.isfinite(v.imag)):
            out[k] = math.nan
            continue
        raw = math.atan2(v.imag, v.real)
        if prev is None:
            ph = raw
        else:
            ph = prev + _wrap(raw - prev_raw)
        out[k] = ph
        prev, prev_raw = ph, raw
    return out


class Freqz(C.Operator):
    OP_ID = OP_ID
    VERSION = VERSION
    MANIFEST = _manifest()

    def prepare(self, args):
        F = I.parse_filter(args)
        fs = float(args["fs"]) if "fs" in args else None
        if "w" in args:
            conf = [k for k in ("n", "whole") if k in args]
            if conf:
                raise Fail("E.VALIDATION.OPTION_CONFLICT", f"给了显式频点 w，又给了 {' 与 '.join(conf)}：两种网格只能用一种（FZ-1）", "/" + conf[0],
                           {"conflicting_fields": ["w"] + conf, "mode": "explicit", "mode_given": True},
                           [C.patch_remedy("drop_n_whole", "去掉 n、whole，只用显式 w", [{"op": "remove", "path": "/" + k} for k in conf],
                                           confidence="high", confirm=False),
                            C.ask_user("问用户要显式频点还是等距网格")])
            v = [float(t) for t in args["w"]]
            if len(v) > MAX_POINTS:
                raise Fail("E.RESOURCE.OUTPUT_TOO_LARGE", f"{len(v)} 个频点超过上限 {MAX_POINTS}（FZ-1）", "/w",
                           {"limit": MAX_POINTS, "points": len(v)}, [C.ask_user("减少频点")])
            w = [(TWO_PI * t) / fs for t in v] if fs is not None else v
            grid = {"explicit": True}
            path_of = lambda k: f"/w/{k}"   # noqa: E731
        else:
            n = int(args.get("n", 512))
            whole = bool(args.get("whole", False))
            if n > MAX_POINTS:
                raise Fail("E.RESOURCE.OUTPUT_TOO_LARGE", f"n = {n} 超过上限 {MAX_POINTS}（FZ-1）", "/n",
                           {"limit": MAX_POINTS, "points": n},
                           [C.patch_remedy("cap_n", f"把 n 改为 {MAX_POINTS}", [{"op": "replace", "path": "/n", "value": MAX_POINTS}]),
                            C.ask_user("减少频点")])
            span = TWO_PI if whole else math.pi
            w = [(span * k) / n for k in range(n)]
            grid = {"n": n, "whole": whole}
            path_of = lambda k: "/n"   # noqa: E731
        return dict(F=F, w=np.array(w, dtype=float), fs=fs, grid=grid, path_of=path_of)

    def estimate(self, P):
        return {"points": len(P["w"])}

    def execute(self, P):
        F, w = P["F"], P["w"]
        z = I.unit_circle(w)
        h = np.ones(len(w), dtype=complex)
        cnum = np.zeros(len(w))
        cden = np.zeros(len(w))
        for b, a in F.sections:
            Bv, Av, cn, cd = I.horner_tf(b, a, z)
            bad = np.flatnonzero((Av == 0) | (cd >= POLE_BOUND))
            if bad.size:
                k = int(bad[0])
                raise Fail("E.NUMERICAL.POLE_ON_GRID",
                           f"频点 ω = {w[k]:.6g} rad/sample 落在单位圆上的极点上（分母为 0 或其相对误差界 ≥ 1/2）：响应没有有限值（FZ-3）",
                           P["path_of"](k), {"w": float(w[k]), "index": k, "denominator_relative_error_bound": C.enc_float(cd[k])},
                           [C.ask_user("去掉或微移这个频点（显式 w 或换一个 n）；单位圆上的极点说明滤波器临界稳定")],
                           agent_hint="去掉或微移这个频点；单位圆上的极点说明滤波器临界稳定")
            with np.errstate(divide="ignore", invalid="ignore"):
                h = h * (Bv / Av)
            cnum = cnum + cn
            cden = cden + cd
        eb = cnum + cden
        mag = np.abs(h)
        with np.errstate(divide="ignore"):
            mdb = np.where(mag > 0, 20.0 * np.log10(np.where(mag > 0, mag, 1.0)), -np.inf)
        phase = unwrap_phase(h)
        warnings = []
        if len(w) and float(np.max(cden)) > NEAR_POLE:
            k = int(np.argmax(cden))
            warnings.append({"code": "W.NUMERICAL.NEAR_POLE",
                             "message": f"频点 ω = {w[k]:.6g} 靠近单位圆附近的极点：分母的相对误差界 {cden[k]:.2g} > 1e-6，h 在那里大且不准（FZ-4）",
                             "path": P["path_of"](k),
                             "details": {"w": float(w[k]), "index": k, "denominator_relative_error_bound": float(cden[k])}})
        zmask = (cnum >= ZERO_BOUND) | (h == 0)
        if np.any(zmask):
            idx = np.flatnonzero(zmask)
            k = int(idx[0])
            warnings.append({"code": "W.NUMERICAL.ZERO_ON_GRID",
                             "message": f"{len(idx)} 个频点落在单位圆上的零点上或其附近（第一个 ω = {w[k]:.6g}）：那里 |h| 只有绝对精度，"
                                        "幅度（dB）与相位不可靠；h 恰为 0 时幅度记 −Inf dB、相位记 NaN（FZ-4）",
                             "path": P["path_of"](k),
                             "details": {"count": int(len(idx)), "first_w": float(w[k]), "first_index": k,
                                         "numerator_relative_error_bound": C.enc_float(cnum[k])}})
        f = None
        if P["fs"] is not None:
            f = C.dense_f64(np.array([(x * P["fs"]) / TWO_PI for x in w]))
        finite = bool(np.all(np.isfinite(h)) and np.all(np.isfinite(mdb)) and np.all(np.isfinite(phase)))
        result = {"h": C.dense_c128(h.real, h.imag), "w": C.dense_f64(w), "f": f,
                  "magnitude_db": C.dense_f64(mdb), "phase": C.dense_f64(phase), "grid": P["grid"],
                  "error_bound": C.dense_f64(eb)}
        trust = {
            "convergence": {"applicable": False},
            "residual": {"applicable": False},
            "error_estimate": {"h_rel_max": C.enc_float(float(np.max(eb))) if len(eb) else 0.0,
                               "numerator_rel_max": C.enc_float(float(np.max(cnum))) if len(eb) else 0.0,
                               "denominator_rel_max": C.enc_float(float(np.max(cden))) if len(eb) else 0.0,
                               "basis": "Horner 的一阶先验界 γ(2m)·Σ|c_i|/|P(e^{jω})|，分子、分母分别计算后相加；sos 各节相加（FZ-3）"},
            "checks": {"all_finite": finite},
            "accuracy_grade": "B", "credentials": None,
            "derived": {"phase_unit": "rad", "phase_unwrap": "BD-6：相邻 atan2 之差折到 (−π, π] 后累加；NaN 点不更新参考",
                        "evaluation": "Horner（不用 FFT）"},
        }
        return result, trust, warnings
