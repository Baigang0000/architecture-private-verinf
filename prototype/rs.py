"""Reed-Solomon row encoding, construction.tex sec 12.1 at Goldilocks scale.

Per row: L_SLOTS message slots + (KAPPA-L_SLOTS) random pad slots, interpolated
on H = <w_kappa> (order KAPPA), evaluated on the coset g*<w_nu> (order NU),
g = 7 = the group generator, so no evaluation point is an interpolation point.
Rate 1/4 like VerInf (mu=8192, kappa=16384, nu=65536 scaled down to 8/16/64).
"""
from field import P, GEN, fmul, finv, fpow

L_SLOTS = 8
KAPPA = 16
NU = 64
COSET = GEN

W_K = fpow(GEN, (P - 1) // KAPPA)
W_N = fpow(GEN, (P - 1) // NU)
H = [fpow(W_K, c) for c in range(KAPPA)]              # interpolation domain
ETA = [COSET * fpow(W_N, j) % P for j in range(NU)]   # evaluation coset
INV_K = finv(KAPPA)
_WKI = [fpow(finv(W_K), i) for i in range(KAPPA)]     # W_K^{-i} table

assert not set(H) & set(ETA), "coset must avoid interpolation points (ZK)"


def interp(vals):
    """Coefficients of the unique deg<KAPPA polynomial with P(H[i]) = vals[i]:
    c_j = KAPPA^{-1} * sum_i vals[i] * W_K^{-ij} (size-16 inverse DFT)."""
    out = []
    for j in range(KAPPA):
        s = 0
        for i in range(KAPPA):
            s = (s + vals[i] * _WKI[(i * j) % KAPPA]) % P
        out.append(s * INV_K % P)
    return out


def evalp(c, x):
    r = 0
    for a in reversed(c):
        r = (r * x + a) % P
    return r


def encode_row(msg, pad):
    """msg: L_SLOTS values (zero-filled), pad: KAPPA-L_SLOTS random values.
    Returns (coeffs, codeword of length NU)."""
    assert len(msg) == L_SLOTS and len(pad) == KAPPA - L_SLOTS
    coeffs = interp(list(msg) + list(pad))
    return coeffs, [evalp(coeffs, e) for e in ETA]


def pmul(a, b):
    out = [0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x:
            for j, y in enumerate(b):
                out[i + j] = (out[i + j] + x * y) % P
    return out


def padd(a, b):
    n = max(len(a), len(b))
    return [((a[i] if i < len(a) else 0) + (b[i] if i < len(b) else 0)) % P
            for i in range(n)]


def pscale(a, s):
    return [x * s % P for x in a]
