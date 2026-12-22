"""nonlinear.root.fzero (profile 10.26 FZ-1 .. FZ-4), written from the profile.

Brent's zeroin on a sign-changing bracket. Either `bracket` or `x0` is given, never both: with
`x0` the operator searches outward exactly as MATLAB does (dx = |x0|/50, alternating sides,
dx scaled by sqrt(2) each round) and then says so, because the root it finds that way need not
be the one the caller had in mind (FZ-1, W.DOMAIN.BRACKET_SEARCHED).

A sign change is not the same as a root: tan(x) changes sign across its pole. The `not_a_pole`
postcondition compares |f| at the answer with |f| at the ends of the initial bracket, so a pole
comes back marked unreliable instead of as a root (FZ-4).
"""
import math

import aeoi_common as C
import aeoi_expr as X
from aeoi_common import Fail

OP_ID = "nonlinear.root.fzero"
VERSION = "0.5.0"
METHOD_ID = "pyscipy:fzero:brent-zeroin"
MAX_SEARCH = 200
MAX_ITER = 200
EPS = 2.0 ** -52


def _manifest():
    errors = ["E.VALIDATION.SCHEMA", "E.VALIDATION.RANGE", "E.VALIDATION.OPTION_CONFLICT",
              "E.VALIDATION.EXPRESSION", "E.VALIDATION.METHOD_UNAVAILABLE", "E.DOMAIN.NO_SIGN_CHANGE",
              "E.NUMERICAL.NON_FINITE_EVALUATION", "E.NUMERICAL.NO_CONVERGENCE", "E.RESOURCE.TIMEOUT",
              "E.INTERNAL.PANIC"]
    return C.base_manifest(
        OP_ID, VERSION,
        title="Scalar root on a sign-changing bracket (Python 2nd impl)",
        description="一元方程求根（= MATLAB fzero）。bracket 与 x0 恰好给出一种：给 bracket 时要求两端变号，"
                    "只给 x0 时按 MATLAB 的方式向外搜索并发 W.DOMAIN.BRACKET_SEARCHED（找到的根不一定是想要的那个）。"
                    "算法是 Brent（zeroin）。变号点也可能是极点，由后置条件 not_a_pole 指出（FZ-4）。",
        category="analysis", tags=["nonlinear", "root", "fzero", "brent", "bisection"],
        applicability={"preconditions": ["f 是合法的 3.15 表达式", "bracket 与 x0 恰好给出一种",
                                         "区间两端 f 变号（给定或搜到）"],
                       "not_for": ["方程组（用 nonlinear.system.fsolve）", "极小值（用 optim.scalar.fminbnd）",
                                   "重根或不变号的根（Brent 需要变号）"],
                       "siso_only": True},
        provenance={"algorithm": "Brent 的 zeroin：在变号区间上交替用反二次插值、割线与二分，"
                                 "区间半宽 ≤ 2ε|x| + xtol/2 时停止（FZ-2）。只给 x0 时先按 "
                                 "dx = |x0|/50（x0 = 0 取 1/50）交替试 x0 ∓ dx、每轮 dx 乘 √2 向外搜索变号区间（FZ-1）。",
                    "references": [
                        {"type": "textbook", "cite": "R. P. Brent, Algorithms for Minimization without Derivatives, Prentice-Hall 1973, ch. 4"},
                        {"type": "textbook", "cite": "G. E. Forsythe, M. A. Malcolm, C. B. Moler, Computer Methods for Mathematical Computations, Prentice-Hall 1977, ch. 7 (zeroin)"}]},
        backend={"library": "python (no scipy.optimize)", "routine": "op_fzero.Fzero.execute",
                 "version": C.IMPL_VERSION, "binding": "native", "license": "MIT OR Apache-2.0"},
        determinism="platform_bitwise", tolerance_class="T2",
        sparse_support={},
        encodings={"input": ["json"], "output": ["json"]},
        limits={"max_iterations": MAX_ITER, "max_search_rounds": MAX_SEARCH},
        accuracy_grade={"target": "A", "current": "B"},
        conformance={"target": "L2", "current": "L1"},
        errors=errors, warnings=["W.DOMAIN.BRACKET_SEARCHED"],
        receipt={"method_id": METHOD_ID,
                 "assumptions": [
                     {"id": "expression", "statement": "f 是合法的 3.15 表达式", "enforced_by": "error:E.VALIDATION.EXPRESSION"},
                     {"id": "sign_change", "statement": "区间两端变号（给定或搜到）", "enforced_by": "error:E.DOMAIN.NO_SIGN_CHANGE"},
                     {"id": "continuous", "statement": "f 在区间上连续（否则变号点可能是极点）", "enforced_by": "check:not_a_pole"},
                     {"id": "intended_root", "statement": "求的是区间里的根；只给 x0 时搜到的区间不一定含想要的根",
                      "enforced_by": "warning:W.DOMAIN.BRACKET_SEARCHED"}],
                 "exactness": {"class": "approximate", "bound_kind": "a_posteriori_heuristic"},
                 "postconditions": ["sign_change", "not_a_pole", "all_finite"],
                 "coverage": {"sign_change": "full", "not_a_pole": "full"},
                 "guards": {"sign_change": ["/x", "/fx"], "not_a_pole": ["/x", "/fx"]}},
    )


def _expr_fail(src, path, e):
    return Fail("E.VALIDATION.EXPRESSION", X.caret_message(src, e.position, f"表达式错误（{e.kind}）：{e.message}"), path,
                {"path": path, "expression": src, "position": e.position, "kind": e.kind},
                [C.ask_user("按 3.15 改写表达式：乘方写 ^，乘号写 *，只用函数表里的函数")],
                agent_hint="按 3.15 改写表达式")


class Fzero(C.Operator):
    OP_ID = OP_ID
    VERSION = VERSION
    MANIFEST = _manifest()

    def prepare(self, args):
        src = args["expression"]
        var = args.get("variable", "x")
        params = args.get("params", {}) or {}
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
            raise _expr_fail(src, "/expression", e)
        has_b, has_x0 = "bracket" in args, "x0" in args
        if has_b == has_x0:
            given = [f for f, p in (("bracket", has_b), ("x0", has_x0)) if p]
            raise Fail("E.VALIDATION.OPTION_CONFLICT",
                       "bracket 与 x0 恰好给出一种（FZ-1）", "/bracket" if has_b else "/expression",
                       {"conflicting_fields": ["/bracket", "/x0"], "mode": "search", "mode_given": given},
                       ([C.patch_remedy("drop_x0", "删掉 x0，用给定的变号区间",
                                        [{"op": "remove", "path": "/x0"}])] if has_b and has_x0 else []) +
                       [C.ask_user("给出变号区间 bracket = [a, b]，或给一个初值 x0 让算子向外搜索")],
                       agent_hint="有区间就给区间：只给 x0 时搜到的根不一定是想要的那个")
        bracket = None
        if has_b:
            a, b = float(args["bracket"][0]), float(args["bracket"][1])
            if not (a < b):
                raise Fail("E.VALIDATION.RANGE", f"bracket 要求 a < b，给的是 [{a}, {b}]", "/bracket",
                           {"bracket": [a, b]}, [C.ask_user("按升序给出区间端点")])
            bracket = (a, b)
        x0 = float(args["x0"]) if has_x0 else None
        xtol = float(args.get("xtol", 0.0))
        if xtol < 0:
            raise Fail("E.VALIDATION.RANGE", "xtol 不能为负", "/xtol", {"xtol": xtol},
                       [C.patch_remedy("xtol0", "改用缺省 xtol = 0",
                                       [{"op": "replace", "path": "/xtol", "value": 0}])])
        base = [0.0] + [float(params[k]) for k in params]
        return dict(prog=prog, base=base, bracket=bracket, x0=x0, xtol=xtol, src=src)

    def estimate(self, P):
        return {"max_iterations": MAX_ITER, "evaluations_estimate": 30}

    def execute(self, P):
        prog, base, xtol = P["prog"], P["base"], P["xtol"]
        count = {"n": 0}

        def f(x):
            vals = list(base)
            vals[0] = x
            count["n"] += 1
            try:
                y = X.evaluate(prog, vals)
            except ZeroDivisionError:
                y = math.inf
            if not isinstance(y, float):
                y = float(y)
            return y

        warnings = []
        if P["bracket"] is not None:
            a, b = P["bracket"]
            fa, fb = f(a), f(b)
            source = "given"
            if not (math.isfinite(fa) and math.isfinite(fb)):
                raise Fail("E.NUMERICAL.NON_FINITE_EVALUATION",
                           f"f 在区间端点上不是有限值：f({a}) = {C.enc_float(fa)}，f({b}) = {C.enc_float(fb)}",
                           "/bracket", {"f_a": C.enc_float(fa), "f_b": C.enc_float(fb)},
                           [C.ask_user("换一个 f 有定义的区间")])
            if fa * fb > 0:
                raise Fail("E.DOMAIN.NO_SIGN_CHANGE",
                           f"f({a}) = {fa:.6g} 与 f({b}) = {fb:.6g} 同号，区间内不保证有根（FZ-1）", "/bracket",
                           {"f_a": C.enc_float(fa), "f_b": C.enc_float(fb), "bracket": [a, b]},
                           [C.ask_user("换一个两端变号的区间，或给 x0 让算子向外搜索")],
                           agent_hint="Brent 需要变号区间；同号时先画一下 f 或换区间")
        else:
            x0 = P["x0"]
            dx = abs(x0) / 50.0 if x0 != 0 else 1.0 / 50.0
            a = b = x0
            fa = fb = f(x0)
            found = False
            if fa == 0.0:
                a, b, found = x0, x0, True
            for _ in range(MAX_SEARCH):
                if found:
                    break
                for cand in (x0 - dx, x0 + dx):        # FZ-1: alternate sides, widening by sqrt(2)
                    fc = f(cand)
                    if math.isfinite(fc) and math.isfinite(fa) and fa * fc <= 0:
                        a, b = (cand, x0) if cand < x0 else (x0, cand)
                        fa2, fb2 = (fc, f(x0)) if cand < x0 else (f(x0), fc)
                        fa, fb = fa2, fb2
                        found = True
                        break
                dx *= math.sqrt(2.0)
                if not math.isfinite(dx):
                    break
            if not found:
                raise Fail("E.DOMAIN.NO_SIGN_CHANGE",
                           f"从 x0 = {x0} 向外搜索未找到变号区间（FZ-1）", "/x0",
                           {"x0": x0, "rounds": MAX_SEARCH},
                           [C.ask_user("给出一个已知变号的区间 bracket = [a, b]")],
                           agent_hint="f 可能在该方向上没有符号改变；先确定根的大致位置")
            source = "searched_from_x0"
            warnings.append({"code": "W.DOMAIN.BRACKET_SEARCHED",
                             "message": f"从 x0 = {x0} 向外搜到变号区间 [{a:.6g}, {b:.6g}]；"
                                        "这个区间里的根不一定是你想要的那个（FZ-1）",
                             "path": "/x0", "details": {"bracket": [a, b], "x0": x0}})
        initial = [a, b]
        f_initial = (fa, fb)
        if fa == 0.0:
            root, froot, iters = a, fa, 0
            final = [a, a]
        elif fb == 0.0:
            root, froot, iters = b, fb, 0
            final = [b, b]
        else:
            root, froot, iters, final = _zeroin(f, a, b, fa, fb, xtol)
        sign_change = (f_initial[0] * f_initial[1] <= 0)
        fl, fr = f(final[0]), f(final[1])
        if final[0] != final[1]:
            sign_change = sign_change and (fl * fr <= 0)
        # FZ-4: at a pole |f| grows instead of vanishing, so compare with the initial ends.
        not_a_pole = abs(froot) <= max(abs(f_initial[0]), abs(f_initial[1]))
        result = {"x": C.enc_float(root), "fx": C.enc_float(froot),
                  "bracket": {"initial": initial, "source": source, "final": final},
                  "iterations": int(iters), "evaluations": int(count["n"])}
        trust = {
            "convergence": {"applicable": True, "converged": True, "iterations": int(iters),
                            "criterion": "半宽 ≤ 2ε|x| + xtol/2（FZ-2）",
                            "final_value": abs(final[1] - final[0]) / 2},
            "residual": {"f_at_root": C.enc_float(froot)},
            "condition": {"applicable": False},
            "error_estimate": {"half_width": abs(final[1] - final[0]) / 2,
                               "basis": "最终区间夹住根，半宽就是误差界（FZ-3）"},
            "checks": {"sign_change": bool(sign_change), "not_a_pole": bool(not_a_pole),
                       "all_finite": bool(math.isfinite(root) and math.isfinite(froot))},
            "accuracy_grade": "B", "credentials": None,
        }
        return result, trust, warnings


def _zeroin(f, a, b, fa, fb, xtol):
    """Brent's method (Forsythe-Malcolm-Moler zeroin). Returns (root, f(root), iterations, final)."""
    c, fc = a, fa
    d = e = b - a
    for it in range(1, MAX_ITER + 1):
        if fb * fc > 0:
            c, fc = a, fa
            d = e = b - a
        if abs(fc) < abs(fb):
            a, b, c = b, c, b
            fa, fb, fc = fb, fc, fb
        tol = 2.0 * EPS * abs(b) + xtol / 2.0
        m = 0.5 * (c - b)
        if abs(m) <= tol or fb == 0.0:
            lo, hi = (b, c) if b <= c else (c, b)
            return b, fb, it - 1, [lo, hi]
        if abs(e) < tol or abs(fa) <= abs(fb):
            d = e = m                                   # bisection
        else:
            s = fb / fa
            if a == c:
                p, q = 2.0 * m * s, 1.0 - s             # secant
            else:
                q, r = fa / fc, fb / fc                 # inverse quadratic interpolation
                p = s * (2.0 * m * q * (q - r) - (b - a) * (r - 1.0))
                q = (q - 1.0) * (r - 1.0) * (s - 1.0)
            if p > 0:
                q = -q
            p = abs(p)
            if 2.0 * p < min(3.0 * m * q - abs(tol * q), abs(e * q)):
                e, d = d, p / q
            else:
                d = e = m
        a, fa = b, fb
        b = b + (d if abs(d) > tol else (tol if m > 0 else -tol))
        fb = f(b)
    lo, hi = (b, c) if b <= c else (c, b)
    raise Fail("E.NUMERICAL.NO_CONVERGENCE", f"Brent 迭代 {MAX_ITER} 次仍未收敛", "/bracket",
               {"iterations": MAX_ITER, "bracket": [lo, hi]},
               [C.ask_user("放宽 xtol，或缩小区间")])
