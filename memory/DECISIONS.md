# DECISIONS

**Append-only.** Newest at the bottom. One entry per decision: date, decision,
rationale, alternatives rejected. Append when the decision is made, not later.

Never edit or delete an entry. If a decision is reversed, append the reversal
with a pointer back to the entry it supersedes. The value of this file is that
it records what was believed at the time, including where that turned out to be
wrong.

Entries D-001 to D-013 were settled during planning and are recorded here on
the date the repository was created. They are **not open for
re-litigation** — a later session that wants to revisit one must append a
reversal with new evidence, not quietly do something different.

---

## D-001 — 2026-09-18 — Enzymatic depolymerisation of textile PET as the project

**Decision.** Build an AI enzyme-design engine for non-recyclable textile
waste, themed Net Zero AI Architecture, rather than a dashboard, a
classification model, or a logistics optimiser.

**Rationale.** The director's background is computational biology. The science
can be defended live under cross-examination in a way competing teams cannot
match. Choosing a project that leans on the one durable advantage is worth more
than choosing a project that is easier to build.

**Alternatives rejected.** Waste-sorting computer vision (crowded, and the
advantage evaporates); a carbon-accounting dashboard (no defensible technical
core); a logistics optimiser for Panipat collection (real, but the judge cannot
tell a good model from a bad one).

---

## D-002 — 2026-09-18 — The validation gate is the centrepiece, not a feature

**Decision.** The pipeline must demonstrably enrich for known beneficial
mutations above a random-mutant baseline **before any novel prediction is
displayed**. The gate is shown live during the demo, **including if it fails**.
It is enforced as an API invariant: `POST /api/design` returns 409 without a
valid current gate token.

**Rationale.** Every team at a hackathon will claim their model works. Almost
none will show a falsifiable test of that claim, run live, with the possibility
of failing. This is the single largest differentiator available and it costs
only rigour. Enforcing it in the API rather than the UI means a late cosmetic
edit cannot remove it.

**Alternatives rejected.** Reporting validation as a static slide (unfalsifiable
and reads as marketing); running the gate but hiding a failure (a collapse on
stage if a judge asks the obvious question, and dishonest); making the gate a
UI convention rather than an invariant (one careless edit removes it).

---

## D-003 — 2026-09-18 — Layer A / Layer B, enforced rather than conventional

**Decision.** Layer A is any tensor that is a pure function of *(sequence,
structure, model weights, model parameters)* and nothing else; it may be cached.
Layer B is everything downstream of any judge-adjustable input; it is
**recomputed every request and never cached or memoised.**
`CacheStore.put()` and the `@cached` decorator inspect bound arguments and raise
`CachePollutionError` if a `FeedstockSpec` or any feedstock field name appears.

**Rationale.** The central claim to judges is that the software is live, not
hardcoded. Caching a model's forward pass over a fixed sequence is engineering;
caching an answer to a judge's question is fraud. The distinction is only
credible if a mechanism enforces it, because under time pressure a convention
will be broken by accident.

The absence of memoisation on the Layer B path is deliberate and must not be
"optimised": set crystallinity to 42, then back to 30, and `layer_b_ms` differs
slightly. **That jitter is evidence.**

**Alternatives rejected.** Caching Layer B for responsiveness (destroys the
central claim); documenting the boundary without enforcing it (a convention
under deadline pressure is not a boundary); caching keyed on the full request
including feedstock (indistinguishable from hardcoding to an observer).

---

## D-004 — 2026-09-18 — ProteinMPNN in-process, not via the CLI runner

**Decision.** Call ProteinMPNN in-process, importing `protein_mpnn_utils`
directly. Keep `mode="unconditional"` as the default.

**Rationale.** `protein_mpnn_run.py` has a Windows path bug
(`file_path.rfind("/")` returns minus one), and running in-process avoids the
runner entirely rather than patching it. Measured: forward pass in **0.573 s**,
and output **bit-identical** to the cached CLI `.npz` (max abs delta = 0.0).
Because the pass is sub-second, structure scoring can run live per request.
Keeping `unconditional` as default means the measured planning numbers reproduce
exactly.

**Alternatives rejected.** Patching the vendored runner (more surface area,
still shells out per request); shelling out to the CLI (slow, fragile on
Windows paths, harder to instrument for progress); conditional probabilities as
default (changes the measured numbers and is on the cut list anyway).

---

## D-005 — 2026-09-18 — Parse residue numbering from the PDB; never align to UniProt

**Decision.** Build a per-scaffold numbering map by parsing author residue
numbers directly from the PDB. `build_numbering_map()` **raises
`NumberingMismatch` listing every disagreeing position.** Never align to the
UniProt record to infer the mapping.

**Rationale.** Literature mutations are given in PDB author numbering. 6EQE
chain A runs 29-293 and carries a C-terminal LEH tag remnant, so it is not a
contiguous window of the UniProt sequence; a naive alignment silently yields
**10.6% identity** and plausible-looking garbage. An off-by-one in the numbering
map would put mutations at the wrong residues and quietly invalidate every
result, including the gate. This is the highest-consequence silent failure in
the project, so it fails loudly instead.

**Alternatives rejected.** Global or local sequence alignment to UniProt
(measured to produce garbage here); a single global `author_offset` constant
(correct for 6EQE by coincidence, wrong in general — `author_offset = 0` for
6EQE must not be generalised); trusting the literature numbering without
asserting it against the structure.

---

## D-006 — 2026-09-18 — Pareto front, not a scalar score

**Decision.** Rank candidates by non-dominated sort across objectives and let
the user pick the operating point. Compute the front **over the intersection of
positions where all selected objectives are defined**, and **report how many
candidates were dropped for lack of structural coverage.**

**Rationale.** A weighted scalar imposes our weighting on the judge and hides
the trade-off, which is the interesting part. Front-plus-knee shows the
trade-off and hands the choice over. The intersection rule matters because
ESM-2 covers 290 positions of IsPETase while ProteinMPNN covers only the 265
resolved ones; silently mixing coverage would compare candidates scored on
different numbers of axes.

**Alternatives rejected.** A single weighted score (hides the trade-off, and the
weights are indefensible); imputing missing objectives (invents data); dropping
unresolved positions without reporting the count (silent data loss).

---

## D-007 — 2026-09-18 — Stability is a proxy in arbitrary units, never kcal/mol

**Decision.** `score/stability.py` is a burial-weighted, structure-conditioned
log-likelihood with biophysical penalties. Labelled **`stability proxy
(a.u.)`** everywhere. **Never printed as kcal/mol.** Its only quantitative
claim is its sign-agreement rate on the benchmark.

**Rationale.** The number is not a free energy and we have no force field. The
mockups' `Stability ΔΔG (kcal/mol)` label was placeholder text. Presenting a
log-likelihood as a ddG invites "which force field?", which is the question that
loses the room to anyone who knows the field. Sign-agreement against published
effect directions is a claim we can actually support.

**Alternatives rejected.** Calibrating the proxy to a ddG scale (no calibration
set of sufficient size, and it would manufacture false precision); installing
FoldX or Rosetta (licensing, install weight, venue risk, and not needed);
dropping stability as an objective (the concept note commits to it).

---

## D-008 — 2026-09-18 — Hard-veto catalytic triad mutations; flag the first shell

**Decision.** `score/active_site.py` **hard-vetoes** mutations at the catalytic
triad and **shows the count** ("3 candidates vetoed: catalytic residue"). First
shell (under 6 A) is **flagged and penalised, not vetoed.**

**Rationale.** A triad mutation abolishes activity; proposing one is a
credibility-ending error in front of anyone who knows serine hydrolases.
Displaying the veto count turns a hidden filter into visible evidence of domain
knowledge. The first shell is where real activity gains often come from, so
vetoing it would remove exactly the interesting designs.

**Alternatives rejected.** Penalising the triad heavily instead of vetoing (a
large enough gain on another axis could still surface it); vetoing the whole
first shell (removes the designs that matter); applying the filter silently
(loses the demonstration of domain knowledge).

---

## D-009 — 2026-09-18 — Standard-library http.server, not FastAPI

**Decision.** `http.server.ThreadingHTTPServer`. One global
`threading.Semaphore(1)` serialises GPU access. SSE is `wfile.write(); flush()`.
A `JobRegistry` keeps a ring buffer of recent events so a reconnect can replay
via `Last-Event-ID`.

**Rationale.** FastAPI was **verified to work** on Python 3.14
(`pydantic-core 2.49.0` ships `cp314-win_amd64`), so this is a choice, not a
limitation. Two reasons. First, zero install means nothing to fail at the venue.
Second, a blocking 7 s GPU scan inside `async def` freezes the very SSE stream
it is trying to emit; getting threadpool offload and progress queueing exactly
right is precisely the subtle bug a non-coding director cannot debug. With
threads, long work in a handler is simply fine.

**Alternatives rejected.** FastAPI plus uvicorn (async footgun around blocking
GPU work, plus an install); Flask (still an install, still needs a WSGI server
for SSE); serving a static bundle with no server (kills live recompute, which
is the whole point).

---

## D-010 — 2026-09-18 — Vanilla ES modules, zero build step

**Decision.** `web/` is hand-written ES modules with no bundler, no transpiler
and no `dist/`. `fmt.js` is the **only** number formatter. Node stays available
for an *optional* pre-venue minify, nothing more.

**Rationale.** A `dist/` that must be rebuilt after any last-minute copy change
is a liability against the "no build step at the venue" requirement. The app is
one page with seven panels and one state object; it does not need a framework.
A single formatter module is how interval-only rendering stays enforceable
rather than aspirational.

**Alternatives rejected.** React or Vue with Vite (build step, node_modules at
the venue, and no benefit at this size); a CDN-loaded framework (venue wifi is
not a dependency); Tailwind (a build step, and it fights the deliberate
typographic direction).

---

## D-011 — 2026-09-18 — Light editorial visual direction (mockup #4), dark rejected

**Decision.** Build mockup #4: light editorial surfaces, deep-green accent,
**persistent left sidebar** (`New design / Results / Validation / Impact /
Library`). Merged in from the other mockups: **numbered panel headers**
(`01 FEEDSTOCK SPEC`, `02 DESIGN PIPELINE`) matching the concept note's
`<span class="num">` motif, and the **live pipeline-stage strip** with a spinner
on the running stage. Design tokens are reused exactly from
`concept-note.html`, plus `--fail #8a1212` and a mono stack.

**Rationale.** The sidebar is the highest-value element in any of the mockups:
when a judge interrupts with "how do you know this works?", that is one click
rather than a scroll. The light treatment keeps visual continuity with the
submitted PDF, which the judges already have in hand.

**Alternatives rejected.** The dark treatment — muddy on a weak projector,
breaks continuity with the submitted concept note, and reads as the generic AI
dashboard every other team will have.

---

## D-012 — 2026-09-18 — Ship nothing we do not own

**Decision.** All imagery is either rendered by us from public-domain PDB
coordinates or drawn by us as SVG. **No stock photography.** The textile
photography in the mockups is of unknown origin, possibly scraped, and is not
used. Fonts are **self-hosted files** under verifiable redistributable licences,
never fetched from a web-font service. Every bundled component is listed in
`NOTICE` with its licence and pin.

**Rationale.** An asset-provenance question from a judge is cheap to ask and
fatal to answer badly, particularly for a project whose entire pitch is
verifiable provenance. Self-hosting fonts also removes a network dependency at
the venue.

**Alternatives rejected.** Keeping the mockup photography with attribution
"to be confirmed" (unverifiable origin); Google Fonts by link (network
dependency, and it fails offline); generative imagery (indefensible provenance
and it reads as AI-generated, which is the specific thing being avoided).

---

## D-013 — 2026-09-18 — Phase 0 ordering is load-bearing; freeze before any scorer exists

**Decision.** The benchmark protocol is written and committed **before any data
exists**; the benchmark data is curated and committed **before any file under
`src/plastivore/score/` or `validation/enrichment.py` exists**; that commit is
tagged `benchmark-frozen-v1`.

**Rationale.** The gate's credibility rests on the benchmark not having been
tuned to pass. That is only provable if the repository history shows the
benchmark fixed before the scoring code existed, which requires git to be
initialised first and the commits to be made in this order. Done in the wrong
order, everything lands in one commit and the proof evaporates.

**Alternatives rejected.** Curating the benchmark first and initialising git
afterwards (no provable ordering); asserting the freeze in prose (unfalsifiable,
and prose is exactly what a sceptical judge discounts).

---

## D-014 — 2026-09-18 — Local git now; GitHub push deferred until after final

**Decision.** `git init` locally at Phase 0 with **no remote configured**.
Whether and when to push to GitHub is a separate decision, deliberately
deferred until the build is final.

**Rationale.** Raised by the director: pushing to a public host before the work
is stable is premature. Agreed, and the two concerns are separable —
`git init` is entirely local and touches no network, while the reason git is
needed *now* is that the freeze proof **is** a git command
(`git log --diff-filter=A`) run offline on the laptop. Local history gives the
proof; the remote gives nothing until the end.

**Alternatives rejected.** Deferring `git init` along with the push (destroys
the freeze proof, which is on the never-cut list); initialising with a remote
now (publishes an unstable tree and invites a stale public copy).

---

## D-015 — 2026-09-18 — Freeze proof keyed on file hash and commit date, never a commit hash

**Decision.** `data/benchmark/known_variants.v1.jsonl.meta.json` records the
file's **sha256**, its entry count, and the **date** of the commit that first
added it. It does **not** record a commit hash, and no artefact depends on one.

**Rationale.** The proof needs to establish two things: the file has not changed
(sha256) and it existed before the scoring code (commit ordering and date). A
commit hash would add nothing and would create a brittle coupling: any future
history rewrite — for instance correcting the author identity before the demo —
would invalidate recorded hashes and make the freeze artefacts look tampered
with. Keying on content hash plus date keeps the proof robust to that.

**Alternatives rejected.** Recording the commit hash in `.meta.json`
(brittle under any rewrite, and adds no evidential value); signing the commit
(needs key management the director cannot troubleshoot at a venue).

---

## D-016 — 2026-09-18 — Vendor ProteinMPNN trimmed; commit its weights

**Decision.** Vendor `ProteinMPNN/` as a plain directory with upstream `.git`
removed. **Excluded:** `.git/` (85 MiB), `training/` (20 MiB),
`colab_notebooks/`, `examples/`, `inputs/`, `outputs/`, `__pycache__/`.
**Included:** `protein_mpnn_run.py`, `protein_mpnn_utils.py`,
`helper_scripts/`, `LICENSE`, `README.md`, and all three checkpoint
directories (`vanilla_`, `soluble_`, `ca_model_weights`, about 71 MiB).
The pin `8907e6671bfbfc92303b5f79c4b5e6ce47cdef57` is recorded in `NOTICE`.

**Rationale.** A submodule needs network or a populated `.git` to restore, which
is a venue liability, so the pin is recorded in prose instead. Nothing under
`training/` is used at inference. The checkpoints are committed rather than
gitignored because they are already downloaded, they are small enough for git,
and "venue wifi is not a dependency" means a working tree that cannot be
reconstituted offline is not acceptable. `ca_model_weights` is kept as a genuine
fallback for structures missing backbone atoms.

**Alternatives rejected.** Git submodule (restore needs network); keeping the
full clone including `.git` (85 MiB of upstream history with no purpose);
gitignoring the checkpoints (breaks offline reconstitution, and the vendored
directory would no longer be coherent with its own LICENSE).

---

## D-017 — 2026-09-18 — The reference .npz becomes a permanent test fixture

**Decision.** `mpnn_out/unconditional_probs_only/6eqe.npz` (27 KiB) moves to
`tests/fixtures/mpnn/6eqe_unconditional.npz` and is committed.
`mpnn_out/` is gitignored. `tests/test_mpnn_parity.py` asserts the in-process
path reproduces it.

**Rationale.** The file's job changed. As dry-run output it was a result; as a
committed fixture it is the permanent proof that refactoring the model call
never silently changed the numbers. Bit-identity was measured once
(max abs delta = 0.0) and that measurement is worthless unless something keeps
re-checking it.

**Alternatives rejected.** Leaving it in `mpnn_out/` (reads as scratch output
and would eventually be deleted); regenerating it in the test (a test that
generates its own expected value proves nothing).

---

## D-018 — 2026-09-18 — Repo-local git identity, placeholder email

**Decision.** Set `user.name` and `user.email` **repo-locally** to
`Kartik` / `kartik@plastivore.local`, leaving the machine's global git config
untouched. The LICENSE copyright line reads
`Copyright (c) 2026 Kartik — Team Argus`.

**Rationale.** The machine's global identity is a different person's name and
email, which would have authored every commit including the benchmark-freeze
commit a judge inspects with `git log`. Setting it repo-locally fixes the
attribution without changing the director's global configuration. A placeholder
email keeps a real address out of history that may later be published; the
institute address is excluded deliberately under the no-institute-name
constraint. By D-015 nothing depends on commit hashes, so this is changeable
later at no cost.

**Open.** Whether the copyright line should carry a full legal name rather than
`Kartik` — tracked in `OPEN-QUESTIONS.md`.

**Alternatives rejected.** Using the global identity (misattributes the work and
breaks the his-name-only constraint); changing the global config (not ours to
change); using the institute email (violates the no-institute-name constraint).

---

## D-019 — 2026-09-18 — The pass criterion is committed with the protocol, before the data

**Decision.** `data/gate_criterion.json` is committed in **Phase 0 step 2**,
alongside `docs/science/benchmark-protocol.md` and **before**
`data/benchmark/known_variants.v1.jsonl` exists — rather than in step 3
alongside the data. The tag `benchmark-frozen-v1` still marks the data commit.

The criterion itself: primary objective declared singular in advance (ESM-2
masked marginal); primary statistic `T` = mean **within-position** percentile,
whose null value is **50 by construction**; one-sided position-matched
randomisation test, 10,000 draws, seed 20260918; `PASS` requires
`p <= 0.05` **and** `T >= 60.0` **and** bootstrap 95% CI lower bound `> 50`;
`INCONCLUSIVE` is decided by a **generated power note**, not by judgement;
`p <= 0.05` with `T < 60` is a **`FAIL`**.

**Rationale.** The protocol commit exists to prove the bar was set before the
data. Leaving the machine-readable bar to land with the data weakens exactly
that proof for no gain — a judge checking the ordering would find the
thresholds in the same commit as the entries they are applied to. Committing it
one step earlier makes the pre-registration provable for the numbers as well as
the prose, and costs nothing.

Two parts of the criterion deserve their reasoning recorded, because both are
judgements that must not be quietly revised later:

**Why within-position rather than global.** Known beneficial mutations sit at
positions that tolerate substitution, so a global percentile partly measures
positional tolerance rather than our ranking. The dry run's **84.6%** is a
global figure at n=5; `T` is expected to be lower and is **not comparable to
it**. Both baselines are reported, but only the position-matched one gates.

**Why `T >= 60`.** A known beneficial substitution ranking on average in the top
40% of the 19 possible substitutions at its own position — roughly 8th of 19
rather than 10th of 19 by chance. Lower risks passing on an effect too small to
prioritise a 5,510-member landscape; higher risks failing a real and useful
effect, since prioritisation compounds across position selection and a second
objective. **It is a judgement, not a derivation**, made now so that it cannot
be made after seeing the result.

**Alternatives rejected.** Committing the criterion with the data (weakens the
ordering proof); gating on a conjunction of all four tests (more thresholds is
not more rigour, just more ways to game it); gating on AUROC (catalytic
residues are hyper-conserved, so it is a floor test and the caveat is
pre-registered); gating on the global baseline (positional confound
uncontrolled); a two-sided test (the hypothesis was directional before the data
existed); choosing the better of the two objectives post hoc (inflates the
false-positive rate, and "we tried both and took the better one" is not a
defensible sentence).

---

## D-020 — 2026-09-18 — Three typefaces: Source Serif 4, IBM Plex Sans, IBM Plex Mono

**Decision.** Resolves Q-006.

| Face | Job | Licence |
|---|---|---|
| **Source Serif 4** | editorial serif, headings | SIL OFL 1.1 |
| **IBM Plex Sans** | workhorse sans, UI | SIL OFL 1.1 |
| **IBM Plex Mono** | true mono, sequences and hashes | SIL OFL 1.1 |

Self-hosted `.woff2` files in `web/vendor/fonts/`, fetched by
`scripts/fetch_vendor.py`, each with its OFL text bundled beside it, all pinned
by `sha256` in `web/vendor/MANIFEST.json`.

**Rationale.** All three are OFL 1.1, so bundling and redistribution are
unambiguous — which matters for a project whose pitch is verifiable
provenance. IBM Plex Sans is a genuine workhorse with enough character to be
clearly **not Inter and not Geist**, the two faces that read as generated. Its
mono sibling gives a coherent UI while supplying **tabular numerals**, which
are functional here: sha256 hashes and amino-acid sequences need character
alignment, and proportional numerals in a data table are themselves a tell.
Source Serif 4 supplies the editorial contrast that makes the interface read as
designed rather than emitted, and it stays legible on a weak projector.

**Alternatives rejected.** One family throughout, Plex Serif/Sans/Mono
(coherent but forfeits the deliberate contrast, which is the whole point);
Inter or Geist (the specific tell being avoided); a single generic sans
everywhere (the strongest tell of all); Google Fonts by link (a network
dependency that fails offline); system fonts only (safe, and the fallback, but
it forfeits the signal).

---

## D-021 — 2026-09-18 — The shell has no network; asset fetching is Kartik's step

**Decision.** Phase 0 step 6 ships as **two committed scripts he runs**,
`scripts/fetch_structures.py` and `scripts/fetch_vendor.py`, rather than as
files the agent downloads. Tracked as Q-008.

**Rationale.** Discovered by testing, not assumed: **DNS does not resolve from
this machine's shell**, inside the sandbox or outside it. `curl` returns
`Could not resolve host` for both `files.rcsb.org` and
`cdn.jsdelivr.net`. Only the harness's own web tools have network, and those
return model-summarised markdown rather than raw bytes, which is useless for
`.woff2` and `.pdb` files and unsafe for a JavaScript bundle.

Anything requiring a human at a keyboard is his; this now is. Because he cannot
debug, both scripts are built to be safe in his hands: idempotent, they never
overwrite a file whose hash differs, they pin what they fetched into a
manifest, they resolve versions from the registry at run time rather than
trusting a hardcoded version that might 404, and they exit `0` or print a
**numbered problem list** — never a stack trace.

`fetch_structures.py` additionally **reports what actually arrived** — title,
method, resolution, chains, resolved CA per chain, author numbering range,
internal gaps — and flags a title that does not match expectation. A PDB ID
taken from a paper can be wrong, and an unverified numbering map yields
plausible garbage rather than an error (D-005), so the script states what it
got instead of assuming.

**Consequence.** Phases 1-4 are **not blocked**: IsPETase and its structure are
already in the repository, and that is sufficient for a green spine and for the
gate. Unfetched, the losses are the 3D viewer (already bottom of the cut list,
SVG sequence track is the fallback), the three-face typography (falls back to
the local stack), and every scaffold beyond IsPETase — which would leave the
three LCC benchmark entries permanently ineligible.

**Alternatives rejected.** Fetching via the harness's web tools (returns
summarised markdown, not bytes); vendoring assets from memory or reconstructing
a licence text by hand (we ship nothing we do not own, and a hand-typed licence
is not a licence); hardcoding version pins the agent cannot verify (a pin that
404s is worse than no pin for someone who cannot debug it); deferring to the
venue (this is precisely the step that cannot be deferred).

---

## D-022 — 2026-09-18 — REVERSES D-021: the network works; step 6 was run by the agent

**Supersedes the factual premise of D-021.** D-021 concluded the machine had no
outbound network and that Phase 0 step 6 had to be handed to Kartik. **That was
wrong**, and the error is recorded rather than quietly fixed.

**What was actually true.** Network access is **tool-dependent**. git-bash
`curl` fails with `Could not resolve host` for every domain, sandboxed or not —
which is what was tested. But **PowerShell with Python `urllib` works fine**.
Both fetch scripts ran successfully from PowerShell and downloaded everything.

**The diagnostic mistake:** one tool's failure was generalised to the machine.
A second tool should have been tried before concluding a capability was absent
and handing work to the director.

**Outcome.** Step 6 is **done**. Six structures, 3Dmol 2.5.5 with its
BSD-3-Clause text, and all three typefaces with their OFL texts — 12 vendored
assets, every one pinned by sha256 in a manifest. Q-008 is closed.

**What D-021 got right and keeps.** The scripts' design stands on its own: they
are idempotent, never overwrite a file whose hash differs, pin what they
fetched, resolve versions from the registry rather than trusting a hardcoded
version that could 404, and exit 0 or print a numbered problem list. That is
still correct for a re-fetch on a fresh machine, and `--verify` runs offline.

---

## D-023 — 2026-09-18 — 8GU5 demonstrates the numbering hazard in-repo; not admitted

**Decision.** `data/structures/8gu5.pdb` (wild-type PET hydrolase) is fetched
and recorded but **not admitted to the scaffold library**, and it is adopted as
the fixture for the negative case in `tests/test_numbering.py`.

**Rationale.** 8GU5 is the same protein as 6EQE under **completely different
author numbering: 2-264 against 6EQE's 29-293.** Measured consequences:

- The catalytic triad does **not** type-check at 160/206/237 in 8GU5 — those
  positions hold **D / I / D**, not S / D / H.
- **No naive offset recovers it.** Offsets of 0, 27 and 28 give D/I/D, W/N/S
  and G/E/G respectively. The relationship is not a simple shift.

This is exactly the failure D-005 and ADR-001 exist to prevent, now sitting in
the repository as a concrete example rather than a warning. A single global
`author_offset` would silently place every mutation at the wrong residue, and
`author_offset = 0` being correct for 6EQE is a coincidence of that deposition.

**Consequence.** `test_numbering.py` gets two cases, not one: 6EQE **must
pass**, and 8GU5 under 6EQE numbering **must raise `NumberingMismatch`** naming
the disagreeing positions. A test that only proves the happy path proves very
little.

`data/structures/MANIFEST.json` records `verified_numbering_map: false` and
`admitted_to_library: false` for every fetched structure, including 8GU5, until
`registry/structures.py` asserts each map. An entry that cannot be verified is
dropped, not shipped with `verified: false`.

---

## D-024 — 2026-09-18 — The LCC-ICCG correction is confirmed against coordinates

**Decision.** No change; recorded because the evidence improved from "a review
states it" to "the coordinates prove it".

`4EB0` chain A (LCC wild type, 1.50 A, 258 resolved CA, author 36-293) was
checked residue by residue:

```
F243I   expect F at 243 -> found F   OK
D238C   expect D at 238 -> found D   OK
S283C   expect S at 283 -> found S   OK
Y127G   expect Y at 127 -> found Y   OK

the handoff's version, on the correct scaffold:
S238C   -> DROPPED by protocol 1.4 (found D238)
D283C   -> DROPPED by protocol 1.4 (found S283)
```

**Position 238 in LCC is aspartate and 283 is serine.** All four benchmark LCC
entries verify; both of the handoff's transposed residues are rejected.

This also substantiates the subtler point from CURATION-NOTES.md: on
**IsPETase** `S238C` passes a residue check by coincidence, because IsPETase
really does have Ser238. It is caught only when checked against the **correct
scaffold**, which is why `scaffold_id` and `numbering` are mandatory per entry
rather than inferred.

**Bonus confirmation.** `6IJ6` is deposited as "PETASE S121E, D186H, R280A
MUTANT" — ThermoPETase — and residues 121/186/280 really are E/H/A. That is
primary-source confirmation from a structure deposition that ThermoPETase's
three substitutions are a subset of FAST-PETase's five, which is what the
deduplication in CURATION-NOTES.md rests on.

---

## D-025 — 2026-09-18 — Three planning facts corrected by running the code

Phase 2 ran the models for the first time. Three statements that had been
propagated through `CLAUDE.md`, `memory/`, and `docs/science/` turned out to
be wrong. They are corrected in place and recorded here rather than quietly
fixed, because two of them are things the project says out loud.

### 1. "All five ESM-2 scores are negative" — FALSE

The production scanner reproduced the dry run exactly (all five percentiles to
0.1%, mean 84.6%, peak VRAM 1.36 GiB identical). It also printed the raw
scores, which the dry run never did:

```
S121E  -3.833      N233K  -0.948      R224Q  -0.483
D186H  -0.458      R280A  +1.419   <-- POSITIVE
```

**Four are negative. R280A is positive** — ESM-2 considers alanine more likely
than arginine at position 280, which is unremarkable for removing a surface
arginine.

The caveat's *point* survives and is arguably strengthened: the five rank in
the **84.6th percentile among all 5,510 single mutants**, and that ranking is
the information, not the sign. But "all five are negative" is false, and this
is a caveat stated aloud in the demo, in `limitations.md` and in the prior-art
record. A caveat stated wrongly is worse than no caveat — it is exactly the
detail a judge reading the numbers on screen can catch.

`tests/test_intrinsic.py::test_r280a_is_the_one_positive_score` now pins this,
so it cannot silently drift back.

### 2. "residue_idx is index 11 of the tail" — FALSE, and it cost a debugging cycle

`tied_featurize` returns 20 values and `residue_idx` is at **absolute index
12** (`rest[6]`). `rest[11]` is `pssm_log_odds_all`.

Passing the wrong tensor raises

```
RuntimeError: Index tensor must have the same number of dimensions as input tensor
```

from inside `gather_edges`, which never mentions `residue_idx` and points at
ProteinMPNN's internals rather than at the call site. Exactly the kind of
failure a non-coding director could not diagnose.

`models/mpnn.py` now unpacks by **absolute index and asserts**: it checks the
arity is 20 and that `residue_idx` has the same leading shape as `S`, with a
message naming the correct index. Counting tail offsets is what went wrong, so
the code no longer counts.

### 3. "ESM-2 loads in 2.6 s; cold start is a non-issue" — FALSE

Measured on this machine, `HF_HUB_OFFLINE=1`:

| | |
|---|---|
| cold, first load after boot | **21.5 s** |
| warm disk, three separate processes | **7.6 - 8.6 s** |

**Cold start is not a non-issue.** Twenty seconds of silence on the first
judge interaction is a demo problem, not a rounding error.

**Consequence for Phase 5:** `serve.py` must warm the model **before it starts
listening**, and `scripts/preflight.py` must do the same, so the cost is paid
while nobody is watching. Recorded now so it is designed in rather than
discovered on stage.

---

**The pattern across all three.** Each was a plausible remembered number that
survived being written into four documents and was falsified the first time
code ran. It is the same failure mode as the LCC-ICCG transposition and the
D206N knockout in Phase 0, and it is why the measured numbers in this
repository are reproduced by tests rather than quoted.


---

## D-026 — 2026-09-18 — `/api/design` emitted JSON the browser could not parse

`json.dumps` writes the bare tokens `Infinity`, `-Infinity` and `NaN`, and
`json.loads` reads them straight back. **`JSON.parse` rejects all three.**

`/api/design` carried `"crowding_distance": Infinity` for the two boundary
points of every Pareto front. Python-to-Python tests could not see it — 169 of
them passed — and a real JS engine refused the payload outright, which means
the page would have thrown before rendering a single row. The gate would pass,
a judge would click **Run design**, and nothing would appear.

**Decision.** `routes.finite()` replaces every non-finite float with `null`,
recursively, before serialisation, and `json.dumps(..., allow_nan=False)` is
left armed behind it as a tripwire. Infinite crowding means an extreme point of
its front, so `design()` names that explicitly with `boundary_point: true`
rather than losing the meaning to a bare null.

`test_api.py` now parses the raw bytes of every endpoint with `parse_constant`
armed, which is the only way a Python test can see this class of defect.

---

## D-027 — 2026-09-18 — The active-site veto was written, documented, and never called

`score/active_site.py` was complete, with a docstring explaining that catalytic
triad mutations are HARD-VETOED because "a veto cannot be outvoted" — and
`run_design` never imported it. No test covered the module either.

Nothing mutating S160, D206 or H237 reached the top of the shortlist, **but
only because ESM-2 scores such a substitution very badly.** The protection was
luck. Luck is precisely what a hard veto exists to replace.

**Decision.** `run_design` classifies every candidate, drops the vetoed ones
before ranking, and returns a `VetoReport`. 57 candidates are removed — 3 triad
positions x 19 substitutions, asserted arithmetically so the veto cannot
silently stop being applied. The count reaches `caveats` and the results panel,
because a filter nobody can see is indistinguishable from one that is absent.

**`FIRST_SHELL_PENALTY` is deliberately NOT applied.** `score/feedstock.py`
already carries a continuous active-site proximity term (fouling weighs more
heavily on a substrate-facing mutation), so multiplying by the discrete factor
as well would penalise the same effect twice. 342 first-shell candidates are
flagged and kept: the first shell is where real activity gains come from.

---

## D-028 — 2026-09-18 — The carbon tornado is an exact decomposition, not a sampled one

A conventional tornado varies one parameter around a central case. **This model
has no central case** — `Interval` refuses to produce one, by construction.

The scenario is a product of independent factors, so `high / low` factorises
into one ratio per parameter and those ratios multiply back to the total
exactly. `LcaModel.spread_decomposition` returns that, and the test asserts the
product equals the interval width to 1e-9.

It also yields the honest headline: **94.2% of the interval's width is
inherited from published ranges**, not introduced by our two assumptions. The
`recoverable_fraction` cancels out of every ratio — it is the load-bearing
assumption of the model but contributes nothing to the width, and the panel
says so rather than leaving it off the chart unexplained.

---

## D-029 — 2026-09-18 — `port or SERVER.port` turned an ephemeral port into the default

`0 or 8765` is `8765`. `make_server(state, port=0)` therefore bound the default
port, and on Windows `allow_reuse_address` let it bind a port another process
already held — with the OS still delivering connections to the FIRST listener.

The symptom: with a demo server running, the test suite's own server bound the
same port and its assertions were answered by the other process. A job created
in the test was "not found" by a server that was holding it.

**Decision.** `port if port is None else port`, and `allow_reuse_address = False`
on the server class. Starting `run.ps1` twice at the venue now fails loudly with
an address-in-use error instead of printing "Listening on ..." and serving
nothing.

---

## D-030 — 2026-09-18 — One ESM-2 scanner per process, and an estimate that includes the load

`ESM2Scanner` is documented as "reusable across requests"; the sequence handler
constructed a fresh one on every request and paid **3.44 - 7.89 s** of model
load each time. Meanwhile `SECONDS_PER_POSITION` measured compute only, so the
panel told a judge **"about 3 s"** for a 129-residue scan that took **8.5 s**.

The demo script says to state the number out loud before it finishes. That only
helps if the number is right.

**Decision.** `AppState.live_scanner()` holds one scanner for the process, and
`validate_sequence(raw, model_resident=...)` adds `MODEL_LOAD_SECONDS = 8.0` to
the estimate only while the model is not on the card. Measured through the UI
afterwards: first scan estimate 11.3 s / actual **11.4 s**; second scan estimate
3.0 s / actual **1.5 s**.


---

## D-031 — 2026-09-18 — The first frontend was built from a paragraph about the mockups, not the mockups

**The mockup images were never saved into the repository.** They arrived in the
first message of the original session, that conversation was compacted, and the
only surviving record was `handout.md` §8's prose summary — "build Kartik's
mockup #4: light editorial surfaces, deep-green accent, persistent left
sidebar".

Building to that summary produced a defensible app that was **missing whole
screens**: no homepage, no logo, no numbered stepper, no pipeline stage cards,
no tab rows, no variant-detail screen, no About. Kartik noticed, asked directly
whether there was any reference for the design, and supplied the images again
with an expanded §0 naming each one.

**Decision.** All five mockups are committed to `docs/product/mockups/`, named
by their role, and §0 of the handout is the manifest. `web/assets/logo-mark.svg`
is the logo redrawn as SVG.

**The durable lesson is not "look at the images".** It is that *a summary of an
artefact is not the artefact*, and that anything a later phase must build to
has to live in the repository. A file that only exists in a conversation is a
file that will be lost when that conversation is compacted.

`tests/test_frontend_contract.py` now asserts every screen from Image A exists
by id, so the omission cannot recur silently.

---

## D-032 — 2026-09-18 — A hidden host makes 3Dmol draw nothing, forever

Both viewers mounted during boot, while their view still had `display: none`.
A host inside a hidden view is 0x0; 3Dmol creates a zero-size canvas, records
itself as mounted, and never redraws. The variant screen said "loading the
structure" for the rest of the session.

**Decision.** Neither viewer records a mount unless `clientWidth` and
`clientHeight` are both non-zero, so a mount attempted while hidden is retried
the next time the view is rendered. The same guard covers the hero.

---

## D-033 — 2026-09-18 — The contract grep must read shipped strings, not comments

`test_forbidden_vocabulary_is_absent` and
`test_no_placeholder_from_the_mockups_survived` began failing on the source
comments that exist precisely to record what was replaced: `1,420 kg` appears
in `carbon.js` only in a comment explaining that it must never be rendered.

**Decision.** The greps strip `//`, `/* */` and `<!-- -->` first. A test that
cannot tell a shipped string from an explanation of one would force those
explanations out of the code, which is the opposite of what this repository is
for.

Also in this pass: the tick and cross in the recovery panel are drawn as SVG
rather than typed as `U+2713`/`U+2715`. The rule is line icons or none, and a
dingbat depends on whatever font the machine happens to have.


---

## D-034 — 2026-09-18 — `default=str` turned a numpy bool into the string `"False"`

`json.dumps(..., default=str)` does not fail on a type it cannot serialise. It
stringifies it. `numpy.bool_(False)` shipped as `"False"` — and **`"False"` is
truthy in JavaScript**, so `v.is_knee ? 'knee' : 'front'` took the knee branch
for every variant and all 50 shortlist markers drew as the knee of the Pareto
front.

Nothing raised. Not in Python, not in the browser, not in 235 tests. It was
visible only by looking at the rendered SVG and asking why every circle was the
wrong colour.

`idx` comes from `select_top_k`, which returns numpy indices, so
`idx == res.knee_index` is `numpy.bool_` rather than `bool`.

**Decision.** `routes.finite()` now calls `.item()` on any object that has it
before serialising, which normalises every numpy scalar — `bool_`, `int64`,
`float32` — in one place rather than depending on each handler remembering to
wrap its values. `run_design` also wraps `is_knee` in `bool()` at the source.

Two tests: one on `finite()` directly with numpy inputs, and one that walks
every live endpoint's parsed payload looking for strings whose content is a
Python repr (`True`, `False`, `None`, `nan`, `inf`, `<... object at`). That
pattern is the detectable signature of `default=str` swallowing a type.

**The pattern, again.** This is the third defect in this phase whose symptom was
"the page renders, just wrongly": the `Infinity` token (D-026), the zero-size
canvas (D-032) and this. None of them raise. Reading the code cannot find them.
