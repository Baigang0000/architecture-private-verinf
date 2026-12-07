"""CPU T9 constraint reference: one indexed matmul, sorted once in round 1.

Permutation binding uses cubic tuple compression and a LogUp inverse-sum
identity. Private prefix reads use round-1 one-hot position selectors, an
exact O(E*T*d) reference. A public read_backend='network' option composes
the exact switching-network repair (doc 12) with the same prefix recurrence.
The old projected read-LogUp and its 15% cost estimate are withdrawn.
"""
import random
import json
from claims import Var, Lin, Quad
from field import P, hash_bytes, op_vec, challenge, finv


def model(T=5, E=4, d=3, n=2, seed=7):
    rng = random.Random(seed)
    indices = [rng.randrange(E) for _ in range(T)]
    # Leave at least one expert empty in the standard test fixture.
    indices = [e % max(1, E-1) for e in indices]
    x = [rng.randrange(1, 9) for _ in range(T*d)]
    w = [rng.randrange(1, 9) for _ in range(E*d*n)]
    y = [sum(x[t*d+k] * w[indices[t]*d*n+k*n+j] for k in range(d)) % P
         for t in range(T) for j in range(n)]
    tok = sorted(range(T), key=lambda t: (indices[t], t))
    exp = [indices[t] for t in tok]
    counts = [indices.count(e) for e in range(E)]
    bounds = [0]
    for c in counts:
        bounds.append(bounds[-1]+c)
    p1 = {'X': x, 'Y': y, 'W': w, 'tok': tok, 'exp': exp,
          'route': [int(indices[t] == e) for t in range(T) for e in range(E)],
          'Xt': [x[t*d+k] for t in tok for k in range(d)],
          'Yt': [y[t*n+j] for t in tok for j in range(n)],
          'bounds': bounds,
          'dsel': [int(v == exp[j+1]-exp[j]) for j in range(T-1) for v in range(E)],
          'bsel': [int(j == b) for b in bounds for j in range(T+1)]}
    return {'T': T, 'E': E, 'd': d, 'n': n}, p1


def committed_seed(p1):
    # Values and names, not a polynomial-hash surrogate with movable boundaries.
    return hash_bytes(json.dumps(p1, sort_keys=True, separators=(',', ':')).encode(), b'T9-round1')


def compile_instance(shape, p1, s_op, read_backend='one_hot'):
    """Compile from shape/seed alone and compute all round-2 reference values.

    p1 supplies witness VALUES only; it never controls allocation or constraints.
    Returns (variables, linears, quadratics, full_witness).
    """
    if read_backend not in ('one_hot', 'network'):
        raise ValueError('unknown public read backend')
    T, E, d, n = (shape[k] for k in ('T', 'E', 'd', 'n'))
    if min(T, E, d, n) < 1:
        raise ValueError('positive public caps required')
    if T >= P or E >= P or 2*(E-1) >= P:
        raise ValueError('routing counts or sorted differences can wrap in the field')
    vs, lin, quad, wit = [], [], [], dict(p1)
    def V(name, block, length, values=None):
        vs.append(Var(name, block, length))
        if values is not None:
            wit[name] = [int(x) % P for x in values]
        return name
    def L(terms, rhs=0):
        lin.append(Lin(terms, rhs))
    def boolean(name, size):
        quad.append(Quad(name, name, name, -1, size))
    for name, size in [('X',T*d), ('Y',T*n), ('W',E*d*n), ('tok',T), ('exp',T),
                       ('route',T*E), ('Xt',T*d), ('Yt',T*n), ('bounds',E+1),
                       ('dsel',(T-1)*E), ('bsel',(E+1)*(T+1))]:
        # Avoid a zero-row variable at T=1; no dsel constraints in that case.
        if size and (name != 'bsel' or read_backend == 'one_hot'):
            V(name, 1, size)
    boolean('route', T*E)
    eorig = V('eorig', 2, T, [sum(e*p1['route'][t*E+e] for e in range(E)) for t in range(T)])
    for t in range(T):
        L([('route',t*E+e,1) for e in range(E)], 1)
        L([(eorig,t,1)] + [('route',t*E+e,-e) for e in range(E)])
    L([('bounds',0,1)])
    L([('bounds',E,1)], T)
    for e in range(E):
        L([('bounds',e+1,1), ('bounds',e,-1)] + [('route',t*E+e,-1) for t in range(T)])
    if T > 1:
        boolean('dsel', (T-1)*E)
        for j in range(T-1):
            L([('dsel',j*E+v,1) for v in range(E)], 1)
            L([('exp',j+1,1), ('exp',j,-1)] + [('dsel',j*E+v,-v) for v in range(E)])

    # Row projections fixed by the round-1 matrices.
    rx, ry = op_vec(s_op, 't9:px', d), op_vec(s_op, 't9:py', n)
    for src, dst, width, rho in [('X','px',d,rx), ('Xt','pxt',d,rx),
                                  ('Y','py',n,ry), ('Yt','pyt',n,ry)]:
        V(dst, 2, T, [sum(p1[src][t*width+k]*rho[k] for k in range(width)) for t in range(T)])
        for t in range(T):
            L([(dst,t,1)] + [(src,t*width+k,-rho[k]) for k in range(width)])
    beta = challenge(s_op, 't9:beta', 0)
    alpha = challenge(s_op, 't9:alpha', 0)
    powers = [pow(beta,i,P) for i in range(4)]
    V('one', 1, T, [1]*T)
    for t in range(T):
        L([('one',t,1)], 1)
    for tag, ids, exps, xp, yp in [('orig',None,eorig,'px','py'), ('sort','tok','exp','pxt','pyt')]:
        keys = [(alpha - ((t if ids is None else p1[ids][t]) +
                powers[1]*wit[exps][t]+powers[2]*wit[xp][t]+powers[3]*wit[yp][t])) % P
                for t in range(T)]
        if 0 in keys:
            raise ValueError('LogUp challenge pole; retry session at toy scale')
        key, inv = tag+'_key', tag+'_inv'
        V(key, 2, T, keys); V(inv, 2, T, [finv(k) for k in keys])
        for t in range(T):
            terms = [(key,t,1),(exps,t,powers[1]),(xp,t,powers[2]),(yp,t,powers[3])]
            if ids is not None:
                terms.append((ids,t,1))
            L(terms, alpha - (t if ids is None else 0))
        quad.append(Quad(key,inv,'one',-1,T))
    L([('orig_inv',t,1) for t in range(T)] + [('sort_inv',t,-1) for t in range(T)])

    rho, lam = op_vec(s_op,'t9:rho',n), op_vec(s_op,'t9:lam',T)
    prefix = [0]*d
    for j in range(T):
        prefix += [(prefix[j*d+k]+lam[j]*p1['Xt'][j*d+k]) % P for k in range(d)]
    V('prefix',2,(T+1)*d,prefix)
    for k in range(d):
        L([('prefix',k,1)])
    for j in range(T):
        for k in range(d):
            L([('prefix',(j+1)*d+k,1),('prefix',j*d+k,-1),('Xt',j*d+k,-lam[j])])

    if read_backend == 'one_hot':
        # Exact local read normalization: select a committed POSITION before
        # challenges, then multiply by the deterministic prefix in round 2.
        boolean('bsel',(E+1)*(T+1))
        for e in range(E+1):
            L([('bsel',e*(T+1)+j,1) for j in range(T+1)],1)
            L([('bounds',e,1)] + [('bsel',e*(T+1)+j,-j) for j in range(T+1)])
        size=(E+1)*(T+1)*d
        sp, pp = [], []
        for e in range(E+1):
            for j in range(T+1):
                for k in range(d):
                    sp.append(p1['bsel'][e*(T+1)+j]); pp.append(prefix[j*d+k])
        V('selrep',1,size,sp); V('prefrep',2,size,pp)
        V('readprod',2,size,[a*b % P for a,b in zip(sp,pp)])
        quad.append(Quad('selrep','prefrep','readprod',-1,size))
        reads=[]
        for e in range(E+1):
            for k in range(d):
                terms=[]
                for j in range(T+1):
                    at=(e*(T+1)+j)*d+k
                    L([('selrep',at,1),('bsel',e*(T+1)+j,-1)])
                    L([('prefrep',at,1),('prefix',j*d+k,-1)])
                    terms.append(('readprod',at,-1))
                reads.append(sum(wit['readprod'][(e*(T+1)+j)*d+k] for j in range(T+1)) % P)
                L([('read',e*d+k,1)] + terms)
        V('read',2,(E+1)*d,reads)
    else:
        from private_reads import compile_reads
        rvs, rlin, rquad, rwit = compile_reads(
            [prefix[j*d:(j+1)*d] for j in range(T+1)], p1['bounds'])
        rename = lambda name: 'reader.'+name
        for v in rvs:
            V(rename(v.name), v.block, v.length, rwit[v.name])
        for constraint in rlin:
            L([(rename(v), i, c) for v, i, c in constraint.terms], constraint.rhs)
        for q in rquad:
            quad.append(Quad(rename(q.x),rename(q.y),rename(q.z),q.a,q.extent))
        for e in range(E+1):
            L([('reader.index',e,1),('bounds',e,-1)])
        for i in range((T+1)*d):
            L([('reader.table',i,1),('prefix',i,-1)])
        reads = rwit['read']
        V('read',2,(E+1)*d,reads)
        for i in range((E+1)*d):
            L([('read',i,1),('reader.read',i,-1)])
    h=[sum(p1['W'][e*d*n+k*n+j]*rho[j] for j in range(n)) % P
       for e in range(E) for k in range(d)]
    c=[(reads[(e+1)*d+k]-reads[e*d+k]) % P for e in range(E) for k in range(d)]
    V('h',2,E*d,h); V('c',2,E*d,c); V('prod',2,E*d,[a*b % P for a,b in zip(h,c)])
    for e in range(E):
        for k in range(d):
            at=e*d+k
            L([('h',at,1)] + [('W',e*d*n+k*n+j,-rho[j]) for j in range(n)])
            L([('c',at,1),('read',(e+1)*d+k,-1),('read',e*d+k,1)])
    quad.append(Quad('c','h','prod',-1,E*d))
    L([('prod',i,1) for i in range(E*d)] +
      [('Yt',t*n+j,-lam[t]*rho[j]) for t in range(T) for j in range(n)])
    return vs, lin, quad, wit
