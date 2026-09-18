# PRD — PLASTIVORE

**No durations or hour budgets appear in this document, deliberately.** Phases
are ordered, not timed. Order is what matters; a schedule would be a guess
committed to paper.

---

## What we are building

An AI enzyme-design engine for the textile waste that cannot be recycled.
Theme: **Net Zero AI Architecture**.

A feedstock spec goes in — polymer, crystallinity, dye load, blend fraction,
target process temperature. A ranked shortlist of engineered PET-hydrolase
variants comes out, each with a full amino-acid sequence, mutated positions, a
3D view of those mutations relative to the catalytic triad, a stability proxy,
and CO2e avoided per tonne as an interval.

Output artefact: a **synthesis-ready order sheet** a lab could act on the same
day. Synthesis-ready describes the format, not the evidence.

---

## Who it is for, in the room

Two audiences, and they ask different questions.

**The judge who knows protein engineering** will ask which force field, whether
the triad was protected, what the baseline was, and whether the benchmark was
frozen. The gate panel, the veto count, the a.u. labelling and the freeze proof
exist for this person. They are the person most able to end the pitch with one
question, and most able to be impressed.

**The judge who does not** will ask whether it actually runs and whether the
numbers are real. The Layer A/B header strip, the visible latency, the
recompute button and the live sequence paste exist for this person.

Neither audience is served by claims. Both are served by things that can be
checked on the laptop, in the room.

---

## Success criteria

### Must be true to have shipped

1. **Live, not hardcoded.** A judge changes any feedstock input and the numbers
   recompute. Enforced, not claimed — see `docs/architecture/03-live-cached-boundary.md`.
2. **The gate runs live, including if it fails.** `POST /api/design` returns 409
   without a valid gate token. On FAIL, the design panel locks.
3. **The freeze proof holds.** The benchmark's sha256 and the
   `git log --diff-filter=A` output show it was fixed before any scoring code
   existed, and a judge can run that command on the laptop.
4. **The recompute button proves the cache was truthful** — purge, recompute,
   report `max_abs_delta` against a stated tolerance, and show the ranking
   unchanged.
5. **Offline end to end.** No network on the shipping path.
   `scripts/preflight.py` asserts it, and one rehearsal runs with wifi
   physically off.
6. **Every number is qualified.** Server-emitted non-empty `caveats`, caveats
   carried on each `ObjectiveScore`, intervals with no midpoint, the stability
   proxy in a.u.
7. **The concept note's spec is met**: 10-20 variants with full sequences,
   combinatorial variants, a Pareto front the user picks from, four validation
   tests, and experimentally solved structures only.

### Explicitly not a success criterion

**That the enrichment test passes.** That is a scientific result, not a
deliverable. If it comes back negative it is presented as a real finding about
the limits of evolutionary priors, exactly as the concept note predicted.

A negative result, presented honestly with the method that produced it, beats a
positive result nobody can check. Confidence of **9.5/10** is about shipping a
working, non-hardcoded app; the remaining 0.5 is projector, adapter and laptop,
not code.

---

## Scope

### In

Retrieval over a curated scaffold library of characterised PET hydrolases;
ESM-2 650M masked-marginal scanning; in-process ProteinMPNN structure
conditioning; combinatorial assembly from top singles; multi-objective Pareto
ranking with knee detection; active-site veto and first-shell flagging; a
feedstock-fit model; a Monte Carlo LCA producing intervals; a four-test
validation gate with a frozen benchmark and a freeze proof; a local HTTP app
with seven panels; live sequence ingestion with SSE progress; a provenance
overlay with per-entry recompute and integrity verification; and a
CSV + FASTA + manifest export bundle.

### Out

Structure prediction of any kind. Wet-lab validation, or any claim implying it.
Cloud inference. Multi-user or authenticated access. Anything requiring venue
wifi. Force-field energetics, and therefore ddG and kcal/mol. Training or
fine-tuning any model.

### Deliberately deferred

Codon-optimised DNA output, the HTML order sheet, conditional-probability MPNN
mode, the tornado chart, scaffolds beyond IsPETase and LCC, and ray-traced hero
renders. All are on the cut list; none is load-bearing.

---

## Phases

Ordered. Each phase's exit condition is what the next phase depends on.

### Phase 0 — REPO AND FREEZE

**Order within this phase is load-bearing** (D-013).

1. `git init`. First commit is `docs/` + `memory/` skeleton, LICENSE, NOTICE,
   `.gitignore`. **No code.**
2. Write and commit `docs/science/benchmark-protocol.md` — curation rules and
   the pass criterion — **before any data exists.**
3. Curate `data/benchmark/known_variants.v1.jsonl` + `gate_criterion.json`.
   Commit. Tag `benchmark-frozen-v1`. **No file under
   `src/plastivore/score/` or `validation/enrichment.py` may exist at this
   commit.** That is the provable freeze.
4. `scripts/freeze_benchmark.py` writes `.sha256` and `.meta.json`; refuses if
   the file changed.
5. Move assets in: `6eqe.pdb` to `data/structures/`, ProteinMPNN **vendored as a
   directory, not a submodule**, dry runs to `docs/science/prior-art/`.
6. **While internet exists:** fetch 3Dmol.js, the font files, and PDB structures
   for every planned scaffold.

**Exit:** the benchmark is frozen and provably predates every scorer.

### Phase 1 — FOUNDATION

`types.py`, `errors.py`, `hashing.py`, `config.py`, `version.py`;
`cache/store.py` **with `test_cache_boundary.py` written alongside it**;
`registry/structures.py` with `test_numbering.py` reproducing the 6EQE
assertion; `registry/scaffolds.py` with IsPETase only.

**Exit:** the cache boundary and the numbering map are both enforced by tests.

### Phase 2 — MODELS

`device.py` ladder, then `esm.py` (port the dry run; add the offline assertion,
a progress sink, a cancel token), then `mpnn.py` in-process **validated
bit-for-bit against the committed fixture as a permanent test before it is
trusted**, then `score/intrinsic.py`.

**Exit:** both models run from cache, offline, with parity proven.

### Phase 3 — SPINE GREEN — **the go/no-go**

Done means exactly this:

```
python -m plastivore.cli design --scaffold ispetase_wt \
    --feedstock data/presets/panipat.json --top-k 10
```

prints a ranked table with two objectives, a Pareto-rank column and an interval
CO2e column, computed live from cached intrinsics, with a provenance line naming
the cache keys — **and changing one feedstock number visibly changes the
ranking.**

No active-site module, no gate, no HTTP, no UI.

**If the spine is not green, everything after it is theatre.**

### Phase 4 — THE GATE

`benchmark.py` + FreezeProof, then `enrichment.py`, then `gate.py` + token +
lock, then `active_site.py` veto and `stability.py` sign-agreement folded in,
then `test_gate_lock.py`.

**Commit the first gate run as a result artefact whatever it says.** A result
committed before anyone knows whether they like it is the only kind that
demonstrates the process was honest.

### Phase 5 — SERVER

Router + static + health, then domain-specific input validation
(non-canonical residue **with position and character**; length band with an
estimated scan time; **nucleotide detection**; FASTA headers accepted), then the
read-only endpoints, then SSE + `JobRegistry` + the GPU semaphore, then the four
POST endpoints.

### Phase 6 — FRONTEND

`index.html` + tokens + store + api + the Layer A/B header strip, then **the
gate panel first**, then feedstock + results end to end, then the Pareto SVG,
then provenance + recompute, then carbon, then sequence paste with SSE, then the
sequence track, **then** 3Dmol.

### Phase 7 — ARTEFACT

`export/ordersheet.py`: CSV + FASTA + `run_manifest.json` first; HTML and
codon-optimised DNA after. CSV columns include mutations, every objective with
raw and percentile, `pareto_rank`, `active_site_zone`, `min_triad_dist_A`,
CO2e low and high, and `protein_sequence`.

### Phase 8 — HARDENING

Scaffold library to 6-8 verified entries, then `scripts/preflight.py` (offline
check, weights check, GPU check, cache warm, gate run, one synthetic design
request; exit 0 or a problem list), then the demo script and fallback ladder,
then **rehearse twice: once with wifi physically off, once with
`CUDA_VISIBLE_DEVICES=""`** to exercise the CPU path.

---

## Cut order — from the bottom

3Dmol viewer (the SVG sequence track stands in) → DNA codon optimisation →
scaffolds beyond IsPETase + LCC → conditional-probs MPNN → tornado chart →
HTML order sheet → export panel UI → ablation beyond ESM-only vs MPNN-only.

## Never cut

The gate. The freeze proof. The Layer A/B header strip. The recompute button.
The server-emitted caveats. Interval-only LCA rendering. The end-to-end
pipeline.

---

## Regression tests that encode product claims

Not implementation details — these are the claims, made checkable.

| Claim | Test |
|---|---|
| The published LCA headline is self-consistent | `100,000 t/yr × (2.2-6.5 kg CO2e/kg) × (17-43%) = 37,400-279,500 → 40,000-280,000 t CO2e/yr` |
| Layer B is never cached | `test_cache_boundary.py` |
| Numbering is asserted, not assumed | `test_numbering.py` |
| Refactoring never silently changed the model call | `test_mpnn_parity.py` |
| The gate can actually block the app | `test_gate_lock.py` |

If a change to `lca/` breaks the first row, the app and the submitted concept
note have diverged — the one inconsistency a judge can catch with no domain
knowledge.
