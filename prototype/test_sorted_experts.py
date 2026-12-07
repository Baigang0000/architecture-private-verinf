import copy
import unittest
from witness import check_direct
from sorted_experts import model, compile_instance, committed_seed
from ligero import Prover, verify, query_set, combining_seed


class SortedExpertTests(unittest.TestCase):
    def test_network_reader_composes_with_prefix_and_matches_one_hot(self):
        for T,E,d,n in ((1,1,1,1),(3,4,2,2),(5,8,3,2)):
            shape,p1=model(T,E,d,n)
            seed=committed_seed(p1)
            exact=compile_instance(shape,p1,seed)
            network=compile_instance(shape,p1,seed,read_backend='network')
            self.assertTrue(check_direct(*network)[0])
            for name in ('read','c','h','prod'):
                self.assertEqual(exact[3][name],network[3][name])

    def test_network_reader_table_and_boundary_bridges_are_enforced(self):
        shape,p1=model(T=3,E=2,d=2,n=2)
        vs,ls,qs,wit=compile_instance(shape,p1,committed_seed(p1),read_backend='network')
        for name in ('reader.table','reader.index','read'):
            bad=copy.deepcopy(wit);bad[name][0]+=1
            self.assertFalse(check_direct(vs,ls,qs,bad)[0],name)

    def test_network_reader_full_indexed_matmul_ligero(self):
        for forged in (False,True):
            shape,p1=model(T=2,E=2,d=1,n=1)
            if forged:
                p1['Y'][0]+=1
                p1['Yt'][p1['tok'].index(0)]+=1
            vs,ls,qs,wit=compile_instance(shape,p1,committed_seed(p1),read_backend='network')
            pr=Prover(vs,wit,b't9-network')
            sc=combining_seed(pr.root[1],pr.root[2],pr.root[3])
            folds=(pr.fold_linear(ls,sc),pr.fold_quad(qs,sc),pr.fold_code(sc))
            q=query_set(pr.root[1],pr.root[2],pr.root[3],*folds)
            self.assertEqual(verify(vs,ls,qs,sc,*folds,pr.open(q),q)[0],not forged)

    def check(self, shape, p1):
        return check_direct(*compile_instance(shape,p1,committed_seed(p1)))

    def test_honest_dense_empty_blocks_and_many_experts(self):
        for T,E,d,n in [(1,1,1,1),(5,4,3,2),(6,8,2,3),(4,64,1,1),(4,128,1,1)]:
            with self.subTest(E=E):
                shape,p1=model(T,E,d,n)
                self.assertTrue(self.check(shape,p1)[0])

    def test_forged_permutation(self):
        shape,p1=model()
        p1['tok'][0]=p1['tok'][1]
        self.assertFalse(self.check(shape,p1)[0])

    def test_wrong_expert_with_consistent_wrong_product(self):
        shape,p1=model()
        E,d,n=shape['E'],shape['d'],shape['n']
        e=(p1['exp'][0]+1)%E
        p1['exp'][0]=e
        for j in range(n):
            y=sum(p1['Xt'][k]*p1['W'][e*d*n+k*n+j] for k in range(d))
            p1['Yt'][j]=y
            p1['Y'][p1['tok'][0]*n+j]=y
        self.assertFalse(self.check(shape,p1)[0])

    def test_boundary_and_selector_tampering(self):
        shape,p1=model()
        for which in ('bounds','bsel'):
            p=copy.deepcopy(p1)
            p[which][1] += 1
            self.assertFalse(self.check(shape,p)[0])

    def test_changed_sorted_row_and_wrong_output(self):
        shape,p1=model()
        for which in ('Xt','Yt'):
            p=copy.deepcopy(p1); p[which][0] += 1
            self.assertFalse(self.check(shape,p)[0])

    def test_prefix_read_auxiliary_is_bound(self):
        shape,p1=model()
        vs,lin,quad,wit=compile_instance(shape,p1,committed_seed(p1))
        wit['read'][0] += 1
        self.assertFalse(check_direct(vs,lin,quad,wit)[0])

    def test_false_output_rejected_by_ligero(self):
        shape,p1=model(T=3,E=2,d=2,n=2)
        p1['Y'][0] += 1
        for j,t in enumerate(p1['tok']):
            if t==0: p1['Yt'][j*2] += 1
        vs,lin,quad,wit=compile_instance(shape,p1,committed_seed(p1))
        pr=Prover(vs,wit,b't9-false-output')
        sc=combining_seed(pr.root[1],pr.root[2],pr.root[3])
        folds=(pr.fold_linear(lin,sc),pr.fold_quad(quad,sc),pr.fold_code(sc))
        q=query_set(pr.root[1],pr.root[2],pr.root[3],*folds)
        self.assertFalse(verify(vs,lin,quad,sc,*folds,pr.open(q),q)[0])

    def test_full_ligero_and_same_shape_routing_layout(self):
        shape,p1=model(T=3,E=2,d=2,n=2)
        vs,lin,quad,wit=compile_instance(shape,p1,committed_seed(p1))
        pr=Prover(vs,wit,b't9-ligero')
        sc=combining_seed(pr.root[1],pr.root[2],pr.root[3])
        folds=(pr.fold_linear(lin,sc),pr.fold_quad(quad,sc),pr.fold_code(sc))
        q=query_set(pr.root[1],pr.root[2],pr.root[3],*folds)
        self.assertTrue(verify(vs,lin,quad,sc,*folds,pr.open(q),q)[0])
        shape2,p2=model(T=3,E=2,d=2,n=2,seed=17)
        vs2,lin2,quad2,_=compile_instance(shape2,p2,committed_seed(p2))
        self.assertEqual([(v.name,v.block,v.length) for v in vs],
                         [(v.name,v.block,v.length) for v in vs2])
        self.assertEqual((len(lin),len(quad)),(len(lin2),len(quad2)))


if __name__ == '__main__':
    unittest.main()
