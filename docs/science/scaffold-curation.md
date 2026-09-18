# SCAFFOLD CURATION

Rules for admitting an enzyme to `data/scaffolds/library.json`.

**Written before the library is populated**, for the same reason the benchmark
protocol is written before the benchmark: a rule set chosen after seeing which
entries would qualify is not a rule set.

**[Phase 1]** IsPETase only. **[Phase 8]** grown to 6-8 verified entries.
Scaffolds beyond IsPETase and LCC are on the cut list — the library size is a
scope dial, not a requirement.

---

## Admission criteria — all five, no exceptions

### 1. An experimentally solved structure

A deposited PDB entry. **No structure prediction anywhere in this project** —
a concept-note commitment, and independently what keeps the numbering story
defensible: a predicted structure has no author numbering to be authoritative.

Preference order: X-ray at better than 2.5 Å, then any X-ray, then cryo-EM.
Record the actual resolution; do not filter silently on it.

### 2. A verified numbering map

`build_numbering_map()` must succeed, which means:

- author residue numbers parsed directly from the `ATOM` records
- the residue at every position matches the declared sequence
- **the catalytic triad type-checks** — the serine position is a serine, the
  aspartate an aspartate, the histidine a histidine

**This is the expensive criterion and it is the real per-entry cost.** See
`docs/architecture/06-decisions/ADR-001-numbering-authority.md`.

**Never align to UniProt to infer the mapping.** On 6EQE that silently yields
10.6% identity and a plausible-looking wrong map, because of a C-terminal LEH
tag remnant.

### 3. An annotated catalytic triad and oxyanion hole

Positions in **author numbering**, from the literature, **asserted against the
structure**. Without them `score/active_site.py` cannot veto, and a pipeline
that can propose mutating a catalytic serine is not shippable.

A protein with no annotated triad may still be *scanned* — that is what
`/api/sequence/ingest` reports as *"no catalytic triad annotated"* — but it is
**not admitted to the library**.

### 4. At least one citation

`provenance` carries a DOI or an equivalent identifier. **An entry without a
citation is not an entry.** It is not admitted with a note promising one later.

### 5. Relevance to the feedstock

A PET hydrolase, or a cutinase-family hydrolase with published PET activity.
A serine hydrolase with no PET activity is not a scaffold for this problem, no
matter how good its structure.

---

## The dropping rule

> **An entry that cannot be verified is dropped, not shipped with
> `verified: false`.**

There is no partial admission. A scaffold with an unverified numbering map is
**worse than a missing scaffold**: a missing one is an absence a judge can see,
an unverified one produces plausible garbage that nobody can see.

`registry/scaffolds.py` validates at load time — not lazily — so a bad entry
fails at startup rather than mid-demo.

---

## Recorded per entry

Full field list in `docs/architecture/02-data-schemas.md`. The fields that exist
for a specific reason:

| Field | Why |
|---|---|
| `pdb_sha256` | a re-downloaded PDB is **not** assumed identical to the one curated against |
| `sequence_sha256` | the cache key depends on it; also the known-answer guard |
| `author_offset` | **derived and asserted per scaffold, never assumed** |
| `structure_coverage` | ESM covers more positions than MPNN; the Pareto intersection needs the real bounds |
| `excluded_author_nums` | tags, remnants, unresolved residues — real gaps, retained as gaps |
| `catalytic_triad` | the veto and the type-check |
| `topt_c`, `tm_c` | feedstock fit against the target process temperature |
| `verified` | the numbering map was asserted, not assumed |

---

## The reference entry — IsPETase / 6EQE

| | |
|---|---|
| `id` | `ispetase_wt` |
| Organism | *Ideonella sakaiensis* |
| Structure | **6EQE**, chain A |
| Resolved CA in chain A | **265** |
| Author numbering | **29-293** |
| Catalytic triad | **S160 / D206 / H237** |
| `author_offset` | **0** |
| `structure_coverage` | **(29, 290)** |
| `excluded_author_nums` | **(291, 292, 293)** — LEH tag remnant |

For 6EQE author and UniProt numbering happen to coincide.

> **Do not generalise. `author_offset = 0` is a coincidence of this deposition,
> not a fact about PDB files.**

---

## Planned additional scaffolds

Fetched in **Phase 0 step 6, while internet is available**; verified in Phase 8.
Each must pass all five criteria independently.

| Candidate | Why | Note |
|---|---|---|
| **LCC** (leaf-branch compost cutinase) | The other primary benchmark source — LCC-ICCG carries F243I, Y127G and the S238C-D283C disulfide. Thermostable, 72 °C | Not on the cut list; a second scaffold is needed for the benchmark to span more than one protein |
| ThermoPETase | Benchmark source; IsPETase-derived | May share the 6EQE scaffold rather than needing its own structure |
| DuraPETase | Benchmark source | Structure availability to confirm |
| HotPETase | Benchmark source, high Tm | Structure availability to confirm |
| Cutinase homologues with published PET activity | Structural diversity for the retrieval stage | Only if all five criteria are met |

**IsPETase alone is sufficient for a green spine and for the gate.** Everything
beyond it is upside, and Q-007 in `memory/OPEN-QUESTIONS.md` tracks which
survive curation.

---

## Structure fetching

`scripts/fetch_structures.py`, run **while internet is available**.

- Fetch by PDB ID from RCSB. PDB coordinate data is public domain (CC0 1.0).
- **Record the sha256 at fetch time**, into `library.json`.
- Store under `data/structures/`, committed. Venue wifi is not a dependency.
- **Do not normalise, renumber or clean the file.** The bytes that were hashed
  are the bytes that are used. Any cleaning happens in the parser, in memory,
  where it is visible in code.

The last rule matters more than it looks. A structure silently rewritten on
ingest breaks the hash, and a hash that does not match its file is
indistinguishable from tampering.
