# Optimal Size Hiding under Cost Constraints — a Survey

> Historical working note. This file retains an earlier project snapshot,
> including its task lists and provisional claims. See the
> [current README](../README.md) for implemented scope and reproducible commands.

Written 2026-08-22, to answer one question: **is the frontier theorem of
construction.tex §9 (optimal survival = complement of the leakage profile) "the"
optimal leakage–cost trade-off, or one corner of a larger design space?**

Answer: **one corner** — the *prior-free, worst-case-TV, cost-minimizing* corner.
The literature has solved several complementary corners, one of which (Reed–Reiter)
transports to our setting almost verbatim and is the natural next theorem.

---

## 0. The design space

Every result below is a point in a four-axis space:

| axis | options seen in the literature |
|---|---|
| **prior over secrets** | none (worst-case) · known distribution · adversarially chosen |
| **leakage measure** | pairwise TV / distinguishing advantage · Shannon mutual information I(S;Y) · min-entropy / Bayes vulnerability / min-capacity · metric-DP ε·d |
| **cost measure** | expected overshoot · hard per-object multiplicative cap (≤ c·size) · expected multiplicative overhead |
| **mechanism class** | one-sided (pad-only) · two-sided noise · deterministic bucketing · randomized |

Our Theorem (frontier): **no prior, pairwise-TV profile constraint, minimize
expected overshoot, one-sided mechanisms on a fixed grid.** Closed form for concave
profiles; unique optimum = translation-invariant with survival `(1−f(k))₊`.

---

## 1. Reed & Reiter, "Optimally Hiding Object Sizes with Constrained Padding" (IEEE CSF 2023)

[arXiv:2108.01753](https://arxiv.org/abs/2108.01753) ·
[author PDF](https://andrewreed.io/pubs/CSF2023_Reed_Reiter_Hiding_Object_Sizes.pdf) ·
[code](https://github.com/andrewreed/constrained-padding)

**Model** (verified from the paper, §I–III). Objects `s ∈ S` with **public request
distribution** (prior); `X = |obj_s|` true size, `Y = ⌈obj_s⌉` padded size.
Constraints: **(1) one-sided** — `P(⌈obj_s⌉ < |obj_s|) = 0`; **(2) hard per-object
multiplicative cap** — `P(⌈obj_s⌉ > c·|obj_s|) = 0`, `c ≥ 1` (they argue explicitly
against expectation-only caps, for per-client fairness). Objective: **minimize
mutual information I(S;Y)**, justified by Rioul's guessing-entropy bound
`G(S|Y) > 2^{H(S|Y)}/e + 1/2`.

**Results, per scenario:**
- **Per-object padding** (each object padded once, deterministically — the analogue
  of our *one-draw rule*): the privacy-optimal scheme is **nondecreasing**
  (`|obj_s| ≤ |obj_s'| ⟹ ⌈obj_s⌉ ≤ ⌈obj_s'⌉`), which yields an explicit
  **O(#S²) algorithm**. Here I(S;Y) = H(Y), so it is entropy minimization of the
  padded-size distribution.
- **Per-request padding** (fresh randomized pad each retrieval): the problem **is
  rate–distortion minimization** (Shannon), solved numerically by classic
  (Blahut–Arimoto-type) methods.
- **Distribution-unknown**: minimize **min-capacity** (= sup over priors of
  min-entropy leakage; equals g-leakage sup by Alvim et al.), with an **O(#S)**
  algorithm — their most scalable variant.

**Relation to us.** The closest work by far — same one-sidedness, same
"pad to hide which secret" semantics, and their per-object/per-request split is
exactly our one-draw/re-sample split. Differences: they fix **cost** (hard cap `c`)
and minimize **Bayesian leakage** under a **known prior**; we fix **worst-case
pairwise leakage** and minimize **expected cost**, no prior. Neither subsumes the
other. Two imports suggest themselves:

1. **Prior-aware shape sampling** (the natural next theorem): given a public prior
   over the model population (which construction.tex's own "grid design against
   real populations" caveat says is the binding practical question), minimize
   I(model; σ) subject to a per-entity overhead cap — their nondecreasing-optimal
   structure and O(n²) DP should transfer to the grid with entities in place of
   objects. Their distribution-free min-capacity variant is the right fallback when
   the population prior is contested.
2. **A caution mirrored**: their per-request scenario leaks *more over repeated
   observations of the same object* unless the analysis accounts for it — which is
   exactly what our min-attack lemma formalizes (min of T draws → 1−α^{kT}); our
   one-draw rule corresponds to their per-object scenario, and the correspondence
   is a good consistency check on both.

---

## 2. Nikitin, Barman, Lueks, Underwood, Hubaux, Ford — PURBs / **Padmé** (PoPETs 2019)

[paper](https://petsymposium.org/popets/2019/popets-2019-0056.pdf) ·
[arXiv:1806.03160](https://arxiv.org/abs/1806.03160)

Deterministic padding for encrypted blobs: **Padmé** pads to a log-scale grid
(floats with limited mantissa), guaranteeing leakage **O(log log M) bits** across
all sizes up to M, with overhead **≤ 12 % and decreasing** with size.

**Relation to us.** Padmé *is* our BUCKET mechanism on a geometric grid, analyzed
with an entropy yardstick instead of TV: it quantifies what deterministic rounding
alone buys. Directly supports two things in our §9: the choice of a
**multiplicative (geometric) grid** as the right scale, and the honest statement
that BUCKET leaks the bucket index — Padmé's O(log log M) bits is exactly
"the bucket index of a log-scale grid."

---

## 3. Köpf & Basin (CCS 2007); Köpf & Dürmuth (bucketing for timing)

[Köpf–Basin PDF](https://people.inf.ethz.ch/basin/pubs/ccs07.pdf) ·
[dblp](https://dblp.org/rec/conf/ccs/KopfB07.html)

Information-theoretic model of **adaptive** side-channel attacks; remaining
uncertainty as a function of the number of measurements; **bucketing** as the
countermeasure whose parameters (number/placement of buckets) are optimized —
Köpf–Dürmuth later minimize an MI bound for timing channels subject to a
performance penalty, with dynamic programming over bucket boundaries (Reed–Reiter
cite this as the closest predecessor).

**Relation to us.** Two things we do *not* do: (a) **optimize the grid itself**
(our 𝒢 is a fixed public parameter; Köpf-style DP over bucket boundaries against
a population prior is the principled way to choose it — currently only a prose
caveat in §9); (b) **adaptivity/repetition budgets** — their "uncertainty after n
measurements" viewpoint is the general form of our min-attack lemma.

---

## 4. The universal-optimality line (two-sided DP noise)

- **Ghosh, Roughgarden & Sundararajan** (STOC 2009):
  [ACM](https://dl.acm.org/doi/10.1145/1536414.1536464) — for counting queries,
  the **two-sided geometric mechanism** is *universally* optimal: simultaneously
  loss-minimizing for **every** prior and every (monotone) loss, under ε-DP. Proof
  goes through the LP polytope of DP mechanisms.
- **Brenner & Nissim** (STOC 2010): [arXiv:1008.0256](https://arxiv.org/pdf/1008.0256)
  — universal optimality essentially **only** exists for counting queries; beyond
  them, no universally optimal DP mechanisms.
- **Fernandes, McIver, Palamidessi, Ding** (JCS 2023):
  [journal](https://journals.sagepub.com/doi/abs/10.3233/JCS-230036) — universal
  optimality and robust utility bounds for **metric** differential privacy.

**Relation to us.** GEO's constant per-bucket likelihood ratio α is exactly
**metric DP at rate ln(1/α) per bucket, restricted to one-sided noise**. The open
conjecture in docs/04 §B — *one-sided* Ghosh–Roughgarden universal optimality for
truncated one-sided geometric — sits precisely here; Brenner–Nissim warns the
answer may be negative outside a narrow query class, and Fernandes et al. is the
modern toolset to attempt it with. If true, it would upgrade GEO from "optimal for
its own TV profile" (our R6-corollary) to "optimal for every prior and loss."

---

## 5. Geo-indistinguishability (Andrés, Bordenabe, Chatzikokolakis, Palamidessi — CCS 2013)

[semantic scholar](https://www.semanticscholar.org/paper/9d9f60fa27131de7d7cb227441a65fad2adc4795)

Metric-DP instance for locations: planar Laplace noise gives ε·d(x,x')
indistinguishability. The **shape** of the guarantee — indistinguishability
degrading with distance — is the same as our TV-profile view (f(k) growing in
bucket distance k); their mechanism is two-sided, ours cannot be (padding only).

---

## 6. Degabriele, "Hiding the Lengths of Encrypted Messages via Gaussian Padding" (CCS 2021)

[ACM](https://dl.acm.org/doi/10.1145/3460120.3484590) ·
[author PDF](https://degabriele.info/publications/lenhide.pdf)

Length-hiding AE with a **randomized padding distribution**; reduces LH security
to a purely information-theoretic property of the padding distribution and shows
**Gaussian-shaped padding beats uniform** at equal overhead in that metric.

**Relation to us.** Same question ("which padding *distribution* is best at a
given overhead?") in a different metric (distinguishing advantage of the AE game).
Notable disagreement-in-appearance with our R2 (uniform WINDOW is optimal for
local TV): the optimum **depends on the leakage measure** — a concrete
demonstration that our frontier theorem's answer is metric-relative, worth a
sentence in the paper's scope remark.

---

## 7. Provable traffic-analysis defenses: Tamaraw and the BuFLO line (CCS 2014)

[ACM](https://dl.acm.org/doi/10.1145/2660267.2660362)

Cai, Nithyanand, Wang, Johnson, Goldberg: **lower bounds on the bandwidth cost of
*any* website-fingerprinting defense at a given security level**, plus Tamaraw as
a near-frontier construction. Structurally the same shape as our R1/R5
converse-plus-achievability pairing, in a richer feature space (packet traces, not
one scalar size).

---

## 8. Volume leakage and frequency smoothing (adjacent, for completeness)

- **Kellaris, Kollios, Nissim, O'Neill** (CCS 2016): communication-**volume**
  leakage from range queries on outsourced stores enables reconstruction — the
  attack side of why sizes matter. (Reed–Reiter position themselves against this.)
- **Grubbs et al., "Pancake"** (USENIX Sec 2020): frequency smoothing for
  encrypted stores — hides *access frequencies* (our one-draw σ deliberately does
  not attempt this; the Û channel and proof *frequency* remain out of scope).

---

## 9. Size hiding inside cryptographic protocols (our genre)

- **Micali, Rabin & Kilian, "Zero-Knowledge Sets"** (FOCS 2003): commit to a set
  and prove (non-)membership **without revealing even the set's size** — the
  earliest "size-hiding inside a proof system" statement; mercurial commitments.
- **Ateniese, De Cristofaro, Tsudik** (PKC 2011): size-hiding private set
  intersection.
- **Lindell, Nissim & Orlandi** (ASIACRYPT 2013):
  [Springer](https://link.springer.com/chapter/10.1007/978-3-642-42045-0_22) —
  feasibility/infeasibility map for hiding **input sizes** in general 2PC (which
  size classes can be hidden, which cannot).

**Relation to us.** This is the lineage our envelope construction belongs to
(hide the *shape* of the witness/statement inside a ZK argument); none of these
works has a cost-leakage *trade-off* theory — they are feasibility results at the
"envelope endpoint" (hide fully, pay fully). Our §9 is, to our knowledge, the
first *graded* version for proof-system shape hiding; the trade-off machinery
above is what it should be measured against.

---

## 10. Comparison table

| work | prior | leakage measure | cost constraint | mechanism | result |
|---|---|---|---|---|---|
| **ours (§9 frontier thm)** | none | pairwise TV profile f(k) | minimize E[overshoot] | one-sided, grid | closed form (concave f); unique optimum |
| Reed–Reiter CSF'23 | known (also: adversarial) | I(S;Y); min-capacity | hard cap ≤ c·size | one-sided | O(n²) DP / rate–distortion / O(n) |
| Padmé PETS'19 | none | bits (entropy of bucket) | ≤ 12 % overhead | deterministic log-grid | O(log log M) leakage |
| Köpf–Basin/Dürmuth | known | MI bound (adaptive n) | performance penalty | deterministic buckets | DP over boundaries |
| GRS STOC'09 | **all** priors | expected loss under ε-DP | — | two-sided geometric | universal optimality |
| Geo-indist. CCS'13 | none | metric-DP ε·d | expected error | two-sided planar Laplace | mechanism + bounds |
| Degabriele CCS'21 | none | LH-AE advantage | expected overhead | one-sided Gaussian | Gaussian > uniform |
| Tamaraw CCS'14 | — | attack accuracy | bandwidth | trace shaping | lower bound + construction |
| MRK'03 / LNO'13 | — | full hiding | unbounded | crypto protocol | feasibility only |

## 11. What this changes in construction.tex, and what is open

1. **Scope the frontier theorem honestly** (done in the §9 rewrite): it is optimal
   *for worst-case TV profiles over one-sided grid mechanisms* — not for
   MI/Bayes-vulnerability objectives, not prior-aware, and the optimum is
   metric-relative (Degabriele's Gaussian-vs-uniform flip is the clean witness).
2. **Open (imported from RR'23, high value, likely tractable):** prior-aware shape
   sampling — minimize I(model; σ) over one-sided grid mechanisms under an
   overhead cap, given a population prior; per-object structure + nondecreasing
   optimality + O(n²) DP expected to transfer. Distribution-free fallback:
   min-capacity, O(n).
3. **Open (from Köpf-line):** optimize the grid 𝒢 itself against a population
   prior (DP over bucket boundaries) instead of taking it as given.
4. **Open (docs/04 §B, sharpened by GRS/Brenner–Nissim):** universal optimality of
   one-sided GEO — now with the caveat that Brenner–Nissim-style impossibility is
   a live outcome.

### Sources

- Reed & Reiter, CSF 2023 — [arXiv:2108.01753](https://arxiv.org/abs/2108.01753), [PDF](https://andrewreed.io/pubs/CSF2023_Reed_Reiter_Hiding_Object_Sizes.pdf), [NSF PAR](https://par.nsf.gov/biblio/10438806-optimally-hiding-object-sizes-constrained-padding)
- PURBs/Padmé — [PoPETs 2019](https://petsymposium.org/popets/2019/popets-2019-0056.pdf), [arXiv:1806.03160](https://arxiv.org/abs/1806.03160)
- Köpf & Basin, CCS 2007 — [PDF](https://people.inf.ethz.ch/basin/pubs/ccs07.pdf), [dblp](https://dblp.org/rec/conf/ccs/KopfB07.html)
- Ghosh, Roughgarden & Sundararajan, STOC 2009 — [ACM](https://dl.acm.org/doi/10.1145/1536414.1536464); Brenner & Nissim — [arXiv:1008.0256](https://arxiv.org/pdf/1008.0256); Fernandes, McIver, Palamidessi, Ding — [JCS 2023](https://journals.sagepub.com/doi/abs/10.3233/JCS-230036)
- Geo-indistinguishability, CCS 2013 — [Semantic Scholar](https://www.semanticscholar.org/paper/9d9f60fa27131de7d7cb227441a65fad2adc4795)
- Degabriele, CCS 2021 — [ACM](https://dl.acm.org/doi/10.1145/3460120.3484590), [PDF](https://degabriele.info/publications/lenhide.pdf)
- Cai, Nithyanand, Wang, Johnson, Goldberg (Tamaraw), CCS 2014 — [ACM](https://dl.acm.org/doi/10.1145/2660267.2660362)
- Micali, Rabin, Kilian ZK sets — via [eprint 2007/349](https://eprint.iacr.org/2007/349); Lindell, Nissim, Orlandi — [Springer](https://link.springer.com/chapter/10.1007/978-3-642-42045-0_22)
