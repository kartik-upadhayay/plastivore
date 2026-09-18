# 03 — THE LIVE / CACHED BOUNDARY

**The crux.** If one document in this repository is read before writing code,
it is this one. Everything persuasive about the demo rests on the property
defined here, and the property is only credible because a mechanism enforces it.

---

## The boundary

> **Layer A — intrinsic, cacheable.**
> Any tensor that is a pure function of *(sequence, structure, model weights,
> model parameters)* and nothing else.
>
> - the ESM-2 masked-marginal `(L, 20)` matrix
> - the ProteinMPNN `(L, 21)` log-probability matrix
> - structural geometry: neighbour counts at 8 and 10 A, the CA-depth proxy,
>   min CA-CA distance to each triad residue
>
> **Layer B — derived, never cached, recomputed every request.**
> Everything downstream of any judge-adjustable input.
>
> - feedstock fit
> - objective assembly
> - non-dominated sorting, crowding distance, top-k
> - the LCA Monte Carlo
> - **every rendered number**

**Caching a model's forward pass over a fixed sequence is engineering. Caching
an answer to a judge's question is fraud.**

That sentence is the test. Applied to a candidate for caching: does the value
change if a judge moves a slider? If yes, it is Layer B and it is not cached,
whatever it costs.

---

## Why the distinction is legitimate

A sceptical judge is right to suspect a cache. The honest answer has to
distinguish two very different things that both involve storing a number.

**Layer A is a pure function.** ESM-2's output for a fixed sequence under fixed
weights is the same tensor every time it is computed. Storing it is
indistinguishable from recomputing it, and that claim is **testable** — which is
exactly what the recompute button tests, live, in front of the judge.

**Layer B depends on the judge's input.** Storing it would mean the displayed
answer was computed before the question was asked. There is no version of that
which is not deception, so there is no version of it in the code.

The reason this holds up under questioning is that the boundary falls on a
mathematical property — purity — and not on a performance judgement. Nothing
was put in Layer A because it was slow. Things are in Layer A if and only if
they are pure functions of intrinsic inputs.

---

## Enforcement, not convention

A convention under deadline pressure is not a boundary. Two mechanisms:

### 1. CachePollutionError

`CacheStore.put()` and the `@cached` decorator **inspect bound arguments** and
raise `CachePollutionError` if a `FeedstockSpec`, or any feedstock field name,
appears.

Feedstock field names are taken from the `FeedstockSpec` definition itself, not
from a hand-maintained list, so adding a field to the spec automatically
extends the check. A hand-maintained list would drift, and the drift would be
silent.

This catches the realistic mistake. Nobody sets out to cache a judge's answer;
somebody adds `feedstock` to a helper's signature for convenience, three calls
below a `@cached` function, and the cache key quietly starts including it. The
decorator raises at the call, not in review.

### 2. score/intrinsic.py is the only module allowed to touch the cache

One door in and out of Layer A. Every other module that wants an intrinsic
tensor asks `intrinsic.py` for it. This means the boundary has exactly one
place to be enforced and one place to be audited, and a `grep` for the cache
import is a complete audit.

### The test that protects it

`tests/test_cache_boundary.py` is **written alongside `cache/store.py`**, not
after it — Phase 1 does not consider the cache done until the test exists. It
asserts, at minimum:

- a `@cached` function taking a `FeedstockSpec` raises `CachePollutionError`
- a `@cached` function taking a feedstock **field** by name raises it too
- adding a new field to `FeedstockSpec` extends the check without a code change
  elsewhere
- `CacheStore.put()` refuses a polluted key even when called directly, so the
  decorator is not the only guard
- a cache key changes when the relevant `SCORER_VERSIONS` entry changes

**This test may not be skipped or marked xfail to make a build pass.**

---

## No memoisation on the Layer B path, by design

There is no memoisation anywhere on the Layer B path. This is deliberate and
must not be "optimised".

Set crystallinity to 42, then back to 30, and `layer_b_ms` differs slightly.
**That jitter is evidence.** A judge who sets a value, changes it, and sets it
back is testing precisely this, and identical timings to the microsecond would
be the signature of a lookup table. Slightly different timings for the same
inputs are the signature of computation.

The cost of this decision is a few tens of milliseconds. The benefit is that
the demo's central claim survives the most obvious attack on it. If a future
session finds `layer_b_ms` too slow, the fix is to make the computation faster,
never to remember its result.

---

## Cache keys

A Layer A cache key is a hash over everything the value depends on. If a
dependency is missing from the key, **the cache lies** — it returns a value
computed under different conditions than the caller believes.

The key includes:

| Component | Why |
|---|---|
| sequence sha256 | the sequence is the primary input |
| structure file sha256 + chain id | a re-downloaded PDB is not assumed identical |
| model identifier and revision | `esm2_t33_650M_UR50D`, `v_48_020` |
| model parameters that affect output | `augment_eps=0.0`, `k_neighbors` from the checkpoint, dtype, `ca_only` |
| the relevant `SCORER_VERSIONS` entry | see below |

### The one way to make the cache lie

**Changing a scoring function without bumping its version.**

`version.py` holds `SCORER_VERSIONS: dict[str, str]`, and every scoring
function's version string participates in its cache key. Change the arithmetic
without bumping the string, and stale values are served as if they were
current — silently, with no error, and with a provenance overlay that
truthfully reports a timestamp while the number underneath is wrong.

This is the loudest comment in `version.py`. It is called out here as well
because the failure mode is invisible: nothing breaks, nothing warns, and the
demo shows numbers that do not correspond to the code that is running.

**`augment_eps` is the concrete trap.** ProteinMPNN defaults it to `0.05`,
which adds Gaussian coordinate noise. Left at the default, the "pure function"
premise is false, cached values do not match recomputed ones, and **the
recompute button — the most persuasive thing in the demo — fails on stage.**
It must be `0.0`. See `memory/ENVIRONMENT.md`.

---

## Where Layer A lives on disk

```
var/                      (gitignored; entirely regenerable)
  cache.db                SQLite: keys, metadata, provenance, timestamps
  blobs/                  the tensors themselves
  exports/                generated order-sheet bundles
  logs/
```

Nothing in `var/` is committed and nothing in it is precious. Deleting the
whole directory costs one ESM-2 scan (7.1 s) and one MPNN pass (0.573 s) per
scaffold — which is exactly what the recompute button does on purpose.

`cache/provenance.py` records, per entry: cache key, tier, model identifier,
model parameters, computation duration, timestamp, and the sha256 of the value.
That record is what the provenance overlay and `POST /api/provenance/verify`
read. The value hash is what makes verification meaningful — it detects a blob
that changed underneath its key.

---

## The three flows, in terms of the boundary

### Flow 1 — a judge moves a slider

```
POST /api/design  { full FeedstockSpec }
   Layer A already resident      -> no model call, no cache write
   Layer B recomputed entirely   -> fit, assembly, Pareto, top-k, LCA
   target: under 150 ms
   headers: X-Plastivore-Layer: B-only
            X-Plastivore-Compute-Ms: 43.1
```

The UI displays that millisecond figure. A number that visibly changes as you
interact is cheap, and it is evidence.

### Flow 2 — a judge pastes an unseen sequence

```
POST /api/sequence/ingest  -> 202 + job_id
   SSE progress
   live ESM-2 scan, fully offline, about 7 s   <- a Layer A miss, computed now
   no structure -> MPNN axis greyed, reason on hover
```

This is the honest demonstration that Layer A is computed rather than shipped:
the sequence has never been seen, so there is nothing to look up.

**Known-answer guard.** If the pasted sequence hashes to an existing scaffold,
say so rather than faking a wait. Staging a 7-second progress bar over a cache
hit would be the exact dishonesty this architecture exists to prevent.

### Flow 3 — a judge clicks "Recompute from scratch"

```
purge blob -> re-run on GPU with progress
           -> report max_abs_delta against a STATED fp16 tolerance
           -> auto-fire /api/design, show the ranking unchanged
```

Two things about this deserve care.

**Report a tolerance, not exactness.** fp16 GPU reductions are not
bit-deterministic across all conditions, and claiming exactness invites a
falsification we would lose. The honest claim is `max_abs_delta` against a
stated tolerance. The one place bit-identity **is** claimed is
`tests/test_mpnn_parity.py`, where it was measured: max abs delta = 0.0 against
the committed fixture.

**The ranking is the point.** Recomputing proves something ran. Showing the
ranking **unchanged** after recomputation proves the cache was returning the
truth. That is the stronger claim, and it is the reason the flow auto-fires
`/api/design` instead of stopping at a success message.

---

## The provenance overlay

Every figure in the UI can be annotated with its tier (A or B), timestamp,
model and duration. A fixed header strip carries two chips —
`LAYER A — CACHED (2 entries)` in amber and `LAYER B — LIVE · 43 ms` in accent —
so they appear in every photograph anyone takes of the screen.

**When a judge asks "is this hardcoded?", the answer is a button.** That is the
design goal of this entire document.
