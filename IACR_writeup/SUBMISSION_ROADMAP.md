# Paper source and proof guide

## Canonical source

Edit **[main.tex](main.tex)** for the paper. It contains the body and every
proof appendix, with no external TeX inputs. Bibliographic records are in
[refs.bib](refs.bib). Build commands are in the [root README](../README.md).

[construction.tex](../construction.tex) is an expanded technical companion.
It overlaps the paper and adds constraint-level explanations; readers do not
need both documents to check the paper. Its imported TeX fragments are
separate sources. Changes to those fragments do not update `main.tex`.

## Reading map

| Location | Contents |
|---|---|
| Sections 1–2 | Motivation, transformer background, notation, and security setting |
| Section 3 | Envelope, fused rescaling, T1–T9 gadgets, and top-1 expert theorem |
| Section 4 | Envelope completeness, soundness, privacy, and representation bound |
| Section 5 | Shape disclosure, padding cost, and compatible shapes |
| Section 6 | Alternative reusable certificates and budgeted execution |
| Section 7 | Implementation scope and requirements for performance evaluation |
| Appendix A | Exact private reads, T9 composition, and cost ledger |
| Appendix B | Local bindings, envelope theorem proof, and fused-output details |
| Appendix C | Compatible sampling, increasing costs, finite moments, and catalog partition |
| Appendix D | Privacy experiment, soundness accounting, and geometric leakage |
| Appendix E | Operation preservation and range/table contracts |
| Appendix F | Private-machine compiler, authentication, security, and costs |

For a first review, focus on Sections 1–5 and the relevant proof appendices.
Section 6 and Appendix F describe a different execution representation; they
do not establish a faster implemented backend.

## Scope of the results

The envelope theorem is conditional on the declared profile's arithmetic,
range, table, and identity-extension contracts. A concrete deployed model
will need those contracts checked against its actual parameters and tables.

The soundness bounds apply per interactive attempt with independent uniform
challenges. Public-seed expansion and Fiat–Shamir require separate security
arguments. Privacy assumes joint commitment hiding, proof simulation, and
public-layout metadata, including appropriate cumulative opening limits for
persistent commitments.

T9 covers top-1 routing with one shared gate/up input prefix and a combined
input/Hadamard exact reader. The router and active-expert mask must constrain
the same routing bits. Its algebraic error is at most `(7T+7)/q`, plus the
auxiliary and underlying argument errors. Expert weights occupy `3Edf` slots
and routing uses `TE` bits; removing replicated activations does not remove
these costs. The CPU reference uses a small public quantized-SiLU graph.

The paper makes no full-model performance claim. Such claims will need native
integration, concrete security parameters and query counts, and matched
exact/envelope/sampled benchmarks with setup and online costs reported
separately. The implementation requirements are summarized in the root README.
