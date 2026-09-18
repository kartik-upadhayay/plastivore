# LCA METHOD

**[Phase 3]** — the structure, the parameter discipline and the regression
identity are settled. The parameter table is populated in
`data/lca_params.json` when `lca/` is built.

**What this is.** A **scenario model**, conditioned on the shortlist. It
translates predicted enzyme performance into avoided emissions per tonne of
feedstock, as an interval.

**What this is not.** A life-cycle assessment in the ISO 14040/14044 sense. No
practitioner review, no full inventory, no allocation study. Calling it one
would be a claim we cannot support, and the panel says so in its own header:

> *"Scenario model conditioned on the shortlist. Modelled, not measured. No
> wet-lab validation."*

---

## Why it is here at all

The theme is **Net Zero AI Architecture**. A protein-design engine with no
carbon translation answers a protein question, not the theme's question. Stage 4
of the concept note commits to the translation, so it ships.

It ships with its uncertainty visible, which is the only way a scenario model
is worth showing.

---

## Structure

```
FeedstockSpec  ──►  shortlist performance  ──►  process energy  ──►  CO2e interval
  (Layer B)          (Layer B)                  ParamRanges        Monte Carlo
```

**Entirely Layer B.** Every input is judge-adjustable, so nothing here is ever
cached or memoised. See `docs/architecture/03-live-cached-boundary.md`.

`lca/params.py` loads `ParamRange`s. `lca/model.py` runs the Monte Carlo with a
**fixed seed**, so a judge can click twice and get the same interval — a
scenario model whose output wanders on re-click looks broken even when it is
correct.

Output is an **`Interval`** — `low`, `high`, `p05`, `p50`, `p95`, `unit`. Never
a scalar.

---

## Parameter discipline

Every parameter is a `ParamRange` with `low`, `high`, `unit` and **`source`**.

**Any parameter without a literature source enters as
`source="ASSUMPTION — not literature-derived"` and renders in amber with a
warning glyph.**

Assumptions are legitimate in a scenario model — there is no published figure
for enzymatic depolymerisation of dyed polycotton at 50 °C, because nobody has
done it at scale. An assumption that *looks* like a citation is not legitimate,
and the amber exists so the difference is visible at a glance rather than on
inspection.

**A coefficient with neither a source nor an assumption label has no business in
the model.** There is no third category.

### Anchor parameters — from `memory/PROJECT.md`, cited as-is

| Parameter | Value | Source |
|---|---|---|
| Virgin polyester footprint | **2.2–6.5 kg CO2e/kg** | published range |
| Enzymatic rTPA, supply-chain energy | **69–83% less** | Singh et al., *Joule* 5(9), 2021 |
| Enzymatic rTPA, GHG | **17–43% lower** | Singh et al., *Joule* 5(9), 2021 |

**The virgin footprint is reported as a range, never as a midpoint.** `4.35` is a
number no source supports. `Interval` has no `midpoint` property precisely so
that no template can produce one.

---

## The regression identity

The published headline in the submitted concept note is self-consistent, and
that self-consistency is **a test**:

```
100,000 t/yr  ×  (2.2 – 6.5 kg CO2e/kg)  ×  (17% – 43% reduction)

  low   = 100,000 × 1000 × 2.2 × 0.17  =  37,400,000 kg  =  37,400 t CO2e/yr
  high  = 100,000 × 1000 × 6.5 × 0.43  = 279,500,000 kg  = 279,500 t CO2e/yr

  ->  published  40,000 – 280,000 t CO2e/yr
```

`tests/` asserts the model reproduces this interval for a 100,000 t/yr plant
under the anchor parameters.

**If a change to `lca/` breaks it, the app and the submitted concept note have
diverged** — the one inconsistency a judge can catch with no domain knowledge
at all, by putting the PDF next to the screen.

Note the published headline is the computed interval **rounded outward**, which
is the conservative direction: it never claims a tighter bound than the
arithmetic supports.

---

## How the feedstock enters

The feedstock spec conditions the model through process energy, not through the
anchor emission factors. Higher crystallinity and higher blend fractions mean
more pretreatment energy and lower monomer yield; a lower viable process
temperature means less heating.

**This is the mechanism by which the carbon number responds to a slider**, and
it is why the carbon panel is a live demonstration rather than a static figure.

**Every coefficient in this mapping is an assumption unless sourced**, and the
sensitivity display exists so that its weight is visible. If the answer turns
out to rest mostly on an amber parameter, that is the honest finding and the
tornado chart will say so.

---

## Sensitivity

A **tornado chart** ranks parameters by how much each moves the output.

It answers *"what is this conclusion actually resting on?"* — which is the right
question for a scenario model and the one a good judge will ask. It is on the
cut list; if cut, the parameter table with sources and amber flags remains, and
that carries most of the honesty burden.

---

## What is deliberately excluded

- **Transport and collection.** Highly geography-specific; including them with
  invented numbers would add apparent rigour and real error.
- **Enzyme production burden.** Real and non-trivial. Excluding it makes the
  model **optimistic**, and the limitations document says so plainly rather than
  leaving it to be discovered.
- **End-of-life and displacement credits.** Allocation choices here can swing a
  result by more than the effect being measured, and defending them needs a full
  inventory.
- **Capital emissions.** Out of scope for a per-tonne operating comparison.

**The direction of the resulting bias is stated, not hidden.** Excluding enzyme
production makes the estimate optimistic. Saying that first is cheaper than
being asked.

---

## Claims permitted

**Permitted:** *"modelled"*, *"projected"*, *"scenario"*, *"under these
assumptions"*, *"avoided emissions relative to virgin polyester production"*.

**Not permitted:** *"achieves"*, *"saves"*, *"reduces"* as statements of
accomplished fact, and any figure presented without its interval.

Every LCA figure in the UI renders through `fmt.interval()` as `low – high`, and
carries the panel callout. **No LCA figure appears anywhere without both.**
