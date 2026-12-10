# PLASTIVORE

**An AI enzyme-design engine for the textile waste that cannot be recycled.**

![PLASTIVORE's four stages and the count of enzyme variants proposed and ranked](docs/screenshot.jpg)

Team **Argus** · Greenovators Hackathon 2026 · theme: Net Zero AI Architecture

---

## The problem

Panipat is the world's largest textile recycling hub — roughly 6,400 MSMEs,
about 4,000 t/day — and it recycles **mechanically**, shredding fabric into
low-grade shoddy yarn.

**Under 1%** of clothing is recycled back into clothing (Ellen MacArthur
Foundation). **98%** of recycled polyester comes from bottles, not clothes
(Textile Exchange 2025).

That gap is a limit of chemistry, not of effort. Mechanical recycling cannot
recover polyester from **dyed, cotton-blended, high-crystallinity** fabric.
Enzymatic depolymerisation is the only route back to virgin-grade monomer — and
today's best enzymes were engineered for **clean bottle flake**.

---

## What this does

A feedstock spec goes in — polymer, crystallinity, dye load, blend fraction,
target process temperature. A ranked shortlist of engineered PET-hydrolase
variants comes out.

| Stage | |
|---|---|
| **1 Retrieval** | Scaffold library of characterised PET hydrolases; experimentally solved structures only |
| **2 Generation** | ESM-2 650M scans the mutational landscape; combinatorial variants assembled from top singles |
| **3 Prediction** | Stability, active-site integrity and feedstock fit, ranked as a **Pareto front** rather than a scalar |
| **4 Translation** | Scenario life-cycle model giving energy and CO2e avoided per tonne, as intervals |

Output: a **synthesis-ready order sheet** — CSV, FASTA and a run manifest — that
a lab could act on the same day.

**"Synthesis-ready" describes the format, not the evidence.** The output is a
prioritised hypothesis list. Nothing here has been tested in a lab, and the
software says so everywhere it shows a number.

---

## The validation gate

**The pipeline must demonstrably enrich for known beneficial mutations above a
random-mutant baseline before it will display a novel prediction.**

This is enforced, not claimed: `POST /api/design` returns **409** without a
valid gate token. On failure the design panel locks.

The benchmark is mutations other people published and measured, including
**deliberate negatives** — the catalytic-triad knockouts S160A / D206N / H237A —
without which the discrimination claim could not be made at all.

The benchmark was **frozen before any scoring code existed**, and that is
checkable offline:

```powershell
git log --diff-filter=A -- data/benchmark/known_variants.v1.jsonl
git ls-tree -r --name-only benchmark-frozen-v1 | Select-String "score/|enrichment"
```

The first shows when the benchmark entered the repository. The second returns
nothing.

**The gate result is reported as it comes back, including if it fails.** A
tested hypothesis that failed is a finding. A hidden one is not.

---

## Live, not hardcoded

Change any input and the numbers recompute. The boundary is enforced in code:

> **Layer A** — any tensor that is a pure function of *(sequence, structure,
> model weights, model parameters)* and nothing else. Cacheable.
>
> **Layer B** — everything downstream of any user-adjustable input. Recomputed
> every request, never cached, **never memoised.**

Caching a model's forward pass over a fixed sequence is engineering. Caching an
answer to a user's question is not. The cache raises `CachePollutionError` if a
feedstock value reaches it.

Two consequences visible in the interface:

- A header strip shows `LAYER A — CACHED (n)` and `LAYER B — LIVE · n ms` at all
  times, and the millisecond figure **jitters** — because nothing is memoised.
  Identical timings would indicate a lookup table.
- A **"Recompute from scratch"** button purges the cache, re-runs on the GPU,
  reports `max_abs_delta` against a stated tolerance, and shows the ranking
  unchanged. Recomputing proves something ran; the unchanged ranking proves the
  cache was returning the truth.

Details: [docs/architecture/03-live-cached-boundary.md](docs/architecture/03-live-cached-boundary.md).

---

## Running it

```powershell
.\run.ps1
```

One command. It sets `HF_HUB_OFFLINE=1` and starts the server.

**It runs entirely offline.** No network access on the shipping path; no CDN, no
web fonts, no remote inference. `scripts/preflight.py` asserts this and exits 0
or prints a list of problems.

Requirements: Windows, Python 3.14, an NVIDIA GPU with 8 GiB (it falls back to
CPU with a visible banner), and the ESM-2 650M weights in the local HuggingFace
cache. Exact versions are pinned in `requirements.lock.txt`; the environment is
documented in [memory/ENVIRONMENT.md](memory/ENVIRONMENT.md).

---

## Repository map

| Path | |
|---|---|
| [docs/architecture/](docs/architecture/) | Overview, module contracts, schemas, **the live/cached boundary**, API, frontend, ADRs |
| [docs/product/](docs/product/) | PRD, demo script, **honesty charter**, acceptance criteria |
| [docs/science/](docs/science/) | Scaffold curation, **benchmark protocol**, validation method, LCA method, **limitations** |
| [memory/](memory/) | Project spine, current state, decision log, environment, glossary, open questions |
| `data/` | Scaffold library, structures, the frozen benchmark, LCA parameters, presets |
| `src/plastivore/` | The package |
| `web/` | Frontend — vanilla ES modules, no build step |
| `tests/` | Including the four tests that each protect a non-negotiable |

Two documents are worth reading before the others:
[docs/product/honesty-charter.md](docs/product/honesty-charter.md), which decides
what the project is allowed to claim, and
[docs/science/limitations.md](docs/science/limitations.md), which states what it
cannot do.

---

## What this does not do

- **No wet-lab validation.** None. The output is a prioritised hypothesis list.
- **No structure prediction.** Experimentally solved PDB structures only.
- **No force field**, therefore no ddG and no kcal/mol. The stability axis is a
  **proxy in arbitrary units**, and its only quantitative claim is its
  sign-agreement rate on the benchmark.
- **No midpoints.** Published ranges are reported as ranges. The `Interval` type
  has no midpoint property, so no template can invent one.

The carbon model is a **scenario model**, not an ISO 14040/14044 assessment, and
it is labelled *"Modelled, not measured. No wet-lab validation."* in the
interface.

---

## Licence

Copyright (c) 2026 Kartik Upadhayay (Team Argus). All rights reserved. This code is public
for viewing and evaluation only; see [LICENSE](LICENSE). Please ask before reusing any part of it.

Third-party components, versions and pins are inventoried in
[NOTICE](NOTICE): ProteinMPNN (MIT), ESM-2 (MIT), 3Dmol.js (BSD-3-Clause).

**All imagery is rendered from public-domain PDB coordinates or drawn as SVG.**
No stock photography, and no asset in this repository is of unverified origin.
