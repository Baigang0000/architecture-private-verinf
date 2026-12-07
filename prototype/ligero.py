"""Ligero argument (Layer B): commit -> fold -> open -> verify, over the RS code
of rs.py with Merkle over columns (construction.tex sec 12.2). Two commitment
blocks (round-1 witness, round-2 aux) plus a committed blinding block, all under
one column-query set.

Folds and checks (mirroring the worked example):
  linear : q_lin = sum R_i P_i ;  sum_c q_lin(zeta_c) == sum_g r_g rhs_g
  quad   : p0    = sum r_qr (P_x P_y + a P_z) ;  p0(zeta_c) == 0
  code   : q_code= sum gamma_i P_i ; tied to the committed columns

Zero knowledge of the sent test polynomials (construction.tex lines 2311,
3357-3360: "one committed blinding row into each of the three test polynomials,
chosen so the checks are unaffected while the sent polynomials become uniform
subject to them"). Without them q_code(zeta_c) = sum_i gamma_i * msg_i[c] leaks
public linear combinations of the secret witness. Block 3 commits three blinding
polynomials:
  b_code : deg < KAPPA (a codeword-degree mask)          -> masks q_code
  b_lin  : deg <= 2(KAPPA-1), sum over msg points == 0    -> masks q_lin
  b_quad : deg <= 2(KAPPA-1), vanishes on all msg points  -> masks p0
mixed into q_code/q_lin/p0 with coefficient 1; the verifier reads each row's
committed column value and subtracts it, so every check is unaffected.

Soundness of the argument requires two things the earlier draft omitted:
  (1) Fiat-Shamir binding: the column-query set is derived from the roots AND
      all three sent folds (query_set), and verify() RE-DERIVES it itself rather
      than trusting a prover-supplied set -- otherwise an adaptive prover reads
      the query columns before committing q_lin/p0 and forges them.
  (2) Degree bounds: verify() rejects q_code of degree >= KAPPA and q_lin/p0 of
      degree > 2(KAPPA-1) -- otherwise the code (proximity) test is vacuous and a
      prover can commit non-codewords / interpolate anything through the columns.

These are necessary checks in this seeded reference, not a proof of full
Fiat-Shamir security. The manuscript's bounds concern the interactive protocol
with independent uniform challenges; public-seed expansion and grinding need
separate analysis.
"""
from field import P, finv, challenge, prg_pad, hash_bytes
from rs import L_SLOTS, KAPPA, NU, H, ETA, encode_row, evalp, interp, pmul, padd, pscale
import merkle
import secrets

ELL = L_SLOTS
ZETA = [H[c] for c in range(ELL)]
NQUERY = 6                     # column-audit security parameter (<= KAPPA-ELL for ZK)


def rows_of(length):
    return (length + ELL - 1) // ELL


def _rowmsg(vals, r):
    seg = vals[r * ELL:(r + 1) * ELL]
    return [(seg[c] if c < len(seg) else 0) % P for c in range(ELL)]


def _mul_lin(poly, root):
    """poly * (X - root)."""
    out = [0] * (len(poly) + 1)
    for i, a in enumerate(poly):
        out[i] = (out[i] - a * root) % P
        out[i + 1] = (out[i + 1] + a) % P
    return out


def query_set(r1, r2, r3, q_lin, p0, q_code, nq=NQUERY):
    """Fiat-Shamir column-query set, bound to the roots AND all three sent folds.
    Both the prover (to open) and the verifier (to re-derive) call this."""
    s_col = hash_bytes(r1, r2, r3, q_lin, p0, q_code, b'col')
    return [int.from_bytes(hash_bytes(s_col, i), 'little') % NU for i in range(nq)]


def combining_seed(r1, r2, r3):
    """Bind fold coefficients to every commitment, including blinding rows."""
    return hash_bytes(r1, r2, r3, b'comb')


def layout(vars_):
    """Public per-block row layout: {bid: [(var_name, length), ...]} and the
    global row index of each (var, local_row)."""
    blocks = {1: [], 2: []}
    for v in vars_:
        blocks[v.block].append((v.name, v.length))
    rowstart, nrows = {}, {1: 0, 2: 0}
    for bid in (1, 2):
        r = 0
        for name, length in blocks[bid]:
            rowstart[name] = (bid, r)
            r += rows_of(length)
        nrows[bid] = r
    return rowstart, nrows


# ---------------- prover ----------------
class Prover:
    def __init__(self, vars_, wit, session, masking_seed=None):
        # A public session tag must never be the key of the witness masks.
        # Explicit seeds are reserved for reproducible CPU fixtures; ordinary
        # calls get fresh private coins even when the session tag is reused.
        private_seed = secrets.token_bytes(32) if masking_seed is None else masking_seed
        if not isinstance(private_seed, bytes) or len(private_seed) != 32:
            raise ValueError('masking seed must be 32 private bytes')
        self._mask_seed = hash_bytes(private_seed, session, b'private-masks')
        self.vars = {v.name: v for v in vars_}
        self.rowstart, self.nrows = layout(vars_)
        self.coeffs = {1: [], 2: []}
        self.code = {1: [], 2: []}
        self.root = {}
        self.levels = {}
        order = {1: [], 2: []}
        for v in vars_:
            order[v.block].append(v)
        for bid in (1, 2):
            for v in order[bid]:
                for rr in range(rows_of(v.length)):
                    ridx = len(self.coeffs[bid])
                    pad = prg_pad(self._mask_seed, bid, ridx, KAPPA - ELL)
                    c, u = encode_row(_rowmsg(wit[v.name], rr), pad)
                    self.coeffs[bid].append(c)
                    self.code[bid].append(u)
            leaves = [hash_bytes(*[self.code[bid][i][j] for i in range(self.nrows[bid])])
                      for j in range(NU)]
            self.levels[bid] = merkle.build(leaves)
            self.root[bid] = merkle.root(self.levels[bid])
        self._make_blinding()

    def _make_blinding(self):
        """Commit the three ZK blinding rows (block 3), before any challenge."""
        def coins(label, n):
            return [challenge(self._mask_seed, 'blind:' + label, i) for i in range(n)]
        # b_code: degree < KAPPA, unconstrained -> fully masks the code fold
        b_code = coins('code', KAPPA)
        # b_lin: degree <= 2(KAPPA-1), sum over message points == 0 (keeps rhs)
        b_lin = coins('lin', 2 * KAPPA - 1)
        s = sum(evalp(b_lin, ZETA[c]) for c in range(ELL)) % P
        b_lin[0] = (b_lin[0] - s * finv(ELL)) % P     # shift constant: sum -> 0
        # b_quad: degree <= 2(KAPPA-1), vanishes on every message point = Z*h
        Z = [1]
        for c in range(ELL):
            Z = _mul_lin(Z, ZETA[c])                   # prod (X - zeta_c), deg ELL
        h = coins('quad', 2 * KAPPA - 1 - ELL)
        b_quad = pmul(Z, h)                            # deg <= 2(KAPPA-1)
        self.b_code, self.b_lin, self.b_quad = b_code, b_lin, b_quad
        # commit the evaluations on ETA as block-3 rows, order [code, lin, quad]
        self.code[3] = [[evalp(b_code, e) for e in ETA],
                        [evalp(b_lin, e) for e in ETA],
                        [evalp(b_quad, e) for e in ETA]]
        self.nrows[3] = 3
        leaves = [hash_bytes(*[self.code[3][i][j] for i in range(3)]) for j in range(NU)]
        self.levels[3] = merkle.build(leaves)
        self.root[3] = merkle.root(self.levels[3])

    def _P(self, var, rr):
        bid, r0 = self.rowstart[var]; return self.coeffs[bid][r0 + rr]

    def fold_linear(self, lin, s_comb):
        agg = {}
        for g, Lc in enumerate(lin):
            rg = challenge(s_comb, 'lin', g)
            for (var, idx, coef) in Lc.terms:
                rr, slot = idx // ELL, idx % ELL
                agg.setdefault((var, rr), [0] * ELL)
                agg[(var, rr)][slot] = (agg[(var, rr)][slot] + rg * coef) % P
        q = [0]
        for (var, rr), a_row in agg.items():
            R = interp(a_row + [0] * (KAPPA - ELL))
            q = padd(q, pmul(R, self._P(var, rr)))
        return padd(q, self.b_lin)                     # mix ZK blinding row

    def fold_quad(self, quad, s_comb):
        q = [0]
        for qi, Q in enumerate(quad):
            for rr in range(rows_of(self.vars[Q.x].length)):
                r_qr = challenge(s_comb, 'quad', qi * 100003 + rr)
                term = pmul(self._P(Q.x, rr), self._P(Q.y, rr))
                term = padd(term, pscale(self._P(Q.z, rr), Q.a % P))
                q = padd(q, pscale(term, r_qr))
        return padd(q, self.b_quad)                    # mix ZK blinding row

    def fold_code(self, s_comb):
        q = [0]
        for bid in (1, 2):
            for i in range(self.nrows[bid]):
                gi = challenge(s_comb, 'code', bid * 100003 + i)
                q = padd(q, pscale(self.coeffs[bid][i], gi))
        return padd(q, self.b_code)                    # mix ZK blinding row

    def open(self, Qcols):
        out = {}
        for bid in (1, 2, 3):
            cols = {j: ([self.code[bid][i][j] for i in range(self.nrows[bid])],
                        merkle.path(self.levels[bid], j)) for j in Qcols}
            out[bid] = (self.root[bid], self.nrows[bid], cols)
        return out


# ---------------- verifier ----------------
def verify(vars_, lin, quad, s_comb, q_lin, p0, q_code, opened, Qcols=None):
    """Qcols is advisory: the verifier re-derives the query set itself from the
    transcript (roots + all three folds) and audits those columns."""
    rowstart, nrows = layout(vars_)
    varmap = {v.name: v for v in vars_}

    # (2) degree bounds: q_code is a codeword combination (deg < KAPPA); q_lin, p0
    # are products of two deg<KAPPA polys (deg <= 2(KAPPA-1)). Reject anything
    # higher -- without this the code/proximity test is vacuous.
    if len(q_code) > KAPPA:
        return False, 'q_code over-degree'
    if len(q_lin) > 2 * KAPPA - 1:
        return False, 'q_lin over-degree'
    if len(p0) > 2 * KAPPA - 1:
        return False, 'p0 over-degree'

    # (1) Fiat-Shamir: re-derive the query set from roots + the sent folds; never
    # trust a prover-supplied Qcols.
    r1, r2, r3 = opened[1][0], opened[2][0], opened[3][0]
    if s_comb != combining_seed(r1, r2, r3):
        return False, 'combining seed mismatch'
    for bid in (1, 2, 3):
        expected = nrows[bid] if bid != 3 else 3
        if opened[bid][1] != expected:
            return False, 'row count mismatch b%d' % bid
    Q = query_set(r1, r2, r3, q_lin, p0, q_code)
    for j in Q:
        for bid in (1, 2, 3):
            if j not in opened[bid][2]:
                return False, 'unopened queried column %d' % j
            if len(opened[bid][2][j][0]) != opened[bid][1]:
                return False, 'column length mismatch b%d' % bid

    def U(var, rr, j):
        bid, r0 = rowstart[var]
        return opened[bid][2][j][0][r0 + rr]

    def blind(kind, j):                    # committed blinding evals, rows [code,lin,quad]
        return opened[3][2][j][0][{'code': 0, 'lin': 1, 'quad': 2}[kind]]

    # message-point checks (blinding is sum-zero / vanishing there, so unchanged)
    rhs = 0
    for g, Lc in enumerate(lin):
        rhs = (rhs + challenge(s_comb, 'lin', g) * Lc.rhs) % P
    if sum(evalp(q_lin, ZETA[c]) for c in range(ELL)) % P != rhs:
        return False, 'linear message-sum'
    for c in range(ELL):
        if evalp(p0, ZETA[c]) % P != 0:
            return False, 'quad message-zero@%d' % c

    # recompute linear aggregate R_i (public)
    agg = {}
    for g, Lc in enumerate(lin):
        rg = challenge(s_comb, 'lin', g)
        for (var, idx, coef) in Lc.terms:
            rr, slot = idx // ELL, idx % ELL
            agg.setdefault((var, rr), [0] * ELL)
            agg[(var, rr)][slot] = (agg[(var, rr)][slot] + rg * coef) % P
    Rpoly = {k: interp(a + [0] * (KAPPA - ELL)) for k, a in agg.items()}

    for j in Q:
        # Merkle: recompute leaf from opened column, verify path against root
        for bid in (1, 2, 3):
            root, nr, cols = opened[bid]
            colvals, path = cols[j]
            leaf = hash_bytes(*colvals)
            if not merkle.verify(root, j, leaf, path):
                return False, 'merkle b%d col%d' % (bid, j)
        eta = ETA[j]
        # linear column check (+ committed blinding row)
        lhs = evalp(q_lin, eta)
        rr_sum = blind('lin', j)
        for (var, rr), R in Rpoly.items():
            rr_sum = (rr_sum + evalp(R, eta) * U(var, rr, j)) % P
        if lhs % P != rr_sum % P:
            return False, 'linear col%d' % j
        # quad column check (+ blinding)
        lhs = evalp(p0, eta); acc = blind('quad', j)
        for qi, Qc in enumerate(quad):
            for rr in range(rows_of(varmap[Qc.x].length)):
                r_qr = challenge(s_comb, 'quad', qi * 100003 + rr)
                term = (U(Qc.x, rr, j) * U(Qc.y, rr, j) + Qc.a * U(Qc.z, rr, j)) % P
                acc = (acc + r_qr * term) % P
        if lhs % P != acc % P:
            return False, 'quad col%d' % j
        # code column check (+ blinding); block 3 is NOT part of the code fold
        lhs = evalp(q_code, eta); acc = blind('code', j)
        for bid in (1, 2):
            for i in range(nrows[bid]):
                gi = challenge(s_comb, 'code', bid * 100003 + i)
                acc = (acc + gi * opened[bid][2][j][0][i]) % P
        if lhs % P != acc % P:
            return False, 'code col%d' % j
    return True, 'ok'
