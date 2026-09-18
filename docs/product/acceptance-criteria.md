# ACCEPTANCE CRITERIA

**This is the only document in the repository that a non-coder can execute end
to end. That is its entire reason to exist.**

Every check below is a command to paste into PowerShell, an expected result,
and what it means if the result differs. No check requires reading code, and no
check requires judgement about whether output "looks right".

**How to use it.** Open PowerShell in the repository root. Paste one command.
Compare against **Expect**. If it matches, tick it. If it does not, the
**If it fails** line says what it means — report that line, not a screenshot.

```powershell
cd C:\Users\karti\OneDrive\Desktop\Startup\Plastivore
```

Checks are grouped by the phase that makes them runnable. **A check from a
later phase is not a failure before that phase — it is not yet applicable.**
`memory/STATE.md` says which phase the build is in.

---

# PHASE 0 — runnable now

## AC-0.1 — The repository exists and its first commit contains no code

**Proves** the freeze proof has a foundation: the first commit is documentation
only, so no scorer can predate the benchmark.

```powershell
git log --reverse --format="%h %ad %s" --date=short | Select-Object -First 1
```

**Expect** one line: a short hash, a date, and a message about the
documentation and memory skeleton.

```powershell
git ls-tree -r --name-only (git rev-list --max-parents=0 HEAD) | Select-String "^src/" | Measure-Object -Line
```

**Expect** `Lines : 0`.

**If it fails** — a non-zero count means code landed in the first commit. The
freeze proof is compromised and Phase 0 must be redone from a clean history.
Stop and report it.

---

## AC-0.2 — The benchmark protocol was committed before the benchmark data

**Proves** the pass criterion was not chosen after seeing what would pass.

```powershell
git log --diff-filter=A --format="%ad  %s" --date=short -- docs/science/benchmark-protocol.md
git log --diff-filter=A --format="%ad  %s" --date=short -- data/benchmark/known_variants.v1.jsonl
```

**Expect** two lines. The **protocol date is the same as or earlier than** the
data date, and they are different commits.

**If it fails** — if the data predates the protocol, the criterion cannot be
shown to have been set in advance. Report it; it is not fixable by editing
files.

---

## AC-0.3 — No scoring code existed when the benchmark was frozen

**Proves** the benchmark could not have been tuned to pass, because nothing
existed to tune it against.

```powershell
git ls-tree -r --name-only benchmark-frozen-v1 | Select-String "plastivore/score/|validation/enrichment" | Measure-Object -Line
```

**Expect** `Lines : 0`.

**If it fails** — any match means a scorer existed in the tree at the freeze
commit. **This is the check a judge is most likely to run.** Report it.

---

## AC-0.4 — The benchmark file has not changed since it was frozen

**Proves** the frozen benchmark is the one being used.

```powershell
(Get-FileHash -Algorithm SHA256 data\benchmark\known_variants.v1.jsonl).Hash.ToLower()
Get-Content data\benchmark\known_variants.v1.jsonl.sha256
```

**Expect** the two hashes are **identical**.

**If it fails** — the benchmark was edited after freezing. Either the edit is
reverted, or the benchmark is re-frozen as `v2` with a new tag and the change
recorded in `memory/DECISIONS.md`. **Never edit the `.sha256` to match.**

---

## AC-0.5 — The benchmark contains deliberate negatives

**Proves** AUROC is meaningful. A benchmark of positives only can measure
recovery but cannot measure discrimination.

```powershell
Select-String -Path data\benchmark\known_variants.v1.jsonl -Pattern '"mutations": \["S160A"\]|"mutations": \["D206A"\]|"mutations": \["H237A"\]' | Measure-Object -Line
```

**Expect** `Lines : 3`.

**If it fails** — the triad knockouts are missing. The gate can still run but
AUROC cannot be computed, and the gate panel must say so rather than omitting
it.

**Why the pattern is this fussy.** An earlier draft of this check searched for
the bare strings `S160A|D206N|H237A` anywhere in the file. It returned `3` and
looked like a pass — but `D206N` matched **prose inside a `source_note`**
explaining that D206N was the planning handoff's error and D206A is the
measured knockout. A check that passes on a comment is worthless. This version
matches the structured `mutations` field, and returns `3` for the correct set
and `2` for the wrong one.

The knockout is **D206A**, not D206N: protocol 1.2(b) requires a measured
effect, and no source consulted measured D206N.

---

## AC-0.6 — Every benchmark entry declares its numbering convention

**Proves** no entry relies on an implied convention — the field most likely to
be wrong by omission.

```powershell
$n = (Get-Content data\benchmark\known_variants.v1.jsonl | Measure-Object -Line).Lines; $m = (Select-String -Path data\benchmark\known_variants.v1.jsonl -Pattern '"numbering"' | Measure-Object -Line).Lines; "entries=$n  with-numbering=$m"
```

**Expect** the two counts are **equal**.

**If it fails** — an entry has no `numbering` field. It must be added or the
entry dropped. A missing convention produces mutations at the wrong residues,
silently.

---

## AC-0.7 — The offline assets are present

**Proves** venue wifi is not a dependency.

**Already in the repository — these must all be `True` now:**

```powershell
Test-Path data\structures\6eqe.pdb, ProteinMPNN\vanilla_model_weights\v_48_020.pt, tests\fixtures\mpnn\6eqe_unconditional.npz
Test-Path "$env:USERPROFILE\.cache\huggingface\hub\models--facebook--esm2_t33_650M_UR50D"
```

**Expect** all `True`.

**If it fails** — note which one. The ESM-2 cache is the only item that cannot
be replaced quickly; the others are small. Anything missing must be restored
**while internet is available**, not at the venue.

**Vendored web assets — fetched, and these must all be `True`:**

```powershell
Test-Path web\vendor\3Dmol-min.js, web\vendor\LICENSE-3Dmol.txt, web\vendor\fonts, web\vendor\MANIFEST.json
```

**Expect** all `True`.

**Verify their contents have not changed**, offline, at any time:

```powershell
.venv\Scripts\python.exe scripts\fetch_vendor.py --verify
```

**Expect** every line `ok` and a final `VERIFY OK`.

**If it fails** — re-fetch on a machine with internet:

```powershell
.venv\Scripts\python.exe scripts\fetch_vendor.py
.venv\Scripts\python.exe scripts\fetch_structures.py
```

Both are safe to re-run, refuse to overwrite a file whose hash differs, and
exit `0` or print a **numbered problem list**. If either exits `1`, report the
list — **do not substitute a different PDB ID**, because a wrong structure
produces plausible-looking garbage rather than an error.

**Note on running them.** Both paths are relative, so run them **from the
repository root** or they will not resolve:

```powershell
cd C:\Users\karti\OneDrive\Desktop\Startup\Plastivore
```

---

## AC-0.8 — The vendored dependency is a plain directory, not a submodule

**Proves** restoring the tree needs no network.

```powershell
Test-Path ProteinMPNN\.git
git ls-files -s ProteinMPNN | Select-String "^160000" | Measure-Object -Line
```

**Expect** `False`, then `Lines : 0`.

**If it fails** — `True` means upstream history is still present; a non-zero
count means git is tracking it as a submodule, which needs network to restore.
Report it.

---

# PHASE 1 — foundation

## AC-1.1 — Layer B cannot be cached

```powershell
.venv\Scripts\python.exe -m pytest tests\test_cache_boundary.py -q
```

**Expect** all tests pass.

**If it fails** — the boundary that makes "live, not hardcoded" checkable is
broken. **This test may never be skipped or marked xfail to make a build
pass.** Stop and fix.

## AC-1.2 — Residue numbering is asserted against the structure

```powershell
.venv\Scripts\python.exe -m pytest tests\test_numbering.py -q
```

**Expect** all tests pass, including the 6EQE assertion (chain A, 29-293, triad
S160 / D206 / H237, coverage 29-290, excluded 291-293).

**If it fails** — this is the highest-consequence silent failure in the project.
Every downstream number, **including the gate**, is suspect. Stop.

---

# PHASE 2 — models

## AC-2.1 — ProteinMPNN reproduces the committed fixture

```powershell
.venv\Scripts\python.exe -m pytest tests\test_mpnn_parity.py -q
```

**Expect** pass, reporting max absolute delta of `0.0` against
`tests/fixtures/mpnn/6eqe_unconditional.npz`.

**If it fails** — either the model call changed behaviour or `augment_eps` is
not `0.0`. Check `augment_eps` first; at its default of `0.05` the output is
non-deterministic and **the cache lies**, which breaks the recompute
demonstration.

## AC-2.2 — Both models load with no network

```powershell
$env:HF_HUB_OFFLINE=1; .venv\Scripts\python.exe -c "from plastivore.models import esm, mpnn; print('offline load OK')"
```

**Expect** `offline load OK`.

**If it fails** — if the error mentions a network or a connection, something is
reaching the internet on the shipping path. If it raises
`ModelWeightsMissing`, read the path it names: the weights are not where it
expects.

---

# PHASE 3 — the go/no-go

## AC-3.1 — The spine is green

```powershell
.venv\Scripts\python.exe -m plastivore.cli design --scaffold ispetase_wt --feedstock data\presets\panipat.json --top-k 10
```

**Expect** a ranked table of 10 rows with **two objective columns**, a
**Pareto-rank column**, and a **CO2e column showing an interval** (`low – high`,
never a single number), followed by a provenance line naming the cache keys.

## AC-3.2 — Changing one input visibly changes the ranking

```powershell
Copy-Item data\presets\panipat.json "$env:TEMP\ac32.json"; (Get-Content "$env:TEMP\ac32.json") -replace '"crystallinity_pct":\s*[0-9.]+', '"crystallinity_pct": 15' | Set-Content "$env:TEMP\ac32.json"
.venv\Scripts\python.exe -m plastivore.cli design --scaffold ispetase_wt --feedstock "$env:TEMP\ac32.json" --top-k 10
```

**Expect** the table **differs** from AC-3.1 — a different order, or different
variants, or different CO2e intervals.

**If it fails** — identical output means the feedstock is not actually reaching
the scoring path. **This is the single most important check in the document.**
If the ranking does not move, the central claim to judges is false and nothing
built after this point matters. Stop.

---

# PHASE 4 — the gate

## AC-4.1 — The gate runs and returns a real verdict

```powershell
.venv\Scripts\python.exe -m plastivore.cli gate --report
```

**Expect** a verdict of `PASS`, `FAIL` or `INCONCLUSIVE`, with the enrichment
factor against **both** the position-matched and global baselines, a permutation
p-value **with its method label**, AUROC, recovery, stability sign-agreement,
the ablation table, a generated power note, and the freeze proof.

**A `FAIL` or `INCONCLUSIVE` verdict is not a failure of this check.** It is a
scientific result, and it is reported exactly as it comes back. This check fails
only if the gate does not run, or omits one of the items above.

## AC-4.2 — The gate can actually block the app

```powershell
.venv\Scripts\python.exe -m pytest tests\test_gate_lock.py -q
```

**Expect** pass — `POST /api/design` returns **409** without a valid current
gate token.

**If it fails** — the gate is decorative. It is on the never-cut list precisely
because a gate that cannot block is worth nothing.

---

# PHASE 5-7 — server, frontend, artefact

## AC-5.1 — One command starts everything

```powershell
.\run.ps1
```

**Expect** the server starts, prints a local URL, and the page loads in a
browser. Nothing else needs to be started, and no terminal error appears.

## AC-5.2 — Health reports the truth about the machine

Open `/api/health`.

**Expect** the device actually in use, the dtype, free VRAM, offline status,
weights present, and the gate state. If it reports CPU, **the UI must be showing
a red banner** — a CPU-path answer is correct, but the judge must know.

## AC-6.1 — The provenance chips are on screen

**Expect** in the fixed header, at all times: `LAYER A — CACHED (n entries)` in
amber, and `LAYER B — LIVE · <n> ms` in accent.

**If it fails** — they are on the never-cut list. They must appear in every
photograph anyone takes of the screen.

## AC-6.2 — A slider moves the front, live

Move any feedstock slider.

**Expect** the results table and Pareto front change, and the millisecond figure
in the Layer B chip changes with them.

**Then set the value back to where it started.** Expect the results to return to
their original state **but the millisecond figure to differ slightly** from the
first reading. **That jitter is the evidence that nothing was memoised** — it is
wanted, not a defect.

## AC-6.3 — Results refuse to render without caveats

**Expect** every results view carries a visible caveats block. The renderer
refuses to render if the server sends an empty array, so an empty caveats block
should be impossible rather than merely unlikely.

## AC-6.4 — Recompute from scratch leaves the ranking unchanged

Click **Recompute from scratch**.

**Expect** progress, then a reported `max_abs_delta` **against a stated
tolerance** (not a claim of exactness), then the ranking redisplayed
**unchanged**.

**If it fails** — if the ranking changes, the cache was **not** returning the
truth. This is the most persuasive item in the demo and it must work. Check
`augment_eps` and `SCORER_VERSIONS` first.

## AC-6.5 — Nothing says kcal/mol, ddG, or Rosetta

```powershell
Select-String -Path web\*,web\js\*,web\js\panels\* -Pattern "kcal|ddG|Rosetta|ΔΔG" -SimpleMatch | Measure-Object -Line
```

**Expect** `Lines : 0`.

**If it fails** — placeholder text from the mockups survived. The stability axis
is `stability proxy (a.u.)` and the stack is
`ESM-2 650M + ProteinMPNN v_48_020`. These are the two labels most likely to
lose the room.

## AC-7.1 — The export bundle is complete and self-describing

```powershell
Get-ChildItem var\exports -Recurse -File | Select-Object -ExpandProperty Name
```

**Expect** a CSV, a FASTA, and a `run_manifest.json`. The manifest must contain
the `caveats` array, so the qualifications travel with the artefact rather than
living only on screen.

---

# PHASE 8 — hardening

## AC-8.1 — Preflight exits clean

```powershell
.venv\Scripts\python.exe scripts\preflight.py
```

**Expect** exit code `0`, or an explicit list of problems. Never a stack trace.

```powershell
$LASTEXITCODE
```

**Run this before every rehearsal and once on the morning of the demo.**

## AC-8.2 — It works with wifi physically off

Turn wifi **off at the hardware switch**, not in software. Run AC-5.1, AC-3.1,
AC-4.1 and AC-6.2.

**Expect** no behavioural difference at all.

**If it fails** — something on the shipping path needs the network. It must be
found now, not at the venue.

## AC-8.3 — The CPU fallback path works and announces itself

```powershell
$env:CUDA_VISIBLE_DEVICES=""; .\run.ps1
```

**Expect** the app runs, slower, **with a loud red banner** saying it is on CPU.

**If it fails** — a silent CPU fallback is worse than a crash, because the judge
is not told the answer came from a different device than they believe.

Open a new terminal afterwards so `CUDA_VISIBLE_DEVICES` does not persist into
the next run.

## AC-8.4 — The power plan is pinned

```powershell
powercfg /getactivescheme
```

**Expect** High Performance, **and the laptop on mains.**

**If it fails** — a 100 W TGP laptop GPU throttles hard on battery and the
7.1 s scan becomes roughly 40 s. It looks exactly like a software problem and it
is not. Check this before every rehearsal and on the morning of the demo.
