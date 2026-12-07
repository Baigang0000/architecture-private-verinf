# Architecture-Private Verifiable Inference

Research write-up and CPU reference code by **Baigang Chen** for hiding model
architecture in VerInf-style inference proofs. A public envelope fixes the
proof layout; private dimension indicators, padding checks, and selectors bind
the computation to one hidden model. Shape sampling trades controlled
architecture leakage for lower padding costs.

**Start with the [paper (PDF)](IACR_writeup/main.pdf).** It contains the main
results and full proof appendices. This repository also provides executable
small-instance checks, sampling and catalog tools, and an initial native
VerInf integration. It does not demonstrate full-model architecture-private
inference or end-to-end performance gains.

## Read the write-up

| Material | Purpose |
|---|---|
| [Main paper](IACR_writeup/main.pdf) / [LaTeX source](IACR_writeup/main.tex) | Canonical manuscript: envelope construction, top-1 expert execution, privacy/cost results, budgeted execution, and proof appendices |
| [Expanded construction](construction.pdf) / [LaTeX source](construction.tex) | Optional constraint-level explanations and longer derivations |
| [Paper guide](IACR_writeup/SUBMISSION_ROADMAP.md) | Source ownership, section map, and scope of the claims |
| [Technical notes index](docs/README.md) | Supporting derivations and historical reports |

For a first review, read main Sections 1–5. Section 6 studies an alternative
budgeted execution relation. Consult the main appendices for proofs and the
expanded construction when more detail is useful. Do not concatenate the PDFs.

## What is implemented

| Component | Current evidence | Scope |
|---|---|---|
| Dimension indicators, padding, and hidden wiring | Honest and adversarial CPU constraint/proof checks | Small reference instances |
| Top-1 expert execution (T9) | Combined gate/up/down layer, exact private reads, ranges, and tampering tests | A small public quantized-SiLU graph; no native full-model integration |
| Fused fixed-point products | CPU padded dense arithmetic with Ligero proof checks | Native fused rescaling still needs integration |
| Shape sampling and catalog padding | Exact finite-cap checks, compatible-shape accounting, subset partition solver | Supplied pilot shapes and explicit cost proxies |
| Hidden-width normalization | Integer reference checks and a public-cap range audit | No complete native hidden-width normalization path |
| Native VerInf bridge | Python/Rust constraint parity for T1/T2 and padded matmul | Does not exercise CUDA or the full native protocol |
| Budgeted execution | Transparent dense-machine checker and authentication circuit counts | No budget-machine ZK backend or full-model benchmark |

The theory uses independent uniform challenges in an interactive protocol.
The code's seeded challenge generation supports reference execution and parity
checks; it does not establish the separate public-seed or Fiat–Shamir security
arguments. Architecture privacy also depends on hiding commitments, cumulative
opening limits, and public-layout metadata as stated in the paper.

## Quick start: CPU checks

Use Python **3.10 or newer**, and run commands from the repository root.
The standard suite needs no GPU, model checkpoint, Rust installation, or
third-party Python package. The bundled `VerInf/` sources are included as
ordinary files, so no submodule initialization is needed.

```sh
git clone https://github.com/Baigang0000/architecture-private-verinf.git
cd architecture-private-verinf
python -B prototype/run_cpu_checks.py
```

On systems where Python is named `python3`, substitute it for `python`.

The suite runs **31 original checks and 79 unittest methods**. The native
BLAKE3 differential test skips when the optional package is absent; install it
to exercise that check too:

```sh
python -m pip install -r prototype/requirements-cpu.txt
python -B prototype/run_cpu_checks.py
```

The complete standard suite passed locally on December 6, 2026, with the
optional BLAKE3 package available. These checks exercise correctness and known
forgery cases; they are not an independent security audit.

## Reproduce the pilot and cost analysis

```sh
# Exact deterministic partition of the supplied two-model catalog.
python -B prototype/catalog_padding.py --output prototype/results/catalog_pilot_results.json

# Check public-cap normalization ranges using bundled VerInf definitions.
python -B prototype/pilot_envelope.py

# Compare toy dense padding with scalar authenticated execution.
# Requires the optional BLAKE3 package installed above.
python -B prototype/compare_constructions.py --repeats 3 --prove-padding
```

Inputs are [catalog_pilot.json](prototype/catalog_pilot.json) and
[envelope_pilot.json](prototype/envelope_pilot.json). The catalog contains
Llama-2-style 7B/13B dense MHA shapes; it does not download or validate real
model weights. Results are written to `prototype/results/`; the comparison
also regenerates [the engineering report](docs/10-budget-vs-padding-engineering.md).
These commands overwrite their corresponding result files.

Catalog ratios measure a **weight-slot proxy**. Comparison timings measure
transparent CPU work and, where enabled, the padded arithmetic subsystem's
Ligero proof. They do not measure an architecture-private LLM proof. Historical
13-model catalog figures lack their original inputs and are not current results.

## Optional Python/Rust parity checks

Install a Rust toolchain and the optional Python dependency, then run:

```sh
python -m pip install -r prototype/requirements-cpu.txt
cargo build --manifest-path VerInf/verifier/Cargo.toml --locked --bin compile_difftest
python -B prototype/run_cpu_checks.py --native
```

This adds three unittest methods and 12 compile-parity cases and writes
`prototype/results/native_compile_parity.json`. To run the bundled Rust tests:

```sh
cargo test --manifest-path VerInf/verifier/Cargo.toml --locked
```

The upstream CUDA prover has separate dependencies and model requirements;
see [VerInf's README](VerInf/README.md). Its reported performance belongs to
upstream VerInf, not this architecture-private extension.

## Build the PDFs

Use TeX Live or MiKTeX with `pdflatex`, `bibtex`, and the LLNCS class/style.
From the repository root:

```sh
cd IACR_writeup
pdflatex -interaction=nonstopmode -halt-on-error main.tex
bibtex main
pdflatex -interaction=nonstopmode -halt-on-error main.tex
pdflatex -interaction=nonstopmode -halt-on-error main.tex
cd ..
pdflatex -interaction=nonstopmode -halt-on-error construction.tex
pdflatex -interaction=nonstopmode -halt-on-error construction.tex
```

Build `construction.tex` from the root so its relative inputs resolve.
Edit `IACR_writeup/main.tex` for the paper: its appendices are inlined, so
editing `docs/*.tex` or the older TeX fragments does not update the main paper.
Both PDFs are included for readers who do not have LaTeX installed.

## Code and source map

| Path | Contents |
|---|---|
| `prototype/claims.py`, `witness.py`, `ligero.py` | CPU constraints, witnesses, and reference proof protocol |
| `prototype/private_reads.py`, `sorted_experts.py`, `t9_layer.py` | Exact private reads and top-1 expert execution |
| `prototype/sampling.py`, `sampling_accounting.py`, `catalog_padding.py` | Shape mechanisms, compatibility/cost analysis, and catalog partitioning |
| `prototype/normalization.py`, `padded_dense.py` | Padding-sensitive normalization and fused dense arithmetic |
| `prototype/budget_reference.py`, `blake3_circuit.py`, `compare_constructions.py` | Budget-machine reference and authentication cost comparison |
| `prototype/test_*.py`, `run_checks.py` | Regression and adversarial checks |
| `VerInf/` | Bundled upstream sources with local T1/T2 integration; see [provenance](UPSTREAM.md) |
| `docs/`, root historical reports | Supporting notes and development history; the paper and this README define current claims |

## Work needed for a full-model implementation

We will need to connect shared architecture indicators, native fused rescaling,
hidden-width normalization, and the T9 router/activation/range interfaces in the
model compiler. A concrete model will need its arithmetic and table contracts
checked. Performance evaluation will need matched security parameters and
separate registration, online time, proof-size, and memory measurements.

A budgeted backend will additionally need a model-registration proof and a
native commitment bridge. The scalar machine here is a correctness reference;
an efficient backend will need authenticated tensor operations that preserve
matrix-level batching. These requirements are not implemented features.

## Attribution

This project builds on [JamesPetrie/VerInf](https://github.com/JamesPetrie/VerInf).
[UPSTREAM.md](UPSTREAM.md) records the bundled revision and local modifications.
The upstream source snapshot retains its attribution; this repository does not
assign a new license to it.
