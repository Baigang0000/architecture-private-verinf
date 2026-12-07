import copy
from itertools import product
import unittest

from field import P
from private_reads import compile_reads, topology
from witness import check_direct
from ligero import Prover, verify, query_set, combining_seed


class PrivateReadTests(unittest.TestCase):
    def test_exhaustive_small_indices_and_repeated_boundaries(self):
        table = [[2, 5], [7, 11], [13, 17]]
        for indices in product(range(3), repeat=3):
            self.assertTrue(check_direct(*compile_reads(table, indices))[0])
        for table, indices in [([[0]], [0]*7), ([[1], [2]], [1, 0]),
                               ([[1, 2], [3, 4], [5, 6]], [2, 0, 2, 1])]:
            self.assertTrue(check_direct(*compile_reads(table, indices))[0])

    def test_adaptive_projected_read_attack_is_rejected(self):
        # After seeing v=(1,2), choose z=(2,-1), with v.z=0 but h.z=2
        # for h=(1,0). A projected lookup cannot distinguish the fake read.
        actual, forged = [7, 11], [9, 10]
        self.assertEqual(actual[0]+2*actual[1], forged[0]+2*forged[1])
        self.assertNotEqual(actual[0], forged[0])
        compiled = compile_reads([actual, [13, 17]], [0], reads=[forged])
        self.assertFalse(check_direct(*compiled)[0])

    def test_switch_address_payload_and_read_tampering(self):
        base = compile_reads([[2, 5], [7, 11]], [1, 0])
        vs, ls, qs, witness = base
        for name in ('switch_0', 'addr_0', 'query_0', 'index', 'read', 'value0_0'):
            bad = copy.deepcopy(witness)
            bad[name][0] = (bad[name][0]+2) % P
            self.assertFalse(check_direct(vs, ls, qs, bad)[0], name)
        # A forged address cannot obtain an extra table row from dummy wires.
        bad = copy.deepcopy(witness)
        bad['index'][0] = 2
        self.assertFalse(check_direct(vs, ls, qs, bad)[0])

    def test_same_constraints_and_round_one_independent_of_table(self):
        a = compile_reads([[2, 5], [7, 11]], [1, 0])
        b = compile_reads([[23, 29], [31, 37]], [1, 0])
        c = compile_reads([[2, 5], [7, 11]], [0, 0])
        def layout(compiled):
            vs, ls, qs, _ = compiled
            return ([(v.name, v.block, v.length) for v in vs],
                    [(l.terms, l.rhs) for l in ls],
                    [vars(q) for q in qs])
        self.assertEqual(layout(a), layout(b))
        self.assertEqual(layout(a), layout(c))
        for v in a[0]:
            if v.block == 1:
                self.assertEqual(a[3][v.name], b[3][v.name])

    def test_fixed_network_size(self):
        for k in range(1, 9):
            n = 1 << k
            stages = topology(n)
            self.assertEqual(len(stages), k*(k+1)//2)
            self.assertEqual(sum(map(len, stages)), n*k*(k+1)//4)

    def test_ligero_honest_and_adaptively_forged_read(self):
        for reads, accepted in [([[7, 11]], True), ([[9, 10]], False)]:
            vs, ls, qs, wit = compile_reads([[7, 11]], [0], reads)
            pr = Prover(vs, wit, b'private-read-network')
            seed = combining_seed(pr.root[1], pr.root[2], pr.root[3])
            folds = (pr.fold_linear(ls, seed), pr.fold_quad(qs, seed), pr.fold_code(seed))
            query = query_set(pr.root[1], pr.root[2], pr.root[3], *folds)
            self.assertEqual(verify(vs, ls, qs, seed, *folds, pr.open(query), query)[0], accepted)


if __name__ == '__main__':
    unittest.main()
