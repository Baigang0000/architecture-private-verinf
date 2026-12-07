"""Exact private reads of a round-2 table using round-1 switch settings.

This standalone gadget compiles to the existing Lin/Quad CPU representation.
It does not implement the native T9 backend. A bitonic network supplies a
fixed topology; soundness needs only Boolean switches and adjacent read ties,
not a proof that the switches implement comparisons or a probabilistic lookup.
"""
from claims import Var, Lin, Quad
from field import P


def topology(n):
    """Public Batcher bitonic comparator topology, n a power of two."""
    if n < 1 or n & (n-1):
        raise ValueError('power-of-two wire count required')
    stages = []
    k = 2
    while k <= n:
        j = k // 2
        while j:
            stages.append([(i, i ^ j, (i & k) == 0)
                           for i in range(n) if (i ^ j) > i])
            j //= 2
        k *= 2
    return stages


def compile_reads(table, indices, reads=None):
    """Shape determines constraints; data only determines witness values.

    Table cells and claimed read values are round 2. Indices, switch bits,
    and all address/type wires are round 1. Caller must tie `table` to its
    challenge-dependent recurrence and `index` to committed boundaries.
    Supplying false `reads` recomputes all routing auxiliaries, making a
    useful adaptive-forgery test rather than merely changing one wire.
    """
    m, r = len(table), len(indices)
    if m < 1 or r < 1 or not table[0]:
        raise ValueError('nonempty table and read batch required')
    d = len(table[0])
    if any(len(row) != d for row in table) or m >= P:
        raise ValueError('rectangular table with distinct field addresses required')
    if any(type(i) is not int or not 0 <= i < m for i in indices):
        raise ValueError('witness generator needs valid read addresses')
    if reads is None:
        reads = [table[i] for i in indices]
    if len(reads) != r or any(len(row) != d for row in reads):
        raise ValueError('read shape mismatch')
    n = 1 << (m+r-1).bit_length()
    vs, ls, qs, wit = [], [], [], {}

    def var(name, block, values):
        values = [int(x) % P for x in values]
        vs.append(Var(name, block, len(values)))
        wit[name] = values
        return name

    def lin(terms, rhs=0):
        ls.append(Lin(terms, rhs))

    var('index', 1, indices)
    var('table', 2, [x for row in table for x in row])
    var('read', 2, [x for row in reads for x in row])
    # Dummy sources duplicate table row zero, so no sentinel address can be
    # used to answer an out-of-domain query.
    addresses = list(range(m)) + list(indices) + [0]*(n-m-r)
    flags = [0]*m + [1]*r + [0]*(n-m-r)
    payload = [list(row) for row in table] + [list(row) for row in reads]
    payload += [list(table[0]) for _ in range(n-m-r)]
    channels = [('addr', 1, addresses), ('query', 1, flags)]
    channels += [('value'+str(k), 2, [row[k] for row in payload]) for k in range(d)]
    for name, block, values in channels:
        var(name+'_0', block, values)
    for i in range(n):
        if m <= i < m+r:
            lin([('addr_0', i, 1), ('index', i-m, -1)])
            source, row = 'read', i-m
        else:
            row = i if i < m else 0
            lin([('addr_0', i, 1)], row)
            source = 'table'
        lin([('query_0', i, 1)], int(m <= i < m+r))
        for k in range(d):
            lin([('value'+str(k)+'_0', i, 1), (source, row*d+k, -1)])

    stages = topology(n)
    for stage, pairs in enumerate(stages):
        keys = list(zip(wit['addr_'+str(stage)], wit['query_'+str(stage)]))
        switches = [int(keys[a] > keys[b] if asc else keys[a] < keys[b])
                    for a, b, asc in pairs]
        sw = var('switch_'+str(stage), 1, switches)
        qs.append(Quad(sw, sw, sw, -1, len(pairs)))
        for name, block, _ in channels:
            old = name+'_'+str(stage)
            new = name+'_'+str(stage+1)
            dif = var(name+'_diff_'+str(stage), block,
                      [wit[old][b]-wit[old][a] for a, b, _ in pairs])
            prod = var(name+'_prod_'+str(stage), block,
                       [s*x for s, x in zip(switches, wit[dif])])
            qs.append(Quad(sw, dif, prod, -1, len(pairs)))
            out = list(wit[old])
            for at, (a, b, _) in enumerate(pairs):
                out[a] = (wit[old][a]+wit[prod][at]) % P
                out[b] = (wit[old][b]-wit[prod][at]) % P
                lin([(dif, at, 1), (old, b, -1), (old, a, 1)])
                lin([(new, a, 1), (old, a, -1), (prod, at, -1)])
                lin([(new, b, 1), (old, b, -1), (prod, at, 1)])
            var(new, block, out)

    final = str(len(stages))
    flag = 'query_'+final
    lin([(flag, 0, 1)])  # the first record must be a source
    for name, block, _ in channels:
        if name == 'query':
            continue
        final_name = name+'_'+final
        dif = var(name+'_adjacent_diff', block,
                  [0]+[wit[final_name][i]-wit[final_name][i-1] for i in range(1, n)])
        zero = var(name+'_adjacent_zero', block, [0]*n)
        lin([(dif, 0, 1)])
        for i in range(n):
            lin([(zero, i, 1)])
            if i:
                lin([(dif, i, 1), (final_name, i, -1), (final_name, i-1, 1)])
        qs.append(Quad(flag, dif, zero, -1, n))
    return vs, ls, qs, wit
