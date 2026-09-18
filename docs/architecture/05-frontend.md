# 05 — FRONTEND

**[Phase 6]** — the visual direction and the panel set are settled. Markup is
written in Phase 6.

**Vanilla ES modules, zero build step.** One page, seven panels, one state
object. Node is available but a `dist/` that must be rebuilt after any
last-minute copy change is a liability against "no build step at the venue".
Node stays for an *optional* pre-venue minify, nothing more. See D-010.

```
web/
  index.html  app.css
  vendor/ 3Dmol-min.js  LICENSES.md  fonts/
  js/ main.js  store.js  api.js  fmt.js
      panels/ feedstock results pareto structure carbon gate provenance export sequence
```

**`fmt.js` is the only number formatter.** `fmt.interval()` always returns
`low – high`. One module means interval-only rendering is enforceable rather
than aspirational — and a `grep` for direct number formatting elsewhere is a
complete audit.

---

## Visual direction — settled

Build **mockup #4**: light editorial surfaces, deep-green accent, **persistent
left sidebar** (`New design · Results · Validation · Impact · Library`).

**The sidebar is the highest-value element in any of the mockups.** When a judge
interrupts with "how do you know this works?", that is one click, not a scroll.

Merged in from the other mockups:

- **numbered panel headers** — `01 FEEDSTOCK SPEC`, `02 DESIGN PIPELINE` —
  matching the concept note's `<span class="num">` motif
- the **live pipeline-stage strip**, with a spinner on the running stage,
  driven by real SSE events rather than a timer

**Rejected: the dark treatment.** Muddy on a weak projector, breaks continuity
with the submitted PDF that is already in the judges' hands, and reads as the
generic AI dashboard every other team will have. See D-011.

### Design tokens — reuse exactly from `concept-note.html`

```
--ink        #14201c
--ink-soft   #4a5b55
--ink-faint  #7b8a85
--accent     #0d5c4a
--accent-soft #e6f2ee
--accent-line #bcd9d0
--amber      #8a5a12
--amber-soft #fdf4e3
--rule       #dfe6e3
--paper      #ffffff
```

**Add only** `--fail #8a1212` and a mono stack for hashes and sequences.
Adding more invites drift away from the submitted document.

### Typography — three faces, each with a job

- an **editorial serif** for headings — the main reason the mockups read as
  human-made rather than generated
- a **workhorse sans** for UI
- a **true mono** for sequences and hashes

**Self-hosted font files.** No web-font fetch to fail offline. Selection is
Q-006 in `memory/OPEN-QUESTIONS.md`; fallback is the local stack from
`concept-note.html`, which is safe but forfeits the typographic signal.

---

## Rules that keep it from reading as AI-generated

A hard requirement, not a preference. The tells are specific and each has a
specific remedy.

| Avoid | Do instead |
|---|---|
| One generic sans everywhere (Inter, Geist) | The deliberate three-face pairing above |
| Violet gradients, glow, glassmorphism, blur | Flat colour, hairline rules, **no shadows, no gradients** |
| Uniform rounded cards on an even grid | Panels sized to their content; **deliberately unequal** |
| Emoji icons; everything centred | Line icons or none; left-aligned, optically aligned numerals |
| "Empower your workflow" copy | Domain language with units: `min CA–CA to triad: 8.4 Å`, not `Distance: Good` |
| Suspiciously round numbers | **Real measured values** — `84.6%`, `0.573 s`, `1.36 GiB`, `7.1 s` |

**The last row is the strongest signal and it is free.** Round numbers read as
invented; measured numbers read as real. Domain specificity —
`S160/D206/H237`, `6EQE chain A`, `>PV-001` — is a watermark no generic mockup
reproduces.

**Tabular numerals in every data table**, so columns of figures align on the
decimal. Proportional numerals in a data table are a tell in themselves.

---

## Placeholder content in the mockups that must NOT survive

The mockups contain invented values. Every one of them is a liability, and two
of them are the specific claims most likely to be challenged.

| Mockup text | Ships as |
|---|---|
| `Stability ΔΔG (kcal/mol)` | **`stability proxy (a.u.)`** — ours is not a force field, and "which force field?" is the question that loses the room |
| `ESM2 + Rosetta` | **`ESM-2 650M + ProteinMPNN v_48_020`** — we do not use Rosetta |
| `12.4× enrichment`, `5/5 recovered`, `3/3 recovered` | **whatever the gate actually returns, including a bad number** |
| `1,420 kg CO₂e/t`, `71,000 t/yr` | **computed intervals**: `374–2,795 kg CO₂e/t`, `37,400–279,500 t CO₂e/yr` |
| `12,481 candidate mutations` | the real candidate count for the selected scaffolds |
| `Run ID #0047`, `Dataset v2025.08` | real run ids and the real benchmark version |

The earlier draft of this table suggested `380–1,420` per tonne. That was **also wrong**: it kept the mockup's invented `1,420` as the upper bound. The same two parameters that give `37,400–279,500 t/yr` give `374–2,795 kg/t`, and the two must stay consistent. The concept note's `40,000–280,000` rounds the low bound **up** by 7.0%, so the app shows the computed figures instead.

`12.4×` is the most dangerous number in the mockups. It is a plausible-looking
enrichment figure that no run produced, and shipping it would make the
centrepiece of the demo a fabrication.

---

## Panels

A **fixed header strip** carries two provenance chips —
`LAYER A — CACHED (2 entries)` in amber and `LAYER B — LIVE · 43 ms` in
accent — **so they appear in every photograph anyone takes.**

### Gate panel — **above the results**

Position is an argument: putting validation above output says it is the
centrepiece.

Contains: full copyable sha256; the freeze proof showing both commit dates and
the literal `git log --diff-filter=A …` command a judge can run on the laptop;
per-objective enrichment with the baseline distribution **as a histogram** and
the observed mean as a vertical rule; permutation p **with its method label**;
the ablation table; stability sign-agreement; the generated power note; and a
`PASS` / `FAIL` / `INCONCLUSIVE` chip.

**On FAIL the panel goes red and the design panel locks.** Rehearse
demonstrating the lock once — showing the gate can actually block the app is
what proves it is real rather than decorative.

The histogram matters more than the number: a baseline distribution with the
observed value marked on it is a claim a judge can evaluate by eye, where a
bare enrichment factor is a number they must take on trust.

### Feedstock panel

Sliders **with numeric entry and units**, three presets, and a **"compare to"
ghost overlay** pinning a previous spec so the judge watches the front *move*.

The ghost overlay is what converts "the numbers changed" into "the trade-off
moved", which is the actual scientific content of the interaction.

### Pareto panel

**Inline SVG, no chart library.** Front 1 in accent; dominated points in
`--ink-faint` at 25%; knee ringed; third objective as radius; click-selects and
drives the 3D viewer.

**A "show dominated" toggle.** 5,000 grey points behind a 40-point front is
visually persuasive that a real search happened — far more so than a clean front
alone, which looks like a drawing.

### Results table

Virtualised. **Vetoed candidates in a collapsed row with the reason** — the
veto count is evidence of domain knowledge, so it is shown rather than filtered
away.

### Structure panel

**Build the SVG sequence track first.** It is the WebGL-failure fallback *and*
the viewer's legend, and **it is not on the cut list whereas the viewer is.**
Then 3Dmol.

### Carbon panel

Interval bars, tornado sensitivity, and a header callout:

> *"Scenario model conditioned on the shortlist. Modelled, not measured. No
> wet-lab validation."*

That callout is not a disclaimer to be minimised. It is the sentence that makes
the rest of the panel defensible.

### Provenance panel

Cache table with **per-row Recompute** and a global **Verify-integrity**
button.

### Export panel

Order-sheet preview with **the CSV's first three rows rendered inline** — so
the artefact is visibly real rather than a promised download.

---

## 3D protein visualisation — three tiers

| Tier | Confidence | Mechanism |
|---|---|---|
| Live, in-app | **Confident** | 3Dmol.js vendored. Cartoon + surface, triad as sticks, mutations as spheres, dashed CA–CA distance labels, click-synced to the shortlist |
| High-res stills for deck/PDF | **Confident** | Offscreen render at 4×, saved as PNG. Clean; not ray-traced |
| Rotatable `.glb` in PowerPoint | **Likely — 2 unverified links** | PowerPoint **365** embeds `.glb` natively and Morph animates it; Office **2016** does not, and **both report as "16"**. Producing the `.glb` needs ChimeraX (free, not installed) |
| Interactive 3D in a PDF | **Rejected** | Only Acrobat renders embedded U3D/PRC; every other viewer shows a blank box |

The Office version is Q-002 and the ChimeraX decision is Q-003 in
`memory/OPEN-QUESTIONS.md`. Neither blocks anything: the first two tiers are
both confident and need nothing extra.

**Logo:** small, in the sidebar header and on the order-sheet letterhead. **Not
on the hero** — the serif headline is stronger there.

---

## Build order within Phase 6

1. `index.html`, tokens, `store.js`, `api.js`, and the **Layer A/B header strip**
2. **Gate panel first** — it is the centrepiece, so it is not the thing that
   runs out of time
3. Feedstock + results, end to end
4. Pareto SVG
5. Provenance + recompute
6. Carbon
7. Sequence paste with SSE
8. Sequence track, **then** 3Dmol

The ordering is the cut list read backwards: whatever is built last is whatever
can be dropped.

**Never cut:** the Layer A/B header strip, the recompute button, the
server-emitted caveats, or interval-only rendering.

---

## Built — Phase 6

Everything above shipped, with these deviations worth recording.

- **The sidebar order is as specified** (`New design · Results · Validation ·
  Impact · Library`) but **the app opens on Validation**, because the demo
  script's Beat 2 opens on the gate panel before showing a single prediction.
  The Results view carries a condensed verdict banner above the table, so the
  argument "validation sits above output" is made in both places.
- **`showDominated` defaults to ON.** A clean front on an empty axis looks like
  a drawing; the same front against 2,053 plotted candidates looks like a
  search. The toggle reads "Hide dominated".
- **Point radius encodes the number of substitutions**, which makes the
  additivity bias visible rather than merely disclosed: summed per-substitution
  scores grow with mutational load, so the large points drift right on their
  own.
- **The tornado is an exact decomposition, not a sampled one** (D-028). A
  conventional tornado needs a central case and this model does not have one.
- **The 3D viewer loads lazily** from `vendor/3Dmol-min.js`, so a viewer failure
  cannot stop the rest of the page rendering. Three fallbacks are wired: script
  load failure, structure fetch failure, and WebGL refused by the display.
- `dom.js` was added: a 60-line element builder. Everything the server sends
  goes in through `textContent`, so a caveat or a scaffold note cannot become
  markup.

**`tests/test_frontend_contract.py` is the audit this document asked for.**
There is no bundler, so nothing else catches a mistyped import path or a font
that was never vendored, and a broken relative path is a blank page at the
venue.

---

## Rebuilt to Image A

The section above was written from the mockups; the first implementation was
written from **this document** rather than from the mockups themselves, and was
missing seven of Image A's screens as a result. See D-031.

`docs/product/mockups/` now holds all five images. `handout.md` §0 is the
manifest and takes precedence over the prose here where the two differ.

| | |
|---|---|
| `image-A-build-target.png` | **The specification.** Seven screens |
| `image-B-rejected-dark.png` | Rejected as a direction. Two ideas only: numbered panel headers, and the four-stage pipeline strip |
| `image-C-logo.png` | The logo. Redrawn as `web/assets/logo-mark.svg` |
| `other-mockup-2.png`, `other-mockup-3.png` | The remaining explorations, kept for the record |

### Screens, and where each one lives

| Image A screen | Route | Module |
|---|---|---|
| 1 Homepage | `#home` | `panels/home.js` |
| 2 Feedstock input | `#design` | `panels/feedstock.js` + the stage strip in `main.js` |
| 3 Design results | `#results` | `panels/pareto.js`, `panels/results.js` |
| 4 Variant detail | `#variant` | `panels/variant.js` |
| 5 Validation gate | `#validation` | `panels/gate.js` |
| 6 Impact | `#impact` | `panels/carbon.js` |
| 7 About | `#about` | `panels/about.js` |

### What was taken, and what was refused

**Taken:** the persistent sidebar with Settings/Help pinned, the serif/sans/mono
split, the generous whitespace, hairline rules instead of shadows, the small
all-caps eyebrows, green as an accent and never a large fill, the numbered
stepper, the stage cards with tick/spinner/hollow dots, the tab rows, the
DESIGN SPACE callout, the mutation-map chips, the sequence block with a copy
button, and the footer line *"Computational predictions only. Not
experimentally validated."*

**Refused:** every number, and the photography. The textile images are of
unknown origin, so the hero is rendered from PDB coordinates and the About
portrait is a flat editorial card. `1,800 kg` for mechanical recycling is
refused specifically: there is no defensible published figure for dyed
cotton-blended textile shoddy, so that bar reads **NOT MODELLED** and says why.
