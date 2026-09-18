# 02 — DATA SCHEMAS

Field lists are settled. Exact Python types are written in `types.py`
**[Phase 1]** and this document is updated to match.

Three constraints below are **structural** — they exist so that a category of
mistake becomes impossible rather than merely discouraged. They are marked
**[STRUCTURAL]** and must not be relaxed for convenience.

---

## Scaffold

One characterised wild-type enzyme with a solved structure. Library lives at
`data/scaffolds/library.json`.

| Field | Notes |
|---|---|
| `id` | stable slug, e.g. `ispetase_wt` |
| `display_name` | |
| `organism` | |
| `uniprot` | accession, for reference only — **never used to infer numbering** |
| `sequence` | one-letter, from the structure's own record |
| `sequence_sha256` | |
| `author_offset` | **per scaffold, asserted, never assumed** |
| `pdb_id` / `pdb_path` / `chain` | |
| `pdb_sha256` | a re-downloaded PDB is not assumed identical |
| `structure_coverage` | `(first, last)` resolved author numbers |
| `excluded_author_nums` | tags, remnants, unresolved residues |
| `catalytic_triad` | `{"S": 160, "D": 206, "H": 237}` |
| `oxyanion_hole` | positions |
| `topt_c`, `tm_c` | optimal and melting temperature, where published |
| `provenance` | **at least one citation**; an entry without one is not an entry |
| `verified` | numbering map asserted against the structure |

### 6EQE specifically

Author and UniProt numbering coincide, `author_offset = 0`, coverage
`(29, 290)`, excluded `(291, 292, 293)` = the LEH tag remnant.

> **Do not generalise — build and assert the map per scaffold.**

That `author_offset` is zero here is a coincidence of this structure, and
treating it as a constant is the mistake that produces plausible garbage
everywhere else. See D-005.

**An entry that cannot be verified is dropped, not shipped with
`verified: false`.** A scaffold with an unverified numbering map is worse than a
missing one.

---

## BenchmarkVariant

One line of `data/benchmark/known_variants.v1.jsonl`.

| Field | Notes |
|---|---|
| `entry_id` | stable; the file is sorted by it |
| `scaffold_id` | |
| `mutations` | list |
| **`numbering`** | **`"uniprot"` or `"pdb_author"` — explicit, never implied** |
| `label` | `beneficial` / `neutral` / `deleterious` |
| `evidence` | what was measured |
| `effect_direction` | |
| `effect_magnitude` | where published |
| `source_doi` | |
| `source_note` | |
| `is_epistatic_set` | true where the mutations only work together |

**Why `numbering` is mandatory and explicit.** It is the single field most
likely to be wrong by omission. A file where numbering is implied is a file
where the reader guesses, and the guess is silent. With the field present,
`build_numbering_map()` can assert the convention actually used and raise
`NumberingMismatch` naming every disagreeing position.

**Why `is_epistatic_set` exists.** The S238C-D283C disulfide is meaningless
scored as two independent singles — each cysteine alone is neutral or mildly
destabilising, and only the pair forms the bond. Without the flag, the gate
would score it as two failures and understate the pipeline.

### File format — part of the schema, because the hash depends on it

- one JSON object per line
- **sorted by `entry_id`**
- **LF line endings**, trailing newline, **UTF-8 with no BOM**
- hash is **sha256 of the raw bytes**

These are not style rules. The freeze proof is a hash of raw bytes, so a
CRLF translation on a Windows machine would change the hash and make a frozen
file look tampered with. `.gitattributes` pins the line endings; the freeze
script verifies the bytes.

### Composition — target 25-30 entries

- 5 FAST-PETase substitutions (primary ground truth)
- 3 ThermoPETase
- LCC-ICCG: F243I, Y127G, and **S238C-D283C as an epistatic pair**
- DuraPETase and HotPETase subsets
- **deliberate negatives: triad knockouts S160A / D206N / H237A**

**The negatives are what make AUROC meaningful**, and what turns "mean
percentile 84.6%" into a claim that survives cross-examination. A benchmark of
positives only can measure recovery but cannot measure discrimination.

Curation rules and the pass criterion are in
`docs/science/benchmark-protocol.md`, **written and committed before this file
exists.**

---

## FeedstockSpec

The judge-adjustable input.

| Field | Unit |
|---|---|
| `polymer` | enum |
| `crystallinity_pct` | % |
| `dye_load_pct_owf` | % on weight of fibre |
| `blend_pet_fraction` | 0-1 |
| `process_temp_c` | C |
| `process_ph` | |
| `particle_size_mm` | mm |
| `pretreatment` | enum |
| `throughput_t_per_yr` | t/yr |

> **Every field is judge-adjustable, therefore every field is Layer B.**

**[STRUCTURAL]** The **field names of this class are the source of truth for
cache-pollution detection.** `CacheStore.put()` and the `@cached` decorator read
them from the class itself rather than from a hand-maintained list, so adding a
field here automatically extends the check. A hand-maintained list would drift,
and the drift would be silent. See `03-live-cached-boundary.md`.

Presets live in `data/presets/`: `panipat.json`, `bottle_flake.json`,
`polycotton_50_50.json`. The presets exist so a judge can see the front move
between two *realistic* operating points, not just between arbitrary slider
positions.

---

## Interval

Every LCA output, and anything else derived from a published range.

| Field |
|---|
| `low`, `high` |
| `p05`, `p50`, `p95` |
| `unit` |

**[STRUCTURAL] Deliberately has no `midpoint` property.**

Not "we avoid calling it" — **the property does not exist**, so no template can
render fake precision. The virgin polyester footprint is `2.2-6.5 kg CO2e/kg`;
a midpoint of `4.35` would be a number no source supports, and once one exists
in a type it eventually reaches a slide.

`p50` is present because a Monte Carlo genuinely produces one, and it is
distinct from the midpoint of a range. `fmt.interval()` renders `low – high` and
is the only formatter permitted to touch an `Interval`.

---

## RankedVariant

One row of the shortlist.

| Field | Notes |
|---|---|
| `variant_id` | e.g. `PV-001` |
| `scaffold_id` | |
| `mutations` | |
| `full_sequence` | the concept note commits to full sequences |
| `objectives` | `list[ObjectiveScore]` |
| `pareto_rank` | 1 is the non-dominated front |
| `crowding_distance` | spreads the shortlist across the trade-off |
| `distance_to_triad_A` | min CA-CA, in angstroms |
| `burial` | |
| `active_site_flag` | zone: triad (vetoed), first shell, or neither |
| `lca` | `Interval` |
| `warnings` | |

Vetoed candidates are **not dropped from the response** — they appear in a
collapsed row with the reason, so the veto count is visible. A filter nobody can
see is indistinguishable from a filter that does not exist.

---

## ObjectiveScore

| Field | Notes |
|---|---|
| `name` | |
| `raw` | native scale |
| `percentile` | comparable across methods; raw scales are not |
| `direction` | higher-is-better or lower-is-better |
| **`caveat`** | **[STRUCTURAL]** |

**[STRUCTURAL] The caveat travels with the number.**

A caveat stored anywhere other than on the score itself can be dropped by a late
UI edit, and the number then appears unqualified. Because it is a field, a
renderer that shows the score has the caveat in hand.

The stability proxy's caveat says arbitrary units; the MPNN axis's says
designability given structure, not catalytic activity. Both are **required**
because both numbers are proxies, and a proxy presented as a measurement is the
misrepresentation this project is built to avoid.

---

## ParamRange — LCA inputs

| Field |
|---|
| `name` |
| `low`, `high` |
| `unit` |
| `source` |

**Any parameter without a literature source enters as
`source="ASSUMPTION — not literature-derived"`** and renders in amber with a
warning glyph.

Assumptions are legitimate in a scenario model. An assumption that *looks* like
a citation is not, and the amber is there so the difference is visible at a
glance rather than on inspection.

---

## FreezeProof — **[Phase 4]**

| Field | Notes |
|---|---|
| `benchmark_sha256` | of the raw bytes |
| `entry_count` | |
| `first_commit_date` | date the file entered the repository |
| `scorers_absent_at_freeze` | the paths asserted absent |
| `verify_command` | the literal `git log --diff-filter=A ...` a judge can run |

**No commit hash, and nothing depends on one** (D-015). A hash would add no
evidential value and would break under any future history rewrite, making the
freeze artefacts look tampered with.

---

## GateResult — **[Phase 4]**

| Field | Notes |
|---|---|
| `overall` | `PASS` / `FAIL` / `INCONCLUSIVE` |
| `token` | required by `POST /api/design`; 409 without it |
| `per_objective_enrichment` | position-matched **and** global |
| `permutation_p` | with its method label |
| `bootstrap_ci` | |
| `auroc` | where negatives exist |
| `recovery` | secondary test |
| `stability_sign_agreement` | the proxy's only quantitative claim |
| `ablation` | ESM-only vs MPNN-only vs combined |
| `power_note` | **generated, never hand-written** |
| `freeze_proof` | |

`INCONCLUSIVE` is a real outcome, not a polite failure. The power note is
generated from the data so it cannot go stale when the benchmark changes — a
hand-written power statement is correct exactly once.

---

## Cache entry — Layer A only

| Field |
|---|
| `key` |
| `tier` |
| `model_id`, `model_revision` |
| `model_params` |
| `duration_ms` |
| `created_at` |
| `value_sha256` |

`value_sha256` is what makes `POST /api/provenance/verify` meaningful: it
detects a blob that changed underneath its key. Without it, verification could
only confirm that a file exists.

---

## Run manifest — export bundle **[Phase 7]**

Recorded per export: schema version, application version, `SCORER_VERSIONS`,
the full `FeedstockSpec`, scaffold ids and structure hashes, the gate result
including its freeze proof, cache keys used with their tiers and timestamps,
device and dtype actually used, and the server-emitted `caveats` array.

The manifest is what makes an exported CSV re-derivable months later. It also
means **the caveats are in the exported artefact**, not only on screen — a CSV
that outlives the demo should not outlive its qualifications.
