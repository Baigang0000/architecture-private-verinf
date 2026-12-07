"""Fused, padded dense arithmetic subsystem for the CPU comparison.

Same toy semantics as budget_reference: scalar seed, L width-D dense layers,
floor rescale after each complete dot product, final sum. Inactive layers use
scale*identity on active lanes. Every cap lane/layer is evaluated.
The existing Ligero prototype proves the arithmetic, padding, chaining and
bit ranges. This is a subsystem benchmark: persistent-weight/model-policy
registration and its binding are NOT implemented by this wrapper.
"""
from dataclasses import dataclass
from time import perf_counter
import secrets

from budget_reference import P,direct_dense
from claims import Var,Lin,Quad,compile as compile_claims
from witness import matmul_phase2,check_direct
import ligero


@dataclass
class PaddedModel:
    layers:int
    width:int
    active_width:int
    matrices:list
    shift:int=3
    output_bits:int=24


def prepare(model,cap_layers,cap_width,shift=3,output_bits=24):
    L,D=model['architecture']
    if L>cap_layers or D>cap_width:raise ValueError('outside padding envelope')
    if cap_width*(1<<(output_bits-1))*8+(1<<(shift+output_bits-1))>=P:
        raise ValueError('no-wrap profile')
    matrices=[]
    for layer in range(cap_layers):
        b=[0]*(cap_width*cap_width)
        for i in range(D):
            for k in range(D):
                # B is k-by-i; the model stores weight matrices i-by-k.
                b[k*cap_width+i]=(model['weights'][(layer*D+i)*D+k]
                    if layer<L else ((1<<shift) if i==k else 0))%P
        matrices.append(b)
    return PaddedModel(cap_layers,cap_width,D,matrices,shift,output_bits)


def signed(x):return x if x<=P//2 else x-P


def execute(model,input_value=16):
    D=model.width;scale=1<<model.shift
    x=[input_value if i<model.active_width else 0 for i in range(D)]
    records=[]
    for b in model.matrices:
        raw=[sum(x[k]*signed(b[k*D+i]) for k in range(D)) for i in range(D)]
        high=[v//scale for v in raw];low=[v%scale for v in raw]
        if any(not -(1<<(model.output_bits-1))<=v<(1<<(model.output_bits-1)) for v in high):
            raise ValueError('output outside declared range')
        records.append({'A':[v%P for v in x],'B':b,'high':[v%P for v in high],'low':low})
        x=high
    return records,sum(x)%P


def compile_instance(model,records,s_op,input_value=16,expected_output=None,fused=True):
    """Build public-cap constraints; the real active width is witness-only."""
    D=model.width;bits=model.output_bits;scale=1<<model.shift
    if len(records)!=model.layers or any(len(r[k])!=size for r in records
            for k,size in (('A',D),('B',D*D),('high',D),('low',D))):
        raise ValueError('record shape differs from public envelope')
    claims=[{'op':'env_matmul','name':f'l{j}','M':1,'K':D,'N':D} for j in range(model.layers)]
    variables,linears,quads=compile_claims(claims,s_op)
    wit={}
    def var(name,length,values):
        variables.append(Var(name,1,length));wit[name]=values;return name
    for j in range(model.layers):
        rec=records[j]
        nm=f'l{j}';g=[int(i<model.active_width) for i in range(D)]
        local={'mm.A':rec['A'],'mm.B':rec['B'],
               'mm.C':[(scale*h+l)%P for h,l in zip(rec['high'],rec['low'])],
               'mm.gm':[1],'mm.gk':g,'mm.gn':g,
               'mm.gmsh':[0],'mm.gksh':g[1:]+[0],'mm.gnsh':g[1:]+[0]}
        wit.update({nm+k[2:]:v for k,v in local.items()})
        wit.update({nm+k[2:]:v for k,v in matmul_phase2(local,s_op,j,1,D,D).items()})
        hi=var(nm+'.high',D,rec['high']);lo=var(nm+'.low',D,rec['low'])
        shifted=[signed(v)+(1<<(bits-1)) for v in rec['high']]
        sh=var(nm+'.shift',D,shifted)
        for i in range(D):
            linears.append(Lin([(sh,i,1),(hi,i,-1)],1<<(bits-1)))
            if j==0:linears.append(Lin([(nm+'.A',i,1),(nm+'.gk',i,-input_value)]))
            else:
                linears.append(Lin([(nm+'.A',i,1),(f'l{j-1}.high',i,-1)]))
                for which in ('gk','gn'):
                    linears.append(Lin([(nm+'.'+which,i,1),('l0.'+which,i,-1)]))
            linears.append(Lin([(nm+'.gk',i,1),(nm+'.gn',i,-1)]))
        linears.append(Lin([(nm+'.gm',0,1)],1))
        for kind,source,width,values in (('low',lo,model.shift,rec['low']),('shift',sh,bits,shifted)):
            planes=[]
            for bit in range(width):
                name=var(nm+f'.{kind}.bit{bit}',D,[(v>>bit)&1 for v in values])
                planes.append(name);quads.append(Quad(name,name,name,-1,D))
            for i in range(D):
                linears.append(Lin([(source,i,1)]+[(n,i,-(1<<bit)) for bit,n in enumerate(planes)]))
        if not fused:
            for i in range(D):linears.append(Lin([(nm+'.C',i,1),(hi,i,-scale),(lo,i,-1)]))
    if fused:
        full={f'l{j}.C' for j in range(model.layers)}
        variables=[v for v in variables if v.name not in full]
        rewritten=[]
        for c in linears:
            terms=[]
            for name,i,coef in c.terms:
                if name in full:
                    terms.extend([(name[:-2]+'.high',i,coef*scale),(name[:-2]+'.low',i,coef)])
                else:terms.append((name,i,coef))
            rewritten.append(Lin(terms,c.rhs))
        linears=rewritten
        for name in full:del wit[name]
    if expected_output is not None:
        linears.append(Lin([(f'l{model.layers-1}.high',i,1) for i in range(D)],expected_output))
    return variables,linears,quads,wit


def statistics(instance):
    vs,ls,qs,_=instance
    _,rows=ligero.layout(vs)
    return {'witness_field_slots':sum(v.length for v in vs),
            'linear_constraints':len(ls),'quadratic_scalar_constraints':sum(q.extent for q in qs),
            'linear_nonzero_coefficients':sum(len(c.terms) for c in ls),
            'encoded_rows':sum(rows.values()),'row_width':ligero.ELL,
            'range_method':'bit decomposition; native table lookups may cost differently',
            'scope':'arithmetic/padding/chaining/ranges; excludes cached model/weight binding'}


def prove_and_verify(instance):
    vs,ls,qs,wit=instance
    ok,why=check_direct(vs,ls,qs,wit)
    if not ok:raise AssertionError(why)
    start=perf_counter();pr=ligero.Prover(vs,wit,secrets.token_bytes(32))
    comb=ligero.combining_seed(pr.root[1],pr.root[2],pr.root[3])
    qlin=pr.fold_linear(ls,comb);qhad=pr.fold_quad(qs,comb);qcode=pr.fold_code(comb)
    cols=ligero.query_set(pr.root[1],pr.root[2],pr.root[3],qlin,qhad,qcode)
    opened=pr.open(cols);prover_s=perf_counter()-start
    start=perf_counter();ok,why=ligero.verify(vs,ls,qs,comb,qlin,qhad,qcode,opened,cols)
    verifier_s=perf_counter()-start
    if not ok:raise AssertionError(why)
    return {'prove_seconds':prover_s,'verify_seconds':verifier_s,
            'status':'accepted by existing CPU Ligero; arithmetic subsystem only'}
