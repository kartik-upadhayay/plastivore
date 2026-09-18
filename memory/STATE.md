# STATE

**Rewritten every session. This is the handover.** If you are a new session,
read `../CLAUDE.md`, then this file, then start at "Next action".

Last updated: **2026-09-18** — **Phases 0-6 complete. 235 tests pass.
The interface is built to Image A and verified in a real browser.**

> ### GPU status
>
> Used at run time by the live sequence scan and the recompute button. Both
> were exercised end to end this session on the RTX 5050. **Not needed to build
> Phase 7** — export is pure formatting of results already in hand.

---

## Where the build is

| Phase | State |
|---|---|
| 0 — Repo and freeze | **done** |
| 1 — Foundation | **done**, `702fcad` |
| 2 — Models | **done**, `8cf482c` |
| 3 — Spine green | **done**, `9e1f4ee` |
| 4 — The gate | **done**, `f6e1ffb` |
| 5 — Server | **done**, `14718a3` |
| 6 — **Frontend** | **done**, rebuilt to Image A, 235 tests |
| 7 — Artefact (export) | **next** |
| 8 — Hardening | not started |

---

## It runs

```powershell
.\run.ps1
```

Warms, runs the gate, then listens on `http://127.0.0.1:8765/`. The page opens
on the **homepage** (Image A, screen 1), where the invited click is "See the
validation" — the test comes before the output.

Verified in headless Chrome over CDP — **zero exceptions, zero console errors,
zero failed requests, no horizontal overflow** — across all eight routes, and
again against a FAIL gate.

| | |
|---|---|
| header strip | `LAYER A — CACHED 3 entries` (amber), `LAYER B — LIVE 278.8 ms` (accent) |
| shortlist | 50 rows, 5,979 ranked of 6,036 proposed |
| caveats | 13, **the stability failure is first and red** |
| Pareto | 2,053 points plotted, front 1 complete, dominated shown by default |
| veto row | `57 candidates vetoed: catalytic residue (57)` |
| carbon | `374 – 2,795 kg CO₂e/t`, `37,400 – 279,500 t CO₂e/yr` |
| fonts | all three self-hosted faces load |
| overflow | none, at 1500 px |

**On a FAIL verdict** (verified against a stub that rewrites only the gate
payload): panel red, sidebar flag red, `Run design` disabled, results panel
shows the lock, and forcing the button does nothing because the server returns
409 anyway.

---

## Two results the UI carries

### 1. The gate PASSES

`T = 81.75`, `p = 0.0001`, CI `71.03 – 91.27`, 14 eligible. Freeze proof holds,
with the `git` commands printed for a judge to run on the laptop.

### 2. The stability proxy's claim does NOT hold

Sign agreement on **thermostability — the axis it claims — is 7/14 = 50.0%,
exactly chance.** On hydrolytic activity it is 8/10. The pooled 62.5% must
never be quoted alone.

It is the **first** caveat on every design response, rendered red at the top of
the caveat list, and printed by `serve.py` at startup.

**The line to use: "the ranking works; the stability estimate does not, yet."**

---

## Five things running it found

Each would have shown up in front of judges. None was visible by reading.

1. **`/api/design` returned JSON the browser cannot parse.** `json.dumps`
   writes `Infinity` for the Pareto boundary points; `JSON.parse` rejects it.
   169 Python tests were blind to it. See D-026.
2. **The active-site veto was never called.** No triad mutant reached the top,
   but only because ESM-2 scores them badly — luck, not enforcement. See D-027.
3. **`port or SERVER.port` turned `0` into `8765`**, and Windows let a second
   server bind an occupied port while the first kept serving. See D-029.
4. **The scan estimate excluded the model load** — it promised 3 s and took
   8.5 s. See D-030.
5. **"This looks like protein, not protein."** `detected` defaults to
   `"protein"`, so the non-protein heading fired for every rejection.

---

## What works

```powershell
$env:HF_HUB_OFFLINE=1
.venv\Scripts\python.exe -m pytest tests -q
```

| Module | Tests | Notes |
|---|---|---|
| `test_api.py` | 27 | the 409; **strict JSON**; ephemeral ports; the scan estimate |
| `test_cache_boundary.py` | 28 | pollution detection |
| `test_gate_lock.py` | 24 | token logic, fingerprints |
| `test_numbering.py` | 22 | 8GU5 as the negative fixture |
| `test_spine.py` | 21 | generation is exhaustive, then the veto narrows it |
| `test_active_site.py` | 17 | **new** — the veto, and that the pipeline honours it |
| `test_lca_identity.py` | 17 | includes the exact spread decomposition |
| `test_frontend_contract.py` | 38 | the grep, plus every Image A screen by id |
| `test_intrinsic.py` / `test_mpnn_parity.py` / `test_enrichment.py` / `test_scaffolds.py` | 43 | |

**`test_frontend_contract.py` is the grep the frontend doc asked for.** There is
no bundler (D-010), so nothing else catches a mistyped import path or a font
that was never vendored — a broken relative path is a blank page at the venue.
It asserts: `fmt.js` is the only number formatter (raw `toFixed` needs a
`raw-number:` justification); no `kcal/mol`, `ddG`, `ΔΔG` or `Rosetta`; none of
the mockups' invented numbers; no emoji; no remote URLs; every import and asset
resolves; the design tokens match `concept-note.html` exactly; no shadows or
gradients.

---

## The build target lives in the repo now

`docs/product/mockups/` holds all five mockups. **Image A is the spec, not
inspiration** — `handout.md` §0 describes each of its seven screens. Image B is
rejected as a direction; exactly two things are taken from it (numbered panel
headers, the four-stage pipeline strip) and rendered in Image A's light
palette. Image C is the logo, redrawn as `web/assets/logo-mark.svg`.

The first pass at the frontend was built from §8's *prose summary* of the
mockups because the images were not in the repository, and it was missing the
homepage, the logo, the stepper, the stage cards, the tab rows, the variant
detail and the About screen. See D-031. Those exist now, and
`test_frontend_contract.py` asserts every screen by id.

**Every number in the mockups is invented.** The test file carries the list:
`12.4x`, `12,481`, `1,420 kg`, `71,000 t/yr`, `3,200`/`1,800`/`380 kg`,
`#0047`, `v2025.08`, `5/5 recovered`, `2-5 minutes`. The greps strip comments
first, so the source can still explain what each one was replaced with.

---

## The frontend, as built

```
web/
  index.html  app.css  app2.css
  assets/ logo-mark.svg
  js/ main.js store.js api.js fmt.js dom.js
      panels/ home gate feedstock results pareto structure carbon provenance
              scaffolds sequence variant about
```

Vanilla ES modules, zero build step. Eight routes: `home · design · results ·
variant · validation · impact · library · about`.

- **`app2.css` holds everything from Image A** — the dark hero band, the
  stepper, the stage cards, the tab rows, the variant detail, the life-cycle
  bars. `app.css` is unchanged and still carries the concept-note tokens
- The homepage is **the only dark surface**, and the sidebar and the Layer
  strip are hidden there. It computes nothing
- The hero image is **rendered from 6EQE coordinates by 3Dmol**. The green
  marks are the catalytic triad plus the positions the current shortlist
  proposes — both from data. No stock photography anywhere; a test asserts no
  raster file exists under `web/`
- The sidebar nav carries **line icons**; the **stepper owns the numbers** and
  appears on the design route only

Rules held, and tested:

- **`fmt.js` is the only formatter.** `fmt.interval()` always returns
  `low – high` with one precision for both ends, and `fmt.midpoint(...)` throws
  an explanation via a Proxy — the JS mirror of `Interval.__getattr__`
- **The results renderer refuses to draw if `caveats` is empty**, and says why
- The header strip is in the static markup, so it cannot depend on a panel
  having rendered
- `showDominated` defaults to **on**: a clean front on an empty axis looks like
  a drawing; the same front against 2,000 grey candidates looks like a search

---

## What is stubbed or absent

- `export/` and `POST /api/export` — **Phase 7**
- `scripts/preflight.py` — Phase 8
- Scaffold library is still **1** entry; Phase 8 takes it to 6-8
- `oxyanion_hole` is **deliberately empty**. Do not fill it from memory
- The SSE progress bar for a live scan is real but barely visible — the scan is
  1.2-2.4 s once the model is resident. The spinner and stage text carry it

---

## Next action

**Phase 7 — ARTEFACT.** The export: CSV + FASTA + `run_manifest.json`, with the
order-sheet preview rendering **the CSV's first three rows inline**, so the
artefact is visibly real rather than a promised download.

Non-negotiables carried forward:

- Every number in the export goes through the same interval rule. No midpoints
- The manifest records scorer versions, the benchmark sha256, the gate verdict
  and the feedstock spec — enough that a row can be traced back to a run
- **Write the export file as UTF-8 without a BOM.** `docs/science/results/
  gate-run-2026-09-18.json` has one (a PowerShell artefact); `Response.json()`
  strips it but a CSV parser will not
- No wet-lab claims anywhere in the artefact. It is a prioritised hypothesis
  list

---

## Live risks

- **The stability proxy is unvalidated.** Still the sharpest question available
  now that enrichment passes. It stays first in the caveats
- **The ablation says ESM-only 81.75 vs MPNN-only 80.56** — neither objective
  carries the other. The front is justified on **trade-off** grounds, not
  accuracy grounds. The gate panel says this in as many words
- **n = 14.** Real, pre-registered, small
- **Remembered numbers keep turning out wrong.** Phase 0 caught two, Phase 2
  three, Phase 3 two, Phase 6 five. **Measure, write it down, pin it with a
  test**
- **The IDE auto-stages untracked files.** Commit with an explicit pathspec and
  inspect `git diff --cached --raw` in a **separate** call first
- **Long heredocs fail in this shell.** Three attempts were mangled this
  session (backslashes eaten, unmatched-quote errors). Use the Write tool for
  any file with escapes or regexes
