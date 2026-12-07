"""Merkle tree over codeword columns (leaves supplied by caller)."""
from field import hash_bytes


def build(leaves):
    """Returns list of levels; levels[0] = leaves, levels[-1] = [root]."""
    assert len(leaves) & (len(leaves) - 1) == 0, "power-of-two leaf count"
    levels = [list(leaves)]
    cur = leaves
    while len(cur) > 1:
        cur = [hash_bytes(cur[2 * i], cur[2 * i + 1]) for i in range(len(cur) // 2)]
        levels.append(cur)
    return levels


def root(levels):
    return levels[-1][0]


def path(levels, j):
    out = []
    for lvl in levels[:-1]:
        out.append(lvl[j ^ 1])
        j >>= 1
    return out


def verify(rt, j, leaf, pth):
    cur = leaf
    for sib in pth:
        cur = hash_bytes(cur, sib) if j % 2 == 0 else hash_bytes(sib, cur)
        j >>= 1
    return cur == rt
