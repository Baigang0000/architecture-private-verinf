"""Checks for the October 21 derivations, not tests of a new ZK backend.

python -B -m unittest discover -s prototype -p test_theory_derivations.py -v
"""
import copy
from fractions import Fraction
from itertools import product
import unittest
from claims import Lin,Var

from budget_reference import (P,Instruction,Tree,code_leaf,capacity,compile_dense,
                             make_model,check_onboarding,make_trace,check_execution,
                             direct_dense,public_layout)


class FusedRescaleDerivationTests(unittest.TestCase):
    def test_integer_quotient_remainder_and_no_wrap_exhaustively(self):
        q,r,w,K,a,b=257,3,4,2,3,3
        scale=1<<r;half=1<<(w-1)
        self.assertLess((1<<w),q)
        self.assertLess(K*a*b+scale*half,q)
        for raw in range(-K*a*b,K*a*b+1):
            solutions=[]
            for high,low in product(range(-half,half),range(scale)):
                d=scale*high+low
                self.assertEqual((d-raw)%q==0,d==raw)
                if (d-raw)%q==0:solutions.append((high,low))
            self.assertEqual(solutions,[(raw//scale,raw%scale)])

    def test_range_checks_and_no_wrap_are_essential(self):
        self.assertEqual(8*(-1)+8,0)  # wrong low=8 would alias canonical (0,0)
        q,r,w=257,4,6
        self.assertTrue(-(1<<(w-1))<=16<(1<<(w-1)))
        self.assertTrue(0<=1<(1<<r))
        self.assertEqual(((1<<r)*16+1)%q,0)
        self.assertNotEqual((1<<r)*16+1,0)
        self.assertGreaterEqual(1<<(r+w-1),q)

    def test_fused_freivalds_has_same_rank_error(self):
        q=17;delta=Fraction(2,q)-Fraction(1,q*q)
        # AB=0; different fixed high/low assignments produce rank-one/two
        # decoded residuals. Enumerate every lambda,rho to check the bound.
        for residual,rank in [(((1,0),(0,0)),1),(((1,0),(0,1)),2)]:
            accepted=0
            for l0,l1,r0,r1 in product(range(q),repeat=4):
                v=(l0*(residual[0][0]*r0+residual[0][1]*r1)+
                   l1*(residual[1][0]*r0+residual[1][1]*r1))%q
                accepted+=v==0
            actual=Fraction(accepted,q**4)
            self.assertEqual(actual,Fraction(1,q**rank)+(1-Fraction(1,q**rank))*Fraction(1,q))
            self.assertLessEqual(actual,delta)

    def test_exact_slot_and_constraint_saving(self):
        for M,H,N in ((1,1,1),(4,1,17),(4,3,11)):
            Q=M*H*N;scale=8
            names=('full','kept','low','shift','zlow','zshift')
            old_vars=[Var(name,1,Q) for name in names]
            retained=[v for v in old_vars if v.name!='full']
            ties=[Lin([('full',i,1),('kept',i,-scale),('low',i,-1)]) for i in range(Q)]
            shifts=[Lin([('shift',i,1),('kept',i,-1)],8) for i in range(Q)]
            # Eliminate each pivot from the old pin, using the actual
            # normalized sparse linear constraints (including modular signs).
            weights=[(i//N+1)*(i%N+2) for i in range(Q)]
            old_pin=Lin([('full',i,w) for i,w in enumerate(weights)],rhs=29)
            expanded=[]
            for name,i,w in old_pin.terms:
                pivot=next(c for v,j,c in ties[i].terms if v==name and j==i)
                for v,j,c in ties[i].terms:
                    if v!=name:expanded.append((v,j,-w*c*pow(pivot,-1,P)))
            substituted=Lin(expanded,old_pin.rhs)
            fused=Lin([(v,i,w*c) for i,w in enumerate(weights)
                       for v,c in (('kept',scale),('low',1))],rhs=29)
            self.assertEqual(substituted.terms,fused.terms)
            self.assertEqual(substituted.rhs,fused.rhs)
            self.assertEqual(sum(v.length for v in old_vars)-sum(v.length for v in retained),Q)
            self.assertEqual(len(ties+shifts+[old_pin])-len(shifts+[fused]),Q)

    def test_rounding_must_follow_complete_tile_reduction(self):
        self.assertEqual((7+7)//8,1)
        self.assertEqual(7//8+7//8,0)


class BudgetMachineDerivationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model=make_model(1,2,48)
        cls.trace=make_trace(cls.model)
        cls.output=direct_dense(cls.model)

    def check(self,trace=None,gamma=None):
        return check_execution(self.model['gamma'] if gamma is None else gamma,48,
                               self.trace['input_root'],self.output,
                               self.trace if trace is None else trace)

    def test_correct_compilation_and_execution(self):
        self.assertTrue(check_onboarding(self.model))
        self.assertTrue(self.check())
        for L,D in ((1,1),(1,3),(2,4),(4,2)):
            size=L*D*(6*D+4)+5*D+6
            model=make_model(L,D,size)
            self.assertEqual(model['real_steps'],size)
            trace=make_trace(model)
            self.assertTrue(check_execution(model['gamma'],size,trace['input_root'],direct_dense(model),trace))

    def test_two_crossed_shapes_have_same_public_budget_layout(self):
        # Exact lowering, not the simpler LD^2 dominant-term estimate.
        b=878
        layouts=[]
        for L,D,steps in ((2,8,878),(8,2,272)):
            model=make_model(L,D,b)
            self.assertEqual(model['real_steps'],steps)
            self.assertTrue(check_onboarding(model))
            trace=make_trace(model)
            self.assertTrue(check_execution(model['gamma'],b,trace['input_root'],direct_dense(model),trace))
            layouts.append((public_layout(b),len(trace['events']),
                            [(len(e['code_path']),len(e['memory_path']),len(e['regs_before']))
                             for e in trace['events']]))
        self.assertEqual(layouts[0],layouts[1])
        self.assertEqual(len(compile_dense(8,8,capacity(3374))),3374)

    def test_program_and_weight_substitution_rejected(self):
        bad=copy.deepcopy(self.trace)
        bad['events'][0]['instruction']=Instruction('CONST',0,imm=1)
        self.assertFalse(self.check(bad))
        replacement=make_model(1,2,48,weights=[1,1,1,1])
        mixed=(self.model['gamma'][0],self.model['gamma'][1],replacement['gamma'][2])
        self.assertFalse(self.check(gamma=mixed))
        forged=copy.deepcopy(self.model);forged['weights'][0]+=1
        self.assertFalse(check_onboarding(forged))

    def test_forged_memory_values_paths_and_roots_rejected(self):
        for key in ('old_value','memory_path','root_after'):
            bad=copy.deepcopy(self.trace)
            e=next(e for e in bad['events'] if e['instruction'].op=='LOAD')
            if key=='old_value':e[key]=(e[key]+1)%P
            elif key=='memory_path':e[key][0]=bytes(32)
            else:e[key]=bytes(32)
            self.assertFalse(self.check(bad),key)

    def test_register_and_step_order_tampering_rejected(self):
        bad=copy.deepcopy(self.trace);bad['events'][0]['regs_after'][0]+=1
        self.assertFalse(self.check(bad))
        bad=copy.deepcopy(self.trace);bad['events'][0],bad['events'][1]=bad['events'][1],bad['events'][0]
        self.assertFalse(self.check(bad))

    def test_early_nop_and_readonly_store_rejected_even_with_authenticated_code(self):
        for ins in (Instruction('NOP'),Instruction('STORE',a=0,b=0)):
            bad=copy.deepcopy(self.trace)
            program=list(self.model['program']);program[0]=ins
            tree=Tree([code_leaf(x,s) for x,s in zip(program,self.model['psalts'])])
            bad['events'][0]['instruction']=ins;bad['events'][0]['code_path']=tree.path(0)
            gamma=(self.model['gamma'][0],tree.root,self.model['gamma'][2])
            self.assertFalse(self.check(bad,gamma))

    def test_budget_overflow_and_output_forgery_rejected(self):
        with self.assertRaises(ValueError):make_model(1,2,47)
        bad=copy.deepcopy(self.trace);bad['events'].pop()
        self.assertFalse(self.check(bad))
        bad=copy.deepcopy(self.trace);bad['output']=(bad['output']+1)%P
        self.assertFalse(self.check(bad))

    def test_registration_checks_compilation_not_just_roots(self):
        forged=copy.deepcopy(self.model)
        forged['architecture']=(2,1)
        self.assertFalse(check_onboarding(forged))
        for key in ('psalts','wsalts'):
            forged=copy.deepcopy(self.model)
            forged[key]=forged[key][:len(forged[key])//2]
            self.assertFalse(check_onboarding(forged))


if __name__=='__main__':unittest.main()
