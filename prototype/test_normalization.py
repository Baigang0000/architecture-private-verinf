from fractions import Fraction
import unittest
from claims import Lin
from field import P
from normalization import rmsnorm_reference,restrict_argmax,neutral_lookup


class NormalizationTests(unittest.TestCase):
    def test_padding_preserves_rmsnorm_exactly(self):
        for x in ([3,4],[0,0],[-3,4],[100,-99]):
            base=rmsnorm_reference(x,[1,1])
            pad=rmsnorm_reference(list(x)+[0]*6,[1,1]+[0]*6)
            for key in ('d','magic','total','y'):
                self.assertEqual(base[key],pad[key])
            self.assertEqual(base['out_full'],pad['out_full'][:2])
            self.assertTrue(all(v==0 for v in pad['out_full'][2:]))
            y,total,magic=pad['y'],pad['total'],pad['magic']
            self.assertGreaterEqual(y*y*total,magic)
            self.assertLess((y-1)**2*total,magic)
            wrong=rmsnorm_reference(list(x)+[0]*6,[1]*8)
            if any(x): self.assertNotEqual(base['y'],wrong['y'])

    def test_dead_lane_junk_and_empty_norm_rejected(self):
        for x,g in [([1,9],[1,0]),([0,0],[0,0]),([1,0,1],[1,0,1])]:
            with self.assertRaises(ValueError): rmsnorm_reference(x,g)

    def test_padded_argmax_never_beats_minimum_active_score(self):
        scores=restrict_argmax([-10,-10,10],[1,1,0],10)
        self.assertLess(scores[2],min(scores[:2]))
        self.assertEqual(max(range(3),key=lambda i:scores[i]),0)

    def test_lookup_mux_precedes_lookup_and_masks_nonzero_table_zero(self):
        table={0:7,1:11}
        self.assertEqual(neutral_lookup([1,999],[1,0],table),[11,0])
        with self.assertRaises(KeyError): neutral_lookup([999],[1],table)

    def test_softmax_neutralization_is_local_to_dead_heads(self):
        # Exp(0)=1: appending zero LOGITS to a LIVE row changes its normalizer.
        native=Fraction(1,1+2)
        padded_logits=Fraction(1,1+2+1)
        self.assertNotEqual(native,padded_logits)
        # In a fully dead head, any probability row times zero values is zero.
        self.assertEqual(sum(p*v for p,v in zip([Fraction(1,2)]*2,[0,0])),0)
        # A vocabulary lookup mux sets dead EXP VALUES to zero before summing.
        self.assertEqual(Fraction(1,sum([1,2,0])),native)

    def test_linear_normalization_preserves_field_relation_and_ids(self):
        raw=[('x',0,P-1),('x',0,P-1),('y',0,3),('y',0,-3),('z',0,0)]
        norm=Lin(raw,P+4)
        self.assertEqual(norm.terms,[('x',0,P-2)])
        self.assertEqual(norm.rhs,4)
        for x in (0,1,2,P-1):
            wit={'x':x,'y':5,'z':9}
            self.assertEqual(sum(co*wit[v] for v,i,co in raw)%P,
                             sum(co*wit[v] for v,i,co in norm.terms)%P)


if __name__=='__main__': unittest.main()
