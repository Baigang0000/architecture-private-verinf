# VerInf inventory: proof system, operations, and what leaks the architecture

> Historical working note. This file retains an earlier project snapshot,
> including its task lists and provisional claims. See the
> [current README](../README.md) for implemented scope and reproducible commands.

Working notes for the hide-model-structure project. Sources: the VerInf repo cloned
at [`VerInf/`](../VerInf/) (85 commits, checked 2026-08-03), its draft paper
[`VerInf/paper.md`](../VerInf/paper.md) (the Google-Docs write-up
`1QO--teicRgz2DPSa0MCKTbwDYmkSnUKxAPeSh2Mzc-8` is the same paper; its only
architecture-hiding content is the §10 future-work bullet), and the prover/verifier
sources. Section references `§`/`B.x` are into `paper.md`.

---

## 1. The proof system in one page

* **Argument system.** Ligero (hash-based, no trusted setup, plausibly post-quantum),
  over the Goldilocks field $|F| = 2^{64}-2^{32}+1$. Three primitives (§3.1):
  zero-knowledge **commitment** (Reed–Solomon rows + Merkle over codeword columns,
  BLAKE3), **linear test** ($Mx = v$, public $M, v$), **Hadamard test**
  ($x \circ y = z$, all hidden). Instantiation (§6.1): $\mu = 8192$ message slots/row,
  degree $\kappa = 16384$, codeword $\nu = 65536$ (rate 1/4); ZK from $\kappa-\mu$
  random pad slots per row plus blinding rows; $\tau$ audited columns set soundness
  ($\varepsilon_{\text{cons}} = (3/4)^\tau$ dominates; $\tau \approx 2.4s$ for $2^{-s}$).

* **Fixed point.** Every committed value is a 64-bit fixed-point integer at working
  scale $S = 2^{12}$. Products arrive at $S^2$ and are returned to scale by a
  **rescale** (§3.6, B.1): split $x_{\text{full}} = 2^{12}x + x_{\text{low}}$, range-check
  $x_{\text{low}} \in [0, 2^{12})$ and $x + 2^{25} \in [0, 2^{26})$ via LogUp range tables.
  Uniqueness of every such decomposition = Lemma B.1a (windows tile + width condition
  below $P$). Overflow policy (§3.6): decomposed operands *reject* on overflow; pure
  field identities *accept* the wrapped (still unique) value and the damage is priced
  by the reported bound.

* **Four-round protocol** (§6.2) — this matters a lot for our construction:

  | Round | Prover commits | Verifier replies |
  |---|---|---|
  | 1 | forward-pass witness (activations, masks, multiplicities), weights ($R_W$ persistent), blinding | seed $s_{\text{op}}$ → Freivalds $\rho,\lambda$, LogUp $\alpha,\beta$ per claim/table |
  | 2 | challenge-dependent auxiliaries ($y,u,p$ vectors, LogUp inverses) — block $R_{p2}$ | seed $s_{\text{comb}}$ → fold challenges |
  | 3 | folded linear / Hadamard / consistency test polynomials | seed $s_{\text{col}}$ → audit columns |
  | 4 | opened columns + Merkle paths | accept/reject |

  Interactive on purpose: per-challenge soundness holds per live attempt, no grinding.
  Challenges are never materialized — PRF on (seed, index, label), derived by both sides.

* **Statement certified** (§7.2): transcript anchor (AES+SHA digests, App. E)
  ∧ forward pass $\ell_t = D(x, o_{<t})$ (unique witness claim-by-claim)
  ∧ surprisal bound $-\sum_t \log_2 Q(o_t \mid \ell_t) \le \hat U$ (one-sided:
  every prover freedom provably inflates $\hat U$). $\hat U$ is the only public output.

* **Verifier** (§6.5): Rust, recompiles the entire constraint system *from the public
  claim list*, never trusts prover-supplied constraints. This recompile is why the
  claim list is public — and is the exact source of the architecture leak.

* **Scale demonstrated**: Llama-4-Maverick 400B (48 layers, 24 MoE with $E=128$
  committed experts, $n_q = 40$, $V = 202{,}048$), 1000 tokens, 14.3 h prover on one
  DGX Spark, 93.6 GB proof, $\hat U = 0.880$ bits/token, verifier 17.7 h.

## 2. Complete claim-type inventory

From `prover/claims.py`, `prover/routing_claim.py`, `prover/ui_claim.py`,
`prover/token_binding.py`, and Appendix B. Footprints are per-instance (witness slots
$W$ / linear $L$ / quadratic $Q$), from A.1.

| # | Claim | Where | Mechanism | Footprint |
|---|---|---|---|---|
| 1 | **matmul** $(m,k,n,H)$ ⓡ | B.2, `MatmulClaim` | double-sided Freivalds ($y=B\rho$, $u=\lambda^\top A$, $p=u\circ y$, one pin per head) + output rescale | $6mHn+3k$ / $2k{+}H{+}2mHn$ / $k{+}2mHn$ |
| 2 | **softmax** $(B{=}n_qS, M{=}S)$ | B.3, `SoftmaxClaim` | shift-and-exponentiate vs two LogUp tables $T_A, T_B$ ($\delta$-shifted pair), saturation mux, per-row bracket pins the shift $c$ uniquely; causal mask compiled in as public predicate $i \le q$ | $15BM{+}9B$ / $\tfrac12B(M{+}1){+}4BM{+}5B$ / $8BM{+}3B$ |
| 3 | **rmsnorm** $(B,d)$ ⓡ | B.4, `RmsNormClaim` | row energy $S_{\text{tot}} = \sum x_i^2 + d\varepsilon$; rsqrt $y$ pinned by algebraic bracket $y^2 S_{\text{tot}} \ge \text{magic} > (y{-}1)^2 S_{\text{tot}}$, magic $= dS^4$; 18-bit limb carry chains; output by random projection ($\rho$ round-2) | $7Bd{+}82B$ / $2Bd{+}17B$ / $3Bd{+}42B$ |
| 4 | **silu** $(N)$ | B.5, `SiluClaim` | sign split, 5-word magnitude decomposition, paired lookup into `silu` table (bin width 4), saturation mux | $23N$ / $7N$ / $12N$ |
| 5 | **MoE routing** $(T,E)$ | B.6, `routing_claim.py` | one-hot mask (boolean + cardinality), argmax via tiebroken logits $rt = 2^L r + (E{-}1{-}e)$ and non-negative gap word-decomposed into 3×11-bit words | $10TE{+}2T$ / $3TE{+}3T$ / $5TE$ |
| 6 | **MoE combine** (freivalds form) $(T,E,F)$ | B.6 | projection $s_e = X_e\cdot\rho$, masked $m\circ s$, sum equals $y\cdot\rho$; both mask layouts committed (expert-/token-major) | $TF{+}4ET{+}T$ / $3ET{+}2T$ / $ET$ |
| 7 | **routing weight** | B.8 | paired lookup of $\sigma(r_{\text{chosen}})$ against `sigmoid` table ($2^{19}$ entries) | $3T$ / $T$ / $T$ per MoE layer |
| 8 | **rope** $(N)$ ⓡ | B.8, `RoPEClaim` | rotation with **public** cos/sin coefficient tables + rescale | $6N$ / $3N$ / $2N$ |
| 9 | **hadamard** $(N)$ ⓡ | B.8, `HadamardClaim` | elementwise product + rescale | $6N$ / $2N$ / $3N$ |
| 10 | **add / lincomb / concat** $(N)$ | B.8, `AddClaim`… | linear only | $N$ / $N$ / 0 |
| 11 | **paired lookup** $(N)$ | B.1, `PairedTlookupClaim` | LogUp: folded key $(x{+}\text{shift}) + \beta y$, inverse $z = 1/(\alpha - \text{key})$, per-table settlement + multiplicity histogram | $3N$ / $N$ / $N$ |
| 12 | **range / word extraction** $(N,t)$ | B.1, `RangeWordClaim`, `WordExtractionClaim` | word decomposition + range LogUp | $2tN$ / $N$ / $tN$ |
| 13 | **embedding select** $(T,V)$ | B.8, `EmbeddingLookupClaim` | routing claim at $E{=}V$ for one-hot validity + scale-free Freivalds matmul vs embedding matrix | $O(TV)$ |
| 14 | **surprisal chain** (per scored position) | B.7, `ui_claim.py` | argmax one-hot $A$ + output one-hot $O$ (index-bound to committed token), gap range into `Exp` table ($2^{20}$), normalizer $a = \sum e_i$, one-sided log pin $a + d = \text{Pow}[b]$ (Pow rounds down, Exp rounds up ⇒ every freedom inflates), ceiling remainder; final reveal pin on $S_z$ | $9V{+}22$ / $2V{+}13$ / $6V{+}7$ |
| 15 | **token binding** | App. E, `token_binding.py` | AES-128-CTR + SHA-256 as lookup circuits over byte tables; $H_1$ digests + key commitment $H_2$ recorded at generation time; unique decryption by collision resistance | ~$10^6$ rows/transcript, negligible |

Shared machinery (B.1): **table registry** (all public: contents, deterministic
rounding rule, lengths, per-table LogUp error $(M{+}T_{\text{len}}{+}1)/|F|$),
**LogUp** settlements, **word decomposition** (Lemma B.1a uniqueness), **rescale**
(Lemma B.1b).

Soundness ledger (§7.3): $\varepsilon \le \varepsilon_{\text{cons}}+\varepsilon_{\text{lin}}+\varepsilon_{\text{quad}}+\varepsilon_{\text{field}} + \sum_{\text{matmuls}} 2/|F| + \sum_{\text{tables}} (M{+}T_{\text{len}}{+}1)/|F|$.

## 3. Exactly what the public claim list reveals (the leak we must close)

The claim list is serialized by `protocol.claims_to_json` and parsed by
`verifier/src/claim.rs`. Per claim it publishes:

1. **Op name** (`"matmul"`, `"softmax"`, `"rmsnorm"`, `"routing"`, …) — reveals the
   op *sequence*, hence layer structure, MoE vs dense, norm type, activation type.
2. **Shape/config scalars** — $m, k, n$, heads $H$, head_dim, $B, d$, $T, E$, $V$,
   rescale bits, output widths, `transpose_b`, eps, saturation thresholds:
   all hidden dimensions, expert counts, vocab size, quantization schedule.
3. **Variable layout** — every committed variable's `(row_start, length)` in the
   witness matrix. Lengths re-reveal dimensions; row offsets reveal the wiring
   (which claim consumes which claim's output — the dataflow graph is public).
4. **Table structure** — which tables exist, lengths, and (for RoPE) the **public
   cos/sin coefficient vectors**, which encode head_dim and the RoPE base directly.
5. **Claim count and order** — depth (layer count), presence/absence of claim types.

The *witness* (weights, activations, tokens, masks, multiplicities) is already
zero-knowledge-protected by Ligero's masking. **The architecture leak is entirely in
the statement, not in the proof.** That observation drives the whole design in
[03-architecture-hiding-all-ops.md](03-architecture-hiding-all-ops.md): make the
statement (claim list) a function of a public *envelope* only, and move everything
architecture-specific into the committed witness.

## 4. Facts that constrain any hide-structure design

* The verifier **must recompile constraints from public data** — its trusted base
  depends on it (§6.5). Whatever we hide must still leave a deterministic public
  compile; hidden quantities can only enter as committed witness that public
  constraints act on.
* The protocol is **interactive**; challenge order (commit → challenge → aux) is
  load-bearing for Freivalds and LogUp alike. Any new randomized check we add must
  draw its challenges from $s_{\text{op}}$ (or a later seed) after round 1.
* The **unique-witness discipline** (§7.2) is non-negotiable upstream of the logits:
  every new declaration we introduce (padding indicators, selector bits, mux
  auxiliaries) needs a pin argument in the B-appendix style, or a value-neutrality
  argument.
* **Widths are architecture-derived** in several lemmas (RMSNorm carry windows from
  $(d, S, \varepsilon)$; routing gap window from $(E, w_r)$; overflow caps like
  softmax's $S \lesssim 4096$ at $s_y = 2^{12}$). Hiding a parameter that a width
  depends on means re-deriving the width for the envelope worst case and re-checking
  the width condition against $P$.
* **Proof size and prover memory already scale with the witness**; padding to an
  envelope multiplies cost by the padding ratio. Cost honesty is part of the design.
* Weights are committed once and **persistent** ($R_W$, §6.4) with a hiding budget of
  $\kappa - \mu = 8192$ distinct audited columns and a refresh/linking proof. An
  envelope design must commit the *padded* weight block once, and the refresh link
  is unchanged (per-slot equality over the envelope block).
