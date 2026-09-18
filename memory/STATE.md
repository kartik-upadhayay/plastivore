# STATE

**Rewritten every session. This is the handover.** If you are a new session,
read `../CLAUDE.md`, then this file, then start at "Next action".

Last updated: **2026-09-18** — **Phases 0-6 complete. 223 tests pass.
The interface is built and verified in a real browser.**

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
| 6 — **Frontend** | **done**, 223 tests |
| 7 — Artefact (export) | **next** |
| 8 — Hardening | not started |

---

## It runs

```powershell
.\run.ps1
```

Warms, runs the gate, then listens on `http://127.0.0.1:8765/`. The page opens
on **Validation**, not on the design panel: the first thing anyone sees is the
test the scoring had to pass.

Verified in headless Chrome over CDP — **zero exceptions, zero console errors,
zero failed requests** — across all five views, and again with a FAIL gate.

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
| `test_api.py` | 25 | the 409; **strict JSON**; ephemeral ports; the scan estimate |
| `test_cache_boundary.py` | 28 | pollution detection |
| `test_gate_lock.py` | 24 | token logic, fingerprints |
| `test_numbering.py` | 22 | 8GU5 as the negative fixture |
| `test_spine.py` | 21 | generation is exhaustive, then the veto narrows it |
| `test_active_site.py` | 17 | **new** — the veto, and that the pipeline honours it |
| `test_lca_identity.py` | 17 | includes the exact spread decomposition |
| `test_frontend_contract.py` | 26 | **new** — see below |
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

## The frontend, as built

```
web/
  index.html  app.css
  js/ main.js store.js api.js fmt.js dom.js
      panels/ gate feedstock results pareto structure carbon provenance
              scaffolds sequence
```

Vanilla ES modules, zero build step. Sidebar: **New design · Results ·
Validation · Impact · Library**, numbered `01`–`11` across the panels.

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
