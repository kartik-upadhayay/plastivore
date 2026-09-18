# VENDORED WEB ASSET LICENCES

Index of everything in `web/vendor/`. The full licence text for each item is
**bundled as a file beside it**, fetched from the same package as the asset —
not reproduced here from memory, and not summarised.

**Rule of the project: we ship nothing we do not own.**
`scripts/fetch_vendor.py` treats a missing licence file as a **problem**, not a
warning, and exits non-zero. An asset whose licence text cannot be fetched
does not ship.

Nothing in this directory is contacted over the network at run time. These are
files on disk, because venue wifi is not a dependency.

---

## Contents

| Asset | Licence | Full text |
|---|---|---|
| `3Dmol-min.js` | BSD-3-Clause | `LICENSE-3Dmol.txt` |
| `fonts/source-serif-4-{400,600}.woff2` | SIL OFL 1.1 | `fonts/OFL-source-serif-4.txt` |
| `fonts/ibm-plex-sans-{400,500,600}.woff2` | SIL OFL 1.1 | `fonts/OFL-ibm-plex-sans.txt` |
| `fonts/ibm-plex-mono-{400,500}.woff2` | SIL OFL 1.1 | `fonts/OFL-ibm-plex-mono.txt` |

Resolved versions, `sha256` and byte length for every file are recorded in
**`MANIFEST.json`**. That manifest is the pin: re-running the fetch verifies
against it and **refuses to swap a file for different bytes**.

---

## 3Dmol.js — BSD-3-Clause

- Upstream: <https://github.com/3dmol/3Dmol.js>
- Project site: <https://3dmol.csb.pitt.edu/>
- Citation: Rego N. & Koes D., "3Dmol.js: molecular visualization with WebGL",
  *Bioinformatics* 31(8):1322-1324 (2015).

Vendored rather than CDN-loaded. A `<script src>` pointing at a CDN is a
network dependency, and the app must work with the wifi physically off.

The live viewer is on the **cut list**; the SVG sequence track is its fallback
and is built **first** for that reason. If this file is missing the app still
works — it loses the 3D panel, and says so rather than failing silently.

---

## The three typefaces — SIL Open Font License 1.1

| Face | Role | Upstream |
|---|---|---|
| **Source Serif 4** | editorial serif, headings | <https://github.com/adobe-fonts/source-serif> |
| **IBM Plex Sans** | workhorse sans, UI | <https://github.com/IBM/plex> |
| **IBM Plex Mono** | true mono, sequences and hashes | <https://github.com/IBM/plex> |

Distributed via the `@fontsource` packages on jsDelivr, which repackage the
upstream fonts under the same OFL 1.1 with predictable file paths.

OFL 1.1 permits bundling and redistribution, including in a commercial or
competitive context, provided the licence travels with the fonts — which is
what `fonts/OFL-*.txt` is for.

### Why three faces and not one

**A single generic sans everywhere is the strongest visual tell of a
machine-generated interface.** Inter and Geist are deliberately not used.

Each face has a job, and the contrast between them is the point:

- the **serif** carries headings and is the main reason an interface reads as
  designed by a person rather than generated
- the **sans** carries UI text and stays out of the way
- the **mono** carries amino-acid sequences and sha256 hashes, where character
  alignment is functional rather than decorative, and provides **tabular
  numerals** so columns of figures align on the decimal

Proportional numerals in a data table are themselves a tell. Every data table
in this app uses tabular figures.

### Fallback if the fetch fails

`web/app.css` falls back to the local stack from `docs/product/concept-note.html`
(`"Segoe UI", "Helvetica Neue", Arial, sans-serif`). Legible and safe, but it
forfeits the typographic signal — so this is a degradation, not an equivalent.
Tracked as Q-006 in `memory/OPEN-QUESTIONS.md`.

---

## What is deliberately absent

- **No web-font service.** No Google Fonts link, no CDN stylesheet. Both fail
  offline, and the venue must not need wifi.
- **No icon font and no emoji.** Line icons drawn as inline SVG, or none.
- **No CSS or JS framework.** `web/` is hand-written ES modules with no build
  step (D-010).
- **No photography of any kind.** All imagery is rendered by us from
  public-domain PDB coordinates or drawn by us as SVG. The textile photography
  in the original mockups is of unknown origin and is not used (D-012).
