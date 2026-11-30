"""optim.scalar.fminbnd (profile 10.46 FB-1 .. FB-6), written from the profile.

f is compiled with the expression language of this implementation (aeoi_expr, spec 3.15; the same code as
calculus.quadrature.integral). Brent's minimizer as published in Brent (1973) ch. 5 and Forsythe-Malcolm-Moler
(1977) fmin: golden section plus parabolic interpolation, never evaluating the end points; then the FB-4 grid
probe on 101 points and the FB-5 local probe at x +- 3 tol1.
"""
import math

import aeoi_common as C
import aeoi_expr as X
import op_integral as OI
from aeoi_common import Fail

OP_ID = "optim.scalar.fminbnd"
VERSION = "0.5.0"
METHOD_ID = "pyscipy:fminbnd:brent-fmin"
DEFAULT_TOL = 1e-4
DEFAULT_MAXEV = 500
PROBES = 100          # x1 + k (x2 - x1)/100, k = 0 .. 100
GOLD = 0.5 * (3.0 - math.sqrt(5.0))
SQRT_EPS = math.sqrt(C.EPS)


def _manifest():
    errors = ["E.VALIDATION.SCHEMA", "E.VALIDATION.RANGE", "E.VALIDATION.EXPRESSION", "E.NUMERICAL.NON_FINITE_EVALUATION",
              "E.NUMERICAL.NO_CONVERGENCE", "E.VALIDATION.METHOD_UNAVAILABLE", "E.INTERNAL.PANIC"]
    return C.base_manifest(
        OP_ID, VERSION,
        title="Bounded scalar minimization (Python second implementation)",
        description="在区间 [x1, x2] 上求单变量函数的局部极小（= MATLAB fminbnd）：f 用 3.15 表达式语言写，可带参数。"
                    "Brent 方法（黄金分割 + 抛物插值，端点不求值），缺省 tol_x = 1e-4、求值上限 500（同 MATLAB）。"
                    "结束后在含端点的 101 个等距点上探测 f：发现明显更低的点时发 W.ACCURACY.BETTER_POINT_FOUND 并给出该点。",
        category="analysis", tags=["optimization", "minimization", "fminbnd", "brent", "scalar"],
        applicability={"preconditions": ["f 在区间上连续", "区间有限且 x1 < x2"],
                       "not_for": ["全局极小的保证（只抽查 101 个点）", "多变量问题（用 fminsearch / fmincon）", "x 要求比 √ε·|x| 更精确的场合"],
                       "siso_only": True},
        provenance={"algorithm": "Brent（FMM fmin）：c = (3 − √5)/2，x = v = w = x1 + c(x2 − x1)，e = d = 0；每步 xm = (a + b)/2，"
                                 "tol1 = √ε·|x| + tol_x/3（ε = 2⁻⁵²），tol2 = 2·tol1；|x − xm| ≤ tol2 − (b − a)/2 时停止。"
                                 "|e| > tol1 时试抛物步（r = (x − w)(fx − fv)，q = (x − v)(fx − fw)，p = (x − v)q − (x − w)r，q = 2(q − r)，"
                                 "q > 0 时 p = −p，q = |q|，r = e，e = d）：|p| < |q·r/2| 且 q(a − x) < p < q(b − x) 时 d = p/q，u = x + d 离端点不足 tol2 时"
                                 "d = ±tol1（指向 xm）；否则黄金分割步 e = (x ≥ xm ? a − x : b − x)，d = c·e。u = x + d，|d| < tol1 时 u = x ± tol1。"
                                 "求值次数已达 max_evaluations 而未停止时报 E.NUMERICAL.NO_CONVERGENCE。"
                                 "之后：探测 x1 + (k·(x2 − x1))/100（k = 0 … 100，非有限值的探测点跳过）与 x ± 3·tol1（落在区间外的一侧跳过）。",
                    "references": [
                        {"type": "textbook", "cite": "R. P. Brent, Algorithms for Minimization without Derivatives, Prentice-Hall 1973, Ch. 5"},
                        {"type": "textbook", "cite": "G. E. Forsythe, M. A. Malcolm, C. B. Moler, Computer Methods for Mathematical Computations, Prentice-Hall 1977, §8.2（fmin）"}]},
        backend={"library": "aeoi-pyscipy op_fminbnd + aeoi_expr (Python floats; no scipy.optimize)",
                 "routine": "op_fminbnd.brent_fmin", "version": C.IMPL_VERSION, "binding": "native", "license": "MIT OR Apache-2.0"},
        determinism="platform_bitwise", tolerance_class="T2",
        sparse_support={},
        encodings={"input": ["json"], "output": ["json"]},
        limits={"max_evaluations": 100000, "max_expression_length": X.MAX_CHARS, "probe_points": PROBES + 1},
        accuracy_grade={"target": "B", "current": "C"},
        conformance={"target": "L2", "current": "L1"},
        errors=errors, warnings=["W.ACCURACY.BETTER_POINT_FOUND"],
        receipt={"method_id": METHOD_ID,
                 "assumptions": [
                     {"id": "expression", "statement": "f 是合法的 3.15 表达式", "enforced_by": "error:E.VALIDATION.EXPRESSION"},
                     {"id": "continuous", "statement": "f 在区间上连续", "enforced_by": "caller"},
                     {"id": "local_only", "statement": "结果只是局部极小；全局性只在 101 个探测点上抽查", "enforced_by": "check:grid_probe"},
                     {"id": "tolerance", "statement": "x 的精度约为 3·tol1 = 3(√ε·|x| + tol_x/3)", "enforced_by": "caller"}],
                 "exactness": {"class": "approximate", "bound_kind": "a_posteriori_heuristic"},
                 "postconditions": ["probe_local_minimum", "grid_probe", "all_finite"],
                 "coverage": {"probe_local_minimum": "test_points", "grid_probe": "sampled", "all_finite": "full"},
                 "guards": {"probe_local_minimum": ["/x", "/fval"], "grid_probe": ["/x", "/fval"], "all_finite": ["/x", "/fval"]}},
    )


def _sign_of(v, mag):
    """Fortran SIGN(mag, v): |mag| with the sign of v (v = 0 -> +)."""
    return abs(mag) if v >= 0 else -abs(mag)


def brent_fmin(f, x1, x2, tol, maxev):
    """Returns dict(x, fx, a, b, iterations, evaluations, converged, best=(x, f))."""
    a, b = x1, x2
    v = a + GOLD * (b - a)
    w = x = v
    e = d = 0.0
    fx = f(x)
    ev = 1
    fv = fw = fx
    it = 0
    while True:
        xm = 0.5 * (a + b)
        tol1 = SQRT_EPS * abs(x) + tol / 3.0
        tol2 = 2.0 * tol1
        if abs(x - xm) <= tol2 - 0.5 * (b - a):
            return dict(x=x, fx=fx, a=a, b=b, iterations=it, evaluations=ev, converged=True, tol1=tol1)
        if ev >= maxev:
            return dict(x=x, fx=fx, a=a, b=b, iterations=it, evaluations=ev, converged=False, tol1=tol1)
        it += 1
        golden = True
        if abs(e) > tol1:
            r = (x - w) * (fx - fv)
            q = (x - v) * (fx - fw)
            p = (x - v) * q - (x - w) * r
            q = 2.0 * (q - r)
            if q > 0.0:
                p = -p
            q = abs(q)
            r = e
            e = d
            if abs(p) < abs(0.5 * q * r) and p > q * (a - x) and p < q * (b - x):
                d = p / q
                u = x + d
                if (u - a) < tol2 or (b - u) < tol2:
                    d = _sign_of(xm - x, tol1)
                golden = False
        if golden:
            e = (a - x) if x >= xm else (b - x)
            d = GOLD * e
        u = x + d if abs(d) >= tol1 else x + _sign_of(d, tol1)
        fu = f(u)
        ev += 1
        if fu <= fx:
            if u >= x:
                a = x
            else:
                b = x
            v, fv = w, fw
            w, fw = x, fx
            x, fx = u, fu
        else:
            if u < x:
                a = u
            else:
                b = u
            if fu <= fw or w == x:
                v, fv = w, fw
                w, fw = u, fu
            elif fu <= fv or v == x or v == w:
                v, fv = u, fu


class Fminbnd(C.Operator):
    OP_ID = OP_ID
    VERSION = VERSION
    MANIFEST = _manifest()

    def prepare(self, args):
        src = args["expression"]
        var = args.get("variable", "x")
        params = args.get("params", {})
        names = [var] + list(params.keys())
        bad = X.check_names(names)
        if bad:
            kind, nm = bad
            path = "/variable" if nm == var and kind == "bad_name" else f"/params/{nm}"
            raise Fail("E.VALIDATION.EXPRESSION", f"名字 {nm!r} 不能用作变量（{kind}）（EX-2）", path,
                       {"path": path, "expression": src, "position": None, "kind": kind, "name": nm},
                       [C.ask_user("换一个变量名或参数名")])
        try:
            prog = X.compile_expr(src, names)
        except X.ExprError as e:
            raise OI._expr_fail(src, "/expression", e)
        x1, x2 = float(args["interval"][0]), float(args["interval"][1])
        if not (math.isfinite(x1) and math.isfinite(x2)) or not x1 < x2:
            rem = []
            if math.isfinite(x1) and math.isfinite(x2) and x1 > x2:
                rem.append(C.patch_remedy("swap", "交换两端", [{"op": "replace", "path": "/interval", "value": [x2, x1]}],
                                          confidence="high", confirm=False))
            rem.append(C.ask_user("确认搜索区间 [x1, x2]（x1 < x2）"))
            raise Fail("E.VALIDATION.RANGE", f"interval = [{args['interval'][0]}, {args['interval'][1]}]：要求有限的 x1 < x2（FB-1）", "/interval",
                       {"interval": [x1, x2]}, rem, agent_hint="按升序给出区间两端")
        return dict(prog=prog, vals0=[0.0] + [float(params[k]) for k in params], x1=x1, x2=x2,
                    tol=float(args.get("tol_x", DEFAULT_TOL)), maxev=int(args.get("max_evaluations", DEFAULT_MAXEV)))

    def estimate(self, P):
        return {"max_evaluations": P["maxev"], "probe_evaluations": PROBES + 3}

    def execute(self, P):
        prog, vals = P["prog"], list(P["vals0"])
        x1, x2, tol, maxev = P["x1"], P["x2"], P["tol"], P["maxev"]

        def raw(x):
            vals[0] = x
            return X.evaluate(prog, vals)

        def f(x):
            fx = raw(x)
            if not math.isfinite(fx):
                raise Fail("E.NUMERICAL.NON_FINITE_EVALUATION", f"f({x!r}) = {fx}：不是有限值（FB-2）", "/expression",
                           {"at": x, "value": str(fx)},
                           [C.ask_user("f 在区间内有奇点或超出定义域（如 log 的负自变量）：缩小区间或改写表达式")],
                           agent_hint="缩小区间避开奇点/定义域外的部分")
            return fx

        R = brent_fmin(f, x1, x2, tol, maxev)
        if not R["converged"]:
            raise Fail("E.NUMERICAL.NO_CONVERGENCE",
                       f"Brent 用完了 {maxev} 次求值仍未满足停止条件（FB-2）", "/max_evaluations",
                       {"evaluations": R["evaluations"], "max_evaluations": maxev, "best_x": R["x"], "best_f": R["fx"],
                        "bracket": [R["a"], R["b"]]},
                       [C.patch_remedy("raise_budget", f"把 max_evaluations 提高到 {max(2 * maxev, DEFAULT_MAXEV)}",
                                       [{"op": "replace", "path": "/max_evaluations", "value": min(100000, max(2 * maxev, DEFAULT_MAXEV))}],
                                       confidence="medium", confirm=False),
                        C.ask_user("或放宽 tol_x")])
        x, fx, tol1 = R["x"], R["fx"], R["tol1"]
        # FB-4 grid probe
        step = (x2 - x1) / PROBES
        best = None
        better = None
        for k in range(PROBES + 1):
            p = x1 + (k * (x2 - x1)) / PROBES
            fp = raw(p)
            if not math.isfinite(fp):
                continue
            if best is None or fp < best[1]:
                best = (p, fp)
            if fp < fx and abs(p - x) > step and (better is None or fp < better[1]):
                better = (p, fp)
        # FB-5 local probe
        h = 3.0 * tol1
        loc = {"h": h}
        ok_local = True
        for side, xp in (("f_left", x - h), ("f_right", x + h)):
            if xp < x1 or xp > x2:
                loc[side] = None
                continue
            fp = raw(xp)
            loc[side] = C.enc_float(fp)
            if not (fx <= fp):
                ok_local = False
        warnings = []
        if better is not None:
            warnings.append({"code": "W.ACCURACY.BETTER_POINT_FOUND",
                             "message": f"Brent 收敛到 x = {x:.7g}（f = {fx:.7g}），但探测点 x = {better[0]:.7g} 上 f = {better[1]:.7g} 更低："
                                        "返回的只是局部极小，区间里还有更低的谷（FB-4）",
                             "path": "/interval",
                             "details": {"x": better[0], "f": better[1], "returned_x": x, "returned_f": fx}})
        finite = math.isfinite(x) and math.isfinite(fx)
        result = {"x": x, "fval": fx, "interval": [x1, x2], "final_bracket": [R["a"], R["b"]],
                  "iterations": R["iterations"], "evaluations": R["evaluations"], "tol_x": tol, "max_evaluations": maxev,
                  "best_probe": {"x": best[0], "f": best[1]} if best is not None else {"x": None, "f": None}}
        trust = {
            "convergence": {"applicable": True, "converged": True, "iterations": R["iterations"],
                            "criterion": "|x − (a + b)/2| ≤ tol2 − (b − a)/2，tol2 = 2(√ε·|x| + tol_x/3)"},
            "residual": {"local_probe": loc, "probe_points": PROBES + 1, "probe_step": step},
            "condition": {"applicable": False},
            "error_estimate": {"x_abs": (R["b"] - R["a"]) / 2.0,
                               "basis": "f 在最终区间上单峰时极小点在 [a, b] 内（非严格）"},
            "checks": {"probe_local_minimum": bool(ok_local), "grid_probe": better is None, "all_finite": bool(finite)},
            "accuracy_grade": "C", "credentials": None,
            "derived": {"optimum": "local", "probe_extra_evaluations": PROBES + 3},
        }
        return result, trust, warnings
