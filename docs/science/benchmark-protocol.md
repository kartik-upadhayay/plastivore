# BENCHMARK PROTOCOL AND PRE-REGISTERED ANALYSIS PLAN

**Version 1. Committed before any benchmark data exists. This is a
pre-registration.**

Two things are fixed here, in advance and in public:

1. **The curation rules** — what qualifies as a benchmark entry, and how it is
   labelled.
2. **The pass criterion** — the exact statistic, the exact test, and the exact
   thresholds that decide `PASS`, `FAIL` or `INCONCLUSIVE`.

Both are fixed **before the data is curated and before any scoring code
exists**, so that neither the benchmark nor the bar can have been chosen to
produce a flattering result.

> **Why this document exists.** The obvious objection to any validation result
> is that the test was adjusted until it passed. That objection cannot be
> answered by assurance. It can only be answered by an ordering that is
> verifiable after the fact — which is what this document, and the commit that
> contains it, are for.

**Verifiable ordering:**

```powershell
git log --diff-filter=A --format="%ad %s" --date=short -- docs/science/benchmark-protocol.md
git log --diff-filter=A --format="%ad %s" --date=short -- data/gate_criterion.json
git log --diff-filter=A --format="%ad %s" --date=short -- data/benchmark/known_variants.v1.jsonl
git ls-tree -r --name-only benchmark-frozen-v1 | Select-String "plastivore/score/|validation/enrichment"
```

The first two commits precede the third. The fourth returns **nothing** — no
scoring code existed in the tree when the benchmark was frozen.

**Amendment policy.** This file and `data/gate_criterion.json` are **never
edited after the benchmark is committed.** A change of method or threshold
requires a new version — `known_variants.v2.jsonl`, `benchmark-protocol-v2.md`,
a new tag — with the reason recorded in `memory/DECISIONS.md` and **both
results reported**. Editing v1 would destroy the only thing that makes v1 worth
anything.

---

# PART 1 — CURATION RULES

## 1.1 What the benchmark is

A set of mutations in PET-hydrolase scaffolds whose effects have been
**published and measured by other people**.

It is **not** a set of our predictions, and it is **not** used to fit, train,
tune or select anything. It is used once per gate run, to ask a single
question:

> **Does our scoring rank known beneficial mutations above random mutations at
> the same positions?**

## 1.2 Inclusion criteria — all four required

**(a) Published, peer-reviewed, with a DOI.** Preprints are admissible only if
the same result is also in a peer-reviewed paper; the peer-reviewed DOI is the
one recorded. Conference abstracts, patents and press releases are not
admissible — not because they are untrue, but because their methods sections
are not inspectable.

**(b) A measured effect, not a predicted one.** The source must report an
experimental measurement: activity, product release, melting temperature,
residual activity after incubation, or an equivalent. **A mutation that another
computational paper merely predicted to be beneficial is excluded.** Including
one would make this a benchmark of agreement between models.

**(c) A scaffold in our library**, meeting all five criteria in
`scaffold-curation.md` — which includes a verified numbering map.

**(d) Positions resolvable in that scaffold's numbering map.** A mutation at a
position outside `structure_coverage`, or in `excluded_author_nums`, is
recorded but marked ineligible for the structure-conditioned objective, and the
exclusion count is reported.

## 1.3 Exclusion criteria

- Effect reported only as "improved" with no direction-bearing measurement.
- Effect measured on a substrate with no relationship to PET.
- Mutations only reported as part of a multi-mutation variant where **no
  single-mutant data exists and the set is not separable** — unless it is
  entered as an explicit epistatic set (1.6).
- Any entry whose numbering convention cannot be determined from the source.
  **A guessed convention is worse than a missing entry**, because it silently
  places mutations at the wrong residues.
- Any entry the curator cannot trace to a specific figure, table or stated
  value in the source. `source_note` records where in the paper it came from,
  and an entry that cannot be traced is dropped.

## 1.4 Numbering — the field most likely to be silently wrong

**`numbering` is mandatory and explicit on every entry: `"pdb_author"` or
`"uniprot"`. It is never implied and never defaulted.**

Literature mutations are normally given in PDB author numbering, but *normally*
is not *always*, and the failure is silent: an off-by-one places every mutation
at the wrong residue and produces a complete, well-formed, wrong result —
including a gate verdict that means nothing.

Two independent checks at load time:

1. The wild-type residue named by the mutation must match the residue actually
   at that position in the scaffold. `S238C` requires a serine at 238.
2. **The catalytic triad must type-check** — `S160` a serine, `D206` an
   aspartate, `H237` a histidine.

An entry that fails check 1 under **both** conventions is **dropped, not
reinterpreted.** `NumberingMismatch` names every disagreeing position.

See `docs/architecture/06-decisions/ADR-001-numbering-authority.md`. Aligning
6EQE to UniProt was tried during planning and **silently yielded 10.6%
identity** because of a C-terminal LEH tag remnant.

## 1.5 Labelling

`label` is one of `beneficial`, `neutral`, `deleterious`, assigned from the
**measurement**, never from the surrounding prose.

| Label | Assigned when |
|---|---|
| `beneficial` | the source reports a measured improvement in the property claimed, relative to the stated parent |
| `neutral` | measured, with no significant change reported |
| `deleterious` | measured, with a reduction reported |

`effect_direction` and, where published, `effect_magnitude` and its units are
recorded. `evidence` records **what was measured** — "Tm by DSF", "PET film
weight loss at 50 °C, 96 h" — because "beneficial" without a measured property
is not a usable label.

**The parent matters and is recorded.** A mutation beneficial relative to
ThermoPETase is not necessarily beneficial relative to wild-type IsPETase.
Where the source's parent is not the scaffold, `source_note` says so.

**Curator discretion is bounded.** Where a source reports a change the authors
do not call significant, the label is `neutral`. Where the direction is
measured but the magnitude is not, the entry stands with
`effect_magnitude: null` — it contributes to the enrichment test but not to the
magnitude-dependent analyses.

## 1.6 Epistatic sets

An entry may hold several mutations with `is_epistatic_set: true` where the
mutations are **only meaningful together**.

The canonical case is the **LCC-ICCG S238C-D283C disulfide**: each cysteine
alone is neutral or mildly destabilising, and only the pair forms the bond.

**Pre-registered handling:** epistatic sets are **excluded from the primary
per-mutation analysis** and analysed separately as sets. Scoring them as
independent singles would count a correct understanding of the chemistry as two
errors, and would bias the primary test downward for a reason that has nothing
to do with the scoring.

## 1.7 Deliberate negatives — required, not optional

**The benchmark must contain the catalytic-triad knockouts
S160A / D206N / H237A.**

These abolish catalysis; that is not in dispute. They are included because
**without negatives the benchmark can measure recovery but cannot measure
discrimination** — "mean percentile 84.6%" has nothing to be better *than*, and
no AUROC can be computed.

**Pre-registered caveat, stated before the result is known.** Catalytic
residues are hyper-conserved, so a sequence-likelihood model is *expected* to
score their substitution very low. AUROC against these negatives is therefore a
**floor test** — can the method avoid an obvious catastrophe? — and **not**
evidence of fine-grained discrimination. It is reported with that caveat
attached, and it **does not gate** (see 2.7).

## 1.8 Composition target

Approximately **25-30 entries**, which is what the published literature
supports for this enzyme family at this level of curation.

| Source | Entries |
|---|---|
| FAST-PETase substitutions (Lu et al., *Nature* 604, 2022) | 5 |
| ThermoPETase | 3 |
| LCC-ICCG: F243I, Y127G, and S238C-D283C as one epistatic set (Tournier et al., *Nature* 580, 2020) | 3 |
| DuraPETase subset | as curated |
| HotPETase subset | as curated |
| **Deliberate negatives: S160A, D206N, H237A** | **3** |

**The count is a target, not a quota.** An entry is never added to reach a
number. If curation yields fewer eligible entries, the benchmark is smaller and
the **generated power note** states the consequence — which is exactly what the
`INCONCLUSIVE` verdict exists for.

## 1.9 File format — part of the protocol, because the hash depends on it

`data/benchmark/known_variants.v1.jsonl`

- one JSON object per line, no blank lines
- **sorted by `entry_id`**
- **LF line endings**, single trailing newline, **UTF-8 with no BOM**
- the hash is **sha256 of the raw bytes**

These are not style rules. `.gitattributes` pins LF because a CRLF translation
on a Windows checkout would change the hash and make a frozen file look
tampered with.

`scripts/freeze_benchmark.py` writes `.sha256` and `.meta.json` and **refuses
if the file changed.** Per D-015, `.meta.json` records the file hash, the entry
count and the **date** of the commit that first added the file — **never a
commit hash**, so the proof survives any future history rewrite.

**`.sha256` is never edited to match a changed file.** If the benchmark must
change, it becomes v2.

---

# PART 2 — PRE-REGISTERED ANALYSIS PLAN

Everything in this part is fixed before the data exists. The machine-readable
form is `data/gate_criterion.json`, committed in the same commit as this file.

## 2.1 The primary objective is declared in advance

**Primary objective: the ESM-2 650M masked-marginal score.**

Declared singular and in advance for two reasons. First, testing several
objectives and reporting the best inflates the false-positive rate, and
"we tried both and took the better one" is not a defensible sentence. Second,
ESM-2 is the only objective defined for **every** eligible entry — the
structure-conditioned objective requires resolved coordinates, and ESM covers
290 positions of IsPETase against ProteinMPNN's 265.

**All other objectives are exploratory**, reported and labelled as such, and
**they do not gate.**

## 2.2 The primary statistic

For each eligible `beneficial` entry, at position *p* with substitution *a*:

1. Score **all 19** non-wild-type substitutions at *p* with the primary
   objective.
2. Compute the **within-position percentile**

   ```
   pct(p, a) = 100 × |{ b ≠ a, b ≠ wt : score(b) < score(a) }| / 18
   ```

   with **midranks for ties**. Best of the 19 gives 100, worst gives 0, median
   gives 50.

**The primary statistic is** `T = mean pct(p, a)` over eligible beneficial
entries.

**Null expectation: `T = 50` exactly, by construction.** This is the reason for
choosing a within-position percentile: the null value is known a priori and
does not have to be estimated from data.

### Why within-position, and not the global percentile

Known beneficial mutations are not drawn uniformly from the protein. They sit
at positions that tolerate substitution, because those are the positions
engineers target and where experiments succeed.

A **global** percentile therefore partly measures **positional tolerance**
rather than our ranking, and is inflated. The within-position percentile holds
the position fixed, so the only thing being tested is whether we picked the
right *substitution* at a position already known to be interesting.

That is the harder question and the honest one.

**The global percentile is also reported**, as the secondary baseline, because
it answers a different and legitimate question — can the pipeline find these
mutations in the whole landscape? Both are always reported. Reporting only the
flattering one does not survive a follow-up question.

> **Note on the dry-run figure.** The measured planning result — mean ESM-2
> percentile **84.6%** at n = 5 — is a **global** percentile. It is **not**
> comparable to `T`, and it is not used as a threshold here. `T` is expected to
> be lower, because it removes the positional confound that inflates the global
> figure.

## 2.3 The primary test

**Position-matched randomisation test.**

- For each eligible beneficial entry, replace its substitution *a* with a
  substitution drawn uniformly at random from the 19 at the **same position**
  *p*.
- Recompute `T`. Repeat **10,000** times.
- One-sided p-value:

  ```
  p = (1 + |{ T_perm ≥ T_obs }|) / (1 + 10000)
  ```

- **Fixed seed: 20260918.**

**Method label, reported verbatim with the p-value:**
`position-matched randomisation, 10,000 draws, one-sided, seed 20260918`

One-sided because the hypothesis is directional and was directional before the
data existed: we claim the scoring ranks beneficial mutations **above** random,
not merely differently. A two-sided test would be answering a question nobody
asked.

No distributional assumption is made. At this sample size that matters more
than statistical power, and the logic can be stated to a judge in one sentence.

## 2.4 Uncertainty

**Bootstrap:** resample eligible beneficial entries with replacement, 10,000
draws, same seed; report the percentile 95% confidence interval on `T`.

**Reported effect size alongside `T`, for interpretability:** the
**top-decile enrichment factor** — the fraction of eligible beneficial entries
whose substitution falls in the top 10% at its own position, divided by the
null expectation of 0.10.

The enrichment factor is reported because "enrichment" is the concept note's
word and the quantity is interpretable. **It is not the gating statistic**,
because at n on the order of 12 it is coarse — each entry moves it by roughly
0.8× — and discretising throws away information that `T` retains.

## 2.5 The generated power note

Computed from the data, **never hand-written**, so it cannot go stale when the
benchmark changes.

Reports the **minimum detectable effect**: the smallest true value of `T` that
this benchmark, at its realised eligible n and under the realised empirical
null, would detect at **80% power** with one-sided α = 0.05.

This is what makes the difference between `FAIL` and `INCONCLUSIVE` a
computation rather than a judgement call.

## 2.6 The pass criterion

**Minimum eligible n:** `n_eligible >= 10` eligible beneficial entries with
primary-objective coverage. Below that, the verdict is **`INCONCLUSIVE`**
regardless of any other quantity.

Given `n_eligible >= 10`:

### PASS — all three

| | Condition |
|---|---|
| **(i)** | `p <= 0.05` on the primary test |
| **(ii)** | `T >= 60.0` |
| **(iii)** | bootstrap 95% CI lower bound `> 50.0` |

### INCONCLUSIVE

Not `PASS`, **and** the generated power note shows the minimum detectable
effect at 80% power is **greater than 60.0** — that is, this benchmark could
not have detected the pre-registered minimum useful effect even if it were
real.

**Absence of evidence is not evidence of absence, and the power note is what
tells the two apart.**

### FAIL

Not `PASS`, and the study **was** adequately powered — minimum detectable
effect at 80% power `<= 60.0`.

This includes a case worth naming explicitly, because it is the case that
separates real pre-registration from theatre:

> **`p <= 0.05` but `T < 60.0` is a `FAIL`.** A statistically detectable effect
> that falls below the pre-registered minimum useful effect size is reported as
> exactly that: *"statistically detectable but below the pre-registered minimum
> useful effect."* It is not promoted to a pass by lowering the bar afterwards.

### Why the threshold is `T >= 60.0`

Set in advance, without having seen the data, and the reasoning is recorded so
it can be criticised:

`T = 60` means a known beneficial substitution ranks on average in the top 40%
of the 19 possible substitutions at its own position — roughly 8th of 19 rather
than the 10th of 19 expected by chance.

- **Lower (say 55)** risks declaring `PASS` on an effect too small to usefully
  prioritise a 5,510-member landscape.
- **Higher (say 75)** risks `FAIL` on a real and useful effect. Prioritisation
  compounds: a modest per-position shift combined with position selection and a
  second objective can still produce a materially better shortlist.

**60 is a judgement, not a derivation, and it is made here so that it cannot be
made later.** It is deliberately independent of the 84.6% dry-run figure, which
measures a different quantity (2.2) on n = 5.

## 2.7 What is reported but does not gate

All four validation tests are **reported**. Only the primary enrichment test
**gates**. A conjunction of many thresholds is neither more rigorous nor easier
to reason about; it just has more ways to be gamed.

| Reported | Gates? | Note |
|---|---|---|
| Primary enrichment, position-matched | **Yes** | 2.2-2.6 |
| Global-baseline enrichment | No | Secondary baseline; the positional confound is not controlled |
| Structure-conditioned objective | No | Exploratory (2.1); coverage differs |
| Recovery at k = 10 and k = 50 | No | Intuitive but inflatable by raising k |
| AUROC against the deliberate negatives | No | **Floor test** — see the pre-registered caveat in 1.7 |
| Stability sign-agreement | No | The proxy's only quantitative claim |
| Ablation: ESM-only / MPNN-only / combined | No | Tests complementarity, not correctness |
| Epistatic sets, analysed as sets | No | Excluded from the primary test by 1.6 |

## 2.8 Reported unconditionally, whatever the verdict

- `n_eligible`, and **every exclusion with its reason and count**
- `T`, the enrichment factor, `p` with its method label, the bootstrap CI
- the **baseline distribution as a histogram**, with `T_obs` as a vertical rule
- the generated power note
- the freeze proof: file sha256, entry count, first-commit date, and the literal
  verify command
- the verdict, and **which of conditions (i), (ii), (iii) failed**

**The gate result is displayed live, including on failure.** On `FAIL` the panel
goes red and the design panel locks — `POST /api/design` returns 409 without a
valid token.

**The first gate run is committed as a result artefact whatever it says**
(Phase 4). A result committed before anyone knows whether they like it is the
only kind that demonstrates the process was honest.

## 2.9 If the primary test does not pass

The honest reading is **not** "the software is broken". It is that
**evolutionary priors do not transfer to engineered thermostability** — the
mutations that make these enzymes industrially useful are not the mutations
evolution was selecting for. Many are surface charge changes, engineered
disulfides and tag remnants that no natural homologue carries.

The submitted concept note predicted this as a live possibility. It would be a
finding: a stated hypothesis, tested by a stated method, against a benchmark
frozen before the method existed, reported as it came back.

**Confidence of 9.5/10 refers to shipping a fully functional, non-hardcoded
app. It is explicitly not a prediction that this test passes.**
