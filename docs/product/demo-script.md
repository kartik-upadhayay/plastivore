# DEMO SCRIPT AND FALLBACK LADDER

Everything here assumes the wifi is off and `scripts/preflight.py` printed
**READY**. If it did not, work the problem list it printed — it names the fix
for each line.

```
set HF_HUB_OFFLINE=1
python scripts/preflight.py
python -m plastivore.serve
```

Open <http://127.0.0.1:8765/>.

---

## The argument, in the order the screens make it

The running order is not the order the work was done in. It is the order that
survives cross-examination: **the test comes before the output.**

### 1 — Landing

Say what the problem is, and let the page say the rest. The band below *How it
works* is a schematic of chains being cleaved, and it is labelled as one.

> "India generates 7.8 Mt of textile waste a year. Under 1% of clothing is
> recycled back into clothing. Polyester is the majority of it, and mechanical
> recycling degrades the fibre every pass."

**Do not** claim anything has been made. The word to use is *hypothesis*.

### 2 — Validation, BEFORE the design screen

This is the one deliberate move in the whole demo. Go to **Validation**
first, not Results.

> "Before I show you a prediction, here is the test the method had to pass to
> be allowed to make one. The benchmark is 29 published variants, frozen
> before the scoring code existed — that's provable from the commit ancestry,
> not from a date. T is 81.75 against a null of exactly 50, and the null is 50
> **by construction**: T is a within-position percentile, so a random
> substitution averages 50 without my having to argue for a null model."

Then, unprompted, show the failure:

> "The stability proxy **fails its own validation**. Sign agreement on
> thermostability is 50.0% — chance. It is reported as NOT SUPPORTED on this
> screen and in every export, and any ranking that leans on it inherits that."

Volunteering the failure is the strongest thing in the demo. A judge who finds
it themselves has caught you; a judge who is handed it is being shown the
standard you hold yourself to.

### 3 — Feedstock, and the gate that is real

Move a slider. Press **Run PLASTIVORE**. It lands on Results.

If asked whether the gate is real:

> "It is an API invariant, not a UI convention. `POST /api/design` returns
> **409** without a token the server minted, and the browser cannot mint one."

**Rehearse demonstrating the lock once.** Start the server with `--no-gate`
and press Run: the design screen says it is locked and explains why.

### 4 — Results: why this one

The why-block is generated from the payload, so it cannot drift from the table
under it. The points to make:

- **Nothing dominates it.** Front 1 of a real non-dominated sort over ~6,000
  candidates, with the dominated cloud drawn behind it.
- **It is the knee**, and that is the whole selection rule: the best available
  compromise, not the best score on either axis. It is the ringed point.
- **What it does not say.** It is a ranking, not a measurement.

Then the panel a judge will otherwise find on their own:

> "Three of the six inputs **cannot** change which variant wins. pH, particle
> size and polyester fraction multiply every candidate's score by the same
> number, so they change how much you recover, not which variant recovers it.
> The model has no per-variant pH chemistry and I have not invented one.
> **Temperature** is the one that moves the answer — watch."

Move temperature from 35 °C to 65 °C. The lead changes.

### 5 — Impact

Every carbon figure is an interval and there is no midpoint anywhere, by
construction. The tornado shows which parameter owns the spread.

### 6 — Order sheet

End here. Build it, and show that the preview is the real first rows of the
real file, that the manifest pins both structure and sequence hashes, and that
every FASTA record carries its own "not validated" line.

> "This is the artefact. It is a prioritised hypothesis list a lab could act
> on, and every file in it says so without needing me standing next to it."

---

## The fallback ladder

Take the highest rung that still works. **Never improvise downward in
silence** — say which rung you are on.

| # | Failure | What to do |
|---|---|---|
| 1 | GPU busy or under 3 GiB free | Nothing. The ladder drops the batch size on its own and the banner says so. |
| 2 | No CUDA at all | Nothing. Layer A is cached for **both** fp16 and fp32, so the CPU path is a cache hit, not a recompute. Preflight confirms this per device. |
| 3 | 3Dmol / WebGL will not start | The SVG sequence track is already on the screen and carries the same information. Say so and continue. |
| 4 | A structure will not render | Results and the trade-off plot are unaffected; the argument does not depend on the picture. |
| 5 | The gate FAILS on the day | **Demonstrate it.** The design path locks and the screen explains why. A tested method that failed, shown with its test, is a stronger position than an untested one that passed. |
| 6 | The server will not start | `python -m plastivore.cli design --report` prints the whole run to the terminal, gate included. |
| 7 | The laptop will not boot | The exported bundle in `var/exports/` is three files that stand alone. The manifest carries the caveats. |

---

## The two rehearsals, and what each is really for

Run both. They fail differently.

### Wifi physically off

Not "disconnected in software" — **off**. This catches a font, a script or a
model weight that was being fetched without anyone noticing, because with the
network up a fetch succeeds and is invisible.

```
python scripts/preflight.py --offline
```

`--offline` fails if the network is reachable, so it cannot pass by accident.

### `CUDA_VISIBLE_DEVICES=-1`

Use `-1`, not `""`.

With an empty string, torch reports `is_available()` **True** and
`device_count()` **0** — the worst possible pair, because code that trusts
`is_available()` proceeds and then fails on first use. `device.py` now treats
that combination as "no GPU", so either form is safe, but `-1` is the one that
is unambiguous at the shell.

```
set CUDA_VISIBLE_DEVICES=-1
python scripts/preflight.py
```

What this rehearsal is really testing is **the cache, not the code**. `dtype`
is part of the Layer A cache key on purpose — fp16 and fp32 are different
computations and pretending otherwise would make the cache lie — so a store
warmed only on the GPU is a *miss* on the CPU path. The first CPU run
recomputes ESM-2 and the scores shift in the fourth decimal.

Preflight checks the key the demo will actually look up, so it says READY only
when the device in front of you is warm.

---

## Questions worth having an answer ready for

**"Have you made any of these?"**
No. Nothing here has been expressed, purified or assayed. It is a prioritised
hypothesis list, and every screen and every exported file says so.

**"Why does the same mutation appear in every recommendation?"**
Because combination scores are the additive sum of per-substitution
log-ratios, and K253Y is the single highest-scoring substitution. Any
high-likelihood combination contains it. That additivity bias is stated in the
caveats: the sum is the correct additive estimate of the joint log-likelihood
ratio, and it carries no penalty for mutational load, which is real.

**"Is ProteinMPNN telling you about activity?"**
No. It measures designability given the structure. It is used as a stand-in
for thermostability and that stand-in **fails its own validation** on this
benchmark.

**"How do I know the benchmark was not chosen to fit?"**
Commit ancestry. The benchmark file is an ancestor of the first commit that
contains any scoring code, and the `git log --diff-filter=A` command that
proves it is printed on the Validation screen to run on this laptop.
