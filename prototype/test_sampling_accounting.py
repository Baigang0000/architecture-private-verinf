from fractions import Fraction as F
from itertools import product
import unittest

from sampling import dist_geo, dist_window, tv
from sampling_accounting import geo_moment, mha_closure, push_product, polynomial_expectation


class SamplingAccountingTests(unittest.TestCase):
    def test_monotone_cost_frontier_exhaustive_small_mechanisms(self):
        # Enumerate all one-sided mechanisms on 0,1,2 with masses in quarters.
        rows0 = [{0:F(a,4), 1:F(b,4), 2:F(4-a-b,4)}
                 for a in range(5) for b in range(5-a)]
        rows1 = [{1:F(a,4), 2:F(4-a,4)} for a in range(5)]
        valid = 0
        for m0, m1 in product(rows0, rows1):
            mech = [m0, m1, {2:F(1)}]
            if tv(m0,m1) > .5 or tv(m1,mech[2]) > .5:
                continue
            valid += 1
            for costs in ([0,1,2], [0,2,9], [4,4,19]):
                for i in range(3):
                    bound = costs[i]+sum(F(2-k,2)*(costs[i+k]-costs[i+k-1])
                                         for k in range(1,3-i))
                    self.assertGreaterEqual(sum(p*costs[j] for j,p in mech[i].items()), bound)
                    frontier = dist_window([0,1,2], i, 2)
                    self.assertEqual(sum(p*costs[j] for j,p in frontier.items()), bound)
        self.assertGreater(valid, 1)

    def test_finite_moments_and_geometric_closed_form(self):
        for grid in ([1,2,4,8], [2,3,7,12]):
            for i, a, p in product(range(4), (F(1,4),F(1,2),F(3,4)), (0,1,2,3)):
                d = dist_geo(grid, grid[i], a)
                self.assertEqual(geo_moment(grid,i,a,p), sum(prob*grid[j]**p for j,prob in d.items()))
        grid = [1,2,4,8]
        for i, a, p in product(range(4), (F(1,4),F(1,2),F(3,4)), (1,2)):
            r, t = a*2**p, 3-i
            factor = (1-a)*t+1 if r == 1 else (1-a)*(1-r**t)/(1-r)+r**t
            self.assertEqual(geo_moment(grid,i,a,p), grid[i]**p*factor)

    def test_mha_closure_is_extensive_monotone_and_idempotent(self):
        for width, heads in product(range(1,9), range(1,5)):
            c = mha_closure((width,heads), 2)
            self.assertGreaterEqual(c[0], width)
            self.assertGreaterEqual(c[1], heads)
            self.assertEqual(c[0], 2*c[1])
            self.assertEqual(mha_closure(c,2), c)
            for larger in ((width+1,heads),(width,heads+1)):
                self.assertTrue(all(x<=y for x,y in zip(c,mha_closure(larger,2))))

    def test_closure_does_not_increase_joint_tv(self):
        grids, alphas = ([2,4,6,8], [1,2,3,4]), (F(1,2), F(2,3))
        for starts in product(range(3), repeat=2):
            pair = []
            for bump in (0,1):
                ds = []
                for grid, a, start in zip(grids, alphas, starts):
                    raw = dist_geo(grid, grid[start+bump], a)
                    ds.append({grid[j]:p for j,p in raw.items()})
                pair.append((push_product(ds), push_product(ds,lambda s:mha_closure(s,2))))
            raw_tv, closed_tv = tv(pair[0][0],pair[1][0]), tv(pair[0][1],pair[1][1])
            self.assertLessEqual(closed_tv, raw_tv+1e-12)
            self.assertLessEqual(raw_tv, 1-alphas[0]*alphas[1]+1e-12)

    def test_weight_polynomial_matches_full_enumeration(self):
        # Coordinates L,d,E,f,V, including all experts and a squared width.
        ds = [{1:F(1,2),2:F(1,2)}]*5
        terms = [(4,(1,2,0,0,0)), (3,(1,1,1,1,0)), (2,(0,1,0,0,1))]
        exact = sum(p*(L*(4*d*d+3*E*d*f)+2*V*d)
                    for (L,d,E,f,V),p in push_product(ds).items())
        self.assertEqual(polynomial_expectation(ds, terms), exact)
        means = [sum(x*p for x,p in d.items()) for d in ds]
        L,d,E,f,V = means
        self.assertGreater(exact, L*(4*d*d+3*E*d*f)+2*V*d)

    def test_closure_creates_correlations_that_must_be_charged(self):
        raw = [{2:F(1,2),4:F(1,2)}, {1:F(1,2),2:F(1,2)}]
        closed = push_product(raw,lambda s:mha_closure(s,2))
        mean_d = sum(p*s[0] for s,p in closed.items())
        mean_h = sum(p*s[1] for s,p in closed.items())
        mean_product = sum(p*s[0]*s[1] for s,p in closed.items())
        self.assertNotEqual(mean_product, mean_d*mean_h)
        self.assertEqual(closed, {(2,1):F(1,4),(4,2):F(3,4)})


if __name__ == '__main__':
    unittest.main()
