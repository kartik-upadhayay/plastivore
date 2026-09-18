# VALIDATION METHOD

**How the four tests are computed.** The **pass criterion** — the thresholds —
lives in `benchmark-protocol.md` and `data/gate_criterion.json`, both committed
before any benchmark data existed. This document is the method; that one is the
bar.

Keeping them separate is deliberate. A method can be improved after seeing data
without compromising anything; a threshold cannot.

**Implemented by** `validation/enrichment.py` and `validation/gate.py`
**[Phase 4]**. **Neither file may exist in the tree at the
`benchmark-frozen-v1` commit.**

---

## What is being validated, and what is not

**Being validated:** the *pipeline's ranking*, against mutations other people
published and measured.

**Not being validated:** any variant PLASTIVORE proposes. Nothing here has been
near a bench. The gate asks one question:

> **Does our scoring rank known beneficial mutations above random mutations?**

If it does, novel predictions from the same scoring have some basis. If it does
not, they do not — and the app says so and locks the design panel.

This is the narrowest useful claim available, which is why it is the one made.

---

## Test 1 — Enrichment (primary)

Do known beneficial mutations score better than random mutations?

### The confound, and the control

Known beneficial mutations are not drawn uniformly from the sequence. They sit
at positions that tolerate substitution — surface loops, flexible regions —
because those are the positions protein engineers target and the positions where
experiments succeed.

A naive comparison against mutations drawn from anywhere in the protein would
therefore partly measure **positional tolerance**, not our ranking, and would
be inflated. It would also be the first thing a competent reviewer attacked.

**The control: a position-matched random baseline.** Draw random substitutions
**at the same positions as the known beneficial ones**. Both sets then share the
positional distribution, and the only remaining difference is *which* amino acid
was chosen.

### Both baselines are reported

| Baseline | What it answers |
|---|---|
| **Position-matched** | Given these positions, does our scoring pick the right substitution? |
| **Global** | Does our scoring pick known-good mutations out of the whole landscape? |

Both. Always. The global figure will usually be larger and more flattering;
reporting only it does not survive a follow-up question, and reporting only the
position-matched one discards a real result.

Where they disagree sharply, that disagreement is itself the finding: it
localises whatever signal exists to either position choice or residue choice.

### Statistic

Enrichment of the known set relative to the baseline, per objective, over a
matched draw. Reported with:

- the **baseline distribution as a histogram**, with the observed mean drawn as
  a vertical rule — so it can be judged by eye rather than on trust
- a **permutation p-value**, always with its method label
- a **bootstrap confidence interval**

### Why a permutation test

The sample is small and the score distributions are not normal. A permutation
test makes no distributional assumption: shuffle the labels, recompute, and ask
how often chance alone beats the observed value.

It is also the test whose logic can be stated in one sentence to a judge, which
matters more here than statistical power.

**The p-value always carries its method label** — number of permutations, what
was permuted, one- or two-sided. A bare `p < 0.05` is not checkable.

---

## Test 2 — Recovery (secondary)

Of the known beneficial mutations, how many appear in the top-k the pipeline
proposes?

Reported as a fraction with k stated: recovery at k=10 and at k=50 are
different claims and are labelled as such.

**Why secondary.** Recovery is easy to inflate — raise k and it rises. It is
intuitive and worth showing, but it carries no statistical weight, and
enrichment is the primary test for that reason.

The mockups said `5/5 recovered` and `3/3 recovered`. **Those were invented.**
Whatever the run returns is what ships.

---

## Test 3 — Stability sanity

Does the stability proxy agree in **sign** with published effect directions?

Reported as a **sign-agreement rate**, and **that is the only quantitative claim
the proxy makes.**

The proxy is a burial-weighted, structure-conditioned log-likelihood with
biophysical penalties. Its **units are arbitrary** — `stability proxy (a.u.)`.
It is never printed as kcal/mol and never called a ddG, because it is not a free
energy and there is no force field behind it. Sign agreement is a claim that can
actually be supported; a calibrated magnitude cannot.

Entries flagged `is_epistatic_set` are **excluded from the per-mutation sign
test** and evaluated only as sets. The S238C-D283C disulfide is the reason: each
cysteine alone is neutral or mildly destabilising and only the pair forms the
bond, so scoring them as independent singles would count a correct
understanding as two errors.

---

## Test 4 — Ablation

Rerun with objectives removed, to show each contributes:

| Arm | Question |
|---|---|
| ESM-only | Does sequence likelihood alone suffice? |
| MPNN-only | Does structure conditioning alone suffice? |
| Combined | Does the combination beat both? |

**The dry run already indicates it should.** Structure conditioning rescues
S121E — found originally by a structure-based method, and ESM-2's weakest of the
five at 59.2% — while ESM-2 scores R280A better (97.5% against MPNN's 84.1%).
**The two methods are complementary rather than redundant**, and that is the
measured justification for multi-objective design rather than a single scalar.

Ablation is what converts that observation from an anecdote at n=5 into a
measurement on the frozen benchmark.

Ablation beyond ESM-only vs MPNN-only is on the cut list.

---

## AUROC, and why the negatives matter

AUROC is the probability that a randomly chosen positive scores above a randomly
chosen negative. 0.5 is chance.

**It is only computable because the benchmark contains deliberate negatives:**
the triad knockouts **S160A / D206N / H237A**. These abolish catalysis — that is
not in doubt — so they are unambiguous negatives.

Without negatives, the benchmark can measure recovery but **cannot measure
discrimination**. "Mean percentile 84.6%" then has nothing to be 84.6% *better
than*, and the claim does not survive cross-examination.

If negatives are absent for some scaffold, **AUROC is omitted and the gate panel
says it was omitted and why.** It is not silently replaced with a different
metric.

---

## The power note

**Generated from the data, never hand-written.**

It states what effect size this benchmark, at its actual size, could have
detected — so that a non-significant result is correctly read as "underpowered"
rather than "no effect", and a significant one is not over-read.

Generated because a hand-written power statement is correct exactly once: the
benchmark gains an entry, and the prose quietly becomes wrong. It goes stale
silently, which is the failure mode this project keeps designing against.

---

## The verdict

`overall` is one of:

| Verdict | Meaning |
|---|---|
| **PASS** | The criterion in `gate_criterion.json` is met |
| **FAIL** | The criterion is not met |
| **INCONCLUSIVE** | The benchmark cannot resolve the question at this size |

**`INCONCLUSIVE` is a real outcome, not a polite failure.** It is the honest
verdict when the data neither supports nor refutes — and saying so is more
defensible than forcing a binary. Its definition is in the protocol, set before
any data existed, so it cannot be reached for as an escape.

### Enforcement

The verdict mints a **token**. **`POST /api/design` returns 409 without a valid
current token.** The token is invalidated when the benchmark hash, any
`SCORER_VERSIONS` entry, or the scaffold set changes — a token that outlives its
basis asserts a validation that no longer applies.

**On FAIL the gate panel goes red and the design panel locks.**
`tests/test_gate_lock.py` asserts the 409, and the lock is **rehearsed once**,
because demonstrating that the gate can block the app is what proves it is real
rather than decorative.

---

## If the gate fails

**It is reported. Live. On stage.** This is settled, it is rehearsed, and it is
not renegotiated on the day.

The concept note already predicted this outcome as a live possibility:
evolutionary priors may not transfer to engineered thermostability, because the
mutations that make these enzymes industrially useful are not the mutations
evolution was selecting for. Many are tag remnants, disulfides and surface
charge changes that no natural homologue carries.

A failure is therefore **a finding about the limits of evolutionary priors for
industrial enzyme engineering** — a real result, obtained by a stated method,
against a benchmark frozen in advance.

**Confidence of 9.5/10 refers to shipping a working, non-hardcoded app. It is
explicitly not a prediction that this test passes.**

---

## Threats to validity — stated here so they are not discovered in questioning

**The benchmark is small.** 25-30 entries is what the published literature
supports for this enzyme family at this level of curation. The power note makes
the consequence explicit rather than leaving it implicit.

**The known set is not a random sample of beneficial mutations.** It is a sample
of *published* ones, which is a sample of *successful experiments*, which is
biased toward mutations that worked for reasons an evolutionary model might
plausibly capture. This biases enrichment **upward**, and the position-matched
baseline only partly controls it.

**Percentiles are computed within a scaffold.** Comparing across scaffolds with
different lengths and different structural coverage compares different
denominators.

**ProteinMPNN measures designability, not activity.** It is a proxy and is
labelled as one everywhere it appears. A mutation can be highly designable and
catalytically dead — which is exactly why the triad is hard-vetoed rather than
left to the score.

**Combinatorial scores assume additivity.** Labelled as an assumption wherever a
combinatorial score is displayed, and `is_epistatic_set` exists so that the
assumption is tested rather than assumed.
