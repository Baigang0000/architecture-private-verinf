# Project review and next steps

> Historical working note. This file retains an earlier project snapshot,
> including its task lists and provisional claims. See the
> [current README](../README.md) for implemented scope and reproducible commands.

Reviewed and updated November 10, 2026. Main paper: `IACR_writeup/main.tex`.

The project has a substantial envelope construction, a working CPU argument,
native T1/T2 compiler parity, fused arithmetic proofs, and a useful negative
engineering result for scalar private execution. It does not yet have an
architecture-private full-model native proof or measured GPU overhead. Fused
padding remains the implementation baseline.

This review made language and correctness edits, then worked through the
theoretical gaps found during the review. It is a source-and-regression review,
not an independent cryptographic security audit.

## Submission and T9 follow-up

The subsequent proof-coverage pass brings the privacy experiment/hybrid,
exact geometric leakage, operation-preservation lemmas, and private-machine
transition/compiler proofs into the submission appendices. It explicitly
requires active-vocabulary membership, separates the native range/table
contracts from their preservation proofs, and limits the work lower bound
to explicit materialization of the fixed trace. The November 24 abstract
revision explains the problem and approach before the technical results.
The rebuilt main PDF is now 50 pages including all six appendices.

The submission entry point is `IACR_writeup/main.tex`, now with proof appendices;
`construction.tex` remains the expanded supporting manuscript. They overlap and
should not be concatenated. The [submission roadmap](../IACR_writeup/SUBMISSION_ROADMAP.md)
records which shared sources feed the submission and what remains to finish.

T9 now has a formal top-1 fixed-point relation and complete proof: routing
counts/no-wrap sortedness, one row permutation, one combined input/Hadamard
reader, all three fused products, activation and Hadamard interfaces, integer
lifting, conditional privacy, and a cost ledger including routing and weights.
The statement and detailed proof are shared by both manuscripts to avoid drift.
A new composed CPU reference passes nine methods, using an exact toy activation
graph and one-hot range membership; native registry integration remains open.

The submission also includes the local binding/composition and sampling-cost
proofs, formal compatibility-map and Bayes-risk definitions, and a section
roadmap. Illustrative examples are no longer an editing priority; mathematical
counterexamples supporting the claims remain.

## Theory detail and readability follow-up

The core local proofs now have enough detail for a technical reader to trace
their assumptions and conclusions: fused elimination, exact private reads,
the finite sampling frontier, directional garbling, compatible-shape privacy,
and increasing-cost optimality. The framework's full-model claims still rely
on the stated per-operation correctness, range, commitment, and ZK assumptions;
prototype tests are supporting evidence rather than proofs of that composition.

The readability pass adds:

- A shorter abstract and an introduction that explain the contributions without
  mixing in superseded estimates; the technical overview motivates each
  sampling objective before introducing its formulas.
- A reading guide and a table of contents to the full construction notes.
- Plain-language definitions of profile, envelope, slot, pin, and TV, including
  the distinction between TV and equal-prior classification success.
- A staged explanation and proof sketch for the padded matmul, plus an
  architecture-indistinguishability proof sketch.
- Definitions of the T9 block sums and weight projections before the theorem,
  subsequently replaced by the complete relation and composition proof.
- Separate explanations of the three sampling objectives. The submission
  follow-up removes the optional illustrative examples and prioritizes the
  formal definitions, proofs, and necessary counterexamples.
- Explicit decision-risk notation in the companion, so its universal-optimality
  claim cannot be mistaken for minimum architecture leakage.

The main paper presents the mechanism, meaning, and proof idea; the companion
contains the full equations, assumptions, and detailed accounting. Further
editing should preserve this division instead of moving every technical
qualification into the main narrative.

## Correctness issues repaired

| Issue | Evidence and correction |
|---|---|
| Adaptive private prefix reads in T9 | A read committed after its projection challenge can move within that projection's nullspace. `(7,11)` and `(9,10)` have the same `(1,2)` projection but different products with `(1,0)`. The previous projected read-LogUp description did not bind the full read. Replaced it with an exact switching-network construction, proved in [doc 12](12-exact-private-prefix-reads.tex). The existing one-hot implementation was already exact. |
| Incorrect WINDOW distribution near the cap | `dist_window` renormalized a shortened window. With cap 4, start 3, and W=4 it returned probabilities `(1/2,1/2)`, giving TV 1/2 against the cap instead of the promised 1/4. It now returns `(1/4,3/4)`, clipping overflow to the cap. Boundary regressions cover all starts, endpoints, and oversized windows. |
| Infinite-domain frontier in a finite-domain paper | The main theorem summed to infinity even at the cap, where overshoot must be zero. It now sums only through `B-i`, as the full construction already did. |
| Ratio privacy described too broadly | The bound is directional evidence toward larger sizes, not symmetric differential privacy. The garbling theorem minimizes decision risk; GEO is the most informative mechanism in that class, not the minimum-leakage mechanism. Endpoint and finite-WINDOW qualifications are explicit. |
| Unsupported constant-factor and performance claims | A cap-independent degree-p geometric moment needs `alpha*rho^p < 1`. Expected slots cannot directly establish equal savings in proof bytes, proving/verification time, or memory. Old 7B/70B performance multipliers were withdrawn pending exact accounting. |
| Lookup and RMSNorm summary omissions | Main now distinguishes the looked-up value from its masked output, allowing `f(k0) != 0`. Both active-width RMSNorm constants and positive width are stated. Shared indicators and profile relations are explicit. |
| Overbroad security and scope language | Removed “every family below 2^-40,” unqualified novelty claims, and “depth hiding is free.” Scoped the supported profile, top-1 routing, underlying ZK assumptions, cumulative persistent-column budget, and observable metadata. |
| Catalog entropy statement | Product priors imply an entropy sum only for coordinatewise release maps. Joint grouping can do better; the existing checked counterexample is now in the main paper. |

The T9 repair changes the cost claim materially. For one width-d prefix table,
the fixed network costs `O((T+E)(d+1) log^2(T+E))`, instead of the former proposed
linear read settlement. It needs no additional challenge round. The old roughly
15% overhead claim is withdrawn. The revised full-layer ledger charges the
remaining row projections, cubic tuple compression, multiset settlement, and
three Freivalds checks; exact reads add no separate statistical error. See the
explicit range and challenge assumptions in doc 12.

## Theory completed during this review

1. **Exact private reads.** Boolean switches permute whole source/query records.
   Each output query equals its predecessor in address and every payload
   coordinate. Following a chain reaches a source, proving the complete read.
   Padding duplicates a valid source, preventing dummy-address aliases. The
   proof also covers repeated boundaries and empty expert blocks.
2. **Executable composition.** [private_reads.py](../prototype/private_reads.py)
   compiles the relation into the existing linear/quadratic CPU representation.
   `sorted_experts.compile_instance(..., read_backend='network')` binds its table
   to the prefix recurrence and its positions to committed boundaries. Honest
   and false indexed products are checked through CPU Ligero. This is one
   indexed matmul. The submission follow-up adds the complete fixed-point
   layer with a toy activation graph; native registry/GPU integration remains open.
3. **Compiler-compatible sampling.** A fixed public map rounds raw samples to
   compatible dominating caps. Privacy follows by post-processing and a product
   coupling. MHA has an explicit closure `H'=max(H,ceil(D/d_h)), D'=d_h*H'`.
   Conditional multi-theorem ZK handles reuse of one sampled shape.
4. **Increasing-cost frontier.** The finite tail lower bound proves stochastic
   minimality, so the concave-profile mechanism minimizes every increasing
   one-dimensional cost. Independent coordinate mechanisms minimize any
   monotone witness cost after a monotone compatibility closure, within that
   independent-mechanism class.
5. **Exact cost accounting.** Derived finite moments, geometric-grid moment
   conditions, polynomial expectations including every expert's weights, and
   the need for joint accounting after compatibility closure creates correlation.
6. **Compatible catalog partitions.** A group's least decoy is the compatibility
   closure of its componentwise maximum. Feasibility must hold for every member;
   under a common multiplicative cap the minimum-cost member binds. The exact
   subset entropy recurrence remains valid with those conditions.

Complete statements and proofs for items 3–6 are in
[doc 13](13-compatible-sampling-and-cost.tex), included in `construction.tex`.
The main paper summarizes the new results; `theory.md` reflects their scope.

The network uses the classical bitonic topology from
[Batcher's original paper](https://www.cs.kent.edu/~batcher/sort.pdf).
The exact read constraints and their composition proof are the construction
developed here; they are not attributed to that sorting-network reference.

## What the main paper already had, and what was missing

| Existing project material | Main-paper disposition |
|---|---|
| Fused rescale, quotient/remainder lifting, exact slot elimination | Already included through `fused-rescale.tex`; retained. |
| Reusable certificates, private machine, native-weight bridge, amortization | Already included through `model-budget.tex`; added a contribution item so it is visible in the introduction. |
| November scalar-budget comparison and executable BLAKE3 gadget | Already included. Its sources still match all four hashes in the archived comparison. No new timing result is claimed. |
| Explicit 7B/13B pilot and upstream RMSNorm window audit | Already in the evaluation; retained without duplicating it. |
| Shared indicators, positive RMSNorm width, two hidden-width constants | Strengthened in the construction summary using the existing normalization/code review. |
| Joint-catalog counterexample | Added the existing feasible 1.753-bit partition versus the 1.837-bit coordinatewise result. |
| Private sampling randomness and linked dimension compatibility | Added, with new formal closure and cost results rather than only a deployment warning. |
| Actual VerInf citation and certified-output semantics | Replaced the placeholder with the author/title from the bundled paper and [public repository](https://github.com/JamesPetrie/VerInf). Clarified unexplained-information certification rather than exact floating-point reproduction. |
| Full three-family CPU timing table | Still in [doc 10](10-budget-vs-padding-engineering.md). Optional main-paper expansion; avoid mixing transparent-checker timings with ZK timings. |

## Prioritized remaining work

| Priority | Work | Concrete completion condition |
|---|---|---|
| 1 | Native fused matmul/rescale | Python/Rust differential parity, signed and boundary range cases, no-wrap conditions, and no independent consumer of the eliminated full product. |
| 2 | Shared-indicator model builder and hidden-width RMSNorm | One model-wide indicator per dimension; `d=H*d_h`, positive widths, compatible layer connections; native limb/carry constraints and negative tests. |
| 3 | Native T9 execution and cost recomputation | The complete composition is now proved and CPU-tested with a toy graph. Integrate native activation/range registries, select the reader by public shape, include all expert weights, and recompute slot/constraint totals. Top-2 needs a separate selected-trace and weighted-combination construction. |
| 4 | Close the remaining per-operation proof/implementation obligations | SiLU sign-at-zero, full identity-layer equivalence, hidden-vocabulary token-domain binding, surprisal/Exp/Log neutralization, and any union-table selector. A native full-model proof must enforce the same relations as the prose. |
| 5 | Produce a reproducible full cost and leakage ledger | Count each constraint family at actual caps; separate persistent and per-proof work; include exact sampled moments and compatibility; state target interactive soundness and root lifecycle. |
| 6 | Validate the real-weight pilot and run CUDA | Check checkpoint configs, execute the new native packet compilers, then compare exact/envelope/once-sampled proofs for bytes, time, and peak memory separately. |
| 7 | Explore a coarse private tensor kernel | Authenticate blocks while preserving matrix-level batching; bind roots and boundaries, and rescale only after complete reductions. Compare with fused padding before building a full private-machine backend. |

The scalar Merkle-RAM machine remains a correctness reference. Reusable model
certification is separable from that expensive execution representation.

Remaining research questions include correlated randomized shape mechanisms,
grid optimization against an explicit population, and a practical cheaper exact
read backend. These are not settled by the independent-coordinate frontier.
The original 13-model catalog inputs remain missing; use sourced inputs and
explicit public profiles before restoring any historical numbers.

## Validation and practical limitations

- Standard command: **31/31 original checks + 79 unittest methods passed**.
- With native bridge: **82 unittest methods + 12/12 compile-parity cases passed**.
- Existing Rust library test executable: **21/21 passed**. It was not rebuilt;
  no Rust source changed in this review.
- Initial review added 21 unittest methods: six sampling-boundary, six exact-reader, six
  sampling-accounting, and three indexed-matmul/network-composition checks.
- The submission follow-up adds nine composed-T9 methods; the complete native-enabled runner passes all 82 tests plus the original 31 checks and 12 parity cases.
- Re-ran the upstream pilot RMSNorm audit: its assertions pass; the weight proxy
  ratio remains **1.9316059757**. This is not a GPU measurement.
- All four recorded source SHA-256 hashes in the November comparison still
  match; old measurements were not overwritten with new timings.
- Rebuilt the main and companion construction PDFs, with no undefined references
  or overfull boxes. Visually inspected all main-paper pages and the revised
  T9/sampling pages. The submission now includes technical appendices, while the companion
  retains its reading guide and contents. The final working drafts are
  50 pages (submission, including appendices); the last separately built
  companion is 68 pages.
  Submission-length and anonymity packaging
  still need a venue-specific pass; the target venue was not specified here.
- The top-level folder is not a Git repository; `VerInf` is a nested checkout.
  Source snapshots and check/build logs are under `tmp/review-2026-11-10/`,
  `tmp/readability-2026-11-10/`, and `tmp/t9-submission-2026-11-10/`.
- The Windows `python` alias is unavailable in this shell. Validation used
  `C:/Users/baiga/AppData/Local/Python/pythoncore-3.14-64/python.exe`, with
  `.build-python` on `PYTHONPATH` for native BLAKE3. The README's generic command
  remains valid when a working Python executable is on PATH.

Historical `tech_review_summary.md`, `phase1_report.md`, and older dated notes
still contain superseded claims. They are archival material, not authoritative
current results. Use this review, the revised paper, and the updated theory
notes for current scope.
