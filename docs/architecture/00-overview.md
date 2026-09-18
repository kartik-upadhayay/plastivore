# 00 — ARCHITECTURE OVERVIEW

The shape of the system and why it has that shape. Read this before the other
architecture documents; each of them assumes it.

---

## One sentence

A feedstock spec goes in over HTTP; a Pareto-ranked shortlist of engineered
enzyme variants comes out, each carrying a full sequence, mutated positions, a
stability proxy, an active-site verdict and a CO2e interval — with every
displayed number recomputed live and annotated with its own provenance.

---

## The four stages

The concept note commits to four stages, and the code is organised to match, so
that the narration during the demo maps one-to-one onto the module tree.

| Stage | What it does | Where it lives |
|---|---|---|
| **1 Retrieval** | Scaffold library of characterised PET hydrolases; solved structures only | `registry/` |
| **2 Generation** | Protein language model scans the mutational landscape; combinatorial variants assembled from top singles | `models/esm.py`, `score/combine.py` |
| **3 Prediction** | Stability, active-site integrity, feedstock fit; ranked as a Pareto front, not a scalar | `score/` |
| **4 Translation** | Life-cycle model gives energy and CO2e avoided per tonne, as intervals | `lca/` |

Two things sit across all four and are the reason the architecture is not
simply a script:

- **`validation/`** — the gate. Runs before anything novel is displayed, and
  holds a token without which the design endpoint refuses to answer.
- **`cache/`** — the Layer A store, and the enforcement of the boundary that
  makes "live, not hardcoded" a checkable property rather than a claim.

---

## The one idea that determines everything else

> **Layer A (intrinsic, cacheable):** any tensor that is a pure function of
> *(sequence, structure, model weights, model parameters)* and nothing else —
> the ESM-2 `(L, 20)` matrix, the MPNN `(L, 21)` matrix, structural geometry.
>
> **Layer B (derived, never cached, recomputed every request):** everything
> downstream of any judge-adjustable input — feedstock fit, objective assembly,
> non-dominated sorting, top-k, the LCA Monte Carlo, every rendered number.

**Caching a model's forward pass over a fixed sequence is engineering. Caching
an answer to a judge's question is fraud.**

This is the crux of the whole design and it has its own document:
`03-live-cached-boundary.md`. It is worth reading even if you only intend to
touch the frontend, because it explains why the UI displays its own latency and
why that latency is deliberately allowed to jitter.

---

## Process shape

One process. No task queue, no worker pool, no database server.

```
run.ps1
  |  sets HF_HUB_OFFLINE=1
  v
python -m plastivore.serve
  |
  +-- ThreadingHTTPServer  (stdlib; one thread per request)
  |     |
  |     +-- GPU semaphore   threading.Semaphore(1)  <- serialises all GPU access
  |     +-- JobRegistry     ring buffer of recent SSE events, replay by Last-Event-ID
  |     +-- CacheStore      var/cache.db + var/blobs/   (Layer A only)
  |
  +-- ESM2Scanner     lazy-loaded, offline, resident once warm
  +-- MPNNScorer      lazy-loaded, in-process, 0.573 s per pass
```

Why this and not something more capable: see D-009 in `memory/DECISIONS.md`.
The short version is that FastAPI was **verified to work** on Python 3.14, so
the standard library is a choice. A blocking 7 s GPU scan inside `async def`
freezes the SSE stream it is trying to emit, and getting threadpool offload and
progress queueing exactly right is precisely the subtle bug a non-coding
director cannot debug. With threads, long work in a handler is simply fine.

**The GPU semaphore is not an optimisation.** There are 8 GiB of VRAM and a
7.9 GiB usable budget; two concurrent ESM-2 scans would OOM. One judge clicking
twice must queue, not crash.

---

## The three flows that matter

Everything the demo does is one of these three. They are specified in
`04-api.md`; here is what each one is *for*.

### 1. A judge moves a slider

`POST /api/design` with the full spec. Layer A is already resident, so this
recomputes fit, objective assembly, the Pareto sort and the LCA Monte Carlo and
nothing else. Target **under 150 ms**. Response carries
`X-Plastivore-Layer: B-only` and `X-Plastivore-Compute-Ms`, and **the UI shows
the latency**, because a visible millisecond counter that changes is the cheapest
possible evidence that work is happening.

### 2. A judge pastes an unseen sequence

`POST /api/sequence/ingest` returns 202 and a `job_id`; progress streams over
SSE; a live ESM-2 scan runs **fully offline** in about 7 s. No structure means
the MPNN axis is greyed out **with the reason on hover**, not silently absent.

Three refinements that exist because a judge will try them: an optional PDB
upload is accepted; a **known-answer guard** reports "this is scaffold X"
if the pasted sequence hashes to one we already have, rather than faking a wait;
and pasting something irrelevant like lysozyme runs happily and then reports
"no catalytic triad annotated".

### 3. A judge clicks "Recompute from scratch"

Purge the blob, re-run on the GPU with progress, and report `max_abs_delta`
**against a stated fp16 tolerance** — not a claim of exactness. Then auto-fire
`/api/design` and show the ranking unchanged.

**This proves the cache was returning the truth, which is a stronger claim than
proving that something recomputed.** It is the single most persuasive thing in
the demo and it is on the never-cut list.

---

## Package layout

```
src/plastivore/
  version.py config.py errors.py types.py hashing.py
  registry/    scaffolds.py  structures.py
  models/      device.py  esm.py  mpnn.py
  score/       intrinsic.py stability.py active_site.py
               feedstock.py pareto.py combine.py
  lca/         params.py  model.py
  validation/  benchmark.py  enrichment.py  gate.py
  cache/       store.py  provenance.py
  export/      ordersheet.py
  api/         server.py  routes.py  sse.py  validate.py  jobs.py
  cli.py  serve.py
```

Per-module contracts are in `01-module-contracts.md`. Two layout rules are
load-bearing rather than stylistic:

- **`score/intrinsic.py` is the only module allowed to touch the cache.** One
  door in and out of Layer A means the boundary has one place to be enforced
  and one place to be audited.
- **`version.py` holds `SCORER_VERSIONS: dict[str, str]`**, and every scoring
  function has a version string that participates in its cache key. **Changing
  a scoring function without bumping its version is the one way to make the
  cache lie.** That is the loudest comment in the file.

---

## Failure posture

**Never degrade silently.** Every fallback announces itself in the UI.

`models/device.py` applies a failure ladder at *request* time, on measured free
VRAM rather than at import time on a guess:

```
CUDA fp16 batch 8
  -> batch 2                  (under 3 GiB free)
  -> CPU fp32 batch 1         + a loud red banner
  -> cached-only mode         live buttons disabled, and labelled as disabled
```

The same posture applies elsewhere: WebGL failure falls back to the SVG
sequence track, which is why the track is built **first** and is not on the cut
list even though the 3D viewer is. A missing weight file raises
`ModelWeightsMissing` naming the expected cache path rather than reaching the
network. A numbering disagreement raises `NumberingMismatch` **listing every
disagreeing position** rather than proceeding with a plausible-looking map.

The principle behind all of it: **a wrong answer delivered confidently is the
worst outcome available.** An honest failure is presentable; a silent one is
not.

---

## What this architecture deliberately does not have

- **No structure prediction.** Experimentally solved PDB structures only. This
  is a concept-note commitment and it is also what keeps the provenance story
  clean.
- **No web framework.** See D-009.
- **No build step.** See D-010.
- **No database server.** SQLite in `var/cache.db`, blobs on disk.
- **No network access on the shipping path.** `scripts/preflight.py` asserts
  it. Venue wifi is not a dependency.
- **No memoisation on the Layer B path.** Deliberate; see
  `03-live-cached-boundary.md`.
- **No force field**, and therefore no ddG and no kcal/mol anywhere.
