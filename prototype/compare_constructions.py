"""CPU engineering comparison; no GPU and no invented budget-proof timings.

python -B prototype/compare_constructions.py --repeats 3 --prove-padding

Measures transparent execution/checking for BOTH designs, executes a BLAKE3
bit gadget, and optionally proves the padded arithmetic subsystem with the
existing CPU Ligero. Budgeted ZK setup/proving/verification/size are unmeasured.
All reference wall times are separated from circuit counts and native costs.
"""
import argparse
from collections import Counter
from datetime import date
from fractions import Fraction
import hashlib
import json
import platform
from pathlib import Path
import statistics
import sys
from time import perf_counter
import tracemalloc
from unittest.mock import patch

import budget_reference as br
from blake3_circuit import hash_cost
from padded_dense import prepare,execute,compile_instance,statistics as padding_statistics,prove_and_verify
from witness import check_direct

ROOT=Path(__file__).resolve().parents[1]
FAMILIES={
    'crossed-small':[(2,8),(8,2)],
    'nested-small':[(2,4),(4,8)],
    'crossed-medium':[(4,16),(16,4)],
}


def steps(L,D):return L*D*(6*D+4)+5*D+6


def strict_crossover(extra_setup,online_saving):
    """Same units required; None means no possible strict online win."""
    if online_saving<=0:return None
    return max(1,int(Fraction(extra_setup)//Fraction(online_saving))+1)


class HashAudit:
    def __init__(self):
        sys.path.insert(0,str(ROOT/'.build-python'))
        try:
            from blake3 import blake3
        except ImportError as exc:
            raise RuntimeError('BLAKE3 needed: install prototype/requirements-cpu.txt') from exc
        self.digest=blake3;self.lengths=Counter()

    def __call__(self,*parts):
        data=b''.join(parts);self.lengths[len(data)]+=1
        return self.digest(data).digest()

    def reset(self):self.lengths.clear()


def measure(call,repeats):
    durations=[]
    for _ in range(repeats):
        start=perf_counter();result=call();durations.append(perf_counter()-start)
        if result is False:raise AssertionError('reference checker rejected')
    return {'median_seconds':statistics.median(durations),'samples_seconds':durations}


def peak_allocation(call):
    tracemalloc.start()
    try:
        value=call();_,peak=tracemalloc.get_traced_memory()
        if value is False:raise AssertionError('reference checker rejected')
        return peak
    finally:tracemalloc.stop()


def private_hash_estimate(budget,costs):
    layout=br.public_layout(budget);hp=layout['program_path'];hm=layout['memory_path']
    nodes=budget*(hp+2*hm)
    leaves=3*budget
    core=(nodes*costs['node']['core_constraints']+
          budget*(costs['code_leaf']['core_constraints']+2*costs['word_leaf']['core_constraints']))
    return {'step_internal_node_hashes':nodes,'step_leaf_hashes':leaves,
            'step_hash_core_constraints':core,
            'hash_calls_even_if_every_hash_cost_one_constraint':nodes+leaves,
            'scope':'specified unoptimized BLAKE3 circuit, step hashes only; no universal lower bound',
            'excluded':['input/output binding','initial/final authentication','path muxes',
                        'interpreter and live ranges','word canonicality','model setup/bridge','ZK protocol overhead']}


def instance_digest(instance):
    """Layout fingerprint, excluding the explicitly public output value."""
    vs,ls,qs,_=instance
    if not ls[-1].terms or any(not name.endswith('.high') for name,i,c in ls[-1].terms):
        raise ValueError('expected a final public output pin')
    public=([vars(v) for v in vs],[(c.terms,0 if j==len(ls)-1 else c.rhs)
                                  for j,c in enumerate(ls)],[vars(q) for q in qs])
    return hashlib.sha256(json.dumps(public,sort_keys=True).encode()).hexdigest()


def run_family(name,shapes,repeats,costs,prove_padding):
    capL=max(L for L,D in shapes);capD=max(D for L,D in shapes)
    b=max(steps(L,D) for L,D in shapes);hash_est=private_hash_estimate(b,costs)
    cases=[];layouts=set();coefficient_layouts=set()
    # Exact same family admission is checked locally for both registrations.
    # No policy/model setup ZK proof is implemented or timed on either side.
    for L,D in shapes:
        audit=HashAudit()
        with patch.object(br,'H',audit):
            start=perf_counter();m=br.make_model(L,D,b)
            if (L,D) not in shapes or not br.check_onboarding(m):raise AssertionError('registration')
            budget_setup_s=perf_counter()-start
            start=perf_counter();padded=prepare(m,capL,capD)
            padding_prepare_s=perf_counter()-start
            trace=br.make_trace(m);records,out=execute(padded)
            if out!=br.direct_dense(m) or trace['output']!=out:raise AssertionError('differential output')
            s_op=bytes(range(32)) # fixed public coefficient fixture, not a deployed transcript
            instance=compile_instance(padded,records,s_op,expected_output=out)
            old=compile_instance(padded,records,s_op,expected_output=out,fused=False)
            if not check_direct(*instance)[0] or not check_direct(*old)[0]:raise AssertionError('padding constraints')
            ps=padding_statistics(instance);oldstats=padding_statistics(old)
            coefficient_layouts.add(instance_digest(instance))
            layouts.add(json.dumps(br.public_layout(b),sort_keys=True))
            check=lambda:br.check_execution(m['gamma'],b,trace['input_root'],out,trace)
            audit.reset()
            if not check():raise AssertionError('execution')
            counts=dict(sorted(audit.lengths.items()))
            expected_nodes=b*(br.public_layout(b)['program_path']+2*br.public_layout(b)['memory_path'])
            # check_execution also computes Q0 (3 joins), the PUBLIC zero
            # subtree (hp joins), and the final result path (hm joins).
            extra=3+br.public_layout(b)['program_path']+br.public_layout(b)['memory_path']
            if counts.get(68)!=expected_nodes+extra:raise AssertionError('hash instrumentation')
            ref={
                'budget_setup_and_transparent_registration_seconds':budget_setup_s,
                'padding_matrix_preparation_seconds':padding_prepare_s,
                'budget_witness_generation':measure(lambda:br.make_trace(m),repeats),
                'budget_witness_checking':measure(check,repeats),
                'padding_witness_generation':measure(lambda:execute(padded),repeats),
                'padding_constraint_checking':measure(lambda:check_direct(*instance)[0],repeats),
                'budget_trace_peak_python_allocation_bytes':peak_allocation(lambda:br.make_trace(m)),
                'padding_trace_peak_python_allocation_bytes':peak_allocation(lambda:execute(padded)),
                'scope':'transparent Python CPU references; not ZK speed/size/memory comparisons'}
            total=ps['linear_constraints']+ps['quadratic_scalar_constraints']
            ps['total_scalar_constraints']=total
            cases.append({'architecture':{'layers':L,'width':D},'actual_scalar_instructions':steps(L,D),
                'output_matches_both_references':True,'padding_fused':ps,
                'fused_saving':{'field_slots':oldstats['witness_field_slots']-ps['witness_field_slots'],
                                'linear_ties':oldstats['linear_constraints']-ps['linear_constraints']},
                'budget_check_hash_queries_by_byte_length':counts,'reference_cpu_measurements':ref,
                'hash_gadget_constraints_over_padding_constraints':hash_est['step_hash_core_constraints']/total,
                'uniform_hash_constraint_price_needed_to_fit_padding_before_other_costs':total/(expected_nodes+3*b),
                'padding_ligero_arithmetic_subsystem':prove_and_verify(instance) if prove_padding else None})
    if len(layouts)!=1 or len(coefficient_layouts)!=1:raise AssertionError('model-dependent public layout')
    return {'name':name,'admitted_family':shapes,'coordinate_caps':{'layers':capL,'width':capD},
            'common_budget':b,'coordinate_envelope_scalar_instructions':steps(capL,capD),
            'scalar_instruction_reduction':steps(capL,capD)/b,
            'same_public_layout_for_family':True,'budget_layout':br.public_layout(b),
            'budget_private_hash_gadget':hash_est,'cases':cases,
            'unmeasured':{'budget_zk_setup_seconds':None,'budget_zk_prove_seconds':None,
                          'budget_zk_verify_seconds':None,'budget_zk_proof_bytes':None,
                          'native_verinf_performance':None,'certificate_bridge_cost':None}}


def write_report(result,path):
    lines=['# Budgeted private execution versus padding: CPU engineering gate',
      '',f"Updated {result['date']}. Generated by `prototype/compare_constructions.py`.",
      '', 'Section 6 is sufficient as a conditional construction and a prototype specification.',
      'It does not establish an efficiency improvement. Keep padding as the current implementation',
      'baseline; the scalar private-memory machine is a correctness reference, not the next production backend.',
      '', 'The proof design has two stages: a cached model certificate and per-request execution proofs.',
      'This is not recursive proof aggregation. The online statement binds the certified model roots.',
      '', '## What was implemented',
      '', '- An executable BLAKE3 bit circuit with checked Boolean, XOR and modular-add equations.',
      '  It matches standard vectors and independent native BLAKE3 at block/chunk boundaries.',
      '- A padded dense arithmetic subsystem using the existing CPU Ligero, with fused products,',
      '  complete-reduction floor rounding, output ranges, shared-width ties and cross-layer chaining.',
      '- A reproducible comparison with the existing budget reference for three small families.',
      '  Both references are checked against the same plaintext model and locally admitted family.',
      '- Negative tests for altered hash bits/carries, forged layer inputs, out-of-range remainders',
      '  and malformed public layouts. Fused and unfused compilers are compared directly.',
      '', '## Circuit counts',
      '', '| Family (layers, width) | Common scalar budget | Rectangle instructions | Padded arithmetic constraints | Budget private-hash core constraints |',
      '|---|---:|---:|---:|---:|']
    for f in result['families']:
        c=f['cases'][0]
        shapes=', '.join(f'({L}, {D})' for L,D in f['admitted_family'])
        lines.append(f"| {shapes} | {f['common_budget']:,} | {f['coordinate_envelope_scalar_instructions']:,} | "
                     f"{c['padding_fused']['total_scalar_constraints']:,} | {f['budget_private_hash_gadget']['step_hash_core_constraints']:,} |")
    lines.extend(['',
      'Counts are for the explicitly implemented toy circuits, not a universal lower bound or native VerInf measurements.',
      'Padded counts include bit-based output ranges, input/output pins and layer chaining; cached model/weight binding is excluded.',
      'Budget counts contain only step-hash cores in the specified unoptimized BLAKE3 gadget. They exclude the interpreter,',
      'path selectors, canonical encodings, I/O binding, setup bridge, and proof-system overhead.',
      'The large hash circuits are extrapolated from the checked gadget and counted paths; they are not materialized or proved.',
      'Both sides omit the model-policy registration proof; family admission is checked locally.',
      '', 'The bit gadget uses 18,848 core constraints per BLAKE3 compression. A domain-separated node is',
      '68 bytes and needs two compressions; the scalar word and code leaves need one each.',
      'This can change with constant folding, custom gates, lookup tables or different commitments.',
      'It is not an impossibility result for architecture-private execution.',
      '', '## Why the scalar baseline loses',
      '', '1. It replaces a matrix-level check with many scalar instruction checks. The padding',
      '   construction retains Freivalds batching; operation counts alone miss that advantage.',
      '2. Each instruction authenticates code, an old memory path and a prospective memory update,',
      '   including dummy and non-store instructions, keeping the public circuit independent of the program.',
      '3. For the small crossed family there are 32,486 step hash calls. Even assigning a hypothetical',
      '   single constraint to every hash gives more constraints than the padded arithmetic subsystem.',
      '   That is a diagnostic of this representation, not a theorem about all backends.',
      '4. In the nested family the largest real model already attains every cap: there is no',
      '   cross-coordinate padding saving. Our current Llama-2-style 7B/13B pilot has this pattern',
      '   in its main architectural dimensions.',
      '', 'One-time certification amortizes only setup. If online execution is more expensive,',
      'increasing the number of requests cannot recover that additional online cost.',
      'No numerical crossover is claimed because setup/bridge ZK costs remain unmeasured.',
      '', '## Reference measurements',
      '', 'These are transparent Python CPU timings, not an end-to-end ZK comparison. The separate',
      'Ligero timings cover only the padded arithmetic subsystem. There is no budget ZK timing or proof size.',
      '', '| Family/model | Budget witness check (ms, median) | Padding constraint check (ms, median) | Padding Ligero prove / verify (ms) |',
      '|---|---:|---:|---:|'])
    for f in result['families']:
        for c in f['cases']:
            a=c['architecture'];r=c['reference_cpu_measurements'];p=c['padding_ligero_arithmetic_subsystem']
            proof=f"{1000*p['prove_seconds']:.1f} / {1000*p['verify_seconds']:.1f}" if p else 'not run'
            lines.append(f"| {f['name']} ({a['layers']}, {a['width']}) | "
                f"{1000*r['budget_witness_checking']['median_seconds']:.2f} | "
                f"{1000*r['padding_constraint_checking']['median_seconds']:.2f} | {proof} |")
    lines.extend(['', 'Raw samples and Python allocation peaks are in `prototype/results/construction_comparison.json`.',
      'Allocation peaks are from tracemalloc for witness generation, not native prover or GPU peak memory.',
      'Public-layout checks exclude the explicitly public output value; outputs remain an allowed leakage channel.',
      '', '## Requirements for further evaluation',
      '', 'We will need native fused rescaling and full-model integration before measuring LLM performance.',
      'An alternative budget backend will need authenticated tensor operations that preserve batched',
      'matrix identities, including root binding, boundaries, and complete-reduction rounding.',
      'A comparison will need matched policies, ranges, soundness, and commitment assumptions.',
      '', 'Reproduce:', '', '```sh',
      'python -B prototype/run_cpu_checks.py',
      'python -B prototype/compare_constructions.py --repeats 3 --prove-padding', '```',
      '', 'BLAKE3 is optional for the standard test suite (native differential test skips if absent),',
      'but required for the benchmark. Install `prototype/requirements-cpu.txt` or use `.build-python`.', ''])
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text('\n'.join(lines),encoding='utf-8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repeats',type=int,default=3)
    parser.add_argument('--prove-padding',action='store_true')
    parser.add_argument('--output',type=Path,default=ROOT/'prototype/results/construction_comparison.json')
    parser.add_argument('--report',type=Path,default=ROOT/'docs/10-budget-vs-padding-engineering.md')
    args=parser.parse_args()
    if args.repeats<1:parser.error('repeats must be positive')
    costs={name:hash_cost(n) for name,n in [('node',68),('code_leaf',48),('word_leaf',44)]}
    result={'date':date.today().isoformat(),'python':platform.python_version(),'platform':platform.platform(),
            'source_sha256':{name:hashlib.sha256((ROOT/'prototype'/name).read_bytes()).hexdigest()
                             for name in ('compare_constructions.py','padded_dense.py','blake3_circuit.py','budget_reference.py')},
            'section_6_assessment':'sufficient conditional design for experiments; not a demonstrated faster ZK backend',
            'proof_composition':'two-stage cached certificate plus executions; not recursive proof aggregation',
            'hash_gadget':costs,
            'families':[run_family(name,shapes,args.repeats,costs,args.prove_padding) for name,shapes in FAMILIES.items()],
            'decision':'retain padding as implementation baseline; scalar private Merkle-RAM is not a cost-competitive candidate in these circuit counts',
            'limits':['toy dense arithmetic, not LLMs','same locally admitted family; model-policy proofs excluded on both sides',
                      'padding uses bit ranges, not native table settlement','budget hash gadget unoptimized; different backends can change its cost',
                      'CPU witness times do not establish a ZK speedup','full-model GPU evaluation requires native integration']}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    write_report(result,args.report)
    for family in result['families']:
        case=family['cases'][0];p=case['padding_fused']
        print(f"{family['name']}: budget={family['common_budget']}, rectangle={family['coordinate_envelope_scalar_instructions']}, "
              f"padding constraints={p['total_scalar_constraints']}, private hash gadget={family['budget_private_hash_gadget']['step_hash_core_constraints']:,}")
    print('Results:',args.output)
    return 0


if __name__=='__main__':raise SystemExit(main())
