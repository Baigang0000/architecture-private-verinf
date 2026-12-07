"""CPU parity for the real native claim schema and independent Rust compile.

No torch import: load just the MatmulClaim dataclass declaration from its AST.
This does not exercise CUDA packet lowering or the full native proof protocol.
"""
import ast
import json
import os
from pathlib import Path
import subprocess
import sys
from dataclasses import dataclass
from typing import Optional

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.build-python'))
sys.path.append(str(ROOT/'VerInf'/'prover'))
import protocol
from architecture_claims import IndicatorClaim, MaskedZeroClaim, sample, auxiliary, reference_constraints
from claims import Var, Lin, Quad
from witness import matmul_model, check_direct
from field import P


@dataclass(eq=False)
class RefVariable:
    name: str
    length: int
    phase: int=1
    row_start: int=-1


def matmul_schema():
    tree=ast.parse((ROOT/'VerInf'/'prover'/'claims.py').read_text(encoding='utf-8'))
    node=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='MatmulClaim')
    ns={'dataclass':dataclass,'Variable':RefVariable,'Optional':Optional,'Table':object}
    exec(compile(ast.Module(body=[node],type_ignores=[]),'<native MatmulClaim schema>','exec'),ns)
    return ns['MatmulClaim']


def instance(dims=(2,2,2),shape=(4,4,4),tamper=None,ell=8):
    M,K,N=shape
    _,p1,_=matmul_model(*dims,*shape,seed=8,tamper=tamper)
    variables=[]; witness={}; claims=[]
    def V(name,size,phase=1,values=None):
        v=RefVariable(name,size,phase); variables.append(v)
        if values is not None: witness[v]=values
        return v
    A=V('A',M*K,values=p1['mm.A']); B=V('B',K*N,values=p1['mm.B']); C=V('C',M*N,values=p1['mm.C'])
    gs=[]
    for suffix,size in [('m',M),('k',K),('n',N)]:
        g=V('g'+suffix,size,values=p1['mm.g'+suffix]); gs.append(g)
        sh=V('g'+suffix+'sh',size,values=p1['mm.g'+suffix+'sh'])
        claims.append(IndicatorClaim(g,sh,size))
    mc=matmul_schema()(A,B,C,V('y',K,2),V('u',K,2),V('p',K,2),M,K,N,head_dim=K)
    claims.append(mc)
    for suffix,mat,g,rows,cols,mask in [('Ar',A,gs[0],M,K,True),('Ac',A,gs[1],M,K,False),
                                      ('Br',B,gs[1],K,N,True),('Bc',B,gs[2],K,N,False)]:
        size=rows if mask else cols
        claims.append(MaskedZeroClaim(mat,g,V(suffix+'.v',size,2),V(suffix+'.masked',size,2),rows,cols,mask))
    row=protocol.NUM_BLINDING_ROWS
    for phase in (1,2):
        for v in variables:
            if v.phase==phase:
                v.row_start=row; row+=(v.length+ell-1)//ell
    return claims,variables,witness,row


def compile_reference(claims,wit,seed):
    lin,quad=[],[]
    for ci,c in enumerate(claims):
        if type(c).__name__!='MatmulClaim':
            ch=sample(c,ci,seed); wit.update(auxiliary(c,wit,ch))
            ls,qs=reference_constraints(c,ch)
        else:
            M,K,N=c.m,c.k,c.n
            rho=protocol.op_vec(seed,ci,'rho',N); lam=protocol.op_vec(seed,ci,'lam',M)
            y=[sum(wit[c.B][t*N+j]*rho[j] for j in range(N))%P for t in range(K)]
            u=[sum(wit[c.A][i*K+t]*lam[i] for i in range(M))%P for t in range(K)]
            wit.update({c.y:y,c.u:u,c.p:[a*b%P for a,b in zip(y,u)]})
            ls=[]
            for t in range(K):
                ls.append(([(c.y,t,1)]+[(c.B,t*N+j,-rho[j]) for j in range(N)],0))
            for t in range(K):
                ls.append(([(c.u,t,1)]+[(c.A,i*K+t,-lam[i]) for i in range(M)],0))
            ls.append(([(c.p,t,1) for t in range(K)]+[(c.C,i*N+j,-lam[i]*rho[j])
                       for i in range(M) for j in range(N)],0))
            qs=[(c.u,c.y,c.p,K,P-1,0)]
        lin.extend(ls);quad.extend(qs)
    return lin,quad


def canonical_case(tag,claims,variables,wit,seed,ell,mt):
    ls,qs=compile_reference(claims,wit,seed)
    linear={}
    for cid,(terms,rhs) in enumerate(ls):
        for v,i,co in terms:
            key=(v.row_start+i//ell,i%ell,cid)
            linear[key]=(linear.get(key,0)+co)%P
    quads=[]
    for x,y,z,L,a,b in qs:
        for t in range((L+ell-1)//ell):
            quads.append([x.row_start+t,y.row_start+t,z.row_start+t,min(ell,L-t*ell),a,b])
    cfg=protocol.Config(ell,2*ell,8*ell,4)
    return {'tag':tag,'claims':protocol.claims_to_json(claims,cfg),'s_op':seed.hex(),
            'lin':sorted([*k,v] for k,v in linear.items() if v),'quad':sorted(quads),
            'rhs':[[cid,rhs%P] for cid,(_,rhs) in enumerate(ls) if rhs%P], 'm_total':mt}


def direct_and_ligero(claims,variables,wit,seed,session=b'native-reference'):
    ls,qs=compile_reference(claims,wit,seed)
    vs=[Var(v.name,v.phase,v.length) for v in variables]
    lin=[Lin([(v.name,i,co) for v,i,co in ts],rhs) for ts,rhs in ls]
    quad=[Quad(x.name,y.name,z.name,a,L) for x,y,z,L,a,b in qs]
    w={v.name:val for v,val in wit.items()}
    direct=check_direct(vs,lin,quad,w)[0]
    from ligero import Prover,verify,combining_seed,query_set
    pr=Prover(vs,w,session);sc=combining_seed(pr.root[1],pr.root[2],pr.root[3])
    folds=(pr.fold_linear(lin,sc),pr.fold_quad(quad,sc),pr.fold_code(sc))
    q=query_set(pr.root[1],pr.root[2],pr.root[3],*folds)
    return direct,verify(vs,lin,quad,sc,*folds,pr.open(q),q)[0]


def run_parity(output):
    cases=[]
    for ell in (4,8):
        for shape in ((1,1,1),(3,5,7),(8,9,10)):
            for seed in (bytes(32),bytes(range(32))):
                cs,vs,w,mt=instance(dims=tuple(min(2,s) for s in shape),shape=shape,ell=ell)
                cases.append(canonical_case(f'envelope {shape} ell={ell} seed={seed[1]}',cs,vs,w,seed,ell,mt))
    Path(output).write_text(json.dumps(cases),encoding='utf-8')
    exe=ROOT/'VerInf'/'verifier'/'target'/'debug'/('compile_difftest.exe' if os.name=='nt' else 'compile_difftest')
    result=subprocess.run([str(exe),str(output)],capture_output=True,text=True)
    print(result.stdout,end='')
    if result.returncode:
        raise RuntimeError(result.stderr or 'Rust compile parity failed')
    return len(cases)


if __name__=='__main__':
    out=ROOT/'prototype'/'results'/'native_compile_parity.json'
    out.parent.mkdir(exist_ok=True)
    run_parity(out)
