"""Source of truth for v0.2 manifests and I/O schemas (examples/<id>/{manifest,input.schema,output.schema}.json).
The Rust crates embed these files at compile time."""
import json, os
SPEC="aeoi/0.4"; C="aeoi://schemas/common/0.4#/$defs/"  # standard JSON Schema 2020-12 $ref (spec 3.9 J-1)
def w(p,o):
    os.makedirs(os.path.dirname(p),exist_ok=True); json.dump(o,open(p,"w"),indent=2,ensure_ascii=False); open(p,"a").write("\n")
CLEAN={"declared":True,"sources":"仅公开文献与开源许可兼容的参考；算子命名沿用 MATLAB 的公开函数名，参考数据只来自开源实现（python-control/scipy/mpmath），没有使用 MATLAB 生成数据"}
BACK=lambda routine:{"library":"aeoi-control (pure Rust) + nalgebra 0.33","routine":routine,"version":"0.2.0","binding":"native","license":"MIT OR Apache-2.0"}
ENC={"input":["json","b64","ref"],"output":["json","b64"]}
ANN={"readOnlyHint":True,"idempotentHint":True,"openWorldHint":False}
SS_SPARSE={p:{"policy":"densify","max_dense_elements":1000000} for p in ["/system/A","/system/B","/system/C","/system/D"]}
COMMON_LTI_ERR=["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.ZERO_DENOMINATOR","E.VALIDATION.NOT_CONJUGATE",
 "E.VALIDATION.SPARSE_STRUCTURE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.RESOURCE.INPUT_TOO_LARGE","E.DOMAIN.IMPROPER_SYSTEM","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"]
bode={"spec":SPEC,"id":"control.lti.bode","version":"0.2.0","title":"Bode frequency response",
 "description":"计算连续或离散 LTI 系统（tf/ss/zpk，SISO 或 MIMO）在给定频率点上的幅值（dB）与相位（deg）。",
 "category":"analysis","tags":["frequency-domain","lti"],
 "applicability":{"preconditions":["system 为 proper（分子阶次 ≤ 分母阶次；zpk 零点数 ≤ 极点数）","频率点为正、严格递增","离散系统要求 ω ≤ π/ts（Nyquist 频率）"],
   "not_for":["非线性系统","时变系统","带时滞的系统（v0.2 不支持）"],"siso_only":False},
 "provenance":{"algorithm":"tf：分子/分母多项式在 s=jω（离散 z=e^{jωts}）处 Horner 复数求值后相除；zpk：乘积形式 k·Π(s−z)/Π(s−p)；ss：每个频点对 (sI−A)X=B 做部分选主元复数 LU 求解，G=CX+D。相位取 atan2，按频率顺序展开（unwrap），首点落在 (c−180°, c+180°]",
   "references":[{"type":"textbook","cite":"N. J. Higham, Accuracy and Stability of Numerical Algorithms, 2nd ed., SIAM 2002, §5.1（Horner 误差界与条件数）","doi":"10.1137/1.9780898718027"},
     {"type":"textbook","cite":"G. F. Franklin, J. D. Powell, A. Emami-Naeini, Feedback Control of Dynamic Systems, ch.6"},
     {"type":"paper","cite":"A. J. Laub, Efficient multivariable frequency response computations, IEEE TAC 26(2), 1981（Hessenberg 加速，v0.2 未采用）","doi":"10.1109/TAC.1981.1102605"}],
   "clean_room":CLEAN},
 "backend":BACK("bode::evaluate (Horner / zpk product / complex LU)"),
 "determinism":"platform_bitwise","tolerance_class":"T3",
 "sparse_support":SS_SPARSE,"encodings":ENC,
 "limits":{"max_frequency_points":100000,"max_states_for_svd_condition":64},
 "input_schema":{"$ref":"./input.schema.json"},"output_schema":{"$ref":"./output.schema.json"},
 "conformance":{"target":"L3","current":"L2"},"accuracy_grade":{"target":"A","current":"B"},
 "credentials":"aeoi://operators/control.lti.bode/0.2.0/credentials",
 "errors":COMMON_LTI_ERR+["E.VALIDATION.GRID","E.VALIDATION.RANGE","E.DOMAIN.ABOVE_NYQUIST","E.NUMERICAL.POLE_ON_GRID"],
 "warnings":["W.NUMERICAL.NEAR_POLE","W.NUMERICAL.ZERO_ON_GRID","W.VALIDATION.LEADING_ZEROS_STRIPPED","W.PERFORMANCE.SPARSE_DENSIFIED"],
 "mcp":{"tool_name":"control_lti_bode","annotations":ANN}}
bode_in={"$schema":"https://json-schema.org/draft/2020-12/schema","$id":"aeoi://schemas/control.lti.bode/0.2.0/input",
 "type":"object","additionalProperties":False,"required":["system","frequency"],
 "properties":{"system":{"$ref":C+"LtiSystem"},
  "frequency":{"oneOf":[
    {"type":"object","additionalProperties":False,"required":["mode","values","unit"],"properties":{
      "mode":{"const":"explicit"},"values":{"type":"array","items":{"type":"number","exclusiveMinimum":0},"minItems":1,"maxItems":100000,"description":"必须严格递增"},
      "unit":{"enum":["rad/s","Hz"]}}},
    {"type":"object","additionalProperties":False,"required":["mode","min","max","n","unit"],"properties":{
      "mode":{"const":"logspace"},"min":{"type":"number","exclusiveMinimum":0},"max":{"type":"number","exclusiveMinimum":0},
      "n":{"type":"integer","minimum":2,"maximum":100000},"unit":{"enum":["rad/s","Hz"]}}}]},
  "phase":{"type":"object","additionalProperties":False,"properties":{
     "unwrap":{"type":"boolean","default":True},
     "branch_center_deg":{"type":"number","default":0,"description":"首个频点相位落在 (c-180, c+180] 内；unwrap=false 时每个点都落在该区间"}}},
  "exec":{"$ref":C+"ExecOptions"}}}
Q={"$ref":C+"Quantity"}
bode_out={"$schema":"https://json-schema.org/draft/2020-12/schema","$id":"aeoi://schemas/control.lti.bode/0.2.0/output",
 "type":"object","required":["w","magnitude","phase"],"properties":{
  "w":dict(Q,description="频率，unit 固定为 rad/s（Hz 输入会被换算）"),
  "magnitude":dict(Q,description="shape [ny,nu,nw]，unit=dB（20·log10|G|）；|G|=0 时为 \"-Inf\""),
  "phase":dict(Q,description="shape [ny,nu,nw]，unit=deg；|G|=0 时为 \"NaN\"")}}
step={"spec":SPEC,"id":"control.lti.step","version":"0.2.0","title":"Step response",
 "description":"计算 LTI 系统在均匀时间网格上的单位阶跃响应（每个输入通道分别施加单位阶跃），并给出阶跃特性指标。",
 "category":"analysis","tags":["time-domain","lti"],
 "applicability":{"preconditions":["system 为 proper","uniform 网格：t_k = k·dt，k = 0..N−1，N = floor(t_final/dt + 1e-9) + 1","离散系统要求 dt = ts（相对误差 1e-9）","step_info 需系统渐近稳定，否则为 null 并给出 warning"],
   "not_for":["非线性系统","任意输入（将来用 control.lti.lsim）","带时滞的系统（v0.2 不支持）"],"siso_only":False},
 "provenance":{"algorithm":"连续系统：对增广矩阵 [[A,B],[0,0]]·dt 求矩阵指数（Padé 13 阶 + scaling & squaring）得 Φ、Γ，再递推 x_{k+1}=Φx_k+Γu、y_k=Cx_k+Du；阶跃输入在 ZOH 下无离散化误差。离散系统直接递推。tf/zpk 先转为可控标准型实现。指标按网格点定义，不插值（与 python-control step_info 相同）",
   "references":[{"type":"paper","cite":"C. Van Loan, Computing integrals involving the matrix exponential, IEEE TAC 23(3), 1978","doi":"10.1109/TAC.1978.1101743"},
     {"type":"paper","cite":"N. J. Higham, The scaling and squaring method for the matrix exponential revisited, SIMAX 26(4), 2005","doi":"10.1137/04061101X"},
     {"type":"textbook","cite":"K. Ogata, Modern Control Engineering, 5th ed., ch.5（阶跃指标定义）"}],
   "clean_room":CLEAN},
 "backend":BACK("step::simulate (expm Padé-13 + recursion)"),
 "determinism":"platform_bitwise","tolerance_class":"T2",
 "sparse_support":SS_SPARSE,"encodings":ENC,
 "limits":{"max_grid_points":10000000,"max_output_values":1000000},
 "input_schema":{"$ref":"./input.schema.json"},"output_schema":{"$ref":"./output.schema.json"},
 "conformance":{"target":"L3","current":"L2"},"accuracy_grade":{"target":"A","current":"B"},
 "credentials":"aeoi://operators/control.lti.step/0.2.0/credentials",
 "errors":COMMON_LTI_ERR+["E.VALIDATION.GRID","E.VALIDATION.RANGE","E.RESOURCE.COMPUTE_LIMIT","E.RESOURCE.OUTPUT_TOO_LARGE"],
 "warnings":["W.DOMAIN.UNSTABLE_SYSTEM","W.DOMAIN.NOT_SETTLED","W.DOMAIN.INFINITE_DC_GAIN","W.DOMAIN.ZERO_DC_GAIN","W.ACCURACY.GRID_TOO_COARSE","W.ACCURACY.AUTO_GRID","W.VALIDATION.LEADING_ZEROS_STRIPPED","W.PERFORMANCE.SPARSE_DENSIFIED"],
 "mcp":{"tool_name":"control_lti_step","annotations":ANN}}
step_in={"$schema":"https://json-schema.org/draft/2020-12/schema","$id":"aeoi://schemas/control.lti.step/0.2.0/input","type":"object","additionalProperties":False,
 "required":["system","time"],"properties":{"system":{"$ref":C+"LtiSystem"},
 "time":{"oneOf":[{"type":"object","additionalProperties":False,"required":["mode","t_final","dt","unit"],"properties":{"mode":{"const":"uniform"},"t_final":{"type":"number","exclusiveMinimum":0},"dt":{"type":"number","exclusiveMinimum":0},"unit":{"const":"s"}}},
   {"type":"object","additionalProperties":False,"required":["mode","unit"],"properties":{"mode":{"const":"auto"},"t_final":{"type":["number","null"],"exclusiveMinimum":0},"unit":{"const":"s"}},"description":"启发式网格（见 manifest），不参与 parity 测试"}]},
 "step_info":{"type":"object","additionalProperties":False,"properties":{"enabled":{"type":"boolean","default":True},
   "rise_time_limits":{"type":"array","items":{"type":"number","minimum":0,"maximum":1},"minItems":2,"maxItems":2,"default":[0.1,0.9]},
   "settling_threshold":{"type":"number","exclusiveMinimum":0,"maximum":0.5,"default":0.02}}},
 "output":{"type":"object","additionalProperties":False,"properties":{"return_samples":{"enum":["all","decimated","none"],"default":"all"},"max_samples":{"type":"integer","minimum":2,"default":10001}}},
 "exec":{"$ref":C+"ExecOptions"}}}
step_out={"$schema":"https://json-schema.org/draft/2020-12/schema","$id":"aeoi://schemas/control.lti.step/0.2.0/output","type":"object","required":["t","y","info"],
 "properties":{"t":{"oneOf":[{"type":"null"},Q]},"y":{"oneOf":[{"type":"null"},dict(Q,description="shape [ny,nu,nt]")]},
 "n_grid_points":{"type":"integer"},
 "info":{"type":["object","array","null"],"description":"SISO 为单个对象；MIMO 为 [ny][nu] 嵌套数组，元素可为 null（该通道不稳定或 DC 增益无穷）"}}}
LQR_V="0.3.0"  # 0.2.0 → 0.3.0 (G-2: accuracy improvement; false HAMILTONIAN_IMAG_AXIS_EIG fixed)
lqr={"spec":SPEC,"id":"control.design.lqr","version":LQR_V,"title":"Continuous-time LQR",
 "description":"求解连续时间代数 Riccati 方程 (CARE)，返回最优状态反馈增益 K（u=−Kx）、Riccati 解 S 与闭环极点，使 J=∫(xᵀQx+uᵀRu+2xᵀNu)dt 最小。",
 "category":"design","tags":["optimal-control","riccati","lti"],
 "applicability":{"preconditions":["R 对称正定","Q 对称；[[Q,N],[Nᵀ,R]] 对称半正定","(A,B) 可镇定","Hamiltonian 矩阵在虚轴上无特征值（等价于 (Q−NR⁻¹Nᵀ, A−BR⁻¹Nᵀ) 在虚轴上无不可观模态）"],
   "not_for":["离散系统（将来用 control.design.dlqr）","有约束的 MPC"],"siso_only":False},
 "provenance":{"algorithm":"消去交叉项后构造 Hamiltonian 矩阵 H=[[Ā,−BR⁻¹Bᵀ],[−Q̄,−Āᵀ]]。虚轴检验在辛对角平衡后的 H̃=D⁻¹HD 上做（D=diag(d,d⁻¹)，d_i 为 2 的幂，坐标下降最小化逐元 ℓ₁ 范数，等价于状态尺度变换）：min|Re λ(H̃)| ≤ 10³·u·‖H̃‖₁ 只作为怀疑，用 PBH 检验 (Q̄,Ā) 在近虚轴特征值处是否不可观来确认，否则照常求解并在事后检验闭环稳定裕度；在 H 上用带行列式缩放的 Newton 迭代计算 sign(H)，由 (sign(H)+I) 的零空间最小二乘解出 S；随后在原坐标做 K 形式 Newton–Kleinman 修正（缺陷校正形式）：K=R⁻¹(BᵀX+Nᵀ)（Cholesky + 补偿残差迭代精化），残差 E=(A−BK)ᵀX+X(A−BK)+Q−NK−KᵀNᵀ+KᵀRK 用补偿点积（Dot2）计算，ΔX 解 (A−BK)ᵀΔX+ΔX(A−BK)+E=0（复 Schur Bartels–Stewart），X←X+ΔX；‖ΔX‖_F ≤ 2ε‖X‖_F 或在 1e-8‖X‖_F 以下不再减小即停，至多 20 步，结果须保持 A−BK Hurwitz；最终 K 由 S 加一步未施加的 Newton 修正量（S 的低位部分）精化求得",
   "references":[{"type":"paper","cite":"J. D. Roberts, Linear model reduction and solution of the algebraic Riccati equation by use of the sign function, Int. J. Control 32(4), 1980","doi":"10.1080/00207178008922881"},
     {"type":"paper","cite":"R. Byers, Solving the algebraic Riccati equation with the matrix sign function, Linear Algebra Appl. 85, 1987","doi":"10.1016/0024-3795(87)90222-9"},
     {"type":"paper","cite":"C. S. Kenney, A. J. Laub, The matrix sign function, IEEE TAC 40(8), 1995","doi":"10.1109/9.402226"},
     {"type":"paper","cite":"D. L. Kleinman, On an iterative technique for Riccati equation computations, IEEE TAC 13(1), 1968","doi":"10.1109/TAC.1968.1098829"},
     {"type":"paper","cite":"P. Benner, Symplectic balancing of Hamiltonian matrices, SIAM J. Sci. Comput. 22(5), 2001","doi":"10.1137/S1064827500367993"},
     {"type":"paper","cite":"R. H. Bartels, G. W. Stewart, Solution of the matrix equation AX + XB = C, Comm. ACM 15(9), 1972","doi":"10.1145/361573.361582"},
     {"type":"textbook","cite":"B. D. O. Anderson, J. B. Moore, Optimal Control: Linear Quadratic Methods, 1990"}],
   "clean_room":CLEAN},
 "backend":BACK("lqr::solve_care (matrix sign function + K-form Newton–Kleinman defect correction; balanced imaginary-axis test)"),
 "determinism":"platform_bitwise","tolerance_class":"T2",
 "sparse_support":{p:{"policy":"densify","max_dense_elements":1000000} for p in ["/A","/B","/Q","/R","/N"]},"encodings":ENC,
 "limits":{"max_states":200,"max_states_for_refinement":200,"max_sign_iterations":100,"max_newton_iterations":20},
 "input_schema":{"$ref":"./input.schema.json"},"output_schema":{"$ref":"./output.schema.json"},
 "conformance":{"target":"L3","current":"L2"},"accuracy_grade":{"target":"A","current":"B"},
 "credentials":f"aeoi://operators/control.design.lqr/{LQR_V}/credentials",
 "errors":["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.NOT_SYMMETRIC","E.VALIDATION.SPARSE_STRUCTURE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN",
   "E.DOMAIN.R_NOT_POSITIVE_DEFINITE","E.DOMAIN.WEIGHT_NOT_PSD","E.DOMAIN.NOT_STABILIZABLE","E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG","E.NUMERICAL.NO_CONVERGENCE","E.NUMERICAL.SINGULAR","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 "warnings":["W.NUMERICAL.LARGE_RESIDUAL","W.NUMERICAL.NEAR_UNCONTROLLABLE","W.NUMERICAL.ILL_CONDITIONED","W.VALIDATION.SYMMETRIZED","W.PERFORMANCE.SPARSE_DENSIFIED"],
 "mcp":{"tool_name":"control_design_lqr","annotations":ANN}}
lqr_in={"$schema":"https://json-schema.org/draft/2020-12/schema","$id":f"aeoi://schemas/control.design.lqr/{LQR_V}/input","type":"object","additionalProperties":False,
 "required":["A","B","Q","R"],"properties":{k:{"$ref":C+"Matrix"} for k in ["A","B","Q","R","N"]}|{
  "symmetry_tolerance":{"type":"number","exclusiveMinimum":0,"default":1e-10,"description":"相对容差 ‖X−Xᵀ‖_F ≤ tol·‖X‖_F；超出即 E.VALIDATION.NOT_SYMMETRIC，范围内（但非精确对称）对称化并给 W.VALIDATION.SYMMETRIZED"},
  "exec":{"$ref":C+"ExecOptions"}},
 "x-aeoi-shape-constraints":["A: [n,n]","B: [n,m]","Q: [n,n]","R: [m,m]","N: [n,m]，缺省为 0"]}
M={"$ref":C+"Matrix"}
lqr_out={"$schema":"https://json-schema.org/draft/2020-12/schema","$id":f"aeoi://schemas/control.design.lqr/{LQR_V}/output","type":"object","required":["K","S","closed_loop_poles"],
 "properties":{"K":dict(M,description="[m,n]，u=−Kx"),"S":dict(M,description="[n,n] 对称半正定"),
 "closed_loop_poles":dict(M,description="c128 向量 [n]，按实部升序、虚部降序排列")}}

# =====================================================================================  batch 2 (v0.3)
V3="0.3.0"
BACK3=lambda routine:{"library":"aeoi-control (pure Rust) + nalgebra 0.33","routine":routine,"version":V3,"binding":"native","license":"MIT OR Apache-2.0"}
MAT_ERR=["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.SPARSE_STRUCTURE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN"]
TAIL_ERR=["E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"]
LW=["W.VALIDATION.LEADING_ZEROS_STRIPPED","W.PERFORMANCE.SPARSE_DENSIFIED"]
CVEC=lambda d:dict(M,description=d)
LTI={"$ref":C+"LtiSystem"}
EXEC={"$ref":C+"ExecOptions"}
CPLX_LIST={"type":"array","items":{"$ref":C+"Complex"}}
def man(id_,title,desc,cat,tags,pre,notfor,algo,refs,routine,tol,limits,errors,warnings,sparse=SS_SPARSE,siso_only=False,det="platform_bitwise",ver=V3,backend=None):
    return {"spec":SPEC,"id":id_,"version":ver,"title":title,"description":desc,"category":cat,"tags":tags,
     "applicability":{"preconditions":pre,"not_for":notfor,"siso_only":siso_only},
     "provenance":{"algorithm":algo,"references":refs,"clean_room":CLEAN},
     "backend":dict(backend or BACK3(routine),version=ver),"determinism":det,"tolerance_class":tol,"sparse_support":sparse,"encodings":ENC,"limits":limits,
     "input_schema":{"$ref":"./input.schema.json"},"output_schema":{"$ref":"./output.schema.json"},
     "conformance":{"target":"L3","current":"L2"},"accuracy_grade":{"target":"A","current":"B"},
     "credentials":f"aeoi://operators/{id_}/{ver}/credentials","errors":errors+([] if "E.VALIDATION.METHOD_UNAVAILABLE" in errors else ["E.VALIDATION.METHOD_UNAVAILABLE"]),"warnings":warnings,
     "mcp":{"tool_name":id_.replace(".","_"),"annotations":ANN}}
def ins(id_,props,req,extra=None,ver=V3):
    o={"$schema":"https://json-schema.org/draft/2020-12/schema","$id":f"aeoi://schemas/{id_}/{ver}/input","type":"object","additionalProperties":False,"required":req,"properties":dict(props,exec=EXEC)}
    if extra: o.update(extra)
    return o
def outs(id_,props,req,ver=V3):
    return {"$schema":"https://json-schema.org/draft/2020-12/schema","$id":f"aeoi://schemas/{id_}/{ver}/output","type":"object","required":req,"properties":props}
R_HIGHAM={"type":"paper","cite":"N. J. Higham, The scaling and squaring method for the matrix exponential revisited, SIMAX 26(4), 2005","doi":"10.1137/04061101X"}
R_EVD={"type":"paper","cite":"A. Emami-Naeini, P. Van Dooren, Computation of zeros of linear multivariable systems, Automatica 18(4), 1982","doi":"10.1016/0005-1098(82)90070-X"}
R_BS={"type":"paper","cite":"R. H. Bartels, G. W. Stewart, Solution of the matrix equation AX + XB = C, Comm. ACM 15(9), 1972","doi":"10.1145/361573.361582"}
R_KAI={"type":"textbook","cite":"T. Kailath, Linear Systems, Prentice-Hall 1980（实现、可控/可观、PBH 判据）"}
R_GVL={"type":"textbook","cite":"G. H. Golub, C. F. Van Loan, Matrix Computations, 4th ed., 2013（SVD 数值秩、Schur 分解）"}
R_BAL={"type":"paper","cite":"B. N. Parlett, C. Reinsch, Balancing a matrix for calculation of eigenvalues and eigenvectors, Numer. Math. 13, 1969","doi":"10.1007/BF02165404"}
R_FPE={"type":"textbook","cite":"G. F. Franklin, J. D. Powell, M. Workman, Digital Control of Dynamic Systems, 3rd ed., 1998（ZOH/FOH/Tustin 与预畸变）"}
REAL_NOTE="tf→ss：可控标准型（controller canonical form，A 首行 = −den[1:]/den[0]，B = e₁，与 scipy.signal.tf2ss 及 MATLAB tf2ss 形式相同）；MIMO tf→ss：逐元素可控标准型块对角拼接（非最小实现）"

# ---- control.lti.convert
convert=man("control.lti.convert","LTI representation conversion","在 tf / ss / zpk 三种表示之间转换 LTI 系统，并给出实现约定与转换残差（转换前后频率响应的最大相对差）。","transform",["lti","realization"],
 ["system 为 proper","zpk 只表示 SISO 系统（v0.3）：MIMO → zpk 返回 E.DOMAIN.MIMO_NOT_SUPPORTED"],["最小实现（minreal，v0.3 不做零极点对消）","带时滞的系统"],
 REAL_NOTE+"；ss→tf：den = det(sI−A)（由特征值展开），num_ij = det(sI−A+b_j c_i) + (d_ij−1)·den（与 scipy.signal.ss2tf 相同，非最小，不对消）；tf→zpk：伴随矩阵（Parlett–Reinsch 平衡）特征值求根 + ≤4 步 Newton 修正，k = num[0]/den[0]；ss→zpk：p = eig(A)，z = 不变零点（见 control.lti.poles_zeros），k = 首个非零 Markov 参数 C·A^{r−1}·B（r = #p−#z）；zpk→tf：乘积展开",
 [R_KAI,R_EVD,R_BAL,{"type":"software","cite":"scipy.signal tf2ss / ss2tf 文档（仅作约定对照，未参考实现代码）"}],"sysalg::convert",
 "T2",{"max_states":200},COMMON_LTI_ERR+["E.DOMAIN.MIMO_NOT_SUPPORTED","E.DOMAIN.DEGENERATE_SYSTEM"],
 ["W.DOMAIN.NONMINIMAL_REALIZATION","W.NUMERICAL.CONVERSION_DISCREPANCY"]+LW)
convert_in=ins("control.lti.convert",{"system":LTI,"to":{"enum":["tf","ss","zpk"]},
 "normalize":{"type":"boolean","default":True,"description":"tf 输出时把每个分母归一为首一（monic）"}},["system","to"])
convert_out=outs("control.lti.convert",{"system":dict(LTI,description="转换后的系统；ts 与输入相同"),
 "realization":{"enum":["identity","controllable_canonical","block_diagonal_controllable_canonical","ss2tf_characteristic_polynomial","expanded_product","polynomial_roots","invariant_zeros_eigenvalues_markov_gain"],"description":"所用转换/实现约定"},
 "minimal":{"type":["boolean","null"],"description":"v0.3 不判定最小性时为 null"}},["system","realization"])

# ---- control.lti.poles_zeros
pz=man("control.lti.poles_zeros","Poles, zeros and DC gain","返回 LTI 系统的极点、（不变/传输）零点、DC 增益（连续 s=0，离散 z=1）以及每个极点的自然频率与阻尼比。","analysis",["lti","poles","zeros"],
 ["system 为 proper"],["非线性系统","带时滞的系统"],
 "极点：ss 为 eig(A)；SISO tf 为 roots(den)；MIMO tf 为各元素分母根的并集（即块对角实现的特征值，非最小）；zpk 为 p。零点：SISO tf 为 roots(num)；ss（任意 p×m）为 Rosenbrock 系统矩阵 [[A−λI,B],[C,D]] 的有限不变零点：两遍基于 SVD 数值秩的压缩（Emami-Naeini & Van Dooren 1982 思路：先压缩 D 的行、再压缩 C 的残余行，原系统与对偶系统各一遍）把 D 化为方阵可逆，再取 eig(A_r − B_r D_r⁻¹ C_r)；实现最小时不变零点 = 传输零点。DC 增益：A（或 I−A）非奇异时 D − C A⁻¹ B（离散 D + C(I−A)⁻¹B）；奇异时逐元素按 zpk 形式在 0（或 1）处对消重合零极点后求极限，未对消则为 ±Inf。阻尼：连续 ω_n = |p|、ζ = −Re p/|p|；离散先映射 s = ln(z)/ts",
 [R_EVD,R_KAI,R_BAL,R_GVL],"poles_zeros::analyze","T2",{"max_states":200},COMMON_LTI_ERR+["E.DOMAIN.DEGENERATE_SYSTEM"],
 ["W.DOMAIN.NONMINIMAL_REALIZATION","W.DOMAIN.INFINITE_DC_GAIN","W.DOMAIN.UNDEFINED_DC_GAIN","W.NUMERICAL.ILL_CONDITIONED"]+LW)
pz_in=ins("control.lti.poles_zeros",{"system":LTI,"dcgain":{"type":"boolean","default":True}},["system"])
pz_out=outs("control.lti.poles_zeros",{"poles":CVEC("c128 向量 [n]，按实部升序、虚部降序"),"zeros":CVEC("c128 向量，排序同上"),
 "zero_definition":{"enum":["polynomial_roots","invariant_zeros"]},
 "dcgain":{"oneOf":[{"type":"null"},dict(Q,description="unit=1，shape [ny,nu]；可含 \"Inf\"/\"-Inf\"/\"NaN\"")]},
 "natural_frequency":dict(Q,description="unit=rad/s，[n]，与 poles 同序"),"damping_ratio":CVEC("f64 [n]，与 poles 同序；p=0 时为 \"NaN\""),
 "stable":{"type":"boolean","description":"连续：所有 Re p < 0；离散：所有 |p| < 1"}},["poles","zeros","zero_definition","dcgain","natural_frequency","damping_ratio","stable"])

# ---- control.analysis.ctrb_obsv
co=man("control.analysis.ctrb_obsv","Controllability / observability","判断 LTI 系统是否可控、是否可观（“(A, B) 是否可控”“可控性矩阵的秩是多少”“系统是否可观”这类问题用本工具；只给出 A、B 时也用本工具，C、D 按 system 的说明补零即可）。计算可控性矩阵 [B AB … A^{n−1}B] 与可观性矩阵 [C; CA; …; CA^{n−1}]、基于 SVD 的数值秩，以及（可选）由 Lyapunov 方程得到的可控/可观 Gramian。高阶系统的 Krylov 矩阵严重病态：Krylov 秩与 PBH 检验不一致时 receipt.claim 为 unverified，receipt 列出不可依赖的字段（rank、full_rank、minimal），不要把它们当结论。设计控制器不需要先调用本工具。","analysis",["lti","controllability","observability","gramian"],
 ["system 为 proper；tf/zpk 先按可控标准型实现（结果依赖实现，给出 warning）","Gramian 需系统渐近稳定（连续 Re λ < 0；离散 |λ| < 1）"],["大规模系统（n > 100）的秩判定：Krylov 矩阵病态，应改用 PBH/阶梯形","控制器设计、带宽/裕度检查（用 control_analysis_loopsens，或 control_lti_series / control_lti_feedback 的具名角色）"],
 "Krylov 块逐列构造；数值秩 = #{σ_i > rtol·σ_max}，rtol 缺省为 max(行,列)·ε（与 numpy.linalg.matrix_rank 相同）；同时对 A 的每个特征值做 PBH 检验 σ_min([A−λI, B])/‖[A,B]‖_F 作为更稳健的旁证，二者不一致时给出 W.NUMERICAL.RANK_AMBIGUOUS。Gramian：连续 A W_c + W_c Aᵀ + BBᵀ = 0、Aᵀ W_o + W_o A + CᵀC = 0；离散 A W_c Aᵀ − W_c + BBᵀ = 0、Aᵀ W_o A − W_o + CᵀC = 0；用复 Schur 形式的 Bartels–Stewart 法求解（同 control.math.lyap）",
 [R_KAI,R_GVL,R_BS],"ctrb_obsv::analyze","T2",{"max_states":100},COMMON_LTI_ERR+["E.NUMERICAL.OVERFLOW"],
 ["W.DOMAIN.REALIZATION_DEPENDENT","W.NUMERICAL.RANK_AMBIGUOUS","W.DOMAIN.GRAMIAN_UNDEFINED","W.NUMERICAL.ILL_CONDITIONED"]+LW)
RANKB={"type":"object","required":["matrix","rank","singular_values","full_rank"],"properties":{"matrix":M,"rank":{"type":"integer"},"singular_values":M,"full_rank":{"type":"boolean"}}}
co_in=ins("control.analysis.ctrb_obsv",{"system":LTI,"gramians":{"type":"boolean","default":False},
 "rank_rtol":{"type":"number","exclusiveMinimum":0,"description":"相对秩容差 σ_i > rank_rtol·σ_max；缺省 max(行,列)·ε"}},["system"])
co_out=outs("control.analysis.ctrb_obsv",{"ctrb":dict(RANKB,description="[n, n·m]"),"obsv":dict(RANKB,description="[n·p, n]"),
 "gramians":{"oneOf":[{"type":"null"},{"type":"object","required":["controllability","observability"],"properties":{"controllability":M,"observability":M}}]},
 "minimal":{"type":"boolean","description":"ctrb 与 obsv 同时满秩"}},["ctrb","obsv","gramians","minimal"])

# ---- control.analysis.margin
mg=man("control.analysis.margin","Gain / phase / stability margins","计算 SISO 开环系统（负单位反馈）的增益裕度、相位裕度、稳定裕度（到 −1 点的最小距离）及对应交越频率；交越点由多项式求根精确求得，并用密集对数网格的符号变化做漏检复查。","analysis",["frequency-domain","robustness","lti"],
 ["SISO","system 为 proper","离散系统：频率范围 (0, π/ts)"],["MIMO（v0.3 不支持，用 disk margin 类算子）","带时滞的系统"],
 "先转为 tf G=n/d（ss 用 ss2tf）。连续：令 s=jω，n(jω)=n_r(ω)+j n_i(ω)、d 同理，均为实系数多项式；相位交越 Im G=0 ⇔ n_i d_r − n_r d_i = 0；增益交越 |G|=1 ⇔ n_r²+n_i² − d_r²−d_i² = 0；稳定裕度极值 ⇔ d/dω(|n+d|²/|d|²) = 0 且二阶导 > 0。各多项式用平衡伴随矩阵求根并 Newton 修正，取 |Im r| ≤ 1e-6·max(1,|r|) 的实根，再在原 G 上用 Newton 迭代精化。离散：双线性代换 z=(1+w)/(1−w) 把单位圆映为虚轴，在 w=jν 上重复上述步骤，ω = (2/ts)·atan ν。复查：在覆盖全部零极点频率的 4000 点对数网格上检测 |G|−1 与 Im G 的符号变化，漏检者用二分法精化后补入并给出 W.NUMERICAL.CROSSING_RECOVERED。选择规则（与 python-control stability_margins 相同）：GM 取 |log GM| 最小者（相位交越且 Re G ≤ 0），PM = mod(∠G, 360°) − 180° 取 |PM| 最小者，SM 取最小值",
 [{"type":"textbook","cite":"G. F. Franklin, J. D. Powell, A. Emami-Naeini, Feedback Control of Dynamic Systems, ch.6（裕度定义）"},R_BAL,{"type":"software","cite":"python-control stability_margins 文档（仅作选择规则对照）"}],
 "margin::compute","T3",{"max_states":100,"scan_points":4000},COMMON_LTI_ERR+["E.DOMAIN.MIMO_NOT_SUPPORTED"],
 ["W.NUMERICAL.CROSSING_RECOVERED","W.DOMAIN.CLOSED_LOOP_UNSTABLE"]+LW,siso_only=True)
mg_in=ins("control.analysis.margin",{"system":LTI},["system"])
XS={"type":"array","items":{"type":"object"}}
mg_out=outs("control.analysis.margin",{"gain_margin":dict(Q,description="unit=1（幅值比）；无相位交越时为 \"Inf\""),"gain_margin_db":dict(Q,description="unit=dB"),
 "phase_margin":dict(Q,description="unit=deg；无增益交越时为 \"Inf\""),"stability_margin":dict(Q,description="unit=1，min_ω |1+G|；无内部极小时为 \"Inf\""),
 "phase_crossover_frequency":dict(Q,description="unit=rad/s，所选 GM 对应频率；无则 \"NaN\""),"gain_crossover_frequency":dict(Q,description="unit=rad/s"),
 "stability_margin_frequency":dict(Q,description="unit=rad/s"),
 "crossings":{"type":"object","required":["phase","gain","stability"],"properties":{"phase":XS,"gain":XS,"stability":XS},"description":"全部交越点（升序），每项含 w_rad_s 与对应裕度"},
 "closed_loop_stable":{"type":"boolean","description":"负单位反馈闭环 n+d 的根是否全部稳定"}},
 ["gain_margin","gain_margin_db","phase_margin","stability_margin","phase_crossover_frequency","gain_crossover_frequency","stability_margin_frequency","crossings","closed_loop_stable"])

# ---- control.lti.c2d
c2d=man("control.lti.c2d","Continuous-to-discrete conversion","把连续时间 LTI 系统按 zoh / foh / tustin（可选预畸变）离散化为采样周期 ts 的离散系统。","transform",["lti","discretization"],
 ["ts（采样周期）必须由用户明确给出；用户没给时不要调用本工具，先询问用户，不得假设 0.1 s 等常用值","system 为连续时间（ts = 0）且 proper","tustin 要求 1 − p·T/2 ≠ 0（无极点位于 s = 2/T）","prewarp_frequency 仅用于 tustin，且 < π/ts"],["非线性系统","带时滞的系统（v0.3 不支持）","d2c（v0.3 未实现，见 §12）"],
 "ss 层面计算，tf/zpk 先实现为可控标准型（MIMO tf 逐元素离散化后再拼装，结果仍为 tf）。zoh：expm([[A,B],[0,0]]·T) 得 Φ、Γ（Van Loan 1978；Higham 2005 Padé-13）；foh：expm([[A·T, B·T, 0],[0, 0, I],[0, 0, 0]]) 的块 M11、M12、M13，A_d=M11，B_d=M12−M13+M11·M13，C_d=C，D_d=D+C·M13（三角保持形式，与 scipy cont2discrete 'foh' 相同的状态坐标）；tustin：α=T_w/2，A_d=(I−αA)⁻¹(I+αA)，B_d=(I−αA)⁻¹B·T_w，C_d=C(I−αA)⁻¹，D_d=D+α·C·B_d（与 scipy 'bilinear' 相同坐标）；预畸变 T_w = 2·tan(ω_w·T/2)/ω_w，否则 T_w=T。输出种类缺省与输入相同",
 [{"type":"paper","cite":"C. Van Loan, Computing integrals involving the matrix exponential, IEEE TAC 23(3), 1978","doi":"10.1109/TAC.1978.1101743"},R_HIGHAM,R_FPE],
 "c2d::discretize","T2",{"max_states":200},COMMON_LTI_ERR+["E.DOMAIN.NOT_CONTINUOUS","E.VALIDATION.OPTION_CONFLICT","E.DOMAIN.ABOVE_NYQUIST","E.NUMERICAL.SINGULAR","E.DOMAIN.MIMO_NOT_SUPPORTED","E.DOMAIN.DEGENERATE_SYSTEM"],
 ["W.DOMAIN.NONMINIMAL_REALIZATION","W.ACCURACY.ALIASING"]+LW)
c2d_in=ins("control.lti.c2d",{"system":LTI,"ts":{"type":"number","exclusiveMinimum":0,"description":"采样周期，unit s","x-aeoi-provenance":"user","x-aeoi-unit":"s"},
 "method":{"enum":["zoh","foh","tustin"],"default":"zoh"},"prewarp_frequency":{"type":"number","exclusiveMinimum":0,"description":"rad/s，仅 tustin"},
 "output_kind":{"enum":["same","tf","ss","zpk"],"default":"same"}},["system","ts"])
c2d_out=outs("control.lti.c2d",{"system":dict(LTI,description="离散系统，ts = 输入 ts"),"method":{"enum":["zoh","foh","tustin"]},
 "effective_ts_for_formula":{"type":"number","description":"tustin 预畸变时为 T_w，否则 = ts"}},["system","method"])

# ---- control.lti.impulse
imp=man("control.lti.impulse","Impulse response","计算 LTI 系统在均匀时间网格上的脉冲响应（每个输入通道分别施加）。","analysis",["time-domain","lti"],
 ["system 为 proper","uniform 网格同 control.lti.step：t_k = k·dt，N = floor(t_final/dt + 1e-9) + 1","离散系统要求 dt = ts"],["任意输入（将来用 control.lti.lsim）","带时滞的系统"],
 "连续：y(t) = C·e^{At}·B（t ≥ 0），由 x_0 = B[:,j]、x_{k+1} = Φx_k 递推，Φ = expm(A·dt)（Padé-13 + scaling & squaring），采样值无离散化误差；D ≠ 0 时 t=0 处的 D·δ(t) 无法用采样值表示，不计入 y，单独在 direct_feedthrough 中返回并给出 W.DOMAIN.DIRECT_FEEDTHROUGH_IGNORED。离散：缺省 unit_area（u_0 = 1/ts，与 python-control 及 MATLAB impulse 相同），可选 unit_pulse（u_0 = 1）。tf/zpk 先转为可控标准型",
 [{"type":"paper","cite":"C. Moler, C. Van Loan, Nineteen dubious ways to compute the exponential of a matrix, twenty-five years later, SIAM Review 45(1), 2003","doi":"10.1137/S00361445024180"},R_HIGHAM],
 "step::simulate_impulse (expm Padé-13 + recursion)","T2",{"max_grid_points":10000000,"max_output_values":1000000},
 COMMON_LTI_ERR+["E.VALIDATION.GRID","E.VALIDATION.RANGE","E.RESOURCE.COMPUTE_LIMIT","E.RESOURCE.OUTPUT_TOO_LARGE"],
 ["W.DOMAIN.UNSTABLE_SYSTEM","W.DOMAIN.DIRECT_FEEDTHROUGH_IGNORED","W.ACCURACY.GRID_TOO_COARSE","W.ACCURACY.AUTO_GRID"]+LW)
imp_in=json.loads(json.dumps(step_in)); imp_in["$id"]=f"aeoi://schemas/control.lti.impulse/{V3}/input"; del imp_in["properties"]["step_info"]
imp_in["properties"]["discrete_scaling"]={"enum":["unit_area","unit_pulse"],"default":"unit_area","description":"离散系统的脉冲幅值：unit_area 为 1/ts（缺省），unit_pulse 为 1；连续系统忽略"}
imp_out=outs("control.lti.impulse",{"t":{"oneOf":[{"type":"null"},Q]},"y":{"oneOf":[{"type":"null"},dict(Q,description="shape [ny,nu,nt]")]},"n_grid_points":{"type":"integer"},
 "direct_feedthrough":{"oneOf":[{"type":"null"},dict(M,description="连续系统的 D（t=0 处 D·δ(t) 的权重），未计入 y；D=0 或离散时为 null")]}},["t","y","n_grid_points","direct_feedthrough"])

# ---- control.math.lyap
ly=man("control.math.lyap","Lyapunov equation","求解连续 Lyapunov 方程 A X + X Aᵀ + Q = 0（= MATLAB lyap）或离散 Lyapunov 方程 A X Aᵀ − X + Q = 0（= MATLAB dlyap，type = \"discrete\"）。","utility",["matrix-equation","lyapunov"],
 ["A 方阵，Q 同形（Q 可以不对称）","连续：λ_i + λ̄_j ≠ 0（对所有特征值对）；离散：λ_i·λ̄_j ≠ 1"],["Sylvester 方程（v0.3 未暴露）","大规模稀疏（低秩 ADI 类方法）"],
 "Bartels–Stewart：复 Schur 分解 A = U T Uᴴ（T 上三角），Q̃ = Uᴴ Q U；连续逐列（j 从 n−1 到 0）解 (T + t̄_jj I) y_j = −q̃_j − Σ_{k>j} t̄_jk y_k，离散解 (t̄_jj T − I) y_j = −q̃_j − T Σ_{k>j} t̄_jk y_k，均为上三角回代；X = Re(U Y Uᴴ)。当启发式前向误差估计 ‖R‖_F/(sep_min·‖X‖_F) > 1e-12（方程接近奇异，如离散 ρ(A) → 1）时做迭代精化：用补偿算术（Dot2，Dekker 无 FMA 乘法，跨平台逐位相同）计算残差 R(X)，复用同一 Schur 分解解修正量 δ，X ← X + δ，至多 4 步，‖δ‖_F ≤ 2u‖X‖_F 或修正量未减半即停。可解性分离度 sep_min = min|λ_i+λ̄_j|（离散 min|λ_i λ̄_j − 1|）≤ 10³·u·‖A‖_F（离散 10³·u·max(1,‖A‖_F)²）时报 E.DOMAIN.LYAP_SINGULAR。Q 对称时输出对称化",
 [R_BS,R_GVL,{"type":"paper","cite":"S. J. Hammarling, Numerical solution of the stable, non-negative definite Lyapunov equation, IMA J. Numer. Anal. 2(3), 1982","doi":"10.1093/imanum/2.3.303"},
  {"type":"paper","cite":"T. Ogita, S. M. Rump, S. Oishi, Accurate sum and dot product, SIAM J. Sci. Comput. 26(6), 2005","doi":"10.1137/030601818"},
  {"type":"textbook","cite":"N. J. Higham, Accuracy and Stability of Numerical Algorithms, 2nd ed., SIAM, 2002（迭代精化，第 12 章）"}],
 "sysalg::lyap_refined (complex Schur Bartels–Stewart + compensated-residual iterative refinement)","T2",{"max_states":300,"max_refinement_steps":4},MAT_ERR+["E.DOMAIN.LYAP_SINGULAR","E.NUMERICAL.NO_CONVERGENCE"]+TAIL_ERR,
 ["W.DOMAIN.UNSTABLE_SYSTEM","W.NUMERICAL.ILL_CONDITIONED","W.NUMERICAL.LARGE_RESIDUAL","W.PERFORMANCE.SPARSE_DENSIFIED"],  # v0.4.4: no W.VALIDATION.SYMMETRIZED, lyap never symmetrizes an input (10.10)
 sparse={p:{"policy":"densify","max_dense_elements":1000000} for p in ["/A","/Q"]})
ly_in=ins("control.math.lyap",{"A":M,"Q":M,"type":{"enum":["continuous","discrete"],"default":"continuous"}},["A","Q"],{"x-aeoi-shape-constraints":["A: [n,n]","Q: [n,n]"]})
ly_out=outs("control.math.lyap",{"X":dict(M,description="[n,n]；Q 对称时 X 对称")},["X"])
# 0.3.0 → 0.4.0 (G-2: accuracy improvement — iterative refinement near singularity)
LYAP_V="0.4.0"
for _d in (ly,ly_in,ly_out):
    for _k in ("version","credentials","$id"):
        if _k in _d: _d[_k]=_d[_k].replace(V3,LYAP_V)

# ---- control.design.place
pl=man("control.design.place","Pole placement","求状态反馈增益 K（u = −Kx）使 A − BK 的特征值为给定极点；多输入时用 KNV 方法 0 选择条件数较小的特征向量组（鲁棒配置）。","design",["pole-placement","state-feedback","lti"],
 ["(A,B) 可控（PBH 判据）","B 列满秩","极点集合关于实轴共轭封闭（相对容差 1e-12）","每个极点的重数 ≤ rank(B)"],["输出反馈配置","离散/连续不区分（只看特征值）"],
 "B = [U0 U1]·[Z;0]（QR 补全为正交阵）；对每个极点 λ_i 求 S_i = null(U1ᵀ(A − λ_i I))（复 QR 补全）；特征向量 x_i ∈ span(S_i)。KNV 方法 0（Kautsky–Nichols–Van Dooren 1985）：逐个把 x_i 替换为 S_i 上与其余列正交补方向 y_i 最接近的单位向量（实极点限制为实向量：取 [Re SᵢᵀY, Im SᵢᵀY] 主方向；复共轭对用复向量，伙伴列取共轭），扫描直至 |det X|（列归一化）相对变化 < 1e-6 或达到最大扫描次数；然后 M = X Λ X⁻¹（取实部），K = Z⁻¹ U0ᵀ (A − M)。单输入时 S_i 一维，K 唯一（等价于 Ackermann 公式但数值更稳）。说明：scipy.signal.place_poles 缺省用 Tits–Yang，本实现用 KNV0 的复数推广，多输入时 K 不唯一，parity 只比较达成极点与（SISO 时）K",
 [{"type":"paper","cite":"J. Kautsky, N. K. Nichols, P. Van Dooren, Robust pole assignment in linear state feedback, Int. J. Control 41(5), 1985","doi":"10.1080/0020718508961188"},
  {"type":"paper","cite":"A. L. Tits, Y. Yang, Globally convergent algorithms for robust pole assignment by state feedback, IEEE TAC 41(10), 1996","doi":"10.1109/9.539425"},R_KAI],
 "place::knv0","T2",{"max_states":100,"max_sweeps":50},MAT_ERR+["E.VALIDATION.NOT_CONJUGATE","E.VALIDATION.RANK_DEFICIENT","E.DOMAIN.NOT_CONTROLLABLE","E.DOMAIN.POLE_MULTIPLICITY","E.NUMERICAL.SINGULAR"]+TAIL_ERR,
 ["W.NUMERICAL.PLACEMENT_INACCURATE","W.NUMERICAL.ILL_CONDITIONED","W.NUMERICAL.NEAR_UNCONTROLLABLE","W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={p:{"policy":"densify","max_dense_elements":1000000} for p in ["/A","/B"]})
pl_in=ins("control.design.place",{"A":M,"B":M,"poles":dict(CPLX_LIST,minItems=1,description="期望闭环极点 [re, im]，长度 n，共轭封闭"),
 "max_sweeps":{"type":"integer","minimum":1,"maximum":200,"default":50}},["A","B","poles"])
pl_out=outs("control.design.place",{"K":dict(M,description="[m,n]，u=−Kx"),"achieved_poles":CVEC("eig(A−BK)，c128 [n]，排序同 poles 规范")},["K","achieved_poles"])

# ---- control.design.dlqr
dl=man("control.design.dlqr","Discrete-time LQR","求解离散代数 Riccati 方程 (DARE)，返回最优状态反馈增益 K（u_k=−Kx_k）、Riccati 解 S 与闭环极点，使 J=Σ(xᵀQx+uᵀRu+2xᵀNu) 最小。","design",["optimal-control","riccati","lti","discrete-time"],
 ["R 对称正定","Q 对称；[[Q,N],[Nᵀ,R]] 对称半正定","(A,B) 可镇定（|λ| ≥ 1 的模态可控）","辛矩阵束在单位圆上无特征值（等价于 (Q−NR⁻¹Nᵀ, A−BR⁻¹Nᵀ) 在单位圆上无不可观模态）"],
 ["连续系统（用 control.design.lqr）","有约束的 MPC"],
 "消去交叉项（Ā=A−BR⁻¹Nᵀ，Q̄=Q−NR⁻¹Nᵀ，G=BR⁻¹Bᵀ）后用结构保持倍增算法 SDA：A_{k+1}=A_k(I+G_kH_k)⁻¹A_k，G_{k+1}=G_k+A_k(I+G_kH_k)⁻¹G_kA_kᵀ，H_{k+1}=H_k+A_kᵀH_k(I+G_kH_k)⁻¹A_k，H_0=Q̄，H_k→S（二次收敛）；随后至多 3 步 Newton–Hewer 修正（闭环离散 Lyapunov 方程用 Bartels–Stewart 求解），残差不降即停。K=(R+BᵀSB)⁻¹(BᵀSA+Nᵀ)",
 [{"type":"paper","cite":"E. K.-W. Chu, H.-Y. Fan, W.-W. Lin, A structure-preserving doubling algorithm for continuous-time algebraic Riccati equations, Linear Algebra Appl. 396, 2005","doi":"10.1016/j.laa.2004.10.010"},
  {"type":"paper","cite":"G. A. Hewer, An iterative technique for the computation of the steady state gains for the discrete optimal regulator, IEEE TAC 16(4), 1971","doi":"10.1109/TAC.1971.1099755"},
  {"type":"textbook","cite":"P. Lancaster, L. Rodman, Algebraic Riccati Equations, Oxford 1995"}],
 "dlqr::solve_dare (SDA + Newton–Hewer)","T2",{"max_states":200,"max_sda_iterations":100},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.NOT_SYMMETRIC","E.VALIDATION.SPARSE_STRUCTURE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN",
  "E.DOMAIN.R_NOT_POSITIVE_DEFINITE","E.DOMAIN.WEIGHT_NOT_PSD","E.DOMAIN.NOT_STABILIZABLE","E.DOMAIN.SYMPLECTIC_UNIT_CIRCLE_EIG","E.NUMERICAL.NO_CONVERGENCE","E.NUMERICAL.SINGULAR"]+TAIL_ERR,
 ["W.NUMERICAL.LARGE_RESIDUAL","W.NUMERICAL.NEAR_UNCONTROLLABLE","W.NUMERICAL.ILL_CONDITIONED","W.VALIDATION.SYMMETRIZED","W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={p:{"policy":"densify","max_dense_elements":1000000} for p in ["/A","/B","/Q","/R","/N"]})
dl_in=json.loads(json.dumps(lqr_in)); dl_in["$id"]=f"aeoi://schemas/control.design.dlqr/{V3}/input"
dl_out=json.loads(json.dumps(lqr_out)); dl_out["$id"]=f"aeoi://schemas/control.design.dlqr/{V3}/output"
dl_out["properties"]["closed_loop_poles"]["description"]="c128 向量 [n]，eig(A−BK)，按实部升序、虚部降序；全部 |λ|<1"
B2={"control.lti.convert":(convert,convert_in,convert_out),"control.lti.poles_zeros":(pz,pz_in,pz_out),"control.analysis.ctrb_obsv":(co,co_in,co_out),
 "control.analysis.margin":(mg,mg_in,mg_out),"control.lti.c2d":(c2d,c2d_in,c2d_out),"control.lti.impulse":(imp,imp_in,imp_out),
 "control.math.lyap":(ly,ly_in,ly_out),"control.design.place":(pl,pl_in,pl_out),"control.design.dlqr":(dl,dl_in,dl_out)}

# =====================================================================================  batch 3 (v0.3.5): interconnection, pid, stepinfo, pade
CONN_SPARSE={p:{"policy":"densify","max_dense_elements":1000000} for p in
 ["/sys1/A","/sys1/B","/sys1/C","/sys1/D","/sys2/A","/sys2/B","/sys2/C","/sys2/D"]}
CONN_ERR=COMMON_LTI_ERR+["E.DOMAIN.SAMPLE_TIME_MISMATCH","E.VALIDATION.SHAPE"]
CONN_WARN=["W.DOMAIN.IMPROPER_OPERAND","W.DOMAIN.IMPROPER_RESULT","W.DOMAIN.NONMINIMAL_REALIZATION","W.NUMERICAL.ILL_CONDITIONED"]+LW
CONN_PRE=["两个操作数的 ts 必须完全相同（连续都是 0，或同一个采样周期）","维度按串联 / 并联 / 反馈的规则匹配","不做零极点对消；minimal 为 null","improper 的 tf/zpk（相对阶 ≤ 8）可以作为操作数，但 ss 输出会报 E.DOMAIN.IMPROPER_SYSTEM"]
def conn_out(id_, reals):
    return outs(id_, {
        "system": dict(LTI, description="互联后的系统，含 ts 与 time_unit，可直接作为下一个算子的 system"),
        "realization": {"enum": reals, "description": "多项式算术或块状态空间公式，见 spec I-6"},
        "minimal": {"type": ["boolean", "null"]},
        "proper": {"type": "boolean"},
        "composition": {"type": "object", "description": "operation、operands[]（role 与 sha256：操作数 JSON 的 JCS 哈希）、sign、implicit_unity、loop_role（open_loop = L、closed_loop = T、unspecified = 用 sys1/sys2 调用，角色由调用方负责；spec K-3）、topology、lineage（只回显，不核验）"},
    }, ["system", "realization", "proper", "composition"])
OUTK={"enum":["same","tf","ss"],"default":"same","description":"same：SISO 的 tf/zpk 用多项式，否则用 ss 块公式；tf：SISO 多项式或 ss2tf；ss：块公式"}
LINEAGE={"type":"array","items":{"type":"string"},"maxItems":8,"description":"可选。上游 receipt.fingerprint.request 列表。只写入 composition.lineage，算子不核验，缺省不是错误。"}
def conn_in(id_, extra, req, ver=V3):
    props={"sys1":LTI,"sys2":LTI,"output_kind":dict(OUTK),"lineage":LINEAGE}
    props.update(extra)
    return ins(id_, props, req, ver=ver)
V36="0.4.0"  # v0.3.6: named loop roles (K-1..K-3), PID option conflicts (F-8)
ALG="SISO 且两个操作数都是 tf 或 zpk：多项式算术，不对消。y = sys2(sys1(u)) 即 num = conv(num2, num1)、den = conv(den2, den1)。任一操作数为 ss、MIMO，或 output_kind=ss：块公式 A=[[A1,0],[B2 C1, A2]]，B=[[B1],[B2 D1]]，C=[D2 C1, C2]，D=D2 D1。状态按 sys1 在前。"
ALG_P="SISO tf/zpk：num = conv(num1, den2)+conv(num2, den1)，den = conv(den1, den2)（低次项对齐）。ss / MIMO：A=diag(A1,A2)，B=[[B1],[B2]]，C=[C1 C2]，D=D1+D2。"
ALG_F="方程（规范 I-5）：u1 = u + sign·y2，y1 = sys1(u1)，u2 = y1，y2 = sys2(u2)，y = y1。sign 默认 -1（负反馈）。SISO tf：num = conv(num1, den2)，den = conv(den1, den2) − sign·conv(num1, num2)。省略 sys2 表示与 sys1 同维的单位增益。代数环 E = I − sign·D2·D1 的 rcond ≤ n·u·1e4 时报 E.DOMAIN.ALGEBRAIC_LOOP。"
R_GVL_PADE={"type":"textbook","cite":"G. H. Golub, C. F. Van Loan, Matrix Computations, 3rd ed., Johns Hopkins, 1996, Algorithm 11.3.1（指数函数的 Padé 分子递推）"}
R_VAJTA={"type":"paper","cite":"M. Vajta, Some remarks on Padé-approximations, 3rd TEMPUS-INTCOM Symposium, 2000"}
R_OGATA={"type":"textbook","cite":"K. Ogata, Modern Control Engineering, 5th ed., Prentice-Hall（串联、并联、反馈；阶跃指标）"}
series=man("control.lti.series","Series interconnection","串联。推荐用具名角色：controller 与 plant，结果是 L = plant·controller（控制器输出进对象），单位反馈时它就是开环 L，送给 margin；composition.loop_role = open_loop。也可用 sys1/sys2：结果是 sys2·sys1（sys1 的输出进 sys2），角色由调用方负责。两种写法不能混用。结果 system 原样传给下一个工具，不要手抄系数。","transform",["lti","interconnection"],
 CONN_PRE+["具名角色（controller、plant）与位置参数（sys1、sys2）二选一，混用报 E.VALIDATION.OPTION_CONFLICT","具名调用必须同时给出 controller 和 plant"],["自动零极点对消（minreal）","不同采样周期","把串联结果当成闭环 T（串联只得到开环 L，闭环用 control_lti_feedback 的具名角色或 control_analysis_loopsens）"],ALG,[R_OGATA,R_KAI],"connect::series_ss / polynomial product","T1",{"max_states":200,"max_degree":64,"max_relative_degree":8},
 CONN_ERR+["E.VALIDATION.OPTION_CONFLICT"],CONN_WARN,sparse=dict(CONN_SPARSE,**{f"/{r}/{x}":{"policy":"densify","max_dense_elements":1000000} for r in ("plant","controller") for x in "ABCD"}),ver=V36)
series_in=conn_in("control.lti.series",{"controller":LTI,"plant":LTI},[],ver=V36)
series_out=conn_out("control.lti.series",["polynomial_product","series_block","ss2tf_characteristic_polynomial"]); series_out["$id"]=series_out["$id"].replace(V3,V36)
par=man("control.lti.parallel","Parallel interconnection","并联：同一输入，输出相加，结果是 sys1+sys2。","transform",["lti","interconnection"],
 CONN_PRE,["自动零极点对消","不同采样周期"],ALG_P,[R_OGATA,R_KAI],"connect::parallel_ss / polynomial sum","T1",{"max_states":200,"max_degree":64,"max_relative_degree":8},
 CONN_ERR,CONN_WARN,sparse=CONN_SPARSE)
par_in=conn_in("control.lti.parallel",{},["sys1","sys2"])
par_out=conn_out("control.lti.parallel",["polynomial_sum","parallel_block","ss2tf_characteristic_polynomial"])
fb=man("control.lti.feedback","Feedback interconnection","闭环。推荐用具名角色：plant（必填）、controller（可省略 = 1）、sensor（反馈通路，可省略 = 单位反馈）。拓扑固定为 r → e = r − sensor·y → controller → plant → y，结果是闭环 T = plant·controller/(1 + sensor·plant·controller)（r→y），composition.loop_role = closed_loop：送给 stepinfo/step，不要送给 margin（裕度要用开环 L）。控制器永远在前向通路。也可用 sys1（前向）/sys2（反馈通路），角色由调用方负责；两种写法不能混用。","transform",["lti","interconnection","feedback"],
 CONN_PRE+["具名角色（plant、controller、sensor）与位置参数（sys1、sys2）二选一，混用报 E.VALIDATION.OPTION_CONFLICT","sign ∈ {+1,-1}，默认 -1；这是定义默认值，不是测量值","E = I − sign·D₂·D₁ 可逆"],["自动零极点对消","把 sign 留空时当成 0","把控制器放进反馈通路（具名调用里 controller 总在前向通路；sensor 才是反馈通路）","求开环裕度（闭环 T 不是开环 L；用 control_lti_series 的具名角色或 control_analysis_loopsens）"],ALG_F,[R_OGATA,R_KAI],"connect::feedback_ss / polynomial feedback","T2",{"max_states":200,"max_degree":64,"max_relative_degree":8},
 CONN_ERR+["E.DOMAIN.ALGEBRAIC_LOOP","E.VALIDATION.OPTION_CONFLICT"],CONN_WARN,sparse=dict(CONN_SPARSE,**{f"/{r}/{x}":{"policy":"densify","max_dense_elements":1000000} for r in ("plant","controller","sensor") for x in "ABCD"}),ver=V36)
fb_in=conn_in("control.lti.feedback",{"sign":{"enum":[-1,1],"default":-1,"x-aeoi-provenance":"convention"},"plant":LTI,"controller":LTI,"sensor":LTI},[],ver=V36)
fb_out=conn_out("control.lti.feedback",["polynomial_feedback","feedback_block","ss2tf_characteristic_polynomial"]); fb_out["$id"]=fb_out["$id"].replace(V3,V36)
pid=man("control.design.pid","PID controller","按 parallel 或 standard 形式构造 PID，返回可被其他算子使用的 tf（或 proper 时的 ss）。两种形式的字段互斥：parallel 只用 Kp、Ki、Kd、Tf；standard 只用 Kp、Ti、Td、Tf。不要的项直接省略，不要填 0 占位（尤其不要写 Ti = 0：没有积分就省略 Ti，或改用 parallel 并省略 Ki）。混用报 E.VALIDATION.OPTION_CONFLICT，附可直接应用的 JSON Patch。Tf = 0 表示不加微分滤波，微分项非零时结果 improper。返回的 result.system 原样作为 control_lti_series / control_lti_feedback 的 controller。","design",["pid","lti"],
 ["form=parallel：C = Kp + Ki/s + Kd·s/(Tf·s+1)；Ki 或 Kd 为 0 时该项不出现（精确去掉引入的因子，不是数值对消）","form=standard：C = Kp·(1 + 1/(Ti·s) + Td·s/(Tf·s+1))；省略 Ti 表示没有积分，Ti = 0 不是“没有积分”（会报 E.VALIDATION.OPTION_CONFLICT 并建议省略 Ti）","form 省略时默认 parallel；若只给了 standard 的字段（Ti/Td），报 OPTION_CONFLICT，补丁是加上 form = standard","Tf = 0 且有微分项时结果 improper，并给出 W.DOMAIN.IMPROPER_RESULT","增益是调用方给出的设计参数，没有安全默认值"],
 ["pidtune（目标函数、对象类和唯一性都还没写成规范，见 §12.2）","离散 PID"],
 "parallel：分子 [Kd, Kp, Ki]、分母 [1, 0]，Ki=0 时约去 s；Tf>0 时分母为 s(Tf·s+1)。standard 把同一分解写成 Kp、Ti、Td。零增益项按定义删除。",
 [R_OGATA,{"type":"textbook","cite":"K. J. Åström, T. Hägglund, Advanced PID Control, ISA, 2006（parallel 与 standard 两种参数化）"}],
 "pid::parallel / pid::standard","T1",{"max_relative_degree":1},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.RANGE","E.VALIDATION.OPTION_CONFLICT","E.DOMAIN.IMPROPER_SYSTEM","E.VALIDATION.NON_FINITE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.DOMAIN.IMPROPER_RESULT"],sparse={})
pid["version"]=V36; pid["credentials"]=pid["credentials"].replace(V3,V36); pid["backend"]["version"]=V36
pid_in=ins("control.design.pid",{
 "form":{"enum":["parallel","standard"],"default":"parallel","x-aeoi-provenance":"convention"},
 "Kp":{"type":"number","x-aeoi-provenance":"supplied"},
 "Ki":{"type":"number","default":0,"x-aeoi-provenance":"convention"},
 "Kd":{"type":"number","default":0,"x-aeoi-provenance":"convention"},
 "Ti":{"type":"number","x-aeoi-provenance":"supplied"},
 "Td":{"type":"number","minimum":0,"default":0,"x-aeoi-provenance":"convention"},
 "Tf":{"type":"number","minimum":0,"default":0,"x-aeoi-provenance":"convention"},
 "output_kind":{"enum":["tf","ss"],"default":"tf"},
 "lineage":LINEAGE,
},["Kp"],ver=V36)
pid_out=outs("control.design.pid",{
 "system":dict(LTI,description="控制器，ts=0。proper 时也可为 ss"),
 "realization":{"enum":["pid_closed_form","controllable_canonical"]},
 "minimal":{"type":["boolean","null"]},
 "proper":{"type":"boolean"},
 "parameters":{"type":"object","description":"回显的形式与增益，含规范默认值（Ki/Kd/Tf 缺省为 0）"},
 "composition":{"type":"object"},
},["system","realization","proper","parameters","composition"],ver=V36)
si=man("control.lti.stepinfo","Step-response metrics","在显式时间网格上给出阶跃指标：上升时间、调节时间、超调、欠调、峰值、峰值时间、稳态值。阈值有规范默认值。不稳定或不在窗口内调节的通道把依赖稳态的指标设为 null，峰值仍给出。","analysis",["time-domain","lti","stepinfo"],
 ["采样与 control.lti.step 相同（连续为 ZOH 精确递推）","时间指标是网格点，不插值：与连续穿越点之差 ≤ dt，记为 time_quantization_s，不占用 T2 的 rtol","rise_time_limits 默认 [0.1, 0.9]，settling_threshold 默认 0.02；这是指标定义，不是被测对象的物理参数","稳态值取 DC 增益，不取最后一个采样"],
 ["把未调节写成 Inf（窗口太短只说明没观察到，不说明永不调节）","插值到网格之间"],
 "先调用与 step 相同的递推得到 y[k]。上升时间 = t[k_hi]−t[k_lo]，k_lo/k_hi 是 sgn·(y−阈值·y∞) 第一次 ≥ 0 的下标。调节时间 = 最后一次 |y/y∞−1| ≥ 阈值 的下一格；若末点仍在带外则为 null，并给 W.DOMAIN.NOT_SETTLED。超调、欠调为百分数。不稳定：依赖 y∞ 的字段为 null，peak 为窗口内 max|y|，window_limited=true。",
 [R_OGATA,{"type":"software","cite":"python-control 0.10 step_info 文档（仅作网格定义对照：不插值、百分数超调）"}],
 "stepinfo::channel","T2",{"max_grid_points":10000000,"max_states":200},
 COMMON_LTI_ERR+["E.VALIDATION.GRID","E.VALIDATION.RANGE","E.RESOURCE.COMPUTE_LIMIT","E.RESOURCE.OUTPUT_TOO_LARGE"],
 ["W.DOMAIN.UNSTABLE_SYSTEM","W.DOMAIN.NOT_SETTLED","W.DOMAIN.INFINITE_DC_GAIN","W.DOMAIN.ZERO_DC_GAIN","W.ACCURACY.GRID_TOO_COARSE","W.ACCURACY.AUTO_GRID"]+LW)
si_in=ins("control.lti.stepinfo",{
 "system":LTI,
 "time":step_in["properties"]["time"],
 "rise_time_limits":{"type":"array","items":{"type":"number","minimum":0,"maximum":1},"minItems":2,"maxItems":2,"default":[0.1,0.9],"x-aeoi-provenance":"convention"},
 "settling_threshold":{"type":"number","exclusiveMinimum":0,"maximum":0.5,"default":0.02,"x-aeoi-provenance":"convention"},
},["system","time"])
si_out=outs("control.lti.stepinfo",{
 "definition":{"type":"object","description":"回显的阈值、grid_point 量化、超调单位 %、稳态来源 dcgain"},
 "stable":{"type":"boolean"},
 "n_grid_points":{"type":"integer"},
 "info":{"description":"SISO 为一个对象；MIMO 为 [ny][nu]。字段：rise_time、settling_time、settling_min、settling_max、overshoot（%）、undershoot（%）、peak、peak_time、steady_state、settled、window_limited。不适用的 value 为 null；无界稳态为 \"Inf\"。"},
},["definition","stable","n_grid_points","info"])
pade=man("control.lti.pade","Padé delay approximation","e^{-θ s} 的 [N/N] Padé 近似，返回 proper 的 biproper tf。delay 与 order 都没有默认值。逼近误差写在 result.approximation，与系数舍入分开。","transform",["delay","pade","lti"],
 ["delay > 0 由调用方给出，算子不假设","order N ∈ 1..=20 由调用方给出，算子不假设 N=1","只做对角近似（分子分母同阶），因此 |R(jω)| 在精确算术下为 1","结果是对 e^{-θ s} 的近似，不是舍入意义下的精确延迟"],
 ["非对角 Padé（分子阶次 ≠ N）","把逼近误差写成系数的舍入界"],
 "Golub & Van Loan 算法 11.3.1 的递推：降幂系数，常数项初值 1，第 k 步乘以 ∓θ·(N−k+1)/((2N−k+1)·k)，再把分母首项归一为 1。匹配 e^{-θ s} 的泰勒级数到 s^{2N}。result.approximation.next_coefficient 是 s^{2N+1} 的系数差；certificate 是 ω_k=(1/θ)·10^{−2+4k/31}（k=0..31）上 |e^{-jωθ}−R(jω)| 的最大值，bound 为 null（没有在本规范里证明的严格上界）。",
 [R_GVL_PADE,R_VAJTA],"pade::pade_tf","T1",{"max_order":20},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.RANGE","E.VALIDATION.NON_FINITE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 [])
pade_in=ins("control.lti.pade",{
 "delay":{"type":"number","exclusiveMinimum":0,"x-aeoi-provenance":"supplied"},
 "order":{"type":"integer","minimum":1,"maximum":20,"x-aeoi-provenance":"supplied"},
 "lineage":LINEAGE,
},["delay","order"])
pade_out=outs("control.lti.pade",{
 "system":dict(LTI,description="连续 tf，ts=0，分母首项为 1"),
 "realization":{"const":"pade_coefficients"},
 "minimal":{"type":["boolean","null"]},
 "proper":{"const":True},
 "approximation":{"type":"object","description":"target、method、matched_order、next_coefficient、certificate、bound（无严格界时为 null）"},
 "composition":{"type":"object"},
},["system","realization","proper","approximation","composition"])

# ---- v0.3.6: control.analysis.loopsens — one-shot loop analysis from named roles (spec 3.13 K-4/K-5)
LS_SPARSE={f"/{r}/{x}":{"policy":"densify","max_dense_elements":1000000} for r in ("plant","controller","sensor") for x in "ABCD"}
QN=lambda d:{"oneOf":[{"type":"null"},dict(Q,description=d)]}
ls=man("control.analysis.loopsens","Loop analysis from plant and controller",
 "一步得到单回路负反馈的开环、闭环和指标。输入对象 plant、控制器 controller（省略 = 1）、反馈通路 sensor（省略 = 单位反馈）。拓扑固定：r → e = r − sensor·y → controller → plant → y。返回 open_loop L = sensor·plant·controller（裕度、穿越频率作用在 L 上）、closed_loop T = plant·controller/(1+L)（r→y，阶跃指标作用在 T 上）、sensitivity S = 1/(1+L)；闭环极点与稳定性；L 的增益/相位裕度；两种带宽并各给 rad/s 与 Hz 两个字段：gain_crossover_*（|L| = 1 的开环穿越频率，常被叫作“回路带宽”）和 bandwidth_*（|T| 比直流增益低 3 dB 的闭环带宽）；给出 time 时还返回 T 的阶跃指标。结果等于依次调用 series、feedback、margin、stepinfo 的结果（同一 build 逐位相同），只是不会接错。",
 "analysis",["lti","feedback","frequency-domain","time-domain","loop"],
 ["SISO","plant、controller、sensor 的 ts 完全相同","controller 可以是 improper（理想微分）；open_loop / closed_loop 必须 proper 才能求裕度和阶跃指标，否则该项为 null 并给 W.DOMAIN.ANALYSIS_SKIPPED","负反馈；正反馈或其他拓扑用 control_lti_feedback 的位置参数","带宽定义：bandwidth_* 为 |T(jω)| 第一次降到 |T(0)| 以下 |bandwidth_drop_db| dB 的频率（默认 −3 dB）；gain_crossover_* 为 |L(jω)| = 1 的频率（多个时取 margin 选中的那个，全部见 margins.crossings.gain）","Hz 字段 = rad/s 字段 / (2π)，两者来自同一个数"],
 ["MIMO","时滞（先用 control_lti_pade 得到有理近似，再作为 plant 的一部分串联）","自动整定（pidtune 尚未定义，见 spec A-4）","非线性"],
 "forward = series(controller → plant)，L = series(forward → sensor)，T = feedback(forward, sensor, sign = −1)，S = feedback(1, L)：与 control.lti.series / control.lti.feedback 同一实现（spec I-5、I-6）。闭环极点为 T 的极点。裕度 = control.analysis.margin(L)。闭环带宽：连续系统令 P(ω) = |N(jω)|² − 10^{drop/10}·|T(0)|²·|D(jω)|²（实系数偶多项式），取最小正实根，再在 |T| 上二分修正；离散系统在 (0, π/ts) 上做 4000 点对数网格扫描后二分。阶跃指标 = control.lti.stepinfo(T, time)。",
 [R_OGATA,{"type":"textbook","cite":"K. J. Åström, R. M. Murray, Feedback Systems, 2nd ed., Princeton, 2021, ch.11–12（回路传递函数、灵敏度函数、带宽定义）"},{"type":"software","cite":"python-control 0.10 bandwidth / stability_margins 文档（仅作定义对照）"}],
 "loopsens::analyze (connect + margin + stepinfo)","T3",{"max_states":100,"max_degree":64,"max_relative_degree":8,"bandwidth_scan_points":4000,"max_grid_points":10000000},
 COMMON_LTI_ERR+["E.DOMAIN.SAMPLE_TIME_MISMATCH","E.DOMAIN.MIMO_NOT_SUPPORTED","E.DOMAIN.ALGEBRAIC_LOOP","E.VALIDATION.GRID","E.VALIDATION.RANGE","E.RESOURCE.COMPUTE_LIMIT","E.RESOURCE.OUTPUT_TOO_LARGE"],
 None,sparse=LS_SPARSE,siso_only=True,ver=V36)
ls_in=ins("control.analysis.loopsens",{
 "plant":LTI,"controller":LTI,"sensor":LTI,
 "time":dict(step_in["properties"]["time"]),
 "rise_time_limits":{"type":"array","items":{"type":"number","minimum":0,"maximum":1},"minItems":2,"maxItems":2,"default":[0.1,0.9],"x-aeoi-provenance":"convention"},
 "settling_threshold":{"type":"number","exclusiveMinimum":0,"maximum":0.5,"default":0.02,"x-aeoi-provenance":"convention"},
 "bandwidth_drop_db":{"type":"number","exclusiveMaximum":0,"minimum":-60,"default":-3,"x-aeoi-provenance":"convention"},
 "lineage":LINEAGE,
},["plant"],ver=V36)
ls_out=outs("control.analysis.loopsens",{
 "open_loop":dict(LTI,description="L = sensor·plant·controller。margin、穿越频率作用在它上面"),
 "closed_loop":dict(LTI,description="T = plant·controller/(1+L)，r→y。stepinfo/step 作用在它上面"),
 "sensitivity":dict(LTI,description="S = 1/(1+L)，r→e"),
 "roles":{"type":"object","description":"每个返回系统的角色说明（open_loop/closed_loop/sensitivity → 文字定义）"},
 "closed_loop_poles":CVEC("c128 向量，T 的极点，按实部升序、虚部降序"),
 "closed_loop_stable":{"type":"boolean","description":"连续：T 的极点全部 Re < 0；离散：|p| < 1"},
 "margins":{"type":["object","null"],"description":"control.analysis.margin(L) 的 result；L 不 proper 时为 null"},
 "gain_crossover_rad_s":QN("unit=rad/s：|L(jω)| = 1 的开环穿越频率（margin 选中的那个）；没有穿越为 \"NaN\""),
 "gain_crossover_hz":QN("unit=Hz：同一个穿越频率 / (2π)"),
 "bandwidth_rad_s":QN("unit=rad/s：闭环 |T| 比 |T(0)| 低 |bandwidth_drop_db| dB 的第一个频率；T(0) = 0 或无穷时为 null，全频段不降为 \"Inf\""),
 "bandwidth_hz":QN("unit=Hz：同一个闭环带宽 / (2π)"),
 "bandwidth_definition":{"type":"object","description":"drop_db、reference（dc_gain）、method（even_polynomial_roots 或 grid_bisection）"},
 "step_metrics":{"type":["object","null"],"description":"给出 time 时为 control.lti.stepinfo(T, time) 的 result，否则为 null"},
 "composition":{"type":"object","description":"operation = loopsens，operands[]（role 与 sha256），controller_implicit、sensor_implicit、topology、lineage"},
},["open_loop","closed_loop","sensitivity","roles","closed_loop_poles","closed_loop_stable","margins","gain_crossover_rad_s","gain_crossover_hz","bandwidth_rad_s","bandwidth_hz","bandwidth_definition","step_metrics","composition"],ver=V36)
# ---- control.lti.lsim (v0.4.5): response to an arbitrary sampled input
V45="0.4.0"
lsim=man("control.lti.lsim","Response to an arbitrary input or initial state","计算 LTI 系统对任意采样输入 u 的响应（斜坡、正弦、扰动、实测数据），可给初始状态；也可省略 u 并给 x0（= MATLAB initial，零输入的初始状态响应）。采样之间的输入按 interpolation 解释：foh（线性，缺省）或 zoh（保持）；对这个解释，采样点上的响应没有离散化误差。","analysis",["time-domain","lti","simulation"],
 ["system 为 proper","u 的形状 [nu, nt]（第 i 行 = 第 i 个输入通道，第 k 列 = t_k = t0 + k·dt 时刻）；nu = 1 时也可给一维 [nt]；省略 u（initial）：x0 必填且 time 给出 n 或 t_final，u = 0","均匀网格：t_k = t0 + k·dt，k = 0..nt−1；非均匀时间戳先重采样；u 已给时 nt 由 u 推出，time.n / time.t_final 若给出必须与 nt 一致","离散系统要求 dt = ts（相对误差 1e-9），interpolation 不适用（给出即 E.VALIDATION.OPTION_CONFLICT，F-8）","x0 只用于 kind = ss 的系统：状态坐标由给定实现定义；tf/zpk 没有状态坐标，给 x0 即 E.VALIDATION.OPTION_CONFLICT（先用 control.lti.convert 转成 ss，那个实现有规范定义）"],
 ["非均匀采样的输入","非线性系统","带时滞的系统（用 control.lti.pade 近似后串联）","采样之间输入形状既不是线性也不是常数时的精确响应（结果对 foh/zoh 的解释精确，对真实输入的误差取决于采样）"],
 "连续系统：对增广矩阵 M = [[A·dt, B·dt, 0], [0, 0, I], [0, 0, 0]] 求矩阵指数（Padé 13 阶 + scaling & squaring），E = expm(M)，Φ = E[x,x]，F1 = E[x,u1]，F2 = E[x,u2]；foh：x_{k+1} = Φx_k + (F1 − F2)u_k + F2·u_{k+1}；zoh：x_{k+1} = Φx_k + F1·u_k（M 去掉第三块）。离散系统：x_{k+1} = Ax_k + Bu_k。y_k = Cx_k + Du_k，x_0 = x0（缺省 0）。省略 u 时 u ≡ 0、nt 由 time.n 或 time.t_final 给出，即 initial 条件响应。与 scipy.signal.lsim（interp=True/False）及 python-control forced_response 的公式相同。tf/zpk 先转为可控标准型实现（与 control.lti.step 相同）。后验检查：在 dt/2 上重新离散化，用同一插值输入跑前 64 步，偶数步状态须与原递推一致",
 [{"type":"paper","cite":"C. Van Loan, Computing integrals involving the matrix exponential, IEEE TAC 23(3), 1978","doi":"10.1109/TAC.1978.1101743"},R_HIGHAM,R_FPE],
 "lsim::simulate (block expm Padé-13 + recursion)","T2",{"max_grid_points":10000000,"max_output_values":1000000,"half_step_check_steps":64},
 COMMON_LTI_ERR+["E.VALIDATION.GRID","E.VALIDATION.OPTION_CONFLICT","E.VALIDATION.RANGE","E.RESOURCE.COMPUTE_LIMIT","E.RESOURCE.OUTPUT_TOO_LARGE"],
 ["W.DOMAIN.UNSTABLE_SYSTEM","W.ACCURACY.GRID_TOO_COARSE"]+LW,
 sparse=dict(SS_SPARSE,**{"/u":{"policy":"densify","max_dense_elements":10000000}}),ver=V45)
# ---- control.design.pidtune (v0.4.6): PI/PID by crossover frequency + phase margin (A-4)
pt=man("control.design.pidtune","PI/PID tuning by crossover and phase margin","按给定的穿越频率 ωc 与相位裕度整定 PI 或 PID：使开环 L = G·C 满足 |L(jωc)| = 1、∠L(jωc) = −180° + PM，并核验闭环稳定。PI 有封闭解且唯一；PID 用 Ti = α·Td（缺省 α = 4）与微分滤波 Tf = Td/N（缺省 N = 10）固定多出的自由度，Td 取规范规定扫描下的最小解。","design",["pid","tuning","loop-shaping"],
 ["plant 为 SISO、连续、proper","ωc（wc_rad_s）由调用方给出，算子不猜","PI 可达条件：所需控制器相位 ∠C ∈ (−90°, 0°]；PID 可达条件：∠C 落在 H(x) 的相位范围内（见 10.16）","结果闭环必须稳定，否则 E.DOMAIN.TARGET_NOT_ACHIEVABLE"],
 ["离散系统（E.DOMAIN.NOT_CONTINUOUS）","MIMO","带时滞的对象（先用 control.lti.pade 近似后串联）","时域指标（超调、调节时间）直接作为目标","自动选择 ωc"],
 "所需控制器值 C* = e^{j(PM−180°)}/G(jωc)。PI：C(jω) = Kp − j·Ki/ω ⇒ Kp = Re C*，Ki = −ωc·Im C*。PID（标准形，Ti = α·Td，Tf = Td/N）：令 x = ωc·Td，H(x) = 1 − j/(αx) + jx/(1 + jx/N)，在 x_k = 10^{−6 + 12k/4000}（k = 0..4000）上找第一个使 arg H(x) − ∠C* 变号的区间，对 log x 二分到相对宽度 ≤ 4u，Kp = |C*|/|H(x)|，Td = x/ωc；并联增益 Ki = Kp/Ti、Kd = Kp·Td。控制器由 control.design.pid（parallel）构造，回路分析由 control.analysis.loopsens 在同一 JSON 上完成（K-4）",
 [{"type":"textbook","cite":"K. J. Åström, T. Hägglund, Advanced PID Control, ISA 2006（频率点设计、Ti/Td 比与微分滤波）"},
  {"type":"textbook","cite":"G. F. Franklin, J. D. Powell, A. Emami-Naeini, Feedback Control of Dynamic Systems, 8th ed.（相位裕度设计）"}],
 "pidtune::frequency_point (closed-form PI; log-scan + bisection for PID Td)","T2",{"td_scan_points":4001,"td_scan_log10_min":-6,"td_scan_log10_max":6,"max_bisection_iterations":200},
 COMMON_LTI_ERR+["E.DOMAIN.MIMO_NOT_SUPPORTED","E.DOMAIN.NOT_CONTINUOUS","E.DOMAIN.TARGET_NOT_ACHIEVABLE","E.VALIDATION.OPTION_CONFLICT","E.NUMERICAL.NO_CONVERGENCE"],
 ["W.DOMAIN.EXTRA_CROSSOVER","W.DOMAIN.ANALYSIS_SKIPPED"]+LW,siso_only=True,ver="0.4.0")
pt_in=ins("control.design.pidtune",{"plant":LTI,"type":{"enum":["PI","PID"]},
 "wc_rad_s":{"type":"number","exclusiveMinimum":0,"x-aeoi-provenance":"user","x-aeoi-unit":"rad/s"},
 "phase_margin_deg":{"type":"number","exclusiveMinimum":0,"maximum":90,"default":60,"x-aeoi-provenance":"convention"},
 "ti_td_ratio":{"type":"number","exclusiveMinimum":0,"default":4,"x-aeoi-provenance":"convention"},
 "derivative_filter_n":{"type":"number","exclusiveMinimum":0,"default":10,"x-aeoi-provenance":"convention"},
 "lineage":{"type":["string","array","null"]}},["plant","type","wc_rad_s"],ver="0.4.0")
pt_out=outs("control.design.pidtune",{"type":{"enum":["PI","PID"]},"controller":dict(LTI,description="control.design.pid（form = parallel）用 gains 构造的控制器；可原样传给 loopsens / feedback"),
 "gains":{"type":"object","description":"并联形式 Kp、Ki、Kd、Tf（与 control.design.pid 的输入相同）"},
 "gains_standard":{"type":"object","description":"标准形式 Kp、Ti、Td、Tf；Ti 为 null 表示没有积分（Ki = 0）"},
 "target":{"type":"object","description":"wc_rad_s、phase_margin_deg（请求的目标）"},
 "achieved":{"type":"object","description":"control.analysis.loopsens(plant, controller) 给出的：closed_loop_stable、gain_crossover_rad_s、phase_margin_deg、gain_margin"},
 "closed_loop_poles":dict(M,description="c128 向量：control.analysis.loopsens 给出的闭环极点"),
 "design":{"type":"object","description":"method = frequency_point；required_controller_phase_deg、required_controller_gain；PID 时 td_search（x = ωc·Td 的扫描与二分）、ti_td_ratio、derivative_filter_n"}},
 ["type","controller","gains","gains_standard","target","achieved","closed_loop_poles","design"],ver="0.4.0")
# ======================================================================================================
# Domains outside control (crate aeoi-numeric). v0.4.7: signal.spectral.fft
BACK_NUM=lambda routine,extra="":{"library":"aeoi-numeric (pure Rust)"+extra,"routine":routine,"binding":"native","license":"MIT OR Apache-2.0"}
V47="0.4.0"
fft=man("signal.spectral.fft","Discrete Fourier transform","计算离散傅里叶变换（正变换或逆变换），并给出每个频点对应的频率。约定全部显式：符号 e^{−2πi·jk/n}、归一化（backward 缺省，与 MATLAB fft/ifft、numpy.fft 相同）、双边或单边、频率轴顺序（numpy fftfreq）。","analysis",["signal","spectral","fft"],
 ["x 为 f64 或 c128，形状 [n] 或 [m, n]（沿最后一维变换，每行一个通道）","n（变换长度）缺省为最后一维长度；更短则截断、更长则在末尾补零（= MATLAB fft(x, n)）","sides = one 只用于实数输入的正变换（返回 n/2 + 1 个非负频点）"],
 ["非均匀采样","窗函数与功率谱密度估计（另设算子）","三维及以上数组"],
 "定义：正变换 X_k = s·Σ_{j=0}^{n−1} x_j·e^{−2πi·jk/n}，逆变换 x_j = s'·Σ_k X_k·e^{+2πi·jk/n}；normalization = backward：s = 1、s' = 1/n；ortho：s = s' = 1/√n；forward：s = 1/n、s' = 1。快速算法：aeoi-core kernels::fft（2 的幂用基 2；合数按最小素因子做混合基按时间抽取；素数 ≤ 31 直接 DFT，更大的素数用 Bluestein），旋转因子用 libm::cos/sin，不使用运行时 SIMD 分派，结果只依赖输入与 n。频率轴：双边按 numpy.fft.fftfreq 顺序 f_k = k·fs/n（k < ⌈n/2⌉），其余为 (k − n)·fs/n；单边按 rfftfreq，f_k = k·fs/n，k = 0..⌊n/2⌋。后验检查：Parseval 能量恒等式（全部输出），以及在 8 个确定的频点上用 O(n) 补偿求和直接计算 DFT（抽查）",
 [{"type":"paper","cite":"J. W. Cooley, J. W. Tukey, An algorithm for the machine calculation of complex Fourier series, Math. Comp. 19, 1965","doi":"10.1090/S0025-5718-1965-0178586-1"},
  {"type":"paper","cite":"L. Bluestein, A linear filtering approach to the computation of discrete Fourier transform, IEEE Trans. Audio Electroacoust. 18(4), 1970","doi":"10.1109/TAU.1970.1162132"},
  {"type":"textbook","cite":"N. J. Higham, Accuracy and Stability of Numerical Algorithms, 2nd ed., SIAM 2002, §24（FFT 的舍入误差界）"}],
 "fft::transform (aeoi-core kernels::fft)","T1",{"max_input_elements":10000000,"max_output_values":10000000,"dft_spot_check_bins":8},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.OPTION_CONFLICT","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.OUTPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={"/x":{"policy":"densify","max_dense_elements":10000000}},ver=V47,backend=BACK_NUM("fft::transform"," + aeoi-core kernels::fft"))
fft_in=ins("signal.spectral.fft",{"x":M,"n":{"type":"integer","minimum":1},
 "direction":{"enum":["forward","inverse"],"default":"forward","x-aeoi-provenance":"convention"},
 "normalization":{"enum":["backward","ortho","forward"],"default":"backward","x-aeoi-provenance":"convention"},
 "sides":{"enum":["two","one"],"default":"two","x-aeoi-provenance":"convention"},
 "sample_rate_hz":{"type":"number","exclusiveMinimum":0,"x-aeoi-provenance":"user","x-aeoi-unit":"Hz"}},["x"],
 {"x-aeoi-shape-constraints":["x: [n] 或 [m, n]，沿最后一维变换"]},ver=V47)
fft_out=outs("signal.spectral.fft",{"X":dict(M,description="c128，形状 [n_out] 或 [m, n_out]；n_out = n（双边）或 ⌊n/2⌋ + 1（单边）"),
 "frequency":dict(Q,description="每个输出频点的频率：unit Hz（给了 sample_rate_hz）或 cycles/sample；双边按 numpy fftfreq 顺序（0、正频率、负频率），单边为 0..fs/2"),
 "n":{"type":"integer","description":"实际变换长度"},"direction":{"enum":["forward","inverse"]},"normalization":{"enum":["backward","ortho","forward"]},"sides":{"enum":["two","one"]},
 "input_length":{"type":"integer","description":"x 最后一维的原长度；与 n 不同表示截断或补零"},"frequency_resolution":dict(Q,description="相邻频点间隔 fs/n")},
 ["X","frequency","n","direction","normalization","sides","input_length","frequency_resolution"],ver=V47)
# ---- v0.4.8: ode.ivp.solve (expression language, spec 3.15)
V48="0.4.0"
EXPR={"type":"string","minLength":1,"maxLength":10000,"description":"AEOI 表达式（3.15）：+ − * / ^、括号、数字、已声明的名字、t、常数 pi，以及固定函数表"}
NAME={"type":"string","pattern":"^[A-Za-z_][A-Za-z0-9_]*$"}
ode=man("ode.ivp.solve","Initial value problem for ODEs","求解常微分方程组的初值问题 dy/dt = f(t, y)，y(t0) = y0。右端 f 用 AEOI 表达式语言写（3.15），状态与参数用名字声明，不按下标引用。显式 Runge–Kutta：Dormand–Prince 5(4)（与 MATLAB ode45、scipy RK45 同一方法），自适应步长按 rtol/atol 控制，输出点用 4 阶稠密输出。并用 10 倍更严的容差重解一遍，报告估计的全局误差。","analysis",["ode","ivp","simulation","runge-kutta"],
 ["states 为不重复的名字，rhs 与之一一对应（第 i 个表达式是 d(states[i])/dt）","initial 给出每个状态的初值","t_span = [t0, tf]，tf ≠ t0；tf < t0 时反向积分","t_eval 在区间内、沿积分方向单调；与 n_out 二选一","显式 RK 适合非刚性问题，刚性问题可选 ode15s"],
 ["质量矩阵","事件检测（过零停止）","微分代数方程（DAE）","带时滞的方程（DDE）","随机微分方程"],
 "Dormand–Prince 5(4)，FSAL，系数与 scipy.integrate.RK45 相同（10.18 OD-3 列出）。误差：err = RMS_i(h·Σ_j E_j K_ji / (atol + rtol·max(|y_i|, |y_new,i|)))；err < 1 接受。步长因子：接受时 min(10, 0.9·err^{−1/5})（err = 0 时 10；刚被拒过的步不放大），拒绝时 max(0.2, 0.9·err^{−1/5})；右端出现非有限值的试探步按拒绝处理（因子 0.2）。最小步长 10·|nextafter(t) − t|。初始步长：Hairer–Nørsett–Wanner II.4 的经验算法（与 scipy select_initial_step 相同）。输出点：落在 (t_old, t] 内的点用该步的 4 阶稠密输出（Shampine P 矩阵）求值，t0 处即 y0。全局误差估计：同一方法以 rtol/10、atol/10 重解，在输出点上比较。刚性检测：Hairer DOPRI5 的 h·λ 估计连续 15 步 > 3.25",
 [{"type":"paper","cite":"J. R. Dormand, P. J. Prince, A family of embedded Runge-Kutta formulae, J. Comput. Appl. Math. 6(1), 1980","doi":"10.1016/0771-050X(80)90013-3"},
  {"type":"paper","cite":"L. F. Shampine, Some practical Runge-Kutta formulas, Math. Comp. 46(173), 1986","doi":"10.1090/S0025-5718-1986-0815836-3"},
  {"type":"textbook","cite":"E. Hairer, S. P. Nørsett, G. Wanner, Solving Ordinary Differential Equations I: Nonstiff Problems, 2nd ed., Springer 1993, §II.4（步长控制、初始步长）与 §IV.2（DOPRI5 刚性检测）"}],
 "rk::explicit_rk + stiff::bdf (adaptive RK or NDF/BDF)","T4",{"max_states":1000,"max_steps":1000000,"max_output_points":100000,"max_output_values":1000000,"global_error_refinement":10,"tolerance_consistency_factor":100},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.EXPRESSION","E.VALIDATION.SHAPE","E.VALIDATION.RANGE","E.VALIDATION.GRID","E.VALIDATION.OPTION_CONFLICT","E.VALIDATION.NON_FINITE","E.NUMERICAL.NON_FINITE_EVALUATION","E.NUMERICAL.STEP_SIZE_TOO_SMALL","E.RESOURCE.COMPUTE_LIMIT","E.RESOURCE.OUTPUT_TOO_LARGE","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.NUMERICAL.STIFF_PROBLEM"],sparse={},ver=V48,backend=BACK_NUM("rk::explicit_rk + stiff::bdf"))
ode_in=ins("ode.ivp.solve",{"states":{"type":"array","items":NAME,"minItems":1,"maxItems":1000,"uniqueItems":True},
 "rhs":{"type":"array","items":EXPR,"minItems":1,"maxItems":1000},
 "params":{"type":"object","propertyNames":{"pattern":"^[A-Za-z_][A-Za-z0-9_]*$"},"additionalProperties":{"type":"number"}},
 "initial":{"type":"object","additionalProperties":{"type":"number"}},
 "t_span":{"type":"array","items":{"type":"number"},"minItems":2,"maxItems":2},
 "t_eval":{"type":"array","items":{"type":"number"},"minItems":1,"maxItems":100000},
 "n_out":{"type":"integer","minimum":2,"maximum":100000,"default":101,"x-aeoi-provenance":"convention"},
 "rtol":{"type":"number","exclusiveMinimum":0,"default":0.001,"x-aeoi-provenance":"convention"},
 "atol":{"type":"number","exclusiveMinimum":0,"default":1e-06,"x-aeoi-provenance":"convention"},
 "max_step":{"type":"number","exclusiveMinimum":0},"first_step":{"type":"number","exclusiveMinimum":0}},
 ["states","rhs","initial","t_span"],{"x-aeoi-shape-constraints":["rhs 与 states 等长","initial 的键 = states"]},ver=V48)
ode_out=outs("ode.ivp.solve",{"t":dict(M,description="输出时刻 [n_out]（t_eval，或 t0 到 tf 的 n_out 个等距点，与 numpy.linspace 相同）"),
 "y":dict(M,description="解 [n_states, n_out]：第 i 行是 states[i]"),"states":{"type":"array","items":{"type":"string"}},
 "stats":{"type":"object","description":"n_steps（接受的步）、n_rejected、n_rhs_evals（不含全局误差重解）"},
 "tolerance":{"type":"object","description":"实际使用的 rtol、atol（回显）"},
 "global_error":{"type":"object","description":"以 rtol/10、atol/10 重解得到的估计：max_abs（每个状态在输出点上的最大 |y − y_fine|）与 max_scaled（max |y − y_fine| / (atol + rtol·|y|)）"}},
 ["t","y","states","stats","tolerance","global_error"],ver=V48)
# ---- v0.4.10: linalg.system.solve, interp.grid.interp1
V410="0.4.0"
lsol=man("linalg.system.solve","Solve a linear system","解线性方程组 A·X = B（A 为实数稠密矩阵）。方阵：带部分选主元的 LU 分解，再用补偿算术算残差做至多 3 步迭代精化；超定（行多于列）：Householder QR 求最小二乘解；欠定（行少于列）报错。结果带后向误差、1-范数条件数估计与前向误差估计（= MATLAB 的 A\b 用于方阵与超定的情形）。","analysis",["linalg","solve","least-squares","mldivide"],
 ["A 为 [m, n] 实数矩阵，m ≥ n（方阵或超定）","b 为 [m] 或 [m, k]（k 个右端项，每列一个）","A 列满秩（方阵即非奇异）"],
 ["欠定方程组（m < n；最小范数解将来作为另一方法）","复数方程组（0.4.0 未支持）","大型稀疏方程组（需迭代法或稀疏分解）","特殊结构（对称正定、带状、三角）的专用加速"],
 "方阵：LU 分解 P·A = L·U，部分选主元（每列取 |a_ik| 最大的第一行，与 LAPACK dgetf2 相同），前代/回代求解；迭代精化：r = b − A·x 用补偿算术（Dot2，Ogita–Rump–Oishi，无 FMA）计算，解 A·δ = r，x ← x + δ，‖δ‖∞ ≤ 2u‖x‖∞ 或修正量未减半即停，至多 3 步。超定：Householder QR（LAPACK dgeqr2/dlarfg 约定），x = R⁻¹·(Qᵀb) 的前 n 行；秩判定 |r_jj| ≤ max(m, n)·u·max|r_ii| 报 E.NUMERICAL.SINGULAR。条件数：‖A‖₁·est(‖A⁻¹‖₁)（超定用 R），Hager–Higham 1-范数估计（至多 5 次迭代 + 交错向量）。后向误差：方阵 η = ‖b − A·x‖∞ / (‖A‖∞‖x‖∞ + ‖b‖∞)；超定 η = ‖Aᵀr‖₂ / (‖A‖_F·(‖r‖₂ + ‖A‖_F‖x‖₂))，残差均以补偿算术计算",
 [{"type":"textbook","cite":"N. J. Higham, Accuracy and Stability of Numerical Algorithms, 2nd ed., SIAM 2002, §9（LU）、§12（迭代精化）、§15（条件数估计）、§19–20（QR 与最小二乘）"},
  {"type":"paper","cite":"N. J. Higham, FORTRAN codes for estimating the one-norm of a real or complex matrix, ACM TOMS 14(4), 1988","doi":"10.1145/50063.214386"},
  {"type":"paper","cite":"T. Ogita, S. M. Rump, S. Oishi, Accurate sum and dot product, SIAM J. Sci. Comput. 26(6), 2005","doi":"10.1137/030601818"}],
 "linsolve::solve (LU partial pivoting + refinement / Householder QR)","T1",{"max_dimension":2000,"max_rhs":1000,"max_refinement_steps":3},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.DOMAIN.UNDERDETERMINED","E.NUMERICAL.SINGULAR","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.NUMERICAL.ILL_CONDITIONED","W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={"/A":{"policy":"densify","max_dense_elements":4000000}},ver=V410,backend=BACK_NUM("linsolve::solve"))
lsol_in=ins("linalg.system.solve",{"A":M,"b":M,"refinement":{"enum":["auto","none"],"default":"auto","x-aeoi-provenance":"convention"}},["A","b"],
 {"x-aeoi-shape-constraints":["A: [m, n]，m ≥ n","b: [m] 或 [m, k]"]},ver=V410)
lsol_out=outs("linalg.system.solve",{"x":dict(M,description="解：b 为 [m] 时是 [n]，b 为 [m, k] 时是 [n, k]"),
 "residual_norm":{"description":"‖b − A·x‖₂（每个右端项一个；b 为向量时是一个数）"},
 "method":{"enum":["lu_partial_pivoting","householder_qr"]},
 "shape":{"type":"object","description":"m、n、rhs（右端项个数）、kind（square 或 overdetermined）"},
 "refinement_steps":{"type":"integer","description":"迭代精化实际做的步数（各右端项取最大；超定为 0）"}},
 ["x","residual_norm","method","shape","refinement_steps"],ver=V410)
itp=man("interp.grid.interp1","1-D interpolation","一维插值：给定严格递增的采样点 x 与数据 y，求查询点 xq 上的值。方法 linear（缺省）、nearest、previous、next、pchip（保形三次）、spline（not-a-knot 三次样条），与 MATLAB interp1 的同名方法相同。查询点超出数据范围时缺省报错，由调用方显式选择 nan、clamp 或 extrapolate。","analysis",["interpolation","interp1","spline","pchip","table"],
 ["x 为 [n] 严格递增，n ≥ 2","y 为 [n] 或 [k, n]（每行一个通道）","xq 为 [q]，任意顺序"],
 ["散乱数据与多维插值（interp2/griddata）","平滑与拟合（数据有噪声时用拟合，不用插值）","周期样条与其他端点条件"],
 "区间定位：二分查找，x_i ≤ xq < x_{i+1}（xq = x_{n−1} 取最后一段）；xq 恰为节点时直接返回该点的 y。linear：slope·(xq − x_i) + y_i（numpy.interp 的运算顺序）。nearest：xq ≥ x_i/2 + x_{i+1}/2 时取 y_{i+1}，否则 y_i（中点归右，同 MATLAB 与 scipy nearest-up）。previous/next：y_i / y_{i+1}。pchip：Fritsch–Butland 加权调和平均斜率，端点用保形三点公式（Moler, Numerical Computing with MATLAB §3.6）。spline：not-a-knot 端点条件的斜率方程组（三对角，LAPACK dgtsv 部分选主元；n = 3 为过三点的抛物线，n = 2 为直线）。三次段按 scipy PPoly 求值 ((c0·d + c1)·d + c2)·d + c3。范围外：extrapolation = error（缺省，E.DOMAIN.EXTRAPOLATION_REQUIRED）/ nan / clamp（端点值）/ extrapolate（linear 与三次方法延长端点那一段；nearest/previous/next 取端点值）",
 [{"type":"paper","cite":"F. N. Fritsch, J. Butland, A method for constructing local monotone piecewise cubic interpolants, SIAM J. Sci. Stat. Comput. 5(2), 1984","doi":"10.1137/0905021"},
  {"type":"textbook","cite":"C. de Boor, A Practical Guide to Splines, rev. ed., Springer 2001, Ch. IV（not-a-knot 端点条件）"},
  {"type":"textbook","cite":"C. Moler, Numerical Computing with MATLAB, SIAM 2004, §3（pchip、spline）"}],
 "interp1::eval (piecewise linear / cubic Hermite / not-a-knot spline)","T1",{"max_points":10000000,"max_output_values":10000000},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.GRID","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.DOMAIN.EXTRAPOLATION_REQUIRED","E.NUMERICAL.SINGULAR","E.RESOURCE.OUTPUT_TOO_LARGE","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.ACCURACY.EXTRAPOLATED"],sparse={},ver=V410,backend=BACK_NUM("interp1::eval"))
itp_in=ins("interp.grid.interp1",{"x":M,"y":M,"xq":M,
 "method":{"enum":["linear","nearest","previous","next","pchip","spline"],"default":"linear","x-aeoi-provenance":"convention"},
 "extrapolation":{"enum":["error","nan","clamp","extrapolate"],"default":"error","x-aeoi-provenance":"convention"}},["x","y","xq"],
 {"x-aeoi-shape-constraints":["x: [n] 严格递增","y: [n] 或 [k, n]","xq: [q]"]},ver=V410)
itp_out=outs("interp.grid.interp1",{"yq":dict(M,description="插值结果：y 为 [n] 时 [q]，y 为 [k, n] 时 [k, q]；extrapolation = nan 时范围外为 NaN"),
 "method":{"enum":["linear","nearest","previous","next","pchip","spline"]},"extrapolation":{"enum":["error","nan","clamp","extrapolate"]},
 "out_of_range_count":{"type":"integer","description":"落在 [x_0, x_{n−1}] 之外的查询点个数"}},
 ["yq","method","extrapolation","out_of_range_count"],ver=V410)
OUTSEL={"type":"object","additionalProperties":False,"properties":{"return_samples":{"enum":["all","decimated","none"],"default":"all"},"max_samples":{"type":"integer","minimum":2,"default":10001}}}
lsim_in=ins("control.lti.lsim",{"system":LTI,"u":M,
 "time":{"type":"object","additionalProperties":False,"required":["dt","unit"],"properties":{"dt":{"type":"number","exclusiveMinimum":0},"t0":{"type":"number","default":0},"unit":{"const":"s"},
   "n":{"type":"integer","minimum":1,"description":"采样点数 nt（省略 u 时必填其一；u 给定时若给出须等于 u 的长度）"},"t_final":{"type":"number","description":"终止时刻（s）；nt = floor((t_final−t0)/dt + 1e-9)+1；与 n 互斥，u 给定时若给出须与 nt 一致"}}},
 "interpolation":{"enum":["foh","zoh"],"default":"foh","x-aeoi-provenance":"convention"},
 "x0":M,"return_states":{"type":"boolean","default":False},"output":OUTSEL},["system","time"],
 {"x-aeoi-shape-constraints":["u: [nu, nt]（nu = 1 时也可 [nt]）；省略 u = 零输入（initial），此时必须给 x0","x0: [n]，只用于 ss","time.n / time.t_final 互斥；省略 u 时至少给一个"]},ver=V45)
lsim_out=outs("control.lti.lsim",{"t":{"oneOf":[{"type":"null"},Q]},"y":{"oneOf":[{"type":"null"},dict(Q,description="shape [ny, nt]")]},
 "x":{"oneOf":[{"type":"null"},dict(M,description="[n, nt]，return_states = true 时给出；坐标由 realization 定义")]},
 "n_grid_points":{"type":"integer"},"interpolation":{"enum":["foh","zoh","none"],"description":"实际使用的插值；离散系统为 none"},
 "realization":{"type":"string","description":"状态坐标所属的实现：given ss，或 tf/zpk 的可控标准型"}},
 ["t","y","x","n_grid_points","interpolation","realization"],ver=V45)
B3={"control.lti.series":(series,series_in,series_out),"control.lti.parallel":(par,par_in,par_out),"control.lti.feedback":(fb,fb_in,fb_out),
 "control.design.pid":(pid,pid_in,pid_out),"control.lti.stepinfo":(si,si_in,si_out),"control.lti.pade":(pade,pade_in,pade_out),
 "control.analysis.loopsens":(ls,ls_in,ls_out),"control.lti.lsim":(lsim,lsim_in,lsim_out),"control.design.pidtune":(pt,pt_in,pt_out),"signal.spectral.fft":(fft,fft_in,fft_out),"ode.ivp.solve":(ode,ode_in,ode_out),"linalg.system.solve":(lsol,lsol_in,lsol_out),"interp.grid.interp1":(itp,itp_in,itp_out)}
_ws=[]
for _m in (series,fb,mg,si):
    _ws+= [w for w in _m["warnings"] if w not in _ws]
ls["warnings"]=_ws+["W.DOMAIN.ANALYSIS_SKIPPED"]
# v0.4 rule L-1: every top-level input property carries a description (meaning, shape, unit, enum values)
# so that function-calling consumers — which drop unknown keywords such as x-aeoi-shape-constraints —
# still see it. DESC wins over a shorter inline description (the inline c2d.ts text lacked the ask-the-user rule).
SYS_D="被分析的 LTI 系统：tf（num/den 按降幂）、ss（A/B/C/D 稠密矩阵，row-major）或 zpk；ts=0 连续，ts>0 为离散采样周期（s）。上一个工具返回了 result.system 时，把那个 JSON 对象原样放在这里，不要手抄或改写系数（spec K-6）"
LQR_D={"A":"状态矩阵 A，[n,n]","B":"输入矩阵 B，[n,m]（单输入时为列向量 [n,1]）","Q":"状态权重 Q，[n,n]，对称半正定","R":"输入权重 R，[m,m]，对称正定（标量写成 [1,1]）","N":"交叉权重 N，[n,m]，缺省为 0"}
DESC={
 "control.lti.bode":{"system":SYS_D,"frequency":"频率网格：explicit（values 严格递增）或 logspace（min..max 共 n 点，对数均匀）；unit 为 rad/s 或 Hz，必须与用户给出的单位一致（ω = 2π·f）","phase":"相位展开与分支选择（可省略）"},
 "control.lti.step":{"system":SYS_D,"time":"时间网格：uniform（t_final、dt，单位 s）或 auto（由算子按系统时间常数选择）；离散系统要求 dt = ts","step_info":"阶跃指标（上升时间、调节时间、超调等）；enabled=true 时计算","output":"返回的采样点：all / decimated（最多 max_samples 点）/ none"},
 "control.lti.impulse":{"system":SYS_D,"time":"时间网格：uniform（t_final、dt，单位 s）或 auto；离散系统要求 dt = ts","output":"返回的采样点：all / decimated（最多 max_samples 点）/ none","discrete_scaling":"离散冲激的幅值约定：unit_area（幅值 1/ts，与连续冲激面积一致，默认）或 unit_pulse（幅值 1，即 Kronecker δ）；连续系统忽略"},
 "control.design.lqr":dict(LQR_D),
 "control.design.dlqr":dict(LQR_D,A="离散状态矩阵 A（x[k+1] = A x[k] + B u[k]），[n,n]"),
 "control.design.place":{"A":"状态矩阵 A，[n,n]","B":"输入矩阵 B，[n,m]","max_sweeps":"多输入 KNV 迭代的最大扫描次数（可省略）"},
 "control.math.lyap":{"A":"系数矩阵 A，[n,n]","Q":"右端矩阵 Q，[n,n]。可以不对称：按原样求解，不对称化（10.10）。Q 对称时解 X 也对称","type":"continuous：A X + X Aᵀ + Q = 0；discrete：A X Aᵀ − X + Q = 0"},
 "control.lti.convert":{"system":SYS_D,"to":"目标表示：tf（传递函数）、ss（状态空间，可控标准型）、zpk（零极点增益，仅 SISO）"},
 "control.lti.poles_zeros":{"system":SYS_D,"dcgain":"是否计算直流增益（连续 s=0，离散 z=1），默认 true"},
 "control.analysis.ctrb_obsv":{"system":SYS_D+"。判断可控性只需 A、B：用户没给 C、D 时用 kind=\"ss\"，C = {dtype:\"f64\", shape:[1,n], data:[0,…,0]}、D = {dtype:\"f64\", shape:[1,m], data:[0,…,0]}（不影响可控性结果，回答时只报告可控性）；判断可观性只需 A、C：没给 B、D 时 B 取 shape [n,1] 全零","gramians":"是否额外计算可控/可观 Gramian（要求系统稳定），默认 false"},
 "control.analysis.margin":{"system":"开环 SISO 系统 L(s) = 控制器·对象（·传感器），按单位负反馈解释；tf/ss/zpk，ts>0 为离散。不要传闭环 T（control_lti_feedback 的结果）；有对象和控制器时可直接用 control_analysis_loopsens，或把 control_lti_series(controller, plant) 返回的 result.system 原样放在这里"},
 "control.lti.c2d":{"system":"待离散化的连续系统（ts 必须为 0）","ts":"采样周期 T（单位 s，> 0）。必须是用户在对话中明确给出的数值；用户没给时不要调用本工具，先询问用户，绝不假设 0.1、0.01 等常用值","method":"离散化方法：zoh（零阶保持，默认）、foh（一阶保持/三角保持）、tustin（双线性，可配合 prewarp_frequency）","output_kind":"输出表示：same（与输入相同，默认）、tf、ss、zpk"},
 "control.lti.series":{"controller":"具名角色：控制器 C（例如 control_design_pid 返回的 result.system，原样粘贴）。与 plant 一起给出，结果是开环 L = plant·controller","plant":"具名角色：被控对象 G。与 controller 一起给出。不要和 sys1/sys2 混用","sys1":"位置参数（不推荐）：前向第一个系统（输出接到 sys2）。tf 系数降幂；ss 为 row-major。ts 必须与 sys2 相同","sys2":"位置参数：第二个系统。结果是 sys2·sys1，不是 sys1·sys2","output_kind":"same（默认：SISO tf/zpk 用多项式，否则 ss 块公式）、tf 或 ss","lineage":"可选。上游调用的 receipt.fingerprint.request。只回显，不核验；没有就不要编"},
 "control.lti.parallel":{"sys1":"并联支路 1，与 sys2 输入数、输出数都相同","sys2":"并联支路 2。结果是 sys1+sys2","output_kind":"same（默认）、tf 或 ss","lineage":"可选。上游 receipt.fingerprint.request，只回显，不核验"},
 "control.lti.feedback":{"plant":"具名角色：被控对象 G（必填，用具名写法时）。结果是闭环 T = G·C/(1 + H·G·C)","controller":"具名角色：控制器 C，在前向通路（e → C → G）。省略表示 C = 1。不要把控制器放到 sensor","sensor":"具名角色：反馈通路 H（传感器/测量动态）。省略表示单位反馈 H = 1。控制器不是 sensor","sys1":"位置参数（不推荐）：前向通道。省略 sys2 时必须是方的（单位反馈）","sys2":"位置参数：反馈通道。省略表示单位增益 D=I。负反馈是默认，不是把 sys2 写成负号","sign":"反馈符号，只能是 -1（负反馈，默认，规范定义）或 +1（正反馈）。这是定义默认值，不是测量值，不需要引用用户原话","output_kind":"same（默认）、tf 或 ss","lineage":"可选。上游 receipt.fingerprint.request，只回显，不核验"},
 "control.design.pid":{"form":"parallel（默认）：C=Kp+Ki/s+Kd·s/(Tf·s+1)。standard：C=Kp·(1+1/(Ti·s)+Td·s/(Tf·s+1))。这是定义默认值","Kp":"比例增益。设计参数，没有默认值；由调用方给定，不需要在用户原话里逐字出现，但不得在用户和题目都没给时擅自假设","Ki":"只用于 form=parallel：积分增益，默认 0（该项不出现）。standard 形式不要出现 Ki","Kd":"只用于 form=parallel：微分增益，默认 0。Tf=0 且 Kd≠0 时结果 improper。standard 形式不要出现 Kd","Ti":"只用于 form=standard：积分时间（秒），必须 > 0。没有积分就省略 Ti，不要写 Ti=0；parallel 形式不要出现 Ti","Td":"只用于 form=standard：微分时间（秒），默认 0。parallel 形式不要出现 Td","Tf":"微分滤波时间常数（秒），默认 0（不加滤波）。有微分项时 Tf=0 得到理想微分","output_kind":"tf（默认）或 ss。improper 时 ss 会报错","lineage":"可选。上游 receipt 指纹，只回显"},
 "control.lti.stepinfo":{"system":SYS_D,"time":"时间网格，与 step 相同：uniform（t_final、dt，单位 s）或 auto。指标相对这个网格定义","rise_time_limits":"上升时间的低/高阈值，默认 [0.1, 0.9]（10% 到 90%）。这是指标定义，不是对象的物理参数；省略即用默认，不必询问","settling_threshold":"调节带半宽，默认 0.02（2%）。定义默认值，省略即用默认"},
 "ode.ivp.solve":{"states":"状态名列表，如 [\"x\", \"v\"]。顺序决定 y 的行序；表达式里按名字引用，不用下标","rhs":"右端表达式列表，与 states 一一对应：第 i 个是 d(states[i])/dt，如 [\"v\", \"-k*x - c*v\"]。可用 t、状态名、参数名、常数 pi、+ − * / ^（右结合，-x^2 = -(x^2)）与函数 sin cos tan asin acos atan atan2 sinh cosh tanh exp log log10 sqrt abs min max hypot sign","params":"参数名到数值，如 {\"k\": 4, \"c\": 0.5}；名字不能与状态名重复","initial":"初值，键为状态名，如 {\"x\": 1, \"v\": 0}；每个状态都要给","t_span":"[t0, tf]；tf < t0 时反向积分","t_eval":"输出时刻（在区间内、沿积分方向单调）。不给时用 n_out 个等距点","n_out":"不给 t_eval 时的输出点数，默认 101（含两端）。与 t_eval 二选一","rtol":"相对容差，默认 1e-3（与 MATLAB ode45、scipy 相同）。要更准就调小，如 1e-8","atol":"绝对容差，默认 1e-6","max_step":"最大步长（可选）","first_step":"初始步长（可选；不给时自动选择）"},
 "linalg.system.solve":{"A":"系数矩阵 [m, n]，row-major（MATLAB 是 column-major，先转置再展平）；m ≥ n。大矩阵可用 b64 或 ref 编码","b":"右端项：[m]（一个）或 [m, k]（k 个，每列一个）","refinement":"auto（缺省：用补偿残差做至多 3 步迭代精化）或 none（只做一次 LU 求解，与 MATLAB 的 A\\b 相同）。只影响方阵"},
 "calculus.quadrature.integral":{"expression":"被积函数 f(x)，3.15 表达式","variable":"积分变量名（缺省 x）","params":"参数名 → 数值","limits":"[a, b]，可以是 \"Inf\" / \"-Inf\"；a > b 时结果取负","rel_tol":"相对容差（缺省 1e-10；MATLAB 是 1e-6）","abs_tol":"绝对容差（缺省 1e-12）"},
 "calculus.quadrature.trapz":{"y":"数据 [n]，或 [k, n]（每行一个通道）","x":"每个数据点的位置 [n]（与 dx 二选一）","dx":"等间距步长（与 x 二选一；带单位意义，不要猜 1）","cumulative":"true 时同时返回部分和（= cumtrapz）"},
 "optim.linear.linprog":{"c":"目标系数 [n]（求最小；求最大时取负）","A":"不等式约束矩阵，每行一个约束 A·x ≤ b","b":"不等式右端","Aeq":"等式约束矩阵","beq":"等式右端","lb":"下界 [n]，无界写 \"-Inf\"；缺省全部无下界（同 MATLAB，scipy 缺省是 0）","ub":"上界 [n]，无界写 \"Inf\""},
 "optim.local.fmincon":{"unknowns":"未知量名","objective":"目标 f(x)，3.15 表达式，求最小","params":"参数名 → 数值","x0":"初值（由用户给出；不同初值可能得到不同的局部最优）","nonlinear_ineq":"非线性不等式约束 g_i(x) ≤ 0 的左端表达式","nonlinear_eq":"非线性等式约束 h_j(x) = 0 的左端表达式","A":"线性不等式 A·x ≤ b","b":"线性不等式右端","Aeq":"线性等式 Aeq·x = beq","beq":"线性等式右端","lb":"下界，无界写 \"-Inf\"","ub":"上界，无界写 \"Inf\"","optimality_tolerance":"相对 KKT 驻定与互补残差的容差（缺省 1e-8）","constraint_tolerance":"约束违反的容差（缺省 1e-8）"},
 "optim.local.fminsearch":{"unknowns":"未知量名","objective":"目标 f(x)，3.15 表达式，可以不光滑","params":"参数名 → 数值","x0":"初值","tol_x":"单纯形直径容差（缺省 1e-4，同 MATLAB）","tol_fun":"函数值极差容差（缺省 1e-4，同 MATLAB）","max_iterations":"迭代上限（缺省 200·n，同 MATLAB）"},
 "nonlinear.root.fzero":{"expression":"f(x)，3.15 表达式语言；求 f = 0","variable":"自变量名（缺省 x）","params":"参数名 → 数值","bracket":"变号区间 [a, b]，a < b，f(a)·f(b) ≤ 0（推荐）","x0":"初值（没有区间时用；算子向外搜索变号区间，找到的根不一定是想要的那个）","xtol":"附加的绝对容差（缺省 0：算到区间半宽 ≤ 2ε|x|）"},
 "nonlinear.system.fsolve":{"unknowns":"未知量名列表","equations":"方程 F_i = 0 的左端表达式，个数等于未知量个数","params":"参数名 → 数值","x0":"初值，按 unknowns 的顺序（由用户给出；不同初值可能收敛到不同的解）"},
 "signal.design.butter":{"order":"阶数 n（由用户决定，不要代填）","type":"low、high、bandpass、bandstop；省略时一个截止频率为 low、两个为 bandpass","domain":"digital（缺省）或 analog","cutoff_hz":"截止频率（Hz），即 −3 dB 点（|H|² = 1/2，与 BW-5 edge_gain 一致）：一个数，或带通/带阻的 [下限, 上限]；数字滤波器必须同时给 sample_rate_hz。若设计要求某频率处衰减小于 3 dB，该频率不是截止频率，应把截止点放在通带内侧","cutoff_normalized":"数字滤波器的归一化截止频率（= MATLAB 的 Wn），同样是 −3 dB 点（|H|² = 1/2）：0 < Wn < 1，1 = Nyquist（采样率的一半），不是 rad/sample，也不是相对采样率","cutoff_rad_s":"模拟滤波器的截止频率（rad/s），即 −3 dB 点（|H|² = 1/2）","sample_rate_hz":"采样率（Hz），与 cutoff_hz 一起用"},
 "signal.filter.filter":{"x":"输入信号 [n]，或 [k, n]（每行一个通道）","b":"分子系数，z⁻¹ 升幂（同 MATLAB filter）","a":"分母系数，z⁻¹ 升幂，a[0] ≠ 0","sos":"二阶节 [L, 6]，每行 [b0 b1 b2 a0 a1 a2]（高阶滤波器优先用它）","zi":"初始状态（可选）：b/a 为 max(len(a), len(b)) − 1 个数；sos 为 [L, 2]；多通道可给 [k, …]"},
 "fit.poly.polyfit":{"x":"自变量 [n]","y":"观测值 [n]，与 x 一一对应","degree":"多项式次数 d（模型选择，由用户决定；不要代填）","scaling":"none（缺省：对 x 本身拟合）或 center_scale（对 (x − mean)/std 拟合，mu 随结果返回；x 远离 0 或跨度大时可显著改善条件数，但系数含义改变，须用户确认）"},
 "linalg.decomp.eig":{"A":"实方阵 [n, n]，row-major（MATLAB 是 column-major，先转置再展平；对称矩阵不受影响）","structure":"auto（缺省：A 与 Aᵀ 逐位相等时用对称算法）或 general（总用一般算法，结果为 c128）","vectors":"是否返回特征向量（缺省 true）"},
 "linalg.decomp.svd":{"A":"实矩阵 [m, n]，row-major","mode":"values（只要奇异值）、thin（缺省，= MATLAB svd(A, \"econ\")）或 full（方阵 U、V）"},
 "interp.grid.interp1":{"x":"采样点 [n]，严格递增","y":"采样值：[n]，或 [k, n]（k 个通道，每行一个；MATLAB 习惯按列存，要转置）","xq":"查询点 [q]，任意顺序","method":"linear（缺省）、nearest（中点归右）、previous、next、pchip（保形三次，不过冲）、spline（not-a-knot 三次样条，可能过冲）","extrapolation":"查询点超出 [x 的最小值, 最大值] 时：error（缺省，报错并给出可选补丁）、nan（标成缺失）、clamp（取端点值）、extrapolate（延长端点那一段）。不确定时问用户"},
 "signal.spectral.fft":{"x":"要变换的序列：f64 或 c128，形状 [n] 或 [m, n]（m 个通道，沿最后一维变换，与 lsim 的 [nu, nt] 相同）。长数据可用 b64 或 ref 编码","n":"变换长度。缺省为 x 最后一维的长度；更短则截断，更长则在末尾补零（= MATLAB fft(x, n)）","direction":"forward（缺省）或 inverse","normalization":"backward（缺省：正变换不缩放、逆变换乘 1/n，与 MATLAB、numpy 相同）、ortho（两个方向都乘 1/√n）或 forward（正变换乘 1/n）","sides":"two（缺省，全部 n 个频点）或 one（只返回 0..fs/2，仅用于实数输入的正变换）","sample_rate_hz":"采样率（Hz）。给出时 frequency 以 Hz 为单位，否则以 cycles/sample 为单位"},
 "control.design.pidtune":{"plant":"被控对象 G（SISO、连续、proper）。上一个工具返回了系统就原样粘贴 result.system","type":"PI 或 PID。必填：控制器类型是设计决定，不由算子选","wc_rad_s":"目标增益穿越频率 ωc（rad/s）。必填，由用户或题目给出，算子不猜；不知道就问用户期望的响应速度（ωc 约为闭环带宽）","phase_margin_deg":"目标相位裕度（度），默认 60。定义默认值，省略即可","ti_td_ratio":"只用于 PID：Ti/Td 比，默认 4（Åström–Hägglund）。PI 不要给","derivative_filter_n":"只用于 PID：微分滤波 Tf = Td/N 的 N，默认 10。PI 不要给","lineage":"可选。上游 receipt.fingerprint.request，只回显"},
 "control.lti.lsim":{"system":SYS_D,"u":"输入采样，形状 [nu, nt]：第 i 行是第 i 个输入通道，第 k 列是 t_k = t0 + k·dt 时刻的值。SISO 可给一维 [nt]。长数据可用 b64 或 ref 编码（3.6）。可选：省略 u 且给 x0 表示零输入的初始状态响应（= MATLAB initial）；此时 time 必须给 n 或 t_final","time":"均匀网格：dt（s，> 0），t0（起始时刻，缺省 0），unit 固定 s。离散系统 dt 必须等于 ts。非均匀时间戳先重采样。可选 n（采样点数）或 t_final（终止时刻）：省略 u 时必填其一（initial 没有 u 可以推出 nt）；u 给定时若给出须与 u 的长度一致；n 与 t_final 互斥","interpolation":"采样之间的输入怎么解释：foh 线性（缺省，与 scipy lsim、python-control 相同），zoh 保持到下一个采样。离散系统不要给；零输入时 foh/zoh 对结果相同，仍按给出的值回显（缺省 foh）","x0":"初始状态 [n]，缺省 0。只用于 kind = ss：tf/zpk 没有状态坐标，要给初始状态先用 control_lti_convert 转成 ss。省略 u 时必须给 x0（initial）","return_states":"true 时同时返回状态轨迹 x [n, nt]，缺省 false","output":"返回的采样点：all / decimated（最多 max_samples 点）/ none"},
 "control.analysis.loopsens":{"plant":"被控对象 G（SISO）。上一个工具返回了系统（例如 control_lti_pade 与对象串联的结果、control_lti_convert 的结果）就原样粘贴 result.system","controller":"控制器 C，在前向通路。省略 = 1（只看对象本身的单位负反馈）。PID 用 control_design_pid 的 result.system 原样粘贴","sensor":"反馈通路 H（测量动态）。省略 = 单位反馈。不要把控制器放在这里","time":"可选。给出时返回闭环 T 的阶跃指标（step_metrics）：uniform（t_final、dt，单位 s）或 auto。不给则 step_metrics 为 null","rise_time_limits":"阶跃上升时间阈值，默认 [0.1, 0.9]。定义默认值，省略即可","settling_threshold":"调节带半宽，默认 0.02（2%）。定义默认值，省略即可","bandwidth_drop_db":"闭环带宽的下降量（dB，负数），默认 -3。定义默认值，省略即可","lineage":"可选。上游 receipt.fingerprint.request，只回显"},
 "control.lti.pade":{"delay":"纯时滞 θ（秒），必须 > 0。没有默认值。用户没给、题目也算不出时先询问，不得假设 0.1 或 1。这不是采样周期那种必须逐字引用的测量值：由 t1、t2 算出的 θ 可以填在这里","order":"对角 Padé 阶次 N（1 到 20）。没有默认值，不得假设 N=1。题目没指定时先询问；设计评测的提示若写明了用哪个 N，按提示填写","lineage":"可选。上游 receipt 指纹，只回显"},
}
# ---- v0.4.11: fit.poly.polyfit, linalg.decomp.eig, linalg.decomp.svd
V411="0.4.0"
pfit=man("fit.poly.polyfit","Polynomial least-squares fit","最小二乘多项式拟合：求 d 次多项式 p（系数从最高次到常数项，与 MATLAB polyfit、numpy.polyfit 相同）使 ‖V·p − y‖₂ 最小。Householder QR 求解；结果带每个系数的标准误差、残差范数、自由度、条件数估计与后向误差。病态时照原样拟合并警告，建议（须用户确认）改用中心化缩放 scaling = center_scale（= MATLAB 的 [p, S, mu]）。","analysis",["fit","polynomial","polyfit","regression","least-squares"],
 ["x、y 为等长的 [n] 实数向量","degree（次数 d）由调用方给出","x 至少有 d + 1 个不同的值"],
 ["加权拟合与约束拟合（0.4.0 未支持）","非多项式模型（lsqcurvefit）","外推：拟合多项式在数据范围外通常没有意义"],
 "Vandermonde 矩阵 V[i][j] = t_i^(d−j)（逐列连乘，同 MATLAB polyfit），t = x（scaling = none，缺省）或 t = (x − mean)/std（scaling = center_scale，std 为样本标准差，mean、std 用补偿求和）。Householder QR（与 linalg.system.solve 相同），p = R⁻¹·(Qᵀy)，再用修正半正规方程做至多 3 步精化（δ = R⁻¹R⁻ᵀ·(Vᵀr)，Vᵀr 用补偿算术）。秩判定与条件数都在列缩放后的 R·D⁻¹ 上（D 为 V 的列 2-范数，与 x 的单位无关）：|r_jj| ≤ max(m, n)·u·max|r_ii| 报 E.NUMERICAL.SINGULAR；κ₁ 用 Hager–Higham 估计，> 1e10 时 W.NUMERICAL.ILL_CONDITIONED。标准误差 sqrt(diag((RᵀR)⁻¹))·‖r‖₂/sqrt(n − d − 1)。后向误差 ‖Vsᵀr‖₂ / (‖Vs‖_F·(‖r‖₂ + ‖Vs‖_F‖D·p‖₂))（Vs = V·D⁻¹），残差用补偿算术",
 [{"type":"textbook","cite":"N. J. Higham, Accuracy and Stability of Numerical Algorithms, 2nd ed., SIAM 2002, §19–20（QR 与最小二乘）、§22（Vandermonde 系统）"},
  {"type":"textbook","cite":"G. H. Golub, C. F. Van Loan, Matrix Computations, 4th ed., JHU Press 2013, §5.3（最小二乘的敏感性）"}],
 "polyfit::fit (Vandermonde + Householder QR)","T1",{"max_degree":30,"max_points":1000000},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.RANGE","E.VALIDATION.OPTION_CONFLICT","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.DOMAIN.UNDERDETERMINED","E.NUMERICAL.SINGULAR","E.NUMERICAL.NON_FINITE_EVALUATION","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.NUMERICAL.ILL_CONDITIONED"],sparse={},ver=V411,backend=BACK_NUM("polyfit::fit"))
pfit_in=ins("fit.poly.polyfit",{"x":M,"y":M,"degree":{"type":"integer","minimum":0,"description":"多项式次数 d","x-aeoi-provenance":"supplied"},
 "scaling":{"enum":["none","center_scale"],"default":"none","x-aeoi-provenance":"convention"}},["x","y","degree"],
 {"x-aeoi-shape-constraints":["x: [n]","y: [n]"]},ver=V411)
pfit_out=outs("fit.poly.polyfit",{"p":dict(M,description="系数 [d + 1]，最高次在前；scaling = center_scale 时是对 t = (x − mu[0])/mu[1] 的多项式"),
 "degree":{"type":"integer"},"scaling":{"enum":["none","center_scale"]},
 "mu":{"description":"scaling = center_scale 时为 [mean(x), std(x)]（样本标准差），否则 null"},
 "residual_norm":{"type":"number","description":"‖y − V·p‖₂"},"dof":{"type":"integer","description":"自由度 n − d − 1"},
 "std_errors":{"description":"每个系数的标准误差 [d + 1]（假设误差独立同分布）；dof = 0 时为 null"}},
 ["p","degree","scaling","mu","residual_norm","dof","std_errors"],ver=V411)
eigm=man("linalg.decomp.eig","Eigenvalues and eigenvectors","实方阵的特征值与特征向量（= MATLAB eig(A) / [V, D] = eig(A)）。A 精确对称时用对称算法：实特征值升序、正交特征向量；否则用一般算法：复特征值按实部升序、共轭对相邻（虚部为正的在前）。特征向量 2-范数为 1，最大模分量为正实数。结果带每个特征对的残差、特征值条件数与误差估计；可能亏损（重特征值）时警告。","analysis",["linalg","eigenvalues","eig","spectral"],
 ["A 为 [n, n] 实数方阵"],["广义特征值问题 eig(A, B)（0.4.0 未支持）","复数矩阵","大型稀疏矩阵的部分特征值（eigs）"],
 "structure = auto（缺省）：A 与 Aᵀ 逐位相等时用对称算法（循环双边 Jacobi：|a_pq| > ε·sqrt(|a_pp·a_qq|) 时旋转，至多 60 轮扫描），否则用一般算法：实 Schur 分解（aeoi-core kernels::schur：Householder 化为 Hessenberg 形，Francis 双位移 QR，实特征值的 2×2 块按 LAPACK dlanv2 标准化；不收敛时做确定性相似变换后重试）→ 复 Schur 形（rsf2csf，Givens 消去 2×2 块）→ 上三角回代求特征向量（小除数按 LAPACK ztrevc 抬到 max(u·|λ|, 最小正规数)），共轭对的第二个向量取第一个的共轭；左特征向量同法求得，特征值条件数 1/|yᴴx|。排序：对称升序；一般按 (实部, |虚部|) 升序，共轭对虚部为正的在前。规一化：‖v‖₂ = 1，最大模分量（并列取下标最小）为正实数。",
 [{"type":"textbook","cite":"G. H. Golub, C. F. Van Loan, Matrix Computations, 4th ed., JHU Press 2013, §7.5（QR 算法）、§7.6（特征向量）、§8.3（对称 QR）"},
  {"type":"textbook","cite":"J. W. Demmel, Applied Numerical Linear Algebra, SIAM 1997, §4.3、§5.2（扰动理论）"},
  {"type":"textbook","cite":"E. Anderson et al., LAPACK Users' Guide, 3rd ed., SIAM 1999, §4.8（特征问题的误差界）"}],
 "eig::eig (symmetric Jacobi / real Schur + complex triangular back-substitution)","T2",{"max_dimension":500},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.NUMERICAL.NO_CONVERGENCE","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.NUMERICAL.ILL_CONDITIONED","W.PERFORMANCE.SPARSE_DENSIFIED"],sparse={"/A":{"policy":"densify","max_dense_elements":250000}},ver=V411,backend=BACK_NUM("eig::eig"))
eig_in=ins("linalg.decomp.eig",{"A":M,"structure":{"enum":["auto","general"],"default":"auto","x-aeoi-provenance":"convention"},
 "vectors":{"type":"boolean","default":True,"x-aeoi-provenance":"convention"}},["A"],{"x-aeoi-shape-constraints":["A: [n, n]"]},ver=V411)
eig_out=outs("linalg.decomp.eig",{"values":dict(M,description="特征值 [n]：对称算法为 f64（升序），一般算法为 c128（实部升序，共轭对相邻、虚部为正的在前）"),
 "vectors":{"description":"特征向量 [n, n]，第 k 列对应 values[k]（f64 或 c128，与 values 一致）；vectors = false 时为 null"},
 "structure":{"enum":["symmetric","general"],"description":"实际所用的算法"},
 "ordering":{"type":"string","description":"排序规则（回显）"}},["values","vectors","structure","ordering"],ver=V411)
svdm=man("linalg.decomp.svd","Singular value decomposition","实矩阵的奇异值分解 A = U·diag(s)·Vᵀ（= MATLAB svd）。mode = values 只返回奇异值，thin（缺省，= svd(A, \"econ\")）返回 [m, p] 与 [n, p] 的 U、V（p = min(m, n)），full 返回方阵 U、V。奇异值降序；每对奇异向量的符号规定为 u_k 的最大模分量为正。结果带数值秩（容差 max(m, n)·eps(s_max)，eps(x) 为 x 处的浮点间距，同 MATLAB rank）、2-范数条件数、重构残差与正交性。","analysis",["linalg","svd","singular-values","rank"],
 ["A 为 [m, n] 实数矩阵"],["复数矩阵","大型稀疏矩阵的部分奇异值（svds）"],
 "单边 Jacobi（Hestenes）：对 A（m < n 时对 Aᵀ）的列做循环旋转，|g_pᵀg_q| > sqrt(m)·ε·‖g_p‖‖g_q‖ 时旋转，至多 60 轮扫描；σ_k = ‖g_k‖₂，u_k = g_k/σ_k，零奇异值的 u_k 由正交补全给出；按奇异值降序重排；full 模式用 U_thin 的 Householder QR 补全正交基（前 p 列保持 U_thin 不变）。符号：u_k 的最大模分量（并列取下标最小）为正，v_k 随之变号。数值秩：s_k > max(m, n)·eps(s_max) 的个数。检查：‖A − U·diag(s)·Vᵀ‖_F/‖A‖_F 与 ‖UᵀU − I‖、‖VᵀV − I‖ 的最大元。",
 [{"type":"textbook","cite":"G. H. Golub, C. F. Van Loan, Matrix Computations, 4th ed., JHU Press 2013, §8.6.4（单边 Jacobi）"},
  {"type":"paper","cite":"J. Demmel, K. Veselić, Jacobi's method is more accurate than QR, SIAM J. Matrix Anal. Appl. 13(4), 1992","doi":"10.1137/0613074"},
  {"type":"textbook","cite":"J. W. Demmel, Applied Numerical Linear Algebra, SIAM 1997, §5.2（奇异值的扰动）"}],
 "svd::svd (one-sided Jacobi)","T1",{"max_dimension":500},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.NUMERICAL.NO_CONVERGENCE","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.PERFORMANCE.SPARSE_DENSIFIED"],sparse={"/A":{"policy":"densify","max_dense_elements":250000}},ver=V411,backend=BACK_NUM("svd::svd"))
svd_in=ins("linalg.decomp.svd",{"A":M,"mode":{"enum":["values","thin","full"],"default":"thin","x-aeoi-provenance":"convention"}},["A"],{"x-aeoi-shape-constraints":["A: [m, n]"]},ver=V411)
svd_out=outs("linalg.decomp.svd",{"s":dict(M,description="奇异值 [p]，降序，p = min(m, n)"),
 "U":{"description":"左奇异向量：thin [m, p]，full [m, m]；mode = values 时为 null"},
 "V":{"description":"右奇异向量（不是 Vᵀ，同 MATLAB）：thin [n, p]，full [n, n]；mode = values 时为 null"},
 "mode":{"enum":["values","thin","full"]},"rank":{"type":"integer","description":"数值秩：s_k > rank_tol 的个数"},
 "rank_tol":{"type":"number","description":"max(m, n)·eps(s_max)（eps(x) 为 x 处的浮点间距；同 MATLAB rank）"},
 "cond2":{"description":"s_max / s_min（s_min = 0 时为 \"Inf\"）"}},["s","U","V","mode","rank","rank_tol","cond2"],ver=V411)
B3.update({"fit.poly.polyfit":(pfit,pfit_in,pfit_out),"linalg.decomp.eig":(eigm,eig_in,eig_out),"linalg.decomp.svd":(svdm,svd_in,svd_out)})
# ---- v0.4.12: signal.design.butter, signal.filter.filter
V412="0.4.0"
CUT={"oneOf":[{"type":"number","exclusiveMinimum":0},{"type":"array","items":{"type":"number","exclusiveMinimum":0},"minItems":2,"maxItems":2}],"x-aeoi-provenance":"user"}
bw_=man("signal.design.butter","Butterworth filter design","设计巴特沃斯滤波器（= MATLAB butter）：低通、高通、带通、带阻；数字（缺省，双线性变换并预畸变）或模拟。结果同时给出零极点 z/p/k、二阶节 sos（数字滤波器的推荐形式）和多项式 b/a（高阶时可能失去精度，会警告）。截止频率必须显式给出，且都是 −3 dB 点（|H| = 1/√2，与 BW-5 edge_gain 一致）：数字滤波器用 cutoff_hz + sample_rate_hz，或 cutoff_normalized（= MATLAB 的 Wn，1 = Nyquist）；模拟滤波器用 cutoff_rad_s 或 cutoff_hz。若设计要求某频率处衰减小于 3 dB，该频率不是截止频率，应把截止点放在通带内侧。","design",["signal","filter","butterworth","iir","butter"],
 ["order（阶数）与截止频率由调用方给出","数字：0 < 截止频率 < Nyquist","带通/带阻：[下限, 上限]，下限 < 上限"],
 ["其他原型（切比雪夫、椭圆、贝塞尔：以后的算子）","FIR 设计","按指标自动选阶（buttord）"],
 "模拟原型 p_k = −exp(iπm/(2n))（m = −n+1, −n+3, …, n−1，同 scipy buttap），频率变换 lp2lp / lp2hp / lp2bp / lp2bs（零极点形式，scipy 约定）；数字：预畸变 w = 4·tan(π·Wn/2) 后做双线性变换（fs = 2），与 scipy.signal.butter、MATLAB butter 相同。b/a 由零极点展开（与 control.lti.convert 同一代码）；sos：极点组按离单位圆由远到近排列，各取最近的零点，增益放在第一节",
 [{"type":"textbook","cite":"A. V. Oppenheim, R. W. Schafer, Discrete-Time Signal Processing, 3rd ed., Pearson 2010, §7.2（双线性变换与巴特沃斯设计）"},
  {"type":"textbook","cite":"T. W. Parks, C. S. Burrus, Digital Filter Design, Wiley 1987, Ch. 7"}],
 "filter::butter (prototype + zpk transforms + bilinear)","T1",{"max_order":30},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.RANGE","E.VALIDATION.OPTION_CONFLICT","E.DOMAIN.ABOVE_NYQUIST","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.NUMERICAL.ILL_CONDITIONED"],sparse={},ver=V412,backend=BACK_NUM("filter::butter"))
bw_in=ins("signal.design.butter",{"order":{"type":"integer","minimum":1,"x-aeoi-provenance":"supplied"},
 "type":{"enum":["low","high","bandpass","bandstop"],"x-aeoi-provenance":"supplied"},
 "domain":{"enum":["digital","analog"],"default":"digital","x-aeoi-provenance":"convention"},
 "cutoff_hz":{**CUT,"x-aeoi-unit":"Hz"},"cutoff_normalized":CUT,"cutoff_rad_s":{**CUT,"x-aeoi-unit":"rad/s"},
 "sample_rate_hz":{"type":"number","exclusiveMinimum":0,"x-aeoi-provenance":"user","x-aeoi-unit":"Hz"}},["order"],ver=V412)
bw_out=outs("signal.design.butter",{"z":{"type":"array","description":"零点 [[re, im], …]"},"p":{"type":"array","description":"极点 [[re, im], …]"},"k":{"type":"number"},
 "sos":{"description":"二阶节 [L, 6]，每行 [b0 b1 b2 a0 a1 a2]（数字滤波器；模拟为 null）"},
 "b":{"type":"array","description":"分子系数（数字：z⁻¹ 升幂；模拟：s 降幂）"},"a":{"type":"array","description":"分母系数，a[0] = 1"},
 "system":{"description":"LtiSystem（zpk）：模拟滤波器 ts = 0；数字滤波器给了采样率时 ts = 1/fs；否则 null"},
 "type":{"enum":["low","high","bandpass","bandstop"]},"order":{"type":"integer"},"domain":{"enum":["digital","analog"]},
 "cutoff":{"type":"object","description":"回显：数字为 normalized（1 = Nyquist）与 hz（给了采样率时），模拟为 rad_s"}},
 ["z","p","k","sos","b","a","system","type","order","domain","cutoff"],ver=V412)
flt=man("signal.filter.filter","Apply a digital filter","用 IIR/FIR 数字滤波器处理信号（= MATLAB filter；sos 形式 = sosfilt）。滤波器给 b/a（z⁻¹ 升幂，a[0] ≠ 0）或二阶节 sos（推荐，数值更稳）；x 每行一个通道；可给初始状态 zi，返回末状态 zf。检查每个样本满足差分方程，极点在单位圆上或外时警告。","analysis",["signal","filter","iir","fir","lfilter","sosfilt"],
 ["x 为 [n] 或 [k, n]（每行一个通道）","b/a 或 sos 恰好给出一种","a[0] ≠ 0（sos 每节 a0 ≠ 0）"],
 ["零相位滤波（filtfilt：以后的算子）","多维滤波（filter2/conv2）"],
 "转置直接 II 型递推（同 MATLAB filter、scipy lfilter）：b、a 补齐到同长并除以 a0；sos 为各节依次的转置直接 II 型。后置条件：每个样本的差分方程残差 |Σa_i·y[n−i] − Σb_i·x[n−i]| ≤ 10·m·u·(Σ|a_i·y| + Σ|b_i·x|)，补偿算术，sos 逐节。稳定性：分母多项式的根（与 control.lti.poles_zeros 同一求根代码）",
 [{"type":"textbook","cite":"A. V. Oppenheim, R. W. Schafer, Discrete-Time Signal Processing, 3rd ed., Pearson 2010, §6.3–6.5（直接 II 型与转置结构）"}],
 "filter::lfilter / sosfilt (transposed direct form II)","T1",{"max_samples":10000000},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.VALIDATION.OPTION_CONFLICT","E.VALIDATION.ZERO_DENOMINATOR","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.DOMAIN.UNSTABLE_SYSTEM"],sparse={},ver=V412,backend=BACK_NUM("filter::lfilter"))
flt_in=ins("signal.filter.filter",{"x":M,"b":{"type":"array","items":{"type":"number"},"minItems":1},"a":{"type":"array","items":{"type":"number"},"minItems":1},"sos":M,"zi":M},["x"],
 {"x-aeoi-shape-constraints":["x: [n] 或 [k, n]","sos: [L, 6]","zi: b/a 为 [max(len) − 1]（或每通道 [k, …]）；sos 为 [L, 2]（或 [k, L, 2]）"]},ver=V412)
flt_out=outs("signal.filter.filter",{"y":dict(M,description="输出，形状同 x"),"zf":dict(M,description="末状态（形状同 zi 的约定），可作为下一段的 zi"),"form":{"enum":["ba","sos"]}},["y","zf","form"],ver=V412)
B3.update({"signal.design.butter":(bw_,bw_in,bw_out),"signal.filter.filter":(flt,flt_in,flt_out)})
# ---- v0.4.13: nonlinear.root.fzero, nonlinear.system.fsolve
V413="0.4.0"
PARAMS={"type":"object","propertyNames":{"pattern":"^[A-Za-z_][A-Za-z0-9_]*$"},"additionalProperties":{"type":"number"},"x-aeoi-provenance":"supplied"}
fz=man("nonlinear.root.fzero","Scalar root finding","求单变量方程 f(x) = 0 的根（= MATLAB fzero）：f 用 3.15 的表达式语言写。优先给变号区间 bracket = [a, b]（根被夹在区间内）；只给初值 x0 时按 MATLAB 的方式向外搜索变号区间，结果回显搜到的区间并警告它不一定是想要的根。Brent 方法（zeroin），结果带最终区间作为误差界，并检查变号点不是极点。","analysis",["root","fzero","nonlinear","equation","brent"],
 ["f 在区间上连续","bracket 两端 f 异号，或给出 x0"],["多项式全部根（roots）","方程组（nonlinear.system.fsolve）","不变号的偶重根"],
 "Brent 方法（Brent 1973 zeroin，MATLAB fzero 的算法）：逆二次插值 / 割线 / 二分，区间半宽 ≤ 2ε|x| + xtol/2 停止。只给 x0 时：dx = |x0|/50（x0 = 0 时 1/50），交替试 x0 − dx、x0 + dx，dx ×√2，直到变号（同 MATLAB）。后置条件：最终区间两端变号；|f(x)| ≤ max(|f(a₀)|, |f(b₀)|)（变号点不是极点）",
 [{"type":"textbook","cite":"R. P. Brent, Algorithms for Minimization without Derivatives, Prentice-Hall 1973, Ch. 4"},
  {"type":"textbook","cite":"G. E. Forsythe, M. A. Malcolm, C. B. Moler, Computer Methods for Mathematical Computations, Prentice-Hall 1977, §7.2（zeroin）"}],
 "roots::fzero (Brent zeroin)","T1",{"max_evaluations":5000,"max_expression_length":4096},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.RANGE","E.VALIDATION.OPTION_CONFLICT","E.VALIDATION.EXPRESSION","E.DOMAIN.NO_SIGN_CHANGE","E.NUMERICAL.NON_FINITE_EVALUATION","E.NUMERICAL.NO_CONVERGENCE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.DOMAIN.BRACKET_SEARCHED"],sparse={},ver=V413,backend=BACK_NUM("roots::fzero"))
fz_in=ins("nonlinear.root.fzero",{"expression":EXPR,"variable":dict(NAME,default="x",**{"x-aeoi-provenance":"convention"}),"params":PARAMS,
 "bracket":{"type":"array","items":{"type":"number"},"minItems":2,"maxItems":2,"x-aeoi-provenance":"supplied"},
 "x0":{"type":"number","x-aeoi-provenance":"supplied"},"xtol":{"type":"number","minimum":0,"default":0,"x-aeoi-provenance":"convention"}},["expression"],ver=V413)
fz_out=outs("nonlinear.root.fzero",{"x":{"type":["number","string"]},"fx":{"type":["number","string"]},
 "bracket":{"type":"object","description":"initial（给定或搜到的区间）、source（given / searched_from_x0）、final（夹住根的最终区间）"},
 "iterations":{"type":"integer"},"evaluations":{"type":"integer"}},["x","fx","bracket","iterations","evaluations"],ver=V413)
fs=man("nonlinear.system.fsolve","Solve a system of nonlinear equations","解 n 个方程 n 个未知量的非线性方程组 F(x) = 0（= MATLAB fsolve）：方程用 3.15 的表达式语言写，雅可比矩阵由表达式自动微分得到（精确，不是有限差分）。Powell dogleg 信赖域，牛顿步用共享的 LU 内核。不收敛时报错并给出目前最好的点；收敛后报告下一步牛顿修正（误差估计）与雅可比条件数，接近奇异（可能是重根）时警告。","analysis",["nonlinear","system","fsolve","newton","equations"],
 ["方程个数 = 未知量个数","x0（初值）由调用方给出","方程在解附近可微"],["超定/欠定（最小二乘：optim.lsq.lsqnonlin）","求全部解（只给出 x0 附近的一个）","不可微的方程（abs、min、max 的折点处导数按约定取值）"],
 "Powell dogleg 信赖域（MATLAB fsolve 的缺省算法）：牛顿步 −J⁻¹F（共享 LU 内核），Cauchy 步 −(‖g‖²/‖Jg‖²)·g，g = JᵀF；ρ < 1/4 收缩、ρ > 3/4 且步长到边界时扩大。雅可比由表达式前向自动微分（3.15 EX-8）。收敛：完整牛顿步 ‖p‖∞ ≤ 4u‖x‖∞ 或 F = 0；信赖域缩到不能再下降而 F ≠ 0 时报 E.NUMERICAL.LOCAL_MINIMUM；迭代上限报 E.NUMERICAL.NO_CONVERGENCE。之后再算一步牛顿修正作误差估计，κ₁(J) 用 Hager–Higham 估计",
 [{"type":"textbook","cite":"J. Nocedal, S. J. Wright, Numerical Optimization, 2nd ed., Springer 2006, §4.1（dogleg）、§11（非线性方程组）"},
  {"type":"textbook","cite":"A. Griewank, A. Walther, Evaluating Derivatives, 2nd ed., SIAM 2008, Ch. 3（前向自动微分）"}],
 "roots::fsolve (dogleg + AD Jacobian + LU kernel)","T1",{"max_unknowns":200,"max_iterations":400,"max_expression_length":4096},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.EXPRESSION","E.NUMERICAL.NON_FINITE_EVALUATION","E.NUMERICAL.NO_CONVERGENCE","E.NUMERICAL.LOCAL_MINIMUM","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.NUMERICAL.ILL_CONDITIONED"],sparse={},ver=V413,backend=BACK_NUM("roots::fsolve"))
fs_in=ins("nonlinear.system.fsolve",{"unknowns":{"type":"array","items":NAME,"minItems":1,"maxItems":200,"uniqueItems":True},
 "equations":{"type":"array","items":EXPR,"minItems":1,"maxItems":200},"params":PARAMS,
 "x0":{"type":"array","items":{"type":"number"},"minItems":1,"maxItems":200,"x-aeoi-provenance":"supplied"}},["unknowns","equations","x0"],ver=V413)
fs_out=outs("nonlinear.system.fsolve",{"x":{"type":"array","description":"解，按 unknowns 的顺序"},"solution":{"type":"object","description":"未知量名 → 值"},
 "residual":{"type":"array","description":"F(x)"},"iterations":{"type":"integer"},"evaluations":{"type":"integer"},"jacobian":{"const":"automatic_differentiation"}},
 ["x","solution","residual","iterations","evaluations","jacobian"],ver=V413)
B3.update({"nonlinear.root.fzero":(fz,fz_in,fz_out),"nonlinear.system.fsolve":(fs,fs_in,fs_out)})
# ---- v0.4.14: optim.linear.linprog, optim.local.fmincon, optim.local.fminsearch
V414="0.4.0"
BND={"type":"array","items":{"oneOf":[{"type":"number"},{"enum":["Inf","-Inf"]}]},"x-aeoi-provenance":"supplied"}
ROWS={"type":"array","items":{"type":"array","items":{"type":"number"}},"x-aeoi-provenance":"supplied"}
VEC={"type":"array","items":{"type":"number"},"x-aeoi-provenance":"supplied"}
LAM_D="乘子（MATLAB 约定）：∇f + Σλ∇g + Σν∇h = 0；ineq*、lower、upper ≥ 0"
lpm=man("optim.linear.linprog","Linear programming","线性规划（= MATLAB linprog）：min cᵀx，s.t. A·x ≤ b、Aeq·x = beq、lb ≤ x ≤ ub。两阶段单纯形（Bland 规则），给出最优顶点与全部乘子（ineqlin、eqlin、lower、upper，MATLAB 的符号约定），并用 KKT 残差验证。注意：与 MATLAB 一样，变量缺省没有界（scipy 缺省 x ≥ 0）；无解报 E.DOMAIN.INFEASIBLE，无界报 E.DOMAIN.UNBOUNDED。","design",["optimization","linear-programming","linprog","simplex"],
 ["系数有限","变量个数 ≤ max_variables（稠密单纯形）"],["整数规划（intlinprog）","大规模稀疏问题（内点法，以后的方法）"],
 "标准形转换（有限下界平移、只有上界的变量反射、自由变量拆成两个非负变量、上下界都有限时加边界行、不等式加松弛），右端非负化；两阶段稠密单纯形表，Bland 规则选入基与出基变量（不循环）；第一阶段剩余 > 1e-9·max(1, ‖rhs‖∞) 即不可行；入基列无正元即无界。最优基上用 LU 内核重算基解与对偶变量；乘子按 c + Aᵀλ_ineq + Aeqᵀλ_eq − λ_lower + λ_upper = 0 映射。后置条件 kkt：原始可行、对偶可行、互补、驻定残差都 ≤ 1e-9（相对数据尺度）",
 [{"type":"textbook","cite":"V. Chvátal, Linear Programming, Freeman 1983, Ch. 2–3、8（两阶段单纯形与 Bland 规则）"}],
 "lp::solve (two-phase simplex, Bland)","T1",{"max_variables":500,"max_iterations":100000},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.NON_FINITE","E.DOMAIN.INFEASIBLE","E.DOMAIN.UNBOUNDED","E.NUMERICAL.NO_CONVERGENCE","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 [],sparse={},ver=V414,backend=BACK_NUM("lp::solve"))
lp_in=ins("optim.linear.linprog",{"c":VEC,"A":ROWS,"b":VEC,"Aeq":ROWS,"beq":VEC,"lb":BND,"ub":BND},["c"],ver=V414)
lp_out=outs("optim.linear.linprog",{"x":{"type":"array"},"fval":{"type":["number","string"]},"lambda":{"type":"object","description":LAM_D},"iterations":{"type":"integer"},
 "bounds_used":{"type":"object","description":"实际使用的 lb、ub（缺省为 ±Inf）"}},["x","fval","lambda","iterations","bounds_used"],ver=V414)
fmc=man("optim.local.fmincon","Constrained nonlinear minimization","带约束的非线性最小化（= MATLAB fmincon）：目标与非线性约束用 3.15 的表达式语言写（g(x) ≤ 0、h(x) = 0），另可给线性约束与上下界。SQP：梯度由自动微分精确给出，子问题用共享的二次规划内核，阻尼 BFGS 近似 Hessian，ℓ1 价值函数线搜索。只保证局部最优；结果用 KKT 残差验证并给出全部乘子；不收敛时报错并附最好的点。","design",["optimization","nonlinear","constrained","fmincon","sqp"],
 ["目标与约束在可行域附近光滑","x0 由调用方给出"],["全局最优（只给出 x0 附近的局部最优）","整数变量","非光滑问题"],
 "SQP：子问题 min ½pᵀBp + ∇fᵀp，∇g·p ≤ −g、∇h·p = −h（线性约束与边界同样处理），用有效集 QP 内核（可行起点由 LP 内核第一阶段给出）；线性化不相容时把违反的非线性约束右端乘 θ = 1/2, 1/4, … 放宽；ℓ1 价值函数 f + μ(Σmax(0, g) + Σ|h|)，μ ≥ 1.1·max|λ|，Armijo 回溯；阻尼 BFGS（Powell）。收敛：相对 KKT 残差 ≤ optimality_tolerance（缺省 1e-8）且约束违反 ≤ constraint_tolerance（缺省 1e-8）。起点先投影到上下界内",
 [{"type":"textbook","cite":"J. Nocedal, S. J. Wright, Numerical Optimization, 2nd ed., Springer 2006, §16.5（有效集 QP）、§18（SQP）"},
  {"type":"paper","cite":"M. J. D. Powell, A fast algorithm for nonlinearly constrained optimization calculations, Numerical Analysis Dundee 1977, LNM 630","doi":"10.1007/BFb0067703"}],
 "optim::fmincon (SQP + QP kernel + AD gradients)","T2",{"max_unknowns":100,"max_iterations":500,"max_expression_length":4096},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.NON_FINITE","E.VALIDATION.EXPRESSION","E.DOMAIN.INFEASIBLE","E.NUMERICAL.NON_FINITE_EVALUATION","E.NUMERICAL.NO_CONVERGENCE","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 [],sparse={},ver=V414,backend=BACK_NUM("optim::fmincon"))
fmc_in=ins("optim.local.fmincon",{"unknowns":{"type":"array","items":NAME,"minItems":1,"maxItems":100,"uniqueItems":True},"objective":EXPR,"params":PARAMS,
 "x0":VEC,"nonlinear_ineq":{"type":"array","items":EXPR},"nonlinear_eq":{"type":"array","items":EXPR},"A":ROWS,"b":VEC,"Aeq":ROWS,"beq":VEC,"lb":BND,"ub":BND,
 "optimality_tolerance":{"type":"number","exclusiveMinimum":0,"default":1e-8,"x-aeoi-provenance":"convention"},"constraint_tolerance":{"type":"number","exclusiveMinimum":0,"default":1e-8,"x-aeoi-provenance":"convention"}},
 ["unknowns","objective","x0"],ver=V414)
fmc_out=outs("optim.local.fmincon",{"x":{"type":"array"},"solution":{"type":"object"},"fval":{"type":["number","string"]},"lambda":{"type":"object","description":LAM_D},
 "iterations":{"type":"integer"},"evaluations":{"type":"integer"},"first_order_optimality":{"type":["number","string"]},"constraint_violation":{"type":["number","string"]}},
 ["x","solution","fval","lambda","iterations","evaluations","first_order_optimality","constraint_violation"],ver=V414)
fms=man("optim.local.fminsearch","Derivative-free minimization (Nelder–Mead)","无约束最小化，不用导数（= MATLAB fminsearch，Nelder–Mead 单纯形，Lagarias 等人的参数）。目标用 3.15 的表达式语言写，可以不光滑。缺省容差同 MATLAB（tol_x = tol_fun = 1e-4），结果只在这个分辨率下是局部极小；收敛后在每个坐标方向 ±h 处探测，检查确实没有更小的值。不收敛时报错并附最好的点。","analysis",["optimization","nelder-mead","fminsearch","derivative-free"],
 ["x0 由调用方给出"],["有约束的问题（fmincon）","高维问题（> 10 个变量时很慢）","需要高精度的光滑问题（fmincon 更准）"],
 "Nelder–Mead（Lagarias, Reeds, Wright, Wright 1998；同 MATLAB）：反射 1、扩展 2、收缩 1/2、压缩 1/2；初始单纯形为 x0 各坐标加 5%（为 0 的坐标取 0.00025）；顶点按 f 排序，相等按原下标。停止：单纯形直径 ≤ tol_x 且函数值极差 ≤ tol_fun。后置条件 probe_local_minimum：f(x) ≤ f(x ± h·e_j) + tol_fun，h = tol_x·max(1, |x_j|)",
 [{"type":"paper","cite":"J. C. Lagarias, J. A. Reeds, M. H. Wright, P. E. Wright, Convergence properties of the Nelder–Mead simplex method in low dimensions, SIAM J. Optim. 9(1), 1998","doi":"10.1137/S1052623496303470"}],
 "optim::fminsearch (Nelder–Mead)","T3",{"max_unknowns":50,"max_expression_length":4096},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.NON_FINITE","E.VALIDATION.EXPRESSION","E.NUMERICAL.NON_FINITE_EVALUATION","E.NUMERICAL.NO_CONVERGENCE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 [],sparse={},ver=V414,backend=BACK_NUM("optim::fminsearch"))
fms_in=ins("optim.local.fminsearch",{"unknowns":{"type":"array","items":NAME,"minItems":1,"maxItems":50,"uniqueItems":True},"objective":EXPR,"params":PARAMS,"x0":VEC,
 "tol_x":{"type":"number","exclusiveMinimum":0,"default":1e-4,"x-aeoi-provenance":"convention"},"tol_fun":{"type":"number","exclusiveMinimum":0,"default":1e-4,"x-aeoi-provenance":"convention"},
 "max_iterations":{"type":"integer","minimum":1,"x-aeoi-provenance":"convention"}},["unknowns","objective","x0"],ver=V414)
fms_out=outs("optim.local.fminsearch",{"x":{"type":"array"},"solution":{"type":"object"},"fval":{"type":["number","string"]},"iterations":{"type":"integer"},"evaluations":{"type":"integer"},"tolerances":{"type":"object"}},
 ["x","solution","fval","iterations","evaluations","tolerances"],ver=V414)
B3.update({"optim.linear.linprog":(lpm,lp_in,lp_out),"optim.local.fmincon":(fmc,fmc_in,fmc_out),"optim.local.fminsearch":(fms,fms_in,fms_out)})
# ---- v0.4.15: calculus.quadrature.integral, calculus.quadrature.trapz
V415="0.4.0"
LIM={"oneOf":[{"type":"number"},{"enum":["Inf","-Inf"]}]}
intg=man("calculus.quadrature.integral","Adaptive numerical integration","数值积分 ∫ₐᵇ f(x) dx（= MATLAB integral）：f 用 3.15 的表达式语言写，积分限可以是 ±Inf。全局自适应 Gauss–Kronrod (7, 15)，用 MATLAB integral 的变量替换（有限区间端点奇异被减弱、无穷区间映到有限区间）。缺省 rel_tol = 1e-10、abs_tol = 1e-12（比 MATLAB 的 1e-6 / 1e-10 严），结果带误差估计；达不到容差时报错并给出当前估计值。","analysis",["integral","quadrature","gauss-kronrod","calculus"],
 ["f 在积分区间上可积","积分限为数或 ±Inf"],["多重积分（integral2，以后的算子）","离散数据的积分（trapz）","区间内部有奇点时需要分段"],
 "有限 [a, b]：x = (a+b)/2 + (b−a)/4·t(3 − t²)，t ∈ [−1, 1]；(−∞, ∞)：x = t/(1 − t²)；[a, ∞)：x = a + t/(1 − t)；(−∞, b]：x = b − t/(1 − t)（均同 MATLAB integral）。初始 10 段，每次二分误差估计最大的子区间（QUADPACK qk15 与误差公式 resasc·min(1, (200|K−G|/resasc)^1.5)），子区间和用补偿求和；Σ误差 ≤ max(abs_tol, rel_tol·|I|) 停止，子区间上限 650（同 MATLAB）。后置条件：每个子区间再二分一次的积分值与返回值之差 ≤ 容差",
 [{"type":"textbook","cite":"R. Piessens, E. de Doncker-Kapenga, C. W. Überhuber, D. K. Kahaner, QUADPACK, Springer 1983（qk15、qag）"},
  {"type":"paper","cite":"L. F. Shampine, Vectorized adaptive quadrature in MATLAB, J. Comput. Appl. Math. 211(2), 2008","doi":"10.1016/j.cam.2006.11.021"}],
 "quad::integral (adaptive Gauss–Kronrod 7–15)","T1",{"max_intervals":650,"max_expression_length":4096},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.RANGE","E.VALIDATION.EXPRESSION","E.NUMERICAL.NON_FINITE_EVALUATION","E.NUMERICAL.NO_CONVERGENCE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 [],sparse={},ver=V415,backend=BACK_NUM("quad::integral"))
intg_in=ins("calculus.quadrature.integral",{"expression":EXPR,"variable":dict(NAME,default="x",**{"x-aeoi-provenance":"convention"}),"params":PARAMS,
 "limits":{"type":"array","items":LIM,"minItems":2,"maxItems":2,"x-aeoi-provenance":"supplied"},
 "rel_tol":{"type":"number","minimum":0,"default":1e-10,"x-aeoi-provenance":"convention"},"abs_tol":{"type":"number","minimum":0,"default":1e-12,"x-aeoi-provenance":"convention"}},["expression","limits"],ver=V415)
intg_out=outs("calculus.quadrature.integral",{"value":{"type":["number","string"]},"error_estimate":{"type":["number","string"]},"tolerances":{"type":"object"},"limits":{"type":"array"},
 "intervals":{"type":"integer"},"evaluations":{"type":"integer"}},["value","error_estimate","tolerances","limits","intervals","evaluations"],ver=V415)
trz=man("calculus.quadrature.trapz","Trapezoidal integration of data","对离散数据做梯形积分（= MATLAB trapz；cumulative = true 时 = cumtrapz）。y 每行一个通道；采样位置必须显式给出：x（每个点的位置）或 dx（等间距步长）——MATLAB 的 trapz(y) 缺省步长 1，常被误用。补偿求和，对给定数据精确到一次舍入。","analysis",["integral","trapz","cumtrapz","data"],
 ["y 为 [n] 或 [k, n]","x（[n]）或 dx 恰好给出一种"],["由函数求积分（integral）","高阶求积（Simpson 等）"],
 "Σ (x_{k+1} − x_k)·(y_k + y_{k+1})/2，每项拆成两个乘积用补偿算术（Dot2）累加；cumulative 时给出部分和",
 [{"type":"paper","cite":"T. Ogita, S. M. Rump, S. Oishi, Accurate sum and dot product, SIAM J. Sci. Comput. 26(6), 2005","doi":"10.1137/030601818"}],
 "quad::trapz (compensated trapezoidal sum)","T1",{"max_points":10000000},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.VALIDATION.OPTION_CONFLICT","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 [],sparse={},ver=V415,backend=BACK_NUM("quad::trapz"))
trz_in=ins("calculus.quadrature.trapz",{"y":M,"x":M,"dx":{"type":"number","x-aeoi-provenance":"user"},"cumulative":{"type":"boolean","default":False,"x-aeoi-provenance":"convention"}},["y"],ver=V415)
trz_out=outs("calculus.quadrature.trapz",{"value":{"description":"积分值（y 为 [k, n] 时 [k]）"},"cumulative":{"description":"部分和（cumulative = true 时），形状同 y；否则 null"},"spacing":{"description":"回显：\"x\" 或 {dx}"}},["value","cumulative","spacing"],ver=V415)
B3.update({"calculus.quadrature.integral":(intg,intg_in,intg_out),"calculus.quadrature.trapz":(trz,trz_in,trz_out)})
# ---- v0.4.20: fit.poly.polyval, fit.poly.roots (layer 2 of spec 12.3; kernel aeoi-core::poly)
V420="0.4.0"
COEF=dict(M,description="系数 [n + 1]，最高次在前（同 MATLAB、numpy），实数")
pval=man("fit.poly.polyval","Polynomial evaluation with error bounds","在实数点上求多项式的值（= MATLAB polyval）：p 的系数从最高次到常数项。用补偿 Horner 算法，结果与先用二倍精度算再舍入一样准；每个点同时给出严格的误差界和条件数。可以带 polyfit（scaling = center_scale）返回的 mu，在 (x − mu[0])/mu[1] 处求值。","analysis",["polynomial","polyval","evaluation","horner"],
 ["p 为 [n + 1] 实数系数，最高次在前","x 为 [q] 实数"],["复数点上求值（0.4.0 未支持；传递函数的频率响应用 control.lti.bode）","polyfit 的预测区间（MATLAB polyval 的 delta 输出，以后考虑）"],
 "补偿 Horner（Graillat、Langlois、Louvet 2005）：每一步 s·x + a_i 用 TwoProduct（Dekker 拆分，不用 FMA）与 TwoSum 得到精确的舍入误差，误差另用 Horner 累加，最后加回。逐点误差界 (u|y| + γ_{2n}²·p̃(|x|))/(1 − u)·(1 + 4u)，p̃(t) = Σ|a_i|t^i，严格（不考虑下溢）。后置条件 horner_consistent：普通 Horner 的值与本结果之差不超过两者误差界之和。",
 [{"type":"paper","cite":"S. Graillat, P. Langlois, N. Louvet, Compensated Horner scheme, Research Report RR2005-04, Université de Perpignan, 2005; Algorithms for accurate, validated and fast polynomial evaluation, Japan J. Indust. Appl. Math. 26, 2009","doi":"10.1007/BF03186531"},
  {"type":"textbook","cite":"N. J. Higham, Accuracy and Stability of Numerical Algorithms, 2nd ed., SIAM 2002, §5.1（Horner 的误差界）"}],
 "poly::comp_horner (compensated Horner)","T1",{"max_degree":1000,"max_points":10000000},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.RANGE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.NUMERICAL.NON_FINITE_EVALUATION","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.NUMERICAL.ILL_CONDITIONED"],sparse={},ver=V420,backend=BACK_NUM("poly::comp_horner"))
pval_in=ins("fit.poly.polyval",{"p":COEF,"x":M,"mu":{"type":"array","items":{"type":"number"},"minItems":2,"maxItems":2,"x-aeoi-provenance":"supplied"}},["p","x"],
 {"x-aeoi-shape-constraints":["p: [n + 1]","x: [q]"]},ver=V420)
pval_out=outs("fit.poly.polyval",{"y":dict(M,description="p 在各点的值 [q]"),"error_bound":dict(M,description="逐点严格误差界 [q]：|y − p(t)| ≤ error_bound"),
 "condition":dict(M,description="逐点条件数 p̃(|t|)/|p(t)| [q]：系数相对扰动 ε 把 p(t) 改变至多 ε·condition 倍；p(t) = 0 处为 Inf"),
 "degree":{"type":"integer"},"mu":{"description":"回显：[mean, std] 或 null"}},["y","error_bound","condition","degree","mu"],ver=V420)
rts=man("fit.poly.roots","Polynomial roots with inclusion radii","多项式的全部根（= MATLAB roots）：p 的系数从最高次到常数项。友矩阵（平衡后）的特征值再做 Newton 修正，与 control.lti.poles_zeros 用同一求根内核。根总是以 c128 返回，按实部升序、实部相同按虚部降序排列。每个根带一个包含半径（真根一定在这些圆盘的并内）；重根或密集根组成的簇单独报告：簇内各根的位置不能单独确定，簇的中心与根数可以依赖。","analysis",["polynomial","roots","zeros","companion"],
 ["p 为 [n + 1] 实数系数，最高次在前","最高次系数为 0 的项会被去掉（警告）"],["复系数多项式（0.4.0 未支持）","只求区间内的实根（用 nonlinear.root.fzero）"],
 "去掉最高次的 0 系数；末尾的 k 个 0 系数给出 k 个精确的零根。其余部分 q（次数 m）的根：平衡（Parlett–Reinsch，2 的幂）后的友矩阵经 kernels::schur 求特征值，每个根至多 4 步 Newton 修正（只接受使 |q(z)| 下降的步），共轭对保持精确共轭。包含半径：Braess–Hadeler（1973）/ Carstensen（1991）定理，q 的根全在 ∪ D(z_i, m·|W_i|) 内，W_i = q(z_i)/(q_0·Π_{j≠i}(z_i − z_j))，k 个圆盘连成的分支恰含 k 个根；半径计入 q(z_i)（复数 Horner，≤ γ_{4m+4}·q̃）与乘积的舍入。多于一个圆盘的分支报告为根簇（W.ACCURACY.CLUSTERED_ROOTS）。后置条件 backward_stable：逐根分量后向误差 |q(z_i)|/q̃(|z_i|) ≤ 10·m·u。",
 [{"type":"paper","cite":"A. Edelman, H. Murakami, Polynomial roots from companion matrix eigenvalues, Math. Comp. 64(210), 1995","doi":"10.1090/S0025-5718-1995-1262279-2"},
  {"type":"paper","cite":"C. Carstensen, Inclusion of the roots of a polynomial based on Gerschgorin's theorem, Numer. Math. 59, 1991","doi":"10.1007/BF01385789"},
  {"type":"paper","cite":"D. Braess, K. P. Hadeler, Simultaneous inclusion of the zeros of a polynomial, Numer. Math. 21, 1973","doi":"10.1007/BF01436624"}],
 "poly::roots (balanced companion eigenvalues + Newton) + poly::inclusion_radii","T2",{"max_degree":500},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.RANGE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.DOMAIN.ZERO_POLYNOMIAL","E.NUMERICAL.NON_FINITE_EVALUATION","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.VALIDATION.LEADING_ZEROS_STRIPPED","W.ACCURACY.CLUSTERED_ROOTS"],sparse={},ver=V420,backend=BACK_NUM("poly::roots"))
rts_in=ins("fit.poly.roots",{"p":COEF},["p"],{"x-aeoi-shape-constraints":["p: [n + 1]"]},ver=V420)
rts_out=outs("fit.poly.roots",{"roots":dict(M,description="全部 n 个根，c128 [n]，实部升序、实部相同时虚部降序"),
 "error_radius":dict(M,description="逐根误差半径 [n]：孤立根是包含圆盘的半径；簇内根是到同簇最远点的距离"),
 "multiplicity":{"type":"array","items":{"type":"integer"},"description":"每个根所在分支的根数：1 为孤立根，k > 1 为 k 个根组成的簇（重根或密集根）"},
 "degree":{"type":"integer","description":"去掉最高次 0 系数后的次数 n"},"real_count":{"type":"integer"},"all_real":{"type":"boolean"},
 "zero_roots":{"type":"integer","description":"末尾 0 系数给出的精确零根个数"},"leading_zeros_removed":{"type":"integer"}},
 ["roots","error_radius","multiplicity","degree","real_count","all_real","zero_roots","leading_zeros_removed"],ver=V420)
B3.update({"fit.poly.polyval":(pval,pval_in,pval_out),"fit.poly.roots":(rts,rts_in,rts_out)})
DESC.update({"fit.poly.polyval":{"p":"系数 [n + 1]，最高次在前（x² − 3x + 2 写成 [1, −3, 2]）","x":"求值点 [q]（单个点写成 [1]）","mu":"可选：fit.poly.polyfit（scaling = center_scale）结果里的 mu = [mean, std]，原样粘贴；给了就在 (x − mu[0])/mu[1] 处求值"},
 "fit.poly.roots":{"p":"系数 [n + 1]，最高次在前（x² − 3x + 2 写成 [1, −3, 2]）；末尾的 0 给出零根"}})

# ---- v0.4.22: linalg.matrix.inv, linalg.matrix.det (layer 2 of spec 12.3; kernel aeoi-core::kernels::dense)
V422="0.4.0"
LU_REFS=[{"type":"textbook","cite":"N. J. Higham, Accuracy and Stability of Numerical Algorithms, 2nd ed., SIAM 2002, §9（LU）、§12（迭代精化）、§14（矩阵求逆）、§15（条件数估计）"},
  {"type":"paper","cite":"T. Ogita, S. M. Rump, S. Oishi, Accurate sum and dot product, SIAM J. Sci. Comput. 26(6), 2005","doi":"10.1137/030601818"}]
SQ_ERR=["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN"]
minv=man("linalg.matrix.inv","Matrix inverse","实方阵的逆矩阵（= MATLAB inv）。LU 分解（部分选主元，与 linalg.system.solve 同一内核），逐列解 A·x_j = e_j，再用补偿算术算残差做至多 3 步迭代精化。结果带每列的后向误差和由返回的逆算出的 1-范数条件数；A 接近奇异时仍返回结果，但发警告，结果没有有效数字时把 X 标为不可依赖。解方程组请用 linalg.system.solve，不要先求逆再相乘（更慢、更不准）。","analysis",["linalg","inverse","inv","matrix"],
 ["A 为 [n, n] 实数方阵","A 非奇异（LU 主元不为 0）"],
 ["解线性方程组（用 linalg.system.solve：A⁻¹·b 比直接解更慢、更不准）","非方阵或奇异矩阵的伪逆（用 linalg.matrix.pinv）","复数矩阵（0.4.0 未支持）","大型稀疏矩阵（逆一般是稠密的）"],
 "LU 分解 P·A = L·U，部分选主元（每列取 |a_ik| 最大的第一行，与 LAPACK dgetf2 相同）；某步主元恰为 0 报 E.NUMERICAL.SINGULAR。逐列解 A·x_j = e_j；refinement = auto（缺省）时每列再做至多 3 步固定精度迭代精化（残差 e_j − A·x_j 用补偿算术 Dot2，规则同 linalg.system.solve LS-2）。后向误差逐列 η_j = ‖e_j − A·x_j‖∞ / (‖A‖∞‖x_j‖∞ + 1)；κ₁ = ‖A‖₁·‖X‖₁（由返回的 X 直接算，不是估计）；rcond = 1/κ₁ < ε 时 W.NUMERICAL.ILL_CONDITIONED",
 LU_REFS,"matrix::inv (LU partial pivoting + per-column refinement)","T1",{"max_dimension":1000,"max_refinement_steps":3},
 SQ_ERR+["E.NUMERICAL.SINGULAR"]+TAIL_ERR,["W.NUMERICAL.ILL_CONDITIONED","W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={"/A":{"policy":"densify","max_dense_elements":1000000}},ver=V422,backend=BACK_NUM("matrix::inv"))
minv_in=ins("linalg.matrix.inv",{"A":M,"refinement":{"enum":["auto","none"],"default":"auto","x-aeoi-provenance":"convention"}},["A"],
 {"x-aeoi-shape-constraints":["A: [n, n]，n ≥ 1"]},ver=V422)
minv_out=outs("linalg.matrix.inv",{"X":dict(M,description="A⁻¹，[n, n]"),
 "kappa1":{"description":"‖A‖₁·‖X‖₁（由返回的 X 算出）"},"rcond":{"description":"1/kappa1"},
 "method":{"enum":["lu_partial_pivoting"]},"refinement_steps":{"type":"integer","description":"各列实际加上的修正步数的最大值"}},
 ["X","kappa1","rcond","method","refinement_steps"],ver=V422)
EXTNUM={"oneOf":[{"type":"number"},{"$ref":C+"NonFinite"}]}
mdet=man("linalg.matrix.det","Determinant with error estimate","实方阵的行列式（= MATLAB det）。LU 分解（部分选主元，与 linalg.system.solve 同一内核），det = sign(P)·Π u_ii，乘积按尾数与指数分开累乘，不会中途溢出。同时返回 log|det| 与符号（超出 f64 范围时仍有意义），以及相对误差估计：估计 ≥ 1 时 det 与 0 不可区分（例如舍入后的奇异矩阵给出 1e-12 这样的小数），此时 det、sign、log|det| 标为不可依赖。判断奇异请看条件数（linalg.system.solve 或 linalg.matrix.inv 的 rcond），不要看 det 的大小。","analysis",["linalg","determinant","det","slogdet"],
 ["A 为 [n, n] 实数方阵"],
 ["判断矩阵是否奇异或接近奇异（det 的大小与条件数无关：0.1·I₁₀₀ 的 det 是 1e-100，但完全良态；用 rcond）","复数矩阵（0.4.0 未支持）"],
 "LU 分解 P·A = L·U，部分选主元（同 linalg.system.solve）；det = sign(P)·Π u_ii。乘积分成尾数 m ∈ [0.5, 1) 与二进制指数 e 累乘（每步一次舍入，跨平台逐位相同），det = m·2^e，log|det| = ln m + e·ln 2，超出 f64 范围时 det 为 ±Inf 或下溢并发 W.NUMERICAL.DET_OUT_OF_RANGE。某步主元恰为 0 时 det = 0、sign = 0、log|det| = −Inf。相对误差估计（启发式一阶界）：ε = n·u·est(‖A⁻¹‖₁)·‖|L|·|U|‖₁ + n·u，est 为 Hager–Higham 1-范数估计；ε ≥ 1 或主元为 0 时 zero_within_error = true，发 W.NUMERICAL.DET_NOT_SIGNIFICANT",
 LU_REFS,"matrix::det (LU partial pivoting, scaled product)","T2",{"max_dimension":2000},
 SQ_ERR+TAIL_ERR,["W.NUMERICAL.DET_NOT_SIGNIFICANT","W.NUMERICAL.DET_OUT_OF_RANGE","W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={"/A":{"policy":"densify","max_dense_elements":4000000}},ver=V422,backend=BACK_NUM("matrix::det"))
mdet_in=ins("linalg.matrix.det",{"A":M},["A"],{"x-aeoi-shape-constraints":["A: [n, n]，n ≥ 1"]},ver=V422)
mdet_out=outs("linalg.matrix.det",{"det":dict(EXTNUM,description="行列式；超出 f64 范围时为 \"Inf\" / \"-Inf\" 或下溢的值（看 log_abs_det）"),
 "sign":{"type":"integer","enum":[-1,0,1],"description":"det 的符号（JSON 整数）；主元为 0 时为 0"},
 "log_abs_det":dict(EXTNUM,description="ln|det|（自然对数），不会溢出；det = 0 时为 \"-Inf\""),
 "relative_error_estimate":dict(EXTNUM,description="det 的相对误差估计（启发式一阶界）；主元为 0 时为 \"Inf\""),
 "zero_within_error":{"type":"boolean","description":"true：误差估计 ≥ 1，det 与 0 不可区分（det、sign、log_abs_det 不可依赖）"},
 "method":{"enum":["lu_partial_pivoting"]}},
 ["det","sign","log_abs_det","relative_error_estimate","zero_within_error","method"],ver=V422)
B3.update({"linalg.matrix.inv":(minv,minv_in,minv_out),"linalg.matrix.det":(mdet,mdet_in,mdet_out)})
DESC.update({"linalg.matrix.inv":{"A":"方阵 [n, n]，row-major（MATLAB 是 column-major，先转置再展平）","refinement":"auto（缺省：每列用补偿残差做至多 3 步迭代精化）或 none（每列只解一次，与 MATLAB inv 相近）"},
 "linalg.matrix.det":{"A":"方阵 [n, n]，row-major（行列式对转置不变，所以录入顺序不影响结果）"}})

# ---- v0.4.23: linalg.subspace.rank, linalg.subspace.basis, linalg.matrix.pinv, linalg.matrix.norm, linalg.matrix.cond (kernel svd)
V423="0.4.0"
SVD_REFS=[{"type":"textbook","cite":"G. H. Golub, C. F. Van Loan, Matrix Computations, 4th ed., Johns Hopkins 2013, §2.4（SVD、数值秩）、§5.5（秩亏最小二乘与伪逆）"},
  {"type":"paper","cite":"J. Demmel, K. Veselić, Jacobi's method is more accurate than QR, SIMAX 13(4), 1992","doi":"10.1137/0613074"}]
TOL={"type":"number","minimum":0,"x-aeoi-provenance":"supplied","description":"秩判定阈值：奇异值 > tol 的个数为秩。省略时用 MATLAB 的缺省 max(m, n)·eps(σ_max)"}
RANK_ALGO="单边 Jacobi SVD（与 linalg.decomp.svd 同一内核）；秩 = #{σ_k > tol}，tol 缺省 max(m, n)·eps(σ_max)（同 MATLAB rank/null/orth/pinv）。有奇异值落在 (tol/10, 100·tol] 内时秩不明确：W.NUMERICAL.RANK_AMBIGUOUS，后置条件 rank_well_separated 不成立"
RK_ERR=MAT_ERR[:4]+["E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.NUMERICAL.NO_CONVERGENCE"]+TAIL_ERR
rk=man("linalg.subspace.rank","Numerical rank","矩阵的数值秩（= MATLAB rank）：奇异值大于阈值 tol 的个数。tol 缺省为 MATLAB 的 max(m, n)·eps(σ_max)，也可由调用方给出。结果同时给出阈值两侧最近的奇异值；有奇异值落在阈值附近 (tol/10, 100·tol] 时，秩取决于舍入与阈值的选择，发 W.NUMERICAL.RANK_AMBIGUOUS 并把 rank 标为不可依赖。","analysis",["linalg","rank","svd","subspace"],
 ["A 为 [m, n] 实数矩阵"],["符号秩或有理数矩阵的精确秩（这里是浮点数据的数值秩）","大型稀疏矩阵（需要秩揭示 QR 或迭代法）"],RANK_ALGO,SVD_REFS,
 "subspace::rank (one-sided Jacobi SVD)","T1",{"max_dimension":1000},RK_ERR,["W.NUMERICAL.RANK_AMBIGUOUS","W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={"/A":{"policy":"densify","max_dense_elements":1000000}},ver=V423,backend=BACK_NUM("subspace::rank"))
rk_in=ins("linalg.subspace.rank",{"A":M,"tol":TOL},["A"],{"x-aeoi-shape-constraints":["A: [m, n]"]},ver=V423)
RK_OUT={"rank":{"type":"integer"},"tol":{"type":"number","description":"实际使用的阈值"},"tol_source":{"enum":["default","supplied"]},
 "s":dict(M,description="全部奇异值 [min(m, n)]，降序"),
 "smallest_kept":{"description":"阈值以上最小的奇异值（秩为 0 时为 null）"},"largest_dropped":{"description":"阈值以下最大的奇异值（秩满时为 null）"}}
rk_out=outs("linalg.subspace.rank",RK_OUT,["rank","tol","tol_source","s","smallest_kept","largest_dropped"],ver=V423)
bs=man("linalg.subspace.basis","Orthonormal bases of range and null space","值域与零空间的标准正交基（= MATLAB orth 与 null，一次给出）：orth 为 U 的前 r 列 [m, r]，null 为 V 的后 n − r 列 [n, n − r]，r 为数值秩（阈值同 linalg.subspace.rank）。基不唯一，比较时应比较张成的子空间（投影矩阵）。秩不明确时两组基都标为不可依赖。","analysis",["linalg","null","orth","subspace","kernel","range"],
 ["A 为 [m, n] 实数矩阵"],["有理数基（MATLAB null(A, 'r')）","大型稀疏矩阵"],RANK_ALGO+"；orth = U[:, :r]，null = V[:, r:]（V 由薄 SVD 的 V 补全为 n 阶正交矩阵，补全用 Householder QR）。符号约定同 linalg.decomp.svd SV-3",SVD_REFS,
 "subspace::basis (one-sided Jacobi SVD)","T1",{"max_dimension":1000},RK_ERR,["W.NUMERICAL.RANK_AMBIGUOUS","W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={"/A":{"policy":"densify","max_dense_elements":1000000}},ver=V423,backend=BACK_NUM("subspace::basis"))
bs_in=ins("linalg.subspace.basis",{"A":M,"tol":TOL},["A"],{"x-aeoi-shape-constraints":["A: [m, n]"]},ver=V423)
bs_out=outs("linalg.subspace.basis",dict(RK_OUT,orth=dict(M,description="值域的标准正交基 [m, r]（r = 0 时 shape [m, 0]）"),null=dict(M,description="零空间的标准正交基 [n, n − r]（满列秩时 shape [n, 0]）")),
 ["rank","tol","tol_source","s","smallest_kept","largest_dropped","orth","null"],ver=V423)
pv=man("linalg.matrix.pinv","Moore–Penrose pseudoinverse","Moore–Penrose 伪逆（= MATLAB pinv）：X = V_r·diag(1/σ_1 … 1/σ_r)·U_rᵀ，r 为数值秩（阈值同 linalg.subspace.rank）。伪逆在秩的阈值处不连续（一个 1e-17 的奇异值被保留，伪逆里就多出 1e17 的分量），所以秩不明确时 X 标为不可依赖。求最小二乘/最小范数解时，直接解比先求伪逆更准。","analysis",["linalg","pinv","pseudoinverse","least-squares"],
 ["A 为 [m, n] 实数矩阵"],["满秩方阵求逆（用 linalg.matrix.inv）","解最小二乘问题（用 linalg.system.solve；秩亏时以后的最小范数解方法）"],RANK_ALGO+"；X = Σ_{k ≤ r} v_k·u_kᵀ/σ_k。Penrose 条件 ‖A·X·A − A‖_F/‖A‖_F 与 ‖X·A·X − X‖_F/‖X‖_F 作为残差",SVD_REFS,
 "subspace::pinv (one-sided Jacobi SVD)","T2",{"max_dimension":1000},RK_ERR,["W.NUMERICAL.RANK_AMBIGUOUS","W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={"/A":{"policy":"densify","max_dense_elements":1000000}},ver=V423,backend=BACK_NUM("subspace::pinv"))
pv_in=ins("linalg.matrix.pinv",{"A":M,"tol":TOL},["A"],{"x-aeoi-shape-constraints":["A: [m, n]"]},ver=V423)
pv_out=outs("linalg.matrix.pinv",{"X":dict(M,description="伪逆 [n, m]"),"rank":{"type":"integer"},"tol":{"type":"number"},"tol_source":{"enum":["default","supplied"]},
 "cond_r":{"description":"σ_1/σ_r：伪逆对 A 的扰动的敏感度（秩为 0 时为 null）"}},["X","rank","tol","tol_source","cond_r"],ver=V423)
PNORM={"oneOf":[{"type":"number","minimum":1},{"enum":["inf","-inf","fro"]}],"default":2,"x-aeoi-provenance":"convention"}
nm=man("linalg.matrix.norm","Vector and matrix norms","向量或矩阵的范数（= MATLAB norm）。向量（shape [n]、[1, n] 或 [n, 1]，与 MATLAB 相同）：p ≥ 1 的 p-范数、\"inf\"（max|x_i|）、\"-inf\"（min|x_i|）、\"fro\"（同 2）。矩阵：p = 1（最大列和）、2（最大奇异值，缺省）、\"inf\"（最大行和）、\"fro\"（Frobenius）。求和用补偿算术，2-范数与 p-范数先按最大元缩放，不会中途溢出。","analysis",["linalg","norm","vector","matrix"],
 ["x 为 [n] 向量或 [m, n] 矩阵"],["矩阵的一般 p-范数（p ∉ {1, 2, inf, fro}；NP 难）","矩阵的核范数等（以后考虑）"],
 "向量：p = 1 与矩阵的 1、inf 范数用补偿求和（Neumaier）；2 与 fro 用缩放的平方和（同 LAPACK dnrm2 思路）；一般 p：max|x_i|·(Σ(|x_i|/max)^p)^(1/p)，幂与开方经编入的 libm。矩阵 2-范数 = 单边 Jacobi SVD 的 σ_max（与 linalg.decomp.svd 同一内核）",SVD_REFS,
 "subspace::norm (compensated sums / Jacobi SVD)","T1",{"max_dimension":1000,"max_elements":10000000},
 MAT_ERR[:4]+["E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.VALIDATION.RANGE","E.NUMERICAL.NO_CONVERGENCE","E.NUMERICAL.NON_FINITE_EVALUATION"]+TAIL_ERR,["W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={"/x":{"policy":"densify","max_dense_elements":10000000}},ver=V423,backend=BACK_NUM("subspace::norm"))
nm_in=ins("linalg.matrix.norm",{"x":M,"p":PNORM},["x"],{"x-aeoi-shape-constraints":["x: [n]、[1, n]、[n, 1]（向量）或 [m, n]（矩阵）"]},ver=V423)
nm_out=outs("linalg.matrix.norm",{"norm":{"type":"number"},"p":{"description":"回显实际使用的 p"},"treated_as":{"enum":["vector","matrix"]},"relative_error_bound":{"type":"number","description":"相对误差估计"}},["norm","p","treated_as","relative_error_bound"],ver=V423)
EXTNUM2={"oneOf":[{"type":"number"},{"$ref":C+"NonFinite"}]}
cd_=man("linalg.matrix.cond","Condition number","矩阵的条件数（= MATLAB cond）。p = 2（缺省）：σ_max/σ_min，矩形矩阵也可以；p = 1、\"inf\"、\"fro\"：‖A‖_p·‖A⁻¹‖_p，只用于方阵，A⁻¹ 与 linalg.matrix.inv 同一算法。奇异时为 \"Inf\"。同时给出相对误差估计：σ_min 只有绝对精度，条件数越大越不准（大到 1/u 量级时只有量级有意义）。","analysis",["linalg","cond","condition-number"],
 ["A 为 [m, n] 实数矩阵（p ≠ 2 时为方阵）"],["条件数估计（大矩阵用 linalg.system.solve 的 rcond，它只要 O(n²)）"],
 "p = 2：单边 Jacobi SVD（与 linalg.decomp.svd 同一内核），cond = σ_1/σ_min，σ_min = 0 时为 Inf。p = 1/inf/fro：LU（部分选主元）逐列求 A⁻¹ 并精化（与 linalg.matrix.inv 同一内核），cond = ‖A‖_p·‖A⁻¹‖_p；主元为 0 时为 Inf。相对误差估计：p = 2 为 Weyl 界 / σ_min；其余为 κ·η（η 为求逆的后向误差）。rcond < ε 时 W.NUMERICAL.ILL_CONDITIONED",SVD_REFS,
 "subspace::cond (Jacobi SVD / LU inverse)","T2",{"max_dimension":1000},
 MAT_ERR[:4]+["E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.NUMERICAL.NO_CONVERGENCE"]+TAIL_ERR,["W.NUMERICAL.ILL_CONDITIONED","W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={"/A":{"policy":"densify","max_dense_elements":1000000}},ver=V423,backend=BACK_NUM("subspace::cond"))
cd_in=ins("linalg.matrix.cond",{"A":M,"p":{"oneOf":[{"enum":[1,2]},{"enum":["inf","fro"]}],"default":2,"x-aeoi-provenance":"convention"}},["A"],{"x-aeoi-shape-constraints":["A: [m, n]；p ≠ 2 时 m = n"]},ver=V423)
cd_out=outs("linalg.matrix.cond",{"cond":dict(EXTNUM2,description="条件数；奇异时为 \"Inf\""),"rcond":{"type":"number","description":"1/cond（奇异时为 0）"},"p":{"description":"回显"},
 "relative_error_estimate":dict(EXTNUM2,description="cond 的相对误差估计（启发式）")},["cond","rcond","p","relative_error_estimate"],ver=V423)
B3.update({"linalg.subspace.rank":(rk,rk_in,rk_out),"linalg.subspace.basis":(bs,bs_in,bs_out),"linalg.matrix.pinv":(pv,pv_in,pv_out),"linalg.matrix.norm":(nm,nm_in,nm_out),"linalg.matrix.cond":(cd_,cd_in,cd_out)})
DESC.update({op:{"A":"矩阵 [m, n]，row-major（MATLAB 是 column-major，先转置再展平）","tol":"可选：秩判定阈值（奇异值 > tol 的个数）。不给时用 MATLAB 缺省 max(m, n)·eps(σ_max)。阈值是建模选择（数据的噪声水平），不要代用户编一个"} for op in ("linalg.subspace.rank","linalg.subspace.basis","linalg.matrix.pinv")})
DESC.update({"linalg.matrix.norm":{"x":"向量 [n]（[1, n]、[n, 1] 也按向量处理，同 MATLAB）或矩阵 [m, n]，row-major","p":"范数类型：向量可为任意 p ≥ 1、\"inf\"、\"-inf\"、\"fro\"；矩阵为 1、2（缺省）、\"inf\"、\"fro\""},
 "linalg.matrix.cond":{"A":"矩阵 [m, n]，row-major；p ≠ 2 时必须是方阵","p":"范数：2（缺省，σ_max/σ_min）、1、\"inf\"、\"fro\""}})

# ---- v0.4.24: linalg.decomp.lu, linalg.decomp.qr, linalg.decomp.chol (kernel dense)
V424="0.4.0"
DEC_ERR=MAT_ERR[:4]+["E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN"]
LUREF=[{"type":"textbook","cite":"N. J. Higham, Accuracy and Stability of Numerical Algorithms, 2nd ed., SIAM 2002, §9（LU）、§10（Cholesky）、§19（QR）"},
  {"type":"textbook","cite":"G. H. Golub, C. F. Van Loan, Matrix Computations, 4th ed., Johns Hopkins 2013, §3.2、§4.2、§5.2"}]
lu=man("linalg.decomp.lu","LU factorization with partial pivoting","实方阵的 LU 分解（= MATLAB [L, U, P] = lu(A)）：A[perm, :] = L·U，L 为单位下三角，U 为上三角，perm 是 0 起始的行置换向量（P·A = L·U 中 P 的第 i 行是 e_{perm[i]}ᵀ）。部分选主元，与 linalg.system.solve、inv、det 同一内核。奇异矩阵（某步主元为 0）照样给出分解并发警告。","analysis",["linalg","lu","factorization","decomposition"],
 ["A 为 [n, n] 实数方阵"],["矩形矩阵（0.4.0 未支持）","解方程组（直接用 linalg.system.solve）","稀疏 LU"],
 "LU 分解 P·A = L·U，部分选主元：每列取 |a_ik| 最大的第一行（LAPACK dgetf2 顺序）；某步主元恰为 0 时跳过消元（该列对角线以下已全为 0），U 的该对角元为 0，发 W.NUMERICAL.ZERO_PIVOT。重构残差 ‖A[perm, :] − L·U‖_F/‖A‖_F 用补偿算术（Dot2）计算；增长因子 ρ = max|u_ij|/max|a_ij|",
 LUREF,"decomp::lu (LU partial pivoting)","T1",{"max_dimension":2000},DEC_ERR+TAIL_ERR,["W.NUMERICAL.ZERO_PIVOT","W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={"/A":{"policy":"densify","max_dense_elements":4000000}},ver=V424,backend=BACK_NUM("decomp::lu"))
lu_in=ins("linalg.decomp.lu",{"A":M},["A"],{"x-aeoi-shape-constraints":["A: [n, n]"]},ver=V424)
lu_out=outs("linalg.decomp.lu",{"L":dict(M,description="单位下三角 [n, n]"),"U":dict(M,description="上三角 [n, n]"),
 "perm":{"type":"array","items":{"type":"integer","minimum":0},"description":"0 起始的行置换：A[perm, :] = L·U"},
 "perm_sign":{"type":"integer","enum":[-1,1],"description":"置换的符号（det(P)，JSON 整数）"},"growth_factor":{"type":"number","description":"max|u_ij|/max|a_ij|"},
 "zero_pivot":{"description":"第一个恰为 0 的主元所在步（0 起始），没有则为 null"}},["L","U","perm","perm_sign","growth_factor","zero_pivot"],ver=V424)
qr=man("linalg.decomp.qr","QR factorization","实矩阵的 QR 分解（= MATLAB qr）：A = Q·R。Householder 变换（LAPACK dgeqr2 约定），任意形状。缺省为经济型（Q 为 [m, k]，R 为 [k, n]，k = min(m, n)，同 numpy），mode = \"full\" 时 Q 为 [m, m]、R 为 [m, n]。R 的对角元归一化为非负（满秩时分解唯一；MATLAB 不归一化，符号可能不同）。不选列主元：秩亏时 R 不揭示秩。","analysis",["linalg","qr","factorization","householder","decomposition"],
 ["A 为 [m, n] 实数矩阵"],["带列主元的秩揭示 QR（MATLAB [Q, R, P] = qr(A)，以后考虑）","求数值秩（用 linalg.subspace.rank）","最小二乘（直接用 linalg.system.solve）"],
 "Householder QR：H_k = I − τ_k v_k v_kᵀ，β = −sign(α)·‖[α; x]‖₂（dlarfg），k = min(m, n) 个反射，与 linalg.system.solve 的超定路径、polyfit 同一内核。Q 由反射作用到单位向量得到（经济型前 k 列，full 为全部 m 列）。之后对每个 R_ii < 0 的 i，把 R 的第 i 行与 Q 的第 i 列同时变号（精确运算）。重构残差 ‖A − Q·R‖_F/‖A‖_F 与 ‖QᵀQ − I‖_max",
 LUREF,"decomp::qr (Householder, sign-normalised)","T1",{"max_dimension":2000,"max_output_elements":2000000},DEC_ERR+["E.RESOURCE.OUTPUT_TOO_LARGE"]+TAIL_ERR,["W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={"/A":{"policy":"densify","max_dense_elements":4000000}},ver=V424,backend=BACK_NUM("decomp::qr"))
qr_in=ins("linalg.decomp.qr",{"A":M,"mode":{"enum":["econ","full"],"default":"econ","x-aeoi-provenance":"convention"}},["A"],{"x-aeoi-shape-constraints":["A: [m, n]"]},ver=V424)
qr_out=outs("linalg.decomp.qr",{"Q":dict(M,description="正交列 [m, k]（econ）或正交矩阵 [m, m]（full）"),"R":dict(M,description="上三角/上梯形 [k, n]（econ）或 [m, n]（full），对角元 ≥ 0"),
 "mode":{"enum":["econ","full"]},"sign_convention":{"enum":["r_diag_nonnegative"]}},["Q","R","mode","sign_convention"],ver=V424)
ch=man("linalg.decomp.chol","Cholesky factorization","对称正定矩阵的 Cholesky 分解（= MATLAB chol）：缺省返回上三角 R，RᵀR = A；triangle = \"lower\" 时返回下三角 L，L·Lᵀ = A。只读 A 的上三角（同 MATLAB），但先检查对称：不对称超出舍入时报错（MATLAB 不检查，会悄悄忽略下三角）。不正定时报错并指出失败的列。","analysis",["linalg","cholesky","chol","factorization","positive-definite"],
 ["A 为 [n, n] 实对称正定矩阵"],["半正定或不定矩阵（用 LDLᵀ 或特征分解；以后考虑）","判断正定性的唯一手段（舍入可能使接近奇异的正定矩阵分解失败）"],
 "对称检查：max|a_ij − a_ji| ≤ 10·n·u·max|a_ij|，否则 E.VALIDATION.NOT_SYMMETRIC（补丁 (A + Aᵀ)/2，要用户确认）。按列的 Cholesky（与 lqr、dlqr 使用的同一内核）作用在上三角上：d_j = a_jj − Σ_{k<j} r_kj²，d_j ≤ 0 时 E.DOMAIN.NOT_POSITIVE_DEFINITE（details：列 j 与 d_j）。重构残差 ‖A − RᵀR‖_F/‖A‖_F",
 LUREF,"decomp::chol (column Cholesky)","T1",{"max_dimension":2000},DEC_ERR+["E.VALIDATION.NOT_SYMMETRIC","E.DOMAIN.NOT_POSITIVE_DEFINITE"]+TAIL_ERR,["W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={"/A":{"policy":"densify","max_dense_elements":4000000}},ver=V424,backend=BACK_NUM("decomp::chol"))
ch_in=ins("linalg.decomp.chol",{"A":M,"triangle":{"enum":["upper","lower"],"default":"upper","x-aeoi-provenance":"convention"}},["A"],{"x-aeoi-shape-constraints":["A: [n, n]，对称"]},ver=V424)
ch_out=outs("linalg.decomp.chol",{"R":dict(M,description="triangle = upper：上三角 R，RᵀR = A；lower：下三角 L，L·Lᵀ = A"),"triangle":{"enum":["upper","lower"]},
 "asymmetry":{"type":"number","description":"max|a_ij − a_ji|/max|a_ij|（只读上三角，下三角被忽略）"}},["R","triangle","asymmetry"],ver=V424)
B3.update({"linalg.decomp.lu":(lu,lu_in,lu_out),"linalg.decomp.qr":(qr,qr_in,qr_out),"linalg.decomp.chol":(ch,ch_in,ch_out)})
DESC.update({"linalg.decomp.lu":{"A":"方阵 [n, n]，row-major（MATLAB 是 column-major，先转置再展平）"},
 "linalg.decomp.qr":{"A":"矩阵 [m, n]，row-major","mode":"econ（缺省：Q 为 [m, min(m, n)]）或 full（Q 为 [m, m]）；高瘦矩阵的 full 输出很大"},
 "linalg.decomp.chol":{"A":"对称正定方阵 [n, n]，row-major","triangle":"upper（缺省，同 MATLAB：RᵀR = A）或 lower（L·Lᵀ = A）"}})

# ---- v0.4.26: optim.quadratic.quadprog (kernel qp), optim.scalar.fminbnd (kernel bracket)
V426="0.4.0"
qpm=man("optim.quadratic.quadprog","Convex quadratic programming","凸二次规划（= MATLAB quadprog）：min ½xᵀHx + fᵀx，s.t. A·x ≤ b、Aeq·x = beq、lb ≤ x ≤ ub。H 必须正定（严格凸）：最优解唯一，而且是全局最优。H 不对称时按 (H + Hᵀ)/2 处理（目标不变）并发警告。有效集法（可行起点由线性规划内核给出），与 fmincon 的 SQP 子问题同一内核；给出全部乘子（MATLAB 的分组与符号）并用 KKT 残差验证。","analysis",["optimization","quadratic","quadprog","qp","convex"],
 ["H 为 [n, n] 对称正定（不对称时取对称部分）","系数有限","变量个数 ≤ max_variables（稠密）"],["半正定或不定的 H（非严格凸、非凸 QP，以后的方法）","大规模稀疏 QP","整数变量"],
 "H 先对称化为 (H + Hᵀ)/2（不对称超出 10·n·u·max|h_ij| 时 W.VALIDATION.SYMMETRIZED）；正定性用 Cholesky 检验（与 linalg.decomp.chol 同一内核），失败报 E.DOMAIN.NOT_POSITIVE_DEFINITE。有限的 lb、ub 化为不等式行 −x_j ≤ −lb_j、x_j ≤ ub_j。原始有效集法：可行起点由两阶段单纯形（LP 内核，零目标）给出；每步解等式约束的 KKT 系统（LU 内核），工作集的独立性用 QR 内核检验；步长取阻挡约束；s = 0 时最负的不等式乘子出集，全部 ≥ 0 即最优。乘子按 MATLAB 约定：Hx + f + Aᵀλ_ineqlin + Aeqᵀλ_eqlin − λ_lower + λ_upper = 0。KKT 残差相对数据尺度 ≤ 1e-9",
 [{"type":"textbook","cite":"J. Nocedal, S. J. Wright, Numerical Optimization, 2nd ed., Springer 2006, §16.5（有效集法）"},
  {"type":"textbook","cite":"R. Fletcher, Practical Methods of Optimization, 2nd ed., Wiley 1987, §10.3"}],
 "qp::solve (primal active set; LP start; LU / QR kernels)","T1",{"max_variables":500,"max_iterations":100000},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.NON_FINITE","E.DOMAIN.NOT_POSITIVE_DEFINITE","E.DOMAIN.INFEASIBLE","E.NUMERICAL.NO_CONVERGENCE","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.VALIDATION.SYMMETRIZED"],sparse={},ver=V426,backend=BACK_NUM("qp::solve"))
qp_in=ins("optim.quadratic.quadprog",{"H":ROWS,"f":VEC,"A":ROWS,"b":VEC,"Aeq":ROWS,"beq":VEC,"lb":BND,"ub":BND},["H","f"],ver=V426)
qp_out=outs("optim.quadratic.quadprog",{"x":{"type":"array"},"fval":{"type":["number","string"]},"lambda":{"type":"object","description":"乘子（MATLAB 约定）：Hx + f + Aᵀ·ineqlin + Aeqᵀ·eqlin − lower + upper = 0；ineqlin、lower、upper ≥ 0"},
 "iterations":{"type":"integer"},"bounds_used":{"type":"object","description":"实际使用的 lb、ub（缺省为 ±Inf）"},"symmetrized":{"type":"boolean","description":"H 是否因不对称而被替换为 (H + Hᵀ)/2"}},
 ["x","fval","lambda","iterations","bounds_used","symmetrized"],ver=V426)
fmb=man("optim.scalar.fminbnd","Bounded scalar minimization","在区间 [x1, x2] 上求单变量函数的极小（= MATLAB fminbnd）：f 用 3.15 的表达式语言写。Brent 方法（黄金分割 + 抛物插值，FMM fmin，MATLAB fminbnd 的算法），容差缺省同 MATLAB（tol_x = 1e-4，求值上限 500）。结果只是局部极小：之后在 101 个等距点（含两端点）上探测 f，发现更低的点时警告并给出该点。","analysis",["optimization","fminbnd","scalar","minimization","brent","golden-section"],
 ["f 在区间上连续","x1 < x2"],["全局极小的保证（只给局部极小，并做网格探测）","多变量（optim.local.fminsearch、fmincon）","不连续的 f"],
 "Brent 极小化（Brent 1973 Ch. 5；Forsythe–Malcolm–Moler fmin；MATLAB fminbnd）：c = (3 − √5)/2，x = v = w = x1 + c(x2 − x1)；tol1 = √ε·|x| + tol_x/3，tol2 = 2·tol1；|x − (a + b)/2| ≤ tol2 − (b − a)/2 时停止；抛物步满足 |p| < |q·r/2| 且落在 (a, b) 内时采用，否则黄金分割步；步长至少 tol1。之后：x ± 3·tol1 两点的局部探测（FB-5），再在 p_k = x1 + k·h_g（h_g = (x2 − x1)/100，k = 0 … 99）与 p_100 = x2 上的全局探测（FB-4），共 103 次求值，不计入 evaluations；非有限的探测值跳过",
 [{"type":"textbook","cite":"R. P. Brent, Algorithms for Minimization without Derivatives, Prentice-Hall 1973, Ch. 5"},
  {"type":"textbook","cite":"G. E. Forsythe, M. A. Malcolm, C. B. Moler, Computer Methods for Mathematical Computations, Prentice-Hall 1977, §8.2（fmin）"}],
 "bracket::fmin (Brent golden section + parabolic)","T2",{"max_evaluations":500,"max_expression_length":4096,"probe_points":101},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.RANGE","E.VALIDATION.EXPRESSION","E.NUMERICAL.NON_FINITE_EVALUATION","E.NUMERICAL.NO_CONVERGENCE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.ACCURACY.BETTER_POINT_FOUND"],sparse={},ver=V426,backend=BACK_NUM("bracket::fmin"))
fmb_in=ins("optim.scalar.fminbnd",{"expression":EXPR,"variable":dict(NAME,default="x",**{"x-aeoi-provenance":"convention"}),"params":PARAMS,
 "interval":{"type":"array","items":{"type":"number"},"minItems":2,"maxItems":2,"x-aeoi-provenance":"supplied"},
 "tol_x":{"type":"number","exclusiveMinimum":0,"default":1e-4,"x-aeoi-provenance":"convention"},
 "max_evaluations":{"type":"integer","minimum":1,"maximum":100000,"default":500,"x-aeoi-provenance":"convention"}},["expression","interval"],ver=V426)
fmb_out=outs("optim.scalar.fminbnd",{"x":{"type":"number"},"fval":{"type":"number"},"interval":{"type":"array","description":"回显 [x1, x2]"},
 "final_bracket":{"type":"array","description":"Brent 结束时的 [a, b]：f 在区间上单峰时极小点在其中"},"iterations":{"type":"integer"},"evaluations":{"type":"integer","description":"Brent 的求值次数（不含之后的探测）"},
 "tol_x":{"type":"number"},"max_evaluations":{"type":"integer"},"best_probe":{"type":"object","description":"探测点中 f 最小的点 {x, f}"}},
 ["x","fval","interval","final_bracket","iterations","evaluations","tol_x","max_evaluations","best_probe"],ver=V426)
B3.update({"optim.quadratic.quadprog":(qpm,qp_in,qp_out),"optim.scalar.fminbnd":(fmb,fmb_in,fmb_out)})
DESC.update({"optim.quadratic.quadprog":{"H":"二次项矩阵 [n, n]（每行一个数组），对称正定；不对称时取 (H + Hᵀ)/2","f":"一次项系数 [n]","A":"不等式约束矩阵，每行一个约束 A·x ≤ b","b":"不等式右端","Aeq":"等式约束矩阵","beq":"等式右端","lb":"下界 [n]，无界写 \"-Inf\"；缺省全部无下界（同 MATLAB）","ub":"上界 [n]，无界写 \"Inf\""},
 "optim.scalar.fminbnd":{"expression":"f(x)，3.15 表达式语言；求极小","variable":"自变量名（缺省 x）","params":"参数名 → 数值","interval":"搜索区间 [x1, x2]，x1 < x2（端点本身不被 Brent 求值，同 MATLAB）","tol_x":"x 的绝对容差（缺省 1e-4，同 MATLAB TolX）","max_evaluations":"Brent 的求值上限（缺省 500，同 MATLAB MaxFunEvals）"}})
# =====================================================================================  batch 7 (v0.4.31): care, dare, kalman
V431="0.4.0"
R_AL={"type":"textbook","cite":"P. Lancaster, L. Rodman, Algebraic Riccati Equations, Oxford 1995"}
R_SIGN=[{"type":"paper","cite":"J. D. Roberts, Linear model reduction and solution of the algebraic Riccati equation by use of the sign function, Int. J. Control 32(4), 1980","doi":"10.1080/00207178008922881"},
 {"type":"paper","cite":"D. L. Kleinman, On an iterative technique for Riccati equation computations, IEEE TAC 13(1), 1968","doi":"10.1109/TAC.1968.1098829"}]
R_SDA=[{"type":"paper","cite":"E. K.-W. Chu, H.-Y. Fan, W.-W. Lin, A structure-preserving doubling algorithm for continuous-time algebraic Riccati equations, Linear Algebra Appl. 396, 2005","doi":"10.1016/j.laa.2004.10.010"},
 {"type":"paper","cite":"G. A. Hewer, An iterative technique for the computation of the steady state gains for the discrete optimal regulator, IEEE TAC 16(4), 1971","doi":"10.1109/TAC.1971.1099755"}]
ARE_ERR=["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.NOT_SYMMETRIC","E.VALIDATION.SPARSE_STRUCTURE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN",
 "E.DOMAIN.R_NOT_POSITIVE_DEFINITE","E.DOMAIN.NOT_STABILIZABLE"]
ARE_W=["W.NUMERICAL.LARGE_RESIDUAL","W.NUMERICAL.NEAR_UNCONTROLLABLE","W.NUMERICAL.ILL_CONDITIONED","W.VALIDATION.SYMMETRIZED","W.PERFORMANCE.SPARSE_DENSIFIED"]
ARE_SP={p:{"policy":"densify","max_dense_elements":1000000} for p in ["/A","/B","/Q","/R","/S"]}
BACK_ARE=lambda r:{"library":"aeoi-control (pure Rust) + nalgebra 0.33","routine":r,"binding":"native","license":"MIT OR Apache-2.0"}
care=man("control.math.care","Continuous algebraic Riccati equation","求连续代数 Riccati 方程 AᵀX + XA − (XB + S)R⁻¹(BᵀX + Sᵀ) + Q = 0 的稳定化解 X（= MATLAB care/icare 的基本形式），并给出增益 K = R⁻¹(BᵀX + Sᵀ) 与闭环特征值 L = eig(A − BK)。Q 可以不定（与 lqr 不同）；R 必须对称正定。",
 "utility",["matrix-equation","riccati","care","lti"],
 ["A [n,n]、B [n,m]、Q [n,n] 对称、R [m,m] 对称正定、S [n,m]（缺省 0）","(A,B) 可镇定","Hamiltonian 矩阵在虚轴上无特征值","联合权重 [[Q,S],[Sᵀ,R]] 半正定时稳定化解一定存在（且 X ⪰ 0）；不定时可能不存在（AR-3）"],
 ["描述子形式 E ≠ I、icare 的 G 项（以后的版本）","R 不定的方程（H∞ 的一般形式）","大规模稀疏（低秩 Newton–ADI）","最优控制设计本身（用 control.design.lqr，结果相同但输出名为 S、closed_loop_poles）"],
 "与 control.design.lqr 同一求解流程与同一 Riccati 内核：消去交叉项（Ā = A − BR⁻¹Sᵀ，Q̄ = Q − SR⁻¹Sᵀ，G = BR⁻¹Bᵀ），PBH 可镇定性检验，辛平衡后的虚轴检验（怀疑时用 (Q̄, Ā) 的 PBH 确认），Hamiltonian 的矩阵符号函数（行列式缩放 Newton）求稳定不变子空间，K 型 Newton–Kleinman 缺陷校正（补偿残差 Dot2），最后要求 A − BK 稳定",
 [R_AL]+R_SIGN,"riccati::care_sign + care_newton_kleinman (shared with lqr)","T2",{"max_states":200,"max_states_for_refinement":200,"max_sign_iterations":100,"max_newton_iterations":20},
 ARE_ERR+["E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG","E.NUMERICAL.NO_CONVERGENCE","E.NUMERICAL.SINGULAR"]+TAIL_ERR,ARE_W,sparse=ARE_SP,ver=V431,backend=BACK_ARE("riccati::care_sign + care_newton_kleinman (shared with lqr)"))
ARE_IN={"A":M,"B":M,"Q":M,"R":M,"S":M,
 "symmetry_tolerance":{"type":"number","exclusiveMinimum":0,"default":1e-10,"x-aeoi-provenance":"convention"}}
care_in=ins("control.math.care",ARE_IN,["A","B","Q","R"],{"x-aeoi-shape-constraints":["A: [n,n]","B: [n,m]","Q: [n,n]","R: [m,m]","S: [n,m]，缺省为 0"]},ver=V431)
ARE_OUT={"X":dict(M,description="[n,n] 对称；稳定化解（A − BK 的特征值全部在左半平面 / 单位圆内）"),"K":dict(M,description="[m,n] 增益"),
 "L":dict(M,description="c128 向量 [n]，eig(A − BK)，按实部升序、虚部降序"),"weight_psd":{"type":"boolean","description":"联合权重 [[Q,S],[Sᵀ,R]] 是否半正定（是则 X ⪰ 0 为定理，trust.checks.X_psd 为后置条件；否则 X_psd 为 null）"}}
care_out=outs("control.math.care",ARE_OUT,["X","K","L","weight_psd"],ver=V431)
dare=man("control.math.dare","Discrete algebraic Riccati equation","求离散代数 Riccati 方程 AᵀXA − X − (AᵀXB + S)(BᵀXB + R)⁻¹(BᵀXA + Sᵀ) + Q = 0 的稳定化解 X（= MATLAB dare/idare 的基本形式），并给出增益 K = (BᵀXB + R)⁻¹(BᵀXA + Sᵀ) 与闭环特征值 L = eig(A − BK)。Q 可以不定（与 dlqr 不同）；R 必须对称正定。",
 "utility",["matrix-equation","riccati","dare","lti","discrete-time"],
 ["A [n,n]、B [n,m]、Q [n,n] 对称、R [m,m] 对称正定、S [n,m]（缺省 0）","(A,B) 可镇定（|λ| ≥ 1 的模态可控）","辛矩阵束在单位圆上无特征值","联合权重半正定时稳定化解一定存在（且 X ⪰ 0）；不定时可能不存在（AR-3）"],
 ["描述子形式 E ≠ I、idare 的其他推广（以后的版本）","R 不定的方程","最优控制设计本身（用 control.design.dlqr）"],
 "与 control.design.dlqr 同一求解流程与同一 Riccati 内核：消去交叉项，|λ| ≥ 1 模态的 PBH 可镇定性检验，单位圆上不被 Q̄ 观测的模态检验，结构保持倍增算法 SDA，至多 3 步 Newton–Hewer 修正（闭环离散 Lyapunov 方程用 Bartels–Stewart），最后要求 A − BK 的谱半径 < 1",
 [R_AL]+R_SDA,"riccati::sda + newton_hewer (shared with dlqr)","T2",{"max_states":200,"max_sda_iterations":100},
 ARE_ERR+["E.DOMAIN.SYMPLECTIC_UNIT_CIRCLE_EIG","E.NUMERICAL.NO_CONVERGENCE","E.NUMERICAL.SINGULAR"]+TAIL_ERR,ARE_W,sparse=ARE_SP,ver=V431,backend=BACK_ARE("riccati::sda + newton_hewer (shared with dlqr)"))
dare_in=ins("control.math.dare",ARE_IN,["A","B","Q","R"],{"x-aeoi-shape-constraints":["A: [n,n]","B: [n,m]","Q: [n,n]","R: [m,m]","S: [n,m]，缺省为 0"]},ver=V431)
dare_out=outs("control.math.dare",ARE_OUT,["X","K","L","weight_psd"],ver=V431)
kal=man("control.design.kalman","Steady-state Kalman estimator","设计稳态 Kalman 滤波器（= MATLAB kalman / lqe / dlqe）：系统 ẋ = Ax + Bu + Gw、y = Cx + v（离散 x[k+1] = Ax[k] + Bu[k] + Gw[k]），E[wwᵀ] = Qn、E[vvᵀ] = Rn、E[wvᵀ] = Nn。返回估计器增益 L、稳态估计误差协方差 P 与估计器极点 eig(A − LC)；离散时另给新息增益 M 与量测更新后的协方差 Z。",
 "design",["estimation","kalman","riccati","lti","observer"],
 ["A [n,n]、C [p,n]、G [n,w]（缺省 I）、Qn [w,w]、Rn [p,p] 对称正定、Nn [w,p]（缺省 0）","[[Qn,Nn],[Nnᵀ,Rn]] 半正定（是协方差）","(C,A) 可检测","过程噪声激励虚轴（离散：单位圆）上的全部模态"],
 ["时变或有限时域 Kalman 滤波","非线性系统（EKF/UKF）","量测含过程噪声直通项（H ≠ 0）","估计器的状态空间实现 kest（用返回的 L 自行组装）"],
 "对偶 Riccati 问题：Ad = Aᵀ、Bd = Cᵀ、Qd = G·Qn·Gᵀ、Rd = Rn、Nd = G·Nn，连续用 control.math.care（= lqr）的求解流程，离散用 control.math.dare（= dlqr）的求解流程，同一 Riccati 内核。L = Kdᵀ：连续 L = (PCᵀ + GNn)Rn⁻¹；离散 L = (APCᵀ + GNn)(CPCᵀ + Rn)⁻¹（预测型增益，x̂[k+1|k] = Ax̂[k|k−1] + Bu[k] + L(y[k] − Cx̂[k|k−1])）。离散另给 M = PCᵀ(CPCᵀ + Rn)⁻¹、Z = P − M·C·P（Nn 只影响时间更新，不影响量测更新）。对偶问题的错误与警告映射回本算子的输入（KF-6）",
 [{"type":"paper","cite":"R. E. Kalman, R. S. Bucy, New results in linear filtering and prediction theory, J. Basic Eng. 83(1), 1961","doi":"10.1115/1.3658902"},
  {"type":"textbook","cite":"B. D. O. Anderson, J. B. Moore, Optimal Filtering, Prentice-Hall 1979"},R_AL],
 "riccati (dual care / dare pipelines)","T2",{"max_states":200,"max_states_for_refinement":200,"max_sign_iterations":100,"max_newton_iterations":20,"max_sda_iterations":100},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.NOT_SYMMETRIC","E.VALIDATION.SPARSE_STRUCTURE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN",
  "E.DOMAIN.R_NOT_POSITIVE_DEFINITE","E.DOMAIN.COVARIANCE_NOT_PSD","E.DOMAIN.NOT_DETECTABLE","E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG","E.DOMAIN.SYMPLECTIC_UNIT_CIRCLE_EIG","E.NUMERICAL.NO_CONVERGENCE","E.NUMERICAL.SINGULAR"]+TAIL_ERR,
 ["W.NUMERICAL.LARGE_RESIDUAL","W.NUMERICAL.NEAR_UNDETECTABLE","W.NUMERICAL.ILL_CONDITIONED","W.VALIDATION.SYMMETRIZED","W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={p:{"policy":"densify","max_dense_elements":1000000} for p in ["/A","/C","/G","/Qn","/Rn","/Nn"]},ver=V431,backend=BACK_ARE("riccati (dual care / dare pipelines)"))
kal_in=ins("control.design.kalman",{"A":M,"C":M,"G":M,"Qn":M,"Rn":M,"Nn":M,
 "type":{"enum":["continuous","discrete"],"default":"continuous"},
 "symmetry_tolerance":{"type":"number","exclusiveMinimum":0,"default":1e-10,"x-aeoi-provenance":"convention"}},["A","C","Qn","Rn"],
 {"x-aeoi-shape-constraints":["A: [n,n]","C: [p,n]","G: [n,w]，缺省 I（w = n）","Qn: [w,w]","Rn: [p,p]","Nn: [w,p]，缺省为 0"]},ver=V431)
kal_out=outs("control.design.kalman",{"L":dict(M,description="[n,p] 估计器增益（离散为预测型增益）"),"P":dict(M,description="[n,n] 稳态估计误差协方差（离散：先验协方差 P[k|k−1]）"),
 "poles":dict(M,description="c128 向量 [n]，eig(A − LC)，按实部升序、虚部降序"),
 "M":{"oneOf":[{"type":"null"},dict(M,description="离散：[n,p] 新息增益 PCᵀ(CPCᵀ+Rn)⁻¹；连续为 null")]},
 "Z":{"oneOf":[{"type":"null"},dict(M,description="离散：[n,n] 量测更新后的协方差 P[k|k]；连续为 null")]},
 "type":{"enum":["continuous","discrete"]}},["L","P","poles","M","Z","type"],ver=V431)
B3.update({"control.math.care":(care,care_in,care_out),"control.math.dare":(dare,dare_in,dare_out),"control.design.kalman":(kal,kal_in,kal_out)})
ARE_D={"A":"状态矩阵 A，[n,n]","B":"输入矩阵 B，[n,m]","Q":"Q，[n,n] 对称；可以不定（与 lqr/dlqr 不同）","R":"R，[m,m] 对称正定（标量写成 [1,1]）","S":"交叉项 S，[n,m]，缺省为 0（MATLAB care/icare 的 S）","symmetry_tolerance":"Q、R 的相对对称容差（缺省 1e-10）：超出报 E.VALIDATION.NOT_SYMMETRIC，范围内对称化并给 W.VALIDATION.SYMMETRIZED"}
DESC.update({"control.math.care":dict(ARE_D),"control.math.dare":dict(ARE_D,A="离散状态矩阵 A，[n,n]"),
 "control.design.kalman":{"A":"状态矩阵 A，[n,n]","C":"量测矩阵 C，[p,n]（y = Cx + v）","G":"过程噪声输入矩阵 G，[n,w]；缺省 I（噪声直接加在每个状态上，w = n）",
  "Qn":"过程噪声协方差 E[wwᵀ]，[w,w]，对称半正定；必须来自用户或题目","Rn":"量测噪声协方差 E[vvᵀ]，[p,p]，对称正定；必须来自用户或题目","Nn":"互协方差 E[wvᵀ]，[w,p]，缺省为 0",
  "type":"continuous（缺省）或 discrete；离散时 A、C 是采样系统的矩阵，返回预测型增益 L 以及 M、Z","symmetry_tolerance":"Qn、Rn 的相对对称容差（缺省 1e-10）"}})

# ---- v0.4.32: signal.filter.filtfilt (kernel filter), signal.design.freqz (kernels freqresp, filter)
V432="0.4.0"
FILT_ERR=["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.VALIDATION.OPTION_CONFLICT","E.VALIDATION.ZERO_DENOMINATOR"]
DSPREF=[{"type":"textbook","cite":"A. V. Oppenheim, R. W. Schafer, Discrete-Time Signal Processing, 3rd ed., Pearson 2010, §5.1（频率响应）、§5.7（零相位）"},
  {"type":"paper","cite":"F. Gustafsson, Determining the initial states in forward-backward filtering, IEEE Trans. Signal Processing 44(4), 1996","doi":"10.1109/78.492552"}]
ff=man("signal.filter.filtfilt","Zero-phase forward-backward filtering","零相位滤波（= MATLAB filtfilt）：信号先正向、再反向通过同一个 IIR/FIR 滤波器，相位抵消，幅度响应为 |H|²，阶数加倍。两端按 MATLAB 的方式处理：奇对称延拓 3·(nfilt − 1) 个样本（sos 为 3·阶数），初始状态取稳态值乘首样本，减小边缘的暂态。滤波器给 b/a 或 sos（同 signal.filter.filter），x 每行一个通道。","analysis",["signal","filter","filtfilt","zero-phase","iir"],
 ["x 为 [n] 或 [k, n]，n > 延拓长度","b/a 或 sos 恰好给出一种","滤波器在 z = 1 处有稳态（|Σa| > 4·m·u·Σ|a|，FF-2）"],
 ["实时 / 因果滤波（filtfilt 用到未来的样本；用 signal.filter.filter）","Gustafsson 初值或 scipy 的缺省延拓（结果在两端与本算子不同）"],
 "延拓：nfact = max(1, 3·(nfilt − 1))，nfilt = max(len(b), len(a))；sos 为 3·(2L)。左端 2·x₀ − x[nfact … 1]，右端 2·x_{N−1} − x[N−2 … N−1−nfact]。初始状态 zi：常数输入 1 的稳态（转置直接 II 型：G = Σb/Σa，z 由末项向前递推），正向时乘延拓序列首样本，反向时乘反序序列首样本；sos 逐节，各节乘本节输入的首样本（同 MATLAB）。两次都是 signal.filter.filter 的转置直接 II 型内核；后置条件按 FL-4 检查两次递推的差分方程",
 DSPREF,"filter::filtfilt (odd extension, steady-state zi, transposed DF-II twice)","T2",{"max_samples":10000000},
 FILT_ERR+["E.DOMAIN.NO_STEADY_STATE","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],["W.DOMAIN.UNSTABLE_SYSTEM"],sparse={},ver=V432,backend=BACK_NUM("filter::filtfilt"))
ff_in=ins("signal.filter.filtfilt",{"x":M,"b":{"type":"array","items":{"type":"number"},"minItems":1},"a":{"type":"array","items":{"type":"number"},"minItems":1},"sos":M},["x"],
 {"x-aeoi-shape-constraints":["x: [n] 或 [k, n]，n > nfact","sos: [L, 6]"]},ver=V432)
ff_out=outs("signal.filter.filtfilt",{"y":dict(M,description="零相位输出，形状同 x"),"form":{"enum":["ba","sos"]},"pad_length":{"type":"integer","description":"每端延拓的样本数 nfact"},"padding":{"enum":["odd"]}},["y","form","pad_length","padding"],ver=V432)
fz_=man("signal.design.freqz","Frequency response of a digital filter","数字滤波器的频率响应（= MATLAB freqz）：H(e^{jω}) = B(e^{jω})/A(e^{jω})。滤波器给 b/a 或 sos。缺省同 MATLAB：[0, π) 上 512 个等距点（不含 π）；可给点数 n、whole = true（[0, 2π)）、采样率 fs（另返回 Hz），或显式的频点 w。返回复数 h、幅度（dB）与展开的相位（rad），每点带相对误差界；直接用 Horner 求值（不用 FFT），结果确定。","analysis",["signal","filter","freqz","frequency-response","dsp"],
 ["b/a 或 sos 恰好给出一种","频点不落在单位圆上的极点上"],["模拟滤波器的频率响应（用 control.lti.bode 或 freqs，以后）","群延迟（grpdelay，以后）"],
 "频点：ω_k = π·k/n（whole 时 2π·k/n），k = 0 … n − 1，计算顺序为 (π·k)/n；给 fs 时 f_k = ω_k·fs/(2π)；显式 w 的单位为 rad/sample（给了 fs 时为 Hz，ω = 2π·f/fs）。z = e^{jω}（cos、sin 经编入的数学库）。b、a 补齐到同长，作为 z 的降幂多项式用 Horner 求值，带一阶相对误差界 γ(2m)·Σ|c_i|/|P(z)|（与 control.lti.bode 的 tf 路径同一内核）；sos 为各节之积，界相加。分子、分母的界分开计算：分母的界 ≥ 1/2 时为极点，E.NUMERICAL.POLE_ON_GRID；分母的界 > 1e-6 时 W.NUMERICAL.NEAR_POLE；分子的界 ≥ 1/2（频点在数值上落在单位圆上的零点上：e^{jω} 不精确，h 只是舍入量级的小数）或响应恰为 0 时 W.NUMERICAL.ZERO_ON_GRID，恰为 0 时幅度 −Inf dB、相位 NaN。相位按 bode BD-6 展开（NaN 点不更新参考），单位 rad",
 DSPREF[:1],"freqresp::tf_point (Horner with error bound)","T1",{"max_points":1000000},
 FILT_ERR+["E.NUMERICAL.POLE_ON_GRID","E.RESOURCE.OUTPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],["W.NUMERICAL.NEAR_POLE","W.NUMERICAL.ZERO_ON_GRID"],sparse={},ver=V432,backend=BACK_NUM("freqresp::tf_point"))
fz_in=ins("signal.design.freqz",{"b":{"type":"array","items":{"type":"number"},"minItems":1},"a":{"type":"array","items":{"type":"number"},"minItems":1},"sos":M,
 "n":{"type":"integer","minimum":1,"default":512,"x-aeoi-provenance":"convention"},"whole":{"type":"boolean","default":False,"x-aeoi-provenance":"convention"},
 "fs":{"type":"number","exclusiveMinimum":0,"x-aeoi-provenance":"supplied"},"w":{"type":"array","items":{"type":"number"},"minItems":1,"x-aeoi-provenance":"supplied"}},[],ver=V432)
fz_out=outs("signal.design.freqz",{"h":dict(M,description="复数频率响应 [K]（c128）"),"w":dict(M,description="频点（rad/sample）"),"f":{"description":"频点（Hz）；没给 fs 时为 null"},
 "magnitude_db":dict(M,description="20·log10|h|；零点处为 \"-Inf\""),"phase":dict(M,description="展开的相位（rad，按 bode BD-6）；零点处为 \"NaN\""),
 "grid":{"type":"object","description":"回显：n、whole，或 explicit"},"error_bound":dict(M,description="逐点相对误差界")},["h","w","f","magnitude_db","phase","grid","error_bound"],ver=V432)
B3.update({"signal.filter.filtfilt":(ff,ff_in,ff_out),"signal.design.freqz":(fz_,fz_in,fz_out)})
DESC.update({"signal.filter.filtfilt":{"x":"输入信号 [n]，或 [k, n]（每行一个通道）；n 必须大于延拓长度 nfact","b":"分子系数，z⁻¹ 升幂（同 MATLAB）","a":"分母系数，z⁻¹ 升幂，a[0] ≠ 0","sos":"二阶节 [L, 6]，每行 [b0 b1 b2 a0 a1 a2]（高阶滤波器优先用它）"},
 "signal.design.freqz":{"b":"分子系数，z⁻¹ 升幂","a":"分母系数，z⁻¹ 升幂（缺省 [1]，FIR）","sos":"二阶节 [L, 6]","n":"频点数（缺省 512，同 MATLAB）","whole":"true：[0, 2π)；false（缺省）：[0, π)","fs":"采样率（Hz，可选）：给了就另返回 f（Hz），显式 w 也按 Hz 理解","w":"显式频点（rad/sample；给了 fs 时为 Hz）；与 n、whole 互斥"}})

# ---- v0.4.33: signal.design.cheby1 / cheby2 (kernel iir, same pipeline and checks as butter)
V433="0.4.0"
CHEB_REF=[{"type":"textbook","cite":"A. V. Oppenheim, R. W. Schafer, Discrete-Time Signal Processing, 3rd ed., Pearson 2010, §7.2"},
  {"type":"textbook","cite":"T. W. Parks, C. S. Burrus, Digital Filter Design, Wiley 1987, Ch. 7"},
  {"type":"textbook","cite":"L. B. Jackson, Digital Filters and Signal Processing, 3rd ed., Kluwer 1996, §8.3（切比雪夫原型）"}]
CHEB_ERR=["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.RANGE","E.VALIDATION.OPTION_CONFLICT","E.DOMAIN.ABOVE_NYQUIST","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"]
CHEB_COMMON="频率变换 lp2lp / lp2hp / lp2bp / lp2bs（零极点形式，scipy 约定）；数字：预畸变 w = 4·tan(π·Wn/2) 后做双线性变换（fs = 2），与 signal.design.butter 同一内核与同一流程。ε² = 10^(r/10) − 1 用 expm1 计算（小 r 时 10^(r/10) − 1 直接相减会丢有效数字）。b/a 由零极点展开；sos 配对同 butter"
c1=man("signal.design.cheby1","Chebyshev type I filter design","设计切比雪夫 I 型滤波器（= MATLAB cheby1）：通带等波纹（波纹 passband_ripple_db = MATLAB 的 Rp，dB），阻带单调。低通、高通、带通、带阻；数字（缺省）或模拟。截止频率是通带边缘：在那里 |H| 降到 −Rp dB（不是 −3 dB）。截止频率与 butter 同样必须显式给出：数字用 cutoff_hz + sample_rate_hz 或 cutoff_normalized（= MATLAB 的 Wn，1 = Nyquist），模拟用 cutoff_rad_s 或 cutoff_hz。结果同时给出 z/p/k、sos 与 b/a（高阶时 b/a 可能失去精度，会警告）。偶数阶时直流增益为 −Rp dB，奇数阶为 0 dB。","design",["signal","filter","chebyshev","iir","cheby1"],
 ["order、passband_ripple_db 与截止频率由调用方给出","数字：0 < 截止频率 < Nyquist","带通/带阻：[下限, 上限]，下限 < 上限"],
 ["切比雪夫 II 型（用 signal.design.cheby2）","椭圆、贝塞尔设计","按指标自动选阶（cheb1ord）"],
 "模拟原型 p_m = −sinh(μ + iπm/(2n))，m = −n+1, −n+3, …, n−1，μ = asinh(1/ε)/n，k = Re Π(−p)，偶数阶再除以 √(1 + ε²)（同 scipy cheb1ap、MATLAB cheb1ap）；"+CHEB_COMMON,
 CHEB_REF,"filter::cheby1 (prototype + zpk transforms + bilinear)","T1",{"max_order":30},CHEB_ERR,["W.NUMERICAL.ILL_CONDITIONED"],sparse={},ver=V433,backend=BACK_NUM("iir::cheb1ap + design"))
c2=man("signal.design.cheby2","Chebyshev type II filter design","设计切比雪夫 II 型滤波器（= MATLAB cheby2）：通带单调，阻带等波纹（最小衰减 stopband_attenuation_db = MATLAB 的 Rs，dB）。低通、高通、带通、带阻；数字（缺省）或模拟。注意：截止频率是阻带边缘（同 MATLAB、scipy）：在那里衰减首次达到 Rs dB；它与 butter、cheby1 的截止频率含义不同，结果里 edge_meaning = stopband_edge。截止频率必须显式给出，写法同 butter。结果同时给出 z/p/k、sos 与 b/a。","design",["signal","filter","chebyshev","iir","cheby2"],
 ["order、stopband_attenuation_db 与截止频率（阻带边缘）由调用方给出","数字：0 < 截止频率 < Nyquist","带通/带阻：[下限, 上限]，下限 < 上限"],
 ["切比雪夫 I 型（用 signal.design.cheby1）","按通带边缘指定的设计（先用 cheb2ord 换算，以后）","按指标自动选阶（cheb2ord）"],
 "模拟原型：零点 i/sin(πm/(2n))（m = −n+1, …, n−1，奇数阶去掉 m = 0），极点 1/(sinh μ·Re q + i cosh μ·Im q)，q = −exp(iπm/(2n))，μ = asinh(ε)/n，k = Re(Π(−p)/Π(−z))（同 scipy cheb2ap）；"+CHEB_COMMON,
 CHEB_REF,"filter::cheby2 (prototype + zpk transforms + bilinear)","T1",{"max_order":30},CHEB_ERR,["W.NUMERICAL.ILL_CONDITIONED"],sparse={},ver=V433,backend=BACK_NUM("iir::cheb2ap + design"))
def _cheb_in(op,key):
    props=dict(bw_in["properties"])
    props[key]={"type":"number","exclusiveMinimum":0,"x-aeoi-provenance":"supplied","x-aeoi-unit":"dB"}
    return ins(op,props,["order",key],ver=V433)
c1_in=_cheb_in("signal.design.cheby1","passband_ripple_db")
c2_in=_cheb_in("signal.design.cheby2","stopband_attenuation_db")
def _cheb_out(op,key,meaning):
    props=dict(bw_out["properties"])
    props[key]={"type":"number","description":"回显（dB）"}
    props["edge_meaning"]={"enum":[meaning],"description":"截止频率的含义：passband_edge（|H| = −Rp dB）或 stopband_edge（|H| = −Rs dB）"}
    return outs(op,props,bw_out["required"]+[key,"edge_meaning"],ver=V433)
c1_out=_cheb_out("signal.design.cheby1","passband_ripple_db","passband_edge")
c2_out=_cheb_out("signal.design.cheby2","stopband_attenuation_db","stopband_edge")
B3.update({"signal.design.cheby1":(c1,c1_in,c1_out),"signal.design.cheby2":(c2,c2_in,c2_out)})
_bd=DESC["signal.design.butter"]
DESC.update({"signal.design.cheby1":{"order":_bd["order"],"type":_bd["type"],"domain":_bd["domain"],
  "cutoff_hz":"通带边缘（Hz）：|H| 在这里降到 −Rp dB（不是 −3 dB）；一个数，或带通/带阻的 [下限, 上限]；数字滤波器必须同时给 sample_rate_hz",
  "cutoff_normalized":"数字滤波器的归一化通带边缘（= MATLAB 的 Wn）：0 < Wn < 1，1 = Nyquist","cutoff_rad_s":"模拟滤波器的通带边缘（rad/s）",
  "sample_rate_hz":_bd["sample_rate_hz"],"passband_ripple_db":"通带波纹 Rp（dB，= MATLAB cheby1 的 Rp）：通带内 |H| 在 0 与 −Rp dB 之间起伏；必须来自用户或题目"},
 "signal.design.cheby2":{"order":_bd["order"],"type":_bd["type"],"domain":_bd["domain"],
  "cutoff_hz":"阻带边缘（Hz，同 MATLAB cheby2 的 Wn）：衰减在这里首次达到 Rs dB；不是通带边缘，也不是 −3 dB 点；一个数，或带通/带阻的 [下限, 上限]；数字滤波器必须同时给 sample_rate_hz",
  "cutoff_normalized":"数字滤波器的归一化阻带边缘（= MATLAB cheby2 的 Wn）：0 < Wn < 1，1 = Nyquist","cutoff_rad_s":"模拟滤波器的阻带边缘（rad/s）",
  "sample_rate_hz":_bd["sample_rate_hz"],"stopband_attenuation_db":"阻带最小衰减 Rs（dB，= MATLAB cheby2 的 Rs）：阻带内 |H| ≤ −Rs dB；必须来自用户或题目"}})
# ---- v0.4.36 (batch 8): control.lti.nyquist (pipeline frpipe: grid + evaluation shared with bode, loop algebra shared
#      with margin), control.lti.dcgain (kernel freqresp::dcgain shared with poles_zeros and step)
V436="0.4.0"
R_NYQ=[{"type":"textbook","cite":"G. F. Franklin, J. D. Powell, A. Emami-Naeini, Feedback Control of Dynamic Systems, 8th ed., Pearson 2019, §6.3（Nyquist 稳定判据）"},
  {"type":"textbook","cite":"K. J. Åström, R. M. Murray, Feedback Systems, 2nd ed., Princeton 2021, §10.2（Nyquist 判据、虚轴极点的缺口）"},
  {"type":"textbook","cite":"N. J. Higham, Accuracy and Stability of Numerical Algorithms, 2nd ed., SIAM 2002, §5.1","doi":"10.1137/1.9780898718027"}]
nyq=man("control.lti.nyquist","Nyquist response and stability count","计算 LTI 系统（tf/ss/zpk，SISO 或 MIMO，连续或离散）在给定频点上的 Nyquist 曲线点 G(jω) = Re + j·Im（= MATLAB nyquist 的 [re, im, w]），频点规则与求值同 control.lti.bode。SISO 时另给 Nyquist 稳定判据：开环不稳定极点数 P、闭环不稳定极点数 Z、L 对 −1 点的顺时针包围次数 N = Z − P，以及负单位反馈闭环是否稳定；虚轴（离散：单位圆）上的开环极点用缺口绕过、不计入 P。N 由一次与求根无关的辐角原理计算核对。",
 "analysis",["frequency-domain","stability","nyquist","lti"],
 ["system 为 proper","频率点为正、严格递增；离散系统 ω ≤ π/ts","稳定判据只对 SISO 开环 L、负单位反馈定义（MIMO 只给曲线点）","闭环特征根不在虚轴/单位圆上（否则曲线经过 −1 点，N 为 null）"],
 ["MIMO 广义 Nyquist 判据（det(I + L) 的包围次数，以后考虑）","正反馈或非单位反馈（先用 control.lti.feedback / series 组装 L）","带时滞的系统","自动选频（频点由调用方给出，同 bode）"],
 "曲线点：与 control.lti.bode 同一流程（freq_pipeline：频点校验、tf Horner / zpk 乘积 / ss 复 LU 求值与逐点误差界、极点落在频点上的判定）。稳定判据（SISO）：L 化为实系数 tf（zpk 展开，ss 用 ss2tf，与 control.analysis.margin 相同），P = roots(den) 中严格在不稳定区的个数，Z = roots(num + den) 中严格在不稳定区的个数（与 margin 的闭环判定同一代码），根到边界的距离 ≤ 1e-8（连续 |Re r| ≤ 1e-8·max(1, |r|)，离散 ||r| − 1| ≤ 1e-8）算在边界上；N = Z − P（顺时针）。核对：沿上半个带缺口的 Nyquist 围线（连续：jω，ω 从 0 到 ∞，ω = ∞ 处取 1 + L(∞)；离散：e^{jθ}，θ 从 0 到 π；边界极点处半径 1e-3·（到其他根的最小距离）的缺口伸入不稳定区）自适应二分跟踪 arg(1 + L)，每步 |Δarg| ≤ π/8，N_num = −Δarg/π，|N_num − N| ≤ 0.25 时 winding_consistent",
 R_NYQ,"freq_pipeline::evaluate + nyquist::winding","T3",{"max_frequency_points":100000,"max_states_for_svd_condition":64,"max_states":200,"max_winding_evaluations":200000},
 COMMON_LTI_ERR+["E.VALIDATION.GRID","E.VALIDATION.RANGE","E.DOMAIN.ABOVE_NYQUIST","E.NUMERICAL.POLE_ON_GRID"],
 ["W.NUMERICAL.NEAR_POLE","W.DOMAIN.NYQUIST_COUNT_UNAVAILABLE"]+LW,ver=V436,backend=BACK3("freq_pipeline::evaluate + nyquist::winding"))
nyq_in=ins("control.lti.nyquist",{"system":LTI,"frequency":json.loads(json.dumps(bode_in["properties"]["frequency"]))},["system","frequency"],ver=V436)
INTN={"oneOf":[{"type":"integer"},{"type":"null"}]}
nyq_out=outs("control.lti.nyquist",{"w":dict(Q,description="频率，unit 固定为 rad/s（Hz 输入会被换算）"),
 "real":dict(Q,description="Re G(jω)，shape [ny,nu,nw]，unit=1（离散 G(e^{jωts})）"),"imag":dict(Q,description="Im G(jω)，shape [ny,nu,nw]，unit=1"),
 "encirclements":dict(INTN,description="L 对 −1 点的顺时针包围次数 N = Z − P（SISO）；MIMO 或曲线经过 −1 点时为 null"),
 "open_loop_unstable_poles":dict(INTN,description="P：开环极点中严格在右半平面（离散：单位圆外）的个数；边界上的极点不计入"),
 "closed_loop_unstable_poles":dict(INTN,description="Z：负单位反馈闭环特征根中严格在不稳定区的个数"),
 "closed_loop_stable":{"oneOf":[{"type":"boolean"},{"type":"null"}],"description":"负单位反馈闭环是否稳定（与 control.analysis.margin 的 closed_loop_stable 同一判定）；MIMO 为 null"},
 "boundary_poles":dict(INTN,description="虚轴（离散：单位圆）上的开环极点个数（用缺口绕过）"),
 "contour":{"type":"object","description":"回显约定：kind（imaginary_axis / unit_circle）、边界极点的缺口方向、encirclement_direction = clockwise、relation = \"Z = N + P\""}},
 ["w","real","imag","encirclements","open_loop_unstable_poles","closed_loop_unstable_poles","closed_loop_stable","boundary_poles","contour"],ver=V436)
dcg=man("control.lti.dcgain","DC gain","计算 LTI 系统（tf/ss/zpk，SISO 或 MIMO）的稳态（DC）增益 G(0)（离散 G(z = 1)），= MATLAB dcgain。含积分器（离散：z = 1 的极点）的通道为 \"Inf\" 或 \"-Inf\"（符号取实轴上 s → 0⁺ / z → 1⁺ 的极限），0/0 为 \"NaN\"（D-2）。与 control.lti.poles_zeros 的 dcgain 字段、control.lti.step 的稳态值同一内核。",
 "analysis",["lti","dc-gain","steady-state"],
 ["system 为 proper"],["带时滞的系统","最小实现（不先做零极点对消；ss 的 A 奇异时逐通道按 zpk 求极限）","阶跃响应的终值是否达到（还要求稳定；用 control.lti.step / stepinfo）"],
 "kernels::freqresp::dcgain（D-2）：tf 先去掉分子分母共同的 s^k 因子（连续：两者末尾的精确 0），再求 num(s0)/den(s0)，den(s0) = 0 时为 ±Inf（符号同 num(s0)），0/0 为 NaN；zpk 在乘积形式中对消距 s0 ≤ 1e-12·(1 + |s0|) 的零极点，多余的零点给 0，多余的极点给 ±Inf（实轴 s0⁺ 一侧的极限）；ss：n = 0 为 D，1/κ₂(M) > 1e-13（M = s0·I − A）时 LU 解 MX = B，G = CX + D，否则逐通道 ss2zpk 后按 zpk 规则求极限（对消容差 1e-8）。核对：LU 路径的后向误差 ‖MX − B‖_F/(‖M‖_F‖X‖_F + ‖B‖_F)（E-11b），以及与频率响应内核在 s0 处的值比较",
 [R_KAI,{"type":"textbook","cite":"G. F. Franklin, J. D. Powell, A. Emami-Naeini, Feedback Control of Dynamic Systems, 8th ed., Pearson 2019, §3.1.6（终值定理与 DC 增益）"}],
 "freqresp::dcgain","T2",{"max_states":200},COMMON_LTI_ERR+["E.NUMERICAL.SINGULAR"],
 ["W.DOMAIN.INFINITE_DC_GAIN","W.DOMAIN.UNDEFINED_DC_GAIN"]+LW,ver=V436,backend=BACK3("freqresp::dcgain (shared with poles_zeros, step)"))
dcg_in=ins("control.lti.dcgain",{"system":LTI},["system"],ver=V436)
dcg_out=outs("control.lti.dcgain",{"dcgain":dict(Q,description="unit=1，shape [ny,nu]；可含 \"Inf\"/\"-Inf\"/\"NaN\"（R-2、D-2）"),
 "evaluated_at":{"type":"object","description":"{variable: \"s\" | \"z\", value: 0 | 1}"},
 "method":{"enum":["polynomial_evaluation_with_exact_cancellation","zpk_product_with_cancellation","D","D − C A⁻¹ B","D + C(I−A)⁻¹B","per_element_zpk_limit (A numerically singular)"]}},
 ["dcgain","evaluated_at","method"],ver=V436)
B3.update({"control.lti.nyquist":(nyq,nyq_in,nyq_out),"control.lti.dcgain":(dcg,dcg_in,dcg_out)})
DESC.update({"control.lti.nyquist":{"system":SYS_D+"。稳定判据把它当作开环 L（负单位反馈）","frequency":DESC["control.lti.bode"]["frequency"]},
 "control.lti.dcgain":{"system":SYS_D}})

# ---- v0.4.38 (batch 9): linalg.func.expm (shared Higham Padé-13 kernel), linalg.decomp.schur
#      (shared real Schur + rsf2csf), linalg.system.lstsq (shared Jacobi SVD + rank_decision with pinv/rank)
V438="0.4.0"
R_EXPM=[R_HIGHAM,{"type":"textbook","cite":"N. J. Higham, Functions of Matrices, SIAM 2008, ch.10（矩阵指数与 Fréchet 导数）","doi":"10.1137/1.9780898717778"}]
expm_=man("linalg.func.expm","Matrix exponential","矩阵指数 exp(A)（= MATLAB expm）。算法是 Higham 2005 的缩放平方 Padé 13 阶，与 control.lti.c2d / step / impulse / lsim 用的是同一段代码。后置条件 residual_small：交换残差 ‖A·E − E·A‖_F/(‖A‖_F·‖E‖_F) ≤ 1e-8（E-11b）；大于 1e-6 时报 E.NUMERICAL.NO_CONVERGENCE。谱落在大正半平面、结果超出 f64 时报 E.NUMERICAL.OVERFLOW。另给缩放次数与 κ_exp 的下界估计（由 Fréchet 导数在几个确定方向上的 2n 块恒等式得到）。","analysis",["linalg","expm","matrix-exponential"],
 ["A 为非空实方阵"],["矩阵对数（logm，d2c 需要，尚未实现）","复数矩阵","exp(tA) 的时间网格（用 c2d / step）"],
 "Higham 2005 Alg. 2.3：‖A‖₁ 不超过 θ₃/θ₅/θ₇/θ₉ 时用相应阶的 Padé，否则 s = ⌈log₂(‖A‖₁/θ₁₃)⌉ 次缩放，对 A/2ˢ 用 13 阶 Padé，再平方 s 次。Padé 的分母用与 linalg.system.solve 相同的 LU。κ_exp 的下界：对几个确定方向 E（A 本身、交错符号的全 1、一个坐标方向）构造 [[A, E],[0, A]] 的指数，(1,2) 块即 L(A, E)，取 ‖L‖_F·‖A‖_F/‖exp(A)‖_F 的最大值（n > 80 时不估，字段为 null）",
 R_EXPM,"linalg::expm (Higham 2005 Padé-13, shared with c2d/step/lsim/impulse)","T2",{"max_dimension":200},
 MAT_ERR[:4]+["E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.NUMERICAL.OVERFLOW","E.NUMERICAL.NO_CONVERGENCE"]+TAIL_ERR,
 ["W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={"/A":{"policy":"densify","max_dense_elements":40000}},ver=V438,det="bitwise",backend=BACK_NUM("expm::expm_checked (aeoi_core::linalg)"))
expm_in=ins("linalg.func.expm",{"A":M},["A"],{"x-aeoi-shape-constraints":["A: [n, n]"]},ver=V438)
expm_out=outs("linalg.func.expm",{"E":dict(M,description="exp(A)，[n, n]"),
 "method":{"const":"scaling_squaring_pade13"},
 "squarings":{"type":"integer","minimum":0,"description":"缩放平方的次数 s"},
 "condition_estimate":{"oneOf":[{"type":"number"},{"$ref":C+"NonFinite"},{"type":"null"}],"description":"κ_exp(A) 的下界估计；n > 80 或估计本身溢出时为 null / \"Inf\""}},
 ["E","method","squarings","condition_estimate"],ver=V438)
R_SCH=[{"type":"textbook","cite":"G. H. Golub, C. F. Van Loan, Matrix Computations, 4th ed., 2013, §7.5（Francis 双位移 QR、实 Schur 形）"},
 {"type":"software","cite":"LAPACK dlanv2（2×2 块的标准形）；MATLAB rsf2csf（实 Schur 形到复 Schur 形）"}]
sch=man("linalg.decomp.schur","Schur decomposition","实或复 Schur 分解（= MATLAB schur / schur(A,\"complex\")）：A = U·T·Uᴴ，实形式 T 为拟上三角（1×1 与 2×2 块），复形式 T 为上三角。2×2 块按 LAPACK dlanv2 标准形（复特征值块为 [[α, β], [γ, α]]，β > 0，βγ < 0）。不排序（没有 ordschur）。分解不唯一，比较时应比较不变量：重构残差、正交/酉性、拟上三角结构、对角块的特征值集合。与 linalg.decomp.eig 同一套实 Schur / rsf2csf 内核。","analysis",["linalg","schur","eigenvalues"],
 ["A 为非空实方阵"],["复矩阵的直接分解（输入目前只接受实矩阵；form = \"complex\" 给出复因子）","有序 Schur（ordschur，指定特征值顺序）","广义 Schur（qz）"],
 "实 Schur：Householder 化为 Hessenberg，Francis 双位移 QR（kernels::schur，预算不够时做确定性相似变换后重试，同 lti::schur_robust）。2×2 块随后按 dlanv2 标准化；每个 1×1 列把 U 中模最大的分量改为正。form = \"complex\"：在标准化后的实形式上做 rsf2csf（与 eig 同一函数）。后置条件 reconstructs（‖A − U T Uᴴ‖_F/‖A‖_F ≤ 100·n·u）与 orthogonal / unitary",
 R_SCH,"schur_robust + standardize_real_schur + rsf2csf","T2",{"max_dimension":400},
 MAT_ERR[:4]+["E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.VALIDATION.RANGE","E.NUMERICAL.NO_CONVERGENCE"]+TAIL_ERR,
 ["W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={"/A":{"policy":"densify","max_dense_elements":160000}},ver=V438,det="bitwise",backend=BACK_NUM("schur::real_schur + eig::rsf2csf"))
sch_in=ins("linalg.decomp.schur",{"A":M,"form":{"enum":["real","complex"],"default":"real","x-aeoi-provenance":"convention"}},["A"],{"x-aeoi-shape-constraints":["A: [n, n]"]},ver=V438)
sch_out=outs("linalg.decomp.schur",{"U":dict(M,description="正交（实）或酉（复）因子 [n, n]"),
 "T":dict(M,description="拟上三角（实）或上三角（复）因子 [n, n]；实形式的 2×2 块为 dlanv2 标准形"),
 "form":{"enum":["real","complex"],"description":"回显实际使用的形式"},
 "values":dict(M,description="对角块的特征值，按 T 的顺序（c128 [n]）；只是方便读取，比较时按集合匹配")},
 ["U","T","form","values"],ver=V438)
lsq=man("linalg.system.lstsq","Minimum-norm least squares","最小范数最小二乘解（= MATLAB lsqminnorm）：X 使 ‖A·X − B‖_F 最小，并在所有最小二乘解中取 ‖X‖_F 最小的那个。A 为 [m, n]（超定、欠定、秩亏均可），B 为 [m] 或 [m, k]。算法是与 linalg.matrix.pinv、linalg.subspace.rank 同一套单边 Jacobi SVD 与同一条秩判定（X-4c）：X = V_r·Σ_r⁻¹·U_rᵀ·B，阈值缺省 max(m, n)·eps(σ_max)，也可由调用方给出；阈值附近有奇异值时发 W.NUMERICAL.RANK_AMBIGUOUS，X 与 rank 不可依赖。","analysis",["linalg","least-squares","min-norm","lstsq","lsqminnorm"],
 ["A 为非空实矩阵 [m, n]，B 的行数等于 m"],["带约束的最小二乘（optim.lsq.lsqlin）","非线性最小二乘（optim.lsq.lsqnonlin / fit.nonlinear.lsqcurvefit）","稀疏迭代法（大型问题）"],
 "单边 Jacobi SVD（kernels::svd::svd_thin）与 rank_decision（与 pinv、rank 同一函数）：秩 r = #{σ_k > tol}，X = Σ_{k≤r} v_k·(u_kᵀ B)/σ_k。后置条件 residual_small：截断法方程残差 ‖A_rᵀ(A_r·X − B)‖_F / (‖A_r‖_F·(‖A_r·X − B‖_F + ‖A_r‖_F·‖X‖_F) + ‖B‖_F) ≤ 1e-8（A_r 为按相同秩截断的 SVD），大于 1e-6 时报 E.NUMERICAL.NO_CONVERGENCE；min_norm：X 在被丢掉的右奇异向量上的分量 ≤ 100·max(m, n)·u·max(1, σ_1/σ_r)。另给每个右端项的完整残差 ‖A x_j − b_j‖₂ 与 cond_r",
 SVD_REFS,"subspace::lstsq (Jacobi SVD, same rank cut as pinv)","T2",{"max_dimension":1000},
 RK_ERR,["W.NUMERICAL.RANK_AMBIGUOUS","W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={"/A":{"policy":"densify","max_dense_elements":1000000},"/B":{"policy":"densify","max_dense_elements":1000000}},ver=V438,det="bitwise",backend=BACK_NUM("subspace::lstsq"))
lsq_in=ins("linalg.system.lstsq",{"A":M,"B":M,"tol":TOL},["A","B"],{"x-aeoi-shape-constraints":["A: [m, n]","B: [m] 或 [m, k]"]},ver=V438)
lsq_out=outs("linalg.system.lstsq",{"X":dict(M,description="最小范数最小二乘解：B 为 [m] 时 [n]，B 为 [m, k] 时 [n, k]"),
 "residual_norms":dict(M,description="每个右端项的 ‖A x_j − b_j‖₂，shape [k]"),
 "rank":{"type":"integer"},"tol":{"type":"number"},"tol_source":{"enum":["default","supplied"]},
 "cond_r":{"description":"σ_1/σ_r（秩为 0 时为 null）"}},
 ["X","residual_norms","rank","tol","tol_source","cond_r"],ver=V438)
B3.update({"linalg.func.expm":(expm_,expm_in,expm_out),"linalg.decomp.schur":(sch,sch_in,sch_out),"linalg.system.lstsq":(lsq,lsq_in,lsq_out)})
DESC.update({"linalg.func.expm":{"A":"实方阵 [n, n]，row-major（MATLAB 是 column-major，先转置再展平）"},
 "linalg.decomp.schur":{"A":"实方阵 [n, n]，row-major（MATLAB 是 column-major，先转置再展平）","form":"\"real\"（缺省，拟上三角）或 \"complex\"（上三角复因子，= MATLAB schur(A, \"complex\")）"},
 "linalg.system.lstsq":{"A":"系数矩阵 [m, n]，row-major（MATLAB 是 column-major，先转置再展平）","B":"右端项 [m]（一个）或 [m, k]（k 个）","tol":"可选：秩判定阈值（奇异值 > tol 的个数）。不给时用 MATLAB 缺省 max(m, n)·eps(σ_max)。阈值是建模选择（数据的噪声水平），不要代用户编一个"}})


# ---- v0.4.39 (batch 10a): stats.describe.moments (mean, std/var), stats.describe.quantile (median, quantile/prctile)
V439="0.4.0"
NFV={"oneOf":[{"type":"number"},{"$ref":C+"NonFinite"},M],"description":"标量写成 JSON 数值或 R-2 字符串；多个切片写成 Matrix"}
NUSED={"oneOf":[{"type":"integer","minimum":0},{"$ref":C+"Matrix"}],"description":"每个切片实际用到的观测个数（omitnan 之后）；标量为整数"}
R_STATS=[{"type":"textbook","cite":"N. J. Higham, Accuracy and Stability of Numerical Algorithms, 2nd ed., SIAM 2002, ch.4（补偿求和）","doi":"10.1137/1.9780898718027"},
 {"type":"paper","cite":"T. Ogita, S. M. Rump, S. Oishi, Accurate sum and dot product, SIMAX 26(4), 2005","doi":"10.1137/030601818"},
 {"type":"paper","cite":"R. J. Hyndman, Y. Fan, Sample quantiles in statistical packages, The American Statistician 50(4), 1996（type 5 = MATLAB quantile 缺省，numpy method=hazen）","doi":"10.1080/00031305.1996.10473566"}]
STAT_ERR=MAT_ERR[:4]+["E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.VALIDATION.RANGE","E.VALIDATION.OPTION_CONFLICT"]+TAIL_ERR
STAT_PRE=["x 为一维 [n] 或二维 [m, n] 的实数（f64）数组","dim 若给出则在合法范围内","nanflag 为 includenan（缺省）或 omitnan"]
mom=man("stats.describe.moments","Mean, standard deviation and variance","均值、标准差与方差（= MATLAB mean / std / var）。一次调用同时给出三个量。求和用与 trapz 相同的补偿内核。nanflag 缺省 includenan：切片里有 NaN 则三个量都是 NaN；可选 omitnan。normalization 缺省 sample（除以 n−1，= MATLAB std(x)），可选 population（除以 n）。x 接受 NaN/Inf（3.3 R-2 的有意例外，见 10.59 SM-2）。","analysis",["statistics","mean","std","var","moments"],
 STAT_PRE,["加权均值","三维及以上数组","复数组","协方差（stats.describe.cov，尚未实现）"],
 "有限观测：Neumaier 求和得均值，再以 Dot2 累加 (x_i−mean)²。n_used=1 且 sample、观测有限时 std=var=0（MATLAB 对标量的约定）；观测非有限或 n_used=0 则为 NaN。方向 dim 从 1 起算，缺省第一个非单例维；一维当作向量。",
 R_STATS[:2],"stats::moments (Neumaier mean + Dot2 second moment, kernels::sum)","T1",{"max_elements":10000000},
 STAT_ERR,[],
 sparse={"/x":{"policy":"densify","max_dense_elements":10000000}},ver=V439,det="bitwise",backend=BACK_NUM("stats::moments (kernels::stats + kernels::sum)"))
mom_in=ins("stats.describe.moments",{"x":M,
 "dim":{"type":"integer","minimum":1,"x-aeoi-provenance":"convention","description":"从 1 起算的维号；缺省为第一个长度大于 1 的维"},
 "nanflag":{"enum":["includenan","omitnan"],"default":"includenan","x-aeoi-provenance":"convention"},
 "normalization":{"enum":["sample","population"],"default":"sample","x-aeoi-provenance":"convention","description":"sample = 除以 n−1（MATLAB w=0）；population = 除以 n（MATLAB w=1）"}},
 ["x"],{"x-aeoi-shape-constraints":["x: [n] 或 [m, n]"]},ver=V439)
mom_out=outs("stats.describe.moments",{"mean":dict(NFV,description="均值"),
 "std":dict(NFV,description="标准差"),
 "var":dict(NFV,description="方差"),
 "n_used":NUSED,
 "nanflag":{"enum":["includenan","omitnan"]},
 "normalization":{"enum":["sample","population"]},
 "dim":{"type":"integer","minimum":1,"description":"实际使用的维号（一维向量为 1）"}},
 ["mean","std","var","n_used","nanflag","normalization","dim"],ver=V439)
qnt=man("stats.describe.quantile","Median, quantiles and percentiles","中位数、分位数与百分位（= MATLAB median / quantile / prctile）。定义固定为 MATLAB 缺省算法（Hyndman–Fan type 5 / Hazen）：次序统计量对应概率 (k−1/2)/n，中间线性插值，两端取最小或最大。中位数就是 p=1/2 的同一条公式。nanflag 与 dim 与 stats.describe.moments 完全相同（含对 R-2 的同一例外）。","analysis",["statistics","median","quantile","prctile","percentile"],
 STAT_PRE+["probabilities 与 percentiles 至多给出一种","查询概率在 [0, 1]，百分位在 [0, 100]"],
 ["其它分位数定义（Hyndman–Fan type 6–9 等）","三维及以上数组","加权分位数"],
 "每个切片在 omitnan / includenan 之后排序，按 type 5 插值。未给查询时只返回 median，quantiles 为 null。百分位除以 100 后与概率走同一公式，输出里的 probabilities 总是 [0, 1]。",
 [R_STATS[2]],"stats::quantile (type-5 / Hazen interpolation)","T1",{"max_elements":10000000},
 STAT_ERR,[],
 sparse={"/x":{"policy":"densify","max_dense_elements":10000000}},ver=V439,det="bitwise",backend=BACK_NUM("stats::quantile (kernels::stats)"))
qnt_in=ins("stats.describe.quantile",{"x":M,
 "dim":{"type":"integer","minimum":1,"x-aeoi-provenance":"convention","description":"从 1 起算的维号；缺省为第一个长度大于 1 的维"},
 "nanflag":{"enum":["includenan","omitnan"],"default":"includenan","x-aeoi-provenance":"convention"},
 "probabilities":{"type":"array","items":{"type":"number","minimum":0,"maximum":1},"minItems":1,"description":"分位概率 p ∈ [0, 1]（= MATLAB quantile）；与 percentiles 二选一"},
 "percentiles":{"type":"array","items":{"type":"number","minimum":0,"maximum":100},"minItems":1,"description":"百分位 ∈ [0, 100]（= MATLAB prctile）；与 probabilities 二选一"}},
 ["x"],{"x-aeoi-shape-constraints":["x: [n] 或 [m, n]"]},ver=V439)
qnt_out=outs("stats.describe.quantile",{"median":dict(NFV,description="中位数，等于 p=1/2 的 type 5 分位数"),
 "quantiles":{"oneOf":[{"type":"number"},{"$ref":C+"NonFinite"},M,{"type":"null"}],"description":"查询处的分位数；未给 probabilities/percentiles 时为 null。向量上 k 个查询为 [k]；矩阵沿 dim 1 为 [k, n]，沿 dim 2 为 [m, k]"},
 "probabilities":{"oneOf":[{"type":"array","items":{"type":"number"}},{"type":"null"}],"description":"实际使用的 [0, 1] 概率；未给查询时为 null"},
 "method":{"const":"matlab_type5"},
 "n_used":NUSED,
 "nanflag":{"enum":["includenan","omitnan"]},
 "dim":{"type":"integer","minimum":1}},
 ["median","quantiles","probabilities","method","n_used","nanflag","dim"],ver=V439)
B3.update({"stats.describe.moments":(mom,mom_in,mom_out),"stats.describe.quantile":(qnt,qnt_in,qnt_out)})
DESC.update({"stats.describe.moments":{"x":"实数数据 [n] 或 [m, n]，row-major；允许字符串 NaN / Inf / -Inf（R-2 的有意例外）","dim":"可选：从 1 起算的维号；缺省为第一个长度大于 1 的维。一维向量只能是 1","nanflag":"includenan（缺省：切片有 NaN 则结果为 NaN）或 omitnan（丢掉 NaN 再算）","normalization":"sample（缺省，除以 n−1，= MATLAB std(x)）或 population（除以 n，= MATLAB std(x, 1)）"},
 "stats.describe.quantile":{"x":"实数数据 [n] 或 [m, n]，row-major；允许字符串 NaN / Inf / -Inf（与 moments 同一条 R-2 例外）","dim":"可选：从 1 起算的维号；缺省为第一个长度大于 1 的维。一维向量只能是 1","nanflag":"includenan（缺省）或 omitnan，规则与 stats.describe.moments 相同","probabilities":"可选：分位概率 [0, 1] 的数组（= MATLAB quantile）；与 percentiles 不能同时给","percentiles":"可选：百分位 [0, 100] 的数组（= MATLAB prctile）；与 probabilities 不能同时给"}})


# ---- v0.4.40 (batch 10b): optim.lsq.lsqnonlin, fit.nonlinear.lsqcurvefit, optim.lsq.lsqlin
V440="0.4.0"
R_MORE={"type":"paper","cite":"J. J. Moré, The Levenberg–Marquardt algorithm: implementation and theory, in G. A. Watson (ed.), Numerical Analysis, Springer 1978","doi":"10.1007/BFb0067700"}
R_NW10={"type":"textbook","cite":"J. Nocedal, S. J. Wright, Numerical Optimization, 2nd ed., Springer 2006, §10.3（Levenberg–Marquardt）"}
R_NW16={"type":"textbook","cite":"J. Nocedal, S. J. Wright, Numerical Optimization, 2nd ed., Springer 2006, §16.5（有效集法）"}
ln=man("optim.lsq.lsqnonlin","Nonlinear least squares with optional bounds","非线性最小二乘（= MATLAB lsqnonlin 的残差形式）：残差 r_i 用 3.15 的表达式写出，雅可比由自动微分得到（与 fsolve FS-2 同一条规则，不是有限差分）。可选上下界 lb / ub（缺省无界；无界写 \"-Inf\" / \"Inf\"）；有界时用投影 Levenberg–Marquardt + 活动集，无界时用 Levenberg–Marquardt；阻尼与收敛判据都做 Marquardt 列缩放（D_j = ‖J_{:,j}‖₂），所以参数量级相差很大时小量级变量也会移动。每步薄 SVD 走与 svd / lstsq 同一内核（RI-1）。x0 越界时按 MATLAB 的做法投影到 [lb, ub] 内再求解，并回显 x0_effective、发 W.VALIDATION.INITIAL_CLAMPED。不收敛时报错并给出目前最好的点。成功不必要求 r = 0：后置条件 residual_small 检验缩放后的投影驻定残差 η_s（E-11b），另有 feasible 与 all_finite。","analysis",["optimization","least-squares","lsqnonlin","levenberg-marquardt","nonlinear","bounded","column-scaling"],
 ["残差用 3.15 表达式写出","x0 由调用方给出；越界会被投影到 [lb, ub]（警告 W.VALIDATION.INITIAL_CLAMPED）","lb / ub 可分别省略（缺省 ±Inf）；允许 lb == ub（固定变量）；lb ≤ ub"],["一般不等式约束（用 optim.local.fmincon / optim.lsq.lsqlin）","用户提供的雅可比或有限差分","全局极小的保证（只给 x0 附近的驻点）"],
 "Marquardt 列缩放：D_j = ‖J_{:,j}‖₂（零列取 1），J_s = J·D⁻¹，g_s = D⁻¹g，阻尼方程 (J_sᵀJ_s + λI)δ_s = −g_s、δ = D⁻¹δ_s（等价于 (JᵀJ + λD²)δ = −g）；λ 初值 10⁻³·σ_max(J_s)²（σ_max=0 时取 10⁻³）。无界：在此坐标系下做 Levenberg–Marquardt（薄 SVD：δ_s = −Σ_i [σ_i/(σ_i²+λ)] (u_iᵀr)v_i）；有界：投影 Levenberg–Marquardt + 活动集——冻结「在有限边界上且梯度向外」的变量与固定变量（lb = ub），只对自由列的缩放 J_s,F 做薄 SVD，试探点夹到 [lb, ub]，以 −gᵀd_eff − ½‖Jd_eff‖² 为模型下降。增益比 ρ 与 Nielsen 更新同前。雅可比由表达式前向自动微分（3.15 EX-8）。停止（LN-4，尺度不变，不含 max(1, ‖r‖∞)）：η_rel = ‖D⁻¹g^P‖₂/(‖(JD⁻¹)_F‖_F·‖r‖₂) ≤ gtol（gtol = 10⁻¹¹），或 ‖r‖₂ ≤ 10⁻¹²·‖r₀‖₂ 且逐分量 |g_s,j| ≤ gtol·|g_s,j(x₀)|，或 MINPACK 步长 ‖Dδ‖∞ ≤ 10⁻¹¹·‖Dx‖∞ 且逐变量 |δ_j| ≤ 10⁻¹¹·|x_j|，或 r = 0。后置条件（LN-5，E-11b Higham 分母）：η_s = ‖D⁻¹g^P‖₂ / (‖(J D⁻¹)_F‖_F·(‖r‖₂ + ‖D_F x_F‖₂) + ‖r‖₂ + 1) ≤ 1e-8（F 为自由列）；η_s > 1e-6 时报 E.NUMERICAL.NO_CONVERGENCE，不得返回 x。输出 bounds_used、active_bounds（0-based lower / upper / fixed）与 lambda（lambda.lower / lambda.upper，非负，g = λ_lower − λ_upper；固定变量按 g 的符号拆分）；feasible 检查 lb ≤ x ≤ ub。κ₂ 是缩放后 Jacobian 的条件数；> 1e8 时 W.NUMERICAL.ILL_CONDITIONED",
 [R_MORE,R_NW10],
 "lsq::levenberg_marquardt (thin SVD kernel + AD Jacobian)","T2",{"max_unknowns":200,"max_residuals":400,"max_iterations":400,"max_expression_length":4096},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.EXPRESSION","E.DOMAIN.INFEASIBLE","E.NUMERICAL.NON_FINITE_EVALUATION","E.NUMERICAL.NO_CONVERGENCE","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.NUMERICAL.ILL_CONDITIONED","W.VALIDATION.INITIAL_CLAMPED"],sparse={},ver=V440,backend=BACK_NUM("lsq::levenberg_marquardt (kernels::lsq + kernels::svd)"))
ln_in=ins("optim.lsq.lsqnonlin",{"unknowns":{"type":"array","items":NAME,"minItems":1,"maxItems":200,"uniqueItems":True},
 "residuals":{"type":"array","items":EXPR,"minItems":1,"maxItems":400},"params":PARAMS,
 "x0":{"type":"array","items":{"type":"number"},"minItems":1,"maxItems":200,"x-aeoi-provenance":"supplied"},"lb":BND,"ub":BND},["unknowns","residuals","x0"],ver=V440)
ln_out=outs("optim.lsq.lsqnonlin",{"x":{"type":"array","description":"极小点，按 unknowns 的顺序"},"solution":{"type":"object","description":"未知量名 → 值"},
 "residual":{"type":"array","description":"r(x)"},"resnorm":{"type":"number","description":"‖r‖₂²"},
 "iterations":{"type":"integer"},"evaluations":{"type":"integer"},"damping":{"type":"number","description":"最后一次接受步的 λ"},
 "jacobian":{"const":"automatic_differentiation"},"x0_effective":{"type":"array","description":"实际使用的初值（x0 投影到 [lb, ub] 之后；没有越界时与 x0 相同）"},
 "bounds_used":{"type":"object","description":"实际使用的 lb、ub（缺省为 ±Inf；无界为字符串 \"-Inf\" / \"Inf\"）"},
 "active_bounds":{"type":"object","additionalProperties":False,"required":["lower","upper","fixed"],"properties":{"lower":{"type":"array","items":{"type":"integer"}},"upper":{"type":"array","items":{"type":"integer"}},"fixed":{"type":"array","items":{"type":"integer"}}},"description":"0-based 活动集：在有限下界 / 上界上的变量、以及 lb = ub 的固定变量（固定变量只列在 fixed）"},
 "lambda":{"type":"object","additionalProperties":False,"required":["lower","upper"],"properties":{"lower":{"type":"array","items":{"type":"number"}},"upper":{"type":"array","items":{"type":"number"}}},"description":"边界乘子（MATLAB 约定，非负）：g = Jᵀr = lambda.lower − lambda.upper；固定变量按 g 的符号拆到一侧"}},
 ["x","solution","residual","resnorm","iterations","evaluations","damping","jacobian","x0_effective","bounds_used","active_bounds","lambda"],ver=V440)
lc=man("fit.nonlinear.lsqcurvefit","Nonlinear curve fitting with optional bounds","非线性曲线拟合（= MATLAB lsqcurvefit 的标量、一维自变量形式）：模型 F(p, x) 用一条 3.15 表达式写出，残差 r_i = F(p, xdata_i) − ydata_i。可选 lb / ub（与 optim.lsq.lsqnonlin 相同；缺省无界；p0 越界时按 MATLAB 投影到界内并回显 p0_effective、发 W.VALIDATION.INITIAL_CLAMPED）；算法、Marquardt 列缩放、活动集、lambda、收敛与后置条件与 optim.lsq.lsqnonlin 完全相同（同一 kernels::lsq 内核，X-4c）。","analysis",["fitting","nonlinear","lsqcurvefit","curve-fit","levenberg-marquardt","bounded","column-scaling"],
 ["模型为标量、自变量为一维","p0 由调用方给出；越界会被投影到 [lb, ub]（警告 W.VALIDATION.INITIAL_CLAMPED）","lb / ub 可分别省略；允许固定参数 lb == ub"],["多元自变量或向量值模型","加权拟合","用户提供的雅可比或有限差分","全局极小的保证"],
 "把每个数据点上的 r_i = F(p, xdata_i) − ydata_i 交给与 lsqnonlin 同一个 Levenberg–Marquardt 内核（10.61 LN-3、LN-4、LN-5，不得另写一套判据）；有界时走同一个投影 LM + 活动集；阻尼与收敛都按 Marquardt 列缩放（D_j = ‖J_{:,j}‖₂）。对参数做自动微分得到 ∂F/∂p；J 的第 i 行是该点的梯度。输出另给 yfit = F(x, xdata)、p0_effective、bounds_used、active_bounds 与 lambda",
 [R_MORE,R_NW10],
 "lsq::levenberg_marquardt (curve-fit residual + AD Jacobian)","T2",{"max_parameters":200,"max_data_points":10000,"max_iterations":400,"max_expression_length":4096},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.EXPRESSION","E.DOMAIN.INFEASIBLE","E.NUMERICAL.NON_FINITE_EVALUATION","E.NUMERICAL.NO_CONVERGENCE","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.NUMERICAL.ILL_CONDITIONED","W.VALIDATION.INITIAL_CLAMPED"],sparse={},ver=V440,backend=BACK_NUM("lsq::levenberg_marquardt (kernels::lsq + kernels::svd)"))
lc_in=ins("fit.nonlinear.lsqcurvefit",{"parameters":{"type":"array","items":NAME,"minItems":1,"maxItems":200,"uniqueItems":True},
 "expression":EXPR,"variable":dict(NAME,default="x",**{"x-aeoi-provenance":"convention"}),"params":PARAMS,
 "xdata":{"type":"array","items":{"type":"number"},"minItems":1,"maxItems":10000,"x-aeoi-provenance":"supplied"},
 "ydata":{"type":"array","items":{"type":"number"},"minItems":1,"maxItems":10000,"x-aeoi-provenance":"supplied"},
 "p0":{"type":"array","items":{"type":"number"},"minItems":1,"maxItems":200,"x-aeoi-provenance":"supplied"},"lb":BND,"ub":BND},["parameters","expression","xdata","ydata","p0"],ver=V440)
lc_out=outs("fit.nonlinear.lsqcurvefit",{"x":{"type":"array","description":"拟合参数，按 parameters 的顺序"},"solution":{"type":"object","description":"参数名 → 值"},
 "residual":{"type":"array","description":"r_i = F(p, xdata_i) − ydata_i"},"resnorm":{"type":"number","description":"‖r‖₂²"},
 "yfit":{"type":"array","description":"F(x, xdata)，长度 m"},
 "iterations":{"type":"integer"},"evaluations":{"type":"integer"},"damping":{"type":"number","description":"最后一次接受步的 λ"},
 "jacobian":{"const":"automatic_differentiation"},"p0_effective":{"type":"array","description":"实际使用的初值（p0 投影到 [lb, ub] 之后）"},
 "bounds_used":{"type":"object","description":"实际使用的 lb、ub（缺省为 ±Inf）"},
 "active_bounds":{"type":"object","additionalProperties":False,"required":["lower","upper","fixed"],"properties":{"lower":{"type":"array","items":{"type":"integer"}},"upper":{"type":"array","items":{"type":"integer"}},"fixed":{"type":"array","items":{"type":"integer"}}},"description":"0-based 活动集：lower / upper / fixed"},
 "lambda":{"type":"object","additionalProperties":False,"required":["lower","upper"],"properties":{"lower":{"type":"array","items":{"type":"number"}},"upper":{"type":"array","items":{"type":"number"}}},"description":"边界乘子（MATLAB 约定，非负）：g = Jᵀr = lambda.lower − lambda.upper"}},
 ["x","solution","residual","resnorm","yfit","iterations","evaluations","damping","jacobian","p0_effective","bounds_used","active_bounds","lambda"],ver=V440)
ll=man("optim.lsq.lsqlin","Constrained linear least squares","约束线性最小二乘（= MATLAB lsqlin）：min ‖C x − d‖₂²，约束与 quadprog 相同（A·x ≤ b、Aeq·x = beq、lb ≤ x ≤ ub）。本算子不使用非线性 lsq 内核；它把问题改写成与 optim.quadratic.quadprog 相同的严格凸二次规划（H = 2CᵀC，f = −2Cᵀd），调用同一套 kernels::qp（RI-1）。可行性判定与 quadprog 相同（X-4c）：不相容报同一个 E.DOMAIN.INFEASIBLE。H 必须正定（沿用 QP-1）：C 必须列满秩，否则 E.DOMAIN.NOT_POSITIVE_DEFINITE；秩亏或欠定的无约束问题应使用 linalg.system.lstsq。","analysis",["optimization","least-squares","lsqlin","quadratic","constrained"],
 ["C 为 [m, n] 列满秩（H = 2CᵀC 正定）","系数有限","变量个数 ≤ max_variables（稠密）"],["秩亏或欠定的 C（H 不正定；无约束时用 linalg.system.lstsq）","非线性残差（lsqnonlin / lsqcurvefit）","大规模稀疏问题"],
 "构造 H = 2CᵀC、f = −2Cᵀd（‖Cx−d‖₂² = ½xᵀHx + fᵀx + ‖d‖₂²，只差常数）。H 的正定性用 Cholesky 检验（与 linalg.decomp.chol 同一内核），失败报 E.DOMAIN.NOT_POSITIVE_DEFINITE。有限的 lb、ub 化为不等式行，然后调用与 quadprog 同一个 kernels::qp（有效集 + LP 第一阶段）。约束不相容报 E.DOMAIN.INFEASIBLE。KKT 残差按 QP-4 检验等价二次规划（阈值 1e-9，X-4c）。另有 residual_matches：|resnorm − ‖Cx−d‖₂²| 不超过 16 个 ulp·max(1, resnorm)",
 [R_NW16],
 "qp::solve (equivalent strictly convex QP; H = 2 CᵀC)","T1",{"max_variables":500,"max_rows":10000,"max_iterations":100000},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.DOMAIN.NOT_POSITIVE_DEFINITE","E.DOMAIN.INFEASIBLE","E.NUMERICAL.NO_CONVERGENCE","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 [],sparse={},ver=V440,backend=BACK_NUM("qp::solve (equivalent QP)"))
ll_in=ins("optim.lsq.lsqlin",{"C":M,"d":M,"A":ROWS,"b":VEC,"Aeq":ROWS,"beq":VEC,"lb":BND,"ub":BND},["C","d"],
 {"x-aeoi-shape-constraints":["C: [m, n]","d: [m] 或 [m, 1]"]},ver=V440)
ll_out=outs("optim.lsq.lsqlin",{"x":{"type":"array"},"resnorm":{"type":["number","string"],"description":"‖C x − d‖₂²"},
 "residual":{"type":"array","description":"C x − d"},
 "lambda":{"type":"object","description":"乘子（与 quadprog 相同的 MATLAB 约定）"},
 "iterations":{"type":"integer"},"bounds_used":{"type":"object","description":"实际使用的 lb、ub（缺省为 ±Inf）"}},
 ["x","resnorm","residual","lambda","iterations","bounds_used"],ver=V440)
B3.update({"optim.lsq.lsqnonlin":(ln,ln_in,ln_out),"fit.nonlinear.lsqcurvefit":(lc,lc_in,lc_out),"optim.lsq.lsqlin":(ll,ll_in,ll_out)})
DESC.update({"optim.lsq.lsqnonlin":{"unknowns":"未知量名列表","residuals":"残差 r_i 的表达式，个数可以多于或少于未知量个数","params":"参数名 → 数值","x0":"初值，按 unknowns 的顺序（由用户给出；不同初值可能收敛到不同的驻点）；必须在 [lb, ub] 内","lb":"下界 [n]，无界写 \"-Inf\"；缺省全部无下界（同 MATLAB）","ub":"上界 [n]，无界写 \"Inf\""},
 "fit.nonlinear.lsqcurvefit":{"parameters":"待拟合参数名列表","expression":"标量模型 F(p, x)，3.15 表达式","variable":"自变量名（缺省 x）","xdata":"一维自变量样本","ydata":"一维观测，长度必须等于 xdata","params":"额外常数名 → 数值","p0":"参数初值，按 parameters 的顺序；必须在 [lb, ub] 内","lb":"下界 [n]，无界写 \"-Inf\"；缺省全部无下界","ub":"上界 [n]，无界写 \"Inf\""},
 "optim.lsq.lsqlin":{"C":"系数矩阵 [m, n]（row-major Matrix），必须列满秩","d":"右端 [m] 或 [m, 1]","A":"不等式约束矩阵，每行一个约束 A·x ≤ b","b":"不等式右端","Aeq":"等式约束矩阵","beq":"等式右端","lb":"下界 [n]，无界写 \"-Inf\"；缺省全部无下界（同 MATLAB）","ub":"上界 [n]，无界写 \"Inf\""}})


# ---- v0.4.41 (batch 10c): signal.design.fir1, signal.spectral.pwelch (shared kernels::window)
V441="0.4.0"
WIN_NAMES={"enum":["rectangular","rectwin","boxcar","hann","hanning","hamming","blackman","bartlett"],"x-aeoi-provenance":"convention"}
WIN_FIR={"oneOf":[WIN_NAMES,{"type":"array","items":{"type":"number"},"minItems":1,"maxItems":10001,"x-aeoi-provenance":"supplied"}],"default":"hamming","x-aeoi-provenance":"convention"}
WIN_PW={"oneOf":[WIN_NAMES,{"type":"integer","minimum":1,"maximum":10000000,"description":"段长，使用该长度的缺省 Hamming 窗"},{"type":"array","items":{"type":"number"},"minItems":1,"maxItems":10000000,"x-aeoi-provenance":"supplied"}],"x-aeoi-provenance":"convention"}
CUT_ONE={"oneOf":[{"type":"number","exclusiveMinimum":0},{"type":"array","items":{"type":"number","exclusiveMinimum":0},"minItems":2,"maxItems":2}],"x-aeoi-provenance":"user"}
R_WIN=[{"type":"textbook","cite":"A. V. Oppenheim, R. W. Schafer, Discrete-Time Signal Processing, 3rd ed., Pearson 2010, §7.5–7.6（窗函数法 FIR）、§10.6（Welch 法）"},
 {"type":"paper","cite":"P. D. Welch, The use of fast Fourier transform for the estimation of power spectra, IEEE Trans. Audio Electroacoust. 15(2), 1967","doi":"10.1109/TAU.1967.1161901"},
 {"type":"software","cite":"scipy.signal.firwin / scipy.signal.welch（只作 V-11 对照，不是真值）；窗公式与 MATLAB hamming/hann/blackman/bartlett/rectwin 公开定义相同"}]
FIR_ERR=["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.OPTION_CONFLICT","E.VALIDATION.RANGE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.DOMAIN.ABOVE_NYQUIST","E.NUMERICAL.NO_CONVERGENCE"]+TAIL_ERR+["E.RESOURCE.OUTPUT_TOO_LARGE"]
PW_ERR=["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.OPTION_CONFLICT","E.VALIDATION.RANGE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN"]+TAIL_ERR+["E.RESOURCE.OUTPUT_TOO_LARGE"]
fir1=man("signal.design.fir1","Window-method FIR design","窗函数法 FIR 设计（= MATLAB fir1）：用窗截断理想砖墙滤波器的冲激响应，得到线性相位 FIR。缺省 Hamming 对称窗（作者决定 Q4 C；pwelch 的缺省是周期窗）。截止频率写法与 signal.design.butter 的数字情形相同（X-4c）：cutoff_hz + sample_rate_hz，或 cutoff_normalized（= MATLAB 的 Wn，1 = Nyquist）。奇数阶高通/带阻按 MATLAB 已写明的规则把阶数加 1，并发 W.VALIDATION.ORDER_INCREMENTED。真值是同一公式在 mpmath 50 位下的结果；scipy.signal.firwin 只作对照（V-11）。","analysis",["signal","filter-design","fir","window"],
 ["order ≥ 0","截止频率用 cutoff_hz（加 sample_rate_hz）或 cutoff_normalized 二者之一，且低于 Nyquist","type 为 low / high / bandpass / bandstop（省略时一个截止为 low、两个为 bandpass）"],
 ["模拟 FIR","多通带（MATLAB 的 DC-0 / DC-1）","Kaiser / Chebyshev / Tukey 等带参数的窗（本版本只提供 rectangular、hann、hamming、blackman、bartlett；其他窗请传入向量）","最小相位或其他非窗函数设计","resample（本批不做）"],
 "理想低通 hd[k] = Wn·sinc(Wn·(k−n/2))，sinc(x)=sin(πx)/(πx)（= MATLAB sinc）；高通 = δ[k−n/2] − 低通；带通 = 低通(W2)−低通(W1)；带阻 = δ − 带通。再乘 kernels::window 的窗。scale 缺省 true：除以代表频率处的 |H|（低通/带阻 DC，高通 Nyquist，带通两边沿中点）使该点幅值为 1。窗：对称 w[k]=f(k/(M−1))（M=1 为 [1]）；周期窗是长度 M+1 的对称窗去掉最后一个样点；M=1 两种对称都是 [1]",
 R_WIN,"fir1::design (kernels::window)","T1",{"max_order":10000},
 FIR_ERR,["W.VALIDATION.ORDER_INCREMENTED"],sparse={},ver=V441,det="bitwise",backend=BACK_NUM("fir1::design (kernels::window)"))
fir1_in=ins("signal.design.fir1",{"order":{"type":"integer","minimum":0,"maximum":10000,"x-aeoi-provenance":"supplied","description":"滤波器阶数 n，系数个数为 n+1（由用户决定，不要代填）"},
 "type":{"enum":["low","high","bandpass","bandstop"],"x-aeoi-provenance":"supplied","description":"low、high、bandpass、bandstop；省略时一个截止频率为 low、两个为 bandpass"},
 "cutoff_hz":dict(CUT_ONE,description="截止频率（Hz）：一个数，或带通/带阻的 [下限, 上限]；必须同时给 sample_rate_hz"),
 "cutoff_normalized":dict(CUT_ONE,description="归一化截止频率（= MATLAB 的 Wn）：0 < Wn < 1，1 = Nyquist（采样率的一半）"),
 "cutoff_rad_s":dict(CUT_ONE,description="模拟频率（rad/s）；本算子只做数字 FIR，给出此字段会报 E.VALIDATION.OPTION_CONFLICT"),
 "sample_rate_hz":{"type":"number","exclusiveMinimum":0,"x-aeoi-provenance":"user","x-aeoi-unit":"Hz","description":"采样率（Hz），与 cutoff_hz 一起用"},
 "window":WIN_FIR,"window_symmetry":{"enum":["symmetric","periodic"],"x-aeoi-provenance":"convention"},
 "scale":{"type":"boolean","default":True,"x-aeoi-provenance":"convention","description":"是否把代表频率处的 |H| 归一为 1（缺省 true）"}},
 ["order"],ver=V441)
fir1_out=outs("signal.design.fir1",{"b":{"type":"array","items":{"type":["number","string"]},"description":"FIR 系数，最低次在前，长度 = order+1"},
 "order":{"type":"integer","description":"实际使用的阶数（奇数阶高通/带阻可能比请求多 1）"},
 "type":{"enum":["low","high","bandpass","bandstop"]},
 "window":{"type":"string","description":"规范窗名，或 custom"},
 "window_symmetry":{"oneOf":[{"enum":["symmetric","periodic"]},{"type":"null"}],"description":"自定义窗为 null"},
 "scaled":{"type":"boolean"},
 "cutoff_normalized":{"oneOf":[{"type":"number"},{"type":"array","items":{"type":"number"},"minItems":2,"maxItems":2}],"description":"回显的归一化截止（1 = Nyquist）"}},
 ["b","order","type","window","window_symmetry","scaled","cutoff_normalized"],ver=V441)
pw=man("signal.spectral.pwelch","Welch power spectral density","Welch 功率谱密度（= MATLAB pwelch）：把记录分成重叠段，每段乘窗后做与 signal.spectral.fft 同一套未归一化 FFT（kernels::fft，RI-1），再平均周期图。频率轴与 fft 的 FT-4 相同（X-4c）。缺省 periodic Hamming（作者决定 Q4 C；fir1 的缺省是对称窗）。本版本不去趋势、不做中位数平均、不接受 nfft < 段长。真值是闭式窗 + 直接 DFT 在 mpmath 50 位下的结果；scipy.signal.welch 只作对照（V-11，必须 detrend=False）。","analysis",["signal","spectral","psd","welch"],
 ["x 为 [n] 或 [m, n]，沿最后一维估计","noverlap < 段长","nfft ≥ 段长（本版本）","sides = one 只用于实数输入"],
 ["分段去趋势（本版本没有 detrend 字段；scipy 缺省会去均值，对照时必须 detrend=False）","中位数平均","nfft < 段长的绕回","spectrogram（本批不做：时间轴、功率/STFT 与矩阵取向尚未规定）"],
 "缺省段长 L = ⌊2n/9⌋（8 段、50% 重叠能取到的最长段），若为 0 则 L = n。缺省 noverlap = ⌊L/2⌋，缺省 nfft = max(256, 2^{⌈log₂ L⌉})。第 i 段乘窗、补零到 nfft，做 kernels::fft。density（缺省，MATLAB 'psd'）：P = |X|² / (fs·Σw²)；spectrum（MATLAB 'power'）：P = |X|² / (Σw)²。未给 sample_rate_hz 时公式里 fs = 1。单边谱对除直流与（偶数 nfft 的）Nyquist 以外的频点乘 2。结果是各段算术平均。窗与 fir1 同一 kernels::window 内核",
 R_WIN,"pwelch::welch (kernels::window + kernels::fft)","T1",{"max_input_elements":10000000,"max_output_values":10000000},
 PW_ERR,["W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={"/x":{"policy":"densify","max_dense_elements":10000000}},ver=V441,det="bitwise",backend=BACK_NUM("pwelch::welch (kernels::window + kernels::fft)"," + aeoi-core kernels::fft"))
pw_in=ins("signal.spectral.pwelch",{"x":M,
 "window":WIN_PW,
 "window_symmetry":{"enum":["symmetric","periodic"],"x-aeoi-provenance":"convention"},
 "noverlap":{"type":"integer","minimum":0,"x-aeoi-provenance":"convention","description":"重叠样点数，缺省 ⌊L/2⌋，必须 < 段长"},
 "nfft":{"type":"integer","minimum":1,"x-aeoi-provenance":"convention","description":"DFT 长度，缺省 max(256, 2^⌈log₂ L⌉)；本版本要求 ≥ 段长"},
 "sides":{"enum":["one","two"],"x-aeoi-provenance":"convention","description":"实数缺省 one，复数缺省 two；复数不得 sides=one"},
 "scaling":{"enum":["density","spectrum"],"default":"density","x-aeoi-provenance":"convention"},
 "sample_rate_hz":{"type":"number","exclusiveMinimum":0,"x-aeoi-provenance":"user","x-aeoi-unit":"Hz"}},
 ["x"],{"x-aeoi-shape-constraints":["x: [n] 或 [m, n]，沿最后一维估计"]},ver=V441)
pw_out=outs("signal.spectral.pwelch",{"pxx":dict(M,description="功率谱（密度或功率），f64，形状 [K] 或 [m, K]"),
 "frequency":dict(Q,description="每个输出频点的频率：unit Hz（给了 sample_rate_hz）或 cycles/sample；轴与 signal.spectral.fft 在相同 nfft、sides、fs 下逐位相同"),
 "sides":{"enum":["one","two"]},
 "scaling":{"enum":["density","spectrum"]},
 "window":{"type":"string","description":"规范窗名，或 custom"},
 "window_symmetry":{"oneOf":[{"enum":["symmetric","periodic"]},{"type":"null"}],"description":"自定义窗为 null"},
 "segment_length":{"type":"integer"},
 "noverlap":{"type":"integer"},
 "nfft":{"type":"integer"},
 "n_segments":{"type":"integer"},
 "sample_rate_hz":{"oneOf":[{"type":"number"},{"type":"null"}],"description":"未给时为 null；公式里此时 fs = 1"}},
 ["pxx","frequency","sides","scaling","window","window_symmetry","segment_length","noverlap","nfft","n_segments","sample_rate_hz"],ver=V441)
B3.update({"signal.design.fir1":(fir1,fir1_in,fir1_out),"signal.spectral.pwelch":(pw,pw_in,pw_out)})
DESC.update({"signal.design.fir1":{"order":"滤波器阶数 n（≥ 0），系数个数为 n+1（由用户决定，不要代填）","type":"low、high、bandpass、bandstop；省略时一个截止频率为 low、两个为 bandpass","cutoff_hz":"截止频率（Hz）：一个数，或带通/带阻的 [下限, 上限]；必须同时给 sample_rate_hz","cutoff_normalized":"归一化截止频率（= MATLAB 的 Wn）：0 < Wn < 1，1 = Nyquist（采样率的一半），不是 rad/sample，也不是相对采样率","cutoff_rad_s":"模拟频率（rad/s）；本算子只做数字 FIR，给出此字段会报 E.VALIDATION.OPTION_CONFLICT","sample_rate_hz":"采样率（Hz），与 cutoff_hz 一起用","window":"窗名字（rectangular / hann / hamming / blackman / bartlett，及别名 hanning、rectwin、boxcar；缺省 hamming），或长度等于系数个数的向量","window_symmetry":"symmetric（本算子缺省）或 periodic；给出窗向量时不得再写","scale":"是否把代表频率处的 |H| 归一为 1（缺省 true）"},
 "signal.spectral.pwelch":{"x":"要估计的序列：f64 或 c128，形状 [n] 或 [m, n]（m 个通道，沿最后一维估计，与 fft 相同）。长数据可用 b64 或 ref 编码","window":"窗名字（与 fir1 同一组，缺省 hamming）、正整数（该长度的缺省 Hamming 窗），或数值向量（段长等于向量长度）","window_symmetry":"periodic（本算子缺省）或 symmetric；给出窗向量时不得再写","noverlap":"重叠样点数，缺省 ⌊L/2⌋，必须 < 段长","nfft":"DFT 长度，缺省 max(256, 2^⌈log₂ L⌉)；本版本要求 ≥ 段长","sides":"one 或 two：实数缺省 one，复数缺省 two；复数不得 sides=one","scaling":"density（缺省，功率谱密度，MATLAB 'psd'）或 spectrum（功率谱，MATLAB 'power'）","sample_rate_hz":"采样率（Hz）。给出时 frequency 以 Hz 为单位，否则以 cycles/sample 为单位，公式里 fs = 1"}})

# ---- v0.4.43 (batch 11): calculus.diff.gradient, signal.measure.findpeaks (layer 0)
V443="0.4.0"
R_GRAD=[{"type":"software","cite":"MATLAB gradient 的公开文档（两端单侧一阶差分，内部中心差分 (f[i+1]−f[i−1])/(x[i+1]−x[i−1])）；numpy.gradient 只在等间距时作对照（V-11，非等距时 numpy 用二阶公式，与本算子不同）"},
 {"type":"textbook","cite":"R. J. LeVeque, Finite Difference Methods for Ordinary and Partial Differential Equations, SIAM 2007, ch.1（差商的截断误差）","doi":"10.1137/1.9780898717839"}]
GR_ERR=["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.OPTION_CONFLICT","E.VALIDATION.RANGE","E.VALIDATION.GRID","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN"]+TAIL_ERR
grd=man("calculus.diff.gradient","Numerical gradient of sampled data","离散数据的数值梯度（= MATLAB gradient）。一维向量给 g；二维矩阵 f[m, n] 给 gx（沿列方向、第二个下标，= MATLAB FX）与 gy（沿行方向、第一个下标，= MATLAB FY）。公式与 MATLAB 相同：两端单侧一阶差分，内部中心差分 (f[i+1] − f[i−1]) / (x[i+1] − x[i−1])；等间距时内部二阶精度，非等距坐标时只有一阶（numpy.gradient 在非等距时用二阶公式，结果不同）。采样位置必须显式给出：x（坐标）或 dx（步长），矩阵另需 y 或 dy——MATLAB 的 gradient(F) 缺省步长 1，常被误用（与 trapz 同一条规则）。f64 运算次序在 profile 中写死，两个实现逐位相同。","analysis",["calculus","derivative","gradient","finite-difference","data"],
 ["f 为一维 [n] 或二维 [m, n] 的有限实数","每个方向的采样位置显式给出：坐标（严格单调）或非零步长"],["三维及以上数组（逐层调用）","非等距坐标上的二阶公式（numpy edge_order / 非等距二阶，本版本不提供）","函数表达式求导（用 fsolve 等算子内部的自动微分）","Laplacian（del2，不在本批）"],
 "kernels::diff：两端 (f[1]−f[0])/h、(f[n−1]−f[n−2])/h；内部等间距 (f[i+1]−f[i−1])/(2·dx)，坐标 (f[i+1]−f[i−1])/(x[i+1]−x[i−1])；n = 1 时为 0（MATLAB）。每个元素至多三次舍入",
 R_GRAD,"gradient (kernels::diff)","T1",{"max_elements":10000000},
 GR_ERR,[],sparse={},ver=V443,det="bitwise",backend=BACK_NUM("gradient (kernels::diff)"))
SPC_C={"$ref":C+"Matrix"}
grd_in=ins("calculus.diff.gradient",{"f":M,
 "x":dict(SPC_C,**{"x-aeoi-provenance":"user","description":"沿第二个下标（列方向）每个点的坐标 [n]，严格单调；与 dx 二选一"}),
 "dx":{"type":"number","x-aeoi-provenance":"user","description":"沿第二个下标的等间距步长（非零；带单位意义，不要猜 1）；与 x 二选一"},
 "y":dict(SPC_C,**{"x-aeoi-provenance":"user","description":"矩阵时：沿第一个下标（行方向）每个点的坐标 [m]，严格单调；与 dy 二选一。向量时不得给出"}),
 "dy":{"type":"number","x-aeoi-provenance":"user","description":"矩阵时：沿第一个下标的等间距步长；与 y 二选一。向量时不得给出"}},
 ["f"],{"x-aeoi-shape-constraints":["f: [n] 或 [m, n]","x: [n]（n 为 f 的最后一维）","y: [m]"]},ver=V443)
grd_out=outs("calculus.diff.gradient",{"g":{"oneOf":[M,{"type":"null"}],"description":"向量输入时的导数 [n]；矩阵输入时为 null"},
 "gx":{"oneOf":[M,{"type":"null"}],"description":"矩阵输入时沿第二个下标（x）的偏导数 [m, n]（= MATLAB FX）；向量输入时为 null"},
 "gy":{"oneOf":[M,{"type":"null"}],"description":"矩阵输入时沿第一个下标（y）的偏导数 [m, n]（= MATLAB FY）；向量输入时为 null"},
 "spacing":{"type":"object","description":"回显每个方向用的采样位置：\"x\" / \"y\"（坐标）或 {dx} / {dy}"},
 "formula":{"const":"matlab_central"}},
 ["g","gx","gy","spacing","formula"],ver=V443)
R_PEAKS=[{"type":"software","cite":"MATLAB findpeaks 的公开文档（峰、prominence、width 的定义与 MinPeakHeight / Threshold / MinPeakProminence / MinPeakDistance / NPeaks / SortStr / WidthReference 选项）"},
 {"type":"software","cite":"scipy.signal.find_peaks / peak_prominences / peak_widths（只作 V-11 对照：平顶峰取中点、distance 为严格不等式，与本算子不同）"}]
FP_ERR=["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.OPTION_CONFLICT","E.VALIDATION.GRID","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN"]+TAIL_ERR
fpk=man("signal.measure.findpeaks","Local maxima, prominence and width of a signal","信号的局部极大（峰）及每个峰的 prominence 与宽度（= MATLAB findpeaks）。峰的定义与 MATLAB 相同：合并相等的连续样点后严格大于两侧；平顶峰报告在平顶的第一个样点；首尾样点与紧邻 NaN 的样点不算峰；NaN 把信号分成几段（y 允许 \"NaN\"，不允许 ±Inf）。选项与 MATLAB 一一对应：min_peak_height（严格大于）、threshold（比两侧邻点中较高者高出至少这么多）、min_peak_prominence、min_peak_distance（以位置单位计，从最高的峰开始，删去距离 ≤ d 的其他峰）、npeaks、sort（none / ascend / descend）、width_reference（halfprom 缺省 / halfheight）。位置：给 x（严格递增）或 sample_rate_hz（t = k/fs）时以该单位报告；都不给时以样点下标计（indices 从 0 起算，MATLAB 从 1 起算）。","analysis",["signal","peaks","findpeaks","prominence","measurement"],
 ["y 为一维实数向量，可含 NaN，不含 ±Inf","x（若给出）严格递增且与 y 等长；x 与 sample_rate_hz 至多给一种"],["多通道（逐通道调用）","MinPeakWidth / MaxPeakWidth 过滤（本版本不提供）","+Inf 峰（MATLAB 单独处理，本算子拒绝 Inf）","连续信号峰位置的插值估计（峰位置是样点）"],
 "kernels::peaks：合并相等连续样点后找严格局部极大；prominence 用单调栈 O(n) 求每侧到第一个更高样点（或 NaN、端点）之间的最小值；宽度在参考线（半 prominence 或半高）与信号的交点处线性插值。过滤次序同 MATLAB：高度与阈值 → prominence → 宽度 → 最小距离 → 排序 → npeaks",
 R_PEAKS,"findpeaks (kernels::peaks)","T1",{"max_points":1000000},
 FP_ERR,["W.ACCURACY.WIDTH_CLIPPED"],sparse={},ver=V443,det="bitwise",backend=BACK_NUM("findpeaks (kernels::peaks)"))
NNEG={"type":"number","minimum":0}
fpk_in=ins("signal.measure.findpeaks",{"y":M,
 "x":dict(M,**{"x-aeoi-provenance":"user","description":"每个样点的位置 [n]，严格递增（= MATLAB findpeaks(y, x)）；与 sample_rate_hz 二选一，都不给时以样点下标计"}),
 "sample_rate_hz":{"type":"number","exclusiveMinimum":0,"x-aeoi-provenance":"user","x-aeoi-unit":"Hz","description":"采样率（= MATLAB findpeaks(y, Fs)），位置 t_k = k / fs 秒；与 x 二选一"},
 "min_peak_height":{"type":"number","x-aeoi-provenance":"user","description":"只保留 y > 该值的峰（严格大于）；缺省不限"},
 "threshold":dict(NNEG,**{"default":0,"x-aeoi-provenance":"user","description":"只保留比两侧邻点中较高者至少高出该值的峰（≥）"}),
 "min_peak_prominence":dict(NNEG,**{"default":0,"x-aeoi-provenance":"user","description":"只保留 prominence ≥ 该值的峰"}),
 "min_peak_distance":dict(NNEG,**{"default":0,"x-aeoi-provenance":"user","description":"峰之间的最小距离（位置单位：x、秒或样点数）；从最高的峰开始，删去距离 ≤ 该值的其他峰"}),
 "npeaks":{"type":"integer","minimum":1,"x-aeoi-provenance":"user","description":"排序后最多保留的峰数；缺省不限"},
 "sort":{"enum":["none","ascend","descend"],"default":"none","x-aeoi-provenance":"convention","description":"none = 按位置；ascend / descend = 按峰高（稳定排序）"},
 "width_reference":{"enum":["halfprom","halfheight"],"default":"halfprom","x-aeoi-provenance":"convention","description":"宽度的参考线：半 prominence（缺省）或半高（以 0 为基线；此时 y ≤ 0 的峰被去掉）"}},
 ["y"],{"x-aeoi-shape-constraints":["y: [n]","x: [n]"]},ver=V443)
fpk_out=outs("signal.measure.findpeaks",{"peaks":dict(M,description="峰高 [k]"),
 "indices":{"type":"array","items":{"type":"integer","minimum":0},"description":"峰的样点下标 [k]，从 0 起算（MATLAB 从 1 起算）"},
 "locations":{"oneOf":[M,{"type":"null"}],"description":"峰的位置 [k]（x 或秒）；未给 x 与 sample_rate_hz 时为 null，用 indices"},
 "location_unit":{"enum":["sample_index","x","s"]},
 "prominences":dict(M,description="每个峰的 prominence [k]"),
 "widths":dict(M,description="每个峰在参考线处的宽度 [k]（位置单位）"),
 "width_bounds":dict(M,description="宽度线的左右端点 [k, 2]（位置单位）"),
 "width_clipped":{"type":"array","items":{"type":"boolean"},"description":"该峰的宽度线在到达更高的峰或端点前没有与信号相交，端点取在基点（只可能出现在 halfheight）"},
 "width_reference":{"enum":["halfprom","halfheight"]},
 "sort":{"enum":["none","ascend","descend"]},
 "min_peak_height_effective":{"oneOf":[{"type":"number"},{"$ref":C+"NonFinite"}],"description":"实际用的高度门限：缺省 \"-Inf\"；halfheight 时至少为 0"},
 "n_local_maxima":{"type":"integer","minimum":0,"description":"过滤前的局部极大个数"}},
 ["peaks","indices","locations","location_unit","prominences","widths","width_bounds","width_clipped","width_reference","sort","min_peak_height_effective","n_local_maxima"],ver=V443)
B3.update({"calculus.diff.gradient":(grd,grd_in,grd_out),"signal.measure.findpeaks":(fpk,fpk_in,fpk_out)})
DESC.update({"calculus.diff.gradient":{"f":"数据：向量 [n]，或矩阵 [m, n]（row-major；MATLAB 是 column-major，先转置再展平）。有限实数","x":"沿第二个下标（向量时就是唯一方向）每个点的坐标 [n]，严格单调；与 dx 二选一","dx":"沿第二个下标的等间距步长（非零），带单位意义，不要猜 1；与 x 二选一","y":"矩阵时沿第一个下标每个点的坐标 [m]；与 dy 二选一；向量时不得给出","dy":"矩阵时沿第一个下标的步长；与 y 二选一；向量时不得给出"},
 "signal.measure.findpeaks":{"y":"信号 [n]，实数；可含 \"NaN\"（缺失，把信号分段），不可含 ±Inf","x":"每个样点的位置 [n]，严格递增；与 sample_rate_hz 二选一","sample_rate_hz":"采样率（Hz），位置为 k / fs 秒；与 x 二选一","min_peak_height":"只保留 y > 该值的峰（严格大于；= MATLAB MinPeakHeight）","threshold":"峰比两侧邻点中较高者至少高出该值（= MATLAB Threshold）","min_peak_prominence":"最小 prominence（= MATLAB MinPeakProminence）","min_peak_distance":"峰间最小距离，单位同位置（= MATLAB MinPeakDistance）；距离 ≤ 该值的较低峰被删去","npeaks":"最多返回的峰数（= MATLAB NPeaks），在排序之后截取","sort":"none（按位置）、ascend 或 descend（按峰高；= MATLAB SortStr）","width_reference":"halfprom（缺省，半 prominence）或 halfheight（半高，以 0 为基线；= MATLAB WidthReference）"}})

# ---- v0.4.44 (batch 12): signal.filter.conv, signal.spectral.xcorr (layer 2)
V444="0.4.0"
R_CONV=[{"type":"paper","cite":"T. Ogita, S. M. Rump, S. Oishi, Accurate sum and dot product, SIAM J. Sci. Comput. 26(6), 2005 (Dot2 与误差界，Thm 4.3)","doi":"10.1137/030601818"},
 {"type":"software","cite":"MATLAB conv / xcorr 的公开文档（shape full/same/valid；R_xy(m) = Σ x(n+m)·conj(y(n))，scaleopt none/biased/unbiased/normalized）；numpy.convolve / numpy.correlate 只作 V-11 对照"}]
CV_ERR=["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN"]+TAIL_ERR
cnv=man("signal.filter.conv","Convolution of two real sequences","两个实数序列的卷积（= MATLAB conv，也是多项式乘法）。shape：full（缺省，长度 n + m − 1）、same（长度 n，取 full 中从下标 ⌊m/2⌋ 起的一段，与 MATLAB 相同；numpy 的 same 长度为 max(n, m)，m 为偶数时起点也不同）、valid（长度 max(n − m + 1, 0)，不含补零边缘）。按作者决定用直接求和：每个元素是一次 Dot2 补偿点积，求和次序写死，结果逐位可复现、接近正确舍入，并给出严格误差界；不提供 FFT 卷积，计算量上限 n·m ≤ 1e8。只接受实数。","analysis",["signal","convolution","polynomial-multiplication","fir"],
 ["u、v 为非空一维有限实数向量","n·m ≤ 1e8"],["复数序列（本版本不支持）","FFT 卷积（长序列请分段重叠相加）","二维卷积 conv2","反卷积（deconv，另一个目标）"],
 "kernels::conv：c[k] = Σ_j u[j]·v[k−j]，j 递增，Dot2 累加（kernels::sum）；每个元素给出 Ogita–Rump–Oishi 误差界",
 R_CONV,"conv (kernels::conv)","T1",{"max_work":100000000},
 CV_ERR,[],sparse={},ver=V444,det="bitwise",backend=BACK_NUM("conv (kernels::conv)"))
cnv_in=ins("signal.filter.conv",{"u":M,"v":M,
 "shape":{"enum":["full","same","valid"],"default":"full","x-aeoi-provenance":"convention","description":"full（全部 n+m−1 个）、same（长度同 u，取 full 从下标 ⌊m/2⌋ 起的一段，= MATLAB）、valid（不含补零边缘）"}},
 ["u","v"],{"x-aeoi-shape-constraints":["u: [n]","v: [m]"]},ver=V444)
cnv_out=outs("signal.filter.conv",{"c":dict(M,description="卷积结果（按 shape 截取）"),
 "shape":{"enum":["full","same","valid"]},
 "full_length":{"type":"integer","minimum":1,"description":"full 卷积的长度 n + m − 1"},
 "offset":{"type":"integer","minimum":0,"description":"c[0] 在 full 卷积中的下标（full 0，same ⌊m/2⌋，valid m − 1）"}},
 ["c","shape","full_length","offset"],ver=V444)
XC_ERR=CV_ERR[:]+["E.DOMAIN.ZERO_ENERGY"]
xcr=man("signal.spectral.xcorr","Cross-correlation of real sequences","两个实数序列的互相关，或一个序列的自相关（= MATLAB xcorr）。R_xy(m) = Σ_n x[n+m]·y[n]（MATLAB 的约定；实数时没有共轭），滞后 m = −maxlag … maxlag，maxlag 缺省 N − 1；超过 N − 1 的滞后为 0。x、y 长度不同时较短的在末尾补零（只在 scale = none 时允许，与 MATLAB 相同）。scale：none（缺省）、biased（除以 N）、unbiased（除以 N − |m|）、normalized（除以 √(Σx²·Σy²)，零滞后的自相关为 1）。每个滞后是一次 Dot2 补偿点积，求和次序写死，结果逐位可复现，并给出严格误差界。只接受实数。","analysis",["signal","correlation","autocorrelation","xcorr"],
 ["x（及 y）为非空一维有限实数向量","scale ≠ none 时 x、y 等长","normalized 时 x、y 都不全为零","N·(2·min(maxlag, N−1)+1) ≤ 1e8"],["复数序列（本版本不支持）","矩阵的多通道互相关（MATLAB xcorr(X)）","FFT 实现"],
 "kernels::conv：每个滞后 R(m) 为一次 Dot2 点积（m ≥ 0 时按 y 的下标递增，m < 0 时按 x 的下标递增），再按 scale 做一次除法；normalized 的分母为 sqrt(Σx² · Σy²)，两个能量也用 Dot2",
 R_CONV,"xcorr (kernels::conv)","T1",{"max_work":100000000,"max_maxlag":10000000},
 XC_ERR,[],sparse={},ver=V444,det="bitwise",backend=BACK_NUM("xcorr (kernels::conv)"))
xcr_in=ins("signal.spectral.xcorr",{"x":M,
 "y":dict(M,**{"x-aeoi-provenance":"user","description":"第二个序列；省略时计算 x 的自相关"}),
 "maxlag":{"type":"integer","minimum":0,"x-aeoi-provenance":"user","description":"最大滞后；缺省 N − 1（N 为补零后的长度）"},
 "scale":{"enum":["none","biased","unbiased","normalized"],"default":"none","x-aeoi-provenance":"convention","description":"none、biased（/N）、unbiased（/(N−|m|)）、normalized（/√(Σx²Σy²)）；= MATLAB scaleopt"}},
 ["x"],{"x-aeoi-shape-constraints":["x: [N]","y: [N]（scale = none 时可不等长，较短的补零）"]},ver=V444)
xcr_out=outs("signal.spectral.xcorr",{"r":dict(M,description="R_xy(m)，m = −maxlag … maxlag，共 2·maxlag + 1 个"),
 "lags":{"type":"array","items":{"type":"integer"},"description":"与 r 对应的滞后 m"},
 "maxlag":{"type":"integer","minimum":0},
 "scale":{"enum":["none","biased","unbiased","normalized"]},
 "autocorrelation":{"type":"boolean","description":"y 省略时为 true"},
 "length":{"type":"integer","minimum":1,"description":"补零后的序列长度 N"},
 "zero_padded":{"oneOf":[{"enum":["x","y"]},{"type":"null"}],"description":"哪个序列被补零到等长；不补为 null"}},
 ["r","lags","maxlag","scale","autocorrelation","length","zero_padded"],ver=V444)
B3.update({"signal.filter.conv":(cnv,cnv_in,cnv_out),"signal.spectral.xcorr":(xcr,xcr_in,xcr_out)})
DESC.update({"signal.filter.conv":{"u":"第一个序列 [n]（有限实数）；same 的输出长度跟随它","v":"第二个序列 [m]（有限实数），例如 FIR 系数或多项式系数","shape":"full / same / valid；same 是 MATLAB 的定义（起点 ⌊m/2⌋），与 numpy 不同"},
 "signal.spectral.xcorr":{"x":"序列 [N]（有限实数）","y":"第二个序列（有限实数）；省略时算自相关。长度不同时只能用 scale = none，较短的在末尾补零","maxlag":"最大滞后（非负整数）；缺省 N − 1；更大的滞后输出 0","scale":"none / biased / unbiased / normalized（= MATLAB scaleopt：none / biased / unbiased / coeff）"}})

# ---- v0.4.45 (batch 13): signal.spectral.spectrogram, signal.spectral.hilbert (layer 2)
V445="0.4.0"
R_HB=[{"type":"textbook","cite":"A. V. Oppenheim, R. W. Schafer, Discrete-Time Signal Processing, 3rd ed., Pearson 2010, §12.2–12.4（离散希尔伯特变换与解析信号）、§10.3（短时傅里叶变换）"},
 {"type":"paper","cite":"S. L. Marple, Computing the discrete-time analytic signal via FFT, IEEE Trans. Signal Processing 47(9), 1999（MATLAB hilbert 的 h 序列）","doi":"10.1109/78.782222"},
 {"type":"software","cite":"MATLAB spectrogram / hilbert 的公开文档；scipy.signal.spectrogram / stft、scipy.signal.hilbert 只作 V-11 对照"}]
sgm=man("signal.spectral.spectrogram","Short-time Fourier transform and spectrogram","短时傅里叶变换与时频谱（= MATLAB [s, f, t, p] = spectrogram(x, window, noverlap, nfft, fs)）。参数、缺省值与分段流程与 signal.spectral.pwelch 完全相同（同一段解析代码与 kernels::fft::segment_fft，RI-1）：缺省 periodic Hamming、尽量 8 段 50% 重叠、nfft = max(256, 2^⌈log₂ L⌉)；只是不对各段取平均。返回复数 STFT s 与每段功率谱 p（均为 [频点, 段]，与 MATLAB 的矩阵取向相同）、频率 f 与段中心时间 t = (i·H + L/2)/fs。p 在各段上的平均就是 pwelch 的结果。","analysis",["signal","spectral","stft","spectrogram","time-frequency"],
 ["x 为非空一维向量（f64 或 c128）","noverlap < 段长","nfft ≥ 段长（同 pwelch）","sides = one 只用于实数输入"],
 ["多通道（逐通道调用）","分段去趋势（同 pwelch，本版本没有）","重分配谱、频率网格 f 的任意指定（MATLAB 的 f 向量形式）","nfft < 段长的绕回"],
 "与 pwelch PW-2/PW-3 同一套：第 i 段 x[i·H : i·H+L] 乘窗、补零到 nfft，kernels::fft 未归一化 DFT；s 取前 K 个频点（单边 K = ⌊nfft/2⌋+1，不乘 2）；p = |X|² / (fs·Σw²)（density）或 |X|² / (Σw)²（spectrum），单边时除直流与 Nyquist 外乘 2；t_i = (i·H + L/2) / fs",
 R_HB,"spectrogram (pwelch segments + kernels::fft)","T1",{"max_input_elements":10000000,"max_output_values":10000000},
 PW_ERR,[],sparse={},ver=V445,det="bitwise",backend=BACK_NUM("spectrogram (pwelch segments + kernels::fft)"," + aeoi-core kernels::fft"))
sgm_in=ins("signal.spectral.spectrogram",{"x":M,
 "window":WIN_PW,
 "window_symmetry":{"enum":["symmetric","periodic"],"x-aeoi-provenance":"convention"},
 "noverlap":{"type":"integer","minimum":0,"x-aeoi-provenance":"convention","description":"重叠样点数，缺省 ⌊L/2⌋，必须 < 段长"},
 "nfft":{"type":"integer","minimum":1,"x-aeoi-provenance":"convention","description":"DFT 长度，缺省 max(256, 2^⌈log₂ L⌉)；要求 ≥ 段长"},
 "sides":{"enum":["one","two"],"x-aeoi-provenance":"convention","description":"实数缺省 one，复数缺省 two；复数不得 sides=one"},
 "scaling":{"enum":["density","spectrum"],"default":"density","x-aeoi-provenance":"convention"},
 "sample_rate_hz":{"type":"number","exclusiveMinimum":0,"x-aeoi-provenance":"user","x-aeoi-unit":"Hz"}},
 ["x"],{"x-aeoi-shape-constraints":["x: [n]"]},ver=V445)
sgm_out=outs("signal.spectral.spectrogram",{"s":dict(M,description="复数短时傅里叶变换 [K, T]（c128；行是频点、列是段，= MATLAB s）；单边时不乘 2"),
 "p":dict(M,description="每段的功率谱（密度或功率）[K, T]（f64，= MATLAB p）；在 T 段上的平均等于 pwelch 的 pxx"),
 "frequency":dict(Q,description="K 个频点的频率：Hz（给了 sample_rate_hz）或 cycles/sample；与 fft、pwelch 在相同 nfft、sides、fs 下逐位相同"),
 "time":dict(Q,description="T 个段中心的时间 t_i = (i·H + L/2) / fs：s（给了 sample_rate_hz）或 samples"),
 "sides":{"enum":["one","two"]},
 "scaling":{"enum":["density","spectrum"]},
 "window":{"type":"string","description":"规范窗名，或 custom"},
 "window_symmetry":{"oneOf":[{"enum":["symmetric","periodic"]},{"type":"null"}],"description":"自定义窗为 null"},
 "segment_length":{"type":"integer"},
 "noverlap":{"type":"integer"},
 "nfft":{"type":"integer"},
 "n_segments":{"type":"integer"},
 "sample_rate_hz":{"oneOf":[{"type":"number"},{"type":"null"}],"description":"未给时为 null；公式里此时 fs = 1"}},
 ["s","p","frequency","time","sides","scaling","window","window_symmetry","segment_length","noverlap","nfft","n_segments","sample_rate_hz"],ver=V445)
HB_ERR=["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN"]+TAIL_ERR
hbt=man("signal.spectral.hilbert","Analytic signal, envelope and instantaneous phase/frequency","离散解析信号（= MATLAB hilbert）：z = x + j·H{x}，经 FFT 计算——X = fft(x, N)，乘以 h（h[0] = 1，1 ≤ k < ⌈N/2⌉ 时 2，N 为偶数时 h[N/2] = 1，其余 0），再逆变换（除以 N）。x 是实数（复数输入报错，不像 MATLAB 那样静默丢掉虚部）；n 给出时先补零或截断到 N。另外给出包络 |z|、展开的瞬时相位（rad，与 bode 的 BD-6 同一条展开规则）；给了 sample_rate_hz 时再给瞬时频率 (φ[k+1] − φ[k]) / 2π · fs（Hz，长度 N − 1）。x 为 [m, n] 时每行一个通道（同 fft）。","analysis",["signal","hilbert","analytic-signal","envelope","instantaneous-frequency"],
 ["x 为有限实数，形状 [n] 或 [m, n]","N ≥ 1"],["复数输入（MATLAB 丢弃虚部并警告；这里报错）","FIR 希尔伯特变换器（firpm 设计）","瞬时频率的平滑或非等距采样"],
 "X = kernels::fft(x 补零/截断到 N)；X[k] 乘 h[k]（乘 2 与置零都是精确的）；z = kernels::fft 逆变换 / N（实部、虚部各除以 N）；包络 = |z|；相位 = kernels::freqresp::unwrap_arg_rad(z)；瞬时频率 = ((φ[k+1] − φ[k]) / 2π)·fs",
 R_HB,"hilbert (kernels::fft + kernels::freqresp::unwrap_arg_rad)","T1",{"max_input_elements":10000000,"max_output_values":10000000},
 HB_ERR,[],sparse={},ver=V445,det="bitwise",backend=BACK_NUM("hilbert (kernels::fft + kernels::freqresp::unwrap_arg_rad)"," + aeoi-core kernels::fft"))
hbt_in=ins("signal.spectral.hilbert",{"x":M,
 "n":{"type":"integer","minimum":1,"maximum":10000000,"x-aeoi-provenance":"convention","description":"FFT 长度 N：x 先补零或截断到 N（= MATLAB hilbert(x, n)）；缺省为 x 的长度"},
 "sample_rate_hz":{"type":"number","exclusiveMinimum":0,"x-aeoi-provenance":"user","x-aeoi-unit":"Hz","description":"采样率；给出时才计算瞬时频率（Hz）"}},
 ["x"],{"x-aeoi-shape-constraints":["x: [n] 或 [m, n]，沿最后一维变换"]},ver=V445)
hbt_out=outs("signal.spectral.hilbert",{"z":dict(M,description="解析信号（c128），形状同 x（最后一维为 N）；实部等于补零/截断后的 x"),
 "envelope":dict(M,description="包络 |z|（f64）"),
 "phase":dict(M,description="展开的瞬时相位（rad）：首点取 (−π, π] 的主值，之后加相邻 atan2 之差折到 (−π, π] 的值；z = 0 的点为 NaN、不更新参考"),
 "inst_frequency":{"oneOf":[M,{"type":"null"}],"description":"瞬时频率 (φ[k+1] − φ[k]) / 2π · fs（Hz），最后一维长度 N − 1；未给 sample_rate_hz 时为 null"},
 "n":{"type":"integer","minimum":1,"description":"FFT 长度 N"},
 "sample_rate_hz":{"oneOf":[{"type":"number"},{"type":"null"}]},
 "phase_unit":{"const":"rad"}},
 ["z","envelope","phase","inst_frequency","n","sample_rate_hz","phase_unit"],ver=V445)
B3.update({"signal.spectral.spectrogram":(sgm,sgm_in,sgm_out),"signal.spectral.hilbert":(hbt,hbt_in,hbt_out)})
DESC.update({"signal.spectral.spectrogram":{"x":"要分析的序列：f64 或 c128，一维 [n]","window":"同 pwelch：窗名字（缺省 hamming）、正整数段长，或窗向量","window_symmetry":"periodic（缺省，同 pwelch）或 symmetric；给出窗向量时不得再写","noverlap":"重叠样点数，缺省 ⌊L/2⌋，必须 < 段长","nfft":"DFT 长度，缺省 max(256, 2^⌈log₂ L⌉)；要求 ≥ 段长","sides":"one 或 two：实数缺省 one，复数缺省 two","scaling":"density（缺省，MATLAB 'psd'）或 spectrum（MATLAB 'power'）","sample_rate_hz":"采样率（Hz）。给出时 frequency 以 Hz、time 以秒为单位，否则分别为 cycles/sample 与 samples"},
 "signal.spectral.hilbert":{"x":"实信号：f64 或 i64，形状 [n] 或 [m, n]（每行一个通道）","n":"FFT 长度 N（补零或截断；缺省为 x 的长度）","sample_rate_hz":"采样率（Hz）；给出时计算瞬时频率"}})

# ---- v0.4.46 (batch 14): stats.describe.cov (cov, corrcoef), stats.describe.histcounts (layer 2)
V446="0.4.0"
R_HIST=[{"type":"software","cite":"MATLAB histcounts 的公开文档（左闭右开、最后一箱右闭；Normalization count / probability / pdf / cdf / countdensity / cumcount）；numpy.histogram 只作 V-11 对照"}]
CC_ERR=STAT_ERR[:]
cvm=man("stats.describe.cov","Covariance and correlation matrices","协方差矩阵（= MATLAB cov）与相关系数矩阵（kind = correlation，= MATLAB corrcoef；TG-1）。x 的行是观测、列是变量：[n, p] 给 p×p 矩阵，一维 [n] 是一个变量；给了 y 时 x、y 是两个等长向量（= cov(x, y)，2×2）。两遍法：先补偿求均值，再把中心化后的乘积用 Dot2 累加；矩阵逐位对称，对角线与 stats.describe.moments 的方差逐位相同。normalization 缺省 sample（除以 n−1）；nanflag 缺省 includenan（涉及 NaN 的元素为 NaN），可选 omitrows（删去任何含 NaN 的行，= corrcoef 'Rows','complete'）。相关系数按 MATLAB：r_ij = (c_ij/√c_ii)/√c_jj，|r| > 1 截到 ±1，对角线置 1；常数变量的行列为 NaN 并告警。本版本不给 p 值。","analysis",["statistics","covariance","correlation","cov","corrcoef"],
 ["x 为 [n] 或 [n, p] 的实数（f64），行是观测","给 y 时 x、y 是等长一维向量","x 允许 NaN / Inf（R-2 的有意例外，同 10.59）"],["corrcoef 的 p 值与置信区间（需要 t 分布，留待 regress / fitlm）","'pairwise'（partialrows）删行","加权协方差","复数数据"],
 "kernels::stats::covariance：Neumaier 均值，d = x − μ，c_ij = Dot2 Σ_k d_ik d_jk / (n−1 或 n)，i ≤ j 后镜像；correlation：d_i = √c_ii，r_ij = (c_ij/d_i)/d_j，截到 [−1, 1]，对角线 1；后置条件的半正定检查用 kernels::eig::sym_jacobi",
 R_STATS[:2],"stats::cov (kernels::stats + kernels::sum + kernels::eig)","T1",{"max_elements":10000000,"max_variables":500},
 CC_ERR,["W.DOMAIN.ZERO_VARIANCE"],sparse={},ver=V446,det="bitwise",backend=BACK_NUM("stats::cov (kernels::stats + kernels::sum + kernels::eig)"))
cvm_in=ins("stats.describe.cov",{"x":M,
 "y":dict(M,**{"x-aeoi-provenance":"user","description":"第二个变量（与 x 等长的一维向量）；给出时结果是 2×2"}),
 "kind":{"enum":["covariance","correlation"],"default":"covariance","x-aeoi-provenance":"convention","description":"covariance（= cov）或 correlation（= corrcoef）"},
 "normalization":{"enum":["sample","population"],"default":"sample","x-aeoi-provenance":"convention","description":"sample = 除以 n−1（MATLAB w=0）；population = 除以 n（w=1）；对 correlation 结果没有影响"},
 "nanflag":{"enum":["includenan","omitrows"],"default":"includenan","x-aeoi-provenance":"convention","description":"includenan：涉及 NaN 的元素为 NaN；omitrows：删去任何变量含 NaN 的观测行"}},
 ["x"],{"x-aeoi-shape-constraints":["x: [n] 或 [n, p]（行是观测）","y: [n]"]},ver=V446)
cvm_out=outs("stats.describe.cov",{"matrix":dict(M,description="p×p 协方差或相关系数矩阵（逐位对称）"),
 "kind":{"enum":["covariance","correlation"]},
 "means":dict(M,description="每个变量的均值 [p]（用到的观测上）"),
 "n_observations":{"type":"integer","minimum":0,"description":"实际用到的观测行数"},
 "n_rows_omitted":{"type":"integer","minimum":0,"description":"omitrows 删去的行数"},
 "n_variables":{"type":"integer","minimum":1},
 "two_vectors":{"type":"boolean","description":"是否为 cov(x, y) 形式"},
 "normalization":{"enum":["sample","population"]},
 "nanflag":{"enum":["includenan","omitrows"]}},
 ["matrix","kind","means","n_observations","n_rows_omitted","n_variables","two_vectors","normalization","nanflag"],ver=V446)
HC_ERR=STAT_ERR[:]+["E.VALIDATION.GRID"]
hcn=man("stats.describe.histcounts","Histogram bin counts","直方图计数（= MATLAB histcounts）。分箱必须显式给出：nbins（在数据的有限最小值到最大值之间等宽，或在 bin_limits 之间）或 edges（严格递增，可含 ±Inf）；不提供 MATLAB 的 auto 分箱。第 k 箱是 [e_k, e_{k+1})，最后一箱右端闭合，与 MATLAB 相同。x 可以是任意形状（展平计数），NaN 不计入，超出边界的值不计入并分别报告个数。normalization：count（缺省）、probability、pdf、cdf、countdensity、cumcount；概率类的分母是 x 中非 NaN 元素的个数（含超出边界的）。另给每个元素所在箱的编号（从 0 起算，不计入为 −1）。","analysis",["statistics","histogram","histcounts","binning"],
 ["x 为实数数组（可含 NaN / Inf）","nbins 与 edges 恰好给一个","edges 严格递增、不含 NaN"],["auto 分箱（MATLAB 的边界取整规则未公开）","BinWidth、BinMethod（integers、sturges 等）","二维直方图 histcounts2","加权计数"],
 "kernels::stats：等宽边界 w = (hi − lo)/nbins，e_k = lo + k·w，首尾两个边界取 lo、hi 本身；每个值二分查找 e_k ≤ v < e_{k+1}（v = 最后一个边界归最后一箱），比较都是精确的",
 R_HIST,"stats::histcounts (kernels::stats)","T1",{"max_elements":10000000,"max_bins":1000000},
 HC_ERR,[],sparse={},ver=V446,det="bitwise",backend=BACK_NUM("stats::histcounts (kernels::stats)"))
hcn_in=ins("stats.describe.histcounts",{"x":M,
 "nbins":{"type":"integer","minimum":1,"x-aeoi-provenance":"user","description":"等宽箱数；范围缺省为 x 有限值的 [min, max]（全部相等时为 [v−0.5, v+0.5]）"},
 "edges":dict(M,**{"x-aeoi-provenance":"user","description":"箱边界，严格递增，至少 2 个；可含 ±Inf"}),
 "bin_limits":{"type":"array","items":{"type":"number"},"minItems":2,"maxItems":2,"x-aeoi-provenance":"user","description":"与 nbins 一起用：[lo, hi]，有限且 lo < hi"},
 "normalization":{"enum":["count","probability","pdf","cdf","countdensity","cumcount"],"default":"count","x-aeoi-provenance":"convention","description":"= MATLAB Normalization"}},
 ["x"],{"x-aeoi-shape-constraints":["x: 任意形状，展平","edges: [nbins + 1]"]},ver=V446)
hcn_out=outs("stats.describe.histcounts",{"values":dict(M,description="按 normalization 处理后的每箱值 [nbins]"),
 "counts":{"type":"array","items":{"type":"integer","minimum":0},"description":"每箱的原始计数"},
 "edges":dict(M,description="实际用到的箱边界 [nbins + 1]"),
 "bin":{"type":"array","items":{"type":"integer","minimum":-1},"description":"x 展平后每个元素所在的箱（从 0 起算；NaN 或超出边界为 −1）"},
 "normalization":{"enum":["count","probability","pdf","cdf","countdensity","cumcount"]},
 "edges_source":{"enum":["edges","bin_limits","data_range"]},
 "n_counted":{"type":"integer","minimum":0},
 "n_nan":{"type":"integer","minimum":0},
 "n_below":{"type":"integer","minimum":0},
 "n_above":{"type":"integer","minimum":0},
 "normalization_denominator":{"type":"number","description":"概率类归一化的分母：x 中非 NaN 元素的个数"}},
 ["values","counts","edges","bin","normalization","edges_source","n_counted","n_nan","n_below","n_above","normalization_denominator"],ver=V446)
B3.update({"stats.describe.cov":(cvm,cvm_in,cvm_out),"stats.describe.histcounts":(hcn,hcn_in,hcn_out)})
DESC.update({"stats.describe.cov":{"x":"数据：[n, p]（行是观测、列是变量）或一维 [n]（一个变量）；允许 NaN / Inf","y":"可选：第二个变量，与 x 等长的一维向量（= MATLAB cov(x, y)）","kind":"covariance（缺省）或 correlation（corrcoef）","normalization":"sample（除以 n−1，缺省）或 population（除以 n）","nanflag":"includenan（缺省）或 omitrows（删去含 NaN 的行）"},
 "stats.describe.histcounts":{"x":"要计数的数据，任意形状（展平）；NaN 不计入","nbins":"等宽箱数（与 edges 二选一）","edges":"箱边界（与 nbins 二选一），严格递增","bin_limits":"与 nbins 一起：箱的范围 [lo, hi]","normalization":"count（缺省）、probability、pdf、cdf、countdensity、cumcount"}})

# ---- v0.4.47 (batch 15): ode.ivp.solve method = "ode23" (TG-1), calculus.quadrature.integral2 (layer 2)
V447="0.4.0"
ode_in["properties"]["method"]={"enum":["ode45","ode23","ode15s"],"default":"ode45","x-aeoi-provenance":"convention","description":"ode45（缺省）：Dormand–Prince 5(4)；ode23：Bogacki–Shampine 3(2)（= MATLAB ode23、scipy RK23），三阶 Hermite 稠密输出，不做刚性检测"}
ode_out["properties"]["method"]={"enum":["ode45","ode23","ode15s"],"description":"实际使用的方法（回显）"}
ode_out["required"]=ode_out["required"]+["method"]
ode["description"]=ode["description"]+" method = \"ode23\"（v0.4.47）改用 Bogacki–Shampine 3(2)（= MATLAB ode23、scipy RK23）：同一个显式 Runge–Kutta 内核与步长控制，误差指数 −1/3，三阶 Hermite 稠密输出；适合宽松容差，不做刚性检测。"
ode["provenance"]["references"]=ode["provenance"]["references"]+[{"type":"paper","cite":"P. Bogacki, L. F. Shampine, A 3(2) pair of Runge-Kutta formulas, Appl. Math. Lett. 2(4), 1989","doi":"10.1016/0893-9659(89)90079-7"}]
ode["provenance"]["algorithm"]=ode["provenance"]["algorithm"]+" method = ode23：Bogacki–Shampine 3(2)，系数与 scipy.integrate.RK23 相同（10.18 OD-2a），同一内核与步长控制，误差指数 −1/3、初始步长幂 1/3，稠密输出 y_old + h·Q·[x, x², x³]，不做刚性检测。"
DESC["ode.ivp.solve"]["method"]="ode45（缺省，= MATLAB ode45）或 ode23（= MATLAB ode23，低阶、宽松容差时更省）或 ode15s（刚性显式形式 ODE，1–5 阶隐式 NDF/BDF）"
ode["description"]+=" method=ode15s 适合刚性显式形式 ODE（1–5 阶隐式 NDF/BDF，前向自动微分雅可比，不支持 DAE）。"
ode["provenance"]["algorithm"]+=" ode15s 采用准等步长 1–5 阶 NDF/BDF、修正 Newton 与共享 LU，按后向差分多项式输出（OD-2b）。"
ode["provenance"]["references"].append({"type":"paper","cite":"Shampine & Reichelt, The MATLAB ODE Suite, 1997","doi":"10.1137/S1064827594276424"})
ode_in["properties"]["method"]["description"]+="；ode15s：刚性显式形式 ODE 的隐式 NDF/BDF 法"

EXPR_X={"type":"string","minLength":1,"maxLength":10000}
YLIM={"anyOf":[{"type":"number"},{"enum":["Inf","-Inf"]},dict(EXPR_X,description="外层变量的表达式（3.15），如 \"x^2\"、\"sqrt(1 - x^2)\"")]}
i2=man("calculus.quadrature.integral2","Double integral over a planar region","二重积分 ∫_{xa}^{xb} ∫_{ya(x)}^{yb(x)} f(x, y) dy dx（= MATLAB integral2 的 'iterated' 方法）。f 用 3.15 表达式写；x 的积分限是数或 ±Inf，y 的积分限可以是数、±Inf 或外层变量的表达式（非矩形区域）。外层与内层都用 integral 的全局自适应 Gauss–Kronrod (7, 15) 与变量替换（同一内核）；内层容差为外层的 1/10，内层误差估计积分后计入报告的误差。缺省 rel_tol = 1e-6、abs_tol = 1e-10（同 MATLAB integral2，比本规范 integral 的缺省宽）。达不到容差时报错并给出当前估计。","analysis",["integral","double-integral","quadrature","calculus"],
 ["f 在区域上可积","x_limits 为数或 ±Inf；y_limits 为数、±Inf 或只含外层变量与参数的表达式"],["MATLAB 'tiled'（二维分块）方法","三重积分 integral3","区域内部的奇点（需在奇点处分块）","极坐标等变量替换（调用方自己换）"],
 "外层：对 x 做 integral 的自适应 GK(7,15)（变量替换、初始 10 段、二分最差子区间、补偿求和、子区间上限 650）；被积函数 F(x) = 内层自适应 GK(7,15) 对 y 在 [ya(x), yb(x)] 上的积分（rel_tol/10、abs_tol/10），按 x 的位模式缓存。误差 = max(外层 Σ 误差估计, |外层再二分一次后的变化|) + ∫ 内层误差估计 dx",
 [{"type":"textbook","cite":"R. Piessens, E. de Doncker-Kapenga, C. W. Überhuber, D. K. Kahaner, QUADPACK, Springer 1983（qk15、qag）"},
  {"type":"paper","cite":"L. F. Shampine, MATLAB program for quadrature in 2D, Appl. Math. Comput. 202(1), 2008（integral2 的 tiled 与 iterated）","doi":"10.1016/j.amc.2008.02.012"}],
 "quad::integral2 (iterated adaptive Gauss–Kronrod 7–15)","T1",{"max_intervals":650,"max_evaluations":20000000,"max_expression_length":4096},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.RANGE","E.VALIDATION.EXPRESSION","E.NUMERICAL.NON_FINITE_EVALUATION","E.NUMERICAL.NO_CONVERGENCE","E.RESOURCE.COMPUTE_LIMIT","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 [],sparse={},ver=V447,backend=BACK_NUM("quad::integral2"))
i2_in=ins("calculus.quadrature.integral2",{"expression":EXPR,
 "variables":{"type":"array","items":NAME,"minItems":2,"maxItems":2,"default":["x","y"],"x-aeoi-provenance":"convention","description":"[外层变量, 内层变量]，缺省 [\"x\", \"y\"]"},
 "params":PARAMS,
 "x_limits":{"type":"array","items":LIM,"minItems":2,"maxItems":2,"x-aeoi-provenance":"supplied","description":"外层积分限 [xa, xb]，可以是 \"Inf\" / \"-Inf\"；xa > xb 时结果取负"},
 "y_limits":{"type":"array","items":YLIM,"minItems":2,"maxItems":2,"x-aeoi-provenance":"supplied","description":"内层积分限 [ya, yb]：数、\"Inf\" / \"-Inf\"，或外层变量的表达式"},
 "rel_tol":{"type":"number","minimum":0,"default":1e-6,"x-aeoi-provenance":"convention","description":"相对容差（缺省 1e-6，同 MATLAB integral2）"},
 "abs_tol":{"type":"number","minimum":0,"default":1e-10,"x-aeoi-provenance":"convention","description":"绝对容差（缺省 1e-10，同 MATLAB integral2）"}},["expression","x_limits","y_limits"],ver=V447)
i2_out=outs("calculus.quadrature.integral2",{"value":{"type":["number","string"]},"error_estimate":{"type":["number","string"]},
 "tolerances":{"type":"object","description":"rel_tol、abs_tol 与内层用的 inner_rel_tol、inner_abs_tol（回显）"},
 "limits":{"type":"object","description":"x、y 积分限（按请求回显）"},"variables":{"type":"array","items":{"type":"string"}},
 "method":{"const":"iterated"},"outer_intervals":{"type":"integer"},"inner_integrals":{"type":"integer","description":"算过的内层积分个数（缓存后）"},
 "evaluations":{"type":"integer","description":"被积函数 f 的求值次数"}},
 ["value","error_estimate","tolerances","limits","variables","method","outer_intervals","inner_integrals","evaluations"],ver=V447)
B3.update({"calculus.quadrature.integral2":(i2,i2_in,i2_out)})
DESC.update({"calculus.quadrature.integral2":{"expression":"被积函数 f(x, y)，3.15 表达式","variables":"[外层变量, 内层变量]，缺省 [\"x\", \"y\"]","params":"参数名 → 数值","x_limits":"外层积分限 [xa, xb]（数或 \"Inf\" / \"-Inf\"）","y_limits":"内层积分限 [ya, yb]：数、\"Inf\" / \"-Inf\"，或外层变量的表达式，如 [0, \"x\"]、[\"-sqrt(1 - x^2)\", \"sqrt(1 - x^2)\"]","rel_tol":"相对容差（缺省 1e-6）","abs_tol":"绝对容差（缺省 1e-10）"}})

# ---- v0.4.48 (batch 16, layer 3): interp.grid.spline (MATLAB spline / pchip), interp.grid.interp2
V448="0.4.0"
EXTRAP={"enum":["error","nan","clamp","extrapolate"],"default":"error","x-aeoi-provenance":"convention"}
ITP_ERR=["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.GRID","E.VALIDATION.OPTION_CONFLICT","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.DOMAIN.EXTRAPOLATION_REQUIRED","E.NUMERICAL.SINGULAR","E.RESOURCE.OUTPUT_TOO_LARGE","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"]
spl=man("interp.grid.spline","Piecewise-cubic interpolant (pp form)","分段三次插值多项式（= MATLAB spline 与 pchip）：给定严格递增的 x 与数据 y，返回 pp 形式（breaks 与每段系数，MATLAB mkpp 的次序）和节点斜率。method = spline（缺省，not-a-knot；给 end_slopes 则为固定端点斜率的样条，= MATLAB spline(x, [s0 y sn])）或 pchip（保形）。可选在 xq 上求值及 1、2 阶导数；范围外规则同 interp1（缺省报错）。","analysis",["interpolation","spline","pchip","pp","derivative"],
 ["x 为 [n] 严格递增，n ≥ 2","y 为 [n] 或 [k, n]（每行一个通道）","end_slopes 为 [2] 或 [k, 2]，只用于 spline"],
 ["平滑样条与拟合（csaps、有噪声数据）","周期样条与二阶导端点条件","makima、B 样条形式（spapi）","pp 的积分（ppint）"],
 "斜率：spline 为 not-a-knot 或 clamped 端点条件的三对角方程组（LAPACK dgtsv 部分选主元；not-a-knot 在 n = 3 时为抛物线、n = 2 时为直线；clamped 首末行为恒等式），pchip 为 Fritsch–Butland 加权调和平均与保形端点公式；与 interp1 同一内核。系数 c = [t/h, (m − s_i)/h − t, s_i, y_i]，t = (s_i + s_{i+1} − 2m)/h。求值 ((c0·d + c1)·d + c2)·d + c3，导数 (3c0·d + 2c1)·d + c2 与 6c0·d + 2c1；xq 恰为节点时值取该点的 y，导数取所在段（最后一个节点取最后一段）",
 [{"type":"textbook","cite":"C. de Boor, A Practical Guide to Splines, rev. ed., Springer 2001, Ch. IV（not-a-knot、complete 端点条件）"},
  {"type":"paper","cite":"F. N. Fritsch, J. Butland, A method for constructing local monotone piecewise cubic interpolants, SIAM J. Sci. Stat. Comput. 5(2), 1984","doi":"10.1137/0905021"},
  {"type":"textbook","cite":"C. Moler, Numerical Computing with MATLAB, SIAM 2004, §3（pchip、spline）"}],
 "spline::pp (piecewise cubic Hermite, not-a-knot / clamped / pchip slopes)","T1",{"max_points":10000000,"max_output_values":10000000},
 ITP_ERR,["W.ACCURACY.EXTRAPOLATED"],sparse={},ver=V448,backend=BACK_NUM("pp::spline"))
spl_in=ins("interp.grid.spline",{"x":M,"y":M,
 "method":{"enum":["spline","pchip"],"default":"spline","x-aeoi-provenance":"convention"},
 "end_slopes":M,"xq":M,
 "derivatives":{"type":"integer","minimum":0,"maximum":2,"default":0,"x-aeoi-provenance":"convention"},
 "extrapolation":EXTRAP},["x","y"],
 {"x-aeoi-shape-constraints":["x: [n] 严格递增","y: [n] 或 [k, n]","end_slopes: [2] 或 [k, 2]","xq: [q]"]},ver=V448)
spl_out=outs("interp.grid.spline",{"pp":{"type":"object","description":"form = \"pp\"；breaks [n]；coefs：y 为 [n] 时 [n−1, 4]，为 [k, n] 时 [k, n−1, 4]，每段 [c0, c1, c2, c3] 对应 c0·d³ + c1·d² + c2·d + c3，d = x − breaks[i]；pieces、order = 4、dim = k"},
 "slopes":dict(M,description="节点处的一阶导：[n] 或 [k, n]"),
 "method":{"enum":["spline","pchip"]},"end_conditions":{"enum":["not-a-knot","clamped","pchip"]},
 "yq":dict(M,description="xq 上的值：[q] 或 [k, q]（给了 xq 才有）"),"dyq":dict(M,description="一阶导（derivatives ≥ 1）"),"d2yq":dict(M,description="二阶导（derivatives = 2）"),
 "derivatives":{"type":"integer"},"extrapolation":{"enum":["error","nan","clamp","extrapolate"]},
 "out_of_range_count":{"type":"integer","description":"落在 [x_0, x_{n−1}] 之外的查询点个数"}},
 ["pp","slopes","method","end_conditions"],ver=V448)
it2=man("interp.grid.interp2","2-D gridded interpolation (meshgrid layout)","二维网格插值（= MATLAB interp2(X, Y, V, Xq, Yq, method)）：x [nx]、y [ny] 严格递增，v 为 [ny, nx]（同 MATLAB meshgrid：行对应 y、列对应 x）。方法 linear（缺省）、nearest、cubic（三次卷积，要求等距网格）、spline（张量积 not-a-knot 样条）。查询可以是散点 (xq[k], yq[k])，也可以是网格 xq × yq（query = grid，结果 [len(yq), len(xq)]）。查询点超出网格时缺省报错，由调用方选择 nan、clamp 或 extrapolate（同 interp1）。","analysis",["interpolation","interp2","bilinear","bicubic","spline","grid"],
 ["x、y 为严格递增的坐标向量","v 为 [len(y), len(x)]（meshgrid 布局）","cubic：每个方向等距、至少 3 个点"],
 ["散乱数据（griddata）","三维及更高维（interp3、interpn）","makima","图像缩放（imresize 的抗混叠）"],
 "先沿 x、后沿 y：对需要的每一行沿 x 做一维插值，再沿 y 对这些行值做一维插值；坐标恰为网格节点时直接取该行 / 列。linear：slope·(v − a_i) + f_i（同 interp1）。nearest：每个方向中点归右。cubic：Keys 三次卷积（a = −1/2），端点外的邻点取 3f_0 − 3f_1 + f_2（对二次函数精确）。spline：每行沿 x 的 not-a-knot 样条，再对 x 处的行值沿 y 做 not-a-knot 样条（与 interp1 同一内核）。范围外：error（缺省，E.DOMAIN.EXTRAPOLATION_REQUIRED）/ nan / clamp（坐标截到网格边界）/ extrapolate（延长边上那一段；nearest 取边界值）",
 [{"type":"paper","cite":"R. G. Keys, Cubic convolution interpolation for digital image processing, IEEE Trans. ASSP 29(6), 1981","doi":"10.1109/TASSP.1981.1163711"},
  {"type":"textbook","cite":"C. de Boor, A Practical Guide to Splines, rev. ed., Springer 2001, Ch. XVII（张量积样条）"}],
 "interp2::eval (row-then-column 1-D kernels: linear / nearest / Keys cubic convolution / not-a-knot spline)","T1",{"max_points":10000000,"max_output_values":10000000},
 ITP_ERR,["W.ACCURACY.EXTRAPOLATED"],sparse={},ver=V448,backend=BACK_NUM("interp2::eval"))
it2_in=ins("interp.grid.interp2",{"x":M,"y":M,"v":M,"xq":M,"yq":M,
 "method":{"enum":["linear","nearest","cubic","spline"],"default":"linear","x-aeoi-provenance":"convention"},
 "query":{"enum":["points","grid"],"default":"points","x-aeoi-provenance":"convention"},
 "extrapolation":EXTRAP},["x","y","v","xq","yq"],
 {"x-aeoi-shape-constraints":["x: [nx] 严格递增","y: [ny] 严格递增","v: [ny, nx]","points：xq、yq 等长 [q]；grid：xq [mx]、yq [my]"]},ver=V448)
it2_out=outs("interp.grid.interp2",{"vq":dict(M,description="插值结果：points 为 [q]；grid 为 [len(yq), len(xq)]（行对应 yq）；extrapolation = nan 时范围外为 NaN"),
 "method":{"enum":["linear","nearest","cubic","spline"]},"query":{"enum":["points","grid"]},"extrapolation":{"enum":["error","nan","clamp","extrapolate"]},
 "out_of_range_count":{"type":"integer","description":"落在网格之外的查询点个数"},"layout":{"const":"meshgrid"}},
 ["vq","method","query","extrapolation","out_of_range_count","layout"],ver=V448)
B3.update({"interp.grid.spline":(spl,spl_in,spl_out),"interp.grid.interp2":(it2,it2_in,it2_out)})
DESC.update({"interp.grid.spline":{"x":"采样点 [n]，严格递增","y":"采样值：[n]，或 [k, n]（k 个通道，每行一个）","method":"spline（缺省，not-a-knot 三次样条，= MATLAB spline）或 pchip（保形，不过冲，= MATLAB pchip）","end_slopes":"固定端点斜率 [s0, sn]（多通道 [k, 2]）：= MATLAB spline(x, [s0 y sn])；只用于 spline","xq":"可选的查询点 [q]；不给则只返回 pp 形式","derivatives":"在 xq 上另给几阶导数：0（缺省，只给值）、1、2","extrapolation":"查询点超出 [x 的最小值, 最大值] 时：error（缺省）、nan、clamp（值取端点、导数为 0）、extrapolate（延长端点那一段）。不确定时问用户"},
 "interp.grid.interp2":{"x":"x 方向网格坐标 [nx]，严格递增","y":"y 方向网格坐标 [ny]，严格递增","v":"网格值 [ny, nx]：v[j][i] 是 (x_i, y_j) 处的值（同 MATLAB meshgrid 的 V；scipy / ndgrid 的 [nx, ny] 要先转置）","xq":"查询点的 x 坐标","yq":"查询点的 y 坐标","method":"linear（缺省）、nearest、cubic（三次卷积，等距网格）、spline（张量积样条）","query":"points（缺省，xq、yq 等长，逐点配对）或 grid（xq × yq 网格，结果 [len(yq), len(xq)]）","extrapolation":"查询点超出网格时：error（缺省）、nan、clamp（坐标截到网格边界）、extrapolate（延长边上那一段）。不确定时问用户"}})

# ---- v0.4.50 (batch 17, layer 3): stats.regression.regress, optim.local.fminunc
V450="0.4.0"
rg=man("stats.regression.regress","Multiple linear regression","多元线性回归（= MATLAB [b, bint, r, rint, stats] = regress(y, X, alpha)）：最小二乘系数 b 及其置信区间、残差及留一残差区间（区间不含 0 的观测列为 outliers）、R²、F 统计量及其 p 值、误差方差；另给每个系数的标准误、t 值与双侧 p 值。X 自己带常数列（同 MATLAB，不自动加截距）；没有常数列时 R² 与 F 的含义改变，发警告。含 NaN 的行被跳过（同 MATLAB）。最小二乘与 polyfit 同一内核（列缩放 QR、秩检验、迭代精化），t、F 分布用正则化不完全 Beta 函数。","analysis",["regression","least-squares","statistics","regress","confidence-interval","p-value"],
 ["X 为 [n, p]，每行一个观测","有效观测数 > p","误差独立、同方差、正态（区间与 p 值的前提）"],
 ["加权回归、稳健回归（robustfit）","交互项、类别变量的自动编码（fitlm）","预测区间（以后的 fitlm / predict）"],
 "b：X·D⁻¹ 的 Householder QR（D = 列 2-范数），秩检验 |r_jj|/‖X_j‖ ≤ max(n, p)·u·max（不满秩报 E.VALIDATION.RANK_DEFICIENT），校正的半正规方程精化至多 3 步。σ̂² = ‖r‖²/ν，ν = n − p；se_j = σ̂·‖R⁻¹ 的第 j 行‖；bint = b ± t_{1−α/2,ν}·se；t_j = b_j/se_j，p_j = P(|T_ν| ≥ |t_j|)。rint：h_i = ‖Q 的第 i 行‖²，σ̂_(i)² = (ν·σ̂²/(ν−1) − r_i²/((ν−1)(1−h_i)))₊，r_i ± t_{1−α/2,ν−1}·sqrt(1−h_i)·σ̂_(i)（ν = 1 时用 σ̂ 与 t_ν；1 − h_i ≤ sqrt(u) 时区间为 ±Inf）。R² = 1 − SSE/TSS，F = (RSS/(p−1))/σ̂²，p_F = P(F_{p−1,ν} ≥ F)。t、F 尾概率：I_x(a, b) 的连分式（Lentz），ln B 对大自由度用 Stirling 差分；t 分位数用 zeroin（fzero 内核）",
 [{"type":"textbook","cite":"N. R. Draper, H. Smith, Applied Regression Analysis, 3rd ed., Wiley 1998, Ch. 2–5"},
  {"type":"textbook","cite":"S. Chatterjee, A. S. Hadi, Sensitivity Analysis in Linear Regression, Wiley 1988（留一方差 σ̂_(i)）"},
  {"type":"textbook","cite":"Å. Björck, Numerical Methods for Least Squares Problems, SIAM 1996, §2.4（校正的半正规方程）"},
  {"type":"textbook","cite":"W. H. Press et al., Numerical Recipes, 3rd ed., CUP 2007, §6.4（不完全 Beta 函数）"}],
 "regress::fit (linreg kernel: column-scaled Householder QR + refinement; dist kernel: incomplete beta)","T1",{"max_columns":500,"max_rows":1000000},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.RANK_DEFICIENT","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.DOMAIN.NO_CONSTANT","W.NUMERICAL.ILL_CONDITIONED"],sparse={},ver=V450,backend=BACK_NUM("regress::fit"))
rg_in=ins("stats.regression.regress",{"y":M,"X":M,"alpha":{"type":"number","exclusiveMinimum":0,"exclusiveMaximum":1,"default":0.05,"x-aeoi-provenance":"convention"}},["y","X"],
 {"x-aeoi-shape-constraints":["y: [n]","X: [n, p]（p = 1 时也可写 [n]）","n 中不含 NaN 的行数 > p"]},ver=V450)
rg_out=outs("stats.regression.regress",{"b":dict(M,description="系数 [p]，顺序同 X 的列"),"bint":dict(M,description="系数的 100(1−α)% 置信区间 [p, 2]"),
 "r":dict(M,description="残差 [n]，跳过的行为 NaN"),"rint":dict(M,description="留一残差区间 [n, 2]（MATLAB regress 的 rint）"),
 "stats":{"type":"object","description":"r_squared、f_statistic、f_p_value、error_variance（p = 1 时 F 与 p 值为 NaN）"},
 "stats_vector":{"type":"array","description":"MATLAB 的 stats：[R², F, p, σ̂²]"},
 "std_errors":dict(M,description="系数标准误 [p]"),"t":dict(M,description="t 值 b/se [p]"),"p_values":dict(M,description="双侧 p 值 [p]"),
 "dof":{"type":"integer","description":"残差自由度 ν = 有效行数 − p"},"rows_used":{"type":"integer"},"alpha":{"type":"number"},
 "t_critical":{"type":["number","string"],"description":"t_{1−α/2, ν}"},"has_constant":{"type":"boolean","description":"X 是否有常数列（或能组合出常数）"},
 "outliers":{"type":"array","description":"rint 不含 0 的观测下标（从 0 起算）"}},
 ["b","bint","r","rint","stats","stats_vector","std_errors","t","p_values","dof","rows_used","alpha","t_critical","has_constant","outliers"],ver=V450)
fmu=man("optim.local.fminunc","Unconstrained smooth minimization (quasi-Newton)","无约束光滑函数的局部最小化（= MATLAB fminunc，quasi-newton 算法）：目标用 3.15 的表达式语言写，梯度由自动微分精确求得（MATLAB 缺省用有限差分）。BFGS 更新逆 Hessian，强 Wolfe 线搜索。缺省容差同 MATLAB（optimality 1e-6、step 1e-6、400 次迭代、100·n 次求值）。收敛后用精确梯度的中心差分构造 Hessian，检查不是鞍点或极大值。不收敛时报错并附最好的点。","analysis",["optimization","unconstrained","quasi-newton","bfgs","fminunc"],
 ["目标在 x0 附近光滑（二阶连续可微）","x0 由调用方给出"],["有约束的问题（fmincon）","非光滑目标（fminsearch）","全局最优","trust-region 算法（需要用户提供 Hessian）"],
 "BFGS（Nocedal–Wright Alg. 6.1）：H₀ = I，第一步步长 min(1, 1/‖g₀‖∞)，第一次更新前 H 缩放为 (yᵀs/yᵀy)·I；yᵀs ≤ 0 时不更新；方向不下降时 H 重置为 I。线搜索满足强 Wolfe 条件（c1 = 1e-4，c2 = 0.9；Alg. 3.5 加倍扩展、Alg. 3.6 zoom，保护的三次插值）。停止：‖∇f‖∞ ≤ optimality_tolerance·max(1, ‖∇f(x0)‖∞)；f < objective_limit（缺省 −1e20，同 MATLAB）报 E.DOMAIN.UNBOUNDED；或 ‖Δx‖∞ ≤ step_tolerance·(1 + ‖x‖∞)（此时一阶条件可能不满足，后置条件如实报告）。Hessian：精确梯度的中心差分 h_j = u^(1/3)·max(1, |x_j|)，对称化；not_saddle：H + δI 可做 Cholesky，δ = 1e-8·max(1, max|H_ij|)",
 [{"type":"textbook","cite":"J. Nocedal, S. J. Wright, Numerical Optimization, 2nd ed., Springer 2006, §3.5（强 Wolfe 线搜索）、§6.1（BFGS）"}],
 "quasi::bfgs (inverse BFGS + strong-Wolfe line search; AD gradients)","T2",{"max_unknowns":200,"max_expression_length":4096},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.NON_FINITE","E.VALIDATION.EXPRESSION","E.DOMAIN.UNBOUNDED","E.NUMERICAL.NON_FINITE_EVALUATION","E.NUMERICAL.NO_CONVERGENCE","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.DOMAIN.SADDLE_POINT"],sparse={},ver=V450,backend=BACK_NUM("quasi::bfgs"))
fmu_in=ins("optim.local.fminunc",{"unknowns":{"type":"array","items":NAME,"minItems":1,"maxItems":200,"uniqueItems":True},"objective":EXPR,"params":PARAMS,"x0":VEC,
 "optimality_tolerance":{"type":"number","exclusiveMinimum":0,"default":1e-6,"x-aeoi-provenance":"convention"},
 "step_tolerance":{"type":"number","exclusiveMinimum":0,"default":1e-6,"x-aeoi-provenance":"convention"},
 "max_iterations":{"type":"integer","minimum":1,"default":400,"x-aeoi-provenance":"convention"},
 "max_function_evaluations":{"type":"integer","minimum":1,"x-aeoi-provenance":"convention"},
 "objective_limit":{"type":"number","default":-1e20,"x-aeoi-provenance":"convention"}},["unknowns","objective","x0"],ver=V450)
fmu_out=outs("optim.local.fminunc",{"x":{"type":"array"},"solution":{"type":"object"},"fval":{"type":["number","string"]},"gradient":{"type":"array","description":"x 处的梯度（自动微分）"},
 "first_order_optimality":{"type":["number","string"],"description":"‖∇f(x)‖∞"},"hessian":dict(M,description="x 处的 Hessian [n, n]：精确梯度的中心差分（MATLAB 返回的是 BFGS 近似）"),
 "iterations":{"type":"integer"},"evaluations":{"type":"integer","description":"目标与梯度的求值次数（不含构造 Hessian 的 2n 次）"},
 "exit_reason":{"enum":["first_order_optimality","step_tolerance"]},"tolerances":{"type":"object"}},
 ["x","solution","fval","gradient","first_order_optimality","hessian","iterations","evaluations","exit_reason","tolerances"],ver=V450)
B3.update({"stats.regression.regress":(rg,rg_in,rg_out),"optim.local.fminunc":(fmu,fmu_in,fmu_out)})
DESC.update({"stats.regression.regress":{"y":"响应 [n]；NaN 表示缺失，该行被跳过","X":"设计矩阵 [n, p]：每行一个观测，每列一个自变量。要截距就自己放一列全 1（同 MATLAB）","alpha":"置信区间的显著性水平，缺省 0.05（95% 区间）"},
 "optim.local.fminunc":{"unknowns":"未知量的名字","objective":"目标函数（3.15 表达式），对未知量光滑","params":"表达式里用到的具名常数","x0":"初值（与 unknowns 等长）","optimality_tolerance":"一阶最优性容差（相对 max(1, ‖∇f(x0)‖∞)），缺省 1e-6，同 MATLAB","step_tolerance":"步长容差（相对 1 + ‖x‖∞），缺省 1e-6，同 MATLAB","max_iterations":"最大迭代次数，缺省 400，同 MATLAB","max_function_evaluations":"最大求值次数（每次同时给出 f 与梯度），缺省 100·n，同 MATLAB","objective_limit":"目标值低于它时认为无下界并报 E.DOMAIN.UNBOUNDED，缺省 −1e20，同 MATLAB 的 ObjectiveLimit"}})

# ---- v0.4.51 (batch 18, added targets A): stats.distribution.eval, stats.test.ttest
V451="0.4.0"
DISTS=["normal","t","chi2","f","exponential","gamma","beta","binomial","poisson"]
de=man("stats.distribution.eval","Probability distribution functions","概率分布函数：密度（离散为概率质量）、累积分布与分位数（= MATLAB normpdf / normcdf / norminv、tpdf / tcdf / tinv、chi2pdf / chi2cdf / chi2inv、fpdf / fcdf / finv、exppdf / expcdf / expinv、gampdf / gamcdf / gaminv、betapdf / betacdf / betainv、binopdf / binocdf / binoinv、poisspdf / poisscdf / poissinv）。tail = upper 直接计算上尾 P(X > x)（= MATLAB 的 'upper'），小的尾概率保持相对精度，不要用 1 − cdf。分布 normal、t、chi2、f、exponential、gamma、beta、binomial、poisson，参数约定同 MATLAB（exponential 的 mu 是均值，gamma 的 b 是尺度）。","analysis",["statistics","distribution","pdf","cdf","quantile","p-value","normal","t","chi-square"],
 ["参数在各自的取值范围内","inv 的 p ∈ [0, 1]"],["参数为数组时的逐元素广播（本版本参数是标量）","多元分布","随机数生成","非中心分布"],
 "cdf 返回 (P(X ≤ x), P(X > x)) 中所要的一侧，两侧各自直接计算：normal 用 erfc；t、F、beta、binomial 用正则化不完全 Beta（连分式，ln B 对大参数用 Stirling 差分）；chi2、gamma、poisson 用正则化不完全 Gamma（级数 / 连分式），前因子 x^a e^{−x}/Γ(a+1) 与离散概率质量用 Loader 的 stirlerr、bd0（无 lgamma 相减的消去）；exponential 用 expm1 / exp。inv：连续分布在 ≤ 1/2 的那一侧的对数尾概率上用 zeroin（fzero 内核）求根，exponential 用闭式；离散分布取满足 P(X ≤ k) ≥ p 的最小整数 k（同 MATLAB），用倍增加二分",
 [{"type":"paper","cite":"C. Loader, Fast and accurate computation of binomial probabilities, 2000"},
  {"type":"textbook","cite":"W. H. Press et al., Numerical Recipes, 3rd ed., CUP 2007, §6.2、§6.4（不完全 Gamma、Beta 函数）"},
  {"type":"textbook","cite":"M. Abramowitz, I. A. Stegun, Handbook of Mathematical Functions, 1964, Ch. 26"}],
 "dist::eval (incomplete beta / gamma, erfc, Loader point masses; zeroin quantiles)","T1",{"max_values":10000000},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.RANGE","E.VALIDATION.OPTION_CONFLICT","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],[],sparse={},ver=V451,backend=BACK_NUM("dist::eval"))
NUMARR={"anyOf":[{"type":"number"},M]}
de_in=ins("stats.distribution.eval",{"distribution":{"enum":DISTS},
 "parameters":{"type":"object","additionalProperties":{"type":"number"}},
 "function":{"enum":["pdf","cdf","inv"]},
 "tail":{"enum":["lower","upper"],"default":"lower","x-aeoi-provenance":"convention"},
 "x":NUMARR,"p":NUMARR},["distribution","function"],{"x-aeoi-shape-constraints":["pdf / cdf 用 x，inv 用 p；标量或任意形状的数组，输出形状相同"]},ver=V451)
de_out=outs("stats.distribution.eval",{"values":{"anyOf":[{"type":["number","string"]},M],"description":"与输入同形状；inv 在 p = 0、1 处给支撑集端点（可为 ±Inf）；输入 NaN 给 NaN"},
 "distribution":{"enum":DISTS},"parameters":{"type":"object","description":"回显，含缺省值"},"function":{"enum":["pdf","pmf","cdf","inv"]},
 "tail":{"type":["string","null"]},"support":{"type":"array"},"discrete":{"type":"boolean"}},["values","distribution","parameters","function","tail","support","discrete"],ver=V451)
tt=man("stats.test.ttest","Student t tests","Student t 检验（= MATLAB ttest 与 ttest2）：单样本（x 的均值是否为 m）、成对（x − y 的均值是否为 m）、独立两样本（均值是否相等；缺省等方差，vartype = unequal 为 Welch 检验）。tail 为 both / right / left。输出同 MATLAB：h、p、ci（单样本为均值的区间，其余为均值差的区间）、tstat、df、sd，另给估计值与样本量。NaN 被忽略（成对时去掉整对）。h 只是 p ≤ alpha 的判断，报告时应同时给出 p 与区间。","analysis",["statistics","hypothesis-test","t-test","p-value","confidence-interval"],
 ["样本独立，来自正态总体","等方差检验另假设两总体方差相等"],["非参数检验（ranksum、signrank）","方差分析（anova1）","多重比较校正"],
 "均值与样本方差：kernels::stats（补偿均值、两遍补偿方差）。单样本 / 成对：t = (x̄ − m)/(s/√n)，ν = n − 1。两样本等方差：s_p² = ((n_x − 1)s_x² + (n_y − 1)s_y²)/(n_x + n_y − 2)，se = s_p·sqrt(1/n_x + 1/n_y)；Welch：se² = s_x²/n_x + s_y²/n_y，ν = se⁴/((s_x²/n_x)²/(n_x − 1) + (s_y²/n_y)²/(n_y − 1))。p：双侧 I_{ν/(ν+t²)}(ν/2, 1/2)，单侧取 t 分布对应一侧（各自直接计算）；区间端点 est ± t_q·se，t_q 由 zeroin 解出",
 [{"type":"textbook","cite":"B. L. Welch, The generalization of 'Student's' problem when several different population variances are involved, Biometrika 34, 1947"}],
 "ttest::eval (stats + dist kernels)","T1",{"max_values":10000000},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.NON_FINITE","E.VALIDATION.OPTION_CONFLICT","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.DOMAIN.ZERO_VARIANCE"],sparse={},ver=V451,backend=BACK_NUM("ttest::eval"))
tt_in=ins("stats.test.ttest",{"x":M,"y":M,"test":{"enum":["one_sample","paired","two_sample"],"x-aeoi-provenance":"convention"},
 "m":{"type":"number","default":0,"x-aeoi-provenance":"convention"},"alpha":{"type":"number","exclusiveMinimum":0,"exclusiveMaximum":1,"default":0.05,"x-aeoi-provenance":"convention"},
 "tail":{"enum":["both","right","left"],"default":"both","x-aeoi-provenance":"convention"},
 "vartype":{"enum":["equal","unequal"],"default":"equal","x-aeoi-provenance":"convention"}},["x"],
 {"x-aeoi-shape-constraints":["x、y 为一维样本","paired：x、y 等长"]},ver=V451)
tt_out=outs("stats.test.ttest",{"h":{"type":["boolean","null"],"description":"p ≤ alpha（p 为 NaN 时 null）"},"p":{"type":["number","string"]},"ci":{"type":"array","description":"100(1 − α)% 区间；单侧检验一端为 ±Inf"},
 "tstat":{"type":["number","string"]},"df":{"type":["number","string"],"description":"Welch 时为非整数"},"sd":{"description":"单样本 / 成对：样本标准差；等方差两样本：合并标准差；Welch：[s_x, s_y]"},
 "estimate":{"type":["number","string"],"description":"均值（单样本）或均值差"},"null_value":{"type":["number","string"]},"n":{"type":"array"},"test":{"enum":["one_sample","paired","two_sample"]},
 "tail":{"enum":["both","right","left"]},"alpha":{"type":"number"},"vartype":{"type":["string","null"]}},
 ["h","p","ci","tstat","df","sd","estimate","null_value","n","test","tail","alpha","vartype"],ver=V451)
B3.update({"stats.distribution.eval":(de,de_in,de_out),"stats.test.ttest":(tt,tt_in,tt_out)})
DESC.update({"stats.distribution.eval":{"distribution":"分布：normal、t、chi2、f、exponential、gamma、beta、binomial、poisson","parameters":"分布参数（MATLAB 约定）。normal: mu（0）、sigma（1）；t、chi2: nu；f: nu1、nu2；exponential: mu（均值，1）；gamma: a（形状）、b（尺度，1）；beta: a、b；binomial: n、p；poisson: lambda。括号内为缺省值","function":"pdf（离散为概率质量）、cdf 或 inv（分位数）","tail":"lower（缺省）或 upper：upper 直接计算 P(X > x)，用于小的上尾概率与 p 值，不要用 1 − cdf","x":"pdf / cdf 的自变量：数或数组","p":"inv 的概率：数或数组，在 [0, 1] 内"},
 "stats.test.ttest":{"x":"样本 [n]；NaN 视为缺失","y":"第二个样本（成对或两样本）","test":"one_sample、paired 或 two_sample（= ttest2）；缺省：没有 y 时 one_sample，有 y 时 paired（同 MATLAB ttest(x, y)）","m":"单样本 / 成对检验的原假设均值，缺省 0","alpha":"显著性水平，缺省 0.05","tail":"备择假设：both（≠）、right（>）、left（<）","vartype":"两样本：equal（缺省，合并方差）或 unequal（Welch）"}})

# ---- v0.4.52 (batch 19, added targets B / TG-1): skewness / kurtosis / mode in stats.describe.moments,
# periodogram in signal.spectral.pwelch. New optional inputs and new outputs — MINOR (G-2), see EXTRA_BUMP_52.
mom["description"]="均值、标准差、方差、偏度、峰度与众数（= MATLAB mean / std / var / skewness / kurtosis / mode）。一次调用同时给出全部量，同一份补偿求和与两遍中心矩。nanflag 缺省 includenan：切片里有 NaN 则矩都是 NaN（众数同 MATLAB 总是忽略 NaN）；可选 omitnan。normalization 缺省 sample（除以 n−1，= MATLAB std(x)），只作用于 std / var。偏度、峰度同 MATLAB：缺省有偏（flag = 1），bias_correction = true 为无偏修正（flag = 0）；峰度不减 3（正态为 3）。x 接受 NaN/Inf（3.3 R-2 的有意例外，见 10.59 SM-2）。"
mom["tags"]=mom["tags"]+["skewness","kurtosis","mode"]
mom_in["properties"]["bias_correction"]={"type":"boolean","default":False,"x-aeoi-provenance":"convention"}
mom_out["properties"].update({"skewness":dict(NFV),"kurtosis":dict(NFV),"mode":dict(NFV),"mode_count":dict(NUSED),"bias_correction":{"type":"boolean"}})
mom_out["required"]=mom_out["required"]+["skewness","kurtosis","mode","mode_count","bias_correction"]
DESC["stats.describe.moments"].update({"bias_correction":"偏度、峰度的偏差修正：false（缺省，= MATLAB skewness(x) / kurtosis(x)，flag = 1）或 true（flag = 0；偏度需 n ≥ 3、峰度需 n ≥ 4，否则 NaN）。不影响 std / var（它们由 normalization 决定）"})
pw["description"]=pw["description"]+" method = periodogram 对应 MATLAB periodogram：整段记录一次、不重叠，缺省矩形窗，nfft 缺省 max(256, 2^⌈log₂ n⌉)。"
pw["tags"]=pw["tags"]+["periodogram"]
pw_in["properties"]["method"]={"enum":["welch","periodogram"],"default":"welch","x-aeoi-provenance":"convention"}
pw_out["properties"]["method"]={"enum":["welch","periodogram"]}
pw_out["required"]=pw_out["required"]+["method"]
DESC["signal.spectral.pwelch"]["method"]="welch（缺省，分段平均）或 periodogram（= MATLAB periodogram：整段一次，不得给 noverlap 或整数段长，缺省矩形窗，窗向量长度须等于 n）"

# ---- v0.4.53 (batch 20, added targets B / TG-1): fft2 / ifft2 in signal.spectral.fft,
# makima in interp.grid.interp1 and interp.grid.spline. MINOR (G-2), see EXTRA_BUMP_53.
fft["description"]="计算一维或二维离散傅里叶变换（= MATLAB fft / ifft / fft2 / ifft2），并给出每个频点对应的频率。约定全部显式：符号 e^{−2πi·jk/n}、归一化（backward 缺省，与 MATLAB、numpy.fft 相同）、双边或单边、频率轴顺序（numpy fftfreq）。dimension = 1（缺省）沿最后一维变换；dimension = 2 对二维矩阵 [m, n] 先沿行后沿列做二维变换（可选 n2 = [m_fft, n_fft] 截断或补零）。"
fft["tags"]=fft["tags"]+["ifft","fft2","ifft2"]
fft_in["properties"]["dimension"]={"enum":[1,2],"default":1,"x-aeoi-provenance":"convention"}
fft_in["properties"]["n2"]={"type":"array","items":{"type":"integer","minimum":1},"minItems":2,"maxItems":2}
fft_in["x-aeoi-shape-constraints"]=["dimension = 1：x 为 [n] 或 [m, n]，沿最后一维变换","dimension = 2：x 为 [m, n]，沿两维变换（n2 = [m_fft, n_fft]）"]
fft_out["properties"].update({
 "dimension":{"enum":[1,2],"description":"1（沿最后一维）或 2（二维 fft2/ifft2）"},
 "n2":{"type":"array","items":{"type":"integer","minimum":1},"minItems":2,"maxItems":2,"description":"二维变换实际尺寸 [m_fft, n_fft]（dimension = 2）"},
 "input_shape":{"type":"array","items":{"type":"integer","minimum":1},"minItems":2,"maxItems":2,"description":"二维输入原尺寸 [m, n]（dimension = 2）"},
 "frequency_row":dict(Q,description="行向（第 0 轴，长 m_fft）每个频点的频率（dimension = 2）"),
 "frequency_row_resolution":dict(Q,description="行向相邻频点间隔 fs/m_fft（dimension = 2）")})
fft_out["required"]=fft_out["required"]+["dimension"]
DESC["signal.spectral.fft"].update({
 "x":"要变换的序列或矩阵：f64 或 c128，dimension = 1 时 [n] 或 [m, n]（m 个通道，沿最后一维变换）；dimension = 2 时二维矩阵 [m, n]。长数据可用 b64 或 ref 编码",
 "n":"一维变换长度（只用于 dimension = 1）。缺省为 x 最后一维的长度；更短则截断，更长则在末尾补零（= MATLAB fft(x, n)）",
 "dimension":"1（缺省，= MATLAB fft / ifft，沿最后一维）或 2（= MATLAB fft2 / ifft2，二维变换，要求 x 为 [m, n]，双边谱）",
 "n2":"二维变换尺寸 [m_fft, n_fft]（只用于 dimension = 2，= MATLAB fft2(X, m, n)）；缺省为 x 的 [m, n]，更短截断、更长在末尾补零"})

MAKIMA_REF={"type":"paper","cite":"H. Akima, A new method of interpolation and smooth curve fitting based on local procedures, J. ACM 17(4), 1970; C. Moler, C. Ionita, Makima piecewise cubic interpolation, MathWorks Cleve's Corner, 2019","doi":"10.1145/321607.321609"}
itp["description"]="一维插值：给定严格递增的采样点 x 与数据 y，求查询点 xq 上的值。方法 linear（缺省）、nearest、previous、next、pchip（保形三次）、makima（修正 Akima 三次）、spline（not-a-knot 三次样条），与 MATLAB interp1 的同名方法相同。查询点超出数据范围时缺省报错，由调用方显式选择 nan、clamp 或 extrapolate。"
itp["tags"]=itp["tags"]+["makima"]
itp["provenance"]["references"]=itp["provenance"]["references"]+[MAKIMA_REF]
itp_in["properties"]["method"]["enum"]=["linear","nearest","previous","next","pchip","makima","spline"]
itp_out["properties"]["method"]["enum"]=["linear","nearest","previous","next","pchip","makima","spline"]
DESC["interp.grid.interp1"]["method"]="linear（缺省）、nearest（中点归右）、previous、next、pchip（保形三次，不过冲）、makima（修正 Akima 三次，平坦段不过冲、比 pchip 平滑）、spline（not-a-knot 三次样条，C²，可能过冲）"

spl["description"]="分段三次插值多项式（= MATLAB spline、pchip 与 makima）：给定严格递增的 x 与数据 y，返回 pp 形式（breaks 与每段系数，MATLAB mkpp 的次序）和节点斜率。method = spline（缺省，not-a-knot；给 end_slopes 则为固定端点斜率的样条，= MATLAB spline(x, [s0 y sn])）、pchip（保形）或 makima（修正 Akima）。可选在 xq 上求值及 1、2 阶导数；范围外规则同 interp1（缺省报错）。"
spl["tags"]=spl["tags"]+["makima"]
spl["applicability"]["not_for"]=["平滑样条与拟合（csaps、有噪声数据）","周期样条与二阶导端点条件","B 样条形式（spapi）","pp 的积分（ppint）"]
spl["provenance"]["references"]=spl["provenance"]["references"]+[MAKIMA_REF]
spl_in["properties"]["method"]["enum"]=["spline","pchip","makima"]
spl_out["properties"]["method"]["enum"]=["spline","pchip","makima"]
spl_out["properties"]["end_conditions"]["enum"]=["not-a-knot","clamped","pchip","makima"]
DESC["interp.grid.spline"]["method"]="spline（缺省，not-a-knot 三次样条，= MATLAB spline）、pchip（保形，不过冲，= MATLAB pchip）或 makima（修正 Akima，平坦段不过冲，= MATLAB makima）"

# ---- v0.4.54 (batch 21): signal.rate.resample (10.81), stats.multivariate.pca (10.82, added target A)
V454="0.4.0"
rs=man("signal.rate.resample","Rational-factor resampling","有理倍数重采样（= MATLAB resample(x, p, q, n, beta)）：输出采样率 = 输入 × p / q，输出长度 ⌈n_x·p/q⌉。抗混叠滤波器同 MATLAB：firls(2·n·max(p, q), [0 2fc 2fc 1], [1 1 0 0]) 乘 kaiser(L, β)，fc = 1/(2·max(p, q))，缩放到 Σh = p（缺省 n = 10、β = 5）；upfirdn 后去掉线性相位延迟，输入与输出在时间上对齐。p/q 先约分。x 为 [n] 或 [k, n]（每行一个通道；MATLAB 按列）。假定记录两端之外的采样为 0，所以两端约 n 个输入采样宽的范围内有边缘效应。","analysis",["signal","resample","sample-rate","upsample","downsample","polyphase","anti-aliasing"],
 ["p、q 为正整数","x 为有限数值"],["非均匀采样的重采样（MATLAB resample(x, tx)）","自定义滤波器（MATLAB resample(x, p, q, b)）","n = 0 的零阶保持"],
 "滤波器：h_k = (1/max(p, q))·sinc(k/max(p, q))·w_k，k = −n·max(p, q) … n·max(p, q)（firls 在这组频带与等权重下的闭式解），w 为对称 Kaiser 窗（I0 级数），h ← p·h/Σh（补偿求和）。对齐：前补 nz = q − (L_half mod q) 个零（L_half = n·max(p, q)，余数为 0 时补 q 个，同 MATLAB），丢掉前 delay = (L_half + nz)/q 个输出。多相直接求和：y[m] = Σ_i x[i]·h_pad[(m + delay)·q − i·p]，i 递增，Dot2 补偿点积",
 [{"type":"textbook","cite":"P. P. Vaidyanathan, Multirate Systems and Filter Banks, Prentice Hall 1993, Ch. 4"},
  {"type":"paper","cite":"J. F. Kaiser, Nonrecursive digital filter design using the I0-sinh window function, Proc. IEEE ISCAS 1974"}],
 "resample::upfirdn (kernels::filter + kernels::window)","T1",{"max_work":200000000},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.RANGE","E.VALIDATION.NON_FINITE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],[],sparse={},ver=V454,backend=BACK_NUM("resample::upfirdn"))
INT_POS={"type":"integer","minimum":1}
rs_in=ins("signal.rate.resample",{"x":M,"p":INT_POS,"q":INT_POS,
 "n":{"type":"integer","minimum":1,"maximum":1000,"default":10,"x-aeoi-provenance":"convention"},
 "beta":{"type":"number","minimum":0,"maximum":100,"default":5,"x-aeoi-provenance":"convention"},
 "sample_rate_hz":{"type":"number","exclusiveMinimum":0,"x-aeoi-provenance":"user"}},["x","p","q"],
 {"x-aeoi-shape-constraints":["x：[n] 或 [k, n]（每行一个通道），f64 / c128","y 的最后一维长度为 ⌈n·p/q⌉"]},ver=V454)
rs_out=outs("signal.rate.resample",{"y":M,"p":{"type":"integer"},"q":{"type":"integer"},"p_given":{"type":"integer"},"q_given":{"type":"integer"},
 "n":{"type":"integer"},"beta":{"type":"number"},"filter":M,"filter_length":{"type":"integer"},"delay":{"type":"integer"},"leading_zeros":{"type":"integer"},
 "input_length":{"type":"integer"},"output_length":{"type":"integer"},"channels":{"type":"integer"},
 "sample_rate_hz":{"type":["number","null"]},"input_sample_rate_hz":{"type":["number","null"]}},
 ["y","p","q","p_given","q_given","n","beta","filter","filter_length","delay","leading_zeros","input_length","output_length","channels","sample_rate_hz","input_sample_rate_hz"],ver=V454)
pc=man("stats.multivariate.pca","Principal component analysis","主成分分析（= MATLAB [coeff, score, latent, tsquared, explained, mu] = pca(X)）：X 每行一个观测、每列一个变量；缺省先减去列均值（centered = false 则不减，此时自由度为 n）。coeff 的列是主成分方向（每列绝对值最大的分量为正，同 MATLAB），score = 中心化数据在主成分上的坐标，latent 为主成分方差（降序），explained 为各主成分解释的方差百分比，tsquared 为 Hotelling T²。含 NaN 的行被剔除（MATLAB 'Rows','complete'），在 score 与 tsquared 中以 NaN 行占位。num_components 只截取 coeff 与 score 的列。","analysis",["statistics","pca","principal-component","dimensionality-reduction","svd","multivariate"],
 ["X 为 [n, p] 实数矩阵，n 为观测数","去掉含 NaN 的行后至少两个观测（中心化时）"],["变量加权（MATLAB 'VariableWeights'）与观测加权（'Weights'）","特征分解或 ALS 算法（'Algorithm'）","非经济尺寸（'Economy', false）"],
 "列均值：kernels::stats::mean（补偿）；中心化后做单边 Jacobi SVD（kernels::svd，linalg.decomp.svd 的内核），X_c = U·S·Vᵀ；coeff = V 的前 d = min(自由度, p) 列（每列绝对值最大的分量为正，首个优先），score = U·S，latent = s²/自由度，explained = 100·latent/Σlatent；T²：q = #{latent > max(自由度, p)·eps(latent₁)}，T² = Σ_{c ≤ q} score_c²/latent_c",
 [{"type":"textbook","cite":"I. T. Jolliffe, Principal Component Analysis, 2nd ed., Springer 2002"}],
 "pca::svd (kernels::svd + kernels::stats)","T1",{"max_elements":4000000},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.RANGE","E.VALIDATION.NON_FINITE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.NUMERICAL.NO_CONVERGENCE","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.NUMERICAL.RANK_DEFICIENT_DATA"],sparse={},ver=V454,backend=BACK_NUM("pca::svd"))
pc_in=ins("stats.multivariate.pca",{"X":M,"centered":{"type":"boolean","default":True,"x-aeoi-provenance":"convention"},
 "num_components":{"type":"integer","minimum":1},"rows":{"enum":["complete","all"],"default":"complete","x-aeoi-provenance":"convention"}},["X"],
 {"x-aeoi-shape-constraints":["X：[n, p]，行是观测、列是变量"]},ver=V454)
pc_out=outs("stats.multivariate.pca",{"coeff":M,"score":M,"latent":M,"tsquared":M,"explained":M,"mu":M,"num_components":{"type":"integer"},"components_total":{"type":"integer"},
 "rank":{"type":"integer"},"dof":{"type":"integer"},"centered":{"type":"boolean"},"n_used":{"type":"integer"},"rows_removed":{"type":"array"}},
 ["coeff","score","latent","tsquared","explained","mu","num_components","components_total","rank","dof","centered","n_used","rows_removed"],ver=V454)
B3.update({"signal.rate.resample":(rs,rs_in,rs_out),"stats.multivariate.pca":(pc,pc_in,pc_out)})
DESC.update({"signal.rate.resample":{"x":"输入信号 [n]，或 [k, n]（每行一个通道）；f64 或 c128","p":"上采样因子（正整数）","q":"下采样因子（正整数）；输出采样率 = 输入 × p/q，p/q 先约分","n":"滤波器每侧覆盖的输入采样数，缺省 10（滤波器长度 2·n·max(p, q) + 1）","beta":"Kaiser 窗参数 β，缺省 5","sample_rate_hz":"输入采样率（Hz，可选）；给出时回显输出采样率"},
 "stats.multivariate.pca":{"X":"数据矩阵 [n, p]：每行一个观测、每列一个变量；NaN 表示缺失","centered":"是否先减去列均值，缺省 true（= MATLAB 'Centered'）","num_components":"只返回前 k 个主成分的 coeff 与 score（= MATLAB 'NumComponents'）；latent、explained、tsquared 仍是全部","rows":"complete（缺省，剔除含 NaN 的行）或 all（要求没有 NaN）"}})

# ---- v0.4.55 (batch 22): linalg.func.sqrtm (10.83), linalg.func.logm (10.84, added target A)
V455="0.4.0"
R_HIGHAM_BOOK={"type":"textbook","cite":"N. J. Higham, Functions of Matrices: Theory and Computation, SIAM 2008","doi":"10.1137/1.9780898717778"}
R_BH={"type":"paper","cite":"Å. Björck, S. Hammarling, A Schur method for the square root of a matrix, Linear Algebra Appl. 52/53 (1983) 127–140"}
R_LOGM=[R_HIGHAM_BOOK,{"type":"paper","cite":"A. H. Al-Mohy, N. J. Higham, Improved inverse scaling and squaring algorithms for the matrix logarithm, SIAM J. Sci. Comput. 34(4), 2012, C153–C169"}]
sq_=man("linalg.func.sqrtm","Matrix square root","矩阵平方根（= MATLAB X = sqrtm(A)、[X, residual] = sqrtm(A)）：主平方根 X 满足 X² = A，其特征值在闭右半平面（负实轴上的特征值取上侧 +i√|λ|）。对实矩阵用复 Schur 分解（与 linalg.decomp.eig / linalg.decomp.schur 同一内核）和 Björck–Hammarling 三角递推；A 有负实轴特征值时返回 c128，否则 f64。奇异 A（零特征值按 n·eps·max|λ| 判定）发 W.DOMAIN.MATRIX_SINGULAR；主平方根不存在（零特征值的 Schur 块不是半单）报 E.DOMAIN.NO_SQUARE_ROOT。返回残差 ‖A − X²‖₁/‖A‖₁（同 MATLAB 的 residual）。","analysis",["linalg","sqrtm","matrix-square-root","schur"],
 ["A 为非空实方阵 [n, n]","A 的主平方根存在（零特征值的 Schur 块须半单）"],["复数矩阵","非主平方根（−X 及其他分支）","MATLAB 的 alpha / condx 条件数输出"],
 "复 Schur（kernels::schur::complex_schur：实 Schur + rsf2csf）得 A = U·T·Uᴴ，T 上三角；对角元按主分支开方（负实轴 λ < 0 取 +i√|λ|），按列 j 递增、行 i 递减做 Björck–Hammarling 递推 r_ij = (t_ij − Σ_{i<k<j} r_ik·r_kj)/(r_ii + r_jj)；|t_ii| ≤ n·eps·max|t_kk| 的对角元视为 0，零分母且分子超过 32·n·eps·‖T‖₁ 时判为无主平方根；X = U·R·Uᴴ；残差为 ‖A − X²‖₁/‖A‖₁（A = 0 时为 0）。残差 > 1e-6 报 E.NUMERICAL.NO_CONVERGENCE，> 1e-8 时后置条件 residual_small 为 false。‖Im X‖₁ ≤ 10·n·u·‖X‖₁ 时返回 f64（虚部作舍入噪声丢弃），否则 c128",
 [R_HIGHAM_BOOK,R_BH],"sqrtm::sqrtm (kernels::logm + kernels::schur)","T2",{"max_dimension":200},
 MAT_ERR[:4]+["E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.DOMAIN.NO_SQUARE_ROOT","E.NUMERICAL.OVERFLOW","E.NUMERICAL.NO_CONVERGENCE"]+TAIL_ERR,
 ["W.DOMAIN.MATRIX_SINGULAR","W.PERFORMANCE.SPARSE_DENSIFIED"],sparse={"/A":{"policy":"densify","max_dense_elements":40000}},ver=V455,det="bitwise",backend=BACK_NUM("matfun::sqrtm (kernels::logm + kernels::schur)"))
sq_in=ins("linalg.func.sqrtm",{"A":M},["A"],{"x-aeoi-shape-constraints":["A: [n, n]"]},ver=V455)
sq_out=outs("linalg.func.sqrtm",{"X":dict(M,description="主平方根 X，[n, n]；A 有负实轴特征值时是 c128，否则 f64"),
 "residual":{"type":"number","description":"‖A − X²‖₁/‖A‖₁（A = 0 时为 0）"},
 "method":{"const":"schur_bjorck_hammarling"},
 "singular":{"type":"boolean","description":"A 有零特征值（按 n·eps·max|λ| 判定）"}},
 ["X","residual","method","singular"],ver=V455)
lg_=man("linalg.func.logm","Matrix logarithm","矩阵对数（= MATLAB L = logm(A)、[L, exitflag] = logm(A)）：主对数 L 满足 expm(L) = A，特征值的虚部在 (−π, π) 内。对实矩阵用复 Schur 与 Higham 的逆缩放平方（Alg. 11.9）：反复取主平方根直到 ‖T − I‖₁ ≤ θ₇，用 [m/m] Padé 的 Gauss–Legendre 部分分式求 log(I + (T_s − I))，再乘 2^s。A 有负实轴上的特征值：按上侧分支 ln|λ| + iπ 返回非主对数并发 W.DOMAIN.NON_PRINCIPAL_BRANCH；奇异（零特征值按 n·eps·max|λ| 判定）报 E.DOMAIN.NO_LOGARITHM（不存在有限对数，与 MATLAB 的不可靠非主值不同）。平方根超过 100 次时 exitflag = 1 并发 W.NUMERICAL.MAX_SQUARE_ROOTS；返回逆残差 ‖expm(L) − A‖₁/‖A‖₁（用共享的 expm 内核，经 2n 实块）。","analysis",["linalg","logm","matrix-logarithm","schur","inverse-scaling-squaring"],
 ["A 为非空实方阵 [n, n]","A 非奇异（负实轴特征值只发警告，仍按非主值计算）"],["复数矩阵","奇异矩阵（不存在有限对数，报 E.DOMAIN.NO_LOGARITHM）","MATLAB 的 Frechet 导数与条件数"],
 "复 Schur（kernels::schur::complex_schur）得 T 上三角；|t_ii| ≤ n·eps·max|t_kk| 的对角元 → E.DOMAIN.NO_LOGARITHM。逆缩放平方：tau = ‖T − I‖₁，若 tau ≤ θ₇ 则取 j₁ = 最小 m 使 tau ≤ θ_m、j₂ = 最小 m 使 tau/2 ≤ θ_m，当 j₁ − j₂ ≤ 1 或已检验 2 次时取 m = j₁ 并停，否则再取一次主平方根（最多 100 次；达到上限 exitflag = 1）；平方根用与 sqrtm 相同的主分支三角递推。T_s − I 记为 A_s；m > 1 时用 [0, 1] 上 m 点 Gauss–Legendre 节点 ν_j / 权 w_j（硬编码的 f64 常数）计算 Σ w_j·(I + ν_j·A_s)⁻¹·A_s（每项用复数 LU 内核），m = 1 时取 0；F = 2^s·结果，L = U·F·Uᴴ。逆残差经 2n 实块 [[Re L, −Im L],[Im L, Re L]] 的 expm 计算（共享 linalg::expm_checked）；逆残差 > 1e-6 报 E.NUMERICAL.NO_CONVERGENCE，> 1e-8 时后置条件 inverse_consistent 为 false。负实轴特征值或 ‖Im L‖₁ > 10·n·u·‖L‖₁ 时返回 c128，否则 f64",
 R_LOGM,"logm::logm (kernels::logm + kernels::schur + expm via 2n real block)","T2",{"max_dimension":200,"max_square_roots":100},
 MAT_ERR[:4]+["E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.DOMAIN.NO_LOGARITHM","E.NUMERICAL.OVERFLOW","E.NUMERICAL.NO_CONVERGENCE"]+TAIL_ERR,
 ["W.DOMAIN.NON_PRINCIPAL_BRANCH","W.NUMERICAL.MAX_SQUARE_ROOTS","W.PERFORMANCE.SPARSE_DENSIFIED"],sparse={"/A":{"policy":"densify","max_dense_elements":40000}},ver=V455,det="bitwise",backend=BACK_NUM("matfun::logm (kernels::logm + kernels::schur + shared expm)"))
lg_in=ins("linalg.func.logm",{"A":M},["A"],{"x-aeoi-shape-constraints":["A: [n, n]"]},ver=V455)
lg_out=outs("linalg.func.logm",{"L":dict(M,description="矩阵对数 L，[n, n]；有负实轴特征值时是 c128，否则 f64"),
 "exitflag":{"type":"integer","minimum":0,"maximum":1,"description":"0 = 完成；1 = 超过 100 次平方根仍未满足缩放判据（同 MATLAB）"},
 "iterations":{"type":"integer","minimum":0,"description":"逆缩放平方实际取的平方根次数"},
 "principal":{"type":"boolean","description":"true = 主对数；false = A 有负实轴特征值，返回上侧分支的非主对数"},
 "residual":{"type":"number","description":"逆残差 ‖expm(L) − A‖₁/‖A‖₁"},
 "method":{"const":"schur_inverse_scaling_squaring"}},
 ["L","exitflag","iterations","principal","residual","method"],ver=V455)
B3.update({"linalg.func.sqrtm":(sq_,sq_in,sq_out),"linalg.func.logm":(lg_,lg_in,lg_out)})
DESC.update({"linalg.func.sqrtm":{"A":"实方阵 [n, n]，row-major（MATLAB 是 column-major，先转置再展平）"},
 "linalg.func.logm":{"A":"实方阵 [n, n]，row-major（MATLAB 是 column-major，先转置再展平）"}})

# ---- v0.4.57 (batch 23): linalg.decomp.geig (10.85) and stats.regression.fitlm (10.86)
V457="0.4.0"
R_QZ={"type":"paper","cite":"C. B. Moler, G. W. Stewart, An algorithm for generalized matrix eigenvalue problems, SIAM J. Numer. Anal. 10 (1973) 241–256","doi":"10.1137/0710031"}
R_EISPACK={"type":"textbook","cite":"B. T. Smith et al., Matrix Eigensystem Routines — EISPACK Guide, Lecture Notes in Computer Science 6, Springer 1976"}
# A c128 vector whose two components may individually be "NaN"/"Inf"/"-Inf" (values of a singular pencil).
MAT_NF_C={"type":"object","additionalProperties":False,"required":["dtype","shape","data"],
 "properties":{"dtype":{"const":"c128"},
  "shape":{"type":"array","minItems":1,"maxItems":8,"items":{"type":"integer","minimum":0}},
  "data":{"type":"array","items":{"type":"array","minItems":2,"maxItems":2,
   "prefixItems":[{"anyOf":[{"type":"number"},{"$ref":C+"NonFinite"}]},{"anyOf":[{"type":"number"},{"$ref":C+"NonFinite"}]}]}}}}
geig=man("linalg.decomp.geig","Generalized eigenvalues and eigenvectors","广义特征值问题 A·v = λ·B·v（= MATLAB 的 eig(A,B) 与 [V,D] = eig(A,B)）。A、B 为同阶实方阵；用 EISPACK 的 QZ 算法（Moler–Stewart 1973）：把 B 化为上三角、A 化为 Hessenberg，再用单/双位移 QZ 迭代把 A 化为拟上三角，qzval 给出 (α,β) 对角对，qzvec 求右特征向量。支持奇异 B：β = 0 且 α ≠ 0 对应无穷特征值，α = β = 0 对应不定特征值；values 中分别以 Inf / NaN 表示，同时回显有限的 alpha、beta（均为 f64 复数/实数）以便区分。values 是 c128 且可含非有限分量；vectors 为 [n,n]（第 k 列对应 values[k]），可用 vectors = false 关闭。排序同 eig：有限值按实部升序、共轭对相邻且虚部为正的在前，然后 Inf，最后 NaN。可对 A、B 的极端整体量级按 2 的偶数次幂缩放（不改变特征值与特征向量）；不估计广义特征值的条件数，也不返回 QZ 因子 Q、S、T、Z。","analysis",["linalg","eigenvalues","generalized","qz","matrix-pencil"],
 ["A、B 为同阶非空实方阵 [n, n]","A、B 的所有元素有限","vectors 缺省 true（返回向量）"],
 ["复数矩阵对","左特征向量","QZ 因子 Q、S、T、Z 的直接输出","广义特征值条件数、向后误差界或 MATLAB 的 balance / ordqz 选项"],
 "EISPACK QZ（public domain，netlib）：qzhes 用 Householder 把 B 化为上三角、A 化为 Hessenberg；qzit 用单/双位移（Wilkinson 位移，30n 次预算）把 A 化为拟上三角并保持 B 上三角；qzval 对 2×2 块做复特征值标准化，输出 α = alfr + i·alfi 与 β ≥ 0；qzvec 在拟上三角对上回代右特征向量并用 Z 变换回原坐标。内部数组 1-based，逐行对照 Fortran。整体缩放：当 max(|A|,|B|) 不在 [2^−450, 2^450] 时按 2 的偶数次幂整体缩放，算完把 alpha、beta 还原；特征值和特征向量不变。β 不超过 n·epsb（epsb 为 qzit 的 B 缩减尺度）时按 0 处理，以复现 LAPACK/MATLAB 对奇异 B 的无穷/不定判定。vectors 的每列 2-范数为 1，最大模分量为正实数；复共轭对的两列互为共轭。若 qzit 超过 30n 次迭代则报 E.NUMERICAL.NO_CONVERGENCE；若 alpha/beta 出现非有限值则报 E.NUMERICAL.OVERFLOW。后置条件 residual_small：有限 λ 用 ‖β·A·v − α·B·v‖₂/(‖A‖_F·|β| + ‖B‖_F·|α|)，无穷 λ 用 ‖B·v‖₂/‖B‖_F；不定特征值（α=β=0）没有确定的特征向量，故该情形 residual_small 为 false。",
 [R_QZ,R_EISPACK,{"type":"textbook","cite":"G. H. Golub, C. F. Van Loan, Matrix Computations, 4th ed., 2013（§7.7 广义 Schur 分解）"}],
 "geig::qz (kernels::qz: EISPACK qzhes/qzit/qzval/qzvec)","T2",{"max_dimension":200},
 MAT_ERR[:4]+["E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.NUMERICAL.OVERFLOW","E.NUMERICAL.NO_CONVERGENCE"]+TAIL_ERR,
 ["W.PERFORMANCE.SPARSE_DENSIFIED"],sparse={"/A":{"policy":"densify","max_dense_elements":40000},"/B":{"policy":"densify","max_dense_elements":40000}},ver=V457,det="bitwise",backend=BACK_NUM("geig::qz (kernels::qz: EISPACK qzhes/qzit/qzval/qzvec)"))
geig_in=ins("linalg.decomp.geig",{"A":M,"B":M,"vectors":{"type":"boolean","default":True,"x-aeoi-provenance":"convention","description":"是否返回右特征向量（缺省 true）"}},["A","B"],{"x-aeoi-shape-constraints":["A: [n, n]","B: [n, n]，与 A 同阶"]},ver=V457)
geig_out=outs("linalg.decomp.geig",{
 "values":dict(MAT_NF_C,description="广义特征值 [n]，c128；λ = α/β。β=0 且 α≠0 为 \"Inf\"，α=β=0 为 \"NaN\"（不定）；components 可为 number 或 NonFinite 字符串"),
 "vectors":{"anyOf":[dict(M,description="右特征向量 [n, n]，第 k 列对应 values[k]；c128，每列 2-范数为 1，最大模分量为正实数；vectors=false 时为 null"),{"type":"null"}],"description":"右特征向量 [n, n] 或 null"},
 "alpha":dict(M,description="QZ 对角对的 α = alfr + i·alfi，[n]，c128，有限"),
 "beta":dict(M,description="QZ 对角对的 β ≥ 0，[n]，f64，有限；β=0 表示无穷或不定特征值"),
 "structure":{"const":"qz","description":"所用算法（广义 Schur / QZ）"},
 "ordering":{"type":"string","description":"排序规则（回显）"}},["values","vectors","alpha","beta","structure","ordering"],ver=V457)
B3.update({"linalg.decomp.geig":(geig,geig_in,geig_out)})

R_FIT=[{"type":"textbook","cite":"N. R. Draper, H. Smith, Applied Regression Analysis, 3rd ed., Wiley 1998, Ch. 2–5"},
 {"type":"textbook","cite":"Å. Björck, Numerical Methods for Least Squares Problems, SIAM 1996, §2.4（校正的半正规方程）"},
 {"type":"textbook","cite":"W. H. Press et al., Numerical Recipes, 3rd ed., CUP 2007, §6.4（不完全 Beta 函数）"}]
fitlm=man("stats.regression.fitlm","Linear regression model summary","线性回归模型（= MATLAB mdl = fitlm(X, y) 与 fitlm(X, y, 'Intercept', false)）：缺省自动加截距（设计矩阵 [1, X]），intercept = false 时用 X；给出系数估计、标准误、t 值、双侧 p 值、R²、调整 R²、RMSE、SSE、SST、SSR、残差自由度、F 统计量与 p 值。含 NaN 的观测行被跳过（同 MATLAB）；±Inf 报错。最小二乘与 regress / polyfit 同一内核（列缩放 QR、秩检验、迭代精化），t、F 尾概率用正则化不完全 Beta 函数。R² = 1 − SSE/SST；有截距时 SST = Σ(y − ȳ)²，intercept = false 时用 MATLAB 的无截距约定 SST = Σy²；调整 R² = 1 − ((n − 1)/(n − p_est))·SSE/SST（p_est 含截距）。F 检验在两种情形下都以自变量个数 p 为分子自由度：有截距时检验所有斜率 = 0（对比常数模型），无截距时检验所有系数 = 0（对比零模型）。精确拟合时推断统计量只是舍入噪声，后置条件 statistics_resolved 会如实失败。系数名从 (Intercept)、x1 … 排列。","analysis",["regression","least-squares","statistics","fitlm","model","r-squared","f-test"],
 ["y 为 [n]；X 为 [n, p]（p = 1 时也可写 [n]），p ≥ 1","y、X 的所有元素有限或为 NaN（NaN 行跳过）","有效行数 > p + (intercept ? 1 : 0)","误差独立、同方差、正态（标准误、t、p 与 F 的前提）"],
 ["预测区间与置信区间（predict）","稳健回归（RobustOpts）","权重、偏移量、类别变量编码与公式接口","变量选择 / 逐步回归（stepwiselm）","只含截距、没有自变量的模型"],
 "V = [1, X]（intercept 缺省 true）或 V = X（false）。b：V·D⁻¹ 的 Householder QR（D = 列 2-范数），秩检验 |r_jj|/‖V_j‖ ≤ max(m, c)·u·max（不满秩报 E.VALIDATION.RANK_DEFICIENT），校正的半正规方程精化至多 3 步。m = 有效行数，p_est = p + intercept，ν = m − p_est，SSE = ‖r‖²，σ̂² = SSE/ν，RMSE = √σ̂²；se_j = RMSE·‖R⁻¹ 的第 j 行‖；t_j = b_j/se_j，p_j = P(|T_ν| ≥ |t_j|)。TSS：intercept 时 Σ(y_i − ȳ)²，否则 Σy_i²；SSR：intercept 时 Σ(ŷ_i − ȳ)²，否则 Σŷ_i²；R² = 1 − SSE/TSS，调整 R² = 1 − ((m − 1)/(m − p_est))·(SSE/TSS)。F = (SSR/p)/σ̂²，p_F = P(F_{p,ν} ≥ F)（无截距时这是对零模型的检验）。TSS/SSR/均值用 Neumaier 补偿求和；t、F 尾概率用 I_x(a,b) 连分式（Lentz），ln B 对大自由度用 Stirling 差分。NaN 行整行跳过；±Inf 报 E.VALIDATION.NON_FINITE。精确拟合时 statistics_resolved 为 false。",
 R_FIT,"fitlm::fit (linreg kernel: column-scaled Householder QR + refinement; dist kernel: incomplete beta; sum kernel: Neumaier)","T1",{"max_columns":500,"max_rows":1000000},
 MAT_ERR[:4]+["E.VALIDATION.RANK_DEFICIENT","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN"]+TAIL_ERR,
 ["W.NUMERICAL.ILL_CONDITIONED"],sparse={},ver=V457,det="bitwise",backend=BACK_NUM("fitlm::fit (linreg kernel + dist kernel)"))
fitlm_in=ins("stats.regression.fitlm",{"y":M,"X":M,"intercept":{"type":"boolean","default":True,"x-aeoi-provenance":"convention","description":"是否自动加截距列（缺省 true，同 MATLAB fitlm）；false 时设计矩阵就是 X，R² 用 Σy² 作 SST"}},["y","X"],{"x-aeoi-shape-constraints":["y: [n]","X: [n, p]（p = 1 时也可写 [n]）","有效行数 > p + (intercept ? 1 : 0)"]},ver=V457)
fitlm_out=outs("stats.regression.fitlm",{
 "b":dict(M,description="系数估计 [p_est]：顺序同 terms（有截距时 (Intercept) 在前）"),
 "std_errors":dict(M,description="系数标准误 [p_est]：RMSE·sqrt(diag((VᵀV)⁻¹))"),
 "t":dict(M,description="系数 t 值 [p_est]：b/se；精确拟合时可能为 ±Inf 或 NaN"),
 "p_values":dict(M,description="双侧 p 值 [p_est]：P(|T_ν| ≥ |t|)；精确拟合时可能为 NaN"),
 "terms":{"type":"array","items":{"type":"string"},"description":"系数名 [p_est]：(Intercept)（有截距时）、x1 … xp"},
 "has_intercept":{"type":"boolean","description":"是否加了截距（回显）"},
 "r_squared":{"type":["number","string"],"description":"R² = 1 − SSE/SST；SST 在无截距时为 Σy²；SST = 0 时为 NaN"},
 "adjusted_r_squared":{"type":["number","string"],"description":"调整 R² = 1 − ((m−1)/(m−p_est))·SSE/SST；SST = 0 时为 NaN"},
 "rmse":{"type":"number","description":"√(SSE/ν)"},
 "sse":{"type":"number","description":"残差平方和 SSE = ‖y − V·b‖²"},
 "sst":{"type":"number","description":"总平方和：有截距时 Σ(y−ȳ)²，无截距时 Σy²"},
 "ssr":{"type":"number","description":"回归平方和：有截距时 Σ(ŷ−ȳ)²，无截距时 Σŷ²"},
 "dof":{"type":"integer","description":"残差自由度 ν = m − p_est"},
 "n_parameters":{"type":"integer","description":"系数个数 p_est = p + (intercept ? 1 : 0)"},
 "f_statistic":{"type":["number","string"],"description":"F = (SSR/p)/σ̂²；无截距时对比零模型；σ̂² = 0 且 SSR > 0 时为 Inf"},
 "f_p_value":{"type":["number","string"],"description":"P(F_{p,ν} ≥ F)；F 为 NaN 或 Inf 时相应为 NaN / 0"},
 "rows_used":{"type":"integer","description":"有效观测数 m"},
 "skipped_rows":{"type":"integer","description":"因 y 或 X 含 NaN 而跳过的行数"}},
 ["b","std_errors","t","p_values","terms","has_intercept","r_squared","adjusted_r_squared","rmse","sse","sst","ssr","dof","n_parameters","f_statistic","f_p_value","rows_used","skipped_rows"],ver=V457)
B3.update({"stats.regression.fitlm":(fitlm,fitlm_in,fitlm_out)})
DESC.update({
 "linalg.decomp.geig":{"A":"实方阵 [n, n]，row-major（MATLAB 是 column-major，先转置再展平）",
  "B":"与 A 同阶的实方阵 [n, n]，row-major；可以奇异（奇异时按 alpha/beta 给出无穷或不定特征值）"},
 "stats.regression.fitlm":{"y":"响应 [n]；NaN 表示缺失，该行被跳过",
  "X":"自变量矩阵 [n, p]（p = 1 时也可写 [n]）；不要自己放常数列，intercept = true 时会自动加"},
})

# ---- v0.4.59 (batch 24): optim.linear.intlinprog (10.87)
V459="0.4.0"
R_MILP=[
 {"type":"textbook","cite":"G. L. Nemhauser, L. A. Wolsey, Integer and Combinatorial Optimization, Wiley 1988（分支定界）"},
 {"type":"software","cite":"MATLAB intlinprog 的公开文档（f、intcon、A、b、Aeq、beq、lb、ub；intcon 1-based；缺省无界；MaxNodes / IntegerTolerance / RelativeGapTolerance）"},
]
# An f64 vector Matrix whose entries may be ±Inf (bounds_used echo).
MAT_NF_F={"type":"object","additionalProperties":False,"required":["dtype","shape","data"],
 "properties":{"dtype":{"const":"f64"},
  "shape":{"type":"array","minItems":1,"maxItems":8,"items":{"type":"integer","minimum":0}},
  "data":{"type":"array","items":{"oneOf":[{"type":"number"},{"$ref":C+"NonFinite"}]}}}}
intlin=man("optim.linear.intlinprog","Mixed-integer linear programming","混合整数线性规划（= MATLAB intlinprog）：min fᵀx，s.t. A·x ≤ b、Aeq·x = beq、lb ≤ x ≤ ub，intcon 中的变量取整数。intcon 是从 1 起算的列下标（同 MATLAB）；f、A、b、Aeq、beq、lb、ub 用 Matrix 编码（lb/ub 可含 \"Inf\" / \"-Inf\"，缺省全部无界，同 MATLAB）。纯分支定界：复用两阶段稠密单纯形求每个节点的 LP 松弛，best-bound 选节点、most-fractional 分支，整数容差缺省 1e-5、相对间隙容差缺省 1e-4、max_nodes 缺省 1e7（时间由 exec.timeout_ms 控制）。没有 cuts / presolve，不支持 x0 或 options 对象。relative_gap = (U−L)/(|U|+1)；optimal = true 只在树穷尽或相对间隙 ≤ 容差时出现。达到 max_nodes / 超时且已有整数可行解时，返回该可行解但 optimal = false，proven_optimal 后置条件为 false，claim 为 unverified；没有整数可行解时才报 E.RESOURCE.COMPUTE_LIMIT / TIMEOUT。若根 LP 松弛无界，先用目标 0 的可行性分支定界判断整数可行性：可行→E.DOMAIN.UNBOUNDED，不可行→E.DOMAIN.INFEASIBLE。","design",["optimization","integer-programming","milp","intlinprog","branch-and-bound"],
 ["f 为 [n]（n ≥ 1）；f、A、b、Aeq、beq 有限","intcon 为非空 [k]、1-based、互异、均在 1..n 内","A、Aeq 为 [m, n]；b、beq 为 [m]；缺省表示没有相应约束","lb、ub 缺省为 −Inf / +Inf；lb ≤ ub（同 MATLAB）","n ≤ max_variables，A 与 Aeq 的总行数 ≤ max_constraints（稠密分支定界）"],
 ["cuts / presolve / 分支规则 / 节点选择选项（本版本只做纯分支定界）","x0 初值、options 对象、AbsoluteGapTolerance（时间用 exec.timeout_ms）","大规模稀疏 MILP（本版本稠密求解）","整数非线性规划（只接受线性约束）","复数或 bool 数据"],
 "分支定界：复用 kernels::lp 的两阶段稠密单纯形求每个节点的 LP 松弛；整数变量按 integer_tolerance 判定；选最分数整数变量分支；节点按 LP 下界 best-bound 排序，字典序决胜。树穷尽或相对间隙 (U−L)/(|U|+1) ≤ relative_gap_tolerance 时停止。根 LP 无界时，用目标 0 的可行性分支定界判断整数可行性：可行→UNBOUNDED，不可行→INFEASIBLE。无 cuts、无 presolve、确定性；达到 max_nodes / exec.timeout_ms 时如有可行解返回 optimal=false，否则报资源错误。",
 R_MILP,"intlinprog::solve (kernels::milp + kernels::lp)","T1",
 {"max_variables":200,"max_constraints":400,"max_nodes":10000000,"max_lp_iterations":100000},
 MAT_ERR[:4]+["E.VALIDATION.RANGE","E.VALIDATION.SPARSE_STRUCTURE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.DOMAIN.INFEASIBLE","E.DOMAIN.UNBOUNDED","E.NUMERICAL.NO_CONVERGENCE","E.NUMERICAL.OVERFLOW","E.RESOURCE.COMPUTE_LIMIT"]+TAIL_ERR,
 ["W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={"/A":{"policy":"densify","max_dense_elements":1000000},"/Aeq":{"policy":"densify","max_dense_elements":1000000}},ver=V459,det="bitwise",backend=BACK_NUM("intlinprog::solve (kernels::milp + kernels::lp)"))
intlin_in=ins("optim.linear.intlinprog",{"f":M,"intcon":M,"A":M,"b":M,"Aeq":M,"beq":M,"lb":M,"ub":M,
 "integer_tolerance":{"type":"number","exclusiveMinimum":0,"exclusiveMaximum":0.5,"default":1e-5,"x-aeoi-provenance":"convention","description":"整数容差：|x_j − round(x_j)| ≤ 该值即视为整数（缺省 1e-5）"},
 "relative_gap_tolerance":{"type":"number","minimum":0,"maximum":1,"default":1e-4,"x-aeoi-provenance":"convention","description":"相对间隙容差：(U−L)/(|U|+1) ≤ 该值即停止（缺省 1e-4，同 MATLAB）"},
 "max_nodes":{"type":"integer","minimum":1,"maximum":10000000,"default":10000000,"x-aeoi-provenance":"convention","description":"分支定界节点上限（缺省 1e7，同 MATLAB）"}},
 ["f","intcon"],{"x-aeoi-shape-constraints":["f: [n]，n ≥ 1","intcon: [k]，k ≥ 0（空时按 LP 求解，同 MATLAB），1-based，互异","A: [m, n]，b: [m]","Aeq: [me, n]，beq: [me]","lb, ub: [n]（缺省 ±Inf）"]},ver=V459)
intlin_out=outs("optim.linear.intlinprog",{
 "x":dict(M,description="最优或当前最好整数可行解 [n]，f64；intcon 中的分量都在 integer_tolerance 内接近整数"),
 "fval":{"type":"number","description":"fᵀx（当前最好整数可行解的目标值；optimal=false 时不是已证明的最小值）"},
 "relative_gap":{"type":"number","description":"(U−L)/(|U|+1)；U = fval，L = 分支定界的 LP 下界"},
 "absolute_gap":{"type":"number","description":"U−L（≥ 0）"},
 "optimal":{"type":"boolean","description":"true 表示树已穷尽或相对间隙 ≤ relative_gap_tolerance；false 表示达到节点 / 时间上限"},
 "nodes":{"type":"integer","minimum":0,"description":"已求解的 LP 节点数（含根；上限 max_nodes）"},
 "lp_iterations":{"type":"integer","minimum":0,"description":"所有成功的 LP 松弛的单纯形迭代之和（不可行节点的迭代数未由单纯形内核报告）"},
 "bounds_used":{"type":"object","additionalProperties":False,"required":["lb","ub"],"properties":{"lb":dict(MAT_NF_F,description="实际使用的下界 [n]（回显；无界为 \"-Inf\"）"),"ub":dict(MAT_NF_F,description="实际使用的上界 [n]（回显；无界为 \"Inf\"）")}},
 "intcon":{"type":"array","items":{"type":"integer","minimum":1},"description":"整数变量下标（1-based，回显）"},
 "integer_tolerance":{"type":"number","description":"生效的整数容差（回显）"},
 "relative_gap_tolerance":{"type":"number","description":"生效的相对间隙容差（回显）"},
 "max_nodes":{"type":"integer","minimum":1,"description":"生效的节点上限（回显）"}},
 ["x","fval","relative_gap","absolute_gap","optimal","nodes","lp_iterations","bounds_used","intcon","integer_tolerance","relative_gap_tolerance","max_nodes"],ver=V459)
B3.update({"optim.linear.intlinprog":(intlin,intlin_in,intlin_out)})
DESC.update({
 "optim.linear.intlinprog":{
  "f":"目标系数 [n]（求最小：min fᵀx）；有限实数",
  "intcon":"整数变量下标 [k]，1-based（同 MATLAB；内部转成 0-based），互异；可以为空（同 MATLAB，按 LP 求解）",
  "A":"不等式约束矩阵 [m, n]，每行 A·x ≤ b",
  "b":"不等式右端 [m]",
  "Aeq":"等式约束矩阵 [me, n]",
  "beq":"等式右端 [me]",
  "lb":"下界 [n]，无界写 \"-Inf\"；缺省全部无下界（同 MATLAB / linprog）",
  "ub":"上界 [n]，无界写 \"Inf\"",
  "integer_tolerance":"|x_j − round(x_j)| ≤ 该值即视为整数；缺省 1e-5",
 "relative_gap_tolerance":"(U−L)/(|U|+1) ≤ 该值即停止；缺省 1e-4",
 "max_nodes":"分支定界节点上限；缺省 1e7",
 }})

# ---- v0.4.60 (batch 25): fit.poly.residue (10.88), fit.poly.deconv (10.89)
V460="0.4.0"
R_DE46=[{"type":"software","cite":"MATLAB deconv 的公开文档（两输入多项式长除法 [q,r]=deconv(u,v)：u 被除式、v 除式；长度约定；3 参数 least-squares 形式不在本版本范围内）"}]
R_RES46=[{"type":"software","cite":"MATLAB residue 的公开文档（[r,p,k]=residue(b,a)；重极点 resi2；正向与逆向；本版本只做正向）"},
 {"type":"textbook","cite":"A. V. Oppenheim, R. W. Schafer, Digital Signal Processing, Prentice-Hall 1975, p. 56（部分分式展开）"},
 {"type":"textbook","cite":"N. J. Higham, Accuracy and Stability of Numerical Algorithms, 2nd ed., SIAM 2002（病态问题的后验残差）"}]
v46_deconv=man("fit.poly.deconv","Polynomial long division","多项式长除法（= MATLAB deconv(u, v) 的两输入形式）：把 u 除以 v，返回商 q 和余数 r，使 u = conv(v, q) + r。u 是被除式、v 是除式；系数从最高次到常数项。长度同 MATLAB：u 的前导 0 保留，q 长度为 len(u)−len(v)+1（len(u) < len(v) 时为 [0]），r 的长度为 len(u)；v 的最高次精确 0 系数会被去掉（警告；MATLAB 对此报错）。只做多项式长除法，不支持 3 参数的 least-squares 反卷积。","analysis",["polynomial","deconv","division","long-division"],
 ["u、v 为有限实数一维 [m]/[n]，非空","v 不是零多项式","次数不超过 max_degree（按原始长度检查）"],
 ["3 参数 least-squares 反卷积（deconv(u,v,method=...) / shape）","信号卷积反演的统计版本","复数系数","稀疏向量"],
 "v 去掉最高次精确 0 系数；对 u 去掉前导 0 后的部分按降幂长除法：q_k = r_k/v_0，随后 r_{k+j} ← r_{k+j} − q_k v_j；余数取最后 n−1 个系数并补零；再在 q、r 前补回 u 的前导 0 个数，使 q 长 len(u)−n+1、r 长 len(u)、conv(v,q)+r=u（同 MATLAB）。len(u)<n 时 q=[0]、r=u。共享内核 poly::deconv。",
 R_DE46,"poly::deconv (descending polynomial long division)","T1",{"max_degree":500},
 MAT_ERR+["E.VALIDATION.RANGE","E.VALIDATION.ZERO_DENOMINATOR","E.NUMERICAL.OVERFLOW"]+TAIL_ERR,
 ["W.VALIDATION.LEADING_ZEROS_STRIPPED"],sparse={},ver=V460,backend=BACK_NUM("poly::deconv"))
v46_deconv_in=ins("fit.poly.deconv",{"u":M,"v":M},["u","v"],
 {"x-aeoi-shape-constraints":["u: [m]","v: [n]，m,n ≥ 1"]},ver=V460)
v46_deconv_out=outs("fit.poly.deconv",{"q":dict(M,description="商 q 的系数 [max(1, m−n+1)]，最高次在前；m<n 时为 [0]"),
 "r":dict(M,description="余数 r 的系数 [m]，补零到 u 的长度；m ≥ n 时前 m−n+1 个系数为 0")},["q","r"],ver=V460)
v46_res=man("fit.poly.residue","Partial-fraction expansion","部分分式展开（= MATLAB residue(b, a) 的正向形式）：把 B(s)/A(s) 写成 Σ r_i/(s−p_i) + k(s)。只支持正向；不实现 residue(r,p,k) 逆向，也不返回重数。极点按 fit.poly.roots 顺序（实部升序、虚部降序），重极点相邻，同一重极点的留数按 1/(s−p)、1/(s−p)² … 从低次到高次排列。去掉前导 0 后 len(b) < len(a) 时直项 k 为空，否则为长除法的商。部分分式展开本身是病态问题；返回后验的系数重构残差。重极点按 MATLAB 的规则分组：相对距离 1e-3 以内的根当作一个重极点（取均值），不再标为未验证；近重根被当作重根时，系数重构残差会如实反映（作者 2026-12-16，v0.4.62）。","analysis",["polynomial","residue","partial-fraction","poles","residues"],
 ["b、a 为有限实数一维，非空","a 不是零多项式","次数不超过 max_degree（按原始长度检查）","部分分式展开对近重根 / 系数扰动敏感（病态）"],
 ["逆向 residue(r,p,k)（本版本不支持）","重数 e 作为输出（重复极点可从 p 的重复与留数顺序推断）","复系数 b/a","高次病态多项式（建议改用状态空间或零极点表示）","residuez（z 域）"],
 "去掉最高次精确 0 系数并按分母首项归一化；用 poly::roots 求分母的根，按 MATLAB mpoles 的规则分组（模降序，相对容差 1e-3，组内取均值；精确零根单独成组）；直项由 poly::deconv 求得；每组的留数由 Laurent 展开求（单极点即 N(p)/Π(p−p_h)^{m_h}，重极点同 MATLAB resi2），只有其值非有限时才退回实 2n×2n 共轭 Vandermonde 系统（kernels::dense 的 LU 与迭代精化）；同一重极点的留数按幂 1..m 排列。后置条件为系数重构残差 (‖B − (Σ r_i A/(s−p_i) + A k)‖∞ / max(‖B‖∞, 被求和项的模))。",
 R_RES46,"poly::residue (roots + MATLAB mpoles grouping + Laurent expansion)","T2",{"max_degree":200},
 MAT_ERR+["E.VALIDATION.RANGE","E.VALIDATION.ZERO_DENOMINATOR","E.NUMERICAL.SINGULAR","E.NUMERICAL.NON_FINITE_EVALUATION","E.NUMERICAL.OVERFLOW"]+TAIL_ERR,
 ["W.VALIDATION.LEADING_ZEROS_STRIPPED"],sparse={},ver=V460,backend=BACK_NUM("poly::residue + kernels::dense"))
v46_res_in=ins("fit.poly.residue",{"b":M,"a":M},["b","a"],
 {"x-aeoi-shape-constraints":["b: [n_b]","a: [n_a]，n_b,n_a ≥ 1"]},ver=V460)
v46_res_out=outs("fit.poly.residue",{"r":dict(M,description="留数 r，c128 [n]；与 p 一一对应；同一重极点的留数按 1/(s−p)、1/(s−p)² … 从低次到高次排列"),
 "p":dict(M,description="极点 p，c128 [n]；按实部升序、虚部降序（同 fit.poly.roots），重极点相邻"),
 "k":dict(M,description="直项 k，f64 [n_k]；deg b < deg a 时为空 [0]；否则为 b/a 的长除法商")},["r","p","k"],ver=V460)
B3.update({"fit.poly.deconv":(v46_deconv,v46_deconv_in,v46_deconv_out),"fit.poly.residue":(v46_res,v46_res_in,v46_res_out)})
DESC.update({
 "fit.poly.deconv":{"u":"被除式 u 的系数 [m]，最高次在前；有限实数；前导 0 保留（同 MATLAB，影响 q、r 的长度）","v":"除式 v 的系数 [n]，最高次在前；有限实数，不能全为 0；最高次精确 0 会去掉（警告）"},
 "fit.poly.residue":{"b":"分子 b 的系数 [n_b]，最高次在前；有限实数；最高次精确 0 会去掉","a":"分母 a 的系数 [n_a]，最高次在前；有限实数，不能全为 0；最高次精确 0 会去掉（警告）"},
})

# ---- v0.4.62 (batch 26): control.lti.balreal (10.90)
V461="0.4.0"
R_BALR=[{"type":"paper","cite":"B. C. Moore, Principal component analysis in linear systems: controllability, observability, and model reduction, IEEE TAC 26(1), 1981, 17–32","doi":"10.1109/TAC.1981.1102568"},
 {"type":"paper","cite":"C. S. Hsu, D. Hou, Reducing unstable linear control systems via real Schur transformation, Electronics Letters 27(11), 1991, 984–986"},
 {"type":"software","cite":"MATLAB balreal 的公开文档（[sysb,g,TL,TR]=balreal(sys)；稳定部分、不稳定模态 g=Inf；R2023b+ 的 TL/TR 命名；Goal / Regularization 选项不在本版本范围内）"},
 R_GVL,R_KAI]
bal=man("control.lti.balreal","Balanced state-space realization","平衡状态空间实现（= MATLAB [sysb, g, TL, TR] = balreal(sys) 的缺省形式）：稳定部分做 Gramian 平衡，TL 与 TR 为全阶互逆状态变换，g 为 Hankel 奇异值。稳定 / 不稳定按严格稳定划分（连续 Re λ < 0，离散 |λ| < 1）；不稳定及边界模态只做稳定 / 不稳定分离、不做平衡，g 对应位置为 Inf，状态排在稳定块之后（g = [稳定 Hankel 奇异值降序…, Inf…]），并发 W.DOMAIN.UNSTABLE_SYSTEM。要求输入实现最小（不可控 / 不可观报 E.DOMAIN.NONMINIMAL_REALIZATION）；tf/zpk 先转成可控标准型（MIMO 为块对角非最小实现，通常会被判非最小）。TL/TR 不是唯一：一致性只验证 TL·TR=I、相似关系与平衡 Gramian，不要求逐元素等于某个参考实现。","analysis",["control","balancing","balanced-realization","hankel-singular-values","model-reduction","gramian"],
 ["system 为 proper；状态数 n ≤ 100","实现最小：可控性矩阵与可观性矩阵在 SVD 数值秩下都满秩","稳定部分必须严格稳定；边界模态按不稳定处理","tf/zpk 先按可控标准型（MIMO 为块对角）实现；MIMO tf 通常非最小"],
 ["非最小实现（先 minreal 或提供最小状态空间实现；MIMO tf 的块对角实现通常非最小）","MATLAB 的 Goal / Regularization 选项","模型降阶（balred / modred；本版本只给平衡实现与 g）","时滞系统","边界模态（连续虚轴 / 离散单位圆）的稳定分离（按不稳定处理并警告）"],
 "把 A 做复 Schur 分解（复用 kernels::schur::complex_schur），用酉 2×2 交换把稳定对角块排到前面（稳定 = 严格 Re λ<0 / |λ|<1）；由实部 / 虚部经 SVD 取稳定与不稳定不变子空间的实正交基，得到分块对角化 T_sep。若全稳定或全不稳定则不重排（T_sep=I）。对稳定块求连续 / 离散 Lyapunov 方程得到可控 / 可观 Gramian（复用 sysalg::lyap_refined）；Cholesky 分解 Wc=RcRcᵀ、Wo=RoRoᵀ，SVD 求 RcᵀRo=UΣVᵀ；T_bal=Σ^{1/2}UᵀRc^{-1}、T_bal^{-1}=RcUΣ^{-1/2}。全阶 TL 把稳定平衡块与不稳定块组合，TR=TL^{-1}；g 的稳定块为 Σ 的降序奇异值，不稳定 / 边界模态为 Inf。最小性先用 ctrb / obsv 的 Krylov 矩阵与 SVD 数值秩判断（复用 control.analysis.ctrb_obsv 的 ctrb / num_rank）；稳定 Hankel 奇异值的最小值与最大值的相对大小再作一次数值非最小判定。后置条件用平衡 Gramian 残差、分块耦合、TL·TR=I 与有限性检查。",
 R_BALR,"balreal::solve (ordered complex Schur + real subspaces + lyap + Cholesky + SVD)","T2",{"max_states":100},
 COMMON_LTI_ERR+["E.DOMAIN.NONMINIMAL_REALIZATION","E.DOMAIN.LYAP_SINGULAR","E.NUMERICAL.SINGULAR","E.NUMERICAL.NO_CONVERGENCE","E.NUMERICAL.OVERFLOW"],
 ["W.DOMAIN.REALIZATION_DEPENDENT","W.DOMAIN.UNSTABLE_SYSTEM","W.VALIDATION.LEADING_ZEROS_STRIPPED","W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse={f"/system/{x}":{"policy":"densify","max_dense_elements":1000000} for x in "ABCD"},ver=V461,det="bitwise",
 backend=BACK3("balreal::solve (kernels::schur + sysalg::lyap_refined + kernels::svd + kernels::dense)"))
bal_in=ins("control.lti.balreal",{"system":LTI},["system"],ver=V461)
bal_out=outs("control.lti.balreal",{
 "system":dict(LTI,description="平衡后的 ss：稳定块在前、不稳定块在后；D 与 ts 不变；不稳定与边界模态未平衡"),
 "g":dict(M,description="Hankel 奇异值 [n]：稳定块按降序在前，不稳定 / 边界模态为 Inf（允许 Inf）"),
 "TL":dict(M,description="全阶状态变换 [n,n]（当前 MATLAB 命名）：x_b = TL·x；A_b = TL·A·TR、B_b = TL·B、C_b = C·TR、D_b = D"),
 "TR":dict(M,description="[n,n] TL 的逆：x = TR·x_b；TL·TR = I")},["system","g","TL","TR"],ver=V461)
B3.update({"control.lti.balreal":(bal,bal_in,bal_out)})
DESC.update({"control.lti.balreal":{"system":SYS_D}})

# ---- v0.4.64 (batch 27): control.lti.minreal (10.91), control.lti.d2c (10.92)
V464="0.4.0"
R_MINR=[{"type":"software","cite":"MATLAB minreal 的公开文档（minreal(sys, tol)；ss 消去不可控 / 不可观状态，tf / zpk 对消零极对；[msys,U] 的 Kalman 分解；tol 缺省 sqrt(eps)）"},
 R_GVL,R_KAI]
R_D2C=[{"type":"software","cite":"MATLAB d2c 的公开文档（zoh / foh / tustin / matched；缺省 zoh；输入/输出表示与 c2d 相同；负实轴 / 零特征值的处理）"},
 {"type":"paper","cite":"C. Van Loan, Computing integrals involving the matrix exponential, IEEE TAC 23(3), 1978","doi":"10.1109/TAC.1978.1101743"},R_HIGHAM,R_FPE]
minr=man("control.lti.minreal","Minimal realization / pole-zero cancellation","最小实现或零极点对消（= MATLAB minreal(sys, tol)）：ss 用正交 Kalman 分解（SVD 求可达 / 可观子空间）删去不可控 / 不可观状态；SISO tf / zpk 对消容差内的零极对；MIMO tf 先转块对角可控标准型再最小化并返回 ss。输出保持 ss→ss、SISO tf→tf、zpk→zpk；U 为 ss 的正交 Kalman 变换（最小块在前），tf / zpk 为 null；removed 为删去状态数或对消零极对数；tolerance 回显生效容差。容差缺省 sqrt(eps)，相对：ss 用 SVD 秩阈值 tol·σ_max，tf / zpk 用根距离 ≤ tol·max(1,|p|,|z|)。","transform",["lti","minimal-realization","pole-zero-cancellation","kalman-decomposition"],
 ["system 为 proper 的 LTI（ss / tf / zpk，MIMO 也可）","状态数 n ≤ max_states = 100（MIMO tf 按块对角实现的状态数计）","ss 的最小性用可控 / 可观矩阵的 SVD 秩判定；tf / zpk 的零极对按相对容差匹配"],
 ["improper 的 tf / zpk（先 convert 或截断相对阶）","带时滞的系统","MIMO tf 的输出仍为 tf（本版本转 ss 并警告）","MATLAB 的默认打印消息（用 removed 字段代替）","数值上几乎不可控 / 不可观但希望保留的模态（减小 tol）"],
 "ss：构造可控性矩阵 [B, AB, …] 做 SVD，取左奇异向量为可达子空间的正交基并变换；在可达块上构造可观性矩阵 [C; CA; …]（或其转置的可控性矩阵）做 SVD，取可观子空间；只保留可控且可观块，U = blockdiag(T2, I)·T1 为全阶正交 Kalman 变换（最小块在前）。tf / zpk：用 roots 求零极点；按相对容差贪心匹配（复共轭成对取消、实根与实根配对）；重建剩余多项式 / 零极点；零分子（k=0）视为无零极点的零系统。MIMO tf 先 to_ss（逐元素可控标准型块对角）再走 ss 路径。后置条件为输出最小（ss 的 ctrb/obsv 满秩；tf/zpk 无容差内可对消对）、响应一致与有限性；U 正交与变换关系记入 trust.residual。",
 R_MINR,"minreal::minimize (kernels::svd + ctrb_obsv::ctrb)","T2",{"max_states":100},
 COMMON_LTI_ERR+["E.NUMERICAL.NO_CONVERGENCE"],
 ["W.DOMAIN.REALIZATION_DEPENDENT","W.VALIDATION.LEADING_ZEROS_STRIPPED","W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse=dict(SS_SPARSE),ver=V464,det="bitwise",backend=BACK3("minreal::minimize (kernels::svd + ctrb_obsv::ctrb)"))
minr_in=ins("control.lti.minreal",{"system":LTI,
 "tol":{"type":"number","exclusiveMinimum":0,"default":1.4901161193847656e-8,"description":"相对容差（缺省 sqrt(eps)）：ss 的 SVD 秩阈值 tol·σ_max；tf/zpk 的根距离 ≤ tol·max(1,|p|,|z|)","x-aeoi-provenance":"convention"}},["system"],ver=V464)
minr_out=outs("control.lti.minreal",{
 "system":dict(LTI,description="最小实现：ss→ss；SISO tf→tf；zpk→zpk；MIMO tf→ss（发 W.DOMAIN.REALIZATION_DEPENDENT）"),
 "U":{"oneOf":[dict(M,description="ss / MIMO tf 的 [n,n] 正交 Kalman 变换：U·A·Uᵀ、U·B、C·Uᵀ 的最小块在前；tf/zpk 为 null"),{"type":"null"}]},
 "removed":{"type":"integer","minimum":0,"description":"删去状态数（ss / MIMO tf）或对消的零极对数（tf/zpk）；零分子视为删去全部极点"},
 "tolerance":{"type":"number","exclusiveMinimum":0,"description":"生效的相对容差（回显）"}},["system","U","removed","tolerance"],ver=V464)

d2c=man("control.lti.d2c","Discrete-to-continuous conversion","把离散时间 LTI 系统按 zoh / foh / tustin（可选预畸变）反变换为连续系统（= MATLAB d2c 的缺省形式）。zoh / foh 通过主矩阵对数 A_c = logm(A_d)/ts 并用 hold 的 F1/F2 反解 B_c；tustin 用 (A_d+I)⁻¹ 的双线性逆。不接受 matched；负实轴 / 零特征值的 zoh / foh 报 E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT（不模仿 MATLAB 加状态）。输入输出表示与 c2d 相同：ss/tf/zpk、MIMO、output_kind = same/ss/tf/zpk。","transform",["lti","discretization","continuous-time"],
 ["system 必须为离散系统（ts > 0）且 proper；连续输入报 E.DOMAIN.NOT_DISCRETE","tustin 要求 A_d + I 可逆（无特征值 −1）","zoh / foh 要求 A_d 无零特征值、无负实轴特征值（主对数实且有限）","prewarp_frequency 仅用于 tustin，且 < π/ts；输出 ts = 0"],
 ["连续输入（E.DOMAIN.NOT_DISCRETE）","method = matched（本版本不支持）","zoh/foh 的负实轴 / 零特征值（E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT；可改用 tustin）","非线性系统","带时滞的系统"],
 "ss 层面计算；tf/zpk 先实现为可控标准型（MIMO tf 逐元素反变换后拼装，输出 ss 时发非最小警告）。zoh：A_c = logm(A_d)/ts（主对数，要求实数）；F1 = hold(A_c, I, ts, false)；B_c = F1⁻¹·B_d，C_c = C_d，D_c = D_d。foh：A_c = logm(A_d)/ts；hold(A_c, I, ts, true) 给 F1、F2；M = F1 − F2 + A_d·F2；B_c = M⁻¹·B_d，C_c = C_d，D_c = D_d − C_d·F2·B_c。tustin（T_w = 预畸变时 2·tan(ω_w·ts/2)/ω_w，否则 ts）：A_c = (2/T_w)(A_d−I)(A_d+I)⁻¹，B_c = (2/T_w)(A_d+I)⁻¹B_d，C_c = 2·C_d(A_d+I)⁻¹，D_c = D_d − ½·C_c·B_d。连续极点经 exp(λ_c·ts) 或 (1+λ_c·T_w/2)/(1−λ_c·T_w/2) 映回离散极点，作后验核对。",
 R_D2C,"d2c::continuous (kernels::logm + kernels::timeresp::hold + kernels::dense LU)","T2",{"max_states":200},
 COMMON_LTI_ERR+["E.DOMAIN.NOT_DISCRETE","E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT","E.DOMAIN.ABOVE_NYQUIST","E.VALIDATION.OPTION_CONFLICT","E.NUMERICAL.SINGULAR","E.NUMERICAL.NO_CONVERGENCE","E.NUMERICAL.OVERFLOW","E.DOMAIN.MIMO_NOT_SUPPORTED","E.DOMAIN.DEGENERATE_SYSTEM"],
 ["W.DOMAIN.NONMINIMAL_REALIZATION","W.NUMERICAL.ILL_CONDITIONED"]+LW,
 sparse=dict(SS_SPARSE),ver=V464,det="bitwise",backend=BACK3("d2c::continuous (kernels::logm + kernels::timeresp::hold + kernels::dense LU)"))
d2c_in=ins("control.lti.d2c",{"system":LTI,
 "method":{"enum":["zoh","foh","tustin"],"default":"zoh"},
 "prewarp_frequency":{"type":"number","exclusiveMinimum":0,"description":"rad/s，仅 tustin；缺省不预畸变"},
 "output_kind":{"enum":["same","tf","ss","zpk"],"default":"same"}},["system"],ver=V464)
d2c_out=outs("control.lti.d2c",{"system":dict(LTI,description="连续系统（ts = 0）；输出表示按 output_kind，缺省与输入相同"),
 "method":{"enum":["zoh","foh","tustin"]},
 "effective_ts_for_formula":{"type":"number","description":"tustin 预畸变时为 T_w，否则 = ts"}},["system","method"],ver=V464)
B3.update({"control.lti.minreal":(minr,minr_in,minr_out),"control.lti.d2c":(d2c,d2c_in,d2c_out)})
DESC.update({"control.lti.minreal":{"system":SYS_D,"tol":"相对容差（缺省 sqrt(eps)）：ss 的 SVD 秩阈值 tol·σ_max；tf/zpk 的根距离 ≤ tol·max(1,|p|,|z|)"},
 "control.lti.d2c":{"system":"待反变换的离散系统（ts > 0）；tf/zpk 系数降幂，ss 矩阵 row-major","method":"反变换方法：zoh（零阶保持，默认）、foh（一阶保持）、tustin（双线性，可配 prewarp_frequency）","prewarp_frequency":"预畸变频率（rad/s），仅 tustin","output_kind":"输出表示：same（与输入相同，默认）、tf、ss、zpk"}})

# ---- v0.4.65 (batch 28): control.analysis.rlocus (10.93), signal.rate.decimate (10.94)
V465="0.4.0"
R_RLC=[{"type":"software","cite":"MATLAB rlocus 的公开文档（[r,k] = rlocus(sys)；r 的每列对应一个增益；缺省自适应正增益；k 由调用方给出时按原样使用）"},R_GVL,R_KAI]
rl=man("control.analysis.rlocus","Root locus of a SISO system","SISO 根轨迹（= MATLAB rlocus 的 [r,k] 数据形式）：计算 1 + k·G(s) = 0（离散系统为 1 + k·G(z) = 0）的闭环极点随非负反馈增益 k 的变化。只接受 SISO、proper 的 ss/tf/zpk（连续或离散）；k 可选，缺省为 0 + 200 个按系统系数尺度 κ = ‖den‖₁/max(‖num‖₁,tiny) 自适应的对数等距增益（1e-3κ … 1e3κ；G=0 时 κ=1），用户给的 k 按原顺序使用。roots 为 c128 [n, m]（每列一个增益，每列按实部、虚部升序）；n 为 den 次数。不计算 breakaway / asymptotes，不接受 MIMO；k 使 1 + k·D = 0（特征多项式降次、极点趋于无穷）时返回 E.VALIDATION.RANGE。","analysis",["control","root-locus","poles","gain","feedback"],
 ["system 为 SISO、proper 的 LTI（ss/tf/zpk；连续或离散）","状态数 n ≤ max_states = 100；k 的个数 ≤ max_gains = 5000","k 的元素为非负有限数；缺省网格固定为 0 + 200 个对数点","1 + k·D ≠ 0（本版本只返回有限闭环极点）"],
 ["MIMO 系统（MATLAB 的多通道根轨迹不在本版本）","breakaway / asymptotes / 渐近线角度等几何量","rlocfind / 交互式选点","负增益（互补根轨迹 1 − k·G = 0）","带时滞的系统"],
 "SISO LTI 先化为 num/den（ss：ss2tf；tf：原系数；zpk：zpk2tf），去前导 0；闭环特征多项式 p_k(s) = den + k·num（离散用 z）；κ = ‖den‖₁/max(‖num‖₁,tiny)，G=0 时 κ=1；缺省增益 = [0] + 200 个 10^{−3+6j/199}·κ（j=0…199），用户 k 原样使用。每个 k 用 kernels::poly::roots 求 p_k 的根（平衡友矩阵 Schur + Newton），按 (实部, 虚部) 升序；roots 的第 j 列为 k_j 的根。逐根残差 |p(r)|/Σ|p_i||r|^{n−i} ≤ 1e-8 记入 postcondition residual_small；若 1 + k·D = 0 则报告域错误（无穷远极点不返回）。",
 R_RLC,"rlocus::root_locus (kernels::poly::roots + lti::ss2tf)","T2",{"max_states":100,"max_gains":5000},
 COMMON_LTI_ERR+["E.DOMAIN.MIMO_NOT_SUPPORTED","E.NUMERICAL.OVERFLOW","E.NUMERICAL.NO_CONVERGENCE","E.VALIDATION.RANGE"],
 ["W.NUMERICAL.ILL_CONDITIONED","W.VALIDATION.LEADING_ZEROS_STRIPPED","W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse=dict(SS_SPARSE),ver=V465,det="bitwise",backend=BACK3("rlocus::root_locus (kernels::poly::roots + lti::ss2tf)"))
rl_in=ins("control.analysis.rlocus",{"system":LTI,
 "k":{"type":"array","items":{"type":"number","minimum":0},"minItems":1,"maxItems":5000,"description":"非负反馈增益向量（按原顺序使用）；省略时用 0 + 200 个系统尺度自适应的对数增益","x-aeoi-provenance":"user"}},["system"],ver=V465)
rl_out=outs("control.analysis.rlocus",{
 "gains":dict(M,description="实际使用的增益 k [m]（缺省含 0）"),
 "roots":dict(M,description="闭环极点 c128 [n, m]：第 j 列对应 k[j]，每列按 (实部, 虚部) 升序；n = den 次数")},["gains","roots"],ver=V465)

dc=man("signal.rate.decimate","Decimation by an integer factor","按整数因子 r 抽取（= MATLAB decimate 的缺省 IIR 形式）：先用 Chebyshev I 型低通（8 阶、通带波纹 0.05 dB、归一化截止 0.8/r）做零相位 filtfilt，再每 r 点取一。x 为 [n] 或 [k, n]（每行一个通道，实 f64/i64）；r 为 2…100000 的整数；输出 y 形状同通道布局、最后一维长度 ceil(n/r)，并回显 r、输入/输出长度、通道数与滤波器描述（order=8、ripple=0.05、cutoff=0.8/r、form=sos）。不实现 FIR、r=1、自定义阶数或复数信号；信号长度必须大于零相位延拓长度 nfact=24。","analysis",["signal","decimate","downsample","anti-aliasing","chebyshev","filtfilt"],
 ["x 为有限实数 [n] 或 [k, n]，n > 24（nfact = 3·2L，L = 4 节）","r 为 2 到 100000 的整数","滤波器固定为 MATLAB decimate 的缺省 Chebyshev I 型（8 阶、0.05 dB、0.8/r）","两端按 MATLAB filtfilt 的奇对称延拓处理；记录两端之外的采样视为 0 之外，无额外假设"],
 ["ftype = \"fir\" 或自定义 FIR 滤波器","decimate(x, r, n) 自定义阶数","r = 1（不做抽取；请直接用输入或 filtfilt）","复数信号","非均匀采样 / 非整数抽取因子","抗混叠指标（阻带衰减）由调用方另行验证；本算子只按 MATLAB 缺省设计"],
 "滤波器：cheb1ap(8, 0.05) → design(Band::Low, [0.8/r], digital) → zpk2sos，得到 4 个二阶节（kernels::iir）；用 signal.filter.filtfilt（同一 sos 循环、MATLAB 奇对称延拓 nfact = 3·2L = 24、稳态初始状态）做零相位滤波；再对每个通道取 y[0::r]，输出长度 (n + r − 1)/r。后置条件 all_finite、length_consistent；滤波器的差分方程残差由 filtfilt 子调用检查。",
 DSPREF+[{"type":"software","cite":"MATLAB decimate 的公开文档（缺省 Chebyshev I 型 8 阶、通带波纹 0.05 dB、归一化截止 0.8/r；filtfilt 零相位；输出长度 ceil(n/r)）"}],
 "decimate::cheby1-sos-filtfilt (kernels::iir + op:filtfilt)","T2",{"max_samples":10000000,"max_r":100000},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.DTYPE","E.VALIDATION.RANGE","E.VALIDATION.NON_FINITE","E.VALIDATION.SPARSE_STRUCTURE","E.VALIDATION.DIGEST_MISMATCH","E.VALIDATION.REF_UNSUPPORTED","E.VALIDATION.REF_FORBIDDEN","E.DOMAIN.NO_STEADY_STATE","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.DOMAIN.UNSTABLE_SYSTEM"],sparse={},ver=V465,det="bitwise",backend=BACK_NUM("decimate::cheby1-sos-filtfilt (kernels::iir + op:filtfilt)"))
dc_in=ins("signal.rate.decimate",{"x":M,"r":{"type":"integer","minimum":2,"maximum":100000,"description":"整数抽取因子 r","x-aeoi-provenance":"user"}},["x","r"],
 {"x-aeoi-shape-constraints":["x: [n] 或 [k, n]（每行一个通道），n > 24","y: 同通道布局，最后一维长度 ceil(n/r)"]},ver=V465)
dc_out=outs("signal.rate.decimate",{"y":M,"r":{"type":"integer"},"input_length":{"type":"integer"},"output_length":{"type":"integer"},"channels":{"type":"integer"},
 "filter_order":{"type":"integer"},"passband_ripple_db":{"type":"number"},"cutoff_normalized":{"type":"number"},"filter_form":{"enum":["sos"]}},
 ["y","r","input_length","output_length","channels","filter_order","passband_ripple_db","cutoff_normalized","filter_form"],ver=V465)
B3.update({"control.analysis.rlocus":(rl,rl_in,rl_out),"signal.rate.decimate":(dc,dc_in,dc_out)})
DESC.update({"control.analysis.rlocus":{"system":"SISO、proper 的 LTI（ss/tf/zpk；连续 ts=0 或离散 ts>0）；MIMO 报 E.DOMAIN.MIMO_NOT_SUPPORTED","k":"非负反馈增益向量（k ≥ 0，有限，1…5000 个）；省略时用 0 + 200 个系统尺度自适应的对数增益"},
 "signal.rate.decimate":{"x":"输入信号 [n] 或 [k, n]（每行一个通道），有限实数；n 必须大于零相位延拓长度 24","r":"整数抽取因子（2…100000）；输出长度 ceil(n/r)"}})

# ---- v0.4.66 (batch 29): signal.design.ellip (10.95, new kernel ellipfn)
V466="0.4.0"
ELL_REF=CHEB_REF+[{"type":"textbook","cite":"S. J. Orfanidis, Lecture Notes on Elliptic Filter Design, Rutgers University（椭圆原型与阶数方程）"},
  {"type":"software","cite":"scipy.signal.ellip / ellipap 的公开文档（零极点与 k 的构造；阶数、Rp、Rs 与通带边缘约定）"}]
ell=man("signal.design.ellip","Elliptic (Cauer) filter design","设计椭圆（Cauer）滤波器（= MATLAB ellip）：通带和阻带都等波纹。低通、高通、带通、带阻；数字（缺省）或模拟。`cutoff` 是通带边缘（同 MATLAB 的 Wp）：增益在这里首次降到 −Rp dB；阻带边缘由阶数、`passband_ripple_db`（Rp）与 `stopband_attenuation_db`（Rs）决定，输出另给出导出的 `stopband_edge`（与 `cutoff` 同单位 / 同域）和 `transition_ratio`（逐边缘的 stopband/passband 比）。结果同时给出 z/p/k、sos、b/a、system，以及 `edge_meaning = passband_edge`。数字 / 模拟、截止频率写法、带型、b/a 精度警告与 signal.design.cheby1 完全一致；要求 0 < Rp < Rs（Rs 必须大于 Rp）。","design",["signal","filter","elliptic","cauer","iir","ellip"],
 ["order、passband_ripple_db、stopband_attenuation_db 与截止频率（通带边缘）由调用方给出","数字：0 < 截止频率 < Nyquist；模拟：> 0 rad/s","带通/带阻：[下限, 上限]，下限 < 上限","0 < Rp < Rs（dB）；order 1…30"],
 ["切比雪夫 / 巴特沃斯设计（用信号滤波器设计算子）","按指标自动选阶（ellipord）","椭圆积分 / Jacobi 椭圆函数的独立算子","FIR 设计"],
 "模拟椭圆原型（scipy.signal.ellipap 的构造）：ε² = 10^(Rp/10) − 1，ε₁² = ε²/(10^(Rs/10) − 1)，m₁ = ε₁²，由阶数方程 n·K(m)/K'(m) = K(m₁)/K'(m₁) 求 m（ellipdeg，q 展开）；零点 i/(√m·sn(j·K(m)/n, m))，极点由 Jacobi 函数在 v₀ = K(m)·arc_jac_sc1(1/ε, m₁)/(n·K(m₁)) 处的值给出；k = Re(Π(−p)/Π(−z))，偶数阶再除以 √(1 + ε²)。频率变换 lp2lp / lp2hp / lp2bp / lp2bs 与双线性变换（fs = 2、预畸变 4·tan(π·Wn/2)）与 butter / cheby1 同一内核和流程；b/a 由零极点展开；sos 配对同 butter。阻带边缘：原型比值 1/√m 经同一频率变换映射回请求域；数字域再经逆双线性 W = (2/π)·atan(w/4)。`transition_ratio` 为逐边缘的 stopband/passband 比（低通/高通一个数，带通/带阻两个数）。",
 ELL_REF,"filter::ellip (ellipfn + prototype + zpk transforms + bilinear)","T1",{"max_order":30},CHEB_ERR,["W.NUMERICAL.ILL_CONDITIONED"],sparse={},ver=V466,backend=BACK_NUM("iir::ellipap + design (ellipfn)"))
ell_in_props=dict(bw_in["properties"])
ell_in_props["passband_ripple_db"]={"type":"number","exclusiveMinimum":0,"x-aeoi-provenance":"supplied","x-aeoi-unit":"dB"}
ell_in_props["stopband_attenuation_db"]={"type":"number","exclusiveMinimum":0,"x-aeoi-provenance":"supplied","x-aeoi-unit":"dB"}
ell_in=ins("signal.design.ellip",ell_in_props,["order","passband_ripple_db","stopband_attenuation_db"],ver=V466)
ell_out_props=dict(bw_out["properties"])
ell_out_props["passband_ripple_db"]={"type":"number","description":"通带波纹 Rp（dB）"}
ell_out_props["stopband_attenuation_db"]={"type":"number","description":"阻带衰减 Rs（dB）"}
ell_out_props["edge_meaning"]={"enum":["passband_edge"],"description":"cutoff 的含义：通带边缘（|H| 首次降到 −Rp dB）"}
ell_out_props["stopband_edge"]={"type":"object","description":"导出的阻带边缘，结构与 cutoff 相同：数字为 normalized 与 hz（给了采样率时），模拟为 rad_s"}
ell_out_props["transition_ratio"]={"oneOf":[{"type":"number"},{"type":"array","items":{"type":"number"}}],"description":"逐边缘的 stopband/passband 比（低通/高通一个数，带通/带阻两个数）"}
ell_out=outs("signal.design.ellip",ell_out_props,bw_out["required"]+["passband_ripple_db","stopband_attenuation_db","edge_meaning","stopband_edge","transition_ratio"],ver=V466)
B3.update({"signal.design.ellip":(ell,ell_in,ell_out)})
DESC.update({"signal.design.ellip":{"order":_bd["order"],"type":_bd["type"],"domain":_bd["domain"],
  "cutoff_hz":"通带边缘（Hz，= MATLAB ellip 的 Wp）：|H| 在这里首次降到 −Rp dB；一个数，或带通/带阻的 [下限, 上限]；数字滤波器必须同时给 sample_rate_hz",
  "cutoff_normalized":"数字滤波器的归一化通带边缘（= MATLAB 的 Wp）：0 < Wn < 1，1 = Nyquist","cutoff_rad_s":"模拟滤波器的通带边缘（rad/s）",
  "sample_rate_hz":_bd["sample_rate_hz"],"passband_ripple_db":"通带波纹 Rp（dB，= MATLAB ellip 的 Rp）：通带内 |H| 在 0 与 −Rp dB 之间起伏；必须来自用户或题目",
  "stopband_attenuation_db":"阻带衰减 Rs（dB，= MATLAB ellip 的 Rs）：阻带内 |H| ≤ −Rs dB；必须大于 Rp"}})

# ---- v0.4.67 (batch 30): control.lti.nichols (10.96)
V467="0.4.0"
R_NICHOLS=[{"type":"textbook","cite":"G. F. Franklin, J. D. Powell, A. Emami-Naeini, Feedback Control of Dynamic Systems, 8th ed., Pearson 2019, §6.4（Nichols 图与临界点 −180°, 0 dB）"},
  {"type":"textbook","cite":"K. J. Åström, R. M. Murray, Feedback Systems, 2nd ed., Princeton 2021, §10.3（Nichols 图）"},
  {"type":"software","cite":"MATLAB nichols 的公开文档（[mag,phase,w] = nichols(sys)）"}]
nich=man("control.lti.nichols","Nichols chart data for a SISO system","计算 SISO LTI 系统在给定频率点上的开环 Nichols 曲线数据（= MATLAB nichols 的 [mag,phase,w] 绘图形式，但幅值以 dB 给出）：G(jω) 的 20·log10|G|（dB）与相位（deg）、复响应 h，以及临界点（−180°, 0 dB）。频点（explicit / logspace，rad/s 或 Hz）、求值、相位展开 / 分支中心与 control.lti.bode 完全一致；只做 SISO；不做闭环稳定 / 裕度分析（用 control.analysis.margin）。","analysis",["frequency-domain","nichols","lti","open-loop"],
 ["system 为 proper、SISO 的 LTI（ss/tf/zpk；连续或离散）","频点为正、严格递增；离散系统 ω ≤ π/ts","phase 选项与 bode 相同：unwrap 缺省 true、branch_center_deg 缺省 0"],
 ["MIMO 系统（用 control.lti.bode / nyquist 的多通道数据）","闭环稳定判据 / 增益、相位裕度（用 control.analysis.margin）","自动选频（频点由调用方给出，同 bode）","Nichols 图的绘图布局 / 网格线","带时滞的系统"],
 "与 control.lti.bode 同一流程：freq_pipeline::parse_grid 校验频点（explicit 严格递增，logspace 取对数均匀，Hz 换算为 rad/s，离散 ω ≤ π/ts），freq_pipeline::evaluate 用 tf Horner / zpk 乘积 / ss 复 LU 逐点求 G(jω) 并给误差界与极点缺口判定；freqresp::mag_phase 把 |G| 转成 20·log10|G| dB、相位按 atan2 并在频点顺序上展开（unwrap=true，首点落到 (c−180°, c+180°]）或逐点折到该区间（unwrap=false）。h 为原始复响应；critical_point 固定为 (−180°, 0 dB)。零响应频点发 W.NUMERICAL.ZERO_ON_GRID（−Inf dB / NaN deg）。",
 R_NICHOLS,"freq_pipeline::evaluate + freqresp::mag_phase","T2",{"max_frequency_points":100000,"max_states_for_svd_condition":64},
 COMMON_LTI_ERR+["E.VALIDATION.GRID","E.VALIDATION.RANGE","E.DOMAIN.ABOVE_NYQUIST","E.NUMERICAL.POLE_ON_GRID","E.DOMAIN.MIMO_NOT_SUPPORTED"],
 ["W.NUMERICAL.NEAR_POLE","W.NUMERICAL.ZERO_ON_GRID","W.VALIDATION.LEADING_ZEROS_STRIPPED","W.PERFORMANCE.SPARSE_DENSIFIED"],
 sparse=dict(SS_SPARSE),siso_only=True,ver=V467,det="bitwise",backend=BACK3("freq_pipeline::evaluate + freqresp::mag_phase"))
nich_in=ins("control.lti.nichols",{"system":LTI,"frequency":json.loads(json.dumps(bode_in["properties"]["frequency"])),"phase":json.loads(json.dumps(bode_in["properties"]["phase"]))},["system","frequency"],ver=V467)
nich_out=outs("control.lti.nichols",{
 "w":dict(Q,description="频率，unit 固定为 rad/s（Hz 输入会被换算），shape [nw]"),
 "magnitude_db":dict(Q,description="20·log10|G(jω)|，unit=dB，shape [nw]；|G|=0 时为 \"-Inf\""),
 "phase_deg":dict(Q,description="相位，unit=deg，shape [nw]；按 phase 选项展开或折回；|G|=0 时为 \"NaN\""),
 "h":dict(M,description="复响应 G(jω)，c128 [nw]"),
 "critical_point":{"type":"object","additionalProperties":False,"required":["phase_deg","magnitude_db"],"properties":{"phase_deg":{"type":"number"},"magnitude_db":{"type":"number"}},"description":"Nichols 图的临界点：相位 −180°、幅值 0 dB"}},
 ["w","magnitude_db","phase_deg","h","critical_point"],ver=V467)
B3.update({"control.lti.nichols":(nich,nich_in,nich_out)})
DESC.update({"control.lti.nichols":{"system":SYS_D+"。只接受 SISO；MIMO 报 E.DOMAIN.MIMO_NOT_SUPPORTED","frequency":DESC["control.lti.bode"]["frequency"],"phase":DESC["control.lti.bode"]["phase"]}})

# ---- v0.5.3 (batch 32, BMD candidate): stats.doseresponse.bmd (10.97)
# BMDS continuous models: Lin, Poly2, Power, Hill, Exp2–Exp5 (restricted / monotone forms).

# Two-point Lobatto collocation.
BV="ode.bvp.solve"
bv_num={"type":"number"}
bv_exp={"type":"array","minItems":1,"maxItems":8,"items":{"type":"string","minLength":1,"maxLength":1024}}
bv_mesh={"type":"array","items":bv_num,"minItems":2,"maxItems":512}
bv_rows={"type":"array","minItems":2,"maxItems":512,"items":{"type":"array","minItems":1,"maxItems":8,"items":bv_num}}
bv_man=man(BV,"Two-point ODE boundary value problem","bvp4c 类两点边值问题 y′=f(x,y)。三阶段 Lobatto IIIA 配置，解析自动微分，按微分残差自适应细分，返回节点值与导数。","analysis",["ode","bvp","bvp4c","lobatto"],
 ["一阶系统，边界残差与状态等长","初猜按网格点逐行给出"],["多点问题、奇异项、额外未知参数、解唯一性证明"],
 "三阶段 Lobatto IIIA 消去中点，前向 AD 形成雅可比，dogleg 解非线性方程。逐区间按五点微分残差二分；有限抽查可漏掉振荡。",
 [{"type":"paper","cite":"Kierzenka & Shampine (2001), A BVP Solver Based on Residual Control and the MATLAB PSE, ACM TOMS 27, 299–316"}],
 "kernels::bvp::solve","T2",{"min_jacobian_rcond":1e-6,"max_states":8,"max_unknowns":512,"max_iterations_per_mesh":40},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.EXPRESSION","E.VALIDATION.RANGE","E.VALIDATION.SHAPE","E.NUMERICAL.NO_CONVERGENCE","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],["W.NUMERICAL.ILL_CONDITIONED"],sparse={},ver="0.5.0",backend=BACK_NUM("kernels::bvp + newton + dense"))
bv_in=ins(BV,{"rhs":bv_exp,"bc":bv_exp,"mesh":bv_mesh,"guess":bv_rows,"tol":{"type":"number","default":1e-4,"minimum":1e-10,"maximum":0.1,"x-aeoi-provenance":"convention"}},["rhs","bc","mesh","guess"],ver="0.5.0")
bv_props={"jacobian_rcond":{"type":"number","minimum":0,"maximum":1},"mesh":bv_mesh,"y":bv_rows,"yp":bv_rows,"tol":bv_num,"max_defect":bv_num,"boundary_residual":bv_num,"method":{"const":"lobatto3a"}}
B3[BV]=(bv_man,bv_in,outs(BV,bv_props,list(bv_props),ver="0.5.0"))
DESC[BV]={"rhs":"一阶导数表达式列表，可用 x 和 y1,…,yn","bc":"等于零的边界残差表达式，a1,…,an 为左端状态，b1,…,bn 为右端状态","mesh":"初始网格，严格递增","guess":"初猜二维数组，行按 mesh，列按 rhs","tol":"边界绝对残差与归一化微分残差阈值，缺省 1e-4"}

V53="0.5.0"
R_BMD=[{"type":"software","cite":"U.S. EPA, Benchmark Dose Software (BMDS) 3.x User Guide: Continuous Endpoints / Results Output / Model Recommendations, https://usepa.github.io/bmds-user-guide/"},
 {"type":"software","cite":"fastbmdR 1.0.1 (J. Ewald), github.com/jessica-ewald/fastbmdR（交叉核对；不是 golden 真值）"},
 {"type":"paper","cite":"D. W. Crump, R. B. Howe, A review of methods for calculating statistical confidence limits in low dose extrapolation, in D. B. Clayson et al. (eds.), Toxicological Risk Assessment, 1985"},
 {"type":"paper","cite":"K. Akaike, Information theory and an extension of the maximum likelihood principle, 1973"}]
bmd_man=man("stats.doseresponse.bmd","Benchmark dose (BMD) analysis for continuous endpoints","连续终点的剂量-反应 / 基准剂量分析（领域算子；BMDS 连续模型 + fastbmdR 的 BMR 约定）：对 dose/n/mean/sd（或按剂量分组的个体 response）拟合 8 个 BMDS 连续模型（Lin、Poly2、Power、Hill、Exp2–Exp5，均用受限的单调形式），做 lack-of-fit χ² 检验、按全参数 AIC 选模型，按 BMR 定义求正 BMD，并用单侧 profile likelihood 求 BMDL/BMDU。缺省 BMR 为 std_dev（对照 SD 的 1 倍）；也支持 BMDS 的 relative / absolute / std_dev / point 与 fastbmdR 的 sample_mean / model_mean / control_quantile。AIC 不做舍入；参数在边界也计入 AIC（偏离 BMDS 报表的边界不计入，见 profile）。不收敛、无 BMD 根、区间无法定界都用显式 status / 警告 / 错误码，不用 9999/NA 哨兵。","analysis",["dose-response","benchmark-dose","bmd","bmds","toxicology","statistics"],
 ["连续终点；剂量非负、严格递增、首组 dose=0；至少 3 组","每组给 n/mean/sd（n≥1；n=1 时 sd=0），或 response 个体观测；至少一组 n≥2 且 sd>0（组内方差 > 0）","模型为受限单调形式：Exp 按 BMDS 限制；Power/Hill 的幂 n ≥ 1 且 ≤18（Hill 的 k ∈ (0,5]）；Poly2 的 β₁、β₂ 同号；Lin 斜率随方向","BMR 与方向回显；BMDL/BMDU 是单侧置信水平（缺省 95%）profile likelihood 界"],
 ["二分类 / 嵌套 / 多肿瘤终点（本算子只做连续终点）","lognormal 或非常数方差模型","hybrid-extra/added risk BMR、Bayesian 模型平均、BMDS 的 Model Averaging","全局最优保证（非线性最小二乘只保证局部最优；多初值取 SSE 最小）","多个同时发生的终点（一次一个数据集）"],
 "对每组（n, mean, sd）做正态等方差 MLE：均值模型参数由共享 LM 内核（kernels::lsq，Marquardt 列缩放、有界投影）最小化 Σ n_i(m_i − f(d_i))²；σ² = (组内平方和 + Σ n_i(m_i − f_i)²)/N；LL = −N/2·(ln 2π + ln σ² + 1)，AIC = −2LL + 2(p_mean + 1)（计全部均值参数和 1 个方差参数，不因边界剔除）。LOF：χ² = 2(LL_饱和均值等方差 − LL_拟合)，df = G − p_mean，p = Q_χ²(df, χ²)；df≤0 时 p 为 null。选模：收敛、LOF p > lof_threshold 且有正 BMD 的模型中取最小 AIC（同 AIC 取均值参数少者，再按 Lin/Poly2/Power/Hill/Exp2/Exp3/Exp4/Exp5）。BMD：受限单调模型在 adverse direction 上首次达到 BMR 的正根；BMR 目标按定义从拟合模型 / 对照观测 / 残差 SD 计算。BMDL/BMDU：在固定 b 下按 BMD-2 的候选参数目标方程 m_θ(b) = T(θ) 消去一个参数（relative：加性消 g、Exp2/Exp3 消 b、Exp4/Exp5 消 c；absolute/std_dev/model_mean：加性消斜率/幅度、Exp 消 a；point/control_quantile/sample_mean：消 g 或 a），对其余参数在收紧后的边界内做有界 LM（Lin 与 Exp2 relative 用闭式 OLS），得到 profile LL(b)；解 2(LL_max − LL_profile(b)) = z_c²（单侧置信水平 c，z_c = Φ⁻¹(c)），下根为 BMDL、上根为 BMDU；无上根时 bmdu=null 并给警告。失败模型逐个标 failed/not_applicable 并给 W.DOMAIN.MODEL_FAILED；无可用模型报 E.DOMAIN.NO_ADEQUATE_MODEL；选中模型无正根报 E.DOMAIN.BMD_NOT_FOUND。",
 R_BMD,"kernels::bmd (restricted BMDS models + lsq kernel + bracket + dist)","T2",{"max_groups":60,"max_observations":100000,"max_iterations":400},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.SHAPE","E.VALIDATION.RANGE","E.VALIDATION.NON_FINITE","E.VALIDATION.OPTION_CONFLICT","E.DOMAIN.INSUFFICIENT_DATA","E.DOMAIN.NO_ADEQUATE_MODEL","E.DOMAIN.BMD_NOT_FOUND","E.NUMERICAL.NO_CONVERGENCE","E.RESOURCE.INPUT_TOO_LARGE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],
 ["W.DOMAIN.MODEL_FAILED","W.DOMAIN.BMD_NOT_FOUND","W.DOMAIN.BMDL_NOT_BRACKETED","W.DOMAIN.BMD_OUTSIDE_DOSE_RANGE","W.DOMAIN.PARAMETER_ON_BOUND"],
 sparse={},ver=V53,backend=BACK_NUM("bmd::fit_model + profile_interval (kernels::bmd + kernels::lsq)"))
BMD_MODELS=["Lin","Poly2","Power","Hill","Exp2","Exp3","Exp4","Exp5"]
BMD_BMRS=["relative","absolute","std_dev","point","sample_mean","model_mean","control_quantile"]
BMD_NUM={"type":"number"}
BMD_NULLNUM={"type":["number","null"]}
BMD_NULLINT={"type":["integer","null"]}
BMD_NULLSTR={"type":["string","null"]}
bmd_in=ins("stats.doseresponse.bmd",{
 "dose":{"type":"array","items":BMD_NUM,"minItems":3,"maxItems":60,"x-aeoi-provenance":"supplied"},
 "response":{"type":"array","items":{"type":"array","items":BMD_NUM,"minItems":1},"minItems":3,"maxItems":60,"description":"按剂量分组的个体观测；与 n/mean/sd 二选一"},
 "n":{"type":"array","items":{"type":"integer","minimum":1},"minItems":3,"maxItems":60,"description":"每组样本量（与 mean、sd 一起给；或改用 response）"},
 "mean":{"type":"array","items":BMD_NUM,"minItems":3,"maxItems":60,"description":"每组的样本均值"},
 "sd":{"type":"array","items":{"type":"number","minimum":0},"minItems":3,"maxItems":60,"description":"每组的样本标准差（n=1 时必须为 0）"},
 "bmr":{"type":"object","additionalProperties":False,"properties":{"type":{"enum":BMD_BMRS,"description":"BMR 类型；缺省 std_dev"},"value":{"type":"number","description":"BMRF / 目标响应 / 标准差倍数；缺省：relative 0.1，std_dev/sample_mean/model_mean/control_quantile 1.0；absolute/point 必填"}},"description":"基准反应定义；缺省 {type: std_dev, value: 1.0}"},
 "direction":{"enum":["auto","increasing","decreasing"],"default":"auto","x-aeoi-provenance":"convention","description":"adverse direction；auto 用 n 加权线性回归斜率符号"},
 "models":{"type":"array","items":{"enum":BMD_MODELS},"minItems":1,"maxItems":8,"uniqueItems":True,"default":BMD_MODELS,"description":"候选模型；缺省全部 8 个"},
 "lof_threshold":{"type":"number","minimum":0,"exclusiveMaximum":1,"default":0.1,"x-aeoi-provenance":"convention","description":"lack-of-fit 门限：只有 p > 该值的模型可入选（缺省 0.1，同 EPA 常用值）"},
 "confidence_level":{"type":"number","exclusiveMinimum":0.5,"exclusiveMaximum":1,"default":0.95,"x-aeoi-provenance":"convention","description":"BMDL/BMDU 的单侧置信水平（缺省 0.95；对应 90% 双侧区间）"},
},["dose"],{"anyOf":[{"required":["response"]},{"required":["n","mean","sd"]}],"x-aeoi-shape-constraints":["dose 严格递增、dose[0] = 0","n/mean/sd 与 dose 等长；response 组数与 dose 等长"]},ver=V53)
bmd_model_item={"type":"object","additionalProperties":False,"required":["name","status"],"properties":{
 "name":{"enum":BMD_MODELS},"status":{"enum":["fitted","no_bmd","failed","not_applicable"]},"reason":BMD_NULLSTR,
 "parameters":{"type":"object","additionalProperties":BMD_NUM},"n_parameters":BMD_NULLINT,"aic_parameters":BMD_NULLINT,
 "sse":BMD_NULLNUM,"sigma2":BMD_NULLNUM,"log_likelihood":BMD_NULLNUM,"aic":BMD_NULLNUM,
 "lof_chi2":BMD_NULLNUM,"lof_df":BMD_NULLINT,"lof_pvalue":BMD_NULLNUM,"lof_pass":{"type":"boolean"},
 "on_bound":{"type":"array","items":{"type":"string"}},"iterations":BMD_NULLINT,
 "bmr_target":BMD_NULLNUM,"bmd":BMD_NULLNUM,"bmdl":BMD_NULLNUM,"bmdu":BMD_NULLNUM}}
bmd_out=outs("stats.doseresponse.bmd",{
 "direction":{"enum":["increasing","decreasing"]},
 "direction_source":{"enum":["auto","supplied"]},
 "bmr":{"type":"object","additionalProperties":False,"required":["type","value","definition","direction","base","target","model_control","observed_control_mean","sd_source","sd_used","residual_sd","quantile_probability"],"properties":{
   "type":{"enum":BMD_BMRS},"value":BMD_NUM,"definition":{"type":"string"},"direction":{"enum":["increasing","decreasing"]},
   "base":BMD_NUM,"target":BMD_NUM,"model_control":BMD_NUM,"observed_control_mean":BMD_NUM,
   "sd_source":BMD_NULLSTR,"sd_used":BMD_NULLNUM,"residual_sd":BMD_NULLNUM,"quantile_probability":BMD_NULLNUM}},
 "models":{"type":"array","items":bmd_model_item,"minItems":1,"maxItems":8},
 "selected_model":{"enum":BMD_MODELS},
 "selection":{"type":"object","additionalProperties":False,"required":["criterion","lof_threshold","eligible_models","aic_counts_all_parameters","aic_parameters_definition","tie_break"],"properties":{
   "criterion":{"type":"string"},"lof_threshold":BMD_NUM,"eligible_models":{"type":"array","items":{"enum":BMD_MODELS}},
   "aic_counts_all_parameters":{"const":True},"aic_parameters_definition":{"type":"string"},"tie_break":{"type":"string"}}},
 "bmd":BMD_NUM,"bmdl":BMD_NULLNUM,"bmdu":BMD_NULLNUM,
 "bmd_within_observed_range":{"type":"boolean"},
 "confidence_level":BMD_NUM,
 "bmdl_bmdu_definition":{"type":"string"},
 "profile":{"type":"object","additionalProperties":False,"required":["ll_max","z_c","chi2_threshold","ll_threshold","bmdl_at_zero","bmdu_bracketed"],"properties":{
   "ll_max":BMD_NUM,"z_c":BMD_NUM,"chi2_threshold":BMD_NUM,"ll_threshold":BMD_NUM,"bmdl_at_zero":{"type":"boolean"},"bmdu_bracketed":{"type":"boolean"}}},
},["direction","direction_source","bmr","models","selected_model","selection","bmd","bmdl","bmdu","bmd_within_observed_range","confidence_level","bmdl_bmdu_definition","profile"],ver=V53)
B3.update({"stats.doseresponse.bmd":(bmd_man,bmd_in,bmd_out)})
DESC.update({"stats.doseresponse.bmd":{
 "dose":"剂量（非负、严格递增、dose[0] = 0）；按剂量组给出",
 "response":"按剂量分组的个体观测数组；二选一：response 或 n/mean/sd",
 "n":"每组样本量（正整数；与 mean、sd 一起给）",
 "mean":"每组样本均值（与 n、sd 一起给）",
 "sd":"每组样本标准差（n=1 时必须 0；至少一组 n≥2 且 sd>0）",
 "bmr":"{type, value}：relative / absolute / std_dev / point（BMDS）或 sample_mean / model_mean / control_quantile（fastbmdR）；缺省 {type: std_dev, value: 1.0}",
 "direction":"auto / increasing / decreasing：不良效应方向；auto 用 n 加权线性回归的斜率符号",
 "models":"候选模型数组，缺省全部 8 个；受限单调形式",
 "lof_threshold":"lack-of-fit p 值门限（缺省 0.1）；只有 p > 该值的模型可入选",
 "confidence_level":"BMDL/BMDU 的单侧置信水平（缺省 0.95）"}})

# 10.98: 2-D scattered interpolation
GD="interp.scattered.griddata"
gd_man=man(GD,"2-D scattered interpolation","二维散点插值 griddata。给定互异散点 (x,y) 和值 v，在成对的查询坐标 (xq,yq) 上做分片线性插值或最近邻插值。","analysis",["interpolation","griddata","Delaunay","nearest"],
 ["x、y、v 等长，xq、yq 等长","linear 至少三个不共线点"],["三维散点","自然邻域与三次插值"],
 "按坐标字典序增量构造 Delaunay 网，精确整数谓词，重心坐标插值；nearest 比较精确距离平方，同距取最小输入下标。",
 [{"type":"paper","cite":"D. F. Watson, Computing the n-dimensional Delaunay tessellation with application to Voronoi polytopes, Computer Journal 24 (1981)"}],
 "kernels::delaunay","T1",{"max_points":512,"max_queries":4096},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.GRID","E.VALIDATION.SHAPE","E.RESOURCE.TIMEOUT","E.INTERNAL.PANIC"],[],sparse={},ver=V53,backend=BACK_NUM("kernels::delaunay"))
gd_names=["x","y","v","xq","yq"]
gd_props={k:{"type":"array","items":{"type":"number"},"minItems":1,"maxItems":4096 if k.endswith("q") else 512,"x-aeoi-provenance":"supplied"} for k in gd_names}
gd_method={"type":"string","enum":["linear","nearest"]}
gd_in=ins(GD,dict(gd_props,method=dict(gd_method,default="linear",**{"x-aeoi-provenance":"convention"})),gd_names,ver=V53)
gd_out=outs(GD,{"vq":{"type":"array","items":{"type":["number","null"]}},"method":gd_method,"outside_count":{"type":"integer","minimum":0}},["vq","method","outside_count"],ver=V53)
B3[GD]=(gd_man,gd_in,gd_out)
DESC[GD]=dict(zip(gd_names+["method"],["散点横坐标","散点纵坐标","各散点的值","查询横坐标","查询纵坐标","linear（缺省，凸包外 null）或 nearest（同距取输入最早者）"]))
# 10.100: scalar parabolic PDE, method of lines.
PDE="pde.parabolic.pdepe"
pde=man(PDE,"One-dimensional parabolic PDE","求解一维标量抛物型方程 c u_t = (x^m f)_x / x^m + s。给定空间及输出时间网格、初值和两端边界，返回按时间和空间排列的解。","analysis",["pde","pdepe","diffusion"],
 ["x 与 t 严格递增","c>0，通量对 ux 单调递增","定值边界与初值相容，径向原点对称"],
 ["耦合方程组、椭圆约束、移动网格","自动控制空间离散误差"],
 "节点中心有限体积，面通量用相邻均值及割线，积分几何权重。空间离散后调用共享 NDF/BDF 内核，表达式前向自动微分。时间容差缩小十倍重解，再二分空间网格比较共有节点。",
 [{"type":"textbook","cite":"R. J. LeVeque, Finite Volume Methods for Hyperbolic Problems, Cambridge University Press, 2002, Ch. 17"},
  {"type":"paper","cite":"L. F. Shampine, M. W. Reichelt, The MATLAB ODE Suite, SIAM J. Sci. Comput. 18, 1997","doi":"10.1137/S1064827594276424"}],
 "parabolic::Mesh + stiff::bdf","T4",{"space_consistency_tol":1e-3,"max_steps":20000,"max_nodes":101,"max_times":501,"tolerance_consistency_factor":100},
 ["E.VALIDATION.SCHEMA","E.VALIDATION.EXPRESSION","E.VALIDATION.RANGE","E.VALIDATION.GRID","E.DOMAIN.NON_PARABOLIC","E.NUMERICAL.NON_FINITE_EVALUATION","E.NUMERICAL.STEP_SIZE_TOO_SMALL","E.RESOURCE.COMPUTE_LIMIT"],
 ["W.NUMERICAL.SPATIAL_RESOLUTION"],sparse={},ver=V53,backend=BACK_NUM("kernels::parabolic + stiff::bdf"))
pde_num={"type":"number"}
pde_expr={"type":"string","minLength":1,"maxLength":10000}
pde_bc={"type":"object","additionalProperties":False,"properties":{"kind":{"type":"string","enum":["value","flux"]},"expr":pde_expr},"required":["kind","expr"]}
pde_x={"type":"array","items":pde_num,"minItems":3,"maxItems":101}
pde_t={"type":"array","items":pde_num,"minItems":2,"maxItems":501}
pde_in=ins(PDE,{"x":pde_x,"t":pde_t,"m":{"type":"integer","minimum":0,"maximum":2,"default":0},
 "c":pde_expr,"f":pde_expr,"s":pde_expr,"initial":pde_expr,"left":pde_bc,"right":pde_bc,
 "params":{"type":"object","additionalProperties":pde_num},
 "rtol":{"type":"number","minimum":1e-12,"maximum":0.1,"default":1e-6},
 "atol":{"type":"number","exclusiveMinimum":0,"default":1e-9}},
 ["x","t","c","f","s","initial","left","right"],ver=V53)
pde_fields={"x":pde_x,"t":pde_t,"m":{"type":"integer"},"u":dict(M,description="按行排列 [nt,nx]"),
 "method":{"const":"finite_volume_bdf"},"space_error_estimate":{"type":"number","minimum":0},"time_error_estimate":pde_num,"n_steps":{"type":"integer"},"rtol":pde_num,"atol":pde_num}
B3[PDE]=(pde,pde_in,outs(PDE,pde_fields,list(pde_fields),ver=V53))
pde_side="{kind,expr}，value 指定 u(x,t)，flux 指定沿正 x 方向的 f(x,t,u)；expr 是表达式字符串"
DESC[PDE]={"x":"严格递增空间网格（3–101 个节点）","t":"严格递增时间网格（2–501 个时刻），首项为初始时刻",
 "m":"几何指数，平面 0、圆柱 1、球 2。径向原点左端指定 flux 且 expr 为 0",
 "initial":"初始解的表达式，变量 x","params":"表达式参数名到实数的映射",
 "left":"左端边界"+pde_side,"right":"右端边界"+pde_side,
 "c":"正容量表达式 c(x,t,u,ux)","f":"通量表达式 f(x,t,u,ux)，ux 表示空间一阶导数","s":"源项表达式 s(x,t,u,ux)",
 "rtol":"时间局部相对容差","atol":"时间局部绝对容差"}

ALL_OPS={"control.lti.bode":(bode,bode_in,bode_out),"control.lti.step":(step,step_in,step_out),"control.design.lqr":(lqr,lqr_in,lqr_out)}|B2|B3
for op,props in DESC.items():
    for (m_,i_,o_) in [ALL_OPS[op]]:
        for k,d in props.items():
            assert k in i_["properties"], (op,k)
            old=i_["properties"][k].get("description")
            if old and old!=d: print(f"  {op}.{k}: description {old!r} → DESC")
            i_["properties"][k]=dict(json.loads(json.dumps(i_["properties"][k])),description=d)  # copy: property dicts are shared
# ---- result receipts (spec 4.3, v0.3.3): static part of every receipt. postconditions = trust.checks keys that
# MUST be true for a "verified" claim (E-11); diagnostic/property checks (e.g. *_symmetric before symmetrization,
# asymptotically_stable) are deliberately not post-conditions. enforced_by: validation | error:<code> |
# warning:<code> | check:<key> | caller (not checked by the operator).
A=lambda i,st,by:{"id":i,"statement":st,"enforced_by":by}
LTI_A=[A("lti_model","输入系统准确描述被研究对象（单位、符号、row-major 录入）","caller"),A("proper","系统为 proper（deg num ≤ deg den）","error:E.DOMAIN.IMPROPER_SYSTEM"),A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE")]
RECEIPT={
 "control.lti.bode":{"method_id":"aeoi:bode:horner-or-complex-lu","assumptions":LTI_A+[A("grid","频率网格与单位为调用方所需（rad/s 或 Hz）","caller"),A("no_pole_on_grid","频点不落在极点上","warning:W.NUMERICAL.NEAR_POLE")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["all_finite","frequencies_strictly_increasing"]},
 "control.lti.step":{"method_id":"aeoi:step:zoh-expm-pade13-recursion","assumptions":LTI_A+[A("zoh_exact","阶跃输入在 ZOH 下无离散化误差（只有 expm 与递推舍入）","validation"),A("grid","时间网格足以分辨动态","warning:W.ACCURACY.GRID_TOO_COARSE")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["all_finite"]},
 "control.lti.impulse":{"method_id":"aeoi:impulse:zoh-expm-pade13-recursion","assumptions":LTI_A+[A("convention","python-control 冲激约定（连续 x0 = B、忽略 D；离散按 discrete_scaling）","validation"),A("grid","时间网格足以分辨动态","warning:W.ACCURACY.GRID_TOO_COARSE")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["all_finite"]},
 "control.design.lqr":{"method_id":"aeoi:lqr:sign-function+kform-newton-kleinman-dot2","assumptions":[A("weights","Q 对称半正定、R 对称正定、[[Q,N],[Nᵀ,R]] ⪰ 0","error:E.DOMAIN.WEIGHT_NOT_PSD"),A("R_pd","R 正定","error:E.DOMAIN.R_NOT_POSITIVE_DEFINITE"),A("stabilizable","(A,B) 可镇定","error:E.DOMAIN.NOT_STABILIZABLE"),A("no_imag_axis_unobservable","(Q̄,Ā) 在虚轴上没有不可观模态","error:E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG"),A("model","A、B、Q、R、N 准确描述设计问题（单位一致、row-major）","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["S_psd","closed_loop_stable","residual_small"]},
 "control.design.dlqr":{"method_id":"aeoi:dlqr:sda+newton-hewer","assumptions":[A("weights","Q 对称半正定、R 对称正定","error:E.DOMAIN.WEIGHT_NOT_PSD"),A("stabilizable","(A,B) 可镇定","error:E.DOMAIN.NOT_STABILIZABLE"),A("no_unit_circle_unobservable","单位圆上没有不被 Q 观测的模态","error:E.DOMAIN.SYMPLECTIC_UNIT_CIRCLE_EIG"),A("model","离散模型 x[k+1] = A x[k] + B u[k] 与采样周期由调用方保证","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["S_psd","closed_loop_stable","residual_small"]},
 "control.math.lyap":{"method_id":"aeoi:lyap:complex-schur-bartels-stewart+dot2-refinement","assumptions":[A("nonsingular","方程非奇异（连续 λᵢ + λ̄ⱼ ≠ 0，离散 λᵢλ̄ⱼ ≠ 1）","error:E.DOMAIN.LYAP_SINGULAR"),A("convention","方程约定 A X + X Aᵀ + Q = 0 / A X Aᵀ − X + Q = 0（不是 Aᵀ X + X A）","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["residual_small"]},  # v0.4.34 E-11b
 "control.lti.convert":{"method_id":"aeoi:convert:canonical-realization+companion-roots","assumptions":LTI_A+[A("nonminimal","不做零极点对消（MIMO 结果为非最小实现）","warning:W.DOMAIN.NONMINIMAL_REALIZATION")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["response_consistent"]},
 "control.lti.poles_zeros":{"method_id":"aeoi:poles-zeros:balanced-qr+emami-naeini-van-dooren","assumptions":LTI_A+[A("nondegenerate","系统满法秩（零点有定义）","error:E.DOMAIN.DEGENERATE_SYSTEM")],
   "exactness":{"class":"approximate","bound_kind":"none"},"postconditions":[]},
 "control.analysis.ctrb_obsv":{"method_id":"aeoi:ctrb-obsv:krylov-svd-rank+pbh+bartels-stewart-gramian","assumptions":LTI_A+[A("rank_threshold","数值秩阈值 max(n,m)·u·σ₁ 有意义（不在阈值附近）","warning:W.NUMERICAL.RANK_AMBIGUOUS")],
   "exactness":{"class":"approximate","bound_kind":"none"},"postconditions":["pbh_agrees_ctrb","pbh_agrees_obsv"]},
 "control.analysis.margin":{"method_id":"aeoi:margin:crossing-polynomial-roots+secant","assumptions":LTI_A+[A("siso","开环 SISO、单位负反馈","error:E.DOMAIN.MIMO_NOT_SUPPORTED"),A("no_delay","没有时滞","caller")],
   "exactness":{"class":"approximate","bound_kind":"none"},"postconditions":["grid_audit_clean"]},
 "control.lti.c2d":{"method_id":"aeoi:c2d:expm-pade13-or-tustin-lu","assumptions":[A("ts_from_user","采样周期 ts 来自用户（不是假设值）","caller"),A("continuous","输入为连续系统","error:E.DOMAIN.NOT_CONTINUOUS"),A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["pole_mapping_consistent"]},
 "control.design.place":{"method_id":"aeoi:place:knv0-complex","assumptions":[A("controllable","(A,B) 可控","error:E.DOMAIN.NOT_CONTROLLABLE"),A("multiplicity","期望极点重数 ≤ rank(B)","error:E.DOMAIN.POLE_MULTIPLICITY"),A("nonunique","多输入时 K 不唯一：结果是满足极点配置的一个 K","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["poles_placed","conjugate_closed"]},
 "control.lti.series":{"method_id":"aeoi:series:polynomial-or-block","assumptions":[A("lti_model","输入系统准确描述被研究对象","caller"),A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("improper","相对阶 ≤ 8 的 improper tf 可作为操作数；ss 输出仍拒绝","error:E.DOMAIN.IMPROPER_SYSTEM"),A("same_ts","两个系统采样周期相同","error:E.DOMAIN.SAMPLE_TIME_MISMATCH"),A("dims","sys1 的输出数 = sys2 的输入数","error:E.VALIDATION.SHAPE"),A("no_cancel","不做零极点对消","caller"),A("lineage","lineage 若给出，由调用方保证它指向这些操作数；算子不核验","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["response_consistent","sample_times_equal","all_finite"]},
 "control.lti.parallel":{"method_id":"aeoi:parallel:polynomial-or-block","assumptions":[A("lti_model","输入系统准确描述被研究对象","caller"),A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("improper","相对阶 ≤ 8 的 improper tf 可作为操作数；ss 输出仍拒绝","error:E.DOMAIN.IMPROPER_SYSTEM"),A("same_ts","两个系统采样周期相同","error:E.DOMAIN.SAMPLE_TIME_MISMATCH"),A("dims","输入数与输出数都相同","error:E.VALIDATION.SHAPE"),A("no_cancel","不做零极点对消","caller"),A("lineage","lineage 只回显，不核验","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["response_consistent","sample_times_equal","all_finite"]},
 "control.lti.feedback":{"method_id":"aeoi:feedback:polynomial-or-block","assumptions":[A("lti_model","输入系统准确描述被研究对象","caller"),A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("improper","相对阶 ≤ 8 的 improper tf 可作为操作数；ss 输出仍拒绝","error:E.DOMAIN.IMPROPER_SYSTEM"),A("same_ts","两个系统采样周期相同","error:E.DOMAIN.SAMPLE_TIME_MISMATCH"),A("dims","反馈维度匹配","error:E.VALIDATION.SHAPE"),A("sign","sign 为 -1 或 +1，默认 -1","validation"),A("well_posed","代数环可逆","error:E.DOMAIN.ALGEBRAIC_LOOP"),A("lineage","lineage 只回显，不核验","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["response_consistent","sample_times_equal","all_finite"]},
 "control.design.pid":{"method_id":"aeoi:pid:closed-form","assumptions":[A("gains","Kp 以及用到的 Ki/Kd/Ti/Td/Tf 由调用方给定；0 表示该项不出现，不是猜测的物理增益","caller"),A("form","parallel 与 standard 的参数不混用","error:E.VALIDATION.OPTION_CONFLICT"),A("no_tune","本算子不自动整定增益","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["formula_matches","all_finite"]},
 "control.lti.stepinfo":{"method_id":"aeoi:stepinfo:zoh-grid-metrics","assumptions":LTI_A+[A("grid_definition","时间指标是网格点，不插值；量化误差 ≤ dt","validation"),A("thresholds","阈值用请求里的值；省略则是规范默认 10–90% 与 2%","validation"),A("steady","稳态取 DC 增益，不取最后采样","validation")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["samples_finite","settling_matches_definition"]},
 "control.lti.pade":{"method_id":"aeoi:pade:golub-van-loan-11.3.1","assumptions":[A("delay","delay 由调用方给出，不是假设值","caller"),A("order","阶次由调用方给出，不是假设值","caller"),A("diagonal","只做 [N/N] 对角近似","validation"),A("approximation","结果逼近 e^{-θs}，逼近误差在 approximation，不在系数舍入界里","validation")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["taylor_matched","dc_is_one","all_finite"]},
}
RECEIPT["ode.ivp.solve"]={"method_id":"aeoi:ode:adaptive","assumptions":[A("model","states、rhs、params、initial 准确描述要解的方程","caller"),A("expressions","每个 rhs 是合法的 AEOI 表达式，只引用已声明的名字（3.15）","error:E.VALIDATION.EXPRESSION"),A("smooth_nonstiff","f 在积分区间上足够光滑，显式 RK 要求问题非刚性","warning:W.NUMERICAL.STIFF_PROBLEM"),A("finite_rhs","f 在解经过的点上有限","error:E.NUMERICAL.NON_FINITE_EVALUATION"),A("tolerance_is_local","rtol/atol 控制每步的局部误差；全局误差可能更大，由重解估计","validation")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["all_finite","tolerance_consistent"]}
RECEIPT["signal.spectral.fft"]={"method_id":"aeoi:fft:kernels-mixed-radix","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("uniform_sampling","x 是均匀采样序列；频率轴按 sample_rate_hz（或 cycles/sample）解释","caller"),A("conventions","符号、归一化、单双边、频率轴顺序按请求或规范默认","validation"),A("periodic_extension","DFT 把 x 视为周期 n 的序列；截断或补零改变频谱（泄漏），不是误差","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["parseval","dft_spot_check","all_finite"]}
RECEIPT["linalg.system.solve"]={"method_id":"aeoi:linsolve:lu-refine-or-householder-qr","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("not_underdetermined","m ≥ n","error:E.DOMAIN.UNDERDETERMINED"),A("full_rank","A 列满秩（方阵非奇异）","error:E.NUMERICAL.SINGULAR"),A("conditioning","κ·u ≪ 1，否则解没有有效数字（前向误差 ≈ κ·η）","warning:W.NUMERICAL.ILL_CONDITIONED"),A("row_major","A 按 row-major 录入","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["backward_stable","all_finite"]}
RECEIPT["calculus.quadrature.integral"]={"method_id":"aeoi:integral:adaptive-gauss-kronrod-7-15","assumptions":[A("expression","被积函数是合法的 3.15 表达式","error:E.VALIDATION.EXPRESSION"),A("integrable","积分收敛（可积，无内部不可积奇点）","error:E.NUMERICAL.NO_CONVERGENCE"),A("finite_values","被积函数在求值点上有限","error:E.NUMERICAL.NON_FINITE_EVALUATION"),A("error_estimate_heuristic","误差估计是启发式的；可能漏掉区间里窄的尖峰","check:refinement_consistent")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["tolerance_met","refinement_consistent","all_finite"]}
RECEIPT["linalg.matrix.inv"]={"method_id":"aeoi:inv:lu-refine","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("square","A 为方阵","error:E.VALIDATION.SHAPE"),A("nonsingular","A 非奇异","error:E.NUMERICAL.SINGULAR"),A("conditioning","κ·u ≪ 1，否则 X 没有有效数字（前向误差 ≈ κ·η）","warning:W.NUMERICAL.ILL_CONDITIONED"),A("row_major","A 按 row-major 录入","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["backward_stable","forward_error_below_one","all_finite"]}
RECEIPT["linalg.matrix.det"]={"method_id":"aeoi:det:lu-scaled-product","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("square","A 为方阵","error:E.VALIDATION.SHAPE"),A("significant","误差估计 < 1（det 与 0 可区分）","check:significant"),A("estimate_heuristic","误差估计是一阶的启发式界，用的 ‖A⁻¹‖₁ 是估计（下界）","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["significant"]}
RECEIPT["linalg.subspace.rank"]={"method_id":"aeoi:rank:jacobi-svd","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("rank_threshold","秩取决于阈值 tol；缺省阈值只区分舍入噪声，数据本身的噪声水平要由调用方给出","caller"),A("separated","阈值附近没有奇异值","warning:W.NUMERICAL.RANK_AMBIGUOUS")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["svd_reconstructs","rank_well_separated"]}
RECEIPT["linalg.subspace.basis"]={"method_id":"aeoi:basis:jacobi-svd","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("rank_threshold","秩取决于阈值 tol；缺省阈值只区分舍入噪声，数据本身的噪声水平要由调用方给出","caller"),A("separated","阈值附近没有奇异值","warning:W.NUMERICAL.RANK_AMBIGUOUS"),A("non_unique","基不唯一：只有张成的子空间有意义","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["svd_reconstructs","rank_well_separated","orthonormal","null_residual"]}

RECEIPT["linalg.func.expm"]={"method_id":"aeoi:expm:scaling-squaring-pade13","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("square","A 为方阵","error:E.VALIDATION.SHAPE"),A("no_overflow","exp(A) 可用 f64 表示","error:E.NUMERICAL.OVERFLOW"),A("commutes","数值结果与 A 交换（残差 ≤ 1e-8）","check:residual_small")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["residual_small","all_finite"]}
RECEIPT["linalg.decomp.schur"]={"method_id":"aeoi:schur:francis-dlanv2-rsf2csf","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("square","A 为方阵","error:E.VALIDATION.SHAPE"),A("converges","Francis QR 在迭代预算内收敛","error:E.NUMERICAL.NO_CONVERGENCE")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["reconstructs","orthogonal","unitary","all_finite","quasi_triangular"]}
RECEIPT["linalg.system.lstsq"]={"method_id":"aeoi:lstsq:jacobi-svd-minnorm","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("shape","B 的行数等于 A 的行数","error:E.VALIDATION.SHAPE"),A("rank_threshold","秩取决于阈值 tol；缺省阈值只区分舍入噪声，数据本身的噪声水平要由调用方给出","caller"),A("separated","阈值附近没有奇异值","warning:W.NUMERICAL.RANK_AMBIGUOUS")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["svd_reconstructs","rank_well_separated","residual_small","min_norm"]}
RECEIPT["linalg.matrix.pinv"]={"method_id":"aeoi:pinv:jacobi-svd","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("rank_threshold","秩取决于阈值 tol；缺省阈值只区分舍入噪声，数据本身的噪声水平要由调用方给出","caller"),A("separated","阈值附近没有奇异值","warning:W.NUMERICAL.RANK_AMBIGUOUS")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["svd_reconstructs","rank_well_separated","penrose"]}
RECEIPT["linalg.matrix.norm"]={"method_id":"aeoi:norm:compensated-or-svd","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("representable","范数不超出 f64 范围","error:E.NUMERICAL.NON_FINITE_EVALUATION")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["decomposition_checked","all_finite"]}
RECEIPT["linalg.matrix.cond"]={"method_id":"aeoi:cond:svd-or-lu-inverse","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("accuracy","cond 很大时（接近 1/u）只有量级有意义","warning:W.NUMERICAL.ILL_CONDITIONED")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["decomposition_checked"]}
RECEIPT["linalg.decomp.lu"]={"method_id":"aeoi:lu:partial-pivoting","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("square","A 为方阵","error:E.VALIDATION.SHAPE"),A("growth","部分选主元的增长因子不大（否则分解不是后向稳定的）","check:reconstructs")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["reconstructs","all_finite"]}
RECEIPT["linalg.decomp.qr"]={"method_id":"aeoi:qr:householder-signfix","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("unique","满列秩时分解唯一；秩亏时 Q 的部分列与 R 不唯一","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["reconstructs","orthonormal","all_finite"]}
RECEIPT["linalg.decomp.chol"]={"method_id":"aeoi:chol:column","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("symmetric","A 对称（舍入以内）","error:E.VALIDATION.NOT_SYMMETRIC"),A("positive_definite","A 正定","error:E.DOMAIN.NOT_POSITIVE_DEFINITE")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["reconstructs","all_finite"]}
RECEIPT["optim.quadratic.quadprog"]={"method_id":"aeoi:quadprog:active-set","assumptions":[A("finite","所有数据有限","error:E.VALIDATION.NON_FINITE"),A("convex","H 正定（严格凸）","error:E.DOMAIN.NOT_POSITIVE_DEFINITE"),A("feasible","约束有可行解","error:E.DOMAIN.INFEASIBLE"),A("global","H 正定时最优解唯一且是全局最优","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["kkt","all_finite"]}
RECEIPT["optim.scalar.fminbnd"]={"method_id":"aeoi:fminbnd:brent","assumptions":[A("expression","f 是合法的 3.15 表达式","error:E.VALIDATION.EXPRESSION"),A("continuous","f 在区间上连续","caller"),A("local_only","结果只是局部极小；全局性只在 101 个探测点上抽查","check:grid_probe"),A("tolerance","x 只精确到 tol_x（缺省 1e-4）","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["probe_local_minimum","grid_probe","all_finite"]}
RECEIPT["signal.filter.filtfilt"]={"method_id":"aeoi:filtfilt:matlab-odd","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("length","信号长于延拓长度","error:E.VALIDATION.SHAPE"),A("steady_state","滤波器在 z = 1 有稳态（Σa ≠ 0）","error:E.DOMAIN.NO_STEADY_STATE"),A("stable","滤波器稳定（极点在单位圆内）","warning:W.DOMAIN.UNSTABLE_SYSTEM"),A("edges","两端的输出取决于延拓方式（MATLAB 的奇对称延拓）","caller")],
   "exactness":{"class":"approximate","bound_kind":"none"},"postconditions":["difference_equation","all_finite"]}
RECEIPT["signal.design.freqz"]={"method_id":"aeoi:freqz:horner","assumptions":[A("finite","系数有限","error:E.VALIDATION.NON_FINITE"),A("no_pole","频点不落在极点上","error:E.NUMERICAL.POLE_ON_GRID"),A("accuracy","每点的相对误差界 ≤ 1e-6","warning:W.NUMERICAL.NEAR_POLE")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["all_finite"]}
RECEIPT["fit.poly.polyval"]={"method_id":"aeoi:polyval:compensated-horner","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("no_overflow","求值过程不溢出","error:E.NUMERICAL.NON_FINITE_EVALUATION"),A("no_underflow","误差界不考虑下溢（结果的量级在 1e-290 以上时成立）","caller"),A("coefficients_exact","误差界针对给定的 f64 系数；系数本身的误差经 condition 放大","caller")],
   "exactness":{"class":"approximate","bound_kind":"rigorous"},"postconditions":["horner_consistent"]}
RECEIPT["fit.poly.roots"]={"method_id":"aeoi:roots:companion-eig-newton-inclusion","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("nonzero","p 不是零多项式","error:E.DOMAIN.ZERO_POLYNOMIAL"),A("coefficients_exact","根与半径针对给定的 f64 系数；系数本身的误差另经根的条件数放大","caller"),A("clusters","簇内各根的位置不能单独确定","warning:W.ACCURACY.CLUSTERED_ROOTS")],
   "exactness":{"class":"approximate","bound_kind":"rigorous"},"postconditions":["backward_stable","radii_finite"]}
RECEIPT["calculus.quadrature.trapz"]={"method_id":"aeoi:trapz:compensated","assumptions":[A("spacing","采样位置（x 或 dx）由调用方显式给出","error:E.VALIDATION.OPTION_CONFLICT"),A("sampling","数据采样足以描述被积函数（梯形公式对数据精确，对真实函数的误差算子无法估计）","caller"),A("channels","y 每行一个通道","caller")],
   "exactness":{"class":"approximate","bound_kind":"none"},"postconditions":["all_finite"]}
RECEIPT["stats.describe.moments"]={"method_id":"aeoi:moments:compensated-neumaier-dot2","assumptions":[A("shape","x 为一维或二维实数组","error:E.VALIDATION.SHAPE"),A("nan_policy","缺省 includenan：NaN 会进入结果；要丢掉缺失值需显式给出 omitnan","caller"),A("normalization","缺省 sample（除以 n−1）；总体标准差需显式给出 population","caller"),A("iid","调用方把观测当作要描述的那组样本（算子不做推断）","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["moments_consistent","all_finite"]}
RECEIPT["stats.describe.quantile"]={"method_id":"aeoi:quantile:matlab-type5-hazen","assumptions":[A("shape","x 为一维或二维实数组","error:E.VALIDATION.SHAPE"),A("nan_policy","缺省 includenan：NaN 会进入结果；要丢掉缺失值需显式给出 omitnan","caller"),A("definition","分位数按 MATLAB 缺省（Hyndman–Fan type 5），与 numpy 缺省 type 7 在小样本上不同","validation"),A("one_query","probabilities 与 percentiles 至多给出一种","error:E.VALIDATION.OPTION_CONFLICT")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["median_is_quantile_half","all_finite"]}
RECEIPT["optim.lsq.lsqnonlin"]={"method_id":"aeoi:lsqnonlin:levenberg-marquardt-ad-jacobian","assumptions":[A("expression","残差是合法的 3.15 表达式","error:E.VALIDATION.EXPRESSION"),A("bounds","lb ≤ ub（允许固定变量 lb = ub）；无界时缺省 ±Inf；x0 越界时按 MATLAB 投影到 [lb, ub] 并发 W.VALIDATION.INITIAL_CLAMPED","error:E.DOMAIN.INFEASIBLE"),A("converges","从 x0 出发收敛到驻点（有界时为投影驻点）","error:E.NUMERICAL.NO_CONVERGENCE"),A("stationary","列缩放后的投影驻定残差 η_s ≤ 1e-8（E-11b）；D_j = ‖J_{:,j}‖₂（零列取 1）","check:residual_small"),A("which_min","x0 附近的那个驻点是用户要的（残差平方和可能有多个局部极小）","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["residual_small","feasible","all_finite"]}
RECEIPT["fit.nonlinear.lsqcurvefit"]={"method_id":"aeoi:lsqcurvefit:levenberg-marquardt-ad-jacobian","assumptions":[A("expression","模型是合法的 3.15 表达式","error:E.VALIDATION.EXPRESSION"),A("shape","xdata 与 ydata 长度相同","error:E.VALIDATION.SHAPE"),A("bounds","lb ≤ ub（允许固定参数）；p0 越界时按 MATLAB 投影到 [lb, ub] 并发 W.VALIDATION.INITIAL_CLAMPED","error:E.DOMAIN.INFEASIBLE"),A("converges","从 p0 出发收敛到驻点（有界时为投影驻点）","error:E.NUMERICAL.NO_CONVERGENCE"),A("stationary","列缩放后的投影驻定残差 η_s ≤ 1e-8（E-11b）；D_j = ‖J_{:,j}‖₂（零列取 1）","check:residual_small"),A("which_min","p0 附近的那个驻点是用户要的","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["residual_small","feasible","all_finite"]}
RECEIPT["optim.lsq.lsqlin"]={"method_id":"aeoi:lsqlin:equivalent-qp-active-set","assumptions":[A("finite","所有数据有限","error:E.VALIDATION.NON_FINITE"),A("full_rank","C 列满秩（H = 2CᵀC 正定）","error:E.DOMAIN.NOT_POSITIVE_DEFINITE"),A("feasible","约束有可行解","error:E.DOMAIN.INFEASIBLE"),A("global","H 正定时最优解唯一且是全局最优","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["kkt","residual_matches","all_finite"]}
RECEIPT["signal.design.fir1"]={"method_id":"aeoi:fir1:windowed-sinc","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("digital","只设计数字 FIR；截止频率低于 Nyquist","error:E.DOMAIN.ABOVE_NYQUIST"),A("type_i","奇数阶高通/带阻会把阶数加 1（MATLAB fir1 已写明的规则）","warning:W.VALIDATION.ORDER_INCREMENTED"),A("scale_nonzero","scale = true 时代表频率处 |H| ≠ 0","error:E.NUMERICAL.NO_CONVERGENCE")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["all_finite","linear_phase","passband_gain"]}
RECEIPT["signal.spectral.pwelch"]={"method_id":"aeoi:pwelch:welch-periodogram","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("uniform_sampling","x 是均匀采样序列；频率轴按 sample_rate_hz（或 cycles/sample）解释","caller"),A("no_detrend","本版本不对各段去趋势（与 scipy.welch 缺省不同）","validation"),A("nfft_at_least_segment","本版本要求 nfft ≥ 段长","error:E.VALIDATION.RANGE")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["all_finite","psd_nonnegative","power_matches"]}

RECEIPT["interp.grid.spline"]={"method_id":"aeoi:spline:pp-not-a-knot-clamped-pchip","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("strictly_increasing","x 严格递增","error:E.VALIDATION.GRID"),A("in_range","查询点在数据范围内，或调用方显式选择了范围外的处理","error:E.DOMAIN.EXTRAPOLATION_REQUIRED"),A("model","插值曲线是方法决定的一种约定曲线，不是真实函数；导数尤其依赖端点条件","caller"),A("channels","y 每行一个通道","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["all_finite","pieces_interpolate","spline_c2","local_bounds"]}
RECEIPT["interp.grid.interp2"]={"method_id":"aeoi:interp2:row-then-column","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("strictly_increasing","x、y 严格递增","error:E.VALIDATION.GRID"),A("layout","v 为 meshgrid 布局 [len(y), len(x)]","error:E.VALIDATION.SHAPE"),A("uniform_for_cubic","cubic 要求等距网格","error:E.VALIDATION.GRID"),A("in_range","查询点在网格内，或调用方显式选择了范围外的处理","error:E.DOMAIN.EXTRAPOLATION_REQUIRED"),A("model","插值曲面是方法决定的一种约定曲面，不是真实函数","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["all_finite","local_bounds","pieces_interpolate"]}
RECEIPT["calculus.quadrature.integral2"]={"method_id":"aeoi:integral2:iterated-adaptive-gauss-kronrod-7-15","assumptions":[A("expression","被积函数与 y 积分限是合法的 3.15 表达式（y 积分限不得引用内层变量）","error:E.VALIDATION.EXPRESSION"),A("integrable","二重积分收敛，区域内没有不可积奇点","error:E.NUMERICAL.NO_CONVERGENCE"),A("finite_values","被积函数与 y 积分限在求值点上有限","error:E.NUMERICAL.NON_FINITE_EVALUATION"),A("error_estimate_heuristic","误差估计是启发式的；可能漏掉窄的尖峰","check:refinement_consistent")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["tolerance_met","refinement_consistent"]}

RECEIPT["stats.describe.cov"]={"method_id":"aeoi:cov:two-pass-dot2","assumptions":[A("rows_are_observations","x 的行是观测、列是变量（MATLAB 约定）","caller"),A("nan_policy","缺省 includenan；删去缺失观测需显式给出 omitrows","caller"),A("normalization","缺省 sample（除以 n−1）","caller"),A("no_inference","只描述样本，不给 p 值","validation")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["symmetric","positive_semidefinite","correlation_bounded"]}
RECEIPT["stats.describe.histcounts"]={"method_id":"aeoi:histcounts:explicit-bins","assumptions":[A("explicit_bins","箱由 nbins 或 edges 显式给出","error:E.VALIDATION.OPTION_CONFLICT"),A("edges_increasing","edges 严格递增","error:E.VALIDATION.GRID"),A("nan_ignored","NaN 不计入，超出边界的值不计入（个数另报）","validation")],
   "exactness":{"class":"exact","bound_kind":"none"},"postconditions":["counts_conserved"]}

RECEIPT["signal.spectral.spectrogram"]={"method_id":"aeoi:spectrogram:stft-periodograms","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("uniform_sampling","x 是均匀采样序列","caller"),A("no_detrend","不对各段去趋势（同 pwelch）","validation"),A("nfft_at_least_segment","nfft ≥ 段长","error:E.VALIDATION.RANGE")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["all_finite","psd_nonnegative","segment_power_matches"]}
RECEIPT["signal.spectral.hilbert"]={"method_id":"aeoi:hilbert:fft-analytic-signal","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("real","输入为实数","error:E.VALIDATION.DTYPE"),A("periodic_extension","FFT 法把 N 点记录当作一个周期：两端不连续时包络与瞬时频率在边缘失真","caller"),A("uniform_sampling","x 是均匀采样序列","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["all_finite","real_part_matches","one_sided_spectrum"]}

RECEIPT["signal.filter.conv"]={"method_id":"aeoi:conv:direct-dot2","assumptions":[A("finite","所有输入有限","error:E.VALIDATION.NON_FINITE"),A("real","输入为实数","error:E.VALIDATION.DTYPE"),A("size","n·m ≤ 1e8","error:E.RESOURCE.INPUT_TOO_LARGE")],
   "exactness":{"class":"approximate","bound_kind":"rigorous"},"postconditions":["all_finite"]}
RECEIPT["signal.spectral.xcorr"]={"method_id":"aeoi:xcorr:direct-dot2","assumptions":[A("finite","所有输入有限","error:E.VALIDATION.NON_FINITE"),A("real","输入为实数","error:E.VALIDATION.DTYPE"),A("equal_length","scale ≠ none 时 x、y 等长","error:E.VALIDATION.SHAPE"),A("nonzero_energy","normalized 时 x、y 都不全为零","error:E.DOMAIN.ZERO_ENERGY")],
   "exactness":{"class":"approximate","bound_kind":"rigorous"},"postconditions":["all_finite","normalized_bounded"]}

RECEIPT["calculus.diff.gradient"]={"method_id":"aeoi:gradient:matlab-central-differences","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("spacing","每个方向的采样位置（坐标或步长）由调用方显式给出","error:E.VALIDATION.OPTION_CONFLICT"),A("monotone","坐标严格单调","error:E.VALIDATION.GRID"),A("sampling","数据采样足以描述背后的函数（差商对数据精确到舍入，对真实导数的截断误差算子无法估计）","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["all_finite"]}
RECEIPT["signal.measure.findpeaks"]={"method_id":"aeoi:findpeaks:matlab-definitions","assumptions":[A("no_inf","y 不含 ±Inf（NaN 表示缺失）","error:E.VALIDATION.NON_FINITE"),A("x_increasing","x 严格递增","error:E.VALIDATION.GRID"),A("one_position","x 与 sample_rate_hz 至多给一种","error:E.VALIDATION.OPTION_CONFLICT"),A("sampled_peaks","峰的位置与高度是样点；连续信号的真峰可能在样点之间","caller"),A("thresholds","高度、prominence、距离门限是建模选择，由调用方给出","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["peaks_are_local_maxima","filters_satisfied","widths_bracket_peaks"]}

RECEIPT["optim.linear.linprog"]={"method_id":"aeoi:linprog:two-phase-simplex-bland","assumptions":[A("finite","所有数据有限","error:E.VALIDATION.NON_FINITE"),A("feasible","约束有可行解","error:E.DOMAIN.INFEASIBLE"),A("bounded","目标在可行域上有下界","error:E.DOMAIN.UNBOUNDED"),A("default_bounds","变量缺省没有界（MATLAB 约定，与 scipy 不同）","validation"),A("unique","最优解可能不唯一；给出的是一个最优顶点","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["kkt","all_finite"]}
RECEIPT["optim.local.fmincon"]={"method_id":"aeoi:fmincon:sqp-bfgs-ad","assumptions":[A("expression","目标与约束是合法的 3.15 表达式","error:E.VALIDATION.EXPRESSION"),A("converges","SQP 从 x0 收敛到 KKT 点","error:E.NUMERICAL.NO_CONVERGENCE"),A("local_only","结果只是局部最优（或满足一阶条件的点；二阶条件未检查），不一定是全局最优","caller"),A("smooth","目标与约束在解附近光滑","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["kkt","all_finite"]}
RECEIPT["stats.regression.regress"]={"method_id":"aeoi:regress:scaled-qr-refined","assumptions":[A("finite","y、X 的数值有限或为 NaN（缺失）","error:E.VALIDATION.NON_FINITE"),A("full_rank","X 的有效行列满秩","error:E.VALIDATION.RANK_DEFICIENT"),A("enough_rows","有效行数 > p","error:E.VALIDATION.SHAPE"),A("constant","R²、F 按含截距的定义计算","warning:W.DOMAIN.NO_CONSTANT"),A("conditioning","κ₁(X·D⁻¹) ≤ 1e10","warning:W.NUMERICAL.ILL_CONDITIONED"),A("noise_model","区间与 p 值假设误差独立、同方差、正态","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["backward_stable","statistics_resolved","all_finite"]}
RECEIPT["stats.regression.fitlm"]={"method_id":"aeoi:fitlm:scaled-qr-refined","assumptions":[A("finite","y、X 的数值有限或为 NaN（缺失）","error:E.VALIDATION.NON_FINITE"),A("shape","X 为 [n, p] 且 p ≥ 1","error:E.VALIDATION.SHAPE"),A("full_rank","设计矩阵 V = [1, X] 或 X 的有效行列满秩","error:E.VALIDATION.RANK_DEFICIENT"),A("enough_rows","有效行数 > p_est","error:E.VALIDATION.SHAPE"),A("noise_model","标准误、t、p 与 F 假设误差独立、同方差、正态","caller"),A("intercept_convention","缺省加截距；intercept=false 时 R² 用 Σy²（MATLAB 无截距约定），F 对比零模型","validation"),A("unresolved_exact_fit","残差只含舍入噪声时推断统计量不可靠","check:statistics_resolved")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["backward_stable","statistics_resolved","all_finite"]}
RECEIPT["stats.distribution.eval"]={"method_id":"aeoi:dist:ibeta-igamma-erfc-loader","assumptions":[A("params","参数在取值范围内","error:E.VALIDATION.RANGE"),A("probability","inv 的 p ∈ [0, 1]","error:E.VALIDATION.RANGE"),A("convention","参数约定同 MATLAB（exponential 的 mu 为均值，gamma 的 b 为尺度）","caller")],
   "exactness":{"class":"approximate","bound_kind":"none"},"postconditions":["all_finite","complement_consistent","inverse_consistent"]}
RECEIPT["stats.test.ttest"]={"method_id":"aeoi:ttest:student-welch","assumptions":[A("enough","每组至少能估计方差","error:E.VALIDATION.SHAPE"),A("variance","样本方差不为 0","warning:W.DOMAIN.ZERO_VARIANCE"),A("normal","样本独立、来自正态总体","caller")],
   "exactness":{"class":"approximate","bound_kind":"none"},"postconditions":["all_finite","decision_consistent"]}
RECEIPT["optim.local.fminunc"]={"method_id":"aeoi:fminunc:bfgs-strong-wolfe-ad","assumptions":[A("expression","目标是合法的 3.15 表达式","error:E.VALIDATION.EXPRESSION"),A("smooth","目标在 x0 附近二阶连续可微","caller"),A("converges","迭代在上限内达到一阶最优性","error:E.NUMERICAL.NO_CONVERGENCE"),A("minimum","驻点不是鞍点或极大值","check:not_saddle"),A("local_only","只保证局部最优","caller")],
   "exactness":{"class":"approximate","bound_kind":"none"},"postconditions":["first_order_optimal","not_saddle","all_finite"]}
RECEIPT["optim.local.fminsearch"]={"method_id":"aeoi:fminsearch:nelder-mead-lagarias","assumptions":[A("expression","目标是合法的 3.15 表达式","error:E.VALIDATION.EXPRESSION"),A("converges","单纯形在迭代上限内收缩到容差","error:E.NUMERICAL.NO_CONVERGENCE"),A("local_only","结果只是 tol_x 分辨率下的局部极小；Nelder–Mead 没有一般的收敛保证","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["probe_local_minimum","all_finite"]}
RECEIPT["nonlinear.root.fzero"]={"method_id":"aeoi:fzero:brent-zeroin","assumptions":[A("expression","f 是合法的 3.15 表达式","error:E.VALIDATION.EXPRESSION"),A("sign_change","区间两端变号（给定或搜到）","error:E.DOMAIN.NO_SIGN_CHANGE"),A("continuous","f 在区间上连续（否则变号点可能是极点）","check:not_a_pole"),A("intended_root","求的是区间里的根；只给 x0 时搜到的区间不一定含想要的根","warning:W.DOMAIN.BRACKET_SEARCHED")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["sign_change","not_a_pole","all_finite"]}
RECEIPT["nonlinear.system.fsolve"]={"method_id":"aeoi:fsolve:dogleg-ad-jacobian","assumptions":[A("expression","方程是合法的 3.15 表达式","error:E.VALIDATION.EXPRESSION"),A("square","方程个数 = 未知量个数","error:E.VALIDATION.SHAPE"),A("converges","从 x0 出发收敛到根","error:E.NUMERICAL.NO_CONVERGENCE"),A("isolated_simple_root","解处雅可比非奇异（单根）","warning:W.NUMERICAL.ILL_CONDITIONED"),A("which_root","x0 附近的那个解是用户要的（方程组可能有多个解）","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["newton_step_small","all_finite"]}
RECEIPT["signal.design.butter"]={"method_id":"aeoi:butter:prototype-zpk-bilinear","assumptions":[A("spec_from_user","阶数、类型与截止频率来自用户（含单位）","validation"),A("below_nyquist","数字：截止频率低于 Nyquist","error:E.DOMAIN.ABOVE_NYQUIST"),A("ba_accuracy","b/a 多项式形式未失去精度（否则用 sos 或 zpk）","warning:W.NUMERICAL.ILL_CONDITIONED")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["stable","edge_gain","sos_consistent","all_finite"]}
for _op,_mid,_par in (("signal.design.cheby1","aeoi:cheby1:prototype-zpk-bilinear","通带波纹 Rp"),("signal.design.cheby2","aeoi:cheby2:prototype-zpk-bilinear","阻带衰减 Rs")):
    RECEIPT[_op]={"method_id":_mid,"assumptions":[A("spec_from_user",f"阶数、类型、{_par}与截止频率来自用户（含单位）","validation"),A("below_nyquist","数字：截止频率低于 Nyquist","error:E.DOMAIN.ABOVE_NYQUIST"),A("ba_accuracy","b/a 多项式形式未失去精度（否则用 sos 或 zpk）","warning:W.NUMERICAL.ILL_CONDITIONED")],
       "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["stable","edge_gain","sos_consistent","all_finite"]}
RECEIPT["signal.filter.filter"]={"method_id":"aeoi:filter:transposed-direct-form-ii","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("one_form","b/a 与 sos 恰好给出一种","error:E.VALIDATION.OPTION_CONFLICT"),A("nonzero_a0","a0 ≠ 0","error:E.VALIDATION.ZERO_DENOMINATOR"),A("stable","滤波器稳定（否则输出可能无界）","warning:W.DOMAIN.UNSTABLE_SYSTEM"),A("channels","x 每行一个通道","caller"),A("coefficient_order","b、a 是 z⁻¹ 的升幂（MATLAB 约定）","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["difference_equation","all_finite"]}
RECEIPT["fit.poly.polyfit"]={"method_id":"aeoi:polyfit:vandermonde-householder-qr","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("enough_points","x 至少有 degree + 1 个不同的值","error:E.DOMAIN.UNDERDETERMINED"),A("numerical_rank","单项式基在 f64 下列满秩","error:E.NUMERICAL.SINGULAR"),A("conditioning","κ₁(R·D⁻¹) ≤ 1e10，否则数据的微小扰动会被大幅放大到系数上","warning:W.NUMERICAL.ILL_CONDITIONED"),A("model","数据确实可以用该次数的多项式描述；次数由用户选择","caller"),A("noise_model","std_errors 假设误差独立、等方差","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["backward_stable","all_finite"]}
RECEIPT["linalg.decomp.eig"]={"method_id":"aeoi:eig:symmetric-jacobi-or-schur-backsubstitution","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("square","A 为方阵","error:E.VALIDATION.SHAPE"),A("converged","Jacobi 扫描或 Schur 的 QR 迭代在上限内收敛","error:E.NUMERICAL.NO_CONVERGENCE"),A("nondefective","特征值条件数 ≤ 1e8，否则可能亏损：特征值只有约一半有效数字，特征向量接近平行","warning:W.NUMERICAL.ILL_CONDITIONED"),A("row_major","A 按 row-major 录入","caller"),A("uniqueness","特征向量只确定到规范规定的规一化；重特征值对应的特征向量只确定到子空间","validation")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["residual_small","orthonormal","all_finite"]}
RECEIPT["linalg.decomp.geig"]={"method_id":"aeoi:geig:qz-eispack","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("square","A、B 为同阶方阵","error:E.VALIDATION.SHAPE"),A("converged","QZ 的 30n 次迭代预算内收敛","error:E.NUMERICAL.NO_CONVERGENCE"),A("singular_pencil","B 奇异时无穷/不定特征值按 α、β 表示；奇异铅笔（存在 α=β=0）的特征向量不确定","caller"),A("row_major","A、B 按 row-major 录入","caller"),A("uniqueness","特征向量只确定到规范规定的规一化；重特征值只确定到子空间","validation"),A("ordering","有限值按实部升序、共轭对相邻（虚部为正的在前），然后 Inf、NaN","validation")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["residual_small"]}
RECEIPT["linalg.decomp.svd"]={"method_id":"aeoi:svd:one-sided-jacobi","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("converged","Jacobi 扫描在上限内收敛","error:E.NUMERICAL.NO_CONVERGENCE"),A("row_major","A 按 row-major 录入","caller"),A("uniqueness","奇异向量只确定到规范规定的符号；重奇异值对应的奇异向量只确定到子空间","validation"),A("absolute_accuracy","小奇异值只有绝对精度（≈ u·s_max），没有相对精度","validation")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["reconstructs","orthonormal_u","orthonormal_v","all_finite"]}
RECEIPT["interp.grid.interp1"]={"method_id":"aeoi:interp1:piecewise","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("strictly_increasing","x 严格递增","error:E.VALIDATION.GRID"),A("in_range","查询点在数据范围内，或调用方显式选择了范围外的处理","error:E.DOMAIN.EXTRAPOLATION_REQUIRED"),A("model","插值反映的是数据之间的一种约定曲线（方法决定），不是真实函数；与真实函数的误差算子无法估计","caller"),A("channels","y 每行一个通道","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["all_finite","pieces_interpolate","spline_c2","local_bounds"]}
RECEIPT["control.design.pidtune"]={"method_id":"aeoi:pidtune:frequency-point","assumptions":[A("lti_model","plant 准确描述被控对象（单位、符号）","caller"),A("siso_continuous","SISO、连续、proper","error:E.DOMAIN.NOT_CONTINUOUS"),A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("target_from_user","ωc 由调用方给出；PM、Ti/Td、N 用请求里的值或规范默认","validation"),A("achievable","所需控制器相位在 PI/PID 可达范围内","error:E.DOMAIN.TARGET_NOT_ACHIEVABLE"),A("closed_loop_stable","结果闭环稳定","error:E.DOMAIN.TARGET_NOT_ACHIEVABLE"),A("single_crossover","L 只有一个增益穿越点（否则实际相位裕度可能小于目标）","warning:W.DOMAIN.EXTRA_CROSSOVER")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["target_met","closed_loop_stable","sub_operator_checks","all_finite"]}
RECEIPT["control.lti.lsim"]={"method_id":"aeoi:lsim:block-expm-pade13-recursion","assumptions":LTI_A+[A("interpolation","采样之间的输入按 foh（线性）或 zoh（保持）解释；响应对这个解释精确","validation"),A("uniform_grid","均匀网格 t_k = t0 + k·dt；离散系统 dt = ts","error:E.VALIDATION.GRID"),A("initial_zero_input","省略 u 时为 initial 的零输入响应：x0 必填、time.n 或 time.t_final 给出 nt；u 与 x0 都给时按 lsim","error:E.VALIDATION.OPTION_CONFLICT"),A("x0_coordinates","x0 属于给定的 ss 实现","error:E.VALIDATION.OPTION_CONFLICT"),A("input_sampling","输入采样足以描述真实输入（结果对真实输入的误差取决于采样）","caller"),A("grid","dt 足以分辨系统动态","warning:W.ACCURACY.GRID_TOO_COARSE")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["all_finite","half_step_consistent"]}
RECEIPT["control.analysis.loopsens"]={"method_id":"aeoi:loopsens:connect+margin+stepinfo","assumptions":[A("lti_model","plant、controller、sensor 准确描述回路（单位、符号、row-major 录入）","caller"),A("topology","单回路负反馈 r → e = r − H·y → C → G → y","validation"),A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("same_ts","三个系统采样周期相同","error:E.DOMAIN.SAMPLE_TIME_MISMATCH"),A("siso","SISO","error:E.DOMAIN.MIMO_NOT_SUPPORTED"),A("proper_for_metrics","裕度与阶跃指标要求 L、T proper，否则该项为 null","warning:W.DOMAIN.ANALYSIS_SKIPPED"),A("definitions","带宽、阶跃阈值用请求里的值；省略则是规范默认 −3 dB、10–90%、2%","validation"),A("no_cancel","不做零极点对消","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["closed_loop_identity","stability_consistent","all_finite","sub_operator_checks"]}
# v0.3.6 E-12: how much of the result each post-condition actually covers. Absent = "full" (evaluated on
# the whole result). "test_points": an identity checked at a few deterministic points (does not shrink
# the result). "sampled": evaluated on a subset/compressed copy of the result → claim at most spot_checked.
RECEIPT["control.math.care"]={"method_id":"aeoi:care:sign-function+kform-newton-kleinman-dot2","assumptions":[A("R_pd","R 对称正定","error:E.DOMAIN.R_NOT_POSITIVE_DEFINITE"),A("stabilizable","(A,B) 可镇定","error:E.DOMAIN.NOT_STABILIZABLE"),A("no_imag_axis_eig","Hamiltonian 在虚轴上无特征值","error:E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG"),A("existence","联合权重不定时稳定化解存在（权重半正定时由定理保证）","caller"),A("convention","方程约定 AᵀX + XA − (XB+S)R⁻¹(BᵀX+Sᵀ) + Q = 0（与 MATLAB care/icare、scipy solve_continuous_are 相同）","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["X_psd","closed_loop_stable","residual_small"]}
RECEIPT["control.math.dare"]={"method_id":"aeoi:dare:sda+newton-hewer","assumptions":[A("R_pd","R 对称正定","error:E.DOMAIN.R_NOT_POSITIVE_DEFINITE"),A("stabilizable","(A,B) 可镇定","error:E.DOMAIN.NOT_STABILIZABLE"),A("no_unit_circle_unobservable","单位圆上没有不被 Q̄ 观测的模态","error:E.DOMAIN.SYMPLECTIC_UNIT_CIRCLE_EIG"),A("existence","联合权重不定时稳定化解存在","caller"),A("convention","方程约定 AᵀXA − X − (AᵀXB+S)(BᵀXB+R)⁻¹(BᵀXA+Sᵀ) + Q = 0（与 MATLAB dare/idare、scipy solve_discrete_are 相同）","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["X_psd","closed_loop_stable","residual_small"]}
RECEIPT["control.design.kalman"]={"method_id":"aeoi:kalman:dual-riccati","assumptions":[A("noise_model","w、v 为零均值白噪声，协方差 Qn、Rn、Nn 准确（来自用户或题目）","caller"),A("cov_psd","[[Qn,Nn],[Nnᵀ,Rn]] 半正定","error:E.DOMAIN.COVARIANCE_NOT_PSD"),A("Rn_pd","Rn 正定","error:E.DOMAIN.R_NOT_POSITIVE_DEFINITE"),A("detectable","(C,A) 可检测","error:E.DOMAIN.NOT_DETECTABLE"),A("excited","过程噪声激励虚轴/单位圆上的全部模态","error:E.DOMAIN.HAMILTONIAN_IMAG_AXIS_EIG"),A("discrete_form","离散增益为预测型（MATLAB kalman 的 L、python-control dlqe 的 L）","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["P_psd","estimator_stable","residual_small"]}
RECEIPT["control.lti.nyquist"]={"method_id":"aeoi:nyquist:freqresp-pipeline+closed-loop-roots+argument-principle","assumptions":LTI_A+[A("grid","频率网格与单位为调用方所需（rad/s 或 Hz）","caller"),A("loop","system 是开环 L，负单位反馈（稳定判据的前提）","caller"),A("siso_count","包围次数只对 SISO 给出","warning:W.DOMAIN.NYQUIST_COUNT_UNAVAILABLE"),A("not_critical","闭环特征根不在虚轴/单位圆上","warning:W.DOMAIN.NYQUIST_COUNT_UNAVAILABLE")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["all_finite","frequencies_strictly_increasing","winding_consistent"]}
RECEIPT["control.lti.dcgain"]={"method_id":"aeoi:dcgain:exact-cancellation-or-lu+zpk-limit","assumptions":LTI_A+[A("no_cancel","不做最小实现：tf 只对消精确的 s^k 因子，zpk 对消距 s0 ≤ 1e-12 的零极点","validation"),A("pole_at_s0","s0 处未对消的极点给 ±Inf","warning:W.DOMAIN.INFINITE_DC_GAIN"),A("indeterminate","0/0 给 NaN","warning:W.DOMAIN.UNDEFINED_DC_GAIN")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["residual_small","freqresp_agrees"]}
RECEIPT[GD]={"method_id":"aeoi:griddata:exact-delaunay-or-nearest","assumptions":[A("geometry","散点互异，线性插值点不全共线","error:E.VALIDATION.GRID"),A("metric","坐标使用同一欧氏度量","caller")],"exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["local_bounds"]}
RECEIPT[BV]={"method_id":"aeoi:bvp:lobatto3a","assumptions":[A("smooth","表达式沿解足够光滑，初猜指向所需解支","caller")],"exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["boundary_satisfied","defect_small","well_conditioned","all_finite"]}
RECEIPT["stats.doseresponse.bmd"]={"method_id":"aeoi:bmd:bmds-continuous-restricted-mle+profile-likelihood","assumptions":[
  A("data","dose、n、mean、sd（或 response）准确描述连续终点；至少一组有组内方差（n≥2、sd>0）","validation"),
  A("model_form","候选模型采用受限单调形式（Exp 按 BMDS 限制；Power/Hill n≥1；Poly2 系数同号；Lin 斜率随方向）","caller"),
  A("distribution","正态、等方差；BMDL/BMDU 为单侧 profile likelihood 界，不是 Wald 界","validation"),
  A("which_model","LOF + AIC 选出的模型符合分析目的；没有唯一正确模型","caller"),
  A("direction","adverse direction 与 BMR 定义符合毒理学判断","caller")],
  "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["bmd_found","lof_pass","selection_consistent","all_finite"]}
COVERAGE={op:{"response_consistent":"test_points"} for op in ("control.lti.series","control.lti.parallel","control.lti.feedback","control.lti.convert")}
COVERAGE.update({"control.design.pid":{"formula_matches":"test_points"},"control.analysis.margin":{"grid_audit_clean":"sampled"},
 "control.analysis.loopsens":{"closed_loop_identity":"test_points","sub_operator_checks":"sampled"},
 "control.lti.lsim":{"half_step_consistent":"sampled"},
 "control.design.pidtune":{"target_met":"full","sub_operator_checks":"sampled"},
 "signal.spectral.fft":{"parseval":"full","dft_spot_check":"sampled"},
 "ode.ivp.solve":{"tolerance_consistent":"full"},
 "linalg.system.solve":{"backward_stable":"full"},
 "linalg.matrix.inv":{"backward_stable":"full","forward_error_below_one":"full"},
 "signal.filter.filtfilt":{"difference_equation":"full","all_finite":"full"},"signal.design.freqz":{"all_finite":"full"},
 "optim.quadratic.quadprog":{"kkt":"full"},"optim.scalar.fminbnd":{"probe_local_minimum":"sampled","grid_probe":"sampled"},
 "linalg.decomp.lu":{"reconstructs":"full","all_finite":"full"},"linalg.decomp.qr":{"reconstructs":"full","orthonormal":"full","all_finite":"full"},"linalg.decomp.chol":{"reconstructs":"full","all_finite":"full"},
 "linalg.subspace.rank":{"svd_reconstructs":"full","rank_well_separated":"full"},"linalg.subspace.basis":{"svd_reconstructs":"full","rank_well_separated":"full","orthonormal":"full","null_residual":"full"},
 "linalg.matrix.pinv":{"svd_reconstructs":"full","rank_well_separated":"full","penrose":"full"}, "linalg.func.expm":{"residual_small":"full","all_finite":"full"},"linalg.decomp.schur":{"reconstructs":"full","orthogonal":"full","unitary":"full","all_finite":"full","quasi_triangular":"full"},"linalg.system.lstsq":{"svd_reconstructs":"full","rank_well_separated":"full","residual_small":"full","min_norm":"full"},"linalg.matrix.norm":{"decomposition_checked":"full","all_finite":"full"},"linalg.matrix.cond":{"decomposition_checked":"full"},"linalg.matrix.det":{"significant":"full"},
 "interp.grid.interp1":{"pieces_interpolate":"full","spline_c2":"full","local_bounds":"full"},
 "fit.poly.polyfit":{"backward_stable":"full"},
 "signal.design.butter":{"stable":"full","edge_gain":"full","sos_consistent":"test_points"},
 "signal.design.cheby1":{"stable":"full","edge_gain":"full","sos_consistent":"test_points"},
 "signal.design.cheby2":{"stable":"full","edge_gain":"full","sos_consistent":"test_points"},
 "signal.filter.filter":{"difference_equation":"full"},
 "nonlinear.root.fzero":{"sign_change":"full","not_a_pole":"full"},
 "optim.linear.linprog":{"kkt":"full"},"calculus.quadrature.integral":{"tolerance_met":"full","refinement_consistent":"full"},"optim.local.fmincon":{"kkt":"full"},"optim.local.fminsearch":{"probe_local_minimum":"sampled"},
 "nonlinear.system.fsolve":{"newton_step_small":"full"},
 "linalg.decomp.eig":{"residual_small":"full","orthonormal":"full"},
 "linalg.decomp.svd":{"reconstructs":"full","orthonormal_u":"full","orthonormal_v":"full"},
 "optim.lsq.lsqnonlin":{"residual_small":"full","feasible":"full","all_finite":"full"},"fit.nonlinear.lsqcurvefit":{"residual_small":"full","feasible":"full","all_finite":"full"},"optim.lsq.lsqlin":{"kkt":"full","residual_matches":"full","all_finite":"full"}})
COVERAGE[GD]={"local_bounds":"full"}
COVERAGE[BV]={"well_conditioned":"sampled","boundary_satisfied":"full","defect_small":"sampled","all_finite":"full"}
COVERAGE["stats.doseresponse.bmd"]={"bmd_found":"full","lof_pass":"full","selection_consistent":"full","all_finite":"full"}
# v0.3.6 E-13: result fields that are not usable when a post-condition fails (listed in receipt.evidence.unreliable).
GUARDS={"control.analysis.ctrb_obsv":{"pbh_agrees_ctrb":["/ctrb/rank","/ctrb/full_rank","/minimal"],"pbh_agrees_obsv":["/obsv/rank","/obsv/full_rank","/minimal"]},
 "control.analysis.loopsens":{"closed_loop_identity":["/open_loop","/closed_loop","/sensitivity"],"stability_consistent":["/closed_loop_stable"],"sub_operator_checks":["/margins","/gain_crossover_rad_s","/gain_crossover_hz","/step_metrics"]}}
for op in ("control.lti.series","control.lti.parallel","control.lti.feedback"):
    GUARDS[op]={"response_consistent":["/system"]}
GUARDS["control.lti.lsim"]={"half_step_consistent":["/y","/x"]}
GUARDS["ode.ivp.solve"]={"tolerance_consistent":["/y"]}
GUARDS["linalg.system.solve"]={"backward_stable":["/x"]}
GUARDS["interp.grid.interp1"]={"pieces_interpolate":["/yq"],"spline_c2":["/yq"],"local_bounds":["/yq"]}
GUARDS["signal.design.butter"]={"stable":["/z","/p","/k","/sos","/b","/a","/system"],"edge_gain":["/z","/p","/k","/sos","/b","/a","/system"],"sos_consistent":["/sos"]}
GUARDS["signal.design.cheby1"]=GUARDS["signal.design.cheby2"]=GUARDS["signal.design.butter"]
GUARDS["fit.poly.polyval"]={"horner_consistent":["/y","/error_bound"]}
GUARDS["linalg.matrix.inv"]={"backward_stable":["/X"],"forward_error_below_one":["/X"]}
GUARDS["linalg.matrix.det"]={"significant":["/det","/sign","/log_abs_det"]}
GUARDS["linalg.subspace.rank"]={"svd_reconstructs":["/rank","/s","/smallest_kept","/largest_dropped"],"rank_well_separated":["/rank","/smallest_kept","/largest_dropped"]}
GUARDS["linalg.subspace.basis"]={"svd_reconstructs":["/rank","/s","/orth","/null"],"rank_well_separated":["/rank","/orth","/null"],"orthonormal":["/orth","/null"],"null_residual":["/null"]}
GUARDS["linalg.matrix.pinv"]={"svd_reconstructs":["/X","/rank","/cond_r"],"rank_well_separated":["/X","/rank","/cond_r"],"penrose":["/X"]}
GUARDS["linalg.func.expm"]={"residual_small":["/E"],"all_finite":["/E"]}
GUARDS["linalg.decomp.schur"]={"reconstructs":["/U","/T","/values"],"orthogonal":["/U"],"unitary":["/U"],"all_finite":["/U","/T","/values"],"quasi_triangular":["/T"]}
GUARDS["linalg.system.lstsq"]={"svd_reconstructs":["/X","/rank","/cond_r"],"rank_well_separated":["/X","/rank","/cond_r","/residual_norms"],"residual_small":["/X"],"min_norm":["/X"]}
GUARDS["linalg.matrix.norm"]={"decomposition_checked":["/norm"]}
GUARDS["linalg.matrix.cond"]={"decomposition_checked":["/cond","/rcond"]}
GUARDS["linalg.decomp.lu"]={"reconstructs":["/L","/U","/perm"]}
GUARDS["linalg.decomp.qr"]={"reconstructs":["/Q","/R"],"orthonormal":["/Q"]}
GUARDS["linalg.decomp.chol"]={"reconstructs":["/R"]}
GUARDS["optim.quadratic.quadprog"]={"kkt":["/x","/fval","/lambda"]}
GUARDS["optim.scalar.fminbnd"]={"probe_local_minimum":["/x","/fval"],"grid_probe":["/x","/fval"]}
GUARDS["signal.filter.filtfilt"]={"difference_equation":["/y"]}
GUARDS["signal.design.freqz"]={"all_finite":["/h","/magnitude_db","/phase"]}
GUARDS["fit.poly.roots"]={"backward_stable":["/roots","/error_radius"],"radii_finite":["/error_radius","/multiplicity"]}
GUARDS["calculus.quadrature.integral"]={"tolerance_met":["/value","/error_estimate"],"refinement_consistent":["/value","/error_estimate"]}
GUARDS["optim.linear.linprog"]={"kkt":["/x","/fval","/lambda"]}
GUARDS["optim.local.fmincon"]={"kkt":["/x","/solution","/fval","/lambda"]}
GUARDS["optim.local.fminsearch"]={"probe_local_minimum":["/x","/solution","/fval"]}
GUARDS["stats.regression.regress"]={"backward_stable":["/b","/bint","/std_errors","/t","/p_values"],"statistics_resolved":["/bint","/std_errors","/t","/p_values","/rint","/outliers","/stats","/stats_vector"]}
GUARDS["stats.regression.fitlm"]={"backward_stable":["/b","/std_errors","/t","/p_values"],"statistics_resolved":["/std_errors","/t","/p_values","/rmse","/r_squared","/adjusted_r_squared","/f_statistic","/f_p_value"]}
GUARDS["stats.distribution.eval"]={"complement_consistent":["/values"],"inverse_consistent":["/values"]}
GUARDS["stats.test.ttest"]={"decision_consistent":["/h","/p","/ci"]}
GUARDS["optim.local.fminunc"]={"first_order_optimal":["/x","/solution","/fval"],"not_saddle":["/x","/solution","/fval"]}
GUARDS["nonlinear.root.fzero"]={"sign_change":["/x","/fx"],"not_a_pole":["/x","/fx"]}
GUARDS["nonlinear.system.fsolve"]={"newton_step_small":["/x","/solution"]}
GUARDS["optim.lsq.lsqnonlin"]={"residual_small":["/x","/solution","/residual","/resnorm","/active_bounds","/lambda"],"feasible":["/x","/bounds_used","/active_bounds"],"all_finite":["/x","/residual","/resnorm"]}
GUARDS["fit.nonlinear.lsqcurvefit"]={"residual_small":["/x","/solution","/residual","/resnorm","/yfit","/active_bounds","/lambda"],"feasible":["/x","/bounds_used","/active_bounds"],"all_finite":["/x","/residual","/resnorm","/yfit"]}
GUARDS["optim.lsq.lsqlin"]={"kkt":["/x","/lambda"],"residual_matches":["/x","/resnorm","/residual"],"all_finite":["/x","/resnorm","/residual"]}
GUARDS[GD]={"local_bounds":["/vq"]}
GUARDS[BV]={k:["/y","/yp"] for k in COVERAGE[BV]}
GUARDS["stats.doseresponse.bmd"]={"bmd_found":["/bmd"],"lof_pass":["/selected_model","/models","/bmd"],"selection_consistent":["/selected_model","/selection","/models"],"all_finite":["/bmd","/bmdl","/bmdu","/models"]}

GUARDS["signal.design.fir1"]={"all_finite":["/b"],"linear_phase":["/b"],"passband_gain":["/b"]}
GUARDS["calculus.quadrature.integral2"]={"tolerance_met":["/value","/error_estimate"],"refinement_consistent":["/value","/error_estimate"]}
GUARDS["interp.grid.spline"]={"pieces_interpolate":["/pp","/slopes","/yq","/dyq","/d2yq"],"spline_c2":["/pp","/slopes","/yq","/dyq","/d2yq"],"local_bounds":["/yq"]}
GUARDS["interp.grid.interp2"]={"local_bounds":["/vq"],"pieces_interpolate":["/vq"]}
GUARDS["stats.describe.cov"]={"symmetric":["/matrix"],"positive_semidefinite":["/matrix"],"correlation_bounded":["/matrix"]}
GUARDS["stats.describe.histcounts"]={"counts_conserved":["/values","/counts","/bin"]}
GUARDS["signal.spectral.spectrogram"]={"all_finite":["/s","/p"],"psd_nonnegative":["/p"],"segment_power_matches":["/s","/p"]}
GUARDS["signal.spectral.hilbert"]={"all_finite":["/z","/envelope","/phase","/inst_frequency"],"real_part_matches":["/z","/envelope","/phase","/inst_frequency"],"one_sided_spectrum":["/z","/envelope","/phase","/inst_frequency"]}
GUARDS["signal.filter.conv"]={"all_finite":["/c"]}
GUARDS["signal.spectral.xcorr"]={"all_finite":["/r"],"normalized_bounded":["/r"]}
GUARDS["calculus.diff.gradient"]={"all_finite":["/g","/gx","/gy"]}
GUARDS["signal.measure.findpeaks"]={"peaks_are_local_maxima":["/peaks","/indices","/locations","/prominences","/widths","/width_bounds"],"filters_satisfied":["/peaks","/indices","/locations","/prominences","/widths","/width_bounds"],"widths_bracket_peaks":["/widths","/width_bounds"]}
GUARDS["signal.spectral.pwelch"]={"all_finite":["/pxx","/frequency"],"psd_nonnegative":["/pxx"],"power_matches":["/pxx"]}
GUARDS["signal.filter.filter"]={"difference_equation":["/y","/zf"]}
GUARDS["fit.poly.polyfit"]={"backward_stable":["/p","/std_errors"]}
GUARDS["linalg.decomp.eig"]={"residual_small":["/values","/vectors"],"orthonormal":["/vectors"]}
GUARDS["linalg.decomp.svd"]={"reconstructs":["/s","/U","/V","/rank","/cond2"],"orthonormal_u":["/U"],"orthonormal_v":["/V"]}
GUARDS["signal.spectral.fft"]={"parseval":["/X"],"dft_spot_check":["/X","/frequency","/frequency_row"]}
GUARDS["control.design.pidtune"]={"target_met":["/controller","/gains","/gains_standard"],"sub_operator_checks":["/achieved"]}
COVERAGE["control.lti.nyquist"]={"winding_consistent":"sampled"}
GUARDS["control.lti.nyquist"]={"all_finite":["/real","/imag"],"winding_consistent":["/encirclements","/open_loop_unstable_poles","/closed_loop_unstable_poles","/closed_loop_stable"]}
GUARDS["control.lti.dcgain"]={"residual_small":["/dcgain"],"freqresp_agrees":["/dcgain"]}
COVERAGE["signal.design.fir1"]={"all_finite":"full","linear_phase":"full","passband_gain":"full"}
COVERAGE["calculus.quadrature.integral2"]={"tolerance_met":"full","refinement_consistent":"full"}
COVERAGE["stats.describe.cov"]={"symmetric":"full","positive_semidefinite":"full","correlation_bounded":"full"}
COVERAGE["stats.describe.histcounts"]={"counts_conserved":"full"}
COVERAGE["interp.grid.spline"]={"pieces_interpolate":"full","spline_c2":"full","local_bounds":"full"}
COVERAGE["interp.grid.interp2"]={"local_bounds":"full","pieces_interpolate":"full"}
COVERAGE["stats.regression.regress"]={"backward_stable":"full","statistics_resolved":"full"}
COVERAGE["stats.regression.fitlm"]={"backward_stable":"full","statistics_resolved":"full"}
COVERAGE["optim.local.fminunc"]={"first_order_optimal":"full","not_saddle":"full"}
COVERAGE["stats.distribution.eval"]={"complement_consistent":"full","inverse_consistent":"full"}
COVERAGE["stats.test.ttest"]={"decision_consistent":"full"}
COVERAGE["signal.spectral.spectrogram"]={"all_finite":"full","psd_nonnegative":"full","segment_power_matches":"full"}
COVERAGE["signal.spectral.hilbert"]={"all_finite":"full","real_part_matches":"full","one_sided_spectrum":"full"}
COVERAGE["signal.filter.conv"]={"all_finite":"full"}
COVERAGE["signal.spectral.xcorr"]={"all_finite":"full","normalized_bounded":"full"}
COVERAGE["calculus.diff.gradient"]={"all_finite":"full"}
COVERAGE["signal.measure.findpeaks"]={"peaks_are_local_maxima":"full","filters_satisfied":"full","widths_bracket_peaks":"full"}
COVERAGE["signal.spectral.pwelch"]={"all_finite":"full","psd_nonnegative":"full","power_matches":"full"}
# v0.4.54: resample, pca
RECEIPT["signal.rate.resample"]={"method_id":"aeoi:resample:firls-kaiser-upfirdn","assumptions":[A("integers","p、q 为正整数","error:E.VALIDATION.RANGE"),A("finite","x 为有限数","error:E.VALIDATION.NON_FINITE"),A("zeros_outside","记录两端之外的采样视为 0（两端有边缘效应）","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_priori"},"postconditions":["all_finite","filter_normalized","upfirdn_spot_check"]}
RECEIPT["stats.multivariate.pca"]={"method_id":"aeoi:pca:svd","assumptions":[A("observations","行是观测、列是变量","caller"),A("enough","去掉 NaN 行后自由度 ≥ 1","error:E.VALIDATION.SHAPE"),A("scale","各变量量纲可比（否则先标准化：PCA 对尺度敏感）","caller")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["coeff_orthonormal","reconstruction","latent_sorted","explained_sums_to_100"]}
GUARDS["signal.rate.resample"]={"upfirdn_spot_check":["/y"],"filter_normalized":["/y","/filter"]}
GUARDS["stats.multivariate.pca"]={"coeff_orthonormal":["/coeff","/score"],"reconstruction":["/coeff","/score","/latent"],"latent_sorted":["/latent","/explained"],"explained_sums_to_100":["/explained"]}
COVERAGE["signal.rate.resample"]={"all_finite":"full","filter_normalized":"full","upfirdn_spot_check":"sampled"}
COVERAGE["stats.multivariate.pca"]={"coeff_orthonormal":"full","reconstruction":"full","latent_sorted":"full","explained_sums_to_100":"full"}
# v0.4.52: moments' higher_moments_resolved (SM-10)
RECEIPT["stats.describe.moments"]["postconditions"]=RECEIPT["stats.describe.moments"]["postconditions"]+["higher_moments_resolved"]
RECEIPT["stats.describe.moments"]["assumptions"].append(A("spread_resolved","偏度、峰度只在数据的离散程度远大于均值的舍入（σ ≥ 1e8·u·max|x|）时有意义","check:higher_moments_resolved"))
GUARDS["stats.describe.moments"]={"higher_moments_resolved":["/skewness","/kurtosis"]}
# v0.4.55: sqrtm / logm
RECEIPT["linalg.func.sqrtm"]={"method_id":"aeoi:sqrtm:schur-bjorck-hammarling","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("square","A 为方阵","error:E.VALIDATION.SHAPE"),A("principal_root_exists","A 的主平方根存在（零特征值的 Schur 块须半单）","error:E.DOMAIN.NO_SQUARE_ROOT"),A("nonzero","A 非奇异","warning:W.DOMAIN.MATRIX_SINGULAR"),A("branch","负实轴特征值取上侧分支 +i√|λ|（返回复数）","validation")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["residual_small","all_finite"]}
RECEIPT["linalg.func.logm"]={"method_id":"aeoi:logm:schur-inverse-scaling-squaring","assumptions":[A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("square","A 为方阵","error:E.VALIDATION.SHAPE"),A("nonsingular","A 非奇异（无零特征值）","error:E.DOMAIN.NO_LOGARITHM"),A("principal","无负实轴特征值时返回主对数；否则按上侧分支返回非主对数","warning:W.DOMAIN.NON_PRINCIPAL_BRANCH"),A("converges","逆缩放平方在 100 次平方根内达到缩放判据","warning:W.NUMERICAL.MAX_SQUARE_ROOTS")],
   "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["inverse_consistent","all_finite"]}
GUARDS["linalg.func.sqrtm"]={"residual_small":["/X","/residual"],"all_finite":["/X","/residual"]}
GUARDS["linalg.func.logm"]={"inverse_consistent":["/L","/residual"],"all_finite":["/L","/residual"]}
GUARDS["linalg.decomp.geig"]={"residual_small":["/values","/vectors"]}
COVERAGE["linalg.func.sqrtm"]={"residual_small":"full","all_finite":"full"}
COVERAGE["linalg.func.logm"]={"inverse_consistent":"full","all_finite":"full"}
COVERAGE["linalg.decomp.geig"]={"residual_small":"full"}
# v0.4.59: intlinprog (10.87)
RECEIPT["optim.linear.intlinprog"]={"method_id":"aeoi:intlinprog:branch-and-bound-simplex",
 "assumptions":[A("finite","f、A、b、Aeq、beq 有限；lb / ub 可以为 ±Inf","error:E.VALIDATION.NON_FINITE"),A("intcon","intcon 是 1..n 内互异的 1-based 整数下标","error:E.VALIDATION.RANGE"),A("bounds","lb ≤ ub","error:E.DOMAIN.INFEASIBLE"),A("feasible","存在满足线性约束和整数要求的解","error:E.DOMAIN.INFEASIBLE"),A("bounded","目标在整数可行域上有下界","error:E.DOMAIN.UNBOUNDED"),A("optimality_is_a_posteriori","最优性由 LP 下界与相对间隙判定；relative_gap 是数值界","caller"),A("non_unique","最优解可能不唯一；结果给出其中一个最优（或当前最好）整数可行解","caller")],
 "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},
 "postconditions":["primal_feasible","integer_feasible","proven_optimal","all_finite"]}
GUARDS["optim.linear.intlinprog"]={"primal_feasible":["/x","/fval"],"integer_feasible":["/x","/fval"],"all_finite":["/x","/fval","/relative_gap","/absolute_gap"],"proven_optimal":[]}
COVERAGE["optim.linear.intlinprog"]={"primal_feasible":"full","integer_feasible":"full","proven_optimal":"full","all_finite":"full"}
# v0.4.60: residue / deconv
RECEIPT["fit.poly.deconv"]={"method_id":"aeoi:deconv:polynomial-long-division",
 "assumptions":[A("finite","u、v 的系数有限","error:E.VALIDATION.NON_FINITE"),A("nonzero_divisor","v 不是零多项式","error:E.VALIDATION.ZERO_DENOMINATOR"),A("leading_zeros_stripped","最高次精确 0 被去掉，次数按去掉后计","warning:W.VALIDATION.LEADING_ZEROS_STRIPPED"),A("order","系数按降幂排列（最高次在前）","caller")],
 "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["reconstruction_small","all_finite"]}
RECEIPT["fit.poly.residue"]={"method_id":"aeoi:residue:roots-mpoles-laurent",
 "assumptions":[A("finite","b、a 的系数有限","error:E.VALIDATION.NON_FINITE"),A("nonzero_denominator","a 不是零多项式","error:E.VALIDATION.ZERO_DENOMINATOR"),A("leading_zeros_stripped","最高次精确 0 被去掉，次数按去掉后计","warning:W.VALIDATION.LEADING_ZEROS_STRIPPED"),A("order","系数按降幂排列（最高次在前）","caller"),A("ill_posed","部分分式展开对近重根 / 系数扰动敏感；系数重构残差只是后验指标，不保证极点 / 留数对输入的敏感性","caller"),A("mpoles","相对距离 1e-3 以内的根按 MATLAB 当作一个重极点；真正分开的近重根被当作重根时，重构残差如实变大","caller")],
 "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["reconstruction_small","all_finite"]}
GUARDS["fit.poly.deconv"]={"reconstruction_small":["/q","/r"],"all_finite":["/q","/r"]}
GUARDS["fit.poly.residue"]={"reconstruction_small":["/r","/p","/k"],"all_finite":["/r","/p","/k"]}
COVERAGE["fit.poly.deconv"]={"reconstruction_small":"full","all_finite":"full"}
COVERAGE["fit.poly.residue"]={"reconstruction_small":"full","all_finite":"full"}
# v0.4.62: balreal (10.90)
RECEIPT["control.lti.balreal"]={"method_id":"aeoi:balreal:ordered-schur-lyap-sqrt-balance",
 "assumptions":LTI_A+[A("minimal","实现最小：可控性矩阵与可观性矩阵的 SVD 数值秩都为 n（非最小报 E.DOMAIN.NONMINIMAL_REALIZATION）","error:E.DOMAIN.NONMINIMAL_REALIZATION"),A("strict_stability","稳定 = 严格 Re λ<0（连续）或 |λ|<1（离散）；边界模态按不稳定处理","warning:W.DOMAIN.UNSTABLE_SYSTEM"),A("realization_dependent","tf/zpk 先按可控标准型实现（MIMO 为块对角实现）；TL/TR 相对于该实现","warning:W.DOMAIN.REALIZATION_DEPENDENT"),A("nonunique","TL/TR 与平衡表现在状态符号 / 重奇异值次序内不唯一；一致性验证相似关系、TL·TR=I 与平衡 Gramian，不要求逐元素等于参考变换","caller")],
 "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},
 "postconditions":["balanced","block_diagonal","transform_invertible","all_finite"]}
GUARDS["control.lti.balreal"]={"balanced":["/system","/g"],"block_diagonal":["/system","/g"],"transform_invertible":["/system","/TL","/TR","/g"],"all_finite":["/system","/g","/TL","/TR"]}
COVERAGE["control.lti.balreal"]={"balanced":"full","block_diagonal":"full","transform_invertible":"full","all_finite":"full"}
# v0.4.64: minreal (10.91), d2c (10.92)
RECEIPT["control.lti.minreal"]={"method_id":"aeoi:minreal:kalman-svd-or-polezero-cancel",
 "assumptions":LTI_A+[A("relative_tol","tol 为相对容差：ss 的 SVD 秩阈值 tol·σ_max；tf/zpk 的根距离 ≤ tol·max(1,|p|,|z|)；缺省 sqrt(eps)","validation"),A("realization","ss 的最小化按可控 / 可观矩阵的 SVD 数值秩；tf/zpk 按零极点匹配；结果依赖数值判据","caller"),A("nonunique","U 的正交基与最小实现的状态次序不唯一；removed 与响应不变量确定","caller")],
 "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},
 "postconditions":["minimal","response_consistent","all_finite"]}
GUARDS["control.lti.minreal"]={"minimal":["/system","/removed"],"response_consistent":["/system"],"all_finite":["/system","/U","/removed","/tolerance"]}
COVERAGE["control.lti.minreal"]={"minimal":"full","response_consistent":"full","all_finite":"full"}
RECEIPT["control.lti.d2c"]={"method_id":"aeoi:d2c:logm-hold-or-tustin-lu",
 "assumptions":[A("discrete","输入为离散系统（ts > 0）","error:E.DOMAIN.NOT_DISCRETE"),A("finite","所有输入数值有限","error:E.VALIDATION.NON_FINITE"),A("proper","系统为 proper","error:E.DOMAIN.IMPROPER_SYSTEM"),A("log_branch","zoh/foh 要求 A_d 无零特征值、无负实轴特征值，logm 为主对数且为实数","error:E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT"),A("tustin_invertible","tustin 要求 A_d + I 可逆（无特征值 −1）","error:E.NUMERICAL.SINGULAR"),A("prewarp","prewarp_frequency 仅用于 tustin 且 < π/ts","error:E.DOMAIN.ABOVE_NYQUIST"),A("ts_formula","缺省 T_w = ts；预畸变时 T_w = 2·tan(ω_w·ts/2)/ω_w；输出 ts = 0","validation")],
 "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},
 "postconditions":["pole_mapping_consistent","all_finite"]}
GUARDS["control.lti.d2c"]={"pole_mapping_consistent":["/system"],"all_finite":["/system","/method","/effective_ts_for_formula"]}
COVERAGE["control.lti.d2c"]={"pole_mapping_consistent":"full","all_finite":"full"}
# v0.4.65: rlocus (10.93), decimate (10.94)
RECEIPT["control.analysis.rlocus"]={"method_id":"aeoi:rlocus:characteristic-polynomial-roots",
 "assumptions":LTI_A+[A("siso","系统为 SISO（单输入单输出）","error:E.DOMAIN.MIMO_NOT_SUPPORTED"),A("gains","k 为非负有限增益；用户给的 k 按原顺序使用，缺省用 0 + 200 个系统尺度自适应的对数增益","validation"),A("no_infinite_pole","1 + k·D ≠ 0，保证闭环特征多项式不降次、极点在有限处","error:E.VALIDATION.RANGE"),A("root_condition","闭环极点按系数求根；重根 / 近重根处位置对系数扰动敏感","caller")],
 "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},
 "postconditions":["all_finite","shape_consistent","residual_small"]}
GUARDS["control.analysis.rlocus"]={"all_finite":["/gains","/roots"],"shape_consistent":["/gains","/roots"],"residual_small":["/roots"]}
COVERAGE["control.analysis.rlocus"]={"all_finite":"full","shape_consistent":"full","residual_small":"full"}
RECEIPT["signal.rate.decimate"]={"method_id":"aeoi:decimate:cheby1-sos-filtfilt",
 "assumptions":[A("finite","x 为有限实数","error:E.VALIDATION.NON_FINITE"),A("channels","x 为 [n] 或 [k, n]，每行一个通道","caller"),A("length","n > nfact = 3·2L = 24（MATLAB filtfilt 的奇对称延拓长度）","error:E.VALIDATION.SHAPE"),A("r","r 为 2…100000 的整数","error:E.VALIDATION.RANGE"),A("filter","滤波器固定为 MATLAB decimate 缺省的 Chebyshev I 型（8 阶、0.05 dB、0.8/r）；不实现 FIR / 自定义阶数","validation"),A("edges","两端按 MATLAB filtfilt 的奇对称延拓；两端输出取决于该约定","caller")],
 "exactness":{"class":"approximate","bound_kind":"a_priori"},
 "postconditions":["all_finite","length_consistent"]}
GUARDS["signal.rate.decimate"]={"all_finite":["/y"],"length_consistent":["/y","/r","/input_length","/output_length","/channels"]}
COVERAGE["signal.rate.decimate"]={"all_finite":"full","length_consistent":"full"}
# v0.4.66: ellip (10.95)
RECEIPT["signal.design.ellip"]={"method_id":"aeoi:ellip:prototype-zpk-bilinear",
 "assumptions":[A("spec_from_user","阶数、类型、Rp、Rs 与截止频率（通带边缘，含单位）来自用户","validation"),A("below_nyquist","数字：截止频率低于 Nyquist","error:E.DOMAIN.ABOVE_NYQUIST"),A("rs_gt_rp","0 < Rp < Rs（椭圆滤波器要求）","error:E.VALIDATION.RANGE"),A("ba_accuracy","b/a 多项式形式未失去精度（否则用 sos 或 zpk）","warning:W.NUMERICAL.ILL_CONDITIONED")],
 "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["stable","edge_gain","sos_consistent","all_finite"]}
GUARDS["signal.design.ellip"]=GUARDS["signal.design.butter"]
COVERAGE["signal.design.ellip"]={"stable":"full","edge_gain":"full","sos_consistent":"test_points","all_finite":"full"}
# v0.4.67: nichols (10.96)
RECEIPT["control.lti.nichols"]={"method_id":"aeoi:nichols:freq-pipeline+bode-phase",
 "assumptions":LTI_A+[A("siso","系统为 SISO（单输入单输出）","error:E.DOMAIN.MIMO_NOT_SUPPORTED"),A("grid","频率网格与单位为调用方所需（rad/s 或 Hz），与 bode 同一规则","caller"),A("no_pole_on_grid","频点不落在极点上","warning:W.NUMERICAL.NEAR_POLE"),A("phase","相位展开 / 分支中心按 phase 选项；缺省 unwrap = true、center = 0，与 bode 相同","validation")],
 "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["all_finite","frequencies_strictly_increasing"]}
GUARDS["control.lti.nichols"]={"all_finite":["/magnitude_db","/phase_deg","/h"],"frequencies_strictly_increasing":["/w"]}
COVERAGE["control.lti.nichols"]={"all_finite":"full","frequencies_strictly_increasing":"full"}
RECEIPT[PDE]={"method_id":"aeoi:pdepe:finite-volume-bdf",
 "assumptions":[A("parabolic","c 正且通量随梯度递增，解光滑","caller"),A("mesh","空间网格足以分辨解，时间误差估计不含空间误差","caller")],
 "exactness":{"class":"approximate","bound_kind":"a_posteriori_heuristic"},"postconditions":["initial_consistent","time_consistent","space_consistent","all_finite"]}
COVERAGE[PDE]={"space_consistent":"sampled","initial_consistent":"full","time_consistent":"sampled","all_finite":"full"}
GUARDS[PDE]={"space_consistent":["/u"],"initial_consistent":["/u"],"time_consistent":["/u"],"all_finite":["/u","/time_error_estimate","/space_error_estimate"]}
for op,c in COVERAGE.items(): RECEIPT[op]["coverage"]=c
for op,g in GUARDS.items(): RECEIPT[op]["guards"]=g
# v0.4.27: post-conditions that may be JSON null ("not applicable") when the profile says so (open question 26).
NA_ALLOWED={
 "interp.grid.interp1":["spline_c2","local_bounds"],
 "interp.grid.spline":["spline_c2","local_bounds"],
 "stats.distribution.eval":["complement_consistent","inverse_consistent"],
 "stats.test.ttest":["decision_consistent"],
 "interp.grid.interp2":["local_bounds","pieces_interpolate"],
 "linalg.decomp.eig":["orthonormal"],
 "signal.design.butter":["sos_consistent"],
 "signal.design.cheby1":["sos_consistent"],
 "signal.design.cheby2":["sos_consistent"],
 "signal.design.ellip":["sos_consistent"],
 "control.math.care":["X_psd"],      # v0.4.31 AR-5: X ⪰ 0 is a theorem only for a PSD joint weight
 "control.math.dare":["X_psd"],
 "control.lti.nyquist":["winding_consistent"],   # v0.4.36 NQ-6: MIMO, or the curve passes through −1
 "control.lti.dcgain":["residual_small","freqresp_agrees"],   # DG-3/DG-4: tf/zpk have no linear solve; no finite channel to compare
 "linalg.decomp.schur":["orthogonal","unitary"],  # v0.4.38: orthogonal only for form=real, unitary only for form=complex,
 "signal.design.fir1":["linear_phase","passband_gain"],  # FI-6: periodic window / scale=false / non-palindromic custom
 "signal.spectral.xcorr":["normalized_bounded"],
 "stats.describe.cov":["positive_semidefinite","correlation_bounded"],   # CC-6: PSD only when all entries finite; bounded only for correlation   # XC-5: only for scale = normalized
}
for op,names in NA_ALLOWED.items():
    RECEIPT[op]["na_allowed"]=names
# v0.4.49 E-11c: where a non-finite value ("NaN", "Inf", "-Inf") in the result is a legitimate answer. Anywhere
# else the framework fails the post-condition result_finite and lists the field as unreliable. Found by running
# every golden request and example (scan in CHANGELOG v0.4.49); each entry names the profile reason.
NONFINITE_ALLOWED={
 "calculus.quadrature.integral":["/limits"],            # echoes infinite limits (IN-1)
 "calculus.quadrature.integral2":["/limits"],           # IG-1
 "control.analysis.margin":["/gain_margin","/gain_margin_db","/phase_crossover_frequency","/phase_margin","/gain_crossover_frequency","/stability_margin","/stability_margin_frequency"],  # no crossing → Inf
 "control.analysis.loopsens":["/margins"],               # the same margins
 "control.design.pidtune":["/achieved/gain_margin","/achieved/gain_margin_db"],
 "control.lti.dcgain":["/dcgain"],                       # integrator → ±Inf, 0/0 → NaN (DG-2)
 "control.lti.poles_zeros":["/dcgain","/damping_ratio"],
 "control.lti.bode":["/magnitude","/phase"],             # frequency on a zero: −Inf dB, NaN phase (ZERO_ON_GRID)
 "control.lti.nichols":["/magnitude_db","/phase_deg"],   # same zero-on-grid convention as bode (ZERO_ON_GRID)
 "control.lti.balreal":["/g"],                           # unstable / boundary modes: Inf (BL-3)
 "signal.design.freqz":["/magnitude_db","/phase","/error_bound"],
 "fit.poly.polyval":["/condition"],                       # p(t) = 0 → Inf
 "interp.grid.interp1":["/yq"],                           # extrapolation = nan
 "interp.grid.spline":["/yq","/dyq","/d2yq"],
 "interp.grid.interp2":["/vq"],
 "linalg.decomp.svd":["/cond2"],                          # singular → Inf
 "linalg.decomp.geig":["/values"],                        # β=0 → Inf / NaN (singular B or pencil)
 "linalg.matrix.cond":["/cond","/relative_error_estimate"],
 "linalg.matrix.det":["/det","/log_abs_det","/relative_error_estimate"],
 "optim.linear.linprog":["/bounds_used"],                 # echoed infinite bounds
 "optim.linear.intlinprog":["/bounds_used/lb","/bounds_used/ub"],  # echoed infinite bounds
 "optim.lsq.lsqlin":["/bounds_used"],
 "optim.lsq.lsqnonlin":["/bounds_used"],
 "fit.nonlinear.lsqcurvefit":["/bounds_used"],
 "optim.quadratic.quadprog":["/bounds_used"],
 "signal.measure.findpeaks":["/min_peak_height_effective"],  # −Inf when no threshold
 "stats.describe.cov":["/matrix","/means"],               # nanflag = includenan
 "stats.describe.histcounts":["/edges"],                  # user-given infinite edges
 "stats.describe.moments":["/mean","/std","/var","/skewness","/kurtosis","/mode"],  # includenan / empty after omitnan; 0/0 for constant data
 "stats.describe.quantile":["/median","/quantiles"],
 "stats.regression.regress":["/r","/rint","/stats","/stats_vector","/t","/p_values"],  # skipped rows; p = 1; exact fit
 "stats.regression.fitlm":["/t","/p_values","/r_squared","/adjusted_r_squared","/f_statistic","/f_p_value"],  # exact fit / constant response
 "stats.distribution.eval":["/values","/support"],    # inv at p = 0, 1; infinite x; NaN in, NaN out; unbounded support
 "stats.test.ttest":["/ci","/p","/tstat"],
 "stats.multivariate.pca":["/score","/tsquared","/explained"],      # NaN rows reinserted; all-zero data               # one-sided intervals; zero variance
}
for op,ptrs in NONFINITE_ALLOWED.items():
    RECEIPT[op]["nonfinite_allowed"]=ptrs
def _bump_minor(v):
    a,b,c=v.split(".")
    return f"{a}.{int(b)+1}.{c}"
# v0.4.27 (open question 25A): all operators that passed the 5-platform + wasm bit-identity
# pipeline on v0.4.26-draft main (run 46195046155: 1421/1421, 0 differ; wasm pages run
# 45887937391: 1570/1570) bump MINOR and declare bitwise (G-2, V-3a keeps golden dirs).
# v0.4.34 (E-11b, open question 33a): equation-residual post-condition and residual error for lqr, dlqr,
# lyap (MINOR, G-2: new check, new error path); care, kalman PATCH (G-3: PBH diagnostics now from the shared
# sysalg::pbh, ≤ 1 ulp in trust.condition; kalman's missing residual error fixed). dare unchanged.
def _bump_patch(v):
    a,b,c=v.split(".")
    return f"{a}.{b}.{int(c)+1}"
# v0.4.36 (NQ-2, X-4c): margin's closed_loop_stable and loopsens' closed_loop_stable use the shared boundary band
# (freq_pipeline::strictly_stable); pidtune consumes loopsens. PATCH (G-3): outputs change only for closed-loop roots
# within 1e-8 of the imaginary axis / unit circle (no golden case affected, bitwise checked).
EXTRA_BUMP={"control.design.lqr":_bump_minor,"control.design.dlqr":_bump_minor,"control.math.lyap":_bump_minor,
            "control.math.care":_bump_patch,"control.design.kalman":_bump_patch,
            "control.analysis.margin":_bump_patch,"control.analysis.loopsens":_bump_patch,"control.design.pidtune":_bump_patch}
# v0.4.42 (second implementation round 5): gains from the returned solution (LQ-3/LQ-4, AR-1, DR-1, KF-8),
# NQ-5 full D-contour, QP-3 wording. PATCH (G-3). The manifests were bumped by hand in v0.4.42; recorded here
# (v0.4.43) so that this script stays the single source of the manifests.
EXTRA_BUMP_42={op:_bump_patch for op in ("control.design.lqr","control.design.dlqr","control.math.dare","control.lti.nyquist",
               "optim.quadratic.quadprog","control.math.care","control.design.kalman")}
# v0.4.47: ode.ivp.solve gains the optional input `method` and the output echo `method` — MINOR (G-2).
EXTRA_BUMP_47={"ode.ivp.solve":_bump_minor}
# v0.4.52: moments gains skewness / kurtosis / mode (+ bias_correction), pwelch gains method = periodogram — MINOR (G-2).
EXTRA_BUMP_52={"stats.describe.moments":_bump_minor,"signal.spectral.pwelch":_bump_minor}
# v0.4.53: fft gains dimension / n2 (+ frequency_row), interp1 and spline gain method = makima — MINOR (G-2).
EXTRA_BUMP_53={"signal.spectral.fft":_bump_minor,"interp.grid.interp1":_bump_minor,"interp.grid.spline":_bump_minor}
# v0.4.56: the shared Schur kernel (lti::schur_robust / kernels::schur) now deflates with LAPACK dlahqr's
# two-step test (classical + Ahues–Tisseur) and scales inputs outside [2^-450, 2^450] by a power of two.
# Bug fix with results inside the old tolerance class — PATCH (G-3) for every operator that reaches the kernel
# (found by tracing all golden and example requests; most results are bitwise unchanged).
# v0.4.57 review (GG-2, GG-3): geig scales A and B separately (pencils with an extreme ‖A‖/‖B‖ no longer
# overflow or lose their eigenvectors), complex pairs are exact conjugates sharing one beta, and a NaN residual
# fails residual_small. PATCH (G-3): ordinary results change only in the last bits of the pair members.
EXTRA_BUMP_57={"linalg.decomp.geig":_bump_patch}
# v0.4.60 review (RE-2, RE-4): residue evaluates simple-pole residues directly (componentwise accurate) and
# judges the reconstruction relative to the summed terms. PATCH (G-3).
EXTRA_BUMP_61={"fit.poly.residue":_bump_patch}
# v0.4.63 (author 2026-12-16, MATLAB conventions): intlinprog accepts an empty intcon (LP); deconv keeps u's
# leading zeros (MATLAB lengths); residue groups poles like MATLAB mpoles (1e-3) without the cluster flag.
# Results change for some inputs: MINOR (G-2 / G-4).
def _bump_minor_reset(v):  # SemVer: MINOR resets PATCH (residue 0.5.1 → 0.6.0)
    a,b,c=v.split(".")
    return f"{a}.{int(b)+1}.0"
EXTRA_BUMP_63={"optim.linear.intlinprog":_bump_minor_reset,"fit.poly.deconv":_bump_minor_reset,"fit.poly.residue":_bump_minor_reset}
# v0.4.68 review of batches 26–30 (G-3 PATCH, bug fixes inside the old tolerance class):
# - balreal / minreal: minimality and the Kalman decomposition use the controllability staircase
#   (sysalg::ctrb_staircase) instead of the Krylov-matrix rank, which was not scale invariant;
# - logm (and d2c through it): a real matrix without negative real eigenvalues gets a real logarithm;
# - timeresp::hold divides a dominant B·h block by a power of two (c2d, lsim, step, impulse, stepinfo, d2c);
# - ctrb_obsv: Krylov overflow is reported as E.NUMERICAL.OVERFLOW instead of a caught panic.
EXTRA_BUMP_68={op:_bump_patch for op in ("control.lti.balreal","control.lti.minreal","linalg.func.logm","control.lti.d2c",
    "control.lti.c2d","control.lti.lsim","control.lti.step","control.lti.impulse","control.lti.stepinfo","control.analysis.ctrb_obsv")}
# v0.5.1 (batch 31, BMD prerequisite): lsqnonlin / lsqcurvefit gain lb / ub (optional bounds,
# active set and projected KKT post-condition) — MINOR (G-2); base after the generic loop is 0.5.0.
EXTRA_BUMP_70={"optim.lsq.lsqnonlin":_bump_minor_reset,"fit.nonlinear.lsqcurvefit":_bump_minor_reset}
# v0.5.2 (batch 31b, BMD prerequisite review): column scaling (Marquardt), x0 / p0 projection
# with W.VALIDATION.INITIAL_CLAMPED, and lambda.lower / lambda.upper — MINOR 0.6.0 → 0.7.0.
EXTRA_BUMP_72={"optim.lsq.lsqnonlin":_bump_minor_reset,"fit.nonlinear.lsqcurvefit":_bump_minor_reset}
# v0.5.3 (v0.5.2 review): scale-invariant stopping (residual-scale and variable-scale invariant;
# residual + scaled-gradient reduction relative to x0, componentwise relative step) — 0.7.0 → 0.8.0.
EXTRA_BUMP_74={"optim.lsq.lsqnonlin":_bump_minor_reset,"fit.nonlinear.lsqcurvefit":_bump_minor_reset}
# v0.5.4 (v0.5.3 review): BMD-7 candidate-dependent profile likelihood (0.6.0 -> 0.7.0);
# lsq MINPACK step test without .max(1.0) & Higham ||D_F x_F||_2 in eta_s (0.8.0 -> 0.9.0).
EXTRA_BUMP_75={
    "stats.doseresponse.bmd": _bump_minor_reset,
    "optim.lsq.lsqnonlin": _bump_minor_reset,
    "fit.nonlinear.lsqcurvefit": _bump_minor_reset,
}
# v0.4.67 (batch 30): lsim gains the initial-state response form (u omitted + x0) — MINOR (G-2),
# 0.5.1 → 0.6.0 (after the generic loop's 0.4.0 → 0.5.0 and EXTRA_BUMP_56's PATCH).
EXTRA_BUMP_67={"control.lti.lsim":_bump_minor_reset}
EXTRA_BUMP_56={op:_bump_patch for op in (
    "control.analysis.ctrb_obsv",
    "control.analysis.loopsens",
    "control.analysis.margin",
    "control.design.dlqr",
    "control.design.kalman",
    "control.design.lqr",
    "control.design.pidtune",
    "control.design.place",
    "control.lti.bode",
    "control.lti.c2d",
    "control.lti.convert",
    "control.lti.dcgain",
    "control.lti.impulse",
    "control.lti.lsim",
    "control.lti.nyquist",
    "control.lti.poles_zeros",
    "control.lti.step",
    "control.lti.stepinfo",
    "control.math.care",
    "control.math.dare",
    "control.math.lyap",
    "fit.poly.roots",
    "linalg.decomp.eig",
    "linalg.decomp.schur",
    "linalg.func.logm",
    "linalg.func.sqrtm",
    "signal.filter.filter",
    "signal.filter.filtfilt",
)}
# Explicit unit metadata is opt-in and never supplies defaults to old requests.
with open("schemas/units.json", encoding="utf-8") as source:
    unit_groups=json.load(source)
def unit_codes(*groups):
    return {"type":"string","enum":["unknown", *[code for g in (groups or unit_groups) for code in unit_groups[g]]]}
def channels():
    return {"type":"array","minItems":1,"items":unit_codes()}
unit_fields={
    "stats.doseresponse.bmd":{"dose":unit_codes("ratio","mass","mass_per_body_mass","dose_rate","concentration","molarity"),"response":unit_codes()},
    PDE:{"x":unit_codes("length","ratio"),"t":unit_codes("time","ratio"),"u":unit_codes()},
    "control.design.lqr":{"state":channels(),"input":channels()},
    "control.lti.step":{"state":channels(),"input":channels(),"output":channels()},
}
for op,(m,i,o) in ALL_OPS.items():
    m["version"]=_bump_minor(m["version"])
    if op in EXTRA_BUMP: m["version"]=EXTRA_BUMP[op](m["version"])
    if op in EXTRA_BUMP_42: m["version"]=EXTRA_BUMP_42[op](m["version"])
    if op in EXTRA_BUMP_47: m["version"]=EXTRA_BUMP_47[op](m["version"])
    if op in EXTRA_BUMP_52: m["version"]=EXTRA_BUMP_52[op](m["version"])
    if op in EXTRA_BUMP_53: m["version"]=EXTRA_BUMP_53[op](m["version"])
    if op in EXTRA_BUMP_56: m["version"]=EXTRA_BUMP_56[op](m["version"])
    if op in EXTRA_BUMP_57: m["version"]=EXTRA_BUMP_57[op](m["version"])
    if op in EXTRA_BUMP_61: m["version"]=EXTRA_BUMP_61[op](m["version"])
    if op in EXTRA_BUMP_63: m["version"]=EXTRA_BUMP_63[op](m["version"])
    if op in EXTRA_BUMP_67: m["version"]=EXTRA_BUMP_67[op](m["version"])
    if op in EXTRA_BUMP_68: m["version"]=EXTRA_BUMP_68[op](m["version"])
    if op in EXTRA_BUMP_70: m["version"]=EXTRA_BUMP_70[op](m["version"])
    if op in EXTRA_BUMP_72: m["version"]=EXTRA_BUMP_72[op](m["version"])
    if op in EXTRA_BUMP_74: m["version"]=EXTRA_BUMP_74[op](m["version"])
    if op in EXTRA_BUMP_75: m["version"]=EXTRA_BUMP_75[op](m["version"])
    if op=="ode.ivp.solve": m["version"]=_bump_minor_reset(m["version"])
    # v0.5.7: E-12 evidence scope is visible on the wire.
    if op in (BV, PDE, "control.lti.lsim", "control.design.pidtune", "optim.scalar.fminbnd", "optim.local.fminsearch"):
        m["version"]=_bump_minor_reset(m["version"])
    if op in (BV, PDE): m["version"]=_bump_minor_reset(m["version"])
    if op in unit_fields:
        m["version"]=_bump_minor_reset(m["version"])
        fields=unit_fields[op]
        declaration={"type":"object","additionalProperties":False,"properties":fields,"required":list(fields),
                     "description":"原始数值使用的单位，1 表示无量纲，unknown 表示未知。状态空间模型按通道列出。"}
        i["properties"]["units"]=o["properties"]["units"]=declaration
        if op=="control.lti.step":
            o["properties"]["y"]["oneOf"].append({"type":"object","additionalProperties":False,
                "required":["channel_units","value"],"properties":{"channel_units":channels(),"value":{"$ref":C+"Matrix"}}})
    m["determinism"]="bitwise"
    cred=m.get("credentials")
    if isinstance(cred,str) and "/credentials" in cred:
        m["credentials"]=f"aeoi://operators/{op}/{m['version']}/credentials"
    m["receipt"]=RECEIPT[op]
    if "E.VALIDATION.METHOD_UNAVAILABLE" not in m["errors"]: m["errors"].append("E.VALIDATION.METHOD_UNAVAILABLE")  # v0.4 3.14, every operator (v0.2 dicts bypass man())
    d=f"examples/{op}/"; w(d+"manifest.json",m); w(d+"input.schema.json",i); w(d+"output.schema.json",o)
print("ok")
