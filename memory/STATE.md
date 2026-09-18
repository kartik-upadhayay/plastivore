# STATE

**Rewritten every session. This is the handover.** If you are a new session,
read `../CLAUDE.md`, then this file, then start at "Next action".

Last updated: **2026-09-18** — **Phases 0-3 complete. 116 tests pass.
THE SPINE IS GREEN.**

> ### GPU status
>
> **Phase 4 does not need the GPU.** Layer A is cached and the gate reads the
> ESM-2 matrix from it. The GPU is needed again only if `var/` is deleted, or
> for the recompute button in Phase 6.

---

## Where the build is

| Phase | State |
|---|---|
| 0 — Repo and freeze | **done**, benchmark frozen and tagged |
| 1 — Foundation | **done**, `702fcad` |
| 2 — Models | **done**, `8cf482c` |
| 3 — **Spine green (go/no-go)** | **done**, `9e1f4ee`, 116 tests |
| 4 — **The gate** | **next** |
| 5-8 | not started |

---

## The spine is green. This is what that means, measured

```
python -m plastivore.cli design --scaffold ispetase_wt \
    --feedstock data/presets/panipat.json --top-k 10
```

6,036 candidates (4,978 single + 1,058 combinatorial), two objectives, a
Pareto-rank column, an interval CO2e column, and a provenance line naming
every Layer A cache key with its value hash.

| change | positions moved in the top 10 | fit |
|---|---|---|
| crystallinity 38 → 15 | 2/10 | 0.078 → 0.128 |
| process temp 50 → 70 | **5/10** | 0.078 → 0.002 |
| dye load 2.5 → 0.0 | 2/10 | 0.078 → 0.135 |

Identical inputs give an **identical ranking** and a **different elapsed
time** (236.5 ms then 199.7 ms). That jitter is the no-memoisation evidence.

**Why temperature moves the ranking more than crystallinity does:**
crystallinity mostly scales the whole front down, while temperature interacts
with each variant's designability through its effective optimum. Those are the
only two variant-by-spec interactions in the model, and they are why the
*order* moves rather than just the scores. Worth saying out loud in the demo.

**At 70 °C the fit collapses to 0.002, and that is correct.** Wild-type
IsPETase has Tm 46.8 °C and is dead at PET's glass transition. It is the whole
reason this field engineers for thermostability. Asserted as a scientific
sanity check in `test_spine.py`.

---

## What works

**116 tests pass**, none skipped, none xfail:

```
$env:HF_HUB_OFFLINE=1
.venv\Scripts\python.exe -m pytest tests -q
```

| Module | Notes |
|---|---|
| `score/feedstock.py` | Layer B. Two variant-by-spec interactions. Every coefficient sourced or ASSUMPTION-labelled |
| `score/pareto.py` | Vectorised non-dominated sort, crowding, knee. **Intersects coverage and reports what it dropped** |
| `score/combine.py` | Singles + combinatorial. Additivity assumption labelled |
| `lca/model.py` | `headline_*` (published, unconditioned) and `scenario_*` (conditioned) kept **separate** |
| `cli.py` | `design`, `scaffolds`, `lca`. stdlib argparse |

**Coverage intersection is enforced:** ESM-2 290 positions, ProteinMPNN 262,
front computed over the 262 shared, **532 single mutants dropped and counted**
rather than imputed or silently discarded.

---

## Two discrepancies found in Phase 3, both documented

1. **The published LCA floor is not a conservative rounding.** The arithmetic
   gives `37,400–279,500 t CO2e/yr`; the concept note publishes
   `40,000–280,000`. The high bound rounds up 0.2% (harmless), but **the low
   bound rounds up 7.0%**, making the published floor slightly stronger than
   the arithmetic supports. **The app shows the computed interval.** If a judge
   puts the PDF beside the screen, the honest answer is that the PDF rounded.
   `test_lca_identity.py` pins both the arithmetic and the size of the gap.

2. **`380–1,420 kg CO₂e/t` in the frontend doc was wrong** — it kept the
   mockup's invented `1,420`. The same parameters give **`374–2,795 kg/t`**.

---

## Known bias, disclosed rather than fixed

**Additive scoring systematically favours larger combinations.** Summing
favourable per-substitution scores grows with the count, so 3- and 5-mutation
variants crowd out single mutants on the likelihood axis. The sum IS the
correct additive estimate of the joint log-likelihood ratio, but it carries no
penalty for mutational load, which is real.

The per-substitution mean is printed beside the sum, and a caveat states it.
If a judge asks why there are no single mutants in the shortlist, that is the
answer — and FAST-PETase being 5 substitutions is why combinatorial output was
required in the first place.

---

## What is stubbed or absent

- `validation/` — **the whole of Phase 4.** `benchmark.py`, `enrichment.py`,
  `gate.py` do not exist
- `score/stability.py`, `score/active_site.py` — Phase 4
- `export/`, `api/`, `serve.py` — none exist
- `web/` — only `vendor/`. No `index.html`, CSS or JS
- `run.ps1`, `scripts/preflight.py` — do not exist
- `oxyanion_hole` is **deliberately empty**. Do not fill it from memory

---

## Next action

**Phase 4 — THE GATE.** Opus 5 at xhigh. No GPU needed.

Order: `validation/benchmark.py` + FreezeProof → `validation/enrichment.py` →
`validation/gate.py` + token → `score/active_site.py` veto and
`score/stability.py` sign-agreement → `tests/test_gate_lock.py`.

**The criterion is already frozen and must not be re-derived.** Read
`data/gate_criterion.json`, which was committed *before* the benchmark:

- primary objective **declared singular in advance**: ESM-2 masked marginal
- primary statistic `T` = mean **within-position** percentile, **null = 50 by
  construction**
- one-sided **position-matched randomisation**, 10,000 draws, **seed
  20260918**
- `PASS` requires `p <= 0.05` **and** `T >= 60.0` **and** bootstrap 95% CI
  lower bound `> 50`
- `INCONCLUSIVE` is decided by a **generated power note**, not judgement
- **`p <= 0.05` with `T < 60` is a `FAIL`**, not a pass

**The 84.6% dry-run figure is a GLOBAL percentile and is NOT comparable to
`T`.** It is deliberately not a threshold anywhere.

Eligible entries: 14 IsPETase beneficial singles, against `min_eligible_n` of
10. Negatives for AUROC: 11 deleterious + 1 neutral.

**Commit the first gate run as a result artefact whatever it says.**

---

## Live risks

- **The enrichment test may fail.** A scientific result, not a bug. 9.5/10 is
  about shipping a working, non-hardcoded app — **not a promise that the gate
  passes.** If it fails, it is presented as a finding about the limits of
  evolutionary priors, exactly as the concept note predicted.
- **The benchmark mixes assay axes.** `beneficial` rests on thermostability;
  `deleterious`/`neutral` on room-temperature activity. Disclosed in
  `CURATION-NOTES.md` and it **must reach the gate panel narration and
  `limitations.md`** — Phase 4 is where that happens.
- **`R280A` and `W159H` are conflicted** — stability-beneficial,
  activity-neutral and activity-deleterious respectively.
- **ESM-2 cold start is 21.5 s** (7.6–8.6 s warm). Phase 5 must warm the model
  **before the server starts listening**.
- **Remembered numbers keep turning out wrong.** Phase 0 caught the LCC-ICCG
  transposition and D206N; Phase 2 caught three more (D-025); Phase 3 caught
  two LCA inconsistencies. **Measure, write it down, pin it with a test.**
- **The IDE auto-stages untracked files.** Commit with an explicit pathspec —
  `git commit --only -- <paths>` — and inspect `git diff --cached --raw` in a
  **separate** call first.
- **Demo-day hardware** — projector, adapter, mains power. `powercfg` reports
  **Balanced**, not High Performance; the GPU performed to spec anyway.
