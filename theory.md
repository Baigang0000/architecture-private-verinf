# Architecture Hiding in VerInf

> Historical working note. This file retains an earlier project snapshot,
> including its task lists and provisional claims. See the
> [current README](README.md) for implemented scope and reproducible commands.

> November 10 theory review: repaired adaptive prefix reads in T9 with an exact
> switching-network relation and CPU implementation; corrected WINDOW at the
> cap; derived compatibility closure and increasing-cost sampling optimality.
> Current checks: 31 original checks, 79 standard unittest methods (82 with the
> native bridge), and 12 compile-parity cases. See [review](docs/11-project-review-and-next-steps.md),
> [exact reads](docs/12-exact-private-prefix-reads.tex), and
> [sampling/cost proofs](docs/13-compatible-sampling-and-cost.tex).

> November 4 engineering result: Section 6 is sufficient for experiments, but the scalar private-memory backend is not cost-competitive in the implemented toy circuits. An executable BLAKE3 gadget and padded arithmetic proofs now support a reproducible comparison. Keep fused padding as the implementation baseline; investigate coarse tensor kernels for the budget design. See [the comparison](docs/10-budget-vs-padding-engineering.md). That gate had 31 original checks plus 49 unittest methods.

> Updated 2026-10-21: fused rescaling and a concrete reusable-model/private-execution relation are derived in Sections 6-7 below and in both PDFs. Thirteen additional CPU tests exercise these derivations through a transparent checker, not a new ZK backend. Earlier implementation results: 31 original checks, 30 added tests and 12 native parity cases. See [doc 07](docs/07-cpu-integration-and-normalization.md) for normalization and native integration. Historical 13-model figures are unreproduced; T9 retains every expert's weight cost. GPU work remains open.

The submission source is [main.tex](IACR_writeup/main.tex), with included proof appendices; see the [submission roadmap](IACR_writeup/SUBMISSION_ROADMAP.md). This note summarizes the expanded construction in [construction.tex](construction.tex).
The formal definitions, proofs, parameter bounds, and cost calculations are
given there.

## 1. Motivation

VerInf uses a Ligero-style zero-knowledge argument to prove language-model
inference. Although the witness hides the model weights and activations, the
public claim list reveals operation dimensions. A claim such as

\[
\texttt{matmul}(m=S,k=4096,n=11008)
\]

may therefore identify the model architecture. The objective is to hide these
dimensions without replacing the underlying proof system.

## 2. Fixed-envelope construction

The protocol publishes an architecture envelope

\[
\mathcal E=
(L_{\max},D_{\max},D^{\mathrm{ff}}_{\max},H_{\max},
E_{\max},V_{\max};\text{profile})
\]

and compiles every admissible model at that public shape. True dimensions are
represented by committed step vectors
\(\gamma=(1,\ldots,1,0,\ldots,0)\), whose Hamming weights encode the hidden
sizes.

For a matrix multiplication \(C=AB\), the matrices are zero-padded to the
envelope shape. A Freivalds check verifies the padded product, while masked
random projections verify that entries outside the hidden active dimensions
are zero. The masking checks are necessary: Freivalds alone verifies the
padded product but does not prove that computation was confined to the region
specified by the step vectors. The resulting soundness error for this component
is

\[
5\left(\frac{2}{q}-\frac{1}{q^2}\right)
+\varepsilon_{\mathrm{Ligero}}.
\]

The construction extends to the full model as follows:

- Operations that preserve zero padding require no modification.
- Padded intermediate values that are multiplied by zero downstream are
  permitted only when that neutralization is explicitly verified.
- Argmax, lookup, and dimension-dependent operations use masking, biasing,
  multiplexing, or witness-derived constants (T3--T6).
- Dense and MoE layers share one public skeleton; hidden selectors encode the
  actual layer type and wiring (T7--T8).
- Expert execution uses sorted-expert indexed-weight matmuls (T9): one
  feed-forward trace in expert-sorted order, with blocks bound to their
  experts' weights by prefix-sum Freivalds. Block sizes and boundaries remain
  witness values.
- Unused layers implement exact identity transformations, hiding the true depth
  within \(L_{\max}\).

The construction preserves VerInf's four-round protocol. Theorem Z states that
two models satisfying the same envelope produce computationally
indistinguishable verifier views, except for information explicitly revealed by
the public outputs \(\hat U_0\) and \(\hat U_1\). This guarantee also requires
prover execution time to depend only on the public envelope and context length.

The principal cost is padding to the envelope. In the worked Llama-2-7B
example, the estimated proof overhead is approximately \(2\)--\(3\) times the
native proof. With T9, hiding dense versus MoE structure no longer multiplies
the feed-forward activation term by \(E_{\max}\). All expert weights and
the expert projections and exact private-read network remain. The old
\(1.15\times\) trace estimate relied on an unbound projected read and is
withdrawn. Total estimates need recomputation with exact reads and fusion. The
envelope floor applies to statement-compiled, trace-committing arguments
under a chosen trace representation; it does not lower-bound root digest
bytes or forbid the representation changes in Sections 6-7.

## 3. Randomized shape sampling

The fixed envelope provides the strongest size privacy but charges every model
for the maximum shape. Randomized shape sampling provides an intermediate
privacy--cost trade-off. Each hidden size \(m_e\) is placed on a public grid,
and the prover samples one public size

\[
m_e\leq\sigma_e\leq g_B.
\]

The sampled profile \(\sigma\) is fixed at model onboarding, stored with the
weight commitment, and reused in every proof. Re-sampling is prohibited because
repeated observations reveal the true bucket: under
\(\mathrm{GEO}(\alpha)\), the distinguishing advantage after \(T\) independent
draws is at least \(1-\alpha^{kT}\) for buckets at distance \(k\).

The principal mechanisms are:

| Mechanism | Sampling rule | TV distance at bucket distance \(k\) | Cost behavior |
|---|---|---:|---|
| BUCKET | Deterministic rounding | \(1\) for distinct buckets | Lowest cost; reveals the bucket |
| UNI | Uniform over admissible buckets | \(k/n_0\) | Strong hiding but cap-dependent cost |
| \(\mathrm{GEO}(\alpha)\) | Geometric upward overshoot | \(1-\alpha^k\) | Constant-factor expected overhead under Lemma L5's condition |
| \(\mathrm{WINDOW}(W)\) | Uniform over the next \(W\) buckets | \(\min\{k/W,1\}\) | At most \((W-1)/2\) buckets of expected overshoot |

For independently sampled entities under GEO, the joint TV distance is bounded
by

\[
1-\alpha^K,
\qquad
K=\sum_e k_e.
\]

The privacy--cost frontier has a closed form. Let \(f(k)\) be the maximum
permitted TV distance between true buckets separated by \(k\). If \(f\) is
nondecreasing and concave, \(f(0)=0\), and \(f(k)\to1\), then the one-sided
mechanism minimizing expected bucket overshoot satisfies

\[
\Pr[G\geq k]=1-f(k).
\]

WINDOW and GEO are optimal for their respective linear and exponential leakage
profiles. Perfect privacy over all sizes forces the mechanism always to publish
the cap. More generally, a worst-pair TV bound \(\eta\) forces expected sampled
size at least \((1-\eta)g_B\).

Conditioned on \(\sigma\), the fixed-envelope zero-knowledge argument applies
at the sampled shape. Theorem \(Z'\) therefore bounds the verifier's
distinguishing advantage by

\[
1-\alpha^K+\operatorname{negl},
\]

apart from the public outputs. Earlier 7B/70B numerical savings are withdrawn
pending exact moment, compatible-profile, and expert-weight accounting.
Slot savings alone do not determine proof bytes, runtime, or peak memory.


### 3.1 Theory gaps closed in the November review

**Exact T9 reads.** A round-2 read vector is not bound by a projection already
known when it is chosen. The new construction routes source and query records
through a fixed network with Boolean switches committed in round 1. Final
queries equal their predecessor's address and every payload coordinate; a
backward chain reaches a valid source. This proves every read exactly without
another challenge round. The cost is
\(O((T+E)(d+1)\log^2(T+E))\) per prefix table, rather than the old claimed
linear read settlement. The isolated gadget and its single-indexed-matmul
composition pass honest/forged CPU Ligero tests. The complete three-product fixed-point composition is now proved in [doc 14](docs/14-t9-composition-proof.tex), and a combined CPU layer passes honest/forged Ligero tests with a small public quantized-SiLU graph. Native registry integration remains open.

**Compatible sampled shapes.** Publish a fixed public closure of raw sampled
caps. For MHA use \(H'=\max(H,\lceil D/d_h\rceil)\), \(D'=d_hH'\), with
aligned caps. Post-processing preserves the raw joint TV bound
\(1-\prod_e\alpha_e^{k_e}\). It can create correlations, which cost accounting
must retain. Sample privately once and persist the shape across the linked
model lifecycle; a public session identifier is not a secret random seed.

**Every increasing cost.** For any nondecreasing cost sequence \(c\), the
finite-domain frontier gives

\[
\mathbb E[c(J)]\ge c(i)+\sum_{k=1}^{B-i}
[c(i+k)-c(i+k-1)](1-f(k)).
\]

The clipped survival mechanism attains equality. Thus it is stochastically
minimal, and coordinatewise frontier mechanisms minimize increasing witness
cost after a monotone compatibility closure **within the independent raw
mechanism class**. This does not settle correlated randomized mechanisms.

**Exact cost moments.** Compute finite moments before evaluating a polynomial
cost, including second moments for squared widths and all expert weights.
For an unbounded geometric grid, a degree-\(p\) moment needs
\(\alpha\rho^p<1\); finite caps remain valid without this condition.
After compatibility closure, use the joint distribution or eliminate linked
coordinates. The complete statements and proofs are in the new companion notes.

## 4. Scope and status

Three optimality corners are now settled: the frontier theorem (worst-case TV
profiles and every increasing cost), universal decision-risk optimality of
one-sided GEO under a directional likelihood-ratio bound (not symmetric DP
or minimum architecture leakage), and
prior-aware catalog padding (per-entity Reed–Reiter transfer plus the exact
joint partition optimum). Not yet covered: a closed form for correlated
catalogs, randomized per-object schemes under mutual information, and
optimization of the grid itself. Practical deployment must also account for standardized model
dimensions, timing leakage, the public \(\sigma\) channel, and leakage from
genuine per-layer heterogeneity.

The CPU prototype passes all 31 listed checks, including the
inner-dimension-smuggling test. This validates the implemented constraints at
the tested scales but does not replace the formal proofs or a production-level
evaluation.

Supporting material:

- [construction.tex](construction.tex): complete construction and proofs;
- [phase1_report.md](phase1_report.md): prototype results;
- [docs/05-size-hiding-survey.md](docs/05-size-hiding-survey.md): related work
  and open problems.

## 5. Roadmap

Open work falls into two axes — reducing cost, and strengthening the
optimality claims — plus outstanding verification. Details for the cost items
are in [docs/04-depth-and-efficiency-directions.md](docs/04-depth-and-efficiency-directions.md);
for the optimality items, in the survey.

### 5.1 Reducing cost

| option | idea | expected effect | status |
|---|---|---|---|
| **E2: MoE sorted-block routing** | Sort tokens by assigned expert; bind each block to its weights; pad with empty blocks | Removes replicated activations, retains all expert weights; old 1.15 estimate withdrawn; exact read network adds logarithmic factors | **Repaired** with an exact CPU network reader; complete fixed-point composition proved and CPU-tested with a toy graph; native registry integration remains open |
| Batched masked projections | Fold all T2 checks into a single random pin | Constant factors; shorter ledger | **Adopted** (lemma in T2; ledger term collapses to \(3/q\)) |
| Mask scoping | Determine whether T2 is required only where a step vector feeds T3/T4/T6 | Possibly removes most mask checks | Analysis only |
| **E1: sparse commitments** | Sparse computation commitments as a possible backend for a private universal relation | Requires hiding code, addresses, dimensions and proof metadata; sparse support alone is insufficient | Budget-machine relation derived; efficient sparse backend remains open |
| **E3: committed wiring** | Certify hidden canonical code once, execute against its root | Replaces the coordinate envelope by a public program/storage capacity family | Concrete Merkle-RAM derivation and transparent dense reference in Section 7; ZK integration open |
| Lower bound | Fixed public layouts pay the largest represented trace in their anonymity set | Applies to the chosen trace representation, not Merkle-root byte length or every possible compiler | Retained, with scope clarified after fusion and budget compilation |

### 5.2 Toward optimality in an absolute sense

No single "absolute" optimum exists: an optimal mechanism is relative to
(i) the leakage measure, (ii) the prior assumption, and (iii) the cost
measure. The program is therefore to solve each defensible corner and prove a
matching floor.

| corner | formulation | status |
|---|---|---|
| Worst-case TV, no prior | Minimize expected overshoot subject to a TV profile \(f(k)\) | **Done** — the frontier theorem (construction.tex §2); closed form for concave \(f\) |
| Known population prior | Minimize mutual information \(I(\text{model};\sigma)\) subject to an overhead cap | Exact partition solver with reproducible two-model inputs; older 13-model numbers are archived and unreproduced. Per-entity padding is not jointly optimal even for product priors. Open: closed form for correlated catalogs and randomized schemes |
| Prior-robust | Directional ratio privacy and decision risk | GEO garbles to every mechanism in the class, so it minimizes optimal decision risk for every prior/loss. This is not minimum leakage or symmetric DP; finite WINDOW class membership depends on its edge and ratio parameter. |
| Grid design | Optimize the bucket boundaries themselves against the model population (Köpf-style dynamic programming) | Open — the grid is currently an assumed input |
| Compatible catalog padding | Publish a compatible dominating shape and minimize release entropy under each member's cost cap | Exact subset partition characterization with a public compatibility closure is derived; the pilot's maxima already satisfy its profile. |

Together with the lower bound of 5.1, these four corners are as close to an
absolute answer as the question admits: an optimal mechanism per assumption
set, and a floor no mechanism in the paradigm can beat.

### 5.3 Verification debt

- The per-operation sections (SiLU, RoPE, RMSNorm, softmax, MoE, surprisal,
  token binding) have not received an adversarial review pass.
- Local T3/T4/T6 semantics are tested; full native limb, range, and model-builder
  integration remains open. Sampling savings need full cost accounting and measurements.

## 6. Fused matmul and rescale: an exact local elimination

Let the public scale be \(s=2^r\), with retained signed output \(C\) and
unsigned remainder \(C_{\mathrm{low}}\). The old relation introduces a full
matrix, checks its product, and then ties every entry to the retained words:

\[
 C_{\mathrm{full}}=AB,\qquad C_{\mathrm{full}}=sC+C_{\mathrm{low}}.
\]

Instead define the virtual affine expression \(D=sC+C_{\mathrm{low}}\).
Keep \(u=\lambda^T A\), \(y=B\rho\), and \(p=u\circ y\), and check

\[
 \sum_t p_t=s\lambda^TC\rho+\lambda^TC_{\mathrm{low}}\rho.
\]

Commit the retained words before the random challenges. Every retained
assignment has exactly one extension satisfying the old entrywise ties:
\(C_{\mathrm{full}}=D\). Substitution therefore gives exact equivalence of
the projected constraints, for every fixed challenge. The error matrix is
still fixed before the challenges, and the Freivalds error remains
\(2/q-1/q^2\). This eliminates a variable; it does not weaken product testing.

Keep the low-word range \(0\leq C_{\mathrm{low}}<s\), the shifted signed
range \(0\leq C+2^{w-1}<2^w\), their ties and all lookup settlements.
If verified inputs satisfy \(|A_{it}|\leq a, |B_{tj}|\leq b\), sufficient
public conditions for integer lifting are

\[
 2^w<q,\qquad Kab+2^{r+w-1}<q.
\]

The residual between the integer product and \(D\) then has absolute value
below \(q\); field equality forces integer equality. Quotient/remainder
uniqueness gives floor rounding even for negative products. Without the
range or lifting conditions, the same field equation can admit incorrect
integer outputs. A padded product zero forces both retained words to zero.

For an eligible \(M\times N\) output, remove exactly \(MN\) witness slots
and \(MN\) linear ties. The six-slot rescale block becomes five slots; all
weights, range queries, Freivalds auxiliaries and padding checks remain.
The whole-witness saving is \(\sum_j M_jN_j/W_{\mathrm{old}}\), with batch
heads included where applicable. Row alignment must be recalculated from
the actual layout. Any independent consumer of the full product must also
be substituted soundly. This is adopted in theory; native integration is open.

## 7. A reusable model proof and a concrete private execution relation

The first proof certifies a model, while each subsequent proof certifies a
run of that same model. This requires authenticated program and memory
execution, rather than an output proof that merely mentions a model root.
The full equations and induction arguments are in
[the budget derivation](docs/09-model-certificate-and-budget.tex).

Fix a public policy, arithmetic profile, instruction set and workload/context.
One allowance \(b\) determines code length and a public power-of-two bank
capacity \(n_b\). This is a resource family \((b,n_b,4n_b)\), not a claim
that active operations bound every dormant expert weight. A separate storage
budget is possible if needed, but becomes another public leakage channel.

Onboarding proves knowledge of hidden architecture \(A\), weights \(W\),
canonical code \(P=\mathsf{Compile}(A)\), and salts opening

\[
 \Gamma=(C_A,R_P,R_M).
\]

It verifies the model grammar, code/weight consistency, capacity and arithmetic
profile, and any explicit model-authorization policy. Code terminates in HALT
and then canonical NOPs. Salts and formal commitment hiding are essential:
collision resistance alone does not hide low-entropy architectures. A typed
DAG compiler uses disjoint SSA result slices; induction over nodes proves
correctness if every admitted primitive expansion has been checked.

An important integration issue is that native VerInf commits encoded weight
**columns**, whereas private word loads require a raw-word tree. A one-time
bridge must prove that both roots encode the same weights, with a layout that
does not leak their dimensions. Persistent weights alone do not supply this.

For each request, start memory with four banks: certified weights, bound
inputs, zero workspace and zero outputs. Weights and inputs are read-only.
The initial root is built from their subtree roots without rescanning weights.
At every one of the \(b\) public clocks:

1. Authenticate the private instruction at that clock against \(R_P\).
2. Bind its sources/destination to a fixed register bank through private
   selectors; enforce the selected arithmetic, range or lookup relation.
3. Authenticate the old memory word at the private address against the
   current root. A STORE replaces precisely that leaf using the same siblings;
   it cannot write the immutable banks. A LOAD returns the authenticated word.
4. Enforce register updates, the new memory root and the halt flag. NOP is
   allowed only after HALT, and HALT must occur by the final clock.

All record encodings, hash paths, addresses, opcodes, intermediate roots and
halt time remain private witnesses. Operand muxes and product auxiliaries keep
the relation linear/quadratic. The baseline evaluates the fixed instruction
library at every step, including valid neutral operands for inactive lookups.
Final output cells are authenticated under the final root and tied to the
declared VerInf input/token/score predicate. A request id binds the statement;
it does not prove fresh physical execution of a deterministic calculation.

Joint knowledge extraction fixes the registered program and weights.
Induction over authenticated transitions then proves execution soundness:
divergence requires a proof failure or a commitment/hash collision. The
composed error is one setup error plus the sum of execution errors and the
binding/authentication errors. Adaptive multi-proof ZK and hiding commitments
give architecture privacy conditional on common budgets and permitted I/O,
provided keys, messages, scheduling and other visible metadata also match.
Reused roots remain linkable; outputs and host cache/timing logs remain
possible channels. Cryptographic ZK alone does not hide those host traces.

### Explicit costs and useful trade-offs

Let \(h_P=\lceil\log_2b\rceil\), \(h_M=\log_2n_b+2\). One code path,
one old-memory path and one prospective update per step give

\[
 Q_b=b[(h_P+2h_M)c_H+c_P+2c_V+c_{\mathcal U}]
       +C_{\mathrm{input}}+C_{\mathrm{final}}.
\]

These are actual hash and instruction circuit costs, not unit-cost hashes.
Thus the conservative baseline costs \(O(b\log b+b\log n_b)\) hash work
and can be much slower than vectorized native VerInf. Recursion can compress
a final proof without reducing prover work. The two-layer design has average
cost \(C_{\mathrm{setup}}/N+C_{\mathrm{exec}}\). Against an envelope
baseline that already reuses weights, it wins only if its online saving is
positive and \(N\Delta C_{\mathrm{online}}>\Delta C_{\mathrm{setup}}\).

The scalar compiler charges address preparation: an elementwise ADD/MUL
uses seven instructions; a rescaled length-\(K\) dot product uses \(6K+4\).
For the implemented dense toy, including initial vector construction and a
final sum, the exact count is

\[
 b(L,D)=LD(6D+4)+5D+6.
\]

Shapes \((2,8)\) and \((8,2)\) need 878 and 272 instructions; both can
use allowance 878. Their coordinate envelope \((8,8)\) needs 3374.
This is an instruction-count comparison for the same intended two-model
family, not a measured proof speedup. It does not promise to fit every model
admitted by the larger rectangle. Nested families can lose this advantage.
The trace floor still applies to the new representation.

Fixed-size tiles are a concrete next optimization: they amortize code fetches,
memory authentication and folding across many arithmetic operations, at the
cost of larger steps and boundary padding. Accumulate all inner-dimension
partials before rescaling: \(\lfloor(7+7)/8\rfloor=1\), but the two separate
floors sum to zero. The fused lemma belongs at the final reduction boundary.
Tile selection must minimize total hash, boundary, range and accumulator cost.

[Spartan/SPARK](https://eprint.iacr.org/2019/550),
[SuperNova](https://eprint.iacr.org/2022/1758), and
[HyperNova](https://eprint.iacr.org/2023/573) offer relevant computation
commitments and folding machinery. They do not automatically hide code
selection, memory access or verification-key choice, and their curve-based
instantiations change the hash-only assumption profile. The private relation
above is the target they would have to implement efficiently.

Random padding remains compatible: sample one allowance at onboarding and
reuse it. Conditional ZK gives total leakage bounded by the TV distance of
the two allowance distributions plus negligible terms. Multiple workload
budgets need a joint analysis. Native exposed-column refresh limits still
apply if that mechanism is used; private paths inside fresh ZK instead rely
on the new backend's adaptive multi-proof hiding. Refresh must link the same
model and keep the published resource policy unchanged.

Thirteen new CPU tests pass: five fused-algebra/cost/rounding tests and eight
budget-machine tests, including attack mutations. The dense reference agrees
with an independent plaintext evaluator and checks identical public layouts
for the crossed shapes. It exposes the witness locally and uses BLAKE2b as a
stand-in; it is **not a ZK proof**. Native fusion, full LLM compilation,
arithmetized hashes/instructions and measured crossover remain open.
