# ARCHITECTURE DECISION RECORDS

**The decision log lives in `memory/DECISIONS.md`.** It is append-only and
holds, for every decision: date, decision, rationale, and the alternatives
rejected. That file is the authority on *what was decided and why*.

This directory holds an ADR only where a decision needs **more room than a log
entry gives it** — an algorithm to specify, a failure mode to work through, or
a consequence that later phases must implement precisely. Most decisions do not
need one, and writing an ADR that restates a log entry makes both harder to
trust.

**Do not duplicate.** If a decision's detail already lives in an architecture
document, the index below points there instead of an ADR.

---

## Index

| Decision | Detail lives in |
|---|---|
| D-001 Enzyme design as the project | `memory/PROJECT.md` |
| D-002 The gate is the centrepiece | `04-api.md` (the 409 invariant), `docs/science/validation-method.md` |
| D-003 Layer A / Layer B, enforced | **`03-live-cached-boundary.md`** — the crux; read it |
| D-004 ProteinMPNN in-process | `memory/ENVIRONMENT.md` (verbatim call site), `01-module-contracts.md` |
| D-005 Numbering parsed from structure | **`ADR-001-numbering-authority.md`** |
| D-006 Pareto front, not a scalar | `01-module-contracts.md`, `02-data-schemas.md` |
| D-007 Stability is a proxy in a.u. | `01-module-contracts.md`, `docs/science/limitations.md` |
| D-008 Triad veto, first shell flagged | `01-module-contracts.md` |
| D-009 Stdlib `http.server` | `00-overview.md`, `04-api.md` |
| D-010 Vanilla ES modules, no build step | `05-frontend.md` |
| D-011 Light editorial direction | `05-frontend.md` |
| D-012 Ship nothing we do not own | `NOTICE`, `05-frontend.md` |
| D-013 Phase 0 ordering, freeze before scorers | `docs/science/benchmark-protocol.md` |
| D-014 Local git now, push deferred | `memory/DECISIONS.md` |
| D-015 Freeze proof keyed on hash and date | `02-data-schemas.md` (FreezeProof) |
| D-016 ProteinMPNN vendored trimmed | `NOTICE` |
| D-017 The `.npz` becomes a test fixture | `memory/ENVIRONMENT.md` |
| D-018 Repo-local git identity | `memory/DECISIONS.md` |

---

## Writing a new ADR

Add one only when a log entry is genuinely insufficient. Name it
`ADR-NNN-short-slug.md`, append the corresponding entry to
`memory/DECISIONS.md` **first** (the log is the chronology), and add a row
above.

Sections: context, the decision, the algorithm or mechanism, consequences,
what would falsify this, alternatives rejected.

**"What would falsify this"** is not boilerplate. A decision whose failure mode
nobody can state is a decision nobody can revisit safely, and this project has
a specific reason to care: several of the choices here exist to make a silent
failure loud, and that only works if the failure is named.
