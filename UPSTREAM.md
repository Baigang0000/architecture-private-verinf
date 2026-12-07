# Bundled VerInf source

The `VerInf/` directory contains a source snapshot of
[JamesPetrie/VerInf](https://github.com/JamesPetrie/VerInf), based on commit
[`530283ad3eaf43f80b273e75540eb01c67075c55`](https://github.com/JamesPetrie/VerInf/commit/530283ad3eaf43f80b273e75540eb01c67075c55).

The snapshot is included as ordinary files so the CPU range audit and optional
Python/Rust parity checks work after a normal clone. Upstream Git history,
local dependency caches, and build outputs are not part of this repository.
The current repository also omits `.tex` files, including the upstream arXiv
preamble; upstream paper-building tools therefore require the original sources.

Local integration changes relative to that revision:

- `prover/architecture_claims.py`: dimension indicators and masked-zero claims,
  reference constraints, challenge sampling, and auxiliaries.
- `prover/claims.py`: serialization support for the added claim types.
- `verifier/src/handlers.rs`: Rust handlers for the corresponding constraints.
- `verifier/src/bin/compile_difftest.rs`: support for native compile-parity checks.
- `.gitignore`: excludes the workspace-local Cargo cache.

Upstream documentation, model demos, and performance measurements describe
VerInf itself. They do not establish performance or complete integration of
this repository's architecture-private construction. The first-party CPU
reference and tests are in `prototype/`.

No standalone license file was present in the bundled upstream revision. The
snapshot retains its attribution; no new license is assigned to upstream code
by this repository.
