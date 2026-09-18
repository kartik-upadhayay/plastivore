# STATE

**Rewritten every session. This is the handover.** If you are a new session,
read `../CLAUDE.md`, then this file, then start at "Next action".

Last updated: **2026-09-18** — **Phase 0 complete. All six steps done,
nothing outstanding.**

---

## Where the build is

**Phase 0 — REPO AND FREEZE. Done.**

| Step | State |
|---|---|
| 0.1 `git init`; docs + memory skeleton, LICENSE, NOTICE, .gitignore, no code | **done** — `ee69c8b`, 28 files, zero code |
| 0.2 Protocol committed before any data exists | **done** — `efa1147`, with `gate_criterion.json` (D-019) |
| 0.3 Benchmark curated, committed, tagged `benchmark-frozen-v1` | **done** — `474b348`, 29 entries |
| 0.4 `scripts/freeze_benchmark.py` writes `.sha256` and `.meta.json`, refuses if changed | **done** — `518f448`, refusal tested |
| 0.5 Assets moved in; ProteinMPNN vendored as a plain directory | **done** — `4a2cef2` |
| 0.6 Fetch 3Dmol, fonts, PDB structures while internet exists | **done** — 6 structures, 3Dmol 2.5.5, 3 typefaces, all licence texts, 12 assets pinned by sha256 |

**Correction worth knowing (D-022).** An earlier version of this file said step
0.6 was blocked because the machine had no network. That was wrong: git-bash
`curl` cannot resolve DNS, but **PowerShell with Python `urllib` works fine**.
One tool's failure was generalised to the machine. Both fetch scripts ran
clean from PowerShell.

Phases 1-8 not started. Definitions in `docs/product/PRD.md`.

---

## The freeze proof holds

Verified, not asserted:

```
protocol   efa1147   is an ancestor of the benchmark commit   True
criterion  efa1147   is an ancestor of the benchmark commit   True
benchmark  474b348   tagged benchmark-frozen-v1
scorers in the tree at that tag                               none
gitlinks in the tree at that tag                              none
sha256  d6ea8defbd6fe6026430cb6e32cddacf3171753b280ee15803c6ada999c2d781
```

**Ordering is proven by commit ancestry, not by dates.** Every Phase 0 commit
shares one date, so dates alone prove nothing — a trap worth remembering if
anyone rewrites this proof. Per D-015 no commit hash is recorded in any
artefact, so a later history rewrite cannot make the freeze look tampered with.

Run it yourself: `python scripts/freeze_benchmark.py --verify`

---

## What works

- **The frozen benchmark.** 29 entries: 17 beneficial, 11 deleterious, 1
  neutral, 3 epistatic sets; 26 IsPETase, 3 LCC. **14 eligible** for the
  primary test against a pre-registered `min_eligible_n` of 10.
- **`scripts/freeze_benchmark.py`** — freeze and verify. Tampering with one
  label is refused with exit 1 and both hashes printed. It validates canonical
  bytes, schema, sort order, duplicate `(scaffold, mutations)`, explicit
  `numbering`, and commit ancestry.
- **`scripts/fetch_structures.py`**, **`scripts/fetch_vendor.py`** — written,
  parse clean, offline paths tested. The PDB parser was validated against the
  6EQE on disk and correctly reports 265 CA, author 29-293, no internal gaps,
  0.92 Å, chain-A tail `NCSLEH`.
- **`.venv`** — torch 2.14.0+cu130, transformers 5.17.0, Python 3.14.
  **Do not rebuild.**
- **ESM-2 650M** loads offline from the HF cache in 2.6 s.
- **ProteinMPNN in-process** — 0.573 s, bit-identical to the cached CLI
  (max abs delta = 0.0). Call site recorded verbatim in `ENVIRONMENT.md`.

### Assets in place

```
data/structures/6eqe.pdb   IsPETase WT      0.92 A  265 CA  author  29-293
data/structures/4eb0.pdb   LCC WT           1.50 A  258 CA  author  36-293
data/structures/7sh6.pdb   FAST-PETase      1.44 A  261 CA  author  29-289
data/structures/7qvh.pdb   HotPETase        2.24 A  265 CA  author  27-291
data/structures/6ij6.pdb   ThermoPETase     1.95 A  261 CA  author  31-291
data/structures/8gu5.pdb   PET hydrolase WT 2.02 A  263 CA  author   2-264  <- D-023
data/structures/MANIFEST.json     sha256 + report per structure

web/vendor/3Dmol-min.js           2.5.5, BSD-3-Clause, 537,792 B
web/vendor/LICENSE-3Dmol.txt
web/vendor/fonts/                 Source Serif 4, IBM Plex Sans, IBM Plex Mono
                                  8 woff2 + 3 OFL texts, all v5.3.0
web/vendor/MANIFEST.json          12 assets pinned by sha256

tests/fixtures/mpnn/6eqe_unconditional.npz   fa149746c356a3fb...   27,492 B
ProteinMPNN/                                 pinned 8907e667, plain directory
docs/science/prior-art/dryrun_{score,mpnn}.py
docs/product/concept-note.html + the submitted PDF
```

Verify the web assets offline at any time:
`python scripts/fetch_vendor.py --verify`

---

## What is stubbed or absent

- `src/plastivore/` — **the entire package.** Nothing exists.
- `web/` — only `vendor/LICENSES.md`. No `index.html`, no CSS, no JS.
- `tests/` — only the MPNN fixture. **No tests yet.**
  `test_cache_boundary.py`, `test_numbering.py`, `test_mpnn_parity.py` and
  `test_gate_lock.py` each protect a non-negotiable.
- `data/scaffolds/library.json`, `data/presets/*`, `lca_params.json`,
  `feedstock_model.json` — none exist.
- `requirements.lock.txt`, `run.ps1`, `scripts/preflight.py` — none exist.
- Documents under `docs/` are **skeletons with the settled decisions
  captured**; sections marked `[Phase N]` depend on code that does not exist
  and say so rather than inventing content.

**No number in this repository is a pipeline output, because there is no
pipeline.** The only measured numbers are the dry-run figures in `PROJECT.md`,
with their n=5 caveats, and the asset hashes above.

---

## Next action

**Phase 1 — FOUNDATION.** At Opus 5, xhigh.

Order: `types.py` → `errors.py` → `hashing.py` → `config.py` → `version.py`;
then `cache/store.py` **with `test_cache_boundary.py` written alongside it**;
then `registry/structures.py` with `test_numbering.py` reproducing the 6EQE
assertion; then `registry/scaffolds.py`, **IsPETase only**.

Two things Phase 1 can lean on, already verified:

1. **The 6EQE numbering assertion is known to pass.** 265 resolved CA, author
   29-293, no internal gaps, coverage `(29, 290)`, excluded `(291, 292, 293)`
   whose residues really are `LEH`, and the triad type-checks: S160=S, D206=D,
   H237=H. `test_numbering.py` should assert exactly this.
2. **All 27 IsPETase benchmark mutations have wild-type residues matching
   6EQE chain A**, and all four LCC entries match 4EB0. Checked before freezing.
3. **`test_numbering.py` needs a negative case, and 8GU5 is it** (D-023). Same
   protein as 6EQE, author numbering **2-264**, and the triad does **not**
   type-check at 160/206/237 — those positions hold **D / I / D**. No naive
   offset recovers it: 0, 27 and 28 give D/I/D, W/N/S, G/E/G. So the test
   asserts 6EQE **passes** and 8GU5-under-6EQE-numbering **raises
   `NumberingMismatch`** naming the disagreeing positions. A test that only
   proves the happy path proves very little.

`FeedstockSpec`'s field names are the source of truth for cache-pollution
detection — read them off the class, never a hand-maintained list.

---

## Live risks

- **The enrichment test may fail.** A scientific result, not a bug. Confidence
  of 9.5/10 is about shipping a working, non-hardcoded app — **it is
  explicitly not a promise that the gate passes.**
- **The benchmark mixes assay axes.** The `beneficial` class rests on
  thermostability; the `deleterious`/`neutral` class rests on room-temperature
  hydrolytic activity on the wild-type background. Disclosed in
  `data/benchmark/CURATION-NOTES.md` and it **must reach the gate panel
  narration and `docs/science/limitations.md`.** This is the most likely thing
  a sharp judge finds that is not already written down as a limitation.
- **`R280A` and `W159H` are conflicted** — stability-beneficial,
  activity-neutral and activity-deleterious respectively. Each appears once.
  Know this before being asked.
- **Numbering maps remain the highest-consequence silent failure** (D-005),
  even though 6EQE is verified. Every *new* scaffold repays that cost.
- **Beware generalising one tool's failure to the machine** (D-022). git-bash
  `curl` cannot resolve DNS here; PowerShell with Python `urllib` downloads
  fine. This produced a wrong conclusion once — that a whole build step needed
  the director — and that kind of error hands him work he does not need to do.
  Try a second tool before declaring a capability absent.
- **The IDE appears to auto-stage untracked files.** An early commit picked up
  eight unintended files and a ProteinMPNN **gitlink**; it was rewound.
  **Commit with an explicit pathspec — `git commit --only -- <paths>` — and
  inspect `git diff --cached --raw` in a separate command before committing.**
- **Demo-day hardware** — projector, adapter, mains power, High Performance
  power plan. The missing 0.5 lives here, not in the code.
