# CURATION NOTES — known_variants.v1.jsonl

Written at curation time, committed with the benchmark. Records every
judgement made, every exclusion, and every conflict — so that none of it has
to be reconstructed later or discovered by a judge.

Rules are in `docs/science/benchmark-protocol.md`. Criterion is
`data/gate_criterion.json`. Both were committed **before** this file existed.

---

## Realised composition

| | Count |
|---|---|
| Total entries | **29** |
| IsPETase | 26 |
| LCC | 3 |
| `beneficial` | 17 |
| `deleterious` | 11 |
| `neutral` | 1 |
| Epistatic sets | 3 |
| **Eligible for the primary test** (IsPETase, beneficial, non-epistatic) | **14** |
| Negatives + neutral on IsPETase (for AUROC) | 12 |

`min_eligible_n = 10` is **satisfied** at 14.

**This is stronger than the planned composition.** The plan anticipated three
deliberate negatives; curation found **eleven** measured deleterious entries
plus **one measured neutral**, all from a single site-directed mutagenesis
study. AUROC therefore rests on twelve non-positives rather than three.

Eligible beneficial singles: `S121E, D186H, R224Q, N233K, R280A, T140D,
S214H, I168R, W159H, S188Q, A180I, G165A, Q119Y, L117F`.

---

## Sources, with DOIs verified during curation

| Tag | Reference | DOI | How verified |
|---|---|---|---|
| LU2022 | Lu et al., *Nature* 604:662-667 (2022) — FAST-PETase | `10.1038/s41586-022-04599-z` | PubMed metadata. **The abstract states all five substitutions verbatim.** |
| CUI2021 | Cui et al., *ACS Catal* 11:1340-1350 (2021) — DuraPETase | `10.1021/acscatal.0c05126` | Publisher record. The +31 °C Tm shift cross-confirms LIU2023 |
| JOO2018 | Joo et al., *Nat Commun* 9:382 (2018) — structure + mutagenesis | `10.1038/s41467-018-02881-1` | PubMed metadata. **Abstract confirms the Ser-His-Asp triad** |
| TOU2020 | Tournier et al., *Nature* 580:216-219 (2020) — LCC-ICCG | `10.1038/s41586-020-2149-4` | PubMed metadata |
| URB2021 | Urbanek et al., *Front Bioeng Biotechnol* 9:771133 (2021) — review | `10.3389/fbioe.2021.771133` | Open access, **full text read** |
| LIU2023 | Liu et al., *Front Bioeng Biotechnol* 11:1263996 (2023) — review | `10.3389/fbioe.2023.1263996` | Open access, **full text read** |

**Primary versus secondary sourcing, stated plainly.** ACS Catalysis is not
PubMed-indexed, so the DuraPETase and ThermoPETase mutation lists were read
from the two open-access reviews, both of which state them verbatim, and the
primary DOIs were verified separately. Where an entry's mutation list came via
a review, `source_note` says so. `source_doi` is always a DOI that was
actually verified, never one reproduced from memory.

**ThermoPETase contributes no unique entries.** Its three substitutions
(S121E / D186H / R280A) are a strict subset of FAST-PETase's five. The plan
listed "5 FAST-PETase, 3 ThermoPETase" as eight entries; **they are five
unique mutations.** Entering them twice would have double-counted three
mutations and broken the independence the primary test assumes. Deduplication
is by `(scaffold_id, mutations)` and is asserted at build time.

---

## Two corrections to the planning handoff

Both were found by going to the primary literature, and both would have put a
demonstrably wrong entry into the benchmark that gates the entire demo.

### 1. LCC-ICCG is `F243I / D238C / S283C / Y127G`

The handoff gave the disulfide as **`S238C–D283C`**. URB2021 states verbatim:

> "mutants WCCG (F243W/D238C/S283C/Y127G) and **ICCG (F243I/D238C/S283C/Y127G)**"

The wild-type residues are the other way round: **Asp238 and Ser283**. The
variant's own name encodes it — *ICCG* = F243**I**, D238**C**, S283**C**,
Y127**G**.

**Why the residue-identity check alone would not have caught this.** IsPETase
genuinely has Ser238, so `S238C` *passes* a wild-type check against 6EQE — it
was verified during curation that it would. The handoff's positions read like
IsPETase positions but were labelled as LCC's disulfide, and in LCC position
238 is aspartate. It was a **scaffold confusion**, not a transposition, which
is why `scaffold_id` and `numbering` are mandatory per entry and why the check
must run against the *correct* scaffold. What caught it was reading the source.

### 2. The measured triad knockouts are `S160A / D206A / H237A`

The handoff gave **`D206N`**. The measured knockout in the literature is
**D206A**. From the JOO2018 mutagenesis table reproduced in URB2021:

> "S160A: almost complete loss · D206A: almost complete loss · H237A: almost
> complete loss"

D206N is chemically plausible and would pass a residue-identity check (6EQE
does have Asp206). It is excluded on a different criterion: **protocol 1.2(b)
requires a measured effect, not a predicted one.** No source consulted
measured D206N.

---

## Verification performed before freezing

Run against the actual 6EQE coordinates, stdlib only:

```
6eqe.pdb chain A: 265 resolved CA
author numbering: 29-293
internal gaps:    none
positions > 290:  [291, 292, 293] -> LEH      <- tag remnant, confirmed
coverage (29,290) holds: True

catalytic triad type-check
  S160: found S  OK
  D206: found D  OK
  H237: found H  OK

benchmark wild-type residue check (protocol 1.4)
  mutations checked: 27
  all wild-type residues match 6EQE chain A
```

The **LEH** tail is confirmed empirically rather than taken on trust, which
independently validates `excluded_author_nums = (291, 292, 293)` and the
warning against aligning to UniProt.

Canonical format asserted at build time: 29 lines, sorted by `entry_id`,
**no CRLF**, **no BOM**, trailing newline, UTF-8.

---

## Conflicting measurements — disclosed, not resolved away

Two mutations have **isolated single-mutant measurements on two different
properties, pointing in opposite directions.** Both are real results.

| Mutation | Thermostability | Hydrolytic activity |
|---|---|---|
| **R280A** | **beneficial** — about +7.6 °C Tm in the ThermoPETase background; component of ThermoPETase, FAST-PETase and DuraPETase | **neutral** — "similar hydrolytic activity" to wild type (JOO2018) |
| **W159H** | **beneficial** — increased stability as an isolated single mutant; DuraPETase component | **deleterious** — "dramatically decreased" (JOO2018); W159 is a subsite II substrate-binding residue |

**Handling.** Each appears **exactly once**, labelled on the **thermostability
axis**, with the conflicting measurement recorded in its `source_note`.

**Why thermostability is the labelling axis.** Every engineering campaign in
this benchmark — FAST-PETase, ThermoPETase, DuraPETase, HotPETase, LCC-ICCG —
optimised thermostability, and it is the property this project targets:
high-temperature processing of crystalline textile PET near or above Tg. The
alternative — two entries for one mutation, one positive and one negative —
would put the same mutation on both sides of the primary test and destroy
independence.

**Consequence, stated for the record.** The `beneficial` class rests on a
thermostability/industrial-performance axis while the `deleterious` and
`neutral` classes rest on room-temperature hydrolytic activity on the
wild-type background. The primary test therefore asks: *does our scoring rank
mutations that measurably improved industrial fitness above random
substitutions at the same positions?* That is a weaker question than a single
uniform assay would support, and it is the honest description of what this
benchmark can answer. Protocol 1.5 permits it — `evidence` records what was
measured per entry — but it is a **limitation**, and it belongs in the gate
panel narration and in `docs/science/limitations.md`.

### A feature of this, not a bug

Positions **159** and **238** each carry entries with opposite labels:

- `W159H` beneficial (stability) · `W159A` deleterious (8% activity)
- `S238A` **neutral** · `S238F` deleterious

These are exactly what the **within-position percentile** statistic is built
to test: same position, different substitution, different outcome. A global
percentile could score both members of such a pair highly and learn nothing.
These pairs are the hardest and most informative entries in the file.

---

## Exclusions, with reasons

| Excluded | Reason |
|---|---|
| **`Y127G` as a single** | No isolated single-mutant measurement found in the sources consulted. Protocol 1.3 requires such a mutation to be entered as an explicit set, so it appears only inside `lcc-e02` (the full ICCG variant) |
| **`D206N`** | Not measured in any source consulted; protocol 1.2(b) requires a measured effect |
| **`F243W`** | Measured (+18% specific activity, TOU2020) but same position as `F243I`. Admissible under the protocol; held back to avoid two entries at one position dominating a 3-entry LCC set. Add in v2 if LCC becomes a scored scaffold |
| **HotPETase's 21 mutations** | The count (21), Tm (82.5 °C) and PDB (7QVH) were verified, but the **mutation list itself was not** in the sources consulted. Protocol 1.3 drops entries that cannot be traced to a stated value. Not guessed at |
| **ThermoPETase as separate entries** | Its three substitutions are a subset of FAST-PETase's five; deduplicated |
| **`C203S`, `C210S`, and other rows** in the URB2021 tables | Attributed to a different study and a different residue set whose scaffold and numbering could not be established from the text with confidence. Protocol 1.3: a guessed convention is worse than a missing entry |

---

## LCC entries are recorded but currently ineligible

The three LCC entries (`lcc-b01`, `lcc-e01`, `lcc-e02`) are **ineligible for
the primary test** until an LCC scaffold with a **verified numbering map**
exists in `data/scaffolds/library.json` (protocol 1.2(c)). LCC positions are in
LCC numbering and have no meaning against 6EQE.

They are committed now, inside the freeze, so that adding the LCC scaffold in
a later phase does not require touching the frozen benchmark. **The exclusion
count is reported by the gate, not hidden.**

---

## What a v2 would add

Recorded so the temptation is resolved in advance. **v1 is never edited**; any
change requires `known_variants.v2.jsonl`, a v2 protocol, a new tag, an entry
in `memory/DECISIONS.md`, and **both results reported.**

- HotPETase's 21 substitutions, once the list is read from the primary paper
- `F243W`, and `Y127G` if an isolated measurement exists
- An LCC scaffold with a verified numbering map, making the LCC entries eligible
- ThermoPETase's isolated per-mutation Tm values, to populate the currently
  null `effect_magnitude` fields
- A uniform-assay subset, if one can be assembled, to remove the mixed-axis
  limitation described above
