import copy
import unittest
from itertools import product
from field import P
from ligero import Prover, verify, query_set, combining_seed
from sorted_experts import committed_seed, compile_instance
from t9_layer import model, compile_layer
from witness import check_direct


class T9LayerTests(unittest.TestCase):
    def compile(self, shape, p1):
        return compile_layer(shape, p1, committed_seed(p1))

    def test_all_small_routings_and_empty_experts(self):
        for ids in product(range(3), repeat=3):
            shape, p1 = model(T=3, E=3, d=1, f=1, indices=ids)
            self.assertTrue(check_direct(*self.compile(shape, p1))[0], ids)
        for T, E, d, f in ((1, 1, 1, 1), (2, 5, 2, 3), (4, 4, 3, 2)):
            shape, p1 = model(T=T, E=E, d=d, f=f)
            self.assertTrue(check_direct(*self.compile(shape, p1))[0])

    def test_three_fused_outputs_and_remainders_are_bound(self):
        shape, p1 = model()
        for name in ('G', 'U', 'H', 'Yt', 'Rg', 'Ru', 'Rh', 'Rd'):
            bad = copy.deepcopy(p1)
            bad[name][0] += 1
            self.assertFalse(check_direct(*self.compile(shape, bad))[0], name)

    def test_false_activation_with_recomputed_downstream_trace(self):
        shape, bad = model(T=3, E=3, d=2, f=2)
        T, d, f, scale = (shape[k] for k in ('T', 'd', 'f', 'scale'))
        bad['S'][0] += 1
        raw = [a*b for a, b in zip(bad['S'], bad['U'])]
        bad['H'], bad['Rh'] = [a//scale for a in raw], [a % scale for a in raw]
        raw = [sum(bad['H'][t*f+k]*bad['Wd'][bad['exp'][t]*f*d+k*d+j]
                   for k in range(f)) for t in range(T) for j in range(d)]
        bad['Yt'], bad['Rd'] = [a//scale for a in raw], [a % scale for a in raw]
        for t, original in enumerate(bad['tok']):
            bad['Y'][original*d:(original+1)*d] = bad['Yt'][t*d:(t+1)*d]
        self.assertFalse(check_direct(*self.compile(shape, bad))[0])

    def test_noncanonical_remainder_even_when_virtual_product_unchanged(self):
        shape, bad = model(T=2, E=2, d=1, f=1)
        before = shape['scale']*bad['Yt'][0]+bad['Rd'][0]
        bad['Yt'][0] -= 1
        bad['Y'][bad['tok'][0]] -= 1
        bad['Rd'][0] += shape['scale']
        self.assertEqual(shape['scale']*bad['Yt'][0]+bad['Rd'][0], before)
        self.assertFalse(check_direct(*self.compile(shape, bad))[0])

    def test_read_bridges_for_both_prefix_channels_and_all_three_pins(self):
        shape, p1 = model(T=2, E=3, d=1, f=1)
        vs, ls, qs, w = self.compile(shape, p1)
        for name, i in (('reader.table', 0), ('reader.table', 1),
                        ('reader.index', 1), ('reader.read', 0), ('reader.read', 1),
                        ('g.c', 0), ('u.c', 0), ('d.c', 0)):
            bad = copy.deepcopy(w); bad[name][i] += 1
            self.assertFalse(check_direct(vs, ls, qs, bad)[0], (name, i))

    def test_routing_and_permutation_cannot_change_expert_identity(self):
        shape, p1 = model(T=3, E=3, d=1, f=1, indices=[2, 0, 2])
        for name in ('tok', 'exp', 'route'):
            bad = copy.deepcopy(p1); bad[name][0] += 1
            self.assertFalse(check_direct(*self.compile(shape, bad))[0], name)

    def test_shape_and_challenges_alone_fix_constraints_and_round_one(self):
        shape, a = model(T=3, E=3, d=2, f=1, seed=1)
        _, b = model(T=3, E=3, d=2, f=1, seed=2)
        def signature(compiled):
            vs, ls, qs, _ = compiled
            return ([(v.name, v.block, v.length) for v in vs],
                    [(c.terms, c.rhs) for c in ls],
                    [(c.x, c.y, c.z, c.a, c.extent) for c in qs])
        ca = compile_layer(shape, a, b'fixed-seed')
        cb = compile_layer(shape, b, b'fixed-seed')
        self.assertEqual(signature(ca), signature(cb))
        other = compile_layer(shape, a, b'another-seed')
        for v in ca[0]:
            if v.block == 1:
                self.assertEqual(ca[3][v.name], other[3][v.name], v.name)

    def test_no_wrap_preconditions_reject_before_allocation(self):
        shape, p1 = model()
        for changes in ({'T': P}, {'E': (P+3)//2}, {'bits': 64}):
            with self.assertRaises(ValueError):
                compile_layer(dict(shape, **changes), p1, b'seed')
        with self.assertRaises(ValueError):
            compile_instance(dict(T=2, E=(P+3)//2, d=1, n=1), {}, b'seed')

    def test_complete_layer_honest_and_forged_through_ligero(self):
        for forged in (False, True):
            shape, p1 = model(T=2, E=2, d=1, f=1, indices=[1, 0])
            if forged:
                p1['Yt'][0] += 1
                p1['Y'][p1['tok'][0]] += 1
            vs, ls, qs, w = self.compile(shape, p1)
            prover = Prover(vs, w, b't9-layer')
            sc = combining_seed(prover.root[1], prover.root[2], prover.root[3])
            folds = (prover.fold_linear(ls, sc), prover.fold_quad(qs, sc), prover.fold_code(sc))
            queries = query_set(prover.root[1], prover.root[2], prover.root[3], *folds)
            ok, _ = verify(vs, ls, qs, sc, *folds, prover.open(queries), queries)
            self.assertEqual(ok, not forged)


if __name__ == '__main__':
    unittest.main()
