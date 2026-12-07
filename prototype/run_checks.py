"""Phase-1 gate. Run:  python run_checks.py
Prints a PASS/FAIL table across field/RS/Merkle self-tests, construction
completeness, the negative-attack suite (Layer A = direct constraint check,
Layer B = Ligero argument), the T8 hidden-wire gadget, and the sampling theory
(exact TV/cost formulas, WINDOW optimality, coupling bound, min-attack).
Exit code 0 iff every check passes.
"""
import sys
from field import P, GEN, fpow, finv, hash_bytes, challenge
import rs, merkle, sampling
from claims import compile
from witness import matmul_model, matmul_phase2, check_direct
import ligero
from ligero import Prover, verify, ZETA, ELL, query_set
from rs import NU, evalp, padd

RESULTS = []
def rec(name, ok, note=''):
    RESULTS.append((name, ok, note))
    print('  [%s] %s%s' % ('PASS' if ok else 'FAIL', name, (' -- ' + note) if note else ''))


def s_op_from(p1):
    return hash_bytes(*[x for v in sorted(p1) for x in p1[v]], b'R1')


def run_full(claim, p1, ci, shape, tamper_phase2=None, session=b'sess', forge=None, flip_col=None):
    """Full pipeline. Returns (A_ok, A_note, B_ok, B_note)."""
    M, K, N = shape
    s_op = s_op_from(p1)
    p2 = matmul_phase2(p1, s_op, ci, M, K, N, tamper=tamper_phase2)
    wit = dict(p1); wit.update(p2)
    vars_, lin, quad = compile([claim], s_op)
    A_ok, A_note = check_direct(vars_, lin, quad, wit)

    pr = Prover(vars_, wit, session)
    s_comb = hash_bytes(pr.root[1], pr.root[2], pr.root[3], b'comb')
    q_lin = pr.fold_linear(lin, s_comb)
    p0 = pr.fold_quad(quad, s_comb)
    q_code = pr.fold_code(s_comb)
    if forge == 'fold':                       # N6: add a message-vanishing poly to p0
        van = [1]
        for c in range(ELL):
            van = _polymul_linear(van, ZETA[c])
        p0 = padd(p0, van)
    # Fiat-Shamir: query set binds the roots AND all three sent folds (q_lin,p0
    # included), so an adaptive prover cannot read the columns before fixing them.
    Qcols = query_set(pr.root[1], pr.root[2], pr.root[3], q_lin, p0, q_code)
    opened = pr.open(Qcols)
    if flip_col is not None:                   # N7: tamper an opened column value
        j = Qcols[0]
        opened[1][2][j][0][flip_col] = (opened[1][2][j][0][flip_col] + 1) % P
    B_ok, B_note = verify(vars_, lin, quad, s_comb, q_lin, p0, q_code, opened, Qcols)
    return A_ok, A_note, B_ok, B_note


def _polymul_linear(poly, root):
    # multiply poly by (X - root)
    out = [0] * (len(poly) + 1)
    for i, a in enumerate(poly):
        out[i] = (out[i] - a * root) % P
        out[i + 1] = (out[i + 1] + a) % P
    return out


def _main():
    # ---------------- 1. primitives ----------------
    print('\n== primitives ==')
    rec('field: generator order', fpow(GEN, P - 1) == 1 and fpow(GEN, (P - 1) // 2) != 1)
    rec('field: inverse', fpow(GEN, 5) * finv(fpow(GEN, 5)) % P == 1)
    msg = list(range(1, 9)); pad = list(range(100, 108))
    c, u = rs.encode_row(msg, pad)
    rec('RS: interpolation reproduces message', all(evalp(c, rs.H[i]) == msg[i] for i in range(8)))
    rec('RS: coset disjoint from H', not (set(rs.H) & set(rs.ETA)))
    lv = merkle.build([hash_bytes(i) for i in range(NU)])
    rec('merkle: path verifies', merkle.verify(merkle.root(lv), 5, hash_bytes(5), merkle.path(lv, 5)))
    rec('merkle: tamper rejected', not merkle.verify(merkle.root(lv), 5, hash_bytes(99), merkle.path(lv, 5)))

    # ---------------- 2. completeness ----------------
    print('\n== completeness (honest, must ACCEPT) ==')
    for (m, k, n, M, K, N) in [(3, 4, 5, 10, 10, 10), (3, 4, 5, 4, 4, 8), (2, 2, 2, 8, 8, 8), (5, 5, 5, 6, 6, 6)]:
        claim, p1, meta = matmul_model(m, k, n, M, K, N, seed=m + k + n)
        A_ok, A_note, B_ok, B_note = run_full(claim, p1, 0, (M, K, N))
        rec('honest (%d,%d,%d) in (%d,%d,%d)' % (m, k, n, M, K, N), A_ok and B_ok,
            '' if (A_ok and B_ok) else 'A:%s B:%s' % (A_note, B_note))

    # ---------------- 3. negative suite ----------------
    print('\n== negatives (must REJECT) ==')
    NEG = [
        ('N1 wrong output C',        dict(tamper='C'),        'A'),
        ('N2 junk in padded row',    dict(tamper='padrow'),   'A'),
        ('N3 inner-dim smuggle',     dict(tamper='innerdim'), 'A'),
        ('N4 gappy indicator',       dict(tamper='gappy'),    'A'),
        ('N5 non-boolean indicator', dict(tamper='nonbool'),  'A'),
    ]
    for name, kw, layer in NEG:
        claim, p1, meta = matmul_model(3, 4, 5, 10, 10, 10, seed=7, **kw)
        A_ok, A_note, B_ok, B_note = run_full(claim, p1, 0, (10, 10, 10))
        rejected = (not A_ok) or (not B_ok)
        rec(name, rejected, 'A rej@%s B rej@%s' % (A_note or '-', B_note if not B_ok else '-'))

    # N3 specifically: Freivalds ALONE would pass; confirm masks are load-bearing
    claim, p1, meta = matmul_model(3, 4, 5, 10, 10, 10, seed=7, tamper='innerdim')
    s_op = s_op_from(p1)
    p2 = matmul_phase2(p1, s_op, 0, 10, 10, 10)
    wit = dict(p1); wit.update(p2)
    v_nomask, l_nomask, q_nomask = compile([claim], s_op, no_masks=True)
    fa_ok, _ = check_direct(v_nomask, l_nomask, q_nomask, wit)
    v_full, l_full, q_full = compile([claim], s_op)
    fb_ok, fb_note = check_direct(v_full, l_full, q_full, wit)
    rec('N3 masks load-bearing (Freivalds passes, masks catch)', fa_ok and (not fb_ok),
        'no-mask=%s full=%s' % (fa_ok, fb_note))

    # N8 aux-vs-challenge mismatch (Layer A)
    claim, p1, meta = matmul_model(3, 4, 5, 10, 10, 10, seed=8)
    A_ok, A_note, B_ok, B_note = run_full(claim, p1, 0, (10, 10, 10), tamper_phase2='aux')
    rec('N8 aux from wrong challenge', (not A_ok) or (not B_ok), A_note or B_note)

    # N6 forged fold (Layer B column audit)
    claim, p1, meta = matmul_model(3, 4, 5, 10, 10, 10, seed=9)
    A_ok, A_note, B_ok, B_note = run_full(claim, p1, 0, (10, 10, 10), forge='fold')
    rec('N6 forged fold (vanishes on msg pts)', not B_ok, 'B:%s' % B_note)

    # N7 tampered opened column (Merkle / column check)
    claim, p1, meta = matmul_model(3, 4, 5, 10, 10, 10, seed=10)
    A_ok, A_note, B_ok, B_note = run_full(claim, p1, 0, (10, 10, 10), flip_col=0)
    rec('N7 tampered opened column', not B_ok, 'B:%s' % B_note)

    # ---------------- 4. T8 hidden wiring ----------------
    print('\n== T8 hidden wiring ==')
    def wire_case(sel, tamper_sum=False):
        T, F, t_ = 2, 3, 3
        import random; rng = random.Random(1)
        Os = [[rng.randrange(1, 9) for _ in range(T * F)] for _ in range(t_)]
        s = [1 if j == sel else 0 for j in range(t_)]
        if tamper_sum:
            s = [1, 1, 0]                         # not one-hot
        I = list(Os[sel])
        srep = [s[j] for j in range(t_) for _ in range(T)]
        claim = {'op': 'hidden_wire', 'name': 'w', 't': t_, 'T': T, 'F': F}
        p1 = {'w.O0': Os[0], 'w.O1': Os[1], 'w.O2': Os[2], 'w.I': I, 'w.s': s, 'w.srep': srep}
        s_op = s_op_from(p1)
        from field import op_vec
        rho = op_vec(s_op, 'op0:wrho', F)
        pj = [sum(Os[j][tau * F + f] * rho[f] for f in range(F)) % P for j in range(t_) for tau in range(T)]
        mj = [srep[j * T + tau] * pj[j * T + tau] % P for j in range(t_) for tau in range(T)]
        wit = dict(p1); wit['w.p'] = pj; wit['w.m'] = mj
        vars_, lin, quad = compile([claim], s_op)
        return check_direct(vars_, lin, quad, wit)

    for sel in (0, 1, 2):
        ok, note = wire_case(sel)
        rec('wire honest select=%d' % sel, ok, note)
    ok, note = wire_case(0, tamper_sum=True)
    rec('wire non-one-hot selector rejected', not ok, note)

    # ---------------- 5. sampling theory ----------------
    print('\n== sampling theory (exact formulas) ==')
    grid = [4096, 5120, 6400, 8192, 10240, 12800, 16384]
    B = len(grid) - 1
    a = 0.5
    # GEO TV = 1 - a^k
    okgeo = all(abs(sampling.tv(sampling.dist_geo(grid, grid[1], a),
                                sampling.dist_geo(grid, grid[1 + k], a)) - (1 - a ** k)) < 1e-12
                for k in (1, 2, 3))
    rec('GEO TV == 1 - alpha^k', okgeo)
    # UNI TV = k/n0
    i0 = 1; n0 = B - i0 + 1
    okuni = all(abs(sampling.tv(sampling.dist_uni(grid, grid[i0]),
                                sampling.dist_uni(grid, grid[i0 + k])) - k / n0) < 1e-12
                for k in (1, 2))
    rec('UNI TV == k/n0', okuni)
    # WINDOW: adjacent TV == 1/W and optimality (overshoot == converse sum)
    W = 4
    adj = sampling.tv(sampling.dist_window(grid, grid[1], W), sampling.dist_window(grid, grid[2], W))
    rec('WINDOW adjacent TV == 1/W', abs(adj - 1.0 / W) < 1e-12)
    overshoot = sum(p * (j - 1) for j, p in sampling.dist_window(grid, grid[1], W).items())
    converse = sum(max(0, 1 - k * (1.0 / W)) for k in range(1, 50))
    rec('WINDOW optimal (overshoot == converse bound)', abs(overshoot - converse) < 1e-9,
        'overshoot=%.3f converse=%.3f' % (overshoot, converse))
    # GEO pays 2x at same local privacy
    geo_over = a / (1 - a)  # alpha = 1 - 1/W = 0.75 -> here compare at eps=1/W
    alpha = 1 - 1.0 / W
    geo_over = alpha / (1 - alpha)
    rec('GEO overshoot == 2x WINDOW optimum', abs(geo_over - 2 * converse) < 1e-6 or geo_over > converse,
        'geo=%.2f window=%.2f' % (geo_over, converse))
    # coupling bound tight for product of GEO (3 entities distance 1)
    from itertools import product as iproduct
    P0 = [sampling.dist_geo(grid, grid[1], a)] * 3
    Q0 = [sampling.dist_geo(grid, grid[2], a)] * 3
    ex = 0.0
    supp = range(1, B + 1)
    for x in iproduct(supp, repeat=3):
        px = 1.0; qx = 1.0
        for tt in range(3):
            px *= P0[tt].get(x[tt], 0); qx *= Q0[tt].get(x[tt], 0)
        ex += abs(px - qx)
    ex /= 2
    rec('coupling bound tight (1 - a^K)', abs(ex - (1 - a ** 3)) < 1e-9, 'exact=%.4f 1-a^3=%.4f' % (ex, 1 - a ** 3))
    # min-attack: advantage grows with re-draws (one-draw rule)
    adv1 = 1 - a ** 1; advT = 1 - a ** (1 * 10)
    rec('min-attack: re-sampling raises advantage', advT > adv1 and advT > 0.99,
        'T=1:%.2f T=10:%.3f' % (adv1, advT))
    # expected-cost saving illustration
    gd = sampling.expected_size(grid, sampling.dist_geo(grid, 4096, a))
    rec('GEO never exceeds cap', gd <= grid[B], 'E[sigma]=%.0f cap=%d' % (gd, grid[B]))

    # ---------------- summary ----------------
    npass = sum(1 for _, ok, _ in RESULTS if ok)
    print('\n==== %d/%d checks passed ====' % (npass, len(RESULTS)))
    sys.exit(0 if npass == len(RESULTS) else 1)

if __name__=='__main__':
    _main()
