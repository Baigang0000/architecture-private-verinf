"""Differential and adversarial checks for the November engineering gate."""
from pathlib import Path
import sys
import unittest

from blake3_circuit import Circuit
from budget_reference import make_model,direct_dense,P
from compare_constructions import strict_crossover,instance_digest
from padded_dense import prepare,execute,compile_instance,statistics,prove_and_verify
from witness import check_direct


class HashCircuitTests(unittest.TestCase):
    def test_standard_vectors(self):
        vectors={b'':'af1349b9f5f9a1a6a0404dea36dcc9499bcb25c9adc112b7cc9a93cae41f3262',
                 b'abc':'6437b3ac38465133ffb63b75273a8db548c558465d79db03fd359c6cd5bd9d85'}
        for message,digest in vectors.items():
            c=Circuit();self.assertEqual(c.digest(message).hex(),digest);self.assertTrue(c.check())

    def test_independent_native_at_block_and_chunk_boundaries(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'.build-python'))
        try:from blake3 import blake3
        except ImportError:self.skipTest('install optional native BLAKE3 for differential checks')
        for n in (44,48,63,64,65,68,128,1023,1024):
            message=bytes(j%251 for j in range(n));c=Circuit()
            self.assertEqual(c.digest(message),blake3(message).digest());self.assertTrue(c.check())

    def test_altered_xor_bit_carry_and_nonboolean_input_rejected(self):
        for kind in ('xor','carry','input'):
            c=Circuit();c.digest(b'private word')
            if kind=='xor':i=c.xors[-1][2];c.values[i]^=1
            elif kind=='carry':i=c.additions[0][3];c.values[i]^=1
            else:i=c.booleans[0];c.values[i]=2
            self.assertFalse(c.check(),kind)


class PaddingComparisonTests(unittest.TestCase):
    def test_integer_semantics_and_private_public_layout_for_crossed_shapes(self):
        signatures=[]
        for L,D in ((2,8),(8,2)):
            m=make_model(L,D,878);p=prepare(m,8,8);records,out=execute(p)
            self.assertEqual(out,direct_dense(m))
            instance=compile_instance(p,records,bytes(32),expected_output=out)
            self.assertTrue(check_direct(*instance)[0]);signatures.append(instance_digest(instance))
        self.assertEqual(*signatures)
        with self.assertRaises(ValueError):
            compile_instance(p,records[:-1],bytes(32),expected_output=out)

    def test_fused_and_unfused_real_compilers_have_exact_saving(self):
        m=make_model(1,2,48);p=prepare(m,2,3);records,out=execute(p)
        old=compile_instance(p,records,bytes(32),expected_output=out,fused=False)
        new=compile_instance(p,records,bytes(32),expected_output=out,fused=True)
        self.assertTrue(check_direct(*old)[0]);self.assertTrue(check_direct(*new)[0])
        a,b=statistics(old),statistics(new)
        self.assertEqual(a['witness_field_slots']-b['witness_field_slots'],p.layers*p.width)
        self.assertEqual(a['linear_constraints']-b['linear_constraints'],p.layers*p.width)
        self.assertEqual(a['quadratic_scalar_constraints'],b['quadratic_scalar_constraints'])

    def test_cross_layer_forgery_with_locally_correct_product_rejected(self):
        m=make_model(2,2,80);p=prepare(m,2,2);records,_=execute(p)
        rec=records[1];rec['A'][0]=(rec['A'][0]+1)%P
        raw=[sum((x if x<P//2 else x-P)*(rec['B'][k*2+i] if rec['B'][k*2+i]<P//2
                else rec['B'][k*2+i]-P) for k,x in enumerate(rec['A'])) for i in range(2)]
        rec['high']=[(v//8)%P for v in raw];rec['low']=[v%8 for v in raw]
        forged=compile_instance(p,records,bytes(32),expected_output=sum(rec['high'])%P)
        self.assertFalse(check_direct(*forged)[0])

    def test_invalid_remainder_rejected_despite_unchanged_affine_product(self):
        m=make_model(1,2,48);p=prepare(m,1,2);records,_=execute(p)
        records[0]['high'][0]=(records[0]['high'][0]-1)%P;records[0]['low'][0]+=8
        instance=compile_instance(p,records,bytes(32),expected_output=sum(records[0]['high'])%P)
        self.assertFalse(check_direct(*instance)[0])
        vs,ls,qs,wit=instance
        # Remove exactly the low-word packing equations: the old product pin
        # still holds, exhibiting why quotient/remainder ranges are necessary.
        ls=[c for c in ls if not any(v.startswith('l0.low.bit') for v,i,a in c.terms)]
        self.assertTrue(check_direct(vs,ls,qs,wit)[0])

    def test_existing_ligero_accepts_fused_padded_subsystem(self):
        m=make_model(1,2,48);p=prepare(m,2,3);records,out=execute(p)
        instance=compile_instance(p,records,bytes(32),expected_output=out)
        self.assertIn('accepted',prove_and_verify(instance)['status'])

    def test_amortization_cannot_repair_negative_online_saving(self):
        self.assertIsNone(strict_crossover(100,-1));self.assertIsNone(strict_crossover(100,0))
        self.assertEqual(strict_crossover(4,2),3)
        self.assertEqual(strict_crossover(0,2),1)


if __name__=='__main__':unittest.main()
