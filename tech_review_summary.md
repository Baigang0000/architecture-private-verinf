# Architecture Hiding in VerInf: Technical Summary

> Historical working note. This file retains an earlier project snapshot,
> including its task lists and provisional claims. See the
> [current README](README.md) for implemented scope and reproducible commands.

> Implementation update (2026-10-14): see [doc 07](docs/07-cpu-integration-and-normalization.md) for checked-in native T1/T2 integration, CPU T9 tests and local normalization review. The 13-model catalog figures below are archived/unreproduced; original inputs are missing. Total MoE cost includes all expert weights, and the tested T9 scope is top-1. GPU timings remain open. The remainder is the September 30 technical snapshot.

2026-09-30

Every model is proved at one public shape, an envelope of size caps, and its true sizes are committed as witness. The public claim list then no longer depends on the architecture. Full hiding costs about 2–3× the native proof by the cost model; a sampled-shape mode cuts this for a bounded, quantified leak.

## Problem and goal

VerInf's Ligero argument hides weights, activations and tokens. The verifier, however, compiles its constraints from a public claim list that states every operation at its exact shape. A claim such as matmul(m = S, k = 4096, n = 11008) identifies the model family.

The goal is architecture indistinguishability: for any two models consistent with the public statement, the verifier's views are computationally indistinguishable, up to the declared public outputs. Architecture means the sizes (widths, depth, heads, experts, vocabulary), the layer types and the wiring. The verifier is honest but curious; soundness holds against a malicious prover.

## Core construction

The statement is compiled from an envelope of caps alone, so every model that fits produces the same claim list. The head dimension $d_h$ and the context length $S$ stay public.

$$
\mathcal{E} = (L_{\max}, D_{\max}, D^{\mathrm{ff}}_{\max}, H_{\max}, d_h, E_{\max}, V_{\max};\ \mathsf{profile}),
\qquad
\mathcal{C}_{\mathsf{env}} = \mathsf{compile}(\mathcal{E}, S)
$$

**Hidden sizes.** Each hidden size $d \le D_{\max}$ is a step vector $\gamma$ committed in round 1. Booleanity and monotonicity force the form $1\cdots1\,0\cdots0$, and $d$ is defined as its sum, not declared.

$$
\gamma_i^{2} = \gamma_i, \qquad \gamma_{i+1}\,(1-\gamma_i) = 0, \qquad d := \sum_{i=1}^{D_{\max}} \gamma_i
$$

**Matmul.** For hidden sizes $(m, k, n) \le (M, K, N)$, the matrices are zero-padded to cap shape, which preserves the product relation. After the round-1 roots are fixed, the verifier's seed gives the challenges $\lambda, \rho, \theta, \varphi$. One Freivalds projection checks the product with $3K$ extra slots.

$$
\begin{gathered}
C = AB \iff \bar C = \bar A \bar B \\
y = \bar B\rho, \qquad u = \lambda^{\top}\bar A, \qquad p = u \circ y \\
\sum_{t=1}^{K} p_t = \lambda^{\top} \bar C \rho
\end{gathered}
$$

**Padding must be bound to the indicators.** Freivalds alone accepts an inner-dimension smuggling attack. A prover claiming inner size $k$ puts nonzero entries in column $k+1$ of the padded $A$ and row $k+1$ of the padded $B$, then adjusts $C$. The padded product is correct, but the model is larger than its indicators claim.

Four masked projections, on the rows and columns of the padded $A$ and $B$, close this at $O(M + K + N)$ cost instead of $O(MK + KN)$. For the rows of $A$:

$$
\operatorname{diag}(\mathbf{1}-\gamma^{(m)})\,\bar A = 0
\quad\text{is checked by}\quad
v = \bar A\varphi, \;\; w = (\mathbf{1}-\gamma^{(m)}) \circ v, \;\; \theta^{\top} w = 0
$$

**Soundness (Theorem M1).** If the committed witness violates the padded relation, the verifier accepts with probability at most the bound below. It is a union over one product check and four padding checks, each passing a nonzero matrix with probability at most $\delta$.

$$
5\delta + \epsilon_{\mathsf{Lig}}, \qquad \delta = \frac{2}{q} - \frac{1}{q^{2}}
$$

## Other operations

Each operation is classified by whether zero padding commutes with it. Nine gadgets cover all cases without changing the four-round protocol.

| Case | Operations | Treatment |
| --- | --- | --- |
| Padding-invariant | add, linear combination, matmul core, RoPE rotation, rescale | none |
| Junk neutralized downstream | softmax rows, SiLU at 0 | audit the multiply-by-zero that consumes it |
| Junk would corrupt an argmax | MoE routing, surprisal | bias padded lanes out: $r' = r - B(1-\gamma)$, with $B$ above the score range |
| Junk would leave a table's domain | lookup keys | mux to a valid point: $\mathrm{key}' = \mathrm{key}\cdot\gamma$, $\mathrm{value}' = \mathrm{value}\cdot\gamma$ |
| Constant depends on a hidden size | RMSNorm's $d\,\Delta^{4}$ | define it from the indicator: $c = a\sum_i\gamma_i + b$, one linear constraint |
| Function table differs | RoPE angle schedule (optional) | hidden selector $s$ into a public union table, fold $s + \beta j + \beta^{2} f_s(j)$ |
| Claim types differ | dense versus MoE | one skeleton; dense is MoE with one active expert |
| Depth differs | unused layers | zero weights give an exact identity layer, so depth hiding is free |
| Wiring differs | block topology, skips | committed one-hot selector over a public candidate set, bound by a per-row projection (error $1/q$ per row) |

**MoE at one-expert cost.** Committing every token's output under every expert costs a factor $E_{\max}$. Instead the prover commits one feed-forward trace over the $T$ tokens in expert-sorted order. A permutation argument binds the sorted arrays to the originals, and a prefix-sum Freivalds identity binds each block to its expert's weights with a single pin.

The sort is essential. Every folded object must be fixed in round 1, because binding a round-2 gather under fold challenges the prover already knows is forgeable.

$$
\Pr[\text{accept a wrong output}] \le \frac{9T + 2E_{\max} + 13}{q},
\qquad
\text{overhead} = T\,(3d + d^{\mathrm{ff}}) + O\bigl(E_{\max}(d + d^{\mathrm{ff}})\bigr) \text{ slots}
$$

That overhead is about 15% of one dense trace, independent of $E_{\max}$.

## Guarantees and cost

**Protocol.** Every new value is either a round-1 model choice (indicators, selectors, sorted arrays) or a round-2 challenge-dependent auxiliary. The four rounds and the challenge schedule are unchanged, and there is no second proof system.

**Soundness.** The global error adds explicit terms to the upstream argument error. The third term is all padding checks batched into one pin, and $M_{\mathcal{T}}$ is the number of queries to table $\mathcal{T}$.

$$
\begin{aligned}
\epsilon \;\le\;& \epsilon_{\mathsf{arg}}
+ \sum_{\text{matmuls}} \delta
+ \Bigl(\tfrac{3}{q} - \tfrac{1}{q^{2}}\Bigr)
+ \sum_{\text{row pins}} \tfrac{1}{q} \\
&+ \sum_{\text{tables } \mathcal{T}} \tfrac{M_{\mathcal{T}} + |\mathcal{T}| + 1}{q}
+ \sum_{\text{union tables}} \tfrac{2|\mathcal{T}|}{q}
+ \sum_{\text{MoE layers}} \tfrac{9T + 2E_{\max} + 13}{q}
\end{aligned}
$$

Over the Goldilocks field ($q \approx 2^{64}$) the new terms are small at the worked shapes: row pins below $2^{-40}$ in total, sorted experts below $2^{-42}$ over 40 layers, batched padding below $2^{-62}$. The upstream range-table terms remain the largest.

**Zero knowledge (Theorem Z).** For any two models fitting the same envelope at the same context length, the verifier's views are computationally indistinguishable, up to what the public outputs reveal. The statement, constraint system, witness layout and proof format are identical for both models, and everything model-specific is committed witness, so the upstream Ligero simulator applies. Two implementation conditions: padded lanes are computed exactly like active ones, and the persistent weight block spends its audited-column budget as upstream.

**Widths.** Every carry and window condition is re-audited at the caps. The binding one is the RMSNorm slack window, which gives $D_{\max} \le 63{,}487$; current families use at most 16,384.

**Cost.** For Llama-2-7B under caps about 25% above its sizes (vocabulary 4×): weights ≈ 2.2×, per-token linear term ≈ 2×, attention ≈ 1.6×, so roughly 2–3× the native proof. With the sorted-expert gadget, also hiding dense-versus-MoE keeps the feed-forward term at ≈ 1.15×. These are estimates from the per-claim footprints.

**Floor.** Call an argument statement-compiled if its constraint system and witness layout depend on the public statement $x$ alone, and trace-committing if the witness holds the execution trace. For the anonymity set $A(x)$ of models that produce $x$:

$$
\#\mathrm{slots}(x) \;\ge\; \max_{\mathcal{M} \in A(x)} \mathrm{trace}(\mathcal{M})
$$

Privacy is the size of the anonymity set and cost is its maximum. Inside this class the only lever is which anonymity set to buy.

## Shape sampling

The envelope charges every model for the cap; sampling publishes a smaller shape instead. Each hidden size $m$ is rounded to a public grid $g_0 < \cdots < g_B$ with ratio at most $1 + \varepsilon$, and its bucket is $i = \min\{\, j : g_j \ge m \,\}$. A mechanism gives each size a distribution on grid points at or above it, since padding can only round up.

The prover draws $\sigma$ once per model, publishes it, and compiles every proof at shape $\sigma$. Soundness is unaffected because $\sigma$ is public.

| Mechanism | Published bucket | TV between true buckets $k$ apart | Expected overshoot, in buckets |
| --- | --- | --- | --- |
| BUCKET | $i$, the smallest that fits | 1 | 0 |
| BUCKET on a grid $W$ times coarser | next coarse boundary | 0 inside a coarse step, 1 across a boundary | $(W-1)/2$, averaged over positions |
| WINDOW($W$) | $i + J$, $J$ uniform on $0 \ldots W-1$ | $\min(k/W, 1)$ | $(W-1)/2$ |
| GEO($\alpha$) | $i + G$, $\Pr[G = k] = (1-\alpha)\alpha^{k}$ | $1 - \alpha^{k}$ | $\alpha/(1-\alpha)$ |
| UNI | uniform on $i \ldots B$ | $k/(B-i+1)$ | $(B-i)/2$ |
| Envelope | $B$, the cap | 0 | $B - i$ |

All randomized rows are truncated at the cap $B$, which only lowers both TV and overshoot.

**One draw.** Re-sampling is fatal. Under GEO, after $n$ independent draws the advantage at distance $k$ is at least $1 - \alpha^{kn}$, because the minimum of the draws converges to the true bucket. So $\sigma$ is drawn once at onboarding and stored with the weight commitment.

**Composition and zero knowledge.** The entities (width, feed-forward width, heads, experts, vocabulary, depth) are sampled independently. Under GEO the joint TV is at most $1 - \alpha^{K}$, with $K$ the total bucket distance, by a maximal coupling. Conditioned on $\sigma$, Theorem Z applies at shape $\sigma$, so any distinguisher's advantage is at most $1 - \alpha^{K}$ plus a negligible term.

**Zero leakage forces the cap.** If the distribution of $\sigma$ is the same for every true size, the mechanism must always publish $g_B$, because the largest size can publish nothing else.

## Why randomize

Publishing the smallest size that fits is BUCKET. It is a deterministic function of the true size, so the verifier learns the true size up to grid rounding. Under any deterministic rule each pair of sizes is told apart with probability 0 or 1, so the only deterministic rule that never separates neighbours with certainty is the envelope.

A coarser fixed grid does not repair this; compare rows 2 and 3 of the mechanism table. WINDOW($W$) is exactly rounding up on a grid $W$ times coarser whose alignment is secret, because the offset to the next coarse boundary is uniform on $0 \ldots W-1$. For sizes spread evenly over the grid it costs the same on average, but every adjacent pair is separated with advantage $1/W$, instead of 0 or 1 at a public boundary.

For a known catalog of models, deterministic padding is a sound design, and the next section gives its optimum. Randomizing still leaks less there: with sizes 1, 2, 3 equally likely and padding up to 2×, the best deterministic rule leaks 0.918 bits of mutual information and a randomized one 0.78 bits at the same average size.

## Optimal trade-offs

The leakage–cost trade-off is settled in three regimes.

**Worst-case TV (frontier theorem).** Let $f$ be non-decreasing with $f(0) = 0$ and $f(k) \to 1$. Any mechanism with $\mathrm{TV}(D_i, D_{i+k}) \le f(k)$ pays at least the sum below, and for concave $f$ the mechanism with $\Pr[G \ge k] = 1 - f(k)$ attains it.

$$
\mathbb{E}[\text{overshoot} \mid i] \;\ge\; \sum_{k \ge 1} \bigl(1 - f(k)\bigr)
$$

The converse is one line: a model $k$ buckets higher must publish at least $g_{i+k}$, so the lower model must too with probability at least $1 - f(k)$; sum the tails. WINDOW is the linear profile and GEO the exponential one, each optimal for its own profile. At equal adjacent leakage $1/W$, GEO costs about twice WINDOW but leaks less at every distance $k \ge 2$.

**Likelihood-ratio privacy (universal optimality).** Call a one-sided mechanism $\{M_i\}$ ratio-bounded if $M_i(y) \ge \alpha\,M_{i+1}(y)$ for all $i < B$ and all $y$. Every such mechanism is a post-processing of GEO($\alpha$) through the kernel below. The kernel is nonnegative exactly by the class constraint, and the reconstruction telescopes.

$$
g(\cdot \mid i) = \frac{M_i - \alpha M_{i+1}}{1-\alpha},
\qquad
M_i = \sum_{y} \mathrm{GEO}_i(y)\, g(\cdot \mid y)
$$

Hence GEO($\alpha$) attains the minimum Bayes risk in the class for every prior and every loss. This is a one-sided analogue of Ghosh–Roughgarden–Sundararajan with a short constructive proof. WINDOW lies outside the class (ratio 0 at its edge), so the two results coexist.

**Known catalog (prior-aware).** With a public catalog and prior, the objective becomes Reed–Reiter constrained padding: deterministic one-draw padding under a hard cost cap, minimizing $I(\text{model}; \sigma) = H(\sigma)$. Per-entity padding is optimal entity by entity for product priors, but not jointly. The exact joint optimum is a minimum-entropy feasible partition, solved by dynamic programming over subsets.

On 13 public architectures with illustrative popularity weights (prior entropy 3.61 bits), the optimum leaks 2.33 bits at a 1.5× cost cap, 2.08 at 2× and 1.54 at 3×.

**Savings.** All cost measures scale with the committed witness $\mathsf{W}$, so sampling shrinks them by $\mathbb{E}[\mathsf{W}(\sigma)] / \mathsf{W}(g_B)$. For a 7B-class model under 70B-class caps with GEO(1/2), the weight term is 2.24× the true size instead of 11.6×, at adjacent-bucket advantage 1/2 per entity.
