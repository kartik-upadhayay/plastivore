# STATE

**Rewritten every session. This is the handover.** If you are a new session,
read `../CLAUDE.md`, then this file, then start at "Next action".

Last updated: **2026-09-18** — **Phases 0, 1 and 2 complete. 83 tests pass.**

> ### GPU status
>
> Phase 2 used the GPU and **Layer A is now warm and cached** — the ESM-2
> matrix, the MPNN matrix and the geometry block are all in `var/cache.db`.
>
> **Phase 3 does not need the GPU** as long as that cache survives, because
> the spine reads Layer A from cache and recomputes only Layer B. The GPU is
> needed again if `var/` is deleted, or for the recompute button in Phase 6.

---

## Where the build is

| Phase | State |
|---|---|
| 0 — Repo and freeze | **done**, benchmark frozen and tagged |
| 1 — Foundation | **done**, `702fcad` |
| 2 — Models | **done**, `8cf482c`, 83 tests |
| 3 — **Spine green, the go/no-go** | **next** |
| 4-8 | not started |

---

## What works

**83 tests pass**, none skipped, none xfail:

```
$env:HF_HUB_OFFLINE=1
.venv\Scripts\python.exe -m pytest tests -q
```

### The measured numbers now reproduce through the production path

Verified this session, fully offline, on the real GPU:

| | measured | reference |
|---|---|---|
| FAST-PETase percentiles | 59.2 / 86.3 / 89.8 / 90.1 / 97.5 | identical |
| mean percentile | **84.6%** | identical |
| single mutants | 5,510 | identical |
| ESM-2 peak VRAM | **1.36 GiB** | identical |
| ESM-2 scan | 7.4 s | 7.1 s |
| MPNN vs committed fixture | **max abs delta = 0.0** | bit-identical |

### Phase 2 modules

| Module | Notes |
|---|---|
| `models/device.py` | Ladder on **measured** free VRAM at request time. Every rung below the first carries a banner |
| `models/esm.py` | Ported from the dry run. The per-position slice is load-bearing and is why peak is 1.36 GiB |
| `models/mpnn.py` | In-process. `augment_eps=0.0`, `k_neighbors` from the checkpoint, `max_length=20000` asserted, `residue_idx` by **absolute index 12** with shape assertion |
| `score/intrinsic.py` | **The only module that touches the cache** |

### Coverage asymmetry, now measured

- ESM-2: **290** positions (`esm_span` 1-290, read from SEQRES)
- ProteinMPNN: **262** scorable (265 resolved minus the 3 LEH tag residues)
- **28 positions ESM can score and MPNN cannot**

That is what `score/pareto.py` must intersect, and what it must report as
dropped for coverage.

---

## What is stubbed or absent

- `score/feedstock.py`, `score/pareto.py`, `score/combine.py` — **Phase 3**
- `score/stability.py`, `score/active_site.py` — Phase 4
- `lca/`, `validation/`, `export/`, `api/`, `cli.py`, `serve.py` — none exist
- `data/presets/*`, `data/lca_params.json`, `data/feedstock_model.json` — none
- `web/` — only `vendor/`. No `index.html`, CSS or JS
- `run.ps1`, `scripts/preflight.py` — do not exist
- `oxyanion_hole` is **deliberately empty** in the scaffold library. Do not
  fill it from memory; curate in Phase 4 with a citation or leave it empty

**No number in this repository is a pipeline output yet.** Layer A intrinsics
exist; nothing assembles them into a ranked shortlist.

---

## Next action

**Phase 3 — SPINE GREEN. This is the go/no-go.** Opus 5 at xhigh.

Done means exactly this prints a ranked table with **two objectives**, a
**Pareto-rank column** and an **interval CO2e column**, computed live from
cached intrinsics, with a provenance line naming the cache keys:

```
.venv\Scripts\python.exe -m plastivore.cli design --scaffold ispetase_wt `
    --feedstock data\presets\panipat.json --top-k 10
```

**and changing one feedstock number must visibly change the ranking.**

No active-site module, no gate, no HTTP, no UI at this point.
**If the spine is not green, everything after it is theatre.**

Build order: `types` for presets → `data/presets/panipat.json` →
`score/feedstock.py` → `lca/params.py` + `lca/model.py` → `score/pareto.py` →
`score/combine.py` → `cli.py`.

Non-negotiables for this phase:

1. **Everything in Phase 3 is Layer B.** No caching, **no memoisation**. The
   `layer_b_ms` jitter is evidence, not a defect.
2. **The Pareto front is computed over the INTERSECTION** of positions where
   all selected objectives are defined, and **reports how many candidates were
   dropped for coverage.** The intersection is 262, not 290.
3. **LCA output is an `Interval`, never a scalar.** `Interval` has no midpoint
   and raises if asked for one.
4. **The LCA regression identity must hold**, and belongs in `tests/`:
   `100,000 t/yr x (2.2-6.5 kg CO2e/kg) x (17-43%) = 37,400-279,500`
   → published `40,000-280,000 t CO2e/yr`.
5. **Every `ObjectiveScore` needs a non-empty caveat** — the type enforces it.
6. Monte Carlo uses a **fixed seed**, so a judge clicking twice gets the same
   interval.

---

## Live risks

- **The enrichment test may fail.** A scientific result, not a bug. 9.5/10 is
  about shipping a working, non-hardcoded app — **not a promise that the gate
  passes.**
- **ESM-2 cold start is 21.5 s** (7.6-8.6 s warm), not the 2.6 s previously
  documented (D-025). **Phase 5 must warm the model before the server starts
  listening**, or the first judge interaction pays 20 silent seconds.
- **The benchmark mixes assay axes.** `beneficial` rests on thermostability;
  `deleterious`/`neutral` on room-temperature activity. Disclosed in
  `CURATION-NOTES.md` and it **must reach the gate panel narration and
  `limitations.md`.** Still the most likely thing a sharp judge finds that is
  not already written down.
- **`R280A` and `W159H` are conflicted** — stability-beneficial,
  activity-neutral and activity-deleterious respectively.
- **Remembered numbers keep turning out wrong.** Phase 0 caught the LCC-ICCG
  transposition and D206N; Phase 2 caught three more (D-025). **Measure, then
  write it down, then pin it with a test.**
- **Beware generalising one tool's failure to the machine** (D-022). git-bash
  `curl` cannot resolve DNS here; PowerShell with Python `urllib` works.
- **The IDE auto-stages untracked files.** Commit with an explicit pathspec —
  `git commit --only -- <paths>` — and inspect `git diff --cached --raw` in a
  **separate** call first, never chained with `&&`.
- **Demo-day hardware** — projector, adapter, mains power. Note `powercfg`
  reports the scheme as **Balanced**, not High Performance; the GPU performed
  to spec anyway (7.4 s against 7.1 s), but check it before the demo.
