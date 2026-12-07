"""Goldilocks field and seeded reference challenges: P = 2^64-2^32+1, generator 7.

challenge(seed, label, i) supplies deterministic challenges for the executable
reference. The paper proves bounds for independent uniform verifier coins;
this implementation does not prove public-seed expansion or Fiat-Shamir secure.
"""
import hashlib

P = 2**64 - 2**32 + 1
GEN = 7  # multiplicative generator (VerInf GLOBAL_G); also the RS coset shift g


def fadd(a, b): return (a + b) % P
def fsub(a, b): return (a - b) % P
def fmul(a, b): return (a * b) % P
def finv(a): return pow(a, P - 2, P)
def fpow(a, e): return pow(a, e, P)


def hash_bytes(*parts):
    h = hashlib.blake2b(digest_size=32)  # BLAKE3 in VerInf; BLAKE2b stand-in
    for p in parts:
        if isinstance(p, (list, tuple)):
            for x in p:
                h.update(int(x).to_bytes(32, 'little'))
            h.update(b'|'); continue
        if isinstance(p, int):
            p = p.to_bytes(32, 'little', signed=False)
        elif isinstance(p, str):
            p = p.encode()
        h.update(p)
        h.update(b'|')
    return h.digest()


def challenge(seed, label, i):
    """Uniform field element from (seed, label, index). 256-bit digest mod P:
    bias ~2^-192, negligible."""
    return int.from_bytes(hash_bytes(seed, label, i), 'little') % P


def op_vec(seed, label, n):
    return [challenge(seed, label, i) for i in range(n)]


def prg_pad(session, block, row, n):
    """Zero-knowledge pad slots, PRG-seeded per (block, row) like VerInf
    (pads regenerate deterministically; re-encode reproduces the row)."""
    s = hash_bytes(session, b'zkpad')
    return [challenge(s, '%d:%d' % (block, row), i) for i in range(n)]
