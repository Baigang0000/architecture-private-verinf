"""Claim compiler: public claim list -> variables + constraints.

Both prover and verifier call compile() from PUBLIC data only (claim shapes and
the round-1 seed); the verifier never accepts prover-supplied constraints,
mirroring VerInf's recompile discipline.

Claim types (construction.tex sections in brackets):
  env_matmul  [sec 2, 4.1-4.2, 12.3]: Freivalds core + T1 indicators + T2 masks
  hidden_wire [sec 4.8 T8]: one-hot selector wiring by projection

Constraint forms:
  Lin : sum of coef*var[idx] == rhs                     (Ligero linear test)
  Quad: x[i]*y[i] + a*z[i] == 0 for i < extent          (Ligero Hadamard test)
        x,y,z equal-length, row-aligned variables; zero tails keep the
        constraint true on unused slots (x and z share zero-fill).

Arithmetization notes vs the tex (flagged in phase1_report.md):
  - T2's w := (1-gamma) o v is committed as m := gamma o v (one clean Hadamard)
    with the pin  theta^T v - theta^T m == 0; identical meaning.
  - T1's monotonicity gamma_{i+1}(1-gamma_i)=0 uses a shifted copy gsh with
    linear ties gsh[i] = gamma[i+1], gsh[last] = 0, then the aligned Hadamard
    gsh o gamma - gsh == 0. Costs D extra slots + D linear ties.
"""
from field import P, op_vec


class Var:
    def __init__(self, name, block, length):
        self.name, self.block, self.length = name, block, length

    def __repr__(self):
        return 'Var(%s,b%d,%d)' % (self.name, self.block, self.length)


class Lin:
    def __init__(self, terms, rhs=0):
        # Local, exact normalization: combine duplicate slots in the field,
        # drop cancellations and use canonical coefficients. Preserve the
        # first occurrence order and every constraint id/challenge position.
        coefs = {}
        for var, idx, coef in terms:
            key = (var, idx)
            coefs[key] = (coefs.get(key, 0) + int(coef)) % P
        self.terms = [(var, idx, coef) for (var, idx), coef in coefs.items() if coef]
        self.rhs = int(rhs) % P


class Quad:
    def __init__(self, x, y, z, a, extent):
        self.x, self.y, self.z, self.a, self.extent = x, y, z, a, extent


def _indicator_constraints(g, gsh, n, lin, quad):
    """T1: booleanity + monotonicity via shifted copy (Lemma T1)."""
    quad.append(Quad(g, g, g, -1, n))                      # g_i^2 = g_i
    for i in range(n - 1):                                  # gsh_i = g_{i+1}
        lin.append(Lin([(gsh, i, 1), (g, i + 1, -1)], 0))
    lin.append(Lin([(gsh, n - 1, 1)], 0))                   # gsh_last = 0
    quad.append(Quad(gsh, g, gsh, -1, n))                   # gsh_i*g_i = gsh_i


def compile(claim_list, s_op, no_masks=False):
    """Returns (vars: list[Var], lincons: list[Lin], quads: list[Quad]).
    s_op drives the public challenge coefficients (Freivalds rho/lam,
    mask theta/phi, wire rho) exactly as VerInf's op_vec."""
    vars_, lin, quad = [], [], []

    def V(name, block, length):
        v = Var(name, block, length)
        vars_.append(v)
        return name

    for ci, cl in enumerate(claim_list):
        nm = cl['name']
        if cl['op'] == 'env_matmul':
            M, K, N = cl['M'], cl['K'], cl['N']
            A = V(nm + '.A', 1, M * K); B = V(nm + '.B', 1, K * N)
            C = V(nm + '.C', 1, M * N)
            gm = V(nm + '.gm', 1, M); gk = V(nm + '.gk', 1, K); gn = V(nm + '.gn', 1, N)
            gmsh = V(nm + '.gmsh', 1, M); gksh = V(nm + '.gksh', 1, K); gnsh = V(nm + '.gnsh', 1, N)
            y = V(nm + '.y', 2, K); u = V(nm + '.u', 2, K); p = V(nm + '.p', 2, K)

            _indicator_constraints(gm, gmsh, M, lin, quad)
            _indicator_constraints(gk, gksh, K, lin, quad)
            _indicator_constraints(gn, gnsh, N, lin, quad)

            rho = op_vec(s_op, 'op%d:rho' % ci, N)
            lam = op_vec(s_op, 'op%d:lam' % ci, M)
            # right/left projections + Hadamard + final pin (sec 2 / B.2)
            for t in range(K):
                lin.append(Lin([(y, t, 1)] + [(B, t * N + j, -rho[j]) for j in range(N)], 0))
                lin.append(Lin([(u, t, 1)] + [(A, i * K + t, -lam[i]) for i in range(M)], 0))
            quad.append(Quad(u, y, p, -1, K))
            pin = [(p, t, 1) for t in range(K)]
            pin += [(C, i * N + j, -(lam[i] * rho[j])) for i in range(M) for j in range(N)]
            lin.append(Lin(pin, 0))

            if not no_masks:
                # T2 masked projections for A (row mask gm, col mask gk)
                thA = op_vec(s_op, 'op%d:thA' % ci, M)
                phA = op_vec(s_op, 'op%d:phA' % ci, K)
                vA = V(nm + '.vA', 2, M); mA = V(nm + '.mA', 2, M)
                uA = V(nm + '.uA', 2, K); nA = V(nm + '.nA', 2, K)
                for i in range(M):
                    lin.append(Lin([(vA, i, 1)] + [(A, i * K + t, -phA[t]) for t in range(K)], 0))
                quad.append(Quad(gm, vA, mA, -1, M))
                lin.append(Lin([(vA, i, thA[i]) for i in range(M)] +
                               [(mA, i, -thA[i]) for i in range(M)], 0))
                for t in range(K):
                    lin.append(Lin([(uA, t, 1)] + [(A, i * K + t, -thA[i]) for i in range(M)], 0))
                quad.append(Quad(gk, uA, nA, -1, K))
                lin.append(Lin([(uA, t, phA[t]) for t in range(K)] +
                               [(nA, t, -phA[t]) for t in range(K)], 0))
                # T2 for B (row mask gk, col mask gn)
                thB = op_vec(s_op, 'op%d:thB' % ci, K)
                phB = op_vec(s_op, 'op%d:phB' % ci, N)
                vB = V(nm + '.vB', 2, K); mB = V(nm + '.mB', 2, K)
                uB = V(nm + '.uB', 2, N); nB = V(nm + '.nB', 2, N)
                for t in range(K):
                    lin.append(Lin([(vB, t, 1)] + [(B, t * N + j, -phB[j]) for j in range(N)], 0))
                quad.append(Quad(gk, vB, mB, -1, K))
                lin.append(Lin([(vB, t, thB[t]) for t in range(K)] +
                               [(mB, t, -thB[t]) for t in range(K)], 0))
                for j in range(N):
                    lin.append(Lin([(uB, j, 1)] + [(B, t * N + j, -thB[t]) for t in range(K)], 0))
                quad.append(Quad(gn, uB, nB, -1, N))
                lin.append(Lin([(uB, j, phB[j]) for j in range(N)] +
                               [(nB, j, -phB[j]) for j in range(N)], 0))
                # C-side masks are implied by Freivalds + A,B masks (sec 2.7)

        elif cl['op'] == 'hidden_wire':
            t_, T, F = cl['t'], cl['T'], cl['F']
            Os = [V(nm + '.O%d' % j, 1, T * F) for j in range(t_)]
            I = V(nm + '.I', 1, T * F)
            s = V(nm + '.s', 1, t_)
            srep = V(nm + '.srep', 1, t_ * T)
            pj = V(nm + '.p', 2, t_ * T)
            mj = V(nm + '.m', 2, t_ * T)

            quad.append(Quad(s, s, s, -1, t_))                       # boolean
            lin.append(Lin([(s, j, 1) for j in range(t_)], 1))        # sum = 1
            for j in range(t_):
                for tau in range(T):
                    lin.append(Lin([(srep, j * T + tau, 1), (s, j, -1)], 0))
            rho = op_vec(s_op, 'op%d:wrho' % ci, F)
            for j in range(t_):
                for tau in range(T):
                    lin.append(Lin([(pj, j * T + tau, 1)] +
                                   [(Os[j], tau * F + f, -rho[f]) for f in range(F)], 0))
            quad.append(Quad(srep, pj, mj, -1, t_ * T))
            for tau in range(T):
                lin.append(Lin([(mj, j * T + tau, 1) for j in range(t_)] +
                               [(I, tau * F + f, -rho[f]) for f in range(F)], 0))
        else:
            raise ValueError(cl['op'])
    return vars_, lin, quad
