import unittest
from native_bridge import instance,compile_reference,direct_and_ligero,canonical_case
from architecture_claims import validate


class NativeBridgeTests(unittest.TestCase):
    def test_padded_matmul_and_negative_attacks(self):
        for attack in (None,'C','padrow','innerdim','gappy','nonbool'):
            with self.subTest(attack=attack):
                cs,vs,w,_=instance(shape=(4,4,4),tamper=attack)
                a,b=direct_and_ligero(cs,vs,w,bytes(range(32)))
                self.assertEqual(a,attack is None)
                self.assertEqual(b,attack is None)

    def test_true_dimensions_do_not_serialize(self):
        a=instance(dims=(1,1,1));b=instance(dims=(3,3,3))
        ca=canonical_case('a',*a[:3],bytes(32),8,a[3])
        cb=canonical_case('b',*b[:3],bytes(32),8,b[3])
        for key in ('claims','lin','quad','rhs','m_total'):
            self.assertEqual(ca[key],cb[key])

    def test_round_order_validation(self):
        cs,vs,w,_=instance()
        cs[0].gamma.phase=2
        with self.assertRaises(ValueError): validate(cs[0])
        cs,vs,w,_=instance()
        cs[-1].matrix.phase=2
        with self.assertRaises(ValueError): validate(cs[-1])


if __name__=='__main__': unittest.main()
