"""Exact finite-grid accounting for compatible sampled shapes (doc 13)."""
from fractions import Fraction
from itertools import product


def geo_moment(grid, i, alpha, power=1):
    if not 0 <= i < len(grid) or not 0 < alpha < 1 or power < 0:
        raise ValueError('valid start, 0<alpha<1, and nonnegative power required')
    t = len(grid)-1-i
    return ((1-alpha)*sum(alpha**k*grid[i+k]**power for k in range(t))
            + alpha**t*grid[-1]**power)


def mha_closure(shape, head_dim):
    """Close (width,heads) to fixed-head-dimension MHA, within aligned caps."""
    width, heads = shape
    if min(width, heads, head_dim) < 1:
        raise ValueError('positive dimensions required')
    h = max(heads, (width+head_dim-1)//head_dim)
    return head_dim*h, h


def push_product(distributions, closure=lambda x: x):
    """Push an independent raw shape distribution through a public map."""
    out = {}
    for values in product(*(list(d.items()) for d in distributions)):
        shape = tuple(v for v, p in values)
        weight = Fraction(1)
        for v, p in values:
            weight *= p
        key = closure(shape)
        out[key] = out.get(key, 0)+weight
    return out


def polynomial_expectation(distributions, terms):
    """terms is [(coefficient, exponent_tuple), ...]; coordinates independent."""
    result = 0
    for coefficient, powers in terms:
        if len(powers) != len(distributions):
            raise ValueError('one exponent per coordinate required')
        value = coefficient
        for d, p in zip(distributions, powers):
            value *= sum(prob*x**p for x, prob in d.items())
        result += value
    return result
