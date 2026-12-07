"""Exact-integer references for padding-sensitive normalization (no GPU).

These validate operation semantics, not native limb/range-table integration.
"""
from math import isqrt


def active_width(gamma):
    if not gamma or any(g not in (0,1) for g in gamma) or any(a<b for a,b in zip(gamma,gamma[1:])):
        raise ValueError('prefix Boolean indicator required')
    d=sum(gamma)
    if not d: raise ValueError('normalization needs at least one active lane')
    return d


def rmsnorm_reference(x,gamma,scale=16,eps_int=1):
    if len(x)!=len(gamma) or scale<1 or eps_int<1:
        raise ValueError('matching shape, positive scale and epsilon required')
    d=active_width(gamma)
    if any(value and not g for value,g in zip(x,gamma)):
        raise ValueError('canonical padding required before normalization')
    magic=d*scale**4
    total=sum(value*value for value in x)+d*eps_int
    y=isqrt(magic//total)
    if y*y*total<magic: y+=1
    return {'d':d,'magic':magic,'total':total,'y':y,'out_full':[value*y for value in x]}


def restrict_argmax(scores,gamma,bound):
    active_width(gamma)
    if len(scores)!=len(gamma) or bound<0 or any(abs(x)>bound for x in scores):
        raise ValueError('score range or shape violation')
    bias=2*bound+1
    return [x-bias*(1-g) for x,g in zip(scores,gamma)]


def neutral_lookup(keys,gamma,table):
    if 0 not in table or len(keys)!=len(gamma):
        raise ValueError('valid neutral key and matching shape required')
    if any(g not in (0,1) for g in gamma): raise ValueError('Boolean activity required')
    return [table[key*g]*g for key,g in zip(keys,gamma)]
