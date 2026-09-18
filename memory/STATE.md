# STATE

**Rewritten every session. This is the handover.** If you are a new session,
read `../CLAUDE.md`, then this file, then start at "Next action".

Last updated: **2026-09-18** — **Phases 0 and 1 complete. 58 tests pass.**

> ## ⚠ THE NEXT PHASE NEEDS THE GPU
>
> Phases 0 and 1 used **no GPU at all** — stdlib and numpy only. **Phase 2 is
> the first phase that needs it.** The laptop has been running in power-saving
> mode with the GPU off, so **ask before starting Phase 2** and wait for
> confirmation that it is on, the machine is on mains, and the Windows power
> plan is pinned to **High Performance**.
>
> A 100 W TGP laptop GPU throttles hard on battery: the measured 7.1 s ESM-2
> scan becomes roughly 40 s, which looks exactly like a software problem and
> is not.

---

## Where the build is

| Phase | State |
|---|---|
| 0 — Repo and freeze | **done**, 8 commits, benchmark frozen and tagged |
| 1 — Foundation | **done**, `702fcad`, 58 tests pass |
| 2 — Models | **not started. NEEDS GPU — ask first** |
| 3 — Spine green (go/no-go) | not started |
| 4-8 | not started |

---

## What works

**58 tests pass**, none skipped, none xfail:

```
.venv\Scripts\python.exe -m pytest tests -q
```

### Phase 1 modules, all stdlib + numpy

| Module | What it does |
|---|---|
| `version.py` | `SCORER_VERSIONS`, `LAYER_A_SCORERS`. `scorer_version()` raises rather than defaulting |
| `errors.py` | Six exceptions, each replacing a named silent failure, each carrying specifics |
| `hashing.py` | Raw-byte file hashing, sequence canonicalisation, `cache_key()` |
| `types.py` | `Interval` (no midpoint), `ObjectiveScore` (caveat required), `FeedstockSpec` (field names are the pollution source of truth), `Scaffold`, `BenchmarkVariant`, `RankedVariant` |
| `config.py` | Paths from the repo root, device ladder config, stated tolerances |
| `cache/store.py` | `CacheStore`, `@cached`, `detect_pollution`. SQLite + blobs under `var/` |
| `cache/provenance.py` | The provenance panel's data source; integrity verification |
| `registry/structures.py` | `parse_pdb_chain`, `build_numbering_map`, `check_mutations`, `geometry` |
| `registry/scaffolds.py` | Library loading, validated at load time, drops what it cannot verify |

### Verified facts now asserted in code, not assumed

- **6EQE**: 265 CA, author 29-293, no internal gaps, coverage `(29, 290)`,
  excluded `(291, 292, 293)` whose residues really are `LEH`, triad
  type-checks S160=S / D206=D / H237=H.
- **`author_offset = 0` is verified from the 6EQE `DBREF` records**, which map
  PDB 1-290 to UniProt 1-290. A property of this deposition, not a general
  fact.
- **All 27 IsPETase benchmark mutations** match chain A; **all four LCC
  entries** match 4EB0.
- **8GU5 raises** under 6EQE numbering, and no offset of 0/27/28 recovers it.

### Environment additions

- **pytest 9.1.1** installed; **`plastivore` installed editable** via
  `pyproject.toml`, so `import plastivore` and `python -m plastivore...` work
  from anywhere.
- **`requirements.lock.txt` written** (not yet frozen — that happens after the
  final rehearsal). torch 2.14.0+cu130 intact.

---

## What is stubbed or absent

- `src/plastivore/models/` — **the whole of Phase 2.** `device.py`, `esm.py`,
  `mpnn.py` do not exist.
- `src/plastivore/score/`, `lca/`, `validation/`, `export/`, `api/`, `cli.py`,
  `serve.py` — none exist.
- `web/` — only `vendor/` (3Dmol, fonts, licences). No `index.html`, CSS or JS.
- `data/presets/*`, `lca_params.json`, `feedstock_model.json` — none exist.
- `run.ps1`, `scripts/preflight.py` — do not exist.
- `oxyanion_hole` in the scaffold library is **deliberately empty**: no source
  consulted states its residues for IsPETase. Curate in Phase 4 with a
  citation, or leave it empty. Do not fill it from memory.

**No number in this repository is a pipeline output.** There is still no
pipeline. The only measured numbers are the dry-run figures in `PROJECT.md`
(with their n=5 caveats) and the structural facts above.

---

## Next action

**Phase 2 — MODELS.** Opus 5 at xhigh. **Ask about the GPU first.**

Order: `device.py` ladder → `esm.py` → `mpnn.py` → `score/intrinsic.py`.

Things Phase 2 must get right, all already written down:

1. **`augment_eps = 0.0`.** The ProteinMPNN default of `0.05` adds coordinate
   noise, which makes results non-deterministic and **makes the cache lie** —
   destroying the recompute demonstration.
2. **`k_neighbors` from `checkpoint['num_edges']`** (= 48). Never hardcode.
3. **`StructureDatasetPDB(..., max_length=20000)` and assert `len(dataset) == 1`.**
   The default of 100 silently discards a 265-residue protein.
4. **`tied_featurize` returns 20 values; `residue_idx` is index 11 of the tail.**
5. **Preserve the dry run's per-position slice** in `esm.py`. Never
   materialise full `(B, L, vocab)` fp32 logits — that is why peak memory was
   1.36 GiB of 7.9 GiB rather than an OOM.
6. **`local_files_only=True`**, and raise `ModelWeightsMissing` naming the
   cache path rather than reaching the network.
7. **`tests/test_mpnn_parity.py` before `mpnn.py` is trusted**, against
   `tests/fixtures/mpnn/6eqe_unconditional.npz`. Measured max abs delta = 0.0.

The verbatim working call site is in `ENVIRONMENT.md`. `score/intrinsic.py` is
the **only** module allowed to touch the cache.

---

## Live risks

- **The enrichment test may fail.** A scientific result, not a bug. Confidence
  of 9.5/10 is about shipping a working, non-hardcoded app — **it is
  explicitly not a promise that the gate passes.**
- **The benchmark mixes assay axes.** `beneficial` rests on thermostability;
  `deleterious`/`neutral` on room-temperature hydrolytic activity. Disclosed
  in `data/benchmark/CURATION-NOTES.md` and it **must reach the gate panel
  narration and `docs/science/limitations.md`.** Still the most likely thing a
  sharp judge finds that is not already written down as a limitation.
- **`R280A` and `W159H` are conflicted** — stability-beneficial,
  activity-neutral and activity-deleterious respectively. Each appears once.
- **Beware generalising one tool's failure to the machine** (D-022). git-bash
  `curl` cannot resolve DNS here; PowerShell with Python `urllib` downloads
  fine. This produced a wrong conclusion once and handed the director work he
  did not need to do.
- **The IDE auto-stages untracked files.** An early commit captured eight
  unintended files and a ProteinMPNN **gitlink**. **Commit with an explicit
  pathspec — `git commit --only -- <paths>` — and inspect
  `git diff --cached --raw` in a SEPARATE call first**, never chained with
  `&&`, because a chained check cannot be read before the commit fires.
- **Demo-day hardware** — projector, adapter, mains power, High Performance
  power plan. The missing 0.5 lives here, not in the code.
