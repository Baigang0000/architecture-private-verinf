"""Finite-domain regressions for the paper's sampling claims."""
from fractions import Fraction as F
from itertools import product
import unittest

from sampling import dist_geo, dist_window, expected_size, tv


class SamplingBoundaryTests(unittest.TestCase):
    def test_window_clips_overflow_instead_of_renormalizing(self):
        grid = list(range(5))
        self.assertEqual(dist_window(grid, 3, 4), {3: .25, 4: .75})
        self.assertEqual(dist_window(grid, 4, 4), {4: 1.0})
        self.assertEqual(dist_window([0], 0, 4), {0: 1.0})
        self.assertEqual(dist_window(grid, 1, 1), {1: 1.0})
        for bad in (0, -1, 1.5, True):
            with self.assertRaises(ValueError):
                dist_window(grid, 0, bad)

    def test_window_pairwise_tv_including_cap_and_oversized_windows(self):
        for B in range(1, 8):
            grid = list(range(B + 1))
            for W in range(1, 11):
                ds = [dist_window(grid, i, W) for i in grid]
                for i, d in enumerate(ds):
                    self.assertAlmostEqual(sum(d.values()), 1)
                    self.assertTrue(all(i <= j <= B and p > 0 for j, p in d.items()))
                    for j in range(i + 1, B + 1):
                        self.assertAlmostEqual(tv(d, ds[j]), min((j-i)/W, 1))

    def test_finite_frontier_tail_sum_at_every_bucket(self):
        for B in range(0, 9):
            grid = list(range(B + 1))
            for i in grid:
                for W in (1, 2, 4, 12):
                    cost = sum((j-i)*p for j, p in dist_window(grid, i, W).items())
                    bound = sum(max(1-k/W, 0) for k in range(1, B-i+1))
                    self.assertAlmostEqual(cost, bound)
                for a in (F(1, 4), F(1, 2), F(3, 4)):
                    d = dist_geo(grid, i, a)
                    self.assertEqual(sum((j-i)*p for j, p in d.items()),
                                     sum(a**k for k in range(1, B-i+1)))

    def test_directional_ratio_garbling_and_asymmetry(self):
        B, a = 5, F(2, 3)
        grid = list(range(B + 1))
        geo = [dist_geo(grid, i, a) for i in grid]
        # A concrete upper-triangular channel: uniformly move upward again.
        g = [{j: F(1, B-i+1) for j in range(i, B+1)} for i in grid]
        mech = [{z: sum(p*g[y].get(z, 0) for y, p in geo[i].items())
                 for z in grid} for i in grid]
        recovered = []
        for i in range(B):
            row = {z: (mech[i][z]-a*mech[i+1][z])/(1-a) for z in grid}
            self.assertTrue(all(p >= 0 for p in row.values()))
            self.assertEqual(sum(row.values()), 1)
            self.assertEqual(row, {z: g[i].get(z, 0) for z in grid})
            recovered.append(row)
        recovered.append(mech[B])
        for i in grid:
            for z in grid:
                self.assertEqual(sum(p*recovered[y][z] for y, p in geo[i].items()), mech[i][z])
        self.assertGreater(geo[0][0], 0)
        self.assertEqual(geo[1].get(0, 0), 0)  # reverse ratio cannot be bounded

    def test_repeated_geo_draws_have_claimed_tv(self):
        B, a = 3, F(1, 2)
        grid = list(range(B + 1))
        for i in range(B):
            for j in range(i+1, B+1):
                for n in (1, 2, 3):
                    def repeated(start):
                        d = dist_geo(grid, start, a)
                        out = {}
                        for ys in product(d, repeat=n):
                            prob = F(1)
                            for y in ys:
                                prob *= d[y]
                            out[ys] = prob
                        return out
                    self.assertAlmostEqual(tv(repeated(i), repeated(j)), 1-a**((j-i)*n))

    def test_geometric_grid_moments_need_stronger_conditions(self):
        rho, a = 2, F(1, 4)
        for B in (2, 4, 8):
            grid = [rho**j for j in range(B+1)]
            d = dist_geo(grid, grid[0], a)
            self.assertLessEqual(expected_size(grid, d), (1-a)/(1-a*rho))
            # alpha*rho^2 = 1: the second moment grows with the cap even
            # though the first moment is uniformly bounded.
            self.assertEqual(sum(p*grid[j]**2 for j, p in d.items()), F(3, 4)*B+1)
        for B in (2, 4, 8):
            grid = [2**j for j in range(B+1)]
            self.assertEqual(expected_size(grid, dist_geo(grid, 1, F(1, 2))), F(B, 2)+1)


if __name__ == '__main__':
    unittest.main()
