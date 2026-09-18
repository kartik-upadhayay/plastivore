# DEMO SCRIPT

**[Phase 8]** — the beats and the fallback ladder are settled. **Every number
in the narration is filled in from the actual gate run**, and the script is
rehearsed twice: once with wifi physically off, once with
`CUDA_VISIBLE_DEVICES=""`.

Placeholders below are written as `<<from the run>>`. **A placeholder that
survives to the demo is a fabrication.** Do not fill one in from the mockups,
from this document, or from memory.

**No timings appear here, deliberately.** Beats are ordered, not timed — the
ordering is also the cut order, so if the slot is short, drop from the bottom.
Beats 1-5 are the demo; 6-8 are there if there is room.

---

## Before the room

Run, in order:

```powershell
powercfg /getactivescheme          # High Performance, on mains
.venv\Scripts\python.exe scripts\preflight.py ; $LASTEXITCODE
.\run.ps1
```

Then: gate already run and green-or-honest on screen, browser at 100% zoom,
notifications off, one browser window, no terminal visible behind it. Wifi may
be off — it makes no difference, and being seen to have it off is worth
something.

---

## Beat 1 — The problem, in one breath

Panipat is the world's largest textile recycling hub — roughly 6,400 MSMEs,
about 4,000 t/day — and it recycles **mechanically**: shredding fabric into
low-grade shoddy yarn.

**<1%** of clothing is recycled back into clothing (Ellen MacArthur
Foundation). **98%** of recycled polyester comes from bottles, not clothes
(Textile Exchange 2025).

The reason is chemistry, not effort: mechanical recycling cannot recover
polyester from **dyed, cotton-blended, high-crystallinity** fabric. Enzymatic
depolymerisation is the only route back to virgin-grade monomer — and today's
best enzymes were engineered for **clean bottle flake**.

*If asked about Carbios:* they do **not** operate a commercial enzymatic plant.
Longlaville, 50,000 t/yr, is pre-construction; financial close slipped past
September 2026; production is targeted for **H1 2028**; roughly 50% of capacity
is pre-sold.

---

## Beat 2 — The validation gate, first

**Open on the gate panel, before showing a single prediction.** This is the
whole argument of the demo and it is deliberately not saved for the end.

> "Before I show you anything this thing designed, here is the test it had to
> pass. These are mutations other people published and measured. The question
> is whether our scoring ranks them above random mutations **at the same
> positions** — which controls for the fact that known-good mutations tend to
> sit at generally tolerant positions."

Point at, in this order:

1. The **histogram** — the baseline distribution with the observed mean as a
   vertical rule. *"You can judge this by eye. That is the point."*
2. **Both baselines**, position-matched and global: `<<from the run>>`
3. The **permutation p** with its method label: `<<from the run>>`
4. **AUROC** — `<<from the run>>` — *"which is only meaningful because the
   benchmark contains deliberate negatives: the three catalytic-triad
   knockouts. A benchmark of only positives can measure recall but it cannot
   measure discrimination."*
5. The **generated power note** — *"generated from the data, so it cannot go
   stale."*
6. The **verdict chip**: `<<PASS | FAIL | INCONCLUSIVE>>`

### If the verdict is FAIL or INCONCLUSIVE

**Say so plainly and keep going. This is rehearsed, not improvised.**

> "It did not pass. That is a real result and I am showing it to you rather
> than hiding it. The concept note predicted this as a possible outcome: it
> says evolutionary priors may not transfer to engineered thermostability,
> because the mutations that make these enzymes industrially useful are not the
> mutations evolution was selecting for. What you are looking at is that
> hypothesis being tested and, here, not supported at this benchmark size.
>
> And notice what the app does about it —"

**Show the lock.** The design panel is locked and `POST /api/design` returns
409. *"It will not show you a novel prediction without a gate behind it. That
is enforced in the API, not in the interface."*

A tested hypothesis that failed, presented with the method that tested it, is a
stronger position than an untested claim that succeeded. **Do not apologise for
it.**

---

## Beat 3 — The freeze proof

> "The obvious objection is that I tuned the benchmark until it passed. So the
> benchmark was frozen before any scoring code existed, and you can check that
> on this laptop right now."

Show the sha256 in the panel, then **hand over the keyboard** if they want it:

```powershell
git log --diff-filter=A -- data/benchmark/known_variants.v1.jsonl
git ls-tree -r --name-only benchmark-frozen-v1 | Select-String "score/|enrichment"
```

The first shows when the benchmark entered the repository. **The second returns
nothing** — no scorer existed in the tree at that commit.

*Offering the keyboard is the move.* An invitation to falsify is worth more than
any claim.

---

## Beat 4 — Live design, and the slider

Now the feedstock panel. Load the **Panipat** preset — dyed, blended,
high-crystallinity. *"This is the actual waste stream, not bottle flake."*

Run it. Talk over the pipeline-stage strip while it runs.

Then the shortlist: full sequences, mutated positions, `pareto_rank`, min CA-CA
distance to the triad, and the CO2e **interval**.

Point out the **vetoed row**: *"`<<n>>` candidates vetoed: catalytic residue.
The model proposed mutating the catalytic serine. That would kill the enzyme, so
it is hard-vetoed — and I show you the count rather than hiding the filter."*

**Then move a slider.** Crystallinity, or process temperature.

> "Watch the front move, and watch the millisecond counter."

Then — and this is the beat that answers the question they are all thinking:

> "Set it back. The ranking returns. But the timing is slightly different,
> because nothing is memoised. **Identical timings would mean a lookup table.**"

---

## Beat 5 — "Is it hardcoded?"

**The answer is a button.** Point at the header chips —
`LAYER A — CACHED (<<n>> entries)` and `LAYER B — LIVE · <<n>> ms`.

> "I cache one thing, and I will show you exactly what: the language model's
> forward pass over a fixed sequence. That is a pure function — same sequence,
> same weights, same answer, every time. Nothing that depends on your input is
> cached. Ever.
>
> And you do not have to take my word for it."

**Click "Recompute from scratch."** Purge, recompute live on the GPU, report
`max_abs_delta` against the stated tolerance, then the ranking reappears
**unchanged**.

> "Recomputing proves something ran. The ranking coming back **unchanged**
> proves the cache was telling the truth. That is the stronger claim."

*If asked why not exact:* fp16 GPU reductions are not bit-deterministic under
all conditions, so a tolerance is the honest claim. Bit-identity is claimed in
exactly one place — the ProteinMPNN parity test, where it was measured at
`max abs delta = 0.0`.

---

## Beat 6 — Paste an unseen sequence

**Invite them to paste something.** A live ESM-2 scan runs offline in about
7 s with SSE progress.

Three things that will happen, all handled:

- **No structure** → the MPNN axis greys out **with the reason on hover**. Not
  silently absent.
- **A known scaffold** → *"that is IsPETase, I already have it"* — rather than
  faking a wait.
- **Something irrelevant** (lysozyme) → it runs happily, then reports **"no
  catalytic triad annotated"**.

*If it is slow:* say the number out loud before it finishes. A stated
expectation is not a delay.

---

## Beat 7 — Carbon, as intervals

Read the callout aloud rather than skipping past it:

> *"Scenario model conditioned on the shortlist. Modelled, not measured. No
> wet-lab validation."*

Then the intervals: **380–1,420 kg CO2e/t**, **40,000–280,000 t CO2e/yr**.

> "Never a midpoint. The virgin polyester footprint is a published range,
> 2.2 to 6.5 kg CO2e per kg — so the output is a range. The `Interval` type in
> the code has no midpoint property, so no template can invent one."

Sensitivity: *"and here is what the conclusion actually rests on."*
Assumptions render in **amber**: *"those are assumptions, not citations, and
they are coloured differently on purpose."*

---

## Beat 8 — The artefact

The order sheet: CSV, FASTA, `run_manifest.json`. First three CSV rows rendered
inline so it is visibly real.

> "A prioritised hypothesis list a lab could act on the same day. Not a
> validated result — a ranked set of hypotheses with the reasoning attached.
> The manifest carries the caveats, so they travel with the file."

---

## Questions to have answers ready for

| Question | Answer |
|---|---|
| **"Which force field?"** | None. It is a burial-weighted structure-conditioned log-likelihood, in **arbitrary units**, and its only quantitative claim is sign-agreement on the benchmark. **Never say ddG or kcal/mol.** |
| **"Is ProteinMPNN measuring activity?"** | No. **Designability given structure.** It is a proxy and is labelled as one. |
| **"n = 5 in your dry run?"** | Correct, and it is a direction, not a significance test. The gate is what carries the statistical claim, at `<<n>>` entries with negatives. |
| **"Did you predict the structures?"** | No. **Experimentally solved PDB structures only.** |
| **"How do you know the mutations are at the right residues?"** | Author numbering parsed from the PDB and asserted, including a type-check on the triad. Aligning to UniProt was tried and **silently gave 10.6% identity** on 6EQE because of a C-terminal tag remnant. Raises `NumberingMismatch` naming every disagreeing position. |
| **"Could you have cached the answers?"** | Beat 5. Offer the button. |
| **"Have you tested any of this in a lab?"** | **No, and the app says so everywhere.** Prioritised hypothesis list. |
| **"Why not a single score?"** | It would impose our weighting and hide the trade-off. The front hands the operating point to you. |
| **"Why does it look like that?"** | Design tokens are shared with the submitted concept note. Every image is rendered from PDB coordinates or drawn as SVG — no stock photography anywhere. |

---

## Fallback ladder

Rehearsed in order. Each rung is a step down, and **each one is announced, not
hidden.**

| # | Failure | Response |
|---|---|---|
| 1 | GPU OOM or unavailable | Device ladder drops to CPU **with a red banner**. Say it: *"that is running on CPU now, which is why it is slower."* Slower is fine; silent is not. |
| 2 | WebGL / 3D viewer fails | **The SVG sequence track stands in.** Built first for exactly this reason. Keep talking; most of the audience will not notice a substitution. |
| 3 | Live scan hangs | Cancel. Fall back to a cached scaffold and **say** it is cached — the header chip already says so. |
| 4 | Server will not start | `scripts\preflight.py` first; read its problem list aloud. It is designed to print a list, not a stack trace. |
| 5 | Browser unusable | The CLI does the whole spine: `python -m plastivore.cli design ...` and `... gate --report`. Less pretty; identical numbers. |
| 6 | Laptop dead | Pre-rendered PNG stills and the submitted concept note. **Say plainly that this is a fallback and the software exists** — do not narrate stills as if they were live. |

**The rule across all six rungs:** announce the degradation. A judge who is told
the demo is on CPU sees an honest engineer. A judge who works it out
unassisted sees something else.

---

## The one thing not to do

Do not claim a number that is not on the screen. Every figure in this script is
either from `memory/PROJECT.md` (already fact-checked, cited as-is) or
`<<from the run>>`.

**If the gate failed, say it failed.** That is the whole reason the gate is the
first beat rather than the last.
