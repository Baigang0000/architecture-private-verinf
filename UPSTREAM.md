# VerInf fork and pinned dependency

`VerInf/` is a Git submodule of
[Baigang0000/VerInf](https://github.com/Baigang0000/VerInf), a fork of
[JamesPetrie/VerInf](https://github.com/JamesPetrie/VerInf). The initial
architecture-private integration is based on upstream commit
[`530283ad3eaf43f80b273e75540eb01c67075c55`](https://github.com/JamesPetrie/VerInf/commit/530283ad3eaf43f80b273e75540eb01c67075c55).

The migration pins integration commit
[`0cc2cfe03b1cfee91f58d388d162b9a1bda527bb`](https://github.com/Baigang0000/VerInf/commit/0cc2cfe03b1cfee91f58d388d162b9a1bda527bb)
on the fork's `architecture-private` branch. The parent repository's gitlink
is authoritative for the revision used by any later project commit;
`git submodule status VerInf` shows the checked-out revision.

Clone with `--recurse-submodules`, or initialize an existing clone with
`git submodule update --init --recursive`. This retrieves the recorded commit,
not an automatically selected upstream release. The fork retains upstream
Git history and sources. Our paper's PDF-only distribution policy applies
only to manuscript sources in the parent project.

In the development workspace, `VerInf`'s `origin` points to our fork and
`upstream` points to JamesPetrie/VerInf. New clones receive `origin`; add
`upstream` when preparing to incorporate upstream changes. See the
[development workflow](README.md#working-on-verinf) for commit and push order.

Initial integration changes relative to the upstream base:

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

No standalone license file was present in the upstream base revision. The
fork retains its attribution; no new license is assigned to upstream code
by this repository.
