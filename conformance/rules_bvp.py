"""Independent checks for the golden BVP families (CF-6)."""
import numpy as np

def rule_bvp(case,env,manifest,req=None,expected=None):
    q=req or case["request"]
    e=expected or case["expected"]
    r=env["result"]
    x=np.asarray(r["mesh"])
    y=np.asarray(r["y"])
    p=np.asarray(r["yp"])
    tol=q.get("tol",1e-4)
    n=len(q["rhs"])
    out=[]
    def check(label,ok):
        out.append((label+" [10.99]",bool(ok),None,None,""))
    valid=(y.shape==p.shape==(len(x),n) and np.all(np.diff(x)>0)
           and np.all(np.isin(q["mesh"],x)) and x[0]==q["mesh"][0] and x[-1]==q["mesh"][-1]
           and r["method"]=="lobatto3a" and r["tol"]==tol)
    check("BVP mesh and method",valid)
    if not valid:
        return out
    resonance = case["case_family"] == "resonance"
    rc = r["jacobian_rcond"]
    check("BVP condition diagnostic", 0 < rc <= 1 and (rc < 1e-6) == resonance
          and env["trust"]["checks"]["well_conditioned"] is (not resonance))
    if resonance:
        # Assemble the two Lobatto blocks from the [2/2] Pade propagator,
        # then compute the full inverse norm independently of the LU estimator.
        J = np.zeros((2*len(x), 2*len(x)))
        J[0,0] = J[1,-2] = 1.
        A = np.array([[0., 1.], [-1., 0.]])
        for i, h in enumerate(np.diff(x)):
            D = (1 - h*h/12) * np.eye(2)
            J[2*i+2:2*i+4, 2*i:2*i+4] = np.hstack((-D-h*A/2, D-h*A/2))
        exact = 1/np.linalg.cond(J, 1)
        check("BVP inverse norm estimate", 0.95*exact <= rc <= 4*exact)
        evidence = env["receipt"]["evidence"]
        check("BVP unreliable solution", evidence["claim"] == "unverified"
              and {"/y","/yp"} <= set(evidence.get("unreliable", [])))
        return out
    idx=np.searchsorted(x,q["mesh"])
    check("BVP nodal values",np.allclose(y[idx],e["y"],atol=tol,rtol=tol))
    check("BVP nodal derivatives",np.allclose(p[idx],e["yp"],atol=tol,rtol=tol))
    # Use a different cubic basis from Rust, with benchmark-specific callbacks.
    from scipy.interpolate import CubicHermiteSpline
    if q["rhs"]==["1-cos(8*pi*x)"]:
        f=lambda z,s:(1-np.cos(8*np.pi*z))[:,None]
        bc=[y[0,0]]
    elif q["rhs"]==["x*y1"]:
        f=lambda z,s:z[:,None]*s
        bc=[y[0,0]+y[-1,0]-3]
    elif q["rhs"]==["y2","-exp(y1)"]:
        f=lambda z,s:np.column_stack((s[:,1],-np.exp(s[:,0])))
        bc=[y[0,0],y[-1,0]]
    elif q["rhs"]==["y2","-y1"]:
        f=lambda z,s:np.column_stack((s[:,1],-s[:,0]))
        bc=[y[0,0],y[-1,1]-1]
    elif q["rhs"]==["y2","0"]:
        f=lambda z,s:np.column_stack((s[:,1],0*s[:,0]))
        bc=[y[0,0]-2,y[-1,0]-2]
    else:
        return out
    check("BVP slopes",np.allclose(f(x,y),p,atol=1e-12,rtol=1e-12))
    poly=CubicHermiteSpline(x,y,p)
    from scipy.special import roots_jacobi
    probes=np.r_[.25,.75,(1+roots_jacobi(3,1,1)[0])/2]
    z=(x[:-1,None]+np.diff(x)[:,None]*probes).ravel()
    rhs=f(z,poly(z))
    defect=np.max(abs(poly(z,1)-rhs)/(1+abs(rhs)))
    boundary=np.max(np.abs(bc))
    check("BVP defect",defect<=tol+1e-11 and abs(r["max_defect"]-defect)<=1e-11)
    check("BVP boundary",boundary<=tol and abs(r["boundary_residual"]-boundary)<=1e-12)
    return out
