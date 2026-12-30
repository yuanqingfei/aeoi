"""Additional development controls, separate from the P7 regression."""
from collections import Counter
import random
import subprocess

import mpmath as mp
import holdout as h
from blind_cases import OPS, dense
from p7_measure import SERVER, call, check, message


def examples():
    rng = random.Random(7182)
    for i in range(12):
        t = [1e-10,1e-19,1e-16][i%3]
        # Interleave independent symmetric pairs by simultaneous permutation.
        n = 40+4*i
        a = [[0.]*n for _ in range(n)]
        perm = rng.sample(range(n),n)
        ref = []
        for u,v in zip(perm[::2],perm[1::2]):
            x = rng.randint(-128,128)/16
            y = rng.randint(1,63)/64
            a[u][u] = a[v][v] = x
            a[u][v] = a[v][u] = y
            ref.extend([mp.mpf(x)+y,mp.mpf(x)-y])
        yield "eig",dict(A=dense(a),vectors=False,target_relative_error=t),ref
        # Four terms, three rings from (u-2)(u+1)(u-3), u=z^k.
        k = 14+i
        p = [0.]*(3*k+1)
        p[::k] = [1.,-4.,1.,6.]
        ref = [mp.root(y,k)*mp.expjpi(mp.mpf(2*j)/k) for y in (2,-1,3) for j in range(k)]
        if any(abs((z**k-2)*(z**k+1)*(z**k-3))>mp.mpf("1e-95") for z in ref):
            raise ValueError("Root residual")
        yield "roots",dict(p=dense(p),target_relative_error=t),ref


if __name__=="__main__":
    counts = Counter()
    with mp.workdps(120), subprocess.Popen([SERVER],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        for i,(op,args,ref) in enumerate(examples()):
            _,(env,_) = call(proc,message(dict(id=i,params=dict(name=OPS[op],arguments=args))))
            out = env["result"][h.FIELDS[op]]["data"]
            values = [mp.mpc(*z) if isinstance(z,list) else mp.mpf(z) for z in out]
            met = h.match(values,ref,mp.mpf(args["target_relative_error"]))
            verdict = check(env)["verdict"]
            if verdict!="inconclusive" and met!=(verdict=="satisfied"):
                raise ValueError((op,i,verdict,met))
            counts[op,verdict] += 1
        proc.stdin.close()
        if proc.wait(timeout=30):
            raise RuntimeError("Server failed")
    print(counts)
