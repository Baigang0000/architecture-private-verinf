# Making the Construction Deeper and Cheaper — Candidate Directions

> Historical working note. This file retains an earlier project snapshot,
> including its task lists and provisional claims. See the
> [current README](../README.md) for implemented scope and reproducible commands.

Written 2026-08-20, after the correctness pass on `construction.tex`. The premise:
the construction is *engineering*-clever (zero-pad everything, pin the true size with
an indicator) but most gadgets are one-liners — T1/T3/T4/T6/T7 are each a couple of
constraints and a two-line lemma. The mathematical weight sits almost entirely in the
sampling section. And the cost story has one dominating flaw:

> **Every per-entry term is paid at envelope size.** Hiding a 7B model in a 70B
> envelope costs 11.6x in committed weights. The gadgets are ~0.1%; the padding is
> everything.

That is not incidental — §D below argues it is *forced* by the model of computation
this construction works in. So the directions split into three groups: close what is
already open (§A), deepen the privacy theory (§B), and change the cost model (§C–§E).

---

## A. Close the open LP — it has a closed form (verified; ADOPTED 2026-08-20 into construction.tex as Theorem R5 / Corollary R6)

`construction.tex` §"The Rate Region" ends by calling the cost-constrained optimal
mechanism "a finite linear program ... a closed-form characterization is open."
It is not open. The LP solves in closed form, and the solution *unifies WINDOW and
GEO as two points of one family*.

**Setup.** Let $f(k)$ be a target TV profile: require
$\mathrm{TV}(D_m, D_{m'}) \le f(k)$ whenever $|i(m)-i(m')| = k$. Let
$S(k) := \Pr[\sigma \ge g_{i(m)+k} \mid m]$ be the survival function.

**Theorem (conjectured, numerically verified).** For any non-decreasing **concave**
$f$ with $f(0)=0$, the minimum expected overshoot subject to the profile $f$ is

$$\mathbb{E}[\mathrm{overshoot}] \;=\; \sum_{k\ge1}\max\bigl(0,\,1-f(k)\bigr),$$

attained *exactly* by the translation-invariant mechanism with survival
$S(k) = \max(0, 1-f(k))$. Concavity of $f$ is precisely the feasibility condition.

**Proof sketch.**
- *Converse (one step, not chaining).* Apply the TV constraint to the event
  $\{\sigma \ge g_{i+k}\}$: $S_i(i+k) \ge S_{i+k}(i+k) - f(k) = 1-f(k)$, since the
  support condition forces $S_{i+k}(i+k)=1$. Expected overshoot is the sum of the
  survival function, giving the bound. **Note this strictly improves Theorem R1**,
  which chains $k$ adjacent constraints to get $1-k\varepsilon$; the direct profile
  bound gives $1-f(k)$, which for GEO ($f = 1-\alpha^k$) is $\alpha^k \gg 1-k\varepsilon$.
- *Achievability.* Take the shifted mechanism with that survival. For one-sided
  shifted distributions with **non-increasing pmf**, $\mathrm{TV}(D_i,D_{i+k})=1-S(k)$
  exactly. Non-increasing pmf $\iff$ $f$ concave. Then TV $= f(k)$, meeting the
  constraint with equality at every distance.

**Both existing mechanisms are instances**, which is the satisfying part:

| mechanism | profile $f(k)$ | survival $1-f(k)$ | cost $\sum\max(0,1-f)$ |
|---|---|---|---|
| WINDOW($W$) | $\min(k/W,1)$ (linear) | $(W-k)/W$ | $(W-1)/2$ |
| GEO($\alpha$) | $1-\alpha^k$ (saturating) | $\alpha^k$ | $\alpha/(1-\alpha)$ |

Verified numerically (`scratchpad/lp_closed_form.py`): both hit `max(TV-f)=0` and
cost `=` the converse bound exactly, for every parameter tried; a **convex** profile
$f=(k/W)^2$ violates its own TV constraint by $0.48$ at that survival, confirming
concavity is exactly the boundary.

**What this buys the paper.** Theorems R1/R2/R3 become corollaries of one theorem, and
the frontier is fully characterized rather than sampled at three points. It also
*explains* R3's "neither dominates": both mechanisms are **on** the frontier, at
different profiles. R2's "GEO pays twice" survives intact — it compares at equal
*adjacent* leakage, i.e. it holds a single scalar fixed rather than the profile.
(I re-checked R2: ratio is exactly 2.000 at $\alpha \in \{0.5, 0.75, 0.9\}$.)

**Effort:** one subsection. **Risk:** low — the converse is three lines, achievability
is the pmf-monotonicity computation. Worth doing regardless of everything below.

---

## B. Reframe leakage as one-sided local DP (the theory upgrade) — RESOLVED POSITIVELY 2026-08-22 (universal-optimality theorem in construction.tex §2: telescoping garbling; every prior, every loss)

The sampling section currently measures leakage in total variation. TV is the right
*operational* quantity for one observation, but it composes terribly: six entities at
$\alpha=0.9$ give $1-0.9^6 \approx 47\%$, which reads as "no privacy" even though each
coordinate is well protected.

**The reframing.** What you have built is a **local differential privacy mechanism on a
totally ordered domain with a one-sided (round-up-only) support constraint**. The
likelihood ratio on the common support is exactly $\alpha^k$ — your own text already
observes this ("a pure multiplicative-privacy statement, $\epsilon = k\ln\frac1\alpha$").
Commit to that as the primary metric:

- **Composition becomes additive**: $\epsilon_{\text{total}} = K \ln(1/\alpha)$ across
  entities, instead of TV's $1-\alpha^K$ saturating at 1. Same guarantee, far better
  multi-entity statement, and it is the standard currency reviewers know.
- **The one-sidedness is the novel part.** Standard DP on the integers has the
  two-sided geometric mechanism, universally optimal by Ghosh–Roughgarden. Here the
  mechanism may only move *up* (you can pad but never truncate), and the boundary mass
  $1-\alpha^k$ is irreducible. That asymmetry is a genuinely different problem, and the
  literature does not cover it.

**The theorem to chase.** A **one-sided analogue of Ghosh–Roughgarden universal
optimality**: is there a single mechanism simultaneously optimal for *every* monotone
cost function and *every* prior, among one-sided $\epsilon$-DP shape mechanisms? GR's
technique is to show every other mechanism is a post-processing of the canonical one.
The one-sided constraint makes the post-processing channel triangular, which is
plausibly *easier* than GR, not harder. If it works you get:

> *Theorem.* The truncated one-sided geometric mechanism GEO($e^{-\epsilon}$) is
> universally optimal: for every prior and every monotone cost, no one-sided
> $\epsilon$-DP mechanism does better.

That would be the strongest single result in the paper, and it retroactively justifies
GEO as *the* mechanism rather than one of four. §A's theorem is the TV-metric analogue
and would sit next to it.

**Also worth stating: the Bayesian/anonymity-set semantics.** Your caveat about real
model populations ("dimensions are heavily standardized") deserves to be a proposition,
not a bullet. Fix a public prior $\pi$ over a model population; the verifier's posterior
after seeing $\sigma$ is computable in closed form for GEO, and the right privacy
statement is *posterior anonymity-set size* — which is what a practitioner actually
wants and which the abstract $\varepsilon_{\mathcal{G}}$ does not deliver.

**Effort:** medium. **Risk:** the universal-optimality theorem might fail; the additive
composition and the Bayesian proposition are safe regardless.

---

## C. Beat the envelope on cost: sparse commitments + tensor challenges

This is the big structural idea. Present cost is $O(D_{\max}^2)$ per weight matrix.
It can be $O(d^2)$ — the *true* size — with the envelope surviving only as a bound on a
declared budget.

**The observation.** In double-Freivalds, the left projection is
$u_t = \sum_i \lambda_i \bar A[i,t]$. Choose $\lambda$ **tensor-structured**:
$\lambda_i = \prod_b \lambda_b^{(i_b)}$ over the bits of $i$, with
$\lambda_b^{(1)}=r_b,\ \lambda_b^{(0)}=1-r_b$ — the multilinear Lagrange basis. Then

$$u_t \;=\; \tilde A(r_1,\dots,r_\mu,\ t),$$

a partial evaluation of the **multilinear extension** of $\bar A$. Soundness cost is
nil: Schwartz–Zippel gives $\mu/q$ instead of $1/q$, still $\approx 2^{-58}$ at
Goldilocks.

**Why this changes everything.** $\bar A$ is $99\%$ zeros — it is a *sparse* multilinear
polynomial with $\mathrm{nnz} = d^2$ nonzeros inside a $D_{\max}^2$ domain. Sparse
polynomial commitment schemes (Spartan's SPARK compiler, Lasso's sparsity machinery)
commit and prove evaluations in $O(\mathrm{nnz})$, **not** $O(\text{domain})$. So:

| | current | with sparse PCS + tensor challenges |
|---|---|---|
| prover work per weight matrix | $O(D_{\max}^2)$ | $O(d^2)$ |
| statement | envelope-shaped | envelope-shaped (the point $r$ has $\log D_{\max}$ coords) |
| what leaks | nothing | the **nnz budget** |

The dimension is hidden in the *sparsity pattern* of a polynomial over an
envelope-sized domain. The statement never shrinks; only the work does.

**And it generalizes the sampling section in the right direction.** What leaks is now
one scalar — the declared nonzero budget $\hat N$ — instead of a per-entity shape
vector. That is *strictly better hiding at equal cost*: the anonymity set becomes
$\{\text{all models with } \mathrm{nnz} \le \hat N\}$, which mixes across shapes
(a wide-shallow model and a narrow-deep model with the same parameter count become
indistinguishable) rather than being a product of per-entity intervals. Every
mechanism/TV/optimality result in §A–§B transfers verbatim with "bucket of $m_e$"
replaced by "bucket of $\hat N$" — one entity instead of six, so the composition
penalty $K=\sum_e k_e$ collapses to a single $k$.

**Honest caveat.** This is not a patch to VerInf; it replaces Ligero-over-rows with a
sparsity-exploiting PCS. Ligero's row encoding is precisely what makes zero-padding
*free to commit but expensive to process*. Frame it as a v2 architecture, and keep the
padded construction as the v1 that works inside VerInf today.

---

## D. The lower bound that justifies the whole design — ADOPTED 2026-08-22 (envelope-floor proposition, construction.tex §8)

The paper would be much stronger with an impossibility result explaining *why* padding
is forced, because it converts the construction from "a reasonable approach" into "the
only approach, plus the one escape hatch."

**Theorem to prove (informal).** In any argument system where the verifier compiles the
constraint system from the public statement alone, and the statement is a function of
the envelope only, the constraint system's size is at least
$\max_{\mathcal{M} \in \text{anonymity set}} |\mathcal{M}|$. Hence prover work is
$\Omega(\text{envelope})$, and Proposition P1 is the degenerate case.

The proof should be easy: two models in the anonymity set induce the same statement,
hence the same compiled system, hence the system must be satisfiable by (and large
enough to carry) the larger one.

**Corollary (the escape hatch).** To beat the bound, the *constraint system itself*
must depend on the witness — i.e. the wiring must be committed rather than compiled.
Which is exactly what T8 already does for one edge, and what §C and §E do wholesale.

This gives the paper a real spine: **forced lower bound → padding construction (v1) →
committed-topology construction (v2) that provably escapes it.** Right now T8 reads as
an afterthought; under this framing it is the seed of the main theorem.

---

## E. Hide the topology natively: committed wiring predicates in GKR

The logical endpoint of §D's corollary, and the most elegant version of the whole idea.

In GKR/sumcheck-based proving, the circuit's topology enters the verifier's work *only*
through the wiring predicates $\widetilde{\mathrm{add}}_i(g,x,y)$ and
$\widetilde{\mathrm{mult}}_i(g,x,y)$, evaluated at random points. For standard circuits
these are public and cheap. **Make them committed instead**, with an evaluation proof:

- **Soundness** is preserved — the predicate is fixed by its commitment before the
  challenges are drawn, which is the same ordering argument the whole paper already runs.
- **Zero knowledge** now covers the *topology*, not just the values.
- **Cost** is the predicate's *support size* — the number of wires — which for a small
  model inside a large envelope is small. A sparse predicate is a sparse polynomial, so
  §C's machinery applies directly.

Under this framing, T1/T3/T4/T6/T7 mostly *disappear*: there is no envelope axis to
bias, mux, or pad, because there is no fixed public axis at all. Depth hiding (T7),
wiring hiding (T8), and dimension hiding (T1/T2) all become the single statement *"the
committed wiring predicate has support $\le \hat N$."* That is one theorem replacing
eight gadgets — the definition of "more mathematically non-trivial."

**Effort:** this is a different paper, or a major second half. **Risk:** high, and it
moves off VerInf's actual proof system. But it is the version with a real theorem in it.

---

## F. Concrete efficiency wins that do not need a new proof system

Independent of §C–§E; these apply to the construction as written.

### F1. MoE without the $E_{\max}$ multiplier (biggest practical win) — ADOPTED 2026-08-22 as gadget T9 (sorted-expert execution; ~1.15x overhead, E-independent)

**Current:** hiding dense-vs-MoE costs $5$–$10\times$ (`construction.tex` §Cost) because
every token is run through all $E_{\max}$ experts so the claim list is expert-oblivious.

**The fix:** top-1 routing means each token uses **exactly one** expert, so the true FLOP
count is $T \times (\text{one expert})$ — *independent of $E$*. Recover that:

1. Commit a permutation sorting tokens by assigned expert (standard permutation /
   LogUp argument, $O(T\log T)$).
2. In sorted order the applied weight matrix is **constant on each contiguous block**,
   so bind "this block uses expert $e$'s weights" once per block, not per token — via
   offline memory checking or a running-sum argument.
3. Pad to $E_{\max}$ blocks, some **empty**. An empty block costs $O(1)$.

**Result:** $E_{\max}$ moves from a *multiplier* on $T \cdot d \cdot d^{\mathrm{ff}}$ to an
*additive* $O(E_{\max})$ term. The $5$–$10\times$ for dense-vs-MoE hiding drops to
$\approx 1\times$. This is the single largest cost item in the paper and the fix is
well-trodden machinery (permutation arguments), so the risk is mostly engineering.

Worth stating as a lemma: *the expert-count envelope is free up to $O(E_{\max})$
additive, given a sorted-block routing argument.* One subtlety to resolve: block
*lengths* (how many tokens each expert got) must themselves be hidden or sampled —
they are a new leak channel this trade introduces, and §A/§B's mechanisms apply to it.

### F2. Batch every T2 check into one — ADOPTED 2026-08-22 (Lemma in T2; ledger term 3/q)

There are $2$ masked-projection checks per committed matrix and $O(10^4)$ claims. Fold
them all with one extra challenge vector: pin $\sum_c r_c\,\theta_c^\top Z_c \varphi_c = 0$.
Soundness is essentially unchanged (a nonzero $Z_c$ survives its own projection with
probability $\le 2/q$, plus $1/q$ for the outer fold). Shrinks the round-2 block and
collapses the ledger's T2 sum to a single term. Cheap to do.

### F3. Basis blinding — hides strictly more than shape

Freivalds is basis-independent: for any invertible $S \in GL_K$, committing
$\tilde A = AS$ and $\tilde B = S^{-1}B$ leaves $\tilde A\tilde B = AB$ and passes every
check unchanged. With $S$ secret and random, the committed matrices are *individually
uniform-ish*, so this hides weight structure (sparsity patterns, block structure,
low-rank factors, quantization artifacts) that zero-padding leaves visible to anyone
who ever opens the commitment. Cost: one $K\times K$ multiply per matrix, offline, once
— the weights are persistent.

It also reframes T1 attractively: under a hidden basis, "inner dimension $k$" is no
longer a prefix length but the **rank** of the committed product, which is
basis-independent and a more natural invariant. Whether rank can be pinned cheaply is
the open question — but "hidden dimension = committed rank" is a much better piece of
mathematics than "hidden dimension = length of a step vector." (Fixed-point/rescale
interaction needs care: $S$ must preserve the magnitude discipline, e.g. signed
permutation-and-scaling matrices rather than arbitrary $GL_K$ — still enough to kill
pattern leakage.)

### F4. Check whether T2 is load-bearing for *soundness* or only for *shape-honesty*

A clarity item with possible cost savings. The toy's Attack 2 shows Freivalds accepting
a smuggled inner dimension — but the prover did commit matrices satisfying
$\bar C = \bar A \bar B$ at envelope shape, which *is* a true matmul. The attack only
bites because $\gamma^{(k)}$ feeds T6 constants elsewhere. So the honest statement may be:

> T2 does not protect the matmul; it binds the declared shape to the shape actually
> used, and matters exactly where an indicator enters the computation (T3/T4/T6, and
> the reported bound's semantics).

If that is right, T2 is needed only on matrices whose indicators feed a T3/T4/T6 site —
possibly far fewer than "every committed matrix" — cutting the $O(M+K+N)$ term and
shortening the ledger. (The prototype's N3 check confirms the masks are load-bearing;
what it does not settle is *for which statement*.) Worth pinning down precisely — it is
the kind of question a reviewer will ask.

---

## Suggested ordering

| # | direction | math depth | cost win | risk | effort |
|---|---|---|---|---|---|
| A | close the LP | medium | — | low | 1 subsection |
| F1 | MoE sorted-block routing | medium | **$5$–$10\times \to \approx 1\times$** | low–med | 1 section |
| F2 | batch T2 | low | constants | low | 1 paragraph |
| B | one-sided local DP + universal optimality | **high** | — | medium | 1 section |
| D | the $\Omega(\text{envelope})$ lower bound | medium | — | low | 1 section |
| C | sparse PCS + tensor challenges | high | **$D_{\max}^2 \to d^2$** | high | new proof system |
| E | committed wiring predicates | **highest** | subsumes all | high | different paper |
| F3 | basis blinding | medium | — | low | 1 subsection |
| F4 | is T2 load-bearing? | low | maybe large | low | analysis |

**If picking three:** A (free — it closes your own stated open problem), F1 (largest
real cost win, low risk), and B (the theorem that would make the privacy section
publishable on its own). D is a cheap add that makes C and E feel inevitable rather
than speculative.
