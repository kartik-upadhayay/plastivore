# ASSET PROVENANCE

**Every file under `web/` that is not code is listed here with where it came
from.** `tests/test_frontend_contract.py` fails if a raster image appears in
`web/` and is not in the table below, so this ledger cannot quietly go stale.

The rule from `handout.md` §8 is *"we ship nothing we do not own"*. The textile
photography in the mockups was of unknown origin and possibly scraped, which is
why none of it is here.

---

## Imagery

| File | Origin | Where it appears |
|---|---|---|
| `web/assets/feedstock-shred.webp` | **Generated**, from a prompt written for this project. Not a photograph of any real waste stream. | Homepage hero |
| `web/assets/fibre-macro.webp` | **Generated**, same. | The framing card on the feedstock screen, and the About column |
| `web/assets/waste-yard.webp` | **Generated**, same. **It is not a photograph of Panipat or of any other named site**, and the caption on the page says so. | The Impact banner |
| `web/assets/yarn-end.webp` | **Generated**, same. | The Library banner |
| `web/assets/logo-mark.svg` | **Drawn by hand as SVG**, from Kartik's logo artwork. | Sidebar, order-sheet letterhead, favicon |
| `web/assets/logo-mark-light.svg` | The same paths, drawn in white. | Top nav only — deep green on near-black is invisible |

**Every one is captioned `illustrative` on the page**, and the About screen
carries a line saying the imagery is generated rather than photographed. They
are decoration, not evidence: nothing on any screen depends on them, and no
claim is made about what they depict.

`waste-yard.webp` gets an extra clause on its caption — *"not a photograph
of a named site"* — because it is the one image a viewer might reasonably
take for documentary evidence of Panipat. The concept note makes specific
claims about Panipat's scale, and an invented aerial sitting beside them would
read as their evidence. It is not.

### Why the mark is redrawn rather than the supplied PNG

The artwork we were given is the full lockup — symbol, wordmark and tagline on
a white square. That is a deck asset. At 26 px in the sidebar its wordmark
turns to mush, and its white background sits as a white block on the dark nav.

A UI mark has to be the symbol alone, on transparency, crisp from 16 px up, and
recolourable for a dark surface. So the symbol is redrawn as SVG: two green
corners holding the backbone, and a third stroke of the same weight and length
lying on the upper corner's axis past a clear break — the piece the enzyme took
off. Nothing is shipped that we do not own.

### Why generated rather than photographed

A stock photograph would need a licence we have not bought, and the mockups'
own imagery has no traceable source. A generated image of *material* invents
nothing that the project asserts: the substrate really is dyed, blended,
shredded polyester, and the picture is doing the job a picture does.

### The landing page animation is a schematic, and says so

The band below *How it works* animates polymer chains being cleaved. It is
**abstract on purpose**: a field of beads on a curve, not a fold. Its caption
reads *"schematic — the real structures are on Results and Variant detail"*,
and a test asserts both that the caption says so and that the words `6EQE`,
`IsPETase` and `catalytic triad` do **not** appear beside it, because any of
them would turn an illustration into a claim.

It replaced a space-filling render of the real structure, which was accurate
and was not beautiful. The abstraction is what makes it safe to make it
pretty — and the same idea as the logo, where one fragment is cleaved off
in grey.

### Why the protein is NOT generated

Wherever a **structure** is drawn — the viewers on the Results and Variant
screens, and the SVG sequence track beside them — it is drawn from **6EQE's
deposited coordinates**, served by this app's own
`/api/scaffolds/{id}/structure` and hashed in the scaffold record.

A generated "protein" would be a fabricated fold. Anyone who reads structures
can tell, and the whole argument of this project is that its numbers are real —
so the picture of the molecule has to be real too. This is the same rule as
`12.4x enrichment`: a plausible-looking invention is worse than nothing.

---

## Fonts

All three faces are **self-hosted** under `web/vendor/fonts/`, with their
licences beside them. No web-font fetch, because the shipping path runs with
the wifi off.

| Family | Licence | Role |
|---|---|---|
| Source Serif 4 | OFL-1.1 | headings |
| IBM Plex Sans | OFL-1.1 | interface |
| IBM Plex Mono | OFL-1.1 | sequences, hashes, identifiers |

## Vendored code

| File | Licence |
|---|---|
| `web/vendor/3Dmol-min.js` | BSD-3-Clause |

`web/vendor/MANIFEST.json` records the exact version, source URL and sha256 of
every vendored file. `web/vendor/LICENSES.md` carries the licence texts.

---

## Structures and data

| File | Origin |
|---|---|
| `data/structures/6eqe.pdb` | RCSB PDB, deposited coordinates. sha256 recorded in the scaffold record and served with the file as `X-Plastivore-Structure-Sha256`. |
| `data/benchmark/known_variants.v1.jsonl` | Assembled from published literature, every entry carrying its citation. Frozen before any scoring code existed; see `docs/science/benchmark-protocol.md`. |
