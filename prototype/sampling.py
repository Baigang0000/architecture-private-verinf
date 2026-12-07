"""Shape sampling (construction.tex sec 11): grids, mechanisms, exact TV/cost.

Mechanisms: BUCKET, UNI, GEO(alpha), WINDOW(W). One-draw per entity.
Distributions are returned as {bucket_index: prob} for exact TV checks; a live
draw uses a privately seeded PRG so a model's sigma is fixed once (the one-draw
rule). The caller must keep that seed secret and persist the resulting shape;
a public session identifier is not suitable sampling randomness.
"""
from field import hash_bytes


def bucket(grid, m):
    for j, g in enumerate(grid):
        if g >= m:
            return j
    raise ValueError('m exceeds cap')


def dist_bucket(grid, m):
    return {bucket(grid, m): 1.0}


def dist_uni(grid, m):
    i = bucket(grid, m); B = len(grid) - 1
    n = B - i + 1
    return {j: 1.0 / n for j in range(i, B + 1)}


def dist_geo(grid, m, alpha):
    i = bucket(grid, m); B = len(grid) - 1
    d = {}
    for g in range(B - i):
        d[i + g] = (1 - alpha) * alpha ** g
    d[B] = alpha ** (B - i)  # truncation atom
    return d


def dist_window(grid, m, W):
    if not isinstance(W, int) or isinstance(W, bool) or W < 1:
        raise ValueError('W must be a positive integer')
    i = bucket(grid, m); B = len(grid) - 1
    # Clip a full W-point window. Renormalizing a shortened window instead
    # increases adjacent-bucket TV near B and violates the 1/W guarantee.
    d = {j: 1.0 / W for j in range(i, min(i + W, B))}
    if i + W > B:
        d[B] = (W - (B - i)) / W
    return d


def tv(p, q):
    ks = set(p) | set(q)
    return sum(abs(p.get(k, 0) - q.get(k, 0)) for k in ks) / 2.0


def expected_size(grid, dist):
    return sum(prob * grid[j] for j, prob in dist.items())


def draw(grid, m, mech, session, entity, **kw):
    """Reproducible draw; legacy `session` argument must be a private seed.

    The API does not persist model lifecycles or prevent callers from drawing
    again. Deployment must store sigma and bind it to the registered model.
    """
    if mech == 'bucket':
        d = dist_bucket(grid, m)
    elif mech == 'uni':
        d = dist_uni(grid, m)
    elif mech == 'geo':
        d = dist_geo(grid, m, kw['alpha'])
    elif mech == 'window':
        d = dist_window(grid, m, kw['W'])
    else:
        raise ValueError(mech)
    r = int.from_bytes(hash_bytes(session, 'draw:' + entity), 'little') / 2 ** 256
    acc = 0.0
    for j in sorted(d):
        acc += d[j]
        if r <= acc:
            return grid[j]
    return grid[max(d)]
