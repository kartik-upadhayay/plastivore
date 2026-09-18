# OPEN QUESTIONS

Each entry names its **owner**, why it matters, and **the default that applies
if it goes unanswered** — so nothing here can block the build. When one is
resolved, move the outcome to `DECISIONS.md` and delete the entry.

Items marked **[Kartik]** need a human: an account, a signature, a phone call,
or a look at a screen. **Nothing in this file blocks Phases 1-8.**

**Resolved so far:** Q-006 typefaces (D-020) · Q-008 asset fetching (D-022).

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
MIT-licensed, the environment is reproducible from `requirements.lock.txt`,
every weight file has a recorded source, and every vendored asset is pinned by
sha256 in a manifest.

---

## Q-002 — [Kartik] PowerPoint version

**Question.** `File → Account → About PowerPoint` — does it say **Microsoft
365** or **2016**?

**Why it matters.** PowerPoint 365 embeds `.glb` natively and Morph animates
it, which would allow a rotatable 3D protein on a slide. Office 2016 does not.
**Both report as "16"**, so the version string cannot settle it.

**Default if unanswered.** Assume 2016. Use pre-rendered high-resolution PNG
stills, which are on the confident tier anyway. Nothing is lost except a
flourish.

---

## Q-003 — [Kartik] ChimeraX — install or not

**Question.** Install ChimeraX (free, roughly 500 MB)?

**Why it matters.** It is needed **only** for ray-traced hero renders and for
producing a `.glb` for Q-002. Nothing in the shipping path depends on it.

**Default if unanswered.** Do not install. 3Dmol.js is now vendored
(v2.5.5, 537 KB, BSD-3-Clause) and 4x offscreen PNG stills are on the
confident tier, so neither needs anything extra.

---

## Q-004 — [Kartik] Full legal name on the copyright line

**Question.** Should `LICENSE` read `Copyright (c) 2026 Kartik — Team Argus`,
or a full legal name?

**Why it matters.** It is the one place the director's name appears as a legal
assertion of authorship. Currently `Kartik`, which is what the mockups carry;
guessing a surname from an email address would be worse than asking.

**Cost to change.** One line in one file. Per D-015 nothing depends on commit
hashes, so the git author identity can be corrected at the same time at no cost
to the freeze proof.

**Default if unanswered.** Ships as `Kartik — Team Argus`.

---

## Q-005 — [Kartik] Whether to push to GitHub at all

**Question.** After the build is final, does the repository go public on
GitHub?

**Why it matters.** It affects nothing technical — per D-014 the freeze proof is
local and offline. It affects only whether "open science" in the pitch is
backed by a URL a judge can open. The constraint "ship a local file, and offer
a link" points at publishing, but the timing is his call and he has already
said **after everything is final**.

**Default if unanswered.** Stays local. The demo does not need a remote.

---

## Q-007 — [agent] Which fetched structures survive curation

**Question.** Of the six structures now on disk, which are admitted to
`data/scaffolds/library.json`?

**Status update.** All six are **fetched and hashed**; none is admitted.
`data/structures/MANIFEST.json` records `verified_numbering_map: false` and
`admitted_to_library: false` for every one.

| PDB | What it is | Chain A | Note |
|---|---|---|---|
| **6EQE** | IsPETase wild type, 0.92 Å | 265 CA, 29-293 | **Numbering map already verified.** The primary scaffold |
| **4EB0** | LCC wild type, 1.50 Å | 258 CA, 36-293 | All four benchmark LCC residues verify (D-024). The second scaffold |
| 7SH6 | FAST-PETase, 1.44 Å | 261 CA, 29-289 | |
| 7QVH | HotPETase, 2.24 Å | 265 CA, 27-291 (3 chains) | Its 21 mutations are still uncurated |
| 6IJ6 | ThermoPETase, 1.95 Å | 261 CA, 31-291 | Confirms S121E/D186H/R280A (D-024) |
| 8GU5 | Wild-type PET hydrolase, 2.02 Å | 263 CA, **2-264** | **Deliberately not admitted** — see D-023 |

**Why it matters.** Every entry costs a **verified numbering map**, and an
unverified map is worse than a missing scaffold because it produces plausible
garbage rather than an error (D-005). 8GU5 proves the point inside the repo:
same protein as 6EQE, numbered 2-264, and the triad does not type-check at
160/206/237.

**Resolution.** Maps asserted in Phase 1 (`registry/structures.py`), library
grown in Phase 8. An entry that cannot be verified is **dropped, not shipped
with `verified: false`**.

**Default if unresolved.** **6EQE alone is sufficient** for a green spine and
for the gate. 4EB0 is the only one that unlocks anything further — it makes the
three LCC benchmark entries eligible.
