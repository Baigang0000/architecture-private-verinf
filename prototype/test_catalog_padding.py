import math
import unittest
from itertools import product
from catalog_padding import optimal_partition,witness_cost,entropy


class CatalogTests(unittest.TestCase):
    def test_matches_exhaustive_partitions(self):
        sizes=[(1,),(2,),(3,),(4,)];weights=[3,2,1,2];cap=2
        def partitions(items):
            if not items:
                yield [];return
            first,*rest=items
            for p in partitions(rest):
                yield [[first]]+p
                for j in range(len(p)):
                    yield p[:j]+[[first]+p[j]]+p[j+1:]
        scores=[]
        for p in partitions(list(range(4))):
            if all(max(sizes[i][0] for i in g)<=cap*min(sizes[i][0] for i in g) for g in p):
                scores.append(entropy([sum(weights[i] for i in g) for g in p]))
        result=optimal_partition(sizes,weights,cap,cost=lambda s:s[0])
        self.assertAlmostEqual(result['leakage_bits'],min(scores))

    def test_product_counterexample(self):
        sizes=list(product((1,2,4),repeat=2))
        # Per-coordinate factor-two cap is encoded as a cost predicate:
        # using product cost is a different problem, so enumerate feasibility
        # with a sufficiently descriptive PUBLIC cost oracle via an exact DP
        # comparison on a one-dimensional marginal and the known partition.
        marginal=optimal_partition([(1,),(2,),(4,)],[1,1,1],2,cost=lambda s:s[0])
        groups=[[(1,1),(1,2),(2,1),(2,2)],[(2,4),(4,2),(4,4)],[(1,4)],[(4,1)]]
        self.assertEqual(set(sum(groups,[])),set(sizes))
        for g in groups:
            mx=tuple(max(s[k] for s in g) for k in range(2))
            self.assertTrue(all(mx[k]<=2*s[k] for s in g for k in range(2)))
        self.assertLess(entropy([len(g) for g in groups]),2*marginal['leakage_bits'])

    def test_profile_channel_cannot_be_merged(self):
        r=optimal_partition([(1,),(1,)],[1,1],10,cost=lambda s:s[0],profiles=['a','b'])
        self.assertEqual(r['leakage_bits'],1)
        self.assertEqual(len(r['groups']),2)

    def test_exact_cap_boundary_and_expert_weight_cost(self):
        self.assertEqual(len(optimal_partition([(1,),(2,)],[1,1],'2',cost=lambda s:s[0])['groups']),1)
        self.assertEqual(len(optimal_partition([(1,),(2,)],[1,1],'1.9999999999999999',cost=lambda s:s[0])['groups']),2)
        a=(4,8,1,2,16,1);b=(*a[:-1],8)
        self.assertGreater(witness_cost(b),witness_cost(a))


if __name__=='__main__': unittest.main()
