# PRIOR ART — the dry runs

Preserved, not extended. These two scripts produced the measured numbers the
whole project rests on, so they are kept exactly as they ran rather than
tidied, refactored or re-pointed at the new paths.

**They will not run from this directory.** Both resolve `6eqe.pdb`,
`ProteinMPNN/` and `mpnn_out/` relative to the repository root, and those
assets have since moved (`data/structures/`, `tests/fixtures/mpnn/`). Fixing
the paths would mean editing the artefact that justifies the architecture. The
production equivalents are `models/esm.py` and `models/mpnn.py`.

---

## `dryrun_score.py` — ESM-2 masked-marginal scan

Scans every single mutant of IsPETase with ESM-2 650M and prints a table.
One hardcoded protein, print-only, no caching, no CLI.

**Measured: 5,510 single mutants in 7.1 s, peak 1.36 GiB of 7.9 GiB.**

The peak matters more than the time. It is low because the script takes a
**per-position slice** rather than materialising full `(B, L, vocab)` fp32
logits. `models/esm.py` must preserve that, and it is the difference between
the demo running and not running on an 8 GiB card.

## `dryrun_mpnn.py` — ProteinMPNN ranking

Reads a precomputed `.npz` and ranks mutants. Works.

It also **carries a hand-copied dict of ESM percentiles** — a literal
hardcoded table of results. That is exactly what the production pipeline must
never do, and it is a useful thing to have in the repository: the contrast
between this file and `score/intrinsic.py` is the difference between a
prototype and a defensible system.

---

## The result

```
mutation     ESM-2 pct    MPNN pct     shift
S121E            59.2%       98.7%     +39.5
N233K            86.3%       99.9%     +13.6
R224Q            89.8%       92.7%      +2.9
D186H            90.1%       92.6%      +2.5
R280A            97.5%       84.1%     -13.4
             ---------   ---------
mean             84.6%       93.6%
```

The five substitutions are the FAST-PETase set, confirmed verbatim in the Lu
et al. abstract (`10.1038/s41586-022-04599-z`).

**What it establishes.** Evolutionary likelihood carries real signal for
engineered function (84.6% against 50% by chance), and **the two methods are
complementary rather than redundant** — structure conditioning rescues S121E,
ESM-2 scores R280A better. That is the measured justification for
multi-objective design instead of a single scalar, and it is why
`score/pareto.py` exists.

### The caveats travel with these numbers. Always.

- **n = 5 is a direction, not a significance test.**
- **ProteinMPNN unconditional probabilities measure designability given
  structure, not catalytic activity.** A proxy, and called one.
- **All five ESM-2 scores are negative.** The *ranking* carries the
  information, not the sign. ESM-2 considers all five substitutions worse than
  wild-type, which is unsurprising: evolution did not optimise this enzyme for
  industrial PET hydrolysis. The signal is that they rank in the 84.6th
  percentile **among all possible substitutions at their positions**, not that
  the model endorses them.

**These numbers are global percentiles.** The gate's primary statistic is a
**within-position** percentile, whose null is 50 by construction. The two are
**not comparable**, and `84.6%` is deliberately not used as a threshold
anywhere — see `../benchmark-protocol.md` section 2.2.

---

## Why one of these five is now a benchmark conflict

`R280A` appears above as a FAST-PETase component, and in
`data/benchmark/known_variants.v1.jsonl` it is labelled **beneficial on the
thermostability axis** — while Joo et al. 2018 measured it as retaining
"similar hydrolytic activity" to wild type.

Both are true: R280A is activity-neutral and stability-beneficial. Disclosed
in `data/benchmark/CURATION-NOTES.md`. It is a good illustration of why
`evidence` is a mandatory field: without recording *what was measured*, the
two results look like a contradiction rather than two properties.

---

## The reference fixture

`mpnn_out/unconditional_probs_only/6eqe.npz` was the dry run's output. Its job
has changed, so it moved and was renamed:

```
tests/fixtures/mpnn/6eqe_unconditional.npz
  sha256  fa149746c356a3fb8a69968abc08915c2a7c338a595326323a5d02b4390a1534
  27,492 bytes
  log_p        (1, 265, 21)  float32
  S            (265,)        int64
  mask         (265,)        float32
  design_mask  (265,)        float32
```

As dry-run output it was a result. As a committed fixture it is the
**permanent proof that refactoring the model call never silently changed the
numbers** — in-process ProteinMPNN was measured bit-identical to the CLI
(max abs delta = 0.0), and that measurement is worthless unless something
keeps re-checking it. `tests/test_mpnn_parity.py` does, in Phase 2, before
`mpnn.py` is trusted.

`mpnn_out/` itself is gitignored: it reads as scratch output and would
eventually be deleted.
