"""T1/T2 architecture claims and a dependency-free CPU constraint reference.

Only public cap shapes are serialized. True dimensions stay in gamma.
register() installs the CUDA compiler using existing packet kinds; importing
this module alone does not require torch or CUDA.
"""
from dataclasses import dataclass

P = (1 << 64) - (1 << 32) + 1


@dataclass
class IndicatorClaim:
    gamma: object
    shifted: object
    length: int


@dataclass
class MaskedZeroClaim:
    matrix: object
    gamma: object
    v: object
    masked: object
    rows: int
    cols: int
    row_mask: bool = True


def validate(c):
    if isinstance(c, IndicatorClaim):
        if c.length < 1 or c.gamma.length != c.length or c.shifted.length != c.length:
            raise ValueError('indicator lengths must equal a positive public cap')
        if c.gamma.phase != 1 or c.shifted.phase != 1:
            raise ValueError('indicators and shifted copies must be committed in round 1')
    elif isinstance(c, MaskedZeroClaim):
        axis = c.rows if c.row_mask else c.cols
        if min(c.rows, c.cols) < 1 or c.matrix.length != c.rows * c.cols:
            raise ValueError('matrix length must match positive cap dimensions')
        if any(v.length != axis for v in (c.gamma, c.v, c.masked)):
            raise ValueError('mask and auxiliary lengths must match the masked axis')
        if c.matrix.phase != 1 or c.gamma.phase != 1:
            raise ValueError('matrix and mask must be committed before challenges')
        if c.v.phase != 2 or c.masked.phase != 2:
            raise ValueError('mask auxiliaries must be round-2 variables')
    else:
        raise TypeError(type(c).__name__)


def sample(c, ci, s_op):
    validate(c)
    if isinstance(c, IndicatorClaim):
        return None
    import protocol
    axis, other = (c.rows, c.cols) if c.row_mask else (c.cols, c.rows)
    return (protocol.op_vec(s_op, ci, 'project', other),
            protocol.op_vec(s_op, ci, 'pin', axis))


def auxiliary(c, witness, ch):
    validate(c)
    if isinstance(c, IndicatorClaim):
        return {}
    project, pin = ch
    a, g = witness[c.matrix], witness[c.gamma]
    # Python lists are the CPU reference; torch inputs take a fixed-shape path.
    if hasattr(a, 'device'):
        import torch
        from cuda_primitives import gl_matvec, gl_mul
        mat = a.view(c.rows, c.cols)
        if not c.row_mask:
            mat = mat.T.contiguous()
        pv = torch.tensor(project, dtype=torch.uint64, device=a.device)
        v = gl_matvec(mat.contiguous(), pv)
        return {c.v: v, c.masked: gl_mul(g, v)}
    if c.row_mask:
        v = [sum(int(a[i*c.cols+j]) * int(project[j]) for j in range(c.cols)) % P
             for i in range(c.rows)]
    else:
        v = [sum(int(a[i*c.cols+j]) * int(project[i]) for i in range(c.rows)) % P
             for j in range(c.cols)]
    return {c.v: v, c.masked: [int(x) * y % P for x, y in zip(g, v)]}


def reference_constraints(c, ch):
    """Return (linear equations, quadratic equations), before row placement.

    A linear equation is ([(var,index,coefficient),...], rhs); a quadratic
    equation is (x,y,z,length,a,b). This is a testing oracle, never wire input.
    """
    validate(c)
    if isinstance(c, IndicatorClaim):
        # A dummy zero equation lets both GPU identity templates use
        # nonnegative cid bases: gamma[i] maps to cid i; shifted[i] to i+1.
        lin = [([], 0)]
        for i in range(c.length):
            terms = [(c.shifted, i, 1)]
            if i + 1 < c.length:
                terms.append((c.gamma, i + 1, P - 1))
            lin.append((terms, 0))
        return lin, [(c.gamma, c.gamma, c.gamma, c.length, P-1, 0),
                     (c.shifted, c.gamma, c.shifted, c.length, P-1, 0)]
    project, pin = ch
    axis = c.rows if c.row_mask else c.cols
    lin = []
    for a in range(axis):
        terms = [(c.v, a, 1)]
        for b in range(len(project)):
            idx = a*c.cols+b if c.row_mask else b*c.cols+a
            terms.append((c.matrix, idx, -int(project[b]) % P))
        lin.append((terms, 0))
    lin.append(([(c.v, i, int(pin[i])) for i in range(axis)] +
                [(c.masked, i, -int(pin[i]) % P) for i in range(axis)], 0))
    return lin, [(c.gamma, c.v, c.masked, axis, P-1, 0)]


def envelope_matmul_claims(name, A, B, C, gm, gk, gn, M, K, N):
    """First native integration: ordinary cap-shaped matmul + T1/T2 claims.

    Caller supplies zero-padded round-1 matrices and shared round-1 indicators.
    The returned shifted copies also need round-1 values gamma[1:] + [0].
    No true dimension enters the public claim list. Raw field product only;
    fixed-point rescale/model-builder integration remains a subsequent step.
    """
    from core import Variable
    from claims import matmul_claim
    result = []
    for suffix, gamma, length in [('m',gm,M),('k',gk,K),('n',gn,N)]:
        shifted = Variable(name+'.g'+suffix+'sh',length,phase=1)
        c = IndicatorClaim(gamma,shifted,length)
        validate(c); result.append(c)
    result.append(matmul_claim(name,A,B,C,M,K,N))
    for suffix,mat,gamma,rows,cols,row_mask in [
            ('Ar',A,gm,M,K,True),('Ac',A,gk,M,K,False),
            ('Br',B,gk,K,N,True),('Bc',B,gn,K,N,False)]:
        axis=rows if row_mask else cols
        c=MaskedZeroClaim(mat,gamma,Variable(name+'.'+suffix+'.v',axis,phase=2),
                          Variable(name+'.'+suffix+'.masked',axis,phase=2),
                          rows,cols,row_mask)
        validate(c); result.append(c)
    return result


def register():
    """Use only established linear packet kinds and the existing quad lift."""
    import torch
    from core import SAMPLE_FNS, AUX_FNS, COMPILE_FNS, QuadFamily
    from packets import (L2_IdentityScalar, L2_PerSlotVector,
                         L2_RowSumPerSlotVector, L2_FreivaldsLF2A)

    def compile_gpu(c, ch, cfg, base):
        validate(c)
        ell, pkts = cfg.ELL, []
        def emit(var, packet):
            for row in range(var.n_rows(ell)):
                pkts.append((var.row_start + row, packet))
        def ident(var, at):
            emit(var, L2_IdentityScalar(at, var.row_start, var.length, 1))
        def vec(vals):
            return torch.tensor([int(v) % P for v in vals], dtype=torch.uint64, device='cuda')
        if isinstance(c, IndicatorClaim):
            ident(c.shifted, base + 1)
            emit(c.gamma, L2_PerSlotVector(base, c.gamma.row_start, c.length,
                                          vec([0] + [P-1] * (c.length-1))))
            q = [(c.gamma, c.gamma, c.gamma, c.length),
                 (c.shifted, c.gamma, c.shifted, c.length)]
            count = c.length + 1
        else:
            project, pin = ch
            axis = c.rows if c.row_mask else c.cols
            ident(c.v, base)
            if c.row_mask:
                emit(c.matrix, L2_RowSumPerSlotVector(base, c.matrix.row_start,
                     c.matrix.length, c.cols, vec([-int(x) for x in project])))
            else:
                emit(c.matrix, L2_FreivaldsLF2A(base, c.matrix.row_start,
                     c.cols, c.rows, 1, c.cols, vec([-int(x) for x in project])))
            for v, sign in ((c.v, 1), (c.masked, -1)):
                emit(v, L2_RowSumPerSlotVector(base + axis, v.row_start, axis,
                                              axis, vec([sign*int(x) for x in pin])))
            q, count = [(c.gamma, c.v, c.masked, axis)], axis + 1
        quads = [QuadFamily(type(c).__name__, x.row_start, y.row_start,
                           z.row_start, length, ell, P-1, 0) for x,y,z,length in q]
        return pkts, quads, count, None

    for typ in (IndicatorClaim, MaskedZeroClaim):
        SAMPLE_FNS[typ] = sample
        AUX_FNS[typ] = auxiliary
        COMPILE_FNS[typ] = compile_gpu
