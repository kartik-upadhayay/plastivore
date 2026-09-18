# STATE

**Rewritten every session. This is the handover.** If you are a new session,
read `../CLAUDE.md`, then this file, then start at "Next action".

Last updated: **2026-09-18** — **Phases 0-4 complete. 150 tests pass.
THE GATE PASSES. The stability proxy's claim does not.**

> ### GPU status
>
> **Phase 5 does not need the GPU** for development — Layer A is cached. It IS
> needed at run time for the live sequence-paste flow and the recompute button
> (Phase 6), and `serve.py` must **warm ESM-2 before it starts listening**
> (cold start is 21.5 s).

---

## Where the build is

| Phase | State |
|---|---|
| 0 — Repo and freeze | **done**, benchmark frozen and tagged |
| 1 — Foundation | **done**, `702fcad` |
| 2 — Models | **done**, `8cf482c` |
| 3 — Spine green (go/no-go) | **done**, `9e1f4ee` |
| 4 — **The gate** | **done**, `f6e1ffb`, 150 tests |
| 5 — Server | **next** |
| 6-8 | not started |

---

## THE GATE PASSES

Criterion `v1`, frozen before the benchmark existed.

| | |
|---|---|
| **T** (mean within-position percentile) | **81.75** — null 50 by construction |
| **p** | **0.0001** |
| **bootstrap 95% CI** | **71.03 – 91.27** |
| eligible entries | 14, minimum 10 |
| top-decile enrichment | 5.00× (non-gating) |
| AUROC vs 11 negatives | 0.838 (**floor test**) |

All three pre-registered conditions met. Token minted; design path unlocked.
**Freeze proof holds.** Full artefact in `docs/science/results/`.

```powershell
.venv\Scripts\python.exe -m plastivore.cli gate --report
```

---

## THE STABILITY PROXY'S CLAIM IS NOT SUPPORTED

**A real negative result. Do not let it get buried.**

`score/stability.py` makes exactly one quantitative claim — sign agreement
with published effect directions:

| axis | agreement | |
|---|---|---|
| thermostability | **7/14 = 50.0%** | **the axis it claims** |
| hydrolytic activity | 8/10 = 80.0% | an axis it does not claim |
| pooled | 15/24 = 62.5% | **never quote alone** |

**50.0% is exactly chance.** Consequences that must propagate:

- the stability axis is **unvalidated** and is described that way everywhere;
- **Phase 3's feedstock model inherits it** — it uses ProteinMPNN
  designability as a thermostability stand-in;
- the pooled 62.5% must never be quoted alone.

**The line to use: "the ranking works; the stability estimate does not, yet."**

The gate inserts this as the **first** caveat, and `test_gate_lock.py` asserts
it leads rather than trails.

---

## The ablation needs careful wording

ESM-only `T = 81.75`, MPNN-only `T = 80.56`. The two objectives enrich
**almost equally well alone**.

The dry run's per-mutation complementarity still holds — structure rescues
S121E, ESM scores R280A better — but **in aggregate neither is carrying the
other**, and a single-objective pipeline would have scored about the same on
this benchmark.

**So the Pareto front is justified on TRADE-OFF grounds, not accuracy
grounds.** Say it that way. Claiming the combination is more accurate would be
overclaiming against our own measurement.

---

## What works

**150 tests pass**, none skipped, none xfail:

```powershell
$env:HF_HUB_OFFLINE=1
.venv\Scripts\python.exe -m pytest tests -q
```

| Module | Notes |
|---|---|
| `validation/benchmark.py` | Loads, verifies sha256 (raises, never warns), builds the FreezeProof |
| `validation/enrichment.py` | The pre-registered statistics. Nothing re-derived |
| `validation/gate.py` | Verdict, token, lock. `require_token` → 409 |
| `score/active_site.py` | Triad **hard-vetoed** with the count shown; first shell flagged, not vetoed |
| `score/stability.py` | Proxy in **a.u.**, never kcal/mol. `claim_supported` exposes its own failure |

CLI: `design`, `gate`, `scaffolds`, `lca`.

**`gate` exits 0 whatever the verdict** — a FAIL is a result, not a tooling
error, and a non-zero exit would tempt someone to "fix" it.

---

## What is stubbed or absent

- `api/`, `serve.py`, `run.ps1` — **the whole of Phase 5**
- `export/` — Phase 7
- `web/` — only `vendor/`. No `index.html`, CSS or JS
- `scripts/preflight.py` — Phase 8
- `oxyanion_hole` is **deliberately empty**, so the `active_site.py` branch
  that would veto it is unreachable and says so. Do not fill it from memory

---

## Next action

**Phase 5 — SERVER.** Sonnet 5 at medium.

Order: router + static + health → **domain-specific input validation** →
read-only endpoints → SSE + `JobRegistry` + the GPU semaphore → the four POST
endpoints.

Non-negotiables:

1. **`POST /api/design` returns 409 without a valid current gate token.**
   `validation/gate.require_token` already raises `GateNotPassed`; the router
   maps it to 409. `test_gate_lock.py` covers the token logic — Phase 5 adds
   the HTTP assertion.
2. **`serve.py` must warm ESM-2 BEFORE it starts listening.** Cold start is
   21.5 s; the first judge interaction must not pay it.
3. **One global `threading.Semaphore(1)` serialises ALL GPU access.** Two
   concurrent ESM-2 scans would exhaust 8 GiB. A judge clicking twice must
   queue and be told it is queued, not crash.
4. **Every computational response carries `X-Plastivore-Layer` and
   `X-Plastivore-Compute-Ms`**, and the UI displays the millisecond figure.
5. **`caveats` is required and non-empty**, server-emitted.
6. Validation must report a non-canonical residue **with its position and
   character**, detect nucleotides, accept FASTA headers, and give a length
   band with an estimated scan time.

`http.server.ThreadingHTTPServer`, stdlib only (D-009).

---

## Live risks

- **The stability proxy is unvalidated** (above). The most likely thing a
  sharp judge probes now that enrichment passes.
- **The benchmark mixes assay axes** — disclosed in `CURATION-NOTES.md`,
  `limitations.md` and the gate's own caveats.
- **n = 14.** Real, pre-registered, and small. The power note says the
  benchmark could not have detected an effect as small as `T = 60`; the effect
  present was `T = 81.75`, well clear of the critical value 63.5. Being
  underpowered for a marginal effect does not weaken a large one that was
  found — but say it precisely.
- **AUROC 0.838 is a floor test**, not fine-grained discrimination. Caveat
  pre-registered before the result was known.
- **ESM-2 cold start 21.5 s.** Warm before listening.
- **Remembered numbers keep turning out wrong.** Phase 0 caught two, Phase 2
  three, Phase 3 two. **Measure, write it down, pin it with a test.**
- **The IDE auto-stages untracked files.** Commit with an explicit pathspec
  and inspect `git diff --cached --raw` in a **separate** call first.
- **Demo-day hardware** — projector, adapter, mains power. `powercfg` reports
  **Balanced**, not High Performance; the GPU performed to spec anyway.
