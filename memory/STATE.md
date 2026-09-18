# STATE

**Rewritten every session. This is the handover.** If you are a new session,
read `../CLAUDE.md`, then this file, then start at "Next action".

Last updated: **2026-09-18** — **Phases 0-5 complete. 169 tests pass.
The app runs end to end over HTTP.**

> ### GPU status
>
> Needed at run time for the live sequence-paste flow and the recompute
> button. **Not needed to build the frontend** — Layer A is cached and the
> server warms in 3.26 s.

---

## Where the build is

| Phase | State |
|---|---|
| 0 — Repo and freeze | **done** |
| 1 — Foundation | **done**, `702fcad` |
| 2 — Models | **done**, `8cf482c` |
| 3 — Spine green | **done**, `9e1f4ee` |
| 4 — The gate | **done**, `f6e1ffb` |
| 5 — **Server** | **done**, `14718a3`, 169 tests |
| 6 — Frontend | **next** |
| 7-8 | not started |

---

## It runs

```powershell
.\run.ps1
```

Warms (3.26 s warm cache), runs the gate, then listens on
`http://127.0.0.1:8765/`. Verified by hand against a live server:

| | |
|---|---|
| `POST /api/design` without a token | **409** |
| with a forged token | **409** |
| `POST /api/gate/run` | PASS, token minted |
| `POST /api/design` with that token | 200 |
| `X-Plastivore-Layer` | `B-only` |
| `X-Plastivore-Compute-Ms` | `209.7` |
| caveats | 11, **first one is the stability failure** |
| dropped for coverage | 532 |

**The token lives on the server.** A token the browser could mint would not be
a lock.

---

## Two results the UI must carry

### 1. The gate PASSES

`T = 81.75`, `p = 0.0001`, CI `71.03 – 91.27`, 14 eligible. Freeze proof
holds. Full artefact in `docs/science/results/`.

### 2. The stability proxy's claim does NOT hold

Sign agreement on **thermostability — the axis it claims — is 7/14 = 50.0%,
exactly chance.** On hydrolytic activity (an axis it does not claim) it is
8/10. The pooled 62.5% must never be quoted alone.

The API already puts this **first** in `caveats`, and `serve.py` prints it at
startup. **The UI must not bury it.**

**The line to use: "the ranking works; the stability estimate does not, yet."**

---

## What works

**169 tests pass**, none skipped, none xfail:

```powershell
$env:HF_HUB_OFFLINE=1
.venv\Scripts\python.exe -m pytest tests -q
```

| Module | Notes |
|---|---|
| `api/validate.py` | Non-canonical residue **with position and character**; DNA/RNA identified, not merely rejected; FASTA accepted; estimated scan time |
| `api/jobs.py` | Ring buffer for `Last-Event-ID` replay; **one** GPU semaphore; a queued job says it is queued |
| `api/sse.py` | `write(); flush()`. No framework |
| `api/routes.py` | 17 routes. The 409 fires **before** any work |
| `api/state.py` | Server-side token; `warm()` before listening |
| `serve.py` / `run.ps1` | One command. Sets `HF_HUB_OFFLINE`, refuses to guess if `.venv` is missing |

---

## A bug worth remembering

**sqlite3 refuses a connection from a thread other than the one that created
it**, and `ThreadingHTTPServer` gives every request its own thread. The cache
was built during warm-up in the main thread, so the *first* `/api/health`
raised `ProgrammingError`. It would have appeared the instant a judge loaded
the page.

Fixed: `check_same_thread=False` plus two locked helpers, `_query` and
`_write`. **Nothing touches the connection directly.** If you add a query, use
the helpers.

---

## What is stubbed or absent

- `web/` — only `vendor/` (3Dmol, fonts, licences). **No `index.html`, CSS or
  JS.** The server serves a placeholder page listing the live endpoints
- `export/` and `POST /api/export` — Phase 7
- `scripts/preflight.py` — Phase 8
- `oxyanion_hole` is **deliberately empty**. Do not fill it from memory

---

## Next action

**Phase 6 — FRONTEND.** Sonnet 5 at medium. Vanilla ES modules, **zero build
step** (D-010).

Order — the cut list read backwards, so whatever is built last is whatever can
be dropped:

1. `index.html`, design tokens, `store.js`, `api.js`, **the Layer A/B header
   strip**
2. **The gate panel FIRST** — it is the centrepiece, so it must not be the
   thing that runs out of time
3. Feedstock + results, end to end
4. Pareto SVG (inline, no chart library)
5. Provenance + recompute
6. Carbon
7. Sequence paste with SSE
8. **SVG sequence track, THEN** 3Dmol

Non-negotiables:

- **`fmt.js` is the only number formatter.** `fmt.interval()` always returns
  `low – high`. There is no midpoint anywhere
- **The results renderer REFUSES to render if `caveats` is empty**
- The header strip shows `LAYER A — CACHED (n)` in amber and
  `LAYER B — LIVE · n ms` in accent, **at all times**
- On gate FAIL the panel goes red and **the design panel locks**
- Never the strings `kcal/mol`, `ddG`, `ΔΔG` or `Rosetta`. The stability axis
  is `stability proxy (a.u.)`; the stack is `ESM-2 650M + ProteinMPNN v_48_020`
- Real measured numbers, never round ones. `84.6%`, `0.573 s`, `1.36 GiB`,
  `T = 81.75`, `p = 0.0001`
- Three faces: **Source Serif 4** headings, **IBM Plex Sans** UI, **IBM Plex
  Mono** sequences and hashes. Self-hosted, already in `web/vendor/fonts/`
- Tabular numerals in every data table
- No shadows, no gradients, no emoji, no stock photography

Design tokens are in `docs/architecture/05-frontend.md` and must be reused
exactly from `concept-note.html`.

---

## Live risks

- **The stability proxy is unvalidated.** The most likely thing a sharp judge
  probes now that enrichment passes. It must stay visible in the UI
- **The ablation says ESM-only 81.75 vs MPNN-only 80.56** — neither objective
  carries the other. The Pareto front is justified on **trade-off** grounds,
  not accuracy grounds. Do not overclaim in UI copy
- **The benchmark mixes assay axes** — disclosed in three places already
- **n = 14.** Real, pre-registered, small
- **ESM-2 cold start 21.5 s.** `serve.py` warms before listening; keep it that
  way
- **Remembered numbers keep turning out wrong.** Phase 0 caught two, Phase 2
  three, Phase 3 two. **Measure, write it down, pin it with a test**
- **The IDE auto-stages untracked files.** Commit with an explicit pathspec
  and inspect `git diff --cached --raw` in a **separate** call first
- **Demo-day hardware** — projector, adapter, mains power. `powercfg` reports
  **Balanced**; the GPU performed to spec anyway
