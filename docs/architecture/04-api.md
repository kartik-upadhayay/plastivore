# 04 — HTTP API

**[Phase 5]** — endpoints and semantics are settled; request and response
bodies are fixed when the module is written and this document is updated to
match.

Transport: `http.server.ThreadingHTTPServer` from the standard library. See
D-009 for why, and `00-overview.md` for the process shape. The short version:
FastAPI was verified to work on Python 3.14, so this is a choice. A blocking 7 s
GPU scan inside `async def` freezes the SSE stream it is trying to emit.

---

## Endpoints

```
GET   /
GET   /static/*

GET   /api/health
GET   /api/scaffolds
GET   /api/scaffolds/{id}
GET   /api/scaffolds/{id}/structure
GET   /api/benchmark
GET   /api/gate
GET   /api/lca/params
GET   /api/provenance
GET   /api/jobs/{id}
GET   /api/jobs/{id}/events          (SSE)
GET   /api/export/{run_id}.zip

POST  /api/gate/run
POST  /api/design
POST  /api/sequence/ingest
POST  /api/recompute
POST  /api/provenance/verify
POST  /api/export
```

Build order within Phase 5: router and static and health, then input
validation, then the read-only endpoints, then SSE with `JobRegistry` and the
GPU semaphore, then the four POST endpoints. Validation comes before the
endpoints that need it, deliberately.

---

## Cross-cutting invariants

These hold for every endpoint and are the reason the API exists as a layer
rather than as a thin wrapper over the CLI.

### The gate is an API invariant

**`POST /api/design` returns `409 Conflict` without a valid current gate
token.**

Not a UI convention — a server-side refusal. A UI convention can be removed by
one careless edit to a template; a 409 cannot. `tests/test_gate_lock.py`
asserts it.

The token is minted by `POST /api/gate/run` and is invalidated whenever
anything it depended on changes: the benchmark hash, any entry in
`SCORER_VERSIONS`, or the scaffold set. A token that outlives its basis is
worse than no token, because it asserts a validation that no longer applies.

### Caveats are server-emitted and non-empty

**`POST /api/design` returns a required, non-empty `caveats` array**, and the
frontend results renderer **refuses to render if it is empty.**

The array is built on the server from the objectives actually used, the gate
result, and the LCA parameters actually in play — it is not a constant string.
Because the renderer refuses an empty array, **scientific honesty is
structurally impossible to drop in a late UI edit**, which is the one edit most
likely to happen under time pressure.

### Layer headers on every computational response

```
X-Plastivore-Layer: B-only            (or: A-computed, A-cached)
X-Plastivore-Compute-Ms: 43.1
```

The UI displays the millisecond figure. A latency that visibly changes as the
judge interacts is cheap to implement and is evidence. Per
`03-live-cached-boundary.md`, it is deliberately allowed to jitter.

### One semaphore for the GPU

One global `threading.Semaphore(1)` serialises **all** GPU access. There are
8 GiB of VRAM; two concurrent ESM-2 scans would exhaust them. A judge clicking
twice must **queue, not crash** — and the UI says it is queued rather than
appearing frozen.

### Errors are specific

Every error response names what is wrong and where. `NumberingMismatch` lists
every disagreeing position; `ModelWeightsMissing` names the expected cache
path; a non-canonical residue is reported with its **position and character**.
An error that says only "invalid input" is not doing its job — the person
reading it cannot code.

---

## The three flows

### Flow 1 — a judge moves a slider

```
POST /api/design      { FeedstockSpec, scaffold_ids, top_k, objectives, gate_token }
  409 if the gate token is missing, stale or invalid
  Layer A already resident -> no model call
  Layer B recomputed in full -> fit, assembly, Pareto, top-k, LCA Monte Carlo
  target: under 150 ms
  -> { variants[], pareto{}, dropped_for_coverage, vetoed[], caveats[], provenance{} }
```

`dropped_for_coverage` and `vetoed` are **always present**, including when zero.
A field that appears only when non-zero trains the reader to ignore it, and both
of these are evidence of the pipeline doing real filtering.

### Flow 2 — a judge pastes an unseen sequence

```
POST /api/sequence/ingest   { sequence | fasta, pdb? }
  -> 202 Accepted + { job_id }
  GET /api/jobs/{id}/events  (SSE)  -> progress
  live ESM-2 scan, fully offline, about 7 s
  no structure -> MPNN axis greyed, with the reason on hover
```

Validation, before any GPU work:

- **non-canonical residue** — reported with position and character
- **length band** — with an estimated scan time, so a long sequence does not
  look like a hang
- **nucleotide detection** — a judge pasting DNA is told it is DNA
- **FASTA headers accepted** — because that is what people paste

Three behaviours that exist because a judge will try them:

- **Optional PDB upload** — accepted, which restores the MPNN axis.
- **Known-answer guard** — if the sequence hashes to an existing scaffold, say
  so rather than faking a wait. Staging a 7-second progress bar over a cache hit
  would be exactly the dishonesty this architecture exists to prevent.
- **Irrelevant protein** — paste lysozyme and it runs happily, then reports
  "no catalytic triad annotated". It does not pretend to design a PET hydrolase
  from a protein that is not one.

### Flow 3 — a judge clicks "Recompute from scratch"

```
POST /api/recompute   { scaffold_id, axes[] }
  -> 202 + job_id, SSE progress
  purge blob -> re-run on GPU
  -> { max_abs_delta, tolerance, within_tolerance, duration_ms }
  -> auto-fire /api/design, show the ranking unchanged
```

**Report `max_abs_delta` against a stated fp16 tolerance — never claim
exactness.** fp16 GPU reductions are not bit-deterministic under all
conditions, and an exactness claim invites a falsification we would lose. The
one place bit-identity **is** claimed is `tests/test_mpnn_parity.py`, where it
was measured against the committed fixture: max abs delta = 0.0.

**The ranking is the point.** Recomputation proves something ran; the ranking
coming back **unchanged** proves the cache was returning the truth. That is the
stronger claim, which is why the flow auto-fires `/api/design` rather than
stopping at a success message.

---

## SSE and jobs

`sse.py` is `wfile.write(); flush()`. No framework, no async, no event loop.
With threads, long work in a handler is simply fine.

`JobRegistry` keeps a **ring buffer of recent events** so a reconnect can replay
via `Last-Event-ID`. A projector cable knocked loose mid-scan reconnects and
catches up instead of losing the run — which is a real failure mode on a stage,
not a theoretical one.

Each job carries: id, state, progress, the stage strip's current stage, and a
cancel token. The frontend pipeline-stage strip is driven from these events,
which is why the spinner sits on the genuinely running stage rather than on a
timer.

---

## Read-only endpoints

| Endpoint | Returns |
|---|---|
| `GET /api/health` | device actually in use, dtype, free VRAM, offline status, weights present, gate state. **Everything `preflight.py` checks** |
| `GET /api/scaffolds` | library, with `verified` and coverage |
| `GET /api/scaffolds/{id}` | full `Scaffold`, including the numbering map and triad |
| `GET /api/scaffolds/{id}/structure` | the PDB bytes, for 3Dmol and for the sequence track |
| `GET /api/benchmark` | entry count, sha256, the freeze proof, and the literal verify command. **Not the entries' effect sizes** — see below |
| `GET /api/gate` | the last `GateResult`, or that none has been run |
| `GET /api/lca/params` | every `ParamRange` with its source, assumptions flagged |
| `GET /api/provenance` | cache table: key, tier, model, params, duration, timestamp, value hash |

`GET /api/benchmark` exposes the hash, the count and the freeze proof, which is
what a judge needs in order to check that the benchmark was frozen. It does not
need to serve the effect sizes to the browser, and not serving them keeps the
displayed gate result something the server computed rather than something the
page could have assembled.

`POST /api/provenance/verify` rehashes stored blobs against their recorded
`value_sha256` and reports any mismatch. This is the global integrity button
behind the provenance panel.

---

## Export

```
POST /api/export      { run_id }   -> builds the bundle
GET  /api/export/{run_id}.zip      -> the bundle
```

CSV + FASTA + `run_manifest.json` first; HTML and codon-optimised DNA after
(both on the cut list).

The manifest carries the `caveats` array, so **the qualifications travel with
the artefact**. A CSV that outlives the demo should not outlive its caveats.

Per the hard constraints: **ship a local file, and offer a link.** Both.

---

## As built — Phase 6

The `POST /api/design` response shipped with these names. Where they differ
from the sketch above, the shipped name is authoritative.

| Field | Notes |
|---|---|
| `variants[]` | each carries `boundary_point`, `active_site_zone`, `is_knee` |
| `vetoes` | an object, not an array: `{total_proposed, vetoed, first_shell, reasons, summary}`. **Always present, including at zero** |
| `n_proposed` vs `n_candidates` | proposed is before the active-site veto; candidates is what was ranked |
| `stage_ms` | measured per pipeline stage, so the stage strip shows real times |
| `lca_sensitivity[]` | the exact spread decomposition (D-028) |
| `scatter` | `{columns, sampled, of, stride, points}` — a stride sample of the whole search, **plus every front-1 point regardless of stride**. Last in the payload because it is bulky |

### Two invariants that are not in the sketch

**Every response is strict JSON.** `routes.finite()` removes non-finite floats
before serialisation and `allow_nan=False` is armed behind it. Python's parser
accepts `Infinity`; the browser's does not, and `/api/design` really did emit
it (D-026).

**`crowding_distance` is `null` for a front's extreme points**, with
`boundary_point: true` beside it. The infinity was meaningful, so it is named
rather than dropped.
