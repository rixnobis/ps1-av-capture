#!/usr/bin/env python3
"""Impedance of a solder-mask coated L1 trace over L2 on JLC04161H-3313A, by a 2D finite-difference solve.

Height 0.2064 mm, Er 4.3 (the value JLC's solver uses for this stackup), copper 0.035 mm, mask 0.0152 mm at Er 3.8.
A second argument to z0() puts GND copper beside the trace at that gap. Human-driven, a design figure.
"""
import numpy as np, scipy.sparse as sp, scipy.sparse.linalg as sl
def z0(w,gap=None,h=.2064,er=4.3,t=.035,d=.0086):
    X=3.0;Y=2.0;nx=int(X/d)|1;h_=int(round(h/d));t_=int(round(t/d));ny=int(Y/d);cx=nx//2;hw=w/2/d
    m=max(1,int(round(.0152/d)))
    def C(ec):
        e=np.ones((nx,ny));  # cell permittivity
        if ec:
            e[:,:h_]=er
            i=np.arange(nx); on=np.abs(i-cx)<=hw+m; e[:,h_:h_+m]=3.8; e[on,h_:h_+t_+m]=3.8
        V=np.full((nx,ny),np.nan); V[:,0]=0;V[:,-1]=0;V[0,:]=0;V[-1,:]=0
        i=np.arange(nx); V[np.abs(i-cx)<=hw, h_:h_+t_+1]=1
        if gap:
            V[np.abs(i-cx)>=hw+gap/d, h_:h_+t_+1]=0
        free=np.isnan(V);idx=-np.ones(V.shape,int);idx[free]=np.arange(free.sum())
        r,c,v=[],[],[];b=np.zeros(free.sum());diag=np.zeros(free.sum())
        P=np.argwhere(free);k=idx[free]
        for dx,dy in((1,0),(-1,0),(0,1),(0,-1)):
            q=P+[dx,dy]; ee=(e[P[:,0],P[:,1]]+e[q[:,0],q[:,1]])/2; diag+=ee
            qi=idx[q[:,0],q[:,1]];f=qi>=0
            r.append(k[f]);c.append(qi[f]);v.append(-ee[f]); b[k[~f]]+=ee[~f]*V[q[~f,0],q[~f,1]]
        A=sp.csr_matrix((np.concatenate(v+[diag]),(np.concatenate(r+[k]),np.concatenate(c+[k]))))
        V[free]=sl.spsolve(A,b)
        ex=(e[1:,:]+e[:-1,:])/2;ey=(e[:,1:]+e[:,:-1])/2
        return (ex*np.diff(V,axis=0)**2).sum()+(ey*np.diff(V,axis=1)**2).sum()
    c1,c0=C(True),C(False); return 376.73/np.sqrt(c1*c0)
print('check 50 ohm-ish 0.36:',round(z0(.36),1))
for w in (.15,.2): print(w,round(z0(w),1),'with fill 0.15 mm away',round(z0(w,.15),1),'0.4 mm',round(z0(w,.4),1))
