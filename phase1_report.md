# Phase 1 Report — Standalone CPU Prototype

> Historical working note. This file retains an earlier project snapshot,
> including its task lists and provisional claims. See the
> [current README](README.md) for implemented scope and reproducible commands.

> Current update (2026-10-14): the original 31 checks still pass. An additional 30 CPU unittest methods, 12 native compile-parity cases and 21 Rust tests pass. Native T1/T2 handlers and a first padded-matmul builder are implemented; CUDA/full native execution remains open. Fresh private masking coins replace session-tag-derived masks. See [doc 07](docs/07-cpu-integration-and-normalization.md). The report below records the August scope.

**Status: 31/31 checks pass, `run_checks.py` exits 0. Gate for GPU rental is green.**

A self-contained pure-Python mini-VerInf in [`prototype/`](prototype/) validating
the architecture-hiding construction end to end at toy scale, over the **real
Goldilocks field** ($P = 2^{64}-2^{32}+1$), independent of the CUDA-bound VerInf
prover. Run:

```bash
cd prototype && python run_checks.py
```

## What it validates

Two layers, deliberately separated so "is the construction right?" and "is the
argument right?" are checked independently.

- **Layer A — the construction.** `check_direct` evaluates every compiled
  linear/quadratic constraint on the full witness (the deterministic inner
  verifier of construction.tex §2.4). Confirms T1/T2/Freivalds/T8 mean what the
  math says.
- **Layer B — the argument.** A genuine Ligero pipeline: RS encode (pad →
  interpolate on $H$ → evaluate on the coset $\mathsf g\langle\omega_\nu\rangle$)
  → Merkle over columns → three folds (linear, quadratic, code) → column audit,
  three commitment blocks (round-1 witness, round-2 aux, and the ZK blinding
  rows) under one transcript-bound query set. Confirms the constraint system is
  enforced in zero knowledge.

> **Hardening (2026-08-19).** Three fixes to the Layer-B argument, each with a
> targeted negative test: (i) **blinding rows** — one committed mask per sent
> fold ($b_{\text{code}}$ deg $<\kappa$; $b_{\text{lin}}$ sum-zero on the message
> points; $b_{\text{quad}}$ vanishing on them), so a sent polynomial no longer
> leaks $q_{\text{code}}(H_c)=\sum_i\gamma_i\,\text{msg}_i[c]$ (construction.tex
> §12.2's committed blinding rows); (ii) **Fiat–Shamir binding** — the column
> query set is derived from the roots *and all three folds*, and `verify()`
> re-derives it itself instead of trusting a prover-supplied set, closing an
> adaptive fold-forgery that otherwise accepts a false statement; (iii) **degree
> bounds** — `verify()` rejects $q_{\text{code}}$ of degree $\ge\kappa$ and
> $q_{\text{lin}},p_0$ of degree $>2(\kappa-1)$, without which the proximity test
> is vacuous. Gate remains 31/31.

## Results

| group | checks | result |
|---|---|---|
| field / RS / Merkle primitives | 6 | PASS |
| completeness (honest, must ACCEPT) — incl. sampled shape (4,4,8) | 4 | PASS |
| negative suite (must REJECT) | 9 | PASS |
| T8 hidden wiring | 4 | PASS |
| sampling theory (exact formulas) | 8 | PASS |

### Negative suite — every attack caught by the intended layer

| # | attack | caught by |
|---|---|---|
| N1 | one wrong output entry $\bar C_{11}$ | Freivalds pin (A: `lin#50`, B: message-sum) |
| N2 | junk in a padded row of $\bar A$ | T2 row mask (A: `lin#61`) |
| N3 | **inner-dim smuggling** ($\bar A_{1,k+1},\bar B_{k+1,1}$ set, $\bar C$ fixed up) | T2 column mask (A: `lin#72`) |
| N4 | gappy indicator $(1,0,1,\dots)$ | T1 monotonicity |
| N5 | non-boolean indicator $\gamma_i=2$ | T1 booleanity |
| N6 | forged fold polynomial that vanishes on all message points | **column audit** (B: `quad col58`) |
| N7 | tampered opened column | **Merkle** (B: `merkle b1 col34`) |
| N8 | aux computed against a different challenge | fold mismatch (A: `lin#50`) |

**N3 is the headline.** A dedicated check compiles the same tampered witness with
masks off (`no_masks=True`) and confirms **Freivalds alone ACCEPTS** it — the
committed matrices genuinely satisfy $\bar C=\bar A\bar B$ — while the full compile
REJECTS. This is the empirical proof that the T2 masks are load-bearing, exactly
the §12.3 argument, now executed.

### Zero-knowledge smoke test (beyond the 31)

- Same witness, two ZK sessions → opened columns differ (the random pad hides).
- Two different true dimensions $(2,2,2)$ and $(5,5,5)$ sampled to the same
  $\sigma=(8,8,8)$ → **byte-identical claim shape, variable layout, and row
  counts** — the indistinguishability the ZK theorem asserts, at the mechanical
  level.

### Sampling theory — formulas verified numerically, not just derived

- GEO $\mathrm{TV} = 1-\alpha^k$ and UNI $\mathrm{TV}=k/n_0$: exact to $10^{-12}$.
- **WINDOW optimality (U2):** overshoot $1.500$ = converse bound $1.500$ — the
  sliding-window mechanism meets the local-privacy lower bound with equality, and
  GEO at the same adjacent privacy pays exactly $2\times$ ($3.00$ vs $1.50$).
- **Coupling bound (U1):** exact product TV $0.8750 = 1-\alpha^3$ for three
  entities at distance 1 — the bound is tight, and the old union bound's vacuous
  $1.5$ is replaced.
- **One-draw rule:** re-sampling advantage $0.50 \to 0.999$ over 10 draws (the min
  attack), confirming why $\sigma$ is drawn once.

## Files

| file | role | ~lines |
|---|---|---|
| `field.py` | Goldilocks arithmetic, PRF challenges, ZK pad PRG | 60 |
| `rs.py` | Reed–Solomon row encoding (coset LDE, rate 1/4) | 70 |
| `merkle.py` | column-hash Merkle tree, open/verify | 40 |
| `claims.py` | claim compiler: `env_matmul` (T1+T2+Freivalds), `hidden_wire` (T8) | 190 |
| `witness.py` | witness generation + attack injection + Layer-A checker | 130 |
| `sampling.py` | grids, BUCKET/UNI/GEO/WINDOW, exact TV/cost, one-draw | 90 |
| `ligero.py` | Layer-B prover + verifier (commit/fold/open/verify, blinding) | 270 |
| `run_checks.py` | the gate | 210 |

## Faithful simplifications (documented, not swept under the rug)

These are places the prototype abstracts VerInf; none affects what the checks
validate, and each is a known lift for Phase 2.

1. **Toy code parameters.** $\ell=8,\kappa=16,\nu=64$ (rate 1/4, as VerInf) vs.
   VerInf's $8192/16384/65536$. Same structure, smaller.
2. **BLAKE2b** stands in for BLAKE3 (a hash swap, isolated in `field.py`).
3. **Field-level matmul, no rescale.** The prototype proves $\bar C=\bar A\bar B$
   over $\mathbb F$ directly; the fixed-point rescale + range-lookup block is
   existing VerInf machinery with nothing architecture-specific to validate, so
   it is out of Phase-1 scope (would be Phase 2/3).
4. **T3/T4/T6 (routing/surprisal/RMSNorm) not exercised.** Phase 1 covered the
   two genuinely-new gadgets (T1, T2) plus T8; T3 is a `LinCombClaim`, T4 a
   `HadamardClaim`, T6 linear — all existing claim shapes, scheduled for Phase 3
   with LogUp.
5. **$s_{\mathrm{op}}$ from a hash of the phase-1 witness** rather than from the
   round-1 Merkle root, i.e. commit-before-challenge is modeled by binding to the
   committed values directly. The worked example in construction.tex §12 already
   demonstrates the root-based ordering; the prototype's Layer-B soundness (fold +
   audit) is independent of this choice.
6. **Direct arithmetization notes** (in `claims.py`): T2's $w=(1-\gamma)\circ v$
   is committed as $m=\gamma\circ v$ with the pin $\theta^\top v = \theta^\top m$
   (one clean Hadamard); T1's monotonicity uses a shifted copy with linear ties.
   Both are equivalent to the tex and cheaper to compile.

## Phase 2 readiness

`field.py` and `rs.py` are usable as **reference implementations** for the Rust
verifier's field/RS layer (differential-test target). The claim compiler's
constraint forms (`Lin`, `Quad`) map directly onto VerInf's linear-band /
quadratic-descriptor representation. Recommended Phase-2 first step, once a GPU is
rented: port `IndicatorClaim` (T1) + `MaskedZeroClaim` (T2) into
`prover/claims.py` + `verifier/src/handlers.rs`, differential-tested via the
repo's `_rust_verify.py`, then wrap a real Llama matmul. Everything upstream of
that (envelope model-builder, sampling module) is already prototyped here and
transfers directly.

## Open items (unchanged from the plan)

- Choose the target envelope / model family (policy knob).
- The cost-constrained optimal sampling mechanism between the local (WINDOW) and
  global (P1) regimes — the small LP of construction.tex §11.
- The SiLU sign-at-zero edge case (upstream-worthy VerInf fix found during this
  work).
