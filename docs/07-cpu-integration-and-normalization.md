# CPU integration and local normalization review

> Historical working note. This file retains an earlier project snapshot,
> including its task lists and provisional claims. See the
> [current README](../README.md) for implemented scope and reproducible commands.

November 10 update: the [project review](11-project-review-and-next-steps.md)
records a repaired T9 private-read argument, its exact network CPU backend,
finite-cap WINDOW correction, and new compatible-sampling/cost proofs.
The projected read-LogUp proposal is superseded and its 15% estimate withdrawn.
Current gate: 31 original checks plus 79 standard unittest methods (82 native),
with 12 compile-parity cases. The dated results below describe earlier scope.

Updated 2026-10-14. GPU work is explicitly left open at the user's request.

November 4 engineering update: the [budget-vs-padding comparison](10-budget-vs-padding-engineering.md)
adds 9 regression methods, an executable BLAKE3 gadget and padded dense
arithmetic proofs. The current standard command runs 31 original checks plus
49 unittest methods. Native GPU integration remains open. The scalar budget
machine is retained as a correctness reference; fused padding remains the
implementation baseline.

October 21 theory extension: [fused rescale](08-fused-matmul-rescale.tex)
and [reusable model/private execution](09-model-certificate-and-budget.tex)
are now derived and included in both PDFs. Thirteen new regression tests are
included in the standard CPU command (31 original checks plus 40 unittest
methods without `--native`). The new machine reference is transparent and
does not implement a ZK backend; the native status below remains unchanged.

## Implemented and checked

- Original standalone gate: 31/31 checks pass.
- Added 30 unittest methods: security/transcript (9), T9 (8), local normalization (6), catalog solver (4), native bridge (3). Subtests cover further shapes and attacks.
- Native compiler parity: 12/12 cases bit-exact against the independent Rust compiler, at ELL 4 and 8, including partial rows and singleton dimensions.
- Existing Rust tests: 21/21 pass after the new handlers.

Run `python -B prototype/run_cpu_checks.py` for the standard-library tests.
Install `prototype/requirements-cpu.txt` for native hashing, build the Rust
`compile_difftest` binary, then run `python -B prototype/run_cpu_checks.py --native`.
The local build used Python 3.14 and Cargo/Rust 1.94, with BLAKE3 1.0.11 on Python
and the versions pinned in VerInf/verifier/Cargo.lock on Rust.

Native entrypoint: `VerInf/prover/architecture_claims.py:envelope_matmul_claims`.
It returns three IndicatorClaims, one ordinary MatmulClaim, and four
MaskedZeroClaims. The caller supplies cap-shaped matrices and shared dimension
indicators in round 1, including the shifted indicator copies. T2 projects rows
or columns and pins the inactive projection to zero. No C-side mask is added:
correct multiplication plus canonical A/B padding implies canonical C padding.

The native T1 compiler uses existing identity/vector packets with one dummy
zero equation to implement the exact shifted-copy ties without a new CUDA
kernel. The GPU compiler is registered in claims.py; its CUDA execution has
not been exercised here. CPU tests load the real MatmulClaim dataclass schema
without importing torch, use VerInf's actual BLAKE3 challenges/JSON serializer,
and compare the reference equations with Rust. CPU Ligero tests are still the
standalone argument; they are not full native protocol or CUDA tests.

## Security fixes

The prototype now derives/verifies its combining seed from all three roots,
checks declared row counts and column lengths, and derives audit queries from
the roots and every sent fold. Regression tests cover stale-query adaptive
forgeries, all three polynomial degree bounds, changed roots/seeds, missing
columns, blinding subspace conditions, and identical public layouts at different
hidden sizes.

A further issue found during this pass: row pads and polynomial masks previously
used the caller's session tag as their random seed, and polynomial masks used
Python's non-cryptographic random.Random. A public/reused tag would expose or
repeat the masks. Normal Prover calls now draw fresh private 32-byte seeds with
secrets and expand domain-separated masks with the prototype hash PRF. A test
reuses the same public tag and checks that commitments/masks change. An explicit
masking_seed argument is available solely for repeatable private-seed fixtures;
it must not be public or reused in real proofs. This remains a toy research
argument, not a production security audit. Its operation challenges still bind
to a deterministic hash of the round-1 values rather than a native round-1 root.

## T9 scope and normalization of private reads

The submission follow-up adds a complete fixed-point top-1 layer in
`prototype/t9_layer.py`: one permutation, one combined X/H reader, three fused
pins, exact activation-graph membership, Hadamard, and canonical remainders.
Nine new methods pass, including all 27 small routings and honest/forged whole
layers through CPU Ligero. The graph is a small public quantized-SiLU fixture;
the native registry, routing argmax and shared architecture masks still need
integration. The complete conditional composition proof is in doc 14.
The single-matmul results below describe the earlier reference.


sorted_experts.py implements one indexed matmul with a committed sorted trace,
one-hot routing, counts, boundaries, bounded sortedness differences, cubic tuple
compression/inverse-sum permutation binding, prefix recurrence, expert weight
projections, and the aggregate Freivalds pin. Tests reject duplicate tokens,
wrong experts with consistently recomputed wrong outputs, boundary/selector
tampering, changed sorted rows, and forged prefix reads. Both honest and false
outputs are checked through the standalone Ligero pipeline. Empty blocks and
E=8/64/128 are covered at toy dimensions.

Private prefix reads use **round-1 one-hot position selectors** and exact
round-2 products against the deterministic prefix table. This normalizes the
read into existing linear/quadratic constraints and avoids a freely chosen
round-2 gather. It costs O(E*T*d), so it validates semantics and commitment
ordering but does not validate the paper's efficient read-LogUp implementation,
full three-matmul SwiGLU trace, 15% estimate, or its precise error ledger.

T9 currently covers **top-1**. Standard Mixtral-8x7B config specifies
num_experts_per_tok=2 ([author config](https://huggingface.co/mistralai/Mixtral-8x7B-v0.1/blob/main/config.json)).
Top-2 needs an expanded selected-expert trace and a proved weighted combination;
the current gadget cannot simply be applied to that checkpoint unchanged.
Sorting here uses ordinary Python sort; production timing privacy still needs
the prescribed data-oblivious/fixed-shape implementation.

## Local normalizations adopted

1. **Field coefficients:** Lin combines duplicate (variable,index) terms modulo
   P, drops cancelling/zero terms, and reduces RHS values. It preserves equation
   positions, quadratic order, and challenge indexing. This reduces local
   compiler clutter; no measured runtime saving is claimed.
2. **Safe reference accumulation:** Rust compile_difftest now uses field::add
   rather than overflowing u64 addition while merging duplicate terms.
3. **RMSNorm:** keep padded inputs zero and derive d, d*epsilon, and d*scale^4
   from the active indicator. Exact integer tests cover negative inputs, zero
   input rows, uniqueness of the rsqrt bracket, and rejection of dead-lane junk
   or zero active width. Replacing d by the cap changes live outputs.
4. **Lookups:** mux dead keys to a valid table key *before* lookup, then zero
   the output. Tests cover an out-of-domain dead key and a table with f(0)!=0.
5. **Argmax:** a bias greater than the complete score-range span prevents a
   padded high score from winning against the minimum active score.

## Per-operation review and remaining obligations

| Operation | Review outcome / next obligation |
|---|---|
| Matmul | T1/T2 and the native schema are checked. Rescale and real-weight model-builder wiring remain open. Indicators must be shared across related tensors. |
| RMSNorm | Active-width semantics checked; public-cap range windows audited using the upstream RmsNormConfig. Native hidden-constant and limb/carry integration remains open; d>=1 must be pinned. |
| Softmax | A whole dead head may produce probabilities because its value trace is provably zero. Appending zero logits to a live row changes the denominator: do not use this shortcut to hide sequence length or vocabulary. S and attention pattern stay public. |
| SiLU | Zero-input residual freedom must be neutralized by an audited downstream zero multiply; sign-at-zero uniqueness pin is still an upstream fix to implement/review. |
| RoPE | Pair padding must preserve both lanes, head dimension and schedule. Pilot fixes the schedule publicly; a union-table selector requires separate validation. |
| MoE routing | Toy bias semantics checked. Full range bounds, tie/gap words and active-expert indicator binding remain native integration work. Top-2 is outside current T9 scope. |
| Surprisal | Mask lookup keys and exponentials before the vocabulary sum; bias argmax candidates. Exact full integer Log/Exp/surprisal machinery remains untested with hidden vocabulary. |
| Embedding/token binding | Padded weights alone do not bind token ids to the active vocabulary. Keep the range/domain and token commitment bindings from the construction; no new native hidden-vocab test yet. |
| Hidden wiring/depth | T8's original direct tests pass. Full-model identity-layer equivalence, shared indicators and fixed public skeleton remain to be tested. |

This is an implementation-oriented review of local invariants, not an
adversarial proof audit of every upstream gadget. Removing additional masks
requires a proved invariant on the consuming operation; no such blanket removal
is adopted here.

## Pilot envelope

envelope_pilot.json fixes a Llama-2-style 7B/13B dense MHA family: L<=40,
d<=5120, d_ff<=13824, H<=40, d_h=128, V=32000, E=1. Context S=4,
causal attention, SwiGLU, RoPE base 10000, internal scale 4096, and integer
epsilon 64 are public. This is an integration policy, not evidence of a
real-weight full-model run. Confirm downloaded checkpoint configs before use.
Width must equal 128 times active heads; active depth and FF width are hidden.

pilot_envelope.py evaluates the actual upstream RMSNorm cap configuration:
y_max=2097152, y_width=21, slack_width=59, G2_width=25; all of its checked
width assertions pass. The weight-slot proxy ratio for the smaller model is
1.9316x. This is not a runtime, proof-size or peak-memory benchmark.

## Catalog reproducibility

The original catalog_padding.py scratchpad and exact 13-model prior/config
snapshot were not found. The new solver reconstructs the documented exact
subset DP, tested against exhaustive small partitions and exact cap boundaries.
A checked-in two-model pilot with explicit equal priors is reproducible: one
bit leaks at caps 1.25x and 1.5x; zero bits at 2x and 3x, for this proxy/profile.
Results are in prototype/results/catalog_pilot_results.json.

The older 13-model numbers in doc 06 are archived, **unreproduced** results.
Restoring that table requires exact inputs and a revised scope/cost audit:
head dimensions, attention patterns, activations, and public profiles differ
across the catalog, so they can reveal the model even if size groups merge.
Profiles must be included in the observation and forbidden to mix unless their
hiding gadgets are implemented. T9 removes expert replication of activations,
not the commitment to all expert weights; the rebuilt proxy includes expert
count in the weight term. The old E-independent proxy needs re-evaluation.

## Next work

CPU: native fixed-point rescale composition; shared-indicator model builder;
hidden-width RMSNorm constraints; efficient T9 prefix-read settlement and its
challenge-order audit; restore the original catalog inputs or use a fully
sourced profile-compatible catalog. GPU: execute the registered packet compilers
and real-weight pilot, then measure exact/envelope/one-draw sampled time, proof
size and peak memory. GPU work stays open.
