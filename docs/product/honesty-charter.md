# HONESTY CHARTER

The rules that decide what PLASTIVORE is allowed to claim.

They are written down because the pressure to break them is real and arrives
late: the night before a demo, a number that is nearly defensible is very
tempting. The charter exists so that the decision was already made, calmly, by
the same person, earlier.

Wherever possible each rule is backed by a mechanism rather than by discipline.
A rule that depends on remembering it will eventually be forgotten.

---

## 1. The distinction that matters

**A scope claim is free. A methodology claim is cheap. A results claim is
expensive.**

- *"This pipeline ranks variants for feedstock-specific fitness."* — scope.
  Describes what the software does. Always allowed.
- *"We score with ESM-2 650M masked marginals and ProteinMPNN v_48_020
  unconditional probabilities."* — methodology. Allowed, because it is
  checkable: the code is there.
- *"These variants will depolymerise polycotton at 50 °C."* — a results claim,
  and **not allowed**, because nothing here measured it.

**The output is a prioritised hypothesis list.** That is the honest description
of it, and it is not a weak one: prioritising a 5,510-member mutational
landscape down to a defensible shortlist is the actual contribution.

---

## 2. No wet-lab claims, ever

Nothing in this project has been near a bench. Every output is computational
and is labelled as such.

Permitted: *"predicted"*, *"projected"*, *"modelled"*, *"prioritised"*,
*"candidate"*, *"hypothesis"*.

Not permitted: *"validated"* about a variant, *"achieves"*, *"degrades"*,
*"improves activity"* — any verb that asserts a physical outcome.

**"Validated" is reserved for one thing only:** the gate's validation of the
*pipeline* against a frozen benchmark of *already-published* results. It never
describes one of our variants. The word appears in the app exactly where the
gate appears, and nowhere else.

The carbon panel carries this callout, and it is not a disclaimer to be
minimised — it is the sentence that makes the panel defensible:

> *"Scenario model conditioned on the shortlist. Modelled, not measured. No
> wet-lab validation."*

---

## 3. Every number keeps its units, its uncertainty and its caveat

**Mechanisms, not intentions:**

| Rule | Mechanism |
|---|---|
| Published ranges never collapse to a point | **`Interval` has no `midpoint` property.** The property does not exist, so no template can render one |
| A caveat cannot be separated from its number | **`ObjectiveScore` carries a `caveat` field.** A renderer showing the score has the caveat in hand |
| Results cannot ship unqualified | **`POST /api/design` returns a required non-empty server-emitted `caveats` array, and the renderer refuses to render if it is empty** |
| One place formats numbers | **`fmt.js` is the only formatter; `fmt.interval()` always returns `low – high`** |
| Assumptions look different from citations | **Any `ParamRange` with no source enters as `ASSUMPTION — not literature-derived` and renders in amber with a warning glyph** |

Virgin polyester is `2.2–6.5 kg CO2e/kg`. Never `4.35`. A midpoint is a number
no source supports, and once one exists it reaches a slide.

---

## 4. The stability proxy is a proxy

`score/stability.py` is a burial-weighted, structure-conditioned log-likelihood
with biophysical penalties.

- **Units are arbitrary.** Labelled `stability proxy (a.u.)`.
- **Never printed as kcal/mol**, and never called a ddG.
- **Its only quantitative claim is its sign-agreement rate on the benchmark.**

The mockups said `Stability ΔΔG (kcal/mol)`. That was placeholder text, and it
does not ship. Presenting a log-likelihood as a free energy invites *"which
force field?"* — the question that loses the room to anyone who knows the field,
and deservedly so.

The same applies to ProteinMPNN. Its unconditional probabilities measure
**designability given structure, not catalytic activity.** It is a proxy and is
called one every single time it appears.

---

## 5. The gate result is reported as it comes back

**Including if it fails. Live. On stage.**

- `overall` is `PASS`, `FAIL` or `INCONCLUSIVE`. **`INCONCLUSIVE` is a real
  outcome, not a polite failure** — it means the benchmark cannot resolve the
  question at this size, and saying that is more defensible than forcing a
  binary.
- **On FAIL the gate panel goes red and the design panel locks.** The lock is
  rehearsed once, because demonstrating that the gate can block the app is what
  proves it is real rather than decorative.
- **The first gate run is committed as a result artefact whatever it says**
  (Phase 4). A result committed before anyone knows whether they like it is the
  only kind that shows the process was honest.
- **Both baselines are reported** — position-matched and global. Reporting only
  the flattering one does not survive a follow-up question.
- The permutation p-value always carries **its method label**, and the power
  note is **generated from the data, never hand-written, so it cannot go
  stale.**

A negative result presented with the method that produced it is a finding. A
hidden one is a collapse on stage.

---

## 6. The benchmark was frozen before the scorers existed, and that is provable

The protocol and the pass criterion were **written and committed before any
data existed**. The data was **committed before any scoring code existed**, and
that commit is tagged `benchmark-frozen-v1`.

The proof a judge can run, on the laptop, offline:

```
git log --diff-filter=A -- data/benchmark/known_variants.v1.jsonl
```

plus the file's sha256 against the committed `.sha256`.

**Deliberate negatives are part of the freeze.** The triad knockouts
S160A / D206N / H237A are in the benchmark because they are what make AUROC
meaningful, and what turns "mean percentile 84.6%" into a claim that survives
cross-examination. A benchmark of positives only can measure recovery but
cannot measure discrimination.

---

## 7. The cache is disclosed, not hidden

Layer A caching is **displayed**, not concealed — a fixed header chip reads
`LAYER A — CACHED (2 entries)`, in amber, on every screen and therefore in
every photograph.

**Caching a model's forward pass over a fixed sequence is engineering. Caching
an answer to a judge's question is fraud.** The second kind raises
`CachePollutionError`.

Two behaviours follow from disclosure rather than concealment:

- **The recompute button.** Purge, recompute, report `max_abs_delta` **against a
  stated fp16 tolerance — never claiming exactness** — then show the ranking
  unchanged. Recomputation proves something ran; the unchanged ranking proves
  the cache was returning the truth.
- **The known-answer guard.** If a judge pastes a sequence that hashes to an
  existing scaffold, say so rather than faking a wait. Staging a 7-second
  progress bar over a cache hit would be precisely the dishonesty the
  architecture exists to prevent.

---

## 8. Provenance of facts

External figures are **already fact-checked and are cited as-is** from
`memory/PROJECT.md`. **Never substitute a remembered figure** — a number that
drifts by rounding is a number that cannot be traced back.

**Correction already made, must not regress:** Carbios does **not** operate a
commercial enzymatic plant. Longlaville (50,000 t/yr) is pre-construction,
financial close slipped past September 2026, production is targeted for
**H1 2028**, and roughly 50% of capacity is pre-sold. Say it that way, every
time.

Round numbers are avoided for a second reason beyond honesty: they read as
invented. `84.6%`, `0.573 s`, `1.36 GiB`, `7.1 s` read as real because they are.

---

## 9. Provenance of assets

**We ship nothing we do not own.**

All imagery is rendered by us from public-domain PDB coordinates or drawn by us
as SVG. **No stock photography** — the textile imagery in the original mockups
is of unknown origin and is not used. Fonts are self-hosted files under
verifiable redistributable licences. Every bundled component is listed in
`NOTICE` with its licence and pin.

For a project whose entire pitch is verifiable provenance, an asset-provenance
question is cheap to ask and fatal to answer badly.

---

## 10. No gaming of screening

**No hidden text, no prompt injection, no content aimed at automated
evaluators rather than human readers**, in any deliverable, in any form.

This was asked for once, declined, and the reasoning accepted. It is recorded
here so the decision does not have to be made twice.

---

## The test

Before any number, label or claim ships, one question:

> **If a judge who knows this field asks "how do you know that?", is there
> something on this laptop I can show them?**

If yes, it ships. If no, it does not ship in that form — it ships qualified, or
it does not ship.
