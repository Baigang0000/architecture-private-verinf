"""Exact minimum-entropy feasible partition DP, reconstructed from doc 06.

python -B catalog_padding.py --catalog catalog_pilot.json --caps 1.25 1.5 2 3
Inputs and illustrative priors are explicit. This is not the missing historical
scratchpad; no claim is made that it reproduces undocumented 13-model inputs.
Public profiles are part of the observation: models in different profiles
cannot share a group. Cost comparisons use integer arithmetic and exact caps.
"""
import argparse
from fractions import Fraction
from functools import lru_cache
import json
import math
from pathlib import Path


def witness_cost(s):
    """Weight-slot proxy, including ALL expert weights, not just one trace.

    Shape order: residual width, FF width, query heads, depth, vocabulary,
    expert count. This proxy omits activation, GQA, tied-embedding and other
    operation costs; use a fuller callable for measured deployments.
    """
    d,ff,h,L,V,E=s
    return L*(4*d*d+3*E*d*ff)+2*V*d


def entropy(weights):
    total=sum(weights)
    return -sum((w/total)*math.log2(w/total) for w in weights if w)


def optimal_partition(sizes,weights,cap,cost=witness_cost,profiles=None):
    n=len(sizes)
    if not 1 <= n <= 18 or len(weights)!=n or any(not math.isfinite(w) or w<=0 for w in weights):
        raise ValueError('1..18 models with strictly positive prior weights required')
    width=len(sizes[0])
    if not width or any(len(s)!=width or any(type(x) is not int or x<1 for x in s) for s in sizes):
        raise ValueError('all shapes must have equal positive dimensions')
    cap=Fraction(str(cap))
    if cap < 1: raise ValueError('overhead cap must be at least 1')
    profiles=profiles if profiles is not None else ['shared']*n
    if len(profiles)!=n: raise ValueError('profile count mismatch')
    limit=1<<n;total=sum(weights)
    maxima=[None]*limit;mass=[0]*limit;floor=[0]*limit;profile=[None]*limit
    feasible=[False]*limit;penalty=[0.0]*limit;maxima[0]=(0,)*width
    costs=[cost(s) for s in sizes]
    if any(c<=0 for c in costs): raise ValueError('positive cost required')
    for mask in range(1,limit):
        bit=mask & -mask;i=bit.bit_length()-1;rest=mask^bit
        maxima[mask]=tuple(max(a,b) for a,b in zip(maxima[rest],sizes[i]))
        mass[mask]=mass[rest]+weights[i]
        floor[mask]=min(floor[rest],costs[i]) if rest else costs[i]
        # None is the sentinel for an incompatible PUBLIC profile mixture.
        profile[mask]=profiles[i] if not rest else (profiles[i] if profile[rest]==profiles[i] else None)
        feasible[mask]=(profile[mask] is not None and
                        cost(maxima[mask])*cap.denominator <= floor[mask]*cap.numerator)
        p=mass[mask]/total;penalty[mask]=-p*math.log2(p)
    choice={}
    @lru_cache(None)
    def dp(mask):
        if not mask: return 0.0
        anchor=mask & -mask;best=float('inf');sub=mask
        while sub:
            if sub & anchor and feasible[sub]:
                score=penalty[sub]+dp(mask^sub)
                if score < best-1e-14:
                    best=score;choice[mask]=sub
            sub=(sub-1)&mask
        return best
    full=limit-1;leakage=dp(full);groups=[]
    while full:
        group=choice[full];groups.append({'indices':[i for i in range(n) if group>>i&1],
                                        'shape':list(maxima[group]),'mass':mass[group]/total,
                                        'cost':cost(maxima[group]),'profile':profile[group]})
        full^=group
    return {'cap':str(cap),'prior_entropy_bits':entropy(weights),
            'leakage_bits':leakage,'groups':groups}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--catalog',type=Path,default=Path(__file__).with_name('catalog_pilot.json'))
    parser.add_argument('--caps',nargs='+',default=['1.25','1.5','2','3'])
    parser.add_argument('--output',type=Path)
    args=parser.parse_args();catalog=json.loads(args.catalog.read_text(encoding='utf-8'))
    models=catalog['models'];results=[]
    for cap in args.caps:
        result=optimal_partition([m['shape'] for m in models],[m['prior_weight'] for m in models],
                                 cap,profiles=[m['public_profile'] for m in models])
        for group in result['groups']:
            group['models']=[models[i]['name'] for i in group['indices']]
        results.append(result)
    out={'catalog':str(args.catalog.name),'scope':catalog['scope'],'results':results}
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(out,indent=2))


if __name__=='__main__': main()
