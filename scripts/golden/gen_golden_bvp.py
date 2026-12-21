"""Independent two-point BVP references via scipy.integrate.solve_bvp."""
from pathlib import Path
import json, numpy as np, scipy
from scipy.integrate import solve_bvp

root = Path(__file__).resolve().parents[2]
op = "ode.bvp.solve"
out = root / "golden" / "mpmath" / op / "0.5.0"
ex = root / "examples" / op
out.mkdir(parents=True,exist_ok=True)
ex.mkdir(parents=True,exist_ok=True)

def write(path,obj):
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+"\n")

def save(name,req,f=None,g=None,error=None):
    case=dict(spec="aeoi/0.4",operator=op,operator_version="0.5.0",case_family=name,request=req,
              reference_env=dict(engine="scipy.integrate.solve_bvp",version=scipy.__version__))
    if error:
        case["expected_error"]=error
    else:
        x=np.array(req["mesh"])
        ref=solve_bvp(f,g,x,np.array(req["guess"],float).T,tol=1e-10,max_nodes=30000)
        assert ref.success,ref.message
        case["expected"]=dict(y=ref.sol(x).T.tolist(),yp=ref.sol(x,1).T.tolist())
    write(out/(name+".json"),case)

q=dict(mesh=[0,0.25,0.5,0.75,1],rhs=["y2","-exp(y1)"],bc=["a1","b1"],guess=[[0,0]]*5)
save("bratu",q,lambda x,y:np.vstack((y[1],-np.exp(y[0]))),lambda a,b:np.array([a[0],b[0]]))
write(ex/"request.json",q)
s=dict(q,mesh=[0,0.15,1],guess=[[1],[1],[2]],rhs=["x*y1"],bc=["a1+b1-3"],tol=1e-5)
save("coupled",s,lambda x,y:x*y,lambda a,b:a+b-3)
write(ex/"request.coupled.json",s)
save("oscillator",dict(q,rhs=["y2","-y1"],bc=["a1","b2-1"],tol=1e-6),
     lambda x,y:np.vstack((y[1],-y[0])),lambda a,b:np.array([a[0],b[1]-1]))
save("flat",dict(q,rhs=["y2","0"],bc=["a1-2","b1-2"]),lambda x,y:np.vstack((y[1],0*y[1])),lambda a,b:np.array([a[0]-2,b[0]-2]))
bad=dict(q,bc=["a1"])
write(ex/"request.error.json",bad)
save("boundary_count",bad,error="E.VALIDATION.SHAPE")
save("mesh_order",dict(q,mesh=[0,0.2,0.2,0.8,1]),error="E.VALIDATION.RANGE")
save("invalid_expression",dict(q,rhs=["y2","y3"]),error="E.VALIDATION.EXPRESSION")
save("singular",dict(q,rhs=["y2","0"],bc=["a1","2*a1"]),error="E.NUMERICAL.NO_CONVERGENCE")
save("guess_shape",dict(q,guess=[[0]]*5),error="E.VALIDATION.SHAPE")

# Quarter-point aliasing regression. Use two independent high-precision
# integrations instead of feeding the same aliased mesh to solve_bvp.
import mpmath as mp
import hashlib
with mp.workdps(70):
    rhs=lambda x: 1-mp.cos(8*mp.pi*x)
    value=mp.quad(rhs,[0,1])
    cross=mp.quadgl(rhs,[mp.mpf(j)/8 for j in range(9)])
    assert abs(value-cross)<mp.mpf("1e-60")
    wave=dict(mesh=[0,1],rhs=["1-cos(8*pi*x)"],bc=["a1"],guess=[[0],[0]])
    case=dict(spec="aeoi/0.4",operator=op,operator_version="0.7.0",case_family="quarter_alias",
              request=wave,reference_env=dict(engine="mpmath",version=mp.__version__,dps=70,
              method="tanh-sinh and composite Gauss-Legendre"),
              expected=dict(y=[[0],[float(value)]],yp=[[float(rhs(0))],[float(rhs(1))]]))
    dest=out.parent/"0.7.0"
    dest.mkdir(exist_ok=True)
    data=json.dumps(case,indent=2,ensure_ascii=False,allow_nan=False)+"\n"
    (dest/(hashlib.sha256(data.encode()).hexdigest()+".json")).write_bytes(data.encode())
    write(ex/"request.oscillatory.json",wave)

# The fundamental matrix at pi is -I. Do not use a discrete pseudo-solution as truth.
with mp.workdps(70):
    transfer = mp.expm(mp.pi * mp.matrix([[0, 1], [-1, 0]]))
    assert abs(transfer[0, 1]) < mp.mpf("1e-65")
    resonance = dict(mesh=[float(mp.pi)*k/10 for k in range(11)], rhs=["y2","-y1"],
                     bc=["a1","b1-1"], guess=[[0,0]]*11)
    dest = out.parent/"0.8.0"
    dest.mkdir(exist_ok=True)
    write(dest/"resonance.json", dict(spec="aeoi/0.4",operator=op,operator_version="0.8.0",
          case_family="resonance",request=resonance,reference_env=dict(engine="mpmath",dps=70),
          expect_postcondition_failed=["well_conditioned"],
          expected=dict(well_conditioned=False),expected_warnings=["W.NUMERICAL.ILL_CONDITIONED"]))
    write(ex/"request.resonance.json",resonance)
