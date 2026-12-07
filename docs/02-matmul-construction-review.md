# Review of `construction.tex`: matmul verification and the two-layer architecture-private proof

> Historical working note. This file retains an earlier project snapshot,
> including its task lists and provisional claims. See the
> [current README](../README.md) for implemented scope and reproducible commands.

Reviewed against the VerInf paper (`VerInf/paper.md`, esp. §3.2, §6.2, §7.3, B.1–B.2)
and the implementation (`VerInf/prover/claims.py::MatmulClaim`,
`matmul_sample`, `matmul_compile`; `VerInf/verifier/src/`). The reviewed file is
[`construction.tex`](../construction.tex) (copied from Downloads on 2026-08-03).

**Verdict up front.** The mathematics is correct: I re-derived every identity,
constraint count, and probability bound and found **no errors**. Section 1 matches
VerInf's implemented matmul claim exactly (a good sign the abstraction is faithful).
The issues are all at the protocol-engineering layer: five substantive gaps
(G1–G5) that need design decisions before this generalizes, and a handful of nits.
G1 (how the outer proof opens the commitment) is the one that changes the shape of
the whole project if answered wrong. Each gap comes with a proposed fix; G3's fix
improves the tex's own padding-cost estimate from $O(MK{+}KN{+}MN)$ to $O(M{+}K{+}N)$
extra quadratic constraints per matmul.

> **Decisions (2026-08-03).** G1's commit-and-prove instantiation and G3's
> masked-projection gadget were **adopted** and folded into
> [`construction.tex`](../construction.tex) (§Instantiation: Commit-and-Prove,
> §Enforcing Canonical Padding); G2/G4/G5 remarks and nits N1–N3/N6/N7 folded in
> as well. The v1 leak posture of doc 03 (public $d_h$, attention pattern, $S$)
> is accepted.

---

## 1. Notation map (tex ↔ VerInf)

| tex | VerInf | note |
|---|---|---|
| $\mathbb{F}$, $q$ | Goldilocks $F$, $|F| = 2^{64}-2^{32}+1$ | same |
| $A, B, C$; $C = AB$ | `A`, `B`, `C_full`; Freivalds binds **C_full** (pre-rescale, scale $s_a s_b$) | tex's $C$ = VerInf's `C_full`, see G4 |
| $\rho \in \mathbb F^n$, $\lambda \in \mathbb F^m$ | `op_vec(s_op, ci, "rho"/"lam", ·)` | PRF-derived from round-1 seed, per claim index |
| $y, u, p$ | phase-2 variables `{name}_y/_u/_p` | committed in round 2, after $s_{\text{op}}$ |
| final scalar equality | `LF3` pin, one per head | code: constraint ids `[base+2k, base+2k+H)` |
| $2k{+}1$ linear, $k$ quadratic | `2k + H` linear + rescale, `k` + rescale quadratic | exact match at $H{=}1$, before rescale terms |
| Ligero $w \to W \in \mathbb F^{r\times\ell} \to U \in \mathbb F^{r\times N}$ | $\mu = 8192$, $\kappa$, $\nu = 65536$ | N2: symbol clash, tex's RS-$N$ vs matmul-$N$ |
| $\epsilon_{\mathsf{Lig}}, \epsilon_{\mathsf{hash}}$ | $\varepsilon_{\text{cons}}+\varepsilon_{\text{lin}}+\varepsilon_{\text{quad}}+\varepsilon_{\text{field}}$, Merkle binding | §7.3 |

## 2. Section-1 verification (VerInf matmul as implemented)

**2.1 Reduction identity.** $\lambda^\top C\rho = \lambda^\top A B \rho = (\lambda^\top A)(B\rho) = u^\top y = \sum_t p_t$ with $p = u \circ y$: associativity, correct.
The constraint system {right projection, left projection, coordinate products, final
scalar} is *equivalent* to $\lambda^\top C \rho = \lambda^\top AB\rho$: the $2k$
projection constraints have public coefficients ($\rho$, $\lambda$ are constants
post-challenge), so given committed $A, B$ they pin $y, u$ uniquely; the $k$ Hadamard
constraints then pin $p$; the final linear constraint is the identity. Confirmed, and
identical to Lemma B.2's argument.

**2.2 Constraint counts.** $k + k + 1 = 2k{+}1$ linear, $k$ quadratic, exactly $3k$
auxiliary witness elements. Matches paper §3.2 ("3k committed values, 2k+1 linear,
k Hadamard") and `matmul_compile` (ids `[base, base+2k+H)`, one quadratic per
Freivalds row). ✔️ (The tex says "approximately $3k$" — it is exactly $3k$.)

**2.3 Why double-sided (worth adding to the tex).** One-sided Freivalds
($C\rho = A(B\rho)$) leaves the check $z = Ay$ with *both* $A$ and $y$ witness:
$mk$ witness–witness products. The left projection is what collapses this to $k$.
The tex uses this fact but never states it; it is the core justification for the
"double" in double-Freivalds and worth one sentence.

**2.4 Soundness bound.** Re-derived:

* $\Pr[D\rho = 0] = q^{-r}$ for $r = \operatorname{rank}(D)$: $\ker D$ has dimension
  $n - r$, so the probability is $q^{n-r}/q^n$. Exact. ✔️
* $\Pr[\lambda^\top z = 0 \mid z \ne 0] = 1/q$: for fixed $z \ne 0$, $\lambda^\top z$
  is uniform. Exact. ✔️
* Total: $q^{-r} + (1 - q^{-r})\cdot\frac1q = \frac1q + q^{-r}\left(1-\frac1q\right)$,
  increasing in $q^{-r}$, maximized at $r = 1$: $\frac2q - \frac1{q^2}$. So
  $\epsilon_{\mathsf{DF}} \le 2/q - 1/q^2$, with equality exactly at rank-1 error.
  ✔️ (Slightly sharper than the paper's stated $2/|F|$; both fine.)
* $s$ repetitions: $(2/q - 1/q^2)^s$ requires (i) independent challenge pairs and
  (ii) $D$ fixed across repetitions — (ii) holds because $A,B,C$ are committed before
  all challenges. ✔️ But see G5 (interactive vs Fiat–Shamir).
* Goldilocks: $2/q \approx 2^{-63.0}$. ✔️

**2.5 Union over many matmuls.** Not in the tex but needed for the full system: each
matmul adds $2/|F|$ to the global error sum (§7.3). At Maverick scale (~$10^4$ claims)
this is $\approx 2^{-49}$ — negligible. No repetition needed at Goldilocks size;
the $s$-repetition machinery is only relevant if the field were smaller.

**2.6 Pipeline and ordering.** The tex's ordering box (commit $A,B,C$ →
$(\lambda,\rho)$ → challenge-dependent data) is exactly VerInf's round-1 → $s_{\text{op}}$
→ round-2 structure. ✔️ See G2 for making this explicit.

**2.7 Complexity.** $O(kn + mk + mn)$ prover field ops, $O(d^2)$ vs $O(d^3)$,
$mnk \to k$ witness–witness products: all correct. N3: "verification work" should
read "constraint-system / prover work" — the Ligero verifier's cost profile is a
different quantity.

## 3. Section-2 verification (two-layer architecture-private matmul)

**3.1 Padding equivalence.** With canonical zero padding,
$(\bar A\bar B)_{ij} = \sum_{t \le K}\bar A_{it}\bar B_{tj}$: for $i \le m, j \le n$
the sum truncates to $t \le k$ giving $(AB)_{ij}$; for $i > m$ or $j > n$ every term
vanishes. Hence $C = AB \iff \bar C = \bar A \bar B$, **both directions**, and padding
is injective so $C \ne AB \Rightarrow \bar C \ne \bar A\bar B$. ✔️ The equivalence
genuinely requires canonical padding of all three matrices — junk outside the active
region of $\bar A$ or $\bar B$ at $t > k$ would contaminate the top-left block of
$\bar A\bar B$. The tex is right to put canonical padding into $R_{\mathsf{out}}$;
cost is addressed in G3.

**3.2 Challenge lengths.** $\lambda \in \mathbb F^M, \rho \in \mathbb F^N$ at public
envelope lengths: no dimension leak from the challenges. ✔️

**3.3 Inner verifier.** $V_{\mathsf{MM}} = 1 \iff \lambda^\top\bar C\rho =
\lambda^\top\bar A\bar B\rho$ — same equivalence argument as 2.1 at envelope shapes. ✔️

**3.4 Soundness composition.** Assuming (i) $\mathsf{Com}$ binding, (ii) the outer
argument is (knowledge-)sound for $R_{\mathsf{out}}$, and (iii) $(\lambda,\rho)$
sampled after $c_{\mathsf{MM}}$ is fixed: an accepting proof yields an opening with
matrices fixed pre-challenge; if $C \ne AB$ then $D \ne 0$ and
$V_{\mathsf{MM}}$ can only accept with probability $\le 2/q - 1/q^2$ over the
challenges, giving
$\epsilon_{\text{total}} \le (2/q - 1/q^2) + \epsilon_{\mathsf{out}} + \epsilon_{\mathsf{bind}}$. ✔️
Formally the outer system should be stated as an argument of *knowledge* (the
extractor produces the opening); one word to add. See also G5 on grinding.

**3.5 Completeness, ZK.** Completeness immediate. ✔️ ZK: the final verifier's view is
$(c_{\mathsf{MM}}, M, K, N, \lambda, \rho, \pi_{\mathsf{out}})$; hiding commitment +
ZK outer argument ⇒ nothing beyond the statement leaks. ✔️ Two additions worth
making explicit: the *certificate* $\pi_{\mathsf{in}} = (u,y,p)$ genuinely must stay
witness ($u = \lambda^\top\bar A$ is a random projection of the weights — revealing
it would leak $2K$ field elements of weight information per repetition); and
proof size / prover time must be envelope-determined (see G6, side channels).

**3.6 Complexity.** Inner: $O(KN + MK + MN)$ arithmetic, $3K$ certificate,
$2K{+}1$ linear + $K$ quadratic. ✔️ as far as it goes — but the *outer relation*
additionally carries the commitment opening (G1), padding enforcement (G3), and, in
the real system, the rescale block at envelope size (G4). The boxed "$K$
witness–witness multiplications" is the Freivalds core only; the honest total for a
VerInf-faithful padded matmul is $2MN + K$ quadratic + $O(M{+}K{+}N)$ padding checks
(see G3/G4).

---

## 4. Substantive gaps and proposed fixes

### G1 — The commitment opening inside $R_{\mathsf{out}}$: must be commit-and-prove, not in-circuit hashing

$R_{\mathsf{out}}$ checks $\mathsf{Com}(m,k,n,\bar A,\bar B,\bar C; r) = c_{\mathsf{MM}}$
*inside* the outer ZK argument. If $\mathsf{Com}$ is a generic hash/Merkle commitment,
the outer circuit must arithmetize hashing of $MK + KN + MN$ field elements. At
envelope sizes of interest ($10^7$–$10^{11}$ elements) that is $10\times$–$1000\times$
the cost of the matmul relation itself and kills the construction; this is the single
most consequential unstated decision in the tex.

**Fix.** Instantiate $\mathsf{Com}$ as the outer proof system's *native witness
commitment* (commit-and-prove): $c_{\mathsf{MM}}$ *is* the outer system's round-1
witness commitment of the block holding $(\bar A, \bar B, \bar C, m, k, n)$
(for VerInf-as-outer: the Ligero Merkle root of those rows; the weights' persistent
$R_W$ already plays exactly this role). Then "the commitment opens correctly" is free
— it is the proof system's own binding — and the outer argument's linear/Hadamard
tests act directly on the committed block. The protocol becomes:

$$\underbrace{\text{commit padded blocks}}_{=\,c_{\mathsf{MM}},\ \text{round 1}} \to (\lambda,\rho) \to \underbrace{\text{commit } (u,y,p) \text{ + padding aux}}_{\text{round 2}} \to \text{tests} \to \text{audit},$$

which is *literally VerInf's four-round protocol run on envelope-shaped claims*.
Corollary worth internalizing: **VerInf's Ligero is already zero-knowledge in the
witness; the architecture leaks only through the public claim list.** The two-layer
idea, correctly instantiated, is therefore not a second proof system wrapped around
the first — it is the same (single) ZK argument with the statement weakened from
"this exact-shape circuit" to "some model inside this public envelope", and all
shape information moved into the witness. A literal second proof layer (proving
"the VerInf verifier accepted" recursively) would have to arithmetize BLAKE3 Merkle
checks over a 93.6 GB proof — out of reach by many orders of magnitude, and
unnecessary. Keep the tex's two-layer *framing* (it is the right mental model:
$\pi_{\mathsf{in}}$ is a non-ZK certificate living inside the witness of a ZK
argument), but pin the instantiation to commit-and-prove.

### G2 — The challenge-dependent witness needs the two-phase commitment stated

In Section 1, $(y, u, p)$ depend on $(\lambda, \rho)$, which depend on the commitment
of $(A, B, C)$ — so the witness cannot be committed in one shot. The tex's ordering
box implies this but never says that the proof system must support a **second
committed block after the first challenge**. Ligero as usually presented commits
once. VerInf solved exactly this with the four-round protocol (phase-1 block
$R_{p1}$, then $s_{\text{op}}$, then phase-2 block $R_{p2}$, then the test
challenges $s_{\text{comb}}$ — the second commitment round exists precisely so the
challenge-dependent values are fixed *before* the fold challenges are drawn).
**Fix:** state the two-phase structure explicitly and map it onto VerInf's rounds;
in the two-layer construction the same applies to the outer argument (the padding
projections of G3 also commit phase-2 auxiliaries).

### G3 — Canonical-padding enforcement: the naive gadget is degree-3 and $O(MK{+}KN{+}MN)$; a masked-projection gadget does it in $O(M{+}K{+}N)$

The tex prices canonical padding at "up to $O(MK+KN+MN)$ additional checks" and
leaves the arithmetization open. Two points.

**(a) The naive gadget is worse than it looks.** With private $m, k, n$ you need
committed indicator vectors, e.g. $\alpha \in \{0,1\}^M$ with $\alpha_i = 1 \iff i \le m$.
The per-entry mask constraint $\bar A_{it}(1 - \alpha_i\beta_t) = 0$ is **cubic**
(three witness factors), so it must be split: $s_{it} = \alpha_i\beta_t$ ($MK$
quadratics + $MK$ slots) and $\bar A_{it}(1 - s_{it}) = 0$ ($MK$ more quadratics).
So the honest naive count is $\approx 2(MK + KN + MN)$ quadratic constraints — same
order as the tex says, but with the cubicity trap worth documenting.

**(b) Proposed improvement: enforce padding by random projection, like Freivalds
itself.** Canonical padding of $\bar A$ is the pair of matrix identities

$$\operatorname{diag}(\bar\alpha)\,\bar A = 0 \quad\text{(rows beyond } m\text{)},\qquad \bar A\,\operatorname{diag}(\bar\beta) = 0 \quad\text{(columns beyond } k\text{)},$$

with $\bar\alpha = \mathbf 1 - \alpha$, $\bar\beta = \mathbf 1 - \beta$. Check each by
double projection with fresh challenges $\theta \in \mathbb F^M, \varphi \in \mathbb F^K$
drawn after round 1:

* row check: commit $v = \bar A\varphi \in \mathbb F^M$ ($M$ linear), commit
  $w_i = \bar\alpha_i v_i$ ($M$ quadratic), one linear pin $\sum_i \theta_i w_i = 0$.
* column check: reuse the Freivalds left-projection shape — commit
  $u' = \theta^\top \bar A \in \mathbb F^K$ ($K$ linear), commit $w'_t = \bar\beta_t u'_t$
  ($K$ quadratic), one linear pin $\sum_t \varphi_t w'_t = 0$.

**Lemma (soundness).** If some entry of $\bar A$ outside the active region is
nonzero, then $\operatorname{diag}(\bar\alpha)\bar A \ne 0$ or
$\bar A\operatorname{diag}(\bar\beta) \ne 0$ (the offending entry has $i > m$ or
$t > k$); a nonzero matrix $Z$ survives $\theta^\top Z \varphi = 0$ with probability
$\le 2/q - 1/q^2$ over $(\theta, \varphi)$ drawn after $Z$ is committed — the same
bound as §2.4, applied to the masked matrix. Union over the two checks and three
matrices: $\le 6\,(2/q)$ per matmul, absorbed into the §7.3 error sum. ∎

Cost per matrix: $O(M{+}K)$ slots and quadratics instead of $O(MK)$ — for the three
matrices $O(M{+}K{+}N)$ total. The indicator vectors themselves cost, once per
dimension (not per matmul, since they are shared): booleanity $\alpha_i^2 = \alpha_i$,
monotonicity $\alpha_{i+1}(1 - \alpha_i) = 0$ (forces the $1^m0^{M-m}$ step shape),
and $\sum_i \alpha_i = m$ binding the committed dimension scalar — $2M$ quadratics +
1 linear per dimension. All challenges derive from $s_{\text{op}}$; all new
declarations are pinned (the $w$'s by their defining quadratics; $\alpha$ by
booleanity+monotonicity+sum, which admit exactly the $M{+}1$ step vectors, and the
sum pin selects one). This drops padding enforcement from the dominant cost to noise,
and it composes: the same $\alpha$-vectors are what the cross-op consistency
constraints share (doc 03 §2).

Note: canonical padding of $\bar C$ is *implied* if $\bar A, \bar B$ are canonically
padded **and** $\bar C = \bar A\bar B$ exactly — but Freivalds only gives
$\bar C = \bar A \bar B$ w.h.p. *as a whole*, which already includes the padding
region ($\bar C$'s outside entries equal $(\bar A\bar B)$'s outside entries $= 0$
whenever the product identity holds). So the $\bar C$ mask checks are redundant given
the other two — worth keeping anyway for defense in depth at $O(M{+}N)$, or dropping
with a one-line remark. Either way, document the choice.

### G4 — Field-level vs fixed-point semantics: the rescale block is missing

The tex proves $C = AB$ over $\mathbb F$. In VerInf every matmul output is consumed
*rescaled*: Freivalds binds the raw product `C_full` (scale $s_a s_b$), and the claim
also emits the rescale decomposition
$C_{\text{full}} = 2^{12}C + C_{\text{low}}$ with two range lookups per entry
(Lemma B.1b uniqueness; overflow → reject). Consequences for the two-layer design:

* The envelope matmul must carry the rescale at envelope size: $+5MN$ slots,
  $+2MN$ linear, $+2MN$ quadratic. Padded entries rescale consistently
  ($0 = 2^{12}\cdot 0 + 0$, $C_{\text{shifted}} = 2^{25} \in [0, 2^{26})$ ✔️), so
  padding is compatible — but the honest cost of a hidden-dimension matmul is
  $O(MN)$, not $O(K)$; the $O(K)$ story holds only for the Freivalds core.
* Integer semantics: Freivalds proves the *field* identity; the claim that this is
  the intended *integer* matmul rests on VerInf's magnitude discipline (inputs at
  scale $S$ bounded by their producers' rescales; accumulators below $2^{53}$;
  wrapped values rejected at the next decomposition or priced by the bound, §3.6).
  The tex should state this inheritance explicitly rather than silently working
  over $\mathbb F$.
* The range lookups are LogUp queries; their *volume* becomes envelope-determined
  (public), which is exactly what we want — but the per-table LogUp error term
  grows with envelope query volume ($M$ in $(M + T_{\text{len}} + 1)/|F|$);
  re-check the §7.3 ledger at envelope scale (still comfortable: the demonstrated
  system already absorbs $7\times10^{10}$ queries at $2^{-27.9}$).

### G5 — Interaction model: keep it interactive; if Fiat–Shamir, account for grinding

The tex's $(2/q - 1/q^2)^s$ and the composition bound hold per *live* challenge —
VerInf's setting (§1, §6.2: seeds drawn only after the prior message commits, "no
offline search"). If the two-layer construction is ever made non-interactive
($\lambda,\rho = H(c_{\mathsf{MM}})$), a cheating prover grinds over commitments and
the effective bound degrades by the number of hash attempts ($2^{-63} \to 2^{-63+g}$
for $2^g$ grinds); the outer argument's own FS transform compounds this. **Fix:**
state the interactive assumption in the tex (one sentence), and note that the
composed two-layer protocol slots the $(\lambda,\rho)$ round into VerInf's existing
$s_{\text{op}}$ round — no new rounds are needed (the outer argument's later rounds
are VerInf's rounds 2–4).

### G6 — Single matmul in isolation vs a model: consistency plumbing and side channels

Section 2 proves one isolated matmul. In the system: $\bar A$ is a slice of the
persistent weight commitment $R_W$ (envelope-shaped, committed once); $\bar B$ is an
upstream claim's output (shared committed variable — same rows, VerInf's standard
mechanism); $\bar C$ feeds downstream. The commitment $c_{\mathsf{MM}}$ of the tex is
therefore not per-matmul: it is the global round-1 root(s), and the per-matmul
statement is which *rows* of the committed blocks the claim touches (public,
envelope-shaped layout). Two obligations follow:

* **Indicator consistency**: the $\beta$-indicator of a matmul's inner dimension must
  be the *same committed vector* as the width-indicator of the claim producing
  $\bar B$ (else a prover could claim different active widths on the two sides).
  Shared committed rows give this for free; it just must be part of the claim
  design. Details in doc 03 §2.
* **Side channels**: proof size is envelope-determined ✔️ (witness layout is
  envelope-shaped); prover *time* must also be — the prover must compute the padded
  zeros like real data (VerInf's dense GPU kernels already do; keep it that way and
  say so). Verifier work is envelope-determined by construction. ✔️

---

## 5. Nits (no action needed beyond editing)

* **N1** "approximately $3k$ auxiliary witness elements" → exactly $3k$.
* **N2** Symbol collisions: $N$ (matmul envelope) vs $N$ (RS codeword length);
  $r$ (rank of $D$) vs $r$ (Ligero row count); $\lambda$ (Freivalds) is fine since
  VerInf uses the same letter. Rename the Ligero quantities ($\nu$, $n_{\text{rows}}$)
  to match the paper.
* **N3** "reduces verification work from $O(d^3)$ to $O(d^2)$" → this is prover /
  constraint-system work; Ligero verifier cost is a separate quantity.
* **N4** `\label` inside `\[...\]` doesn't produce usable equation numbers in
  standard LaTeX; use `equation`/`align` environments if the labels are meant to be
  referenced.
* **N5** The $s$-repetition bound could note it needs *independent* challenge pairs
  and the matrices fixed across repetitions (both true in context).
* **N6** Worth one sentence on *why* double-sided beats single-sided (see §2.3):
  single-sided leaves $mk$ witness–witness products, double-sided leaves $k$.
* **N7** $R_{\mathsf{out}}$'s "$1 \le m \le M$" range checks are subsumed if $m$ is
  *defined* as $\sum_i \alpha_i$ over the monotone boolean indicator (then
  $0 \le m \le M$ automatic; require $\alpha_1 = 1$ for $m \ge 1$).

## 6. What Section 2 buys, precisely (suggested framing for the write-up)

Current VerInf: public claim list ⇒ verifier recompiles exact-shape constraints;
witness ZK; architecture public. Two-layer (= envelope) VerInf: public claim list
mentions only envelopes $(M, K, N, \dots)$; constraints are envelope-shaped; the
active shape lives in committed indicators; Freivalds + masked projections enforce
that the committed data *is* a canonically padded instance; ZK of the argument hides
everything but the envelope. The verifier still recompiles everything from public
data (its trust story is unchanged), and the four-round interactive structure is
unchanged. The cost is the envelope ratio, paid across every claim — quantified per
op in [03-architecture-hiding-all-ops.md](03-architecture-hiding-all-ops.md).
