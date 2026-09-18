# ADR-001 — The structure file is the sole authority on residue numbering

**Status.** Accepted, 2026-09-18. Implements D-005.
**Implemented by.** `registry/structures.py` **[Phase 1]**, guarded by
`tests/test_numbering.py`.

---

## Context

Every mutation in this project is named by a residue number: `S121E`, `N233K`,
`S160A`. Those numbers come from three sources that do not agree.

1. **The literature.** Papers give mutations in **PDB author numbering** —
   the numbering of the deposited structure they worked with.
2. **The PDB file.** Author numbering, which for a mature protein usually
   starts after the cleaved signal peptide, and which skips unresolved
   residues.
3. **The UniProt record.** Sequential from 1, covering the full translated
   protein including any signal peptide.

A benchmark entry says `S238C`. A `(L, 20)` matrix from ESM-2 is indexed from
zero over the sequence it was given. Something has to map between them, and if
that mapping is off by one, **every mutation is applied to the wrong residue**.

The consequence is not a crash. It is a complete, well-formed, confidently
presented set of results that is wrong — including the validation gate, which
would then be measuring the enrichment of a set of positions that have nothing
to do with the published ones. **The gate would report a number, and the number
would be meaningless.**

This is the highest-consequence silent failure in the project.

### The measurement that settled it

Aligning 6EQE's structure sequence to the IsPETase UniProt record was tried
during planning. A naive alignment **silently yields 10.6% identity** and a
plausible-looking mapping.

The cause: **6EQE carries a C-terminal LEH tag remnant** (author numbers 291,
292, 293), so the structure sequence is *not* a contiguous window of the UniProt
sequence. An aligner handed two sequences that do not have the relationship it
assumes will still return its best effort, with no error, and that best effort
is garbage.

There was no warning. There was no exception. There was a number.

---

## Decision

**Parse author residue numbers directly from the structure file. The structure
is the sole authority. Never infer the mapping by aligning to UniProt.**

`build_numbering_map()` **raises `NumberingMismatch` listing every disagreeing
position** rather than returning a best-effort map.

The `uniprot` field stays in the `Scaffold` schema for reference and citation
only, and is **never** used to derive numbering.

---

## Mechanism

Per scaffold, at load time — not lazily, so a bad scaffold fails at startup
rather than mid-demo:

1. **Parse** `ATOM` records for the named chain, keeping `resSeq` and the
   three-letter residue name. Take one record per residue (the CA). Preserve
   insertion codes if present; do not silently discard them.
2. **Build** the ordered list of `(author_num, one_letter)` pairs. This list —
   not a range, not an offset — **is** the numbering map. Gaps are real and are
   retained as gaps.
3. **Assert** against the scaffold's declared `sequence`: same length, same
   residue at every position. Any disagreement raises `NumberingMismatch`
   naming **every** disagreeing position with expected and found residue.
4. **Assert** the catalytic triad. For each declared triad position, the residue
   at that author number must be the expected type — `S160` must be a serine,
   `D206` an aspartate, `H237` a histidine. A triad that does not type-check
   means the numbering is wrong, and this check is cheap, independent of step 3,
   and catches an off-by-one immediately.
5. **Record** `structure_coverage` as `(first, last)` resolved author numbers,
   and `excluded_author_nums` for anything deliberately outside the model —
   tags, remnants, unresolved residues.
6. **Derive** `author_offset` and **assert** it; never assume it.

### Why the map is a list, not an offset

A single integer offset is only correct when author numbering is contiguous. It
is contiguous in 6EQE by coincidence, which is exactly what makes an offset
dangerous: it works on the one scaffold used for development and fails silently
on the next one added.

For 6EQE: chain A runs **29-293**, triad **S160 / D206 / H237**,
`author_offset = 0`, coverage `(29, 290)`, excluded `(291, 292, 293)`.

> **Do not generalise. Build and assert the map per scaffold.**

That `author_offset` is zero here is a property of this deposition, not a fact
about PDB files.

### Why coverage is recorded rather than patched

ESM-2 scores **290** positions of IsPETase; ProteinMPNN covers only the **265
resolved** ones. Those are different sets, and the difference is real
information — some positions genuinely have no coordinates.

`score/pareto.py` therefore computes the front **over the intersection of
positions where all selected objectives are defined**, and **reports how many
candidates were dropped for lack of structural coverage**. Imputing a value for
an unresolved position would invent data; dropping without reporting the count
would be silent data loss.

---

## Consequences

- **Every scaffold costs a verified numbering map.** This is the real per-entry
  cost of the library, and it is why scaffolds beyond IsPETase and LCC are on
  the cut list.
- **An entry that cannot be verified is dropped, not shipped with
  `verified: false`.** A scaffold with an unverified map is worse than a missing
  scaffold: a missing one is an absence, an unverified one is plausible garbage.
- **`BenchmarkVariant.numbering` is mandatory and explicit** (`"uniprot"` or
  `"pdb_author"`), never implied. It is the field most likely to be wrong by
  omission, and with it present the assertion can actually be made.
- **No structure prediction**, which is independently a concept-note
  commitment, is also what makes this decision tractable: a predicted structure
  has no author numbering to be authoritative.
- Loading is slightly slower and startup can fail. Both are wanted.

---

## What would falsify this

- A scaffold whose PDB author numbering is itself internally inconsistent —
  for example duplicate `resSeq` values with meaningful insertion codes across
  a domain boundary. The map would need to carry insertion codes as part of the
  key rather than assuming integers suffice. Step 1 preserves them for this
  reason; if one is encountered, extend the key rather than discarding it.
- A literature source giving mutations in UniProt numbering **without saying
  so**. The `numbering` field records the convention per entry, and the triad
  type-check in step 4 is the tripwire. If an entry's positions type-check under
  neither convention, the entry is wrong and is dropped, not guessed at.
- A scaffold with no annotated catalytic triad. Step 4 cannot run, so step 3
  becomes the only guard. Such a scaffold is admissible but is marked as having
  weaker verification, and this is exactly the case
  `/api/sequence/ingest` reports as "no catalytic triad annotated".

---

## Alternatives rejected

**Global or local alignment to the UniProt record.** Measured to produce 10.6%
identity and a plausible-looking wrong map on the project's primary scaffold.
The failure is silent, which is disqualifying.

**A single global `author_offset` constant.** Correct for 6EQE by coincidence,
wrong in general, and its wrongness is invisible.

**Trusting the literature numbering without asserting it against the
structure.** Cheap and usually right, but the whole point is that "usually
right" fails silently. The triad type-check costs three comparisons.

**Renumbering structures to a canonical scheme on ingest.** Tempting, and it
would simplify indexing — but it puts a transformation between the literature
and the data, so every future cross-check against a paper has to undo it. The
literature's numbering is the numbering a judge will quote.
