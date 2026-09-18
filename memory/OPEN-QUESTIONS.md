# OPEN QUESTIONS

Each entry names its **owner**, why it matters, and **the default that applies
if it goes unanswered** — so nothing here can block the build. When one is
resolved, move the outcome to `DECISIONS.md` and delete the entry.

Items marked **[Kartik]** need a human: an account, a signature, a phone call,
or a look at a screen. Nothing in this file is waiting on the agent.

---

## Q-001 — [Kartik] Organiser confirmation, in writing

**Question.** Do the organisers permit arriving with dependencies installed and
model weights already cached?

**Why it matters.** The whole offline architecture assumes it. If the rule is
"build from scratch on site", the ESM-2 weights alone are about 2.6 GB over
venue wifi, and the cu130 torch wheel is a further large download from a
non-default index. That is not a thing to discover on the day.

**Needed.** A written answer — email or message thread, not a verbal yes.

**Default if unanswered.** Assume permitted, because the alternative is not
survivable, **and** rehearse the story for being asked: the repository is
public-licensed, the environment is reproducible from
`requirements.lock.txt`, and every weight file has a recorded source and hash.

---

## Q-002 — [Kartik] PowerPoint version

**Question.** `File → Account → About PowerPoint` — does it say **Microsoft
365** or **2016**?

**Why it matters.** PowerPoint 365 embeds `.glb` natively and Morph animates
it, which would allow a rotatable 3D protein on a slide. Office 2016 does not.
**Both report as "16"**, so the version string cannot settle it.

**Default if unanswered.** Assume 2016. Use pre-rendered high-resolution PNG
stills, which are on the confident tier anyway. Nothing is lost except a flourish.

---

## Q-003 — [Kartik] ChimeraX — install or not

**Question.** Install ChimeraX (free, roughly 500 MB)?

**Why it matters.** It is needed **only** for ray-traced hero renders and for
producing a `.glb` for Q-002. Nothing in the shipping path depends on it, and
nothing else is blocked either way.

**Default if unanswered.** Do not install. The in-app 3Dmol.js viewer and 4x
offscreen PNG stills are both on the confident tier and need nothing extra.

---

## Q-004 — [Kartik] Full legal name on the copyright line

**Question.** Should `LICENSE` read `Copyright (c) 2026 Kartik — Team Argus`,
or a full legal name?

**Why it matters.** It is the one place the director's name appears as a legal
assertion of authorship. Currently set to `Kartik` because that is what the
mockups carry, and guessing a surname from an email address would be worse than
asking.

**Cost to change.** One line in one file. By D-015 nothing depends on commit
hashes, so the git author identity can be corrected at the same time at no cost
to the freeze proof.

**Default if unanswered.** Ships as `Kartik — Team Argus`.

---

## Q-005 — [Kartik] Whether to push to GitHub at all

**Question.** After the build is final, does the repository go public on
GitHub?

**Why it matters.** It affects nothing technical — see D-014, the freeze proof
is local and offline. It affects only whether "open science" in the pitch is
backed by a URL a judge can open. The constraint "ship a local file, and offer
a link" points at publishing, but the timing is the director's call and he has
already said after everything is final.

**Default if unanswered.** Stays local. The demo does not need a remote.

---

## Q-006 — RESOLVED, see D-020

Typefaces selected: **Source Serif 4** (editorial serif, headings),
**IBM Plex Sans** (workhorse sans, UI), **IBM Plex Mono** (true mono,
sequences and hashes). All SIL OFL 1.1. Recorded in `NOTICE` and
`web/vendor/LICENSES.md`. **The files still need downloading — see Q-008.**

---

## Q-008 — [Kartik] Run the two asset-fetch commands while you have internet

**Question.** Nothing — this is a task, not a question. Two commands need
running on a machine with internet.

```powershell
.venv\Scripts\python.exe scripts\fetch_structures.py
.venv\Scripts\python.exe scripts\fetch_vendor.py
```

**Why it matters.** This machine's **shell has no outbound network** — DNS does
not resolve from it, inside or outside the sandbox — so the agent cannot
perform these downloads itself. Everything else in Phase 0 is done.

**This is the one step that cannot be deferred to the venue.** It fetches the
3Dmol viewer, the three typefaces with their licence texts, and the PDB
structures for the planned scaffolds. After this the app never touches the
network again.

**What to expect.** Each script prints what it got, records a `sha256` for
every file, and writes a manifest that pins those bytes. Both are safe to
re-run and neither overwrites an existing file whose hash differs. Both exit
`0`, or print a **numbered problem list** and exit `1`.

**Report the problem list verbatim if either exits 1. Do not retry blindly and
do not substitute a different PDB ID** — a wrong structure produces
plausible-looking garbage rather than an error.

**Default if unrun.** IsPETase alone is enough for a green spine and for the
gate, so Phases 1-4 are not blocked. What is lost: the 3D viewer (already on
the cut list, the SVG sequence track is its fallback), the three-face
typography (falls back to the local `Segoe UI` stack, legible but it forfeits
the signal), and every scaffold beyond IsPETase — which would strand the LCC
benchmark entries as permanently ineligible.

**Verify afterwards**, offline:

```powershell
.venv\Scripts\python.exe scripts\fetch_vendor.py --verify
```

---

## Q-007 — [agent] Scaffolds beyond IsPETase and LCC

**Question.** Which of the 6-8 planned scaffold library entries survive
curation with a solved structure, a verified numbering map and at least one
citation?

**Why it matters.** The library size is a scope dial, not a requirement —
scaffolds beyond IsPETase and LCC are on the cut list. Every entry costs a
verified numbering map, and an unverified map is worse than a missing scaffold
because it produces plausible garbage (D-005).

**Resolution.** Structures fetched in Phase 0 step 6 while internet is
available; entries verified in Phase 8. An entry that cannot be verified is
dropped, not shipped with `verified: false`.

**Default if unresolved.** IsPETase alone is sufficient for a green spine and
for the gate.
