# GLOSSARY

Terms a judge might ask about, and terms the code uses without explanation.
Written so a non-specialist can follow the demo narration, and so that UI copy
and docs use one vocabulary rather than three.

---

## The chemistry and the waste stream

**PET** — polyethylene terephthalate. The polyester in both drinks bottles and
clothing. Chemically the same polymer in each; industrially treated as two
different worlds, which is the gap this project addresses.

**Depolymerisation** — breaking a polymer back into its constituent monomers.
For PET the products are **TPA** (terephthalic acid) and **EG** (ethylene
glycol), with **MHET** (mono-(2-hydroxyethyl) terephthalate) as the
intermediate. Recovered monomer can be repolymerised to virgin-grade material,
which is what distinguishes it from downcycling.

**Mechanical recycling** — shredding fabric and respinning the fibre. Fibre
length drops each cycle, so quality falls. In Panipat the product is **shoddy
yarn**: low-grade, used for blankets and industrial felt.

**Downcycling** — recycling that yields a lower-value material than the input.
Mechanical textile recycling is structurally downcycling; this is a limit of
chemistry, not of effort or investment.

**Crystallinity** — the fraction of the polymer in ordered, tightly packed
domains rather than disordered amorphous ones. Enzymes can only attack chains
they can physically reach, so **high crystallinity means slow hydrolysis**.
Bottle flake is typically amorphised before enzymatic treatment; textile
polyester is often highly crystalline and cannot be pretreated as cheaply.

**Tg (glass transition temperature)** — the temperature at which an amorphous
polymer softens from glassy to rubbery. For PET it is around 70 C. Chain
mobility rises sharply above Tg, so enzymatic depolymerisation is much faster
near or above it. This is why a thermostable enzyme is worth so much: it lets
the reaction run where the substrate is accessible.

**%owf** — "on weight of fibre". The textile industry's unit for dye and
finishing-agent loading: grams of dye per 100 g of fibre. Dye load matters
because dyes and finishing agents can adsorb to the enzyme or block the
substrate surface.

**Blend fraction** — in this project, the PET fraction of a blended fabric.
A 50/50 polycotton has `blend_pet_fraction = 0.5`. Cotton is not a substrate
for a PET hydrolase, so it dilutes the accessible material and physically
obstructs it.

**Feedstock** — the input waste stream, described by polymer, crystallinity,
dye load, blend fraction, process temperature, pH, particle size, pretreatment
and throughput. **Every feedstock field is judge-adjustable, therefore every
feedstock field is Layer B.**

---

## The enzymes

**PET hydrolase** — an enzyme that cleaves the ester bonds in PET. The ones
here are cutinase-family serine hydrolases.

**IsPETase** — the PET hydrolase from *Ideonella sakaiensis*, the reference
scaffold for this project. Structure **6EQE**, chain A, author numbering
**29-293**.

**Catalytic triad** — the three residues that perform catalysis in a serine
hydrolase: a **serine** nucleophile, a **histidine** general base and an
**aspartate** that orients the histidine. In 6EQE author numbering:
**S160 / D206 / H237**. Mutating any of the three destroys activity, which is
why `score/active_site.py` **hard-vetoes** triad mutations and why the triad
knockouts S160A / D206N / H237A are in the benchmark as **deliberate
negatives**.

**Oxyanion hole** — backbone amide groups that stabilise the negatively charged
transition state during catalysis. Second only to the triad in sensitivity.

**First shell** — residues within about 6 A of the active site. Mutations here
are **flagged and penalised, not vetoed**: they are where real activity gains
often come from, and vetoing them would remove exactly the interesting designs.

**LCC** — leaf-branch compost cutinase. **LCC-ICCG** is its engineered
thermostable variant, carrying F243I, Y127G and the **S238C-D283C disulfide**.
Achieves roughly 90% depolymerisation in about 10 h, but needs amorphised flake
at 72 C (Tournier et al., *Nature* 580, 2020).

**FAST-PETase** — a 5-substitution IsPETase variant that works on untreated
post-consumer PET at 30-50 C (Lu et al., *Nature* 604, 2022). Its five
substitutions are primary ground truth for the validation gate.

**ThermoPETase, DuraPETase, HotPETase** — further engineered IsPETase variants;
subsets of their substitutions contribute benchmark entries.

**Epistatic set** — a group of mutations whose combined effect is not the sum
of the individual effects. The S238C-D283C disulfide is the clear case: each
cysteine alone is neutral or mildly destabilising, and only the pair forms the
bond. Marked `is_epistatic_set` in the benchmark so it is never scored as two
independent singles.

---

## The models

**ESM-2 650M** — a protein language model. Trained only on sequences, with no
structural or functional labels, to predict masked residues. Its probability for
a residue at a position reflects how consistent that residue is with everything
evolution has produced at comparable positions.

**Masked marginal** — the scoring method used here. Mask one position, ask the
model for its distribution over the 20 amino acids, and score a substitution as
`log P(mutant) - log P(wild-type)` at that position. One forward pass per
position gives all 19 substitutions at that position. **This is what "ESM-2
score" means throughout this project.**

**ProteinMPNN** — a graph neural network that predicts which amino acid belongs
at each position **given the backbone structure**. Checkpoint `v_48_020`.

**Unconditional probabilities** — ProteinMPNN's per-position distribution
computed without conditioning on any decoded neighbours. The mode used here,
kept as the default so the measured numbers reproduce exactly.

**Designability** — what ProteinMPNN actually measures: how well a residue fits
the local structural environment. **It is not catalytic activity.** It is a
proxy, and must be described as one every time it appears.

**Percentile** — where a given substitution's score falls in the distribution of
all substitutions scored by that method. Percentiles, not raw scores, are what
the two methods can be compared on, because their raw scales are unrelated.

---

## The scoring and ranking

**Objective** — one axis a variant is scored on: intrinsic likelihood,
stability proxy, active-site integrity, feedstock fit. Each is an
`ObjectiveScore`, and **each carries its own `caveat` field so the caveat
travels with the number.**

**Stability proxy (a.u.)** — a burial-weighted, structure-conditioned
log-likelihood with biophysical penalties. **Arbitrary units. Never printed as
kcal/mol.** Its only quantitative claim is its sign-agreement rate on the
benchmark.

**ddG** (written `ΔΔG` in the literature) — the change in folding free energy
caused by a mutation, in kcal/mol. **This project does not compute it.** The
mockups said `Stability ΔΔG (kcal/mol)` and that was placeholder text; the real
label is `stability proxy (a.u.)`. Calling our number a ddG invites "which
force field?", which is the question that loses the room.

**Burial** — how enclosed a residue is by the rest of the protein, approximated
here by neighbour counts at 8 and 10 A and a CA-depth proxy. Buried positions
tolerate change less well, so stability penalties are weighted by burial.
**stdlib and numpy only — no DSSP.**

**Pareto front** — the set of variants that no other variant beats on every
objective at once. Ranking by a single weighted score would hide the trade-off
and force our weighting on the judge; a front shows the trade-off and **lets
the user pick the operating point.** "Front 1" is the non-dominated set;
"dominated" points are beaten on every axis by at least one front-1 point.

**Non-dominated sort** — the algorithm that assigns each candidate a
`pareto_rank`: front 1 is non-dominated, front 2 is non-dominated once front 1
is removed, and so on. Vectorised here.

**Crowding distance** — how isolated a point is along the front. Used to spread
the shortlist across the trade-off rather than clustering it in one corner.

**Knee** — the point of maximum curvature on the front, where the trade-off
turns least favourable. Ringed in the Pareto panel as a suggestion, never as
the answer.

**Structural coverage** — which positions have resolved structural coordinates.
ESM-2 covers 290 positions of IsPETase; ProteinMPNN covers only the **265
resolved** ones. The front is computed **over the intersection of positions
where all selected objectives are defined**, and the number of candidates
dropped for lack of structural coverage is **reported, not hidden.**

---

## The validation

**Ground truth** — mutations with published, measured effects. Here: the
FAST-PETase, LCC-ICCG, ThermoPETase, DuraPETase and HotPETase substitutions,
plus deliberate negatives.

**Enrichment (primary test)** — do known beneficial mutations score better than
random mutations? Reported as an enrichment factor against a baseline.

**Position-matched baseline** — random mutants drawn **at the same positions as
the known beneficial ones**. This controls the confound that known beneficial
mutations tend to sit at generally tolerant positions, which would inflate a
naive global comparison. **Both position-matched and global baselines are
reported.**

**Permutation p-value** — the significance test used. Shuffle the labels many
times, recompute the statistic, and ask how often chance alone beats the
observed value. Makes no distributional assumption, which matters at this
sample size. Always shown with its method label.

**Bootstrap CI** — a confidence interval obtained by resampling the known set
with replacement. Communicates how much the estimate would move with a slightly
different benchmark.

**AUROC** — area under the receiver-operating-characteristic curve: the
probability that a randomly chosen positive scores above a randomly chosen
negative. 0.5 is chance. **Only meaningful because the benchmark contains
deliberate negatives** — the triad knockouts. Without negatives, "mean
percentile 84.6%" cannot survive cross-examination.

**Recovery (secondary test)** — of the known beneficial mutations, how many
appear in the top-k the pipeline proposes.

**Stability sanity** — does the stability proxy at least agree in *sign* with
published effect directions? Reported as a **sign-agreement rate**, and that is
the only quantitative claim the proxy makes.

**Ablation** — rerunning with objectives removed (ESM-only, MPNN-only) to show
each one contributes. Evidence that the combination is doing work.

**Power note** — a statement of what effect size this benchmark size could
actually detect. **Generated from the data, never written by hand, so it cannot
go stale** when the benchmark changes.

**The gate** — `validation/gate.py`. Returns `overall` in
`{PASS, FAIL, INCONCLUSIVE}` and mints a token. **`POST /api/design` returns
409 without a valid current token.** `INCONCLUSIVE` is a real outcome, not a
polite failure: it means the benchmark cannot resolve the question at this size.

**Freeze proof** — evidence that the benchmark was fixed before any scoring code
existed, so it cannot have been tuned to pass. The proof is the benchmark file's
sha256 plus `git log --diff-filter=A` showing the commit that first added it,
demonstrably before any file under `src/plastivore/score/` or
`validation/enrichment.py`. A judge can run the command on the laptop.

---

## The carbon model

**LCA** — life-cycle assessment. Accounting for the emissions of a product or
process across its life cycle.

**CO2e** — carbon dioxide equivalent. All greenhouse gases converted to the
warming effect of an equivalent mass of CO2.

**Interval** — how every LCA output is reported: `low, high, p05, p50, p95,
unit`. **The `Interval` type deliberately has no `midpoint` property**, so no
template can render fake precision from a published range.

**Monte Carlo** — sampling each uncertain parameter from its range many times to
propagate uncertainty into the output interval. **Fixed seed**, so a judge can
click twice and get the same interval.

**ParamRange** — one LCA input with a low and high bound and a source. Any
parameter with no literature source enters as
`source="ASSUMPTION — not literature-derived"` and renders in amber with a
warning glyph.

**Tornado chart** — a sensitivity display ranking parameters by how much each
one moves the output. Answers "what is this conclusion actually resting on?"

---

## The architecture

**Layer A (intrinsic, cacheable)** — any tensor that is a pure function of
*(sequence, structure, model weights, model parameters)* and nothing else: the
ESM-2 `(L, 20)` matrix, the MPNN `(L, 21)` matrix, structural geometry.

**Layer B (derived, never cached)** — everything downstream of any
judge-adjustable input: feedstock fit, objective assembly, non-dominated
sorting, top-k, the LCA Monte Carlo, every rendered number. **Recomputed every
request.**

> Caching a model's forward pass over a fixed sequence is engineering. Caching
> an answer to a judge's question is fraud.

**CachePollutionError** — raised by `CacheStore.put()` and the `@cached`
decorator when a `FeedstockSpec` or any feedstock field name appears in the
bound arguments. The boundary is **enforced, not conventional.**

**Provenance overlay** — the annotation on every figure giving its tier,
timestamp, model and duration. When a judge asks "is this hardcoded?", the
answer is a button.

**SSE** — server-sent events. A one-way stream from server to browser, used to
push progress during a live 7 s scan. Chosen over WebSockets because it is
`write(); flush()` in a thread and needs no framework.

**Scaffold** — a characterised wild-type enzyme with a solved structure, used as
the starting point for design. The library is `data/scaffolds/library.json`.

**Order sheet** — the export artefact: CSV, FASTA and `run_manifest.json`, with
HTML and codon-optimised DNA after. **Synthesis-ready, not validated** — a
prioritised hypothesis list a lab could act on, explicitly labelled as such.
