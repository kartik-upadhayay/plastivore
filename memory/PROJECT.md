# PROJECT — DURABLE SPINE

The stable facts. This file changes rarely. For "what works right now", read
`STATE.md`. For why something is the way it is, read `DECISIONS.md`.

---

## Goal

**Win the Greenovators Hackathon 2026 onsite final.**

Competing **solo**. Onsite final **7-9 October 2026, Amity University Uttar
Pradesh, Noida**. Already selected; the concept note is submitted and accepted
and is in the judges' hands.

Team name: **Argus**. It goes on the app, the repo, the export bundle and the
LICENSE.

The competitive edge is deliberate: the director's background is
**computational biology**, so the science can be defended live in a way other
teams cannot manage. The software must be worthy of that defence — **fully
functional and not hardcoded**, recomputing live when a judge changes an input.

---

## The project

**PLASTIVORE — an AI enzyme-design engine for the textile waste that cannot be
recycled.** Theme: **Net Zero AI Architecture**.

### The problem

Panipat is the world's largest textile recycling hub — roughly 6,400 MSMEs,
about 4,000 t/day, on the order of 1 Mt/yr — and it recycles **mechanically**,
shredding fabric into low-grade shoddy yarn while its effluent degrades local
rivers.

That is downcycling, and it is a limit of chemistry, not of effort: mechanical
recycling cannot recover polyester from dyed, cotton-blended, high-crystallinity
fabric. Enzymatic depolymerisation is the only route back to virgin-grade
monomer, but today's best enzymes were engineered for clean bottle flake.

### The solution

Four stages. A feedstock spec goes in; a ranked shortlist of engineered enzyme
variants comes out, each with projected carbon impact.

1. **Retrieval** — scaffold library of characterised PET hydrolases
2. **Generation** — protein language model scans the mutational landscape
3. **Prediction** — stability, active-site integrity, feedstock fit; ranked as a
   **Pareto front**, not a scalar
4. **Translation** — life-cycle model gives energy and CO2e avoided per tonne

Output: a **synthesis-ready order sheet** a lab could act on the same day.

### The centrepiece

**The validation gate.** The pipeline must demonstrably **enrich for known
beneficial mutations above a random-mutant baseline** before any novel
prediction is displayed. Shown live during the demo, **including if it fails**.

This is never cut and never softened. See `docs/science/benchmark-protocol.md`
and `docs/science/validation-method.md`.

---

## What the submitted concept note commits us to

The PDF is in judges' hands, so these are contractual, not aspirational.

- **Input:** polymer, crystallinity, dye load, blend fraction, target process
  temperature.
- **Output:** 10-20 variants, each with full amino-acid sequence, mutated
  positions, a 3D view of mutations relative to the catalytic triad, predicted
  stability change, CO2e avoided per tonne.
- **Combinatorial variants** assembled from top single mutants. FAST-PETase and
  LCC-ICCG are themselves 5- and 3-mutation combinations, so single-mutant
  output alone does not meet spec.
- **Pareto front**; the user picks the operating point.
- **Four validation tests:** enrichment (primary), recovery (secondary),
  stability sanity, ablation.
- **Ground truth:** the five FAST-PETase substitutions plus the LCC-ICCG set
  (F243I, Y127G, and the S238C-D283C disulfide).
- **One 8 GB consumer GPU**, and **experimentally solved PDB structures only —
  no structure prediction anywhere.**

### The LCA headline is a regression test

It is self-consistent, and that self-consistency is testable:

```
100,000 t/yr  x  (2.2-6.5 kg CO2e/kg)  x  (17-43% reduction)
    = 37,400 - 279,500  ->  published 40,000-280,000 t CO2e/yr
```

`tests/` asserts this. If a change to `lca/` breaks it, the published headline
and the app have diverged, which is the one inconsistency a judge can catch
without domain knowledge.

---

## Measured results — do not re-derive

These were produced by running code, not by estimation. Reuse them; never
substitute a remembered figure.

### ESM-2 650M masked-marginal scan

5,510 single mutants of IsPETase in **7.1 s**, peak **1.36 GiB of 7.9 GiB**.

```
mutation     ESM-2 pct    MPNN pct     shift
S121E            59.2%       98.7%     +39.5
N233K            86.3%       99.9%     +13.6
R224Q            89.8%       92.7%      +2.9
D186H            90.1%       92.6%      +2.5
R280A            97.5%       84.1%     -13.4
             ---------   ---------
mean             84.6%       93.6%
```

**What this establishes.** Evolutionary likelihood carries real signal for
engineered function (84.6% against 50% by chance), and **the two methods are
complementary rather than redundant** — structure conditioning rescues S121E,
which was originally found by a structure-based method, while ESM-2 scores
R280A better. That is the measured justification for multi-objective design
instead of a single scalar score.

### Honest caveats — keep stating these, never quietly drop them

- **n = 5 is a direction, not a significance test.**
- **ProteinMPNN unconditional probabilities measure designability given
  structure, not catalytic activity.** It is a proxy and must be called one.
- **Four of the five ESM-2 scores are negative; R280A is positive.** The
  *ranking* carries the information, not the sign.

> **CORRECTED 2026-09-18 (D-025).** This caveat previously read "all five
> ESM-2 scores are negative". Measured through the production scanner, the raw
> scores are **S121E −3.833, N233K −0.948, R224Q −0.483, D186H −0.458,
> R280A +1.419**. Four are negative; **R280A is positive** — ESM-2 considers
> alanine more likely than arginine at 280, which is unsurprising for removing
> a surface arginine.
>
> The point the caveat was making survives and is arguably stronger: these
> five rank in the 84.6th percentile *among all 5,510 single mutants*, and
> that ranking is the information. But "all five are negative" is false, and a
> caveat stated wrongly is worse than no caveat — it is the kind of detail a
> judge who reads the numbers on screen can catch.

Wherever these five numbers appear — UI, deck, docs, export — these three
caveats appear with them.

### Verified by running code during planning

| Assumption | Result |
|---|---|
| Python 3.14 can run a modern web stack | `pydantic-core 2.49.0` ships `cp314-win_amd64`; FastAPI/uvicorn support 3.14. Viable, but deliberately not used — see `DECISIONS.md` |
| ESM-2 works with no network | Loads from local HF cache in **2.6 s** with `HF_HUB_OFFLINE=1`, 651M params. Cold start is a non-issue |
| ProteinMPNN can run in-process | Imports cleanly on 3.14. Loads `v_48_020`, featurises 6EQE, forward pass in **0.573 s** |
| In-process MPNN equals the CLI | **Max absolute difference against the cached `.npz`: 0.0.** Bit-identical |

The last row is why `mode="unconditional"` stays the default and why
`tests/test_mpnn_parity.py` is permanent: it is the proof that refactoring the
model call never silently changed the numbers.

---

## Verified external facts — already fact-checked, cite as-is

**Do not substitute remembered figures.**

| Fact | Source |
|---|---|
| ~400 Mt plastic produced per year; **~9%** ever recycled | OECD Global Plastics Outlook 2022 |
| India: **7.8 Mt** textile waste per year | UNEP |
| Panipat: ~6,400 MSMEs, ~4,000 t/day, ~1 Mt/yr | reported hub capacity |
| Polyester is **59%** of global fibre; ~78 Mt in 2024 | Textile Exchange Materials Market Report 2025 |
| **98%** of recycled polyester comes from bottles, not clothes | Textile Exchange 2025 |
| **<1%** of clothing is recycled into clothing | Ellen MacArthur Foundation |
| Enzymatic rTPA: **69-83%** less supply-chain energy, **17-43%** lower GHG | Singh et al., *Joule* 5(9), 2021 |
| Virgin polyester footprint: **2.2-6.5 kg CO2e/kg** | published range — report the range, never a midpoint |
| LCC-ICCG: ~90% depolymerisation in ~10 h, needs amorphised flake at 72 C | Tournier et al., *Nature* 580, 2020 |
| FAST-PETase: 30-50 C, untreated post-consumer PET, 5 substitutions | Lu et al., *Nature* 604, 2022 |
| India CPCB plastic waste: **3.9 Mt/yr** (2022-23) | CPCB Annual Report |

### Correction already made — must not regress

**Carbios does not operate a commercial enzymatic plant.** Longlaville
(50,000 t/yr) is pre-construction, financial close slipped past September 2026,
production is targeted for **H1 2028**, and roughly 50% of capacity is pre-sold.
Say it that way, every time.

---

## Hard constraints

Requested explicitly. Not open for reinterpretation.

- **No institute name** on any deliverable.
- **No stated durations or hour budgets** on any deliverable.
- **His name only.** No AI credit, no co-author line, no generated-with footer.
- **Ship a local file, and offer a link.** Both, not one.
- **Numbers must be verifiable.** Scope and methodology claims are fine;
  unvalidated results presented as findings are not.
- **No wet-lab claims.** The output is a prioritised hypothesis list and is
  always labelled as one.
- **No hidden prompt-injection text to game automated screening.** Asked once,
  declined, reasoning accepted. Not to be produced if asked again.
- **Keep explanations short.**

---

## Working agreement

- **He directs; the agent builds.** He does not write code. He runs and approves
  commands. He cannot debug on his own.
- **Do not inflate confidence.** He asked for a 10/10, was given 8.5 with a
  named weak link, accepted it, and acted on it. Tell him unprompted if a
  confidence number changes.
- **State a concern once, then build.** He reaffirms decisions and expects the
  work delivered in full.
- **Report failures faithfully.** A negative validation result is a presentable
  finding; a hidden one is a collapse on stage.

### Confidence

**9.5/10 on shipping a fully functional, non-hardcoded app.** The remaining 0.5
is live-demo risk — projector, adapter, laptop — not code.

**This is explicitly not a promise that the enrichment test passes.** That is a
scientific result. If it comes back negative it is presented as a real finding
about the limits of evolutionary priors, exactly as the concept note predicted.
