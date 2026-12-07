"""Witness generation for the two claim types, plus the direct constraint
checker (Layer A: the deterministic inner verifier of construction.tex sec 2.4).

The direct checker evaluates every compiled Lin/Quad on the full witness. It
validates the CONSTRUCTION (T1/T2/Freivalds/T8) independently of the Ligero
argument (Layer B in ligero.py).
"""
from field import P, op_vec


def _pad_mat(vals, r, c, R, C):
    """Place r x c row-major `vals` into the top-left of an R x C zero matrix."""
    out = [0] * (R * C)
    for i in range(r):
        for j in range(c):
            out[i * C + j] = vals[i * c + j] % P
    return out


def _indicator(active, length):
    return [1 if i < active else 0 for i in range(length)]


def _shift(g):
    return [g[i + 1] for i in range(len(g) - 1)] + [0]


def matmul_model(m, k, n, M, K, N, seed=0, tamper=None):
    """Build phase-1 witness for one env_matmul claim at sampled shape (M,K,N)
    hiding true (m,k,n). `tamper` in {None,'C','padrow','innerdim'} injects an
    attack. Returns (claim, phase1 dict, meta) where meta carries raw A,B for
    phase-2 aux recomputation."""
    import random
    rng = random.Random(seed)
    A0 = [rng.randrange(1, 20) for _ in range(m * k)]
    B0 = [rng.randrange(1, 20) for _ in range(k * n)]
    A = _pad_mat(A0, m, k, M, K)
    B = _pad_mat(B0, k, n, K, N)

    if tamper == 'padrow':
        A[m * K + 0] = 7                      # junk in first dead row of A
    if tamper == 'innerdim':
        A[0 * K + k] = 1                       # column k (0-based) is dead (k<K)
        B[k * N + 0] = 1                       # row k of B is dead

    # C = A @ B over the (possibly tampered) padded matrices
    C = [0] * (M * N)
    for i in range(M):
        for j in range(N):
            s = 0
            for t in range(K):
                s += A[i * K + t] * B[t * N + j]
            C[i * N + j] = s % P

    if tamper == 'C':
        C[0] = (C[0] + 1) % P                  # single wrong output entry

    gm, gk, gn = _indicator(m, M), _indicator(k, K), _indicator(n, N)
    if tamper == 'gappy':
        gk = [1, 0, 1] + [0] * (K - 3)         # non-prefix
    if tamper == 'nonbool':
        gk = [2] + [1] * (k - 1) + [0] * (K - k)

    claim = {'op': 'env_matmul', 'name': 'mm', 'M': M, 'K': K, 'N': N}
    p1 = {
        'mm.A': A, 'mm.B': B, 'mm.C': C,
        'mm.gm': gm, 'mm.gk': gk, 'mm.gn': gn,
        'mm.gmsh': _shift(gm), 'mm.gksh': _shift(gk), 'mm.gnsh': _shift(gn),
    }
    meta = {'M': M, 'K': K, 'N': N}
    return claim, p1, meta


def matmul_phase2(p1, s_op, ci, M, K, N, tamper=None):
    """Recompute the challenge-dependent aux HONESTLY from committed A,B,C."""
    A, B, C = p1['mm.A'], p1['mm.B'], p1['mm.C']
    gm, gk, gn = p1['mm.gm'], p1['mm.gk'], p1['mm.gn']
    rho = op_vec(s_op, 'op%d:rho' % ci, N)
    lam = op_vec(s_op, 'op%d:lam' % ci, M)
    y = [sum(B[t * N + j] * rho[j] for j in range(N)) % P for t in range(K)]
    u = [sum(lam[i] * A[i * K + t] for i in range(M)) % P for t in range(K)]
    p = [y[t] * u[t] % P for t in range(K)]

    def masks(mat, R, Cc, grow, gcol, labelth, labelph):
        th = op_vec(s_op, 'op%d:%s' % (ci, labelth), R)
        ph = op_vec(s_op, 'op%d:%s' % (ci, labelph), Cc)
        v = [sum(mat[i * Cc + t] * ph[t] for t in range(Cc)) % P for i in range(R)]
        mrow = [grow[i] * v[i] % P for i in range(R)]
        uu = [sum(mat[i * Cc + t] * th[i] for i in range(R)) % P for t in range(Cc)]
        ncol = [gcol[t] * uu[t] % P for t in range(Cc)]
        return v, mrow, uu, ncol

    vA, mA, uA, nA = masks(A, M, K, gm, gk, 'thA', 'phA')
    vB, mB, uB, nB = masks(B, K, N, gk, gn, 'thB', 'phB')
    out = {'mm.y': y, 'mm.u': u, 'mm.p': p,
           'mm.vA': vA, 'mm.mA': mA, 'mm.uA': uA, 'mm.nA': nA,
           'mm.vB': vB, 'mm.mB': mB, 'mm.uB': uB, 'mm.nB': nB}
    if tamper == 'aux':                        # N8: aux from a different challenge
        out['mm.p'] = [(x + 1) % P for x in out['mm.p']]
    return out


def check_direct(vars_, lin, quad, wit):
    """Layer A verifier. Returns (ok, first_failure_str)."""
    for v in vars_:
        if v.name not in wit or len(wit[v.name]) != v.length:
            return False, 'witness shape: %s' % v.name
    for g, L in enumerate(lin):
        s = 0
        for (var, idx, coef) in L.terms:
            s = (s + coef * wit[var][idx]) % P
        if s % P != L.rhs % P:
            return False, 'lin#%d' % g
    for g, Q in enumerate(quad):
        for i in range(Q.extent):
            xi = wit[Q.x][i] if i < len(wit[Q.x]) else 0
            yi = wit[Q.y][i] if i < len(wit[Q.y]) else 0
            zi = wit[Q.z][i] if i < len(wit[Q.z]) else 0
            if (xi * yi + Q.a * zi) % P != 0:
                return False, 'quad#%d[%d] (%s)' % (g, i, Q.x)
    return True, ''
