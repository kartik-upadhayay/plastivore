# 01 — MODULE CONTRACTS

What each module is responsible for, and the specific things it must get right.

**Status.** The contracts below are settled. Function signatures are **not** yet
fixed — they are written during the phase that builds the module, and this
document is updated to match. Where a signature appears here, it is because the
signature itself is part of the contract.

Sections marked **[Phase N]** are built in that phase and are stubs until then.

---

## Root modules

### `version.py` — **[Phase 1]**

Holds `SCORER_VERSIONS: dict[str, str]`. Every scoring function has a version
string, and **that string participates in its cache key.**

> **Changing a scoring function without bumping its version is the one way to
> make the cache lie.**

That must be the loudest comment in the file. It is not a style preference: the
failure mode is silent, nothing warns, and the demo shows numbers that do not
correspond to the running code. Also carries the application version and the
`SCHEMA_VERSION` that export manifests record.

### `config.py` — **[Phase 1]**

Paths, device preferences, cache location, server host and port, tolerances.
Resolves paths relative to the repository root, never to the working directory,
because `run.ps1` and the CLI are invoked from different places.

### `errors.py` — **[Phase 1]**

The project's exception types. Every one of them exists because a specific
silent failure was identified and made loud:

| Exception | Raised when | The silent failure it replaces |
|---|---|---|
| `CachePollutionError` | a feedstock-dependent value reaches the cache | Layer B answers cached; demo claim becomes false |
| `NumberingMismatch` | author numbering disagrees with the structure | mutations applied at wrong residues; plausible garbage |
| `ModelWeightsMissing` | weights absent from the local cache | a silent network fetch, or a crash at the venue |
| `StructureCoverageError` | a requested position has no resolved coordinates | an objective computed on absent data |
| `GateNotPassed` | `/api/design` called without a valid token | novel predictions shown with no validation behind them |
| `DeviceUnavailable` | the device ladder exhausts every option | a confident answer computed on the wrong device |

Each carries the specifics in its message — **`NumberingMismatch` names every
disagreeing position**, `ModelWeightsMissing` names the expected cache path.
An exception that says only "failed" is not doing its job.

### `types.py` — **[Phase 1]**

All data schemas. See `02-data-schemas.md`. Two constraints are structural
rather than cosmetic and are enforced in the type definitions themselves:

- **`Interval` has no `midpoint` property**, so no template can render fake
  precision from a published range.
- **`ObjectiveScore` carries a `caveat` field**, so the caveat travels with the
  number rather than living in a separate place that can be edited away.

### `hashing.py` — **[Phase 1]**

Canonical hashing for sequences, structure files, benchmark bytes and cache
keys. One implementation, used everywhere.

Canonicalisation rules are part of the contract, because a hash is only useful
if two people computing it agree: sequences are upper-cased and stripped of
whitespace and FASTA headers before hashing; files are hashed as **raw bytes**,
never as decoded text, so no line-ending translation can change a hash.

---

## `registry/`

### `structures.py` — **[Phase 1]** — the highest-consequence module

**stdlib + numpy only. No DSSP, no external structural tooling.**

- `parse_pdb_chain()` — parse one chain, keeping author residue numbers.
- `build_numbering_map()` — **raises `NumberingMismatch` listing every
  disagreeing position.**
- `geometry()` — neighbour counts at 8 and 10 A, a CA-depth proxy, and min
  CA-CA distance to each triad residue.

**Why this module carries the most risk.** Literature mutations are given in PDB
author numbering, not UniProt numbering. An off-by-one in the map puts every
mutation at the wrong residue and quietly invalidates everything downstream
**including the gate** — and it produces output that looks entirely reasonable.

**Never align to UniProt to infer the mapping.** 6EQE carries a C-terminal LEH
tag remnant, so it is not a contiguous window of the UniProt record, and a naive
alignment silently yields 10.6% identity and plausible-looking garbage. Parse
the numbers from the PDB.

For 6EQE: chain A runs 29-293, triad **S160 / D206 / H237**, `author_offset = 0`,
coverage `(29, 290)`, excluded `(291, 292, 293)` = the LEH tag remnant.
**Do not generalise — build and assert the map per scaffold.** That
`author_offset` is zero here is a coincidence of this structure.

`tests/test_numbering.py` reproduces the 6EQE assertion and is written in the
same phase as the module. It may not be skipped.

### `scaffolds.py` — **[Phase 1, IsPETase only]**

Loads and validates `data/scaffolds/library.json`. Every entry needs a solved
structure, a verified numbering map and at least one citation.

**An entry that cannot be verified is dropped, not shipped with
`verified: false`.** A scaffold with an unverified numbering map is worse than a
missing scaffold, because it produces plausible garbage rather than an error.
Library grows to 6-8 entries in Phase 8; scaffolds beyond IsPETase and LCC are
on the cut list.

---

## `models/`

### `device.py` — **[Phase 2]**

The failure ladder, applied at **request** time on measured free VRAM — not at
import time on a guess, because free VRAM at import says nothing about free
VRAM when a request arrives with a browser and a projector also running.

```
CUDA fp16 batch 8
  -> batch 2              (under 3 GiB free)
  -> CPU fp32 batch 1     + a loud red banner in the UI
  -> cached-only mode     live buttons disabled AND labelled as disabled
```

**Never degrade silently.** Each rung announces itself in the UI. A CPU-path
answer is still correct; an answer the judge believes came from the GPU when it
did not is a misrepresentation. Phase 8 rehearses the CPU path deliberately with
`CUDA_VISIBLE_DEVICES=""`.

### `esm.py` — **[Phase 2]**

`ESM2Scanner.scan()` returns an `(L, 20)` matrix of masked-marginal log-probs.

- `local_files_only=True`. Raise `ModelWeightsMissing` **naming the cache path**
  rather than silently hitting the network.
- **Preserve the dry run's per-position slice.** Never materialise full
  `(B, L, vocab)` fp32 logits. That is why peak memory was **1.36 GiB of
  7.9 GiB** rather than an OOM, and it is the difference between the demo
  running and not running on an 8 GiB card.
- Port the measured dry run rather than rewriting it; add an offline assertion,
  a progress sink for SSE, and a cancel token.
- Measured: 5,510 single mutants of IsPETase in **7.1 s**.

### `mpnn.py` — **[Phase 2]**

In-process, per the verbatim call site in `memory/ENVIRONMENT.md`.

- **`mode="unconditional"` stays the default** so the measured numbers reproduce
  exactly.
- `augment_eps=0.0` — non-negotiable; at the default of 0.05 the cache lies.
- `k_neighbors` from `checkpoint['num_edges']`, never hardcoded.
- `StructureDatasetPDB(..., max_length=20000)` **and assert `len(dataset) == 1`**
  — the default of 100 silently discards a 265-residue protein.
- **Validated bit-for-bit against the committed fixture as a permanent test
  before it is trusted.** `tests/test_mpnn_parity.py`; measured max abs
  delta = 0.0.

---

## `score/`

### `intrinsic.py` — **[Phase 2]**

**The only module allowed to touch the cache.** One door in and out of Layer A,
so the boundary has one place to be enforced and one place to be audited.

### `stability.py` — **[Phase 4]**

A burial-weighted, structure-conditioned log-likelihood with biophysical
penalties.

**Units are arbitrary. Never print kcal/mol.** Labelled `stability proxy
(a.u.)`. Its only quantitative claim is its **sign-agreement rate on the
benchmark**. See D-007.

### `active_site.py` — **[Phase 4]**

- Catalytic triad mutations are **hard-vetoed**, with the count shown:
  `3 candidates vetoed: catalytic residue`.
- First shell (under 6 A) is **flagged and penalised, not vetoed** — it is where
  real activity gains often come from.

Displaying the veto count turns a hidden filter into visible evidence of domain
knowledge, which is worth more than the filter itself.

### `feedstock.py` — **[Phase 3]**

Feedstock fit from the spec. **Pure Layer B — never cached, no memoisation.**
Every input is judge-adjustable, so every output is recomputed per request.

The functional form is derived in `docs/science/` **[Phase 3]** and every
coefficient carries a source or is labelled an assumption. A coefficient with
neither has no business being in a scoring function.

### `pareto.py` — **[Phase 3]**

Vectorised non-dominated sort, plus crowding distance and knee detection.

**Compute the front over the intersection of positions where all selected
objectives are defined** — ESM covers 290 positions, MPNN only the 265
resolved — **and report how many candidates were dropped for lack of structural
coverage.** Silently mixing coverage compares candidates scored on different
numbers of axes; dropping without reporting is silent data loss.

### `combine.py` — **[Phase 3]**

Assembles combinatorial variants from top single mutants. **Required, not
optional:** FAST-PETase and LCC-ICCG are themselves 5- and 3-mutation
combinations, so single-mutant output alone does not meet the concept note's
spec.

Additivity of single-mutant scores is an **assumption**, and it is labelled as
one wherever a combinatorial score is displayed. Epistasis is real — the
S238C-D283C disulfide is the clear counterexample and it is in the benchmark
flagged `is_epistatic_set` precisely so this assumption is tested rather than
assumed.

---

## `lca/`

### `params.py` — **[Phase 3]**

Loads `data/lca_params.json` as `ParamRange`s. **Any parameter without a source
enters as `source="ASSUMPTION — not literature-derived"` and renders in amber
with a warning glyph.** An assumption that looks like a citation is the failure
this prevents.

### `model.py` — **[Phase 3]**

Monte Carlo over the `ParamRange`s, **fixed seed** so a judge can click twice
and get the same interval. Outputs `Interval` only — never a scalar.

Regression test, asserted in `tests/`:

```
100,000 t/yr x (2.2-6.5 kg CO2e/kg) x (17-43% reduction)
    = 37,400 - 279,500  ->  published 40,000-280,000 t CO2e/yr
```

If a change to `lca/` breaks this, the app and the submitted concept note have
diverged — the one inconsistency a judge can catch with no domain knowledge.

---

## `validation/`

### `benchmark.py` — **[Phase 4]**

Loads `known_variants.v1.jsonl`, verifies its sha256 against the committed
`.sha256`, and produces the **FreezeProof**: the file hash, the entry count, and
the date of the commit that first added it, together with the literal
`git log --diff-filter=A ...` command a judge can run on the laptop.

Per D-015, **no commit hash** is recorded and nothing depends on one.

### `enrichment.py` — **[Phase 4]** — must not exist before the benchmark commit

**Position-matched random baseline:** draw random mutants at the **same
positions** as the known ones. This controls the confound that known beneficial
mutations sit at generally tolerant positions, which would inflate a naive
global comparison.

**Report both position-matched and global.** Reporting only the flattering one
is the kind of choice that does not survive a follow-up question.

Also: permutation p-value **with its method label**, bootstrap CI, AUROC where
negatives exist, and a **generated** power note — generated from the data, never
hand-written, **so it cannot go stale** when the benchmark changes.

### `gate.py` — **[Phase 4]**

Returns `overall` in `{PASS, FAIL, INCONCLUSIVE}` and mints a token.

**`POST /api/design` returns 409 without a valid current token. Gate
enforcement is an API invariant, not a UI convention.** On FAIL the gate panel
goes red and the design panel locks.

`INCONCLUSIVE` is a real outcome, not a polite failure: it means the benchmark
cannot resolve the question at this size, and saying so is more defensible than
forcing a binary.

`tests/test_gate_lock.py` asserts the 409. **Rehearse demonstrating the lock
once** — showing that the gate can actually block the app is what proves the
gate is real rather than decorative.

---

## `cache/`

### `store.py` — **[Phase 1, with `test_cache_boundary.py` written alongside]**

SQLite at `var/cache.db` plus blobs at `var/blobs/`. `CacheStore.put()` and the
`@cached` decorator **inspect bound arguments and raise `CachePollutionError`**
if a `FeedstockSpec` or any feedstock field name appears.

Field names come from the `FeedstockSpec` definition itself, not a
hand-maintained list, so adding a field extends the check automatically.

**Phase 1 does not consider this module done until the test exists.**

### `provenance.py` — **[Phase 1]**

Per entry: cache key, tier, model identifier, model parameters, duration,
timestamp, and the **sha256 of the value**. The value hash is what makes
`POST /api/provenance/verify` meaningful — it detects a blob that changed
underneath its key.

---

## `export/`

### `ordersheet.py` — **[Phase 7]**

CSV + FASTA + `run_manifest.json` **first**; HTML and codon-optimised DNA after
(both are on the cut list).

CSV columns: mutations, every objective with **raw and percentile**,
`pareto_rank`, `active_site_zone`, `min_triad_dist_A`, CO2e low and high, and
`protein_sequence`.

The bundle is labelled a **prioritised hypothesis list**, never a validated
result. "Synthesis-ready" describes the format, not the evidence.

---

## `api/`

**[Phase 5]** — see `04-api.md` for endpoints and semantics.

- `server.py` — `ThreadingHTTPServer`, one global `threading.Semaphore(1)`
  serialising **all** GPU access. Not an optimisation: two concurrent ESM-2
  scans would exhaust 8 GiB of VRAM, and one judge clicking twice must queue
  rather than crash.
- `routes.py` — dispatch, static files, the `X-Plastivore-*` headers.
- `sse.py` — `wfile.write(); flush()`. No framework needed.
- `validate.py` — domain-specific input validation. Non-canonical residue
  reported **with its position and character**; length band with an estimated
  scan time; **nucleotide detection**; FASTA headers accepted. A judge pasting
  DNA should be told it is DNA, not handed a stack trace.
- `jobs.py` — `JobRegistry` with a ring buffer of recent events so a reconnect
  can replay via `Last-Event-ID`. A projector cable knocked loose mid-scan
  should not lose the run.

---

## Entry points

### `cli.py` — **[Phase 3]**

The spine command. **Phase 3 is the go/no-go**, and this is what proves it:

```
python -m plastivore.cli design --scaffold ispetase_wt \
    --feedstock data/presets/panipat.json --top-k 10
```

Must print a ranked table with two objectives, a Pareto-rank column and an
interval CO2e column, computed live from cached intrinsics, with a provenance
line naming the cache keys — **and changing one feedstock number must visibly
change the ranking.**

No active-site module, no gate, no HTTP, no UI at that point.
**If the spine is not green, everything after it is theatre.**

### `serve.py` — **[Phase 5]**

Launched by `run.ps1`, which sets `HF_HUB_OFFLINE=1`. **One command**, because
at the venue there is one chance.
