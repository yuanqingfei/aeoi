"""Small negative fixtures from the profile preconditions (no numeric oracle)."""


def matrix(m, n, *values):
    return dict(dtype="f64", shape=[m, n], data=list(values))


def tf(num, den, ts=0):
    return dict(kind="tf", num=num, den=den, ts=ts)


def fixtures():
    proper = tf([1], [1, 1])
    improper = tf([1, 1], [1])
    discrete = tf([1], [1, 0], 1)
    mimo = dict(kind="ss", A=matrix(1, 1, -1), B=matrix(1, 2, 1, 1),
                C=matrix(1, 1, 1), D=matrix(1, 2, 0, 0), ts=0)
    for op in ("control.analysis.ctrb_obsv", "control.analysis.margin", "control.lti.impulse",
               "control.lti.poles_zeros", "control.lti.stepinfo", "control.lti.c2d", "control.lti.d2c",
               "control.lti.series", "control.lti.parallel", "control.lti.feedback",
               "control.design.pid", "control.design.pidtune"):
        req = dict(system=improper)
        if op.endswith(("impulse", "stepinfo")):
            req["time"] = dict(mode="uniform", t_final=2, dt=0.1, unit="s")
        if op.endswith("c2d"):
            req["ts"] = 0.1
        if op.endswith("d2c"):
            req["system"] = dict(improper, ts=1)
        if op.endswith(("series", "parallel", "feedback")):
            req = dict(sys1=improper, sys2=proper, output_kind="ss")
        if op.endswith(".pid"):
            req = dict(Kp=1, Kd=1, Tf=0, output_kind="ss")
        if op.endswith("pidtune"):
            req = dict(plant=improper, type="PI", wc_rad_s=1)
        yield op, "IMPROPER_SYSTEM", req
    for op in ("control.design.lqr", "control.design.dlqr"):
        yield op, "WEIGHT_NOT_PSD", dict(A=matrix(1, 1, 0), B=matrix(1, 1, 1),
                                        Q=matrix(1, 1, -1), R=matrix(1, 1, 1))
    yield "control.lti.feedback", "SAMPLE_TIME_MISMATCH", dict(sys1=proper, sys2=discrete)
    loop = "control.analysis.loopsens"
    yield loop, "SAMPLE_TIME_MISMATCH", dict(plant=proper, controller=discrete)
    yield loop, "ALGEBRAIC_LOOP", dict(plant=tf([1], [1]), controller=tf([-1], [1]))
    yield loop, "MIMO_NOT_SUPPORTED", dict(plant=mimo, controller=proper)
    yield "control.lti.c2d", "MIMO_NOT_SUPPORTED", dict(system=mimo, ts=1, output_kind="zpk")
    yield "control.lti.c2d", "ABOVE_NYQUIST", dict(system=proper, ts=1, method="tustin", prewarp_frequency=4)
    yield "control.lti.bode", "ABOVE_NYQUIST", dict(system=discrete, frequency=dict(mode="explicit", values=[1, 4], unit="rad/s"))


# Explicit exceptions for the release gate, never counted as successful tests.
EXCEPTIONS = {
    ("control.analysis.loopsens", "IMPROPER_SYSTEM"): "非真有理操作数走多项式路径，无强制状态空间输出选项",
    ("control.lti.balreal", "LYAP_SINGULAR"): "稳定子空间的数值分离度保护，尚无跨平台可重复触发输入",
    ("signal.rate.decimate", "NO_STEADY_STATE"): "降采样使用内部设计的稳定滤波器，外部无法直接指定奇异分母",
    **{("control.lti." + op, "DEGENERATE_SYSTEM"): "零传递函数在共享 ss2zpk_siso 中合法返回 k=0，尚无其他可重复退化输入"
       for op in ("convert", "c2d", "d2c")},
}


def cases(contracts):
    for op, code, request in fixtures():
        if op in contracts:
            yield dict(operator=op, operator_version=contracts[op]["version"], request=request,
                       case_family="contract_" + code.lower(), expected_error="E.DOMAIN." + code,
                       reference_env={"engine": "profile"})
