# STATE

**Rewritten every session. This is the handover.** If you are a new session,
read `../CLAUDE.md`, then this file, then start at "Next action".

Last updated: **2026-09-18** — Phase 0, first commit.

---

## Where the build is

**Phase 0 — REPO AND FREEZE.** In progress.

| Step | State |
|---|---|
| 0.1 `git init`; docs + memory skeleton, LICENSE, NOTICE, .gitignore, no code | **in progress** |
| 0.2 `docs/science/benchmark-protocol.md` committed before any data exists | not started |
| 0.3 Curate benchmark + `gate_criterion.json`, commit, tag `benchmark-frozen-v1` | not started |
| 0.4 `scripts/freeze_benchmark.py` writes `.sha256` and `.meta.json` | not started |
| 0.5 Move assets in; vendor ProteinMPNN; dry runs to `docs/science/prior-art/` | not started |
| 0.6 While internet exists: 3Dmol.js, font files, PDB structures | not started |

Phases 1-8 not started. Phase definitions are in `docs/product/PRD.md`.

---

## What works

Nothing in `src/` — there is no `src/` yet, deliberately. Phase 0 commits no
code, because the freeze proof requires that no scorer exists in the tree at
the benchmark commit (D-013).

What is **verified working** outside the repository, and must be reused rather
than rebuilt:

- **`.venv`** — torch 2.14.0+cu130, transformers 5.17.0, Python 3.14.
  **Do not rebuild.** See `ENVIRONMENT.md`.
- **ESM-2 650M** loads offline from the HuggingFace cache in 2.6 s.
- **ProteinMPNN in-process** — forward pass 0.573 s, output bit-identical to
  the cached CLI `.npz` (max abs delta = 0.0). Working call site is recorded
  verbatim in `ENVIRONMENT.md`.
- **`dryrun_score.py`** — ESM-2 masked-marginal scan. Works. Prints only, one
  hardcoded protein. Preserved as prior art, not extended in place.
- **`dryrun_mpnn.py`** — reads the precomputed `.npz`, ranks mutants. Works.
  Carries a hand-copied dict of ESM percentiles, which is exactly the kind of
  thing the real pipeline must not do.

---

## What is stubbed or absent

Everything else. Specifically, these do not exist yet and nothing should
pretend otherwise:

- `src/plastivore/` — the entire package
- `web/` — no scaffolding of any kind; greenfield
- `tests/` — no tests yet; `test_cache_boundary.py`, `test_numbering.py`,
  `test_mpnn_parity.py` and `test_gate_lock.py` are each required and each
  protects a non-negotiable
- `data/benchmark/known_variants.v1.jsonl` — **the next real deliverable**
- `data/scaffolds/library.json`, `data/presets/*`, `lca_params.json`,
  `feedstock_model.json`, `gate_criterion.json`
- `requirements.lock.txt` — written at Phase 1, frozen after final rehearsal
- `run.ps1`, `scripts/preflight.py`
- Documents under `docs/` created in this commit are **skeletons with the
  settled decisions captured**. Where a section depends on code or results that
  do not exist, it says so explicitly rather than inventing content. Those
  markers are the to-do list for later phases.

**No result has been produced by the pipeline, because there is no pipeline.**
No number anywhere in this repository is a pipeline output yet. The only real
numbers are the dry-run measurements in `PROJECT.md`, with their n=5 caveats.

---

## Next action

**Phase 0 step 0.2:** write and commit `docs/science/benchmark-protocol.md` —
curation rules and the pass criterion — **before any benchmark data exists.**

The ordering is the point (D-013). The protocol must be committed first so that
the criterion demonstrably was not chosen after seeing what would pass.

Then step 0.3: curate `data/benchmark/known_variants.v1.jsonl` at Opus 5 xhigh.
Target 25-30 entries: 5 FAST-PETase, 3 ThermoPETase, LCC-ICCG (F243I, Y127G,
and S238C-D283C as an epistatic pair), DuraPETase and HotPETase subsets, **plus
deliberate negatives: the triad knockouts S160A / D206N / H237A.** Negatives are
what make AUROC meaningful.

At that commit, **no file under `src/plastivore/score/` or
`validation/enrichment.py` may exist.** Then tag `benchmark-frozen-v1`.

---

## Live risks

- **The enrichment test may fail.** This is a scientific result, not a bug. If
  it does, it is presented as a real finding about the limits of evolutionary
  priors, exactly as the concept note predicted. Confidence of 9.5/10 is about
  shipping a working, non-hardcoded app — **it is explicitly not a promise that
  the gate passes.**
- **Numbering maps are the highest-consequence silent failure** (D-005). An
  off-by-one puts mutations at the wrong residues and quietly invalidates
  everything downstream, including the gate. `test_numbering.py` exists for
  this and must never be skipped.
- **Seven items in `OPEN-QUESTIONS.md`**, five of them needing a human. Each has
  a stated default, so none of them blocks the build.
- **Demo-day hardware** — projector, adapter, mains power, High Performance
  power plan. The 0.5 missing from the confidence number lives here, not in the
  code.
