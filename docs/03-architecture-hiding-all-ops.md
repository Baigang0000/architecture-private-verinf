# Architecture-private VerInf: extending the two-layer idea to every operation

> Historical working note. This file retains an earlier project snapshot,
> including its task lists and provisional claims. See the
> [current README](../README.md) for implemented scope and reproducible commands.

Design document. Prerequisites: [01-verinf-inventory.md](01-verinf-inventory.md)
(op inventory, leak analysis) and [02-matmul-construction-review.md](02-matmul-construction-review.md)
(matmul construction verified; commit-and-prove instantiation; masked-projection
padding gadget). Section references `§`/`B.x`/`A.x` are into `VerInf/paper.md`.

> **Status (2026-08-03):** design accepted as the working plan — commit-and-prove
> instantiation, masked-projection padding (T2), and the v1 leak posture
> (public $d_h$, attention pattern, $S$) all confirmed.

**Thesis.** VerInf's proof is already zero-knowledge in the witness; the architecture
leaks only through the public claim list (statement). Therefore the construction for
*every* op is the same move made for matmul in `construction.tex`, instantiated
commit-and-prove: emit each claim at a **public envelope shape**, put the true shape
into **committed indicator vectors**, enforce **canonical zero padding** with cheap
randomized checks, and patch the handful of places where an op is *not*
padding-invariant. No second proof system; the four-round protocol, the Ligero
tests, the streaming prover, and the verifier's recompile-from-public-data
discipline all survive unchanged.

---

## 1. The public envelope

Everything the verifier learns about the model is one public tuple, fixed before
round 1:

$$\mathcal{E} = \bigl(L_{\max},\ D_{\max},\ D^{\mathrm{ff}}_{\max},\ N^{q}_{\max},\ d_h,\ E_{\max},\ V_{\max},\ \text{quant profile},\ \text{table registry},\ \text{block skeleton}\bigr)$$

* **Block skeleton** (the residual-stream transformer): per layer
  `rmsnorm → gain → {QKV matmuls → rope → scores → softmax → value matmul → out-proj} → add → rmsnorm → gain → {router matmul → routing → E_max × (gate/up matmuls → silu → hadamard → down matmul) → combine → gated weight} → add`,
  plus embedding select at the bottom, final norm + LM head + surprisal chain at the
  top, token binding at the boundary. The claim list is `compile(E, S)` — a pure
  function of the envelope and the (public) context length $S$; it mentions **no**
  actual dimensions.
* **Dense layers are the $E_{\text{active}}{=}1$ point of the MoE envelope** (§6
  below), so one skeleton covers dense and MoE models; every envelope proof carries
  every table, so table *presence* stops discriminating op types.
* **Quantization profile** ($\mathrm S = 2^{12}$, rescale $r = 12$, width $w = 26$,
  table rounding rules) is a public constant of the envelope — VerInf already runs a
  uniform profile, so this leaks nothing new.
* $S$, the number of scored positions, the transcript digests, and $\hat U$ remain
  public exactly as today: they are workload, not architecture.

The model witness gains, beyond weights and activations: **dimension indicators**
(one monotone 0/1 vector per hidden dimension), **selector bits** (per-layer feature
gates, table selectors), and the small auxiliaries of the gadgets below. Two
committed models that both fit $\mathcal E$ produce identically-shaped statements,
witnesses, and proofs; indistinguishability then reduces to Ligero's ZK plus the
hiding of the commitment (theorem obligation, §9).

## 2. The gadget toolkit

Seven reusable gadgets; every op below is assembled from these. All challenges
derive from $s_{\text{op}}$ (round 1→2 boundary), so they slot into the existing
protocol; all new declarations end with a B-style pin or value-neutrality argument
(ledger in §8).

* **T1 — Dimension indicators.** For each primitive dimension (model width $d$,
  per-layer $d^{\mathrm{ff}}$, head count $n_q$, experts $E$, vocab $V$): a committed
  $\gamma \in \{0,1\}^{D_{\max}}$ with booleanity $\gamma_i^2 = \gamma_i$,
  monotonicity $\gamma_{i+1}(1-\gamma_i) = 0$ (step shape $1^d0^{D_{\max}-d}$), and
  $d := \sum_i \gamma_i$ as a defined scalar. Cost $2D_{\max}$ quadratics + 1 linear,
  **once per dimension per proof**, shared by every claim via shared committed rows
  (VerInf's standard copy mechanism). Derived tensors (concat outputs, head-blocked
  layouts) get indicators composed *by public wiring* from the primitives — linear
  copies, no new freedom. Choosing the indicator *is* choosing the model, like
  choosing weights; representation freedom (declaring a larger $d$ with zero rows)
  is value-neutral because the computation is fully determined by the padded
  matrices themselves.
* **T2 — Masked-projection zero checks** (from review G3). To enforce
  "$X$ is zero outside the active region" for $X \in F^{M\times K}$: row check
  $\theta^\top(\operatorname{diag}(\mathbf 1{-}\alpha)X)\varphi = 0$ and column check
  $\theta^\top(X\operatorname{diag}(\mathbf 1{-}\beta))\varphi = 0$ with fresh
  post-commitment challenges. $O(M{+}K)$ slots/quadratics per matrix, soundness
  $\le 2(2/q)$ per matrix per check — replaces the naive $O(MK)$ per-entry masking.
  For vectors (biases, gains) the row check alone suffices at $O(M)$.
* **T3 — Argmax-domain restriction by bias.** Where a claim takes an argmax over a
  padded axis (MoE routing, surprisal argmax), padded lanes hold value 0 and could
  win. Fix: $r' = r - B_{\text{big}}\cdot\bar\gamma$ (linear in committed $r$ and
  indicator complement; $B_{\text{big}}$ public, e.g. $2^{26} >$ any honest
  magnitude, which the producing matmul's rescale already bounds). Padded lanes drop
  below every honest value; the *existing* argmax gadgets run unmodified over the
  envelope axis, with their gap windows widened by one word (width condition
  re-checked: routing $2^{33} \to 2^{44} \ll P$ ✓). Completeness preserved, no
  conditional constraints needed.
* **T4 — Lookup neutralization mux.** Where padded lanes would push a lookup key out
  of its table's range (surprisal `Exp`), mux key and contribution:
  $\text{key}'_i = \text{key}_i\cdot\gamma_i$, $e'_i = e_i\cdot\gamma_i$ (2 quadratics
  per lane). Padded lanes query key 0 (in range, satisfiable) and contribute exactly
  0 to downstream sums. One-sidedness arguments survive because padded contributions
  are identically zero, not rounded.
* **T5 — Union-table lookups with hidden selector.** To hide *which* public function
  a lookup uses (RoPE angle family, activation variant): registry table
  $\{(\mathsf{sel}, j, f_{\mathsf{sel}}(j))\}$ over the public menu, LogUp fold
  extended by one column ($u = \mathsf{sel} + \beta\,\text{key} + \beta^2\,\text{value}$,
  or Horner in $\beta$); the selector is one committed scalar shared across the
  claim's queries by shared rows. Same LogUp soundness term at the union length.
* **T6 — Witness-linear constants.** Public constants that are *linear* in a hidden
  dimension become defined witness scalars: RMSNorm's $d\varepsilon$ and
  $\mathrm{magic} = d\,\mathrm S^4$ from $d = \sum\gamma_i$ (1 linear each). They
  enter their brackets linearly, so bracket pins stay linear; only the *window
  sizing* moves to the envelope worst case (per-op width re-derivation, §5).
* **T7 — Identity layers via zero weights.** Because every block writes to the
  residual stream through a final matmul, an all-zero weight block contributes
  exactly 0 and the block is a perfect identity: attention dies at $W_O = 0$
  (uniform softmax rows × zero $V$ also die earlier), FFN/MoE dies at
  $W_{\text{down}} = 0$, and RMSNorm remains satisfiable on any input
  ($S_{\text{tot}} \ge d\varepsilon > 0$). **Depth hiding therefore needs no new
  machinery at all** — pad the layer count to $L_{\max}$ with zero-weight layers;
  there is not even a layer-activity bit to argue about.

## 3. Matmul (reference case) — settled in doc 02

Envelope shapes $(M, K, N, H)$; Freivalds core $3K$ aux / $2K{+}H$ linear / $K$
quadratic; rescale block $O(MN)$ at envelope size (padding-compatible:
$0 = 2^{12}\cdot0 + 0$); T2 padding checks on $A$-slice and $B$ (the $\bar C$ check
is implied, keep or drop with a remark); indicator consistency with neighbors by
shared rows. `transpose_b` and $H$-head batching reindex only. GQA hides inside an
MHA-shaped envelope for free: KV-head sharing is weight replication, invisible in
committed weights.

## 4. Elementwise and wiring claims: add, lincomb, concat, hadamard, SiLU, RoPE

* **add / lincomb** — linear, zero-stable ($0+0=0$). No changes; envelope length.
* **concat** — public envelope offsets; active data sits at envelope-aligned
  positions, so a concatenated tensor's indicator is the wiring-composition of its
  segments' indicators (not a prefix — T1's monotonicity applies to *primitive*
  dimensions only). Weights downstream are witness, so the prover lays them out to
  match the envelope alignment. No new constraints.
* **hadamard** (incl. the norm-gain multiply) — zero-stable ($0\cdot w = 0$;
  gain vector zero-padded via T2 vector check). Rescale at envelope size.
* **SiLU** — elementwise table op. Padded lanes: input 0 is a valid key; the table's
  bin-centre rounding may return $\pm1$ LSB at 0, but every SiLU in the skeleton
  feeds the gated hadamard `silu(gate) ∘ up`, and `up` is exactly 0 on padded lanes,
  so the product is exactly 0 — **annihilation is structural**, no mux needed.
  Design rule extracted: *an elementwise op's padded-lane output need not be zero;
  it must be consumed by a multiply against a zero-padded operand or a T4 mux.*
  Audit obligation: check this rule at every SiLU/lookup site in the skeleton
  (currently all sites comply).
* **RoPE** — the one claim whose *public constants encode architecture*: the cos/sin
  coefficient tables are functions of $d_h$ and the base $\theta$. Padded lanes are
  safe ($\cos\cdot0 \pm \sin\cdot0 = 0$), so the problem is only the active-lane
  coefficients. Two options:
  * **v1 (recommended first):** fix $d_h$ and $\theta$ publicly in the envelope.
    Head *count* is hidden by head padding; head *width* is standardized anyway
    across the model families of interest ($d_h = 128$ for the Llama family), so
    the leak is small and explicit.
  * **v2 (full hiding):** commit per-(position, lane) cos/sin as witness, validated
    by a T5 union table over the public $(d_h, \theta)$ menu, keyed
    $(\mathsf{sel}, p, i) \mapsto (\cos, \sin)$ — $S\cdot d_h^{\max}$ lookups once
    per proof (rotation coefficients are layer-independent), shared by all layers.
    The rope claim's coefficient multiplies become quadratic (witness × witness):
    $Q$ goes $2N \to 4N$. Modest cost, more machinery; do after v1.

## 5. RMSNorm — hidden width $d$

The only nonlinearity whose *constants* depend on a hidden dimension. Changes:

1. $S_{\text{tot}}[b] = \sum_{i \in [D_{\max}]} x_i^2 + d\varepsilon$: the sum runs
   over the envelope (padded $x_i = 0$ contribute nothing — note $S_{\text{tot}}$'s
   *value* is exactly the unpadded one, so limb budgets don't grow with the
   envelope); $d\varepsilon$ and $\mathrm{magic} = d\,\mathrm S^4$ become T6
   witness-linear scalars. The bracket pins
   $y^2 S_{\text{tot}} \ge \mathrm{magic} > (y{-}1)^2 S_{\text{tot}}$ keep
   $\mathrm{magic}$ on the linear side — pins stay linear, the uniqueness argument
   (strict monotonicity in $y$) is untouched, and $y$ remains the unique rounded
   rsqrt **for the committed $d$**.
2. **Width re-derivation** (B.4 lemma obligation): slack window sized for
   $\mathrm{magic}_{\max} = D_{\max}\mathrm S^4$; at $D_{\max} = 2^{13}$,
   $\mathrm{magic} \le 2^{61}$ and the width condition
   $\mathrm{magic} + 2^{59} < P$ still holds — but this is the tightest width
   condition in the system and **must be re-checked per envelope choice**
   ($D_{\max} \le 2^{14}$ is the comfortable ceiling at current scales).
3. Output broadcast $out = x \circ y$: padded lanes forced to 0 by the projection
   pin (row-Freivalds w.h.p.). ✔️ No T2 check needed on the output; the input's
   indicator is inherited from the residual stream's global $\gamma_d$.

Cost: unchanged per-slot; $B$ rows × envelope $D_{\max}$ instead of $d$.

## 6. Softmax, attention, and head-count hiding

Head count $n_q$ pads to $N^q_{\max}$; scores, softmax, and value matmuls run at
envelope head count. The pleasant surprise: **softmax needs no modification.**

* Padded heads' scores are exactly 0 (zero-padded $Q, K$), and an all-zero causal
  row of length $q{+}1$ has a satisfiable bracket: the row sum
  $(q{+}1)\,T_A[c]$ is monotone in $c$, starts huge, reaches 0 before
  $Z_{\max}$ (registry: table hits zero at index 36,909), so the unique crossing
  shift exists for all $S \lesssim 4096$ (the existing §B.3 cap; unchanged).
* Padded heads' softmax rows are *uniform, not zero* — padding-invariance fails —
  but the value matmul multiplies them into a zero-padded $V$, so the head's output
  is exactly 0, then $W_O$'s padded rows keep it 0. Annihilation, per the §4 rule.
* The causal predicate $i \le q$ stays public ($S$ is public). **Sliding-window
  hiding** is the one genuinely expensive option: the window edge is a public
  Iverson coefficient today; hiding the window size means witness mask bits with
  per-row monotonicity — $O(n_q S^2)$ extra bits and quadratics, roughly doubling
  the attention witness. v1: keep the attention pattern (dense/window sizes) public
  per envelope layer. v2: mask bits. (Interleaved public patterns already reduce
  the leak to "which pattern family", often acceptable.)
* Cost honesty: attention is the $S^2$ term ($21\,n_q\,n_{\text{layers}}$ slots per
  $S^2$, A.3); head padding multiplies it by $N^q_{\max}/n_q$. Envelope head counts
  should be chosen tightly.

## 7. MoE routing, combine, and the dense/MoE unification

* **Routing** over $E_{\max}$: T3 bias on router logits
  ($r' = r - B_{\text{big}}\bar\gamma_E$, linear) keeps the argmax on active
  experts; gap decomposition gains one 11-bit word (window $33 \to 44$ bits, width
  condition fine). One-hot, tiebreak, and uniqueness lemma otherwise verbatim.
* **Combine**: padded experts' streams are all-zero (zero weights), the mask is
  forced off padded experts by the argmax itself (post-bias, an inactive expert
  never wins), projections and the sum-pin unchanged. All $E_{\max}$ streams
  committed — that is already VerInf's hiding posture for the route, now also the
  padding posture.
* **Dense = MoE at $E_{\text{active}} = 1$**: a dense FFN is the envelope MoE with
  one active expert (routing trivially selects it). This removes the biggest
  claim-list discriminator (routing claims exist in every proof). The residual
  mismatch is the **sigmoid routing weight** (a dense layer has none): gate it with
  a per-layer selector bit $\sigma_\ell$ (boolean-pinned witness),
  $w' = \sigma_\ell\circ(w_r - \mathrm S) + \mathrm S$ — one quadratic + one linear
  per token; $\sigma_\ell = 0$ makes the multiplier exactly $\mathrm S$ (fixed-point
  1.0), a perfect pass-through; $\sigma_\ell = 1$ recovers the MoE weight. This
  **selector-gated default** pattern is the template for hiding any per-layer
  multiplicative feature.
* Cost honesty: this is the expensive unification — dense layers pay the full
  $E_{\max}$ expert commitment ($6E(2d^{\mathrm{ff}}_{\max}{+}d)$ slots per token
  per layer, the dominant linear term, A.3). $E_{\max}$ is the envelope knob to
  keep small; a family envelope like $E_{\max} = 8$ costs dense models ~8× on the
  FFN term, while $E_{\max} = 128$ (Maverick-class) is only for hiding within that
  class.

## 8. Vocabulary, LM head, surprisal chain, embedding, token binding

* **Embedding select** at $V_{\max}$: one-hot validity (boolean + cardinality +
  index binding) is padding-safe since committed token ids are $< V$ (active);
  Freivalds against the zero-padded embedding matrix unchanged.
* **LM head**: an envelope matmul $(S, D_{\max}, V_{\max})$; padded vocab logits
  are exactly 0.
* **Surprisal chain** (B.7) over $V_{\max}$: T3 bias on logits before the argmax
  one-hot ($\ell' = \ell - B_{\text{big}}\bar\gamma_V$) so $v^\ast$ is the active
  max; T4 mux on the `Exp` lookup (key and contribution) so padded lanes query key
  0 and add exactly 0 to the normalizer $a$. The one-sided lemma survives
  unchanged: `Exp` rounds up on active lanes, `Pow` rounds down, padded lanes
  contribute identically zero, so every remaining freedom still only inflates
  $\hat U$. The gap range check migrates onto the muxed value (non-negativity is
  only needed, and only meaningful, on active lanes). Extra cost: $\approx 3V_{\max}$
  quadratics per scored position on top of the existing $6V$ — same order.
* **Token binding** (App. E): transcript-side, architecture-independent —
  **unchanged**. Same for the recorded digests and the reveal pin on $S_z$.

## 9. Protocol integration, soundness ledger, ZK statement

**Rounds.** Unchanged four rounds. New round-1 commitments: indicators, selector
bits, biased copies. New round-2 (challenge-dependent) commitments: T2 projection
auxiliaries, exactly like Freivalds $y/u/p$. New challenges: T2's $\theta, \varphi$
per checked matrix — more labels under $s_{\text{op}}$, nothing structural.

**New-declaration ledger** (B-appendix obligations):

| declaration | pin / argument |
|---|---|
| indicator $\gamma$ (per dim) | boolean + monotone ⇒ step vector; $\sum = d$ defines the scalar; residual freedom = model choice, value-neutral given commitments (computation determined by padded matrices alone) |
| T2 aux $v, w, u', w'$ | arrow-defined (linear/quad) — unique |
| T3 biased logits $r'$ | linear arrow — unique |
| T4 mux keys/values | quad arrows — unique |
| selector bits $\sigma_\ell$, table selectors | boolean-pinned; freedom = model choice; consumed only through gated arrows |
| T6 scalars ($d\varepsilon$, magic) | linear arrows from $\gamma$ — unique |
| v2 cos/sin | pinned by T5 union lookup + shared selector |

**Error-sum additions** (§7.3 ledger): $+\,2\cdot(2/q)$ per T2-checked matrix
(× ~3 matrices × claims: still $\ll 2^{-45}$ total at Maverick scale); union-table
LogUp terms at union lengths; wider gap words contribute nothing (decompositions
are exact). Interactivity assumption unchanged (review G5).

**ZK statement (theorem obligation for the write-up).** For any two models
$M_0, M_1$ fitting envelope $\mathcal E$ at context $S$: the verifier's views are
computationally indistinguishable. Proof plan: the claim list is
$\mathsf{compile}(\mathcal E, S)$ for both; witness layouts are identical; Ligero's
zero-knowledge (pad-slot budget + blinding rows, §6.1) simulates the opened columns
and test polynomials against the envelope-shaped statement; indicators and
selectors are ordinary witness. Side-channel requirements: prover computes padded
lanes like real data (the dense GPU kernels already do — make it a stated
invariant), and the audited-column budget for the *envelope-shaped* persistent
weight block follows §6.4 unchanged.

**Residual leakage (explicit).** The envelope $\mathcal E$ itself; $S$ and scored
positions; the table registry and quantization profile; proof size and timing
(envelope-determined); $\hat U$. Everything else — actual dims, depth, dense vs
MoE per layer, head count, experts, vocab, weights, activations, tokens, wiring
within the skeleton — moves into the witness.

## 10. Cost model at envelope shapes

Per A.1/A.3, substituting envelope for actual shapes. Leading terms:

| term | actual | envelope | multiplier |
|---|---|---|---|
| attention ($S^2$) | $21\,n_q\,L$ | $21\,N^q_{\max}L_{\max}$ | $\frac{N^q_{\max}L_{\max}}{n_qL}$ |
| experts ($S$) | $6E(2d^{\mathrm{ff}}{+}d)L_{\text{moe}}$ | $6E_{\max}(2D^{\mathrm{ff}}_{\max}{+}D_{\max})L_{\max}$ | product of ratios |
| weights (const) | param count | envelope param count | envelope/actual params |
| padding checks | — | $O(M{+}K{+}N)$ per claim + $2D_{\max}$ per dim | ~0.1% overhead |

Worked example — hide Llama-2-7B ($L{=}32, d{=}4096, d^{\mathrm{ff}}{=}11008,
n_q{=}32, V{=}32000$, dense) in a family envelope
$(L_{\max}{=}40, D_{\max}{=}5120, D^{\mathrm{ff}}_{\max}{=}14336, N^q_{\max}{=}40,
E_{\max}{=}1, V_{\max}{=}131072)$: weights ~2.2×, per-token linear term ~2×,
attention ~1.6× ⇒ prover ≈ **2–3×** the native 44-minute proof. Adding
$E_{\max} = 8$ to also hide dense-vs-MoE multiplies the FFN term ~8× ⇒ ~**5–10×**
overall. Hiding Maverick inside a Maverick-shaped envelope: ~1× + percent-level
overhead (it is already the maximal model of its family). The envelope is a policy
knob: it defines both the anonymity set and the price, and the write-up should
present it that way.

## 11. Alternatives considered (and why the envelope wins)

* **(A) Envelope + commit-and-prove (this design).** One proof system; statement
  weakened to the envelope; cost = envelope ratio; verifier trust story unchanged.
* **(B) Universal-op VM.** Public list of "universal claims", each able to be any
  menu op via selector bits. Strictly more hiding than (A) only if op *order*
  within a block must be hidden — but the residual-stream skeleton already
  normalizes order, so (B) adds cost (every claim pays the max op) for little gain.
  Elements of (B) survive in (A) as T5/selector-gated defaults.
* **(C) Recursion** ("prove the VerInf verifier accepted", the literal reading of
  §10's future-work bullet). Hides even the envelope, but the inner object is a
  93.6 GB proof whose verification is dominated by BLAKE3 Merkle checks —
  arithmetizing that is ~$10^{12}$+ constraints with today's machinery, versus
  (A)'s percent-level overhead. Revisit only if envelope-level leakage is ever
  unacceptable; a hash-friendly inner commitment would be a prerequisite.

## 12. Open questions and suggested order of work

1. **LayerNorm vs RMSNorm hiding** — LayerNorm needs mean subtraction (a different
   claim shape). A universal-norm claim (selector-gated mean term, T6-style
   constants) looks feasible; needs its own bracket analysis. Not needed for the
   Llama family.
2. **Windowed-attention hiding (v2)** and RoPE v2 union tables — priced above,
   deferred.
3. **Width-condition audit at envelope shapes** — re-derive every B-appendix width
   condition with envelope maxima (RMSNorm slack window is the binding one, §5).
4. **Formal lemmas** — write the T1–T7 pins in B-appendix grammar; the masked-
   projection lemma (doc 02 G3) is done; the ZK theorem sketch of §9 needs writing.
5. **Prototype** (GPU pending — do not run yet): new claim variants
   (`matmul_env`, `rmsnorm_env`, `routing_env`, `surprisal_env`) in
   `prover/claims.py` + `verifier/src/handlers.rs`, pure-Python refs in
   `prover/ref/` first (the repo's differential-test pattern,
   `prover/tests/_rust_verify.py`, is the right harness). Start with
   `matmul_env` + T1 + T2 on toy shapes; the negative-test suite pattern
   (`tamper_proof.py`) should gain per-gadget tampers (flip an indicator bit,
   junk a padded lane, bias-evade the argmax).
6. **Envelope governance** — who fixes $\mathcal E$ and the menu(s); interacts with
   the §7.2 claim-graph audit (the audit now checks the *envelope schedule* once,
   for all models inside it — an assurance win worth stating).
