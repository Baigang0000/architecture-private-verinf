"""Adversarial transcript and blinding regressions; CPU only.

Run with python -B -m unittest test_security -v. These are smoke/regression
tests, not a statistical or formal zero-knowledge proof.
"""
import copy
import unittest

from field import P, challenge
from claims import compile
from witness import matmul_model, matmul_phase2
from run_checks import s_op_from
from rs import KAPPA, evalp, padd, pmul, interp
from ligero import Prover, verify, combining_seed, query_set, ZETA, ELL


def fixture(session=b'security', dims=(2, 2, 2), shape=(4, 4, 4)):
    cl, p1, _ = matmul_model(*dims, *shape, seed=9)
    seed = s_op_from(p1)
    wit = dict(p1, **matmul_phase2(p1, seed, 0, *shape))
    vs, lin, quad = compile([cl], seed)
    # Explicit fixture-only private seed makes this attack regression repeatable.
    from field import hash_bytes
    pr = Prover(vs, wit, session, masking_seed=hash_bytes(b'test-private-seed', session))
    sc = combining_seed(pr.root[1], pr.root[2], pr.root[3])
    folds = [pr.fold_linear(lin, sc), pr.fold_quad(quad, sc), pr.fold_code(sc)]
    qs = query_set(pr.root[1], pr.root[2], pr.root[3], *folds)
    return vs, lin, quad, pr, sc, folds, pr.open(qs), qs


class SecurityTests(unittest.TestCase):
    def check(self, f, folds=None, opened=None, seed=None, advisory=None):
        vs, lin, quad, pr, sc, fs, op, qs = f
        return verify(vs, lin, quad, sc if seed is None else seed,
                      *(fs if folds is None else folds), op if opened is None else opened,
                      qs if advisory is None else advisory)

    def test_honest_and_untrusted_query_list(self):
        f = fixture()
        self.assertTrue(self.check(f)[0])
        self.assertTrue(self.check(f, advisory=[])[0])
        self.assertTrue(self.check(f, advisory=[999])[0])

    def test_each_fold_degree_bound(self):
        f = fixture()
        for i, limit in enumerate((2 * KAPPA - 1, 2 * KAPPA - 1, KAPPA)):
            with self.subTest(fold=i):
                fs = copy.deepcopy(f[5])
                fs[i] = [0] * limit + [1]
                ok, reason = self.check(f, folds=fs)
                self.assertFalse(ok)
                self.assertIn('over-degree', reason)

    def test_adaptive_fold_cannot_reuse_old_queries(self):
        f = fixture()
        # An alteration vanishing on the message points and on every OLD
        # audit point would escape a verifier accepting a prover-supplied Q.
        vanish = [1]
        from rs import ETA
        for x in ZETA + [ETA[j] for j in set(f[7])]:
            vanish = pmul(vanish, [(-x) % P, 1])
        fs = copy.deepcopy(f[5])
        fs[1] = padd(fs[1], vanish)
        self.assertLessEqual(len(fs[1]), 2 * KAPPA - 1)
        for x in ZETA + [ETA[j] for j in f[7]]:
            self.assertEqual(evalp(fs[1], x), evalp(f[5][1], x))
        self.assertFalse(self.check(f, folds=fs)[0])
        newq = query_set(f[3].root[1], f[3].root[2], f[3].root[3], *fs)
        self.assertFalse(self.check(f, folds=fs, opened=f[3].open(newq))[0])

    def test_combining_seed_bound_to_roots(self):
        f = fixture()
        self.assertEqual(self.check(f, seed=b'forged')[1], 'combining seed mismatch')
        op = copy.deepcopy(f[6])
        op[3] = (b'\x00' * 32, op[3][1], op[3][2])
        self.assertFalse(self.check(f, opened=op)[0])

    def test_shape_metadata_and_missing_columns(self):
        f = fixture()
        for bid in (1, 2, 3):
            op = copy.deepcopy(f[6])
            op[bid] = (op[bid][0], op[bid][1] + 1, op[bid][2])
            self.assertFalse(self.check(f, opened=op)[0])
            op = copy.deepcopy(f[6])
            del op[bid][2][f[7][0]]
            self.assertFalse(self.check(f, opened=op)[0])

    def test_masks_obey_their_subspaces(self):
        f = fixture()
        pr = f[3]
        self.assertEqual(sum(evalp(pr.b_lin, x) for x in ZETA) % P, 0)
        self.assertTrue(all(evalp(pr.b_quad, x) == 0 for x in ZETA))
        self.assertLessEqual(len(pr.b_code), KAPPA)
        # With no mask the code-fold message evaluation exposes a known
        # linear combination. The committed mask removes that equality.
        raw = sum(challenge(f[4], 'code', bid * 100003 + i) * evalp(poly, ZETA[0])
                  for bid in (1, 2) for i, poly in enumerate(pr.coeffs[bid])) % P
        self.assertEqual(evalp(f[5][2], ZETA[0]),
                         (raw + evalp(pr.b_code, ZETA[0])) % P)
        self.assertNotEqual(evalp(f[5][2], ZETA[0]), raw)

    def test_fresh_sessions_change_openings(self):
        a, b = fixture(b'session-a'), fixture(b'session-b')
        self.assertNotEqual(a[3].root[1], b[3].root[1])
        self.assertNotEqual(a[3].b_code, b[3].b_code)
        self.assertTrue(self.check(a)[0] and self.check(b)[0])

    def test_public_session_reuse_does_not_reuse_masks(self):
        f=fixture(); vs,lin,quad,_,sc,folds,opened,qs=f
        # Reconstruct the fixture witness without carrying the fixture seed.
        cl,p1,_=matmul_model(2,2,2,4,4,4,seed=9)
        so=s_op_from(p1);wit=dict(p1,**matmul_phase2(p1,so,0,4,4,4))
        a=Prover(vs,wit,b'same-public-tag');b=Prover(vs,wit,b'same-public-tag')
        self.assertNotEqual(a.root[1],b.root[1])
        self.assertNotEqual(a.b_code,b.b_code)

    def test_dimensions_do_not_change_public_layout(self):
        a = fixture(dims=(1, 1, 1))
        b = fixture(dims=(3, 3, 3))
        self.assertEqual([(v.name, v.block, v.length) for v in a[0]],
                         [(v.name, v.block, v.length) for v in b[0]])
        self.assertEqual((len(a[1]), len(a[2])), (len(b[1]), len(b[2])))
        self.assertEqual(a[3].nrows, b[3].nrows)


if __name__ == '__main__':
    unittest.main()
