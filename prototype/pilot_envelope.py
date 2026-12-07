"""Audit the pilot's public RMSNorm windows using the upstream config itself."""
import ast
from dataclasses import dataclass
import json
import math
from pathlib import Path
from catalog_padding import witness_cost

ROOT=Path(__file__).resolve().parents[1]


def audit():
    policy=json.loads((ROOT/'prototype'/'envelope_pilot.json').read_text(encoding='utf-8'))
    caps,public=policy['caps'],policy['public']
    if caps['width']!=caps['query_heads']*caps['head_dim']:
        raise ValueError('pilot uses MHA: cap width must equal heads times head dimension')
    tree=ast.parse((ROOT/'VerInf'/'prover'/'claims.py').read_text(encoding='utf-8'))
    keep=[]
    for node in tree.body:
        if isinstance(node,ast.ClassDef) and node.name=='RmsNormConfig': keep.append(node)
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id in
           ('RMS_LIMB_W','RMS_N_LIMBS','RMS_S_CAP_BITS') for t in node.targets): keep.append(node)
    ns={'dataclass':dataclass,'math':math,'P':2**64-2**32+1}
    exec(compile(ast.Module(body=keep,type_ignores=[]),'<upstream RMSNorm window audit>','exec'),ns)
    c=ns['RmsNormConfig'](B=public['context_length'],d=caps['width'],
                         s=public['integer_scale'],eps_int=public['epsilon_integer'])
    fields=('magic','y_max','y_width','slack_width','g0h_width','g1h_width','G2_width')
    catalog=json.loads((ROOT/'prototype'/'catalog_pilot.json').read_text(encoding='utf-8'))
    model=catalog['models'][0]['shape']
    maximum=(caps['width'],caps['ff_width'],caps['query_heads'],caps['layers'],caps['vocabulary'],caps['experts'])
    return {'policy':policy['name'],'status':'CPU-only public-cap width audit',
            'rmsnorm':{k:getattr(c,k) for k in fields},
            'weight_cost_multiplier_7b':witness_cost(maximum)/witness_cost(model),
            'cost_scope':'weight-slot proxy; runtime and memory unmeasured'}


if __name__=='__main__':
    result=audit();print(json.dumps(result,indent=2))
    out=ROOT/'prototype'/'results'/'pilot_envelope_audit.json'
    out.parent.mkdir(exist_ok=True);out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
