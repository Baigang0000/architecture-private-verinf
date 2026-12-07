# Prior-Aware Optimal Disguise Against a Real Model Catalog

> Historical working note. This file retains an earlier project snapshot,
> including its task lists and provisional claims. See the
> [current README](../README.md) for implemented scope and reproducible commands.

> Reproducibility update (2026-10-14): the original scratchpad and exact 13-model inputs were not found. The historical table below is **unreproduced**. A reconstructed solver now lives in `prototype/catalog_padding.py`, with checked-in pilot inputs and output. It includes the public-profile observation and all expert weights in the proxy. Standard Mixtral is top-2, outside the current T9 test scope; the older cost/profile assumptions need review. See [doc 07](07-cpu-integration-and-normalization.md).

Written 2026-08-22. Companion to construction.tex §2's prior-aware proposition.
Implements the Reed–Reiter constrained-padding objective
([arXiv:2108.01753](https://arxiv.org/abs/2108.01753)) transported to model
architectures. Original script: `catalog_padding.py` (missing session scratchpad). Its algorithm is now reconstructed in `prototype/catalog_padding.py`; the original inputs are not recovered.

## Problem

- Public catalog of models with prior π (popularity). **Popularity weights here
  are illustrative tiers, not measurements** — the method takes real ones when
  available.
- Deterministic one-draw padding: each model maps to one published architecture
  σ(M) that **dominates** it componentwise (one-sidedness = our support
  condition; per-object = our one-draw rule).
- Hard overhead cap: 𝖶(σ(M)) ≤ c·𝖶(M), with 𝖶 the witness polynomial
  `L(4d² + 3d·d^ff) + 2Vd`.
- Objective: minimize leaked bits I(model; σ) = H(σ) (deterministic scheme).

## Structure of the optimum

A deterministic scheme is a **partition** of the catalog; each group's decoy is
WLOG its componentwise maximum (𝖶 is monotone), and the cap **binds at the
group's smallest member**. So the problem is minimum-entropy feasible
partitioning — solved *exactly* by subset dynamic programming at family scale
(3ⁿ; n=13 here).

Two structural facts, both verified computationally:

1. **In one dimension, Reed–Reiter's nondecreasing structure holds exactly**:
   the optimal per-entity scheme uses contiguous groups of the sorted sizes
   (contiguous DP = exhaustive search at caps 1.25/1.5/2 on the residual-width
   marginal).
2. **Per-entity padding is not jointly optimal, even for product priors.**
   Counterexample: two entities each uniform on {1,2,4}, per-entity cap 2.
   Best per-entity: {1,2}{4} per coordinate → 2·0.918 = **1.84 bits**. Best
   joint: groups {(1,1),(1,2),(2,1),(2,2)} → decoy (2,2); {(2,4),(4,2),(4,4)}
   → decoy (4,4); singletons (1,4),(4,1) → **1.75 bits**. Diagonal groupings
   beat products. Hence the whole-architecture partition DP is the right
   solver, and the paper's proposition is scoped to the per-entity class.

## Catalog (13 public architectures; dims from public configs)

Llama-2 7B/13B/70B, Llama-3 8B/70B, Mistral-7B, Mixtral-8x7B, Qwen2 7B/72B,
Gemma-7B, Gemma-2-27B, Phi-3-mini, Yi-34B. Entities: (d, d^ff, n_q, L, V).
Popularity tiers: 3 for the most-deployed 7B/8B class, 2 mid, 1 large/niche.
Prior entropy H(π) = **3.61 bits** (log₂13 = 3.70).

## Results (bits leaked by the optimal scheme)

| cap c | bits leaked | groups | optimal grouping |
|---|---|---|---|
| 1.25× | 2.84 | 9 | 70B-class trio merges; {L3-8B, Mistral, Mixtral}; rest singletons |
| 1.5× | 2.33 | 7 | + {L2-7B, L3-8B, Mistral, Mixtral}; {Qwen2-7B, Gemma-7B} |
| 2× | 2.08 | 6 | {L2-7B, L2-13B}; 5-model 7B/8B cluster; 70B trio |
| 3× | 1.54 | 4 | six-model 7B-class cluster; {70B trio + Yi-34B}; {Gemma-7B, Phi-3}; Gemma-2-27B alone |
| 10× | 0.78 | 2 | small vs large |

## Reading

- **The optimal groups are the natural families.** Nobody chose "hide 7B models
  among 7B models" — entropy minimization under the cap derives it.
- **The cap binds at the smallest member**, so very small (Phi-3-mini) or
  unusually shaped (Gemma-2-27B: huge d^ff and V) models resist grouping and
  stay identifiable until large caps. This mirrors Reed–Reiter's per-object
  fairness discussion: protecting outliers is what overhead buys last.
- Compare the prior-free machinery: at cap ≈1.5× GEO(½) per entity gives
  adjacent-bucket advantage ½ with no use of the population; the prior-aware
  optimum spends the same overhead where the population actually is.

## Caveats

- Popularity weights are illustrative. The DP is exact for whatever prior is
  supplied.
- Deterministic schemes only; randomized per-object schemes can leak less
  mutual information at equal cap (open).
- 𝖶 is the weights-dominated witness polynomial; swapping in a fuller cost
  model changes feasibility, not the method.
- MoE (Mixtral) is costed as a single sorted pass (T9), i.e. E-independent.
