# LIMITATIONS

**Stated here so they are never discovered during questioning.**

A limitation volunteered is a demonstration of judgement. The same limitation
extracted by a judge is a demonstration of something else. This document exists
so the choice is made in advance.

Nothing here is hedging. Every item is a real constraint with a real
consequence, and several of them are the reason a design decision elsewhere
looks over-careful.

---

## 1. No wet-lab validation. None.

**Nothing in this project has been near a bench.**

Every output is a computational prediction. The deliverable is a **prioritised
hypothesis list**, and that is what it is called in the app, the export manifest
and the narration.

**What would be needed to change this:** expression in *E. coli*, purification,
and an activity assay on the actual feedstock — per variant. That is months of
wet-lab work and it is not a gap in the software.

**What the project claims instead:** that the *prioritisation* is better than
random, measured against published results on a benchmark frozen in advance.
That claim is narrow, and it is testable on the laptop.

---

## 2. The stability score is a proxy, not an energy

`score/stability.py` is a burial-weighted, structure-conditioned log-likelihood
with biophysical penalties.

- **Arbitrary units.** `stability proxy (a.u.)`.
- **Never kcal/mol, never a ddG.** There is no force field.
- **Its only quantitative claim is its sign-agreement rate on the benchmark.**

A calibrated ddG would need a force field (FoldX, Rosetta) or a large
experimental training set. Neither is present, and inventing a calibration would
manufacture precision that does not exist.

**Consequence:** the stability axis can rank, but it cannot tell you *how much*
more stable. A judge asking "by how many kcal/mol?" gets told the number is not
one — which is a better outcome than an answer that cannot be defended.

### MEASURED 2026-09-18: the proxy's one claim is NOT supported

The proxy makes exactly one quantitative claim — sign agreement with published
effect directions. The first gate run measured it:

| axis | agreement | |
|---|---|---|
| thermostability | **7/14 = 50.0%** | **the axis the proxy claims** |
| hydrolytic activity | 8/10 = 80.0% | an axis it does not claim |
| pooled | 15/24 = 62.5% | **never quote this alone** |

**50.0% is exactly chance for a sign test.** On the axis it claims to track,
the stability proxy performs no better than a coin.

This does not affect the gate verdict, which rests only on the primary
enrichment test. It does mean:

- **the stability axis is unvalidated**, and is described that way wherever it
  appears;
- the Phase 3 feedstock model, which uses ProteinMPNN designability as a
  stand-in for thermostability, **inherits this**;
- the pooled 62.5% must never be quoted on its own, because the axis the proxy
  actually claims is the one it fails.

The honest framing, and the one to use out loud: **the ranking works; the
stability estimate does not, yet.** Both are reported. See
`docs/science/results/`.

---

## 3. ProteinMPNN measures designability, not catalytic activity

Its unconditional probabilities say how well a residue fits its local structural
environment. **They say nothing about catalysis.**

**Consequence:** a mutation can be highly designable and catalytically dead.
This is not hypothetical — it is why the catalytic triad is **hard-vetoed** in
`score/active_site.py` rather than left to the score. A structure-based score
will happily propose mutating the catalytic serine to something that packs
better.

The veto count is displayed (`3 candidates vetoed: catalytic residue`) precisely
because this limitation is real and the handling of it is the interesting part.

---

## 4. The dry-run evidence is n = 5

The measured planning result:

```
mean ESM-2 percentile   84.6%
mean MPNN percentile    93.6%
n = 5 (FAST-PETase substitutions)
```

**These caveats travel with those numbers everywhere they appear:**

- **n = 5 is a direction, not a significance test.**
- **ProteinMPNN unconditional probabilities measure designability given
  structure, not catalytic activity.**
- **Four of the five ESM-2 scores are negative; R280A is positive.** The
  *ranking* carries the information, not the sign.

The third is the least intuitive and the most important, and it was **stated
wrongly until it was measured** (D-025). The raw scores are **S121E −3.833,
N233K −0.948, R224Q −0.483, D186H −0.458, R280A +1.419**: four negative, one
positive. ESM-2 thinks four of the five are *less likely* than wild-type —
unsurprising, since evolution did not optimise this enzyme for industrial PET
hydrolysis — while it actively prefers alanine at 280.

The useful signal is that these five rank in the **84.6th percentile among all
5,510 single mutants**, not that the model endorses them. That is the claim;
the sign is not.

The gate, on the frozen benchmark with negatives, is what carries the actual
statistical claim. The dry run motivated the design; it does not support it.

---

## 5. The benchmark is small and it is biased

**25-30 entries.** That is what the published literature supports for this
enzyme family at this level of curation.

**The bias is structural, not fixable by curating harder.** The known set is a
sample of *published* beneficial mutations, which is a sample of *successful
experiments*, which is biased toward mutations that worked for reasons a model
might plausibly capture. Failed engineering attempts are largely unpublished.

**This biases enrichment upward.** The position-matched baseline controls the
positional confound but not the publication confound.

**Consequence:** the **generated power note** states what effect size this
benchmark could actually detect, so a non-significant result reads as
"underpowered" rather than "no effect". `INCONCLUSIVE` exists as a verdict for
exactly this reason.

---

## 6. Combinatorial variants assume additivity

Combinatorial variants are assembled from top single mutants, and their scores
assume the single-mutant effects add.

**Epistasis is real.** The S238C-D283C disulfide is the clean counterexample:
each cysteine alone is neutral or mildly destabilising, and only the pair forms
the bond. FAST-PETase and LCC-ICCG are themselves 5- and 3-mutation
combinations, so the concept note's spec requires combinatorial output and
additivity is the only tractable first-order model available here.

**Consequence:** additivity is labelled as an assumption wherever a
combinatorial score is displayed, and `is_epistatic_set` exists in the benchmark
so the assumption is **tested rather than assumed**.

---

## 7. Structural coverage is incomplete

**ESM-2 covers 290 positions of IsPETase; ProteinMPNN covers only the 265
resolved ones.** Unresolved residues have no coordinates, so no structural
objective can be computed for them.

**Consequence:** the Pareto front is computed over the **intersection** of
positions where all selected objectives are defined, and **the number of
candidates dropped for lack of structural coverage is reported.** Imputing a
value for an unresolved position would invent data; dropping without reporting
would be silent data loss.

For 6EQE the excluded positions are 291-293 — the **LEH tag remnant**, which is
not part of the native protein at all.

---

## 8. Solved structures only, which limits the library

No structure prediction anywhere — a concept-note commitment, and independently
what keeps the numbering story defensible (a predicted structure has no author
numbering to be authoritative).

**Consequence:** the scaffold library is limited to enzymes with deposited
crystal structures, and **every entry costs a verified numbering map.** That is
the real per-entry cost and it is why scaffolds beyond IsPETase and LCC are on
the cut list. An entry that cannot be verified is **dropped, not shipped with
`verified: false`** — an unverified map produces plausible garbage, which is
worse than an absence.

---

## 9. The carbon model is a scenario model

Not an ISO 14040/14044 LCA. No practitioner review, no full inventory, no
allocation study.

**Deliberately excluded:** transport and collection, **enzyme production
burden**, end-of-life and displacement credits, capital emissions.

**Excluding enzyme production makes the estimate optimistic**, and the direction
of that bias is stated rather than left to be discovered.

**Consequence:** every LCA figure is an interval, every parameter carries a
source or an amber `ASSUMPTION` flag, and the panel header says *"Modelled, not
measured. No wet-lab validation."* See `lca-method.md`.

---

## 10. Single-scaffold results do not transfer automatically

Numbering maps, catalytic-triad annotations, coverage and percentile
denominators are **per scaffold**. Percentiles are computed within a scaffold,
so cross-scaffold comparison compares different denominators.

For 6EQE, `author_offset = 0` — **a coincidence of this deposition, not a
general fact.** Treating it as general is the mistake that produces plausible
garbage on every subsequent scaffold, which is why `build_numbering_map()`
raises `NumberingMismatch` naming every disagreeing position rather than
returning a best effort.

---

## 11. Hardware and venue

- **8 GiB of VRAM.** The ESM-2 scan peaks at 1.36 GiB only because the dry run's
  per-position slicing is preserved. Materialising full `(B, L, vocab)` fp32
  logits would OOM.
- **One GPU, one semaphore.** All GPU access is serialised. Concurrent requests
  queue — and the UI says they are queued.
- **A 100 W TGP laptop GPU throttles hard on battery.** The 7.1 s scan becomes
  roughly 40 s. Mains power and the High Performance plan are checked before
  every rehearsal, because the failure looks exactly like a software problem.
- **fp16 GPU reductions are not bit-deterministic under all conditions.** The
  recompute flow therefore reports `max_abs_delta` against a **stated
  tolerance** rather than claiming exactness. Bit-identity is claimed in exactly
  one place — `test_mpnn_parity.py`, where it was measured at 0.0 against the
  committed fixture.

---

## 12. What a negative gate result would mean

If enrichment fails, the honest reading is **not** "the software is broken".

It is that **evolutionary priors do not transfer to engineered
thermostability** — because the mutations that make these enzymes industrially
useful are not the mutations evolution was selecting for. Many are surface
charge changes, engineered disulfides and tag remnants that no natural homologue
carries. The concept note predicted this as a live possibility.

That is a finding: a stated hypothesis, tested by a stated method, against a
benchmark frozen before the test existed, reported as it came back.

**Confidence of 9.5/10 refers to shipping a fully functional, non-hardcoded
app. It is explicitly not a prediction that this test passes.**
