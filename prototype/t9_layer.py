"""Complete fixed-point top-1 layer reference for the shared T9 theorem.

One permutation check, one combined X/H prefix reader, and three fused pins.
Range and activation membership are exact one-hot constraints at toy scale.
The public graph below is a small quantized-SiLU fixture, NOT VerInf's native
SiLU registry. This composes the theorem's interfaces without claiming native
SwiGLU integration or the optimized slot count of an eventual implementation.
"""
import random
from claims import Var, Lin, Quad
from field import P, op_vec, challenge, finv
from private_reads import compile_reads


# floor(a / (1 + exp(-a/4))) for signed four-bit integer a, frozen as a
# public finite graph. The proof certifies membership, not approximation error.
ACTIVATION = tuple(zip(range(-8, 8), (-1, -2, -2, -2, -2, -1, -1, -1,
                                      0, 0, 1, 2, 2, 3, 4, 5)))


def model(T=3, E=4, d=2, f=2, seed=11, indices=None):
    rng = random.Random(seed)
    if indices is None:
        indices = [rng.randrange(max(1, E-1)) for _ in range(T)]
    if len(indices) != T or any(not 0 <= e < E for e in indices):
        raise ValueError('invalid routing fixture')
    shape = dict(T=T, E=E, d=d, f=f, scale=4, bits=4, activation=ACTIVATION)
    x = [rng.randrange(-3, 4) for _ in range(T*d)]
    wg, wu = ([rng.randrange(-2, 3) for _ in range(E*d*f)] for _ in range(2))
    wd = [rng.randrange(-2, 3) for _ in range(E*f*d)]
    tok = sorted(range(T), key=lambda t: (indices[t], t))
    exp = [indices[t] for t in tok]
    xt = [x[t*d+k] for t in tok for k in range(d)]
    def multiply(a, w, din, dout):
        return [sum(a[j*din+k]*w[exp[j]*din*dout+k*dout+l]
                    for k in range(din)) for j in range(T) for l in range(dout)]
    def split(a):
        return [v//4 for v in a], [v % 4 for v in a]
    g, rg = split(multiply(xt, wg, d, f))
    u, ru = split(multiply(xt, wu, d, f))
    graph = dict(ACTIVATION)
    s = [graph[a] for a in g]
    h, rh = split([a*b for a, b in zip(s, u)])
    yt, rd = split(multiply(h, wd, f, d))
    y = [0]*(T*d)
    for j, t in enumerate(tok):
        y[t*d:(t+1)*d] = yt[j*d:(j+1)*d]
    bounds = [0]
    for e in range(E):
        bounds.append(bounds[-1]+indices.count(e))
    p1 = dict(X=x, Y=y, Wg=wg, Wu=wu, Wd=wd, tok=tok, exp=exp,
              Xt=xt, Yt=yt, G=g, U=u, S=s, H=h, Rg=rg, Ru=ru,
              Rh=rh, Rd=rd, bounds=bounds,
              route=[int(e == indices[t]) for t in range(T) for e in range(E)])
    return shape, p1


def compile_layer(shape, p1, seed):
    """Public shape/seed fix all constraints; p1 supplies witness values only."""
    T, E, d, f = (shape[k] for k in ('T', 'E', 'd', 'f'))
    scale, bits = shape['scale'], shape['bits']
    graph = tuple(shape['activation'])
    if min(T, E, d, f) < 1 or T >= P or E >= P or 2*(E-1) >= P:
        raise ValueError('invalid caps or wraparound in routing/sortedness')
    if bits < 1 or scale < 1 or scale & (scale-1):
        raise ValueError('positive bit width and power-of-two scale required')
    half = 1 << (bits-1)
    if 2*half >= P or max(d, f, 1)*half*half+scale*half >= P:
        raise ValueError('integer lifting bound fails')
    if not graph or len({a for a, _ in graph}) != len(graph):
        raise ValueError('activation graph must be a nonempty function')
    if any(not -half <= a < half or not -half <= b < half for a, b in graph):
        raise ValueError('activation graph outside declared word range')
    vs, ls, qs, w = [], [], [], {}
    def V(name, block, values):
        values = [int(x) % P for x in values]
        vs.append(Var(name, block, len(values))); w[name] = values
        return name
    def L(terms, rhs=0):
        ls.append(Lin(terms, rhs))
    def B(name):
        qs.append(Quad(name, name, name, -1, len(w[name])))
    sizes = dict(X=T*d, Y=T*d, Wg=E*d*f, Wu=E*d*f, Wd=E*f*d,
                 tok=T, exp=T, Xt=T*d, Yt=T*d, G=T*f, U=T*f,
                 S=T*f, H=T*f, Rg=T*f, Ru=T*f, Rh=T*f, Rd=T*d,
                 bounds=E+1, route=T*E)
    for name, size in sizes.items():
        if len(p1[name]) != size:
            raise ValueError('witness shape mismatch: '+name)
        V(name, 1, p1[name])

    # Exact finite-set membership; no verifier-side checks of private values.
    def membership(names, rows):
        n, width = len(w[names[0]]), len(rows)
        if width >= P:
            raise ValueError('membership selector can wrap')
        key = 'member.'+'.'.join(names)
        vals = [int(all(w[name][i] == row[j] % P for j, name in enumerate(names)))
                for i in range(n) for row in rows]
        V(key, 1, vals); B(key)
        for i in range(n):
            L([(key, i*width+j, 1) for j in range(width)], 1)
            for k, name in enumerate(names):
                L([(name, i, 1)]+[(key, i*width+j, -row[k]) for j, row in enumerate(rows)])
    for name in ('X', 'Y', 'Wg', 'Wu', 'Wd', 'Xt', 'Yt', 'G', 'U', 'S', 'H'):
        membership((name,), [(a,) for a in range(-half, half)])
    for name in ('Rg', 'Ru', 'Rh', 'Rd'):
        membership((name,), [(a,) for a in range(scale)])
    membership(('G', 'S'), graph)
    V('had', 1, [(scale*a+b) % P for a, b in zip(w['H'], w['Rh'])])
    qs.append(Quad('S', 'U', 'had', -1, T*f))
    for i in range(T*f):
        L([('had', i, 1), ('H', i, -scale), ('Rh', i, -1)])

    B('route')
    V('eorig', 1, [sum(e*w['route'][t*E+e] for e in range(E)) for t in range(T)])
    for t in range(T):
        L([('route', t*E+e, 1) for e in range(E)], 1)
        L([('eorig', t, 1)]+[('route', t*E+e, -e) for e in range(E)])
    L([('bounds', 0, 1)]); L([('bounds', E, 1)], T)
    for e in range(E):
        L([('bounds', e+1, 1), ('bounds', e, -1)]+
          [('route', t*E+e, -1) for t in range(T)])
    if T > 1:
        V('diff', 1, [w['exp'][j+1]-w['exp'][j] for j in range(T-1)])
        membership(('diff',), [(e,) for e in range(E)])
        for j in range(T-1):
            L([('diff', j, 1), ('exp', j+1, -1), ('exp', j, 1)])

    # One permutation check for original/sorted input and final output only.
    rx, ry = op_vec(seed, 'layer:px', d), op_vec(seed, 'layer:py', d)
    for src, dst, rho in [('X', 'px', rx), ('Xt', 'pxt', rx),
                          ('Y', 'py', ry), ('Yt', 'pyt', ry)]:
        V(dst, 2, [sum(w[src][t*d+k]*rho[k] for k in range(d)) for t in range(T)])
        for t in range(T):
            L([(dst, t, 1)]+[(src, t*d+k, -rho[k]) for k in range(d)])
    beta, zeta = challenge(seed, 'layer:beta', 0), challenge(seed, 'layer:zeta', 0)
    powers = [pow(beta, i, P) for i in range(4)]
    V('one', 1, [1]*T)
    for t in range(T): L([('one', t, 1)], 1)
    for tag, ids, exps, xp, yp in [('orig', None, 'eorig', 'px', 'py'),
                                  ('sort', 'tok', 'exp', 'pxt', 'pyt')]:
        keys = [(zeta-(t if ids is None else w[ids][t])-powers[1]*w[exps][t]
                 -powers[2]*w[xp][t]-powers[3]*w[yp][t]) % P for t in range(T)]
        if 0 in keys: raise ValueError('permutation challenge pole')
        key, inv = tag+'.key', tag+'.inv'
        V(key, 2, keys); V(inv, 2, [finv(k) for k in keys])
        qs.append(Quad(key, inv, 'one', -1, T))
        for t in range(T):
            terms = [(key, t, 1), (exps, t, powers[1]), (xp, t, powers[2]), (yp, t, powers[3])]
            if ids is not None: terms.append((ids, t, 1))
            L(terms, zeta-(t if ids is None else 0))
    L([('orig.inv', t, 1) for t in range(T)]+[('sort.inv', t, -1) for t in range(T)])

    # One shared left challenge and one width-(d+f) exact reader.
    lam = op_vec(seed, 'layer:lambda', T)
    width = d+f
    prefix = [0]*width
    for j in range(T):
        row = w['Xt'][j*d:(j+1)*d]+w['H'][j*f:(j+1)*f]
        prefix += [(prefix[j*width+k]+lam[j]*row[k]) % P for k in range(width)]
    V('prefix', 2, prefix)
    for k in range(width): L([('prefix', k, 1)])
    for j in range(T):
        for k in range(width):
            src, at = ('Xt', j*d+k) if k < d else ('H', j*f+k-d)
            L([('prefix', (j+1)*width+k, 1), ('prefix', j*width+k, -1), (src, at, -lam[j])])
    rv, rl, rq, rw = compile_reads([prefix[j*width:(j+1)*width] for j in range(T+1)], p1['bounds'])
    nm = lambda name: 'reader.'+name
    for v in rv: V(nm(v.name), v.block, rw[v.name])
    for c in rl: L([(nm(v), i, a) for v, i, a in c.terms], c.rhs)
    for c in rq: qs.append(Quad(nm(c.x), nm(c.y), nm(c.z), c.a, c.extent))
    for i in range((T+1)*width): L([('reader.table', i, 1), ('prefix', i, -1)])
    for e in range(E+1): L([('reader.index', e, 1), ('bounds', e, -1)])
    reads = rw['read']
    for branch, weight, out, rem, din, dout, offset in (
            ('g', 'Wg', 'G', 'Rg', d, f, 0),
            ('u', 'Wu', 'U', 'Ru', d, f, 0),
            ('d', 'Wd', 'Yt', 'Rd', f, d, d)):
        rho = op_vec(seed, 'layer:rho:'+branch, dout)
        h, c, prod = branch+'.h', branch+'.c', branch+'.prod'
        V(h, 2, [sum(w[weight][e*din*dout+k*dout+j]*rho[j] for j in range(dout))
                 for e in range(E) for k in range(din)])
        V(c, 2, [reads[(e+1)*width+offset+k]-reads[e*width+offset+k]
                 for e in range(E) for k in range(din)])
        V(prod, 2, [a*b for a, b in zip(w[h], w[c])])
        qs.append(Quad(h, c, prod, -1, E*din))
        for e in range(E):
            for k in range(din):
                at = e*din+k
                L([(h, at, 1)]+[(weight, e*din*dout+k*dout+j, -rho[j]) for j in range(dout)])
                L([(c, at, 1), ('reader.read', (e+1)*width+offset+k, -1),
                   ('reader.read', e*width+offset+k, 1)])
        pin = [(prod, i, 1) for i in range(E*din)]
        for t in range(T):
            for j in range(dout):
                pin += [(out, t*dout+j, -scale*lam[t]*rho[j]),
                        (rem, t*dout+j, -lam[t]*rho[j])]
        L(pin)
    return vs, ls, qs, w
